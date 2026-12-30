"""Build a shared, source-grounded architecture evidence document.

Place in src/ai/architecture_evidence.py, next to architecture_views.py.
No API requests. No repository code is imported or executed.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib

from .architecture_views import SourceIndex, TEST_IGNORES

SUMMARY_FIELDS = {"purpose", "inputs", "outputs", "notes"}
PATTERN_KINDS = ("design_patterns", "anti_patterns", "architectural_patterns")
CONFIG_NAMES = {"dockerfile", "containerfile", "compose.yaml", "compose.yml",
                "docker-compose.yml", "docker-compose.yaml", "pyproject.toml",
                "requirements.txt", "package.json", "pom.xml", "go.mod",
                "procfile", "makefile", "jenkinsfile", "serverless.yml",
                "serverless.yaml", "chart.yaml"}


def read_json(path):
    if path is None:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return data


def source_ref(file, start, end=None):
    return {"file": file, "start_line": int(start), "end_line": int(end or start)}


def is_config(path):
    p = Path(path)
    name = p.name.lower()
    return (name in CONFIG_NAMES or name.startswith("dockerfile.")
            or (name.startswith("requirements") and name.endswith(".txt"))
            or p.suffix.lower() in {".tf", ".tfvars"}
            or ".github/workflows/" in path
            or any(part.lower() in {"k8s", "kubernetes", "helm", "terraform", "deploy", "deployment"}
                   for part in p.parts[:-1]))


def get_file_inventory(ingestion):
    files = []
    digest = hashlib.sha256()
    for f in sorted(ingestion.files, key=lambda item: str(item.relative_path)):
        path = Path(f.relative_path).as_posix()
        # Never retain environment-file contents, secret files or absolute
        # paths. The architecture evidence contains metadata, not raw text.
        if Path(path).is_absolute() or ".." in Path(path).parts:
            continue
        content = f.content
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest() if isinstance(content, str) else None
        kind = getattr(getattr(f, "file_type", None), "name", "UNKNOWN")
        files.append({"id": path, "path": path, "language": kind,
                      "line_count": len(content.splitlines()) if isinstance(content, str) else None,
                      "sha256": content_hash,
                      "configuration_candidate": is_config(path)})
        digest.update((path + "\0" + str(content_hash) + "\n").encode("utf-8"))
    return files, digest.hexdigest()


def static_complexities(result):
    values = {}
    if result is not None:
        for f in result.all_functions:
            fid = getattr(f, "function_id", "")
            if fid:
                values[fid] = getattr(f, "complexity", None)
    return values


def parameter_signature(fn):
    """Retain parameter names/kinds, not default-value expressions."""
    args = fn.tree.args
    positional = [a.arg for a in args.posonlyargs] + [a.arg for a in args.args]
    default_start = len(positional) - len(args.defaults)
    parameters = [name + ("=<default>" if i >= default_start else "")
                  for i, name in enumerate(positional)]
    if args.posonlyargs:
        parameters.insert(len(args.posonlyargs), "/")
    if args.vararg:
        parameters.append("*" + args.vararg.arg)
    elif args.kwonlyargs:
        parameters.append("*")
    parameters += [a.arg + ("=<default>" if default is not None else "")
                   for a, default in zip(args.kwonlyargs, args.kw_defaults)]
    if args.kwarg:
        parameters.append("**" + args.kwarg.arg)
    return f"{fn.qualified}({', '.join(parameters)})"


def function_records(index, summaries, complexity):
    records = []
    for fn in sorted(index.functions.values(), key=lambda item: (item.path, item.start, item.qualified)):
        summary = summaries.get(fn.id)
        matched = isinstance(summary, dict) and SUMMARY_FIELDS.issubset(summary)
        records.append({
            "id": fn.id, "name": fn.name, "qualified_name": fn.qualified,
            "module": fn.module, "source": source_ref(fn.path, fn.start, fn.end),
            "signature": parameter_signature(fn),
            "complexity": complexity.get(fn.id),
            "is_async": isinstance(fn.tree, ast.AsyncFunctionDef),
            "summary_status": "matched_by_function_id" if matched else "missing_or_invalid",
            "summary_origin": "llm_inference" if matched else None,
            "summary": {k: summary[k] for k in sorted(SUMMARY_FIELDS)} if matched else None,
        })
    return records


def class_records(index):
    records = []
    for module in sorted(index.modules.values(), key=lambda m: m.path):
        for node in module.tree.body:
            if isinstance(node, ast.ClassDef):
                records.append({
                    "id": f"{module.path}::{node.name}@{node.lineno}",
                    "name": node.name, "module": module.name,
                    "source": source_ref(module.path, node.lineno, node.end_lineno),
                    "bases": [ast.unparse(base) for base in node.bases],
                    "method_ids": [fn.id for fn in module.functions if
                                   fn.qualified.startswith(node.name + ".")],
                })
    return records


def classify_import(index, module, binding):
    target, symbol, line = module.imports[binding]
    resolved = index.resolve_import(module, binding)
    root = target.split(".")[0]
    if resolved:
        kind, internal = "internal_static_candidate", resolved[0]
    elif root in sys.stdlib_module_names:
        kind, internal = "standard_library", None
    else:
        kind, internal = "unresolved_or_third_party_candidate", None
    return {"module": module.name, "binding": binding, "import_module": target,
            "import_symbol": symbol, "kind": kind, "target_module": internal,
            "source": source_ref(module.path, line)}


def call_records(index):
    records = []
    for fn in sorted(index.functions.values(), key=lambda f: f.id):
        module = index.modules[fn.module]
        for symbol, line in fn.calls:
            target = index.resolve_callee(fn, symbol)
            if target:
                status = "resolved_static_candidate"
            elif symbol.split(".")[0] in module.imports:
                status = classify_import(index, module, symbol.split(".")[0])["kind"]
            else:
                status = "unresolved_dynamic_or_builtin"
            records.append({
                "caller_id": fn.id,
                "callee_expression": symbol,
                "callee_id": target.id if target else None,
                "status": status,
                "source": source_ref(fn.path, line),
            })
    return records


def entry_points(index, ingestion):
    points = []
    for module in index.modules.values():
        for node in module.tree.body:
            if not isinstance(node, ast.If):
                continue
            test = node.test
            # Match a literal if __name__ == "__main__" (including reversed operands).
            if not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
                continue
            if len(test.comparators) != 1:
                continue
            operands = (test.left, test.comparators[0])
            if not (any(isinstance(x, ast.Name) and x.id == "__name__" for x in operands)
                    and any(isinstance(x, ast.Constant) and x.value == "__main__" for x in operands)):
                continue
            for stmt in node.body:
                if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                    callee = stmt.value.func
                    if not isinstance(callee, (ast.Name, ast.Attribute)):
                        continue
                    symbol = ast.unparse(callee)
                    local = [f.id for f in module.functions if f.qualified == symbol]
                    if len(local) != 1:
                        resolved = index.resolve_import(module, symbol)
                        if resolved:
                            m, full = resolved
                            q = full[len(m):].lstrip(".")
                            local = [f.id for f in index.modules[m].functions if f.qualified == q]
                    points.append({"kind": "main_guard", "target": symbol,
                                   "function_id": local[0] if len(local) == 1 else None,
                                   "source": source_ref(module.path, stmt.lineno, stmt.end_lineno)})
    for file in ingestion.files:
        path = Path(file.relative_path).as_posix()
        if Path(path).name != "pyproject.toml" or not file.content:
            continue
        try:
            project = tomllib.loads(file.content).get("project", {})
            for name, target in project.get("scripts", {}).items():
                if not isinstance(target, str) or not re.fullmatch(r"[\w.]+:[\w.]+(?:\s*\[.*\])?", target):
                    continue
                module, function = target.split(":", 1)
                function = function.split("[", 1)[0].strip()
                matched = [fn.id for fn in index.functions.values()
                           if fn.module == module and fn.qualified == function]
                points.append({"kind": "package_script", "name": name, "target": target,
                               "function_id": matched[0] if len(matched) == 1 else None,
                               "source": {"file": path, "section": "project.scripts"}})
        except (tomllib.TOMLDecodeError, AttributeError, TypeError):
            continue
    from .framework_entries import find_framework_entries
    return points + find_framework_entries(index)


def pattern_records(index, patterns, classes):
    # Resolve exact single location matches; broader/multi-location and
    # architectural descriptions remain unverified rather than guessed.
    locations = {}
    for fn in index.functions.values():
        locations.setdefault(f"{fn.path}::{fn.qualified}", []).append(fn.id)
        locations.setdefault(fn.id, []).append(fn.id)
    for cls in classes:
        locations.setdefault(f"{cls['source']['file']}::{cls['name']}", []).append(cls["id"])
        locations.setdefault(cls["id"], []).append(cls["id"])
    records = []
    for kind in PATTERN_KINDS:
        items = patterns.get(kind, [])
        if not isinstance(items, list):
            continue
        for i, item in enumerate(items, 1):
            if not isinstance(item, dict):
                continue
            location = str(item.get("location") or "").strip()
            matched = locations.get(location, [])
            records.append({
                "id": f"{kind}:{i}", "category": kind, "origin": "llm_inference",
                "name": item.get("pattern_name", ""), "reported_location": location,
                "matched_entity_id": matched[0] if len(matched) == 1 else None,
                "reference_status": "matched_entity" if len(matched) == 1 else "unresolved_or_system_level",
                "model_confidence": item.get("confidence", ""),
                "claim": item.get("evidence", ""), "recommendation": item.get("suggestion", ""),
                # A location match is never proof that the model's claim is true.
                "claim_verified": False,
            })
    return records


def build_architecture_evidence(
    ingestion, analysis_result=None, *, summaries_path=None,
    patterns_path=None, output_path=None,
):
    summaries = read_json(summaries_path)
    patterns = read_json(patterns_path)
    index = SourceIndex(ingestion)
    files, snapshot = get_file_inventory(ingestion)
    functions = function_records(index, summaries, static_complexities(analysis_result))
    classes = class_records(index)
    imports = [classify_import(index, mod, name) for mod in index.modules.values()
               for name in sorted(mod.imports)]
    calls = call_records(index)
    pattern_findings = pattern_records(index, patterns, classes)
    entries = entry_points(index, ingestion)
    from .framework_entries import entry_coverage, validate_framework_entries
    modules = [{"id": mod.name, "file": mod.path,
                "function_ids": [f.id for f in mod.functions],
                "class_ids": [c["id"] for c in classes if c["module"] == mod.name]}
               for mod in sorted(index.modules.values(), key=lambda m: m.path)]
    git_metadata = getattr(ingestion.metadata, "git_info", None) or {}
    config_candidates = [f["path"] for f in files if f["configuration_candidate"]]
    matched = {f["id"] for f in functions if f["summary_status"] == "matched_by_function_id"}
    coverage = {
        "indexed_modules": len(modules), "indexed_functions": len(functions),
        "indexed_classes": len(classes),
        "matched_function_summaries": len(matched),
        "unmatched_summary_keys": len(set(summaries) - matched),
        "direct_lexical_call_sites": len(calls),
        "resolved_static_call_sites": sum(c["callee_id"] is not None for c in calls),
        "unresolved_call_sites": sum(c["callee_id"] is None for c in calls),
        "pattern_findings": len(pattern_findings),
        "pattern_locations_matched": sum(p["matched_entity_id"] is not None for p in pattern_findings),
        "configuration_candidates": len(config_candidates),
        "source_index_warnings": len(index.warnings),
    }
    if analysis_result is not None:
        coverage.update({
            "legacy_function_count": len(analysis_result.all_functions),
            "legacy_class_count": len(analysis_result.all_classes),
            "legacy_call_edges": len(analysis_result.call_graph),
            "legacy_dependency_edges": len(analysis_result.dependencies),
        })
    document = {
        "schema_version": "1.0",
        "snapshot": {"ingested_file_digest": snapshot,
                     "git_commit": git_metadata.get("commit"),
                     "summary_provenance": "matched by function ID; checkpoint commit not independently verified"},
        "coverage": coverage,
        "files": files, "modules": modules, "classes": classes, "functions": functions,
        "imports": imports, "call_sites": calls,
        "entry_points": entries,
        "entry_point_coverage": entry_coverage(entries),
        "pattern_findings": pattern_findings,
        "pattern_summary": {"text": patterns.get("summary", ""), "origin": "llm_inference"},
        "runtime_evidence": {
            "status": "configuration_not_yet_analyzed",
            "configuration_candidates": config_candidates,
            "note": "Only ingested file inventory was inspected. Missing files do not prove absence of deployment.",
        },
        "limitations": [
            "Python top-level functions and direct class methods are indexed; dynamic calls, shadowing and nested definitions may be incomplete.",
            "Static call-site candidates are not observed runtime traces.",
            "Function summaries and pattern findings are model interpretations, not verified facts.",
            "Pattern source matching verifies entity identity, not correctness of the claim.",
            "Configuration files were inventoried, not interpreted; ignored/hidden files may be absent.",
            "No full source or configuration contents are stored in this evidence document; summaries may still contain sensitive information.",
        ],
    }
    document["entry_point_validation"] = validate_framework_entries(document)
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)
        print(f"  Architecture evidence saved → {path}")
    print("  Architecture evidence coverage:")
    for key, value in coverage.items():
        print(f"    {key}: {value}")
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="GitHub URL or local source folder")
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--include-tests", action="store_true")
    args = parser.parse_args()
    from src.ingest import CodeIngestor
    from src.analyzers import CodeAnalyzer
    ingestor = CodeIngestor(ignore_patterns=set() if args.include_tests else TEST_IGNORES)
    ingestion = ingestor.ingest(args.source)
    result = CodeAnalyzer().analyze(ingestion)
    root = args.run_dir / "codemap"
    build_architecture_evidence(
        ingestion, result,
        summaries_path=root / "function_llm_summaries.json",
        patterns_path=root / "pattern_detection.json",
        output_path=root / "architecture_evidence.json",
    )


if __name__ == "__main__":
    main()

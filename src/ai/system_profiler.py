"""CodeMap Stage 7: deterministic, evidence-linked system profiling.

Run:
    python -m src.ai.system_profiler --run-dir runs/PROJECT

Uses architecture_evidence.json only. Never calls an LLM or executes target code.
Technology imports are observations, while system roles are provisional inferences.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path


# Exact Python import roots; aliases map to one technology. These are
# semantic icon keys, not URL paths. Only a later local icon registry resolves them.
TECHNOLOGIES = {
    "argparse": ("argparse", "command_line", "cli"),
    "click": ("Click", "command_line", "cli"),
    "typer": ("Typer", "command_line", "cli"),
    "fire": ("Python Fire", "command_line", "cli"),
    "flask": ("Flask", "web_framework", "flask"),
    "fastapi": ("FastAPI", "web_framework", "fastapi"),
    "django": ("Django", "web_framework", "django"),
    "starlette": ("Starlette", "web_framework", "starlette"),
    "sanic": ("Sanic", "web_framework", "python"),
    "tornado": ("Tornado", "web_framework", "python"),
    "streamlit": ("Streamlit", "ui_framework", "streamlit"),
    "gradio": ("Gradio", "ui_framework", "gradio"),
    "cv2": ("OpenCV", "image_video_processing", "opencv"),
    "PIL": ("Pillow", "image_video_processing", "pillow"),
    "skimage": ("scikit-image", "image_video_processing", "python"),
    "imageio": ("imageio", "image_video_processing", "python"),
    "numpy": ("NumPy", "numerical_processing", "numpy"),
    "scipy": ("SciPy", "numerical_processing", "scipy"),
    "peakutils": ("PeakUtils", "numerical_processing", "python"),
    "pandas": ("pandas", "data_processing", "pandas"),
    "polars": ("Polars", "data_processing", "polars"),
    "pyspark": ("PySpark", "data_processing", "spark"),
    "matplotlib": ("Matplotlib", "visualization", "matplotlib"),
    "seaborn": ("Seaborn", "visualization", "python"),
    "plotly": ("Plotly", "visualization", "plotly"),
    "csv": ("CSV", "serialization", "file"),
    "json": ("JSON", "serialization", "file"),
    "torch": ("PyTorch", "machine_learning", "pytorch"),
    "tensorflow": ("TensorFlow", "machine_learning", "tensorflow"),
    "keras": ("Keras", "machine_learning", "keras"),
    "sklearn": ("scikit-learn", "machine_learning", "scikitlearn"),
    "transformers": ("Transformers", "machine_learning", "huggingface"),
    "langchain": ("LangChain", "llm_orchestration", "langchain"),
    "langchain_core": ("LangChain", "llm_orchestration", "langchain"),
    "langchain_openai": ("LangChain OpenAI", "llm_client", "langchain"),
    "langgraph": ("LangGraph", "llm_orchestration", "langgraph"),
    "litellm": ("LiteLLM", "llm_client", "python-package"),
    "RestrictedPython": ("RestrictedPython", "restricted_execution", "python-package"),
    "dotenv": ("dotenv", "configuration", "python-package"),
    "openai": ("OpenAI SDK", "llm_client", "openai"),
    "groq": ("Groq SDK", "llm_client", "groq"),
    "anthropic": ("Anthropic SDK", "llm_client", "anthropic"),
    "requests": ("Requests", "http_client", "network"),
    "httpx": ("HTTPX", "http_client", "network"),
    "urllib": ("urllib", "http_client", "network"),
    "aiohttp": ("aiohttp", "http_library", "network"),
    "sqlalchemy": ("SQLAlchemy", "database_access", "sqlalchemy"),
    "psycopg": ("Psycopg", "database_access", "postgresql"),
    "psycopg2": ("Psycopg", "database_access", "postgresql"),
    "sqlite3": ("SQLite", "database_access", "sqlite"),
    "pymongo": ("PyMongo", "database_access", "mongodb"),
    "redis": ("Redis client", "cache_or_data_access", "redis"),
    "kafka": ("Kafka client", "messaging_client", "kafka"),
    "pika": ("Pika", "messaging_client", "rabbitmq"),
    "celery": ("Celery", "task_processing", "celery"),
    "boto3": ("AWS SDK", "cloud_client", "aws"),
    "kubernetes": ("Kubernetes client", "infrastructure_client", "kubernetes"),
    "logging": ("logging", "observability", "logs"),
}

CAPABILITY_NAMES = {
    "command_line": "Command-line interface",
    "web_framework": "Web framework usage",
    "ui_framework": "Interactive web UI capability",
    "image_video_processing": "Image or video processing capability",
    "numerical_processing": "Numerical or signal processing capability",
    "data_processing": "Data processing capability",
    "visualization": "Visualization capability",
    "serialization": "Data serialization capability",
    "machine_learning": "Machine-learning capability",
    "llm_orchestration": "LLM orchestration capability",
    "llm_client": "LLM API client capability",
    "http_client": "Outbound HTTP client capability",
    "http_library": "HTTP library capability",
    "database_access": "Database client or access capability",
    "cache_or_data_access": "Cache or data access capability",
    "messaging_client": "Messaging client capability",
    "task_processing": "Background task processing capability",
    "cloud_client": "Cloud client capability",
    "infrastructure_client": "Infrastructure client capability",
    "observability": "Logging capability",
}


def dedup_refs(refs):
    unique = {}
    for ref in refs:
        if isinstance(ref, dict) and ref.get("file"):
            key = (ref.get("file"), ref.get("start_line"), ref.get("end_line"), ref.get("section"))
            unique[key] = ref
    return sorted(unique.values(), key=lambda r: (str(r.get("file")),
                  int(r.get("start_line") or 0), str(r.get("section") or "")))


def technology_profile(evidence):
    from .package_roles import library_files
    local = {Path(f).parent.name for f in library_files(evidence)
             if f.endswith("/__init__.py") and len(Path(f).parts) == 3 and f.startswith("src/")}
    groups = {}
    for imp in evidence.get("imports", []):
        if imp.get("kind") == "internal_static_candidate":
            continue
        root = str(imp.get("import_module", "")).split(".", 1)[0]
        if not root or root in local:
            continue
        info = TECHNOLOGIES.get(root)
        if not info:
            # Unknown standard library modules are noise in a high-level stack.
            # Unresolved non-stdlib roots remain candidates, not proven dependencies.
            if imp.get("kind") == "standard_library":
                continue
            info = (root, "unclassified_import", "python-package")
        name, category, icon = info
        item = groups.setdefault(name, {
            "name": name, "category": category, "icon_key": icon,
            "import_roots": [], "evidence_status": "observed_import",
            "dependency_status": "not_verified_from_manifest",
            "source_refs": [],
        })
        if root not in item["import_roots"]:
            item["import_roots"].append(root)
        if imp.get("source"):
            item["source_refs"].append(imp["source"])
    for item in groups.values():
        item["import_roots"].sort()
        item["source_refs"] = dedup_refs(item["source_refs"])
    return sorted(groups.values(), key=lambda x: (x["category"], x["name"].lower()))


def classify_system(evidence, technologies):
    entries = evidence.get("entry_points", [])
    categories = defaultdict(list)
    for t in technologies:
        categories[t["category"]].append(t)
    scripts = [e for e in entries if e.get("kind") == "package_script"]
    guards = [e for e in entries if e.get("kind") == "main_guard"]
    candidates = []

    def add(label, status, reason, refs):
        candidates.append({"label": label, "status": status, "reason": reason,
                           "source_refs": dedup_refs(refs)})

    # A management script or argparse import must not outrank evidence of a
    # web application. Require recognized interface-specific imports; a
    # general framework import by itself remains a weaker candidate.
    external_imports = [i for i in evidence.get("imports", [])
                        if i.get("kind") != "internal_static_candidate"]
    django_launch = [i for i in external_imports
                     if (i.get("import_module"), i.get("import_symbol")) in {
                         ("django.core.wsgi", "get_wsgi_application"),
                         ("django.core.asgi", "get_asgi_application")}]
    django_routes = [i for i in external_imports if i.get("import_module") == "django.urls"
                     and i.get("import_symbol") in {"path", "re_path", "include"}]
    interface_refs = []
    if django_launch and django_routes:
        interface_refs = [i["source"] for i in django_launch + django_routes]
    else:
        constructors = {("fastapi", "FastAPI"), ("flask", "Flask"),
                        ("starlette.applications", "Starlette")}
        interface_refs = [i["source"] for i in external_imports
                          if (i.get("import_module"), i.get("import_symbol")) in constructors
                          and i.get("source")]
    web_entries = [e for e in entries if e.get("kind") in {"django_route", "django_url_include", "django_wsgi", "django_asgi", "fastapi_route", "fastapi_websocket", "flask_route"}]
    if web_entries:
        interface_refs += [e["source"] for e in web_entries if e.get("source")]
    if interface_refs:
        add("Web/API application candidate", "framework_interface_import_candidate",
            "Recognized web interface imports or framework route/bootstrap declarations. "
            "Actual URL mounting, invocation and live deployment are not verified.",
            interface_refs)

    cli_entries = [e for e in entries if e.get("kind") in {"click_command","typer_command","django_management_command","django_management_launcher"}]
    from .package_roles import auxiliary, library_files
    library = library_files(evidence)
    if (not interface_refs and not scripts and not cli_entries and len(library) >= 3
            and guards and all(auxiliary((g.get("source") or {}).get("file", "")) for g in guards)):
        add("Python library with auxiliary scripts", "source_layout_candidate",
            "Importable package present. All observed main guards are in auxiliary directories.",
            [{"file": f} for f in library] + [g.get("source") for g in guards])
    if scripts or cli_entries or (guards and categories["command_line"]):
        add("CLI application", "supported_by_entry_point_evidence",
            "Package command, framework command declaration, or runnable main guard plus command-line library import.",
            [e.get("source") for e in scripts + guards + cli_entries] +
            [r for t in categories["command_line"] for r in t["source_refs"]])
    elif guards:
        add("Runnable Python script", "supported_by_entry_point_evidence",
            "A Python main guard was found; interface type is not established.",
            [e.get("source") for e in guards])
    task_entries = [e for e in entries if e.get("kind") == "celery_task"]
    if task_entries:
        add("Background task application candidate", "supported_by_entry_point_evidence",
            "Celery task declarations; worker execution and scheduling are not established.",
            [e.get("source") for e in task_entries])
    web = {
        "web_framework": "Web/API application candidate",
        "ui_framework": "Interactive web application candidate",
        "llm_orchestration": "LLM orchestration application candidate",
        "machine_learning": "Machine-learning application candidate",
        "data_processing": "Data-processing application candidate",
        "image_video_processing": "Image/video-processing application candidate",
    }
    for category, label in web.items():
        if categories[category] and not (category == "web_framework" and interface_refs):
            add(label, "import_based_candidate",
                "Relevant library imported; full application behavior requires source and configuration review.",
                [r for t in categories[category] for r in t["source_refs"]])
    if not candidates:
        add("Unclassified Python codebase", "insufficient_evidence",
            "No explicit entry-point or recognized application-type evidence was found.", [])
    # Keep every candidate: a repository can contain multiple kinds of applications.
    primary = candidates[0]
    return primary, candidates


def operation_candidates(evidence):
    functions = {f["id"]: f for f in evidence.get("functions", []) if f.get("id")}
    adjacency = defaultdict(set)
    for call in evidence.get("call_sites", []):
        a, b = call.get("caller_id"), call.get("callee_id")
        if (call.get("status") == "resolved_static_candidate"
                and a in functions and b in functions and a != b):
            adjacency[a].add(b)
    roots = sorted({e.get("function_id") for e in evidence.get("entry_points", [])
                    if e.get("function_id") in functions})
    distances = {r: 0 for r in roots}
    queue = deque(roots)
    while queue:
        a = queue.popleft()
        for b in sorted(adjacency[a]):
            if b not in distances:
                distances[b] = distances[a] + 1
                queue.append(b)
    domain = [fid for fid, depth in distances.items() if depth > 0]
    framework_roots = {e.get("function_id") for e in evidence.get("entry_points", [])
                       if e.get("kind") in {"django_route","fastapi_route","fastapi_websocket","flask_route","celery_task","django_management_command","click_command","typer_command"}
                       and e.get("function_id") in functions}
    pool = sorted(set(domain) | framework_roots) if framework_roots else (domain or roots or list(functions))

    def score(fid):
        f = functions[fid]
        c = f.get("complexity")
        complexity = c if isinstance(c, (float, int)) else 0
        ref = f.get("source") or {}
        loc = max(0, int(ref.get("end_line") or 0) - int(ref.get("start_line") or 0))
        return (fid not in framework_roots if framework_roots else False, -complexity, distances.get(fid, 999), -loc, fid)

    results = []
    for fid in sorted(pool, key=score)[:5]:
        f = functions[fid]
        summary = f.get("summary") if isinstance(f.get("summary"), dict) else {}
        results.append({
            "function_id": fid, "name": f.get("qualified_name"),
            "purpose": summary.get("purpose"),
            "reported_inputs": summary.get("inputs"),
            "reported_outputs": summary.get("outputs"),
            "description_origin": "llm_summary_unverified" if summary else "none",
            "source": f.get("source"),
            "static_entry_distance": distances.get(fid),
            "complexity": f.get("complexity"),
            "selection_status": "entry_reachable_candidate" if fid in distances
                                else "complexity_ranked_candidate",
        })
    return results, {
        "resolved_entry_functions": roots,
        "statically_reachable_functions": len(distances),
        "total_indexed_functions": len(functions),
        "note": "Only resolved lexical call candidates were traversed; this is not runtime reachability proof.",
    }


def build_system_profile(evidence, output_path=None):
    if evidence.get("schema_version") != "1.0":
        raise ValueError("Unsupported architecture evidence schema; expected version 1.0")
    technologies = technology_profile(evidence)
    primary, alternatives = classify_system(evidence, technologies)
    operations, reachability = operation_candidates(evidence)
    capabilities = []
    for category, label in CAPABILITY_NAMES.items():
        matching = [t for t in technologies if t["category"] == category]
        if matching:
            capabilities.append({"name": label, "status": "import_based_candidate",
                                 "technologies": [t["name"] for t in matching],
                                 "source_refs": dedup_refs([r for t in matching for r in t["source_refs"]])})
    pattern_hints = [
        {"name": p.get("name"), "claim": p.get("claim"),
         "source_pattern_id": p.get("id"), "matched_entity_id": p.get("matched_entity_id"),
         "origin": p.get("origin", "llm_inference"), "verified": False}
        for p in evidence.get("pattern_findings", [])
        if p.get("category") == "architectural_patterns"
    ]
    runtime = evidence.get("runtime_evidence") or {}
    call_counts = Counter(c.get("status", "unknown") for c in evidence.get("call_sites", []))
    document = {
        "schema_version": "1.0",
        "evidence_snapshot": evidence.get("snapshot", {}),
        "profile": {"primary_system_type": primary, "system_type_candidates": alternatives,
                    "classification_method": "deterministic_rules_from_imports_and_entry_points"},
        "entry_points": evidence.get("entry_points", []),
        "entry_point_coverage": evidence.get("entry_point_coverage", {}),
        "operation_candidates": operations,
        "operation_selection_coverage": reachability,
        "technology_stack": technologies,
        "capabilities": capabilities,
        "architecture_style_hints": pattern_hints,
        "runtime_and_deployment": {
            "status": "not_established",
            "configuration_scan_status": runtime.get("status", "unknown"),
            "configuration_candidates": runtime.get("configuration_candidates", []),
            "note": "No runtime topology or actual cloud/database services are asserted from imports."
        },
        "coverage": {"evidence": evidence.get("coverage", {}),
                     "call_resolution_breakdown": dict(sorted(call_counts.items()))},
        "limitations": [
            "An observed import is not proof of installation, execution, a deployment, or a service boundary.",
            "System type and capabilities are provisional; mixed repositories may need multiple views.",
            "Operation ranking uses static reachability and complexity, not runtime traces or semantic proof.",
            "Architecture style hints and operation descriptions are unverified static candidates or model interpretations.",
            "Actual infrastructure will be considered in a later configuration-evidence stage.",
        ],
    }
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)
        print(f"  System profile saved → {path}")
    print("  System type:", primary["label"])
    print("  Entry points:", len(document["entry_points"]))
    print("  Operation candidates:", len(operations))
    print("  Technology imports:", ", ".join(t["name"] for t in technologies) or "none classified")
    print("  Deployment:", document["runtime_and_deployment"]["status"])
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    args = parser.parse_args()
    root = args.run_dir / "codemap"
    evidence = json.loads((root / "architecture_evidence.json").read_text(encoding="utf-8"))
    build_system_profile(evidence, output_path=root / "system_profile.json")


if __name__ == "__main__":
    main()

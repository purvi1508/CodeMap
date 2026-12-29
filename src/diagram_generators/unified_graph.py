"""Source-backed, language-neutral dependency and call graphs.

This module consumes code_model.json from language_scan (or a ProjectCodeModel
in memory). It never re-parses source, invokes an LLM, or guesses a call target.
The graph bundle is lossless with respect to import and call observations.
Visual pages are bounded without discarding edges; each logical edge belongs to
exactly one page, while its endpoint nodes may recur on several pages.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

from ..analyzers.language_models import (
    CallFact, ImportFact, ModuleFact, ProjectCodeModel, SourceFile,
    SourceSpan, SymbolFact, SCHEMA_VERSION,
)

GRAPH_SCHEMA_VERSION = "1.0"
GRAPH_IDS = ("dependencies", "module_calls", "call_graph")
GRAPH_TITLES = {
    "dependencies": "Module dependencies",
    "module_calls": "Module-level calls",
    "call_graph": "Function-level call graph",
}
LANGUAGE_NAMES = {"python": "Python", "javascript": "JavaScript",
                  "typescript": "TypeScript", "java": "Java", "go": "Go"}
CALLABLE_KINDS = {"function", "method", "constructor", "initializer"}
DEFAULT_PAGE_NODES = 24
DEFAULT_PAGE_EDGES = 40

LIMITATIONS = [
    "Static observations and resolution candidates only; not an execution trace.",
    "No new target resolution or cross-language service calls are inferred.",
    "Unresolved imports may be internal, external, dynamic, or unmodeled; only the parser's standard_library classification is shown as such.",
    "Unresolved call nodes represent a spelling in one caller, not a verified function or external service.",
    "Module-level calls aggregate resolved call candidates only, including same-file calls; unresolved calls remain in call_graph.",
    "Duplicate observations are counted individually, including repeated calls on the same source line.",
    "All graph edges and isolated nodes are preserved in the saved bundle and page plan. Endpoint nodes may recur on different pages.",
    "Coverage is constrained by the original language adapters and ingested snapshot.",
]


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _id(prefix, *parts):
    return prefix + hashlib.sha256(_canonical(parts).encode("utf-8")).hexdigest()[:32].upper()


def _span(record):
    return SourceSpan(**record)


def model_from_dict(doc):
    """Round-trip the previous step's exact schema; reject inconsistent input.

    In particular, do not trust a separately edited coverage field or target
    reference. The ProjectCodeModel validator checks spans and relationships.
    """
    if not isinstance(doc, dict) or doc.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported code model schema")
    try:
        if type(doc["other_ingested_files"]) is not int or doc["other_ingested_files"] < 0:
            raise ValueError("Invalid other_ingested_files count")
        model = ProjectCodeModel(
            files=tuple(SourceFile(**f) for f in doc["files"]),
            modules=tuple(ModuleFact(**m) for m in doc["modules"]),
            symbols=tuple(SymbolFact(**{**s, "source": _span(s["source"]),
                                        "bases": tuple(s["bases"])}) for s in doc["symbols"]),
            imports=tuple(ImportFact(**{**i, "source": _span(i["source"])}) for i in doc["imports"]),
            calls=tuple(CallFact(**{**c, "source": _span(c["source"])}) for c in doc["calls"]),
            adapters=doc["adapters"], other_ingested_files=doc["other_ingested_files"],
            limitations=tuple(doc["limitations"]),
        )
        if model.to_dict() != doc:
            raise ValueError("Code model JSON does not match its declared schema or coverage")
    except (TypeError, KeyError, AttributeError, IndexError) as exc:
        raise ValueError("Malformed code model") from exc
    return model


def read_model(path):
    return model_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def _fact_records(prefix, facts):
    """Create stable occurrence IDs, even for identical observations."""
    counts = Counter(_canonical(asdict(fact)) for fact in facts)
    for encoded in sorted(counts):
        fact = json.loads(encoded)
        for ordinal in range(1, counts[encoded] + 1):
            yield _id(prefix, fact, ordinal), fact


def _node(ident, kind, language, title, *, module_id=None, symbol_id=None,
          source_refs=(), details=None):
    return {"id": ident, "kind": kind, "language": language, "title": title,
            "module_id": module_id, "symbol_id": symbol_id,
            "source_refs": list(source_refs), "details": details or {}}


class _Graph:
    def __init__(self, ident):
        self.ident = ident
        self.nodes = {}
        self.edges = defaultdict(list)

    def add_node(self, node):
        previous = self.nodes.setdefault(node["id"], node)
        if previous != node:
            raise ValueError("Graph node identity collision")
        return node["id"]

    def add_edge(self, source, target, kind, fact_id):
        self.edges[(source, target, kind)].append(fact_id)

    def finish(self):
        edges = []
        for (source, target, kind), ids in sorted(self.edges.items()):
            if source not in self.nodes or target not in self.nodes:
                raise ValueError("Missing graph endpoint")
            if len(set(ids)) != len(ids):
                raise ValueError("Repeated occurrence ID in aggregated edge")
            edges.append({"id": _id("E", self.ident, source, target, kind),
                          "source": source, "target": target, "kind": kind,
                          "observation_count": len(ids), "fact_ids": sorted(ids)})
        nodes = sorted(self.nodes.values(), key=lambda n: n["id"])
        counts = {"nodes": len(nodes), "edges": len(edges),
                  "observations": sum(e["observation_count"] for e in edges)}
        return {"id": self.ident, "title": GRAPH_TITLES[self.ident],
                "nodes": nodes, "edges": edges, "counts": counts}


def build_unified_graphs(model: ProjectCodeModel):
    """Build three related graph projections from the same source model."""
    model.validate()
    modules = {m.id: m for m in model.modules}
    symbols = {s.id: s for s in model.symbols}
    dep, modcalls, calls = (_Graph(ident) for ident in GRAPH_IDS)
    module_nodes, symbol_nodes = {}, {}
    for m in model.modules:
        ident = _id("M", m.id)
        module_nodes[m.id] = ident
        n = _node(ident, "module", m.language, m.path, module_id=m.id,
                  source_refs=[{"file": m.path}], details={"module_name": m.name})
        dep.add_node(n)
        modcalls.add_node(n)

    def symbol_node(sid):
        if sid not in symbol_nodes:
            s = symbols[sid]
            m = modules[s.module_id]
            ident = _id("S", sid)
            symbol_nodes[sid] = calls.add_node(_node(
                ident, "symbol", m.language, s.qualified_name,
                module_id=m.id, symbol_id=s.id, source_refs=[asdict(s.source)],
                details={"symbol_kind": s.kind, "name": s.name, "path": m.path,
                         "is_async": s.is_async, "owner_id": s.owner_id}))
        return symbol_nodes[sid]

    for s in model.symbols:
        if s.kind in CALLABLE_KINDS:
            symbol_node(s.id)

    imports = {}
    all_calls = {}
    for fid, fact in _fact_records("I", model.imports):
        imports[fid] = fact
        importer = modules[fact["module_id"]]
        source = module_nodes[importer.id]
        status = fact["status"]
        if status == "resolved_static_candidate":
            target_module = modules[fact["target_module_id"]]
            if target_module.language != importer.language:
                raise ValueError("Cross-language import target is unsupported by the source model")
            target = module_nodes[target_module.id]
            kind = "resolved_import"
        else:
            # Unresolved spellings stay importer-scoped. Two './util' imports
            # from different directories must never become a shared dependency.
            # Standard-library classifications can be grouped by language/spelling.
            scope = None if status == "standard_library" else importer.id
            specifier = fact["specifier"]
            kind = "standard_library_import" if status == "standard_library" else "unresolved_import"
            target = dep.add_node(_node(
                _id("U", kind, importer.language, scope, specifier), kind,
                importer.language, specifier or "(empty import specifier)",
                module_id=scope, details={"specifier": specifier,
                                          "resolution_status": status}))
        dep.add_edge(source, target, kind, fid)

    for fid, fact in _fact_records("C", model.calls):
        all_calls[fid] = fact
        caller = symbols[fact["caller_id"]]
        caller_module = modules[caller.module_id]
        source = symbol_node(caller.id)
        if fact["status"] == "resolved_static_candidate":
            callee = symbols[fact["target_id"]]
            target_module = modules[callee.module_id]
            if target_module.language != caller_module.language:
                raise ValueError("Cross-language call target is unsupported by the source model")
            target = symbol_node(callee.id)
            calls.add_edge(source, target, "resolved_call", fid)
            modcalls.add_edge(module_nodes[caller.module_id],
                              module_nodes[callee.module_id], "resolved_call", fid)
        else:
            expression = fact["expression"]
            target = calls.add_node(_node(
                _id("U", "call", caller.id, expression), "unresolved_call",
                caller_module.language, expression, module_id=caller.module_id,
                details={"expression": expression, "caller_id": caller.id,
                         "resolution_status": "unresolved"}))
            calls.add_edge(source, target, "unresolved_call", fid)

    graphs = {g.ident: g.finish() for g in (dep, modcalls, calls)}
    resolved_calls = sum(f["status"] == "resolved_static_candidate" for f in all_calls.values())
    resolved_imports = sum(f["status"] == "resolved_static_candidate" for f in imports.values())
    standard_imports = sum(f["status"] == "standard_library" for f in imports.values())
    bundle = {
        "schema_version": GRAPH_SCHEMA_VERSION,
        "code_model_fingerprint": model.fingerprint(),
        "runtime_verified": False, "coverage": model.coverage,
        "source_model_limitations": list(model.limitations),
        "limitations": list(LIMITATIONS),
        "facts": {"imports": imports, "calls": all_calls},
        "graphs": graphs,
        "metrics": {
            "import_observations": len(imports),
            "resolved_import_candidates": resolved_imports,
            "standard_library_imports": standard_imports,
            "unresolved_imports": len(imports) - resolved_imports - standard_imports,
            "call_observations": len(all_calls),
            "resolved_call_candidates": resolved_calls,
            "unresolved_calls": len(all_calls) - resolved_calls,
        },
    }
    _check_conservation(bundle)
    return bundle


def _check_conservation(bundle):
    """Each graph projection must account for its exact source observations."""
    facts = bundle["facts"]
    expected = {
        "dependencies": set(facts["imports"]),
        "module_calls": {fid for fid, f in facts["calls"].items()
                         if f["status"] == "resolved_static_candidate"},
        "call_graph": set(facts["calls"]),
    }
    for ident, graph in bundle["graphs"].items():
        actual = Counter(fid for e in graph["edges"] for fid in e["fact_ids"])
        if set(actual) != expected[ident] or any(n != 1 for n in actual.values()):
            raise ValueError(f"{ident}: import/call observations were lost or duplicated")
        if any(e["observation_count"] != len(e["fact_ids"]) for e in graph["edges"]):
            raise ValueError(f"{ident}: wrong edge observation count")


def validate_bundle(bundle, model):
    """Verify a saved bundle against its authoritative input model."""
    if bundle != build_unified_graphs(model):
        raise ValueError("Graph bundle differs from the source model")
    return True


def _page_budgets(max_nodes, max_edges):
    if type(max_nodes) is not int or not 2 <= max_nodes <= 60:
        raise ValueError("Page node limit must be between 2 and 60")
    if type(max_edges) is not int or not 1 <= max_edges <= 100:
        raise ValueError("Page edge limit must be between 1 and 100")


def paginate_graph(graph, *, max_nodes=DEFAULT_PAGE_NODES, max_edges=DEFAULT_PAGE_EDGES):
    """Stable bounded pages. Prefer placing edges from the same caller together."""
    _page_budgets(max_nodes, max_edges)
    nodes = {n["id"]: n for n in graph["nodes"]}
    def order(nid):
        n = nodes[nid]
        return (n["language"], n["module_id"] or "", n["title"], nid)
    edges = sorted(graph["edges"], key=lambda e: (order(e["source"]), order(e["target"]), e["kind"], e["id"]))
    pages, page_nodes, page_edges = [], set(), []
    covered = set()
    def flush():
        nonlocal page_nodes, page_edges
        if not page_nodes:
            return
        page = {"id": f'{graph["id"]}_{len(pages)+1:04d}', "graph_id": graph["id"],
                "node_ids": sorted(page_nodes, key=order),
                "edge_ids": [e["id"] for e in page_edges]}
        pages.append(page)
        covered.update(page_nodes)
        page_nodes, page_edges = set(), []
    for e in edges:
        endpoints = {e["source"], e["target"]}
        if len(page_nodes | endpoints) > max_nodes or len(page_edges) >= max_edges:
            flush()
        page_nodes.update(endpoints)
        page_edges.append(e)
    # Use spare space in the final edge page for isolated source units.
    # A small graph should not get an unnecessary extra page.
    for ident in sorted(set(nodes) - covered - page_nodes, key=order):
        if len(page_nodes) >= max_nodes:
            flush()
        page_nodes.add(ident)
    flush()
    return pages


def validate_pages(graph, pages, *, max_nodes=DEFAULT_PAGE_NODES, max_edges=DEFAULT_PAGE_EDGES):
    _page_budgets(max_nodes, max_edges)
    nodes = {n["id"] for n in graph["nodes"]}
    edges = {e["id"]: e for e in graph["edges"]}
    seen_nodes, seen_edges, page_ids = set(), Counter(), set()
    for p in pages:
        if p["graph_id"] != graph["id"] or p["id"] in page_ids:
            raise ValueError("Wrong graph or duplicate page ID")
        page_ids.add(p["id"])
        n, e = set(p["node_ids"]), p["edge_ids"]
        if not n or len(n) != len(p["node_ids"]) or not n <= nodes or len(n) > max_nodes or len(e) > max_edges:
            raise ValueError("Invalid page nodes or budget")
        for eid in e:
            if eid not in edges or not {edges[eid]["source"], edges[eid]["target"]} <= n:
                raise ValueError("Missing page edge endpoint")
        seen_nodes.update(n)
        seen_edges.update(e)
    if seen_nodes != nodes or seen_edges != Counter({eid: 1 for eid in edges}):
        raise ValueError("Pages do not preserve every node and edge exactly as required")
    return True


def _display(value, limit=180):
    # The raw value stays in the graph bundle. Display strings are bounded and
    # control characters are stripped before passing to the existing renderer.
    text = " ".join("".join(c if c.isprintable() else " " for c in str(value)).split())
    return text if len(text) <= limit else text[:limit-1] + "…"


def _view_node(n, incident_refs):
    kind, lang, details = n["kind"], n["language"], n["details"]
    label = LANGUAGE_NAMES.get(lang, lang)
    if kind == "module":
        view_kind, subtitle, icon = "module_group", label, lang
        description = f'{label} source file {n["title"]}; declared module/package: {details["module_name"]}'
    elif kind == "symbol":
        view_kind = "process"
        subtitle = f'{label} · {details["symbol_kind"]} · {details["path"]}'
        description = f'{n["title"]} — {subtitle}'
        icon = "code"
    else:
        view_kind, icon = "integration", "connector"
        subtitle = ("Standard library import" if kind == "standard_library_import" else
                    "Unresolved import" if kind == "unresolved_import" else "Unresolved call")
        description = f'{label} · {subtitle}: {n["title"]}. This is not a confirmed target.'
    refs = n["source_refs"] or incident_refs
    return {"id": n["id"], "kind": view_kind, "title": _display(n["title"], 80),
            "subtitle": _display(subtitle, 100), "description": _display(description, 500),
            "icon_key": icon, "source_refs": refs,
            "source_ids": [n["symbol_id"] or n["module_id"]] if n["symbol_id"] or n["module_id"] else [],
            "evidence_status": "unresolved" if kind.startswith("unresolved") else
                               "standard_library" if kind == "standard_library_import" else "static_source",
            "details": {"graph_node_kind": kind, **details},
            "technology_badges": []}


def _refs(items):
    # For visual explanations de-duplicate locations; occurrence identity and
    # multiplicity are retained separately in fact_ids plus unified_graph.json.
    rows = {(_canonical(f["source"])): f["source"] for f in items}
    return [rows[k] for k in sorted(rows)]


def build_graph_view_plan(bundle, project_name="CodeMap source inventory", *,
                          max_nodes=DEFAULT_PAGE_NODES, max_edges=DEFAULT_PAGE_EDGES):
    """Adapt graph pages to CodeMap's existing Graphviz architecture renderer."""
    views, catalog = [], {}
    labels = {"resolved_import": ("static_import_candidate", "Import"),
              "standard_library_import": ("static_import_candidate", "Stdlib import"),
              "unresolved_import": ("unresolved_import", "Unresolved import"),
              "resolved_call": ("static_call_candidate", "Call candidate"),
              "unresolved_call": ("unresolved_call", "Unresolved call")}
    facts = bundle["facts"]
    for gid in GRAPH_IDS:
        graph = bundle["graphs"][gid]
        pages = paginate_graph(graph, max_nodes=max_nodes, max_edges=max_edges)
        validate_pages(graph, pages, max_nodes=max_nodes, max_edges=max_edges)
        catalog[gid] = pages
        node_map = {n["id"]: n for n in graph["nodes"]}
        edges = {e["id"]: e for e in graph["edges"]}
        collection = facts["imports" if gid == "dependencies" else "calls"]
        for index, page in enumerate(pages, 1):
            view_edges, source_refs = [], defaultdict(list)
            for eid in page["edge_ids"]:
                item = edges[eid]
                kind, label = labels[item["kind"]]
                refs = _refs(collection[fid] for fid in item["fact_ids"])
                source_refs[item["target"]].extend(refs)
                view_edges.append({"source": item["source"], "target": item["target"],
                                   "kind": kind, "label": f'{label} ×{item["observation_count"]}',
                                   "source_refs": refs, "source_ids": item["fact_ids"],
                                   "details": {"graph_edge_id": eid, "observation_count": item["observation_count"],
                                               "resolution_kind": item["kind"]},
                                   "runtime_observed": False})
            view_nodes = []
            language_groups = defaultdict(list)
            for nid in page["node_ids"]:
                n = node_map[nid]
                view_nodes.append(_view_node(n, source_refs[nid]))
                bucket = (n["language"], n["kind"] not in {"module", "symbol"})
                language_groups[bucket].append(nid)
            groups = [{"id": _id("G", page["id"], lang, references),
                       "title": LANGUAGE_NAMES.get(lang, lang) + ((" · Import references" if gid == "dependencies" else " · Unresolved calls") if references else " · Source"),
                       "kind": "logical_boundary", "node_ids": ids}
                      for (lang, references), ids in sorted(language_groups.items())]
            note = "All edges on this page are static observations or resolution candidates; arrows are not runtime order."
            if gid == "module_calls":
                note += " Unresolved calls are retained in the function-level graph, not assigned to destination modules."
            views.append({"id": page["id"], "title": f'{GRAPH_TITLES[gid]} — {index}/{len(pages)}',
                          "kind": "unified_graph", "purpose": GRAPH_TITLES[gid], "note": note,
                          "direction": "LR", "detail_level": "drilldown" if len(pages) > 1 else "overview",
                          "render_policy": "drilldown" if len(pages) > 1 else "overview",
                          "nodes": view_nodes, "edges": view_edges, "groups": groups,
                          "counts": {"nodes": len(view_nodes), "edges": len(view_edges), "groups": len(groups)}})
    plan = {"schema_version": "1.0", "project_name": _display(project_name, 90),
            "evidence_snapshot": {"code_model_fingerprint": bundle["code_model_fingerprint"]},
            "runtime_verified": False, "views": views, "omitted_views": [],
            "analysis_notes": {"limitations": bundle["limitations"],
                               "source_model_limitations": bundle["source_model_limitations"]}}
    return plan, catalog


def _write_json(path, data):
    # The output directory is created exclusively for this run, and writes
    # never overwrite a previous run's graph artifacts.
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--code-model", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True, help="Fresh directory (must not exist)")
    p.add_argument("--project-name", default="CodeMap source inventory")
    p.add_argument("--max-nodes", type=int, default=DEFAULT_PAGE_NODES)
    p.add_argument("--max-edges", type=int, default=DEFAULT_PAGE_EDGES)
    p.add_argument("--render", action="store_true", help="Render selected Graphviz pages")
    p.add_argument("--render-pages-per-graph", type=int, default=3,
                   help="Maximum automatically rendered pages per graph; all pages are always saved")
    p.add_argument("--page", action="append", help="Render a specific page ID (repeatable, overrides automatic limit)")
    args = p.parse_args(argv)
    try:
        if args.page and not args.render:
            raise ValueError("--page requires --render")
        if not 1 <= args.render_pages_per_graph <= 100:
            raise ValueError("Render-page limit must be between 1 and 100")
        model = read_model(args.code_model)
        bundle = build_unified_graphs(model)
        plan, catalog = build_graph_view_plan(bundle, args.project_name,
                                               max_nodes=args.max_nodes, max_edges=args.max_edges)
        all_pages = [page["id"] for gid in GRAPH_IDS for page in catalog[gid]]
        chosen = (
            list(dict.fromkeys(args.page)) if args.page else
            [page["id"] for gid in GRAPH_IDS for page in catalog[gid][:args.render_pages_per_graph]]
        ) if args.render else []
        if not set(chosen) <= set(all_pages):
            raise ValueError("Requested page does not exist")
        out = args.output_dir
        out.mkdir(parents=True, exist_ok=False)
        _write_json(out / "unified_graph.json", bundle)
        _write_json(out / "graph_view_plan.json", plan)
        coverage = model.coverage
        partial_coverage = (coverage["unsupported_code_files"] or coverage["unparsed_supported_files"])
        manifest = {"schema_version": GRAPH_SCHEMA_VERSION,
                    "graph_status": "empty" if not model.modules else "partial_coverage" if partial_coverage else "complete",
                    "code_model_fingerprint": bundle["code_model_fingerprint"],
                    "page_budgets": {"max_nodes": args.max_nodes, "max_edges": args.max_edges},
                    "graphs": {gid: {"counts": bundle["graphs"][gid]["counts"],
                                     "page_count": len(catalog[gid]),
                                     "pages": catalog[gid]} for gid in GRAPH_IDS},
                    "render_requested": chosen,
                    "not_requested_for_render": [pid for pid in all_pages if pid not in chosen],
                    "render_status": "not_requested" if not args.render else ("no_pages" if not chosen else "pending")}
        # Publish a manifest before rendering so a failed environment does not
        # destroy or conceal the valid graph JSON and complete page directory.
        manifest_path = out / "graph_manifest.json"
        _write_json(manifest_path, manifest)
        for gid in GRAPH_IDS:
            c = bundle["graphs"][gid]["counts"]
            print(f"  {gid:<15}: {c['nodes']} nodes, {c['edges']} edges, "
                  f"{c['observations']} observations, {len(catalog[gid])} pages")
        print(f"  Parsed source files: {coverage['parsed_code_files']}/{coverage['detected_code_files']}")
        if partial_coverage:
            print("  Partial source coverage; inspect code_model.json file outcomes.")
        print(f"  Resolved call candidates: {bundle['metrics']['resolved_call_candidates']}")
        print(f"  Unresolved calls: {bundle['metrics']['unresolved_calls']}")
        print("  LLM calls: 0")
        print(f"  Graph data → {out / 'unified_graph.json'}")
        if chosen:
            # Lazy import: static graph generation itself needs no Graphviz or Pillow.
            try:
                from ..ai.architecture_renderer import render_architecture
                result = render_architecture(plan, out / "rendered", views=chosen, format="both")
                manifest["render_status"] = ("partial" if any(v["status"] != "rendered" for v in result["views"])
                                             else "rendered")
                manifest["render_manifest"] = "rendered/render_manifest.json"
                manifest["render_results"] = [{"view_id": v["view_id"], "status": v["status"], "files": v["files"]}
                                              for v in result["views"]]
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                manifest["render_status"] = "failed"
                manifest["render_error"] = str(exc)
                print(f"  Rendering failed; complete graph data retained: {exc}", file=sys.stderr)
            # Only replace the manifest belonging to this new run.
            temp = manifest_path.with_suffix(".json.tmp")
            _write_json(temp, manifest)
            temp.replace(manifest_path)
            if manifest["render_status"] in {"failed", "partial"}:
                return 1
        print(f"  Page manifest → {manifest_path}")
        return 0 if model.modules else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"  Unified graph generation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

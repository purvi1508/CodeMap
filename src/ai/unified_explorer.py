"""V2.9: single-file offline application explorer over verified V2.1–V2.8 artifacts."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from .code_knowledge_graph import audit, digest, load_models, read, write, identity
from .call_resolution import project_graph, verify as verify_resolution
from .operation_journeys import verify_model as verify_journeys
from .interprocedural_dataflow import verify_model as verify_dataflow
from .state_effects import verify_model as verify_effects
from .infrastructure_intelligence import verify_model as verify_infra
from .semantic_architecture import verify_report

SCHEMA = "2.9"
LIMITATIONS = [
    "Static candidates, not a runtime trace. No target code or infrastructure is executed.",
    "LLM interpretations have citation membership checks, not independent semantic verification.",
    "Logical components are inferred groups; edges are grouped source observations, not verified service traffic.",
    "Operation and data paths are bounded witnesses, not complete or chronological executions. Local data symbols can merge assignments.",
    "Unresolved calls, excluded files, unmodeled data, and unsupported deployment declarations remain analysis gaps.",
    "The HTML contains repository identifiers, existing descriptions, source coordinates, expressions and redacted semantic excerpts. Treat it as private; redaction is not a confidentiality guarantee.",
    "Graph canvases are paginated for readability; matching edges across pages remain accessible in the relationship list.",
]


def select(record, *keys):
    return {k: record[k] for k in keys if k in record}


def unique_map(rows, key="id"):
    out = {r[key]: r for r in rows}
    if len(out) != len(rows):
        raise ValueError("Duplicate explorer identifier")
    return out


def verified_inputs(ing, docs, names, g, r, c, j, d, e, infra, sem):
    graph_report = audit(g, docs, names)
    reports = {
        "graph": graph_report,
        "resolution": verify_resolution(ing, docs, g, r, c),
        "journeys": verify_journeys(ing, docs, g, r, c, j),
        "dataflow": verify_dataflow(ing, docs, g, r, c, j, d),
        "effects": verify_effects(ing, docs, g, r, c, j, d, e),
        "infrastructure": verify_infra(ing, docs, g, infra, j, e)
        if "journey_context" in infra else verify_infra(ing, docs, g, infra),
        "semantic": verify_report(ing, docs, g, r, c, j, d, e, infra, sem),
    }
    return reports


def build_model(docs, g, r, c, j, d, e, infra, sem, reports, project_name):
    """Deterministic display projection. No new call/data/infrastructure inference."""
    projected = project_graph(g, r)
    nodes = []
    for n in projected["nodes"]:
        item = select(n, "id", "kind", "key", "label", "status", "provenance", "source_refs")
        a = n["attributes"]
        if n["kind"] == "component":
            item["description"] = a.get("responsibility") or a.get("description")
            item["role"] = a.get("role")
        if n["kind"] == "function":
            summary = a.get("summary")
            item["description"] = summary.get("purpose") if isinstance(summary, dict) else None
        nodes.append(item)
    edges = [select(x, "id", "kind", "source", "target", "status", "source_refs", "provenance")
             for x in projected["edges"]]
    ns = unique_map(nodes)
    es = unique_map(edges)
    ownership, module = {}, {}
    for x in edges:
        if x["kind"] == "OWNS_MODULE":
            ownership[x["target"]] = x["source"]
        elif x["kind"] in {"DECLARES_FUNCTION", "DECLARES_CLASS"}:
            module[x["target"]] = x["source"]
    for n in nodes:
        nid = n["id"]
        n["module_id"] = module.get(nid)
        n["component_id"] = ownership.get(module.get(nid, nid))
    grouped = defaultdict(list)
    for x in edges:
        if x["kind"] not in {"CALLS_STATIC", "IMPORTS_STATIC"}:
            continue
        a, b = (ns[x[k]]["component_id"] for k in ("source", "target"))
        if a and b and a != b:
            grouped[(a, b, x["kind"])].append(x["id"])
    aggregates = [{"id": identity("explorer_component_link", [a, b, k]),
                   "source": a, "target": b, "kind": k, "edge_ids": sorted(ids)}
                  for (a, b, k), ids in sorted(grouped.items())]
    df = unique_map(d["journeys"], "root_function_id")
    ef = unique_map(e["journeys"], "root_function_id")
    inf = unique_map(infra.get("journey_context", {}).get("operations", []), "root_function_id")
    sections = unique_map(sem["evidence_plan"]["sections"])
    results = unique_map(sem["results"], "section_id")
    operations = []
    for i, journey in enumerate(j["journeys"], 1):
        root = journey["root_function_id"]
        sid = "operation-" + str(i)
        if sections[sid]["title"] != journey["root_function_key"]:
            raise ValueError("Semantic operation identity mismatch")
        operations.append({
            **select(journey, "root_function_id", "root_function_key", "selection_reason",
                     "functions", "call_links", "boundaries", "integrations",
                     "static_path_witnesses", "components", "component_links", "coverage", "entry_declarations"),
            "section_id": sid, "data": df[root], "effects": ef[root],
            "deployment": inf.get(root),
        })
    # Keep source-anchored records, not raw source files or whole original
    # graph attributes. Existing expressions/CFG labels can contain literals.
    graph = {"nodes": nodes, "edges": edges, "component_links": aggregates}
    data = {k: d[k] for k in ("nodes", "edges", "calls", "local_boundaries", "unmodeled_lexical_sites", "coverage")}
    effects = {"observations": e["effects"], "scope_omissions": e["scope_omissions"], "coverage": e["coverage"]}
    model = {
        "schema_version": SCHEMA, "project_name": project_name,
        "snapshot": docs["evidence"]["snapshot"],
        "runtime_verified": False, "semantic_claims_verified": False,
        "input_digests": {k: digest(v) for k, v in zip(
            ("graph", "resolution", "catalog", "journeys", "dataflow", "effects", "infrastructure", "semantic"),
            (g, r, c, j, d, e, infra, sem))},
        "graph": graph, "operations": operations, "operation_selection": j["selection"],
        "operation_candidates": [select(x, "function_id", "function_key", "category", "score", "component_title", "entry_declaration_ids", "metrics") for x in c["candidates"]],
        "entry_declarations": c["declarations"],
        "data": data, "effects": effects, "infrastructure": infra,
        "semantic": {"sections": list(sections.values()), "results": list(results.values()),
                     "evidence": sem["evidence_plan"]["evidence"]},
        "profile": docs["profile"]["profile"]["primary_system_type"],
        "technology": docs["profile"]["technology_stack"],
        "quality": reports, "limitations": LIMITATIONS,
        "upstream_limitations": {k: v.get("limitations", []) for k, v in
            (("journeys", j), ("data", d), ("effects", e), ("infrastructure", infra), ("semantic", sem))},
        "coverage": {"components": sum(n["kind"] == "component" for n in nodes),
                     "modules": len(ownership), "functions": sum(n["kind"] == "function" for n in nodes),
                     "classes": sum(n["kind"] == "class" for n in nodes),
                     "graph_nodes": len(nodes), "graph_edges": len(edges),
                     "component_relationships": len(aggregates),
                     "operations": len(operations), "operation_candidates": len(c["candidates"]), "entry_declarations": len(c["declarations"]), "resolved_call_candidates": r["coverage"]["combined_resolved_candidates"],
                     "remaining_unresolved": r["coverage"]["remaining_unresolved"],
                     "data_dependencies": len(d["edges"]), "effects": len(e["effects"]),
                     "semantic_sections": len(sections), "evidence_records": len(sem["evidence_plan"]["evidence"])}
    }
    validate_links(model)
    return model


def validate_links(m):
    ns = unique_map(m["graph"]["nodes"]); es = unique_map(m["graph"]["edges"])
    ds = unique_map(m["data"]["nodes"]); de = unique_map(m["data"]["edges"])
    effects = unique_map(m["effects"]["observations"])
    ins = unique_map(m["infrastructure"]["nodes"]); ie = unique_map(m["infrastructure"]["relationships"])
    evidence = m["semantic"]["evidence"]; sections = unique_map(m["semantic"]["sections"])
    def check(ok, reason):
        if not ok:
            raise ValueError("Invalid explorer reference: " + reason)
    for rows, nodes in ((es, ns), (de, ds), (ie, ins)):
        for x in rows.values():
            check(x["source"] in nodes and x["target"] in nodes, "edge endpoint")
    for a in m["graph"]["component_links"]:
        check(bool(a["edge_ids"]), "empty aggregate")
        for k in a["edge_ids"]:
            x = es[k]
            check(x["kind"] == a["kind"] and ns[x["source"]]["component_id"] == a["source"]
                  and ns[x["target"]]["component_id"] == a["target"], "aggregate membership")
    def path(start, ids, edges, endpoint=None):
        cursor = start
        for k in ids:
            edge = edges[k]
            check(edge["source"] == cursor, "path continuity")
            cursor = edge["target"]
        if endpoint is not None:
            check(cursor == endpoint, "path endpoint")
        return cursor
    for x in m["operation_candidates"]:
        check(x["function_id"] in ns and ns[x["function_id"]]["kind"] == "function", "operation catalog")
    for x in m["entry_declarations"]:
        check(x["declaration_id"] in ns and set(x["handler_ids"]) <= set(ns), "entry declaration")
    for j in m["operations"]:
        root = j["root_function_id"]
        fns = unique_map(j["functions"], "function_id")
        check(root in fns and set(fns) <= set(ns), "operation functions")
        check(j["section_id"] in sections, "operation interpretation")
        for x in j["call_links"]:
            a = es[x["edge_id"]]
            check(a["source"] == x["caller_id"] and a["target"] == x["callee_id"] and a["kind"] == "CALLS_STATIC", "call link")
        for x in j["static_path_witnesses"]:
            path(root, x["edge_ids"], es, x["target_function_id"])
        for x in j["data"]["trace_witnesses"]:
            check(x["start_node"] in ds, "data start")
            path(x["start_node"], x["edge_ids"], de, x["end_node"])
        for x in j["effects"]["impacts"]:
            check(x["effect_id"] in effects, "effect observation")
            path(root, x["call_path_edge_ids"], es, x["function_id"])
        for x in j["effects"]["input_witnesses"]:
            end = path(x["origin_node"], x["edge_ids"], de)
            check(end == x["input_node"] and end in effects[x["effect_id"]]["data_input_node_ids"], "effect input")
    for s in sections.values():
        check(all(x in evidence for x in s["evidence_ids"]), "section evidence")
    for x in m["semantic"]["results"]:
        check(x["section_id"] in sections, "result section")
        for claim in x["claims"]:
            check(set(claim["evidence_ids"]) <= set(evidence), "claim citation")


def html_page(model):
    # JSON is inert script data. Escape all markup-significant characters;
    # frontend only uses textContent / safe DOM construction, never innerHTML.
    payload = json.dumps(model, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    template = Path(__file__).with_name("unified_explorer.html").read_text(encoding="utf-8")
    if template.count("__CODEMAP_DATA__") != 1:
        raise ValueError("Explorer template placeholder mismatch")
    return template.replace("__CODEMAP_DATA__", payload)


def quality(m):
    return {"status": "passed_with_warnings" if any(
        q["status"] != "passed" for q in m["quality"].values()) else "passed",
        "runtime_verified": False, "semantic_claims_verified": False,
        "additional_llm_requests": 0, "model_sha256": digest(m),
        "html_sha256": __import__("hashlib").sha256(html_page(m).encode()).hexdigest(),
        "coverage": m["coverage"], "upstream_statuses": {k: v["status"] for k, v in m["quality"].items()},
        "checks": ["upstream_reconstruction", "typed_endpoints", "aggregate_membership",
                   "path_continuity", "citation_membership", "deterministic_display_reconstruction"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for action in ("build", "verify"):
        a = sub.add_parser(action)
        for flag in ("source", "run-dir", "graph", "resolution-dir", "journey-dir",
                     "flow-dir", "effects-dir", "infra-dir", "semantic-dir", "output-dir"):
            a.add_argument("--" + flag, type=Path, required=True)
        a.add_argument("--project-name")
        a.add_argument("--include-tests", action="store_true")
    a = p.parse_args(argv)
    try:
        if not a.source.is_dir():
            raise ValueError("Use exact local source checkout")
        out = a.output_dir.resolve()
        inputs = [a.source, a.run_dir, a.graph.parent, a.resolution_dir, a.journey_dir,
                  a.flow_dir, a.effects_dir, a.infra_dir, a.semantic_dir]
        if any(out == x.resolve() or x.resolve() in out.parents or out in x.resolve().parents for x in inputs):
            raise ValueError("Choose separate output directory outside all input trees")
        if a.command == "build" and out.exists() and (not out.is_dir() or any(out.iterdir())):
            raise ValueError("Choose fresh empty output directory")
        from src.ingest import CodeIngestor
        from src.architecture_pipeline import TEST_IGNORE_PATTERNS
        ing = CodeIngestor(ignore_patterns=set() if a.include_tests else TEST_IGNORE_PATTERNS).ingest(str(a.source))
        docs, names = load_models(a.run_dir / "codemap")
        g = read(a.graph); r = read(a.resolution_dir / "resolution_model.json")
        c = read(a.resolution_dir / "enhanced_capability_model.json")
        j = read(a.journey_dir / "operation_journeys.json"); d = read(a.flow_dir / "interprocedural_dataflow.json")
        e = read(a.effects_dir / "state_effects.json"); infra = read(a.infra_dir / "infrastructure_model.json")
        sem = read(a.semantic_dir / "semantic_architecture.json")
        reports = verified_inputs(ing, docs, names, g, r, c, j, d, e, infra, sem)
        name = a.project_name or a.source.resolve().name
        m = build_model(docs, g, r, c, j, d, e, infra, sem, reports, name)
        q = quality(m); page = html_page(m)
        if a.command == "build":
            out.mkdir(parents=True, exist_ok=True)
            write(out / "explorer_model.json", m)
            (out / "index.html").write_text(page, encoding="utf-8")
            write(out / "explorer_quality.json", q)
        elif (read(out / "explorer_model.json") != m or read(out / "explorer_quality.json") != q
              or (out / "index.html").read_text(encoding="utf-8") != page):
            raise ValueError("Saved explorer differs from reconstructed output")
        print(json.dumps(q, indent=2))
        print("Explorer:", out / "index.html")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("Explorer error:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

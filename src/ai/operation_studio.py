"""V2.11 offline, source-anchored operation studio for an existing V2.9 explorer."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from .code_knowledge_graph import digest, read, write
from .repository_qa import load_explorer, verify as verify_qa

SCHEMA = "2.11"
LIMITS = [
    "Static dependency and call candidates, not runtime execution or chronological sequences.",
    "Each lineage diagram is one retained witness. Distinct witnesses are never joined into a new path.",
    "Local symbols may merge assignments. Opaque origins and incomplete traces do not establish final outputs.",
    "No new source reconstruction, inference or provider request. Verify the V2.9 explorer against source first.",
    "Possible effects and declared launch associations are not verified writes, deployments or runtime destinations.",
    "Source coordinates refer to the analyzed snapshot, not necessarily the current checkout. Source-derived labels may contain confidential information; keep the report private.",
]


def project(m, qa=None):
    """Keep operation scope and exact source record IDs; never create inferred edges."""
    graph = {x["id"]: x for x in m["graph"]["edges"]}
    data = {x["id"]: x for x in m["data"]["nodes"]}
    edges = {x["id"]: x for x in m["data"]["edges"]}
    effects = {x["id"]: x for x in m["effects"]["observations"]}
    infra = {x["id"]: x for x in m["infrastructure"]["nodes"]}
    output = []
    seen = set()
    for op in m["operations"]:
        root = op["root_function_id"]
        if root in seen:
            raise ValueError("Duplicate operation root")
        seen.add(root)
        fns = {x["function_id"]: x for x in op["functions"]}
        links = {x["edge_id"]: x for x in op["call_links"]}
        if root not in fns or any(x["caller_id"] not in fns or x["callee_id"] not in fns for x in links.values()):
            raise ValueError("Call outside operation scope")
        if set(op["data"]["function_ids"]) - set(fns):
            raise ValueError("Data function outside operation scope")
        for eid, call in links.items():
            e = graph[eid]
            if (e["source"], e["target"], e["kind"]) != (call["caller_id"], call["callee_id"], "CALLS_STATIC"):
                raise ValueError("Call identity mismatch")
        def call_path(ids, target):
            cursor = root
            for eid in ids:
                e = links[eid]
                if e["caller_id"] != cursor:
                    raise ValueError("Discontinuous call path")
                cursor = e["callee_id"]
            if cursor != target:
                raise ValueError("Call endpoint mismatch")
        for w in op["static_path_witnesses"]:
            call_path(w["edge_ids"], w["target_function_id"])
        scope_ids = set(op["data"]["function_ids"])
        dn = {k: v for k, v in data.items() if v["function_id"] in scope_ids}
        # Inter-function edges must also be associated with a scoped call.
        de = {k: v for k, v in edges.items() if v["source"] in dn and v["target"] in dn
              and (v["kind"] not in {"ARGUMENT_TO_PARAMETER", "RETURN_TO_CALL_RESULT"} or v.get("call_edge_id") in links)}
        def data_path(start, ids, end):
            cursor = start
            if cursor not in dn:
                raise ValueError("Data witness outside operation")
            for eid in ids:
                e = de[eid]
                if e["source"] != cursor:
                    raise ValueError("Discontinuous data witness")
                cursor = e["target"]
            if cursor != end:
                raise ValueError("Data endpoint mismatch")
        for w in op["data"]["trace_witnesses"]:
            data_path(w["start_node"], w["edge_ids"], w["end_node"])
        if op["data"]["coverage"]["root_parameter_return_witnesses"] != sum(w["start_kind"] == "root_parameter" and w["endpoint_kind"] == "root_return_candidate" for w in op["data"]["trace_witnesses"]):
            raise ValueError("Root return coverage mismatch")
        obs = {}
        for impact in op["effects"]["impacts"]:
            e = effects[impact["effect_id"]]
            if impact["function_id"] != e["function_id"] or e["function_id"] not in fns:
                raise ValueError("Effect outside operation")
            call_path(impact["call_path_edge_ids"], e["function_id"])
            obs[e["id"]] = e
        for w in op["effects"]["input_witnesses"]:
            data_path(w["origin_node"], w["edge_ids"], w["input_node"])
            if w["input_node"] not in obs[w["effect_id"]]["data_input_node_ids"]:
                raise ValueError("Effect witness endpoint mismatch")
        bindings = [k for k, e in de.items() if e["kind"] in {"ARGUMENT_TO_PARAMETER", "RETURN_TO_CALL_RESULT"}]
        claims = None
        if qa and qa["retrieval"].get("operation_scope", {}).get("root_function_id") == root:
            claims = {"question": qa["question"], "claims": qa["claims"], "evidence": qa["evidence"], "status": qa["status"]}
        output.append({"root": root, "key": op["root_function_key"], "functions": list(fns.values()),
                       "calls": list(links.values()), "call_paths": op["static_path_witnesses"],
                       "entry_declarations": op["entry_declarations"], "boundaries": op["boundaries"],
                       "coverage": op["coverage"], "data_coverage": op["data"]["coverage"],
                       "effect_coverage": op["effects"]["coverage"], "data_nodes": dn, "data_edges": de,
                       "bindings": bindings, "data_paths": op["data"]["trace_witnesses"],
                       "effects": list(obs.values()), "impacts": op["effects"]["impacts"],
                       "effect_paths": op["effects"]["input_witnesses"],
                       "deployment": op["deployment"], "qa": claims})
    return {"schema_version": SCHEMA, "project": m["project_name"], "explorer_sha256": digest(m),
            "qa_sha256": digest(qa) if qa else None, "operations": output, "snapshot": m["snapshot"],
            "infrastructure_status": m["infrastructure"].get("deployment_status", "not_established"),
            "resources": list(infra.values()), "limitations": LIMITS,
            "runtime_verified": False, "semantic_claims_verified": False}


def render(model):
    payload = json.dumps(model, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    template = Path(__file__).with_name("operation_studio.html").read_text(encoding="utf-8")
    if template.count("__STUDIO_DATA__") != 1:
        raise ValueError("Invalid studio template")
    return template.replace("__STUDIO_DATA__", payload)


def quality(model):
    return {"status": "passed", "model_sha256": digest(model),
            "html_sha256": hashlib.sha256(render(model).encode()).hexdigest(),
            "operations": len(model["operations"]), "data_witnesses": sum(len(o["data_paths"]) for o in model["operations"]),
            "effect_witnesses": sum(len(o["effect_paths"]) for o in model["operations"]),
            "call_witnesses": sum(len(o["call_paths"]) for o in model["operations"]),
            "additional_llm_requests": 0, "runtime_verified": False, "semantic_claims_verified": False,
            "checks": ["explorer_digest", "operation_scope", "witness_continuity", "effect_input_anchor",
                       "deterministic_projection", "html_integrity"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for cmd in ("build", "verify"):
        a = sub.add_parser(cmd)
        a.add_argument("--explorer-dir", type=Path, required=True)
        a.add_argument("--qa-dir", type=Path)
        a.add_argument("--output-dir", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        m = load_explorer(a.explorer_dir)
        qa = None
        if a.qa_dir:
            qa = read(a.qa_dir / "answer.json")
            if verify_qa(m, qa) != read(a.qa_dir / "quality.json"):
                raise ValueError("Q&A quality mismatch")
        model = project(m, qa)
        out = a.output_dir.resolve()
        for source in [a.explorer_dir, a.qa_dir]:
            if source:
                src = source.resolve()
                if out == src or out in src.parents or src in out.parents:
                    raise ValueError("Use separate output directory")
        q = quality(model)
        if a.command == "build":
            if out.exists() and (not out.is_dir() or any(out.iterdir())):
                raise ValueError("Use a fresh empty output directory")
            out.mkdir(parents=True, exist_ok=True)
            write(out / "studio_model.json", model)
            write(out / "studio_quality.json", q)
            (out / "operation_studio.html").write_text(render(model), encoding="utf-8")
        else:
            if read(out / "studio_model.json") != model or read(out / "studio_quality.json") != q or (out / "operation_studio.html").read_text(encoding="utf-8") != render(model):
                raise ValueError("Studio artifact mismatch")
        print(json.dumps(q, indent=2))
        print("Studio:", out / "operation_studio.html")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("Operation Studio error:", e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

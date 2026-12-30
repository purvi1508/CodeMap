"""V2.17: source-backed interactive paths, without executing analyzed code."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter

from src.ai.operation_studio import project
from src.ai.repository_qa import load_explorer
from src.ai.unified_explorer import quality as explorer_quality, validate_links

SCHEMA = "2.17"
HERE = Path(__file__).resolve().parent
LIMITS = [
    "Calls are static connectivity candidates, not chronological execution traces.",
    "Local control-flow diagrams retain source branches, loops and collapsed regions; no branch feasibility or runtime coverage is established.",
    "Each data or effect path displays exactly one saved witness. Separate witnesses are not joined, and opaque inputs are not established outputs.",
    "Source coordinates refer to the analyzed snapshot. No raw source is read or transmitted in this visualization.",
    "Potential effects and deployment associations do not establish actual writes or running services.",
    "Verification checks saved evidence, structure and deterministic projection, not independent semantic truth or runtime behavior.",
]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                    separators=(",", ":")).encode()).hexdigest()


def checked_index(rows, key):
    index = {}
    for row in rows:
        ident = row[key]
        if not isinstance(ident, str) or not ident or ident in index:
            raise ValueError("Invalid or duplicate identity: " + str(ident))
        index[ident] = row
    return index


def validate_cfg(cfg):
    if not isinstance(cfg, dict):
        raise ValueError("Invalid CFG")
    ns = checked_index(cfg.get("nodes", []), "id")
    es = cfg.get("edges", [])
    if ns and cfg.get("entry_id") not in ns:
        raise ValueError("CFG entry not indexed")
    if not ns and es:
        raise ValueError("CFG edges without nodes")
    for edge in es:
        if edge["source"] not in ns or edge["target"] not in ns:
            raise ValueError("CFG edge endpoint not indexed")
    if set(cfg.get("collapsed_region_ids", [])) - set(ns):
        raise ValueError("Unknown collapsed region")
    return cfg


def model_from_explorer(explorer, expected_quality=None):
    if (explorer.get("schema_version") != "2.9" or
            explorer.get("runtime_verified") is not False or
            explorer.get("semantic_claims_verified") is not False):
        raise ValueError("Expected non-runtime V2.9 explorer")
    validate_links(explorer)
    if expected_quality is not None and expected_quality != explorer_quality(explorer):
        raise ValueError("Explorer quality/digest mismatch")
    # The existing operation studio performs exact endpoint, scope and
    # witness-continuity checks. Preserve every original evidence row.
    core = project(explorer)
    for op in core["operations"]:
        fns = checked_index(op["functions"], "function_id")
        checked_index(op["calls"], "edge_id")
        checked_index(op["effects"], "id")
        for f in fns.values():
            validate_cfg(f["cfg"])
        for call in op["calls"] + op["boundaries"]:
            caller = fns[call["caller_id"]]
            anchor = call.get("source_anchor") or {}
            ids = {n["id"] for n in caller["cfg"].get("nodes", [])}
            if set(anchor.get("node_ids", [])) - ids:
                raise ValueError("Call anchor outside caller CFG")
        # Keep coverage restrictions, complete local graph, and exact saved
        # witnesses. These counts are navigation metadata, not new inference.
        op["navigation"] = {
            "cfg_functions": sum(bool(f["cfg"].get("nodes")) for f in fns.values()),
            "cfg_nodes": sum(len(f["cfg"].get("nodes", [])) for f in fns.values()),
            "cfg_edges": sum(len(f["cfg"].get("edges", [])) for f in fns.values()),
            "data_endpoint_counts": dict(Counter(w["endpoint_kind"] for w in op["data_paths"])),
            "effects_without_input_witness": sum(not any(w["effect_id"] == e["id"] for w in op["effect_paths"]) for e in op["effects"]),
        }
    core["schema_version"] = SCHEMA
    core["limitations"] = LIMITS
    return core


def render(model):
    payload = json.dumps(model, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    template = (HERE / "path_view.html").read_text(encoding="utf-8")
    if template.count("__PAYLOAD__") != 1:
        raise ValueError("Invalid visualization template")
    return template.replace("__STYLE__", (HERE / "path_view.css").read_text(encoding="utf-8")).replace(
        "__SCRIPT__", (HERE / "path_view.js").read_text(encoding="utf-8")).replace("__PAYLOAD__", payload)


def quality(model):
    ops = model["operations"]
    return {"status": "passed", "schema_version": SCHEMA, "model_sha256": digest(model),
            "html_sha256": hashlib.sha256(render(model).encode()).hexdigest(),
            "operations": len(ops), "call_witnesses": sum(len(o["call_paths"]) for o in ops),
            "data_witnesses": sum(len(o["data_paths"]) for o in ops),
            "effect_witnesses": sum(len(o["effect_paths"]) for o in ops),
            "cfg_functions": sum(o["navigation"]["cfg_functions"] for o in ops),
            "cfg_nodes": sum(o["navigation"]["cfg_nodes"] for o in ops),
            "additional_llm_requests": 0, "runtime_verified": False, "semantic_claims_verified": False,
            "checks": ["explorer_digest_and_links", "operation_scope", "call_and_data_witness_continuity",
                       "effect_input_anchor", "cfg_endpoint_and_call_anchor_membership", "deterministic_html"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("build", "verify"):
        q = sub.add_parser(name)
        q.add_argument("--explorer-dir", required=True, type=Path)
        q.add_argument("--output-dir", required=True, type=Path)
    a = p.parse_args(argv)
    try:
        src, out = a.explorer_dir.resolve(), a.output_dir.resolve()
        if src == out or src in out.parents or out in src.parents:
            raise ValueError("Use a separate visualization output directory")
        model = model_from_explorer(load_explorer(src))
        report = quality(model)
        files = {"path_model.json": json.dumps(model, indent=2, ensure_ascii=True, sort_keys=True),
                 "path_quality.json": json.dumps(report, indent=2, sort_keys=True),
                 "path_explorer.html": render(model)}
        if a.command == "build":
            if out.exists() and (not out.is_dir() or any(out.iterdir())):
                raise ValueError("Choose a fresh empty output directory")
            out.mkdir(parents=True, exist_ok=True)
            for name, content in files.items():
                (out / name).write_text(content, encoding="utf-8")
        else:
            for name, content in files.items():
                if (out / name).read_text(encoding="utf-8") != content:
                    raise ValueError("Visualization artifact mismatch: " + name)
        print(json.dumps(report, indent=2))
        print("Path explorer:", out / "path_explorer.html")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        print("Path visualization error:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

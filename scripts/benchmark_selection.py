"""Offline policy replay on an already-generated Python run directory.

Uses saved facts only; does not run the repository, contact an LLM or measure
LLM accuracy. Complexity is used only when available in the saved evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
from random import Random
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.function_selection import select_functions


def replay(root, focus=None):
    evidence = json.loads((root / "architecture_evidence.json").read_text())
    model_bytes = (root / "code_model.json").read_bytes()
    model = json.loads(model_bytes)
    functions = [
        {"function_id": f["id"], "name": f["name"], "file_path": f["source"]["file"],
         "line_number": f["source"]["start_line"], "end_line_number": f["source"]["end_line"],
         "complexity": f.get("complexity")}
        for f in evidence["functions"]
    ]
    entry_ids = [e["function_id"] for e in evidence["entry_points"] if e.get("function_id")]
    output = {"source_snapshot": evidence["snapshot"], "function_count": len(functions),
              "known_complexity_count": sum(f["complexity"] is not None for f in functions),
              "normalized_model_sha256": hashlib.sha256(model_bytes).hexdigest(),
              "focus": focus, "measurements": []}
    for limit in (25, 50, 100, 200, 0):
        start = perf_counter()
        result = select_functions(functions, model, focus=focus, limit=limit, entry_point_ids=entry_ids)
        elapsed = perf_counter() - start
        reordered = list(functions)
        Random(42).shuffle(reordered)
        repeated = select_functions(reordered, model, focus=focus, limit=limit, entry_point_ids=entry_ids)
        assert result == repeated, "Selection is not deterministic"
        assert len(result["selected_ids"]) == min(limit or len(functions), len(functions))
        ids = set(result["selected_ids"])
        selected = [f for f in result["functions"] if f["selected"]]
        explicit = [f["function_id"] for f in selected if f["focus_distance"] == 0]
        assert not focus or len(explicit) == 1
        output["measurements"].append({
            "limit": limit, "selected": len(ids), "omitted": len(functions)-len(ids),
            "function_reduction_pct": round(100*(len(functions)-len(ids))/max(1,len(functions)),2),
            "packages_covered": result["selected_package_count"],
            "packages_total": result["total_package_count"], "selection_ms": round(elapsed*1000,2),
            "deterministic_under_reordering": True, "focus_pinned": bool(explicit),
            "normalized_matches": result["normalized_matches"],
            "selected_resolved_call_candidates": sum(
                c["status"]=="resolved_static_candidate" and c["caller_id"] in ids and c["target_id"] in ids
                for c in model["calls"]),
            "selected_ids": result["selected_ids"],
        })
    assert hashlib.sha256((root/"code_model.json").read_bytes()).hexdigest() == output["normalized_model_sha256"]
    return output


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run_dir", type=Path)
    p.add_argument("--focus")
    p.add_argument("--output", type=Path, required=True)
    args=p.parse_args()
    root=args.run_dir/"codemap" if (args.run_dir/"codemap").is_dir() else args.run_dir
    result=replay(root,args.focus)
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    for r in result["measurements"]:
        print(f"limit={r['limit']:3} selected={r['selected']:4} omitted={r['omitted']:4} "
              f"packages={r['packages_covered']}/{r['packages_total']} "
              f"selection={r['selection_ms']:.2f}ms")

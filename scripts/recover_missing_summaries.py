"""Recover missing selected summaries into a NEW directory, without rendering.

Requires the same normalized code-model fingerprint and exact function IDs as
the original Python run. Never modifies the original run or checkpoint.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
from src.architecture_pipeline import PipelineConfig, ingest_source, save_json
from src.analyzers.language_registry import build_project_model
from src.analyzers.python_adapter import prepare_python_analysis

FIELDS = {"purpose", "inputs", "outputs", "notes"}


def valid(record):
    # Preserve records that passed the original pipeline's four-field schema;
    # newly generated summaries have the stricter string-field contract.
    return isinstance(record, dict) and FIELDS <= record.keys()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def prepare(source, previous, output, include_tests=False):
    previous = Path(previous).resolve()
    output = Path(output).resolve()
    if previous == output or previous in output.parents:
        raise ValueError("Choose an output directory outside the original run.")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Choose an empty output directory.")
    source_path = Path(source).expanduser()
    if source_path.exists() and (source_path.resolve() == output or source_path.resolve() in output.parents):
        raise ValueError("Choose an output directory outside the analyzed repository.")
    root = previous / "codemap"
    report = read(root / "pipeline_report.json")
    selection = read(root / "function_selection.json")
    ids = selection["selected_ids"]
    if selection.get("execution_mode") != "llm" or report.get("architecture_mode") != "python":
        raise ValueError("Expected a prior live Python selection run.")
    if not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Invalid selected function IDs in previous run.")
    if selection.get("selected_count") != len(ids):
        raise ValueError("Selection count mismatch.")
    summary_path = root / "function_llm_summaries.json"
    old = read(summary_path) if summary_path.is_file() else {}
    if not isinstance(old, dict):
        raise ValueError("Invalid previous summary file.")
    kept = {fid: old[fid] for fid in ids if valid(old.get(fid))}
    cfg = PipelineConfig(source=source, output_root=output,
                         project_name="summary-recovery", include_tests=include_tests)
    ingestion = ingest_source(cfg)
    model = build_project_model(ingestion)
    if not report.get("code_model_fingerprint") or model.fingerprint() != report["code_model_fingerprint"]:
        raise ValueError("Source/model snapshot mismatch; use the original pinned Git revision and settings.")
    analysis = prepare_python_analysis(ingestion, model)
    functions = list(analysis.all_functions)
    by_id = {getattr(f, "function_id", None): f for f in functions}
    if len(by_id) != len(functions) or None in by_id or not set(ids) <= by_id.keys():
        raise ValueError("Canonical function identities changed or are missing.")
    missing = [by_id[fid] for fid in ids if fid not in kept]
    return ids, kept, missing, report["code_model_fingerprint"]


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--previous-run", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--include-tests", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args=parser.parse_args(argv)
    load_dotenv(Path(__file__).resolve().parents[1]/".env")
    started=monotonic()
    try:
        ids, kept, missing, fingerprint=prepare(args.source,args.previous_run,args.output_dir,args.include_tests)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"  Recovery refused ({type(exc).__name__}): {exc}")
        return 1
    print(f"  Snapshot verified. Previous valid: {len(kept)}/{len(ids)}; missing: {len(missing)}.")
    if args.dry_run:
        print("  Dry run: no LLM requests or output files.")
        return 0
    output=args.output_dir.resolve()
    output.mkdir(parents=True,exist_ok=True)
    from src.ai.llm_runtime import get_usage_stats, reset_usage_stats
    reset_usage_stats()
    path=output/"recovered_records.json"
    stage_error=None
    try:
        if missing:
            from src.ai.function_summarizer import FunctionSummarizer
            FunctionSummarizer(batch_size=100).summarize(SimpleNamespace(all_functions=missing),path)
    except Exception as exc:
        stage_error=type(exc).__name__
    fresh=read(path) if path.is_file() else {}
    if not isinstance(fresh,dict):
        fresh={}
    added={f.function_id:fresh[f.function_id] for f in missing if valid(fresh.get(f.function_id))}
    merged={**kept,**added}
    save_json(output/"function_llm_summaries.json",merged)
    result={"source_fingerprint":fingerprint,"previous_valid":len(kept),
            "new_valid":len(added),"selected":len(ids),"total_valid":len(merged),
            "still_missing":len(ids)-len(merged),"elapsed_seconds":round(monotonic()-started,3),
            "error_type":stage_error,"usage":get_usage_stats(),
            "scope":"summary recovery only; architecture artifacts were not regenerated"}
    save_json(output/"recovery_report.json",result)
    print(json.dumps(result,indent=2))
    return 0 if len(merged)==len(ids) and stage_error is None else 1


if __name__=="__main__":
    raise SystemExit(main())

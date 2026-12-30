"""Test only component grouping using saved evidence, optionally recovered summaries."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
from src.ai import component_model as cm
from src.ai import component_hierarchy as ch


def merge_recovered(evidence, original, recovery):
    report=cm.load_json(original/"pipeline_report.json")
    selection=cm.load_json(original/"function_selection.json")
    result=cm.load_json(recovery/"recovery_report.json")
    summaries=cm.load_json(recovery/"function_llm_summaries.json")
    if not report.get("code_model_fingerprint") or result.get("source_fingerprint")!=report["code_model_fingerprint"]:
        raise ValueError("Recovery snapshot does not match the original run.")
    ids=selection["selected_ids"]
    if not set(summaries)<=set(ids) or len(ids)!=len(set(ids)):
        raise ValueError("Recovery contains unknown or duplicate selected identities.")
    functions={f["id"]:f for f in evidence["functions"]}
    count=0
    for fid,summary in summaries.items():
        if fid not in functions or not isinstance(summary,dict) or not {"purpose","inputs","outputs","notes"}<=summary.keys():
            raise ValueError("Recovered record is not a valid indexed function summary.")
        functions[fid]["summary"]=summary
        functions[fid]["summary_status"]="matched_by_function_id"
        count+=1
    return count


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-dir",required=True,type=Path)
    p.add_argument("--recovery-dir",type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--dry-run",action="store_true")
    args=p.parse_args(argv)
    output=args.output.resolve()
    original=args.run_dir.resolve()/"codemap"
    if output.exists() or args.run_dir.resolve() in output.parents:
        raise ValueError("Choose a new output file outside the original run.")
    if args.recovery_dir and args.recovery_dir.resolve() in output.parents:
        raise ValueError("Choose an output file outside the recovery directory.")
    load_dotenv(Path(__file__).resolve().parents[1]/".env")
    evidence=cm.load_json(original/"architecture_evidence.json")
    profile=cm.load_json(original/"system_profile.json")
    cm.check_inputs(evidence,profile)
    if args.recovery_dir:
        print("  Recovered summaries matched in memory:",merge_recovered(evidence,original,args.recovery_dir))
    if args.dry_run:
        units,rows=ch.compact_rows(cm.module_groups(evidence,profile),evidence,profile)
        max_input,max_output,tpm,max_calls=ch.limits()
        estimated=ch.estimate(ch.SYSTEM,ch.prompt_for(rows,profile))
        print(json.dumps({"indexed_modules":len(evidence["modules"]),"package_units":len(units),
            "estimated_input_tokens":estimated,"max_input_tokens":max_input,
            "max_output_tokens":max_output,"tpm_limit":tpm,"max_component_requests":max_calls,
            "single_global_request_fits":len(rows)<=32 and estimated<=max_input and
            (not max_output or 512+140*len(rows)<=max_output) and
            (not tpm or max_output>0 and estimated+max_output<=tpm)},indent=2))
        print("  Dry run: no provider requests or output files.")
        return 0
    result=cm.build_component_model(evidence,profile,output_path=output)
    print(json.dumps({"grouping":result["grouping"],"coverage":result["coverage"]},indent=2))
    return 0 if result["grouping"]["method"] in {"llm_hierarchical_grouping","llm_semantic_grouping"} else 1


if __name__=="__main__":
    raise SystemExit(main())

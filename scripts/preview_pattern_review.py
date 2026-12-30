"""Preview the new pattern stage without rerunning ingestion or prior LLM stages."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.ai.scalable_patterns import build_pattern_report, attach_report, refresh_profile_patterns
from src.ai.component_model import load_json


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-dir",required=True,type=Path)
    p.add_argument("--component-model",required=True,type=Path)
    p.add_argument("--recovery-dir",type=Path)
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--offline",action="store_true")
    p.add_argument("--limit",type=int,default=None)
    p.add_argument("--max-requests",type=int,default=None)
    args=p.parse_args(argv)
    out=args.output_dir.resolve()
    original=args.run_dir.resolve()
    component_path=args.component_model.resolve()
    protected=[original,component_path.parent]
    if args.recovery_dir: protected.append(args.recovery_dir.resolve())
    if any(out==d or d in out.parents for d in protected) or (out.exists() and any(out.iterdir())):
        p.error("Choose a new output directory outside the prior artifacts.")
    from dotenv import load_dotenv
    import os
    load_dotenv(Path(__file__).resolve().parents[1]/".env")
    evidence=load_json(original/"codemap"/"architecture_evidence.json")
    profile=load_json(original/"codemap"/"system_profile.json")
    component=load_json(component_path)
    from src.ai.component_model import check_inputs
    check_inputs(evidence,profile)
    if args.recovery_dir:
        from preview_component_hierarchy import merge_recovered
        print("  Recovered summaries matched in memory:",
              merge_recovered(evidence,original/"codemap",args.recovery_dir.resolve()))
    limit=args.limit if args.limit is not None else int(os.getenv("LLM_PATTERN_MAX_CANDIDATES","24"))
    max_requests=args.max_requests if args.max_requests is not None else int(os.getenv("LLM_PATTERN_MAX_CALLS","4"))
    report=build_pattern_report(evidence,component,offline=args.offline,limit=limit,max_requests=max_requests)
    attach_report(evidence,report)
    refresh_profile_patterns(profile,evidence)
    out.mkdir(parents=True,exist_ok=True)
    for name,data in (("pattern_detection.json",report),("architecture_evidence.json",evidence),
                      ("system_profile.json",profile)):
        path=out/name
        with path.open("x",encoding="utf-8") as f:
            json.dump(data,f,indent=2,ensure_ascii=False)
    print(json.dumps({"coverage":report["coverage"],"semantic_review":report["semantic_review"],"validation":report["validation"]},indent=2))
    print("  Saved:",out)
    return 0


if __name__=="__main__":
    raise SystemExit(main())

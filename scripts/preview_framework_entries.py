"""Refresh entry evidence from the identical source snapshot, no LLM calls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.ai.architecture_evidence import get_file_inventory, entry_points
from src.ai.architecture_views import SourceIndex
from src.ai.framework_entries import entry_coverage, validate_framework_entries
from src.ai.component_model import load_json, check_inputs, assemble_model
from src.ai.system_profiler import build_system_profile


def refresh(ingestion,evidence,profile,component):
    check_inputs(evidence,profile)
    old_digest=evidence["snapshot"]["ingested_file_digest"]
    if component.get("evidence_snapshot",{}).get("ingested_file_digest")!=old_digest:
        raise ValueError("Component snapshot does not match evidence")
    _,digest=get_file_inventory(ingestion)
    if digest!=old_digest:
        raise ValueError("Source snapshot mismatch. Use the exact saved commit and ingestion exclusions; no artifacts changed.")
    index=SourceIndex(ingestion)
    if set(index.modules)!={m["id"] for m in evidence["modules"]} or set(index.functions)!={f["id"] for f in evidence["functions"]}:
        raise ValueError("Source index identity mismatch")
    entries=entry_points(index,ingestion)
    evidence["entry_points"]=entries
    evidence["entry_point_coverage"]=entry_coverage(entries)
    evidence["entry_point_validation"]=validate_framework_entries(evidence)
    profile=build_system_profile(evidence)
    groups=[{k:c[k] for k in ("title","responsibility","role","module_ids")} for c in component["components"]]
    grouping=component["grouping"]
    refreshed=assemble_model(evidence,profile,groups,method=grouping["method"],note=grouping["note"])
    previous={c["id"]:c for c in component["components"]}
    if {c["id"] for c in refreshed["components"]}!=set(previous):
        raise ValueError("Component identity changed unexpectedly")
    if refreshed["relationships"]!=component["relationships"] or refreshed["technology_usage"]!=component["technology_usage"]:
        raise ValueError("Existing component relationship or technology evidence differs; refusing silent change")
    for c in refreshed["components"]:
        c["classification_origin"]=previous[c["id"]]["classification_origin"]
    refreshed["grouping"]=grouping
    refreshed["entry_refresh"]={"source_snapshot_verified":True,"grouping_preserved":True,
                                "function_selection_reranked":False,"llm_requests":0}
    return evidence,profile,refreshed


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True)
    p.add_argument("--evidence-dir",required=True,type=Path)
    p.add_argument("--component-model",required=True,type=Path)
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--include-tests",action="store_true")
    a=p.parse_args(argv)
    out=a.output_dir.resolve()
    protected=[a.evidence_dir.resolve(),a.component_model.resolve().parent]
    source_path=Path(a.source)
    if source_path.exists(): protected.append(source_path.resolve())
    if any(out==d or d in out.parents for d in protected) or (out.exists() and any(out.iterdir())):
        p.error("Choose a fresh directory outside the input artifacts and source.")
    evidence=load_json(a.evidence_dir/"architecture_evidence.json")
    profile=load_json(a.evidence_dir/"system_profile.json")
    component=load_json(a.component_model)
    print("  Expected source commit:",evidence["snapshot"].get("git_commit"))
    from src.ingest import CodeIngestor
    from src.architecture_pipeline import TEST_IGNORE_PATTERNS
    ingestion=CodeIngestor(ignore_patterns=set() if a.include_tests else TEST_IGNORE_PATTERNS).ingest(a.source)
    try:
        evidence,profile,component=refresh(ingestion,evidence,profile,component)
    except ValueError as exc:
        p.error(str(exc))
    out.mkdir(parents=True,exist_ok=True)
    report={"schema_version":"1.0","evidence_snapshot":evidence["snapshot"],
            "coverage":evidence["entry_point_coverage"],"validation":evidence["entry_point_validation"],"entry_points":evidence["entry_points"],
            "static_reachability":profile["operation_selection_coverage"],
            "component_coverage":component["coverage"],"llm_requests":0,
            "limitations":["Local lexical declarations only; URL mounting, dynamic registrations, runtime calls and deployment are unverified.",
                           "Previously selected function summaries and component roles are preserved, not re-ranked."]}
    for name,data in (("architecture_evidence.json",evidence),("system_profile.json",profile),
                      ("component_model.json",component),("framework_entry_report.json",report)):
        with (out/name).open("x",encoding="utf-8") as f: json.dump(data,f,indent=2,ensure_ascii=False)
    lines=["# Framework entry declarations","", "Static source candidates, not observed runtime behavior.","",
           "| Kind | Route / target | Indexed handler | Declared at |","|---|---|---|---|"]
    def cell(x): return str(x or "—").replace("|","\\|").replace("\n"," ").replace("\r"," ")
    for e in evidence["entry_points"]:
        r=e["source"]
        lines.append("| "+" | ".join(cell(x) for x in (e["kind"],e.get("route") if e.get("route") is not None else e.get("target"),
                     e.get("function_id"),f'{r["file"]}:{r.get("start_line",r.get("section",""))}'))+" |")
    (out/"framework_entry_report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"coverage":report["coverage"],"validation":report["validation"],
                      "statically_reachable_functions":profile["operation_selection_coverage"]["statically_reachable_functions"],
                      "component_coverage":component["coverage"],"llm_requests":0},indent=2))
    print("  Saved:",out)
    return 0

if __name__=="__main__":
    raise SystemExit(main())

"""Rebuild a Python diagram set from saved evidence with optional online explanations."""
import argparse
import json
from pathlib import Path

from .ai.architecture_view_planner import build_architecture_view_plan, check_documents
from .ai.architecture_renderer import render_architecture
from .ai.architecture_validator import validate_architecture
from .ai.component_model import build_component_model
from .ai.deployment_model import launch_contexts, source_integrations
from .ai.system_profiler import build_system_profile


def replay(run, output, online=False):
    if online:
        from dotenv import load_dotenv
        from .ai.llm_runtime import reset_usage_stats
        from .ai.llm_client import create_llm
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        create_llm()
        reset_usage_stats()
    root = run / "codemap"
    def read(name):
        return json.loads((root / (name + ".json")).read_text(encoding="utf-8"))
    evidence = read("architecture_evidence")
    workflow = read("workflow_model" if (root / "workflow_model.json").is_file() else "workflow_model_offline")
    data = read("dataflow_model" if (root / "dataflow_model.json").is_file() else "dataflow_model_offline")
    deployment = read("deployment_model")
    check_documents(evidence, [("workflow", workflow), ("data", data), ("deployment", deployment)])
    name = read("architecture_view_plan")["project_name"]
    output.mkdir(parents=True, exist_ok=False)
    profile = build_system_profile(evidence, output / "system_profile.json")
    components = build_component_model(evidence, profile, offline=True, output_path=output / "component_model.json")
    owners = {file: c["id"] for c in components["components"] for file in c["files"]}
    for n in workflow["nodes"]:
        n["component_ids"] = sorted({owners[r["file"]] for r in n["refs"] if r["file"] in owners})
    deployment["launch_contexts"] = launch_contexts(evidence, components)
    deployment["source_integration_candidates"] = source_integrations(evidence, components)
    docs = (evidence, profile, components, workflow, data, deployment)
    plan = build_architecture_view_plan(*docs, project_name=name, output_dir=output)
    dest = output / "architecture_rendered"
    render_architecture(plan, dest)
    report = validate_architecture(*docs, plan, dest, output_dir=output)
    from .ai.replay_gallery import gallery
    from .ai.reading_guide import index_source, explain
    if report["summary"]["errors"]:
        raise ValueError("Static checks failed. Inspect quality_report.md")
    extra = explain(plan, index_source(evidence, plan["focal_function_id"]), online)
    (output / "explanation_report.json").write_text(json.dumps(extra, indent=2), encoding="utf-8")
    gallery(plan, output, report, evidence, extra)
    print("Accepted online explanations:",len(extra["accepted"]), "Issues:",extra["issues"])
    print("Gallery:", output / "CodeMap_Replay.html")
    if online and not extra["accepted"]:
        raise SystemExit("No live explanations accepted. Saved guide retained. Check explanation_report.json.")
    print("Static quality:", report["status"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--online", action="store_true", help="Send bounded diagram evidence to configured provider")
    args = parser.parse_args()
    result = replay(args.run_dir, args.output_dir, args.online)
    raise SystemExit(int(bool(result["summary"]["errors"])))

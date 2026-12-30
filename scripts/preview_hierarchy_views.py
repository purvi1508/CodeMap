"""Build hierarchy previews without cloning, rerunning LLMs or mutating inputs."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ai.hierarchy_views import build_hierarchy, render_hierarchy, read_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence-dir", required=True, type=Path)
    p.add_argument("--output-dir", required=True, type=Path)
    p.add_argument("--focus")
    p.add_argument("--project-name", default="Analyzed project")
    p.add_argument("--render-limit", default=24, type=int)
    p.add_argument("--view", action="append", help="Only render this page ID; repeatable")
    args = p.parse_args()
    source, out = args.evidence_dir.resolve(), args.output_dir.resolve()
    if out == source or source in out.parents:
        p.error("Output must be outside the saved evidence directory")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        p.error("Choose a fresh empty output directory")
    evidence, profile, component = (read_json(source/n) for n in
        ("architecture_evidence.json", "system_profile.json", "component_model.json"))
    plan = build_hierarchy(evidence, profile, component, project_name=args.project_name, focus=args.focus)
    quality = render_hierarchy(plan, out, limit=args.render_limit, only_views=args.view)
    print("Hierarchy coverage:", plan["coverage"])
    print("Quality:", quality["status"])
    print("Verified PNGs:", quality["metrics"].get("render_artifacts", {}).get("verified_pngs", 0))
    print("Explorer:", out/"architecture_index.html")
    return int(quality["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())

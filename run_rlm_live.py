"""Run from the enhanced CodeMap root. Rebuild a gallery with --report RUN_DIR."""
import argparse
import base64
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime

REV = "4073348b1cdaf115f76f70b30d49752de3c31277"
REPO = "https://github.com/grishahq/recursive-llm.git"
FOCUS = "src/rlm/core.py::RLM.acomplete"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def esc(value):
    return html.escape(str(value))


def gallery(run, model="", revision=""):
    folder = run / "codemap"
    rendered = folder / "architecture_rendered"
    p = read(folder / "pipeline_report.json")
    u = read(folder / "usage_report.json")
    offline = p["offline"]
    wf = folder / ("workflow_model_offline.json" if offline else "workflow_model.json")
    captions = read(wf).get("operation_captions", {}) if wf.exists() else {}
    coverage = p.get("summary_coverage") or {}
    status = "Offline" if offline else ("Online · provider responses received" if u["successful_calls"] else
                                        "Online requested · no successful provider responses")
    manifest = rendered / "render_manifest.json"
    views = read(manifest)["views"] if manifest.exists() else []
    panels = []
    links = []
    missing = []
    for v in views:
        files = v.get("files", {})
        for ext, mime in [("svg", "image/svg+xml"), ("png", "image/png")]:
            image = rendered / Path(files.get(ext) or "").name
            if image.is_file() and image.suffix == "." + ext:
                break
        else:
            missing.append(v["view_id"])
            continue
        data = base64.b64encode(image.read_bytes()).decode()
        title = esc(v["title"])
        idx = len(panels)
        links.append(f'<a href="#d{idx}">{title}</a>')
        panels.append(f'<article id="d{idx}"><h2>{title}</h2><p>{v["counts"]["nodes"]} nodes · '
                      f'{v["counts"]["edges"]} edges</p><section><img alt="{title}" '
                      f'src="data:{mime};base64,{data}" onclick="this.classList.toggle(\'zoom\')"></section>'
                      '<a href="#top">Back to results</a></article>')
    metrics = {
        "Pipeline": p["pipeline_status"], "Quality gate": p["quality_status"],
        "Stages": f'{len(p["completed_stages"])}/{p["expected_stage_count"]}',
        "Diagrams": f'{len(panels)}/{p["view_count"]}', "Seconds": round(p["elapsed_seconds"], 1),
        "LLM attempts": u["attempted_calls"], "Successful": u["successful_calls"],
        "Failed": u["failed_calls"], "Reported tokens": u["total_tokens"],
        "Responses without usage": u["responses_without_usage"],
        "Valid summaries / selected": f'{coverage.get("valid",0)}/{coverage.get("selected",0)}',
        "Caption batches": captions.get("requests",0), "Failed batches": captions.get("failed_batches",0),
        "Accepted captions": len(captions.get("labels",{}))}
    print(status)
    for key, value in metrics.items():
        print(f"{key}: {value}")
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CodeMap | RLM results</title><style>body{max-width:1150px;margin:auto;padding:4vw;background:#eef3fa;color:#122644;font:16px/1.5 system-ui}
article,div{background:white;border-radius:14px;padding:20px}article{margin:22px 0}h2{margin:0}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:10px}strong{display:block;color:#006c68;font-size:21px}
nav{display:flex;gap:15px;flex-wrap:wrap}a{color:#2053a5}section{overflow:auto}img{display:block;width:100%;max-height:80vh;object-fit:contain;cursor:zoom-in}
img.zoom{width:auto;max-height:none;cursor:zoom-out}body{overflow-wrap:anywhere}</style><body id="top"><h1>CodeMap · RLM results</h1>"""
    page += f'<h2>{esc(status)}</h2><p>{esc(model)} · {esc(revision)} · {esc(run.name)}</p><main>'
    page += "".join(f"<div>{esc(k)}<strong>{esc(v)}</strong></div>" for k,v in metrics.items())
    page += "</main><p>Static analysis only. AI captions are inferred. Click a diagram to zoom.</p>"
    if missing:
        page += "<p>Unavailable diagrams: " + esc(", ".join(missing)) + "</p>"
    page += '<nav>'+"".join(links)+'</nav>'+"".join(panels)+'</body></html>'
    target = run / "RLM_results.html"
    target.write_text(page, encoding="utf-8")
    print("Gallery:", target)
    if sys.platform == "darwin" and not args.no_open:
        subprocess.run(["open", str(target)])
    return bool(panels) and not missing and (offline or u["successful_calls"] > 0)


def run_live():
    root = Path.cwd()
    if not (root / "src/ai/focus_maps.py").exists() or not (root / "setup.py").exists():
        sys.exit("Run from the enhanced CodeMap root. Apply CodeMap_Diagrams.patch first if needed.")
    from dotenv import load_dotenv
    load_dotenv(root / ".env")
    os.environ.setdefault("LLM_PROVIDER", "groq")
    provider = os.environ["LLM_PROVIDER"].strip().lower()
    if provider == "groq":
        os.environ.setdefault("LLM_MODEL", "openai/gpt-oss-120b")
    key = {"groq":"GROQ_API_KEY","openai":"OPENAI_API_KEY","grok":"XAI_API_KEY","xai":"XAI_API_KEY"}.get(provider)
    if key and os.getenv(key, "").strip() in ("", "your_api_key_here"):
        sys.exit(f"Set {key} in the CodeMap .env file or shell first.")
    if not shutil.which("dot"):
        sys.exit("Graphviz missing. Run brew install graphviz")
    os.environ["LLM_DIAGRAM_MAX_CALLS"] = str(args.captions)
    src = args.source.resolve() if args.source else root.parent / ("rlm-" + REV[:8])
    if not args.source and not src.exists():
        subprocess.run(["git","clone","--no-checkout",REPO,str(src)],check=True)
        subprocess.run(["git","-C",str(src),"checkout","--detach",REV],check=True)
    if not (src / "src/rlm/core.py").is_file():
        sys.exit("Cannot find src/rlm/core.py. Pass --source /path/to/recursive-llm")
    revision = "local source"
    if (src / ".git").exists():
        revision = subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip()
        if subprocess.check_output(["git","-C",str(src),"status","--porcelain"]):
            revision += " (modified)"
    if not args.source and revision != REV:
        sys.exit("Cached source differs from the pinned revision. Pass --source explicitly to use it.")
    run = Path(os.getenv("CODEMAP_STORE", str(root / "runs"))).expanduser().resolve() / datetime.now().strftime("rlm-live-%Y%m%d-%H%M%S-%f")
    run.parent.mkdir(parents=True, exist_ok=True)
    model = provider + " / " + os.getenv("LLM_MODEL","provider default")
    print("Source:",src,revision,"\nProvider:",model,"\nOutput:",run,flush=True)
    cmd = [sys.executable,"-u","setup.py",str(src),"--engine","langgraph","--architecture-mode","python",
           "--name","RLM","--focus",FOCUS,"--summary-limit",str(args.summaries),
           "--checkpoint","--skip-structural-render","--output-dir",str(run)]
    code = subprocess.run(cmd).returncode
    if not (run / "codemap/pipeline_report.json").exists():
        sys.exit(code or 1)
    ok = gallery(run, model, revision)
    sys.exit(code or (0 if ok else 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Use an existing local RLM source folder")
    parser.add_argument("--summaries", type=int, default=100)
    parser.add_argument("--captions", type=int, choices=[0,1,2], default=2)
    parser.add_argument("--report", type=Path, help="Build gallery from existing run without API requests")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    if args.report:
        sys.exit(0 if gallery(args.report.resolve()) else 2)
    run_live()

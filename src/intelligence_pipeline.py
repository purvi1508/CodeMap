"""CodeMap V2.15: orchestrate verified Python intelligence stages with LangGraph."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import TypedDict

SCHEMA = "2.15"
PASS = {"passed", "passed_with_warnings"}
ROOT = Path(__file__).resolve().parents[1]
STAGES = ("baseline", "knowledge", "resolution", "journeys", "dataflow", "effects",
          "infrastructure", "semantic", "explorer", "studio")
MODULES = {
    "knowledge": ("code_knowledge_graph", "knowledge_graph_quality.json", "knowledge_graph.json"),
    "resolution": ("call_resolution", "resolution_quality.json", "resolution_model.json"),
    "journeys": ("operation_journeys", "journey_quality.json", "operation_journeys.json"),
    "dataflow": ("interprocedural_dataflow", "dataflow_quality.json", "interprocedural_dataflow.json"),
    "effects": ("state_effects", "state_effects_quality.json", "state_effects.json"),
    "infrastructure": ("infrastructure_intelligence", "infrastructure_quality.json", "infrastructure_model.json"),
    "semantic": ("semantic_architecture", "semantic_quality.json", "semantic_architecture.json"),
    "explorer": ("unified_explorer", "explorer_quality.json", "index.html"),
    "studio": ("operation_studio", "studio_quality.json", "operation_studio.html"),
}
# Explicit prefix pipeline: every stage's declared upstream input is before it.
DEPENDENCIES = {
    "baseline": (),
    "knowledge": ("baseline",),
    "resolution": ("baseline", "knowledge"),
    "journeys": ("resolution",),
    "dataflow": ("journeys",),
    "effects": ("dataflow",),
    "infrastructure": ("effects",),
    "semantic": ("infrastructure",),
    "explorer": ("semantic",),
    "studio": ("explorer",),
}
BASE_FILES = ("architecture_evidence.json", "system_profile.json", "component_model.json",
              "workflow_model.json", "workflow_model_offline.json", "dataflow_model.json",
              "dataflow_model_offline.json", "deployment_model.json", "quality_report.json",
              "pipeline_report.json", "function_selection.json")

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def atomic(path, data):
    path = Path(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            json.dump(data, f, indent=2, sort_keys=True, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)

def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

def overlap(a,b):
    return a == b or a in b.parents or b in a.parents

def inventory(directory):
    result = {}
    directory = Path(directory)
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("Missing or unsafe artifact directory: "+str(directory))
    for f in sorted(directory.rglob("*")):
        if f.is_symlink():
            raise ValueError("Symlink in stage artifact directory: "+str(f))
        if f.is_file():
            result[f.relative_to(directory).as_posix()] = file_hash(f)
    return result

def baseline_inventory(path):
    root = Path(path)/"codemap"
    result = {}
    for name in BASE_FILES:
        p = root/name
        if p.is_file():
            if p.is_symlink():
                raise ValueError("Baseline artifact symlink: "+name)
            result[name] = file_hash(p)
    for required in ("architecture_evidence.json","system_profile.json","component_model.json"):
        if required not in result:
            raise ValueError("Missing baseline artifact: "+required)
    q = load(root/"quality_report.json") if "quality_report.json" in result else None
    if q is not None and q.get("status") not in PASS:
        raise ValueError("Existing baseline quality gate did not pass")
    snapshot = load(root/"architecture_evidence.json")["snapshot"]
    if not snapshot.get("ingested_file_digest"):
        raise ValueError("No baseline source fingerprint")
    return result, q["status"] if q else "passed_with_warnings", snapshot

def verify_source(config,snapshot):
    # Use the same ingestion and complete file-inventory fingerprint as V2.2.
    from .ingest import CodeIngestor
    from .architecture_pipeline import TEST_IGNORE_PATTERNS
    from .ai.architecture_evidence import get_file_inventory
    ing=CodeIngestor(ignore_patterns=set() if config["include_tests"] else TEST_IGNORE_PATTERNS).ingest(config["source"])
    _,fingerprint=get_file_inventory(ing)
    if fingerprint!=snapshot["ingested_file_digest"]:
        raise ValueError("Source snapshot mismatch: use exact analyzed checkout and ingestion settings")

def implementation_hash():
    # Hash implementation files, not credentials or generated project data.
    root=ROOT/"src"
    files=sorted(p for p in root.rglob("*") if p.is_file() and p.suffix in {".py",".html"})
    data={p.relative_to(ROOT).as_posix():file_hash(p) for p in files}
    if (ROOT/"setup.py").is_file():
        data["setup.py"]=file_hash(ROOT/"setup.py")
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def command(config, stage, action="build"):
    out = Path(config["output"])
    src = config["source"]
    base = config["baseline"] or str(out/"baseline")
    testargs = ["--include-tests"] if config["include_tests"] else []
    if stage == "baseline":
        if action != "build" or config["baseline"]:
            return None
        args = [sys.executable, str(ROOT/"setup.py"),src,"--output-dir",base,
                "--engine","langgraph","--architecture-mode","python","--offline",
                "--summary-limit","100","--skip-structural-render",*testargs]
        if config["focus"]:
            args += ["--focus",config["focus"][0]]
        return args
    mod,_,_ = MODULES[stage]
    a = [sys.executable,"-m","src.ai."+mod,action]
    graph = str(out/"knowledge"/"knowledge_graph.json")
    if stage == "knowledge":
        return a+["--run-dir",base]+(["--output-dir",str(out/stage)] if action=="build" else ["--graph",graph])
    if stage == "studio":
        return a+["--explorer-dir",str(out/"explorer"),"--output-dir",str(out/stage)]
    a += ["--source",src,"--run-dir",base,"--graph",graph,"--output-dir",str(out/stage),*testargs]
    directory_flags = [("resolution","resolution-dir"),("journeys","journey-dir"),
                       ("dataflow","flow-dir"),("effects","effects-dir"),
                       ("infrastructure","infra-dir"),("semantic","semantic-dir")]
    # For sequential V2 stage commands, each reads the preceding prefix.
    for upstream,flag in directory_flags:
        if STAGES.index(upstream)<STAGES.index(stage):
            a += ["--"+flag,str(out/upstream)]
    if stage == "explorer" and config["project_name"]:
        a += ["--project-name",config["project_name"]]
    if action == "build":
        if stage == "resolution":
            a += ["--limit",str(config["catalog_limit"])]
        if stage == "journeys":
            a += ["--limit",str(config["operation_limit"]),"--max-hops",str(config["max_hops"]),
                  "--max-functions",str(config["max_functions"])]
            for focus in config["focus"]:
                a += ["--focus",focus]
        if stage == "semantic":
            a += ["--max-requests",str(config["max_requests"])]
            if config["live"]:
                a += ["--live"]
                if config["semantic_cache"]:
                    a += ["--cache-dir",config["semantic_cache"]]
    return a

def launch(args, log_path):
    # Stream stage output to both the console and a private local log. The
    # process gets the existing Python environment; no target code is run
    # by this orchestrator.
    print("  Running:", " ".join(str(x) for x in args[1:]), flush=True)
    log_path.parent.mkdir(parents=True,exist_ok=True)
    with log_path.open("w",encoding="utf-8") as log:
        proc=subprocess.Popen(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,encoding="utf-8",errors="replace",bufsize=1)
        try:
            for line in proc.stdout:
                log.write(line)
                print(line,end="",flush=True)
            code=proc.wait()
        except BaseException:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill();proc.wait()
            raise
    if code:
        raise RuntimeError("Stage exited with code "+str(code)+"; see "+str(log_path))

def graph_source():
    return "flowchart TB\n  START([Start]) --> baseline\n"+"".join(
        f"  {a} --> {b}\n" for a,b in zip(STAGES,STAGES[1:])
    )+"  studio --> END([Complete])\n"

def validate_config(c):
    if not isinstance(c,dict) or set(c)!={"source","baseline","output","include_tests","focus",
            "catalog_limit","operation_limit","max_hops","max_functions","max_requests",
            "live","semantic_cache","project_name"}:
        raise ValueError("Invalid saved pipeline configuration")
    src=Path(c["source"]);out=Path(c["output"])
    if not src.is_dir() or overlap(src,out):
        raise ValueError("Use existing source checkout and separate output folder")
    if c["baseline"]:
        base=Path(c["baseline"])
        if not base.is_dir() or overlap(base,out):
            raise ValueError("Existing baseline must be outside output")
    if c["semantic_cache"]:
        cache=Path(c["semantic_cache"])
        if any(overlap(cache,x) for x in (src,out,*([Path(c["baseline"])] if c["baseline"] else []))):
            raise ValueError("Semantic cache must be separate from source, baseline and output")
        if not c["live"]:
            raise ValueError("Semantic cache is only used with --live")
    if not (1<=c["operation_limit"]<=min(c["catalog_limit"],30) and 1<=c["catalog_limit"]<=100 and 1<=c["max_hops"]<=12 and 1<=c["max_functions"]<=500 and 0<=c["max_requests"]<=30 and len(c["focus"])<=c["operation_limit"]):
        raise ValueError("Invalid operation or request budget")

class State(TypedDict):
    completed: list[str]
    failed: str | None

@dataclass
class Runner:
    config: dict
    manifest: dict
    executor: object = launch
    source_verifier: object = verify_source

    @property
    def out(self):
        return Path(self.config["output"])

    def save(self):
        atomic(self.out/"pipeline_manifest.json",self.manifest)

    def path(self,stage):
        if stage=="baseline" and self.config["baseline"]:
            return Path(self.config["baseline"])
        return self.out/stage

    def run_command(self,stage,action):
        args=command(self.config,stage,action)
        if args:
            self.executor(args,self.out/"logs"/(stage+"-"+action+".log"))

    def evidence(self,stage):
        if stage=="baseline":
            files,q,snap=baseline_inventory(self.path(stage))
            self.source_verifier(self.config,snap)
            return files,q,snap
        _,quality,required=MODULES[stage]
        root=self.path(stage)
        if not (root/required).is_file() or not (root/quality).is_file():
            raise ValueError("Missing output or quality report for "+stage)
        q=load(root/quality)
        if q.get("status") not in PASS:
            raise ValueError("Stage quality gate failed: "+stage)
        return inventory(root),q["status"],None

    def verify_completed(self):
        rows=self.manifest["completed"]
        if [r["stage"] for r in rows]!=list(STAGES[:len(rows)]):
            raise ValueError("Checkpoint does not contain an ordered stage prefix")
        for row in rows:
            stage=row["stage"]
            files,status,snapshot=self.evidence(stage)
            if files!=row["files"] or status!=row["quality"] or snapshot!=row["snapshot"]:
                raise ValueError("Completed artifact changed: "+stage)
            self.run_command(stage,"verify")
            if self.evidence(stage)!=(files,status,snapshot):
                raise ValueError("Verifier modified completed artifacts: "+stage)
        return len(rows)

    def perform(self,stage):
        started=time.monotonic()
        # Require monotonically verified progress, even if LangGraph is rewired.
        done=[r["stage"] for r in self.manifest["completed"]]
        if done!=list(STAGES[:STAGES.index(stage)]) or not set(DEPENDENCIES[stage])<=set(done):
            raise RuntimeError("Dependency order violation")
        location=self.path(stage)
        if location.exists() and not (stage=="baseline" and self.config["baseline"]):
            raise ValueError("Uncommitted stage directory exists: "+str(location))
        self.manifest["active_stage"]=stage
        self.manifest["status"]="running"
        self.save()
        self.run_command(stage,"build")
        files,status,snapshot=self.evidence(stage)
        self.run_command(stage,"verify")
        if self.evidence(stage)!=(files,status,snapshot):
            raise ValueError("Verifier modified stage artifacts: "+stage)
        self.manifest["completed"].append({"stage":stage,"quality":status,"files":files,
                "snapshot":snapshot,"seconds":round(time.monotonic()-started,3)})
        self.manifest["active_stage"]=None
        self.manifest["failure"]=None
        self.save()
        print(f"  Verified {stage}: {status}",flush=True)

    def drive(self,until):
        from langgraph.graph import StateGraph, START, END
        remaining=list(STAGES[len(self.manifest["completed"]):STAGES.index(until)+1])
        if not remaining:
            return
        graph=StateGraph(State)
        def make(stage):
            def node(state:State):
                if state["completed"] != [r["stage"] for r in self.manifest["completed"]]:
                    raise RuntimeError("Graph/checkpoint state diverged")
                try:
                    self.perform(stage)
                except Exception as exc:
                    self.manifest["status"]="failed"
                    self.manifest["failure"]={"stage":stage,"error_type":type(exc).__name__,"message":str(exc)}
                    self.save()
                    print("  FAILED:",stage,str(exc),file=sys.stderr)
                    return {"failed":stage}
                return {"completed":[*state["completed"],stage]}
            return node
        for stage in remaining:
            graph.add_node(stage,make(stage))
        graph.add_edge(START,remaining[0])
        def route(state:State):
            return "stop" if state["failed"] else "next"
        for i,stage in enumerate(remaining):
            if i==len(remaining)-1:
                graph.add_edge(stage,END)
            else:
                graph.add_conditional_edges(stage,route,{"stop":END,"next":remaining[i+1]})
        result=graph.compile().invoke({"completed":[r["stage"] for r in self.manifest["completed"]],
                                      "failed":None})
        if result["failed"]:
            raise RuntimeError("Pipeline stopped at "+result["failed"])

    def archive_uncommitted(self):
        done=len(self.manifest["completed"])
        if done>=len(STAGES):
            return
        stage=STAGES[done]
        loc=self.path(stage)
        if loc.exists() and not (stage=="baseline" and self.config["baseline"]):
            backup=self.out/"abandoned"
            backup.mkdir(exist_ok=True)
            dest=backup/(stage+"-"+str(time.time_ns()))
            loc.rename(dest)
            print("  Preserved incomplete stage:",dest)
        self.manifest["active_stage"]=None
        self.save()

    def finish(self):
        completed=self.manifest["completed"]
        if len(completed)==len(STAGES):
            self.manifest["status"]="passed_with_warnings" if any(r["quality"]!="passed" for r in completed) else "passed"
        else:
            self.manifest["status"]="partial"
        self.manifest["active_stage"]=None
        self.manifest["failure"]=None
        self.save()
        summary(self.manifest)

def summary(m):
    print("\nCodeMap V2 intelligence:",m["status"])
    print("Verified:",len(m["completed"]),"/",len(STAGES))
    for r in m["completed"]:
        print(f"  {r['stage']:18s} {r['quality']:22s} {r['seconds']:.3f}s")
    root=Path(m["config"]["output"])
    if (root/"explorer"/"index.html").is_file() and any(r["stage"]=="explorer" for r in m["completed"]):
        print("Explorer:",root/"explorer"/"index.html")
    if any(r["stage"]=="studio" for r in m["completed"]):
        print("Studio:",root/"studio"/"operation_studio.html")
    print("Manifest:",root/"pipeline_manifest.json")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    run=sub.add_parser("run")
    run.add_argument("--source",type=Path,required=True)
    run.add_argument("--run-dir",type=Path,help="Existing Python baseline. Omit to build offline baseline.")
    run.add_argument("--output-dir",type=Path,required=True)
    run.add_argument("--project-name")
    run.add_argument("--include-tests",action="store_true")
    run.add_argument("--focus",action="append",default=[])
    run.add_argument("--catalog-limit",type=int,default=12)
    run.add_argument("--operation-limit",type=int,default=6)
    run.add_argument("--max-hops",type=int,default=6)
    run.add_argument("--max-functions",type=int,default=80)
    run.add_argument("--live",action="store_true",help="Only semantic stage makes optional LLM calls")
    run.add_argument("--max-requests",type=int,default=6)
    run.add_argument("--semantic-cache-dir",type=Path)
    run.add_argument("--until",choices=STAGES,default="studio")
    run.add_argument("--resume",action="store_true")
    ver=sub.add_parser("verify")
    ver.add_argument("--output-dir",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        out=a.output_dir.resolve()
        if a.action=="run":
            c={"source":str(a.source.resolve()),"baseline":str(a.run_dir.resolve()) if a.run_dir else None,
               "output":str(out),"include_tests":a.include_tests,"focus":a.focus,
               "catalog_limit":a.catalog_limit,"operation_limit":a.operation_limit,"max_hops":a.max_hops,
               "max_functions":a.max_functions,"live":a.live,"max_requests":a.max_requests,
               "semantic_cache":str(a.semantic_cache_dir.resolve()) if a.semantic_cache_dir else None,
               "project_name":a.project_name}
            validate_config(c)
            if not a.resume and out.exists() and (not out.is_dir() or any(out.iterdir())):
                raise ValueError("Choose fresh output directory or --resume")
            if a.resume and not (out/"pipeline_manifest.json").is_file():
                raise ValueError("No checkpoint to resume")
            out.mkdir(parents=True,exist_ok=True)
        else:
            if not (out/"pipeline_manifest.json").is_file():
                raise ValueError("No checkpoint to verify")
        with (out/".pipeline.lock").open("a+") as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Another intelligence pipeline process is using this directory")
            path=out/"pipeline_manifest.json"
            if a.action=="verify" or a.resume:
                m=load(path)
                if m.get("schema")!=SCHEMA or m["config"]["output"]!=str(out):
                    raise ValueError("Checkpoint schema or location differs")
                if m.get("implementation_sha256")!=implementation_hash():
                    raise ValueError("CodeMap implementation changed; start a fresh V2 run")
                if a.action=="run" and m["config"]!=c:
                    raise ValueError("Resume requires identical source, baseline and analysis settings")
                c=m["config"];validate_config(c)
            else:
                if path.exists():
                    raise ValueError("Checkpoint already exists")
                m={"schema":SCHEMA,"implementation_sha256":implementation_hash(),"config":c,"status":"running","completed":[],
                   "active_stage":None,"failure":None,"runtime_verified":False,"semantic_claims_verified":False}
                atomic(path,m)
                (out/"intelligence_pipeline.mmd").write_text(graph_source(),encoding="utf-8")
            runner=Runner(c,m)
            runner.verify_completed()
            if a.action=="verify":
                summary(m)
                return 0 if m["completed"] else 1
            if a.resume:
                runner.archive_uncommitted()
            try:
                runner.drive(a.until)
                runner.finish()
            except KeyboardInterrupt:
                m["status"]="interrupted";runner.save();return 130
            except Exception as exc:
                m["status"]="failed"
                if not m.get("failure"):
                    m["failure"]={"stage":m.get("active_stage"),"error_type":type(exc).__name__,"message":str(exc)}
                runner.save()
                raise
        return 0
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,ImportError) as exc:
        print("Intelligence pipeline:",exc,file=sys.stderr);return 1

if __name__=="__main__":
    raise SystemExit(main())

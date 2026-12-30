"""Loopback-only UI for verified CodeMap V2.15 run artifacts and local jobs."""
from __future__ import annotations
import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

STATIC=Path(__file__).resolve().parent
ROOT=STATIC.parent
ID=re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,159}$")
PASS={"passed","passed_with_warnings"}
REPORTS={
    "explorer":("explorer","index.html","Architecture explorer"),
    "studio":("studio","operation_studio.html","Operation studio"),
    "journeys":("journeys","journey_explorer.html","Operation journeys"),
    "dataflow":("dataflow","dataflow_explorer.html","Data lineage"),
    "effects":("effects","state_effects_explorer.html","State and effects"),
    "infrastructure":("infrastructure","infrastructure_explorer.html","Infrastructure"),
    "semantic":("semantic","application_understanding.html","Semantic explanations"),
}
ACTIONS={
    "qa":("repository_qa","ask","answer.html","quality.json"),
    "impact":("change_impact","build","change_impact.html","impact_quality.json"),
    "git":("git_change_intelligence","build","git_change.html","git_change_quality.json"),
    "compare":("architecture_comparison","build","architecture_comparison.html","comparison_quality.json"),
}

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def sha(data):
    return hashlib.sha256(data).hexdigest()

def bounded_read(path,limit=100_000_000):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:
        raise ValueError("Artifact missing, unsafe, or too large")
    with path.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise ValueError("Artifact too large")
    return data

def child(root,name):
    if not isinstance(name,str) or not ID.fullmatch(name) or name in {".",".."}:
        raise ValueError("Invalid identifier")
    path=root/name
    if path.is_symlink() or path.resolve().parent!=root:
        raise ValueError("Unsafe path")
    return path

def inside(path,root):
    p=Path(path).expanduser().resolve()
    if p!=root and root not in p.parents:
        raise ValueError("Path outside allowed local root")
    return p

def relative_file(root,stage,name):
    d=child(root,stage)
    if not d.is_dir():
        raise ValueError("Stage not present")
    p=child(d,name)
    return p

def manifest(run):
    m=read(child(run,"pipeline_manifest.json"))
    if m.get("schema")!="2.15" or m.get("config",{}).get("output")!=str(run):
        raise ValueError("Not a V2.15 run at its recorded location")
    rows=m.get("completed",[])
    allowed=("baseline","knowledge","resolution","journeys","dataflow","effects","infrastructure","semantic","explorer","studio")
    if not isinstance(rows,list) or [r["stage"] for r in rows]!=list(allowed[:len(rows)]):
        raise ValueError("Invalid checkpoint stage prefix")
    return m

def artifact(run,m,stage,name):
    row=next((r for r in m["completed"] if r["stage"]==stage and r["quality"] in PASS),None)
    if not row or name not in row["files"]:
        raise ValueError("Artifact not checkpointed as verified")
    data=bounded_read(relative_file(run,stage,name))
    if sha(data)!=row["files"][name]:
        raise ValueError("Artifact changed since checkpoint; verify the run")
    return data

def text(value,name,limit=512,required=False):
    if not isinstance(value,str) or len(value)>limit or (required and not value.strip()) or "\x00" in value:
        raise ValueError("Invalid "+name)
    return value.strip()

def flag(data,key):
    v=data.get(key,False)
    if type(v) is not bool:
        raise ValueError("Invalid "+key)
    return v

def number(data,key,low,high,default):
    v=data.get(key,default)
    if type(v) is not int or not low<=v<=high:
        raise ValueError("Invalid "+key)
    return v

class Workspace:
    def __init__(self,runs,source_root):
        self.runs=Path(runs).resolve()
        self.runs.mkdir(parents=True,exist_ok=True)
        self.source_root=Path(source_root).expanduser().resolve()
        if not self.source_root.is_dir():
            raise ValueError("Source root does not exist")
        self.jobs={}
        self.lock=threading.RLock()
        self.token=secrets.token_urlsafe(32)
        self.job_root=self.runs/".workspace_jobs"
        if self.job_root.is_symlink():
            raise ValueError("Unsafe workspace job directory")
        self.job_root.mkdir(exist_ok=True)

    def run(self,rid):
        p=child(self.runs,rid)
        if not p.is_dir():
            raise ValueError("Run not found")
        return p

    def list_runs(self):
        rows=[]
        for p in self.runs.iterdir():
            if p.is_symlink() or not p.is_dir() or not ID.fullmatch(p.name):
                continue
            try:
                m=manifest(p);c=m["config"]
                rows.append({"id":p.name,"name":c.get("project_name") or Path(c["source"]).name,
                             "status":m["status"],"completed":len(m["completed"]),"live":bool(c.get("live")),
                             "updated":p.stat().st_mtime})
            except (OSError,ValueError,TypeError,KeyError):
                continue
        return sorted(rows,key=lambda x:x["updated"],reverse=True)

    def details(self,rid):
        run=self.run(rid);m=manifest(run);c=m["config"]
        d={"id":rid,"name":c.get("project_name") or Path(c["source"]).name,"status":m["status"],
           "stages":[{"stage":r["stage"],"quality":r["quality"],"seconds":r["seconds"]} for r in m["completed"]],
           "active_stage":m.get("active_stage"),"failure":m.get("failure"),"live":bool(c.get("live")),
           "reports":[{"key":k,"title":v[2]} for k,v in REPORTS.items() if any(r["stage"]==v[0] and v[1] in r["files"] for r in m["completed"])],
           "coverage":{},"components":[],"links":[],"operations":[],"symbols":[],"semantic":{},
           "snapshot":{},"actions":self.action_history(run)}
        if any(r["stage"]=="explorer" for r in m["completed"]):
            model=json.loads(artifact(run,m,"explorer","explorer_model.json"))
            g=model["graph"];ns={n["id"]:n for n in g["nodes"]}
            own={}
            for n in g["nodes"]:
                if n.get("component_id"):
                    own[n["component_id"]]=own.get(n["component_id"],0)+int(n["kind"]=="module")
            d.update(coverage=model["coverage"],snapshot=model["snapshot"],
                     components=[{"id":n["id"],"label":n["label"],"role":n.get("role"),
                                  "description":n.get("description"),"modules":own.get(n["id"],0)}
                                 for n in g["nodes"] if n["kind"]=="component"],
                     links=[{"source":e["source"],"target":e["target"],"kind":e["kind"],"count":len(e["edge_ids"])}
                            for e in g["component_links"]],
                     operations=[{"key":o["root_function_key"],"functions":len(o["functions"]),
                                  "calls":len(o["static_path_witnesses"]),"data":len(o["data"]["trace_witnesses"])}
                                 for o in model["operations"]],
                     symbols=[{"key":n["key"],"kind":n["kind"],"label":n["label"],"component_id":n.get("component_id"),
                               "description":n.get("description"),"source_refs":n.get("source_refs",[])}
                              for n in g["nodes"] if n["kind"] in {"module","function"}],
                     semantic=model["quality"]["semantic"].get("coverage",{}))
        return d

    def action_history(self,run):
        root=run/"workspace_actions"
        if root.is_symlink() or not root.is_dir():
            return []
        result=[]
        for path in root.iterdir():
            if path.is_symlink() or not path.is_dir() or not ID.fullmatch(path.name):
                continue
            try:
                receipt=read(child(path,"receipt.json"))
                if receipt["kind"] in ACTIONS and receipt["status"] in PASS:
                    result.append({"id":path.name,"kind":receipt["kind"],"title":receipt["title"],"status":receipt["status"],"created":receipt["created"]})
            except (OSError,KeyError,ValueError,TypeError):
                continue
        return sorted(result,key=lambda x:x["created"],reverse=True)[:50]

    def report(self,rid,key):
        p=self.run(rid);m=manifest(p)
        if key == "paths":
            from .path_visualization import model_from_explorer, render
            model = json.loads(artifact(p,m,"explorer","explorer_model.json"))
            quality = json.loads(artifact(p,m,"explorer","explorer_quality.json"))
            return render(model_from_explorer(model,quality)).encode("utf-8")
        if key not in REPORTS:
            raise ValueError("Unknown report")
        stage,name,_=REPORTS[key]
        return artifact(p,m,stage,name)

    def action_report(self,rid,aid):
        p=self.run(rid);act=child(child(p,"workspace_actions"),aid)
        r=read(child(act,"receipt.json"))
        if r["status"] not in PASS or r["kind"] not in ACTIONS:
            raise ValueError("Action report not verified")
        data=bounded_read(child(act,ACTIONS[r["kind"]][2]))
        if sha(data)!=r["html_sha256"]:
            raise ValueError("Action report changed after verification")
        return data

    def source(self,path):
        p=inside(text(path,"source path",4096,True),self.source_root)
        if not p.is_dir() or p==self.runs or self.runs in p.parents or p in self.runs.parents:
            raise ValueError("Choose a source checkout separate from runs")
        return p

    def _pipeline(self,c,run,resume=False):
        source=self.source(c["source"])
        a=[sys.executable,"-m","src.intelligence_pipeline","run","--source",str(source),
           "--output-dir",str(run)]
        if c.get("baseline"):
            baseline=inside(c["baseline"],self.runs)
            if baseline==self.runs or not (baseline/"codemap"/"architecture_evidence.json").is_file():
                raise ValueError("Baseline must be a saved Python run beneath runs root")
            a+=["--run-dir",str(baseline)]
        if c.get("project_name"):a+=["--project-name="+text(c["project_name"],"project name",120)]
        if c["include_tests"]:a+=["--include-tests"]
        for f in c["focus"]:a+=["--focus="+text(f,"focus",512,True)]
        for k in ("catalog_limit","operation_limit","max_hops","max_functions","max_requests"):
            a+=["--"+k.replace("_","-"),str(c[k])]
        if c["live"]:
            a+=["--live"]
            if c.get("semantic_cache"):
                a+=["--semantic-cache-dir",str(inside(c["semantic_cache"],self.runs))]
        if resume:a+=["--resume"]
        return a

    def start(self,data):
        kind=data.get("kind")
        with self.lock:
            if any(j["status"] in {"queued","running"} for j in self.jobs.values()):
                raise ValueError("Another workspace job is active")
            jid=time.strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(4)
            commands=[];act=None;title=""
            if kind=="analyze":
                src=self.source(data.get("source",""))
                name=text(data.get("name",""),"project name",120) or src.name
                rid="workspace-"+jid;run=child(self.runs,rid)
                live=flag(data,"live")
                limit=number(data,"operation_limit",1,12,6)
                focus=text(data.get("focus",""),"focus")
                c={"source":str(src),"baseline":text(data.get("baseline",""),"baseline",4096) or None,
                   "project_name":name,"focus":[focus] if focus else [],"include_tests":flag(data,"include_tests"),
                   "catalog_limit":12,"operation_limit":limit,"max_hops":6,"max_functions":80,
                   "max_requests":number(data,"max_requests",0,9,6),"live":live,
                   "semantic_cache":str(self.runs/"semantic-cache") if live else None}
                commands=[self._pipeline(c,run)]
            else:
                rid=text(data.get("run",""),"run",160,True);run=self.run(rid);m=manifest(run)
                if kind=="verify":
                    self.source(m["config"]["source"])
                    commands=[[sys.executable,"-m","src.intelligence_pipeline","verify","--output-dir",str(run)]]
                elif kind=="resume":
                    c=m["config"]
                    if c["live"] and not flag(data,"live"):
                        raise ValueError("Confirm live provider access to resume this run")
                    commands=[self._pipeline(c,run,True)]
                elif kind in ACTIONS:
                    # Do not use a modified explorer as evidence.
                    artifact(run,m,"explorer","explorer_model.json")
                    artifact(run,m,"explorer","explorer_quality.json")
                    act=child(child(run,"workspace_actions"),jid)
                    mod,verb,_,_=ACTIONS[kind]
                    common=[sys.executable,"-m",("codemap_workspace." if kind=="compare" else "src.ai.")+mod]
                    tail=["--explorer-dir",str(run/"explorer"),"--output-dir",str(act)]
                    extra=[]
                    if kind=="qa":
                        title=text(data.get("question",""),"question",2000,True)
                        extra=["--question="+title]
                        operation=text(data.get("operation",""),"operation",512)
                        if operation:extra+=["--operation="+operation]
                        if flag(data,"live"):extra+=["--live"]
                    elif kind=="impact":
                        selector=data.get("selector")
                        if selector not in {"function","module"}:raise ValueError("Choose function or module")
                        title=text(data.get("symbol",""),"symbol",512,True)
                        extra=["--"+selector+"="+title]
                    elif kind=="compare":
                        repo=self.source(data.get("repo",""))
                        head_id=text(data.get("head_run",""),"head run",160,True)
                        if head_id==rid:raise ValueError("Select a separate head run")
                        hr=self.run(head_id);hm=manifest(hr)
                        artifact(hr,hm,"explorer","explorer_model.json")
                        artifact(hr,hm,"explorer","explorer_quality.json")
                        title=rid+" → "+head_id
                        tail+=["--repo",str(repo),"--head-explorer-dir",str(hr/"explorer")]
                        scope=text(data.get("scope",""),"private scope",256)
                        if scope:
                            def baseline(p,doc):
                                result=inside(doc["config"].get("baseline") or p/"baseline",self.runs)
                                if not (result/"codemap"/"function_selection.json").is_file():
                                    raise ValueError("Selected run has no Python summary selection artifact")
                                return str(result)
                            tail+=["--base-summary-run",baseline(run,m),"--head-summary-run",baseline(hr,hm),"--scope="+scope]
                    else:
                        repo=self.source(data.get("repo",""))
                        base=text(data.get("base",""),"base revision",128,True)
                        head=text(data.get("head",""),"head revision",128,True)
                        title=base+" → "+head
                        tail+=["--repo",str(repo)]
                        extra=["--base="+base,"--head="+head]
                    commands=[common+[verb]+tail+extra, common+["verify"]+tail]
                else:
                    raise ValueError("Unknown action")
            job={"id":jid,"run":rid,"kind":kind,"status":"queued","created":time.time(),
                 "log":str(self.job_root/(jid+".log")),"action_id":jid if act else None,
                 "title":title,"error":None}
            self.jobs[jid]=job
            thread=threading.Thread(target=self._work,args=(job,commands,act),daemon=True)
            thread.start()
            return self.public(job)

    def public(self,j):
        return {k:v for k,v in j.items() if k not in {"log","_process"}}

    def _work(self,j,commands,act):
        with self.lock:j["status"]="running"
        try:
            with Path(j["log"]).open("w",encoding="utf-8") as f:
                for args in commands:
                    p=subprocess.Popen(args,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,env={**os.environ,"PYTHONUNBUFFERED":"1"})
                    with self.lock:j["_process"]=p
                    code=p.wait()
                    with self.lock:j.pop("_process",None)
                    if code:raise RuntimeError("Command failed (exit "+str(code)+")")
            if act:
                _,_,html,quality=ACTIONS[j["kind"]]
                data=bounded_read(child(act,html))
                q=read(child(act,quality))
                if q.get("status") not in PASS:
                    raise ValueError("Action verification did not pass")
                receipt={"kind":j["kind"],"title":j["title"],"status":q["status"],
                         "created":j["created"],"html_sha256":sha(data)}
                # Receipt is written only after the native verify command succeeds.
                with child(act,"receipt.json").open("x",encoding="utf-8") as f:json.dump(receipt,f)
            with self.lock:j["status"]="completed"
        except Exception as exc:
            with self.lock:j["status"]="failed";j["error"]=str(exc)
        finally:
            with self.lock:j.pop("_process",None)

    def job_list(self):
        with self.lock:
            return [self.public(j) for j in sorted(self.jobs.values(),key=lambda j:j["created"],reverse=True)][:30]

    def job(self,jid):
        with self.lock:
            j=self.jobs.get(jid)
            if not j:raise ValueError("Job not found")
            d=self.public(j)
        p=Path(j["log"])
        if p.exists():
            with p.open("rb") as f:
                f.seek(max(0,p.stat().st_size-30000))
                d["tail"]=f.read(30000).decode("utf-8",errors="replace")
        else:d["tail"]=""
        return d

class Handler(http.server.BaseHTTPRequestHandler):
    server_version="CodeMapWorkspace/2.18"
    def log_message(self,*args):pass
    @property
    def ws(self):return self.server.workspace
    def respond(self,status,data,mime="application/json; charset=utf-8",artifact=False):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        csp=("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'" if artifact
             else "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-src 'self'; frame-ancestors 'none'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("Content-Security-Policy",csp)
        self.end_headers()
        self.wfile.write(data)
    def reject_host(self):
        if self.headers.get("Host")!=self.server.expected_host:
            self.respond(403,{"error":"Loopback host required"});return True
        return False
    def do_GET(self):
        if self.reject_host():return
        parts=urlsplit(self.path).path.strip("/").split("/")
        try:
            path="/"+"/".join(parts)
            static={"/":("index.html","text/html"),"/app.js":("app.js","application/javascript"),"/styles.css":("styles.css","text/css")}
            if path in static:
                name,mime=static[path];self.respond(200,bounded_read(STATIC/name),mime+"; charset=utf-8");return
            if path=="/api/bootstrap":
                self.respond(200,{"token":self.ws.token,"runs":self.ws.list_runs(),"jobs":self.ws.job_list(),"source_root":str(self.ws.source_root)});return
            if path=="/api/runs":self.respond(200,self.ws.list_runs());return
            if path=="/api/jobs":self.respond(200,self.ws.job_list());return
            if len(parts)==3 and parts[:2]==["api","runs"]:
                self.respond(200,self.ws.details(parts[2]));return
            if len(parts)==3 and parts[:2]==["api","jobs"]:
                self.respond(200,self.ws.job(parts[2]));return
            if len(parts)==3 and parts[0]=="report":
                self.respond(200,self.ws.report(parts[1],parts[2]),"text/html; charset=utf-8",True);return
            if len(parts)==3 and parts[0]=="action":
                self.respond(200,self.ws.action_report(parts[1],parts[2]),"text/html; charset=utf-8",True);return
            self.respond(404,{"error":"Not found"})
        except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
            self.respond(400,{"error":str(exc)})
    def do_POST(self):
        if self.reject_host():return
        if self.headers.get("Origin")!="http://"+self.server.expected_host or not secrets.compare_digest(self.headers.get("X-CodeMap-Token",""),self.ws.token):
            self.respond(403,{"error":"Local workspace session required"});return
        if self.path!="/api/jobs":
            self.respond(404,{"error":"Not found"});return
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 1<=length<=16384 or self.headers.get_content_type()!="application/json":
                raise ValueError("Invalid request body")
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):raise ValueError("Object required")
            self.respond(202,self.ws.start(data))
        except (OSError,ValueError,KeyError,TypeError) as exc:self.respond(400,{"error":str(exc)})

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs-dir",type=Path,default=ROOT/"runs")
    p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--port",type=int,default=8765)
    a=p.parse_args(argv)
    ws=Workspace(a.runs_dir,a.source_root)
    server=http.server.ThreadingHTTPServer(("127.0.0.1",a.port),Handler)
    server.workspace=ws
    server.expected_host="127.0.0.1:"+str(server.server_port)
    print("CodeMap workspace: http://"+server.expected_host,flush=True)
    print("Local files only. Keep this server on loopback.",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
    return 0

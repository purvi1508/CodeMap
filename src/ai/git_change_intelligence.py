"""V2.13 read-only Git snapshot comparison and conservative analysis refresh planning."""
from __future__ import annotations
import argparse
import ast
import copy
import io
import json
import os
from collections import defaultdict
from pathlib import Path
import re
import subprocess
import sys
import tokenize

from .code_knowledge_graph import digest, read, write
from .architecture_evidence import is_config
from .repository_qa import load_explorer
from .change_impact import reverse_walk, esc

SCHEMA="2.13"
LIMITS=[
    "Only committed snapshots are compared. No checkout, worktree edits, repository execution, remote fetch, or LLM requests.",
    "Python AST comparisons cover module-level functions and direct class methods, matching the V2 source index. Nested/conditional definitions are not separately matched.",
    "AST equality is syntactic, not behavioral equivalence; source-only changes and changed surrounding context can affect runtime or summaries.",
    "Git rename matching is heuristic. Ambiguous same-name definitions are not paired. Cross-file function moves are not inferred.",
    "Baseline exposure uses the saved resolved graph only, and may miss newly added dependencies, dynamic calls, excluded files or incomplete indexing.",
    "An explorer commit match establishes recorded revision identity, not independent equality of ingested files. Verify the baseline against its source separately.",
    "Refresh planning is conservative. No existing artifact is automatically reused, rewritten, or asserted valid for the new snapshot.",
]
OID=re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")


def git(repo,*args):
    try:
        return subprocess.check_output(["git","--no-pager","-C",str(repo),*args],stderr=subprocess.PIPE,timeout=120,env={**os.environ, 'GIT_NO_LAZY_FETCH':'1'})
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as e:
        raise ValueError("Git command failed: "+args[0]) from e


def commit(repo,ref):
    if not isinstance(ref,str) or not ref:
        raise ValueError("Missing Git revision")
    result=git(repo,"rev-parse","--verify","--end-of-options",ref+"^{commit}").decode("ascii").strip()
    if not OID.fullmatch(result):raise ValueError("Invalid commit object ID")
    return result


def tree(repo,sha):
    result={}
    for item in git(repo,"ls-tree","-rz","--full-tree",sha).split(b"\0"):
        if not item:continue
        meta,path=item.split(b"\t",1)
        mode,kind,oid=meta.decode("ascii").split()
        # Fail explicitly for non-UTF8 paths instead of conflating identities.
        result[path.decode("utf-8")]={"mode":mode,"kind":kind,"oid":oid}
    return result


def changes(repo,base,head):
    parts=git(repo,"diff","--no-ext-diff","--no-textconv","--name-status","-z","--find-renames=50%",base,head,"--").split(b"\0")
    if parts[-1]!=b"":raise ValueError("Unexpected Git diff format")
    parts.pop();i=0;result=[]
    while i<len(parts):
        status=parts[i].decode("ascii");i+=1
        kind=status[0]
        if kind in {"R","C"}:
            a,b=parts[i:i+2];i+=2
            old,new=a.decode("utf-8"),b.decode("utf-8")
        elif kind in {"A","D","M","T"}:
            p=parts[i].decode("utf-8");i+=1
            old=None if kind=="A" else p
            new=None if kind=="D" else p
        else:raise ValueError("Unsupported Git diff status: "+status)
        result.append({"status":status,"old_path":old,"new_path":new})
    return result


def function_index(text,path):
    root=ast.parse(text,filename=path,type_comments=True)
    lines=text.splitlines(keepends=True)
    result=defaultdict(list)
    def add(n,q):
        first=min([n.lineno,*[x.lineno for x in n.decorator_list]])
        sig={"kind":type(n).__name__,"args":ast.dump(n.args,include_attributes=False),
             "returns":ast.dump(n.returns,include_attributes=False) if n.returns else None,
             "decorators":[ast.dump(x,include_attributes=False) for x in n.decorator_list],
             "type_params":[ast.dump(x,include_attributes=False) for x in getattr(n,"type_params",[])],"type_comment":n.type_comment}
        result[q].append({"key":f"{path}::{q}@{n.lineno}","qualified":q,"start_line":n.lineno,
            "end_line":n.end_lineno,"ast_digest":digest(ast.dump(n,include_attributes=False)),
            "signature_digest":digest(sig),"source_digest":digest("".join(lines[first-1:n.end_lineno]))})
    f=(ast.FunctionDef,ast.AsyncFunctionDef)
    for n in root.body:
        if isinstance(n,f):add(n,n.name)
        elif isinstance(n,ast.ClassDef):
            for x in n.body:
                if isinstance(x,f):add(x,n.name+"."+x.name)
    context=copy.deepcopy(root)
    context.body=[n for n in context.body if not isinstance(n,f)]
    for n in context.body:
        if isinstance(n,ast.ClassDef):n.body=[x for x in n.body if not isinstance(x,f)]
    return result,digest(ast.dump(context,include_attributes=False))


def parse_blob(repo,entry,path,max_blob_bytes):
    if not entry:return {"status":"absent","functions":{},"context_digest":None}
    if entry["kind"]!="blob" or entry["mode"] not in {"100644","100755"}:
        return {"status":"non_regular_blob","functions":{},"context_digest":None}
    oid=entry["oid"]
    if int(git(repo,"cat-file","-s",oid))>max_blob_bytes:
        return {"status":"blob_budget_exceeded","functions":{},"context_digest":None}
    blob=git(repo,"cat-file","blob",oid)
    try:
        encoding,_=tokenize.detect_encoding(io.BytesIO(blob).readline)
        text=blob.decode(encoding)
        functions,context=function_index(text,path)
    except (UnicodeError,SyntaxError,ValueError,LookupError,RecursionError,OverflowError):
        return {"status":"parse_unavailable","functions":{},"context_digest":None}
    return {"status":"parsed","functions":dict(functions),"context_digest":context}


def compare_functions(old,new):
    if any(x["status"] not in {"parsed","absent"} for x in (old,new)):
        return [],"unavailable"
    a,b=old["functions"],new["functions"]
    rows=[]
    for name in sorted(a.keys()|b.keys()):
        before=a.get(name,[]);after=b.get(name,[])
        if len(before)>1 or len(after)>1:
            rows.append({"qualified":name,"status":"ambiguous_definition","old":before,"new":after})
            continue
        x=before[0] if before else None;y=after[0] if after else None
        if x is None:status="added"
        elif y is None:status="removed"
        elif x["ast_digest"]!=y["ast_digest"]:status="modified"
        elif x["source_digest"]!=y["source_digest"]:status="source_only_changed"
        elif x["key"]!=y["key"] or x["end_line"]!=y["end_line"]:status="relocated"
        else:status="unchanged"
        rows.append({"qualified":name,"status":status,"old":before,"new":after,
                     "signature_changed":bool(x and y and x["signature_digest"]!=y["signature_digest"])})
    return rows,"compared"


def baseline_exposure(m,files,max_depth,max_nodes):
    nodes={n["id"]:n for n in m["graph"]["nodes"]}
    functions={n["key"]:n for n in nodes.values() if n["kind"]=="function"}
    oldpaths={f["old_path"] for f in files if f["old_path"] and f["old_path"].endswith(".py")}
    direct=set()
    unmatched=[]
    for f in files:
        for r in f["functions"]:
            if r["status"] not in {"modified","removed","source_only_changed","ambiguous_definition","relocated"}:continue
            for x in r["old"]:
                n=functions.get(x["key"])
                if n:direct.add(n["id"])
                else:unmatched.append(x["key"])
    # Any changed file can alter module/class context, names or bindings.
    # Include ALL baseline functions in changed files as conservative review seeds,
    # but keep exact changed-definition seeds separate.
    local={n["id"] for n in functions.values() if any(ref.get("file") in oldpaths for ref in n.get("source_refs",[]))}
    seeds=direct|local
    edges=[e for e in m["graph"]["edges"] if e["kind"]=="CALLS_STATIC" and nodes[e["source"]]["kind"]==nodes[e["target"]]["kind"]=="function"]
    if len(seeds)>max_nodes:
        return {"status":"seed_budget_exceeded","direct_keys":sorted(nodes[k]["key"] for k in direct),"context_seed_count":len(seeds),
                "unmatched_old_keys":sorted(set(unmatched)),"call_paths":[],"operation_candidates":[]}
    walk=reverse_walk(seeds,edges,max_depth,max_nodes)
    ops={o["function_id"] for o in m["operation_candidates"]}|{o["root_function_id"] for o in m["operations"]}|{k for d in m["entry_declarations"] for k in d["handler_ids"]}
    edge_map={e["id"]:e for e in edges}
    paths=[{"function_key":nodes[r["node_id"]]["key"],"seed_key":nodes[r["seed_id"]]["key"],"distance":r["distance"],
            "links":[edge_map[k] for k in r["edge_ids"]]} for r in walk["rows"]]
    callers=[nodes[r["node_id"]]["key"] for r in walk["rows"] if r["distance"]]
    return {"status":"bounded_baseline_candidates","direct_keys":sorted(nodes[k]["key"] for k in direct),
            "context_seed_count":len(seeds),"context_seed_keys":sorted(nodes[k]["key"] for k in seeds),
            "unmatched_old_keys":sorted(set(unmatched)),"frontier":walk["frontier"],"call_paths":paths,
            "caller_keys":sorted(callers),"operation_candidates":sorted(nodes[k]["key"] for k in ops&{r["node_id"] for r in walk["rows"]})}


def relationship_diff(before,after):
    """Compare typed static relationship pairs, independent of line-number IDs.
    Duplicate stable names are excluded rather than accidentally merged."""
    def inventory(m):
        nodes={n["id"]:n for n in m["graph"]["nodes"]}
        names=defaultdict(list)
        for n in nodes.values():
            if n["kind"] in {"function","module"}:
                stable=n["key"].rsplit("@",1)[0] if n["kind"]=="function" else n["key"]
                names[(n["kind"],stable)].append(n["id"])
        return names
    inventories=[inventory(m) for m in (before,after)]
    ambiguous={key for names in inventories for key,ids in names.items() if len(ids)>1}
    def collect(m,names):
        stable={ids[0]:key[1] for key,ids in names.items() if key not in ambiguous}
        pairs=defaultdict(list); skipped=0
        for e in m["graph"]["edges"]:
            if e["kind"] not in {"CALLS_STATIC","IMPORTS_STATIC"}:continue
            if e["source"] not in stable or e["target"] not in stable:
                skipped+=1
                continue
            pairs[(e["kind"],stable[e["source"]],stable[e["target"]])].append(e)
        return pairs,skipped
    a,skip_a=collect(before,inventories[0]);b,skip_b=collect(after,inventories[1])
    rows=[]
    for k in sorted(a.keys()|b.keys()):
        x=a.get(k,[]);y=b.get(k,[])
        if len(x)==len(y):continue
        rows.append({"kind":k[0],"source":k[1],"target":k[2],"status":"added_pair" if not x else "removed_pair" if not y else "observation_count_changed",
                     "old_edges":sorted(x,key=lambda e:e["id"]),"new_edges":sorted(y,key=lambda e:e["id"])})
    return {"rows":rows,"old_skipped_ambiguous_edges":skip_a,"new_skipped_ambiguous_edges":skip_b,
            "note":"Pairs and counts only; line relocation or target changes at individual call sites with unchanged pair counts are not tracked. Renamed paths may appear as removed/added pairs."}


def build(repo,base,head,explorer=None,head_explorer=None,*,max_blob_bytes=2_000_000,max_depth=8,max_nodes=500):
    if not (type(max_blob_bytes) is int and 1<=max_blob_bytes<=50_000_000 and type(max_depth) is int and 1<=max_depth<=30 and type(max_nodes) is int and 1<=max_nodes<=10000):
        raise ValueError("Invalid comparison bounds")
    base=commit(repo,base);head=commit(repo,head)
    if explorer is not None:
        recorded=explorer["snapshot"].get("git_commit")
        if not isinstance(recorded,str) or not re.fullmatch(r"[0-9a-fA-F]{7,64}",recorded) or commit(repo,recorded)!=base:
            raise ValueError("Explorer recorded commit must match --base")
    if head_explorer is not None:
        if explorer is None:raise ValueError("Head explorer requires a baseline explorer")
        recorded=head_explorer["snapshot"].get("git_commit")
        if not isinstance(recorded,str) or not re.fullmatch(r"[0-9a-fA-F]{7,64}",recorded) or commit(repo,recorded)!=head:
            raise ValueError("Head explorer recorded commit must match --head")
    oldtree,newtree=tree(repo,base),tree(repo,head)
    files=[]
    counts=defaultdict(int)
    for change in changes(repo,base,head):
        old,new=change["old_path"],change["new_path"]
        a,b=oldtree.get(old),newtree.get(new)
        py=any(p and p.endswith(".py") for p in (old,new))
        config=any(p and is_config(p) for p in (old,new))
        row={**change,"old_entry":a,"new_entry":b,"category":"python" if py else "configuration" if config else "other","functions":[]}
        if py:
            # A rename to/from a non-Python extension is a removal/addition
            # in the Python index; don't parse the non-Python side.
            before=parse_blob(repo,a,old,max_blob_bytes) if old and old.endswith(".py") else parse_blob(repo,None,None,max_blob_bytes)
            after=parse_blob(repo,b,new,max_blob_bytes) if new and new.endswith(".py") else parse_blob(repo,None,None,max_blob_bytes)
            rows,status=compare_functions(before,after)
            row.update({"old_parse":before["status"],"new_parse":after["status"],"comparison":status,
                        "context_changed":before["context_digest"]!=after["context_digest"] if status=="compared" else None,"functions":rows})
            for r in rows:counts[r["status"]]+=1
        files.append(row)
    coverage={"changed_files":len(files),"python_files":sum(f["category"]=="python" for f in files),
              "configuration_files":sum(f["category"]=="configuration" for f in files),
              "unavailable_python_comparisons":sum(f.get("comparison")=="unavailable" for f in files),
              "function_statuses":dict(sorted(counts.items()))}
    exposure=baseline_exposure(explorer,files,max_depth,max_nodes) if explorer is not None else None
    # No reuse across different revisions: even a pure docs commit changes the
    # recorded source identity. Report candidates separately, not cache hits.
    candidates=[r["new"][0]["key"] for f in files for r in f["functions"]
                if r["status"] in {"unchanged","relocated"} and f.get("context_changed") is False and f["old_path"]==f["new_path"]]
    plan={"status":"refresh_required" if base!=head else "same_commit",
          "structural_refresh":"full_snapshot_reconstruction_required" if base!=head else "no_commit_change_detected",
          "summary_review_candidates":sorted(candidates),
          "summary_reuse_applied":False,
          "reason":"All source-derived graph, semantic and rendered artifacts must be regenerated or independently revalidated against the new snapshot. Unchanged-definition candidates require context and cache provenance checks."}
    return {"schema_version":SCHEMA,"base_commit":base,"head_commit":head,"explorer_sha256":digest(explorer) if explorer is not None else None,
            "head_explorer_sha256":digest(head_explorer) if head_explorer is not None else None,
            "relationship_diff":relationship_diff(explorer,head_explorer) if head_explorer is not None else None,
            "settings":{"max_blob_bytes":max_blob_bytes,"max_depth":max_depth,"max_nodes":max_nodes},
            "files":files,"coverage":coverage,"baseline_exposure":exposure,"refresh_plan":plan,
            "limitations":LIMITS,"runtime_verified":False,"semantic_claims_verified":False}


def render(r):
    def detail(title,obj):return "<details><summary>"+esc(title)+"</summary><pre>"+esc(json.dumps(obj,indent=2,ensure_ascii=False))+"</pre></details>"
    c=r["coverage"];p=r["refresh_plan"]
    out=['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\';base-uri \'none\';form-action \'none\'"><title>CodeMap · Git Change Intelligence</title><style>body{margin:0;background:#f3f6f8;color:#142b40;font:15px/1.5 system-ui,sans-serif}header{background:#13283e;color:white;padding:20px 5vw}main{max-width:1200px;margin:auto;padding:28px 24px}h1{font-size:28px;margin:0}h2{font-size:20px;margin-top:0}p{margin:8px 0}.muted{font-size:13px;color:#5f7184}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:20px 0}.metric,section{background:#fff;border:1px solid #dce4eb;border-radius:10px;padding:15px}.metric b{display:block;font-size:26px}section{margin:15px 0}article{margin:10px 0;padding:12px;border:1px solid #dce4eb;border-radius:8px;overflow-wrap:anywhere}summary{cursor:pointer;color:#285db2;margin:8px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;background:#edf3f7;padding:10px}.warn{background:#fff5df;border-left:4px solid #e4a042;padding:12px}.tag{display:inline-block;background:#edf4fa;border-radius:6px;padding:4px 8px;margin:3px}.changed{color:#9b3a17}.ok{color:#087565}li{margin:5px 0}</style></head><body><header><strong>CodeMap / Git Change Intelligence</strong><div>Committed snapshots · No code executed</div></header><main>']
    out.append('<h1>Repository revision comparison</h1><p class="muted">'+esc(r["base_commit"][:12])+' → '+esc(r["head_commit"][:12])+'</p><div class="metrics">')
    for k in ("changed_files","python_files","configuration_files","unavailable_python_comparisons"):
        out.append('<div class="metric"><b>'+str(c[k])+'</b>'+esc(k.replace("_"," "))+'</div>')
    for k,v in c["function_statuses"].items():
        out.append('<div class="metric"><b>'+str(v)+'</b>'+esc(k.replace("_"," "))+' definitions</div>')
    out.append('</div><div class="warn">'+esc(p["structural_refresh"].replace("_"," "))+' · no cache reuse applied.</div><section><h2>File and definition changes</h2>')
    for f in r["files"]:
        label=f["old_path"] if f["old_path"]==f["new_path"] else (f["old_path"] or "∅")+" → "+(f["new_path"] or "∅")
        out.append('<article><strong>'+esc(label)+'</strong><span class="tag">'+esc(f["status"])+'</span><span class="tag">'+esc(f["category"])+'</span>')
        if f["category"]=="python":
            out.append('<p class="muted">Comparison: '+esc(f["comparison"])+' · module/class context changed: '+esc(f["context_changed"])+'</p>')
            for x in f["functions"]:
                if x["status"]!="unchanged":
                    out.append('<p><b class="changed">'+esc(x["status"].replace("_"," "))+'</b> · '+esc(x["qualified"])+' '+esc("signature changed" if x.get("signature_changed") else "")+'</p>')
        out.append(detail("Definition fingerprints and source coordinates",f)+'</article>')
    if not r["files"]:out.append('<p>No committed file changes detected.</p>')
    out.append('</section><section><h2>Baseline blast radius</h2>')
    e=r["baseline_exposure"]
    if e is None:out.append('<p>No matching baseline explorer supplied.</p>')
    else:
        out.append('<p>'+esc(e["status"].replace("_"," "))+' · '+str(e["context_seed_count"])+' context review seeds</p>')
        for k in e["operation_candidates"]:out.append('<p class="tag">'+esc(k)+'</p>')
        for x in e["call_paths"]:
            if x["distance"]:out.append('<article>'+esc(x["function_key"])+' → '+esc(x["seed_key"])+' · '+str(x["distance"])+' call hops'+detail("Source-backed call path",x)+'</article>')
        out.append(detail("Baseline scope and unmatched records",e))
    out.append('</section><section><h2>Architecture relationship comparison</h2>')
    rd=r["relationship_diff"]
    if rd is None:out.append('<p>No head explorer attached; regenerate one to compare resolved call and import pairs.</p>')
    else:
        out.append('<p>'+esc(rd["note"])+'</p>')
        for x in rd["rows"]:
            out.append('<article><b>'+esc(x["status"])+'</b> · '+esc(x["kind"])+' · '+esc(x["source"])+' → '+esc(x["target"])+detail("Before and after source records",x)+'</article>')
        if not rd["rows"]:out.append('<p>No changed pair counts in comparable resolved records.</p>')
    out.append('</section><section><h2>Refresh plan</h2><p>'+esc(p["reason"])+'</p>'+detail("Unchanged-definition review candidates",p["summary_review_candidates"])+'</section><section><h2>Limitations</h2><ul>'+''.join('<li>'+esc(x)+'</li>' for x in r["limitations"])+'</ul></section></main></body></html>')
    return "".join(out)


def quality(r):
    from hashlib import sha256
    e=r["baseline_exposure"]
    warnings=r["coverage"]["unavailable_python_comparisons"] or r["coverage"]["function_statuses"].get("ambiguous_definition",0) or (e and (e["status"]!="bounded_baseline_candidates" or e["unmatched_old_keys"] or any(e.get("frontier",{}).values())))
    rd=r["relationship_diff"]
    warnings=warnings or (rd and (rd["old_skipped_ambiguous_edges"] or rd["new_skipped_ambiguous_edges"]))
    return {"status":"passed_with_warnings" if warnings else "passed","report_sha256":digest(r),"html_sha256":sha256(render(r).encode()).hexdigest(),
            "coverage":r["coverage"],"additional_llm_requests":0,"runtime_verified":False,"semantic_claims_verified":False,"summary_reuse_applied":False,
            "checks":["immutable_git_commit_resolution","deterministic_file_and_definition_comparison","baseline_revision_identity","refresh_plan_reconstruction","html_integrity"]}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    for cmd in ("build","verify"):
        a=sub.add_parser(cmd);a.add_argument("--repo",type=Path,required=True);a.add_argument("--explorer-dir",type=Path);a.add_argument("--head-explorer-dir",type=Path);a.add_argument("--output-dir",type=Path,required=True)
        if cmd=="build":
            a.add_argument("--base",required=True);a.add_argument("--head",required=True);a.add_argument("--max-depth",type=int,default=8);a.add_argument("--max-nodes",type=int,default=500);a.add_argument("--max-blob-bytes",type=int,default=2_000_000)
    a=p.parse_args(argv)
    try:
        out=a.output_dir.resolve()
        # Reports must live outside the target Git checkout (and its metadata).
        root=Path(git(a.repo,"rev-parse","--show-toplevel").decode("utf-8").strip()).resolve()
        if out==root or root in out.parents or out in root.parents:
            raise ValueError("Choose a separate output directory outside target checkout")
        for directory in (a.explorer_dir,a.head_explorer_dir):
            if not directory:continue
            ex=directory.resolve()
            if out==ex or ex in out.parents or out in ex.parents:raise ValueError("Choose a separate output directory from explorer")
        m=load_explorer(a.explorer_dir) if a.explorer_dir else None
        hm=load_explorer(a.head_explorer_dir) if a.head_explorer_dir else None
        if a.command=="build":
            if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("Choose fresh empty output directory")
            r=build(a.repo,a.base,a.head,m,hm,max_blob_bytes=a.max_blob_bytes,max_depth=a.max_depth,max_nodes=a.max_nodes);q=quality(r)
            out.mkdir(parents=True,exist_ok=True)
            write(out/"git_change_model.json",r);write(out/"git_change_quality.json",q);(out/"git_change.html").write_text(render(r),encoding="utf-8")
        else:
            r=read(out/"git_change_model.json")
            expected=build(a.repo,r["base_commit"],r["head_commit"],m,hm,**r["settings"]);q=quality(expected)
            if expected!=r or read(out/"git_change_quality.json")!=q or (out/"git_change.html").read_text(encoding="utf-8")!=render(expected):raise ValueError("Git change artifact mismatch")
        print(json.dumps(q,indent=2));print("Report:",out/"git_change.html");return 0
    except (OSError,ValueError,KeyError,TypeError,UnicodeError) as e:
        print("Git Change Intelligence error:",e,file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())

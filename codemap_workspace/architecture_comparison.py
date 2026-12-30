"""V2.18: compare two saved architecture snapshots and plan summary invalidation."""
from __future__ import annotations
import argparse
from collections import defaultdict, Counter
from html import escape
import hashlib
import json
from pathlib import Path
import re

from src.ai.git_change_intelligence import build as git_build, quality as git_quality, git, commit
from src.ai.repository_qa import load_explorer
from src.ai.incremental_summaries import prepare, settings, load
from src.ai.code_knowledge_graph import digest

SCHEMA = "2.18"
LIMITS = [
    "Both explorers must correspond to recorded commits in the same local Git repository. Recorded commit equality is not independent verification of ingested file contents; verify each source snapshot separately.",
    "Only indexed Python architecture is compared. Differences may reflect analysis configuration, coverage, grouping or resolution changes rather than code changes.",
    "Component overlap uses matching indexed module paths, not component labels. One-to-many and many-to-one overlap are grouping candidates, not proven refactorings. Renamed module paths can appear removed/added.",
    "Resolved relationship pairs and counts are compared; changes at individual call sites with the same pair counts may be missed. Ambiguous identities are excluded.",
    "Operations are selected expansions, not the complete set of application capabilities. Missing expansion is not deletion. Exposure is candidate reverse-call traversal and scoped membership, not observed breakage.",
    "Summary reuse eligibility is exact native cache-key equality only, not a cache hit. Actual reuse requires a valid V2.14 cache record with the same provider, model, scope and configuration. No summaries or graph artifacts are reused by this comparison.",
    "All structural, lineage, effect, deployment and rendered models must be rebuilt/revalidated for a new snapshot. No target code is executed and no provider calls occur.",
]


def stable(key):
    return re.sub(r"@\d+$", "", key)


def groups(rows, key):
    out = defaultdict(list)
    for r in rows: out[key(r)].append(r)
    return out


def module_path(n):
    paths = {r["file"] for r in n.get("source_refs", []) if r.get("file")}
    if len(paths) != 1:
        raise ValueError("Expected one indexed module path")
    return next(iter(paths))


def components(m):
    nodes = m["graph"]["nodes"]
    rows = {n["id"]: {"id": n["id"], "title": n["label"], "role": n.get("role"),
                      "description": n.get("description"), "modules": [], "functions": 0}
            for n in nodes if n["kind"] == "component"}
    owners = {}
    for n in nodes:
        cid = n.get("component_id")
        if n["kind"] == "module":
            p = module_path(n)
            if p in owners or cid not in rows:
                raise ValueError("Duplicate or unowned module")
            owners[p] = cid
            rows[cid]["modules"].append(p)
        elif n["kind"] == "function" and cid in rows:
            rows[cid]["functions"] += 1
    for r in rows.values(): r["modules"].sort()
    return rows, owners


def component_overlap(a, b):
    aa, ao = components(a); bb, bo = components(b)
    overlap = defaultdict(list)
    for p in sorted(ao.keys() & bo.keys()): overlap[(ao[p], bo[p])].append(p)
    adj = {("before", k): set() for k in aa} | {("after", k): set() for k in bb}
    for x,y in overlap:
        adj[("before",x)].add(("after",y)); adj[("after",y)].add(("before",x))
    visited=set(); rows=[]
    for start in sorted(adj):
        if start in visited: continue
        todo=[start]; bucket=set()
        while todo:
            n=todo.pop()
            if n in bucket:continue
            bucket.add(n);todo.extend(sorted(adj[n]-bucket))
        visited |= bucket
        old=sorted(k for s,k in bucket if s=="before")
        new=sorted(k for s,k in bucket if s=="after")
        p={v for k in old for v in aa[k]["modules"]}
        q={v for k in new for v in bb[k]["modules"]}
        if not old: status="added_group"
        elif not new: status="removed_group"
        elif len(old)==1 and len(new)>1:status="split_candidate"
        elif len(new)==1 and len(old)>1:status="merge_candidate"
        elif len(old)>1 or len(new)>1:status="regrouping_candidate"
        else:
            x,y=aa[old[0]],bb[new[0]]
            status="membership_changed" if p!=q else "label_or_role_changed" if (x["title"],x["role"])!=(y["title"],y["role"]) else "same_membership"
        rows.append({"status":status,"before":old,"after":new,"shared_modules":sorted(p&q),
                     "removed_modules":sorted(p-q),"added_modules":sorted(q-p),
                     "overlaps":[{"before":x,"after":y,"modules":overlap[(x,y)]} for x in old for y in new if (x,y) in overlap]})
    def links(m):
        return [{"source":e["source"],"target":e["target"],"kind":e["kind"],"edge_ids":sorted(e["edge_ids"])}
                for e in m["graph"]["component_links"]]
    return {"before":list(aa.values()),"after":list(bb.values()),"groups":rows,
            "before_links":links(a),"after_links":links(b)}


def compare_inventory(a,b):
    result={}
    for kind in ("module","function","class"):
        key = module_path if kind=="module" else lambda x:stable(x["key"])
        x,y=[groups((n for n in m["graph"]["nodes"] if n["kind"]==kind),key) for m in (a,b)]
        amb={k for d in (x,y) for k,v in d.items() if len(v)>1}
        def records(d,k):return [{"key":r["key"],"id":r["id"],"source_refs":r["source_refs"]} for r in d.get(k,[])]
        result[kind]={"before_count":sum(map(len,x.values())),"after_count":sum(map(len,y.values())),
                      "added":[{"identity":k,"records":records(y,k)} for k in sorted(y.keys()-x.keys()-amb)],
                      "removed":[{"identity":k,"records":records(x,k)} for k in sorted(x.keys()-y.keys()-amb)],
                      "ambiguous":sorted(amb),"shared_count":len((x.keys()&y.keys())-amb)}
    return result


def changed_scope(m, paths, changed_pairs):
    result={}
    for op in m["operations"]:
        fkeys={stable(f["function_key"]) for f in op["functions"]}
        touched=sorted({f["function_key"] for f in op["functions"] if any(r.get("file") in paths for r in f["source_refs"])})
        touched_edges=[p for p in changed_pairs if p["kind"]=="CALLS_STATIC" and
                       p["source"] in fkeys and p["target"] in fkeys]
        result[op["root_function_id"]]={"changed_file_functions":touched,"changed_call_pair_candidates":touched_edges}
    return result


def operations(a,b,oldpaths,newpaths,pairs):
    x,y=[groups(m["operations"],lambda o:stable(o["root_function_key"])) for m in (a,b)]
    sx,sy=changed_scope(a,oldpaths,pairs),changed_scope(b,newpaths,pairs)
    amb={k for d in (x,y) for k,v in d.items() if len(v)>1}
    def record(op,scope):
        if op is None:return None
        return {"key":op["root_function_key"],"function_keys":sorted(f["function_key"] for f in op["functions"]),
                "coverage":op["coverage"],"data_coverage":op["data"]["coverage"],
                "effect_coverage":op["effects"]["coverage"],"exposure":scope[op["root_function_id"]]}
    result=[]
    for k in sorted(x.keys()|y.keys()):
        if k in amb:
            result.append({"identity":k,"status":"ambiguous_expansion","before":None,"after":None});continue
        old=record(x[k][0],sx) if k in x else None
        new=record(y[k][0],sy) if k in y else None
        if not old:status="expanded_only_after"
        elif not new:status="expanded_only_before"
        else:
            status="scope_or_coverage_changed" if (
                {stable(z) for z in old["function_keys"]}!={stable(z) for z in new["function_keys"]} or
                any(old[z]!=new[z] for z in ("coverage","data_coverage","effect_coverage"))) else "same_scope_counts"
        result.append({"identity":k,"status":status,"before":old,"after":new})
    return result


def summary_key_comparison(p,q):
    a=groups([{"id":k,"key":v} for k,v in p["keys"].items()],lambda r:stable(r["id"]))
    b=groups([{"id":k,"key":v} for k,v in q["keys"].items()],lambda r:stable(r["id"]))
    keys=set(p["keys"].values())
    rows=[]
    for ident in sorted(a.keys()|b.keys()):
        x,y=a.get(ident,[]),b.get(ident,[])
        if len(x)>1 or len(y)>1:status="ambiguous_selection"
        elif not x:status="newly_selected"
        elif not y:status="no_longer_selected"
        elif x[0]["key"]==y[0]["key"]:status="same_cache_key"
        else:status="cache_key_changed"
        rows.append({"identity":ident,"status":status,"before":x,"after":y,
                     "head_keys_present_in_base_plan":sum(r["key"] in keys for r in y)})
    return {"status":"keys_compared","base_selected":len(p["keys"]),"head_selected":len(q["keys"]),
            "head_keys_present_in_base_plan":sum(k in keys for k in q["keys"].values()),
            "rows":rows,"counts":dict(sorted(Counter(x["status"] for x in rows).items())),
            "base_plan_digest":digest(p),"head_plan_digest":digest(q),"actual_cache_hits":None,
            "summary_reuse_applied":False}


def build(repo,a,b,*,base_summary_run=None,head_summary_run=None,scope=None,policy=None,max_depth=8,max_nodes=500):
    base,head=a["snapshot"]["git_commit"],b["snapshot"]["git_commit"]
    g=git_build(repo,base,head,a,b,max_depth=max_depth,max_nodes=max_nodes)
    # Head exposure includes all functions in changed head files and reverse callers.
    from src.ai.git_change_intelligence import baseline_exposure
    reversed_files=[{**f,"old_path":f["new_path"],"functions":[{**r,"old":r["new"],
        "status":{"added":"removed","removed":"added"}.get(r["status"],r["status"])} for r in f["functions"]]} for f in g["files"]]
    head_exposure=baseline_exposure(b,reversed_files,max_depth,max_nodes)
    oldpaths={f["old_path"] for f in g["files"] if f["old_path"]}
    newpaths={f["new_path"] for f in g["files"] if f["new_path"]}
    summary={"status":"not_requested","summary_reuse_applied":False}
    if any(x is not None for x in (base_summary_run,head_summary_run,scope,policy)):
        if not base_summary_run or not head_summary_run or (not scope and policy is None):
            raise ValueError("Both summary runs and scope required")
        policy=policy if policy is not None else settings(scope)
        pp=[]
        for model,root,revision in ((a,base_summary_run,g["base_commit"]),(b,head_summary_run,g["head_commit"])):
            root=Path(root)/"codemap"
            ev=load(root/"architecture_evidence.json")
            if ev["snapshot"]["ingested_file_digest"]!=model["snapshot"]["ingested_file_digest"]:
                raise ValueError("Summary evidence fingerprint does not match explorer")
            plan,_=prepare(repo,root,policy)
            if plan["commit"]!=revision:raise ValueError("Summary run revision does not match explorer")
            pp.append(plan)
        summary=summary_key_comparison(*pp)
    return {"schema_version":SCHEMA,"base_commit":g["base_commit"],"head_commit":g["head_commit"],
            "base_snapshot":a["snapshot"],"head_snapshot":b["snapshot"],
            "base_project":a["project_name"],"head_project":b["project_name"],
            "git":g,"inventory":compare_inventory(a,b),"components":component_overlap(a,b),
            "operations":operations(a,b,oldpaths,newpaths,g["relationship_diff"]["rows"]),
            "head_exposure":head_exposure,"summary_plan":summary,"base_coverage":a["coverage"],"head_coverage":b["coverage"],
            "refresh_plan":g["refresh_plan"],"runtime_verified":False,"semantic_claims_verified":False,"limitations":LIMITS}


def esc(v):return escape(str(v),quote=True)
def detail(title,value):
    return "<details><summary>"+esc(title)+"</summary><pre>"+esc(json.dumps(value,indent=2,ensure_ascii=False))+"</pre></details>"
def tr(*cells):return "<tr>"+"".join("<td>"+esc(c)+"</td>" for c in cells)+"</tr>"
def table(head,body):
    return '<div class="table-scroll"><table><thead><tr>'+"".join("<th>"+esc(k)+"</th>" for k in head)+"</tr></thead><tbody>"+body+"</tbody></table></div>"
def tag(s):return '<span class="tag">'+esc(s.replace("_"," "))+"</span>"
def graph_svg(rows,links,changed,side):
    """Compact indexed-component graph, with full graph records in tables."""
    cols=3;w=188;h=58;dx=228;dy=108;pad=30
    ids={n["id"]:(pad+(i%cols)*dx,pad+(i//cols)*dy) for i,n in enumerate(rows)}
    width=pad*2+w+dx*(min(cols,max(1,len(rows)))-1)
    height=pad*2+h+dy*max(0,(len(rows)-1)//cols)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{side} component relationships" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
         f'<defs><marker id="{side}-arrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="#697f9b"/></marker></defs>']
    for e in links:
        a,b=ids.get(e["source"]),ids.get(e["target"])
        if not a or not b:continue
        x,y=a[0]+w/2,a[1]+h/2;u,v=b[0]+w/2,b[1]+h/2
        if a==b:continue
        if abs(u-x)>0:
            start=x+(w/2 if u>x else -w/2);end=u-(w/2 if u>x else -w/2)
            path=f"M{start} {y} C{(start+end)/2} {y} {(start+end)/2} {v} {end} {v}"
        else:
            start=y+(h/2 if v>y else -h/2);end=v-(h/2 if v>y else -h/2)
            path=f"M{x} {start} L{u} {end}"
        dash='stroke-dasharray="4 4"' if e["kind"]=="IMPORTS_STATIC" else ""
        out.append(f'<path d="{path}" fill="none" stroke="#697f9b" stroke-width="1.4" {dash} marker-end="url(#{side}-arrow)"><title>{esc(e["kind"])} · {len(e["edge_ids"])} sites</title></path>')
    for n in rows:
        x,y=ids[n["id"]];color="#fff1dd" if n["id"] in changed else "#edf3ff";stroke="#dfab68" if n["id"] in changed else "#aac0e3"
        label=n["title"] if len(n["title"])<=25 else n["title"][:24]+"…"
        out.append(f'<g><title>{esc(n["title"])} · {esc(n["role"])}</title><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{color}" stroke="{stroke}"/><text x="{x+10}" y="{y+22}" font-size="12" font-weight="650" fill="#233c61">{esc(label)}</text><text x="{x+10}" y="{y+42}" font-size="10" fill="#64788e">{len(n["modules"])} modules · {n["functions"]} functions</text></g>')
    return "".join(out)+"</svg>"


def render(r):
    c=r["components"]; g=r["git"]; sp=r["summary_plan"]
    aa={v["id"]:v for v in c["before"]};bb={v["id"]:v for v in c["after"]}
    changed=[x for x in c["groups"] if x["status"]!="same_membership"]
    exposure=lambda e:len(e.get("operation_candidates",[]))
    cards=[("Changed files",g["coverage"]["changed_files"]),("Changed relationship pairs",len(g["relationship_diff"]["rows"])),
           ("Grouping differences",len(changed)),("Baseline operation candidates",exposure(g["baseline_exposure"])),
           ("Head operation candidates",exposure(r["head_exposure"])),("Head key matches",sp.get("head_keys_present_in_base_plan","Not planned"))]
    html=['''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline';connect-src 'none';base-uri 'none';form-action 'none'"><title>CodeMap | Architecture comparison</title><style>
*{box-sizing:border-box}body{margin:0;color:#18304c;background:#f3f6fa;font:14px/1.5 system-ui,sans-serif}main{max-width:1600px;margin:auto;padding:26px}header{display:flex;gap:16px;justify-content:space-between;align-items:start}h1{font-size:28px;margin:0;letter-spacing:-.6px}h2{font-size:18px;margin:0 0 10px}h3{font-size:14px;margin:0 0 6px}p{margin:6px 0}.muted,small{color:#62778e;font-size:12px}.tag{display:inline-block;padding:4px 8px;border-radius:6px;background:#eaf1fb;color:#345781;font-size:11px;margin:3px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin:20px 0}.metric,section{background:white;border:1px solid #dce5ef;border-radius:12px;padding:16px}.metric b{display:block;font-size:25px;line-height:1.2}.metric span{color:#60758d;font-size:11px}section{margin:12px 0}.warn{background:#fff6e6;border:1px solid #ead4b1;border-radius:8px;padding:12px;color:#8a5d22;font-size:13px}.split{display:grid;grid-template-columns:1fr 1fr;gap:14px}.diagram{overflow:auto;height:350px;border:1px solid #e1e8f0;border-radius:8px;background:#f7f9fc}.diagram svg{display:block;font-family:system-ui}.table-scroll{overflow:auto;max-height:420px}table{width:100%;border-collapse:collapse;font-size:12px}th,td{border-bottom:1px solid #e6edf4;padding:9px 10px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{position:sticky;top:0;background:#eef3fa;color:#4d6480;z-index:1}td:first-child{font-weight:600}article{border:1px solid #e0e8f0;border-radius:8px;padding:12px;margin:8px 0;overflow-wrap:anywhere}summary{cursor:pointer;color:#315f9e;font-weight:600;font-size:12px}pre{background:#f2f6fa;border-radius:6px;padding:10px;white-space:pre-wrap;overflow-wrap:anywhere;font:11px/1.5 ui-monospace,monospace;max-height:340px;overflow:auto}nav{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}nav a{color:#315f9e;font-size:13px}.search{padding:8px;border:1px solid #ccd9e8;border-radius:6px;width:min(400px,100%);margin-bottom:9px}ul{padding-left:20px}.delta{color:#9b5d16} @media(max-width:850px){.split{grid-template-columns:1fr}main{padding:14px}header{flex-wrap:wrap}}
</style></head><body><main><header><div><p class="muted">CODEMAP / ARCHITECTURE INTELLIGENCE</p><h1>Architecture revision comparison</h1>''']
    html.append('<p>'+esc(r["base_project"])+' · <code>'+esc(r["base_commit"][:12])+'</code> → <code>'+esc(r["head_commit"][:12])+'</code></p></div>'+tag("static evidence · no runtime trace")+'</header><div class="metrics">')
    for k,v in cards:html.append('<div class="metric"><b>'+esc(v)+'</b><span>'+esc(k)+'</span></div>')
    html.append('</div><div class="warn">Different revisions require structural reconstruction. Summary key matches are eligibility, not actual cache hits. No artifacts were reused by this report.</div><nav><a href="#architecture">Architecture</a><a href="#files">Files</a><a href="#relationships">Relationships</a><a href="#operations">Operations</a><a href="#refresh">Refresh plan</a></nav>')
    oldchanged={k for x in changed for k in x["before"]};newchanged={k for x in changed for k in x["after"]}
    html.append('<section id="architecture"><h2>Before and after architecture</h2><p class="muted">Amber indicates groups with changed membership or labels/roles. Solid calls, dashed imports; arrows are stored static relationships. Graphs may scroll.</p><div class="split">')
    for side,rows,links,ch in (("before",c["before"],c["before_links"],oldchanged),("after",c["after"],c["after_links"],newchanged)):
        html.append('<div><h3>'+side.title()+' · '+str(len(rows))+' components</h3><div class="diagram">'+graph_svg(rows,links,ch,side)+'</div>'+detail("All component relationships and edge IDs",links)+'</div>')
    html.append('</div><h3>Component membership correspondence</h3>')
    for x in c["groups"]:
        html.append('<article>'+tag(x["status"])+' <b>'+esc(", ".join(aa[k]["title"] for k in x["before"]) or "∅")+' → '+esc(", ".join(bb[k]["title"] for k in x["after"]) or "∅")+'</b><p class="muted">'+str(len(x["shared_modules"]))+' shared · '+str(len(x["removed_modules"]))+' removed · '+str(len(x["added_modules"]))+' added module paths</p>'+detail("Exact membership evidence",x)+'</article>')
    html.append('<h3>Inventory changes</h3>'+table(["Kind","Before","After","Added","Removed","Ambiguous"],"".join(tr(k,v["before_count"],v["after_count"],len(v["added"]),len(v["removed"]),len(v["ambiguous"])) for k,v in r["inventory"].items()))+detail("Indexed symbol additions/removals and source coordinates",r["inventory"])+'</section>')
    html.append('<section id="files"><h2>Committed file and definition changes</h2><p class="muted">Git blob comparison; no target execution.</p>')
    for f in g["files"]:
        html.append('<article>'+tag(f["status"])+' <b>'+esc(f["old_path"] or "∅")+' → '+esc(f["new_path"] or "∅")+'</b> '+tag(f["category"])+detail("AST comparison and exact source fingerprints",f)+'</article>')
    if not g["files"]:html.append('<p>No committed file changes.</p>')
    html.append('</section><section id="relationships"><h2>Resolved call/import relationship drift</h2><input class="search" type="search" aria-label="Filter relationships" placeholder="Filter source, target or change type" data-filter="rel">')
    rows=g["relationship_diff"]["rows"]
    for x in rows:
        html.append('<article data-list="rel">'+tag(x["status"])+' <b>'+esc(x["source"])+' → '+esc(x["target"])+'</b><p class="muted">'+esc(x["kind"])+' · '+str(len(x["old_edges"]))+' → '+str(len(x["new_edges"]))+' observed sites</p>'+detail("Before and after source records",x)+'</article>')
    if not rows:html.append('<p>No changed comparable relationship pairs.</p>')
    html.append(detail("Ambiguity and relationship comparison limits", {k:v for k,v in g["relationship_diff"].items() if k!="rows"})+'</section><section id="operations"><h2>Operation exposure and scope</h2><p class="muted">Candidates, not known breakage. Expansion selection can differ independently of code.</p><input class="search" type="search" aria-label="Filter operations" placeholder="Filter operation" data-filter="ops">')
    for x in r["operations"]:
        def count(side):return len((x[side] or {}).get("function_keys",[]))
        html.append('<article data-list="ops">'+tag(x["status"])+' <b>'+esc(x["identity"])+'</b><p class="muted">'+str(count("before"))+' → '+str(count("after"))+' expanded functions</p>'+detail("Scopes, coverage and changed-file/pair evidence",x)+'</article>')
    html.append(detail("Baseline reverse-call exposure",g["baseline_exposure"])+detail("Head reverse-call exposure",r["head_exposure"])+'</section><section id="refresh"><h2>Incremental summary key plan</h2>')
    if sp["status"]=="keys_compared":
        html.append('<p>'+str(sp["head_keys_present_in_base_plan"])+' of '+str(sp["head_selected"])+' selected head keys occur in the baseline plan. Actual cache availability has not been measured.</p>'+table(["Status","Count"],"".join(tr(k,v) for k,v in sp["counts"].items()))+detail("Per-function cache-key comparison",sp["rows"]))
    else:html.append('<p>No summary-key plan requested. Supply both Python baseline runs and the same private provider scope to reconstruct exact dependency-aware keys.</p>')
    html.append(detail("Structural refresh requirements",r["refresh_plan"])+'<p>Use the existing V2.14 incremental_summaries build/verify command on the head baseline and the same private cache. Live is explicit; this report itself performs no provider requests.</p></section><section><h2>Coverage and limitations</h2>'+table(["Metric","Before","After"],"".join(tr(k,r["base_coverage"].get(k,"—"),r["head_coverage"].get(k,"—")) for k in sorted(r["base_coverage"].keys()|r["head_coverage"].keys())))+'<ul>'+"".join('<li>'+esc(x)+'</li>' for x in r["limitations"])+'</ul></section></main><script>for(const f of document.querySelectorAll("[data-filter]"))f.addEventListener("input",()=>{const q=f.value.toLowerCase();for(const e of document.querySelectorAll("[data-list]"))if(e.dataset.list===f.dataset.filter)e.hidden=!e.textContent.toLowerCase().includes(q)});</script></body></html>')
    return "".join(html)


def quality(r):
    gq=git_quality(r["git"]);e=r["head_exposure"]
    warning=(gq["status"]!="passed" or e["status"]!="bounded_baseline_candidates" or
             e.get("unmatched_old_keys") or any(e.get("frontier",{}).values()) or
             any(v["ambiguous"] for v in r["inventory"].values()) or
             any(x["status"]=="ambiguous_expansion" for x in r["operations"]))
    return {"status":"passed_with_warnings" if warning else "passed",
            "schema_version":SCHEMA,"model_sha256":digest(r),"html_sha256":hashlib.sha256(render(r).encode()).hexdigest(),
            "changed_files":r["git"]["coverage"]["changed_files"],
            "changed_relationship_pairs":len(r["git"]["relationship_diff"]["rows"]),
            "component_group_counts":dict(Counter(x["status"] for x in r["components"]["groups"])),
            "operation_comparisons":len(r["operations"]),
            "summary_plan_status":r["summary_plan"]["status"],
            "additional_llm_requests":0,"summary_reuse_applied":False,
            "runtime_verified":False,"semantic_claims_verified":False,
            "checks":["committed_git_comparison","explorer_quality_and_links","module_overlap_accounting",
                      "two_sided_operation_exposure","deterministic_summary_key_plan_when_requested",
                      "deterministic_report_reconstruction"]}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest="command",required=True)
    for cmd in ("build","verify"):
        a=subs.add_parser(cmd);a.add_argument("--repo",type=Path,required=True)
        a.add_argument("--explorer-dir",type=Path,required=True);a.add_argument("--head-explorer-dir",type=Path,required=True)
        a.add_argument("--output-dir",type=Path,required=True)
        a.add_argument("--base-summary-run",type=Path);a.add_argument("--head-summary-run",type=Path);a.add_argument("--scope")
        a.add_argument("--max-depth",type=int,default=8);a.add_argument("--max-nodes",type=int,default=500)
    a=p.parse_args(argv)
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parents[1]/".env")
        root=Path(git(a.repo,"rev-parse","--show-toplevel").decode().strip()).resolve();out=a.output_dir.resolve()
        for path in (root,a.explorer_dir,a.head_explorer_dir,a.base_summary_run,a.head_summary_run):
            if path is None:continue
            z=path.resolve()
            if out==z or out in z.parents or z in out.parents:raise ValueError("Output must be separate from source and input runs")
        old,new=load_explorer(a.explorer_dir),load_explorer(a.head_explorer_dir)
        r=build(a.repo,old,new,base_summary_run=a.base_summary_run,head_summary_run=a.head_summary_run,scope=a.scope,max_depth=a.max_depth,max_nodes=a.max_nodes)
        q=quality(r)
        files={"architecture_comparison.json":json.dumps(r,sort_keys=True,indent=2,ensure_ascii=True),
               "comparison_quality.json":json.dumps(q,sort_keys=True,indent=2),
               "architecture_comparison.html":render(r)}
        if a.command=="build":
            if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("Use a fresh empty output")
            out.mkdir(parents=True,exist_ok=True)
            for fn,content in files.items():(out/fn).write_text(content,encoding="utf-8")
        else:
            for fn,content in files.items():
                if (out/fn).read_text(encoding="utf-8")!=content:raise ValueError("Comparison artifact mismatch: "+fn)
        print(json.dumps(q,indent=2));print("Report:",out/"architecture_comparison.html");return 0
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,ImportError) as exc:
        print("Architecture comparison refused:",exc);return 1

if __name__=="__main__":
    raise SystemExit(main())

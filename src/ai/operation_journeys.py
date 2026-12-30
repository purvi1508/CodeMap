"""V2.4 operation journeys: bounded call candidates + local control regions.

No runtime traces, LLM requests, invented order of calls or fabricated return
edges. A call connects a source block to a candidate function entry, not a
guarantee that the call executes or returns.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import asdict
import html
import json
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

from .architecture_views import SourceIndex
from .architecture_evidence import get_file_inventory
from .code_knowledge_graph import audit, digest, load_models, read, write
from .call_resolution import project_graph, verify as verify_resolution
from .workflow_cfg import build_cfg

LIMITATIONS = [
    "Static call reachability is not a chronological execution trace. Branch feasibility, exceptions, asynchronous scheduling and dynamic dispatch are not verified.",
    "Local control-flow graphs group adjacent statements and leave try/with/match as opaque regions. Calls are attached to source regions, not an exact evaluation order.",
    "No interprocedural return edges, argument bindings, object state or data lineage are inferred in this stage.",
    "Unresolved lexical calls, known library-name candidates, and unexpanded resolved calls are exposed as boundaries.",
    "Component ownership and previous LLM summaries are retained as unverified interpretations.",
    "Bounded exploration intentionally omits some reachable functions. No resolved path is not proof of non-reachability."
]


def build_journeys(ingestion, docs, graph, resolution, catalog, *, limit=6,
                   max_hops=6, max_functions=80, max_cfg_nodes=100, focus=None):
    if not 1<=limit<=30 or not 1<=max_hops<=20 or not 1<=max_functions<=500 or not 2<=max_cfg_nodes<=1000:
        raise ValueError("Limits: journeys 1–30, hops 1–20, functions 1–500, CFG nodes 2–1000")
    focus=list(focus or [])
    if len(focus)>limit:raise ValueError("Increase journey limit for explicit focus list")
    _,fp=get_file_inventory(ingestion)
    if fp!=docs["evidence"]["snapshot"]["ingested_file_digest"]:
        raise ValueError("Source snapshot mismatch")
    index=SourceIndex(ingestion)
    if set(index.functions)!={r["id"] for r in docs["evidence"]["functions"]}:
        raise ValueError("Source function index mismatch")
    g=project_graph(graph,resolution)
    if digest(g)!=catalog["graph_sha256_canonical"]:raise ValueError("Catalog does not match resolution projection")
    nodes={n["id"]:n for n in g["nodes"]}
    functions={k:n for k,n in nodes.items() if n["kind"]=="function"}
    edges={e["id"]:e for e in g["edges"]}
    owners={};module_owner={}
    adj=defaultdict(list); unresolved=defaultdict(list); integrations=defaultdict(list)
    for e in g["edges"]:
        a,b,k=e["source"],e["target"],e["kind"]
        if k=="OWNS_MODULE":module_owner[b]=a
        elif k=="CALLS_STATIC":adj[a].append(e)
        elif k=="HAS_UNRESOLVED_CALL":unresolved[a].append(e)
        elif k=="CALLS_INTEGRATION_CANDIDATE":integrations[a].append(e)
    for e in g["edges"]:
        if e["kind"]=="DECLARES_FUNCTION":owners[e["target"]]=module_owner[e["source"]]
    def site(e):
        return e["attributes"].get("source") or e["source_refs"][0]
    for a in adj:
        adj[a].sort(key=lambda e:(site(e)["start_line"],str(functions[e["target"]]["key"]),e["id"]))
    categories={r["evidence_pointer"]:r["category"] for r in resolution["remaining_observations"]}
    candidates={r["function_id"]:r for r in catalog["candidates"]}
    declarations={r["declaration_id"]:r for r in catalog["declarations"]}
    def reach(root):
        prev={root:None};depth={root:0};queue=deque([root])
        while queue:
            a=queue.popleft()
            if depth[a]>=max_hops:continue
            for e in adj[a]:
                b=e["target"]
                if b in prev or len(prev)>=max_functions:continue
                prev[b]=e["id"];depth[b]=depth[a]+1;queue.append(b)
        return prev,depth
    pool=[r["function_id"] for r in catalog["selected_operations"]]
    explicit=[]
    for query in focus:
        exact=[k for k,n in functions.items() if query in (k,n["key"],n["key"].rsplit("@",1)[0],n["label"])]
        if len(exact)!=1:raise ValueError(f"Focus must uniquely identify an indexed function: {query!r} ({len(exact)} matches)")
        if exact[0] not in explicit:explicit.append(exact[0])
    plans={r:reach(r) for r in dict.fromkeys(explicit+pool)}
    selected=[]; reasons={}; covered=set()
    def add(r,reason):
        selected.append(r); reasons[r]=reason;covered.update(plans[r][0])
    for r in explicit:add(r,"explicit_user_focus")
    # Preserve meaningful roots and postpone shallow endpoints. Suppress a
    # nested internal seed only when most of its explored neighborhood is
    # already represented by a selected root. All deferred roots stay listed.
    rich=[r for r in pool if len(plans[r][0])>=3]
    shallow=[r for r in pool if r not in rich]
    for r in rich+shallow:
        if r in selected:continue
        if len(selected)>=limit:
            reasons[r]="journey_limit";continue
        visited=set(plans[r][0]); overlap=len(visited&covered)/len(visited)
        if candidates[r]["category"]=="internal_operation_seed" and r in covered and overlap>=0.8:
            reasons[r]="substantial_overlap_with_selected_journey";continue
        add(r,"connected_operation" if r in rich else "shallow_or_unresolved_operation")
    # When few connected operations exist, keep the result smaller rather than
    # reintroducing redundant internal seeds. Explicit focus can override.
    cfg_cache={}
    def local_cfg(fid):
        if fid in cfg_cache:return cfg_cache[fid]
        node=functions[fid]; f=index.functions[node["key"]]
        cfg=build_cfg(f)
        if len(cfg.view.nodes)>max_cfg_nodes:
            out={"status":"cfg_node_budget_omitted","original_node_count":len(cfg.view.nodes),
                 "entry_id":None,"nodes":[],"edges":[],"collapsed_region_ids":[]}
        else:
            out={"status":"static_local_cfg","original_node_count":len(cfg.view.nodes),
                 "entry_id":cfg.entry_id,"nodes":[asdict(n) for n in cfg.view.nodes],
                 "edges":[asdict(e) for e in cfg.view.edges],"collapsed_region_ids":cfg.collapsed_regions}
        cfg_cache[fid]=out
        return out
    def anchor(fid,ref):
        cfg=local_cfg(fid); line=ref["start_line"]
        if cfg["status"]!="static_local_cfg":return {"status":"cfg_budget_omitted","node_ids":[]}
        eligible=[]
        for n in cfg["nodes"]:
            if n["kind"]=="input" or n["title"] in {"Function body ends","Other control path"}:continue
            for x in n["refs"]:
                if x["file"]==ref["file"] and x["start_line"]<=line<=x["end_line"]:
                    eligible.append((x["end_line"]-x["start_line"],n["id"]))
        if not eligible:return {"status":"unmapped_or_nonreachable_local_region","node_ids":[]}
        span=min(x[0] for x in eligible); ids=sorted({n for s,n in eligible if s==span})
        return {"status":"source_region_candidate" if len(ids)==1 else "ambiguous_source_region",
                "node_ids":ids}
    journeys=[]
    for root in selected:
        prev,depth=plans[root]; visited=set(prev)
        records=[]; call_links=[]; boundaries=[]; io=[]; comp_links=defaultdict(list)
        def path_to(t):
            path=[]
            while prev[t] is not None:
                e=edges[prev[t]];path.append(e["id"]);t=e["source"]
            return list(reversed(path))
        for fid in sorted(visited,key=lambda f:(depth[f],functions[f]["key"])):
            n=functions[fid];a=n["attributes"]; summary=a.get("summary")
            records.append({"function_id":fid,"function_key":n["key"],"label":n["label"],
                "component_id":owners[fid],"component_title":nodes[owners[fid]]["label"],
                "source_refs":n["source_refs"],"signature":a.get("signature"),"distance":depth[fid],
                "purpose":summary.get("purpose") if isinstance(summary,dict) else None,
                "purpose_status":"unverified_existing_summary" if isinstance(summary,dict) else "unavailable",
                "cfg":local_cfg(fid)})
            for e in adj[fid]:
                b=e["target"];ref=site(e)
                link={"edge_id":e["id"],"caller_id":fid,"callee_id":b,
                      "callee_key":functions[b]["key"],"callee_expression":e["attributes"].get("callee_expression"),
                      "source":ref,"source_anchor":anchor(fid,ref),"status":e["status"],
                      "provenance":e["provenance"]}
                if b in visited:
                    link["callee_entry_cfg_id"]=local_cfg(b)["entry_id"]
                    call_links.append(link)
                    if owners[fid]!=owners[b]:comp_links[(owners[fid],owners[b])].append(e["id"])
                else:
                    reason="hop_limit" if depth[fid]>=max_hops else "function_limit"
                    boundaries.append({**link,"kind":"unexpanded_resolved_call","reason":reason})
            for e in unresolved[fid]:
                n=nodes[e["target"]]; ref=n["attributes"]["source"]
                boundaries.append({"kind":"unresolved_call_observation","edge_id":e["id"],"caller_id":fid,
                    "callee_expression":n["label"],"source":ref,"source_anchor":anchor(fid,ref),
                    "reason":categories[n["provenance"]["pointer"]],"provenance":n["provenance"]})
            for e in integrations[fid]:
                n=nodes[e["target"]]
                io.append({"edge_id":e["id"],"function_id":fid,"api":n["label"],
                           "source_refs":e["source_refs"],"status":e["status"]})
        # A few distinct shortest-path witnesses, selected for breadth before
        # depth. They demonstrate connectivity, not actual ordered execution.
        paths=[];used=set()
        targets=sorted(visited-{root},key=lambda t:(owners[t]==owners[root],not integrations[t],-depth[t],functions[t]["key"]))
        while targets and len(paths)<5:
            t=max(targets,key=lambda t:(len(set(path_to(t))-used),owners[t]!=owners[root],bool(integrations[t]),depth[t]))
            targets.remove(t); links=path_to(t)
            if not set(links)-used:continue
            paths.append({"target_function_id":t,"edge_ids":links})
            used.update(links)
        declared=candidates.get(root,{}).get("entry_declaration_ids",[])
        comp_ids=sorted({owners[x] for x in visited})
        journeys.append({"root_function_id":root,"root_function_key":functions[root]["key"],
            "selection_reason":reasons[root],"entry_declarations":[declarations[x] for x in declared],
            "functions":records,"call_links":call_links,"boundaries":boundaries,"integrations":io,
            "static_path_witnesses":paths,
            "components":[{"component_id":c,"title":nodes[c]["label"],
                           "function_count":sum(owners[x]==c for x in visited)} for c in comp_ids],
            "component_links":[{"source_component_id":a,"target_component_id":b,"edge_ids":sorted(v)}
                              for (a,b),v in sorted(comp_links.items())],
            "coverage":{"functions":len(visited),"resolved_call_sites":len(call_links),
                        "boundary_sites":len(boundaries),"components":len(comp_ids),
                        "resolved_sites_beyond_budget":sum(b["kind"]=="unexpanded_resolved_call" for b in boundaries),
                        "unresolved_sites":sum(b["kind"]=="unresolved_call_observation" for b in boundaries),
                        "boundary_categories":dict(Counter(b["reason"] for b in boundaries)),
                        "cfg_omissions":sum(r["cfg"]["status"]!="static_local_cfg" for r in records),
                        "collapsed_regions":sum(len(r["cfg"]["collapsed_region_ids"]) for r in records),
                        "unmapped_call_sites":sum(l["source_anchor"]["status"]=="unmapped_or_nonreachable_local_region" for l in call_links+boundaries)}})
    return {"schema_version":"2.3","source_snapshot":docs["evidence"]["snapshot"],
            "base_graph_sha256":digest(graph),"resolution_sha256":digest(resolution),
            "capability_sha256":digest(catalog),"runtime_verified":False,"semantic_claims_verified":False,
            "settings":{"limit":limit,"max_hops":max_hops,"max_functions":max_functions,
                        "max_cfg_nodes":max_cfg_nodes,"focus":focus},
            "selection":[{"function_id":r,"function_key":functions[r]["key"],"selected":r in selected,
                          "reason":reasons[r]} for r in dict.fromkeys(explicit+pool)],
            "journeys":journeys,
            "coverage":{"journeys":len(journeys),"unique_functions":len({r["function_id"] for j in journeys for r in j["functions"]}),
                        "unique_resolved_call_sites":len({r["edge_id"] for j in journeys for r in j["call_links"]}),
                        "unique_boundary_sites":len({r["edge_id"] for j in journeys for r in j["boundaries"]}),
                        "deferred_roots":sum(r not in selected for r in pool)},
            "limitations":LIMITATIONS}


def verify_model(ingestion,docs,graph,resolution,catalog,model):
    expected=build_journeys(ingestion,docs,graph,resolution,catalog,**model["settings"])
    if digest(expected)!=digest(model):raise ValueError("Journey model differs from deterministic reconstruction")
    return {"status":"passed","runtime_verified":False,"semantic_claims_verified":False,
            "coverage":model["coverage"],"journey_model_sha256":digest(model),
            "checks":["source_fingerprint","catalog_identity","bounded_reachability",
                      "local_cfg_reconstruction","call_site_and_boundary_accounting","deterministic_reconstruction"]}


def component_dot(j):
    quote=lambda s:json.dumps(str(s),ensure_ascii=False)
    lines=['digraph journey {','graph [rankdir=LR, bgcolor="transparent", pad=0.25, nodesep=0.45, ranksep=0.7];',
           'node [shape=box, style="rounded,filled", fillcolor="#F2F6FC", color="#A5B4C9", fontname="Helvetica", fontsize=11, margin="0.22,0.14"];',
           'edge [color="#5468AA", fontcolor="#415485", fontname="Helvetica", fontsize=10];']
    root=j["functions"][0]["component_id"]
    for c in j["components"]:
        label=c["title"]+"\n"+str(c["function_count"])+" explored function(s)"
        style=', fillcolor="#DBEAFE", color="#2563EB", penwidth=2' if c["component_id"]==root else ''
        lines.append(quote(c["component_id"])+' [label='+quote(label)+style+'];')
    for e in j["component_links"]:
        lines.append(quote(e["source_component_id"])+' -> '+quote(e["target_component_id"])+' [label='+quote(str(len(e["edge_ids"]))+" call sites")+'];')
    lines.append('}')
    return "\n".join(lines)+"\n"


def validate_component_svg(path,j):
    """Verify rendered graph node and edge identities, not visual aesthetics."""
    root=ET.parse(path).getroot()
    ns="{http://www.w3.org/2000/svg}"
    if root.tag!=ns+"svg":raise ValueError("Invalid component SVG")
    found_nodes=[];found_edges=[]
    for group in root.iter(ns+"g"):
        title=group.find(ns+"title")
        if title is None:continue
        if group.attrib.get("class")=="node":found_nodes.append(title.text)
        elif group.attrib.get("class")=="edge":found_edges.append(title.text)
    expected_nodes=[c["component_id"] for c in j["components"]]
    expected_edges=[e["source_component_id"]+"->"+e["target_component_id"] for e in j["component_links"]]
    if Counter(found_nodes)!=Counter(expected_nodes) or Counter(found_edges)!=Counter(expected_edges):
        raise ValueError("Rendered component SVG graph identity mismatch")
    return True


def explorer_html(model, rendered=False):
    esc=lambda s:html.escape(str(s),quote=True)
    def ref(r):
        return esc(f"{r['file']}:{r.get('start_line',r.get('section',''))}–{r.get('end_line',r.get('start_line',''))}")
    def anchor(j,f):return f"j{j}-{f}"
    def f_link(j,f,label):return f'<a href="#{esc(anchor(j,f))}">{esc(label)}</a>'
    body=[]
    body.append('<header><p class="eyebrow">CodeMap · Operation journeys</p><h1>How the application connects</h1><p>Source-backed call candidates and local control flow. Not an observed execution trace.</p><div class="metrics">'+''.join(f'<div><strong>{esc(v)}</strong><span>{esc(k.replace("_"," "))}</span></div>' for k,v in model["coverage"].items())+'</div></header>')
    body.append('<nav aria-label="Journeys">'+''.join(f'<a href="#journey-{i}">{esc(j["root_function_key"])}</a>' for i,j in enumerate(model["journeys"],1))+'</nav>')
    for i,j in enumerate(model["journeys"],1):
        fns={r["function_id"]:r for r in j["functions"]}
        links={r["edge_id"]:r for r in j["call_links"]}
        root=fns[j["root_function_id"]]
        body.append(f'<section id="journey-{i}"><h2>{esc(root["label"])}</h2><p class="muted">{esc(j["root_function_key"])}</p>')
        if root["purpose"]:body.append(f'<p>{esc(root["purpose"])} <span class="tag">Unverified summary</span></p>')
        for d in j["entry_declarations"]:
            body.append(f'<p class="entry"><b>Entry declaration</b> · {esc(d["label"])} · {esc(" ".join(d["http_methods"]))} {esc(d["route"] or "")} · '+", ".join(ref(r) for r in d["source_refs"])+'</p>')
        if not j["entry_declarations"]:body.append('<p class="entry">Internal function seed — not an external entry declaration.</p>')
        body.append('<div class="metrics">'+''.join(f'<div><strong>{esc(j["coverage"][k])}</strong><span>{esc(k.replace("_"," "))}</span></div>' for k in ("functions","components","resolved_call_sites","unresolved_sites","resolved_sites_beyond_budget"))+'</div>')
        body.append('<h3>Component interactions</h3>')
        if rendered:body.append(f'<img class="diagram" src="journey_{i:02d}_components.svg" alt="Observed cross-component call candidates">')
        else:body.append(f'<p><a href="journey_{i:02d}_components.dot">Component graph source (DOT)</a></p>')
        if not j["component_links"]:body.append('<p>No resolved cross-component calls within this exploration.</p>')
        body.append('<h3>Static call-path examples</h3><p class="muted">Each arrow has a source call-site reference. These paths do not indicate temporal order or guarantee execution.</p>')
        if not j["static_path_witnesses"]:body.append('<p>No resolved downstream function path found within budget.</p>')
        for p in j["static_path_witnesses"]:
            body.append('<div class="path"><div class="step">'+f_link(i,root["function_id"],root["label"])+f'<small>{esc(root["component_title"])}</small></div>')
            for eid in p["edge_ids"]:
                e=links[eid]; target=fns[e["callee_id"]]
                body.append(f'<div class="arrow">→<small>{ref(e["source"])}</small></div><div class="step">{f_link(i,target["function_id"],target["label"])}<small>{esc(target["component_title"])}</small></div>')
            body.append('</div>')
        body.append('<h3>Function-level control and call sites</h3><p class="muted">Expand a function to see actual source regions, branch destinations, and the calls attached to each region.</p>')
        outgoing=defaultdict(list);bound=defaultdict(list)
        for r in j["call_links"]:outgoing[r["caller_id"]].append(r)
        for r in j["boundaries"]:bound[r["caller_id"]].append(r)
        for f in j["functions"]:
            fid=f["function_id"];cfg=f["cfg"]
            body.append(f'<details id="{esc(anchor(i,fid))}"><summary>{esc(f["label"])} <span class="muted">· {esc(f["component_title"])} · {len(outgoing[fid])} resolved sites · {len(bound[fid])} boundaries</span></summary><div class="detail"><code>{esc(f["function_key"])}</code><p>{esc(f["signature"] or "")}</p>')
            if f["purpose"]:body.append(f'<p>{esc(f["purpose"])} <span class="tag">Unverified summary</span></p>')
            if cfg["status"]!="static_local_cfg":
                body.append(f'<p>Local CFG omitted: {esc(cfg["original_node_count"])} nodes exceeds budget.</p>')
            else:
                transfer=defaultdict(list)
                for e in cfg["edges"]:transfer[e["source"]].append(e)
                body.append('<table><thead><tr><th>Source region</th><th>Control destinations</th><th>Call candidates / boundaries</th></tr></thead><tbody>')
                for n in cfg["nodes"]:
                    rows=[]
                    for r in outgoing[fid]:
                        if n["id"] in r["source_anchor"]["node_ids"]:
                            rows.append(f_link(i,r["callee_id"],r["callee_expression"] or r["callee_key"]))
                    for r in bound[fid]:
                        if n["id"] in r["source_anchor"]["node_ids"]:
                            rows.append(f'{esc(r["callee_expression"])} <span class="tag">{esc(r["reason"])}</span>')
                    target_text="<br>".join(esc(e["target"]+" · "+(e["label"] or "static successor")) for e in transfer[n["id"]])
                    body.append(f'<tr><td><b>{esc(n["id"]+" · "+n["title"])}</b><small>{esc(n["role"])}</small><small>{", ".join(ref(r) for r in n["refs"])}</small></td><td>{target_text or "—"}</td><td>{"<br>".join(rows) or "—"}</td></tr>')
                body.append('</tbody></table>')
            # All sites, including nonreachable/ambiguous and budget omissions, remain visible.
            body.append('<h4>All lexical call-site observations for this function</h4><ul>')
            for r in outgoing[fid]:
                body.append(f'<li>{f_link(i,r["callee_id"],r["callee_expression"] or r["callee_key"])} · {ref(r["source"])} · {esc(r["source_anchor"]["status"])}</li>')
            for r in bound[fid]:
                body.append(f'<li>{esc(r["callee_expression"])} · {ref(r["source"])} · {esc(r["reason"])} · {esc(r["source_anchor"]["status"])}</li>')
            body.append('</ul></div></details>')
        body.append('<h3>Integration observations</h3><ul>'+(''.join(f'<li>{esc(r["api"])} · {f_link(i,r["function_id"],fns[r["function_id"]]["label"])} · {", ".join(ref(x) for x in r["source_refs"])}</li>' for r in j["integrations"]) or '<li>No matched integration observations in these functions.</li>')+'</ul>')
        body.append('</section>')
    body.append('<section><h2>Operation selection</h2><table><thead><tr><th>Function</th><th>Selection</th><th>Reason</th></tr></thead><tbody>'+''.join(f'<tr><td>{esc(r["function_key"])}</td><td>{"Selected" if r["selected"] else "Deferred"}</td><td>{esc(r["reason"])}</td></tr>' for r in model["selection"])+'</tbody></table><h3>Limitations</h3><ul>'+''.join(f'<li>{esc(x)}</li>' for x in model["limitations"])+'</ul></section>')
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CodeMap · Operation journeys</title><style>
*{box-sizing:border-box}body{font:15px/1.55 system-ui,sans-serif;background:#f3f5fa;color:#172338;margin:0}main{max-width:1250px;margin:auto;padding:32px 24px}header,section{background:#fff;border:1px solid #d7dfed;border-radius:16px;padding:26px;margin-bottom:24px}h1{font-size:36px;line-height:1.1;margin:8px 0}h2{font-size:26px;margin:0}h3{margin-top:26px;font-size:19px}h4{margin:18px 0 6px}.eyebrow{font-size:13px;font-weight:700;color:#315da9;text-transform:uppercase;letter-spacing:.07em}.muted,small{color:#526278}small{display:block;overflow-wrap:anywhere;font-size:12px}.metrics{display:flex;flex-wrap:wrap;gap:12px;margin:18px 0}.metrics div{flex:1;min-width:110px;padding:10px 14px;background:#f2f6fd;border:1px solid #e0e8f5;border-radius:10px}.metrics strong{display:block;font-size:25px}.metrics span{color:#53647d;font-size:13px}nav{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 20px}nav a,.tag{background:#eaf1ff;padding:4px 8px;border-radius:6px;font-size:12px;color:#234d8b}a{color:#2458a3;text-decoration:underline;text-underline-offset:2px}.entry{border-left:3px solid #4480d3;padding:9px 12px;background:#eff6ff;overflow-wrap:anywhere}.path{display:flex;align-items:center;gap:9px;overflow-x:auto;padding:12px 0}.step{background:#f0f5ff;border:1px solid #b6c9e8;border-radius:8px;padding:10px;min-width:140px;max-width:235px;flex-shrink:0;font-weight:600;overflow-wrap:anywhere}.arrow{color:#5877b5;min-width:48px;max-width:175px;text-align:center}.diagram{display:block;max-width:100%;max-height:440px;margin:auto}details{border:1px solid #dbe3ef;border-radius:9px;margin:8px 0;background:#fff;scroll-margin-top:12px}summary{cursor:pointer;font-weight:600;padding:12px;overflow-wrap:anywhere}.detail{padding:12px;overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px;table-layout:fixed}th,td{padding:9px;text-align:left;vertical-align:top;border-bottom:1px solid #e4e9f1;overflow-wrap:anywhere}th{background:#f2f5fa}code{overflow-wrap:anywhere}li{overflow-wrap:anywhere}@media(max-width:650px){main{padding:12px}header,section{padding:15px}h1{font-size:28px}.metrics div{min-width:95px}.detail table{min-width:600px}}
</style></head><body><main>'''+''.join(body)+'''</main><script>function reveal(){const id=decodeURIComponent(location.hash.slice(1));const el=document.getElementById(id);if(el&&el.tagName==="DETAILS"){el.open=true;el.scrollIntoView({block:"start"});}}window.addEventListener("hashchange",reveal);reveal();</script></body></html>'''


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest="command",required=True)
    for name in ("build","verify"):
        p=sub.add_parser(name)
        p.add_argument("--source",required=True,type=Path);p.add_argument("--run-dir",required=True,type=Path)
        p.add_argument("--graph",required=True,type=Path);p.add_argument("--resolution-dir",required=True,type=Path)
        p.add_argument("--output-dir",required=True,type=Path);p.add_argument("--include-tests",action="store_true")
        if name=="build":
            p.add_argument("--limit",type=int,default=6);p.add_argument("--max-hops",type=int,default=6)
            p.add_argument("--max-functions",type=int,default=80);p.add_argument("--max-cfg-nodes",type=int,default=100)
            p.add_argument("--focus",action="append",default=[]);p.add_argument("--render",action="store_true")
    a=parser.parse_args(argv)
    try:
        if not a.source.is_dir():raise ValueError("Use the exact local source checkout")
        out=a.output_dir.resolve()
        if any(out==r or r in out.parents for r in (a.source.resolve(),a.run_dir.resolve(),a.graph.resolve().parent,a.resolution_dir.resolve())):
            raise ValueError("Output must be outside input directories")
        if a.command=="build" and out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("Choose a fresh empty output directory")
        docs,names=load_models(a.run_dir/"codemap");graph=read(a.graph);audit(graph,docs,names)
        res=read(a.resolution_dir/"resolution_model.json")
        cap=read(a.resolution_dir/"enhanced_capability_model.json")
        from src.ingest import CodeIngestor
        from src.architecture_pipeline import TEST_IGNORE_PATTERNS
        ing=CodeIngestor(ignore_patterns=set() if a.include_tests else TEST_IGNORE_PATTERNS).ingest(str(a.source))
        verify_resolution(ing,docs,graph,res,cap)
        if a.command=="build":
            if a.render and not shutil.which("dot"):raise ValueError("Graphviz dot is required with --render")
            m=build_journeys(ing,docs,graph,res,cap,limit=a.limit,max_hops=a.max_hops,
                             max_functions=a.max_functions,max_cfg_nodes=a.max_cfg_nodes,focus=a.focus)
            quality=verify_model(ing,docs,graph,res,cap,m)
            out.mkdir(parents=True,exist_ok=True)
            for i,j in enumerate(m["journeys"],1):
                p=out/f"journey_{i:02d}_components.dot";p.write_text(component_dot(j),encoding="utf-8")
                if a.render:
                    subprocess.run(["dot","-Tsvg",str(p),"-o",str(p.with_suffix(".svg"))],check=True,timeout=60)
                    validate_component_svg(p.with_suffix(".svg"),j)
            write(out/"operation_journeys.json",m)
            (out/"journey_explorer.html").write_text(explorer_html(m,a.render),encoding="utf-8")
            quality["graphviz_rendered"]=a.render
            write(out/"journey_quality.json",quality)
        else:
            m=read(out/"operation_journeys.json")
            quality=verify_model(ing,docs,graph,res,cap,m)
            rendered=read(out/"journey_quality.json")["graphviz_rendered"]
            if (out/"journey_explorer.html").read_text(encoding="utf-8")!=explorer_html(m,rendered):raise ValueError("Explorer differs from model")
            for i,j in enumerate(m["journeys"],1):
                p=out/f"journey_{i:02d}_components.dot"
                if p.read_text(encoding="utf-8")!=component_dot(j):raise ValueError("DOT differs from model")
                if rendered:validate_component_svg(p.with_suffix(".svg"),j)
            quality["graphviz_rendered"]=rendered
        print(json.dumps({**quality,"additional_llm_requests":0,"output":str(out)},indent=2))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,subprocess.SubprocessError,ET.ParseError) as exc:
        print("Operation journey error: "+str(exc),file=sys.stderr);return 1

if __name__=="__main__":raise SystemExit(main())

"""Evidence-backed operation discovery over CodeMap V2 Python knowledge graphs.

Ranks executable entry candidates and structural internal seeds. It does not
infer business semantics, call order, runtime reachability or data flow.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from pathlib import Path
import json
import sys

from .code_knowledge_graph import audit, digest, load_models, read, write

ENTRY_TYPES = {
    "django_route": "web_request", "fastapi_route": "web_request",
    "flask_route": "web_request", "fastapi_websocket": "websocket",
    "django_management_command": "command", "click_command": "command",
    "typer_command": "command", "package_script": "command",
    "main_guard": "script", "celery_task": "background_task",
    "fastapi_lifecycle": "lifecycle", "flask_lifecycle": "lifecycle",
}
NON_OPERATION_TYPES = {
    "django_url_include", "django_wsgi", "django_asgi",
    "django_management_launcher", "streamlit_ui_module",
}
WEIGHTS = {
    "framework_or_package_entry": 100, "resolved_main_guard": 75,
    "lifecycle_entry": 40, "direct_callee_max": 20,
    "direct_caller_max": 12, "reachable_function_max": 24,
    "cross_component_max": 16, "integration_max": 15,
    "complexity_max": 8,
}
LIMITATIONS = [
    "The operation catalog is a navigation aid derived from source declarations and graph structure, not a complete business capability specification.",
    "Entry declarations are preserved even if unresolved, unmounted, or not executable operation roots.",
    "Internal seeds are structural candidates, not externally accessible operations. Ranked evidence is not a probability.",
    "Reachability is bounded resolved static call traversal; it excludes unresolved dynamic dispatch. Paths are not execution sequences.",
    "Existing LLM purposes are unverified and are not used to rank or infer connections.",
    "Coverage refers to indexed Python functions only, not the whole runtime or other languages.",
]


def build_capabilities(graph, *, limit=12, max_hops=4, max_nodes=200):
    if graph.get("schema_version") != "2.0":
        raise ValueError("Expected a V2 knowledge graph")
    if not 1 <= limit <= 100 or not 1 <= max_hops <= 12 or not 2 <= max_nodes <= 2000:
        raise ValueError("Limits: selection 1–100, hops 1–12, nodes 2–2000")
    idx = {n["id"]: n for n in graph["nodes"]}
    fn = {k:n for k,n in idx.items() if n["kind"] == "function"}
    edges = {e["id"]: e for e in graph["edges"]}
    adj, incoming = defaultdict(list), defaultdict(set)
    owner, module_owner = {}, {}
    handlers, root_decls = defaultdict(set), defaultdict(list)
    integrations, unresolved = defaultdict(list), defaultdict(list)
    for e in graph["edges"]:
        a,b,k = e["source"],e["target"],e["kind"]
        if k == "OWNS_MODULE":
            module_owner[b] = a
        elif k == "CALLS_STATIC":
            adj[a].append(e)
            incoming[b].add(a)
        elif k == "HANDLER_CANDIDATE":
            handlers[a].add(b)
        elif k == "CALLS_INTEGRATION_CANDIDATE":
            integrations[a].append(e["id"])
        elif k == "HAS_UNRESOLVED_CALL":
            unresolved[a].append(e["id"])
    for e in graph["edges"]:
        if e["kind"] == "DECLARES_FUNCTION":
            owner[e["target"]] = module_owner[e["source"]]
    for a in adj:
        adj[a].sort(key=lambda e:(str(idx[e["target"]]["key"]),e["id"]))
    declarations = []
    for d in sorted((n for n in idx.values() if n["kind"] == "entry_declaration"),key=lambda n:n["id"]):
        attr = d["attributes"]; kind = attr["kind"]
        targets = sorted(handlers[d["id"]])
        family = ENTRY_TYPES.get(kind)
        status = ("unsupported_or_non_operation_declaration" if family is None else
                  "resolved_operation_candidate" if len(targets)==1 else "unresolved_operation_declaration")
        row = {"declaration_id":d["id"],"kind":kind,"family":family,
               "label":d["label"],"route":attr.get("route"),"http_methods":attr.get("http_methods",[]),
               "target":attr.get("target"),"source_refs":d["source_refs"],
               "handler_ids":targets,"status":status}
        declarations.append(row)
        if status == "resolved_operation_candidate":
            root_decls[targets[0]].append(row)

    def reachable(root):
        # One stable shortest-path witness per reachable node, not all paths.
        prev = {root:None}; depth = {root:0}; queue = deque([root])
        hop_cut, node_cut = False, False
        while queue:
            a = queue.popleft()
            for e in adj[a]:
                b = e["target"]
                if b in prev:
                    continue
                if depth[a] >= max_hops:
                    hop_cut = True
                    continue
                if len(prev) >= max_nodes:
                    node_cut = True
                    continue
                prev[b],depth[b] = e["id"],depth[a]+1
                queue.append(b)
        return prev, depth, hop_cut, node_cut

    def purpose(n):
        a = n["attributes"]; s = a.get("summary")
        return {"text":s.get("purpose"),"status":"existing_llm_summary_unverified"} if (
            isinstance(s,dict) and isinstance(s.get("purpose"),str) and s["purpose"].strip()) else None

    candidates, excluded = [], []
    for fid,n in sorted(fn.items(),key=lambda p:str(p[1]["key"])):
        direct = {e["target"] for e in adj[fid]} - {fid}
        callers = incoming[fid] - {fid}
        ds = root_decls[fid]
        # Pure leaf functions are retained in the accounting but do not become
        # operations unless explicitly declared or associated with an integration.
        if not ds and not direct and not integrations[fid]:
            excluded.append({"function_id":fid,"reason":"no_entry_or_outgoing_resolved_call_or_integration"})
            continue
        prev,depth,hop_cut,node_cut = reachable(fid)
        reached = set(prev)-{fid}
        components = {owner[x] for x in prev}
        integration_ids = sorted({i for x in prev for i in integrations[x]})
        kinds = sorted({d["kind"] for d in ds})
        family = sorted({d["family"] for d in ds})
        strength = max([0]+[
            WEIGHTS["resolved_main_guard"] if k=="main_guard" else
            WEIGHTS["lifecycle_entry"] if ENTRY_TYPES[k]=="lifecycle" else
            WEIGHTS["framework_or_package_entry"] for k in kinds])
        complexity = n["attributes"].get("complexity")
        points = {
            "entry_evidence":strength,
            "unique_direct_callees":min(WEIGHTS["direct_callee_max"],4*len(direct)),
            "unique_direct_callers":min(WEIGHTS["direct_caller_max"],2*len(callers)),
            "bounded_reachable_functions":min(WEIGHTS["reachable_function_max"],2*len(reached)),
            "cross_component_reach":min(WEIGHTS["cross_component_max"],4*(len(components)-1)),
            "integration_observations":min(WEIGHTS["integration_max"],5*len(integration_ids)),
            "reported_complexity":min(WEIGHTS["complexity_max"], max(0,complexity-1)) if type(complexity)==int else 0,
        }
        candidates.append({
            "function_id":fid,"function_key":n["key"],"title":n["label"],
            "component_id":owner[fid],"component_title":idx[owner[fid]]["label"],
            "source_refs":n["source_refs"],"purpose":purpose(n),
            "category":"declared_operation_candidate" if ds else "internal_operation_seed",
            "entry_declaration_ids":sorted(d["declaration_id"] for d in ds),"entry_families":family,
            "score":sum(points.values()),"score_breakdown":points,
            "metrics":{"unique_direct_callees":len(direct),"unique_direct_callers":len(callers),
                       "reachable_functions":len(reached),"reachable_components":len(components),
                       "unresolved_call_sites_in_visited_functions":sum(len(unresolved[x]) for x in prev),
                       "integration_observations":len(integration_ids),"hop_limit_encountered":hop_cut,
                       "node_limit_encountered":node_cut},
        })
    candidates.sort(key=lambda r:(-r["score"],r["function_key"],r["function_id"]))
    # Diversity is package/component based; reserve up to one quarter of slots
    # for internal discovery when both candidate types exist. Fill any unused slots.
    chosen = []
    def take(pool, amount):
        groups = defaultdict(deque)
        for r in pool:
            groups[r["component_id"]].append(r)
        count = 0
        while groups and count < amount:
            for k in sorted(groups,key=lambda k:(-groups[k][0]["score"],k)):
                if count >= amount:
                    break
                chosen.append(groups[k].popleft())
                count += 1
                if not groups[k]:
                    del groups[k]
    declared = [r for r in candidates if r["category"]=="declared_operation_candidate"]
    internal = [r for r in candidates if r["category"]=="internal_operation_seed"]
    reserve = min(len(internal),limit//4) if declared else limit
    take(declared,limit-reserve)
    take(internal,limit-len(chosen))
    used = {r["function_id"] for r in chosen}
    if len(chosen)<limit:
        take([r for r in candidates if r["function_id"] not in used],limit-len(chosen))

    # Selected roots get reproducible witnesses. All underlying call site IDs
    # remain in the original graph, including duplicate and unresolved sites.
    selections=[]
    for rank,r in enumerate(chosen,1):
        root=r["function_id"]; prev,depth,_,_=reachable(root)
        seen=set(prev)
        paths=[]
        # Prioritize witnesses to another component and integration-bearing
        # functions, then farther paths; at most eight inspection examples.
        targets=sorted(seen-{root},key=lambda x:(owner[x]==owner[root],not bool(integrations[x]),-depth[x],str(fn[x]["key"])))
        for t in targets[:8]:
            current=t; chain=[]
            while prev[current] is not None:
                e=edges[prev[current]]
                chain.append(e["id"]);current=e["source"]
            paths.append({"target_function_id":t,"static_call_edge_ids":list(reversed(chain))})
        selections.append({"rank":rank,"function_id":root,"selection_reason":"component_diverse_declared_first_and_internal_quota",
                           "visited_function_ids":sorted(seen),
                           "reachable_component_ids":sorted({owner[x] for x in seen}),
                           "static_path_witnesses":paths,
                           "integration_edge_ids":sorted({i for x in seen for i in integrations[x]}),
                           "unresolved_call_edge_ids":sorted({i for x in seen for i in unresolved[x]})})
    # A capability area is an inventory bucket, not an inferred business domain.
    areas=defaultdict(list)
    for r in candidates:
        areas[r["component_id"]].append(r)
    return {
        "schema_version":"2.1","graph_sha256_canonical":digest(graph),
        "source_snapshot":graph["source_snapshot"],"runtime_verified":False,
        "settings":{"limit":limit,"max_hops":max_hops,"max_nodes":max_nodes},
        "ranking_weights":WEIGHTS,"declarations":declarations,"candidates":candidates,
        "excluded_functions":excluded,"selected_operations":selections,
        "capability_areas":[{"component_id":k,"title":idx[k]["label"],
            "candidate_ids":[r["function_id"] for r in rr],
            "declared_count":sum(r["category"]=="declared_operation_candidate" for r in rr)}
            for k,rr in sorted(areas.items())],
        "coverage":{
            "indexed_functions":len(fn),"candidate_functions":len(candidates),
            "excluded_functions":len(excluded),"entry_declarations":len(declarations),
            "declaration_statuses":dict(Counter(r["status"] for r in declarations)),
            "declared_operation_candidates":len(declared),"internal_operation_seeds":len(internal),
            "selected_operations":len(selections),
            "selected_components":len({r["component_id"] for r in chosen}),
            "selected_reachable_functions_union":len({f for s in selections for f in s["visited_function_ids"]}),
            "selected_with_hop_cut":sum(r["metrics"]["hop_limit_encountered"] for r in chosen),
            "selected_with_node_cut":sum(r["metrics"]["node_limit_encountered"] for r in chosen),
        },"limitations":LIMITATIONS,
    }


def verify_model(model,graph):
    expected=build_capabilities(graph,**model["settings"])
    if digest(expected)!=digest(model):
        raise ValueError("Capability model differs from deterministic reconstruction")
    return {"status":"passed","runtime_verified":False,
            "semantic_claims_verified":False,"coverage":model["coverage"],
            "graph_sha256_canonical":model["graph_sha256_canonical"],
            "checks":["deterministic_reconstruction","declaration_accounting",
                      "candidate_accounting","bounded_static_path_witnesses","graph_identity"]}


def report(model,graph):
    index={n["id"]:n for n in graph["nodes"]}
    edges={e["id"]:e for e in graph["edges"]}
    candidates={r["function_id"]:r for r in model["candidates"]}
    def safe(s):
        return str(s).replace("\\","\\\\").replace("<","&lt;").replace(">","&gt;").replace("\n"," ").replace("|","\\|")
    lines=["# Application operation catalog","",
           "Source-backed candidates. Not a runtime trace or verified business capability classification.","",
           "## Selected operations",""]
    for s in model["selected_operations"]:
        r=candidates[s["function_id"]]
        lines += [f"### {s['rank']}. {safe(r['title'])}","",
                  f"- Component: {safe(r['component_title'])}",
                  f"- Category: {r['category']}; score: {r['score']}",
                  f"- Source: {safe(r['function_key'])}",
                  f"- Reachable functions within budget: {r['metrics']['reachable_functions']}",
                  f"- Unresolved calls in visited functions: {r['metrics']['unresolved_call_sites_in_visited_functions']}",
                  f"- Integration observations: {r['metrics']['integration_observations']}"]
        for d in model["declarations"]:
            if d["declaration_id"] in r["entry_declaration_ids"]:
                lines.append(f"- Declaration: {safe(d['kind'])} {safe(' '.join(d['http_methods']))} {safe(d['route'] or d['target'] or d['label'])}")
        if r["purpose"]:
            lines.append("- Existing unverified summary: "+safe(r["purpose"]["text"]))
        for p in s["static_path_witnesses"][:3]:
            names=[r["function_key"]]+[index[edges[e]["target"]]["key"] for e in p["static_call_edge_ids"]]
            lines.append("- Static path candidate: "+" → ".join(safe(n) for n in names))
        lines.append("")
    lines += ["## Coverage",""]+[f"- {k}: {safe(v)}" for k,v in model["coverage"].items()]
    lines += ["","## Limitations",""]+["- "+x for x in model["limitations"]]
    return "\n".join(lines)+"\n"


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("build","verify"):
        x=sub.add_parser(name)
        x.add_argument("--run-dir",type=Path,required=True)
        x.add_argument("--graph",type=Path,required=True)
        if name=="build":
            x.add_argument("--output-dir",type=Path,required=True)
            x.add_argument("--limit",type=int,default=12)
            x.add_argument("--max-hops",type=int,default=4)
            x.add_argument("--max-nodes",type=int,default=200)
        else:
            x.add_argument("--model",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        graph=read(a.graph)
        docs,names=load_models(a.run_dir/"codemap")
        audit(graph,docs,names)
        if a.command=="build":
            out=a.output_dir.resolve()
            for root in (a.run_dir.resolve(),a.graph.resolve().parent):
                if out==root or root in out.parents:
                    raise ValueError("Output must be outside existing run and graph directories")
            if out.exists() and (not out.is_dir() or any(out.iterdir())):
                raise ValueError("Choose a fresh empty directory")
            model=build_capabilities(graph,limit=a.limit,max_hops=a.max_hops,max_nodes=a.max_nodes)
            quality=verify_model(model,graph)
            out.mkdir(parents=True,exist_ok=True)
            write(out/"capability_model.json",model)
            write(out/"capability_quality.json",quality)
            (out/"capability_report.md").write_text(report(model,graph),encoding="utf-8")
            print(json.dumps({"status":quality["status"],"coverage":model["coverage"],"output":str(out),
                              "additional_llm_requests":0},indent=2))
        else:
            print(json.dumps(verify_model(read(a.model),graph),indent=2))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
        print("Capability model error: "+str(exc),file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())

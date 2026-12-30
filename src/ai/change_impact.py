"""V2.12: deterministic, offline change-impact candidates over a verified V2.9 explorer."""
from __future__ import annotations
import argparse
from collections import defaultdict, deque
import hashlib
import html
import json
from pathlib import Path, PurePosixPath
import sys

from .code_knowledge_graph import digest, read, write
from .repository_qa import load_explorer

SCHEMA = "2.12"
LIMITATIONS = [
    "Potential blast radius for a hypothetical change, not a prediction of breakage. No diff, target code execution, runtime trace, or test execution.",
    "Call paths run from a potentially affected caller toward the selected function. Import paths are separate module-level evidence, not proof of function use.",
    "Only retained resolved static edges are traversed. Dynamic/unresolved calls, excluded files, and dependencies outside the indexed snapshot can hide impact.",
    "Data witnesses are existing bounded static dependencies (independent of reverse call-depth settings) and may merge assignments. Return links do not establish that a changed value reaches a particular endpoint.",
    "Effect records are direct observations in selected functions or context in candidate operations; no changed state or deployment is established.",
    "Test candidates are indexed test-like paths reached by call/import traversal; excluded tests are not discovered. No coverage or test adequacy is claimed.",
    "Verify the V2.9 explorer against source before use. Report identifiers and source coordinates refer to the saved snapshot; keep private.",
]


def resolve(nodes, selector, kind):
    q = selector.strip()
    if not q:
        raise ValueError("Empty target")
    pool = [n for n in nodes.values() if n["kind"] == kind]
    exact = [n for n in pool if q == n["id"] or q == n["key"]]
    if len(exact) == 1:
        return exact[0]
    if kind == "function":
        matches = [n for n in pool if q in {n["key"].rsplit("@", 1)[0], n["label"], n["label"].split(".")[-1]}]
    else:
        matches = [n for n in pool if q == n["label"] or any(q == r.get("file") for r in n.get("source_refs", []))]
    if len(matches) != 1:
        raise ValueError("Target is missing or ambiguous; use exact indexed key. Matches: " + ", ".join(n["key"] for n in matches[:12]))
    return matches[0]


def reverse_walk(seeds, edges, max_depth, max_nodes):
    """Shortest reverse graph witnesses; retain source->target edge orientation."""
    seeds = sorted(set(seeds))
    if len(seeds) > max_nodes:
        raise ValueError("Seed count exceeds --max-nodes; increase bound or choose a narrower function")
    incoming = defaultdict(list)
    for e in edges:
        incoming[e["target"]].append(e)
    for rows in incoming.values():
        rows.sort(key=lambda e: (e["source"], e["id"]))
    seen = {k: {"node_id": k, "distance": 0, "seed_id": k, "edge_ids": []} for k in seeds}
    queue = deque(seeds)
    while queue:
        v = queue.popleft()
        row = seen[v]
        if row["distance"] >= max_depth:
            continue
        for e in incoming[v]:
            u = e["source"]
            if u in seen or len(seen) >= max_nodes:
                continue
            seen[u] = {"node_id": u, "distance": row["distance"] + 1, "seed_id": row["seed_id"],
                       "edge_ids": [e["id"], *row["edge_ids"]]}
            queue.append(u)
    # Count distinct unvisited *frontier candidates*, not the whole omitted graph.
    frontier = defaultdict(set)
    for v, row in seen.items():
        for e in incoming[v]:
            if e["source"] not in seen:
                frontier["depth" if row["distance"] >= max_depth else "node_budget"].add(e["source"])
    return {"seeds": seeds, "rows": sorted(seen.values(), key=lambda x: (x["distance"], x["node_id"])),
            "frontier": {k: len(frontier[k]) for k in ("depth", "node_budget")}}


def test_like(node):
    for r in node.get("source_refs", []):
        p = PurePosixPath(r.get("file", ""))
        if any(s in {"test", "tests", "__tests__"} for s in p.parts[:-1]) or p.name.startswith("test_") or p.name.endswith("_test.py"):
            return True
    return False


def analyze(m, target, kind="function", max_depth=8, max_nodes=500):
    if kind not in {"function", "module"} or type(max_depth) is not int or not 1 <= max_depth <= 30 or type(max_nodes) is not int or not 1 <= max_nodes <= 10000:
        raise ValueError("Invalid impact options")
    nodes = {n["id"]: n for n in m["graph"]["nodes"]}
    edges = {e["id"]: e for e in m["graph"]["edges"]}
    chosen = resolve(nodes, target, kind)
    tid = chosen["id"]
    seeds = [tid] if kind == "function" else sorted(n["id"] for n in nodes.values() if n["kind"] == "function" and n.get("module_id") == tid)
    call_edges = [e for e in edges.values() if e["kind"] == "CALLS_STATIC" and nodes[e["source"]]["kind"] == nodes[e["target"]]["kind"] == "function"]
    import_edges = [e for e in edges.values() if e["kind"] == "IMPORTS_STATIC" and nodes[e["source"]]["kind"] == nodes[e["target"]]["kind"] == "module"]
    calls = reverse_walk(seeds, call_edges, max_depth, max_nodes)
    imports = reverse_walk([tid], import_edges, max_depth, max_nodes) if kind == "module" else None
    cr = {r["node_id"]: r for r in calls["rows"]}
    ir = {r["node_id"]: r for r in imports["rows"]} if imports else {}
    seedset = set(seeds)
    # Discover operation candidates from globally retained resolved graph, not just the six expanded roots.
    ops = {o["root_function_id"]: o for o in m["operations"]}
    catalog = {o["function_id"]: o for o in m["operation_candidates"]}
    handlers = defaultdict(list)
    for d in m["entry_declarations"]:
        for h in d["handler_ids"]:
            handlers[h].append(d)
    op_rows = []
    for fid in sorted(set(cr) & (set(ops) | set(catalog) | set(handlers)), key=lambda k: (cr[k]["distance"], k)):
        op = ops.get(fid)
        op_rows.append({"function_id": fid, "distance": cr[fid]["distance"], "edge_ids": cr[fid]["edge_ids"], "seed_id": cr[fid]["seed_id"],
                        "expanded": op is not None, "catalog_category": catalog.get(fid, {}).get("category"),
                        "declarations": handlers[fid],
                        "expanded_context": {"coverage": op["coverage"], "effect_coverage": op["effects"]["coverage"],
                                             "deployment": op["deployment"]} if op is not None else None})
    # Retain links whose return origin belongs to the selected scope. Separate
    # from general call reachability; do not concatenate arbitrary graph paths.
    dn = {n["id"]: n for n in m["data"]["nodes"]}
    de = {e["id"]: e for e in m["data"]["edges"]}
    changed_return_links = [e for e in de.values() if e["kind"] == "RETURN_TO_CALL_RESULT" and dn[e["source"]]["function_id"] in seedset]
    changed_return_links.sort(key=lambda e: e["id"])
    return_ids = {e["id"] for e in changed_return_links}
    witnesses = []
    for o in m["operations"]:
        root = o["root_function_id"]
        for w in o["data"]["trace_witnesses"]:
            overlap = sorted(return_ids.intersection(w["edge_ids"]))
            if overlap:
                witnesses.append({"root": root, "kind": "data", "witness": w, "matched_return_edge_ids": overlap})
        for w in o["effects"]["input_witnesses"]:
            overlap = sorted(return_ids.intersection(w["edge_ids"]))
            if overlap:
                witnesses.append({"root": root, "kind": "effect_input", "witness": w, "matched_return_edge_ids": overlap})
    fx = {e["id"]: e for e in m["effects"]["observations"]}
    direct_effects = [e for e in fx.values() if e["function_id"] in seedset]
    direct_effects.sort(key=lambda x: x["id"])
    relevant_functions = set(cr) | {dn[n]["function_id"] for e in changed_return_links for n in (e["source"], e["target"])}
    data_ids = {n for e in changed_return_links for n in (e["source"], e["target"])}
    data_edge_ids = set(return_ids)
    effect_ids = {e["id"] for e in direct_effects}
    for w in witnesses:
        path = w["witness"]
        relevant_functions.add(w["root"])
        data_edge_ids.update(path["edge_ids"])
        data_ids.add(path.get("start_node", path.get("origin_node")))
        if w["kind"] == "effect_input":
            effect_ids.add(path["effect_id"])
    for eid in data_edge_ids:
        data_ids.update((de[eid]["source"], de[eid]["target"]))
    relevant_functions.update(dn[n]["function_id"] for n in data_ids)
    components = defaultdict(lambda: {"call_functions": [], "import_modules": []})
    for fid in cr:
        components[nodes[fid].get("component_id") or "" ]["call_functions"].append(fid)
    for mid in ir:
        components[nodes[mid].get("component_id") or "" ]["import_modules"].append(mid)
    comp_rows = [{"component_id": k or None, "label": nodes[k]["label"] if k in nodes else "Unassigned",
                  **{key: sorted(ids) for key, ids in val.items()}} for k, val in sorted(components.items())]
    # No test-name guessing across unrelated files.
    tests = [{"node_id": k, "kind": "function", "distance": r["distance"]} for k, r in cr.items() if test_like(nodes[k])]
    tests += [{"node_id": k, "kind": "module", "distance": r["distance"]} for k, r in ir.items() if test_like(nodes[k])]
    unresolved = [e for e in edges.values() if e["kind"] == "HAS_UNRESOLVED_CALL" and e["source"] in cr]
    used = {e for row in [*cr.values(), *ir.values()] for e in row["edge_ids"]}
    node_ids = relevant_functions | set(ir) | {tid}
    node_ids.update(k for k in components if k in nodes)
    report = {
        "schema_version": SCHEMA, "project": m["project_name"], "snapshot": m["snapshot"], "explorer_sha256": digest(m),
        "selector": {"target": target, "kind": kind, "max_depth": max_depth, "max_nodes": max_nodes},
        "target_id": tid, "call_impact": calls, "import_impact": imports,
        "operation_candidates": op_rows, "components": comp_rows, "test_candidates": tests,
        "return_dependency_links": sorted(return_ids), "data_witnesses": witnesses,
        "direct_effect_ids": [e["id"] for e in direct_effects],
        "unresolved_call_observations": sorted(unresolved, key=lambda e: e["id"]),
        "evidence": {"nodes": {k: nodes[k] for k in sorted(node_ids)}, "graph_edges": {k: edges[k] for k in sorted(used)},
                     "data_nodes": {k: dn[k] for k in sorted(data_ids)}, "data_edges": {k: de[k] for k in sorted(data_edge_ids)},
                     "effects": {k: fx[k] for k in sorted(effect_ids)}},
        "coverage": {"selected_functions": len(seeds), "caller_candidates": len(cr) - len(seeds),
                     "direct_callers": sum(r["distance"] == 1 for r in cr.values()),
                     "importer_candidates": len(ir)-1 if imports else 0,
                     "operation_candidates": len(op_rows), "expanded_operations": sum(r["expanded"] for r in op_rows),
                     "components": len(comp_rows), "return_dependency_links": len(return_ids),
                     "retained_matching_witnesses": len(witnesses), "direct_effects": len(direct_effects),
                     "indexed_test_candidates": len(tests), "unresolved_calls_in_scope": len(unresolved),
                     "repository_unresolved_calls": m["coverage"]["remaining_unresolved"]},
        "limitations": LIMITATIONS, "runtime_verified": False, "semantic_claims_verified": False,
    }
    return report


def esc(s):
    return html.escape(str(s), quote=True)


def coord(ref):
    if not ref:
        return "No source coordinate retained"
    return f'{ref.get("file", "?")}:{ref.get("start_line", "?")}'


def render(r):
    ev = r["evidence"]
    nodes = ev["nodes"]
    graph = ev["graph_edges"]
    label = lambda k: nodes[k]["label"]
    key = lambda k: nodes[k]["key"]
    def raw(v):
        return '<details><summary>Evidence record</summary><pre>'+esc(json.dumps(v, indent=2, ensure_ascii=False))+'</pre></details>'
    def path(row):
        start = row["node_id"]
        s = ['<div class="path"><span class="node">'+esc(label(start))+'</span>']
        for eid in row["edge_ids"]:
            e = graph[eid]
            s.append('<span class="arrow" title="'+esc("; ".join(coord(x) for x in e.get("source_refs", [])))+'">→</span><span class="node">'+esc(label(e["target"]))+'</span>')
        return "".join(s)+'</div>'+raw({"node": nodes[start], "links": [graph[e] for e in row["edge_ids"]]})
    def data_path(w):
        item=w["witness"]
        start=item.get("start_node",item.get("origin_node"))
        def dlabel(k):
            n=ev["data_nodes"][k]
            return esc(n["label"])+'<small>'+esc(nodes[n["function_id"]]["label"])+'</small>'
        bits=['<div class="path"><span class="node">'+dlabel(start)+'</span>']
        for eid in item["edge_ids"]:
            e=ev["data_edges"][eid]
            bits.append('<span class="dataarrow">'+esc(e["kind"].lower().replace("_"," "))+' →</span><span class="node">'+dlabel(e["target"])+'</span>')
        if w["kind"]=="effect_input":
            effect=ev["effects"][item["effect_id"]]
            bits.append('<span class="dataarrow">input anchor →</span><span class="node">'+esc(effect["intent"])+'</span>')
        return "".join(bits)+'</div>'+raw({"witness":w,"edges":[ev["data_edges"][k] for k in item["edge_ids"]]})
    def section(title, items, empty="No retained candidates."):
        return '<section><h2>'+esc(title)+'</h2>'+("".join(items) if items else '<p class="muted">'+esc(empty)+'</p>')+'</section>'
    def row(title, sub, body):
        return '<article><h3>'+esc(title)+'</h3><p class="muted">'+esc(sub)+'</p>'+body+'</article>'
    c = r["coverage"]
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\';base-uri \'none\';form-action \'none\'"><title>CodeMap · Change Impact</title><style>body{margin:0;background:#f3f6f8;color:#162b40;font:15px/1.55 system-ui,sans-serif}header{background:#13283e;color:white;padding:20px 5vw}main{max-width:1250px;margin:auto;padding:28px 24px}h1{font-size:29px;overflow-wrap:anywhere;margin:0}h2{font-size:20px;margin-top:0}h3{font-size:15px;overflow-wrap:anywhere;margin:0}p{margin:7px 0}.muted{color:#5f7184;font-size:13px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:20px 0}.metric,section{background:white;border:1px solid #dce4eb;border-radius:10px;padding:15px}.metric b{font-size:26px;display:block}.metric small{color:#5f7184}section{margin:15px 0}article{padding:14px 0;border-bottom:1px solid #e6ecf0}article:last-child{border:0}.path{display:flex;gap:8px;align-items:center;overflow:auto;padding:10px 0}.node{background:#eaf4ff;border:1px solid #9db8df;border-radius:7px;padding:8px 12px;flex-shrink:0;max-width:300px;overflow-wrap:anywhere}.arrow{color:#2366ac;font-size:24px}.dataarrow{font-size:12px;color:#007d79;flex:0 0 86px;text-align:center}.node small{display:block;color:#526b82;font-size:11px}.warn{padding:12px;background:#fff5df;border-left:4px solid #e2a04b}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f4f8;padding:10px;font-size:12px}summary{cursor:pointer;color:#285db2}nav{display:flex;gap:12px;flex-wrap:wrap}nav a{color:#285db2}</style></head><body><header><strong>CodeMap / Change Impact</strong><div>Static candidates · Runtime not verified</div></header><main>']
    parts.append('<h1>'+esc(key(r["target_id"]))+'</h1><p>'+esc(r["project"])+' · hypothetical '+esc(r["selector"]["kind"])+' change</p>')
    parts.append('<div class="metrics">'+''.join('<div class="metric"><b>'+str(c[k])+'</b><small>'+esc(k.replace("_"," "))+'</small></div>' for k in ("caller_candidates","direct_callers","operation_candidates","components","return_dependency_links","indexed_test_candidates"))+'</div>')
    parts.append('<div class="warn">These paths show potential dependency exposure, not observed failures. Call arrows point from caller to changed target. '+esc(r["call_impact"]["frontier"])+' unvisited frontier candidates (by bound).</div>')
    parts.append(section("Operation and endpoint candidates", [row(key(o["function_id"]), ("Expanded" if o["expanded"] else "Not expanded")+" · "+str(o["distance"])+" call hops",path({"node_id":o["function_id"],"edge_ids":o["edge_ids"]})+raw({"declarations":o["declarations"],"expanded_context":o["expanded_context"]})) for o in r["operation_candidates"]]))
    parts.append(section("Reverse call blast radius", [row(key(x["node_id"]),str(x["distance"])+" call hops",path(x)) for x in r["call_impact"]["rows"] if x["distance"]]))
    if r["import_impact"] is not None:
        parts.append(section("Module import exposure (separate from call impact)", [row(key(x["node_id"]),str(x["distance"])+" import hops",path(x)) for x in r["import_impact"]["rows"] if x["distance"]]))
    parts.append(section("Component exposure", [row(x["label"],f'{len(x["call_functions"])} call-scope functions · {len(x["import_modules"])} import-scope modules',raw(x)) for x in r["components"]]))
    parts.append(section("Return dependencies originating in selected functions", [row(ev["data_nodes"][e["source"]]["label"]+" → "+ev["data_nodes"][e["target"]]["label"],coord(e.get("source_ref")),raw(e)) for e in (ev["data_edges"][k] for k in r["return_dependency_links"])]))
    parts.append(section("Retained lineage witnesses containing these return links", [row(key(w["root"]),w["kind"]+" · matching return link(s)",data_path(w)) for w in r["data_witnesses"]], "No retained matching witness. This is a modeling gap, not evidence of no data impact."))
    parts.append(section("Direct effects observed in selected functions", [row(ev["effects"][k]["intent"],coord(ev["effects"][k].get("source")),raw(ev["effects"][k])) for k in r["direct_effect_ids"]]))
    parts.append(section("Indexed test candidates to investigate", [row(key(t["node_id"]),t["kind"]+" · "+str(t["distance"])+" hops",raw(t)) for t in r["test_candidates"]], "No test candidate found in indexed dependency paths. Tests may have been excluded; do not infer coverage."))
    parts.append(section("Coverage and unresolved boundaries", [raw(c),raw(r["call_impact"]["frontier"]),raw(r["import_impact"]["frontier"] if r["import_impact"] else None),raw(r["unresolved_call_observations"]),'<ul>'+''.join('<li>'+esc(x)+'</li>' for x in r["limitations"])+'</ul>']))
    return "".join(parts)+'</main></body></html>'


def quality(r):
    frontier = r["call_impact"]["frontier"]
    imports = r["import_impact"]
    limited = any(frontier.values()) or bool(imports and any(imports["frontier"].values()))
    return {"status": "passed_with_warnings" if limited or r["coverage"]["unresolved_calls_in_scope"] else "passed",
            "report_sha256": digest(r), "html_sha256": hashlib.sha256(render(r).encode()).hexdigest(),
            "coverage": r["coverage"], "additional_llm_requests": 0, "runtime_verified": False, "semantic_claims_verified": False,
            "checks": ["explorer_digest", "deterministic_reverse_traversal", "typed_source_paths", "retained_return_witness_membership", "html_integrity"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for cmd in ("build","verify"):
        a = sub.add_parser(cmd)
        a.add_argument("--explorer-dir", type=Path, required=True)
        a.add_argument("--output-dir", type=Path, required=True)
        if cmd == "build":
            g = a.add_mutually_exclusive_group(required=True)
            g.add_argument("--function")
            g.add_argument("--module")
            a.add_argument("--max-depth",type=int,default=8)
            a.add_argument("--max-nodes",type=int,default=500)
    a=p.parse_args(argv)
    try:
        src=a.explorer_dir.resolve(); out=a.output_dir.resolve()
        if src==out or src in out.parents or out in src.parents:
            raise ValueError("Use a separate output directory")
        m=load_explorer(src)
        if a.command=="build":
            if out.exists() and (not out.is_dir() or any(out.iterdir())):
                raise ValueError("Use a fresh empty output directory")
            r=analyze(m,a.function if a.function is not None else a.module,"function" if a.function is not None else "module",a.max_depth,a.max_nodes)
            q=quality(r)
            out.mkdir(parents=True,exist_ok=True)
            write(out/"impact_model.json",r);write(out/"impact_quality.json",q)
            (out/"change_impact.html").write_text(render(r),encoding="utf-8")
        else:
            r=read(out/"impact_model.json")
            expected=analyze(m,**r["selector"])
            q=quality(expected)
            if r!=expected or read(out/"impact_quality.json")!=q or (out/"change_impact.html").read_text(encoding="utf-8")!=render(expected):
                raise ValueError("Impact artifact mismatch")
        print(json.dumps(q,indent=2))
        print("Report:",out/"change_impact.html")
        return 0
    except (OSError,ValueError,KeyError,TypeError) as e:
        print("Change Impact error:",e,file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())

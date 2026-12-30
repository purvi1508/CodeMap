"""Deterministic, paginated architecture drilldowns from saved source evidence."""
from collections import defaultdict, Counter, deque
from pathlib import Path, PurePosixPath
import json

from .hierarchy_explorer import write_index

from .architecture_view_planner import (
    check_documents, validate_plan, node, edge, make_view, sid, refs,
    component_node, component_edges,
)

MAX_NODES = 18
MAX_EDGES = 24
DEFAULT_RENDER_LIMIT = 24
NOTE = "Static source candidates, not an execution trace. Page boundaries are presentation only."


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def focus_id(evidence, profile, focus):
    functions = evidence["functions"]
    if focus:
        matches = [f["id"] for f in functions if focus in
                   (f["id"], f["id"].rsplit("@", 1)[0], f.get("name"))]
        if len(matches) != 1:
            raise ValueError(f"Focus must identify exactly one indexed function: {focus}")
        return matches[0]
    ids = {f["id"] for f in functions}
    for candidate in profile.get("operation_candidates", []):
        if candidate.get("function_id") in ids:
            return candidate["function_id"]
    return sorted(ids)[0] if ids else None


def aggregate(observations, mapping, nodes):
    """Every observation goes into exactly one edge or within-node bucket."""
    grouped = defaultdict(list)
    within = defaultdict(list)
    for obs in observations:
        a, b = mapping[obs["from"]], mapping[obs["to"]]
        if a == b:
            within[a].append(obs)
        else:
            grouped[a, b].append(obs)
    for n in nodes:
        n["details"]["within_node_observation_ids"] = [o["id"] for o in within[n["id"]]]
    result = []
    for (a, b), rows in sorted(grouped.items()):
        counts = Counter(o["kind"] for o in rows)
        label = " / ".join(f"{n} {k}" for k, n in sorted(counts.items()))
        result.append(edge(a, b, "static_call_candidate" if counts["calls"] else "internal_import_candidate",
                           label, source_refs=refs([o["source"] for o in rows]),
                           source_ids=[o["id"] for o in rows],
                           details={"observation_ids": [o["id"] for o in rows],
                                    "call_names": sorted({o["name"] for o in rows}),
                                    "counts": dict(counts)}))
    return result


def edge_key(e):
    return (e["source"], e["target"], e["kind"])


def paginate(graph_id, title, nodes, edges, *, level, component_id=None):
    """Keep all nodes in primary pages, each edge in exactly one page.
    Boundary/spill pages repeat endpoints rather than inventing proxy edges.
    """
    by_id = {n["id"]: n for n in nodes}
    if len(by_id) != len(nodes) or len({edge_key(e) for e in edges}) != len(edges):
        raise ValueError("Duplicate graph identity")
    if any(e["source"] not in by_id or e["target"] not in by_id for e in edges):
        raise ValueError("Unknown graph endpoint")
    # Group connected nodes before disconnected inventory nodes. Prefer
    # high-degree seeds and neighboring nodes rather than alphabetical slices.
    # This is a display heuristic, not a new architecture inference.
    neighbors = defaultdict(set)
    for e in edges:
        a, b = e["source"], e["target"]
        if a != b:
            neighbors[a].add(b)
            neighbors[b].add(a)
    position = {n: i for i, n in enumerate(by_id)}
    key = lambda n: (-len(neighbors[n]), position[n])
    visited = set()
    connected = []
    for seed in sorted((n for n in by_id if neighbors[n]), key=key):
        if seed in visited:
            continue
        queue = deque([seed])
        visited.add(seed)
        while queue:
            current = queue.popleft()
            connected.append(current)
            for other in sorted(neighbors[current], key=key):
                if other not in visited:
                    visited.add(other)
                    queue.append(other)
    isolated = [n for n in by_id if n not in visited]
    chunks = [part[i:i+MAX_NODES] for part in (connected, isolated)
              for i in range(0, len(part), MAX_NODES)]
    ordered = connected + isolated
    membership = {n: i for i, chunk in enumerate(chunks) for n in chunk}
    primary_edges = defaultdict(list)
    spill = []
    for e in edges:
        a, b = membership[e["source"]], membership[e["target"]]
        if a == b and len(primary_edges[a]) < MAX_EDGES:
            primary_edges[a].append(e)
        else:
            spill.append(e)
    pages = [(ids, primary_edges[i], "primary") for i, ids in enumerate(chunks)]
    ids, current = set(), []
    for e in spill:
        pair = {e["source"], e["target"]}
        if current and (len(ids | pair) > MAX_NODES or len(current) >= MAX_EDGES):
            pages.append((sorted(ids), current, "relationship"))
            ids, current = set(), []
        ids.update(pair)
        current.append(e)
    if current:
        pages.append((sorted(ids), current, "relationship"))
    views = []
    for i, (ids, es, page_type) in enumerate(pages, 1):
        v = make_view(f"{graph_id}_{i:04d}", f"{title} — {i}/{len(pages)}",
                      "logical_components", [by_id[n] for n in ids], es, [],
                      purpose="Explore source-backed architecture at a bounded level of detail.",
                      note=NOTE + (" Repeated endpoints connect relationships across pages." if page_type == "relationship" else ""),
                      detail="drilldown")
        v["hierarchy"] = {"graph_id": graph_id, "level": level,
                          "component_id": component_id, "page_type": page_type}
        views.append(v)
    graph = {"id": graph_id, "title": title, "level": level, "component_id": component_id,
             "node_ids": ordered, "edge_keys": [list(edge_key(e)) for e in edges],
             "page_ids": [v["id"] for v in views]}
    return graph, views


def build_hierarchy(evidence, profile, component, *, project_name, focus=None):
    snapshot = check_documents(evidence, [("profile", profile), ("component", component)])
    modules = {m["id"]: m for m in evidence["modules"]}
    funcs = {f["id"]: f for f in evidence["functions"]}
    classes = {c["id"]: c for c in evidence.get("classes", [])}
    comps = {c["id"]: c for c in component["components"]}
    owner = {}
    for cid, c in comps.items():
        for mid in c["module_ids"]:
            if mid in owner:
                raise ValueError("Duplicate module ownership")
            owner[mid] = cid
    if set(owner) != set(modules):
        raise ValueError("Incomplete module ownership")
    focus = focus_id(evidence, profile, focus)
    function_module = {fid: f["module"] for fid, f in funcs.items()}
    by_file = {m["file"]: mid for mid, m in modules.items()}
    observations, focal_obs, unresolved = [], [], []
    for i, c in enumerate(evidence["call_sites"]):
        a, b = c["caller_id"], c.get("callee_id")
        if b is None:
            if a == focus:
                unresolved.append(c)
            continue
        row = {"id": f"call:{i}", "kind": "calls", "name": c["callee_expression"], "source": c["source"]}
        observations.append(dict(row, **{"from": function_module[a], "to": function_module[b]}))
        if focus in (a, b):
            focal_obs.append(dict(row, **{"from": a, "to": b}))
    for i, r in enumerate(evidence["imports"]):
        if r.get("target_module") in modules:
            observations.append({"id": f"import:{i}", "kind": "imports", "name": r["import_module"],
                                 "source": r["source"], "from": r["module"], "to": r["target_module"]})
    scoped = defaultdict(list)
    for o in observations:
        for cid in sorted({owner[o["from"]], owner[o["to"]]}):
            scoped[cid].append(o)
    entries, unassigned = defaultdict(list), []
    module_entries = defaultdict(list)
    for i, r in enumerate(evidence.get("entry_points", [])):
        fid = r.get("function_id")
        mid = function_module.get(fid) or r.get("declaring_module") or by_file.get(r["source"]["file"])
        item = {"id": f"entry:{i}", "declaration": r}
        if mid in owner:
            entries[owner[mid]].append((mid, item))
            module_entries[mid].append(item)
        else:
            unassigned.append(item)
    patterns = defaultdict(list)
    for p in evidence.get("pattern_findings", []):
        eid = p.get("matched_entity_id")
        mid = (funcs.get(eid) or classes.get(eid) or {}).get("module", eid)
        if mid in modules:
            patterns[mid].append(p["id"])
    graphs, views = [], []
    inventories = {}
    def add(gid, title, ns, es, level, cid=None):
        g, vs = paginate(gid, title, ns, es, level=level, component_id=cid)
        graphs.append(g)
        views.extend(vs)
        return g
    component_nodes = [component_node(c, evidence, profile, component) for c in comps.values()]
    cn = {n["source_ids"][0]: n["id"] for n in component_nodes}
    add("project_components", "Project components", component_nodes, component_edges(component, cn), "project")
    def fn_node(fid, *, entry=False):
        f = funcs[fid]
        summary = f.get("summary") or {}
        purpose = summary.get("purpose") or f.get("signature") or "Indexed function"
        return node(sid("F", fid), f.get("name") or fid, "entry" if entry else "process",
                    subtitle=purpose, description=str(purpose), icon="code",
                    source_refs=[f["source"]], source_ids=[fid],
                    details={"signature": f.get("signature"), "summary_status": f.get("summary_status"),
                             "summary": f.get("summary"), "summary_verified": False})
    if focus:
        ids = sorted({focus} | {o[k] for o in focal_obs for k in ("from", "to")})
        ns = [fn_node(fid, entry=fid == focus) for fid in ids]
        fm = {fid: sid("F", fid) for fid in ids}
        for n in ns:
            if n["id"] == fm[focus]:
                n["details"]["unresolved_lexical_calls"] = unresolved
        add("focal_calls", "Focal function — direct callers and callees", ns,
            aggregate(focal_obs, fm, ns), "focus", owner[function_module[focus]])
    for cid, c in sorted(comps.items(), key=lambda x: (x[0] != (owner[function_module[focus]] if focus else None),
                                                       -len(entries[x[0]]), x[0])):
        prefix = sid("c", cid).lower()
        title = c.get("title", cid)
        mids = sorted(c["module_ids"])
        obs = scoped[cid]
        neighbors = sorted({owner[o[k]] for o in obs for k in ("from", "to")} - {cid})
        external = {mid: sid("X", owner[mid]) for mid in modules if owner[mid] in neighbors}
        def external_nodes():
            return [node(sid("X", other), comps[other].get("title", other), "component",
                         subtitle="Related component", source_ids=[other],
                         source_refs=[{"file": modules[m]["file"]} for m in comps[other]["module_ids"]],
                         details={"external_to_this_component": True}) for other in neighbors]
        def describe(members):
            fids = [f for m in members for f in modules[m]["function_ids"]]
            return {"module_ids": members, "function_ids": fids,
                    "class_ids": [k for m in members for k in modules[m]["class_ids"]],
                    "summarized_function_ids": [f for f in fids if funcs[f].get("summary")],
                    "entry_declaration_ids": [r["id"] for m in members for r in module_entries[m]],
                    "pattern_ids": sorted({p for m in members for p in patterns[m]})}
        def describe_text(members):
            info = describe(members)
            summary = [str(funcs[f]["summary"].get("purpose", "")) for f in info["summarized_function_ids"]
                       if isinstance(funcs[f].get("summary"), dict)]
            counts = (f"{len(members)} indexed module(s), {len(info['function_ids'])} functions, "
                      f"{len(info['class_ids'])} classes, {len(info['entry_declaration_ids'])} entry declarations.")
            return counts + (" Selected LLM summary purposes (unverified): " + " | ".join(summary[:3]) if summary else "")
        packages = defaultdict(list)
        for mid in mids:
            packages[str(PurePosixPath(modules[mid]["file"]).parent)].append(mid)
        ns, mapping = [], dict(external)
        for path, members in sorted(packages.items()):
            for i in range(0, len(members), 16):
                batch = members[i:i+16]
                ident = sid("G", (cid, path, i))
                mapping.update({m: ident for m in batch})
                suffix = f" · {i//16+1}" if len(members) > 16 else ""
                ns.append(node(ident, (path if path != "." else "Project root")+suffix, "module_group",
                               subtitle=f"{len(batch)} modules · {sum(len(modules[m]['function_ids']) for m in batch)} functions",
                               source_ids=batch, source_refs=[{"file": modules[m]["file"]} for m in batch],
                               description=describe_text(batch), details=describe(batch)))
        ns += external_nodes()
        add(prefix+"_packages", title+" — packages", ns, aggregate(obs, mapping, ns), "packages", cid)
        mapping = {**external, **{m: sid("M", m) for m in mids}}
        ns = [node(mapping[m], PurePosixPath(modules[m]["file"]).name, "module_group",
                   subtitle=modules[m]["file"], icon="code",
                   source_ids=[m], source_refs=[{"file": modules[m]["file"]}],
                   description=describe_text([m]), details=describe([m])) for m in mids] + external_nodes()
        add(prefix+"_modules", title+" — modules", ns, aggregate(obs, mapping, ns), "modules", cid)
        grouped = defaultdict(list)
        for mid, item in entries[cid]:
            grouped[(mid, item["declaration"].get("function_id"))].append(item)
        ns = []
        for (mid, fid), items in sorted(grouped.items(), key=lambda x: (x[0][0], x[0][1] or "")):
            if fid:
                n = fn_node(fid, entry=True)
            else:
                n = node(sid("U", mid), PurePosixPath(modules[mid]["file"]).name, "entry",
                         subtitle="Include, bootstrap or unresolved declaration",
                         source_ids=[mid], source_refs=[{"file": modules[mid]["file"]}])
            n["source_refs"] = refs(n["source_refs"], [i["declaration"]["source"] for i in items])
            n["details"]["declarations"] = items
            labels = [str(i["declaration"].get("route") or i["declaration"].get("target") or i["declaration"]["kind"]) for i in items]
            n["description"] = (n.get("description") or "") + " Static declarations: " + "; ".join(labels)
            ns.append(n)
        if ns:
            add(prefix+"_entries", title+" — entry declarations", ns, [], "entries", cid)
        inventories[cid] = {"title": title, "modules": len(mids), "entry_declarations": len(entries[cid]),
                            "observation_ids": [o["id"] for o in obs]}
    plan = {"schema_version": "1.0", "project_name": project_name, "evidence_snapshot": snapshot,
            "focal_function_id": focus, "runtime_verified": False, "views": views, "graphs": graphs,
            "omitted_views": [], "component_inventory": inventories, "observations": observations,
            "unassigned_entries": unassigned,
            "coverage": {"components": len(comps), "modules": len(modules), "planned_pages": len(views),
                         "resolved_call_sites": sum(o["kind"] == "calls" for o in observations),
                         "resolved_imports": sum(o["kind"] == "imports" for o in observations),
                         "entry_declarations": sum(map(len, entries.values())),
                         "unassigned_entry_declarations": len(unassigned),
                         "focal_resolved_call_sites": len(focal_obs),
                         "focal_unresolved_call_sites": len(unresolved)}}
    validate_hierarchy(plan, evidence)
    return plan


def validate_hierarchy(plan, evidence):
    validate_plan(plan, evidence)
    views = {v["id"]: v for v in plan["views"]}
    seen = []
    for g in plan["graphs"]:
        pages = [views[i] for i in g["page_ids"]]
        seen.extend(g["page_ids"])
        primary = [n for p in pages if p["hierarchy"]["page_type"] == "primary" for n in p["nodes"]]
        if Counter(n["id"] for n in primary) != Counter(g["node_ids"]):
            raise ValueError("Primary node coverage mismatch")
        if Counter(edge_key(e) for p in pages for e in p["edges"]) != Counter(map(tuple, g["edge_keys"])):
            raise ValueError("Edge coverage mismatch")
        if any(len(p["nodes"]) > MAX_NODES or len(p["edges"]) > MAX_EDGES for p in pages):
            raise ValueError("Page budget exceeded")
        if g["level"] in {"packages", "modules"}:
            observed = [i for n in primary for i in n["details"]["within_node_observation_ids"]]
            observed += [i for p in pages for e in p["edges"] for i in e["details"]["observation_ids"]]
            if Counter(observed) != Counter(plan["component_inventory"][g["component_id"]]["observation_ids"]):
                raise ValueError("Scoped observation coverage mismatch")
    if Counter(seen) != Counter(views.keys()):
        raise ValueError("Page inventory mismatch")
    expected_obs = {f"call:{i}" for i, c in enumerate(evidence["call_sites"]) if c.get("callee_id")}
    mids = {m["id"] for m in evidence["modules"]}
    expected_obs |= {f"import:{i}" for i, r in enumerate(evidence["imports"]) if r.get("target_module") in mids}
    if Counter(o["id"] for o in plan["observations"]) != Counter(expected_obs):
        raise ValueError("Source observation inventory mismatch")
    assigned = []
    owned = []
    for g in plan["graphs"]:
        primary = [n for pid in g["page_ids"] if views[pid]["hierarchy"]["page_type"] == "primary"
                   for n in views[pid]["nodes"]]
        if g["level"] == "modules":
            owned.extend(m for n in primary for m in n["details"].get("module_ids", []))
        if g["level"] == "entries":
            assigned.extend(i["id"] for n in primary for i in n["details"].get("declarations", []))
    if Counter(owned) != Counter(mids):
        raise ValueError("Module page ownership mismatch")
    assigned.extend(i["id"] for i in plan["unassigned_entries"])
    if Counter(assigned) != Counter(f"entry:{i}" for i in range(len(evidence.get("entry_points", [])))):
        raise ValueError("Entry declaration coverage mismatch")
    return True


def select_pages(plan, limit):
    if limit < 0:
        raise ValueError("Render limit must be nonnegative")
    graphs = plan["graphs"]
    focal_component = next((g["component_id"] for g in graphs if g["level"] == "focus"), None)
    # Give the focal component a complete set of representative views before
    # spending most of the image budget on package overviews.
    def priority(g):
        level = g["level"]
        if level in {"project", "focus"}:
            return (0, ("project", "focus").index(level))
        if g["component_id"] == focal_component:
            return (1, ("packages", "modules", "entries").index(level))
        return (2, ("packages", "entries", "modules").index(level))
    ordered = sorted(graphs, key=priority)
    views = {v["id"]: v for v in plan["views"]}
    # Edge-free pages remain fully browsable as inventories; the default
    # image budget is reserved for actual relationships. Explicit --view
    # selection can still render any page, including an inventory.
    ranked = [sorted((pid for pid in g["page_ids"] if views[pid]["edges"]),
                     key=lambda pid: (-len(views[pid]["edges"]), pid))
              for g in ordered]
    chosen = []
    for depth in range(max(map(len, ranked), default=0)):
        for pages in ranked:
            if len(pages) > depth:
                chosen.append(pages[depth])
    return chosen[:limit]


def render_hierarchy(plan, root, *, limit=DEFAULT_RENDER_LIMIT, dpi=144, custom_icons=None, only_views=None):
    from .architecture_renderer import render_architecture
    from .architecture_validator import QualityReport, audit_render_artifacts
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    selected = select_pages(plan, limit) if only_views is None else list(dict.fromkeys(only_views))
    if not set(selected) <= {v["id"] for v in plan["views"]}:
        raise ValueError("Unknown requested page")
    subset = dict(plan, views=[v for v in plan["views"] if v["id"] in selected])
    report = QualityReport(plan["project_name"])
    report.snapshot = plan["evidence_snapshot"]
    if selected:
        render_architecture(subset, root/"rendered", dpi=dpi, custom_icons=custom_icons)
        report.check("render_artifacts", lambda: audit_render_artifacts(report, subset, root/"rendered"))
    quality = report.document()
    quality["hierarchy_coverage"] = plan["coverage"]
    quality["selection"] = {"selected": selected, "planned_pages": len(plan["views"]),
                            "plan_only": not selected}
    if not selected:
        quality["status"] = "plan_only"
    save_json(root/"hierarchy_view_plan.json", plan)
    save_json(root/"hierarchy_quality_report.json", quality)
    write_index(plan, root, quality, selected)
    return quality

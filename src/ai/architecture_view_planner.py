"""CodeMap Stage 11: plan evidence-linked architecture views.

The planner consumes the saved analysis models. It does not re-ingest a
repository, invoke an LLM, execute repository code or infer new runtime edges.
A separate renderer consumes the resulting architecture_view_plan.json.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from .architecture_evidence import read_json

MAX_OVERVIEW_NODES = 24
MAX_OVERVIEW_EDGES = 65
ROLE_GROUPS = {
    "interface": ("interface", "Entry and interface"),
    "presentation": ("interface", "Entry and interface"),
    "application": ("application", "Application logic"),
    "orchestration": ("application", "Application logic"),
    "domain": ("application", "Application logic"),
    "processing": ("application", "Application logic"),
    "persistence": ("data_integration", "Data and integrations"),
    "integration": ("data_integration", "Data and integrations"),
    "utilities": ("support", "Supporting code"),
    "support": ("support", "Supporting code"),
    "packaging": ("packaging", "Packaging and installation"),
    "unknown": ("unclassified", "Other code"),
}
LAYER_ORDER = ["interface", "application", "data_integration", "support", "packaging", "unclassified"]
ARTIFACT_NAMES = {
    "Video source": ("Video input", "video"),
    "Image input": ("Image input", "image"),
    "Image file output": ("Image files", "image"),
    "File input": ("File input", "file"),
    "File output candidate": ("File output", "file"),
    "Display output candidate": ("Display output", "display"),
    "Returned value": ("Returned value", "code"),
    "CSV input": ("CSV input", "file"),
    "Array file input": ("Array file input", "file"),
    "File access (mode unknown)": ("File access", "file"),
}
INTEGRATION_ICONS = {
    "outbound_http_call":"network", "sqlite_connection_candidate":"sqlite",
    "database_connection_candidate":"database_access", "database_engine_configuration":"database_access",
    "cache_client_configuration":"database_access", "database_client_configuration":"database_access",
    "message_client_configuration":"connector", "message_connection_candidate":"connector",
    "cloud_client_configuration":"network",
}
DEPLOYMENT_EDGE_LABELS = {
    "declared_build_recipe":"Builds using",
    "declared_startup_dependency":"Startup dependency",
    "declared_network_membership":"Network membership",
    "service_selector_match_candidate":"Selector match",
    "declared_ingress_backend":"Ingress backend",
}
TECH_CATEGORY_LABELS = {
    "command_line":"Command-line interface", "web_framework":"Web framework",
    "ui_framework":"User interface", "image_video_processing":"Image and video processing",
    "numerical_processing":"Numerical processing", "data_processing":"Data processing",
    "visualization":"Visualization", "serialization":"Serialization", "machine_learning":"Machine learning",
    "llm_orchestration":"LLM orchestration", "llm_client":"LLM clients", "http_client":"HTTP clients",
    "database_access":"Database access", "cache_or_data_access":"Cache or data access",
    "messaging_client":"Messaging clients", "cloud_client":"Cloud clients",
    "observability":"Logging and observability", "unclassified_import":"Other observed imports",
}
NODE_KINDS = {"system","entry","component","module_group","input","output","integration",
              "technology","process","decision","loop","terminal","boundary","resource","network","build_recipe"}


def clean(text, limit=100):
    if not isinstance(text,str):
        return ""
    value=" ".join(text.split())
    return value if len(value)<=limit else value[:limit-1].rstrip()+"…"


def sid(prefix, value):
    return prefix+hashlib.sha256(str(value).encode()).hexdigest()[:16].upper()


def refs(*collections):
    """Retain source locations, deduplicate, and discard non-location text."""
    result={}
    for collection in collections:
        if isinstance(collection,dict):
            collection=[collection]
        for r in collection or []:
            if not isinstance(r,dict) or not isinstance(r.get("file"),str):
                continue
            record={k:r[k] for k in ("file","start_line","end_line","section") if k in r}
            key=(record["file"],record.get("start_line"),record.get("end_line"),record.get("section"))
            result[key]=record
    return sorted(result.values(),key=lambda r:(r["file"],r.get("start_line") or 0,
                                                   r.get("end_line") or 0,r.get("section") or ""))


def node(ident,title,kind,*,subtitle="",description="",icon="component",
         source_refs=None,source_ids=None,status="static_candidate",details=None,technologies=None):
    return {"id":ident,"title":clean(title,55) or "Unnamed item","subtitle":clean(subtitle,64),
            "kind":kind,"icon_key":icon,"description":description or "",
            "source_refs":refs(source_refs),"source_ids":list(dict.fromkeys(source_ids or [])),
            "evidence_status":status,"details":details or {},
            "technology_badges":technologies or []}


def edge(source,target,kind,label,*,source_refs=None,source_ids=None,details=None):
    return {"source":source,"target":target,"kind":kind,"label":clean(label,45),
            "source_refs":refs(source_refs),"source_ids":list(dict.fromkeys(source_ids or [])),
            "details":details or {},"runtime_observed":False}


def group(ident,title,kind,nodes):
    return {"id":ident,"title":title,"kind":kind,"node_ids":list(nodes)}


def make_view(ident,title,kind,nodes,edges,groups,*,purpose,note,direction="LR",detail="overview"):
    policy="overview" if detail=="overview" else "drilldown"
    if len(nodes)>MAX_OVERVIEW_NODES or len(edges)>MAX_OVERVIEW_EDGES:
        policy="drilldown"
    # This is a rendering recommendation, not an instruction to drop evidence.
    return {"id":ident,"title":title,"kind":kind,"purpose":purpose,
            "note":note,"direction":direction,"detail_level":detail,"render_policy":policy,
            "nodes":nodes,"edges":edges,"groups":[g for g in groups if g["node_ids"]],
            "counts":{"nodes":len(nodes),"edges":len(edges),"groups":sum(bool(g["node_ids"]) for g in groups)}}


def check_documents(evidence,upstream):
    if evidence.get("schema_version")!="1.0":
        raise ValueError("Unsupported architecture evidence schema")
    snapshot=evidence.get("snapshot") or {}
    digest=snapshot.get("ingested_file_digest")
    if not digest:
        raise ValueError("Architecture evidence is missing its source snapshot digest")
    for name,doc in upstream:
        if not isinstance(doc,dict) or doc.get("schema_version")!="1.0":
            raise ValueError(f"Unsupported {name} schema")
        if (doc.get("evidence_snapshot") or {}).get("ingested_file_digest")!=digest:
            raise ValueError(f"{name} source snapshot mismatch; rerun the affected stage")
    return snapshot


def validate_plan(plan,evidence):
    files={f["path"]:f for f in evidence.get("files",[])}
    view_ids=set()
    def location_check(loc):
        path=loc.get("file")
        if path not in files or PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
            raise ValueError(f"Unindexed source reference: {path}")
        start=loc.get("start_line")
        end=loc.get("end_line",start)
        if start is not None:
            n=files[path].get("line_count")
            if not isinstance(start,int) or not isinstance(end,int) or not 1<=start<=end or (n is not None and end>n):
                raise ValueError(f"Invalid source range: {path}:{start}-{end}")
    for v in plan["views"]:
        if v["id"] in view_ids:
            raise ValueError("Duplicate view ID")
        view_ids.add(v["id"])
        ids=set()
        for n in v["nodes"]:
            if n["id"] in ids or not re.fullmatch(r"[A-Z][A-Z0-9]*",n["id"]):
                raise ValueError("Invalid or duplicate view node ID")
            ids.add(n["id"])
            if n["kind"] not in NODE_KINDS:
                raise ValueError("Unknown view node kind")
            for r in n["source_refs"]:
                location_check(r)
            for badge in n["technology_badges"]:
                for r in badge.get("source_refs",[]):
                    location_check(r)
        group_ids=set(); seen=set()
        for g in v["groups"]:
            if g["id"] in group_ids:
                raise ValueError("Duplicate group ID")
            group_ids.add(g["id"])
            members=g["node_ids"]
            if len(members)!=len(set(members)) or not set(members)<=ids or set(members)&seen:
                raise ValueError("Invalid or overlapping view boundary")
            seen.update(members)
        for e in v["edges"]:
            if e["source"] not in ids or e["target"] not in ids:
                raise ValueError("View edge references an unknown node")
            for r in e["source_refs"]:
                location_check(r)
        if v["counts"] != {"nodes":len(v["nodes"]),"edges":len(v["edges"]),"groups":len(v["groups"])}:
            raise ValueError("Inconsistent view counts")
    return True


def artifact_style(item):
    title,icon=ARTIFACT_NAMES.get(item["name"],(item["name"],"file"))
    return title,icon


def context_view(name,evidence,profile,component,workflow,dataflow,deployment):
    primary=profile.get("profile",{}).get("primary_system_type") or {}
    classification=primary.get("label") or "Unclassified application"
    central=sid("S",name)
    focus=dataflow.get("focal_function_id")
    fidx={f["id"]:f for f in evidence.get("functions",[])}
    focus_name=(fidx.get(focus) or {}).get("qualified_name")
    nodes=[node(central,name,"system",subtitle=classification,
                icon="application",description=primary.get("reason",""),
                source_refs=refs(primary.get("source_refs"),(fidx.get(focus) or {}).get("source")),
                source_ids=[c["id"] for c in component.get("components",[])],
                status=primary.get("status","insufficient_evidence"),
                details={"primary_system_type":primary,"operation_candidates":profile.get("operation_candidates",[]),
                         "deployment_status":deployment["status"]})]
    edges=[]; entries=[]; inputs=[]; outputs=[]; integrations=[]
    web_entries=[e for e in evidence.get("entry_points",[]) if e.get("kind") in {"django_route","django_url_include","django_wsgi","django_asgi","fastapi_route","fastapi_websocket","flask_route"}]
    if primary.get("status")=="framework_interface_import_candidate" or web_entries:
        ident=sid("E",name+":web-interface")
        loc=refs(primary.get("source_refs"),[e.get("source") for e in web_entries])
        handlers={e["function_id"] for e in web_entries if e.get("function_id")}
        nodes.append(node(ident,"Web/API interface","entry",subtitle=f"{len(handlers)} indexed handler candidates" if web_entries else "Framework interface candidate",
                          description=primary.get("reason",""),icon="application",
                          source_refs=loc,status="framework_interface_import_candidate",
                          details={"entry_declarations":web_entries,"runtime_verified":False}))
        entries.append(ident)
        edges.append(edge(ident,central,"declared_entry","Interface candidate",source_refs=loc))
    for label,kinds,icon in (("Framework commands",{"click_command","typer_command","django_management_command"},"terminal"),
                             ("Background tasks",{"celery_task"},"workflow"),
                             ("Interactive UI modules",{"streamlit_ui_module"},"application")):
        declarations=[e for e in evidence.get("entry_points",[]) if e.get("kind") in kinds]
        if declarations:
            ident=sid("E",name+":"+label)
            loc=refs([e.get("source") for e in declarations])
            nodes.append(node(ident,label,"entry",subtitle=f"{len(declarations)} declarations",
                              description="Static framework declarations; invocation is not observed.",icon=icon,
                              source_refs=loc,details={"entry_declarations":declarations,"runtime_verified":False}))
            entries.append(ident)
            edges.append(edge(ident,central,"declared_entry","Interface candidate",source_refs=loc))
    launches = deployment.get("launch_contexts", [])
    grouped = defaultdict(list)
    for launch in launches:
        decls = launch.get("declarations", [])
        if len(launches) <= 6 or any(d.get("kind") == "package_script" for d in decls):
            continue
        paths = refs([d.get("source_ref") for d in decls])
        parts = PurePosixPath(paths[0]["file"]).parts[:-1] if paths else ()
        categories = {"examples": "Examples", "demos": "Demos", "benchmarks": "Benchmarks",
                      "experiments": "Experiments", "scripts": "Scripts", "tests": "Tests"}
        label = next((categories[k.lower()] for k in parts if k.lower() in categories), "Source entry points")
        grouped[label].append(launch)
    combined = set()
    for label, rows in sorted(grouped.items()):
        if len(rows) < 2:
            continue
        launch_ids = [row["id"] for row in rows]
        combined.update(launch_ids)
        loc = refs([d.get("source_ref") for row in rows for d in row.get("declarations", [])])
        ident = sid("E", "group:" + label)
        nodes.append(node(ident, label, "entry", subtitle=f"{len(rows)} entry points",
                          icon="terminal", source_refs=loc, source_ids=launch_ids,
                          status="source_entry_declaration", details={"launch_contexts": rows}))
        entries.append(ident)
        edges.append(edge(ident, central, "declared_entry", "Entry candidates",
                          source_refs=loc, source_ids=launch_ids))
    for launch in launches:
        if launch["id"] in combined:
            continue
        ident=sid("E",launch["id"])
        declarations=launch.get("declarations",[])
        script=next((d.get("name") for d in declarations if d.get("kind")=="package_script" and d.get("name")),None)
        loc=refs([d.get("source_ref") for d in declarations])
        title="CLI command" if script else "Source entry point"
        nodes.append(node(ident,title,"entry",subtitle=script or launch.get("target") or "",
                          description="Declared source entry point; no running process was observed.",
                          icon="terminal",source_refs=loc,source_ids=[launch["id"]],
                          status="source_entry_declaration",details={"declarations":declarations,
                                "component_ids":launch.get("component_ids",[]),"target":launch.get("target")}))
        entries.append(ident)
        edges.append(edge(ident,central,"declared_entry","Invokes",source_refs=loc,source_ids=[launch["id"]]))
    # Artifacts belong to the focal operation, not necessarily every operation.
    # Preserve this scope rather than claiming system-wide runtime I/O.
    io_groups=defaultdict(list)
    for item in dataflow.get("lineage",{}).get("items",[]):
        if item.get("kind") in {"external_input","external_output"}:
            # Collapse repeated observations of the same named artifact in
            # the context overview; keep all distinct lineage and refs.
            io_groups[(item["kind"],item["name"])].append(item)
    for (kind,artifact),items in sorted(io_groups.items()):
        title,icon=artifact_style(items[0])
        ids=[item["id"] for item in items]
        ident=sid("A",kind+":"+artifact)
        node_kind="input" if kind=="external_input" else "output"
        loc=refs([r for item in items for r in item.get("refs",[])])
        hints=sorted({h for item in items for h in item.get("operation_hints",[])})
        subtitle=", ".join(hints)
        if len(items)>1:
            subtitle=f"{len(items)} source observations · "+subtitle
        nodes.append(node(ident,title,node_kind,subtitle=subtitle,
                          icon=icon,description=f"Source-level {node_kind} candidate for the focal operation.",
                          source_refs=loc,source_ids=ids+([focus] if focus else []),
                          details={"focus":focus_name,"observed_apis":hints,"lineage_item_ids":ids},
                          status="static_io_candidate"))
        if kind=="external_input":
            inputs.append(ident)
            edges.append(edge(ident,central,"io_read_candidate","Input",source_refs=loc,source_ids=ids))
        else:
            outputs.append(ident)
            edges.append(edge(central,ident,"io_write_candidate","Output candidate",source_refs=loc,source_ids=ids))
    # Group source integration sites by exact lexical API, not by a guessed
    # remote host or database name.
    by_api=defaultdict(list)
    for item in deployment.get("source_integration_candidates",[]):
        by_api[(item["kind"],item["api"])].append(item)
    for (kind,api),items in sorted(by_api.items()):
        ident=sid("I",f"{kind}:{api}")
        loc=refs([r for i in items for r in i.get("call_source_refs",[])])
        ids=[i["id"] for i in items]
        nodes.append(node(ident,api,"integration",subtitle="Integration API candidate",
                          icon=INTEGRATION_ICONS.get(kind,"connector"),source_refs=loc,source_ids=ids,
                          status="lexical_api_call_candidate",
                          description="Observed lexical client/API call; remote endpoint and runtime connection are not verified.",
                          details={"kind":kind,"component_ids":sorted({i["component_id"] for i in items if i.get("component_id")})}))
        integrations.append(ident)
        edges.append(edge(central,ident,"integration_call_candidate","Calls API",source_refs=loc,source_ids=ids))
    return make_view("system_context","System context","context",nodes,edges,
                     [group("GENTRY","Entry points","boundary",entries),group("GIN","Input artifacts","boundary",inputs),
                      group("GSYS","Analyzed codebase","system_boundary",[central]),
                      group("GOUT","Output artifacts","boundary",outputs),
                      group("GINT","Integration APIs (candidates)","boundary",integrations)],
                     purpose="Understand the application boundary and source-supported interaction candidates.",
                     note="Entry interfaces are declarations or explicitly labeled candidates; I/O is scoped to the focal operation. "
                          "Client API calls do not establish remote systems. Not a runtime trace.")


def component_node(comp,evidence,profile,component):
    entities={f["id"]:f for f in evidence.get("functions",[])+evidence.get("classes",[])}
    entity_ids=set(comp.get("function_ids",[])+comp.get("class_ids",[]))
    loc=refs([entities[i].get("source") for i in entity_ids if i in entities],
             [{"file":f} for f in comp.get("files",[])])
    techs={t["name"]:t for t in profile.get("technology_stack",[])}
    usage=[u for u in component.get("technology_usage",[]) if u["component_id"]==comp["id"] and u["technology"] in techs]
    badges=[{"name":u["technology"],"icon_key":techs[u["technology"]]["icon_key"],
             "status":"observed_import","source_refs":refs(u.get("source_refs"))} for u in usage]
    badges.sort(key=lambda b:b["name"].casefold())
    patterns=[{"id":p["id"],"name":p.get("name"),"category":p.get("category"),
               "claim":p.get("claim"),"recommendation":p.get("recommendation"),
               "matched_entity_id":p.get("matched_entity_id"),"verified":False,
               "origin":p.get("origin","llm_inference"),"source_refs":p.get("source_refs",[]),
               "metrics":p.get("metrics",{}),"llm_recommendation":p.get("llm_recommendation")}
              for p in evidence.get("pattern_findings",[]) if p.get("matched_entity_id") in entity_ids or comp["id"] in p.get("component_ids",[])]
    role=comp.get("role","unknown")
    return node(sid("C",comp["id"]),comp.get("title","Component"),"component",
                subtitle=comp.get("responsibility",""),icon=comp.get("icon_key","component"),
                source_refs=loc,source_ids=[comp["id"]],
                status="logical_grouping_candidate",
                description=comp.get("responsibility",""),
                details={"role":role,"scope":comp.get("scope"),"files":comp.get("files",[]),
                         "function_ids":comp.get("function_ids",[]),"class_ids":comp.get("class_ids",[]),
                         "function_summaries":comp.get("member_function_summaries",[]),
                         "entry_function_ids":comp.get("entry_function_ids",[]),
                         "entry_declarations":comp.get("entry_declarations",[]),
                         "matched_pattern_hypotheses":patterns,"all_technology_imports":badges,
                         "description_verified":False},
                technologies=badges[:3])


def component_edges(component,owner):
    agg=defaultdict(list)
    for link in component.get("relationships",[]):
        a,b=owner.get(link["source_component_id"]),owner.get(link["target_component_id"])
        if not a or not b or a==b:
            continue
        kind=link["kind"]
        agg[(a,b,kind)].append(link)
    result=[]
    for (a,b,kind),ls in sorted(agg.items()):
        names=list(dict.fromkeys(n for l in ls for n in l.get("call_names",[])))
        loc=refs([r.get("source") for l in ls for r in l.get("call_evidence",[])],
                 [r.get("source") for l in ls for r in l.get("import_evidence",[])])
        count=sum(l.get("call_site_count",0) for l in ls)
        label=(", ".join(names[:2])+(" + more" if len(names)>2 else "")) if names else "Imports"
        result.append(edge(a,b,kind,label,source_refs=loc,
                           source_ids=[x for l in ls for x in (l["source_component_id"],l["target_component_id"])],
                           details={"call_site_count":count,"call_names":names,"underlying_relationships":ls}))
    return result


def application_views(evidence,profile,component):
    comps=component.get("components",[])
    nodes=[component_node(c,evidence,profile,component) for c in comps]
    owner={c["id"]:n["id"] for c,n in zip(comps,nodes)}
    boundaries=defaultdict(list)
    labels={}
    for c,n in zip(comps,nodes):
        role="packaging" if c.get("scope")=="packaging_candidate" else c.get("role","unknown")
        key,label=ROLE_GROUPS.get(role,ROLE_GROUPS["unknown"])
        boundaries[key].append(n["id"]); labels[key]=label
    groups=[group(sid("G",key),labels[key],"logical_layer",boundaries[key])
            for key in LAYER_ORDER if key in boundaries]
    edges=component_edges(component,owner)
    note="Functional group boundaries are logical code organization, not deployment tiers. Arrows represent static call/import candidates."
    detailed=make_view("application_architecture","Application architecture","logical_components",nodes,edges,groups,
                       purpose="Understand component responsibilities, source ownership and dependencies.",
                       note=note)
    if detailed["render_policy"]=="overview":
        return [detailed]
    # Large repositories receive a role-grouped primary overview plus complete
    # component-level drilldown. No component is discarded.
    overview_nodes=[]; overview_owner={}; overview_groups=[]
    comp_by_id={c["id"]:c for c in comps}
    nidx={n["id"]:n for n in nodes}
    for key in LAYER_ORDER:
        members=boundaries.get(key)
        if not members:
            continue
        member_nodes=[nidx[n] for n in members]
        ids=[n["source_ids"][0] for n in member_nodes]
        ident=sid("L",key)
        for cid in ids:
            overview_owner[cid]=ident
        overview_nodes.append(node(ident,labels[key],"module_group",
                                   subtitle=f"{len(ids)} logical components",icon="component",
                                   source_refs=refs([r for n in member_nodes for r in n["source_refs"]]),
                                   source_ids=ids,status="logical_grouping_candidate",
                                   description="Presentation grouping by the existing component roles.",
                                   details={"components":[{"id":i,"title":comp_by_id[i]["title"]} for i in ids]}))
    overview=make_view("application_architecture","Application architecture","logical_components",
                       overview_nodes,component_edges(component,overview_owner),overview_groups,
                       purpose="Understand the major logical responsibility groups in a large repository.",
                       note=note+" Component-level relationships and within-group connections are retained in the drill-down.")
    detailed["id"]="component_detail"
    detailed["title"]="Detailed component architecture"
    detailed["detail_level"]="detail"; detailed["render_policy"]="drilldown"
    return [overview,detailed]


def workflow_view(workflow):
    identity={n["id"]:sid("W",n["id"]) for n in workflow["nodes"]}
    nodes=[]; edges=[]
    for n in workflow["nodes"]:
        role=n.get("role") or ""
        title=n.get("title","Source block")
        description=n.get("description","")
        origin=n.get("label_origin","ast_source")
        kind=n.get("kind","process")
        # The original role and branch edges are AST-derived. Don't promote
        # speculative LLM labels to semantic control-transfer descriptions.
        if role in {"break","continue"}:
            title="Exit current loop" if role=="break" else "Continue loop"
            description=("Break exits the current loop." if role=="break" else
                         "Continue skips the remaining statements of the current iteration.")
            origin="ast_source"
        elif role=="Not expanded":
            title="Unexpanded control path"; kind="boundary"; origin="ast_source"
        elif role=="Implicit completion":
            title="Function completes"; origin="ast_source"
        elif role=="Return None":
            title="Return (no value)"; description="An explicit return without a value."; origin="ast_source"
        if kind not in {"input","process","decision","loop","terminal","boundary"}:
            kind="process"
        # Predicates remain visible; verbose variable lists belong in details.
        subtitle=role if kind in {"decision","loop"} else ""
        nodes.append(node(identity[n["id"]],title,kind,subtitle=subtitle,description=description,
                          icon={"decision":"decision","loop":"workflow","input":"terminal",
                                "terminal":"code","boundary":"code"}.get(kind,"processing"),
                          source_refs=n.get("refs"),source_ids=[n["id"]],status=origin,
                          details={"full_role":role,"original_label":n.get("title"),
                                   "component_ids":n.get("component_ids",[]),"function_ids":n.get("function_ids",[]),
                                   "collapsed_region":n["id"] in workflow.get("collapsed_region_ids",[])}))
    original={n["id"]:n for n in workflow["nodes"]}
    for e in workflow["edges"]:
        a,b=e["source"],e["target"]
        edges.append(edge(identity[a],identity[b],"static_control_transfer",e.get("label",""),
                          source_refs=refs(e.get("refs"),original[a].get("refs")),
                          source_ids=[a,b],details={"original_edge":e}))
    return make_view("workflow_detail","Detailed operation workflow","control_flow",nodes,edges,[],
                     purpose="Inspect actual static branch, loop, and return relationships for one focal function.",
                     note="AST control-flow overview, not a runtime trace. Some complex nested regions are unexpanded. "
                          "Natural-language labels can be model interpretations; exact source anchors are retained.",
                     direction="TB",detail="detail")


def dataflow_view(dataflow):
    original={n["id"]:n for n in dataflow["overview_nodes"]}
    group_index={g["id"]:g for g in dataflow["groups"]}
    items={i["id"]:i for i in dataflow["lineage"]["items"]}
    identity={i:sid("D",i) for i in original}
    all_members=[item_id for g in group_index.values() for item_id in g["item_ids"]]
    item_owner={item_id:gid for gid,g in group_index.items() for item_id in g["item_ids"]}
    if set(group_index)!=set(original) or len(all_members)!=len(item_owner) or not set(item_owner)<=set(items):
        raise ValueError("Invalid data-flow overview membership")
    required=set(dataflow["lineage"].get("connected_item_ids",[])) | {i for i in items if i.startswith("A")}
    if not required<=set(item_owner):
        raise ValueError("Data-flow overview omits active data items")
    edges_by_pair=defaultdict(list)
    for e in dataflow["lineage"]["edges"]:
        a,b=item_owner.get(e["source"]),item_owner.get(e["target"])
        if a and b and a!=b:
            edges_by_pair[a,b].append(e)
    overview_pairs={(e["source"],e["target"]) for e in dataflow["overview_edges"]}
    if overview_pairs!=set(edges_by_pair):
        raise ValueError("Data-flow overview relationships do not match underlying lineage")
    nodes=[]; edges=[]; boundaries=defaultdict(list)
    for gid,n in original.items():
        members=group_index[gid]["item_ids"]
        member_items=[items[m] for m in members]
        kinds={i["kind"] for i in member_items}
        artifact=member_items[0] if len(member_items)==1 and member_items[0]["id"].startswith("A") else None
        title=n["title"]; icon="processing"; subtitle=""
        if artifact:
            title,icon=artifact_style(artifact)
            kind="input" if artifact["kind"]=="external_input" else "output" if artifact["kind"]=="external_output" else "integration"
            subtitle=", ".join(artifact.get("operation_hints",[]))
            status="static_io_candidate"
        else:
            kind="input" if kinds=={"parameter"} else "process"
            icon="terminal" if kind=="input" else "processing"
            status=dataflow["method"]
            # Short labels only; raw variable lists stay in the explanation.
            names = [i["name"] for i in member_items if i["name"] != "self"]
            subtitle = ", ".join(names[:4])
            if len(names) > 4:
                subtitle += f" +{len(names)-4}"
            if not subtitle or subtitle.casefold() == title.casefold():
                subtitle = f"{len(members)} source variable" + ("s" if len(members) != 1 else "")
        ident=identity[gid]
        boundaries[kind].append(ident)
        nodes.append(node(ident,title,kind,subtitle=subtitle,description=n.get("description",""),
                          icon=icon,source_refs=n.get("refs"),source_ids=members,
                          status=status,details={"data_items":[{"id":i["id"],"name":i["name"],"kind":i["kind"],
                                                               "refs":i.get("refs",[]),"operation_hints":i.get("operation_hints",[])}
                                                              for i in member_items],
                                                 "original_group_id":gid}))
    for e in dataflow["overview_edges"]:
        a,b=e["source"],e["target"]
        underlying=edges_by_pair[a,b]
        # The original model must not contain fabricated aggregate relationships.
        if not underlying:
            raise ValueError("Data-flow overview edge lacks underlying lineage relationships")
        edge_kinds={r["kind"] for r in underlying}
        if edge_kinds=={"destination_path"}:
            kind,label="destination_path","Output path"
        else:
            kind="data_dependency"
            # Preserve exact source variable names in details; use a concise
            # label derived from them instead of invented business terminology.
            vnames=list(dict.fromkeys(items[r["source"]]["name"] for r in underlying))
            label=", ".join(vnames[:2])+(" + more" if len(vnames)>2 else "")
        edges.append(edge(identity[a],identity[b],kind,label,source_refs=e.get("refs"),
                          source_ids=list(dict.fromkeys(x for r in underlying for x in (r["source"],r["target"]))),
                          details={"original_label":e.get("label"),"lineage_relationships":underlying}))
    return make_view("data_flow","Data flow","data_lineage",nodes,edges,
                     [group("GIN","Inputs","boundary",boundaries["input"]),
                      group("GTRANS","Data transformations and state","logical_boundary",boundaries["process"]),
                      group("GOUT","Output candidates","boundary",boundaries["output"]),
                      group("GOTHER","Other I/O candidates","boundary",boundaries["integration"])],
                     purpose="Understand how input data relates to intermediate state and possible outputs.",
                     note="Grouped static, flow-insensitive data lineage. Edges are dependencies, not chronological execution. "
                          "Variable membership and API evidence remain available for drill-down.")


def deployment_view(deployment):
    resources=deployment.get("resources",[])
    networks=deployment.get("network_declarations",[])
    recipes=deployment.get("build_recipes",[])
    if not (resources or networks or recipes):
        return None
    nodes=[]; edges=[]; buckets=defaultdict(list); names={}
    total=resources+networks+recipes
    identity={r["id"]:sid("P",r["id"]) for r in total}
    for r in resources:
        ident=identity[r["id"]]
        if r["kind"]=="compose_service":
            category="compose:"+r["configuration_file"]
            label="Compose: "+r["configuration_file"]
            subtitle=r.get("image") or "Service declaration"
            tech=r.get("technology_hint") or {}
            icon=tech.get("icon_key") or "container"
            technologies=[{"name":tech["name"],"icon_key":tech["icon_key"],"status":tech["status"],
                           "source_refs":refs(r.get("source_ref"))}] if tech else []
        else:
            category="kube:"+str(r.get("namespace") or "(unspecified)")
            label="Kubernetes namespace: "+str(r.get("namespace") or "not specified")
            subtitle=r.get("resource_kind","Resource")
            icon="kubernetes"
            technologies=[]
            for c in r.get("containers",[]):
                t=c.get("technology_hint")
                if t and t["name"] not in {b["name"] for b in technologies}:
                    technologies.append({"name":t["name"],"icon_key":t["icon_key"],"status":t["status"],
                                         "source_refs":refs(c.get("source_ref"))})
        buckets[category].append(ident); names[category]=label
        nodes.append(node(ident,r["name"],"resource",subtitle=subtitle,
                          description="Configuration resource declaration, not observed live infrastructure.",
                          icon=icon,source_refs=r.get("source_ref"),source_ids=[r["id"]],
                          status="configuration_declaration",details=r,technologies=technologies[:3]))
    for r in networks+recipes:
        ident=identity[r["id"]]
        is_network=r["kind"]=="compose_network"
        key="networks" if is_network else "recipes"
        buckets[key].append(ident); names[key]="Declared networks" if is_network else "Container build recipes"
        nodes.append(node(ident,r["name"],"network" if is_network else "build_recipe",
                          subtitle="Network declaration" if is_network else "Build configuration",
                          icon="network" if is_network else "docker",source_refs=r.get("source_ref"),source_ids=[r["id"]],
                          status="configuration_declaration",details=r))
    for r in deployment.get("relationships",[]):
        a,b=r["source"],r["target"]
        if a not in identity or b not in identity:
            raise ValueError("Deployment relationship references unknown configuration resource")
        kind=r["kind"]
        edges.append(edge(identity[a],identity[b],kind,DEPLOYMENT_EDGE_LABELS.get(kind,kind.replace("_"," ")),
                          source_refs=refs(r.get("source_ref"),r.get("target_source_ref")),
                          source_ids=[a,b],details=r))
    has_resources=bool(resources or networks)
    return make_view("deployment_architecture" if has_resources else "container_build",
                     "Declared deployment architecture" if has_resources else "Container build configuration",
                     "deployment" if has_resources else "container_build",nodes,edges,
                     [group(sid("G",k),names[k],"configuration_boundary",v) for k,v in sorted(buckets.items())],
                     purpose="Inspect explicit infrastructure declarations and configuration relationships.",
                     note="Static configuration only. No live deployment, network exposure, or logical-component-to-container mapping is asserted.")


def technology_view(profile):
    techs=profile.get("technology_stack",[])
    if not techs:
        return None
    nodes=[]; categories=defaultdict(list)
    for t in techs:
        ident=sid("T",t["name"])
        category=t.get("category","unclassified_import")
        categories[category].append(ident)
        nodes.append(node(ident,t["name"],"technology",
                          subtitle="Observed import",icon=t.get("icon_key","python-package"),
                          description="Imported technology or library candidate; installed version and execution are not verified.",
                          source_refs=t.get("source_refs"),source_ids=t.get("import_roots",[]),
                          status="observed_import",details=t))
    return make_view("technology_stack","Technology stack","inventory",nodes,[],
                     [group(sid("G",k),TECH_CATEGORY_LABELS.get(k,k.replace("_"," ").capitalize()),"category",v)
                      for k,v in sorted(categories.items())],
                     purpose="Browse observed libraries and frameworks by capability.",
                     note="The stack is import-derived, not a verified installed dependency list.",direction="LR")


def write_plan(document,out):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    path=out/"architecture_view_plan.json"
    temp=path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(document,indent=2,ensure_ascii=False),encoding="utf-8")
    temp.replace(path)
    lines=[f"# {document['project_name']} — architecture view plan","",
           "Static evidence-based architecture documentation. Not a runtime trace.",""]
    for v in document["views"]:
        lines += [f"## {v['title']}","",v["purpose"],"",v["note"],"",
                  f"Nodes: {v['counts']['nodes']} · Relationships: {v['counts']['edges']} · Render policy: {v['render_policy']}",""]
        for n in v["nodes"]:
            lines += [f"### {n['title']}","",n["description"] or n["subtitle"],"",
                      f"Evidence: {n['evidence_status']}",""]
            if n["technology_badges"]:
                lines+=["Observed technologies: "+", ".join(t["name"] for t in n["technology_badges"]),""]
            for r in n["source_refs"]:
                location=r["file"]
                if r.get("start_line"):
                    location+=":"+str(r["start_line"])
                    if r.get("end_line")!=r["start_line"] and r.get("end_line"):
                        location+="–"+str(r["end_line"])
                if r.get("section"):
                    location+=" ("+r["section"]+")"
                lines.append("- "+location)
            lines.append("")
        names={n["id"]:n["title"] for n in v["nodes"]}
        if v["edges"]:
            lines+=["### Relationships",""]
            for e in v["edges"]:
                lines.append(f"- {names[e['source']]} → {names[e['target']]}: {e['label'] or e['kind']}")
            lines.append("")
    if document["omitted_views"]:
        lines+=["## Views not generated",""]
        lines += [f"- {v['view']}: {v['reason']}" for v in document["omitted_views"]]
    (out/"architecture_view_plan.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    return path


def build_architecture_view_plan(evidence,profile,component,workflow,dataflow,deployment,*,project_name,output_dir=None):
    snapshot=check_documents(evidence,[("system profile",profile),("component model",component),
                                       ("workflow model",workflow),("data-flow model",dataflow),
                                       ("deployment model",deployment)])
    if not component.get("grouping",{}).get("complete_module_ownership"):
        raise ValueError("Incomplete component module ownership")
    all_modules=[m for c in component.get("components",[]) for m in c.get("module_ids",[])]
    expected_modules={m["id"] for m in evidence.get("modules",[])}
    if len(all_modules)!=len(set(all_modules)) or set(all_modules)!=expected_modules:
        raise ValueError("Component ownership does not match indexed modules")
    if workflow.get("mode")!="static_control_flow":
        raise ValueError("Expected the AST-derived workflow model")
    if workflow.get("focal_function_id")!=dataflow.get("focal_function_id"):
        raise ValueError("Workflow and data-flow focal functions differ")
    project_name=clean(project_name,80) or "Analyzed project"
    views=[]; omitted=[]
    ctx=context_view(project_name,evidence,profile,component,workflow,dataflow,deployment)
    if len(ctx["nodes"])>1:
        views.append(ctx)
    else:
        omitted.append({"view":"System context","reason":"No indexed entry points, focal I/O or recognized integration calls; a single-box context adds no information."})
    from .focus_maps import module_map, operation_map, reentry_map
    modules = module_map(evidence, workflow.get("focal_function_id"))
    paths = operation_map(evidence, workflow)
    architecture = application_views(evidence,profile,component)
    primary = architecture[0]
    # Keep the complete repository map, but avoid opening with a nearly
    # disconnected inventory or a two-role roll-up for a large project.
    sparse = len(primary["edges"]) * 2 < len(primary["nodes"])
    collapsed = len(architecture) > 1 and len(primary["nodes"]) <= 3
    from .package_roles import package_view
    package = package_view(evidence, workflow.get("focal_function_id"))
    if package:
        primary["id"] = "repository_overview"
        primary["title"] = "Repository component overview"
        package["id"] = "application_architecture"
        views.append(package)
    if modules:
        if not package and len(component.get("components", [])) >= 8 and (sparse or collapsed):
            primary["id"] = "repository_overview"
            primary["title"] = "Repository component overview"
            modules["id"] = "application_architecture"
            modules["title"] = "Application architecture · selected module"
        views.append(modules)
    if paths:
        views.append(paths)
    reentry = reentry_map(evidence, workflow)
    if reentry:
        views.append(reentry)
    views.extend(architecture)
    views.append(dataflow_view(dataflow))
    views.append(workflow_view(workflow))
    dv=deployment_view(deployment)
    if dv:
        views.append(dv)
    else:
        omitted.append({"view":"Deployment architecture",
                        "reason":"No supported deployment declarations were identified in the ingested snapshot. Actual deployment is not established."})
    tv=technology_view(profile)
    if tv:
        views.append(tv)
    else:
        omitted.append({"view":"Technology stack","reason":"No indexed technology imports."})
    doc={"schema_version":"1.0","evidence_snapshot":snapshot,"project_name":project_name,
         "system_type":profile.get("profile",{}).get("primary_system_type"),
         "focal_function_id":workflow.get("focal_function_id"),
         "deployment_status":deployment.get("status"),"runtime_verified":False,
         "views":views,"omitted_views":omitted,
         "analysis_notes":{"architecture_pattern_hypotheses":profile.get("architecture_style_hints",[]),
                           "unmatched_pattern_hypotheses":[p for p in evidence.get("pattern_findings",[])
                                                         if not p.get("matched_entity_id") and not p.get("component_ids")],
                           "deployment_warnings":deployment.get("warnings",[])},
         "coverage":{"planned_views":len(views),"overview_views":sum(v["render_policy"]=="overview" for v in views),
                     "drilldown_views":sum(v["render_policy"]=="drilldown" for v in views),
                     "omitted_views":len(omitted),"logical_components":len(component.get("components",[]))},
         "limitations":["View planning is deterministic and adds no runtime topology. Prior semantic descriptions remain interpretations.",
                        "Boundaries describe logical presentation groups or explicit manifest declarations, not verified physical boundaries.",
                        "Data-flow source artifacts are scoped to the selected focal function, not all repository operations.",
                        "The view plan is not a rendered diagram. Icon keys are preferences for a separate renderer; no external image URLs are embedded."]}
    validate_plan(doc,evidence)
    if output_dir is not None:
        print("  View plan saved →",write_plan(doc,output_dir))
    print("  Project:",project_name)
    print("  Deployment status:",doc["deployment_status"])
    for v in views:
        count=v["counts"]
        print(f"  [{v['render_policy']}] {v['title']}: {count['nodes']} nodes, {count['edges']} edges")
    for v in omitted:
        print(f"  [omitted] {v['view']}: {v['reason']}")
    return doc


def load_required(root,name,offline_alternative=None):
    path=root/name
    if not path.is_file() and offline_alternative:
        path=root/offline_alternative
    if not path.is_file():
        raise FileNotFoundError(f"Missing stage artifact: {root/name}. Run its modelling stage first.")
    return read_json(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir",required=True,type=Path)
    parser.add_argument("--name",help="Display name (defaults to the run directory name)")
    args=parser.parse_args()
    root=args.run_dir/"codemap"
    evidence=load_required(root,"architecture_evidence.json")
    profile=load_required(root,"system_profile.json")
    component=load_required(root,"component_model.json")
    workflow=load_required(root,"workflow_model.json","workflow_model_offline.json")
    dataflow=load_required(root,"dataflow_model.json","dataflow_model_offline.json")
    deployment=load_required(root,"deployment_model.json")
    build_architecture_view_plan(evidence,profile,component,workflow,dataflow,deployment,
                                project_name=args.name or args.run_dir.name,output_dir=root)


if __name__=="__main__":
    main()

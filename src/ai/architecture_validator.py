"""CodeMap Stage 13 — static evidence and rendered-artifact quality gate.

Cross-checks saved analysis documents, independently audits core relationships,
rebuilds the deterministic view plan, and verifies SVG graph topology, labels,
local images and PNG integrity. No LLM, network requests or repository execution.
Passing this gate does not establish semantic truth or runtime behavior.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict, deque
from contextlib import redirect_stdout
import hashlib
import io
import json
import math
from pathlib import Path, PurePosixPath
import re
import xml.etree.ElementTree as ET

from PIL import Image

from .architecture_evidence import read_json
from .architecture_view_planner import (
    build_architecture_view_plan, validate_plan, load_required, check_documents,
)
from .system_profiler import technology_profile, classify_system
from .architecture_renderer import (
    SVG_NS, XLINK_NS, MAX_RENDER_NODES, MAX_RENDER_EDGES, MAX_RASTER_DIM,
    MAX_RASTER_PIXELS, display_edge_label, wrap_lines, verify_png,
)

MAX_SVG_BYTES = 30_000_000
MAX_EMBEDDED_ICON_BYTES = 2_000_000


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def ref_key(ref):
    if not isinstance(ref,dict):
        return None
    return (ref.get("file"),ref.get("start_line"),ref.get("end_line",ref.get("start_line")),ref.get("section"))


def sha256_file(path):
    digest=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


class QualityReport:
    def __init__(self,project_name="Analyzed project"):
        self.project_name=project_name
        self.issues=[]
        self.checks=[]
        self.metrics={}
        self.artifacts=[]
        self.snapshot={}
        self.render_checked=False

    def add(self,severity,stage,code,message,view=None):
        record={"severity":severity,"stage":stage,"code":code,"message":str(message)}
        if view is not None:
            record["view_id"]=view
        self.issues.append(record)

    def require(self,condition,stage,code,message,view=None):
        if not condition:
            self.add("error",stage,code,message,view)
        return bool(condition)

    def warn(self,stage,code,message,view=None):
        self.add("warning",stage,code,message,view)

    def check(self,name,callback):
        start=len(self.issues)
        try:
            callback()
        except (ValueError,KeyError,TypeError,AttributeError,IndexError,OSError,ET.ParseError,Image.DecompressionBombError) as e:
            self.add("error",name,"invalid_or_unreadable_model",f"{type(e).__name__}: {str(e)[:350]}")
        new=self.issues[start:]
        self.checks.append({"check":name,"status":"failed" if any(i["severity"]=="error" for i in new)
                            else "warning" if any(i["severity"]=="warning" for i in new) else "passed",
                            "issue_count":len(new)})

    def document(self):
        totals=Counter(i["severity"] for i in self.issues)
        status="failed" if totals["error"] else "passed_with_warnings" if totals["warning"] else "passed"
        return {"schema_version":"1.0","project_name":self.project_name,"status":status,
                "evidence_snapshot":self.snapshot,"runtime_verified":False,"semantic_claims_verified":False,
                "render_artifacts_checked":self.render_checked,
                "summary":{"errors":totals["error"],"warnings":totals["warning"],
                           "checks":len(self.checks),"passed_checks":sum(c["status"]=="passed" for c in self.checks)},
                "checks":self.checks,"metrics":self.metrics,"issues":self.issues,
                "verified_artifacts":self.artifacts,
                "limitations":[
                    "Validation is relative to the saved source evidence and analysis models, not an execution trace.",
                    "No repository is re-ingested; snapshot equality checks consistency between documents, not the current remote commit.",
                    "Natural-language summaries, component roles, semantic groups, pattern findings, and security recommendations are not independently proven.",
                    "Workflow and lineage are checked structurally against their saved evidence; Python AST and runtime behavior are not reconstructed by this gate.",
                    "Deployment declarations are checked against indexed filenames and supported relationship types; actual infrastructure and manifest interpretation are not independently verified.",
                    "PNG dimensions, decoding and manifest consistency are checked. Pixel equivalence to SVG and aesthetic quality are not proven.",
                    "SVG graph identities, visible node titles, visible edge labels, endpoints, boundaries and embedded icons are checked; full semantic correctness is not established.",
                ]}


def valid_ref(ref,files):
    if not isinstance(ref,dict):
        return False
    name=ref.get("file")
    if not isinstance(name,str) or name not in files:
        return False
    p=PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts:
        return False
    start=ref.get("start_line"); end=ref.get("end_line",start)
    if start is None:
        return end is None
    n=files[name].get("line_count")
    return (type(start) is int and type(end) is int and 1<=start<=end
            and (n is None or end<=n))


def check_refs(report,stage,refs,files,subject,required=False):
    if required and not refs:
        report.add("error",stage,"missing_reference",f"{subject} has no source location")
        return
    for r in refs:
        if not valid_ref(r,files):
            report.add("error",stage,"invalid_reference",f"{subject} has an invalid source location: {ref_key(r)}")


def index_unique(report,stage,records,key,description):
    values={}
    for item in records:
        ident=item.get(key)
        if not isinstance(ident,str) or not ident or ident in values:
            report.add("error",stage,"duplicate_or_missing_id",f"Invalid or duplicate {description}: {ident!r}")
        else:
            values[ident]=item
    return values


def audit_evidence(report,evidence):
    stage="source_evidence"
    files=index_unique(report,stage,evidence.get("files",[]),"path","file")
    mods=index_unique(report,stage,evidence.get("modules",[]),"id","module")
    funcs=index_unique(report,stage,evidence.get("functions",[]),"id","function")
    classes=index_unique(report,stage,evidence.get("classes",[]),"id","class")
    inventory_digest=hashlib.sha256()
    for path,record in sorted(files.items()):
        sha=record.get("sha256")
        report.require(sha is None or (isinstance(sha,str) and re.fullmatch(r"[0-9a-f]{64}",sha) is not None),stage,"invalid_file_hash",f"Invalid stored content hash: {path}")
        inventory_digest.update((path+"\0"+str(sha)+"\n").encode("utf-8"))
        p=PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts:
            report.add("error",stage,"unsafe_source_path",f"Unsafe indexed path: {path}")
        n=record.get("line_count")
        if n is not None and (type(n) is not int or n<0):
            report.add("error",stage,"invalid_line_count",f"Invalid line count: {path}")
    report.require(inventory_digest.hexdigest()==(evidence.get("snapshot") or {}).get("ingested_file_digest"),stage,"inventory_digest_mismatch","Stored file inventory does not match its snapshot digest")
    for m in mods.values():
        report.require(m.get("file") in files,stage,"unknown_module_file",f"Unknown source file for module {m['id']}")
        for fid in m.get("function_ids",[]):
            report.require(fid in funcs and funcs[fid].get("module")==m["id"],stage,"module_function_mismatch",
                           f"Module {m['id']} refers to an unknown or differently owned function")
        for cid in m.get("class_ids",[]):
            report.require(cid in classes and classes[cid].get("module")==m["id"],stage,"module_class_mismatch",
                           f"Module {m['id']} refers to an unknown or differently owned class")
    for record in list(funcs.values())+list(classes.values()):
        check_refs(report,stage,[record.get("source")],files,record["id"],required=True)
        report.require(record.get("module") in mods,stage,"unknown_entity_module",f"Unknown owner for {record['id']}")
    for i in evidence.get("imports",[]):
        check_refs(report,stage,[i.get("source")],files,"Import",required=True)
        report.require(i.get("module") in mods,stage,"unknown_import_module","Import has no indexed caller module")
        if i.get("kind")=="internal_static_candidate":
            report.require(i.get("target_module") in mods,stage,"unknown_import_target","Internal import target is not indexed")
    for c in evidence.get("call_sites",[]):
        check_refs(report,stage,[c.get("source")],files,"Call site",required=True)
        report.require(c.get("caller_id") in funcs,stage,"unknown_caller","Call site has no indexed caller")
        if c.get("status")=="resolved_static_candidate":
            report.require(c.get("callee_id") in funcs,stage,"unknown_resolved_callee","Resolved call has no indexed callee")
    for e in evidence.get("entry_points",[]):
        check_refs(report,stage,[e.get("source")],files,"Entry declaration",required=True)
        if e.get("function_id"):
            report.require(e["function_id"] in funcs,stage,"unknown_entry_function","Entry point references an unknown function")
    if "entry_point_coverage" in evidence:
        from .framework_entries import validate_framework_entries
        try:
            checked=validate_framework_entries(evidence)
            report.metrics["framework_entry_points"]={**evidence["entry_point_coverage"],**checked}
        except ValueError as exc:
            report.add("error",stage,"framework_entry_integrity",str(exc))
    n_calls=len(evidence.get("call_sites",[]))
    resolved=sum(c.get("status")=="resolved_static_candidate" for c in evidence.get("call_sites",[]))
    report.metrics["source_evidence"]={"indexed_files":len(files),"modules":len(mods),"functions":len(funcs),
                                        "classes":len(classes),"lexical_calls":n_calls,"resolved_internal_calls":resolved,
                                        "other_or_unresolved_calls":n_calls-resolved}


def audit_profile(report,evidence,profile):
    stage="system_profile"
    expected=technology_profile(evidence)
    report.require(canonical(profile.get("technology_stack",[]))==canonical(expected),stage,"technology_drift",
                   "Technology stack does not match indexed source imports")
    primary,candidates=classify_system(evidence,expected)
    actual=profile.get("profile",{})
    report.require(actual.get("primary_system_type")==primary and actual.get("system_type_candidates")==candidates,
                   stage,"classification_drift","System classification differs from deterministic evidence rules")
    if "entry_point_coverage" in evidence:
        report.require(profile.get("entry_points")==evidence.get("entry_points") and profile.get("entry_point_coverage")==evidence["entry_point_coverage"],stage,"entry_inventory_drift","Profile entry declarations differ from source evidence")
    report.require((profile.get("runtime_and_deployment") or {}).get("status")=="not_established",
                   stage,"runtime_claim","Import-based system profile should not establish runtime deployment")
    report.metrics["system_profile"]={"observed_technologies":len(expected),
                                       "system_type":primary.get("label")}


def audit_components(report,evidence,profile,component):
    stage="component_model"
    comps=index_unique(report,stage,component.get("components",[]),"id","component")
    mods={m["id"]:m for m in evidence.get("modules",[])}
    funcs={f["id"]:f for f in evidence.get("functions",[])}
    classes={c["id"]:c for c in evidence.get("classes",[])}
    owner={}
    from .component_model import reachable_functions
    roots,reached=reachable_functions(evidence,funcs)
    for c in comps.values():
        member=c.get("module_ids",[])
        for mid in member:
            report.require(mid in mods and mid not in owner,stage,"module_ownership","Unknown or multiply owned module: "+mid)
            owner[mid]=c["id"]
        expected_fn={fid for mid in member if mid in mods for fid in mods[mid].get("function_ids",[]) if fid in funcs}
        expected_cls={cid for mid in member if mid in mods for cid in mods[mid].get("class_ids",[]) if cid in classes}
        report.require(set(c.get("function_ids",[]))==expected_fn,stage,"function_ownership",
                       f"Function ownership mismatch for {c['id']}")
        report.require(set(c.get("class_ids",[]))==expected_cls,stage,"class_ownership",
                       f"Class ownership mismatch for {c['id']}")
        if "entry_point_coverage" in evidence:
            report.require(set(c.get("entry_function_ids",[]))==expected_fn & roots and
                           set(c.get("reachable_function_ids",[]))==expected_fn & reached,stage,
                           "entry_reachability_drift",f"Entry reachability differs for {c['id']}")
            expected_entries=[e for mid in member for e in evidence.get("entry_points",[]) if e.get("declaring_module")==mid]
            report.require(c.get("entry_declarations",[])==expected_entries,stage,
                           "entry_declaration_ownership",f"Entry declarations differ for {c['id']}")
        report.require(set(c.get("files",[]))=={mods[m]["file"] for m in member if m in mods},stage,"file_ownership",
                       f"File ownership mismatch for {c['id']}")
    report.require(set(owner)==set(mods) and component.get("grouping",{}).get("complete_module_ownership") is True,
                   stage,"incomplete_module_ownership","Not all indexed modules have exactly one owner")

    # Independently derive cross-component call and import evidence multisets.
    expected_calls=defaultdict(Counter); expected_imports=defaultdict(Counter)
    for call in evidence.get("call_sites",[]):
        a=funcs.get(call.get("caller_id")); b=funcs.get(call.get("callee_id"))
        if call.get("status")!="resolved_static_candidate" or not a or not b:
            continue
        x,y=owner.get(a["module"]),owner.get(b["module"])
        if x and y and x!=y:
            expected_calls[x,y][(a["id"],b["id"],b.get("qualified_name"),ref_key(call.get("source")))]+=1
    for imp in evidence.get("imports",[]):
        x,y=owner.get(imp.get("module")),owner.get(imp.get("target_module"))
        if imp.get("kind")=="internal_static_candidate" and x and y and x!=y:
            expected_imports[x,y][(imp.get("binding"),imp.get("import_module"),ref_key(imp.get("source")))]+=1
    expected=set(expected_calls)|set(expected_imports)
    actual={}
    for link in component.get("relationships",[]):
        pair=(link.get("source_component_id"),link.get("target_component_id"))
        report.require(pair not in actual,stage,"duplicate_relationship",f"Duplicate logical relationship {pair}")
        actual[pair]=link
        cs=Counter((r.get("caller_id"),r.get("callee_id"),r.get("callee_name"),ref_key(r.get("source")))
                   for r in link.get("call_evidence",[]))
        ims=Counter((r.get("binding"),r.get("module"),ref_key(r.get("source")))
                    for r in link.get("import_evidence",[]))
        report.require(pair in expected and cs==expected_calls.get(pair,Counter()) and ims==expected_imports.get(pair,Counter()),
                       stage,"unsupported_component_relationship",f"Logical relationship {pair} differs from source call/import evidence")
        expected_kind="static_call_candidate" if cs else "static_import_candidate"
        report.require(link.get("kind")==expected_kind and link.get("call_site_count")==sum(cs.values()),
                       stage,"relationship_metadata_mismatch",f"Incorrect relationship classification/count for {pair}")
        report.require(set(link.get("call_names",[]))=={r[2] for r in cs if r[2]},stage,"call_name_mismatch",
                       f"Call labels differ from indexed callees for {pair}")
        report.require(link.get("runtime_observed") is False,stage,"runtime_claim","Logical links are not observed runtime calls")
    report.require(set(actual)==expected,stage,"relationship_coverage","Component graph omits or adds logical relationships")

    tech_roots={r:t["name"] for t in profile.get("technology_stack",[]) for r in t.get("import_roots",[])}
    expected_usage=defaultdict(Counter)
    for imp in evidence.get("imports",[]):
        if imp.get("kind")=="internal_static_candidate":
            continue
        tech=tech_roots.get(str(imp.get("import_module") or "").split(".")[0])
        cid=owner.get(imp.get("module"))
        if tech and cid and imp.get("source"):
            expected_usage[cid,tech][ref_key(imp["source"])]+=1
    actual_usage={}
    for u in component.get("technology_usage",[]):
        key=(u.get("component_id"),u.get("technology"))
        report.require(key not in actual_usage,stage,"duplicate_technology_usage","Duplicate component technology usage")
        actual_usage[key]=Counter(ref_key(r) for r in u.get("source_refs",[]))
        report.require(u.get("kind")=="observed_import" and u.get("runtime_observed") is False,stage,"technology_claim",
                       "Component technology usage must describe observed imports, not running services")
    report.require(actual_usage==dict(expected_usage),stage,"technology_usage_drift",
                   "Component technology usage differs from source import evidence")
    report.metrics["component_model"]={"indexed_modules":len(mods),"owned_modules":len(set(owner)&set(mods)),
                                        "logical_components":len(comps),"expected_relationships":len(expected),
                                        "actual_relationships":len(actual),"matched_relationship_pairs":len(set(actual)&expected),
                                        "technology_import_relationships":len(actual_usage)}


def audit_workflow(report,evidence,workflow):
    stage="workflow_model"
    files={f["path"]:f for f in evidence.get("files",[])}
    funcs={f["id"]:f for f in evidence.get("functions",[])}
    focus=funcs.get(workflow.get("focal_function_id"))
    report.require(workflow.get("mode")=="static_control_flow" and focus is not None,stage,"invalid_focus",
                   "Workflow must represent AST-derived control flow of an indexed function")
    nodes=index_unique(report,stage,workflow.get("nodes",[]),"id","workflow node")
    entry=workflow.get("entry_node_id")
    report.require(entry in nodes,stage,"missing_entry","Workflow entry does not reference a node")
    outgoing=defaultdict(list)
    for e in workflow.get("edges",[]):
        a,b=e.get("source"),e.get("target")
        if report.require(a in nodes and b in nodes,stage,"unknown_edge_endpoint","Workflow edge has an unknown endpoint"):
            outgoing[a].append(e)
        check_refs(report,stage,e.get("refs",[]),files,"Workflow edge")
    for node in nodes.values():
        loc=node.get("refs",[])
        check_refs(report,stage,loc,files,f"Workflow node {node['id']}",required=True)
        if focus:
            anchor=focus["source"]
            for r in loc:
                if valid_ref(r,files):
                    report.require(r.get("file")==anchor["file"] and
                                   anchor["start_line"]<=r.get("start_line",0)<=r.get("end_line",0)<=anchor["end_line"],
                                   stage,"workflow_anchor_outside_focus",f"Workflow node {node['id']} is outside the selected function")
        labels=Counter(e.get("label","") for e in outgoing[node["id"]])
        if node.get("kind")=="terminal":
            report.require(not labels,stage,"terminal_successor","Terminal workflow node has an outgoing edge")
        elif node.get("kind")=="decision":
            report.require(labels==Counter({"condition true":1,"condition false":1}),stage,"invalid_branch",
                           "Decision node does not retain both AST branch outcomes")
        elif node.get("kind")=="loop":
            acceptable=(Counter({"condition true":1,"condition false":1}),Counter({"next item":1,"iterable exhausted":1}))
            report.require(labels in acceptable,stage,"invalid_loop_branch","Loop node lacks its loop/completion branches")
        elif node.get("role") in {"break","continue"}:
            report.require(labels==Counter({node["role"]:1}),stage,"invalid_control_transfer","Break/continue edge does not match its source role")
    reached=set(); queue=deque([entry] if entry in nodes else [])
    while queue:
        current=queue.popleft()
        if current in reached:
            continue
        reached.add(current)
        queue.extend(e["target"] for e in outgoing[current])
    report.require(reached==set(nodes),stage,"unreachable_workflow_nodes","Workflow contains nodes disconnected from the focal entry")
    report.require(set(workflow.get("collapsed_region_ids",[]))<=set(nodes),stage,"unknown_collapsed_region","Unknown opaque region ID")
    if workflow.get("collapsed_region_ids"):
        report.warn(stage,"unexpanded_control_regions",
                    f"{len(workflow['collapsed_region_ids'])} nested or complex control regions are intentionally not expanded")
    report.metrics["workflow_model"]={"nodes":len(nodes),"edges":len(workflow.get("edges",[])),
                                      "reachable_nodes":len(reached),"unexpanded_regions":len(workflow.get("collapsed_region_ids",[]))}


def audit_dataflow(report,evidence,workflow,dataflow):
    stage="dataflow_model"
    files={f["path"]:f for f in evidence.get("files",[])}
    wf_ids={n["id"] for n in workflow.get("nodes",[])}
    report.require(workflow.get("focal_function_id")==dataflow.get("focal_function_id"),
                   stage,"focus_mismatch","Data flow and workflow use different focal functions")
    lineage=dataflow["lineage"]
    items=index_unique(report,stage,lineage.get("items",[]),"id","data item")
    links=lineage.get("edges",[])
    connected=set(); linked_evidence=0; total_evidence=0
    for i in items.values():
        check_refs(report,stage,i.get("refs",[]),files,f"Data item {i['id']}")
    for link in links:
        a,b=link.get("source"),link.get("target")
        report.require(a in items and b in items and a!=b,stage,"invalid_lineage_edge","Lineage edge has unknown/self endpoint")
        connected.update([a,b])
        evidence_refs=link.get("evidence",[])
        check_refs(report,stage,evidence_refs,files,f"Lineage {a} → {b}",required=True)
        for r in evidence_refs:
            ids=set(r.get("workflow_node_ids",[]))
            report.require(ids<=wf_ids,stage,"unknown_workflow_anchor","Data relationship links to a nonexistent workflow node")
            total_evidence+=1; linked_evidence+=bool(ids)
    report.require(set(lineage.get("connected_item_ids",[]))==connected and
                   set(lineage.get("isolated_item_ids",[]))==set(items)-connected,
                   stage,"lineage_coverage_mismatch","Connected and isolated data IDs do not match actual lineage")
    groups=index_unique(report,stage,dataflow.get("groups",[]),"id","data group")
    overview_nodes=index_unique(report,stage,dataflow.get("overview_nodes",[]),"id","data overview node")
    membership={}
    for gid,g in groups.items():
        for item in g.get("item_ids",[]):
            report.require(item in items and item not in membership,stage,"invalid_data_membership","Unknown or duplicate data group member")
            membership[item]=gid
    required=connected|{i for i in items if items[i].get("kind","").startswith("external_")}
    report.require(required<=set(membership) and set(groups)==set(overview_nodes),
                   stage,"missing_data_members","Grouped data overview does not cover connected data and I/O artifacts")
    expected={(membership[l["source"]],membership[l["target"]]) for l in links
              if l["source"] in membership and l["target"] in membership and membership[l["source"]]!=membership[l["target"]]}
    actual=Counter((e.get("source"),e.get("target")) for e in dataflow.get("overview_edges",[]))
    report.require(set(actual)==expected and all(c==1 for c in actual.values()),stage,"dataflow_projection_drift",
                   "Data overview adds, duplicates or omits relationships compared to detailed lineage")
    if dataflow.get("method")=="deterministic_fallback":
        report.warn(stage,"semantic_grouping_fallback","Data grouping is deterministic or fell back; inspect the descriptive quality")
    report.metrics["dataflow_model"]={"data_items":len(items),"detailed_relationships":len(links),
                                      "grouped_nodes":len(groups),"overview_relationships":len(actual),
                                      "expected_overview_relationships":len(expected),
                                      "source_anchors":total_evidence,"anchors_linked_to_workflow":linked_evidence}


def audit_deployment(report,evidence,deployment):
    stage="deployment_model"
    files={f["path"]:f for f in evidence.get("files",[])}
    resources=index_unique(report,stage,deployment.get("resources",[])+deployment.get("network_declarations",[])+
                           deployment.get("build_recipes",[]),"id","deployment declaration")
    report.require(deployment.get("runtime_verified") is False,stage,"runtime_claim","Deployment model must not claim a live runtime")
    for r in resources.values():
        check_refs(report,stage,[r.get("source_ref")],files,f"Resource {r['id']}",required=True)
        report.require(r.get("runtime_observed") is False,stage,"runtime_claim","Configuration declarations are not observed runtime resources")
    for relationship in deployment.get("relationships",[]):
        a,b=resources.get(relationship.get("source")),resources.get(relationship.get("target"))
        check_refs(report,stage,[relationship.get("source_ref")],files,"Deployment relationship",required=True)
        report.require(relationship.get("runtime_observed") is False,stage,"runtime_claim","Deployment relationships must remain static candidates")
        if not a or not b:
            report.add("error",stage,"unknown_deployment_endpoint","Deployment relationship has an unknown declaration endpoint")
            continue
        kind=relationship.get("kind")
        ka,kb=a.get("kind"),b.get("kind")
        compatible=(
            kind=="declared_build_recipe" and ka=="compose_service" and kb=="container_build_recipe" or
            kind=="declared_startup_dependency" and ka==kb=="compose_service" and a.get("configuration_file")==b.get("configuration_file") or
            kind=="declared_network_membership" and ka=="compose_service" and kb=="compose_network" or
            kind=="service_selector_match_candidate" and ka=="kubernetes_service" and b.get("resource_kind") in
                {"Deployment","StatefulSet","DaemonSet","Job","CronJob","Pod","ReplicaSet"} and a.get("namespace")==b.get("namespace") or
            kind=="declared_ingress_backend" and ka=="kubernetes_ingress" and kb=="kubernetes_service" and a.get("namespace")==b.get("namespace")
        )
        report.require(compatible,stage,"unsupported_deployment_relationship","Configuration relationship type/endpoints are inconsistent")
    status=deployment.get("status")
    expected="deployment_declarations_found" if deployment.get("resources") else "container_build_recipe_found" if deployment.get("build_recipes") else "not_established"
    report.require(status==expected,stage,"deployment_status_mismatch","Deployment status does not match supported declarations")
    for w in deployment.get("warnings",[]):
        report.warn(stage,"configuration_parse_warning",f"{w.get('file')}: {w.get('reason')}")
    report.metrics["deployment_model"]={"status":status,"declared_resources":len(deployment.get("resources",[])),
                                        "build_recipes":len(deployment.get("build_recipes",[])),
                                        "network_declarations":len(deployment.get("network_declarations",[])),
                                        "relationships":len(deployment.get("relationships",[]))}


def audit_view_plan(report,evidence,profile,component,workflow,dataflow,deployment,plan):
    stage="view_plan"
    validate_plan(plan,evidence)
    report.require(plan.get("runtime_verified") is False,stage,"runtime_claim","Architecture plan claims runtime verification")
    # Rebuild from the source models rather than trusting the stored plan.
    with redirect_stdout(io.StringIO()):
        expected=build_architecture_view_plan(evidence,profile,component,workflow,dataflow,deployment,
                                               project_name=plan["project_name"])
    ev={v["id"]:v for v in expected["views"]}
    av={v["id"]:v for v in plan["views"]}
    report.require(set(ev)==set(av),stage,"view_selection_drift","Planned views differ from the evidence-dependent view selection")
    for vid in sorted(set(ev)&set(av)):
        a,b=av[vid],ev[vid]
        for field in ("nodes","edges","groups","counts","note","kind","render_policy","detail_level","direction","title","purpose"):
            if canonical(a.get(field))!=canonical(b.get(field)):
                report.add("error",stage,"view_content_drift",f"{field} differs from the deterministic evidence projection",vid)
    report.require(canonical(plan.get("omitted_views"))==canonical(expected.get("omitted_views")),stage,"omitted_views_drift",
                   "Omitted view explanations do not match source evidence")
    report.metrics["view_plan"]={"views":len(av),"total_nodes":sum(len(v["nodes"]) for v in av.values()),
                                  "total_relationships":sum(len(v["edges"]) for v in av.values()),
                                  "overview_views":sum(v.get("render_policy")=="overview" for v in av.values())}


def artifact_path(root,filename,expected):
    if filename!=expected or not isinstance(filename,str) or Path(filename).name!=filename:
        raise ValueError(f"Unexpected artifact filename; expected {expected}")
    path=root/filename
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing file or unsafe symlink: {expected}")
    return path


def normalized_text(value):
    return " ".join(str(value or "").split())


def svg_text(element):
    return normalized_text(" ".join("".join(t.itertext()) for t in element.iter(f"{{{SVG_NS}}}text")))


def inspect_portable_svg(path,view):
    """Independent, read-only check of SVG contents after renderer output."""
    if path.stat().st_size>MAX_SVG_BYTES:
        raise ValueError("SVG exceeds validation size limit")
    raw=path.read_bytes()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unexpected SVG DTD or entity declaration")
    root=ET.fromstring(raw)
    if root.tag!=f"{{{SVG_NS}}}svg":
        raise ValueError("Not an SVG root")
    groups={}; classes=Counter(); icons=0
    for element in root.iter():
        tag=element.tag.rsplit("}",1)[-1]
        if tag in {"script","foreignObject","iframe","object","embed","use","animate","set"}:
            raise ValueError(f"Unexpected active/external SVG element: {tag}")
        if any(k.rsplit("}",1)[-1].lower().startswith("on") for k in element.attrib):
            raise ValueError("SVG contains an event handler")
        if tag=="g":
            ident=element.get("id")
            if ident:
                if ident in groups:
                    raise ValueError("Duplicate SVG group ID")
                groups[ident]=element
            classes[element.get("class")]+=1
        for key,value in element.attrib.items():
            if key.rsplit("}",1)[-1]!="href":
                continue
            prefix="data:image/png;base64,"
            if tag!="image" or not value.startswith(prefix):
                raise ValueError("Non-embedded or unexpected SVG hyperlink")
            if len(value)>MAX_EMBEDDED_ICON_BYTES*2:
                raise ValueError("Embedded icon exceeds size limit")
            try:
                payload=base64.b64decode(value[len(prefix):],validate=True)
                if len(payload)>MAX_EMBEDDED_ICON_BYTES:
                    raise ValueError("Embedded icon exceeds size limit")
                with Image.open(io.BytesIO(payload)) as im:
                    if im.format!="PNG" or not (0<im.width<=1024 and 0<im.height<=1024):
                        raise ValueError("Invalid embedded PNG icon")
                    im.verify()
            except (OSError,ValueError,Image.DecompressionBombError) as exc:
                raise ValueError("Invalid embedded icon") from exc
            icons+=1
    expected={"node":len(view["nodes"]),"edge":len(view["edges"]),
              "cluster":sum(bool(g["node_ids"]) for g in view["groups"])}
    if any(classes[k]!=v for k,v in expected.items()):
        raise ValueError("SVG node, edge or boundary counts do not match the plan")
    compact=view["kind"] in {"control_flow","inventory"}
    for n in view["nodes"]:
        el=groups.get("node_"+n["id"])
        if el is None or el.get("class")!="node":
            raise ValueError(f"Missing node SVG identity: {n['id']}")
        title=el.find(f"{{{SVG_NS}}}title")
        if title is None or title.text!=n["id"]:
            raise ValueError("SVG node title identity differs from plan")
        expected_title=normalized_text(" ".join(wrap_lines(n["title"],25 if compact else 30,3)))
        if not svg_text(el).startswith(expected_title):
            raise ValueError(f"Rendered title differs from planned title: {n['id']}")
    for i,e in enumerate(view["edges"],1):
        el=groups.get(f"edge_{i}")
        if el is None or el.get("class")!="edge":
            raise ValueError("Missing planned SVG edge")
        title=el.find(f"{{{SVG_NS}}}title")
        if title is None or title.text!=f'{e["source"]}->{e["target"]}':
            raise ValueError("Rendered edge endpoints differ from plan")
        if svg_text(el)!=normalized_text(display_edge_label(e,view["kind"])):
            raise ValueError(f"Rendered edge label differs from plan: edge_{i}")
    for g in view["groups"]:
        if g["node_ids"]:
            el=groups.get("group_"+g["id"])
            if el is None or el.get("class")!="cluster":
                raise ValueError("Missing planned SVG boundary")
    if icons<len(view["nodes"]):
        raise ValueError("SVG is missing embedded node pictograms")
    fields=root.get("viewBox","").split()
    if len(fields)!=4:
        raise ValueError("Missing SVG viewBox")
    w,h=float(fields[2]),float(fields[3])
    if not math.isfinite(w) or not math.isfinite(h) or w<=0 or h<=0:
        raise ValueError("Invalid SVG dimensions")
    return {"width":w,"height":h,"embedded_icons":icons,**expected}


def record_artifact(report,path,view_id,kind):
    report.artifacts.append({"view_id":view_id,"kind":kind,"file":path.name,
                             "size_bytes":path.stat().st_size,"sha256":sha256_file(path)})


def audit_render_artifacts(report,plan,render_dir,*,allow_partial=False):
    stage="render_artifacts"
    root=Path(render_dir)
    manifest=read_json(root/"render_manifest.json")
    report.require(manifest.get("schema_version")=="1.0" and manifest.get("renderer")=="Graphviz",stage,"render_schema",
                   "Unsupported render manifest")
    report.require(manifest.get("evidence_snapshot")==plan.get("evidence_snapshot") and
                   manifest.get("project_name")==plan.get("project_name"),stage,"render_snapshot_mismatch",
                   "Render manifest refers to a different source snapshot/project")
    report.require(manifest.get("runtime_verified") is False,stage,"runtime_claim","Rendered architecture is not a runtime trace")
    report.require(manifest.get("omitted_views")==plan.get("omitted_views"),stage,"render_omissions_drift","Render manifest omitted-view explanations differ from plan")
    expected={v["id"]:v for v in plan["views"]}
    records=index_unique(report,stage,manifest.get("views",[]),"view_id","render manifest view")
    report.require(set(records)<=set(expected),stage,"unplanned_render","Manifest contains an unplanned view")
    missing=set(expected)-set(records)
    for vid in sorted(missing):
        if allow_partial:
            report.warn(stage,"view_not_rendered","Selected rendering omitted this planned view",vid)
        else:
            report.add("error",stage,"view_not_rendered","Planned view missing from render manifest",vid)
    verified=0; png_count=0; svg_count=0; budget_skipped=0
    for vid,r in records.items():
        v=expected.get(vid)
        if v is None:
            continue
        errors_before=sum(i["severity"]=="error" for i in report.issues)
        report.require(r.get("counts")==v["counts"],stage,"render_count_drift","Manifest counts differ from architecture plan",vid)
        status=r.get("status")
        if status=="skipped_render_budget":
            oversized=len(v["nodes"])>MAX_RENDER_NODES or len(v["edges"])>MAX_RENDER_EDGES
            report.require(oversized,stage,"unexpected_budget_skip","View was skipped despite being within renderer limits",vid)
            report.warn(stage,"render_budget_skip","Large view retained in the plan without image rendering",vid)
            budget_skipped+=1
            continue
        if status not in {"rendered","svg_only_raster_budget"}:
            report.add("error",stage,"render_failed",f"Renderer status: {status}",vid); continue
        try:
            files=r.get("files",{})
            svg=artifact_path(root,files.get("svg"),vid+".svg")
            svg_data=inspect_portable_svg(svg,v)
            report.require(r.get("graph_elements_verified") is True,stage,"unverified_render_manifest","Renderer did not report topology verification",vid)
            report.require(r.get("embedded_icons")==svg_data["embedded_icons"] and
                           r.get("svg_points")=={"width":svg_data["width"],"height":svg_data["height"]},
                           stage,"svg_metadata_drift","SVG icon count/dimensions differ from manifest",vid)
            record_artifact(report,svg,vid,"svg"); svg_count+=1
            dot=artifact_path(root,files.get("dot"),vid+".dot")
            record_artifact(report,dot,vid,"dot")
            if files.get("png"):
                png=artifact_path(root,files["png"],vid+".png")
                w,h=verify_png(png)
                pixels=r.get("png_pixels") or {}
                report.require((w,h)==(pixels.get("width"),pixels.get("height")),stage,"png_metadata_drift",
                               "PNG dimensions differ from manifest",vid)
                record_artifact(report,png,vid,"png"); png_count+=1
            else:
                report.warn(stage,"svg_only","Portable SVG verified; no PNG was exported for this view",vid)
            if r.get("warnings"):
                report.warn(stage,"graphviz_warning","Renderer recorded Graphviz or raster budget warnings",vid)
            if sum(i["severity"]=="error" for i in report.issues)==errors_before:
                verified+=1
        except (ValueError,OSError,ET.ParseError,TypeError,KeyError,Image.DecompressionBombError) as exc:
            report.add("error",stage,"invalid_render_artifact",f"{type(exc).__name__}: {str(exc)[:300]}",vid)
    # Check the sidecar follows exactly the views selected in the manifest.
    side=read_json(root/"node_explanations.json")
    report.require(side.get("schema_version")=="1.0" and side.get("runtime_verified") is False,stage,"sidecar_schema","Invalid explanation schema or runtime claim")
    report.require(side.get("omitted_views")==plan.get("omitted_views"),stage,"sidecar_omissions_drift","Explanation sidecar omitted-view explanations differ from plan")
    report.require(side.get("evidence_snapshot")==plan.get("evidence_snapshot") and side.get("project_name")==plan.get("project_name"),stage,"sidecar_snapshot_mismatch",
                   "Node-explanation sidecar belongs to another snapshot")
    explained=index_unique(report,stage,side.get("views",[]),"id","explained view")
    report.require(set(explained)==set(records),stage,"sidecar_view_coverage","Explanation sidecar does not match rendered view selection")
    for vid,ex in explained.items():
        if vid in expected:
            for field in ("nodes","edges","groups","note","title"):
                report.require(canonical(ex.get(field))==canonical(expected[vid].get(field)),
                               stage,"sidecar_content_drift",f"Explanation {field} differs from the view plan",vid)
    for name in ("node_explanations.json","node_explanations.md","render_manifest.json"):
        path=artifact_path(root,name,name)
        record_artifact(report,path,None,"metadata")
    report.render_checked=True
    report.metrics["render_artifacts"]={"planned_views":len(expected),"manifest_views":len(records),
                                       "verified_view_artifact_sets":verified,"portable_svgs":svg_count,
                                       "verified_pngs":png_count,"budget_skipped_views":budget_skipped}


def write_report(report,output_dir):
    doc=report.document()
    root=Path(output_dir); root.mkdir(parents=True,exist_ok=True)
    json_path=root/"quality_report.json"
    md_path=root/"quality_report.md"
    def save(path,content):
        temp=path.with_suffix(path.suffix+".tmp")
        if temp.is_symlink():
            temp.unlink()
        temp.write_text(content,encoding="utf-8")
        temp.replace(path)
    save(json_path,json.dumps(doc,indent=2,ensure_ascii=False))
    lines=[f"# {doc['project_name']} — architecture quality report","",f"**Status: {doc['status']}**","",
           f"Errors: {doc['summary']['errors']} · Warnings: {doc['summary']['warnings']}","",
           "This is a static consistency gate. Semantic claims and live runtime behavior are not verified.","",
           "## Checks","","| Check | Status | Issues |","|---|---|---:|"]
    lines += [f"| {c['check']} | {c['status']} | {c['issue_count']} |" for c in doc["checks"]]
    lines += ["","## Coverage and integrity metrics",""]
    for stage,values in doc["metrics"].items():
        lines += [f"### {stage}",""]+[f"- {k}: {v}" for k,v in values.items()]+[""]
    lines += ["## Issues",""]
    if doc["issues"]:
        for i in doc["issues"]:
            where=i["stage"]+(" / "+i["view_id"] if i.get("view_id") else "")
            lines.append(f"- **{i['severity'].upper()}** ({where}, {i['code']}): {i['message']}")
    else:
        lines.append("No issues detected by these checks.")
    lines += ["","## Limitations",""]+["- "+x for x in doc["limitations"]]
    save(md_path,"\n".join(lines)+"\n")
    return doc


def validate_architecture(evidence,profile,component,workflow,dataflow,deployment,plan,render_dir,*,output_dir=None,allow_partial=False):
    report=QualityReport(plan.get("project_name","Analyzed project"))
    report.snapshot=evidence.get("snapshot",{})
    checks=[
        ("snapshot_consistency",lambda:check_documents(evidence,[("system profile",profile),("component model",component),
                         ("workflow model",workflow),("data-flow model",dataflow),("deployment model",deployment),("view plan",plan)])),
        ("source_evidence",lambda:audit_evidence(report,evidence)),
        ("system_profile",lambda:audit_profile(report,evidence,profile)),
        ("component_model",lambda:audit_components(report,evidence,profile,component)),
        ("workflow_model",lambda:audit_workflow(report,evidence,workflow)),
        ("dataflow_model",lambda:audit_dataflow(report,evidence,workflow,dataflow)),
        ("deployment_model",lambda:audit_deployment(report,evidence,deployment)),
        ("view_plan",lambda:audit_view_plan(report,evidence,profile,component,workflow,dataflow,deployment,plan)),
        ("render_artifacts",lambda:audit_render_artifacts(report,plan,render_dir,allow_partial=allow_partial)),
    ]
    for name,callback in checks:
        report.check(name,callback)
    return write_report(report,output_dir) if output_dir is not None else report.document()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir",required=True,type=Path)
    parser.add_argument("--render-dir",type=Path)
    parser.add_argument("--allow-partial",action="store_true",help="Report omitted selected views as warnings; not suitable for full release verification")
    parser.add_argument("--strict",action="store_true",help="Exit nonzero for warnings as well as errors")
    args=parser.parse_args()
    root=args.run_dir/"codemap"
    render_dir=args.render_dir or root/"architecture_rendered"
    try:
        evidence=load_required(root,"architecture_evidence.json")
        profile=load_required(root,"system_profile.json")
        component=load_required(root,"component_model.json")
        workflow=load_required(root,"workflow_model.json","workflow_model_offline.json")
        dataflow=load_required(root,"dataflow_model.json","dataflow_model_offline.json")
        deployment=load_required(root,"deployment_model.json")
        plan=load_required(root,"architecture_view_plan.json")
        doc=validate_architecture(evidence,profile,component,workflow,dataflow,deployment,plan,render_dir,
                                  output_dir=root,allow_partial=args.allow_partial)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        report=QualityReport(args.run_dir.name)
        report.add("error","input_loading","missing_or_invalid_artifact",str(exc)[:350])
        doc=write_report(report,root)
    for c in doc["checks"]:
        print(f"  [{c['status']}] {c['check']}")
    for i in doc["issues"]:
        print(f"  {i['severity'].upper()}: {i['stage']} — {i['message']}")
    print("  Quality gate:",doc["status"])
    print(f"  Errors: {doc['summary']['errors']} | Warnings: {doc['summary']['warnings']}")
    print("  Report →",root/"quality_report.json")
    if doc["status"]=="failed" or (args.strict and doc["status"]!="passed"):
        raise SystemExit(1)


if __name__=="__main__":
    main()

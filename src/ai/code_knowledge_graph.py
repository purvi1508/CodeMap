"""CodeMap V2: source-grounded, typed repository graph (Python evidence route).

No source execution, network access or LLM requests. Existing model claims
are preserved as interpretations. A static call path is NOT a runtime trace.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path, PurePosixPath
import sqlite3

ARTIFACTS = {
    "evidence": ("architecture_evidence.json",),
    "profile": ("system_profile.json",),
    "components": ("component_model.json",),
    "workflow": ("workflow_model.json", "workflow_model_offline.json"),
    "dataflow": ("dataflow_model.json", "dataflow_model_offline.json"),
    "deployment": ("deployment_model.json",),
}
REQUIRED = {"evidence", "profile", "components"}
LIMITATIONS = [
    "Python snapshot only; non-Python inventory and unresolved dynamic dispatch are not reconstructed.",
    "CALLS_STATIC represents resolved lexical candidates, not execution order, feasibility or runtime coverage.",
    "Unresolved call sites are observations, not links to guessed callees.",
    "Control flow and lineage are limited to the saved focal function; no interprocedural data lineage is inferred.",
    "Components, summaries, capabilities and pattern findings retain their original uncertainty.",
    "Configuration declares possible infrastructure; actual deployment is not observed.",
]

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()

def identity(kind, value):
    return kind + ":" + digest(value)[:32]

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write(path, obj):
    path = Path(path)
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")
    tmp.replace(path)

def load_models(root):
    root = Path(root)
    docs, names = {}, {}
    for key, alternatives in ARTIFACTS.items():
        paths = [root/name for name in alternatives if (root/name).is_file()]
        if len(paths)>1:
            raise ValueError(f"Ambiguous {key} artifacts; select a clean run")
        if paths:
            docs[key], names[key] = read(paths[0]), paths[0].name
        elif key in REQUIRED:
            raise ValueError(f"Missing required artifact: {root/alternatives[0]}")
    return docs, names

def source_refs(*values):
    found = {}
    for v in values:
        if isinstance(v, dict):
            v = [v]
        for ref in v or []:
            if not isinstance(ref, dict) or "file" not in ref:
                raise ValueError("Malformed source reference")
            item = {k:ref[k] for k in ("file","start_line","end_line","section") if k in ref}
            found[canonical(item)] = item
    return [found[k] for k in sorted(found)]

def rows(doc, key):
    result = doc.get(key, [])
    if not isinstance(result, list) or any(not isinstance(v,dict) for v in result):
        raise ValueError("Expected object array: "+key)
    return result

def build_graph(docs, names=None):
    if not REQUIRED <= docs.keys():
        raise ValueError("Missing required source models")
    e,p,c = (docs[k] for k in ("evidence","profile","components"))
    snapshot = e.get("snapshot") or {}
    fingerprint = snapshot.get("ingested_file_digest")
    if not isinstance(fingerprint,str) or not fingerprint:
        raise ValueError("Missing source snapshot digest")
    for key, doc in docs.items():
        if doc.get("schema_version") != "1.0":
            raise ValueError("Unsupported schema: "+key)
        if key != "evidence" and (doc.get("evidence_snapshot") or {}).get("ingested_file_digest") != fingerprint:
            raise ValueError("Snapshot mismatch: "+key)
    if "dataflow" in docs and "workflow" in docs and docs["dataflow"]["focal_function_id"] != docs["workflow"]["focal_function_id"]:
        raise ValueError("Workflow/lineage focal function mismatch")
    nodes, edges = {}, {}
    primary = set()
    names = names or {k:ARTIFACTS[k][0] for k in docs}
    expected = set()
    def recs(key, field, doc=None, pointer=None):
        for i,r in enumerate(rows(docs[key] if doc is None else doc,field)):
            origin = (key, (pointer or "/"+field)+"/"+str(i))
            expected.add(origin)
            yield r, origin
    def provenance(origin, record):
        if record:
            if origin in primary:
                raise ValueError("Duplicated primary evidence record")
            primary.add(origin)
        return {"artifact":origin[0],"pointer":origin[1],"primary":record}
    def n(kind, key, label, origin, status, attrs=None, refs=None, record=True):
        ident = identity(kind,key)
        if ident in nodes:
            raise ValueError("Duplicate graph node: "+ident)
        nodes[ident]={"id":ident,"kind":kind,"key":key,"label":str(label),
                      "status":status,"attributes":attrs or {},"source_refs":source_refs(refs),
                      "provenance":provenance(origin,record),"runtime_observed":False}
        return ident
    def link(kind, a, b, origin, status, attrs=None, refs=None, record=False, suffix=""):
        ident = identity("edge",[kind,a,b,*origin,suffix])
        if ident in edges or a not in nodes or b not in nodes:
            raise ValueError("Duplicate edge or absent endpoint: "+kind)
        edges[ident]={"id":ident,"kind":kind,"source":a,"target":b,"status":status,
                      "attributes":attrs or {},"source_refs":source_refs(refs),
                      "provenance":provenance(origin,record),"runtime_observed":False}
        return ident
    root_origin=("evidence","/snapshot")
    repo=n("repository",fingerprint,"Analyzed repository",root_origin,"snapshot_inventory",snapshot,record=False)
    files, modules, functions, classes, comps, techs={},{},{},{},{},{}
    for r,o in recs("evidence","files"):
        f=r["path"]
        if not f or PurePosixPath(f).is_absolute() or ".." in PurePosixPath(f).parts:
            raise ValueError("Unsafe source file path")
        files[f]=n("file",f,f,o,"indexed_file",r,[{"file":f}])
        link("CONTAINS_FILE",repo,files[f],o,"inventory")
    for r,o in recs("evidence","modules"):
        k=r["id"]; f=r["file"]
        modules[k]=n("module",k,k,o,"indexed_python_module",r,[{"file":f}])
        link("DECLARES_MODULE",files[f],modules[k],o,"inventory",refs=[{"file":f}])
    for r,o in recs("evidence","functions"):
        k=r["id"]
        functions[k]=n("function",k,r.get("qualified_name") or r["name"],o,"indexed_python_function",r,r["source"])
        link("DECLARES_FUNCTION",modules[r["module"]],functions[k],o,"inventory",refs=r["source"])
    for r,o in recs("evidence","classes"):
        k=r["id"]
        classes[k]=n("class",k,r["name"],o,"indexed_python_class",r,r["source"])
        link("DECLARES_CLASS",modules[r["module"]],classes[k],o,"inventory",refs=r["source"])
        for fid in r.get("method_ids",[]):
            link("DECLARES_METHOD",classes[k],functions[fid],o,"ast_membership",refs=nodes[functions[fid]]["source_refs"])
    # Check module inventories agree with entity records; reject inconsistent ownership.
    members={"function_ids":defaultdict(list),"class_ids":defaultdict(list)}
    for field,index in (("function_ids",functions),("class_ids",classes)):
        for k,v in index.items():
            members[field][nodes[v]["attributes"]["module"]].append(k)
    for r in e["modules"]:
        for field in members:
            if Counter(r.get(field,[])) != Counter(members[field][r["id"]]):
                raise ValueError("Module entity inventory mismatch: "+r["id"])
    ownership=Counter()
    for r,o in recs("components","components"):
        k=r["id"]
        comps[k]=n("component",k,r.get("title",k),o,"logical_grouping_candidate",r,
                   [{"file":f} for f in r.get("files",[])])
        link("GROUPS_COMPONENT",repo,comps[k],o,"logical_grouping_candidate")
        for mid in r["module_ids"]:
            ownership[mid]+=1
            link("OWNS_MODULE",comps[k],modules[mid],o,"logical_grouping_candidate")
    if ownership != Counter(modules.keys()):
        raise ValueError("Component ownership mismatch")
    for r,o in recs("evidence","call_sites"):
        caller=functions[r["caller_id"]]
        if r.get("callee_id") is not None:
            if r["status"]!="resolved_static_candidate":
                raise ValueError("Resolved call with inconsistent status")
            link("CALLS_STATIC",caller,functions[r["callee_id"]],o,r["status"],r,r["source"],record=True)
        else:
            obs=n("call_observation",o[1],r["callee_expression"],o,r["status"],r,r["source"])
            link("HAS_UNRESOLVED_CALL",caller,obs,o,r["status"],refs=r["source"])
    for r,o in recs("evidence","imports"):
        origin=modules[r["module"]]
        if r.get("target_module") is not None:
            if r["kind"]!="internal_static_candidate":
                raise ValueError("Resolved import with inconsistent status")
            link("IMPORTS_STATIC",origin,modules[r["target_module"]],o,r["kind"],r,r["source"],record=True)
        else:
            obs=n("import_observation",o[1],r["import_module"],o,r["kind"],r,r["source"])
            link("HAS_IMPORT_OBSERVATION",origin,obs,o,r["kind"],refs=r["source"])
    for r,o in recs("evidence","entry_points"):
        # Keep all declarations, but do not equate an incidental main-guard
        # call (print, close, etc.) with a verified executable entry.
        fid=r.get("function_id")
        status=r.get("resolution_status") or ("resolved_target_candidate" if fid else "unresolved_declaration_observation")
        eid=n("entry_declaration",o[1],r.get("route") or r.get("name") or r.get("target") or r["kind"],o,status,r,r["source"])
        a=modules[r["declaring_module"]] if r.get("declaring_module") else files[r["source"]["file"]]
        link("DECLARES_ENTRY_OBSERVATION",a,eid,o,status,refs=r["source"])
        if fid:
            link("HANDLER_CANDIDATE",eid,functions[fid],o,status,refs=source_refs(r["source"],r.get("target_source")))
    for r,o in recs("evidence","pattern_findings"):
        fid=r.get("matched_entity_id")
        refs=r.get("source_refs",[])
        nid=n("pattern_finding",r["id"],r.get("name") or "Pattern finding",o,"unverified_pattern_candidate",r,refs)
        a=functions.get(fid) or classes.get(fid) or modules.get(fid) or repo
        link("HAS_PATTERN_CANDIDATE",a,nid,o,"unverified_pattern_candidate",refs=refs)
    for r,o in recs("profile","system_type_candidates",p.get("profile",{}),"/profile/system_type_candidates"):
        z=n("system_type_candidate",o[1],r["label"],o,r.get("status","unverified_candidate"),r,r.get("source_refs",[]))
        link("HAS_SYSTEM_TYPE_CANDIDATE",repo,z,o,"classification_candidate",refs=r.get("source_refs",[]))
    for r,o in recs("profile","technology_stack"):
        k=r["name"]
        techs[k]=n("technology",k,k,o,"observed_import_not_installed_dependency",r,r.get("source_refs",[]))
        link("REPORTS_TECHNOLOGY",repo,techs[k],o,"observed_import")
    for r,o in recs("profile","capabilities"):
        cap=n("capability_candidate",o[1],r["name"],o,r.get("status","unverified_candidate"),r,r.get("source_refs",[]))
        link("HAS_CAPABILITY_CANDIDATE",repo,cap,o,"unverified_candidate")
        for k in r.get("technologies",[]):
            link("SUPPORTED_BY_IMPORT_CANDIDATE",cap,techs[k],o,"import_based_candidate")
    for r,o in recs("profile","operation_candidates"):
        link("OPERATION_CANDIDATE",repo,functions[r["function_id"]],o,
             r.get("selection_status","static_candidate"),r,r.get("source"),record=True)
    for r,o in recs("components","technology_usage"):
        link("USES_TECHNOLOGY_CANDIDATE",comps[r["component_id"]],techs[r["technology"]],o,
             r.get("kind","observed_import"),r,r.get("source_refs",[]),record=True)
    for r,o in recs("components","relationships"):
        refs=source_refs([x["source"] for x in r.get("call_evidence",[])],
                         [x["source"] for x in r.get("import_evidence",[])])
        link("COMPONENT_DEPENDENCY_CANDIDATE",comps[r["source_component_id"]],comps[r["target_component_id"]],o,
             r.get("kind","static_candidate"),r,refs,record=True)
    # Existing focal workflow and variable lineage are namespaced by focal
    # function. Never imply that local variable identities span functions.
    steps={}
    if "workflow" in docs:
        w=docs["workflow"]; fid=w["focal_function_id"]
        for r,o in recs("workflow","nodes"):
            k=r["id"]
            steps[k]=n("control_step",[fid,k],r["title"],o,"static_control_step",r,r.get("refs",[]))
            link("HAS_CONTROL_STEP",functions[fid],steps[k],o,"static_control_step",refs=r.get("refs",[]))
        for r,o in recs("workflow","edges"):
            link("CONTROL_TRANSFER_CANDIDATE",steps[r["source"]],steps[r["target"]],o,
                 "static_control_transfer",r,r.get("refs",[]),record=True)
    if "dataflow" in docs:
        d=docs["dataflow"]; fid=d["focal_function_id"]; items={}
        for r,o in recs("dataflow","items",d["lineage"],"/lineage/items"):
            k=r["id"]
            items[k]=n("data_item",[fid,k],r["name"],o,"local_flow_insensitive_candidate",r,r.get("refs",[]))
            link("HAS_LOCAL_DATA_ITEM",functions[fid],items[k],o,"local_flow_insensitive_candidate",refs=r.get("refs",[]))
        for r,o in recs("dataflow","edges",d["lineage"],"/lineage/edges"):
            evidence=r.get("evidence",[])
            er=source_refs(evidence)
            link("LOCAL_DATA_DEPENDENCY",items[r["source"]],items[r["target"]],o,
                 "local_flow_insensitive_candidate",r,er,record=True)
            for step in sorted({s for row in evidence for s in row.get("workflow_node_ids",[])}):
                if "workflow" in docs:
                    link("DATA_DEPENDENCY_AT_STEP",items[r["target"]],steps[step],o,"source_anchor_candidate",refs=er,suffix=r["source"])
    if "deployment" in docs:
        dep={}
        for field,kind in (("build_recipes","build_recipe"),("resources","deployment_resource"),("network_declarations","network_declaration")):
            for r,o in recs("deployment",field):
                dep[r["id"]]=n(kind,r["id"],r.get("name",r["id"]),o,"configuration_declaration",r,r.get("source_ref"))
                link("DECLARES_INFRASTRUCTURE",repo,dep[r["id"]],o,"configuration_declaration",refs=r.get("source_ref"))
                if r.get("source_ref"):
                    link("CONFIGURED_IN",dep[r["id"]],files[r["source_ref"]["file"]],o,"configuration_declaration",refs=r["source_ref"])
        for r,o in recs("deployment","relationships"):
            link("DEPLOYMENT_RELATIONSHIP_CANDIDATE",dep[r["source"]],dep[r["target"]],o,
                 r["kind"],r,r.get("source_ref"),record=True)
        for r,o in recs("deployment","configuration_inventory"):
            link("INVENTORIED_CONFIGURATION",repo,files[r["file"]],o,r["status"],r,[{"file":r["file"]}],record=True)
        for r,o in recs("deployment","launch_contexts"):
            refs=source_refs([v["source_ref"] for v in r["declarations"]])
            z=n("launch_observation",r["id"],r.get("target") or "Launch observation",o,"source_launch_candidate",r,refs)
            link("HAS_LAUNCH_OBSERVATION",repo,z,o,"source_launch_candidate",refs=refs)
            if r.get("function_id"):
                link("LAUNCH_TARGET_CANDIDATE",z,functions[r["function_id"]],o,"static_candidate",refs=refs)
        for r,o in recs("deployment","source_integration_candidates"):
            refs=source_refs(r.get("import_source_ref"),r.get("call_source_refs",[]))
            z=n("integration_observation",r["id"],r["api"],o,"lexical_api_call_candidate",r,refs)
            link("CALLS_INTEGRATION_CANDIDATE",functions[r["function_id"]],z,o,"lexical_api_call_candidate",refs=refs)
        for r,o in recs("deployment","source_io_candidates"):
            z=n("io_observation",o[1],r["name"],o,"static_io_candidate",r,r.get("source_refs",[]))
            a=functions[docs["dataflow"]["focal_function_id"]] if "dataflow" in docs else repo
            link("HAS_IO_OBSERVATION",a,z,o,"static_io_candidate",refs=r.get("source_refs",[]))
    if primary!=expected:
        raise ValueError("Primary record accounting mismatch")
    graph={"schema_version":"2.0","source_snapshot":snapshot,
           "inputs":{k:{"filename":names[k],"sha256_canonical":digest(doc)} for k,doc in sorted(docs.items())},
           "runtime_verified":False,"semantic_claims_verified":False,
           "nodes":sorted(nodes.values(),key=lambda x:x["id"]),"edges":sorted(edges.values(),key=lambda x:x["id"]),
           "coverage":{"primary_records":len(primary),"by_artifact":dict(Counter(k for k,_ in primary)),
                       "node_kinds":dict(Counter(n["kind"] for n in nodes.values())),
                       "edge_kinds":dict(Counter(e["kind"] for e in edges.values())),
                       "functions":len(functions),"modules":len(modules),"classes":len(classes),
                       "components":len(comps),"source_calls":len(e["call_sites"]),
                       "resolved_calls":sum(x["kind"]=="CALLS_STATIC" for x in edges.values()),
                       "unresolved_calls":sum(x["kind"]=="HAS_UNRESOLVED_CALL" for x in edges.values()),
                       "source_imports":len(e["imports"]),
                       "entry_declarations":len(e.get("entry_points",[])),
                       "matched_summaries":sum(bool(nodes[v]["attributes"].get("summary")) for v in functions.values()),
                       "local_lineage_only":True},
           "limitations":LIMITATIONS}
    validate_integrity(graph,docs)
    return graph

def resolve_pointer(doc, pointer):
    value=doc
    for part in pointer.lstrip("/").split("/"):
        value=value[int(part)] if isinstance(value,list) else value[part.replace("~1","/").replace("~0","~")]
    return value

def validate_integrity(graph, docs):
    files={x["path"]:x for x in docs["evidence"]["files"]}
    ids=set()
    for n in graph["nodes"]:
        if n["id"] in ids:
            raise ValueError("Duplicate node")
        ids.add(n["id"])
    eids=set(); primary=set()
    for r in graph["nodes"]+graph["edges"]:
        if "source" in r:
            if r["id"] in eids or r["source"] not in ids or r["target"] not in ids:
                raise ValueError("Invalid graph edge or duplicate ID")
            eids.add(r["id"])
        if r["runtime_observed"] is not False:
            raise ValueError("Unsupported runtime claim")
        prov=r["provenance"]
        source=resolve_pointer(docs[prov["artifact"]],prov["pointer"])
        if prov["primary"]:
            pk=(prov["artifact"],prov["pointer"])
            if pk in primary or canonical(r["attributes"])!=canonical(source):
                raise ValueError("Primary record duplicated or changed")
            primary.add(pk)
        for ref in r["source_refs"]:
            f=ref.get("file")
            if f not in files:
                raise ValueError("Source reference is not inventoried: "+str(f))
            start,end=ref.get("start_line"),ref.get("end_line",ref.get("start_line"))
            if start is not None:
                if type(start) is not int or type(end) is not int or start<1 or end<start:
                    raise ValueError("Invalid source range")
                count=files[f].get("line_count")
                if count is not None and end>count:
                    raise ValueError("Source range out of bounds: "+f)
            elif end is not None:
                raise ValueError("Source end without start")
    if graph["coverage"]["primary_records"]!=len(primary):
        raise ValueError("Primary record count mismatch")
    return True

def audit(graph, docs, names=None):
    # Reconstruction checks every record and derived relationship, not
    # merely matching aggregate counts or verifying a graph's own metadata.
    validate_integrity(graph,docs)
    expected=build_graph(docs,names)
    if canonical(graph)!=canonical(expected):
        raise ValueError("Graph differs from deterministic reconstruction")
    return {"status":"passed","runtime_verified":False,"semantic_claims_verified":False,
            "source_snapshot":graph["source_snapshot"],"nodes":len(graph["nodes"]),"edges":len(graph["edges"]),
            "coverage":graph["coverage"],"graph_sha256_canonical":digest(graph),
            "checks":["snapshot_consistency","primary_record_accounting","source_bounds","identity_and_endpoints","deterministic_reconstruction"]}

def export_sqlite(graph, path):
    """Portable SQLite graph projection with useful traversal/search indexes."""
    path=Path(path)
    if path.exists():
        raise ValueError("SQLite output already exists")
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE node (id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE edge (id TEXT PRIMARY KEY, kind TEXT NOT NULL, source TEXT NOT NULL REFERENCES node(id),
                           target TEXT NOT NULL REFERENCES node(id), status TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE INDEX node_kind_label ON node(kind,label);
        CREATE INDEX edge_out ON edge(source,kind,target);
        CREATE INDEX edge_in ON edge(target,kind,source);
        CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        db.executemany("INSERT INTO node VALUES (?,?,?,?,?)",
            [(n["id"],n["kind"],n["label"],n["status"],canonical(n)) for n in graph["nodes"]])
        db.executemany("INSERT INTO edge VALUES (?,?,?,?,?,?)",
            [(e["id"],e["kind"],e["source"],e["target"],e["status"],canonical(e)) for e in graph["edges"]])
        db.executemany("INSERT INTO metadata VALUES (?,?)",
            [("graph_sha256_canonical",digest(graph)),("source_snapshot",canonical(graph["source_snapshot"])),
             ("schema_version",graph["schema_version"])])
        if db.execute("PRAGMA integrity_check").fetchone()!=("ok",) or db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("SQLite integrity check failed")

def describe(n):
    return {k:n[k] for k in ("id","kind","key","label","status","source_refs")}

def search(graph, query, kind=None, limit=20):
    query=query.casefold().strip()
    if not query or not 1<=limit<=200:
        raise ValueError("Search requires a query and limit 1–200")
    results=[]
    for n in graph["nodes"]:
        if kind and n["kind"]!=kind:
            continue
        label=n["label"].casefold()
        key=canonical(n["key"]).casefold()
        summary=n["attributes"].get("summary") or {}
        purpose=str(summary.get("purpose","")) if isinstance(summary,dict) else ""
        attrs=n["attributes"]
        extra=" ".join(str(attrs.get(k,"")) for k in ("responsibility","signature","route","target"))
        if query in label or query in key or query in purpose.casefold() or query in extra.casefold():
            rank=0 if label==query else 1 if query in label else 2 if query in key else 3
            results.append((rank,n["kind"],label,n))
    return [describe(x[3]) for x in sorted(results,key=lambda x:x[:3]+(x[3]["id"],))[:limit]]

def find_unique(graph, query, kind=None):
    candidates=[n for n in graph["nodes"] if (not kind or n["kind"]==kind) and
                (n["id"]==query or n["key"]==query or n["label"]==query or
                 (n["kind"]=="function" and str(n["key"]).rsplit("@",1)[0]==query))]
    if len(candidates)!=1:
        raise ValueError(f"Expected one exact match for {query!r}; found {len(candidates)}. Use search and canonical ID.")
    return candidates[0]

def inspect_node(graph, query, limit=30):
    if not 1<=limit<=200:
        raise ValueError("Limit must be 1–200")
    n=find_unique(graph,query)
    idx={x["id"]:x for x in graph["nodes"]}
    incoming=[e for e in graph["edges"] if e["target"]==n["id"]]
    outgoing=[e for e in graph["edges"] if e["source"]==n["id"]]
    def brief(e, key):
        return {"relationship":e["kind"],"other":describe(idx[e[key]]),"status":e["status"],
                "source_refs":e["source_refs"],"provenance":e["provenance"]}
    return {"node":n,"incoming_counts":dict(Counter(e["kind"] for e in incoming)),
            "outgoing_counts":dict(Counter(e["kind"] for e in outgoing)),
            "incoming":[brief(e,"source") for e in incoming[:limit]],
            "outgoing":[brief(e,"target") for e in outgoing[:limit]],
            "limit_per_direction":limit}

def static_path(graph, source, target, max_hops=12):
    if not 0<=max_hops<=100:
        raise ValueError("max-hops must be 0–100")
    a=find_unique(graph,source,"function"); b=find_unique(graph,target,"function")
    adj=defaultdict(list); index={n["id"]:n for n in graph["nodes"]}
    for e in graph["edges"]:
        if e["kind"]=="CALLS_STATIC":
            adj[e["source"]].append(e)
    queue=deque([(a["id"],0)])
    previous={a["id"]:None}
    while queue:
        current,depth=queue.popleft()
        if current==b["id"]:
            path=[]
            while previous[current] is not None:
                e=previous[current]
                path.append({"caller":describe(index[e["source"]]),"callee":describe(index[e["target"]]),
                             "source_refs":e["source_refs"],"provenance":e["provenance"]})
                current=e["source"]
            return {"status":"static_path_candidate","hops":len(path),"steps":list(reversed(path)),
                    "runtime_verified":False,"note":LIMITATIONS[1]}
        if depth>=max_hops:
            continue
        for edge in adj[current]:
            if edge["target"] not in previous:
                previous[edge["target"]]=edge
                queue.append((edge["target"],depth+1))
    return {"status":"no_resolved_path_within_budget","max_hops":max_hops,"runtime_verified":False,
            "note":"Absence of a resolved path does not prove absence of runtime reachability."}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest="command",required=True)
    build=commands.add_parser("build"); build.add_argument("--run-dir",type=Path,required=True); build.add_argument("--output-dir",type=Path,required=True)
    verify=commands.add_parser("verify"); verify.add_argument("--run-dir",type=Path,required=True); verify.add_argument("--graph",type=Path,required=True)
    for name in ("stats","search","inspect","path"):
        cmd=commands.add_parser(name); cmd.add_argument("--graph",type=Path,required=True)
        if name=="search":
            cmd.add_argument("query");cmd.add_argument("--kind");cmd.add_argument("--limit",type=int,default=20)
        if name=="inspect":
            cmd.add_argument("query");cmd.add_argument("--limit",type=int,default=30)
        if name=="path":
            cmd.add_argument("--source",required=True);cmd.add_argument("--target",required=True);cmd.add_argument("--max-hops",type=int,default=12)
    a=p.parse_args(argv)
    try:
        if a.command in {"build","verify"}:
            docs,names=load_models(a.run_dir/"codemap")
            if a.command=="build":
                out=a.output_dir.resolve(); source=a.run_dir.resolve()
                if out==source or source in out.parents:
                    raise ValueError("Choose a fresh output directory outside the input run")
                if out.exists() and (not out.is_dir() or any(out.iterdir())):
                    raise ValueError("Choose a fresh empty output directory")
                graph=build_graph(docs,names)
                report=audit(graph,docs,names)
                out.mkdir(parents=True,exist_ok=True)
                write(out/"knowledge_graph.json",graph)
                export_sqlite(graph,out/"knowledge_graph.sqlite")
                write(out/"knowledge_graph_quality.json",report)
                print(json.dumps({"status":report["status"],"nodes":report["nodes"],"edges":report["edges"],
                    "coverage":graph["coverage"],"output":str(out),"additional_llm_requests":0},indent=2))
            else:
                print(json.dumps(audit(read(a.graph),docs,names),indent=2))
        else:
            g=read(a.graph)
            if g.get("schema_version")!="2.0":
                raise ValueError("Expected V2 graph")
            result=g["coverage"] if a.command=="stats" else search(g,a.query,a.kind,a.limit) if a.command=="search" else inspect_node(g,a.query,a.limit) if a.command=="inspect" else static_path(g,a.source,a.target,a.max_hops)
            print(json.dumps(result,indent=2,ensure_ascii=False))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,sqlite3.Error) as exc:
        print(f"Knowledge graph error: {exc}",file=__import__("sys").stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())

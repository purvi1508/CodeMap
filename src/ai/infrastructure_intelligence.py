"""V2.7 — source-linked declared infrastructure, not live deployment."""
from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
import html
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
from urllib.parse import urlsplit

from .architecture_views import SourceIndex
from .architecture_evidence import get_file_inventory
from .code_knowledge_graph import audit, digest, identity, load_models, read, write
from .call_resolution import Resolver, Scoped, params, token
from .deployment_model import (
    build_deployment_model, yaml_documents, mapping, get, scalar, sequence,
    mark_ref, key_ref, safe_name, is_compose, is_dockerfile, pod_parts,
    WORKLOAD_KINDS, stable_id,
)
from .interprocedural_dataflow import scoped

ENV_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}\Z")
MODULE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\Z", re.ASCII)
MAX_LINKS = 30000
LIMITATIONS = [
    "All resources are declarations, not running services. Compose files are independent; overlays, profiles, interpolation, includes and implicit networks are not resolved.",
    "Kubernetes matches are scoped to the same declared namespace; actual cluster, namespace defaults, selectors and network policy execution are not verified.",
    "A literal launch target matching an indexed module is a lexical candidate, not proof of image contents, Python path, executable availability or process startup.",
    "Dockerfile analysis uses a single-stage, literal exec-form subset. Shell commands, inherited image entrypoints, multi-stage copies and runtime overrides are not evaluated.",
    "Environment key matches are lexical, not proof that an environment variable reaches a particular process. Values, credentials, secret payloads, mount paths and raw commands are not emitted.",
    "A configured service hostname or named volume reference is a declaration candidate, not a verified connection, storage write, or route.",
    "Source environment access covers unambiguously module-import-bound os APIs in indexed module bodies and functions; dynamic keys, nested scopes, local imports and rebinding may be missed.",
    "Terraform, Helm, CI, systemd, cloud resources and unsupported manifests remain inventory only. No runtime probes, target code execution or LLM requests."
]

def env_key(value):
    return value if isinstance(value, str) and ENV_KEY.fullmatch(value) else None

def ref(path, line):
    return {"file": path, "start_line": line, "end_line": line}

def literal_target(args):
    """Only small, explicit exec forms; do not retain unrelated arguments."""
    if not args or not isinstance(args, list) or not all(isinstance(x,str) for x in args):
        return None
    exe = PurePosixPath(args[0]).name
    if re.fullmatch(r"python(?:[23](?:\.\d+)?)?", exe):
        if len(args) >= 3 and args[1] == "-m" and MODULE.fullmatch(args[2]):
            # python -m uvicorn module:app
            if args[2] == "uvicorn" and len(args) >= 4:
                args = ["uvicorn", args[3]]
                exe = "uvicorn"
            else:
                return ("module", args[2])
        elif len(args) >= 2 and re.fullmatch(r"(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_-]+\.py",args[1]) and ".." not in PurePosixPath(args[1]).parts:
            return ("file", posixpath.normpath(args[1]))
        else:
            return None
    if exe in {"uvicorn","gunicorn","hypercorn"} and len(args) >= 2:
        mod, sep, member = args[1].partition(":")
        if sep and MODULE.fullmatch(mod) and MODULE.fullmatch(member):
            return ("module",mod)
    return None

def docker_launch(text, path):
    # Conservative subset: no continuations/heredocs, exactly one FROM,
    # at most one each of CMD/ENTRYPOINT, no SHELL directive.
    records = defaultdict(list)
    for line_no, line in enumerate(text.splitlines(),1):
        line=line.strip()
        if not line or line.startswith("#"): continue
        if line.endswith("\\") or "<<" in line: return None
        parts=line.split(None,1)
        if len(parts)==2: records[parts[0].upper()].append((line_no,parts[1]))
    if len(records["FROM"]) != 1 or records["SHELL"] or len(records["ENTRYPOINT"])>1 or len(records["CMD"])>1:
        return None
    cmd=records["ENTRYPOINT"] or records["CMD"]
    if not cmd: return None
    try:
        args=json.loads(cmd[0][1])
    except (ValueError,TypeError): return None
    # Entrypoint and CMD fragments may form a launch; don't combine them.
    target=literal_target(args)
    return (target,ref(path,cmd[0][0])) if target else None

def env_host(value):
    """Match literal host declarations only; never return a URI or userinfo."""
    if not isinstance(value,str) or len(value)>4096 or "$" in value or any(c.isspace() for c in value): return None
    if safe_name(value): return value.lower()
    if "://" not in value: return None
    try:
        parsed=urlsplit(value)
        if parsed.scheme not in {"http","https","postgres","postgresql","mysql","redis","rediss","mongodb","amqp","amqps"}:
            return None
        return parsed.hostname if safe_name(parsed.hostname) else None
    except ValueError: return None

def env_access(ing, docs, graph):
    idx=SourceIndex(ing); resolver=Resolver(idx)
    owners={m:c["id"] for c in docs["components"]["components"] for m in c["module_ids"]}
    fn_ids={n["key"]:n["id"] for n in graph["nodes"] if n["kind"]=="function"}
    result={}
    def scan(mod,body,blocked,scope,fid=None):
        if scope.opaque:return
        def api(expr):
            name=token(expr)
            if not name or name.split(".")[0] in blocked or any(x.split(".")[0]==name.split(".")[0] for x in scope.attribute_stores): return None
            match=resolver.module_symbol(mod,name)
            return match[1] if match and match[0]=="external" else None
        for n in scoped(body):
            key=None; kind="read"
            if isinstance(n,ast.Call):
                if api(n.func) in {"os.getenv","os.environ.get"}:
                    arg=n.args[0] if n.args else next((k.value for k in n.keywords if k.arg=="key"),None)
                    key=arg.value if isinstance(arg,ast.Constant) else None
                elif api(n.func) in {"os.putenv","os.unsetenv"}:
                    key=n.args[0].value if n.args and isinstance(n.args[0],ast.Constant) else None
                    kind="write_candidate"
            elif isinstance(n,ast.Subscript) and api(n.value)=="os.environ":
                key=n.slice.value if isinstance(n.slice,ast.Constant) else None
                kind="read" if isinstance(n.ctx,ast.Load) else "write_candidate"
            if not env_key(key):continue
            source={**ref(mod.path,n.lineno),"end_line":n.end_lineno or n.lineno,"column":n.col_offset}
            ident=identity("env_access",[mod.name,fid,key,kind,source])
            result[ident]={"id":ident,"key":key,"access":kind,"module_id":mod.name,
                           "function_id":fid,"component_id":owners[mod.name],"source_ref":source}
    for mod in idx.modules.values():
        scan(mod,mod.tree.body,set(),resolver.scopes[mod.name])
        for f in mod.functions:
            s=Scoped(f.tree.body)
            scan(mod,f.tree.body,set(s.stores)|set(s.bindings)|params(f),s,fn_ids[f.id])
    return sorted(result.values(),key=lambda x:x["id"])

def build_model(ing,docs,graph):
    evidence=docs["evidence"]; _,fingerprint=get_file_inventory(ing)
    if fingerprint!=evidence["snapshot"]["ingested_file_digest"]:raise ValueError("Source snapshot mismatch")
    # Reuse the existing declaration parser against the exact source, not its
    # possibly stale output artifact. Keep only typed topology fields.
    base=build_deployment_model(ing,evidence,docs["profile"],docs["components"])
    files={PurePosixPath(str(f.relative_path)).as_posix():f.content for f in ing.files
           if isinstance(f.content,str) and not PurePosixPath(str(f.relative_path)).is_absolute()
           and ".." not in PurePosixPath(str(f.relative_path)).parts}
    nodes={}; links={}; gaps=Counter(); declarations=[]; launch_records=[]
    access=env_access(ing,docs,graph)
    def node(ident,kind,label,source,details=None):
        if ident in nodes:raise ValueError("Duplicate infrastructure identity")
        nodes[ident]={"id":ident,"kind":kind,"label":label,"source_ref":source,"details":details or {}}
        return ident
    def edge(a,b,kind,source,confidence="configuration_declaration"):
        if a not in nodes or b not in nodes:raise ValueError("Unknown infrastructure endpoint")
        key=identity("infra_edge",[a,b,kind,source])
        if len(links)>=MAX_LINKS and key not in links:raise ValueError("Infrastructure relationship budget exceeded")
        links[key]={"id":key,"source":a,"target":b,"kind":kind,"source_ref":source,"evidence_tier":confidence}
    def extra(kind,name,source,scope):
        ident=identity(kind,[scope,name,source])
        if ident not in nodes:node(ident,kind,name,source,{"scope":scope})
        return ident
    components={c["id"]:c for c in docs["components"]["components"]}
    owners={mid:c["id"] for c in components.values() for mid in c["module_ids"]}
    for c in components.values():node(c["id"],"logical_component",c["title"],None,{"module_count":len(c["module_ids"])})
    modules=evidence["modules"]
    for m in modules:
        node(identity("infra_module",m["id"]),"source_module",m["id"],{"file":m["file"]})
    for x in base["resources"]+base["network_declarations"]+base["build_recipes"]:
        node(x["id"],x["kind"],x["name"],x["source_ref"],{k:v for k,v in x.items() if k in {
            "image","ports","technology_hint","containers","namespace","service_type","stages","exposed_port_declarations","parse_status"}})
    for x in base["relationships"]:
        edge(x["source"],x["target"],x["kind"],x["source_ref"],"configuration_match_candidate" if "candidate" in x["kind"] else "configuration_declaration")
    recipe_launch={}
    for r in base["build_recipes"]:
        launch=docker_launch(files[r["name"]],r["name"])
        if launch:
            recipe_launch[r["id"]]=launch
        elif r["launch_instructions"]:gaps["unsupported_docker_launch"]+=1
    def launch_link(rid,target,source,context=None,mode="explicit_exec_form"):
        kind,value=target
        if kind=="module": matches=[m for m in modules if m["id"]==value]
        elif context is not None:
            p=posixpath.normpath(posixpath.join(context,value))
            matches=[m for m in modules if m["file"]==p]
        else: matches=[m for m in modules if m["file"]==value]
        rec={"resource_id":rid,"target_kind":kind,"target":value,"source_ref":source,"mode":mode,
             "status":"unique_lexical_match_candidate" if len(matches)==1 else "unresolved_or_ambiguous",
             "module_id":matches[0]["id"] if len(matches)==1 else None}
        launch_records.append(rec)
        if len(matches)==1:
            m=matches[0];mid=identity("infra_module",m["id"])
            edge(rid,mid,"launch_target_candidate",source,"lexical_source_match")
            edge(mid,owners[m["id"]],"module_owned_by_component",{"file":m["file"]},"indexed_ownership")
        else:gaps["unresolved_launch_target"]+=1
    # Dockerfile alone: module matches only; file paths lack build context.
    for rid,(target,source) in recipe_launch.items():
        if target[0]=="module":launch_link(rid,target,source)
        else:gaps["docker_script_without_build_context"]+=1

    def declare(rid,key,source,origin):
        if not env_key(key):return
        ident=identity("env_decl",[rid,key,source,origin])
        rec={"id":ident,"resource_id":rid,"key":key,"source_ref":source,"origin":origin}
        if rec not in declarations:declarations.append(rec)

    kube_refs=defaultdict(list); kube_mounts=[]; kube_env_refs=[]
    for f in base["configuration_inventory"]:
        if f["kind"] not in {"compose","kubernetes"} or f["status"]!="parsed_static_declarations":continue
        path=f["file"]
        try: yd=yaml_documents(files[path])
        except Exception:gaps["manifest_extension_parse_failed"]+=1;continue
        if f["kind"]=="compose":
            root=yd[0]; services=mapping(get(root,"services"))
            by_name={r["name"]:r for r in base["resources"] if r["kind"]=="compose_service" and r["configuration_file"]==path}
            volumes={}
            for name,(k,v) in sorted(mapping(get(root,"volumes")).items()):
                if safe_name(name):volumes[name]=extra("compose_named_volume",name,mark_ref(k,path),path)
            for name,r in sorted(by_name.items()):
                svc=services[name][1];rid=r["id"]
                build=get(svc,"build");ctx=scalar(build) or scalar(get(build,"context"))
                context=posixpath.normpath(posixpath.join(posixpath.dirname(path),ctx)) if ctx and not ctx.startswith("/") and ":" not in ctx and "$" not in ctx else None
                if context and (context==".." or context.startswith("../")):context=None
                cmd=get(svc,"command");ent=get(svc,"entrypoint")
                if cmd is not None or ent is not None:
                    chosen=ent if ent is not None else cmd
                    target=literal_target([scalar(n) for n in sequence(chosen)])
                    if target:launch_link(rid,target,mark_ref(chosen,path),context)
                    else:gaps["unsupported_compose_launch"]+=1
                elif r.get("build_recipe_id") in recipe_launch and get(build,"target") is None:
                    target,source=recipe_launch[r["build_recipe_id"]]
                    if target[0]=="module" or context is not None:launch_link(rid,target,source,context,"build_recipe_default_candidate")
                env=get(svc,"environment"); pairs=[]
                for key,(k,v) in mapping(env).items():pairs.append((key,scalar(v),mark_ref(k,path)))
                for item in sequence(env):
                    val=scalar(item)
                    if val is not None:
                        key,_,value=val.partition("=");pairs.append((key,value,mark_ref(item,path)))
                for key,val,source in pairs:
                    if not env_key(key):continue
                    declare(rid,key,source,"compose_environment")
                    # Bare words are hosts only for strictly named host settings;
                    # URLs also require a host/URL/DSN-shaped environment key.
                    if not re.search(r"(?:^|_)(?:HOST|HOSTNAME|URL|URI|DSN)$",key,re.I):continue
                    host=env_host(val)
                    match=[x for n,x in by_name.items() if n.lower()==host]
                    if len(match)==1 and match[0]["id"]!=rid:
                        edge(rid,match[0]["id"],"configured_service_hostname_candidate",source,"literal_configuration_match")
                for v in sequence(get(svc,"volumes")):
                    raw=scalar(v)
                    if raw is not None:
                        name,sep,_=raw.partition(":")
                        if not sep:continue
                    elif scalar(get(v,"type"))=="volume":name=scalar(get(v,"source"))
                    else:continue
                    if name in volumes:edge(rid,volumes[name],"declared_named_volume_mount",mark_ref(v,path))
                if get(svc,"env_file") is not None:gaps["compose_env_file_not_read"]+=1
        else:
            # Record non-topology objects from the same parser-accepted docs,
            # only names, kinds, namespace and declaration positions.
            for d in yd:
                kind=scalar(get(d,"kind")); meta=get(d,"metadata")
                name=safe_name(scalar(get(meta,"name"))); raw_ns=scalar(get(meta,"namespace"))
                ns=safe_name(raw_ns) if raw_ns is not None else None
                if not name or (raw_ns is not None and ns is None):continue
                source=mark_ref(d,path)
                if kind in {"Secret","ConfigMap","PersistentVolumeClaim"}:
                    if scalar(get(d,"apiVersion"))!="v1":continue
                    ident=extra("kubernetes_"+kind.lower(),name,source,ns)
                    kube_refs[(ns,kind,name)].append(ident)
                if kind not in WORKLOAD_KINDS:continue
                rid=stable_id("kube",path,kind,ns,name,d.start_mark.line)
                if rid not in nodes:continue
                spec,_=pod_parts(d,kind)
                for vol in sequence(get(spec,"volumes")):
                    for field,typ,key in (("persistentVolumeClaim","PersistentVolumeClaim","claimName"),("configMap","ConfigMap","name"),("secret","Secret","secretName")):
                        name=safe_name(scalar(get(get(vol,field),key)))
                        if name:kube_mounts.append((rid,ns,typ,name,mark_ref(vol,path)))
                for c in sequence(get(spec,"containers"))+sequence(get(spec,"initContainers")):
                    if not safe_name(scalar(get(c,"name"))):continue
                    cmd=get(c,"command")
                    if cmd is not None:
                        args=[scalar(v) for v in sequence(cmd)+sequence(get(c,"args"))]
                        target=literal_target(args)
                        if target:launch_link(rid,target,mark_ref(cmd,path))
                        else:gaps["unsupported_kubernetes_launch"]+=1
                    for item in sequence(get(c,"env")):
                        key=scalar(get(item,"name"))
                        if env_key(key):declare(rid,key,mark_ref(item,path),"kubernetes_environment")
                        vf=get(item,"valueFrom")
                        for field,typ in (("configMapKeyRef","ConfigMap"),("secretKeyRef","Secret")):
                            name=safe_name(scalar(get(get(vf,field),"name")))
                            if name:kube_env_refs.append((rid,ns,typ,name,mark_ref(item,path)))
                    for item in sequence(get(c,"envFrom")):
                        for field,typ in (("configMapRef","ConfigMap"),("secretRef","Secret")):
                            name=safe_name(scalar(get(get(item,field),"name")))
                            if name:kube_env_refs.append((rid,ns,typ,name,mark_ref(item,path)))
    for records,kind in ((kube_mounts,"declared_pod_volume_reference"),(kube_env_refs,"declared_environment_resource_reference")):
        for rid,ns,typ,name,source in records:
            targets=kube_refs[(ns,typ,name)]
            if len(targets)==1:edge(rid,targets[0],kind,source,"configuration_match_candidate")
            else:gaps["unresolved_or_ambiguous_kubernetes_reference"]+=1
    by_key=defaultdict(list)
    for a in access:by_key[a["key"]].append(a)
    # Link only reads in a component with a lexical launch match; no global
    # all-to-all name matching or claim that the setting is in its environment.
    launched=defaultdict(set)
    for rec in launch_records:
        if rec["module_id"]:launched[rec["resource_id"]].add(owners[rec["module_id"]])
    env_matches=[]
    for decl in declarations:
        for a in by_key[decl["key"]]:
            if a["access"]=="read" and a["component_id"] in launched[decl["resource_id"]]:
                if len(env_matches)>=MAX_LINKS:raise ValueError("Environment match budget exceeded")
                env_matches.append({"declaration_id":decl["id"],"source_access_id":a["id"],
                                    "evidence_tier":"key_and_launch_component_match_candidate"})
    # Keep unrelated source modules out of the topology while still retaining
    # all source environment observations in the catalog.
    used={x for e in links.values() for x in (e["source"],e["target"])}
    nodes={k:v for k,v in nodes.items() if v["kind"]!="source_module" or k in used}
    return {"schema_version":"2.7","source_snapshot":evidence["snapshot"],"graph_sha256":digest(graph),
            "deployment_status":base["status"],"runtime_verified":False,"semantic_claims_verified":False,
            "nodes":sorted(nodes.values(),key=lambda x:x["id"]),"relationships":sorted(links.values(),key=lambda x:x["id"]),
            "launch_candidates":sorted(launch_records,key=digest),"environment_declarations":sorted(declarations,key=lambda x:x["id"]),
            "source_environment_accesses":access,"environment_matches":sorted(env_matches,key=digest),
            "configuration_inventory":base["configuration_inventory"],"parse_warnings":base["warnings"],
            "coverage":{"indexed_components":len(components),"declared_resources":len(base["resources"]),
                        "build_recipes":len(base["build_recipes"]),"topology_nodes":len(nodes),
                        "relationship_candidates":len(links),"relationships_by_kind":dict(Counter(e["kind"] for e in links.values())),
                        "launch_candidates":len(launch_records),"matched_launches":sum(bool(x["module_id"]) for x in launch_records),
                        "environment_declarations":len(declarations),"source_environment_accesses":len(access),
                        "environment_matches":len(env_matches),"gaps":dict(gaps),"parse_warnings":len(base["warnings"])},
            "limitations":LIMITATIONS}

def attach_journeys(model,docs,journeys,effects):
    """Caller must have verified all upstream inputs against the source."""
    modules={f["id"]:f["module"] for f in docs["evidence"]["functions"]}
    owners={mid:c["id"] for c in docs["components"]["components"] for mid in c["module_ids"]}
    by_root={j["root_function_id"]:j for j in effects["journeys"]}
    records=[]
    for j in journeys["journeys"]:
        mid=modules[j["root_function_key"]]
        candidates=[]
        for launch in model["launch_candidates"]:
            lm=launch["module_id"]
            if lm and owners[lm]==owners[mid]:
                candidates.append({"resource_id":launch["resource_id"],"launch_module":lm,
                                   "source_ref":launch["source_ref"],
                                   "match":"same_indexed_module" if lm==mid else "same_logical_component_candidate"})
        e=by_root[j["root_function_id"]]
        records.append({"root_function_id":j["root_function_id"],"root_function_key":j["root_function_key"],
                        "launch_associations":candidates,"journey_effect_categories":e["coverage"]["categories"],
                        "journey_effect_count":e["coverage"]["effect_observations"],
                        "unresolved_journey_calls":e["coverage"]["unresolved_journey_call_sites"],
                        "note":"Effects belong to the static journey; no particular container, volume, database or network destination is proven."})
    model["journey_context"]={"journey_sha256":digest(journeys),"effects_sha256":digest(effects),"operations":records}
    model["coverage"]["journeys_with_launch_associations"]=sum(bool(x["launch_associations"]) for x in records)
    return model

def dot(model):
    q=lambda s:json.dumps(str(s),ensure_ascii=False)
    used={i for e in model["relationships"] for i in (e["source"],e["target"])}
    lines=['digraph infrastructure {','  graph [rankdir=LR, bgcolor="white", pad=0.25, label="Declared infrastructure and source bindings (runtime not verified)", labelloc=t, fontname="Helvetica"];',
           '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, margin=0.16];',
           '  edge [fontname="Helvetica", fontsize=9, color="#64748b"];']
    for n in model["nodes"]:
        kind=n["kind"]
        # Keep unlinked components in the HTML inventory, not disconnected graph clutter.
        if kind=="logical_component" and n["id"] not in used:continue
        fill="#e0e7ff" if kind in {"source_module","logical_component"} else "#dcfce7" if "volume" in kind or "claim" in kind else "#e0f2fe"
        lines.append(f'  {q(n["id"])} [label={q(n["label"]+chr(10)+kind.replace("_"," "))}, fillcolor={q(fill)}, color="#94a3b8"];')
    for e in model["relationships"]:
        style="dashed" if "candidate" in e["kind"] or e["evidence_tier"]=="lexical_source_match" else "solid"
        lines.append(f'  {q(e["source"])} -> {q(e["target"])} [label={q(e["kind"].replace("_"," "))}, style={style}];')
    if not any(n["kind"]!="logical_component" for n in model["nodes"]):
        lines.append('  empty [label="No supported infrastructure declarations established", fillcolor="#fef3c7"];')
    return "\n".join(lines+["}",""])

def explorer(m):
    esc=lambda x:html.escape(str(x),quote=True)
    ns={n["id"]:n for n in m["nodes"]}; out=[]
    def loc(r):
        return esc((r["file"]+(":"+str(r["start_line"]) if "start_line" in r else "")) if r else "Logical grouping")
    def label(i):return esc(ns[i]["label"])
    out.append('<header><h1>Infrastructure &amp; deployment</h1><p>Declared resources, launch matches and configuration dependencies. Runtime not verified.</p><p class="status">'+esc(m["deployment_status"].replace("_"," "))+'</p><div class="metrics">')
    for k in ("declared_resources","build_recipes","relationship_candidates","matched_launches","environment_matches"):
        out.append(f'<div><strong>{m["coverage"][k]}</strong><small>{esc(k.replace("_"," "))}</small></div>')
    out.append('</div><nav><a href="#topology">Topology</a><a href="#launch">Launch bindings</a><a href="#env">Configuration</a><a href="#journeys">Operations</a><a href="#limits">Coverage</a> · <a href="infrastructure.dot">Graph source</a></nav></header>')
    out.append('<section id="topology"><h2>Declared topology</h2><p>Each arrow is typed and traceable to its source. Dashed borders indicate candidate matches. Graphviz source is available above; render it locally for a full diagram.</p>')
    for e in m["relationships"]:
        cls="candidate" if e["evidence_tier"] in {"configuration_match_candidate","literal_configuration_match","lexical_source_match"} else ""
        out.append(f'<div class="edge {cls}"><div class="node"><b>{label(e["source"])}</b><small>{esc(ns[e["source"]]["kind"])}</small></div><div class="arrow">→<small>{esc(e["kind"].replace("_"," "))}<br>{loc(e["source_ref"])}</small></div><div class="node"><b>{label(e["target"])}</b><small>{esc(ns[e["target"]]["kind"])}</small></div></div>')
    if not m["relationships"]:out.append("<p>No supported infrastructure relationships found.</p>")
    out.append('<h3>Resource inventory</h3>')
    for n in m["nodes"]:
        if n["kind"] in {"logical_component","source_module"}:continue
        out.append(f'<details><summary><b>{esc(n["label"])}</b> · {esc(n["kind"])}<small>{loc(n["source_ref"])}</small></summary><pre>{esc(json.dumps(n["details"],indent=2))}</pre></details>')
    out.append('</section><section id="launch"><h2>Source launch bindings</h2><p>Exact lexical matches only; packaging/runtime import resolution is not established.</p>')
    for x in m["launch_candidates"]:
        out.append(f'<p><b>{label(x["resource_id"])}</b> → {esc(x["target"])} · {esc(x["status"])}<small>{loc(x["source_ref"])} · {esc(x["mode"])}</small></p>')
    if not m["launch_candidates"]:out.append("<p>No supported literal launch command matched for inspection.</p>")
    out.append('</section><section id="env"><h2>Configuration dependencies</h2><p>Environment names only. No values or credentials retained.</p>')
    d={x["id"]:x for x in m["environment_declarations"]}; a={x["id"]:x for x in m["source_environment_accesses"]}
    for x in m["environment_matches"]:
        u=d[x["declaration_id"]];v=a[x["source_access_id"]]
        out.append(f'<div class="edge candidate"><div class="node"><b>{label(u["resource_id"])}</b><small>{esc(u["key"])} · {loc(u["source_ref"])}</small></div><div class="arrow">→<small>key + component match</small></div><div class="node"><b>{esc(v["module_id"])}</b><small>{loc(v["source_ref"])}</small></div></div>')
    if not m["environment_matches"]:out.append("<p>No environment name match within a launch-associated component.</p>")
    for title,records in (("All declared keys",m["environment_declarations"]),("Source environment observations",m["source_environment_accesses"])):
        out.append(f'<details><summary>{title} ({len(records)})</summary><ul>')
        for r in records:out.append(f'<li>{esc(r["key"])} · {label(r["resource_id"]) if "resource_id" in r else esc(r["module_id"])} · {loc(r["source_ref"])}</li>')
        out.append('</ul></details>')
    out.append('</section><section id="journeys"><h2>Operation deployment context</h2>')
    if "journey_context" not in m:out.append("<p>Run with optional V2.3–V2.6 artifacts to associate operation journeys with launch targets.</p>")
    for j in m.get("journey_context",{}).get("operations",[]):
        out.append(f'<details><summary><b>{esc(j["root_function_key"])}</b><small>{j["journey_effect_count"]} effect observations · {j["unresolved_journey_calls"]} unresolved call sites</small></summary><ul>')
        for x in j["launch_associations"]:out.append(f'<li>{label(x["resource_id"])} · {esc(x["match"])} · {loc(x["source_ref"])}</li>')
        if not j["launch_associations"]:out.append("<li>No source launch association established.</li>")
        out.append('<li>'+esc(j["note"])+'</li></ul><pre>'+esc(json.dumps(j["journey_effect_categories"],indent=2))+'</pre></details>')
    out.append('</section><section id="limits"><h2>Coverage &amp; limitations</h2><pre>'+esc(json.dumps(m["coverage"],indent=2))+'</pre><ul>'+''.join('<li>'+esc(x)+'</li>' for x in m["limitations"])+'</ul></section>')
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CodeMap infrastructure</title><style>
*{box-sizing:border-box}body{background:#f4f7fa;color:#18283e;font:15px/1.55 system-ui,sans-serif;margin:0}main{max-width:1150px;margin:auto;padding:24px}header,section{background:white;border:1px solid #d8e2eb;border-radius:14px;padding:24px;margin:0 0 20px}h1{font-size:34px;line-height:1.15;margin:0}h2{margin-top:0}a{color:#17609a}nav{display:flex;flex-wrap:wrap;gap:14px}.metrics{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0}.metrics div{flex:1;padding:10px;background:#eef5fb;border-radius:8px;min-width:120px}.metrics strong{font-size:27px;display:block}small{display:block;color:#50657e;overflow-wrap:anywhere;font-size:12px}.status{color:#17556b;font-weight:bold}.edge{display:grid;grid-template-columns:minmax(0,1fr) minmax(120px,1fr) minmax(0,1fr);gap:8px;align-items:center;border:1px solid #dbe3ed;border-radius:10px;padding:10px;margin:8px 0}.candidate{border-style:dashed}.node{padding:10px;border-radius:8px;background:#f0f5fc;overflow-wrap:anywhere}.arrow{text-align:center;color:#17609a;font-size:22px}details{border:1px solid #dbe3ed;border-radius:8px;padding:10px;margin:8px 0}summary{cursor:pointer;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eff4fa;padding:12px;border-radius:6px}li{overflow-wrap:anywhere}@media(max-width:620px){main{padding:10px}header,section{padding:14px}.edge{grid-template-columns:1fr}.arrow{font-size:16px}h1{font-size:25px}}
</style></head><body><main>'''+''.join(out)+'</main></body></html>'

def quality(model):
    return {"status":"passed_with_warnings" if model["parse_warnings"] or model["coverage"]["gaps"] else "passed",
            "runtime_verified":False,"semantic_claims_verified":False,
            "model_sha256":digest(model),"coverage":model["coverage"],
            "checks":["snapshot_identity","deterministic_infrastructure_reconstruction","typed_relationship_endpoints","output_reconstruction"],
            "additional_llm_requests":0}

def verify_model(ing,docs,graph,model,journeys=None,effects=None):
    expected=build_model(ing,docs,graph)
    if journeys is not None:attach_journeys(expected,docs,journeys,effects)
    if digest(expected)!=digest(model):raise ValueError("Infrastructure model differs from deterministic reconstruction")
    return quality(model)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest="command",required=True)
    required=("source","run-dir","graph","output-dir"); optional=("resolution-dir","journey-dir","flow-dir","effects-dir")
    for name in ("build","verify"):
        a=sub.add_parser(name)
        for flag in required:a.add_argument("--"+flag,type=Path,required=True)
        for flag in optional:a.add_argument("--"+flag,type=Path)
        a.add_argument("--include-tests",action="store_true")
    a=p.parse_args(argv)
    try:
        optional_dirs=[getattr(a,flag.replace("-","_")) for flag in optional]
        if any(optional_dirs) and not all(optional_dirs):raise ValueError("Supply all four optional V2 artifact directories together")
        if not a.source.is_dir():raise ValueError("Use exact local source checkout")
        out=a.output_dir.resolve()
        inputs=[a.source,a.run_dir,a.graph.parent]+[x for x in optional_dirs if x]
        if any(out==x.resolve() or x.resolve() in out.parents for x in inputs):raise ValueError("Choose output outside input directories")
        if a.command=="build" and out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("Choose fresh empty output directory")
        from src.ingest import CodeIngestor
        from src.architecture_pipeline import TEST_IGNORE_PATTERNS
        ing=CodeIngestor(ignore_patterns=set() if a.include_tests else TEST_IGNORE_PATTERNS).ingest(str(a.source))
        docs,names=load_models(a.run_dir/"codemap"); g=read(a.graph); audit(g,docs,names)
        j=e=None
        if all(optional_dirs):
            from .call_resolution import verify as vr
            from .operation_journeys import verify_model as vj
            from .interprocedural_dataflow import verify_model as vf
            from .state_effects import verify_model as ve
            r=read(a.resolution_dir/"resolution_model.json");c=read(a.resolution_dir/"enhanced_capability_model.json")
            j=read(a.journey_dir/"operation_journeys.json");d=read(a.flow_dir/"interprocedural_dataflow.json");e=read(a.effects_dir/"state_effects.json")
            vr(ing,docs,g,r,c);vj(ing,docs,g,r,c,j);vf(ing,docs,g,r,c,j,d);ve(ing,docs,g,r,c,j,d,e)
        if a.command=="build":
            m=build_model(ing,docs,g)
            if j is not None:attach_journeys(m,docs,j,e)
            qr=verify_model(ing,docs,g,m,j,e);out.mkdir(parents=True,exist_ok=True)
            write(out/"infrastructure_model.json",m);write(out/"infrastructure_quality.json",qr)
            (out/"infrastructure.dot").write_text(dot(m),encoding="utf-8")
            (out/"infrastructure_explorer.html").write_text(explorer(m),encoding="utf-8")
        else:
            m=read(out/"infrastructure_model.json");qr=verify_model(ing,docs,g,m,j,e)
            if read(out/"infrastructure_quality.json")!=qr or (out/"infrastructure.dot").read_text(encoding="utf-8")!=dot(m) or (out/"infrastructure_explorer.html").read_text(encoding="utf-8")!=explorer(m):
                raise ValueError("Saved report or explorer does not match model")
        print(json.dumps(qr,indent=2));return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError) as exc:
        # Do not print arbitrary YAML or manifest snippets embedded in errors.
        print("Infrastructure analysis failed: "+type(exc).__name__,file=sys.stderr)
        if isinstance(exc,ValueError) and not hasattr(exc,"problem_mark"):print(str(exc),file=sys.stderr)
        return 1
if __name__=="__main__":raise SystemExit(main())

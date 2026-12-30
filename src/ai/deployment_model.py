"""CodeMap Stage 10: inspect deployment declarations without executing code.

Supports a bounded subset of Dockerfiles, Compose and Kubernetes manifests.
All deployment records are static declarations, not observations of a live system.
Uses the exact ingested source snapshot. No LLM, network calls, or shell execution
other than the existing repository ingestion CLI.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re

from .architecture_evidence import is_config, read_json
from .architecture_views import TEST_IGNORES
from .workflow_model import check_snapshots

COMPOSE_NAMES = {"compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml"}
WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "Pod", "ReplicaSet"}
KUBE_KINDS = WORKLOAD_KINDS | {"Service", "Ingress", "NetworkPolicy", "Secret", "ConfigMap",
                              "PersistentVolumeClaim", "Namespace", "ServiceAccount"}
OFFICIAL_IMAGES = {
    "postgres": ("PostgreSQL", "postgresql"), "redis": ("Redis", "redis"),
    "mysql": ("MySQL", "mysql"), "mariadb": ("MariaDB", "mariadb"),
    "mongo": ("MongoDB", "mongodb"), "nginx": ("NGINX", "nginx"),
    "rabbitmq": ("RabbitMQ", "rabbitmq"), "memcached": ("Memcached", "memcached"),
    "traefik": ("Traefik", "traefik"),
}
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
# Only ordinary image references, not arbitrary strings or interpolations.
IMAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:-]{0,254}(?:@sha256:[a-fA-F0-9]{64})?\Z")
MAX_YAML_BYTES = 2_000_000
MAX_DOCUMENTS = 100
MAX_RESOURCES_PER_FILE = 300

# Exact lexical call candidates, not import-only capability claims. Client
# constructors may be lazy and do not prove any actual remote connection.
INTEGRATION_APIS = {
    **{f"{library}.{method}": "outbound_http_call"
       for library in ("requests","httpx")
       for method in ("get","post","put","patch","delete","head","options","request")},
    "urllib.request.urlopen":"outbound_http_call",
    "sqlite3.connect":"sqlite_connection_candidate",
    "psycopg.connect":"database_connection_candidate",
    "psycopg2.connect":"database_connection_candidate",
    "pymysql.connect":"database_connection_candidate",
    "mysql.connector.connect":"database_connection_candidate",
    "sqlalchemy.create_engine":"database_engine_configuration",
    "redis.Redis":"cache_client_configuration",
    "redis.from_url":"cache_client_configuration",
    "pymongo.MongoClient":"database_client_configuration",
    "kafka.KafkaProducer":"message_client_configuration",
    "kafka.KafkaConsumer":"message_client_configuration",
    "pika.BlockingConnection":"message_connection_candidate",
    "boto3.client":"cloud_client_configuration",
    "boto3.resource":"cloud_client_configuration",
}


def safe_name(value):
    return value if isinstance(value,str) and IDENTIFIER.fullmatch(value) else None


def safe_image(value):
    if not isinstance(value,str) or not IMAGE.fullmatch(value) or "://" in value:
        return None
    return value


def tech_hint(image):
    if not image:
        return None
    name = image.split("@",1)[0]
    name = name.rsplit(":",1)[0] if ":" in name.rsplit("/",1)[-1] else name
    for prefix in ("docker.io/library/","library/","docker.io/"):
        if name.startswith(prefix):
            name=name[len(prefix):]
            break
    match=OFFICIAL_IMAGES.get(name)
    return {"name":match[0],"icon_key":match[1],"status":"official_image_name_candidate"} if match else None


def ref(path, line, end=None):
    return {"file":path,"start_line":int(line),"end_line":int(end or line)}


def stable_id(*parts):
    return "DEP_"+hashlib.sha256("\0".join(str(p) for p in parts).encode()).hexdigest()[:16]


def is_dockerfile(path):
    name=PurePosixPath(path).name.lower()
    return name in {"dockerfile","containerfile"} or name.startswith(("dockerfile.","containerfile.")) or name.endswith(".dockerfile")


def is_compose(path):
    name=PurePosixPath(path).name.lower()
    return name in COMPOSE_NAMES or (name.startswith(("compose.","docker-compose.")) and name.endswith((".yaml",".yml")))


def path_in_repo(parent, raw, inventory):
    """Resolve only a literal repository-relative path; never open filesystem paths."""
    if not isinstance(raw,str) or not raw or "\\" in raw or raw.startswith("/") or ":" in raw or "$" in raw:
        return None
    candidate=posixpath.normpath(posixpath.join(parent,raw))
    if candidate==".." or candidate.startswith("../") or candidate.startswith("/"):
        return None
    return candidate if candidate in inventory else None


def numeric_port(value):
    if isinstance(value,str) and value.isascii() and value.isdigit() and len(value)<=5:
        port=int(value)
        if 1<=port<=65535:
            return port
    return None


def dockerfile(path, text):
    """Read only recognized instructions. Never retain RUN/CMD contents."""
    stages=[]; exposed=[]; launches=[]
    continued=False; partial=False
    for n,line in enumerate(text.splitlines(),1):
        stripped=line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # Avoid interpreting continuation payloads as new instructions.
        if continued or stripped.endswith("\\"):
            continued=stripped.endswith("\\")
            partial=True
            continue
        # Here-doc payload can contain instruction-like text. Stop rather
        # than pretending to support an entire Dockerfile grammar.
        if "<<" in stripped:
            partial=True
            break
        match=re.match(r"([A-Za-z]+)\s+(.*)",stripped)
        if not match:
            continue
        instruction,value=match.group(1).upper(),match.group(2)
        if instruction=="FROM":
            tokens=value.split()
            # Skip optional --platform; only literal images are retained.
            tokens=[t for t in tokens if not t.startswith("--")]
            if tokens:
                image=safe_image(tokens[0])
                alias=safe_name(tokens[2]) if len(tokens)>=3 and tokens[1].upper()=="AS" else None
                stages.append({"image":image,"stage":alias,
                               "source_ref":ref(path,n)})
        elif instruction=="EXPOSE":
            for token in value.split():
                number,_,protocol=token.partition("/")
                port=numeric_port(number)
                if port and (not protocol or protocol in {"tcp","udp"}):
                    exposed.append({"container_port":port,"protocol":protocol or "tcp",
                                    "source_ref":ref(path,n)})
        elif instruction in {"CMD","ENTRYPOINT"}:
            launches.append({"instruction":instruction,"source_ref":ref(path,n)})
    return {"id":stable_id("build",path),"kind":"container_build_recipe","name":path,
            "source_ref":ref(path,1),"stages":stages,"exposed_port_declarations":exposed,
            "launch_instructions":launches,"parse_status":"partial" if partial else "simple_instructions_parsed",
            "runtime_observed":False}


# YAML is parsed into a syntax tree with BaseLoader, not instantiated objects.
# These helpers only inspect a fixed set of keys; they do not expand merges,
# traverse arbitrary aliases, or retain credentials, commands, env or Secret data.
def mapping(node):
    import yaml
    if not isinstance(node,yaml.MappingNode):
        return {}
    result={}
    for key,value in node.value:
        name=scalar(key)
        if name is not None:
            if name in result:
                raise ValueError("Duplicate YAML mapping key")
            result[name]=(key,value)
    return result


def get(node,key):
    pair=mapping(node).get(key)
    return pair[1] if pair else None


def key_ref(node,key,path):
    pair=mapping(node).get(key)
    return mark_ref(pair[0] if pair else node,path)


def scalar(node):
    import yaml
    return node.value if isinstance(node,yaml.ScalarNode) else None


def sequence(node):
    import yaml
    return node.value if isinstance(node,yaml.SequenceNode) else []


def mark_ref(node,path):
    return ref(path,node.start_mark.line+1) if node is not None else ref(path,1)


def yaml_documents(text):
    import yaml
    if len(text.encode("utf-8"))>MAX_YAML_BYTES:
        raise ValueError("YAML size limit exceeded")
    # BaseLoader does not instantiate application-specific Python objects.
    documents=[]
    for node in yaml.compose_all(text,Loader=yaml.BaseLoader):
        if len(documents)>=MAX_DOCUMENTS:
            raise ValueError("YAML document limit exceeded")
        if node is not None:
            documents.append(node)
    return documents


def compose_port(node,path):
    value=scalar(node)
    if value is not None:
        body,_,protocol=value.partition("/")
        # Accept simple literal port declarations only; skip ranges/templates.
        parts=body.rsplit(":",2)
        target=numeric_port(parts[-1])
        published=numeric_port(parts[-2]) if len(parts)>1 else None
        if not target or (len(parts)>1 and not published):
            return None
    else:
        target=numeric_port(scalar(get(node,"target")))
        published=numeric_port(scalar(get(node,"published")))
        protocol=scalar(get(node,"protocol"))
        if not target:
            return None
    if protocol not in {None,"","tcp","udp","sctp"}:
        return None
    return {"container_port":target,"published_port":published,"protocol":protocol or "tcp",
            "source_ref":mark_ref(node,path),"public_access_verified":False}


def parse_compose(path,docs,inventory,build_by_path):
    services=[]; links=[]; networks=[]
    if len(docs)!=1:
        raise ValueError("Expected a single Compose document")
    root=docs[0]
    svc_map=mapping(get(root,"services"))
    if len(svc_map)>MAX_RESOURCES_PER_FILE:
        raise ValueError("Compose service limit exceeded")
    for name,(key,node) in sorted(svc_map.items()):
        if not safe_name(name) or not mapping(node):
            continue
        image=safe_image(scalar(get(node,"image")))
        build=get(node,"build")
        context=scalar(build) if scalar(build) is not None else scalar(get(build,"context"))
        docker_name=scalar(get(build,"dockerfile")) or "Dockerfile"
        build_ref=None
        if context is not None and isinstance(context,str) and not context.startswith("/") and ":" not in context and "$" not in context and "\\" not in context:
            cfg_parent=posixpath.dirname(path)
            context_path=posixpath.normpath(posixpath.join(cfg_parent,context))
            resolved=path_in_repo(context_path,docker_name,inventory)
            if resolved in build_by_path:
                build_ref=build_by_path[resolved]["id"]
        ports=[p for n in sequence(get(node,"ports")) if (p:=compose_port(n,path))]
        deps=get(node,"depends_on")
        if sequence(deps):
            dependencies=[(scalar(n),mark_ref(n,path)) for n in sequence(deps)]
        else:
            dependencies=[(d,mark_ref(k,path)) for d,(k,v) in mapping(deps).items()]
        network_node=get(node,"networks")
        net_list=[scalar(n) for n in sequence(network_node)] or list(mapping(network_node))
        ident=stable_id("compose",path,name)
        services.append({"id":ident,"name":name,"kind":"compose_service",
                         "source_ref":mark_ref(key,path),"configuration_file":path,"image":image,
                         "technology_hint":tech_hint(image),"build_declared":build is not None,
                         "build_recipe_id":build_ref,"ports":ports,
                         "network_names":sorted({x for x in net_list if safe_name(x)}),
                         "runtime_observed":False})
        if build_ref:
            links.append({"source":ident,"target":build_ref,"kind":"declared_build_recipe",
                          "source_ref":key_ref(node,"build",path),"runtime_observed":False})
        for dep,source in dependencies:
            if safe_name(dep) and dep in svc_map and mapping(svc_map[dep][1]):
                links.append({"source":ident,"target":stable_id("compose",path,dep),
                              "kind":"declared_startup_dependency","source_ref":source,
                              "note":"Compose depends_on does not establish a network or RPC/data relationship.",
                              "runtime_observed":False})
    for name,(key,node) in sorted(mapping(get(root,"networks")).items()):
        if not safe_name(name):
            continue
        nid=stable_id("compose_network",path,name)
        networks.append({"id":nid,"name":name,"kind":"compose_network",
                         "source_ref":mark_ref(key,path),"runtime_observed":False})
        for s in services:
            if name in s["network_names"]:
                links.append({"source":s["id"],"target":nid,"kind":"declared_network_membership",
                              "source_ref":key_ref(svc_map[s["name"]][1],"networks",path),
                              "runtime_observed":False})
    # Remove links whose declarations were skipped.
    allowed={x["id"] for x in services+networks}|{x["id"] for x in build_by_path.values()}
    return services,networks,[l for l in links if l["source"] in allowed and l["target"] in allowed]


def labels(node):
    """Use labels internally for selector matching; do not serialize values."""
    pairs=mapping(node)
    if any(k=="<<" or scalar(n) is None for k,(_,n) in pairs.items()):
        return {}
    return {k:scalar(n) for k,(_,n) in pairs.items()}


def pod_parts(node,kind):
    spec=get(node,"spec")
    if kind=="Pod":
        return spec,get(node,"metadata")
    if kind=="CronJob":
        spec=get(get(spec,"jobTemplate"),"spec")
    template=get(spec,"template")
    return get(template,"spec"),get(template,"metadata")


def kube_containers(pod_spec,path):
    results=[]
    for node in sequence(get(pod_spec,"containers")):
        name=safe_name(scalar(get(node,"name")))
        image=safe_image(scalar(get(node,"image")))
        if not name:
            continue
        ports=[]
        for port in sequence(get(node,"ports")):
            target=numeric_port(scalar(get(port,"containerPort")))
            protocol=scalar(get(port,"protocol")) or "TCP"
            if target and protocol in {"TCP","UDP","SCTP"}:
                ports.append({"container_port":target,"protocol":protocol.lower(),"source_ref":mark_ref(port,path)})
        results.append({"name":name,"image":image,"technology_hint":tech_hint(image),
                        "ports":ports,"source_ref":mark_ref(node,path)})
    return results


def parse_kube(path,docs):
    records=[]; selectors=[]; backends=[]; workloads=[]; non_topology=[]
    for node in docs:
        version=scalar(get(node,"apiVersion"))
        kind=scalar(get(node,"kind"))
        if not version or kind not in KUBE_KINDS or not re.fullmatch(r"(?:[a-z0-9.-]+/)?v[0-9]+(?:alpha[0-9]+|beta[0-9]+)?",version):
            continue
        api_group=version.rpartition("/")[0]
        expected_groups = (
            {"batch"} if kind in {"Job","CronJob"} else
            {"apps","extensions"} if kind in WORKLOAD_KINDS-{"Pod","Job","CronJob"} else
            {"networking.k8s.io","extensions"} if kind in {"Ingress","NetworkPolicy"} else {""}
        )
        if api_group not in expected_groups:
            continue
        if kind not in WORKLOAD_KINDS|{"Service","Ingress"}:
            # Never retain Secret data or ConfigMap key/values.
            non_topology.append({"kind":kind,"source_ref":key_ref(node,"kind",path)})
            continue
        metadata=get(node,"metadata")
        name=safe_name(scalar(get(metadata,"name")))
        raw_ns=scalar(get(metadata,"namespace"))
        namespace=safe_name(raw_ns) if raw_ns is not None else None
        if not name or (raw_ns is not None and namespace is None):
            continue
        ident=stable_id("kube",path,kind,namespace,name,node.start_mark.line)
        record={"id":ident,"name":name,"kind":"kubernetes_"+kind.lower(),
                "resource_kind":kind,"namespace":namespace,
                "source_ref":mark_ref(node,path),"configuration_file":path,
                "runtime_observed":False}
        spec=get(node,"spec")
        if kind in WORKLOAD_KINDS:
            pod_spec,pod_meta=pod_parts(node,kind)
            record["containers"]=kube_containers(pod_spec,path)
            # Use labels only for static service selector matching.
            workloads.append((record,labels(get(pod_meta,"labels"))))
        elif kind=="Service":
            explicit=scalar(get(spec,"type"))
            record["service_type"]=explicit if explicit in {"ClusterIP","NodePort","LoadBalancer","ExternalName"} else None
            record["ports"]=[]
            for p in sequence(get(spec,"ports")):
                port=numeric_port(scalar(get(p,"port")))
                target=scalar(get(p,"targetPort"))
                if port:
                    record["ports"].append({"port":port,"target_port":numeric_port(target) or (safe_name(target) if target and re.search(r"[A-Za-z]",target) else None),
                                            "source_ref":mark_ref(p,path)})
            sel=labels(get(spec,"selector"))
            if sel:
                selectors.append((record,sel,key_ref(spec,"selector",path)))
        elif kind=="Ingress":
            # v1 service backends only; no hostnames or TLS secrets retained.
            candidates=[get(spec,"defaultBackend")]
            for rule in sequence(get(spec,"rules")):
                for http_path in sequence(get(get(rule,"http"),"paths")):
                    candidates.append(get(http_path,"backend"))
            for backend in candidates:
                svc=get(backend,"service")
                service_name=safe_name(scalar(get(svc,"name")))
                if service_name:
                    backends.append((record,service_name,key_ref(svc,"name",path)))
        records.append(record)
    return records,selectors,backends,workloads,non_topology


def kube_relationships(selectors,backends,workloads,records):
    links=[]
    for service,selector,source in selectors:
        for workload,pod_labels in workloads:
            if service["namespace"]==workload["namespace"] and selector and all(pod_labels.get(k)==v for k,v in selector.items()):
                links.append({"source":service["id"],"target":workload["id"],
                              "kind":"service_selector_match_candidate","source_ref":source,
                              "target_source_ref":workload["source_ref"],
                              "note":"Matching declared selectors and pod template labels; actual endpoint membership is not verified.",
                              "runtime_observed":False})
    for ingress,name,source in backends:
        matches=[r for r in records if r["resource_kind"]=="Service" and r["name"]==name
                 and r["namespace"]==ingress["namespace"]]
        if len(matches)==1:
            links.append({"source":ingress["id"],"target":matches[0]["id"],"kind":"declared_ingress_backend",
                          "source_ref":source,"runtime_observed":False})
    return links


def launch_contexts(evidence,component):
    """Deduplicate source entry declarations; never call these running processes."""
    groups=defaultdict(list)
    for entry in evidence.get("entry_points",[]):
        # A request handler or background task is not a process launch.
        if entry.get("framework") and entry.get("resolution_status") != "bootstrap_declaration":
            continue
        key=entry.get("function_id") or (entry.get("target"),(entry.get("source") or {}).get("file"))
        groups[key].append(entry)
    contexts=[]
    for entries in groups.values():
        first=entries[0]
        fid=first.get("function_id")
        owners=[c["id"] for c in component.get("components",[]) if (fid and fid in c.get("function_ids",[])) or
                first.get("declaring_module") in c.get("module_ids",[])]
        contexts.append({"id":stable_id("launch",fid or first.get("target"),(first.get("source") or {}).get("file")),
                         "kind":"source_entry_point","function_id":fid,
                         "target":first.get("target"),"component_ids":owners,
                         "declarations":[{"kind":e.get("kind"),"name":e.get("name"),"source_ref":e.get("source")}
                                          for e in entries],
                         "runtime_observed":False})
    return contexts


def source_integrations(evidence,component):
    """Join existing lexical call evidence to exact module import aliases.

    No arguments, URLs, DSNs or credentials are inspected. Module-level import
    aliases cannot prove that a name was not shadowed at runtime.
    """
    functions={f["id"]:f for f in evidence.get("functions",[])}
    imports={(i.get("module"),i.get("binding")):i for i in evidence.get("imports",[])
             if i.get("kind") in {"standard_library","unresolved_or_third_party_candidate"}}
    owners={fid:c["id"] for c in component.get("components",[]) for fid in c.get("function_ids",[])}
    groups={}
    for call in evidence.get("call_sites",[]):
        if call.get("callee_id") or call.get("status") not in {"standard_library","unresolved_or_third_party_candidate"}:
            continue
        caller=call.get("caller_id")
        function=functions.get(caller)
        if not function:
            continue
        root,_,tail=(call.get("callee_expression") or "").partition(".")
        binding=imports.get((function.get("module"),root))
        if not binding:
            continue
        api=".".join(x for x in (binding.get("import_module"),binding.get("import_symbol"),tail) if x)
        category=INTEGRATION_APIS.get(api)
        if not category:
            continue
        key=(caller,api)
        if key not in groups:
            groups[key]={"id":stable_id("source_integration",caller,api),
                         "kind":category,"api":api,"function_id":caller,
                         "component_id":owners.get(caller),
                         "import_source_ref":binding.get("source"),"call_source_refs":[],
                         "status":"lexical_api_call_candidate","runtime_observed":False}
        source=call.get("source")
        if source and source not in groups[key]["call_source_refs"]:
            groups[key]["call_source_refs"].append(source)
    return sorted(groups.values(),key=lambda g:(g["function_id"],g["api"]))


def build_deployment_model(ingestion,evidence,profile,component,*,dataflow=None,output_path=None):
    digest=check_snapshots(ingestion,evidence,profile,component)
    if dataflow is not None:
        if dataflow.get("schema_version")!="1.0":
            raise ValueError("Unsupported data-flow schema")
        if (dataflow.get("evidence_snapshot") or {}).get("ingested_file_digest")!=digest:
            raise ValueError("Data-flow/source snapshot mismatch")
    files={}
    for f in ingestion.files:
        path=PurePosixPath(str(f.relative_path)).as_posix()
        if path.startswith("/") or ".." in PurePosixPath(path).parts or not isinstance(f.content,str):
            continue
        files[path]=f.content
    inventory=set(files)
    build_by_path={path:dockerfile(path,content) for path,content in sorted(files.items()) if is_dockerfile(path)}
    candidates=[]; resources=[]; networks=[]; links=[]; warnings=[]
    kube_records=[]; kube_selectors=[]; kube_backends=[]; kube_workloads=[]
    for path,text in sorted(files.items()):
        name=PurePosixPath(path).name.lower()
        if path in build_by_path:
            candidates.append({"file":path,"kind":"dockerfile","status":build_by_path[path]["parse_status"]})
            continue
        # Avoid parsing arbitrary YAML, CI data, env files or arbitrary secret values.
        ci=".github/workflows/" in path or name in {"jenkinsfile",".gitlab-ci.yml","azure-pipelines.yml"}
        compose=is_compose(path)
        kube=name.endswith((".yaml",".yml")) and bool(re.search(r"(?m)^\s*apiVersion\s*:",text)) and bool(re.search(r"(?m)^\s*kind\s*:",text))
        if ci:
            candidates.append({"file":path,"kind":"ci_configuration","status":"inventory_only"})
            continue
        if compose or kube:
            category="compose" if compose else "kubernetes"
            try:
                docs=yaml_documents(text)
                if compose:
                    r,n,l=parse_compose(path,docs,inventory,build_by_path)
                    resources.extend(r); networks.extend(n); links.extend(l)
                    candidates.append({"file":path,"kind":category,"status":"parsed_static_declarations","resources":len(r)})
                else:
                    r,s,b,w,other=parse_kube(path,docs)
                    kube_records.extend(r); kube_selectors.extend(s); kube_backends.extend(b); kube_workloads.extend(w)
                    candidates.append({"file":path,"kind":category,"status":"parsed_static_declarations",
                                       "resources":len(r),"non_topology_declarations":other})
            except ImportError:
                candidates.append({"file":path,"kind":category,"status":"parser_unavailable"})
                warnings.append({"file":path,"reason":"Install PyYAML to inspect YAML configuration."})
            except Exception as err:
                # Never serialize parser exceptions with raw manifest snippets.
                candidates.append({"file":path,"kind":category,"status":"unparsed_or_unsupported"})
                warnings.append({"file":path,"reason":f"{type(err).__name__}: bounded manifest parsing failed"})
            continue
        if is_config(path) or name.endswith(".service"):
            packaging=name in {"pyproject.toml","package.json","pom.xml","go.mod"} or name.startswith("requirements")
            candidates.append({"file":path,"kind":"packaging" if packaging else "other_configuration",
                               "status":"inventory_only"})
    resources.extend(kube_records)
    links.extend(kube_relationships(kube_selectors,kube_backends,kube_workloads,kube_records))
    recipes=list(build_by_path.values())
    contexts=launch_contexts(evidence,component)
    integrations=source_integrations(evidence,component)
    io=[]
    if dataflow:
        for item in dataflow.get("lineage",{}).get("items",[]):
            if item.get("kind") in {"external_input","external_output","external_unknown"}:
                io.append({"name":item["name"],"kind":item["kind"],"source_refs":item.get("refs",[]),
                           "status":"static_io_candidate","runtime_observed":False})
    if resources:
        status="deployment_declarations_found"
    elif recipes:
        status="container_build_recipe_found"
    else:
        status="not_established"
    document={"schema_version":"1.0","evidence_snapshot":evidence["snapshot"],
              "status":status,"runtime_verified":False,
              "system_type":profile.get("profile",{}).get("primary_system_type"),
              "launch_contexts":contexts,"build_recipes":recipes,"resources":resources,
              "network_declarations":networks,"relationships":links,
              "configuration_inventory":candidates,"source_io_candidates":io,
              "source_integration_candidates":integrations,
              "coverage":{"configuration_files_considered":len(candidates),
                          "launch_contexts":len(contexts),"container_build_recipes":len(recipes),
                          "declared_resources":len(resources),"network_declarations":len(networks),
                          "declared_relationship_candidates":len(links),"source_io_candidates":len(io),
                          "source_integration_candidates":len(integrations),
                          "warnings":len(warnings)},
              "warnings":warnings,
              "limitations":[
                  "This model contains static configuration declarations only. No live runtime, cloud, network or resource verification.",
                  "Dockerfile FROM/EXPOSE/CMD/ENTRYPOINT do not establish runtime deployment, availability or public exposure.",
                  "Compose files are inspected independently; overrides, profiles, environment interpolation, includes and YAML merges are not evaluated.",
                  "Kubernetes selector/backend matches are candidates in the same declared namespace (including both unspecified); manifests may target different clusters or namespaces.",
                  "Only a bounded subset of simple Dockerfile, Compose and Kubernetes constructs is parsed; CI, Helm templates, Terraform and other configuration are inventory-only or unsupported.",
                  "Ignored, hidden or missing files may omit infrastructure evidence. Absence of a declaration is not proof that nothing is deployed.",
                  "Logical components are not presumed to be individually deployed. Bootstrap ownership uses declaring modules; other launch ownership uses indexed functions. Request handlers are not process launches.",
                  "Integration candidates use recognized lexical calls through indexed imports; lazy clients, name shadowing, indirect calls and runtime destinations are not verified.",
                  "No environment values, Secret/ConfigMap payloads, commands, manifest text or data-flow location expressions are serialized.",
              ]}
    if output_path:
        path=Path(output_path)
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(document,indent=2,ensure_ascii=False),encoding="utf-8")
        temp.replace(path)
        print("  Deployment model saved →",path)
    print("  Deployment status:",status)
    for key,value in document["coverage"].items():
        print(f"  {key}: {value}")
    for item in resources:
        print(f"    [{item['kind']}] {item['name']} ({item['source_ref']['file']})")
    for warning in warnings:
        print("  Warning:",warning["file"],warning["reason"])
    return document


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--run-dir",required=True,type=Path)
    parser.add_argument("--include-tests",action="store_true")
    args=parser.parse_args()
    from src.ingest import CodeIngestor
    root=args.run_dir/"codemap"
    ingestion=CodeIngestor(ignore_patterns=set() if args.include_tests else TEST_IGNORES).ingest(args.source)
    df=root/"dataflow_model.json"
    if not df.exists():
        df=root/"dataflow_model_offline.json"
    build_deployment_model(ingestion,read_json(root/"architecture_evidence.json"),
                           read_json(root/"system_profile.json"),read_json(root/"component_model.json"),
                           dataflow=read_json(df) if df.exists() else None,
                           output_path=root/"deployment_model.json")


if __name__=="__main__":
    main()

"""V2.6 source-grounded state/side-effect candidates for operation journeys.

Direct syntax, recognized API bindings and name-only candidates are separate
evidence tiers. No repository code execution, LLM or live state observation.
"""
from __future__ import annotations
import argparse
import ast
from collections import Counter, defaultdict, deque
import html
import json
from pathlib import Path
import re
import sys

from .architecture_views import SourceIndex
from .architecture_evidence import get_file_inventory
from .code_knowledge_graph import audit, digest, identity, load_models, read, write
from .call_resolution import Resolver, Scoped, params, token, project_graph, verify as verify_resolution
from .operation_journeys import verify_model as verify_journeys
from .interprocedural_dataflow import scoped, span, short, verify_model as verify_dataflow

LIMITATIONS=[
    "Direct attribute/subscript/global writes are syntactic observations, not proven heap identities or successful mutations.",
    "Recognized API calls and literal SQL/modes are effect candidates. Network requests do not prove remote writes; SQL commit, rollback and transaction outcomes are not verified.",
    "Name-only action or mutation candidates are deliberately separated, not counted as established filesystem/database/device effects.",
    "Single-assignment local handle tracking is narrow; aliasing, descriptors, custom objects, dynamic dispatch and parameter-received handles are not fully resolved.",
    "Only indexed Python functions in selected journeys are scanned. Nested definitions, comprehension bodies and reflective effects are not expanded.",
    "Propagation follows bounded static call paths, not execution order, feasibility, exception behavior or asynchronous scheduling.",
    "Data inputs attach to existing source-anchored lineage nodes; matched trace witnesses are flow-insensitive locally and are not concrete values.",
    "No before/after state snapshots, runtime traces, external service access or actual deployments are verified."
]
MUTATORS={"append","extend","insert","remove","pop","clear","reverse","sort","update","setdefault","popitem","add","discard","difference_update","intersection_update","symmetric_difference_update"}
COLLECTION_METHODS={
    "list":{"append","extend","insert","remove","pop","clear","reverse","sort"},
    "dict":{"update","setdefault","pop","popitem","clear"},
    "set":{"add","discard","remove","pop","clear","update","difference_update","intersection_update","symmetric_difference_update"},
}
ENV_ACTIONS={"execute_action","perform_action","send_action","step","tap","swipe","press_key","input_text","launch_app","reset_environment","reset_env","reinitialize","adb_shell","tap_screen","swipe_screen","press_home","press_back","start_activity","send_android_intent"}
FILESYSTEM_APIS={
    "os.remove":"delete","os.unlink":"delete","os.rmdir":"delete","os.removedirs":"delete",
    "os.mkdir":"create_directory","os.makedirs":"create_directory","os.rename":"rename","os.replace":"replace",
    "os.chmod":"modify_metadata","os.chown":"modify_metadata","os.truncate":"truncate",
    "shutil.copy":"copy","shutil.copy2":"copy","shutil.copyfile":"copy","shutil.copytree":"copy","shutil.move":"move","shutil.rmtree":"delete",
}
HTTP_METHODS={"get","post","put","patch","delete","head","options","request"}
PATH_METHODS={"write_text":"write","write_bytes":"write","touch":"create_or_update","unlink":"delete","mkdir":"create_directory",
              "rmdir":"delete","rename":"rename","replace":"replace","chmod":"modify_metadata","read_text":"read","read_bytes":"read"}
SQL_WRITES={"INSERT","UPDATE","DELETE","REPLACE","CREATE","ALTER","DROP","TRUNCATE"}
SQL_READS={"SELECT","EXPLAIN"}

def literal(n,i,name):
    if len(n.args)>i:return n.args[i].value if isinstance(n.args[i],ast.Constant) else None
    for k in n.keywords:
        if k.arg==name:return k.value.value if isinstance(k.value,ast.Constant) else None
    return None

def sql_intent(call):
    val=literal(call,0,"sql")
    if not isinstance(val,str):return "sql_unknown"
    # Do not retain raw SQL or parameters. Only classify a simple leading
    # verb; CTEs, PRAGMA, dynamic expressions and scripts remain unknown.
    m=re.match(r"\s*([A-Za-z]+)\b",val)
    if not m:return "sql_unknown"
    verb=m.group(1).upper()
    if call.func.attr=="executescript":return "sql_script_unknown"
    if verb in SQL_WRITES:return "sql_write_candidate"
    if verb in SQL_READS:return "sql_read_candidate"
    return "sql_unknown"

def file_intent(call,position):
    mode=literal(call,position,"mode")
    if mode is None and len(call.args)<=position and not any(k.arg in {"mode",None} for k in call.keywords) and not any(isinstance(a,ast.Starred) for a in call.args):
        mode="r"
    if not isinstance(mode,str) or not re.fullmatch(r"[rwaxbt+]+",mode) or sum(mode.count(c) for c in "rwax")!=1 or mode.count("+")>1 or mode.count("b")+mode.count("t")>1:
        return "open_mode_unknown"
    if "w" in mode:return "open_write_truncate_candidate"
    if "a" in mode:return "open_append_candidate"
    if "x" in mode:return "open_exclusive_create_candidate"
    if "+" in mode:return "open_read_write_candidate"
    return "open_read_candidate"

class Scanner:
    def __init__(self,index,graph,resolution,lineage,journeys):
        self.index=index;self.resolver=Resolver(index);self.graph=graph
        self.fn={r["function_id"]:index.functions[r["function_key"]] for j in journeys["journeys"] for r in j["functions"]}
        self.effects={};self.omissions=[];self.call_sites=defaultdict(list);self.lineage_refs=defaultdict(list)
        self.lineage_calls={}
        gnodes={n["id"]:n for n in graph["nodes"]}
        self.gnodes=gnodes
        for e in graph["edges"]:
            if e["source"] not in self.fn or e["kind"] not in {"CALLS_STATIC","HAS_UNRESOLVED_CALL"}:continue
            attrs=e["attributes"] if e["kind"]=="CALLS_STATIC" else gnodes[e["target"]]["attributes"]
            self.call_sites[(e["source"],attrs["callee_expression"],attrs["source"]["start_line"])].append(e)
        for n in lineage["nodes"]:
            if n["kind"] in {"expression","literal","call_result","call_argument"}:
                self.lineage_refs[(n["function_id"],digest(n["source"]))].append(n["id"])
        for c in lineage["calls"]:
            self.lineage_calls[(c["function_id"],digest(c["source"]))]=c
    def emit(self,fid,node,category,intent,tier,target,inputs=(),call=None):
        f=self.fn[fid];ref=span(f,node);ids=set()
        for val in inputs:
            if val is not None:ids.update(self.lineage_refs[(fid,digest(span(f,val)))])
        evidence=None
        if call is not None:
            data_call=self.lineage_calls.get((fid,digest(span(f,call))))
            if data_call:ids.update(data_call["argument_nodes"])
            key=(fid,ast.unparse(call.func),call.lineno)
            rows=self.call_sites[key]
            if len(rows)==1 and self.counts[(ast.unparse(call.func),call.lineno)]==1:
                evidence=rows[0]["id"]
        eid=identity("effect",[fid,ref,category,intent,target])
        self.effects[eid]={"id":eid,"function_id":fid,"function_key":f.id,
            "category":category,"intent":intent,"evidence_tier":tier,"target":target,
            "source":ref,"call_edge_id":evidence,"data_input_node_ids":sorted(ids),
            "runtime_verified":False}
    def api(self,expr):
        name=token(expr)
        if not name:return None
        root=name.split(".")[0]
        if root in self.blocked or self.scope.opaque:return None
        bound=self.resolver.module_symbol(self.mod,name)
        if bound and bound[0]=="external":return bound[1]
        # Builtins must be unshadowed at module and function level.
        ms=self.resolver.scopes[self.mod.name]
        if name in {"open","list","dict","set","setattr","delattr"} and root not in self.mod.imports and not ms.stores[root] and not ms.bindings[root] and not ms.opaque:
            return "builtins."+name
        return None
    def inferred(self,n,env):
        if isinstance(n,(ast.List,ast.ListComp)):return "list"
        if isinstance(n,(ast.Dict,ast.DictComp)):return "dict"
        if isinstance(n,(ast.Set,ast.SetComp)):return "set"
        if isinstance(n,ast.Name):return env.get(n.id)
        if not isinstance(n,ast.Call):return None
        api=self.api(n.func)
        if api in {"builtins.list","builtins.dict","builtins.set"}:return api.split(".")[-1]
        if api in {"builtins.open","io.open"}:return "file"
        if api=="pathlib.Path":return "path"
        if api=="sqlite3.connect":return "sqlite_connection"
        if api in {"requests.Session","httpx.Client","httpx.AsyncClient"}:return "http_client"
        if isinstance(n.func,ast.Attribute):
            receiver=self.inferred(n.func.value,env)
            if receiver=="sqlite_connection" and n.func.attr=="cursor":return "sqlite_cursor"
            if receiver=="path" and n.func.attr=="open":return "file"
        return None
    def call(self,fid,n,env):
        api=self.api(n.func);args=list(n.args)+[k.value for k in n.keywords]
        tier="recognized_api_binding_candidate"
        if api in FILESYSTEM_APIS:
            self.emit(fid,n,"filesystem",FILESYSTEM_APIS[api],tier,api,args,n);return
        if api in {"builtins.open","io.open"}:
            self.emit(fid,n,"filesystem",file_intent(n,1),tier,api,args,n);return
        if api=="sqlite3.connect":
            self.emit(fid,n,"database","connection_candidate",tier,api,args,n);return
        if api and ((api.rpartition(".")[0] in {"requests","httpx"} and api.rpartition(".")[2] in HTTP_METHODS) or api=="urllib.request.urlopen"):
            self.emit(fid,n,"network","outbound_request_candidate",tier,api,args,n);return
        if api in {"subprocess.run","subprocess.call","subprocess.check_call","subprocess.check_output","subprocess.Popen","os.system"}:
            self.emit(fid,n,"process","process_invocation_candidate",tier,api,args,n);return
        if api in {"builtins.setattr","builtins.delattr"}:
            self.emit(fid,n,"object_state","dynamic_attribute_write_candidate" if api.endswith("setattr") else "dynamic_attribute_delete_candidate",tier,api,args,n);return
        if not isinstance(n.func,ast.Attribute):return
        method=n.func.attr;receiver=self.inferred(n.func.value,env)
        target=short(n.func)
        if receiver=="path":
            if method=="open":self.emit(fid,n,"filesystem",file_intent(n,0),tier,target,args,n);return
            if method in PATH_METHODS:self.emit(fid,n,"filesystem",PATH_METHODS[method],tier,target,args,n);return
        if receiver=="file" and method in {"write","writelines","truncate","read","readline","readlines","flush","close"}:
            self.emit(fid,n,"filesystem","file_"+method+"_candidate",tier,target,args,n);return
        if receiver in {"sqlite_connection","sqlite_cursor"} and method in {"execute","executemany","executescript","commit","rollback","close"}:
            intent=sql_intent(n) if method.startswith("execute") else "transaction_"+method+"_candidate" if method!="close" else "connection_close_candidate"
            self.emit(fid,n,"database",intent,tier,target,args,n);return
        if receiver=="http_client" and method in HTTP_METHODS:
            self.emit(fid,n,"network","outbound_request_candidate",tier,target,args,n);return
        if receiver in COLLECTION_METHODS and method in COLLECTION_METHODS[receiver]:
            self.emit(fid,n,"collection_state",receiver+"_"+method+"_candidate","local_type_candidate",target,args,n);return
        if method in MUTATORS:
            self.emit(fid,n,"unclassified_mutation","mutation_named_method_candidate","name_only_candidate",target,args,n);return
        if method in ENV_ACTIONS:
            self.emit(fid,n,"environment_action","action_named_method_candidate","name_only_candidate",target,args,n);return
        if method in {"execute","executemany","executescript","commit","rollback","write","writelines","write_text","write_bytes","save","delete","send","publish"}:
            self.emit(fid,n,"unclassified_api","effect_named_method_candidate","name_only_candidate",target,args,n)
    def expr(self,fid,n,env):
        if n is None:return
        if isinstance(n,(ast.Lambda,ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)):
            self.omissions.append({"function_id":fid,"source":span(self.fn[fid],n),"reason":"nested_expression_scope"});return
        if isinstance(n,ast.Call):self.call(fid,n,env)
        if isinstance(n,ast.NamedExpr):self.target(fid,n.target,n.value,"assign",env)
        for x in ast.iter_child_nodes(n):
            if isinstance(x,(ast.expr,ast.keyword)):self.expr(fid,x,env)
    def target(self,fid,t,value,op,env):
        if isinstance(t,(ast.Tuple,ast.List)):
            for x in t.elts:self.target(fid,x,value,op,env)
        elif isinstance(t,ast.Starred):self.target(fid,t.value,value,op,env)
        elif isinstance(t,ast.Attribute):self.emit(fid,t,"object_state","attribute_"+op,"direct_syntax",short(t),[value])
        elif isinstance(t,ast.Subscript):
            category="environment_variable_state" if self.api(t.value)=="os.environ" else "collection_state"
            self.emit(fid,t,category,"subscript_"+op,"direct_syntax",short(t),[value,t.slice])
        elif isinstance(t,ast.Name) and t.id in self.global_names:
            self.emit(fid,t,"global_state","global_"+op,"direct_syntax",t.id,[value])
        elif isinstance(t,ast.Name) and t.id in self.nonlocal_names:
            self.emit(fid,t,"nonlocal_state","nonlocal_"+op,"direct_syntax",t.id,[value])
        # Calls within a target/index are observations too.
        if isinstance(t,(ast.Attribute,ast.Subscript)):self.expr(fid,t,env)
    def update(self,target,value,env):
        if not isinstance(target,ast.Name):return
        if self.scope.stores[target.id]!=1 or self.scope.bindings[target.id] or target.id in self.arguments or self.scope.opaque or any(x.split(".")[0]==target.id for x in self.scope.attribute_stores):return
        tag=self.inferred(value,env)
        if tag:env[target.id]=tag
    def stmt(self,fid,n,env):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            self.omissions.append({"function_id":fid,"source":span(self.fn[fid],n),"reason":"nested_definition"});return
        if isinstance(n,ast.Assign):
            self.expr(fid,n.value,env)
            for t in n.targets:self.target(fid,t,n.value,"assign",env);self.update(t,n.value,env)
        elif isinstance(n,ast.AnnAssign):
            if n.value is not None:self.expr(fid,n.value,env);self.target(fid,n.target,n.value,"assign",env);self.update(n.target,n.value,env)
        elif isinstance(n,ast.AugAssign):
            self.expr(fid,n.value,env);self.target(fid,n.target,n.value,"augmented_assign",env)
        elif isinstance(n,ast.Delete):
            for t in n.targets:self.target(fid,t,None,"delete",env)
        elif isinstance(n,(ast.For,ast.AsyncFor)):
            self.expr(fid,n.iter,env);self.target(fid,n.target,n.iter,"iteration_bind",env)
            for branch in (n.body,n.orelse):
                sub=dict(env)
                for s in branch:self.stmt(fid,s,sub)
        elif isinstance(n,(ast.With,ast.AsyncWith)):
            sub=dict(env)
            for item in n.items:
                self.expr(fid,item.context_expr,sub)
                if item.optional_vars:
                    self.target(fid,item.optional_vars,item.context_expr,"context_bind",sub)
                    self.update(item.optional_vars,item.context_expr,sub)
            for s in n.body:self.stmt(fid,s,sub)
        elif isinstance(n,ast.Match):
            self.expr(fid,n.subject,env)
            for case in n.cases:
                sub=dict(env);self.expr(fid,case.guard,sub)
                for s in case.body:self.stmt(fid,s,sub)
        else:
            # Branches and exception paths use independent local handle maps.
            for field,value in ast.iter_fields(n):
                if isinstance(value,ast.expr):self.expr(fid,value,env)
                elif isinstance(value,list):
                    sub=dict(env)
                    for x in value:
                        if isinstance(x,ast.stmt):self.stmt(fid,x,sub)
                        elif isinstance(x,ast.expr):self.expr(fid,x,env)
                        elif isinstance(x,ast.ExceptHandler):
                            self.expr(fid,x.type,env);handler=dict(env)
                            for s in x.body:self.stmt(fid,s,handler)
    def scan(self):
        for fid,f in sorted(self.fn.items()):
            self.mod=self.index.modules[f.module];self.scope=Scoped(f.tree.body);self.arguments=params(f)
            self.blocked=set(self.scope.stores)|set(self.scope.bindings)|self.arguments
            scope=list(scoped(f.tree.body))
            self.global_names={x for n in scope if isinstance(n,ast.Global) for x in n.names}
            self.nonlocal_names={x for n in scope if isinstance(n,ast.Nonlocal) for x in n.names}
            self.counts=Counter((ast.unparse(n.func),n.lineno) for n in scope if isinstance(n,ast.Call) and isinstance(n.func,(ast.Name,ast.Attribute)))
            env={}
            for s in f.tree.body:self.stmt(fid,s,env)
        return sorted(self.effects.values(),key=lambda r:(r["function_key"],r["source"]["start_line"],r["source"]["column"],r["id"]))


def input_witnesses(j,effects,lineage,*,limit=8,max_steps=40,max_states=3000,max_stack=8):
    nodes={n["id"]:n for n in lineage["nodes"]};fids={f["function_id"] for f in j["functions"]}
    local={k for k,n in nodes.items() if n["function_id"] in fids}
    adj=defaultdict(list)
    for e in lineage["edges"]:
        if e["source"] in local and e["target"] in local:adj[e["source"]].append(e)
    for k in adj:adj[k].sort(key=lambda r:r["id"])
    sinks=defaultdict(list)
    for e in effects:
        for x in e["data_input_node_ids"]:
            if x in local:sinks[x].append(e)
    root=j["root_function_id"]
    origins=[(p,"root_parameter") for f in lineage["functions"] if f["function_id"]==root for p in f["parameters"].values()]
    # Reuse explicit V2.5 opaque origin witnesses; also consider observed
    # opaque intermediate results with outgoing edges in this journey.
    for lj in lineage["journeys"]:
        if lj["root_function_id"]==root:
            origins += [(p["start_node"],p.get("start_kind","root_parameter")) for p in lj["trace_witnesses"]]
    opaque=[c for c in lineage["calls"] if c["function_id"] in fids and adj[c["result_node"]] and
            c["status"]!="bound_constructor_candidate" and (not c["return_linked"] or c["callee_id"] not in fids)]
    opaque.sort(key=lambda c:(c["status"] in {"builtin_name_candidate","standard_library_import_candidate"},
                              c["source"]["file"],c["source"]["start_line"],c["result_node"]))
    origins += [(c["result_node"],"opaque_intermediate_result") for c in opaque]
    origins=list(dict.fromkeys(origins));origins=[(o,k) for o,k in origins if o in local]
    witnesses=[];limits=Counter();seen_effects=set()
    if len(origins)>24:limits["origin_limit"]+=len(origins)-24
    for origin,kind in origins[:24]:
        if len(witnesses)>=limit:limits["witness_limit"]+=1;break
        first=(origin,());q=deque([first]);prev={first:None};depth={first:0}
        while q and len(witnesses)<limit:
            state=q.popleft();nid,stack=state
            for effect in sorted(sinks[nid],key=lambda e:(e["evidence_tier"]=="name_only_candidate",e["id"])):
                if effect["id"] in seen_effects or state==first:continue
                cursor=state;chain=[]
                while prev[cursor] is not None:
                    cursor,eid=prev[cursor];chain.append(eid)
                witnesses.append({"effect_id":effect["id"],"origin_node":origin,"origin_kind":kind,
                    "input_node":nid,"edge_ids":list(reversed(chain)),"open_call_stack":list(stack)})
                seen_effects.add(effect["id"])
                if len(witnesses)>=limit:break
            for e in adj[nid]:
                new_stack=stack
                if e["kind"]=="ARGUMENT_TO_PARAMETER":
                    if len(stack)>=max_stack:limits["stack_limit"]+=1;continue
                    new_stack=stack+(e["call_edge_id"],)
                elif e["kind"]=="RETURN_TO_CALL_RESULT":
                    if not stack or stack[-1]!=e["call_edge_id"]:continue
                    new_stack=stack[:-1]
                nxt=(e["target"],new_stack)
                if nxt in prev:continue
                if depth[state]>=max_steps:limits["step_limit"]+=1;continue
                if len(prev)>=max_states:limits["state_limit"]+=1;continue
                prev[nxt]=(state,e["id"]);depth[nxt]=depth[state]+1;q.append(nxt)
    return witnesses,dict(limits)


def build_effects(ingestion,docs,graph,resolution,catalog,journeys,lineage,*,max_witnesses=8,max_steps=40,max_states=3000,max_stack=8):
    if not 1<=max_witnesses<=100 or not 1<=max_steps<=200 or not 10<=max_states<=100000 or not 1<=max_stack<=30:
        raise ValueError("Effects trace budgets out of range")
    _,fp=get_file_inventory(ingestion)
    if fp!=docs["evidence"]["snapshot"]["ingested_file_digest"]:raise ValueError("Source snapshot mismatch")
    if lineage["journey_sha256"]!=digest(journeys) or lineage["graph_sha256"]!=digest(graph) or lineage["resolution_sha256"]!=digest(resolution):
        raise ValueError("Dataflow input identity mismatch")
    index=SourceIndex(ingestion)
    if set(index.functions)!={r["id"] for r in docs["evidence"]["functions"]}:raise ValueError("Source index identity mismatch")
    scanner=Scanner(index,project_graph(graph,resolution),resolution,lineage,journeys)
    effects=scanner.scan();by_fn=defaultdict(list)
    for e in effects:by_fn[e["function_id"]].append(e)
    models=[]
    for j in journeys["journeys"]:
        root=j["root_function_id"];adj=defaultdict(list)
        for e in j["call_links"]:adj[e["caller_id"]].append(e)
        for k in adj:adj[k].sort(key=lambda r:r["edge_id"])
        prev={root:None};q=deque([root])
        while q:
            a=q.popleft()
            for e in adj[a]:
                b=e["callee_id"]
                if b not in prev:prev[b]=e;q.append(b)
        impacts=[];selected_effects=[]
        functions={f["function_id"]:f for f in j["functions"]}
        if set(prev)!=set(functions):raise ValueError("Journey call reachability mismatch")
        for fid in sorted(prev,key=lambda x:functions[x]["function_key"]):
            cursor=fid;path=[]
            while prev[cursor] is not None:
                e=prev[cursor];path.append(e["edge_id"]);cursor=e["caller_id"]
            for e in by_fn[fid]:
                selected_effects.append(e)
                impacts.append({"effect_id":e["id"],"function_id":fid,"component_id":functions[fid]["component_id"],
                     "component_title":functions[fid]["component_title"],"scope":"direct_in_root" if fid==root else "reachable_via_static_calls",
                     "call_path_edge_ids":list(reversed(path))})
        w,limits=input_witnesses(j,selected_effects,lineage,limit=max_witnesses,max_steps=max_steps,max_states=max_states,max_stack=max_stack)
        models.append({"root_function_id":root,"root_function_key":j["root_function_key"],"impacts":impacts,
            "input_witnesses":w,"trace_limit_events":limits,"coverage":{"effect_observations":len(impacts),
                 "direct_root_effects":sum(x["scope"]=="direct_in_root" for x in impacts),
                 "reachable_effects":sum(x["scope"]=="reachable_via_static_calls" for x in impacts),
                 "categories":dict(Counter(e["category"] for e in selected_effects)),
                 "evidence_tiers":dict(Counter(e["evidence_tier"] for e in selected_effects)),
                 "effects_with_data_inputs":sum(bool(e["data_input_node_ids"]) for e in selected_effects),
                 "input_witnesses":len(w),"unresolved_journey_call_sites":j["coverage"]["unresolved_sites"],
                 "resolved_sites_beyond_budget":j["coverage"]["resolved_sites_beyond_budget"]}})
    return {"schema_version":"2.5","source_snapshot":docs["evidence"]["snapshot"],
            "graph_sha256":digest(graph),"resolution_sha256":digest(resolution),"journey_sha256":digest(journeys),
            "dataflow_sha256":digest(lineage),"runtime_verified":False,"semantic_claims_verified":False,
            "settings":{"max_witnesses":max_witnesses,"max_steps":max_steps,"max_states":max_states,"max_stack":max_stack},
            "effects":effects,"scope_omissions":scanner.omissions,"journeys":models,
            "coverage":{"functions_scanned":len(scanner.fn),"functions_with_effects":len(by_fn),
                        "effect_observations":len(effects),"categories":dict(Counter(e["category"] for e in effects)),
                        "evidence_tiers":dict(Counter(e["evidence_tier"] for e in effects)),
                        "effects_with_call_evidence":sum(bool(e["call_edge_id"]) for e in effects),
                        "effects_with_data_inputs":sum(bool(e["data_input_node_ids"]) for e in effects),
                        "scope_omissions":len(scanner.omissions),"journeys":len(models),
                        "input_witnesses":sum(len(x["input_witnesses"]) for x in models)},"limitations":LIMITATIONS}


def verify_model(ingestion,docs,graph,resolution,catalog,journeys,lineage,model):
    expected=build_effects(ingestion,docs,graph,resolution,catalog,journeys,lineage,**model["settings"])
    if digest(expected)!=digest(model):raise ValueError("Effects model differs from deterministic reconstruction")
    return {"status":"passed","runtime_verified":False,"semantic_claims_verified":False,"coverage":model["coverage"],
            "model_sha256":digest(model),"checks":["source_fingerprint","dataflow_identity","effect_source_reconstruction",
                 "static_call_path_reconstruction","data_input_anchor_reconstruction","bounded_matched_input_witnesses"]}


def explorer(model,journeys,lineage):
    esc=lambda x:html.escape(str(x),quote=True)
    effects={r["id"]:r for r in model["effects"]}
    ns={n["id"]:n for n in lineage["nodes"]};ed={e["id"]:e for e in lineage["edges"]}
    def ref(r):return esc(f"{r['file']}:{r['start_line']}:{r.get('column',0)}")
    out=['<header><p class="kicker">CodeMap · State impact</p><h1>What the application may change</h1><p>Direct source observations, recognized API candidates and name-only hypotheses. No live effects observed.</p><div class="metrics">']
    for k in ("functions_scanned","functions_with_effects","effect_observations","effects_with_data_inputs","input_witnesses"):
        out.append(f'<div><strong>{model["coverage"][k]}</strong><small>{esc(k.replace("_"," "))}</small></div>')
    out.append('</div><div class="legend">')
    for k,v in model["coverage"]["evidence_tiers"].items():out.append(f'<span class="tag">{esc(k.replace("_"," "))}: {v}</span>')
    out.append('</div></header><nav>'+''.join(f'<a href="#j{i}">{esc(j["root_function_key"])}</a>' for i,j in enumerate(model["journeys"],1))+'</nav>')
    j_by_root={j["root_function_id"]:j for j in journeys["journeys"]}
    for i,j in enumerate(model["journeys"],1):
        out.append(f'<section id="j{i}"><h2>{esc(j["root_function_key"])}</h2><p>{j["coverage"]["direct_root_effects"]} direct root observations · {j["coverage"]["reachable_effects"]} reachable observations · {j["coverage"]["unresolved_journey_call_sites"]} unresolved call sites</p>')
        out.append('<h3>Impact by category</h3><div class="metrics">'+''.join(f'<div><strong>{v}</strong><small>{esc(k.replace("_"," "))}</small></div>' for k,v in j["coverage"]["categories"].items())+'</div>')
        links={e["edge_id"]:e for e in j_by_root[j["root_function_id"]]["call_links"]};out.append('<h3>Effect observations</h3>')
        for imp in j["impacts"]:
            e=effects[imp["effect_id"]]
            color="low" if e["evidence_tier"]=="name_only_candidate" else "normal"
            out.append(f'<details><summary><span class="tag {color}">{esc(e["evidence_tier"].replace("_"," "))}</span> <b>{esc(e["intent"].replace("_"," "))}</b> · {esc(imp["component_title"])}<small>{esc(e["target"])} · {ref(e["source"])}</small></summary><div class="detail"><p><b>Function:</b> {esc(e["function_key"])}</p>')
            path=[j["root_function_key"]]+[links[x]["callee_key"] for x in imp["call_path_edge_ids"]]
            out.append('<p><b>Static reachability:</b> '+(" → ".join(esc(x) for x in path))+'</p>')
            if e["data_input_node_ids"]:
                out.append('<p><b>Source-anchored input candidates:</b></p><ul>'+''.join(f'<li>{esc(ns[x]["label"])} · {ref(ns[x]["source"])}</li>' for x in e["data_input_node_ids"])+'</ul>')
            else:out.append('<p>No matched value-input node in the prior dataflow model.</p>')
            out.append('</div></details>')
        out.append('<h3>Data-to-effect dependency examples</h3>')
        if not j["input_witnesses"]:out.append('<p>No matched witness within the search budget.</p>')
        for w in j["input_witnesses"]:
            e=effects[w["effect_id"]]
            out.append(f'<p class="muted">{esc(w["origin_kind"])} → {esc(e["intent"])} · {ref(e["source"])}</p><div class="path">')
            def step(n):return f'<div class="step"><b>{esc(n["label"])}</b><small>{ref(n["source"])}</small></div>'
            out.append(step(ns[w["origin_node"]]))
            for eid in w["edge_ids"]:
                x=ed[eid];out.append(f'<div class="arrow">→<small>{esc(x["kind"].replace("_"," ").lower())}</small></div>'+step(ns[x["target"]]))
            out.append(f'<div class="arrow">→<small>source input anchor</small></div><div class="step effect"><b>{esc(e["intent"])}</b><small>{esc(e["target"])}</small></div></div>')
        out.append('</section>')
    out.append('<section><h2>Limitations</h2><ul>'+''.join(f'<li>{esc(x)}</li>' for x in model["limitations"])+'</ul></section>')
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CodeMap · State impact</title><style>
*{box-sizing:border-box}body{background:#f4f6fa;color:#243149;font:15px/1.5 system-ui,sans-serif;margin:0}main{max-width:1220px;margin:auto;padding:24px}header,section{background:white;border:1px solid #dce3eb;border-radius:16px;padding:24px;margin-bottom:22px}h1{font-size:34px;line-height:1.12;margin:8px 0}h2{overflow-wrap:anywhere}h3{margin-top:25px}.kicker{font-size:13px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#124c86}.metrics{display:flex;flex-wrap:wrap;gap:10px;margin:15px 0}.metrics div{background:#f0f5fc;border:1px solid #d9e5f6;border-radius:10px;padding:10px 14px;min-width:120px;flex:1}.metrics strong{font-size:25px;display:block}small{display:block;font-size:12px;color:#596b82;overflow-wrap:anywhere}.tag{display:inline-block;background:#edf4fe;color:#254f87;padding:3px 7px;font-size:12px;border-radius:5px;margin:3px}.tag.low{background:#fff2d8;color:#80590b}nav{display:flex;flex-wrap:wrap;gap:9px;margin-bottom:17px}a{color:#245b91}details{border:1px solid #dce4ee;border-radius:8px;margin:8px 0}summary{cursor:pointer;padding:12px;overflow-wrap:anywhere}.detail{padding:0 12px 12px;overflow-wrap:anywhere}.muted{color:#536982}.path{display:flex;align-items:center;overflow-x:auto;gap:8px;padding:7px 0 13px}.step{min-width:150px;max-width:240px;flex-shrink:0;padding:10px;background:#f0f6ff;border:1px solid #a7bfde;border-radius:8px;overflow-wrap:anywhere}.effect{background:#fff1e7;border-color:#e9bc9b}.arrow{min-width:65px;max-width:130px;text-align:center;color:#48688a}@media(max-width:650px){main{padding:10px}header,section{padding:14px}h1{font-size:27px}}
</style></head><body><main>'''+''.join(out)+'''</main></body></html>'''


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    for cmd in ("build","verify"):
        a=sub.add_parser(cmd)
        for flag in ("source","run-dir","graph","resolution-dir","journey-dir","flow-dir","output-dir"):
            a.add_argument("--"+flag,type=Path,required=True)
        a.add_argument("--include-tests",action="store_true")
        if cmd=="build":
            a.add_argument("--max-witnesses",type=int,default=8);a.add_argument("--max-steps",type=int,default=40)
            a.add_argument("--max-states",type=int,default=3000);a.add_argument("--max-stack",type=int,default=8)
    a=p.parse_args(argv)
    try:
        if not a.source.is_dir():raise ValueError("Use the exact local source checkout")
        out=a.output_dir.resolve()
        if any(out==x or x in out.parents for x in (a.source.resolve(),a.run_dir.resolve(),a.graph.resolve().parent,a.resolution_dir.resolve(),a.journey_dir.resolve(),a.flow_dir.resolve())):
            raise ValueError("Choose output outside input directories")
        if a.command=="build" and out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("Choose a fresh empty output directory")
        docs,names=load_models(a.run_dir/"codemap");g=read(a.graph);audit(g,docs,names)
        r=read(a.resolution_dir/"resolution_model.json");c=read(a.resolution_dir/"enhanced_capability_model.json")
        j=read(a.journey_dir/"operation_journeys.json");d=read(a.flow_dir/"interprocedural_dataflow.json")
        from src.ingest import CodeIngestor
        from src.architecture_pipeline import TEST_IGNORE_PATTERNS
        ing=CodeIngestor(ignore_patterns=set() if a.include_tests else TEST_IGNORE_PATTERNS).ingest(str(a.source))
        verify_resolution(ing,docs,g,r,c);verify_journeys(ing,docs,g,r,c,j);verify_dataflow(ing,docs,g,r,c,j,d)
        args=(ing,docs,g,r,c,j,d)
        if a.command=="build":
            m=build_effects(*args,max_witnesses=a.max_witnesses,max_steps=a.max_steps,max_states=a.max_states,max_stack=a.max_stack)
            quality=verify_model(*args,m)
            out.mkdir(parents=True,exist_ok=True)
            write(out/"state_effects.json",m);write(out/"state_effects_quality.json",quality)
            (out/"state_effects_explorer.html").write_text(explorer(m,j,d),encoding="utf-8")
        else:
            m=read(out/"state_effects.json");quality=verify_model(*args,m)
            if explorer(m,j,d)!=(out/"state_effects_explorer.html").read_text(encoding="utf-8"):
                raise ValueError("Effects explorer differs from model")
        print(json.dumps({**quality,"additional_llm_requests":0,"output":str(out)},indent=2));return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
        print("State effects error: "+str(exc),file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())

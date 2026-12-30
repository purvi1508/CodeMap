"""V2.5 source-backed interprocedural data dependency candidates.

Flow-insensitive local symbols, conservative argument binding, call-site
tagged return links, bounded matched call/return trace witnesses.
No repository execution, LLM requests or inferred external return semantics.
"""
from __future__ import annotations
import argparse
import ast
from collections import Counter, defaultdict, deque
import html
import json
from pathlib import Path
import sys

from .architecture_views import SourceIndex
from .architecture_evidence import get_file_inventory
from .code_knowledge_graph import audit, digest, identity, load_models, read, write
from .call_resolution import project_graph, verify as verify_resolution
from .operation_journeys import verify_model as verify_journeys

LIMITATIONS=[
    "Local variable dependencies are flow-insensitive: assignments may merge across branches, loops and reassignment; no reaching-definition or path-feasibility analysis.",
    "Only indexed Python functions in selected journeys are modeled. Nested definitions, comprehension scope, generators, async calls, dynamic dispatch and starred binding can be opaque.",
    "Call-site IDs tag argument and return edges. Witness traversal matches call/return IDs with a bounded stack; graph-wide unqualified paths may mix call contexts.",
    "External or unresolved call results have no fabricated argument-to-result dependency. Opaque result witnesses start at the observed value, not an assumed input or external origin.",
    "Attribute/subscript access is a syntactic dependency, not object-field lineage. Writes to object fields, collection mutations, global state and side effects are not modeled.",
    "Syntactic expressions may include literals or source text; keep results private for proprietary repositories.",
    "No runtime values, actual execution order, verified semantic interpretations or implicit branch-control dependencies are reconstructed.",
]

def scoped(body):
    def visit(n):
        yield n
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda,
                         ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)):
            return
        for x in ast.iter_child_nodes(n):yield from visit(x)
    for s in body:yield from visit(s)

def span(f,n):
    return {"file":f.path,"start_line":getattr(n,"lineno",f.start),
            "end_line":getattr(n,"end_lineno",None) or getattr(n,"lineno",f.start),
            "column":getattr(n,"col_offset",0),"end_column":getattr(n,"end_col_offset",None)}

def short(n):
    text=" ".join(ast.unparse(n).split())
    return text[:157]+"…" if len(text)>158 else text

def parameters(f):
    a=f.tree.args
    return [*( (x,"positional_only") for x in a.posonlyargs),
            *((x,"positional_or_keyword") for x in a.args),
            *((x,"keyword_only") for x in a.kwonlyargs),
            *(([(a.vararg,"vararg")] if a.vararg else [])),
            *(([(a.kwarg,"kwarg")] if a.kwarg else []))]

class Builder:
    def __init__(self,index,graph,resolution,journeys):
        self.index=index;self.graph=graph;self.resolution=resolution;self.journeys=journeys
        self.gnodes={n["id"]:n for n in graph["nodes"]}
        self.fn={r["function_id"]:index.functions[r["function_key"]]
                 for j in journeys["journeys"] for r in j["functions"]}
        self.nodes={};self.edges={};self.calls={};self.boundaries=[]
        self.local_names={};self.param_nodes={};self.returns={}
        self.call_lookup=defaultdict(list);self.call_by_id={}
        self.ast_counts={}
        self.cat={r["evidence_pointer"]:r["category"] for r in resolution["remaining_observations"]}
        for e in graph["edges"]:
            if e["source"] not in self.fn or e["kind"] not in {"CALLS_STATIC","HAS_UNRESOLVED_CALL"}:continue
            attrs=e["attributes"] if e["kind"]=="CALLS_STATIC" else self.gnodes[e["target"]]["attributes"]
            ref=attrs["source"]; expr=attrs["callee_expression"]
            self.call_lookup[(e["source"],expr,ref["start_line"])].append(e)
            self.call_by_id[e["id"]]=e
        for fid,f in self.fn.items():
            ps=parameters(f);scope=list(scoped(f.tree.body))
            # Explicit globals/nonlocals are not treated as local storage.
            external={x for n in scope if isinstance(n,(ast.Global,ast.Nonlocal)) for x in n.names}
            local=({x.arg for x,_ in ps}|{n.id for n in scope if isinstance(n,ast.Name) and isinstance(n.ctx,(ast.Store,ast.Del))})-external
            self.local_names[fid]=local
            self.ast_counts[fid]=Counter((ast.unparse(n.func),n.lineno) for n in scope
                 if isinstance(n,ast.Call) and isinstance(n.func,(ast.Name,ast.Attribute)))
            self.param_nodes[fid]={}
            for a,kind in ps:
                p=self.node(fid,"parameter",[a.arg],a.arg,span(f,a),{"parameter_kind":kind})
                self.param_nodes[fid][a.arg]=p
                if a.arg in local:self.edge("PARAMETER_TO_SYMBOL",p,self.variable(fid,a.arg),span(f,a))
            self.returns[fid]=self.node(fid,"function_return",["return"],"Returned value candidate",span(f,f.tree))
    def node(self,fid,kind,key,label,ref,attrs=None):
        nid=identity("data",[fid,kind,key])
        if nid not in self.nodes:self.nodes[nid]={"id":nid,"function_id":fid,"kind":kind,
            "label":label,"source":ref,"attributes":attrs or {}}
        return nid
    def edge(self,kind,a,b,ref,call_id=None,attrs=None):
        eid=identity("dependency",[kind,a,b,ref,call_id,attrs or {}])
        if a not in self.nodes or b not in self.nodes:raise ValueError("Unknown data endpoint")
        self.edges[eid]={"id":eid,"kind":kind,"source":a,"target":b,"source_ref":ref,
                         "call_edge_id":call_id,"attributes":attrs or {},"runtime_verified":False}
    def variable(self,fid,name):
        f=self.fn[fid]
        return self.node(fid,"local_symbol",[name],name,span(f,f.tree),{"scope":"flow_insensitive"})
    def boundary(self,fid,n,reason):
        self.boundaries.append({"function_id":fid,"source":span(self.fn[fid],n),"reason":reason})
    def expression(self,fid,n):
        if n is None:return None
        f=self.fn[fid];ref=span(f,n)
        kind="call_result" if isinstance(n,ast.Call) else "expression"
        if isinstance(n,ast.Name):
            eid=self.node(fid,kind,[ref,type(n).__name__],n.id,ref)
            if n.id in self.local_names[fid]:self.edge("SYMBOL_READ",self.variable(fid,n.id),eid,ref)
            else:self.boundary(fid,n,"nonlocal_or_external_name")
            return eid
        if isinstance(n,ast.Constant):
            return self.node(fid,"literal",[ref,type(n.value).__name__],type(n.value).__name__+" literal",ref)
        eid=self.node(fid,kind,[ref,type(n).__name__],short(n),ref,{"ast_type":type(n).__name__})
        if isinstance(n,ast.Call):
            self.call(fid,n,eid);return eid
        if isinstance(n,(ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp,ast.Lambda,ast.NamedExpr,ast.Yield,ast.YieldFrom)):
            self.boundary(fid,n,"unsupported_expression_scope_or_control");return eid
        if isinstance(n,ast.Await):
            self.expression(fid,n.value)
            self.boundary(fid,n,"await_result_not_modeled")
            return eid
        # Attribute value depends syntactically on receiver; not a proof of
        # accessing any particular written field.
        if isinstance(n,ast.Attribute):
            children=[(n.value,"ACCESS_BASE_CANDIDATE")]
        elif isinstance(n,ast.Subscript):
            children=[(n.value,"ACCESS_BASE_CANDIDATE"),(n.slice,"INDEX_CANDIDATE")]
        elif isinstance(n,ast.IfExp):
            children=[(n.body,"EXPRESSION_DEPENDENCY"),(n.orelse,"EXPRESSION_DEPENDENCY")]
            self.expression(fid,n.test) # condition is not a value dependency
        else:
            supported=(ast.BinOp,ast.UnaryOp,ast.BoolOp,ast.Compare,ast.List,ast.Tuple,ast.Set,
                       ast.Dict,ast.JoinedStr,ast.FormattedValue,ast.Slice,ast.Starred,ast.Await)
            if not isinstance(n,supported):
                self.boundary(fid,n,"unsupported_expression");return eid
            children=[(x,"EXPRESSION_DEPENDENCY") for x in ast.iter_child_nodes(n) if isinstance(x,ast.expr) or isinstance(x,ast.Slice)]
        for x,k in children:
            a=self.expression(fid,x)
            if a:self.edge(k,a,eid,ref)
        return eid
    def call(self,fid,n,result):
        f=self.fn[fid];ref=span(f,n)
        name=ast.unparse(n.func); key=(fid,name,n.lineno)
        matches=self.call_lookup[key]
        unique=len(matches)==1 and self.ast_counts[fid][(name,n.lineno)]==1
        e=matches[0] if unique else None
        eid=e["id"] if e else None
        slots=[]
        for i,x in enumerate(n.args):
            value=self.expression(fid,x)
            slot=self.node(fid,"call_argument",[ref,"pos",i],f"argument {i+1}: {short(x)}",span(f,x))
            self.edge("ARGUMENT_EXPRESSION",value,slot,span(f,x),eid)
            slots.append((None,slot,span(f,x)))
        for i,x in enumerate(n.keywords):
            value=self.expression(fid,x.value)
            slot=self.node(fid,"call_argument",[ref,"kw",i],f"{x.arg or '**'}: {short(x.value)}",span(f,x.value))
            self.edge("ARGUMENT_EXPRESSION",value,slot,span(f,x.value),eid)
            slots.append((x.arg or "**",slot,span(f,x.value)))
        # Nested calls used as a receiver are traversed separately; do not
        # assume an arbitrary call result depends on its receiver.
        if isinstance(n.func,ast.Attribute):
            receiver=self.expression(fid,n.func.value)
        elif not isinstance(n.func,ast.Name):
            receiver=self.expression(fid,n.func)
        else:receiver=None
        row={"call_edge_id":eid,"function_id":fid,"expression":name,"source":ref,
             "argument_nodes":[x[1] for x in slots],"result_node":result,"callee_id":None,
             "bindings":[],"status":None,"return_linked":False}
        if not e:row["status"]="ambiguous_or_unindexed_call_site"
        elif e["kind"]=="HAS_UNRESOLVED_CALL":
            ptr=self.gnodes[e["target"]]["provenance"]["pointer"]
            row["status"]=self.cat[ptr]
        elif e["target"] not in self.fn:row["status"]="callee_outside_journey_union"
        else:
            row["callee_id"]=e["target"]
            self.bind(fid,n,e,row,slots,receiver)
        keyid=identity("data_call",[fid,ref,name])
        self.calls[keyid]=row
    def bind(self,fid,n,e,row,slots,receiver):
        target=e["target"];f=self.fn[target];ref=row["source"];p=f.tree.args
        # Suspend/return semantics of coroutines and generators need a different model.
        if isinstance(f.tree,ast.AsyncFunctionDef) or any(isinstance(q,(ast.Yield,ast.YieldFrom)) for q in scoped(f.tree.body)):
            row["status"]="async_or_generator_not_modeled";return
        if any(isinstance(q,ast.Starred) for q in n.args) or any(q.arg is None for q in n.keywords):
            row["status"]="starred_arguments_not_modeled";return
        pos=[a.arg for a in p.posonlyargs+p.args]; original_pos=list(pos)
        positional_only={x.arg for x in p.posonlyargs}
        default_names=set(original_pos[len(original_pos)-len(p.defaults):])
        kwonly={x.arg for x in p.kwonlyargs}
        default_names|={a.arg for a,d in zip(p.kwonlyargs,p.kw_defaults) if d is not None}
        mapped=[];rule=e["attributes"].get("rule","")
        constructor=rule=="constructor_init_candidate"
        if "." in f.qualified:
            decorators={ast.unparse(d) for d in f.tree.decorator_list}
            if decorators-{"classmethod","staticmethod"}:
                row["status"]="decorated_method_binding_ambiguous";return
            if "staticmethod" not in decorators:
                if not pos or pos[0] not in {"self","cls"}:
                    row["status"]="implicit_receiver_ambiguous";return
                bound_instance=(isinstance(n.func,ast.Attribute) and
                   (rule in {"local_constructor_method","constructor_field_method_candidate","self_or_cls_method_candidate","single_known_base_super"} or
                    (isinstance(n.func.value,ast.Name) and n.func.value.id in {"self","cls"})))
                if not constructor and not bound_instance:
                    row["status"]="implicit_receiver_ambiguous";return
                receiver_parameter=pos.pop(0)
                if not constructor and "classmethod" not in decorators and receiver and rule!="single_known_base_super":
                    mapped.append((receiver_parameter,receiver,ref,"receiver_candidate"))
                # Constructor self is not an actual argument and its None
                # return must not be treated as the constructed object.
        if len(n.args)>len(pos):
            row["status"]="variadic_or_extra_positional_not_modeled";return
        names={x[0] for x in mapped}
        for i,(keyword,slot,sref) in enumerate(slots):
            if keyword is None:name=pos[i]
            else:
                name=keyword
                if name in positional_only or name not in set(pos)|kwonly:
                    row["status"]="unknown_or_variadic_keyword";return
            if name in names:row["status"]="duplicate_parameter_binding";return
            names.add(name);mapped.append((name,slot,sref,"explicit_argument"))
        if (set(pos)|kwonly)-names-default_names:
            row["status"]="missing_required_parameters";return
        for name,slot,sref,role in mapped:
            param=self.param_nodes[target][name]
            self.edge("ARGUMENT_TO_PARAMETER",slot,param,sref,e["id"],{"binding":role,"parameter":name})
            row["bindings"].append({"parameter":name,"argument_node":slot,"parameter_node":param,"role":role})
        row["status"]="bound_constructor_candidate" if constructor else "bound_call_candidate"
        row["defaulted_parameter_names"]=sorted((set(pos)|kwonly)-names)
        if not constructor:
            self.edge("RETURN_TO_CALL_RESULT",self.returns[target],row["result_node"],ref,e["id"])
            row["return_linked"]=True
    def assign(self,fid,target,value):
        ref=span(self.fn[fid],target)
        if isinstance(target,ast.Name) and target.id in self.local_names[fid]:
            self.edge("ASSIGNMENT_TO_SYMBOL",value,self.variable(fid,target.id),ref)
        elif isinstance(target,(ast.Tuple,ast.List)):
            for elt in target.elts:
                if isinstance(elt,ast.Name) and elt.id in self.local_names[fid]:
                    self.edge("UNPACK_CANDIDATE",value,self.variable(fid,elt.id),span(self.fn[fid],elt))
                else:self.boundary(fid,elt,"complex_unpack_or_state_write")
        else:self.boundary(fid,target,"state_or_nonlocal_write_deferred")
    def stmt(self,fid,n):
        f=self.fn[fid];ref=span(f,n)
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            self.boundary(fid,n,"nested_definition_not_modeled");return
        if isinstance(n,ast.Assign):
            val=self.expression(fid,n.value)
            for t in n.targets:self.assign(fid,t,val)
        elif isinstance(n,ast.AnnAssign):
            if n.value is not None:self.assign(fid,n.target,self.expression(fid,n.value))
        elif isinstance(n,ast.AugAssign):
            val=self.expression(fid,n.value)
            if isinstance(n.target,ast.Name) and n.target.id in self.local_names[fid]:
                op=self.node(fid,"expression",[ref,"augmented"],type(n.op).__name__+" update",ref)
                self.edge("EXPRESSION_DEPENDENCY",self.variable(fid,n.target.id),op,ref)
                self.edge("EXPRESSION_DEPENDENCY",val,op,ref);self.assign(fid,n.target,op)
            else:self.boundary(fid,n,"state_or_nonlocal_write_deferred")
        elif isinstance(n,ast.Return):
            if n.value is not None:
                val=self.expression(fid,n.value)
                self.edge("RETURN_EXPRESSION",val,self.returns[fid],ref)
        elif isinstance(n,(ast.For,ast.AsyncFor)):
            val=self.expression(fid,n.iter)
            if isinstance(n.target,ast.Name) and n.target.id in self.local_names[fid]:
                self.edge("ITERATION_ITEM_CANDIDATE",val,self.variable(fid,n.target.id),ref)
            else:self.boundary(fid,n.target,"complex_iteration_binding")
            for s in n.body+n.orelse:self.stmt(fid,s)
        elif isinstance(n,(ast.With,ast.AsyncWith)):
            for item in n.items:
                self.expression(fid,item.context_expr)
                if item.optional_vars:self.boundary(fid,item.optional_vars,"context_manager_binding_not_modeled")
            for s in n.body:self.stmt(fid,s)
        elif isinstance(n,ast.Delete):
            self.boundary(fid,n,"deletion_not_modeled")
        elif isinstance(n,ast.Match):
            self.expression(fid,n.subject);self.boundary(fid,n,"match_pattern_binding_not_modeled")
            for case in n.cases:
                if case.guard:self.expression(fid,case.guard)
                for s in case.body:self.stmt(fid,s)
        else:
            # Walk branch/exception bodies, but no control predicates as
            # value dependencies and no nested definition scope crossing.
            for x in ast.iter_child_nodes(n):
                if isinstance(x,ast.expr):self.expression(fid,x)
                elif isinstance(x,ast.stmt):self.stmt(fid,x)
                elif isinstance(x,ast.ExceptHandler):
                    if x.type:self.expression(fid,x.type)
                    for s in x.body:self.stmt(fid,s)
    def build(self):
        for fid in sorted(self.fn):
            for stmt in self.fn[fid].tree.body:self.stmt(fid,stmt)
        mapped={r["call_edge_id"] for r in self.calls.values() if r["call_edge_id"]}
        unmodeled=[]
        for eid,e in sorted(self.call_by_id.items()):
            if eid in mapped:continue
            attr=e["attributes"] if e["kind"]=="CALLS_STATIC" else self.gnodes[e["target"]]["attributes"]
            unmodeled.append({"call_edge_id":eid,"function_id":e["source"],
                "expression":attr["callee_expression"],"source":attr["source"],
                "reason":"unmatched_or_unsupported_lexical_site"})
        if len(mapped)+len(unmodeled)!=len(self.call_by_id):raise ValueError("Call observation accounting mismatch")
        return mapped,unmodeled


def traces_for(j,nodes,edges,calls,param_nodes,returns,*,max_steps,max_stack,max_states,max_traces):
    fids={f["function_id"] for f in j["functions"]};root=j["root_function_id"]
    local_nodes={k:n for k,n in nodes.items() if n["function_id"] in fids}
    adj=defaultdict(list)
    for e in edges.values():
        if e["source"] in local_nodes and e["target"] in local_nodes:adj[e["source"]].append(e)
    for a in adj:adj[a].sort(key=lambda e:e["id"])
    boundary_slots=set()
    for c in calls.values():
        if c["function_id"] not in fids:continue
        if c["status"] not in {"bound_call_candidate","bound_constructor_candidate"} or c["callee_id"] not in fids:
            boundary_slots.update(c["argument_nodes"])
    paths=[];limited=Counter()
    depths={f["function_id"]:f["distance"] for f in j["functions"]}
    opaque_candidates=[c for c in calls.values() if c["function_id"] in fids and
        (not c["return_linked"] or c["callee_id"] not in fids) and adj[c["result_node"]] and c["status"]!="bound_constructor_candidate"]
    opaque_candidates.sort(key=lambda c:(c["status"] in {"builtin_name_candidate","standard_library_import_candidate"},
        depths[c["function_id"]],c["source"]["file"],c["source"]["start_line"],c["result_node"]))
    roots=list(param_nodes[root].values())
    # Preserve root parameters, but reserve a portion for observed opaque
    # intermediate values. Many CLI entry functions only receive unused argv.
    groups=[("root_parameter",roots[:12],max(1,max_traces//2) if opaque_candidates else max_traces),
            ("opaque_intermediate_result",[c["result_node"] for c in opaque_candidates[:16]],max_traces)]
    if len(roots)>12:limited["root_origin_limit"]+=len(roots)-12
    if len(opaque_candidates)>16:limited["opaque_origin_limit"]+=len(opaque_candidates)-16
    for origin_kind,starts,quota in groups:
        for start in starts:
            if len(paths)>=quota:
                limited["trace_limit"]+=1;break
            origin_func=local_nodes[start]["function_id"]
            first=(start,());prev={first:None};depth={first:0};queue=deque([first])
            found={}
            while queue:
                state=queue.popleft();nid,stack=state
                if nid==returns[root] and not stack:found.setdefault("root_return_candidate",state)
                elif nid==returns[origin_func] and not stack:found.setdefault("origin_function_return_candidate",state)
                elif nid in boundary_slots:found.setdefault("opaque_call_input_candidate",state)
                elif local_nodes[nid]["kind"]=="function_return" and stack:
                    found.setdefault("downstream_return_candidate",state)
                if len(found)>=3:break
                for e in adj[nid]:
                    next_stack=stack
                    if e["kind"]=="ARGUMENT_TO_PARAMETER":
                        if len(stack)>=max_stack:limited["call_stack_limit"]+=1;continue
                        next_stack=stack+(e["call_edge_id"],)
                    elif e["kind"]=="RETURN_TO_CALL_RESULT":
                        if not stack or stack[-1]!=e["call_edge_id"]:continue
                        next_stack=stack[:-1]
                    nxt=(e["target"],next_stack)
                    if nxt in prev:continue
                    if depth[state]>=max_steps:limited["step_limit"]+=1;continue
                    if len(prev)>=max_states:limited["state_limit"]+=1;continue
                    prev[nxt]=(state,e["id"]);depth[nxt]=depth[state]+1;queue.append(nxt)
            for label in ("root_return_candidate","origin_function_return_candidate","opaque_call_input_candidate","downstream_return_candidate"):
                if label not in found or len(paths)>=quota:continue
                state=found[label];cursor=state;chain=[]
                while prev[cursor] is not None:
                    cursor,eid=prev[cursor];chain.append(eid)
                paths.append({"start_node":start,"start_kind":origin_kind,"end_node":state[0],"endpoint_kind":label,
                              "edge_ids":list(reversed(chain)),"open_call_stack":list(state[1])})
    return paths,dict(limited)


def build_dataflow(ingestion,docs,graph,resolution,catalog,journeys,*,max_steps=40,max_stack=8,max_states=3000,max_traces=8):
    if not 1<=max_steps<=200 or not 1<=max_stack<=30 or not 10<=max_states<=100000 or not 1<=max_traces<=100:
        raise ValueError("Trace budgets: steps 1–200, stack 1–30, states 10–100000, traces 1–100")
    _,fp=get_file_inventory(ingestion)
    if fp!=docs["evidence"]["snapshot"]["ingested_file_digest"]:raise ValueError("Source snapshot mismatch")
    if journeys["base_graph_sha256"]!=digest(graph) or journeys["resolution_sha256"]!=digest(resolution) or journeys["capability_sha256"]!=digest(catalog):
        raise ValueError("Journey input identity mismatch")
    index=SourceIndex(ingestion)
    if set(index.functions)!={x["id"] for x in docs["evidence"]["functions"]}:raise ValueError("Source index identity mismatch")
    g=project_graph(graph,resolution);b=Builder(index,g,resolution,journeys);mapped,unmodeled=b.build()
    models=[]
    for j in journeys["journeys"]:
        fids={x["function_id"] for x in j["functions"]}; f_calls=[c for c in b.calls.values() if c["function_id"] in fids]
        allowed_edges=[e for e in b.edges.values() if b.nodes[e["source"]]["function_id"] in fids and b.nodes[e["target"]]["function_id"] in fids]
        paths,limits=traces_for(j,b.nodes,b.edges,b.calls,b.param_nodes,b.returns,max_steps=max_steps,max_stack=max_stack,max_states=max_states,max_traces=max_traces)
        models.append({"root_function_id":j["root_function_id"],"root_function_key":j["root_function_key"],
            "function_ids":sorted(fids),"trace_witnesses":paths,"trace_limit_events":limits,
            "coverage":{"functions":len(fids),"data_nodes":sum(n["function_id"] in fids for n in b.nodes.values()),
                        "dependency_edges":len(allowed_edges),"argument_bindings":sum(e["kind"]=="ARGUMENT_TO_PARAMETER" for e in allowed_edges),
                        "return_links":sum(e["kind"]=="RETURN_TO_CALL_RESULT" for e in allowed_edges),
                        "call_statuses":dict(Counter(c["status"] for c in f_calls)),
                        "bound_calls_leaving_journey":sum(c["status"] in {"bound_call_candidate","bound_constructor_candidate"} and c["callee_id"] not in fids for c in f_calls),
                        "trace_witnesses":len(paths),"root_return_witnesses":sum(p["endpoint_kind"]=="root_return_candidate" for p in paths),
                        "root_parameter_return_witnesses":sum(p["endpoint_kind"]=="root_return_candidate" and p["start_kind"]=="root_parameter" for p in paths)}})
    return {"schema_version":"2.4","source_snapshot":docs["evidence"]["snapshot"],
            "graph_sha256":digest(graph),"resolution_sha256":digest(resolution),"journey_sha256":digest(journeys),
            "runtime_verified":False,"semantic_claims_verified":False,
            "settings":{"max_steps":max_steps,"max_stack":max_stack,"max_states":max_states,"max_traces":max_traces},
            "functions":[{"function_id":fid,"function_key":f.id,"parameters":b.param_nodes[fid],"return_node":b.returns[fid]} for fid,f in sorted(b.fn.items())],
            "nodes":sorted(b.nodes.values(),key=lambda x:x["id"]),"edges":sorted(b.edges.values(),key=lambda x:x["id"]),
            "calls":[b.calls[k] for k in sorted(b.calls)],"unmodeled_lexical_sites":unmodeled,
            "local_boundaries":b.boundaries,"journeys":models,
            "coverage":{"functions":len(b.fn),"data_nodes":len(b.nodes),"dependency_edges":len(b.edges),
                        "edge_kinds":dict(Counter(e["kind"] for e in b.edges.values())),
                        "lexical_call_sites":len(b.call_by_id),"mapped_lexical_sites":len(mapped),"unmodeled_lexical_sites":len(unmodeled),
                        "ast_calls_modeled":len(b.calls),"call_statuses":dict(Counter(c["status"] for c in b.calls.values())),
                        "local_boundaries":len(b.boundaries),"journeys":len(models),
                        "trace_witnesses":sum(len(j["trace_witnesses"]) for j in models)},
            "limitations":LIMITATIONS}


def verify_model(ingestion,docs,graph,resolution,catalog,journeys,model):
    expected=build_dataflow(ingestion,docs,graph,resolution,catalog,journeys,**model["settings"])
    if digest(expected)!=digest(model):raise ValueError("Dataflow model differs from deterministic reconstruction")
    return {"status":"passed","runtime_verified":False,"semantic_claims_verified":False,"coverage":model["coverage"],
            "model_sha256":digest(model),"checks":["source_fingerprint","journey_identity","lexical_site_accounting",
                        "argument_binding_reconstruction","call_site_tagged_return_links","bounded_matched_trace_reconstruction"]}

def explorer(model):
    esc=lambda v:html.escape(str(v),quote=True)
    nodes={r["id"]:r for r in model["nodes"]};edges={r["id"]:r for r in model["edges"]}
    fns={r["function_id"]:r["function_key"] for r in model["functions"]}
    def ref(n):
        x=n["source"];return esc(f"{x['file']}:{x['start_line']}:{x['column']}")
    calls_by_func=defaultdict(list);local_by_func=defaultdict(list);boundary_by_func=defaultdict(list);missing_by_func=defaultdict(list)
    for c in model["calls"]:calls_by_func[c["function_id"]].append(c)
    for e in edges.values():
        fid=nodes[e["source"]]["function_id"]
        if nodes[e["target"]]["function_id"]==fid and e["kind"] not in {"ARGUMENT_TO_PARAMETER","RETURN_TO_CALL_RESULT"}:local_by_func[fid].append(e)
    for r in model["local_boundaries"]:boundary_by_func[r["function_id"]].append(r)
    for r in model["unmodeled_lexical_sites"]:missing_by_func[r["function_id"]].append(r)
    out=['<header><p class="kicker">CodeMap · Data lineage</p><h1>How data moves through the application</h1><p>Static value-dependency candidates, not runtime values. Local symbols merge assignments; call/return examples are context matched.</p><div class="metrics">']
    for k in ("functions","data_nodes","dependency_edges","lexical_call_sites","mapped_lexical_sites","trace_witnesses"):
        out.append(f'<div><strong>{model["coverage"][k]}</strong><small>{esc(k.replace("_"," "))}</small></div>')
    out.append('</div></header><nav>'+''.join(f'<a href="#j{i}">{esc(j["root_function_key"])}</a>' for i,j in enumerate(model["journeys"],1))+'</nav>')
    for i,j in enumerate(model["journeys"],1):
        out.append(f'<section id="j{i}"><h2>{esc(j["root_function_key"])}</h2><p>{j["coverage"]["functions"]} functions · {j["coverage"]["argument_bindings"]} argument bindings · {j["coverage"]["return_links"]} return links</p>')
        out.append('<h3>Input-to-value dependency witnesses</h3>')
        if not j["trace_witnesses"]:out.append('<p>No input or intermediate-result witness found within the selected limits. See individual bindings and boundaries below.</p>')
        for t in j["trace_witnesses"]:
            out.append(f'<p class="tag">{esc(t["start_kind"])} → {esc(t["endpoint_kind"])} · {len(t["edge_ids"])} dependencies · {len(t["open_call_stack"])} open call frames</p><div class="path">')
            def step(n):
                return f'<div class="step"><b>{esc(n["label"])}</b><small>{esc(n["kind"])}</small><small>{ref(n)}</small></div>'
            out.append(step(nodes[t["start_node"]]))
            for eid in t["edge_ids"]:
                e=edges[eid]
                out.append(f'<div class="arrow">→<small>{esc(e["kind"].replace("_"," ").lower())}</small></div>'+step(nodes[e["target"]]))
            out.append('</div>')
        out.append('<h3>Function arguments, conversions and boundaries</h3>')
        for fid in j["function_ids"]:
            rows=calls_by_func[fid]
            local=local_by_func[fid]
            out.append(f'<details><summary>{esc(fns[fid])} · {len(rows)} calls · {len(local)} local dependencies</summary><div class="detail"><table><thead><tr><th>Call expression / source</th><th>Argument to parameter</th><th>Result status</th></tr></thead><tbody>')
            for c in rows:
                label=esc(c["expression"]);source=esc(f'{c["source"]["file"]}:{c["source"]["start_line"]}')
                bind="<br>".join(esc(nodes[b["argument_node"]]["label"]+" → "+b["parameter"]) for b in c["bindings"])
                callee=esc(fns.get(c["callee_id"],""))
                extra=" (outside this journey)" if c["callee_id"] and c["callee_id"] not in j["function_ids"] else ""
                out.append(f'<tr><td><b>{label}</b><small>{source}</small><small>{callee}</small></td><td>{bind or "—"}</td><td>{esc(c["status"]+extra)}<small>{"Return candidate linked" if c["return_linked"] else "No return link"}</small></td></tr>')
            out.append('</tbody></table><h4>Local value dependencies</h4><table><thead><tr><th>From</th><th>Relationship</th><th>To</th></tr></thead><tbody>')
            for e in local:out.append(f'<tr><td>{esc(nodes[e["source"]]["label"])}</td><td>{esc(e["kind"])}<small>{esc(e["source_ref"]["file"])}:{e["source_ref"]["start_line"]}</small></td><td>{esc(nodes[e["target"]]["label"])}</td></tr>')
            out.append('</tbody></table><h4>Analysis boundaries</h4><ul>')
            for r in boundary_by_func[fid]:out.append(f'<li>{esc(r["reason"])} · {esc(r["source"]["file"])}:{r["source"]["start_line"]}</li>')
            for r in missing_by_func[fid]:out.append(f'<li>{esc(r["expression"])} · {esc(r["reason"])} · {esc(r["source"]["file"])}:{r["source"]["start_line"]}</li>')
            out.append('</ul></div></details>')
        out.append('</section>')
    out.append('<section><h2>Coverage and limitations</h2><p>Unmodeled lexical sites: '+str(model["coverage"]["unmodeled_lexical_sites"])+' · Local boundaries: '+str(model["coverage"]["local_boundaries"])+'</p><ul>'+''.join('<li>'+esc(x)+'</li>' for x in model["limitations"])+'</ul></section>')
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CodeMap · Data lineage</title><style>
*{box-sizing:border-box}body{background:#f3f6fa;color:#1b2b40;font:15px/1.5 system-ui,sans-serif;margin:0}main{max-width:1250px;margin:auto;padding:24px}header,section{background:white;border:1px solid #dbe5ed;border-radius:14px;padding:24px;margin-bottom:20px}h1{font-size:34px;line-height:1.15;margin:8px 0}h2{font-size:22px;overflow-wrap:anywhere}.kicker{color:#147465;font-weight:700;text-transform:uppercase;font-size:12px;letter-spacing:.09em}.metrics{display:flex;gap:10px;flex-wrap:wrap}.metrics div{background:#edf7f5;border:1px solid #c8e6de;border-radius:9px;min-width:120px;padding:12px;flex:1}.metrics strong{font-size:25px;display:block}small{display:block;color:#536b80;font-size:12px;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:18px}a{color:#146c83}.tag{color:#116b5e;font-size:13px}.path{display:flex;gap:10px;align-items:center;overflow-x:auto;padding:7px 0 16px}.step{min-width:160px;max-width:250px;flex-shrink:0;background:#ecf8f5;border:1px solid #9cccbe;padding:10px;border-radius:8px;overflow-wrap:anywhere}.arrow{min-width:65px;max-width:120px;text-align:center;color:#147465;font-weight:600}details{border:1px solid #dce4eb;border-radius:8px;margin:8px 0}summary{padding:12px;cursor:pointer;overflow-wrap:anywhere}.detail{padding:12px;overflow-x:auto}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:13px}td,th{padding:9px;text-align:left;vertical-align:top;border-bottom:1px solid #e4eaef;overflow-wrap:anywhere}th{background:#f1f5f8}@media(max-width:650px){main{padding:10px}header,section{padding:14px}h1{font-size:27px}table{min-width:550px}}
</style></head><body><main>'''+''.join(out)+'''</main></body></html>'''


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    for cmd in ("build","verify"):
        a=sub.add_parser(cmd)
        for arg in ("source","run-dir","graph","resolution-dir","journey-dir","output-dir"):a.add_argument("--"+arg,type=Path,required=True)
        a.add_argument("--include-tests",action="store_true")
        if cmd=="build":
            a.add_argument("--max-steps",type=int,default=40);a.add_argument("--max-stack",type=int,default=8)
            a.add_argument("--max-states",type=int,default=3000);a.add_argument("--max-traces",type=int,default=8)
    a=p.parse_args(argv)
    try:
        if not a.source.is_dir():raise ValueError("Use the exact local source checkout")
        out=a.output_dir.resolve()
        if any(out==r or r in out.parents for r in (a.source.resolve(),a.run_dir.resolve(),a.graph.resolve().parent,a.resolution_dir.resolve(),a.journey_dir.resolve())):raise ValueError("Choose output outside input directories")
        if a.command=="build" and out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError("Choose a fresh empty output directory")
        docs,names=load_models(a.run_dir/"codemap");g=read(a.graph);audit(g,docs,names)
        r=read(a.resolution_dir/"resolution_model.json");c=read(a.resolution_dir/"enhanced_capability_model.json")
        j=read(a.journey_dir/"operation_journeys.json")
        from src.ingest import CodeIngestor
        from src.architecture_pipeline import TEST_IGNORE_PATTERNS
        ing=CodeIngestor(ignore_patterns=set() if a.include_tests else TEST_IGNORE_PATTERNS).ingest(str(a.source))
        verify_resolution(ing,docs,g,r,c);verify_journeys(ing,docs,g,r,c,j)
        args=(ing,docs,g,r,c,j)
        if a.command=="build":
            m=build_dataflow(*args,max_steps=a.max_steps,max_stack=a.max_stack,max_states=a.max_states,max_traces=a.max_traces)
            quality=verify_model(*args,m)
            out.mkdir(parents=True,exist_ok=True)
            write(out/"interprocedural_dataflow.json",m);write(out/"dataflow_quality.json",quality)
            (out/"dataflow_explorer.html").write_text(explorer(m),encoding="utf-8")
        else:
            m=read(out/"interprocedural_dataflow.json");quality=verify_model(*args,m)
            if explorer(m)!=(out/"dataflow_explorer.html").read_text(encoding="utf-8"):raise ValueError("Explorer differs from model")
        print(json.dumps({**quality,"additional_llm_requests":0,"output":str(out)},indent=2));return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
        print("Interprocedural dataflow error: "+str(exc),file=sys.stderr);return 1

if __name__=="__main__":raise SystemExit(main())

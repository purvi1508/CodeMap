"""V2.3 conservative Python call-resolution overlay. Source verified, no execution.

Base evidence is immutable. New edges are candidates, not runtime facts.
Only unambiguous lexical observations are upgraded in a separate projection.
"""
from __future__ import annotations
import argparse
import ast
import builtins
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from .architecture_views import SourceIndex
from .architecture_evidence import get_file_inventory, source_ref
from .code_knowledge_graph import audit, digest, identity, load_models, read, write
from .capability_model import build_capabilities, report

LIMITATIONS = [
    "Only indexed Python top-level functions and direct class methods are analyzed.",
    "Direct unconditional single assignments to local names and narrow constructor fields are tracked; conditional/loop assignments and dynamic dispatch remain unresolved.",
    "Single known inheritance chain only; multiple inheritance, unknown ancestors, decorators, monkey patches, descriptors and runtime bindings are not modeled.",
    "self/cls and constructor-based method targets are static candidates; subclass overrides and runtime mutation may differ.",
    "Only explicit absl.app.run callback declarations are recognized; no arbitrary callback or registry dispatch guessing.",
    "Original resolved candidates are retained, not independently revalidated by this extension.",
    "No execution order, runtime traces, cross-function data flow, or semantic correctness is established.",
]

class Scoped(ast.NodeVisitor):
    """Collect lexical nodes without crossing function/class/lambda scope."""
    def __init__(self,body):
        self.calls=[]; self.stores=Counter(); self.bindings=Counter(); self.attribute_stores=Counter()
        self.opaque=False
        for stmt in body: self.visit(stmt)
    def visit_Call(self,node):
        if isinstance(node.func,(ast.Name,ast.Attribute)):
            self.calls.append(node)
        self.generic_visit(node)
    def visit_Name(self,node):
        if isinstance(node.ctx,(ast.Store,ast.Del)):
            self.stores[node.id]+=1
    def visit_Attribute(self,node):
        if isinstance(node.ctx,(ast.Store,ast.Del)) and token(node):
            self.attribute_stores[token(node)]+=1
        self.generic_visit(node)
    def visit_Import(self,node):
        for a in node.names: self.bindings[a.asname or a.name.split(".")[0]]+=1
    def visit_ImportFrom(self,node):
        for a in node.names:
            if a.name=="*": self.opaque=True
            else: self.bindings[a.asname or a.name]+=1
    def visit_FunctionDef(self,node):
        self.bindings[node.name]+=1
    visit_AsyncFunctionDef=visit_FunctionDef
    visit_ClassDef=visit_FunctionDef
    def visit_Lambda(self,node): pass
    def visit_Global(self,node):
        for x in node.names:self.bindings[x]+=1
    visit_Nonlocal=visit_Global
    def visit_ExceptHandler(self,node):
        if node.name:self.bindings[node.name]+=1
        self.generic_visit(node)
    def visit_MatchAs(self,node):
        if node.name:self.bindings[node.name]+=1
        self.generic_visit(node)
    def visit_MatchStar(self,node):
        if node.name:self.bindings[node.name]+=1
    def visit_MatchMapping(self,node):
        if node.rest:self.bindings[node.rest]+=1
        self.generic_visit(node)
    def visit_ListComp(self,node):
        # Separate bindings; walrus assignments or suspension may affect outer scope.
        if any(isinstance(x,ast.NamedExpr) for x in ast.walk(node)):
            self.opaque=True
    visit_SetComp=visit_ListComp
    visit_DictComp=visit_ListComp
    visit_GeneratorExp=visit_ListComp

def params(fn):
    a=fn.tree.args
    return {x.arg for x in a.posonlyargs+a.args+a.kwonlyargs+([a.vararg] if a.vararg else [])+([a.kwarg] if a.kwarg else [])}

def token(node):
    if isinstance(node,ast.Name): return node.id
    if isinstance(node,ast.Attribute):
        base=token(node.value)
        if base:return base+"."+node.attr
    return None

def main_guard(stmt):
    if not isinstance(stmt,ast.If):return False
    t=stmt.test
    if not isinstance(t,ast.Compare) or len(t.ops)!=1 or not isinstance(t.ops[0],ast.Eq) or len(t.comparators)!=1:return False
    v=[t.left,t.comparators[0]]
    return any(isinstance(x,ast.Name) and x.id=="__name__" for x in v) and any(isinstance(x,ast.Constant) and x.value=="__main__" for x in v)

class Resolver:
    def __init__(self,index):
        self.index=index; self.symbols=defaultdict(list); self.classes=defaultdict(list)
        self.scopes={}; self.field_types={}
        for mod in index.modules.values():
            self.scopes[mod.name]=Scoped(mod.tree.body)
            for f in mod.functions:
                self.symbols[(mod.name,f.qualified)].append(f)
            for stmt in mod.tree.body:
                if isinstance(stmt,ast.ClassDef):
                    self.classes[(mod.name,stmt.name)].append(stmt)

        # A narrow field rule: one direct constructor assignment in __init__
        # and no other lexical writes to that field in any direct class method.
        for ck,classes in self.classes.items():
            if len(classes)!=1:continue
            cls=classes[0];mod=index.modules[ck[0]]
            methods=[x for x in cls.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))]
            inits=[x for x in methods if x.name=="__init__"]
            if len(inits)!=1 or inits[0].decorator_list:continue
            stores=Counter()
            for m in methods:
                stores.update(Scoped(m.body).attribute_stores)
            init=inits[0]; args=init.args.posonlyargs+init.args.args
            if not args or args[0].arg!="self":continue
            scope=Scoped(init.body)
            if scope.stores["self"] or scope.bindings["self"] or scope.opaque:continue
            bound=set(scope.stores)|set(scope.bindings)|{a.arg for a in init.args.posonlyargs+init.args.args+init.args.kwonlyargs+([init.args.vararg] if init.args.vararg else [])+([init.args.kwarg] if init.args.kwarg else [])}
            for stmt in init.body:
                if not isinstance(stmt,ast.Assign) or len(stmt.targets)!=1 or not isinstance(stmt.value,ast.Call):continue
                field=token(stmt.targets[0]); constructor=token(stmt.value.func)
                if not field or not field.startswith("self.") or field.count(".")!=1 or stores[field]!=1 or not constructor or constructor.split(".")[0] in bound:continue
                # If any method uses a different receiver name, avoid inferring
                # from field writes which this narrow analysis would not see.
                if any(not (m.args.posonlyargs+m.args.args) or (m.args.posonlyargs+m.args.args)[0].arg not in {"self","cls"} for m in methods):continue
                key=self.class_key(mod,stmt.value.func)
                if key:self.field_types[(ck,field.split(".")[1])]=key

    def module_symbol(self,mod,name):
        root,_,tail=name.partition(".")
        scope=self.scopes[mod.name]
        if scope.opaque or scope.stores[root] or scope.bindings[root]!=1 or any(x.split(".")[0]==root for x in scope.attribute_stores):
            return None
        if root in mod.imports:
            target,member,_=mod.imports[root]
            full=".".join(x for x in (target,member,tail) if x)
            resolved=self.index.resolve_import(mod,name)
            if resolved:
                mid,full=resolved
                return mid,full[len(mid):].lstrip(".")
            return "external",full
        return mod.name,name

    def class_key(self,mod,node):
        name=token(node)
        key=self.module_symbol(mod,name) if name else None
        return key if key and len(self.classes.get(key,[]))==1 and not self.classes[key][0].decorator_list else None

    def method(self,key,name,skip=False,seen=None):
        seen=set() if seen is None else seen
        if key in seen:return None
        seen.add(key)
        cls=self.classes[key][0]
        # A class body with non-method rebinding of the same attribute is ambiguous.
        scope=Scoped(cls.body)
        found=self.symbols.get((key[0],key[1]+"."+name),[])
        if not skip:
            if scope.stores[name] or scope.bindings[name]>1:return None
            if len(found)==1:
                decorators={token(d) for d in found[0].tree.decorator_list}
                return found[0] if decorators <= {"classmethod","staticmethod"} else None
            if found or scope.bindings[name]:return None
        if len(cls.bases)!=1:return None
        parent=self.class_key(self.index.modules[key[0]],cls.bases[0])
        return self.method(parent,name,seen=seen) if parent else None

    def direct(self,mod,name):
        key=self.module_symbol(mod,name)
        if not key or key[0]=="external":return None
        exact=self.symbols.get(key,[])
        # Only top-level functions here; qualified class methods are resolved
        # explicitly against their class (including inherited methods).
        if "." not in key[1]:
            return exact[0] if len(exact)==1 else None
        cls,_,method=key[1].rpartition(".")
        ck=(key[0],cls)
        return self.method(ck,method) if len(self.classes.get(ck,[]))==1 else None

    def lookup(self,mod,node,local,blocked,self_key=None,self_name=None):
        """Return (kind, target, reason), or None; target is indexed function/class."""
        name=token(node)
        if name:
            root,_,tail=name.partition(".")
            if root in local:
                kind,target,_=local[root]
                if not tail and kind=="function":return kind,target,"local_function_alias"
                if tail and "." not in tail and kind=="instance":
                    f=self.method(target,tail)
                    if f:return "function",f,"local_constructor_method"
                if not tail and kind=="class":return kind,target,"local_class_alias"
                if tail and "." not in tail and kind=="class":
                    f=self.method(target,tail)
                    if f:return "function",f,"local_class_alias_method"
                return None
            if root==self_name and self_key and tail:
                if "." not in tail:
                    f=self.method(self_key,tail)
                    if f:return "function",f,"self_or_cls_method_candidate"
                elif self_name=="self" and tail.count(".")==1:
                    field,method=tail.split(".")
                    key=self.field_types.get((self_key,field))
                    if key:
                        f=self.method(key,method)
                        if f:return "function",f,"constructor_field_method_candidate"
                return None
            if root in blocked:return None
            f=self.direct(mod,name)
            if f:return "function",f,"unambiguous_module_binding"
            key=self.class_key(mod,node)
            if key:return "class",key,"indexed_class"
        if isinstance(node,ast.Attribute) and isinstance(node.value,ast.Call):
            c=node.value
            if isinstance(c.func,ast.Name) and c.func.id=="super" and not c.args and not c.keywords and self_key and "super" not in blocked and "super" not in mod.imports and not (self.scopes[mod.name].stores["super"] or self.scopes[mod.name].bindings["super"]):
                f=self.method(self_key,node.attr,skip=True)
                if f:return "function",f,"single_known_base_super"
        return None

    def function(self,fn):
        mod=self.index.modules[fn.module]
        scope=Scoped(fn.tree.body)
        blocked=set(scope.stores)|set(scope.bindings)|params(fn)
        local={}; resolutions=[]
        if scope.opaque:return resolutions
        mutated={x.split(".")[0] for x in scope.attribute_stores}
        # Track only simple writes at top-level, after their RHS is evaluated.
        # All writes anywhere in the function count towards uniqueness.
        ckey=None; selfname=None
        if "." in fn.qualified:
            cls=fn.qualified.rpartition(".")[0]
            if len(self.classes.get((mod.name,cls),[]))==1:
                args=fn.tree.args.posonlyargs+fn.tree.args.args
                decorators={token(d) for d in fn.tree.decorator_list}
                if args and (not decorators or decorators=={"classmethod"}) and not scope.stores[args[0].arg] and not scope.bindings[args[0].arg] and args[0].arg not in mutated:
                    if args[0].arg in {"self","cls"}:
                        ckey=(mod.name,cls);selfname=args[0].arg
        for stmt in fn.tree.body:
            calls=Scoped([stmt]).calls
            for call in calls:
                v=self.lookup(mod,call.func,local,blocked,ckey,selfname)
                if v and v[0]=="function":
                    resolutions.append((call,v[1],v[2]))
                elif v and v[0]=="class":
                    init=self.method(v[1],"__init__")
                    if init:resolutions.append((call,init,"constructor_init_candidate"))
            target,value=None,None
            if isinstance(stmt,ast.Assign) and len(stmt.targets)==1:
                target,value=stmt.targets[0],stmt.value
            elif isinstance(stmt,ast.AnnAssign):
                target,value=stmt.target,stmt.value
            if not isinstance(target,ast.Name) or value is None:continue
            name=target.id
            if scope.stores[name]!=1 or scope.bindings[name] or name in params(fn) or name in mutated:continue
            if isinstance(value,ast.Call):
                v=self.lookup(mod,value.func,local,blocked,ckey,selfname)
                if v and v[0]=="class":
                    local[name]=("instance",v[1],"constructor_assignment")
            else:
                v=self.lookup(mod,value,local,blocked,ckey,selfname)
                if v and v[0] in {"function","class"}:local[name]=v
        return resolutions

    def callbacks(self):
        result=[]
        for mod in self.index.modules.values():
            for stmt in mod.tree.body:
                if not main_guard(stmt):continue
                for child in stmt.body:
                    if not isinstance(child,ast.Expr) or not isinstance(child.value,ast.Call):continue
                    call=child.value; name=token(call.func)
                    if not name or self.module_symbol(mod,name)!=("external","absl.app.run"):continue
                    callback=call.args[0] if call.args else next((k.value for k in call.keywords if k.arg=="main"),None)
                    if not callback:continue
                    v=self.lookup(mod,callback,{},set())
                    if v and v[0]=="function":
                        result.append({"framework":"absl","launcher":"absl.app.run",
                            "callback_expression":token(callback),"function_id":v[1].id,
                            "source":source_ref(mod.path,call.lineno,call.end_lineno),
                            "source_column":call.col_offset,"declaring_module":mod.name,
                            "target_source":source_ref(v[1].path,v[1].start,v[1].end),
                            "status":"explicit_framework_callback_candidate"})
        return result


def build_resolution(ingestion,docs,graph):
    evidence=docs["evidence"]
    # Fingerprint all ingested files, not just parsed Python functions.
    _,fingerprint=get_file_inventory(ingestion)
    if fingerprint!=evidence["snapshot"]["ingested_file_digest"]:
        raise ValueError("Source snapshot mismatch: use the exact analyzed commit and ingestion exclusions")
    index=SourceIndex(ingestion)
    if set(index.functions)!={r["id"] for r in evidence["functions"]} or set(index.modules)!={r["id"] for r in evidence["modules"]}:
        raise ValueError("Source index identity mismatch")
    resolver=Resolver(index)
    fn_ids={n["key"]:n["id"] for n in graph["nodes"] if n["kind"]=="function"}
    observations={n["provenance"]["pointer"]:n for n in graph["nodes"] if n["kind"]=="call_observation"}
    baseline=defaultdict(list)
    for i,r in enumerate(evidence["call_sites"]):
        baseline[(r["caller_id"],r["callee_expression"],r["source"]["start_line"])].append((i,r))
    upgraded=[]; seen=set(); skipped=Counter()
    for fn in index.functions.values():
        for call,target,rule in resolver.function(fn):
            key=(fn.id,ast.unparse(call.func),call.lineno)
            candidates=baseline[key]
            if len(candidates)!=1:
                skipped["ambiguous_or_missing_lexical_site"]+=1
                continue
            i,r=candidates[0]
            if r["callee_id"] is not None or i in seen:continue
            pointer="/call_sites/"+str(i)
            obs=observations[pointer]
            upgraded.append({"evidence_pointer":pointer,"observation_id":obs["id"],
               "caller_id":fn_ids[fn.id],"callee_id":fn_ids[target.id],
               "caller_function_key":fn.id,"callee_function_key":target.id,
               "callee_expression":r["callee_expression"],"original_status":r["status"],
               "source":r["source"],"target_source":source_ref(target.path,target.start,target.end),
               "source_column":call.col_offset,"rule":rule,"status":"additional_static_candidate"})
            seen.add(i)
    # Classify remaining calls by observed binding evidence only; don't claim a
    # missing import is installed, or that every bare name is a builtin.
    remaining=[]
    function_scopes={f.id:Scoped(f.tree.body) for f in index.functions.values()}
    for i,r in enumerate(evidence["call_sites"]):
        if r["callee_id"] is not None or i in seen:continue
        f=index.functions[r["caller_id"]]; mod=index.modules[f.module]
        root=r["callee_expression"].split(".")[0]
        scope=function_scopes[f.id]
        blocked=set(scope.stores)|set(scope.bindings)|params(f)
        bound=resolver.module_symbol(mod,r["callee_expression"]) if root not in blocked else None
        if bound and bound[0]=="external":
            first=bound[1].split(".")[0]
            category="standard_library_import_candidate" if first in sys.stdlib_module_names else "external_import_candidate"
        elif bound and bound[0]!="external":
            category="internal_binding_unresolved"
        elif root not in blocked and root not in mod.imports and not resolver.scopes[mod.name].stores[root] and not resolver.scopes[mod.name].bindings[root] and root in vars(builtins) and r["callee_expression"]==root:
            category="builtin_name_candidate"
        else:category="dynamic_or_unknown"
        remaining.append({"evidence_pointer":"/call_sites/"+str(i),"category":category})
    total=len(evidence["call_sites"]); base=sum(r["callee_id"] is not None for r in evidence["call_sites"])
    if base+len(upgraded)+len(remaining)!=total:raise ValueError("Call-site accounting mismatch")
    callbacks=resolver.callbacks()
    return {"schema_version":"2.2","source_snapshot":evidence["snapshot"],
            "graph_sha256_canonical":digest(graph),"runtime_verified":False,
            "additional_candidates":sorted(upgraded,key=lambda x:x["evidence_pointer"]),
            "callback_declarations":callbacks,"remaining_observations":remaining,
            "coverage":{"lexical_calls":total,"original_resolved":base,"new_resolved_candidates":len(upgraded),
                "combined_resolved_candidates":base+len(upgraded),"remaining_unresolved":len(remaining),
                "remaining_categories":dict(Counter(r["category"] for r in remaining)),
                "rules":dict(Counter(r["rule"] for r in upgraded)),"callback_declarations":len(callbacks),
                "skipped":dict(skipped)},"limitations":LIMITATIONS}


def project_graph(graph,model):
    """Transient graph for V2.2 compatibility; not a V2.1 audited artifact.

    Keep the base observations as nodes, suppress their unresolved links in
    this projection only, and add candidates with overlay provenance.
    """
    if model["graph_sha256_canonical"]!=digest(graph):
        raise ValueError("Resolution overlay does not match original graph")
    graph_view={**graph,"nodes":list(graph["nodes"]),"edges":list(graph["edges"])}
    replacement={r["observation_id"] for r in model["additional_candidates"]}
    graph_view["edges"]=[e for e in graph_view["edges"] if not (e["kind"]=="HAS_UNRESOLVED_CALL" and e["target"] in replacement)]
    nodes={n["id"]:n for n in graph_view["nodes"]}
    for i,r in enumerate(model["additional_candidates"]):
        graph_view["edges"].append({
            "id":identity("resolution_edge",r["evidence_pointer"]),"kind":"CALLS_STATIC",
            "source":r["caller_id"],"target":r["callee_id"],"status":r["status"],
            "attributes":r,"source_refs":[r["source"],r["target_source"]],
            "provenance":{"artifact":"resolution_overlay","pointer":"/additional_candidates/"+str(i),"primary":False},
            "runtime_observed":False})
    fn_ids={n["key"]:n["id"] for n in nodes.values() if n["kind"]=="function"}
    for i,r in enumerate(model["callback_declarations"]):
        nid=identity("callback_entry",[r["source"],r["source_column"],r["function_id"]])
        # V2.2 recognizes main_guard. Preserve the specific framework and
        # resolution rule in attributes, without rewriting original declarations.
        attr={**r,"kind":"main_guard","target":r["callback_expression"],
              "resolution_status":r["status"]}
        provenance={"artifact":"resolution_overlay","pointer":"/callback_declarations/"+str(i),"primary":False}
        graph_view["nodes"].append({"id":nid,"key":nid,"kind":"entry_declaration",
            "label":r["launcher"]+" → "+r["callback_expression"],"status":r["status"],
            "attributes":attr,"source_refs":[r["source"],r["target_source"]],
            "provenance":provenance,"runtime_observed":False})
        graph_view["edges"].append({"id":identity("callback_edge",nid),"kind":"HANDLER_CANDIDATE",
            "source":nid,"target":fn_ids[r["function_id"]],"status":r["status"],
            "attributes":r,"source_refs":[r["source"],r["target_source"]],
            "provenance":provenance,"runtime_observed":False})
    graph_view["nodes"].sort(key=lambda n:n["id"])
    graph_view["edges"].sort(key=lambda e:e["id"])
    graph_view["coverage"]={**graph["coverage"],"projection_only":True,
        "base_graph_sha256":digest(graph),"resolution_overlay_sha256":digest(model),
        "node_kinds":dict(Counter(n["kind"] for n in graph_view["nodes"])),
        "edge_kinds":dict(Counter(e["kind"] for e in graph_view["edges"])),
        "resolved_calls":model["coverage"]["combined_resolved_candidates"],
        "unresolved_calls":model["coverage"]["remaining_unresolved"],
        "entry_declarations":graph["coverage"]["entry_declarations"]+len(model["callback_declarations"])}
    return graph_view


def verify(ingestion,docs,graph,model,capabilities=None):
    expected=build_resolution(ingestion,docs,graph)
    if digest(expected)!=digest(model):
        raise ValueError("Resolution overlay differs from deterministic reconstruction")
    if capabilities is not None:
        projected=project_graph(graph,model)
        expected_cap=build_capabilities(projected,**capabilities["settings"])
        if digest(expected_cap)!=digest(capabilities):
            raise ValueError("Enhanced capability catalog differs from reconstruction")
    return {"status":"passed","coverage":model["coverage"],"runtime_verified":False,
        "semantic_claims_verified":False,"graph_sha256_canonical":digest(graph),
        "checks":["source_fingerprint","source_index_identity","lexical_site_accounting","deterministic_reconstruction"]+
            (["enhanced_capability_reconstruction"] if capabilities is not None else [])}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("build","verify"):
        p=sub.add_parser(name)
        p.add_argument("--source",type=Path,required=True,help="Exact local checkout, not remote URL")
        p.add_argument("--run-dir",type=Path,required=True)
        p.add_argument("--graph",type=Path,required=True)
        p.add_argument("--include-tests",action="store_true")
        if name=="build":
            p.add_argument("--output-dir",type=Path,required=True)
            p.add_argument("--limit",type=int,default=12)
        else:p.add_argument("--output-dir",type=Path,required=True)
    a=parser.parse_args(argv)
    try:
        if not a.source.is_dir():raise ValueError("--source must be an existing local checkout")
        docs,names=load_models(a.run_dir/"codemap")
        graph=read(a.graph);audit(graph,docs,names)
        out=a.output_dir.resolve()
        for root in (a.source.resolve(),a.run_dir.resolve(),a.graph.resolve().parent):
            if out==root or root in out.parents:raise ValueError("Choose output outside all inputs")
        if a.command=="build" and out.exists() and (not out.is_dir() or any(out.iterdir())):
            raise ValueError("Choose a fresh empty output directory")
        from src.ingest import CodeIngestor
        from src.architecture_pipeline import TEST_IGNORE_PATTERNS
        ing=CodeIngestor(ignore_patterns=set() if a.include_tests else TEST_IGNORE_PATTERNS).ingest(str(a.source))
        if a.command=="build":
            model=build_resolution(ing,docs,graph)
            projection=project_graph(graph,model)
            cap=build_capabilities(projection,limit=a.limit)
            quality=verify(ing,docs,graph,model,cap)
            out.mkdir(parents=True,exist_ok=True)
            write(out/"resolution_model.json",model)
            write(out/"resolution_quality.json",quality)
            write(out/"enhanced_capability_model.json",cap)
            # Not exported as a V2.1 graph; the projection is reproducible in memory.
            (out/"enhanced_capability_report.md").write_text(report(cap,projection),encoding="utf-8")
            print(json.dumps({"status":quality["status"],"coverage":model["coverage"],
                "enhanced_capability_coverage":cap["coverage"],"additional_llm_requests":0,"output":str(out)},indent=2))
        else:
            print(json.dumps(verify(ing,docs,graph,read(out/"resolution_model.json"),
                read(out/"enhanced_capability_model.json")),indent=2))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
        print("Call resolution error: "+str(exc),file=sys.stderr);return 1

if __name__=="__main__":
    raise SystemExit(main())

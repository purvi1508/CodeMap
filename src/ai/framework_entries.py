"""Lexical framework entry declarations, without importing target repositories.

A route declaration is not proof of a mounted URL, executed task or runtime
reachability. Resolve only exact indexed handlers; retain unknown targets.
"""
import ast
from collections import Counter, defaultdict
import json

HTTP = {"get","post","put","patch","delete","head","options","trace"}
DJANGO_ROUTES = {"django.urls.path","django.urls.re_path","django.conf.urls.url"}
CONSTRUCTORS = {"fastapi.FastAPI":"fastapi","fastapi.APIRouter":"fastapi",
                "fastapi.routing.APIRouter":"fastapi","flask.Flask":"flask",
                "flask.Blueprint":"flask","celery.Celery":"celery",
                "click.Group":"click","typer.Typer":"typer"}
BOOTSTRAPS = {"django.core.wsgi.get_wsgi_application":"django_wsgi",
              "django.core.asgi.get_asgi_application":"django_asgi"}
DJANGO_METHODS = HTTP | {"dispatch"}
DJANGO_COMMAND_BASES = {"django.core.management.base.BaseCommand",
                        "django.core.management.base.AppCommand",
                        "django.core.management.base.LabelCommand"}


def symbol(n):
    if isinstance(n,ast.Name): return n.id
    if isinstance(n,ast.Attribute):
        base=symbol(n.value)
        return base+"."+n.attr if base else None
    return None


def argument(call, index, *names):
    for kw in call.keywords:
        if kw.arg in names: return kw.value
    return call.args[index] if index < len(call.args) else None


def literal(n):
    # Exclude dynamic expressions and bound string length; no token values or
    # arbitrary code expressions are serialized as routes.
    if isinstance(n,ast.Constant) and isinstance(n.value,str):
        return n.value[:200]
    return None


def methods(n):
    if isinstance(n,(ast.List,ast.Tuple,ast.Set)):
        vals=[literal(v) for v in n.elts]
        if all(v and v.lower() in HTTP for v in vals):
            return sorted(set(v.upper() for v in vals))
    return []


def ref(mod,n):
    return {"file":mod.path,"start_line":n.lineno,"end_line":n.end_lineno or n.lineno}


def targets(stmt):
    if isinstance(stmt,ast.Assign): return stmt.targets
    if isinstance(stmt,(ast.AnnAssign,ast.AugAssign)): return [stmt.target]
    return []


def module_bindings(mod):
    """Exact imports plus top-level single-assignment constructor/API objects.

    Conservative around explicit top-level rebindings; dynamic runtime shadowing
    and conditional imports are outside this lexical model.
    """
    aliases={}
    counts=Counter()
    for node in mod.tree.body:
        if isinstance(node,ast.Import):
            for a in node.names:
                key=a.asname or a.name.split(".")[0]
                aliases[key]=a.name if a.asname else key
                counts[key]+=1
        elif isinstance(node,ast.ImportFrom) and not node.level:
            for a in node.names:
                if a.name!="*":
                    key=a.asname or a.name
                    aliases[key]=(node.module or "")+"."+a.name
                    counts[key]+=1
        elif isinstance(node,ast.ImportFrom):
            # Relative imports are handled by SourceIndex for target resolution.
            for a in node.names:
                counts[a.asname or a.name]+=1
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            counts[node.name]+=1
        else:
            for t in targets(node):
                for sub in ast.walk(t):
                    if isinstance(sub,ast.Name) and isinstance(sub.ctx,ast.Store):
                        counts[sub.id]+=1
    aliases={k:v for k,v in aliases.items() if counts[k]==1}
    def qualified(n):
        s=symbol(n)
        if not s: return None
        root,sep,tail=s.partition(".")
        if root not in aliases: return None
        return aliases[root]+(sep+tail if sep else "")
    objects={}
    for stmt in mod.tree.body:
        value=getattr(stmt,"value",None)
        if isinstance(value,ast.Call):
            framework=CONSTRUCTORS.get(qualified(value.func))
            if qualified(value.func)=="click.group":
                framework="click"
            if framework:
                for t in targets(stmt):
                    if isinstance(t,ast.Name) and counts[t.id]==1:
                        objects[t.id]=framework
    # @click.group() defines a group object rather than an ordinary function.
    for stmt in mod.tree.body:
        if isinstance(stmt,(ast.FunctionDef,ast.AsyncFunctionDef)) and counts[stmt.name]==1:
            if any(qualified(d.func if isinstance(d,ast.Call) else d)=="click.group" for d in stmt.decorator_list):
                objects[stmt.name]="click"
    return qualified,objects,counts


def find_framework_entries(index):
    result=[]
    functions=defaultdict(list)
    classes=defaultdict(list)
    bindings={m.name:module_bindings(m) for m in index.modules.values()}
    for fn in index.functions.values(): functions[(fn.module,fn.qualified)].append(fn)
    for m in index.modules.values():
        for n in m.tree.body:
            if isinstance(n,ast.ClassDef): classes[(m.name,n.name)].append(n)

    def resolve(mod,expr,table):
        s=symbol(expr)
        if not s: return []
        root=s.split(".")[0]
        if bindings[mod.name][2][root]!=1 and root in mod.imports:
            return []
        # SourceIndex resolves exact imports (including relative aliases).
        imp=index.resolve_import(mod,s)
        if imp:
            mid,full=imp
            q=full[len(mid):].lstrip(".")
        else:
            mid,q=mod.name,s
        if bindings[mid][2][q.split(".")[0]]!=1:
            return []
        return table.get((mid,q),[])

    def resolve_class_view(mod,expr):
        if not isinstance(expr,ast.Call) or not isinstance(expr.func,ast.Attribute) or expr.func.attr!="as_view":
            return []
        candidates=resolve(mod,expr.func.value,classes)
        if len(candidates)!=1: return []
        cls=candidates[0]
        imp=index.resolve_import(mod,symbol(expr.func.value))
        mid=imp[0] if imp else mod.name
        # Do not guess which inherited method is dispatched. Only explicitly
        # declared common HTTP handlers of a View-like class are candidates.
        q,_,_=bindings[mid]
        known_bases={"django.views.View","django.views.generic.View","django.views.generic.base.View",
                     "django.views.generic.TemplateView","django.views.generic.base.TemplateView",
                     "django.views.generic.DetailView","django.views.generic.ListView",
                     "django.views.generic.edit.FormView","django.views.generic.RedirectView"}
        if not any(q(b) in known_bases for b in cls.bases): return []
        return [fs[0] for (m,name),fs in functions.items() if m==mid and
                name.rpartition(".")[0]==cls.name and name.rpartition(".")[2] in DJANGO_METHODS and len(fs)==1]

    def emit(mod,n,kind,framework,target,fn=None,route=None,http=None,status=None,extra=None):
        loc=ref(mod,n)
        record={"kind":kind,"framework":framework,"target":target,"function_id":fn.id if fn else None,
                "source":loc,"source_column":n.col_offset,"declaring_module":mod.name,"route":route,"http_methods":http or [],
                "resolution_status":status or ("resolved_static_handler" if fn else "unresolved_static_target"),
                "runtime_observed":False}
        if fn:
            record["target_source"]={"file":fn.path,"start_line":fn.start,"end_line":fn.end}
        if extra: record.update(extra)
        result.append(record)

    for mod in sorted(index.modules.values(),key=lambda m:m.name):
        qualified,objects,counts=bindings[mod.name]
        def object_framework(expr):
            name=symbol(expr)
            if name in objects: return objects[name]
            if name and counts[name.split(".")[0]]==1:
                resolved=index.resolve_import(mod,name)
                if resolved:
                    mid,full=resolved
                    return bindings[mid][1].get(full[len(mid):].lstrip("."))
            return None
        def route_calls(expr):
            # Only URL declarations explicitly assigned/appended to urlpatterns;
            # not every call named path(), nor calls in arbitrary bodies.
            if isinstance(expr,(ast.List,ast.Tuple)):
                for x in expr.elts: yield from route_calls(x)
            elif isinstance(expr,ast.BinOp) and isinstance(expr.op,ast.Add):
                yield from route_calls(expr.left); yield from route_calls(expr.right)
            elif isinstance(expr,ast.Call) and qualified(expr.func) in DJANGO_ROUTES:
                yield expr
        streamlit_seen=False
        for stmt in mod.tree.body:
            value=getattr(stmt,"value",None)
            if (not streamlit_seen and isinstance(value,ast.Call) and qualified(value.func) in
                    {"streamlit.set_page_config","streamlit.title","streamlit.header","streamlit.write","streamlit.markdown","streamlit.button","streamlit.sidebar.selectbox"}):
                emit(mod,value,"streamlit_ui_module","streamlit",mod.name,status="ui_declaration")
                streamlit_seen=True
            url_expression=value if any(isinstance(t,ast.Name) and t.id=="urlpatterns" for t in targets(stmt)) else None
            if isinstance(stmt,ast.Expr) and isinstance(value,ast.Call) and isinstance(value.func,ast.Attribute) and symbol(value.func.value)=="urlpatterns" and value.func.attr in {"append","extend"} and len(value.args)==1:
                url_expression=value.args[0]
            if url_expression is not None:
                for call in route_calls(url_expression):
                    callback=argument(call,1,"view")
                    route=literal(argument(call,0,"route","regex"))
                    if isinstance(callback,ast.Call) and qualified(callback.func) in {"django.urls.include","django.conf.urls.include"}:
                        # Includes describe URL composition, not a handler root;
                        # no prefix joining or assertion that it is mounted.
                        dest=argument(callback,0,"arg")
                        target=literal(dest) or symbol(dest) or "<dynamic include>"
                        emit(mod,call,"django_url_include","django",target,route=route,status="include_declaration")
                        continue
                    target=symbol(callback) or (symbol(callback.func) if isinstance(callback,ast.Call) else None) or "<dynamic callback>"
                    resolved=resolve(mod,callback,functions)
                    cbv=resolve_class_view(mod,callback)
                    if len(resolved)==1:
                        emit(mod,call,"django_route","django",target,resolved[0],route)
                    elif cbv:
                        for fn in sorted(cbv,key=lambda f:f.id):
                            emit(mod,call,"django_route","django",target,fn,route,
                                 [fn.name.upper()] if fn.name in HTTP else [],extra={"class_based_view_candidate":True})
                    else:
                        emit(mod,call,"django_route","django",target,route=route)
            if isinstance(value,ast.Call) and qualified(value.func) in BOOTSTRAPS:
                for t in targets(stmt):
                    if isinstance(t,ast.Name):
                        emit(mod,value,BOOTSTRAPS[qualified(value.func)],"django",t.id,
                             status="bootstrap_declaration")
            if isinstance(stmt,ast.Expr) and isinstance(value,ast.Call) and qualified(value.func)=="django.core.management.execute_from_command_line":
                emit(mod,value,"django_management_launcher","django","execute_from_command_line",status="bootstrap_declaration")
            if isinstance(stmt,ast.ClassDef) and "/management/commands/" in mod.path and stmt.name=="Command":
                if any(qualified(b) in DJANGO_COMMAND_BASES for b in stmt.bases):
                    fs=functions.get((mod.name,"Command.handle"),[])
                    if len(fs)==1:
                        emit(mod,stmt,"django_management_command","django",mod.path.rsplit("/",1)[-1][:-3],fs[0])
            if not isinstance(stmt,(ast.FunctionDef,ast.AsyncFunctionDef)):
                # Direct module-level registrations on locally constructed apps.
                if isinstance(stmt,ast.Expr) and isinstance(value,ast.Call) and isinstance(value.func,ast.Attribute):
                    fw=object_framework(value.func.value)
                    op=value.func.attr
                    if (fw,op) in {("fastapi","add_api_route"),("flask","add_url_rule")}:
                        pos=1 if fw=="fastapi" else 2
                        cb=argument(value,pos,"endpoint" if fw=="fastapi" else "view_func")
                        fs=resolve(mod,cb,functions)
                        emit(mod,value,fw+"_route",fw,symbol(cb) or "<dynamic callback>",
                             fs[0] if len(fs)==1 else None,literal(argument(value,0,"path","rule")),
                             methods(argument(value,999,"methods")))
                continue
            fs=functions.get((mod.name,stmt.name),[])
            if len(fs)!=1 or counts[stmt.name]!=1: continue
            fn=fs[0]
            for d in stmt.decorator_list:
                base=d.func if isinstance(d,ast.Call) else d
                qual=qualified(base)
                obj=symbol(base.value) if isinstance(base,ast.Attribute) else None
                fw,op=object_framework(base.value) if isinstance(base,ast.Attribute) else None,base.attr if isinstance(base,ast.Attribute) else None
                if isinstance(d,ast.Call) and ((fw=="fastapi" and op in HTTP|{"api_route","websocket"}) or
                        (fw=="flask" and op in HTTP|{"route"})):
                    http=[op.upper()] if op in HTTP else methods(argument(d,999,"methods"))
                    emit(mod,d,fw+"_websocket" if op=="websocket" else fw+"_route",fw,stmt.name,fn,
                         literal(argument(d,0,"path","rule")),http)
                elif fw in {"fastapi","flask"} and op in {"on_event","before_request","after_request","teardown_request"}:
                    if (fw=="fastapi" and op=="on_event" and isinstance(d,ast.Call)
                            and literal(argument(d,0,"event_type")) in {"startup","shutdown"}) or (fw=="flask" and op!="on_event"):
                        emit(mod,d,fw+"_lifecycle",fw,stmt.name,fn)
                elif qual=="celery.shared_task" or (fw=="celery" and op=="task"):
                    emit(mod,d,"celery_task","celery",stmt.name,fn)
                elif qual in {"click.command","click.group"} or (fw in {"click","typer"} and op in {"command","callback"}):
                    cli_fw=fw or "click"
                    emit(mod,d,cli_fw+"_command",cli_fw,stmt.name,fn)
    # Deterministic identity, including source line and column for same-line routes.
    # Exact duplicate records collapse; separate same-line declarations retain columns.
    unique={}
    for r in result:
        key=json.dumps(r,sort_keys=True,ensure_ascii=False)
        unique[key]=r
    return sorted(unique.values(),key=lambda r:(r["source"]["file"],r["source"]["start_line"],r["source_column"],r["kind"],r["target"],r["function_id"] or "",r["route"] or ""))


def entry_coverage(entries):
    return {"declarations":len(entries),
            "by_kind":dict(sorted(Counter(e["kind"] for e in entries).items())),
            "resolved_handler_declarations":sum(bool(e.get("function_id")) for e in entries),
            "unique_resolved_functions":len({e["function_id"] for e in entries if e.get("function_id")}),
            "unresolved_handler_candidates":sum(e.get("resolution_status")=="unresolved_static_target" for e in entries),
            "include_declarations":sum(e.get("resolution_status")=="include_declaration" for e in entries),
            "bootstrap_declarations":sum(e.get("resolution_status")=="bootstrap_declaration" for e in entries),
            "ui_module_declarations":sum(e.get("resolution_status")=="ui_declaration" for e in entries),
            "runtime_verified":False}


def validate_framework_entries(evidence):
    """Check identities and exact stored source bounds; not runtime correctness."""
    files={f["path"]:f for f in evidence["files"]}
    modules={m["id"]:m for m in evidence["modules"]}
    functions={f["id"]:f for f in evidence["functions"]}
    rows=evidence.get("entry_points",[])
    def valid_ref(r):
        file=files.get(r.get("file")) if isinstance(r,dict) else None
        a,b=(r.get("start_line"),r.get("end_line")) if file else (None,None)
        return bool(file and type(a) is int and type(b) is int and 1<=a<=b and
                    (file.get("line_count") is None or b<=file["line_count"]))
    for e in rows:
        if not e.get("framework"):
            continue
        mid=e.get("declaring_module")
        if mid not in modules or not valid_ref(e.get("source")) or modules[mid]["file"]!=e["source"]["file"]:
            raise ValueError("Invalid framework declaration source")
        fid=e.get("function_id")
        if fid is not None:
            if fid not in functions or e.get("target_source")!=functions[fid]["source"] or not valid_ref(e["target_source"]):
                raise ValueError("Invalid framework handler source")
            if e.get("resolution_status")!="resolved_static_handler":
                raise ValueError("Invalid framework handler resolution status")
        elif e.get("resolution_status") not in {"unresolved_static_target","include_declaration","bootstrap_declaration","ui_declaration"}:
            raise ValueError("Invalid unresolved framework declaration status")
        if e.get("runtime_observed") is not False:
            raise ValueError("Framework declaration is not runtime observation")
    if evidence.get("entry_point_coverage")!=entry_coverage(rows):
        raise ValueError("Framework coverage mismatch")
    return {"status":"passed","declarations_checked":sum(bool(e.get("framework")) for e in rows),
            "runtime_verified":False}

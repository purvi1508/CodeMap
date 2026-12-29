"""CodeMap Stage 9B — source-grounded data lineage.

Static, flow-insensitive Python variable dependencies and explicit I/O API
signals for one focal function. Optional LLM grouping labels data items only;
it cannot invent relationships or change I/O provenance.
"""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import re

from .architecture_views import SourceIndex, TEST_IGNORES, Node, Edge, View, short, line_ref, save_views, render_pngs
from .workflow_model import check_snapshots, get_workflow_input_limit, read_json

MUTATORS = {"append", "extend", "insert", "add", "update", "setdefault",
            "pop", "remove", "discard", "clear", "sort", "reverse"}
# Exact recognized qualified APIs, not keyword/sub-string matches.
READ_APIS = {"cv2.VideoCapture": "Video source", "cv2.imread": "Image input",
             "numpy.load": "Array file input", "pandas.read_csv": "CSV input",
             "pandas.read_parquet": "Parquet input", "PIL.Image.open": "Image input"}
WRITE_APIS = {"cv2.imwrite": "Image file output", "numpy.save": "Array file output",
              "numpy.savetxt": "Text array output", "numpy.savez": "Array archive output"}
DISPLAY_APIS = {"matplotlib.pyplot.show", "cv2.imshow"}


def scoped_walk(body):
    """Visit focal-function syntax but not nested definitions or lambda bodies."""
    def visit(node):
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        for child in ast.iter_child_nodes(node):
            yield from visit(child)
    for statement in body:
        yield from visit(statement)


def targets(node):
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, (ast.Tuple, ast.List)):
        return set().union(*(targets(part) for part in node.elts)) if node.elts else set()
    if isinstance(node, (ast.Attribute, ast.Subscript, ast.Starred)):
        return targets(node.value)
    return set()


class Reads(ast.NodeVisitor):
    def __init__(self):
        self.names = set()
        self.bound = set()

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load) and node.id not in self.bound:
            self.names.add(node.id)

    def visit_Lambda(self, node):
        old = self.bound.copy()
        for d in node.args.defaults + [x for x in node.args.kw_defaults if x is not None]:
            self.visit(d)
        self.bound.update(arg.arg for arg in node.args.posonlyargs+node.args.args+node.args.kwonlyargs)
        for arg in (node.args.vararg, node.args.kwarg):
            if arg:
                self.bound.add(arg.arg)
        self.visit(node.body)
        self.bound = old

    def _comp(self, node, values):
        old = self.bound.copy()
        for gen in node.generators:
            self.visit(gen.iter)
            self.bound.update(targets(gen.target))
            for condition in gen.ifs:
                self.visit(condition)
        for value in values:
            self.visit(value)
        self.bound = old

    def visit_ListComp(self, node): self._comp(node, [node.elt])
    visit_SetComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp
    def visit_DictComp(self, node): self._comp(node, [node.key, node.value])


def read_names(*expressions):
    visitor = Reads()
    for expression in expressions:
        if expression is not None:
            visitor.visit(expression)
    return visitor.names


def ref_for(fn, node):
    return line_ref(fn.path, node.lineno, node.end_lineno or node.lineno)


def qualified_call(index, fn, call):
    """Resolve exact import aliases. Unresolved calls remain unresolved."""
    if not isinstance(call.func, (ast.Name, ast.Attribute)):
        return None
    name = ast.unparse(call.func)
    root, _, tail = name.partition(".")
    imp = index.modules[fn.module].imports.get(root)
    if imp:
        module, symbol, _ = imp
        return ".".join(x for x in (module, symbol, tail) if x)
    return name if root == name and name in {"open", "print"} else None


def literal_mode(call):
    mode = next((kw.value for kw in call.keywords if kw.arg == "mode"), None)
    if mode is None and len(call.args) > 1:
        mode = call.args[1]
    if mode is None:
        return "r"
    if isinstance(mode, ast.Constant) and isinstance(mode.value, str):
        return mode.value
    return None


def first_arg(call, keywords=()):
    if call.args:
        return call.args[0]
    return next((kw.value for kw in call.keywords if kw.arg in keywords), None)


def extract_lineage(index, fn, workflow):
    body = list(scoped_walk(fn.tree.body))
    parameters = fn.tree.args
    params = {a.arg for a in parameters.posonlyargs + parameters.args + parameters.kwonlyargs}
    params.update(a.arg for a in (parameters.vararg, parameters.kwarg) if a)
    locals_ = set(params)
    assignments, calls = [], []
    for node in body:
        if isinstance(node, ast.Assign):
            lhs = set().union(*(targets(t) for t in node.targets))
            assignments.append((node, lhs, node.value, "assignment"))
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            assignments.append((node, targets(node.target), node.value,
                                "update" if isinstance(node, ast.AugAssign) else "assignment"))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            assignments.append((node, targets(node.target), node.iter, "iteration_binding"))
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars:
                    assignments.append((node, targets(item.optional_vars), item.context_expr, "context_binding"))
        elif isinstance(node, ast.Call):
            calls.append(node)
    for _, lhs, _, _ in assignments:
        locals_.update(lhs)
    items = {}
    names = {}
    for i, name in enumerate(sorted(locals_), 1):
        vid = f"V{i}"
        names[name] = vid
        items[vid] = {"id": vid, "name": name, "kind": "parameter" if name in params else "local_state",
                      "refs": [line_ref(fn.path, fn.start)] if name in params else [],
                      "operation_hints": []}
    workflow_nodes = workflow.get("nodes", [])

    def workflow_refs(source):
        matches = []
        for n in workflow_nodes:
            for r in n.get("refs", []):
                if r.get("file") == source["file"] and r["start_line"] <= source["start_line"] <= r["end_line"]:
                    matches.append((r["end_line"] - r["start_line"], n["id"]))
        if not matches:
            return []
        best = min(span for span,_ in matches)
        return sorted({nid for span,nid in matches if span == best})

    links = defaultdict(list)
    def edge(src, dst, kind, source, operation):
        if src == dst or src not in items or dst not in items:
            return
        record = {**source, "operation": operation, "workflow_node_ids": workflow_refs(source)}
        if record not in links[(src,dst,kind)]:
            links[(src,dst,kind)].append(record)

    def variable_inputs(expression):
        return {names[n] for n in read_names(expression) if n in names}

    def call_inputs(call):
        return {names[n] for n in read_names(*call.args, *(kw.value for kw in call.keywords)) if n in names}

    for node, lhs, rhs, kind in assignments:
        if rhs is None:
            continue
        source = ref_for(fn, node)
        if kind in {"iteration_binding", "context_binding"}:
            # Header only: avoid presenting the entire loop body as a definition.
            source["end_line"] = rhs.end_lineno or rhs.lineno
        for name in sorted(lhs):
            if name not in names:
                continue
            item = items[names[name]]
            if source not in item["refs"]:
                item["refs"].append(source)
            hint = (qualified_call(index, fn, rhs) or ast.unparse(rhs.func)) if isinstance(rhs, ast.Call) else type(rhs).__name__
            if hint not in item["operation_hints"]:
                item["operation_hints"].append(short(hint,60))
            reads = variable_inputs(rhs)
            # Indexed assignments depend on both the RHS and the index expression.
            if isinstance(node, (ast.Assign,ast.AugAssign,ast.AnnAssign)):
                actual_targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in actual_targets:
                    if isinstance(target, ast.Subscript):
                        reads |= variable_inputs(target.slice)
            for src in sorted(reads):
                edge(src, names[name], kind, source, hint)

    artifacts = {}
    def artifact(node, kind, title, call_name, expression=None):
        key = (node.lineno, node.col_offset, kind, call_name)
        if key not in artifacts:
            aid = f"A{len(artifacts)+1}"
            artifacts[key] = aid
            record = {"id":aid,"name":title,"kind":kind,"refs":[ref_for(fn,node)],
                      "operation_hints":[call_name],
                      "location_expression":short(ast.unparse(expression),120) if expression is not None else None,
                      "status":"observed_api_call_candidate"}
            items[aid] = record
        return artifacts[key]

    handles = defaultdict(set)
    # First establish lexical read/write handle candidates. Never claim
    # that an open or write actually executed.
    for node, lhs, rhs, _ in assignments:
        if not isinstance(rhs, ast.Call):
            continue
        q = qualified_call(index,fn,rhs)
        if q in READ_APIS:
            a = artifact(rhs,"external_input",READ_APIS[q],q,first_arg(rhs,("filename","source","path")))
            for n in lhs:
                if n in names:
                    edge(a,names[n],"read_candidate",ref_for(fn,rhs),q)
        if q == "open" and "open" not in locals_:
            mode = literal_mode(rhs)
            path = first_arg(rhs,("file",))
            if mode is None:
                artifact(rhs,"external_unknown","File access (mode unknown)",q,path)
                continue
            if "r" in mode or "+" in mode:
                a = artifact(rhs,"external_input","File input",q,path)
                for n in lhs:
                    if n in names:
                        edge(a,names[n],"read_candidate",ref_for(fn,rhs),q)
            if any(ch in mode for ch in "wax+"):
                a = artifact(rhs,"external_output","File output candidate",q,path)
                for n in lhs:
                    handles[n].add(a)
                for src in sorted(variable_inputs(path)):
                    edge(src,a,"destination_path",ref_for(fn,rhs),q)

    # Alias file handles through CSV writers and simple lexical assignments.
    changed = True
    while changed:
        changed = False
        for _, lhs, rhs, _ in assignments:
            if isinstance(rhs, ast.Name):
                sources = {rhs.id}
            elif isinstance(rhs,ast.Call) and qualified_call(index,fn,rhs) == "csv.writer":
                sources = read_names(*rhs.args)
            else:
                continue
            for name in lhs:
                before = len(handles[name])
                handles[name].update({a for n in sources for a in handles[n]})
                changed |= len(handles[name]) != before

    for call in sorted(calls,key=lambda n:(n.lineno,n.col_offset)):
        q = qualified_call(index,fn,call)
        source = ref_for(fn,call)
        if isinstance(call.func,ast.Attribute):
            owner_ast = call.func.value
            owner_name = ast.unparse(owner_ast) if isinstance(owner_ast,ast.Name) else None
            method = call.func.attr
            # Receiver mutation is a conservative syntax-based candidate.
            if owner_name in names and method in MUTATORS:
                for src in sorted(call_inputs(call)):
                    edge(src,names[owner_name],"mutation_candidate",source,method)
                if source not in items[names[owner_name]]["refs"]:
                    items[names[owner_name]]["refs"].append(source)
            if owner_name in handles and method in {"write","writelines","writerow","writerows"}:
                for a in sorted(handles[owner_name]):
                    for src in sorted(call_inputs(call)):
                        edge(src,a,"write_candidate",source,method)
                    if source not in items[a]["refs"]:
                        items[a]["refs"].append(source)
        if q in WRITE_APIS:
            art = artifact(call,"external_output",WRITE_APIS[q],q,first_arg(call,("filename","file","fname")))
            path = first_arg(call,("filename","file","fname"))
            for src in sorted(variable_inputs(path)):
                edge(src,art,"destination_path",source,q)
            payload = call.args[1:] if call.args else []
            payload += [kw.value for kw in call.keywords if kw.arg not in {"filename","file","fname"}]
            for src in sorted({names[n] for n in read_names(*payload) if n in names}):
                edge(src,art,"write_candidate",source,q)
        # Display calls inside a directly resolved helper are evidence of a
        # potential display effect, not proof every invocation displays.
        display_ref = None
        if q in DISPLAY_APIS:
            display_ref = source
        elif isinstance(call.func,(ast.Name,ast.Attribute)):
            callee = index.resolve_callee(fn,ast.unparse(call.func))
            if callee:
                for stmt in scoped_walk(callee.tree.body):
                    if isinstance(stmt,ast.Call) and qualified_call(index,callee,stmt) in DISPLAY_APIS:
                        display_ref = ref_for(callee,stmt)
                        break
        if display_ref:
            art = artifact(call,"external_output","Display output candidate",q or ast.unparse(call.func))
            if display_ref not in items[art]["refs"]:
                items[art]["refs"].append(display_ref)
            for src in sorted(call_inputs(call)):
                edge(src,art,"display_candidate",source,q or ast.unparse(call.func))
    for node in body:
        if isinstance(node,ast.Return) and node.value is not None and not (
            isinstance(node.value,ast.Constant) and node.value.value is None
        ):
            a = artifact(node,"external_output","Returned value","return")
            for src in sorted(variable_inputs(node.value)):
                edge(src,a,"return_candidate",ref_for(fn,node),"return")
    result_edges = [{"source":a,"target":b,"kind":kind,"evidence":records}
                    for (a,b,kind),records in sorted(links.items())]
    active = {e["source"] for e in result_edges} | {e["target"] for e in result_edges}
    return {"items":list(items.values()),"edges":result_edges,
            "connected_item_ids": sorted(active),
            "isolated_item_ids": sorted(set(items)-active)}


def active_variables(lineage):
    active = set(lineage["connected_item_ids"])
    return [item for item in lineage["items"]
            if item["kind"] in {"parameter", "local_state"} and item["id"] in active]


def group_budget(count):
    """Bound the overview, not the underlying evidence."""
    return min(count, max(3, min(8, math.ceil(math.sqrt(count)) + 1)))


def deterministic_groups(lineage):
    """Combine related variables without an LLM.

    Parameters are separated. Local state is partitioned by weighted graph
    connectivity and source proximity, not by application-specific keywords.
    This is a readability heuristic, not a proof of semantic equivalence.
    """
    variables = active_variables(lineage)
    items = {i["id"]: i for i in lineage["items"]}
    params = [i["id"] for i in variables if i["kind"] == "parameter"]
    local = [i["id"] for i in variables if i["kind"] == "local_state"]
    first_line = {i["id"]: min((r["start_line"] for r in i["refs"]), default=0) for i in variables}
    key = lambda ident: (first_line[ident], items[ident]["name"], ident)
    local.sort(key=key)
    budget = max(1, group_budget(len(variables)) - bool(params))
    cluster_count = min(budget, len(local))
    clusters = []
    if local and len(local) > 150:
        # Bound the cost for unusually large focal functions.
        size = math.ceil(len(local) / cluster_count)
        clusters = [local[i:i+size] for i in range(0, len(local), size)]
    elif local:
        neighbors = defaultdict(set)
        weight = defaultdict(float)
        local_set = set(local)
        for edge in lineage["edges"]:
            a, b = edge["source"], edge["target"]
            neighbors[a].add(b)
            neighbors[b].add(a)
            if a in local_set and b in local_set:
                weight[tuple(sorted((a,b)))] += 2.0 if edge["kind"] == "mutation_candidate" else 1.5
        for i, a in enumerate(local):
            for b in local[i+1:]:
                pair = tuple(sorted((a,b)))
                # A shared parameter or artifact alone must not dominate.
                shared = (neighbors[a] & neighbors[b]) & local_set
                weight[pair] += min(0.8, 0.2 * len(shared))
                weight[pair] += 0.15 / (1 + abs(first_line[a]-first_line[b]))
        clusters = [[ident] for ident in local]
        max_size = max(2, math.ceil(len(local)/cluster_count) * 2)
        while len(clusters) > cluster_count:
            best = None
            for i, left in enumerate(clusters):
                for j in range(i+1, len(clusters)):
                    right = clusters[j]
                    if len(left)+len(right) > max_size:
                        continue
                    affinity = sum(weight[tuple(sorted((a,b)))] for a in left for b in right)
                    score = affinity / (len(left)*len(right))
                    candidate = (score, -i, -j)
                    if best is None or candidate > best:
                        best = candidate
            if best is None:
                max_size *= 2
                continue
            _, ni, nj = best
            i, j = -ni, -nj
            clusters[i] = sorted(clusters[i] + clusters[j], key=key)
            del clusters[j]
    clusters.sort(key=lambda members: key(members[0]))

    groups = []
    if params:
        groups.append({"title":"Input parameters",
                       "description":"Function parameters referenced by the lineage graph.",
                       "item_ids":sorted(params,key=key)})
    for members in clusters:
        member_set = set(members)
        names = [items[m]["name"] for m in members]
        direct_inputs = []
        direct_outputs = []
        paths = False
        for edge in lineage["edges"]:
            a,b = edge["source"],edge["target"]
            if b in member_set and items[a]["kind"] == "external_input":
                direct_inputs.append(items[a]["name"])
            if a in member_set and items[b]["kind"] == "external_output":
                if edge["kind"] == "destination_path":
                    paths = True
                else:
                    direct_outputs.append(items[b]["name"])
        hints = list(dict.fromkeys(h for m in members for h in items[m]["operation_hints"]))
        if direct_inputs:
            title = direct_inputs[0] + " handling"
        elif direct_outputs:
            # Use what the registry observed, not an invented service.
            output = direct_outputs[0].replace(" candidate","")
            title = output + " preparation"
        elif paths:
            title = "Output path preparation"
        else:
            title = "Related data: " + ", ".join(names[:2])
        groups.append({
            "title":short(title,50),
            "description":"Statically grouped source variables: " + ", ".join(names)
                          + (". Observed operations: " + ", ".join(hints) if hints else "."),
            "item_ids":members,
        })
    # Disambiguate repeated titles without changing the group membership.
    counts = defaultdict(int)
    for group in groups:
        title = group["title"]
        counts[title] += 1
        if counts[title] > 1:
            group["title"] = short(title,44) + " (" + str(counts[title]) + ")"
    return groups


SYSTEM = """
Produce a compact, readable data-flow overview for the given Python function.
Input rows contain item ID, variable name, kind, and observed operation hints.
Edges are static dependencies, not execution order. External artifacts provide
context but must not be assigned to groups. Group ALL supplied variable IDs,
each exactly once. Do not invent IDs, edges, external systems or outputs.
Prefer descriptive stage names based on variable names, operations and edges.
Separate input parameters from internal state where practical.
Use between the supplied minimum and maximum groups. No singleton group for every variable.
Return only JSON: {"groups":[["title","short explanation",["V1","V2"]]]}
No markdown. No extra fields. Descriptions <= 18 words.
""".strip()


def grouping_payload(lineage, focus=None):
    variables = active_variables(lineage)
    local_ids = {i["id"] for i in variables}
    rows = [[i["id"],i["name"],"parameter" if i["kind"]=="parameter" else "local",
             i["operation_hints"][:3]] for i in variables]
    artifacts = [[i["id"],i["name"],i["operation_hints"][:1]]
                 for i in lineage["items"] if i["id"].startswith("A")]
    pairs = sorted({(e["source"],e["target"],e["kind"])
                    for e in lineage["edges"]})
    return {"operation":focus,"min_groups":3 if len(local_ids)>=10 else 1,"max_groups":group_budget(len(local_ids)),
            "variables":rows,"artifacts":artifacts,"dependencies":pairs}


def request_data_groups(payload):
    import tiktoken
    from langchain_core.messages import SystemMessage, HumanMessage
    from .llm_client import create_llm
    from .llm_runtime import invoke_llm
    user = json.dumps(payload,ensure_ascii=False,separators=(",",":"))
    limit,_,_ = get_workflow_input_limit()
    encoder=tiktoken.get_encoding("o200k_base")
    estimate=len(encoder.encode(SYSTEM+"\n"+user,disallowed_special=()))+700
    if estimate > limit:
        raise ValueError(f"Grouping budget exceeded (~{estimate} estimated input tokens, limit {limit})")
    print("  Data grouping prompt:",estimate,"estimated input tokens")
    response=invoke_llm(create_llm(),[SystemMessage(content=SYSTEM),HumanMessage(content=user)])
    if (getattr(response,"response_metadata",{}) or {}).get("finish_reason") in {"length","max_tokens"}:
        raise ValueError("Data grouping response truncated")
    if not isinstance(response.content,str):
        raise ValueError("Expected a text JSON grouping response")
    content=re.sub(r"^```(?:json)?\s*","",response.content.strip(),flags=re.I)
    content=re.sub(r"\s*```$","",content)
    return json.loads(content)


def label_groups(lineage, offline=False, focus=None):
    variables = active_variables(lineage)
    fallback = deterministic_groups(lineage)
    if offline or len(variables) < 3:
        return fallback,"deterministic_grouping",{
            "status":"not_requested" if offline else "not_needed",
            "reason":"Offline mode" if offline else "Too few variables to require semantic grouping"}
    try:
        payload = grouping_payload(lineage,focus)
        raw = request_data_groups(payload)
        ids = {i["id"] for i in variables}
        groups=validate_data_groups(raw,ids,max_groups=payload["max_groups"],min_groups=payload["min_groups"])
        return groups,"llm_semantic_grouping",{"status":"accepted","reason":None}
    except Exception as exc:
        # Avoid persisting raw provider errors (which can contain sensitive
        # request details) in a shareable architecture artifact.
        if isinstance(exc,(ValueError,TypeError)):
            reason=f"{type(exc).__name__}: {str(exc)[:250]}"
        else:
            reason=f"{type(exc).__name__}: grouping request failed"
        print(f"  Data grouping unavailable: {reason}. Using compact deterministic groups.")
        return fallback,"deterministic_fallback",{"status":"fallback","reason":reason}


def validate_data_groups(raw, local_ids, max_groups=None, min_groups=0):
    if not isinstance(raw,dict) or set(raw)!={"groups"} or not isinstance(raw["groups"],list):
        raise ValueError("Expected groups array")
    if max_groups is not None and len(raw["groups"]) > max_groups:
        raise ValueError(f"Too many overview groups: {len(raw['groups'])} > {max_groups}")
    if len(raw["groups"]) < min_groups:
        raise ValueError(f"Too few overview groups: {len(raw['groups'])} < {min_groups}")
    seen, groups=set(),[]
    for row in raw["groups"]:
        if not isinstance(row,list) or len(row)!=3:
            raise ValueError("Invalid data group row")
        title,desc,ids=row
        if not isinstance(title,str) or not title.strip() or not isinstance(desc,str) or not desc.strip():
            raise ValueError("Invalid group text")
        if not isinstance(ids,list) or not ids or not all(isinstance(i,str) for i in ids):
            raise ValueError("Invalid group members")
        members=set(ids)
        if not members<=local_ids or len(members)!=len(ids) or members&seen:
            raise ValueError("Unknown or duplicate data item")
        seen|=members
        groups.append({"title":short(title,50),"description":short(desc,200),"item_ids":sorted(members)})
    if seen!=local_ids:
        raise ValueError("Group membership incomplete")
    return groups


def compose_view(lineage, groups, *, detailed=False):
    items={i["id"]:i for i in lineage["items"]}
    view=View("Detailed variable lineage" if detailed else "Grouped static data lineage","Possible data dependencies from lexical definitions, reads and mutations. "
              "Flow-insensitive; arrows are not a chronological execution trace. "
              "I/O nodes indicate observed API calls, not proof of execution.")
    owner={}
    details=[]
    for idx,group in enumerate(groups,1):
        ident=f"D{idx}"
        members=group["item_ids"]
        names=[items[m]["name"] for m in members]
        refs=[]
        for m in members:
            for r in items[m]["refs"]:
                if r not in refs: refs.append(r)
        kind="input" if all(items[m]["kind"]=="parameter" for m in members) else "process"
        view.nodes.append(Node(ident,group["title"],group["description"]+" Variables: "+", ".join(names),
                               kind,refs,"" if detailed or len(names)==1 else short(", ".join(names[:3]) + (" + more" if len(names)>3 else ""),45)))
        details.append({"id":ident,**group,"kind":kind})
        for m in members: owner[m]=ident
    for item in lineage["items"]:
        if not item["id"].startswith("A"):
            continue
        ident=f"D{len(view.nodes)+1}"
        kind={"external_input":"input","external_output":"output"}.get(item["kind"],"external")
        view.nodes.append(Node(ident,item["name"],"Observed API call candidate. "+
                               str(item["location_expression"] or ""),kind,item["refs"],
                               short(", ".join(item["operation_hints"]),45)))
        details.append({"id":ident,"title":item["name"],"item_ids":[item["id"]],"kind":kind})
        owner[item["id"]]=ident
    grouped=defaultdict(list)
    for edge in lineage["edges"]:
        a,b=owner.get(edge["source"]),owner.get(edge["target"])
        if a and b and a!=b: grouped[(a,b)].append(edge)
    for (a,b),edges in sorted(grouped.items()):
        # Preserve all detailed lineage in JSON. Diagram edges stay compact.
        labels=list(dict.fromkeys(items[e["source"]]["name"] for e in edges))
        refs=[]
        for edge in edges:
            for record in edge["evidence"]:
                ref={k:record[k] for k in ("file","start_line","end_line")}
                ref["call"]=record["operation"]
                if ref not in refs:
                    refs.append(ref)
        view.edges.append(Edge(a,b,short(", ".join(labels[:2])+(" + more" if len(labels)>2 else ""),45),refs))
    if lineage["isolated_item_ids"]:
        view.note += f" {len(lineage['isolated_item_ids'])} isolated data items are retained in the detailed JSON."
    return view,details


def build_dataflow(ingestion,evidence,profile,component,workflow,output_dir,*,offline=False,render=False):
    digest=check_snapshots(ingestion,evidence,profile,component)
    if (workflow.get("evidence_snapshot") or {}).get("ingested_file_digest")!=digest:
        raise ValueError("Workflow/source snapshot mismatch")
    if workflow.get("mode")!="static_control_flow":
        raise ValueError("Expected AST-derived workflow_model.json; run the latest workflow stage")
    index=SourceIndex(ingestion)
    focus=workflow.get("focal_function_id")
    if focus not in index.functions:
        raise ValueError("Workflow focal function cannot be resolved in source")
    fn=index.functions[focus]
    lineage=extract_lineage(index,fn,workflow)
    groups,method,grouping_diagnostics=label_groups(lineage,offline=offline,focus=fn.qualified)
    view,details=compose_view(lineage,groups)
    # The variable graph remains separately available for drill-down.
    detailed_groups=[{"title":i["name"],"description":"Source variable. Observed operations: "+", ".join(i["operation_hints"]),
                      "item_ids":[i["id"]]} for i in active_variables(lineage)]
    detail_view,_=compose_view(lineage,detailed_groups,detailed=True)
    # Stable graph/data references include workflow node IDs for drill-down.
    result={"schema_version":"1.0","evidence_snapshot":evidence["snapshot"],
            "dataflow_id":"DF_"+hashlib.sha256(focus.encode()).hexdigest()[:16],
            "focal_function_id":focus,"method":method,"grouping_diagnostics":grouping_diagnostics,
            "lineage":lineage,"groups":details,
            "overview_nodes":[asdict(n) for n in view.nodes],
            "overview_edges":[asdict(e) for e in view.edges],
            "limitations":["Flow-insensitive static lineage is not runtime or path-sensitive data dependence.",
              "Aliasing, dynamic dispatch, mutation, control dependence and nested callee effects are incomplete.",
              "External artifact nodes represent recognized source-level I/O candidates, not observed files or actual outputs.",
              "Semantic grouping uses existing item IDs; group names are unverified interpretations.",
              "Deterministic grouping partitions variables for readability; a group is not necessarily a distinct runtime component."]}
    out=Path(output_dir)
    out.mkdir(parents=True,exist_ok=True)
    name="dataflow_model_offline.json" if offline else "dataflow_model.json"
    path=out/name
    temp=path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
    temp.replace(path)
    preview=out/("dataflow_offline_preview" if offline else "dataflow_preview")
    views={"data_flow":view}
    save_views(views,preview)
    save_views({"data_lineage_detail":detail_view},preview/"detail")
    print("  Focal operation:",focus)
    print("  Data items:",len(lineage["items"]))
    print("  Static lineage relationships:",len(lineage["edges"]))
    print("  External artifact candidates:",sum(i["id"].startswith("A") for i in lineage["items"]))
    print("  Detailed nodes:",len(detail_view.nodes))
    print("  Overview nodes:",len(view.nodes))
    print("  Grouping:",method)
    print("  Grouping status:",grouping_diagnostics["status"])
    print("  Saved:",path)
    if render:
        units=len((preview/"data_flow.mmd").read_text().encode("utf-16-le"))//2
        if units>45000 or len(view.edges)>150:
            print("  Preview exceeds renderer budget; full JSON and Mermaid preserved.")
        else:
            render_pngs(views,preview)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--run-dir",required=True,type=Path)
    parser.add_argument("--offline",action="store_true")
    parser.add_argument("--render",action="store_true")
    parser.add_argument("--include-tests",action="store_true")
    parser.add_argument("--max-output-tokens",type=int)
    args=parser.parse_args()
    from src.ingest import CodeIngestor
    if not args.offline:
        from dotenv import load_dotenv
        load_dotenv(".env",override=True)
        if args.max_output_tokens is not None:
            if args.max_output_tokens<=0:
                parser.error("--max-output-tokens must be positive")
            os.environ["LLM_MAX_OUTPUT_TOKENS"]=str(args.max_output_tokens)
    root=args.run_dir/"codemap"
    ingestion=CodeIngestor(ignore_patterns=set() if args.include_tests else TEST_IGNORES).ingest(args.source)
    workflow_path=root/"workflow_model.json"
    if not workflow_path.exists() and args.offline:
        workflow_path=root/"workflow_model_offline.json"
    build_dataflow(ingestion,read_json(root/"architecture_evidence.json"),read_json(root/"system_profile.json"),
                   read_json(root/"component_model.json"),read_json(workflow_path),root,
                   offline=args.offline,render=args.render)


if __name__=="__main__":
    main()

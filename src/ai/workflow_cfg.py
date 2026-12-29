"""Source-anchored, intraprocedural Python control-flow overview.

Build graph topology and line references from AST, not from an LLM.
Groups adjacent straight-line statements. Expands if/for/while and explicit
return/raise/break/continue. Try/with/match are conservative opaque regions.
Exceptions and dynamic runtime effects are not fully modeled.
"""
from __future__ import annotations

import ast
from collections import defaultdict, deque
from dataclasses import dataclass

from .architecture_views import Node, Edge, View, short, line_ref


@dataclass
class CFG:
    view: View
    entry_id: str
    collapsed_regions: list[str]


BRANCHES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Return, ast.Raise,
            ast.Break, ast.Continue, ast.Try, ast.Match, ast.With, ast.AsyncWith)
if hasattr(ast, "TryStar"):
    BRANCHES += (ast.TryStar,)


def expression(node):
    return short(ast.unparse(node), 100) if node is not None else ""


class CFGBuilder:
    def __init__(self, fn):
        self.fn = fn
        self.nodes = {}
        self.edges = []
        self.collapsed = []
        self.counter = 0

    def node(self, title, description, kind, first, last=None, role=""):
        self.counter += 1
        ident = f"T{self.counter}"
        first = int(first)
        last = int(last or first)
        if not self.fn.start <= first <= last <= self.fn.end:
            raise ValueError(f"Invalid AST source span: {first}-{last}")
        self.nodes[ident] = Node(ident, short(title, 65), short(description, 500),
                                 kind, [line_ref(self.fn.path, first, last)], short(role, 70))
        return ident

    def edge(self, start, end, label=""):
        if start is None or end is None:
            raise ValueError("Missing CFG edge endpoint")
        self.edges.append(Edge(start, end, label))

    def simple_block(self, statements, successor):
        first, last = statements[0].lineno, statements[-1].end_lineno
        # Source-derived labels, intentionally not domain guesses.
        calls = list(dict.fromkeys(name for name, line in self.fn.calls if first <= line <= last))
        assigns = []
        for stmt in statements:
            if isinstance(stmt, ast.Assign):
                assigns += [expression(t) for t in stmt.targets]
            elif isinstance(stmt, (ast.AnnAssign, ast.AugAssign)):
                assigns.append(expression(stmt.target))
        if calls:
            display = ", ".join(c.rsplit(".", 1)[-1] for c in calls[:3])
            title = "Call " + display
            role = ("Update " + ", ".join(assigns[:2])) if assigns else "Execute source block"
        elif assigns:
            title = "Set " + ", ".join(assigns[:3])
            role = "Initialize or update state"
        else:
            title = type(statements[0]).__name__ + " block"
            role = expression(statements[0])
        desc = f"Source lines {first}–{last}. "
        if assigns:
            desc += "Assignments/updates: " + ", ".join(assigns[:8]) + ". "
        if calls:
            desc += "Lexical calls: " + ", ".join(calls[:10]) + "."
        else:
            desc += "No direct named calls indexed in this block."
        ident = self.node(title, desc, "process", first, last, role)
        self.edge(ident, successor)
        return ident

    def opaque(self, stmt, successor, break_to, continue_to):
        first, last = stmt.lineno, stmt.end_lineno
        kind = type(stmt).__name__
        title = {"With": "Managed context block", "AsyncWith": "Async managed context",
                 "Try": "Exception-handling region", "TryStar": "Exception-group region",
                 "Match": "Pattern-matching region"}.get(kind, "Unexpanded region")
        ident = self.node(title, "Nested control structure grouped into one source region; "
                          "its detailed control transfers are not represented.",
                          "process", first, last, kind)
        self.collapsed.append(ident)
        # Conservatively mark the normal-completion route. Nested return,
        # break and continue might bypass it, so add an analysis-boundary
        # marker rather than falsely asserting that every path continues.
        self.edge(ident, successor, "normal completion")
        transfer = any(isinstance(n, (ast.Return, ast.Raise, ast.Break, ast.Continue))
                       for n in ast.walk(stmt))
        if transfer or isinstance(stmt, (ast.Try, ast.Match)) or (
            hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)
        ):
            marker = self.node("Other control path", "Control transfer within this region is not expanded; "
                               "boundary marker, not an actual function exit.",
                               "terminal", first, last, "Not expanded")
            self.edge(ident, marker, "other possible path")
        return ident

    def statement(self, stmt, successor, break_to, continue_to):
        if isinstance(stmt, ast.If):
            last = getattr(stmt.test, "end_lineno", stmt.lineno)
            predicate = expression(stmt.test)
            ident = self.node("Test condition", f"Evaluate Python condition: {predicate}.",
                              "decision", stmt.lineno, last, "Test: " + predicate)
            yes = self.block(stmt.body, successor, break_to, continue_to)
            no = self.block(stmt.orelse, successor, break_to, continue_to)
            self.edge(ident, yes, "condition true")
            self.edge(ident, no, "condition false")
            return ident
        if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            if isinstance(stmt, ast.While):
                header = expression(stmt.test)
                end = getattr(stmt.test, "end_lineno", stmt.lineno)
                yes_label, no_label = "condition true", "condition false"
                title = "Repeat while condition holds"
            else:
                header = f"{expression(stmt.target)} in {expression(stmt.iter)}"
                end = getattr(stmt.iter, "end_lineno", stmt.lineno)
                yes_label, no_label = "next item", "iterable exhausted"
                title = "Iterate through items"
            ident = self.node(title, "Repeated processing according to the source loop header.",
                              "loop", stmt.lineno, end, header)
            otherwise = self.block(stmt.orelse, successor, break_to, continue_to)
            body = self.block(stmt.body, ident, successor, ident)
            self.edge(ident, body, yes_label)
            self.edge(ident, otherwise, no_label)
            return ident
        if isinstance(stmt, ast.Return):
            value = expression(stmt.value)
            return self.node("Return from function", "Explicit return statement" + (": " + value if value else "."),
                             "terminal", stmt.lineno, stmt.end_lineno, value or "Return None")
        if isinstance(stmt, ast.Raise):
            return self.node("Raise exception", "Explicit raise statement; propagation outside this function is not modeled.",
                             "terminal", stmt.lineno, stmt.end_lineno, expression(stmt.exc))
        if isinstance(stmt, ast.Break):
            ident = self.node("Exit current loop", "Break skips remaining loop iterations and its else block.",
                              "process", stmt.lineno, stmt.end_lineno, "break")
            self.edge(ident, break_to, "break")
            return ident
        if isinstance(stmt, ast.Continue):
            ident = self.node("Continue loop", "Skip the remainder of this iteration and revisit the loop header.",
                              "process", stmt.lineno, stmt.end_lineno, "continue")
            self.edge(ident, continue_to, "continue")
            return ident
        return self.opaque(stmt, successor, break_to, continue_to)

    def block(self, statements, successor, break_to=None, continue_to=None):
        # Group adjacent straight-line statements, retaining their actual
        # source ranges. Build backwards to know each continuation.
        groups, pending = [], []
        for stmt in statements:
            if isinstance(stmt, BRANCHES):
                if pending:
                    groups.append(pending)
                    pending = []
                groups.append(stmt)
            else:
                pending.append(stmt)
        if pending:
            groups.append(pending)
        cursor = successor
        for group in reversed(groups):
            if isinstance(group, list):
                cursor = self.simple_block(group, cursor)
            else:
                cursor = self.statement(group, cursor, break_to, continue_to)
        return cursor

    def build(self):
        implicit = self.node("Function body ends", "Fall-through completion marker; this is not a separately executed source statement.",
                             "terminal", self.fn.end, self.fn.end, "Implicit completion")
        body = self.block(self.fn.tree.body, implicit)
        entry = self.node("Invoke " + self.fn.qualified, "Entry into the focal function.",
                          "input", self.fn.start, self.fn.start, "Function arguments")
        self.edge(entry, body)
        outgoing = defaultdict(list)
        for e in self.edges:
            outgoing[e.source].append(e)
        # Stable source-traversal order. Exclude code after unconditional
        # return/raise/break that has no reachable incoming edge.
        order, visited, queue = [], set(), deque([entry])
        while queue:
            old = queue.popleft()
            if old in visited:
                continue
            visited.add(old)
            order.append(old)
            queue.extend(e.target for e in outgoing[old])
        renames = {old: f"N{i}" for i, old in enumerate(order, 1)}
        nodes = []
        for old in order:
            n = self.nodes[old]
            nodes.append(Node(renames[old], n.title, n.description, n.kind, n.refs, n.role))
        links = [Edge(renames[e.source], renames[e.target], e.label, e.refs)
                 for e in self.edges if e.source in visited and e.target in visited]
        collapsed = [renames[n] for n in self.collapsed if n in visited]
        view = View(
            f"Execution flow — {self.fn.qualified}",
            "Source-anchored static control-flow overview of one function. Adjacent statements are grouped. "
            "Runtime path feasibility, exception effects, nested definitions, short-circuit evaluation and "
            "callee internals are not fully modeled. Opaque regions are explicitly marked.",
            nodes, links,
        )
        validate_cfg(view, renames[entry])
        return CFG(view, renames[entry], collapsed)


def validate_cfg(view, entry):
    ids = {n.id for n in view.nodes}
    if len(ids) != len(view.nodes) or entry not in ids:
        raise ValueError("Invalid CFG IDs or entry")
    outgoing = defaultdict(list)
    for e in view.edges:
        if e.source not in ids or e.target not in ids:
            raise ValueError("CFG edge has unknown endpoint")
        outgoing[e.source].append(e.target)
    for n in view.nodes:
        if not n.refs:
            raise ValueError("CFG node missing source anchor")
        if n.kind != "terminal" and not outgoing[n.id]:
            raise ValueError("Nonterminal CFG node missing continuation")
        if n.kind == "terminal" and outgoing[n.id]:
            raise ValueError("Terminal has outgoing edges")
    reached, queue = set(), deque([entry])
    while queue:
        item = queue.popleft()
        if item not in reached:
            reached.add(item)
            queue.extend(outgoing[item])
    if reached != ids:
        raise ValueError("Unreachable CFG node")
    return True


def build_cfg(fn):
    return CFGBuilder(fn).build()

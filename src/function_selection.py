"""Deterministic, explainable selection for optional Python LLM summaries.

Selection never removes static source facts. Resolved edges are candidates, not
runtime observations. No provider, tokenizer or source execution is required.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from pathlib import PurePosixPath

POLICY_VERSION = "1.0"
DEFAULT_LIMIT = 100
RUNTIME_HINTS = {"execute", "executemany", "commit", "save", "delete",
                 "bulk_create", "get_or_create", "send", "send_mail", "publish",
                 "request", "urlopen", "open", "read", "write", "connect",
                 "enqueue", "delay", "apply_async", "videocapture", "imwrite"}
ENTRY_DECORATORS = {"route", "get", "post", "put", "patch", "delete",
                    "command", "task", "shared_task", "receiver"}
LOW_VALUE_DIRS = {"migrations", "tests", "test", "__tests__", "generated", "vendor"}


def get(record, name, default=None):
    return record.get(name, default) if isinstance(record, dict) else getattr(record, name, default)


def package_of(path):
    parts = PurePosixPath(path).parts[:-1]
    if parts and parts[0] in {"src", "lib", "backend", "frontend"} and len(parts) > 1:
        parts = parts[1:]
    return "/".join(parts[:2]) or "."


def candidate_rows(functions, project_model=None):
    """Fail closed on invalid summary identities; use normalized facts for context."""
    symbols = {get(s, "id"): s for s in get(project_model, "symbols", ())}
    rows = {}
    for f in functions:
        fid = get(f, "function_id")
        if not isinstance(fid, str) or not fid.strip() or fid in rows:
            raise ValueError("Function selection requires unique, nonempty canonical function IDs.")
        symbol = symbols.get(fid)
        span = get(symbol, "source")
        path = str(get(span, "file") or get(f, "file_path") or fid.split("::")[0])
        name = str(get(f, "name") or get(symbol, "name") or fid)
        qualified = get(symbol, "qualified_name") or (
            f"{get(f, 'class_name')}.{name}" if get(f, "class_name") else name)
        start = get(span, "start_line") or get(f, "line_number") or 1
        end = get(span, "end_line") or get(f, "end_line_number") or start
        complexity = get(f, "complexity")
        if not isinstance(complexity, int) or complexity < 0:
            complexity = None
        decorators = get(f, "decorators", ()) or ()
        if isinstance(decorators, str):
            decorators = [decorators]
        rows[fid] = {
            "function_id": fid, "name": name, "qualified_name": qualified,
            "file": path, "start_line": start, "end_line": end,
            "package": package_of(path), "complexity": complexity,
            "decorators": [str(d) for d in decorators],
            "matched_normalized_symbol": symbol is not None,
        }
    return rows


def model_preview_functions(project_model):
    """Offline compatibility when legacy inventory has no canonical IDs."""
    modules = {get(m, "id") for m in get(project_model, "modules", ())
               if get(m, "language") == "python"}
    return [{"function_id": get(s, "id"), "name": get(s, "name"),
             "file_path": get(get(s, "source"), "file")}
            for s in get(project_model, "symbols", ())
            if get(s, "kind") in {"function", "method"} and get(s, "module_id") in modules]


def select_functions(functions, project_model=None, *, focus=None, limit=DEFAULT_LIMIT,
                     entry_point_ids=()):
    """Return a JSON-ready audit report; selected_ids are in scheduling order."""
    if not isinstance(limit, int) or limit < 0:
        raise ValueError("Summary limit must be a nonnegative integer (0 = all).")
    rows = candidate_rows(functions, project_model)
    ids = set(rows)
    incoming, outgoing, hints = defaultdict(set), defaultdict(set), defaultdict(set)
    for call in get(project_model, "calls", ()):
        a, b = get(call, "caller_id"), get(call, "target_id")
        if a not in ids:
            continue
        expr = str(get(call, "expression", "")).lower()
        tail = expr.rsplit(".", 1)[-1]
        if tail in RUNTIME_HINTS:
            hints[a].add(tail)
        if get(call, "status") == "resolved_static_candidate" and b in ids and a != b:
            incoming[b].add(a)
            outgoing[a].add(b)
    focused = []
    if focus:
        focused = [fid for fid, r in rows.items()
                   if focus in (fid, r["name"], r["qualified_name"],
                                f"{r['file']}::{r['qualified_name']}")]
        if len(focused) != 1:
            raise ValueError("Focus must identify exactly one eligible function; use its canonical ID.")
    distance = {}
    if focused:
        distance[focused[0]] = 0
        queue = deque(focused)
        while queue:
            node = queue.popleft()
            if distance[node] >= 2:
                continue
            for other in sorted(incoming[node] | outgoing[node]):
                if other not in distance:
                    distance[other] = distance[node] + 1
                    queue.append(other)
    confirmed = set(entry_point_ids)
    for fid, row in rows.items():
        path = PurePosixPath(row["file"])
        name = row["name"]
        decs = {d.split("(", 1)[0].strip("@ ").rsplit(".", 1)[-1]
                for d in row["decorators"]}
        entry_candidate = (name in {"main", "handle", "handler", "cli"} or
                           bool(decs & ENTRY_DECORATORS) or
                           path.stem in {"views", "routes", "handlers", "endpoints"})
        cross = {rows[i]["file"] for i in incoming[fid] | outgoing[fid]
                 if rows[i]["file"] != row["file"]}
        low = bool(set(path.parts[:-1]) & LOW_VALUE_DIRS or
                   path.name in {"test.py", "tests.py", "conftest.py"} or
                   path.name.startswith("test_") or path.name.endswith("_test.py") or
                   ("alembic" in path.parts and "versions" in path.parts))
        trivial = (name.startswith("__") and name.endswith("__") and
                   row["end_line"] - row["start_line"] <= 3)
        points = {
            "entry_point": 35 if fid in confirmed else 18 if entry_candidate else 0,
            "focus_proximity": {0: 60, 1: 30, 2: 15}.get(distance.get(fid), 0),
            "fan_in": min(20, 4 * len(incoming[fid])),
            "fan_out": min(16, 3 * len(outgoing[fid])),
            "cross_module": min(18, 6 * len(cross)),
            "complexity": min(18, 2 * max(0, (row["complexity"] or 0)-1)),
            "size": min(8, max(0, row["end_line"]-row["start_line"]) // 8),
            "io_integration_hints": min(12, 4 * len(hints[fid])),
            "low_priority_path": -35 if low else 0,
            "trivial_dunder": -10 if trivial else 0,
        }
        row.update(score=sum(points.values()), score_breakdown=points,
                   confirmed_entry_point=fid in confirmed, entry_point_candidate=entry_candidate,
                   focus_distance=distance.get(fid), resolved_fan_in=len(incoming[fid]),
                   resolved_fan_out=len(outgoing[fid]), cross_module_files=sorted(cross),
                   lexical_io_hints=sorted(hints[fid]), selected_reason=None)
        row.pop("decorators")
    ranked = sorted(ids, key=lambda i: (-rows[i]["score"], i))
    cap = len(ids) if limit == 0 else min(limit, len(ids))
    selected = []
    chosen = set()
    def take(fid, reason):
        if fid not in chosen and len(selected) < cap:
            chosen.add(fid)
            selected.append(fid)
            rows[fid]["selected_reason"] = reason
    if focused:
        take(focused[0], "explicit_focus")
    if cap == len(ids):
        for fid in ranked:
            take(fid, "all_fit")
    else:
        # Preserve strongest verified entry points ahead of diversity slots.
        for fid in ranked:
            if fid in confirmed:
                take(fid, "confirmed_entry_point")
        represented = {rows[i]["package"] for i in selected}
        diversity_budget = min(cap // 4, cap - len(selected))
        for fid in ranked:
            if diversity_budget <= 0:
                break
            row = rows[fid]
            if row["package"] in represented or row["score_breakdown"]["low_priority_path"]:
                continue
            take(fid, "package_coverage")
            represented.add(row["package"])
            diversity_budget -= 1
        for fid in ranked:
            take(fid, "weighted_rank")
    for rank, fid in enumerate(ranked, 1):
        rows[fid]["rank"] = rank
        rows[fid]["selected"] = fid in chosen
    return {
        "policy_version": POLICY_VERSION, "limit": limit, "focus": focus,
        "mode": "exhaustive" if limit == 0 else "bounded",
        "total_functions": len(ids), "selected_count": len(selected),
        "not_selected_count": len(ids)-len(selected), "selected_ids": selected,
        "selected_package_count": len({rows[i]["package"] for i in selected}),
        "total_package_count": len({r["package"] for r in rows.values()}),
        "normalized_matches": sum(r["matched_normalized_symbol"] for r in rows.values()),
        "functions": [rows[i] for i in ranked],
        "limitations": ["Heuristic priorities, not measured business importance.",
                        "Lexical I/O and entry-point hints are not verified runtime behavior.",
                        "Only normalized, statically resolved function edges affect graph scores.",
                        "The function-summary cap does not restrict other analysis stages."],
    }

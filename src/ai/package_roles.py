"""Conservative source-layout hints. Dependency edges always come from evidence."""
from pathlib import PurePosixPath

SUPPORT = {"examples", "example", "benchmarks", "benchmark", "experiments",
           "demos", "demo", "tests", "test", "docs", "scripts", "assets", "tools"}


def auxiliary(file):
    parts = PurePosixPath(file).parts
    return bool(len(parts) > 1 and parts[0].lower() in SUPPORT)


def library_files(evidence):
    files = [m["file"] for m in evidence.get("modules", []) if m.get("file")]
    packages = {str(PurePosixPath(f).parent) for f in files
                if f.endswith("/__init__.py") and not auxiliary(f)}
    return [f for f in files if str(PurePosixPath(f).parent) in packages]


# These are provisional hints for unpacking a large source package.
FAMILIES = [
    ("Public API", "interface", {"__init__", "api", "client", "facade"}),
    ("Orchestration", "orchestration", {"core", "engine", "orchestrator", "pipeline"}),
    ("Execution", "processing", {"repl", "sandbox", "executor", "runtime", "interpreter"}),
    ("Run state and limits", "support", {"state", "run_state", "budget", "limits", "stats", "metrics"}),
    ("Prompts and parsing", "processing", {"prompt", "prompts", "parser", "parsers", "parsing"}),
    ("Data sources", "integration", {"sources", "document_io", "loaders", "readers", "storage"}),
    ("Types and results", "domain", {"types", "errors", "exceptions", "results", "schemas", "models"}),
]


def family(file):
    stem = PurePosixPath(file).stem
    for title, role, names in FAMILIES:
        if stem in names:
            return title, role
    return stem.replace("_", " ").title(), "unknown"


def package_view(evidence, focus):
    """Project only direct in-package edges. Retain each observation in the plan."""
    from collections import defaultdict
    from .architecture_view_planner import node, edge, sid, make_view

    functions = {f["id"]: f.get("module") for f in evidence.get("functions", [])}
    root = functions.get(focus)
    files = {m["id"]: m["file"] for m in evidence.get("modules", [])}
    if root not in files or auxiliary(files[root]):
        return None
    folder = PurePosixPath(files[root]).parent
    if str(folder) == ".":
        return None
    members = defaultdict(list)
    owner = {}
    for mid, file in sorted(files.items()):
        if PurePosixPath(file).parent == folder:
            title, _ = family(file)
            members[title].append(mid)
            owner[mid] = title
    if len(owner) < 6 or not 3 <= len(members) <= 16:
        return None
    pairs = defaultdict(list)
    internal = defaultdict(list)

    def observe(a, b, kind, loc):
        if a not in owner or b not in owner or a == b:
            return
        row = {"from": a, "to": b, "type": kind, "source": loc}
        if owner[a] == owner[b]:
            internal[owner[a]].append(row)
        else:
            pairs[owner[a], owner[b]].append(row)

    for rec in evidence.get("imports", []):
        if rec.get("kind") == "internal_static_candidate":
            observe(rec.get("module"), rec.get("target_module"), "import", rec.get("source"))
    for rec in evidence.get("call_sites", []):
        if rec.get("status") == "resolved_static_candidate":
            observe(functions.get(rec["caller_id"]), functions.get(rec.get("callee_id")), "call", rec.get("source"))
    if not pairs or len(pairs) > 36:
        return None
    nodes, edges = [], []
    for title, mids in members.items():
        names = [PurePosixPath(files[m]).name for m in mids]
        nodes.append(node(sid("P", title), title, "entry" if root in mids else "module_group",
                          subtitle=", ".join(names), source_refs=[{"file": files[m]} for m in mids],
                          source_ids=mids, details={"members": names, "internal": internal[title],
                                                  "role_origin": "filename_hint"}))
    for (a, b), rows in sorted(pairs.items()):
        calls = sum(r["type"] == "call" for r in rows)
        edges.append(edge(sid("P", a), sid("P", b),
                          "static_call_candidate" if calls else "static_import_candidate",
                          "Calls" if calls else "", source_refs=[r["source"] for r in rows],
                          details={"observations": rows}))
    return make_view("package_roles", f"{folder.name} · package responsibilities", "package_roles",
                     nodes, edges, [], purpose="Explore direct links within the selected package.",
                     note="Role names are filename hints. Edges aggregate static calls and imports.",
                     direction="TB")

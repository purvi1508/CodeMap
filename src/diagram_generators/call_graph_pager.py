"""Bounded Mermaid pages for the legacy Python call graph.

Retains each distinct (caller, callee) pair exactly once, without trusting the
legacy renderer's punctuation-based node IDs. The original full graph remains
available; these are navigable source pages, not runtime traces.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re


def _node_id(name: str) -> str:
    return "N" + sha256(name.encode("utf-8")).hexdigest()


def _label(name: str) -> str:
    # Keep labels human-readable while excluding Mermaid/HTML syntax and
    # control characters. The exact original name is retained in the manifest.
    label = re.sub(r"\s+", " ", name).strip()
    label = label.translate(str.maketrans({'"': '”', '<': '‹', '>': '›',
                                           '[': '［', ']': '］', '&': '＆',
                                           '#': '＃', '\\': '／', '`': '’'}))
    label = "".join(c for c in label if c.isprintable())
    return label if len(label) <= 100 else label[:46] + "…" + label[-50:]


def _page_text(pairs):
    nodes = sorted({name for pair in pairs for name in pair})
    lines = ["flowchart LR", "    %% Static call candidates; not execution order."]
    lines.extend(f'    {_node_id(name)}["{_label(name)}"]' for name in nodes)
    lines.extend(f"    {_node_id(src)} --> {_node_id(dst)}" for src, dst in pairs)
    return "\n".join(lines) + "\n"


def save_call_graph_pages(analysis_result, output_dir, *, max_edges=100,
                          max_nodes=48, max_text_units=45000):
    """Save bounded pages and a manifest, returning the page records."""
    if type(max_edges) is not int or not 1 <= max_edges <= 500:
        raise ValueError("max_edges must be between 1 and 500")
    if type(max_nodes) is not int or not 2 <= max_nodes <= 100:
        raise ValueError("max_nodes must be between 2 and 100")
    if type(max_text_units) is not int or not 1000 <= max_text_units <= 50000:
        raise ValueError("max_text_units must be between 1000 and 50000")
    pairs = sorted({(edge.caller, edge.callee) for edge in analysis_result.call_graph})
    by_module = defaultdict(list)
    for caller, callee in pairs:
        by_module[caller.rpartition(".")[0] or caller].append((caller, callee))
    output = Path(output_dir)
    if output.is_symlink() or (output.exists() and (not output.is_dir() or any(output.iterdir()))):
        raise ValueError("Call graph page directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    manifest = []
    for group_number, (module, group_pairs) in enumerate(sorted(by_module.items()), 1):
        page = []
        nodes = set()
        page_number = 0
        def flush():
            nonlocal page, nodes, page_number
            if not page:
                return
            page_number += 1
            filename = f"call_graph_{group_number:03d}_{page_number:02d}.mmd"
            text = _page_text(page)
            units = len(text.encode("utf-16-le")) // 2
            if units > max_text_units:
                raise ValueError("Call graph page exceeds text budget")
            (output / filename).write_text(text, encoding="utf-8")
            manifest.append({"file": filename, "group": module, "edges": len(page),
                             "nodes": len(nodes), "text_utf16_units": units,
                             "relationships": [{"caller": a, "callee": b} for a, b in page]})
            page, nodes = [], set()
        for pair in group_pairs:
            candidate_nodes = nodes.union(pair)
            candidate = page + [pair]
            if page and (len(candidate) > max_edges or len(candidate_nodes) > max_nodes or
                         len(_page_text(candidate).encode("utf-16-le")) // 2 > max_text_units):
                flush()
            page.append(pair)
            nodes.update(pair)
        flush()
    observed = [(r["caller"], r["callee"]) for p in manifest for r in p["relationships"]]
    if sorted(observed) != pairs:
        raise RuntimeError("Pagination did not preserve all distinct call pairs")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False),
                                          encoding="utf-8")
    return manifest

from collections import defaultdict
from pathlib import Path
import html
import json


def save_call_graph_pages(
    analysis_result,
    output_dir,
    max_edges=100,
):
    """Generate smaller call graphs grouped by caller module."""

    if max_edges <= 0:
        raise ValueError("max_edges must be positive.")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    groups = defaultdict(set)

    # Group and deduplicate call relationships
    for edge in analysis_result.call_graph:
        module = edge.caller.rpartition(".")[0] or "global"

        groups[module].add(
            (edge.caller, edge.callee)
        )

    manifest = []

    for module_index, (module, edges) in enumerate(
        sorted(groups.items()), start=1
    ):
        edges = sorted(edges)

        for start in range(0, len(edges), max_edges):
            page = edges[start:start + max_edges]
            page_number = start // max_edges + 1

            nodes = sorted({
                node
                for edge in page
                for node in edge
            })

            # Short, collision-free Mermaid node IDs
            node_ids = {
                node: f"n{i}"
                for i, node in enumerate(nodes)
            }

            lines = ["flowchart TD"]

            # Generate node definitions
            for node in nodes:
                label = html.escape(node[-100:], quote=True)

                lines.append(
                    f'    {node_ids[node]}["{label}"]'
                )

            # Generate relationships
            for caller, callee in page:
                lines.append(
                    f"    {node_ids[caller]} --> "
                    f"{node_ids[callee]}"
                )

            filename = (
                f"call_graph_{module_index:03d}"
                f"_{page_number:02d}.mmd"
            )

            path = output_dir / filename

            path.write_text(
                "\n".join(lines),
                encoding="utf-8",
            )

            manifest.append({
                "module": module,
                "page": page_number,
                "file": filename,
                "nodes": len(nodes),
                "edges": len(page),
            })

    manifest_path = output_dir / "manifest.json"

    manifest_path.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    return manifest
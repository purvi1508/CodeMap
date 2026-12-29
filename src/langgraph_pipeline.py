"""LangGraph execution engine with Python and unified static architecture routes.

The graph state contains only progress and quality metadata; source code,
AST objects, provider clients and API credentials are not graph channels.
The existing mutable PipelineState is passed as a run-local dependency.
Optional CodeMap stage checkpoints restore run-local dependencies and
start the graph at the next uncommitted node.
"""
from __future__ import annotations

from typing import Any
from typing_extensions import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from .architecture_pipeline import PipelineState, STAGES, execute_stage, save_json, selected_mode, stages_for
from .pipeline_recovery import (
    needs_dataflow_refinement, needs_render_recovery, refine_dataflow,
    recover_render, execute_recovery_node,
)


class ArchitectureGraphState(TypedDict):
    completed_stages: list[str]
    architecture_mode: str | None
    last_completed_stage: str | None
    quality_status: str | None
    warning_count: int
    partial_count: int
    needs_dataflow_refinement: bool
    needs_render_recovery: bool
    semantic_refinement_attempts: int
    render_recovery_attempts: int
    recovery_events: list[dict]


class ArchitectureGraphContext(TypedDict):
    pipeline: PipelineState
    checkpoint: NotRequired[Any]


def progress(state: PipelineState) -> ArchitectureGraphState:
    """Return a new, JSON-serializable progress snapshot."""
    return {
        "completed_stages": list(state.completed_stages),
        "architecture_mode": selected_mode(state),
        "last_completed_stage": state.completed_stages[-1] if state.completed_stages else None,
        "quality_status": state.quality.get("status") if state.quality else None,
        "warning_count": len(state.warnings),
        "partial_count": len(state.partial_reasons),
        "needs_dataflow_refinement": needs_dataflow_refinement(state),
        "needs_render_recovery": needs_render_recovery(state),
        "semantic_refinement_attempts": state.semantic_refinement_attempts,
        "render_recovery_attempts": state.render_recovery_attempts,
        "recovery_events": list(state.recovery_events),
    }


def make_stage_node(number, key, title, function, *, total):
    """Adapt an unchanged CodeMap stage to a LangGraph node."""
    def node(graph_state: ArchitectureGraphState,
             runtime: Runtime[ArchitectureGraphContext]) -> ArchitectureGraphState:
        pipeline = runtime.context["pipeline"]
        # Detect incorrect wiring/duplicate execution before making any calls.
        if graph_state["completed_stages"] != pipeline.completed_stages:
            raise RuntimeError(f"Graph progress and runtime state diverged before {key}")
        if len(pipeline.completed_stages) != number - 1:
            raise RuntimeError(f"Unexpected execution order before stage {key}")
        stage_total = None if key == "ingest" and selected_mode(pipeline) is None else total
        execute_stage(pipeline, number, key, title, function, total=stage_total)
        checkpoint = runtime.context.get("checkpoint")
        if checkpoint is not None:
            checkpoint.commit(pipeline)
        return progress(pipeline)
    return node


def make_recovery_node(key, title, function):
    def node(graph_state: ArchitectureGraphState,
             runtime: Runtime[ArchitectureGraphContext]) -> ArchitectureGraphState:
        pipeline = runtime.context["pipeline"]
        if graph_state["completed_stages"] != pipeline.completed_stages:
            raise RuntimeError(f"Graph progress diverged before {key}")
        execute_recovery_node(pipeline, key, title, function)
        checkpoint = runtime.context.get("checkpoint")
        if checkpoint is not None:
            checkpoint.commit(pipeline)
        return progress(pipeline)
    return node


def route_dataflow(state: ArchitectureGraphState) -> str:
    return "refine_dataflow" if state["needs_dataflow_refinement"] else "deployment"


def route_validation(state: ArchitectureGraphState) -> str:
    return "recover_render" if state["needs_render_recovery"] else END


def route_architecture(state: ArchitectureGraphState) -> str:
    if state["architecture_mode"] == "python":
        return "analyze"
    if state["architecture_mode"] == "unified":
        return "unified_inventory"
    raise RuntimeError("Architecture route not selected after ingestion")


def route_unified_validation(state: ArchitectureGraphState) -> str:
    return "recover_unified_render" if state["needs_render_recovery"] else END


def build_graph(stages=None, *, start_at=None, architecture_mode="python"):
    """Compile one graph with shared ingestion and conditional architecture selection.

    Python retains its exactly-once stages and bounded recovery; the unified
    route performs static analysis and bounded Graphviz recovery only. Custom
    testing stages retain their original linear execution semantics.
    """
    production = stages is None
    if architecture_mode not in {"auto", "python", "unified"}:
        raise ValueError("Unknown architecture mode")
    if not production and architecture_mode != "python":
        raise ValueError("Custom stages do not accept an architecture route")
    stages = tuple(STAGES if production else stages)
    keys = [stage[0] for stage in stages]
    if not keys or len(set(keys)) != len(keys) or any(key in {START, END} for key in keys):
        raise ValueError("Expected at least one uniquely named pipeline stage")
    builder = StateGraph(ArchitectureGraphState, context_schema=ArchitectureGraphContext)
    use_python = not production or architecture_mode in {"python", "auto"}
    use_unified = production and architecture_mode in {"unified", "auto"}

    if use_python:
        for number, (key, title, function) in enumerate(stages, 1):
            builder.add_node(key, make_stage_node(number, key, title, function, total=len(stages)))

    if use_unified:
        from .multilanguage_pipeline import UNIFIED_STAGES, recover_unified_render
        ukeys = [s[0] for s in UNIFIED_STAGES]
        for number, (key, title, function) in enumerate(UNIFIED_STAGES, 1):
            if key == "ingest" and use_python:
                continue
            builder.add_node(key, make_stage_node(number, key, title, function, total=len(UNIFIED_STAGES)))
        for source, target in zip(ukeys, ukeys[1:]):
            if architecture_mode == "auto" and source == "ingest":
                continue
            builder.add_edge(source, target)
        builder.add_node("recover_unified_render", make_recovery_node(
            "recover_unified_render", "Regenerate unified render artifacts", recover_unified_render))
        builder.add_conditional_edges("unified_validate", route_unified_validation,
                                      {"recover_unified_render": "recover_unified_render", END: END})
        builder.add_edge("recover_unified_render", END)

    if use_python:
        for source, target in zip(keys, keys[1:]):
            if production and (source == "dataflow" or
                               (architecture_mode == "auto" and source == "ingest")):
                continue
            builder.add_edge(source, target)
        if production:
            builder.add_node("refine_dataflow", make_recovery_node(
                "refine_dataflow", "Improve fallback data-flow labels", refine_dataflow))
            builder.add_node("recover_render", make_recovery_node(
                "recover_render", "Regenerate and revalidate render artifacts", recover_render))
            builder.add_conditional_edges("dataflow", route_dataflow, {
                "refine_dataflow": "refine_dataflow", "deployment": "deployment"})
            builder.add_edge("refine_dataflow", "deployment")
            builder.add_conditional_edges("validate", route_validation, {
                "recover_render": "recover_render", END: END})
            builder.add_edge("recover_render", END)
        else:
            builder.add_edge(keys[-1], END)

    if production and architecture_mode == "auto":
        builder.add_conditional_edges("ingest", route_architecture,
                                      {"analyze": "analyze", "unified_inventory": "unified_inventory"})
    allowed_start = (set(keys) | ({"refine_dataflow", "recover_render"} if production else set())
                     if use_python else set())
    if use_unified:
        allowed_start |= set(ukeys) | {"recover_unified_render"}
    if start_at is not None and start_at not in allowed_start:
        raise ValueError(f"Invalid graph entry node: {start_at}")
    builder.add_edge(START, start_at or keys[0])
    return builder.compile()


def next_node(state: PipelineState):
    """Select the first uncommitted core or optional node."""
    keys = [key for key, _, _ in STAGES]
    completed = state.completed_stages
    if completed != keys[:len(completed)]:
        raise ValueError("Invalid committed stage prefix")
    if completed:
        last = completed[-1]
        if last == "dataflow" and needs_dataflow_refinement(state):
            return "refine_dataflow"
        if last == "validate":
            return "recover_render" if needs_render_recovery(state) else END
    return keys[len(completed)] if len(completed) < len(keys) else END


def execute_langgraph(state: PipelineState, *, stages=None, checkpoint=None) -> ArchitectureGraphState:
    """Run a fresh graph or resume at a verified CodeMap checkpoint boundary."""
    production = stages is None
    stages = tuple(STAGES if production else stages)
    mode = state.config.architecture_mode if production else "python"
    if checkpoint is not None and (not production or mode != "python"):
        raise ValueError("Checkpointing is supported only for the production Python graph")
    if state.current_stage is not None or (state.completed_stages and checkpoint is None):
        raise ValueError("LangGraph engine requires a fresh run or a verified checkpoint")
    start = next_node(state) if production and mode == "python" else stages[0][0]
    graph = build_graph(None if production else stages, architecture_mode=mode)
    graph_path = state.config.codemap / "pipeline_graph.mmd"
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    graph_path.write_text(graph.get_graph().draw_mermaid(), encoding="utf-8")
    resumed_stages = list(state.completed_stages)
    result: dict[str, Any] | None = None
    completed = False
    try:
        if start == END:
            result = progress(state)
        else:
            if start != stages[0][0]:
                graph = build_graph(start_at=start, architecture_mode=mode)
            result = graph.invoke(
                progress(state),
                config={"recursion_limit": len(stages) + 8},
                context={"pipeline": state, "checkpoint": checkpoint},
            )
        expected = [key for key, _, _ in (stages_for(state) if production else stages)]
        if result.get("completed_stages") != expected or state.completed_stages != expected:
            raise RuntimeError("Compiled graph completed without executing every expected stage")
        state.current_stage = None
        completed = True
        return progress(state)
    finally:
        save_json(state.config.codemap / "graph_execution.json", {
            "schema_version": "1.3", "engine": "langgraph", "completed": completed,
            "requested_architecture_mode": mode, "architecture_mode": selected_mode(state),
            "state": progress(state), "stopped_at_stage": state.current_stage,
            "stage_trace": state.stage_trace, "durable_resume_supported": checkpoint is not None,
            "checkpoint_enabled": checkpoint is not None,
            "resumed_stages": resumed_stages,
            "entry_node": start,
            "checkpointed_stages": list(checkpoint.last_completed) if checkpoint else [],
        })

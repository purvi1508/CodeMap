"""LangGraph v1 execution engine for CodeMap's 14 validated stages.

The graph state contains only progress and quality metadata; source code,
AST objects, provider clients and API credentials are not graph channels.
The existing mutable PipelineState is passed as a run-local dependency.
This is an in-process state graph, not a durable checkpoint/resume engine.
"""
from __future__ import annotations

from typing import Any
from typing_extensions import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from .architecture_pipeline import PipelineState, STAGES, execute_stage, save_json


class ArchitectureGraphState(TypedDict):
    completed_stages: list[str]
    last_completed_stage: str | None
    quality_status: str | None
    warning_count: int
    partial_count: int


class ArchitectureGraphContext(TypedDict):
    pipeline: PipelineState


def progress(state: PipelineState) -> ArchitectureGraphState:
    """Return a new, JSON-serializable progress snapshot."""
    return {
        "completed_stages": list(state.completed_stages),
        "last_completed_stage": state.completed_stages[-1] if state.completed_stages else None,
        "quality_status": state.quality.get("status") if state.quality else None,
        "warning_count": len(state.warnings),
        "partial_count": len(state.partial_reasons),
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
        execute_stage(pipeline, number, key, title, function, total=total)
        return progress(pipeline)
    return node


def build_graph(stages=None):
    """Compile a sequential StateGraph with one real node per stage.

    Sequential scheduling is intentional: provider budget configuration,
    usage accounting and some output writes are process-wide. No automatic
    node retries or parallel fan-out are enabled in this migration.
    """
    stages = tuple(STAGES if stages is None else stages)
    keys = [stage[0] for stage in stages]
    if not keys or len(set(keys)) != len(keys) or any(key in {START, END} for key in keys):
        raise ValueError("Expected at least one uniquely named pipeline stage")
    builder = StateGraph(ArchitectureGraphState, context_schema=ArchitectureGraphContext)
    for number, (key, title, function) in enumerate(stages, 1):
        builder.add_node(key, make_stage_node(number, key, title, function, total=len(stages)))
    builder.add_edge(START, keys[0])
    for source, target in zip(keys, keys[1:]):
        builder.add_edge(source, target)
    builder.add_edge(keys[-1], END)
    return builder.compile()


def execute_langgraph(state: PipelineState, *, stages=None) -> ArchitectureGraphState:
    """Run a fresh in-process graph and save local orchestration artifacts.

    Failure is propagated to the common pipeline runner, which writes usage
    and failure diagnostics even for an interrupted graph.
    """
    stages = tuple(STAGES if stages is None else stages)
    if state.completed_stages or state.current_stage is not None:
        raise ValueError("LangGraph engine currently requires a fresh run; durable resume is not implemented")
    graph = build_graph(stages)
    # Export Mermaid text directly: no remote rendering service or LLM call.
    graph_path = state.config.codemap / "pipeline_graph.mmd"
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    graph_path.write_text(graph.get_graph().draw_mermaid(), encoding="utf-8")
    result: dict[str, Any] | None = None
    completed = False
    try:
        result = graph.invoke(
            progress(state),
            config={"recursion_limit": len(stages) + 8},
            context={"pipeline": state},
        )
        expected = [key for key, _, _ in stages]
        if result.get("completed_stages") != expected or state.completed_stages != expected:
            raise RuntimeError("Compiled graph completed without executing every expected stage")
        state.current_stage = None
        completed = True
        return progress(state)
    finally:
        # This report can diagnose a failed/interrupted graph. It is NOT a
        # checkpoint, and cannot resume the in-memory ingestion object.
        save_json(state.config.codemap / "graph_execution.json", {
            "schema_version": "1.0", "engine": "langgraph", "completed": completed,
            "state": progress(state), "stopped_at_stage": state.current_stage,
            "stage_trace": state.stage_trace, "durable_resume_supported": False,
        })

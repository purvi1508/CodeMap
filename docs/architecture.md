# How CodeMap is organized

The project separates static observations from optional explanations. A function identifier, source coordinate, call observation or dependency edge comes from a source model; an LLM summary is a description of selected evidence and should not be treated as a verified runtime fact.

## Main modules

| Area | Responsibility |
| --- | --- |
| `src/ingest/` | Read local source or obtain a repository snapshot |
| `src/analyzers/` and language adapters | Index source structure, imports, functions and classes |
| `src/architecture_pipeline.py`, `src/langgraph_pipeline.py` | Baseline orchestration, structural and architecture stages |
| `src/ai/function_summarizer.py`, provider/runtime | Prioritized summaries, token budgeting, retries and usage |
| `src/ai/architecture_evidence.py`, profiler, component and workflow models | Evidence, component grouping and local control/data-flow |
| `src/ai/deployment_model.py` | Supported configuration declaration candidates |
| `src/ai/architecture_view_planner.py`, renderer and validator | Plan/render diagrams and check saved consistency |
| `src/intelligence_pipeline.py` | Dependency-ordered deep Python intelligence pipeline |
| `codemap_workspace/` | Local web application, path visualization and revision comparison |

## Deep Python pipeline

The ten checkpointed stages are:

1. Baseline — create or verify a source-matched Python analysis.
2. Knowledge — assemble a typed source-backed graph.
3. Resolution — add conservative static call-binding candidates.
4. Journeys — choose operation roots and bounded static call connectivity.
5. Dataflow — local and cross-call dependency candidates plus retained witnesses.
6. Effects — source-derived state/effect observations and evidence tiers.
7. Infrastructure — supported deployment and launch configuration observations.
8. Semantic — optional bounded explanations from a catalog of facts.
9. Explorer — combine models into the interactive repository view.
10. Studio — operation-focused call, data and effect browsing.

Quality checks reconstruct the supported evidence, check identities and endpoints, and validate digest consistency of published stage files. They do not prove source behavior. If provider output is incomplete or invalid, some stages retain deterministic content. A quality warning or partial summary outcome remains visible.

Q&A, impact, summary caching, Git change intelligence and architecture comparison are independent on-demand tools. They do not modify earlier saved checkpoints or execute target code. The comparison can plan cache eligibility but requires structural artifacts to be reconstructed/revalidated for the new revision.

## Common outputs

```text
runs/<baseline>/
  codemap/
    function_selection.json
    function_llm_summaries.json   # live baseline where available
    architecture_evidence.json
    component_model.json
    architecture_rendered/
    quality_report.json
    pipeline_report.json
    usage_report.json
  diagrams/
runs/<intelligence>/
  pipeline_manifest.json
  knowledge/
  resolution/
  journeys/
  dataflow/
  effects/
  infrastructure/
  semantic/
  explorer/index.html
  studio/operation_studio.html
```

Output names depend on the selected route and mode. Unified static analysis records its own source inventory and graph plans.


# V2.2 — Application operation discovery

The catalog converts the verified Python knowledge graph into a ranked list of
operation candidates. It is not a business-domain classifier. It does not
execute repository code, call an LLM, or assert a runtime call sequence.

## Algorithm

1. Account for every entry declaration and every indexed function.
2. Treat resolved Django, FastAPI, Flask, WebSocket, Celery, package-script,
   management-command, Click/Typer, lifecycle and main-guard handler candidates
   as declared operation roots. Retain unresolved, bootstrap, include and UI
   declarations separately. Several routes for one function retain all declarations.
3. Consider other functions with a resolved outgoing call or an integration
   observation as internal structural seeds. Keep excluded IDs and reasons.
4. Traverse resolved static call edges using BFS, default 4 hops and 200 visited
   nodes (including the root). Recursion is safe. Repeated lexical call sites
   remain distinct in the graph but direct degree counts unique functions.
5. Score each root: entry evidence (100 framework/package, 75 main guard,
   40 lifecycle, 0 internal), distinct callees (4 each, max 20), distinct
   callers (2 each, max 12), bounded reachable functions (2 each, max 24),
   cross-component reach (4 per other component, max 16), integration
   observations (5 each, max 15), and existing reported complexity
   (complexity minus one, clipped to 0–8). These are heuristic weights,
   not learned probabilities, and have not been benchmark-calibrated.
6. Select declared candidates first with round-robin component diversity,
   reserving up to one quarter of the selection for internal seeds; fill
   unused slots with other candidates. Default selection: 12. This is not
   a global descending-score top-k, because component diversity matters.
7. Record exact edge IDs for up to 8 static shortest-path examples per selected
   operation, prioritizing cross-component and integration-bearing targets.
   Report unresolved call observations and explicit traversal truncation.
8. Revalidate the input graph against the original run then reconstruct the
   catalog to check consistency. The check is structural, not a proof of
   correctness of Python resolution or the upstream semantic interpretations.

A source function's supplied LLM purpose is displayed as unverified context,
never as a ranking signal. Capability areas are component inventory buckets,
not business capabilities discovered by semantic synthesis. This is the seed
selection foundation for later operation journeys.

## CLI

Use the V2.1 graph built from a saved Python-route run. Keep source run, graph
and catalog in separate directories.

```bash
export CAP="runs/android-world-capabilities-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.capability_model build \
  --run-dir "$RUN" --graph "$KG/knowledge_graph.json" \
  --output-dir "$CAP" --limit 12 --max-hops 4 --max-nodes 200
python -m src.ai.capability_model verify \
  --run-dir "$RUN" --graph "$KG/knowledge_graph.json" \
  --model "$CAP/capability_model.json"
open "$CAP/capability_report.md"
```

The catalog retains candidate IDs, all declaration IDs and source references,
score components, unresolved edges and selected bounded reachability. JSON and
Markdown outputs contain source metadata and possibly LLM summaries; keep them
private for proprietary repositories.

## Known limitations

- Unresolved callbacks (e.g. absl.app.run(main)), dynamic dispatch, reflective
  calls, registries and dependencies cannot become new edges from this catalog.
- Integrations are inherited from the graph, not newly discovered.
- The BFS metrics are bounded, and cut flags signal actual encountered
  unexplored neighbors. Absence of a static path is not evidence of absence.
- No temporal execution, data transformations, state diffs, or live deployment
  proof is implemented.
- Python route only; unified multi-language graph support remains future work.
- No existing pipeline entry point is modified.

## Testing

The ten tests exercise real upstream evidence/graph fixtures, including Django,
FastAPI, Celery, shared handlers, recursive calls, unresolved declarations,
bounded traversal, deterministic reconstruction, large inventory, summary-free
ranking and the CLI. All ten existing knowledge graph tests also passed in the
isolated harness. The actual AndroidWorld and full laptop regression suites
remain to be run.

# V2.4 — Operation journeys

Requires V2.1 knowledge graph, V2.2 capability discovery and V2.3 call resolution.
Runs on the exact local source checkout used for the resolution overlay.
No new LLM requests and no repository code execution.

## What is new

- Reuse the verified graph and resolution overlay in memory.
- Prefer connected selected operations (at least two downstream functions)
  before shallow ones. Internal seeds already within a selected journey and
  with at least 80% overlapping explored nodes are deferred. These are
  heuristic selection rules, not calibrated business-importance metrics.
- Explicit --focus can include any uniquely identified indexed function,
  including an operation that wasn't in the selected catalog.
- Deterministic breadth-first resolved static reachability with default 6
  hops and 80 visited functions per journey. Retain all call observations
  whose caller is visited, including repeated, recursive and unresolved calls.
- Connect each resolved call observation to a source-region candidate and
  callee CFG entry when available. Keep unresolved, unexpanded, ambiguous and
  unmapped regions visible. Calls after unconditional transfers may be indexed
  lexically without matching a reachable local CFG region.
- Build local deterministic AST control-flow graphs for every visited function.
  Budget default is 100 nodes per function; oversized CFGs are omitted but
  their call observations are retained. Preserve explicit branches, loops,
  returns, opaque exception/managed-context regions and source anchors.
- Produce component-level call-site counts and up to five diverse shortest
  path witnesses per operation; no inferred chronological execution sequence.
- Standalone local HTML explorer with expandable per-function source-region
  tables, call links, boundary categories, entry declarations, previous
  unverified summaries and integration observations. No external assets.
- Graphviz DOT and optional SVG component diagrams; SVG graph identities
  checked against the model. Visual aesthetics are not automatically proven.

## CLI

```bash
export JOURNEY="runs/android-world-journeys-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.operation_journeys build \
  --source "$SRC" --run-dir "$RUN" \
  --graph "$KG/knowledge_graph.json" --resolution-dir "$RES" \
  --output-dir "$JOURNEY" --limit 6 --max-hops 6 \
  --max-functions 80 --render
python -m src.ai.operation_journeys verify \
  --source "$SRC" --run-dir "$RUN" \
  --graph "$KG/knowledge_graph.json" --resolution-dir "$RES" \
  --output-dir "$JOURNEY"
open "$JOURNEY/journey_explorer.html"
```

Use --include-tests on both commands only if the original run included tests.
Omit --render if Graphviz is not available; the HTML and DOT still work.
Repeat --focus to pin important operations. For the logged AndroidWorld
snapshot, examples: --focus run.py::main and --focus minimal_task_runner.py::main.
Give a fresh output directory on each build.

## Outputs

operation_journeys.json, journey_quality.json, journey_explorer.html,
journey_NN_components.dot and optional .svg. Original run, graph, resolution
and capability artifacts are not modified. The CLI verifies original graph
and overlay against the saved source models prior to journey construction.
The quality gate reconstructs the model and checks HTML/DOT consistency and
rendered SVG graph identities with verify. It is not a runtime correctness or
semantic accuracy benchmark.

## Limitations

No interprocedural return/argument bindings, data lineage, state changes,
runtime scheduling, dynamic dispatch inference or deployment topology are
introduced by this stage. Do not read call-path examples as executed steps.
Source-derived local CFG descriptions remain elementary when no prior summary
exists. Full business interpretation and integrated data transformations
are future work. Python route only.

## Tests

9 new tests passed in an isolated harness using earlier actual source models:
call-site accounting, branch/loop/opaque CFG, recursive calls, source anchors,
budgets, root overlap, deterministic validation, source mismatch, escaped HTML
and Graphviz component SVG graph identities. All 28 earlier V2 tests passed.
Actual AndroidWorld artifacts on the user's Mac and full repository tests
remain to be verified with this update. Synthetic fixture results are not
benchmark precision/recall.

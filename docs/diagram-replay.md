# Rebuild Python diagrams from a saved analysis

From the CodeMap root, use a fresh output directory and a prior Python run with its codemap folder intact.

```bash
python -m src.replay_diagrams --run-dir runs/my-run --output-dir runs/my-replay
open runs/my-replay/CodeMap_Replay.html
```

The replay uses the existing CodeMap dependencies and Graphviz. It checks snapshot consistency, recomputes the system profile and deterministic component membership, updates component references, and renders a new gallery. It preserves saved function summaries, workflow labels, call sites, callback evidence and data lineage. It makes no new provider requests. The input folder remains unchanged. The gallery and sidecars can contain private source names and AI descriptions.

## Reading the result

- The package view maps direct neighbors within the focal folder into provisional filename-based roles. It requires at least six modules and 3–16 groups with 1–36 directed group links. The plan keeps the underlying observations, including links inside a role. For more complex graphs inspect the hierarchy and component detail.
- The call view uses saved captions first and function purposes second. New online workflows request captions only for missing purposes, subject to LLM_DIAGRAM_MAX_CALLS. Expand the node table in the replay to read the complete saved purpose.
- In large Python repositories, a connected package with at least six modules and at least three internally linked modules can expose up to 16 individual files for semantic grouping. Remaining files stay grouped. Source directories are prioritized over examples and benchmarks. The existing LLM_COMPONENT_MAX_CALLS setting still bounds requests.
- Unsubstantiated packaging roles are downgraded to unknown and recorded in the grouping audit. Invalid ownership still fails validation. Mixing auxiliary and core units or recombining six or more units in one directory falls back to the prior groups.
- The static gate checks consistency and render integrity. It cannot establish execution order, semantic accuracy, or a complete cross-function data path.

## Repository guide and online explanations

Use this on a saved Python analysis after installing the CodeMap requirements and Graphviz. The same command without `--online` works without API credentials.

```bash
RUN="/path/to/saved/python-baseline"
OUT="$RUN/guide-$(date +%Y%m%d-%H%M%S)"
python -m src.replay_diagrams --run-dir "$RUN" --output-dir "$OUT" --online
open "$OUT/CodeMap_Replay.html"
```

The online option reads your existing provider settings from the local .env and process environment. It sends bounded view names, IDs, static edges and short descriptions to that provider. Two sections share one request. Ten diagrams and an overview use six planned batches; retry attempts can increase the measured request count. The provider can charge for requests. Usage here excludes the earlier analysis. The replay retains the previous source index and function summaries. It does not run the target project or repeat the live component-grouping stage.

Inspect explanation_report.json for accepted sections, missing references, request exceptions and token usage. Node IDs are checked for membership, but prose can still be incorrect. Failure to accept any online section returns a nonzero exit code after saving the local guide. The HTML contains function summaries, paths and call names. Treat it as project data.

The function explorer computes one shortest call path from the selected entry to each reachable symbol. Lines on caller links refer to the caller file. Unresolved expressions are kept separate. The worked example, depth control and GitHub links require the pinned RLM source digest and focus. Other Python projects get the general explorer and view explanations. No direct path proves runtime execution or value propagation.

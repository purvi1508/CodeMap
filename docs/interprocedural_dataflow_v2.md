# V2.5 — Interprocedural data dependency candidates

Requires installed V2.1–V2.4, completed operation journeys and the exact
local source checkout. The CLI revalidates the baseline graph, resolution
overlay and journey model before building this layer. No LLM requests or
repository code execution.

## Model

- Function parameter nodes, flow-insensitive local symbol nodes, AST
  expression nodes, call argument slots, call result nodes, and explicit
  function return candidates.
- Assignment, read, expression, unpack, iteration and access dependency
  candidates. Branch conditions are not fabricated as value dependencies.
- Explicit positional/keyword argument-to-parameter edges, defaulted
  parameter names, and narrowly supported bound instance receivers.
- Constructor argument bindings where supported; never bind the initializer's
  return to the constructed object result.
- Call-site-tagged return links for supported resolved calls. Starred/variadic
  arguments, ambiguous receivers, unexpected decorators, coroutines and
  generators are explicitly unmodeled. Unknown call results are opaque;
  no edge is invented from arguments to the result of an unknown call.
- All original lexical call observations within the union of visited journey
  functions are accounted for as mapped or unmodeled, with original edge IDs
  and source locations. Same-line ambiguous calls are not upgraded.
- Trace witnesses use BFS on (node, call-site stack) states. An argument edge
  pushes its call ID and a return edge pops only the matching ID, preventing
  a return from one invocation from jumping to another. Local symbols still
  merge across assignments/branches, so trace feasibility is not proved.
- Witnesses start at root parameters or observed opaque intermediate call
  results. Intermediate origins do not claim where the external value came
  from; they begin with an empty stack and cannot return to a caller whose
  entry was not traversed. Bounded to 12 root origins and 16 opaque origins,
  default 8 witnesses per journey, 40 dependency edges per path, 8 stack
  frames, 3000 visited states per origin. Budget events are recorded.

A full graph is a union of analyzed functions, not a context-sensitive
runtime heap. Candidate paths are restricted to each journey's visited
functions. Graph-wide unqualified reachability may mix invocation contexts;
use the provided matched witnesses instead.

## Run

```bash
export FLOW="runs/android-world-lineage-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.interprocedural_dataflow build \
  --source "$SRC" --run-dir "$RUN" --graph "$KG/knowledge_graph.json" \
  --resolution-dir "$RES" --journey-dir "$JOURNEY" --output-dir "$FLOW"
python -m src.ai.interprocedural_dataflow verify \
  --source "$SRC" --run-dir "$RUN" --graph "$KG/knowledge_graph.json" \
  --resolution-dir "$RES" --journey-dir "$JOURNEY" --output-dir "$FLOW"
open "$FLOW/dataflow_explorer.html"
```

Use --include-tests on both commands only if the original run included tests.
A fresh output directory is required. For focused journeys use the relevant
journey directory, e.g. FOCUSED instead of JOURNEY.

## Outputs

- interprocedural_dataflow.json: complete typed data dependency candidates,
  local boundary records, call-site bindings, trace witnesses and coverage.
- dataflow_quality.json: deterministic model reconstruction and source checks.
- dataflow_explorer.html: offline HTML; each journey shows source-backed
  dependency paths, expandable local dependencies and per-function call
  bindings, opaque statuses and unmodeled lexical sites.

The HTML and JSON can contain source expressions and potentially sensitive
literals. Do not publish proprietary results without review.

## Limitations

This is a static, flow-insensitive dependency graph. It does not implement
SSA or reaching definitions, precise tuple projection, path feasibility,
heap aliasing, concrete values, implicit control dependencies, nested
functions, arbitrary comprehensions, coroutine result semantics, dynamic
dispatch, state changes, object-field writes, or library-specific transforms.
Explicit argument binding is syntactic; original call targets remain
candidates. Return edges are explicit candidates, not execution guarantees.
State changes and side effects are the next V2 stage.

## Tests

Nine targeted tests passed in an isolated harness with actual earlier
source-model modules. Includes a controlled fixture in which two calls to the
same identity helper must not allow first-call data to flow through the
second-call return, keyword-only and positional-only binding, constructor
return exclusion, opaque calls and intermediate origins, starred and
duplicate observations, global write boundaries, trace budgets and
deterministic reconstruction. All 37 existing V2 targeted tests passed.
The actual AndroidWorld integration and full laptop regression suite remain
unverified for this stage. No precision/recall claim is made.

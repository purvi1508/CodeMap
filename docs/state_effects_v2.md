# V2.6 — Static state and side-effect intelligence

Requires V2.1–V2.5, the exact source checkout, completed operation journeys
and their corresponding interprocedural dataflow model. The CLI reconstructs
all upstream evidence before analysis. No repository execution, LLM calls,
filesystem mutation of the target project or external service access.

## Evidence tiers

- direct_syntax: attribute, subscript, declared global/nonlocal assignment,
  augmented assignment, deletion and supported iteration/context binding.
  Includes explicitly import-resolved os.environ subscript writes. Direct
  syntax observes a source operation, not that it actually executes.
- recognized_api_binding_candidate: known import/builtin bindings or narrowly
  tracked local handles. Supports common file/path/OS/shutil operations,
  SQLite connections/cursors and simple literal SQL, transaction calls,
  Requests/httpx/urllib requests, subprocess/OS process invocation,
  setattr/delattr. The API binding itself is a candidate; file modes and
  SQL verbs indicate possible intent, not runtime outcomes.
- local_type_candidate: common mutations on narrowly tracked list/dict/set
  instances (single syntactic local assignment).
- name_only_candidate: generic mutation/effect/action method names
  (including Android-style actions). Do not interpret these as verified
  object mutations, database writes, network requests or device interactions.

Tracked handles must come from recognized constructors or local assignments
with a single syntactic store, no rebinding or ambiguous local scope.
Branch/context maps are copied rather than leaking uncertain assignments
into later unrelated statements. Unrecognized handles retain name-only calls.
SQL statements are not retained; only a recognized leading verb is classified.
SQL scripts, CTEs, dynamic SQL, unknown modes and other unsupported cases
remain unknown. HTTP request methods do not establish remote mutations.

## Propagation and data linkage

Each effect receives a deterministic ID, function/source coordinates, tier,
intent, optional original call-edge ID, and exact source-anchored data-input
node IDs from V2.5. Each operation journey lists direct root observations
and effects in statically reachable callees, with a shortest call-edge witness.
The same observation can occur in several journey contexts; global counts
deduplicate by effect ID.

Input witnesses use the existing typed data graph and a bounded matched
call/return stack, starting from root parameters or observed opaque
intermediate results. A witness to an effect input is not a before/after
state transition. Default trace bounds: 8 witnesses per journey, 40 steps,
3000 states per origin, 8 call frames, 24 origins. Record budget encounters.

## Run

```bash
export EFFECT="runs/android-world-effects-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.state_effects build \
  --source "$SRC" --run-dir "$RUN" --graph "$KG/knowledge_graph.json" \
  --resolution-dir "$RES" --journey-dir "$JOURNEY" --flow-dir "$FLOW" \
  --output-dir "$EFFECT"
python -m src.ai.state_effects verify \
  --source "$SRC" --run-dir "$RUN" --graph "$KG/knowledge_graph.json" \
  --resolution-dir "$RES" --journey-dir "$JOURNEY" --flow-dir "$FLOW" \
  --output-dir "$EFFECT"
open "$EFFECT/state_effects_explorer.html"
```

Use --include-tests on both commands only if original run included tests.
FLOW must be generated from the same JOURNEY directory (if using FOCUSED,
substitute it in both V2.5 and V2.6). Output must be fresh and outside input
directories. Existing run files and source are not overwritten.

## Artifacts

state_effects.json, state_effects_quality.json, state_effects_explorer.html.
HTML groups effects by journey and category, with expandable source observations,
component paths, evidence tiers, data input anchors and dependency witnesses.
Unmodeled nested scopes are listed in JSON. Generated outputs may contain
source identifiers or literals; review before sharing proprietary results.

## Limitations and tests

No concrete state snapshots, heap aliasing, whole-repository or module-level
effect completeness, implicit effects of descriptor calls or library-wide
semantic summaries, actual DB transactions, remote writes or Android device
actions are verified. Most ORM and custom API methods remain name-only.
No new runtime or deployment claims are made.

9 targeted tests passed in an isolated harness: direct state writes,
filesystem/SQLite/HTTP operations, shadowed API and rebound handles, process
and environment-variable candidates, nested-scope omissions, static effect
propagation, source-backed matched witnesses and reconstruction/HTML checks.
All 46 earlier V2 tests passed. The actual AndroidWorld V2.6 integration and
full Mac regression suite remain unverified. No benchmark precision/recall
claim is made.

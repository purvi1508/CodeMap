# V2.3 — Conservative call resolution

Requires V2.1 and V2.2. This separate stage re-ingests the exact local source
checkout and verifies its file inventory SHA fingerprint against the saved
Python evidence. It never executes target code or makes an LLM request.
Use the same test inclusion setting as the original run.

## Supported candidates

- Direct unambiguous module binding for top-level indexed Python functions
  and class methods, including imported bindings.
- Single unconditional assignment of a local alias to a known function/class.
- Single unconditional local constructor assignment to an indexed class;
  resolve method candidates on the inferred instance.
- Direct constructor call to an explicitly indexed __init__ (or single known
  inherited initializer).
- Direct self/cls method candidate; single known base method and zero-argument
  super() in narrow method cases.
- One direct self.field constructor assignment in __init__, with no other
  lexical write under the supported receiver naming convention.
- Explicit absl.app.run(main) in a main guard, resolved via import binding.

Ambiguous duplicate call sites on a single source line are not upgraded.
Unsupported receivers, conditional/reassigned variables, unknown or multiple
inheritance bases, decorated classes in constructor inference, and other
dynamic targets are left unresolved. Other mutations, descriptors, decorators,
subclass overrides, dynamic rebinding and external callbacks may still affect
runtime behavior; these are source candidates, not verified call targets.

Original resolved observations are not independently revalidated. Remaining
unresolved lexical sites are categorized as standard-library import candidate,
external import candidate, builtin-name candidate, internal binding unresolved,
or dynamic/unknown. An external import candidate is not verified installed.

## Outputs

- resolution_model.json: exact baseline observation pointer, graph IDs,
  source and target ranges, candidate rule, original status; explicit callbacks;
  one category per remaining unresolved observation.
- resolution_quality.json: deterministic reconstruction and snapshot checks.
- enhanced_capability_model.json / enhanced_capability_report.md: V2.2 catalog
  rebuilt from an in-memory projection that includes new candidates and
  callbacks. Replaced unresolved links are suppressed only inside this
  projection; original evidence/graph remains unchanged.
- No new V2.1 knowledge_graph.json is written: overlay projections have a
  different provenance contract. Reconstruct with project_graph(graph, model)
  for the next journey stage; do not pass them to the old V2.1 validator.

## Run

Source must be a local checkout of the exact saved commit, not just the latest
repository branch. A mismatch deliberately prevents analysis.

```bash
python -m src.ai.call_resolution build \
  --source "$SRC" --run-dir "$RUN" \
  --graph "$KG/knowledge_graph.json" --output-dir "$RES" --limit 12

python -m src.ai.call_resolution verify \
  --source "$SRC" --run-dir "$RUN" \
  --graph "$KG/knowledge_graph.json" --output-dir "$RES"
```

Use --include-tests on both commands only if the original run included tests.

## Testing and limitations

8 new tests plus the 20 prior V2 tests passed in an isolated harness with real
upstream source evidence builders. Synthetic fixture: 30 lexical observations,
14 additional candidates, one explicit callback, 16 remaining observations.
This is NOT a precision/recall score; AndroidWorld has not been evaluated here.
The CLI on the full Mac project and full regression suite remain unverified.

General callbacks, nested functions, module alias assignments, arbitrary
registry dispatch, multi-base method resolution, interprocedural points-to
analysis, return-type inference and runtime verification are future work.
No business capability semantics, state changes, data transformations or
execution order are inferred in this stage.

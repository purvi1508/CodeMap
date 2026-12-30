# V2.8 — Semantic architecture intelligence

Generate a human-readable, source-linked application report from a verified
V2.1–V2.7 analysis, without repeating repository ingestion over the network
or running the original summarization stage. The CLI re-ingests the local
checkout and reconstructs the upstream evidence to check consistency.

## Report contents

- Application classification, operation candidates and representative
  literal-redacted Python root excerpts.
- Logical component responsibilities (provisional roles and representative
  functions) and source-backed component connections.
- Declared deployment configuration and source environment observations.
- For each selected operation: local inputs, branch/return expression
  examples, bounded static call paths, interprocedural data-dependency
  examples, potential state effects, input-to-effect witnesses and
  unresolved-call counts.
- An expandable evidence index with repository-relative source coordinates
  and model record pointers. The HTML supports citation navigation and
  horizontal static path visualization. Markdown is also exported.

## LLM policy and optimization

Offline is the default and does not instantiate a provider. Live mode is
explicit opt-in (`--live`). It uses the project's existing create_llm and
invoke_llm runtime, respecting the configured input/output and TPM limits.
The default plan allows six new wrapper calls; overview, components and
deployment are followed by the selected operations in existing rank order.
A request contains diverse evidence kinds first, then additional evidence
up to the estimated input budget and max fact count. Small sections do not
receive arbitrary unrelated source context.

The planner uses tiktoken o200k_base when installed, otherwise a conservative
UTF-8 byte upper bound plus a formatting reserve. Actual model tokenization
may differ. The runtime enforces its own budget. Calls are sequential to
avoid rate-limit contention. No extra repair requests are made by this
stage; provider SDK/runtime retry behavior may add HTTP attempts. The local
report counts wrapper requests and estimated input tokens, not invoices or
provider-reported usage.

Each response must contain 1–4 short claims and 1–4 valid IDs per claim.
Unknown/out-of-section IDs, missing fields, invalid JSON, oversized text or
length-finished responses are rejected as a section-level fallback.
Unenriched sections retain deterministic observations. The LLM is never
allowed to create graph edges, source facts or topology records.

Optional cache stores only structurally accepted claims, keyed by schema,
provider/model identity, exact system+user prompt and output cap. A cache
hit costs no new wrapper request. Use separate caches if provider endpoints
or credentials change. Cached responses are revalidated; cache is not
cryptographic proof that a provider generated the text. Keep it private.

## Apply and test

Requires the preceding V2 updates (especially state_effects and
infrastructure_intelligence), Python 3.11+, existing LLM runtime for live
mode, and PyYAML for YAML configuration reconstruction.

```bash
python -m unittest discover -s tests -p 'test_semantic_architecture.py' -v
```

## Run on AndroidWorld

Use the same local checkout and all previously generated artifact paths.
Use `--include-tests` on both commands only if the original run included
tests. Generate an offline report first if desired: omit `--live` and
`--cache-dir`. The output directory must be fresh and outside inputs.

```bash
export SEM="runs/android-world-semantic-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.semantic_architecture build \
  --source "$SRC" --run-dir "$RUN" \
  --graph "$KG/knowledge_graph.json" \
  --resolution-dir "$RES" --journey-dir "$JOURNEY" \
  --flow-dir "$FLOW" --effects-dir "$EFFECT" \
  --infra-dir "$INFRA" --output-dir "$SEM" \
  --live --max-requests 6 \
  --max-input-tokens 4500 --max-output-tokens 2500 \
  --cache-dir runs/semantic-cache

python -m src.ai.semantic_architecture verify \
  --source "$SRC" --run-dir "$RUN" \
  --graph "$KG/knowledge_graph.json" \
  --resolution-dir "$RES" --journey-dir "$JOURNEY" \
  --flow-dir "$FLOW" --effects-dir "$EFFECT" \
  --infra-dir "$INFRA" --output-dir "$SEM"

open "$SEM/application_understanding.html"
cat "$SEM/semantic_quality.json"
```

For a more extensive second live run with the same evidence/settings, pick
a new SEM and re-use the cache. A six-request budget is for six new calls,
not six total sections: earlier accepted cached sections can be reused.
To enrich all remaining sections in one run, increase the new-call cap
(up to 30).

## Artifacts

- semantic_architecture.json: complete evidence plan, selection, section
  claims and fallback status; upstream hashes, limits and settings.
- semantic_quality.json: evidence reconstruction, request budget and
  citation/schema validation status.
- application_understanding.html: source-linked local explorer.
- application_understanding.md: shareable report with evidence index.

## Tests and limitations

12 new tests and 65 preceding targeted V2 tests passed (77 total) in the
isolated available-module harness. Tests exercise offline output, bounded
context, fake live responses, invalid citations, provider exceptions,
truncation/schema rejection, cache revalidation, literal redaction,
tamper detection, actual static cross-function/data-to-effect fixture
relationships and HTML/Markdown citations. No real provider request or
AndroidWorld V2.8 full run has been made here, nor has the entire Mac
regression suite been run.

A source-matching citation does not prove an LLM claim is entailed.
Verification reconstructs upstream artifacts and the selected evidence
catalog, checks budgets/citation membership and regenerates report output;
it does not independently prove natural-language claims or authenticate
provider provenance. All interpretations are labelled unverified.
Configuration and dynamic runtime gaps are retained, not fabricated.

Live analysis sends bounded repository identifiers, paths, structural
facts, declaration templates and redacted AST excerpts to the configured
provider. Comments and literal values are removed from excerpts, no env
values or connection URLs are intentionally included. Identifiers, code
structure, routes, image/resource names and paths can still be sensitive.
Do not send confidential source without permission; offline mode is safer.
Review output before publishing. This stage is not yet integrated into the
main LangGraph pipeline or the unified interactive explorer.

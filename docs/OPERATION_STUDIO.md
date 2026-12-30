# V2.11 — Operation Studio

An offline, self-contained HTML dashboard for understanding a selected application operation. It builds from the existing **verified V2.9 explorer**, with optional **V2.10.1 scoped Q&A**. No new LLM calls, ingestion, execution or dependencies.

## Views

- **Call flow:** focus any indexed function; inspect incoming/outgoing call candidates; browse root-to-target witnesses and local control-transfer edges.
- **Data lineage:** independent, directed retained dependency witnesses; filter exact argument-to-parameter and return-to-call-result bindings; inspect local dependencies by function. Unknown origins and absent complete root-parameter-to-return witnesses stay explicit.
- **State effects:** filter possible effects by category; follow retained data-to-input witnesses without claiming the effect actually occurred.
- **Deployment:** declared repository resources and any saved operation-specific launch association, not runtime topology.
- **Gaps:** unresolved call boundaries, source anchors and model coverage.
- **Saved Q&A:** optional scope-matched, citation-checked answers. Inspect cited records; semantic entailment remains unverified.

Click a value, arrow, function, or effect to see its original record and file/line coordinates. The arrows show static relationships, not a timeline. No invented links join separate witnesses. The file contains repository identifiers and source-derived labels; treat as private.

## Build and verify

Use the same shell variables as previous V2 runs; choose a fresh output directory. The optional Q&A directory must contain a V2.10.1 report built with the same explorer model.

```bash
export STUDIO="runs/android-world-studio-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.operation_studio build \
  --explorer-dir "$EXPLORER" \
  --qa-dir "$QA_SCOPE" \
  --output-dir "$STUDIO"
python -m src.ai.operation_studio verify \
  --explorer-dir "$EXPLORER" \
  --qa-dir "$QA_SCOPE" \
  --output-dir "$STUDIO"
open "$STUDIO/operation_studio.html"
```

Omit `--qa-dir` from both commands to build without Q&A.

Outputs: `studio_model.json`, `studio_quality.json`, `operation_studio.html`.
The verification reconstructs the same projection from the saved explorer, checks scoped endpoint and witness continuity, attached Q&A report integrity, and byte-equivalent HTML. It does not independently reanalyze source or prove semantic/runtime correctness.

## Test results and limitations

114 prior V2 tests plus 10 new studio tests passed on assembled V2 modules (synthetic fixtures, mocked LLMs), 124 total. A Node minimal-DOM harness exercised operation switching, tabs, inspector and filter on generated fixture HTML. This is not a layout/browser engine test; the local Chromium executable was unavailable. Actual AndroidWorld rendering and data coverage still need laptop verification. No live provider was used for the update.

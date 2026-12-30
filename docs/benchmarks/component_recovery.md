# Bounded component hierarchy recovery

## Observed Healthchecks preview (before recovery update)

- Recovered function summaries matched: 100.
- Module ownership: 373/373.
- Deterministic package units: 14.
- Cross-component relationships: 18; cross-component call sites: 158.
- Observed technology import relationships: 52.
- Global grouping attempt: 14 units, 2,547 estimated input tokens, rejected with ValueError.
- Method: deterministic_fallback.

The original diagnostic did not reveal whether the rejection was due to response
length, JSON decoding, or membership/schema validation. These numbers establish
static coverage, not the accuracy of semantic architecture claims.

## Changes

- Record bounded, fixed rejection reason codes without raw provider/source content.
- Detect truncation, malformed JSON and duplicate JSON object keys.
- After a rejected global request, try smaller disjoint chunks; split again only
  while budget permits. Preserve accepted groups and deterministic ownership of
  any unprocessed or rejected units.
- Do not blindly repeat an unchanged rejected global workload.
- Stop on provider/runtime failures rather than splitting an unrelated error.
- Limit responsibilities to concise descriptions in the prompt, not verified claims.
- Default maximum of four attempts; input, output and TPM constraints still apply.
- Rebuild graph relationships from original evidence after regrouping.

## Local tests

23 targeted tests passed in an isolated harness with mocked provider calls.
The scale test uses synthetic call evidence, matching the observed 373 modules,
14 package units, 18 relationship pairs and 158 call sites. A simulated length
failure produced request sizes 14, 7, 7; both halves accepted; no fallback units.
All 373 module assignments, 18 pairs and 158 call sites were preserved.
This is a regression test, not a live Healthchecks rerun or measured LLM accuracy.
Run the full repository suite locally and perform the live component-only preview
before reporting end-to-end results.

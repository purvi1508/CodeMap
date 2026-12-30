# Hierarchical component grouping

## Live summary recovery (reported by user)
All 28 missing summaries recovered: 72 previous + 28 new = 100/100.
191.034 seconds; 8 API calls; 18,971 reported tokens; 2 length-finished responses;
11 complete records recovered from incomplete responses. This is summary-only:
architecture artifacts from the earlier partial run were not regenerated.

## Component grouping change
For large Python inventories (>32 indexed modules), deterministic package units
are created from the existing package grouping. Every unit includes compact
representative module and function hints, external import evidence, and counts of
resolved cross-unit calls/imports. The LLM receives short unit IDs, not a list of
all individual modules. It can label or merge whole units, never split them.
Module ownership is expanded to original IDs and checked against the full source
inventory, including isolated packaging candidates. Relationships are derived
again from static evidence, not from model output. Semantic claims remain
unverified.

If all units fit the input, output-estimate and TPM budgets, one global grouping
request is made. Otherwise units are partitioned into affordable batches and a
final synthesis is attempted if affordable. The configurable
LLM_COMPONENT_MAX_CALLS (default 4, zero disables large-project semantic grouping)
caps attempted grouping requests, including synthesis; no retries. Invalid,
unprocessed or over-budget units retain deterministic grouping. A partial/fallback
status is reported. Small projects retain their existing single-call behavior.
The output overhead 512 + 140 tokens per unit is a planning heuristic, not a
guarantee of completion length. Actual provider usage can differ. Other pipeline
stages' budgets are unchanged.

## Offline mocked replay
Saved Healthchecks snapshot: 373 modules -> 14 package units. Using a mock
estimator (512 + characters/4; 2,187 approximate tokens), one mock grouping
request fit the configured 4,500-input, 2,500-output and 8,000-TPM budgets.
All 373 module owners, 18 cross-component relationships and 158 resolved
cross-component call sites were preserved in an identity-grouping mock.
This does not demonstrate live token counts, semantic accuracy, or quality
improvements. The current user run has richer summaries than the archived
snapshot. The exact dry-run estimator on the user's Mac must determine fit.

18 component tests passed (7 previous + 11 new). Tests cover ownership,
packaging isolation, malformed grouping, budget limits, chunk synthesis,
zero/disabled/offline requests, snapshot checks and deterministic compaction.
Tests are scoped to this stage with mocked providers; the full Mac regression
suite and live Groq grouping still need running.

## Limitations
Package membership is a deterministic coarse prior, not learned subsystem truth.
A semantic call cannot split an existing package unit. Merged units legitimately
internalize some former cross-component edges; all original source evidence
remains. This is logical architecture grouping, not verified deployment or a
runtime interaction graph. Pattern detection, persistent cache and Git-loader
cleanup are separate future updates.

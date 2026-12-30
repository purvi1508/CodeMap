# Adaptive summary recovery

## Observed baseline (user Mac, Healthchecks)

The selective live run completed 14/14 stages and 6/6 architecture PNGs. Status partial. It selected 100/782 functions, successfully summarized 72, and intentionally omitted 682 from the summary stage while preserving all indexed source facts. The 11 initial batches consumed 15 actual summary requests (four retries), plus four other semantic requests. The full run took 1,088.79 seconds and reported 103,591 total tokens. Both failed batches had 14 functions. Unterminated JSON suggests truncation but the old log does not record finish reasons, so truncation is not proven.

## Changes

- Default estimated completion allowance: 240 tokens per function plus 512 shared tokens; at a 2,500-token cap this permits at most 8 functions. Remaining heuristics include input cap, shared TPM and batch size.
- Compact four-string JSON schema, no invented records, complete known identifiers only. Independently decoded valid prefix records from malformed/truncated JSON are retained. Unknown and duplicate identifiers are not accepted.
- Invalid batches split immediately; only unresolved records are resubmitted. Singletons and transient provider failures have bounded retries.
- Shared additional-request budget defaults to twice the initial batch count. LLM_SUMMARY_MAX_RECOVERY_CALLS overrides it; zero disables recovery. Initial requests do not consume recovery slots. A global hard quota is not provided for the entire pipeline; other stages retain their own budgets.
- Serialize atomic checkpoint writes across workers and save successful sub-batches before the parent batch completes. No automatic reuse of unverified summaries from other source snapshots.
- Diagnostics count request attempts through the wrapper (some can be rejected before provider contact), length finish reasons when exposed, incomplete responses, split events, accepted records from incomplete responses, and recovery requests. Actual API usage remains in usage_report.json.
- New recovery-only CLI verifies the prior normalized model fingerprint, checks canonical IDs, retains valid old records and requests only missing ones in a fresh folder. It does not rerender or alter the original run.
- Checkpoints fingerprint the new summary environment settings, including workers and recovery allowance.

## What was tested locally

20 new tests and the 288-test reconstructed regression suite passed. See [regression log](summary-recovery-regression.log). New tests use mock providers, explicit token-estimator fixtures and a reconstructed development checkout. Existing offline tests remain network-blocked. Results are regression evidence, not production-provider compatibility or measured performance gains. No paid calls were executed. Real token requirements (including possible reasoning tokens) and Groq's actual quota must be evaluated in the user's local run. Smaller batches can increase planned requests; reduced wasted retries may compensate, but there is no guaranteed speedup.

Run recovery-only on the 28 missing selected functions as the first real test. Record new valid summaries, still missing, actual requests, length-finish responses, recovered records, elapsed time and tokens. Do not compare the recovery-only time directly with the 18-minute end-to-end baseline. For an end-to-end comparison, repeat a fresh full selective analysis on the identical source snapshot, with matching provider/model and run settings; only the summarizer policy should differ. Report valid/100, token usage, elapsed time and warning status. A reasonable initial goal is 100/100 valid; less than 100 is a partial result, not a success claim.

Remaining work: hierarchical component grouping for large repositories, broader pattern context selection, Git loader failure cleanup, independent semantic validation, persistent verified summary caching and security/privacy assessment. These are not implemented in this update.

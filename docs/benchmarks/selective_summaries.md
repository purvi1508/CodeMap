# Selective LLM summarization benchmark

## Measured: saved static-fact replay

The selector was run against archived Python evidence from the earlier offline repository benchmark. No new remote checkout, execution of target code or provider requests were involved. Archived facts lacked complexity and decorator metadata; live selection can use those signals when present.

| Repository | Pinned revision | Functions | Cap 100 selected | Omitted | Reduction | Package groups covered |
|---|---|---:|---:|---:|---:|---:|
| Healthchecks | 5be35706cf0a054fab1aff4d52ec3aa1e9a97ebc | 782 | 100 | 682 | 87.21% | 8/8 |
| Full Stack FastAPI Template | 7578e890e346fad139e34ce8900fd6b72ef7ccb1 | 71 | 71 | 0 | 0% | 5/5 |

Healthchecks focus hc/api/views.py::ping was first for every cap. All 782 and 71 IDs matched normalized symbols. Replays at 25, 50, 100, 200 and 0 asserted uniqueness, expected counts, deterministic results on shuffled inputs, and unchanged saved code-model hashes. Raw files: [Healthchecks](healthchecks_selection.json), [FastAPI](fastapi_selection.json). JSON timing measures only ranking computation, not full-pipeline latency.

| Healthchecks cap | Selected | Omitted | Packages covered |
|---:|---:|---:|---:|
| 25 | 25 | 757 | 7/8 |
| 50 | 50 | 732 | 8/8 |
| 100 | 100 | 682 | 8/8 |
| 200 | 200 | 582 | 8/8 |
| 0 (exhaustive) | 782 | 0 | 8/8 |

Replay after an offline Python run:

```bash
python scripts/benchmark_selection.py runs/healthchecks-selection-preview \
  --focus hc/api/views.py::ping \
  --output runs/healthchecks-selection-preview/selection_replay.json
```

## Next: controlled live benchmark (not executed in this update)

### Corpus and comparisons

Use pinned commits and the same checked-out source across all conditions.

- Healthchecks: larger Django service with HTTP handlers, persistence and notifications.
- Full Stack FastAPI Template: Python backend, API, DB and deployment; Python route for comparable summary tests.
- Video Keyframe Detector: small CLI; all functions should fit the cap.
- Add two independently reviewed larger Python repositories (e.g. a task queue and integration-heavy service) and ambiguous dynamic-dispatch fixtures. Freeze weights on a development set, evaluate held-out repos.
- Unified multilingual mode is an offline regression control; it must never issue summary requests.

Compare limit 0 (exhaustive), caps 25/50/100/200, seeded random selection and longest-functions-first at the same cap. Ablations: remove graph signals, focus boost, entry signals and package diversity one at a time. The provided replay script implements the heuristic cap sweep; random, length and ablation baselines require an experiment adapter feeding their IDs into the same summary stage. They are not measured yet.

Use the same model, temperature, provider account, input/output limits, worker count, rate budget, parser, render settings and machine. Do not run independent benchmarks concurrently against the same quota. Separate cold runs from checkpoint resumes. Save model settings without credentials. Begin with three independent cold repetitions per condition; report median and range, and use at least 20 observations before estimating p95. Randomize condition order and record quota changes, 429s and retries. Measure actual provider usage and applicable rates on the run date.

```bash
git clone https://github.com/healthchecks/healthchecks /tmp/codemap-healthchecks-bench
git -C /tmp/codemap-healthchecks-bench checkout 5be35706cf0a054fab1aff4d52ec3aa1e9a97ebc
BENCH="runs/selective-bench-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BENCH"

# Free offline control
python setup.py /tmp/codemap-healthchecks-bench \
  --engine langgraph --architecture-mode python --focus hc/api/views.py::ping \
  --summary-limit 100 --offline --skip-structural-render --output-dir "$BENCH/offline"

# Consumes provider quota/cost. Start small; check usage before 200 or 0.
for CAP in 25 100; do
  python setup.py /tmp/codemap-healthchecks-bench \
    --engine langgraph --architecture-mode python --focus hc/api/views.py::ping \
    --summary-limit "$CAP" --batch-size 100 --checkpoint \
    --skip-structural-render --output-dir "$BENCH/cap-$CAP"
done
```

Use fresh directories for repetitions. All prior outputs remain untouched.

### Metrics

| Dimension | Metric | Measurement method |
|---|---|---|
| Selection quality | Recall@K, Precision@K, nDCG@K | Independently annotate critical functions from source, routes, operation traces and deployment docs; use graded relevance (0–3) for nDCG. |
| Evidence preservation | Identical inventory and edge sets | Compare normalized graph facts/fingerprints and full static graph pages across caps. |
| Focus | Explicit focus selected | Fraction of valid focus requests pinned. |
| Diversity | Package and manually labelled component coverage | Selected/total relevant groups, not just broad directory count. |
| Summary completeness | valid/expected | Exclude intentionally not-selected functions from denominator; report oversized, invalid and failed. |
| Semantic fidelity | Supported claims / audited claims | Blind source review of node descriptions, responsibilities, inputs/outputs and call/data-flow claims. |
| Diagram quality | Accuracy, readability and coverage | Review same focal workflow and architecture views; count false/missing components and edges; inspect PNG/SVG and quality errors. |
| Performance | End-to-end and per-stage wall time | pipeline_report.json and stage trace; median, range and p95 with adequate samples. |
| Provider workload | Attempted calls, retries, reported tokens | usage_report.json; distinguish API success from valid summary success. |
| Cost | Actual billed cost per repo and per valid summary | Provider usage/billing and applicable rate card; unknown usage reported separately. |
| Reliability | Completion status, truncation and recovery rates | Test offline, quota failures and interrupted checkpoint resume separately. |

Gold labels should include external handlers, orchestration, persistence/transactions, integrations, security-sensitive logic and business transformations, not every helper. Have two reviewers independently label a sample, resolve disagreements, and report agreement. Use gain 2^relevance − 1 with logarithmic rank discount for nDCG; do not use selector scores as relevance labels.

### Proposed acceptance criteria (targets, not achieved claims)

- Cap respected, IDs unique, valid focus pinned, zero unauthorized provider calls in offline/unified mode.
- No indexed source facts removed by selection, no new quality-gate errors, partial summary recovery tested.
- On large repos, target ≥50% reduction in **measured summary-stage** tokens or wall time relative to exhaustive with identical provider constraints.
- Target critical-function Recall@100 ≥0.90 across held-out repositories where ≤100 functions are critical. Report cases where the cap makes that target impossible.
- Target supported-claim rate within five percentage points of exhaustive mode, with independently reviewed diagram quality not materially worse. Report per-repository failures.
- Do not claim commercial/production readiness until real-provider behavior, independent semantic quality, authorization/privacy, security, recovery and ongoing operational support are assessed.

### Later research benchmarks

PyCG-style call-graph microbenchmarks should measure precision, recall and F1 on canonical caller/callee edge sets, stratified by dynamic language features. For SemArc, first verify the released data, license, ground-truth labels and official evaluation protocol; use its official split and metrics for the component/subsystem recovery task if supported. These are different tasks from top-K summary selection. Do not compare summary token reduction with call-graph or architecture recovery scores.

## Regression scope

See [focused test log](selective-summary-tests.log) and [reconstructed repository regression log](selective-regression.log). The regression suite combined the earlier CodeMap checkout and latest available stage files, with provider functions blocked using a test-only shim. The actual Mac working tree, latest live summarizer, credentials and current quota were unavailable. The existing token-aware/parallel summarizer and rate limiter are unchanged; the paid path was tested with a fake summarizer, including saved-partial-batch failure. Static replay and mocked calls do not establish semantic quality or commercial readiness.

# Testing and benchmark notes

## Latest results (31 December 2026)

See the [full online RLM case study](benchmarks/rlm-online-2026-12-31.md) and [three Q&A reports with source review](benchmarks/rlm-online-2026-12-31/qa-review.md). The original results below are retained as a historical experiment, not the latest measurement.

## Earlier recorded RLM demonstration

These measurements come from the uploaded laptop run. The original baseline reported a **partial** pipeline with exit code 1 even though all 14 stages completed and the quality gate passed. One summary was too large for the configured token budget. Do not interpret this as a clean end-to-end success.

| Baseline metric | Value |
| --- | ---: |
| Files parsed by language inventory | 112 / 112 (41 Python, 1 JavaScript, 70 TypeScript) |
| Python functions selected / valid | 100 / 99 |
| Oversized functions | 1 |
| Summary requests (including recovery) | 27 |
| All baseline attempted / successful provider requests | 35 / 35 |
| Reported input / output tokens | 77,101 / 37,451 |
| Reported total tokens | 114,552 |
| Baseline elapsed seconds | 1,579.15 |
| Function-summary stage seconds | 1,265.548 |
| Core diagram quality checks | 9 / 9 |
| Verified core PNGs / hierarchy PNGs | 5 / 11 |

The recorded baseline quality report has zero errors and warnings; the separate pipeline report retains warnings for mixed-language scope, summary coverage and component grouping fallback. The architecture route was Python, not unified. The five main diagrams do not include deployment because no supported deployment was established.

The separate V2.15 intelligence pipeline completed all ten stages with warnings. Its recorded stage durations sum to 550.444 seconds (not an independent end-to-end wall-clock measurement). The semantic stage took 493.103 seconds; nine requests were attempted, eight sections citation-validated and one fell back to deterministic content. Its 19,351 estimated prompt tokens are **local estimates**, not provider-reported billed usage; do not add them to the baseline tokens as a total measured cost. The scoped Q&A made one request (2,267 estimated input tokens). Path and impact views made zero provider requests.

| Structural intelligence metric | Value |
| --- | ---: |
| Lexical call observations | 3,178 |
| Original resolved internal candidates | 423 |
| Additional resolved candidates | 71 |
| Combined resolved candidates | 494 |
| Remaining unresolved/other calls | 2,684 |
| Knowledge graph nodes / edges | 4,109 / 4,917 |
| Expanded operations / unique functions | 6 / 90 |
| Modeled data dependencies | 6,133 |
| State/effect observations | 201 |
| Retained call / data / effect witnesses | 28 / 48 / 25 |
| Local CFG nodes represented in path view | 869 |

Sources: [pipeline report](examples/rlm/reports/pipeline_report.json), [usage report](examples/rlm/reports/usage_report.json), [summary diagnostics](examples/rlm/reports/function_summary_diagnostics.json), [intelligence stage summary](examples/rlm/reports/intelligence_stage_summary.json), [semantic quality](examples/rlm/reports/semantic_quality.json), [explorer quality](examples/rlm/reports/explorer_quality.json), [resolution quality](examples/rlm/reports/resolution_quality.json), [path quality](examples/rlm/reports/path_quality.json).

The archive was checked against its recorded diagram and intelligence file hashes. No source checkout or provider execution was independently reproduced during documentation preparation. The source fingerprint is recorded, but the Git commit field is null. Provider/model identity is not established by the saved usage report. Record the exact Git revision, CodeMap revision, Python version and provider/model on the next run. Full unit-suite output was not supplied with this demo.

## Test locally

```bash
python -m unittest discover -s tests -v
```

Record the number of tests, failures, skips and execution time for the particular CodeMap commit you intend to release. The V2.18 update previously passed 59 targeted/regression tests in its assembled test harness; that is not a newly measured full-suite count.

## A reproducible evaluation plan

A repository smoke test and an accuracy benchmark answer different questions. For smoke testing, use pinned small, medium and large repositories with different frameworks/languages and record parse coverage, completed stages, peak memory, elapsed time, rendered-view integrity and warnings. Compare offline and live runs; report summary selection coverage, attempted/failed requests and provider-reported tokens separately. Repeat warm/cold cache runs with the same scope and model, then test an unrelated change versus a dependency change. Measure whole-run time and cache-stage time separately.

For research evaluation:

| Benchmark direction | What to measure |
| --- | --- |
| PyCG Python call-graph cases | Exact normalized caller/callee precision, recall and F1 against the supplied expected edges; report unresolved separately |
| SemArc architecture recovery | Evaluate component assignments against a chosen reference partition with appropriate clustering and relationship metrics; document mapping and ambiguous modules |
| Data-flow fixtures | Parameter/return edge precision and recall, source anchors, matched-witness continuity and unsupported dynamic/async cases |
| Repository Q&A | Human or independently adjudicated claim support, citation correctness, answer completeness and appropriate abstention |
| Efficiency | Wall-clock time, peak memory, request counts, token usage and cache-hit rates |

These are planned evaluations, not completed competitive results. Pin benchmark datasets and licenses before use, define normalization rules in advance, keep tuning and held-out cases separate, and publish exact commands and failure cases. Do not use quality-gate pass rates as a substitute for accuracy.


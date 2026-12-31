# RLM online case study — 31 December 2026

This is a measured CodeMap run and subsequent online guide generation against the public Recursive Language Models (RLM) repository. It is a **case study, not an accuracy benchmark or a controlled comparison with competing tools**.

The original runner gallery identifies Groq / `openai/gpt-oss-120b` and RLM revision `4073348b1cdaf115f76f70b30d49752de3c31277`. The saved evidence snapshot has a null Git commit field, but records ingestion digest `8c776066661a4a47e7f474ba31c3efdc7fc74e75f91dd037ae0aed7ae219fcf7`. The precise CodeMap revision and guide provider/model are not independently established by these reports. The run was not repeated during documentation preparation.

## Baseline configuration and measured results

The baseline used LangGraph's Python deep-analysis route, a focus on `src/rlm/core.py::RLM.acomplete`, 323 selected functions, a checkpoint-enabled new run, and structural PNG rendering disabled. Other detected languages were parsed, but the deep architecture covers Python only.

| Measure | Recorded value |
| --- | ---: |
| Parsed source files | 112/112 (41 Python, 1 JS, 70 TS) |
| Python modules / classes / functions | 41 / 41 / 323 |
| Valid summaries | 322/323 (99.69%) |
| Oversized / missing summaries | 1 / 1 |
| Summary planned requests / actual attempts | 45 / 67 |
| Recovery requests / split events | 22 / 10 |
| Reported incomplete responses / length finishes | 12 / 12 |
| Reused summaries | 0 |
| Source lexical calls / resolved internal / other or unresolved | 3,178 / 423 / 2,755 |
| Legacy structural call relationships retained | 2,140/2,140, 64 pages |
| Core architecture PNGs / hierarchy PNGs | 10 / 24 |
| Baseline stages completed | 14/14 |
| Total elapsed / summary stage | 3,743.53 s / 3,252.075 s |
| Baseline request attempts / successes / failures | 81 / 75 / 6 |
| Baseline input / output / total reported tokens | 141,569 / 91,737 / 233,306 |
| Baseline quality | Passed, 9/9 checks |
| Overall status | **Partial; exit code 1** |

One function remained without a valid summary: `benchmarks/deep_document_validation.py::build_tasks@63`. The diagnostics report one oversized function under the configured 4,500-token input budget. Component grouping also used deterministic fallback, as the pipeline report records. The structural relationship count is a legacy deduplicated graph count, not the lexical call-site count or ground-truth resolution recall.

## Online guide (separate replay)

The guide replay reused the baseline evidence and summaries, recomputed deterministic package/component views, and made its own bounded explanation requests. It did not re-summarize the repository. The detailed view has 39 component nodes in the replay rather than the 36 in the original baseline. Both sets of views remain distinct artifacts.

| Measure | Recorded value |
| --- | ---: |
| Verified guide PNGs | 10 |
| Explanation batches planned | 6 |
| Accepted explanation sections | 11/11 (overview + ten views) |
| Request attempts / successes / failures | 7 / 6 / 1 |
| Input / output / total reported tokens | 6,513 / 6,762 / 13,275 |
| Guide quality | Passed, 9/9 checks |
| Guide issues recorded | 0 |
| Guide elapsed time | Not recorded in supplied report |

The guide reported all sections accepted after seven attempts. Acceptance checks validate structure and referenced node membership, not truth of AI prose. The first baseline archive did not contain standalone Q&A results. A subsequent upload supplied three separate scoped Q&A reports from the same explorer digest; see the next section.

## Separate online repository Q&A

After building the deep intelligence explorer, three independent online questions were asked. All three saved reports passed citation validation; each used one attempted provider request. They contain 9 claims and 5,708 estimated input tokens in total. The reports expose a genuine gap: none retained a complete root-input-to-return witness. A source review identified inaccurate attribution and depth-control statements despite passing citation checks.

See the [Q&A results, original HTML/JSON and source corrections](rlm-online-2026-12-31/qa-review.md). These Q&A attempts and estimated tokens are separate from the provider-reported baseline and online guide accounting.

## Artifact verification and limits

During documentation preparation, file contents from the submitted archive were compared with the saved SHA-256 hashes and byte sizes: all 33 baseline, 33 guide and 75 hierarchy verified-artifact records matched. The ten PNGs in the README are the original guide images. Interface screenshots were captured from the supplied HTML, without any new LLM requests. These checks establish archive/report consistency, not correctness of runtime behavior, graph completeness, model attribution, natural-language claims, or the target program's answers. The source commit was runner-reported; the null commit field in the evidence remains explicit.

The original baseline, guide and selected Q&A reports are available below. Baseline token accounting and guide token accounting refer to separate processes, not a single provider billing invoice. Provider costs were not measured. This run does not replace the older offline integration benchmarks or their test logs.

- [Machine-readable summary and report hashes](rlm-online-2026-12-31.json)
- [Baseline pipeline report](rlm-online-2026-12-31/baseline-pipeline.json)
- [Baseline usage report](rlm-online-2026-12-31/baseline-usage.json)
- [Function summary diagnostics](rlm-online-2026-12-31/summary-diagnostics.json)
- [Baseline quality](rlm-online-2026-12-31/baseline-quality.json)
- [Online explanation report](rlm-online-2026-12-31/guide-explanations.json)
- [Guide quality](rlm-online-2026-12-31/guide-quality.json)
- [Hierarchy quality](rlm-online-2026-12-31/hierarchy-quality.json)

Reproduce the baseline and guide using [README Steps 5–6](../../README.md#5-reproduce-the-rlm-example-with-ai-enabled). See [limitations](../limitations.md) and [run storage](../run-storage.md) before publishing new results.

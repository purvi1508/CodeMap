# Repository Q&A: saved results and evidence review

Three independent questions were submitted to the scoped repository Q&A command after the separate deep intelligence explorer was built against the RLM run. The three reports all refer to the same explorer SHA-256 `c3f24a963b7844c8d10773a1457422635d7201c3523e703d12d71292f59edec7` and selected operation `src/rlm/core.py::RLM.acomplete@179`. The explorer artifact itself was not included in the uploaded Q&A ZIP; this review does not independently reconstruct retrieval from that explorer.

| Question | Evidence records | Claims | Model attempts | Estimated input tokens | Saved quality |
| --- | ---: | ---: | ---: | ---: | --- |
| [Execution](qa/execution/answer.json) | 14 | 4 | 1 | 2,248 | Passed |
| [Recursion](qa/recursion/answer.json) | 4 | 2 | 1 | 1,217 | Passed |
| [Data flow](qa/dataflow/answer.json) | 14 | 3 | 1 | 2,243 | Passed |
| **Total** | 32 | 9 | 3 | 5,708 | 3/3 citation-validated |

The count of 32 evidence records is a per-report sum; records can overlap. The 5,708 tokens are local input estimates, not billed usage. Output tokens, provider-reported usage and Q&A elapsed time were not recorded in these files. Each canonical report digest matches its corresponding saved quality record; every cited evidence ID belongs to both the report's evidence map and selected context. The three quality records do not claim semantic or runtime verification.

## Selected execution answer

The report finds static call paths from the public completion interface through run-state creation and model-call helpers, as well as local data witnesses for the query and context. It correctly acknowledges that no complete root-parameter-to-return witness was retained within the configured bounds.

**Interpretation correction:** the referenced path through `_completion_kwargs` identifies provider argument preparation. It does not by itself establish provider invocation. The matched source file shows `_run_model_call` delegates to `_request_completion`, which selects the supplied completion handler or LiteLLM at [core.py:720–730](https://github.com/grishahq/recursive-llm/blob/4073348b1cdaf115f76f70b30d49752de3c31277/src/rlm/core.py#L720-L730) and [core.py:802–824](https://github.com/grishahq/recursive-llm/blob/4073348b1cdaf115f76f70b30d49752de3c31277/src/rlm/core.py#L802-L824).

[Original execution answer (HTML)](qa/execution/answer.html) · [JSON](qa/execution/answer.json) · [Quality](qa/execution/quality.json)

## Recursion answer: an important retrieval gap

The answer identifies model-call helpers and budget-related paths but conflates total resource budgets with recursion depth. The cited graph paths cannot establish creation of a child instance. The explicit depth boundary is in [`_make_rlm_query` at core.py:1094–1145](https://github.com/grishahq/recursive-llm/blob/4073348b1cdaf115f76f70b30d49752de3c31277/src/rlm/core.py#L1094-L1145): at the boundary it invokes a leaf model; otherwise it can create a child RLM and call its completion method. The budget controls resource limits separately. See also the guide's callback diagram.

[Original recursion answer (HTML)](qa/recursion/answer.html) · [JSON](qa/recursion/answer.json) · [Quality](qa/recursion/quality.json)

## Data-flow answer: a direction/attribution error

The report properly notes a missing complete root-input-to-return witness. However, its second claim incorrectly describes `_content_data` as a way of forwarding query/context to `_run_result`, and implies that `sources.manifest()` receives run_state as an argument. The source shows the opposite attribution: `_run_result` is invoked directly by `acomplete_result`, and within `_run_result`, the result of `_content_data` is assigned to `start_data` for event recording. `run_state.sources.manifest()` produces a value supplied as the `sources` argument to a recorded event. See [core.py:179–189](https://github.com/grishahq/recursive-llm/blob/4073348b1cdaf115f76f70b30d49752de3c31277/src/rlm/core.py#L179-L189) and [core.py:261–273](https://github.com/grishahq/recursive-llm/blob/4073348b1cdaf115f76f70b30d49752de3c31277/src/rlm/core.py#L261-L273).

[Original data-flow answer (HTML)](qa/dataflow/answer.html) · [JSON](qa/dataflow/answer.json) · [Quality](qa/dataflow/quality.json)

## Verification scope

The local source copies of `src/rlm/core.py`, `src/rlm/budget.py` and `src/rlm/errors.py` matched the SHA-256 fingerprints in the submitted baseline code model. The specific source checks above are documentation corrections, not new generated Q&A results or a complete accuracy assessment. The screenshots are unedited captures of the original reports. No provider calls were made during documentation preparation.

These errors are valuable evidence for improving retrieval and semantic checking. Citation membership alone does not establish entailment. The original reports remain available so readers can inspect the actual claims and supporting records, rather than conflating human corrections with model output.

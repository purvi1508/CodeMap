# CodeMap V2.10.1 — operation-scoped repository Q&A

## Why
A query about the evaluation operation must identify the intended entry or expanded operation. A local condition containing the word "operation" is not a valid substitute. Effect counts and call reachability cannot establish data propagation.

## Design
- Reuse the existing verified V2.9 explorer model. No target code execution or re-ingestion.
- Explicit `--operation path/to/file.py::function` (or exact indexed function ID/key) selects one expanded journey. A unique qualified root mentioned in a question also resolves scope. A unique root label or the sole expanded operation can be selected for a journey question. Otherwise the answer is `clarification_required`, with available roots and no LLM request.
- For scoped data questions, rank the operation root, its data coverage, bounded typed data witnesses (root-parameter-to-return first), then cross-function argument and return bindings from call links in the same journey. Static call paths are separate context. Do not use anonymous effect totals as data flow evidence.
- Show explicitly whether a root-parameter-to-return witness was retained. An absent witness means a modeling gap, not proof of absence of runtime flow. An operation may have no parameters or return value; side effects and opaque inputs are distinct endpoints.
- Check required scope/coverage facts fit the prompt budget. The provider answer must cite at least one data witness, binding or gap for scoped data questions. Citation kind/membership checks do not establish entailment.
- Non-journey questions retain lexical retrieval and bounded graph expansion. A scoped effect-only question retrieves local effects rather than unrelated global counts. Use separate data and effect questions where useful.

## Run
From the CodeMap project root, with the V2.9 explorer already built and verified:
```bash
python -m src.ai.repository_qa ask \
  --explorer-dir "$EXPLORER" \
  --question "How does data travel through the evaluation operation?" \
  --output-dir "runs/qa-clarification-$(date +%Y%m%d_%H%M%S)"

export QA_SCOPE="runs/qa-evaluation-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.repository_qa ask \
  --explorer-dir "$EXPLORER" \
  --operation 'run.py::main' \
  --question "How does data travel through the evaluation suite, and what outputs are supported by the modeled dependencies?" \
  --live --max-facts 14 --max-input-tokens 4500 --max-output-tokens 1800 \
  --output-dir "$QA_SCOPE"
python -m src.ai.repository_qa verify --explorer-dir "$EXPLORER" --output-dir "$QA_SCOPE"
open "$QA_SCOPE/answer.html"
```
Use the exact root shown in clarification results if different. Omit `--live` for offline inspection; live mode uses configured credentials and sends bounded source-derived facts. Chat supports a fixed `--operation` for independent questions.

## Tests and compatibility
The assembled V2.1–V2.10.1 test set was run with 114 passing tests (104 prior + 10 new, synthetic fixtures, mocked provider). No live AndroidWorld run or network request was made. The test is not a benchmark of semantic answer correctness.
This patch replaces only repository_qa.py and adds one regression test and this document. Keep existing dependencies and tests. Old V2.10 answer artifacts have a different schema; retain them for historical inspection and use the original version for old verification. Existing V2.9 explorer artifacts are unchanged. Fresh output directories are required.

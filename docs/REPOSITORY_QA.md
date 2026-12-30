# CodeMap V2.10 — Evidence-grounded repository Q&A

Ask questions of a previously generated V2.9 explorer without re-cloning source, re-running analysis, or summarizing the entire project.

## Design

```mermaid
flowchart TD
    E[Verified V2.9 explorer model] --> I[Typed evidence index]
    Q[Question] --> R[Lexical ranking and question topics]
    I --> R
    R --> G[Bounded graph-neighbor expansion]
    G --> P[Ranked facts with source coordinates]
    Q --> T[Optional explicit from/to function selectors]
    T --> U[Directed bounded static call search]
    I --> U
    U --> P
    P --> B[Token-budgeted prompt selection]
    B --> O{Live requested and evidence fits?}
    O -->|No| F[Local evidence report]
    O -->|Yes| L[Single bounded provider invocation]
    L --> C{Schema and citation membership valid?}
    C -->|No| F
    C -->|Yes| A[Citation-linked interpretation]
    F --> V[Deterministic retrieval verification]
    A --> V
```

Retrieval combines BM25-style lexical relevance, exact symbol mentions, question-topic heuristics, evidence-type diversity and one-hop adjacency around bounded graph seeds. Explicit path queries use directed BFS over CALLS_STATIC edges (default 8 hops, at most 2,000 visited functions). They do not use unresolved calls as inferred edges. Natural-language questions return ranked candidates; they are not a complete logical query language.

The evidence index draws from graph nodes/edges, component relationships, local/interprocedural data dependencies, operation witnesses, side effects, infrastructure declarations, environment access observations, and selected deterministic V2.8 facts. It deliberately excludes prior LLM claims and redacted source-code excerpts from Q&A prompts. Source coordinates and model IDs are kept in the local report.

## Run

Prerequisite: complete the prior V2.9 build and verify with the exact original checkout. This stage accepts the saved explorer directory and checks its digest, quality and typed links; it does not re-ingest the source or prove the authenticity of jointly modified artifacts.

### Offline (default, zero provider requests)

```bash
export QA="runs/android-world-qa-offline-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.repository_qa ask \
  --explorer-dir "$EXPLORER" \
  --question "How does this application work?" \
  --output-dir "$QA"
open "$QA/answer.html"
```

### Live (opt in, maximum one application-level provider invocation per question)

```bash
export QA_LIVE="runs/android-world-qa-live-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.repository_qa ask \
  --explorer-dir "$EXPLORER" \
  --question "How does data travel through the evaluation operation?" \
  --live --max-facts 14 \
  --max-input-tokens 4500 --max-output-tokens 1800 \
  --output-dir "$QA_LIVE"
open "$QA_LIVE/answer.html"
```

The existing .env, provider client and shared rate limiter are reused. Requested caps must fit its configured input/output/TPM limits. The local token counter is an estimate, not provider-reported usage. The provider SDK may retry internally according to its own configuration. A malformed/truncated response, invalid citations, insufficient context or provider errors yield local evidence instead of inventing a response.

### Directed call path

```bash
export QA_PATH="runs/android-world-qa-path-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.repository_qa ask \
  --explorer-dir "$EXPLORER" \
  --question "What is the static call path from main to suite execution?" \
  --from-symbol 'run.py::main' \
  --to-symbol 'android_world/suite_utils.py::_run_task_suite' \
  --max-hops 8 \
  --output-dir "$QA_PATH"
open "$QA_PATH/answer.html"
```

Use unambiguous qualified names or the exact graph function ID/key from your explorer. If the checkout differs, adjust function selectors. No path found within bounds is not proof that dynamic execution cannot connect the functions.

### Interactive terminal Q&A

```bash
export CHAT="runs/android-world-chat-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.repository_qa chat --explorer-dir "$EXPLORER" --output-dir "$CHAT"
```

Type `/exit` to stop. Add `--live` to opt in to one provider invocation per submitted question when evidence fits. Each question is independent, not a conversational memory system. Numbered folders contain each answer. This does not modify the V2.9 HTML or launch a web server.

### Verify an answer

```bash
python -m src.ai.repository_qa verify --explorer-dir "$EXPLORER" --output-dir "$QA_LIVE"
```

The verify command reconstructs retrieval, prompt selection and the HTML artifact; validates citations against selected context; and checks request counts. It does not invoke a provider. Each question folder contains:

- `answer.json`: ranked evidence, stable IDs, source ranges, optional claims, retrieval settings and prompt hash.
- `answer.html`: portable, self-contained answer/evidence page with clickable claim citations.
- `quality.json`: status, counts, digest and checks.

`insufficient_evidence` is a valid abstention; a passed quality status is not proof of correctness. Evidence scores are rankings, not calibrated probabilities.

## Suggested AndroidWorld evaluation questions

| Question | Expected evidence type |
|---|---|
| What does this application do? | System classification, logical components, operations |
| Who calls run.py::main? | Resolved caller candidates or abstention if unavailable |
| How does data travel through the evaluation operation? | Static dependency witnesses and modeled input/return links |
| Where is the database accessed? | Database/SQLite-related source observations, where available |
| Which components interact with an LLM? | LLM-related import/call observations, where available |
| How is AndroidWorld deployed? | Build/runtime configuration evidence and unestablished deployment gaps |
| What is the Kubernetes production cluster address? | Insufficient evidence unless the saved facts provide it; no fabricated addresses |
| Explicit main → _run_task_suite | Bounded directed static call witness, if present |

Record relevant evidence IDs and manually inspect source lines. Measure retrieval hit@k / recall@k against manually labeled relevant evidence, citation validity, claim entailment by human review, answer abstention on unanswerable questions, provider usage and wall-clock latency. These are proposed measurements, not benchmark results.

## Validation and limitations

17 new tests and 104 combined V2.1–V2.10 tests passed in the staged fixture workspace. Fixtures exercised known directed calls, data/effect witnesses, deployment candidates, citation tampering, absent evidence, token caps, provider failure and output verification. No real LLM request was made here; live invocation used a mock. AndroidWorld must be tested on the user's machine.

This is a static, Python-focused GraphRAG prototype, not a validated commercial code intelligence benchmark. It does not yet use vector embeddings, learned reranking, runtime traces, conversational memory, or a web chat interface. Lexical retrieval can miss paraphrases and produce irrelevant hits. Only citation schema/membership—not semantic correctness—is verified. No target repository code is executed.

Treat artifacts as private. Live mode sends the question and source-derived facts to your configured provider. Source identifiers, API labels and user questions can contain confidential information. Literal masking is limited and does not guarantee redaction. Use offline mode for sensitive repositories unless approved.

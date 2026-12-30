# CodeMap

**Understand an unfamiliar codebase before you change it.**

CodeMap turns a GitHub repository or a local source directory into source-grounded architecture diagrams, function inventories, control-flow walkthroughs and machine-readable reports. Start with a system overview, then follow a specific function or investigate dependencies without reading every file.

Run it offline without an API key, or enrich Python analysis with a configured LLM provider. By default, only **100 prioritized Python functions** receive LLM summaries; static analysis still covers the full indexed codebase.

[Quick start](#quick-start) · [Real repository example](#real-repository-example-healthchecks) · [Languages](#language-support) · [Benchmark results](#repository-testing)

## What you get

- **System context:** entry-point, input/output and integration candidates.
- **Application architecture:** logical source groups, their responsibilities when established, imports and observed calls.
- **Deployment architecture:** Docker/Compose and other supported configuration declarations, not a prediction of live infrastructure.
- **Workflow and data flow:** source-linked control flow and data lineage for a selected Python operation.
- **Technology stack:** technology indicators derived from code and supported configuration.
- **Large codebases:** paginated structural and unified graphs with complete saved page plans.
- **Quality and usage reports:** structural validation, coverage, warnings and reported LLM usage.

Diagrams use readable labels, grouped boundaries, consistent colors, local icons and a legend. Graphviz produces SVG and PNG; text and JSON provide the details behind each node.

## Real repository example: Healthchecks

[Healthchecks](https://github.com/healthchecks/healthchecks) is an open-source Django application for monitoring scheduled jobs. The example below comes from a real checkout, not a mock architecture or a hand-drawn diagram.

![Healthchecks declared Docker deployment: web, PostgreSQL and the Dockerfile](docs/images/healthchecks/deployment_architecture.png)

*The declaration shows a web service, PostgreSQL and the build recipe. The startup-dependency arrow describes Compose configuration, not an observed network request.*

![Healthchecks system context, entry and integration candidates](docs/images/healthchecks/system_context.png)

*Static system context. Candidate labels are intentional: CodeMap does not claim verified external runtime behavior.*

### Explore the generated diagrams

| Diagram | Full-resolution PNG | Scalable SVG |
|---|---|---|
| System context | [PNG](docs/images/healthchecks/system_context.png) | [SVG](docs/images/healthchecks/system_context.svg) |
| Application architecture | [PNG](docs/images/healthchecks/application_architecture.png) | [SVG](docs/images/healthchecks/application_architecture.svg) |
| Declared deployment | [PNG](docs/images/healthchecks/deployment_architecture.png) | [SVG](docs/images/healthchecks/deployment_architecture.svg) |
| Operation data flow | [PNG](docs/images/healthchecks/data_flow.png) | [SVG](docs/images/healthchecks/data_flow.svg) |
| Ping operation workflow | [PNG](docs/images/healthchecks/workflow_detail.png) | [SVG](docs/images/healthchecks/workflow_detail.svg) |
| Technology stack | [PNG](docs/images/healthchecks/technology_stack.png) | [SVG](docs/images/healthchecks/technology_stack.svg) |

Read the [example walkthrough](docs/examples/healthchecks/README.md), [node-by-node explanations](docs/examples/healthchecks/node_explanations.md), [quality report](docs/examples/healthchecks/quality_report.md) and [pipeline report](docs/examples/healthchecks/pipeline_report.json).

A second example covers a mixed-language repository: [Full Stack FastAPI Template deployment](docs/images/fastapi/deployment_architecture.svg), [unified components](docs/images/fastapi/components_0001.svg) and [entry-point candidates](docs/images/fastapi/entry_points_0001.svg).

## Quick start

### 1. Install

Requirements: Python 3.12 or a compatible newer Python, Git and Graphviz (the `dot` executable). Use a Python runtime that understands the syntax of the Python repository you analyze.

```bash
git clone https://github.com/purvi1508/CodeMap.git
cd CodeMap
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install 'langgraph>=1,<2' Pillow PyYAML tiktoken
```

For JavaScript, TypeScript, Java and Go adapters, use the compatible Tree-sitter parser set:

```bash
python -m pip install 'tree-sitter>=0.25,<0.26' \
  'tree-sitter-javascript>=0.25,<0.26' \
  'tree-sitter-typescript>=0.23,<0.24' \
  'tree-sitter-java>=0.23,<0.24' \
  'tree-sitter-go>=0.25,<0.26'
```

On macOS, install Graphviz with `brew install graphviz`. On Debian/Ubuntu, use `sudo apt install graphviz`. Check `dot -V`. Optional Mermaid rendering requires Node.js and `npm install -g @mermaid-js/mermaid-cli`. The verified Graphviz architecture views do not require Mermaid CLI.

### 2. Analyze a GitHub repository without API calls

```bash
python setup.py https://github.com/healthchecks/healthchecks \
  --name Healthchecks \
  --engine langgraph \
  --architecture-mode python \
  --focus hc/api/views.py::ping \
  --offline \
  --output-dir runs/healthchecks
```

For an identical source snapshot, clone the repository, check out the [benchmarked commit](https://github.com/healthchecks/healthchecks/tree/5be35706cf0a054fab1aff4d52ec3aa1e9a97ebc), and pass the local checkout path in place of the URL. Choose a fresh output directory for each run.

### 3. Analyze a mixed-language repository

```bash
python setup.py https://github.com/fastapi/full-stack-fastapi-template \
  --engine langgraph \
  --architecture-mode auto \
  --offline \
  --render-pages-per-kind 1 \
  --output-dir runs/fastapi
```

Use the unified mode to inventory a mixed-language source tree and preserve dependency, call and component graph pages. Increase the number of rendered pages if you need more images. The full saved plans remain available even when only a few pages are rendered.

### 4. Open the results

```bash
open runs/healthchecks/codemap/architecture_rendered
```

On other systems, open that folder in your file manager. Start with `deployment_architecture.svg`, `application_architecture.svg` and `node_explanations.md`. Open `quality_report.md` before interpreting conclusions.

## Optional LLM enrichment

The Python deep-analysis route supports optional function summarization, pattern detection and semantic model labels through the existing provider adapter. Offline mode skips paid calls and keeps deterministic outputs.

Example local `.env` for **Groq** (not xAI Grok):

```dotenv
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
GROQ_API_KEY=your_groq_api_key
```

For **Grok**, use `LLM_PROVIDER=grok`, a model ID actually enabled in your xAI account, and `XAI_API_KEY`. For OpenAI, use `LLM_PROVIDER=openai`, a supported model in your account, and `OPENAI_API_KEY`. Never commit keys or send sensitive source to an unauthorized provider. Model availability, credentials and token limits depend on the provider.

Remove `--offline` on the Python route to enable the configured semantic stages. The repository benchmark documented below was **offline**; it is not a new live-provider compatibility claim.

### Selective LLM context (default: 100 functions)

The full static inventory, function and module call graphs, pattern-analysis input, workflow focus and architecture evidence remain available. The cap applies **only to function summarization**; other LLM stages still have their own token/request budgets and may use additional source evidence.

```bash
# Preview selection: zero provider requests
python setup.py https://github.com/healthchecks/healthchecks \
  --engine langgraph --architecture-mode python \
  --focus hc/api/views.py::ping --summary-limit 100 \
  --offline --output-dir runs/healthchecks-selection-preview

# Enable bounded semantic summaries with a fresh checkpointed run
python setup.py https://github.com/healthchecks/healthchecks \
  --engine langgraph --architecture-mode python \
  --focus hc/api/views.py::ping --summary-limit 100 --batch-size 100 \
  --checkpoint --output-dir runs/healthchecks-selective
```

Use `--summary-limit 25` for a quick analysis or `--summary-limit 0` for exhaustive function summaries. A repo with fewer than the limit selects every available function. The existing token-aware batch planner still determines delivery batches, subject to prompt/output budgets, the `--batch-size` ceiling and provider throttling. Setting batch size to 100 does not force all 100 functions into one request.

#### How functions are prioritized

| Signal | Score or allocation |
|---|---|
| Explicit focus | Always selected; +60 |
| Statically resolved neighbours of focus | +30 at one hop, +15 at two hops |
| Entry-point evidence | +35 for resolved main guard/package script; +18 for entry-point heuristics |
| Distinct incoming/outgoing calls | Up to +20 / +16 |
| Cross-module interactions | Up to +18 |
| Cyclomatic complexity | Up to +18 |
| Lexical I/O and integration hints | Up to +12 |
| Function span | Up to +8 |
| Tests, migrations, generated/vendor paths; tiny dunder methods | −35 and −10 respectively |

After explicit focus and verified entry-point candidates, up to one quarter of the available selection cap is used to represent different package groups. Remaining slots are filled by descending score with a stable canonical-ID tie-break. These are heuristic importance signals, not ground-truth business value or runtime frequency. Unresolved call observations do not contribute to graph-degree scores.

Inspect `codemap/function_selection.json` for every eligible function's identity, score breakdown, selected reason, and coverage. It does not contain raw source bodies. In `pipeline_report.json`, `summary_coverage` distinguishes **selected**, **not_selected**, **expected**, **valid**, **missing** and **not_requested**. Offline previews request zero summaries; intentionally excluded functions are not failures. If a later summary batch raises an error, valid records already saved in the checkpoint file are retained. Stage-level LangGraph resume uses the same configuration and implementation; do not resume an old run across this update.

See the [selective-summary benchmark plan and replay results](docs/benchmarks/selective_summaries.md) for quality, latency and cost measurement.

## Language support

| Language | Parser | Available analysis |
|---|---|---|
| Python | Python AST | Deep evidence, workflow, lineage, deployment and optional LLM enrichment; unified inventory also supported |
| JavaScript | Tree-sitter | Unified static symbols, imports, calls and architecture candidates |
| TypeScript / TSX | Tree-sitter | Unified static analysis |
| Java | Tree-sitter | Unified static analysis |
| Go | Tree-sitter | Unified static analysis |

The unified route records parser coverage, skips unsupported source explicitly, and preserves unresolved observations. It does **not** yet provide the same deep operation-level control/data-flow models for all languages. Dynamic dispatch, dependency injection and external calls may not resolve statically.

## How CodeMap works

```mermaid
flowchart TD
    A[Ingest repository] --> B[Language-aware code inventory]
    B --> C{Analysis route}
    C -->|Python| D[AST and structural diagrams]
    D --> S[Rank and select important functions]
    S --> E[Optional summaries and patterns]
    E --> F[Evidence, system and component models]
    F --> G[Workflow, data lineage and deployment]
    C -->|Unified| H[Imports, calls and architecture candidates]
    H --> I[Paginated view plans]
    G --> I
    I --> J[Graphviz renderer]
    J --> K[Quality gate and usage report]
```

LangGraph orchestrates the stages, with bounded recovery in the Python analysis route. The existing sequential engine remains available. Durable checkpoints currently require the Python LangGraph route and an explicit output directory.

```bash
python setup.py --help
python -m unittest discover -s tests -v
```

### Useful options

| Flag | Purpose |
|---|---|
| `--offline` | Run without LLM calls |
| `--engine langgraph` | Execute the graph workflow; default engine is sequential |
| `--architecture-mode auto\|python\|unified` | Choose automatic, Python-deep or unified analysis |
| `--focus path.py::function` | Select a single focal operation on Python route |
| `--summary-limit 100` | Max Python functions selected for summaries; 0 = all; offline preview only |
| `--batch-size 100` | Upper bound on functions per token-aware request |
| `--include-tests` | Include conventional test files that are normally excluded |
| `--render-pages-per-kind 1` | Render a bounded number of pages for each unified graph/view kind |
| `--checkpoint` / `--resume` | Checkpoint or resume with the same Python LangGraph configuration |
| `--strict` | Fail on quality or pipeline warnings |
| `--output-dir runs/example` | Store each run separately |

## Output structure

```text
runs/healthchecks/
├── codemap/
│   ├── code_model.json
│   ├── function_selection.json
│   ├── function_llm_summaries.json  # when valid LLM results are saved
│   ├── architecture_evidence.json
│   ├── system_profile.json
│   ├── component_model.json
│   ├── workflow_model_offline.json
│   ├── dataflow_model_offline.json
│   ├── deployment_model.json
│   ├── architecture_view_plan.json
│   ├── architecture_rendered/
│   │   ├── application_architecture.png
│   │   ├── application_architecture.svg
│   │   ├── deployment_architecture.svg
│   │   └── node_explanations.md
│   ├── graph_execution.json
│   ├── pipeline_report.json
│   ├── quality_report.md
│   └── usage_report.json
└── diagrams/
    ├── class_0.mmd
    ├── dependency_1.mmd
    ├── call_graph_2.mmd
    └── call_graph_pages/
```

File names and contents vary by route and flags. Unified mode saves `unified_graph.json`, `architecture_intelligence.json` and paginated view plans instead of the Python-specific models.

## Repository testing

The **earlier offline integration benchmark** (before selective summarization) covered five public repositories, all five supported languages and both analysis routes: **7 completed runs, 0 quality-gate errors, 43 verified PNGs and 244 passing regression tests**. “Parsed” excludes explicitly empty source files; warnings are retained.

| Repository | Mode | Parsed / detected source files | Views saved | Verified PNGs | Quality gate |
|---|---|---:|---:|---:|---|
| [Healthchecks](https://github.com/healthchecks/healthchecks/tree/5be35706cf0a054fab1aff4d52ec3aa1e9a97ebc) | python | 415 / 468 | 6 | 6 | passed_with_warnings |
| [Healthchecks](https://github.com/healthchecks/healthchecks/tree/5be35706cf0a054fab1aff4d52ec3aa1e9a97ebc) | unified | 415 / 468 | 273 | 6 | passed_with_warnings |
| [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1) | python | 120 / 125 | 6 | 6 | passed |
| [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1) | unified | 120 / 125 | 86 | 7 | passed_with_warnings |
| [Express](https://github.com/expressjs/express/tree/2b40687138943154feb41dbf378b3c795db54c72) | unified | 53 / 53 | 33 | 7 | passed |
| [Chi](https://github.com/go-chi/chi/tree/7a71d40988a63728d8a700c0667325ed29fd3933) | unified | 55 / 55 | 56 | 7 | passed |
| [Apache Commons CLI](https://github.com/apache/commons-cli/tree/bc5e8591eb97f6ec3234a6b7ac824eab7559d258) | unified | 40 / 40 | 88 | 4 | passed |

Read the [detailed benchmark methodology and limitations](docs/benchmarks/README.md), [machine-readable results](docs/benchmarks/benchmark_results.json) and [unit-test log](docs/benchmarks/unit-tests.log).

Testing used a reconstructed development checkout. Offline provider calls were blocked by a test shim. The checks establish artifact and evidence consistency, not runtime correctness of the analyzed applications. A Python syntax-version mismatch excluded one FastAPI file; some Python files in both apps were empty. Graphviz outputs are validated; visual readability of very large diagrams still benefits from SVG zoom and paging. Conventional test filtering is not exhaustive.

### Selective-summary update

The reconstructed offline/mocked-provider regression suite passed **268 tests**, including 24 new selection, summary-stage and checkpoint tests. See the [regression log](docs/benchmarks/selective-regression.log). This is not a live-provider test.

Replaying the new selector on the saved Healthchecks evidence chose **100/782** functions (87.21% fewer eligible summary records), including the explicit ping focus. The saved FastAPI Python snapshot has 71 functions; all 71 fit the default cap. These tests use existing static facts, not fresh provider responses or runtime traces. Complexity/decorator information was unavailable in these archived facts, so the replay uses the other available signals. See the [new benchmark protocol and raw replay data](docs/benchmarks/selective_summaries.md).

## Roadmap

- [x] Provider abstraction for the Python route (live validation depends on credentials)
- [x] LangGraph orchestration, bounded recovery and Python checkpoints
- [x] Unified static analysis for Python, JavaScript, TypeScript, Java and Go
- [x] Source-linked architecture views, deployment declarations and quality reporting
- [ ] Deeper cross-language call resolution and operation-level lineage
- [ ] Interactive local web explorer
- [x] Configurable and auditable selective function summaries
- [ ] Calibrated live cost and latency estimation; measured semantic quality
- [ ] Marketplace skill packaging

## License

See [LICENSE](LICENSE) for the CodeMap license. Example repositories retain their respective upstream licenses; they are referenced only as analysis targets.

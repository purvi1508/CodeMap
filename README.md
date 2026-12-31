# CodeMap

**Understand an unfamiliar codebase before you change it.**

CodeMap turns a GitHub repository or a local source directory into source-grounded architecture diagrams, function inventories, control-flow walkthroughs and machine-readable reports. Start with a system overview, then follow a specific function or investigate dependencies without reading every file.

Run it offline without an API key, or enrich Python analysis with a configured LLM provider. By default, only **100 prioritized Python functions** receive LLM summaries; static analysis still covers the full indexed codebase.

[Quick start](#quick-start) · [Full online run](#5-reproduce-the-rlm-example-with-ai-enabled) · [RLM walkthrough](#real-repository-example-rlm) · [Output previews](#generated-output-previews) · [Saved analyses](#save-and-reopen-completed-analyses) · [Benchmark results](#repository-testing)

[User guide](docs/user_guide.md) · [Architecture](docs/architecture.md) · [Diagram replay](docs/diagram-replay.md) · [GitHub issues](https://github.com/purvi1508/CodeMap/issues)

## What you get

- **System context:** entry-point, input/output and integration candidates.
- **Application architecture:** logical source groups, their responsibilities when established, imports and observed calls.
- **Deployment architecture:** Docker/Compose and other supported configuration declarations, not a prediction of live infrastructure.
- **Workflow and data flow:** source-linked control flow and data lineage for a selected Python operation.
- **Technology stack:** technology indicators derived from code and supported configuration.
- **Large codebases:** paginated structural and unified graphs with complete saved page plans.
- **Repository reading guide:** explanations of what happens, why it matters and how it connects to source evidence.
- **Function explorer:** inspect a function, follow call relationships and navigate back through the guide.
- **Saved-run replay:** rebuild Python views and reopen the HTML without repeating function summarization.
- **Quality and usage reports:** structural validation, coverage, warnings and reported LLM usage.

Diagrams use readable labels, grouped boundaries, consistent colors, local icons and a legend. Graphviz produces SVG and PNG; text and JSON provide the details behind each node.

## Real repository example: RLM

[Recursive Language Models](https://github.com/grishahq/recursive-llm/tree/4073348b1cdaf115f76f70b30d49752de3c31277) illustrates how CodeMap connects a repository's purpose to its implementation. The pinned Python snapshot has 41 modules and 323 functions; its JavaScript and TypeScript files are recorded separately in Python mode.

The [RLM walkthrough](docs/examples/rlm/focus/README.md) follows a completion request from the public API through its implementation, and explains a possible nested-callback path. Generate the diagrams and interactive guide locally using Steps 5–6 below.

The repository guide combines:

- A conceptual explanation of the problem the repository solves, what each stage does, and why it matters.
- A worked example for the pinned RLM snapshot (other Python projects get a general guide).
- Focused architecture, dependency, call-path, callback, data-flow and technology views when supported by the available evidence.
- A searchable function explorer with source anchors, direct callers and callees, a selected entry-to-function path when one is found, and back/forward navigation.
- Optional AI explanations grounded in saved evidence, with accepted sections, issues and usage recorded separately.

Unlike an isolated prompt about a repository, these views share a static source index, stable function identities and call evidence. You can navigate from a conceptual explanation to the supporting code relationships without asking the model again. This is a traceability advantage, not a claim of superior accuracy without a comparative benchmark.

Full run directories and interactive report bundles are stored separately from Git. A small, curated set of real output images is included for documentation. [Historical benchmark evidence](docs/benchmarking.md) remains available; use the reproducible commands below to create fresh output.

### Generated output previews

These are actual CodeMap outputs from the saved RLM analysis of commit `4073348b`, replayed without new API calls. The guide reuses saved AI summaries, which have not been independently verified. Images are static previews; follow [Steps 5–6](#5-reproduce-the-rlm-example-with-ai-enabled) to generate the interactive version.

#### Repository reading guide

Start with a worked example that explains the purpose of the repository, what each operation does and how it connects to the underlying source.

[![RLM reading guide with a worked example and architecture navigation](docs/previews/rlm/repository-guide.png)](docs/previews/rlm/repository-guide.png)

#### System context

Understand the boundaries of the project, its entry-point candidates, output candidates and observed integration APIs.

[![CodeMap-generated RLM system context diagram](docs/previews/rlm/system_context.png)](docs/previews/rlm/system_context.png)

#### Package responsibilities

See the main responsibilities and the static imports and calls between logical groups.

[![CodeMap-generated RLM package responsibilities diagram](docs/previews/rlm/application_architecture.png)](docs/previews/rlm/application_architecture.png)

#### Function explorer

Inspect one of the indexed symbols, locate its source, read its available summary and follow its call relationships. The Back to guide control returns to the previous walkthrough step.

[![RLM function explorer with source links, purpose, inputs and outputs](docs/previews/rlm/function-explorer.png)](docs/previews/rlm/function-explorer.png)

<details>
<summary>Explore more generated architecture diagrams</summary>

#### Operation call paths

[![Static calls reachable from the selected RLM operation](docs/previews/rlm/operation_calls.png)](docs/previews/rlm/operation_calls.png)

#### Possible callback re-entry

[![Potential nested callback path back into RLM completion](docs/previews/rlm/callback_reentry.png)](docs/previews/rlm/callback_reentry.png)

#### Selected module dependencies

[![Dependencies of the selected RLM module](docs/previews/rlm/focus_modules.png)](docs/previews/rlm/focus_modules.png)

#### Repository component overview

[![Repository-wide component overview](docs/previews/rlm/repository_overview.png)](docs/previews/rlm/repository_overview.png)

#### Detailed component architecture

[![Source-grounded detailed component relationships](docs/previews/rlm/component_detail.png)](docs/previews/rlm/component_detail.png)

#### Data flow

[![Modeled data flow through the selected operation](docs/previews/rlm/data_flow.png)](docs/previews/rlm/data_flow.png)

#### Operation workflow

[![Local operation workflow for the selected RLM function](docs/previews/rlm/workflow_detail.png)](docs/previews/rlm/workflow_detail.png)

#### Technology stack

[![Technologies and libraries observed in RLM source](docs/previews/rlm/technology_stack.png)](docs/previews/rlm/technology_stack.png)

</details>

Click a preview to see the full-resolution PNG. Static calls, dependencies and possible re-entry paths are source observations, not recorded runtime execution. For full diagrams and the interactive explorer, generate your own run.

## Quick start

Follow these steps from a fresh checkout. You can generate architecture diagrams without an API key; live AI explanations are optional.

### 1. Install prerequisites

CodeMap is developed for Python 3.12 on macOS and Linux. Windows has not been validated; WSL2 with Ubuntu is an alternative to try.

| Tool | Why it is needed |
| --- | --- |
| Python 3.12 and pip | Analysis pipeline and local workspace |
| Git | Clone GitHub repositories and compare revisions |
| Graphviz (`dot`) | Render architecture diagrams as PNG and SVG |
| Node.js and npm (optional) | Render structural Mermaid diagrams locally |
| LLM API key (optional) | AI summaries, explanations and generated Q&A |

**macOS (Homebrew):**

```bash
brew install python@3.12 git graphviz
```

**Ubuntu/Debian:**

```bash
sudo apt update
sudo apt install git graphviz python3 python3-venv python3-pip
```

On Linux, check that Python 3.12 is available in your distribution; if not, install Python 3.12 separately before continuing.

### 2. Clone CodeMap and install Python dependencies

```bash
git clone https://github.com/purvi1508/CodeMap.git
cd CodeMap

python3.12 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install 'langgraph>=1,<2' Pillow PyYAML tiktoken
python -m pip check
```

The additional packages are listed explicitly because the existing requirements file may not include every dependency used by the newer intelligence pipeline.

For JavaScript, TypeScript, Java and Go analysis, install the optional language parsers:

```bash
python -m pip install -r requirements-languages.txt
```

For local Mermaid PNG rendering, install Node.js/npm and the Mermaid CLI:

```bash
# macOS: brew install node
# Ubuntu/Debian: sudo apt install nodejs npm
npm install -g @mermaid-js/mermaid-cli
mmdc --version
```

Mermaid is not needed for the Graphviz architecture views when you use `--skip-structural-render`.

Check the basic installation:

```bash
python --version
git --version
dot -V
python setup.py --help
python -m src.intelligence_pipeline --help
python -m codemap_workspace --help
```

Run all subsequent commands from the CodeMap root, with the virtual environment activated. Repeat `source .venv/bin/activate` after opening a new terminal.

### 3. Run your first analysis (no API key)

Try a small public Python repository first:

```bash
python setup.py https://github.com/joelibaceta/video-keyframe-detector \
  --engine langgraph \
  --architecture-mode python \
  --focus keyframeDetection \
  --offline \
  --skip-structural-render \
  --output-dir runs/keyframe-offline
```

CodeMap reads the source; it does not install or execute the target application. Offline mode means **no LLM requests**, not no internet access: cloning a GitHub URL still requires network access. You can also pass a local repository path instead of the URL.

Use a new output directory for each run. If an example directory already exists, choose another name rather than mixing artifacts.

Look in:

- `runs/keyframe-offline/codemap/architecture_rendered/` — PNG and SVG architecture diagrams.
- `runs/keyframe-offline/codemap/quality_report.json` — validation results and warnings.
- `runs/keyframe-offline/codemap/` — evidence, models and analysis reports.
- `runs/keyframe-offline/diagrams/` — structural diagram sources.

### 4. Configure AI explanations (optional)

Create a local configuration file without overwriting an existing one:

```bash
test -f .env || cp .env.example .env
```

Open `.env` in your editor and choose one provider. Use a model available to your own API account.

| Provider | `LLM_PROVIDER` | API key variable | Example model (availability varies) |
| --- | --- | --- | --- |
| Groq | `groq` | `GROQ_API_KEY` | `openai/gpt-oss-120b` |
| OpenAI | `openai` | `OPENAI_API_KEY` | `gpt-5.1` |
| xAI (Grok) | `grok` | `XAI_API_KEY` | An API-accessible Grok model |

For example, the following configuration was used for Groq-based development. Replace the placeholder with your own key and adjust the limits to your account:

```dotenv
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
GROQ_API_KEY=your_api_key_here
# Optional authorized fallback credentials, comma-separated
# GROQ_FALLBACK_KEYS=key2,key3

LLM_MAX_INPUT_TOKENS=4500
LLM_MAX_OUTPUT_TOKENS=2500
LLM_TPM_LIMIT=8000
LLM_SUMMARY_WORKERS=2
LLM_SUMMARY_TOKENS_PER_FUNCTION=160
```

For OpenAI or Grok, change the provider, model and key variable. Remove any unused key values and provider-specific endpoint overrides. The adapter also supports configurable OpenAI-compatible endpoints; consult `.env.example` and `src/ai/llm_client.py`.

Groq fallback credentials are used on rate-limit responses with cooldown tracking. They do not increase a shared organization quota; use only authorized credentials within the provider's limits.

**Do not commit your API keys.** Verify that `.env` is ignored with `git check-ignore .env`. If it is not ignored, add `.env` to your local ignore configuration before continuing. Live analysis can send selected source code or source-derived facts to your configured provider, and can incur API charges. Use offline analysis for sensitive or unapproved repositories.

### 5. Reproduce the RLM example with AI enabled

[Read the RLM walkthrough and callback path](docs/examples/rlm/focus/README.md). The pinned RLM example selects the completion method and indexes 323 Python functions.

**Check the online configuration before starting.** Run from the CodeMap root with the virtual environment activated:

```bash
export CODEMAP_STORE="$HOME/CodeMapData/runs"
export CODEMAP_REUSE_RUN=""
mkdir -p "$CODEMAP_STORE"

python - <<'PYCODE'
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path.cwd() / ".env")

print("Provider:", os.getenv("LLM_PROVIDER"))
print("Model:", os.getenv("LLM_MODEL"))
print("Groq key configured:", bool(os.getenv("GROQ_API_KEY")))
print("Fallback keys:", len([
    k for k in os.getenv("GROQ_FALLBACK_KEYS", "").split(",")
    if k.strip()
]))
print("Reuse directory:", repr(os.getenv("CODEMAP_REUSE_RUN")))
PYCODE
```

For the example Groq configuration in Step 4, expect provider `groq`, model `openai/gpt-oss-120b`, a configured primary key and an empty reuse directory. The check does not display secret values or test provider access. Use an explicit `.env` path: python-dotenv auto-discovery can raise `AssertionError` in a standard-input Python session.

Setting `CODEMAP_REUSE_RUN=""` disables old summary reuse for this shell, including when a previous path remains in `.env`. A stale directory can cause `FileNotFoundError` before any summary batches are sent.

#### Full run using the RLM convenience runner

If you have the updated `run_rlm_live.py` at the CodeMap root (the optional RLM helper), run:

```bash
python -u run_rlm_live.py \
  --summaries 323 \
  --captions 2 \
  --no-open
```

The updated helper uses the pinned source checkout, stores the result under `CODEMAP_STORE`, and enables checkpoints. `--no-open` suppresses the older results gallery from opening automatically. Check the printed `Output:` directory. An older helper that has not been updated may still write to the repository's `runs/` directory and omit checkpoints. If the helper is not present, use the equivalent built-in command below; no helper is required.

#### Equivalent built-in full online run (works without the helper)

Prepare the same pinned source if it is not already downloaded:

```bash
export SRC="$(pwd)/../rlm-4073348b"
export FOCUS='src/rlm/core.py::RLM.acomplete'

if [ ! -d "$SRC" ]; then
  git clone https://github.com/grishahq/recursive-llm.git "$SRC"
  git -C "$SRC" checkout --detach 4073348b1cdaf115f76f70b30d49752de3c31277
fi

git -C "$SRC" rev-parse HEAD
git -C "$SRC" status --short
```

Verify that the revision is `4073348b1cdaf115f76f70b30d49752de3c31277` and the source has not been modified before reproducing the pinned example. For a different local checkout, set `SRC` to its path.

```bash
export RUN="$CODEMAP_STORE/rlm-live-$(date +%Y%m%d-%H%M%S)"
export LLM_DIAGRAM_MAX_CALLS=2

python -u setup.py "$SRC" \
  --engine langgraph \
  --architecture-mode python \
  --name RLM \
  --focus "$FOCUS" \
  --summary-limit 323 \
  --checkpoint \
  --skip-structural-render \
  --output-dir "$RUN"
```

This requests online summaries for the 323 selected Python functions. The built-in default remains 100; use `--summary-limit 0` to select all functions in any repository. An oversized function or provider failure may leave a partial result. Keep the saved run and inspect its diagnostics before deciding whether to retry. Rate-limiter waits are expected; increasing workers does not increase an account's quota. The source revision, model and configured token budget affect results and runtime.

### 6. Generate the repository guide and explore functions

If you used the convenience runner, set `RUN` to the exact directory printed by the runner. To pick the most recent RLM run in the persistent store (only if it is the intended run):

```bash
export RUN="$(ls -td "$CODEMAP_STORE"/rlm-live-* | head -1)"
```

If you used the built-in command, `RUN` is already set. Verify the directory contains the baseline evidence and pipeline report.

```bash
echo "$RUN"
ls "$RUN/codemap/"
export GUIDE="$RUN/guide"

python -m src.replay_diagrams --run-dir "$RUN" --output-dir "$GUIDE" --online
open "$GUIDE/CodeMap_Replay.html"  # macOS; use xdg-open on Linux
```

The guide directory must be new. If recreating a guide, use a different output directory. Remove `--online` to rebuild views without any provider calls. Online guide generation uses a bounded set of evidence-based explanation requests rather than repeating all function summaries. Opening an already generated guide requires no new provider requests.

In the guide, select **Start here**, follow the worked example, click **Inspect** to explore the corresponding function, then use Back to return to the previous step. Static paths are candidates rather than runtime traces. See the [replay guide](docs/diagram-replay.md).

#### Inspect results for documentation

```bash
cat "$RUN/codemap/pipeline_report.json"
cat "$RUN/codemap/function_summary_diagnostics.json"
cat "$RUN/codemap/usage_report.json"
cat "$GUIDE/explanation_report.json"
```

Record the source and CodeMap revisions, provider/model, coverage, request counts, reported tokens, elapsed time and quality-gate status. Keep baseline and guide request accounting separate. A partial run is not an end-to-end success, even if its static validation passes.

### 7. Optional: build deep intelligence and open the interactive workspace

Use the same source checkout and set `SRC` and `FOCUS` as shown in Step 5, even if the convenience runner created the baseline. If you skipped live analysis, prepare the source without running setup.py, then omit `--run-dir "$RUN"` to let the intelligence pipeline create its own offline baseline.

```bash
export INTEL="$CODEMAP_STORE/rlm-intelligence-$(date +%Y%m%d_%H%M%S)"

python -m src.intelligence_pipeline run \
  --source "$SRC" \
  --run-dir "$RUN" \
  --output-dir "$INTEL" \
  --project-name RLM \
  --focus "$FOCUS" \
  --operation-limit 6 \
  --live --max-requests 9 \
  --semantic-cache-dir "$CODEMAP_STORE/semantic-cache"

python -m src.intelligence_pipeline verify --output-dir "$INTEL"
```

For entirely offline deep analysis, remove `--live`, `--max-requests 9` and `--semantic-cache-dir "$CODEMAP_STORE/semantic-cache"`. If reusing a baseline, its source and test-inclusion settings must match the intelligence run. An offline baseline does not need a key; `--live` enriches the semantic stage, not the initial baseline.

Open the saved HTML reports in a browser:

- `$INTEL/explorer/index.html` — architecture explorer.
- `$INTEL/studio/operation_studio.html` — operation journeys, call paths and data dependencies.

Or launch the local workspace:

```bash
python -m codemap_workspace --source-root .. --runs-dir "$CODEMAP_STORE" --port 8765
```

Visit **http://127.0.0.1:8765** and select the intelligence run. Explore the operations, data paths, state effects, architecture comparison and repository intelligence tools. Stop the server with Ctrl+C. Keep it on your local machine; it is not a public multi-user service.

### 8. Analyze other languages

For JavaScript, TypeScript, Java, Go or mixed-language repositories, install the language parsers from Step 2, then run:

```bash
python setup.py https://github.com/expressjs/express \
  --engine langgraph \
  --architecture-mode unified \
  --offline \
  --render-pages-per-kind 2 \
  --output-dir runs/express-static
```

Unified mode generates static source, dependency and call graphs. The deep Python workflow, interprocedural lineage and intelligence tools are not yet available at the same level for other languages.

### 9. Common command options

| Option | Purpose |
| --- | --- |
| `--offline` | Disable provider requests |
| `--engine langgraph` | Use the LangGraph baseline pipeline |
| `--architecture-mode python` | Deep Python-specific baseline |
| `--architecture-mode unified` | Multi-language static baseline |
| `--focus file.py::Class.method` | Select the operation to inspect |
| `--summary-limit 100` | Cap selected functions for summaries; 0 requests all |
| `--include-tests` | Include test files in indexing |
| `--skip-structural-render` | Keep Mermaid sources without optional PNG rendering |
| `--output-dir runs/my-run` | Store artifacts in a fresh run directory |

### 10. Troubleshooting and testing

| Issue | What to check |
| --- | --- |
| `ModuleNotFoundError` | Activate the virtual environment and repeat Step 2 |
| `dot` not found | Install Graphviz and check `dot -V` |
| `mmdc` not found | Install Mermaid CLI or use `--skip-structural-render` |
| API authentication or model error | Verify provider, model access and the corresponding API key |
| `AssertionError` in `load_dotenv()` from stdin | Pass the explicit `.env` path, as in Step 5 |
| `FileNotFoundError` before summary batches start | Check that `CODEMAP_REUSE_RUN` points to existing compatible evidence, or set it to an empty string for a fresh run |
| Rate-limit waits | Check your account limits; more workers do not increase token quota |
| Git clone or DNS failure | Check internet access or use an existing local checkout |
| Output directory not empty | Choose a new run directory |
| Incomplete parsing or warnings | Inspect language coverage and the quality report |

Run the test suite from the repository root:

```bash
python -m unittest discover -s tests -v
```

A passed quality report verifies supported static structures and artifacts, not live execution or the correctness of every AI explanation.

See the [user guide](docs/user_guide.md) for repository Q&A, change impact, path visualization, caching and architecture comparison, the [architecture guide](docs/architecture.md) for internals, and [limitations](docs/limitations.md) before relying on results.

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

## Save and reopen completed analyses

Keep complete runs and their generated HTML outside the Git checkout on a persistent disk. The saved report, evidence, summaries and diagrams are project data; keep them together. Opening saved HTML does not require an LLM. Replaying a Python analysis offline rebuilds views from existing evidence, while online replay makes only the optional guide requests.

See [persistent run storage and deployment boundaries](docs/run-storage.md) for creating runs directly on a persistent volume, recovering existing local outputs, reusing compatible function summaries, and future website deployment. The current local workspace is not a production multi-user service.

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
- [x] Interactive local web explorer and Python reading guide
- [x] Groq fallback credentials and saved Python diagram replay
- [ ] Hosted multi-user analysis jobs, persistent artifact catalog and authenticated result access
- [x] Configurable and auditable selective function summaries
- [ ] Calibrated live cost and latency estimation; measured semantic quality
- [ ] Marketplace skill packaging

## License

See [LICENSE](LICENSE) for the CodeMap license. Example repositories retain their respective upstream licenses; they are referenced only as analysis targets.

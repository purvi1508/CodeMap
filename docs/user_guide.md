# User guide

[Back to README](../README.md)

## Choose a workflow

- **Quick overview:** run `setup.py` in offline mode to get diagrams and a source inventory without LLM requests.
- **Deep Python understanding:** run `src.intelligence_pipeline` against a local checkout. Explore the resulting operation and lineage models.
- **Online analysis:** use your own provider key to summarize selected functions and explain the static evidence. Live mode is optional.
- **Multiple languages:** use the unified route for static graphs. Deep operation analysis is Python-only.

All commands below run from CodeMap's root in its activated Python environment. For the full online RLM reproduction with persistent storage and current Q&A, see [README Steps 5–8](../README.md#5-reproduce-the-rlm-example-with-ai-enabled). Choose fresh output directories for every build. If you already used an example path, append a date or other unique suffix.

## 1. Prepare a checkout

```bash
git clone https://github.com/grishahq/recursive-llm.git ../rlm-example
git -C ../rlm-example checkout --detach 4073348b1cdaf115f76f70b30d49752de3c31277
export SRC="$(cd ../rlm-example && pwd)"
git -C "$SRC" rev-parse HEAD
export FOCUS='src/rlm/core.py::RLM.acomplete'
```

Record the full commit and use a locally available pinned revision for reproducibility. Use an unchanged source checkout during verification. The focus must identify a single existing source function; use `file.py::Class.method` or `file.py::function`. If a newer revision has renamed the function, update the focus. Source analysis does not install or run the target package.

## 2. Build a baseline

```bash
export RUN="runs/rlm-baseline-$(date +%Y%m%d_%H%M%S)"
python setup.py "$SRC" \
  --name RLM --engine langgraph --architecture-mode python \
  --focus "$FOCUS" --summary-limit 100 --offline \
  --skip-structural-render --output-dir "$RUN"
```

Inspect `$RUN/codemap/quality_report.md`, `pipeline_report.json` and `architecture_rendered/`. `--skip-structural-render` skips optional structural Mermaid PNG rendering; the Graphviz architecture views are still rendered. Tests are excluded by default; add `--include-tests` if you want test files indexed.

For live enrichment, use a new `RUN` and remove `--offline`. Configure your provider in `.env` as shown in the README. The selection policy prioritizes structural importance, focus, and coverage; `--summary-limit 100` bounds requested functions, not static indexing. `--batch-size` sets an upper bound; input/output budgets may reduce the batch size. Parallel workers still share the rate limit. A partial status can mean missing summaries with usable structural outputs; inspect the reasons. Do not ignore a failed quality gate.

Other useful options: `--engine sequential`, `--architecture-mode auto`, `--checkpoint` and `--resume` for the supported Python LangGraph baseline, and `--strict` to treat warnings as failure. See `python setup.py --help`.

## 3. Deep intelligence

```bash
export INTEL="runs/rlm-intelligence-$(date +%Y%m%d_%H%M%S)"
python -m src.intelligence_pipeline run \
  --source "$SRC" --run-dir "$RUN" --output-dir "$INTEL" \
  --project-name RLM --focus "$FOCUS" --operation-limit 6
python -m src.intelligence_pipeline verify --output-dir "$INTEL"
```

Omit `--run-dir` to create a new offline baseline inside the intelligence run. Reuse requires exactly the original source and test-inclusion settings. Match `--include-tests` if the baseline includes tests. To enrich semantic explanations, add `--live --max-requests 9 --semantic-cache-dir runs/semantic-cache` to the run command (with a fresh output directory). The optional cache must remain outside the source and run directories.

The pipeline verifies each stage before proceeding. Use `--until journeys` for a partial prefix, and repeat the identical run configuration with `--resume` to continue. Keep the original implementation and source unchanged. Verification checks the completed prefix, not necessarily all ten stages.

Open `$INTEL/explorer/index.html` or `$INTEL/studio/operation_studio.html`. For a separate portable path viewer:

```bash
export PATH_VIEW="runs/rlm-paths-$(date +%Y%m%d_%H%M%S)"
python -m codemap_workspace.path_visualization build \
  --explorer-dir "$INTEL/explorer" --output-dir "$PATH_VIEW"
python -m codemap_workspace.path_visualization verify \
  --explorer-dir "$INTEL/explorer" --output-dir "$PATH_VIEW"
```

Open `$PATH_VIEW/path_explorer.html` in a local browser. Select an expanded operation, inspect a specific call witness, switch to a local control-flow graph, or follow a retained data witness. Unresolved calls are displayed as boundaries.

## 4. Local workspace

```bash
python -m codemap_workspace --source-root .. --runs-dir runs --port 8765
```

Browse to http://127.0.0.1:8765. The workspace discovers completed/partial intelligence manifests directly beneath the configured runs directory. Choose a completed run for all intelligence tools. If a run lives in a nested directory, use the matching runs root or open its HTML reports directly; do not move manifest-backed runs after building. The source root must contain the local source checkout. Keep the server on loopback, and stop it with Ctrl-C when you're done.

## 5. Ask questions and inspect change impact

```bash
export QA="runs/rlm-qa-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.repository_qa ask \
  --explorer-dir "$INTEL/explorer" --operation "$FOCUS" \
  --question "How is the query passed into the completion pipeline?" \
  --output-dir "$QA"
python -m src.ai.repository_qa verify \
  --explorer-dir "$INTEL/explorer" --output-dir "$QA"
```

Offline Q&A retrieves evidence; use `--live --max-facts 14 --max-input-tokens 4500 --max-output-tokens 1800` on a fresh answer directory for a bounded generated answer. For operation-specific data questions, select an actual expanded operation. If clarification is required, choose one of the listed operation keys. Read the references; a citation-validated response is not independently checked for semantic truth.

```bash
export IMPACT="runs/rlm-impact-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.change_impact build \
  --explorer-dir "$INTEL/explorer" --function "$FOCUS" \
  --max-depth 8 --max-nodes 500 --output-dir "$IMPACT"
python -m src.ai.change_impact verify \
  --explorer-dir "$INTEL/explorer" --output-dir "$IMPACT"
```

Choose `--module src/rlm/core.py` instead of `--function` for module-level exposure. Open the generated impact HTML. The report lists static reverse-call and import candidates rather than proven breakages.

## 6. Compare revisions

Use two independently verified intelligence runs for different committed snapshots in the same Git history. Keep both local source checkouts and use identical analysis settings. Both saved explorers must record their actual Git commit; the archived RLM demonstration has a null commit and is not eligible as-is. Use a local Git clone with both commits and check the snapshot fields before proceeding.

```bash
# Set BASE_INTEL and HEAD_INTEL to two verified intelligence run directories.
export CMP="runs/comparison-$(date +%Y%m%d_%H%M%S)"
python -m codemap_workspace.architecture_comparison build \
  --repo "$SRC" --explorer-dir "$BASE_INTEL/explorer" \
  --head-explorer-dir "$HEAD_INTEL/explorer" --output-dir "$CMP"
python -m codemap_workspace.architecture_comparison verify \
  --repo "$SRC" --explorer-dir "$BASE_INTEL/explorer" \
  --head-explorer-dir "$HEAD_INTEL/explorer" --output-dir "$CMP"
```

Open `architecture_comparison.html`. The report records file and AST changes, component overlap, comparable relationship drift, operation exposure and refresh requirements. Optional `--base-summary-run`, `--head-summary-run`, `--scope` compare native summary-cache keys; this does not write cache entries.

## 7. Reuse selected function summaries

This separate stage requires a baseline with a recorded Git commit and exact matching source inventory in the local clone. Set the provider and explicit model in your environment; use a private scope consistent with your provider configuration. Never publish the cache.

```bash
export CACHE="runs/private-summary-cache"
export PREVIEW="runs/summary-preview-$(date +%Y%m%d_%H%M%S)"
python -m src.ai.incremental_summaries build \
  --repo "$SRC" --run-dir "$RUN" --cache-dir "$CACHE" \
  --scope rlm-project-v1 --output-dir "$PREVIEW"
```

This previews existing hits without calling the LLM. Add `--live` with a fresh output directory to populate missing entries. Compare cold/warm reports and use the identical options with `verify` (without `--live`). Cache keys include source and modeled dependency context as well as provider configuration. Cached summaries are independent outputs; they are not automatically injected into the existing architecture models.

## 8. Other programming languages

```bash
python -m pip install -r requirements-languages.txt
python setup.py https://github.com/expressjs/express \
  --engine langgraph --architecture-mode unified --offline \
  --render-pages-per-kind 1 --output-dir runs/express-static
```

The unified pipeline inventories supported source languages, records imports/calls and renders selected pages. All saved page plans can exceed the rendered subset. It does not claim Python-style workflow or data lineage for other languages.


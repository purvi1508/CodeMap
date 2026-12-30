# Comprehensive repository benchmark

## Scope and result

Five real public repositories, seven successful final integration runs, both architecture routes, five languages, 43 verified Graphviz PNGs and 43 portable SVGs. Regression suite: 244 tests passed (31.380 s). The benchmark used a reconstructed development checkout, Python 3.12.16, LangGraph 1.3.6, Tree-sitter 0.25.2 with per-language grammars, and Graphviz. No API key or paid request was used. The latest Mac working tree was not accessible; the offline runtime adapter was a test shim. No target project was installed or executed, and no running deployment or LLM output was verified.

| Repository | Mode | Parsed / detected source files | Views saved | Verified PNGs | Quality gate |
|---|---|---:|---:|---:|---|
| [Healthchecks](https://github.com/healthchecks/healthchecks/tree/5be35706cf0a054fab1aff4d52ec3aa1e9a97ebc) | python | 415 / 468 | 6 | 6 | passed_with_warnings |
| [Healthchecks](https://github.com/healthchecks/healthchecks/tree/5be35706cf0a054fab1aff4d52ec3aa1e9a97ebc) | unified | 415 / 468 | 273 | 6 | passed_with_warnings |
| [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1) | python | 120 / 125 | 6 | 6 | passed |
| [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1) | unified | 120 / 125 | 86 | 7 | passed_with_warnings |
| [Express](https://github.com/expressjs/express/tree/2b40687138943154feb41dbf378b3c795db54c72) | unified | 53 / 53 | 33 | 7 | passed |
| [Chi](https://github.com/go-chi/chi/tree/7a71d40988a63728d8a700c0667325ed29fd3933) | unified | 55 / 55 | 56 | 7 | passed |
| [Apache Commons CLI](https://github.com/apache/commons-cli/tree/bc5e8591eb97f6ec3234a6b7ac824eab7559d258) | unified | 40 / 40 | 88 | 4 | passed |

## Reproduce and inspect

The pinned SHAs above identify the actual tested source snapshots. Clone and check out each revision, then provide its local path to CodeMap. Healthchecks Python mode was also run directly using its GitHub URL. Commands use the latest development CLI, a fresh output folder, and conventional test filtering.

```bash
python setup.py /path/to/healthchecks --name Healthchecks --engine langgraph \
  --architecture-mode python --focus hc/api/views.py::ping --offline \
  --dpi 144 --output-dir runs/healthchecks
python setup.py /path/to/full-stack-fastapi-template --name "Full Stack FastAPI Template" \
  --engine langgraph --architecture-mode python --focus backend/app/api/routes/login.py::login_access_token \
  --offline --dpi 144 --output-dir runs/fastapi-python
python setup.py /path/to/repository --engine langgraph --architecture-mode auto \
  --offline --render-pages-per-kind 1 --output-dir runs/repository-unified
python -m unittest discover -s tests -v
```

For each unified run, all graph pages were retained in plans, but one page per available kind was rendered. For Python, all six architecture views were rendered. All requested PNGs decoded successfully and SVG identities were validated by CodeMap. Legacy Mermaid sources were saved, not rendered. Runtime and semantic correctness are outside the gate.

## Findings and changes

- The reconstructed checkout lacked the oversized legacy call-graph pager. Added a deterministic bounded pager and four tests; the Healthchecks run generated 112 pages with 2,917 distinct caller/callee pairs preserved.
- Django management command imports had caused a CLI-first classification. Updated framework evidence prioritization and added two tests.
- Improved deterministic source-group labels and merged repeated context I/O candidates while keeping evidence references. Read as provisional roles, not confirmed service boundaries.
- Healthchecks has 53 empty Python files. Its remaining 373 Python files and 42 JavaScript files parsed successfully. Deep mode covers Python only; unified mode includes JS. The gate warned about one unexpanded complex Python control region and incomplete unified file coverage.
- FastAPI template includes four empty Python files and one source file using newer exception syntax unsupported by the benchmark Python 3.12 parser (`backend/app/api/deps.py`). 23 Python files and 97 TypeScript files parsed successfully. Use a matching newer Python runtime for a fresh run. The Python-only gate passed, but pipeline coverage warnings remain.
- Express (JavaScript), Chi (Go), and Commons CLI (Java) parsed all detected source files and passed the gate. Static unresolved import/call candidates are not treated as resolved runtime dependencies.
- Conventional test file exclusion does not identify every support module. Source grouping and integration candidates can be incomplete; large diagrams may require full-size zoom and drill-down.
- Offline static results do not measure LLM accuracy, application behavior, security, performance or production availability.

## Reports

[Benchmark JSON](benchmark_results.json) · [Full regression log](unit-tests.log)

- **healthchecks-final**: [pipeline report](runs/healthchecks-final/pipeline_report.json) · [quality report](runs/healthchecks-final/quality_report.md) · [graph execution](runs/healthchecks-final/graph_execution.json) · [usage report](runs/healthchecks-final/usage_report.json)
- **healthchecks-unified**: [pipeline report](runs/healthchecks-unified/pipeline_report.json) · [quality report](runs/healthchecks-unified/quality_report.md) · [graph execution](runs/healthchecks-unified/graph_execution.json) · [usage report](runs/healthchecks-unified/usage_report.json)
- **fastapi-final**: [pipeline report](runs/fastapi-final/pipeline_report.json) · [quality report](runs/fastapi-final/quality_report.md) · [graph execution](runs/fastapi-final/graph_execution.json) · [usage report](runs/fastapi-final/usage_report.json)
- **fastapi-unified**: [pipeline report](runs/fastapi-unified/pipeline_report.json) · [quality report](runs/fastapi-unified/quality_report.md) · [graph execution](runs/fastapi-unified/graph_execution.json) · [usage report](runs/fastapi-unified/usage_report.json)
- **express**: [pipeline report](runs/express/pipeline_report.json) · [quality report](runs/express/quality_report.md) · [graph execution](runs/express/graph_execution.json) · [usage report](runs/express/usage_report.json)
- **chi**: [pipeline report](runs/chi/pipeline_report.json) · [quality report](runs/chi/quality_report.md) · [graph execution](runs/chi/graph_execution.json) · [usage report](runs/chi/usage_report.json)
- **commons-cli**: [pipeline report](runs/commons-cli/pipeline_report.json) · [quality report](runs/commons-cli/quality_report.md) · [graph execution](runs/commons-cli/graph_execution.json) · [usage report](runs/commons-cli/usage_report.json)

# Measuring the architecture explorer

This is an internal structural/visualization evaluation, not a comparative
call-graph or architecture-recovery benchmark.

Evaluate a fixed repository commit and record:
- Indexed modules assigned to components and shown on primary module pages.
- Resolved call sites / internal imports retained in each scoped graph,
  including those collapsed within a package or module.
- Entry declarations assigned to handler/declaring module or explicitly
  inventoried as unassigned.
- Number of logical graphs, primary pages, relationship pages, planned
  pages, selected render pages, verified SVGs and verified PNGs.
- Maximum nodes and edges per page, elapsed planning/rendering time,
  output size, peak memory, and zero added LLM requests.
- Human review: readable labels, clear distinctions between static
  candidates and actual deployments, enough detail to locate code, and
  accessible diagram explanations.

Use the same evidence snapshot for both the prior flat view and hierarchy
preview. Compare rendering cost under the same DPI and page budget. Do not
claim every planned image was generated; record the render manifest counts.
Do not treat successful page conservation as evidence of call-graph precision
or recall: dynamic dispatch and framework behavior are not proven by these
static checks. Benchmark against independent reference annotations later.

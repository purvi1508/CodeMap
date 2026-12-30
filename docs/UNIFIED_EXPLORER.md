# CodeMap V2.9 — Unified Architecture Explorer

A single portable HTML workspace for static repository understanding. The explorer joins V2.1–V2.8 saved intelligence; it is not another LLM stage and does not run the target repository. No server, API key, CDN, Graphviz, or Mermaid is needed to open the result.

## Explore a repository

- **Overview:** source-backed classification, citation-linked interpretation, component graph and operation entry points.
- **Architecture:** drill from components into modules, classes and functions. Select a node or arrow to inspect exact model records and repository-relative source coordinates. Grouped component arrows preserve the underlying call/import IDs.
- **Operations:** complete prior capability candidate catalog, entry declarations and six (or other configured number of) expanded journeys. Candidates without expanded journeys are explicitly marked. Each expanded operation has Journey, Data flow, State changes, Deployment and Explanation tabs.
- **Journey:** static calls, path witnesses, unresolved boundaries and local CFGs. Select a local control-flow region to inspect source references.
- **Data flow:** context-matched dependency witnesses, individual argument/parameter mappings, return links, and all in-scope modeled value dependencies.
- **State changes:** possible effects and original evidence tiers; trace matched input dependencies to effects.
- **Deployment:** declared topology, resource inventory, launch associations and source environment access names. A Dockerfile alone is not a verified deployment.
- **Evidence library:** searchable retained semantic evidence, redacted AST excerpts where available, and citation links.
- **Coverage:** source-observation counts, per-stage structural verification and explicit limitations.

Use the zoom buttons, drag blank canvas space to pan, and select nodes and arrows. View adjacent pages with the graph controls. To avoid unreadable graphs, canvases display up to 24 nodes and 120 relationships at a time; the full matching relationship list is separately paginated. Directed witnesses show model connectivity, not execution order.

## Build and verify from existing artifacts

From CodeMap, with the exact original local checkout and shell variables from V2.8:

```bash
export EXPLORER="runs/android-world-explorer-$(date +%Y%m%d_%H%M%S)"

for action in build verify; do
  python -m src.ai.unified_explorer "$action" \
    --source "$SRC" \
    --run-dir "$RUN" \
    --graph "$KG/knowledge_graph.json" \
    --resolution-dir "$RES" \
    --journey-dir "$JOURNEY" \
    --flow-dir "$FLOW" \
    --effects-dir "$EFFECT" \
    --infra-dir "$INFRA" \
    --semantic-dir "$SEM_FULL" \
    --project-name AndroidWorld \
    --output-dir "$EXPLORER" || break
done
open "$EXPLORER/index.html"
```

Use `--include-tests` only if the original snapshot was ingested including tests. The source must match the original fingerprint, and the output directory must be separate and initially empty. The same `--project-name` must be supplied when verifying. You can substitute the original `$SEM` for an incomplete semantic report (deterministic fallback remains visible).

Output:

| File | Purpose |
|---|---|
| index.html | Self-contained interactive workspace |
| explorer_model.json | Deterministic display projection and provenance |
| explorer_quality.json | Structural checks, coverage, model/HTML digests |

Build and verify both reconstruct the V2.1 graph, V2.3 resolution and enhanced capabilities, V2.4 journeys, V2.5 data, V2.6 effects, V2.7 infrastructure and V2.8 semantic evidence. Verify compares generated model, quality and HTML against saved artifacts. Upstream warnings propagate. This does not evaluate provider provenance or semantic entailment.

## Tests

```bash
python -m unittest discover -s tests -p 'test_unified_explorer.py' -v
python -m unittest discover -s tests -q
node scripts/test_explorer_frontend.cjs "$EXPLORER/index.html"
```

The optional Node logical-DOM check exercises all symbol inspectors, evidence citations, operation tabs, graph/CFG rendering logic and search without requiring a browser. For very large repositories use the targeted Python tests and the real browser test instead; the logical DOM check enumerates all graph records and may take longer.

Optional browser check (requires Playwright and Chromium already installed in your Node environment; do not add these to runtime Python dependencies):

```bash
node scripts/test_explorer_browser.cjs "$EXPLORER/index.html"
```

The browser script checks navigation, search, operation tabs, mobile page overflow, JavaScript errors and external requests. Manual checks: open the project graph, inspect a relation, drill down to a module/function, expand a data witness, inspect an effect, open a semantic citation, and try a search.

## Scope and privacy

This is a static, Python-focused post-analysis explorer. It does not add runtime instrumentation or improve resolution accuracy itself. It uses the existing operation budgets and displays unresolved and omitted evidence explicitly. Semantic interpretations and previously generated component/function descriptions are unverified. Source coordinates point to the original checkout rather than copying the whole repository or generating fabricated runtime examples.

The report includes existing source identifiers, expressions, filenames, selected descriptions, and redacted excerpts. Some existing source-derived labels can contain literals; do not publish or share reports without reviewing them for confidential data. No guarantee of complete secret redaction is made. The local HTML blocks external network connections and uses inert JSON plus DOM text insertion.

## Implementation verification

Assembled V2.1–V2.9 fixture harness: 87 Python tests passed (10 new explorer tests). Frontend logical-DOM smoke tests passed on two generated fixtures (one with deployment/launch data, one with nontrivial call, data and effect witnesses). Actual Chromium was unavailable in the build environment; the supplied browser test and AndroidWorld integration run remain to be performed locally.

# Full Stack FastAPI Template — architecture quality report

**Status: passed**

Errors: 0 · Warnings: 0

This is a static consistency gate. Semantic claims and live runtime behavior are not verified.

## Checks

| Check | Status | Issues |
|---|---|---:|
| snapshot_consistency | passed | 0 |
| source_evidence | passed | 0 |
| system_profile | passed | 0 |
| component_model | passed | 0 |
| workflow_model | passed | 0 |
| dataflow_model | passed | 0 |
| deployment_model | passed | 0 |
| view_plan | passed | 0 |
| render_artifacts | passed | 0 |

## Coverage and integrity metrics

### source_evidence

- indexed_files: 199
- modules: 23
- functions: 71
- classes: 22
- lexical_calls: 416
- resolved_internal_calls: 21
- other_or_unresolved_calls: 395

### system_profile

- observed_technologies: 15
- system_type: Web/API application candidate

### component_model

- indexed_modules: 23
- owned_modules: 23
- logical_components: 23
- expected_relationships: 0
- actual_relationships: 0
- matched_relationship_pairs: 0
- technology_import_relationships: 59

### workflow_model

- nodes: 8
- edges: 7
- reachable_nodes: 8
- unexpanded_regions: 0

### dataflow_model

- data_items: 5
- detailed_relationships: 4
- grouped_nodes: 4
- overview_relationships: 3
- expected_overview_relationships: 3
- source_anchors: 4
- anchors_linked_to_workflow: 4

### deployment_model

- status: deployment_declarations_found
- declared_resources: 14
- build_recipes: 2
- network_declarations: 0
- relationships: 7

### view_plan

- views: 6
- total_nodes: 72
- total_relationships: 22
- overview_views: 5

### render_artifacts

- planned_views: 6
- manifest_views: 6
- verified_view_artifact_sets: 6
- portable_svgs: 6
- verified_pngs: 6
- budget_skipped_views: 0

## Issues

No issues detected by these checks.

## Limitations

- Validation is relative to the saved source evidence and analysis models, not an execution trace.
- No repository is re-ingested; snapshot equality checks consistency between documents, not the current remote commit.
- Natural-language summaries, component roles, semantic groups, pattern findings, and security recommendations are not independently proven.
- Workflow and lineage are checked structurally against their saved evidence; Python AST and runtime behavior are not reconstructed by this gate.
- Deployment declarations are checked against indexed filenames and supported relationship types; actual infrastructure and manifest interpretation are not independently verified.
- PNG dimensions, decoding and manifest consistency are checked. Pixel equivalence to SVG and aesthetic quality are not proven.
- SVG graph identities, visible node titles, visible edge labels, endpoints, boundaries and embedded icons are checked; full semantic correctness is not established.

# Healthchecks — architecture quality report

**Status: passed_with_warnings**

Errors: 0 · Warnings: 1

This is a static consistency gate. Semantic claims and live runtime behavior are not verified.

## Checks

| Check | Status | Issues |
|---|---|---:|
| snapshot_consistency | passed | 0 |
| source_evidence | passed | 0 |
| system_profile | passed | 0 |
| component_model | passed | 0 |
| workflow_model | warning | 1 |
| dataflow_model | passed | 0 |
| deployment_model | passed | 0 |
| view_plan | passed | 0 |
| render_artifacts | passed | 0 |

## Coverage and integrity metrics

### source_evidence

- indexed_files: 896
- modules: 373
- functions: 782
- classes: 408
- lexical_calls: 3886
- resolved_internal_calls: 416
- other_or_unresolved_calls: 3470

### system_profile

- observed_technologies: 19
- system_type: Web/API application candidate

### component_model

- indexed_modules: 373
- owned_modules: 373
- logical_components: 14
- expected_relationships: 18
- actual_relationships: 18
- matched_relationship_pairs: 18
- technology_import_relationships: 52

### workflow_model

- nodes: 37
- edges: 48
- reachable_nodes: 37
- unexpanded_regions: 1

### dataflow_model

- data_items: 20
- detailed_relationships: 13
- grouped_nodes: 9
- overview_relationships: 4
- expected_overview_relationships: 4
- source_anchors: 13
- anchors_linked_to_workflow: 13

### deployment_model

- status: deployment_declarations_found
- declared_resources: 2
- build_recipes: 1
- network_declarations: 0
- relationships: 2

### view_plan

- views: 6
- total_nodes: 87
- total_relationships: 76
- overview_views: 5

### render_artifacts

- planned_views: 6
- manifest_views: 6
- verified_view_artifact_sets: 6
- portable_svgs: 6
- verified_pngs: 6
- budget_skipped_views: 0

## Issues

- **WARNING** (workflow_model, unexpanded_control_regions): 1 nested or complex control regions are intentionally not expanded

## Limitations

- Validation is relative to the saved source evidence and analysis models, not an execution trace.
- No repository is re-ingested; snapshot equality checks consistency between documents, not the current remote commit.
- Natural-language summaries, component roles, semantic groups, pattern findings, and security recommendations are not independently proven.
- Workflow and lineage are checked structurally against their saved evidence; Python AST and runtime behavior are not reconstructed by this gate.
- Deployment declarations are checked against indexed filenames and supported relationship types; actual infrastructure and manifest interpretation are not independently verified.
- PNG dimensions, decoding and manifest consistency are checked. Pixel equivalence to SVG and aesthetic quality are not proven.
- SVG graph identities, visible node titles, visible edge labels, endpoints, boundaries and embedded icons are checked; full semantic correctness is not established.

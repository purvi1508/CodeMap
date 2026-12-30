# fastapi-template — architecture quality report

**Status: passed_with_warnings**

Errors: 0 · Warnings: 1

This is a static consistency gate. Semantic claims and live runtime behavior are not verified.

## Checks

| Check | Status | Issues |
|---|---|---:|
| language_inventory | warning | 1 |
| unified_graphs | passed | 0 |
| architecture_intelligence | passed | 0 |
| view_plan | passed | 0 |
| render_artifacts | passed | 0 |

## Coverage and integrity metrics

### language_inventory

- detected_code_files: 125
- parsed_code_files: 120
- unsupported_code_files: 0
- unparsed_supported_files: 5

### unified_graphs

- import_observations: 1009
- resolved_import_candidates: 46
- standard_library_imports: 40
- unresolved_imports: 923
- call_observations: 1009
- resolved_call_candidates: 24
- unresolved_calls: 985

### architecture_intelligence

- modules: 120
- symbols: 595
- components: 13
- component_relationships: 1
- entry_point_candidates: 4
- technologies: 8
- technology_usage_links: 13
- integration_candidates: 1
- matched_integration_call_observations: 1
- resolved_import_candidates: 46
- resolved_call_candidates: 24
- unresolved_imports: 923
- unresolved_calls: 985

### view_plan

- total_pages: 86
- requested_pages: 7
- retained_without_render: 79

### render_artifacts

- planned_views: 7
- manifest_views: 7
- verified_view_artifact_sets: 7
- portable_svgs: 7
- verified_pngs: 7
- budget_skipped_views: 0
- total_saved_pages: 86

## Issues

- **WARNING** (language_inventory, partial_coverage): Some detected source files were not parsed.

## Limitations

- Static consistency against the ingested code model; no runtime or remote repository verification.
- Only the five registered language families are classified; coverage is limited to ingested files.
- Component grouping, technology and integration candidates are not proven runtime architecture.
- Python-specific control/data flow, design patterns, function summaries and deployment analysis are not generated on this route.
- All pages are validated against rebuilt plans; only requested image pages are audited.
- PNG decoding and dimensions are checked, not pixel equivalence to SVG or aesthetic quality.

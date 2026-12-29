"""Language-neutral stages shared by CodeMap's sequential and LangGraph runners.

No provider calls; no execution of analyzed source. The Python-specific
workflow, deployment and semantic validators are intentionally not used here.
"""
from __future__ import annotations

import json

from .architecture_pipeline import save_json, stage_ingest


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def stage_inventory(state):
    from .analyzers.language_registry import build_project_model

    cfg = state.config
    project = build_project_model(state.ingestion)
    state.project_model = project
    state.language_coverage = project.coverage
    state.code_model_fingerprint = project.fingerprint()
    save_json(cfg.codemap / "code_model.json", project.to_dict())
    for language, info in project.coverage["languages"].items():
        print(f"  {language:<14}: {info['parsed_files']}/{info['detected_files']} files parsed")
    if cfg.focus:
        raise ValueError("--focus is currently supported only by --architecture-mode python")
    if cfg.legacy_icons:
        raise ValueError("--legacy-icons is a Python Mermaid option; use --icons-dir for unified diagrams")
    if not project.modules:
        raise ValueError("No parseable supported source files. Inspect code_model.json and install requirements-languages.txt.")
    if project.coverage["unsupported_code_files"] or project.coverage["unparsed_supported_files"]:
        state.warn("Incomplete language coverage; inspect code_model.json and install requirements-languages.txt.")
    # Keep the neutral route honest even when the user has configured an LLM.
    print("  Unified static architecture: no LLM requests; Python-only workflow, lineage and deployment models are not generated.")
    state.summary_coverage = {"mode": "not_supported_on_unified_route", "expected": None,
                              "valid": None, "missing": None}


def stage_graphs(state):
    from .diagram_generators.unified_graph import build_unified_graphs
    state.unified_graph = build_unified_graphs(state.project_model)
    save_json(state.config.codemap / "unified_graph.json", state.unified_graph)
    for key, graph in state.unified_graph["graphs"].items():
        c = graph["counts"]
        print(f"  {key}: {c['nodes']} nodes, {c['edges']} edges, {c['observations']} observations")


def stage_intelligence(state):
    from .ai.architecture_intelligence import build_architecture_intelligence
    state.intelligence = build_architecture_intelligence(state.project_model, state.unified_graph)
    save_json(state.config.codemap / "architecture_intelligence.json", state.intelligence)
    for key, value in state.intelligence["metrics"].items():
        print(f"  {key}: {value}")


def plan_outputs(project_name, bundle, intelligence, limit):
    from .diagram_generators.unified_graph import build_graph_view_plan
    from .ai.architecture_intelligence import build_intelligence_view_plan
    from .ai.architecture_renderer import validate_render_input

    graphs, graph_pages = build_graph_view_plan(bundle, project_name)
    arch, arch_pages = build_intelligence_view_plan(intelligence, project_name)
    plan = {**arch, "views": arch["views"] + graphs["views"],
            "analysis_notes": {"intelligence": arch["analysis_notes"],
                               "unified_graphs": graphs["analysis_notes"]}}
    validate_render_input(plan)
    catalogs = {"architecture": arch_pages, "graphs": graph_pages}
    selected = [page["id"] for family in catalogs.values()
                for pages in family.values() for page in pages[:limit]]
    all_ids = [v["id"] for v in plan["views"]]
    if len(selected) != len(set(selected)) or not set(selected) <= set(all_ids):
        raise ValueError("Invalid unified page selection")
    manifest = {"schema_version": "1.0", "architecture_mode": "unified",
                "evidence_snapshot": plan["evidence_snapshot"], "runtime_verified": False,
                "pages": catalogs, "render_pages_per_kind": limit, "render_requested": selected,
                "not_requested_for_render": [vid for vid in all_ids if vid not in selected],
                "render_manifest": "architecture_rendered/render_manifest.json"}
    return plan, manifest, graphs, arch


def stage_unified_plan(state):
    cfg = state.config
    state.view_plan, state.unified_manifest, graphs, arch = plan_outputs(
        cfg.project_name, state.unified_graph, state.intelligence, cfg.render_pages_per_kind)
    for name, doc in (("graph_view_plan.json", graphs), ("intelligence_view_plan.json", arch),
                      ("architecture_view_plan.json", state.view_plan),
                      ("unified_manifest.json", state.unified_manifest)):
        save_json(cfg.codemap / name, doc)
    print(f"  Saved all {len(state.view_plan['views'])} pages; "
          f"selected {len(state.unified_manifest['render_requested'])} for rendering.")


def stage_unified_render(state):
    from .ai.architecture_renderer import render_architecture
    cfg = state.config
    selected = state.unified_manifest["render_requested"]
    if not selected:
        raise ValueError("No renderable views were planned")
    state.render_manifest = render_architecture(
        state.view_plan, cfg.architecture, custom_icons=cfg.icons_dir,
        views=selected, format="both", dpi=cfg.dpi)


def validate_unified(state):
    """Recheck saved facts, complete page plans and selected artifacts.

    The existing independent SVG/PNG/sidecar audit is reused, not the
    Python-only AST/deployment validator.
    """
    from .diagram_generators.unified_graph import read_model, validate_bundle
    from .ai.architecture_intelligence import validate_intelligence
    from .ai.architecture_validator import QualityReport, audit_render_artifacts, write_report

    class UnifiedQualityReport(QualityReport):
        def document(self):
            doc = super().document()
            doc["architecture_mode"] = "unified"
            doc["limitations"] = [
                "Static consistency against the ingested code model; no runtime or remote repository verification.",
                "Only the five registered language families are classified; coverage is limited to ingested files.",
                "Component grouping, technology and integration candidates are not proven runtime architecture.",
                "Python-specific control/data flow, design patterns, function summaries and deployment analysis are not generated on this route.",
                "All pages are validated against rebuilt plans; only requested image pages are audited.",
                "PNG decoding and dimensions are checked, not pixel equivalence to SVG or aesthetic quality.",
            ]
            return doc

    cfg = state.config
    report = UnifiedQualityReport(cfg.project_name)
    report.snapshot = state.view_plan["evidence_snapshot"]
    validated = {}

    def inventory():
        model = read_model(cfg.codemap / "code_model.json")
        if model.fingerprint() != state.code_model_fingerprint:
            raise ValueError("Saved code model differs from the ingested model")
        validated["model"] = model
        c = model.coverage
        report.metrics["language_inventory"] = {k: c[k] for k in
            ("detected_code_files", "parsed_code_files", "unsupported_code_files", "unparsed_supported_files")}
        if c["unsupported_code_files"] or c["unparsed_supported_files"]:
            report.warn("language_inventory", "partial_coverage", "Some detected source files were not parsed.")

    def graphs():
        bundle = load_json(cfg.codemap / "unified_graph.json")
        validate_bundle(bundle, validated["model"])
        validated["bundle"] = bundle
        report.metrics["unified_graphs"] = bundle["metrics"]

    def intelligence():
        doc = load_json(cfg.codemap / "architecture_intelligence.json")
        validate_intelligence(doc, validated["model"], validated["bundle"])
        validated["intelligence"] = doc
        report.metrics["architecture_intelligence"] = doc["metrics"]

    def plans():
        expected, manifest, graph_plan, intel_plan = plan_outputs(
            cfg.project_name, validated["bundle"], validated["intelligence"], cfg.render_pages_per_kind)
        for filename, doc in (("architecture_view_plan.json", expected),
                              ("unified_manifest.json", manifest),
                              ("graph_view_plan.json", graph_plan),
                              ("intelligence_view_plan.json", intel_plan)):
            if load_json(cfg.codemap / filename) != doc:
                raise ValueError(f"Saved {filename} differs from the source-grounded page plan")
        validated["plan"] = expected
        validated["manifest"] = manifest
        report.metrics["view_plan"] = {
            "total_pages": len(expected["views"]),
            "requested_pages": len(manifest["render_requested"]),
            "retained_without_render": len(manifest["not_requested_for_render"]),
        }

    def rendered():
        plan, manifest = validated["plan"], validated["manifest"]
        selected = set(manifest["render_requested"])
        # Do not treat intentional pagination limits as missing artifacts.
        selected_plan = {**plan, "views": [v for v in plan["views"] if v["id"] in selected]}
        audit_render_artifacts(report, selected_plan, cfg.architecture)
        # For downstream readers distinguish all saved pages from rendered ones.
        report.metrics["render_artifacts"]["total_saved_pages"] = len(plan["views"])

    for name, callback in (("language_inventory", inventory), ("unified_graphs", graphs),
                           ("architecture_intelligence", intelligence), ("view_plan", plans),
                           ("render_artifacts", rendered)):
        report.check(name, callback)
    return write_report(report, cfg.codemap)


def stage_unified_validate(state):
    state.quality = validate_unified(state)
    print("  Quality gate:", state.quality["status"])
    for issue in state.quality["issues"]:
        print(f"  {issue['severity'].upper()}: {issue['stage']} — {issue['message']}")


def recover_unified_render(state):
    """Bounded Graphviz-only recovery using the same selected pages."""
    from .pipeline_recovery import needs_render_recovery

    if not needs_render_recovery(state):
        raise RuntimeError("Unified render recovery is not eligible")
    state.render_recovery_attempts += 1
    event = {"stage": "recover_unified_render", "attempt": state.render_recovery_attempts,
             "status": "failed", "prior_quality_status": state.quality["status"]}
    try:
        save_json(state.config.codemap / "quality_report_before_recovery.json", state.quality)
        stage_unified_render(state)
        stage_unified_validate(state)
        event["status"] = "recovered" if state.quality["status"] != "failed" else "failed"
        event["final_quality_status"] = state.quality["status"]
    except Exception as exc:
        event["reason"] = type(exc).__name__
        state.warn("Unified Graphviz recovery failed; quality gate remains failed.")
    finally:
        state.recovery_events.append(event)


UNIFIED_STAGES = (
    ("ingest", "Ingest", stage_ingest),
    ("unified_inventory", "Multi-language source inventory", stage_inventory),
    ("unified_graphs", "Unified dependency and call graphs", stage_graphs),
    ("unified_intelligence", "Architecture intelligence", stage_intelligence),
    ("unified_plan", "Architecture and graph page planning", stage_unified_plan),
    ("unified_render", "Render selected graph pages", stage_unified_render),
    ("unified_validate", "Validate source facts and artifacts", stage_unified_validate),
)

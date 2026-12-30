"""CodeMap's modular, sequential pipeline.

Each stage consumes a shared in-memory state. Ingestion happens exactly once.
The architecture stages use the source-grounded models, not the legacy
LLM-generated Mermaid architecture. The stage functions can later become
LangGraph nodes without changing the analysis implementation.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
from time import monotonic
from typing import Any

# All stages import their dependencies when called, rather than at CLI import.
TEST_IGNORE_PATTERNS = {"tests", "test", "__tests__", "conftest.py", "test_*.py", "*_test.py"}
REQUIRED_STRUCTURAL_TYPES = {"class", "dependency", "call_graph"}
SUMMARY_FIELDS = {"purpose", "inputs", "outputs", "notes"}


def section(title):
    print(f"\n{'─' * 60}\n  {title}\n{'─' * 60}")


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    if temp.is_symlink():
        temp.unlink()
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


@contextmanager
def output_token_budget(tokens):
    """Stage-local completion cap; do not mutate .env or other stages."""
    key = "LLM_MAX_OUTPUT_TOKENS"
    previous = os.environ.get(key)
    if tokens is not None:
        os.environ[key] = str(tokens)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = previous


@dataclass(frozen=True)
class PipelineConfig:
    source: str
    output_root: Path
    project_name: str
    include_tests: bool = False
    focus: str | None = None
    batch_size: int = 10
    offline: bool = False
    workflow_max_output_tokens: int = 4000
    dataflow_max_output_tokens: int = 4000
    skip_structural_render: bool = False
    legacy_icons: bool = False
    legacy_icons_path: Path | None = None
    icons_dir: Path | None = None
    dpi: int = 144
    strict: bool = False
    max_refinement_calls: int = 1
    max_render_retries: int = 1
    architecture_mode: str = "python"
    render_pages_per_kind: int = 3
    summary_limit: int = 100

    def __post_init__(self):
        if self.summary_limit < 0:
            raise ValueError("Summary limit must be nonnegative (0 = all)")
        if self.architecture_mode not in {"auto", "python", "unified"}:
            raise ValueError("Unknown architecture mode")
        if not 1 <= self.render_pages_per_kind <= 100:
            raise ValueError("Render pages per kind must be 1–100")
        if self.max_refinement_calls not in (0, 1) or self.max_render_retries not in (0, 1):
            raise ValueError("Recovery budgets must be 0 or 1")

    @property
    def codemap(self):
        return self.output_root / "codemap"

    @property
    def diagrams(self):
        return self.output_root / "diagrams"

    @property
    def architecture(self):
        return self.codemap / "architecture_rendered"


@dataclass
class PipelineState:
    config: PipelineConfig
    ingestion: Any = None
    analysis: Any = None
    project_model: Any = None
    unified_graph: dict | None = None
    intelligence: dict | None = None
    unified_manifest: dict | None = None
    language_coverage: dict = field(default_factory=dict)
    code_model_fingerprint: str | None = None
    summaries_path: Path | None = None
    patterns_path: Path | None = None
    planned_summary_calls: int = 0
    oversized_functions: int = 0
    summary_coverage: dict = field(default_factory=dict)
    structural_paths: list[Path] = field(default_factory=list)
    paginated_graphs: set[Path] = field(default_factory=set)
    structural_skip: set[Path] = field(default_factory=set)
    structural_manifest: dict = field(default_factory=dict)
    evidence: dict | None = None
    profile: dict | None = None
    component: dict | None = None
    workflow: dict | None = None
    dataflow: dict | None = None
    deployment: dict | None = None
    view_plan: dict | None = None
    render_manifest: dict | None = None
    quality: dict | None = None
    completed_stages: list[str] = field(default_factory=list)
    current_stage: str | None = None
    stage_trace: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    partial_reasons: list[str] = field(default_factory=list)
    semantic_refinement_attempts: int = 0
    render_recovery_attempts: int = 0
    recovery_events: list[dict] = field(default_factory=list)

    def warn(self, message, *, partial=False):
        print("  Warning:", message)
        self.warnings.append(str(message))
        if partial:
            self.partial_reasons.append(str(message))


def ensure_fresh_outputs(config, *, explicit_output):
    """Reject stale/mixed outputs; never delete or overwrite an old run."""
    root = config.output_root
    if explicit_output and root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError("Please choose an empty output directory to avoid mixing runs.")
    for path in (config.codemap, config.diagrams):
        if path.is_symlink() or (path.exists() and (not path.is_dir() or any(path.iterdir()))):
            raise ValueError(f"Existing output at {path}. Choose a fresh --output-dir; old results were not modified.")
    if not shutil.which("dot"):
        raise RuntimeError("Graphviz 'dot' not found. macOS: brew install graphviz")
    if config.legacy_icons and (not config.legacy_icons_path or not config.legacy_icons_path.is_file()):
        raise ValueError("--legacy-icons requires the existing icon_link.json file")
    config.codemap.mkdir(parents=True, exist_ok=True)
    config.diagrams.mkdir(parents=True, exist_ok=True)


def ingest_source(cfg):
    """Shared by fresh and resumed runs; filter test names across all languages."""
    from .ingest import CodeIngestor
    from .ingest.models import FileType
    from .analyzers.language_scan import is_test_file
    from collections import Counter

    ingestion = CodeIngestor(ignore_patterns=set() if cfg.include_tests else TEST_IGNORE_PATTERNS).ingest(cfg.source)
    if not cfg.include_tests:
        files = [f for f in ingestion.files if not is_test_file(f.relative_path)]
        removed = len(ingestion.files) - len(files)
        ingestion.files[:] = files
        meta = ingestion.metadata
        meta.total_files = len(files)
        meta.total_lines = sum(f.lines_of_code for f in files)
        meta.languages = dict(Counter(f.file_type.name for f in files if f.file_type != FileType.UNKNOWN))
        meta.primary_language = max(meta.languages, key=meta.languages.get) if meta.languages else None
        if removed:
            print(f"  Excluded {removed} additional test file(s).")
    return ingestion


def selected_mode(state):
    """Auto routes on the same filtered snapshot, before any LLM invocation."""
    mode = state.config.architecture_mode
    if mode != "auto":
        return mode
    if state.ingestion is None:
        return None
    from .analyzers.language_models import detect_language
    languages = {detect_language(str(f.relative_path)) for f in state.ingestion.files} - {None}
    return "python" if languages == {"python"} else "unified"


def stages_for(state):
    if selected_mode(state) == "unified":
        from .multilanguage_pipeline import UNIFIED_STAGES
        return UNIFIED_STAGES
    return STAGES


def stage_ingest(state):
    state.ingestion = ingest_source(state.config)
    print("  Ingestion complete.")
    print("  Architecture route:", selected_mode(state))


def stage_analyze(state):
    from .analyzers.language_registry import build_project_model
    from .analyzers.python_adapter import prepare_python_analysis

    # Keep a neutral source inventory alongside Python deep analysis.
    # Auto mode routes non-Python snapshots to the unified stages.
    project = build_project_model(state.ingestion)
    state.project_model = project
    state.language_coverage = project.coverage
    state.code_model_fingerprint = project.fingerprint()
    save_json(state.config.codemap / "code_model.json", project.to_dict())
    for language, info in state.language_coverage["languages"].items():
        print(f"  {language:<14}: {info['parsed_files']}/{info['detected_files']} files parsed")
    unsupported = [language for language, info in state.language_coverage["languages"].items()
                   if not info["adapter_registered"]]
    non_python = [language for language in state.language_coverage["languages"] if language != "python"]
    if non_python:
        detail = (" No static adapters registered for: " + ", ".join(unsupported) + ".") if unsupported else ""
        state.warn("Detected non-Python languages: " + ", ".join(non_python) +
                   ". Architecture covers Python only." + detail + " See code_model.json for coverage.")
    omitted = [f for f in project.files if f.status in {"parse_error", "not_indexed", "unavailable_source"}]
    if omitted:
        state.warn(f"{len(omitted)} supported source file(s) could not be indexed; see code_model.json.")
    if not any(m.language == "python" for m in project.modules):
        raise ValueError("No parseable Python modules. Use --architecture-mode unified; inspect code_model.json.")
    result = state.analysis = prepare_python_analysis(state.ingestion, project, focus=state.config.focus)
    for name, values in (
        ("Modules", result.modules), ("Classes", result.all_classes),
        ("Functions", result.all_functions), ("Dependencies", result.dependencies),
        ("Call edges", result.call_graph),
    ):
        print(f"  {name:<14}: {len(values)}")
    # Maintain the original structural and summary APIs; the normalized
    # inventory has its own schema and is a parallel source-backed artifact.
    functions = []
    for f in result.all_functions:
        functions.append({
            "function_id": getattr(f, "function_id", None),
            "name": f.name,
            "file": str(f.file_path) if getattr(f, "file_path", None) is not None else None,
            "class": getattr(f, "class_name", None),
            "signature": getattr(f, "signature", None),
            "complexity": f.complexity,
            "line": f.line_number,
            "end_line": f.end_line_number,
        })
    save_json(state.config.codemap / "function_summary.json", {
        "function_count": len(functions), "function_names": [f["name"] for f in functions],
        "functions": functions,
    })


def stage_structural(state):
    from .diagram_generators import DiagramGenerator
    from .ai.mmd_postprocessor import MmdPostProcessor
    cfg = state.config
    diagrams = DiagramGenerator().generate_all(state.analysis)
    diagrams.save_all(str(cfg.diagrams))
    state.structural_paths = [
        cfg.diagrams / f"{d.diagram_type.value}_{i}{d.get_file_extension()}"
        for i, d in enumerate(diagrams.diagrams)
    ]
    types = {d.diagram_type.value for d in diagrams.diagrams}
    if not REQUIRED_STRUCTURAL_TYPES <= types:
        state.warn("Some required structural Mermaid types were not generated.", partial=True)
    post = MmdPostProcessor()
    injector = None
    if cfg.legacy_icons:
        from .ai.mmd_icon_injector import MmdIconInjector
        injector = MmdIconInjector(cfg.legacy_icons_path)
    # Use the renderer's conservative size limit if available; no instance/LLM.
    text_limit = 50000
    if not cfg.offline and not cfg.skip_structural_render:
        from .ai.mmd_renderer import MmdRenderer
        text_limit = int(getattr(MmdRenderer, "MAX_TEXT_SIZE", text_limit))
    expected_edges = len({(e.caller, e.callee) for e in state.analysis.call_graph})
    manifest = []
    for path in state.structural_paths:
        if not path.is_file():
            state.warn(f"Missing structural diagram: {path.name}", partial=True)
            continue
        original = path.read_text(encoding="utf-8")
        updated = post.process_text(original)
        if updated != original:
            path.write_text(updated, encoding="utf-8")
        if injector:
            injector.process_file(path)
        text = path.read_text(encoding="utf-8")
        oversized = len(text.encode("utf-16-le")) // 2 > text_limit
        is_call_graph = path.name.startswith("call_graph_")
        if is_call_graph and (oversized or expected_edges > 400):
            from .diagram_generators.call_graph_pager import save_call_graph_pages
            pages_dir = cfg.diagrams / "call_graph_pages"
            manifest = save_call_graph_pages(state.analysis, pages_dir, max_edges=100)
            preserved = sum(page["edges"] for page in manifest)
            all_exist = all((pages_dir / page["file"]).is_file() for page in manifest)
            if manifest and all_exist and preserved == expected_edges:
                state.paginated_graphs.add(path)
                state.structural_skip.add(path)
                print(f"  Call graph: {len(manifest)} pages, {preserved}/{expected_edges} relationships preserved.")
            else:
                state.structural_skip.add(path)
                state.warn(f"Call graph pagination incomplete: {preserved}/{expected_edges} relationships.", partial=True)
        elif oversized:
            state.structural_skip.add(path)
            state.warn(f"Retained oversized Mermaid source without rendering: {path.name}", partial=True)
    state.structural_manifest = {
        "generated_types": sorted(types), "call_graph_pages": manifest,
        "expected_unique_call_edges": expected_edges, "render_results": [],
        "legacy_remote_icons_enabled": cfg.legacy_icons,
    }
    print(f"  Generated {len(state.structural_paths)} structural diagram source(s).")
    save_json(cfg.diagrams / "structural_manifest.json", state.structural_manifest)


def stage_summaries(state):
    from types import SimpleNamespace
    from .function_selection import select_functions, model_preview_functions

    cfg = state.config
    functions = list(state.analysis.all_functions)
    inventory = functions
    inventory_source = "analysis_functions"
    # Offline previews also work with older static inventories lacking IDs.
    if cfg.offline and any(not getattr(f, "function_id", None) for f in functions):
        inventory = model_preview_functions(state.project_model)
        inventory_source = "normalized_python_symbols"
    entry_ids = []
    if state.ingestion is not None:
        from .ai.architecture_evidence import entry_points
        from .ai.architecture_views import SourceIndex
        try:
            entry_ids = [p["function_id"] for p in entry_points(SourceIndex(state.ingestion), state.ingestion)
                         if p.get("function_id")]
        except ValueError:
            state.warn("Entry-point inventory unavailable for function ranking; using other signals.")
    try:
        selection = select_functions(inventory, state.project_model, focus=cfg.focus,
                                     limit=cfg.summary_limit, entry_point_ids=entry_ids)
    except ValueError as exc:
        state.warn(f"Function selection unavailable: {exc}", partial=True)
        state.summary_coverage = {"mode": "selection_failed", "total_functions": len(functions),
                                  "selected": 0, "expected": 0, "valid": 0,
                                  "missing": 0, "not_requested": len(functions)}
        return
    selection["inventory_source"] = inventory_source
    selection["execution_mode"] = "offline_preview" if cfg.offline else "llm"
    save_json(cfg.codemap / "function_selection.json", selection)
    selected_ids = selection["selected_ids"]
    n = len(selected_ids)
    state.summary_coverage = {
        "mode": "offline" if cfg.offline else "llm",
        "selection_policy": selection["policy_version"], "summary_limit": cfg.summary_limit,
        "total_functions": len(inventory), "selected": n,
        "not_selected": len(inventory)-n,
        "expected": 0 if cfg.offline else n, "valid": 0,
        "missing": 0 if cfg.offline else n,
        "not_requested": len(inventory) if cfg.offline else len(inventory)-n,
    }
    print(f"  Selected: {n}/{len(inventory)} functions; static analysis unchanged.")
    if cfg.offline:
        print("  Offline: selection preview only; no LLM summaries requested.")
        return
    if not selected_ids:
        return
    by_id = {f.function_id: f for f in functions}
    selected = [by_id[fid] for fid in selected_ids]
    path = cfg.codemap / "function_llm_summaries.json"
    returned = {}
    try:
        from .ai import FunctionSummarizer
        summarizer = FunctionSummarizer(batch_size=cfg.batch_size)
        contexts = [summarizer._build_context(f) for f in selected]
        batches, oversized = summarizer.plan_batches(contexts)
        state.planned_summary_calls = len(batches)
        state.oversized_functions = len(oversized)
        print(f"  Planned calls: {len(batches)}; oversized functions: {len(oversized)}")
        returned = summarizer.summarize(SimpleNamespace(all_functions=selected), output_path=path)
        if not isinstance(returned, dict):
            raise ValueError("Function summaries must be a JSON object.")
    except Exception as exc:
        state.warn(f"Function summary stage interrupted or unavailable ({type(exc).__name__}); retaining valid saved records.", partial=True)
    # Recover successfully checkpointed batches even if a later batch raised.
    saved = {}
    if path.is_file():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(saved, dict):
                raise ValueError("Expected a JSON object")
        except (OSError, ValueError):
            saved = {}
            state.warn("Function summary checkpoint unreadable; ignoring invalid data.", partial=True)
    def valid_record(value):
        return isinstance(value, dict) and SUMMARY_FIELDS <= value.keys()
    records = {}
    for fid in selected_ids:
        for source in (returned, saved):
            if isinstance(source, dict) and valid_record(source.get(fid)):
                records[fid] = source[fid]
                break
    if records or path.is_file() or isinstance(returned, dict) and returned:
        save_json(path, records)
        state.summaries_path = path
    valid = len(records)
    state.summary_coverage.update(valid=valid, missing=n-valid)
    print(f"  Valid summaries: {valid}/{n} selected; {len(inventory)-n} intentionally not selected.")
    if valid < n:
        state.warn(f"{n-valid} requested function summaries missing or invalid.", partial=True)


def stage_patterns(state):
    from .ai.scalable_patterns import build_pattern_report, attach_report, refresh_profile_patterns
    cfg = state.config
    path = cfg.codemap / "pattern_detection.json"
    limit = int(os.getenv("LLM_PATTERN_MAX_CANDIDATES", "24"))
    max_requests = int(os.getenv("LLM_PATTERN_MAX_CALLS", "4"))
    report = build_pattern_report(state.evidence, state.component, offline=cfg.offline,
                                  limit=limit, max_requests=max_requests)
    attach_report(state.evidence, report)
    refresh_profile_patterns(state.profile, state.evidence)
    save_json(path, report)
    save_json(cfg.codemap / "architecture_evidence.json", state.evidence)
    save_json(cfg.codemap / "system_profile.json", state.profile)
    state.patterns_path = path
    review = report["semantic_review"]
    print(f"  Static review candidates: {report['coverage']['candidates']}")
    print(f"  Semantic recommendations: {review['enriched']}/{review['selected']} selected")
    print(f"  Semantic request attempts: {review['attempts']}/{review['max_requests']}")
    if review["status"] in {"partial", "fallback"}:
        state.warn("Some pattern recommendations could not be enriched; static candidates retained.")


def stage_evidence(state):
    from .ai.architecture_evidence import build_architecture_evidence
    state.evidence = build_architecture_evidence(
        state.ingestion, state.analysis, summaries_path=state.summaries_path,
        patterns_path=None,
        output_path=state.config.codemap / "architecture_evidence.json")
    # Distinguish intentionally omitted semantic work from invalid/missing
    # requested responses in the downstream source evidence as well.
    selection_path = state.config.codemap / "function_selection.json"
    if selection_path.is_file():
        selection = json.loads(selection_path.read_text(encoding="utf-8"))
        known = {r["function_id"]: r["selected"] for r in selection["functions"]}
        for record in state.evidence["functions"]:
            fid = record["id"]
            record["summary_selected"] = known.get(fid)
            if record["summary_status"] == "matched_by_function_id":
                continue
            if state.config.offline:
                record["summary_status"] = "not_requested_offline"
            elif fid in known and not known[fid]:
                record["summary_status"] = "not_selected"
            elif fid not in known:
                record["summary_status"] = "not_in_summary_inventory"
        state.evidence["summary_selection"] = dict(state.summary_coverage)
        save_json(state.config.codemap / "architecture_evidence.json", state.evidence)


def stage_profile(state):
    from .ai.system_profiler import build_system_profile
    state.profile = build_system_profile(state.evidence, output_path=state.config.codemap / "system_profile.json")


def stage_component(state):
    from .ai.component_model import build_component_model
    state.component = build_component_model(state.evidence, state.profile, offline=state.config.offline,
                                           output_path=state.config.codemap / "component_model.json")
    if state.component.get("grouping", {}).get("method") in {"deterministic_fallback", "llm_hierarchical_partial"}:
        state.warn("Component semantic grouping used deterministic fallback for some or all components.")


def stage_workflow(state):
    from .ai.workflow_model import build_workflow
    cfg = state.config
    with output_token_budget(cfg.workflow_max_output_tokens):
        state.workflow = build_workflow(state.ingestion, state.evidence, state.profile,
                                        state.component, cfg.codemap, focus=cfg.focus, offline=cfg.offline)
    if not cfg.offline and state.workflow.get("labeling_status") != "llm_enriched":
        state.warn("Some workflow labels remain source-derived; AST topology retained.")


def stage_dataflow(state):
    from .ai.dataflow_model import build_dataflow
    cfg = state.config
    with output_token_budget(cfg.dataflow_max_output_tokens):
        state.dataflow = build_dataflow(state.ingestion, state.evidence, state.profile, state.component,
                                        state.workflow, cfg.codemap, offline=cfg.offline)
    if state.dataflow.get("method") == "deterministic_fallback":
        state.warn("Data-flow semantic grouping fell back to deterministic grouping; lineage preserved.")


def stage_deployment(state):
    from .ai.deployment_model import build_deployment_model
    state.deployment = build_deployment_model(state.ingestion, state.evidence, state.profile,
                                              state.component, dataflow=state.dataflow,
                                              output_path=state.config.codemap / "deployment_model.json")


def stage_plan(state):
    from .ai.architecture_view_planner import build_architecture_view_plan
    state.view_plan = build_architecture_view_plan(
        state.evidence, state.profile, state.component, state.workflow, state.dataflow,
        state.deployment, project_name=state.config.project_name, output_dir=state.config.codemap)
    from .ai.hierarchy_views import build_hierarchy
    hierarchy = build_hierarchy(
        state.evidence, state.profile, state.component,
        project_name=state.config.project_name, focus=state.workflow.get("focal_function_id"))
    save_json(state.config.codemap / "architecture_hierarchy" / "hierarchy_view_plan.json", hierarchy)
    print(f"  Hierarchical drilldown: {hierarchy['coverage']['planned_pages']} planned pages")


def render_legacy_structural(state):
    cfg = state.config
    rows = []
    renderer = None
    empty_class_paths = {
        p for p in state.structural_paths
        if p.name.startswith("class_") and state.analysis is not None
        and not state.analysis.all_classes
    }
    eligible = [p for p in state.structural_paths if p not in state.structural_skip
                and p not in empty_class_paths and p.is_file()]
    # Offline must not instantiate the legacy LLM-assisted renderer.
    requested = not cfg.offline and not cfg.skip_structural_render
    if requested and eligible:
        try:
            from .ai.mmd_renderer import MmdRenderer
            renderer = MmdRenderer(output_format="png", width=2400)
        except Exception as exc:
            state.warn(f"Structural PNG renderer unavailable ({type(exc).__name__}); Mermaid sources retained.", partial=True)
    for p in state.structural_paths:
        output = None
        reason = None
        if not p.is_file():
            status = "failed"
            reason = "missing_source"
        elif p in empty_class_paths:
            status = "skipped"
            reason = "no_classes"
        elif p in state.structural_skip:
            status = "skipped"
            reason = "paginated" if p in state.paginated_graphs else "render_budget"
        elif not requested:
            status = "skipped"
            reason = "offline" if cfg.offline else "user_disabled"
        elif renderer is None:
            status = "failed"
            reason = "renderer_unavailable"
        else:
            try:
                status, output = renderer.render_file(p)
                if status not in {"success", "healed", "failed", "skipped"}:
                    status = "failed"
                if status in {"success", "healed"} and (output is None or not Path(output).is_file()):
                    status = "failed"
                    output = None
            except Exception as exc:
                status = "failed"
                reason = type(exc).__name__
        if status == "failed" or (requested and status == "skipped" and reason not in {"paginated", "no_classes"}):
            state.warn(f"Structural rendering incomplete: {p.name} ({reason or status}).", partial=True)
        rows.append({"source": p.relative_to(cfg.diagrams).as_posix(), "status": status,
                     "output": Path(output).name if output and status in {"success", "healed"} else None,
                     "reason": reason})
        print(f"  {p.name}: {status}" + (f" ({reason})" if reason else ""))
    state.structural_manifest["render_results"] = rows
    save_json(cfg.diagrams / "structural_manifest.json", state.structural_manifest)


def stage_render(state):
    from .ai.architecture_renderer import render_architecture
    cfg = state.config
    # Render the new architecture independently of optional Mermaid output.
    state.render_manifest = render_architecture(state.view_plan, cfg.architecture,
                                               custom_icons=cfg.icons_dir, dpi=cfg.dpi, format="both")
    from .ai.hierarchy_views import render_hierarchy, read_json, DEFAULT_RENDER_LIMIT
    hierarchy_root = cfg.codemap / "architecture_hierarchy"
    try:
        report = render_hierarchy(
            read_json(hierarchy_root / "hierarchy_view_plan.json"), hierarchy_root,
            limit=int(os.getenv("CODEMAP_HIERARCHY_RENDER_LIMIT", str(DEFAULT_RENDER_LIMIT))),
            dpi=cfg.dpi, custom_icons=cfg.icons_dir)
        if report["status"] in {"failed", "passed_with_warnings"}:
            state.warn("Supplemental hierarchy rendering has quality issues; inspect its report.", partial=True)
    except (OSError, ValueError, RuntimeError) as exc:
        state.warn(f"Supplemental hierarchy rendering failed ({type(exc).__name__}); plan retained.", partial=True)
    render_legacy_structural(state)


def stage_validate(state):
    from .ai.architecture_validator import validate_architecture
    cfg = state.config
    state.quality = validate_architecture(
        state.evidence, state.profile, state.component, state.workflow, state.dataflow,
        state.deployment, state.view_plan, cfg.architecture, output_dir=cfg.codemap)
    from .ai.hierarchy_views import build_hierarchy, read_json
    hierarchy_root = cfg.codemap / "architecture_hierarchy"
    saved = read_json(hierarchy_root / "hierarchy_view_plan.json")
    expected = build_hierarchy(state.evidence, state.profile, state.component,
                               project_name=cfg.project_name, focus=state.workflow.get("focal_function_id"))
    if saved != expected:
        raise ValueError("Persisted hierarchy plan differs from source evidence")
    print("  Quality gate:", state.quality["status"])
    for issue in state.quality["issues"]:
        print(f"  {issue['severity'].upper()}: {issue['stage']} — {issue['message']}")


# Preserve ordering and separate state transitions for subsequent LangGraph work.
STAGES = (
    ("ingest", "Ingest", stage_ingest),
    ("analyze", "Static Analysis", stage_analyze),
    ("structural", "Structural Diagrams", stage_structural),
    ("summaries", "Function Summaries", stage_summaries),
    ("evidence", "Architecture Evidence", stage_evidence),
    ("profile", "System Profile", stage_profile),
    ("component", "Component Model", stage_component),
    ("patterns", "Evidence-backed Pattern Review", stage_patterns),
    ("workflow", "Workflow Model", stage_workflow),
    ("dataflow", "Data Flow Model", stage_dataflow),
    ("deployment", "Deployment Model", stage_deployment),
    ("plan", "Architecture View Plan", stage_plan),
    ("render", "Render Diagrams", stage_render),
    ("validate", "Quality Validation", stage_validate),
)


def outcome(state):
    if state.quality is None or state.quality["status"] == "failed":
        return "failed", 1
    if state.partial_reasons:
        return "partial", 1
    warnings = bool(state.warnings) or state.quality["status"] == "passed_with_warnings"
    if warnings:
        return "success_with_warnings", 1 if state.config.strict else 0
    return "success", 0


def execute_stage(state, number, key, title, function, *, total):
    """Execute one stage exactly once, with end-to-end failure diagnostics.

    Used by both execution engines. Exceptions propagate; no hidden stage
    retries, which could otherwise duplicate API calls or file writes.
    """
    if key in state.completed_stages:
        raise RuntimeError(f"Stage already completed: {key}")
    state.current_stage = key
    started = monotonic()
    section(f"Step {number} / {total} — {title}" if total is not None else
            f"Step {number} — {title} (route selected after ingestion)")
    status = "failed"
    try:
        function(state)
        state.completed_stages.append(key)
        status = "completed"
    except KeyboardInterrupt:
        status = "interrupted"
        raise
    finally:
        state.stage_trace.append({"stage": key, "status": status,
                                  "elapsed_seconds": round(monotonic() - started, 3)})


def execute_sequential(state):
    # The first step is shared; the remaining steps depend on the snapshot.
    execute_stage(state, 1, *STAGES[0], total=None if selected_mode(state) is None else len(stages_for(state)))
    stages = stages_for(state)
    for number, (key, title, function) in enumerate(stages[1:], 2):
        execute_stage(state, number, key, title, function, total=len(stages))
    state.current_stage = None


def run_pipeline(config, *, engine="sequential", checkpoint=False, resume=False):
    """Start or resume a run; refuse mismatched checkpoints before rewriting reports."""
    if engine not in {"sequential", "langgraph"}:
        raise ValueError(f"Unsupported pipeline engine: {engine}")
    if checkpoint or resume:
        if config.architecture_mode != "python":
            raise ValueError("Durable checkpoints currently require --architecture-mode python")
        if engine != "langgraph":
            raise ValueError("Checkpointing is supported by the LangGraph engine only")
        from .pipeline_checkpoint import CheckpointStore
        try:
            with CheckpointStore(config, resume=resume).locked() as store:
                state = store.restore() if resume else PipelineState(config)
                return _run_pipeline(config, engine=engine, state=state, checkpoint_store=store)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            print(f"  Cannot prepare checkpoint: {exc}")
            return 1
    return _run_pipeline(config, engine=engine, state=PipelineState(config))


def _run_pipeline(config, *, engine, state, checkpoint_store=None):
    """Run the chosen engine and report actual usage after preflight.

    Both engines execute one stage at a time: the LLM rate limiter and scoped
    completion-budget environment variables are process-wide.
    """
    if engine not in {"sequential", "langgraph"}:
        raise ValueError(f"Unsupported pipeline engine: {engine}")
    from .ai.llm_runtime import get_usage_stats, reset_usage_stats
    started = monotonic()
    pipeline_status = "failed"
    exit_code = 1
    reset_usage_stats()
    resumed_stages = list(state.completed_stages)
    if checkpoint_store is not None and not checkpoint_store.resume:
        # Commit the empty prefix, so even a failure during initial ingestion
        # has an identifiable run that can be resumed.
        checkpoint_store.commit(state)
    try:
        print("  Source:", config.source)
        print("  Output:", config.output_root)
        print("  Include tests:", config.include_tests)
        print("  Offline:", config.offline)
        print("  Engine:", engine)
        print("  Requested architecture mode:", config.architecture_mode)
        if engine == "langgraph":
            from .langgraph_pipeline import execute_langgraph
            execute_langgraph(state, checkpoint=checkpoint_store)
        else:
            execute_sequential(state)
        pipeline_status, exit_code = outcome(state)
    except KeyboardInterrupt:
        pipeline_status, exit_code = "interrupted", 130
        print("\n  Pipeline interrupted by user.")
    except Exception as exc:
        pipeline_status, exit_code = "failed", 1
        section("Pipeline Failed")
        print(f"  Stage: {state.current_stage or 'initialization'}")
        print(f"  Error: {exc}")
        # Do not persist provider exception text (could contain credentials).
        state.partial_reasons.append(f"{state.current_stage or 'initialization'}: {type(exc).__name__}")
    finally:
        elapsed = round(monotonic() - started, 2)
        usage = dict(get_usage_stats())
        usage.update({"pipeline_status": pipeline_status, "elapsed_seconds": elapsed, "engine": engine})
        if checkpoint_store is not None:
            from .pipeline_checkpoint import sum_usage, usage_counts
            usage["previous_committed_usage"] = checkpoint_store.base_usage
            usage["recorded_usage_including_prior_checkpoint"] = sum_usage(
                checkpoint_store.base_usage, usage_counts(usage))
            usage["usage_scope"] = ("Top-level counters describe this process. Combined counters include "
                                    "the previous committed prefix but may omit calls in earlier interrupted nodes.")
        run_report = {
            "schema_version": "1.0", "project_name": config.project_name,
            "pipeline_status": pipeline_status, "exit_code": exit_code, "engine": engine,
            "offline": config.offline or selected_mode(state) == "unified", "elapsed_seconds": elapsed,
            "requested_architecture_mode": config.architecture_mode,
            "architecture_mode": selected_mode(state),
            "expected_stage_count": len(stages_for(state)),
            "checkpoint_enabled": checkpoint_store is not None,
            "resumed_stages": resumed_stages,
            "checkpointed_stages": list(checkpoint_store.last_completed) if checkpoint_store else [],
            "completed_stages": state.completed_stages, "stopped_at_stage": state.current_stage,
            "stage_trace": state.stage_trace,
            "recovery_events": state.recovery_events,
            "semantic_refinement_attempts": state.semantic_refinement_attempts,
            "render_recovery_attempts": state.render_recovery_attempts,
            "quality_status": state.quality["status"] if state.quality else None,
            "summary_coverage": state.summary_coverage,
            "language_coverage": state.language_coverage,
            "code_model_fingerprint": state.code_model_fingerprint,
            "architecture_language_scope": ([lang for lang, row in state.language_coverage.get("languages", {}).items()
                                              if row["parsed_files"]] if selected_mode(state) == "unified" else
                                             ["python"] if selected_mode(state) == "python" else []),
            "render_requested_count": len(state.unified_manifest["render_requested"]) if state.unified_manifest else None,
            "planned_summary_calls": state.planned_summary_calls,
            "oversized_functions": state.oversized_functions,
            "warnings": state.warnings, "partial_reasons": state.partial_reasons,
            "view_count": len(state.view_plan["views"]) if state.view_plan else 0,
            "rendered_architecture_pngs": sum(bool(v.get("files", {}).get("png"))
                                               for v in (state.render_manifest or {}).get("views", [])),
            "focal_function_id": (state.workflow or {}).get("focal_function_id"),
        }
        save_json(config.codemap / "usage_report.json", usage)
        save_json(config.codemap / "pipeline_report.json", run_report)
        section("Pipeline summary")
        print(f"  Status:                {pipeline_status}")
        print(f"  Engine:                {engine}")
        print(f"  Completed stages:      {len(state.completed_stages)}/{len(stages_for(state))}")
        print(f"  Semantic refinements:  {state.semantic_refinement_attempts}")
        print(f"  Render recovery runs:  {state.render_recovery_attempts}")
        requested_views = run_report["render_requested_count"]
        print(f"  Architecture PNGs:     {run_report['rendered_architecture_pngs']}/{requested_views if requested_views is not None else run_report['view_count']}")
        if requested_views is not None:
            print(f"  Full saved view pages: {run_report['view_count']}")
        print(f"  Quality gate:          {run_report['quality_status'] or 'not reached'}")
        print(f"  Total time:            {elapsed:.2f}s")
        for key, label in (("attempted_calls", "LLM attempted calls"), ("successful_calls", "Successful responses"),
                           ("failed_calls", "Failed calls"), ("input_tokens", "Reported input tokens"),
                           ("output_tokens", "Reported output tokens"), ("total_tokens", "Reported total tokens"),
                           ("responses_without_usage", "Unknown usage responses")):
            print(f"  {label:<23}: {usage.get(key, 'not reported')}")
        print("  Reports:", config.codemap)
        print("  Architecture:", config.architecture)
        print("  Structural diagrams:", config.diagrams)
    return exit_code

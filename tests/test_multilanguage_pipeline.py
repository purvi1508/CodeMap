"""Step 24 integration: auto routing, five-language facts, rendered artifacts."""
from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.analyzers.language_registry import default_registry, LanguageRegistry
from src.analyzers.python_adapter import PythonAdapter
from src.architecture_pipeline import (
    PipelineConfig, PipelineState, STAGES, ensure_fresh_outputs, run_pipeline,
    execute_sequential, ingest_source, selected_mode,
)
from src.multilanguage_pipeline import UNIFIED_STAGES, validate_unified
from src.ingest import CodeIngestor

try:
    from src.langgraph_pipeline import build_graph, execute_langgraph
    GRAPH_AVAILABLE = True
except ModuleNotFoundError as exc:
    if exc.name != "langgraph":
        raise
    GRAPH_AVAILABLE = False

ALL_LANGUAGES = {"python", "javascript", "typescript", "java", "go"}
ALL_ADAPTERS = set(default_registry().supported_languages) == ALL_LANGUAGES
RENDERER = bool(shutil.which("dot"))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fixture(root, *, mixed=False, **options):
    source = root / "project"
    source.mkdir()
    (source / "app.py").write_text("def main():\n    return 1\n")
    if mixed:
        for filename, content in (
            ("index.js", "export function run() { return 1; }"),
            ("worker.ts", "export function run(): number { return 1; }"),
            ("Main.java", "class Main { public static void main(String[] args) {} }"),
            ("main.go", "package main\nimport \"net/http\"\nfunc main() { http.Get(\"https://example.org\") }\n"),
        ):
            (source / filename).write_text(content)
    settings = {"offline": True, "architecture_mode": "auto", "render_pages_per_kind": 1}
    settings.update(options)
    return PipelineConfig(str(source), root / "run", "fixture", **settings)


class MultiLanguageRoutingTests(unittest.TestCase):
    def test_postfilter_excludes_tests_and_keeps_include_tests(self):
        with TemporaryDirectory() as tmp:
            cfg = fixture(Path(tmp))
            source = Path(cfg.source)
            for path in ("test_app.py", "worker.spec.ts", "app.test.js", "MainTest.java", "main_test.go", "__mocks__/stub.ts"):
                target = source / path
                target.parent.mkdir(exist_ok=True)
                target.write_text("// test")
            normal = ingest_source(cfg)
            self.assertEqual({f.relative_path.as_posix() for f in normal.files}, {"app.py"})
            self.assertEqual(normal.metadata.total_files, 1)
            self.assertEqual(selected_mode(PipelineState(cfg, ingestion=normal)), "python")
            included = ingest_source(replace(cfg, include_tests=True))
            self.assertEqual(len(included.files), 7)
            self.assertEqual(selected_mode(PipelineState(cfg, ingestion=included)), "unified")

    def test_unknown_mode_and_invalid_render_limit_are_rejected(self):
        cfg = PipelineConfig("fixture", Path("unused"), "fixture")
        with self.assertRaises(ValueError):
            replace(cfg, architecture_mode="wrong")
        with self.assertRaises(ValueError):
            replace(cfg, render_pages_per_kind=0)

    def test_checkpoint_does_not_silently_route_to_unified(self):
        cfg = PipelineConfig("fixture", Path("unused"), "fixture", architecture_mode="auto")
        with self.assertRaisesRegex(ValueError, "require.*python"):
            run_pipeline(cfg, engine="langgraph", checkpoint=True)

    @unittest.skipUnless(GRAPH_AVAILABLE, "Install LangGraph")
    def test_auto_graph_has_both_routes_and_one_ingestion(self):
        graph = build_graph(architecture_mode="auto").get_graph()
        edges = {(edge.source, edge.target) for edge in graph.edges}
        self.assertIn(("ingest", "analyze"), edges)
        self.assertIn(("ingest", "unified_inventory"), edges)
        self.assertIn(("unified_validate", "recover_unified_render"), edges)
        self.assertNotIn(("unified_validate", "recover_render"), edges)
        self.assertEqual(sum(node == "ingest" for node in graph.nodes), 1)

    @unittest.skipUnless(RENDERER and GRAPH_AVAILABLE and ALL_ADAPTERS, "Graphviz, LangGraph and language adapters required")
    def test_mixed_graph_uses_every_language_and_never_python_semantic_stages(self):
        with TemporaryDirectory() as tmp:
            # Even without --offline the unified route is static.
            cfg = fixture(Path(tmp), mixed=True, offline=False)
            ensure_fresh_outputs(cfg, explicit_output=True)
            original = CodeIngestor.ingest
            with patch.object(CodeIngestor, "ingest", autospec=True, side_effect=original) as ingest, redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg, engine="langgraph"), 0)
                self.assertEqual(ingest.call_count, 1)
            pipeline = read(cfg.codemap / "pipeline_report.json")
            graph = read(cfg.codemap / "graph_execution.json")
            usage = read(cfg.codemap / "usage_report.json")
            self.assertEqual(pipeline["architecture_mode"], "unified")
            self.assertTrue(pipeline["offline"])
            self.assertEqual(set(pipeline["architecture_language_scope"]), ALL_LANGUAGES)
            self.assertEqual(pipeline["completed_stages"], [s[0] for s in UNIFIED_STAGES])
            self.assertEqual(graph["state"]["completed_stages"], pipeline["completed_stages"])
            self.assertTrue(graph["completed"])
            self.assertEqual(usage["attempted_calls"], 0)
            self.assertFalse((cfg.codemap / "workflow_model.json").exists())
            self.assertFalse((cfg.codemap / "pattern_detection.json").exists())
            self.assertEqual(read(cfg.codemap / "quality_report.json")["status"], "passed")
            self.assertTrue((cfg.architecture / "components_0001.png").is_file())
            self.assertTrue((cfg.codemap / "pipeline_graph.mmd").is_file())

    @unittest.skipUnless(RENDERER and GRAPH_AVAILABLE, "Graphviz and LangGraph required")
    def test_auto_python_graph_preserves_deep_pipeline(self):
        with TemporaryDirectory() as tmp:
            cfg = fixture(Path(tmp), focus="main")
            ensure_fresh_outputs(cfg, explicit_output=True)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg, engine="langgraph"), 0)
            report = read(cfg.codemap / "pipeline_report.json")
            self.assertEqual(report["architecture_mode"], "python")
            self.assertEqual(report["completed_stages"], [s[0] for s in STAGES])
            self.assertTrue((cfg.codemap / "workflow_model_offline.json").exists())

    @unittest.skipUnless(RENDERER and ALL_ADAPTERS, "Graphviz and language adapters required")
    def test_nonpython_sequential_and_unified_focus_rejection(self):
        with TemporaryDirectory() as tmp:
            cfg = fixture(Path(tmp), mixed=True)
            (Path(cfg.source) / "app.py").unlink()
            ensure_fresh_outputs(cfg, explicit_output=True)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg), 0)
            self.assertEqual(set(read(cfg.codemap / "pipeline_report.json")["architecture_language_scope"]),
                             ALL_LANGUAGES - {"python"})
        with TemporaryDirectory() as tmp:
            cfg = fixture(Path(tmp), mixed=True, focus="main")
            ensure_fresh_outputs(cfg, explicit_output=True)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg), 1)
            self.assertTrue((cfg.codemap / "code_model.json").exists())
            self.assertEqual(read(cfg.codemap / "pipeline_report.json")["stopped_at_stage"], "unified_inventory")

    @unittest.skipUnless(RENDERER, "Graphviz required")
    def test_unavailable_adapter_is_visible_and_strict_mode_fails(self):
        with TemporaryDirectory() as tmp:
            cfg = fixture(Path(tmp), mixed=True, strict=True)
            registry = LanguageRegistry()
            registry.register(PythonAdapter())
            ensure_fresh_outputs(cfg, explicit_output=True)
            with patch("src.analyzers.language_registry.default_registry", return_value=registry), redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg), 1)
            q = read(cfg.codemap / "quality_report.json")
            self.assertEqual(q["status"], "passed_with_warnings")
            self.assertTrue(any(i["code"] == "partial_coverage" for i in q["issues"]))

    @unittest.skipUnless(RENDERER, "Graphviz required")
    def test_page_limit_and_tampered_artifact_are_independently_checked(self):
        with TemporaryDirectory() as tmp:
            cfg = fixture(Path(tmp), architecture_mode="unified")
            # Produce more than one function graph page without huge images.
            (Path(cfg.source) / "app.py").write_text("\n".join(
                f"def f{i}():\n    return {i}\n" for i in range(32)))
            ensure_fresh_outputs(cfg, explicit_output=True)
            state = PipelineState(cfg)
            with redirect_stdout(io.StringIO()):
                execute_sequential(state)
            manifest = state.unified_manifest
            self.assertTrue(manifest["not_requested_for_render"])
            self.assertEqual(state.quality["status"], "passed")
            self.assertEqual(len(state.view_plan["views"]),
                             len(manifest["render_requested"]) + len(manifest["not_requested_for_render"]))
            victim = cfg.architecture / (manifest["render_requested"][0] + ".png")
            victim.write_bytes(b"not a PNG")
            result = validate_unified(state)
            self.assertEqual(result["status"], "failed")
            self.assertTrue(any(i["stage"] == "render_artifacts" for i in result["issues"]))
            # A tampered graph model should also fail even if the rendering was valid.
            path = cfg.codemap / "unified_graph.json"
            bundle = read(path)
            bundle["metrics"]["resolved_call_candidates"] += 1
            path.write_text(json.dumps(bundle))
            result = validate_unified(state)
            self.assertTrue(any(i["stage"] == "unified_graphs" for i in result["issues"]))

    @unittest.skipUnless(RENDERER and GRAPH_AVAILABLE, "Graphviz and LangGraph required")
    def test_unified_render_recovery_is_bounded(self):
        from src.ai.architecture_renderer import render_architecture
        with TemporaryDirectory() as tmp:
            cfg = fixture(Path(tmp), architecture_mode="unified")
            ensure_fresh_outputs(cfg, explicit_output=True)
            state = PipelineState(cfg)
            attempts = []
            def damaged_first(plan, output_dir, **kwargs):
                result = render_architecture(plan, output_dir, **kwargs)
                attempts.append(1)
                if len(attempts) == 1:
                    (output_dir / result["views"][0]["files"]["png"]).write_bytes(b"damaged")
                return result
            with patch("src.ai.architecture_renderer.render_architecture", side_effect=damaged_first), redirect_stdout(io.StringIO()):
                execute_langgraph(state)
            self.assertEqual(len(attempts), 2)
            self.assertEqual(state.render_recovery_attempts, 1)
            self.assertEqual(state.quality["status"], "passed")
            self.assertEqual(state.recovery_events[0]["stage"], "recover_unified_render")
            self.assertEqual(state.recovery_events[0]["status"], "recovered")


if __name__ == "__main__":
    unittest.main()

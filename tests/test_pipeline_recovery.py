"""Tests of safe optional branches; semantic requests are mocked."""
from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import asdict
import io
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from src.architecture_pipeline import PipelineConfig, PipelineState, STAGES, render_legacy_structural, ensure_fresh_outputs
from src.pipeline_recovery import (
    apply_group_labels, local_groups, needs_dataflow_refinement, needs_render_recovery,
    refine_dataflow, recover_render,
)
from src.ai.dataflow_model import compose_view
try:
    from src import langgraph_pipeline as graph
except ModuleNotFoundError as exc:
    if exc.name != "langgraph":
        raise
    graph = None


def make_model():
    ref = {"file": "app.py", "start_line": 1, "end_line": 1}
    items = [
        {"id": "V1", "name": "frame", "kind": "parameter", "refs": [ref], "operation_hints": []},
        {"id": "V2", "name": "gray", "kind": "local_state", "refs": [ref], "operation_hints": ["cvtColor"]},
        {"id": "A1", "name": "Image file output", "kind": "external_output",
         "refs": [ref], "operation_hints": ["imwrite"], "location_expression": "destination"},
    ]
    lineage = {"items": items, "edges": [
        {"source": "V1", "target": "V2", "kind": "assignment", "evidence": [{**ref, "operation": "cvtColor"}]},
        {"source": "V2", "target": "A1", "kind": "write_candidate", "evidence": [{**ref, "operation": "imwrite"}]},
    ], "connected_item_ids": ["V1", "V2", "A1"], "isolated_item_ids": []}
    view, groups = compose_view(lineage, [
        {"title": "Parameters", "description": "Input variables", "item_ids": ["V1"]},
        {"title": "State 1", "description": "Local state", "item_ids": ["V2"]},
    ])
    return {"focal_function_id": "app.py::process@1", "method": "deterministic_fallback",
            "grouping_diagnostics": {"status": "fallback"}, "lineage": lineage, "groups": groups,
            "overview_nodes": [asdict(n) for n in view.nodes], "overview_edges": [asdict(e) for e in view.edges]}


def valid_labels(model):
    return {"labels": [[g["id"], "Frame data", "Frame data from observed source variables."]
                       for g in local_groups(model)]}


def failed_quality(stage="render_artifacts"):
    return {"status": "failed", "issues": [
        {"severity": "error", "stage": stage, "code": "invalid_render_artifact", "message": "test"}]}


class RecoveryTests(unittest.TestCase):
    def test_empty_class_diagram_is_expected_skip_even_online(self):
        with TemporaryDirectory() as tmp:
            state = PipelineState(PipelineConfig("fixture", Path(tmp), "fixture"))
            state.config.diagrams.mkdir()
            source = state.config.diagrams / "class_0.mmd"
            source.write_text("classDiagram\n")
            state.analysis = SimpleNamespace(all_classes=[])
            state.structural_paths = [source]
            renderer = Mock()
            with patch.dict(sys.modules, {"src.ai.mmd_renderer": SimpleNamespace(MmdRenderer=renderer)}), redirect_stdout(io.StringIO()):
                render_legacy_structural(state)
                renderer.assert_not_called()
            self.assertEqual(state.structural_manifest["render_results"][0]["reason"], "no_classes")
            self.assertEqual(state.partial_reasons, [])
            self.assertTrue(source.exists())

    def test_missing_class_source_is_not_hidden_by_skip(self):
        with TemporaryDirectory() as tmp:
            state = PipelineState(PipelineConfig("fixture", Path(tmp), "fixture"))
            state.analysis = SimpleNamespace(all_classes=[])
            state.structural_paths = [state.config.diagrams / "class_0.mmd"]
            with redirect_stdout(io.StringIO()):
                render_legacy_structural(state)
            self.assertEqual(state.structural_manifest["render_results"][0]["reason"], "missing_source")
            self.assertTrue(state.partial_reasons)

    def test_class_diagram_with_classes_still_renders(self):
        with TemporaryDirectory() as tmp:
            state = PipelineState(PipelineConfig("fixture", Path(tmp), "fixture"))
            state.config.diagrams.mkdir()
            source = state.config.diagrams / "class_0.mmd"
            source.write_text("classDiagram\nclass Worker")
            png = source.with_suffix(".png")
            png.touch()
            state.analysis = SimpleNamespace(all_classes=[object()])
            state.structural_paths = [source]
            renderer = Mock()
            with patch.dict(sys.modules, {"src.ai.mmd_renderer": SimpleNamespace(MmdRenderer=renderer)}), redirect_stdout(io.StringIO()):
                renderer.return_value.render_file.return_value = ("success", png)
                render_legacy_structural(state)
                renderer.return_value.render_file.assert_called_once_with(source)
            self.assertEqual(state.structural_manifest["render_results"][0]["status"], "success")

    def test_refinement_preserves_lineage_edges_members_and_external_artifacts(self):
        original = make_model()
        before = deepcopy(original)
        candidate, _ = apply_group_labels(original, valid_labels(original))
        self.assertEqual(original, before)
        self.assertEqual(candidate["method"], "deterministic_fallback")
        self.assertEqual(candidate["lineage"], before["lineage"])
        self.assertEqual(candidate["overview_edges"], before["overview_edges"])
        self.assertEqual(candidate["groups"][-1], before["groups"][-1])
        self.assertEqual(candidate["overview_nodes"][-1], before["overview_nodes"][-1])
        self.assertEqual([g["item_ids"] for g in candidate["groups"]],
                         [g["item_ids"] for g in before["groups"]])
        self.assertEqual(candidate["overview_nodes"][0]["title"], "Frame data")

    def test_unknown_duplicate_missing_or_markup_labels_rejected(self):
        original = make_model()
        rows = valid_labels(original)["labels"]
        for invalid in [rows[:1], rows + rows[:1], rows + [["D3", "Fake", "Fake"]],
                        [[rows[0][0], "<img>", "Bad"], rows[1]],
                        [[rows[0][0], "X" * 51, "Bad"], rows[1]]]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                apply_group_labels(original, {"labels": invalid})

    def test_refinement_budget_and_offline(self):
        for offline, budget in [(True, 1), (False, 0)]:
            state = PipelineState(PipelineConfig("fixture", Path("unused"), "fixture",
                                                 offline=offline, max_refinement_calls=budget),
                                  dataflow=make_model())
            self.assertFalse(needs_dataflow_refinement(state))
        state = PipelineState(PipelineConfig("fixture", Path("unused"), "fixture"), dataflow=make_model())
        state.dataflow["method"] = "llm_semantic_grouping"
        self.assertFalse(needs_dataflow_refinement(state))

    def test_accepted_refinement_updates_json_and_preview_once(self):
        with TemporaryDirectory() as tmp:
            state = PipelineState(PipelineConfig("fixture", Path(tmp), "fixture"), dataflow=make_model())
            with patch("src.pipeline_recovery.request_labels", return_value=valid_labels(state.dataflow)) as request, redirect_stdout(io.StringIO()):
                refine_dataflow(state)
                with self.assertRaises(RuntimeError):
                    refine_dataflow(state)
                request.assert_called_once()
            self.assertEqual(state.recovery_events[0]["status"], "accepted")
            self.assertEqual(state.semantic_refinement_attempts, 1)
            saved = json.loads((state.config.codemap / "dataflow_model.json").read_text())
            self.assertEqual(saved, state.dataflow)
            self.assertTrue((state.config.codemap / "dataflow_preview" / "data_flow.mmd").exists())

    def test_failed_refinement_does_not_modify_model(self):
        with TemporaryDirectory() as tmp:
            state = PipelineState(PipelineConfig("fixture", Path(tmp), "fixture"), dataflow=make_model())
            before = deepcopy(state.dataflow)
            with patch("src.pipeline_recovery.request_labels", side_effect=ValueError("private raw provider details")), redirect_stdout(io.StringIO()):
                refine_dataflow(state)
            self.assertEqual(state.dataflow, before)
            self.assertFalse(needs_dataflow_refinement(state))
            self.assertEqual(state.recovery_events[0]["status"], "rejected")
            self.assertNotIn("private raw provider details", str(state.recovery_events))

    def test_render_route_requires_only_render_errors_and_budget(self):
        state = PipelineState(PipelineConfig("fixture", Path("unused"), "fixture"),
                              view_plan={"views": []}, quality=failed_quality())
        self.assertTrue(needs_render_recovery(state))
        state.quality["issues"].append({"severity": "error", "stage": "dataflow_model"})
        self.assertFalse(needs_render_recovery(state))
        state.quality = {"status": "passed_with_warnings", "issues": []}
        self.assertFalse(needs_render_recovery(state))
        state.quality = failed_quality()
        state.render_recovery_attempts = 1
        self.assertFalse(needs_render_recovery(state))

    def test_failed_render_recovery_retains_failed_gate(self):
        with TemporaryDirectory() as tmp:
            state = PipelineState(PipelineConfig("fixture", Path(tmp), "fixture"),
                                  view_plan={"views": []}, quality=failed_quality())
            with patch("src.ai.architecture_renderer.render_architecture", side_effect=OSError("test")), redirect_stdout(io.StringIO()):
                recover_render(state)
            self.assertEqual(state.quality["status"], "failed")
            self.assertEqual(state.recovery_events[0]["status"], "failed")
            self.assertFalse(needs_render_recovery(state))


@unittest.skipUnless(graph is not None, "LangGraph required")
class ConditionalGraphTests(unittest.TestCase):
    def test_real_graph_visits_both_optional_nodes_at_most_once(self):
        with TemporaryDirectory() as tmp:
            state = PipelineState(PipelineConfig("fixture", Path(tmp), "fixture"))
            def dataflow(p):
                p.dataflow = make_model()
            def validate(p):
                p.view_plan = {"views": []}
                p.quality = failed_quality()
            overrides = {"dataflow": dataflow, "validate": validate}
            stages = tuple((key, title, overrides.get(key, lambda _: None)) for key, title, _ in STAGES)
            def recovered(p):
                p.quality = {"status": "passed", "issues": []}
            with patch.object(graph, "STAGES", stages), \
                 patch("src.pipeline_recovery.request_labels", return_value=valid_labels(make_model())) as label, \
                 patch("src.ai.architecture_renderer.render_architecture", return_value={"views": []}) as render, \
                 patch("src.pipeline_recovery.stage_validate", side_effect=recovered) as validate_mock, \
                 redirect_stdout(io.StringIO()):
                result = graph.execute_langgraph(state)
            self.assertEqual(result["completed_stages"], [s[0] for s in STAGES])
            self.assertEqual(result["quality_status"], "passed")
            self.assertEqual(len(state.stage_trace), 16)
            self.assertEqual([e["stage"] for e in state.recovery_events], ["refine_dataflow", "recover_render"])
            label.assert_called_once()
            render.assert_called_once()
            validate_mock.assert_called_once()

    @unittest.skipUnless(shutil.which("dot"), "Graphviz required")
    def test_real_offline_graph_recovers_corrupt_png_without_reingestion(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "app.py"
            source.write_text("def process(value):\n    result = value + 1\n    return result\n")
            cfg = PipelineConfig(str(source), root / "run", "fixture", offline=True, focus="process")
            ensure_fresh_outputs(cfg, explicit_output=True)
            state = PipelineState(cfg)
            original_render = next(fn for key, _, fn in STAGES if key == "render")
            def corrupt_render(p):
                original_render(p)
                next(cfg.architecture.glob("*.png")).write_bytes(b"broken PNG")
            stages = tuple((key, title, corrupt_render if key == "render" else fn) for key, title, fn in STAGES)
            with patch.object(graph, "STAGES", stages), \
                 patch("src.pipeline_recovery.request_labels") as label, redirect_stdout(io.StringIO()):
                result = graph.execute_langgraph(state)
            label.assert_not_called()
            self.assertEqual(result["completed_stages"], [s[0] for s in STAGES])
            self.assertEqual(state.render_recovery_attempts, 1)
            self.assertEqual(state.recovery_events[0]["status"], "recovered")
            self.assertNotEqual(state.quality["status"], "failed")
            self.assertEqual(len([t for t in state.stage_trace if t["stage"] == "ingest"]), 1)
            self.assertTrue((cfg.codemap / "quality_report_before_recovery.json").exists())


if __name__ == "__main__":
    unittest.main()

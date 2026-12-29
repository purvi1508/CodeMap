"""LangGraph engine tests; existing architecture stages remain unchanged."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.architecture_pipeline import (
    PipelineConfig, PipelineState, STAGES, ensure_fresh_outputs,
    execute_stage, run_pipeline,
)

try:
    from src.langgraph_pipeline import build_graph, execute_langgraph, progress
    LANGGRAPH_INSTALLED = True
except ModuleNotFoundError as exc:
    if exc.name != "langgraph":
        raise
    LANGGRAPH_INSTALLED = False


class SharedExecutorTests(unittest.TestCase):
    def test_failed_stage_records_diagnostics(self):
        state = PipelineState(PipelineConfig("fixture", Path("unused"), "fixture"))
        def fail(_):
            raise RuntimeError("intentional test failure")
        with redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
            execute_stage(state, 1, "test", "Test", fail, total=1)
        self.assertEqual(state.current_stage, "test")
        self.assertEqual(state.completed_stages, [])
        self.assertEqual(state.stage_trace[0]["status"], "failed")

    def test_duplicate_stage_is_rejected(self):
        state = PipelineState(PipelineConfig("fixture", Path("unused"), "fixture"))
        with redirect_stdout(io.StringIO()):
            execute_stage(state, 1, "test", "Test", lambda _: None, total=1)
            with self.assertRaisesRegex(RuntimeError, "already completed"):
                execute_stage(state, 1, "test", "Test", lambda _: None, total=1)


@unittest.skipUnless(LANGGRAPH_INSTALLED, "Install langgraph>=1,<2 to run graph tests")
class GraphEngineTests(unittest.TestCase):
    def make_state(self, base):
        return PipelineState(PipelineConfig("fixture", Path(base), "fixture", offline=True))

    def test_compiled_graph_contains_every_stage(self):
        g = build_graph().get_graph()
        keys = [stage[0] for stage in STAGES]
        self.assertSetEqual(set(g.nodes), set(keys) | {"__start__", "__end__", "refine_dataflow", "recover_render"})
        expected = set(zip(["__start__"] + keys, keys + ["__end__"]))
        expected |= {("dataflow", "refine_dataflow"), ("refine_dataflow", "deployment"),
                     ("validate", "recover_render"), ("recover_render", "__end__")}
        self.assertSetEqual({(e.source, e.target) for e in g.edges}, expected)

    def test_graph_runs_nodes_once_in_order_and_exports_metadata(self):
        with TemporaryDirectory() as tmp:
            state = self.make_state(tmp)
            called = []
            stages = tuple((key, key.upper(), lambda p, k=key: called.append(k))
                           for key in ("first", "second", "third"))
            with redirect_stdout(io.StringIO()):
                result = execute_langgraph(state, stages=stages)
            self.assertEqual(called, ["first", "second", "third"])
            self.assertEqual(result["completed_stages"], called)
            self.assertEqual(state.completed_stages, called)
            self.assertIsNone(state.current_stage)
            self.assertTrue((state.config.codemap / "pipeline_graph.mmd").exists())
            report = json.loads((state.config.codemap / "graph_execution.json").read_text())
            self.assertTrue(report["completed"])
            self.assertFalse(report["durable_resume_supported"])
            self.assertEqual(len(report["stage_trace"]), 3)
            self.assertEqual(report["state"], progress(state))

    def test_failed_graph_stops_without_repeating_or_run_later_nodes(self):
        with TemporaryDirectory() as tmp:
            state = self.make_state(tmp)
            calls = []
            def fail(_):
                calls.append("fail")
                raise ValueError("synthetic failure")
            stages = (("first", "First", lambda _: calls.append("first")),
                      ("fail", "Fail", fail),
                      ("never", "Never", lambda _: calls.append("never")))
            with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                execute_langgraph(state, stages=stages)
            self.assertEqual(calls, ["first", "fail"])
            self.assertEqual(state.completed_stages, ["first"])
            self.assertEqual(state.current_stage, "fail")
            report = json.loads((state.config.codemap / "graph_execution.json").read_text())
            self.assertFalse(report["completed"])
            self.assertEqual(report["stopped_at_stage"], "fail")
            self.assertEqual(report["stage_trace"][-1]["status"], "failed")

    def test_rejects_resuming_in_memory_state(self):
        with TemporaryDirectory() as tmp:
            state = self.make_state(tmp)
            state.completed_stages.append("ingest")
            with self.assertRaisesRegex(ValueError, "fresh run"):
                execute_langgraph(state)

    @unittest.skipUnless(shutil.which("dot"), "Graphviz dot required")
    def test_full_graph_pipeline_offline_uses_single_ingestion(self):
        from src.ingest import CodeIngestor
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            source.mkdir()
            (source / "cli.py").write_text(
                "import argparse\nfrom worker import process\ndef main():\n"
                "    return process('input.mp4', 'out.png')\n"
                "if __name__ == '__main__':\n    main()\n")
            (source / "worker.py").write_text(
                "import cv2\ndef process(source, dest):\n"
                "    cap = cv2.VideoCapture(source)\n    ok, frame = cap.read()\n"
                "    if ok:\n        cv2.imwrite(dest, frame)\n")
            (source / "Dockerfile").write_text("FROM python:3.12\n")
            (source / "docker-compose.yml").write_text(
                "services:\n  app:\n    build: .\n    depends_on: [store]\n  store:\n    image: redis:7\n")
            config = PipelineConfig(str(source), root / "run", "fixture", offline=True, focus="process")
            ensure_fresh_outputs(config, explicit_output=True)
            original = CodeIngestor.ingest
            with patch.object(CodeIngestor, "ingest", autospec=True, side_effect=original) as ingest, redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config, engine="langgraph"), 0)
                self.assertEqual(ingest.call_count, 1)
            report = json.loads((config.codemap / "pipeline_report.json").read_text())
            quality = json.loads((config.codemap / "quality_report.json").read_text())
            usage = json.loads((config.codemap / "usage_report.json").read_text())
            self.assertEqual(report["engine"], "langgraph")
            self.assertEqual(report["completed_stages"], [s[0] for s in STAGES])
            self.assertEqual(len(report["stage_trace"]), 14)
            self.assertIn(quality["status"], {"passed", "passed_with_warnings"})
            self.assertEqual(report["rendered_architecture_pngs"], 6)
            self.assertEqual(usage["attempted_calls"], 0)
            self.assertEqual(usage["engine"], "langgraph")


if __name__ == "__main__":
    unittest.main()

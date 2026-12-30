"""Checkpoint regression tests: no live provider calls."""
from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.architecture_pipeline import (
    PipelineConfig, PipelineState, STAGES, ensure_fresh_outputs, run_pipeline, save_json,
)
from src.pipeline_checkpoint import CheckpointStore, DIRECTORY, safe_relative
try:
    from src import langgraph_pipeline as graph
except ModuleNotFoundError as exc:
    if exc.name != "langgraph":
        raise
    graph = None


def make_config(root):
    source = root / "project"
    source.mkdir()
    (source / "app.py").write_text(
        "def process(value):\n    result = value + 1\n    return result\n")
    return PipelineConfig(str(source), root / "run", "checkpoint-fixture",
                          offline=True, focus="process")


def manifest(config):
    return json.loads((config.output_root / DIRECTORY / "latest.json").read_text())["payload"]


def override_stages(**overrides):
    return tuple((key, title, overrides.get(key, fn)) for key, title, fn in STAGES)


class CheckpointStoreTests(unittest.TestCase):
    def test_initial_checkpoint_and_lock(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            with CheckpointStore(config).locked() as store:
                store.commit(PipelineState(config))
                with self.assertRaisesRegex(RuntimeError, "owns this run"):
                    with CheckpointStore(config, resume=True).locked():
                        self.fail("Second lock should not be acquired")
            with CheckpointStore(config, resume=True).locked() as store:
                with redirect_stdout(io.StringIO()):
                    restored = store.restore()
                self.assertEqual(restored.completed_stages, [])
                self.assertIsNone(restored.ingestion)

    def test_malformed_manifest_and_unsafe_paths_refused(self):
        for path in ("../escape", "/etc/passwd", "codemap/../../outside", "other/file",
                     "codemap//file", "codemap", "diagrams\\evil"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                safe_relative(path)
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            with CheckpointStore(config).locked() as store:
                store.commit(PipelineState(config))
                envelope = json.loads(store.manifest.read_text())
                envelope["payload"]["state"]["warnings"] = ["unexpected change"]
                store.manifest.write_text(json.dumps(envelope))
            with CheckpointStore(config, resume=True).locked() as store:
                with self.assertRaisesRegex(ValueError, "integrity"):
                    store.restore()

    def test_config_change_refused_and_output_preserved(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            with CheckpointStore(config).locked() as store:
                store.commit(PipelineState(config))
            marker = config.codemap / "uncommitted.txt"
            marker.write_text("preserve")
            changed = replace(config, focus="another_function")
            with CheckpointStore(changed, resume=True).locked() as store:
                with self.assertRaisesRegex(ValueError, "configuration"):
                    store.restore()
            self.assertEqual(marker.read_text(), "preserve")

    def test_blob_corruption_refused_without_touching_outputs(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            marker = config.codemap / "example.json"
            with CheckpointStore(config).locked() as store:
                marker.write_text("original")
                store.commit(PipelineState(config))
                sha = manifest(config)["artifacts"]["codemap/example.json"]
                (store.blobs / sha).write_text("corrupted blob")
            marker.write_text("user modification")
            with CheckpointStore(config, resume=True).locked() as store:
                with self.assertRaisesRegex(ValueError, "artifact integrity"):
                    store.restore()
            self.assertEqual(marker.read_text(), "user modification")

    def test_checkpointing_does_not_save_raw_ingested_source_or_environment(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            path = Path(config.source) / "app.py"
            path.write_text("def process(value):\n    # UNIQUE_RAW_SOURCE_MARKER\n    return value\n")
            ensure_fresh_outputs(config, explicit_output=True)
            from src.ingest import CodeIngestor
            state = PipelineState(config, ingestion=CodeIngestor().ingest(config.source),
                                  completed_stages=["ingest"], stage_trace=[
                                      {"stage":"ingest", "status":"completed", "elapsed_seconds":0}])
            with patch.dict("os.environ", {"OPENAI_API_KEY":"UNIQUE_API_KEY_MARKER"}):
                with CheckpointStore(config).locked() as store:
                    store.commit(state)
                    raw = store.manifest.read_text()
            self.assertNotIn("UNIQUE_RAW_SOURCE_MARKER", raw)
            self.assertNotIn("UNIQUE_API_KEY_MARKER", raw)
            self.assertIn('"identity"', raw)

    def test_source_change_refused(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            from src.ingest import CodeIngestor
            state = PipelineState(config, ingestion=CodeIngestor().ingest(config.source),
                                  completed_stages=["ingest"], stage_trace=[
                                      {"stage":"ingest", "status":"completed", "elapsed_seconds":0}])
            with CheckpointStore(config).locked() as store:
                store.commit(state)
            marker = config.codemap / "uncommitted.txt"
            marker.write_text("preserve")
            (Path(config.source) / "app.py").write_text("def process(value):\n    return 123\n")
            with CheckpointStore(config, resume=True).locked() as store:
                with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "snapshot changed"):
                    store.restore()
            self.assertEqual(marker.read_text(), "preserve")

    def test_checkpoint_refuses_output_inside_local_source(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            config = replace(config, output_root=Path(config.source) / "run")
            with self.assertRaisesRegex(ValueError, "outside the local source"):
                with CheckpointStore(config).locked():
                    self.fail("Output could contaminate source fingerprint")


@unittest.skipUnless(graph is not None and shutil.which("dot"), "LangGraph and Graphviz required")
class CheckpointGraphTests(unittest.TestCase):
    def test_interruption_resumes_without_repeating_completed_summary_stage(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            called = []
            # Simulate a paid summary stage with a real saved JSON. No
            # provider is needed for testing the exactly-once boundary.
            def summaries(state):
                called.append("paid_summary")
                state.summaries_path = state.config.codemap / "function_llm_summaries.json"
                save_json(state.summaries_path, {})
                state.summary_coverage = {"mode": "simulated", "expected": 1, "valid": 1, "missing": 0}
            def interrupt(state):
                # A completed artifact is damaged by an uncommitted stage.
                state.summaries_path.write_text("broken uncommitted output")
                (state.config.codemap / "incomplete.json").write_text("partial")
                raise KeyboardInterrupt()
            actual = override_stages(summaries=summaries, profile=interrupt)
            with patch.object(graph, "STAGES", actual), redirect_stdout(io.StringIO()):
                result = run_pipeline(config, engine="langgraph", checkpoint=True)
            self.assertEqual(result, 130)
            self.assertEqual(manifest(config)["state"]["completed_stages"][-1], "evidence")
            self.assertEqual(called, ["paid_summary"])
            self.assertTrue((config.codemap / "incomplete.json").exists())
            # Fresh PipelineState; all prior JSON is restored from committed
            # blobs, not whatever partial writes remained after interruption.
            with patch.object(graph, "STAGES", override_stages(summaries=summaries)), redirect_stdout(io.StringIO()):
                result = run_pipeline(config, engine="langgraph", resume=True)
            self.assertEqual(result, 0)
            self.assertEqual(called, ["paid_summary"])
            self.assertEqual(json.loads((config.codemap / "function_llm_summaries.json").read_text()), {})
            self.assertFalse((config.codemap / "incomplete.json").exists())
            self.assertTrue(list((config.output_root / DIRECTORY / "previous-attempts").glob("*/codemap/incomplete.json")))
            execution = json.loads((config.codemap / "graph_execution.json").read_text())
            self.assertEqual(execution["entry_node"], "profile")
            self.assertEqual(len(execution["resumed_stages"]), 5)  # evidence is now before patterns
            self.assertEqual(len(execution["state"]["completed_stages"]), 14)
            self.assertEqual(len(execution["stage_trace"]), 14)
            self.assertTrue(execution["durable_resume_supported"])
            self.assertEqual(manifest(config)["state"]["completed_stages"][-1], "validate")

    def test_resume_after_completed_graph_is_noop(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config, engine="langgraph", checkpoint=True), 0)
            fail = lambda _: self.fail("Already-completed core node was repeated")
            stages = tuple((key, title, fail) for key, title, _ in STAGES)
            with patch.object(graph, "STAGES", stages), redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config, engine="langgraph", resume=True), 0)
            execution = json.loads((config.codemap / "graph_execution.json").read_text())
            self.assertEqual(execution["entry_node"], "__end__")
            self.assertEqual(len(execution["resumed_stages"]), 14)

    def test_uncommitted_stage_failure_after_render_retries_only_validation(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            def fail(_):
                raise RuntimeError("simulated process failure")
            with patch.object(graph, "STAGES", override_stages(validate=fail)), redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config, engine="langgraph", checkpoint=True), 1)
            self.assertEqual(manifest(config)["state"]["completed_stages"][-1], "render")
            initial_pngs = {p.name: p.read_bytes() for p in config.architecture.glob("*.png")}
            self.assertTrue(initial_pngs)
            with patch.object(graph, "STAGES", override_stages(render=fail)), redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config, engine="langgraph", resume=True), 0)
            self.assertEqual(initial_pngs, {p.name: p.read_bytes() for p in config.architecture.glob("*.png")})
            execution = json.loads((config.codemap / "graph_execution.json").read_text())
            self.assertEqual(execution["entry_node"], "validate")


    def test_resume_enters_render_recovery_after_committed_validation(self):
        with TemporaryDirectory() as tmp:
            config = make_config(Path(tmp))
            ensure_fresh_outputs(config, explicit_output=True)
            original = next(fn for key, _, fn in STAGES if key == "render")
            def corrupt(state):
                original(state)
                next(config.architecture.glob("*.png")).write_bytes(b"corrupted image")
            def interrupt(_):
                raise KeyboardInterrupt()
            with patch.object(graph, "STAGES", override_stages(render=corrupt)), \
                 patch.object(graph, "recover_render", side_effect=interrupt), redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config, engine="langgraph", checkpoint=True), 130)
            last = manifest(config)["state"]
            self.assertEqual(last["completed_stages"][-1], "validate")
            self.assertEqual(last["quality"]["status"], "failed")
            self.assertEqual(last["render_recovery_attempts"], 0)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config, engine="langgraph", resume=True), 0)
            report = json.loads((config.codemap / "graph_execution.json").read_text())
            self.assertEqual(report["entry_node"], "recover_render")
            self.assertEqual(report["state"]["render_recovery_attempts"], 1)
            self.assertEqual(report["state"]["recovery_events"][-1]["status"], "recovered")


if __name__ == "__main__":
    unittest.main()

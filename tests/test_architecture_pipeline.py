"""Integration tests for setup.py and its reusable sequential stage runner."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from src.architecture_pipeline import (
    PipelineConfig, PipelineState, STAGES, ensure_fresh_outputs,
    outcome, output_token_budget, run_pipeline,
)


class PipelineTests(unittest.TestCase):
    def test_scoped_llm_budget_restores_values_on_error(self):
        with patch.dict(os.environ, {"LLM_MAX_OUTPUT_TOKENS": "2500"}):
            with self.assertRaisesRegex(RuntimeError, "test"):
                with output_token_budget(4000):
                    self.assertEqual(os.environ["LLM_MAX_OUTPUT_TOKENS"], "4000")
                    raise RuntimeError("test")
            self.assertEqual(os.environ["LLM_MAX_OUTPUT_TOKENS"], "2500")

    def test_scoped_llm_budget_removes_new_variable(self):
        with patch.dict(os.environ, {}, clear=True):
            with output_token_budget(4000):
                self.assertEqual(os.environ["LLM_MAX_OUTPUT_TOKENS"], "4000")
            self.assertNotIn("LLM_MAX_OUTPUT_TOKENS", os.environ)

    def test_explicit_nonempty_output_is_rejected_without_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            marker = root / "old.txt"
            marker.write_text("keep")
            cfg = PipelineConfig("example", root, "example")
            with self.assertRaisesRegex(ValueError, "empty output"):
                ensure_fresh_outputs(cfg, explicit_output=True)
            self.assertEqual(marker.read_text(), "keep")
            self.assertFalse(cfg.codemap.exists())

    def test_legacy_default_output_rejects_stale_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cfg = PipelineConfig("example", root, "example")
            cfg.codemap.mkdir()
            marker = cfg.codemap / "quality_report.json"
            marker.write_text("old")
            with self.assertRaisesRegex(ValueError, "fresh"):
                ensure_fresh_outputs(cfg, explicit_output=False)
            self.assertEqual(marker.read_text(), "old")

    def test_stage_sequence_is_unique_and_ordered(self):
        keys = [s[0] for s in STAGES]
        self.assertEqual(len(keys), 14)
        self.assertEqual(len(set(keys)), 14)
        self.assertEqual(keys[0], "ingest")
        self.assertEqual(keys[-2:], ["render", "validate"])

    def test_warning_and_strict_exit_codes(self):
        cfg = PipelineConfig("example", Path("unused"), "example")
        state = PipelineState(cfg, quality={"status": "passed_with_warnings"})
        self.assertEqual(outcome(state), ("success_with_warnings", 0))
        strict = PipelineState(PipelineConfig("example", Path("unused"), "example", strict=True),
                               quality={"status": "passed_with_warnings"})
        self.assertEqual(outcome(strict), ("success_with_warnings", 1))
        state.partial_reasons.append("summary unavailable")
        self.assertEqual(outcome(state), ("partial", 1))
        state.quality = {"status": "failed"}
        self.assertEqual(outcome(state), ("failed", 1))

    @unittest.skipUnless(shutil.which("dot"), "Graphviz dot required")
    def test_offline_full_pipeline_with_declared_deployment(self):
        from src.ingest import CodeIngestor
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source = base / "source"
            source.mkdir()
            (source / "cli.py").write_text(
                "import argparse\nfrom engine import process\ndef main():\n"
                "    return process('video.mp4', 'frame.png')\n"
                "if __name__ == '__main__':\n    main()\n")
            (source / "engine.py").write_text(
                "import cv2\nfrom helpers import transform\n"
                "def process(source, dest):\n    cap = cv2.VideoCapture(source)\n"
                "    frames = []\n    for i in range(5):\n        ok, frame = cap.read()\n"
                "        if not ok:\n            break\n        gray = transform(frame)\n"
                "        frames.append(gray)\n    if frames:\n        cv2.imwrite(dest, frames[0])\n")
            (source / "helpers.py").write_text("import cv2\ndef transform(frame):\n    return cv2.cvtColor(frame, 1)\n")
            (source / "Dockerfile").write_text("FROM python:3.12\n")
            (source / "docker-compose.yml").write_text(
                "services:\n  app:\n    build: .\n    depends_on: [storage]\n  storage:\n    image: redis:7\n")
            cfg = PipelineConfig(str(source), base / "run", "fixture", offline=True, focus="process")
            ensure_fresh_outputs(cfg, explicit_output=True)
            original = CodeIngestor.ingest
            # Track the real ingestion call; architecture stages must reuse it.
            with patch.object(CodeIngestor, "ingest", autospec=True, side_effect=original) as ingest, redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg), 0)
                self.assertEqual(ingest.call_count, 1)
            report = json.loads((cfg.codemap / "pipeline_report.json").read_text())
            quality = json.loads((cfg.codemap / "quality_report.json").read_text())
            usage = json.loads((cfg.codemap / "usage_report.json").read_text())
            self.assertEqual(len(report["completed_stages"]), 14)
            self.assertIn(quality["status"], {"passed", "passed_with_warnings"})
            self.assertEqual(report["rendered_architecture_pngs"], 6)
            self.assertEqual(usage["attempted_calls"], 0)
            self.assertTrue((cfg.architecture / "deployment_architecture.png").exists())
            self.assertTrue((cfg.diagrams / "class_0.mmd").exists())
            self.assertTrue((cfg.codemap / "function_summary.json").exists())
            self.assertFalse((cfg.codemap / "function_llm_summaries.json").exists())
            pattern_path = cfg.codemap / "pattern_detection.json"

            self.assertTrue(pattern_path.exists())

            pattern_report = json.loads(
                pattern_path.read_text(encoding="utf-8")
            )

            self.assertEqual(
                pattern_report["semantic_review"]["status"],
                "offline",
            )

            self.assertEqual(
                pattern_report["semantic_review"]["attempts"],
                0,
            )

            self.assertEqual(
                pattern_report["validation"]["status"],
                "passed",
            )

    @unittest.skipUnless(shutil.which("dot"), "Graphviz dot required")
    def test_invalid_focus_stops_before_llm_and_saves_usage(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source = base / "example.py"
            source.write_text("def work():\n    return 1\n")
            cfg = PipelineConfig(str(source), base / "run", "fixture", offline=True, focus="missing")
            ensure_fresh_outputs(cfg, explicit_output=True)
            with redirect_stdout(io.StringIO()):
                code = run_pipeline(cfg)
            self.assertEqual(code, 1)
            report = json.loads((cfg.codemap / "pipeline_report.json").read_text())
            self.assertEqual(report["pipeline_status"], "failed")
            self.assertEqual(report["stopped_at_stage"], "analyze")
            self.assertNotIn("summaries", report["completed_stages"])
            self.assertTrue((cfg.codemap / "usage_report.json").exists())


if __name__ == "__main__":
    unittest.main()

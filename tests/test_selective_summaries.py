import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from src.architecture_pipeline import PipelineConfig, PipelineState, stage_summaries, stage_evidence
from test_function_selection import fn

VALID = {"purpose":"process", "inputs":"input", "outputs":"output", "notes":"source-based"}

class FakeSummarizer:
    seen = []
    behavior = "success"
    def __init__(self, batch_size):
        self.batch_size = batch_size
    def _build_context(self, f):
        return f
    def plan_batches(self, contexts):
        return [contexts], []
    def summarize(self, analysis, output_path):
        type(self).seen = [f.function_id for f in analysis.all_functions]
        records = {i: VALID for i in self.seen}
        if self.behavior == "partial":
            output_path.write_text(json.dumps({self.seen[0]: VALID}))
            raise FileNotFoundError("later batch failure")
        if self.behavior == "invalid":
            records[self.seen[0]] = "ERROR"
            records["unrequested"] = VALID
        output_path.write_text(json.dumps(records))
        return records

class StageTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.functions = [fn(f"f{i}") for i in range(113)]
        self.module = ModuleType("src.ai")
        self.module.FunctionSummarizer = FakeSummarizer
        FakeSummarizer.behavior = "success"
        FakeSummarizer.seen = []

    def state(self, **kwargs):
        cfg=PipelineConfig("local", Path(self.temp.name), "test", **kwargs)
        return PipelineState(cfg, analysis=SimpleNamespace(all_functions=self.functions))

    def run_stage(self, state):
        with patch.dict("sys.modules", {"src.ai":self.module}):
            stage_summaries(state)

    def test_live_mock_selected_only_and_full_analysis_untouched(self):
        state=self.state(focus=self.functions[-1].function_id)
        self.run_stage(state)
        self.assertEqual(len(FakeSummarizer.seen),100)
        self.assertIn(self.functions[-1].function_id,FakeSummarizer.seen)
        self.assertEqual(len(state.analysis.all_functions),113)
        self.assertEqual(state.summary_coverage["valid"],100)
        self.assertEqual(state.summary_coverage["missing"],0)
        self.assertEqual(state.summary_coverage["not_selected"],13)
        self.assertFalse(state.partial_reasons)
        self.assertTrue((state.config.codemap/"function_selection.json").is_file())

    def test_offline_no_client(self):
        state=self.state(offline=True)
        self.module.FunctionSummarizer=None
        self.run_stage(state)
        self.assertEqual(FakeSummarizer.seen,[])
        self.assertEqual(state.summary_coverage["selected"],100)
        self.assertEqual(state.summary_coverage["expected"],0)
        self.assertEqual(state.summary_coverage["missing"],0)
        self.assertEqual(state.summary_coverage["not_requested"],113)

    def test_partial_checkpoint_salvaged(self):
        state=self.state(summary_limit=3)
        FakeSummarizer.behavior="partial"
        self.run_stage(state)
        self.assertEqual(state.summary_coverage["valid"],1)
        self.assertEqual(state.summary_coverage["missing"],2)
        self.assertEqual(len(json.loads(state.summaries_path.read_text())),1)
        self.assertTrue(state.partial_reasons)

    def test_invalid_and_extra_filtered(self):
        state=self.state(summary_limit=3)
        FakeSummarizer.behavior="invalid"
        self.run_stage(state)
        self.assertEqual(state.summary_coverage["valid"],2)
        self.assertEqual(state.summary_coverage["missing"],1)
        self.assertNotIn("unrequested", json.loads(state.summaries_path.read_text()))

    def test_exhaustive(self):
        state=self.state(summary_limit=0)
        self.run_stage(state)
        self.assertEqual(len(FakeSummarizer.seen),113)

    def test_invalid_inventory_no_calls(self):
        self.functions.append(self.functions[0])
        state=self.state()
        self.run_stage(state)
        self.assertEqual(FakeSummarizer.seen,[])
        self.assertEqual(state.summary_coverage["mode"],"selection_failed")
        self.assertTrue(state.partial_reasons)

    def test_evidence_marks_omission_and_missing_separately(self):
        state=self.state(summary_limit=3)
        FakeSummarizer.behavior="invalid"
        self.run_stage(state)
        mock_evidence=ModuleType("src.ai.architecture_evidence")
        mock_evidence.build_architecture_evidence=lambda *a,**kw: {
            "functions":[{"id": f.function_id, "summary_status":
                          "matched_by_function_id" if f.function_id in
                          json.loads(state.summaries_path.read_text()) else "missing_or_invalid"}
                         for f in self.functions]}
        with patch.dict("sys.modules", {"src.ai.architecture_evidence":mock_evidence}):
            stage_evidence(state)
        from collections import Counter
        counts=Counter(f["summary_status"] for f in state.evidence["functions"])
        self.assertEqual(counts["not_selected"],110)
        self.assertEqual(counts["missing_or_invalid"],1)
        self.assertEqual(counts["matched_by_function_id"],2)

    def test_cli_default_zero_and_negative(self):
        spec=importlib.util.spec_from_file_location("codemap_cli",Path(__file__).resolve().parents[1]/"setup.py")
        cli=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        self.assertEqual(cli.parse_args([]).summary_limit,100)
        self.assertEqual(cli.parse_args(["--summary-limit","0"]).summary_limit,0)
        with self.assertRaises(SystemExit):
            cli.parse_args(["--summary-limit","-1"])

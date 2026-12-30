"""Real checkpoint regression (offline, no provider calls)."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from src.architecture_pipeline import PipelineConfig, STAGES, ensure_fresh_outputs, run_pipeline
try:
    from src import langgraph_pipeline as graph
except ModuleNotFoundError as exc:
    if exc.name != "langgraph":
        raise
    graph = None


@unittest.skipUnless(graph is not None and shutil.which("dot"), "LangGraph and Graphviz required")
class SelectionCheckpointTests(unittest.TestCase):
    def test_resume_before_summaries_restores_normalized_graph(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/"repo"
            source.mkdir()
            (source/"app.py").write_text("from helpers import compute\ndef main():\n    return compute()\n")
            (source/"helpers.py").write_text("def compute():\n    return 1\n")
            cfg=PipelineConfig(str(source), root/"run", "fixture", offline=True,
                               focus="app.py::main", summary_limit=1)
            ensure_fresh_outputs(cfg, explicit_output=True)
            def interrupted(_):
                raise KeyboardInterrupt()
            stages=tuple((key,title,interrupted if key=="summaries" else fn)
                         for key,title,fn in STAGES)
            with patch.object(graph,"STAGES",stages),redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg,engine="langgraph",checkpoint=True),130)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(cfg,engine="langgraph",resume=True),0)
            selection=json.loads((cfg.codemap/"function_selection.json").read_text())
            self.assertEqual(selection["selected_ids"],["app.py::main@2"])
            self.assertEqual(selection["normalized_matches"],2)
            self.assertTrue(any(f["resolved_fan_in"]==1 for f in selection["functions"]))
            self.assertEqual(selection["not_selected_count"],1)

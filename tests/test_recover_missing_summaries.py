import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from scripts import recover_missing_summaries as script


class RecoveryScriptTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.previous=self.root/"previous"
        self.codemap=self.previous/"codemap"
        self.codemap.mkdir(parents=True)
        self.output=self.root/"recovery"
        self.ids=["a.py::a@1","a.py::b@2"]
        self.write("pipeline_report.json",{"architecture_mode":"python","code_model_fingerprint":"snapshot"})
        self.write("function_selection.json",{"execution_mode":"llm","selected_count":2,"selected_ids":self.ids})
        self.kept={k:"valid" for k in ("purpose","inputs","outputs","notes")}
        self.write("function_llm_summaries.json",{self.ids[0]:self.kept})
        self.model=SimpleNamespace(fingerprint=lambda:"snapshot")

    def write(self,name,data):
        (self.codemap/name).write_text(json.dumps(data))

    def prepare(self):
        with patch.object(script,"ingest_source"),patch.object(script,"build_project_model",return_value=self.model),              patch.object(script,"prepare_python_analysis",return_value=SimpleNamespace(
                 all_functions=[SimpleNamespace(function_id=f) for f in self.ids])):
            return script.prepare("https://github.com/example/repo", self.previous,self.output)

    def test_only_missing_and_no_source_run_changes(self):
        before=(self.codemap/"function_llm_summaries.json").read_bytes()
        ids,kept,missing,fp=self.prepare()
        self.assertEqual(ids,self.ids)
        self.assertEqual(kept,{self.ids[0]:self.kept})
        self.assertEqual([f.function_id for f in missing],[self.ids[1]])
        self.assertEqual(fp,"snapshot")
        self.assertEqual((self.codemap/"function_llm_summaries.json").read_bytes(),before)
        self.assertFalse(self.output.exists())

    def test_snapshot_mismatch_refused(self):
        self.model.fingerprint=lambda:"different"
        with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_inside_previous_refused(self):
        self.output=self.previous/"repair"
        with self.assertRaisesRegex(ValueError,"outside the original run"):
            self.prepare()

    def test_nonempty_refused(self):
        self.output.mkdir()
        (self.output/"existing").write_text("keep")
        with self.assertRaisesRegex(ValueError,"empty output"):
            self.prepare()
        self.assertEqual((self.output/"existing").read_text(),"keep")

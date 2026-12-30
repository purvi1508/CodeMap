import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from scripts.preview_component_hierarchy import merge_recovered
from test_component_model import fixture


class PreviewTests(TestCase):
    def test_snapshot_and_identity(self):
        e,_=fixture()
        summary={k:"valid" for k in ("purpose","inputs","outputs","notes")}
        with TemporaryDirectory() as tmp:
            old=Path(tmp)/"old"; recovery=Path(tmp)/"recovery"
            old.mkdir(); recovery.mkdir()
            def put(folder,name,data):
                (folder/name).write_text(json.dumps(data))
            put(old,"pipeline_report.json",{"code_model_fingerprint":"verified"})
            put(old,"function_selection.json",{"selected_ids":["F1"]})
            put(recovery,"recovery_report.json",{"source_fingerprint":"verified"})
            put(recovery,"function_llm_summaries.json",{"F1":summary})
            self.assertEqual(merge_recovered(e,old,recovery),1)
            self.assertEqual(e["functions"][0]["summary"],summary)
            put(recovery,"recovery_report.json",{"source_fingerprint":"wrong"})
            with self.assertRaisesRegex(ValueError,"snapshot"):
                merge_recovered(e,old,recovery)
            put(recovery,"recovery_report.json",{"source_fingerprint":"verified"})
            put(recovery,"function_llm_summaries.json",{"UNKNOWN":summary})
            with self.assertRaisesRegex(ValueError,"unknown"):
                merge_recovered(e,old,recovery)

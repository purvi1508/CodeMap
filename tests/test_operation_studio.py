import copy
import json
from pathlib import Path
import tempfile
import unittest
import test_operation_scoped_qa as scope
from test_operation_scoped_qa import ROOT, QUESTION
from src.ai.operation_studio import project, render, quality, main
from src.ai.repository_qa import answer, settings, verify
from src.ai.unified_explorer import quality as explorer_quality

class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scope.ScopeTests.setUpClass()
        cls.m = scope.ScopeTests.model
        cls.qa = answer(cls.m, QUESTION, settings(counter="utf8_upper_bound"), operation=ROOT)
        cls.studio = project(cls.m, cls.qa)

    def test_deterministic_and_no_new_requests(self):
        self.assertEqual(self.studio, project(self.m,self.qa))
        self.assertEqual(render(self.studio),render(project(self.m,self.qa)))
        self.assertEqual(quality(self.studio)["additional_llm_requests"],0)
        self.assertFalse(self.studio["runtime_verified"])

    def test_scope_and_qa_association(self):
        self.assertEqual(len(self.studio["operations"]),2)
        a,b=self.studio["operations"]
        self.assertTrue(a["qa"])
        self.assertIsNone(b["qa"])
        for o in (a,b):
            ids={f["function_id"] for f in o["functions"]}
            self.assertTrue(all(n["function_id"] in ids for n in o["data_nodes"].values()))
            self.assertTrue(all(e["function_id"] in ids for e in o["effects"]))
            self.assertTrue(all(e["caller_id"] in ids and e["callee_id"] in ids for e in o["calls"]))

    def test_preserves_individual_paths(self):
        for orig,studio in zip(self.m["operations"],self.studio["operations"]):
            self.assertEqual(orig["data"]["trace_witnesses"],studio["data_paths"])
            self.assertEqual(orig["static_path_witnesses"],studio["call_paths"])
            self.assertEqual(orig["effects"]["input_witnesses"],studio["effect_paths"])

    def test_reject_broken_data_path(self):
        bad=copy.deepcopy(self.m)
        bad["operations"][0]["data"]["trace_witnesses"][0]["end_node"]="unknown"
        with self.assertRaises(ValueError):project(bad)

    def test_reject_out_of_scope_calls(self):
        bad=copy.deepcopy(self.m)
        bad["operations"][0]["call_links"][0]["callee_id"]=bad["operations"][1]["root_function_id"]
        with self.assertRaises(ValueError):project(bad)

    def test_reject_effect_endpoint(self):
        bad=copy.deepcopy(self.m)
        bad["operations"][0]["effects"]["input_witnesses"][0]["input_node"]="unknown"
        with self.assertRaises(ValueError):project(bad)

    def test_gap_retained(self):
        self.assertEqual(self.studio["operations"][1]["data_coverage"]["root_parameter_return_witnesses"],0)
        self.assertFalse(self.studio["operations"][1]["data_paths"])

    def test_safe_inert_payload(self):
        bad=copy.deepcopy(self.studio)
        bad["project"]="</script><script>alert(1)</script>"
        html=render(bad)
        self.assertNotIn(bad["project"],html)
        self.assertIn("connect-src 'none'",html)
        self.assertNotIn("innerHTML",html)
        payload=html.split('<script type="application/json" id="model">',1)[1].split("</script>",1)[0]
        self.assertEqual(json.loads(payload),bad)

    def test_empty_operations(self):
        m=copy.deepcopy(self.m);m["operations"]=[]
        result=project(m)
        self.assertEqual(quality(result)["operations"],0)
        self.assertIn("No expanded operations",render(result))

    def test_cli_build_verify_and_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/"explorer";root.mkdir()
            qa_dir=Path(t)/"qa";qa_dir.mkdir()
            out=Path(t)/"studio"
            (root/"explorer_model.json").write_text(json.dumps(self.m))
            (root/"explorer_quality.json").write_text(json.dumps(explorer_quality(self.m)))
            (qa_dir/"answer.json").write_text(json.dumps(self.qa))
            (qa_dir/"quality.json").write_text(json.dumps(verify(self.m,self.qa)))
            args=["--explorer-dir",str(root),"--qa-dir",str(qa_dir),"--output-dir",str(out)]
            self.assertEqual(main(["build",*args]),0)
            self.assertEqual(main(["verify",*args]),0)
            self.assertEqual(main(["build",*args]),1)
            (out/"operation_studio.html").write_text("tampered")
            self.assertEqual(main(["verify",*args]),1)

if __name__=="__main__":unittest.main()

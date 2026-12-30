"""V2.17 regression tests (uses existing V2.9 source-backed fixture, no live API)."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_unified_explorer import make_fixture
from src.ai.unified_explorer import quality as explorer_quality
from codemap_workspace.path_visualization import (
    model_from_explorer, validate_cfg, render, quality, main,
)
from codemap_workspace.server import Workspace


class PathVisualizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.explorer = make_fixture(True, False)[3]
        cls.eq = explorer_quality(cls.explorer)
        cls.model = model_from_explorer(cls.explorer, cls.eq)

    def test_deterministic_projection(self):
        self.assertEqual(self.model, model_from_explorer(self.explorer, self.eq))
        q = quality(self.model)
        self.assertEqual(q["status"], "passed")
        self.assertEqual(q["additional_llm_requests"], 0)
        self.assertFalse(q["runtime_verified"])
        self.assertFalse(q["semantic_claims_verified"])
        self.assertGreater(q["cfg_nodes"], 0)

    def test_exact_witness_preservation(self):
        for old, op in zip(self.explorer["operations"], self.model["operations"]):
            self.assertEqual(op["call_paths"], old["static_path_witnesses"])
            self.assertEqual(op["data_paths"], old["data"]["trace_witnesses"])
            self.assertEqual(op["effect_paths"], old["effects"]["input_witnesses"])
            self.assertEqual(op["functions"], old["functions"])
            self.assertEqual(op["boundaries"], old["boundaries"])
            self.assertGreater(len(op["data_paths"]), 0)
            self.assertGreater(len(op["effect_paths"]), 0)
            self.assertEqual(op["deployment"], old["deployment"])

    def test_cfg_branches_and_loop(self):
        cfg = {"entry_id":"a","nodes":[{"id":x} for x in "abcd"],
               "edges":[{"source":"a","target":"b","label":"enter"},
                        {"source":"b","target":"c","label":"True"},
                        {"source":"b","target":"d","label":"False"},
                        {"source":"c","target":"b","label":"loop"}],
               "collapsed_region_ids":[]}
        self.assertEqual(validate_cfg(cfg), cfg)
        bad = copy.deepcopy(cfg)
        bad["edges"][1]["target"] = "missing"
        with self.assertRaises(ValueError): validate_cfg(bad)

    def test_cfg_duplicate_and_bad_entry(self):
        for cfg in ({"entry_id":"missing","nodes":[{"id":"x"}],"edges":[]},
                    {"entry_id":"x","nodes":[{"id":"x"},{"id":"x"}],"edges":[]}):
            with self.assertRaises(ValueError): validate_cfg(cfg)

    def test_bad_witness(self):
        bad = copy.deepcopy(self.explorer)
        bad["operations"][0]["data"]["trace_witnesses"][0]["end_node"] = "missing"
        with self.assertRaises((ValueError, KeyError)): model_from_explorer(bad)

    def test_bad_call_anchor(self):
        bad = copy.deepcopy(self.explorer)
        bad["operations"][0]["call_links"][0]["source_anchor"]["node_ids"] = ["missing"]
        with self.assertRaises(ValueError): model_from_explorer(bad)

    def test_bad_quality(self):
        bad = copy.deepcopy(self.eq)
        bad["status"] = "failed"
        with self.assertRaises(ValueError): model_from_explorer(self.explorer, bad)

    def test_empty_operations(self):
        m = copy.deepcopy(self.explorer)
        m["operations"] = []
        result = model_from_explorer(m)
        self.assertEqual(quality(result)["operations"], 0)

    def test_inert_payload(self):
        m = copy.deepcopy(self.model)
        m["project"] = "</script><script>alert(1)</script>&"
        h = render(m)
        self.assertNotIn(m["project"], h)
        payload = h.split('<script id="data" type="application/json">',1)[1].split("</script>",1)[0]
        self.assertEqual(json.loads(payload),m)
        self.assertIn("connect-src 'none'", h)
        self.assertNotIn("innerHTML", h)

    def test_cli_build_verify_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)/"explorer"
            root.mkdir()
            out = Path(td)/"view"
            (root/"explorer_model.json").write_text(json.dumps(self.explorer))
            (root/"explorer_quality.json").write_text(json.dumps(self.eq))
            args = ["--explorer-dir",str(root),"--output-dir",str(out)]
            self.assertEqual(main(["build",*args]),0)
            self.assertEqual(main(["verify",*args]),0)
            (out/"path_explorer.html").write_text("tampered")
            self.assertEqual(main(["verify",*args]),1)

    def test_workspace_checkpoint_report(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td).resolve()
            w = Workspace(t/"runs", t)
            run = w.runs/"sample"
            e = run/"explorer"
            e.mkdir(parents=True)
            (e/"explorer_model.json").write_text(json.dumps(self.explorer))
            (e/"explorer_quality.json").write_text(json.dumps(self.eq))
            files = {x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in e.iterdir()}
            stages = ["baseline","knowledge","resolution","journeys","dataflow",
                      "effects","infrastructure","semantic","explorer"]
            rows = [{"stage":s,"quality":"passed","seconds":0,"files":files if s=="explorer" else {}}
                    for s in stages]
            (run/"pipeline_manifest.json").write_text(json.dumps({
                "schema":"2.15","config":{"output":str(run)},"completed":rows}))
            self.assertEqual(w.report("sample","paths"),render(self.model).encode())
            (e/"explorer_quality.json").write_text("{}")
            with self.assertRaises(ValueError):w.report("sample","paths")

    @unittest.skipUnless(shutil.which("node"),"Node.js not installed")
    def test_interactive_dom_handlers(self):
        script = Path(__file__).with_name("path_ui_smoke.cjs")
        ui = Path(__file__).resolve().parents[1]/"codemap_workspace"/"path_view.js"
        with tempfile.TemporaryDirectory() as td:
            model = Path(td)/"model.json"
            model.write_text(json.dumps(self.model))
            subprocess.run(["node",str(script),str(model),str(ui)],check=True)

    @unittest.skipUnless(shutil.which("node"),"Node.js not installed")
    def test_javascript_witness_and_graph_layout(self):
        path = Path(__file__).resolve().parents[1]/"codemap_workspace"/"path_view.js"
        js = """
const assert=require('node:assert/strict');
const {levels,witness}=require(process.argv[1]);
const rows=[{id:'a'},{id:'b'},{id:'c'},{id:'d'}];
const es=[{id:'1',source:'a',target:'b'},{id:'2',source:'b',target:'c'},
{id:'3',source:'c',target:'b'}];
const map=new Map(es.map(e=>[e.id,e]));
assert.deepEqual(witness('a',['1','2','3'],'b',map),['a','b','c','b']);
assert.throws(()=>witness('a',['2'],'c',map));
assert.throws(()=>witness('a',['1'],'c',map));
assert.deepEqual(levels(rows,es,'a').map(x=>x.level),[0,1,2,3]);
"""
        subprocess.run(["node","-e",js,str(path)],check=True)


if __name__ == "__main__":
    unittest.main()

"""V2.16 workspace regression tests; no provider requests."""
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from codemap_workspace.server import Workspace, Handler, artifact, manifest
from http.server import ThreadingHTTPServer


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.runs = self.root / "runs"
        self.src = self.root / "source"
        self.src.mkdir()
        self.ws = Workspace(self.runs, self.root)
        self.run = self.runs / "sample"
        self.run.mkdir()
        self.e = self.run / "explorer"
        self.e.mkdir()
        model = {"graph": {"nodes": [
            {"id":"C","kind":"component","label":"Core","description":"Core code"},
            {"id":"M","kind":"module","label":"main","key":"main.py","component_id":"C"},
            {"id":"F","kind":"function","label":"start","key":"main.py::start@1","component_id":"C"}],
            "component_links":[]}, "coverage":{"functions":1}, "snapshot":{},
            "operations":[{"root_function_key":"main.py::start@1","functions":["F"],
            "static_path_witnesses":[],"data":{"trace_witnesses":[]}}],
            "quality":{"semantic":{"coverage":{}}}}
        (self.e/"explorer_model.json").write_text(json.dumps(model))
        (self.e/"explorer_quality.json").write_text('{"status":"passed"}')
        (self.e/"index.html").write_text("<h1>Fixture</h1>")
        rows=[{"stage":s,"quality":"passed","seconds":1,"files":{}}
              for s in ["baseline","knowledge","resolution","journeys","dataflow","effects","infrastructure","semantic","explorer"]]
        rows[-1]["files"]={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.e.iterdir()}
        self.config={"output":str(self.run),"source":str(self.src),"project_name":"Fixture","live":False}
        (self.run/"pipeline_manifest.json").write_text(json.dumps({"schema":"2.15","status":"passed","config":self.config,"completed":rows}))
        self.server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.workspace=self.ws
        self.server.expected_host="127.0.0.1:"+str(self.server.server_port)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        c.request(method,path,body,headers or {})
        r=c.getresponse(); result=(r.status,r.read(),dict(r.getheaders()));c.close()
        return result

    def test_projection(self):
        d=self.ws.details("sample")
        self.assertEqual(d["components"][0]["modules"],1)
        self.assertEqual(d["operations"][0]["key"],"main.py::start@1")
        self.assertEqual(len(d["symbols"]),2)
        self.assertEqual(self.ws.list_runs()[0]["id"],"sample")

    def test_host(self):
        self.assertEqual(self.request("GET","/api/bootstrap",headers={"Host":"evil.invalid"})[0],403)

    def test_csrf(self):
        self.assertEqual(self.request("POST","/api/jobs","{}",{"Content-Type":"application/json"})[0],403)
        self.assertEqual(self.request("POST","/api/jobs","{}",{"Origin":"http://evil.invalid","X-CodeMap-Token":self.ws.token,"Content-Type":"application/json"})[0],403)

    def test_report_digest_and_sandbox(self):
        status,body,headers=self.request("GET","/report/sample/explorer")
        self.assertEqual(status,200)
        self.assertIn("sandbox allow-scripts",headers["Content-Security-Policy"])
        self.assertIn(b"Fixture",body)
        (self.e/"index.html").write_text("modified")
        self.assertEqual(self.request("GET","/report/sample/explorer")[0],400)

    def test_tampered_model(self):
        (self.e/"explorer_model.json").write_text("{}")
        with self.assertRaises(ValueError):self.ws.details("sample")

    def test_path_scope(self):
        for rid in ("..","../sample","/tmp"):
            with self.assertRaises(ValueError):self.ws.run(rid)
        with self.assertRaises(ValueError):self.ws.source("/etc")
        link=self.runs/"escape";link.symlink_to(self.src)
        with self.assertRaises(ValueError):self.ws.run("escape")

    def test_analysis_command(self):
        with patch("codemap_workspace.server.threading.Thread") as th:
            j=self.ws.start({"kind":"analyze","source":str(self.src),"focus":"main.py::start"})
            args=th.call_args.kwargs["args"][1][0]
            self.assertIn("src.intelligence_pipeline",args)
            self.assertIn("--focus=main.py::start",args)
            self.assertNotIn("--live",args)
            with self.assertRaises(ValueError):self.ws.start({"kind":"analyze","source":str(self.src)})

    def test_action_command(self):
        with patch("codemap_workspace.server.threading.Thread") as th:
            j=self.ws.start({"kind":"qa","run":"sample","question":"--bad","operation":"main.py::start@1"})
            commands=th.call_args.kwargs["args"][1]
            self.assertIn("--question=--bad",commands[0])
            self.assertIn("verify",commands[1])
            self.assertNotIn("--live",commands[0])
            self.assertEqual(j["status"],"queued")

    def test_invalid_kind_and_live_type(self):
        with self.assertRaises(ValueError):self.ws.start({"kind":"shell","run":"sample"})
        with self.assertRaises(ValueError):self.ws.start({"kind":"analyze","source":str(self.src),"live":"false"})

    def test_action_receipt(self):
        a=self.run/"workspace_actions"/"action1";a.mkdir(parents=True)
        data=b"<h1>Report</h1>";(a/"answer.html").write_bytes(data)
        with self.assertRaises(OSError):self.ws.action_report("sample","action1")
        (a/"receipt.json").write_text(json.dumps({"kind":"qa","status":"passed","title":"Question","created":1,"html_sha256":hashlib.sha256(data).hexdigest()}))
        self.assertEqual(self.ws.action_report("sample","action1"),data)
        (a/"answer.html").write_text("changed")
        with self.assertRaises(ValueError):self.ws.action_report("sample","action1")


if __name__ == "__main__":
    unittest.main()

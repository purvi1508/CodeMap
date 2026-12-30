import contextlib
import copy
import importlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

from src.intelligence_pipeline import (
    STAGES, MODULES, SCHEMA, Runner, atomic, command, graph_source, validate_config, main
)

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.out=self.root/"output";self.out.mkdir()
        self.source=self.root/"source";self.source.mkdir()
        self.baseline=self.root/"baseline";self.baseline.mkdir()
        d=self.baseline/"codemap";d.mkdir()
        atomic(d/"architecture_evidence.json",{"snapshot":{"ingested_file_digest":"fixture"}})
        atomic(d/"system_profile.json",{})
        atomic(d/"component_model.json",{})
        atomic(d/"quality_report.json",{"status":"passed"})
        self.cfg={"source":str(self.source),"baseline":str(self.baseline),"output":str(self.out),
            "include_tests":False,"focus":[],"catalog_limit":12,"operation_limit":6,
            "max_hops":6,"max_functions":80,"max_requests":6,"live":False,
            "semantic_cache":None,"project_name":"Fixture"}
        self.m={"schema":SCHEMA,"config":self.cfg,"status":"running","completed":[],
                "active_stage":None,"failure":None}
        self.calls=[]
        self.fail_at=None
        self.warn_at=None
        self.r=Runner(self.cfg,self.m,self.fake,lambda *_:None)
        self.r.save()

    def tearDown(self):
        self.temp.cleanup()

    def fake(self,args,log):
        stage,action=log.stem.rsplit("-",1)
        self.calls.append((stage,action))
        if action=="verify":
            return
        d=self.out/stage;d.mkdir()
        _,q,artifact=MODULES[stage]
        atomic(d/q,{"status":"passed_with_warnings" if stage==self.warn_at else "passed"})
        (d/artifact).write_text("fixture")
        if self.fail_at==stage:
            raise RuntimeError("fixture failure")

    def test_graph_runs_full_order(self):
        self.r.drive("studio");self.r.finish()
        self.assertEqual([r["stage"] for r in self.m["completed"]],list(STAGES))
        self.assertEqual(self.m["status"],"passed")
        self.assertEqual(self.calls,[(s,a) for s in STAGES[1:] for a in ("build","verify")])

    def test_partial_then_resume(self):
        self.r.drive("journeys");self.r.finish()
        self.assertEqual(self.m["status"],"partial")
        self.assertEqual(len(self.m["completed"]),4)
        self.calls.clear()
        self.r.verify_completed()
        self.assertTrue(all(a=="verify" for _,a in self.calls))
        self.r.drive("studio");self.r.finish()
        self.assertEqual(self.m["status"],"passed")
        self.assertEqual([s for s,a in self.calls if a=="build"],list(STAGES[4:]))

    def test_failed_node_blocks_downstream(self):
        self.fail_at="dataflow"
        with self.assertRaises(RuntimeError):
            self.r.drive("studio")
        self.assertEqual(self.m["failure"]["stage"],"dataflow")
        self.assertEqual(len(self.m["completed"]),4)
        self.assertFalse((self.out/"effects").exists())
        self.assertEqual(self.m["status"],"failed")

    def test_failed_stage_preserved_and_resumed(self):
        self.fail_at="dataflow"
        with self.assertRaises(RuntimeError):
            self.r.drive("studio")
        self.fail_at=None
        self.r.verify_completed();self.r.archive_uncommitted()
        self.assertTrue(list((self.out/"abandoned").iterdir()))
        self.r.drive("studio");self.r.finish()
        self.assertEqual(self.m["status"],"passed")

    def test_tamper_refuses(self):
        self.r.drive("journeys")
        (self.out/"knowledge"/"knowledge_graph.json").write_text("tampered")
        with self.assertRaisesRegex(ValueError,"Completed artifact changed"):
            self.r.verify_completed()

    def test_baseline_tamper_refuses(self):
        self.r.drive("baseline")
        atomic(self.baseline/"codemap"/"component_model.json",{"tampered":True})
        with self.assertRaisesRegex(ValueError,"Completed artifact changed"):
            self.r.verify_completed()

    def test_warning_aggregation(self):
        self.warn_at="infrastructure";self.r.drive("studio");self.r.finish()
        self.assertEqual(self.m["status"],"passed_with_warnings")

    def test_quality_failure_blocks(self):
        def failure(args,log):
            self.fake(args,log)
            if log.stem=="resolution-build":
                atomic(self.out/"resolution"/"resolution_quality.json",{"status":"failed"})
        self.r.executor=failure
        with self.assertRaises(RuntimeError):
            self.r.drive("studio")
        self.assertEqual(self.m["failure"]["stage"],"resolution")
        self.assertFalse((self.out/"journeys").exists())

    def test_source_mismatch_blocks(self):
        def reject(*_):raise ValueError("Source snapshot mismatch")
        self.r.source_verifier=reject
        with self.assertRaises(RuntimeError):
            self.r.drive("studio")
        self.assertEqual(self.m["failure"]["stage"],"baseline")
        self.assertFalse(self.calls)

    def test_live_only_semantic_build(self):
        c={**self.cfg,"live":True,"semantic_cache":str(self.root/"cache")}
        for s in STAGES[1:]:
            self.assertEqual("--live" in command(c,s),s=="semantic")
            self.assertNotIn("--live",command(c,s,"verify"))
        self.assertIn("--cache-dir",command(c,"semantic"))
        self.assertNotIn("--cache-dir",command(c,"semantic","verify"))
        self.assertIn("--offline",command({**c,"baseline":None},"baseline"))

    def test_bounds_and_output_guards(self):
        validate_config(self.cfg)
        for c in ({**self.cfg,"output":str(self.source/"x")},{**self.cfg,"operation_limit":31},
                  {**self.cfg,"semantic_cache":str(self.source/"cache"),"live":True},
                  {**self.cfg,"operation_limit":1,"focus":["a","b"]}):
            with self.assertRaises(ValueError):validate_config(c)

    def test_diagram_and_command_contract(self):
        self.assertIn("semantic --> explorer",graph_source())
        a=command(self.cfg,"knowledge","verify")
        self.assertIn("--graph",a);self.assertNotIn("--output-dir",a)
        a=command(self.cfg,"studio")
        self.assertIn("--explorer-dir",a);self.assertNotIn("--source",a)
        self.assertIn("--semantic-dir",command(self.cfg,"explorer"))
        self.assertNotIn("--infra-dir",command(self.cfg,"infrastructure"))

    def test_fresh_baseline_offline_command(self):
        c={**self.cfg,"baseline":None}
        a=command(c,"baseline")
        self.assertIn("--offline",a)
        self.assertIn("--skip-structural-render",a)
        self.assertNotIn("--live",a)

    def test_cli_resume_rejects_settings_change(self):
        new=self.root/"cli"
        args=["run","--source",str(self.source),"--run-dir",str(self.baseline),
              "--output-dir",str(new),"--until","baseline"]
        with patch("src.intelligence_pipeline.verify_source",lambda *_:None), patch.object(Runner,"source_verifier",lambda *_:None):
            # Runner uses dataclass's default verifier; replace just the
            # invocation boundary for this CLI checkpoint test.
            with patch.object(Runner,"evidence",return_value=({"f":"hash"},"passed",{"ingested_file_digest":"fixture"})):
                self.assertEqual(main(args),0)
                self.assertEqual(main(args+["--resume","--max-requests","7"]),1)
                self.assertEqual(main(["verify","--output-dir",str(new)]),0)

    def test_actual_stage_entrypoints_on_fixture(self):
        # The V2 fixture provides real source-backed models, with the
        # ingestion boundary patched to an in-memory source snapshot.
        from test_state_effects import fixture
        from src.ai.code_knowledge_graph import ARTIFACTS
        ing,docs,*_=fixture()
        for f in ing.files:
            path=self.source/str(f.relative_path)
            path.parent.mkdir(parents=True,exist_ok=True)
            if isinstance(f.content,str):
                path.write_text(f.content)
        for key,doc in docs.items():
            atomic(self.baseline/"codemap"/ARTIFACTS[key][0],doc)
        mock_ingest=ModuleType("src.ingest")
        class Ingestor:
            def __init__(self,**kwargs):pass
            def ingest(self,source):return ing
        mock_ingest.CodeIngestor=Ingestor
        mock_pipeline=ModuleType("src.architecture_pipeline")
        mock_pipeline.TEST_IGNORE_PATTERNS=set()
        def actual(args,log):
            module=importlib.import_module(args[2])
            result=module.main(args[3:])
            if result!=0:
                raise RuntimeError("actual module failed: "+args[2])
        from src.intelligence_pipeline import verify_source
        self.r.executor=actual
        self.r.source_verifier=verify_source
        with patch.dict(sys.modules,{"src.ingest":mock_ingest,"src.architecture_pipeline":mock_pipeline}):
            self.r.drive("studio")
            self.r.finish()
            self.assertEqual(len(self.m["completed"]),len(STAGES))
            self.r.verify_completed()
        self.assertTrue((self.out/"explorer"/"index.html").is_file())
        self.assertTrue((self.out/"studio"/"operation_studio.html").is_file())

if __name__=="__main__":
    unittest.main()

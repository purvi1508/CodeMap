"""Offline tests spanning the real CodeMap modelling pipeline."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest

from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.workflow_model import build_workflow
from src.ai.dataflow_model import build_dataflow
from src.ai.deployment_model import build_deployment_model
from src.ai import architecture_view_planner as planner

CLI = """import argparse
from engine import process

def main():
    process("input.mp4", "output.png")
if __name__ == "__main__":
    main()
"""

ENGINE = """import cv2
import numpy as np
from helpers import transform

def process(source, dest):
    cap = cv2.VideoCapture(source)
    frames = []
    for i in range(10):
        ok, frame = cap.read()
        if not ok:
            break
        if i == 0:
            continue
        gray = transform(frame)
        frames.append(np.array(gray))
    if frames:
        cv2.imwrite(dest, frames[0])
"""

HELPERS = """import cv2
def transform(frame):
    return cv2.cvtColor(frame, 1)
"""


def pipeline(extra=None):
    files={"cli.py":CLI,"engine.py":ENGINE,"helpers.py":HELPERS,
           "setup.py":"from setuptools import setup\nsetup(name='demo')\n",
           "pyproject.toml":"[project.scripts]\ndemo = 'cli:main'\n"}
    files.update(extra or {})
    fs=[NS(relative_path=Path(path),content=content,
           file_type=NS(name="PYTHON" if path.endswith(".py") else "UNKNOWN"))
        for path,content in files.items()]
    ing=NS(files=fs,metadata=NS(git_info={}),
           get_python_files=lambda:[f for f in fs if f.file_type.name=="PYTHON"])
    with redirect_stdout(io.StringIO()), TemporaryDirectory() as tmp:
        e=build_architecture_evidence(ing)
        p=build_system_profile(e)
        c=build_component_model(e,p,offline=True)
        focus=next(f["id"] for f in e["functions"] if f["qualified_name"]=="process")
        w=build_workflow(ing,e,p,c,Path(tmp),focus=focus,offline=True)
        d=build_dataflow(ing,e,p,c,w,Path(tmp),offline=True)
        deployment=build_deployment_model(ing,e,p,c,dataflow=d)
    return e,p,c,w,d,deployment


def make_plan(docs,**kwargs):
    with redirect_stdout(io.StringIO()):
        return planner.build_architecture_view_plan(*docs,project_name="Demo CLI",**kwargs)


class ViewPlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs=pipeline()

    def test_end_to_end_cli_selects_evidence_appropriate_views(self):
        plan=make_plan(self.docs)
        views={v["id"]:v for v in plan["views"]}
        self.assertEqual(set(views),{"system_context","application_architecture","data_flow","workflow_detail","technology_stack"})
        self.assertEqual(plan["deployment_status"],"not_established")
        self.assertFalse(plan["runtime_verified"])
        self.assertTrue(any(v["view"]=="Deployment architecture" for v in plan["omitted_views"]))
        context=views["system_context"]
        self.assertEqual(sum(n["kind"]=="entry" for n in context["nodes"]),1)
        self.assertTrue(any(n["title"]=="Video input" for n in context["nodes"]))
        self.assertTrue(any(n["title"]=="Image files" for n in context["nodes"]))
        self.assertTrue(planner.validate_plan(plan,self.docs[0]))

    def test_component_ownership_technology_and_packaging_boundary(self):
        plan=make_plan(self.docs)
        view=next(v for v in plan["views"] if v["id"]=="application_architecture")
        self.assertEqual(len(view["nodes"]),len(self.docs[2]["components"]))
        self.assertTrue(any(g["title"]=="Packaging and installation" for g in view["groups"]))
        self.assertTrue(any(t["name"]=="OpenCV" for n in view["nodes"] for t in n["technology_badges"]))
        self.assertEqual(len(view["edges"]),len(self.docs[2]["relationships"]))

    def test_workflow_preserves_topology_and_corrects_continue_label(self):
        docs=deepcopy(self.docs)
        original=docs[3]
        cont=next(n for n in original["nodes"] if n["role"]=="continue")
        cont["title"]="Misleading keyframe classification"
        cont["label_origin"]="llm_inference"
        plan=make_plan(docs)
        view=next(v for v in plan["views"] if v["id"]=="workflow_detail")
        n=next(n for n in view["nodes"] if n["source_ids"]==[cont["id"]])
        self.assertEqual(n["title"],"Continue loop")
        self.assertEqual(n["evidence_status"],"ast_source")
        source_lookup={n["id"]:n["source_ids"][0] for n in view["nodes"]}
        self.assertCountEqual([(source_lookup[e["source"]],source_lookup[e["target"]],e["label"]) for e in view["edges"]],
                              [(e["source"],e["target"],e["label"]) for e in original["edges"]])
        self.assertEqual(view["render_policy"],"drilldown")

    def test_dataflow_keeps_group_membership_and_underlying_edges(self):
        plan=make_plan(self.docs)
        df=self.docs[4]
        view=next(v for v in plan["views"] if v["id"]=="data_flow")
        self.assertEqual(len(view["nodes"]),len(df["overview_nodes"]))
        self.assertEqual(len(view["edges"]),len(df["overview_edges"]))
        for edge in view["edges"]:
            self.assertTrue(edge["details"]["lineage_relationships"])
        self.assertFalse(any(n["subtitle"]==n["title"] for n in view["nodes"]))

    def test_compose_deployment_only_explicit_resources(self):
        docs=pipeline({"compose.yml":"services:\n  app:\n    build: .\n    depends_on: [db]\n  db:\n    image: redis:7\n",
                       "Dockerfile":"FROM python:3.12\n"})
        plan=make_plan(docs)
        v=next(v for v in plan["views"] if v["id"]=="deployment_architecture")
        self.assertEqual({n["title"] for n in v["nodes"]},{"app","db","Dockerfile"})
        self.assertEqual({e["kind"] for e in v["edges"]},{"declared_build_recipe","declared_startup_dependency"})
        self.assertTrue(any(n["icon_key"]=="redis" for n in v["nodes"]))
        self.assertFalse(any(e["runtime_observed"] for e in v["edges"]))

    def test_dockerfile_only_is_not_deployment_topology(self):
        docs=pipeline({"Dockerfile":"FROM python:3.12\n"})
        plan=make_plan(docs)
        self.assertIn("container_build",{v["id"] for v in plan["views"]})
        self.assertNotIn("deployment_architecture",{v["id"] for v in plan["views"]})

    def test_snapshot_focus_and_membership_validation(self):
        docs=deepcopy(self.docs)
        docs[5]["evidence_snapshot"]={"ingested_file_digest":"other"}
        with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
            make_plan(docs)
        docs=deepcopy(self.docs)
        docs[4]["focal_function_id"]="different"
        with self.assertRaisesRegex(ValueError,"focal functions differ"):
            make_plan(docs)
        docs=deepcopy(self.docs)
        docs[2]["components"][0]["module_ids"].append("invented")
        with self.assertRaisesRegex(ValueError,"ownership"):
            make_plan(docs)

    def test_rejects_missing_underlying_dataflow_edge(self):
        docs=deepcopy(self.docs)
        docs[4]["overview_edges"].pop()
        with self.assertRaisesRegex(ValueError,"relationships"):
            make_plan(docs)

    def test_invalid_source_reference_is_rejected(self):
        plan=make_plan(self.docs)
        plan["views"][0]["nodes"][0]["source_refs"].append({"file":"made_up.py","start_line":1,"end_line":1})
        with self.assertRaisesRegex(ValueError,"Unindexed source"):
            planner.validate_plan(plan,self.docs[0])

    def test_large_component_overview_has_complete_drilldown(self):
        evidence,profile,component,*_=deepcopy(self.docs)
        component["components"]=[]
        component["relationships"]=[]
        component["technology_usage"]=[]
        for i in range(30):
            component["components"].append({"id":f"C{i}","title":f"Component {i}","role":"processing",
                                            "responsibility":"Source component","files":["engine.py"],
                                            "function_ids":[],"class_ids":[]})
        for i in range(29):
            component["relationships"].append({"source_component_id":f"C{i}","target_component_id":f"C{i+1}",
                                               "kind":"static_call_candidate","call_site_count":1})
        views=planner.application_views(evidence,profile,component)
        self.assertEqual(len(views),2)
        overview,detail=views
        self.assertEqual(overview["counts"]["nodes"],1)
        self.assertEqual(len(overview["nodes"][0]["source_ids"]),30)
        self.assertEqual(detail["counts"]["nodes"],30)
        self.assertEqual(detail["counts"]["edges"],29)
        self.assertEqual(detail["render_policy"],"drilldown")

    def test_write_plan_and_determinism(self):
        with TemporaryDirectory() as tmp:
            out=Path(tmp)
            plan=make_plan(self.docs,output_dir=out)
            self.assertEqual(plan,make_plan(self.docs))
            self.assertEqual(plan,json.loads((out/"architecture_view_plan.json").read_text()))
            self.assertIn("Detailed operation workflow",(out/"architecture_view_plan.md").read_text())


if __name__=="__main__":
    unittest.main()

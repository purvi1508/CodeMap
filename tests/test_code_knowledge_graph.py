import copy
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace as N
import unittest

from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.workflow_model import build_workflow
from src.ai.dataflow_model import build_dataflow
from src.ai.deployment_model import build_deployment_model
from src.ai.code_knowledge_graph import (
    build_graph, audit, export_sqlite, search, inspect_node, static_path,
    main, ARTIFACTS, write,
)

def fixture(root, size=0):
    sources={
        "app/urls.py":'from django.urls import path\nfrom app.views import ping\nurlpatterns=[path("ping/",ping)]\n',
        "app/views.py":'from app.work import process\ndef ping(request):\n    value=process(request)\n    value=process(value)\n    print(value)\n    return value\nif __name__ == "__main__":\n    print("start")\n',
        "app/work.py":'from app.output import save\ndef process(x):\n    return save(x)\n',
        "app/output.py":'def save(x):\n    return str(x)\nclass Example:\n    def handle(self):\n        return None\n',
        "Dockerfile":'FROM python:3.12\nCMD ["python","app/views.py"]\n',
        "docker-compose.yml":'services:\n  web:\n    build: .\n    depends_on: [db]\n    networks: [internal]\n  db:\n    image: postgres:16\n    networks: [internal]\nnetworks:\n  internal: {}\n',
    }
    for i in range(size):
        sources[f"pkg/m{i}.py"]="def function_"+str(i)+"():\n    return 1\n"
    files=[N(relative_path=p,content=s,file_type=N(name="PYTHON" if p.endswith(".py") else "UNKNOWN")) for p,s in sources.items()]
    ing=N(files=files,metadata=N(git_info={"commit":"fixture"}),get_python_files=lambda:[f for f in files if f.relative_path.endswith(".py")])
    e=build_architecture_evidence(ing)
    # Preserve a real existing-style summary, without claiming its truth.
    e["functions"][0]["summary"]={"purpose":"Fixture purpose","inputs":"x","outputs":"value","notes":"Fixture summary"}
    e["functions"][0]["summary_origin"]="llm_inference"
    e["functions"][0]["summary_status"]="matched_by_function_id"
    p=build_system_profile(e); c=build_component_model(e,p,offline=True)
    w=build_workflow(ing,e,p,c,root,focus="app/views.py::ping",offline=True)
    d=build_dataflow(ing,e,p,c,w,root,offline=True)
    dep=build_deployment_model(ing,e,p,c,dataflow=d)
    return dict(evidence=e,profile=p,components=c,workflow=w,dataflow=d,deployment=dep)


class KnowledgeGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.docs=fixture(cls.temp.name)
        cls.graph=build_graph(cls.docs)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_all_source_calls_and_imports(self):
        g=self.graph; e=self.docs["evidence"]; c=g["coverage"]
        self.assertEqual(c["functions"],len(e["functions"]))
        self.assertEqual(c["source_calls"],len(e["call_sites"]))
        self.assertEqual(c["source_calls"],c["resolved_calls"]+c["unresolved_calls"])
        self.assertEqual(c["source_imports"], c["edge_kinds"]["IMPORTS_STATIC"]+c["edge_kinds"]["HAS_IMPORT_OBSERVATION"])
        self.assertEqual(c["entry_declarations"],len(e["entry_points"]))
        self.assertEqual(c["matched_summaries"],1)
        self.assertEqual(audit(g,self.docs)["status"],"passed")

    def test_repeat_calls_distinct_and_unresolved_not_fabricated(self):
        g=self.graph
        edges=[e for e in g["edges"] if e["kind"]=="CALLS_STATIC" and e["attributes"]["callee_expression"]=="process"]
        self.assertEqual(len(edges),2)
        self.assertNotEqual(edges[0]["id"],edges[1]["id"])
        self.assertTrue(all(e["source_refs"] for e in edges))
        unresolved=[n for n in g["nodes"] if n["kind"]=="call_observation"]
        self.assertTrue(any(n["label"]=="print" for n in unresolved))

    def test_static_path_only(self):
        g=self.graph
        path=static_path(g,"app/views.py::ping","app/output.py::save")
        self.assertEqual(path["hops"],2)
        self.assertFalse(path["runtime_verified"])
        self.assertEqual(static_path(g,"save","ping")["status"],"no_resolved_path_within_budget")
        self.assertEqual(static_path(g,"ping","save",1)["status"],"no_resolved_path_within_budget")

    def test_search_and_inspect(self):
        nodes=search(self.graph,"ping",kind="function")
        self.assertEqual(len(nodes),1)
        detail=inspect_node(self.graph,nodes[0]["id"])
        self.assertEqual(detail["outgoing_counts"]["CALLS_STATIC"],2)
        self.assertEqual(detail["outgoing_counts"]["HAS_UNRESOLVED_CALL"],1)
        self.assertTrue(any(n["kind"]=="entry_declaration" for n in search(self.graph,"ping/")))

    def test_local_workflow_and_deployment_typed(self):
        g=self.graph; counts=g["coverage"]["edge_kinds"]
        self.assertGreater(counts["CONTROL_TRANSFER_CANDIDATE"],0)
        self.assertGreater(counts["LOCAL_DATA_DEPENDENCY"],0)
        self.assertGreaterEqual(counts["DECLARES_INFRASTRUCTURE"],1)
        # Compose support depends on optional PyYAML; the Dockerfile must still be retained.
        if self.docs["deployment"]["resources"]:
            self.assertGreater(counts["DEPLOYMENT_RELATIONSHIP_CANDIDATE"],0)
        self.assertTrue(all(n["status"]=="configuration_declaration" for n in g["nodes"] if n["kind"]=="build_recipe"))
        self.assertTrue(g["coverage"]["local_lineage_only"])
        self.assertFalse(any(n["runtime_observed"] for n in g["nodes"]+g["edges"]))

    def test_snapshot_and_focal_mismatch(self):
        docs=json.loads(json.dumps(self.docs))
        docs["profile"]["evidence_snapshot"]["ingested_file_digest"]="wrong"
        with self.assertRaises(ValueError):
            build_graph(docs)
        docs=copy.deepcopy(self.docs)
        docs["dataflow"]["focal_function_id"]="wrong"
        with self.assertRaises(ValueError):
            build_graph(docs)

    def test_tamper_rejected(self):
        g=copy.deepcopy(self.graph)
        g["edges"].pop()
        with self.assertRaises(ValueError):
            audit(g,self.docs)
        g=copy.deepcopy(self.graph)
        n=next(n for n in g["nodes"] if n["kind"]=="function")
        n["source_refs"][0]["end_line"]=100000
        with self.assertRaises(ValueError):
            audit(g,self.docs)
        g=copy.deepcopy(self.graph)
        next(n for n in g["nodes"] if n["kind"]=="function")["label"]="Invented"
        with self.assertRaises(ValueError):
            audit(g,self.docs)

    def test_sqlite_and_deterministic_serialization(self):
        self.assertEqual(self.graph,build_graph(self.docs))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"graph.sqlite"
            export_sqlite(self.graph,path)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM node").fetchone()[0],len(self.graph["nodes"]))
                self.assertEqual(db.execute("SELECT count(*) FROM edge WHERE kind='CALLS_STATIC'").fetchone()[0],self.graph["coverage"]["resolved_calls"])
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_partial_input_and_cli(self):
        core={k:self.docs[k] for k in ("evidence","profile","components")}
        self.assertEqual(audit(build_graph(core),core)["status"],"passed")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"run"; codemap=root/"codemap"; codemap.mkdir(parents=True)
            for k,doc in self.docs.items():
                write(codemap/ARTIFACTS[k][0],doc)
            out=Path(d)/"out"
            self.assertEqual(main(["build","--run-dir",str(root),"--output-dir",str(out)]),0)
            self.assertEqual(main(["verify","--run-dir",str(root),"--graph",str(out/"knowledge_graph.json")]),0)
            self.assertEqual(main(["build","--run-dir",str(root),"--output-dir",str(out)]),1)

    def test_large_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            docs=fixture(d,100)
            graph=build_graph(docs)
            self.assertEqual(graph["coverage"]["modules"],104)
            self.assertEqual(audit(graph,docs)["status"],"passed")

if __name__=="__main__":
    unittest.main()

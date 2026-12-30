import copy
import tempfile
from pathlib import Path
import unittest
from test_code_knowledge_graph import fixture
from src.ai.code_knowledge_graph import build_graph, ARTIFACTS, write
from src.ai.capability_model import build_capabilities, verify_model, report, main


class CapabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.docs=fixture(cls.tmp.name)
        cls.graph=build_graph(cls.docs)
        cls.model=build_capabilities(cls.graph)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_accounting_and_entry(self):
        m=self.model
        c=m["coverage"]
        self.assertEqual(c["indexed_functions"],c["candidate_functions"]+c["excluded_functions"])
        self.assertEqual(c["entry_declarations"],len(self.docs["evidence"]["entry_points"]))
        ping=next(x for x in m["candidates"] if x["title"]=="ping")
        self.assertEqual(ping["category"],"declared_operation_candidate")
        self.assertEqual(ping["metrics"]["unique_direct_callees"],1)
        self.assertEqual(ping["metrics"]["reachable_functions"],2)
        self.assertGreater(ping["metrics"]["unresolved_call_sites_in_visited_functions"],0)
        self.assertEqual(m["selected_operations"][0]["function_id"],ping["function_id"])
        self.assertTrue(any(x["target"]=="print" and x["status"]=="unresolved_operation_declaration" for x in m["declarations"]))

    def test_witnesses_preserve_edges(self):
        index={e["id"]:e for e in self.graph["edges"]}
        for s in self.model["selected_operations"]:
            for w in s["static_path_witnesses"]:
                cursor=s["function_id"]
                for eid in w["static_call_edge_ids"]:
                    e=index[eid]
                    self.assertEqual(e["kind"],"CALLS_STATIC")
                    self.assertEqual(e["source"],cursor)
                    cursor=e["target"]
                self.assertEqual(cursor,w["target_function_id"])

    def test_limits_and_no_leaf_operation(self):
        m=build_capabilities(self.graph,limit=1,max_hops=1,max_nodes=2)
        self.assertEqual(len(m["selected_operations"]),1)
        self.assertEqual(len(m["selected_operations"][0]["visited_function_ids"]),2)
        p=next(x for x in m["candidates"] if x["title"]=="ping")
        self.assertTrue(p["metrics"]["hop_limit_encountered"])
        self.assertNotIn("save",[x["title"] for x in m["candidates"]])
        with self.assertRaises(ValueError):
            build_capabilities(self.graph,limit=0)

    def test_summary_does_not_change_ranking(self):
        g=copy.deepcopy(self.graph)
        for n in g["nodes"]:
            if n["kind"]=="function":
                n["attributes"]["summary"]={"purpose":"Invented high importance"}
        m=build_capabilities(g)
        self.assertEqual(m["selected_operations"],self.model["selected_operations"])
        self.assertEqual([r["score"] for r in m["candidates"]],[r["score"] for r in self.model["candidates"]])

    def test_tampering(self):
        self.assertEqual(verify_model(self.model,self.graph)["status"],"passed")
        m=copy.deepcopy(self.model)
        m["selected_operations"][0]["function_id"]="invented"
        with self.assertRaises(ValueError):
            verify_model(m,self.graph)

    def test_no_entries_still_internal(self):
        docs=copy.deepcopy(self.docs)
        docs["evidence"]["entry_points"]=[]
        g=build_graph(docs)
        m=build_capabilities(g)
        self.assertEqual(m["coverage"]["declared_operation_candidates"],0)
        self.assertGreater(m["coverage"]["selected_operations"],0)

    def test_large_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            g=build_graph(fixture(d,100))
            m=build_capabilities(g)
            self.assertEqual(m["coverage"]["indexed_functions"],104)
            self.assertGreaterEqual(m["coverage"]["excluded_functions"],100)
            self.assertEqual(verify_model(m,g)["status"],"passed")

    def test_multiple_framework_entries_and_cycles(self):
        from types import SimpleNamespace as N
        from src.ai.architecture_evidence import build_architecture_evidence
        from src.ai.system_profiler import build_system_profile
        from src.ai.component_model import build_component_model
        sources={
            "api/routes.py": "from fastapi import FastAPI\napp=FastAPI()\n"
                "@app.get('/one')\n@app.get('/alias')\ndef one():\n    return two()\n"
                "def two():\n    return one()\n"
                "@app.get('/other')\ndef other():\n    return two()\n",
            "worker/jobs.py": "from celery import shared_task\n"
                "@shared_task\ndef run_job():\n    return compute()\n"
                "def compute():\n    return 5\n",
        }
        files=[N(relative_path=p,content=s,file_type=N(name="PYTHON")) for p,s in sources.items()]
        ing=N(files=files,metadata=N(git_info={"commit":"fixture"}),get_python_files=lambda:files)
        e=build_architecture_evidence(ing)
        p=build_system_profile(e); c=build_component_model(e,p,offline=True)
        g=build_graph(dict(evidence=e,profile=p,components=c))
        m=build_capabilities(g,limit=3)
        one=next(r for r in m["candidates"] if r["title"]=="one")
        self.assertEqual(len(one["entry_declaration_ids"]),2)
        self.assertEqual(one["metrics"]["reachable_functions"],1)
        self.assertGreaterEqual(m["coverage"]["selected_components"],2)
        self.assertTrue(any(r["title"]=="run_job" and r["category"]=="declared_operation_candidate" for r in m["candidates"]))

    def test_node_budget_cut(self):
        g=copy.deepcopy(self.graph)
        ping=next(n for n in g["nodes"] if n["kind"]=="function" and n["label"]=="ping")
        save=next(n for n in g["nodes"] if n["kind"]=="function" and n["label"]=="save")
        g["edges"].append({"kind":"CALLS_STATIC","source":ping["id"],"target":save["id"],"id":"synthetic-edge"})
        m=build_capabilities(g,max_nodes=2)
        r=next(r for r in m["candidates"] if r["title"]=="ping")
        self.assertTrue(r["metrics"]["node_limit_encountered"])

    def test_cli_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"run"; (root/"codemap").mkdir(parents=True)
            for key,value in self.docs.items():
                write(root/"codemap"/ARTIFACTS[key][0],value)
            graph=Path(d)/"graph.json"; write(graph,self.graph)
            # Graph is normally in its own directory, not the output parent.
            gdir=Path(d)/"kg";gdir.mkdir(); graph=gdir/"graph.json";write(graph,self.graph)
            out=Path(d)/"cap"
            args=["--run-dir",str(root),"--graph",str(graph)]
            self.assertEqual(main(["build",*args,"--output-dir",str(out)]),0)
            self.assertEqual(main(["verify",*args,"--model",str(out/"capability_model.json")]),0)
            self.assertEqual(main(["build",*args,"--output-dir",str(out)]),1)
            self.assertIn("Static path candidate",report(self.model,self.graph))


if __name__=="__main__":
    unittest.main()

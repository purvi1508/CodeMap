import copy
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace as N
import unittest
from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.code_knowledge_graph import build_graph,digest
from src.ai.call_resolution import build_resolution,project_graph
from src.ai.capability_model import build_capabilities
from src.ai.operation_journeys import build_journeys,verify_model,component_dot,explorer_html,validate_component_svg
from test_call_resolution import fixture

def branch_fixture():
    sources={
        "app/main.py":"""from app.worker import work
def run(x):
    if x:
        return work(x)
    for i in range(3):
        work(i)
    try:
        work(x)
    except ValueError:
        return None
    return x
if __name__ == "__main__":
    run(3)
""",
        "app/worker.py":"""def work(x):
    if x:
        return work(x-1)
    return finish(x)
def finish(x):
    return x
""",
    }
    fs=[N(relative_path=p,content=s,file_type=N(name="PYTHON")) for p,s in sources.items()]
    ing=N(files=fs,metadata=N(git_info={"commit":"fixture"}),get_python_files=lambda:fs)
    e=build_architecture_evidence(ing);p=build_system_profile(e);c=build_component_model(e,p,offline=True)
    docs=dict(evidence=e,profile=p,components=c);g=build_graph(docs)
    r=build_resolution(ing,docs,g);cap=build_capabilities(project_graph(g,r))
    return ing,docs,g,r,cap

class JourneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ing,docs,g=fixture();r=build_resolution(ing,docs,g);cap=build_capabilities(project_graph(g,r))
        cls.args=(ing,docs,g,r,cap)
        cls.model=build_journeys(*cls.args,focus=["app/entry.py::main"],limit=2)
    def test_identity_and_focus(self):
        self.assertEqual(self.model["journeys"][0]["root_function_key"],"app/entry.py::main@5")
        self.assertFalse(self.model["runtime_verified"])
        self.assertEqual(verify_model(*self.args,self.model)["status"],"passed")
        with self.assertRaises(ValueError):build_journeys(*self.args,focus=["not_present"])
    def test_accounting(self):
        g=project_graph(self.args[2],self.args[3])
        for j in self.model["journeys"]:
            fids={r["function_id"] for r in j["functions"]}
            expected={e["id"] for e in g["edges"] if e["source"] in fids and e["kind"] in {"CALLS_STATIC","HAS_UNRESOLVED_CALL"}}
            actual=[r["edge_id"] for r in j["call_links"]+j["boundaries"]]
            self.assertEqual(set(actual),expected);self.assertEqual(len(actual),len(expected))
            nodes={r["function_id"]:r for r in j["functions"]}
            for row in j["call_links"]+j["boundaries"]:
                self.assertTrue(set(row["source_anchor"]["node_ids"])<={n["id"] for n in nodes[row["caller_id"]]["cfg"]["nodes"]})
    def test_path_witnesses(self):
        for j in self.model["journeys"]:
            links={r["edge_id"]:r for r in j["call_links"]}
            for path in j["static_path_witnesses"]:
                cursor=j["root_function_id"]
                for eid in path["edge_ids"]:
                    self.assertEqual(links[eid]["caller_id"],cursor)
                    cursor=links[eid]["callee_id"]
                self.assertEqual(cursor,path["target_function_id"])
    def test_branch_loop_and_opaque(self):
        args=branch_fixture(); m=build_journeys(*args,focus=["run"],limit=1)
        j=m["journeys"][0];root=j["functions"][0]
        self.assertTrue(any(n["kind"]=="decision" for n in root["cfg"]["nodes"]))
        self.assertTrue(any(n["kind"]=="loop" for n in root["cfg"]["nodes"]))
        self.assertTrue(root["cfg"]["collapsed_region_ids"])
        self.assertTrue(any(e["label"]=="condition false" for e in root["cfg"]["edges"]))
        self.assertTrue(any(l["caller_id"]==l["callee_id"] for l in j["call_links"]))
        self.assertTrue(all(l["source_anchor"]["node_ids"] for l in j["call_links"]))
        # distinct repeated calls to work retained
        self.assertEqual(len([l for l in j["call_links"] if l["caller_id"]==root["function_id"]]),3)
    def test_budgets(self):
        m=build_journeys(*self.args,focus=["app/entry.py::main"],limit=1,max_hops=1,max_functions=1,max_cfg_nodes=2)
        j=m["journeys"][0]
        self.assertEqual(j["coverage"]["functions"],1)
        self.assertGreater(j["coverage"]["resolved_sites_beyond_budget"],0)
        self.assertEqual(j["coverage"]["cfg_omissions"],1)
        self.assertTrue(all(b["source_anchor"]["status"]=="cfg_budget_omitted" for b in j["boundaries"]))
    def test_tampering_and_source(self):
        bad=copy.deepcopy(self.model);bad["journeys"][0]["call_links"].pop()
        with self.assertRaises(ValueError):verify_model(*self.args,bad)
        ing,docs,g,r,cap=branch_fixture()
        ing.files[0].content+="\n# modified"
        with self.assertRaises(ValueError):build_journeys(ing,docs,g,r,cap)
    def test_html_and_graphviz(self):
        m=copy.deepcopy(self.model);m["journeys"][0]["functions"][0]["purpose"]="<script>alert(1)</script>"
        h=explorer_html(m)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;",h)
        self.assertIn("Static call-path examples",h)
        self.assertIn("All lexical call-site",h)
        self.assertNotIn("<script>alert(1)</script>",h)
        if shutil.which("dot"):
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/"graph.dot";p.write_text(component_dot(m["journeys"][0]))
                subprocess.run(["dot","-Tsvg",str(p),"-o",str(p.with_suffix(".svg"))],check=True)
                self.assertTrue(validate_component_svg(p.with_suffix(".svg"),m["journeys"][0]))
    def test_reconstruction_deterministic(self):
        self.assertEqual(digest(self.model),digest(build_journeys(*self.args,**self.model["settings"])))
    def test_overlap_deferred(self):
        args=branch_fixture();m=build_journeys(*args,limit=6)
        self.assertTrue(any(not r["selected"] and r["reason"]=="substantial_overlap_with_selected_journey" for r in m["selection"]))
if __name__=="__main__":unittest.main()

import copy
from types import SimpleNamespace as N
import unittest
from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.code_knowledge_graph import build_graph
from src.ai.call_resolution import build_resolution,project_graph
from src.ai.capability_model import build_capabilities
from src.ai.operation_journeys import build_journeys
from src.ai.interprocedural_dataflow import build_dataflow,verify_model,explorer
from test_call_resolution import fixture as call_fixture

SOURCES={
    "app/main.py":"""from app.worker import identity, transform, Worker
def main(x,y):
    a=identity(x)
    b=identity(y)
    c=transform(b, scale=2)
    print(a)
    return c
def opaque(x):
    return unknown_api(x)
def starred(x):
    return transform(*x)
def ctor(x):
    w=Worker(x)
    return w.run(x)
def duplicate(x):
    identity(x); identity(x)
def external(x):
    global shared
    shared=x
    return shared
if __name__ == "__main__":
    main(1,2)
""",
    "app/worker.py":"""def identity(value):
    return value
def transform(value, /, *, scale=3):
    result=value*scale
    return result
class Worker:
    def __init__(self,value):
        self.value=value
    def run(self,x):
        return x+1
""",
}
def fixture(sources=SOURCES,focus=None):
    fs=[N(relative_path=p,content=s,file_type=N(name="PYTHON")) for p,s in sources.items()]
    ing=N(files=fs,metadata=N(git_info={"commit":"fixture"}),get_python_files=lambda:fs)
    e=build_architecture_evidence(ing);p=build_system_profile(e);c=build_component_model(e,p,offline=True)
    docs=dict(evidence=e,profile=p,components=c);g=build_graph(docs)
    res=build_resolution(ing,docs,g);cap=build_capabilities(project_graph(g,res))
    j=build_journeys(ing,docs,g,res,cap,focus=focus or ["app/main.py::main"],limit=len(focus or ["main"]))
    return ing,docs,g,res,cap,j

class DataflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args=fixture()
        cls.model=build_dataflow(*cls.args)
    def test_context_matched_return(self):
        m=self.model;ns={n["id"]:n for n in m["nodes"]}
        j=m["journeys"][0]
        witnesses=[t for t in j["trace_witnesses"] if t["endpoint_kind"]=="root_return_candidate" and t["start_kind"]=="root_parameter"]
        self.assertTrue(witnesses)
        self.assertEqual({ns[t["start_node"]]["label"] for t in witnesses},{"y"})
        for t in j["trace_witnesses"]:
            ed={e["id"]:e for e in m["edges"]};stack=[];cursor=t["start_node"]
            for eid in t["edge_ids"]:
                e=ed[eid];self.assertEqual(e["source"],cursor);cursor=e["target"]
                if e["kind"]=="ARGUMENT_TO_PARAMETER":stack.append(e["call_edge_id"])
                elif e["kind"]=="RETURN_TO_CALL_RESULT":self.assertEqual(stack.pop(),e["call_edge_id"])
            self.assertEqual(cursor,t["end_node"]);self.assertEqual(stack,t["open_call_stack"])
    def test_keyword_and_transformation(self):
        call=next(c for c in self.model["calls"] if c["expression"]=="transform")
        self.assertEqual(call["status"],"bound_call_candidate")
        self.assertEqual({b["parameter"] for b in call["bindings"]},{"value","scale"})
        self.assertTrue(call["return_linked"])
        self.assertTrue(any(n["label"]=="value * scale" for n in self.model["nodes"]))
    def test_opaque_result(self):
        m=build_dataflow(*fixture(focus=["opaque"]))
        call=next(c for c in m["calls"] if c["expression"]=="unknown_api")
        self.assertFalse(call["return_linked"])
        self.assertFalse(any(e["target"]==call["result_node"] for e in m["edges"]))
        self.assertTrue(any(t["endpoint_kind"]=="opaque_call_input_candidate" for t in m["journeys"][0]["trace_witnesses"]))
        self.assertFalse(any(t["endpoint_kind"]=="root_return_candidate" and t["start_kind"]=="root_parameter" for t in m["journeys"][0]["trace_witnesses"]))
        self.assertTrue(any(t["endpoint_kind"]=="root_return_candidate" and t["start_kind"]=="opaque_intermediate_result" for t in m["journeys"][0]["trace_witnesses"]))
    def test_constructor_and_receiver(self):
        m=build_dataflow(*fixture(focus=["ctor"]))
        c=next(c for c in m["calls"] if c["expression"]=="Worker")
        self.assertEqual(c["status"],"bound_constructor_candidate")
        self.assertFalse(c["return_linked"])
        self.assertEqual([b["parameter"] for b in c["bindings"]],["value"])
        method=next(c for c in m["calls"] if c["expression"]=="w.run")
        self.assertEqual({b["parameter"] for b in method["bindings"]},{"self","x"})
    def test_starred_and_ambiguous(self):
        m=build_dataflow(*fixture(focus=["starred","duplicate"]))
        s=next(c for c in m["calls"] if c["expression"]=="transform")
        self.assertEqual(s["status"],"starred_arguments_not_modeled")
        self.assertEqual(s["bindings"],[])
        self.assertTrue(all(c["status"]=="ambiguous_or_unindexed_call_site" for c in m["calls"] if c["expression"]=="identity"))
        self.assertGreaterEqual(m["coverage"]["unmodeled_lexical_sites"],2)
    def test_accounting_and_validation(self):
        m=self.model;c=m["coverage"]
        self.assertEqual(c["lexical_call_sites"],c["mapped_lexical_sites"]+c["unmodeled_lexical_sites"])
        self.assertEqual(verify_model(*self.args,m)["status"],"passed")
        bad=copy.deepcopy(m);bad["edges"].pop()
        with self.assertRaises(ValueError):verify_model(*self.args,bad)
    def test_global_state_boundary(self):
        m=build_dataflow(*fixture(focus=["external"]))
        self.assertTrue(any(r["reason"]=="state_or_nonlocal_write_deferred" for r in m["local_boundaries"]))
        self.assertFalse(any(n["kind"]=="local_symbol" and n["label"]=="shared" for n in m["nodes"]))
    def test_bounded_search_and_html(self):
        m=build_dataflow(*self.args,max_steps=1)
        self.assertTrue(m["journeys"][0]["trace_limit_events"])
        self.assertFalse(any(t["endpoint_kind"]=="root_return_candidate" for t in m["journeys"][0]["trace_witnesses"]))
        bad=copy.deepcopy(self.model);bad["nodes"][0]["label"]="<script>alert(1)</script>"
        h=explorer(bad)
        self.assertNotIn("<script>alert(1)</script>",h)
        self.assertIn("Argument to parameter",h)
    def test_prior_resolution_fixture(self):
        ing,docs,g=call_fixture();r=build_resolution(ing,docs,g);c=build_capabilities(project_graph(g,r))
        j=build_journeys(ing,docs,g,r,c,focus=["app/entry.py::main"],limit=1)
        m=build_dataflow(ing,docs,g,r,c,j)
        self.assertGreater(m["coverage"]["data_nodes"],0)
        self.assertEqual(verify_model(ing,docs,g,r,c,j,m)["status"],"passed")

if __name__=="__main__":unittest.main()

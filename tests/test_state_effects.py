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
from src.ai.interprocedural_dataflow import build_dataflow
from src.ai.state_effects import build_effects,verify_model,explorer
from test_call_resolution import fixture as call_fixture

SOURCES={
 "app/main.py":"""from app.worker import work, Store
def main(value):
    work(value)
    s=Store()
    s.update(value)
    return value
if __name__ == "__main__":
    main(1)
""",
 "app/worker.py":"""import sqlite3 as sql
import requests as http
import os
import subprocess as sp
from pathlib import Path
shared=None
def work(value):
    global shared
    shared=value
    values=[]
    values.append(value)
    with open("result.txt","w") as f:
        f.write(value)
    p=Path("out.txt")
    p.write_text(value)
    conn=sql.connect("db.sqlite")
    cursor=conn.cursor()
    cursor.execute("INSERT INTO t VALUES (?)",(value,))
    cursor.execute("SELECT * FROM t")
    cursor.execute(value)
    conn.commit()
    http.post("https://example.invalid",json=value)
    os.remove("temp.txt")
class Store:
    def __init__(self):
        self.items={}
    def update(self,x):
        self.value=x
        self.items["key"]=x
        self.value+=1
        del self.value
def shadow(open,http,unknown):
    open("path","w")
    http.post("https://example.invalid")
    unknown.write("data")
    unknown.execute_action("tap")
def rebind():
    f=open("result","w")
    f=object()
    f.write("x")
def process_env(value):
    os.environ["TEST_KEY"]=value
    sp.run(["example-command",value])
def nested(value):
    def inner():
        global shared
        shared=value
    return [value for value in range(3)]
def path_shadow(Path):
    p=Path("file")
    p.write_text("x")
""",
}

def fixture(focus=None):
    files=[N(relative_path=p,content=s,file_type=N(name="PYTHON")) for p,s in SOURCES.items()]
    ing=N(files=files,metadata=N(git_info={"commit":"fixture"}),get_python_files=lambda:files)
    e=build_architecture_evidence(ing);p=build_system_profile(e);c=build_component_model(e,p,offline=True)
    docs=dict(evidence=e,profile=p,components=c);g=build_graph(docs)
    r=build_resolution(ing,docs,g);cap=build_capabilities(project_graph(g,r))
    j=build_journeys(ing,docs,g,r,cap,focus=focus or ["app/main.py::main"],limit=len(focus or ["main"]))
    d=build_dataflow(ing,docs,g,r,cap,j)
    return ing,docs,g,r,cap,j,d

class EffectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args=fixture();cls.model=build_effects(*cls.args)
    def test_state_writes(self):
        m=self.model
        b={(e["category"],e["intent"]) for e in m["effects"] if e["evidence_tier"]=="direct_syntax"}
        self.assertTrue({("global_state","global_assign"),("object_state","attribute_assign"),
            ("collection_state","subscript_assign"),("object_state","attribute_augmented_assign"),("object_state","attribute_delete")}<=b)
    def test_typed_calls(self):
        m=self.model
        flags={(e["category"],e["intent"]) for e in m["effects"]}
        self.assertTrue({("filesystem","open_write_truncate_candidate"),("filesystem","file_write_candidate"),
            ("filesystem","write"),("filesystem","delete"),("database","sql_write_candidate"),
            ("database","sql_read_candidate"),("database","sql_unknown"),
            ("database","transaction_commit_candidate"),("network","outbound_request_candidate"),
            ("collection_state","list_append_candidate")}<=flags)
        self.assertTrue(all("INSERT" not in e["target"] for e in m["effects"]))
    def test_shadowing_and_name_only(self):
        m=build_effects(*fixture(["shadow","rebind","path_shadow"]))
        shadow=[e for e in m["effects"] if "::shadow@" in e["function_key"]]
        self.assertTrue(shadow)
        self.assertTrue(all(e["evidence_tier"]=="name_only_candidate" for e in shadow))
        self.assertFalse(any(e["category"]=="network" for e in shadow))
        rebound=[e for e in m["effects"] if "::rebind@" in e["function_key"] and e["target"]=="f.write"]
        self.assertEqual(rebound[0]["evidence_tier"],"name_only_candidate")
        path=[e for e in m["effects"] if "::path_shadow@" in e["function_key"]]
        self.assertTrue(all(e["evidence_tier"]=="name_only_candidate" for e in path))
    def test_propagation_and_anchors(self):
        m=self.model;j=m["journeys"][0];effects={e["id"]:e for e in m["effects"]}
        links={e["edge_id"]:e for e in self.args[5]["journeys"][0]["call_links"]}
        self.assertGreater(j["coverage"]["reachable_effects"],0)
        for r in j["impacts"]:
            cursor=j["root_function_id"]
            for eid in r["call_path_edge_ids"]:
                e=links[eid];self.assertEqual(cursor,e["caller_id"]);cursor=e["callee_id"]
            self.assertEqual(cursor,effects[r["effect_id"]]["function_id"])
        ns={n["id"] for n in self.args[6]["nodes"]}
        self.assertTrue(all(x in ns for e in m["effects"] for x in e["data_input_node_ids"]))
        self.assertTrue(any(e["data_input_node_ids"] for e in m["effects"] if e["category"]=="global_state"))
    def test_matched_witnesses(self):
        m=self.model;edges={e["id"]:e for e in self.args[6]["edges"]}
        effects={e["id"]:e for e in m["effects"]}
        self.assertGreater(m["coverage"]["input_witnesses"],0)
        for j in m["journeys"]:
            for w in j["input_witnesses"]:
                cur=w["origin_node"];stack=[]
                for eid in w["edge_ids"]:
                    e=edges[eid];self.assertEqual(cur,e["source"]);cur=e["target"]
                    if e["kind"]=="ARGUMENT_TO_PARAMETER":stack.append(e["call_edge_id"])
                    elif e["kind"]=="RETURN_TO_CALL_RESULT":self.assertEqual(stack.pop(),e["call_edge_id"])
                self.assertEqual(cur,w["input_node"]);self.assertIn(cur,effects[w["effect_id"]]["data_input_node_ids"])
                self.assertEqual(stack,w["open_call_stack"])
    def test_process_and_environment(self):
        m=build_effects(*fixture(["process_env"]))
        categories={e["category"] for e in m["effects"]}
        self.assertTrue({"environment_variable_state","process"}<=categories)
        self.assertFalse(any(e["runtime_verified"] for e in m["effects"]))
    def test_nested_omissions(self):
        m=build_effects(*fixture(["nested"]))
        self.assertEqual(m["coverage"]["effect_observations"],0)
        self.assertGreaterEqual(m["coverage"]["scope_omissions"],2)
    def test_reconstruction_and_tamper(self):
        self.assertEqual(verify_model(*self.args,self.model)["status"],"passed")
        bad=copy.deepcopy(self.model);bad["effects"].pop()
        with self.assertRaises(ValueError):verify_model(*self.args,bad)
        with self.assertRaises(ValueError):build_effects(*self.args,max_witnesses=0)
    def test_html_and_prior_fixture(self):
        m=copy.deepcopy(self.model);m["effects"][0]["target"]="<script>alert(1)</script>"
        h=explorer(m,self.args[5],self.args[6])
        self.assertNotIn("<script>alert(1)</script>",h)
        self.assertIn("Effect observations",h)
        ing,docs,g=call_fixture();r=build_resolution(ing,docs,g);c=build_capabilities(project_graph(g,r))
        j=build_journeys(ing,docs,g,r,c,focus=["app/entry.py::main"],limit=1);d=build_dataflow(ing,docs,g,r,c,j)
        self.assertEqual(verify_model(ing,docs,g,r,c,j,d,build_effects(ing,docs,g,r,c,j,d))["status"],"passed")
if __name__=="__main__":unittest.main()

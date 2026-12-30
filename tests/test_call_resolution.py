import copy
from types import SimpleNamespace as N
import unittest
from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.code_knowledge_graph import build_graph, digest
from src.ai.call_resolution import build_resolution, project_graph, verify
from src.ai.capability_model import build_capabilities

SOURCES={
    "app/worker.py": """class Base:
    def run(self):
        return 1
class Worker(Base):
    def __init__(self):
        pass
    def inherited(self):
        return self.run()
    def parent(self):
        return super().run()
class Holder:
    def __init__(self):
        self.worker = Worker()
    def execute(self):
        return self.worker.run()
class Mutable:
    def __init__(self):
        self.worker = Worker()
    def reset(self):
        self.worker = None
    def execute(self):
        return self.worker.run()
def helper():
    return 2
""",
    "app/entry.py": """from absl import app as launcher
from app.worker import Worker, helper
import json
import requests
def main(argv):
    w = Worker()
    w.run()
    alias = helper
    alias()
    w.inherited()
    json.dumps(argv)
    requests.get('https://example.invalid')
    print(argv)
def ambiguous(flag):
    w = Worker()
    if flag:
        w = None
    w.run()
def shadowed(Worker):
    w = Worker()
    w.run()
def duplicate():
    w = Worker()
    w.run(); w.run()
def attr_write():
    w = Worker()
    w.run = helper
    w.run()
def conditional(flag):
    if flag:
        w = Worker()
    w.run()
def before():
    w.run()
    w = Worker()
if __name__ == "__main__":
    launcher.run(main)
""",
    "app/multi.py": """from app.worker import Base
class Unknown(Other):
    def f(self):
        super().run()
class Multi(Base, Other):
    def f(self):
        self.run()
""",
}

def fixture():
    fs=[N(relative_path=p,content=s,file_type=N(name="PYTHON")) for p,s in SOURCES.items()]
    ing=N(files=fs,metadata=N(git_info={"commit":"fixture"}),get_python_files=lambda:fs)
    e=build_architecture_evidence(ing);p=build_system_profile(e);c=build_component_model(e,p,offline=True)
    docs=dict(evidence=e,profile=p,components=c)
    return ing,docs,build_graph(docs)

class ResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ing,cls.docs,cls.graph=fixture()
        cls.model=build_resolution(cls.ing,cls.docs,cls.graph)
    def upgrades(self,who):
        return [r for r in self.model["additional_candidates"] if "::"+who+"@" in r["caller_function_key"]]

    def test_constructor_alias_and_method(self):
        rules={r["rule"] for r in self.upgrades("main")}
        self.assertTrue({"constructor_init_candidate","local_constructor_method","local_function_alias"}<=rules)
        self.assertTrue(any("Base.run" in r["callee_function_key"] for r in self.upgrades("main")))

    def test_inherited_and_super(self):
        self.assertEqual(self.upgrades("Worker.inherited")[0]["rule"],"self_or_cls_method_candidate")
        self.assertEqual(self.upgrades("Worker.parent")[0]["rule"],"single_known_base_super")

    def test_fields(self):
        self.assertEqual(self.upgrades("Holder.execute")[0]["rule"],"constructor_field_method_candidate")
        self.assertFalse(self.upgrades("Mutable.execute"))

    def test_rebinding_and_ambiguous(self):
        for who in ("ambiguous","shadowed","attr_write","conditional","before","duplicate"):
            self.assertFalse(any(r["callee_expression"]=="w.run" for r in self.upgrades(who)),who)
        self.assertFalse(self.upgrades("Unknown.f"))
        self.assertFalse(self.upgrades("Multi.f"))

    def test_callback(self):
        self.assertEqual(len(self.model["callback_declarations"]),1)
        self.assertIn("::main@",self.model["callback_declarations"][0]["function_id"])
        g=project_graph(self.graph,self.model)
        cap=build_capabilities(g)
        m=next(r for r in cap["candidates"] if r["title"]=="main")
        self.assertEqual(m["category"],"declared_operation_candidate")
        self.assertTrue(any("absl.app.run" in d["label"] for d in cap["declarations"]))
        self.assertEqual(verify(self.ing,self.docs,self.graph,self.model,cap)["status"],"passed")

    def test_coverage_and_original_graph(self):
        d=digest(self.graph)
        g=project_graph(self.graph,self.model)
        c=self.model["coverage"]
        self.assertEqual(c["lexical_calls"],c["combined_resolved_candidates"]+c["remaining_unresolved"])
        self.assertGreater(c["new_resolved_candidates"],0)
        self.assertEqual(d,digest(self.graph))
        self.assertEqual(sum(e["kind"]=="CALLS_STATIC" for e in g["edges"]),c["combined_resolved_candidates"])
        self.assertEqual(sum(e["kind"]=="HAS_UNRESOLVED_CALL" for e in g["edges"]),c["remaining_unresolved"])
        for k in ("external_import_candidate","standard_library_import_candidate","builtin_name_candidate","dynamic_or_unknown"):
            self.assertGreater(c["remaining_categories"][k],0)

    def test_tampering_and_snapshot(self):
        m=copy.deepcopy(self.model);m["additional_candidates"][0]["callee_id"]="invented"
        with self.assertRaises(ValueError):verify(self.ing,self.docs,self.graph,m)
        ing,docs,g=fixture();ing.files[0].content+="\n# changed"
        with self.assertRaises(ValueError):build_resolution(ing,docs,g)

    def test_no_network_or_runtime(self):
        self.assertFalse(self.model["runtime_verified"])
        self.assertTrue(all(r["status"]=="additional_static_candidate" for r in self.model["additional_candidates"]))
        self.assertEqual(self.model,build_resolution(self.ing,self.docs,self.graph))

if __name__=="__main__":unittest.main()

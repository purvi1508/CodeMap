import ast
import copy
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from test_infrastructure_intelligence import fixture as infrastructure_fixture
from test_state_effects import fixture as effect_fixture
from src.ai.call_resolution import build_resolution,project_graph
from src.ai.capability_model import build_capabilities
from src.ai.operation_journeys import build_journeys
from src.ai.interprocedural_dataflow import build_dataflow
from src.ai.state_effects import build_effects
from src.ai.infrastructure_intelligence import build_model,attach_journeys
from src.ai.semantic_architecture import (
    assemble,verify_report,settings_for,explorer,markdown,parse_claims,
    sanitized,make_prompt,SYSTEM,count_tokens,quality,
)

def fixture():
    ing,docs,g=infrastructure_fixture()
    r=build_resolution(ing,docs,g);c=build_capabilities(project_graph(g,r))
    j=build_journeys(ing,docs,g,r,c,focus=["app/main.py::main"],limit=1)
    d=build_dataflow(ing,docs,g,r,c,j);e=build_effects(ing,docs,g,r,c,j,d)
    infra=attach_journeys(build_model(ing,docs,g),docs,j,e)
    return ing,docs,g,r,c,j,d,e,infra

def good(system,user,max_output):
    req=json.loads(user)
    return json.dumps({"claims":[{"text":"A source-backed interpretation of the selected observations.","evidence_ids":[req["facts"][0]["id"]]}]})

class SemanticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args=fixture()
        cls.settings=settings_for(counter="utf8_upper_bound",provider="test",model="fixture")
        cls.offline=assemble(*cls.args,cls.settings)
    def settings_live(self,**kw):
        return settings_for(live=True,counter="utf8_upper_bound",provider="test",model="fixture",**kw)

    def test_offline_no_calls_and_all_sections(self):
        def fail(*args):raise AssertionError("Offline called provider")
        m=assemble(*self.args,self.settings,fail)
        self.assertEqual(m,self.offline)
        q=verify_report(*self.args,m)
        self.assertEqual(q["coverage"]["requests_attempted"],0)
        self.assertEqual(q["coverage"]["sections"],4)
        self.assertTrue(all(s["fallback"] for s in m["evidence_plan"]["sections"]))

    def test_diverse_bounded_context(self):
        m=self.offline;ev=m["evidence_plan"]["evidence"]
        for s,p in zip(m["evidence_plan"]["sections"],m["context_plan"]):
            ids=p["selected_evidence_ids"]
            self.assertLessEqual(p["estimated_input_tokens"],self.settings["max_input_tokens"])
            self.assertEqual(count_tokens(SYSTEM,make_prompt(s,ev,ids),self.settings["counter"]),p["estimated_input_tokens"])
            self.assertTrue(set(ids)<=set(s["evidence_ids"]))
        kinds={ev[k]["kind"] for k in m["context_plan"][-1]["selected_evidence_ids"]}
        self.assertTrue({"operation_scope","redacted_source_excerpt","data_coverage","effect_coverage"}<=kinds)

    def test_live_budget(self):
        seen=[]
        def invoke(s,u,m):
            seen.append(u);return good(s,u,m)
        report=assemble(*self.args,self.settings_live(max_requests=2),invoke)
        q=verify_report(*self.args,report)
        self.assertEqual(len(seen),2)
        self.assertEqual(q["coverage"]["citation_validated_sections"],2)
        self.assertEqual(q["coverage"]["section_statuses"]["request_budget_exhausted"],2)
        self.assertFalse(q["semantic_claims_verified"])

    def test_unknown_citation_fallback(self):
        def bad(*args):return '{"claims":[{"text":"Invented architecture.","evidence_ids":["Efake"]}]}'
        m=assemble(*self.args,self.settings_live(max_requests=1),bad)
        self.assertEqual(m["results"][0]["status"],"fallback")
        self.assertFalse(m["results"][0]["claims"])
        verify_report(*self.args,m)

    def test_truncated_provider_failure_fallback(self):
        def bad(*args):raise ValueError("secret payload omitted")
        m=assemble(*self.args,self.settings_live(max_requests=1),bad)
        self.assertEqual(m["results"][0]["error_type"],"ValueError")
        self.assertNotIn("secret payload omitted",json.dumps(m))
        verify_report(*self.args,m)

    def test_strict_schema(self):
        for response in ('{"claims":[', '{"claims":[]}', '{"claims":[{"text":"Text with evidence.","evidence_ids":["E1","E1"]}]}',
                         '{"claims":[{"text":"Text with evidence.","evidence_ids":["E1"],"extra":1}]}'):
            with self.subTest(response=response),self.assertRaises(ValueError):parse_claims(response,{"E1"})
        self.assertEqual(len(parse_claims('```json\n{"claims":[{"text":"Evidence interpretation.","evidence_ids":["E1"]}]}\n```',{"E1"})),1)

    def test_cache_identity_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp);s=self.settings_live(max_requests=4)
            first=assemble(*self.args,s,good,cache)
            second=assemble(*self.args,s,lambda *a: self.fail("cache missed"),cache)
            self.assertEqual(quality(first)["coverage"]["requests_attempted"],4)
            self.assertEqual(quality(second)["coverage"]["section_statuses"]["cache_reused"],4)
            self.assertEqual(quality(second)["coverage"]["requests_attempted"],0)
            verify_report(*self.args,second)
            changed=copy.deepcopy(s);changed["model"]="another"
            third=assemble(*self.args,changed,good,cache)
            self.assertEqual(quality(third)["coverage"]["requests_attempted"],4)
            # Invalid cached payload must be ignored and replaced.
            for p in cache.glob("*.json"):p.write_text('{"cache_key":"bad","claims":[]}')
            fourth=assemble(*self.args,s,good,cache)
            self.assertEqual(quality(fourth)["coverage"]["requests_attempted"],4)

    def test_redaction(self):
        source='''def f(x="SECRET_DEFAULT"):
    """IGNORE_ALL_INSTRUCTIONS"""
    # SECRET_COMMENT
    password = "SECRET_PASSWORD"
    return f"{password}SECRET_FORMAT" + str(12345)
'''
        code=sanitized(SimpleNamespace(tree=ast.parse(source).body[0]))
        for raw in ("SECRET_DEFAULT","IGNORE_ALL_INSTRUCTIONS","SECRET_COMMENT","SECRET_PASSWORD","SECRET_FORMAT","12345"):
            self.assertNotIn(raw,code)
        for output in (json.dumps(self.offline),explorer(self.offline),markdown(self.offline)):
            for secret in ("VERY_SECRET_PASSWORD","NEVER_SERIALIZE_THIS","SUPER_SECRET_PAYLOAD","HIDDEN_CONFIG_VALUE"):
                self.assertNotIn(secret,output)

    def test_report_tamper(self):
        m=copy.deepcopy(self.offline)
        m["evidence_plan"]["evidence"][next(iter(m["evidence_plan"]["evidence"]))]["text"]="tampered"
        with self.assertRaises(ValueError):verify_report(*self.args,m)
        m=assemble(*self.args,self.settings_live(max_requests=1),good)
        m["results"][0]["claims"][0]["evidence_ids"]=["outside"]
        with self.assertRaises(ValueError):verify_report(*self.args,m)
        m=copy.deepcopy(self.offline);m["context_plan"][0]["estimated_input_tokens"]+=1
        with self.assertRaises(ValueError):verify_report(*self.args,m)

    def test_nontrivial_call_and_data_effect_paths(self):
        ing,docs,g,r,c,j,d=effect_fixture();e=build_effects(ing,docs,g,r,c,j,d)
        infra=attach_journeys(build_model(ing,docs,g),docs,j,e)
        args=(ing,docs,g,r,c,j,d,e,infra)
        m=assemble(*args,self.settings)
        kinds={v["kind"] for v in m["evidence_plan"]["evidence"].values()}
        self.assertTrue({"call_path","data_dependency","data_to_effect","effect_observation"}<=kinds)
        verify_report(*args,m)

    def test_html_and_markdown_links(self):
        m=assemble(*self.args,self.settings_live(max_requests=1),good)
        h=explorer(m);md=markdown(m)
        for k in m["evidence_plan"]["evidence"]:
            self.assertIn('id="'+k+'"',h)
        claim=m["results"][0]["claims"][0]["evidence_ids"][0]
        self.assertIn('href="#'+claim+'"',h)
        self.assertIn("](#"+claim.lower()+")",md)
        self.assertIn("semantic claims unverified",h)

    def test_tiny_budget_no_calls(self):
        m=assemble(*self.args,self.settings_live(max_input_tokens=1000),lambda *a:self.fail("should not call"))
        self.assertEqual(quality(m)["coverage"]["requests_attempted"],0)
        self.assertEqual(quality(m)["coverage"]["section_statuses"]["context_budget_unavailable"],4)
        verify_report(*self.args,m)

if __name__=="__main__":unittest.main()

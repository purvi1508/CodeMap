import copy
import json
from pathlib import Path
import tempfile
import unittest
from test_unified_explorer import make_fixture
from src.ai.unified_explorer import quality as explorer_quality
from src.ai.repository_qa import Index, answer, verify, settings, load_explorer, render, plan, prompt, SYSTEM, count_tokens, main


def good(system,user,max_output):
    facts=json.loads(user)["facts"]
    return json.dumps({"claims":[{"text":"A static source observation is available.","evidence_ids":[facts[0]["id"]]}]})


class RepositoryQATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=make_fixture(True,True)[3]
        cls.infra=make_fixture(False)[3]
        cls.s=settings(counter="utf8_upper_bound")

    def live(self,**kw):
        return settings(live=True,counter="utf8_upper_bound",**kw)

    def test_offline_deterministic(self):
        q="How does main call worker and write data?"
        r=answer(self.model,q,self.s,invoke=lambda *a:self.fail("Offline provider invoked"))
        self.assertEqual(r,answer(self.model,q,self.s))
        self.assertEqual(verify(self.model,r)["requests_attempted"],0)
        self.assertTrue(r["evidence"])

    def test_overview_priority(self):
        r=answer(self.model,"What does this application do?",self.s)
        self.assertEqual(next(iter(r["evidence"].values()))["kind"],"overview")

    def test_database_grounding(self):
        r=answer(self.model,"Where is the database accessed?",self.s)
        self.assertTrue(any(f["kind"]=="effect" and "database" in f["text"] for f in r["evidence"].values()))
        self.assertTrue(any(f["source_refs"] for f in r["evidence"].values()))

    def test_deployment_requires_evidence(self):
        r=answer(self.model,"Where are Kubernetes services?",self.s)
        self.assertEqual(r["status"],"insufficient_evidence")
        report=answer(self.infra,"How is the application deployed?",self.s)
        self.assertTrue(any(f["kind"] in {"infra","deployment"} for f in report["evidence"].values()))

    def test_call_direction(self):
        ix=Index(self.model);r=ix.retrieve("Who calls work?")
        self.assertTrue(r["ranked"])
        for x in r["ranked"]:
            f=ix.facts[x["id"]];self.assertEqual(f["kind"],"call")
            self.assertEqual(ix.edges[f["record"]]["target"],ix.resolve("work"))

    def test_explicit_directed_path(self):
        r=answer(self.model,"How are main and work connected?",self.s,"main","work")
        self.assertEqual(r["retrieval"]["path"]["status"],"static_path_found")
        self.assertEqual(len(r["retrieval"]["path"]["edge_ids"]),1)
        self.assertEqual(verify(self.model,r)["evidence_records"],1)

    def test_no_reverse_path(self):
        r=answer(self.model,"Path back to main?",self.live(),"work","main",lambda *a:self.fail("No evidence"))
        self.assertEqual(r["status"],"insufficient_evidence")
        self.assertEqual(r["retrieval"]["path"]["status"],"not_found_within_bounds")

    def test_ambiguous_or_invalid_selector(self):
        with self.assertRaises(ValueError):Index(self.model).resolve("not_a_function")
        with self.assertRaises(ValueError):answer(self.model,"Find route",self.s,"main",None)

    def test_unknown_question_no_provider(self):
        r=answer(self.model,"How does zzyyxxunicorn operate?",self.live(),invoke=lambda *a:self.fail("No evidence"))
        self.assertEqual(r["status"],"insufficient_evidence")
        self.assertEqual(r["requests_attempted"],0)

    def test_data_and_effect_witness(self):
        ix=Index(self.model)
        kinds={f["kind"] for f in ix.facts.values()}
        self.assertTrue({"data_path","effect_path","graph_path"}<=kinds)
        r=answer(self.model,"How does data travel throughout to generate the answer?",self.s)
        self.assertTrue(any(f["kind"]=="data_path" for f in r["evidence"].values()))

    def test_live_schema_and_budget(self):
        called=[]
        def provider(sys,user,out):
            called.append(user)
            self.assertLessEqual(count_tokens(sys,user,"utf8_upper_bound"),4500)
            self.assertEqual(out,1800)
            return good(sys,user,out)
        r=answer(self.model,"Explain application architecture",self.live(),invoke=provider)
        self.assertEqual(len(called),1);self.assertEqual(r["status"],"citation_validated")
        self.assertEqual(verify(self.model,r)["claims"],1)
        # Never send prior LLM claims or redacted source excerpts.
        self.assertNotIn("A source-backed interpretation of the selected observations.",called[0])
        self.assertNotIn("redacted_source_excerpt",called[0])

    def test_invalid_citations_fallback(self):
        r=answer(self.model,"Where is the database accessed?",self.live(),invoke=lambda *a:'{"claims":[{"text":"Unsupported response.","evidence_ids":["Qfake"]}]}')
        self.assertEqual(r["status"],"provider_or_response_fallback");self.assertEqual(r["claims"],[])
        self.assertEqual(verify(self.model,r)["requests_attempted"],1)

    def test_provider_exception_no_leak(self):
        def fail(*a):raise ValueError("SECRET_ERROR")
        r=answer(self.model,"Architecture overview",self.live(),invoke=fail)
        self.assertNotIn("SECRET_ERROR",json.dumps(r));self.assertEqual(r["error_type"],"ValueError")

    def test_tiny_context_fallback(self):
        r=answer(self.model,"Architecture overview "+("x"*900),self.live(max_input_tokens=1000),invoke=lambda *a:self.fail("No context budget"))
        self.assertFalse(r["context_ids"])
        self.assertEqual(r["requests_attempted"],0)

    def test_tamper_rejected(self):
        r=answer(self.model,"Architecture overview",self.live(),invoke=good)
        for key,value in [("explorer_sha256","bad"),("requests_attempted",2),("context_ids",[]),("claims",[{"text":"Invented claim.","evidence_ids":["Qbad"]}])]:
            m=copy.deepcopy(r);m[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):verify(self.model,m)

    def test_html_escape(self):
        r=answer(self.model,"Architecture overview <script>alert(1)</script>",self.s)
        self.assertNotIn("<script>",render(r));self.assertFalse(r["runtime_verified"])

    def test_explorer_digest_and_cli_round_trip(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/"explorer";root.mkdir();out=Path(t)/"answer"
            (root/"explorer_model.json").write_text(json.dumps(self.model));(root/"explorer_quality.json").write_text(json.dumps(explorer_quality(self.model)))
            self.assertEqual(load_explorer(root),self.model)
            args=["--explorer-dir",str(root),"--output-dir",str(out)]
            self.assertEqual(main(["ask",*args,"--question","Architecture overview"]),0)
            self.assertEqual(main(["verify",*args]),0)
            (out/"answer.html").write_text("tampered")
            self.assertEqual(main(["verify",*args]),1)
            q=json.loads((root/"explorer_quality.json").read_text());q["model_sha256"]="bad";(root/"explorer_quality.json").write_text(json.dumps(q))
            with self.assertRaises(ValueError):load_explorer(root)

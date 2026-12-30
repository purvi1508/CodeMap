"""Regression tests for operation-first retrieval; no network/provider required."""
import copy
import json
import tempfile
from pathlib import Path
import unittest

from test_state_effects import fixture
from src.ai.state_effects import build_effects
from src.ai.infrastructure_intelligence import build_model as build_infra, attach_journeys
from src.ai.semantic_architecture import assemble, settings_for
from src.ai.unified_explorer import build_model, verified_inputs, quality as explorer_quality
from src.ai.code_knowledge_graph import ARTIFACTS
from src.ai.repository_qa import answer, verify, render, settings, main

QUESTION = "How does data travel through the evaluation operation?"
ROOT = "app/main.py::main"
OTHER = "app/worker.py::shadow"


class ScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ing, docs, g, r, c, j, d = fixture([ROOT, OTHER])
        e = build_effects(ing, docs, g, r, c, j, d)
        infra = attach_journeys(build_infra(ing, docs, g), docs, j, e)
        args = ing, docs, g, r, c, j, d, e, infra
        sem = assemble(*args, settings_for(counter="utf8_upper_bound", provider="test", model="fixture"))
        reports = verified_inputs(ing, docs, {k: ARTIFACTS[k][0] for k in docs}, g, r, c, j, d, e, infra, sem)
        cls.model = build_model(docs, g, r, c, j, d, e, infra, sem, reports, "Multi-operation fixture")

    def s(self, live=False, **kw):
        return settings(live=live, counter="utf8_upper_bound", **kw)

    def test_original_ambiguous_question_requires_selection(self):
        r = answer(self.model, QUESTION, self.s(True), invoke=lambda *a: self.fail("No provider call"))
        self.assertEqual(r["status"], "clarification_required")
        self.assertEqual(r["requests_attempted"], 0)
        self.assertEqual(len(r["retrieval"]["operation_scope"]["available_operations"]), 2)
        self.assertFalse(r["evidence"])
        self.assertIn("--operation", render(r))
        verify(self.model, r)

    def test_scope_and_typed_data_witnesses(self):
        r = answer(self.model, QUESTION, self.s(), operation=ROOT)
        scope = r["retrieval"]["operation_scope"]
        op = next(o for o in self.model["operations"] if o["root_function_id"] == scope["root_function_id"])
        allowed = set(op["data"]["function_ids"])
        facts = list(r["evidence"].values())
        self.assertEqual([f["kind"] for f in facts[:3]], ["operation", "data_gap", "data_path"])
        self.assertGreater(scope["root_input_return_witnesses"], 0)
        self.assertEqual(facts[2]["record"]["endpoint_kind"], "root_return_candidate")
        self.assertTrue(any(f["kind"] == "data" for f in facts))
        for f in facts:
            self.assertNotIn("shadow@", f["text"])
            self.assertNotEqual(f["kind"], "effect")
            self.assertTrue(set(f["entity_ids"]) <= allowed)
            if f["kind"] == "data_path":
                self.assertTrue(f["source_refs"])
                self.assertTrue(f["record"]["edge_ids"])
        verify(self.model, r)

    def test_no_witness_reports_gap(self):
        r = answer(self.model, QUESTION, self.s(), operation=OTHER)
        self.assertEqual(r["retrieval"]["operation_scope"]["root_input_return_witnesses"], 0)
        self.assertTrue(any(f["kind"] == "data_gap" and "No complete" in f["text"] for f in r["evidence"].values()))
        self.assertFalse(any(f["kind"] == "data_path" for f in r["evidence"].values()))
        verify(self.model, r)

    def test_qualified_root_selection(self):
        r = answer(self.model, "How does data travel through app/main.py::main?", self.s())
        self.assertEqual(r["retrieval"]["operation_scope"]["status"], "qualified_root_match")
        verify(self.model, r)

    def test_nonexpanded_root_rejected(self):
        with self.assertRaises(ValueError):
            answer(self.model, QUESTION, self.s(), operation="app/worker.py::work")

    def test_tiny_fact_budget_no_incomplete_prompt(self):
        r = answer(self.model, QUESTION, self.s(True, max_facts=1), operation=ROOT,
                   invoke=lambda *a: self.fail("No provider call without coverage"))
        self.assertEqual(r["status"], "context_budget_unavailable")
        verify(self.model, r)

    def test_provider_only_call_context_rejected(self):
        def provider(system, user, budget):
            fact = next(f for f in json.loads(user)["facts"] if f["kind"] == "operation")
            return json.dumps({"claims":[{"text":"The operation has static calls.", "evidence_ids":[fact["id"]]}]})
        r = answer(self.model, QUESTION, self.s(True), operation=ROOT, invoke=provider)
        self.assertEqual(r["status"], "provider_or_response_fallback")
        self.assertFalse(r["claims"])
        verify(self.model, r)

    def test_live_cited_witness_and_scope_tamper(self):
        def provider(system, user, budget):
            fact = next(f for f in json.loads(user)["facts"] if f["kind"] == "data_path")
            return json.dumps({"claims":[{"text":"A static input-to-return candidate is available.", "evidence_ids":[fact["id"]]}]})
        r = answer(self.model, QUESTION, self.s(True), operation=ROOT, invoke=provider)
        self.assertEqual(r["status"], "citation_validated")
        verify(self.model, r)
        bad = copy.deepcopy(r)
        bad["selectors"]["operation"] = OTHER
        with self.assertRaises(ValueError):
            verify(self.model, bad)

    def test_scoped_effects_stay_with_root(self):
        r = answer(self.model, "What effects does this operation have?", self.s(), operation=OTHER)
        self.assertTrue(any(f["kind"] == "effect" for f in r["evidence"].values()))
        self.assertFalse(any("app/main.py" in f["text"] for f in r["evidence"].values()))

    def test_cli_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)/"explorer"; root.mkdir()
            (root/"explorer_model.json").write_text(json.dumps(self.model))
            (root/"explorer_quality.json").write_text(json.dumps(explorer_quality(self.model)))
            args = ["--explorer-dir", str(root), "--output-dir", str(Path(t)/"answer")]
            self.assertEqual(main(["ask", *args, "--question", QUESTION, "--operation", ROOT]), 0)
            self.assertEqual(main(["verify", *args]), 0)


if __name__ == "__main__":
    unittest.main()

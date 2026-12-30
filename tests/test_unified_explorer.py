import copy
import json
from pathlib import Path
import re
import unittest
from test_semantic_architecture import fixture, good
from test_state_effects import fixture as effect_fixture
from src.ai.code_knowledge_graph import ARTIFACTS
from src.ai.semantic_architecture import assemble, settings_for
from src.ai.state_effects import build_effects
from src.ai.infrastructure_intelligence import build_model as build_infra, attach_journeys
from src.ai.unified_explorer import build_model, verified_inputs, validate_links, html_page, quality


def make_fixture(complex_case=False, live=False):
    if complex_case:
        ing, docs, g, r, c, j, d = effect_fixture()
        e = build_effects(ing, docs, g, r, c, j, d)
        infra = attach_journeys(build_infra(ing, docs, g), docs, j, e)
        args = (ing, docs, g, r, c, j, d, e, infra)
    else:
        args = fixture()
    ing, docs, g, *rest = args
    names = {k: ARTIFACTS[k][0] for k in docs}
    sem = assemble(*args, settings_for(live=live, max_requests=4, counter="utf8_upper_bound",
                   provider="test", model="fixture"), good if live else None)
    reports = verified_inputs(ing, docs, names, g, *rest, sem)
    return args, sem, reports, build_model(docs, g, *rest, sem, reports, "CodeMap fixture")


class ExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args, cls.sem, cls.reports, cls.model = make_fixture(True, True)
        cls.simple = make_fixture()[3]

    def test_reproducible_payload_and_html(self):
        _, docs, g, *rest = self.args
        m = build_model(docs, g, *rest, self.sem, self.reports, "CodeMap fixture")
        self.assertEqual(m, self.model)
        self.assertEqual(html_page(m), html_page(self.model))
        self.assertEqual(quality(m), quality(self.model))

    def test_verified_upstream_and_no_llm_requests(self):
        q = quality(self.model)
        self.assertEqual(q["additional_llm_requests"], 0)
        self.assertFalse(q["runtime_verified"])
        self.assertFalse(q["semantic_claims_verified"])
        self.assertEqual(len(q["upstream_statuses"]), 7)

    def test_nontrivial_connectivity(self):
        m = self.model
        self.assertTrue(m["operations"][0]["static_path_witnesses"])
        self.assertTrue(m["operations"][0]["data"]["trace_witnesses"])
        self.assertTrue(m["operations"][0]["effects"]["input_witnesses"])
        validate_links(m)

    def test_ownership_and_inventory(self):
        m = self.model
        kinds = [n["kind"] for n in m["graph"]["nodes"]]
        self.assertEqual(kinds.count("module"), m["coverage"]["modules"])
        self.assertTrue(all(n["component_id"] for n in m["graph"]["nodes"] if n["kind"] == "function"))

    def test_bad_path_rejected(self):
        m = copy.deepcopy(self.model)
        w = m["operations"][0]["data"]["trace_witnesses"][0]
        w["end_node"] = "missing"
        with self.assertRaises(ValueError):
            validate_links(m)

    def test_bad_graph_endpoint_rejected(self):
        m = copy.deepcopy(self.model)
        m["graph"]["edges"][0]["target"] = "missing"
        with self.assertRaises(ValueError):
            validate_links(m)

    def test_bad_citation_rejected(self):
        m = copy.deepcopy(self.model)
        m["semantic"]["results"][0]["claims"][0]["evidence_ids"] = ["missing"]
        with self.assertRaises(ValueError):
            validate_links(m)

    def test_upstream_semantic_tampering_rejected(self):
        ing, docs, g, *rest = self.args
        sem = copy.deepcopy(self.sem)
        sem["evidence_plan"]["sections"][0]["title"] = "tampered"
        with self.assertRaises(ValueError):
            verified_inputs(ing, docs, {k: ARTIFACTS[k][0] for k in docs}, g, *rest, sem)

    def test_inert_json_embedding_and_offline_policy(self):
        m = copy.deepcopy(self.model)
        m["project_name"] = '</script><script>alert("injection")</script>&'
        h = html_page(m)
        payload = re.search(r'<script type="application/json" id="model">(.*?)</script>', h, re.S).group(1)
        self.assertEqual(json.loads(payload), m)
        self.assertNotIn(m["project_name"], h)
        self.assertIn("connect-src 'none'", h)
        self.assertNotIn("innerHTML", h)

    def test_deployment_metadata_and_offline_fallback(self):
        m = self.simple
        self.assertGreater(m["infrastructure"]["coverage"]["declared_resources"], 0)
        self.assertTrue(all(not r["claims"] for r in m["semantic"]["results"]))
        self.assertEqual(quality(m)["status"], "passed_with_warnings")
        for secret in ("VERY_SECRET_PASSWORD", "NEVER_SERIALIZE_THIS", "SUPER_SECRET_PAYLOAD", "HIDDEN_CONFIG_VALUE"):
            self.assertNotIn(secret, html_page(m))

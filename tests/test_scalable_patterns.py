import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy

from src.ai import scalable_patterns as sp
from src.architecture_pipeline import PipelineState, PipelineConfig, STAGES, stage_patterns


def make_fixture(n=3):
    snapshot={"ingested_file_digest":"test"}
    modules=[{"id":f"m{i}","file":f"m{i}.py","function_ids":[f"F{i}"],"class_ids":[]} for i in range(n)]
    ref=lambda i:{"file":f"m{i}.py","start_line":1,"end_line":68}
    functions=[{"id":f"F{i}","name":"compute","module":f"m{i}","source":ref(i),"complexity":12} for i in range(n)]
    evidence={"schema_version":"1.0","snapshot":snapshot,"modules":modules,"functions":functions,
              "classes":[],"imports":[],"call_sites":[],"coverage":{}}
    component={"schema_version":"1.0","evidence_snapshot":snapshot,
               "components":[{"id":f"C{i}","module_ids":[f"m{i}"]} for i in range(n)]}
    return evidence,component


def fake_reply(client,prompt,cap):
    return {r["id"]:"Review the evidence and add focused tests." for r in json.loads(prompt)}


class PatternTests(unittest.TestCase):
    def setUp(self):
        self.e,self.c=make_fixture()
        self.addCleanup(patch.stopall)
        self.settings=patch.object(sp,"_settings",return_value=(4500,2500,8000)).start()
        self.estimate=patch.object(sp,"_estimate",side_effect=lambda p:512+len(p)//4).start()
        self.client=patch.object(sp,"_client",return_value=object()).start()
        self.request=patch.object(sp,"_request",side_effect=fake_reply).start()

    def test_offline_all_findings_no_provider(self):
        original=deepcopy(self.e)
        out=sp.build_pattern_report(self.e,self.c,offline=True,limit=1)
        self.assertEqual(out["coverage"]["candidates"],6)
        self.assertEqual(out["semantic_review"]["attempts"],0)
        self.settings.assert_not_called()
        self.client.assert_not_called()
        self.request.assert_not_called()
        self.assertEqual(self.e,original)
        self.assertTrue(all(p["source_refs"] and not p["claim_verified"] for p in out["anti_patterns"]))

    def test_limit_preserves_unselected_static_findings(self):
        out=sp.build_pattern_report(self.e,self.c,limit=2)
        self.assertEqual(out["coverage"]["candidates"],6)
        self.assertEqual(out["semantic_review"]["enriched"],2)
        selected=[r for r in out["anti_patterns"] if r["selected_for_semantic_review"]]
        self.assertEqual(len({r["component_ids"][0] for r in selected}),2)
        self.assertTrue(all("llm_recommendation" in r for r in selected))

    def test_invented_ids_rejected_static_facts_preserved(self):
        self.request.side_effect=lambda *a:{"invented":"new pattern"}
        out=sp.build_pattern_report(self.e,self.c,max_requests=2)
        self.assertEqual(out["semantic_review"]["enriched"],0)
        self.assertEqual(out["semantic_review"]["attempts"],2)
        baseline=sp.collect_candidates(self.e,self.c)
        self.assertEqual([(r["id"],r["metrics"],r["evidence"]) for r in out["anti_patterns"]],
                         [(r["id"],r["metrics"],r["evidence"]) for r in baseline])
        self.assertEqual(out["coverage"]["candidates"],6)
        self.assertTrue(all("llm_recommendation" not in r for r in out["anti_patterns"]))

    def test_recover_truncation_by_split(self):
        count=[]
        def request(c,p,o):
            count.append(len(json.loads(p)))
            if len(count)==1: raise sp.InvalidResponse("truncated")
            return fake_reply(c,p,o)
        self.request.side_effect=request
        out=sp.build_pattern_report(self.e,self.c)
        self.assertEqual(count,[6,3,3])
        self.assertEqual(out["semantic_review"]["enriched"],6)
        self.assertEqual(out["semantic_review"]["requests"][0]["failure_reason"],"truncated")

    def test_provider_fault_stops_without_private_message(self):
        self.request.side_effect=RuntimeError("PRIVATE_SECRET")
        out=sp.build_pattern_report(self.e,self.c)
        self.assertEqual(out["semantic_review"]["attempts"],1)
        self.assertNotIn("PRIVATE_SECRET",json.dumps(out))

    def test_no_budget_no_provider(self):
        out=sp.build_pattern_report(self.e,self.c,max_requests=0)
        self.assertEqual(out["semantic_review"]["attempts"],0)
        self.settings.assert_not_called()
        self.client.assert_not_called()

    def test_tpm_guard(self):
        self.settings.return_value=(4500,2500,2000)
        out=sp.build_pattern_report(self.e,self.c)
        self.assertEqual(out["semantic_review"]["status"],"fallback")
        self.request.assert_not_called()

    def test_snapshot_and_membership_fail_closed(self):
        bad=deepcopy(self.c); bad["evidence_snapshot"]={"ingested_file_digest":"other"}
        with self.assertRaisesRegex(ValueError,"snapshot"): sp.collect_candidates(self.e,bad)
        bad=deepcopy(self.c); bad["components"][0]["module_ids"].append("m1")
        with self.assertRaisesRegex(ValueError,"ownership"): sp.collect_candidates(self.e,bad)

    def test_cycles_only_resolved_imports(self):
        for a,b in [(0,1),(1,0),(1,2)]:
            self.e["imports"].append({"module":f"m{a}","target_module":f"m{b}",
                 "kind":"internal_static_candidate","source":{"file":f"m{a}.py","start_line":1,"end_line":1}})
        self.e["imports"].append({"module":"m2","target_module":"m1","kind":"unresolved_or_third_party_candidate",
                                 "source":{"file":"m2.py","start_line":1,"end_line":1}})
        cycles=[r for r in sp.collect_candidates(self.e,self.c) if r["rule"]=="import_scc"]
        self.assertEqual(len(cycles),1)
        self.assertEqual(cycles[0]["module_ids"],["m0","m1"])
        self.assertEqual(cycles[0]["component_ids"],["C0","C1"])

    def test_missing_measurement_not_assumed(self):
        self.e["functions"][0].pop("complexity")
        self.e["functions"][0]["source"].pop("end_line")
        self.assertFalse(any(r["matched_entity_id"]=="F0" for r in sp.collect_candidates(self.e,self.c)))

    def test_django_requires_all_roles(self):
        for i,(filename,imp) in enumerate([("models.py","django.db"),("urls.py","django.urls"),("views.py","django.shortcuts")]):
            self.e["modules"][i]["file"]=filename
            self.e["imports"].append({"module":f"m{i}","import_module":imp,
                 "kind":"unresolved_or_third_party_candidate","source":{"file":filename,"start_line":1,"end_line":1}})
        self.assertEqual(sum(r["rule"]=="django_mvt_hint" for r in sp.collect_candidates(self.e,self.c)),1)
        self.e["imports"].pop()
        self.assertFalse(any(r["rule"]=="django_mvt_hint" for r in sp.collect_candidates(self.e,self.c)))

    def test_factory_name_alone_insufficient(self):
        self.e["functions"][0]["name"]="create_object"
        self.assertFalse(any(r["rule"]=="factory_hint" for r in sp.collect_candidates(self.e,self.c)))
        self.e["classes"]=[{"id":"K","module":"m0","name":"Thing","method_ids":[],
                            "source":{"file":"m0.py","start_line":70,"end_line":80}}]
        self.e["call_sites"]=[{"caller_id":"F0","callee_expression":"Thing",
                               "source":{"file":"m0.py","start_line":12,"end_line":12}}]
        self.assertEqual(sum(r["rule"]=="factory_hint" for r in sp.collect_candidates(self.e,self.c)),1)

    def test_large_graph_no_recursion_and_bounded_selection(self):
        graph={str(i):{str((i+1)%2500)} for i in range(2500)}
        self.assertEqual(len(list(sp._scc(graph))[0]),2500)
        e,c=make_fixture(373)
        out=sp.build_pattern_report(e,c,limit=24,max_requests=4)
        self.assertEqual(out["coverage"]["candidates"],746)
        self.assertEqual(out["semantic_review"]["enriched"],24)
        self.assertEqual(out["semantic_review"]["attempts"],3)

    def test_stage_order_and_artifacts(self):
        keys=[s[0] for s in STAGES]
        self.assertEqual(len(keys),14)
        self.assertLess(keys.index("component"),keys.index("patterns"))
        self.assertLess(keys.index("patterns"),keys.index("plan"))
        with tempfile.TemporaryDirectory() as temp:
            cfg=PipelineConfig("fixture",Path(temp),"fixture",offline=True)
            profile={"evidence_snapshot":self.e["snapshot"],"coverage":{}}
            state=PipelineState(cfg,evidence=self.e,component=self.c,profile=profile)
            stage_patterns(state)
            report=json.loads((cfg.codemap/"pattern_detection.json").read_text())
            evidence=json.loads((cfg.codemap/"architecture_evidence.json").read_text())
            self.assertEqual(len(evidence["pattern_findings"]),6)
            self.assertEqual(report["coverage"]["candidates"],6)
            self.assertEqual(evidence["pattern_summary"]["origin"],"static_heuristic")
            self.assertEqual(state.profile["coverage"]["evidence"]["pattern_findings"],6)
            self.request.assert_not_called()

    def test_validation_detects_tampering_and_out_of_bounds(self):
        self.e["files"]=[{"path":f"m{i}.py","line_count":68} for i in range(3)]
        report=sp.build_pattern_report(self.e,self.c,offline=True)
        self.assertTrue(report["validation"]["source_inventory_bounds_checked"])
        self.assertEqual(report["validation"]["matched_candidates"],6)
        changed=deepcopy(report)
        changed["anti_patterns"][0]["metrics"]["invented"]=100
        with self.assertRaisesRegex(ValueError,"static evidence changed"):
            sp.validate_report(self.e,self.c,changed)
        self.e["files"][0]["line_count"]=20
        with self.assertRaisesRegex(ValueError,"outside indexed file"):
            sp.build_pattern_report(self.e,self.c,offline=True)

    def test_module_and_class_fanout_rules(self):
        e,c=make_fixture(13)
        e["imports"]=[{"module":"m0","target_module":f"m{i}","kind":"internal_static_candidate",
                       "source":{"file":"m0.py","start_line":i,"end_line":i}} for i in range(1,13)]
        e["call_sites"]=[{"caller_id":"F0","callee_id":f"F{i}","status":"resolved_static_candidate",
                          "source":{"file":"m0.py","start_line":i,"end_line":i}} for i in range(1,13)]
        for i in range(20):
            e["functions"].append({"id":f"M{i}","name":f"method{i}","module":"m0",
                                   "source":{"file":"m0.py","start_line":i+1,"end_line":i+1}})
        e["classes"]=[{"id":"K","module":"m0","name":"Controller","method_ids":[f"M{i}" for i in range(20)],
                       "source":{"file":"m0.py","start_line":1,"end_line":50}}]
        rules={r["rule"] for r in sp.collect_candidates(e,c)}
        self.assertTrue({"module_fan_out","class_methods","function_fan_out"}<=rules)

    def test_view_uses_component_anchored_findings(self):
        from src.ai.architecture_view_planner import component_node
        for a,b in [(0,1),(1,0)]:
            self.e["imports"].append({"module":f"m{a}","target_module":f"m{b}",
                "kind":"internal_static_candidate","source":{"file":f"m{a}.py","start_line":1,"end_line":1}})
        report=sp.build_pattern_report(self.e,self.c,offline=True)
        sp.attach_report(self.e,report)
        c={**self.c["components"][0],"title":"Module 0","function_ids":["F0"],"files":["m0.py"]}
        view=component_node(c,self.e,{},self.c)
        records=view["details"]["matched_pattern_hypotheses"]
        self.assertTrue(any(r["name"]=="Circular import dependency candidate" and r["source_refs"] for r in records))
        self.assertTrue(all(r["origin"]=="static_heuristic" for r in records))

    def test_real_source_index_offline(self):
        from types import SimpleNamespace as NS
        from src.ai.architecture_evidence import build_architecture_evidence
        from src.ai.system_profiler import build_system_profile
        from src.ai.component_model import build_component_model
        source="def compute():\n"+"    value = 1\n"*65+"    return value\n"
        ingestion=NS(files=[NS(relative_path="module.py",content=source,file_type=NS(name="PYTHON"))],
                     metadata=NS(git_info={}))
        ingestion.get_python_files=lambda: ingestion.files
        evidence=build_architecture_evidence(ingestion)
        profile=build_system_profile(evidence)
        component=build_component_model(evidence,profile,offline=True)
        report=sp.build_pattern_report(evidence,component,offline=True)
        self.assertEqual(report["coverage"]["candidates"],1)
        self.assertEqual(report["anti_patterns"][0]["metrics"]["source_span_lines"],67)
        self.assertTrue(report["validation"]["source_inventory_bounds_checked"])

    def test_response_parsing_fences_and_duplicate_ids(self):
        self.assertEqual(sp._parse_response('```json\n{"P1":"Review"}\n```'),{"P1":"Review"})
        with self.assertRaisesRegex(sp.InvalidResponse,"duplicate_key"):
            sp._parse_response('{"P1":"A","P1":"B"}')
        with self.assertRaisesRegex(sp.InvalidResponse,"invalid_json"):
            sp._parse_response('{"P1":')
        with self.assertRaisesRegex(sp.InvalidResponse,"non_text"):
            sp._parse_response(None)

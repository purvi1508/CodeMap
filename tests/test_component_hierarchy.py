import json
from unittest import TestCase
from unittest.mock import patch
from src.ai import component_model as cm, component_hierarchy as ch
from test_component_model import fixture


def large_fixture():
    e,p=fixture()
    for i in range(40):
        mid=f"pkg.group{i%5}.module{i}"
        e["modules"].append({"id":mid,"file":mid.replace(".","/")+".py","function_ids":[],"class_ids":[]})
    return e,p


def valid_reply(client,prompt,max_output):
    rows=json.loads(prompt)["units"]
    return {"components":[{"title":r["name_hint"],"responsibility":"Logical source grouping",
            "role":r["role_hint"],"module_ids":[r["id"]]} for r in rows]}


class HierarchyTests(TestCase):
    def setUp(self):
        self.e,self.p=large_fixture()
        self.addCleanup(patch.stopall)
        self.limits=patch.object(ch,"limits",return_value=(4500,2500,8000,4)).start()
        self.estimate=patch.object(ch,"estimate",side_effect=lambda s,p:512+(len(s)+len(p))//4).start()
        self.client=patch.object(ch,"make_client",return_value=object()).start()
        self.request=patch.object(ch,"request",side_effect=valid_reply).start()

    def test_large_global_ownership_and_static_links(self):
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(out["grouping"]["method"],"llm_hierarchical_grouping")
        self.assertEqual(out["coverage"]["assigned_modules"],44)
        self.assertEqual(out["coverage"]["cross_component_call_sites"],3)
        self.assertEqual(out["grouping"]["hierarchy"]["request_attempts"],1)
        self.assertTrue(all(not r["runtime_observed"] for r in out["relationships"]))
        self.assertTrue(all(c["classification_origin"]=="llm_hierarchical_grouping" for c in out["components"]))

    def test_unknown_ids_rejected(self):
        self.request.side_effect=lambda *a:{"components":[{"title":"X","responsibility":"X","role":"unknown","module_ids":["invented"]}]}
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(out["grouping"]["method"],"deterministic_fallback")
        self.assertEqual(out["coverage"]["assigned_modules"],44)

    def test_packaging_mixing_rejected(self):
        self.request.side_effect=lambda c,p,m:{"components":[{"title":"X","responsibility":"X","role":"unknown",
            "module_ids":[r["id"] for r in json.loads(p)["units"]]}]}
        out=cm.build_component_model(self.e,self.p)
        self.assertIn(out["grouping"]["method"],{"deterministic_fallback","llm_hierarchical_partial"})
        self.assertEqual(out["coverage"]["assigned_modules"],44)
        self.assertTrue(all(c["module_ids"]==["setup"] for c in out["components"] if "setup" in c["module_ids"]))
        self.assertEqual(out["grouping"]["hierarchy"]["requests"][0]["failure_reason"],"packaging_mixed")

    def test_offline_never_invokes(self):
        out=cm.build_component_model(self.e,self.p,offline=True)
        self.request.assert_not_called()
        self.limits.assert_not_called()
        self.assertEqual(out["coverage"]["assigned_modules"],44)

    def test_zero_budget(self):
        self.limits.return_value=(4500,2500,8000,0)
        out=cm.build_component_model(self.e,self.p)
        self.request.assert_not_called()
        self.client.assert_not_called()
        self.assertEqual(out["grouping"]["method"],"deterministic_fallback")

    def test_chunk_budget_and_partial_fallback(self):
        self.limits.return_value=(4500,800,8000,3) # max two units per call
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(out["coverage"]["assigned_modules"],44)
        self.assertEqual(out["grouping"]["method"],"llm_hierarchical_partial")
        self.assertLessEqual(self.request.call_count,3)
        self.assertGreater(out["grouping"]["fallback_group_count"],0)

    def test_tpm_limit_prevents_request(self):
        self.limits.return_value=(4500,2500,2000,4)
        out=cm.build_component_model(self.e,self.p)
        self.request.assert_not_called()
        self.assertEqual(out["coverage"]["assigned_modules"],44)

    def test_all_units_can_merge_except_packaging(self):
        def merged(c,p,m):
            rows=json.loads(p)["units"]
            pkg=[r["id"] for r in rows if r["role_hint"]=="packaging"]
            normal=[r["id"] for r in rows if r["role_hint"]!="packaging"]
            return {"components":[{"title":"Application","responsibility":"Application logic","role":"application","module_ids":normal},
                    {"title":"Packaging","responsibility":"Build","role":"packaging","module_ids":pkg}]}
        self.request.side_effect=merged
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(out["coverage"]["assigned_modules"],44)
        self.assertEqual(len(out["components"]),2)

    def test_global_synthesis_after_chunks(self):
        self.limits.return_value=(4500,1072,8000,4)
        def merge_chunk(c,p,m):
            rows=json.loads(p)["units"]
            result=[]
            for packaging in (False,True):
                ids=[r["id"] for r in rows if (r["role_hint"]=="packaging")==packaging]
                if ids:
                    result.append({"title":"Group","responsibility":"Group","role":"packaging" if packaging else "application","module_ids":ids})
            return {"components":result}
        self.request.side_effect=merge_chunk
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(out["coverage"]["assigned_modules"],44)
        self.assertLessEqual(self.request.call_count,4)
        self.assertEqual(out["grouping"]["hierarchy"]["global_synthesis"],"accepted")

    def test_deterministic_compaction_and_small_payload(self):
        groups=cm.module_groups(self.e,self.p)
        units,rows=ch.compact_rows(groups,self.e,self.p)
        self.assertEqual(sum(r["modules"] for r in rows),44)
        self.assertLess(len(rows),44)
        self.assertEqual((units,rows),ch.compact_rows(groups,self.e,self.p))
        self.assertNotIn("module39",ch.SYSTEM)


class AdaptiveHierarchyTests(TestCase):
    setUp = HierarchyTests.setUp
    def test_global_length_error_recovers_two_halves(self):
        calls=[]
        def fake(c,p,m):
            ids=[r["id"] for r in json.loads(p)["units"]]
            calls.append(ids)
            if len(calls)==1:
                raise ch.GroupingResponseError("length_finish")
            return valid_reply(c,p,m)
        self.request.side_effect=fake
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(out["grouping"]["method"],"llm_hierarchical_grouping")
        self.assertEqual(out["coverage"]["assigned_modules"],44)
        self.assertEqual(len(calls),3)
        self.assertEqual(set(calls[1]+calls[2]),set(calls[0]))
        self.assertFalse(set(calls[1])&set(calls[2]))
        self.assertEqual(out["grouping"]["hierarchy"]["requests"][0]["failure_reason"],"length_finish")

    def test_invalid_json_recovers_and_diagnostics_are_safe(self):
        self.request.side_effect=[ch.GroupingResponseError("invalid_json")]
        # A single allowed request makes rejection diagnostics deterministic.
        self.limits.return_value=(4500,2500,8000,1)
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(out["grouping"]["hierarchy"]["requests"][0]["failure_reason"],"invalid_json")
        self.assertEqual(out["coverage"]["assigned_modules"],44)

    def test_provider_fault_not_split(self):
        self.request.side_effect=RuntimeError("private provider data")
        out=cm.build_component_model(self.e,self.p)
        self.assertEqual(self.request.call_count,1)
        self.assertEqual(out["grouping"]["hierarchy"]["requests"][0]["failure_reason"],"provider_or_runtime_error")
        self.assertNotIn("private provider data",json.dumps(out["grouping"]))
        self.assertEqual(out["coverage"]["assigned_modules"],44)

    def test_repeated_malformed_responses_bounded(self):
        self.request.side_effect=ch.GroupingResponseError("invalid_json")
        out=cm.build_component_model(self.e,self.p)
        self.assertLessEqual(self.request.call_count,4)
        self.assertEqual(out["coverage"]["assigned_modules"],44)
        self.assertEqual(out["grouping"]["method"],"deterministic_fallback")

    def test_healthchecks_scale_synthetic_partition(self):
        # Same package-unit cardinalities as the observed Healthchecks run;
        # synthetic call evidence, not a replay of the original source index.
        sizes = [1, 1, 69, 141, 14, 110, 13, 6, 13, 1, 1, 1, 1, 1]
        evidence, profile = fixture()
        evidence.update(modules=[], functions=[], classes=[], entry_points=[],
                        call_sites=[], imports=[])
        profile["operation_candidates"] = []
        for i, size in enumerate(sizes):
            for j in range(size):
                mid = f"app.pkg{i:02d}.mod{j:03d}"
                fid = f"F{i:02d}_{j:03d}"
                evidence["modules"].append({"id":mid, "file":mid.replace(".","/")+".py",
                                            "function_ids":[fid], "class_ids":[]})
                evidence["functions"].append({"id":fid,"module":mid,"name":"process",
                                               "qualified_name":"process","complexity":1,
                                               "source":{"file":mid.replace(".","/")+".py",
                                                         "start_line":1,"end_line":1}})
        pairs = [(i,(i+1)%14) for i in range(14)] + [(i,i+2) for i in range(4)]
        for k in range(158):
            a,b = pairs[k%len(pairs)]
            evidence["call_sites"].append({"caller_id":f"F{a:02d}_000",
                "callee_id":f"F{b:02d}_000","status":"resolved_static_candidate",
                "source":{"file":f"app/pkg{a:02d}/mod000.py","start_line":k+1,"end_line":k+1}})
        calls=[]
        # Fixed estimator isolates split/recovery logic from tokenizer choice.
        self.estimate.side_effect=lambda s,p: 600+100*len(json.loads(p)["units"])
        def fake(c,p,m):
            calls.append(len(json.loads(p)["units"]))
            if len(calls)==1:
                raise ch.GroupingResponseError("length_finish")
            return valid_reply(c,p,m)
        self.request.side_effect=fake
        out=cm.build_component_model(evidence,profile)
        self.assertEqual(calls,[14,7,7])
        self.assertEqual(out["coverage"]["assigned_modules"],373)
        self.assertEqual(out["coverage"]["component_relationships"],18)
        self.assertEqual(out["coverage"]["cross_component_call_sites"],158)
        self.assertEqual(out["grouping"]["method"],"llm_hierarchical_grouping")
        self.assertEqual(out["grouping"]["fallback_group_count"],0)

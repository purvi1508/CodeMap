import copy
import json
import tempfile
from pathlib import Path
import unittest

from test_unified_explorer import make_fixture
from src.ai.change_impact import analyze, render, quality, reverse_walk, main
from src.ai.unified_explorer import quality as explorer_quality


def edge(a,b,i):
    return {"source":a,"target":b,"id":i}


class ImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m=make_fixture(True)[3]

    def test_direction_and_shortest_paths(self):
        es=[edge("a","b","1"),edge("b","c","2"),edge("a","c","3"),edge("c","d","4")]
        r=reverse_walk(["c"],es,8,20)
        rows={x["node_id"]:x for x in r["rows"]}
        self.assertEqual(rows["a"]["edge_ids"],["3"])
        self.assertEqual(rows["b"]["edge_ids"],["2"])
        self.assertNotIn("d",rows)

    def test_cycles_and_multiple_seeds(self):
        es=[edge("a","b","1"),edge("b","a","2"),edge("c","a","3")]
        r=reverse_walk(["a","b"],es,8,20)
        self.assertEqual(len(r["rows"]),3)
        self.assertEqual(r["rows"][-1]["edge_ids"],["3"])

    def test_bounds_and_seed_rejection(self):
        es=[edge("a","b","1"),edge("b","c","2"),edge("x","c","3")]
        self.assertEqual(reverse_walk(["c"],es,1,10)["frontier"]["depth"],1)
        self.assertEqual(reverse_walk(["c"],es,8,1)["frontier"]["node_budget"],2)
        with self.assertRaises(ValueError):
            reverse_walk(["a","b"],es,8,1)

    def test_function_scope_and_direct_effects(self):
        r=analyze(self.m,"app/worker.py::work")
        self.assertEqual(r["coverage"]["caller_candidates"],1)
        self.assertEqual(r["coverage"]["direct_callers"],1)
        self.assertEqual(r["coverage"]["expanded_operations"],1)
        self.assertTrue(r["direct_effect_ids"])
        self.assertTrue(all(r["evidence"]["effects"][k]["function_id"]==r["target_id"] for k in r["direct_effect_ids"]))
        self.assertIsNone(r["import_impact"])
        self.assertFalse(r["runtime_verified"])

    def test_module_imports_separate(self):
        r=analyze(self.m,"app/worker.py","module")
        self.assertGreater(r["coverage"]["selected_functions"],1)
        self.assertGreater(r["coverage"]["importer_candidates"],0)
        for x in r["import_impact"]["rows"]:
            for eid in x["edge_ids"]:
                self.assertEqual(r["evidence"]["graph_edges"][eid]["kind"],"IMPORTS_STATIC")
        self.assertGreater(r["coverage"]["components"],1)

    def test_paths_retain_source_order_and_return_origin(self):
        r=analyze(self.m,"app/worker.py","module")
        ev=r["evidence"]
        for x in r["call_impact"]["rows"]:
            cursor=x["node_id"]
            for eid in x["edge_ids"]:
                e=ev["graph_edges"][eid]
                self.assertEqual(e["source"],cursor)
                self.assertTrue(e["source_refs"])
                cursor=e["target"]
            self.assertEqual(cursor,x["seed_id"])
        for eid in r["return_dependency_links"]:
            e=ev["data_edges"][eid]
            self.assertEqual(e["kind"],"RETURN_TO_CALL_RESULT")
            self.assertIn(ev["data_nodes"][e["source"]]["function_id"],r["call_impact"]["seeds"])

    def test_actual_retained_return_witness_and_indexed_test(self):
        from test_interprocedural_dataflow import fixture, SOURCES
        from src.ai.interprocedural_dataflow import build_dataflow
        from src.ai.state_effects import build_effects
        from src.ai.infrastructure_intelligence import build_model as build_infra, attach_journeys
        from src.ai.semantic_architecture import assemble, settings_for
        from src.ai.unified_explorer import build_model, verified_inputs
        from src.ai.code_knowledge_graph import ARTIFACTS
        sources={**SOURCES,"tests/test_worker.py":"from app.worker import transform\ndef test_transform():\n    return transform(2)\n"}
        ing, docs, g, res, cap, j=fixture(sources=sources)
        d=build_dataflow(ing,docs,g,res,cap,j)
        e=build_effects(ing,docs,g,res,cap,j,d)
        infra=attach_journeys(build_infra(ing,docs,g),docs,j,e)
        sem=assemble(ing,docs,g,res,cap,j,d,e,infra,settings_for(counter="utf8_upper_bound",provider="test",model="fixture"))
        reports=verified_inputs(ing,docs,{k:ARTIFACTS[k][0] for k in docs},g,res,cap,j,d,e,infra,sem)
        m=build_model(docs,g,res,cap,j,d,e,infra,sem,reports,"Lineage fixture")
        r=analyze(m,"transform")
        self.assertTrue(r["data_witnesses"])
        self.assertTrue(r["test_candidates"])
        for w in r["data_witnesses"]:
            self.assertTrue(set(w["matched_return_edge_ids"]) <= set(w["witness"]["edge_ids"]))
            self.assertTrue(set(w["matched_return_edge_ids"]) <= set(r["return_dependency_links"]))
        self.assertIn("root_return_candidate",render(r))

    def test_unknown_ambiguous_and_invalid(self):
        with self.assertRaises(ValueError): analyze(self.m,"missing")
        with self.assertRaises(ValueError): analyze(self.m,"work",max_depth=0)
        m=copy.deepcopy(self.m)
        n=next(n for n in m["graph"]["nodes"] if n["kind"]=="function" and n["label"]=="work")
        m["graph"]["nodes"].append({**n,"id":"another","key":"other.py::work@1"})
        with self.assertRaises(ValueError): analyze(m,"work")

    def test_warning_no_indexed_tests(self):
        r=analyze(self.m,"work")
        self.assertEqual(r["coverage"]["indexed_test_candidates"],0)
        self.assertIn("Tests may have been excluded",render(r))
        self.assertEqual(quality(r)["additional_llm_requests"],0)

    def test_safe_html_and_determinism(self):
        m=copy.deepcopy(self.m);m["project_name"]="</script><script>alert(1)</script>"
        r=analyze(m,"work");s=render(r)
        self.assertNotIn(m["project_name"],s)
        self.assertEqual(r,analyze(m,"work"))
        self.assertEqual(s,render(analyze(m,"work")))

    def test_cli_roundtrip_tamper_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            ex=Path(t)/"explorer";ex.mkdir();out=Path(t)/"out"
            (ex/"explorer_model.json").write_text(json.dumps(self.m))
            (ex/"explorer_quality.json").write_text(json.dumps(explorer_quality(self.m)))
            args=["--explorer-dir",str(ex),"--output-dir",str(out)]
            self.assertEqual(main(["build",*args,"--function","work"]),0)
            self.assertEqual(main(["verify",*args]),0)
            self.assertEqual(main(["build",*args,"--function","work"]),1)
            (out/"change_impact.html").write_text("tampered")
            self.assertEqual(main(["verify",*args]),1)

if __name__=="__main__": unittest.main()

"""Offline tests: deterministic graph topology and optional LLM decoration."""
from copy import deepcopy
from pathlib import Path
import json
import os
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from src.ai import workflow_model as wm
from src.ai.workflow_cfg import build_cfg, validate_cfg
from src.ai.architecture_views import SourceIndex
from src.ai.architecture_evidence import get_file_inventory


def source(path, code):
    return NS(relative_path=Path(path), content=code, file_type=NS(name="PYTHON"))


def fixture():
    code = """def process(values):
    if not values:
        return []
    result = []
    for item in values:
        if item < 0:
            break
        if item == 0:
            continue
        result.append(item * 2)
    else:
        result.append(99)
    with open('output.txt', 'w') as f:
        f.write(str(result))
    return result
"""
    files = [source("cli.py", "from core import process\ndef main():\n    process([1])\n"),
             source("core.py", code)]
    ingestion = NS(files=files, get_python_files=lambda: files)
    index = SourceIndex(ingestion)
    fid, entry = "core.py::process@1", "cli.py::main@2"
    _, digest = get_file_inventory(ingestion)
    snapshot = {"ingested_file_digest": digest}
    evidence = {"schema_version":"1.0","snapshot":snapshot,
                "entry_points":[{"function_id":entry}],
                "call_sites":[{"caller_id":entry,"callee_id":fid,"status":"resolved_static_candidate"}]}
    profile = {"schema_version":"1.0","evidence_snapshot":snapshot,
               "operation_candidates":[{"function_id":fid}]}
    component = {"schema_version":"1.0","evidence_snapshot":snapshot,
                 "grouping":{"complete_module_ownership":True},
                 "components":[{"id":"C1","title":"Application","files":["core.py","cli.py"],
                                "module_ids":["core","cli"]}]}
    return ingestion,index,evidence,profile,component


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.ing,self.idx,self.e,self.p,self.c = fixture()
        self.core = self.idx.functions["core.py::process@1"]

    def node_at(self, cfg, line, kind=None):
        return next(n for n in cfg.view.nodes if n.refs[0]["start_line"] == line
                    and (kind is None or n.kind == kind))

    def test_real_branch_and_early_return(self):
        cfg = build_cfg(self.core)
        decision = self.node_at(cfg,2,"decision")
        early = self.node_at(cfg,3,"terminal")
        targets = {e.label:e.target for e in cfg.view.edges if e.source == decision.id}
        self.assertEqual(targets["condition true"],early.id)
        self.assertIn("condition false", targets)
        self.assertFalse(any(e.source == early.id for e in cfg.view.edges))
        self.assertTrue(validate_cfg(cfg.view,cfg.entry_id))

    def test_loop_break_continue_and_else(self):
        cfg = build_cfg(self.core)
        loop = self.node_at(cfg,5,"loop")
        brk = self.node_at(cfg,7)
        cont = self.node_at(cfg,9)
        els = self.node_at(cfg,12)
        out = self.node_at(cfg,13)
        self.assertEqual(next(e.target for e in cfg.view.edges if e.source == brk.id),out.id)
        self.assertEqual(next(e.target for e in cfg.view.edges if e.source == cont.id),loop.id)
        self.assertEqual(next(e.target for e in cfg.view.edges if e.source == loop.id
                              and e.label == "iterable exhausted"),els.id)
        self.assertTrue(any(e.target == loop.id for e in cfg.view.edges))

    def test_with_grouped_without_false_claims(self):
        cfg = build_cfg(self.core)
        context = self.node_at(cfg,13)
        self.assertIn(context.id,cfg.collapsed_regions)
        self.assertEqual(context.refs[0]["end_line"],14)
        self.assertIn("not represented",context.description)

    def test_source_ranges_and_determinism(self):
        first,second = build_cfg(self.core),build_cfg(self.core)
        self.assertEqual(first,second)
        for n in first.view.nodes:
            for r in n.refs:
                self.assertEqual(r["file"],"core.py")
                self.assertLessEqual(self.core.start,r["start_line"])
                self.assertLessEqual(r["end_line"],self.core.end)

    def test_labels_never_change_topology_or_predicate(self):
        cfg = build_cfg(self.core)
        decision = self.node_at(cfg,2,"decision")
        original_refs = deepcopy(decision.refs)
        original_role = decision.role
        original_edges = deepcopy(cfg.view.edges)
        applied, skipped = wm.apply_labels(cfg, {"labels":[
            [decision.id,"Check empty input","Determine whether the input is empty."],
            ["N999","Fake","Invented"],
        ]}, [decision.id])
        self.assertEqual(applied,{decision.id})
        self.assertEqual(skipped,1)
        self.assertEqual(cfg.view.edges,original_edges)
        self.assertEqual(decision.refs,original_refs)
        self.assertEqual(decision.role,original_role)

    def test_missing_llm_labels_keep_graph_and_duplicates_ignored(self):
        cfg = build_cfg(self.core)
        eligible = [n.id for n in cfg.view.nodes if wm.eligible_node(n)]
        selected = eligible[:2]
        before = deepcopy(cfg.view)
        applied, skipped = wm.apply_labels(cfg, {"labels":[[selected[0],"First","First."],
                                      [selected[0],"Second","Second."]]},selected)
        self.assertFalse(applied)
        self.assertEqual(cfg.view,before)

    def test_snapshot_mismatch(self):
        bad = deepcopy(self.e)
        bad["snapshot"]["ingested_file_digest"]="changed"
        with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
            wm.check_snapshots(self.ing,bad,self.p,self.c)

    def test_output_reservation(self):
        with patch.dict(os.environ, {"LLM_PROVIDER":"groq","LLM_MAX_INPUT_TOKENS":"4500",
             "LLM_MAX_OUTPUT_TOKENS":"4000","LLM_TPM_LIMIT":"8000"}, clear=True):
            self.assertEqual(wm.get_workflow_input_limit(),(4000,4000,8000))

    def test_llm_failure_preserves_ast_model_and_offline_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(wm,"prepare_label_bundle",return_value=("p",{
                    "estimated_input_tokens":100,"selected_node_ids":["N2"]})), \
                 patch.object(wm,"request_labels",side_effect=ValueError("truncated")):
                result = wm.build_workflow(self.ing,self.e,self.p,self.c,root)
            self.assertEqual(result["mode"],"static_control_flow")
            self.assertEqual(result["labeling_status"],"deterministic_labels")
            self.assertTrue(result["validation"]["all_source_anchors_ast_derived"])
            self.assertTrue((root/"workflow_preview/execution_workflow.mmd").exists())
            self.assertEqual(json.loads((root/"workflow_model.json").read_text()),result)
            saved=(root/"workflow_model.json").read_bytes()
            with patch.object(wm,"request_labels",side_effect=AssertionError("offline no LLM")):
                offline=wm.build_workflow(self.ing,self.e,self.p,self.c,root,offline=True)
            self.assertEqual(offline["edges"], result["edges"])
            self.assertEqual((root/"workflow_model.json").read_bytes(),saved)
            self.assertTrue((root/"workflow_offline_preview/execution_workflow.mmd").exists())

    def test_llm_success_only_enriches_selected_node(self):
        cfg = build_cfg(self.core)
        selected = [n.id for n in cfg.view.nodes if wm.eligible_node(n)][:1]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(wm,"prepare_label_bundle",return_value=("p",{
                    "estimated_input_tokens":100,"selected_node_ids":selected})), \
                 patch.object(wm,"request_labels",return_value={"labels":[[selected[0],"Check input","Evaluate input."]]}):
                result=wm.build_workflow(self.ing,self.e,self.p,self.c,Path(tmp))
            self.assertEqual(result["labeling_status"],"partial_llm_enrichment")
            self.assertEqual(result["coverage"]["llm_labeled_node_count"],1)
            self.assertTrue(any(n["label_origin"]=="llm_inference" for n in result["nodes"]))


if __name__=="__main__":
    unittest.main()

"""Offline regression tests for the static data model."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
import json
import tempfile
import unittest
from unittest.mock import patch

from src.ai import dataflow_model as dm
from src.ai.architecture_views import SourceIndex
from src.ai.architecture_evidence import get_file_inventory
from src.ai.workflow_model import build_workflow


def source(path, code):
    return NS(relative_path=Path(path), content=code, file_type=NS(name="PYTHON"))


def fixture():
    files = [
        source("core.py", """import cv2
import numpy as np
import csv
from helpers import plot_metrics

def process(source, dest, threshold, plot):
    cap = cv2.VideoCapture(source)
    frames = []
    metrics = []
    last = None
    for i in range(10):
        ret, frame = cap.read()
        if not ret:
            break
        gray = cv2.cvtColor(frame, 1)
        frames.append(frame)
        diff = cv2.subtract(last, gray)
        metrics.append(np.count_nonzero(diff))
        last = gray
    cap.release()
    indices = np.where(np.array(metrics) > threshold)[0]
    if plot:
        plot_metrics(indices, metrics)
    for idx in indices:
        path = dest + str(idx)
        cv2.imwrite(path, frames[idx])
        with open(dest + ".csv", "a") as log:
            writer = csv.writer(log)
            alias = writer
            alias.writerow([idx, path])
    return indices
"""),
        source("helpers.py", """import matplotlib.pyplot as plt
def plot_metrics(indices, metrics):
    plt.plot(metrics)
    plt.show()
"""),
    ]
    ing = NS(files=files, get_python_files=lambda: files)
    index=SourceIndex(ing)
    fid="core.py::process@6"
    _, digest=get_file_inventory(ing)
    snapshot={"ingested_file_digest":digest}
    e={"schema_version":"1.0","snapshot":snapshot,"entry_points":[],"call_sites":[]}
    p={"schema_version":"1.0","evidence_snapshot":snapshot,"operation_candidates":[{"function_id":fid}]}
    c={"schema_version":"1.0","evidence_snapshot":snapshot,
       "grouping":{"complete_module_ownership":True},
       "components":[{"id":"C1","title":"Processing","files":["core.py","helpers.py"],
                      "module_ids":["core","helpers"]}]}
    return ing,index,e,p,c,fid


class DataflowTests(unittest.TestCase):
    def setUp(self):
        self.ing,self.idx,self.e,self.p,self.c,self.fid=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            self.w=build_workflow(self.ing,self.e,self.p,self.c,Path(tmp),offline=True)
        self.fn=self.idx.functions[self.fid]
        self.model=dm.extract_lineage(self.idx,self.fn,self.w)
        self.items={i["id"]:i for i in self.model["items"]}
        self.ids={i["name"]:i["id"] for i in self.model["items"]}

    def edge(self,src,dst,kind=None):
        return next((e for e in self.model["edges"] if e["source"]==self.ids[src]
                     and e["target"]==self.ids[dst] and (kind is None or e["kind"]==kind)),None)

    def test_video_and_frame_lineage(self):
        self.assertIsNotNone(self.edge("Video source","cap","read_candidate"))
        for a,b in [("source","cap"),("cap","frame"),("frame","gray"),("gray","diff"),
                    ("metrics","indices"),("indices","idx")]:
            self.assertIsNotNone(self.edge(a,b),f"{a}->{b}")

    def test_mutation_edges(self):
        self.assertIsNotNone(self.edge("frame","frames","mutation_candidate"))
        self.assertIsNotNone(self.edge("diff","metrics","mutation_candidate"))

    def test_output_paths_and_payload_are_distinguished(self):
        self.assertIsNotNone(self.edge("path","Image file output","destination_path"))
        self.assertIsNotNone(self.edge("frames","Image file output","write_candidate"))
        self.assertIsNotNone(self.edge("idx","Image file output","write_candidate"))
        self.assertIsNotNone(self.edge("idx","File output candidate","write_candidate"))
        self.assertIsNotNone(self.edge("path","File output candidate","write_candidate"))
        self.assertIsNotNone(self.edge("dest","File output candidate","destination_path"))
        self.assertIsNotNone(self.edge("indices","Returned value","return_candidate"))

    def test_display_is_grounded_in_direct_helper(self):
        display=self.items[self.ids["Display output candidate"]]
        self.assertTrue(any(r["file"]=="helpers.py" and r["start_line"]==4 for r in display["refs"]))
        self.assertIsNotNone(self.edge("metrics","Display output candidate","display_candidate"))

    def test_refs_and_workflow_links(self):
        ids={n["id"] for n in self.w["nodes"]}
        for edge in self.model["edges"]:
            self.assertNotEqual(edge["source"],edge["target"])
            self.assertIn(edge["source"],self.items)
            self.assertIn(edge["target"],self.items)
            for ref in edge["evidence"]:
                self.assertEqual(ref["file"],"core.py")
                self.assertLessEqual(ref["start_line"],ref["end_line"])
                self.assertTrue(set(ref["workflow_node_ids"])<=ids)
        self.assertTrue(self.edge("frame","gray")["evidence"][0]["workflow_node_ids"])

    def test_exact_group_membership(self):
        ids={"V1","V2"}
        g=dm.validate_data_groups({"groups":[["Video","Input data",["V1","V2"]]]},ids)
        self.assertEqual(g[0]["item_ids"],["V1","V2"])
        for rows in [[["A","a",["V1"]]],
                     [["A","a",["V1","V2","V3"]]],
                     [["A","a",["V1","V1","V2"]]],
                     [["A","a",["V1","V2"]],["B","b",["V2"]]]]:
            with self.assertRaises(ValueError):
                dm.validate_data_groups({"groups":rows},ids)

    def test_deterministic_grouping_compresses_and_preserves_membership(self):
        groups=dm.deterministic_groups(self.model)
        variables=dm.active_variables(self.model)
        self.assertEqual(groups,dm.deterministic_groups(self.model))
        flat=[v for g in groups for v in g["item_ids"]]
        self.assertCountEqual(flat,[v["id"] for v in variables])
        self.assertLessEqual(len(groups),dm.group_budget(len(variables)))
        self.assertLess(len(groups),len(variables))
        overview,details=dm.compose_view(self.model,groups)
        ownership={m:g["id"] for g in details for m in g["item_ids"]}
        expected={(ownership[e["source"]],ownership[e["target"]]) for e in self.model["edges"]
                  if ownership[e["source"]]!=ownership[e["target"]]}
        self.assertEqual(expected,{(e.source,e.target) for e in overview.edges})

    def test_failed_llm_uses_compact_fallback_and_reports_reason(self):
        with patch.object(dm,"request_data_groups",side_effect=ValueError("response truncated")):
            groups,method,diag=dm.label_groups(self.model)
        self.assertEqual(method,"deterministic_fallback")
        self.assertEqual(groups,dm.deterministic_groups(self.model))
        self.assertIn("truncated",diag["reason"])

    def test_singleton_llm_output_is_rejected(self):
        vars_=dm.active_variables(self.model)
        bad={"groups":[[i["name"],"Source variable",[i["id"]]] for i in vars_]}
        with patch.object(dm,"request_data_groups",return_value=bad):
            groups,method,diag=dm.label_groups(self.model)
        self.assertEqual(method,"deterministic_fallback")
        self.assertIn("Too many overview groups",diag["reason"])

    def test_valid_llm_grouping_keeps_exact_members_and_budget(self):
        raw={"groups":[[g["title"],"Semantic grouping",g["item_ids"]]
                       for g in dm.deterministic_groups(self.model)]}
        with patch.object(dm,"request_data_groups",return_value=raw) as request:
            groups,method,diag=dm.label_groups(self.model,focus="process")
        self.assertEqual(method,"llm_semantic_grouping")
        self.assertEqual(diag["status"],"accepted")
        payload=request.call_args.args[0]
        self.assertEqual(payload["operation"],"process")
        self.assertEqual(len(payload["artifacts"]),5)
        self.assertCountEqual([i for g in groups for i in g["item_ids"]],
                              [v["id"] for v in dm.active_variables(self.model)])

    def test_40_node_regression_compresses_without_losing_variables(self):
        # Test a graph of the same size as the reported 36-variable,
        # 4-artifact example without depending on a remote repository.
        items=[{"id":f"V{i}","name":f"state_{i}","kind":"parameter" if i<=4 else "local_state",
                "refs":[{"file":"core.py","start_line":i,"end_line":i}],
                "operation_hints":[]} for i in range(1,37)]
        items += [{"id":f"A{i}","name":f"Artifact {i}","kind":"external_input" if i==1 else "external_output",
                   "refs":[],"operation_hints":[],"location_expression":None} for i in range(1,5)]
        pairs=[(f"V{i}",f"V{i+1}") for i in range(1,36)]
        pairs += [("A1","V5"),("V15","A2"),("V28","A3"),("V36","A4")]
        model={"items":items,"connected_item_ids":[i["id"] for i in items],
               "isolated_item_ids":[],"edges":[{"source":a,"target":b,"kind":"assignment","evidence":[]}
                                                 for a,b in pairs]}
        groups=dm.deterministic_groups(model)
        overview,_=dm.compose_view(model,groups)
        self.assertEqual(len(overview.nodes),11)
        self.assertCountEqual([m for g in groups for m in g["item_ids"]],
                              [f"V{i}" for i in range(1,37)])

    def test_no_comprehension_binding_leak(self):
        import ast
        expr=ast.parse("[x * scale for x in values if x > lower]",mode="eval").body
        self.assertEqual(dm.read_names(expr),{"scale","values","lower"})

    def test_offline_integration_and_snapshot_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            result=dm.build_dataflow(self.ing,self.e,self.p,self.c,self.w,out,offline=True)
            self.assertEqual(result["method"],"deterministic_grouping")
            self.assertTrue((out/"dataflow_model_offline.json").is_file())
            self.assertTrue((out/"dataflow_offline_preview/data_flow.mmd").is_file())
            self.assertTrue((out/"dataflow_offline_preview/detail/data_lineage_detail.mmd").is_file())
            self.assertEqual(result["grouping_diagnostics"]["status"],"not_requested")
            self.assertEqual(json.loads((out/"dataflow_model_offline.json").read_text()),result)
            bad=deepcopy(self.w)
            bad["evidence_snapshot"]["ingested_file_digest"]="other"
            with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
                dm.build_dataflow(self.ing,self.e,self.p,self.c,bad,out,offline=True)


if __name__=="__main__":
    unittest.main()

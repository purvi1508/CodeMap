from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src.ai import focus_maps as maps
from src.ai.architecture_views import SourceIndex
from src.ai.architecture_evidence import call_records, function_records
from src.ai.architecture_view_planner import context_view


def fixture(code, entry):
    source = SimpleNamespace(relative_path=Path("example.py"), content=code)
    index = SourceIndex(SimpleNamespace(get_python_files=lambda: [source]))
    focus = next(f.id for f in index.functions.values() if f.qualified == entry)
    return index, {"functions": function_records(index, {}, {}), "call_sites": call_records(index)}, focus


class FocusTests(TestCase):
    def setUp(self):
        code = "".join(f"def f{i}(): return f{i+1}()\n" for i in range(12))
        self.index, self.ev, self.root = fixture(code + "def f12(): pass", "f0")

    def test_depth_and_anchors(self):
        view = maps.operation_map(self.ev, {"focal_function_id": self.root})
        self.assertEqual(len(view["nodes"]), 7)
        self.assertEqual(view["nodes"][-1]["details"]["other_callees"], 1)
        self.assertTrue(all(e["source_refs"] and not e["runtime_observed"] for e in view["edges"]))

    def test_cycle_and_join(self):
        _, ev, root = fixture("def a(): b(); c()\ndef b(): d()\ndef c(): d()\ndef d(): a()", "a")
        view = maps.operation_map(ev, {"focal_function_id": root})
        self.assertEqual(sum(e["details"]["cycle_back_edge"] for e in view["edges"]), 1)

    def test_callback_scope(self):
        code = """class Worker:
    async def run(self): return self.make()
    def make(self):
        async def invoke():
            other = Worker()
            return await other.run()
        return invoke
"""
        index, ev, root = fixture(code, "Worker.run")
        match = maps.nested_reentry(index, ev, root)
        view = maps.reentry_map(ev, {"nested_reentry": match})
        self.assertEqual(view["edges"][-1]["kind"], "callback_candidate")
        self.assertEqual(view["edges"][-1]["source_refs"][0]["start_line"], 6)
        self.assertIsNone(maps.nested_reentry(*fixture(code.replace("Worker()", "Unknown()"), "Worker.run")))

    @patch("src.ai.focus_maps.request_captions")
    def test_budget_and_offline(self, request):
        maps.captions(self.ev, self.root, True)
        with patch.dict("os.environ", LLM_DIAGRAM_MAX_CALLS="0"):
            maps.captions(self.ev, self.root, False)
        request.assert_not_called()

    @patch.dict("os.environ", LLM_DIAGRAM_MAX_CALLS="99")
    @patch("src.ai.focus_maps.request_captions")
    def test_partial_batches(self, request):
        code = "def tree(): a(); b(); c()\n"
        for f in "abc":
            code += f"def {f}(): {f}1(); {f}2(); {f}3()\n"
            code += "".join(f"def {f}{i}(): pass\n" for i in range(1, 4))
        _, ev, root = fixture(code, "tree")
        request.side_effect = [{"N0": "Dispatch", "N1": "<invalid>", "fake": "Invented"}, ValueError()]
        result = maps.captions(ev, root, False)
        self.assertEqual(result, {"labels": {root: "Dispatch"}, "failed_batches": 1, "requests": 2, "failure_types": ["ValueError"]})
        base = maps.operation_map(ev, {"focal_function_id": root})
        enriched = maps.operation_map(ev, {"focal_function_id": root, "operation_captions": result})
        self.assertEqual(base["edges"], enriched["edges"])
        self.assertEqual(enriched["nodes"][0]["subtitle"], "AI: Dispatch")

    def test_grouping_preserves_sources(self):
        launches = [{"id": str(i), "declarations": [{"source_ref": {"file": f"examples/{i}.py"}}]}
                    for i in range(10)]
        view = context_view("demo", {}, {}, {}, {}, {"lineage": {"items": []}},
                            {"status": "unknown", "launch_contexts": launches})
        entry, = [n for n in view["nodes"] if n["kind"] == "entry"]
        self.assertEqual(entry["title"], "Examples")
        self.assertEqual(entry["details"]["launch_contexts"], launches)
        self.assertEqual(len(entry["source_refs"]), 10)

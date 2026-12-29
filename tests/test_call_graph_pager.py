"""Legacy call graph page integrity and resource budgets."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest

from src.diagram_generators.call_graph_pager import save_call_graph_pages


def graph(pairs):
    return SimpleNamespace(call_graph=[SimpleNamespace(caller=a, callee=b) for a,b in pairs])


class CallGraphPagerTests(unittest.TestCase):
    def test_unique_pairs_are_preserved_with_collision_safe_ids(self):
        pairs = [("a.b", "c"), ("a_b", "c"), ("a.b", "c"), ("a.b", "a_b")]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "pages"
            rows = save_call_graph_pages(graph(pairs), path, max_edges=1)
            actual = [(r["caller"],r["callee"]) for m in rows for r in m["relationships"]]
            self.assertEqual(sorted(actual), sorted(set(pairs)))
            self.assertEqual(json.loads((path/"manifest.json").read_text()), rows)
            texts = "".join((path/m["file"]).read_text() for m in rows)
            self.assertIn('["a.b"]', texts)
            self.assertIn('["a_b"]', texts)
            self.assertEqual(sum(m["edges"] for m in rows), 3)

    def test_pages_bound_node_and_text_budget(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "pages"
            pairs = [("module.main", f"target_{i}_"+"x"*500) for i in range(100)]
            rows = save_call_graph_pages(graph(pairs), path, max_nodes=12, max_edges=10, max_text_units=2500)
            self.assertEqual(sum(m["edges"] for m in rows),100)
            for m in rows:
                self.assertLessEqual(m["nodes"],12)
                self.assertLessEqual(m["edges"],10)
                self.assertLessEqual(m["text_utf16_units"],2500)

    def test_refuses_nonempty_output(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            (path/"marker").write_text("keep")
            with self.assertRaises(ValueError):
                save_call_graph_pages(graph([("a","b")]),path)
            self.assertEqual((path/"marker").read_text(),"keep")

    def test_empty_graph(self):
        with TemporaryDirectory() as temp:
            self.assertEqual(save_call_graph_pages(graph([]), Path(temp)/"pages"), [])

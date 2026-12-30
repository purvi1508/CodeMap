import random
import unittest
from types import SimpleNamespace

from src.function_selection import select_functions, model_preview_functions


def fn(name, path="app/core.py", complexity=1, line=1, decorators=()):
    return SimpleNamespace(function_id=f"{path}::{name}@{line}", name=name,
                           file_path=path, complexity=complexity, line_number=line,
                           end_line_number=line+9, decorators=decorators)


def edge(a, b, status="resolved_static_candidate", expression="call"):
    return {"caller_id": a.function_id, "target_id": b.function_id,
            "status": status, "expression": expression}


def report(functions, calls=(), **kwargs):
    return select_functions(functions, {"calls": list(calls)}, **kwargs)


class SelectionTests(unittest.TestCase):
    def test_default_limit_100(self):
        functions = [fn(f"f{i}") for i in range(782)]
        selection = report(functions)
        self.assertEqual(selection["selected_count"], 100)
        self.assertEqual(selection["not_selected_count"], 682)
        self.assertEqual(len(selection["functions"]), 782)
        self.assertEqual(len(set(selection["selected_ids"])), 100)

    def test_small_and_exhaustive(self):
        functions = [fn(f"f{i}") for i in range(123)]
        self.assertEqual(report(functions[:8])["selected_count"], 8)
        self.assertEqual(report(functions, limit=0)["selected_count"], 123)
        self.assertEqual(report([])["selected_count"], 0)

    def test_focus_pin_even_low_priority(self):
        a, b = fn("run", "migrations/001.py"), fn("main")
        self.assertEqual(report([a, b], focus=a.function_id, limit=1)["selected_ids"], [a.function_id])

    def test_ambiguous_focus_rejected(self):
        with self.assertRaises(ValueError):
            report([fn("run"), fn("run", "other.py")], focus="run")

    def test_exact_focus_qualification(self):
        a, b = fn("run"), fn("run", "other.py")
        self.assertEqual(report([a, b], focus="other.py::run", limit=1)["selected_ids"], [b.function_id])

    def test_duplicate_missing_and_negative(self):
        a = fn("run")
        for functions in ([a,a], [SimpleNamespace(name="missing")]):
            with self.assertRaises(ValueError):
                report(functions)
        with self.assertRaises(ValueError):
            report([a], limit=-1)

    def test_confirmed_entry_point(self):
        a, b = fn("main"), fn("launch", complexity=1)
        self.assertEqual(report([a,b], limit=1, entry_point_ids=[b.function_id])["selected_ids"], [b.function_id])

    def test_graph_fan_in_and_cross_module(self):
        a, b, c = fn("a"), fn("b", "app/worker.py"), fn("c")
        r = report([a,b,c], [edge(a,b),edge(c,b),edge(a,b),edge(b,b)], limit=1)
        self.assertEqual(r["selected_ids"], [b.function_id])
        row = next(x for x in r["functions"] if x["function_id"]==b.function_id)
        self.assertEqual(row["resolved_fan_in"], 2)
        self.assertEqual(row["cross_module_files"], ["app/core.py"])

    def test_unresolved_and_non_candidate_calls_not_counted(self):
        a,b = fn("a"), fn("b")
        r = report([a,b], [edge(a,b,"unresolved"),edge(a,b,"ambiguous")])
        self.assertTrue(all(x["resolved_fan_in"]==0 for x in r["functions"]))

    def test_focus_neighbours(self):
        a,b,c,d = [fn(n) for n in ("a","b","c","d")]
        r = report([a,b,c,d],[edge(a,b),edge(b,c)], focus=a.function_id, limit=3)
        self.assertSetEqual(set(r["selected_ids"]), {x.function_id for x in (a,b,c)})
        self.assertEqual({x["name"]:x["focus_distance"] for x in r["functions"]},
                         {"a":0,"b":1,"c":2,"d":None})

    def test_lexical_io_hints_only(self):
        a,b = fn("a"),fn("b")
        r = report([a,b], [edge(a,b,"unresolved","db.execute")], limit=1)
        self.assertEqual(r["selected_ids"], [a.function_id])
        self.assertEqual(r["functions"][0]["lexical_io_hints"], ["execute"])
        self.assertEqual(r["functions"][0]["resolved_fan_out"], 0)

    def test_decorator_entry_candidates(self):
        a,b = fn("a"),fn("b", decorators=["router.post('/x')"])
        self.assertEqual(report([a,b], limit=1)["selected_ids"], [b.function_id])

    def test_diversity_and_low_priority(self):
        a = [fn(f"f{i}", complexity=10) for i in range(30)]
        b,c = fn("b","payments/service.py"),fn("c","events/worker.py")
        d = fn("migration", "migrations/m.py")
        r = report(a+[b,c,d], limit=12)
        self.assertIn(b.function_id,r["selected_ids"])
        self.assertIn(c.function_id,r["selected_ids"])
        self.assertNotIn(d.function_id,r["selected_ids"])

    def test_stable_under_shuffling_and_no_mutation(self):
        funcs = [fn(f"f{i}",f"p{i%7}/core.py") for i in range(130)]
        calls = [edge(funcs[i],funcs[i+1]) for i in range(129)]
        first = report(funcs,calls)
        copy = list(funcs)
        random.Random(42).shuffle(copy)
        self.assertEqual(first,report(copy,reversed(calls)))
        self.assertEqual(len(funcs),130)
        self.assertEqual(len(calls),129)

    def test_model_preview_only_python_functions(self):
        model = {"modules":[{"id":"py","language":"python"},{"id":"js","language":"javascript"}],
                 "symbols":[{"id":"a","kind":"function","name":"a","module_id":"py","source":{"file":"a.py"}},
                            {"id":"b","kind":"class","module_id":"py"},
                            {"id":"c","kind":"function","module_id":"js"}]}
        self.assertEqual([x["function_id"] for x in model_preview_functions(model)],["a"])

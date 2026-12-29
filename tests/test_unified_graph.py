"""Conservation, identity, graph pagination and rendering regression tests."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from dataclasses import replace
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.analyzers.language_models import (
    CallFact, ImportFact, ModuleFact, ProjectCodeModel, SourceFile,
    SourceSpan, SymbolFact,
)
from src.analyzers.language_registry import build_project_model, default_registry
from src.diagram_generators.unified_graph import (
    GRAPH_IDS, build_unified_graphs, build_graph_view_plan, main,
    model_from_dict, paginate_graph, validate_bundle, validate_pages,
)


def model_from_sources(*rows):
    return build_project_model(SimpleNamespace(files=[
        SimpleNamespace(relative_path=Path(path), content=source)
        for path, source in rows
    ]))


def sample_model():
    return model_from_sources(
        ("pkg/__init__.py", ""),
        ("pkg/core.py", "def work():\n    return 42\n"),
        ("pkg/main.py", "from pkg.core import work\nimport os\nimport missing_pkg\ndef run():\n    work(); work()\n    missing_pkg.send()\n    return os.getcwd()\ndef unused():\n    pass\n"),
    )


def custom_model(n=5):
    """Build valid source facts independently of any adapter."""
    files, modules, symbols = [], [], []
    for i in range(n):
        path = f"pkg/module_{i:04d}.py"
        files.append(SourceFile(path, "python", "parsed", 4, "a" * 64, "fixture"))
        modules.append(ModuleFact(path, path, "python", f"pkg.module_{i:04d}"))
        symbols.append(SymbolFact(f"f{i}", path, "function", "work", "work",
                                  SourceSpan(path, 1, 4)))
    imports = [ImportFact(modules[0].id, m.name, f"alias{i}", None, m.id,
                          "resolved_static_candidate", SourceSpan(modules[0].path, 1, 1))
               for i, m in enumerate(modules[1:-1], 1)]
    calls = [CallFact("f0", "work", f"f{i}", "resolved_static_candidate",
                      SourceSpan(modules[0].path, 2, 2)) for i in range(n-1)]
    # Same expression and line repeated: two distinct observations, not one.
    calls += [CallFact("f0", "unknown", None, "unresolved", SourceSpan(modules[0].path, 3, 3))] * 2
    return ProjectCodeModel(tuple(files), tuple(modules), tuple(symbols),
                            tuple(imports), tuple(calls),
                            {"python": {"name": "fixture", "version": "1", "capabilities": []}}, 0)


class UnifiedGraphTests(unittest.TestCase):
    def test_roundtrip_model_and_fingerprint(self):
        model = sample_model()
        restored = model_from_dict(json.loads(json.dumps(model.to_dict())))
        self.assertEqual(restored.fingerprint(), model.fingerprint())

    def test_rejects_malformed_schema_coverage_and_span(self):
        model = sample_model()
        for change in ("schema", "coverage", "span", "missing"):
            bad = deepcopy(model.to_dict())
            if change == "schema":
                bad["schema_version"] = "invalid"
            elif change == "coverage":
                bad["coverage"]["parsed_code_files"] = 500
            elif change == "span":
                bad["calls"][0]["source"]["end_line"] = 9000
            else:
                del bad["imports"]
            with self.subTest(change=change), self.assertRaises(ValueError):
                model_from_dict(bad)

    def test_all_imports_and_calls_preserved(self):
        model = sample_model()
        bundle = build_unified_graphs(model)
        self.assertTrue(validate_bundle(bundle, model))
        graphs = bundle["graphs"]
        self.assertEqual(set(graphs), set(GRAPH_IDS))
        self.assertEqual(graphs["dependencies"]["counts"]["observations"], len(model.imports))
        self.assertEqual(graphs["call_graph"]["counts"]["observations"], len(model.calls))
        self.assertEqual(graphs["module_calls"]["counts"]["observations"],
                         sum(c.target_id is not None for c in model.calls))
        self.assertFalse(bundle["runtime_verified"])
        self.assertEqual(bundle["code_model_fingerprint"], model.fingerprint())

    def test_multiset_identical_occurrences_and_aggregation(self):
        model = custom_model()
        bundle = build_unified_graphs(model)
        graph = bundle["graphs"]["call_graph"]
        unresolved = [e for e in graph["edges"] if e["kind"] == "unresolved_call"]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0]["observation_count"], 2)
        a, b = unresolved[0]["fact_ids"]
        self.assertNotEqual(a, b)
        self.assertEqual(bundle["facts"]["calls"][a], bundle["facts"]["calls"][b])
        nodes = {n["id"]: n for n in graph["nodes"]}
        self.assertEqual(nodes[unresolved[0]["target"]]["kind"], "unresolved_call")

    def test_different_calls_same_spelling_not_merged(self):
        model = custom_model()
        extra = CallFact("f1", "unknown", None, "unresolved", SourceSpan(model.modules[1].path, 3, 3))
        model = replace(model, calls=model.calls + (extra,))
        graph = build_unified_graphs(model)["graphs"]["call_graph"]
        unknowns = [n for n in graph["nodes"] if n["kind"] == "unresolved_call"]
        self.assertEqual(len(unknowns), 2)
        self.assertEqual({n["details"]["caller_id"] for n in unknowns}, {"f0", "f1"})

    def test_import_scopes_standard_library_and_unresolved_separate(self):
        model = custom_model()
        imports = (
            ImportFact(model.modules[0].id, "./utils", "utils", None, None, "unresolved",
                       SourceSpan(model.modules[0].path, 1, 1)),
            ImportFact(model.modules[1].id, "./utils", "utils", None, None, "unresolved",
                       SourceSpan(model.modules[1].path, 1, 1)),
            ImportFact(model.modules[0].id, "os", "os", None, None, "standard_library",
                       SourceSpan(model.modules[0].path, 1, 1)),
            ImportFact(model.modules[1].id, "os", "os", None, None, "standard_library",
                       SourceSpan(model.modules[1].path, 1, 1)),
        )
        graph = build_unified_graphs(replace(model, imports=imports))["graphs"]["dependencies"]
        self.assertEqual(sum(n["kind"] == "unresolved_import" for n in graph["nodes"]), 2)
        self.assertEqual(sum(n["kind"] == "standard_library_import" for n in graph["nodes"]), 1)
        self.assertEqual(graph["counts"]["observations"], 4)

    def test_distinct_symbols_and_same_module_self_calls(self):
        model = custom_model()
        bundle = build_unified_graphs(model)
        graphs = bundle["graphs"]
        names = [n for n in graphs["call_graph"]["nodes"] if n["title"] == "work"]
        self.assertEqual(len(names), 5)
        self.assertEqual(len({n["id"] for n in names}), 5)
        self.assertTrue(any(e["source"] == e["target"] for e in graphs["module_calls"]["edges"]))
        self.assertTrue(any(e["source"] == e["target"] for e in graphs["call_graph"]["edges"]))

    def test_missing_import_target_cannot_become_synthetic_resolved(self):
        model = custom_model()
        bad = replace(model.imports[0], target_module_id="missing")
        with self.assertRaises(ValueError):
            build_unified_graphs(replace(model, imports=(bad,)))

    def test_mixed_real_parsers_no_fake_cross_language_edges(self):
        model = model_from_sources(
            ("a.py", "def work(): pass\ndef run(): work()"),
            ("a.js", "function work(){} function run(){work()}"),
            ("a.ts", "function work():void{} function run():void{work()}"),
            ("A.java", "class A { void work(){} void run(){work();} }"),
            ("a.go", "package p\nfunc work() {}\nfunc run(){work()}"),
        )
        bundle = build_unified_graphs(model)
        graph = bundle["graphs"]["call_graph"]
        nodes = {n["id"]: n for n in graph["nodes"]}
        for e in graph["edges"]:
            self.assertEqual(nodes[e["source"]]["language"], nodes[e["target"]]["language"])
        self.assertEqual(graph["counts"]["observations"], len(model.calls))
        self.assertEqual({n["language"] for n in graph["nodes"]}, set(default_registry().supported_languages))
        self.assertEqual(bundle["coverage"]["detected_code_files"], 5)

    def test_no_cross_language_targets_from_malformed_model(self):
        model = model_from_sources(("x.py", "def run(): pass"), ("y.js", "function work(){}"))
        if not any(s.module_id == "y.js" for s in model.symbols):
            self.skipTest("JavaScript grammar unavailable")
        py = next(s for s in model.symbols if s.module_id == "x.py")
        js = next(s for s in model.symbols if s.module_id == "y.js")
        call = CallFact(py.id, "work", js.id, "resolved_static_candidate", py.source)
        with self.assertRaisesRegex(ValueError, "Cross-language call"):
            build_unified_graphs(replace(model, calls=(call,)))

    def test_pagination_large_star_and_isolated_nodes(self):
        bundle = build_unified_graphs(custom_model(500))
        for graph in bundle["graphs"].values():
            pages = paginate_graph(graph, max_nodes=12, max_edges=9)
            self.assertGreater(len(pages), 1)
            self.assertTrue(validate_pages(graph, pages, max_nodes=12, max_edges=9))
            self.assertTrue(all(len(p["node_ids"]) <= 12 and len(p["edge_ids"]) <= 9 for p in pages))
            self.assertEqual(sum(len(p["edge_ids"]) for p in pages), graph["counts"]["edges"])
            self.assertEqual(set(nid for p in pages for nid in p["node_ids"]), {n["id"] for n in graph["nodes"]})
            self.assertEqual(pages, paginate_graph(graph, max_nodes=12, max_edges=9))

    def test_corrupted_page_rejected(self):
        graph = build_unified_graphs(custom_model())["graphs"]["call_graph"]
        pages = paginate_graph(graph, max_nodes=3, max_edges=2)
        bad = deepcopy(pages)
        bad[0]["edge_ids"].pop()
        with self.assertRaises(ValueError):
            validate_pages(graph, bad, max_nodes=3, max_edges=2)
        bad = deepcopy(pages)
        edge = next(e for e in graph["edges"] if e["id"] == bad[0]["edge_ids"][0])
        bad[0]["node_ids"].remove(edge["source"])
        with self.assertRaises(ValueError):
            validate_pages(graph, bad, max_nodes=3, max_edges=2)

    def test_bundle_mutation_detected(self):
        model = custom_model()
        bundle = build_unified_graphs(model)
        bundle["graphs"]["call_graph"]["edges"][0]["observation_count"] += 1
        with self.assertRaises(ValueError):
            validate_bundle(bundle, model)

    def test_pagination_small_budgets_and_empty_graph(self):
        self.assertEqual(paginate_graph({"id": "dependencies", "nodes": [], "edges": []}), [])
        graph = build_unified_graphs(custom_model(3))["graphs"]["call_graph"]
        for args in ({"max_nodes": 1}, {"max_edges": 0}, {"max_nodes": 61}):
            with self.assertRaises(ValueError):
                paginate_graph(graph, **args)
        pages = paginate_graph(graph, max_nodes=2, max_edges=1)
        self.assertTrue(validate_pages(graph, pages, max_nodes=2, max_edges=1))

    def test_plan_matches_existing_renderer_contract_and_full_fact_ids(self):
        from src.ai.architecture_renderer import validate_render_input
        bundle = build_unified_graphs(custom_model(40))
        plan, catalog = build_graph_view_plan(bundle, "Example", max_nodes=12, max_edges=8)
        self.assertTrue(validate_render_input(plan))
        self.assertEqual(plan["evidence_snapshot"]["code_model_fingerprint"], bundle["code_model_fingerprint"])
        page_by_id = {p["id"]: p for pages in catalog.values() for p in pages}
        for view in plan["views"]:
            page = page_by_id[view["id"]]
            graph = bundle["graphs"][page["graph_id"]]
            by_id = {e["id"]: e for e in graph["edges"]}
            self.assertEqual({e["details"]["graph_edge_id"] for e in view["edges"]}, set(page["edge_ids"]))
            for edge in view["edges"]:
                expected = by_id[edge["details"]["graph_edge_id"]]
                self.assertEqual(edge["source_ids"], expected["fact_ids"])
                self.assertFalse(edge["runtime_observed"])

    def test_cli_writes_full_graphs_without_llm_or_renderer(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            source = root / "code_model.json"
            model = custom_model()
            source.write_text(json.dumps(model.to_dict()))
            out = root / "graphs"
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["--code-model", str(source), "--output-dir", str(out)]), 0)
            self.assertIn("LLM calls: 0", output.getvalue())
            graph = json.loads((out / "unified_graph.json").read_text())
            self.assertTrue(validate_bundle(graph, model))
            manifest = json.loads((out / "graph_manifest.json").read_text())
            self.assertEqual(manifest["render_status"], "not_requested")
            self.assertTrue(manifest["not_requested_for_render"])
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--code-model", str(source), "--output-dir", str(out)]), 1)
            self.assertEqual(graph, json.loads((out / "unified_graph.json").read_text()))

    def test_cli_render_selection_and_failure_keeps_graph_data(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            model = custom_model(20)
            source = root / "code_model.json"
            source.write_text(json.dumps(model.to_dict()))
            out = root / "graphs"
            args = ["--code-model", str(source), "--output-dir", str(out),
                    "--render", "--max-nodes", "4", "--render-pages-per-graph", "1"]
            with patch("src.ai.architecture_renderer.render_architecture",
                       side_effect=OSError("dot not found")) as renderer:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    self.assertEqual(main(args), 1)
            selected = renderer.call_args.kwargs["views"]
            self.assertEqual(len(selected), 3)
            manifest = json.loads((out / "graph_manifest.json").read_text())
            self.assertEqual(manifest["render_status"], "failed")
            self.assertGreater(len(manifest["not_requested_for_render"]), 0)
            self.assertTrue(validate_bundle(json.loads((out / "unified_graph.json").read_text()), model))

    def test_empty_source_model_is_explicit(self):
        model = ProjectCodeModel((), (), (), (), (), {}, 0)
        bundle = build_unified_graphs(model)
        plan, catalog = build_graph_view_plan(bundle)
        self.assertFalse(plan["views"])
        self.assertTrue(all(not pages for pages in catalog.values()))
        with TemporaryDirectory() as root:
            root = Path(root)
            source = root / "code_model.json"
            source.write_text(json.dumps(model.to_dict()))
            out = root / "out"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--code-model", str(source), "--output-dir", str(out)]), 1)
            self.assertEqual(json.loads((out / "graph_manifest.json").read_text())["graph_status"], "empty")

    @unittest.skipUnless(shutil.which("dot"), "Graphviz not installed")
    def test_real_graphviz_output_and_manifest(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            source = root / "code_model.json"
            source.write_text(json.dumps(custom_model(3).to_dict()))
            out = root / "graphs"
            # Actual SVG and PNG creation, including recursive self-loop and unresolved call.
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--code-model", str(source), "--output-dir", str(out),
                                       "--render"]), 0)
            manifest = json.loads((out / "graph_manifest.json").read_text())
            self.assertEqual(manifest["render_status"], "rendered")
            render_manifest = json.loads((out / manifest["render_manifest"]).read_text())
            self.assertTrue(render_manifest["views"])
            for view in render_manifest["views"]:
                self.assertTrue(view["graph_elements_verified"])
                for extension in ("dot", "svg", "png"):
                    self.assertGreater((out / "rendered" / view["files"][extension]).stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()

"""Regression tests for CodeMap's language-independent source model."""
from contextlib import redirect_stdout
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
    CallFact, FileOutcome, ImportFact, LanguageFragment, ModuleFact, SourceSpan,
    SymbolFact, detect_language, normalize_path,
)
from src.analyzers.language_registry import LanguageRegistry, build_project_model, default_registry
from src.analyzers.javascript_adapter import parser_dependencies_available
from src.analyzers.java_adapter import java_dependencies_available
from src.analyzers.go_adapter import go_dependencies_available
from src.analyzers.python_adapter import PythonAdapter, prepare_python_analysis
from src.architecture_pipeline import PipelineConfig, STAGES, ensure_fresh_outputs, run_pipeline


def ingestion(*files):
    return SimpleNamespace(files=[SimpleNamespace(relative_path=Path(name), content=content)
                                  for name, content in files])


class ExampleJavaScriptAdapter:
    """A test double proving the protocol accepts non-Python facts.
    This is NOT a JavaScript implementation and is never registered by default.
    """
    language = "javascript"
    name = "test-double"
    version = "0.1"
    capabilities = ("file_modules", "functions")

    def analyze(self, units):
        return LanguageFragment(
            outcomes=tuple(FileOutcome(u.path, "parsed") for u in units),
            modules=tuple(ModuleFact(u.path, u.path, self.language, Path(u.path).stem) for u in units),
            symbols=tuple(SymbolFact(u.path + "::demo@1", u.path, "function", "demo", "demo",
                                     SourceSpan(u.path, 1, 1)) for u in units),
        )


class LanguageAnalysisTests(unittest.TestCase):
    def test_detects_requested_languages_and_variants(self):
        cases = {"a.py": "python", "a.JS": "javascript", "app.jsx": "javascript",
                 "index.mjs": "javascript", "module.cjs": "javascript",
                 "api.ts": "typescript", "ui.tsx": "typescript", "types.d.ts": "typescript",
                 "entry.mts": "typescript", "entry.cts": "typescript",
                 "Main.java": "java", "main.go": "go", "README.md": None,
                 "main.rs": None}
        for name, language in cases.items():
            self.assertEqual(detect_language(name), language)

    def test_default_registry_optional_languages(self):
        registry = default_registry()
        expected = ("python",) + tuple(language for language in ("javascript", "typescript")
                                       if parser_dependencies_available(language))
        expected += ("java",) if java_dependencies_available() else ()
        expected += ("go",) if go_dependencies_available() else ()
        self.assertEqual(registry.supported_languages, expected)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            registry.register(PythonAdapter())

    def test_mixed_inventory_and_unparsed_statuses(self):
        registry = LanguageRegistry()
        registry.register(PythonAdapter())
        model = build_project_model(ingestion(
            ("app.py", "def run():\n    return 1\n"),
            ("broken.py", "def broken(\n"),
            ("empty.py", ""),
            ("missing.py", None),
            ("web.js", "const x = 1;"),
            ("web.tsx", "export const x = 1;"),
            ("Main.java", "class Main {}"),
            ("main.go", "package main"),
            ("notes.md", "notes"),
            ("main.rs", "fn main() {}"),
        ), registry)
        statuses = {f.path: f.status for f in model.files}
        self.assertEqual(statuses["app.py"], "parsed")
        self.assertEqual(statuses["broken.py"], "parse_error")
        self.assertEqual(statuses["empty.py"], "empty_source")
        self.assertEqual(statuses["missing.py"], "unavailable_source")
        for name in ("web.js", "web.tsx", "Main.java", "main.go"):
            self.assertEqual(statuses[name], "unsupported_language")
        self.assertEqual(model.coverage["detected_code_files"], 8)
        self.assertEqual(model.coverage["parsed_code_files"], 1)
        self.assertEqual(model.coverage["unsupported_code_files"], 4)
        self.assertEqual(model.coverage["unparsed_supported_files"], 3)
        self.assertEqual(model.coverage["other_ingested_files"], 2)

    def test_python_source_facts_match_existing_source_index(self):
        ing = ingestion(
            ("app.py", "from helper import increment as inc\nimport os\n"
             "class Worker:\n    def execute(self, x):\n        return inc(x)\n"
             "def run(x):\n    return inc(x) + mystery(x)\n"
             "async def async_run(x):\n    return inc(x)\n"),
            ("helper.py", "def increment(x):\n    return x + 1\n"),
        )
        model = build_project_model(ing)
        from src.ai.architecture_views import SourceIndex
        index = SourceIndex(SimpleNamespace(get_python_files=lambda: ing.files))
        callable_symbols = [s for s in model.symbols if s.kind in {"method", "function"}]
        self.assertEqual({s.id for s in callable_symbols}, set(index.functions))
        self.assertEqual({(s.id, s.source.start_line, s.source.end_line) for s in callable_symbols},
                         {(fn.id, fn.start, fn.end) for fn in index.functions.values()})
        method = next(s for s in model.symbols if s.name == "execute")
        self.assertEqual(method.owner_id, "app.py::Worker@3")
        self.assertTrue(next(s for s in model.symbols if s.name == "async_run").is_async)
        expected = {(fn.id, expression, line, callee.id if callee else None)
                    for fn in index.functions.values() for expression, line in fn.calls
                    for callee in [index.resolve_callee(fn, expression)]}
        self.assertEqual(expected, {(c.caller_id, c.expression, c.source.start_line, c.target_id)
                                    for c in model.calls})
        self.assertEqual(next(i for i in model.imports if i.binding == "inc").target_module_id, "helper.py")
        self.assertEqual(next(i for i in model.imports if i.binding == "os").status, "standard_library")
        self.assertEqual(next(c for c in model.calls if c.expression == "mystery").status, "unresolved")

    def test_no_parseable_python_still_produces_inventory(self):
        model = build_project_model(ingestion(("bad.py", "def (")))
        self.assertEqual(model.files[0].status, "parse_error")
        self.assertFalse(model.modules)

    def test_model_deterministic_and_serializable(self):
        rows = (("app.py", "def run():\n    return 1\n"), ("helper.py", "def hello():\n    return 2\n"))
        model = build_project_model(ingestion(*rows))
        shuffled = build_project_model(ingestion(*reversed(rows)))
        self.assertEqual(model.fingerprint(), shuffled.fingerprint())
        exported = model.to_dict()
        self.assertEqual(exported, json.loads(json.dumps(exported)))
        self.assertNotIn("return 1", json.dumps(exported))
        self.assertEqual(exported["schema_version"], "1.0")

    def test_registry_dispatch_works_without_python(self):
        registry = LanguageRegistry()
        registry.register(ExampleJavaScriptAdapter())
        model = build_project_model(ingestion(("app.js", "function demo() {}"),
                                              ("app.py", "def main(): pass")), registry)
        self.assertEqual(registry.supported_languages, ("javascript",))
        self.assertEqual(model.coverage["parsed_code_files"], 1)
        self.assertEqual(model.files[0].status, "parsed")
        self.assertEqual(model.files[1].status, "unsupported_language")
        self.assertEqual(model.symbols[0].module_id, "app.js")

    def test_rejects_bad_adapter_outcomes_and_foreign_module(self):
        for invalid in ("missing", "foreign"):
            class BadAdapter(ExampleJavaScriptAdapter):
                def analyze(self, units):
                    result = super().analyze(units)
                    if invalid == "missing":
                        return replace(result, outcomes=())
                    return replace(result, modules=(ModuleFact("fake.py", "fake.py", "python", "fake"),))
            registry = LanguageRegistry()
            registry.register(BadAdapter())
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                build_project_model(ingestion(("app.js", "function demo() {}")), registry)

    def test_rejects_dangling_edges_invalid_spans_and_duplicate_paths(self):
        model = build_project_model(ingestion(("app.py", "def run():\n    return helper()\n")))
        call = model.calls[0]
        with self.assertRaises(ValueError):
            replace(model, calls=(replace(call, target_id="made-up", status="resolved_static_candidate"),)).validate()
        with self.assertRaises(ValueError):
            replace(model, calls=(replace(call, source=SourceSpan("app.py", 9, 9)),)).validate()
        with self.assertRaises(ValueError):
            build_project_model(ingestion(("app.py", "a"), ("app.py", "b")))
        for path in ("../escape.py", "/tmp/file.py", "a/../file.py", "a//file.py"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                normalize_path(path)

    def test_rejects_false_parsed_status_for_missing_text(self):
        registry = LanguageRegistry()
        registry.register(ExampleJavaScriptAdapter())
        with self.assertRaisesRegex(ValueError, "no source text"):
            build_project_model(ingestion(("app.js", None)), registry)


@unittest.skipUnless(shutil.which("dot"), "Graphviz required")
class LanguagePipelineTests(unittest.TestCase):
    def test_mixed_repository_keeps_python_pipeline_and_reports_coverage(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "project"
            source.mkdir()
            (source / "app.py").write_text("def process(value):\n    return value + 1\n")
            (source / "frontend.ts").write_text("export function run() { return 1; }")
            config = PipelineConfig(str(source), root / "run", "mixed", offline=True, focus="process")
            ensure_fresh_outputs(config, explicit_output=True)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config), 0)
            model = json.loads((config.codemap / "code_model.json").read_text())
            report = json.loads((config.codemap / "pipeline_report.json").read_text())
            self.assertEqual(model["coverage"]["languages"]["typescript"]["parsed_files"],
                             int(parser_dependencies_available("typescript")))
            self.assertEqual(report["language_coverage"], model["coverage"])
            self.assertEqual(report["architecture_language_scope"], ["python"])
            self.assertEqual(report["pipeline_status"], "success_with_warnings")
            self.assertEqual(len(report["completed_stages"]), 14)
            self.assertTrue((config.codemap / "quality_report.json").is_file())

    def test_non_python_only_stops_before_paid_stage_but_saves_model(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "project"
            source.mkdir()
            (source / "app.js").write_text("function hello() { return 1; }")
            config = PipelineConfig(str(source), root / "run", "js-only", offline=False)
            ensure_fresh_outputs(config, explicit_output=True)
            def forbidden(_):
                self.fail("Unsupported repository must fail before any paid stage")
            stages = tuple((key, title, forbidden if key in {"summaries", "patterns", "component"} else fn)
                           for key, title, fn in STAGES)
            with patch("src.architecture_pipeline.STAGES", stages), redirect_stdout(io.StringIO()):
                self.assertEqual(run_pipeline(config), 1)
            report = json.loads((config.codemap / "pipeline_report.json").read_text())
            model = json.loads((config.codemap / "code_model.json").read_text())
            self.assertEqual(report["completed_stages"], ["ingest"])
            self.assertEqual(report["stopped_at_stage"], "analyze")
            self.assertEqual(model["coverage"]["unsupported_code_files"],
                             int(not parser_dependencies_available("javascript")))
            self.assertEqual(model["coverage"]["parsed_code_files"],
                             int(parser_dependencies_available("javascript")))
            self.assertFalse((config.codemap / "function_llm_summaries.json").exists())


if __name__ == "__main__":
    unittest.main()

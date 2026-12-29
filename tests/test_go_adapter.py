"""Go adapter regression tests with real Tree-sitter syntax trees."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.analyzers.go_adapter import go_dependencies_available
from src.analyzers.java_adapter import java_dependencies_available
from src.analyzers.javascript_adapter import parser_dependencies_available
from src.analyzers.language_registry import build_project_model, default_registry
from src.analyzers.language_scan import main, scan

GO = go_dependencies_available()


def project(*rows):
    return build_project_model(SimpleNamespace(files=[
        SimpleNamespace(relative_path=Path(path), content=source)
        for path, source in rows
    ]))


def calls_for(model, qualified):
    callers = {s.id for s in model.symbols if s.qualified_name == qualified}
    return {c.expression: c for c in model.calls if c.caller_id in callers}


def target_names(model, calls):
    symbols = {s.id: s.qualified_name for s in model.symbols}
    return {expression: symbols.get(call.target_id) for expression, call in calls.items()}


class GoOptionalDependencyTests(unittest.TestCase):
    def test_missing_go_grammar_preserves_other_adapters(self):
        with patch("src.analyzers.go_adapter.go_dependencies_available", return_value=False):
            registry = default_registry()
        self.assertNotIn("go", registry.supported_languages)
        self.assertIn("python", registry.supported_languages)
        for language in ("javascript", "typescript"):
            self.assertEqual(language in registry.supported_languages,
                             parser_dependencies_available(language))
        self.assertEqual("java" in registry.supported_languages, java_dependencies_available())
        model = build_project_model(SimpleNamespace(files=[
            SimpleNamespace(relative_path=Path("main.go"), content="package main")
        ]), registry)
        self.assertEqual(model.files[0].status, "unsupported_language")


@unittest.skipUnless(GO, "Install requirements-languages.txt for Go grammar tests")
class GoAdapterTests(unittest.TestCase):
    def test_module_paths_nearest_manifest_and_package_fallback(self):
        model = project(
            ("go.mod", "module example.com/project\n"),
            ("main.go", "package main"),
            ("lib/a.go", "package helper"),
            ("sub/go.mod", 'module (\n "example.com/sub"\n)\n'),
            ("sub/lib/a.go", "package helper"),
            ("broken/go.mod", "module bad path\n"),
            ("broken/a.go", "package local"),
            ("vendor/x/a.go", "package x"),
            ("testdata/a.go", "package fixtures"),
        )
        self.assertEqual({m.path: m.name for m in model.modules}, {
            "main.go": "example.com/project", "lib/a.go": "example.com/project/lib",
            "sub/lib/a.go": "example.com/sub/lib", "broken/a.go": "local",
            "vendor/x/a.go": "x", "testdata/a.go": "fixtures",
        })
        self.assertEqual(model.other_ingested_files, 3)
        self.assertEqual(project(("a.go", "package util")).modules[0].name, "util")

    def test_named_types_fields_interfaces_and_receiver_methods(self):
        model = project(("types.go", """package demo
type (
    Count int
    Alias = Count
    Base struct {}
    Box[T any] struct {
        Base
        *external.Other
        Left, Right T
        _ int
    }
    Reader interface {
        external.Closer
        Read(p []byte) (int, error)
    }
    Numeric interface { ~int | ~float64 }
)
var (
    x, y int
)
const (
    A = 1
    B = 2
)
func (b *Box[T]) Open() {}
func (b Box[T]) Close() { }
func Start() {}
"""))
        self.assertEqual(model.files[0].status, "parsed")
        symbols = {s.qualified_name: s for s in model.symbols}
        expected = {
            "demo.Count": "type", "demo.Alias": "type_alias", "demo.Base": "struct",
            "demo.Box": "struct", "demo.Box.Base": "embedded_field", "demo.Box.Other": "embedded_field",
            "demo.Box.Left": "field", "demo.Box.Right": "field", "demo.Reader": "interface",
            "demo.Reader.Read": "interface_method", "demo.Numeric": "interface",
            "demo.x": "variable", "demo.y": "variable", "demo.A": "constant", "demo.B": "constant",
            "demo.Box.Open": "method", "demo.Box.Close": "method", "demo.Start": "function",
        }
        self.assertEqual({k: v.kind for k, v in symbols.items()}, expected)
        self.assertEqual(symbols["demo.Box"].bases, ("Base", "external.Other"))
        self.assertEqual(symbols["demo.Reader"].bases, ("external.Closer",))
        self.assertEqual(symbols["demo.Numeric"].bases, ())
        self.assertEqual(symbols["demo.Box.Left"].owner_id, symbols["demo.Box"].id)
        self.assertIsNone(symbols["demo.Box.Open"].owner_id)

    def test_same_package_calls_across_files_and_go_defer(self):
        model = project(
            ("p/a.go", "package p\nfunc Run(){ helper(); go helper(); defer helper(); }"),
            ("p/b.go", "package p\nfunc helper() {}"),
            ("different/b.go", "package p\nfunc helper() {}"),
        )
        calls = calls_for(model, "p.Run")
        self.assertEqual(set(calls), {"helper", "go helper", "defer helper"})
        self.assertTrue(all(c.target_id.startswith("p/b.go::") for c in calls.values()))
        self.assertTrue(all(c.status == "resolved_static_candidate" for c in calls.values()))

    def test_duplicate_definitions_and_incomplete_package_block_targets(self):
        rows = [("a.go", "package p\nfunc Run(){ helper() }"),
                ("b.go", "package p\nfunc helper() {}")]
        for extra in (("c.go", "package p\nfunc helper() {}"),
                      ("c.go", "package p\nfunc broken( "),
                      ("c.go", "package q\nfunc other() {}"),
                      ("c.go", "package p\nvar helper int")):
            with self.subTest(extra=extra):
                self.assertIsNone(calls_for(project(*rows, extra), "p.Run")["helper"].target_id)

    def test_imported_function_targets_and_default_package_alias(self):
        model = project(
            ("go.mod", "module example.com/demo"),
            ("cmd/main.go", """package main
import (
 "example.com/demo/utils"
 alias "example.com/demo/single"
)
func Run() { helpers.Build(); helpers.hidden(); alias.Work() }
"""),
            ("utils/a.go", "package helpers\nfunc Build() {}"),
            ("utils/b.go", "package helpers\nfunc hidden() {}"),
            ("single/a.go", "package single\nfunc Work() {}"),
        )
        imports = {i.binding: i for i in model.imports}
        self.assertIsNone(imports["helpers"].target_module_id)
        self.assertEqual(imports["alias"].target_module_id, "single/a.go")
        self.assertEqual(target_names(model, calls_for(model, "main.Run")),
                         {"helpers.Build": "helpers.Build", "helpers.hidden": None, "alias.Work": "single.Work"})

    def test_external_unknown_default_import_and_dot_import(self):
        for spec in ('"external.example/pkg"', '. "external.example/pkg"'):
            model = project(("a.go", f"package p\nimport {spec}\nfunc helper() {{}}\nfunc Run() {{ helper() }}"))
            self.assertEqual(model.imports[0].binding, "." if spec.startswith(".") else "<default>")
            self.assertIsNone(calls_for(model, "p.Run")["helper"].target_id)
        model = project(("a.go", 'package p\nimport _ "external.example/pkg"\nfunc helper() {}\nfunc Run() { helper() }'))
        self.assertEqual(model.imports[0].binding, "_")
        self.assertIsNotNone(calls_for(model, "p.Run")["helper"].target_id)

    def test_shadowing_keeps_direct_and_imported_calls_unresolved(self):
        model = project(
            ("go.mod", "module example.com/demo"),
            ("p/main.go", """package p
import lib "example.com/demo/lib"
func helper() {}
func another() {}
func A(helper func()) { helper() }
func B() { helper := another; helper() }
func C() { type helper int; helper(2) }
func D() { lib := obj; lib.Work() }
func E() { _ = helper; helper() }
func F() (helper func()) { helper(); return }
func G(lib Obj) { lib.Work() }
func H() { lib.Work() }
"""),
            ("lib/a.go", "package lib\nfunc Work() {}"),
        )
        for name in ("A", "B", "C", "E", "F"):
            with self.subTest(name=name):
                calls = calls_for(model, f"p.{name}")
                self.assertTrue(calls)
                self.assertTrue(all(c.target_id is None for c in calls.values()))
        for name in ("D", "G"):
            self.assertIsNone(calls_for(model, f"p.{name}")["lib.Work"].target_id)
        self.assertIsNotNone(calls_for(model, "p.H")["lib.Work"].target_id)

    def test_receiver_methods_only_for_declared_receiver(self):
        model = project(
            ("p/types.go", "package p\ntype Box[T any] struct{}\nfunc (b *Box[T]) Close() {}"),
            ("p/use.go", """package p
func (b *Box[T]) Run() { b.Close(); defer b.Close(); other.Close() }
func (b *Box[T]) Shadow() { b := other; b.Close() }
func Outside(b Box[int]) { b.Close() }
"""),
        )
        self.assertEqual(target_names(model, calls_for(model, "p.Box.Run")),
                         {"b.Close": "p.Box.Close", "defer b.Close": "p.Box.Close", "other.Close": None})
        self.assertIsNone(calls_for(model, "p.Box.Shadow")["b.Close"].target_id)
        self.assertIsNone(calls_for(model, "p.Outside")["b.Close"].target_id)

    def test_same_module_path_in_two_modules_is_ambiguous(self):
        model = project(
            ("a/go.mod", "module example.com/lib"), ("a/lib.go", "package lib\nfunc Work() {}"),
            ("b/go.mod", "module example.com/lib"), ("b/lib.go", "package lib\nfunc Work() {}"),
            ("main.go", 'package main\nimport lib "example.com/lib"\nfunc Run(){ lib.Work() }'),
        )
        self.assertIsNone(model.imports[0].target_module_id)
        self.assertIsNone(calls_for(model, "main.Run")["lib.Work"].target_id)

    def test_production_targets_exclude_test_files_and_main_packages(self):
        model = project(
            ("go.mod", "module example.com/demo"),
            ("cmd/a.go", 'package main\nimport pkg "example.com/demo/p"\nfunc Run(){ pkg.Work(); pkg.TestOnly(); }'),
            ("p/a.go", "package p\nfunc Work() {}\nfunc Run(){ TestOnly() }"),
            ("p/a_test.go", "package p\nfunc TestOnly() {}\nfunc LocalTest(){ TestOnly() }"),
            ("other/a.go", 'package q\nimport cmd "example.com/demo/cmd"\nfunc Call(){ cmd.Run() }'),
        )
        self.assertEqual(target_names(model, calls_for(model, "main.Run")),
                         {"pkg.Work": "p.Work", "pkg.TestOnly": None})
        self.assertIsNone(calls_for(model, "p.Run")["TestOnly"].target_id)
        self.assertIsNotNone(calls_for(model, "p.LocalTest")["TestOnly"].target_id)
        self.assertIsNone(calls_for(model, "q.Call")["cmd.Run"].target_id)

    def test_nested_function_literals_and_ambiguous_generics(self):
        model = project(("a.go", """package p
func helper() {}
func Generic[T any](v T) {}
func Run() {
    f := func(){ helper() }
    f()
    func(){ helper() }()
    Generic[int](1)
    print("PRIVATE_LITERAL")
}
"""))
        calls = calls_for(model, "p.Run")
        self.assertNotIn("helper", calls)
        generic = [c for c in calls.values() if "Generic" in c.expression or "indexed" in c.expression]
        self.assertTrue(generic)
        self.assertTrue(all(c.target_id is None for c in generic))
        self.assertNotIn("PRIVATE_LITERAL", json.dumps(model.to_dict()))

    def test_parse_diagnostics_and_original_fingerprint(self):
        source = "package p\r\nfunc Écrire() {}"
        model = project(("ok.go", source), ("empty.go", " \n"), ("missing.go", None),
                        ("bad.go", "package p\nfunc bad("), ("no_package.go", "func f() {}"),
                        ("separators.go", "package p\rfunc f(){}"))
        self.assertEqual({f.path: f.status for f in model.files}, {
            "ok.go": "parsed", "empty.go": "empty_source", "missing.go": "unavailable_source",
            "bad.go": "parse_error", "no_package.go": "parse_error", "separators.go": "not_indexed",
        })
        ok = next(f for f in model.files if f.path == "ok.go")
        self.assertEqual(ok.sha256, hashlib.sha256(source.encode()).hexdigest())
        self.assertEqual(model.symbols[0].source.start_line, 2)
        self.assertEqual(model.symbols[0].source.end_line, 2)

    def test_deterministic_mixed_language_project(self):
        rows = [("go.mod", "module example.com/demo"),
                ("a.go", "package p\nfunc Run(){ helper() }\nfunc helper(){}"),
                ("b.py", "def helper(): pass\ndef run(): helper()"),
                ("c.js", "function helper() {}"), ("d.ts", "function helper():void {}"),
                ("E.java", "class E { void helper() {} }")]
        first, second = project(*rows), project(*reversed(rows))
        self.assertEqual(first.fingerprint(), second.fingerprint())
        owners = {s.id: s.module_id for s in first.symbols}
        for call in first.calls:
            if call.target_id:
                self.assertEqual(Path(owners[call.caller_id]).suffix, Path(owners[call.target_id]).suffix)

    def test_real_local_scan_includes_manifest_and_excludes_tests(self):
        with TemporaryDirectory(prefix="codemap-go-") as tmp:
            base = Path(tmp)
            repo, out = base / "repo", base / "out"
            repo.mkdir()
            (repo / "lib").mkdir()
            (repo / "go.mod").write_text("module example.com/demo\n")
            (repo / "main.go").write_text('package main\nimport "example.com/demo/lib"\nfunc Run(){ lib.Work() }\n')
            (repo / "lib" / "a.go").write_text("package lib\nfunc Work() {}\n")
            (repo / "lib" / "a_test.go").write_text("package lib\nfunc TestOnly() {}\n")
            model = scan(str(repo))
            self.assertEqual({m.name for m in model.modules}, {"example.com/demo", "example.com/demo/lib"})
            self.assertEqual(len(model.files), 2)
            self.assertIsNotNone(calls_for(model, "main.Run")["lib.Work"].target_id)
            self.assertEqual(len(scan(str(repo), include_tests=True).files), 3)
            stream = io.StringIO()
            with redirect_stdout(stream):
                status = main([str(repo), "--output-dir", str(out)])
            self.assertEqual(status, 0)
            self.assertIn("LLM calls     : 0", stream.getvalue())
            data = json.loads((out / "codemap" / "code_model.json").read_text())
            self.assertEqual(data["coverage"]["languages"]["go"]["parsed_files"], 2)

if __name__ == "__main__":
    unittest.main()

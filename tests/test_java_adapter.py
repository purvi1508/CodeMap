"""Real Java grammar tests and language-registry compatibility tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.analyzers.java_adapter import JavaAdapter, java_dependencies_available
from src.analyzers.go_adapter import go_dependencies_available
from src.analyzers.javascript_adapter import parser_dependencies_available
from src.analyzers.language_registry import build_project_model, default_registry
from src.analyzers.language_scan import main, scan

JAVA = java_dependencies_available()


def project(*rows):
    return build_project_model(SimpleNamespace(files=[
        SimpleNamespace(relative_path=Path(path), content=source)
        for path, source in rows
    ]))


class JavaOptionalDependencyTests(unittest.TestCase):
    def test_missing_java_grammar_does_not_break_python_or_other_adapters(self):
        with patch("src.analyzers.java_adapter.java_dependencies_available", return_value=False):
            registry = default_registry()
        self.assertNotIn("java", registry.supported_languages)
        self.assertIn("python", registry.supported_languages)
        for language in ("javascript", "typescript"):
            self.assertEqual(language in registry.supported_languages,
                             parser_dependencies_available(language))
        model = build_project_model(SimpleNamespace(files=[
            SimpleNamespace(relative_path=Path("Main.java"), content="class Main {}")
        ]), registry)
        self.assertEqual(model.files[0].status, "unsupported_language")


@unittest.skipUnless(JAVA, "Install requirements-languages.txt for Java grammar tests")
class JavaAdapterTests(unittest.TestCase):
    def test_package_names_are_source_derived_not_directories(self):
        model = project(("src/odd/path/Foo.java", """
            package com.example /* comment */ .api;
            class Foo {}
            class Second {}
        """), ("Default.java", "class Default {}"))
        modules = {m.path: m for m in model.modules}
        self.assertEqual(modules["src/odd/path/Foo.java"].name, "com.example.api.Foo")
        self.assertEqual(modules["Default.java"].name, "Default")
        self.assertEqual({s.qualified_name for s in model.symbols},
                         {"com.example.api.Foo", "com.example.api.Second", "Default"})

    def test_modern_java_types_fields_and_member_ownership(self):
        model = project(("Models.java", """
package demo;
public class Worker<T> extends Base<T> implements One, foo.Two<String> {
    private int count = 0, total = 1;
    Worker() {}
    void execute() {}
    class Nested { void run() {} }
}
interface Contract extends One, foo.Two<String> {
    int DEFAULT = 1;
    default void start() { stop(); }
    void stop();
}
enum Mode implements One {
    FIRST, SECOND(1){ void hidden() { nestedCall(); } };
    Mode() {}
    Mode(int i) {}
    void run() {}
}
record Result(String name, int count) implements One {
    Result { validate(name); }
    Result(String name) { this(name, 0); }
}
@interface Label { String value() default ""; }
"""))
        symbols = {s.qualified_name: s for s in model.symbols}
        expected = {
            "demo.Worker": "class", "demo.Worker.count": "field",
            "demo.Worker.total": "field", "demo.Worker.Worker": "constructor",
            "demo.Worker.execute": "method", "demo.Worker.Nested": "class",
            "demo.Worker.Nested.run": "method", "demo.Contract": "interface",
            "demo.Contract.DEFAULT": "field", "demo.Contract.stop": "method",
            "demo.Mode": "enum", "demo.Mode.FIRST": "enum_constant",
            "demo.Mode.SECOND": "enum_constant", "demo.Result": "record",
            "demo.Result.name": "record_component", "demo.Result.count": "record_component",
            "demo.Label": "annotation_type", "demo.Label.value": "annotation_element",
        }
        for name, kind in expected.items():
            with self.subTest(name=name):
                self.assertEqual(symbols[name].kind, kind)
        self.assertEqual(symbols["demo.Worker"].bases, ("Base", "One", "foo.Two"))
        self.assertEqual(symbols["demo.Contract"].bases, ("One", "foo.Two"))
        self.assertEqual(symbols["demo.Result"].bases, ("One",))
        self.assertEqual(symbols["demo.Worker.Nested"].owner_id, symbols["demo.Worker"].id)
        self.assertEqual(symbols["demo.Worker.Nested.run"].owner_id, symbols["demo.Worker.Nested"].id)
        self.assertNotIn("demo.Mode.hidden", symbols)
        self.assertNotIn("nestedCall", [c.expression for c in model.calls])
        result_ctors = [s for s in model.symbols if s.kind == "constructor"
                        and s.owner_id == symbols["demo.Result"].id]
        self.assertEqual(len(result_ctors), 2)
        self.assertEqual(len({s.id for s in result_ctors}), 2)
        self.assertTrue(any(c.expression == "this()" and c.target_id in {s.id for s in result_ctors}
                            for c in model.calls))

    def test_imports_resolve_by_unique_declared_type_not_filename(self):
        model = project(
            ("src/app/Main.java", """
                package app;
                import lib.Helper;
                import lib.Helper.Nested;
                import static lib.Helper.work;
                import static lib.Helper.*;
                import lib.*;
                import java.util.List;
                import org.vendor.Unknown;
                import duplicate.Same;
                class Main {}
            """),
            ("weird/File.java", "package lib; class Helper { static void work() {} class Nested {} }"),
            ("a/Same.java", "package duplicate; class Same {}"),
            ("b/Same.java", "package duplicate; class Same {}"),
        )
        imports = {i.specifier: i for i in model.imports}
        for specifier in ("lib.Helper", "lib.Helper.Nested", "static lib.Helper.work", "static lib.Helper.*"):
            self.assertEqual(imports[specifier].target_module_id, "weird/File.java")
            self.assertEqual(imports[specifier].status, "resolved_static_candidate")
        for specifier in ("lib.*", "java.util.List", "org.vendor.Unknown", "duplicate.Same"):
            self.assertEqual(imports[specifier].status, "unresolved")
            self.assertIsNone(imports[specifier].target_module_id)

    def test_local_calls_resolve_only_unique_arity_and_owner(self):
        model = project(("Worker.java", """
package demo;
class Worker {
    void run() {
        helper(1);
        this.helper();
        helper(1, 2);
        other.helper(1);
        super.helper(1);
        ambiguous(1);
        flexible();
        flexible(1, 2, 3);
        factory().run();
        Outer.super.helper(1);
    }
    void helper() {}
    void helper(int x) {}
    void ambiguous(int x) {}
    void ambiguous(String x) {}
    void flexible(int... values) {}
    class Inner {
        void run() { helper(1); }
    }
}
"""))
        by_id = {s.id:s for s in model.symbols}
        run = next(s for s in model.symbols if s.qualified_name == "demo.Worker.run")
        calls = [c for c in model.calls if c.caller_id == run.id]
        by_expr = {}
        for c in calls:
            by_expr.setdefault(c.expression, []).append(c)
        self.assertEqual(len(by_expr["helper"]), 2)
        helper_one, helper_two = by_expr["helper"]
        self.assertEqual(by_id[helper_one.target_id].qualified_name, "demo.Worker.helper")
        self.assertIsNone(helper_two.target_id)
        self.assertEqual(by_id[by_expr["this.helper"][0].target_id].qualified_name, "demo.Worker.helper")
        for name in ("other.helper", "super.helper", "Outer.super.helper", "ambiguous", "<dynamic receiver>.run"):
            self.assertIsNone(by_expr[name][0].target_id)
        self.assertTrue(all(c.target_id for c in by_expr["flexible"]))
        inner_run = next(s for s in model.symbols if s.qualified_name == "demo.Worker.Inner.run")
        self.assertIsNone(next(c for c in model.calls if c.caller_id == inner_run.id).target_id)

    def test_overlapping_varargs_do_not_guess(self):
        model = project(("A.java", """
class A {
    void run(){ match(1); }
    void match(int i) {}
    void match(int... i) {}
}
"""))
        self.assertIsNone(next(c for c in model.calls if c.expression == "match").target_id)

    def test_initializer_and_constructor_calls_have_own_source_anchors(self):
        model = project(("A.java", """
class A {
    static { boot(); }
    { boot(); }
    A(){ this(1); }
    A(int i){ super(); }
    static void boot(){}
}
"""))
        by_id = {s.id:s for s in model.symbols}
        calls = [c for c in model.calls if c.expression == "boot"]
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(by_id[c.caller_id].kind == "initializer" for c in calls))
        self.assertTrue(all(by_id[c.target_id].kind == "method" for c in calls))
        this_call = next(c for c in model.calls if c.expression == "this()")
        self.assertNotEqual(this_call.caller_id, this_call.target_id)
        self.assertEqual(by_id[this_call.target_id].kind, "constructor")
        self.assertIsNone(next(c for c in model.calls if c.expression == "super()").target_id)

    def test_no_nested_callback_attribution_or_literal_source_leak(self):
        model = project(("A.java", """
class A {
    int field = ignoredField();
    void run() {
        System.out.println("private-value");
        Runnable callback = () -> ignoredLambda();
        class Local { void f(){ ignoredLocal(); } }
        new Object(){ void f(){ ignoredAnonymous(); } };
        new java.util.ArrayList<String>();
        Object x = factory().method();
        Reference r = A::ignoredReference;
        arr[0].run();
    }
}
"""))
        expressions = {c.expression for c in model.calls}
        self.assertIn("System.out.println", expressions)
        self.assertIn("new Object", expressions)
        self.assertIn("new java.util.ArrayList", expressions)
        self.assertIn("factory", expressions)
        self.assertIn("<dynamic receiver>.method", expressions)
        self.assertIn("<dynamic receiver>.run", expressions)
        for name in ("ignoredField", "ignoredLambda", "ignoredLocal", "ignoredAnonymous", "ignoredReference"):
            self.assertNotIn(name, expressions)
        self.assertNotIn("private-value", json.dumps(model.to_dict()))

    def test_source_spans_overload_ids_and_unicode(self):
        source = "package p;\r\nclass Café {\r\n void f(){} void f(int x){}\r\n void run(){ f(); }\r\n}\r\n"
        model = project(("Café.java", source))
        f = [s for s in model.symbols if s.name == "f"]
        self.assertEqual(len(f), 2)
        self.assertNotEqual(f[0].id, f[1].id)
        self.assertTrue(all(s.source.start_line == 3 for s in f))
        call = next(c for c in model.calls if c.expression == "f")
        self.assertEqual(call.source.start_line, 4)
        self.assertEqual(call.target_id, next(s.id for s in f if s.id.endswith("@3:2")))
        self.assertEqual(model.fingerprint(), project(("Café.java", source)).fingerprint())

    def test_record_varargs_receiver_parameter_and_comments_in_arguments(self):
        model = project(("A.java", """
record Words(String... values) {
    Words { run(); }
    void run(Words this) { helper(/* comment */); }
    void helper() {}
}
"""))
        self.assertTrue(any(s.kind == "record_component" and s.name == "values" for s in model.symbols))
        call = next(c for c in model.calls if c.expression == "helper")
        self.assertIsNotNone(call.target_id)

    def test_file_outcomes_and_jpms_module(self):
        model = project(("ok.java", "class A {}"),
                        ("Broken.java", "class Broken { void broken("),
                        ("Missing.java", None), ("Empty.java", " \n"),
                        ("CR.java", "class A {\r void run() {} }"),
                        ("module-info.java", "open module com.example { requires java.sql; }"),
                        ("package-info.java", "@Deprecated package foo.bar;"))
        statuses = {f.path:f.status for f in model.files}
        self.assertEqual(statuses, {"ok.java":"parsed", "Broken.java":"parse_error",
                                    "Missing.java":"unavailable_source", "Empty.java":"empty_source",
                                    "CR.java":"not_indexed", "module-info.java":"parsed",
                                    "package-info.java":"parsed"})
        self.assertTrue(any(s.kind == "java_module" and s.name == "com.example" for s in model.symbols))
        self.assertEqual(next(m.name for m in model.modules if m.path == "package-info.java"),
                         "foo.bar.package-info")

    def test_fingerprint_deterministic_across_file_order(self):
        rows = (("Foo.java", "package a; import b.Bar; class Foo { void f(){} }"),
                ("Bar.java", "package b; class Bar {}"))
        model = project(*rows)
        self.assertEqual(model.fingerprint(), project(*reversed(rows)).fingerprint())
        self.assertEqual(model.to_dict(), json.loads(json.dumps(model.to_dict())))

    def test_java_only_cli_excludes_tests_and_preserves_output(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "project"
            src.mkdir()
            (src / "Main.java").write_text("class Main { void run() {} }")
            (src / "MainTest.java").write_text("class MainTest {}")
            (src / "test").mkdir()
            (src / "test" / "Fixture.java").write_text("class Fixture {}")
            self.assertEqual([f.path for f in scan(str(src)).files], ["Main.java"])
            self.assertEqual(len(scan(str(src), include_tests=True).files), 3)
            args = [str(src), "--output-dir", str(root / "output")]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(args), 0)
            self.assertIn("LLM calls     : 0", output.getvalue())
            path = root / "output" / "codemap" / "code_model.json"
            old = path.read_bytes()
            self.assertEqual(json.loads(old)["coverage"]["parsed_code_files"], 1)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(args), 1)
            self.assertEqual(path.read_bytes(), old)

    def test_java_coexists_with_all_previously_supported_languages(self):
        model = project(("app.py", "def run():\n    return 1\n"),
                        ("app.js", "function run() { return 1; }"),
                        ("app.ts", "function run(): number { return 1; }"),
                        ("Main.java", "class Main { void run() {} }"),
                        ("main.go", "package main"))
        expected = (2 + int(parser_dependencies_available("javascript"))
                    + int(parser_dependencies_available("typescript")) + int(go_dependencies_available()))
        self.assertEqual(model.coverage["parsed_code_files"], expected)
        self.assertEqual(model.coverage["unsupported_code_files"], 5 - expected)
        self.assertEqual(len({s.id for s in model.symbols}), len(model.symbols))

if __name__ == "__main__":
    unittest.main()

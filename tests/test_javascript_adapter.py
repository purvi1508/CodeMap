"""Tests use actual Tree-sitter grammars; no JavaScript execution or LLM calls."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.analyzers.javascript_adapter import parser_dependencies_available
from src.analyzers.java_adapter import java_dependencies_available
from src.analyzers.go_adapter import go_dependencies_available
from src.analyzers.language_registry import build_project_model, default_registry
from src.analyzers.language_scan import main, scan

JS = parser_dependencies_available("javascript")
TS = parser_dependencies_available("typescript")


def project(*rows):
    return build_project_model(SimpleNamespace(files=[
        SimpleNamespace(relative_path=Path(path), content=source) for path, source in rows
    ]))


class OptionalDependencyTests(unittest.TestCase):
    def test_python_remains_available_without_grammars(self):
        with patch("src.analyzers.javascript_adapter.parser_dependencies_available", return_value=False), \
             patch("src.analyzers.java_adapter.java_dependencies_available", return_value=False), \
             patch("src.analyzers.go_adapter.go_dependencies_available", return_value=False):
            registry = default_registry()
        self.assertEqual(registry.supported_languages, ("python",))


@unittest.skipUnless(JS, "Install requirements-languages.txt for JavaScript parser tests")
class JavascriptTests(unittest.TestCase):
    def test_file_variants_and_error_outcomes(self):
        model = project(("a.js", "function a() { return 1; }"),
                        ("View.jsx", "export const View = () => <div />;"),
                        ("b.mjs", "export const b = () => 2;"),
                        ("c.cjs", "module.exports = function() {};"),
                        ("broken.js", "function broken( {"),
                        ("empty.js", "  \n"), ("missing.js", None),
                        ("windows.js", "function run() {\r\n  return 1;\r\n}\r\n"))
        outcomes = {f.path: f.status for f in model.files}
        for file in ("a.js", "View.jsx", "b.mjs", "c.cjs", "windows.js"):
            self.assertEqual(outcomes[file], "parsed")
        self.assertEqual(outcomes["broken.js"], "parse_error")
        self.assertEqual(outcomes["empty.js"], "empty_source")
        self.assertEqual(outcomes["missing.js"], "unavailable_source")
        self.assertEqual(next(s.source.end_line for s in model.symbols if s.name == "run"), 3)

    def test_class_methods_arrows_and_ownership(self):
        model = project(("source.js", '''
async function run(value) {
  return helper(value);
}
function helper(x) { return x; }
const arrow = async (x) => helper(x);
const named = function namedInside(x) { return helper(x); };
class Worker extends Base {
  constructor() {}
  #hidden() { return helper(1); }
  field = () => helper(2);
  async execute() { return run(1); }
}
const Factory = class extends Worker { go() { return run(2); } };
export default function() { return new Factory(); }
'''))
        symbols = {s.qualified_name: s for s in model.symbols}
        self.assertEqual(symbols["Worker"].bases, ("Base",))
        self.assertEqual(symbols["Factory"].bases, ("Worker",))
        for name in ("run", "arrow", "Worker.execute"):
            self.assertTrue(symbols[name].is_async)
        for name in ("Worker.constructor", "Worker.#hidden", "Worker.field", "Worker.execute"):
            self.assertEqual(symbols[name].owner_id, symbols["Worker"].id)
        self.assertIn("Factory.go", symbols)
        self.assertIn("named", symbols)
        self.assertIn("<default>", symbols)
        self.assertIn("new Factory", [c.expression for c in model.calls])

    def test_esm_imports_reexports_require_dynamic_import_and_ambiguity(self):
        model = project(
            ("src/app.js", '''
import client, {foo as alias, second} from "./lib";
import * as helpers from './helpers.js';
import 'pkg';
import './side.js';
export { value } from './side.js';
const local = require('./helpers.js');
const lazy = import('./side.js');
const unresolved = require('external');
const ambiguous = require('./ambiguous');
const cross = require('./only-ts');
const escape = require('../../outside');
function run() { return import('./side.js'); }
'''),
            ("src/lib.js", "export function foo() {}"),
            ("src/helpers.js", "export const value = 1;"),
            ("src/side.js", "export const value = 2;"),
            ("src/ambiguous.js", "export const a = 1;"),
            ("src/ambiguous/index.js", "export const b = 1;"),
            ("src/only-ts.ts", "export const x = 1;"),
        )
        imports = {i.binding: i for i in model.imports if i.module_id == "src/app.js"}
        self.assertEqual(imports["alias"].imported_name, "foo")
        self.assertEqual(imports["alias"].target_module_id, "src/lib.js")
        self.assertEqual(imports["client"].imported_name, "default")
        self.assertEqual(imports["helpers"].imported_name, "*")
        self.assertEqual(imports["local"].target_module_id, "src/helpers.js")
        self.assertEqual(imports["lazy"].target_module_id, "src/side.js")
        self.assertEqual(imports["<import>"].target_module_id, "src/side.js")
        self.assertEqual(imports["<re-export>"].target_module_id, "src/side.js")
        for key in ("ambiguous", "cross", "escape", "unresolved"):
            self.assertEqual(imports[key].status, "unresolved")
            self.assertIsNone(imports[key].target_module_id)
        self.assertTrue(any(i.specifier == "pkg" and i.status == "unresolved" for i in model.imports))

    def test_lexical_calls_do_not_leak_nested_scope_or_literals(self):
        model = project(("a.js", '''
function helper(x) { return x; }
function run() {
    helper("private-input");
    object.method();
    object["private-key"]();
    (factory())();
    items.map(x => nestedCallback(x));
    function inner() { nestedFunction(); }
    return new Worker();
}
run();
'''))
        run = next(s for s in model.symbols if s.name == "run")
        helper = next(s for s in model.symbols if s.name == "helper")
        calls = [c for c in model.calls if c.caller_id == run.id]
        by_name = {c.expression: c for c in calls}
        self.assertEqual(by_name["helper"].target_id, helper.id)
        self.assertIn("object.method", by_name)
        self.assertIn("<computed member>", by_name)
        self.assertIn("new Worker", by_name)
        self.assertIn("factory", by_name)
        self.assertNotIn("nestedCallback", [c.expression for c in model.calls])
        self.assertNotIn("nestedFunction", [c.expression for c in model.calls])
        self.assertNotIn("private-input", json.dumps(model.to_dict()))
        self.assertNotIn("private-key", json.dumps(model.to_dict()))
        self.assertTrue(any(c.target_id == run.id and c.caller_id.endswith("<module>@1:0")
                            for c in model.calls))

    def test_no_resolution_when_shadowed_reassigned_or_dynamic(self):
        for source in (
            "function helper() {} function run(helper) { helper(); }",
            "function helper() {} function run() { const {helper} = obj; helper(); }",
            "function helper() {} helper = replacement; helper();",
            'function helper() {} eval("something"); helper();',
            "function helper() {} function helper() {} helper();",
        ):
            with self.subTest(source=source):
                model = project(("a.js", source))
                calls = [c for c in model.calls if c.expression == "helper"]
                self.assertTrue(calls)
                self.assertTrue(all(c.target_id is None for c in calls))

    def test_unicode_and_duplicate_line_positions(self):
        model = project(("a.js", "const café = () => other(); const b = () => café();\n"
                         "function same() {} function same() {}"))
        self.assertEqual(len({s.id for s in model.symbols}), len(model.symbols))
        self.assertTrue(any(c.expression == "café" for c in model.calls))
        self.assertEqual(model.fingerprint(), project(("a.js", "const café = () => other(); const b = () => café();\n"
                         "function same() {} function same() {}")).fingerprint())

    def test_static_scan_cli_excludes_test_files_and_preserves_outputs(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            src = root / "project"
            src.mkdir()
            (src / "main.js").write_text("export function work() { return 1; }")
            (src / "main.test.js").write_text("function test() {}")
            (src / "module.spec.ts").write_text("function check() {}")
            (src / "__tests__").mkdir()
            (src / "__tests__" / "foo.js").write_text("function demo() {}")
            model = scan(str(src))
            self.assertEqual({f.path for f in model.files}, {"main.js"})
            self.assertEqual(len(scan(str(src), include_tests=True).files), 4)
            args = [str(src), "--output-dir", str(root / "output")]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(args), 0)
                self.assertIn("LLM calls     : 0", output.getvalue())
            path = root / "output" / "codemap" / "code_model.json"
            old = path.read_bytes()
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(args), 1)
            self.assertEqual(path.read_bytes(), old)


@unittest.skipUnless(TS, "Install requirements-languages.txt for TypeScript parser tests")
class TypescriptTests(unittest.TestCase):
    def test_ts_tsx_mts_cts_declarations_and_grammar(self):
        model = project(
            ("types.d.ts", "export interface Person { name: string }; export type ID = string;"),
            ("main.ts", '''
import type {Person} from "./types.d.ts";
import other = require("./helpers");
enum Mode { One, Two }
export async function run(p: Person): Promise<string> { return p.name; }
abstract class Worker extends Base implements Person {
    name: string = "a";
    abstract exec(): void;
    protected async go() { return run(this); }
}
'''),
            ("helpers.ts", "export const f = (n: number) => n + 1;"),
            ("view.tsx", "export const View = () => <div>{render()}</div>;"),
            ("lib.mts", "export const f = (x: number): number => x;"),
            ("lib.cts", "const f = (x: number): number => x;"),
        )
        self.assertEqual(model.coverage["parsed_code_files"], 6)
        symbols = {s.qualified_name: s for s in model.symbols if s.module_id == "main.ts"}
        self.assertIn("Mode", symbols)
        self.assertEqual(symbols["Mode"].kind, "enum")
        self.assertTrue(symbols["run"].is_async)
        self.assertIn("Base", symbols["Worker"].bases)
        self.assertEqual(symbols["Worker.go"].owner_id, symbols["Worker"].id)
        self.assertTrue(symbols["Worker.go"].is_async)
        self.assertTrue(any(s.name == "Person" and s.kind == "interface" for s in model.symbols))
        self.assertTrue(any(s.name == "ID" and s.kind == "type_alias" for s in model.symbols))
        self.assertTrue(any(c.expression == "render" for c in model.calls))
        imports = {i.binding: i for i in model.imports}
        self.assertEqual(imports["Person"].target_module_id, "types.d.ts")
        self.assertEqual(imports["other"].target_module_id, "helpers.ts")

    def test_typescript_relative_import_does_not_guess_javascript_mapping(self):
        model = project(("app.ts", 'import {x} from "./other.js";'),
                        ("other.ts", "export const x = 1;"))
        self.assertIsNone(model.imports[0].target_module_id)

    def test_fingerprint_stable_across_ingestion_order(self):
        files = (("a.ts", 'import {b} from "./b"; export function a() { return b(); }'),
                 ("b.ts", "export function b() { return 1; }"))
        self.assertEqual(project(*files).fingerprint(), project(*reversed(files)).fingerprint())


@unittest.skipUnless(JS and TS, "Install requirements-languages.txt for mixed-language tests")
class MixedLanguageTests(unittest.TestCase):
    def test_mixed_languages_report_coverage_according_to_available_grammars(self):
        model = project(("app.py", "def run():\n    return 1\n"),
                        ("index.js", "function run() { return 1; }"),
                        ("index.ts", "function run(): number { return 1; }"),
                        ("Main.java", "class Main {}"), ("main.go", "package main"))
        extra = int(java_dependencies_available()) + int(go_dependencies_available())
        self.assertEqual(model.coverage["parsed_code_files"], 3 + extra)
        self.assertEqual(model.coverage["unsupported_code_files"], 2 - extra)
        self.assertEqual(len({s.id for s in model.symbols}), len(model.symbols))


if __name__ == "__main__":
    unittest.main()

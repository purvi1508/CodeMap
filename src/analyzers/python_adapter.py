"""Python adapter for the language-neutral code model.

Use the existing conservative Python SourceIndex, preserving the same
function IDs, source spans and import/call candidates as architecture evidence.
The original CodeAnalyzer remains the legacy structural-diagram bridge.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys
from types import SimpleNamespace

from .language_models import (
    CallFact, FileOutcome, ImportFact, LanguageFragment,
    ModuleFact, SourceSpan, SourceUnit, SymbolFact,
)


class PythonAdapter:
    language = "python"
    name = "python-ast"
    version = "1.0"
    capabilities = ("file_modules", "top_level_classes", "top_level_functions",
                    "direct_class_methods", "module_import_bindings", "lexical_calls",
                    "static_resolution_candidates")

    def analyze(self, units: tuple[SourceUnit, ...]) -> LanguageFragment:
        # Import lazily so the registry itself remains language-independent.
        from ..ai.architecture_views import SourceIndex

        # SourceIndex accepts an ingestion-like object and uses only
        # get_python_files(), relative_path and content. No disk I/O.
        inputs = [SimpleNamespace(relative_path=Path(u.path), content=u.content)
                  for u in units if u.content]
        index = None
        if inputs:
            try:
                index = SourceIndex(SimpleNamespace(get_python_files=lambda: inputs))
            except ValueError as exc:
                if str(exc) != "No parseable Python source files were found.":
                    raise

        indexed = {m.path for m in index.modules.values()} if index is not None else set()
        outcomes = []
        for unit in units:
            if unit.path in indexed:
                outcomes.append(FileOutcome(unit.path, "parsed"))
            elif unit.content is None:
                outcomes.append(FileOutcome(unit.path, "unavailable_source", "No ingested source text"))
            elif not unit.content:
                outcomes.append(FileOutcome(unit.path, "empty_source", "Empty file"))
            else:
                # Only retry parsing to diagnose an omitted file; the normal
                # path reuses SourceIndex's AST rather than parsing again.
                try:
                    ast.parse(unit.content)
                except (SyntaxError, ValueError):
                    outcomes.append(FileOutcome(unit.path, "parse_error", "Python syntax could not be parsed"))
                else:
                    outcomes.append(FileOutcome(unit.path, "not_indexed", "Ambiguous module name or omitted source"))

        if index is None:
            return LanguageFragment(outcomes=tuple(outcomes))

        modules, symbols, imports, calls = [], [], [], []
        for module in sorted(index.modules.values(), key=lambda m: m.path):
            modules.append(ModuleFact(module.path, module.path, self.language, module.name))
            classes = []
            for node in module.tree.body:
                if isinstance(node, ast.ClassDef):
                    span = SourceSpan(module.path, node.lineno, node.end_lineno or node.lineno)
                    symbol = SymbolFact(f"{module.path}::{node.name}@{node.lineno}",
                                        module.path, "class", node.name, node.name, span,
                                        bases=tuple(ast.unparse(base) for base in node.bases))
                    classes.append(symbol)
                    symbols.append(symbol)

            for fn in module.functions:
                owner = next((c for c in classes if fn.qualified.startswith(c.name + ".")
                              and c.source.start_line <= fn.start <= fn.end <= c.source.end_line), None)
                symbol = SymbolFact(fn.id, module.path, "method" if owner else "function",
                                    fn.name, fn.qualified, SourceSpan(fn.path, fn.start, fn.end),
                                    owner.id if owner else None,
                                    is_async=isinstance(fn.tree, ast.AsyncFunctionDef))
                symbols.append(symbol)
                for expression, line in fn.calls:
                    callee = index.resolve_callee(fn, expression)
                    calls.append(CallFact(fn.id, expression, callee.id if callee else None,
                                          "resolved_static_candidate" if callee else "unresolved",
                                          SourceSpan(fn.path, line, line)))

            for binding, (target, imported_name, line) in sorted(module.imports.items()):
                resolved = index.resolve_import(module, binding)
                internal = index.modules[resolved[0]].path if resolved else None
                status = ("resolved_static_candidate" if internal else
                          "standard_library" if target.split(".")[0] in sys.stdlib_module_names
                          else "unresolved")
                imports.append(ImportFact(module.path, target, binding, imported_name,
                                          internal, status, SourceSpan(module.path, line, line)))

        return LanguageFragment(tuple(outcomes), tuple(modules), tuple(symbols),
                                tuple(imports), tuple(calls))


def prepare_python_analysis(ingestion, project_model, *, focus=None):
    """Compatibility bridge; this is intentionally Python-only until Step 19+.

    Reject unsupported focus or no analyzable Python functions BEFORE the
    pipeline can make LLM calls. Do not alter the existing AnalysisResult.
    """
    from .code_analyzer import CodeAnalyzer

    python_modules = {m.id for m in project_model.modules if m.language == "python"}
    functions = [s for s in project_model.symbols
                 if s.module_id in python_modules and s.kind in {"function", "method"}]
    if not python_modules:
        detected = ", ".join(project_model.coverage["languages"]) or "none"
        raise ValueError("No parseable Python source files were found. "
                         f"Detected languages: {detected}. See code_model.json; "
                         "non-Python architecture adapters are not implemented yet.")
    if not functions:
        raise ValueError("No supported Python functions/methods found for workflow analysis.")
    if focus:
        matched = [f for f in functions if focus in {
            f.id, f.qualified_name, f.name, f"{f.source.file}::{f.qualified_name}"}]
        if len(matched) != 1:
            raise ValueError(f"--focus must match exactly one Python function; matches={len(matched)}")
    result = CodeAnalyzer().analyze(ingestion)
    if not result.modules:
        raise RuntimeError("No supported Python source modules were discovered.")
    return result

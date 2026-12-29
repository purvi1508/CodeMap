"""Plugin registry and project-level orchestration for static language adapters.

Python remains built in. JavaScript, TypeScript, Java and Go are
registered when their optional Tree-sitter dependencies are available.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .language_models import (
    LANGUAGES, FILE_STATUSES, LanguageFragment, ProjectCodeModel, SourceFile, SourceUnit,
    detect_language, normalize_path,
)


class LanguageAdapter(Protocol):
    language: str
    name: str
    version: str
    capabilities: tuple[str, ...]

    def analyze(self, units: tuple[SourceUnit, ...]) -> LanguageFragment:
        """Return language-neutral facts and exactly one outcome per file."""
        ...


class LanguageRegistry:
    def __init__(self):
        self._adapters: dict[str, LanguageAdapter] = {}

    def register(self, adapter: LanguageAdapter):
        language = adapter.language
        if language not in LANGUAGES:
            raise ValueError(f"Unknown language: {language}")
        if language in self._adapters:
            raise ValueError(f"Duplicate language adapter: {language}")
        if not adapter.name or not adapter.version or not callable(adapter.analyze):
            raise TypeError("Adapter requires a name, version and analyze method")
        if not isinstance(adapter.capabilities, (tuple, list)) or not all(isinstance(c, str) and c for c in adapter.capabilities):
            raise TypeError("Adapter capabilities must be a sequence of nonempty strings")
        self._adapters[language] = adapter

    def get(self, language):
        return self._adapters.get(language)

    @property
    def supported_languages(self):
        return tuple(language for language in LANGUAGES if language in self._adapters)

    def describe(self):
        return {language: {"name": adapter.name, "version": adapter.version,
                           "capabilities": list(adapter.capabilities)}
                for language, adapter in sorted(self._adapters.items())}


def default_registry():
    from .python_adapter import PythonAdapter
    registry = LanguageRegistry()
    registry.register(PythonAdapter())
    from .javascript_adapter import (
        JavaScriptAdapter, TypeScriptAdapter, parser_dependencies_available,
    )
    for adapter_type in (JavaScriptAdapter, TypeScriptAdapter):
        if parser_dependencies_available(adapter_type.language):
            registry.register(adapter_type())
    from .java_adapter import JavaAdapter, java_dependencies_available
    if java_dependencies_available():
        registry.register(JavaAdapter())
    from .go_adapter import GoAdapter, go_dependencies_available
    if go_dependencies_available():
        registry.register(GoAdapter())
    return registry


def build_project_model(ingestion, registry: LanguageRegistry | None = None) -> ProjectCodeModel:
    """Classify only files that ingestion supplied, dispatch to registered adapters,
    and validate the merged, JSON-safe project model. No LLM calls.
    """
    registry = default_registry() if registry is None else registry
    groups: dict[str, list[SourceUnit]] = {language: [] for language in LANGUAGES}
    seen = set()
    go_module_files = {}
    other = 0
    for file in ingestion.files:
        path = normalize_path(Path(file.relative_path).as_posix())
        if path in seen:
            raise ValueError(f"Duplicate ingested source path: {path}")
        seen.add(path)
        language = detect_language(path)
        if language is None:
            other += 1
            if Path(path).name == "go.mod":
                go_module_files[path] = file.content
            continue
        groups[language].append(SourceUnit(path, language, file.content))

    files, modules, symbols, imports, calls = [], [], [], [], []
    for language, units in groups.items():
        if not units:
            continue
        adapter = registry.get(language)
        if adapter is None:
            for unit in units:
                files.append(SourceFile(unit.path, language, "unsupported_language",
                                        unit.line_count, unit.sha256,
                                        diagnostic="No static analyzer adapter registered"))
            continue

        # Go package paths require module manifests. Optional context is
        # limited to already-ingested go.mod files; other adapters retain the
        # original analyze(units) protocol, including custom Go adapters.
        contextual = getattr(adapter, "analyze_with_module_files", None) if language == "go" else None
        fragment = (contextual(tuple(units), go_module_files) if callable(contextual)
                    else adapter.analyze(tuple(units)))
        if not isinstance(fragment, LanguageFragment):
            raise TypeError(f"Adapter {adapter.name} did not return LanguageFragment")
        outcomes = {row.path: row for row in fragment.outcomes}
        if len(outcomes) != len(fragment.outcomes) or set(outcomes) != {u.path for u in units}:
            raise ValueError(f"Adapter {adapter.name} must report exactly one outcome per input file")
        own_modules = {m.id for m in fragment.modules}
        own_symbols = {s.id for s in fragment.symbols}
        if any(m.language != language or m.path not in outcomes for m in fragment.modules):
            raise ValueError(f"Adapter {adapter.name} invented another language or source path")
        if any(s.module_id not in own_modules for s in fragment.symbols):
            raise ValueError(f"Adapter {adapter.name} returned a foreign symbol")
        if any(i.module_id not in own_modules or
               (i.target_module_id is not None and i.target_module_id not in own_modules)
               for i in fragment.imports):
            raise ValueError(f"Adapter {adapter.name} returned a foreign import relationship")
        if any(c.caller_id not in own_symbols or
               (c.target_id is not None and c.target_id not in own_symbols) for c in fragment.calls):
            raise ValueError(f"Adapter {adapter.name} returned a foreign call relationship")

        for unit in units:
            row = outcomes[unit.path]
            if row.status not in FILE_STATUSES or row.status == "unsupported_language":
                raise ValueError(f"Invalid registered-adapter outcome for {unit.path}")
            files.append(SourceFile(unit.path, language, row.status, unit.line_count,
                                    unit.sha256, adapter.name, row.diagnostic))
        modules.extend(fragment.modules)
        symbols.extend(fragment.symbols)
        imports.extend(fragment.imports)
        calls.extend(fragment.calls)

    # Sorting makes reports stable; Python's adapter still receives files in
    # original ingestion order to match existing module collision behavior.
    model = ProjectCodeModel(
        files=tuple(sorted(files, key=lambda f: f.path)),
        modules=tuple(sorted(modules, key=lambda m: m.id)),
        symbols=tuple(sorted(symbols, key=lambda s: (s.source.file, s.source.start_line, s.id))),
        imports=tuple(sorted(imports, key=lambda i: (i.source.file, i.source.start_line, i.binding))),
        calls=tuple(sorted(calls, key=lambda c: (c.source.file, c.source.start_line, c.caller_id, c.expression))),
        adapters=registry.describe(), other_ingested_files=other,
        limitations=(
            "File coverage describes ingested files only, not every file in the repository.",
            "Parsed files do not imply all syntax or runtime relationships were understood.",
            "Python scope: top-level functions/classes, direct class methods, module-level import bindings and lexical calls.",
            "Resolution is a static candidate; dynamic dispatch, shadowing and runtime behavior are not proven.",
            "Python nested definitions and lambdas are not modeled.",
            "JavaScript/TypeScript scope: top-level named functions, named function expressions/arrows, classes and direct methods, type declarations, lexical imports and calls.",
            "JavaScript/TypeScript nested anonymous callbacks, nested definitions, computed property names and unmodeled class bodies are excluded from callable attribution.",
            "JavaScript/TypeScript import targets are unambiguous same-language relative path candidates only; package resolution, tsconfig aliases, type checking and imported-call resolution are not implemented.",
            "Literal require/import calls are dependency candidates, not proof that a runtime module loader was invoked.",
            "Java scope: declared packages, file modules, named top-level and member types, fields, records, methods, explicit constructors, initializer blocks, lexical imports and calls.",
            "Java type bases are declared names with generic arguments erased, not resolved inheritance edges. JPMS module directives and build-tool dependency resolution are not modeled.",
            "Java explicit imports resolve only unique declared type names; static import targets refer to declaring-type candidates, not proven members. Package wildcard and external dependencies remain unresolved.",
            "Java call targets are limited to unambiguous arity-compatible declarations on the same owner for unqualified/this calls and explicit this constructor calls. Inherited methods, receiver types, accessibility, overload type checking and runtime dispatch are not resolved.",
            "Java local/anonymous class bodies, lambdas, field/enum initializers, implicit generated methods, annotation values and method references are not modeled as callable execution.",
            "Go scope: declared packages, top-level functions/types/variables/constants, receiver methods, structs/interfaces and member declarations, lexical calls/imports.",
            "Go receiver-qualified method names describe declared receiver types; owner_id is reserved for lexical containment. Embedding/simple named interface type elements are not proof of interface implementation.",
            "Go module names use package import paths derived from the nearest ingested simple go.mod module directive, or the declared package name when unavailable. Import file targets require a unique parsed non-test file; multi-file package imports are retained without a guessed file target.",
            "Go imported function, same-package function and receiver-method targets are limited static candidates from unambiguous declarations and conservative shadowing checks. Unknown implicit import aliases or dot imports block direct-call resolution.",
            "Go build tags, GOOS/GOARCH, vendor selection, go.work, require/replace directives, compiler type checking, indirect calls, promoted methods and runtime dispatch are not modeled. No tools or dependency downloads run on analyzed Go code.",
            "Go function literals and package-level initializer bodies are not expanded. Some generic calls and type conversions are syntactically ambiguous; ambiguous expressions remain unresolved. go/defer markers describe call syntax, not execution ordering.",
            "Cross-language relationships are not resolved.",
            "Deep workflow, data lineage and deployment stages remain Python-specific; unified diagrams use these static facts.",
        ),
    )
    model.validate()
    return model

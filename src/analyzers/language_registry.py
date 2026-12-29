"""Plugin registry and project-level orchestration for static language adapters.

Step 18 registers Python only; JS/TS/Java/Go are detected and explicitly
reported as unsupported until actual parsers are registered.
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
    return registry


def build_project_model(ingestion, registry: LanguageRegistry | None = None) -> ProjectCodeModel:
    """Classify only files that ingestion supplied, dispatch to registered adapters,
    and validate the merged, JSON-safe project model. No LLM calls.
    """
    registry = default_registry() if registry is None else registry
    groups: dict[str, list[SourceUnit]] = {language: [] for language in LANGUAGES}
    seen = set()
    other = 0
    for file in ingestion.files:
        path = normalize_path(Path(file.relative_path).as_posix())
        if path in seen:
            raise ValueError(f"Duplicate ingested source path: {path}")
        seen.add(path)
        language = detect_language(path)
        if language is None:
            other += 1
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

        fragment = adapter.analyze(tuple(units))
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
            "Nested definitions, lambdas and cross-language relationships are not modeled by the current adapter.",
            "Architecture rendering still uses the existing Python-specific stages.",
        ),
    )
    model.validate()
    return model

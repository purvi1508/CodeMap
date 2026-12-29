"""Language-neutral source facts for CodeMap.

These immutable records deliberately contain no parser-native trees, absolute
paths, raw source bodies, executable objects, or provider clients. The model
represents static observations and conservative resolution candidates, never a
runtime execution trace.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import PurePosixPath

SCHEMA_VERSION = "1.0"
LANGUAGES = ("python", "javascript", "typescript", "java", "go")
EXTENSIONS = {
    ".py": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
    ".java": "java", ".go": "go",
}
FILE_STATUSES = {"parsed", "unsupported_language", "empty_source",
                 "unavailable_source", "parse_error", "not_indexed"}


def normalize_path(path: str) -> str:
    """Validate a repository-relative POSIX source path."""
    if not isinstance(path, str) or not path or "\\" in path or "\x00" in path:
        raise ValueError("Expected a relative POSIX source path")
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or p.as_posix() != path or path == ".":
        raise ValueError(f"Invalid repository-relative source path: {path!r}")
    return path


def detect_language(path: str) -> str | None:
    return EXTENSIONS.get(PurePosixPath(path).suffix.lower())


@dataclass(frozen=True)
class SourceUnit:
    """Parser input. Content is in-memory only and not exported."""
    path: str
    language: str
    content: str | None

    def __post_init__(self):
        normalize_path(self.path)
        if self.language not in LANGUAGES or detect_language(self.path) != self.language:
            raise ValueError("Source language does not match the source path")
        if self.content is not None and not isinstance(self.content, str):
            raise TypeError("Source text must be a string or None")

    @property
    def line_count(self):
        return len(self.content.splitlines()) if self.content is not None else None

    @property
    def sha256(self):
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest() if self.content is not None else None


@dataclass(frozen=True)
class SourceSpan:
    file: str
    start_line: int
    end_line: int


@dataclass(frozen=True)
class FileOutcome:
    path: str
    status: str
    diagnostic: str | None = None


@dataclass(frozen=True)
class SourceFile:
    path: str
    language: str
    status: str
    line_count: int | None
    sha256: str | None
    adapter: str | None = None
    diagnostic: str | None = None


@dataclass(frozen=True)
class ModuleFact:
    id: str
    path: str
    language: str
    name: str


@dataclass(frozen=True)
class SymbolFact:
    id: str
    module_id: str
    kind: str
    name: str
    qualified_name: str
    source: SourceSpan
    owner_id: str | None = None
    bases: tuple[str, ...] = ()
    is_async: bool = False


@dataclass(frozen=True)
class ImportFact:
    module_id: str
    specifier: str
    binding: str
    imported_name: str | None
    target_module_id: str | None
    status: str
    source: SourceSpan


@dataclass(frozen=True)
class CallFact:
    caller_id: str
    expression: str
    target_id: str | None
    status: str
    source: SourceSpan


@dataclass(frozen=True)
class LanguageFragment:
    """The return contract for each language adapter."""
    outcomes: tuple[FileOutcome, ...] = ()
    modules: tuple[ModuleFact, ...] = ()
    symbols: tuple[SymbolFact, ...] = ()
    imports: tuple[ImportFact, ...] = ()
    calls: tuple[CallFact, ...] = ()


@dataclass
class ProjectCodeModel:
    files: tuple[SourceFile, ...]
    modules: tuple[ModuleFact, ...]
    symbols: tuple[SymbolFact, ...]
    imports: tuple[ImportFact, ...]
    calls: tuple[CallFact, ...]
    adapters: dict[str, dict]
    other_ingested_files: int
    limitations: tuple[str, ...] = field(default_factory=tuple)

    @property
    def coverage(self):
        per_language = {}
        for language in LANGUAGES:
            records = [f for f in self.files if f.language == language]
            if not records:
                continue
            by_status = {name: sum(f.status == name for f in records)
                         for name in sorted(FILE_STATUSES)}
            per_language[language] = {
                "detected_files": len(records),
                "parsed_files": by_status["parsed"],
                "adapter_registered": language in self.adapters,
                "file_statuses": by_status,
            }
        return {
            "detected_code_files": len(self.files),
            "parsed_code_files": sum(f.status == "parsed" for f in self.files),
            "unsupported_code_files": sum(f.status == "unsupported_language" for f in self.files),
            "unparsed_supported_files": sum(f.status not in {"parsed", "unsupported_language"} for f in self.files),
            "other_ingested_files": self.other_ingested_files,
            "languages": per_language,
        }

    def validate(self):
        files = {f.path: f for f in self.files}
        modules = {m.id: m for m in self.modules}
        symbols = {s.id: s for s in self.symbols}
        if len(files) != len(self.files) or len(modules) != len(self.modules) or len(symbols) != len(self.symbols):
            raise ValueError("Duplicate source path, module ID or symbol ID")
        for path, f in files.items():
            normalize_path(path)
            if f.language != detect_language(path) or f.status not in FILE_STATUSES:
                raise ValueError(f"Invalid file classification: {path}")
            if f.status == "parsed" and f.line_count is None:
                raise ValueError(f"Parsed file has no source text: {path}")
            if f.status == "parsed" and f.language not in self.adapters:
                raise ValueError(f"No registered adapter for parsed file {path}")
            if f.status == "unsupported_language" and f.language in self.adapters:
                raise ValueError(f"Registered adapter reported unsupported language for {path}")
        # A module is a file-level source unit; package names need not be unique.
        if len({m.path for m in self.modules}) != len(self.modules):
            raise ValueError("More than one file-level module for a source path")
        if {m.path for m in self.modules} != {p for p, f in files.items() if f.status == "parsed"}:
            raise ValueError("Parsed files and modules do not correspond exactly")
        for m in self.modules:
            if not m.id or not m.name or files[m.path].language != m.language:
                raise ValueError(f"Invalid module: {m.id}")

        def check_span(span, expected_path):
            if span.file != expected_path or span.file not in files:
                raise ValueError("Source span is not in its declared module")
            n = files[span.file].line_count
            if (type(span.start_line) is not int or type(span.end_line) is not int or n is None
                    or not 1 <= span.start_line <= span.end_line <= n):
                raise ValueError(f"Source span out of bounds: {span}")

        for s in self.symbols:
            if not s.id or not s.kind or not s.name or not s.qualified_name or s.module_id not in modules:
                raise ValueError("Invalid symbol or missing module")
            check_span(s.source, modules[s.module_id].path)
            if s.owner_id is not None:
                owner = symbols.get(s.owner_id)
                if (owner is None or owner.id == s.id or owner.module_id != s.module_id
                        or not (owner.source.start_line <= s.source.start_line <= s.source.end_line <= owner.source.end_line)):
                    raise ValueError("Invalid symbol ownership")
                visited = {s.id}
                while owner is not None:
                    if owner.id in visited:
                        raise ValueError("Symbol ownership cycle")
                    visited.add(owner.id)
                    owner = symbols.get(owner.owner_id) if owner.owner_id else None

        for item in self.imports:
            if item.module_id not in modules or not item.binding:
                raise ValueError("Import has an unknown module or empty binding")
            check_span(item.source, modules[item.module_id].path)
            if item.target_module_id is not None and item.target_module_id not in modules:
                raise ValueError("Import points to an unknown module")
            if item.status not in {"resolved_static_candidate", "standard_library", "unresolved"}:
                raise ValueError("Invalid import resolution status")
            if (item.status == "resolved_static_candidate") != (item.target_module_id is not None):
                raise ValueError("Import resolution status contradicts target")

        for call in self.calls:
            caller = symbols.get(call.caller_id)
            if caller is None or not call.expression:
                raise ValueError("Call has an unknown caller or empty expression")
            check_span(call.source, modules[caller.module_id].path)
            if not caller.source.start_line <= call.source.start_line <= call.source.end_line <= caller.source.end_line:
                raise ValueError("Call is outside its caller's source span")
            if call.target_id is not None and call.target_id not in symbols:
                raise ValueError("Call points to an unknown symbol")
            if call.status not in {"resolved_static_candidate", "unresolved"}:
                raise ValueError("Invalid call resolution status")
            if (call.status == "resolved_static_candidate") != (call.target_id is not None):
                raise ValueError("Call resolution status contradicts target")

    def to_dict(self):
        self.validate()
        return {
            "schema_version": SCHEMA_VERSION,
            "files": [asdict(f) for f in self.files],
            "modules": [asdict(m) for m in self.modules],
            "symbols": [{**asdict(s), "bases": list(s.bases)} for s in self.symbols],
            "imports": [asdict(i) for i in self.imports],
            "calls": [asdict(c) for c in self.calls],
            "adapters": self.adapters,
            "other_ingested_files": self.other_ingested_files,
            "limitations": list(self.limitations),
            "coverage": self.coverage,
        }

    def fingerprint(self):
        raw = json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

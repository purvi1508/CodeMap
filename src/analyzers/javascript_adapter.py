"""Static JavaScript/TypeScript facts from Tree-sitter, without executing code.

The two adapters deliberately resolve only same-language, unambiguous relative
imports and a small set of direct local calls. They do not implement Node.js or
TypeScript module resolution, type checking, bundler aliases, or runtime tracing.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from importlib import metadata
from pathlib import PurePosixPath
import posixpath

from .language_models import (
    CallFact, FileOutcome, ImportFact, LanguageFragment, ModuleFact,
    SourceSpan, SourceUnit, SymbolFact, detect_language, EXTENSIONS,
)

_FUNCTIONS = {"function_declaration", "generator_function_declaration",
              "function_expression", "generator_function", "arrow_function",
              "method_definition"}
_CLASSES = {"class_declaration", "abstract_class_declaration", "class"}
_TYPE_DECLARATIONS = {"interface_declaration": "interface",
                      "type_alias_declaration": "type_alias",
                      "enum_declaration": "enum"}
_BOUNDARIES = _FUNCTIONS | _CLASSES
_NAMES = {"identifier", "type_identifier", "property_identifier",
          "private_property_identifier", "shorthand_property_identifier"}
_BINDINGS = {"identifier", "type_identifier", "shorthand_property_identifier_pattern"}
_JS_PACKAGE = "tree-sitter-javascript"
_TS_PACKAGE = "tree-sitter-typescript"


def parser_dependencies_available(language: str) -> bool:
    """Optional dependencies: Python-only users need not install grammars."""
    try:
        import tree_sitter  # noqa: F401
        if language == "javascript":
            import tree_sitter_javascript  # noqa: F401
        elif language == "typescript":
            import tree_sitter_typescript  # noqa: F401
        else:
            raise ValueError(f"Unsupported Tree-sitter language: {language}")
    except ImportError:
        return False
    return True


def _make_parser(grammar):
    from tree_sitter import Language, Parser
    if grammar == "javascript":
        import tree_sitter_javascript as js
        capsule = js.language()
    else:
        import tree_sitter_typescript as ts
        capsule = ts.language_tsx() if grammar == "tsx" else ts.language_typescript()
    return Parser(Language(capsule))


def _field(node, name):
    return node.child_by_field_name(name) if node is not None else None


def _walk(node, *, skip_types=frozenset()):
    """Iterative left-to-right traversal; do not expand nested scopes on demand."""
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        if current.type not in skip_types:
            stack.extend(reversed(current.named_children))


def _same(a, b):
    return a is not None and b is not None and a == b


@dataclass
class _Source:
    unit: SourceUnit
    data: bytes

    def text(self, node):
        return self.data[node.start_byte:node.end_byte].decode("utf-8") if node is not None else ""

    def span(self, node):
        start = node.start_point.row + 1
        end = node.end_point.row + (1 if node.end_point.column else 0)
        return SourceSpan(self.unit.path, start, max(start, end))

    def name(self, node):
        return self.text(node) if node is not None and node.type in _NAMES else None

    def expression(self, node):
        """Only structural names, not raw argument values or arbitrary code."""
        if node is None:
            return "<expression>"
        parts = []
        current = node
        # Member chains are flattened without copying computed keys or literals.
        while current is not None and current.type == "member_expression":
            prop = self.name(_field(current, "property"))
            if not prop:
                return "<member expression>"
            parts.append(prop)
            current = _field(current, "object")
        base = self.name(current)
        if current is not None and current.type in {"this", "super", "import"}:
            base = current.type
        if base:
            return ".".join([base, *reversed(parts)])
        if node.type == "subscript_expression":
            return "<computed member>"
        return "<dynamic expression>"

    def literal_specifier(self, node):
        if node is None or node.type != "string":
            return None
        raw = self.text(node)
        # Escaped specifiers require JS string decoding; do not guess.
        if len(raw) < 2 or raw[0] not in "'\"" or raw[-1] != raw[0] or "\\" in raw:
            return None
        value = raw[1:-1]
        return value if value and not any(ord(c) < 32 for c in value) else None


def _resolve_relative(path, specifier, parsed, language):
    if not specifier.startswith(("./", "../")) or "\\" in specifier:
        return None
    base = posixpath.normpath(posixpath.join(posixpath.dirname(path), specifier))
    if base in {"", ".", ".."} or base.startswith(("../", "/")):
        return None
    # Explicit extensions are exact. Extensionless paths are resolved only
    # when exactly one candidate exists. No JS -> TS substitutions yet.
    if PurePosixPath(base).suffix:
        return base if base in parsed and detect_language(base) == language else None
    extensions = [ext for ext, lang in EXTENSIONS.items() if lang == language]
    candidates = {base + ext for ext in extensions}
    candidates.update(posixpath.join(base, "index" + ext) for ext in extensions)
    matches = candidates & parsed
    return next(iter(matches)) if len(matches) == 1 else None


def _unwrap_statement(node):
    # Export / ambient wrappers are transparent only at module level.
    while node.type in {"export_statement", "ambient_declaration"}:
        child = _field(node, "declaration") or _field(node, "value")
        if child is None:
            named = [c for c in node.named_children
                     if c.type in _BOUNDARIES | set(_TYPE_DECLARATIONS) |
                     {"lexical_declaration", "variable_declaration", "function_signature"}]
            child = named[0] if len(named) == 1 else None
        if child is None:
            break
        node = child
    return node


def _import_call(source, node):
    """Recognize only literal require()/import() syntax; not proof of a loader."""
    if node is None or node.type != "call_expression":
        return None
    target = _field(node, "function")
    if target is None:
        return None
    kind = source.expression(target)
    if kind not in {"require", "import"}:
        return None
    args = _field(node, "arguments")
    named = [n for n in args.named_children if n.type != "comment"] if args else []
    if len(named) != 1:
        return None
    specifier = source.literal_specifier(named[0])
    return (kind, specifier) if specifier is not None else None


class _FileFacts:
    def __init__(self, unit, tree):
        self.source = _Source(unit, unit.content.encode("utf-8"))
        self.path = unit.path
        self.root = tree.root_node
        self.symbols = []
        self.import_specs = []
        self.calls = []
        self.named_callables = {}
        self.local_candidates = defaultdict(list)
        self.consumed_import_calls = set()

    def add_symbol(self, node, name, kind, owner=None, *, body_node=None, candidate=False):
        span = self.source.span(node)
        qualified = owner.qualified_name + "." + name if owner else name
        # Byte positions distinguish multiple declarations on one source line.
        symbol_id = f"{self.path}::{qualified}@{span.start_line}:{node.start_point.column + 1}"
        callable_node = body_node if body_node is not None else node
        async_flag = any(ch.type == "async" for ch in callable_node.children)
        fact = SymbolFact(symbol_id, self.path, kind, name, qualified, span,
                          owner.id if owner else None, is_async=async_flag)
        self.symbols.append(fact)
        if kind in {"function", "method"}:
            self.named_callables[callable_node] = fact
        if candidate:
            self.local_candidates[name].append((fact, _field(node, "name")))
        return fact

    def collect_class(self, node, name, owner=None, *, span_node=None):
        fact = self.add_symbol(span_node if span_node is not None else node, name, "class", owner)
        # Record syntactic extends expressions only; no inheritance resolution.
        bases = []
        heritage = next((c for c in node.named_children if c.type == "class_heritage"), None)
        if heritage is not None:
            for child in heritage.named_children:
                if child.type in {"extends_clause", "implements_clause"}:
                    parts = child.named_children
                else:
                    parts = [child]
                for part in parts:
                    if part.type in {"identifier", "type_identifier", "member_expression"}:
                        bases.append(self.source.expression(part))
        if bases:
            from dataclasses import replace
            updated = replace(fact, bases=tuple(bases))
            self.symbols[-1] = fact = updated
        body = _field(node, "body")
        if body is None:
            return
        for member in body.named_children:
            if member.type == "method_definition":
                name = self.source.name(_field(member, "name"))
                if name:
                    self.add_symbol(member, name, "method", fact)
            elif member.type in {"field_definition", "public_field_definition"}:
                name = self.source.name(_field(member, "property") or _field(member, "name"))
                value = _field(member, "value")
                if name and value is not None and value.type in _FUNCTIONS:
                    self.add_symbol(member, name, "method", fact, body_node=value)

    def collect_symbols(self):
        for statement in self.root.named_children:
            node = _unwrap_statement(statement)
            name = self.source.name(_field(node, "name"))
            if node.type in _FUNCTIONS:
                if name or statement.type == "export_statement":
                    self.add_symbol(node, name or "<default>", "function",
                                    candidate=bool(name and node.type in {"function_declaration", "generator_function_declaration"}))
            elif node.type in _CLASSES:
                if name or statement.type == "export_statement":
                    self.collect_class(node, name or "<default>")
            elif node.type in _TYPE_DECLARATIONS and name:
                self.add_symbol(node, name, _TYPE_DECLARATIONS[node.type])
            elif node.type in {"lexical_declaration", "variable_declaration"}:
                for decl in node.named_children:
                    if decl.type != "variable_declarator":
                        continue
                    binding = self.source.name(_field(decl, "name"))
                    value = _field(decl, "value")
                    if binding and value is not None:
                        if value.type in _FUNCTIONS:
                            self.add_symbol(decl, binding, "function", body_node=value)
                        elif value.type in _CLASSES:
                            self.collect_class(value, binding, span_node=decl)

    def add_import(self, specifier, binding, imported, node):
        if specifier is not None:
            self.import_specs.append((specifier, binding, imported, self.source.span(node)))

    def collect_imports(self):
        for statement in self.root.named_children:
            if statement.type in {"import_statement", "export_statement"}:
                specifier = self.source.literal_specifier(_field(statement, "source"))
                if specifier is None:
                    # TypeScript: import fs = require("fs")
                    require_clause = next((n for n in statement.named_children
                                           if n.type == "import_require_clause"), None)
                    if require_clause is not None:
                        specifier = self.source.literal_specifier(_field(require_clause, "source"))
                        binding = next((self.source.name(n) for n in require_clause.named_children
                                        if n.type == "identifier"), None)
                        if binding:
                            self.add_import(specifier, binding, None, statement)
                    continue
                if statement.type == "export_statement":
                    self.add_import(specifier, "<re-export>", None, statement)
                    continue
                clause = next((n for n in statement.named_children if n.type == "import_clause"), None)
                before = len(self.import_specs)
                if clause:
                    for child in clause.named_children:
                        if child.type == "identifier":
                            self.add_import(specifier, self.source.text(child), "default", statement)
                        elif child.type == "namespace_import":
                            names = [n for n in child.named_children if n.type == "identifier"]
                            if names:
                                self.add_import(specifier, self.source.text(names[-1]), "*", statement)
                        elif child.type == "named_imports":
                            for item in child.named_children:
                                if item.type != "import_specifier":
                                    continue
                                imported = self.source.name(_field(item, "name"))
                                alias = self.source.name(_field(item, "alias")) or imported
                                if alias:
                                    self.add_import(specifier, alias, imported, item)
                if len(self.import_specs) == before:
                    self.add_import(specifier, "<side-effect>", None, statement)
            node = _unwrap_statement(statement)
            if node.type in {"lexical_declaration", "variable_declaration"}:
                for decl in node.named_children:
                    if decl.type != "variable_declarator":
                        continue
                    value = _field(decl, "value")
                    loaded = _import_call(self.source, value)
                    if not loaded:
                        continue
                    kind, specifier = loaded
                    binding = self.source.name(_field(decl, "name")) or "<destructured>"
                    self.add_import(specifier, binding, None, decl)
                    self.consumed_import_calls.add(value)
        # Dynamic imports and require calls are retained as lexical dependency
        # candidates even inside functions. Binding/scope are not inferred.
        for node in _walk(self.root):
            if node.type != "call_expression" or node in self.consumed_import_calls:
                continue
            loaded = _import_call(self.source, node)
            if loaded:
                kind, specifier = loaded
                self.add_import(specifier, f"<{kind}>", None, node)

    def safe_local_targets(self):
        # A deliberately conservative heuristic: resolve direct local function
        # declarations only if the identifier never occurs outside its single
        # declaration and direct call sites. This avoids many shadowing and
        # reassignment mistakes (including destructured bindings).
        names = {name: rows[0] for name, rows in self.local_candidates.items() if len(rows) == 1}
        blocked = set()
        for node in _walk(self.root):
            if node.type == "with_statement":
                return {}
            if node.type not in _BINDINGS:
                continue
            name = self.source.text(node)
            parent = node.parent
            direct_call = parent is not None and parent.type == "call_expression" and _same(_field(parent, "function"), node)
            if name == "eval" and direct_call:
                return {}
            if name in names and not _same(names[name][1], node) and not direct_call:
                blocked.add(name)
        return {name: fact.id for name, (fact, _) in names.items() if name not in blocked}

    def collect_calls(self):
        targets = self.safe_local_targets()
        # Assign calls to the nearest modeled callable. Nested anonymous
        # callbacks and nested unmodeled definitions are deliberately excluded.
        # A top-level module symbol is created only if there are such calls.
        module_calls = []
        stack = [(self.root, None, False)]
        while stack:
            node, owner, excluded = stack.pop()
            if node in self.named_callables:
                owner = self.named_callables[node]
                excluded = False
            elif node.type in _BOUNDARIES:
                owner = None
                excluded = True
            if not excluded and node.type in {"call_expression", "new_expression"}:
                target_node = _field(node, "function") if node.type == "call_expression" else _field(node, "constructor")
                expr = self.source.expression(target_node)
                target_id = (targets.get(expr) if node.type == "call_expression" and
                             target_node is not None and target_node.type == "identifier" else None)
                if node.type == "new_expression":
                    expr = "new " + expr
                record = (expr, target_id, self.source.span(node))
                if owner:
                    self.calls.append(CallFact(owner.id, expr, target_id,
                                               "resolved_static_candidate" if target_id else "unresolved", record[2]))
                else:
                    module_calls.append(record)
            stack.extend((child, owner, excluded) for child in reversed(node.named_children))
        if module_calls:
            # Root can include a trailing newline; the span helper handles it.
            span = SourceSpan(self.path, 1, self.source.unit.line_count)
            module_symbol = SymbolFact(f"{self.path}::<module>@1:0", self.path, "module_scope",
                                       "<module>", "<module>", span)
            self.symbols.append(module_symbol)
            for expression, target, call_span in module_calls:
                self.calls.append(CallFact(module_symbol.id, expression, target,
                                           "resolved_static_candidate" if target else "unresolved", call_span))


class _TreeSitterAdapter:
    capabilities = ("file_modules", "top_level_functions", "named_arrow_functions",
                    "top_level_classes", "direct_class_methods", "lexical_calls",
                    "module_scope_calls", "esm_bindings", "literal_loader_candidates",
                    "same_language_relative_import_candidates", "limited_local_call_candidates")
    def __init__(self):
        # Exact grammar/runtime versions participate in checkpoint fingerprints.
        self.version = ("1.0;tree-sitter=" + metadata.version("tree-sitter") +
                        ";grammar=" + metadata.version(self.package))
        self._parsers = {}

    def grammar(self, path):
        return ("tsx" if PurePosixPath(path).suffix.lower() == ".tsx" else "typescript"
                ) if self.language == "typescript" else "javascript"

    def analyze(self, units: tuple[SourceUnit, ...]) -> LanguageFragment:
        outcomes, modules, pending_imports, calls, symbols = [], [], [], [], []
        for unit in units:
            if unit.content is None:
                outcomes.append(FileOutcome(unit.path, "unavailable_source", "No ingested source text"))
                continue
            if not unit.content.strip():
                outcomes.append(FileOutcome(unit.path, "empty_source", "Empty or whitespace-only file"))
                continue
            if unit.language != self.language:
                raise ValueError("Adapter received a source of another language")
            # SourceUnit.splitlines() and Tree-sitter rows differ for unusual
            # separators. Reject those files rather than falsify source spans.
            if any(ch in unit.content for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029") or "\r" in unit.content.replace("\r\n", ""):
                outcomes.append(FileOutcome(unit.path, "not_indexed", "Unsupported source line separators"))
                continue
            grammar = self.grammar(unit.path)
            if grammar not in self._parsers:
                self._parsers[grammar] = _make_parser(grammar)
            tree = self._parsers[grammar].parse(unit.content.encode("utf-8"))
            if tree.root_node.has_error:
                bad = next((n for n in _walk(tree.root_node) if n.is_error or n.is_missing), tree.root_node)
                outcomes.append(FileOutcome(unit.path, "parse_error",
                                            f"Tree-sitter syntax error near line {bad.start_point.row + 1}"))
                continue
            facts = _FileFacts(unit, tree)
            facts.collect_symbols()
            facts.collect_imports()
            facts.collect_calls()
            pending_imports.extend((unit.path, *row) for row in facts.import_specs)
            symbols.extend(facts.symbols)
            calls.extend(facts.calls)
            # Release parser-native nodes before processing the next file.
            del facts, tree
            modules.append(ModuleFact(unit.path, unit.path, self.language, PurePosixPath(unit.path).stem))
            outcomes.append(FileOutcome(unit.path, "parsed"))
        parsed = {m.path for m in modules}
        imports = []
        for path, specifier, binding, imported, span in pending_imports:
            target = _resolve_relative(path, specifier, parsed, self.language)
            imports.append(ImportFact(path, specifier, binding, imported, target,
                                      "resolved_static_candidate" if target else "unresolved", span))
        return LanguageFragment(tuple(outcomes), tuple(modules), tuple(symbols),
                                tuple(imports), tuple(calls))


class JavaScriptAdapter(_TreeSitterAdapter):
    language = "javascript"
    name = "tree-sitter-javascript"
    package = _JS_PACKAGE


class TypeScriptAdapter(_TreeSitterAdapter):
    language = "typescript"
    name = "tree-sitter-typescript"
    package = _TS_PACKAGE
    capabilities = _TreeSitterAdapter.capabilities + ("interfaces", "type_aliases", "enums", "tsx")

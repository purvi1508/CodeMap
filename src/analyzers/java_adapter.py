"""Java static source inventory backed by the optional Tree-sitter grammar.

Files are parsed as text; this adapter never runs Java, Maven or Gradle.
Qualified names and line references come from the source. Imports and
same-owner calls are conservative candidates, not compiler resolution.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from importlib import metadata
from pathlib import PurePosixPath

from .language_models import (
    CallFact, FileOutcome, ImportFact, LanguageFragment, ModuleFact,
    SourceSpan, SourceUnit, SymbolFact,
)

_TYPE_KINDS = {
    "class_declaration": "class",
    "interface_declaration": "interface",
    "enum_declaration": "enum",
    "record_declaration": "record",
    "annotation_type_declaration": "annotation_type",
}
_CALLABLE_KINDS = {
    "method_declaration": "method",
    "constructor_declaration": "constructor",
    "compact_constructor_declaration": "constructor",
    "annotation_type_element_declaration": "annotation_element",
}
_SKIP_CALL_DESCENT = set(_TYPE_KINDS) | {
    "lambda_expression", "class_body", "enum_body", "interface_body",
    "annotation_type_body",
}
_IDENTIFIER_NODES = {"identifier", "type_identifier", "this", "super"}
_QNAME_NODES = {"scoped_identifier", "scoped_type_identifier", "generic_type", "annotated_type"}
_COMMENT_NODES = {"line_comment", "block_comment", "comment"}


def java_dependencies_available() -> bool:
    """The Python-only workflow remains available without Java's wheels."""
    try:
        import tree_sitter  # noqa: F401
        import tree_sitter_java  # noqa: F401
    except ImportError:
        return False
    return True


def _make_parser():
    from tree_sitter import Language, Parser
    import tree_sitter_java
    return Parser(Language(tree_sitter_java.language()))


def _field(node, name):
    return node.child_by_field_name(name) if node is not None else None


def _walk(node, skip=frozenset()):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        if current.type not in skip:
            stack.extend(reversed(current.children))


@dataclass
class _Source:
    unit: SourceUnit
    data: bytes

    def text(self, node):
        return self.data[node.start_byte:node.end_byte].decode("utf-8") if node is not None else ""

    def span(self, node):
        start = node.start_point.row + 1
        end = node.end_point.row + int(bool(node.end_point.column))
        return SourceSpan(self.unit.path, start, max(start, end))

    def name(self, node):
        return self.text(node) if node is not None and node.type in _IDENTIFIER_NODES else None

    def type_name(self, node):
        """Qualified type spelling, excluding comments, annotations and generic arguments."""
        if node is None:
            return None
        stack = [node]
        parts = []
        while stack:
            current = stack.pop()
            if current.type in _IDENTIFIER_NODES:
                parts.append(self.text(current))
            elif current.type in _QNAME_NODES:
                stack.extend(reversed([c for c in current.named_children
                                       if c.type in _QNAME_NODES | _IDENTIFIER_NODES]))
        return ".".join(parts) or None

    def receiver(self, node):
        """Render receiver paths without copying expressions, arguments or literals."""
        if node is None:
            return None
        fields = []
        while node is not None and node.type == "field_access":
            name = self.name(_field(node, "field"))
            if not name:
                return "<dynamic receiver>"
            fields.append(name)
            node = _field(node, "object")
        base = self.name(node)
        if base:
            return ".".join([base, *reversed(fields)])
        return "<dynamic receiver>"


@dataclass(frozen=True)
class _Callable:
    symbol: SymbolFact
    arity: int
    variadic: bool
    body: object | None

    def accepts(self, count):
        return count >= self.arity - 1 if self.variadic else count == self.arity


def _parameter_shape(parameters):
    if parameters is None:
        return 0, False
    items = [c for c in parameters.named_children
             if c.type in {"formal_parameter", "spread_parameter"}]
    return len(items), bool(items and items[-1].type == "spread_parameter")


def _argument_count(node):
    args = _field(node, "arguments")
    return (sum(c.type not in _COMMENT_NODES for c in args.named_children)
            if args is not None else None)


def _member_nodes(body):
    """Flatten enum member wrappers without traversing method/local bodies."""
    if body is None:
        return
    for child in body.named_children:
        if child.type == "enum_body_declarations":
            yield from child.named_children
        else:
            yield child


class _FileFacts:
    def __init__(self, unit, tree):
        self.source = _Source(unit, unit.content.encode("utf-8"))
        self.root = tree.root_node
        self.path = unit.path
        self.package = self._package()
        stem = PurePosixPath(unit.path).stem
        self.module_name = ".".join(p for p in (self.package, stem) if p)
        self.symbols = []
        self.type_index = []
        self.import_specs = []
        self.calls = []

    def _package(self):
        node = next((c for c in self.root.named_children if c.type == "package_declaration"), None)
        if node is None:
            return ""
        for child in node.named_children:
            if child.type in {"identifier", "scoped_identifier"}:
                return self.source.type_name(child) or ""
        return ""

    def _symbol(self, node, kind, name, owner=None, bases=()):
        prefix = owner.qualified_name if owner else self.package
        qualified = ".".join(p for p in (prefix, name) if p)
        span = self.source.span(node)
        symbol_id = f"{self.path}::{qualified}@{span.start_line}:{node.start_point.column + 1}"
        fact = SymbolFact(symbol_id, self.path, kind, name, qualified, span,
                          owner.id if owner else None, tuple(bases))
        self.symbols.append(fact)
        return fact

    def _bases(self, node):
        # Retain declared type names, erasing generic arguments. These are
        # syntactic bases, not resolved inheritance edges or permits lists.
        result = []
        for child in node.named_children:
            if child.type not in {"superclass", "super_interfaces", "extends_interfaces"}:
                continue
            for part in child.named_children:
                for type_node in (part.named_children if part.type == "type_list" else [part]):
                    name = self.source.type_name(type_node)
                    if name:
                        result.append(name)
        return tuple(dict.fromkeys(result))

    def _collect_type(self, node, parent):
        name = self.source.name(_field(node, "name"))
        if not name:
            return []
        owner = self._symbol(node, _TYPE_KINDS[node.type], name, parent, self._bases(node))
        self.type_index.append((owner.qualified_name, self.path))

        record_parameters = _field(node, "parameters") if node.type == "record_declaration" else None
        if record_parameters is not None:
            for param in record_parameters.named_children:
                name_node = _field(param, "name")
                if param.type == "spread_parameter":
                    decl = next((c for c in param.named_children if c.type == "variable_declarator"), None)
                    name_node = _field(decl, "name")
                name = self.source.name(name_node)
                if name:
                    self._symbol(param, "record_component", name, owner)

        nested = []
        callables = []
        for member in _member_nodes(_field(node, "body")):
            kind = _CALLABLE_KINDS.get(member.type)
            if member.type in _TYPE_KINDS:
                nested.append((member, owner))
            elif kind:
                name = self.source.name(_field(member, "name"))
                if not name:
                    continue
                fact = self._symbol(member, kind, name, owner)
                params = (record_parameters if member.type == "compact_constructor_declaration"
                          else _field(member, "parameters"))
                arity, variadic = _parameter_shape(params)
                callables.append(_Callable(fact, arity, variadic, _field(member, "body")))
            elif member.type in {"field_declaration", "constant_declaration"}:
                for decl in member.children_by_field_name("declarator"):
                    name = self.source.name(_field(decl, "name"))
                    if name:
                        self._symbol(decl, "field", name, owner)
            elif member.type == "enum_constant":
                name = self.source.name(_field(member, "name"))
                if name:
                    self._symbol(member, "enum_constant", name, owner)
            elif member.type in {"block", "static_initializer"}:
                static = member.type == "static_initializer"
                fact = self._symbol(member, "initializer",
                                    "<static_init>" if static else "<instance_init>", owner)
                body = (next((c for c in member.named_children if c.type == "block"), None)
                        if static else member)
                callables.append(_Callable(fact, 0, False, body))

        methods = defaultdict(list)
        constructors = []
        for callable in callables:
            if callable.symbol.kind == "method":
                methods[callable.symbol.name].append(callable)
            elif callable.symbol.kind == "constructor":
                constructors.append(callable)
        for callable in callables:
            if callable.body is not None:
                self._collect_calls(callable, methods, constructors)
        return nested

    def _unique_target(self, candidates, count, *, exclude=None):
        if count is None:
            return None
        matches = [c.symbol.id for c in candidates if c.accepts(count)]
        # Never prefer a fixed-arity overload over a variadic overload without
        # type information. Recursive this(...) is not a valid constructor target.
        return matches[0] if len(matches) == 1 and matches[0] != exclude else None

    def _collect_calls(self, caller, methods, constructors):
        for node in _walk(caller.body, _SKIP_CALL_DESCENT):
            target = None
            if node.type == "method_invocation":
                name = self.source.name(_field(node, "name"))
                if not name:
                    continue
                receiver_node = _field(node, "object")
                receiver = self.source.receiver(receiver_node)
                # Tree-sitter represents Type.super.foo() with object=Type
                # plus a separate super child.
                qualified_super = receiver_node is not None and receiver_node.type != "super" and any(
                    c.type == "super" for c in node.children)
                if qualified_super:
                    receiver = f"{receiver}.super"
                expression = f"{receiver}.{name}" if receiver else name
                # The only resolved method calls are unqualified or literal
                # this calls in this declaring type, with a unique arity match.
                # Do not resolve super, Outer.this, class/member receivers or
                # calls to methods imported from another type.
                if not qualified_super and (receiver_node is None or receiver_node.type == "this"):
                    target = self._unique_target(methods.get(name, ()), _argument_count(node))
            elif node.type == "object_creation_expression":
                expression = "new " + (self.source.type_name(_field(node, "type")) or "<type>")
            elif node.type == "explicit_constructor_invocation":
                name = self.source.name(_field(node, "constructor"))
                if name not in {"this", "super"}:
                    continue
                # Qualified superclass constructor invocations have an object.
                receiver = self.source.receiver(_field(node, "object"))
                expression = f"{receiver}.{name}()" if receiver else f"{name}()"
                if name == "this" and not receiver:
                    target = self._unique_target(constructors, _argument_count(node),
                                                 exclude=caller.symbol.id)
            else:
                continue
            self.calls.append(CallFact(caller.symbol.id, expression, target,
                                       "resolved_static_candidate" if target else "unresolved",
                                       self.source.span(node)))

    def collect(self):
        for node in self.root.named_children:
            if node.type == "import_declaration":
                name_node = next((c for c in node.named_children
                                  if c.type in {"identifier", "scoped_identifier"}), None)
                name = self.source.type_name(name_node)
                if not name:
                    continue
                static = any(c.type == "static" for c in node.children)
                wildcard = any(c.type == "asterisk" for c in node.named_children)
                self.import_specs.append((name, static, wildcard, self.source.span(node)))
            elif node.type == "module_declaration":
                name = self.source.type_name(_field(node, "name"))
                if name:
                    self.module_name = name
                    self._symbol(node, "java_module", name)
        # Named member types are supported; method-local/anonymous types are
        # deliberately excluded so their calls cannot leak to outer methods.
        pending = [(node, None) for node in reversed(self.root.named_children)
                   if node.type in _TYPE_KINDS]
        while pending:
            node, owner = pending.pop()
            pending.extend(reversed(self._collect_type(node, owner)))


class JavaAdapter:
    language = "java"
    name = "tree-sitter-java"
    capabilities = (
        "file_modules", "declared_packages", "jpms_module_names",
        "top_level_and_member_types", "classes", "interfaces", "enums",
        "records", "annotation_types", "declared_bases", "fields",
        "record_components", "enum_constants", "methods", "constructors",
        "initializer_blocks", "explicit_imports", "static_import_candidates",
        "lexical_calls", "limited_same_owner_call_candidates",
    )

    def __init__(self):
        self.version = ("1.0;tree-sitter=" + metadata.version("tree-sitter") +
                        ";grammar=" + metadata.version("tree-sitter-java"))
        self._parser = None

    def analyze(self, units: tuple[SourceUnit, ...]) -> LanguageFragment:
        outcomes, modules, symbols, calls, pending_imports = [], [], [], [], []
        type_index = defaultdict(list)
        for unit in units:
            if unit.language != self.language:
                raise ValueError("Java adapter received a source of another language")
            if unit.content is None:
                outcomes.append(FileOutcome(unit.path, "unavailable_source", "No ingested source text"))
                continue
            if not unit.content.strip():
                outcomes.append(FileOutcome(unit.path, "empty_source", "Empty or whitespace-only file"))
                continue
            # Tree-sitter columns/rows describe bytes and LF; splitlines also
            # recognizes other separators. Reject inconsistent line mapping.
            if (any(ch in unit.content for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029")
                    or "\r" in unit.content.replace("\r\n", "")):
                outcomes.append(FileOutcome(unit.path, "not_indexed", "Unsupported source line separators"))
                continue
            if self._parser is None:
                self._parser = _make_parser()
            tree = self._parser.parse(unit.content.encode("utf-8"))
            if tree.root_node.has_error:
                problem = next((n for n in _walk(tree.root_node) if n.is_error or n.is_missing), tree.root_node)
                outcomes.append(FileOutcome(unit.path, "parse_error",
                                            f"Tree-sitter syntax error near line {problem.start_point.row + 1}"))
                continue
            facts = _FileFacts(unit, tree)
            facts.collect()
            modules.append(ModuleFact(unit.path, unit.path, self.language, facts.module_name))
            symbols.extend(facts.symbols)
            calls.extend(facts.calls)
            for qualified, path in facts.type_index:
                type_index[qualified].append(path)
            pending_imports.extend((unit.path, *row) for row in facts.import_specs)
            outcomes.append(FileOutcome(unit.path, "parsed"))
            del facts, tree

        imports = []
        for path, name, static, wildcard, span in pending_imports:
            # Explicit regular import: the exact declared type (possibly nested).
            # Static import: a dependency on the declared owning type, not proof
            # that its member exists or is accessible. Package wildcard imports
            # have no unique file-level target.
            owner = (name if wildcard or not static else name.rpartition(".")[0])
            candidates = type_index.get(owner, ()) if static or not wildcard else ()
            target = candidates[0] if len(candidates) == 1 else None
            specifier = ("static " if static else "") + name + (".*" if wildcard else "")
            binding = "*" if wildcard else name.rsplit(".", 1)[-1]
            imports.append(ImportFact(path, specifier, binding, binding, target,
                                      "resolved_static_candidate" if target else "unresolved", span))
        return LanguageFragment(tuple(outcomes), tuple(modules), tuple(symbols),
                                tuple(imports), tuple(calls))

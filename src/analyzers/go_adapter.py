"""Static Go inventory backed by Tree-sitter; never runs Go or downloads modules.

The model is file-based. go.mod provides a package-path candidate, and
receiver-qualified names preserve method ownership without inventing lexical
containment between methods and type declarations in different source spans.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from importlib import metadata
from pathlib import PurePosixPath
import re

from .language_models import (
    CallFact, FileOutcome, ImportFact, LanguageFragment, ModuleFact,
    SourceSpan, SourceUnit, SymbolFact,
)

_IDENTIFIERS = {"identifier", "type_identifier", "field_identifier", "package_identifier",
                "blank_identifier", "dot"}
_COMMENT = {"comment", "line_comment", "block_comment"}
_SKIP_BODY = {"func_literal", "type_declaration"}


def go_dependencies_available() -> bool:
    try:
        import tree_sitter  # noqa: F401
        import tree_sitter_go  # noqa: F401
    except ImportError:
        return False
    return True


def _make_parser():
    from tree_sitter import Language, Parser
    import tree_sitter_go
    return Parser(Language(tree_sitter_go.language()))


def _field(node, name):
    return node.child_by_field_name(name) if node is not None else None


def _walk(node, *, skip=frozenset(), named=True):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        if current.type not in skip:
            stack.extend(reversed(current.named_children if named else current.children))


def _same(a, b):
    return a is not None and b is not None and a == b


def _plain_path(value):
    """A conservative subset of Go module/import path syntax."""
    if not re.fullmatch(r"[A-Za-z0-9._~/-]+", value):
        return False
    return all(part and part not in {".", ".."} and not part.startswith(".")
               and not part.endswith(".") for part in value.split("/"))


def _declared_module(text):
    """Extract one simple or block module directive from ingested text only."""
    if text is None:
        return None
    lines = [line.split("//", 1)[0].strip() for line in text.lstrip("\ufeff").splitlines()]
    lines = [line for line in lines if line]
    directives = [i for i, line in enumerate(lines) if re.match(r"^module(?:\s|$)", line)]
    if len(directives) != 1:
        return None
    i = directives[0]
    value = lines[i][len("module"):].strip()
    if value == "(":
        if i + 2 >= len(lines) or lines[i + 2] != ")":
            return None
        value = lines[i + 1]
    if len(value) >= 2 and value[0] in ('"', '`') and value[-1] == value[0]:
        value = value[1:-1]
    return value if _plain_path(value) else None


def _module_path(path, manifests):
    directory = PurePosixPath(path).parent
    for root in (directory, *directory.parents):
        if root.as_posix() not in manifests:
            continue
        # Stop at the nearest manifest even if malformed; do not incorrectly
        # inherit a parent module across the nested module boundary.
        module = manifests[root.as_posix()]
        if not module:
            return None
        relative = directory.relative_to(root)
        parts = relative.parts
        if any(p in {"vendor", "testdata"} or p.startswith((".", "_")) for p in parts):
            return None
        return "/".join((module, *parts)) if parts else module
    return None


@dataclass
class _Source:
    unit: SourceUnit
    data: bytes

    def text(self, node):
        return self.data[node.start_byte:node.end_byte].decode("utf-8") if node is not None else ""

    def name(self, node):
        return self.text(node) if node is not None and node.type in _IDENTIFIERS else None

    def span(self, node):
        start = node.start_point.row + 1
        end = node.end_point.row + int(bool(node.end_point.column))
        return SourceSpan(self.unit.path, start, max(start, end))

    def type_name(self, node):
        """Only structural named types; unwrap pointer and generic arguments."""
        while node is not None and node.type in {"pointer_type", "generic_type"}:
            node = (_field(node, "type") or next((x for x in node.named_children
                    if x.type not in _COMMENT and x.type != "type_arguments"), None))
        if node is None:
            return None
        if node.type == "qualified_type":
            package = self.name(_field(node, "package"))
            name = self.name(_field(node, "name"))
            return f"{package}.{name}" if package and name else None
        return self.name(node) if node.type in {"type_identifier", "identifier"} else None

    def import_path(self, node):
        if node is None or node.type not in {"interpreted_string_literal", "raw_string_literal"}:
            return None
        raw = self.text(node)
        if len(raw) < 2 or raw[0] not in ('"', '`') or raw[-1] != raw[0]:
            return None
        value = raw[1:-1]
        # No escape decoding or relative GOPATH guesses.
        return value if _plain_path(value) else None

    def expression(self, node):
        """Render identifier paths and dynamic placeholders, not raw literals."""
        parts = []
        while node is not None and node.type == "selector_expression":
            name = self.name(_field(node, "field"))
            if not name:
                return "<dynamic callable>"
            parts.append(name)
            node = _field(node, "operand")
        base = self.name(node)
        if not base:
            if node is not None and node.type == "index_expression":
                base = "<indexed callable>"
            elif node is not None and node.type == "func_literal":
                base = "<anonymous callable>"
            else:
                base = "<dynamic receiver>" if parts else "<dynamic callable>"
        return ".".join([base, *reversed(parts)])


@dataclass(frozen=True)
class _Invocation:
    expression: str
    source: SourceSpan
    direct: str | None = None
    receiver: str | None = None
    member: str | None = None


@dataclass(frozen=True)
class _Callable:
    symbol: SymbolFact
    receiver_type: str | None
    receiver_name: str | None
    signature_names: frozenset[str]
    body_blocked_names: frozenset[str]
    calls: tuple[_Invocation, ...]


@dataclass
class _File:
    path: str
    package: str
    package_path: str | None
    symbols: list[SymbolFact]
    top_level_names: list[tuple[str, str]]
    callables: list[_Callable]
    imports: list[tuple[str, str | None, SourceSpan]]

    @property
    def key(self):
        return PurePosixPath(self.path).parent.as_posix(), self.package

    @property
    def is_test(self):
        return self.path.endswith("_test.go")


class _FileParser:
    def __init__(self, unit, tree, package_path):
        self.source = _Source(unit, unit.content.encode("utf-8"))
        self.path = unit.path
        self.root = tree.root_node
        packages = [c for c in self.root.named_children if c.type == "package_clause"]
        names = ([self.source.name(c) for c in packages[0].named_children
                  if c.type == "package_identifier"] if len(packages) == 1 else [])
        self.package = names[0] if len(names) == 1 and names[0] not in {"_", None} else None
        self.file = _File(unit.path, self.package or "", package_path, [], [], [], [])

    def symbol(self, node, kind, name, *, owner=None, qualified=None, bases=(), top_level=False):
        span = self.source.span(node)
        qualified = qualified or (owner.qualified_name + "." + name if owner else self.package + "." + name)
        identifier = f"{self.path}::{qualified}@{span.start_line}:{node.start_point.column + 1}"
        fact = SymbolFact(identifier, self.path, kind, name, qualified, span,
                          owner.id if owner else None, tuple(bases))
        self.file.symbols.append(fact)
        if top_level and name != "_":
            self.file.top_level_names.append((name, kind))
        return fact

    def _members(self, node, kind):
        if kind == "struct":
            listing = next((c for c in node.named_children if c.type == "field_declaration_list"), None)
            return [c for c in listing.named_children if c.type == "field_declaration"] if listing else []
        return [c for c in node.named_children if c.type in {"method_elem", "type_elem"}]

    def _embedded(self, members, kind):
        # Embedding is source syntax, not an implements/inheritance inference.
        result = []
        for member in members:
            if kind == "struct" and not member.children_by_field_name("name"):
                name = self.source.type_name(_field(member, "type"))
            elif kind == "interface" and member.type == "type_elem":
                children = [c for c in member.named_children if c.type not in _COMMENT]
                name = self.source.type_name(children[0]) if len(children) == 1 else None
            else:
                name = None
            if name:
                result.append(name)
        return tuple(dict.fromkeys(result))

    def collect_type(self, node):
        name = self.source.name(_field(node, "name"))
        underlying = _field(node, "type")
        if not name or name == "_" or underlying is None:
            return
        kind = ("type_alias" if node.type == "type_alias" else
                "struct" if underlying.type == "struct_type" else
                "interface" if underlying.type == "interface_type" else "type")
        members = self._members(underlying, kind) if kind in {"struct", "interface"} else []
        fact = self.symbol(node, kind, name, bases=self._embedded(members, kind), top_level=True)
        for member in members:
            if kind == "struct":
                names = member.children_by_field_name("name")
                if names:
                    for item in names:
                        field_name = self.source.name(item)
                        if field_name and field_name != "_":
                            self.symbol(item, "field", field_name, owner=fact)
                else:
                    embedded = self.source.type_name(_field(member, "type"))
                    if embedded:
                        self.symbol(member, "embedded_field", embedded.rsplit(".", 1)[-1], owner=fact)
            elif member.type == "method_elem":
                method_name = self.source.name(_field(member, "name"))
                if method_name:
                    self.symbol(member, "interface_method", method_name, owner=fact)

    def _receiver(self, node):
        params = _field(node, "receiver")
        if params is None:
            return None, None
        items = [c for c in params.named_children if c.type == "parameter_declaration"]
        if len(items) != 1:
            return None, None
        receiver_type = self.source.type_name(_field(items[0], "type"))
        receiver_name = self.source.name(_field(items[0], "name"))
        return receiver_type, receiver_name

    def _signature_names(self, node):
        result = set()
        for field in ("parameters", "result", "type_parameters"):
            item = _field(node, field)
            if item is None:
                continue
            for n in _walk(item):
                if n.type in {"parameter_declaration", "variadic_parameter_declaration",
                              "type_parameter_declaration"}:
                    for name in n.children_by_field_name("name"):
                        value = self.source.name(name)
                        if value:
                            result.add(value)
        # A generic receiver declares type parameter names too; conservative:
        # block all identifiers in its type arguments from direct resolution.
        receiver = _field(node, "receiver")
        if receiver is not None:
            for n in _walk(receiver):
                if n.type == "type_arguments":
                    result.update(self.source.name(x) for x in _walk(n)
                                  if x.type in {"identifier", "type_identifier"})
        return frozenset(result)

    def _body(self, node):
        body = _field(node, "body")
        if body is None:
            return frozenset(), ()
        blocked = set()
        calls = []
        for current in _walk(body, skip=_SKIP_BODY):
            if current.type in {"identifier", "type_identifier"}:
                # Any non-call/non-selector-base use is conservative evidence
                # against resolution (declarations, assignments, bare values).
                parent = current.parent
                callee = parent is not None and parent.type == "call_expression" and _same(_field(parent, "function"), current)
                base = parent is not None and parent.type == "selector_expression" and _same(_field(parent, "operand"), current)
                if not (callee or base):
                    blocked.add(self.source.text(current))
            if current.type == "type_declaration":
                # Local named types are scope bindings even though their bodies
                # are not traversed. An identifier can also be a conversion.
                for sub in _walk(current):
                    if sub.type in {"type_spec", "type_alias"}:
                        name = self.source.name(_field(sub, "name"))
                        if name:
                            blocked.add(name)
                continue
            if current.type == "type_conversion_expression":
                # Single-type-argument generic calls may be parsed as a type
                # conversion. Preserve ambiguity rather than infer a target.
                conversion_type = _field(current, "type")
                if conversion_type is not None and conversion_type.type == "generic_type":
                    name = self.source.type_name(conversion_type) or "<type>"
                    calls.append(_Invocation("generic/conversion " + name, self.source.span(current)))
                continue
            if current.type != "call_expression":
                continue
            target = _field(current, "function")
            expression = self.source.expression(target)
            direct = self.source.name(target) if target is not None and target.type == "identifier" else None
            receiver, member = None, None
            if target is not None and target.type == "selector_expression":
                operand = _field(target, "operand")
                if operand is not None and operand.type == "identifier":
                    receiver = self.source.name(operand)
                    member = self.source.name(_field(target, "field"))
            parent = current.parent
            if parent is not None and parent.type in {"go_statement", "defer_statement"}:
                expression = ("go " if parent.type == "go_statement" else "defer ") + expression
            calls.append(_Invocation(expression, self.source.span(current), direct, receiver, member))
        return frozenset(blocked), tuple(calls)

    def collect_callable(self, node):
        name = self.source.name(_field(node, "name"))
        if not name or name == "_":
            return
        receiver_type, receiver_name = self._receiver(node)
        if node.type == "method_declaration":
            if not receiver_type:
                return
            kind = "method"
            # A Go method is not nested inside its receiver type; owner_id
            # would violate the neutral schema's lexical containment invariant.
            qualified = f"{self.package}.{receiver_type}.{name}"
        else:
            kind = "function"
            qualified = f"{self.package}.{name}"
        symbol = self.symbol(node, kind, name, qualified=qualified, top_level=kind == "function")
        signature = self._signature_names(node)
        blocked, calls = self._body(node)
        self.file.callables.append(_Callable(symbol, receiver_type, receiver_name,
                                             signature, blocked, calls))

    def collect(self):
        for node in self.root.named_children:
            if node.type == "import_declaration":
                for item in _walk(node):
                    if item.type != "import_spec":
                        continue
                    path = self.source.import_path(_field(item, "path"))
                    alias = self.source.name(_field(item, "name"))
                    self.file.imports.append((path or "<unsupported import literal>", alias,
                                              self.source.span(item)))
            elif node.type in {"function_declaration", "method_declaration"}:
                self.collect_callable(node)
            elif node.type == "type_declaration":
                for item in node.named_children:
                    if item.type in {"type_spec", "type_alias"}:
                        self.collect_type(item)
            elif node.type in {"var_declaration", "const_declaration"}:
                spec_type = "var_spec" if node.type == "var_declaration" else "const_spec"
                for item in _walk(node, skip={spec_type}):
                    if item.type != spec_type:
                        continue
                    for child in item.children_by_field_name("name"):
                        name = self.source.name(child)
                        if name and name != "_":
                            self.symbol(child, "variable" if spec_type == "var_spec" else "constant",
                                        name, top_level=True)
        return self.file


class _PackageIndex:
    """Index names once per package/test scope; avoid rescanning files per call."""

    def __init__(self, group, *, include_tests):
        self.declarations = defaultdict(list)
        self.functions = defaultdict(list)
        self.methods = defaultdict(list)
        for file in group:
            if file.is_test and not include_tests:
                continue
            for name, kind in file.top_level_names:
                self.declarations[name].append(kind)
            for callable in file.callables:
                if callable.symbol.kind == "function":
                    self.functions[callable.symbol.name].append(callable.symbol.id)
                elif callable.receiver_type:
                    self.methods[callable.receiver_type, callable.symbol.name].append(callable.symbol.id)

    def function(self, name):
        if name in {"init", "_"} or self.declarations.get(name) != ["function"]:
            return None
        matches = self.functions.get(name, ())
        return matches[0] if len(matches) == 1 else None

    def method(self, receiver, name):
        types = self.declarations.get(receiver, ())
        if len(types) != 1 or types[0] not in {"struct", "type"}:
            return None
        matches = self.methods.get((receiver, name), ())
        return matches[0] if len(matches) == 1 else None


def _exported(name):
    # Go export status uses Unicode category Lu, not ASCII-only names.
    import unicodedata
    return bool(name) and unicodedata.category(name[0]) == "Lu"


class GoAdapter:
    language = "go"
    name = "tree-sitter-go"
    capabilities = (
        "file_modules", "declared_packages", "ingested_go_mod_package_paths",
        "top_level_functions", "receiver_methods", "structs", "interfaces",
        "type_aliases", "named_types", "fields", "embedded_types",
        "interface_method_signatures", "top_level_variables_and_constants",
        "import_aliases", "literal_call_sites", "go_and_defer_call_sites",
        "limited_same_package_and_imported_function_candidates",
        "limited_receiver_method_candidates",
    )

    def __init__(self):
        self.version = ("1.0;tree-sitter=" + metadata.version("tree-sitter") +
                        ";grammar=" + metadata.version("tree-sitter-go"))
        self._parser = None

    def analyze(self, units: tuple[SourceUnit, ...]) -> LanguageFragment:
        return self.analyze_with_module_files(units, {})

    def analyze_with_module_files(self, units: tuple[SourceUnit, ...], module_files) -> LanguageFragment:
        # module_files is supplied by the registry from already ingested files.
        # No local filesystem, go list, go mod download, or package execution.
        manifests = {PurePosixPath(path).parent.as_posix(): _declared_module(content)
                     for path, content in module_files.items()}
        outcomes, modules, parsed = [], [], []
        incomplete_dirs = set()
        for unit in units:
            if unit.language != self.language:
                raise ValueError("Go adapter received a source of another language")
            status, diagnostic = None, None
            if unit.content is None:
                status, diagnostic = "unavailable_source", "No ingested source text"
            elif not unit.content.strip():
                status, diagnostic = "empty_source", "Empty or whitespace-only file"
            elif (any(ch in unit.content for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029")
                  or "\r" in unit.content.replace("\r\n", "")):
                status, diagnostic = "not_indexed", "Unsupported source line separators"
            else:
                if self._parser is None:
                    self._parser = _make_parser()
                raw = unit.content.encode("utf-8")
                # Go inserts a semicolon at EOF. The grammar sometimes expects
                # a newline token; append only to parser input, not the source hash.
                data = raw if raw.endswith(b"\n") else raw + b"\n"
                tree = self._parser.parse(data)
                if tree.root_node.has_error:
                    problem = next((n for n in _walk(tree.root_node, named=False)
                                    if n.is_error or n.is_missing), tree.root_node)
                    status, diagnostic = "parse_error", f"Tree-sitter syntax error near line {min(problem.start_point.row + 1, unit.line_count)}"
                else:
                    parser = _FileParser(unit, tree, _module_path(unit.path, manifests))
                    if parser.package is None:
                        status, diagnostic = "parse_error", "No unique valid declared Go package"
                    else:
                        facts = parser.collect()
                        parsed.append(facts)
                        modules.append(ModuleFact(unit.path, unit.path, self.language,
                                                  facts.package_path or facts.package))
                        status = "parsed"
                    del parser
                del tree
            if status != "parsed":
                if not unit.path.endswith("_test.go"):
                    incomplete_dirs.add(PurePosixPath(unit.path).parent.as_posix())
            outcomes.append(FileOutcome(unit.path, status, diagnostic))

        groups = defaultdict(list)
        directory_packages = defaultdict(set)
        paths = defaultdict(set)
        for f in parsed:
            groups[f.key].append(f)
            if not f.is_test:
                directory_packages[f.key[0]].add(f.package)
                if f.package_path and f.package != "main":
                    paths[f.package_path].add(f.key)

        def safe_group(key):
            if key[0] in incomplete_dirs or len(directory_packages[key[0]]) > 1:
                return []
            return groups[key]

        package_indexes = {}
        def index(key, include_tests=False):
            cache_key = key, include_tests
            if cache_key not in package_indexes:
                package_indexes[cache_key] = _PackageIndex(
                    safe_group(key) if key is not None else (), include_tests=include_tests)
            return package_indexes[cache_key]

        imports, calls, symbols = [], [], []
        for f in parsed:
            symbols.extend(f.symbols)
            bindings = defaultdict(list)
            unknown_default_or_dot = False
            for specifier, alias, span in f.imports:
                keys = paths.get(specifier, set())
                group_key = next(iter(keys)) if len(keys) == 1 else None
                group = (safe_group(group_key) if group_key is not None and group_key != f.key else [])
                non_test = [item for item in group if not item.is_test]
                # File-level schema cannot express one-to-many package imports.
                # Retain the package import and only link a file when unambiguous.
                target = non_test[0].path if len(non_test) == 1 else None
                binding = alias if alias is not None else (group_key[1] if non_test else "<default>")
                imports.append(ImportFact(f.path, specifier, binding, None, target,
                                          "resolved_static_candidate" if target else "unresolved", span))
                if binding in {"<default>", "."}:
                    unknown_default_or_dot = True
                elif binding != "_":
                    bindings[binding].append(group_key if non_test else None)
            same = index(f.key, include_tests=f.is_test)
            for callable in f.callables:
                blocked = callable.body_blocked_names | callable.signature_names
                receiver_name = callable.receiver_name
                for invocation in callable.calls:
                    target = None
                    if invocation.direct and not unknown_default_or_dot:
                        name = invocation.direct
                        if name not in blocked and name not in bindings and name != receiver_name:
                            target = same.function(name)
                    elif invocation.receiver and invocation.member:
                        receiver, member = invocation.receiver, invocation.member
                        if receiver not in blocked:
                            if receiver == receiver_name and callable.receiver_type:
                                target = same.method(callable.receiver_type, member)
                            elif receiver in bindings and len(bindings[receiver]) == 1 and _exported(member):
                                target = index(bindings[receiver][0]).function(member)
                    calls.append(CallFact(callable.symbol.id, invocation.expression, target,
                                          "resolved_static_candidate" if target else "unresolved",
                                          invocation.source))
        return LanguageFragment(tuple(outcomes), tuple(modules), tuple(symbols), tuple(imports), tuple(calls))

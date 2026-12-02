"""Chunking for languages other than Python, with tree-sitter (docs/languages_plan.md).

The chunks mirror the Python chunker's (app/chunker.py): one per function, one per class header
and one per method (named "Class.method"), each including the doc comment directly above it.
Top-level code outside any declaration is grouped into "top-level code" chunks of up to
TOP_LEVEL_LINES lines, so it can still be found. Python files never come here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import tree_sitter
import tree_sitter_go
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_typescript

TOP_LEVEL_LINES = 60
MAX_NAME = 120


@dataclass(frozen=True)
class Lang:
    name: str
    language: tree_sitter.Language


JAVASCRIPT = Lang("javascript", tree_sitter.Language(tree_sitter_javascript.language()))
TYPESCRIPT = Lang("typescript", tree_sitter.Language(tree_sitter_typescript.language_typescript()))
TSX = Lang("typescript", tree_sitter.Language(tree_sitter_typescript.language_tsx()))
GO = Lang("go", tree_sitter.Language(tree_sitter_go.language()))
JAVA = Lang("java", tree_sitter.Language(tree_sitter_java.language()))

LANGUAGE_OF_SUFFIX = {
    ".js": JAVASCRIPT,
    ".jsx": JAVASCRIPT,
    ".mjs": JAVASCRIPT,
    ".cjs": JAVASCRIPT,
    ".ts": TYPESCRIPT,
    ".mts": TYPESCRIPT,
    ".cts": TYPESCRIPT,
    ".tsx": TSX,
    ".go": GO,
    ".java": JAVA,
}

COMMENT_NODES = {"comment", "line_comment", "block_comment"}

FUNCTION_VALUES = {"arrow_function", "function_expression", "function", "generator_function"}
CLASS_NODES = {"class_declaration", "abstract_class_declaration", "class"}
NAMED_TYPE_NODES = {"interface_declaration", "type_alias_declaration", "enum_declaration"}
FUNCTION_NODES = {"function_declaration", "generator_function_declaration"}
METHOD_NODES = {"method_definition", "abstract_method_signature"}


def language_for(path: Path) -> Lang | None:
    name = path.name.lower()
    if name.endswith(".d.ts") or name.endswith(".min.js"):
        return None  # type declarations and minified bundles
    return LANGUAGE_OF_SUFFIX.get(path.suffix.lower())


class _File:
    def __init__(self, source: bytes, relative_name: str):
        self.source = source
        self.lines = source.decode("utf-8").splitlines()
        self.relative_name = relative_name
        self.chunks: list[dict] = []

    def text(self, node) -> str:
        return self.source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

    def add(self, name: str, start: int, end: int) -> None:
        """start and end are 1-based, inclusive."""
        while end > start and not self.lines[end - 1].strip():
            end -= 1
        self.chunks.append(
            {
                "file": self.relative_name,
                "name": " ".join(name.split())[:MAX_NAME],
                "start": start,
                "end": end,
                "code": "\n".join(self.lines[start - 1 : end]),
            }
        )


def _line(node) -> int:
    return node.start_point[0] + 1


def _end_line(node) -> int:
    # A node ending at column 0 ends on the line before (tree-sitter's end is exclusive).
    row, column = node.end_point
    return row if column == 0 and row > node.start_point[0] else row + 1


def _with_doc_comment(children: list, index: int) -> int:
    """The first line of children[index], including the comments directly above it."""
    start = _line(children[index])
    i = index - 1
    while i >= 0 and children[i].type in COMMENT_NODES and _end_line(children[i]) >= start - 1:
        start = _line(children[i])
        i -= 1
    return start


def _name(node, f: _File, fallback: str) -> str:
    named = node.child_by_field_name("name")
    return f.text(named) if named is not None else fallback


def _unwrap(node):
    """export function f() {} -> the function; export default class {} -> the class."""
    if node.type == "export_statement":
        inner = node.child_by_field_name("declaration") or node.child_by_field_name("value")
        if inner is not None:
            return inner
    return node


def _function_assignment(node, f: _File) -> str | None:
    """`app.handle = function handle() {}`, `exports.x = () => {}` or a chain such as
    `req.get = req.header = function header() {}`: the name ("req.get = req.header"), or None."""
    if node.type != "expression_statement" or not node.named_children:
        return None
    expression = node.named_children[0]
    names = []
    while expression is not None and expression.type == "assignment_expression":
        left = expression.child_by_field_name("left")
        if left is None:
            return None
        names.append(f.text(left))
        expression = expression.child_by_field_name("right")
    if not names or expression is None or expression.type not in FUNCTION_VALUES:
        return None
    return " = ".join(names)


SHORT_ARGUMENTS = {"identifier", "member_expression", "string", "template_string", "number"}


def _function_call(node, f: _File) -> str | None:
    """A call that is given a function, such as `defineGetter(req, 'protocol', function () {})` or
    `app.get('/users', (req, res) => {})`: the name ("app.get('/users')"), or None."""
    if node.type != "expression_statement" or not node.named_children:
        return None
    call = node.named_children[0]
    if call.type != "call_expression":
        return None
    callee, arguments = call.child_by_field_name("function"), call.child_by_field_name("arguments")
    if callee is None or arguments is None or callee.type in FUNCTION_VALUES:
        return None  # an immediately invoked function is top-level code
    args = arguments.named_children
    if not any(a.type in FUNCTION_VALUES for a in args):
        return None
    shown = [f.text(a) for a in args if a.type in SHORT_ARGUMENTS and len(f.text(a)) <= 40][:2]
    return f"{f.text(callee)}({', '.join(shown)})"


def _function_variable(node, f: _File) -> str | None:
    """`const f = () => {}` (one declarator whose value is a function): the name, or None."""
    if node.type not in {"lexical_declaration", "variable_declaration"}:
        return None
    declarators = [c for c in node.named_children if c.type == "variable_declarator"]
    if len(declarators) != 1:
        return None
    value = declarators[0].child_by_field_name("value")
    if value is None or value.type not in FUNCTION_VALUES:
        return None
    return _name(declarators[0], f, "function")


def _class(node, f: _File, start: int) -> None:
    """A class header chunk, then one chunk per method (as Python classes are chunked)."""
    class_name = _name(node, f, "default export")
    body = node.child_by_field_name("body")
    members = body.named_children if body is not None else []
    methods = [i for i, m in enumerate(members) if m.type in METHOD_NODES]
    if not methods:
        f.add(class_name, start, _end_line(node))
        return
    header_end = _with_doc_comment(members, methods[0]) - 1
    f.add(class_name, start, max(start, header_end))
    for i in methods:
        method = members[i]
        f.add(f"{class_name}.{_name(method, f, 'method')}", _with_doc_comment(members, i), _end_line(method))


def _is_declaration(node, f: _File) -> bool:
    return (
        node.type in FUNCTION_NODES | CLASS_NODES | NAMED_TYPE_NODES | FUNCTION_VALUES
        or _function_variable(node, f) is not None
        or _function_assignment(node, f) is not None
        or _function_call(node, f) is not None
    )


def chunk_source(source: bytes, relative_name: str, lang: Lang) -> list[dict]:
    """Cut one file into chunks (dictionaries like app/chunker.py's)."""
    f = _File(source, relative_name)
    children = tree_sitter.Parser(lang.language).parse(source).root_node.children
    if lang is GO:
        _chunk_go(f, children)
    elif lang is JAVA:
        _chunk_java(f, children)
    else:
        _chunk_javascript(f, children)
    f.chunks.sort(key=lambda c: (c["start"], c["end"]))
    return f.chunks


def _chunk_javascript(f: _File, children: list) -> None:
    leftover: list[tuple[int, int]] = []  # neighbouring top-level statements, not yet a chunk

    for index, child in enumerate(children):
        if child.type == "comment":
            continue  # attached to the declaration below it, or part of top-level code
        node = _unwrap(child)
        start = _with_doc_comment(children, index)
        end = _end_line(child)
        if not _is_declaration(node, f):
            leftover.append((start, end))
            continue
        _add_top_level(f, leftover)  # a declaration ends the run of top-level code before it
        leftover = []
        if node.type in FUNCTION_NODES:
            f.add(_name(node, f, "function"), start, end)
        elif node.type in CLASS_NODES:
            _class(node, f, start)
        elif node.type in NAMED_TYPE_NODES:
            f.add(_name(node, f, node.type.replace("_declaration", "")), start, end)
        elif node.type in FUNCTION_VALUES:  # export default function () {}
            f.add("default export", start, end)
        else:
            name = _function_variable(node, f) or _function_assignment(node, f) or _function_call(node, f)
            f.add(name or "function", start, end)

    _add_top_level(f, leftover)


def _chunk_top_level(f: _File, children: list, chunk_declaration) -> None:
    """Shared loop for Go and Java: chunk_declaration(node, start) returns False for top-level code."""
    leftover: list[tuple[int, int]] = []
    for index, child in enumerate(children):
        if child.type in COMMENT_NODES:
            continue
        start = _with_doc_comment(children, index)
        if chunk_declaration(child, start):
            _add_top_level(f, leftover)
            leftover = []
        else:
            leftover.append((start, _end_line(child)))
    _add_top_level(f, leftover)


# Go


def _go_receiver_type(node, f: _File) -> str:
    """The receiver's type name: Command for `(c *Command)`, List for `(l *List[T])`."""
    receiver = node.child_by_field_name("receiver")
    for parameter in receiver.named_children if receiver is not None else []:
        type_node = parameter.child_by_field_name("type")
        if type_node is not None:
            return f.text(type_node).lstrip("*").split("[")[0].strip()
    return ""


def _chunk_go(f: _File, children: list) -> None:
    def declaration(node, start: int) -> bool:
        end = _end_line(node)
        if node.type == "function_declaration":
            f.add(_name(node, f, "function"), start, end)
        elif node.type == "method_declaration":
            receiver = _go_receiver_type(node, f)
            method = _name(node, f, "method")
            f.add(f"{receiver}.{method}" if receiver else method, start, end)
        elif node.type == "type_declaration":
            specs = [c for c in node.named_children if c.type in {"type_spec", "type_alias"}]
            names = [_name(spec, f, "type") for spec in specs]
            label = ", ".join(names[:3]) + (", ..." if len(names) > 3 else "")
            f.add(label or "type", start, end)
        else:
            return False  # package, imports, const and var blocks: top-level code
        return True

    _chunk_top_level(f, children, declaration)


# Java

JAVA_TYPES = {
    "class_declaration",
    "interface_declaration",
    "enum_declaration",
    "record_declaration",
    "annotation_type_declaration",
}
JAVA_CALLABLES = {"method_declaration", "constructor_declaration", "compact_constructor_declaration"}


def _java_members(node) -> list:
    body = node.child_by_field_name("body")
    if body is None:
        return []
    members = []
    for child in body.children:
        if child.type == "enum_body_declarations":  # the fields and methods of an enum sit one level down
            members.extend(child.children)
        else:
            members.append(child)
    return members


def _java_type(node, f: _File, start: int, prefix: str = "") -> None:
    """A header chunk, a chunk per method or constructor with a body, and nested types recursively."""
    type_name = prefix + _name(node, f, "type")
    members = _java_members(node)

    def chunked(member) -> bool:
        if member.type in JAVA_TYPES:
            return True
        return member.type in JAVA_CALLABLES and member.child_by_field_name("body") is not None

    first = next((i for i, m in enumerate(members) if chunked(m)), None)
    if first is None:  # only fields or method signatures (an interface): one chunk
        f.add(type_name, start, _end_line(node))
        return
    f.add(type_name, start, max(start, _with_doc_comment(members, first) - 1))
    for i, member in enumerate(members):
        if not chunked(member):
            continue
        member_start = _with_doc_comment(members, i)
        if member.type in JAVA_TYPES:
            _java_type(member, f, member_start, prefix=type_name + ".")
        else:
            f.add(f"{type_name}.{_name(member, f, 'method')}", member_start, _end_line(member))


def _chunk_java(f: _File, children: list) -> None:
    def declaration(node, start: int) -> bool:
        if node.type not in JAVA_TYPES:
            return False  # package and imports: top-level code
        _java_type(node, f, start)
        return True

    _chunk_top_level(f, children, declaration)


def _add_top_level(f: _File, ranges: list[tuple[int, int]]) -> None:
    """Group neighbouring top-level statements into chunks of at most TOP_LEVEL_LINES lines."""
    group_start = group_end = None
    for start, end in ranges:
        if group_start is not None and end - group_start + 1 > TOP_LEVEL_LINES:
            _add_window(f, group_start, group_end)
            group_start = None
        if group_start is None:
            group_start = start
        group_end = end
    if group_start is not None:
        _add_window(f, group_start, group_end)


def _add_window(f: _File, start: int, end: int) -> None:
    """One statement longer than TOP_LEVEL_LINES (a big object literal) is cut into windows."""
    for window_start in range(start, end + 1, TOP_LEVEL_LINES):
        window_end = min(end, window_start + TOP_LEVEL_LINES - 1)
        if any(line.strip() for line in f.lines[window_start - 1 : window_end]):
            f.add("top-level code", window_start, window_end)


def chunk_file(file_path: Path, repo_path: Path, lang: Lang) -> list[dict]:
    return chunk_source(file_path.read_bytes(), file_path.relative_to(repo_path).as_posix(), lang)

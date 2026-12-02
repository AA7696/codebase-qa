import ast
from pathlib import Path

SKIP_FOLDERS = {
    ".git", ".venv", "venv", "__pycache__", "tests", "docs",
    "node_modules", "site-packages", ".tox", "build", "dist",
    # Example apps crowd out the library they demonstrate: on expressjs/express, skipping them
    # raised hit@5 from 0.818 to 0.909 (docs/languages_plan.md, step L4; owner's choice).
    "examples",
}

def is_stub(node) -> bool:
    if len(node.body) != 1:
        return False
    only_line = node.body[0]
    return (
        isinstance(only_line, ast.Expr)
        and isinstance(only_line.value, ast.Constant)
        and only_line.value.value is Ellipsis
    )


def chunk_file(file_path: Path, repo_path: Path) -> list[dict]:
    """Cut one Python file into chunks (dictionaries)."""
    source = file_path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source)
    relative_name = file_path.relative_to(repo_path).as_posix()

    def first_line_of(node):
        if node.decorator_list:
            return node.decorator_list[0].lineno
        return node.lineno

    def make_block_chunk(name, start, end):
        return {
            "file": relative_name,
            "name": name,
            "start": start,
            "end": end,
            "code": "\n".join(lines[start - 1 : end]),
        }

    def make_chunk(node, name):
        return make_block_chunk(name, first_line_of(node), node.end_lineno)

    def make_header_chunk(class_node, first_method):
        start = first_line_of(class_node)
        if first_method is None:
            end = class_node.end_lineno
        else:
            end = first_line_of(first_method) - 1
        while end > start and lines[end - 1].strip() == "":
            end -= 1
        return make_block_chunk(class_node.name, start, end)

    found = []
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
    assignments = (ast.Assign, ast.AnnAssign)

    # 1. The module docstring
    if tree.body:
        first = tree.body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            found.append(make_block_chunk("module docstring", first.lineno, first.end_lineno))

    # 2. Runs of consecutive top-level assignments, like HOOKS = [...]
    run = []
    for node in tree.body + [None]:
        if isinstance(node, assignments):
            run.append(node)
            continue
        if run:
            names = []
            for item in run:
                target = item.targets[0] if isinstance(item, ast.Assign) else item.target
                names.append(ast.unparse(target))
            label = ", ".join(names[:3]) + (", ..." if len(names) > 3 else "")
            found.append(make_block_chunk("constants: " + label, run[0].lineno, run[-1].end_lineno))
            run = []

    # 3. Functions, classes and methods
    for node in tree.body:
        if isinstance(node, kinds):
            found.append(make_chunk(node, node.name))
        elif isinstance(node, ast.ClassDef):
            methods = [c for c in node.body if isinstance(c, kinds)]
            first_method = methods[0] if methods else None
            found.append(make_header_chunk(node, first_method))
            for child in methods:
                if not is_stub(child):
                    found.append(make_chunk(child, node.name + "." + child.name))

    found.sort(key=lambda c: (c["start"], c["end"]))
    return found


# Other languages (app/code_chunker.py) also skip their test and generated-code conventions.
# Python keeps exactly the rules above, so its chunks (and measured quality) do not change.
OTHER_SKIP_FOLDERS = SKIP_FOLDERS | {"test", "__tests__", "__mocks__", "vendor", "coverage", ".next"}
TEST_FILE_MARKERS = (".test.", ".spec.", "_test.")
# Markdown: docs folders are read; GitHub's issue templates and policies are not.
MARKDOWN_SKIP_FOLDERS = (OTHER_SKIP_FOLDERS - {"docs"}) | {".github"}
MAX_FILE_BYTES = 500_000
MAX_LINE_CHARS = 1_000  # longer lines mean a minified or generated file


def _skip_other(relative: Path) -> bool:
    name = relative.name.lower()
    return (
        any(part in OTHER_SKIP_FOLDERS for part in relative.parts)
        or any(marker in name for marker in TEST_FILE_MARKERS)
        or relative.parts[:2] == ("src", "test")
    )


def _looks_generated(file_path: Path) -> bool:
    if file_path.stat().st_size > MAX_FILE_BYTES:
        return True
    with open(file_path, "rb") as f:
        return any(len(line) > MAX_LINE_CHARS for line in f)


def chunk_repo(repo_path: Path, skip_folders: set[str] = SKIP_FOLDERS) -> tuple[list[dict], list[str]]:
    """Chunk every supported file of a repo. Returns (chunks, files that could not be read)."""
    from app import code_chunker, markdown_chunker

    all_chunks, skipped = [], []
    for file_path in sorted(repo_path.rglob("*.py")):
        relative = file_path.relative_to(repo_path)
        if any(part in skip_folders for part in relative.parts):
            continue
        if file_path.is_symlink():
            skipped.append(relative.as_posix())
            continue
        try:
            all_chunks.extend(chunk_file(file_path, repo_path))
        except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError):
            skipped.append(relative.as_posix())

    for file_path in sorted(repo_path.rglob("*")):
        lang = code_chunker.language_for(file_path)
        if lang is None or not file_path.is_file():
            continue
        relative = file_path.relative_to(repo_path)
        if _skip_other(relative):
            continue
        if file_path.is_symlink() or _looks_generated(file_path):
            skipped.append(relative.as_posix())
            continue
        try:
            all_chunks.extend(code_chunker.chunk_file(file_path, repo_path, lang))
        except (UnicodeDecodeError, ValueError, RecursionError):
            skipped.append(relative.as_posix())

    # README and Markdown documentation, including docs folders (only their Markdown is read).
    for file_path in sorted(repo_path.rglob("*")):
        if not markdown_chunker.is_markdown(file_path) or not file_path.is_file():
            continue
        relative = file_path.relative_to(repo_path)
        if any(part in MARKDOWN_SKIP_FOLDERS for part in relative.parts):
            continue
        if file_path.is_symlink() or file_path.stat().st_size > MAX_FILE_BYTES:
            skipped.append(relative.as_posix())
            continue
        try:
            all_chunks.extend(markdown_chunker.chunk_file(file_path, repo_path))
        except (UnicodeDecodeError, ValueError):
            skipped.append(relative.as_posix())
    return all_chunks, skipped

"""README and Markdown documentation (docs/languages_plan.md, step L3)."""

from pathlib import Path

from app.chunker import chunk_repo
from app.indexing import chunk_kind
from app.markdown_chunker import chunk_markdown, is_markdown


def sections(text: str, name: str = "README.md"):
    return [(c["name"], c["start"], c["end"]) for c in chunk_markdown(text, name)]


def test_sections_are_named_by_their_heading_path():
    text = """\
Intro text before any heading.

# Requests

Requests is a simple HTTP library.

## Installing

    pip install requests

### From source

Clone the repository.

## Features

- Sessions
"""
    assert sections(text) == [
        ("README", 1, 1),
        ("README > Requests", 3, 5),
        ("README > Requests > Installing", 7, 9),
        ("README > Requests > Installing > From source", 11, 13),
        ("README > Requests > Features", 15, 17),
    ]


def test_hash_lines_inside_code_fences_are_not_headings():
    text = """\
# Usage

```bash
# install it
pip install x
```
"""
    assert sections(text) == [("README > Usage", 1, 6)]


def test_headings_without_text_are_dropped_and_long_sections_cut():
    long_body = "\n".join(f"line {i}" for i in range(130))
    text = "# Title\n## Empty\n## Long\n" + long_body + "\n"
    names = sections(text, "docs/guide.md")
    assert [n for n, _, _ in names] == ["guide > Title > Long"] * 3
    assert names[0][1:] == (3, 62)


def test_index_files_are_named_after_their_folder():
    assert sections("# Start\ntext\n", "docs/routing/index.md") == [("routing > Start", 1, 2)]


def test_which_files_count_as_documentation():
    assert is_markdown(Path("README.md")) and is_markdown(Path("docs/a.mdx"))
    assert not is_markdown(Path("CHANGELOG.md")) and not is_markdown(Path("HISTORY.md"))
    assert not is_markdown(Path("notes.txt"))


def test_chunk_repo_reads_docs_folders_but_not_tests_or_github_templates(tmp_path):
    def write(relative: str, text: str) -> None:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    write("README.md", "# Project\nWhat it does.\n")
    write("docs/guide.md", "# Guide\nHow to use it.\n")
    write("docs/conf.py", "def setup():\n    pass\n")  # code in docs stays skipped, as before
    write("HISTORY.md", "# 1.0\nFirst release.\n")
    write(".github/ISSUE_TEMPLATE.md", "# Bug\nDescribe it.\n")
    write("tests/fixtures/README.md", "# Fixture\nNot docs.\n")
    write("node_modules/dep/README.md", "# Dep\nNot ours.\n")

    found, _ = chunk_repo(tmp_path)
    assert sorted(c["file"] for c in found) == ["README.md", "docs/guide.md"]


def test_markdown_chunks_have_their_own_kind():
    assert chunk_kind("README > Install", "README.md") == "docs"
    assert chunk_kind("Session.send", "src/requests/sessions.py") == "code"
    assert chunk_kind("constants: HOOKS", "src/requests/hooks.py") == "constants"

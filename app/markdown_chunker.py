"""README and Markdown documentation, chunked by heading (docs/languages_plan.md, step L3).

Each heading and the text under it, up to the next heading, is one chunk, named by its heading
path: "README > Installation > From source". Text before the first heading is named after the
file. Sections longer than SECTION_LINES are cut into windows, like long top-level code. Lines
inside fenced code blocks are never taken for headings.
"""

from __future__ import annotations

import re
from pathlib import Path

SECTION_LINES = 60
MAX_NAME = 120
SUFFIXES = {".md", ".mdx", ".markdown"}
# Changelogs are long and rarely answer questions about how the code works.
CHANGELOG_NAMES = {"changelog", "changes", "history", "news", "releases", "release-notes"}

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")


def is_markdown(path: Path) -> bool:
    return path.suffix.lower() in SUFFIXES and path.stem.lower() not in CHANGELOG_NAMES


def _title(path: str) -> str:
    stem = Path(path).stem
    return stem if stem.lower() != "index" else Path(path).parent.name or stem


def chunk_markdown(text: str, relative_name: str) -> list[dict]:
    lines = text.splitlines()
    title = _title(relative_name)
    path: list[tuple[int, str]] = []  # (level, heading) of the enclosing headings
    sections: list[tuple[str, int, int]] = []  # (name, first line, last line), 1-based
    current_name, current_start = title, 1
    in_fence = False

    for number, line in enumerate(lines, start=1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        match = None if in_fence else HEADING.match(line)
        if match is None:
            continue
        sections.append((current_name, current_start, number - 1))
        level, heading = len(match.group(1)), match.group(2).strip()
        while path and path[-1][0] >= level:
            path.pop()
        path.append((level, heading))
        current_name = " > ".join([title] + [h for _, h in path])
        current_start = number
    sections.append((current_name, current_start, len(lines)))

    chunks = []
    for name, start, end in sections:
        while end >= start and not lines[end - 1].strip():
            end -= 1
        body = [line for line in lines[start - 1 : end] if line.strip()]
        if len(body) <= 1 and (not body or HEADING.match(body[0])):
            continue  # empty, or only a heading followed directly by a subheading
        for window_start in range(start, end + 1, SECTION_LINES):
            window_end = min(end, window_start + SECTION_LINES - 1)
            chunks.append(
                {
                    "file": relative_name,
                    "name": " ".join(name.split())[:MAX_NAME],
                    "start": window_start,
                    "end": window_end,
                    "code": "\n".join(lines[window_start - 1 : window_end]),
                }
            )
    return chunks


def chunk_file(file_path: Path, repo_path: Path) -> list[dict]:
    text = file_path.read_text(encoding="utf-8")
    return chunk_markdown(text, file_path.relative_to(repo_path).as_posix())

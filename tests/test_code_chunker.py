"""Chunking JavaScript and TypeScript with tree-sitter (docs/languages_plan.md, step L1)."""

from pathlib import Path

from app.chunker import chunk_file, chunk_repo
from app.code_chunker import JAVASCRIPT, TSX, TYPESCRIPT, chunk_source, language_for


def chunks(source: str, lang=JAVASCRIPT, name="lib/app.js"):
    return [(c["name"], c["start"], c["end"]) for c in chunk_source(source.encode(), name, lang)]


def test_javascript_functions_in_every_common_form():
    source = """\
/** Adds two numbers. */
function add(a, b) { return a + b }
export function sub(a, b) { return a - b }
const mul = (a, b) => a * b;
export const div = function (a, b) { return a / b };
module.exports.mod = function mod(a, b) { return a % b };
app.handle = function handle(req, res) {
  return res;
};
export default function () {}
"""
    assert chunks(source) == [
        ("add", 1, 2),  # the doc comment belongs to the function
        ("sub", 3, 3),
        ("mul", 4, 4),
        ("div", 5, 5),
        ("module.exports.mod", 6, 6),
        ("app.handle", 7, 9),
        ("default export", 10, 10),
    ]


def test_classes_get_a_header_chunk_and_one_chunk_per_method():
    source = """\
class Router extends Base {
  stack = [];

  constructor() { super() }
  /** Handle a request. */
  handle(req, res) {
    return 1;
  }
  static create() {}
}
class Empty {}
"""
    assert chunks(source) == [
        ("Router", 1, 2),  # trailing blank lines are trimmed, as in the Python chunker
        ("Router.constructor", 4, 4),
        ("Router.handle", 5, 8),
        ("Router.create", 9, 9),
        ("Empty", 11, 11),
    ]


def test_top_level_code_is_grouped_between_declarations():
    source = """\
var debug = require('debug');
var flatten = require('array-flatten');

function a() {}
const config = { port: 3000 };
app.get('/', (req, res) => res.send('hi'));
"""
    assert chunks(source) == [
        ("top-level code", 1, 2),
        ("a", 4, 4),
        ("top-level code", 5, 5),
        ("app.get('/')", 6, 6),  # a call given a function is named after the call
    ]


def test_a_long_top_level_statement_is_cut_into_windows():
    body = "\n".join(f"  key{i}: {i}," for i in range(130))
    names = chunks("module.exports = {\n" + body + "\n};\n")
    assert [n for n, _, _ in names] == ["top-level code"] * 3
    assert names[0][1:] == (1, 60) and names[1][1:] == (61, 120)


def test_typescript_types_and_classes():
    source = """\
export interface User { id: number }
export type Id = string | number;
export enum Color { Red, Green }
/** A store. */
export abstract class Repo<T> implements Store {
  private items: T[] = [];
  find(id: Id): T | undefined { return undefined }
}
export const load = async <T,>(x: T): Promise<T> => x;
"""
    assert chunks(source, TYPESCRIPT, "src/repo.ts") == [
        ("User", 1, 1),
        ("Id", 2, 2),
        ("Color", 3, 3),
        ("Repo", 4, 6),
        ("Repo.find", 7, 7),
        ("load", 9, 9),
    ]


def test_tsx_components():
    source = "export const Button = ({ label }: Props) => <button>{label}</button>;\n"
    assert chunks(source, TSX, "src/button.tsx") == [("Button", 1, 1)]


def test_broken_code_does_not_crash():
    assert chunks("function (((( {\n  oops\n") != []  # still chunked somehow, no exception


def test_language_by_file_name():
    assert language_for(Path("a.js")) is JAVASCRIPT
    assert language_for(Path("a.mjs")) is JAVASCRIPT
    assert language_for(Path("a.ts")) is TYPESCRIPT
    assert language_for(Path("a.tsx")) is TSX
    assert language_for(Path("types.d.ts")) is None
    assert language_for(Path("bundle.min.js")) is None
    assert language_for(Path("a.py")) is None  # Python keeps its own chunker


def write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_chunk_repo_reads_python_and_javascript_and_skips_tests_and_generated_code(tmp_path):
    write(tmp_path, "pkg/core.py", "def run():\n    return 1\n")
    write(tmp_path, "lib/app.js", "function start() {}\n")
    write(tmp_path, "src/util.ts", "export function util() {}\n")
    write(tmp_path, "test/app.js", "function testOnly() {}\n")
    write(tmp_path, "lib/app.test.js", "function testOnly() {}\n")
    write(tmp_path, "lib/__tests__/x.js", "function testOnly() {}\n")
    write(tmp_path, "node_modules/dep/index.js", "function dep() {}\n")
    write(tmp_path, "vendor/lib.js", "function vendored() {}\n")
    write(tmp_path, "lib/types.d.ts", "export function typesOnly(): void;\n")
    write(tmp_path, "dist/bundle.js", "function built() {}\n")
    write(tmp_path, "lib/minified.js", "var a=1;" * 200 + "\n")

    found, skipped = chunk_repo(tmp_path)
    assert sorted((c["file"], c["name"]) for c in found) == [
        ("lib/app.js", "start"),
        ("pkg/core.py", "run"),
        ("src/util.ts", "util"),
    ]
    assert skipped == ["lib/minified.js"]  # looks generated: counted, not chunked


def test_python_files_are_chunked_exactly_as_before(tmp_path):
    source = '"""Module."""\nHOOKS = ["response"]\n\nclass A:\n    def m(self):\n        return 1\n'
    write(tmp_path, "pkg/a.py", source)
    write(tmp_path, "web/app.js", "function x() {}\n")
    found, _ = chunk_repo(tmp_path)
    assert [c for c in found if c["file"].endswith(".py")] == chunk_file(tmp_path / "pkg/a.py", tmp_path)


# Go and Java (step L2)

from app.code_chunker import GO, JAVA  # noqa: E402


def test_go_functions_methods_and_types():
    source = """\
package cobra

import "fmt"

// Command is a command.
type Command struct {
	Use string
}

const Version = "1.0"

// Execute runs it.
func (c *Command) Execute() error {
	return nil
}

func (l *List[T]) Len() int { return 0 }

func New() *Command { return &Command{} }

type (
	A int
	B string
)
"""
    assert chunks(source, GO, "command.go") == [
        ("top-level code", 1, 3),
        ("Command", 5, 8),  # with its doc comment
        ("top-level code", 10, 10),
        ("Command.Execute", 12, 15),  # named after the receiver type
        ("List.Len", 17, 17),  # generic receiver
        ("New", 19, 19),
        ("A, B", 21, 24),
    ]


def test_java_classes_methods_and_nested_types():
    source = """\
package com.google.gson;

import java.util.List;

/** Gson docs. */
public final class Gson {
  private final int x = 1;

  /** Make one. */
  public Gson() {}
  public <T> T fromJson(String json, Class<T> c) { return null; }
  static class Inner {
    void run() {}
  }
}
interface Adapter { void write(); }
record Point(int x, int y) { int sum() { return x + y; } }
enum Color { RED; void paint() {} }
"""
    assert chunks(source, JAVA, "Gson.java") == [
        ("top-level code", 1, 3),
        ("Gson", 5, 7),
        ("Gson.Gson", 9, 10),  # the constructor, with its Javadoc
        ("Gson.fromJson", 11, 11),
        ("Gson.Inner", 12, 12),
        ("Gson.Inner.run", 13, 13),
        ("Adapter", 16, 16),  # only method signatures: one chunk
        ("Point", 17, 17),
        ("Point.sum", 17, 17),
        ("Color", 18, 18),
        ("Color.paint", 18, 18),
    ]


def test_go_and_java_test_files_are_skipped(tmp_path):
    write(tmp_path, "cmd/root.go", "package cmd\n\nfunc Root() {}\n")
    write(tmp_path, "cmd/root_test.go", "package cmd\n\nfunc TestRoot() {}\n")
    write(tmp_path, "src/main/java/a/A.java", "class A { void f() {} }\n")
    write(tmp_path, "src/test/java/a/ATest.java", "class ATest { void t() {} }\n")
    found, _ = chunk_repo(tmp_path)
    assert sorted({c["file"] for c in found}) == ["cmd/root.go", "src/main/java/a/A.java"]
    assert language_for(Path("x.go")) is GO and language_for(Path("X.java")) is JAVA


def test_chained_assignments_and_functions_passed_to_calls():
    source = """\
req.get =
req.header = function header(name) {
  return name;
};
defineGetter(req, 'ip', function ip() {
  return 1;
});
app.get('/users', (req, res) => res.send([]));
(function () { setup(); })();
"""
    assert chunks(source) == [
        ("req.get = req.header", 1, 4),
        ("defineGetter(req, 'ip')", 5, 7),
        ("app.get('/users')", 8, 8),
        ("top-level code", 9, 9),  # an immediately invoked function stays top-level code
    ]


def test_examples_folders_are_skipped_in_every_language(tmp_path):
    write(tmp_path, "lib/app.js", "function start() {}\n")
    write(tmp_path, "examples/hello/index.js", "function demo() {}\n")
    write(tmp_path, "examples/README.md", "# Examples\nDemo apps.\n")
    write(tmp_path, "pkg/core.py", "def run():\n    return 1\n")
    write(tmp_path, "examples/demo.py", "def demo():\n    return 1\n")
    found, _ = chunk_repo(tmp_path)
    assert sorted(c["file"] for c in found) == ["lib/app.js", "pkg/core.py"]

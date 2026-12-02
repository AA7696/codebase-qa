# Plan: more languages than Python (part C2 of docs/limits_plan.md)

Status: questions answered (2026-12-02), awaiting go-ahead. Nothing in it has been built yet. The
owner chose to skip C1 (more repositories per user) for now and do C2 next.

Decided (2026-12-02): **JavaScript, TypeScript, Go and Java**; **README and Markdown documentation
indexed too**; evaluation on **expressjs/express**; **tests skipped** in every language.

## What is Python-specific today

| Part | Today | Change needed |
|---|---|---|
| Chunker (`app/chunker.py`) | Python's `ast`, only `*.py` files: module docstring, runs of top-level constants, functions, classes (header) and methods | the main change: a chunker per language |
| Keyword search (`app/text.py`) | splits `CamelCase` and `snake_case` identifiers | none: works for JS/TS, Go and Java names |
| Embeddings, hybrid search, citations | language-agnostic | none |
| Constants as extra context (`app/rag_db.py`) | parses constants chunks with Python's `ast` | limit to Python files, so other languages cannot crash it |
| Skipped folders | `tests`, `docs`, `node_modules`, `build`, `dist`, ... | add each language's test and generated-file conventions |
| Wording | dashboard and landing page say "Python" | list the supported languages |

## Proposal

### Chunking with tree-sitter

**tree-sitter** parses many languages into syntax trees, the same idea as Python's `ast`. It has
small, official Python packages per language (`tree-sitter`, `tree-sitter-javascript`,
`tree-sitter-typescript`, `tree-sitter-go`, `tree-sitter-java`), each a few MB, pinned like the
rest of `requirements.txt`.

The chunks mirror the Python ones, so search and answers work the same way:

| Language | Files | Chunks |
|---|---|---|
| JavaScript | `.js` `.jsx` `.mjs` `.cjs` | functions, `const f = () => ...` arrow functions, classes (header) and their methods as `Class.method`; `export` wrappers unwrapped |
| TypeScript | `.ts` `.tsx` | the same, plus interfaces, type aliases and enums |
| Go | `.go` | functions, methods as `Type.Method` (from the receiver), type declarations (structs, interfaces) |
| Java | `.java` | classes, interfaces, enums and records (header), methods and constructors as `Class.method`, nested classes |

- **Doc comments** directly above a declaration (JSDoc, Javadoc, Go doc comments) are part of its
  chunk, as decorators are for Python.
- **Top-level code** outside any declaration (scripts, configuration) is grouped into chunks of
  up to 60 lines named "top-level code", so it can still be found.
- **Python keeps its current chunker unchanged**, so its measured quality (hit@5 0.93 on requests)
  cannot change; the CI gate on requests stays as it is.

### README and Markdown documentation

- `README.md` and Markdown files (`.md`, `.mdx`), including those in `docs` folders, chunked by
  heading: each section (a heading and the text up to the next heading of the same or higher
  level) is one chunk named after its heading path, for example `README > Installation`. Long
  sections are split like long functions.
- `docs` folders stay skipped for code (as today), only their Markdown is read.
- **This also changes Python repositories:** psf/requests has a `README.md`, so its index gains a
  few documentation chunks that compete with code in search. The requests evaluation is measured
  again in that step; if hit@5 or recall@5 drop below the CI thresholds, documentation chunks get
  a smaller share of the top 5 (or the change is reconsidered with you) before anything is pushed.

**Measured in L3 (2026-12-02), psf/requests CI evaluation, 57 questions, no model calls:**

| Version | hit@5 | recall@5 | MRR@10 |
|---|---|---|---|
| Code only (today's code, Markdown off) | 0.930 | 0.839 | 0.726 |
| README competing for the top 5 | 0.895 | 0.804 | 0.721 |
| At most 1 docs chunk in the top 5 | 0.895 | 0.804 | 0.721 |
| Docs out of the top 5, but still in the rank fusion | 0.912 | 0.822 | 0.723 |
| **Code ranked on its own, strong docs added as context (built)** | **0.930** | **0.839** | **0.724** |

So documentation never changes how code ranks: code is fused from code-only lists, a docs chunk
that ranks in the top 5 overall is placed right after the top 5 code chunks, and the answer step
adds the best one as extra context (as constants are). Changelogs (`CHANGELOG`, `HISTORY`, ...)
and `.github` templates are not indexed.

### What gets skipped

- Tests, as for Python today: `__tests__`, `test`, `*.test.*`, `*.spec.*`, Go `*_test.go`, Java `src/test`.
- Generated and vendored code: `vendor`, `*.min.js`, files over 500 KB, files with very long
  lines (minified bundles), `*.d.ts` declaration files.
- A file that fails to parse is skipped and counted, as Python files with syntax errors are now.

### Measuring it before announcing it

- **A second evaluation set** on one JavaScript repository (proposal: `expressjs/express`, small
  and well known, pinned to one commit): about 20 questions, each with the file and function
  that holds the answer, written by reading the code. Scored for hit@5 and recall@5 like the
  requests set. **Retrieval-only, no model calls, so it costs nothing** and can join the CI gate
  with its own thresholds once we have a first measurement.
- Go and Java: indexing tests on small sample files, plus a manual check on one real repository
  each (index it, look at the chunks, ask a few questions).
- Answer quality (model calls, costs tokens) only with your go-ahead, like the earlier evaluations.

**Measured in L4 (2026-12-02), expressjs/express at 43fca52, 22 questions (data/golden_express.csv),
no model calls.** Questions were written after seeing the chunks, and the examples choice was made
on these same questions, so the figures may be optimistic; one question is 4.5 points.

| Version | Chunks | hit@5 | recall@5 | MRR@10 |
|---|---|---|---|---|
| With `examples/` | 293 | 0.818 | 0.795 | 0.716 |
| **Without `examples/` (built; owner's choice, all repositories)** | 101 | **0.909** | **0.886** | **0.765** |

CI gate for express: hit@5 0.86, recall@5 0.84 (one question below; owner's choice). psf/requests
is unchanged by L4: 0.930 / 0.839. Two JavaScript patterns were added while writing the set:
chained assignments (`req.get = req.header = function`) and calls given a function
(`defineGetter(req, 'ip', function)`, `app.get('/users', handler)`).

### Steps (one commit each)

1. **L1** tree-sitter chunker for JavaScript and TypeScript, skip rules, unit tests on sample code;
   constants step limited to Python.
2. **L2** Go and Java, with unit tests.
3. **L3** README and Markdown chunking, with the requests evaluation measured again.
4. **L4** the express evaluation set, its first measurement, and a CI threshold.
5. **L5** wording: dashboard, landing page limits, README; deploy (pushing deploys it).

Nothing is pushed before L5 unless you ask: pushing deploys, and the site should not offer
languages that are not measured yet.

Existing repositories are not affected: Python is chunked exactly as before, and other files are
only picked up when a repository is added or refreshed.

### Risks and limits

- Retrieval quality for other languages is unknown until measured (step L3); the embedding model
  (all-MiniLM-L6-v2) is a general text model, used for Python today with good results.
- Larger repositories: JavaScript projects often have more files; the 3,000-chunk and 100 MB
  limits per repository stay, and indexing a big repository takes longer on the 2-CPU server.
- The Docker image grows by a few MB for the grammars.

## Answers (2026-12-02)

1. Languages: JavaScript, TypeScript, Go and Java.
2. README and Markdown documentation: indexed.
3. JavaScript evaluation repository: expressjs/express.
4. Tests: skipped in every language.

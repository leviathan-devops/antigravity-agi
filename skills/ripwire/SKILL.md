---
name: ripwire
description: >
  Structural code map, call graph, blast radius, task lens, and post-edit quality gate via the first-class Antigravity ripwire MCP server (sibling to bash and grep). Use whenever orienting in a repo, asking who calls X, checking blast radius, planning an edit, mapping stack traces, checking doc drift, running post-edit quality_delta/edit_check, or re-anchoring after compaction.
---

# ripwire — Antigravity First-Class Code Navigation MCP

**Announce:** Using ripwire skill. Call the `ripwire` MCP tools directly—do not shell out to the `ripwire` binary or run blind `rg`/`grep` sweeps for structural questions.

## Core Laws

1. **First-class member of `code-search-triad`**: Pair all three engines as equal siblings — `opengrok` (`:18080`) owns macro multi-repo Lucene symbol/definition search across all 13 indexed repos, `ripgrep` (`rg` / `agy-fast_fast:batch_search`) owns live disk literal/regex ground truth and config/leak sweeps, and `ripwire` owns per-repo AST structure, call graphs, blast radius, and post-edit contract checks.
2. **One call answers the question**: Do not follow a successful `explore`, `for`, or `find_referencing_symbols` call with redundant `rg` sweeps for the same symbols.
3. **Counts are floors**: `calledBy` and `uses` counts carry `counts_floor=true` and `declined_calls`. Zero means none statically resolved—never "none exists."
4. **Budget discipline**: Start `explore` / `for` at `budget_tokens=3000`. Raise only when truncation/completeness gauges indicate missing context.
5. **Post-compaction re-anchor**: After context compaction, call `explore(path=..., task=...)` or `analyze(path=...)` first before reading files or making edits.

## Antigravity `ripwire` MCP Tool Map

| Question / Intent | `ripwire` MCP Tool | Key Arguments |
|---|---|---|
| Orient cold in repo or subdir | `analyze` | `path` (or `paths`), `legend` |
| One-call task orientation (ranked hits + bodies + 1-hop callers) | `explore` | `path`, `task`, `budget_tokens` |
| Signatures-only task inventory | `for` | `path`, `task`, `budget_tokens` |
| 1-hop symbol neighborhood (def + callers + callees + `fetch_body` handles) | `find_symbol` | `path`, `symbol` (name or `@FILE:LINE`) |
| Direct 1-hop callers | `find_referencing_symbols` | `path`, `symbol`, `limit`, `offset` |
| Full transitive blast radius ("is it safe to change X?") | `impact` | `path`, `symbol` |
| Static read/write/import/extends sites | `uses` | `path`, `symbol` |
| Fetch exact source body of a symbol | `fetch_body` | `path`, `handle`, `start_line`, `end_line` |
| Shortest directed call path A → B | `path_between` | `path`, `from`, `to` |
| Minimal subgraph connecting 2..16 symbols | `connect` | `path`, `symbols`, `radius` |
| Interface + all implementors | `lego` | `path`, `type` |
| Best-in-class existing code example before writing new code | `exemplar` | `path`, `kind`, `task` |
| Historical co-change partners | `cochange` | `path`, `file` |
| Map stack trace / compiler error to innermost definitions | `from_trace` | `path`, `trace`, `budget_tokens` |
| Diff blast radius, tests to run, forgotten co-changes | `situational_awareness` | `path`, `diff` / `files` |
| Did my edit break signature/publicness contract? | `edit_check` | `path`, `symbol`, `new_body` |
| Did my change introduce new code-quality debt vs HEAD? | `quality_delta` | `path` |
| Verify markdown doc anchors against real code | `doc_drift` | `path` |
| Docs mentioning a code symbol | `mentions` | `path`, `symbol` |
| Relevant markdown plans/notes in full | `memory_recall` | `path`, `task`, `budget_tokens` |
| Intra-procedural def-use slice of a variable | `slice` | `path`, `symbol`, `var` |
| Feature flags / dark code | `flags` | `path`, `symbol` |
| Find symbol across git branches / divergent work | `whereis` / `stray_content` | `path`, `symbol` |
| One-turn multi-query sweep (up to 16 read queries) | `batch` | `path`, `queries` |
| Symbol-scoped surgical edits | `replace_symbol_body` / `insert_before_symbol` / `insert_after_symbol` | `path`, `symbol`, `file`, `new_body`/`text`, `post_check` |
| Trigram literal search annotated with enclosing symbol | `grep` | `path`, `pattern`, `in` |

## Reflex Replacement Table

| Old Habit | First-Class Replacement |
|---|---|
| Read a whole file for one function | `find_symbol` → `fetch_body(handle=...)` |
| Read 5 files to learn a flow | `explore(path=..., task=..., budget_tokens=3000)` |
| `rg SymbolName` to find callers | `find_referencing_symbols` + `impact` |
| `rg` a concept ("where do we retry") | `for(path=..., task="retry logic")` |
| Paste stack trace & manually hunt files | `from_trace(path=..., trace=...)` |
| `git diff` alone to judge risk | `situational_awareness` + `quality_delta` + `edit_check` |

## Supported Languages (24 Tree-Sitter Grammars)
C++, C, ObjC/ObjC++, Metal, CUDA, Rust, Go, Swift, Python, TypeScript, JavaScript, Java, Ruby, PHP, Lua, Elixir, Dart, Kotlin, Bash, C#, JSON, TOML, YAML, Markdown. Unsupported languages yield a thin map—fall back to `grep` + `read_file` without claiming the repo is empty.

## Post-Edit Verification Loop
After every substantive code edit:
1. Run `edit_check(path=..., symbol=...)` on modified public/shared symbols.
2. Run `quality_delta(path=...)` to catch newly introduced debt.
3. Run `situational_awareness(path=...)` to identify affected tests and forgotten co-change partners.
4. Run the real test suite and build.

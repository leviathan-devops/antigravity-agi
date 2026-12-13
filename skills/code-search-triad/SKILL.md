---
name: code-search-triad
description: >-
  First-class routing playbook for the 3-engine code-intelligence triad:
  opengrok (multi-repo Lucene catalog on :18080), ripgrep/rg (live disk
  literal/regex truth), and ripwire (per-repo AST call graph & blast radius).
  Use before any codebase search, cross-repo audit, refactor, or blast-report
  to pick the right engine on turn 1 and compose them without wasted sweeps.
---

# Code-Search Triad — `opengrok` vs `ripgrep` (`rg`) vs `ripwire`

Treat all three engines as equal first-class siblings. Pick the right engine on turn 1 instead of defaulting everything to `ripwire` or blind shell greps.

## 1. Turn-1 Decision Matrix

| Question Shape | First-Class Engine | Exact Antigravity Entrypoint | Why Not the Others? |
| :--- | :--- | :--- | :--- |
| "Where across ALL 13 repos is `X` defined, referenced, or changed in git history?" | **`opengrok`** | `opengrok(op="search", def|symbol|full="X")` | `rg` is slow/noisy across 13 repos; `ripwire` is single-repo |
| "Does literal string, path, config key, or error token exist on disk RIGHT NOW?" | **`ripgrep` (`rg`)** | `agy-fast_fast:batch_search` (for `>=2` queries) or `rg -n` | `opengrok` lags unsaved edits; `ripwire` skips non-AST config/leak sweeps |
| "Who calls `X`? What breaks if I edit `X`? How does flow A -> B work?" | **`ripwire`** | `explore`, `find_symbol`, `impact`, `path_between`, `edit_check` | `rg` & `opengrok` are call-graph blind and cannot verify signature safety |
| "Verify 0 remaining legacy references after a rename or decoupling" | **`rg` + `ripwire`** | `batch_search(outputMode="files_with_matches")` + `ripwire:edit_check` | `rg` catches comments/YAML/JSON/MD; `ripwire` proves AST call parity |

## 2. Canonical Multi-Engine Workflows

- **Cross-Repo Blast Report:** `opengrok(op="projects")` -> `opengrok(op="search", def|full=...)` across all 13 mirrored repos -> `batch_search` / `rg -l` on live unindexed runtime configs -> `ripwire:impact` on every modified symbol.
- **Targeted Refactor in 1 Repo:** `ripwire:explore` -> `ripwire:impact` -> edit -> `ripwire:edit_check` + `ripwire:quality_delta` -> `rg` zero-leak sweep for old symbol/path strings.
- **Stack Trace / Bug Triage:** `ripwire:from_trace` (maps frames to innermost defs) -> `rg -F "<exact error string>"` (finds log emitters & configs) -> `opengrok(op="search", full="<token>")` (checks sibling repos for the same bug pattern).

## 3. High-Leverage `ripgrep` (`rg`) Patterns

- Pack `>=2` queries into ONE `agy-fast_fast:batch_search` call (cuts cloud safety-review latency to `1/N`).
- Start broad sweeps with `-l` (`--files-with-matches`) or `-c` (`--count`) before dumping content lines.
- Use `-F` (`--fixed-strings`) for literal error codes, URLs, JSON keys, and file paths so regex metacharacters never misfire.
- Scope tightly with `-g '*.{ts,py}'`, `-g '!node_modules/**'`, `-t py`, or `-U` for multiline patterns.
- `rg` respects `.gitignore` by default — pass `--no-ignore` or `-uu` when auditing gitignored state or config directories.

## 4. Honest-Miss & Freshness Guardrails (Never Trust a Blind `0`)

- **`opengrok` `0` hits:** Confirm the repo is in `opengrok(op="projects")` AND synced after recent edits (`~/.omp/agent/opengrok/sync-workspace-projects.sh`). Never treat a stale index `0` as proof a symbol does not exist.
- **`rg` `0` hits:** Check whether `.gitignore`, hidden dotfiles (`--hidden`), or binary/symlink skips hid the file.
- **`ripwire` `0` callers:** Always check `counts_floor=1`, `graph_ambiguous=`, and `graph_unresolved=` — dynamic dispatch or unsupported languages require pairing with `rg`.

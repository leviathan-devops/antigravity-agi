---
name: opengrok
description: "Macro cross-project Lucene xref/search via the live local OpenGrok appliance (`opengrok` MCP on `127.0.0.1:18080`, 13 indexed repos). Use FIRST when searching definitions, symbols, full-text mentions, history, or blame across multi-repo forests. Pair with `rg` for live unsaved disk truth and `ripwire` for per-repo AST call graphs/blast radius (see `code-search-triad`)."
---

# OpenGrok (`opengrok` MCP) — Macro Cross-Project Code Catalog

Part of the **Three-Engine Code-Intelligence Triad** (`code-search-triad`): `opengrok` (macro multi-repo Lucene) + `ripgrep` (`rg`, live disk truth) + `ripwire` (per-repo AST call graph).

## 1. Engine Routing (Do Not Conflate Layers)
- **`opengrok` (Macro Catalog, `127.0.0.1:18080`):** Definitions (`def`), symbol mentions (`symbol`), full-text search (`full`), file contents (`content`), definitions list (`defs`), commit history (`history`), and blame (`annotation`) across all **13** projects mirrored into `/opengrok/src`.
- **`ripgrep` (`rg` / `agy-fast_fast:batch_search`, Live Disk Truth):** Exact literal/regex scans on live unsaved working trees, unindexed dotfiles/configs, JSON/YAML/Markdown, and zero-leak audits.
- **`ripwire` (Micro AST Call Graph):** Who calls `X`, callees, transitive blast radius (`impact`), task orientation (`explore`/`for`), stack traces (`from_trace`), and post-edit `edit_check`/`quality_delta` inside a single repository.

## 2. Standing 13-Project Index Roster (`omp-opengrok`, `-Xmx768m` / `1.5 GiB` cap)
1. **Active Core Repos (6):** `omp-src`, `epoch-seal`, `semantica-common-sense`, `antigravity-intercom`, `antigravity-agi`, `tencentdb-memory-core`
2. **Factory & Skill Repos (7):** `production-factory-jfm`, `production-factory-reports`, `production-factory-upper`, `code-retrieval`, `skill-code-retrieval`, `skill-opengrok`, `skill-ripwire`

## 3. Quick Usage
- Check health + mounted projects: `opengrok(op="ping")` or `opengrok(op="projects")`
- Find symbol definition across all 13 projects: `opengrok(op="search", def="SymbolName", maxresults=20)`
- Full-text cross-project search: `opengrok(op="search", full="token", projects="omp-src")`
- Read file defs / history / blame: `opengrok(op="defs"|"history"|"annotation"|"content", path="/<project>/<relpath>")`

## 4. Refreshing Mirrors & Honest Miss Rule
- OpenGrok indexes read-only `rsync` mirrors (secrets, `.env*`, `*.key`, `*.sqlite`, `node_modules`, `.git`, `dist` excluded) updated every `120m`.
- After major cross-repo edits, refresh immediately via:
  ```bash
  bash ~/.omp/agent/opengrok/sync-workspace-projects.sh
  ```
- **Honest Miss Rule:** Always verify `opengrok(op="projects")` before trusting a `0` hit. If a repo is not mounted or has unsaved local edits since the last sync, switch to `rg` or `ripwire` — never treat a stale index `0` as proof a symbol does not exist.

---
name: opengrok
description: "Macro cross-project Lucene xref/search via the live local OpenGrok appliance (`opengrok` MCP on `127.0.0.1:18080`). Use when searching definitions, symbols, full-text mentions, history, or blame across indexed multi-repo forests. Pair with `ripwire` for per-repo call graphs/blast radius and native `grep` for exact literal line matches."
---

# OpenGrok (`opengrok` MCP) — Macro Cross-Project Code Catalog

## Engine Routing (Do Not Conflate Layers)
- **`opengrok` (Macro Catalog, `127.0.0.1:18080`):** Definitions (`def`), symbol mentions (`symbol`), full-text search (`full`), file contents (`content`), definitions list (`defs`), commit history (`history`), and blame (`annotation`) across all projects mounted in the standing OpenGrok index.
- **`ripwire` (Micro Call Graph):** Who calls `X`, callees, blast radius (`impact`), task packing (`for`), and post-edit `quality_delta` inside a single repository.
- **Native `grep` / `batch_search` (Line Scanner):** Exact error strings, config keys, or trees not mounted in OpenGrok.

## Quick Usage
- Check health + mounted projects: `opengrok(op="ping")` or `opengrok(op="projects")`
- Find symbol definition across indexed projects: `opengrok(op="search", def="SymbolName", maxresults=20)`
- Full-text cross-project search: `opengrok(op="search", full="token", projects="project-name")`
- Read file defs / history / blame: `opengrok(op="defs"|"history"|"annotation"|"content", path="/<project>/<relpath>")`

## Honest Miss Rule
OpenGrok only sees trees mounted under `/opengrok/src` (`opengrok(op="projects")`). If a repo is not in that project list, say so explicitly and use `ripwire` or `grep` — never treat 0 OpenGrok hits on an unindexed repo as proof that a symbol does not exist.

---
name: tdai-memory-rsi
description: >
  Operate the isolated Antigravity TencentDB Agent Memory (antigravity-swe) and Recursive Self-Improvement (RSI) loop: cross-session recall, workspace pulse conflict checks, symbolic CanvasGraph checkpointing before compaction, hot-context offload retrieval, and distilling solved bugs/patterns into LLM-Wiki and reusable Skills.
---

# TencentDB Agent Memory & Anti-Slop RSI Runbook

**Announce:** Using tdai-memory-rsi skill.

## Architecture & Isolation
- Backend: `tdai-memory-core` (`http://127.0.0.1:8420`, local SQLite + `nomic-embed` vector store + background L1/L2/L3 distiller) paired with a local WAL SQLite FTS5 Knowledge Card catalog at `~/.gemini/config/state/tdai-kb-catalog.sqlite`.
- Profile: `~/.gemini/config/tdai-identity.json` (isolated `antigravity-swe` team, agent, and workspace task—zero pollution with other harnesses).
- Lifecycle Hooks (active via plugin `antigravity-swe-core`):
  - `SessionStart`: injects L3 persona, latest `[AGY-CHECKPOINT]`, and recent cross-session `[AGY-PULSE]` activity.
  - `PreInvocation`: detects context compaction checkpoints in `transcript.jsonl` and injects a 1-turn post-compaction recovery directive with offloaded output pointers.
  - `PostToolUse`: archives >8,000-char (~2,000-token) tool outputs to TencentDB L0 under `[AGY-OFFLOAD]` so raw logs survive context clearing/compaction.
  - `Stop`: flushes compact cross-session `[AGY-PULSE]` (branch, workspace, modified files) on substantive turns.

## Mandatory Workflows

### 1. Start of Task / Domain Jargon Lookup / Cross-Session Check
- Call `tdai_kb_lookup(query="<terms or operator sentence>", limit=10)` FIRST whenever internal projects, compilers, kernels, bibles, or tools are mentioned — it decomposes multi-term queries across the exact FTS5 catalog AND TencentDB semantic L0/L1/L2 vectors to return file-anchored cards.
- Call `tdai_kb_catalog(project="")` to inspect ingested project coverage; use `tdai_kb_card_upsert(card_id, project, category, title, keywords, summary, details, paths)` to persist dense, taxonomy-tagged subsystem cards (600-1800 chars, zero raw dumps, zero secrets).
- Call `tdai_recall(query="<subsystem or bug>", limit=8)` to load prior decisions, root causes, and wiki entries.
- Call `tdai_workspace_pulse(limit=8)` before editing shared files to confirm no parallel session/worktree is editing them.

### 2. Pre-Compaction & Milestone Checkpointing
Before `/compact`, handoff, or switching phases, call `tdai_checkpoint` with:
- `objective`: exact mission and acceptance criteria.
- `canvas_graph`: compact Mermaid state diagram (`flowchart LR`) of completed, active, and blocked nodes.
- `state`: measured runtime/build/test status.
- `decisions`: architectural rulings made so far.
- `modified_files`: exact relative/absolute paths touched.
- `open_bugs`: unresolved failures and hypotheses.

### 3. Post-Compaction Recovery
On the first turn after compaction:
1. Call `tdai_recall` / `tdai_workspace_pulse` + `tdai_offload_get(ref_id_or_query=...)` for any archived verbose build/test logs.
2. Immediately re-anchor code structure with `ripwire` (`explore`/`analyze`) and `graphify` (`query_graph`).

### 4. Anti-Slop RSI Loop (Distill, Don't Bloat)
When a non-trivial bug is solved, a complex workflow succeeds, or the operator corrects an assumption:
1. Persist atomic root cause/contract via `tdai_store_fact(title=..., text=..., tags=...)`.
2. Update durable architecture knowledge via `tdai_knowledge_upsert(title=..., content=..., tags=...)`.
3. If the pattern is reusable across sessions/repos, publish it via `tdai_skill_publish(name=..., description=..., content=...)` AND run `/learn` to propose a clean diff to existing local rules/skills (never duplicate).
4. **Secret Law**: Never store API keys, tokens, passwords, or auth headers—paths and fingerprints only.

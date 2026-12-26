---
name: update-journal
description: Maintain a durable Agent RSI & cross-ticket macro journal thread (`antigravity/jarvis-tentacle-<N>-context`, "Jarvis Tentacle #N's Durable Context") for persistent Kraken tentacles and primary agents. Modeled off `/update-build-log` with pre-compaction EpochSeal flush hooks and 48h-72h idle-triggered (`>=2h` inactive) empirical bloat-threshold (`>=120 KB / ~32K tok` or `>=40 entries`) distillation into each tentacle's dedicated Brain-1 TDAI agent inside `Jarvis discord kraken CNS` (`team-x090sbkixx`) so threads never bloat.
---

# Update Journal — Persistent Tentacle Durable Context & RSI Journal (`/update-journal`)

> Modeled off `/update-build-log`, scoped to a single persistent agent's **cross-ticket / cross-project durable memory & Recursive Self-Improvement (RSI)** rather than one repo build log.

## 1. Per-Tentacle Durable Topology (`Tentacle #1` .. `Tentacle #8`)

Every persistent Kraken tentacle owns **three linked durability planes**:
1. **Dedicated Brain-1 TDAI Agent (`team-x090sbkixx` — `Jarvis discord kraken CNS`):** `Tentacle #<N>` — fast hot/warm semantic recall & distilled weekly facts.
2. **Dedicated Brain-3 Macro Journal (`antigravity/jarvis-tentacle-<N>-context`):** `"Jarvis Tentacle #N's Durable Context"` with 6 exact micro-threads:
   - `micro/active-ownership` — **SNAPSHOT:** Current projects, repos, Discord channels, and open tickets owned by Tentacle `#N` (used directly by Paragon Mecha Brain `:8090` Stage-1 Semantic Relevance routing!).
   - `micro/ticket-ledger` — **LEDGER:** Concise 3-line outcome cards (`WHAT / HOW / WHY / files`) for every ticket resolved by Tentacle `#N`.
   - `micro/rsi-lessons` — **LEDGER:** Root-cause patterns, failure antidotes, and reusable heuristics discovered across tickets (domain-stripped `impulse_root` fixes).
   - `micro/decisions` — **LEDGER:** Verbatim operator rulings and calibrated invariants scoped to Tentacle `#N`'s workstreams.
   - `micro/pre-compaction-flushes` — **LEDGER:** Automatic EpochSeal pre-compaction checkpoints (`active_tickets`, `open_threads`, `key_anchors`, `next_actions`) flushed before every compaction cycle.
   - `micro/distillation-receipts` — **LEDGER:** Weekly mechanical distillation receipts (`entries_distilled`, `tdai_ids`, `pruned_chars`).
3. **Dedicated Workspace Folder:** `/home/leviathan/JARVIS_WORKSPACE/Shared_Workspace/JARVIS_DISCORD/tentacles/tentacle-<N>/`.

## 2. Mandatory Execution Workflow

1. **Before Compaction (EpochSeal Cycle):** Flush a structured delta to `micro/pre-compaction-flushes` (or stage into Tentacle `#N`'s dedicated TDAI agent if running in an autonomous turn without explicit Threads write gate) and refresh `micro/active-ownership` so Paragon Mecha Brain always routes related follow-ups back to Tentacle `#N`.
2. **After Resolving Any Non-Trivial Ticket:** Append a concise 3-line `WHAT / HOW / WHY` outcome card to `micro/ticket-ledger` and write the corresponding semantic summary into Tentacle `#N`'s dedicated TDAI agent (`jarvis_kraken_cloud_pool.py` / `jarvis_kraken_cns.py`).
3. **48h–72h Idle-Triggered Bloat-Threshold Distillation (`jarvis-tentacle-weekly-distill.timer` / `jarvis_tentacle_idle_distill.py`, checked every 2h in pure code — 0 LLM cost when skipped):** Fires distillation into Tentacle `#N`'s dedicated Brain-1 TDAI agent (`team-x090sbkixx`) ONLY when ALL 3 empirical gates hold:
   - **Bloat Gate (measured from host `store.sqlite` for `512K` Cloud windows):** `>= 120 KB` (`~32K` tokens, `6.2%` of `512K`) OR `>= 40` undistilled entries (host median = `~3.5 KB`/entry; above `~120 KB` causes recall dilution/derailment).
   - **Idle Gate:** Tentacle `#N` is `IDLE` AND inactive `>= 2 hours` (zero mid-work disruption).
   - **Cadence Gate:** `>= 48h` since last distill (hits first 2h-idle window inside `48–72h`).
   - Preserves the **newest 10 entries (`~9K` tok)** hot while advancing persisted watermarks (`tentacle-distill-state.json`).

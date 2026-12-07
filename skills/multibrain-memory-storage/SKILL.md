---
name: multibrain-memory-storage
description: >
  [v3.0 Canonical Entrypoint — supersedes three-brain-memory-storage & two-brain-memory-storage] Extensible Multi-Brain Memory & Context Architecture (5 active non-overlapping planes): CPU Cache (volatile context window), Brain 1 Durable Memory / Hot RAM (tencentdb-memory :8420/:8421 + tencentdb-studio + epochseal-continuity MPSE), Brain 2 Durable Knowledge / Dense Canonical SSD (Ars Umbris isolated graphs + ars-umbris-studio), Brain 3 Durable Facts & Macro Hub (Threads store.sqlite -> GDrive + 19-micro-thread <project>-build-log + jarvis-cortex 5-graph thread cards), Brain 4 Durable Context / Active Immune System (Semantica v0.8.0 + semantica-common-sense SCS + semantica-studio + PROVISIONAL->SEALED->OVERRIDDEN FSM), and Plane 5 Structural Codebase Graph (Graphify multi-snapshot CODEBASE_GRAPHS/<project> + graphify-studio + ripwire + opengrok). Enforces CLONING_AU_TO_TDAI_FORBIDDEN, ONE_WAY_THREADS_TO_TDAI, W2_STAYS_IN_RAM, SEMANTICA_PINNED_DECISION_LOCKED, and HARD_FAIL_OVER_FALLBACK_SLOP. Use before persisting ANY memory, decision, lesson, fact, build-log delta, or knowledge/context/codebase graph entry.
---

# Multi-Brain Memory & Context Storage (`multibrain-memory-storage` · v3.0)

> **Extensible Multi-Brain Naming:** Canonical slash-command entrypoint (`/multibrain-memory-storage`) superseding `/three-brain-memory-storage` and `/two-brain-memory-storage` (both retained as thin compatibility pointers). Designed so future specialized cognitive planes plug into the topology cleanly without renaming or cross-contaminating existing brains.

**Announce:** Using `multibrain-memory-storage` (v3.0 Five-Plane Multi-Brain Runtime) skill.

---

## 1. The Five Non-Overlapping Cognitive Planes + Volatile CPU Cache

Every agent's default lazy reflex is to dump memory, canon, journal history, decision logic, and code structure into one blob or clone identical cards across stores. **That is explicitly forbidden.** Each plane answers a distinct cognitive question with strict boundaries:

```text
┌────────────────────────────────────────────────────────────────────────┐
│  CPU CACHE: Active Context Window (Volatile; W1 noise dies @ compact)  │
│  Live reasoning tokens. Pre-compact EpochSeal/tdai_checkpoint flushes  │
│  ALL W2 active state into Brain 1 BEFORE compaction — zero work lost.  │
└──────────────┬──────────────────────────────────────────┬──────────────┘
               │ Flush W2 pre-compact (NEVER W1)          │ Log WHY live
               ▼                                          ▼
┌─────────────────────────────────────┐ ┌────────────────────────────────┐
│ BRAIN 1 — DURABLE MEMORY (Hot RAM)  │ │ BRAIN 4 — DURABLE CONTEXT      │
│ TencentDB (:8420/:8421)             │ │ Semantica v0.8.0 (Swap Cache)  │
│ UI: tencentdb-studio                │ │ UI: semantica-studio           │
│ Question: WHAT is happening & HOW   │ │ Question: WHY + Anti-Regression│
│ Write: Agent-writable (W2 30d TTL,  │ │ Write: Agent-writable append   │
│   <=25L reflexes + deep_ref, CSAs,  │ │   (PROVISIONAL <=6h same-sess) │
│   CanvasGraph, [STAGED-BUILD-LOG])  │ │   -> Stop Audit -> SEALED LOCK │
└──────────┬──────────────────▲───────┘ └───────────────┬────────────────┘
           │ deep_ref esc.    │ 1-way SHA-256           │ Hard Pre-Commit
           │ (ZERO cloning!)  │ (Threads -> TDAI ONLY!) │ Git-Diff Gate
           ▼                  │                         ▼
┌─────────────────────────────┴───────┐ ┌────────────────────────────────┐
│ BRAIN 2 — DURABLE KNOWLEDGE (SSD)   │ │ PLANE 5 — STRUCTURAL CODEBASE  │
│ Ars Umbris (au-engine isolated)     │ │ Graphify v0.9.51 Multi-Snap +  │
│ UI: ars-umbris-studio               │ │ Ripwire AST + OpenGrok (:18080)│
│ Question: WHAT the domain/system IS │ │ UI: graphify-studio            │
│ Write: USER-GATED (5/day mailbox)   │ │ Question: WHAT code DOES at SHA│
│ Holds: W5-W3 Domain Canons +        │ │ Store: CODEBASE_GRAPHS/<p>/    │
│   Operator_Profile verbatim episodes│ │   {baseline,working-src,<sha>} │
└─────────────────────────────────────┘ └────────────────────────────────┘
                              ▲
                              │ Pinned 5-Graph Gateway (`thread_objects`)
┌─────────────────────────────┴──────────────────────────────────────────┐
│ BRAIN 3 — DURABLE FACTS & MACRO HUB (Shared Cloud Journal)             │
│ Threads (`threads/store.sqlite` -> GDrive `THREADS/antigravity/`)      │
│ UI: `jarvis-cortex` (Top-of-card pinned 1-click links to ALL 5 graphs) │
│ Question: WHAT happened chronologically + Project Master Entrypoint    │
│ Write: STRICTLY USER-GATED (antigravity-journal + 19-micro build-log)  │
└────────────────────────────────────────────────────────────────────────┘
```

| Plane / Brain | Runtime & Native Plugin | Core Question | Write Authority | What Belongs Here | What Is FORBIDDEN Here |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CPU Cache** | Active Context Window | *Now (ephemeral)* | Autonomous | Live reasoning tokens; pre-compact flush of `W2` to Brain 1; `W1` raw noise dies at compact | Dropping active `W2` work at compaction OR persisting `W1` noise |
| **Brain 1 — Durable Memory** | **TencentDB** (`:8420/:8421` · `tdai-memory` · `tencentdb-studio`) | **WHAT is happening & HOW right now** | **Agent-writable** (subagents `<=3` facts `<=1,800`c/session) | Active `W2` thought loops (`30d TTL`), `<=25`L scenario reflexes + `deep_ref`, CSAs, rolling `CanvasGraph` checkpoints, `[STAGED-BUILD-LOG:...]` mid-wave deltas, workspace pulse | Verbatim clones of Ars Umbris essays; full decision trees; raw multi-KB logs (`>8,000`c -> `tdai_offload_store`); secrets |
| **Brain 2 — Durable Knowledge** | **Ars Umbris** (`au-engine` isolated graphs · `ars-umbris-studio`) | **WHAT the domain/system IS** | **STRICTLY USER-GATED** (`au_propose_append` `5/day` cap or explicit canon build) | Dense `W5–W3` ground truth: `Operator_Profile` axioms & verbatim `op-episode` case studies; domain physics & laws (`example-app`, `JESL`, `AetherCircuit`, `AetherMachine`, `MPSE`, etc.) with resolved `[[wikilinks]]` | Ephemeral `W1/W2` sprints, uncorroborated guesses, cloned RAM cards, dangling wikilinks |
| **Brain 3 — Durable Facts & Hub** | **Threads + Jarvis Cortex** (`store.sqlite` -> GDrive · `threads-manager` · `jarvis-cortex`) | **WHAT happened chronologically + Primary Hub** | **STRICTLY USER-GATED** (`THREADS_USER_GATE_REFUSED` without operator auth) | Watermarked `antigravity-journal` durable facts, 19-micro-thread `<project>-build-log` (`/update-build-log`), and **pinned top-of-card `thread_objects` (`kind='graph-bridge'`)** linking every project's 5 graphs | Un-authorized writes, writes to frozen historical Aether threads (`THREADS/omp/`, `THREADS/mimocode/`), mirroring TencentDB backwards into Threads |
| **Brain 4 — Durable Context** | **Semantica v0.8.0** (`semantica-context` MCP · `semantica-studio` · `Workspace/CONTEXT_GRAPHS/<project>/`) | **WHY every decision was made (Anti-Regression & `/learn` Oracle)** | **Agent-writable append** (`PROVISIONAL` same-session refineable `<=3–6h` grace window) -> **Stop-hook grounded audit -> `SEALED` HARD LOCK** | First-class `Decision` nodes, reasoning chains, rejected alternatives (`D-105: why REACH_MM=False`), machine-checkable `bound_symbols` + `invariant_expr`, causal edges (`CAUSED`, `PRECEDENT_FOR`, `FORBIDS`, `OVERRIDES`), W3C `PROV-O` receipts, distilled `/learn` lessons | Silent mutation/deletion of `SEALED` or foreign-session nodes (`SEMANTICA_PINNED_DECISION_LOCKED`); un-namespaced cross-project nodes (`SEMANTICA_PROJECT_REQUIRED`); ungrounded filler/slop |
| **Plane 5 — Structural Codebase** | **Graphify v0.9.51** (`graphify` MCP · `graphify-studio` · `CODEBASE_GRAPHS/<project>/`) + **Ripwire** + **OpenGrok** (`:18080`) | **WHAT the code actually does at commit X** | Read-only / snapshot-built (`graphify_snapshot_ctl.py`) | Multi-snapshot codebase graphs (`baseline-*`, `working-src`, on-demand `commits/<sha>`), interactive `graph.html` / `callflow.html` / `GRAPH_TREE.html`, live AST/call-graph blast radius, **Graph-vs-Graph diffs** cross-referenced against Semantica & Ars Umbris | Trusting `0` hits without verifying scope + freshness + known-positive control (`GRAPHIFY_SUBSTRATE_STALE`) |

---

## 2. Immutable Multi-Brain Dataflow & Governance Laws

1. **`CLONING_AU_TO_TDAI_FORBIDDEN`:** Never clone dense Ars Umbris cards verbatim into TencentDB. Brain 2 holds the 100–300L canon; Brain 1 holds only a `<=25`L conscious reflex + `deep_ref`.
2. **`ONE_WAY_THREADS_TO_TDAI`:** `Threads -> TencentDB` (1-way SHA-256 dedup) ONLY. Never mirror TencentDB backwards into Threads.
3. **`W2_STAYS_IN_RAM` & `W1_DIES_AT_COMPACT`:** Flush `W2` working loops pre-compact to Brain 1; never pollute Brain 2 SSD or Brain 4 Semantica with raw `W1` noise.
4. **`SEMANTICA_PROJECT_ISOLATION`:** Every Semantica MCP call MUST specify `project` (`Workspace/CONTEXT_GRAPHS/<project>/context_graph.json`). Omitted `project` refuses loudly (`SEMANTICA_PROJECT_REQUIRED`).
5. **`SEMANTICA_PROVISIONAL_TO_SEALED_LOCK`:**
   - New build decisions enter as `PROVISIONAL` (`creator_session`, `grace_window = 3–6h`, default `6h`). Same-session refinement is allowed in place while `PROVISIONAL` and within grace window.
   - End-of-build Stop-hook review (`scs_stop_auditor.py` in `semantica-common-sense`: Pass 1 deterministic file/AST/receipt grounding + Pass 2 batched `:8090` Paragon audit checking slop and contradictions) graduates verified nodes to `SEALED`.
   - `SEALED` and foreign-session nodes are **hard-locked** (`SEMANTICA_PINNED_DECISION_LOCKED`): changes MUST go through `override_decision()` creating a new node + immutable `OVERRIDES` causal edge + evidence receipt.
6. **`HARD_PRECOMMIT_REGRESSION_GATE`:** `scs_git_gate.py` cross-references staged `git diff` + `Graphify` 1-hop AST callers against `SEALED` Semantica invariants and **hard-blocks (`exit 1`)** any unaddressed contradiction (zero advisory-only fallback slop).
7. **`NEVER_READ_ZERO_AS_ANSWER`:** Before trusting any `0` from Graphify, Ripwire, Semantica, TencentDB, or Ars Umbris, verify store scope, build freshness, and a known-positive control (`> 0`).
8. **`FIVE_GRAPH_THREAD_HUB`:** Every active project macro thread carries `thread_objects` (`kind='graph-bridge'`) pinned at the top of its `jarvis-cortex` card linking `Ars Umbris`, `Semantica`, `TencentDB`, `Graphify`, and `Ripwire`.

---

## 3. W5–W1 Hierarchical Memory Weighting & Routing

| Tier | Weight | Relevance | Target Brain(s) | Lifecycle / Decay | Examples |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`W5` · Axiom** | `96–100` | `0.98–1.00` | **Brain 2 AU SSD** (canon) + **Brain 4 Semantica** (`SEALED` governing decision if architectural) + **Brain 1 TDAI** (`<=25`L reflex + `deep_ref`) | `immutable_canon` | Multi-Brain architecture, `BUILD-X-NOT-Y`, Hard-Fail Over Fallback Slop, example-project non-circular E1/E2/E3 physics |
| **`W4` · Invariant / Ruling** | `85–95` | `0.90–0.97` | **Brain 4 Semantica** (`SEALED` with `bound_symbols` + `invariant_expr`) + **Brain 2 AU SSD** (domain law) + **Brain 1 TDAI** (`<=25`L reflex) | `hard_locked` (override via `OVERRIDES` edge only) | `PV-DEC-D105` (`REACH_MM=False`), separate `GAP IN-FILL` draw budget, E3/E4 firewall, RFC 6455 `/__agy/ws` zero-SSE sidecar law |
| **`W3` · Protocol / Lesson / Milestone** | `70–84` | `0.80–0.89` | **Brain 4 Semantica** (`PROVISIONAL -> SEALED` reasoning/lesson) + **Brain 3 Threads** (`<project>-build-log` / durable facts -> 1-way TDAI) + **Brain 2 AU** (verbatim episodes) | `sealed_evidence` | Solved root-cause lessons (`/learn`), audited wave milestones, verbatim `op-episode` case studies |
| **`W2` · Active Working Context** | `45–69` | `0.65–0.79` | **Brain 1 TDAI Hot RAM ONLY** (flushed pre-compact; never SSD) | `ttl_30d` / Heat-Score GC | Active sprint loops, rolling `tdai_checkpoint`, `[STAGED-BUILD-LOG:...]` deltas awaiting Brain 3 flush |
| **`W1` · Disposable Noise** | `10–44` | `< 0.65` | **CPU Cache ONLY** | Flush @ compaction | Raw multi-KB stdout logs (`[AGY-OFFLOAD]`), intermediate greps, typos |

---

## 4. The 5-Step Retrieval & Multi-Graph Audit Reflex

1. **Step 1 — Brain 1 Hot RAM (`<200` tokens):** `tdai_recall` / `tdai_kb_lookup` / `tdai_workspace_pulse` for active `W2` loops, `DO/NEVER` reflexes, CSAs, and staged deltas.
2. **Step 2 — Brain 4 Semantica Context Graph (`WHY` Check BEFORE Editing):** Query `semantica_query_decisions(project=...)` / `semantica_find_precedents(project=...)` on target files/symbols to surface every `SEALED` decision, rejected alternative, and invariant BEFORE touching code.
3. **Step 3 — Brain 2 Ars Umbris SSD (`deep_ref` Escalation):** Follow `deep_ref` (`au_search` / `au_read_card` / `au_neighbors`) for dense domain physics, governing laws, and verbatim operator episodes.
4. **Step 4 — Brain 3 Threads & Jarvis Cortex (Chronological History & 5-Graph Hub):** Read `threads_get_durable_facts` / `threads_micro_read` on `<project>-build-log` or inspect the macro thread's pinned 5-graph bridge bar in `jarvis-cortex`.
5. **Step 5 — Plane 5 Structural Codebase Plane (Live Code Reality & Graph-vs-Graph Audit):** Query live `ripwire` + fresh `graphify` snapshots (`working-src` vs `baseline-*` via `graphify-studio` diff API) and cross-reference against Semantica (`WHY`) and Ars Umbris (`CANON`). Never trust `0` without positive control.

---

## 5. Extension Protocol (Adding Brain N+1 in Future)

Any future cognitive substrate plugs into `multibrain-memory-storage` cleanly by declaring:
1. Its exclusive cognitive question (zero overlap with Brains 1–4 and Plane 5),
2. Its isolated per-project storage root under `Workspace/<SUBSTRATE_DIR>/<project>/`,
3. Its write-gate / lifecycle FSM contract and loud refusal tokens,
4. Its native Antigravity sidecar plugin (RFC 6455 `/__agy/ws` + `VisibilityGuardedES`, zero SSE bridge) + MCP server,
5. Its `thread_objects` (`kind='graph-bridge'`, `okey='<brain>'`) chip wired into `jarvis-cortex`.

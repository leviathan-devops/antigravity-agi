# EPOCHSEAL v6.0 — MIMOCODE MEMORY OS, HYDRA v4.0 BRIDGE, TENCENTDB TDAI HOOKS & INTERCOM v3.0 DESIGN BLUEPRINT

**Object:** EpochSeal v6.0 unified memory operating system and cross-session coordination substrate (`epoch-seal-v6-core`, `hydra-tdai-bridge`, `intercom-v3-firewall`, and `antigravity-swe-core` 6-hook runtime integration).
**Manufacture:** Deployed Antigravity plugin pair (`~/.gemini/config/plugins/antigravity-swe-core` and `~/.gemini/config/plugins/antigravity-intercom`) running an extracted TypeScript MimoCode memory kernel, Hydra v4.0 Actor/Board/Supervisor/Warhead coordination engine, native TencentDB MemoryCore TDAI output hooks (`:8420` and `:8421`), and System One Paragon (`:8090`) causal temporal-context dispatch-ticket and authorization gates, verified end-to-end inside 5-lock `bwrap` containers and disposable live peer probes.
**Version:** 6.0.0-CAD · **Date:** 2026-11-30 · **Class:** `SYSTEM_BLUEPRINT_AND_WORKFLOW_SPEC`
**Target Builder:** `AG-Setup` (`6086367e-6e17-4321-93c8-b4e7ab229b73`)
**Target Repositories:** `~/.antigravity-agi/data/repos/epoch-seal` (`b571aac`) and `~/.antigravity-agi/data/repos/antigravity-intercom` (`06965cc`)

---

## §0 · THE CONSTRAINT AND THE SPLIT IT FORCES

```
┌────────────────────────────────────────────────────────────────────────────┐
│ SUBSTRATE PHYSICS: Antigravity lifecycle hooks EXECUTE ON short-lived      │
│ single-turn stdin/stdout subprocess boundaries (16,384-byte stdout ceiling │
│ per hook invocation) with no persistent in-process memory across turns,    │
│ while TencentDB MemoryCore (:8420) LIVES ON a remote REST service enforcing│
│ strict (team_id, agent_id, user_id) isolation (HTTP 403 on unregistered    │
│ agent_id), and Antigravity's native invoke_subagent tool CARRIES only a    │
│ 4-tier enum (inherit|flash_lite|flash|pro) rather than exact model IDs.    │
│ Only host-delivered USER_INPUT transcript frames and broker-chokepoint     │
│ SQLite WAL state carry unforgeable human authorization across turns.       │
└────────────────────────────────────────────────────────────────────────────┘
```

**The architectural split forced by this physics:**

1. **Input Hooks vs. Storage Hooks Separation:** Antigravity's 6 lifecycle hooks (`SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `PostInvocation`, `Stop`) operate strictly as the thin, low-latency **INPUT PLANE** (`<150ms` p95, `<=14,336` UTF-8 bytes post-JSON-escape stdout with `fat-to-file` spillover). All durable extraction, L0->L1->L2->L3 distillation, `.mmd` task DAG management, and score-cascade offload compression run across **OUTPUT TDAI HOOKS** targeting TencentDB `MemoryCore` (`:8420`) and `MemoryKnowledge` (`:8421`) plus detached background writers.
2. **Self-Contained Per-Session Memory OS + Shared Hydra Substrate:** Each Antigravity session owns a self-contained MimoCode TypeScript memory filesystem (`sessions/<sid>/{checkpoint.md,notes.md,tasks/<TID>/progress.md}` + `projects/<pid>/MEMORY.md` + `global/MEMORY.md` + FTS5 `memory` and `history` indexes). Hydra v4.0 (`MessageBoard`, `AgentActor`, `HydraSupervisor`, `EvidenceEngine`, `Warheads`) bridges every self-contained EpochSeal instance into TencentDB's multi-agent shared memory (`1 team_id -> N domain/session meta_agents`) and Intercom v3.0.
3. **Causal Temporal-Context State Machine Over Stateless Windows:** Because multi-message user bursts arrive asynchronously before tool execution and `invoke_subagent(Model="inherit")` copies the parent session's active model rather than selecting an arbitrary named model, authorization and model overrides live as durable FSM tickets (`PENDING -> CLAIMED -> CONSUMED | REVOKED | EXPIRED`) minted per `USER_INPUT` via System One Paragon (`:8090`), matched causally to dispatched work, and routed to an exact-model `agy --model` launcher whenever `target_model != parent_active_model`.
4. **Hard Storage Boundaries:** Automatic EpochSeal and Hydra writes flow strictly into local MimoCode Markdown mirrors, SQLite WAL state, and TencentDB (`:8420/:8421`). `Antigravity/threads/store.sqlite` (Brain 3) and `Ars Umbris` (Brain 2) remain strictly operator-gated with zero automatic EpochSeal writes.

---

## §1 · THE STACK (PLANES, ONE DEPENDENCY DIRECTION)

```
L4  VERIFY      5-lock bwrap container gauntlet (Phase A/B/C1/C2) +
                unit/FSM/block-diff batteries + disposable peer E2E
                     ▲ consumes: deployed L3 hooks + L2/L1/L0 runtimes
L3  ANTIGRAVITY 6-hook input lifecycle (SessionStart, PreInvocation,
    INPUT PLANE PreToolUse, PostToolUse, PostInvocation, Stop) +
                stdout 14,336B guard + exact-model launcher MCP
                     ▲ consumes: L2 Hydra/Intercom + L1 MimoCode OS
L2  HYDRA &     Hydra v4.0 (AgentActor, MessageBoard, 3 Lexicons,
    INTERCOM    5 Engines, HydraSupervisor+WAL, 3 Warheads) +
    BRIDGE      Intercom v3.0 Firewall + Paragon :8090 Temporal Ticket FSM
                     ▲ consumes: L1 memory events + L0 storage/TDAI
L1  MIMOCODE    Extracted Xiaomi MiMo-Code TS memory core (45 files):
    MEMORY OS   5-tier Markdown, 40/60/80% async writer, Splitover,
                SubagentProgressChecker, BudgetedReader, FTS5, Dream/Distill
                     ▲ consumes: L0 local disk/SQLite + TDAI output hooks
L0  DATA &      Local epoch-markdown mirror + SQLite WAL (epoch_continuity,
    TDAI OUTPUT verify_gate, intercom_board, history_fts) + TencentDB
    SUBSTRATE   MemoryCore TDAI hooks (:8420 /v3/*, /v2/offload/*, :8421)
```

Dependency direction is strictly downward: `L4 -> L3 -> L2 -> L1 -> L0`. No lower plane imports or calls an upper plane.

| Plane | Primary Modules | Consumes | Produces | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| **L0 Data & TDAI Output** | `tdai_output_hooks.py`, `domain_router.py`, `tdai_client.py`, `sqlite` WALs | Normalized turn deltas, Markdown mirrors, tool pairs, session IDs | Domain `meta_agents` rows, TencentDB L0/L1/L2/L3 + `.mmd` offload records, WAL rows | Emits `TDAI_OUTPUT_DEGRADED` or `SQLITE_LOCK_TIMEOUT`; degrades cleanly to local Markdown + SQLite WAL without blocking Antigravity turns |
| **L1 MimoCode Memory OS** | `mimocode-memory-core/` (`checkpoint.ts`, `budgeted-read.ts`, `reconcile.ts`, `history/service.ts`, `auto-dream.ts`, `checkpoint-splitover.ts`, `subagent-progress-checker.ts`) | Session transcript slices, `notes.md`, `tasks/*/progress.md`, threshold triggers | Validated `checkpoint.md` (§1–§11), `MEMORY.md` shards, FTS5 BM25 hits, `history` verbatim excerpts, memory events | Emits `CHECKPOINT_VALIDATION_RETRY`, `WRITE_GATE_REFUSED`, or `PATH_GUARD_VIOLATION`; keeps prior watermark intact (transactional rollback) |
| **L2 Hydra & Intercom Bridge** | `hydra_bridge.ts`, `temporal_ticket_fsm.py`, `cross_session_intercom_kernel.py`, `intercom_v3_mcp_server.py` | L1 memory events, `USER_INPUT` deltas, `PreToolUse` candidates, handover calls | `AgentActor` states, `evidence_triplets`, `model_dispatch_tickets`, `bridge_grants`, `intercom_jobs`, wake payloads | Emits `TICKET_UNMATCHED_PIN_ENFORCED`, `PARENT_MODEL_MISMATCH`, `BRIDGE_GRANT_DENIED`, `COLD_SESSION_PENDING_HYDRATION`, or `WARHEAD_INIT_FATAL` |
| **L3 Antigravity Input Plane** | `hooks.json`, `tdai_hook.py`, `exact_model_worker_mcp.py`, `cross_session_intercom_delivery_hook.py` | Antigravity stdin JSON hook payloads (`SessionStart..Stop`) | Bounded `<=14,336B` JSON hook decisions, `injectSteps`, `updatedInput`, `fat-to-file` pointers | Emits `HOOK_STDOUT_SPILLED_TO_FILE` or `HOOK_FAILOPEN_LOGGED`; never crashes Antigravity CLI/Desktop protobuf parser |
| **L4 Verification Plane** | `test_epoch_seal_v6_suite.py`, `test_mimocode_core.test.ts`, `test_intercom_v3_hydra.py`, `jesl_v6_container.spec.json` | Deployed L0–L3 artifacts + live `:8090` fault proxy | Mechanical exit-0 pass receipts, AST coverage, `testing_lifecycle_ledger.json` stamps | Emits `CT_PHASE_GATE_REJECTED` or `BLOCK_DIFF_MISMATCH`; blocks host deploy until 0 open defects |

---

## §2 · THE MACRO ARCHITECTURE IT REUSES

EpochSeal v6.0 composes four battle-tested production substrates rather than inventing ad-hoc replacements:

1. **Xiaomi MiMo-Code Memory Architecture (`vendor/MiMo-Code/packages/cli/src/`):** Extracted directly as a standalone TypeScript engine (`mimocode-memory-core/`) owning the 5-tier Markdown layout, per-section token budgets, `40%/60%/80%` threshold ladder, transactional delta watermarks, `CheckpointSplitoverPlugin`, `SubagentProgressCheckerPlugin`, `readBudgetedSectionAware`, dual-root FTS5 (`mimo` + `cc`), cross-session verbatim `History` FTS5, `Trajectory` wire serializer, and `/dream` (7d) + `/distill` (30d) loops.
2. **Hydra v4.0 Actor Coordination Layer (`agent_plugin_boilerplates/hydra-v4.0/`):** Reuses XState v5 `AgentActor` lifecycles, typed SQLite `MessageBoard` (`read_at` vs `processed_at` + `evidence_triplets`), 3 named Lexicons (`MessageLexicon`, `AgentHealthLexicon`, `SeverityLexicon`), 5 pure Engines (`SyncEngine`, `BudgetEngine`, `PresenceEngine`, `LoopEngine`, `EvidenceEngine`), `HydraSupervisor` (`one_for_one`/`one_for_all`/`rest_for_one` + `supervisor-wal.jsonl` + `10/60s` escalation), and 3 Warheads (`PermissionWarhead`, `MessageRoutingWarhead`, `EvidenceWarhead`).
3. **OMP-Era Hydra Intercom v2 Authorization Firewall (`Workspace/intercom/design/DESIGN_BLUEPRINT_v2_AUTHORIZATION_FIREWALL.md`):** Reuses the two-state separation (`bridge_grants` durable pair identity vs. per-context-window `armed_a`/`armed_b` flags cleared on compaction + wake-on-inbound + complete removal of broadcast/auto-subscribe fan-out) combined with native Antigravity `send_message` wakeup and TencentDB shared-memory handovers.
4. **TencentDB Agent Memory `MemoryCore` TDAI Hooks (`TencentDB-Agent-Memory/MemoryCore/`):** Reuses TencentDB's actual server-side memory pipeline (`auto-recall`, `auto-capture` -> `L0->L1->L2->L3`, `before_agent_start` `.mmd` task graphs, `after_tool_call` + `llm_output` offload ingest, `before_prompt_build` + `llm_input_l3` compression, `/v3/meta/agent/*` multi-agent isolation, and `MemoryKnowledge :8421`).

---

## §3 · THE PROCESS IT PRESERVES (AND WHAT CHANGES)

```
ANTIGRAVITY SESSION RUNTIME (6 INPUT HOOKS)
  │
  ├──► [1. SessionStart] ──► domain_router (sticky) ──► Hydra AgentActor START
  │                              │                            │
  │                              ▼                            ▼
  │                     MimoCode BudgetedRead         TDAI auto-recall +
  │                     (MEMORY+ckpt+notes+inbox)     before_agent_start (.mmd)
  │
  ├──► [2. PreInvocation] ──► Paragon :8090 USER_INPUT delta classify
  │                              ├──► MINT/REVOKE Temporal Dispatch Tickets
  │                              ├──► ARM/REVOKE Intercom bridge_grants
  │                              └──► SnapCompact + Hydra SyncEngine.drain()
  │                                       + TDAI before_prompt_build
  │
  ├──► [3. PreToolUse] ──► Turn-0 SnapCompact fallback (BUG-ES-09, <=1 tool)
  │                        ├──► MimoCode memory-path-guard & write-gate
  │                        ├──► Temporal Ticket FSM match (Paragon :8090)
  │                        │      ├─ matched & parent==target ──► allow inherit
  │                        │      ├─ matched & parent!=target ──► exact_model_worker
  │                        │      └─ unmatched ──► default Hydrogen pin (flash)
  │                        └──► CrossSessionFileCollisionWarhead check
  │
  ├──► [4. PostToolUse] ──► working_surface + History FTS5 part ingest +
  │                         Hydra Actor(TOOL_ACTIVITY) + BudgetEngine +
  │                         TDAI after_tool_call/llm_output (/v2/offload/ingest)
  │
  ├──► [5. PostInvocation] ──► EpochSealFSM (40% / 60% / 80% / >=88% CRITICAL)
  │                              ├──► Detached flock epoch_checkpoint_writer
  │                              │      (Splitover validator + atomic os.replace)
  │                              ├──► Memory Event Bus ──► Warhead Subscribers
  │                              └──► TDAI llm_input_l3 (/v2/offload/compact) +
  │                                   L2/L1 structured sync (/v3/scenario/write)
  │
  └──► [6. Stop]
         ├─ Subagent ──► SubagentProgressChecker ──► tasks/<TID>/progress.md
         │               (written-at frontmatter + parent delta reconciliation)
         └─ Primary  ──► VerifyGate + EvidenceEngine triplet +
                         TDAI auto-capture (/v3/conversation/add clean swap)
                           └──► MemoryPipelineManager (L0──►L1──►L2──►L3)
```

| Capability | EpochSeal v5.2 + Intercom v2.1 Baseline | EpochSeal v6.0 + Hydra + Intercom v3.0 Target |
| :--- | :--- | :--- |
| Checkpoint storage | Flat `[AGY-CHECKPOINT]` text blobs in monolithic `agt-adid2y8rg7` | Self-contained 5-tier MimoCode Markdown OS + domain-isolated TencentDB `/v3/*` & `.mmd` offload |
| Context compaction | Single `>=82%/88%` flush + raw `[:N]` string slicing (`BUG-ES-12`) | `40%/60%/80%` async background writer + `CheckpointSplitover` + `readBudgetedSectionAware` + `14,336B` `fat-to-file` |
| Subagent `Stop` capture | Immediately returns `allow` (`tdai_hook.py:1405`); outputs stranded | `SubagentProgressChecker` writes `tasks/<TID>/progress.md` (`written-at:`) reconciled into parent `§4`/`§7` |
| Model override firewall | Blind `Model="inherit" -> "flash"` overwrite; zero override support | Causal Temporal-Context Ticket FSM (`PENDING->CLAIMED->CONSUMED\|REVOKED\|EXPIRED`) + `:8090` matcher + exact-model launcher |
| Cross-session Intercom | 4,000-char SQLite body, regex auth, `BUG-IC-01` cold-session drop | Hydra v4.0 typed `MessageBoard` + `bridge_grants` two-state firewall (`:8090` auth) + TencentDB shared-memory `intercom_handover` + `cold_unloaded` wake |
| Three-Brain boundary | `Threads` user-gated; `Ars Umbris` RO | Preserved verbatim: zero automatic writes to `Threads` or `Ars Umbris` |

---

## §4 · L0 — DATA PLANE & TENCENTDB TDAI OUTPUT SUBSTRATE

### 4.1 Component Contract Table (L0)

| Component | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `domain_router.py` | Workspace paths, `tool_name`, `conv_id`, `verify_gate.sqlite` | Sticky `(domain_slug, agent_id, project_slug)` | Excludes `$HOME/.git` (`BUG-ES-10`); requires `>=65%` write share over `2` consecutive turns to re-anchor | Emits `DOMAIN_ROUTER_FALLBACK` and retains current `session_domain_anchor` or falls back to `agt-operator-canon` |
| `tdai_output_hooks.py` | Cleaned turn pairs, `active-context.md`, `decisions-and-pins.md`, tool payloads `>8KB` | Calls to `/v3/conversation/add`, `/v3/atomic/*`, `/v3/scenario/*`, `/v3/core/*`, `/v2/offload/{ingest,query-mmd,compact}`, `:8421/wiki` | Strips `<relevant-memories>` / wakeup text via cached `originalUserText` before `auto-capture` (zero echo feedback loop) | Emits `TDAI_OUTPUT_DEGRADED` and queues delta in local SQLite retry ring without stalling Antigravity hook |
| `tdai_client.py` | Domain `agent_id` cache (`tdai-domain-agents.json`), `:8420` auth headers | Verified `meta_agents.agent_id` provisioned via `/v3/meta/agent/create` | Every `/v3/*` call carries valid registered `(team_id, agent_id, user_id)` triple (zero HTTP `403`) | Emits `TDAI_AGENT_PROVISION_FAILED` and degrades to legacy `agt-adid2y8rg7` read-only lookup |
| `epoch_continuity.sqlite` + `verify_gate.sqlite` | Hook events, `P-pins`, FSM transitions, dispatch tickets | ACID WAL rows (`active_pins`, `epoch_fsm_state`, `session_domain_anchor`, `model_dispatch_tickets`) | Every `P-pin` carries SHA-16 verification; `PRAGMA journal_mode=WAL; busy_timeout=8000` | Emits `SQLITE_LOCK_TIMEOUT` after 6 jittered retries and logs to `hook_errors` |

### 4.2 Exact SQLite Schema — Temporal Dispatch Tickets & Domain Anchors (L0)

```sql
-- verify_gate.sqlite: Causal Temporal-Context Model Dispatch Ticket FSM
CREATE TABLE IF NOT EXISTS model_dispatch_tickets (
  ticket_id          TEXT PRIMARY KEY,
  conv_id            TEXT NOT NULL,
  issued_at_step     INTEGER NOT NULL,
  issued_at_ts       REAL NOT NULL,
  verbatim_directive TEXT NOT NULL,
  task_signature     TEXT NOT NULL,          -- semantic scope of authorized work
  target_model       TEXT NOT NULL,          -- exact ID e.g. gemini-4-neon-xhigh
  target_effort      TEXT NOT NULL DEFAULT 'xhigh',
  requested_count    INTEGER NOT NULL DEFAULT 1, -- -1 = unbounded for task_signature
  remaining_count    INTEGER NOT NULL DEFAULT 1,
  state              TEXT NOT NULL DEFAULT 'PENDING', -- PENDING|CLAIMED|CONSUMED|REVOKED|EXPIRED
  claimed_children   TEXT NOT NULL DEFAULT '[]',      -- JSON array of child conv_ids
  closed_reason      TEXT DEFAULT NULL,
  updated_at         REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mdt_conv_state ON model_dispatch_tickets(conv_id, state);

-- verify_gate.sqlite: Sticky Multi-Agent Domain Router Anchor
CREATE TABLE IF NOT EXISTS session_domain_anchor (
  session_id                  TEXT PRIMARY KEY,
  domain_slug                 TEXT NOT NULL,
  agent_id                    TEXT NOT NULL,  -- real MemoryCore meta_agents.agent_id
  project_slug                TEXT NOT NULL DEFAULT '',
  write_score_json            TEXT NOT NULL DEFAULT '{}',
  consecutive_challenger_turns INTEGER NOT NULL DEFAULT 0,
  updated_at                  REAL NOT NULL
);
```

### 4.3 TencentDB Multi-Agent & Multi-Project Isolation Topology (L0)

All domain agents share `team_id = "team-adidn0gxzr"` and `owner_user_id = "usr-3dknzb0tiq"` (preserving team-wide Knowledge Wikis `:8421`, `kb_cards`, and `csa_cards`), while isolating L0/L1/L2 `scene_blocks/` and L3 `persona.md` per domain and per session (`session_id`):

| Domain `meta_agents.name` | Scope & Owned Paths | TencentDB Output Hooks Active |
| :--- | :--- | :--- |
| `agt-example-app` | `repos/example-app`, `Workspace/example-project*`, `canvas-app`, `example-dashboard` | `auto-recall`, `auto-capture`, `before_agent_start`, `after_tool_call`, `llm_input_l3`, `/v3/scenario/write` |
| `agt-ag-setup` | `repos/epoch-seal`, `repos/antigravity-intercom`, `tools/agy-container-test`, `TencentDB-Agent-Memory` | `auto-recall`, `auto-capture`, `before_agent_start`, `after_tool_call`, `llm_input_l3`, `/v3/scenario/write` |
| `agt-jarvis-factory` | `Workspace/JARVIS_FACTORY*`, `repos/jarvis-*`, `jarvis-agent-manager` | `auto-recall`, `auto-capture`, `/v2/offload/*`, `/v3/scenario/write` |
| `agt-media-hyperframes` | `repos/hyperframes*`, `gflow`, `media/` | `auto-recall`, `auto-capture`, `/v2/offload/*` |
| `agt-aether-graphs` | `repos/arsumbris*`, `repos/aether-*`, `graphify`, `ripwire` | `auto-recall`, `auto-capture`, `/v3/scenario/write`, `:8421/code-graph` |
| `agt-intercom-board` | Cross-session Hydra v4.0 job board (`intercom_jobs`, `evidence_triplets`, handover receipts) | `/v3/atomic/update`, `/v3/scenario/write`, `/v2/offload/ingest` |
| `agt-operator-canon` | Cross-cutting operator doctrine & general queries fallback | `auto-recall`, `auto-capture` |
| `agt-repo-<slug>` | Auto-provisioned dynamically via `/v3/meta/agent/create` when `distinct_sessions >= 2` | Full TDAI hook suite |

---

## §5 · L1 — MIMOCODE MEMORY OS (EXTRACTED TYPESCRIPT KERNEL)

### 5.1 Fork Extraction Scope (`45` Files, `7,080` LOC -> `mimocode-memory-core/`)

Extract **strictly** the 6 memory/history/session/plugin/tool/prompt subdirectories from `~/Workspace/PRIME-AGENT/vendor/MiMo-Code/packages/cli/src/` into `repos/epoch-seal/mimocode-memory-core/` to serve as the per-session `memory` kernel driven by the 6 `antigravity` input `hooks`, `sqlite` WAL stores, and causal `model` dispatch gates. Drop Effect runtime layers, Drizzle ORM wrappers, TUI widgets, and provider routers; bind directly to `bun:sqlite` / Node `node:sqlite` via a thin `StorageDriver` shim so pure modules remain byte-faithful (`sha256` tracked in `PROVENANCE.json`).

### 5.2 Component Contract Table (L1)

| Component | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `memory/` (`paths.ts`, `reconcile.ts`, `service.ts`, `fts-query.ts`, `write-gate.ts`) | `epoch-markdown/` root + optional `cc` root, search query | Dual-root FTS5 index, OR-joined BM25 hits filtered at `topScore * 0.15` (`#1` kept) | Collects paths from both roots before pruning dead FTS rows; obeys `memory.disable_write` | Emits `MEMORY_FTS_RECONCILE_FAILED` or `WRITE_GATE_REFUSED` |
| `history/` (`service.ts`, `fts.sql.ts`, `media.ts`, `projection.ts`, `writer.ts`) | Antigravity `transcript.jsonl` turns & tool parts | Verbatim cross-session `history_fts` index (`search`, `around`, `get(part_id, offset, len)`) | Preserves verbatim literals and media attachments (`compaction-replay-keep-media`); never paraphrases | Emits `HISTORY_INDEX_STALE` and re-indexes tail incrementally |
| `session/checkpoint*.ts` + `prune.ts` + `budgeted-read.ts` | Token fill ratio, transcript slice, `checkpoint.md`, `MEMORY.md`, `notes.md`, `tasks/*/progress.md` | Async `40%/60%/80%` checkpoint updates, transactional `last_checkpoint_step`, lossless `/rebuild` bundle | `last_checkpoint_step` advances **only** after `runValidatorsForCkpt` PASS + atomic `os.replace`; `readBudgetedSectionAware` never clips H2 headers or `- See` pointers | Emits `CHECKPOINT_VALIDATION_RETRY` or `CHECKPOINT_WRITER_TIMEOUT`; leaves prior watermark intact |
| `plugin/checkpoint-splitover.ts` | `actor.preStop` on `checkpoint-writer` | Splitover extraction trigger (`checkpoint-<topic>.md`, `MEMORY-<topic>.md`) | Enforces `11,000` tok checkpoint cap & `10,000` tok `MEMORY.md` cap via `- See <shard>.md` single-level index | Emits `SPLITOVER_EXTRACT_REQUIRED` and re-enters writer loop (max 2 retries) |
| `plugin/subagent-progress-checker.ts` | Subagent `Stop` event + `task_id` | Validated 5-section `tasks/<TID>/progress.md` with `---\nwritten-at: <epoch_ms>\n---` | Blocks subagent completion if required sections (`§1..§5`) are absent; skips `canWrite === false` & system writers | Emits `SUBAGENT_PROGRESS_INCOMPLETE` with exact missing heading list |
| `tool/memory-path-guard.ts` | Tool write path + actor role | Allow or refusal token | Refuses main-agent hand-edits to `checkpoint.md` and `tasks/*`; sandboxes writer to `memoryRoot` | Emits `PATH_GUARD_VIOLATION` with non-retryable refusal |
| `session/auto-dream.ts` + `dream.txt` + `distill.txt` | Raw trajectory DB + Markdown corpus (`7d` dream / `30d` distill interval) | Pruned `MEMORY.md` (`<=200` lines / `10KB`) + verified workflow skills published to `/v3/skill/create` | Verifies every cited file/symbol against disk via glob/grep; marks uncertain entries `[unverified]` | Emits `DREAM_SKIPPED_TOO_YOUNG` or `DISTILL_NO_REPEAT_CANDIDATES` |
| `memory-event-bus.ts` (EpochSeal v6 addition) | Committed writes from checkpoint, notes, task, and `MEMORY.md` modules | Typed events: `checkpoint.written`, `rebuild.triggered`, `notes.reconciled`, `task.done`, `memory.rule_written` | Fires strictly post-commit (atomic rename complete); subscribers run fail-closed or warn per warhead priority | Emits `MEMORY_EVENT_SUBSCRIBER_ERROR` with subscriber ID and evidence triplet |

### 5.3 Typed Interface Contract — MimoCode Memory Event Bus & Output Bridge (L1)

```ts
export type MemoryEventKind =
  | "checkpoint.written"
  | "rebuild.triggered"
  | "notes.reconciled"
  | "task.started"
  | "task.done"
  | "task.blocked"
  | "memory.rule_written"
  | "handover.received";

export interface MemoryEventEnvelope {
  eventId: string;
  kind: MemoryEventKind;
  convId: string;
  domainSlug: string;
  agentId: string;
  artifactPath: string;
  watermarkStep: number;
  sha16: string;
  emittedAtMs: number;
  metadata: Record<string, unknown>;
}

export interface MemoryEventSubscriber {
  id: string;
  priority: number;
  events: readonly MemoryEventKind[];
  onEvent(evt: MemoryEventEnvelope): Promise<{ allow: boolean; code?: string; detail?: string }>;
}
```

---

## §6 · L2 — HYDRA v4.0 COORDINATION BRIDGE, TEMPORAL TICKET FSM & INTERCOM v3.0

### 6.1 Component Contract Table (L2)

| Component | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `temporal_ticket_fsm.py` | Every new `USER_INPUT` delta (on `PreInvocation`) + `PreToolUse` subagent/swarm candidates | `model_dispatch_tickets` transitions (`PENDING->CLAIMED->CONSUMED\|REVOKED\|EXPIRED`) + routing verdict | Never uses `limit=1` blindness or short wall-clock TTL on undispatched `PENDING` tickets; compares `target_model` against real `PLANNER_RESPONSE.model` | Emits `TICKET_UNMATCHED_PIN_ENFORCED`, `PARENT_MODEL_MISMATCH`, or `PARAGON_JUDGE_DEGRADED` |
| `hydra_bridge.ts` (`AgentActor`, `ActorRegistry`, `MessageBoard`, 3 Lexicons, 5 Engines, `HydraSupervisor`) | Antigravity session lifecycle, `MessageBoard.insert`, `30s` `PresenceEngine` ticks | Live XState v5 actor snapshots, classified `messages` (`read_at` vs `processed_at`), `evidence_triplets`, WAL restart entries | `node_registry.status` is a read cache only; every routing/budget/health decision emits an `evidence_triplet`; `HydraSupervisor` writes `supervisor-wal.jsonl` before restart and escalates at `10` restarts / `60s` | Emits `HYDRA_SUPERVISOR_ESCALATED`, `EVIDENCE_DROP`, `TYPE_NOT_IN_CANON`, or `WARHEAD_INIT_FATAL` |
| `cross_session_intercom_kernel.py` (v3.0) | `bridge_grants` (two-state firewall), `intercom_jobs`, `intercom_messages`, `/proc/<pid>/stat` | Authorized directed handovers (`intercom_handover`, `intercom_ack`, `intercom_report`, `intercom_board`), `cold_unloaded` flag, native `send_message` args | Default-deny pairwise authorization via Paragon `:8090` (zero regex); compaction clears `armed_a`/`armed_b` flags while preserving durable pair row; zero broadcast/fan-out; dual-plane write commits SQLite + TencentDB BEFORE wake | Emits `BRIDGE_GRANT_DENIED`, `BRIDGE_DISARMED_BY_COMPACTION`, `COLD_SESSION_PENDING_HYDRATION`, or `INTERCOM_LOOP_CAP_HIT` |
| **Memory-Event Warhead Suite** (`TaskEvidenceWarhead`, `RuleConflictWarhead`, `CrossSessionFileCollisionWarhead`) | L1 `MemoryEventEnvelope` stream + `PreToolUse(edit/write)` + `agt-intercom-board` | Mechanical allow/block/warn verdicts + `evidence_triplets` | `TaskEvidenceWarhead` blocks `task.done` without `§4` verbatim exit-0 anchors in `progress.md`; `CrossSessionFileCollisionWarhead` warns/blocks simultaneous edits to identical files across live sessions | Emits `TASK_PROGRESS_UNVERIFIED`, `RULE_CONFLICT_DETECTED`, or `CROSS_SESSION_FILE_COLLISION` |

### 6.2 Exact Schema — Intercom v3.0 Two-State Firewall + Hydra Job Board (L2)

```sql
-- antigravity_intercom.sqlite: Two-state authorization firewall (inherited from Hydra Intercom v2)
CREATE TABLE IF NOT EXISTS bridge_grants (
  pair_key        TEXT PRIMARY KEY,          -- lexicographic "<smallerId>|<largerId>"
  session_a       TEXT NOT NULL,
  session_b       TEXT NOT NULL,
  armed_a         INTEGER NOT NULL DEFAULT 0, -- cleared on session_a compaction
  armed_b         INTEGER NOT NULL DEFAULT 0, -- cleared on session_b compaction
  granted_at_ms   INTEGER NOT NULL,
  granted_in      TEXT NOT NULL,
  grant_evidence  TEXT NOT NULL,              -- verbatim operator authorization sentence
  paragon_prob    REAL NOT NULL,              -- System One :8090 authorization probability
  last_wake_a_ms  INTEGER,
  last_wake_b_ms  INTEGER,
  revoked_at_ms   INTEGER DEFAULT NULL
);

-- Hydra v4.0 Typed Job & Evidence Board (replaces flat 4KB-capped messages)
CREATE TABLE IF NOT EXISTS intercom_jobs (
  job_id           TEXT PRIMARY KEY,
  pair_key         TEXT NOT NULL,
  from_session     TEXT NOT NULL,
  to_session       TEXT NOT NULL,
  target_domain    TEXT NOT NULL,             -- e.g. agt-ag-setup
  message_type     TEXT NOT NULL,             -- HANDOVER_PACKAGE|TASK_ASSIGNMENT|STATUS_REPORT|URGENT_DIRECTIVE
  severity         TEXT NOT NULL DEFAULT 'HIGH', -- AMBIENT|NORMAL|HIGH|CRITICAL
  state            TEXT NOT NULL DEFAULT 'SPAWNED', -- SPAWNED|CLAIMED|WORKING|BLOCKED|VERIFIED_DONE
  tdai_kb_card_id  TEXT NOT NULL,             -- handover-<job_id>
  tdai_offload_id  TEXT DEFAULT NULL,         -- populated when payload > 4000 chars
  read_at_ms       INTEGER DEFAULT NULL,      -- delivered
  processed_at_ms  INTEGER DEFAULT NULL,      -- acknowledged + processed
  cold_unloaded    INTEGER NOT NULL DEFAULT 0,
  created_at_ms    INTEGER NOT NULL,
  updated_at_ms    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_triplets (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  pattern     TEXT NOT NULL,
  state       TEXT NOT NULL,
  evidence    TEXT NOT NULL,                  -- JSON: {job_id, files, exit_code, sha16}
  actor_id    TEXT NOT NULL,
  observed_at TEXT NOT NULL
);
```

### 6.3 Verbatim System One Paragon (`:8090`) JESL Decision Table (L2)

| Card ID | Instructions | Criteria | Threshold & Derivation |
| :--- | :--- | :--- | :--- |
| `Q_MINT_MODEL_TICKET` | Given the single newly arrived `USER_INPUT` message and active open `PENDING` tickets, classify whether the human explicitly authorizes dispatching one or more subagents on a specific non-default model/effort (`gemini-4-neon-xhigh`, `gemini-4-neon-high`, `gemini-4-carbon-high`, etc.), revokes an existing ticket, or issues ordinary non-model conversation. | `MINT`: explicit human command naming model/effort for a task scope. `REVOKE`: explicit cancellation or revert to default Hydrogen. `NO_OP`: ordinary follow-up message (preserves all existing `PENDING` tickets). | `p >= 0.68` to mint/revoke; derived from System One `:8090` calibration sweep (`calibrate_lasme_systemone.py` holdout F1 peak, never picked arbitrarily). |
| `Q_MATCH_DISPATCH_TICKET` | Given candidate dispatch `(Role, Prompt)` and the list of open `PENDING` tickets `{ticket_id, task_signature, target_model, verbatim_directive}`, decide whether this specific subagent dispatch fulfills one of the pending tickets. | `MATCH(ticket_id)`: candidate Role/Prompt directly executes the ticket's `task_signature`. `NO_MATCH`: unrelated helper/lookup subagent (must remain on pinned Hydrogen `flash`). | `p >= 0.65` to claim ticket; derived from calibration sweep to keep false-positive leaks `0%` while matching multi-turn delayed dispatches. |
| `Q_TICKET_TOPIC_CLOSED` | Given an old undispatched `PENDING` ticket (`>= 2` compactions old) and the current `active-context.md` `§1 Active intent` + `§4 Task tree`, determine whether the ticket's `task_signature` is permanently completed or abandoned. | `CLOSED`: work completed or explicitly abandoned -> transition `PENDING -> EXPIRED`. `STILL_LIVE`: work still queued/back-burnered -> remain `PENDING`. | `p >= 0.80` high bar to expire; derived from zero-false-expiry invariant so back-burnered tracks never die prematurely. |
| `Q_INTERCOM_ARM_GRANT` | Given the newly arrived `USER_INPUT` message and roster of live Antigravity sessions, determine whether the human explicitly authorizes opening or revoking a pairwise Intercom bridge to a named target session. | `ARM(target_session)`: explicit human handover/communication command naming peer. `REVOKE(target_session)`: explicit stop/close command. `NO_OP`: no bridge mutation. | `p >= 0.72` to arm/revoke; replaces brittle `_ALLOW_INTENT_RE`/`_REVOKE_INTENT_RE` regexes in `cross_session_intercom_kernel.py`. |
| `Q_RULE_CONFLICT_AUDIT` | Given a newly written rule in `decisions-and-pins.md` and top-5 recalled domain L1/L3 rules from TencentDB, determine whether the new rule directly contradicts an existing standing rule. | `CONFLICT`: mutually exclusive mandates -> emit `RULE_CONFLICT_DETECTED` warning with both citations. `COMPATIBLE`: additive or clarifying rule. | `p >= 0.75` to flag conflict; derived from precision-first calibration to prevent noisy false alarms. |

---

## §7 · L3 — ANTIGRAVITY 6-HOOK INPUT PLANE & EXACT-MODEL WORKER LAUNCHER

### 7.1 Component Contract Table (L3)

| Hook / Tool | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `tdai_hook.py session-start` | `SessionStart` stdin JSON (`conversationId`, `cwd`) | `<=14,336B` `additionalContext` (domain L3/L2 + MimoCode `readBudgetedSectionAware` baseline + `.mmd` + pending `handover-inbox.md`) | Runs `domain_router.resolve`, registers Hydra `AgentActor`, fires TDAI `auto-recall` + `before_agent_start` | Emits `HOOK_STDOUT_SPILLED_TO_FILE` (`fat-to-file`) if serialized JSON exceeds `14,336B` |
| `tdai_hook.py pre-invocation` | `PreInvocation` stdin JSON | Turn-0 `SnapCompact`, ticket FSM ingest, Intercom grant arming, Hydra `SyncEngine.drain`, TDAI `before_prompt_build`, cached `originalUserText` | Evaluates ONLY new `USER_INPUT` deltas since `last_ingested_step` (O(1) per turn); clears `bridge_grants` `armed_*` flag on compaction | Emits `PARAGON_JUDGE_DEGRADED` and fails safe (never grants unauthorized overrides) |
| `tdai_hook.py pre-tool-use` | `PreToolUse` stdin JSON (`toolCall.name`, `args`) | `allow` / `deny` / `updatedInput` + Turn-0 `SnapCompact` `injectSteps` (`BUG-ES-09`) | Enforces MimoCode `memory-path-guard`, `Temporal Ticket FSM`, `CrossSessionFileCollisionWarhead`, and parent-vs-target model check (`PLANNER_RESPONSE.model`) | Emits `PARENT_MODEL_MISMATCH` if `invoke_subagent(Model="inherit")` mismatches ticket's `target_model`; directs caller to `exact_model_worker_mcp` |
| `tdai_hook.py post-tool-use` | `PostToolUse` stdin JSON | `{}` (strict Go `protojson` compliance — zero `decision` field on `PostToolUse`) + async side effects | Records `working_surface`, `History` FTS5 part, `domain_router` write signal (`5x`), Hydra `TOOL_ACTIVITY`, and TDAI `after_tool_call` `/v2/offload/ingest` (`>8KB` or `>=4` pending) | Emits `TDAI_OUTPUT_DEGRADED` to `hook_errors`; always prints `{}` |
| `tdai_hook.py post-invocation` | `PostInvocation` stdin JSON | Non-blocking detached `epoch_checkpoint_writer` spawn at `40%/60%/80%` + `>=88% CRITICAL_SEAL` | Single-instance `flock` per `conv_id` with 1-slot pending queue (`checkpoint.ts:639-648`); mirrors to TDAI `/v3/scenario/write` & `/v2/offload/compact` | Emits `CHECKPOINT_WRITER_BUSY_QUEUED` or `CHECKPOINT_WRITER_FAILED` without blocking UI |
| `tdai_hook.py stop` | `Stop` stdin JSON (`fullyIdle`, `transcriptPath`) | **Subagent:** `SubagentProgressChecker` -> `tasks/<TID>/progress.md`. **Primary:** `VerifyGate` + Hydra `EvidenceEngine` + TDAI `auto-capture` (`/v3/conversation/add` clean swap) | Never bypasses subagent `Stop` without checking `task_id` progress journal; never leaks recall blobs into L0 `auto-capture` | Emits `SUBAGENT_PROGRESS_INCOMPLETE` (`decision: "continue"`) or `AUTO_CAPTURE_RETRY_QUEUED` |
| `exact_model_worker_mcp.py` | `ticket_id`, `Role`, `Prompt`, `workspace` | Detached `agy --model <ticket.target_model> --effort <ticket.target_effort>` worker + structured result file & `tasks/<TID>/progress.md` | Refuses execution unless a `CLAIMED` ticket exists in `verify_gate.sqlite::model_dispatch_tickets` matching `(conv_id, target_model)` | Emits `EXACT_MODEL_TICKET_REQUIRED` or `EXACT_MODEL_WORKER_FAILED` |

### 7.3 Canonical Runtime Configuration Schema (`epoch-seal-v6.config.jsonc`)

```jsonc
{
  "memory": {
    "root": "~/.gemini/config/state/epoch-markdown",
    "disable_write": false,
    "bm25_score_floor": 0.15,
    "cc_root_enabled": false
  },
  "checkpoint": {
    "thresholds": ["40%", "60%", "80%"],
    "critical_seal_pct": 88,
    "reserved_tokens": 20000,
    "checkpoint_cap_tokens": 11000,
    "memory_cap_tokens": 10000,
    "fork_prefix_cache": true,
    "model_group": "lite",
    "task_archive_days": 7
  },
  "compaction": {
    "max_context": "300K",
    "prune": true,
    "tail_turns": 2,
    "hook_stdout_hard_cap_bytes": 14336
  },
  "tdai_output_hooks": {
    "memory_core_url": "http://127.0.0.1:8420",
    "memory_knowledge_url": "http://127.0.0.1:8421",
    "team_id": "team-adidn0gxzr",
    "owner_user_id": "usr-3dknzb0tiq",
    "offload_force_pairs": 4,
    "offload_min_bytes": 8192
  },
  "temporal_ticket_fsm": {
    "paragon_url": "http://127.0.0.1:8090",
    "mint_threshold": 0.68,
    "match_threshold": 0.65,
    "close_threshold": 0.80,
    "default_pinned_tier": "flash"
  }
}
```

### 7.2 Constants & Threshold Derivation Table

| Constant / Threshold | Value | Derivation |
| :--- | :--- | :--- |
| `CHECKPOINT_THRESHOLDS` | `["40%", "60%", "80%"]` | Inherited verbatim from Xiaomi MiMo-Code (`config.ts:266-272`, `MIMOCODE_MEMORY_SYSTEMS_BIBLE.md:66`). |
| `CHECKPOINT_RESERVED_TOKENS` | `20,000` | Inherited verbatim from MiMo-Code (`config.ts:271`) to fund writer operations prior to rebuild. |
| `CHECKPOINT_CAP_TOKENS` / `MEMORY_CAP_TOKENS` | `11,000` / `10,000` | Inherited verbatim from MiMo-Code (`checkpoint-retry.ts:75`, `checkpoint-templates.ts:105-110`). |
| `BM25_RELATIVE_SCORE_FLOOR` | `0.15` | Inherited verbatim from MiMo-Code (`memory/service.ts:135-137`); drops generic low-signal tail matches while keeping `#1`. |
| `HOOK_STDOUT_HARD_CAP_BYTES` | `14,336` (`16,384 - 2,048`) | Derived from `16 KiB` hook stdout cap minus `2 KiB` JSON-escape/UTF-8 safety reserve (`mimo-memory.ts:22-24`). |
| `MAX_SCENE_BYTES` (spillover) | `25,600` (`25 KiB`) | Matched verbatim to TencentDB `MemoryCore` `scene-extractor.ts:49` (`MAX_SCENE_BYTES = 25 * 1024`). |
| `OFFLOAD_FORCE_L1_PAIRS` | `4` pairs / `8,192` bytes | Derived from TencentDB `MemoryCore` `llm-output.ts:10` (`DEFAULT_FORCE_TRIGGER_THRESHOLD = 4`). |
| `DOMAIN_HYSTERESIS_SHARE` | `>= 65%` over `2` turns | Derived from `ADAPTIVE_RSI_ENGINE_DESIGN_BLUEPRINT.md:194-204` (`goal=10, write=5, cmd=3, read=1`). |
| `SUPERVISOR_MAX_RESTARTS` | `10` per `60,000ms` | Inherited verbatim from `HYDRA_V4.0_L2_SPEC.md:1170-1171` (`MAX_RESTARTS=10`, `WINDOW_MS=60_000`). |
| `DREAM_INTERVAL` / `DISTILL_INTERVAL` | `7d` / `30d` | Inherited verbatim from MiMo-Code `auto-dream.ts:11-12` (`DEFAULT_DREAM_INTERVAL_DAYS=7`, `DEFAULT_DISTILL_INTERVAL_DAYS=30`). |

---

## §8 · L4 — VERIFICATION PLANE & COMPLETE NAMED FAILURE SURFACE

### 8.1 Named Failure Token Registry (`22` Tokens)

```json
{
  "schema": "epochseal_v6_failure_surface",
  "tokens": [
    "TDAI_OUTPUT_DEGRADED",
    "TDAI_AGENT_PROVISION_FAILED",
    "SQLITE_LOCK_TIMEOUT",
    "DOMAIN_ROUTER_FALLBACK",
    "MEMORY_FTS_RECONCILE_FAILED",
    "WRITE_GATE_REFUSED",
    "PATH_GUARD_VIOLATION",
    "HISTORY_INDEX_STALE",
    "CHECKPOINT_VALIDATION_RETRY",
    "CHECKPOINT_WRITER_TIMEOUT",
    "SPLITOVER_EXTRACT_REQUIRED",
    "SUBAGENT_PROGRESS_INCOMPLETE",
    "TICKET_UNMATCHED_PIN_ENFORCED",
    "PARENT_MODEL_MISMATCH",
    "EXACT_MODEL_TICKET_REQUIRED",
    "BRIDGE_GRANT_DENIED",
    "BRIDGE_DISARMED_BY_COMPACTION",
    "COLD_SESSION_PENDING_HYDRATION",
    "HYDRA_SUPERVISOR_ESCALATED",
    "TASK_PROGRESS_UNVERIFIED",
    "RULE_CONFLICT_DETECTED",
    "CROSS_SESSION_FILE_COLLISION"
  ]
}
```

### 8.2 Degradation Contract Matrix

| Missing / Degraded Dependency | Runtime Behavior | Never Permitted |
| :--- | :--- | :--- |
| **TencentDB `:8420` or `:8421` down** | Local MimoCode Markdown OS + SQLite WAL + local FTS5 continue at 100% continuity; emits `TDAI_OUTPUT_DEGRADED` and queues L0/L2 sync for replay on recovery. | Silent data drop or blocking Antigravity hooks beyond `2.5s` timeout. |
| **System One Paragon `:8090` timeout / HTTP 503** | Fails **closed** on privileged grants (no unauthorized model override or Intercom arming), preserves existing `PENDING` tickets intact, and runs deterministic Stage-1 verification. | Granting unverified model overrides or wiping `PENDING` tickets during an outage. |
| **Target Intercom peer `cold_unloaded = true`** | Commits full handover to SQLite `intercom_jobs` + TencentDB `handover-<job_id>` + target `handover-inbox.md`, emits `COLD_SESSION_PENDING_HYDRATION`, auto-hydrates on target's next `SessionStart`/`PreInvocation`. | Reporting silent delivery success while the message disappears in an unloaded `language_server` memory slot. |
| **Hook stdout `> 14,336` UTF-8 bytes** | Writes full wakeup bundle to `last-wakeup-full.md` (`fat-to-file`), returns `readBudgetedSectionAware` skeleton + clickable path + `HOOK_STDOUT_SPILLED_TO_FILE`. | Blindly truncating raw JSON mid-string and crashing Antigravity CLI `protojson` parsing. |

---

## §9 · THE DELIVERY (OPTIONS RANKED, IMPOSSIBLE NAMED)

| Rank | Delivery Architecture | Runtime Footprint | Verdict |
| :--- | :--- | :--- | :--- |
| **1 (Selected)** | **Extracted Standalone TS `mimocode-memory-core/` + Hydra v4.0 Bridge + Python Hook/TDAI Thin Shell (`antigravity-swe-core` + `antigravity-intercom`):** Keeps MiMo-Code's real TypeScript code verbatim behind a fast Node/Bun CLI+daemon (`epoch-seal-daemon`), bridged from Antigravity's 6 hooks into TencentDB TDAI REST hooks. | 2 existing plugins upgraded in-place; `<150ms` p95 hooks; zero fork drift from Xiaomi upstream. | **RECOMMENDED — BUILD THIS** |
| **2 (Fallback)** | **Full Python Rewrite of MiMo-Code Memory (`epoch_markdown_memory.py`):** Re-implements 7,080 LOC of TypeScript checkpointing, splitover, budgeted reading, and FTS5 reconciliation in Python. | High drift risk against Xiaomi MiMo-Code updates; diverges from reference test suite (`56` upstream TS test files unusable). | **REJECTED — HIGH DRIFT** |
| **3 (Impossible)** | **✗ IMPOSSIBLE — Inline Synchronous Full-LLM Checkpointing & Cross-Session Broker Inside Antigravity's Synchronous `Stop` Hook Without Background Daemon / TDAI Offload:** Antigravity's hook stdout ceiling (`16 KiB`), `Stop` turn-collapse behavior (`decision: "continue"` hides final replies in the UI drawer), and single-turn subprocess lifecycle make synchronous in-hook checkpoint writing + live cross-session state hosting physically impossible. | Violates §0 substrate physics; causes 40s+ stalls, UI drawer collapse, and lost cross-session actor state. | **✗ NAMED IMPOSSIBLE — NEVER BUILD** |

---

## §10 · THE LEARN LOOP

1. **7-Day `/dream` Consolidation (`auto-dream.ts` + `dream.txt`):** Runs via durable cron or operator trigger per domain `agent_id`. Queries raw Antigravity `transcript.jsonl` / `History` FTS5 as authoritative ground truth, cross-checks `decisions-and-pins.md` and TencentDB L1/L2 `scene_blocks/`, prunes superseded rules via `/v3/atomic/delete`, verifies cited file paths/symbols on disk, and caps `MEMORY.md` to `<=200` lines / `10KB`.
2. **30-Day `/distill` Skill Synthesis (`auto-dream.ts` + `distill.txt`):** Mines recurring (`>=2x`) verified tool-execution chains across domain sessions, deduplicates against `~/.gemini/config/skills/` and `.agents/skills/`, drafts candidate `SKILL.md` playbooks, and publishes validated skills to TencentDB via `POST /v3/skill/create`.
3. **Paragon Calibration Telemetry:** Every `Q_MINT_MODEL_TICKET`, `Q_MATCH_DISPATCH_TICKET`, `Q_INTERCOM_ARM_GRANT`, and `Q_RULE_CONFLICT_AUDIT` decision logs `(prob, verdict, operator_override_flip)` into `verify_gate.sqlite::paragon_calibration_log` so threshold sweeps stay empirically grounded.

---

## §11 · THE ANTI-PATTERNS — WIRED (MECHANICAL DETECTORS)

| ID | Defect Class | Concrete Manifestation | Mechanical Detector (Must Fail Non-Zero) |
| :--- | :--- | :--- | :--- |
| **AP-01** | **Stateless `limit=1` or Clock-TTL Ticket Blindness** | Multi-message burst (command in msg 2 of 7) or delayed dispatch falsely blocked by `limit=1` or short wall-clock expiry. | `test_epoch_seal_v6_suite.py::test_multimessage_burst_msg2_of_7_and_delayed_dispatch` asserts `state == 'CLAIMED'` after 6 intervening messages and `1800s` simulated clock advance (`exit != 0` on block). |
| **AP-02** | **Silent Carbon/Hydrogen Substitution via Blind `Model="inherit"`** | Parent is Carbon; operator requests Neon XHigh; hook allows `invoke_subagent(Model="inherit")` which spawns Carbon. | `test_epoch_seal_v6_suite.py::test_parent_carbon_neon_ticket_forces_exact_launcher` asserts `PARENT_MODEL_MISMATCH` denial on `invoke_subagent(Model="inherit")` and exact `gemini-4-neon-xhigh` on `exact_model_worker_mcp`. |
| **AP-03** | **Regex Intent Whack-a-Mole** | Adding hardcoded `_NEON_RE` / `_ALLOW_INTENT_RE` regexes for natural-language authorization instead of `:8090` Paragon cards. | `lint_no_intent_regex.py` greps `temporal_ticket_fsm.py` and `cross_session_intercom_kernel.py` for `_NEON_.*RE\|_ALLOW_INTENT_RE\|_HYDROGEN_RESET_RE`; count `must be 0` (`exit 1` if found). |
| **AP-04** | **Recall-to-Capture Echo Loop** | `auto-capture` posts injected `<relevant-memories>` or `[SNAPCOMPACT WAKEUP]` text back into TencentDB L0 `/v3/conversation/add`. | `test_tdai_output_hooks.py::test_capture_strips_injected_context` asserts `assert "[SNAPCOMPACT WAKEUP]" not in payload and "<relevant-memories>" not in payload` (`count == 0`). |
| **AP-05** | **Unregistered `agent_id` HTTP `403` Crash** | Calling `/v3/conversation/add` with hardcoded `agt-example-app` without `/v3/meta/agent/create` lookup. | `test_tdai_output_hooks.py::test_v3_domain_provision_zero_403` probes live `:8420` and asserts `http_status == 200` and `count_403 == 0`. |
| **AP-06** | **Stdout `>16 KiB` Truncation / Invalid `PostToolUse` JSON** | Emitting `{"decision":"allow"}` on `PostToolUse` or raw `>16,384B` JSON on `SessionStart`/`PreInvocation`. | `test_epoch_seal_v6_suite.py::test_hook_stdout_and_protojson_contract` asserts `len(raw_bytes) <= 14336` across 20x bloated fixture and `post_tool_stdout == "{}"` (`exit != 0` on violation). |
| **AP-07** | **Theatrical Subagent Completion (`EVIDENCE_DROP`)** | Subagent exits or marks `intercom_jobs` `VERIFIED_DONE` with empty `tasks/<TID>/progress.md` or missing `evidence_triplets`. | `test_intercom_v3_hydra.py::test_warheads_block_theatrical_done` asserts `TASK_PROGRESS_UNVERIFIED` and `EVIDENCE_DROP` refuse completion (`exit != 0` if allowed). |
| **AP-08** | **Unauthorized Automatic Writes to `Threads` or `STTGF` Drift** | EpochSeal/Intercom writes to `Antigravity/threads/store.sqlite` without explicit user approval, or touches `repos/antigravity-sstgf-v2`. | `assert_boundaries.sh` verifies `sqlite3 threads/store.sqlite` row-count delta `== 0` after full container soak and `git -C repos/antigravity-sstgf-v2 status --short` count `== 0`. |

---

## §12 · THE BUILD SEQUENCE (3 PHASES WITH FAILABLE EXITS)

### Phase 1 — Fork Xiaomi MiMo-Code TypeScript Memory Core & Merge Into EpochSeal v6.0 OS
- **Scope:**
  1. Extract the 45 TypeScript + prompt files (`7,080` LOC) from `vendor/MiMo-Code/packages/cli/src/{memory,history,session,plugin,tool,agent/prompt}` into `repos/epoch-seal/mimocode-memory-core/` with `PROVENANCE.json` (`sha256` against upstream) and a minimal `sqlite-driver.ts` (`bun:sqlite` / `node:sqlite`) removing Effect/OpenCode app coupling.
  2. Add `memory-event-bus.ts` (post-commit event emitter for `checkpoint.written`, `rebuild.triggered`, `notes.reconciled`, `task.done`, `memory.rule_written`, `handover.received`) and `epoch-memory-cli.ts` (`status`, `rebuild-bundle`, `search`, `history`, `write-checkpoint`, `reconcile-progress`, `dream`, `distill`).
  3. Port EpochSeal's SHA-16 `active_pins` + `BUG-ES-09..12` fixes (`Turn-0 PreToolUse`, `$HOME/.git` exclusion, batched `USER_INPUT` queue tracking, `14,336B` `fat-to-file`) and implement `temporal_ticket_fsm.py` (`PENDING -> CLAIMED -> CONSUMED | REVOKED | EXPIRED` + `:8090` JESL cards) + `exact_model_worker_mcp.py`.
- **Failable Exit Gate (`PHASE_1_EXIT`):**
  - `bun test` in `repos/epoch-seal/mimocode-memory-core/` exits `0` (`0` skips) including ported upstream tests (`paths`, `fts-query`, `reconcile`, `write-gate`, `memory-path-guard`, `checkpoint-validator`, `checkpoint-retry`, `budgeted-read`, `checkpoint-splitover`, `subagent-progress-checker`, `history`).
  - Block-diff gate: `epoch-memory-cli.ts rebuild-bundle` matches reference MiMo-Code rebuild structure across `global`/`project`/`session` scopes (`diff` modulo timestamps empty).
  - `python3 tests/test_temporal_ticket_fsm.py` exits `0` proving message-2-of-7 burst survival, `1800s` undispatched survival, unrelated-subagent Hydrogen pinning, explicit revocation, and `PARENT_MODEL_MISMATCH` enforcement on Carbon -> Neon XHigh.

### Phase 2 — Hydra v4.0 Bridge, TencentDB Native TDAI Output Hooks & Intercom v3.0 First-Principles Overhaul
- **Scope:**
  1. Build `repos/epoch-seal/hydra-bridge/` porting Hydra v4.0's 7 layers (`agent-actor.ts`, `message-board.ts`, `lexicons.ts`, `engines.ts`, `supervisor.ts`, `warheads.ts`) wired to L1 `memory-event-bus.ts` (`TaskEvidenceWarhead`, `RuleConflictWarhead`, `CrossSessionFileCollisionWarhead`).
  2. Build `domain_router.py` (sticky write-weighted hysteresis in `verify_gate.sqlite::session_domain_anchor`) and `tdai_output_hooks.py` wiring all 6 TencentDB `MemoryCore` TDAI output hooks (`auto-recall`, `auto-capture` clean-prompt swap, `before_agent_start` `.mmd`, `after_tool_call` + `llm_output` `/v2/offload/ingest`, `before_prompt_build` + `llm_input_l3` `/v2/offload/compact`, plus `/v3/meta/agent/create`, `/v3/scenario/write`, `/v3/skill/create`, and `:8421` wiki sync).
  3. Build idempotent dry-run-first `migrate_monolith_agent_to_domains.py` copying historical `agt-adid2y8rg7` records into domain agents (zero deletes from legacy archive).
  4. Overhaul `repos/antigravity-intercom` to **v3.0**: two-state `bridge_grants` firewall (`:8090` Paragon auth, zero regex, zero broadcast/fan-out, compaction disarm + wake-on-inbound), Hydra `intercom_jobs` + `evidence_triplets`, `intercom_handover` (`1 -> N` auto-bundling `active-context.md` + `decisions-and-pins.md` + `>4KB` `/v2/offload/ingest` + `agt-intercom-board` + target `handover-inbox.md`), `intercom_ack`/`intercom_report`/`intercom_board`, and `BUG-IC-01` `/proc/<pid>/stat` `cold_unloaded` detection + auto-hydration.
- **Failable Exit Gate (`PHASE_2_EXIT`):**
  - Live `:8420` provisioning test confirms `POST /v3/meta/agent/list` returns all domain agents (`total >= 8`), `0` HTTP `403` errors across `/v3/*` and `/v2/offload/*`, and clean-swap `auto-capture` contains `0` injected recall tags.
  - `python3 tests/test_intercom_v3_hydra.py` exits `0` proving: `1 -> 3` parallel `intercom_handover`, `>4KB` offload round-trip, compaction disarm (`armed_a=0` refuses send until re-armed or woken), `COLD_SESSION_PENDING_HYDRATION` auto-hydrate on boot, `TaskEvidenceWarhead` + `EvidenceWarhead` refusal on theatrical `VERIFIED_DONE`, and `lint_no_intent_regex.py` exit `0`.

### Phase 3 — In-Place Antigravity 6-Hook Runtime Merge, 5-Lock `bwrap` Gauntlet & Live Rollout
- **Scope:**
  1. Wire all 6 Antigravity input hooks (`hooks.json` + `tdai_hook.py` + `cross_session_intercom_delivery_hook.py`) cleanly into Phase 1 + Phase 2 with `<150ms` p95 latency, detached `flock` background writers, and `14,336B` stdout guard + `fat-to-file`.
  2. Author JESL container test decks (`decks/epoch_seal_v6_full.spec.json` + `decks/intercom_v3_hydra.spec.json`) covering `antigravity-swe-core` and `antigravity-intercom` under `authoritative-container-testing-framework` v3.0.
  3. Execute `Phase A` (regression suites, `0` leaked PIDs), `Phase B` (5-lock headed `bwrap` with Lock 5 `:8090` HTTP 503 + `9.0s` delay fault injection, Lock 1 AST isolation, Lock 4 SQLite health `0` hook errors), and `Phase C1 + C2` (dual independent auditor sign-off stamped on exact `tree_sha256` in `testing_lifecycle_ledger.json`).
  4. Run release-gated `deploy.sh` for `epoch-seal` and `antigravity-intercom`, followed by disposable-probe live peer E2E (`probe-A -> probe-B`, deleted after proof).
- **Failable Exit Gate (`PHASE_3_EXIT`):**
  - `testing_lifecycle_ledger.py verify-release-gate` outputs `RELEASE_GATE_UNLOCKED` (`0` open defects, `0` hook errors, `0` `Threads` writes, `0` `STTGF` diffs).
  - Disposable live probe E2E confirms `<1s` native `send_message` wakeup, uncollapsed chat card + auto-hydrated TencentDB handover context, and real Neon XHigh exact-model worker execution from a Carbon parent session (`PLANNER_RESPONSE.model == "gemini-4-neon-xhigh"` verified in child `transcript.jsonl`).

---

## Acceptance Criteria

Every criterion binds to a live running process, real SQLite WAL table, or live HTTP/daemon response across `memory`, `model`, `antigravity`, `hooks`, `sqlite`, and `session`:

1. **Live MimoCode TypeScript Memory OS Process Parity (`AC-01`):** Running `epoch-memory-cli.ts` against a live Antigravity `session` transcript writes validated `sessions/<sid>/checkpoint.md` (§1–§11), `projects/<pid>/MEMORY.md`, and `tasks/<TID>/progress.md` (`written-at:` frontmatter), passes `bun test` (`0` skips), passes block-diff parity against MiMo-Code rebuild output, and returns verbatim `History` FTS5 search hits from live `sqlite` indexes.
2. **Live Multi-Message Causal Temporal-Context Model Dispatch (`AC-02`):** Inside a live 5-lock `bwrap` headed Antigravity `session` running `antigravity` `hooks`, issuing a 7-message burst with an explicit Neon XHigh command in message `#2` followed by 5 unrelated messages and an `1800s` simulated delay preserves `state='PENDING'` in `verify_gate.sqlite::model_dispatch_tickets`, transitions to `CLAIMED`/`CONSUMED` when the matching task dispatches, blocks blind `Model="inherit"` with `PARENT_MODEL_MISMATCH` when the parent `model` is Carbon, spawns a real `agy --model gemini-4-neon-xhigh --effort xhigh` child process whose `transcript.jsonl` records `PLANNER_RESPONSE.model == "gemini-4-neon-xhigh"`, and keeps unrelated subagents pinned to Hydrogen (`flash`).
3. **Live TencentDB Native TDAI Output Hooks & Multi-Agent Isolation (`AC-03`):** Running the 6 `antigravity` input `hooks` (`SessionStart`..`Stop`) against live `MemoryCore` (`http://127.0.0.1:8420`) and `MemoryKnowledge` (`http://127.0.0.1:8421`) provisions all domain `meta_agents` via `/v3/meta/agent/create` (`0` HTTP `403`s), populates L0->L1->L2->L3 via clean-swap `auto-capture` (`0` `<relevant-memories>` echo strings), ingests `>8KB` tool outputs via `/v2/offload/ingest`, loads active `.mmd` DAGs via `/v2/offload/query-mmd`, and keeps `sqlite` `verify_gate.sqlite::session_domain_anchor` sticky across diagnostic cross-repo reads.
4. **Live Hydra v4.0 + Intercom v3.0 Cross-Session Handover & Cold-Session Recovery (`AC-04`):** Running a disposable two-session live Antigravity probe (`probe-A -> probe-B`) executes `intercom_handover` with `>4KB` payload, verifies durable rows in `antigravity_intercom.sqlite` (`bridge_grants`, `intercom_jobs`, `evidence_triplets`) AND TencentDB `handover-<job_id>`, proves `<1s` native `send_message` wake with uncollapsed card + hydrated `memory` context, proves compaction disarm (`armed_a=0` refuses send until re-armed), proves `COLD_SESSION_PENDING_HYDRATION` recovery on post-restart boot, and proves `TaskEvidenceWarhead` refuses theatrical `VERIFIED_DONE` lacking `progress.md` exit-0 anchors.
5. **Live Hook Latency, Stdout Cap, Zero-Error SQLite & Boundary Invariance (`AC-05`):** Under live 5-lock `bwrap` execution with active `:8090` HTTP 503 + `9.0s` delay fault injection, all 6 `antigravity` `hooks` emit `<=14,336` UTF-8 bytes (`fat-to-file` spillover verified), `PostToolUse` emits strict `{}`, `verify_gate.sqlite::hook_errors` count `== 0`, `Antigravity/threads/store.sqlite` mutation count `== 0`, and `repos/antigravity-sstgf-v2` git status delta `== 0`.

```bash
# Live verification probe sequence executed by AG-Setup at Phase 3 exit
bun test --cwd ~/.antigravity-agi/data/repos/epoch-seal/mimocode-memory-core
python3 ~/.antigravity-agi/data/repos/epoch-seal/scripts/lint_no_intent_regex.py
python3 ~/.antigravity-agi/data/repos/epoch-seal/tests/test_temporal_ticket_fsm.py
python3 ~/.antigravity-agi/data/repos/antigravity-intercom/tests/test_intercom_v3_hydra.py
curl -sf http://127.0.0.1:8420/health && curl -sf http://127.0.0.1:8421/health
```

---

## §13 · WHAT IT INHERITS

| Baseline Artifact | Exact Source Path / Revision | Inherited Verbatim vs. Extended |
| :--- | :--- | :--- |
| Xiaomi MiMo-Code Memory Core | `~/Workspace/PRIME-AGENT/vendor/MiMo-Code/packages/cli/src/` (`45` files, `7,080` LOC) | Inherited verbatim for Markdown templates, budgets, validators, BM25 floor, FTS5 reconciler, `History` FTS5, `Splitover`, `SubagentProgressChecker`, `Dream`/`Distill`; decoupled from Effect/TUI. |
| Hydra v4.0 Spec & Reference | `~/Workspace/agent_plugin_boilerplates/hydra-v4.0/` | Inherited XState v5 `AgentActor`, `MessageBoard` schema v2, 3 Lexicons, 5 Engines, `HydraSupervisor`+WAL, 3 Warheads. |
| Hydra Intercom v2 Firewall | `~/Workspace/intercom/design/DESIGN_BLUEPRINT_v2_AUTHORIZATION_FIREWALL.md` | Inherited two-state `bridge_grants` (`armed_a`/`armed_b` compaction disarm + wake-on-inbound + broadcast ban); upgraded authorization parser to System One `:8090`. |
| TencentDB `MemoryCore` TDAI Hooks | `~/TencentDB-Agent-Memory/MemoryCore/src/{core,offload}/hooks/` + `gateway/v2-router.ts` + `offload_server/router.ts` | Consumed unmodified via live `:8420` REST (`/v3/*`, `/v3/meta/agent/*`, `/v2/offload/*`) and `:8421` (`MemoryKnowledge`). |
| EpochSeal v5.2 Baseline | `~/.antigravity-agi/data/repos/epoch-seal` (`b571aac`) | Inherited `active_pins` SHA-16 WAL, `verify_gate.py`, `system_one_judge.py`, `role_gate.py`, `stop_reviewer.py`. |
| Intercom v2.1 Baseline | `~/.antigravity-agi/data/repos/antigravity-intercom` (`06965cc`) | Inherited native `send_message` wakeup, `PostInvocation` anti-stranding guard, uncollapsed `userMessage` chat card projection. |

---

## §14 · THE FILE LAYOUT

```
repos/epoch-seal/
├── mimocode-memory-core/
│   ├── PROVENANCE.json
│   ├── sqlite-driver.ts
│   ├── memory-event-bus.ts
│   ├── epoch-memory-cli.ts
│   ├── memory/                       # paths.ts, reconcile.ts, service.ts, fts-query.ts, write-gate.ts
│   ├── history/                      # service.ts, fts.sql.ts, media.ts, projection.ts, writer.ts
│   ├── session/                      # checkpoint.ts, budgeted-read.ts, prune.ts, auto-dream.ts, trajectory.ts
│   ├── plugin/                       # checkpoint-splitover.ts, subagent-progress-checker.ts
│   ├── tool/                         # memory-path-guard.ts, memory.ts
│   └── prompt/                       # checkpoint-writer.txt, dream.txt, distill.txt
├── hydra-bridge/
│   ├── hydra_bridge.ts               # AgentActor, MessageBoard, 3 Lexicons, 5 Engines, HydraSupervisor
│   └── warheads.ts                   # TaskEvidenceWarhead, RuleConflictWarhead, CrossSessionFileCollisionWarhead
├── plugins/antigravity-swe-core/
│   ├── hooks.json                    # 6 Antigravity input hooks (SessionStart..Stop)
│   └── scripts/
│       ├── tdai_hook.py              # Thin L3 input dispatcher + 14,336B fat-to-file guard
│       ├── tdai_output_hooks.py      # Native TencentDB MemoryCore TDAI output hook driver
│       ├── domain_router.py          # Sticky multi-agent/multi-project meta_agents router
│       ├── tdai_client.py            # Parameterized /v3/* + /v2/offload/* + :8421 client
│       ├── temporal_ticket_fsm.py    # Causal PENDING->CLAIMED->CONSUMED|REVOKED|EXPIRED FSM
│       └── exact_model_worker_mcp.py # Ticket-gated exact-model agy worker launcher
├── scripts/
│   ├── migrate_monolith_agent_to_domains.py
│   └── lint_no_intent_regex.py
├── tests/
│   ├── test_epoch_seal_v6_suite.py
│   ├── test_temporal_ticket_fsm.py
│   └── test_tdai_output_hooks.py
└── decks/
    └── epoch_seal_v6_full.spec.json

repos/antigravity-intercom/
├── plugin/scripts/
│   ├── cross_session_intercom_kernel.py        # Two-state bridge_grants + Hydra intercom_jobs + BUG-IC-01
│   ├── cross_session_intercom_delivery_hook.py # Auto-hydration from TencentDB + uncollapsed card
│   └── intercom_v3_mcp_server.py               # intercom_handover, intercom_ack, intercom_report, intercom_board
├── tests/
│   └── test_intercom_v3_hydra.py
└── decks/
    └── intercom_v3_hydra.spec.json
```

---

## §15 · THE RISK REGISTER

| Rank | Severity | Risk | Concrete Mitigation |
| :--- | :--- | :--- | :--- |
| **R1** | **CRITICAL** | **Recall-to-Capture Echo Loop (`auto-capture` re-ingests injected recall/wakeup blobs into TencentDB L0).** | Cache clean `originalUserText` during `PreInvocation` before prepend/append injection; strip `<relevant-memories>` and `[SNAPCOMPACT WAKEUP]` deterministically before `/v3/conversation/add`; enforced by detector `AP-04`. |
| **R2** | **CRITICAL** | **HTTP `403` Failures on Unregistered Domain `agent_id` Strings Against `:8420/v3/*`.** | Provision every domain via `flock`-serialized `POST /v3/meta/agent/create` + `/v3/meta/agent/list` cache (`tdai-domain-agents.json`); never synthesize raw `agent_id` strings; enforced by `AP-05`. |
| **R3** | **HIGH** | **Hook Subprocess Latency Spike or `>16 KiB` Stdout Overflow Breaking Antigravity CLI/Desktop.** | Keep all 6 Antigravity input hooks `<150ms` p95 by offloading `40%/60%/80%` checkpoint writers and TDAI sync to detached `flock` workers; hard-enforce `<=14,336B` post-JSON-escape stdout + `fat-to-file` spillover (`AP-06`). |
| **R4** | **HIGH** | **False-Positive Blocking or Stale Leakage in Temporal Model Dispatch Tickets.** | Maintain causal ticket lifecycle (`PENDING->CLAIMED->CONSUMED\|REVOKED\|EXPIRED`) with zero `limit=1` blindness, zero short wall-clock expiry on undispatched work, semantic task-signature matching via `:8090`, and exact `PLANNER_RESPONSE.model` comparison (`AP-01`, `AP-02`). |
| **R5** | **HIGH** | **Silent Handover Drops on Post-Restart Cold Sessions (`BUG-IC-01`).** | Compare target `transcript.jsonl` mtime against live `language_server` `/proc/<pid>/stat` boot time; commit every handover to SQLite + TencentDB `handover-<job_id>` + `handover-inbox.md` BEFORE `send_message`, and auto-hydrate on target `SessionStart`/`PreInvocation`. |
| **R6** | **MEDIUM** | **Upstream MiMo-Code TypeScript Extraction Coupling (`Effect` / `drizzle` Leakage).** | Restrict extraction strictly to the 45 audited files (`PROVENANCE.json` SHA-256 locked), replace only the DB driver shim (`sqlite-driver.ts`), and gate Phase 1 on upstream `bun test` parity + block-diff check. |

---

# SUMMARY

EpochSeal v6.0 fuses Xiaomi MiMo-Code's extracted 45-file TypeScript memory operating system, Hydra v4.0's Actor/Board/Lexicon/Supervisor/Warhead coordination bridge, Intercom v3.0's two-state authorization firewall, and TencentDB MemoryCore's native TDAI output hooks into a three-phase, plane-layered architecture bound strictly to Antigravity's six input lifecycle hooks. Each session owns a self-contained five-tier Markdown memory lifecycle (`global`, `project`, `checkpoint` §1–§11, 1-cycle `notes`, and `tasks/*/progress.md`) with asynchronous 40/60/80% background checkpointing, section-aware skeleton injection, verbatim cross-session History FTS5, and `/dream`/`/distill` consolidation, while Hydra v4.0 bridges every session into domain-isolated TencentDB `meta_agents` (`auto-recall`, clean-swap `auto-capture`, `.mmd` task DAGs, and `/v2/offload/*`) without touching user-gated `Threads` or out-of-scope `STTGF`. A System One Paragon (`:8090`) causal temporal-context ticket state machine replaces brittle regexes and `limit=1` windows for multi-message exact-model dispatches and pairwise Intercom arming, validated mechanically through unit parity, block-diff gates, five-lock `bwrap` container testing, and disposable live peer probes.

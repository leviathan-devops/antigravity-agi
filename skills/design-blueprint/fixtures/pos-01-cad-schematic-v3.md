# EPOCHSEAL v6.0 — MIMOCODE OS, PARAGON KERNEL v2, HYDRA BRIDGE & INTERCOM v3.0 CAD BLUEPRINT

**Object:** EpochSeal v6.0 unified memory OS (`mimocode-memory-core` forked from official `https://github.com/XiaomiMiMo/MiMo-Code` `@ a2ad358a`, 51 files), System One Paragon Kernel v2 (forked from `systemone-paragon-kernel-v1`, upgrading ticket enforcement into ONE unified causal temporal-context ticket engine with zero Mode-B `D1..D7` calibration overhead), selective Hydra v4.0 bridge (`70%` TencentDB / `30%` Intercom), native TencentDB `MemoryCore` TDAI output hooks (`:8420/:8421`), and Active Intercom v3.0.
**Manufacture:** Upgraded Antigravity plugins (`~/.gemini/config/plugins/antigravity-swe-core` + `~/.gemini/config/plugins/antigravity-intercom`) plus reusable `systemone-paragon-kernel-v2` boilerplate, verified via 5-lock `bwrap` container testing and disposable live peer E2E probes.
**Class:** `SYSTEM_BLUEPRINT_AND_WORKFLOW_SPEC` · **Version:** 6.1.0-CAD · **Date:** 2026-11-30
**Companion Build Spec:** `Antigravity/docs/EPOCH_SEAL_V6_PARAGON_V2_HYDRA_INTERCOM_V3_L2_SPEC.md` · **Repos:** `repos/epoch-seal` (`b571aac`), `repos/antigravity-intercom` (`06965cc`), `Workspace/agent_plugin_boilerplates/systemone-paragon-kernel-v2`

---

## §0 · THE CONSTRAINT AND THE SPLIT IT FORCES

```
┌──────────────────────────────────────────────────────────────────────────┐
│ SUBSTRATE PHYSICS (FOUR HARD LAWS)                                       │
├──────────────────────────────────────────────────────────────────────────┤
│ L-A  ANTIGRAVITY HOOKS EXECUTE ON SHORT-LIVED SINGLE-TURN SUBPROCESSES   │
│      (16,384B stdout cap; zero in-process RAM across turns). Durable     │
│      state LIVES ON disk (SQLite-WAL + Markdown) ONLY.                   │
│ L-B  TENCENTDB MEMORYCORE (:8420) LIVES ON A REMOTE REST SERVICE         │
│      enforcing registered (team_id, agent_id, user_id) isolation         │
│      (HTTP 403 on unregistered agent_id).                                │
│ L-C  SYSTEM ONE (imajev-4b AT 127.0.0.1:8090) EXECUTES ON LOCAL GPU IN   │
│      ONE FORWARD PASS (noul/choice/score, <=24,000c, batch=32, zero      │
│      text generation) and CARRIES NO session state.                      │
│ L-D  ANTIGRAVITY invoke_subagent CARRIES ONLY A 4-TIER ENUM              │
│      (inherit|flash_lite|flash|pro), NOT exact model IDs; host           │
│      USER_INPUT frames + WAL state carry sole unforgeable authority.     │
└──────────────────────────────────────────────────────────────────────────┘
```

```
                   THE ARCHITECTURAL SPLIT FORCED BY L-A..L-D
                   ══════════════════════════════════════════

   ┌──────────────────────────────────────────────────────────────────────┐
   │  INPUT PLANE (Antigravity 6 Synchronous Hooks, <150ms, <=14,336B)    │
   │  SessionStart · PreInvocation · PreToolUse · PostToolUse · PostInv   │
   │  · Stop  ──► thin stdin/stdout shell ONLY; zero inline LLM writes    │
   └──────────────────┬─────────────────────────────┬─────────────────────┘
                      │ (flagged deltas / tool ops) │ (async detached)
                      ▼                             ▼
   ┌──────────────────────────────────┐  ┌────────────────────────────────┐
   │ SYSTEM ONE PARAGON KERNEL v2     │  │ OFFICIAL MIMOCODE TS MEMORY OS │
   │ (Fork of paragon-kernel-v1)      │  │ (github.com/XiaomiMiMo/        │
   │ • L1 4-Bank LASME (0 GPU clean)  │  │  MiMo-Code @ a2ad358a, 51 F)   │
   │ • L2 Batched :8090 imajev-4b     │  │ • 5-tier Markdown + FTS5       │
   │ • Unified Causal Temporal Ticket │  │ • 40/60/80% flock writer       │
   │   FSM (cf2 HMAC + JG-17 + 0 TTL) │  │ • #2888 overflow + Splitover   │
   │ • Exact-Model agy --model launch │  │ • migration + search-text FTS  │
   └──────────────────┬───────────────┘  └────────────────┬───────────────┘
                      │                                   │ MemoryEventBus
                      ▼                                   ▼
   ┌──────────────────────────────────┐  ┌────────────────────────────────┐
   │ ACTIVE INTERCOM v3.0 (30% Hydra) │  │ TENCENTDB TDAI OUTPUT (70% Hy) │
   │ • Two-state bridge_grants FW     │  │ • 1 team -> N meta_agents      │
   │ • Typed intercom_jobs + triplets │  │ • auto-recall / clean capture  │
   │ • Dual commit BEFORE native      │  │ • .mmd DAG + /v2/offload/*     │
   │   send_message (<1s active wake) │  │ • AgentActor + Supervisor WAL  │
   │ • BUG-IC-01 cold_unloaded wake   │  │ • :8421 Wiki + /dream /distill │
   └──────────────────────────────────┘  └────────────────────────────────┘
                      │                                   │
                      ▼                                   ▼
   ╔══════════════════════════════════════════════════════════════════════╗
   ║ HARD BOUNDARY: ZERO auto-writes to Threads (Brain 3) or Ars Umbris   ║
   ║ (Brain 2); ZERO edits to antigravity-sttgf.                          ║
   ╚══════════════════════════════════════════════════════════════════════╝
```

---

## §1 · THE STACK (PLANES, ONE DEPENDENCY DIRECTION)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ L4  VERIFY    5-lock bwrap container gauntlet (Lock 5 :8090 503/9s) ·    │
│               bun test upstream parity · block-diff · peer E2E probe     │
├─────────────────────────────────▲────────────────────────────────────────┤
│ L3  INPUT     6 Antigravity hooks (SessionStart..Stop) · 14,336B cap +   │
│     PLANE     fat-to-file spill · exact_model_worker_mcp launcher        │
├─────────────────────────────────▲────────────────────────────────────────┤
│ L2  CONTROL   System One Paragon Kernel v2 (Unified Temporal Ticket FSM) │
│     & BRIDGE  · Selective Hydra Bridge (Actor/Supervisor/Evidence/WH) ·  │
│               Active Intercom v3.0 (Two-State FW + active send_message)  │
├─────────────────────────────────▲────────────────────────────────────────┤
│ L1  MEMORY    Extracted Xiaomi MiMo-Code TS OS (51 files @ a2ad358a):    │
│     OS        5-tier MD · 40/60/80% writer · Splitover · ProgressCheck · │
│               migration/search-text · History FTS5 · Dream/Distill       │
├─────────────────────────────────▲────────────────────────────────────────┤
│ L0  DATA &    epoch-markdown/ · SQLite WALs (epoch_continuity,           │
│     TDAI OUT  verify_gate, intercom_board, history_fts) · TencentDB      │
│               MemoryCore TDAI hooks (:8420 /v3/*, /v2/offload/*, :8421)  │
└──────────────────────────────────────────────────────────────────────────┘
  DEPENDENCY DIRECTION: STRICTLY DOWNWARD (L4 ─► L3 ─► L2 ─► L1 ─► L0).
```

| Plane | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| **L0 Data/TDAI** | Clean turn deltas, MD mirrors, >8KB tools | Domain `meta_agents`, L0–L3, `.mmd`, WAL rows | Strips recall tags before capture; zero HTTP 403 | `TDAI_OUTPUT_DEGRADED` -> local WAL retry |
| **L1 MiMo OS** | Transcript slices, `notes.md`, progress | `checkpoint.md` §1–§11, FTS5, `MemoryEventBus` | Watermark moves post-`os.replace` + validate | `CHECKPOINT_VALIDATION_RETRY`; keeps old mark |
| **L2 Control** | `USER_INPUT`, `PreToolUse`, L1 events | Tickets, `AgentActor`, `intercom_jobs`, wakes | Zero intent regex; dual-commit before wake | `BRIDGE_GRANT_DENIED` / `PARENT_MODEL_MISMATCH` |
| **L3 Input** | Antigravity stdin camelCase JSON | `<=14,336B` stdout JSON, `updatedInput`, `{}` | `PostToolUse` emits `{}` strictly | `HOOK_STDOUT_SPILLED_TO_FILE` (`fat-to-file`) |
| **L4 Verify** | Deployed L0–L3 + `:8090` fault proxy | Exit-0 receipts, AST proof, ledger seal | `0` open defects, `0` hook errors, `0` Threads | `CT_PHASE_GATE_REJECTED` blocks deploy |

---

## §2 · THE MACRO ARCHITECTURE IT REUSES (FORK-FIRST + HYDRA AUDIT)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ FOUR VERIFIED PRODUCTION SUBSTRATES (FORK & INTEGRATE — ZERO DUPLICATES) │
├──────────────────────────────┬───────────────────────────────────────────┤
│ 1. OFFICIAL MiMo-Code        │ 2. SYSTEM ONE PARAGON KERNEL v2           │
│ github.com/XiaomiMiMo/       │ Fork of systemone-paragon-kernel-v1       │
│ MiMo-Code @ a2ad358a (Nov30) │ • ONE unified Causal Temporal Ticket FSM  │
│ • 51 files (adds migration + │ • Macro lessons ONLY: cf2: HMAC + JG-17   │
│   search-text + #2888 + #2864│   + NO_TICKET_OBSERVE + F-JGCAST-1        │
│   ; zero vendor clone drift) │ • NO Mode-B static workflow / D1..D7 band │
├──────────────────────────────┼───────────────────────────────────────────┤
│ 3. TENCENTDB MEMORYCORE      │ 4. HYDRA v4.0 SELECTIVE + INTERCOM v2 FW  │
│ :8420 /v3/* + /v2/offload/*  │ • Two-state bridge_grants (compaction     │
│ :8421 MemoryKnowledge Wiki   │   disarms armed_a/b; wake-on-inbound)     │
│ • Consumed unmodified via    │ • Active Antigravity send_message wake    │
│   native TDAI output hooks   │ • Ruthless Hydra 70/30/DROP split below   │
└──────────────────────────────┴───────────────────────────────────────────┘
```

```
         RUTHLESS HYDRA v4.0 AUDIT (15,284 LOC ─► 3 DISJOINT BUCKETS)
         ════════════════════════════════════════════════════════════

  ┌─────────────────────────────┐   ┌─────────────────────────────────────┐
  │ KEEP ─► TENCENTDB / EPOCH   │   │ KEEP ─► ACTIVE INTERCOM v3.0 (30%)  │
  │ (70% OF RETAINED VALUE)     │   │ LAYERED ON ACTIVE send_message      │
  ├─────────────────────────────┤   ├─────────────────────────────────────┤
  │ + AgentActor (XState v5)    │   │ + MessageLexicon + SeverityLexicon  │
  │   live states -> TDAI board │   │   typed HANDOVER/ACK/REPORT/URGENT  │
  │ + AgentHealthLexicon        │   │ + Two-stage read_at vs processed_at │
  │   STUCK / QUOTA / SLOW_LEGIT│   │   intercom_jobs state machine       │
  │ + HydraSupervisor + WAL     │   │ + PermissionWarhead + RoutingWH     │
  │   one_for_one, 10/60s cap   │   │ + EvidenceWarhead (blocks fake DONE)│
  │ + EvidenceEngine + triplets │   │ + Dual-plane write (SQLite + TDAI)  │
  │   {Pattern, State, Evidence}│   │   BEFORE native <1s send_message    │
  │ + BudgetEngine + NodeTree   │   └─────────────────────────────────────┘
  │   session lineage & spend   │
  │ + Memory-Event Warheads     │   ┌─────────────────────────────────────┐
  │   TaskEv · RuleConf · Collis│   │ DROP / OBSOLETE (~55% HYDRA LOC)    │
  └─────────────────────────────┘   ├─────────────────────────────────────┤
                                    │ ✗ RadioCore / ChannelSpace / SubMgr │
  VALUE ADDED TO TENCENTDB:         │   (banned broadcast; Intercom FW)   │
  TDAI stores static facts/scenes;  │ ✗ LoopDriver (while(true) SQL poll; │
  Hydra adds live Actor health,     │   replaced by active send_message)  │
  WAL supervision, cost lineage,    │ ✗ shark-shadow / HydraHooks / tools │
  and tamper-evident triplets.      │   (OpenCode-only; AGY uses 6 hooks) │
                                    │ ✗ PresenceTracker 2m/10m timer      │
                                    │ ✗ Raw body store in MessageBoard    │
                                    │   (superseded by TencentDB offload) │
                                    └─────────────────────────────────────┘
```

---

## §3 · THE PROCESS IT PRESERVES (WIRING & 5-PART LIVE TRACE)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ ANTIGRAVITY 6-HOOK INPUT LOOP ─► MIMOCODE + PARAGON v2 + TDAI + INTERCOM │
└─────────────────────────────────┬────────────────────────────────────────┘
                                  │
  [1. SessionStart] ──────────────┼──► domain_router (sticky meta_agent)
                                  │    ├─► Hydra AgentActor START
                                  │    ├─► MiMo readBudgetedSectionAware
                                  │    ├─► TDAI auto-recall + .mmd DAG
                                  │    └─► Hydrate handover-inbox.md (IC01)
                                  │
  [2. PreInvocation] ─────────────┼──► Paragon v2 :8090 USER_INPUT delta
                                  │    ├─► MINT/REVOKE Temporal Tickets
                                  │    ├─► ARM/REVOKE bridge_grants (FW)
                                  │    ├─► SnapCompact + SyncEngine.drain
                                  │    └─► Cache clean originalUserText
                                  │
  [3. PreToolUse] ────────────────┼──► Escape Hatches FIRST (F-JGCAST-1)
                                  │    ├─► Turn-0 SnapCompact (BUG-ES-09)
                                  │    ├─► MiMo memory-path-guard & gate
                                  │    ├─► Paragon v2 Ticket FSM match:
                                  │    │    ├─ match & parent==target ─► OK
                                  │    │    ├─ match & parent!=target ─► MCP
                                  │    │    └─ unmatched ─► Hydrogen flash
                                  │    └─► CrossSessionFileCollisionWarhead
                                  │
  [4. PostToolUse] ───────────────┼──► Emit {} strictly (Go protojson)
                                  │    ├─► working_surface + History FTS5
                                  │    ├─► Hydra Actor + BudgetEngine
                                  │    └─► TDAI /v2/offload/ingest (>8KB)
                                  │
  [5. PostInvocation] ────────────┼──► Threshold check (40/60/80/88% CRIT)
                                  │    ├─► Detached flock ckpt writer +
                                  │    │   Splitover + #2888 overflow guard
                                  │    ├─► MemoryEventBus ─► Warheads
                                  │    └─► TDAI /v2/offload/compact + L2
                                  │
  [6. Stop] ──────────────────────┴──► Subagent? ─► SubagentProgressChecker
                                       │            (tasks/<TID>/progress)
                                       └─ Primary ─► VerifyGate + Triplets
                                                     + TDAI auto-capture
                                                       (clean swap L0->L3)
```

```
┌─ 5-PART RUNTIME TRACE (CARBON PARENT + NEON TICKET + COLD HANDOVER) ─────┐
│ [1] SETUP                                                                │
│  Parent=Carbon; Msg#2="Dispatch Neon XHigh for memory audit"; Msgs#3..7  │
│  are unrelated follow-ups; +1800s elapsed; Peer B is cold_unloaded=1.    │
│                                                                          │
│ [2] TRACE (PreInvocation -> PreToolUse -> Intercom Handover)             │
│  PreInvocation(Msg#2) ─► :8090 Q_MINT_MODEL_TICKET (p=0.91>=0.68)        │
│    └─► INSERT ticket T-01 {state=PENDING, target=gemini-4-neon-xhigh}    │
│  PreInvocation(Msgs#3..7) ─► Q_MINT=NO_OP ─► T-01 stays PENDING (0 TTL)  │
│  PreToolUse(invoke_subagent Role="Helper") ─► Q_MATCH=0.08 ─► flash      │
│  PreToolUse(invoke_subagent Role="Memory Audit" Model="inherit")         │
│    └─► Q_MATCH=0.93 ─► CLAIM T-01 ─► parent(Carbon)!=target(Neon)        │
│    └─► DENY PARENT_MODEL_MISMATCH ─► route exact_model_worker_mcp(T-01)  │
│  exact_model_worker_mcp ─► agy --model gemini-4-neon-xhigh --effort xh   │
│    └─► Stop ─► SubagentProgressChecker validates tasks/T01/progress.md   │
│    └─► T-01 state=CONSUMED + evidence_triplet committed                  │
│  intercom_handover(A -> B, 6.2KB payload)                                │
│    └─► SQLite intercom_jobs + TDAI handover-J1 + /v2/offload/ingest +    │
│        B/handover-inbox.md ─► /proc/<pid>/stat: cold_unloaded=1          │
│    └─► return COLD_SESSION_PENDING_HYDRATION (zero silent drop)          │
│                                                                          │
│ [3] STATE DELTA                                                          │
│  verify_gate.sqlite: T-01 PENDING->CLAIMED->CONSUMED; hook_errors=0.     │
│  intercom.sqlite: J1 state=SPAWNED, cold_unloaded=1, tdai_offload_id set.│
│                                                                          │
│ [4] NEXT STEP                                                            │
│  When B wakes, SessionStart auto-hydrates handover-inbox.md + TDAI card. │
│                                                                          │
│ [5] PROOF CHECK                                                          │
│  Child transcript PLANNER_RESPONSE.model == "gemini-4-neon-xhigh";       │
│  Threads store.sqlite delta == 0; STTGF git diff == 0.                   │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## §4 · L0 — DATA PLANE & TENCENTDB TDAI OUTPUT SUBSTRATE

```
┌───────────────────────────────┐     ┌────────────────────────────────────┐
│ domain_router.py (Sticky WAL) │     │ TencentDB MemoryCore (:8420/:8421) │
│ • Ignores $HOME/.git (ES-10)  │     │ team_id = team-adidn0gxzr (shared) │
│ • Weights: goal=10 write=5    │     │ owner   = usr-3dknzb0tiq           │
│   cmd=3 read=1                │     ├────────────────────────────────────┤
│ • Switch ONLY if >=65% write  │────►│ /v3/meta/agent/create (flock sync) │
│   share over 2 consec turns   │     │ ├─ agt-example-app               │
└───────────────┬───────────────┘     │ ├─ agt-ag-setup                    │
                │                     │ ├─ agt-jarvis-factory              │
┌───────────────▼───────────────┐     │ ├─ agt-media-hyperframes           │
│ tdai_output_hooks.py          │     │ ├─ agt-aether-graphs               │
│ • auto-recall (/v3/recall)    │────►│ ├─ agt-intercom-board (Hydra jobs) │
│ • auto-capture (CLEAN SWAP:   │     │ ├─ agt-operator-canon (fallback)   │
│   strips <relevant-memories>  │     │ └─ agt-repo-<slug> (>=2 sessions)  │
│   & [SNAPCOMPACT] -> 0 echo)  │     ├────────────────────────────────────┤
│ • before_agent_start (.mmd)   │────►│ /v2/offload/{ingest,query-mmd,     │
│ • after_tool_call (>8KB/4 pr) │     │   compact} + :8421 MemoryKnowledge │
│ • /v3/scenario/write (<=25KB) │     └────────────────────────────────────┘
└───────────────────────────────┘
```

| Component | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `domain_router.py` | Paths, `tool_name`, `conv_id` | Sticky `(domain, agent_id)` | Excludes `$HOME/.git`; `>=65%` x `2` turns | `DOMAIN_ROUTER_FALLBACK` |
| `tdai_output_hooks.py` | Clean turns, MD mirrors, >8KB | `/v3/*`, `/v2/offload/*`, `:8421` | Clean-swap `originalUserText` (0 echo) | `TDAI_OUTPUT_DEGRADED` |
| `tdai_client.py` | `tdai-domain-agents.json` | Provisioned `meta_agents` ID | Registered triple on every `/v3/*` (0 403) | `TDAI_AGENT_PROVISION_FAILED` |
| `sqlite` WAL stores | Hook events, pins, tickets | ACID WAL rows (`busy=8000`) | SHA-16 pins; `BEGIN IMMEDIATE` writes | `SQLITE_LOCK_TIMEOUT` |

```sql
CREATE TABLE IF NOT EXISTS model_dispatch_tickets (
  ticket_id TEXT PRIMARY KEY, conv_id TEXT NOT NULL,
  issued_at_step INTEGER NOT NULL, issued_at_ts REAL NOT NULL,
  verbatim_directive TEXT NOT NULL, task_signature TEXT NOT NULL,
  target_model TEXT NOT NULL, target_effort TEXT NOT NULL DEFAULT 'xhigh',
  requested_count INTEGER NOT NULL DEFAULT 1, remaining_count INTEGER NOT NULL DEFAULT 1,
  state TEXT NOT NULL DEFAULT 'PENDING', claimed_children TEXT NOT NULL DEFAULT '[]',
  hmac_sig TEXT NOT NULL, closed_reason TEXT DEFAULT NULL, updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS session_domain_anchor (
  session_id TEXT PRIMARY KEY, domain_slug TEXT NOT NULL, agent_id TEXT NOT NULL,
  write_score_json TEXT NOT NULL DEFAULT '{}', consecutive_challenger_turns INTEGER DEFAULT 0
);
```

---

## §5 · L1 — OFFICIAL MIMOCODE (`a2ad358a`) TS MEMORY OS

```
┌─ OFFICIAL FORK SOURCE (PINNED COMMIT — ZERO VENDOR DRIFT) ───────────────┐
│ Repo:   https://github.com/XiaomiMiMo/MiMo-Code                          │
│ Commit: a2ad358ac6612a567240e143124b32978f31ebd6 (2026-11-30T10:29:24Z)  │
│ Scope:  51 non-test TS/prompt files -> repos/epoch-seal/                 │
│         mimocode-memory-core/ (PROVENANCE.json SHA-256 locked)           │
│ New vs  + memory/migration.ts · memory/search-text.ts (#2765)            │
│ Oct-21: + #2888 summary-overflow fallback · #2864 409 conflict fix       │
│ Shim:   Drop Effect/Drizzle/TUI -> bind bun:sqlite via sqlite-driver.ts  │
└────────────────────────────────────┬─────────────────────────────────────┘
                                     ▼
┌─ 5-TIER MARKDOWN OS & EVENT BUS (epoch-markdown/) ───────────────────────┐
│ global/MEMORY.md                  ◄── /dream (7d) & /distill (30d)       │
│ projects/<pid>/MEMORY.md (<=10Kt) ◄── CheckpointSplitover (- See shard)  │
│ sessions/<sid>/                                                          │
│   ├── checkpoint.md (§1..§11, <=11Kt, async 40%/60%/80% + #2888 guard)   │
│   ├── notes.md (1-cycle working pad, reconciled into checkpoint)         │
│   ├── handover-inbox.md (Intercom v3 incoming packages)                  │
│   └── tasks/<TID>/progress.md (written-at frontmatter; Stop validated)   │
├──────────────────────────────────────────────────────────────────────────┤
│ READ PATH:  readBudgetedSectionAware (never clips H2 or - See pointers)  │
│             + dual-root FTS5 (BM25 floor 0.15, search-text.ts)           │
│             + verbatim History FTS5 (search / around / get part)         │
│ WRITE PATH: memory-path-guard + write-gate + atomic os.replace           │
│             ──► MemoryEventBus (post-commit) ──► Hydra & TDAI Bridge     │
└──────────────────────────────────────────────────────────────────────────┘
```

| Component | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `memory/` (`paths`, `reconcile`, `service`, `migration`, `search-text`, `write-gate`) | `epoch-markdown/` + query | Dual-root FTS5 BM25 hits (`>=0.15*top`) | Collects both roots before pruning; obeys `disable_write` | `MEMORY_FTS_RECONCILE_FAILED` / `WRITE_GATE_REFUSED` |
| `history/` (`service`, `fts.sql`, `media`, `projection`, `writer`) | `transcript.jsonl` turns | Verbatim `history_fts` (`search`/`around`/`get`) | Never paraphrases; preserves media refs | `HISTORY_INDEX_STALE` |
| `session/` (`checkpoint*`, `prune`, `budgeted-read`, `auto-dream`, `trajectory`) | Fill %, slice, MD tiers | Validated §1–§11 ckpt, `/rebuild` bundle | Watermark moves post-validate + `#2888` guard | `CHECKPOINT_VALIDATION_RETRY` / `CHECKPOINT_WRITER_TIMEOUT` |
| `plugin/` (`checkpoint-splitover`, `subagent-progress-checker`) | PreStop / subagent Stop | Shard splitover + `tasks/<TID>/progress.md` | Enforces `11K`/`10K` caps + `written-at:` §1–§5 | `SPLITOVER_EXTRACT_REQUIRED` / `SUBAGENT_PROGRESS_INCOMPLETE` |
| `tool/memory-path-guard.ts` + `memory-event-bus.ts` | Write path, committed writes | Guard verdict + typed `MemoryEventEnvelope` | Blocks main-agent ckpt hand-edits; post-commit emit | `PATH_GUARD_VIOLATION` / `MEMORY_EVENT_SUBSCRIBER_ERROR` |

```ts
export type MemoryEventKind = "checkpoint.written" | "rebuild.triggered"
  | "notes.reconciled" | "task.done" | "memory.rule_written" | "handover.received";
export interface MemoryEventEnvelope {
  eventId: string; kind: MemoryEventKind; convId: string; domainSlug: string;
  agentId: string; artifactPath: string; watermarkStep: number; sha16: string;
  emittedAtMs: number; metadata: Record<string, unknown>;
}
```

---

## §6 · L2 — PARAGON KERNEL v2, HYDRA BRIDGE & ACTIVE INTERCOM v3.0

```
┌─ SCHEMATIC 6A: SYSTEM ONE PARAGON KERNEL v2 (FORK OF v1 · NO MODE-B) ────┐
│  L0  RoleGate + SpanTagger + AST Stripper (MODEL/USER_INPUT isolation)   │
│                     │                                                    │
│                     ▼                                                    │
│  L1  4-Bank Opposed LASME Lexicons (16 families; BARE_REGEX_REJECTED)    │
│                     │ (flagged candidates ONLY — 0 GPU on clean turns)   │
│                     ▼                                                    │
│  L2  Single-Batch System One (:8090 imajev-4b, batch=32, 5m SHA cache,   │
│      2.5s fail-open Grace Law, 13/13 armed train+holdout SEP>0 lock)     │
│                     │                                                    │
│                     ▼                                                    │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │ UNIFIED CAUSAL TEMPORAL-CONTEXT TICKET FSM (DEFAULT ON · NO D1-D7) │  │
│  │  Macro lessons absorbed from Jev_Gates WITHOUT static Mode-B:      │  │
│  │   [1] cf2: HMAC-SHA256 seal on every SQLite ticket row (<0.1ms)    │  │
│  │   [2] JG-17 monotonic consumption: decrement ONLY on verified OK   │  │
│  │   [3] NO_TICKET_OBSERVE (2807dac): 0 open tickets -> default pin   │  │
│  │   [4] Zero wall-clock TTL on undispatched PENDING tickets          │  │
│  │                                                                    │  │
│  │  USER_INPUT delta ─► :8090 (Q_MINT_MODEL_TICKET | Q_INTERCOM_ARM)  │  │
│  │    ┌─────────┐ ──(explicit revoke)──────────► REVOKED              │  │
│  │    │ PENDING │ ──(>=2 compactions + closed)─► EXPIRED              │  │
│  │    └────┬────┘                                                     │  │
│  │         ▼ (Q_MATCH_DISPATCH_TICKET p>=0.65 + cf2 HMAC valid)       │  │
│  │    ┌─────────┐ ──(child spawn OK & rem==0)──► CONSUMED             │  │
│  │    │ CLAIMED │ ──(child spawn ERR: JG-17)───► rollback PENDING     │  │
│  │    └─────────┘                                                     │  │
│  └──────────────────────────────────┬─────────────────────────────────┘  │
│                                     ▼                                    │
│  L3  Pure BehaviorWatchdogFSM + Synapse + EvidenceTriad (I2 required)    │
│      + SQLite WAL (corrupt->IDLE) + Anti-Mimicry COMPLIANCE_VERIFIED     │
│                                     │                                    │
│                                     ▼                                    │
│  L4  Escape Hatches FIRST (F-JGCAST-1: read/grep/ripwire/pytest/dial     │
│      NEVER blocked) + paragon-ctl dial (<1ms kill switch)                │
└──────────────────────────────────────────────────────────────────────────┘
```

```
┌─ SCHEMATIC 6B: ACTIVE INTERCOM v3.0 (TWO-STATE FW + DUAL COMMIT + IC01) ─┐
│  [Sender A: intercom_handover(to=B, payload)]                            │
│        │                                                                 │
│        ▼                                                                 │
│  ┌───────────────────────────────────────────────────────────┐           │
│  │ 1. TWO-STATE bridge_grants FIREWALL (OMP Intercom v2 law) │           │
│  │    pair_key="<min>|<max>"; armed_a / armed_b cleared on   │           │
│  │    compaction; :8090 Q_INTERCOM_ARM_GRANT (0 regex).      │           │
│  │    DENY if revoked or disarmed ─► BRIDGE_GRANT_DENIED     │           │
│  └───────────────────────────┬───────────────────────────────┘           │
│                              ▼ (armed)                                   │
│  ┌───────────────────────────────────────────────────────────┐           │
│  │ 2. DUAL-PLANE COMMIT BEFORE WAKE (ZERO LOST CONTEXT)      │           │
│  │    ├─► SQLite intercom_jobs (SPAWNED, read_at/processed)  │           │
│  │    ├─► SQLite evidence_triplets {Pattern,State,Evidence}  │           │
│  │    ├─► TencentDB handover-<job_id> (+ /v2/offload >4KB)   │           │
│  │    └─► Target B sessions/<B>/handover-inbox.md            │           │
│  └───────────────────────────┬───────────────────────────────┘           │
│                              ▼                                           │
│  ┌───────────────────────────────────────────────────────────┐           │
│  │ 3. BUG-IC-01 LIVENESS PROBE (/proc/<pid>/stat boot time)  │           │
│  │    ├─ LIVE (transcript mtime >= ls_boot)                  │           │
│  │    │    ─► ACTIVE native send_message (<1s wake + card)   │           │
│  │    └─ COLD (transcript mtime < ls_boot)                   │           │
│  │         ─► cold_unloaded=1 + COLD_SESSION_PENDING_        │           │
│  │            HYDRATION ─► auto-hydrates on B SessionStart   │           │
│  └───────────────────────────────────────────────────────────┘           │
│  WARHEADS: PermissionWH · MessageRoutingWH · EvidenceWH (blocks fake     │
│            VERIFIED_DONE without progress.md exit-0 anchors).            │
└──────────────────────────────────────────────────────────────────────────┘
```

| Component | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `temporal_ticket_fsm.py` | `USER_INPUT` deltas, `PreToolUse` | `model_dispatch_tickets` + route | Zero `limit=1` or short TTL; checks real parent model | `TICKET_UNMATCHED_PIN_ENFORCED` / `PARENT_MODEL_MISMATCH` |
| `hydra_bridge.ts` | Session lifecycle, board, 30s ticks | `AgentActor`, `evidence_triplets`, WAL | Supervisor escalates `10/60s`; zero RadioCore/poll | `HYDRA_SUPERVISOR_ESCALATED` / `EVIDENCE_DROP` |
| `cross_session_intercom_kernel.py` | `bridge_grants`, `intercom_jobs`, `/proc` | Authorized handovers, `send_message` | Default-deny `:8090`; compaction disarms; dual-commit | `BRIDGE_GRANT_DENIED` / `COLD_SESSION_PENDING_HYDRATION` |
| `warheads.ts` (Memory-Event WH) | `MemoryEventEnvelope`, `edit/write` | Allow/block/warn + `evidence_triplets` | Blocks `task.done` w/o exit-0; catches file collision | `TASK_PROGRESS_UNVERIFIED` / `CROSS_SESSION_FILE_COLLISION` |

| Card ID | Instructions | Criteria | Derivation |
| :--- | :--- | :--- | :--- |
| `Q_MINT_MODEL_TICKET` | Classify new `USER_INPUT` + open `PENDING` tickets for explicit model override or revoke. | `MINT`: explicit model/effort command; `REVOKE`: cancel; `NO_OP`: ordinary turn. | `p >= 0.68` from `:8090` calibration sweep (`SEP > 0` holdout, never picked arbitrarily). |
| `Q_MATCH_DISPATCH_TICKET` | Match candidate `(Role, Prompt)` against open `PENDING` ticket `task_signature`s. | `MATCH(ticket_id)` iff candidate executes ticket scope; else `NO_MATCH` -> Hydrogen. | `p >= 0.65` from calibration sweep (0% false-positive leakage). |
| `Q_TICKET_TOPIC_CLOSED` | Judge if `>=2`-compaction-old `PENDING` ticket topic is closed in `checkpoint.md` §1/§4. | `CLOSED` -> `EXPIRED`; `STILL_LIVE` -> keep `PENDING`. | `p >= 0.80` high bar from zero-false-expiry invariant. |
| `Q_INTERCOM_ARM_GRANT` | Classify new `USER_INPUT` + session roster for pairwise Intercom arm/revoke. | `ARM(peer)` / `REVOKE(peer)` / `NO_OP`; replaces brittle regexes. | `p >= 0.72` from `:8090` calibration sweep. |
| `Q_RULE_CONFLICT_AUDIT` | Compare new `decisions-and-pins.md` rule vs top-5 recalled domain rules. | `CONFLICT` -> emit `RULE_CONFLICT_DETECTED` with both citations; else `COMPATIBLE`. | `p >= 0.75` precision-first calibration sweep. |

---

## §7 · L3 — ANTIGRAVITY 6-HOOK INPUT PLANE & EXACT-MODEL LAUNCHER

```
┌─ fn pre_tool_use_model_router(stdin_json, sqlite_wal, transcript) ───────┐
│  1. IF tool in F_JGCAST_1_ESCAPES ──► RETURN allow (<1ms)                │
│  2. IF turn_0_wakeup_pending      ──► inject SnapCompact (BUG-ES-09)     │
│  3. IF tool touches epoch-markdown──► run MiMo memory-path-guard         │
│  4. IF tool == "invoke_subagent":                                        │
│       parent_model = last PLANNER_RESPONSE.model from transcript.jsonl   │
│       open_tickets = SELECT * FROM model_dispatch_tickets                │
│                      WHERE conv_id=? AND state='PENDING'                 │
│       IF open_tickets AND Q_MATCH_DISPATCH_TICKET(role, prompt) >= 0.65: │
│         CLAIM ticket (remaining_count -= 1; hmac_sig verified)           │
│         IF parent_model == ticket.target_model:                          │
│           RETURN allow (Model="inherit" verified safe)                   │
│         ELSE:                                                            │
│           RETURN deny(PARENT_MODEL_MISMATCH,                             │
│             remedy="call exact_model_worker_mcp(ticket_id)")             │
│       ELSE:                                                              │
│         RETURN updatedInput(Model="flash")  # default Hydrogen pin       │
│  5. IF len(utf8(stdout_json)) > 14336:                                   │
│       spill full text -> last-wakeup-full.md (HOOK_STDOUT_SPILLED_TO_FILE│
│       RETURN readBudgetedSectionAware skeleton + path (<=14,336B)        │
└──────────────────────────────────────────────────────────────────────────┘
```

| Hook / Tool | Consumes | Produces | Invariant | On Failure |
| :--- | :--- | :--- | :--- | :--- |
| `tdai_hook.py` (6 hooks) | Stdin camelCase JSON | `<=14,336B` JSON / `{}` on `PostToolUse` | `<150ms` p95; detached `flock` writers | `HOOK_STDOUT_SPILLED_TO_FILE` / `HOOK_FAILOPEN_LOGGED` |
| `cross_session_intercom_delivery_hook.py` | `SessionStart` / `PreInvocation` / `PostToolUse` | Uncollapsed chat card + hydrated context | Auto-hydrates `handover-inbox.md` + TDAI | `COLD_SESSION_PENDING_HYDRATION` |
| `exact_model_worker_mcp.py` | `ticket_id`, `Role`, `Prompt` | Detached `agy --model <M> --effort <E>` | Requires `CLAIMED` HMAC ticket in WAL | `EXACT_MODEL_TICKET_REQUIRED` |

```jsonc
{
  "memory": { "root": "~/.gemini/config/state/epoch-markdown", "bm25_score_floor": 0.15 },
  "checkpoint": { "thresholds": ["40%", "60%", "80%"], "critical_seal_pct": 88, "cap_tokens": 11000 },
  "compaction": { "hook_stdout_hard_cap_bytes": 14336, "tail_turns": 2 },
  "tdai_output_hooks": { "core": "http://127.0.0.1:8420", "wiki": "http://127.0.0.1:8421", "offload_min_bytes": 8192 },
  "paragon_v2": { "url": "http://127.0.0.1:8090", "mint": 0.68, "match": 0.65, "close": 0.80, "arm": 0.72 }
}
```

| Constant | Value | Derivation |
| :--- | :--- | :--- |
| `CHECKPOINT_THRESHOLDS` / `CAP` | `40/60/80%` / `11K` | Verbatim from MiMo-Code `a2ad358a` (`config.ts`, `checkpoint-retry.ts`). |
| `BM25_RELATIVE_SCORE_FLOOR` | `0.15` | Verbatim from MiMo-Code `memory/service.ts` (keeps `#1`, drops tail noise). |
| `HOOK_STDOUT_HARD_CAP_BYTES` | `14,336` | `16,384B` hook stdout cap minus `2,048B` JSON-escape reserve. |
| `OFFLOAD_MIN_BYTES` / `PAIRS` | `8,192B` / `4` | Matched verbatim to TencentDB `MemoryCore` `llm-output.ts`. |
| `SUPERVISOR_MAX_RESTARTS` | `10 / 60,000ms` | Verbatim from `HYDRA_V4.0_L2_SPEC.md` (`MAX_RESTARTS=10`, `WINDOW_MS=60000`). |
| `DREAM` / `DISTILL` INTERVALS | `7d` / `30d` | Verbatim from MiMo-Code `auto-dream.ts`. |

---

## §8 · L4 — VERIFICATION PLANE, DEGRADATION SWITCHES & FAILURE SURFACE

```
┌─ DEGRADATION CIRCUIT MATRIX (NEVER SILENTLY DROP OR CORRUPT) ────────────┐
│                                                                          │
│  [TencentDB :8420/:8421 DOWN] ──► LOCAL FALLBACK (2.5s timeout cap)      │
│     └─► MiMo MD OS + SQLite WAL + FTS5 stay 100% live; queue retry ring; │
│         emit TDAI_OUTPUT_DEGRADED (NEVER stall hook or drop deltas).     │
│                                                                          │
│  [Paragon :8090 503 / 9s DELAY] ──► FAIL-CLOSED ON PRIVILEGED GRANTS     │
│     └─► Deny new overrides/arms; PRESERVE existing PENDING tickets;      │
│         emit PARAGON_JUDGE_DEGRADED (NEVER grant unverified overrides).  │
│                                                                          │
│  [Target Peer cold_unloaded=1] ──► DURABLE QUEUE + AUTO-HYDRATE ON BOOT  │
│     └─► Commit SQLite + TDAI + handover-inbox.md; emit                   │
│         COLD_SESSION_PENDING_HYDRATION (NEVER report fake live wake).    │
│                                                                          │
│  [Hook stdout > 14,336 UTF-8 B] ──► FAT-TO-FILE SPILLOVER                │
│     └─► Write last-wakeup-full.md; return section-aware skeleton + path; │
│         emit HOOK_STDOUT_SPILLED_TO_FILE (NEVER clip JSON mid-string).   │
└──────────────────────────────────────────────────────────────────────────┘
```

```
┌─ COMPLETE NAMED FAILURE SURFACE (22 TOKENS) ─────────────────────────────┐
│ L0: TDAI_OUTPUT_DEGRADED        TDAI_AGENT_PROVISION_FAILED              │
│     SQLITE_LOCK_TIMEOUT         DOMAIN_ROUTER_FALLBACK                   │
│ L1: MEMORY_FTS_RECONCILE_FAILED WRITE_GATE_REFUSED                       │
│     PATH_GUARD_VIOLATION        HISTORY_INDEX_STALE                      │
│     CHECKPOINT_VALIDATION_RETRY CHECKPOINT_WRITER_TIMEOUT                │
│     SPLITOVER_EXTRACT_REQUIRED  SUBAGENT_PROGRESS_INCOMPLETE             │
│ L2: TICKET_UNMATCHED_PIN_ENFORCED  PARENT_MODEL_MISMATCH                 │
│     EXACT_MODEL_TICKET_REQUIRED    BRIDGE_GRANT_DENIED                   │
│     BRIDGE_DISARMED_BY_COMPACTION  COLD_SESSION_PENDING_HYDRATION        │
│     HYDRA_SUPERVISOR_ESCALATED     TASK_PROGRESS_UNVERIFIED              │
│     RULE_CONFLICT_DETECTED         CROSS_SESSION_FILE_COLLISION          │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## §9 · THE DELIVERY (OPTIONS RANKED, IMPOSSIBLE NAMED)

```
┌─ DELIVERY RANKING ───────────────────────────────────────────────────────┐
│ [1 · SELECTED]  Fork Official MiMo-Code TS Core (51 F @ a2ad358a) +      │
│                 Paragon Kernel v2 (fork of v1 · unified causal ticket) + │
│                 Selective Hydra Bridge + Thin Python 6-Hook Shell.       │
├──────────────────────────────────────────────────────────────────────────┤
│ [2 · REJECTED]  Full Python Rewrite of MiMo-Code Memory (7K+ LOC).       │
│                 Drifts from Xiaomi upstream; loses 56 upstream TS tests. │
├──────────────────────────────────────────────────────────────────────────┤
│ [3 · ✗ IMPOSSIBLE — NEVER BUILD]  Synchronous In-Hook LLM Checkpointing  │
│                 + Cross-Session Broker inside Antigravity's Stop Hook    │
│                 without Background Daemon / TDAI Offload. Physically     │
│                 impossible under §0 L-A (16 KiB stdout, subprocess exit, │
│                 Stop continue UI drawer collapse).                       │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## §10 · THE LEARN LOOP

```
┌─ CLOSED-LOOP MEMORY DISTILLATION & PARAGON CALIBRATION ──────────────────┐
│  [Transcripts + History FTS5]                                            │
│         │                                                                │
│         ├──(7d cron)──► /dream (auto-dream.ts + dream.txt)               │
│         │                └─► Verify disk symbols; prune MEMORY <=200L;   │
│         │                    /v3/atomic/delete superseded L1 rules       │
│         │                                                                │
│         ├──(30d cron)─► /distill (auto-dream.ts + distill.txt)           │
│         │                └─► Mine >=2x tool chains; /v3/skill/create     │
│         │                                                                │
│         └──(per turn)─► paragon_calibration_log (prob, verdict, flip)    │
│                          └─► Re-sweep :8090 holdout boundaries.json      │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## §11 · THE ANTI-PATTERNS — WIRED (MECHANICAL DETECTORS)

| ID | Defect Class | Mechanical Detector (Must Fail Non-Zero) |
| :--- | :--- | :--- |
| **AP-01** | `limit=1` or Clock-TTL Ticket Blindness | `test_temporal_ticket_fsm.py` asserts `state == 'CLAIMED'` after 6 msgs + `1800s` (`exit != 0` on block). |
| **AP-02** | Silent Carbon/Hydrogen `Model="inherit"` Lie | `test_temporal_ticket_fsm.py` asserts `PARENT_MODEL_MISMATCH` deny on Carbon->Neon (`exit != 0`). |
| **AP-03** | Regex Intent Whack-a-Mole | `lint_no_intent_regex.py` greps `_NEON_.*RE\|_ALLOW_INTENT_RE`; count `must be 0` (`exit 1`). |
| **AP-04** | Recall-to-Capture Echo Loop | `test_tdai_output_hooks.py` asserts `"[SNAPCOMPACT WAKEUP]"` & `"<relevant-memories>"` `count == 0`. |
| **AP-05** | Unregistered `agent_id` HTTP `403` | `test_tdai_output_hooks.py` probes live `:8420`; asserts `http_status == 200` and `count_403 == 0`. |
| **AP-06** | `>16 KiB` Stdout / Invalid `PostToolUse` | `test_epoch_seal_v6_suite.py` asserts `len(raw_bytes) <= 14336` and `post_tool == "{}"` (`exit != 0`). |
| **AP-07** | Theatrical `VERIFIED_DONE` (`EVIDENCE_DROP`) | `test_intercom_v3_hydra.py` asserts `TASK_PROGRESS_UNVERIFIED` + `EVIDENCE_DROP` refuse (`exit != 0`). |
| **AP-08** | Auto-Write to `Threads` or `STTGF` Drift | `assert_boundaries.sh` asserts `threads/store.sqlite` row delta `== 0` & `sttgf` git status `== 0`. |

---

## §12 · THE BUILD SEQUENCE (3 PHASES WITH FAILABLE EXITS)

```
┌─ PHASE 1: OFFICIAL MiMo-Code FORK + PARAGON KERNEL v2 BOILERPLATE ───────┐
│  • Fork 51 files from github.com/XiaomiMiMo/MiMo-Code @ a2ad358a         │
│    (PROVENANCE.json + sqlite-driver.ts + memory-event-bus.ts + CLI)      │
│  • Fork systemone-paragon-kernel-v1 -> v2 boilerplate (replace static    │
│    jev_ticket.py with unified temporal_ticket_fsm.py: cf2 HMAC + JG-17)  │
│  • Fix BUG-ES-09..12 + exact_model_worker_mcp.py                         │
│  EXIT GATE (PHASE_1_EXIT — FAIL BLOCKS PHASE 2):                         │
│    [1] bun test mimocode-memory-core exits 0 (0 skips) + block-diff 0    │
│    [2] test_temporal_ticket_fsm.py + paragon_v2_selftest.py exit 0       │
└────────────────────────────────────┬─────────────────────────────────────┘
                                     ▼
┌─ PHASE 2: HYDRA 70/30 BRIDGE + TDAI OUTPUT HOOKS + ACTIVE INTERCOM v3.0 ─┐
│  • Build hydra-bridge/ (Actor, HealthLexicon, Supervisor+WAL, Evidence,  │
│    Budget/NodeTree, Memory-Event Warheads — ZERO RadioCore/LoopDriver)   │
│  • Build domain_router.py + tdai_output_hooks.py + monolith migration    │
│  • Overhaul antigravity-intercom v3.0 (bridge_grants :8090 FW, typed     │
│    intercom_jobs, dual-commit BEFORE send_message, BUG-IC-01 cold wake)  │
│  EXIT GATE (PHASE_2_EXIT — FAIL BLOCKS PHASE 3):                         │
│    [1] Live :8420 /v3/meta/agent/list >=8 domains, 0 HTTP 403, 0 echo    │
│    [2] test_intercom_v3_hydra.py + lint_no_intent_regex.py exit 0        │
└────────────────────────────────────┬─────────────────────────────────────┘
                                     ▼
┌─ PHASE 3: 6-HOOK RUNTIME MERGE + 5-LOCK bwrap GAUNTLET + LIVE PEER E2E ──┐
│  • Wire 6 input hooks (<150ms, 14,336B fat-to-file, detached flock)      │
│  • Run Phase A + Phase B (5-lock bwrap w/ :8090 503/9s fault proxy) +    │
│    Phase C1/C2 dual-auditor tree_sha256 ledger sign-off                  │
│  • Run release-gated deploy.sh + disposable peer-A -> peer-B live E2E    │
│  EXIT GATE (PHASE_3_EXIT — FAIL BLOCKS SHIP):                            │
│    [1] testing_lifecycle_ledger.py verify-release-gate == UNLOCKED       │
│    [2] Live probe proves <1s wake + Neon XHigh transcript model + 0 err  │
└──────────────────────────────────────────────────────────────────────────┘
```

## Scope

Upgrades `antigravity` lifecycle `hooks` (`<=14,336B` `stdout`), persistent SQLite WAL `state`, the `split` between input hooks and TencentDB TDAI output hooks, official MiMo-Code TS `memory` OS, Paragon Kernel v2 `model` ticket dispatch, and Active Intercom v3.0 across `repos/epoch-seal`, `repos/antigravity-intercom`, and `repos/systemone-paragon-kernel-v2`.

## Acceptance Criteria

1. **Live MiMo-Code Memory OS (`AC-01`):** `epoch-memory-cli.ts` against a live Antigravity `session` writes validated `checkpoint.md`, `MEMORY.md`, and `tasks/<TID>/progress.md` with durable `state`, passes `bun test` (`0` skips) and block-diff parity, and returns verbatim `sqlite` `History` FTS5 hits.

2. **Live Paragon v2 Kernel Temporal Ticket & Exact-Model Dispatch (`AC-02`):** Under 5-lock `bwrap` headed `antigravity` `hooks`, the Paragon v2 `kernel` handles a 7-message burst with Neon XHigh in msg `#2` + `1800s` delay by holding `state='PENDING'` in `verify_gate.sqlite::model_dispatch_tickets`, blocks blind `Model="inherit"` on a Carbon parent with `PARENT_MODEL_MISMATCH`, spawns a live `agy --model gemini-4-neon-xhigh --effort xhigh` child process verified via child `PLANNER_RESPONSE.model`, and pins unrelated subagents to `flash`.

3. **Live TencentDB TDAI Output Split & Multi-Agent Isolation (`AC-03`):** The architectural `split` across all 6 `antigravity` input `hooks` and the live HTTP daemon at `http://127.0.0.1:8420` (`MemoryCore`) and `http://127.0.0.1:8421` (`MemoryKnowledge`) provisions `>=8` domain `meta_agents` (`0` HTTP `403`), runs clean-swap `auto-capture` (`0` echo tags), ingests `>8KB` via `/v2/offload/ingest`, queries `.mmd`, and keeps `sqlite` `session_domain_anchor` `state` sticky.

4. **Live Hydra + Active Intercom v3.0 (`AC-04`):** Disposable live `probe-A -> probe-B` executes `1->3` `intercom_handover` (`>4KB`), persists `bridge_grants`, `intercom_jobs`, `evidence_triplets`, and TencentDB `handover-<job_id>` `state`, proves `<1s` native `send_message` wake, compaction disarm, `BUG-IC-01` cold-session hydration, and `TaskEvidenceWarhead` refusal on unverified `VERIFIED_DONE`.

5. **Live Fault-Injected Stdout Cap & Boundary Invariance (`AC-05`):** Under Lock 5 `:8090` HTTP 503 + `9.0s` delay, all 6 `antigravity` `hooks` emit `<=14,336B` `stdout` (`fat-to-file` spillover verified), `PostToolUse` emits `{}` `stdout`, `verify_gate.sqlite::hook_errors` `state` count `== 0`, `Antigravity/threads/store.sqlite` delta `== 0`, and `repos/antigravity-sstgf-v2` git status `== 0`.

```bash
bun test --cwd ~/.antigravity-agi/data/repos/epoch-seal/mimocode-memory-core
python3 ~/.antigravity-agi/data/repos/epoch-seal/scripts/lint_no_intent_regex.py
python3 ~/.antigravity-agi/data/repos/epoch-seal/tests/test_temporal_ticket_fsm.py
python3 ~/.antigravity-agi/data/repos/antigravity-intercom/tests/test_intercom_v3_hydra.py
curl -sf http://127.0.0.1:8420/health && curl -sf http://127.0.0.1:8421/health
```

---

## §13 · WHAT IT INHERITS

```
┌─ PINNED UPSTREAM PROVENANCE ─────────────────────────────────────────────┐
│ MiMo-Code      https://github.com/XiaomiMiMo/MiMo-Code @ a2ad358a (51 F) │
│ Paragon v1->v2 agent_plugin_boilerplates/systemone-paragon-kernel-v1     │
│                (+ cf2/JG-17 macro lessons ONLY; NO Mode-B D1..D7 band)   │
│ Hydra v4.0     agent_plugin_boilerplates/hydra-v4.0 (70% TDAI / 30% IC)  │
│ Intercom v2 FW Workspace/intercom/DESIGN_BLUEPRINT_v2_AUTH_FW.md  │
│ TencentDB      TencentDB-Agent-Memory/MemoryCore (:8420/:8421 REST)      │
│ Baselines      repos/epoch-seal (b571aac) · repos/antigravity-intercom   │
│                (06965cc)                                                 │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## §14 · THE FILE LAYOUT

```
┌─ MANUFACTURED REPOSITORY TOPOLOGY (100% WIRED) ──────────────────────────┐
│ Workspace/agent_plugin_boilerplates/systemone-paragon-kernel-v2/  │
│ ├── src/                                                                 │
│ │   ├── host_seams.py             # Decoupled redact/subagent/turns      │
│ │   ├── role_gate.py              # L0 fail-closed transcript filter     │
│ │   ├── lasme_lexicon.py          # L1 16 4-bank opposed PatternFamily   │
│ │   ├── system_one_judge.py       # L2 batched :8090 + 5m cache + 2.5s   │
│ │   ├── temporal_ticket_fsm.py    # L2 Unified causal ticket + cf2+JG-17 │
│ │   ├── actor_store.py            # L3 SQLite-WAL + dynamic env paths    │
│ │   └── paragon_fsm.py            # L3 pure FSM + EvidenceTriad I2       │
│ └── tests/paragon_v2_selftest.py  # Boilerplate release gate             │
│                                                                          │
│ repos/epoch-seal/                                                        │
│ ├── mimocode-memory-core/                                                │
│ │   ├── PROVENANCE.json           # SHA-256 lock vs a2ad358a (51 files)  │
│ │   ├── sqlite-driver.ts          # bun:sqlite / node:sqlite shim        │
│ │   ├── memory-event-bus.ts       # Post-commit typed event bus          │
│ │   ├── epoch-memory-cli.ts       # CLI bridge for 6 AGY input hooks     │
│ │   ├── memory/                   # paths,reconcile,service,migration,   │
│ │   │                             # search-text,write-gate               │
│ │   ├── history/                  # service,fts.sql,media,projection     │
│ │   ├── session/                  # checkpoint,budgeted-read,auto-dream  │
│ │   ├── plugin/                   # checkpoint-splitover,progress-check  │
│ │   └── tool/                     # memory-path-guard.ts                 │
│ ├── hydra-bridge/                                                        │
│ │   ├── hydra_bridge.ts           # Actor,Health,Supervisor+WAL,Evidence │
│ │   └── warheads.ts               # TaskEv,RuleConflict,FileCollision    │
│ ├── plugins/antigravity-swe-core/                                        │
│ │   ├── hooks.json                # 6 Antigravity input hooks            │
│ │   └── scripts/                                                         │
│ │       ├── tdai_hook.py          # Thin L3 dispatcher + 14,336B guard   │
│ │       ├── tdai_output_hooks.py  # Native TencentDB TDAI output driver  │
│ │       ├── domain_router.py      # Sticky meta_agents router            │
│ │       ├── tdai_client.py        # /v3/* + /v2/offload/* + :8421 client │
│ │       └── exact_model_worker_mcp.py # Ticket-gated exact-model launch  │
│ ├── scripts/                                                             │
│ │   ├── migrate_monolith_agent_to_domains.py                             │
│ │   ├── lint_no_intent_regex.py                                          │
│ │   └── assert_boundaries.sh                                             │
│ ├── tests/                                                               │
│ │   ├── test_epoch_seal_v6_suite.py                                      │
│ │   ├── test_temporal_ticket_fsm.py                                      │
│ │   └── test_tdai_output_hooks.py                                        │
│ └── decks/epoch_seal_v6_full.spec.json                                   │
│                                                                          │
│ repos/antigravity-intercom/                                              │
│ ├── plugin/scripts/                                                      │
│ │   ├── cross_session_intercom_kernel.py        # FW + jobs + BUG-IC-01  │
│ │   ├── cross_session_intercom_delivery_hook.py # Hydrate + card project │
│ │   └── intercom_v3_mcp_server.py               # handover/ack/report    │
│ ├── tests/test_intercom_v3_hydra.py                                      │
│ └── decks/intercom_v3_hydra.spec.json                                    │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## §15 · THE RISK REGISTER

| Rank | Sev | Risk | Concrete Mitigation |
| :--- | :--- | :--- | :--- |
| **R1** | **CRIT** | Recall-to-capture echo loop re-ingests injected recall into TencentDB L0. | Clean-swap `originalUserText` before `/v3/conversation/add`; gated by `AP-04`. |
| **R2** | **CRIT** | HTTP `403` on unregistered domain `agent_id` strings at `:8420/v3/*`. | `flock`-serialized `/v3/meta/agent/create` + cache (`tdai-domain-agents.json`); gated by `AP-05`. |
| **R3** | **HIGH** | Hook latency spike or `>16 KiB` stdout overflow breaks Antigravity parser. | Detached `flock` writers (`<150ms` p95) + `14,336B` `fat-to-file` guard (`AP-06`). |
| **R4** | **HIGH** | False blocks or silent model lies in subagent override dispatch. | Paragon v2 unified causal ticket FSM (`cf2:` + `JG-17`) + `PLANNER_RESPONSE.model` check (`AP-01`, `AP-02`). |
| **R5** | **HIGH** | Silent handover drops on post-restart cold sessions (`BUG-IC-01`). | Dual-commit SQLite + TDAI + `handover-inbox.md` before wake; `/proc` liveness + auto-hydrate. |
| **R6** | **MED** | Upstream MiMo-Code extraction coupling (`Effect`/`drizzle`). | Fork pinned 51 files (`a2ad358a`, `PROVENANCE.json`) + `sqlite-driver.ts` + upstream `bun test`. |

---

# SUMMARY

EpochSeal v6.0 assembles four verified production substrates into a strictly downward plane-layered architecture: official Xiaomi MiMo-Code (`github.com/XiaomiMiMo/MiMo-Code @ a2ad358a`, 51 TypeScript/prompt files) as the per-session five-tier Markdown memory OS with asynchronous 40/60/80% checkpointing, Splitover, `#2888` overflow fallback, and verbatim History FTS5; System One Paragon Kernel v2 (forked from `systemone-paragon-kernel-v1`) embedding ONE unified causal temporal-context ticket state machine (`PENDING -> CLAIMED -> CONSUMED | REVOKED | EXPIRED`, fortified with `cf2:` HMAC sealing, `JG-17` monotonic rollback, and `NO_TICKET_OBSERVE` isolation over `:8090` `imajev-4b`, with zero Mode-B `D1..D7` calibration bloat); selective Hydra v4.0 modules adding live `AgentActor` health, WAL supervision, and tamper-evident `evidence_triplets` to domain-isolated TencentDB `MemoryCore` TDAI output hooks (`70%`) while upgrading Intercom v3.0 (`30%`) over active native `send_message` with a two-state authorization firewall and `BUG-IC-01` cold-session hydration—all driven through Antigravity's six bounded (`<=14,336B`) input hooks without touching `Threads`, `Ars Umbris`, or `STTGF`.

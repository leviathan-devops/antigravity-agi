---
name: threads-manager
description: Operate Antigravity's Threads Manager (`threads-manager` MCP — 19 tools) to persist and retrieve cross-session durable facts (`threads_persist_durable_facts`, `threads_get_durable_facts`), log P0 postmortems (`micro/debug-log`), manage CSA/journal threads (`paragon-csa`, `antigravity-journal`), and enforce user-gated writes with one-way `Threads -> TencentDB` synchronization. Use whenever the operator says "persist durable facts", "get durable facts", "get context from session X", "log to debug-log", "threads manager", "update threads", or asks to navigate/audit the journal-thread corpus.
---

# Threads Manager — Antigravity-Native Threads MCP + Corpus Manager

## ANTIGRAVITY-NATIVE `threads-manager` MCP (2026-11-25 Cutover — 19 Tools)

- **Store:** `~/.antigravity-agi/data/threads/store.sqlite` → mirrored to `Workspace/THREADS/antigravity/` (`antigravity/main`). Historical Aether (`~/.omp/threads/store.sqlite`) is strictly READ-ONLY (`AETHER_HISTORICAL_FREEZE_REFUSED`).
- **Strictly User-Gated Writes:** ZERO autonomous writes to Threads by primary agents or subagents (`PreToolUse` mechanically refuses with `THREADS_USER_GATE_REFUSED` unless the operator explicitly authorizes a Threads write in the current request).
- **One-Way Synchronous Link (`Threads ──► TencentDB`, NEVER `TencentDB ──► Threads`):** Every authorized Threads write or durable-facts read automatically mirrors/absorbs into TencentDB L0→L1 atomic facts + FTS5 KB catalog via `PreToolUse` (SHA-256 deduplicated).

### Key Durable-Facts Cross-Session Verbs
1. **`threads_persist_durable_facts(session, facts, title?, tags?, slug="antigravity-journal")`** *(user-gated)*
   - Creates if missing or appends to `micro/durable-facts-<norm(session)>` with a persistent gap watermark (`durable_facts_watermarks`) tracking the delta since the last persisted durable fact, and mirrors one-way into TencentDB L0→L1 + FTS5 KB card `durable-facts-<session>`.
2. **`threads_get_durable_facts(session="", keywords="", slug="antigravity-journal", window=1, around_entry=0, top_k=4)`**
   - Selects `micro/durable-facts-<session>` (or searches across all `micro/durable-facts-*` when `session=""` / `"all"`).
   - Runs hybrid semantic (`nomic-embed` `:18082`) + keyword search, returns a full **Temporal Map** (`#1..#N`, timestamps, line ranges) + exact navigated matching sections + `±window` chronological neighbors, absorbs any un-mirrored Threads entries one-way into TencentDB, and co-recalls linked TencentDB L1 atomic facts.
   - CLI fallback (for live sessions prior to MCP refresh): `python3 ~/.gemini/config/plugins/antigravity-swe-core/scripts/antigravity_threads.py get-durable-facts --session system-admin --keywords "LASME, SystemOne"`.
3. **Standardized Microthreads on `antigravity-journal`:**
   - `micro/durable-facts-<session>` — per-session durable atomic facts ledger.
   - `micro/debug-log` — standardized failure postmortems & debug log.
   - `micro/system-log` — major harness milestone changelog.

---

**Announce:** Using threads-manager skill.

OMP: corpus + 1-way mimo subscribe is
`bun ~/Workspace/OMP/threads/omp-threads.ts`
(status|threads|sync|watch). mimo `tick-main.ts` is not run from this desk.

A manager machine over the journal-thread corpus. **The registry is the denominator** — one probe per
registry row, tagged by kind. Built FROM the manager-machine boilerplate (SQLite-WAL-only-truth,
`Desired` probes, reconcile tick, deny-by-default gate, yield-on-user, grace law).

## STEP 0 — Read the design

`reports/ThreadsManager_Blueprint.md` (the design of record) · `reports/Journal_Thread_Architecture_Blueprint.md`
(the 3-level model) · the manager-machine README (the substrate's laws).

## THE THREE LEVELS AND THEIR CONTRACTS

| Level | Kind | Contract | The key law |
|---|---|---|---|
| 1 | `log` | must stay **READABLE** | **G4** — >15 entries with no library entry = `stream-outgrew-library` |
| 2 | `master` | must stay **CURRENT** | **M2** — every LIVE STATE claim must re-measure true |
| 3 | `shared` | must stay **COHERENT** | **S2/S3/S6** — roster · attribution · secret-free |

**A thread is never judged by another kind's contract.** Judging across kinds produces noise that
trains the operator to ignore the manager.

## THE LAW THAT MAKES IT SAFE (LAW 3 — the mechanical/semantic split)

**The manager may fix BOOKKEEPING; only an author may fix MEANING.**

```
  MECHANICAL drift → HEAL (idempotent, no judgement)
    · a file with no registry row        → add the row
    · a departed member                  → mark alive=0
    · a diverged mirror                  → regenerate from the table

  SEMANTIC drift → RAISE (never auto-fix)
    · a master thread's stale live claim → raise WITH the true value
    · a stream that outgrew its library  → raise: propose consolidation
    · an unattributed / secret-shaped entry → raise CRITICAL
```

*A manager that rewrites a library's claims is a manager that can silently corrupt the record.*
The fleet implements this by **omitting the heal verb** on semantic-only drift, so the substrate
reports a clean `raise` instead of logging a refusal as an error.

## THE COMMANDS (the CLI — the skills panel is the manager's front end)

```bash
cd <workspace>/.mimocode/thread-manager
bun run tick-main.ts status    # the corpus: N threads by kind, files present, registry format
bun run tick-main.ts tick      # run ONE reconcile tick (observe → diff → heal|raise → journal)
bun run tick-main.ts stale     # THE STALE-CLAIM REPORT (M2 — the highest-value output)
bun run tick-main.ts who       # the corpus membership view
bun run tick-main.ts resume    # the interrupted-action sweep (crash-first rows)
```

**The stale report is the design's reason to exist.** It re-measures every mechanically-checkable
LIVE STATE claim against reality and names the stale ones with the true value.

## THE MECHANISM (why it is a manager and not a script)

```
  A SCRIPT   runs once, when someone remembers    → threads drift silently
  A MANAGER  observes on a cadence, diffs, heals or raises → drift is a DIFF,
             and a diff is actionable
```

**Every probe is `observe()` = a FRESH measurement, never cached** (the substrate's law). The registry
is read fresh each tick; a file's bytes are read fresh; the live binary sha is re-measured.

## THE CADENCE

A `loop`/cron job (the workspace's proven mechanism). **Name the cadence explicitly** —
`<20 minutes>` silently defaults to 10m. The tick **yields when the user is active** (the yield is
the result, journaled) and is **leader-elected** via flock (two ticks = duplicate heals).

## THE HONEST LIMITS (state these, never hide them)

- **Prose claims are UNMEASURABLE.** The M2 detector handles claims with a probe (a binary sha, a
  container's existence, a counter). A claim like *"the module is well-factored"* has no measurement —
  it is reported unmeasurable, **never silently counted as compliant**.
- **Shared threads do not exist yet** — the S-family laws are designed against the intercom producer.
- **The manager proposes; it never drafts.** Consolidation is semantic work.

## RED FLAGS — STOP

- A semantic drift AUTO-REWRITTEN (Law 3 violation — the corruption class)
- A tick claiming "all compliant" without naming the unmeasured surface
- Two ticks running (no leader lock)
- Editing a thread's STREAM (only the library is ever refreshed; the stream is append-only)
- A manager deployed with no kill path

## KILL PATH (mandatory — a manager nobody can stop is a zombie factory)

Stop the loop/cron job that runs the tick, then retire the DB:
`~/.manager-machine/threads/store.sqlite` (+ `-wal`, `-shm`) and `journal.jsonl`.

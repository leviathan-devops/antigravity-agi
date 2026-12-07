---
name: build-manager-machine
description: Build a manager machine for any domain or session — SQLite-WAL-only-truth store, re-fireable auth FSM, crash-first WorkLedger, dual-check health probes, reconcile-or-raise tick, bounded pools with 3-strike circuit breaker, deny-by-default Gate, plus thin CLI+MCP control plane. Use when the user says "build a manager", "manager machine", "set up orchestration", "need a control plane", "supervise background work", or any domain needs durable multi-process coordination that survives restarts.
---

# Build Manager Machine — Durable Control Plane, Deployed (Antigravity)

**Announce:** Using build-manager-machine skill.

Build a durable control plane backed by the canonical `manager-machine` boilerplate: SQLite-WAL-only-truth, re-fireable authorization FSM, crash-first rows, dual-check health probes, reconcile-or-raise ticks, bounded pools with 3-strike circuit breaker, deny-by-default gating, and a thin CLI + MCP control-plane surface (CanvasApp / Jev / JAM pattern).

## STEP 0 — Extract Domain / Session Context

1. **Recall active state:** call `tdai_recall` + `tdai_kb_lookup` for existing managers/resources so you never duplicate a running control plane.
2. **Enumerate managed resources:** list the exact CLIs, daemons, crons, APIs, cloud planes, or workers to supervise. If NOTHING needs managing, STOP and say so.
3. **Identity:** choose a unique consumer identity string (e.g. `gemini-suite-manager`, `cloudflare-manager`). `Gate` denies everything except this identity.
4. **DB & Home path:** isolate every manager in its own home directory (e.g. `~/.antigravity-agi/data/managers/<slug>/` with SQLite WAL store at `~/.manager-machine/<slug>/store.sqlite`, overrideable via `MM_DB`). Never share one DB across two managers.

## STEP 1 — Inject the Canonical Boilerplate (Copy, Never Rewrite)

Copy the boilerplate into the manager directory — NEVER edit the boilerplate source tree itself:

```bash
cp -r "~/Workspace/agent_plugin_boilerplates/manager-machine" "<dest>/manager-machine"
cd "<dest>/manager-machine" && ~/.bun/bin/bun test test/   # MUST be 25/25 pass (66 expects) before wiring
```

A red battery = STOP, fix runtime/permissions, never wire a broken machine.

## STEP 2 — Wire the Fleet + Single Unified CLI + Thin MCP Forwarder

1. **Fleet (`<dest>/fleet.ts`):** implement ONE `Desired` probe per managed resource (`observe` = fresh measurement, never cached; `heal` = idempotent action). Wrap every state-changing verb in `WorkLedger.start(id)` → action → `checkpoint()`/`finish()`, and gate every entry via `new Gate(identity)`.
2. **Single Unified CLI (`<dest>/cli.ts` + symlink `~/.local/bin/<short-cmd>`):** expose all domain verbs + mandatory manager-machine verbs (`status`, `doctor`, `tick`, `journal`, `resume`, `audit`, `kill-path`) with `--json` output and typed refusals (`REFUSED <TOKEN> — <detail>`).
3. **Thin MCP Forwarder (`<dest>/mcp/server.mjs` + `actions.json`):** newline-delimited JSON-RPC 2.0 stdio forwarder over the CLI (exact CanvasApp/Jev pattern: validates against `actions.json`, spawns CLI with process-group timeout, exposes ONE unified verb-dispatched MCP tool, zero duplicated business logic). Register in `~/.gemini/config/mcp_config.json`.
4. **Progressive-Disclosure Skill:** write `~/.gemini/config/skills/<slug>/SKILL.md` so future agents operate the manager cleanly.

### Non-Negotiable Laws (Enforced by the Battery)
- `WorkLedger.start(id)` BEFORE firing work — crash-first rows feed `resumePlan(id)`.
- `tick()` yields when user is active and NEVER throws out (grace law).
- Deny-by-default: every entry checks `Gate.check` first.
- Failures are VALUES (`PoolResult.error`), never thrown across the tick; 3-strike `CircuitBreaker`.
- Kill = checkpoint + journal close row, never bare terminate.
- Never write files without `atomicWrite`; never remove without `unlinkExact`.

## STEP 3 — Prove It Live (4 Mandatory Receipts)

1. `bun test test/` — 25/25 tests (66 expects) still GREEN after wiring.
2. Live `tick()` against the REAL fleet — paste the journal tail (`journal.jsonl`) as proof.
3. Crash-resume proof (`WorkLedger.start(id)` → simulated interruption → `sweep()` + `resumePlan(id)` recovers the NULL-terminal row).
4. Live MCP stdio handshake (`initialize` + `tools/list` + real `tools/call` returning valid JSON).

## STEP 4 — Hand Off (Persist + Document Kill Path)

- Persist DB path, identity, CLI/MCP paths, and kill path to **TencentDB** (`tdai_kb_card_upsert` / `tdai_store_fact`) and **`antigravity-journal`** (`threads_append`).
- Name the explicit kill path (how to disarm timers/loops and retire the DB). No kill path = do not deploy.

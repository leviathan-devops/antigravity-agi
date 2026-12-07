---
name: runtime-vs-source-system-audit
description: Audit a build as a RUNNING SYSTEM, never from unit/source tests — uncover built-but-not-wired modules, gates that reject everything, self-defeating gates, false-green daemon probes, and dead/inert pipelines. Ported from OMP `runtime-vs-source-system-audit`.
---

# Runtime-vs-Source System Audit (Antigravity Port)

> Ported from OMP `~/.omp/agent/managed-skills/runtime-vs-source-system-audit/SKILL.md` for Antigravity live-system forensic audits.

**THE RULING:** Source tests (`bun test`, `go test`, `pytest`, `tsc`) are slop as proof of a working system. They prove code compiles and runs inside a test harness — they prove **NOTHING** about the live running system.

## EVIDENCE HIERARCHY (Cite Only Tiers 1–4 as Live Proof)

| Tier | Subject | Required Measurement |
| :--- | :--- | :--- |
| **1** | **RUNNING PROCESS & GUI WINDOW** | `ps -eo pid,tty,lstart,cmd`, real Electron/desktop window PID (never confuse a background `daemon-entry.js` or `ao daemon` with a headed desktop app), `journalctl --user -u <unit>` |
| **2** | **REAL EXTERNAL / RUNTIME API** | Live `orca status`, live `:3001/api/v1/sessions`, live `gh pr view`/`diff`, live `:4102` session state — verbatim response bodies |
| **3** | **DEPLOYED ARTIFACT & HOOK** | `sha256sum` & live firing on real input, not repo source |
| **4** | **LIVE DATA STORES** | Real row counts in `jobs.db`, `factory-threads.sqlite`, `~/.factory-intercom/*.sqlite`, Team-2 TDAI, `/srv/thanatos/LEDGER/LEDGER.jsonl` |
| **—** | **NEVER LIVE PROOF** | `bun test`, `tsc`, synthetic bursts, self-authored fixtures, dashboard status dots |

## THE FIVE RUNTIME DEFECT CLASSES
1. **Built-but-not-wired:** Module exists and passes unit tests, never called from the live entry point (`jarvis-factory-intercom`, `factory-sttgf-mux`, Team-2 Factory Memory during PR #8).
2. **Proxy-green-for-dead-runtime:** Health check passes on a stale daemon or bare port (`pgrep -f /opt/Orca/orca-ide` matching dead `daemon-entry.js`; `:3001/healthz` matching headless `ao daemon` with `0` Electron windows).
3. **Silent backend substitution:** Named executor silently routes to a banned or wrong backend (`opencode-thanatos-exec.sh` -> `omp --print`; `omp-orca-exec.sh` -> `foreman-executor`).
4. **Gate-that-cannot-fire / wrapper-blindness:** Guard inspects outer argv (`_headed-exec-common.sh` banning `--print`) while inner helper hardcodes the banned flag (`omp-executor:55`).
5. **Populated-but-empty / audit-only stage:** Subsystem boots cleanly and serves `200 OK` while its production store has `0` real job rows (`run_activity_events = 0`, Team-2 TDAI = `0 memories`, `codebase-holograms` = `0 PRs`).

## TERMINATION TEST
Every defect is confirmed ONLY by executing the real runtime probe and pasting verbatim output. Every fix must re-run the **exact same runtime probe** that exposed the defect.

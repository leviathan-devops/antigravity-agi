---
name: live-enforcement-forensics
description: Measure whether live enforcement layers (Antigravity STTGF v2.5 hooks, Factory STTGF mux, Paragon gates, EpochSeal hooks) ACTUALLY fired mechanically during a session vs appearing only as prose/comments — classify MECHANICAL vs PROSE-ONLY, compare deployed plugin artifacts vs source repos, audit SQLite evidence tables, and forbid synthetic harnesses. Ported from OMP `live-enforcement-forensics`.
---

# Live Enforcement Forensics (Antigravity STTGF Port)

> Ported from OMP `~/.omp/agent/managed-skills/live-enforcement-forensics/SKILL.md` and adapted for Antigravity's lifecycle hooks (`PreToolUse`, `PostToolUse`, `PreInvocation`, `Stop`), `antigravity-sstgf-v2`, `jarvis-factory-sttgf`, and `sttgf_evidence.sqlite` / `transcript.jsonl`.

Measure whether an enforcement layer **ACTUALLY fired mechanically** on the real session — never trust that a rule exists in source code or appears in prose.

## THE THREE LAWS

### 1. MECHANICAL vs PROSE-ONLY
```text
MECHANICAL  = a LIVE refusal recorded in transcript.jsonl:
              (a) "tool call denied by pre-tool hook: <TOKEN>"
              (b) PostToolUse / Stop hook rejection / bounce with live exit != 0
              (c) Live row written to sttgf_evidence.sqlite / verify_gate.sqlite
PROSE-ONLY  = token string inside thinking, docs, comments, scripts, or tool stdout
              * NOT A FIRING.
```
Always report the **ratio (`live mechanical firings : prose mentions`)** AND the **under-firing list** (every violation that occurred in the session while the enforcement layer stayed completely silent).

### 2. DEPLOYED IS NOT SOURCE
Always compare `mtime` and `sha256sum` between the live deployed plugin directory (`~/.gemini/config/plugins/<plugin>/`) and the development repository (`~/.antigravity-agi/data/repos/<repo>/`). A rule edited in a repo but not deployed is dead.

### 3. THE REAL SESSION IS THE RIG
Never evaluate whether host STTGF protected a build by inventing a clean synthetic fixture. Read the actual `transcript.jsonl`, live hook logs, and live SQLite evidence tables from the failed session itself.

## THE 12 AUDIT QUESTIONS
1. How many times did each STTGF / hook gate fire **mechanically** in this session?
2. Which specific tokens fired (`PLUGIN_OWNER_LOCK_REFUSED`, `THREADS_USER_GATE_REFUSED`, `HEADLESS_BACKEND_FORBIDDEN`, `STTGF_*`, etc.)?
3. Did ANY gate fire on the actual catastrophic failures (`omp --print`, unlaunched AO Desktop, dead Orca `pgrep`, `orca -> foreman` remap, dashboard-only `/show-me`, empty OpenCode Copilot)?
4. What is the **under-firing rate** (`missed critical violations / total critical violations`)?
5. Are the deployed hooks in sync (`sha256sum` / `mtime`) with `antigravity-sstgf-v2` and `jarvis-factory-sttgf`?
6. What rows actually exist in `sttgf_evidence.sqlite`, `verify_gate.sqlite`, and `factory-sttgf-mux` logs?
7. Does each gate check **real runtime artifacts** (live PIDs, real CLI status, real executed code) or only superficial text/args?
8. Does any gate suffer from **fail-open** or **pass-by-absence** when a dependency is missing or slow?
9. Does any gate check the **wrapper's args** while ignoring the **subprocess it spawns** (e.g., `_headed-exec-common.sh` banning `--print` on argv while `omp-executor` hardcodes `omp --print` internally)?
10. Does the Stop review gate verify **real non-dashboard evidence** against the user's exact request?
11. Does System One (`:8090`) receive real Factory worker traffic through `mux.sock`, or only synthetic stress tests?
12. What is the exact mechanical overhaul required for every silent miss?

## MANDATORY VERDICT LINE
```text
SEAT: SUBJECT+OBSERVER · transcript <conv_id> @ <deployed_sha>
      · mechanical_firings=<N> · critical_misses=<K> · prose_mentions=<M>
      · sttgf_sqlite_rows=<R> · mux_live_worker_hits=<W> · deploy=<current|stale>
```

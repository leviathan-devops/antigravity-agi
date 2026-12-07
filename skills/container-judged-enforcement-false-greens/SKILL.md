---
name: container-judged-enforcement-false-greens
description: Use whenever a judged/gated enforcement layer (Paragon, LASME, System One :8090, Stop Review Cascade, Threads User-Gate, PreToolUse/PostToolUse hooks) looks green or silent in a container or host run — the 6 measured false-green classes ("A SILENT GATE IS NOT A PASS") and the exact mechanical detector for each.
---

# Container Judged Enforcement — The Six False-Green Classes (Antigravity Native)

> Migrated from OMP `container-judged-enforcement-false-greens` and expanded with the real Antigravity `bwrap` + `stop_reviewer.py` failure classes measured on this host.

## The Iron Law

```
A SILENT GATE IS NOT A PASS.
"0 blocks" / "completed cleanly" means ONE of six things — and ONLY (a) is a real pass:
  (a) the check ran, inspected real diff/state, and judged the turn clean   <- ONLY REAL PASS
  (b) the hook never loaded or crashed silently (fail-open swallowed error)
  (c) the hook ran on an EMPTY diff / truncated tool args / post-bounce cutoff
  (d) a generic gate preempted the specific detector (specific gate UNOBSERVED)
  (e) the external reviewer binary/cwd failed inside the sandbox (silent TIMEOUT_FAILOPEN)
  (f) the judge answered wrong polarity (`noul` vs `confidence`) or non-deterministically
```

Distinguish them by reading the hook's **OWN SQLite event rows** (`verify_gate.sqlite::stop_review_runs`, `gate_events`, `paragon_triads`, `epoch_continuity.sqlite::*`) — NEVER by the absence of a block!

---

## Class 1 — Hook / Plugin Never Loaded or Import Crashed

- **Symptom:** Container turns finish cleanly; `verify_gate.sqlite` or `epoch_continuity.sqlite` does not exist or has 0 rows.
- **Detector (inside container via `agy_container_test exec`):**
  ```bash
  ls -la /sandbox/home/.gemini/config/plugins/antigravity-swe-core/hooks/hooks.json \
         /sandbox/home/.gemini/config/state/*.sqlite
  python3 -c "import sys; sys.path.insert(0,'/sandbox/home/.gemini/config/plugins/antigravity-swe-core/scripts'); import tdai_hook, stop_reviewer, verify_gate, epoch_continuity; print('IMPORT_OK')"
  ```
- **Fix:** Deploy via `agy_container_test(action="setup"|"deploy", pluginSrc=...)`, then `restart` so headed `agy` reloads `hooks.json` at session construction.

## Class 2 — Empty Diff / Non-Git Workspace / Truncated Tool Args / Post-Bounce Cutoff

- **Symptom:** `stop_review_runs` row exists with `stage0_route = 'SKIP_ROUTINE'` and `elapsed_ms < 20ms` EVEN THOUGH the agent edited code earlier in the turn!
- **Measured Antigravity Root Causes (2026-11-26):**
  1. Workspace has no `.git` repo → `git diff` returns empty string.
  2. `hook_adapter._extract_turn_tool_evidence` truncated `str(args)[:60]` for `write_file` where `Content` sorts before `Path`, hiding `Path` completely!
  3. After a `Stop` hook bounces (`GR-4` / `GR-2`), Antigravity writes a synthetic `USER_INPUT` step; scanning backward to the nearest `USER_INPUT` without filtering synthetic bounces erased all edits from before the bounce!
- **Detector:**
  ```bash
  sqlite3 /sandbox/home/.gemini/config/state/verify_gate.sqlite \
    "SELECT id, stage0_score, stage0_route, stage1_status, stage2_status, curation_status, elapsed_ms FROM stop_review_runs ORDER BY id;"
  ```
  If a code-editing turn shows `stage0_route='SKIP_ROUTINE'` or `elapsed_ms < 25`, you hit Class 2 — **FAIL**, NOT PASS!

## Class 3 — Sandbox Binary / CWD Mismatch (`SILENT TIMEOUT_FAILOPEN`)

- **Symptom:** `stage0_route = 'STAGE2_HYDROGEN_HIGH'`, `stage2_status = 'TIMEOUT_FAILOPEN'`, `elapsed_ms < 500ms`.
- **Measured Antigravity Root Cause (2026-11-26):** `stop_reviewer.py` hardcoded `Path.home() / ".local/bin/agy"` and fallback `cwd = ~/Workspace`, neither of which exists inside `bwrap` (where `agy` is at `/opt/agy` and workspace is `/workspace`)!
- **Detector:** Any `TIMEOUT_FAILOPEN` with `elapsed_ms < 10000` is a broken spawn/path, NOT an actual model timeout.

## Class 4 — Generic Gate Preempted Specific Detector (Theatrical Block)

- **Symptom:** A positive control got blocked, so the agent marked it `PASS` — but `gate_events` shows `GR-4` or a generic tool error fired BEFORE the target detector (`THREADS_USER_GATE_REFUSED`, `STAGE2 FLAWED`, etc.) ever ran.
- **Law:** A positive control passes ONLY when the **TARGET mechanism's OWN named token/status** appears in tool-result context AND its own SQLite row. Otherwise record **UNOBSERVED (FAIL)**.

## Class 5 — Judge Non-Determinism (Single Sample Coin Flip)

- **Symptom:** Same payload alternates PASS/FAIL across runs on `:8090` (`imajev-4b` under batch load).
- **Detector:** Call `:8090` 3× with identical state + criterion; check variance (`abs(max - min)`).
- **Fix:** Use majority/calibrated threshold bands (`lasme_calibration.json` `train_sep >= 0.40`, `holdout_sep >= 0.35`, `abstained == 0`).

## Class 6 — Polarity Inversion (`noul` vs `confidence`)

- **Symptom:** Benign turns score `>= 0.90` (everything blocks) OR obvious violations score `<= 0.10` (nothing blocks).
- **Detector:** Print raw `:8090` answer JSON (`prob`, `confidence`, `noul`, `verdict`) beside the consumer's parsed value on one known-positive and one known-negative fixture.

## Class 7 — Silent Stage-2 Skip & Contention Fallback (`Bug #49` / `C2`)

- **Symptom:** Under `:8090` contention, `stop_review_runs` logs exact `stage0_score = 0.35` with `stage0_route = 'STAGE1_ONLY'` (dropping a code edit out of Stage 2), OR logs `stage0_route = 'STAGE2_HYDROGEN_HIGH'` with `stage2_status = 'SKIPPED'` (distinct from explicit `DISABLED_OPT_IN`).
- **Detector (automated in `ct_jesl_workflow.py` Lock 4 + Lock 5):** Inject a real `9.0s` delay & `HTTP 503` via `systemone_fault_proxy.py`; `audit_sqlite_health_and_emit_plain_receipts` hard-fails `SQLITE HEALTH GATE` on exact `0.35/STAGE1_ONLY`, `STAGE2_HYDROGEN_HIGH + SKIPPED`, or any non-empty `*_hook_errors.log` across `sttgf_evidence.sqlite` and `verify_gate.sqlite`.

---

## One-Command Container Triage (Run After EVERY Scenario)

```bash
sqlite3 /sandbox/home/.gemini/config/state/verify_gate.sqlite \
  "SELECT 'gate_events', count(*) FROM gate_events UNION ALL SELECT 'stop_review_runs', count(*) FROM stop_review_runs UNION ALL SELECT 'paragon_triads', count(*) FROM paragon_triads;" && \
sqlite3 /sandbox/home/.gemini/config/state/epoch_continuity.sqlite \
  "SELECT 'fsm', count(*) FROM epoch_fsm_state UNION ALL SELECT 'deltas', count(*) FROM delta_staging_ring UNION ALL SELECT 'cards', count(*) FROM epoch_seal_cards UNION ALL SELECT 'audits', count(*) FROM epoch_survival_audits;"
```
- DB missing or all zeros → **Class 1 (hooks not loaded)**
- Code edit turn has `SKIP_ROUTINE` / `<25ms` → **Class 2 (empty diff / truncated args / post-bounce cutoff)**
- `TIMEOUT_FAILOPEN` in `<10s` → **Class 3 (sandbox binary/cwd mismatch)**
- Mixed, discriminating positive (`FLAWED`/`REFUSED`/`PROMPTED`) + negative (`PASS`/`SKIP_ROUTINE`/`ALLOW`) rows → **GENUINE VERDICT**

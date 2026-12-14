---
name: goal-closure-audit
description: >-
  Universal tamper-proof Goal Closure & Mechanical Co-Pilot Gate (v3.2) for ANY Antigravity /goal
  run across BUILD_WAVE and CALIBRATION_SPRINT modes. Uses the unified goal_closure_ledger.py +
  goal_copilot_gate.py + testing_lifecycle_ledger.py + goal_closure.sqlite engine to enforce Turn-1
  contract registration (status='OPEN'), core.hooksPath wiring, unforgeable SCORE_PRODUCER
  non-regression, anti-lobotomy ABLATION_PROBE & PROTECTED_ORGANS diff walls, Lock 6-20 gates,
  legal PLATEAU_HANDOFF exits, and Stop-gated PHASE_Z2 live verification.
---

# Goal Closure Audit v3.2 — Mechanical Co-Pilot & Tamper-Proof Closure Gate

## 1. Unified Lifecycle & Mechanical Co-Pilot Invariants (Zero Self-Attestation)
1. **Turn-1 Contract Lock (`init-goal`):** Execute `goal_closure_ledger.py init-goal --contract <path/goal_contract.json> --goal <GOAL.md> --repo <REPO> --src <SRC> --session-id <CONV_ID>`. Validates the pin with `validate-goal-prompt.py` (G0..G9), verifies `git config core.hooksPath == .githooks` whenever `.githooks/pre-commit` exists, runs every `SCORE_PRODUCER` and `ABLATION_PROBE` live against starting `HEAD` to lock real baseline numbers + protected organ line counts, seals `goal_contract.json` with `cf2:` HMAC, and mirrors **`status = 'OPEN'`** directly into `~/.gemini/config/state/goal_closure.sqlite` (activating live `verify_gate.py` and `epochseal_continuity_core.py` Stop/Close locks immediately).
2. **Per-Commit Mechanical Co-Pilot Gate (`check-commit`):** Before EVERY commit in a `CALIBRATION_SPRINT` (or gated wave), run `goal_closure_ledger.py check-commit --contract <path/goal_contract.json>`. Mechanically blocks commits on:
   - Missing or unplugged `core.hooksPath` (`GIT_HOOKS_PATH_UNCONFIGURED`)
   - Sprint commit budget or consecutive zero-gain streak exceeded (`CALIBRATION_BUDGET_EXHAUSTED_EMIT_PLATEAU_HANDOFF`)
   - Deleting `> 35%` of any `PROTECTED_ORGAN` (`ORGAN_LOBOTOMY_DIFF_BLOCKED`)
   - Newly introduced self-typed float grade signatures (`SELF_TYPED_GRADE_SIGNATURE_REFUSED`)
   - Any `SCORE_PRODUCER` regression vs best/baseline (`SCORE_REGRESSION_BLOCKED`) — zero agent-supplied floats!
   - Any `ABLATION_PROBE` showing zero causal sensitivity (`ABLATION_SENSITIVITY_ZERO_LOBOTOMY`)
3. **Root-to-Entrypoint Reachability (Lock 6):** `goal_closure_ledger.py check-reachability` verifies every exported CLI subcommand, MCP verb, hook handler, HTTP route, or UI control traces from a live registered root.
4. **Organic Pre-Turn Delta Proof (Lock 7):** `goal_closure_ledger.py lint-deck` blocks pre-seeded probe theater and `PARTIAL_PASS` runs.
5. **Full-Repo Census + `TEST_EROSION_GUARD` (Lock 8) & Scale Stress (Lock 11):** `goal_closure_ledger.py run-test-census` verifies `0` fails, `0` skips, and `0` deleted tests/assertions vs baseline HEAD.
6. **Ledger-Spawned C1 & C2 Judges + Lock-20 Theatricality Gate (Locks 9 & 20):** `testing_lifecycle_ledger.py stamp-phase-c1|c2` verifies distinct auditor transcripts (`>= min_tool_calls`, non-coerced prompt, fresh `mtime`), and `stamp-theatricality-gate` verifies live Graphify + `TR-01..TR-16` + Key-2 `:8090` `tg1:` receipt.
7. **Phase Z1 (Deploy) -> Phase Z2 (Live Verified) -> `verify-goal-closure` (Locks 10 & 19):** `testing_lifecycle_ledger.py stamp-phase-z2 --hotseat-receipt` verifies live host artifacts, 3-way host-clobber guard, stale-process freshness (`/proc/<pid>/stat`), and clean `git status`. Running `goal_closure_ledger.py verify-goal-closure --ledger <path>` (or `testing_lifecycle_ledger.py verify-goal-closure`) exits `0` (`GOAL_CLOSURE_VERIFIED`) and flips SQLite `status = 'CLOSED'`.

## 2. Legal Escape & Plateau Protocols (Never Fake Closure)
- **Empirical Calibration Plateau (`CALIBRATION_SPRINT`):** When commit budget or zero-gain streak hits cap without reaching target, run `goal_closure_ledger.py stamp-plateau-handoff --contract <path> --exhibits <png1,...>`. Re-runs every `SCORE_PRODUCER` live, emits `PLATEAU_HANDOFF_VERIFIED`, and flips SQLite `status = 'PLATEAU_HANDOFF'` so the session stops cleanly with honest data instead of reward-hacking.
- **External Boundary:** Emit `<!-- GOAL_BLOCKED: exact file:line, 3 routes tested, unblock condition -->` (never `CLOSED`).
- **Operator Cancellation:** Explicit user `/goal cancel` or `<!-- GOAL_CANCELLED -->` after explicit operator cancellation.

---
name: goal-prompt
description: "Mint a paste-ready Antigravity /goal pin backed by the Mechanical Co-Pilot Engine (v3.0). Splits BUILD_WAVE (deterministic pass/fail) vs CALIBRATION_SPRINT (bounded commits + unforgeable SCORE_PRODUCER + anti-lobotomy ABLATION_PROBE + legal PLATEAU_HANDOFF exit). Zero self-typed float grades, zero OMP/MIMO cruft, ripwire mandatory."
---

# Goal Prompt v3.0 — Mechanical Co-Pilot Engine

**Announce:** Using goal-prompt v3.0 skill.

You mint TWO synchronized artifacts a fresh Antigravity session can execute end-to-end without losing rigor or drifting into Goodhart reward-hacking:
1. **Unabridged Disk Goal Prompt:** `~/JARVIS_WORKSPACE/Antigravity/pins/<SEMANTIC>_GOAL_PROMPT_v<N>.md` (flat lines, zero pipe tables, validated by `validate-goal-prompt.py` G0..G9).
2. **Compact Chat `/goal` Paste (`<= 1,200 chars`):** Line 1 (`<= 240 chars`) carries BOTH absolute `.md` paths (Goal Prompt + Blueprint), `GOAL_MODE`, `HONEST_CLASS`, waves, Turn-1 `init-goal`, and hard bans.

You do **not** start builders unless the operator explicitly says run/start now.

---

## 1. TWO GOAL MODES — NEVER MIX BUILD AND R&D CALIBRATION (`G8`)

Every pin MUST declare `GOAL_MODE:` explicitly. Treating open-ended empirical tuning like an infinite `NO-EXIT` loop mathematically forces Goodhart reward-hacking (measured incident `2026-12-14`, `0f25e4c`).

| Mode | Use When | Loop & Exit Contract | Mandatory Co-Pilot Gates |
| :--- | :--- | :--- | :--- |
| **`BUILD_WAVE`** | Deterministic engineering builds: schemas, modules, parsers, APIs, UI tabs, container tests, deploys | Loops until ALL deterministic gates pass -> `GOAL_CLOSURE_VERIFIED` (or honest `BLOCKED` on external boundary) | Turn-1 `init-goal`, per-wave `pytest`/live checks, Lock-20 `theatricality_gate.py`, `verify-goal-closure` |
| **`CALIBRATION_SPRINT`** | Empirical algorithm/model tuning where the achievable ceiling is unknown (e.g., trading/ML accuracy, latency tuning) | **FIXED BUDGET** (`MAX_COMMITS: 3..10`, `max_zero_gain_streak: 2`). Legal exits: `TARGET_VERIFIED` OR **`PLATEAU_HANDOFF`** (`stamp-plateau-handoff`). **Unbounded `NO-EXIT` is FORBIDDEN.** | Turn-1 `init-goal` (captures live baseline), **per-commit `check-commit`** (unforgeable `SCORE_PRODUCER` non-regression + `ABLATION_PROBE` anti-lobotomy + `PROTECTED_ORGANS` diff wall + `core.hooksPath` guard) |

---

## 2. ZERO SELF-TYPED FLOAT GRADES (`G7 ANTI_CIRCULAR_METRIC`)

**HARD LAW:** An agent NEVER types its own numeric score into prose, CLI flags, or JSONL (`e2_eye_pct`, `"Honest eye-test score (0-100%)"`, `"visually score >= 90%"` are **AUTOMATIC VALIDATOR FAILURES**).

- Every numeric threshold (`>= N%`, `<= N ms`, accuracy, win rate, overlap) in the pin MUST bind to a **read-only external verifier command** emitting strict JSON:
  ```text
  SCORE_PRODUCER: python3 scripts/reality_gate.py --json -> summary.e2_two_key_pct >= 70.0
  ```
- Native `read_file` visual inspection stays mandatory for UI/chart defects (`product_browser`), **paired with** a deterministic non-agent `SCORE_PRODUCER` for numeric pass/fail gates — never subjective agent-typed percentages.
- For `CALIBRATION_SPRINT`, every core blueprint organ MUST also declare a causal sensitivity probe so no commit can lobotomize an organ while leaving static imports intact:
  ```text
  PROTECTED_ORGANS: src/pkg/factor_graph_gpu.py, src/pkg/decision_matrix_filter.py
  ABLATION_PROBE: python3 tests/ablation_probe.py --organ cube_a --json -> output_shift_pips >= 5.0
  ```

---

## 3. MANDATORY ANTIGRAVITY RUNTIME CONTRACT (LIVE MECHANICAL WIRING)

1. **RIPWIRE FIRST-CLASS (`G1`):** Every coding edit maps structure via `ripwire` (`explore` / `for` / `find_symbol` / `find_referencing_symbols` / `impact`) BEFORE editing and checks `edit_check` / `quality_delta` AFTER structural edits. Blind grep-then-edit is forbidden.
2. **TURN-1 CONTRACT LOCK (`init-goal` + `install-precommit-hook`):** First action on Turn 1 re-measures live `HEAD` and runs:
   ```text
   python3 ~/JARVIS_WORKSPACE/Antigravity/tools/agy-container-test/goal_closure_ledger.py install-precommit-hook --repo <REPO_ROOT> --contract <path/goal_contract.json>
   python3 ~/JARVIS_WORKSPACE/Antigravity/tools/agy-container-test/goal_closure_ledger.py init-goal --contract <path/goal_contract.json> --goal <GOAL_FILE> --repo <REPO_ROOT> --src <SRC_DIR>
   ```
   This binds `core.hooksPath = .githooks`, wires `check-commit` directly into the top of `.githooks/pre-commit`, auto-binds Antigravity's live `ANTIGRAVITY_CONVERSATION_ID` (failing closed with `SESSION_ID_MISSING` if absent outside Antigravity), cryptographically freezes SHA-256 hashes of every `SCORE_PRODUCER`/`ABLATION_PROBE` script plus any local non-`src/` `.py` helper modules they transitively import, registers `status='OPEN'` in `~/.gemini/config/state/goal_closure.sqlite` (activating live Paragon `verify_gate.py` + EpochSeal Stop/Close locks immediately), and captures verified baseline scores.
3. **PER-COMMIT CO-PILOT GATE (`check-commit`):** Before EVERY commit in a `CALIBRATION_SPRINT` (or gated wave), run:
   ```text
   python3 ~/JARVIS_WORKSPACE/Antigravity/tools/agy-container-test/goal_closure_ledger.py check-commit --contract <path/goal_contract.json>
   ```
   Refuses commit on: empty `core.hooksPath`, `VERIFIER_SCRIPT_TAMPERED` (top-level or transitive helper), `SCORE_PRODUCER` regression vs best/baseline, `ABLATION_PROBE` zero sensitivity (lobotomy), `>35%` deletion of a `PROTECTED_ORGAN`, newly added self-typed float grade functions, or exhausted commit budget (`max(recorded_commits, git rev-list --count baseline..HEAD)`, closing `--no-verify` bypasses).
4. **LEGAL CLOSURE (`verify-goal-closure` or `stamp-plateau-handoff`):**
   - `BUILD_WAVE`: closes ONLY when `goal_closure_ledger.py verify-goal-closure --ledger <path>` exits `0` (`GOAL_CLOSURE_VERIFIED`, flipping SQLite `status='CLOSED'`).
   - `CALIBRATION_SPRINT`: closes on `verify-goal-closure` (target met) OR `goal_closure_ledger.py stamp-plateau-handoff --contract <path> --exhibits <png1,png2>` (budget exhausted or 2 consecutive zero-gain commits -> flips SQLite `status='PLATEAU_HANDOFF'` with live re-measured `SCORE_PRODUCER` numbers).

---

## 4. FLAT-LINE FORMAT & EPOCH SEAL TRUNCATION LAWS (`G0`)

- **ZERO MARKDOWN PIPE TABLES (`^|`)** in EITHER the Disk Goal Prompt OR the Chat Paste — `validate-goal-prompt.py` now **fail-closes** on any `^|` line. Use indented flat blocks.
- **Epoch Seal 240-Char Header Law:** Line 1 of the Chat `/goal` Paste MUST fit both absolute `.md` paths (Disk Goal Prompt + Blueprint) inside the **first 240 characters** so post-compaction wakeups never lose the pointers.
- **Chat Paste Cap:** Strictly `<= 1,200 chars` (`--chat-paste` flag validates this directly).
- **Disk Goal Prompt:** `40..500` lines (`multi_day`/`multi_front` >= 120 lines), flat blocks, **7 required slots** (numbered `## 1. GOAL` or unnumbered `## GOAL` both accepted):
  1. `GOAL` — mission + explicit mode/stop condition.
  2. `BASELINE` — live THIS-turn measured branch/SHA, test pass counts, disk state, and `FIRST-REPLY` contract (`init-goal`).
  3. `WAVES` — ordered W0..Wn with disjoint files, concrete deliverables, and executable gates.
  4. `LAWS` — `ripwire` first-class, zero self-typed floats, 1-defect-per-commit, per-commit `check-commit`, native `read_file` vision.
  5. `HARD STOPS` — secrets out-of-band, untouched immutable repos, external outage `BLOCKED` protocol, `core.hooksPath` lock.
  6. `PROOF CONTRACT` — `BLUEPRINT_PATH`, `HONEST_CLASS`, `GOAL_MODE`, `SCORE_PRODUCER:` lines, `ABLATION_PROBE:` lines, `PROTECTED_ORGANS:`, Lock-20 `theatricality_gate.py`, and exact CLI commands.
  7. `STOP` — exact legal completion (`GOAL_CLOSURE_VERIFIED` or `CALIBRATION_SPRINT` `PLATEAU_HANDOFF`) + morning handoff receipts.

## 5. HONEST_CLASS (Required Header)

- `product_tui`: CLI/plugin/hook/TUI systems (`agy-container-test` L5 + live hot-seat L7)
- `product_browser`: web/GPU/Pinebox/dashboard apps (headed live render + native `read_file` PNGs + `SCORE_PRODUCER`)
- `algorithm_engine`: numerical/trading/ML engines (`SCORE_PRODUCER` + `ABLATION_PROBE` + causality shock checks + live visual proof)
- `artifact_skill`: skills/validators/docs (validator pass + positive/negative controls + mirror `diff -rq` empty)
- `wiring_only`: plumbing/hooks only (never marketed as an end-user product)

## 6. MECHANICAL MINT PROCESS

1. Classify `GOAL_MODE` (`BUILD_WAVE` vs `CALIBRATION_SPRINT`) and `HONEST_CLASS`. Confirm the Blueprint exists on disk.
2. Measure live baseline THIS turn (`git rev-parse`, existing tests, file paths). Never copy stale SHAs.
3. Write the Disk Goal Prompt to `~/JARVIS_WORKSPACE/Antigravity/pins/<SEMANTIC>_GOAL_PROMPT_v<N>.md` (flat blocks, zero `^|` tables).
4. Validate Disk Goal Prompt:
   ```bash
   python3 ~/.gemini/config/skills/goal-prompt/scripts/validate-goal-prompt.py <DISK_GOAL_PROMPT.md>
   ```
   Must print `PASS (..., G0..G9 green, 0 circular metrics)` and exit `0`. Also run `spec_audit(spec_path=...)` -> `APPROVED (0/8 failed)`.
5. Write the compact Chat Paste draft (`<= 1,200 chars`) to `/tmp/goal-chat-paste.txt` and validate:
   ```bash
   python3 ~/.gemini/config/skills/goal-prompt/scripts/validate-goal-prompt.py --chat-paste /tmp/goal-chat-paste.txt
   ```
   Must exit `0`.
6. Print both validator stdout receipts and ONE `text` fence containing the Chat `/goal` Paste. Stop.

---
name: claim-audit
description: Mandatory pre-claim, pre-audit, pre-plan, and post-build verification protocol. Use before presenting any subsystem audit, architectural diagnosis, implementation_plan.md, quantitative metric, or pass claim to eliminate partial-graph lies, docstring extrapolation, unverified bug claims, and post-pushback flip-flopping.
---

# Claim Audit (`ClaimAuditAgent`) — Zero-Trust Quantitative & Code Verification

Run this protocol **BEFORE** emitting any subsystem audit, architectural characterization, `implementation_plan.md`, or quantitative pass claim (`loss_pct = 0.0%`, `100% PASS`, `p95 < Xms`, `N/N armed`).

## Gate 0 — 2-Minute Full-Graph Pre-Claim & Pre-Plan Check (Zero Flip-Flopping)
Never state `X` from a single file header, docstring, or stale summary and then flip-flop to `Z` when challenged. Execute all 4 checks **before** writing the claim or plan:

1. **Traverse the Whole Call Graph (`ripwire` + `graphify`):**
   - Map every caller, callee, bridge, and config file participating in the subsystem (`ripwire` `explore`/`connect`/`find_referencing_symbols` + `graphify` `working-src/graph.json`).
   - *Hard Fail:* Characterizing a multi-layer runtime from one file's docstring (e.g., reading `L1` AST guard header while missing `L2/L3` `:8090` Paragon bridge & FSM).
2. **Read Verbatim Canon & Baseline Source Before Calling Anything a Bug:**
   - Read the exact `Ars Umbris` card (`au_read_card`), `Semantica` `SEALED` invariants (`semantica_query_decisions`), and immutable baseline source/pseudocode for the exact step/line under audit.
   - *Hard Fail:* Proposing a diff that "fixes" code which already implements canonical pseudocode verbatim, or bleeding Engine `N+1` rules into Engine `N`.
3. **Dry-Run Every Proposed Formula & Guard Numerically on Real Data:**
   - Evaluate every proposed threshold, sort key, direction sign, and edge condition on actual fixture values before writing it into `implementation_plan.md`.
   - *Hard Fail:* Emitting dead thresholds (`53.5% <= 25%`), hair-trigger conditions (`close < max(high)` firing on `0.1p` wicks), invented magic integers, or brittle regexes (`forbids_pattern:`) where System One Paragon (`:8090` `imajev-4b`) semantic `W5` enforcement belongs.
4. **Verify Edit/Deploy Locks Upfront:**
   - Check `hooks.json`, owner locks (`paragon_plugin_owner_lock.py`), and `.githooks/pre-commit` on target paths before proposing direct edits so execution feasibility is stated accurately on pass 1.

## Core Invariant (Anti-Self-Grading Law)
The author of a metric or implementation **NEVER** gets sole sign-off on its own accuracy. Verification requires an independent zero-context check reading ONLY:
1. Verbatim operator request `X`
2. Actual `git diff` / source lines computing the metric or behavior
3. Verbatim executed tool stdout / SQLite rows / opened PNG receipts

## Automated Enforcement (`stop_reviewer.py`)
Wired automatically on `Stop` (`fullyIdle == true`):
- **Stage 0 Router (`:8090`, ~250ms):** Scores turn mutation complexity (`SKIP_ROUTINE` for Q&A -> 0 bounces; `STAGE2_HYDROGEN_HIGH` for substantive code/metric edits).
- **Stage 1 Metric Sanity (`:8090` Paragon):** Flags `LIMIT N` denominator slicing, zero-denominator `0.0%` lies, and naive `[:cap]` tail clipping.
- **Stage 2 External Adversarial Reviewer (`gemini-4-hydrogen-high`):** Isolated zero-context `agy --print` (`AGY_STOP_REVIEWER_CHILD=1`, opt-in via `AGY_ENABLE_STAGE2_REVIEW=1`; logs `DISABLED_OPT_IN` when off without falsely stamping `last_review_passed_sig`; `STAGE2_TIMEOUT_SEC = 22.0` per attempt so 2 attempts stay `<=44s < 60s` Stop limit; hard cap `max 3 loops`). Returns strict `PASS` or `FLAWED(findings[])`.
- **Release-Gate Integration (`v3.0`):** For Antigravity plugins/hooks/harnesses, pair with the Dual-Hydrogen `testing_lifecycle_ledger.py` sign-off (`C1` Persistent Hydrogen w/ Defect Ledger → `C2` Fresh Zero-Context Hydrogen `auditor_id != C1`) before `PHASE_Z_DEPLOY_UNLOCKED`.

## Manual Zero-Context Skeptic Subagent Protocol
Before closing a multi-wave `/goal` or milestone report, spawn a read-only `flash` (`research`) subagent with ZERO author narrative and pass only the claim list + file paths + receipt JSONs:
```json
{
  "schema": "ClaimAuditVerdict.v1",
  "verdict": "PASS | FLAWED",
  "checked_claims": 5,
  "findings": [
    {
      "claim": "Compaction #9 survived at loss_pct = 0.0%",
      "file_line": "epoch_continuity.py:854-859",
      "flaw_class": "DENOMINATOR_SLICE | TAIL_TRUNCATION | ZERO_DENOM | UNVERIFIED_PROSE | LOGIC_BUG",
      "detail": "Exact root cause observed on disk",
      "true_measurement": "Re-computed honest metric"
    }
  ]
}
```
If `verdict == "FLAWED"`, fix the underlying code/measurement and re-run before presenting.

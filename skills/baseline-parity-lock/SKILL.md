---
name: baseline-parity-lock
description: >-
  Mechanical non-regression protocol for improving, debugging, or porting any working
  baseline or handover codebase without breaking its functional core. Enforces a
  0-diff paired parity harness first, strictly 1 enumerated defect per commit in
  upstream-to-downstream order, side-by-side live visual + full-throughput metric
  verification, instant rollback on any regression, and zero-sunk-cost nuclear reset
  triggers. Use whenever fixing defects on top of an existing working system,
  handover, or reference baseline (e.g., example-project Vision vs fable-v3-immutable).
---

# Baseline Parity Lock — Zero-Regression Defect Remediation Protocol

## Core Engineering Principle
Internal unit tests and synthetic firewalls prove code *runs*; they **never** prove you improved a working system. The only valid proof of improvement over a working baseline is a **paired side-by-side delta** (metrics + rendered visuals) executed on the exact same inputs where the target defect closes **and zero working axes regress**.

## Step 0 — Freeze Baseline & Prove `0.00%` Parity BEFORE First Edit
1. **Keep the reference baseline strictly read-only** (e.g., `fable-v3-immutable/` or pinned git tag).
2. **Separate engine code from harness/sidecar tooling** so test harnesses and data harvesters survive resets cleanly.
3. **Build the automated paired parity gate** comparing Candidate vs Frozen Baseline (and vs Previous Locked Commit) across:
   - Reference golden cases + full multi-case OOS dataset (reporting **Total Output/Net R, Throughput/Volume, Quality/WR, Error/MAE** side-by-side — zero denominator slicing).
   - Structural layer invariants (e.g., active visual layers, labels in viewport, schema completeness).
   - Live side-by-side visual capture (`read_file` pixel inspection of Candidate next to Baseline).
4. **Verify Step 0 exits `0` at `0.00%` diff** before changing a single line of engine logic.

## Step 1 — Partition Brain-4 Semantica Into `GREEN_KEEP` vs Defect Queue
1. Query Brain-4 (`semantica_query_decisions`) to list:
   - **`GREEN_KEEP` invariants** (working foundations that every commit MUST preserve).
   - **Enumerated defects** ordered strictly **upstream → downstream** (e.g., `E1 -> E2 -> E3`; never touch downstream layers until upstream parity beats baseline).
2. Audit existing `SEALED` empirical parameters for tiny-denominator lock-in; queue any poisoned parameter for formal `semantica_override_decision` with full-throughput receipts.

## Step 2 — Atomic 1-Defect-Per-Commit Loop
For each single defect ID (`AUDIT-*` / `BUG-*`):
1. Touch **only** the minimal causal slice for that 1 defect (never bundle refactors or unrelated "cleanup" with a defect fix).
2. Run the paired parity gate + side-by-side live visual check.
3. **Decision rule (hard binary):**
   - `target_defect == CLOSED` **AND** `working_axes_regressed == 0` **AND** `live_visual_parity >= baseline` → **COMMIT & ADVANCE BASELINE PIN.**
   - **ANY regression on ANY working axis** → **ROLL BACK THAT 1 COMMIT IMMEDIATELY** and isolate why before retrying. Never stack a compensating filter on top of a regression.

## Step 3 — Full-Throughput Semantica Sealing Bar
Before calling `semantica_seal_decisions` on any empirical threshold or filter:
- Confirm `total_output_or_net_r > baseline` AND `throughput_volume >= floor` AND `zero_empty_buckets`.
- Never seal a narrow-sample WR knob that starves volume.

## Step 4 — Nuclear-Reset Trigger (Zero Sunk-Cost Law)
If a working branch accumulates multi-file bulk churn whose paired delta vs the frozen baseline is net-negative on primary metrics or visuals:
1. Archive the polluted commit under an immutable forensic tag (`archive/<slug>-<sha>`).
2. Salvage **only** pure non-engine harness/tooling/sidecar code.
3. Reset engine modules verbatim to the frozen baseline, pass Step 0 (`0`-diff), and replay cleanly via Step 2.

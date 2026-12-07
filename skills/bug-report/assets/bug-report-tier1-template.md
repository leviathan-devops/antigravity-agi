# <SYSTEM> Bug Report — <Concise Failure Title>

- **Report ID:** `BUG-<SYSTEM>-YYYY-MM-DD-001`
- **Date:** `YYYY-MM-DD`
- **Tier:** `1` (Surgical)
- **Severity:** `P2`
- **Session Audited:** `<conversation-uuid>`
- **Target Repo & Parity:** `/abs/path/to/repo` @ `<sha7>` (`dirty=0`) | **Live Host Parity:** `MATCH`
- **Mutation Status:** `READ-ONLY AUDIT (0 target files modified)`
- **Affected Artifacts:**
  - [target_file.py](file:///abs/path/to/target_file.py#L10-L35)

---

## §0 · Executive Summary & Defect Matrix

<2-3 sentences stating exact observable failure, exact code mechanism, and blast radius — zero blame.>

| Bug ID | Sev | Component | Exact Code Anchor | Observed Defect |
|---|---|---|---|---|
| `BUG-01` | `HIGH` | `<module>` | `/abs/path/to/target_file.py:42-58` | `<concrete mechanical failure>` |

---

## §1 · Measured Ground Truth (Observable Facts)

- **Observed Symptom:** `<exact error output, wrong SQLite row, HTTP status, or exit code>`
- **Expected Behavior:** `<exact contract requirement>`
- **Detection Surface:** `<how it was detected and exact timestamp/step>`

---

## §2 · Live Schema, Runtime Contract & Prior-Design Check

- **Verified Schema / Interface (Read Directly From Disk):**
  ```sql
  -- Paste exact `.schema` / `PRAGMA table_info` / `--help` / `/health` output
  ```
- **Why Existing Guard / Fallback Behaved This Way:** `<cite exact live comment or commit reason so fix does not reintroduce a prior regression>`

---

## §3 · Deterministic Copy-Paste Reproducer

```bash
# Runs in <10s against real production entrypoint (isolated in /tmp or read-only)
python3 /abs/path/to/entrypoint.py --arg value
```

- **Observed Output (FAIL):** `<verbatim failing stdout + exit code>`
- **Expected Output (PASS after fix):** `<exact passing output + exit code 0>`
- **Positive Control:** `<why this reproducer proves the real entrypoint, not a mock>`

---

## §4 · Exact Code-Level Autopsy

- **Anchor:** [target_file.py:42-58](file:///abs/path/to/target_file.py#L42-L58)
  ```python
  # Minimal verbatim broken lines
  ```
- **Taken Path vs. Expected Path:** `<1-3 crisp bullet lines showing exact divergence>`

---

## §5 · Causal Mechanism & Cross-Layer Silent-Swallow Sweep

- **Root Mechanism:** `<single actionable system/code mechanism — never blame>`
- **Sibling / Silent-Swallow Sweep:** `rg` / `ripwire` across sibling repos/plugins confirmed `<N other callers affected or 0 sibling matches>` and `<0 swallowed except: pass / || true blocks remaining>`.
- **Isolation / Ownership Boundary:** `<owning module + Lock-1 / RO-SQLite constraint>`

---

## §6 · Minimal Fix & Mandatory Anti-Overcorrection Negative Controls

- **Fix Specification:** `<exact change at file:line + refusal/error token if applicable>`

| Control Type | Input / Scenario | Expected Verdict (`MUST ALLOW` / `MUST DENY`) |
|---|---|---|
| **Positive Catch** | `<reproducer case>` | `PASS / DENY` (exact expected fix behavior) |
| **Negative Control 1 (`MUST STILL ALLOW`)** | `<normal legitimate workflow>` | `ALLOW` (0 regressions / 0 false positives) |
| **Negative Control 2 (`MUST STILL ALLOW`)** | `<edge case / operator override / plugin edit>` | `ALLOW` (no overcorrection lockout) |

---

## §8 · Named Residuals (What Was NOT Tested)

1. `<Specific condition, concurrency load, or downstream integration not tested during this read-only audit>`
2. `<Zero code files mutated; verification pending implementation & test run>`

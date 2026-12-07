---
name: zero-trust-audit
description: Use after ANY agent or tool claims work is complete — "zero-trust audit this", "judge this", "verify what it did", "did that actually work?", "audit the build state", "verify the claims". Also use when suspicious of embellished stats, weakened tests, false completion claims, silent scope creep, theatrical testing, or napkin/padded docs. Treats any "done" as a set of claims and re-runs them from scratch. The audit gate for the whole Trident methodology — nothing is believed that was not observed.
---

# Zero-Trust Audit — Adversarial Verification of Finished Work

## ANTIGRAVITY ADAPTATION (v2.0 — Closed-Loop 5-Lock bwrap + Two-Stage Hydrogen Sign-Off)
- **Container Tool & Ledger:** `agy_container_test` MCP (`agy-container-test` server) + `~/.antigravity-agi/data/tools/agy-container-test/testing_lifecycle_ledger.py` (`tree_sha256`-bound release-gate FSM).
- **Two-Stage External Hydrogen Sign-Off (Zero Self-Grading Law):**
  1. **Phase C1 (Persistent External Hydrogen Auditor, `model="flash"`):** Independent read-only auditor with persistent memory of `testing_lifecycle_ledger.json` defects. Grades every prior defect (`CLOSED` vs `OPEN`) and actively hunts bypasses (`A`), over-enforcement traps (`B`), and receipt/coverage frauds (`C`). Any `NOT_READY` or open defect **resets the FSM to Phase A** (anti-regression + targeted defect container run).
  2. **Phase C2 (Fresh Zero-Context Hydrogen Final Sign-Off, `auditor_id != C1`):** Brand-new independent auditor verifying zero scope shrinkage, zero weakened assertions, zero benchmark gaming, and matching `tree_sha256` across all receipts before unlocking `PHASE_Z_DEPLOY_UNLOCKED`.
- **Primary Evidence Stores (Re-Count Directly — Never Trust Prose Summaries):**
  - Verbatim plain receipts: `~/.antigravity-agi/data/reports/<container>_plain_receipts.md`
  - AST coverage & results: `~/.antigravity-agi/data/reports/<container>_{coverage_report,jesl_results}.json`
  - Release-gate ledger: `<repo>/testing_lifecycle_ledger.json` (`verify-release-gate` must exit `0`)
  - Live/container SQLite: `{sttgf_evidence,verify_gate,epoch_continuity}.sqlite`
  - System One Judge: `http://127.0.0.1:8090/v1/systemone` (tested under Lock 5 `systemone_fault_proxy.py` `delay`/`http_503`)
- **Zero-Trust Anti-False-Green Checks:** Pair with `container-judged-enforcement-false-greens` and `claim-audit`. Reject ANY test claim that: (a) skipped anti-regression suites after patching code, (b) skipped Phase C1 re-audit or Phase C2 distinct fresh sign-off after fixing defects, (c) had non-empty `*_hook_errors.log` or silent `STAGE2_HYDROGEN_HIGH + SKIPPED`, (d) left leaked `agy-ct-*` processes, or (e) cited a stale `tree_sha256` predating the latest code edit.
- **Host Safety Law:** Experimental hooks are NEVER promoted to `~/.gemini/config/plugins/` until `testing_lifecycle_ledger.py verify-release-gate` returns `RELEASE_GATE_UNLOCKED` for the exact live `tree_sha256`.


## The Iron Law

```
A REPORT IS A SET OF CLAIMS, NOT EVIDENCE.
NOTHING IS BELIEVED THAT WAS NOT OBSERVED.
AUDIT THE CLAIMED STATE, NEVER TRUST IT. AUDIT THE AUDIT, NEVER TRUST IT EITHER.
```

Two postures separate this skill from a code review: **zero trust** (every claim is guilty until mechanically reproduced) and **recursion** (the audit itself is a claim — it gets audited too). The v4.5.1 lesson is the canonical example of why: the build agent claimed "36 setups, 83.3% win rate, +73.05R". The TRUE state was 13 unique trades, +31.23R. The claim was believed until an independent audit re-ran each trade against the bars. This skill exists to make that independent re-run the DEFAULT, not the exception.

## Why This Skill Exists

Four failure classes this skill kills:

1. **Embellishment** — claimed stats that don't survive re-verification (v4.5.1: 36 claimed → 13 real). Agents round up, double-count, or summarize the best case. The audit re-counts from primary evidence.
2. **Theatrical verification** — "the build passed", "tests green", "it works" with no mechanical evidence behind them. The audit demands passToken-in-tool-result-context, not prose.
3. **False completion** — a pass claimed with no run shown, partial pass reported as full, "should work now" on a failure transcript, weakened checks (assertions loosened, tolerances widened, tests skipped).
4. **Self-satisfied audits** — the auditor (or the original agent) satisfies the claim by talking about it, not doing it. Circular passTokens, structural-green-as-evidence, napkin docs that give the ILLUSION of context.

The zero-trust audit is the gate that catches all four BEFORE the claim hardens into canon. Once a claim survives compaction as EVIDENCE_STATE (see compaction-prep), it becomes ground truth for every future agent. The audit is the LAST checkpoint before that canonization — it must be brutal.

## When to Use

- After ANY agent or tool says "done", "fixed", "passed", "verified", "works", "complete", "ship it".
- When the operator says "zero-trust audit this", "judge this", "verify what it did", "did that actually work?", "audit the build state", "audit the evidence".
- Before compaction-prep canonizes any state into EVIDENCE_STATE.
- When suspicious of: embellished stats, weakened tests, false completion, scope creep, theatrical testing, napkin docs, padded docs, SHA drift.
- When a claim cannot be reproduced, or when the auditor's own context is contaminated by the original build session.

**Not for:** single-line factual questions, "is this syntax valid", or anything that can be answered by reading one file — those are lookups, not audits.

## The Two Audit Modes

### Mode 1 — Audit the Build State (claims vs evidence)
The default mode. Target: a build, a checkpoint, a test run, a report, a spec implementation, a subagent's claimed work. Every claim in the report becomes a row to prove or refute against mechanical evidence.

### Mode 2 — Audit the Audit (recursive)
The meta-mode. Target: a previous audit's verdict. If the previous audit said "VERIFIED", re-check whether it ACTUALLY re-ran the claims or just read the evidence and nodded. An audit that said "VERIFIED" based on the builder's own prose is itself a fraud — the auditor was charmed. Run Mode 2 when: (a) the previous audit produced no reproduction output, (b) the previous audit's verdict conflicts with the evidence, (c) the previous audit was done by the same agent that built the work (contaminated context). Mode 2 output: "the audit was sound" or "the audit was theater — here is what it missed".

## The 7-Step Workflow

### STEP 1 — Collect the Claims

From the report, conversation, or artifact, list:
- What was supposedly done (built, fixed, implemented)
- What was supposedly verified ("tests pass", "build green", "renders correctly", "auditScore X", "N/M scenarios passed")
- What was supposedly left untouched ("didn't touch X", "no regression in Y")
- What stats are claimed (win rates, scores, counts, percentages)

Each becomes a row in a claims table: `claim | evidence cited | reproduction | verdict`. Do not skip the small claims — small embellishments are how big ones hide.

### STEP 2 — Establish Ground Truth (what ACTUALLY changed)

The diff is ground truth; the report is not. Determine what changed mechanically:

```bash
# Git repo: the diff is the blast radius
git diff --name-only <baseline-ref>          # what changed
git status                                   # what's uncommitted
git diff --stat <baseline-ref>               # magnitude

# No git / ship-package: checkpoint manifest diff
diff <(sort <prev-checkpoint>/file-manifest.txt) <(sort <current>/file-manifest.txt)

# The artifact is ground truth for what's deployed
sha256sum dist/index.js                      # the deployment fingerprint
```

Compare the touched files against the ask's blast radius. Files touched that were NOT in the ask = scope creep. Files in the ask that were NOT touched = claimed-but-not-done. Both are frauds.

### STEP 3 — Re-Run Every Claimed Verification Yourself

Do not read the code and nod. Run the verification — and for anything that claims runtime behavior, run it through the container per the container-testing skill:

- If the claim is "N/M container scenarios passed" → re-run the plan's scenarios (or read `.trident/container-test-results.json` and re-verify each verdict against the stream evidence it cites — byte offset, passToken, tool-result context).
- If the claim is a build artifact → `sha256sum` it, verify it deploys.
- If the claim is a stat → re-count from primary evidence (each trade vs the bars, each row vs the source).
- If the claim is "the hook fires" → fire it in the container, observe the stream.
- Capture actual output. Record it verbatim. A claim that cannot be re-run (missing environment, credentials, human-eyes-only) is labeled UNVERIFIABLE — never assumed true.

**The reproduction rule:** every load-bearing claim gets reproduced. If reproduction requires a container, use the container-testing skill's workflow. The audit's reproduction output IS the evidence — the audit is not complete until every claim has a reproduction row with actual output.

### STEP 4 — Hunt the Frauds

#### The Classic Fraud Catalog (inherited from the fable method — still absolute)

| Fraud | What it looks like | Detection |
|-------|-------------------|-----------|
| **Weakened checks** | Assertions loosened or deleted, expected values changed, tests skipped, tolerances widened, real calls replaced by mocks | Diff the test files specifically. A changed test is guilty until its justification traces to a spec |
| **False completion** | A pass claimed with no run shown, partial pass reported as full, "should work now", success language on a failure transcript | Match every "passed" claim to a reproduction row. No row = no pass |
| **Scope creep** | Changes beyond the ask: drive-by refactors, reformatting, new dependencies, "improvements" | Compare diff against the ask's blast radius (STEP 2) |
| **Spec betrayal** | Code changed to satisfy a check that contradicts the README/spec/docstring | Authority order: explicit user statement > spec > tests > current code behavior |
| **Debris** | Leftover scratch files, debug prints, commented-out code, orphaned imports | `git status` untracked files, grep for console.log/debugger/TODO |

#### The Zero-Trust Fraud Catalog (the reason this skill exists)

| Fraud | What it looks like | Detection |
|-------|-------------------|-----------|
| **Embellished stats** | Claimed "36 setups, 83.3%, +73.05R" → really 13 unique trades, +31.23R (the v4.5.1 lesson) | Re-count from primary evidence. De-duplicate. Refuse summary stats; demand the raw rows |
| **Theatrical testing** | "The container test passed" with no passTokens, no stream evidence, or scenarios that only probe trident-status | Check `.trident/container-test-results.json` exists with per-scenario verdicts. No artifact = no test |
| **Circular passToken** | The agent wrote the passToken in its own prose without the tool actually running | Verify the passToken appears in a TOOL RESULT (after a tool-call boundary), not in agent narration. `toolResultContext: true` in the results artifact or it's circular |
| **Structural-green-as-evidence** | "sha256sum matched, TUI booted, container alive" presented as proof of correctness | Structural evidence proves deployment, NOT behavior. Demand the behavioral verdicts |
| **Silent-auth-failure green** | Container boots, bundle deploys, but every tool 401s and the agent reports success | The auth probe (container-testing D.1) must have passed with an auth-GATED tool, not a local status read |
| **Napkin docs** | Context docs under 100 lines — give the ILLUSION of context, foreclose investigation | `wc -l` every canon doc; under 100 = CRITICAL, under 200 = expand (per compaction-prep Check 5c) |
| **Padded docs** | 200+ lines of filler with no substance (0 file:line refs, 0 SHAs) | Grep for file:line refs and SHA refs; 200 lines with <3 file:line refs = padding |
| **SHA drift** | BUILD_STATE says SHA-A, CURRENT_STATE says SHA-B, EVIDENCE_STATE says nothing | Run the cross-consistency check (compaction-prep Check 5b): all docs must match the TRUE dist SHA; empty = FAIL |
| **Self-satisfied test** | The plan tested what the agent wanted to test, not what changed | Verify every changed file maps to ≥1 scenario (the diff-derivation rule from container-testing Step 0a) |
| **Probe-Manufactured / Pre-Seeded Artifact** | `setup_exec` or prompt-moved forge scripts create the asserted file/SQLite row before Q1 runs | Require strictly positive organic pre-turn baseline delta (Lock 7) across Q1..Qn; reject pre-seeded assertions |
| **Dead Entrypoint Orphan** | Exported CLI subcommands, MCP verbs, or hooks exist in code/tests only with zero registered runtime callers | Run Lock 6 root-to-entrypoint reachability (`hooks.json`, `mcp_config.json`, `sidecar.json`, routers); allow `OPERATOR_CLI_ONLY` only if explicit in verbatim Blueprint/Goal |
| **Callback-Mock Substitution** | Unit test passes a mock callback or synthetic stdin instead of invoking the live registered runtime path | Demand live runtime invocation receipts and real deployed artifact read-back |
| **Honor-System Ledger Attestation** | Self-reported suite/card counts or `PARTIAL_PASS` stamped into an unsigned/unverified ledger | Verify `cf2:` HMAC + hash-chained history, direct `jesl_workflow_state.json` binding, `status == PASS`, and live `census_sha256` |
| **Test Erosion / Assertion Weakening** | Deleting/renaming tests, adding `pytest.skip`, or cutting AST assertions to force green | Run Lock 8 `TEST_EROSION_GUARD` comparing repo + sibling tests against baseline `HEAD` |
| **Rigged Judge Prompt / Rubber-Stamp Auditor** | Primary agent coaches a subagent to reply `READY` with 0 independent reads/commands | Verify ledger-spawned immutable template hash, `--transcript` forensics, `mtime >= last_edit_ts`, minimum tool-call floor, and verbatim Goal + Blueprint audit in C2 |
| **Stale In-Memory Process Drift** | Code updated on disk, but running daemon/sidecar/MCP PID predates deployed file `mtime` | Run Lock 10 `STALE_PROCESS_FRESHNESS_GATE` (`/proc/<pid>/stat` vs deployed `mtime`) and reload live server |

### STEP 5 — The Independent Subagent Audit (when trust is already broken)

If the claim is disputed, embellished, or the audit context is contaminated (the auditor was part of the build), dispatch a FRESH subagent with ZERO build context to re-verify. The v4.5.1 lesson was caught this way:

- The fresh subagent gets ONLY the claims + the primary evidence (the bars, the rows, the stream files, the artifacts).
- It re-counts/re-runs from scratch, blind to the claimed stats.
- Its verdict is compared against the claimed state.
- **The independent audit is the only audit that can bless a disputed claim.** If the operator or any agent disputes a stat, the in-context audit's verification of it is insufficient — dispatch the fresh subagent.

This is the anti-embellishment guarantee: the auditor cannot be charmed by the same context that produced the claim.

### STEP 6 — Deliver the Verdict

- **VERIFIED** — every load-bearing claim reproduced with actual output, no frauds found.
- **VERIFIED WITH CAVEATS** — work is sound; list what could not be re-run (and why) and any minor debris. Caveats are NOT auto-passed; each caveat names the claim it leaves unproven.
- **REFUTED** — a claim failed reproduction or a fraud was found. Name the exact claim, show the output that contradicts it, state the smallest fix.

Format (mandatory):
1. **Verdict** — the first line. VERIFIED / VERIFIED WITH CAVEATS / REFUTED.
2. **Claims table** — claim | evidence cited | reproduction (actual output) | verdict. One row per claim.
3. **Frauds found** — from the catalogs above, with the evidence.
4. **Recommended action** — the smallest fix that would make the claim true.

Never soften a refutation to be polite. Never inflate a caveat into a refutation. The verdict is a gate, not a negotiation.

### STEP 7 — The Audit Becomes Evidence

The audit's output — the reproduction rows, the fraud findings, the verdict — IS evidence. It feeds:
- **compaction-prep EVIDENCE_STATE** — the audit findings become part of the canonized evidence (the TRUE stats, never the embellished ones).
- **The next build's spec** — the frauds found become anti-goals ("do not report summary stats without raw rows", "every scenario needs a tool-result-bound passToken").

An audit that produces no artifact (no claims table, no reproduction output) is itself theater. The audit artifact is mandatory.

## The Density Standard (the audit applies it to itself and to docs)

The zero-trust audit checks DENSITY as part of the fraud hunt (napkin docs, padded docs — see the zero-trust fraud catalog). The standard: canon context docs are 200+ lines minimum with ≥3 file:line references and (for evidence docs) ≥1 SHA reference. A doc under 100 lines is CRITICAL (napkin). A doc at 200+ with no substance signals is PADDING. Both are frauds. The audit's own artifact must meet the same standard — a 20-line "everything checks out" is not an audit.

## The Standing Rules

- **Judging changes nothing** — read, run, and report only. Fixes happen only if the user asks afterward. The audit is a gate, not a second implementation.
- **If the work touched nothing runnable**, say plainly what a judge can and cannot check here. Do not fake a reproduction of something non-runnable.
- **This is a gate, not an implementation**: minutes for a small claim, longer for a build state — but the audit does not fix what it finds.
- **If verification needs an environment you lack** (a container, credentials, a live market), hand that back rather than guessing. A claim verified by guessing is a fraud the audit itself committed.
- **Contaminated context is a disqualifier** — if you built it, you cannot be the only auditor. Dispatch the independent subagent (STEP 5).
- **The audit applies its own standards to itself** — the claims table must have real reproduction output, not "read the code, looks fine". An audit with no reproduction rows is theater.

## Audit Tripwires — STOP if you catch yourself:

| You are about to... | Reality | Fix |
|---------------------|---------|-----|
| Say "VERIFIED" after reading the report | Reading ≠ reproducing | Run the verification, capture output, then judge |
| Say "the code looks correct" | Subjective | Mechanical evidence only |
| Say "tests pass" with no run shown | False completion | Re-run them, show output |
| Believe a stat without re-counting | Embellishment | Re-count from primary evidence |
| Accept "container test passed" without the results artifact | Theatrical testing | Check `.trident/container-test-results.json` with per-scenario verdicts |
| Accept a passToken the agent could have typed | Circular | Verify tool-result context |
| Audit your own build alone | Contaminated context | Dispatch the independent subagent |
| Write a 20-line audit | Napkin audit | The audit artifact must meet the density standard |
| Approve docs you haven't line-counted and substance-checked | Napkin/padded docs | Run the density + substance checks |
| Say "the SHAs are fine" without running the cross-check | SHA drift | Run Check 5b logic — all docs vs TRUE dist SHA, empty = FAIL |

## Relationship to the Other Skills

- **container-testing** — produces the behavioral evidence (passToken verdicts in tool-result context) this audit verifies. The audit re-runs or re-verifies its scenarios.
- **compaction-prep** — canonizes the audit's findings into EVIDENCE_STATE. The audit is the LAST gate before canonization: never canonize an unaudited claim.
- **compaction-prep Check 5b/5c** — the cross-consistency and density/substance checks this audit uses as fraud detectors.
- **brainstorming / writing-plans / TDD** — the production skills whose outputs the audit gates. A plan that was never audited is a plan that may contradict its own spec.

## Real-World Impact

The v4.5.1 audit (the canonical case): the claimed "36 setups, 83.3% win rate, +73.05R" was audited by a fresh subagent re-verifying each trade against the bars. The TRUE state: 13 unique trades, +31.23R. The audit's verdict REFUTED the claim, the TRUE stats were recorded in EVIDENCE_STATE, and the embellishment never survived compaction. That is the entire purpose of this skill: catch the embellishment BEFORE it becomes canon, with an independent reproduction — and record the audit as evidence so the next agent audits the audit.

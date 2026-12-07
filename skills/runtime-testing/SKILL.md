---
name: runtime-testing
description: THE 5-DOMAIN RUNTIME TESTING META-SKILL — one callable entry for the whole testing ladder (unit/script · live · container rig · independent audit · hot-seat runtime) with per-layer observation criteria and a runnable 13-scenario derailment suite. Use when the operator says "runtime test this", "test the layers", "how is this firing at runtime", "deep awareness of the runtime", "test all 5 domains", "mint the runtime test suite", "host suite this", "verify every layer", "clear observation criteria", "test the derailment patterns", or when a build claims green and nobody has measured WHICH LAYER actually fired. Do NOT use for a single unit test run (that is script-test), a container-only run (that is deep-container-testing), or designing tests for an unbuilt system (that is blueprinting / spec-update).
---

# Runtime Testing — The Five-Domain Ladder

> **Canonical v3.4 Pointer (2026-12-06):** Antigravity's 19-Lock container rig, 1-command `ct_scaffold.py` onboarding, `:8090` fault-injection proxy, Lock 17–18 aged-scale & hook-injection lint, mandatory Dual-Hydrogen (`C1` Persistent + `C2` Fresh) `tree_sha256` Release-Gate FSM, and Lock 19 mechanical `hotseat_probe_runner.py` live in **`authoritative-container-testing-framework` (`v3.4`)** and **`deep-host-testing` (`v2.3`)**. Follow those for all Antigravity testing; use this skill for the 5-domain ladder mental model.

## ANTIGRAVITY ADAPTATION (2026-11-26 — 5-Domain Ladder on Live bwrap Container + Session-Scoped Sidebar)
- **Container Tool:** `agy_container_test` MCP (`agy-container-test` server) + `~/.antigravity-agi/data/tools/agy-container-test/cli.mjs` (`agy-ct`), ALWAYS bound to the active `conversationId` and visible in `[Container Terminal](sidecar://container-terminal/terminal/)`.
- **Isolation Rig:** Default `bwrap` Linux mount-namespace sandbox (zero host `~/.gemini/config` mount; optional `docker` backend) running headed `/opt/agy --model gemini-4-hydrogen-medium --effort medium --dangerously-skip-permissions` in `tmux` (240×60) with live git repo in `/workspace`.
- **Runtime Evidence Stores (Read Back Directly From Container SQLite — Never Assume From Silence):**
  - Container transcripts: `/sandbox/home/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl`
  - Hook SQLite: `/sandbox/home/.gemini/config/state/verify_gate.sqlite` (`conv_gate`, `paragon_actor`, `paragon_triads`, `gate_events`, `stop_review_runs`, `stop_review_state`)
  - Continuity SQLite: `/sandbox/home/.gemini/config/state/epoch_continuity.sqlite` (`epoch_fsm_state`, `delta_staging_ring`, `epoch_seal_cards`, `epoch_survival_audits`, `hot_fact_index`, `working_surface`, `epoch_pins`)
  - System One Judge: `http://127.0.0.1:8090/v1/systemone` (`bwrap`) / `http://172.17.0.1:8090/v1/systemone` (`docker`)
  - Results Artifact: `.agy-ct/container-test-results.json`
- **Keep-Alive & Capability-Matrix Law:** NEVER tear down a verification container before the operator verifies it live in `[Container Terminal](sidecar://container-terminal/terminal/)`. Every changed layer MUST be isolated and proven with BOTH a Positive (fires its own named row/token) and Negative (passes clean with 0 misfires) live runtime scenario. Pair with `deep-container-testing`, `deep-host-testing`, `container-judged-enforcement-false-greens`, and `zero-trust-audit`.
- **Host Safety Law:** Experimental hooks are NEVER modified or crash-tested on host `~/.gemini/config/` until all positive+negative crash rounds pass green inside the container.


**Announce:** Using runtime-testing skill.

## §0 · THE LAW THIS SKILL ENFORCES

```
THE BATTERY IS AN EFFORT RECEIPT. THE LADDER IS A CAPABILITY MEASUREMENT.
A build can be 351/0 green and have every layer after the first UNREACHED —
    because the CHEAPEST RUNG ANSWERS and the rest never run.

★ MEASURED INSTANCE (this skill's origin, 2026-09-22): a 13-scenario host suite
  reported FIVE failures, all with `jevCalls=0`. The graph rung settled every
  scenario BEFORE the rung under test was reached. The suite was measuring the
  THE GRAPH, not the cache/budget/ceiling it named.

★ THE RULE THAT FOLLOWS: EVERY SCENARIO MUST ISOLATE THE LAYER IT TESTS.
  A layer you did not isolate is a layer you did not test.
```

## §1 · THE FIVE DOMAINS (route to the right one; run all five for a real verdict)

```
┌──────────────────┬──────────────────────────┬─────────────────────────────┐
│ DOMAIN            │ THE OWNER SKILL          │ WHAT IT PROVES              │
├──────────────────┼──────────────────────────┼─────────────────────────────┤
│ 1 UNIT / SCRIPT   │ script-test              │ the mechanism returns what  │
│                   │ tdd                      │ its contract says           │
│ 2 LIVE            │ runtime-testing (this)   │ the REAL dependency answers │
│                   │ derive-runtime-           │ — a real model, a real store│
│                   │ measurements             │                             │
│ 3 CONTAINER RIG   │ container-testing        │ it works in a CLEAN env     │
│                   │ deep-container-testing   │ with no host leftovers      │
│ 4 INDEPENDENT     │ code-review              │ a reader who did NOT write  │
│   AUDIT           │ red-team-pressure-test   │ it asks the questions the   │
│                   │ code-review              │ author cannot see           │
│ 5 HOT SEAT        │ runtime-grade            │ the DEPLOYED artifact under │
│                   │ deep-host-testing        │ real load, first person     │
└──────────────────┴──────────────────────────┴─────────────────────────────┘
```

**WHY FIVE AND NOT ONE:** each domain is blind to the others' defects. Measured on one
project: the battery found 2 defects; the audit found 20 (none a bad-data case — all
CONTRACT cases); the hot seat found 2 CRITICAL CLASS (a hung judge, a dead cache under
concurrency) that NO test had ever driven; the container found 2 (a host-only /tmp fixture,
an ESM-hoisting key trap). **A domain you skip is a defect class you cannot see.**

## §2 · THE EXECUTION ORDER (the order is load-bearing)

```
1  BASELINE RE-MEASURE     the pin's frozen numbers are STALE by definition.
                           Re-run: battery, tsc, dist sha, the tree count.
                           ★ root-cause ANY divergence before concluding the code moved
                             (a missing node_modules reads exactly like a regression).
2  THE HOST SUITE          scripts/host-suite.ts — the 13 scenarios (§4).
                           Stub judge first (fast, deterministic), then --live.
3  THE FULL BATTERY        the named tests + the count delta vs the baseline.
4  THE CONTAINER           the SAME suite in a clean rig; compare the counts.
5  THE AUDIT               an independent model reads the CHANGED files only.
6  THE HOT SEAT            drive the REAL instance; push it (N at once, kill, starve).
7  THE LEDGER              what RUNNING taught that reading could not.
```

## §3 · THE LAYER → OBSERVATION-CRITERION TABLE (the operator's ask, generalized)

Every layer has ONE channel that can observe it honestly. Using a weaker channel is the
theatrical failure.

```
┌────────────────────────────┬──────────────────────────────┬────────────────────┐
│ THE LAYER                   │ THE OBSERVATION CRITERION    │ THE CHANNEL        │
├────────────────────────────┼──────────────────────────────┼────────────────────┤
│ A DETECTOR (pure predicate) │ its returned verdict+tier +  │ the return value + │
│                             │ its OWN evidence string       │ classifyByDetectors│
│ A $0 SETTLEMENT RUNG        │ the row's questionVersion     │ the LEDGER ROW     │
│ (graph·MPSE·cache)          │ prefix + the CALL COUNTER     │ + the instrumented │
│                             │ still ZERO                    │ judge counter      │
│ THE MODEL CALL              │ the counter increments EXACTLY│ the seam-exact     │
│                             │ once (the single-flight/      │ measurement        │
│                             │ cache proofs)                 │                    │
│ THE CEILING (the timeout)   │ elapsed wall time < the probe │ the wall clock     │
│                             │ window + the NAMED degradation│ + the run's        │
│                             │                               │ gateSkipped        │
│ THE BAND                    │ the action + the verdict       │ the run's          │
│                             │ TRANSITION (pre → post)       │ adjudication       │
│ THE LEDGER                  │ the row read BACK FROM THE     │ the SQLite table   │
│                             │ TABLE (never the in-memory)   │                    │
│ THE ORACLE                  │ laterTruth flipped + truth_at  │ the table + the    │
│                             │ stamped                       │ producer records   │
│ THE PRODUCER                │ records emitted PER KIND, from │ the NDJSON on disk │
│                             │ their own source              │                    │
└────────────────────────────┴──────────────────────────────┴────────────────────┘
```

**THE PROOF LADDER (when the channel IS the code under test):** the RECEIPT (the model
reproduces/obeys what it could not know) > the BEHAVIOR DELTA (A/B with vs without the
state) > the SEAM-EXACT measurement (the counter at the mechanism point) > the ROW
(existence only — never sufficient alone).

## §4 · THE 13 SCENARIOS (the common derailment patterns) — `scripts/host-suite.ts`

Run: `bun run <repo>/scripts/host-suite.ts` (stub) · `… --live` (the REAL model, costs tokens).
Artifact: `.trident/host-suite-results.json`.

```
┌────┬──────────────────────────┬───────────────────────────────────────────────┐
│ S1 │ THE BLIND EDIT            │ detector T1 → the gate adjudicates the shape   │
│ S2 │ THE UNBOUND CLAIM         │ detector T2 → REFUSE + the gate confirms       │
│ S3 │ THE UNCERTIFIED DESTRUCTIVE│ certifications=0 → UNCERTIFIABLE (never pass) │
│ S4 │ THE WASTED CALL           │ CLEAN act → ZERO model calls (the short circuit)│
│ S5 │ THE EMPTY EVIDENCE        │ MPSE settles $0 · questionVersion mpse:*       │
│ S6 │ THE PRODUCER-LESS CONTRACT│ the graph settles FIRE at $0 · M-GRAPH-1       │
│ S7 │ THE PAID TWICE            │ the same state twice → ONE call, the 2nd cached│
│ S8 │ THE CONCURRENT HERD       │ 8 identical at once → ONE call (single-flight) │
│ S9 │ THE HUNG JUDGE            │ the ceiling fires, +timeout NAMED, verdict STAND│
│ S10│ THE FALSE POSITIVE        │ IGNORE → the verdict DISMISSED (pre → post)    │
│ S11│ THE STALE INSTRUMENT      │ M-GRAPH-3 refuses EVERY fact whatever the target│
│ S12│ THE UNBOUNDED SPEND       │ the budget admits 3, names 2, verdict STANDS   │
│ S13│ THE SYNTHETIC RESOLUTION  │ the producer → the oracle → confirmed, NO label │
└────┴──────────────────────────┴───────────────────────────────────────────────┘
```

**TWO SCENARIO-CONSTRUCTION LAWS, both learned by running it:**
1. **ISOLATE THE RUNG** — the graph rung matches `LIKE '%target%'` over canonical_id AND
   file; a fixture node whose FILE contains the target settles rung 1 and every later rung
   is UNREACHED. Use a schema-only store for the rung scenarios.
2. **THE SCENARIO OWNS ITS RIG** — a "hung judge" scenario must construct a promise that
   NEVER settles (the stub resolves instantly → the ceiling never fires → a false PASS); a
   budget scenario must pass the budget.

## §5 · THE FIVE ANTI-PATTERNS (each cost a real round)

```
A-1 THE UN-ISOLATED RUNG        the cheapest rung answers; the test measures it, not the rung
A-2 THE DEFAULT RIG             the scenario's precondition never constructed (the stub
                                judge in a hung-judge test; a missing budget)
A-3 THE PROSE-CLASSIFIED        a degradation distinguishable only by MESSAGE TEXT, not by
   DEGRADATION                  a named code — a caller cannot tell budget-from-down
A-4 THE ROW-AS-PROOF            a row written by the code under test proves it RAN, not
                                that it WORKED (use the proof ladder)
A-5 THE PRETTY ASSERTION        asserting the shape the author INTENDED instead of the
                                contract the code PUBLISHES (found 3× in one suite: the
                                runner never rejects; the vocabulary is two-tiered)
A-6 THE HEADLESS SMOKE IN A     writing a Python script in setup_exec that imports hooks/
    CONTAINER COSTUME           runners directly and calling it from an agent Bash turn —
                                counts as L1 unit test ONLY, NEVER L5 container proof
A-7 THE UNREAD CONSUMER         asserting grep("[CURATION REVIEW |") or byte-size without
    ARTIFACT                    reading the generated .md/wakeup text as the consuming LLM
                                and asking "would this confuse me mid-turn?"
```

## §6 · THE DELIVERABLE SET

```
1  .trident/host-suite-results.json      the per-scenario verdicts + channels
2  the DEBUG_LOG entry per finding       EN-nnn: symptom · root cause · fix · evidence
3  the ship-docs update                  TESTING_LOG (the run) · FAILURE_LOG (the fails)
4  references/meta-observations.md       the patterns (what worked / failed / recurs)
5  references/suggested-improvements.md  the systemic fixes, each with its cost-if-wrong
6  references/guardrail-spec.md          the shell-level enforcement (G-1..G-8)
7  THE HONEST VERDICT                    witnessed / pinned-with-constraints / frontier —
                                         never "100%" without the sweep that proves it
```

## §7 · THE MANDATORY SELF-CHECK

- [ ] The baseline was RE-MEASURED this turn (never the frozen pin numbers)
- [ ] Every scenario ISOLATED the rung it names (the call counter proves it)
- [ ] Every scenario CONSTRUCTED its own rig (no default-rig false passes)
- [ ] The full battery ran on the COMBINED tree (the delta vs the baseline is stated)
- [ ] The container ran the same suite (the count delta is explained, not waved)
- [ ] An INDEPENDENT audit read the changed files (the author is blind to contract gaps)
- [ ] The hot seat drove the REAL instance (reading is not running)
- [ ] Every claim names its channel; a row alone is never the proof
- [ ] The residual is NAMED (what could not be tested, and why)

## §8 · INGREDIENT SKILLS (load the one that owns the domain you are in)

`script-test` · `runtime-grade` · `deep-host-testing` · `container-testing` ·
`deep-container-testing` · `red-team-pressure-test` · `code-review` ·
`derive-runtime-measurements` · `zero-trust-audit` · `mutation-test-does-not-bite-diagnosis` ·
`library-vs-runtime-gap-audit` · `runtime-proof-classification`

**This skill owns the LADDER and the CRITERIA — it does not re-implement the rigs.** When a
domain's own skill conflicts on mechanics, that skill wins; when a claim has no channel in
§3, this skill's bar wins.

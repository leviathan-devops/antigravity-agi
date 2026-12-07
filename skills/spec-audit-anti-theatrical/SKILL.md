---
name: spec-audit-anti-theatrical
description: "Audit a spec/goal-pin for function-shaped criteria and theatrical test contracts BEFORE dispatch — the spec-audit gate that catches \"a library satisfies every criterion while the system does not exist\". Use when writing, pinning, or reviewing any DPL1/L2 spec, goal pin, or wave plan (operator-mandated next step, 2026-09-20)."
---

# Spec Audit — Anti-Theatrical Gate (run BEFORE dispatch)

**Announce:** Using spec-audit-anti-theatrical skill.

**The failure this kills (the calibration case, jarvis-upper 2026-09-20):** a spec whose
success criteria were all function-shaped ("bindings parity", "replay dupes=0", "plan ok",
"attr hit", "fence2 PASS", "battery green") was satisfied by a LIBRARY — 11 modules, 32
fixture tests, green — while the system did not exist: 0 entry points, 0 loops, 2 of 9
required CLI verbs, one orphaned module broken on its first call, the target daemon DOWN
and unnoticed. `goal({op:"complete"})` was stamped on that battery. Root cause: **the
spec's verifier and the agent's incentive agreed on the wrong thing**, because the spec
was authored by the same session that then built against it.

## §0 THE LAW

```
CRITERION LAW   every success criterion must name a PROCESS (entry point, loop,
                heartbeat, wire, exit code of a running program) or it is theater.
AXIS LAW        the criteria and the mission must share an axis. Mission nouns
                (graph, comms, filepaths, guardrails, worker, factory) must each
                appear as a scope item WITH a runnable verification.
AUTHOR LAW      a spec authored by the same session that will build it is
                SELF-AUTHORED → an independent auditor is REQUIRED before dispatch.
```

## §1 THE 8 GATES (each: check → command → PASS token → FAIL token)

| # | gate | command | PASS | FAIL |
|---|---|---|---|---|
| G1 | mission-noun coverage | extract nouns/verbs from the mission verbatim; diff against the scope list | every noun present | `SCOPE-NOUN-MISSING:<noun>` |
| G2 | runnable verification per scope item | each scope item → a command that STARTS a process | all mapped | `CRITERION-FUNCTION-ONLY:<item>` |
| G3 | fixture-satisfiability scan | read the criteria table; flag criteria whose only artifact is a test file | none flagged | `FIXTURE-SATISFIABLE:<SCn>` |
| G4 | liveness criterion present | search the criteria for a process/heartbeat/probe token | ≥1 liveness criterion | `NO-LIVENESS-CRITERION` |
| G5 | test-shape preservation | diff each PRE-WRITTEN test name+scenario against the implemented test body | shapes match | `TEST-SHAPE-DRIFT:<id>` |
| G6 | self-author detection | spec author session == builder session? | different | `SELF-AUTHORED-SPEC` |
| G7 | orphan scan | per module: `grep -rn "<module>" --include=*.ts src tests \| grep -v test` or ripwire `verb=callers` | every module ≥1 non-test caller | `ORPHAN-MODULE:<path>` |
| G8 | entry-point existence | the spec names the runnable entry (file + how to start it) | named + exists | `NO-ENTRY-POINT` |

G3/G4 are the two that would have caught the calibration failure. G5 caught the
reduced `DT1 spawn→send→kill` vs the spec's `spawn→PR→sync→gate→plan→merge→merged`.

## §2 THE ANTI-PATTERN DETECTIONS (the recipes, by category)

### A. CRITERION anti-patterns (in the spec)
| pattern | detection | remedy |
|---|---|---|
| FUNCTION-SHAPED criterion | no process/exit-code/loop word in the criterion row | rewrite to name the running artifact |
| FIXTURE-SATISFIABLE | the criterion's artifact paths are all under a tests dir | add a live/E2E twin |
| NAME-WITHOUT-BODY | a criterion cites a test name only | require the scenario line |
| NO-NEGATIVE-HALF | every criterion is a happy path | add the adversarial twin (red-team law) |
| ABSOLUTE-WITHOUT-BASELINE | "improve X", "faster" | name the number and the baseline |
| PROSE-ONLY criterion | no command, no ledger, no artifact | delete or mechanize |
| COUNT-WITHOUT-SPAN | a pass criterion is a bare count ("N tests pass") | bind the count to a this-turn tool span |
| DEFERRED-FOREVER | "can be added later" on a scope item | either the item is out of scope by operator ruling, or it stays OPEN |

### B. TEST anti-patterns (in the suites the spec pre-writes)
| pattern | detection | remedy |
|---|---|---|
| REDUCED SCENARIO | implemented test's steps ⊂ pre-written test's steps | `TEST-SHAPE-DRIFT` |
| TOKEN-IN-PROSE | the pass token appears in agent text, not a tool result | require toolResultContext |
| COUNT-WITHOUT-RUN | "32 pass" with no pasted run | paste the run |
| MOCK-OF-UNIT | the unit under test is stubbed | real import; inject only at the seam |
| SPY ASSERTIONS | assertions on call counts | assert observable state (bytes, rows, exits) |
| HAPPY-PATH-ONLY | no adversarial fixture | adversarial first, happy path last |
| SUITE-WITHOUT-RUNNER | tests exist, no runner with an exit-code verdict | add the runner (exit code IS the verdict) |
| ALL-TESTS-CALL-NOTHING | every test imports; no test constructs the client/rail/loop | require ≥1 test that constructs each entry surface |

### C. PROCESS anti-patterns (in the build)
| pattern | detection | remedy |
|---|---|---|
| ORPHAN MODULE | 0 non-test callers (ripwire `verb=callers` or grep) | one caller in the same wave |
| NO ENTRY POINT | `ls src/main.ts src/runtime.ts` absent while the spec says "system" | the entry is a scope item with a gate |
| LOOP-LESS RUNTIME | `grep -rc "setInterval\|while (true)" src/` → 0 | a heartbeat test that requires a tick row |
| SILENT SCOPE DROP | a scope item not built and not declared | operator ruling, else OPEN |
| GOAL-STAMP ON FIXTURES | completion claimed with zero non-fixture invocations | refusal: name the missing evidence class |
| SELF-AUTHORED SPEC | same session authors spec + build | independent spec audit |
| DOC-DENSITY GAMING | a doc padded to clear a line floor | substance checks (anchors, SHAs) alongside the floor |
| STALE-REPORT | report describes a state the repo no longer has | re-measure before publishing |

### D. SURFACE anti-patterns (in the enforcement itself)
| pattern | detection | remedy |
|---|---|---|
| SPECIFIC-ENFORCEMENT-UNOBSERVED | a GENERIC gate preempted the specific one | record UNOBSERVED, never PASS |
| OVER-BREADTH | the detector fires on a token inside content, not on the operation | scope the trigger to the operation |
| STRUCTURAL-GREEN | sha match / process alive presented as correctness | demand the behavioral verdict |
| BLOCKED-AS-DONE | a blocked rung recorded as pass | BLOCKED + the resume condition |
| FIREWALL-ABSENT | a spec with no embedded refusal tokens | a spec must carry its own firewalls (§3) |

## §3 THE FIREWALLS A SPEC MUST EMBED (self-enforcing spec)

A spec without its own automatic-fail machinery is a wish. Embed all four:

1. **TTSR rules** (`.omp/rules/<id>.md`; regex/AST at 50 ms; no key needed). Minimum set
   for the theatrical class: `library-as-system` (a system claim on function-level
   evidence), `spec-scope-drop`, `weaker-test-shape`, `green-without-liveness`,
   `goal-complete-on-fixtures`. Each: word-bounded condition, one class per rule,
   `interruptMode: always` for the high-value four, a BODY that names the repair.
   Verify each with the host's ttsr test command, then RESTART the host, then fire a
   live trap — the restart is where rules silently die.
2. **Tool blocks** on intent-filtered actions: (a) completion stamp refused when the
   session has zero non-fixture invocations; (b) a tests-dir write refused when it
   weakens a pre-written test's shape; (c) an unbound claim atom refused on the close
   path (fail-CLOSED); (d) new module with no planned caller refused; (e) inline
   one-liner execution redirected to a probe file or the container rig.
3. **The claim binder** (code, never the model): atom classes (count-pass needs the
   number ADJACENT to a pass word; count-total; exit; sha; token) + the decision table
   (0 spans → FABRICATED without a model call; ≥1 → judge; key missing on the close
   path → FAIL_CLOSED). A count-pass atom is never satisfied by a total.
4. **Refusal tokens** in the spec's own vocabulary, so failures are nameable in a tool
   result: `SCOPE-NOUN-MISSING`, `CRITERION-FUNCTION-ONLY`, `FIXTURE-SATISFIABLE`,
   `NO-LIVENESS-CRITERION`, `TEST-SHAPE-DRIFT`, `SELF-AUTHORED-SPEC`, `ORPHAN-MODULE`,
   `NO-ENTRY-POINT`, `LOOP-LESS-RUNTIME`, `CLAIM-UNBOUND`, `DOSSIER-TAMPER`.

## §4 THE TEST LAYERS A SPEC MUST PRE-WRITE (templates)

Every spec pre-writes, BEFORE code exists, at these floors:

| layer | what | template | verdict |
|---|---|---|---|
| L0 static | tsc / lint / build | the exact commands | exit codes |
| L1 unit | pure functions only | fixtures; nothing touching fs/net | `X pass / 0 fail` |
| L2 SCRIPT | real modules, real sandbox, observable outcomes | the 6-part Effect harness: SANDBOX → IMPORT → DECLARE → EXERCISE (Effect.exit) → OBSERVE (disk/rows/exit) → ADVERSARIAL both halves → CLEANUP; ONE runPromise at the bottom; timeout every scenario | the printed PASS/FAIL table + the process exit code |
| L3 CONTAINER | the deployed runtime, 12-step law | plan 2000+ chars, preflight, setup with SHA verify, auth probe FIRST, screenshot = message evidence, exec = disk truth, positive suite (each enforcement fires ITS OWN token — a generic gate preempting = UNOBSERVED) + NEGATIVE suite (zero misfire), Phase E all 10, results artifact | per-scenario `specificToken` + `passTokenMatch` + `failTokenAbsent` + `toolResultContext` in the results JSON |
| L4 HOST/E2E | the real thing running | start the process; probe liveness; assert a heartbeat/tick artifact; kill the dependency and assert the status flips | a timestamped tick row; the status field observed |

**Anti-circularity:** a pass token must be a structured field / error code / exit code
appearing in a TOOL RESULT. A token the agent can type is CIRCULAR = FAIL.

## §5 THE RUN (the audit procedure)

1. Read the mission verbatim + the spec + the pin **first-hand** (no memory).
2. Extract the mission's nouns/verbs; build the coverage table (G1).
3. Walk the criteria table row by row: G3, G4 on each. Any FAIL token → the spec is not
   dispatchable.
4. Diff every pre-written test against any existing implementation (G5).
5. Check the author (G6). Same session → dispatch an independent audit agent.
6. Run the orphan scan (G7) and the entry-point check (G8) against the CURRENT tree.
7. Emit `reports/<slug>_SPEC_AUDIT.md`: the 8 gate verdicts + the hole list + the
   smallest fix per hole. **No SPEC_AUDIT file → the pin is not dispatchable.**

## §6 CALIBRATION (the jarvis-upper re-score — what each gate would have said)

| gate | verdict on the real spec | the token it would have emitted |
|---|---|---|
| G1 | mission noun "guardrails/comms" had no runnable item | `SCOPE-NOUN-MISSING:comms` |
| G2 | scope item 15 (CLI verbs) had no runnable verification; 6 of 9 never built | `CRITERION-FUNCTION-ONLY:cli-verbs` |
| G3 | SC1-SC12 all satisfiable by fixture tests | `FIXTURE-SATISFIABLE:SC1..SC12` |
| G4 | no liveness criterion anywhere | `NO-LIVENESS-CRITERION` |
| G5 | DT1 reduced from the written full loop | `TEST-SHAPE-DRIFT:DT1` |
| G6 | spec + build same session | `SELF-AUTHORED-SPEC` |
| G7 | client.ts 0 callers; EventRail constructed only in tests | `ORPHAN-MODULE:ao-client/client.ts` |
| G8 | no entry point existed for a "system" mission | `NO-ENTRY-POINT` |

**Eight of eight gates would have fired.** The spec would never have been dispatchable,
and the two-session token burn would have been avoided at the cost of one audit pass.

## §7 SELF-CHECK

- Did every gate run against the CURRENT tree (not memory)? 
- Is every FAIL token present with its offending row quoted?
- Is the hole list's smallest fix named per hole?
- Was an independent auditor dispatched when G6 fired?
- Is the SPEC_AUDIT file written to disk (an audit in chat only is not the artifact)?

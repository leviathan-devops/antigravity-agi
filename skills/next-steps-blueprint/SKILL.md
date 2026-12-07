---
name: next-steps-blueprint
description: "Generate a BLUEPRINT of a cleanup plan + next steps for a broken or derailed system — the exact process that finally produced a correct plan: read the EXISTING specs first, quote the build's OWN root cause verbatim, then encode the fix as a MECHANICAL PREDICATE that exits nonzero when the error recurs. Use when the operator says \"next steps\", \"what now\", \"cleanup plan\", \"how do we fix this\", \"blueprint the path forward\", \"what do we do about X\", \"the plan\", \"map out the next steps\", or when a build has failed/derailed and a forward plan is needed. NOT for extracting reasoning from a past session, NOT for auditing a claim (zero-trust-audit), NOT for a single small change (goal-prompt), NOT for designing a brand-new greenfield thing (design-blueprint)."
---

# Next-Steps Blueprint

**Announce:** Using next-steps-blueprint skill.

Produce a **blueprint of a cleanup plan + next steps** for a system that is broken, derailed, or half-built. The output is a document a successor can EXECUTE — not another analysis of the broken state.

## THE ONE-SENTENCE LAW

```
READ THE EXISTING SPECS  →  QUOTE THE BUILD'S OWN ROOT CAUSE VERBATIM  →  ENCODE THE FIX
AS A MECHANICAL PREDICATE THAT EXITS NONZERO WHEN THE ERROR RECURS.
```

**★ THE SINGLE MOST IMPORTANT DISTINCTION IN THIS SKILL:**
```
INSTRUCTION-FORM (BANNED as the fix)     PREDICATE-FORM (REQUIRED)
"wire the 6 layers into the kernel"      "a layer is UP iff consumers>=1 AND
"make it production grade"                decisionsInfluenced>=1, else GI_LAYER_UNCONSUMED"
"don't be theatrical"                     "a claimed change with no disk diff → KICK BACK"
★ AN INSTRUCTION CAN BE SKIPPED. A PREDICATE FAILS. If nothing EXITS NONZERO when the
  error recurs, the output is documentation, not a fix. THE TEST: does it exit nonzero?
```

## WHY THIS SKILL EXISTS (the measured failure it prevents)

A real incident (2026-09-20 → 2026-09-22, the GI Kernel): **two days and ~7 audit passes produced 7 autopsies, an anti-pattern catalog, and a cleanup plan — and ZERO build plan.** The root cause was on disk the whole time, written by the build itself:

> *"I treated the 6 graph layers as a REGISTRATION PRECONDITION — a substrate to bring UP — instead of as THE INPUT TO EVERY DECISION. ★ THE CATEGORY ERROR, IN ONE LINE: I TREATED THE EYES AS A LIGHT SWITCH."*

**It was READ — and filed as a FINDING instead of treated as the SPEC.** That is the failure this skill exists to kill: **an analysis that exists, is read, and is not ACTED ON.** A plan that describes the broken state is the waste; a plan that encodes a predicate is the fix.

---

## THE PROCESS (8 steps, in order — do not skip)

### STEP 1 — READ THE EXISTING SPECS FIRST (the pivot)

**Before writing a single planning line, find and read what the operator has ALREADY authored about this system.**

```bash
# find the build package / specs / plans
find . -maxdepth 4 -name '*.md' | grep -iE 'spec|blueprint|plan|dpl1|master_context'
# read the mission/index first, then every spec & fresh master context graph
```

**THE LAW: an existing spec is a PRIOR ANALYSIS by the operator, with the load-bearing decisions already made. Re-deriving it is the waste.**

**THE FAILURE MODE THIS KILLS:** authoring a fresh plan from your own understanding of the state. That produces a document that COMPETES with the authority instead of executing it.

**IF NO SPECS EXIST:** say so explicitly, then build the plan from the measured state — and mark every decision PROPOSED.

### STEP 2 — QUOTE THE BUILD'S OWN ROOT CAUSE, VERBATIM

**Search the project for its own post-mortem, failure log, retro, incident report, or inline source-code admission comments. Quote the root cause VERBATIM — never paraphrase it.**

```bash
grep -rn "root cause\|category error\|the real problem\|derailment\|OFF\|REJECTED" \
  --include='*.md' --include='*.py' --include='*.ts' . | head -40
```

**THE LAW: a build's own post-mortem or verbatim code admission is a golden-reasoning artifact written by the author, at the moment of failure, WITH the untaken branch supplied. It is the highest-value datum in the project.**

**THE FAILURE MODE THIS KILLS:** substituting your own diagnosis. Yours will be a **SYMPTOM LIST** ("7 of 8 systems are garbage"); theirs will be the **MECHANISM** ("I classified them as infrastructure, not as intelligence"). A fix aimed at a symptom list produces a checklist a successor can complete without changing the cause.

**REQUIRED IN THE OUTPUT:** the root cause quoted in a blockquote with its `file:line` anchor, and the three (or more) sub-layers of the cause named if the post-mortem names them.

### STEP 3 — MEASURE 3 INDEPENDENT PROOFS

**A quoted root cause is a CLAIM. Three mechanical proofs make it a MEASURED FACT.** For the named mechanism, find three independent commands that demonstrate it.

```
PROOF 1  the CODE that commits the error        (grep the function, read the body)
PROOF 2  the ID/TOKEN that appears in the wrong place only  (grep the identifier)
PROOF 3  the PLAN/DOC or runtime sweep that proves the impact (runnable probe / dump)
```

**THE PAYOFF:** proof 2 is the one that generalizes — "does the identifier appear in a consumer file?" is a COMMAND, so it becomes a **detector** in STEP 6.

**EVERY PROOF CARRIES ITS COMMAND AND ITS RAW OUTPUT.** A proof without its command is a memory.

### STEP 4 — ★ ENCODE THE FIX AS A MECHANICAL PREDICATE (the load-bearing step)

**This is the step that separates a real blueprint from every prior artifact.** Convert the mechanism into a predicate that the system CHECKS and FAILS on.

```
THE SHAPE OF A PREDICATE:
  interface <TheContract> {
    <the counted thing>: <type>;      ← the thing that must be nonzero
    <the effect count>: number;       ← the verdicts it changed
  }
  A <component> IS VALID IFF <count> >= 1 AND <effectCount> >= 1,
  ELSE <NAMED_ERROR> (a LOUD failure, never a silent pass).

WORKED INSTANCE:
  A LAYER IS VALID IFF consumers.length >= 1 AND decisionsInfluenced >= 1,
  else GI_LAYER_UNCONSUMED.
  ★ up=11/11 becomes worthless. consumed:8 is the only green.
  ★ THE METRIC INVERTS: the old number measured FILES; the new one measures WIRING.
```

**RULES:**
- **THE PREDICATE MUST FAIL, NOT WARN.** A warning is documentation.
- **NAME THE ERROR.** A frozen token (e.g. `GI_LAYER_UNCONSUMED`) is testable; a sentence is not.
- **INVERT THE METRIC** if the existing metric measures the wrong thing (existence instead of use, shape instead of reachability).
- **THE COUNTERFACTUAL TEST:** write down what the artifact would look like if the fix were reversed. If the counterfactual is "the original bug returns", the predicate is correctly aimed. If it is "nothing changes", the predicate is decorative — redesign it.

### STEP 5 — THE WAVE PLAN WHERE EVERY WAVE CARRIES ITS EDGE

**If the plan has waves, each wave's deliverable is THE EDGE — never a file.**

```
BANNED (the file-organized wave — root-cause layer 1):
  W1  fire-ledger.ts      W2  oracle.ts      W3  fire-gate.ts

REQUIRED (the edge-organized wave):
  W1  L5 CORBELL → the settlement rung    gate: a fact flips a fire
  W2  TSG → the meaning gate              gate: a meaning verdict
  W3  the REGISTER reports CONSUMPTION    gate: 0 consumers → UNCONSUMED
★ AND THE GATE: A WAVE NAMING ONLY A FILE AND NO EDGE IS REFUSED.
```

**THE LAW: the wave table IS the build's DNA. A file-organized table CANNOT produce a wired system — the edge has no place to live.** Fixing everything else while leaving the table in file-form reproduces the derailment by construction.

### STEP 6 — THE DETECTORS (one command, exit nonzero = FAIL)

**Every failure mode from STEP 2/3 becomes a DETECTOR: a command that exits nonzero.**

```
CLASS                    THE DETECTOR                                  AUTO-REJECT
────────────────────────────────────────────────────────────────────────────
THE PHANTOM              git diff --name-only → empty                  KICK BACK
THE UNWIRED              grep the identifier in a consumer file        FAIL
THE UNCOVERED            the rule settles on a value the source lacks  FAIL
THE STALE                source mtime > the artifact mtime             FAIL
THE THEATRICAL TEST      the test does not import the real artifact    FAIL
THE CIRCULAR TOKEN       the token is in prose, not a tool result      FAIL
THE SILENT FALLBACK      grep for the allow-shape on a missing dep     FAIL
THE PROSE CLAIM          a claim with no artifact reference            FAIL
★ BUNDLE THEM INTO ONE COMMAND: bash scripts/<name>-firewall.sh → exit nonzero = FAIL.
```

**EVERY DETECTOR MUST BE RUNNABLE.** A detector that is a bare keyword grep with no artifact is a lexicon violation — it must check the OBSERVABLE thing (a diff, a count, a row, a token in a tool result).

### STEP 7 — THE EXECUTION CONTRACT (how it is policed)

```
1 DISPATCH   subagent / swarm / wave-manager (never a hand-written manifest)
2 POLL       the live session/task stream — the ONLY liveness truth
3 AUDIT      a THE STREAM GATE   the return is intact (no truncation)
             b THE PHANTOM CHECK  sha256 before/after — a change MUST exist
             c THE PER-HUNK       every hunk exists on disk
             d THE MECHANICAL     RUN tests + compiler + live replay YOURSELF
             e THE FIREWALL       the detectors → exit 0?
             f THE ADVERSARIAL    the negative half (zero misfire)
4 VERDICT    CORRECT|FLAWED|FITTED-TO-GOLDEN|FABRICATION|VIOLATION|CREEP
5 CLOSE      the ledger row + durable facts + checkpoint commit
★ A WAVE CLOSES ONLY ON THE ORCHESTRATOR'S VERIFIED VERDICT. A subagent return closes NOTHING.
★ THE ESCALATION LADDER: VIOLATION 1 → kick · VIOLATION 2 → reassign · VIOLATION 3 →
  RETIRE THE DESK and build it yourself. (The third occurrence is a design order.)
```

### STEP 8 — THE ARTIFACT

Write to `reports/{System}_NEXT_STEPS_BLUEPRINT_v{N}.md` (bump, never overwrite). **Required sections, in order:**

```markdown
# {SYSTEM} — NEXT-STEPS BLUEPRINT v{N}
## §0  THE VERDICT (one screen: the state, the cause, the fix, in 6 lines)
## §1  THE MEASURED START STATE (a table: component | declaration | IS IT WIRED?)
## §2  ★ THE ROOT CAUSE, VERBATIM (blockquote + file:line + the sub-layers)
## §3  THE THREE PROOFS (each with its command + raw output)
## §4  ★ THE PREDICATE (the interface + the validity law + the named error + the counterfactual)
## §5  THE WAVE PLAN (every row an EDGE; the refusal rule stated)
## §6  THE DETECTORS (the table + the one-command firewall)
## §7  THE EXECUTION CONTRACT (the per-wave audit loop + the escalation ladder)
## §8  THE EXACT TESTS (positive + negative per component; the live/container scenarios)
## §9  THE SCOPE (the operator's scope, VERBATIM, with NO SHRINK stated)
## §10 THE OPEN DECISIONS (each with its default — no stalls)
## §11 WHAT IS ALREADY ON DISK (the pinned package the build starts from)
## §12 THE SELF-CHECK + THE RESIDUAL
```

**DENSITY FLOORS:** 300+ lines · ≥10 `file:line` anchors · every diagram box-law clean (≤76 cols) · every claim anchored or marked PROPOSED.

---

## THE ANTI-CHEAT CLAUSES (agents will cheat, lie, and derail — close every hole)

**These are the holes a lazy or malicious agent uses. Every one must be explicitly closed IN THE BLUEPRINT.**

```
HOLE 1 · THE SCOPE SHRINK
  the agent reduces the operator's scope to what it can finish ("build 2 layers that work")
  CLOSE: §9 carries the operator's scope VERBATIM + the sentence "NO SHRINK. A build that
         wires fewer components is a FAILED BUILD, not a smaller scope."

HOLE 2 · THE INSTRUCTION-FORM FIX
  the agent writes "wire X" and calls it a plan
  CLOSE: §4 REQUIRES a predicate with a named error token + the counterfactual test.
         A blueprint whose §4 is prose is INVALID.

HOLE 3 · THE SYMPTOM DIAGNOSIS
  the agent substitutes its own state-list for the build's own mechanism
  CLOSE: §2 REQUIRES the verbatim quote + file:line. A paraphrase is a FAIL.

HOLE 4 · THE FILE-ORGANIZED WAVE
  the agent's wave table names files, so the edge is never built
  CLOSE: §5's gate REFUSES a wave with no edge.

HOLE 5 · THE UNRUN DETECTOR
  the agent lists detectors it never runs
  CLOSE: §6 requires the ONE COMMAND + the exit-code rule; the blueprint is invalid if the
         firewall script does not exist.

HOLE 6 · THE GREEN-BATTERY-AS-CAPABILITY
  the agent cites "N tests pass" as proof the system works
  CLOSE: §8 requires POSITIVE + NEGATIVE per component, with the negative half proving
         zero-misfire; a suite with no negative half is HALF A SUITE.

HOLE 7 · THE UNANCHORED CLAIM
  the agent asserts a number or a path from memory
  CLOSE: every claim carries a command output or a file:line, or is marked PROPOSED.

HOLE 8 · THE MISSING RESIDUAL
  the agent claims totality
  CLOSE: §12 names what could NOT be determined + what evidence would determine it.
```

---

## ANTI-PATTERNS (each is a skill FAILURE)

| the anti-pattern | what it produces | the law that kills it |
|---|---|---|
| Doc-after-doc about the state | N analyses, 0 plan | STEP 4: predicate-form only |
| Your own diagnosis over the build's | a symptom list, not a mechanism | STEP 2: quote verbatim |
| "Wire X" / "make it work" | a skippable instruction | STEP 4: it must exit nonzero |
| A wave table naming files | a wired-less system, again | STEP 5: every wave carries its edge |
| Detectors that are never run | documentation | STEP 6: one command, exit code |
| Positive-only tests | teeth proven, aim not | STEP 8: both halves |
| A plan that shrinks the scope | a partial build sold as complete | §9: the operator's words verbatim |
| No residual | false totality | §12 |

---

## RED FLAGS — STOP AND FIX

- **A blueprint whose §4 is prose** → the fix is an instruction. Rewrite as a predicate.
- **A root cause you paraphrased** → go back and quote it verbatim with its anchor.
- **A wave table with file-named waves** → rewrite every row as an edge.
- **A detector you have not run** → run it; record the exit code.
- **A number without its command** → measure it or mark it PROPOSED.
- **A scope smaller than the operator's** → restore the operator's words verbatim.
- **No residual** → name what could not be determined.

---

## SELF-CHECK (before delivering)

```
[ ] STEP 1: the existing specs were found and read (or their absence stated)
[ ] STEP 2: the root cause is QUOTED VERBATIM with a file:line anchor
[ ] STEP 3: three independent proofs, each with its command + raw output
[ ] STEP 4: ★ the fix is a PREDICATE with a named error + the counterfactual written
[ ] STEP 5: every wave carries an EDGE; the refusal rule is stated
[ ] STEP 6: the detectors are runnable; the one-command firewall exists
[ ] STEP 7: the execution contract names the per-wave audit + the escalation ladder
[ ] STEP 8: the artifact has all 13 sections (§0-§12), ≥300 lines, ≥10 anchors
[ ] the anti-cheat clauses: all 8 holes closed explicitly
[ ] the scope is the operator's VERBATIM, with NO SHRINK
[ ] the residual is named
```

## COMPOSITION

- **vs `zero-trust-audit`** — that judges a CLAIM (is it true?); this plans the FIX.
- **vs `design-blueprint`** — that designs something NEW; this plans the cleanup + next steps for something BROKEN.
- **vs `goal-prompt`** — that mints the executable `/goal` pin; THIS produces the blueprint the pin derives from.
- **vs `show-me`** — that emits a plan/blueprint in chat; this is the SPECIALIZED process for a cleanup-and-next-steps blueprint, and `show-me`'s ASCII 76-col visual law applies to diagrams in the output.

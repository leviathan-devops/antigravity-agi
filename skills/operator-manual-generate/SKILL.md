---
name: operator-manual-generate
description: Write an OPERATOR MANUAL — how to USE a piece of machinery, complementary to its bible (what it IS) and blueprint (why it is designed that way). Use when the operator says "operator manual", "operators manual", "how do i use this", "how do i run this", "write the manual", "the runbook", "how to operate", "usage manual", "operating manual", "a manual for X", "how would someone else run this", "the recovery steps", "what do i do when it breaks", "companion to the bible". Produces procedures, symptom-to-action tables, and a recovery runbook by WALKING the machinery cold. NOT for explaining how it works (trident-bible-writing) or why it is designed that way (blueprinting).
---

# Operator-Manual-Generate — The Procedure

**Announce:** Using operator-manual-generate skill.

## §0 · THE CORE

The operator drew the line, and the line is the whole design:

> *"those explain how it works this explains how to use it"*

**Three documents, three questions. The manual answers the third, and only the third.**

```
┌──────────────────┬────────────────────────────┬──────────────────────┐
│ THE DOCUMENT     │ ITS QUESTION               │ ITS READER'S POSTURE │
├──────────────────┼────────────────────────────┼──────────────────────┤
│ THE BLUEPRINT    │ WHY does it exist, and     │ DESIGNER — will       │
│                  │ why THIS design?           │ change or extend it   │
│                  │ (mechanism, laws, forks)   │                       │
├──────────────────┼────────────────────────────┼──────────────────────┤
│ THE BIBLE        │ WHAT is it, and what is    │ MAINTAINER — will     │
│                  │ true about it?             │ repair or resume it   │
│                  │ (architecture, decisions,  │                       │
│                  │  failures, iron laws)      │                       │
├──────────────────┼────────────────────────────┼──────────────────────┤
│ THE OPERATOR     │ HOW do I USE it, and what  │ OPERATOR — will       │
│ MANUAL           │ do I do when it breaks?    │ RUN it today          │
│                  │ (procedure, symptoms,      │                       │
│                  │  recovery)                 │                       │
└──────────────────┴────────────────────────────┴──────────────────────┘
```

**THE FAILURE THIS SKILL KILLS — the most common documentation failure there is:**

> **A document written from the BUILDER's perspective, handed to an OPERATOR.**

The builder's perspective explains *what the machinery is and how it works*. An operator
arriving at a cold machine at 2am does not need to know how it works. **They need to know what
to type, in what order, and what to do when it says no.**

**Why the failure is structural:**
- **The builder cannot un-know the mechanism.** Everything is obvious from inside, so the manual
  assumes the reader already knows the thing it exists to teach.
- **None of the other docs cover it.** The blueprint answers WHY; the bible answers WHAT. Both
  are complete, correct, and useless for operating.
- **The hard part is not the happy path.** The value is entirely in the **failure branches** —
  and the builder never experienced them, because the builder's machinery worked.
- **Nothing enumerates the operator's ACTIONS.** The blueprint enumerates decisions; the bible
  enumerates decisions/constants/failures. **Nothing enumerates verbs.** The action set is a
  different axis — which is why the manual cannot be extracted from the other two.

```
    THE BIBLE / BLUEPRINT   describe a MACHINE     (nouns · state · truth)
    THE OPERATOR MANUAL     describes a PROCEDURE  (verbs · sequence · symptom→action)
    THE INVERSION           the manual is written by SIMULATING AN OPERATOR from a cold
                            start — never by describing the machinery from inside
```

**THE INVERSION:** the skill does not ask the agent to "write a clear manual" — the
builder's-perspective gravity wins every time. Instead it forces **the COLD-START DRILL**: the
builder becomes the operator, walks the procedure from a cold machine, performs each step,
observes each failure branch, and writes down what a stranger needs. **The drill is not a review
of a draft; it is how the draft is produced.** Every step written must have been WALKED.

---

## §1 · THE MACRO PATTERN — THE COLD START

```
  M0 · NAME THE MACHINERY + THE OPERATOR'S PURPOSE
       what is operated · what job is the operator hiring it for · the ONE outcome
  M1 · INVENTORY THE PREREQUISITES   what must be TRUE before step 1
  M2 · ENUMERATE THE ACTIONS         every verb, in order, with preconditions
                                     + observable result  ← THE DENOMINATOR
  M3 · WALK IT COLD                  perform each action from a cold start
  M4 · HARVEST THE FAILURE BRANCHES  every place it failed or could fail
  M5 · WRITE THE PROCEDURE           numbered steps, no theory
  M6 · THE FRESH-OPERATOR DRILL      a zero-context agent runs it cold
  M7 · CLOSE?  did the operator complete the job with ZERO questions?
```

### M0 · NAME THE MACHINERY + THE PURPOSE

Two things, both required:
- **WHAT is being operated** — the tool, skill, daemon, system. Named precisely.
- **WHAT JOB the operator is hiring it to do** — the OUTCOME, not the feature list.

The second is where manuals fail. A manual for a *skill* is not a manual for *markdown files*;
the operator's job is *"produce a design document a builder can implement."* **Naming the job
correctly is what gives the procedure a beginning and an end.**

### M1 · INVENTORY THE PREREQUISITES

What must be true BEFORE step 1: files present, session state, credentials, environment,
permissions, prior artifacts. **This is the section every builder-written manual omits** —
because the builder's environment always already had them.

### M2 · ENUMERATE THE ACTIONS — THE DENOMINATOR

Every verb the operator performs, in order. Each action:

```
  A-<n> │ PRECONDITION:  what must be true before this action
        │ ACTION:        the exact thing the operator does
        │ EXPECTED:      what should appear if it worked
        │ IF NOT:        what to do when it does not  (→ the failure table)
        │ PROVES:        what this action establishes (the confidence checkpoint)
```

**The denominator makes completeness checkable** — a manual that omits A-7 is a manual with a
hole a cold operator falls into.

### M3 · WALK IT COLD — the authoring method

Perform each action from a cold start. Record honestly:
- what ACTUALLY happened (not what should happen)
- where the procedure stalled
- what output was ambiguous
- what the reader would have needed and did not have

### M4 · HARVEST THE FAILURE BRANCHES

Every place the walk failed or threatened to. **The highest-value content in any manual, and
unobtainable without M3** — a builder writing from memory produces the happy path and guesses
at the failures.

```
  SYMPTOM → ACTION, always:
    "exit 0 with an empty list"        → "the store is not indexed; run A-3"
    "the session shows the wrong model" → "run A-5; if it recurs, A-6"
    "the process exits silently"        → "check the log at <path>; the usual cause is A-2 skipped"
```

**The distinction from the bible's failure section:** the bible says *Symptom → Root Cause →
Fix → Prevention* (a maintainer's causal chain). The manual says ***Symptom → ACTION*** (an
operator's next move). **Same symptom, different right-hand column, different reader.**

### M5 · WRITE THE PROCEDURE

Numbered steps. Each carries: what to run, what you should see, and what to do if you see
something else. **First person imperative. No theory. No mechanism.** If a step needs a
paragraph of explanation, the manual has failed at that step — that explanation belongs in
the bible.

### M6 · THE FRESH-OPERATOR DRILL

A zero-context agent gets ONLY the manual and must run it cold. **Its questions ARE the holes;
its failures ARE the defects.**

### M7 · CLOSE?

Zero questions and a completed job = done. **YIELD = the question count per pass**; the loop
terminates at zero.

---

## §2 · THE UNIVERSAL ACTION GENERATOR

For any machinery, these produce the action set (M2).

| # | The question | The actions it yields |
|---|---|---|
| 1 | What is the ONE outcome the operator wants? | the terminal action + the definition of done |
| 2 | What must exist before anything can start? | the prerequisite inventory (M1) |
| 3 | What is the first thing the operator types? | the entry action (never obvious) |
| 4 | What must happen between the start and the outcome? | the ordered middle steps |
| 5 | How does the operator KNOW each step worked? | the observable per step (confidence checkpoints) |
| 6 | What can go wrong at each step? | the failure branches (M4) |
| 7 | What does the operator do when a step fails? | the recovery actions |
| 8 | How does the operator undo this? | the rollback — **and whether one exists** |
| 9 | How does the operator know they are DONE? | the completion evidence |
| 10 | What does the operator do NEXT TIME? | the resume path (run 2 ≠ run 1) |
| 11 | What would a stranger get WRONG here? | the traps — steps needing emphasis |
| 12 | What can the operator NOT do? | the limits — stated plainly, before discovery |

**Questions 8, 10 and 12 are the ones no doc answers.** #8 is the first question a cautious
operator asks. #10 is where a manual earns repeat use. **#12 is where the machinery's honest
boundary lives — and an operator who discovers a limit by hitting it distrusts everything
else in the doc.**

---

## §3 · THE FOUR PLAYBOOKS

### PLAYBOOK A — A SKILL / COMMAND
> *"you can build an operator manual for the blueprinting skill as an example"*

**The machinery:** a skill invoked by a trigger, producing an artifact.
**The operator's job:** get the artifact they need without knowing the skill's internals.
**The actions:** recognize when to invoke · invoke · supply what it needs · read the output ·
act on the result · handle a bad result.
**The traps:** invoking it for the wrong job (the negative triggers) · a thin input · accepting
a thin output · missing the residual.
**Closure:** the fresh-operator drill completes an invocation with zero questions.

### PLAYBOOK B — A DAEMON / SERVICE
**The actions:** install · configure · start · **verify it is alive** · operate · read health ·
restart · stop · recover from a crash.
**The traps:** the silent death · the stale process from a previous version · the config written
but not reloaded.
**Closure:** the drill starts, operates, kills and recovers it with zero questions.

### PLAYBOOK C — A BUILD / RIG (a container, a deployment)
**The actions:** prove the environment · deploy · **verify the identity (sha/version)** ·
exercise the core path · observe · tear down.
**The traps:** **the stale deploy** (verifying the OLD dist) · the environment blind spot · the
container that adopted-by-recreation and destroyed state.
**Closure:** the drill deploys, verifies the SHA matches the intended build, exercises the path.
**Cross-ref:** this playbook's actions come from `runtime-grade`'s hot-seat drills — the manual
is the WRITTEN form of the drill the agent performs.

### PLAYBOOK D — A PIPELINE / WORKFLOW
**The actions:** run each stage · verify each stage's gate · handle a stage failure · resume
from a failed stage · ship.
**The traps:** **treating an intermediate stage's green as the whole pipeline's green** · resume
from the wrong stage · skipping a gate.
**Closure:** the drill runs the pipeline, hits a stage failure DELIBERATELY, resumes, and ships.

---

## §4 · THE ENFORCEMENT LAWS

1. **OPERATOR-POSITION LAW** — written from the operator's position: cold machine, no context,
   one job. The builder's position is forbidden as an authoring stance.
2. **ACTION-ENUMERATION LAW** — enumerates ACTIONS (verbs), never features or components
   (nouns). Every action is an A-numbered row. An unnamed action is a hole.
3. **COLD-START LAW** — begins where NOTHING is set up. Prerequisites are INVENTORIED, never
   assumed.
4. **WALK LAW** — every step was WALKED before it was written. A step from memory is unverified,
   and the walk is what produces the failure branches. **A manual whose steps were not walked is
   a guess with formatting.**
5. **SYMPTOM→ACTION LAW** — every documented failure is a SYMPTOM → ACTION pair. **Root-cause
   analysis belongs in the bible and is FORBIDDEN here** — an operator mid-failure cannot act
   on a mechanism.
6. **RECOVERY LAW** — every procedure states how to know it failed, how to abort, how to roll
   back (or explicitly that rollback is impossible), and how to resume. **A manual with no
   recovery section is a manual for a machine that has never failed.**
7. **FIRST-PERSON IMPERATIVE LAW** — *"Run `/blueprinting`."* Not *"the skill can be invoked."*
   **Descriptive voice is the builder's-perspective leak**, and it appears exactly where the
   author stopped walking and started recalling.
8. **LIMITS LAW** — states what the operator CANNOT do, up front. **A limit discovered by
   hitting it teaches the operator to distrust the whole document.**
9. **NO-DUPLICATION LAW** — does not explain mechanism, architecture or rationale. It
   **cross-references** the bible/blueprint. A manual that re-explains the machinery drifts and
   becomes a second, staler source of truth.
10. **FRESH-OPERATOR LAW** — not delivered until a zero-context agent completes the operator's
    job using ONLY the manual, with zero questions.

---

## §5 · THE FALSIFICATION INSTRUMENTS

```
┌───────────────────────────────────────────────────────────────────────┐
│  INSTRUMENT 1 · THE FRESH-OPERATOR DRILL                              │
│  a zero-context agent gets ONLY the manual + a cold machine and must  │
│  complete the operator's job                                          │
│  → every question it asks      = a documentation HOLE                 │
│  → every step it cannot do     = a missing/corrupt ACTION             │
│  → every failure it hits       = a missing SYMPTOM→ACTION row          │
│  → it COMPLETES with 0 questions = the manual is OPERABLE             │
└───────────────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────────────┐
│  INSTRUMENT 2 · THE ACTION COUNT                                      │
│  actions enumerated (M2) vs actions the drill actually needed          │
│  → a needed action absent from M2 = the DENOMINATOR was incomplete    │
│  → an enumerated action never needed = scope creep in the manual      │
└───────────────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────────────┐
│  INSTRUMENT 3 · THE BUILDER-LEAK SCAN                                 │
│  grep the manual for mechanism/architecture/rationale language        │
│  → "because the system uses X"    = a BUILDER LEAK → move to the bible│
│  → "the architecture consists of" = a BUILDER LEAK → cut, cross-ref   │
│  → "this works by"                = a BUILDER LEAK → cut, cross-ref   │
│  a manual that explains WHY has failed Law 1 and Law 9                │
└───────────────────────────────────────────────────────────────────────┘
```

**Instrument 1 is the operability proof** — deliberately the SAME mechanism `go-deeper` uses,
so the workspace has ONE operability standard. **Instrument 3 is this skill's unique check** —
it catches the builder's perspective leaking back in.

---

## §6 · THE ARTIFACT — THE OPERATOR MANUAL

Written to `{project}/OPERATOR_MANUAL.md` (or `MASTER_CONTEXT/OPERATOR_MANUAL.md` when the
project uses canon docs), with a `_v{N}` series suffix when regenerated.

```
┌─────────────────────────────────────────────────────────────┐
│ HEADER       machinery · version/sha · the operator's job ·  │
│              the companion bible/blueprint (cross-refs)      │
│ §1  WHAT THIS IS FOR   the ONE outcome · when to use it ·    │
│              when NOT to (the negative triggers)             │
│ §2  BEFORE YOU START   the prerequisite inventory — each item│
│              CHECKABLE                                       │
│ §3  THE QUICK START    the shortest path to the outcome      │
│              (≤7 steps — the 80% case)                       │
│ §4  THE FULL PROCEDURE A-1..A-n                              │
│ §5  WHAT YOU SHOULD SEE   the real output at each checkpoint │
│              (verbatim samples)                              │
│ §6  WHEN IT GOES WRONG   SYMPTOM → ACTION table  ← highest-  │
│              value section, produced by the walk             │
│ §7  RECOVERY   abort · rollback (or: impossible) · resume    │
│ §8  THE SECOND RUN   re-running, resuming, incremental use   │
│ §9  THE LIMITS   what the operator CANNOT do                 │
│ §10 THE TRAPS   the steps a stranger gets wrong              │
│ §11 VERIFICATION   how the operator proves the job is done   │
│ §12 THE DRILL   the drill's result: questions asked, holes   │
│              filled, the residual                            │
└─────────────────────────────────────────────────────────────┘
```

**§3 and §6 make a manual usable.** §3 serves the operator who wants the 80% case now (a manual
opening with a 40-step procedure is abandoned at step 4). **§6 serves the operator who is already
broken** — it is the highest-value section and the one no other document type contains.

**The header states the relationship, once:**
```
  WHY it is designed this way  → the blueprint   (cross-ref, not repeated)
  WHAT is true about it        → the bible       (cross-ref, not repeated)
  HOW to use it                → THIS MANUAL
```

---

## §7 · THE COMPOSITION MAP

- `operator-manual-generate` owns: the action enumeration, the cold start, the walk, the
  symptom→action table, the recovery runbook, the limits, the fresh-operator drill.
- **vs `trident-bible-writing` — the cleanest split in the workspace:** the bible answers WHAT IS
  TRUE (status, architecture, decisions, registries, failure ROOT CAUSES, Iron Laws); the manual
  answers HOW TO ACT. **Both document the same machinery from opposite postures.** The bible's
  failure catalog is *Symptom → Root Cause → Fix → Prevention*; the manual's is *Symptom →
  ACTION*. **Same symptoms, different right columns, different readers.** Neither subsumes the
  other; the manual cross-references, never repeats.
- **vs `blueprinting` / `master-blueprint`** — they answer WHY. A blueprint and its manual are a
  natural pair: the blueprint is the design of record, the manual is its user interface.
- **vs `go-deeper`** — production vs verification: `go-deeper`'s fresh-reader drill **TESTS**
  whether a document is operable; this skill **PRODUCES** one that passes it. The instrument is
  borrowed deliberately, not reinvented.
- **vs `runtime-grade`** — the manual is `runtime-grade`'s drills in written form. What the agent
  experiences in the hot seat is what the operator needs written down.

**Precedence:** on the ACTION axis this skill wins. On WHAT (`trident-bible-writing`) and WHY
(`blueprinting`/`master-blueprint`) they win, and the manual cross-references. **Where a fact is
needed in both, the manual carries the minimum and links — duplication between a manual and a
bible is a drift generator.**

---

## §8 · THE TRIGGER SURFACE

**Forward:** `operator manual` · `operators manual` · `operator-manual-generate` · `how do i use
this` · `how do i run this` · `write the manual` · `the runbook` · `how to operate` · `usage
manual` · `user manual` · `the how-to` · `write an operating manual` · `document how to use it` ·
`a manual for X` · `how would someone else run this` · `the recovery steps` · `what do i do when
it breaks` · `companion to the bible` · `companion to the blueprint`

**Negative:** explaining how it WORKS (`trident-bible-writing`) or WHY it is designed that way
(`blueprinting`/`master-blueprint`) · designing the machinery (`blueprinting`) · verifying the
machinery's behavior (`container-testing`/`runtime-grade`) · a report on the build
(`engineering-report`) · explaining a system to a reader who wants to understand (`show-me`).

**Args:** `/operator-manual-generate <machinery>` · `--playbook a|b|c|d` ·
`--quick-start-only` (emit §1-§3) · `--drill` (run the fresh-operator drill against an EXISTING
manual — the verification mode)

---

## §9 · THE WORKED EXAMPLE — the `/blueprinting` manual

Per the operator: *"you can build an operator manual for the blueprinting skill as an example and
backwards engineer the skill from that."* Executed — the manual's outline:

```
§1 WHAT THIS IS FOR
   The one outcome: a COMPLETE 14-section design blueprint you can hand to a builder,
   produced in ONE turn, ending in a named residual.
   USE IT WHEN: a new capability needs designing.
   DO NOT USE IT WHEN: designing a component INSIDE an existing system to a KNOWN
   interface (show-me mode 3); wanting the build spec (spec-update → DPL2); the thing
   already exists (extract it, do not blueprint it).

§2 BEFORE YOU START
   □ the operator's ask, VERBATIM (frustration counts as requirements)
   □ the domain's sibling skills — you will READ them before writing
   □ a writable reports/ dir
   CHECK: `ls .mimocode/skills/*/SKILL.md | head` returns siblings — if nothing, wrong dir.

§3 THE QUICK START (the 80% case)
   1. Say "blueprint X".
   2. It reads the domain's artifacts BEFORE designing. Expect no output yet.
   3. It emits the full 14-section blueprint in chat, ONE artifact.
   4. Read §0 (the mechanism) and §12 (the forks it needs you to rule on).
   5. Rule on the named forks. Its defaults apply until you do.

§4 THE FULL PROCEDURE
   A-1 INVOKE   run `/blueprinting <capability>`
                EXPECT: it begins READING (glob/read) — not writing.
                IF NOT: it started designing → §6 SYM-2.
   A-2 SUPPLY   answer the batched forks (max 3, each with a default)
                EXPECT: ONE question round, not a drip.  IF NOT: §6 SYM-5.
   A-3 RECEIVE  read the emitted blueprint
                EXPECT: 14 sections, 400+ lines, §13 ends with a residual. IF NOT: §6 SYM-1.
   A-4 RULE     rule on §12's named forks (1-2, not all)
   A-5 LAND     "preserve this" → spec-update appends VERBATIM
                EXPECT: the file grows by the exact line count, byte-exact.
   A-6 BUILD    hand the spec to the build path

§6 WHEN IT GOES WRONG
   ┌──────────────────────────────────────┬───────────────────────────┐
   │ SYMPTOM                              │ ACTION                    │
   ├──────────────────────────────────────┼───────────────────────────┤
   │ a section is missing                 │ A-3 re-run; if it persists│
   │                                      │ the target is too vague → │
   │                                      │ reduce the PAIN, not the  │
   │                                      │ target                    │
   │ it designed without reading anything │ STOP — it skipped MOVE 1. │
   │ (writes before reads)                │ Re-invoke, name the       │
   │                                      │ sibling artifacts to read │
   │ the blueprint is under 400 lines     │ a section is hollow — check│
   │                                      │ §1, §4, §6, §11           │
   │ it asks "should I proceed?"          │ a violation; answer "yes, │
   │                                      │ proceed" and note it      │
   │ it asks questions in a drip          │ answer only the first;    │
   │                                      │ demand the batch          │
   │ a fork has no recommended default    │ reject it — every fork    │
   │                                      │ must carry a default      │
   └──────────────────────────────────────┴───────────────────────────┘

§7 RECOVERY
   ABORT: mid-blueprint, say "stop" — nothing is written until you ask.
   ROLLBACK: chat-only until you say preserve → nothing to roll back before that.
             After a spec-update append, rollback = truncate to the pre-append line
             count (recorded).
   RESUME: the blueprint is in chat; re-invoking restarts. To resume, quote §0-§12 back.

§9 THE LIMITS
   ✗ it does not build — it designs.
   ✗ it does not verify claims — that is zero-trust-audit.
   ✗ it does not produce the 3000-line build spec — that is DPL2.
   ✗ it cannot design well with NO readable domain — it will say so.
```

**THE BACKWARD-ENGINEERING — what writing the manual REVEALED about the skill.** Three real
deltas against the deployed `/blueprinting`, found because the operator position makes them
visible:

```
 FINDING 1 — NO PRE-WRITE CONFIDENCE CHECKPOINT (MEDIUM)
   The manual's A-1 has an EXPECT + an IF-NOT: "it begins READING, not writing."
   The SKILL never states this as an OPERATOR-OBSERVABLE. MOVE 1 should be observable:
   the first tool calls must be reads/globs, and a write before a read is detectable.
   Why it matters: the skill's most-violated move is currently unobservable to the
   operator it serves.

 FINDING 2 — THE ROLLBACK SURFACE IS UNDOCUMENTED (LOW)
   The manual DERIVED it (chat-only until "preserve"; then truncate to the recorded
   count). PHASE 5 never states what is reversible BEFORE that point.

 FINDING 3 — NO GREENFIELD LIMIT IN THE TRIGGER SURFACE (LOW)
   The manual states the limit up front; the skill buries it in troubleshooting.
   The limit belongs where the operator sees it BEFORE invoking.
```

**This is the round trip working as intended: writing the procedure exposed three things the
skill's own text did not say** — because the manual forces the OPERATOR's position, where the
gaps are immediately visible. **The manual is not just documentation; it is a lens that finds
the machinery's unstated assumptions.**

**The residual:** the three deltas are PROPOSED, not applied — applying them modifies a deployed
skill and needs a ruling.

---

## §10 · SELF-CHECK + RED FLAGS

**Verify:**
- The operator's JOB named (not the feature list)?
- Prerequisites inventoried, each checkable?
- A quick start present (≤7 steps)?
- Every action A-numbered with precondition · action · expected · IF-NOT?
- Every step WALKED, not recalled?
- The symptom→action table present, produced by the walk?
- Recovery: abort · rollback (or explicitly impossible) · resume?
- The LIMITS stated up front?
- The builder-leak scan run (no mechanism/rationale)?
- The fresh-operator drill run, with the question count reported?

**RED FLAGS — STOP:**
- The manual explains how it WORKS → a builder leak (Laws 1, 9).
- Steps written in descriptive voice (*"the skill can be invoked"*) → the leak's signature.
- No symptom→action table → the highest-value section is missing.
- No limits section → the operator will hit one and distrust the doc.
- No recovery section → a manual for a machine that never fails.
- A step with no EXPECTED → the operator cannot tell whether it worked.
- Delivered without the fresh-operator drill → unproven operability.
- The manual duplicates the bible instead of cross-referencing → a drift generator.

---
name: root-cause
description: Find WHY something happened, HOW it happened, and WHY IT WAS ALLOWED to happen — the failed mechanisms, the missing gates, and the systemic reason the defect reached the user. Use when the operator says "root cause this", "why did this happen", "how did this get through", "what went wrong", "postmortem", "autopsy", "why was this allowed", "what failed", "RCA", or after any incident, regression, escaped bug, or repeated failure. Produces a graded RCA with the containment ladder. NOT for fixing a known bug (that is debugging) and NOT for verifying claims (that is zero-trust-audit).
---

# Root Cause — WHY · HOW · WHY-ALLOWED

**Announce:** Using root-cause skill.

## §0 · THE FIRST-PRINCIPLES CORE

Most root-cause work answers two questions and stops. Those two questions are the easy ones,
and stopping at them is why the same class of defect recurs.

```
  THE THREE QUESTIONS — and only the third is load-bearing:

  ① WHY did it happen?        → THE TRIGGER      (the proximate action or condition)
  ② HOW did it happen?        → THE MECHANISM    (the causal path from trigger to outcome)
  ③ WHY WAS IT ALLOWED?       → THE CONTAINMENT  (which gates existed, which fired,
                                                 which were missing, and WHY)

  ① and ② identify the defect.  ③ identifies the SYSTEM that let it through.
  Fix ① and you fix one instance. Fix ③ and you fix the class.
```

**THE REDUCTION — from first principles:**

> **A defect that reached a user is NEVER a single failure. It is a SERIES of failures.**
> Between a defect's birth and the user's experience there is a chain of gates: the type
> checker, the test, the review, the build, the deploy, the runtime check, the operator's
> own eyes. **Every one of them either did not exist, did not fire, fired and was ignored,
> or fired and was bypassed.** The root cause is that SET — not the trigger.

```
        THE BIRTH                    THE GATES                      THE USER
        ┌────────┐   ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐           ┌──────┐
        │ defect │──►│ G1 │─►│ G2 │─►│ G3 │─►│ G4 │─►│ G5 │──────────►│ pain │
        └────────┘   └────┘ └────┘ └────┘ └────┘ └────┘           └──────┘
                       ✗      ✓      ∅     ✗      ✗
                    failed  passed  ABSENT failed failed

        THE RCA THAT ANSWERS ① AND ② ONLY:  names the defect.
        THE RCA THAT ANSWERS ③:             names the five gates and why each
                                            one let it through — INCLUDING the
                                            gate that does not exist at all (∅),
                                            which is usually the real finding.
```

**WHY THE THIRD QUESTION IS AVOIDED** — and this is itself a finding worth stating:

- **It is uncomfortable.** ① and ② blame the code. ③ asks why the PROCESS didn't catch it,
  which implicates the process, the reviews, and the tools.
- **It looks like process work.** "Add a gate" feels like bureaucracy; "fix the bug" feels
  like engineering. The first prevents the class; the second removes one instance.
- **It has no single answer.** ① and ② produce a sentence. ③ produces a SET, and a set is
  harder to write up — so it gets skipped.
- **The gates LOOKED fine.** A gate that passed looks healthy. Only by asking "what SHOULD
  have caught this?" does a passing gate become suspicious.

**The signal you have stopped too early:** your RCA ends with a bug you can fix. A real RCA
ends with **a gate that does not exist** — and usually that gate is the cheapest thing in the
whole write-up.

**The loop (the deep reasoning loop the operator asked for):** ask **"and why was THAT
allowed?"** repeatedly, and keep going until you reach a gate that **does not exist**. A gate
that exists-and-failed has a fix (the gate). A gate that does not exist has a better one (build
it). **Stopping at an existing gate is stopping one level too shallow.**

---

## §1 · WHEN TO USE / NOT

**USE when:**
- An incident happened (outage, corruption, data loss, a leaked credential, a wrong answer
  delivered to the user).
- A defect ESCAPED — it reached production, a report, or a claim.
- **A failure REPEATED** — the same class twice is proof the first RCA stopped at ①/②.
- The operator says "why did this happen", "how did this get through", "what failed".
- Before a retro, a postmortem, or a fix that "should never happen again".

**NOT for:**
- **Fixing a known bug** — that is `systematic-debugging` / `compose:debug`. Root-cause
  explains; it does not patch. (Do the RCA first, then debug with the containment in view.)
- **Verifying whether a claim is true** — that is `zero-trust-audit` (is the claim
  reproduced?) or `how-close` (how functional is the core?). Root-cause asks *why*, not *is*.
- **Hunting for unknown defects** — that is `red-team-pressure-test` (an exhaustive
  adversarial sweep). Root-cause runs on an event that already happened.
- **Choosing between approaches** — `trident-problem-solving` / `fable-problem-solving`
  classify a problem and select a framework. Root-cause is the post-incident instrument.

**The boundary, stated once:** the *problem-solving* skills diagnose a problem you are FACING.
`root-cause` diagnoses an outcome that already OCCURRED, and it goes one layer deeper than any
of them by asking who-should-have-stopped-it.

---

## §2 · THE MACRO LOOP (six phases)

```
┌──────────────────────────────────────────────────────────────────────┐
│ R0 · ESTABLISH THE FACT      what exactly happened, measured          │
│ R1 · THE TRIGGER (WHY)       the proximate cause, evidenced           │
│ R2 · THE MECHANISM (HOW)     the causal path, step by step            │
│ R3 · THE CONTAINMENT (WHY-ALLOWED)  ← THE LOAD-BEARING PHASE          │
│ R4 · THE META-OBSERVATION    the pattern under the pattern            │
│ R5 · THE CLASS FIX           what prevents the CLASS, not the instance│
└──────────────────────────────────────────────────────────────────────┘
```

### R0 · ESTABLISH THE FACT (measured, never remembered)

**Before any causal claim: what actually happened, with evidence.** This is where most RCAs
silently fail — they reason from a remembered version of events.

- **The observed outcome** — verbatim: the error text, the wrong value, the missing row, the
  user's exact words.
- **The measurement** — the command whose output establishes it.
- **The window** — when it started, when it was noticed, and **the gap between them** (the
  detection lag is itself a containment datum).
- **The blast radius** — what else was touched.
- **What is UNKNOWN** — named, not glossed. An RCA that assumes is a story.

### R1 · THE TRIGGER (WHY)

The proximate action or condition. Answer with **evidence, not plausibility**:

- What was the immediate cause? (a call, a config value, a rotation, a concurrent write)
- **Was it a CHANGE or a PRE-EXISTING condition?** Most incidents are a pre-existing latent
  defect + a change that exposed it. **Naming which one is load-bearing**: a pre-existing
  defect means the change was an innocent trigger and the defect sat in wait; a change means
  the change is the finding.
- Reproduce it if you can. **A trigger you cannot reproduce is a hypothesis** — label it so.

### R2 · THE MECHANISM (HOW)

The causal PATH — each step, in order, with its evidence. Not "the config was wrong" but:

```
  ① the config carried an env-reference
  ② the provider resolved the env-ref BEFORE the auth store
  ③ /connect updated the auth store, which the provider never re-read
  ④ every pre-existing process kept its boot-time value
  ⑤ → the symptom: two sessions in the same directory behaved differently
```

**The mechanism is where the FIX generally lives** (the specific step that can be gated), while
the containment (R3) is where the CLASS fix lives.

**The discipline:** every step carries an artifact — a file:line, a log line, a command output.
A mechanism step with no evidence is a guess in a numbered list.

### R3 · THE CONTAINMENT (WHY-ALLOWED) — THE LOAD-BEARING PHASE

**The question: which gates STOOD BETWEEN this defect's birth and the user — and why did each
one fail to stop it?**

Work the ladder in §4. Each gate gets one of five verdicts:

```
  ✓ FIRED      the gate worked — it caught something (record WHAT it caught;
               if it fired and the defect still escaped, the gate's OUTPUT
               was ignored → that is a different finding)
  ✗ FAILED     the gate existed, was in the path, and did not catch it
               → WHY? (a false negative, a wrong assertion, a stale test,
                 a weakened check, a tolerance widened)
  ∅ ABSENT     no such gate exists  → THE MOST VALUABLE FINDING
  ⊘ BYPASSED   the gate existed but the path went around it
               → WHY was a bypass available, and who used it?
  ? UNKNOWN    cannot be determined from the evidence → name what would
               resolve it
```

**∅ ABSENT is the finding that prevents the class.** ✗ FAILED fixes a gate. ∅ ABSENT builds
one. **An RCA that finds only ✗ and ✓ has not finished — it has just not looked at the gates
that were never built.**

**And then the uncomfortable half:** for every ✗ and ∅, ask **"who would have had to do what,
and when?"** A gate that was absent because nobody owned it is a different finding from a gate
that was absent because it was believed unnecessary.

### R4 · THE META-OBSERVATION (the pattern under the pattern)

**Step back and ask what the individual incident is an INSTANCE of.** The single incident is a
sample; the meta-observation names the distribution.

- **Is this the FIRST occurrence or a RECURRENCE?** A recurrence means a prior RCA stopped at
  R1/R2 — which is a finding about the RCA process itself.
- **What SHAPE is the failure?** (a silent wrong answer, a stale claim, an unverified
  assertion, a bypassed gate, a race, a state desync — see the shape catalog in §6).
- **What did everyone BELIEVE that made this possible?** The belief is usually the real root
  cause: *"tests passing means it works"*, *"the tool reported success so it succeeded"*,
  *"the doc says X so X is true"*.
- **Would a different operator have hit it?** If yes, it is systematic, not personal.

**The meta-observation is what makes the RCA reusable.** R1-R3 explain one event; R4 explains
the family, and the family is what recurs.

### R5 · THE CLASS FIX (what prevents the FAMILY)

Rank the fixes by **what they prevent**, not by effort:

```
  RANK 1  A GATE THAT DID NOT EXIST (∅ → built)        prevents the CLASS forever
  RANK 2  A BYPASS REMOVED (⊘ → closed)                prevents the deliberate route
  RANK 3  A FAILED GATE REPAIRED (✗ → fixed)           prevents the exact scenario
  RANK 4  A TRIGGER AVOIDED (R1 → no longer possible)  prevents this instance
  RANK 5  A DOC / NOTE ADDED                           prevents nothing; records
```

**Rank 5 is the trap.** *"Add a note to the runbook"* feels like a fix and prevents no
recurrence. If the only fix proposed is documentation, **the RCA is incomplete** — say so
explicitly rather than shipping a note.

**Each fix names: what it prevents (the class or the instance), its mechanism, and its
verification** (the command that proves it now catches the original incident — a **replay
test**: re-introduce the trigger and watch the new gate fire).

---

## §3 · THE META-OBSERVATION LAYER — first principles

R4 deserves its own instruments because it is where the reasoning goes deepest.

### THE REFRAME (ask it whenever the RCA feels finished)

```
  "What would have to be true for this NOT to have happened?"
```

Answer it, and each answer is a gate that was absent. **This single question generates the
∅-list**, which is otherwise the hardest part of an RCA to produce — because absent things
leave no evidence.

### THE INVERSION (assume the opposite, see what breaks)

```
  "If the opposite had happened, would anything have NOTICED?"
```

If a silent wrong answer and the right answer are indistinguishable to every observer, then
**the observability is the root cause** — not the logic error. This is the class behind most
escaped bugs: the defect was invisible, not subtle.

### THE FIVE-DEEP LOOP (the deep reasoning loop)

Ask WHY, and after each answer ask **"and why was THAT allowed?"** — the answers change KIND
as you descend, and the kind tells you where you are:

```
  DEPTH 1 — the ACTION       "the config had an env-ref"            ← who did it
  DEPTH 2 — the DEFECT       "env-refs beat the auth store"         ← what is wrong
  DEPTH 3 — the DETECTION    "no probe compared the two stores"     ← why unseen
  DEPTH 4 — the OWNERSHIP    "nobody owned key-path consistency"    ← why unbuilt
  DEPTH 5 — the BELIEF       "the config was assumed authoritative"  ← THE ROOT
```

**DEPTH 5 is the root, and it is always a belief.** Depth 1-2 gives a fix; depth 3-4 gives a
gate; **depth 5 gives the thing to unlearn** — and unlearning it is the only fix that cannot
be re-broken by a future change.

**Stop signal:** you have gone deep enough when the answer is a **belief nobody wrote down**.
That is the bottom, because it is what all the other depths derive from.

### THE COUNTERFACTUAL SWEEP (find the near-misses)

```
  "Where ELSE does this same shape exist?"
```

The incident is one instance; the same shape usually exists in three more places that have not
failed YET. **The counterfactual sweep is what turns one incident into a class audit** — and it
is where an RCA pays for itself, because the un-failed instances are found before they fire.

---

## §4 · THE CONTAINMENT LADDER (the gates to check, every time)

Work DOWN the ladder. The upper rungs are the cheap, common gates; the lower rungs are the
systemic ones an RCA most often skips.

| # | The gate | The question | The ∅-finding if absent |
|---|---|---|---|
| 1 | **THE TYPE / SCHEMA** | would the type checker or a schema reject it? | no schema at the boundary |
| 2 | **THE TEST** | does a test assert this behavior? | no test covers the path |
| 3 | **THE REVIEW** | did a reviewer see the diff that introduced it? | the change was unreviewed |
| 4 | **THE BUILD GATE** | did the build/lint catch it? | the checker is not wired |
| 5 | **THE DEPLOY GATE** | was the deployed artifact verified (sha, version)? | the deploy is unverified — **the stale-deploy class** |
| 6 | **THE RUNTIME CHECK** | does the running system verify its own invariants? | nothing re-checks at runtime |
| 7 | **THE HEALTH PROBE** | would a probe have noticed before a human did? | no observability on this surface |
| 8 | **THE RECONCILE / TICK** | does anything periodically re-measure and diff? | nothing watches for drift |
| 9 | **THE FAILURE MODE** | does it fail LOUD or silent? | it fails silently — **the worst class** |
| 10 | **THE RECOVERY PATH** | is there a detection → repair path, and was IT tested? | recovery is untested |
| 11 | **THE OWNERSHIP** | who is accountable for this surface? | nobody owns it |
| 12 | **THE BELIEF** | what did everyone assume that made 1-11 look sufficient? | the belief is unexamined |

**Rungs 7-9 are the ones that turn a one-off into an incident**: a defect that fails loudly and
immediately is a bug fix; the SAME defect with no probe and a silent failure is an incident.
**The same logic error with different observability has wildly different cost** — which is why
the ladder's lower half matters more than its upper half.

**Rung 12 is the root.** Every other rung's absence is explained by a belief at rung 12.

---

## §5 · THE ENFORCEMENT LAWS

**LAW 1 — THE THREE-QUESTION LAW.**
An RCA answers WHY, HOW, and **WHY-ALLOWED**. An RCA that stops at WHY and HOW is a bug
analysis, not a root-cause analysis — label it as such, never present it as an RCA.

**LAW 2 — THE EVIDENCE LAW.**
Every claim at every phase carries an artifact: a file:line, a log line, a command output, a
verbatim quote. **A mechanism step with no evidence is a hypothesis and must be labelled.**

**LAW 3 — THE CONTAINMENT LAW.**
The containment ladder is worked in full. **A verdict per rung** (FIRED / FAILED / ABSENT /
BYPASSED / UNKNOWN). An unexamined rung is reported as unexamined — never omitted silently.

**LAW 4 — THE ABSENT-GATE LAW.**
**The RCA is not complete until it names at least one gate that DOES NOT EXIST (∅).** A
write-up with only FAILED and FIRED gates has stopped one level too shallow. If genuinely no
absent gate exists, **state that explicitly** and show the ladder — the absence of an ∅ is a
finding, not a default.

**LAW 5 — THE BELIEF LAW.**
The RCA descends to the belief at the bottom (the five-deep loop). **The belief is the root.**
Every fix that does not address the belief can be re-broken by the next change.

**LAW 6 — THE SILENT-CLASS LAW.**
For every failure mode found, classify it **loud or silent.** A silent failure (a wrong answer,
a no-op, a hang, a plausible-nothing) is **CRITICAL regardless of its other severity** — it
defeats every gate downstream of it, because the gates see a success.

**LAW 7 — THE COUNTERFACTUAL LAW.**
The sweep runs: **where else does this same shape exist?** Each additional instance is either
found-and-fixed now or named as an open risk. An RCA that fixes one instance while three
identical ones live on is a third of an RCA.

**LAW 8 — THE NO-DOC-ONLY LAW.**
A documentation-only fix is not a fix. If the ranked fix list's best entry is a note, the RCA
is INCOMPLETE — say so, and name what would make it complete.

**LAW 9 — THE REPLAY LAW.**
Every proposed fix carries its **replay test**: re-introduce the trigger and observe the new
gate fire. **A fix without a replay is a belief about a fix.**

**LAW 10 — THE NO-BLAME LAW.**
The RCA names **mechanisms and gates, never people.** "The agent was careless" is not a
finding; "no gate caught a stale claim" is. Blame ends investigation; mechanism continues it.
**The system allowed it — that is the subject.**

**LAW 11 — THE RECURRENCE LAW.**
If this is the **second** occurrence of the class, the finding includes: **the first RCA
stopped at R1/R2 and did not build a gate.** A recurrence indicts the previous RCA, and saying
so is part of the job.

**LAW 12 — THE NAMED-RESIDUAL LAW.**
The RCA ends with what it could NOT establish: the unknowns, the unreproduced mechanisms, the
ungraded claims. **An RCA without a residual is claiming total understanding of an incident**,
which is almost always false.

---

## §6 · THE FALSIFICATION INSTRUMENTS

```
┌───────────────────────────────────────────────────────────────────────┐
│  INSTRUMENT 1 · THE REPLAY TEST                                       │
│  re-introduce the trigger (in a sandbox) and watch.                   │
│  → the defect reproduces              = the mechanism (R2) is REAL    │
│  → the defect does NOT reproduce      = the mechanism is a HYPOTHESIS │
│                                         → downgrade it, say so        │
│  → after the fix: the new gate fires   = the fix works (LAW 9)        │
└───────────────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────────────┐
│  INSTRUMENT 2 · THE ABSENT-GATE REFRAME                               │
│  "what would have to be true for this NOT to have happened?"           │
│  → every answer is a gate that was missing → the ∅-list (LAW 4)       │
│  → an empty ∅-list on a real incident = the RCA is too shallow        │
└───────────────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────────────┐
│  INSTRUMENT 3 · THE SILENT/Loud PROBE                                 │
│  force each failure mode and observe the OUTPUT, not the intent.      │
│  → a loud, named error     = the defect is contained                  │
│  → a wrong answer / no-op / hang / plausible-nothing = CRITICAL      │
│  (LAW 6 — the silent class defeats every downstream gate)             │
└───────────────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────────────┐
│  INSTRUMENT 4 · THE COUNTERFACTUAL SWEEP                              │
│  grep/read for the SAME SHAPE elsewhere.                              │
│  → each un-failed instance found = a prevented incident (LAW 7)       │
│  → the sweep is the difference between fixing one and fixing the class│
└───────────────────────────────────────────────────────────────────────┘
```

**Instrument 1 is the anti-fabrication check** (a mechanism that does not reproduce is a
story). **Instrument 2 is the anti-shallowness check.** **Instrument 3 is the severity
check.** **Instrument 4 is the value check** — it is where the RCA earns its cost.

---

## §7 · THE ARTIFACT — THE RCA

Written to `reports/{Subject}_RCA_v{N}.md` (series-scoped, bump never overwrite) — the same
`reports/` family as the engineering report.

```
┌─────────────────────────────────────────────────────────────────────┐
│ §0  THE FACT        what happened — verbatim evidence, the window,   │
│                     the detection lag, the blast radius, the unknowns│
│ §1  THE TRIGGER     WHY — the proximate cause, with evidence         │
│ §2  THE MECHANISM   HOW — the causal path, step by step, evidenced   │
│ §3  THE CONTAINMENT the ladder: 12 rungs, a verdict each             │
│                     ★ the ABSENT list (∅) — the load-bearing section │
│ §4  THE META        the pattern: instance or class? the belief       │
│                     (the five-deep descent to DEPTH 5)               │
│ §5  THE SHAPES      loud vs silent per failure mode                  │
│ §6  THE SWEEP       where else this same shape exists                │
│ §7  THE FIXES       ranked 1-5 by what they prevent, each with a      │
│                     replay test                                       │
│ §8  THE RESIDUAL    what could not be established, and what would    │
└─────────────────────────────────────────────────────────────────────┘
```

**The verdict line (the RCA in one block):**

```
RCA: <subject>
  TRIGGER     <the proximate cause, one line>
  MECHANISM   <the path, N steps>
  CONTAINMENT gates checked 12 · fired A · failed B · ABSENT C · bypassed D · unknown E
  THE ABSENT GATE  <the gate that does not exist — the finding>
  THE BELIEF       <depth-5: what everyone assumed>
  CLASS            instance | recurring (prior RCA at <ref>)
  SILENT?          yes | no
  SWEEP            N other instances of the shape found
  FIX              rank 1: <what it prevents>
```

**The `ABSENT` count is the honesty signature.** An RCA with `ABSENT 0` on a real incident did
not look hard enough (Law 4). An RCA with a high count and no ranked fix is a complaint.

---

## §8 · WORKED EXAMPLE — the key-binding incident (a real, complete RCA)

**§0 THE FACT.** Two sessions in the SAME directory behaved differently: one worked, one hit
`GoUsageLimitError`, identical config. Evidence: the per-process key fingerprints differed
(`14eec…` vs `e7e8…`); the worker log named `workspace wrk_…79Y0WJ`; three distinct keys were
found in the store. **Detection lag: days** (the symptom was attributed to quota exhaustion
first — a plausible, wrong answer). Blast radius: every long-lived session on the machine.

**§1 THE TRIGGER — a change, exposing a latent defect.** The global config pinned the provider
to `{env:OPENCODE_GO_API_KEY}`. The `/connect` rotation updated the auth store. **The env-ref
won over the store**, so `/connect` appeared to work while traffic kept the stale shell value.

**§2 THE MECHANISM — five evidenced steps.**
① the config carried an env-reference ② the provider resolved the env-ref BEFORE the auth
store ③ `/connect` wrote only the store ④ every pre-existing process kept its boot-time env
⑤ → same directory, two behaviours. **The fix lives at ②** (remove the env-ref).

**§3 THE CONTAINMENT LADDER — the load-bearing phase.**

| Rung | Verdict | Why |
|---|---|---|
| TYPE | ∅ ABSENT | config values are untyped strings; no schema distinguishes a literal from an env-ref |
| TEST | ∅ ABSENT | no test asserted "the key actually in use is the key in the store" |
| REVIEW | ✗ FAILED | the env-ref was visible in the diff and looked normal |
| BUILD | ∅ ABSENT | nothing checks provider-option shapes |
| DEPLOY | ∅ ABSENT | no post-deploy probe of the effective key |
| RUNTIME | ∅ ABSENT | **nothing compared the two key sources at runtime** |
| HEALTH | ✗ FAILED | 429s were observed and attributed to quota |
| RECONCILE | ∅ ABSENT | no tick compared config vs store |
| FAILURE MODE | ✗ SILENT | a stale key produces a *plausible* quota error — the loudest possible wrong signal |
| RECOVERY | ✗ FAILED | the "fix" (`/connect`) did not change the effective key |
| OWNERSHIP | ∅ ABSENT | nobody owned key-path consistency |
| BELIEF | **the root** | **"the config is authoritative"** |

**∅ ABSENT = 7 of 12.** The upstream tools could not have caught this — they all reason about
one key source, and the defect lived in their DISAGREEMENT.

**§4 THE META — recurring, and the first RCA had stopped shallow.** The five-deep descent:
action (env-ref) → defect (env beats store) → detection (no comparison probe) → ownership
(nobody owned it) → **belief: "the config is authoritative."** That belief is what made rungs
1-11 look sufficient.

**§5 SHAPES.** Silent: a stale credential yields a *quota* error — a wrong-but-plausible signal
that sent the investigation to the wrong subsystem for days (Law 6: CRITICAL).

**§6 THE SWEEP.** The same shape (`two sources of truth, no comparison`) existed for every
other provider — `go-chat`/`go-responses`/`go-messages` were **also** env-based, and were
warned about in the same write-up. The sweep is what turned one incident into a machine-wide
finding.

**§7 THE FIXES, ranked.**
1. **∅ → built:** remove the env-ref (one authoritative path — `/connect`). *Prevents the class.*
2. **∅ → built:** a startup probe asserting the effective key matches the store. *Prevents
   recurrence and gives a loud failure instead of a quota-shaped one.*
3. **✗ → repaired:** treat a quota error as *never* the first hypothesis when a rotation is recent.
4. Trigger avoided: not applicable (the trigger was a legitimate rotation).
5. **Documentation: explicitly rejected** (Law 8 — it prevents nothing).

**§8 THE RESIDUAL.** Running TUIs keep boot-time state until restarted (a behavioral fact, not
fixable in code); the same shape *may* exist in other config namespaces, unenumerated.

**Why this example is the standard:** it found **7 absent gates** — a fix the code could not
express — and its root cause was a **belief**, not a line. The defect was one line; the incident
was twelve gates and an assumption.

---

## §9 · OPEN DECISIONS

| # | The fork | Recommended default |
|---|---|---|
| 1 | **RCA on every incident?** | **No — on every ESCAPED defect** (one that reached a user, a report, or a claim). A defect caught by an existing gate needs only a note; a defect that got through needs the ladder. |
| 2 | **Depth of the belief descent** | **always to DEPTH 5.** Stopping at DEPTH 3-4 yields a gate, not the root — and gates built without addressing the belief get re-broken. |
| 3 | **Who runs it** | **not the author of the defect**, when possible. An author's RCA reliably stops at R1/R2 (the defect is the most interesting thing to them). Independent when the incident is significant. |
| 4 | **The sweep's cost** | **bounded by the shape's grep-ability.** If the shape cannot be searched, name the limitation instead of sweeping blindly. |
| 5 | **Output destination** | `reports/` for a significant incident; the debug log for a routine one. The ladder is worked either way; only the write-up scales. |

---

## §10 · THE SELF-CHECK + RESIDUAL

**Before delivery, verify:**
- All three questions answered (WHY · HOW · **WHY-ALLOWED**)?
- The ladder worked in full, a verdict per rung, no rung silently skipped?
- **At least one ∅ ABSENT named** — or the absence of an ∅ explicitly argued?
- The descent reached DEPTH 5 (a belief), not just a defect?
- Every failure mode classified **loud or silent**?
- The counterfactual sweep run, or its limits named?
- Every fix ranked by what it PREVENTS, each with a replay test?
- **Is the best fix a documentation note?** → then the RCA is INCOMPLETE.
- Mechanisms named, **no people**?
- Residual named?

**RED FLAGS — STOP:**
- The RCA ends with "the bug was X, fixed" → you stopped at ① / ② (**Law 1**).
- Only FAILED and FIRED gates, no ABSENT → too shallow (**Law 4**).
- The root is a line of code rather than a belief → not deep enough (**Law 5**).
- A silent failure mode marked non-critical → **Law 6** violation.
- "The agent should have been more careful" → blame, not mechanism (**Law 10**).
- The same class happened before and no gate was built → **Law 11**: say so.
- The write-up has no residual → claiming total understanding.

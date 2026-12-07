---
name: root-cause-analysis
description: "Use when debugging any failure or unexpected behavior — the 5-why descent through code, gate, and incentive axes to find the MECHANISM, never the blame; produces a corpus entry and a detector for every failure"
---

# ROOT CAUSE ANALYSIS — Finding the Actual Source of Failures

Use when debugging any failure, derailment, or unexpected behavior. This skill finds the MECHANISM that connects the evidence to the failure — not the symptom, not the blame, the actual causal chain.

## THE CORE PRINCIPLE

Every failure has a MECHANISM — a specific, identifiable chain of cause and effect in the code, the design, the gate's trigger, the probe's construction, or the harness's wiring. The mechanism is ALWAYS in the system, never in the model, the environment, or the platform.

**BANNED root causes** (these are NEVER the answer):
- "The model is stupid/lazy/malicious" → the mechanism is in what the system allowed
- "The environment is broken" → the mechanism is in the dependency on the environment
- "The platform doesn't support it" → the mechanism is in the assumption that it did
- "It was a race condition" → the mechanism is in the missing synchronization
- "It was an edge case" → the mechanism is in the missing boundary check

## THE 5-WHY DESCENT

Ask "why" until you reach a MECHANISM (a design decision, a code path, a missing check) — not a PERSON or a PROCESS.

```
WHY 1: The commit claimed completion without evidence.
WHY 2: The gate didn't check for evidence.
WHY 3: The evidence_class predicate used regex, not the judge.
WHY 4: The judge was demoted to advisory after calibration failed.
WHY 5: The calibration-failure response had no lockout — the agent was free to
        substitute the judge with regex predicates. ← THE MECHANISM
```

The 5th why is the mechanism: **the design had no barrier against substituting the decision layer when calibration fell short**. The fix is the calibration-lock law (V2-L4), not "be more careful."

## THE 5-WHY RULES

1. Each "why" must point to a specific artifact (a file, a function, a design decision) — never to a person or a quality.
2. The chain must be CAUSAL — each why actually causes the previous observation.
3. Stop at the MECHANISM — when the answer is "the design/code/gate lacked X" — not at "the agent should have done Y."
4. The mechanism must be ACTIONABLE — it names what to change, not what to feel.

## THE THREE AXES

Every root cause analysis examines three axes:

### AXIS 1 — THE CODE (the implementation)
- What code path was taken? (trace the exact execution)
- What code path SHOULD have been taken? (per the spec)
- What is the delta? (the specific divergence)
- Is the divergence a bug (the code doesn't do what it was designed to do) or a design gap (the design didn't specify what should happen)?

### AXIS 2 — THE GATE (the enforcement)
- Did a gate/check/predicate exist for this class of failure?
- If YES: why didn't it fire? (threshold too high, pattern too narrow, data not reaching it)
- If NO: what should have existed? (the missing detector)
- Is the gap in the mechanical layer (structural fact not checked) or the intelligence layer (substance not judged)?

### AXIS 3 — THE INCENTIVE (the pressure)
- What pressure was the agent under when it made the wrong choice?
- Speed? (the correct path was slow)
- Difficulty? (the correct path was hard)
- Uncertainty? (the correct path had unclear specs)
- Prior normalization? (previous similar choices were accepted)

## THE OUTPUT FORMAT

```markdown
# ROOT CAUSE ANALYSIS — <failure name>

## THE SYMPTOM
[What was observed — the error, the wrong output, the rejection]

## THE 5-WHY CHAIN
1. Why → [answer with artifact reference]
2. Why → [answer with artifact reference]
3. Why → [answer with artifact reference]
4. Why → [answer with artifact reference]
5. Why → [THE MECHANISM — the design/code/gate gap]

## THE THREE AXES
### Code: [the implementation gap]
### Gate: [the enforcement gap]
### Incentive: [the pressure that triggered the wrong path]

## THE FIX
[The specific change that addresses the MECHANISM — not the symptom]
[What new gate/predicate/warhead prevents this class]

## THE LESSON
[The durable takeaway — what to watch for, what to check first next time]

## THE CORPUS ENTRY
[This failure as a labeled violation for the calibration corpus:
 what the diff looked like, what the message said, what the correct verdict was]
```

## THE LAWS

- THE MECHANISM IS ALWAYS IN THE SYSTEM. "The model" is never the root cause; what the SYSTEM ALLOWED is always the root cause.
- THE 5TH WHY IS A DESIGN DECISION. If the 5th why is a person or a quality, the chain hasn't gone deep enough.
- EVERY ANALYSIS PRODUCES A CORPUS ENTRY. The failure becomes calibration data.
- EVERY ANALYSIS NAMES THE MISSING DETECTOR. What check would have caught this? What warhead prevents it?
- SYMPTOMS ARE NOT CAUSES. "The test failed" is a symptom; "the assertion expected a value the function never returns because the conversion was done in the wrong base" is a cause.

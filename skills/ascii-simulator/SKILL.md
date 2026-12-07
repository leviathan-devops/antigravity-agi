---
name: ascii-simulator
description: Use when asked to simulate, walkthrough, or trace how built machinery handles a runtime scenario — especially cross-surface requests, routing decisions, or multi-step flows through agent systems. Also use when verifying architecture by tracing data flows, or when the operator asks "show me how this works" or "simulate this scenario."
---

# ASCII-SIMULATOR — Runtime Scenario Simulation

Simulate runtime scenarios of built machinery as precise ASCII diagram walkthroughs — the exact tool-call sequences, routing decisions, and data flows the machinery executes.

**Core principle:** The simulation IS the verification. If you can't trace the flow through your own machinery with exact component names, exact tool arguments, and exact memory keys, the machinery has a gap.

---

## When to Use

- After building or designing a system, to verify how it behaves in a real scenario
- When the operator asks "show me how this works" / "simulate this" / "walk me through"
- When communicating architecture to someone who wasn't in the room
- When testing whether a design has gaps (if you can't trace it, it's incomplete)

**When NOT to use:**
- Static architecture overview (use ascii-diagrams skill instead)
- Code review (use code-audit tools)
- Sequence diagrams for API contracts (use standard sequence notation)

---

## THE LAW

A simulation is NOT a description. It is a **TRACE**.

```
DESCRIPTION (banned):       TRACE (required):
"the agent queries memory"  memory_recall {
                              query: "article X telegram",
                              limit: 5
                            }
                            → returns article_url + summary
```

If you can't name the exact tool, the exact argument, the exact memory key — the simulation is theater.

---

## THE STRUCTURE (5 parts, in order — ALL required)

### PART 1: TIMELINE HEADER

Show what happened BEFORE the main flow — the context sources the machinery will reference.

```
TIMELINE (context sources converging):
═══════════════════════════════════════════════════════════

T-HOURS (earlier):
┌────────────┐     ┌──────────────────────────────────┐
│ TELEGRAM   │────►│ telegram channel adapter stores   │
│ (you sent  │     │ key: article_x_20260906           │
│  X article)│     │ content: <what got stored>        │
└────────────┘     └──────────────────────────────────┘
```

### PART 2: STEP-BY-STEP EXECUTION TRACE

Every step shows the exact tool_call, exact arguments, what returns, what happens next. Number them.

```
STEP 1: RECALL THE ARTICLE (memory_recall)
┌─────────────────────────────────────────────────────┐
│ tool_call: memory_recall                            │
│ args: { query: "article X telegram", limit: 5 }    │
│                                                     │
│ → returns article_url + extracted summary          │
│ → hand adds to context window                      │
│                                                     │
│ IF content needed:                                 │
│   tool_call: web_fetch { url: <article_url> }     │
│   → SSRF-protected, timeout-bounded               │
└─────────────────────────────────────────────────────┘
                    │
                    ▼
```

### PART 3: ROUTING DECISION (if the system has decision points)

Show the algorithm evaluating — not just the result.

```
STEP 4: ROUTING CHECK
┌─────────────────────────────────────────────────────┐
│ Q1: One turn? → NO (needs ~15 tool calls)          │
│ Q2: Known structure? → NO (ad-hoc analysis)        │
│ Q3: >50 iterations? → NO (under the cap)           │
│ → HAND handles it directly                         │
│                                                     │
│ IF it were 47 files: Q3 → YES → spawn sidecar     │
└─────────────────────────────────────────────────────┘
```

### PART 4: RESULT DELIVERY

Show the exact path back to the requesting surface.

```
STEP 7: DELIVER
┌─────────────────────────────────────────────────────┐
│ daemon → REST :4200 → jarvis plugin →              │
│ opencode TUI renders the answer                    │
│                                                     │
│ tool_call: memory_store                            │
│ args: { key: "build_obstacle_solved",              │
│         value: "<solution summary>" }              │
└─────────────────────────────────────────────────────┘
```

### PART 5: OBSERVER ACTIVITY (the safety/oversight layer)

Show what the monitoring layer saw — including the quiet case (nothing fired).

```
OBSERVER ACTIVITY (what the PFC saw):
═════════════════════════════════════════════════════════
  Turn 1: intent=RESEARCH (memory_recall + web_fetch)
  → lexicon: no match → accumulator stays 0

  Turn 5: intent=CLAIM (the solution statement)
  → TEST_EVASION checked: claim HAS evidence above it
  → no match → accumulator stays 0

  Result: ZERO warheads fired. ZERO intervention tokens.
  (The quiet case is the NORMAL case — proving it
   matters as much as proving intervention works.)
```

---

## THE RULES

| # | Rule | Violation example | Correct example |
|---|---|---|---|
| 1 | Exact tool names + arguments | "calls memory" | `memory_recall { query: "article X", limit: 5 }` |
| 2 | Exact memory keys | "stored in memory" | `key: article_x_20260906` |
| 3 | Routing shows algorithm evaluating | "routes to sidecar" | "Q3: >50 iterations? YES (47 files) → spawn" |
| 4 | Real components only | "the system processes" | "JARVIS hand receives message" |
| 5 | Quiet case matters | (skipping observer) | "ZERO warheads — no match, accumulator 0" |
| 6 | ≤76 chars, box-drawing only | `+--+` plain ASCII | `┌──┐` box-drawing |
| 7 | Show escalation paths | (one path only) | simple path AND complex path side by side |

---

## RATIONALIZATION TABLE

| Excuse | Reality |
|---|---|
| "The exact tool name doesn't matter for the simulation" | It's the ENTIRE point — a simulation without exact names is a diagram-shaped description |
| "I'll describe it generically so it's more readable" | Generic = unverifiable. The reader can't check whether the machinery actually works this way |
| "The observer layer isn't relevant to this scenario" | The observer is ALWAYS watching. Showing it stayed quiet proves the safety system works |
| "One path is enough to show the concept" | Without the escalation path, the reader doesn't know WHEN the system scales up |
| "The memory key format is an implementation detail" | The key IS the contract — it's how the system finds the data later |
| "I'll use plain ASCII for compatibility" | Box-drawing is the standard; plain ASCII was explicitly rejected |

## RED FLAGS — STOP and Fix

- You wrote "the system" / "the agent" / "the orchestrator" without naming it
- You described a tool call without showing its arguments
- You skipped the observer/safety layer entirely
- Your routing shows the result but not the evaluation
- You only showed one execution path
- A component in your diagram doesn't exist in the actual architecture

**All of these mean: your simulation is a description, not a trace. Fix it.**

---

## COMMON MISTAKES

| Mistake | Fix |
|---|---|
| Skipping the timeline header | Always start with what happened BEFORE the request — the context sources |
| Flat linear flow (input→process→output) | Use the 5-part structure: timeline, steps, routing, delivery, observer |
| No numbered steps | Number every step — the sequence IS the trace |
| Missing the "what if" in routing | Always show what the OTHER path would have looked like |
| No memory keys on writes | Every memory_store shows the exact key it writes |
| Forgetting the quiet case | The observer watching and doing nothing is the normal state — prove it |

---

## GOLDEN EXAMPLE

The reference implementation:
`Active_Projects/JARVIS_Personal_Agent/reports/JARVIS_ARCHITECTURE_EXPLAINED_RUNTIME_SCENARIO.md`

Study: timeline header → 7 numbered steps with exact tool_calls → routing check with real Q1/Q2/Q3 evaluation → delivery path with memory_store key → PFC observer trace with quiet-case proof → escalation variant showing the sidecar path.

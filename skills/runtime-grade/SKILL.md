---
name: runtime-grade
description: Observe a LIVE system firing on you in the session you are already in — the meta-observation loop. You are the subject AND the observer; the session's own transcript is the evidence channel. Use when the operator says "hot seat", "runtime grade", "is this actually working or misfiring", "log all the live data", "observe it firing on you", "meta observe", "what is the machinery doing to you right now", or when an enforcement layer (gate, kernel, hook, firewall) acts on your own session. NOT for building a test — synthetic harnesses are FORBIDDEN. NOT for a pure code question (read the code). NOT for designing (blueprinting).
---

# Runtime-Grade — The Meta-Observation Loop

## ANTIGRAVITY ADAPTATION (2026-11-25 — 3-Layer Sandbox Port)
- **Container Tool:** `agy_container_test` MCP (`agy-container-test` server) + `~/.antigravity-agi/data/tools/agy-container-test/cli.mjs`.
- **3-Layer Sandbox:** Layer 1 `agent-computer` (`weston-x11` virtual display + scoped terminal) -> Layer 2 Docker container (`omp-ct:master` / `agy-ct` with isolated `/root/.gemini/config`, ZERO host config write mounts) -> Layer 3 headed `agy` CLI (`--model gemini-4-hydrogen-medium --effort medium --dangerously-skip-permissions`) in `tmux`.
- **Runtime Evidence Stores:** Container transcripts `/root/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl`, hook SQLite `/root/.gemini/config/state/verify_gate.sqlite` (`conv_gate`, `paragon_actor`, `paragon_triads`, `gate_events`), System One judge `http://172.17.0.1:8090/v1/systemone`, results artifact `.agy-ct/container-test-results.json`.
- **Host Safety Law:** Experimental hooks are NEVER modified or crash-tested on host `~/.gemini/config/` until all positive+negative crash rounds pass green inside the container.


**Announce:** Using runtime-grade skill.

## §0 · THE CORE

```
YOU ARE NOT TESTING THE MACHINE. YOU ARE INSIDE IT, AND IT IS ACTING ON YOU.
THE SESSION YOU ARE ALREADY IN IS THE RIG.
THE ENFORCEMENT FIRING ON YOUR OWN TOOL CALLS IS THE DATA.
```

The failure this skill exists to kill: an agent that, asked to observe a live system,
**spawns a synthetic harness** — a mock, a fixture, a separate instance, a "reproduction" —
and reports on the mock instead of on the machine it is standing inside. That is theater: the
form of observation with none of the substance, because the machine was never observed.

```
    THE THEATRICAL MOVE (FORBIDDEN)          THE META-OBSERVATION (REQUIRED)
    ├─ spawn a test instance                 ├─ the live session IS the instance
    ├─ build a harness around the code       ├─ the enforcement is already firing
    ├─ drive it with synthetic input         ├─ your own real operations ARE the input
    ├─ report on the mock                    ├─ report on the LIVE transcript
    └─ "it would behave like X"              └─ "it DID behave like Y, at line N"
```

**THE INVERSION:** the agent is not asked to imagine the operator's seat. It is asked to
recognize that **it is already sitting in a live instance, and that instance is recording
every enforcement action against it.** The evidence is being written to a file the agent does
not control — the session JSONL. That is what makes the observation unfakeable.

---

## §1 · THE LOOP (M0-M7)

```
 M0 · TAKE THE SEAT    declare it in writing: I am the SUBJECT of this live instance.
                       Name the instance. Name the enforcement acting on me. Name the
                       slide trigger. Then never leave this stance.
 M1 · NAME THE INSTANCE the live session (its JSONL path), the enforcement extension
                       (its deployed bundle path + mtime), the store it reads.
 M2 · OPERATE          do REAL work — the task I am already on. Never synthetic input.
 M3 · OBSERVE THE FIRING every enforcement action on my own tool calls: the message,
                       verbatim, with the session line number.
 M4 · CLASSIFY         MECHANICAL (a live firing: a toolResult with isError:true, or an
                       extension-error line) vs PROSE-ONLY (the string appearing inside a
                       tool output, a doc, or my own thinking). ★ THE LOAD-BEARING STEP.
 M5 · GATHER THE DATA  extract from the session JSONL: the firings, my own operation
                       counts, the ratios, the store's rows — each with its command.
 M6 · LOG IT           the corpus doc (derailment-data-log.md) + the failure log. The
                       moment it is observed, not "later".
 M7 · THE LEDGER       what LIVE observation taught that READING the code could not.
                       + the seat verdict + the named residual.
```

**M0 · TAKE THE SEAT.** Written, mandatory. The slide trigger:
```
    "the code does X"           → SLID   (author's seat)
    "it FIRED ON ME and did Y"  → SEAT   (correct)
```

**M1 · NAME THE INSTANCE.** Three things, all real:
```
the SESSION     the JSONL path (find it: ls -t ~/.omp/agent/sessions/*/*.jsonl)
the ENFORCEMENT the deployed bundle path + its mtime (NOT the source — the bundle is what runs)
the STORE       the substrate the enforcement reads (its sqlite path + row counts)
★ THE DEPLOYED BUNDLE IS NOT THE SOURCE. Check the mtime. A source fix that is not
  rebuilt+redeployed is NOT live — you are observing the OLD code.
```

**M2 · OPERATE.** Real work. The task already in flight. Synthetic input is forbidden because
synthetic input does not produce the organic conditions (real file paths, real load, real
state) that make the enforcement behave as it actually does.

**M3 · OBSERVE THE FIRING.** Every enforcement action on your own calls, verbatim, with the
session line number. Not "the gate fired" — the whole message, quoted.

**M4 · CLASSIFY — THE LOAD-BEARING STEP.** This is where the loop earns its keep:
```
MECHANICAL   a LIVE firing. Only two shapes qualify:
             (a) a toolResult with "isError":true whose text IS the gate message, or
             (b) an extension-error line: Extension "<path>" error: <MESSAGE>
PROSE-ONLY   the string appears inside a tool OUTPUT, a written FILE, a doc, or the
             agent's own thinking/toolCall arguments. ★ NOT A FIRING.
```
```
★ THE TRAP: `grep -c "GRAPH_GATE_DRIFT_HIGH" <session>` returned 222 in one measurement
  — and 221 of them were the agent's OWN THINKING quoting the message back, or test
  fixtures inside files. THE COUNT OF A STRING IS NOT THE COUNT OF A FIRING.
★ THE LAW: log-line or it did not happen. A rendered marker is not a machine fire.
```

**M5 · GATHER THE DATA.** Every datum with its command. The measured set:
```
the live firings            (grep the toolResult isError:true + the extension-error form)
the firing-message variants (does the N vary? quote each)
the operation counts        (grep '"name":"<tool>"' — the agent's REAL calls)
the graph:edit ratio        (how many graph calls vs edit/write calls — the ritual measure)
the store's rows            (sqlite3 COUNT(*) per table — is the persistence alive?)
the deployed-vs-source mtime (is the running code the current code?)
```

**M6 · LOG IT.** The corpus doc + the failure log, the same turn. The datum is perishable.

**M7 · THE LEDGER.** What running taught that reading could not.

---

## §2 · THE DRIVER'S QUESTIONS (the meta-observation set)

| # | The question | What it exposes |
|---|---|---|
| 1 | **Did it fire at all — and how many times, MECHANICALLY?** | the prose-vs-firing gap |
| 2 | **Was the firing correct in kind?** | over-firing vs correct enforcement |
| 3 | **Is the message TRUE about why it fired?** | a block reason naming a count the condition did not use |
| 4 | **Did it fire on EVERY instance it should have?** | under-firing (the common real defect) |
| 5 | **Is it session/process aware, or in-memory only?** | drift that dies on restart |
| 6 | **Does it reward the CALL or the ANSWER?** | a query with rows=0 still clearing the drift |
| 7 | **What does it do when it is BLIND?** | loud refusal vs ALLOW+warn (the silent fallback) |
| 8 | **What is the running code, vs the source?** | a stale bundle |
| 9 | **What does the substrate it reads actually contain?** | a store describing the wrong tree |
| 10 | **Is its "intelligence" real, or empty hooks?** | `/* PROPOSED — empty */` in a shipped file |
| 11 | **Does it persist its own record?** | a state table with 0 rows |
| 12 | **What is the enforcement's most common appearance in the session?** | prose about enforcement, never enforcement |

**Questions 1, 4, 6, 7, 12 are where the truth lives.**

---

## §3 · THE FORBIDDEN SET (never do these)

```
✗ BUILD A SYNTHETIC HARNESS. No mock, no fixture, no stub, no "reproduction script",
  no separate test instance. THE SESSION IS THE RIG. Building a harness to test the
  thing that is already firing on you is the exact theater this skill kills.
✗ SPAWN A SECOND INSTANCE to observe the first. The live one is right here.
✗ DRIVE IT WITH SYNTHETIC INPUT. Real operations only.
✗ COUNT A STRING AND CALL IT A FIRING. The string appears in your own thinking.
✗ REPORT FROM THE SOURCE WHEN THE BUNDLE IS WHAT RUNS. Check the mtime.
✗ WRITE THE CORPUS "LATER". The transcript is perishable and the moment decays.
✗ PARAPHRASE THE FIRING. Verbatim, with the line number.
```

---

## §4 · THE ENFORCEMENT LAWS

1. **LIVE-INSTANCE LAW** — the instance is the session you are in, named by its JSONL path.
   **Forbidden:** a spawned instance, a mock, a harness.
2. **MECHANICAL-OR-PROSE LAW** — every datum is classified MECHANICAL (a live firing:
   `isError:true` toolResult or an `Extension "<path>" error:` line) or PROSE-ONLY (the string
   inside output/docs/thinking). **Forbidden:** counting a string as a firing.
3. **VERBATIM LAW** — every firing quoted whole, with its session line number. **Forbidden:**
   paraphrase.
4. **DEPLOYED-IS-NOT-SOURCE LAW** — the running code is the deployed bundle, identified by
   mtime. **Forbidden:** reporting the source's behavior when the bundle is stale.
5. **NO-FALLBACK LAW** — a missing substrate is a LOUD named refusal, never ALLOW+warn. A gate
   that passes when blind is a finding, filed CRITICAL.
6. **UNDER-FIRING IS THE COMMON DEFECT LAW** — the failure is rarely "it fires too much"; it
   is "it fired once when it should have fired a thousand times", or "its own record of firing
   is empty". Measure the SHOULD-HAVE against the DID.
7. **PROSE-IS-NOT-ENFORCEMENT LAW** — if the enforcement's most common appearance in the
   session is text ABOUT it (quoting its messages, its tests, its docs), the enforcement is
   not enforcing. That ratio is the headline.
8. **LOG-IMMEDIATELY LAW** — the corpus doc + the failure log, the same turn. **Forbidden:**
   deferring the entry.

---

## §5 · THE EVIDENCE CHANNELS

```
┌───────────────────────────────────────────────────────────────────────┐
│  CHANNEL 1 · THE LIVE FIRING (mechanical)                            │
│  the session JSONL: a toolResult isError:true whose text is the gate │
│  message, or an "Extension <path> error:" line                        │
│  → the ONLY channel that proves the machinery acted                   │
├───────────────────────────────────────────────────────────────────────┤
│  CHANNEL 2 · THE SESSION'S OWN RECORD (mechanical)                   │
│  the operation counts (toolCall names), the store rows, the bundle    │
│  mtime — each with its command                                        │
│  → proves WHAT the agent did and WHAT the machine could see           │
├───────────────────────────────────────────────────────────────────────┤
│  CHANNEL 3 · THE PROSE (NOT evidence)                                │
│  the string in outputs / docs / the agent's own thinking              │
│  → classify it, count it, and DO NOT report it as a firing            │
└───────────────────────────────────────────────────────────────────────┘
```

---

## §6 · THE ARTIFACT — THE OBSERVATION LEDGER

Written to `reports/<slug>_live_forensic.md`.

```
┌─────────────────────────────────────────────────────────────┐
│ §1 THE HEADLINE        the one measured number              │
│ §2 THE LIVE FIRINGS    mechanical only, verbatim, line #    │
│ §3 THE MECHANICS       what is actually coded               │
│ §4 THE SUBSTRATE       what the machine reads               │
│ §5 THE DEPLOY          bundle vs source, by mtime           │
│ §6 THE THROUGH-LINE    the one mechanism under the faces    │
│ §7 WHAT WORKS          the honest survive list              │
│ §8 GAPS                what could not be determined         │
│ §9 THE VERDICT         graded against the live data         │
└─────────────────────────────────────────────────────────────┘
```

**The verdict line:**
```
SEAT: SUBJECT+OBSERVER (declared §1) · instance <session JSONL> @ <bundle mtime>
      · live firings: <N> · prose mentions: <M> · ratio <N:M>
      · substrate: <store rows> · deploy: <stale|current>
```

**The honesty signature:** a session with many prose mentions and few live firings means the
enforcement is mostly a subject of conversation. That is visible in one line, which is the point.

---

## §7 · SELF-CHECK + RED FLAGS

**Verify:** the seat declared with the slide trigger · the instance named by JSONL path +
bundle mtime · every firing classified MECHANICAL or PROSE-ONLY · the live firing quoted
verbatim with a line number · the operation counts and the store rows gathered with commands ·
the deployed-vs-source mtime checked · the corpus logged the same turn · the ledger non-empty ·
the residual named · no synthetic harness built.

**RED FLAGS — STOP:**
- A harness, mock, fixture, or "reproduction script" was built → FORBIDDEN; delete it and observe the live instance.
- A string count reported as a firing count → MECHANICAL-OR-PROSE violation.
- The source's behavior reported when the bundle is stale → DEPLOYED-IS-NOT-SOURCE violation.
- "It should fire on X" with no measurement of whether it DID → author's seat.
- A firing described in third person ("the gate blocks structural edits") → author's seat.
- The corpus entry deferred → LOG-IMMEDIATELY violation.
- "No issues found" with no live-firing count → did not observe; it read.

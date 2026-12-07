---
name: runtime-proof-classification
description: "Classify every mechanism of a built system as RUNTIME-PROVEN / EXERCISED-EMPTY / TEST-PROVEN-ONLY by counting live rows and reading the running process, so \"what actually works in runtime\" is answered per-mechanism instead of per-claim. Use when the operator asks what is legitimately validated/confirmed working, when a report would otherwise blend green tests with live behavior, or before any \"the system does X in production\" statement."
---

# Runtime-Proof Classification

## ANTIGRAVITY ADAPTATION (2026-11-25 — 3-Layer Sandbox Port)
- **Container Tool:** `agy_container_test` MCP (`agy-container-test` server) + `~/.antigravity-agi/data/tools/agy-container-test/cli.mjs`.
- **3-Layer Sandbox:** Layer 1 `agent-computer` (`weston-x11` virtual display + scoped terminal) -> Layer 2 Docker container (`omp-ct:master` / `agy-ct` with isolated `/root/.gemini/config`, ZERO host config write mounts) -> Layer 3 headed `agy` CLI (`--model gemini-4-hydrogen-medium --effort medium --dangerously-skip-permissions`) in `tmux`.
- **Runtime Evidence Stores:** Container transcripts `/root/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl`, hook SQLite `/root/.gemini/config/state/verify_gate.sqlite` (`conv_gate`, `paragon_actor`, `paragon_triads`, `gate_events`), System One judge `http://172.17.0.1:8090/v1/systemone`, results artifact `.agy-ct/container-test-results.json`.
- **Host Safety Law:** Experimental hooks are NEVER modified or crash-tested on host `~/.gemini/config/` until all positive+negative crash rounds pass green inside the container.


Answer "what is 100% legitimately working in runtime?" with a per-mechanism ledger, not a vibe
and not a test count. A green suite plus a running loop is NOT proof that a decision path works.

## When to use

- Operator asks what is validated / confirmed / "legit" / actually working.
- A report is about to blend "tests pass" with "the system does X".
- Before any claim of the form "the machinery does X in production".
- Complements (does not replace) `liveness-gate` (binary: does it run at all) and
  `library-vs-runtime-gap-audit` (library vs system). This skill classifies EACH mechanism.

## The three classes

| class | definition | the evidence that earns it |
|---|---|---|
| **RUNTIME-PROVEN** | observed executing against the real daemon/store, with output pasted this turn | a command + its real output (a live count, a status snapshot, a verdict) |
| **EXERCISED-EMPTY** | the code runs (every tick / every call) but its data path has never carried a row, so the DECISION it makes has never been made | `SELECT COUNT(*)` = **0** on the table that feeds it |
| **TEST-PROVEN ONLY** | a green battery pins it; production has never called it | the test name + the green run; and the 0-row count showing production never fed it |

## Procedure (all steps THIS turn)

1. **Enumerate the mechanisms**, one row each — not modules, mechanisms: the projection, the loop,
   the cursor, the planner, the gate, the executor, the verifier, the attributor, the CLI.
2. **Count the live rows** feeding each one. Open the real store read-only and count per table.
   A zero is the finding, not a footnote.
3. **Read the running process**, never a status row: for daemons/agents, check the process and its
   output artifact. A bookkeeping row can stay `running` forever (see `ao-review-rail-verdicts`).
4. **Look for the empty-input smoking gun**: a derived hash/signature over an empty set is a
   fingerprint of never-exercised. `planHash == sha256("")` (`e3b0c44298fc1c14`) means the planner
   ran on ZERO nodes; `dupes=0, gaps=0, processed=500` over inputs containing neither proves nothing.
5. **Assign exactly one class per mechanism** and name the evidence inline. No blending, no
   "basically working", no rounding a test-proven path up to runtime-proven.
6. **State the boundary in one line**: which mechanisms are runtime-proven, and which are built
   and validated but never exercised.

## Anti-patterns

| anti-pattern | reality |
|---|---|
| "the factory plans merges" (tests green, table empty) | EXERCISED-EMPTY; say so in those words |
| citing a green suite as runtime proof | a test proves the shape you wrote; it does not prove the path carries data |
| reading a status column as liveness | poll the process + its artifact |
| sweeping 0-row tables out of the report | the zeros ARE the answer |
| labelling everything green | one class per mechanism, with its count |

## Reusable one-liner for the report

> The machinery that is runtime-proven is <X, Y, Z>. The <A, B> paths are built, tested and green —
> but <table>=0, so they have never made a production decision. That is the boundary between
> "built and validated" and "confirmed working in runtime".

## Verified instance (2026-09-21, jarvis-upper)

`pr_node=9` (railway RUNTIME-PROVEN) + `rail_seq=('ao-events',336)` (rail RUNTIME-PROVEN) +
`verify()` returning both polarities live (RUNTIME-PROVEN) — while `pr_edge=0, gate_pass=0,
bug_record=0, kick=0` made the merge-order and bug-attribution mechanisms EXERCISED-EMPTY,
not "working in production".

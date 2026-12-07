---
name: show-me
description: Show the operator how something works or what to build as a full report-style plan with ASCII machinery. Use when the user says "show me", "walk me through", "detailed explanation", "plan", "blueprint", "simulate this", "how does this work", or wants a system explained with diagrams instead of prose.
---

# Show-Me — Report-Style Plans With Full ASCII Machinery

One skill that fuses six ingredients into a single observable artifact:
report structure (engineering-report), first-principles planning
(trident-deep-planning), topology/state/sequence diagrams (ascii-diagrams),
call/component/file trees (ascii-graph), pseudocode + diff-shape
(ascii-visualize), and runtime traces (ascii-simulator).

## Step 0: Load the ingredients first (mandatory)

Before writing a single line of output, load through the skill tool every
ingredient your mode needs (paths are exact — never work from memory of them):

- ALWAYS: `ascii-diagrams`, `ascii-graph`, `ascii-visualize`, `ascii-simulator`
  at `~/.gemini/config/skills/<name>/SKILL.md` (forked from OMP `.mimocode/skills/`).
- Mode 1: also `engineering-report` at `~/.gemini/config/skills/engineering-report/SKILL.md`.
- Modes 2 and 3: also `trident-deep-planning`.
- Whenever the subject was tested in a container or live TUI: ALSO load
  `container-tui-session-log` at `~/.agents/skills/container-tui-session-log/SKILL.md`
  and pull verbatim TUI pane captures + container SQLite rows + produced file bytes.

If a skill fails to load, say which one and stop — a show-me built from
remembered rules is a forgery of the box law.

## Step 1: Route the request to one internal mode (never announced)

Pick exactly ONE mode and use it — do NOT print its name, do NOT open
with a label line, do NOT narrate the routing. The mode shapes the output;
it is never part of the output. (Prior versions printed `MODE: X` — removed
2026-09-12 per operator feedback: the label is noise.) The routing test:

- EXPLAIN — the thing EXISTS. "Show me how X works", "walk me through
  the auth flow", "detailed explanation of the scheduler". Evidence comes
  from reading the code as it is.
- PLAN — the thing DOES NOT EXIST yet and needs building. "Plan the
  rewrite", "show me how we'd add caching". Evidence comes from the
  requirements + the codebase it will land in.
- BLUEPRINT — the thing needs DESIGNED before anyone commits. "Blueprint
  the new daemon", "design the plugin API". Evidence comes from
  constraints + the interfaces it must satisfy.

If the request mixes types ("explain the current cache, then plan the
replacement"), run EXPLAIN first, then PLAN, as two labeled blocks.

## Step 2: Gather first-hand evidence (no output before this)

- EXPLAIN: read the actual files. Every component you diagram was opened
  this turn. Record file:line for every node before drawing.
- PLAN / BLUEPRINT: read the requirements (verbatim quotes) and the
  landing-zone files (entry points, contracts the new code must satisfy).
- Run the measuring commands (line counts, entry-point greps, test
  inventory) and paste the outputs — numbers in the artifact come from
  these runs, never from estimation.

## Step 3: Emit the artifact

### MODE 1 — EXPLAIN (an existing thing)

1. One-paragraph summary (what it IS, what it DOES, what it PRODUCES).
2. Lifecycle or architecture diagram (ascii-diagrams): the whole thing
   on one page, entry to terminal.
3. Per-module breakdown: one diagram + interfaces + data flow +
   failure modes + file:line anchors each.
4. Trees where edges matter (ascii-graph): call chains for hot paths,
   component fan-out for UI, file tree for new subsystems.
5. Runtime trace (ascii-simulator, all 5 parts): timeline header,
   numbered steps with exact tool calls + args, routing decision with
   the evaluation shown, delivery path, observer/quiet-case proof.
6. The numbers: measured metrics with their commands.
7. Open gaps: what you could not verify, stated plainly.

### MODE 2 — PLAN (a thing to build)

A DPL1-lite — the trident-deep-planning contract compressed, never
hollowed: problem statement (verbatim requirements), core insight
(first-principles thesis), scope (real items, ≤20), success criteria
(every one command/ledger/eyes-verifiable), container test angles
(≥3, each with tool-result-bound pass + fail tokens), then:

1. Master ASCII graph (ascii-diagrams): entry → every stage →
   terminal, every box naming its plan section.
2. Mechanism pseudocode (ascii-visualize): one boxed block per
   nontrivial algorithm, inputs top, outputs bottom.
3. Call/component trees (ascii-graph) for the parts with real edges.
4. Open decisions: each fork with evidence + recommended default.

Do NOT stretch into L2/L3 (detailed workflow, context library) — that
belongs to the trident-deep-planning tool. Say where the handoff is.

### MODE 3 — BLUEPRINT (a thing to design)

1. Architecture diagrams (ascii-diagrams): master view + core
   mechanism + overlays, every box a contract the implementation
   must honor.
2. Component/file trees (ascii-graph): the shape of the new code.
3. Mechanism pseudocode (ascii-visualize): control shape, no braces.
4. Interfaces table: exports, types, contracts, calibration constants
   (named, never magic).
5. Failure modes per component + open decisions with defaults.

## Step 4: Choose visuals from the matrix (no freehand)

| Content | Skill | Format |
|---|---|---|
| Topology, pipeline, state machine, sequence, data flow | ascii-diagrams | Boxes / swimlanes / transition table |
| Caller→callee chains, UI hierarchy, directory shape | ascii-graph | Call / component / file tree |
| Control flow to scan fast | ascii-visualize | Boxed pseudocode |
| What changes vs current code | ascii-visualize | Diff-shape, whole block where order matters |
| How the machinery behaves at runtime | ascii-simulator | 5-part trace, exact tool names + args + keys |

Two skills never claim the same dimension. Trees are ascii-graph
territory; flowcharts and state machines stay in ascii-diagrams;
prose-shaped explanations of runtime behavior are banned wherever
the simulator's trace applies.

## Step 4b: THE VISUAL ESCAPE ROUTE (visual-explainer — installed 2026-10-01)

**ASCII is the default, not the ceiling.** When the artifact outgrows a terminal, render an HTML
page instead of shipping a wall of box-drawing characters. The `visual-explainer` skill is
installed at `~/.omp/agent/skills/visual-explainer/` and its MCP server is wired in `mcp.json`
(three tools: `visual_explainer_prepare`, `visual_explainer_render_html`,
`visual_explainer_render_quick`).

**ROUTE TO HTML WHEN ANY OF THESE HOLD** (the box law is about legibility, and legibility ends):
- a topology has more than ~6 boxes, or any nesting deeper than two levels
- a table has 4+ rows AND 3+ columns (visual-explainer's own rule)
- a trace needs more than 3 steps to stay readable

**HOW (quick mode — the machine-checked path):**
```bash
# 1. emit a compact JSON spec (schema: ~/.omp/agent/skills/visual-explainer/quick/schema.json)
# 2. render it — positional args, per quick/README.md
node ~/.omp/agent/skills/visual-explainer/quick/render.mjs spec.json ~/.agent/diagrams/<name>.html
# 3. VERIFY THE ARTIFACT — do not trust the exit code alone:
#    bytes > 4000 · grep -c 'src="http' == 0 (self-contained) · grep -o '<title>…' non-empty
```
**THE SCHEMA supports:** `flow` (nodes+edges), `table`, `cards`, `steps`, `risks`, `files`,
`evidence` (label/value/source), `callouts`, and a `tone` enum of
neutral/accent/positive/warning/danger/info. **Anything the schema cannot express → full mode**
(read `templates/*.html` + `references/*`); the renderer is not the constraint, the schema is.

**THE ESCAPE DOES NOT RELAX THE OTHER LAWS.** The full-data law still applies (paste the raw
output; derived numbers follow, never replace). Evidence still needs a `file:line` or a measured
number. **The HTML is a rendering change, not an evidence change** — a diagram that hides a
failure row is worse than the box law ever was.

**CHAT STILL GETS THE ANSWER.** The page is the artifact; the chat carries the answer-first line
and the path. Do not paste the HTML into the conversation.

---

## Step 5: Obey the box law (inherited verbatim, all six skills)

1. Box-drawing characters ONLY (never `+--+`, `|`, `->`).
2. Every line 76 columns or fewer — split layers, never squeeze.
3. Every content line in a box padded so the right border lands on
   one column; top/bottom borders equal the content width exactly.
4. Every arrow terminates at a box border or a junction — nothing
   dangles, no bare junction runs, no floating labels.
5. Count every line before sending (the ruler pass); every self-check
   tick cites a real column or width number.
6. Caps ALWAYS disclosed on truncated output: shown=N total=M capped=K.

## Step 6: Obey the density law

- Every claim carries a file:line anchor, a pasted command output,
  or a measured number. No prose-only sections.
- No invented numbers, no remembered paths, no paraphrased
  diagnostics — verbatim strings from the source.
- Diagrams are drawn, never described. A section about a structure
  without its diagram is incomplete.
- Document what was tried and rejected + what remains open.

### Concrete-Truth & Container-Proof Laws (Operator-Mandated 2026-12-01)

1. **COMPLETE-SURFACE INVENTORY LAW (NO OMITTED HOOKS/STAGES):**
   Before drawing any lifecycle diagram, enumerate 100% of registered entrypoints from the actual manifest (`hooks.json`, router, CLI switch). Every active stage/hook MUST appear in the diagram and walkthrough — omitting an active hook (e.g., dropping `PostToolUse` while drawing `PreToolUse`) is an immediate FAIL.
2. **PLAIN-ENGLISH + REAL-EXAMPLE LAW (ZERO OPAQUE BOX JARGON):**
   Every box, hook, or subsystem label MUST be immediately unpacked in plain English answering:
   - *What triggers it?* (exact event/condition)
   - *What exact data goes in and what exact data comes out?* (paste at least ONE real verbatim row/JSON/markdown excerpt from disk or SQLite — never an invented placeholder)
   - *Why does it exist?* (one sentence tying back to the operator's architecture/goal, distinguishing security guards from data-extraction pipelines)
3. **LITERAL CONTAINER PROOF LAW (`container-tui-session-log` BINDING):**
   When explaining something tested in a container, summary tables (`8/8 PASS`) are BANNED as standalone proof. You MUST include:
   - Verbatim rendered TUI screen excerpt (`capture-pane` / `pane-*.ansi`) in a labeled `════ TUI SCREEN ════` frame,
   - Per-card literal prompts + tool calls + observed outputs/refusal tokens from `jesl_workflow_state.json`,
   - Verbatim container SQLite rows (`inspect-db` / table dumps) proving the hook actually wrote real state,
   - Honest disclosure of anything tested only via staged script or fallback WAL rather than organically live.
4. **PRODUCED-ARTIFACT CONTENT-QUALITY AUDIT LAW:**
   Never cite file existence or byte size (`checkpoint.md 6,989B`) as proof that extraction works. Open the actual generated output file(s) (`checkpoint.md`, `MEMORY.md`, queue JSONL, SQLite rows), paste real excerpts verbatim, and immediately surface empty sections, duplicate lines, or raw-prompt noise as real defects.

---

## ANTI-PATTERNS — THE BAN LIST (read BEFORE emitting; each is a FAIL)

The exact ways this skill gets failed. The detection is mechanical.

| # | ANTI-PATTERN | DETECTION (mechanical) | THE FIX |
|---|---|---|---|
| A1 | THE FORGED LOAD | you name an ingredient in prose but no `read()` of its SKILL.md is in this turn's trace | load it THIS turn or delete the claim |
| A2 | THE BOXED LIST | a box whose rows are full sentences with NO arrow / junction / flow edge | it is a TABLE -> markdown table, or draw a real diagram |
| A3 | THE BOX-LAW FALLACY | you checked <=76 cols + aligned borders but never checked for EDGES | TOPOLOGY GATE: >=1 arrow/junction; E=0 is not a diagram |
| A4 | THE SKIPPED INGREDIENT | Step 0 lists N ingredients, your trace has < N reads | load ALL, then emit; missing = STOP |
| A5 | WRITING FROM MEMORY | output produced without reading the source this turn | re-read THIS turn; a remembered rule is a forgery |
| A6 | THE PROSE DIAGRAM | a flow explained in words instead of drawn | draw it - boxes + arrows + the real component names |
| A7 | THE FLAT DIAGRAM | input->process->output with generic box labels | name the REAL tools, files, functions, keys |
| A8 | THE DECORATIVE BOX | a single box around a title or a list | delete it; a title is not a diagram |
| A9 | THE UNVERIFIED CLAIM | a number / anchor / path with no tool call this turn | measure it THIS turn; no result = delete it |
| A10 | THE NARRATED ROUTING | output opens with "MODE: X" / "I'll use mode 2" | the mode shapes output, never printed |
| A11 | SKIPPING TEMPLATES | you drew freehand without reading ascii-diagrams/templates.md | read it first; copy a fixture, swap labels |
| A12 | THE SUMMARY-AS-EVIDENCE | "see above" / "it calls X" instead of the raw text | paste the FULL script + command + output + [EXIT=N] |
| A13 | THE OMITTED STAGE | diagram leaves out a live registered hook/stage from `hooks.json`/manifest (e.g. omits `PostToolUse` while showing `PreToolUse`) | enumerate 100% of manifest hooks before drawing |
| A14 | THE JARGON BOX | box label uses internal codename ("guard-path", "sandbox writes") with no plain-English explanation + real input->output row underneath | unpack every box: trigger + real verbatim row + plain-English why |
| A15 | THE THEORETICAL TEST CLAIM | claims `8/8 PASS` without pasting verbatim container TUI screen + per-card prompts/outputs + container SQLite rows | load `container-tui-session-log` and paste verbatim dual-channel proof |
| A16 | THE UNOPENED ARTIFACT | cites `exists` / `6,989B` without inspecting content (hiding `(none yet)`, duplicate rows, or noisy prompt dumps) | open produced file, paste verbatim excerpt, flag defects honestly |

**THE TWO THAT GET FAILED EVERY TIME:**

```
┌────────────────────────────────────────────────────────────────────────┐
│  A2 · THE BOXED LIST — a box around tasks is not a diagram             │
│  ──────────────────────────────────────────────────────────────────    │
│  WHAT IT LOOKS LIKE:                                                   │
│  ┌────────────────────────────────────────────────┐                    │
│  │ #  TASK                     WORKER             │                    │
│  │ T1 Refresh the ship package  good              │                    │
│  │ T2 Wire the hydra backend    good              │                    │
│  └────────────────────────────────────────────────┘                    │
│  WHY: ascii-diagrams says "simple lists (use tables)".                 │
│    A rectangle of sentences is a TABLE; a DIAGRAM has EDGES.           │
│  FIX: no flow -> a markdown table; flow -> boxes + arrows.             │
└────────────────────────────────────────────────────────────────────────┘
```

```
┌────────────────────────────────────────────────────────────────────────┐
│  A1 · THE FORGED LOAD — claiming a load you never did                  │
│  ──────────────────────────────────────────────────────────────────    │
│  WHAT IT LOOKS LIKE: you write "the graph/visualize/simulator          │
│    rules applied from the loaded grammar" — having read NONE.          │
│  WHY: Step 0 says "a show-me built from remembered rules is a          │
│    FORGERY of the box law." The claim IS the forgery.                  │
│  FIX: tick each ingredient with the read() of its path THIS            │
│    turn. An unticked box = STOP, do not emit.                          │
└────────────────────────────────────────────────────────────────────────┘
```

THE PRE-OUTPUT GATE (a self-check that CAN fail):

  [ ] EVERY ingredient's SKILL.md was read() THIS turn (count the reads)
  [ ] ascii-diagrams/templates.md was read THIS turn (the real shapes)
  [ ] EVERY diagram has >=1 edge (arrow/junction); E=0 is a FAIL
  [ ] NO box contains a list of sentences (that is a table)
  [ ] EVERY number / anchor was measured THIS turn (a tool result behind it)
  [ ] NO "MODE: X" line, no narrated routing
  [ ] NO "see above" - every section self-contained (the FULL-DATA LAW)
  [ ] 100% of active hooks/stages from manifest (`hooks.json`/router) appear in the diagram (zero omissions)
  [ ] Every box/stage has a plain-English explanation AND a verbatim real disk/SQLite example row
  [ ] Container-tested claims include verbatim TUI pane output + per-card literal turns + container SQLite rows
  [ ] Every generated output file cited (`checkpoint.md`, `MEMORY.md`, queue, DB) was opened and content-audited for defects
  [ ] Step 7a mechanical audit (`scripts/show_me_completeness_audit.py`) exited 0 (`0` omitted hooks/CLI verbs/MCP tools/cards)
  [ ] Step 7b independent zero-context `research` auditor returned `PASS` (cited by `conversationId`)

RULE: if any box is unticked, the output is NOT emitted - fix and re-check.
The gate exists to be FAILABLE. A gate that cannot fail is a lie.

---

## Step 7: Mandatory Two-Stage Independent Review Gate (NO SELF-GRADING)

Just like the container testing lifecycle (`C1`/`C2`), the author of a `show-me` walkthrough or architecture report **NEVER self-signs completeness or accuracy**. Before emitting ANY multi-component `show-me` report (`>=2` hooks, modules, CLI verbs, or container test cards), run BOTH stages below and include their receipts in the closing self-check:

### Stage 7a — Mechanical Manifest-vs-Draft Completeness Audit (Zero LLM Judgment)
Save the draft (or target report file) and run [show_me_completeness_audit.py](./scripts/show_me_completeness_audit.py) against EVERY real manifest of the system being explained (`--hooks-json`, `--cli`, `--mcp-dir`, `--container-dir`, `--require-token`):

```bash
python3 ~/.gemini/config/skills/show-me/scripts/show_me_completeness_audit.py \
  --draft <path-to-draft.md> \
  --hooks-json <path-to-hooks.json> \
  --cli <path-to-cli.ts> \
  --container-dir <path-to-agy-ct-run-dir>
```

- **Hard Gate (`exit 2` = STOP & FIX):** Automatically fails if ANY registered hook event in `hooks.json` (e.g., `SessionStart`, `PostToolUse`, `PostInvocation`) is missing from the draft OR missing from the ASCII lifecycle diagram, if ANY CLI verb or MCP tool is omitted, if ANY container card or `════ TUI SCREEN` frame is missing, or if ANY ASCII diagram violates `<=76` cols / box-drawing / `E>=1` edges.

### Stage 7b — Independent Zero-Context Adversarial Accuracy Auditor (Fresh `research` Subagent)
After Stage 7a exits `0`, dispatch ONE fresh read-only `research` subagent (`Model="flash"`, `Role="Show-Me Completeness & Accuracy Auditor"`):
- **Pass ONLY:** (1) the operator's verbatim question, (2) the draft file path, (3) the target repo/manifest paths and container artifact directory (NO author summary or excuses).
- **Auditor Mandate:** Independently open the real manifests (`hooks.json`, `mcp_config.json`, routers/CLIs), handler source code, and container/disk artifacts (`jesl_workflow_state.json`, `pane-*.ansi`, generated `checkpoint.md`/`MEMORY.md`/SQLite DBs) and verify:
  1. **Zero omitted load-bearing components** (`MANIFEST ∇ DRAFT == ∅`, including every hook/stage in the diagram itself).
  2. **Zero misleading framing or opaque jargon** (security guards clearly distinguished from data-extraction pipelines; every box unpacked in plain English + verbatim disk/SQLite row).
  3. **Factual accuracy against live source & container reality** (every `file:line`, count, refusal token, and container TUI excerpt matches disk verbatim).
  4. **Zero hidden output-file defects** (generated files like `checkpoint.md`/`MEMORY.md`/queues were actually opened and any empty sections, duplicates, or prompt-noise bugs are explicitly disclosed).
- **Binary Verdict:**
  - `PASS` -> proceed and cite `Stage 7a: SHOW_ME_AUDIT PASS [EXIT=0]` + `Stage 7b Auditor: <conversationId> PASS` in the closing self-check.
  - `FAIL` -> fix EVERY item flagged by the auditor, re-run Stage 7a, and re-verify with the auditor until `PASS` before showing the output to the operator.

*(Scope note: single-file / trivial 1-box lookups with no manifests or container runs may skip Stage 7b, but MUST state `Stage 7b skipped: trivial single-component lookup` honestly; multi-component lifecycles and reports NEVER skip Stage 7a or 7b.)*

---

## Conflict resolution (when ingredients disagree)

- On any VISUAL dimension, the box law wins over every other skill.
- On document STRUCTURE, the active mode wins (engineering-report
  order for mode 1, DPL1 contract for mode 2).
- On evidence, the strictest rule wins (anchor-or-measurement,
  always; agent-typeable pass tokens are circular and fail).

## Output protocol

1. IN CHAT: the full artifact — diagrams, trees, traces, tables,
   prose, evidence. The file content = the chat content, no shortening.
2. TO DISK only when asked, or when the mode is 2/3 (plans get built from)
   (those get built from — default `reports/{Topic}_ShowMe.md`;
   check `ls reports/*ShowMe*` first and bump, never overwrite).
3. Close with the self-check: mode applied, ingredients loaded,
   every visual ruler-passed with cited widths, every claim anchored.

## FULL-DATA LAW (operator-mandated 2026-09-16, third repetition — binding, no exceptions)

When the subject is something that was BUILT, RUN, or TESTED, summaries
are BANNED. The artifact carries, verbatim and complete:

1. THE FULL SCRIPT TEXT — cat the actual file(s). Every line of every
   script the explanation is about. Never a paraphrase, never "it calls
   run-circuit" instead of the call itself.
2. THE FULL COMMAND — the exact invocation line(s) with all arguments.
3. THE FULL OUTPUT — the complete stdout/stderr of each run, unedited,
   including the failure rows, the note strings, the timestamps, the
   hash rows. If a JSON object was returned, the WHOLE object prints.
4. EXIT CODES — every run closes with [EXIT=N].

A "pinned summary" of a run that exists is a defect, not a style choice.
Truncation is allowed ONLY at a hard output-size limit, must be marked
shown=N total=M capped=K at the cut point, and must name the recovery
command that reproduces the rest (e.g. the rerun that prints the tail).
Derived numbers (counts, verdicts) may FOLLOW the raw output, never
REPLACE it. When the operator has asked to see data more than once,
each repeat must add data, not re-summarize.

## Examples

User says "show me how the wave manager dispatches" → mode 1 →
read the manager source → lifecycle diagram + dispatch call tree +
5-part runtime trace with exact task-call args + quiet-case observer proof.

User says "plan the auth overhaul" → mode 2 → requirements verbatim
→ insight → scope → verifiable criteria → 3+ test angles with tokens →
master graph + mechanism pseudocode → handoff to L2.

User says "blueprint the cache daemon" → mode 3 → master +
mechanism + overlay diagrams → component tree → pseudocode → interfaces
+ failure modes + open decisions.

## Troubleshooting

- Skill not triggering → the description carries the literal phrases
  ("show me", "walk me through", "blueprint"); paraphrase back what
  you matched before emitting.
- Output too long for one turn → split by section, never by
  compressing diagrams; each part keeps its own self-check.
- No codebase to read (greenfield plan) → requirements + constraints
  ARE the evidence; tag unknowns PROPOSED, never invent anchors.
- Ingredient skill missing from disk → report which path is absent
  and stop; do not improvise its rules.

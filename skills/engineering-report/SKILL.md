---
name: engineering-report
description: Use when the operator says "report", "engineering report", "walk me through what was built", "show me the full status", or asks for a comprehensive project status with evidence, architecture, bugs, and testing detail. Enforces v2.0 Full Causal & Per-Unit Deep-Dive Expansion beneath every ASCII diagram and every summary table (zero 3-line summaries, zero surface-level checklists, zero subtractive revisions).
---

# Engineering Report (v2.0 — Full Causal & Per-Unit Deep-Dive Standard)

## ⚠️ THE MANDATORY COMPOSITE SKILL LAW (PINNED — READ BEFORE ANYTHING ELSE)

```
THIS SKILL DOES NOT WORK ALONE.
BEFORE WRITING A SINGLE LINE OF OUTPUT, YOU MUST LOAD:
  1. /skill:show-me (+ ascii-diagrams, ascii-graph, ascii-visualize, ascii-simulator, templates.md)
  2. /skill:go-deeper (Playbook C: Report Depth & Subtraction Test: REPORT ∇ GROUND_TRUTH == ∅)
  3. /skill:be-clearer (Referent & Any-Project Test: zero generic HR prose)

DIAGRAMS SHOW TOPOLOGY. TABLES INDEX THE DENOMINATOR. NEITHER IS THE DETAILS.
EVERY DIAGRAM AND EVERY TABLE MUST BE IMMEDIATELY FOLLOWED BY COMPLETE,
CAUSAL STEPS 1-TO-10 DEEP-DIVE SUBSECTIONS FOR EACH WAVE, STAGE, WEEK,
MODULE, BUG, AND TEST. THREE-LINE SUMMARIES ARE AUTOMATIC FAILURES.
```

**THE OPERATOR ENFORCEMENT LAWS (`2026-09-17` & `2026-11-30`, `OP-TRG-03` / `OP-COG-04`):**

> *"I NEVER WANT TO SEE ANOTHER BULLSHIT SLOP REPORT AGAIN."*
> *"The graph looks good, but beneath this ASCII diagram where you're showing me the surface-level what, I want the details. Where are the details? Everything is literally just a surface-level checklist... I want to see full detail on exactly what was accomplished on each wave/week: What were the tasks that were given? What was the work that was done? What tangible progress was made? How was this tested and verified? Each of these sections needs to be followed by the complete details... You don't take anything away from the engineering report. Everything that's here stays here; further details are added on top."*

---

## THE 13 MANDATORY OUTPUT LAWS (ALL BINDING BY DEFAULT)

1. **Per-module & pipeline ASCII diagrams (`<= 76` cols, `┌ ┐ └ ┘ │ ─`)** — one diagram per pipeline/lineage/module, never a prose substitute. Every box names its `file:line`. Every arrow names the data/contract that flows. Ruler-verified (`<= 76` chars).
2. **The 5-part runtime trace (`ascii-simulator`)** — timeline header -> numbered execution steps with exact calls/args/keys -> routing/branching decision evaluation (plus escalation variant) -> delivery path -> observer/gate activity (including quiet-case proof).
3. **Complete bug, failure & theatricality ledgers with detail boxes** — summary table PLUS individual `ascii-visualize` detail boxes for **every** numbered bug (`EN-001..EN-MAX`), failure/rejection (`F-01..F-MAX`), and theatricality catch (`TH-01..TH-MAX`) across the build lineage (root-cause 5-why mechanism, `file:line` `diff-shape`, verification receipt, and standing lesson). Never slice off `EN-001..009` to show only recent items.
4. **The numbers ledger & file manifest (`ascii-graph`)** — every metric in a structured table with its exact measurement command, denominator, and layer quadruple (`baseline != render != stitched replay != live hot-swap`), paired with a boxed `ascii-graph` file tree (`NEW / MODIFIED / SEALED` + measured line counts).
5. **The honest gaps, tried-and-rejected notes & external boundaries** — what failed and was replaced, what is harvested-but-unwired or stubbed (`NO DATA`), what was NOT live-verified, and exact `file:line` + 3-route proofs for any external auth/host boundary.
6. **Zero bullet-only or checklist-only sections** — every section combines ASCII diagrams + index tables + causal prose + code/`diff-shape` blocks + verbatim command outputs (`[EXIT=N]`).
7. **Every number measured, never estimated** — every line count from `wc -l`, every test/eval metric from live script output, every SHA from `sha256sum`/`git rev-parse`, every pixel claim from `read_file` visual inspection.
8. **Chat content = disk content (or full artifact parity)** — never replace the report with a watered-down summary when delivering.
9. **THE DIAGRAM/TABLE -> DEEP-DIVE PAIRING LAW (`ZERO 3-LINE BOX SUMMARIES`)** — An ASCII box holds `<= 3` short labels because of the `76`-col terminal law; a table row holds a 1-line index cell. **Stopping after a diagram or table is SURFACE-CHECKLIST SLOP.** Immediately beneath **every** ASCII diagram (`Lifecycle`, `Lineage`, `Module Architecture`, `Runtime Trace`) and **every** multi-row summary table (`Waves/Commits`, `Benchmark Weeks/Runs`, `Trades`, `Bugs`, `Tests`, `Spec Map`), you MUST emit dedicated deep-dive subsections unpacking every node/row in full causal detail.
10. **THE 4-PART PER-WAVE / PER-STAGE / PER-WEEK DEEP-DIVE CONTRACT** — For **EACH** build wave (`W0..WN` + archive milestones), pipeline stage, and empirical benchmark unit/week/case, write a dedicated subsection containing all **four mandatory blocks**:
    - **(a) Tasks & Mandate Given:** Exact requirements, user directives, spec gates, and broken incoming baseline metrics/bugs assigned to that wave or test unit.
    - **(b) Engineering Work & Steps 1–10 Causal Mechanics:** Exact `file:line` symbols created/modified, mathematical formulas, scoring weights, threshold cutoffs, pruning branches, state transitions, and `ascii-visualize` `diff-shape` / pseudocode blocks. Never write FIFA-minimap summaries ("updated E2 logic"); show the exact equations and branch conditions.
    - **(c) Tangible Progress Made (`Before -> After`):** Quantified metric, structural, and visual deltas (`before -> after` with exact denominators and evaluation mode).
    - **(d) How Tested & Verified (Receipts):** Exact runnable CLI/test/replay commands, verbatim raw stdout/stderr + `[EXIT=N]`, pre-commit / zero-trust / vision-critic conversation/receipt IDs, and committed artifact/PNG paths + SHA-256 prefixes.
11. **THE `go-deeper` SUBTRACTION TEST (`REPORT ∇ GROUND TRUTH == ∅`)** — Before finalizing, mechanically diff the report's enumerated items against ground truth (`<project>-build-log` 19 micro-threads including prior `ER-{N-1}` in `engineering-reports`, `context_management/*`, `git log`, benchmark JSON manifests, trade ledgers). Any wave, commit, tested week, trade cohort, bug (`EN-*`), failure (`F-*`), theatricality entry (`TH-*`), or spec violation (`V-*`/`P-*`) present in ground truth and missing from the report's deep dives is an **UNCLOSED HOLE = FAIL**.
12. **COMPLETE INPUT DATA-SOURCE & FORMULA ATLAS** — Every report on a data, trading, ML, compiler, or agent runtime MUST enumerate **every single input data source** read by the system: exact disk path / API endpoint, corpus volume/coverage, causal/auth cutoff formula, exact consumption `file:line` per engine/stage, and honest **wired vs. harvested-unwired vs. `NO DATA` stub** status.
13. **ADDITIVE-ONLY REVISION LAW (`ZERO DELETION ON EXPANSION`)** — When asked to add detail, expand sections, or revise an existing engineering report, **NEVER delete, shorten, or replace** any existing diagram, table, code block, or section. Keep 100% of existing rendered content intact and insert the expanded deep-dive subsections additively directly beneath each existing block (updating status notes additively in timestamped post-report addenda where needed).

---

## THE 14 SLOP DETECTORS (ANY SINGLE FIRE = THEATRICAL FAIL — STOP & EXPAND)

| # | Detector | What It Catches | Mechanical Check |
|---|---|---|---|
| 1 | Section with `< 3` tables/diagrams/code blocks | Bullet-only napkin slop | Count structured blocks per `##` section |
| 2 | Bug listed without root-cause 5-why + `file:line` | Symptom-only slop | Every `EN-*` has `ROOT` + `file:line` + `FIX` + `PROOF` |
| 3 | Test result without pasted command + raw output + `[EXIT=N]` | Theatrical pass-claim slop | Every test gate has `$ cmd` + verbatim stdout + exit code |
| 4 | Architecture module without its `<=76`-col diagram | Lazy prose-architecture slop | `1:1` diagram per module |
| 5 | Metric without its command, denominator, and layer | Invented / denominator-free number slop | Every `%` shows `X/Y` + script/file source + layer |
| 6 | "Everything works" without naming fails/misses/stubs | Hiding / perception-management slop | Explicit miss ledger + `TH-*` + `F-*` + honest gaps |
| 7 | Runtime trace missing or `< 5` parts | Skimp simulation slop | Timeline + Steps + Routing + Delivery + Observer |
| 8 | Report `< 600` lines on a multi-wave build (`< 200` on single unit) | Napkin compression slop | `wc -l` check against wave/module count |
| 9 | **Bare Diagram / 3-Line Box Syndrome** | Drawing `1.1`/`1.2`/`3.x` boxes (`<=3` lines inside box) with `< 25` lines of concrete `file:line` + equation + causal walk beneath | Check prose/table/code depth immediately following every diagram |
| 10 | **Surface-Checklist Table** | Multi-row wave, commit, tested-week, or trade table lacking per-item 4-part (`Task -> Work -> Progress -> Verification`) subsections beneath | Every wave & benchmark week has its own `####` deep-dive block |
| 11 | **Partial Ledger Slicing (`Subtraction Test > 0`)** | Showing `EN-010..016` while hiding `EN-001..009`, `F-01..08`, `TH-01..08`, or skipping individual tested weeks/trades | Diff report IDs against `<project>-build-log` & manifests == `∅` |
| 12 | **Black-Box Data / Formula Omission** | Describing computations without listing every input data source, path, cutoff rule, formula, and unwired/stubbed fields | Verify `100%` of inputs in `src/` appear in the Data-Source Atlas |
| 13 | **FIFA-Minimap Prose (`OP-COG-04`)** | Naming *what* ran ("recomputed daily E2") without Steps 1–8 math, thresholds, state transitions, and replay-vs-live mechanics | `be-clearer` Any-Project Test + equation/branch check |
| 14 | **Subtractive Revision** | Deleting or condensing prior diagrams/tables/lines when expanding an existing report | Verify `100%` of prior report lines survive verbatim |

If **ANY** detector (`#1–#14`) fires: **STOP**, expand the flagged section with first-hand measured evidence, and re-run the detector script until `0/14` fire.

### MANDATORY PRE-DELIVERY INDEPENDENT REVIEW GATE (NO SELF-GRADING — INHERITED FROM `show-me` STEP 7)
Before delivering ANY engineering report, you MUST clear BOTH stages of `show-me` Step 7 (never self-attest completeness):
1. **Stage 7a (Mechanical Manifest-vs-Report Audit):** Run `python3 ~/.gemini/config/skills/show-me/scripts/show_me_completeness_audit.py --draft <report.md> --hooks-json <...> --cli <...> [--container-dir <...>]` -> MUST exit `0` (`0` omitted hooks/CLI verbs/MCP tools/container cards, `0` ASCII violations).
2. **Stage 7b (Independent Zero-Context `research` Auditor):** Dispatch a fresh read-only `research` subagent (`Model="flash"`, `Role="Report Completeness & Accuracy Auditor"`) with ONLY the operator request, `<report.md>`, and target repo/container paths. Deliver ONLY after the auditor returns `PASS` (`0` omitted load-bearing components, `0` unverified claims, `0` hidden artifact bugs) and cite the auditor `conversationId` + Stage 7a `[EXIT=0]` in the report footer.

---

## THE NAMING LAW (Series-Scoped Versioning — MANDATORY)

Reports are versioned PER SERIES, never globally:
```
reports/{SeriesName}_Engineering_Report_v{N}.md
```
- **Series name is semantic** — it names the BUILD LINEAGE (e.g., `example_app_Vision_V4_Overhaul_Engineering_Report_v1.md`).
- **BEFORE writing a new version:** `ls reports/*Engineering_Report*` to inspect existing series files.
- **When expanding an existing report at the operator's request ("keep everything here and add details on top"):** edit the existing report file(s) **additively in place** (and sync workspace/repo mirror copies so any open IDE tab refreshes live) without deleting a single existing line.

---

## THE MANDATORY REPORT STRUCTURE (ALL SECTIONS + DEEP-DIVE SUBSECTIONS IN ORDER)

### 0. HEADER & ONE-PARAGRAPH SUMMARY
- Metadata block: `Series`, `Project`, `Date`, `Author`, `Repository`, `Baseline`, `Checkpoints / Tags`, `Live Runtime Surfaces`.
- Dense single-paragraph executive synthesis naming exact module count, line count, causal proofs, headline metrics (`X/Y = %` with denominators), visual proofs, and review verdicts.

### 1. THE LIFECYCLE MAP, DATA-SOURCE ATLAS & WAVE-BY-WAVE / COMMIT LINEAGE
- **1.1 End-to-End Runtime Pipeline (`<= 76` Cols, Ruler-Verified)**
  - **1.1.1 Stage-by-Stage Causal Mechanics (`Steps 1–10`):** Full walk of every box and arrow in `1.1` (exact entry functions, `file:line`, input/output payloads, mathematical invariants, and runtime fail-safes).
  - **1.1.2 Exhaustive Input Data-Source & Computation Atlas:** Every single file, sidecar JSON, API, bar timeframe, clock, and baseline consumed (`path`, `coverage`, `cutoff gate`, `E1/E2/E3/E4` formulas, and honest `ACTIVE` vs `HARVESTED-UNWIRED` vs `NO DATA` status).
- **1.2 Git Worktree, Branch, Checkpoint Tag & Graph Topology (`<= 76` Cols)**
- **1.3 Complete Repository Commit & Checkpoint Ledger (Table)**
  - **1.3.1 Complete Wave-by-Wave Engineering Deep Dive (`Archive Lineage` + `W0 -> WN`):** Dedicated `#### Wave WX` subsection for **EVERY** wave covering: *(1) Tasks & Mandate Given, (2) Exact Engineering Work Done (`file:line` + formulas + `diff-shape`), (3) Tangible Progress Made (`before -> after`), (4) How Tested & Verified (commands, verbatim outputs, review receipts, visual PNGs)*.
- **1.4 Git Hygiene, Hook & Graph Audit** (with concrete scripts, findings, and fixes).

### 2. EMPIRICAL BENCHMARK, BACKTEST & WEEK-BY-WEEK / CASE-BY-CASE FORENSIC AUDIT
- **2.1 Corpus-Wide Out-of-Sample Empirical Measurement** (commands + verbatim outputs + asset breakdown + layer/denominator disclosure: e.g., Layer-1 pre-anchor vs. Layer-2 daily recompute, initial excursion vs. strict end-of-window close).
- **2.2 Benchmark / Visual Replay Summary Table**
  - **2.2.1 Detailed Week-by-Week (or Case-by-Case) Forensic & Visual Replay Deep Dive:** Dedicated `#### Week YYYY-MM-DD` subsection for **EVERY** tested benchmark week across all assets (`DXY`, `EURUSD`, `GBPUSD`, etc.), detailing: *(a) Pre-anchor structural regime, E1 zones, ZFP & option walls; (b) E2 day-by-day trajectory, `micro_transition` states, timing mode & Layer-2 re-anchor status (including honest stitched-vs-live disclosure); (c) E3/E4 setups emitted vs. gated out with exact prices/SL/TP/RRR; (d) Realized Mon–Fri price action (`+Hi / -Lo / Close`), Before-vs-After replay match & divergence root cause; (e) Exact `.pine` and `.png` verification artifacts*.
  - **2.2.2 Complete Out-of-Sample Executed & Expired Trade Ledger:** Full row-by-row breakdown of every filled trade (`TP` and `SL` with `MFE`, `bars_to_exit`, `transition_type`, stop tier) and expired order cohort analysis.
- **2.3 Complete Miss & Failure-Regime Forensic Ledger** (every miss categorized by root mechanism + causal fix path).
- **2.4 Post-Replay / Final-Wave `Diff-Shape` & Delta Audit**.

### 3. THE ARCHITECTURE (PER-MODULE DIAGRAMS + DEEP-DIVE MECHANICS)
- For **EACH** module (`3.1 .. 3.K`):
  1. `<= 76`-col `ascii-diagrams` box-drawing diagram (+ `ascii-graph` call tree where edges matter).
  2. Interfaces, I/O schemas, and `file:line` anchors.
  3. **Exact Mathematical Formulas, Scoring Weights, State-Machine Branches & Boxed Pseudocode (`ascii-visualize`)** — never 3-bullet summaries!
  4. Named calibration constants table (constant name, value, `file:line`, physical rationale).
  5. Failure modes, edge cases, and causal/runtime fail-safes.

### 4. 5-PART RUNTIME SCENARIO SIMULATION (`ascii-simulator`)
- Visual 5-part trace (`Timeline -> Steps -> Routing/Escalation -> Delivery -> Observer`) **FOLLOWED BY** a step-by-step data-payload & replay-mechanics deep dive (exact intermediate dict values, exact HTTP/IPC payloads, exact offline-stitch vs. live-hot-swap execution behavior).

### 5. COMPLETE BUG, DERAILMENT & THEATRICALITY LEDGERS (`EN-001..MAX`, `F-01..MAX`, `TH-01..MAX`)
- Full master index table + `<= 76`-col root-cause/`diff-shape`/proof boxes covering **100% of bugs (`EN-001..EN-MAX`)**, **operator rejections/failures (`F-01..F-MAX` with verbatim quotes)**, **theatricality catches (`TH-01..TH-MAX` with Form-vs-Substance split)**, and **spec/process violations (`V-*`/`P-*`)**.

### 6. THE TESTING LEDGER (SCRIPT, CONTAINER, LIVE GUI & EXTERNAL AUDIT RECEIPTS)
- Summary matrix **FOLLOWED BY** per-gate deep dives: what invariant each gate tests, full command line, verbatim raw stdout/stderr + `[EXIT=N]`, self-test edge cases, container isolation proofs, visual critic transcripts/verdicts, and counterfactual/subsample sensitivity checks.

### 7. THE SPEC MANDATE -> ENGINEERING & VERIFICATION MAP
- Complete directive-to-implementation table **FOLLOWED BY** per-directive proof walkthroughs and any remaining partial/Phase-2 scope items explicitly separated (`COMPLETE` vs `PARTIAL (+named remainder)`).

### 8. THE NUMBERS & COMPLETE FILE MANIFEST (`ascii-graph` TREE + PER-FILE ROLE LEDGER)
- Master metrics table + `ascii-graph` tree **FOLLOWED BY** a complete file-by-file responsibility, key symbol, line-count, and SHA/provenance ledger.

### 9. HONEST GAPS, TRIED-AND-REJECTED NOTES, POST-REPORT UPDATES & NEXT-STEPS ROADMAP
- **9.1** Tried-and-rejected approaches (exact failure mechanism & replacement).
- **9.2** Honest open gaps & external boundaries (with root-cause measurements, zero hand-waving).
- **9.3** Operator decision points (**ZERO** lazy shell commands dumped onto the operator when the agent can execute them directly!).
- **9.4+** Timestamped Post-Report Addenda (preserving original sections intact while recording subsequent pushes, audits, data atlases, and next-phase blueprints).

---

## THE DATA SOURCES (READ ALL BEFORE WRITING)

Read ALL active ground-truth stores for the project before writing:
1. `<project>-build-log` in Antigravity Threads (`store.sqlite` — all **19 micro-threads**: `compaction-survival`, `current-state`, `next-steps`, `task-queue`, `build-state`, `changelog`, `post-compaction-prompt`, `decision-chain`, `evidence-state`, `running-build-log`, `running-debug-log`, `build-report`, `debug-log`, `failure-log`, `spec-violation-log`, `testing-log`, `theatricality-log`, `visual-checkpoints-log`, `engineering-reports`) — OR legacy `context_management/*.md` / `.trident/*` on older OMP repos.
2. Ars Umbris canonical project graph (`au_overview` / `au_search`) + `Operator_Profile` (`OP-TRG-03`, `OP-COG-04`) + TencentDB `tdai_recall` hot reflexes.
3. Governing specs, blueprints, and `/goal` pins (check liveness status per `red-team-slop-audit` Step 0.1).
4. `git log --all --stat --decorate` + `CHECKPOINT_MANIFEST.md` + `.example-project-review/` / code-audit receipts.
5. Empirical benchmark JSONs, stage manifests, proof scripts, test suites, and live `src/` files (`ripwire` + `read_file` to verify every `file:line` anchor is current).

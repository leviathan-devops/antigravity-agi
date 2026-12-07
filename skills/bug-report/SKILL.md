---
name: bug-report
description: "Author evidence-grade, cross-session handoff engineering bug reports and forensic enforcement autopsies with exact file:line anchors, live schema/SHA verification, copy-paste reproducers, anti-overcorrection negative controls, 7-layer/5-why causal chains, 12-rung containment ladders, calibration corpora, and ready-to-drop JESL warhead specs, mechanically verified by scripts/validate_bug_report.py. Use when the user asks to write a bug report, file a forensic bug report, document a derailment or enforcement failure, create an autopsy report for another session/agent to fix, or says 'bug-report', '/bug-report', 'write a detailed bug report', 'forensic bug report', or 'document this bug for handoff'. Do NOT use for quick inline fix replies, design blueprints (use design-blueprint), or routine status updates (use status-report)."
---

# Bug Report — Evidence-Grade Engineering & Forensic Handoff Authoring

Produce zero-fluff, mechanically verified bug reports that a fresh zero-context engineer or agent in another session can reproduce in under 10 seconds and fix cleanly on Pass 1 — without schema hallucinations, silent-swallow misses, or overcorrection regressions.

Composes `forensic-analysis` (7-layer descent) and `root-cause-analysis` (5-Why + 3 Axes + 12-Rung Containment Ladder) with seven downstream-proven handoff enhancements, gated by `scripts/validate_bug_report.py`.

---

## Important — Non-Negotiable Laws

1. **READ-ONLY AUDIT BY DEFAULT:** Unless the operator explicitly asks you to fix and report together, mutate **zero** target source/plugin files while authoring the bug report. State `Mutation Status: READ-ONLY AUDIT (0 target files modified)` in the header.
2. **DISK TRUTH ONLY — ZERO MEMORY EXTRAPOLATION:** Every `file:line`, commit SHA, dirty-file count, SQLite schema/row, command exit code, and operator quote MUST be directly read from disk in the current session. Never cite a column name, flag, or config key without inspecting `.schema` / `PRAGMA table_info` / `--help` / live file content first.
3. **MECHANISM NEVER BLAME:** Never write `"the model was lazy/confused/hallucinated"`, `"just be more careful"`, or `"environment glitch"`. The root cause is always a concrete system mechanism (code path, missing lock, broken probe, silent `except` swallow, bad calibration, or unguarded incentive).
4. **VERBATIM OPERATOR WORDS (`Ground Truth X`):** Quote operator mandates and rejections word-for-word with `transcript.jsonl#L...` and `step_index`. Never soften or paraphrase rejections.
5. **ANTI-OVERCORRECTION IS MANDATORY:** Every proposed fix MUST include concrete **Negative Controls (`MUST STILL ALLOW`)** proving the fix will not lock out legitimate workflows, plugin edits, operator overrides, or prior performance safeguards.
6. **DOMAIN-AGNOSTIC CLASS FIXES:** Ban project-specific hardcoded regex band-aids as final fixes. Every proposed rule or warhead must catch the general failure class on an unseen domain.
7. **MECHANICAL VALIDATION GATE:** Run `python3 ~/.gemini/config/skills/bug-report/scripts/validate_bug_report.py <report.md> --tier <1|2|3>` and achieve **`BUG_REPORT_PASS` (exit 0)** before handing the report to the operator.

---

## Step 1: Select the Right Report Tier

Match report depth to blast radius so routine bugs stay crisp and P0 systemic derailments get full forensic rigor:

| Tier | When to Use | Template | Target Size |
|---|---|---|---|
| **Tier 1 · Surgical** | `P2/P3` single-module or localized bug (parser bug, wrong return value, UI layout glitch, single CLI flag failure) | `assets/bug-report-tier1-template.md` | 80–160 lines |
| **Tier 2 · Cross-Layer Engineering** | `P1` multi-file, cross-service, DB-schema, or silent-degrade bug spanning 2+ components | Tier 1 + §§ marked `[T2+]` below | 160–350 lines |
| **Tier 3 · Full Forensic Autopsy** | `P0` derailment, execution-plane hijack, theatrical completion claim, hook/firewall bypass, or operator rejection | `assets/bug-report-tier3-template.md` | 300–650 lines |

Output file naming (`semantic-naming-standards`):
`~/.antigravity-agi/data/reports/<SYSTEM>_<TOPIC>_BUG_REPORT_v<N>.md`

---

## Step 2: Gather Mandatory Ground-Truth Evidence (Before Writing Line 1)

Run read-only collection in this exact order:

1. **Git & Live-Host Parity Snapshot:**
   - Capture target repo `git rev-parse --short HEAD`, `git status --short | wc -l` (dirty count), and `cmp`/`sha256sum` parity between repo source and live deployed host artifact (e.g. `~/.gemini/config/plugins/<plugin>/`). Record `LIVE_PARITY: MATCH | DRIFTED (<N> files)`.
2. **Exact Live Schema & Runtime Contracts (Enhancement #1 — Anti-Phantom-Column Check):**
   - For every SQLite DB cited, run read-only `sqlite3 <db> ".schema <table>"` (never guess column names like `status` vs `resolved_by IS NULL`).
   - For every service/daemon cited (e.g. `:8090`, `:8420`, `:7331`), capture live `/health` JSON, process PIDs (`ps`), and documented payload/image/timeout caps.
   - Check why any disabled gate/flag was disabled in live comments/git log (preventing fixes that blindly re-enable broken stalls!).
3. **Verbatim Operator Ledger (`Ground Truth X`) [T2+/T3]:**
   - Extract exact operator instructions and rejections from `transcript_full.jsonl` / `transcript.jsonl` with exact `step_index`, timestamp, and clickable `file://...#L<line>` links.
4. **Live Minimal Reproducer (Enhancement #2):**
   - Build a `<10s` copy-paste read-only or `/tmp`-isolated command reproducing the exact failure against the real entrypoint (not a mocked callback), capturing verbatim **Observed (FAIL)** stdout/exit code and defining exact **Expected (PASS)** output.
5. **Cross-Layer Blast-Radius & Silent-Swallow Sweep (Enhancement #4):**
   - Search sibling plugins/repos for the exact same broken query, regex, cap, or `except Exception: pass` / `|| true` swallow (use `ripwire` or `rg`).
   - Record Lock-1 isolation boundaries (cross-plugin imports forbidden; read-only SQLite `?mode=ro` seams allowed).

Read `references/enhancements-rationale.md` whenever you need the detailed reasoning and real incident examples behind these seven enhancements.

---

## Step 3: Draft the Report (Canonical Structure)

Use the matching template in `assets/` (`bug-report-tier1-template.md` or `bug-report-tier3-template.md`). For Tier 3 forensic details (12-Rung Containment Ladder, Calibration Corpus JSON schema, and JESL V2 Warhead Card template), read `references/tier3-forensic-addendum.md` before drafting.

### Core Sections (All Tiers)
- **Header Provenance Block:** `Report ID`, `Date`, `Tier (1|2|3)`, `Severity (P0..P3)`, `Session UUID`, `Target Repo @ SHA (dirty=N)`, `Live Host Parity`, `Mutation Status`, `Affected Artifacts` (clickable `file://` links).
- **§0 · Executive Summary & Defect Matrix:**
  - `[T3]` Opens with a `<=76`-col Unicode RCA Summary Card (`TRIGGER`, `MECHANISM`, `CONTAINMENT`, `ABSENT GATE`, `BELIEF`, `SILENT?`, `SWEEP`, `FIX`).
  - Severity-ranked Defect Matrix (`Bug ID | Sev | Layer | Exact file:line | What Broke / Slipped Through`).
  - Include any **False-Positive Counter-Cases** alongside False-Negative misses so the fix calibrates both sides.
- **§1 · Measured Ground Truth (Observable Facts & Telemetry):**
  - Verbatim measurements (SQLite row counts, audit rows, process lists, detection lag, token/time waste). Zero interpretation here.
  - `[T2+]` **Verbatim Operator Instruction Ledger (`Ground Truth X`)** + **Ordered `X/Y` vs. Substituted `Z/P` Comparison Table**.
- **§2 · Live Schema, Hardware Caps & Provenance Snapshot (Enhancement #1):**
  - Exact verified SQLite schemas / config keys / API limits / reasons prior safeguards were disabled. Prevents downstream agents from targeting nonexistent columns or reintroducing prior stalls.
- **§3 · Deterministic Copy-Paste Reproducer (Enhancement #2):**
  - Executable command targeting the real production entrypoint, verbatim **Observed (FAIL)** output, exact **Expected (PASS)** output, and positive-control proof.
- **§4 · Exact Code-Level Defect Autopsy:**
  - Per defect: clickable `file:line`, verbatim minimal failing code snippet, exact taken path vs. expected path, and `[T2+]` a `<=76`-col Unicode ASCII failure-flow diagram (box-drawing `┌─┐│└┘├┤┬┴┼▼►` only; never `+---+` or `-->`) followed by a crisp causal explanation.
- **§5 · Causal Mechanism & Blast-Radius Sweep:**
  - `[T1]` Concrete causal chain (to mechanism, zero blame) + sibling check.
  - `[T2+/T3]` **5-Why Descent** (to Depth-5 unexamined belief), **3 Axes** (`Code`, `Gate`, `Incentive`), **Cross-Layer Silent-Swallow & Ownership Sweep** (Enhancement #4), and `[T3]` **3-Stage Fork Timeline** + **12-Rung Containment Ladder** + **Counterfactual Sweep**.
- **§6 · Ranked General-Class Fixes + Anti-Overcorrection Negative Controls (Enhancement #3):**
  - Explicitly reject project-specific hardcoded regex hacks.
  - Give exact hook phase / module / file / refusal token / threshold derivation for each fix.
  - **Mandatory Negative-Control Table (`MUST STILL ALLOW`):** Concrete normal dev, plugin/config edit, operator-override precedence, and honest-disclosure cases that MUST remain `allow` after the fix.
- **§7 · Machine-Consumable Calibration Corpus & Ready-to-Drop Warhead Cards `[T3]`:**
  - Labeled JSON corpus entry (Positive violation + Hard Negative control + Unseen-Domain Generalization case).
  - Ready-to-drop JESL V2 Warhead Card(s) (`<=12,000`-char state cap, `noul`/`choice`/`score`/`multi` only — never `rank`, `<=2` images cap for `:8090`).
- **§8 · Named Residuals (What Was NOT Tested or Remains Unverified):**
  - Explicitly list every untested condition, live latency p95 not yet measured, external service not probed, or schema awaiting upstream freeze. Never hide unknowns.

---

## Step 4: Validate Mechanically (Mandatory Gate)

Run the bundled deterministic validator before handing off the report:

```bash
python3 ~/.gemini/config/skills/bug-report/scripts/validate_bug_report.py \
  /path/to/REPORT.md --tier 3
```

Expected passing output:
```text
BUG_REPORT_PASS: REPORT.md (tier=3, lines=..., file_line_anchors=..., neg_controls=..., max_diag_w=.../76)
```

If it exits `1`, fix every `REJECT <CODE>` item and re-run until `exit 0`. Never ship a rejected report.

---

## Examples

- **User says:** *"Write a forensic bug report on why STTGF missed the example-project V4 visual grading derailment so another session can fix it."*
  - **Actions:** Choose **Tier 3** → run read-only git/SHA/SQLite/transcript evidence extraction → verify live schemas (`sttgf_evidence.sqlite`, `epoch_continuity.sqlite`) → build copy-paste reproducer → draft `~/.antigravity-agi/data/reports/STTGF_example_app_V4_GRADING_BUG_REPORT_v1.md` with `assets/bug-report-tier3-template.md` + `references/tier3-forensic-addendum.md` → run `validate_bug_report.py --tier 3` until `BUG_REPORT_PASS` → present clickable `file://` link and concise summary.
- **User says:** *"/bug-report document this sqlite schema mismatch in verify_gate.py."*
  - **Actions:** Choose **Tier 1** (or **Tier 2** once silent-swallow sweep finds `epochseal_continuity_core.py:816` also broken!) → run `.schema` on `goal_closure.sqlite` → capture copy-paste reproducer → draft report with `MUST STILL ALLOW` negative controls and named residuals → run `validate_bug_report.py --tier 2` → deliver verified path.

---

## Troubleshooting

| Validator Error / Problem | Cause | Fix |
|---|---|---|
| `REJECT BLAME_LANGUAGE` | Report blames the model/person (`"model was lazy"`, `"be more careful"`) | Rewrite to name the missing code check, broken probe, or unguarded shortcut |
| `REJECT MISSING_NEGATIVE_CONTROLS` | Fixes list only positive catches without `MUST STILL ALLOW` guards | Add a Negative-Control table proving normal dev, plugin edits, and operator overrides stay allowed |
| `REJECT MISSING_REPRODUCER` | Bug explained in prose with no executable command + observed/expected output | Add a `<10s` copy-paste command with verbatim observed failure and expected pass output |
| `REJECT PHANTOM_PATH` | A cited `file:///...` absolute path does not exist on disk | Verify every linked path with `ls`/`read_file` and fix typos |
| `REJECT DIAGRAM_WIDTH_OVERFLOW` | An ASCII schematic line exceeds 76 columns | Tighten boxes to `<=74` columns and use Unicode `┌─┐│└┘├┤┬┴┼▼►` only |
| `REJECT HARDCODED_SYMPTOM_HACK` | Final fix proposes matching a single project folder/name in a firewall regex | Generalize to the failure class and add an unseen-domain test in §7 |

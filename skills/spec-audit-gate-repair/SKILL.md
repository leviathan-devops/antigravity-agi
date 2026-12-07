---
name: spec-audit-gate-repair
description: "Use when a spec, goal pin, or blueprint fails spec-audit (GS-1..GS-8) or the failure detail is missing; repair section extraction, nouns, and heading prefixes so both the spec gate and goal validator pass."
---

# spec-audit-gate-repair

Measured 2026-11-17 while gating `FXO_STRIKE_TARGET` (blueprint + spec + goal pin all through the gates).

## The engine and how to get details

- The tool `spec-audit` wraps `~/.omp/agent/bin/spec-audit-generic.ts`, run with `~/.bun/bin/bun`.
- **Run the generic script directly when the tool output is thin** (it sometimes prints `nouns: (none)` and omits the FAILED GATES list on rejection):

```bash
bun ~/.omp/agent/bin/spec-audit-generic.ts <spec.md> --root <project> --nouns "noun1,noun2,..." 2>&1 | sed -n '1,14p'
```

It prints `VERDICT:REJECTED (fail=N)`, then one `GS-n:PASS|FAIL:detail` line per gate, then a JSON tail. Exit 0 = APPROVED, 1 = REJECTED, 2 = UNMEASURED.
- `--nouns` is REQUIRED for meaningful GS-3/GS-7: with no nouns the script derives top-6 words from mission+scope and both gates then "pass trivially with none" — a green that proves nothing. Always pass the mission nouns explicitly.

## The section extraction rules (why gates fail mechanically)

All extractors in `spec-audit-generic.ts` require a **`#`-prefixed heading** — a bare word line ("SCOPE" with no `#`) extracts as an empty string and the gate fails:

| Section | First heading matching | Used by |
|---|---|---|
| criteria | `#+ .*SUCCESS CRITERIA` / `ACCEPTANCE CRITERIA` / `DONE-WHEN` / `GATE` (first match wins, ends at next `#+` heading) | GS-1, GS-2, GS-5, GS-7 |
| scope | `#+ .*SCOPE` | GS-3 |
| mission | `#+ .*(MISSION\|OBJECTIVE\|GOAL\|PROBLEM)` or `§[01]` | noun auto-derivation |
| checklist | `#+ .*COMPLETION CHECKLIST` / `ACCEPTANCE TABLE` | GS-6 |
| header | first 20 lines | GS-8 class declaration |

## Per-gate repair

- **GS-1 NO criterion names a process artifact:** add one line in the ACCEPTANCE CRITERIA section containing run / serve / process / port / listen / daemon / tick / loop / start.
- **GS-3 SCOPE-NOUN-LOST:** every `--nouns` item must appear **literally (case-insensitive) in the SCOPE section body**. Fix by adding a line: `Scope nouns, each delivered and accepted: <all nouns comma-separated>.`
- **GS-7 TRANSLATION-HOLE:** every `--nouns` item must ALSO appear in the criteria section body. Fix by adding one bullet per noun in ACCEPTANCE CRITERIA (bold the noun, attach its evidence token).
- **GS-4 TEST-SHAPE-DRIFT:** declared ids come from `bun test -t <id>` / `-t <id>` / `test.*-t <id>` plus `DT<n>` tokens, compared against files in `<root>/tests/`. Skipped when `tests/` does not exist yet — post-implementation it gates for real: only declare ids you implement.
- **GS-5 BATTERY-AS-SOLE-EVIDENCE:** a `battery` / `pass / 0 fail` line needs a liveness line (see GS-1) in the same criteria section.
- **GS-6:** only gates when a COMPLETION CHECKLIST section exists; its rows must contain a liveness word.
- **GS-8 CLASS-BY-FILENAME:** header must contain `HONEST_CLASS …`, `class: …`, or `type: system|library|…` within the first 20 lines.

## Interop with the goal-prompt validator

Goal pins validated by `~/.omp/agent/skills/goal-prompt/scripts/validate-goal-prompt.py` accept `#`-prefixed slots. A pin authored with **bare** section words passes the goal validator but makes spec-audit extract empty sections. Prefix every heading (`# GOAL`, `# SCOPE`, `# ACCEPTANCE CRITERIA`, …) and BOTH gates pass in one document:

```text
goal validator: PASS (N lines, 7/7 slots, no placeholders)
spec-audit generic: VERDICT:APPROVED (fail=0)
```

## Order of operations for any gated artifact

1. Write the doc with `#`-prefixed headings, a literal noun line in SCOPE, noun bullets in ACCEPTANCE CRITERIA, and one process-artifact line there.
2. Run the artifact's own validator first (design-blueprint `validator.py`, goal-prompt `validate-goal-prompt.py`).
3. Run `spec-audit-generic.ts` directly with explicit `--nouns`; read the per-gate lines.
4. Re-run through the `spec-audit` tool for the sanctioned verdict line.
5. A rejection is a document fix — repair the named section, never argue with the gate.

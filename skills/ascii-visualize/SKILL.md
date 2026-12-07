---
name: ascii-visualize
description: Use when explaining code shape in chat, docs, or markdown — pseudocode blocks for control flow without braces, diff-shape blocks for what-changes against surviving context — under the ascii-diagrams 76-col box law with caps disclosed as shown=N.
---

# ASCII Visualize — Pseudocode Plus Diff Shape

## Overview

Two formats for code explanation. Pseudocode shows
control shape with no braces. Diff-shape shows what
changes against surviving context. Both obey the
ascii-diagrams box law: box chars only, lines 76 or
fewer, counted borders, arrows land on borders.

## When to Use

- Pseudocode: control flow a reader must scan fast
- Diff-shape: a change a reviewer must verify fast
- New shape with no prior text: boxed pseudocode
- Edit to live code: diff-shape with context lines

**When NOT to use:** full source dumps, API refs,
call graphs — those belong to ascii-graph or code.

## Box Law (inherited verbatim)

1. Box chars ONLY. Never plain ASCII boxes.
2. Every line 76 cols or fewer. Split, never squeeze.
3. Exact padding: right border at one column per box.
4. Arrows land on borders or junctions, never air.
5. No floating labels. No stray chars. No emoji.
6. Caps ALWAYS disclosed: shown=N total=M capped=K.

## Format 1 — Pseudocode

Condition-as-line. 2-space indent per depth. Words
for branches. No braces. No semicolons. Box it.

```
┌────────────────────────────┐
│ on(save)                   │
│   if unchanged             │
│     return cached          │
│   if invalid               │
│     return error           │
│   persist then ack         │
└────────────────────────────┘
```

Rules: one step per line. Condition names the test.
Body indented 2 spaces. Box width from longest row.
Keep verbs short so rows stay under 76 cols.

## Format 2 — Diff Shape

Plus rows are new. Context rows survive unchanged.
Minus rows are removed. Whole-block rule below.

```
┌────────────────────────────┐
│   expandSkillMention       │
│ + list ascii-graph first   │
│ + list ascii-visualize     │
│ - navigateToSession        │
│   keep surrounding loader  │
└────────────────────────────┘
```

Rules: prefix column is one char wide: space, plus,
minus. Context lines carry a leading space. Removed
rows keep their old text so reviewers see the cut.

## Whole-Block Rule

When ownership or order matters, show the whole
block, not a fragment. A two-line hunk that moves a
guard above a write hides the hazard — paste the full
guard plus write plus ack so order is visible.

## Selection Rule

Diff when the point is WHAT CHANGES. Boxed plain
form when the shape is NEW. If the reader holds the
old text, diff-shape wins. If there is no old text,
pseudocode wins. Never diff-shape a brand-new shape.

## Emission Surface 1 — CODE_REVIEW Fix

Fix sections carry a diff-shape block with file:line
above the box and a caps line when hunks are cut.
Reviewers verify plus rows against the cited lines.

## Emission Surface 2 — L2 FR Mechanism

FR mechanism blocks carry boxed pseudocode showing
the steps in order. Inputs top, outputs bottom. The
box width fits the longest step row, never wider.

## Emission Surface 3 — Wave Verdicts

Per-hunk verdicts carry a diff-shape block per hunk
with the verdict line under the box. Cut hunks cite
shown=N total=M capped=K so scope stays honest.

## Caps Disclosure Law

A cut fixture ends with shown=N total=M capped=K.
Count drawn rows versus source rows. An undisclosed
cut is a lie. Cite the counting method used.

## Self-Check (before sending a visual)

- [ ] Every line 76 cols or fewer, cited per fixture
- [ ] Box borders share one right column, cited
- [ ] Plus/minus column aligned on every diff row
- [ ] Indent is 2 spaces per depth, no braces
- [ ] Whole block shown where order matters
- [ ] Caps line present on any truncated visual
- [ ] No plain ASCII boxes, no emoji, no fullwidth

## Templates

See templates.md for golden fixtures: pseudocode,
diff-shape, whole-block, capped visual, FR block.
Copy a fixture, swap rows, keep borders counted.

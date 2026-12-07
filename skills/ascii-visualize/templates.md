# ASCII Visualize — Golden Fixtures

Copy a fixture, swap rows, keep borders counted.
All lines 76 cols or fewer. Ruler notes cite cols.

## 1. Pseudocode (branch shape)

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

Ruler pass: right border col 30 on all box
lines, deepest indent 4 spaces, max row 28.
shown=6 total=6 capped=0 — full shape shown.

## 2. Diff Shape (what changes)

```
┌────────────────────────────┐
│   expandSkillMention       │
│ + list ascii-graph first   │
│ + list ascii-visualize     │
│ - navigateToSession        │
│   keep surrounding loader  │
└────────────────────────────┘
```

Ruler pass: right border col 30, prefix col 1
wide, longest row 28 cols. Plus rows are new.
shown=5 total=5 capped=0 — full hunk shown.

## 3. Whole-Block (order matters)

```
┌────────────────────────────┐
│ on(submit)                 │
│   guard valid session      │
│   write prompt file first  │
│   dispatch wave second     │
│   ack only after dispatch  │
└────────────────────────────┘
```

Ruler pass: right border col 30, guard row kept
with write plus dispatch so order is visible.
shown=5 total=5 capped=0 — nothing cut.

## 4. Capped Visual (disclosure demo)

```
┌────────────────────────────┐
│ on(batch)                  │
│   validate 40 FR rows      │
│   emit first 2 rows        │
│   + 38 rows cut            │
│   shown=2 total=40 capped=1│
└────────────────────────────┘
```

Ruler pass: right border col 30, disclosure row
28 wide with shown=2 total=40 capped=1 cited.
shown=2 total=40 capped=1 — cut disclosed.

## 5. FR Mechanism Block (L2 surface)

```
┌────────────────────────────┐
│ FR-12 pseudocode           │
│   read ripwire edges       │
│   walk AST second source   │
│   render tree in 76 cols   │
│   disclose shown=N counts  │
└────────────────────────────┘
```

Ruler pass: right border col 30, title row plus
4 step rows, each 2-space indented under title.
shown=5 total=5 capped=0 — full mechanism.

## 6. Wave-Verdict Hunk (review surface)

```
┌────────────────────────────┐
│   keep loader channel      │
│ + carry promptFile bytes   │
│ - inline prompt paste      │
│   verdict: CONFORMANT      │
└────────────────────────────┘
```

Ruler pass: right border col 30, verdict row is
context inside the box, not a floating label.
shown=4 total=4 capped=0 — full hunk shown.

## Checklist (per fixture)

1. Width 76 or fewer. 2. Widest row first.
3. Pad rows to it. 4. Count right-border col.
5. Prefix col aligned. 6. Caps line cited.

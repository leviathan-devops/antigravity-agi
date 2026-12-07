---
name: ascii-diagrams
description: Use when drawing or rendering ASCII box-drawing diagrams in chat, docs, or markdown — flowcharts, architecture, topology, sequence, state-machine, or data-flow diagrams that must render cleanly in monospace terminals without wrapped lines, misaligned borders, overflowing text, or stray characters. Also use when a previously drawn diagram was rejected for ugly rendering.
---

# ASCII Diagrams — Box-Drawing Style

## Overview

A diagram must survive monospace rendering: every border aligns at the same column, nothing wraps, nothing overflows. The canonical style is **box-drawing characters with exactly-padded borders** (┌ ┐ └ ┘ │ ─ ├ ┤ ┬ ┴ ┼) and **short lines (≤ 76 chars)**. This style was approved verbatim by the operator after two rejected attempts; the anti-patterns below are those exact rejections.

**Core principle: every line of a box is the same length — the right border `│` sits at the same column on every content line, and the top/bottom borders are the same length as the content width.**

## When to Use

- Architecture / system topology diagrams
- Component-internals diagrams
- Delivery-chain / pipeline diagrams
- State machines (states + transition table)
- Sequence diagrams (swimlanes)
- Data-flow cycles
- Any diagram rendered in chat or a terminal where wrapping would destroy it

**When NOT to use:** simple lists (use tables), code examples (use code blocks), linear instructions (use numbered lists), decision trees with many branches (use markdown lists).

## Golden Rules (the recipe — output must match this shape)

1. **Box-drawing characters ONLY.** Never plain ASCII boxes (`+--+`, `|`, `->`). Plain ASCII was explicitly rejected ("even worse what the fuck").
2. **Every line ≤ 76 characters total.** Wider lines wrap in terminals and shatter the borders.
3. **Exact border padding.** Every content line inside a box = `│` + content + padding + `│`, where the content field is the SAME width for every line of that box.
4. **Inner boxes never crossed.** When a box contains nested boxes, text inside an inner box must never extend past that inner box's right border.
5. **Arrows align to box centers.** A `▼`/`▲`/`──►` column must line up with the center column of the box it connects to.
6. **Junctions are explicit.** Use ├ ┤ ┬ ┴ ┼ where flows split or merge; never let arrows visually cross a border.
7. **Small boxes.** Target box width 22–40 chars, hard max 60. Big boxes invite misalignment.
8. **No stray characters.** Nothing after the right border (no doubled `│  │` remnants), no trailing garbage.
9. **No fullwidth/emoji glyphs in flow lines.** `◄──`/`──►`/`▼`/`▲` are fine; 🎯📦 are not.
10. **Layers over spaghetti.** Prefer stacked layers with vertical flow over crossing arrows.

## Construction Method (count-based, do this in order)

1. **Pick the max width first** (≤ 76, typically 60–72).
2. **Write the widest content line first.** That defines the box width. Pad every other line to exactly that width.
3. **Count per line.** The right border must be at the same column on every line — count, don't eyeball.
4. **Nested boxes:** build each inner box at a fixed width (e.g. 24, 30, 34), then pad the outer box to its widest row.
5. **Borders:** the `─` run of a top border must equal the content width exactly.
6. **Verify with a ruler pass:** scan every line's ending column; any line whose border lands elsewhere = off-by-one bug (the operator's final remaining complaint was "off by 1 char" — eliminate it).

## Anti-Patterns (RED evidence — every one of these was rejected)

| Anti-pattern | Why it failed | Fix |
|---|---|---|
| Wide nested boxes (> 90 chars) | Terminal wrap shattered the borders mid-diagram | Keep ≤ 76; split the diagram into layers |
| Text overflowing the right border | Content ran past `│`, unreadable | Pad every content line to the exact width |
| Stray doubled borders (`│  │`) at line ends | Noise, looked broken | Delete anything right of the border |
| Mixed box widths in one row | Junctions didn't line up | One width per row; pad to the widest |
| Plain ASCII boxes (`+--+` / `\|` / `->`) | Rejected outright | Box-drawing only |
| Off-by-one borders (one line 1 char short/long) | "basically perfect... off by 1 char" — the last remaining defect | Count every line before sending |
| Arrows pointing at empty space | Flow unclear | Align arrow columns with box centers |
| Trailing text after an arrow with no target | Dangling labels | Place labels inside boxes or on dedicated lines |
| Dangling connector after an arrow (`──►│`) | Stray `│` left hanging at the end of an arrow row | Every `│`/`▼`/`▲`/`──►` must terminate at a box border or a junction; nothing hangs |
| Bare junction runs with no box (`┴───────┴`, `├────┤` floating) | Looks like a broken box; readers can't tell where the flow goes | Junctions only exist BETWEEN two box borders — a `┴`/`┴`/`├`/`┤` row must have a box above and below it |
| Floating labels (text on its own line with no connector) | Unattached words | Labels attach to a box (`│ label │`) or sit on the arrow row itself |
| Dishonest self-check (claiming ✓ with fake columns) | The checklist exists to catch defects; faking it defeats it | Every ✓ must cite the actual column or width number; if you cannot cite it, it is ✗ — fix the diagram |

## Self-Check Checklist (before sending a diagram)

- [ ] Every line ≤ 76 chars
- [ ] Every box: all content lines identical length; top/bottom borders match content width
- [ ] No text crosses an inner box's right border
- [ ] No stray characters after any border
- [ ] Every `│`/`▼`/`▲`/`──►` terminates at a box border or a junction — nothing dangles
- [ ] No bare junction runs (`┴───┴`, `├───┤`) without a box above and below
- [ ] No floating labels — every label sits inside a box or on the arrow row
- [ ] Arrow columns align with the centers of the boxes they connect
- [ ] No tabs, no fullwidth glyphs, no plain-ASCII boxes
- [ ] Every self-check ✓ cites a real number (column or width) — unverifiable = ✗

## Quick Reference

| Shape | Recipe |
|---|---|
| Single box | `┌───┐` / `│ X │` / `└───┘` (border = width of content + 2) |
| Nested box | outer box padded to the widest inner row; inner borders never crossed |
| Vertical flow | `│` column centered under the box; `▼` between boxes |
| Horizontal flow | `──►` at the box's vertical center row |
| Junction | `├──┬──┤` / `├──┴──┤` / `┼` at crossings |
| Sequence swimlane | one fixed-width column per actor; `│` separators; arrows on their own rows |
| State machine | boxes for states; `▼`/`──►` for events; label events on the arrow row |

## Templates

See `templates.md` for the approved template gallery (topology, internals, delivery chain, state machine, sequence, pipeline, cycle). Copy a template, then adjust content — do not freehand the borders.

## Common Mistakes

1. **Freehanding borders without counting** — always build from the widest line outward.
2. **Reusing a wide diagram from an editor** — editors don't wrap; terminals do. Re-check width.
3. **Mixing 4-space and 2-space indents** — pick one column for the diagram's left edge and keep it.
4. **Putting long sentences inside boxes** — boxes hold short labels; details go below the diagram.
5. **Skipping the ruler pass** — the off-by-one is invisible until the terminal wraps or the border visibly staggers. Count.

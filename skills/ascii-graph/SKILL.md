---
name: ascii-graph
description: Use when rendering call trees, component trees, or file trees in chat, docs, or markdown — caller to callee chains from ripwire graph edges, component hierarchies with file paths and state hooks, file trees with responsibility comments — all in box-drawing style under the ascii-diagrams 76-col law.
---

# ASCII Graph — Trees From Graph Edges

## Overview

Trees render graph edges for readers. Sources are
ripwire edge rows plus the ts-compiler-api AST walk.
Format law is ascii-diagrams verbatim: box chars only,
every line 76 cols or fewer, counted borders, arrows
land on borders, caps always disclosed as shown=N.

## When to Use

- Call tree: caller to callee chains from ripwire
- Component tree: UI hierarchy with files + hooks
- File tree: directory shape with responsibility notes
- Any edge list that prose would flatten or hide

**When NOT to use:** flowcharts, state machines,
sequence swimlanes — those stay in ascii-diagrams.

## Box Law (inherited verbatim)

1. Box chars ONLY. Never plain ASCII boxes.
2. Every line 76 cols or fewer. Split, never squeeze.
3. Exact padding: right border at one column per box.
4. Inner text never crosses an inner right border.
5. Every arrow ends at a box border or junction.
6. Junctions only between two box borders.
7. No floating labels. No stray chars. No emoji.
8. Caps ALWAYS disclosed: shown=N total=M capped=K.

## Format 1 — Call Tree

2-space indent per depth. Child line names the edge:
caller edge leads to callee. Ambiguous edges carry ~.
Box the root. List children under it as indented rows.

```
┌────────────────────────┐
│ submitForm             │
│ src/ui/form.ts:41      │
└───────────┬────────────┘
            │
            ▼
  createSession
  src/core/session.ts:12
    persistPrompt
    src/store/db.ts:88 ~
```

Rules: root boxed with file:line. Each depth adds
2 spaces. Suffix ~ marks ripwire ambiguous edges.
One call per line. No line over 76 cols.

## Format 2 — Component Tree

Components boxed with file path row, hooks row, then
children indented. Module boundary is a ┬ row.

```
┌──────────────────────────────┐
│ <SessionPage>                │
│ app/session/page.tsx         │
│ hooks: useSessionEvents()    │
└──────────────┬───────────────┘
               │
       ┌───────┴────────┐
       ▼                ▼
┌─────────────┐  ┌─────────────┐
│ <Toolbar>   │  │ <RunBtn>    │
│ ui/bar.tsx  │  │ ui/btn.tsx  │
└─────────────┘  └─────────────┘
```

Rules: one box per component. Path row second.
Hooks row third. Children fanned with ┬ juniper row
between parent border and child boxes.

## Format 3 — File Tree

Boxed root dir. Rows use branch glyphs with a short
responsibility comment per file. Keep comments brief.

```
┌──────────────────────────────┐
│ src/warheads/                │
├──────────────────────────────┤
│ ├─ graph.ts  edge rows       │
│ ├─ walk.ts   AST walk        │
│ └─ caps.ts   shown=N marks   │
└──────────────────────────────┘
```

Rules: root dir boxed. ├─ / └─ rows only. Comment
is 2-4 words. Wrap long paths before the comment.

## Legend (ripwire port)

| Mark | Meaning |
|---|---|
| fn | function symbol row |
| cls | class symbol row |
| var | variable symbol row |
| ──► | tested edge, hop verified |
| ──~► | ambiguous edge, needs review |
| ~ suffix | edge in ambiguous= count |
| shown=N | nodes drawn of total=M |

Dashed or ~ always means ambiguous. Never use ~
for decoration. Every ~ traces to a ripwire amb row.

## Data-Source Contracts

Ripwire edge rows carry sigs[] entries with fields
name, file, line, cx, amp, rank. Hops[] carries the
caller to callee pairs plus hop_tested flags. Caps
carry shown, total, capped counts for disclosure.
Header files=/symbols=/edges=/ambiguous= is cited
when ~ appears so readers can audit the ambiguity.

The ts-compiler-api walk in src/warheads/ exposes
program.ts exports used as the second source. The
skill reads that walk output. It never edits it.

## 76-Col Layering Rules for Wide Trees

1. One layer per box stack. Never squeeze columns.
2. Split wide fan-out into two stacked layers.
3. Repeat the parent label atop each split layer.
4. Each layer ends with its own caps disclosure.
5. Arrows run vertical between layers, never cross.

See templates.md fixture 5 for a layer-split tree
where fan-out of 4 becomes two layers of 2 boxes.

## Caps Disclosure Law

Every truncated tree ends with a disclosure line:
shown=N total=M capped=K. An undisclosed cut is a
lie. Copy the counts from ripwire caps or count the
drawn nodes by hand and cite the method used.

## Self-Check (before sending a tree)

- [ ] Every line 76 cols or fewer, cited per fixture
- [ ] Box borders share one right column, cited
- [ ] Arrows end at borders or junctions, none dangle
- [ ] ~ marks only ripwire-ambiguous edges, cited
- [ ] Caps line present on any truncated tree
- [ ] No plain ASCII boxes, no emoji, no fullwidth
- [ ] Source rows cite file:line for every node

## Templates

See templates.md for golden fixtures: call tree,
component tree, file tree, capped tree, layer split.
Copy a fixture, swap labels, keep borders counted.

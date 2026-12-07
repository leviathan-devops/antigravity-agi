# ASCII Graph — Golden Fixtures

Copy a fixture, swap labels, keep borders counted.
All lines 76 cols or fewer. Ruler notes cite cols.

## 1. Call Tree (tested chain)

```
┌──────────────────────┐
│ submitForm           │
│ src/ui/form.ts:41    │
└──────────┬───────────┘
           │
           ▼
  createSession
  src/core/session.ts:12
    persistPrompt
    src/store/db.ts:88
```

Ruler pass: top border 24 dashes, right border
col 25 on lines 1-4, longest child line 24 cols.
shown=3 total=3 capped=0 — full chain, no cut.

## 2. Component Tree (files + hooks)

```
┌────────────────────────────┐
│ <SessionPage>              │
│ app/session/page.tsx       │
│ hooks: useSessionEvents()  │
└─────────────┬──────────────┘
              │
      ┌───────┴───────┐
      ▼               ▼
┌───────────┐   ┌───────────┐
│ <Toolbar> │   │ <RunBtn>  │
│ ui/bar.ts │   │ ui/btn.ts │
└───────────┘   └───────────┘
```

Ruler pass: parent right border col 31, child
boxes width 13 each, fan row 17 cols wide.
shown=3 total=3 capped=0 — nothing truncated.

## 3. File Tree (responsibility notes)

```
┌────────────────────────────┐
│ src/warheads/              │
├────────────────────────────┤
│ ├─ graph.ts  edge rows     │
│ ├─ walk.ts   AST walk      │
│ └─ caps.ts   cap marks     │
└────────────────────────────┘
```

Ruler pass: outer right border col 30 on all
box lines, inner rows padded to width 28.
shown=3 total=3 capped=0 — full listing.

## 4. Capped Tree (disclosure demo)

```
┌──────────────────────┐
│ handleSave           │
│ src/ui/save.ts:7     │
└──────────┬───────────┘
           │
           ▼
  validateInput
  src/ui/valid.ts:3
    + 38 more callees cut
    shown=2 total=40 capped=1
```

Ruler pass: box right border col 25, longest
indented line 26 cols, disclosure line 26 cols.
shown=2 total=40 capped=1 — cut disclosed.

## 5. Layer-Split Tree (wide fan-out)

Layer 1 of 2 — parent repeated per split rule:

```
┌──────────────────────┐
│ <SessionPage>        │
│ app/session/page.tsx │
└───────┬──────────────┘
        │
  ┌─────┴─────┐
  ▼           ▼
┌───────┐ ┌───────┐
│ <A>   │ │ <B>   │
│ a.tsx │ │ b.tsx │
└───────┘ └───────┘
```

Layer 2 of 2 — same parent, remaining children:

```
┌──────────────────────┐
│ <SessionPage> (ctd)  │
│ app/session/page.tsx │
└───────┬──────────────┘
        │
  ┌─────┴─────┐
  ▼           ▼
┌───────┐ ┌───────┐
│ <C>   │ │ <D>   │
│ c.tsx │ │ d.tsx │
└───────┘ └───────┘
```

Ruler pass: each layer 21 cols max, parent box
right border col 25, child boxes width 9 each.
shown=5 total=5 capped=0 across both layers.
Split by layer, never squeezed — 76-col law held.

## 6. Ambiguous Edge Tree (~ marking)

```
┌──────────────────────┐
│ dispatch             │
│ src/core/run.ts:55   │
└──────────┬───────────┘
           │
           ▼
  resolveAgent ~
  src/core/agents.ts:21 ~
  ripwire ambiguous=221
```

Ruler pass: box right border col 25, ~ suffix
on both node lines, header count cited below.
shown=2 total=2 capped=0 — ambiguity disclosed.

## Checklist (per fixture)

1. Width 76 or fewer. 2. Widest row first.
3. Pad rows to it. 4. Count right-border col.
5. Arrows land on borders. 6. Caps line cited.

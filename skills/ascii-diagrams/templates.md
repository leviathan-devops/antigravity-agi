# ASCII Diagrams — Approved Template Gallery

These templates are the exact style that passed operator review (2026-08-01). Copy a template, replace the labels, keep the borders. All widths ≤ 76.

## 1. Single Box

```
┌──────────────────────────┐
│  [LABEL]  description    │
│  detail line 2           │
└──────────────────────────┘
```

## 2. Nested Container (topology layer)

```
┌────────────────────────────────────────────────┐
│  LAYER NAME                                    │
│                                                │
│   ┌──────────────────────────────────────┐     │
│   │  [INNER]  label                       │     │
│   │                                      │     │
│   └───────────▲──────────────────────────┘     │
│               │                               │
│   connection label                            │
│               │                               │
│   ┌───────────┴──────────────────────────┐     │
│   │  [INNER 2]                           │     │
│   └──────────────────────────────────────┘     │
└────────────────────────────────────────────────┘
```

## 3. Component Internals (side inputs feeding a pipeline)

```
                          ┌───────────────────────┐
                          │        MODULE          │
  input-a ───────────────►│  ┌──────────────┐      │
                          │  │  STEP 1      │      │
  input-b ───────────────►│  └──────┬───────┘      │
                          │         │              │
                          │         ▼              │
                          │  ┌──────────────┐      │
                          │  │  STEP 2      │      │
                          │  └──────┬───────┘      │
                          │         │              │
                          │  ┌──────▼───────┐      │
                          │  │   OUTPUT     │      │
                          │  └──────────────┘      │
                          └───────────────────────┘
```

## 4. Delivery Chain (3-column)

```
┌────────────┐      ┌──────────────┐      ┌──────────┐
│   LEFT     │      │    MIDDLE    │      │   RIGHT  │
└─────┬──────┘      └──────┬───────┘      └────┬─────┘
      │                    │                   │
      │  call()           │                   │
      ├───────────────────►│                   │
      │  payload          │  action           │
      │                    ├──────────────────►│
      │                    │                   │  result
      │  ack              │                   │
      │◄───────────────────┤                   │
```

## 5. State Machine

```
   ┌───────────┐    event (guard)     ┌───────────────┐
   │  STATE A  │ ───────────────────► │   STATE B     │◄──────────┐
   └───────────┘                      └───────┬───────┘           │
                                              │                   │
                               event / guard  │   event           │
                                              ▼                   │
                                     ┌───────────────┐            │
                                     │   STATE C     │            │
                                     └───┬───────┬───┘            │
                                         │       │                │
                              event A    │       │  event B       │
                                         ▼       ▼                │
                                ┌───────────┐ ┌───────────────┐   │
                                │ STATE D   │ │  STATE E      │   │
                                │ TERMINAL  │ │  event ───────┼───┘
                                └───────────┘ └───────────────┘
```

## 6. Sequence / Swimlane (actor columns)

```
┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐
│  A     │ │  B     │ │  C     │ │  D     │ │  E     │ │  F     │
└───┬────┘ └───┬────┘ └───┬────┘ └───┬────┘ └───┬────┘ └───┬────┘
    │          │          │          │          │          │
    │  step 1  │          │          │          │          │
    ├─────────►│          │          │          │          │
    │          │  step 2  │          │          │          │
    │          ├─────────►│  obs     │          │          │
    │          │          ├─────────►│  act     │          │
    │          │          │          ├─────────►│          │
    │          │          │          │◄─────────│  result  │
    │          │◄─────────│  event   │          │          │
    │◄─────────│  outcome │          │          │          │
```

## 7. Pipeline (linear)

```
┌────────┐   ┌────────┐   ┌────────┐   ┌────────┐   ┌────────┐
│OBSERVE │──►│ REASON │──►│ VERIFY │──►│  ACT   │──►│ LEARN  │
└────────┘   └────────┘   └────────┘   └────────┘   └────────┘
 watcher      PI loop      quality      write       TencentDB
 sentinels    + detectors  gate         warhead     turns,
 db, /app     prompt/steer PASS|FAIL    + mark_     canon,
                             + evidence verified   warheads
                                  │
                                  ▼
                          ┌──────────────┐
                          │ STATE MACHINE│
                          │ DONE = quiet │
                          └──────────────┘
```

## 8. Split / Merge (junction)

```
        ┌────────────┐
        │  SOURCE    │
        └─────┬──────┘
              │
        ┌─────┼─────┐
        ▼           ▼
  ┌──────────┐ ┌──────────┐
  │ BRANCH 1 │ │ BRANCH 2 │
  └─────┬────┘ └─────┬────┘
        │           │
        └─────┬─────┘
              ▼
        ┌────────────┐
        │   MERGE    │
        └────────────┘
```

## Construction checklist (per diagram)

1. Pick the width (≤ 76). 2. Write the widest row first. 3. Pad every row to it. 4. Count the right-border column on every line. 5. Align arrow columns with box centers. 6. Ruler-pass before sending.

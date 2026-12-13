# JESL TESTING PIPELINE — BUILD CONTEXT (for the next session)

## MISSION
Build a JESL Kernel that script-tests a runtime function from the codebase through the Layer 0→2 progression — unit evaluation, card-level cast, production-shaped cast — as a first-class testing pipeline that does the debugging work BEFORE container deploy. Same architecture as the other two kernels (file-in → machine-out → recursive validation), but the output is a VERDICT ON CODE, not a generated artifact.

## THE LAYER MODEL (what each layer proves — the operator's Layer 0→2 train)

```
LAYER 0 — the evaluator computes (unit truth)
  math-eval / shell-exec runs the focused check (tsc on touched files,
  the target's own vitest file). Proves: the code compiles, the isolated
  function returns the expected value. Catches: syntax errors, type errors,
  wrong computations. Cannot catch: wiring, registry, journal, environment.

LAYER 1 — the card casts (pipeline truth)
  shell-exec runs `bun run cli/main.ts run <proof-card>`; gate asserts
  verdict PASS + exit 0 + journal rows present (INVOKE+VERDICT per node,
  chain intact, .stub count = 0). Proves: schema gate, registry lookup,
  executor batching, journal writes all work for this code path.

LAYER 2 — production shapes (behavioral truth)
  shell-exec re-casts with production-shaped inputs (realistic data volumes,
  hostile types, empty collections, boundary values); gate asserts each
  expected verdict (PASS on golden, documented FAIL on hostile).
  Proves: the machinery handles what production will actually feed it.
```

Each layer GATES the next: Layer 1 never runs on a Layer-0 red; Layer 2 never runs on a Layer-1 red. A red layer stops the pipeline with the failing layer named — the triage starts exactly where the proof stopped.

## WHAT EXISTS (verified, read-first)
- `nodes/shell-exec.ts` — runs commands with timeout (Shell cap). THE layer runner (tsc, vitest, CLI casts all go through it).
- `nodes/gate.ts` — asserts with `path/op/value` against inbound channels. THE per-layer gate.
- `nodes/math-eval.ts` — computes counts/booleans from layer outputs (e.g. `card(failures) == 0`). THE verdict arithmetic.
- `nodes/triplet-writer.ts` — writes the provable claim per layer. THE receipt writer.
- `nodes/file-io.ts` — reads layer outputs back from disk (the journal file, the vitest JSON). THE evidence reader.
- `core/journal.ts verifyChain` — the chain proof. THE tamper check (called via a node or a follow-up cast).
- `jesl/kernels/verify/` — the existing verify stage (6th rocket). READ IT FIRST — the testing pipeline extends its semantics to pre-container layers, it does not replace it.

## THE INPUT SCHEMA (what the kernel consumes)
```jsonc
{ "target": {
    "kind": "node|card|kernel",                 // WHAT is under test
    "path": "nodes/math-eval.ts",               // WHERE it lives
    "entry": "evalInline",                      // the function (for Layer 0)
    "card": "algorithms/wave-a-proof.json",     // the cast path (for Layer 1)
    "productionInputs": [                       // the realistic shapes (for Layer 2)
      { "name": "golden", "vars": {...}, "expect": "PASS" },
      { "name": "hostile-empty", "vars": {...}, "expect": "PASS", "value": 0 },
      { "name": "hostile-type", "vars": {...}, "expect": "FAIL", "token": "CARD_NON_ARRAY" }
    ]
} }
```

## THE BUILD SHAPE
```
gate(validate the target spec: kind + path exist)
  → shell-exec(Layer 0: tsc on touched files + the focused vitest file)
  → gate(assert Layer 0 green: exit 0 + the pass counts)
  → shell-exec(Layer 1: cast the proof card via CLI)
  → gate(assert verdict PASS + journal rows present + .stub count 0)
  → shell-exec × N(Layer 2: cast with each production input)
  → gate(assert each expected verdict)
  → triplet(the receipt: "<target> proven through layers 0-2")
  → journal-sink
```

## OPEN QUESTIONS (operator optimizes the design)
1. **Layer definitions: inline in the card config, or a separate spec file?** (Recommendation: the input schema above lives in the card's `vars` — self-contained, no extra file to lose. The DPL1 §5.4 kernel layout already allows it.)
2. **Stopping rule: fail-fast at first red, or run all layers and report?** (Recommendation: fail-fast — a red Layer 0 makes Layer 1 meaningless; the triage starts where the proof stopped. Rationale: faster signal, cheaper runs.)
3. **Relationship to `jesl/kernels/verify/`:** extend it, wrap it, or sibling? (Recommendation: SIBLING — verify/ proves artifacts post-hoc; testing-pipeline proves code pre-container. Different inputs, different triggers, shared journal semantics. Never merge distinct triggers into one kernel.)

## GATES (same 5-gate ladder)
- tsc 0 · battery green (zero regressions) · the pipeline proves ITSELF first (self-hosting: cast the testing-pipeline against a known-good target → PASS, against a known-broken target → the documented FAIL) · container scenarios per KERNEL_TESTING_DPL1_SPEC §7 · the 3-kernel suite runs green end-to-end.

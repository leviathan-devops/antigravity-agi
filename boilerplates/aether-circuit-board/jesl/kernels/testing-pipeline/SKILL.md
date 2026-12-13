# TESTING-PIPELINE — SKILL CARD

> The JESL testing machine: proves a target through Layer 0 (evaluator truth)
> → Layer 1 (cast truth) → Layer 2 (behavioral truth) as ONE journaled cast.
> Every test run leaves a hash-chained journal — the receipt IS the run.

## What this kernel does

Casts `workflow.json` with a fixture's layer commands and gates each layer:

```
L0 shell-exec  (tsc + focused vitest via shell)  → l0gate (exitCode == 0)
L1 shell-exec  (cast a known-good card via CLI)   → l1gate (stdout is PASS-json)
L2 shell-exec  (production-shaped cast via CLI)   → l2gate (stdout is PASS-json)
→ receipt (triplet-writer: the execution RECORD) → sink (journal-sink)
```

Node surface: seed, holder, l0, l0gate, l1, l1gate, l2, l2gate, receipt, sink
(10 nodes → 20 journal rows: INVOKE+VERDICT per node).

## Inputs

Cast with a fixture vars file:

```
bun run cli/main.ts run kernels/testing-pipeline/workflow.json \
  --in kernels/testing-pipeline/fixtures/<key>.json
```

| var/key | type | required | meaning |
|---|---|---|---|
| `cmd` | string | yes | Layer-0 shell command (read by node `l0` through its inbound channel) |
| `command` | string | yes | Layer-1 shell command (read by node `l1`) |
| `input` | string | yes | Layer-2 shell command (read by node `l2`) |
| `target` | object | no | the documented target (§7.3 shape: kind/path/entry/focusedTest/card/productionInputs) — carried for the record, not executed |

The three command keys are the shell-exec inbound keys (`nodes/shell-exec.ts`:
`cfg.cmd ?? cfg.command ?? inbound.cmd/command/input`). The card sets NO
`cfg.cmd` — the fixture IS the command source.

### The vars-injection law (why node `holder` exists)

The executor seeds channels from `--in` vars BEFORE any node fires, and a node
reads a channel's CURRENT value when it fires (`core/executor.ts`). A channel
with an edge from a firing node gets OVERWRITTEN by that node's outputs —
so a fixture value survives only if no node writes its channel before the
consumer reads it. `holder` is that guarantee: it requires `gate.seed`
(written by `seed` in batch 1), so it fires in batch 2 — AFTER `l0`/`l1`/`l2`
consumed the fixture commands in batch 1 — and its late writes land where
nothing reads them. Batch order (deterministic, verified by repeated casts):

```
batch 1: seed, l0, l1, l2      (execs read fixture cmds)
batch 2: holder, l0gate, l1gate, l2gate
batch 3: receipt               (needs all three gate channels)
batch 4: sink
```

One channel, one writer, one reader: `cmd`/`command`/`input` ← holder only;
`exitCode` ← l0 only; `output` ← l1 only; `stdout` ← l2 only. (`output` is
ABSENT on shell-exec failure, so a red L1 publishes the `{ok:1}` fallback and
the gate anchor reads `actual=[object Object]` — that IS the signal: L1 exited
nonzero, `output` was never published, read the L1 stderr bytes for the token.)
Never share a via between two writers — the last write wins and the gate reads
a coin flip (this exact race was caught red-handed during the build: l1gate
flipped verdicts across identical runs while sharing `stdout` with l2).

## Outputs

| field | meaning |
|---|---|
| verdict | PASS / FAIL (+ exit 0 / 1; refusals exit 2 with a frozen token) |
| evidence | per-node {pattern, state, anchor} rows; the FAILING gate's anchor names the layer (`l0gate:$.exitCode expected=0 actual=2`) |
| rows | 20 journal rows (INVOKE+VERDICT × 10), hash-chained — `verifyChain` recomputes every `self` |

## When to run

Any code change claiming behavior, BEFORE container: prove it through L0–2
here first. `proof.ts` (this kernel's self-hosting proof) runs on every gate.

## What PASS looks like

```
bun run cli/main.ts run kernels/testing-pipeline/workflow.json \
  --in kernels/testing-pipeline/fixtures/golden-node.json
→ verdict PASS, exit 0, 20 rows, zero `.stub` patterns, chain verifies.
```

```
bun run kernels/testing-pipeline/proof.ts
→ exit 0 + the 6-row table (golden-pass, broken-layer0, brokencard-layer1,
  hostile-token, hostileempty-pass, chain-tamper) + every produced journal
  chain-verified from REAL bytes on disk.
```

## Fixtures (cast with --in fixtures/<key>.json)

| key | commands | expected |
|---|---|---|
| golden-node | L0: project tsc + focused vitest · L1: scope-check casts green · L2: demo-guard casts green | PASS + exit 0 |
| broken-type | L0: tsc on an inline-generated type-broken file (`/tmp/est-broken-target.ts`) → REAL exit 2 | FAIL + exit 1, `l0gate` anchor names `$.exitCode` |
| broken-card | L1: casts this very vars file AS a card → decode refuses | FAIL + exit 1, `[JESL UNKNOWN-NODE]` in L1 stderr |
| hostile-empty | L2: casts demo-guard with an EMPTY vars file (`{}`) | PASS + exit 0 (vacuous law) |
| hostile-type | L2: casts this very vars file AS a card → decode refuses | FAIL + exit 1, `[JESL UNKNOWN-NODE]` in L2 stderr |

## Graph

- seed → holder (via `gate.seed`)
- holder → l0 (via `cmd`) · holder → l1 (via `command`) · holder → l2 (via `input`)
- l0 → l0gate (via `exitCode`)
- l1 → l1gate (via `output`)
- l2 → l2gate (via `stdout`)
- l0gate → receipt (via `gate.l0gate`) · l1gate → receipt (via `gate.l1gate`) · l2gate → receipt (via `gate.l2gate`)
- receipt → sink (via `data`)

## What FAIL looks like

- A red layer fails its gate: the anchor carries `expected=` vs `actual=` and
  the node id carries the layer (`l0gate` = Layer 0, `l1gate` = Layer 1,
  `l2gate` = Layer 2). Triage starts exactly where the proof stopped.
- A schema-less file cast as a card refuses BEFORE any journal write:
  `[JESL UNKNOWN-NODE]`, exit 2 inside the layer, kernel exit 1.
- The `receipt` triplet (`testing-pipeline.receipt/RECORDED`) is an execution
  RECORD, not a claim — it fires on FAIL runs too. The VERDICT lives in the
  rows (any FAIL → run FAIL), never in the triplet. Read rows, not strings.

## The vacuous/hostile laws

- EMPTY inputs (empty vars, empty collections) PASS unless a contract says
  otherwise — `hostile-empty` proves the pipeline does not choke on `{}`.
- HOSTILE types fail LOUD with the NAMED token: whatever the real refusal
  carries (`[JESL UNKNOWN-NODE]` here) is documented in the fixture and
  asserted from the layer's stderr bytes in `proof.ts` — never typed by hand.
- A tampered journal verifies FALSE: `proof.ts` flips one evidence byte and
  demands `verifyChain === false` (and `true` untampered — both directions,
  or the check is theater).

## Known deviation (fail-fast is verdict-level)

NN-10 asks that a red Layer 0 PREVENT Layer-1 execution (zero L1 rows). This
executor fires every node whose channels are written and writes outbound
channels UNCONDITIONALLY (`core/executor.ts:213-221`) — a FAIL verdict still
publishes its channels, so downstream nodes still fire. Fail-fast here is
therefore VERDICT-level: the run exits 1, the failing layer is named in its
gate anchor, and the journal shows exactly which downstream layers ran green
beside the red one. `proof.ts` records the L1 row count as a WITNESS, never
as an absence it cannot produce. True execution-level starvation needs an
executor change (conditional publish on FAIL) — out of scope for this kernel.

## Adversarial map (what proof.ts attacks)

| attack | where | demand |
|---|---|---|
| real type error | broken-type L0 | exit 1 + layer-0 anchor |
| schema-less file as card | broken-card L1, hostile-type L2 | exit 1 + frozen token in stderr bytes |
| empty vars `{}` | hostile-empty L2 | exit 0 (no choke) |
| forged journal byte | chain-tamper row | `verifyChain === false` |
| unparsable CLI stdout / missing CLI / spawn kill | every `castCard` error path | FAIL ROW with the cause in `detail`, never a throw |

_neo: testing-pipeline · trident-workflow-v1 · receipt-is-the-run_

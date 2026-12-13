# KERNEL-BUILDER — SKILL CARD

> Master Kernel MK-3: KERNEL-SPEC / blueprint in → complete custom kernel out, tsc-gated, recursively cast, generated-proof green, in ONE card. NO LLM inside.

## Inputs
| var/key | type | required | meaning |
|---|---|---|---|
| blueprint file (path baked into the card's `emit` cmd) | .json | yes | KERNEL-SPEC `{ expectedCount, kernels:[{ name, kind, tier, caps, driver?, description, blueprint, skill }] }` or `{ blueprint: { name, description, nodes, edges, fixtures, skill } }` |

The blueprint path is static in the card's `shell-exec` cmd. To build from a DIFFERENT blueprint: copy `workflow.json`, change the `emit.cmd` path. The golden card emits `kernels/scope-check/` and then runs that kernel's generated proof as node `prove`.

## Outputs
| field | meaning |
|---|---|
| verdict | PASS = kernel emitted + tsc 0 + recursive cast green + generated proof 0; FAIL = refusal or broken generated kernel (exit 1); refusals exit 2 |
| `kernels/<name>/` | workflow.json + schema.ts + driver.ts + proof.ts + SKILL.md + fixtures/*.vars.json |
| receipt triplet | `master-kernel.built / PASS / kernel-builder:mk3-eight-node` |

## When to run
You have a KERNEL-SPEC for a new effect machine and want the complete kernel directory emitted, typechecked, executed, and proven with zero hand-editing.

## What PASS looks like
```
bun run cli/main.ts run kernels/kernel-builder/workflow.json
verdict: PASS · EXIT: 0
batches: [seed] → [emit] → [tsc-gate] → [validate] → [prove] → [assert-sub] → [receipt] → [sink]
```

Eight nodes. `tsc-gate` is `bunx tsc --noEmit` (AUDIT 4a). `validate` is a workflow-machine whose child evidence is real registry patterns, never `executor.invoke` (AUDIT 4b, FIX-1). `prove` is the generated `kernels/scope-check/proof.ts` (AUDIT 4c). `assert-sub` requires `verdict==PASS` AND `exitCode==0`.

## What FAIL looks like
| hostile input | expected |
|---|---|
| blueprint missing name / description / skill | emit exits 2, `{ok:false,error:BLUEPRINT_*}` on stderr → card FAIL |
| unknown node kind / duplicate id / bad edge / detached cycle / missing golden / BRACKET_MISSING | same refusal chain, named error, nothing written |
| valid emit but generated card fails its cast | workflow-machine FAIL → assert-sub FAIL |
| generated proof red | prove shell-exec FAIL → assert-sub FAIL |
| tsc red | tsc-gate FAIL → overall FAIL |

## Script-test
`bun run kernels/kernel-builder/proof.ts` → PASS/FAIL table, exit 0. Covers MK-3 eight-node roster, emission shape (schema/driver/proof), recursive cast (real child evidence + verifyChain), and adversarial refusals including BRACKET_MISSING (each: named error + NOTHING written to disk).

## Requirements for the recursion
The registry must be wired (`import "../nodes/index"` or cast via cli/main.ts) — otherwise child kinds resolve to stubs and sub-runs return `executor.invoke` PASS-lies (FIX-1 law).

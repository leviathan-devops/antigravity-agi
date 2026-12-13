# Plan-Weaver Kernel — THE WAVE PLANNER (W-0 K-KERNEL)

## Fuse
The step between spec cards (I-A) and the dispatch board (I-B). You hand it a cards JSON file (SpecCard[] per §2: target + constraints + fileInventory + acceptance) that the spec→cards compiler emitted. The kernel groups cards into disjoint desks, topo-orders waves interface-first, attaches executable gates from the acceptance rows, and emits the machine-readable wave plan (I-B). Deterministic only — zero model calls, zero bracketed tokens.

## What It Does — The Pipeline (§3.2)
```
cards[] --derive desks (maximal disjoint sets; shared file → R3 FAIL naming desks+file)
        --topo-order waves (interface-first; all desks one wave W-1 unless interface cards lead)
        --attach gates (gate.command = acceptance commands joined; tokens computed from wave id)
        --validate R3/R4/R5 (disjoint · every wave gated · no dangling deps)
        --emit I-B + todo rows (WAVE / DEP-GATE / QC kinds)
        --journal sink (sha256 chain: derive → order → gate → validate → sink)
```

## Launch
```ts
import { runPlanWeaver } from "./kernels/plan-weaver/activities"
import { makeJournal, Journal } from "./core/journal"
import { Effect, Layer } from "effect"

const result = await Effect.runPromise(
  runPlanWeaver("jesl/kernels/plan-weaver/fixtures/cards-happy-single.json", { runId: "planWeaver-demo" })
    .pipe(Effect.provide(Layer.effect(Journal)(makeJournal)))
)
// result.plan.waves.length >= 1
// result.plan.waves[0].desks.length === result.cards.length
// result.plan.waves.every(w => w.gate.command.length > 0 && w.gate.passToken.length > 0)
// result.todos — one WAVE row per wave + one DEP-GATE row per dep + one QC row
// result.runId — the journal run; rows verify chain: prev/self sha256 linked, source workflow/plan-weaver/<node>
```

## Disjoint Law
`assertDisjoint` fails LOUD on any shared file: `exit 2: file <path> shared by <deskA>, <deskB>`. The overlap fixture (`cards-overlap-refusal.json`) MUST refuse with both desk names and the file. A shared file silently planned is SILENT PASS — top severity.

## Gate Law
Waves without gates fail closed: `validateWavePlan` rejects any wave with empty `gate.command` or empty `gate.passToken` (R4, exit 2 + wave id). Every gate token is computed from the data (wave id + acceptance ids) — never fitted, never hardcoded.

## Workflow
`bunx jesl run jesl/kernels/plan-weaver/workflow.json --in jesl/kernels/plan-weaver/fixtures/cards-happy-single.json`
`bunx jesl validate jesl/kernels/plan-weaver/workflow.json` → exit 0

## Laws
- Law α: kernels ARE Effect programs — derive/order/gate/validate/sink run as one Effect pipeline.
- Law K8: loud-fail or clear-pass — overlap/dangling/gateless → structured JeslError with the frozen token + names.
- Law E5: world-touching work in Activity (file read + journal append are the Activities).
- Law K13: registry append-only — workflow kinds are known (`gate`, `journal-sink`, cap-free so the workflow casts green).

## Files
- `workflow.json` — tier-1 plan-weaver graph (derive → validate → emit → sink, deterministic, no generation nodes)
- `activities.ts` — `deriveWavePlan / assertDisjoint / renderTodos / validateWavePlan / runPlanWeaver / PlanWeaverActivity`
- `fixtures/cards-happy-single.json` + `fixtures/cards-happy-coupled.json` — golden I-B inputs (byte-identical emits)
- `fixtures/cards-overlap-refusal.json` — negative fixture (R3 refusal naming desks + file)

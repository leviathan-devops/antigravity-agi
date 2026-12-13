# KERNEL BUILDER — BUILD CONTEXT (as-built 2026-09-09)

## MK WAVES
- MK-1 compileCard → CompiledProgram. Construction ≠ execution. `core/compiler.ts`.
- MK-2 emit writes workflow.json + schema.ts + driver.ts + proof.ts + SKILL.md + fixtures.
- MK-3 eight-node machine: seed → emit → tsc-gate → validate → prove → assert-sub → receipt → sink.
- MK-4 (not this session): one-shot autoresearch + testing-pipeline order cards.

## THE EIGHT-NODE MACHINE (on disk, kernels/kernel-builder/workflow.json)
```
seed (gate)
  → emit (shell-exec: bun run emit.ts <golden-blueprint.json>)
       writes kernels/<name>/{workflow,schema,driver,proof,SKILL,fixtures}
       stdout = WorkflowDoc JSON
  → tsc-gate (shell-exec: bunx tsc --noEmit)          AUDIT 4a
       sequenced by via=stdout; validate also waits via=tscOk
  → validate (workflow-machine, workflowKey:"stdout") AUDIT 4b
       FIX-1: child handles from GLOBAL registry
  → prove (shell-exec: bun run kernels/scope-check/proof.ts)  AUDIT 4c
  → assert-sub (gate: verdict==PASS ∧ exitCode==0)
  → receipt (triplet-writer: master-kernel.built / kernel-builder:mk3-eight-node)
  → sink (journal-sink)
```

Channel law: `via` is a global channel name. emit writes `stdout` once. tsc-gate consumes `stdout` for sequencing and writes `tscOk` (fallback `{ok:1}`). validate requires both `stdout` (the doc) and `tscOk` (tsc finished). prove consumes `verdict`. assert-sub requires `verdict` and prove's `exitCode`.

## REFUSALS (admission, nothing written)
BLUEPRINT_NAME_MISSING/INVALID, NODES_EMPTY, NODE_ID_DUPLICATE, NODE_KIND_UNKNOWN,
EDGE_TO/FROM_UNKNOWN, NODE_UNREACHABLE, GOLDEN_FIXTURE_MISSING, FIXTURE_EXPECT_INVALID,
DRIVER_MISSING_WHEN_LLM, DRIVER_WITHOUT_LLM, KIND_TIER_MISMATCH, BLUEPRINT_KIND_UNKNOWN,
BLUEPRINT_BRACKET_MISSING, BLUEPRINT_NEGATIVE_AT_UNKNOWN, BLUEPRINT_DESCRIPTION_MISSING.

Do not mint a 9th `[JESL …]` token. Host tooling uses plain BLUEPRINT_* codes.

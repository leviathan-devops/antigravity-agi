# SKILL CONVERTER — BUILD CONTEXT (as-built 2026-09-05, for the next session)

## MISSION
Skill .md → E2E JESL machine. PATH B locked (operator 2026-09-05): tier-1 constrained section contract + deterministic zero-model extraction. Ephemeral per cast (the emitted machine persists, the conversion run does not). Shares the builder's emit+validate tail.

## THE AS-BUILT SHAPE
- seed gate (graph head)
- convert (shell-exec: bun run kernels/skill-converter/convert.ts <skill.md>)
  - extractSkill: byte-exact ## MISSION / ## PROCEDURES / ## CONTRACTS + frontmatter name
  - skillToBlueprint: one pipeline node per numbered step (value-chain 1..N, config.note carries the step text as the WORK SLOT), assert-chain gate eq N, receipt triplet skill/<name>.converted, sink
  - emitKernel (imported from kernels/kernel-builder/emit.ts — REAL reuse): validation + directory emission + refusal vocabulary come free
  - prints the workflow doc JSON to STDOUT (CLI entry only; exit 2 + structured stderr on refusal)
- validate (workflow-machine {workflowKey: "stdout"}) — the recursive in-process proof
- assert-sub (gate $.verdict eq PASS)
- receipt (triplet skill-converter.built)
- sink (journal-sink)

## DECISIONS (operator-locked or adjudicated — do not re-litigate)
1. PATH B locked; PATH A (tier-2 prompt node) deferred until an Llm-bound driver exists. The generated machine is an EXECUTABLE WORK-SLOT skeleton: step nodes chain values 1..N (the chain gate asserts N arrived), the operator fills real logic per config.note — the boilerplate-machinery doctrine, not theater (proof.ts pins step-2's payload = 2).
2. The emit+validate tail is REUSED from kernel-builder (emitKernel import + identical card nodes) — the shared tail the CONTEXT mandated.
3. CONTRACTS threads through: Blueprint.skill.contracts (optional field added to emit.ts) → the emitted SKILL.md "What FAIL looks like" section, verbatim. Caught by proof.ts after the first build dropped it.
4. Direct write to kernels/<skill-name>/ (operator landing decision). Card-variant negatives (skill-nonconforming.card.json); blueprint path static in the card cmd — same rationale as the builder.
5. Registry wiring law (FIX-1): recursion consumers import nodes/index — the CLI does; proof.ts does.

## VERIFIED STATE (2026-09-05, all measured this session)
- Converter card: EXIT:0 PASS — sub-run 8 nodes ALL real (3x pipeline/PIPED, gate.assert chain-gate eq 3, skill/demo-guard.converted, journal-sink/WRITTEN).
- Negative card: EXIT:1 + SKILL_SECTION_MISSING naming ## CONTRACTS in shell-exec's outputs.stderr.
- Emitted kernels/demo-guard/ casts standalone: EXIT:0 PASS.
- proof.ts: 15/15 exit 0 · builder proof still 19/19 after the contracts change · tsc 0 · battery 473/473.
- Container: pending (shared plan-first run with kernel-builder — artifact or no claim).

## GATES (the 5-gate ladder — re-run all after ANY change here)
1. bunx tsc --noEmit → 0
2. npx vitest run → 473+ green, zero regressions
3. bun run kernels/skill-converter/proof.ts → exit 0, 15/15 table
4. bun run cli/main.ts run kernels/skill-converter/workflow.json → PASS exit 0 + fixtures/skill-nonconforming.card.json → FAIL exit 1
5. Container scenarios → .trident/container-test-results.json rows (pending, shared with kernel-builder)

## FILE INVENTORY
- workflow.json — the converter card (6 nodes)
- convert.ts — extractSkill (deterministic parser) + skillToBlueprint + convertSkillFile + CLI entry
- proof.ts — the script-test (15 rows)
- fixtures/skill-conforming.md — the golden skill (3 numbered procedures → demo-guard machine)
- fixtures/skill-nonconforming.md + fixtures/skill-no-steps.md — refusal skills
- fixtures/skill-nonconforming.card.json — the negative card variant
- SKILL.md — operator card

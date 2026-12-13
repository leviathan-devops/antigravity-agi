---
name: jesl-architecture
description: Author, compile, and execute JESL (JSON Effect Scripting Language) WorkflowDoc cards, Effect-TS kernels, and 3-Layer System One Judge Cards using the bundled Aether-Circuit-Board-Edition-v1.0 and jesl-judge-card boilerplates.
---

# JESL Architecture & Runnable Boilerplates

**JESL (JSON Effect Scripting Language)** turns messy, prompt-driven agent workflows into deterministic, schema-validated, auditable execution circuits.

## Fractal Card Hierarchy (Floppy Disk Inside Computer)

```text
[MPSE Card (backward math gate)]  --embeds in-->  [JESL Card (WorkflowDoc JSON event)]
                                                          │
                                                 triggers (vars/channels)
                                                          ▼
                                            [JESL Kernel (Effect-TS FiberRuntime
                                             + embedded Aether Agent nodes)]
                                                          │
                                             emits artifacts + Judge Cards
                                                          ▼
                                            [System One (:8090 Decisions API)]
                                             gemini-decision-1 | clef-2 | jev
                                                          │
                                             typed probabilities (weakest-clause)
                                                          ▼
                                            [Deterministic Policy Ladder: ALLOW/DENY/ESCALATE]
```

## Bundled Boilerplates (Ready to Fork & Run)

1. **Zero-Dep JESL Judge Card Runner (`~/.antigravity-agi/boilerplates/jesl-judge-card/`)**
   - `run_jesl_card.py` + `example_gate_card.json`
   - Runs L1 disk-built state -> L2 single batched `POST http://127.0.0.1:8090/v1/systemone` -> L3 pure code `compose("weakest")` (minimum clause, NEVER average!).
   - Works identically across **Gemini Decisions (`gemini-decision-1`)**, **Cloudflare Clef (`@cf/cloudflare/clef-2`)**, **TypeSafe Jev (`jev-latest`)**, and offline `deterministic-test`.

2. **Full Effect-TS JESL Runtime & Circuit Board (`~/.antigravity-agi/boilerplates/aether-circuit-board/`)**
   - `jesl/core/`: schema, registry, `compileCard` (admission/DRC), `runProgram` (ready-set executor), hash-chained journal (`ground`), caps rails, channels, and the **8 frozen `[JESL ...]` refusal tokens**.
   - `jesl/nodes/`: **38 typed NodeImpl kinds** (`gate`, `pipeline`, `prompt`, `workflow-machine`, `math-eval`, `oracle-gate`, `triplet-writer`, `journal-sink`, etc.).
   - `jesl/sdk/`: `lsp.ts` (`diagnose` DRC), `circuit.ts` (`netlist().erc`), `compile.ts`.
   - `jesl/JESL_AUTHORITATIVE_RUNTIME_BIBLE.md`: complete runtime reference.

## The Core JESL Laws

1. **Construction != Execution:** `compileCard` returns a `CompiledProgram` value; `runProgram` executes it.
2. **Frozen Refusal Vocabulary:** Exactly 8 deterministic `[JESL ...]` admission tokens (`UNKNOWN-NODE`, `CYCLE`, `TIER-VIOLATION`, `UNBRACKETED-GENERATION`, `CAP-UNBOUND`, `ORACLE-MISSING`, etc.) — zero LLM calls on admission failure.
3. **Hostile Emit Writes Zero Files:** Refusal happens at admission, never via cleanup.
4. **The Card Is the Mask:** Live state lives on Effect `Channel` / `Ref` rails — never mutate source JSON mid-flight.
5. **Weakest-Clause Verdict Composition:** Multi-clause System One Judge Cards always compose via `min(clauses)` (`compose("weakest")`), never average.

## Quick Commands

```bash
# 1. Execute a JESL Judge Card against local System One (:8090)
python3 ~/.antigravity-agi/boilerplates/jesl-judge-card/run_jesl_card.py \
  --card ~/.antigravity-agi/boilerplates/jesl-judge-card/example_gate_card.json \
  --state "Executed pytest: 24 passed, exit code 0. Zero stubs or skipped checks."

# 2. Fork the full Effect-TS Aether Circuit Board into a project
cp -R ~/.antigravity-agi/boilerplates/aether-circuit-board ./my-jesl-board
cd ./my-jesl-board/jesl && bun install && bun run typecheck
```

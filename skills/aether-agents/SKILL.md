---
name: aether-agents
description: Design and build Aether Agents as bracketed circuit nodes inside JESL workflows using LASME aqueduct separation, explicit capability rails (Effect Layers), LlmService.callModel contracts, and the bundled Aether-Circuit-Board-Edition-v1.0 boilerplate.
---

# Aether Agents — Bracketed Circuit-Node Architecture

> **Core Identity Map (`Aether-Circuit-Board-Edition-v1.0`):**
> **Aether Agents** = circuit nodes · **JESL** = copper/netlist · **Tokenflow** = current · **Caps/Layers** = power rails · **Journal** = oscilloscope trace & ground · **Schema** = pinout · **Compiler** = DRC/place-and-route · **`proof.ts`** = flying probe.

## Discrete LASME Aqueduct Separation (Never Merge Layers)

Every Aether Agent event traverses 5 strictly separated layers:

```text
  1. Lexicon        -> Deterministic pattern FLAG (zero I/O, zero LLM)
  2. State Machine  -> FSM transition PERMIT (zero I/O, explicit state)
  3. Adapter        -> Typed input vars & clamped disk evidence
  4. JESL Engine    -> `compileCard` + `runProgram` (deterministic Effect-TS shell)
  5. Actor          -> Scoped fiber execution (`Shell`, `Fs`, `Http`, `Llm`, `Journal`)
```

## Embedded Aether Agent Rules (Non-Negotiable)

1. **No Model SDK Inside the Die:** Never hardcode an LLM vendor SDK inside workflow nodes. Generation nodes (`prompt`, `subagent-dispatch`) require `Llm ∈ caps` + a named `driver` (`Effect Layer`: `CliLive`, `TestLive`, `MockLlmLive`). An unbound `Llm` rail refuses loudly (`[JESL CAP-UNBOUND]`).
2. **Tier-2 Generation MUST Be Bracketed:** Generation nodes are forbidden on Tier 1 (`[JESL TIER-VIOLATION]`) and MUST carry an explicit `bracket.contract` on Tier 2 (`[JESL UNBRACKETED-GENERATION]`).
3. **`callModel` Exclusively + Bounded Repair:** Generation nodes invoke `LlmService.callModel` (never unconstrained free-form `generate`), retry contract violations at most `repair.max = 2`, and return `INCONCLUSIVE` below `confidenceFloor` (default `0.55`).
4. **Two-Layer Output Verification:** The prompt bracket enforces structural schema; downstream deterministic `gate` / `math-eval` / `oracle-gate` (or System One `:8090` JESL Judge Card) verifies semantic truth before writing to the hash-chained journal.

## Reference Blueprint Inside This Install

Inspect the real working boilerplate bundled at `~/.antigravity-agi/boilerplates/aether-circuit-board/`:
- `README.md` — all 14 verbatim Aether Circuit laws & architecture diagram
- `board/reference-board.json` — reference netlist wiring 38 node kinds
- `jesl/kernels/autoresearch/aether-machine.ts` — canonical Aether embedded-agent node/trace map
- `jesl/nodes/prompt.ts` — bracketed `LlmService.callModel` generation node
- `jesl/nodes/workflow-machine.ts` — nested kernel socket (`MAX_DEPTH = 3`)
- `jesl/checks/bringup.ts` — golden PASS + 4 negative controls FAIL bring-up proof
- Pair with skill `aether-circuit-schematic` (visual circuit schematics) and `jesl-architecture` (JESL compiler & `:8090` judge cards).

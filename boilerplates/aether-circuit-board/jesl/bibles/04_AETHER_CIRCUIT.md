# AETHER CIRCUIT BIBLE

**Duty:** Electrical engineering as operators on this plant.
**Pin:** Effect 3.22 · bun · `$schema: "trident-workflow-v1"` · eight frozen tokens · one Effect runtime
**Born die:** `kernels/autoresearch/` by `kernels/kernel-builder/emit.ts` — proof 16/16 PASS

## Laws (non-negotiable)

1. A JESL card is a typed JSON packet. A JESL kernel is an Effect-TS engine that consumes that packet and writes a journal.
2. Construction ≠ execution. `compileCard` returns a `CompiledProgram` value. `runProgram` executes.
3. The Master Kernel is not a second runtime. It emits a die, then the same `runProgram` typechecks, casts, and proves it.
4. One Effect runtime. No Python pytest as GREEN. Script-tests are `bun run kernels/<name>/proof.ts`.
5. Frozen refusal vocabulary: exactly eight `[JESL …]` tokens. emit.ts admission codes are stderr + exit 2, not a 9th token.
6. FIX-1: child kinds resolve from `getRegisteredImplSync` after `import "../nodes/index"`. Never a forked kind map. Never `executor.invoke` PASS-lies.
7. Tier-2 generation is bracketed. Unbracketed generation is a refusal.
8. Caps are explicit. `Llm ∈ caps` ⇒ `driver` required. Prompt calls `callModel`, not `generate`.
9. Hostile emit writes zero files. Admission, not cleanup.
10. A number without a command is not a gate. Proof = command + exit + stdout table.
11. The card is the mask. Live state lives on channels / Refs. Do not mutate source JSON mid-flight for "dynamic vars".
12. Lexicon flags. Actor fibers. State machine permits. Engine = JESL kernel. Do not merge LASME layers.
13. Aether Agents = circuit nodes. JESL = copper. Tokenflow = current.
14. Effect pin `^3.22`. `$schema` is `trident-workflow-v1`. Do not fork either.


# The identity

```
Aether Agents  = circuit nodes (components)
JESL           = wiring / netlist / traces
Tokenflow      = current (I)
Caps / Layers  = power rails (V)
Journal        = oscilloscope / ground-referenced trace
Schema         = pinout
Compiler       = DRC + place-and-route
Master Kernel  = fab (mask → wafer → packaged die)
LSP            = in-circuit tester
SDK            = component library + breadboard
proof.ts       = flying probe
```

This is not poetry. If you write a design that would short a board, it is an illegal kernel.

## EE operator table

| quantity | JESL | law |
|---|---|---|
| Voltage (V) | Caps / Layers | A node with requiredCaps Llm on an unbound rail is an IC with Vcc floating. [JESL CAP-UNBOUND]. |
| Current (I) | Tokenflow on named vias | A net is written exactly when its upstream node invokes. Ready-set is KCL: sum of inbound currents must be present before the node fires. |
| Resistance (R) | Gates / asserts | A gate drops voltage if the assert fails (FAIL verdict) or opens the circuit if the net is missing (CHANNEL-UNSET refusal). |
| Capacitance (C) | pause / state-machine memory | Stores charge, releases later. Escalation-memory is a flip-flop. |
| Inductance (L) | retry-chain | Energy stored in flight. You cannot dump retry current instantly without a flyback path (fallback-chain). |
| Ground | journal genesis | verifyChain walks prev→self hashes back to genesis. An ungrounded circuit has no proof. |
| Fuse | gate with nonempty asserts | Blows as FAIL, does not mint a 9th token. |
| Breaker | circuit-breaker | Opens on fault class. Reset is explicit. |
| Regulator | layer-loader | Takes a host rail and emits a stable Layer. |
| Connector | shell-exec / file-io / http-request | Off-board IO. Never the prove path for the kernel's own correctness. |
| Nested IC | workflow-machine | A SoC whose balls are child kinds resolved from the GLOBAL registry (FIX-1). |
| Test point | triplet-writer | Oscilloscope probe. Stamps a triplet onto the ground net. |
| ADC | capture-engine | Samples an analog host event onto a digital net. |
| Clock | cron-trigger | Time base. Not a scheduler replacement for FiberRuntime. |
| Mux | synapse | Selects a branch. Decision, not generation. |
| PAL | state-machine | Transition table. Permits. Must not call Llm — that would be an analog IC on a digital PAL, a short. |
| High-pass | event-filter | Lexicon. Flags only. |
| Re-arm | event-reactivate | The legal way to appear cyclic: time-separated re-entry, not a back-edge. |
| DRC | validateBlueprint / validateDoc | Design-rule check before copper is poured. Hostile emit writes zero files. |
| P&R | compileToIr + schedule | Place (bind handles) and route (batches + nets). |
| ICT | JESL LSP diagnose | In-circuit test of the card as source. |
| Flying probe | proof.ts fixtures | Golden PASS, named FAIL@node. |
| Oscilloscope | journal + verifyChain | Every invoke/verdict is a sample. The chain is the proof. |
| EMC / leakage | caps not bound | A generation IC leaking onto a tier-1 board is TIER-VIOLATION or CAP-UNBOUND. |
| Thevenin | CompiledProgram | The kernel is boxed: pinout + rails + ground. Internals equivalent to compileCard+runProgram. |
| Kirchhoff KCL | ready-set | A node may not fire until every inbound via is written. |
| Kirchhoff KVL | cap path | A path from seed to sink must be powered end-to-end. Llm must be on the rail if a prompt sits on the path. |
| Ohm | assert drop | V = IR analogue: the assert is the drop. Fail the assert, FAIL the node, current still written downstream so `at` can see it. |
| Short | cycle | [JESL CYCLE]. Also: merging Lexicon+Actor+StateMachine+Engine into one kernel — four ICs tied Vcc-to-GND. |
| Open | CHANNEL-UNSET | A pin with no copper. |

### Voltage (V) ≡ Caps / Layers

A node with requiredCaps Llm on an unbound rail is an IC with Vcc floating. [JESL CAP-UNBOUND].

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Current (I) ≡ Tokenflow on named vias

A net is written exactly when its upstream node invokes. Ready-set is KCL: sum of inbound currents must be present before the node fires.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Resistance (R) ≡ Gates / asserts

A gate drops voltage if the assert fails (FAIL verdict) or opens the circuit if the net is missing (CHANNEL-UNSET refusal).

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Capacitance (C) ≡ pause / state-machine memory

Stores charge, releases later. Escalation-memory is a flip-flop.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Inductance (L) ≡ retry-chain

Energy stored in flight. You cannot dump retry current instantly without a flyback path (fallback-chain).

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Ground ≡ journal genesis

verifyChain walks prev→self hashes back to genesis. An ungrounded circuit has no proof.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Fuse ≡ gate with nonempty asserts

Blows as FAIL, does not mint a 9th token.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Breaker ≡ circuit-breaker

Opens on fault class. Reset is explicit.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Regulator ≡ layer-loader

Takes a host rail and emits a stable Layer.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Connector ≡ shell-exec / file-io / http-request

Off-board IO. Never the prove path for the kernel's own correctness.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Nested IC ≡ workflow-machine

A SoC whose balls are child kinds resolved from the GLOBAL registry (FIX-1).

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Test point ≡ triplet-writer

Oscilloscope probe. Stamps a triplet onto the ground net.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### ADC ≡ capture-engine

Samples an analog host event onto a digital net.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Clock ≡ cron-trigger

Time base. Not a scheduler replacement for FiberRuntime.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Mux ≡ synapse

Selects a branch. Decision, not generation.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### PAL ≡ state-machine

Transition table. Permits. Must not call Llm — that would be an analog IC on a digital PAL, a short.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### High-pass ≡ event-filter

Lexicon. Flags only.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Re-arm ≡ event-reactivate

The legal way to appear cyclic: time-separated re-entry, not a back-edge.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### DRC ≡ validateBlueprint / validateDoc

Design-rule check before copper is poured. Hostile emit writes zero files.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### P&R ≡ compileToIr + schedule

Place (bind handles) and route (batches + nets).

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### ICT ≡ JESL LSP diagnose

In-circuit test of the card as source.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Flying probe ≡ proof.ts fixtures

Golden PASS, named FAIL@node.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Oscilloscope ≡ journal + verifyChain

Every invoke/verdict is a sample. The chain is the proof.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### EMC / leakage ≡ caps not bound

A generation IC leaking onto a tier-1 board is TIER-VIOLATION or CAP-UNBOUND.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Thevenin ≡ CompiledProgram

The kernel is boxed: pinout + rails + ground. Internals equivalent to compileCard+runProgram.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Kirchhoff KCL ≡ ready-set

A node may not fire until every inbound via is written.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Kirchhoff KVL ≡ cap path

A path from seed to sink must be powered end-to-end. Llm must be on the rail if a prompt sits on the path.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Ohm ≡ assert drop

V = IR analogue: the assert is the drop. Fail the assert, FAIL the node, current still written downstream so `at` can see it.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Short ≡ cycle

[JESL CYCLE]. Also: merging Lexicon+Actor+StateMachine+Engine into one kernel — four ICs tied Vcc-to-GND.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.

### Open ≡ CHANNEL-UNSET

A pin with no copper.

This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.


## Autoresearch as a schematic

Seed is a fuse on the question net. After it closes, current splits three ways (current mirror analogue: three pipelines in the same ready-set batch). The three branches recombine at the generation IC (synthesis), which is powered from the Llm rail. Verify is a window comparator on the output net: nonempty, contains `:`, not `[FILL]`. Prove is a test point. Sink is the ground pad.

If you omit the Llm rail, synthesis is an analog IC with floating Vcc → CAP-UNBOUND.
If you omit the bracket, the generation IC has no output filter → UNBRACKETED-GENERATION.
If you wire verify back to seed, you shorted the board → CYCLE.
If you merge the Lexicon filter, the Actor fiber, the State Machine PAL, and the Engine SoC into one package, you tied Vcc to GND. LASME layers stay discrete.

## LASME mapping (do not merge)

| layer | EE | legal job | illegal job |
|---|---|---|---|
| Lexicon | high-pass / decoder | emit flags | execute cards |
| Actor | live fiber, Scope | hold a cursor on the journal | own scheduling |
| State Machine | PAL | permits / transitions | call Llm |
| Engine | SoC (JESL kernel) | runProgram | a second interpreter |

Paragon / Aether / LASME talk by emitting JSON that a Lexicon Machine turns into a JESL card that **already passes** the compiler. Raw JSON is untyped electricity — illegal on the bus.

## Oscilloscope procedure

1. Cast the card.
2. Read batches. Overlap on batch 1 of Autoresearch is the concurrency proof.
3. Read evidence.pattern per node. `executor.invoke` is a lie.
4. `verifyChain(rows)` must be true. That is continuity to ground.

| kind | family | footprint | EE analogue | evidence | duty |
|---|---|---|---|---|---|
| `gate` | deterministic | GATE-SOT23 | comparator / fuse | `gate.assert` | Admits or blows. Asserts on inbound nets or vars. Empty asserts = closed switch. |
| `pipeline` | deterministic | R-0805 | series resistor | `pipeline` | Transforms current along a trace. Alias outs: output, result, context, evidence, architecture, seed. |
| `parallel` | deterministic | MIRROR-SOIC | current mirror | `parallel` | Explicit splitter. Ready-set concurrency is the real parallel. |
| `prompt` | generation | IC-GEN-QFN | analog IC (needs Vcc=Llm) | `prompt.call-model` | callModel, never generate. Tier-2 requires bracket.contract. Outs: output, text, result, synth. |
| `triplet-writer` | deterministic | TP-PROBE | test point | `triplet-writer` | Stamps {pattern,state,anchor}. Probe, not a source. |
| `journal-sink` | deterministic | PAD-GND | ground pad | `journal-sink` | Seals the chain. Ground reference. Every legal circuit ends here. |
| `math-eval` | decision | ALU-DIP | combinational ALU | `math-eval` | config.env + expr tree. Used by scope-check. |
| `shell-exec` | execution | CONN-BENCH | bench PSU connector | `shell-exec` | Host IO. Master Kernel emit, tsc-gate, prove. |
| `workflow-machine` | decision | IC-NEST | nested IC / SoC | `workflow-machine` | Recursion. Child handles FROM THE REGISTRY (FIX-1). |
| `circuit-breaker` | deterministic | BRK-DIN | breaker | `circuit-breaker` | Opens on fault. Does not invent a 9th token. |
| `pause` | deterministic | C-0805 | capacitor | `pause` | Stores charge, discharges later. |
| `state-machine` | deterministic | PAL-16V8 | PAL / FSM | `state-machine` | Transition table. Permits. Must not call Llm. |
| `event-filter` | deterministic | HPF-LC | high-pass filter | `event-filter` | Lexicon flags only. Must not execute cards. |
| `synapse` | decision | MUX-SOIC | mux | `synapse` | Decision mux. Selects a branch. |
| `oracle-gate` | deterministic | ORCL-DIP | reference IC | `oracle-gate` | Missing oracle → [JESL ORACLE-MISSING]. |
| `file-io` | execution | CONN-FS | storage connector | `file-io` | Filesystem rail. requiredCaps Fs. |
| `http-request` | execution | CONN-ETH | line driver | `http-request` | Http rail. |
| `python-exec` | execution | CONN-PY | foreign socket | `python-exec` | Foreign runtime. Not a second JESL kernel. Not the prove path. |
| `subagent-dispatch` | generation | IC-AGENT-QFN | daughtercard | `subagent-dispatch` | Generation. Bracket required at tier 2. |
| `machine` | deterministic | SOC-BGA | SoC | `machine` | Generic machine envelope. |
| `capture-engine` | deterministic | ADC-TSSOP | ADC | `capture-engine` | Samples a signal onto a net. |
| `replay-source` | deterministic | SRC-OSC | signal generator | `replay-source` | Replays journal current. |
| `retry-chain` | deterministic | L-0805 | inductor | `retry-chain` | Energy stored in flight. Retries analogue. |
| `fallback-chain` | deterministic | DIODE-SOD | flyback diode | `fallback-chain` | Alternate path on fault. |
| `cron-trigger` | deterministic | CLK-OSC | clock oscillator | `cron-trigger` | Time base. |
| `event-reactivate` | deterministic | REARM-DIP | re-arm switch | `event-reactivate` | Legal way to break a cycle: re-arm via event, never a back-edge. |
| `ratio-classifier` | decision | CMP-SOIC | window comparator | `ratio-classifier` | Threshold decision. |
| `intent-classifier` | decision | DEC-QFN | decoder | `intent-classifier` | Lexicon-adjacent. Flags, does not execute. |
| `escalation-memory` | decision | FF-DIP | flip-flop | `escalation-memory` | Holds a prior decision. |
| `evidence-gate` | decision | AND-14 | AND gate | `evidence-gate` | Evidence must be present. |
| `layer-loader` | decision | REG-SOT | voltage regulator | `layer-loader` | Binds a Layer (rail) into the circuit. |
| `oracle-discharge` | decision | DCHG-SOT | bleeder | `oracle-discharge` | Releases an oracle hold. |
| `claim-gate` | decision | LOCK-DIP | interlock | `claim-gate` | Claim must match. |
| `config-lock` | decision | JMP-HDR | jumper / lock | `config-lock` | Config is the mask. Do not mutate mid-flight. |
| `mpse-discharge` | decision | MPSE-QFN | protection IC | `mpse-discharge` | MPSE rule discharge. |
| `evidence-machine` | evidence | LOG-SOIC | logic analyzer front-end | `evidence-machine` | Evidence mill. |
| `audit-registry` | evidence | ROM-DIP | fuse ROM | `audit-registry` | Append-only registry of claims. |
| `sqlite-sink` | deterministic | NVRAM-SOIC | NVRAM | `sqlite-sink` | Durable sink. Not a second journal. |

### `gate`

- Family: `deterministic`
- Footprint: `GATE-SOT23`
- EE analogue: comparator / fuse
- Evidence pattern: `gate.assert`
- Duty: Admits or blows. Asserts on inbound nets or vars. Empty asserts = closed switch.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `gate` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `gate` where the EE analogue `comparator / fuse` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `gate` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("gate", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `GATE-SOT23`, family `deterministic`, rails `none`, evidence `gate.assert`. Completing on `"type": "` offers `gate`.
- Compiler IR: `BindHandle` kind=`gate` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `pipeline`

- Family: `deterministic`
- Footprint: `R-0805`
- EE analogue: series resistor
- Evidence pattern: `pipeline`
- Duty: Transforms current along a trace. Alias outs: output, result, context, evidence, architecture, seed.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `pipeline` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `pipeline` where the EE analogue `series resistor` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `pipeline` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("pipeline", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `R-0805`, family `deterministic`, rails `none`, evidence `pipeline`. Completing on `"type": "` offers `pipeline`.
- Compiler IR: `BindHandle` kind=`pipeline` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `parallel`

- Family: `deterministic`
- Footprint: `MIRROR-SOIC`
- EE analogue: current mirror
- Evidence pattern: `parallel`
- Duty: Explicit splitter. Ready-set concurrency is the real parallel.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `parallel` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `parallel` where the EE analogue `current mirror` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `parallel` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("parallel", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `MIRROR-SOIC`, family `deterministic`, rails `none`, evidence `parallel`. Completing on `"type": "` offers `parallel`.
- Compiler IR: `BindHandle` kind=`parallel` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `prompt`

- Family: `generation`
- Footprint: `IC-GEN-QFN`
- EE analogue: analog IC (needs Vcc=Llm)
- Evidence pattern: `prompt.call-model`
- Duty: callModel, never generate. Tier-2 requires bracket.contract. Outs: output, text, result, synth.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `Llm`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `prompt` on a card whose `meta.tier` forbids family `generation`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `prompt` where the EE analogue `analog IC (needs Vcc=Llm)` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `prompt` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("prompt", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `IC-GEN-QFN`, family `generation`, rails `Llm`, evidence `prompt.call-model`. Completing on `"type": "` offers `prompt`.
- Compiler IR: `BindHandle` kind=`prompt` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `triplet-writer`

- Family: `deterministic`
- Footprint: `TP-PROBE`
- EE analogue: test point
- Evidence pattern: `triplet-writer`
- Duty: Stamps {pattern,state,anchor}. Probe, not a source.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `triplet-writer` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `triplet-writer` where the EE analogue `test point` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `triplet-writer` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("triplet-writer", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `TP-PROBE`, family `deterministic`, rails `none`, evidence `triplet-writer`. Completing on `"type": "` offers `triplet-writer`.
- Compiler IR: `BindHandle` kind=`triplet-writer` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `journal-sink`

- Family: `deterministic`
- Footprint: `PAD-GND`
- EE analogue: ground pad
- Evidence pattern: `journal-sink`
- Duty: Seals the chain. Ground reference. Every legal circuit ends here.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `journal-sink` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `journal-sink` where the EE analogue `ground pad` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `journal-sink` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("journal-sink", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `PAD-GND`, family `deterministic`, rails `none`, evidence `journal-sink`. Completing on `"type": "` offers `journal-sink`.
- Compiler IR: `BindHandle` kind=`journal-sink` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `math-eval`

- Family: `decision`
- Footprint: `ALU-DIP`
- EE analogue: combinational ALU
- Evidence pattern: `math-eval`
- Duty: config.env + expr tree. Used by scope-check.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `math-eval` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `math-eval` where the EE analogue `combinational ALU` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `math-eval` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("math-eval", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `ALU-DIP`, family `decision`, rails `none`, evidence `math-eval`. Completing on `"type": "` offers `math-eval`.
- Compiler IR: `BindHandle` kind=`math-eval` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `shell-exec`

- Family: `execution`
- Footprint: `CONN-BENCH`
- EE analogue: bench PSU connector
- Evidence pattern: `shell-exec`
- Duty: Host IO. Master Kernel emit, tsc-gate, prove.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `Shell`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `shell-exec` on a card whose `meta.tier` forbids family `execution`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `shell-exec` where the EE analogue `bench PSU connector` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `shell-exec` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("shell-exec", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `CONN-BENCH`, family `execution`, rails `Shell`, evidence `shell-exec`. Completing on `"type": "` offers `shell-exec`.
- Compiler IR: `BindHandle` kind=`shell-exec` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `workflow-machine`

- Family: `decision`
- Footprint: `IC-NEST`
- EE analogue: nested IC / SoC
- Evidence pattern: `workflow-machine`
- Duty: Recursion. Child handles FROM THE REGISTRY (FIX-1).
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `workflow-machine` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `workflow-machine` where the EE analogue `nested IC / SoC` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `workflow-machine` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("workflow-machine", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `IC-NEST`, family `decision`, rails `none`, evidence `workflow-machine`. Completing on `"type": "` offers `workflow-machine`.
- Compiler IR: `BindHandle` kind=`workflow-machine` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `circuit-breaker`

- Family: `deterministic`
- Footprint: `BRK-DIN`
- EE analogue: breaker
- Evidence pattern: `circuit-breaker`
- Duty: Opens on fault. Does not invent a 9th token.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `circuit-breaker` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `circuit-breaker` where the EE analogue `breaker` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `circuit-breaker` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("circuit-breaker", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `BRK-DIN`, family `deterministic`, rails `none`, evidence `circuit-breaker`. Completing on `"type": "` offers `circuit-breaker`.
- Compiler IR: `BindHandle` kind=`circuit-breaker` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `pause`

- Family: `deterministic`
- Footprint: `C-0805`
- EE analogue: capacitor
- Evidence pattern: `pause`
- Duty: Stores charge, discharges later.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `pause` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `pause` where the EE analogue `capacitor` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `pause` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("pause", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `C-0805`, family `deterministic`, rails `none`, evidence `pause`. Completing on `"type": "` offers `pause`.
- Compiler IR: `BindHandle` kind=`pause` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `state-machine`

- Family: `deterministic`
- Footprint: `PAL-16V8`
- EE analogue: PAL / FSM
- Evidence pattern: `state-machine`
- Duty: Transition table. Permits. Must not call Llm.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `state-machine` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `state-machine` where the EE analogue `PAL / FSM` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `state-machine` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("state-machine", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `PAL-16V8`, family `deterministic`, rails `none`, evidence `state-machine`. Completing on `"type": "` offers `state-machine`.
- Compiler IR: `BindHandle` kind=`state-machine` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `event-filter`

- Family: `deterministic`
- Footprint: `HPF-LC`
- EE analogue: high-pass filter
- Evidence pattern: `event-filter`
- Duty: Lexicon flags only. Must not execute cards.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `event-filter` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `event-filter` where the EE analogue `high-pass filter` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `event-filter` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("event-filter", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `HPF-LC`, family `deterministic`, rails `none`, evidence `event-filter`. Completing on `"type": "` offers `event-filter`.
- Compiler IR: `BindHandle` kind=`event-filter` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `synapse`

- Family: `decision`
- Footprint: `MUX-SOIC`
- EE analogue: mux
- Evidence pattern: `synapse`
- Duty: Decision mux. Selects a branch.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `synapse` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `synapse` where the EE analogue `mux` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `synapse` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("synapse", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `MUX-SOIC`, family `decision`, rails `none`, evidence `synapse`. Completing on `"type": "` offers `synapse`.
- Compiler IR: `BindHandle` kind=`synapse` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `oracle-gate`

- Family: `deterministic`
- Footprint: `ORCL-DIP`
- EE analogue: reference IC
- Evidence pattern: `oracle-gate`
- Duty: Missing oracle → [JESL ORACLE-MISSING].
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `oracle-gate` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `oracle-gate` where the EE analogue `reference IC` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `oracle-gate` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("oracle-gate", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `ORCL-DIP`, family `deterministic`, rails `none`, evidence `oracle-gate`. Completing on `"type": "` offers `oracle-gate`.
- Compiler IR: `BindHandle` kind=`oracle-gate` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `file-io`

- Family: `execution`
- Footprint: `CONN-FS`
- EE analogue: storage connector
- Evidence pattern: `file-io`
- Duty: Filesystem rail. requiredCaps Fs.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `Fs`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `file-io` on a card whose `meta.tier` forbids family `execution`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `file-io` where the EE analogue `storage connector` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `file-io` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("file-io", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `CONN-FS`, family `execution`, rails `Fs`, evidence `file-io`. Completing on `"type": "` offers `file-io`.
- Compiler IR: `BindHandle` kind=`file-io` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `http-request`

- Family: `execution`
- Footprint: `CONN-ETH`
- EE analogue: line driver
- Evidence pattern: `http-request`
- Duty: Http rail.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `Http`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `http-request` on a card whose `meta.tier` forbids family `execution`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `http-request` where the EE analogue `line driver` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `http-request` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("http-request", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `CONN-ETH`, family `execution`, rails `Http`, evidence `http-request`. Completing on `"type": "` offers `http-request`.
- Compiler IR: `BindHandle` kind=`http-request` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `python-exec`

- Family: `execution`
- Footprint: `CONN-PY`
- EE analogue: foreign socket
- Evidence pattern: `python-exec`
- Duty: Foreign runtime. Not a second JESL kernel. Not the prove path.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `Shell`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `python-exec` on a card whose `meta.tier` forbids family `execution`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `python-exec` where the EE analogue `foreign socket` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `python-exec` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("python-exec", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `CONN-PY`, family `execution`, rails `Shell`, evidence `python-exec`. Completing on `"type": "` offers `python-exec`.
- Compiler IR: `BindHandle` kind=`python-exec` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `subagent-dispatch`

- Family: `generation`
- Footprint: `IC-AGENT-QFN`
- EE analogue: daughtercard
- Evidence pattern: `subagent-dispatch`
- Duty: Generation. Bracket required at tier 2.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `Llm`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `subagent-dispatch` on a card whose `meta.tier` forbids family `generation`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `subagent-dispatch` where the EE analogue `daughtercard` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `subagent-dispatch` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("subagent-dispatch", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `IC-AGENT-QFN`, family `generation`, rails `Llm`, evidence `subagent-dispatch`. Completing on `"type": "` offers `subagent-dispatch`.
- Compiler IR: `BindHandle` kind=`subagent-dispatch` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `machine`

- Family: `deterministic`
- Footprint: `SOC-BGA`
- EE analogue: SoC
- Evidence pattern: `machine`
- Duty: Generic machine envelope.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `machine` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `machine` where the EE analogue `SoC` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `machine` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("machine", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `SOC-BGA`, family `deterministic`, rails `none`, evidence `machine`. Completing on `"type": "` offers `machine`.
- Compiler IR: `BindHandle` kind=`machine` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `capture-engine`

- Family: `deterministic`
- Footprint: `ADC-TSSOP`
- EE analogue: ADC
- Evidence pattern: `capture-engine`
- Duty: Samples a signal onto a net.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `capture-engine` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `capture-engine` where the EE analogue `ADC` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `capture-engine` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("capture-engine", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `ADC-TSSOP`, family `deterministic`, rails `none`, evidence `capture-engine`. Completing on `"type": "` offers `capture-engine`.
- Compiler IR: `BindHandle` kind=`capture-engine` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `replay-source`

- Family: `deterministic`
- Footprint: `SRC-OSC`
- EE analogue: signal generator
- Evidence pattern: `replay-source`
- Duty: Replays journal current.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `replay-source` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `replay-source` where the EE analogue `signal generator` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `replay-source` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("replay-source", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `SRC-OSC`, family `deterministic`, rails `none`, evidence `replay-source`. Completing on `"type": "` offers `replay-source`.
- Compiler IR: `BindHandle` kind=`replay-source` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `retry-chain`

- Family: `deterministic`
- Footprint: `L-0805`
- EE analogue: inductor
- Evidence pattern: `retry-chain`
- Duty: Energy stored in flight. Retries analogue.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `retry-chain` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `retry-chain` where the EE analogue `inductor` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `retry-chain` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("retry-chain", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `L-0805`, family `deterministic`, rails `none`, evidence `retry-chain`. Completing on `"type": "` offers `retry-chain`.
- Compiler IR: `BindHandle` kind=`retry-chain` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `fallback-chain`

- Family: `deterministic`
- Footprint: `DIODE-SOD`
- EE analogue: flyback diode
- Evidence pattern: `fallback-chain`
- Duty: Alternate path on fault.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `fallback-chain` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `fallback-chain` where the EE analogue `flyback diode` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `fallback-chain` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("fallback-chain", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `DIODE-SOD`, family `deterministic`, rails `none`, evidence `fallback-chain`. Completing on `"type": "` offers `fallback-chain`.
- Compiler IR: `BindHandle` kind=`fallback-chain` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `cron-trigger`

- Family: `deterministic`
- Footprint: `CLK-OSC`
- EE analogue: clock oscillator
- Evidence pattern: `cron-trigger`
- Duty: Time base.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `cron-trigger` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `cron-trigger` where the EE analogue `clock oscillator` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `cron-trigger` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("cron-trigger", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `CLK-OSC`, family `deterministic`, rails `none`, evidence `cron-trigger`. Completing on `"type": "` offers `cron-trigger`.
- Compiler IR: `BindHandle` kind=`cron-trigger` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `event-reactivate`

- Family: `deterministic`
- Footprint: `REARM-DIP`
- EE analogue: re-arm switch
- Evidence pattern: `event-reactivate`
- Duty: Legal way to break a cycle: re-arm via event, never a back-edge.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `event-reactivate` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `event-reactivate` where the EE analogue `re-arm switch` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `event-reactivate` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("event-reactivate", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `REARM-DIP`, family `deterministic`, rails `none`, evidence `event-reactivate`. Completing on `"type": "` offers `event-reactivate`.
- Compiler IR: `BindHandle` kind=`event-reactivate` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `ratio-classifier`

- Family: `decision`
- Footprint: `CMP-SOIC`
- EE analogue: window comparator
- Evidence pattern: `ratio-classifier`
- Duty: Threshold decision.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `ratio-classifier` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `ratio-classifier` where the EE analogue `window comparator` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `ratio-classifier` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("ratio-classifier", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `CMP-SOIC`, family `decision`, rails `none`, evidence `ratio-classifier`. Completing on `"type": "` offers `ratio-classifier`.
- Compiler IR: `BindHandle` kind=`ratio-classifier` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `intent-classifier`

- Family: `decision`
- Footprint: `DEC-QFN`
- EE analogue: decoder
- Evidence pattern: `intent-classifier`
- Duty: Lexicon-adjacent. Flags, does not execute.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `intent-classifier` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `intent-classifier` where the EE analogue `decoder` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `intent-classifier` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("intent-classifier", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `DEC-QFN`, family `decision`, rails `none`, evidence `intent-classifier`. Completing on `"type": "` offers `intent-classifier`.
- Compiler IR: `BindHandle` kind=`intent-classifier` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `escalation-memory`

- Family: `decision`
- Footprint: `FF-DIP`
- EE analogue: flip-flop
- Evidence pattern: `escalation-memory`
- Duty: Holds a prior decision.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `escalation-memory` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `escalation-memory` where the EE analogue `flip-flop` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `escalation-memory` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("escalation-memory", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `FF-DIP`, family `decision`, rails `none`, evidence `escalation-memory`. Completing on `"type": "` offers `escalation-memory`.
- Compiler IR: `BindHandle` kind=`escalation-memory` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `evidence-gate`

- Family: `decision`
- Footprint: `AND-14`
- EE analogue: AND gate
- Evidence pattern: `evidence-gate`
- Duty: Evidence must be present.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `evidence-gate` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `evidence-gate` where the EE analogue `AND gate` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `evidence-gate` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("evidence-gate", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `AND-14`, family `decision`, rails `none`, evidence `evidence-gate`. Completing on `"type": "` offers `evidence-gate`.
- Compiler IR: `BindHandle` kind=`evidence-gate` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `layer-loader`

- Family: `decision`
- Footprint: `REG-SOT`
- EE analogue: voltage regulator
- Evidence pattern: `layer-loader`
- Duty: Binds a Layer (rail) into the circuit.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `layer-loader` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `layer-loader` where the EE analogue `voltage regulator` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `layer-loader` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("layer-loader", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `REG-SOT`, family `decision`, rails `none`, evidence `layer-loader`. Completing on `"type": "` offers `layer-loader`.
- Compiler IR: `BindHandle` kind=`layer-loader` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `oracle-discharge`

- Family: `decision`
- Footprint: `DCHG-SOT`
- EE analogue: bleeder
- Evidence pattern: `oracle-discharge`
- Duty: Releases an oracle hold.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `oracle-discharge` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `oracle-discharge` where the EE analogue `bleeder` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `oracle-discharge` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("oracle-discharge", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `DCHG-SOT`, family `decision`, rails `none`, evidence `oracle-discharge`. Completing on `"type": "` offers `oracle-discharge`.
- Compiler IR: `BindHandle` kind=`oracle-discharge` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `claim-gate`

- Family: `decision`
- Footprint: `LOCK-DIP`
- EE analogue: interlock
- Evidence pattern: `claim-gate`
- Duty: Claim must match.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `claim-gate` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `claim-gate` where the EE analogue `interlock` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `claim-gate` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("claim-gate", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `LOCK-DIP`, family `decision`, rails `none`, evidence `claim-gate`. Completing on `"type": "` offers `claim-gate`.
- Compiler IR: `BindHandle` kind=`claim-gate` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `config-lock`

- Family: `decision`
- Footprint: `JMP-HDR`
- EE analogue: jumper / lock
- Evidence pattern: `config-lock`
- Duty: Config is the mask. Do not mutate mid-flight.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `config-lock` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `config-lock` where the EE analogue `jumper / lock` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `config-lock` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("config-lock", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `JMP-HDR`, family `decision`, rails `none`, evidence `config-lock`. Completing on `"type": "` offers `config-lock`.
- Compiler IR: `BindHandle` kind=`config-lock` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `mpse-discharge`

- Family: `decision`
- Footprint: `MPSE-QFN`
- EE analogue: protection IC
- Evidence pattern: `mpse-discharge`
- Duty: MPSE rule discharge.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `mpse-discharge` on a card whose `meta.tier` forbids family `decision`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `mpse-discharge` where the EE analogue `protection IC` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `mpse-discharge` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("mpse-discharge", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `MPSE-QFN`, family `decision`, rails `none`, evidence `mpse-discharge`. Completing on `"type": "` offers `mpse-discharge`.
- Compiler IR: `BindHandle` kind=`mpse-discharge` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `evidence-machine`

- Family: `evidence`
- Footprint: `LOG-SOIC`
- EE analogue: logic analyzer front-end
- Evidence pattern: `evidence-machine`
- Duty: Evidence mill.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `evidence-machine` on a card whose `meta.tier` forbids family `evidence`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `evidence-machine` where the EE analogue `logic analyzer front-end` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `evidence-machine` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("evidence-machine", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `LOG-SOIC`, family `evidence`, rails `none`, evidence `evidence-machine`. Completing on `"type": "` offers `evidence-machine`.
- Compiler IR: `BindHandle` kind=`evidence-machine` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `audit-registry`

- Family: `evidence`
- Footprint: `ROM-DIP`
- EE analogue: fuse ROM
- Evidence pattern: `audit-registry`
- Duty: Append-only registry of claims.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `audit-registry` on a card whose `meta.tier` forbids family `evidence`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `audit-registry` where the EE analogue `fuse ROM` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `audit-registry` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("audit-registry", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `ROM-DIP`, family `evidence`, rails `none`, evidence `audit-registry`. Completing on `"type": "` offers `audit-registry`.
- Compiler IR: `BindHandle` kind=`audit-registry` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

### `sqlite-sink`

- Family: `deterministic`
- Footprint: `NVRAM-SOIC`
- EE analogue: NVRAM
- Evidence pattern: `sqlite-sink`
- Duty: Durable sink. Not a second journal.
- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.
- Caps / rails: `none`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.
- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.
- Absolute maximum ratings: do not place `sqlite-sink` on a card whose `meta.tier` forbids family `deterministic`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.
- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.
- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.
- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.
- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.
- Typical application: place `sqlite-sink` where the EE analogue `NVRAM` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.
- Illegal application: using `sqlite-sink` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.
- SDK constructor: `node("sqlite-sink", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.
- LSP hover: footprint `NVRAM-SOIC`, family `deterministic`, rails `none`, evidence `sqlite-sink`. Completing on `"type": "` offers `sqlite-sink`.
- Compiler IR: `BindHandle` kind=`sqlite-sink` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.
- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.

## Worked machine: Autoresearch (born die)

The Master Kernel emitted this circuit from `kernels/kernel-builder/fixtures/autoresearch.spec.json`.
It was not hand-written. Pinouts on disk:

```
kernels/autoresearch/
  workflow.json
  schema.ts
  driver.ts          # MockLlmLive + MockLlmFill, callModel, import Llm from core/caps
  proof.ts           # 16/16
  SKILL.md
  fixtures/golden.vars.json
  fixtures/empty-question.vars.json
  fixtures/fill-answer.vars.json
  circuit.json       # jesl-netlist-v1
  effect-program.ts  # compileCard + runProgram, commented batches
  aether-machine.ts  # Aether embedding
```

Identity: `kind=tier2-llm` `tier=2` `caps=[Shell,Fs,Llm]` `driver=research-live`.

Nodes:

1. `seed` gate — asserts `$.question` `matches` `.+`. Empty string FAIL@seed. `undefined !== ""` is true, so `ne ""` is illegal as a nonempty check.
2. `desk-context` pipeline — series R on the context branch.
3. `desk-evidence` pipeline — series R on the evidence branch.
4. `desk-architecture` pipeline — series R on the architecture branch.
5. `synthesis` prompt — `mode=llm`, bracket `{contract:json, repair.max:2, confidenceFloor:0.85}`. callModel. Outs alias `output|text|result|synth`.
6. `verify` gate — output matches `.+`, contains `:`, and does not contain `[FILL]`.
7. `prove` triplet-writer — `{pattern:research-finding, state:PASS, anchor:autoresearch:finding}`.
8. `sink` journal-sink — ground.

Edges / copper:

```
seed ──seed──► desk-context ──context──► synthesis ──output──► verify ──gate──► prove ──data──► sink
  ├────seed──► desk-evidence ──evidence──┘
  └────seed──► desk-architecture ──architecture┘
```

Ready-set batches (KCL):

```
batch 0: [seed]
batch 1: [desk-context, desk-evidence, desk-architecture]   ← current splits, timestamps may overlap
batch 2: [synthesis]
batch 3: [verify]
batch 4: [prove]
batch 5: [sink]
```

Fixtures (the flying probe):

| key | vars | mock | expect | at |
|---|---|---|---|---|
| golden | question = FINDING grammar contract | golden JSON | PASS | — |
| empty-question | question = "" | — | FAIL | seed |
| fill-answer | question nonempty | llm-returns-[FILL] | FAIL | verify |

Measured: `bun run kernels/autoresearch/proof.ts` → TOTAL 16 rows, 16 PASS, 0 FAIL.
Hostile emit of a nameless blueprint: exit 2, `BLUEPRINT_NAME_MISSING`, zero files.

FINDING grammar (machine-checkable):

```ts
Schema.Struct({
  answer: Schema.String.pipe(Schema.minLength(1), Schema.filter(s => !s.includes("[FILL]"))),
  xrefs: Schema.Array(Schema.String.pipe(Schema.filter(s => s.includes(":")))),
  open: Schema.Array(Schema.String)
})
```

MockLlmLive returns confidence 0.93 (≥ 0.85). MockLlmFill returns valid JSON whose answer is `[FILL]` so the prompt PASSes the json contract and verify BLOWS. That is the whole point of the `at` field.
### `[JESL UNKNOWN-NODE]`

- Fires when: kind or id not in the registry / duplicate id / bad edge endpoint.
- Remedy: fix the typo or append the kind (append-only).
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL UNKNOWN-NODE]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-unknown-node.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL UNKNOWN-NODE]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

### `[JESL CYCLE]`

- Fires when: back-edge in the channel graph.
- Remedy: break with a gate or re-arm via event-reactivate.
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL CYCLE]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-cycle.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL CYCLE]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

### `[JESL TIER-VIOLATION]`

- Fires when: generation node on a tier-1 machine.
- Remedy: raise meta.tier to 2 and add a bracket.
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL TIER-VIOLATION]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-tier-violation.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL TIER-VIOLATION]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

### `[JESL UNBRACKETED-GENERATION]`

- Fires when: tier-2 prompt/shadow-agent/subagent-dispatch without bracket.contract.
- Remedy: declare bracket.contract; generation is never unbracketed.
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL UNBRACKETED-GENERATION]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-unbracketed-generation.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL UNBRACKETED-GENERATION]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

### `[JESL CAP-UNBOUND]`

- Fires when: node requiredCaps not in boundCaps.
- Remedy: bind the Layer or drop the node.
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL CAP-UNBOUND]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-cap-unbound.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL CAP-UNBOUND]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

### `[JESL ORACLE-MISSING]`

- Fires when: oracle-gate with no oracle.
- Remedy: declare the oracle.
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL ORACLE-MISSING]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-oracle-missing.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL ORACLE-MISSING]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

### `[JESL CHANNEL-UNSET]`

- Fires when: assert path missing on inbound, or empty via.
- Remedy: name the copper; write the net before the read.
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL CHANNEL-UNSET]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-channel-unset.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL CHANNEL-UNSET]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

### `[JESL NO-SEED]`

- Fires when: run opened with no seed current.
- Remedy: write vars or a seed edge.
- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.
- Do not mint a sibling token. The vocabulary is frozen at eight.
- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.
- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.
- Diagnostic shape: `{ severity: Error, code: "[JESL NO-SEED]", node, field, message, expected, actual, remedy, offset, length }`.
- CLI: `jesl diagnose hostile-no-seed.json` → table, exit 1.
- Compiler IR: `{ op: "Halt", reason: "refusal", token: "[JESL NO-SEED]" }`. No Schedule after Halt.
- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.
- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.
- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.

## Gate table (commands you can run)

| id | command | want |
|---|---|---|
| G1 | `bun run kernels/autoresearch/proof.ts` | 16/16, FAIL@seed and FAIL@verify named |
| G2 | `inspect circuit.json rails` | Shell, Fs, Llm |
| G3 | `inspect aether-machine.ts ground` | journal:genesis |

A row is green only if you just ran the command. Do not copy a number from a poster.

# Depth pack — aether

This pack is plant law applied to **aether**. It is not filler. Every row is an operator identity you can violate and watch a token fire.

## Hostile cards (one per frozen token)

These are the flying-probe shorts. `jesl diagnose` must fire the named token. emit.ts of the equivalent KERNEL-SPEC must write zero files.

### Hostile `UNKNOWN-NODE`

kind `totally-unknown-kind-xyz` not in ALL_KINDS.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-unknown", "tier": 1 },
  "nodes": [{ "id": "n1", "type": "totally-unknown-kind-xyz" }],
  "edges": []
}
```

Want: `[JESL UNKNOWN-NODE]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

### Hostile `CYCLE`

back-edge a→b→a.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-cycle", "tier": 1 },
  "nodes": [{ "id": "a", "type": "gate" }, { "id": "b", "type": "pipeline" }],
  "edges": [{ "from": "a", "to": "b", "via": "x" }, { "from": "b", "to": "a", "via": "y" }]
}
```

Want: `[JESL CYCLE]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

### Hostile `TIER-VIOLATION`

prompt on a tier-1 card.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-tier", "tier": 1 },
  "nodes": [{ "id": "p", "type": "prompt", "bracket": { "contract": "json" } }],
  "edges": []
}
```

Want: `[JESL TIER-VIOLATION]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

### Hostile `UNBRACKETED-GENERATION`

tier-2 prompt, no bracket.contract.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-unbracketed", "tier": 2, "caps": ["Llm"], "driver": "research-live" },
  "nodes": [{ "id": "p", "type": "prompt" }],
  "edges": []
}
```

Want: `[JESL UNBRACKETED-GENERATION]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

### Hostile `CAP-UNBOUND`

prompt requires Llm, caps omit Llm.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-cap", "tier": 2, "caps": ["Shell"], "driver": "research-live" },
  "nodes": [{ "id": "p", "type": "prompt", "bracket": { "contract": "json" } }],
  "edges": []
}
```

Want: `[JESL CAP-UNBOUND]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

### Hostile `ORACLE-MISSING`

oracle-gate with no oracle declared.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-oracle", "tier": 1 },
  "nodes": [{ "id": "o", "type": "oracle-gate" }],
  "edges": []
}
```

Want: `[JESL ORACLE-MISSING]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

### Hostile `CHANNEL-UNSET`

empty via, or assert path not written.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-channel", "tier": 1 },
  "nodes": [{ "id": "g", "type": "gate" }, { "id": "s", "type": "journal-sink" }],
  "edges": [{ "from": "g", "to": "s", "via": "" }]
}
```

Want: `[JESL CHANNEL-UNSET]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

### Hostile `NO-SEED`

run opened with no seed current / empty vars and no inbound.

```json
{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-noseed", "tier": 1 },
  "nodes": [{ "id": "s", "type": "journal-sink" }],
  "edges": []
}
```

Want: `[JESL NO-SEED]` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.

If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.

## Glossary (operator identities, not vibes)

| term | identity |
|---|---|
| `card` | A typed JSON packet. `$schema: trident-workflow-v1`. The mask. Not live state. |
| `kernel` | An Effect-TS engine that consumes a card and writes a journal. Not a Python script. Not a prompt. |
| `KERNEL-SPEC` | The Master Kernel's input packet. identity + blueprint. emit.ts reads STRUCTURE. |
| `WorkflowDoc` | The Master Kernel's output packet and the object kernel's input. Recursion fuel. |
| `compileCard` | Construction. Returns CompiledProgram. NOTHING RUNS. |
| `runProgram` | Execution. FiberRuntime. Ready-set scheduler. The CPU. |
| `CompiledProgram` | The object file: doc, handles, capsRequirements, r, budget, runId, vars. |
| `handle` | NodeImpl resolved by getRegisteredImplSync(kind) after import nodes/index. FIX-1. |
| `kind` | A registered component. Append-only. Unknown spelling → UNKNOWN-NODE. |
| `family` | deterministic | decision | evidence | execution | generation | orchestration. |
| `via` | Named copper. Empty via → CHANNEL-UNSET. |
| `edge` | {from, to, via}. from/to must be real ids. |
| `net` | A via that has been written. Ready-set is inbound ⊆ written. |
| `channel` | The runtime map of written nets. Live state. Not the card. |
| `vars` | Mask overlay. Schema boundary Record<string,string>. compileCard({vars}) overlays. |
| `assert` | Gate drop. FAIL verdict if false. CHANNEL-UNSET if the path is missing. |
| `bracket` | Generation fuse. contract + repair.max + confidenceFloor. Required at tier 2. |
| `contract` | json | text | schema. Autoresearch uses json. |
| `repair.max` | Retries on bracket miss. Autoresearch = 2. Analogue of inductor energy. |
| `confidenceFloor` | Autoresearch = 0.85. MockLlmLive returns 0.93. |
| `cap` | A power rail. Shell Fs Http Llm ToolClient Subagent. |
| `Layer` | Host-provided cap implementation. Proofs provide MockLlmLive, never a live key. |
| `driver` | Required iff Llm ∈ caps. Autoresearch driver = research-live. |
| `tier` | 1 = no generation. 2 = generation allowed and must be bracketed. |
| `kernelKind` | tier1-machine | tier2-llm | lifecycle-stage | emitted-product. |
| `journal` | Append-only hash chain. prev→self. genesis is ground. |
| `triplet` | {pattern, state, anchor}. Evidence. executor.invoke is a lie. |
| `fixture` | Flying probe. golden PASS. negative FAIL@node. |
| `at` | The node id a negative fixture must FAIL at. Must be a real id. |
| `ready-set` | KCL. Nodes fire when inbound vias ⊆ written. Concurrent batch via Effect.forEach. |
| `batch` | A ready-set column. Autoresearch batch 1 is the three desks. |
| `IR` | Opcode listing. Not a second runtime. |
| `Effect source` | TypeScript that calls compileCard then runProgram. Not a trampoline. |
| `netlist` | jesl-netlist-v1. components, nets, rails, erc, ground. |
| `footprint` | The package drawing. GATE-SOT23, IC-GEN-QFN, PAD-GND, … |
| `DRC` | validateBlueprint / validateDoc. Design-rule check before copper. |
| `P&R` | Place (bind handles) and route (batches + nets). |
| `ICT` | JESL LSP diagnose. In-circuit test of the card as source. |
| `fab` | The Master Kernel. KERNEL-SPEC in, die directory out. |
| `die` | The emitted kernel directory. workflow, schema, driver, proof, SKILL, circuit, effect-program, aether-machine. |
| `pinout` | A file the die MUST have. Extra pinouts are not docs. |
| `MK-3` | Eight-node master: seed emit tsc-gate validate prove assert-sub receipt sink. |
| `AUDIT 1` | Card gauntlet: count, slug, kind, tier, caps, PLACEHOLDER, description floor. |
| `AUDIT 2` | Cross-constraints: kind↔tier↔caps↔driver. |
| `AUDIT 3` | Blueprint grammar. 15+ BLUEPRINT_* codes. Exit 2. Zero files. |
| `AUDIT 4a` | tsc --noEmit on the born die. |
| `AUDIT 4b` | In-process cast with registry handles. FIX-1. |
| `AUDIT 4c` | Generated proof.ts. Command + exit + table. |
| `FIX-1` | Child kinds from getRegisteredImplSync after import nodes/index. Never a forked map. |
| `mock-split` | The defect where CLI path stubs kinds that have real impls. Forbidden. |
| `LASME` | Lexicon, Actor, State Machine, Engine. Four layers. Do not merge. |
| `Lexicon` | High-pass / decoder. Flags. Does not execute cards. |
| `Actor` | Live fiber. Holds a cursor on the journal. Does not own scheduling. |
| `State Machine` | PAL. Permits. Must not call Llm. |
| `Engine` | The JESL kernel. runProgram. One Effect runtime. |
| `Aether` | Agents as circuit nodes. JESL as copper. Tokenflow as current. |
| `Paragon` | Talks by emitting JSON a Lexicon Machine turns into a legal JESL card. |
| `tokenflow` | Current. Named via current. Not a vibe. |
| `KCL` | Kirchhoff current law = ready-set. |
| `KVL` | Kirchhoff voltage law = cap path seed→sink powered. |
| `short` | CYCLE, or LASME layers merged. |
| `open` | CHANNEL-UNSET. |
| `fuse` | gate with nonempty asserts. Blows as FAIL. |
| `ground` | journal genesis. verifyChain walks back. |
| `Thevenin` | CompiledProgram. Internals equivalent to compileCard+runProgram. |
| `callModel` | The only legal Llm method. generate is a lie. |
| `MockLlmLive` | Proof Layer. confidence 0.93. Valid FINDING JSON. |
| `MockLlmFill` | Proof Layer. Valid JSON whose answer is [FILL]. verify BLOWS. |
| `FINDING` | {answer, xrefs[], open[]}. xrefs contain `:`. answer has no [FILL]. |
| `receipt` | jesl-receipt-v1. when, commands[{id,cmd,exit,pass}], tokens (the 8), summary. |
| `GREEN` | tsc + Effect script-test + Schema-decoded receipt. Nothing else. |
| `BLUEPRINT_*` | emit.ts admission. stderr JSON. exit 2. Not a [JESL …] token. |
| `workflow-machine` | Nested IC. Recursion. Child evidence from the global registry. |
| `journal-sink` | Ground pad. Every legal circuit ends here. |
| `prompt` | Analog IC. Needs Vcc=Llm. Needs bracket at tier 2. |
| `pipeline` | Series R. Alias outs: output, result, context, evidence, architecture, seed. |
| `SDK` | Component library + breadboard. spec.emit() ≡ emitKernel. |
| `LSP` | diagnose / complete / hover on the card. Effect-LSP on *.ts. |
| `AETHER BENCH` | The workbench. Circuit, Compiler, Research, Forge, SDK, Library. |
| `born` | Emitted by the Master Kernel. Autoresearch is born. Do not hand-write a sibling and call it born. |
| `hostile emit` | Admission that writes zero files. Cleanup-after-write is a lie. |
| `placeholder` | [FILL] or PLACEHOLDER_RE. Illegal in a FINDING and illegal in a KERNEL-SPEC description. |
| `FiberRuntime` | Effect's. The only CPU. Do not reimplement. |
| `R` | Effect environment. Caps live here. Missing R is a red squiggle under Effect-LSP. |
| `one Effect runtime` | No Python pytest as GREEN. No second trampoline. No forked executor. |
| `eight tokens` | UNKNOWN-NODE CYCLE TIER-VIOLATION UNBRACKETED-GENERATION CAP-UNBOUND ORACLE-MISSING CHANNEL-UNSET NO-SEED. |
| `ninth token` | Forbidden. emit admission codes are not a ninth. Your feelings about a FAIL are not a ninth. |

### `card`

A typed JSON packet. `$schema: trident-workflow-v1`. The mask. Not live state.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `kernel`

An Effect-TS engine that consumes a card and writes a journal. Not a Python script. Not a prompt.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `KERNEL-SPEC`

The Master Kernel's input packet. identity + blueprint. emit.ts reads STRUCTURE.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `WorkflowDoc`

The Master Kernel's output packet and the object kernel's input. Recursion fuel.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `compileCard`

Construction. Returns CompiledProgram. NOTHING RUNS.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `runProgram`

Execution. FiberRuntime. Ready-set scheduler. The CPU.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `CompiledProgram`

The object file: doc, handles, capsRequirements, r, budget, runId, vars.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `handle`

NodeImpl resolved by getRegisteredImplSync(kind) after import nodes/index. FIX-1.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `kind`

A registered component. Append-only. Unknown spelling → UNKNOWN-NODE.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `family`

deterministic | decision | evidence | execution | generation | orchestration.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `via`

Named copper. Empty via → CHANNEL-UNSET.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `edge`

{from, to, via}. from/to must be real ids.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `net`

A via that has been written. Ready-set is inbound ⊆ written.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `channel`

The runtime map of written nets. Live state. Not the card.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `vars`

Mask overlay. Schema boundary Record<string,string>. compileCard({vars}) overlays.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `assert`

Gate drop. FAIL verdict if false. CHANNEL-UNSET if the path is missing.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `bracket`

Generation fuse. contract + repair.max + confidenceFloor. Required at tier 2.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `contract`

json | text | schema. Autoresearch uses json.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `repair.max`

Retries on bracket miss. Autoresearch = 2. Analogue of inductor energy.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `confidenceFloor`

Autoresearch = 0.85. MockLlmLive returns 0.93.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `cap`

A power rail. Shell Fs Http Llm ToolClient Subagent.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Layer`

Host-provided cap implementation. Proofs provide MockLlmLive, never a live key.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `driver`

Required iff Llm ∈ caps. Autoresearch driver = research-live.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `tier`

1 = no generation. 2 = generation allowed and must be bracketed.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `kernelKind`

tier1-machine | tier2-llm | lifecycle-stage | emitted-product.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `journal`

Append-only hash chain. prev→self. genesis is ground.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `triplet`

{pattern, state, anchor}. Evidence. executor.invoke is a lie.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `fixture`

Flying probe. golden PASS. negative FAIL@node.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `at`

The node id a negative fixture must FAIL at. Must be a real id.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `ready-set`

KCL. Nodes fire when inbound vias ⊆ written. Concurrent batch via Effect.forEach.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `batch`

A ready-set column. Autoresearch batch 1 is the three desks.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `IR`

Opcode listing. Not a second runtime.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Effect source`

TypeScript that calls compileCard then runProgram. Not a trampoline.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `netlist`

jesl-netlist-v1. components, nets, rails, erc, ground.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `footprint`

The package drawing. GATE-SOT23, IC-GEN-QFN, PAD-GND, …

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `DRC`

validateBlueprint / validateDoc. Design-rule check before copper.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `P&R`

Place (bind handles) and route (batches + nets).

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `ICT`

JESL LSP diagnose. In-circuit test of the card as source.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `fab`

The Master Kernel. KERNEL-SPEC in, die directory out.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `die`

The emitted kernel directory. workflow, schema, driver, proof, SKILL, circuit, effect-program, aether-machine.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `pinout`

A file the die MUST have. Extra pinouts are not docs.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `MK-3`

Eight-node master: seed emit tsc-gate validate prove assert-sub receipt sink.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `AUDIT 1`

Card gauntlet: count, slug, kind, tier, caps, PLACEHOLDER, description floor.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `AUDIT 2`

Cross-constraints: kind↔tier↔caps↔driver.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `AUDIT 3`

Blueprint grammar. 15+ BLUEPRINT_* codes. Exit 2. Zero files.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `AUDIT 4a`

tsc --noEmit on the born die.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `AUDIT 4b`

In-process cast with registry handles. FIX-1.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `AUDIT 4c`

Generated proof.ts. Command + exit + table.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `FIX-1`

Child kinds from getRegisteredImplSync after import nodes/index. Never a forked map.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `mock-split`

The defect where CLI path stubs kinds that have real impls. Forbidden.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `LASME`

Lexicon, Actor, State Machine, Engine. Four layers. Do not merge.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Lexicon`

High-pass / decoder. Flags. Does not execute cards.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Actor`

Live fiber. Holds a cursor on the journal. Does not own scheduling.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `State Machine`

PAL. Permits. Must not call Llm.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Engine`

The JESL kernel. runProgram. One Effect runtime.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Aether`

Agents as circuit nodes. JESL as copper. Tokenflow as current.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Paragon`

Talks by emitting JSON a Lexicon Machine turns into a legal JESL card.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `tokenflow`

Current. Named via current. Not a vibe.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `KCL`

Kirchhoff current law = ready-set.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `KVL`

Kirchhoff voltage law = cap path seed→sink powered.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `short`

CYCLE, or LASME layers merged.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `open`

CHANNEL-UNSET.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `fuse`

gate with nonempty asserts. Blows as FAIL.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `ground`

journal genesis. verifyChain walks back.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `Thevenin`

CompiledProgram. Internals equivalent to compileCard+runProgram.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `callModel`

The only legal Llm method. generate is a lie.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `MockLlmLive`

Proof Layer. confidence 0.93. Valid FINDING JSON.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `MockLlmFill`

Proof Layer. Valid JSON whose answer is [FILL]. verify BLOWS.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `FINDING`

{answer, xrefs[], open[]}. xrefs contain `:`. answer has no [FILL].

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `receipt`

jesl-receipt-v1. when, commands[{id,cmd,exit,pass}], tokens (the 8), summary.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `GREEN`

tsc + Effect script-test + Schema-decoded receipt. Nothing else.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `BLUEPRINT_*`

emit.ts admission. stderr JSON. exit 2. Not a [JESL …] token.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `workflow-machine`

Nested IC. Recursion. Child evidence from the global registry.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `journal-sink`

Ground pad. Every legal circuit ends here.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `prompt`

Analog IC. Needs Vcc=Llm. Needs bracket at tier 2.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `pipeline`

Series R. Alias outs: output, result, context, evidence, architecture, seed.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `SDK`

Component library + breadboard. spec.emit() ≡ emitKernel.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `LSP`

diagnose / complete / hover on the card. Effect-LSP on *.ts.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `AETHER BENCH`

The workbench. Circuit, Compiler, Research, Forge, SDK, Library.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `born`

Emitted by the Master Kernel. Autoresearch is born. Do not hand-write a sibling and call it born.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `hostile emit`

Admission that writes zero files. Cleanup-after-write is a lie.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `placeholder`

[FILL] or PLACEHOLDER_RE. Illegal in a FINDING and illegal in a KERNEL-SPEC description.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `FiberRuntime`

Effect's. The only CPU. Do not reimplement.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `R`

Effect environment. Caps live here. Missing R is a red squiggle under Effect-LSP.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `one Effect runtime`

No Python pytest as GREEN. No second trampoline. No forked executor.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `eight tokens`

UNKNOWN-NODE CYCLE TIER-VIOLATION UNBRACKETED-GENERATION CAP-UNBOUND ORACLE-MISSING CHANNEL-UNSET NO-SEED.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

### `ninth token`

Forbidden. emit admission codes are not a ninth. Your feelings about a FAIL are not a ninth.

If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.

## Operator FAQ

### Q. Why JSON and not YAML?

JSON is the packet. Schema.decodeUnknown is the typecheck. YAML would be a second parser and a second way to lie about types.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why Effect and not a custom trampoline?

FiberRuntime is the CPU. A custom trampoline is a second kernel. One Effect runtime.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why not Python pytest as GREEN?

Python is a node (python-exec), not a kernel. GREEN is tsc + proof.ts + receipt.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why eight tokens, not nine?

A frozen vocabulary is a pinout. A ninth token is a new pin you soldered onto a frozen package.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why is FAIL not a refusal?

FAIL is a blown fuse. The circuit ran. Refusal is DRC: the circuit never powered. Mixing them hides the `at` field.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why write outbound on FAIL?

So a downstream `at` can observe the failing node. Empty-question still lets desks fire. Proof checks FAIL@seed.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why matches .+ and not ne ""?

undefined !== "" is true. ne "" PASSes an unset question. matches .+ is the nonempty fuse.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why callModel not generate?

The Llm cap pin is callModel. generate is a missing pin. Autoresearch driver imports Llm from core/caps.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why MockLlmFill exists?

To prove verify BLOWS on [FILL] after a json-valid prompt. Bracket PASSes, fuse BLOWS. That is the point of `at`.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why three desks?

Current split. Ready-set batch 1 is the concurrency proof. A single pipeline would not exercise KCL fan-out.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why journal-sink last?

Ground. An ungrounded circuit has no proof. verifyChain walks prev→self to genesis.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why FIX-1?

A forked kind map on the CLI path PASS-stubs real impls. Recursion must resolve from the global registry.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why extra pinouts?

circuit.json, effect-program.ts, aether-machine.ts are the packaged die. Docs that can go missing are not pinouts.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why hostile emit writes zero files?

Admission, not cleanup. A fab that pours then scraps is not a DRC.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why BLUEPRINT_* is not a token?

Tokens are for cards under compile/diagnose. Admission codes are for KERNEL-SPEC under emit. Different packets, different pins.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why driver required iff Llm?

An analog IC needs Vcc. A digital PAL must not have a floating analog rail 'just in case'.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why tier 2 for Autoresearch?

It has a prompt. Generation on tier 1 is TIER-VIOLATION.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why bracket.contract json?

FINDING is a Schema.Struct. Text contract would not pin xrefs-contain-colon.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why repair.max 2?

Two recharges of the generation inductor. Then the fuse (verify) or the floor.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why confidenceFloor 0.85?

MockLlmLive 0.93 PASSes. A 0.5 mock would fail the IC, not the verify fuse. Pin the floor so the mock is honest.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why not mutate the card mid-flight?

The card is the mask. Live state lives on channels. Overlay vars is a new mask, not an in-place edit.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why LASME must not merge?

Four ICs tied Vcc-to-GND. Lexicon flags, Actor fibers, PAL permits, Engine runs. Merge is a short.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why Aether = circuit?

Because the operators are identities. If it would short a board, it is an illegal kernel.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why SDK builders?

Without them every kernel is a snowflake JSON. spec.emit() is the fab from TypeScript.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why LSP on JSON?

Because JESL is a language. Unknown kinds, cycles, unbracketed generation must be red squiggles on the card.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why Effect-LSP on .ts?

Floating Effect and missing R must be red. That is how agents are forced to think in Effect by default.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why one Master Kernel card?

Eight nodes, pinned roster. Do not reorder. proof pins master.idRoster.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why validate is workflow-machine?

Recursion. The born die is cast by the same runProgram that will run it in production.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why tsc-gate before validate?

A die that does not typecheck is not a die. Channel law: emit stdout fans to both; tscOk sequences tsc-gate into validate.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why prove is shell-exec of proof.ts?

The generated script-test is the flying probe. A number without a command is not a gate.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why receipts?

Schema-decoded {when, commands, tokens, summary}. Posters are not GREEN.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why no live LLM in proofs?

Proofs must be deterministic. Mock Layers. Live rail is user-initiated on AETHER BENCH, capped, owner-quota.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why XAI_API_KEY server-only?

The key spends the owner's quota. Never VITE_. Never client. Live button is opt-in.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why browser simulate is not FiberRuntime?

The bench is honest. Browser CPU mocks nodes. The plant bun proof is the GREEN receipt.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why 1000-line bibles?

Because a one-page metaphor is how layers get merged. Density is the DRC on the docs.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why Autoresearch must be born, not hand-written?

The Master Kernel is the fab. A hand-written sibling proves nothing about the fab.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why evidence.pattern must not be executor.invoke?

That pattern is a stub. Real kinds stamp real patterns: gate.assert, prompt.call-model, journal-sink.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why Schema boundary vars are strings?

Unknown overlays exist at compileCard, but the mask stays strings so the packet stays typed.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why maxNodesFiring?

Budget. A runaway ready-set is a short. The scheduler is not unbounded.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

### Q. Why event-reactivate instead of a back-edge?

Time-separated re-entry is legal. A back-edge is CYCLE. Re-arm is the only legal way to appear cyclic.

Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.

## DRC rulebook

| id | law |
|---|---|
| R1 unique ids | Two nodes with the same id is UNKNOWN-NODE (duplicate), not a merge. |
| R2 known kinds | type/kind ∈ ALL_KINDS. Append-only registry. No ad-hoc strings. |
| R3 acyclic | Channel graph has no back-edge. Re-arm via event-reactivate. |
| R4 endpoints exist | edge.from and edge.to are real ids. |
| R5 via nonempty | via is a non-empty net name. |
| R6 generation bracketed at tier 2 | prompt / shadow-agent / subagent-dispatch carry bracket.contract. |
| R7 no generation at tier 1 | TIER-VIOLATION. |
| R8 caps bound | requiredCaps ⊆ boundCaps / meta.caps. |
| R9 driver iff Llm | Llm ∈ caps ⇔ driver named. Both directions. |
| R10 kind↔tier | tier1-machine ⇒ tier 1 and Llm ∉ caps. tier2-llm ⇒ tier 2 and Llm ∈ caps. |
| R11 description floor | If present, ≥ 20 characters and not PLACEHOLDER. |
| R12 slug | name matches /^[a-z0-9][a-z0-9-]*$/. |
| R13 golden fixture | KERNEL-SPEC must declare golden.expect PASS. |
| R14 negative at | at is a real node id. |
| R15 ground | A legal circuit has a journal-sink. Proofs walk the chain to genesis. |
| R16 schema pin | $schema is exactly trident-workflow-v1. |
| R17 Effect pin | effect ^3.22. Do not upgrade ad-hoc. |
| R18 FIX-1 | import nodes/index then getRegisteredImplSync. Never a forked map. |
| R19 construction ≠ execution | compileCard does not run. runProgram runs. |
| R20 one CPU | No second trampoline. emitEffectSource prints compileCard+runProgram. |
| R21 eight tokens | No ninth. |
| R22 hostile emit zero files | Admission, not cleanup. |
| R23 LASME discrete | Do not merge Lexicon+Actor+StateMachine+Engine. |
| R24 proofs mock Llm | Effect.provide(MockLlmLive | MockLlmFill). Never spend API in proof.ts. |
| R25 callModel | Prompt impl calls Llm.callModel. generate is illegal. |
| R26 outbound on FAIL | Write the net so `at` can see it. |
| R27 nonempty fuse is matches .+ | ne "" is illegal as a nonempty check. |
| R28 FINDING grammar | answer nonempty, no [FILL], xrefs contain colon. |
| R29 extra pinouts | circuit.json, effect-program.ts, aether-machine.ts on every born die. |
| R30 GREEN | tsc + proof.ts + receipt. pytest is not GREEN. |

### R1 unique ids

Two nodes with the same id is UNKNOWN-NODE (duplicate), not a merge.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R2 known kinds

type/kind ∈ ALL_KINDS. Append-only registry. No ad-hoc strings.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R3 acyclic

Channel graph has no back-edge. Re-arm via event-reactivate.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R4 endpoints exist

edge.from and edge.to are real ids.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R5 via nonempty

via is a non-empty net name.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R6 generation bracketed at tier 2

prompt / shadow-agent / subagent-dispatch carry bracket.contract.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R7 no generation at tier 1

TIER-VIOLATION.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R8 caps bound

requiredCaps ⊆ boundCaps / meta.caps.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R9 driver iff Llm

Llm ∈ caps ⇔ driver named. Both directions.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R10 kind↔tier

tier1-machine ⇒ tier 1 and Llm ∉ caps. tier2-llm ⇒ tier 2 and Llm ∈ caps.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R11 description floor

If present, ≥ 20 characters and not PLACEHOLDER.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R12 slug

name matches /^[a-z0-9][a-z0-9-]*$/.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R13 golden fixture

KERNEL-SPEC must declare golden.expect PASS.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R14 negative at

at is a real node id.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R15 ground

A legal circuit has a journal-sink. Proofs walk the chain to genesis.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R16 schema pin

$schema is exactly trident-workflow-v1.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R17 Effect pin

effect ^3.22. Do not upgrade ad-hoc.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R18 FIX-1

import nodes/index then getRegisteredImplSync. Never a forked map.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R19 construction ≠ execution

compileCard does not run. runProgram runs.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R20 one CPU

No second trampoline. emitEffectSource prints compileCard+runProgram.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R21 eight tokens

No ninth.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R22 hostile emit zero files

Admission, not cleanup.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R23 LASME discrete

Do not merge Lexicon+Actor+StateMachine+Engine.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R24 proofs mock Llm

Effect.provide(MockLlmLive | MockLlmFill). Never spend API in proof.ts.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R25 callModel

Prompt impl calls Llm.callModel. generate is illegal.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R26 outbound on FAIL

Write the net so `at` can see it.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R27 nonempty fuse is matches .+

ne "" is illegal as a nonempty check.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R28 FINDING grammar

answer nonempty, no [FILL], xrefs contain colon.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R29 extra pinouts

circuit.json, effect-program.ts, aether-machine.ts on every born die.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

### R30 GREEN

tsc + proof.ts + receipt. pytest is not GREEN.

A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.

## Autoresearch channel walk (KCL)

Seed vars: `{ question }` is pre-written onto the channel map at compileCard.

```
t0  written = { question }
    ready   = [seed]                     because seed asserts $.question (in vars)
batch 0 invoke seed
    if question matches .+  → PASS, write via seed
    else                    → FAIL, write via seed anyway (at=seed can see it)

t1  written = { question, seed }
    ready   = [desk-context, desk-evidence, desk-architecture]
    KCL fan-out: three inbound currents are the SAME net `seed`.
    Timestamps on this batch MAY overlap. That is the concurrency proof.
batch 1 invoke three pipelines
    each writes its outbound: context | evidence | architecture
    alias outs also include output, result, seed so a via of those names still resolves

t2  written = { question, seed, context, evidence, architecture }
    ready   = [synthesis]                all three inbound vias present
batch 2 invoke prompt.callModel
    requires Llm cap (else CAP-UNBOUND at compile, not here)
    requires bracket.contract json
    outs alias output, text, result, synth
    write via output

t3  written includes output
    ready   = [verify]
batch 3 invoke gate
    asserts: output matches .+, contains :, does not contain [FILL]
    FAIL@verify on MockLlmFill
    write via gate

t4  ready = [prove]
batch 4 triplet-writer stamps {pattern:research-finding, state:PASS, anchor:autoresearch:finding}
    write via data

t5  ready = [sink]
batch 5 journal-sink seals the chain. ground.

Stuck graph: remaining nodes, no ready set → CHANNEL-UNSET (or a cycle that should have refused at compile).

## Full Effect translation (Autoresearch)

This is what `@jesl/sdk` `emitEffectSource` prints. It is a listing. It is not a second runtime.

```ts
// Generated by @jesl/sdk compile — translation of the card, not a second runtime.
// compileCard is construction; runProgram is the FiberRuntime. Do not trampoline here.
import { Effect } from "effect"
import { compileCard, toRunContext } from "../core/compiler"
import { runProgram } from "../core/executor"
import "../nodes/index"

const doc = { /* WorkflowDoc: 8 nodes, 9 edges, $schema trident-workflow-v1 */ }
const vars = {} as Record<string, string>
const caps = ["Shell", "Fs", "Llm"] as const

// batch 0: seed
// batch 1: desk-context, desk-evidence, desk-architecture
// batch 2: synthesis
// batch 3: verify
// batch 4: prove
// batch 5: sink

export const program = Effect.gen(function* () {
  const compiled = yield* compileCard(doc, { vars })
  const ctx = toRunContext(compiled, new Set(caps))
  return yield* runProgram(compiled.doc, ctx)
})
```

IR opcodes in order:

1. Decode
2. Validate nodes=8
3. BindHandle seed/gate, desk-context/pipeline, desk-evidence/pipeline, desk-architecture/pipeline, synthesis/prompt, verify/gate, prove/triplet-writer, sink/journal-sink
4. RequireCap synthesis Llm
5. BracketCheck synthesis json
6. WriteVar question
7. Schedule [seed]
8. Invoke seed, WriteNet seed, Journal invoke, Journal verdict
9. Schedule [desk-context, desk-evidence, desk-architecture]
10. Invoke each desk, WriteNet context|evidence|architecture, Journal ×2 each
11. Schedule [synthesis]
12. Invoke synthesis, WriteNet output, Journal, BracketCheck, Journal
13. Schedule [verify] … [prove] … [sink]
14. Halt pass  (or Halt fail if a fixture is a negative)

A refusal Halt has a token. There is no Schedule after Halt.

## Anti-patterns (illegal circuits)

### Hand-writing Autoresearch and calling it born

The fab is emit.ts. A sibling folder proves the human, not the Master Kernel.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### executor.invoke as evidence.pattern

Stub. Real patterns: gate.assert, prompt.call-model, journal-sink, …

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### pytest as GREEN

Python is a node. GREEN is tsc + proof.ts + receipt.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### print('all tests pass')

A number without a command is not a gate.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### ne "" as nonempty

undefined !== "" is true. Use matches .+.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Llm.generate

The pin is callModel.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Forked kind map on the CLI

mock-split. FIX-1 forbids it.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Mutating card JSON mid-flight

The card is the mask. Overlay vars.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Merging LASME

Short. Four ICs, four jobs.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Ninth [JESL …] token

Frozen at eight. BLUEPRINT_* is not a token.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### emit writes then deletes on refusal

Admission, not cleanup. Zero files.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Skipping bracket because the prompt 'looks structured'

UNBRACKETED-GENERATION. Looks are not a fuse.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Live LLM inside proof.ts

Proofs provide MockLlmLive / MockLlmFill.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Custom trampoline in effect-program.ts

Must call compileCard then runProgram.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Replacing a real impl with a stub

RegistryFrozenError. Append-only.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Using python-exec as the prove path

Foreign socket, not the kernel.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Warning-and-continue on DRC

Refuse or construct. Never pour illegal copper.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Treating FAIL as refusal

FAIL ran. Refusal did not. `at` depends on the difference.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Empty journal-sink

Ungrounded. No proof.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Prose in place of a node

Machines emit cards, not essays.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Dynamic kind invention

ALL_KINDS is the catalog. Unknown → UNKNOWN-NODE.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Driver without Llm

DRIVER_WITHOUT_LLM. A rail with no IC.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Llm without driver

DRIVER_MISSING_WHEN_LLM. An IC with no rail name.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### tier2-llm at tier 1

KIND_TIER_MISMATCH.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Back-edge 'for retry'

CYCLE. Retry is retry-chain or repair.max, not a short.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Sharing one Layer across LASME

Regulator per rail. Do not daisy-chain Vcc into the PAL.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Browser simulate claimed as GREEN

Honest mock. GREEN is bun run kernels/autoresearch/proof.ts.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### VITE_XAI_API_KEY

The key is server-only. Live rail is a button, not a page-load.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Counting it() without running

The script-test is the instrument. Not the file length.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

### Gold-plating the card with unused nodes

Unreachable nodes refuse (BLUEPRINT_NODE_UNREACHABLE) or they are dead copper.

If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.

## Receipt schema (the only GREEN poster)

```ts
// jesl-receipt-v1
{
  when: string,              // ISO time the command ran
  cwd: string,
  bun: string,               // e.g. 1.4.2
  effect: "3.22",
  tokens: [                  // MUST equal the eight, in this order
    "[JESL UNKNOWN-NODE]",
    "[JESL CYCLE]",
    "[JESL TIER-VIOLATION]",
    "[JESL UNBRACKETED-GENERATION]",
    "[JESL CAP-UNBOUND]",
    "[JESL ORACLE-MISSING]",
    "[JESL CHANNEL-UNSET]",
    "[JESL NO-SEED]"
  ],
  commands: Array<{
    id: string,
    cmd: string,
    exit: number,
    wantExit: number,
    ms: number,
    stdout: string,
    stderr: string,
    pass: boolean
  }>,
  summary: { total: number, pass: number, fail: number }
}
```

A receipt whose `tokens.length !== 8` is itself a FAIL. A receipt whose commands were not just run is a poster. `public/jesl/live.json` is the plant's last measured receipt.

Born Autoresearch proof rows (want 16/16):

- fixture.golden.verdict PASS
- fixture.empty-question.at FAIL@seed
- fixture.fill-answer.at FAIL@verify
- fixture.*.no-invoke-lie (executor.invoke absent)
- pinout.workflow.json / schema.ts / driver.ts / proof.ts / SKILL.md
- pinout.circuit.json / effect-program.ts / aether-machine.ts
- journal chain verifies
- MockLlm via callModel, import Llm from core/caps

## PCB stackup (LASME × Aether × JESL)

Think four copper layers. Do not via-stitch them into one plane.

```
TOP    Lexicon     HPF-LC / decoder     flags only
INNER1 Actor       live fiber           cursor on the journal
INNER2 State PAL   PAL-16V8             permits / transitions, never Llm
BOTTOM Engine      SoC / JESL kernel    runProgram, one Effect runtime
PLANE  Caps        Vcc rails            Shell Fs Http Llm ToolClient Subagent
CORE   Journal     GND plane            genesis → hash chain
SOLDER JESL        copper               named vias, ready-set KCL
MASK   Schema      pinout               trident-workflow-v1 / KERNEL-SPEC
SILK   SKILL.md    legend               trigger, inputs, outputs, when
FAB    Master      eight-node           seed emit tsc-gate validate prove assert-sub receipt sink
ICT    LSP         flying probe         diagnose / complete / hover
ATE    proof.ts    bed of nails         golden PASS, FAIL@node
```

Aether Agents sit on BOTTOM as packaged dies. Their balls are kinds. The solder is JESL. Current is tokenflow. If you pour Lexicon flags into the Engine's scheduler, you shorted INNER1 to BOTTOM.

Paragon talks by emitting JSON. That JSON is still untyped electricity until a Lexicon Machine turns it into a card that **already passes** the compiler. Raw JSON on the bus is illegal.

Worked current:

1. A question arrives on the seed net (vars).
2. The fuse (gate) admits or blows.
3. Current splits across three series-R desks (batch 1).
4. The analog IC (prompt) is powered from Llm, filtered by bracket.json.
5. The window comparator (verify) checks nonempty, colon, not-[FILL].
6. The test point (triplet-writer) stamps the finding.
7. Current dumps to GND (journal-sink).
8. The oscilloscope (verifyChain) confirms continuity to genesis.

## SDK compared to Python SDK and Pi SDK

| move | Python SDK | Raspberry Pi / hardware SDK | JESL SDK |
|---|---|---|---|
| install | `pip install` | apt + headers | bun + `@jesl/sdk` barrel |
| types | dataclasses / pydantic | C headers / pinouts | Effect Schema + TypeScript |
| place component | `Component(id=…)` | drop a 0805 on the board | `gate(id)`, `prompt(id).llm()` |
| pour copper | wire list | netlist / PCB traces | `trace(from,to,via)` |
| rails | env vars | Vcc / GND planes | `.caps("Shell","Fs","Llm")` |
| DRC | mypy + tests | ERC/DRC in KiCad | `diagnose()` + `validateDoc` |
| fab | none | fab house | `spec.emit()` ≡ Master Kernel `emitKernel` |
| ICT | pytest | flying probe / ICT fixture | `jesl diagnose` + proof.ts |
| CPU | CPython | the MCU | Effect FiberRuntime via `runProgram` |
| object file | .pyc | .hex / .elf | `CompiledProgram` |
| extra pinouts | none | gerbers, BOM, pick-and-place | circuit.json, effect-program.ts, aether-machine.ts |

The point of the JESL SDK is the same as a hardware SDK: you do not invent a resistor. You place one from the library, name the nets, declare the rails, and the fab either admits the mask or writes zero files.

Fluent session (Autoresearch, abridged):

```ts
import { spec, gate, pipeline, prompt, triplet, sink, trace } from "@jesl/sdk"

const research = spec("autoresearch")
  .kind("tier2-llm").tier(2)
  .caps("Shell", "Fs", "Llm")
  .driver("research-live")
  .describe("Parallel desks to LLM synthesis to mechanical verify to evidence triplets. Born by the Master Kernel.")
  .nodes(
    gate("seed").assert("question", "matches", ".+"),
    pipeline("desk-context"),
    pipeline("desk-evidence"),
    pipeline("desk-architecture"),
    prompt("synthesis").llm().setBracket({
      contract: "json",
      repair: { target: "json", max: 2 },
      confidenceFloor: 0.85,
    }),
    gate("verify")
      .assert("output", "matches", ".+")
      .assert("output", "matches", ":")
      .assert("output", "matches", "^(?!.*\\[FILL\\]).*"),
    triplet("prove", { pattern: "research-finding", state: "PASS", anchor: "autoresearch:finding" }),
    sink("sink"),
  )
  .traces(
    trace("seed", "desk-context", "seed"),
    trace("seed", "desk-evidence", "seed"),
    trace("seed", "desk-architecture", "seed"),
    trace("desk-context", "synthesis", "context"),
    trace("desk-evidence", "synthesis", "evidence"),
    trace("desk-architecture", "synthesis", "architecture"),
    trace("synthesis", "verify", "output"),
    trace("verify", "prove", "gate"),
    trace("prove", "sink", "data"),
  )
  .golden({ question: "What is the FINDING grammar contract?" })
  .negative("empty-question", { question: "" }, { expect: "FAIL", at: "seed" })
  .negative("fill-answer", { question: "x" }, { expect: "FAIL", at: "verify", mock: "llm-returns-[FILL]" })

research.diagnose()  // [] if green
research.compile()   // IR + Effect source
research.netlist()   // jesl-netlist-v1
```

Round-trip: `toWorkflow().$schema === "trident-workflow-v1"`. Node kinds ⊆ ALL_KINDS. That is the breadboard test in `tests/sdk.test.ts`.

## emit.ts admission codes (not tokens)

Exit 2. stderr JSON `{ok:false,error,missing}`. **Zero files written.** Do not confuse with `[JESL …]`.

| code | fires |
|---|---|
| `BLUEPRINT_NOT_OBJECT` | the KERNEL-SPEC blueprint is not an object |
| `BLUEPRINT_NAME_MISSING` | name absent — hostile fixture used by the Master Kernel proof |
| `BLUEPRINT_NAME_INVALID` | name fails /^[a-z0-9][a-z0-9-]*$/ |
| `BLUEPRINT_DESCRIPTION_MISSING` | description absent or under floor |
| `BLUEPRINT_KIND_UNKNOWN` | identity.kind not in the archetype enum |
| `BLUEPRINT_TIER_INVALID` | tier not 1|2 |
| `BLUEPRINT_CAP_UNKNOWN` | a cap not in Shell Fs Http Llm ToolClient Subagent |
| `KIND_TIER_MISMATCH` | tier1-machine at tier 2, or tier2-llm at tier 1 |
| `DRIVER_MISSING_WHEN_LLM` | Llm ∈ caps, driver unnamed |
| `DRIVER_WITHOUT_LLM` | driver named, Llm ∉ caps |
| `BLUEPRINT_NODES_EMPTY` | no components |
| `BLUEPRINT_NODE_ID_MISSING` | a node has no id |
| `BLUEPRINT_NODE_ID_DUPLICATE` | two components share an id |
| `BLUEPRINT_NODE_KIND_UNKNOWN` | kind not in ALL_KINDS |
| `BLUEPRINT_BRACKET_MISSING` | tier-2 generation without bracket.contract |
| `BLUEPRINT_EDGES_MISSING` | no copper |
| `BLUEPRINT_EDGE_FROM_UNKNOWN` | from is not a real id |
| `BLUEPRINT_EDGE_TO_UNKNOWN` | to is not a real id |
| `BLUEPRINT_EDGE_VIA_MISSING` | via empty |
| `BLUEPRINT_NODE_UNREACHABLE` | a component with no path from seed — includes cycle leftovers |
| `BLUEPRINT_GOLDEN_FIXTURE_MISSING` | no golden PASS fixture |
| `BLUEPRINT_FIXTURE_EXPECT_INVALID` | expect not PASS|FAIL |
| `BLUEPRINT_NEGATIVE_AT_UNKNOWN` | at is not a real node id |
| `BLUEPRINT_SKILL_MISSING` | SKILL.md payload absent |

### `BLUEPRINT_NOT_OBJECT`

the KERNEL-SPEC blueprint is not an object.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NAME_MISSING`

name absent — hostile fixture used by the Master Kernel proof.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NAME_INVALID`

name fails /^[a-z0-9][a-z0-9-]*$/.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_DESCRIPTION_MISSING`

description absent or under floor.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_KIND_UNKNOWN`

identity.kind not in the archetype enum.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_TIER_INVALID`

tier not 1|2.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_CAP_UNKNOWN`

a cap not in Shell Fs Http Llm ToolClient Subagent.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `KIND_TIER_MISMATCH`

tier1-machine at tier 2, or tier2-llm at tier 1.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `DRIVER_MISSING_WHEN_LLM`

Llm ∈ caps, driver unnamed.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `DRIVER_WITHOUT_LLM`

driver named, Llm ∉ caps.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NODES_EMPTY`

no components.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NODE_ID_MISSING`

a node has no id.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NODE_ID_DUPLICATE`

two components share an id.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NODE_KIND_UNKNOWN`

kind not in ALL_KINDS.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_BRACKET_MISSING`

tier-2 generation without bracket.contract.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_EDGES_MISSING`

no copper.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_EDGE_FROM_UNKNOWN`

from is not a real id.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_EDGE_TO_UNKNOWN`

to is not a real id.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_EDGE_VIA_MISSING`

via empty.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NODE_UNREACHABLE`

a component with no path from seed — includes cycle leftovers.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_GOLDEN_FIXTURE_MISSING`

no golden PASS fixture.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_FIXTURE_EXPECT_INVALID`

expect not PASS|FAIL.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_NEGATIVE_AT_UNKNOWN`

at is not a real node id.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

### `BLUEPRINT_SKILL_MISSING`

SKILL.md payload absent.

The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.

## Bracket grammar (generation fuse)

```ts
bracket: {
  contract: "json" | "text" | "schema",
  repair?: { target: "json" | "text", max: number },  // Autoresearch max=2
  confidenceFloor?: number                            // Autoresearch 0.85
}
```

Laws:

- Present at tier 2 on every generation kind (prompt, shadow-agent, subagent-dispatch).
- Absent at tier 1 because generation is already TIER-VIOLATION there.
- `contract: json` means the model output must parse. Repair retries ≤ max.
- `confidenceFloor` is checked against the Layer's reported confidence. MockLlmLive = 0.93.
- The fuse is compile-time (UNBRACKETED-GENERATION) AND run-time (repair then verify gate).
- Autoresearch splits the job: prompt holds the json contract; verify holds nonempty / colon / not-[FILL]. That way MockLlmFill (valid json, [FILL] answer) PASSes the IC and BLOWS the window comparator. Two instruments, two `at`s.

Illegal:

- "I'll add the bracket later."
- Putting the bracket only in SKILL.md prose.
- Putting the bracket on the node envelope vs config — the runtime reads **both** (`node.bracket` and `config.bracket`) because cards have been authored both ways. Prefer the envelope.
- Using repair.max as a way to call a second kernel.

## Registry law (FIX-1, append-only)

1. `ALL_KINDS` in `core/registry.ts` is the catalog. Append-only.
2. Each kind has a NodeImpl. Real modules live under `nodes/`. `nodes/index.ts` wires them.
3. `getRegisteredImplSync(kind)` is the only resolver. The Master Kernel validate node (workflow-machine) uses this. Proofs use this. The CLI uses this.
4. Replacing a real impl with a stub throws `RegistryFrozenError`.
5. A forked map on the CLI path is mock-split. It will PASS-stub kinds that have real impls and the recursion will lie.
6. SDK `KINDS` must equal `ALL_KINDS`. `tests/sdk.test.ts` pins this.
7. Browser bench `src/lib/jesl/kinds.ts` mirrors the catalog for the schematic. It is a pinout copy, not a second registry. Do not let them drift.
8. Unknown spelling → `[JESL UNKNOWN-NODE]`. Do not "helpfully" coerce.
9. Generation kinds: prompt, shadow-agent, subagent-dispatch. Bracket required at tier 2.
10. Evidence kinds must stamp real patterns. `executor.invoke` is the stub pattern and is a lie in a proof table.

Adding a component (the only legal path):

1. Append to ALL_KINDS.
2. Implement NodeImpl in `nodes/<kind>.ts`.
3. Wire in `nodes/index.ts` if not self-registering.
4. Add footprint in `sdk/circuit.ts` and `src/lib/jesl/kinds.ts`.
5. Add hover in LSP.
6. Add a fixture that exercises PASS and a named FAIL if the kind can FAIL.
7. Do not add a ninth token for the new kind's feelings.

## Born Autoresearch pinout dump

Identity:

```
name:        autoresearch
kind:        tier2-llm
tier:        2
caps:        Shell, Fs, Llm
driver:      research-live
$schema:     trident-workflow-v1
born by:     kernels/kernel-builder/emit.ts
spec:        kernels/kernel-builder/fixtures/autoresearch.spec.json
proof:       bun run kernels/autoresearch/proof.ts  →  16/16 PASS
```

Files the fab must write (and the proof asserts exist):

```
workflow.json          trident-workflow-v1 card
schema.ts              FINDING Schema.Struct
driver.ts              MockLlmLive + MockLlmFill, callModel, import Llm from core/caps
proof.ts               16-row script-test
SKILL.md               trigger, inputs, outputs, when
fixtures/golden.vars.json
fixtures/empty-question.vars.json
fixtures/fill-answer.vars.json
circuit.json           jesl-netlist-v1
effect-program.ts      compileCard + runProgram, commented batches
aether-machine.ts      Aether embedding, ground journal:genesis
```

FINDING Schema:

```ts
Schema.Struct({
  answer: Schema.String.pipe(Schema.minLength(1), Schema.filter(s => !s.includes("[FILL]"))),
  xrefs: Schema.Array(Schema.String.pipe(Schema.filter(s => s.includes(":")))),
  open: Schema.Array(Schema.String)
})
```

Ready-set batches:

```
[seed]
[desk-context, desk-evidence, desk-architecture]
[synthesis]
[verify]
[prove]
[sink]
```

That listing is also the comment block in effect-program.ts. If the comments drift from scheduleBatches(workflow.json), the pinout is a lie.

## Operator drills (aether)

### Drill 01 — place `gate`

Focus `aether`. Place footprint `GATE-SOT23` (EE: comparator / fuse) on a breadboard card.
Family `deterministic`. Evidence `gate.assert`. Duty: Admits or blows. Asserts on inbound nets or vars. Empty asserts = closed switch..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 02 — place `pipeline`

Focus `aether`. Place footprint `R-0805` (EE: series resistor) on a breadboard card.
Family `deterministic`. Evidence `pipeline`. Duty: Transforms current along a trace. Alias outs: output, result, context, evidence, architecture, seed..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 03 — place `parallel`

Focus `aether`. Place footprint `MIRROR-SOIC` (EE: current mirror) on a breadboard card.
Family `deterministic`. Evidence `parallel`. Duty: Explicit splitter. Ready-set concurrency is the real parallel..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 04 — place `prompt`

Focus `aether`. Place footprint `IC-GEN-QFN` (EE: analog IC (needs Vcc=Llm)) on a breadboard card.
Family `generation`. Evidence `prompt.call-model`. Duty: callModel, never generate. Tier-2 requires bracket.contract. Outs: output, text, result, synth..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 05 — place `triplet-writer`

Focus `aether`. Place footprint `TP-PROBE` (EE: test point) on a breadboard card.
Family `deterministic`. Evidence `triplet-writer`. Duty: Stamps {pattern,state,anchor}. Probe, not a source..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 06 — place `journal-sink`

Focus `aether`. Place footprint `PAD-GND` (EE: ground pad) on a breadboard card.
Family `deterministic`. Evidence `journal-sink`. Duty: Seals the chain. Ground reference. Every legal circuit ends here..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 07 — place `math-eval`

Focus `aether`. Place footprint `ALU-DIP` (EE: combinational ALU) on a breadboard card.
Family `decision`. Evidence `math-eval`. Duty: config.env + expr tree. Used by scope-check..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 08 — place `shell-exec`

Focus `aether`. Place footprint `CONN-BENCH` (EE: bench PSU connector) on a breadboard card.
Family `execution`. Evidence `shell-exec`. Duty: Host IO. Master Kernel emit, tsc-gate, prove..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 09 — place `workflow-machine`

Focus `aether`. Place footprint `IC-NEST` (EE: nested IC / SoC) on a breadboard card.
Family `decision`. Evidence `workflow-machine`. Duty: Recursion. Child handles FROM THE REGISTRY (FIX-1)..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 10 — place `circuit-breaker`

Focus `aether`. Place footprint `BRK-DIN` (EE: breaker) on a breadboard card.
Family `deterministic`. Evidence `circuit-breaker`. Duty: Opens on fault. Does not invent a 9th token..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 11 — place `pause`

Focus `aether`. Place footprint `C-0805` (EE: capacitor) on a breadboard card.
Family `deterministic`. Evidence `pause`. Duty: Stores charge, discharges later..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 12 — place `state-machine`

Focus `aether`. Place footprint `PAL-16V8` (EE: PAL / FSM) on a breadboard card.
Family `deterministic`. Evidence `state-machine`. Duty: Transition table. Permits. Must not call Llm..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 13 — place `event-filter`

Focus `aether`. Place footprint `HPF-LC` (EE: high-pass filter) on a breadboard card.
Family `deterministic`. Evidence `event-filter`. Duty: Lexicon flags only. Must not execute cards..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 14 — place `synapse`

Focus `aether`. Place footprint `MUX-SOIC` (EE: mux) on a breadboard card.
Family `decision`. Evidence `synapse`. Duty: Decision mux. Selects a branch..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 15 — place `oracle-gate`

Focus `aether`. Place footprint `ORCL-DIP` (EE: reference IC) on a breadboard card.
Family `deterministic`. Evidence `oracle-gate`. Duty: Missing oracle → [JESL ORACLE-MISSING]..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 16 — place `file-io`

Focus `aether`. Place footprint `CONN-FS` (EE: storage connector) on a breadboard card.
Family `execution`. Evidence `file-io`. Duty: Filesystem rail. requiredCaps Fs..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 17 — place `http-request`

Focus `aether`. Place footprint `CONN-ETH` (EE: line driver) on a breadboard card.
Family `execution`. Evidence `http-request`. Duty: Http rail..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 18 — place `python-exec`

Focus `aether`. Place footprint `CONN-PY` (EE: foreign socket) on a breadboard card.
Family `execution`. Evidence `python-exec`. Duty: Foreign runtime. Not a second JESL kernel. Not the prove path..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 19 — place `subagent-dispatch`

Focus `aether`. Place footprint `IC-AGENT-QFN` (EE: daughtercard) on a breadboard card.
Family `generation`. Evidence `subagent-dispatch`. Duty: Generation. Bracket required at tier 2..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 20 — place `machine`

Focus `aether`. Place footprint `SOC-BGA` (EE: SoC) on a breadboard card.
Family `deterministic`. Evidence `machine`. Duty: Generic machine envelope..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 21 — place `capture-engine`

Focus `aether`. Place footprint `ADC-TSSOP` (EE: ADC) on a breadboard card.
Family `deterministic`. Evidence `capture-engine`. Duty: Samples a signal onto a net..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 22 — place `replay-source`

Focus `aether`. Place footprint `SRC-OSC` (EE: signal generator) on a breadboard card.
Family `deterministic`. Evidence `replay-source`. Duty: Replays journal current..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 23 — place `retry-chain`

Focus `aether`. Place footprint `L-0805` (EE: inductor) on a breadboard card.
Family `deterministic`. Evidence `retry-chain`. Duty: Energy stored in flight. Retries analogue..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 24 — place `fallback-chain`

Focus `aether`. Place footprint `DIODE-SOD` (EE: flyback diode) on a breadboard card.
Family `deterministic`. Evidence `fallback-chain`. Duty: Alternate path on fault..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 25 — place `cron-trigger`

Focus `aether`. Place footprint `CLK-OSC` (EE: clock oscillator) on a breadboard card.
Family `deterministic`. Evidence `cron-trigger`. Duty: Time base..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 26 — place `event-reactivate`

Focus `aether`. Place footprint `REARM-DIP` (EE: re-arm switch) on a breadboard card.
Family `deterministic`. Evidence `event-reactivate`. Duty: Legal way to break a cycle: re-arm via event, never a back-edge..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 27 — place `ratio-classifier`

Focus `aether`. Place footprint `CMP-SOIC` (EE: window comparator) on a breadboard card.
Family `decision`. Evidence `ratio-classifier`. Duty: Threshold decision..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 28 — place `intent-classifier`

Focus `aether`. Place footprint `DEC-QFN` (EE: decoder) on a breadboard card.
Family `decision`. Evidence `intent-classifier`. Duty: Lexicon-adjacent. Flags, does not execute..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 29 — place `escalation-memory`

Focus `aether`. Place footprint `FF-DIP` (EE: flip-flop) on a breadboard card.
Family `decision`. Evidence `escalation-memory`. Duty: Holds a prior decision..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 30 — place `evidence-gate`

Focus `aether`. Place footprint `AND-14` (EE: AND gate) on a breadboard card.
Family `decision`. Evidence `evidence-gate`. Duty: Evidence must be present..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 31 — place `layer-loader`

Focus `aether`. Place footprint `REG-SOT` (EE: voltage regulator) on a breadboard card.
Family `decision`. Evidence `layer-loader`. Duty: Binds a Layer (rail) into the circuit..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 32 — place `oracle-discharge`

Focus `aether`. Place footprint `DCHG-SOT` (EE: bleeder) on a breadboard card.
Family `decision`. Evidence `oracle-discharge`. Duty: Releases an oracle hold..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 33 — place `claim-gate`

Focus `aether`. Place footprint `LOCK-DIP` (EE: interlock) on a breadboard card.
Family `decision`. Evidence `claim-gate`. Duty: Claim must match..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 34 — place `config-lock`

Focus `aether`. Place footprint `JMP-HDR` (EE: jumper / lock) on a breadboard card.
Family `decision`. Evidence `config-lock`. Duty: Config is the mask. Do not mutate mid-flight..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 35 — place `mpse-discharge`

Focus `aether`. Place footprint `MPSE-QFN` (EE: protection IC) on a breadboard card.
Family `decision`. Evidence `mpse-discharge`. Duty: MPSE rule discharge..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 36 — place `evidence-machine`

Focus `aether`. Place footprint `LOG-SOIC` (EE: logic analyzer front-end) on a breadboard card.
Family `evidence`. Evidence `evidence-machine`. Duty: Evidence mill..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 37 — place `audit-registry`

Focus `aether`. Place footprint `ROM-DIP` (EE: fuse ROM) on a breadboard card.
Family `evidence`. Evidence `audit-registry`. Duty: Append-only registry of claims..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 38 — place `sqlite-sink`

Focus `aether`. Place footprint `NVRAM-SOIC` (EE: NVRAM) on a breadboard card.
Family `deterministic`. Evidence `sqlite-sink`. Duty: Durable sink. Not a second journal..
Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.
Illegal: inventing a sibling kind because this one 'doesn't feel right'.

### Drill 39 — fire `[JESL UNKNOWN-NODE]`

Focus `aether`. Author a hostile card that kind or id not in the registry / duplicate id / bad edge endpoint.
Want: diagnose Error `[JESL UNKNOWN-NODE]`. Remedy: fix the typo or append the kind (append-only).
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 40 — fire `[JESL CYCLE]`

Focus `aether`. Author a hostile card that back-edge in the channel graph.
Want: diagnose Error `[JESL CYCLE]`. Remedy: break with a gate or re-arm via event-reactivate.
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 41 — fire `[JESL TIER-VIOLATION]`

Focus `aether`. Author a hostile card that generation node on a tier-1 machine.
Want: diagnose Error `[JESL TIER-VIOLATION]`. Remedy: raise meta.tier to 2 and add a bracket.
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 42 — fire `[JESL UNBRACKETED-GENERATION]`

Focus `aether`. Author a hostile card that tier-2 prompt/shadow-agent/subagent-dispatch without bracket.contract.
Want: diagnose Error `[JESL UNBRACKETED-GENERATION]`. Remedy: declare bracket.contract; generation is never unbracketed.
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 43 — fire `[JESL CAP-UNBOUND]`

Focus `aether`. Author a hostile card that node requiredCaps not in boundCaps.
Want: diagnose Error `[JESL CAP-UNBOUND]`. Remedy: bind the Layer or drop the node.
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 44 — fire `[JESL ORACLE-MISSING]`

Focus `aether`. Author a hostile card that oracle-gate with no oracle.
Want: diagnose Error `[JESL ORACLE-MISSING]`. Remedy: declare the oracle.
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 45 — fire `[JESL CHANNEL-UNSET]`

Focus `aether`. Author a hostile card that assert path missing on inbound, or empty via.
Want: diagnose Error `[JESL CHANNEL-UNSET]`. Remedy: name the copper; write the net before the read.
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 46 — fire `[JESL NO-SEED]`

Focus `aether`. Author a hostile card that run opened with no seed current.
Want: diagnose Error `[JESL NO-SEED]`. Remedy: write vars or a seed edge.
Want: compile Halt refusal with this token. Want: no Schedule after Halt.
Illegal: turning the refusal into a FAIL so the card 'still runs'.

### Drill 47 — Master `seed`

Focus `aether`. Node 01 of MK-3 is `seed` kind `gate`. Audit: admit the run, write seed.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 48 — Master `emit`

Focus `aether`. Node 02 of MK-3 is `emit` kind `shell-exec`. Audit: AUDIT 1+2+3 write the die, stdout = WorkflowDoc.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 49 — Master `tsc-gate`

Focus `aether`. Node 03 of MK-3 is `tsc-gate` kind `shell-exec`. Audit: AUDIT 4a bunx tsc --noEmit.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 50 — Master `validate`

Focus `aether`. Node 04 of MK-3 is `validate` kind `workflow-machine`. Audit: AUDIT 4b recurse, workflowKey stdout, FIX-1.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 51 — Master `prove`

Focus `aether`. Node 05 of MK-3 is `prove` kind `shell-exec`. Audit: AUDIT 4c generated proof.ts.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 52 — Master `assert-sub`

Focus `aether`. Node 06 of MK-3 is `assert-sub` kind `gate`. Audit: verdict==PASS and exitCode==0.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 53 — Master `receipt`

Focus `aether`. Node 07 of MK-3 is `receipt` kind `triplet-writer`. Audit: stamp master-kernel.built.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 54 — Master `sink`

Focus `aether`. Node 08 of MK-3 is `sink` kind `journal-sink`. Audit: seal the chain.
Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.
Illegal: reordering, dropping tsc-gate, or proving with pytest.

### Drill 55 — IR `Decode`

Focus `aether`. `Decode`: JSON.parse + Schema.decodeUnknown(WorkflowDoc|KernelSpec).
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 56 — IR `Validate`

Focus `aether`. `Validate`: unique ids, known kinds, acyclic, brackets, caps/driver.
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 57 — IR `BindHandle`

Focus `aether`. `BindHandle`: getRegisteredImplSync(kind) — FIX-1, never a forked map.
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 58 — IR `RequireCap`

Focus `aether`. `RequireCap`: rail the node needs (Llm, Shell, Fs, Http, …).
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 59 — IR `WriteVar`

Focus `aether`. `WriteVar`: pre-write card.vars onto the channel map.
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 60 — IR `Schedule`

Focus `aether`. `Schedule`: ready-set batch: inbound vias ⊆ written.
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 61 — IR `Invoke`

Focus `aether`. `Invoke`: handle.invoke({node, inbound}, ctx).
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 62 — IR `WriteNet`

Focus `aether`. `WriteNet`: outputs[via] ?? outputs.default ?? {ok:1}.
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 63 — IR `Journal`

Focus `aether`. `Journal`: invoke row then verdict row; self = hash(canonical+prev).
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 64 — IR `BracketCheck`

Focus `aether`. `BracketCheck`: generation fuse: contract string present at tier 2.
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

### Drill 65 — IR `Halt`

Focus `aether`. `Halt`: pass | fail | refusal+token.
Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).
Illegal: executing the opcode in a second trampoline.

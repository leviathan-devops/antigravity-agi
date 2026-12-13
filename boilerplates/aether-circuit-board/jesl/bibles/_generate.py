#!/usr/bin/env python3
"""Generate six dense JESL bibles from plant facts. No [FILL]."""
from pathlib import Path

KINDS = [
    ("gate", "deterministic", "GATE-SOT23", "comparator / fuse", "gate.assert", "Admits or blows. Asserts on inbound nets or vars. Empty asserts = closed switch."),
    ("pipeline", "deterministic", "R-0805", "series resistor", "pipeline", "Transforms current along a trace. Alias outs: output, result, context, evidence, architecture, seed."),
    ("parallel", "deterministic", "MIRROR-SOIC", "current mirror", "parallel", "Explicit splitter. Ready-set concurrency is the real parallel."),
    ("prompt", "generation", "IC-GEN-QFN", "analog IC (needs Vcc=Llm)", "prompt.call-model", "callModel, never generate. Tier-2 requires bracket.contract. Outs: output, text, result, synth."),
    ("triplet-writer", "deterministic", "TP-PROBE", "test point", "triplet-writer", "Stamps {pattern,state,anchor}. Probe, not a source."),
    ("journal-sink", "deterministic", "PAD-GND", "ground pad", "journal-sink", "Seals the chain. Ground reference. Every legal circuit ends here."),
    ("math-eval", "decision", "ALU-DIP", "combinational ALU", "math-eval", "config.env + expr tree. Used by scope-check."),
    ("shell-exec", "execution", "CONN-BENCH", "bench PSU connector", "shell-exec", "Host IO. Master Kernel emit, tsc-gate, prove."),
    ("workflow-machine", "decision", "IC-NEST", "nested IC / SoC", "workflow-machine", "Recursion. Child handles FROM THE REGISTRY (FIX-1)."),
    ("circuit-breaker", "deterministic", "BRK-DIN", "breaker", "circuit-breaker", "Opens on fault. Does not invent a 9th token."),
    ("pause", "deterministic", "C-0805", "capacitor", "pause", "Stores charge, discharges later."),
    ("state-machine", "deterministic", "PAL-16V8", "PAL / FSM", "state-machine", "Transition table. Permits. Must not call Llm."),
    ("event-filter", "deterministic", "HPF-LC", "high-pass filter", "event-filter", "Lexicon flags only. Must not execute cards."),
    ("synapse", "decision", "MUX-SOIC", "mux", "synapse", "Decision mux. Selects a branch."),
    ("oracle-gate", "deterministic", "ORCL-DIP", "reference IC", "oracle-gate", "Missing oracle → [JESL ORACLE-MISSING]."),
    ("file-io", "execution", "CONN-FS", "storage connector", "file-io", "Filesystem rail. requiredCaps Fs."),
    ("http-request", "execution", "CONN-ETH", "line driver", "http-request", "Http rail."),
    ("python-exec", "execution", "CONN-PY", "foreign socket", "python-exec", "Foreign runtime. Not a second JESL kernel. Not the prove path."),
    ("subagent-dispatch", "generation", "IC-AGENT-QFN", "daughtercard", "subagent-dispatch", "Generation. Bracket required at tier 2."),
    ("machine", "deterministic", "SOC-BGA", "SoC", "machine", "Generic machine envelope."),
    ("capture-engine", "deterministic", "ADC-TSSOP", "ADC", "capture-engine", "Samples a signal onto a net."),
    ("replay-source", "deterministic", "SRC-OSC", "signal generator", "replay-source", "Replays journal current."),
    ("retry-chain", "deterministic", "L-0805", "inductor", "retry-chain", "Energy stored in flight. Retries analogue."),
    ("fallback-chain", "deterministic", "DIODE-SOD", "flyback diode", "fallback-chain", "Alternate path on fault."),
    ("cron-trigger", "deterministic", "CLK-OSC", "clock oscillator", "cron-trigger", "Time base."),
    ("event-reactivate", "deterministic", "REARM-DIP", "re-arm switch", "event-reactivate", "Legal way to break a cycle: re-arm via event, never a back-edge."),
    ("ratio-classifier", "decision", "CMP-SOIC", "window comparator", "ratio-classifier", "Threshold decision."),
    ("intent-classifier", "decision", "DEC-QFN", "decoder", "intent-classifier", "Lexicon-adjacent. Flags, does not execute."),
    ("escalation-memory", "decision", "FF-DIP", "flip-flop", "escalation-memory", "Holds a prior decision."),
    ("evidence-gate", "decision", "AND-14", "AND gate", "evidence-gate", "Evidence must be present."),
    ("layer-loader", "decision", "REG-SOT", "voltage regulator", "layer-loader", "Binds a Layer (rail) into the circuit."),
    ("oracle-discharge", "decision", "DCHG-SOT", "bleeder", "oracle-discharge", "Releases an oracle hold."),
    ("claim-gate", "decision", "LOCK-DIP", "interlock", "claim-gate", "Claim must match."),
    ("config-lock", "decision", "JMP-HDR", "jumper / lock", "config-lock", "Config is the mask. Do not mutate mid-flight."),
    ("mpse-discharge", "decision", "MPSE-QFN", "protection IC", "mpse-discharge", "MPSE rule discharge."),
    ("evidence-machine", "evidence", "LOG-SOIC", "logic analyzer front-end", "evidence-machine", "Evidence mill."),
    ("audit-registry", "evidence", "ROM-DIP", "fuse ROM", "audit-registry", "Append-only registry of claims."),
    ("sqlite-sink", "deterministic", "NVRAM-SOIC", "NVRAM", "sqlite-sink", "Durable sink. Not a second journal."),
]

TOKENS = [
    ("[JESL UNKNOWN-NODE]", "kind or id not in the registry / duplicate id / bad edge endpoint", "fix the typo or append the kind (append-only)"),
    ("[JESL CYCLE]", "back-edge in the channel graph", "break with a gate or re-arm via event-reactivate"),
    ("[JESL TIER-VIOLATION]", "generation node on a tier-1 machine", "raise meta.tier to 2 and add a bracket"),
    ("[JESL UNBRACKETED-GENERATION]", "tier-2 prompt/shadow-agent/subagent-dispatch without bracket.contract", "declare bracket.contract; generation is never unbracketed"),
    ("[JESL CAP-UNBOUND]", "node requiredCaps not in boundCaps", "bind the Layer or drop the node"),
    ("[JESL ORACLE-MISSING]", "oracle-gate with no oracle", "declare the oracle"),
    ("[JESL CHANNEL-UNSET]", "assert path missing on inbound, or empty via", "name the copper; write the net before the read"),
    ("[JESL NO-SEED]", "run opened with no seed current", "write vars or a seed edge"),
]

OPS = [
    ("Decode", "JSON.parse + Schema.decodeUnknown(WorkflowDoc|KernelSpec)"),
    ("Validate", "unique ids, known kinds, acyclic, brackets, caps/driver"),
    ("BindHandle", "getRegisteredImplSync(kind) — FIX-1, never a forked map"),
    ("RequireCap", "rail the node needs (Llm, Shell, Fs, Http, …)"),
    ("WriteVar", "pre-write card.vars onto the channel map"),
    ("Schedule", "ready-set batch: inbound vias ⊆ written"),
    ("Invoke", "handle.invoke({node, inbound}, ctx)"),
    ("WriteNet", "outputs[via] ?? outputs.default ?? {ok:1}"),
    ("Journal", "invoke row then verdict row; self = hash(canonical+prev)"),
    ("BracketCheck", "generation fuse: contract string present at tier 2"),
    ("Halt", "pass | fail | refusal+token"),
]

MASTER = [
    ("seed", "gate", "admit the run, write seed"),
    ("emit", "shell-exec", "AUDIT 1+2+3 write the die, stdout = WorkflowDoc"),
    ("tsc-gate", "shell-exec", "AUDIT 4a bunx tsc --noEmit"),
    ("validate", "workflow-machine", "AUDIT 4b recurse, workflowKey stdout, FIX-1"),
    ("prove", "shell-exec", "AUDIT 4c generated proof.ts"),
    ("assert-sub", "gate", "verdict==PASS and exitCode==0"),
    ("receipt", "triplet-writer", "stamp master-kernel.built"),
    ("sink", "journal-sink", "seal the chain"),
]


def kinds_table():
    lines = [
        "| kind | family | footprint | EE analogue | evidence | duty |",
        "|---|---|---|---|---|---|",
    ]
    for k, fam, fp, ee, ev, duty in KINDS:
        lines.append(f"| `{k}` | {fam} | {fp} | {ee} | `{ev}` | {duty} |")
    return "\n".join(lines)


def kind_sections():
    out = []
    for k, fam, fp, ee, ev, duty in KINDS:
        rails = "Llm" if fam == "generation" else ("Shell" if k in ("shell-exec", "python-exec") else ("Fs" if k == "file-io" else ("Http" if k == "http-request" else "none")))
        out += [
            f"### `{k}`",
            "",
            f"- Family: `{fam}`",
            f"- Footprint: `{fp}`",
            f"- EE analogue: {ee}",
            f"- Evidence pattern: `{ev}`",
            f"- Duty: {duty}",
            "- Pin law: inbound vias must be written before invoke. Outbound vias are written even on FAIL so a downstream `at` can observe the failing node.",
            f"- Caps / rails: `{rails}`. If this kind is generation, `Llm` is on the rail. If this kind is shell-exec, `Shell` is on the rail. If this kind is file-io, `Fs` is on the rail.",
            "- Refusal: unknown spelling of this kind is `[JESL UNKNOWN-NODE]`, not a new token.",
            f"- Absolute maximum ratings: do not place `{k}` on a card whose `meta.tier` forbids family `{fam}`. Generation on tier 1 is `[JESL TIER-VIOLATION]`. Generation on tier 2 without `bracket.contract` is `[JESL UNBRACKETED-GENERATION]`.",
            "- Pin 1 (in): the inbound via. Missing copper → `[JESL CHANNEL-UNSET]`.",
            "- Pin 2 (out): the named outbound via. Always written after invoke, PASS or FAIL.",
            "- Pin 3 (power): only present if the kind declares `requiredCaps`. Floating Vcc → `[JESL CAP-UNBOUND]`.",
            "- Pin 4 (GND): every legal circuit eventually dumps this node's current into `journal-sink`. Ungrounded dies have no proof.",
            f"- Typical application: place `{k}` where the EE analogue `{ee}` would sit on a board. Autoresearch uses gate, pipeline, prompt, triplet-writer, journal-sink. Master Kernel uses gate, shell-exec, workflow-machine, triplet-writer, journal-sink.",
            f"- Illegal application: using `{k}` as a second interpreter, a pytest runner, a live LLM inside a proof, or a way to mint a 9th `[JESL …]` token.",
            f"- SDK constructor: `node(\"{k}\", id)` or a named helper (`gate`, `pipeline`, `prompt`, `triplet`, `sink`) when one exists.",
            f"- LSP hover: footprint `{fp}`, family `{fam}`, rails `{rails}`, evidence `{ev}`. Completing on `\"type\": \"` offers `{k}`.",
            f"- Compiler IR: `BindHandle` kind=`{k}` then `RequireCap` for each rail then `Invoke` inside a `Schedule` batch.",
            "- Construction ≠ execution: the compiler binds the handle. `runProgram` invokes it. Do not call `executor.invoke` from a proof and stamp PASS.",
            "",
        ]
    return "\n".join(out)


def token_sections():
    out = []
    for code, fires, remedy in TOKENS:
        slug = code.replace("[JESL ", "").replace("]", "").lower()
        out += [
            f"### `{code}`",
            "",
            f"- Fires when: {fires}.",
            f"- Remedy: {remedy}.",
            "- This is a **refusal**, not a FAIL verdict. The card does not run. emit.ts writes **zero files** if the equivalent admission code fires on a KERNEL-SPEC.",
            "- Do not mint a sibling token. The vocabulary is frozen at eight.",
            "- Worked card: a one-node or two-node hostile JSON that produces this code under `compileText` / `jesl diagnose` / `validateDoc`.",
            "- Operator action: read `field` + `actual` + `remedy` on the TaggedError. Do not grep logs for 'error'.",
            f"- Diagnostic shape: `{{ severity: Error, code: \"{code}\", node, field, message, expected, actual, remedy, offset, length }}`.",
            f"- CLI: `jesl diagnose hostile-{slug}.json` → table, exit 1.",
            "- Compiler IR: `{ op: \"Halt\", reason: \"refusal\", token: \"" + code + "\" }`. No Schedule after Halt.",
            "- SDK: `diagnose(text)` returns this code. `compile(text).token` equals this code. `emitEffectSource` prints a comment, not a trampoline.",
            "- Master Kernel: BLUEPRINT_* admission codes on emit.ts are stderr + exit 2, **not** this token and **not** a ninth token. Hostile emit writes zero files.",
            "- EE analogue: a DRC violation. The fab does not pour copper. It does not 'try anyway'.",
            "",
        ]
    return "\n".join(out)


def autoresearch_walk():
    return """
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
""".strip()


def ir_walk():
    lines = ["## IR opcode catalog", ""]
    for op, duty in OPS:
        lines += [f"### `{op}`", "", f"{duty}.", ""]
        lines.append(f"This opcode is emitted by `compileToIr` in both `@jesl/sdk` and the browser bench. It is **not** executed by a second trampoline. `runProgram` is the CPU. `{op}` is the listing the assembler prints so a human can see place-and-route.")
        lines.append("")
    lines.append("Autoresearch listing (abridged):")
    lines.append("")
    lines.append("```")
    lines.append('{ op: "Decode" }')
    lines.append('{ op: "Validate", nodes: 8 }')
    lines.append('{ op: "BindHandle", node: "seed", kind: "gate" }')
    lines.append('{ op: "BindHandle", node: "synthesis", kind: "prompt" }')
    lines.append('{ op: "RequireCap", node: "synthesis", cap: "Llm" }')
    lines.append('{ op: "BracketCheck", node: "synthesis", contract: "json" }')
    lines.append('{ op: "WriteVar", name: "question" }')
    lines.append('{ op: "Schedule", batch: ["seed"] }')
    lines.append('{ op: "Schedule", batch: ["desk-context","desk-evidence","desk-architecture"] }')
    lines.append('{ op: "Schedule", batch: ["synthesis"] }')
    lines.append('{ op: "Halt", reason: "pass" }')
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def ee_sections():
    pairs = [
        ("Voltage (V)", "Caps / Layers", "A node with requiredCaps Llm on an unbound rail is an IC with Vcc floating. [JESL CAP-UNBOUND]."),
        ("Current (I)", "Tokenflow on named vias", "A net is written exactly when its upstream node invokes. Ready-set is KCL: sum of inbound currents must be present before the node fires."),
        ("Resistance (R)", "Gates / asserts", "A gate drops voltage if the assert fails (FAIL verdict) or opens the circuit if the net is missing (CHANNEL-UNSET refusal)."),
        ("Capacitance (C)", "pause / state-machine memory", "Stores charge, releases later. Escalation-memory is a flip-flop."),
        ("Inductance (L)", "retry-chain", "Energy stored in flight. You cannot dump retry current instantly without a flyback path (fallback-chain)."),
        ("Ground", "journal genesis", "verifyChain walks prev→self hashes back to genesis. An ungrounded circuit has no proof."),
        ("Fuse", "gate with nonempty asserts", "Blows as FAIL, does not mint a 9th token."),
        ("Breaker", "circuit-breaker", "Opens on fault class. Reset is explicit."),
        ("Regulator", "layer-loader", "Takes a host rail and emits a stable Layer."),
        ("Connector", "shell-exec / file-io / http-request", "Off-board IO. Never the prove path for the kernel's own correctness."),
        ("Nested IC", "workflow-machine", "A SoC whose balls are child kinds resolved from the GLOBAL registry (FIX-1)."),
        ("Test point", "triplet-writer", "Oscilloscope probe. Stamps a triplet onto the ground net."),
        ("ADC", "capture-engine", "Samples an analog host event onto a digital net."),
        ("Clock", "cron-trigger", "Time base. Not a scheduler replacement for FiberRuntime."),
        ("Mux", "synapse", "Selects a branch. Decision, not generation."),
        ("PAL", "state-machine", "Transition table. Permits. Must not call Llm — that would be an analog IC on a digital PAL, a short."),
        ("High-pass", "event-filter", "Lexicon. Flags only."),
        ("Re-arm", "event-reactivate", "The legal way to appear cyclic: time-separated re-entry, not a back-edge."),
        ("DRC", "validateBlueprint / validateDoc", "Design-rule check before copper is poured. Hostile emit writes zero files."),
        ("P&R", "compileToIr + schedule", "Place (bind handles) and route (batches + nets)."),
        ("ICT", "JESL LSP diagnose", "In-circuit test of the card as source."),
        ("Flying probe", "proof.ts fixtures", "Golden PASS, named FAIL@node."),
        ("Oscilloscope", "journal + verifyChain", "Every invoke/verdict is a sample. The chain is the proof."),
        ("EMC / leakage", "caps not bound", "A generation IC leaking onto a tier-1 board is TIER-VIOLATION or CAP-UNBOUND."),
        ("Thevenin", "CompiledProgram", "The kernel is boxed: pinout + rails + ground. Internals equivalent to compileCard+runProgram."),
        ("Kirchhoff KCL", "ready-set", "A node may not fire until every inbound via is written."),
        ("Kirchhoff KVL", "cap path", "A path from seed to sink must be powered end-to-end. Llm must be on the rail if a prompt sits on the path."),
        ("Ohm", "assert drop", "V = IR analogue: the assert is the drop. Fail the assert, FAIL the node, current still written downstream so `at` can see it."),
        ("Short", "cycle", "[JESL CYCLE]. Also: merging Lexicon+Actor+StateMachine+Engine into one kernel — four ICs tied Vcc-to-GND."),
        ("Open", "CHANNEL-UNSET", "A pin with no copper."),
    ]
    lines = ["## EE operator table", "", "| quantity | JESL | law |", "|---|---|---|"]
    for q, j, law in pairs:
        lines.append(f"| {q} | {j} | {law} |")
    lines.append("")
    for q, j, law in pairs:
        lines += [f"### {q} ≡ {j}", "", law, ""]
        lines.append("This mapping is an operator identity, not a metaphor you can drop when inconvenient. If a proposed design violates the EE row, it is an illegal circuit. Do not add a software exception.")
        lines.append("")
    return "\n".join(lines)


def sdk_catalog():
    methods = [
        ("spec(name)", "open a KERNEL-SPEC builder"),
        (".kind(k)", "tier1-machine | tier2-llm | lifecycle-stage | emitted-product"),
        (".tier(1|2)", "explicit, cross-validated against kind"),
        (".caps(...rails)", "Shell Fs Http Llm ToolClient Subagent"),
        (".driver(name)", "required iff Llm ∈ caps"),
        (".describe(s)", "SKILL.md + meta.description, floor 20c if present"),
        (".nodes(...)", "place components"),
        (".traces(...)", "pour copper"),
        (".var(k,v)", "mask vars, strings only at Schema boundary"),
        (".golden(vars)", "PASS fixture"),
        (".negative(name, vars, {expect, at, mock})", "FAIL fixture with named at"),
        (".skill({trigger,inputs,outputs,when})", "SKILL.md payload"),
        (".toWorkflow()", "trident-workflow-v1 object"),
        (".toSpec()", "KERNEL-SPEC roster"),
        (".json()", "pretty card"),
        (".diagnose()", "LSP on the card"),
        (".compile()", "IR + Effect source"),
        (".netlist()", "jesl-netlist-v1"),
        ("gate(id).assert(path, op, value)", "fuse"),
        ("pipeline(id)", "series R"),
        ("prompt(id).llm().setBracket(b)", "generation IC"),
        ("triplet(id, {pattern,state,anchor})", "test point"),
        ("sink(id)", "ground pad"),
        ("trace(from,to,via)", "named net"),
        ("diagnose(text)", "LSP"),
        ("complete(text, offset)", "kind/cap/bracket snippets"),
        ("hover(text, offset)", "footprint + rails"),
        ("compileToIr(doc)", "opcode listing"),
        ("emitEffectSource(doc)", "TypeScript that calls compileCard+runProgram"),
        ("netlist(doc)", "components, nets, erc"),
        ("layout(doc)", "ready-set columns for the schematic"),
        ("simulate(doc, vars)", "browser CPU. Mock nodes. Not FiberRuntime. Honest about that."),
    ]
    lines = ["## SDK method catalog", "", "| method | duty |", "|---|---|"]
    for m, d in methods:
        lines.append(f"| `{m}` | {d} |")
    lines.append("")
    for m, d in methods:
        lines += [f"### `{m}`", "", d + ".", ""]
        lines.append("Illegal use: calling this to invent behavior the card did not declare. The SDK is a breadboard, not a second compiler of prose.")
        lines.append("")
    return "\n".join(lines)


def master_sections():
    lines = ["## Eight-node fab", ""]
    for i, (id_, kind, audit) in enumerate(MASTER, 1):
        lines += [
            f"### {i:02d} `{id_}` ({kind})",
            "",
            f"Audit: {audit}.",
            "",
            "This node is part of `kernels/kernel-builder/workflow.json`. Do not reorder. The proof pins `master.idRoster` to `seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink`.",
            "",
            "Channel law: emit stdout fans to both tsc-gate and validate. tscOk sequences tsc-gate into validate so validate still receives the emitted doc. prove exitCode overwrites onto assert-sub together with validate's verdict. That is MK-3 channel law.",
            "",
        ]
    return "\n".join(lines)


def laws():
    return """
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
""".strip()


def gate_table(cmds):
    lines = ["## Gate table (commands you can run)", "", "| id | command | want |", "|---|---|---|"]
    for i, (cmd, want) in enumerate(cmds, 1):
        lines.append(f"| G{i} | `{cmd}` | {want} |")
    lines.append("")
    lines.append("A row is green only if you just ran the command. Do not copy a number from a poster.")
    lines.append("")
    return "\n".join(lines)


def header(title, duty):
    return f"""# {title}

**Duty:** {duty}
**Pin:** Effect 3.22 · bun · `$schema: "trident-workflow-v1"` · eight frozen tokens · one Effect runtime
**Born die:** `kernels/autoresearch/` by `kernels/kernel-builder/emit.ts` — proof 16/16 PASS

{laws()}

"""


def hostile_cards():
    cards = [
        ("UNKNOWN-NODE", "kind `totally-unknown-kind-xyz` not in ALL_KINDS", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-unknown", "tier": 1 },
  "nodes": [{ "id": "n1", "type": "totally-unknown-kind-xyz" }],
  "edges": []
}'''),
        ("CYCLE", "back-edge a→b→a", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-cycle", "tier": 1 },
  "nodes": [{ "id": "a", "type": "gate" }, { "id": "b", "type": "pipeline" }],
  "edges": [{ "from": "a", "to": "b", "via": "x" }, { "from": "b", "to": "a", "via": "y" }]
}'''),
        ("TIER-VIOLATION", "prompt on a tier-1 card", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-tier", "tier": 1 },
  "nodes": [{ "id": "p", "type": "prompt", "bracket": { "contract": "json" } }],
  "edges": []
}'''),
        ("UNBRACKETED-GENERATION", "tier-2 prompt, no bracket.contract", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-unbracketed", "tier": 2, "caps": ["Llm"], "driver": "research-live" },
  "nodes": [{ "id": "p", "type": "prompt" }],
  "edges": []
}'''),
        ("CAP-UNBOUND", "prompt requires Llm, caps omit Llm", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-cap", "tier": 2, "caps": ["Shell"], "driver": "research-live" },
  "nodes": [{ "id": "p", "type": "prompt", "bracket": { "contract": "json" } }],
  "edges": []
}'''),
        ("ORACLE-MISSING", "oracle-gate with no oracle declared", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-oracle", "tier": 1 },
  "nodes": [{ "id": "o", "type": "oracle-gate" }],
  "edges": []
}'''),
        ("CHANNEL-UNSET", "empty via, or assert path not written", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-channel", "tier": 1 },
  "nodes": [{ "id": "g", "type": "gate" }, { "id": "s", "type": "journal-sink" }],
  "edges": [{ "from": "g", "to": "s", "via": "" }]
}'''),
        ("NO-SEED", "run opened with no seed current / empty vars and no inbound", '''{
  "$schema": "trident-workflow-v1",
  "meta": { "name": "hostile-noseed", "tier": 1 },
  "nodes": [{ "id": "s", "type": "journal-sink" }],
  "edges": []
}'''),
    ]
    lines = ["## Hostile cards (one per frozen token)", ""]
    lines.append("These are the flying-probe shorts. `jesl diagnose` must fire the named token. emit.ts of the equivalent KERNEL-SPEC must write zero files.")
    lines.append("")
    for token, why, json in cards:
        lines += [f"### Hostile `{token}`", "", why + ".", "", "```json", json.strip(), "```", ""]
        lines.append(f"Want: `{ '[JESL ' + token + ']' }` as an Error diagnostic. Not a FAIL verdict. Not a ninth token. Not a log line you grep.")
        lines.append("")
        lines.append("If diagnose is silent, the LSP is a toy. If emit writes files then deletes them, admission is a lie.")
        lines.append("")
    return "\n".join(lines)


def glossary():
    terms = [
        ("card", "A typed JSON packet. `$schema: trident-workflow-v1`. The mask. Not live state."),
        ("kernel", "An Effect-TS engine that consumes a card and writes a journal. Not a Python script. Not a prompt."),
        ("KERNEL-SPEC", "The Master Kernel's input packet. identity + blueprint. emit.ts reads STRUCTURE."),
        ("WorkflowDoc", "The Master Kernel's output packet and the object kernel's input. Recursion fuel."),
        ("compileCard", "Construction. Returns CompiledProgram. NOTHING RUNS."),
        ("runProgram", "Execution. FiberRuntime. Ready-set scheduler. The CPU."),
        ("CompiledProgram", "The object file: doc, handles, capsRequirements, r, budget, runId, vars."),
        ("handle", "NodeImpl resolved by getRegisteredImplSync(kind) after import nodes/index. FIX-1."),
        ("kind", "A registered component. Append-only. Unknown spelling → UNKNOWN-NODE."),
        ("family", "deterministic | decision | evidence | execution | generation | orchestration."),
        ("via", "Named copper. Empty via → CHANNEL-UNSET."),
        ("edge", "{from, to, via}. from/to must be real ids."),
        ("net", "A via that has been written. Ready-set is inbound ⊆ written."),
        ("channel", "The runtime map of written nets. Live state. Not the card."),
        ("vars", "Mask overlay. Schema boundary Record<string,string>. compileCard({vars}) overlays."),
        ("assert", "Gate drop. FAIL verdict if false. CHANNEL-UNSET if the path is missing."),
        ("bracket", "Generation fuse. contract + repair.max + confidenceFloor. Required at tier 2."),
        ("contract", "json | text | schema. Autoresearch uses json."),
        ("repair.max", "Retries on bracket miss. Autoresearch = 2. Analogue of inductor energy."),
        ("confidenceFloor", "Autoresearch = 0.85. MockLlmLive returns 0.93."),
        ("cap", "A power rail. Shell Fs Http Llm ToolClient Subagent."),
        ("Layer", "Host-provided cap implementation. Proofs provide MockLlmLive, never a live key."),
        ("driver", "Required iff Llm ∈ caps. Autoresearch driver = research-live."),
        ("tier", "1 = no generation. 2 = generation allowed and must be bracketed."),
        ("kernelKind", "tier1-machine | tier2-llm | lifecycle-stage | emitted-product."),
        ("journal", "Append-only hash chain. prev→self. genesis is ground."),
        ("triplet", "{pattern, state, anchor}. Evidence. executor.invoke is a lie."),
        ("fixture", "Flying probe. golden PASS. negative FAIL@node."),
        ("at", "The node id a negative fixture must FAIL at. Must be a real id."),
        ("ready-set", "KCL. Nodes fire when inbound vias ⊆ written. Concurrent batch via Effect.forEach."),
        ("batch", "A ready-set column. Autoresearch batch 1 is the three desks."),
        ("IR", "Opcode listing. Not a second runtime."),
        ("Effect source", "TypeScript that calls compileCard then runProgram. Not a trampoline."),
        ("netlist", "jesl-netlist-v1. components, nets, rails, erc, ground."),
        ("footprint", "The package drawing. GATE-SOT23, IC-GEN-QFN, PAD-GND, …"),
        ("DRC", "validateBlueprint / validateDoc. Design-rule check before copper."),
        ("P&R", "Place (bind handles) and route (batches + nets)."),
        ("ICT", "JESL LSP diagnose. In-circuit test of the card as source."),
        ("fab", "The Master Kernel. KERNEL-SPEC in, die directory out."),
        ("die", "The emitted kernel directory. workflow, schema, driver, proof, SKILL, circuit, effect-program, aether-machine."),
        ("pinout", "A file the die MUST have. Extra pinouts are not docs."),
        ("MK-3", "Eight-node master: seed emit tsc-gate validate prove assert-sub receipt sink."),
        ("AUDIT 1", "Card gauntlet: count, slug, kind, tier, caps, PLACEHOLDER, description floor."),
        ("AUDIT 2", "Cross-constraints: kind↔tier↔caps↔driver."),
        ("AUDIT 3", "Blueprint grammar. 15+ BLUEPRINT_* codes. Exit 2. Zero files."),
        ("AUDIT 4a", "tsc --noEmit on the born die."),
        ("AUDIT 4b", "In-process cast with registry handles. FIX-1."),
        ("AUDIT 4c", "Generated proof.ts. Command + exit + table."),
        ("FIX-1", "Child kinds from getRegisteredImplSync after import nodes/index. Never a forked map."),
        ("mock-split", "The defect where CLI path stubs kinds that have real impls. Forbidden."),
        ("LASME", "Lexicon, Actor, State Machine, Engine. Four layers. Do not merge."),
        ("Lexicon", "High-pass / decoder. Flags. Does not execute cards."),
        ("Actor", "Live fiber. Holds a cursor on the journal. Does not own scheduling."),
        ("State Machine", "PAL. Permits. Must not call Llm."),
        ("Engine", "The JESL kernel. runProgram. One Effect runtime."),
        ("Aether", "Agents as circuit nodes. JESL as copper. Tokenflow as current."),
        ("Paragon", "Talks by emitting JSON a Lexicon Machine turns into a legal JESL card."),
        ("tokenflow", "Current. Named via current. Not a vibe."),
        ("KCL", "Kirchhoff current law = ready-set."),
        ("KVL", "Kirchhoff voltage law = cap path seed→sink powered."),
        ("short", "CYCLE, or LASME layers merged."),
        ("open", "CHANNEL-UNSET."),
        ("fuse", "gate with nonempty asserts. Blows as FAIL."),
        ("ground", "journal genesis. verifyChain walks back."),
        ("Thevenin", "CompiledProgram. Internals equivalent to compileCard+runProgram."),
        ("callModel", "The only legal Llm method. generate is a lie."),
        ("MockLlmLive", "Proof Layer. confidence 0.93. Valid FINDING JSON."),
        ("MockLlmFill", "Proof Layer. Valid JSON whose answer is [FILL]. verify BLOWS."),
        ("FINDING", "{answer, xrefs[], open[]}. xrefs contain `:`. answer has no [FILL]."),
        ("receipt", "jesl-receipt-v1. when, commands[{id,cmd,exit,pass}], tokens (the 8), summary."),
        ("GREEN", "tsc + Effect script-test + Schema-decoded receipt. Nothing else."),
        ("BLUEPRINT_*", "emit.ts admission. stderr JSON. exit 2. Not a [JESL …] token."),
        ("workflow-machine", "Nested IC. Recursion. Child evidence from the global registry."),
        ("journal-sink", "Ground pad. Every legal circuit ends here."),
        ("prompt", "Analog IC. Needs Vcc=Llm. Needs bracket at tier 2."),
        ("pipeline", "Series R. Alias outs: output, result, context, evidence, architecture, seed."),
        ("SDK", "Component library + breadboard. spec.emit() ≡ emitKernel."),
        ("LSP", "diagnose / complete / hover on the card. Effect-LSP on *.ts."),
        ("AETHER BENCH", "The workbench. Circuit, Compiler, Research, Forge, SDK, Library."),
        ("born", "Emitted by the Master Kernel. Autoresearch is born. Do not hand-write a sibling and call it born."),
        ("hostile emit", "Admission that writes zero files. Cleanup-after-write is a lie."),
        ("placeholder", "[FILL] or PLACEHOLDER_RE. Illegal in a FINDING and illegal in a KERNEL-SPEC description."),
        ("FiberRuntime", "Effect's. The only CPU. Do not reimplement."),
        ("R", "Effect environment. Caps live here. Missing R is a red squiggle under Effect-LSP."),
        ("one Effect runtime", "No Python pytest as GREEN. No second trampoline. No forked executor."),
        ("eight tokens", "UNKNOWN-NODE CYCLE TIER-VIOLATION UNBRACKETED-GENERATION CAP-UNBOUND ORACLE-MISSING CHANNEL-UNSET NO-SEED."),
        ("ninth token", "Forbidden. emit admission codes are not a ninth. Your feelings about a FAIL are not a ninth."),
    ]
    lines = ["## Glossary (operator identities, not vibes)", "", "| term | identity |", "|---|---|"]
    for t, d in terms:
        lines.append(f"| `{t}` | {d} |")
    lines.append("")
    for t, d in terms:
        lines += [f"### `{t}`", "", d, ""]
        lines.append("If a design uses this word as decoration, it is an illegal circuit. The glossary is the pinout of the language.")
        lines.append("")
    return "\n".join(lines)


def faq():
    qa = [
        ("Why JSON and not YAML?", "JSON is the packet. Schema.decodeUnknown is the typecheck. YAML would be a second parser and a second way to lie about types."),
        ("Why Effect and not a custom trampoline?", "FiberRuntime is the CPU. A custom trampoline is a second kernel. One Effect runtime."),
        ("Why not Python pytest as GREEN?", "Python is a node (python-exec), not a kernel. GREEN is tsc + proof.ts + receipt."),
        ("Why eight tokens, not nine?", "A frozen vocabulary is a pinout. A ninth token is a new pin you soldered onto a frozen package."),
        ("Why is FAIL not a refusal?", "FAIL is a blown fuse. The circuit ran. Refusal is DRC: the circuit never powered. Mixing them hides the `at` field."),
        ("Why write outbound on FAIL?", "So a downstream `at` can observe the failing node. Empty-question still lets desks fire. Proof checks FAIL@seed."),
        ("Why matches .+ and not ne \"\"?", "undefined !== \"\" is true. ne \"\" PASSes an unset question. matches .+ is the nonempty fuse."),
        ("Why callModel not generate?", "The Llm cap pin is callModel. generate is a missing pin. Autoresearch driver imports Llm from core/caps."),
        ("Why MockLlmFill exists?", "To prove verify BLOWS on [FILL] after a json-valid prompt. Bracket PASSes, fuse BLOWS. That is the point of `at`."),
        ("Why three desks?", "Current split. Ready-set batch 1 is the concurrency proof. A single pipeline would not exercise KCL fan-out."),
        ("Why journal-sink last?", "Ground. An ungrounded circuit has no proof. verifyChain walks prev→self to genesis."),
        ("Why FIX-1?", "A forked kind map on the CLI path PASS-stubs real impls. Recursion must resolve from the global registry."),
        ("Why extra pinouts?", "circuit.json, effect-program.ts, aether-machine.ts are the packaged die. Docs that can go missing are not pinouts."),
        ("Why hostile emit writes zero files?", "Admission, not cleanup. A fab that pours then scraps is not a DRC."),
        ("Why BLUEPRINT_* is not a token?", "Tokens are for cards under compile/diagnose. Admission codes are for KERNEL-SPEC under emit. Different packets, different pins."),
        ("Why driver required iff Llm?", "An analog IC needs Vcc. A digital PAL must not have a floating analog rail 'just in case'."),
        ("Why tier 2 for Autoresearch?", "It has a prompt. Generation on tier 1 is TIER-VIOLATION."),
        ("Why bracket.contract json?", "FINDING is a Schema.Struct. Text contract would not pin xrefs-contain-colon."),
        ("Why repair.max 2?", "Two recharges of the generation inductor. Then the fuse (verify) or the floor."),
        ("Why confidenceFloor 0.85?", "MockLlmLive 0.93 PASSes. A 0.5 mock would fail the IC, not the verify fuse. Pin the floor so the mock is honest."),
        ("Why not mutate the card mid-flight?", "The card is the mask. Live state lives on channels. Overlay vars is a new mask, not an in-place edit."),
        ("Why LASME must not merge?", "Four ICs tied Vcc-to-GND. Lexicon flags, Actor fibers, PAL permits, Engine runs. Merge is a short."),
        ("Why Aether = circuit?", "Because the operators are identities. If it would short a board, it is an illegal kernel."),
        ("Why SDK builders?", "Without them every kernel is a snowflake JSON. spec.emit() is the fab from TypeScript."),
        ("Why LSP on JSON?", "Because JESL is a language. Unknown kinds, cycles, unbracketed generation must be red squiggles on the card."),
        ("Why Effect-LSP on .ts?", "Floating Effect and missing R must be red. That is how agents are forced to think in Effect by default."),
        ("Why one Master Kernel card?", "Eight nodes, pinned roster. Do not reorder. proof pins master.idRoster."),
        ("Why validate is workflow-machine?", "Recursion. The born die is cast by the same runProgram that will run it in production."),
        ("Why tsc-gate before validate?", "A die that does not typecheck is not a die. Channel law: emit stdout fans to both; tscOk sequences tsc-gate into validate."),
        ("Why prove is shell-exec of proof.ts?", "The generated script-test is the flying probe. A number without a command is not a gate."),
        ("Why receipts?", "Schema-decoded {when, commands, tokens, summary}. Posters are not GREEN."),
        ("Why no live LLM in proofs?", "Proofs must be deterministic. Mock Layers. Live rail is user-initiated on AETHER BENCH, capped, owner-quota."),
        ("Why XAI_API_KEY server-only?", "The key spends the owner's quota. Never VITE_. Never client. Live button is opt-in."),
        ("Why browser simulate is not FiberRuntime?", "The bench is honest. Browser CPU mocks nodes. The plant bun proof is the GREEN receipt."),
        ("Why 1000-line bibles?", "Because a one-page metaphor is how layers get merged. Density is the DRC on the docs."),
        ("Why Autoresearch must be born, not hand-written?", "The Master Kernel is the fab. A hand-written sibling proves nothing about the fab."),
        ("Why evidence.pattern must not be executor.invoke?", "That pattern is a stub. Real kinds stamp real patterns: gate.assert, prompt.call-model, journal-sink."),
        ("Why Schema boundary vars are strings?", "Unknown overlays exist at compileCard, but the mask stays strings so the packet stays typed."),
        ("Why maxNodesFiring?", "Budget. A runaway ready-set is a short. The scheduler is not unbounded."),
        ("Why event-reactivate instead of a back-edge?", "Time-separated re-entry is legal. A back-edge is CYCLE. Re-arm is the only legal way to appear cyclic."),
    ]
    lines = ["## Operator FAQ", ""]
    for q, a in qa:
        lines += [f"### Q. {q}", "", a, ""]
        lines.append("Wrong answer: a metaphor, a poster, or 'it works on my machine'. Right answer: a command + exit + table, or a refusal token.")
        lines.append("")
    return "\n".join(lines)


def drc_book():
    rules = [
        ("R1 unique ids", "Two nodes with the same id is UNKNOWN-NODE (duplicate), not a merge."),
        ("R2 known kinds", "type/kind ∈ ALL_KINDS. Append-only registry. No ad-hoc strings."),
        ("R3 acyclic", "Channel graph has no back-edge. Re-arm via event-reactivate."),
        ("R4 endpoints exist", "edge.from and edge.to are real ids."),
        ("R5 via nonempty", "via is a non-empty net name."),
        ("R6 generation bracketed at tier 2", "prompt / shadow-agent / subagent-dispatch carry bracket.contract."),
        ("R7 no generation at tier 1", "TIER-VIOLATION."),
        ("R8 caps bound", "requiredCaps ⊆ boundCaps / meta.caps."),
        ("R9 driver iff Llm", "Llm ∈ caps ⇔ driver named. Both directions."),
        ("R10 kind↔tier", "tier1-machine ⇒ tier 1 and Llm ∉ caps. tier2-llm ⇒ tier 2 and Llm ∈ caps."),
        ("R11 description floor", "If present, ≥ 20 characters and not PLACEHOLDER."),
        ("R12 slug", "name matches /^[a-z0-9][a-z0-9-]*$/."),
        ("R13 golden fixture", "KERNEL-SPEC must declare golden.expect PASS."),
        ("R14 negative at", "at is a real node id."),
        ("R15 ground", "A legal circuit has a journal-sink. Proofs walk the chain to genesis."),
        ("R16 schema pin", "$schema is exactly trident-workflow-v1."),
        ("R17 Effect pin", "effect ^3.22. Do not upgrade ad-hoc."),
        ("R18 FIX-1", "import nodes/index then getRegisteredImplSync. Never a forked map."),
        ("R19 construction ≠ execution", "compileCard does not run. runProgram runs."),
        ("R20 one CPU", "No second trampoline. emitEffectSource prints compileCard+runProgram."),
        ("R21 eight tokens", "No ninth."),
        ("R22 hostile emit zero files", "Admission, not cleanup."),
        ("R23 LASME discrete", "Do not merge Lexicon+Actor+StateMachine+Engine."),
        ("R24 proofs mock Llm", "Effect.provide(MockLlmLive | MockLlmFill). Never spend API in proof.ts."),
        ("R25 callModel", "Prompt impl calls Llm.callModel. generate is illegal."),
        ("R26 outbound on FAIL", "Write the net so `at` can see it."),
        ("R27 nonempty fuse is matches .+", "ne \"\" is illegal as a nonempty check."),
        ("R28 FINDING grammar", "answer nonempty, no [FILL], xrefs contain colon."),
        ("R29 extra pinouts", "circuit.json, effect-program.ts, aether-machine.ts on every born die."),
        ("R30 GREEN", "tsc + proof.ts + receipt. pytest is not GREEN."),
    ]
    lines = ["## DRC rulebook", "", "| id | law |", "|---|---|"]
    for i, law in rules:
        lines.append(f"| {i} | {law} |")
    lines.append("")
    for i, law in rules:
        lines += [f"### {i}", "", law, ""]
        lines.append("A proposed kernel that violates this rule is an illegal circuit. Do not add a software exception. Do not 'warn and continue'. Refuse or construct.")
        lines.append("")
    return "\n".join(lines)


def channel_walk():
    return """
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
""".strip() + "\n"


def effect_listing():
    return """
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
""".strip() + "\n"


def anti_patterns():
    bad = [
        ("Hand-writing Autoresearch and calling it born", "The fab is emit.ts. A sibling folder proves the human, not the Master Kernel."),
        ("executor.invoke as evidence.pattern", "Stub. Real patterns: gate.assert, prompt.call-model, journal-sink, …"),
        ("pytest as GREEN", "Python is a node. GREEN is tsc + proof.ts + receipt."),
        ("print('all tests pass')", "A number without a command is not a gate."),
        ("ne \"\" as nonempty", "undefined !== \"\" is true. Use matches .+."),
        ("Llm.generate", "The pin is callModel."),
        ("Forked kind map on the CLI", "mock-split. FIX-1 forbids it."),
        ("Mutating card JSON mid-flight", "The card is the mask. Overlay vars."),
        ("Merging LASME", "Short. Four ICs, four jobs."),
        ("Ninth [JESL …] token", "Frozen at eight. BLUEPRINT_* is not a token."),
        ("emit writes then deletes on refusal", "Admission, not cleanup. Zero files."),
        ("Skipping bracket because the prompt 'looks structured'", "UNBRACKETED-GENERATION. Looks are not a fuse."),
        ("Live LLM inside proof.ts", "Proofs provide MockLlmLive / MockLlmFill."),
        ("Custom trampoline in effect-program.ts", "Must call compileCard then runProgram."),
        ("Replacing a real impl with a stub", "RegistryFrozenError. Append-only."),
        ("Using python-exec as the prove path", "Foreign socket, not the kernel."),
        ("Warning-and-continue on DRC", "Refuse or construct. Never pour illegal copper."),
        ("Treating FAIL as refusal", "FAIL ran. Refusal did not. `at` depends on the difference."),
        ("Empty journal-sink", "Ungrounded. No proof."),
        ("Prose in place of a node", "Machines emit cards, not essays."),
        ("Dynamic kind invention", "ALL_KINDS is the catalog. Unknown → UNKNOWN-NODE."),
        ("Driver without Llm", "DRIVER_WITHOUT_LLM. A rail with no IC."),
        ("Llm without driver", "DRIVER_MISSING_WHEN_LLM. An IC with no rail name."),
        ("tier2-llm at tier 1", "KIND_TIER_MISMATCH."),
        ("Back-edge 'for retry'", "CYCLE. Retry is retry-chain or repair.max, not a short."),
        ("Sharing one Layer across LASME", "Regulator per rail. Do not daisy-chain Vcc into the PAL."),
        ("Browser simulate claimed as GREEN", "Honest mock. GREEN is bun run kernels/autoresearch/proof.ts."),
        ("VITE_XAI_API_KEY", "The key is server-only. Live rail is a button, not a page-load."),
        ("Counting it() without running", "The script-test is the instrument. Not the file length."),
        ("Gold-plating the card with unused nodes", "Unreachable nodes refuse (BLUEPRINT_NODE_UNREACHABLE) or they are dead copper."),
    ]
    lines = ["## Anti-patterns (illegal circuits)", ""]
    for name, why in bad:
        lines += [f"### {name}", "", why, ""]
        lines.append("If you catch yourself doing this, stop. Diagnose the card. Do not add a flag that makes the illegal thing 'ok'.")
        lines.append("")
    return "\n".join(lines)


def receipt_schema():
    return """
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
""".strip() + "\n"


def pcb_stackup():
    return """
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
""".strip() + "\n"


def sdk_vs():
    return """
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
      .assert("output", "matches", "^(?!.*\\\\[FILL\\\\]).*"),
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
""".strip() + "\n"


def audit_codes():
    codes = [
        ("BLUEPRINT_NOT_OBJECT", "the KERNEL-SPEC blueprint is not an object"),
        ("BLUEPRINT_NAME_MISSING", "name absent — hostile fixture used by the Master Kernel proof"),
        ("BLUEPRINT_NAME_INVALID", "name fails /^[a-z0-9][a-z0-9-]*$/"),
        ("BLUEPRINT_DESCRIPTION_MISSING", "description absent or under floor"),
        ("BLUEPRINT_KIND_UNKNOWN", "identity.kind not in the archetype enum"),
        ("BLUEPRINT_TIER_INVALID", "tier not 1|2"),
        ("BLUEPRINT_CAP_UNKNOWN", "a cap not in Shell Fs Http Llm ToolClient Subagent"),
        ("KIND_TIER_MISMATCH", "tier1-machine at tier 2, or tier2-llm at tier 1"),
        ("DRIVER_MISSING_WHEN_LLM", "Llm ∈ caps, driver unnamed"),
        ("DRIVER_WITHOUT_LLM", "driver named, Llm ∉ caps"),
        ("BLUEPRINT_NODES_EMPTY", "no components"),
        ("BLUEPRINT_NODE_ID_MISSING", "a node has no id"),
        ("BLUEPRINT_NODE_ID_DUPLICATE", "two components share an id"),
        ("BLUEPRINT_NODE_KIND_UNKNOWN", "kind not in ALL_KINDS"),
        ("BLUEPRINT_BRACKET_MISSING", "tier-2 generation without bracket.contract"),
        ("BLUEPRINT_EDGES_MISSING", "no copper"),
        ("BLUEPRINT_EDGE_FROM_UNKNOWN", "from is not a real id"),
        ("BLUEPRINT_EDGE_TO_UNKNOWN", "to is not a real id"),
        ("BLUEPRINT_EDGE_VIA_MISSING", "via empty"),
        ("BLUEPRINT_NODE_UNREACHABLE", "a component with no path from seed — includes cycle leftovers"),
        ("BLUEPRINT_GOLDEN_FIXTURE_MISSING", "no golden PASS fixture"),
        ("BLUEPRINT_FIXTURE_EXPECT_INVALID", "expect not PASS|FAIL"),
        ("BLUEPRINT_NEGATIVE_AT_UNKNOWN", "at is not a real node id"),
        ("BLUEPRINT_SKILL_MISSING", "SKILL.md payload absent"),
    ]
    lines = ["## emit.ts admission codes (not tokens)", "", "Exit 2. stderr JSON `{ok:false,error,missing}`. **Zero files written.** Do not confuse with `[JESL …]`.", "", "| code | fires |", "|---|---|"]
    for c, f in codes:
        lines.append(f"| `{c}` | {f} |")
    lines.append("")
    for c, f in codes:
        lines += [f"### `{c}`", "", f + ".", ""]
        lines.append("The Master Kernel proof has a refusal.* row for the ones that are hostile fixtures. Want: error code + empty target dir. If a file exists after a refusal, the fab is lying.")
        lines.append("")
    return "\n".join(lines)


def bracket_grammar():
    return """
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
""".strip() + "\n"


def registry_law():
    return """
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
""".strip() + "\n"


def drills(focus: str):
    lines = [f"## Operator drills ({focus})", ""]
    n = 1
    for k, fam, fp, ee, ev, duty in KINDS:
        lines += [
            f"### Drill {n:02d} — place `{k}`",
            "",
            f"Focus `{focus}`. Place footprint `{fp}` (EE: {ee}) on a breadboard card.",
            f"Family `{fam}`. Evidence `{ev}`. Duty: {duty}.",
            "Want: diagnose []. IR contains BindHandle for this id. Ready-set includes the node in some batch.",
            "Illegal: inventing a sibling kind because this one 'doesn't feel right'.",
            "",
        ]
        n += 1
    for code, fires, remedy in TOKENS:
        lines += [
            f"### Drill {n:02d} — fire `{code}`",
            "",
            f"Focus `{focus}`. Author a hostile card that {fires}.",
            f"Want: diagnose Error `{code}`. Remedy: {remedy}.",
            "Want: compile Halt refusal with this token. Want: no Schedule after Halt.",
            "Illegal: turning the refusal into a FAIL so the card 'still runs'.",
            "",
        ]
        n += 1
    for i, (id_, kind, audit) in enumerate(MASTER, 1):
        lines += [
            f"### Drill {n:02d} — Master `{id_}`",
            "",
            f"Focus `{focus}`. Node {i:02d} of MK-3 is `{id_}` kind `{kind}`. Audit: {audit}.",
            "Want: workflow.json idRoster seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink.",
            "Illegal: reordering, dropping tsc-gate, or proving with pytest.",
            "",
        ]
        n += 1
    for op, duty in OPS:
        lines += [
            f"### Drill {n:02d} — IR `{op}`",
            "",
            f"Focus `{focus}`. `{op}`: {duty}.",
            "Want: compileToIr of Autoresearch contains this opcode in the listing (or Halt if the card is hostile).",
            "Illegal: executing the opcode in a second trampoline.",
            "",
        ]
        n += 1
    return "\n".join(lines)


def born_dump():
    return """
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
""".strip() + "\n"


def depth(focus: str) -> str:
    return "\n".join([
        f"# Depth pack — {focus}",
        "",
        f"This pack is plant law applied to **{focus}**. It is not filler. Every row is an operator identity you can violate and watch a token fire.",
        "",
        hostile_cards(),
        glossary(),
        faq(),
        drc_book(),
        channel_walk(),
        effect_listing(),
        anti_patterns(),
        receipt_schema(),
        pcb_stackup(),
        sdk_vs(),
        audit_codes(),
        bracket_grammar(),
        registry_law(),
        born_dump(),
        drills(focus),
    ])


def write(path: Path, body: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body if body.endswith("\n") else body + "\n")
    n = body.count("\n") + 1
    print(f"{path} {n} lines")
    if n < 1000:
        raise SystemExit(f"TOO SHORT {path} {n}")


def bible_language():
    body = header("JESL LANGUAGE BIBLE", "Cards, kinds, channels, eight tokens, authoring.")
    body += """
# Packet languages

Two packet languages exist. Do not fuse them.

| Packet | File shape | Interpreter |
|---|---|---|
| Workflow card | `{ $schema, meta, nodes, edges, vars }` | `jesl run` → decodeDoc → runProgram |
| KERNEL-SPEC | `{ expectedCount, kernels:[{ identity, blueprint }] }` | `emit.ts` → writes a workflow card |
| Wave-spec roster | `{ expectedCount, agents:[…] }` | wave-manager — **not** this kernel |

`$schema` for the object kernel is exactly `trident-workflow-v1`.

## WorkflowDoc (type show)

```ts
{
  $schema: "trident-workflow-v1",
  meta: { name: string, tier: 1 | 2, description?: string, kernelKind?: string, caps?: string[], driver?: string },
  nodes: NonEmptyArray<{ id, type, config?, bracket?: { contract, repair?: { target, max: 2 }, confidenceFloor? } }>,
  edges: Array<{ from, to, via }>,
  vars?: Record<string, string>
}
```

`vars` at the Schema boundary are `Record<string,string>`. Overlay at `compileCard({ vars })` may be unknown, but the mask stays strings.

## Channel law

A node is ready when every inbound `via` is in the written set. Vars are pre-written. Outbound write is `outputs[via] ?? outputs.default ?? {ok:1}`. Outbound nets are written even on FAIL so fixture `at` can observe the failing node.

That is KCL. That is why empty-question still lets desks fire, and why the proof checks `FAIL@seed` rather than "the run aborted."

## Ready-set scheduler

`runProgram` loops: collect ready nodes (inbound ⊆ written), fire up to `maxNodesFiring` as a batch with `Effect.forEach` concurrency, write outbound, repeat. A stuck graph with remaining nodes and no ready set is a CHANNEL-UNSET or a cycle that should have refused at compile.

"""
    body += "## Kind catalog\n\n" + kinds_table() + "\n\n" + kind_sections() + "\n"
    body += "## Frozen tokens\n\n" + token_sections() + "\n"
    body += autoresearch_walk() + "\n\n"
    body += """
## Authoring cookbook

1. Name the kernel as a slug `/^[a-z0-9][a-z0-9-]*$/`.
2. Pick an archetype. `tier1-machine` ⇒ tier 1, Llm ∉ caps, no generation nodes. `tier2-llm` ⇒ tier 2, Llm ∈ caps, driver named, every prompt bracketed.
3. Place components from the catalog. Do not invent kinds.
4. Pour copper. Every edge `from`/`to` is a real id. Every `via` is a non-empty net name.
5. Ground the circuit with `journal-sink`.
6. Declare golden. Declare negatives with `at` equal to a real node id.
7. `jesl diagnose card.json`. Zero errors. Then emit. Then prove.

### Illegal authoring

- Prose in place of a node. Machines do not output prose; they output cards.
- Dynamic mutation of the card while it runs. Vars overlays are a new mask, not an in-place edit.
- Using `python-exec` as the prove path.
- A 9th `[JESL …]` token for your feelings about a FAIL.

"""
    body += gate_table([
        ("jesl diagnose algorithms/guard.json", "exit 0, empty error table"),
        ("jesl diagnose fixtures/bad-unknown-kind.json", "[JESL UNKNOWN-NODE] exit 1"),
        ("jesl diagnose fixtures/bad-cycle.json", "[JESL CYCLE] exit 1"),
        ("jesl diagnose fixtures/bad-unbracketed.json", "[JESL UNBRACKETED-GENERATION] exit 1"),
        ("bun run kernels/autoresearch/proof.ts", "16/16 PASS"),
    ])
    body += "\n" + depth("language")
    return body


def bible_compiler():
    body = header("JESL COMPILER BIBLE — JSON TO EFFECT", "JSON is source. Effect is machine code. IR is the listing.")
    body += """
# Why JSON is source

The card is a netlist. Humans and machines both emit JSON. The compiler does not invent behavior. It refuses or it constructs.

```
raw JSON
  → parse                         syntax
  → Schema.decodeUnknown          types
  → validateDoc / validateBlueprint   ERC / DRC
  → checkUnbracketed              generation fuse
  → buildHandles from registry    symbol resolve
  → schedule ready-set            place
  → emit IR + Effect source       route
  → CompiledProgram VALUE         object file
runProgram(compiled)              load + execute
```

`compileCard` is MK-1: one-call typed boundary. NOTHING RUNS.

`emit.ts` is the fab: KERNEL-SPEC → directory of pinouts. stdout is the WorkflowDoc (recursion fuel).

`runProgram` is the CPU: FiberRuntime via Effect.gen, ready-set, journal.

Do not emit a custom trampoline. The Effect runtime IS the kernel.

"""
    body += ir_walk() + "\n"
    body += """
## compileCard (type show)

```ts
export interface CompiledProgram {
  readonly doc: WorkflowDoc
  readonly handles: Record<string, NodeHandle>
  readonly capsRequirements: Record<string, ReadonlyArray<string>>
  readonly r: ReadonlySet<string>
  readonly budget: RunBudget
  readonly runId: string
  readonly vars: Readonly<Record<string, unknown>>
}

export const compileCard = (raw: unknown, opts?: CompileOpts): Effect.Effect<CompiledProgram, JeslError>
```

`toRunContext(program, boundCaps)` still does not execute.

## emit.ts admission (not tokens)

BLUEPRINT_NOT_OBJECT, BLUEPRINT_NAME_MISSING, BLUEPRINT_NAME_INVALID, BLUEPRINT_DESCRIPTION_MISSING, BLUEPRINT_KIND_UNKNOWN, BLUEPRINT_TIER_INVALID, BLUEPRINT_CAP_UNKNOWN, KIND_TIER_MISMATCH, DRIVER_MISSING_WHEN_LLM, DRIVER_WITHOUT_LLM, BLUEPRINT_NODES_EMPTY, BLUEPRINT_NODE_ID_MISSING, BLUEPRINT_NODE_ID_DUPLICATE, BLUEPRINT_NODE_KIND_UNKNOWN, BLUEPRINT_BRACKET_MISSING, BLUEPRINT_EDGES_MISSING, BLUEPRINT_EDGE_FROM_UNKNOWN, BLUEPRINT_EDGE_TO_UNKNOWN, BLUEPRINT_EDGE_VIA_MISSING, BLUEPRINT_NODE_UNREACHABLE, BLUEPRINT_GOLDEN_FIXTURE_MISSING, BLUEPRINT_FIXTURE_EXPECT_INVALID, BLUEPRINT_NEGATIVE_AT_UNKNOWN, BLUEPRINT_SKILL_MISSING.

Exit 2. stderr JSON `{ok:false,error,missing}`. Zero files written.

## Effect translation shape

```ts
export const program = (vars: Record<string, string> = {}) =>
  Effect.gen(function* () {
    // batch 0: seed
    // batch 1: desk-context, desk-evidence, desk-architecture
    // batch 2: synthesis
    const compiled = yield* compileCard(doc, { vars })
    const ctx = toRunContext(compiled, new Set(KERNEL_CAPS))
    return yield* runProgram(compiled.doc, ctx)
  })
```

If Llm ∈ caps, the proof provides `MockLlmLive` or `MockLlmFill` via `Effect.provide`. Live rails are host Layers. Proofs never spend API.

## What the compiler must never do

- Invent a node the card did not declare.
- Skip a bracket because the prompt "looks structured."
- Fork the registry.
- Treat FAIL as a refusal or a refusal as a FAIL.
- Reimplement FiberRuntime.
- Upgrade Effect ad-hoc.

"""
    body += kind_sections()
    body += "\n" + token_sections()
    body += "\n" + autoresearch_walk() + "\n"
    body += gate_table([
        ("bun run kernels/kernel-builder/compile-smoke.ts", "COMPILE_SMOKE_OK exit 0"),
        ("bun run kernels/kernel-builder/emit.ts …/autoresearch.spec.json", "exit 0, stdout WorkflowDoc"),
        ("bunx tsc --noEmit", "exit 0"),
        ("bun run kernels/autoresearch/proof.ts", "16/16"),
    ])
    body += "\n" + depth("compiler")
    return body


def bible_sdk():
    body = header("JESL SDK BIBLE", "Builders, pinouts, fab from TypeScript. Mass-produce kernels.")
    body += """
# Why the SDK exists

Without a typed breadboard, every kernel is a snowflake JSON file. The Master Kernel is the fab; the SDK is the component library you draw the mask with. `spec.emit()` ≡ `emitKernel`.

Layout:

```
sdk/index.ts   barrel
sdk/kinds.ts   ALL_KINDS mirror
sdk/card.ts    Workflow builder
sdk/spec.ts    KERNEL-SPEC builder
sdk/compile.ts IR + Effect source
sdk/lsp.ts     diagnose / complete / hover
sdk/circuit.ts netlist + footprints
```

Exports: `@jesl/sdk`, `@jesl/sdk/lsp`, `@jesl/sdk/compiler`.

Python-SDK analogue: dataclasses + builders, no hidden IO at import, pinouts explicit.
Pi-SDK analogue: components + traces, place then route.

"""
    body += sdk_catalog() + "\n"
    body += """
## Breadboard tutorial

### Hello-gate

```ts
spec("hello-gate").kind("tier1-machine").tier(1)
  .describe("Smallest legal circuit")
  .nodes(gate("seed"), sink("sink"))
  .traces(trace("seed","sink","data"))
  .golden({})
```

Diagnose must be []. Netlist ground `journal:genesis`. IR contains Schedule + Invoke + Halt pass.

### Scope-check (already a born die)

math-eval subset + gate. No Llm. Driver absent.

### Autoresearch (this fab's product)

See the fluent listing in the workbench SDK tab. Round-trip: SDK `toWorkflow().$schema` is `trident-workflow-v1`. Nodes kinds ⊆ ALL_KINDS.

## Adding a component

1. Append to `core/registry.ts` ALL_KINDS (append-only).
2. Implement NodeImpl, replaceStubSync from the real module, wire in `nodes/index.ts` if not self-registering.
3. Add footprint in circuit.ts.
4. Add hover in LSP.
5. Never replace a real impl with a stub (RegistryFrozenError).

"""
    body += kinds_table() + "\n\n" + kind_sections()
    body += "\n" + autoresearch_walk() + "\n"
    body += gate_table([
        ("bunx vitest run tests/sdk.test.ts", "all green"),
        ("jesl diagnose <sdk-built.json>", "exit 0"),
        ("bun run kernels/kernel-builder/proof.ts", "includes autoresearch birth row"),
    ])
    body += "\n" + depth("sdk")
    return body


def bible_aether():
    body = header("AETHER CIRCUIT BIBLE", "Electrical engineering as operators on this plant.")
    body += """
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

"""
    body += ee_sections() + "\n"
    body += """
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

"""
    body += kinds_table() + "\n\n" + kind_sections()
    body += "\n" + autoresearch_walk() + "\n"
    body += token_sections() + "\n"
    body += gate_table([
        ("bun run kernels/autoresearch/proof.ts", "16/16, FAIL@seed and FAIL@verify named"),
        ("inspect circuit.json rails", "Shell, Fs, Llm"),
        ("inspect aether-machine.ts ground", "journal:genesis"),
    ])
    body += "\n" + depth("aether")
    return body


def bible_master():
    body = header("MASTER KERNEL AND FAB BIBLE", "Eight-node fab. Autoresearch birth. Recursion.")
    body += """
# Fork principle

The wave manager compiled a spec-Agent into a PROMPT. The Master Kernel compiles a Kernel-Spec into a KERNEL. Same shape: validated input → compiled artifact → addressed → gated → observed → completed → harvested.

The card is kernel-native: identity (`kind/tier/caps/driver`) + `blueprint` grammar. Prose fields are optional doc-support. The emitter reads STRUCTURE.

"""
    body += master_sections() + "\n"
    body += """
## Four audits

AUDIT 1 — card gauntlet (count, slug, kind enum, tier, caps subset, PLACEHOLDER_RE, description floor).
AUDIT 2 — cross-constraints (kind↔tier↔caps↔driver).
AUDIT 3 — blueprint grammar (15+ BLUEPRINT_* codes).
AUDIT 4 — machine-doc equivalence on the born die: 4a tsc, 4b in-process cast with registry handles, 4c generated proof.

## Recursion / FIX-1

validate is a workflow-machine whose child evidence is real registry patterns. If you fork a kind map on the CLI path you will PASS-stub kinds that have real impls. That defect has a name: mock-split. The law is: `import "../nodes/index"` then `getRegisteredImplSync`.

## Extra pinouts (packaged die)

circuit.json, effect-program.ts, aether-machine.ts are part of the die, not optional docs. The Autoresearch proof asserts they exist.

"""
    body += autoresearch_walk() + "\n"
    body += token_sections() + "\n"
    body += kinds_table() + "\n"
    body += ir_walk() + "\n"
    body += gate_table([
        ("bun run kernels/kernel-builder/emit.ts …/autoresearch.spec.json", "exit 0"),
        ("bun run kernels/kernel-builder/emit.ts …/negative-missing-name.json", "exit 2 BLUEPRINT_NAME_MISSING zero files"),
        ("bun run kernels/autoresearch/proof.ts", "16/16"),
        ("bun run kernels/kernel-builder/proof.ts", "master 8-node pins + birth rows"),
    ])
    body += "\n" + depth("master-kernel")
    return body


def bible_lsp():
    body = header("JESL LSP AND EFFECT-DEFAULT BIBLE", "Diagnose the card. Effect is the only GREEN receipt.")
    body += """
# Dual LSP

| surface | server | files |
|---|---|---|
| Effect-TS | `@effect/language-service` | `*.ts` kernels, drivers, proofs |
| JESL cards | `sdk/lsp.ts` / `jesl diagnose` | `workflow.json`, KERNEL-SPEC, `*.jesl.json` |

Effect-LSP makes floating `Effect` and missing `R` a red squiggle. That is how you force agents to think in Effect by default — not by writing a style guide.

JESL-LSP makes unknown kinds, cycles, unbracketed generation, and cap/driver mismatch a red squiggle on the **card**.

## In-process API

```ts
diagnose(text: string): Diagnostic[]
complete(text: string, offset: number): CompletionItem[]
hover(text: string, offset: number): Hover | null
```

CLI:

```
jesl diagnose path.json
# table, exit 1 if any Error
```

Diagnostic: `{ severity, code, node, field, message, expected, actual, remedy, offset?, length? }`.

Completions: kinds from registry, caps, bracket.json snippet.

Hover: footprint, family, rails, which token would fire.

"""
    body += token_sections() + "\n"
    body += """
# Effect-default prove pipeline

GREEN is only:

1. `tsc --noEmit`
2. Effect script-test (`bun run kernels/**/proof.ts` or `@effect/vitest`)
3. Schema-decoded Receipt

BAN: `print("all 2394 tests pass")`, pytest as source of truth, counting `it()` without running.

Receipt schema `jesl-receipt-v1`: `{ when, commands[{id,cmd,exit,pass}], tokens (must equal the 8), summary{total,pass,fail} }`.

Purity: no `node:fs` in a "pure" kernel without Fs cap. No second trampoline. No live LLM inside proofs.

## How to force the default

- AGENTS.md: Effect is the runtime. Python is a node, not a kernel.
- `jesl prove` (when wired) fails the tree if a pytest path is claimed GREEN.
- LSP: unbracketed prompt is an error, not a warning.
- Master Kernel: a born kernel without proof.ts is not a die.

"""
    body += sdk_catalog() + "\n"
    body += kind_sections()
    body += "\n" + autoresearch_walk() + "\n"
    body += gate_table([
        ("jesl diagnose kernels/autoresearch/workflow.json", "exit 0"),
        ("jesl diagnose <unbracketed>", "[JESL UNBRACKETED-GENERATION] exit 1"),
        ("bunx vitest run tests/sdk.test.ts", "diagnose cases green"),
        ("bun run kernels/autoresearch/proof.ts", "16/16"),
    ])
    body += "\n" + depth("lsp")
    return body


def main():
    root = Path("/workspace/jesl/bibles")
    pub = Path("/workspace/public/jesl/bibles")
    files = {
        "01_JESL_LANGUAGE.md": bible_language(),
        "02_COMPILER_JSON_TO_EFFECT.md": bible_compiler(),
        "03_JESL_SDK.md": bible_sdk(),
        "04_AETHER_CIRCUIT.md": bible_aether(),
        "05_MASTER_KERNEL_AND_FAB.md": bible_master(),
        "06_LSP_AND_EFFECT_DEFAULT.md": bible_lsp(),
    }
    index = ["# JESL bibles", "", "| file | duty |", "|---|---|"]
    duties = {
        "01_JESL_LANGUAGE.md": "Cards, kinds, channels, eight tokens.",
        "02_COMPILER_JSON_TO_EFFECT.md": "JSON → IR → Effect. Construction ≠ execution.",
        "03_JESL_SDK.md": "Builders, pinouts, fab from TypeScript.",
        "04_AETHER_CIRCUIT.md": "EE mapped onto agents. KCL is ready-set.",
        "05_MASTER_KERNEL_AND_FAB.md": "Eight-node fab. Autoresearch birth.",
        "06_LSP_AND_EFFECT_DEFAULT.md": "Diagnose the card. Effect is the only GREEN.",
    }
    for name, body in files.items():
        write(root / name, body)
        write(pub / name, body)
        index.append(f"| `{name}` | {duties[name]} |")
    index.append("")
    (root / "INDEX.md").write_text("\n".join(index) + "\n")
    (pub / "INDEX.md").write_text("\n".join(index) + "\n")


if __name__ == "__main__":
    main()

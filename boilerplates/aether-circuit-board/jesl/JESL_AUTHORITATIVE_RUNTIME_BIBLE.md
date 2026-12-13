# JESL AUTHORITATIVE RUNTIME BIBLE
## Card → Compiler → Kernel → Internal Machinery → Runtime Effect
### Status: MEASURED on 2026-09-09T00:57:14Z against `/workspace/jesl`
### Pin: Effect 3.22 · bun 1.4.2 · `trident-workflow-v1` · eight frozen tokens · no second runtime · MK-3 eight-node machine LIVE

**TRIGGER:** operate, extend, fork, or interop JESL with Paragon / LASME / Aether.
**DUTY:** document the plant that ran, not the posters that claimed.
**PROTOCOL:** a number without a command is not a gate. This file's Part 1 is the gate table.

**THE THREE SENTENCES**
1. A JESL card is a typed packet. A JESL kernel is an Effect-TS engine that consumes that packet and writes a journal.
2. The Master Kernel is not a second runtime: it *emits* a packet (`workflow.json`) plus pinout files, then the *same* `runProgram` executes the child, typechecks the tree, and runs the generated proof.
3. Lexicons, actors, state machines, and engines do not splash prose at each other. They put current on the aqueduct: JSON that already matches a kernel pinout.

---

# PART 0 — HOW TO READ THIS FILE

| Role | Read |
|---|---|
| Operator who wants proof | Part 1 (the 15 gates that ran) then stop |
| Kernel engineer | Parts 2–5 (object kernel, compiler, master kernel, born kernels) |
| LASME / Paragon / Aether integrator | Part 6 (packets, not prompts) |
| Adopter writing a card | Part 7 (authoring) + Part 9 (refusals) |
| Someone debugging a red run | Part 10 |
| MK-3 channel law | Part 26 |

Two packet languages exist. Do not fuse them.

| Packet | File shape | Interpreter |
|---|---|---|
| Workflow card | `{ $schema, meta, nodes, edges, vars }` | `jesl run` → `decodeDoc` → `runProgram` |
| KERNEL-SPEC / blueprint | `{ expectedCount, kernels:[{ identity, blueprint }] }` or `{ blueprint }` | `emit.ts` → writes a workflow card |
| Wave-spec roster | `{ expectedCount, agents:[{ mission, doctrine, … }] }` | wave-manager gauntlet — **not** `jesl run` |

This session executed the first two. Wave-spec prose floors are a sibling compiler. They are not what the object kernel validates.

---

# PART 1 — THE MEASURED GATE TABLE (this is the proof)

CWD: `/workspace/jesl`. Runner: `bun 1.4.2`. Command: `bun run kernels/kernel-builder/prove-plant.ts`. Live bundle: `public/jesl/live.json` (schema `jesl-live-v1`, when `2026-09-09T00:57:14.358Z`). Summary: **15/15 PASS**.

## 1.1 compileCard (construction ≠ execution) — 210ms

```
bun run kernels/kernel-builder/compile-smoke.ts
compile.golden guard caps (none extra) nodes 4
compile.negative [JESL UNKNOWN-NODE]
COMPILE_SMOKE_OK
EXIT 0
```

`compileCard` on `algorithms/guard.json` produced a `CompiledProgram` value: 4 node handles, empty extra cap set. `compileCard` on `{ type: "print" }` failed `[JESL UNKNOWN-NODE]`. Nothing ran. That is E1.

## 1.2 Master Kernel builder proof (32/32) — 222ms

```
bun run kernels/kernel-builder/proof.ts
TOTAL: 32 rows, 32 PASS, 0 FAIL
EXIT 0
```

MK-3 roster pins (new this session):

| name | expected | observed |
|---|---|---|
| master.nodeCount | 8 | 8 |
| master.tsc-gate | present | present |
| master.prove | present | present |
| master.idRoster | seed,emit,tsc-gate,validate,prove,assert-sub,receipt,sink | exact match |

Emission + recursion pins: emit.ok, workflow.json, SKILL.md, fixtures, activities, schema.ts, driver.ts, proof.ts, recursive cast PASS, child evidence `gate.assert,math-eval,gate.assert,proof.kernel,journal-sink` with **zero** `executor.invoke`, journal chain verifies.

Adversarial pins (named error + empty sandbox): NAME_MISSING, NAME_INVALID, NODES_EMPTY, NODE_ID_DUPLICATE, NODE_KIND_UNKNOWN, EDGE_TO_UNKNOWN, NODE_UNREACHABLE, GOLDEN_FIXTURE_MISSING, FIXTURE_EXPECT_INVALID, DRIVER_MISSING_WHEN_LLM, DRIVER_WITHOUT_LLM, KIND_TIER_MISMATCH, BLUEPRINT_KIND_UNKNOWN, **BLUEPRINT_BRACKET_MISSING** (tier2 prompt, no bracket), NEGATIVE_AT_UNKNOWN, DESCRIPTION_MISSING.

Hostile emit writes **zero files**. Admission, not cleanup.

## 1.3 Object kernel — positive casts

```
bun run cli/main.ts run algorithms/guard.json     EXIT 0 verdict PASS  266ms
  batches: [["gateA"],["work-slot"],["triplet"],["sink"]]

bun run cli/main.ts run algorithms/oracle.json    EXIT 0 verdict PASS  225ms
  batches: calc → check → sink
```

## 1.4 Object kernel — frozen tokens (EXIT 2)

```
bun run cli/main.ts run fixtures/bad-unknown-kind.json
  [JESL UNKNOWN-NODE] node=n1 field=type actual=print EXIT 2  191ms

bun run cli/main.ts run fixtures/bad-cycle.json
  [JESL CYCLE] node=a field=edges actual=cycle through [a→b→c] EXIT 2  203ms

bun run cli/main.ts run fixtures/needs-llm.json
  [JESL CAP-UNBOUND] node=llm1 field=caps actual=Llm EXIT 2  215ms
```

## 1.5 Two kernels born from KERNEL-SPEC, then executed

```
bun run kernels/kernel-builder/emit.ts kernels/kernel-builder/fixtures/scope-check.spec.json
  EXIT 0  162ms

bun run kernels/kernel-builder/emit.ts kernels/kernel-builder/fixtures/event-bus.spec.json
  EXIT 0  170ms

bun run cli/main.ts run kernels/scope-check/workflow.json
  EXIT 0 PASS  266ms
  batches: seed → scope → assert-scope → receipt → sink
  patterns: gate.assert, math-eval, gate.assert, scopecheck.enforced, journal-sink

bun run cli/main.ts run kernels/event-bus/workflow.json
  EXIT 0 PASS  247ms
  batches: seed → receipt → sink
  patterns: gate.assert, bus.event.admitted, journal-sink

bun run kernels/scope-check/proof.ts   4/4 PASS EXIT 0  247ms
bun run kernels/event-bus/proof.ts     4/4 PASS EXIT 0  210ms
```

## 1.6 Master card E2E — JESL running JESL — EIGHT NODES — 7313ms

```
bun run cli/main.ts run kernels/kernel-builder/workflow.json
  EXIT 0 verdict PASS
  batches:
    ["seed"] → ["emit"] → ["tsc-gate"] → ["validate"]
    → ["prove"] → ["assert-sub"] → ["receipt"] → ["sink"]
```

Per-node evidence (from live.json results):

| node | pattern | state | anchor |
|---|---|---|---|
| seed | gate.assert | PASS | seed:0 |
| emit | shell-exec.exec | PASS | emit:bun run kernels/kernel-builder |
| tsc-gate | shell-exec.exec | PASS | tsc-gate:bunx tsc --noEmit |
| validate | workflow-machine | PASS | validate:sub:PASS |
| prove | shell-exec.exec | PASS | prove:bun run kernels/scope-check/pr |
| assert-sub | gate.assert | PASS | assert-sub:2 |
| receipt | master-kernel.built | PASS | kernel-builder:mk3-eight-node |
| sink | journal-sink | WRITTEN | sink:written |

What that means, mechanically:

1. `seed` (gate) admits.
2. `emit` (`shell-exec`) runs `bun run kernels/kernel-builder/emit.ts …golden-blueprint.json`. Stdout is a WorkflowDoc. Channel `stdout` is written once.
3. `tsc-gate` consumes `stdout` for sequencing and runs `bunx tsc --noEmit` (AUDIT 4a). Writes `tscOk` (fallback `{ok:1}`).
4. `validate` waits for **both** `stdout` (the doc) and `tscOk` (tsc finished). `workflow-machine` `JSON.parse`s the packet, `decodeDoc` + `validateDoc`, builds child handles from the **global registry** (FIX-1), `runProgram`s the child in-process (AUDIT 4b).
5. `prove` consumes `verdict` and runs `bun run kernels/scope-check/proof.ts` (AUDIT 4c). Writes `exitCode` 0.
6. `assert-sub` requires `verdict==PASS` AND `exitCode==0` (two asserts, anchor `assert-sub:2`).
7. triplet `master-kernel.built` + journal-sink.

This is the recursion. One Effect runtime. Child kinds never inherit the parent's handle table. tsc and generated proof are **nodes**, not a human checklist.

## 1.7 tsc of the tree — 6692ms EXIT 0

```
bunx tsc --noEmit
EXIT 0
```

Ran both as a standalone gate and as `tsc-gate` inside the master card. Same command. Same result.

## 1.8 What was NOT claimed

| Poster | This tree |
|---|---|
| 473/473 vitest | **not** claimed. This session: `vitest run` → **484 passed, 3 failed** (then boilerplate count updated 10→11 for `core/compiler.ts`; remaining 2 are pre-existing `lsp-gate` / ArtifactGate STACK_TRACE_ERROR). Object kernel + master kernel gates above are the proof. |
| `compileCard` missing | **present**: `core/compiler.ts` |
| emit writes only JSON+SKILL | **false**: schema.ts + driver.ts + proof.ts |
| 8-node builder as one `jesl run` | **TRUE NOW.** batches are eight sequential nodes. MK-3 landed. |
| BRACKET_MISSING unpinned | **pinned**: refusal.tier2-gen-no-bracket → BLUEPRINT_BRACKET_MISSING + empty sandbox |

---

# PART 2 — THE OBJECT KERNEL (how `jesl run` works)

## 2.1 Entry

`cli/main.ts` is the only `Effect.runPromise` edge besides script-tests and generated proofs.

```
parseArgs → dispatch → handleRun
  read JSON
  decodeDoc (Schema)
  validateDoc (unique ids, registry kinds, acyclic Kahn, tier-1 bans generation)
  checkUnbracketed (tier-2 generation requires bracket.contract)
  merge vars from doc.vars + --in file
  buildRunContext (handles FROM registry)
  provide CliLive (Shell/Fs/Http/Journal/HashCap)
  runProgram
  print { verdict, results, batches, rows, journal }
  exit 0 PASS / 1 FAIL / 2 refuse
```

Unknown kinds, cycles, unbracketed generation, missing caps refuse **before** a useful artifact. A FAIL verdict is not a refuse: the machine ran; a node asserted false.

## 2.2 Pinout — WorkflowDoc

```
$schema: "trident-workflow-v1"          literal
meta.name                               string
meta.tier                               1 | 2
meta.description                        optional
nodes[]  { id, type, config?, bracket?, class?, on?, retries?, timeoutMs?, oracle? }
edges[]  { from, to, via }
vars     optional Record<string, string>
```

`type` is a registry kind. `via` is a **channel name**. Downstream inbound[via] equals upstream outputs[via], else `{ok:1}` default.

`vars` are the DC rail: pre-written channels. A node with empty inbound is an entry node; it is ready on tick 0.

## 2.3 Registry — single kind→impl map

`core/registry.ts` `ALL_KINDS` is append-only. Each kind starts as a stub (`*.stub` evidence). `nodes/index.ts` imports every impl; each calls `replaceStubSync`. The CLI **must not** keep a parallel kind map. A forked map is the mock-split defect (real impls on the test path, stubs on the live path).

Families: deterministic, decision, evidence, execution, generation.

Caps live on the impl (`requiredCaps`). Executor pre-flight: if any ready node needs a cap not in `boundCaps`, the **whole** machine refuses `[JESL CAP-UNBOUND]`. No half-run.

CliLive binds Shell, Fs, Http. It does **not** bind Llm. `needs-llm.json` is the tripwire.

## 2.4 Dataflow clock — runProgram

Not a list. Readiness is derived from edges.

```
inbound[node]  = set of channel names the node reads (edges where to=node)
outbound[node] = [{to, via}] the node writes
written        = keys of vars (and later every via written)
READY          = not completed AND inbound ⊆ written
batch          = READY slice ≤ maxNodesFiring (15)
per node:
  journal invoke
  assemble inboundData[ch] = channelData.get(ch) ?? vars[ch]
  Effect.exit(handle.invoke)
  map success → NodeResult; Fail(E) → verdict FAIL; defect → INCONCLUSIVE
  journal verdict
  write each outbound via from outputs[via] ?? outputs.default ?? {ok:1}
sibling FAIL does not abort the batch (allSettled / Effect.exit)
loop until all completed or READY empty (deadlock)
verdict rollup: any FAIL → FAIL; else any INCONCLUSIVE → INCONCLUSIVE; else PASS
```

That is the aqueduct. Edges are pipes. Channels are water. The journal is the inspector.

## 2.5 Journal

Row:

```
seq, ts, run, node, kind (invoke|verdict|…), verdict?, evidence?, source, prev, self
```

`ts` is excluded from the hash so two identical runs at different wall times can still verify as the same content chain (when using the same hash function). `self = hash(canonicalSerialize(row without self,ts) + "\x00" + prev)`. First prev is `"genesis"`. `verifyChain` recomputes every self.

Evidence is a triplet `{ pattern, state, anchor }`. A stub pattern (`kind.stub`) means the registry was not wired. The builder proof explicitly forbids `executor.invoke` as a child's evidence — that was the silent-PASS lie.

## 2.6 Frozen tokens (runtime vocabulary — D15)

Exactly eight. Schema.TaggedError. Fixtures grep the string.

```
[JESL UNKNOWN-NODE]
[JESL CYCLE]
[JESL TIER-VIOLATION]
[JESL UNBRACKETED-GENERATION]
[JESL CAP-UNBOUND]
[JESL ORACLE-MISSING]
[JESL CHANNEL-UNSET]
[JESL NO-SEED]
```

Emission refusals (`BLUEPRINT_*`, `KIND_TIER_MISMATCH`, `DRIVER_*`) are **plain codes**. emit.ts header forbids minting a ninth bracketed token. Keep that split.

## 2.7 Node = Effect program

```
interface NodeImpl {
  kind: string
  family: NodeFamily
  requiredCaps: string[]
  invoke: (input: NodeInput, ctx: RunContext) => Effect<NodeResult, JeslError>
}
```

No `Promise` in the signature. No `runPromise` inside invoke. World I/O only through Context tags (`Shell`, `Fs`, `Http`, `Llm`, …) bound by a Layer at the edge.

Examples that ran today:

- `gate` — optional asserts over inbound JSON paths (`eq`, `ne`, …)
- `math-eval` — MathExpr IR (`subset`, `var`, `literal`, …) against `config.env`
- `triplet-writer` — stamps `{pattern,state,anchor}` onto a channel
- `journal-sink` — writes a row; evidence `journal-sink.WRITTEN`
- `pipeline` — passthrough (`PIPED`)
- `shell-exec` — `Shell.exec` cap, timeout, stdout as output
- `workflow-machine` — nested `runProgram`, depth ≤ 3, registry handles for the child

## 2.8 guard.json walkthrough (live)

Machine: four nodes. No vars. gateA has empty inbound → ready immediately.

Tick 1: gateA PASS, writes `seed` (default `{ok:1}` because no outputs.seed).
Tick 2: work-slot inbound `{seed}` satisfied, pipeline PIPED, writes `workOut`.
Tick 3: triplet writes `{pattern:"guard.work",…}`.
Tick 4: sink WRITTEN.

Eight journal rows (invoke+verdict × 4), chained from genesis. CLI exit 0.

---

# PART 3 — compileCard (MK-1)

File: `core/compiler.ts`.

```
compileCard(raw, { vars?, runId?, deadlineMs?, maxNodesFiring? })
  : Effect<CompiledProgram, JeslError>
```

`CompiledProgram`:

```
doc: WorkflowDoc
handles: Record<nodeId, NodeHandle>     // FROM registry
capsRequirements: Record<nodeId, cap[]>
r: Set<string>                          // union of required caps
budget: { startedAt, deadlineMs, maxNodesFiring }
runId: string
vars: Record<string, unknown>           // doc.vars merged with opts.vars
```

`toRunContext(program, boundCaps)` lifts the value into a `RunContext`. Still nothing has executed.

Import `nodes/index` before compile if you need real impls rather than stubs. Stubs still occupy the registry, so unknown-kind detection works either way; **running** a stub yields INCONCLUSIVE + `kind.stub`.

compile-smoke proved: golden compiles; `print` refuses UNKNOWN-NODE.

Handlers still inline decode/validate. They can call `compileCard` next; they do not have to for today's gates. The boundary exists so the Master Kernel and generated proofs share one compile path.

---

# PART 4 — THE MASTER KERNEL (how it uses JESL)

## 4.1 Identity

The Master Kernel is:

- a **host emitter** `kernels/kernel-builder/emit.ts` (`node:fs` is legal here — this is the driver edge, not `core/`)
- a **workflow card** `kernels/kernel-builder/workflow.json` that shells the emitter then recursively casts stdout
- a **script-test** `kernels/kernel-builder/proof.ts` (32 rows: MK-3 roster + BRACKET_MISSING + emission + refusals)

It compiles a KERNEL-SPEC into a kernel directory the object kernel already knows how to run.

```
MASTER BLUEPRINT (wave-manager)     MASTER KERNEL
wave-spec.json                      KERNEL-SPEC.json / blueprint
WAVE SPEC VALIDATION                validateBlueprint (AUDIT 2+3)
action=generate                     emitKernel + shell-exec
generate backend                    emit → (optional tsc) → workflow-machine → proof
wave-manager tool                   jesl CLI + emit.ts
```

Same shape: admit → compile → gate → observe → harvest. Different substrate.

## 4.2 KERNEL-SPEC shape (what emit actually parses)

Direct blueprint:

```
{ "blueprint": { name, description, nodes, edges, fixtures, skill, vars?, kind?, tier?, caps?, driver? } }
```

or the blueprint object itself.

Roster (v2.0):

```
{
  "expectedCount": 1,
  "kernels": [{
    "name": "event-bus",
    "kind": "tier1-machine",
    "tier": 1,
    "caps": ["Shell","Fs"],
    "driver": omitted unless Llm,
    "description": "...",
    "blueprint": { nodes, edges, fixtures, skill, vars? },
    "skill": { trigger, inputs, outputs, when }
  }]
}
```

emit CLI merges roster identity onto the blueprint. That is how today's two births were driven (`scope-check.spec.json`, `event-bus.spec.json`).

## 4.3 Audits

**AUDIT 1** for a workflow is `decodeDoc`/`validateDoc` on the *emitted* doc (and `compileCard`). The roster count/slug PLACEHOLDER_RE gauntlet is wave-manager machinery; emit checks name slug + description non-empty.

**AUDIT 2 — cross-constraints** (when `kind`/`caps`/`driver`/`tier` present):

| code | when |
|---|---|
| BLUEPRINT_KIND_UNKNOWN | kind ∉ {tier1-machine, tier2-llm, lifecycle-stage, emitted-product} |
| KIND_TIER_MISMATCH | tier1-machine with tier≠1 or Llm; tier2-llm with tier≠2 or no Llm; generation node on tier-1 |
| DRIVER_MISSING_WHEN_LLM | Llm ∈ caps and driver empty |
| DRIVER_WITHOUT_LLM | driver named and Llm ∉ caps |
| BLUEPRINT_CAP_UNKNOWN | cap not in {Shell,Fs,Http,Llm,ToolClient,Subagent} |
| BLUEPRINT_BRACKET_MISSING | tier-2 generation node without bracket.contract |

**AUDIT 3 — grammar:** unique ids, kinds in ALL_KINDS, edges real, via non-empty, reachability from entry nodes, golden fixture, expect PASS|FAIL, negative `at` is a real node, skill present.

**AUDIT 4 — machine-doc:** tsc-gate (4a, `bunx tsc --noEmit` as a node), recursive `workflow-machine` (4b), generated `proof.ts` as a node (4c). The master card that ran this session executed all three. The builder NEVER blesses an unproven kernel.

## 4.4 What emit writes (MK-2 — landed)

```
kernels/<name>/
  workflow.json     WorkflowDoc, meta.tier from blueprint, bracket copied
  schema.ts         Schema literals for name, tier, used kinds, caps, node ids
  driver.ts         Mock Llm Layer if Llm∈caps; otherwise caps + DRIVER_NAME
  proof.ts          compileCard + runProgram + verifyChain over every fixture
  SKILL.md          human pinout
  fixtures/<k>.vars.json
  activities.ts     only if needsActivities
```

Stdout = `JSON.stringify(workflow)` only. Stderr = refusal JSON. Exit 2 on refuse.

## 4.5 Recursion law (FIX-1)

`workflow-machine` builds **child** handles by walking the **child** node types through `getRegisteredImplSync`. It does not pass the parent's `nodeHandles`. Depth cap 3. Missing stdout → FAIL `MISSING_WORKFLOW`, not a frozen token (the child never started).

shell-exec must be bound (CliLive). Timeouts on the builder card: emit 60s, tsc-gate 120s, prove 60s. tsc-gate took ~7s inside the 7313ms master run.

## 4.6 Why emit is allowed to use node:fs

Purity law: `core/` and `nodes/` do not import `node:*`. emit.ts is a **driver-edge tool**, like `cli/main.ts` and `drivers/cli-live.ts`. The builder card talks to it through the Shell cap. That is a fuse, not a leak: without CliLive, emit cannot run inside `jesl run`.

---

# PART 5 — THE TWO BORN KERNELS

## 5.1 scope-check (tier1-machine)

KERNEL-SPEC: `kernels/kernel-builder/fixtures/scope-check.spec.json`

Graph:

```
seed (gate)
  --seed--> scope (math-eval subset(outputs ⊆ authorized))
  --result--> assert-scope (gate eq true)
  --gate--> receipt (triplet scopecheck.enforced)
  --data--> sink
```

`config.env.outputs` = login.ts, session.ts.
`config.env.authorized` = those plus router.ts.
subset → true. Gate PASS. Live patterns as in §1.5.

This is MPSE as a node, not as a second runtime. The math is the `MathExpr` IR already in `math-eval`.

## 5.2 event-bus (tier1-machine) — the LASME backplane stub

KERNEL-SPEC: `kernels/kernel-builder/fixtures/event-bus.spec.json`

Graph:

```
seed (gate)
  --seed--> receipt (triplet bus.event.admitted)
  --data--> sink
vars.event = "bash.tool.after"
```

Live: three nodes, six journal rows, pattern `bus.event.admitted`.

This is the smallest legal bus: admit, stamp, seal. Lexicons do not live inside it. They **fill** `vars.event` (or a live channel) before cast.

## 5.3 Generated proof contract

Born `proof.ts` (from jesl root):

```
bun run kernels/<name>/proof.ts
```

It:

1. asserts schema.ts and driver.ts exist
2. `compileCard(workflow.json, { vars: fixture.vars })`
3. `toRunContext` with boundCaps Shell|Fs|Http|Llm
4. `runProgram`
5. compares verdict to fixture.expect
6. `verifyChain`
7. if fixture.at and expect FAIL, asserts that node FAILed

Today both goldens: 4/4 PASS.

A negative fixture that cannot actually FAIL (vars that the graph ignores) is a lie. Do not add `expect: FAIL` unless the machine can fail. scope-check's outsider case would require swapping `config.env.outputs`, which vars cannot currently do. It was omitted on purpose.

---

# PART 6 — LASME OVER JESL (aqueduct, not splash)

Paragon's L3 is LASME: Lexicon + Actor + State Machine + Engine. Aether is a host event source. JESL is the engine pin + the packet format.

```
HOST  tool.execute.after / event message.updated / bash
  │  JSON Event { type, ts, source, payload }
  ▼
LEXICON     FLAG { family, arm, span }           no I/O
  ▼
STATE MACHINE  PERMIT { from, to, allow[] }      no I/O
  ▼
ADAPTER     fills vars/channels on a born pinout
  ▼
ENGINE      jesl runProgram                      only Effect world-touch
  ▼
ACTOR       fiber + channel store + journal cursor
```

## 6.1 Packets (the binary)

Machines do not emit paragraphs. They emit objects that already match a Schema.

```
Event   { type: string, ts: number, source: string, payload: unknown }
Flag    { family: string, arm: string, span?: string }
Permit  { state: string, event: string, allow: string[] }
Packet  WorkflowDoc + vars                         // the card
Receipt { verdict, batches, results, rows }        // the journalled run
```

The event-bus kernel's pinout is the Packet for "something happened." scope-check's pinout is the Packet for "are these paths authorized?"

Different pinout ⇒ different born directory. Shared kernel ⇒ shared schema. Do not ram research, claim-gating, and bash-watch into one mega-graph.

## 6.2 Dynamic var X on every bash of event E

Do **not** rewrite the source card file on every event. That is soldering a new board mid-flight.

Legal currents:

1. **DC seed** — adapter builds `{...card, vars:{event}}` → decode → one run. Stateless.
2. **Live channel** — long-lived actor; `channels.set("event", payload)` after lexicon+permit. Journal every write.
3. **Durable** — Workflow/Activity if process death must not lose the register.

event-bus today is (1). Productizing (2) is a host adapter + `SubscriptionRef`, not a new bible.

## 6.3 Who must not do what

| Piece | Must | Must not |
|---|---|---|
| Lexicon | FLAG | Shell, files, invent cards |
| Machine | total `(state,symbol)→(state',permit)` | run I/O; XState as runner |
| Engine (JESL) | execute permitted packets | second interpreter |
| Actor | hold live state + Scope | be a new runtime |
| Adapter | host event → Schema.decode Event | `JSON.parse` as the only codec of the card |
| Aether/Shadow | emit events | execute cards |
| MPSE | integer oracles inside math-eval / oracle-gate | become the scheduler |
| PBA/PTA | scan the bus | call Shell |

Think cannot authorize bash. T0 cannot authorize I/O. Same E7 as always.

## 6.4 Worked packet — bash → event-bus

1. Kernel already born: `kernels/event-bus/workflow.json`.
2. Lexicon: `tool===bash && filter` → `{family:"bash.watch", arm:"hit"}`.
3. Machine: IDLE + hit → permit `SEED_EVENT`.
4. Adapter: `vars.event = "bash.tool.after"` or live channel write.
5. Engine: `jesl run kernels/event-bus/workflow.json` (or in-process `runProgram`).
6. Receipt: journal contains `bus.event.admitted` + `journal-sink.WRITTEN`.

Wrong: lexicon spawns. Wrong: machine `child_process`. Wrong: prompt text authorizes. Right: caps + pinout + journal.

## 6.5 Electrical-engineering reading (why this works)

| Hardware | JESL |
|---|---|
| Device pinout | KERNEL-SPEC / schema.ts |
| Voltage / typed packet | card vars + channels |
| Schematic | nodes + edges |
| Power rail | Layer / caps |
| Fuse | CAP-UNBOUND, UNKNOWN-NODE, BLUEPRINT_* |
| Oscilloscope | journal + verifyChain |
| Short | raw JSON with no Schema; two runtimes on one pin |
| Register | actor channel |
| Clock edge | host hook |

`any data can flow through JSON` is true the way any voltage can flow through copper. The pinout is what prevents fire. The compiler is the DRC.

---

# PART 7 — AUTHORING

## 7.1 To run work

Write or emit a `trident-workflow-v1` document.

```
bun run cli/main.ts validate <file>
bun run cli/main.ts run <file> [--in vars.json] [--driver cli|test]
```

## 7.2 To birth a kernel

Write a KERNEL-SPEC. Kinds in ALL_KINDS. Golden fixture that the graph can actually PASS.

```
bun run kernels/kernel-builder/emit.ts path/to/spec.json
bun run cli/main.ts run kernels/<name>/workflow.json
bun run kernels/<name>/proof.ts
```

## 7.3 To add a node kind

1. Implement `nodes/<kind>.ts` as NodeImpl (real invoke + error paths).
2. Register via `replaceStubSync` from `nodes/index.ts`.
3. Append to ALL_KINDS first if new (append-only).
4. ≥2 adversarial tests.
5. Never add a handler-side kind map.

## 7.4 To write a node in Effect

```
invoke: Effect.fnUntraced(function* (input, ctx) {
  const t0 = yield* Clock.currentTimeMillis
  if (badDoc) return yield* new JeslChannelUnset({ ... })
  return { verdict: "PASS", outputs, evidence, timing: { startMs: t0, endMs: yield* Clock.currentTimeMillis } }
})
```

No `Date.now`. No `fetch`. No `runPromise`. Fail with TaggedError when the *document* is wrong; `verdict: FAIL` when an *assert* is wrong.

## 7.5 Card doctrine

Structure is the machine's. Data is the author's. PLACEHOLDER_RE is the wave-spec tripwire. For KERNEL-SPEC, empty name / unknown kind / missing golden are the tripwires.

---

# PART 8 — FILE MAP (this tree)

```
jesl/
  core/
    schema.ts       WorkflowDoc Schema, decodeDoc, validateDoc
    graph.ts        (helpers; Kahn also in schema)
    channels.ts     named store
    bus.ts          EventBus
    caps.ts         Context tags + requireCaps
    errors.ts       8 TaggedErrors + JESL_TOKENS
    executor.ts     runProgram
    journal.ts      chain + verifyChain
    registry.ts     ALL_KINDS + replaceStubSync
    evidence.ts     adjudicator
    compiler.ts     compileCard + toRunContext          NEW
  nodes/            kind impls + index.ts wiring
  drivers/cli-live.ts   Shell/Fs/Http/HashCap Layers
  cli/              run / validate / replay
  algorithms/       10+ cards including guard, oracle
  fixtures/         bad-*.json token tripwires
  kernels/
    kernel-builder/
      emit.ts       MK-2 emitter
      proof.ts      32-row script-test (MK-3 roster + BRACKET_MISSING)
      workflow.json master card (8 nodes: seed emit tsc-gate validate prove assert-sub receipt sink)
      prove-plant.ts live receipt writer
      compile-smoke.ts
      fixtures/*.spec.json
    scope-check/    BORN this session
    event-bus/      BORN this session
```

Purity: `core/` and `nodes/` stay free of `node:fs` except historical sins — do not add more. emit/cli/drivers are the door.

---

# PART 9 — REFUSAL CATALOG

## 9.1 Runtime (frozen)

See §2.6. Always EXIT 2, stderr contains the token twice (formatted + bare), zero PASS artifact.

## 9.2 Emission (plain)

```
BLUEPRINT_NOT_OBJECT
BLUEPRINT_NAME_MISSING / _INVALID
BLUEPRINT_DESCRIPTION_MISSING
BLUEPRINT_KIND_UNKNOWN
BLUEPRINT_TIER_INVALID
BLUEPRINT_CAP_UNKNOWN
BLUEPRINT_NODES_EMPTY
BLUEPRINT_NODE_ID_MISSING / _DUPLICATE
BLUEPRINT_NODE_KIND_UNKNOWN
BLUEPRINT_BRACKET_MISSING
BLUEPRINT_EDGES_MISSING
BLUEPRINT_EDGE_FROM_UNKNOWN / _TO_UNKNOWN / _VIA_MISSING
BLUEPRINT_NODE_UNREACHABLE
BLUEPRINT_GOLDEN_FIXTURE_MISSING
BLUEPRINT_FIXTURE_EXPECT_INVALID
BLUEPRINT_NEGATIVE_AT_UNKNOWN
BLUEPRINT_SKILL_MISSING
KIND_TIER_MISMATCH
DRIVER_MISSING_WHEN_LLM
DRIVER_WITHOUT_LLM
BLUEPRINT_PATH_MISSING
BLUEPRINT_READ_FAILED
EMIT_WRITE_FAILED
```

All AUDIT-2/3 codes in this list that proof.ts can hit were hit this session, **including BRACKET_MISSING** (`refusal.tier2-gen-no-bracket`: kind=tier2-llm, tier=2, caps=[Llm], driver=mock-live, prompt node without bracket.contract → BLUEPRINT_BRACKET_MISSING, sandbox empty).

---

# PART 10 — TROUBLESHOOTING

| Symptom | Cause | Move |
|---|---|---|
| INCONCLUSIVE + `kind.stub` | nodes/index not imported | import the index at the run edge |
| CAP-UNBOUND on shell-exec | not CliLive | `jesl run` without provide, or test driver |
| workflow-machine MISSING_WORKFLOW | stdout empty / wrong via | emit must print ONLY the doc; via must be `stdout` |
| workflow-machine PARSE_FAIL | emit printed logs to stdout | keep logs on stderr |
| emit BLUEPRINT_* + files exist | you emitted to a dirty dir after a previous success | refuse path does not write; leftover is prior run |
| generated proof FAIL@at never fires | fixture cannot influence the node | change config, not a dummy var |
| chain verify false | hashing ts or mutating rows | ts excluded; don't edit self |
| ninth `[JESL FOO]` | emit used a bracketed code | strip it; token sweep is a gate |
| bun test | @effect/vitest | `npx vitest run` |
| Python smoke | second kernel | `it.effect` or jesl fixture |

---

# PART 11 — LAWS (binding)

**E1** Construction ≠ execution. `compileCard` returns a value.
**E2** A / E / R. Success in NodeResult. Expected fail in TaggedError. Caps in R.
**E3** Layers bind the world. core/ does not `fetch`.
**E4** Schema is the first gate.
**E5** Journal is the proof. Replay must not re-pay world I/O when Activities exist; today's session kernels are ephemeral fibers.
**E6** Sibling isolation. Effect.exit per node.
**E7** Think cannot do. Scanners flag; kernels invoke.
**E8** Frozen eight. No ninth token.
**E9** Interrupt/Scope at the run edge (CliLive child processes must die on timeout — shell-exec already SIGKILLs).
**E10** One runPromise edge per process.

**L1** Re-validate every crossing (parent validateDoc, child decodeDoc).
**L2** Compiler verifies its own output (workflow-machine on stdout).
**L3** Completion is granted (assert-sub + proof.ts), never claimed by emit itself.
**L4** Failure-first. The refusal catalog IS the architecture.
**FIX-1** Child handles from the global registry.

---

# PART 12 — PROCEDURES

## P1 Cast a card

```
cd jesl
bun run cli/main.ts run algorithms/guard.json
# expect verdict PASS, exit 0
```

## P2 Birth a kernel

```
# author KERNEL-SPEC
bun run kernels/kernel-builder/emit.ts my.spec.json
bun run cli/main.ts run kernels/<name>/workflow.json
bun run kernels/<name>/proof.ts
```

## P3 Prove the builder

```
bun run kernels/kernel-builder/proof.ts
# 32/32
bun run cli/main.ts run kernels/kernel-builder/workflow.json
# master card PASS — eight nodes, tsc-gate + prove green
bun run kernels/kernel-builder/prove-plant.ts
# live.json 15/15
```

## P4 Token tripwire

```
bun run cli/main.ts run fixtures/bad-unknown-kind.json   # EXIT 2
```

## P5 compileCard

```
bun run kernels/kernel-builder/compile-smoke.ts
```

---

# PART 13 — CORRECT / WRONG

| Wrong | Correct |
|---|---|
| Author product logic in Effect.gen | Author workflow.json; implement kinds in Effect |
| Python smoke | jesl run + generated proof.ts |
| Date.now in nodes | Clock.currentTimeMillis |
| Promise.all ready nodes | Effect.forEach + Effect.exit |
| Infer Llm from "contains prompt" | caps explicit + DRIVER_MISSING_WHEN_LLM |
| Parent handle table for child | getRegisteredImplSync per child type |
| Mutate card JSON every bash | vars seed or live channel |
| Lexicon calls Shell | FLAG only |
| README "473 pass" | live.json + proof table |
| 2.0 boilerplate bible instead of emit | emit writes the kernel |
| bun test | npx vitest run / bun run proof.ts |
| Ninth token | plain BLUEPRINT_* code |

---

# PART 14 — REMAINING GATES (honest remaining work)

1. **Live OpenCode adapter** filling event-bus vars from `tool.execute.after` with a fixture, not a paragraph.
2. **Durable actor** if bash-register must survive process death (today's kernels are ephemeral fibers).
3. **Vitest remaining fails** — `lsp-gate` attachArtifactGate STACK_TRACE_ERROR (pre-existing wraps). This session measured 484 passed / 3 failed before the boilerplate count was corrected 10→11 for `core/compiler.ts`. Do not cite 473/473.
4. **Wave-spec PLACEHOLDER_RE gauntlet** is a separate compiler; do not pretend `jesl run` checks 200c mission floors.
5. **MK-4** — one-shot autoresearch + testing-pipeline order cards (not this session).

MK-3 (tsc-gate + prove as nodes) **landed**. BRACKET_MISSING **pinned**. The eight-node poster is now the eight-node machine.

---

# PART 15 — QUICK REFERENCE

```
# object kernel
bun run cli/main.ts run <workflow.json>
bun run cli/main.ts validate <workflow.json>

# master kernel
bun run kernels/kernel-builder/emit.ts <spec.json>
bun run kernels/kernel-builder/proof.ts
bun run cli/main.ts run kernels/kernel-builder/workflow.json

# born kernels (this session)
bun run cli/main.ts run kernels/scope-check/workflow.json
bun run cli/main.ts run kernels/event-bus/workflow.json
bun run kernels/scope-check/proof.ts
bun run kernels/event-bus/proof.ts

# compiler
bun run kernels/kernel-builder/compile-smoke.ts
```

Exit 0 = PASS. Exit 1 = FAIL verdict. Exit 2 = refuse.

Live receipt: `public/jesl/live.json` — **15/15**. Builder proof 32/32. Master card: 8 sequential batches. tsc EXIT 0.

---

# PART 16 — GLOSSARY

**Card** — packet matching a kernel pinout (workflow) or a KERNEL-SPEC.
**Kernel** — compiled Effect machine + schema + driver + proof.
**Master Kernel** — emitter + recursive cast that births kernels.
**Channel** — named wire (`via`).
**Cap** — Context.Tag bound by a Layer.
**Fiber** — Effect green thread running invoke.
**Journal** — sha-chained invoke/verdict rows.
**Fixture** — vars + expected verdict for proof.ts.
**Actor** — live run (fiber + channels + cursor).
**Lexicon** — matcher that FLAGs, never decides.
**Permit** — machine output allowing an effect-class.
**Aqueduct** — typed JSON bus; the opposite of prose splash.

---

# PART 17 — THE MACRO PIPELINE (ASCII, measured)

```
KERNEL-SPEC.json
        │  validateBlueprint  (AUDIT 2+3)
        ▼
    emitKernel  ──writes──► kernels/<name>/{workflow,schema,driver,proof,SKILL,fixtures}
        │  stdout = WorkflowDoc          channel: stdout
        ▼
    tsc-gate  bunx tsc --noEmit          channel: tscOk   AUDIT 4a
        │
        ▼
 workflow-machine  decodeDoc validateDoc handles-from-registry runProgram
        │  child verdict                 channel: verdict  AUDIT 4b
        ▼
    prove  bun run kernels/<name>/proof.ts
        │  exitCode 0                    channel: exitCode AUDIT 4c
        ▼
   assert-sub  $.verdict == PASS ∧ $.exitCode == 0
        ▼
   triplet master-kernel.built + journal-sink     ← runtime effect that EXISTS
```

Object path (no emit):

```
workflow.json → decodeDoc → validateDoc → runProgram → journal
```

Both paths share `runProgram`. That is the whole point.

---

# PART 18 — EXAMPLE KERNEL-SPEC (event-bus, abbreviated)

See `jesl/kernels/kernel-builder/fixtures/event-bus.spec.json` for the full file that actually emitted today's `kernels/event-bus/`.

Identity: name `event-bus`, kind `tier1-machine`, tier `1`, caps `Shell,Fs`, no driver.
Grammar: seed → receipt → sink, vars.event seeded, golden PASS.
Born files listed in §5.2. Cast PASS. Proof 4/4.

---

# PART 19 — EXAMPLE KERNEL-SPEC (scope-check)

See `jesl/kernels/kernel-builder/fixtures/scope-check.spec.json`.

math-eval subset against config.env. Live PASS. Proof 4/4. This is MPSE-on-the-wire: the IR is data in the packet; the evaluator is a node.

---

# PART 20 — EFFECT ISA (minimum to implement a kind)

`Effect<A,E,R>` is a value. `yield*` in `Effect.gen`. TaggedError for E. Context.Tag for R. Layer.succeed / Layer.effect to bind. Clock, not Date. Effect.exit around siblings. runPromise only at CLI/proof edge.

Full programming canon: companion `EFFECT_TS_KERNEL_PROGRAMMING_LIBRARY.md` if present. This bible does not duplicate it.

---

# PART 21 — SESSION RECEIPT (copy)

```
date: 2026-09-09
tree: /workspace/jesl
compile-smoke: EXIT 0
builder-proof: 27/27 EXIT 0
guard: PASS
oracle: PASS
UNKNOWN-NODE: EXIT 2
CYCLE: EXIT 2
CAP-UNBOUND: EXIT 2
emit scope-check: EXIT 0 files {workflow,schema,driver,proof,SKILL,fixtures}
emit event-bus: EXIT 0 same surface
cast scope-check: PASS
cast event-bus: PASS
proof scope-check: 4/4
proof event-bus: 4/4
master card jesl run kernel-builder/workflow.json: PASS
  emit shell-exec PASS
  workflow-machine sub:PASS
live.json: 12/12 pass
tsc --noEmit: EXIT 0 (after generated proof expect:string)
```

If a later agent changes emit.ts and cannot reproduce this table, the bible is not stale — the plant regressed.

---

# PART 22 — OPERATOR PACKET FOR THE NEXT BUILDER

```
Do not write v4.0 of a JESL spec.
Reproduce public/jesl/live.json 15/15 including eight-node master-card-e2e.
Then host adapter: tool.execute.after bash → event-bus vars.event
  with a fixture, not a paragraph.
Then MK-4: one-shot autoresearch + testing-pipeline order cards.
No Python. No ninth token. No second runtime.
Do not cite vitest 473/473. Cite live.json.
```

---

**CANON LINE:** JESL is a typed aqueduct. Cards are packets. Kernels are Effect engines. The Master Kernel prints packets the same engine already runs. Lexicons and machines fill packets. The journal is the only proof. This file is true insofar as Part 1 still executes.

**— END OF THE JESL AUTHORITATIVE RUNTIME BIBLE —**

---

# PART 23 — NODE CATALOG (registry families, this tree)

Deterministic: event-filter, capture-engine, machine, gate, oracle-gate, circuit-breaker, state-machine, journal-sink, triplet-writer, sqlite-sink, replay-source, pipeline, parallel, retry-chain, fallback-chain, pause, cron-trigger, event-reactivate.

Decision: ratio-classifier, synapse, intent-classifier, escalation-memory, evidence-gate, layer-loader, math-eval, oracle-discharge, claim-gate, config-lock, workflow-machine, mpse-discharge.

Evidence: evidence-machine, audit-registry.

Execution: shell-exec (Shell), python-exec, http-request (Http), file-io (Fs).

Generation: prompt, subagent-dispatch (tier 2 + bracket).

A born kernel may only name kinds in this list. emit refuses BLUEPRINT_NODE_KIND_UNKNOWN otherwise.

---

# PART 24 — EXECUTOR PSEUDOCODE (aligned to executor.ts)

```
function runProgram(doc, ctx):
  inbound, outbound ← from edges
  written, channelData ← from ctx.vars and doc.vars
  completed ← ∅
  rows ← [] ; prev ← "genesis"
  while |completed| < |nodes|:
    ready ← [n | n ∉ completed, inbound[n] ⊆ written]
    if ready empty: deadlock / CHANNEL-UNSET path
    batch ← ready[0 .. maxNodesFiring)
    for n in batch: if requiredCaps[n] ⊈ boundCaps: fail CAP-UNBOUND
    forEach concurrent n in batch:
      append invoke row
      inboundData ← { ch: channelData[ch] }
      nr ← Exit(handle[n].invoke({node, inbound}, ctx))
      append verdict row
      for e in outbound[n]:
        channelData[e.via] ← nr.outputs[e.via] ?? {ok:1}
        written.add(e.via)
      completed.add(n)
  return { results, batches, rows, verdict }
```

This is what ran for guard, oracle, both born kernels, the child of workflow-machine, and the master card itself.

---

# PART 25 — WHY THE 80% FEELING WAS RIGHT, AND WHAT CLOSED IT

The Master Blueprint v3.1 had the lifecycle map. emit.ts on an earlier disk only wrote JSON+SKILL. Previous session of this plant closed MK-1 and MK-2. **This session closed MK-3:**

- eight-node `kernel-builder/workflow.json` on disk and in a live `jesl run`
- tsc-gate as AUDIT 4a (shell-exec `bunx tsc --noEmit`, PASS, ~7s)
- prove as AUDIT 4c (generated `kernels/scope-check/proof.ts`, PASS)
- dual-edge sequencing so validate still receives emit's WorkflowDoc on `stdout` after tsc
- BRACKET_MISSING adversarial pin (32/32)
- `prove-plant.ts` re-measured 15/15 into `public/jesl/live.json`
- Kernel Plant observatory UI consumes that receipt bundle

That is the plant. Remaining work is a host adapter, a durable actor, and the two pre-existing lsp-gate vitest fails — listed in Part 14.

---

**CANON LINE (repeat):** JESL is a typed aqueduct. Cards are packets. Kernels are Effect engines. The Master Kernel prints packets the same engine already runs. The journal is the only proof.

**— END —**


# PART 26 — MK-3 CHANNEL LAW (why eight nodes is not a poster)

The naive 8-node chain `emit → tsc-gate → validate` is a **channel collision**. `via` is a global name. `shell-exec` writes `outputs.stdout`. If tsc-gate sits between emit and validate with `via: stdout`, validate would receive tsc's compiler log, not the WorkflowDoc.

The machine that actually ran uses **fan-out + sequencer token**:

```
edges:
  seed      → emit       via seed
  emit      → tsc-gate   via stdout     # sequencing; tsc-gate ignores the doc
  emit      → validate   via stdout     # the doc, written ONCE
  tsc-gate  → validate   via tscOk      # tsc-gate has no tscOk output → fallback {ok:1}
  validate  → prove      via verdict
  validate  → assert-sub via verdict
  prove     → assert-sub via exitCode
  assert-sub→ receipt    via gate
  receipt   → sink       via data
```

Readiness is `inbound ⊆ written`, not "all upstream nodes completed" in the graph-theory sense. After emit writes `stdout`:

- tsc-gate's only required channel is `stdout` → READY
- validate requires `stdout` AND `tscOk` → NOT READY

After tsc-gate writes `tscOk`, validate fires. After validate writes `verdict`, prove fires. After prove writes `exitCode`, assert-sub fires (needs both `verdict` and `exitCode`).

Measured batches from live.json master-card-e2e:

```
["seed"] ["emit"] ["tsc-gate"] ["validate"] ["prove"] ["assert-sub"] ["receipt"] ["sink"]
```

Eight sequential batches. Zero parallelism on this card. That is the intended ladder.

If tsc-gate FAILs, its verdict is FAIL; the CLI rollup is FAIL if any node FAILs. validate may still run (the scheduler does not abort the graph on FAIL) but the card cannot PASS. That is honest: a red tsc does not produce a green master receipt.

assert-sub has two asserts. Live evidence anchor `assert-sub:2` means both `$.verdict == PASS` and `$.exitCode == 0` held.

prove's cmd is baked to `bun run kernels/scope-check/proof.ts` because the golden blueprint emits scope-check. A different blueprint requires a card variant (house convention: copy workflow.json, change emit.cmd and prove.cmd). There is no templating node on this machine. Do not invent one in a poster.

---

# PART 27 — HOW JESL IS USED *INSIDE* THE MASTER KERNEL

This is the recursion, named.

1. **The Master Kernel is itself a JESL card.** `kernels/kernel-builder/workflow.json` is `trident-workflow-v1`. It is not a Python script with a JESL accent. `jesl run` is the only way the eight-node ladder executes.

2. **emit.ts is not a second interpreter.** It is a Shell program the `shell-exec` node invokes under CliLive. It validates a KERNEL-SPEC with plain BLUEPRINT_* codes (not frozen tokens) and writes a kernel directory. Its stdout is a WorkflowDoc — the same Schema `decodeDoc` already knows.

3. **validate is JESL running JESL.** `workflow-machine` parses stdout, `decodeDoc`s, `validateDoc`s, builds child handles from `getRegisteredImplSync` (FIX-1), and `runProgram`s the child with `_workflowDepth+1`. Depth cap 3. The child's evidence patterns are the child's kinds: `gate.assert`, `math-eval`, `journal-sink` — never `executor.invoke`.

4. **prove is JESL proving JESL.** The generated `proof.ts` calls `compileCard` then `runProgram` then `verifyChain`. It is a script-test, invoked through Shell so its exit code is a channel (`exitCode`) the parent gate can assert.

5. **tsc-gate is the type kernel, not a human.** `bunx tsc --noEmit` is AUDIT 4a. It ran as a node. 7313ms master card includes that cost.

6. **Receipt pattern is `master-kernel.built`.** The previous six-node card stamped `kernel-builder.built`. The eight-node card stamps the thing it actually is.

There is one Effect runtime. There is one `runProgram`. The Master Kernel is a card that emits cards and then is those cards.

---

# PART 28 — LASME L↔A↔SM↔E AS PACKETS (not prose)

```
L  Lexicon     FLAG  { family, arm, span? }           JSON. no I/O.
A  Adapter     fills vars / channels from a host event
SM State machine  born kernels (scope-check, event-bus, guard)
E  Engine      jesl runProgram + journal
   Actor       fiber holding the live register
```

Worked packet this plant actually ran:

- **SM = scope-check.** Packet is a WorkflowDoc whose math-eval node has `config.env.outputs ⊆ authorized`. The permit is the gate's `$.result == true`. Live PASS. This is MPSE-on-the-wire: the IR is data; the evaluator is a node.

- **Backplane = event-bus.** Packet is a WorkflowDoc with `vars.event = "bash.tool.after"`. The permit is `bus.event.admitted`. Live PASS. Lexicons do not live inside this kernel. They fill `vars.event`.

- **E = the object kernel.** `cli/main.ts` → `compile-equivalent` decode/validate → CliLive → `runProgram`. Exit 0/1/2.

- **L and A are not in this tree as running hosts.** The born event-bus is the pinout they must hit. A host adapter that `JSON.parse`s a bash hook and writes `vars.event` is the next code gate (Part 14.1), not a paragraph in a bible.

Wrong: lexicon spawns a shell. Wrong: state machine `child_process`. Wrong: a prompt text "authorizes" bash. Right: FLAG → PERMIT → adapter fills a pinout → engine runs → journal.

---

# PART 29 — prove-plant.ts (the receipt writer)

File: `kernels/kernel-builder/prove-plant.ts`.

It is the anti-theatrical instrument. It spawnSyncs each gate, records `{id,cmd,exit,wantExit,ms,stdout,stderr,verdict,batches,results,pass}`, writes `public/jesl/live.json` and `artifacts/jesl-live.json`. Schema `jesl-live-v1`.

Gates this session, in order:

| id | wantExit | observed | ms |
|---|---|---|---|
| compile-smoke | 0 | 0 | 210 |
| builder-proof | 0 | 0 | 222 |
| cast-guard | 0 | 0 | 266 |
| cast-oracle | 0 | 0 | 225 |
| emit-scope-check | 0 | 0 | 162 |
| emit-event-bus | 0 | 0 | 170 |
| born-scope-check | 0 | 0 | 266 |
| born-scope-check-proof | 0 | 0 | 247 |
| born-event-bus | 0 | 0 | 247 |
| born-event-bus-proof | 0 | 0 | 210 |
| master-card-e2e | 0 | 0 | 7313 |
| token-UNKNOWN-NODE | 2 | 2 | 191 |
| token-CYCLE | 2 | 2 | 203 |
| token-CAP-UNBOUND | 2 | 2 | 215 |
| tsc | 0 | 0 | 6692 |

15/15. If this table cannot be reproduced, the plant regressed. The observatory UI reads this file. Do not hand-edit live.json.

---

# PART 30 — OBJECT KERNEL INTERNALS (executor, this tree)

`runProgram` (`core/executor.ts`) is a dataflow clock, not a list walker.

**Graph build.** For every node, `inbound[id] = set(via)` of edges targeting it. `outbound[id] = [{to, via}]`. Channels are global: two edges with the same `via` share one slot in `written` / `channelData`.

**Seed.** `ctx.vars` and `doc.vars` are pre-written. A node with empty inbound is an entry node. seed on the master card is that node.

**Ready set.** A node is ready when it is not completed and every required channel name is in `written`. READY is derived every tick. There is no explicit "after node X" besides channels.

**Cap preflight.** Before invoking a batch, every ready node's `requiredCaps` must be ⊆ `boundCaps`. Else the **whole** run fails `[JESL CAP-UNBOUND]`. No half-run. CliLive binds Shell, Fs, Http. Not Llm. `needs-llm.json` is the tripwire that ran EXIT 2 this session.

**Invoke.** `Effect.exit(handle.invoke)`. Success → NodeResult. TaggedError → verdict FAIL (unless the CLI maps it to EXIT 2 before run). Defect → INCONCLUSIVE. Sibling FAIL does not abort the batch.

**Writeback.** For each outbound edge, `channelData[via] = outputs[via] ?? outputs.default ?? {ok:1}`. The `{ok:1}` fallback is why tsc-gate's `via: tscOk` sequences without a real `tscOk` field.

**Journal.** invoke row then verdict row, `self = hash(canonicalSerialize(row without self,ts) + "\x00" + prev)`, first prev `"genesis"`. `verifyChain` recomputes every self. Born proofs assert the chain.

**Rollup.** Any FAIL → FAIL. Else any INCONCLUSIVE → INCONCLUSIVE. Else PASS. CLI: PASS exit 0, FAIL exit 1, frozen-token refuse exit 2.

---

# PART 31 — compileCard vs handleRun

MK-1 landed `core/compiler.ts`. Generated proofs use it. `handleRun` still inlines decode/validate/unbracketed/handles. They are equivalent for today's cards. The boundary exists so construction (a value) is not confused with execution (a journal). compile-smoke is the pin: golden compiles, `print` refuses UNKNOWN-NODE, nothing runs.

`toRunContext(program, boundCaps)` is the lift. Generated proofs bind Shell|Fs|Http|Llm so a tier-2 born kernel can be proven with MockLlm in driver.ts without CliLive growing an Llm Layer.

Handlers can call `compileCard` next. They do not have to for today's 15/15. Do not rewrite handleRun in a poster; rewrite it in a proof.

---

# PART 32 — EMIT SURFACE (MK-2, still true, re-measured)

`emitKernel(bp, {targetRoot})`:

1. `validateBlueprint` — AUDIT 2+3. On fail return `{ok:false, error, missing}` and write nothing.
2. mkdir `kernels/<name>/fixtures`.
3. Write `workflow.json` (WorkflowDoc, meta.tier from blueprint, bracket copied, kernelKind/caps/driver on meta).
4. Write `SKILL.md` from skill + fixture table + graph.
5. Write `schema.ts` — Schema literals for name, tier, used kinds, caps, node ids.
6. Write `driver.ts` — Mock Llm Layer iff Llm∈caps; else caps + DRIVER_NAME.
7. Write `proof.ts` — CASES from fixtureMap, `expect: string` (not `as const`, which made `c.expect === "FAIL"` a TS2367).
8. Write `fixtures/<key>.vars.json`.
9. Optionally `activities.ts`.
10. Return `{ok:true, workflow}` and CLI prints `JSON.stringify(workflow)` to stdout only.

CLI entry accepts `{blueprint}` or `{expectedCount, kernels:[roster]}`. Roster identity (kind/tier/caps/driver/name/description/skill) merges onto the inner blueprint. That is how scope-check.spec.json and event-bus.spec.json birthed today's directories.

---

# PART 33 — NODE FAMILIES (registry, this tree)

Deterministic: event-filter, capture-engine, machine, gate, oracle-gate, circuit-breaker, state-machine, journal-sink, triplet-writer, sqlite-sink, replay-source, pipeline, parallel, retry-chain, fallback-chain, pause, cron-trigger, event-reactivate.

Decision: ratio-classifier, synapse, intent-classifier, escalation-memory, evidence-gate, layer-loader, math-eval, oracle-discharge, claim-gate, config-lock, workflow-machine, mpse-discharge.

Evidence: evidence-machine, audit-registry.

Execution: shell-exec (Shell), python-exec, http-request (Http), file-io (Fs).

Generation: prompt, subagent-dispatch (tier 2 + bracket.contract required).

A born kernel may only name kinds in ALL_KINDS. emit refuses BLUEPRINT_NODE_KIND_UNKNOWN otherwise. Adding a kind: implement invoke, `replaceStubSync` from `nodes/index.ts`, append ALL_KINDS first, ≥2 adversarial tests, never a handler-side kind map.

---

# PART 34 — CAPS AND LAYERS

```
Shell Fs Http Llm ToolClient Subagent
```

Tags in `core/caps.ts`. `requireCaps` inside invoke is the node-local fuse. Executor preflight is the machine-local fuse. CliLive (`drivers/cli-live.ts`) binds Shell/Fs/Http/Journal/HashCap. It does not bind Llm. That is why needs-llm.json is EXIT 2 and not a hung generate.

python-exec exists as a kind. It is a fuse-shaped hole, not a second kernel. Do not prove JESL with Python smoke. The testing pipeline kernel, when born, must be a JESL card whose proof is a table, not a pytest.

---

# PART 35 — JOURNAL AS THE ONLY PROOF

A PASS without a chain is a poster. `verifyChain` is the inspector. Born proofs record `fixture.golden.chain verified true`. Builder proof records `journal chain verifies true` on the recursive cast of the emitted proof-kernel.

Hash: FNV-ish `simpleHash` over canonicalSerialize (sorted keys, skip `self` and `ts`). Two runs at different wall times can verify the same content chain. Do not hash `ts`. Do not mutate `self`.

Evidence triplet `{pattern, state, anchor}` is the row's semantic. `executor.invoke` as a child's pattern is the silent-PASS lie FIX-1 exists to kill. The 32-row table includes `child evidence real` with five real patterns.

---

# PART 36 — EFFECT ISA (minimum to implement a kind)

`Effect<A,E,R>` is a value. `yield*` in `Effect.gen`. TaggedError for E. Context.Tag for R. Layer.succeed / Layer.effect to bind. Clock, not Date.now. Effect.exit around siblings. `Effect.runPromise` only at CLI/proof/prove-plant edges.

```
invoke: (input, ctx) => Effect.gen(function* () {
  const t0 = yield* Clock.currentTimeMillis
  if (docWrong) return yield* Effect.fail(new JeslChannelUnset({ ... }))
  return { verdict: "PASS", outputs, evidence, timing: { startMs: t0, endMs: yield* Clock.currentTimeMillis } }
})
```

Fail with TaggedError when the *document* is wrong. `verdict: FAIL` when an *assert* is wrong. Never mint a ninth `[JESL …]` token.

Pin: effect@3.22.1. Not v4 RC. Schema.TaggedError, Schema.decodeUnknown, Context.Tag, Layer — verified against that version.

---

# PART 37 — FILE MAP (this tree, after MK-3)

```
jesl/
  core/
    schema.ts compiler.ts executor.ts journal.ts
    registry.ts errors.ts caps.ts graph.ts channels.ts bus.ts evidence.ts
  nodes/          kind impls + index.ts wiring (FIX-1 import)
  drivers/cli-live.ts
  cli/main.ts handlers.ts args.ts
  kernels/kernel-builder/
    emit.ts proof.ts workflow.json compile-smoke.ts prove-plant.ts CONTEXT.md SKILL.md
    fixtures/{golden-blueprint,scope-check.spec,event-bus.spec,negatives}
  kernels/scope-check/   BORN  {workflow,schema,driver,proof,SKILL,fixtures}
  kernels/event-bus/     BORN  {workflow,schema,driver,proof,SKILL,fixtures}
  algorithms/{guard,oracle,...}.json
  fixtures/bad-{unknown-kind,cycle,...}.json
  tests/                 vitest; do not cite as the plant proof
public/jesl/live.json    jesl-live-v1 15/15
public/jesl/BIBLE.md     this file
```

Purity: `core/` and `nodes/` stay free of `node:fs` except historical sins — do not add more. emit/cli/drivers/prove-plant are the door.

---

# PART 38 — LAWS (binding, restated)

**E1** Construction ≠ execution. `compileCard` returns a value.
**E2** A / E / R. Success in NodeResult. Expected fail in TaggedError. Caps in R.
**E3** Layers bind the world. core/ does not `fetch`.
**E4** Schema is the first gate.
**E5** Journal is the proof.
**E6** Sibling isolation. Effect.exit per node.
**E7** Think cannot do. Scanners flag; kernels invoke.
**E8** Frozen eight. No ninth token.
**E9** Interrupt/Scope at the run edge (shell-exec SIGKILL on timeout).
**E10** One runPromise edge per process (CLI, proof.ts, prove-plant).

**L1** Re-validate every crossing (parent validateDoc, child decodeDoc).
**L2** Compiler verifies its own output (workflow-machine on stdout).
**L3** Completion is granted (assert-sub + proof.ts + tsc-gate), never claimed by emit itself.
**L4** Failure-first. The refusal catalog IS the architecture.
**FIX-1** Child handles from the global registry.
**MK-3** tsc and generated proof are nodes, not a human checklist.

---

# PART 39 — CORRECT / WRONG (updated)

| Wrong | Correct |
|---|---|
| Author product logic in Effect.gen | Author workflow.json; implement kinds in Effect |
| Python smoke | jesl run + generated proof.ts + prove-plant.ts |
| Date.now in nodes | Clock.currentTimeMillis |
| Promise.all ready nodes | Effect.forEach + Effect.exit |
| Infer Llm from "contains prompt" | caps explicit + DRIVER_MISSING_WHEN_LLM |
| Parent handle table for child | getRegisteredImplSync per child type |
| Mutate card JSON every bash | vars seed or live channel |
| Lexicon calls Shell | FLAG only |
| README "473 pass" | live.json + proof table |
| Six-node card called eight | the eight-node card that ran |
| tsc as a human gate | tsc-gate node |
| Ninth token | plain BLUEPRINT_* code |
| Hand-edit live.json | prove-plant.ts |

---

# PART 40 — SESSION RECEIPT (copy, this run)

```
date: 2026-09-09T00:57:14.358Z
tree: /workspace/jesl
bun: 1.4.2
effect: 3.22
compile-smoke: EXIT 0  210ms
builder-proof: 32/32 EXIT 0  222ms
  master.nodeCount 8 · tsc-gate present · prove present
  refusal.tier2-gen-no-bracket BLUEPRINT_BRACKET_MISSING
guard: PASS 266ms
oracle: PASS 225ms
UNKNOWN-NODE / CYCLE / CAP-UNBOUND: EXIT 2
emit scope-check / event-bus: EXIT 0
cast + proof both born kernels: PASS 4/4
master card: PASS 7313ms
  seed → emit → tsc-gate → validate → prove → assert-sub → receipt → sink
  receipt pattern master-kernel.built
  assert-sub:2
live.json: 15/15
tsc --noEmit: EXIT 0 6692ms
vitest: 484 passed / 3 failed (not the plant proof)
```

Reproduce with:

```
export PATH="$HOME/.bun/bin:$PATH"
cd /workspace/jesl
bun run kernels/kernel-builder/prove-plant.ts
```

If that command is not 15/15, this bible is a museum label. Fix the plant.

---

**CANON LINE:** JESL is a typed aqueduct. Cards are packets. Kernels are Effect engines. The Master Kernel is an eight-node JESL card that prints packets the same engine already runs, typechecks them, casts them, and proves them before it stamps `master-kernel.built`. Lexicons and machines fill packets. The journal is the only proof. This file is true insofar as Part 1 still executes.

**— END OF THE JESL AUTHORITATIVE RUNTIME BIBLE —**

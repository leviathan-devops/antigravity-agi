# AETHER / JESL — Dense Architecture

**Duty:** How the plant is layered, how packets move, what may not merge.  
**Pin:** Effect 3.22 · one Effect runtime · construction ≠ execution · FIX-1 registry.

Operators drive. This document is the board stackup.

---

## 1. Two packet languages (do not fuse)

| Packet | File shape | Interpreter |
|---|---|---|
| Workflow card | `{ $schema, meta, nodes, edges, vars }` | `jesl run` → `decodeDoc` → `compileCard` → `runProgram` |
| KERNEL-SPEC | `{ expectedCount, kernels:[{ identity, blueprint }] }` | `emit.ts` → writes a workflow card + pinouts |
| Wave-spec roster | `{ expectedCount, agents:[…] }` | wave-manager — **not** this kernel |

`$schema` for the object kernel is exactly `trident-workflow-v1`.

```ts
{
  $schema: "trident-workflow-v1",
  meta: { name: string, tier: 1 | 2, description?: string, kernelKind?: string, caps?: string[], driver?: string },
  nodes: NonEmptyArray<{ id, type, config?, bracket?: { contract, repair?: { target, max: 2 }, confidenceFloor? } }>,
  edges: Array<{ from, to, via }>,
  vars?: Record<string, string>
}
```

`vars` at the Schema boundary are `Record<string,string>`. Overlay at `compileCard({ vars })` may be unknown; the **mask** stays strings.

---

## 2. Layer cake (LASME must stay discrete)

```
┌─────────────────────────────────────────────────────────────┐
│  Aether / Paragon / host agents                             │
│  talk by emitting JSON that already passes the compiler     │
└────────────────────────────┬────────────────────────────────┘
                             │ typed JSON (never raw electricity)
┌────────────────────────────▼────────────────────────────────┐
│  Lexicon          high-pass / decoder     FLAGS ONLY        │
│  Actor            live fiber / Scope      holds a cursor    │
│  State Machine    PAL                     PERMITS           │
│  Engine           JESL kernel             runProgram        │
└────────────────────────────┬────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────┐
│  compileCard  →  CompiledProgram VALUE   (nothing runs)     │
│  toRunContext →  RunContext              (still nothing)    │
│  runProgram   →  FiberRuntime CPU        (journal + verdict)│
└─────────────────────────────────────────────────────────────┘
```

| layer | EE analogue | legal job | illegal job |
|---|---|---|---|
| Lexicon | high-pass / decoder | emit flags | execute cards |
| Actor | live fiber, Scope | hold a cursor on the journal | own scheduling |
| State Machine | PAL | permits / transitions | call Llm |
| Engine | SoC (JESL kernel) | `runProgram` | a second interpreter |

Merging those four into one kernel is tying Vcc to GND.

---

## 3. Compiler pipeline (MK-1)

`jesl/core/compiler.ts` — `compileCard`.

```
raw JSON
  → JSON.parse                         syntax
  → Schema.decodeUnknown(WorkflowDoc)  types
  → validateDoc                        ERC / DRC (unique ids, known kinds, acyclic, caps)
  → checkUnbracketed                   generation fuse at tier 2
  → buildHandles (getRegisteredImplSync)  symbol resolve  ← FIX-1
  → CompiledProgram VALUE              object file
```

`CompiledProgram`:

```
doc, handles, capsRequirements, r, budget, runId, vars
```

**NOTHING RUNS.** `toRunContext(program, boundCaps)` still does not execute.

IR (`@jesl/sdk/compile`, browser `src/lib/jesl/compile.ts`) is a **listing** of the same pipeline so a human can see place-and-route. Opcodes:

`Decode Validate BindHandle RequireCap WriteVar Schedule Invoke WriteNet Journal BracketCheck Halt`

`emitEffectSource` prints TypeScript that **imports** `compileCard` + `runProgram`. It is not a trampoline.

```mermaid
flowchart LR
  JSON[Card JSON] --> Decode
  Decode --> Validate
  Validate -->|refusal| HaltR[Halt refusal + token]
  Validate --> Bind[BindHandle registry]
  Bind --> Caps[RequireCap]
  Caps --> Vars[WriteVar]
  Vars --> Sched[Schedule ready-set]
  Sched --> HaltP[Halt pass listing]
  HaltP -.->|load| Run[runProgram]
```

---

## 4. Executor (the CPU)

`jesl/core/executor.ts` — `runProgram(doc, ctx)`.

Ready-set scheduler is **KCL**:

1. Pre-write `ctx.vars` and `doc.vars` onto the channel map (`written` + `channelData`).
2. Loop: collect nodes whose inbound vias ⊆ written and not completed.
3. Fire up to `maxNodesFiring` (default 15) as a batch via `Effect.forEach` concurrency.
4. Write outbound `outputs[via] ?? outputs.default ?? {ok:1}` **even on FAIL** so fixture `at` can observe the failing node.
5. Journal invoke row then verdict row. `self = hash(canonical + prev)`. Genesis is `"genesis"`.
6. Repeat until all completed, deadline, or stuck (CHANNEL-UNSET / missed cycle).

Autoresearch batch 1 (`desk-context`, `desk-evidence`, `desk-architecture`) is a current split. Timestamps may overlap. That is the concurrency proof.

---

## 5. Registry (FIX-1)

`jesl/core/registry.ts` `ALL_KINDS` is append-only.

`nodes/index.ts` import **triggers** `replaceStubSync` for every real impl. After that, `getRegisteredImplSync(kind)` is the only legal handle source.

The mock-split defect: a CLI-local kind map that PASS-stubs kinds which have real impls. Named. Forbidden. Master Kernel `validate` is a `workflow-machine` whose child evidence must be **real registry patterns** (`gate.assert`, `math-eval`, `journal-sink`, …) — never `executor.invoke`.

---

## 6. Master Kernel (MK-3 fab)

The wave manager compiled a spec-Agent into a PROMPT. The Master Kernel compiles a Kernel-Spec into a KERNEL. Same shape: validated input → compiled artifact → addressed → gated → observed → completed → harvested.

Four audits:

| Audit | What |
|---|---|
| 1 | card gauntlet (count, slug, kind enum, tier, caps subset, PLACEHOLDER_RE, description floor) |
| 2 | cross-constraints (kind ↔ tier ↔ caps ↔ driver) |
| 3 | blueprint grammar (`BLUEPRINT_*`, `DRIVER_*`, `KIND_TIER_MISMATCH`) |
| 4 | machine-doc equivalence on the born die: 4a tsc, 4b in-process cast with registry handles, 4c generated proof |

`emit.ts` stdout is **only** the WorkflowDoc (recursion fuel). Pinouts include extra packaged-die files: `circuit.json`, `effect-program.ts`, `aether-machine.ts`.

```mermaid
flowchart TB
  SPEC[KERNEL-SPEC] --> SEED[seed gate]
  SEED --> EMIT[emit shell-exec]
  EMIT -->|stdout| TSC[tsc-gate]
  EMIT -->|stdout| VAL[validate workflow-machine]
  TSC -->|tscOk| VAL
  VAL -->|verdict| PROVE[prove shell-exec]
  VAL -->|verdict| AS[assert-sub]
  PROVE -->|exitCode| AS
  AS --> REC[receipt triplet]
  REC --> SINK[journal-sink]
```

Hostile emit: admission, not cleanup. Zero files on fail.

---

## 7. SDK vs compiler vs runtime vs bench

| Module | Runs? | Honesty |
|---|---|---|
| `@jesl/sdk` | No | builders + diagnose + IR listing |
| `core/compiler.compileCard` | No | typed object file |
| `core/executor.runProgram` | Yes | FiberRuntime |
| `src/lib/jesl/simulate` | Yes, **mock** | browser CPU. Does not claim FiberRuntime. Mock nodes + FINDING synthesizer |
| `src/lib/research.ts` | Live optional | `createServerFn`, grok-4.5, user-initiated, capped. Degrades to mock Layer if unpowered |

Do not pretend the bench simulator is the bun kernel. The Forge tab prints **measured** bun proofs (`live.json`).

---

## 8. Browser workbench architecture

```
src/routes/index.tsx          → Workbench
src/components/bench/workbench.tsx
src/lib/jesl/{kinds,compile,lsp,circuit,sdk,simulate,samples}
src/lib/research.ts           → createServerFn (server-only XAI_API_KEY)
src/lib/live.ts               → /jesl/live.json
src/lib/og/site.json          → AETHER BENCH custom card
public/jesl/bibles/           → six language bibles
public/jesl/docs/             → this pack
public/jesl/born/autoresearch → pinout copies
```

Auth/DB: **off**. No accounts, no `@/lib/db` in the bench path.

Tokens (CSS `@theme`): plant olive-black `#0c0d0b`, IBM Plex, pass/fail/fuse. No ad-hoc hex in JSX.

---

## 9. Kind catalog (architecture view)

Families: `deterministic | decision | evidence | execution | generation | orchestration`.

Generation kinds: `prompt`, `shadow-agent`, `subagent-dispatch`, `generation`. Tier-2 requires `bracket.contract`. Repair max is the literal `2`.

Execution kinds carry rails (`Shell`, `Fs`, `Http`). Generation carries `Llm`.

Every legal circuit ends at `journal-sink` (PAD-GND). `triplet-writer` is a test point, not a source.

See `jesl/bibles/01_JESL_LANGUAGE.md` for the full datasheet per kind (absolute max, pins, illegal application).

---

## 10. File map (engine)

```
jesl/
  core/          schema compiler executor registry errors journal caps channels graph bus evidence
  nodes/         40 modules; index.ts wires FIX-1
  sdk/           card spec compile lsp circuit kinds
  cli/           jesl binary
  scanners/      lsp audit pba pta trace
  kernels/
    kernel-builder/   emit.ts proof.ts workflow.json fixtures/*.spec.json
    autoresearch/     BORN die
    scope-check/      prior born product (math-eval)
    event-bus/        prior born product
    …                 idea-to-bible, spec-to-kernels, ship, verify, …
  tests/         @effect/vitest  (sdk.test.ts is the SDK contract)
  bibles/        generated ≥1000-line docs
```

---

## 11. Data flow — Autoresearch (born)

```mermaid
flowchart TB
  Q[vars.question] --> SEED[seed GATE-SOT23]
  SEED --> C[desk-context R-0805]
  SEED --> E[desk-evidence R-0805]
  SEED --> A[desk-architecture R-0805]
  C -->|via context| SYN[synthesis IC-GEN-QFN]
  E -->|via evidence| SYN
  A -->|via architecture| SYN
  LLM[Llm rail callModel] --> SYN
  SYN -->|via output| V[verify GATE-SOT23]
  V -->|via gate| P[prove TP-PROBE]
  P -->|via data| GND[sink PAD-GND]
```

FINDING grammar (machine-checkable):

```
{ answer: string minLength 1, not containing [FILL]
  xrefs: string[] each containing ":"
  open: string[] }
```

---

## 12. What architecture forbids

1. A second trampoline around Effect.
2. Forking `$schema`.
3. Forking the registry on any path.
4. Treating FAIL as a refusal or a refusal as a FAIL.
5. Live LLM inside proofs.
6. Merging LASME layers.
7. `python-exec` as GREEN.
8. Dynamic mutation of source JSON mid-flight.
9. A 9th frozen token.
10. Shipping a bench that claims FiberRuntime while running `simulate()`.

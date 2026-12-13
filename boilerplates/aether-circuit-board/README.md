# Aether-Circuit-Board-Edition v1.0

This is the forkable baseline for an **Aether Circuit Board**: a JESL board card (the netlist) that runs on the JESL Effect-TS runtime. The runtime here is the runtime itself, with its component library, EDA toolchain, design checks and one board that is proven to run. A project forks this tree, draws its board, and hands it to the factory. The factory builds the missing parts. It does not invent the architecture.

Authoritative knowledge: `~/.antigravity-agi/data/knowledge-graphs/AetherCircuit/` (optional Brain-2 Ars Umbris graph). Every part, pin, law, token and design rule there is anchored to a file and line in this tree.
Master blueprint: `boilerplates/aether-circuit-board/docs/`.

## The laws (verbatim)

Source: `jesl/bibles/04_AETHER_CIRCUIT.md:7-22`.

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

The identity map (`04_AETHER_CIRCUIT.md:27-40`) is: agents = components · JESL = traces · tokenflow = current · caps = rails · journal = oscilloscope trace and ground · schema = pinout · compiler = DRC and place-and-route · Master Kernel = fab · LSP = in-circuit tester · SDK = component library · `proof.ts` = flying probe.

**Authority order.** Code outranks the generator's input facts (`jesl/bibles/_generate.py`), which outrank generated prose. `bibles/01-06` are generated: they contain zero `file:line` anchors and about 700 repeated lines each, and they disagree with the code in places, which the knowledge graph records. Read them for orientation and cite the code.

## Architecture

```
 YOUR PROJECT                      THIS TREE
 ┌────────────────┐   draw     ┌─────────────────────────────────────┐
 │ blueprint      ├──────────► │ board/<name>.json  (the netlist)    │
 │ + KG queries   │            │   nodes = parts from nodes/ (38)    │
 └────────────────┘            │   workflow-machine = IC-NEST socket │
                               │   holding a born kernel  kernels/*  │
                               └──────────────┬──────────────────────┘
                                              │ DRC
                          ┌───────────────────▼──────────────────────┐
                          │ core/compiler.ts compileCard  (admission)│
                          │ sdk/lsp.ts       diagnose     (DRC)      │
                          │ sdk/circuit.ts   netlist().erc (ERC)     │
                          └───────────────────┬──────────────────────┘
                                              │ run
                          ┌───────────────────▼──────────────────────┐
                          │ core/executor.ts runProgram              │
                          │   ready-set clock · caps rails · channels│
                          │ core/journal.ts  hash chain = ground     │
                          └───────────────────┬──────────────────────┘
                                              │ proof
                          ┌───────────────────▼──────────────────────┐
                          │ jesl/checks/bringup.ts → BRINGUP_RESULTS │
                          │ golden PASS · 4 negative controls FAIL   │
                          └──────────────────────────────────────────┘
```

## What is in the tree

| Path | What it is |
|---|---|
| `jesl/core/` | The runtime: schema, registry, compiler, executor, journal, caps, channels, errors (the 8 frozen tokens) |
| `jesl/nodes/` | The parts library: 38 kinds, each a `NodeImpl` with `kind`, `family`, `requiredCaps` and `invoke` |
| `jesl/mpse/` | The MPSE oracle: expression parser, rule cards, append-only oracle registry, discharge, calibrate |
| `jesl/sdk/` | The EDA toolchain: `circuit.ts` (footprints, netlist, ERC), `lsp.ts` (diagnose, complete, hover), `compile.ts` (IR, batch schedule, emitter), `spec.ts` (KERNEL-SPEC builder), `kinds.ts`, `card.ts` |
| `jesl/kernels/` | 14 born kernels, each with `workflow.json`, fixtures, `SKILL.md` and usually `proof.ts`. `kernel-builder` is the Master Kernel fab |
| `jesl/cli/` | `jesl run \| validate \| replay \| diagnose \| help` |
| `jesl/bibles/` | Generated orientation bibles 01-06, including `04_AETHER_CIRCUIT.md` and `05_MASTER_KERNEL_AND_FAB.md` |
| `jesl/checks/bringup.ts` | The reference-board bring-up: DRC, run, journal verification, negative controls |
| `board/reference-board.json` | AETHER-CB-REF sheet 1 datapath as a real netlist (written by the bring-up) |
| `checks/BRINGUP_RESULTS.json` | The captured proof from the last bring-up run |
| `docs/ARCHITECTURE.md` | Plant architecture (277 lines) |

## Why each part is wired the way it is

| Law | Mechanism | Reason |
|---|---|---|
| Readiness is the only firing rule | `executor.ts:143-156`: a node fires when every inbound `via` is in `written` | Dataflow over named channels. There is no control flow and no early firing |
| The journal is ground | `executor.ts:107-138`: `self = hash(canonical ‖ NUL ‖ prev)`; `journal.ts` `verifyChain` | A tampered row breaks the chain (bring-up negative 3) |
| Caps are rails | `executor.ts:161-176`: every `requiredCaps` entry must be bound, or the run refuses with `[JESL CAP-UNBOUND]` | Parts cannot draw power the board did not provide (bring-up negative 2) |
| One flat net namespace | `executor.ts:213-221`: channel writes are keyed only by `via` | Two drivers on one net: the last writer wins (erratum E5). Give every net a unique name |
| The socket nests a whole card | `nodes/workflow-machine.ts:8,31-35,88-99`: `MAX_DEPTH = 3`; child inherits the parent's caps | A kernel is a chip on the board; the card is its mask (law 11) |
| The MPSE gate is strict | `mpse/oracle.ts` `dischargeInternal`: integers equal, floats need an explicit epsilon, NaN and Inf are CONTRADICTED | Zero false positives |
| Admission happens before anything runs | `core/compiler.ts:88-117`: decode → validate → bracket → handles | Law 2. A board with an unknown part never runs |

## Errata (read before designing)

These are measured in this tree; the knowledge graph carries each one with its classification and evidence. Treat each as a design rule until the factory fixes it.

| Id | Behavior | Anchor | Design rule |
|---|---|---|---|
| E1 | An output key a node did not emit reads `{ok:1}` on the net | `core/executor.ts:215` | Never route a net from a key the driver may not emit. A FAIL node still writes `{ok:1}` downstream |
| E2 | A gate with no asserts PASSes (a seed gate, by design) | `nodes/gate.ts:58` | A check gate needs at least one assert |
| E3 | Deadline and stall end the run with no run verdict | `core/executor.ts:145,156,232` | Read every result. A missing node result means not fired, not PASS |
| E4 | The bus carries a 4-state verdict; the MPSE 5-state result folds at the gate | `core/executor.ts:6`, `nodes/oracle-gate.ts` | Assert on `report.contradict` explicitly |
| E5 | Flat net namespace, last writer wins, no multi-driver check | `core/executor.ts:215`, `core/schema.ts:39` | Unique `via` per net |
| E6 | `journal-sink` records PASS for any input | `nodes/journal-sink.ts` | The board verdict is never the sink's verdict |
| E7 | IC-NEST input is fixed to `cfg.vars` or net `vars`; `workflowKey` exists, `varsKey` does not | `nodes/workflow-machine.ts:31-35` | Feed a nested kernel through `cfg.vars`; order it with an edge |
| E8 | A node with no handle gets a synthetic PASS | `core/executor.ts:190-191` | Compile with `compileCard` (refuses unknown kinds) and never hand-build handles |
| E9 | `math-eval` without a bound `MathExprService` returns `42` for unhandled top-level tags and adds only literal operands | `nodes/math-eval.ts:131-205` | Use only tags the fallback handles, or bind the service |
| E10 | `sdk/kinds` has no caps entry for `mpse-discharge`, but the impl requires `mpse:calibrate`; the CLI binds Shell, Fs and Http only | `nodes/mpse-discharge.ts:73`, `cli/handlers.ts:95-99`, `sdk/kinds.ts:18` | DRC passes and `jesl run` refuses. Run MPSE boards programmatically with the rail bound (see `bringup.ts`) |

## Plug-in guide

1. **Fork.** Copy this directory and run `cd jesl && bun install`.
2. **Query, don't guess.** Every part you place must exist in the `AetherCircuit` graph or `jesl/core/registry.ts` `ALL_KINDS`. A part that doesn't exist is drawn as BLUEPRINTED and gets a factory work order. It never goes in the netlist.
3. **Pick the kernels.** Choose a born kernel from `jesl/kernels/` for each socket. Run its proof first (`bun run jesl/kernels/<name>/proof.ts`) so you know it works alone.
4. **Draw the netlist.** Write `board/<name>.json` with `$schema: "trident-workflow-v1"`. Put kernels in `workflow-machine` sockets (`config.workflow` holds the kernel card object), and gates between them. Follow the errata rules: unique nets (E5), feed kernels through `cfg.vars` (E7), and give check gates asserts (E2).
5. **Run the design checks.** `compileCard` must succeed, `diagnose` must report 0 errors, and `netlist().erc` must show no open pins and no cycles. Copy `jesl/checks/bringup.ts` and point it at your board.
6. **Bring it up.** Run the golden input and at least one input that must FAIL. The board only counts as working if the FAIL case fails. Commit the captured results.
7. **Hand off.** The factory receives the blueprint, this board and the graph, plus one work order per BLUEPRINTED part.

Commands:
```
cd jesl && bun install
bunx vitest run                      # runtime battery (493 tests)
cd .. && bun run jesl/checks/bringup.ts   # reference board: DRC + run + controls
cd jesl && bun run cli/main.ts diagnose ../board/reference-board.json
```

## Proof (this tree, 2026-11-04)

| Check | Command | Result |
|---|---|---|
| Runtime battery | `cd jesl && bunx vitest run` | 47 files, 493 tests, 0 failed |
| Reference board | `bun run jesl/checks/bringup.ts` | `BRINGUP PASS 13/13` |

Bring-up breakdown: `compileCard` Right · `diagnose` 0 errors · ERC open pins `[]`, cycles `[]` · golden run: every verdict PASS in 5 batches `[[XK1],[U7],[XK2],[U8],[U9]]`, chain verifies · negative controls: out-of-scope K1 fails at XK1, U7 and U8 · without the `mpse:calibrate` rail the run refuses `[JESL CAP-UNBOUND]` · a tampered journal row fails `verifyChain`.

## Provenance

**Lineage scan.** 28 JESL runtime trees were found on the host. They fall into three lines:
- the W3-era archive (37 kinds);
- `JESL-Kernel-Edition-v1.0` (38 kinds, kernel packaging: factory CLI, casts, V-fixtures);
- `Bibles/JESL/Grok_Build/AETHER_JESL_SOURCE/jesl` (38 kinds, the Aether circuit machinery: `sdk/`, `bibles/01-06`, `kernels/event-bus`, `kernels/autoresearch/circuit.json`).

**Winner: the Grok AETHER_JESL tree.** It is the only line carrying the circuit toolchain. 11 of 12 core files are byte-identical to Kernel-Edition. `hydra-intelligence-kernel` (47 kinds) is a different product and was excluded.

**Copy.** `rsync` of the winner, excluding `.trident` (the winner's own run records), then `bun install`. `diff -rq` against the winner was empty before the deltas.

**Deltas** (every change against the winner):

| Id | File | Change | Why |
|---|---|---|---|
| D-1 | `jesl/nodes/prompt.ts:209` | LLM PASS outputs regain `confidence: effConf, model`; the winner's `result` and `synth` aliases are kept | The winner dropped them, failing 2 of its own tests (`tests/prompt.test.ts`). Kernel-Edition carries them |
| D-2 | `jesl/nodes/gate.ts:55,69` | Kernel-Edition's two Law-5 comment lines restored | Law text the winner had dropped. Code unchanged |
| D-3 | `jesl/checks/bringup.ts`, `board/`, `checks/` | New files | The reference board and its proof |

**Left out.**
- Kernel-Edition's factory CLI, casts and V-fixtures: kernel packaging, which is the factory's job.
- `.trident` run records.
- `dist/`.
- No runtime defect was fixed here. E1-E10 are documented, and fixing them is factory work.

## Audit

`diff -rq -x .trident -x node_modules <winner> jesl/` shows exactly D-1, D-2 and `checks/`. The test scratch dir `tests/.tmp-lsp-gate` is removed after each test run.

SHA-256 at ship:

| File | sha256 |
|---|---|
| `jesl/nodes/prompt.ts` | `b1bcd05c7d30c1f444ea8fd7661bfe3f61b7e1091090a5b43fd966acf28e622e` (winner `09c4836e…`) |
| `jesl/nodes/gate.ts` | `f003b0b975ad68faebd52764e64c0ddb8f788dc5624bc577121234ea45295742` (winner `723af8fa…`) |
| `jesl/core/executor.ts` | `2cc3ab1cbc175c4203e147c93ef77f4a37e00f56220d2803f1253cbac7c8a9b5` |
| `jesl/sdk/circuit.ts` | `6cc71e43f51f5501fd40151257cd5c0e090e329025b89d64b15621f1c0527912` |
| `jesl/sdk/lsp.ts` | `4bed8a7057d29034cb16a12914b9f142e336c2e8f3951b9b55d3daf8bc396b22` |
| `jesl/sdk/compile.ts` | `e3aec6c2ff132e1e3a4414a705e3331c613dbe75e602a6bb24410764606d869f` |
| `jesl/checks/bringup.ts` | `39c14104610b87367eae1704f0ff8ce27fcacb04f822bfa5c2a1d84681de2096` |
| `board/reference-board.json` | `80a6a11a2b193af3da8ca0ea0ff5eb12d5bc1dfd2feb69090531ce994760b675` |
| `docs/ARCHITECTURE.md` | `d5b59828bceeb5788e1e35c8b13afc18d87cc3b773b2844f793160c03620edee` |

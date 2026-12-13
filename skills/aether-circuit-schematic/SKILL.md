---
name: aether-circuit-schematic
description: "Design, draw, verify and audit Aether Circuit Boards (JESL board netlists) and each component's own inner circuit (JESL, MPSE, Bend, GM card, ASS, Aether Machine) as real EE schematics, using only parts from the AetherCircuit knowledge graph. Use when asked to \"mint an aether circuit schematic\", \"design the aether board for X\", \"draw sheet N\", \"aether circuit\", \"micro circuit for MPSE/JESL/Bend\", \"ERC this board\", or to turn a project blueprint into a board for the factory. Do NOT use for generic hardware questions or for building the JESL runtime itself (factory work)."
---

# Aether Circuit Schematic

## Important (read first)
- **The graph is the only source of parts.** Query `arsumbris` MCP with `graph="AetherCircuit"` (`au_search`, `au_read_card`, `au_neighbors`), or read `~/Workspace/KNOWLEDGE_GRAPHS/AetherCircuit/MAP.md`. A part, pin, law, token or design rule that is not in the graph does not exist. Draw it as BLUEPRINTED and write a factory work order for it; never put it in a netlist. If you need something the graph lacks, ask the operator. Never invent it.
- **Explain every hardware term in plain language the first time you use it, and give each document a glossary** (operator ruling 2026-11-04). The operator's hardware background is one year of college computer engineering. An undefined term (die, package, net, rail, fab, mask…) is a failed explanation.
- **The artifacts.** The factory handover is the blueprint, the board and the graph.
  - Master blueprint (what each component is and how to use it): `~/Workspace/JARVIS-FACTORY/specs/AETHER_CIRCUIT_BOARD_MASTER_BLUEPRINT_v1.md`. It is 847 lines, titled "ENGINEERING DESIGN DOCUMENT v2.0"; SCHEMATIC 2–9 are the operator-approved component explanations. If `JARVIS-FACTORY/specs/aether-circuit-board/` holds a newer master blueprint, that one supersedes V1.
  - Technical spec (parts manual, laws, design rules, work orders; operator ruling: "a manual, not a blueprint"): `~/Workspace/JARVIS-FACTORY/specs/aether-circuit-board/AETHER_CIRCUIT_BOARD_TECHNICAL_SPEC_v1.md`, formerly `…MASTER_BLUEPRINT_v5.md`. Read §2 (the reference board that runs), §3–§7 (parts, laws, tokens, rules) and §11 (work orders) before designing.
  - Boilerplate to fork: `~/Workspace/Bibles/Aether_Knowledge/Boilerplate_Prototypes/Aether-Circuit-Board-Edition-v1.0/` is the original, and every graph anchor points here, so never move it. The operator-requested copy is `~/Workspace/agent_plugin_boilerplates/Aether-Circuit-Board-Edition-v1.0/` (bring-up verified 13/13 there). Each has a README with the laws, plug-in guide and errata.
  - Graph: `KNOWLEDGE_GRAPHS/AetherCircuit/`. 241 cards, every one anchored to a boilerplate file and line.
- **V1 explains; the code decides facts.** Keep V1's explanations and structure, but check every identifier and count against code. Known V1 mismatches:
  - kind names: `jesl/core/registry.ts:34-73`;
  - MPSE expression kinds: 28 at `jesl/mpse/parser.ts:36-42`, not the 24 trig/math names;
  - Bend laws: 7 at `Bend_Integration/LAWS.bend:19-62`, not 4;
  - journal row fields: `jesl/core/journal.ts:9-19`;
  - board schema: `trident-workflow-v1`, not `aether-board-v1`.
- **V3 and V4 are drawing references only.** The files are `JARVIS-FACTORY/specs/AETHER_CIRCUIT_BOARD_v3_REJECTED.md` and `…MASTER_BLUEPRINT_v4.md`; V4 still carries a DO-NOT-USE banner. The operator named their "sections two through six" as good diagrams of each component's inner structure, so follow that drawing style. Their pin numbers, part names and gate tables are invented.
- **Scope.** You design boards and write work orders. Building or fixing the runtime is factory work.
- **Status legend** (also the line style on every sheet): **B** built (solid) · **BP** blueprinted (blue dash) · **PR** proposed (orange dash) · **DR** design ruling (purple dash-dot).
- **Code beats generated prose.** Code > `jesl/bibles/_generate.py` facts > the generated bibles `bibles/01-06`. The bibles have zero file:line anchors and disagree with code in places (graph `drift-*` cards).

## The fractal architecture (operator ruling 2026-11-04)
The operator, verbatim:
- "each individual component itself is also its own circuit board specific to its architecture"
- "Everything is a fully self-contained ether circuit. On its own architectural substrate, and then the completed ether circuits themselves function as the nodes inside of the macro ether circuit board"
- "nothing overlaps"
- "We're not going to necessarily put MPSE cards directly inside of a JESL card. What we're going to do is we're going to build an MPSE ether circuit where the output data of the full MPSE circuit is moved from the MPSE node on the macro circuit into It's corresponding JESL node on the macro circuit."

The nesting, in hardware terms:

| Level | Real hardware | Aether board |
|---|---|---|
| Board | copper traces join the chips' pins | the macro board; JESL channels are the traces |
| Package | the black chip; pins around a hidden die | a socket node: `workflow-machine` (JESL), `mpse-discharge` (MPSE), U3 GM (BP), J2 Bend (BP), J4 ASS (PR), U23/J5 Aether Machine (BP) |
| Die | the actual circuit inside the chip | one component's complete inner circuit, built only from its own substrate's parts |
| Gate library | AND, OR, flip-flop… | JESL 38 kinds · MPSE 28 expression kinds · Bend model functions + 7 laws · GM 11 GSH constructs (`GSH_SPEC.md`) · ASS 12 compile rows (`ASS_V2_BLUEPRINT.md` §7.2) · Aether Machine layer bank + 17 firmware templates |
| Runtime rules | transistor physics | `runProgram` · MPSE parse/compileOracle/discharge/calibrate · `bend` + Lean · `gsh.js` + /goal · ASS compiler (PR) · `audit()` |

"Die" is the corpus's own word. `jesl/bibles/04_AETHER_CIRCUIT.md:35` reads "Master Kernel = fab (mask → wafer → packaged die)", and `:1554` defines `die` as the emitted kernel directory. A born JESL kernel is a die.

Rules that follow from the ruling:
1. **Substrate purity.** A die contains only its own substrate's parts. `mpse-discharge`, `oracle-gate` and `oracle-discharge` bind the MPSE runtime, so they are MPSE's package, not parts of a JESL die.
2. **Only data crosses a package boundary.** A report, a verdict or a card value can cross; a part never does. A die may output another substrate's program as data: ASS emits JESL cards, and MPSE `kernel-emit` emits JESL kernel prototypes.
3. **Build bottom-up.** Gates exist before dies, dies before packages, packages before the macro board. A die goes on a macro board only after its own bring-up passes, including a case that must FAIL.

A nine-zone die template (power, clock, control, datapath, gates, ground, fixture, program, ports) was proposed on 2026-11-04 and is not yet ruled. Confirm it with the operator before relying on it.

## Step 1: Orient
1. Query the parts: `arsumbris` MCP `au_search(graph="AetherCircuit", query="aether-part")` / `sources/registry.md` → 66 (38 kinds + 28 sheet-1 parts). Other types: `aether-law`, `aether-token`, `aether-erc-rule`, `aether-ee-operator`, `aether-ir-opcode`, `aether-pattern`, `aether-drift`, `aether-ruling`.
2. Read the technical spec §2 (the reference board that runs) and §7 (design rules E1–E10). Read V1 for what each component is.
3. If MCP returns 0 tools, the au-mcp kernel is down: `systemctl --user status au-mcp-aether-circuit au-engine-aether-circuit`.

## Step 2: Design the board (use case: "design the aether board for X")
1. Split the project blueprint into four parts:
   - **datapath:** born kernels (JESL dies) in `workflow-machine` sockets (IC-NEST packages), with gates between them;
   - **control:** GM card §0 halt pins, §1 phases, §6 routes (part U3, BP);
   - **invariants:** Bend laws (J2);
   - **acceptance:** §0 cmd/expect pins.
2. Pick kernels from `jesl/kernels/`. Run each kernel's `proof.ts` alone first. **Most born kernels do not compute:** bible-to-spec, verify, plan-weaver, ship and parts of spec-to-kernels are gates with no asserts, which always PASS. Before using a kernel as a board image, check that it has at least one part that computes, a gate that asserts, and an input that makes it FAIL. `scope-check` and `demo-guard` qualify.
3. Mark every part B, BP, PR or DR from its graph card. Every non-B part gets a work order in the format of technical spec §11: part, build, contract source, acceptance command, negative control.
4. For a component's own circuit ("micro circuit for MPSE"), draw it from that substrate's gate library only, with the package's pins as its boundary. Bring it up on its own runtime before placing its package on the macro board.

## Step 3: Write the netlist
`board/<name>.json`, `$schema: "trident-workflow-v1"`. Model it on `board/reference-board.json`. Apply the errata as design rules:
- **E5:** every net gets a unique `via`. The namespace is flat and the last writer wins.
- **E7:** feed a nested kernel through `config.vars`, and order it with an edge. There is no `varsKey` yet.
- **E2:** a check gate needs at least one assert. A zero-assert gate PASSes as a seed switch.
- **E1:** never route a net from a key the driver might not emit. A missing key reads `{ok:1}`.
- **E4:** the bus carries a 4-state verdict, so assert `report.contradict` explicitly on MPSE outputs.
- **E6:** the board verdict is never the journal-sink verdict.
- **E9:** `math-eval` without MathExprService only handles literal-operand top-level `add`; other tags return 42.
- **E10:** the CLI refuses `mpse-discharge` with `[JESL CAP-UNBOUND]`. Run MPSE boards programmatically with `mpse:calibrate` bound.

## Step 4: DRC and bring-up (a board is not done without this)
1. Copy `jesl/checks/bringup.ts`, point it at your board, and run `bun run jesl/checks/bringup.ts` from the boilerplate root.
2. It must show: `compileCard` Right · `diagnose` 0 errors · `netlist().erc` openPins `[]` and cycles `[]` · the golden run PASS · `verifyChain` true.
3. It must also show at least one input that **must FAIL** and does. A check that cannot fail is not a check.
4. Quick DRC: `cd jesl && bun run cli/main.ts diagnose ../board/<name>.json`.

## Step 5: Draw the sheet (real schematic, not boxes)
**Operator design bar:** numbered pins, named nets, rails at the top, ground (the journal) at the bottom, part values, junction dots, no-connect ×, one sheet per hierarchy level, a title block, and zone grid letters. Boxes with labels and no pins or nets are rejected.
1. **Rendered sheet:** start from `tools/schematic/render_sheet01.py` (schemdraw). Conventions: refdes above the symbol, value inside or below, inputs left, outputs right. These schemdraw traps were measured:
   - `elm.Vdd(lead=False)` renders correctly as is; adding `.up()` breaks it.
   - `elm.Ground()` default is correct; `.down()` rotates it.
   - Ic pin lists render bottom→top, so reverse them to read top→bottom.
   - Size `elm.Tag(width=…)` to the label.
   - Top-edge pins need `IcPin(pos=…)`, or draw the stubs by hand.
2. **ASCII sheet:** use a character canvas with box-drawing characters only, at most 76 columns. Check with `python3 tools/schematic/check_ascii_width.py <sheet.md>`, which must exit 0. It checks untagged fences only.
3. **Look at it:** open the PNG, then crop and read each full-resolution half. Fix every collision and overlap, then re-render.
4. **Show the operator:** `read` shows the image only to you. Put it on an isolated display (`computer` `shell_up`, then `shell_spawn` `display <png>`) and take a `screenshot`.

## Step 6: Save (editing law)
- Nothing under `Workspace/Bibles/` is version-controlled (`.gitignore:91`). Before editing a tree there, `git init` it and commit a baseline.
- Never overwrite a sheet or blueprint. Write a new rev; back up before any in-place change; replace only the named section.
- Re-check the line count and section list after every write.
- A sheet file carries: rendered PNG, ASCII circuits, parts list (ref, part, analog, status, source anchor), netlist table (net, driver, loads, status), no-connects, design-review findings with anchors, open items, SHAs, and a glossary of every hardware term it uses.
- Markdown tables: escape `<` and `>` outside code spans, and never use `<details>`. Raw tag-like text makes the file render as HTML.

## Use case: audit ("ERC this board")
Run Step 4 on the board, then check it against technical spec §7 and the E-rules in Step 3. Report every violation with its rule id and file:line, plus the command output.

## Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| `[JESL CAP-UNBOUND]` on `jesl run` with mpse-discharge | E10: the CLI binds Shell, Fs and Http only | Run programmatically with `mpse:calibrate` bound (as `bringup.ts` does) |
| Downstream part fires after a FAIL | E1 `{ok:1}` pull-up | Gate on the failing part's verdict explicitly |
| Two parts read the wrong value | E5: shared `via` | Rename the net |
| MCP shows 0 tools | au-mcp kernel not running | `systemctl --user restart au-mcp-aether-circuit` |
| A bible claim conflicts with code | Generated prose | Code wins; check the graph `drift-*` cards |
| `build_blueprint_v5.py` would recreate `…MASTER_BLUEPRINT_v5.md` | The script's `OUT` path and title still use the pre-rename name | Point `OUT` at `AETHER_CIRCUIT_BOARD_TECHNICAL_SPEC_v1.md` and fix the title line before regenerating |
| The markdown renders like HTML | A bare `<id>`-style placeholder or a `<details>` block | Escape `<` `>` outside code; use a heading plus a fenced block |

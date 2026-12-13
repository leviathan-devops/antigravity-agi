// AETHER-CB-REF bring-up check. Run from the boilerplate root:  bun run jesl/checks/bringup.ts
// Builds the reference board netlist (K1 → MPSE gate → K2 → board gate → journal) from two
// REAL born kernels, runs DRC (compileCard + sdk diagnose + sdk netlist ERC), runs the board
// through the real executor, verifies the journal chain, and runs negative controls.
// Exit 0 only if every expectation holds. Results → checks/BRINGUP_RESULTS.json
import * as Fs from "node:fs"
import * as Path from "node:path"
import { Effect } from "effect"
import { runProgram } from "../core/executor"
import { verifyChain } from "../core/journal"
import { compileCard, toRunContext } from "../core/compiler"
import { diagnose } from "../sdk/lsp"
import { netlist } from "../sdk/circuit"
import "../nodes/index"

const ROOT = Path.resolve(Path.dirname(process.argv[1] ?? "."), "../..")
const kernel = (name: string) =>
  JSON.parse(Fs.readFileSync(Path.join(ROOT, "jesl/kernels", name, "workflow.json"), "utf-8"))

/** The reference board. K1 = scope-check (D4 scope guard), K2 = event-bus (LASME backplane). */
export function buildBoard(k1Override?: (k: any) => any): any {
  const k1 = k1Override ? k1Override(kernel("scope-check")) : kernel("scope-check")
  const k2 = kernel("event-bus")
  return {
    $schema: "trident-workflow-v1",
    meta: { name: "aether-cb-ref", tier: 1, description: "AETHER-CB-REF sheet 1 datapath: K1 → MPSE gate → K2 → board gate → journal" },
    vars: {},
    nodes: [
      { id: "XK1", type: "workflow-machine", config: { workflow: k1 } },
      { id: "U7", type: "mpse-discharge", config: { cards: [{ id: "OR-K1", expected: "PASS" }] } },
      { id: "XK2", type: "workflow-machine", config: { workflow: k2, vars: { event: "board.k1.discharged" } } },
      {
        id: "U8", type: "gate", config: {
          asserts: [
            { path: "report.pass", op: "eq", value: 1 },
            { path: "report.fail", op: "eq", value: 0 },
            { path: "report.contradict", op: "eq", value: 0 },
            { path: "summary.results.sink.verdict", op: "eq", value: "PASS" }
          ]
        }
      },
      { id: "U9", type: "journal-sink", config: {} }
    ],
    edges: [
      { from: "XK1", to: "U7", via: "verdict" },   // K1 verdict → MPSE sample (single inbound = the sample)
      { from: "U7", to: "XK2", via: "report" },    // orders K2 after the gate discharge (E7: K2 input fixed to cfg.vars)
      { from: "U7", to: "U8", via: "report" },
      { from: "XK2", to: "U8", via: "summary" },   // distinct net name: E5 flat namespace, last writer wins
      { from: "U8", to: "U9", via: "gate.U8" }
    ]
  }
}

const BOUND = new Set(["Shell", "Fs", "Http", "mpse:calibrate"])

async function runBoard(board: any, bound: ReadonlySet<string>) {
  const prog = await Effect.runPromise(compileCard(board))
  const summary: any = await Effect.runPromise(Effect.either(runProgram(prog.doc, toRunContext(prog, bound))))
  if (summary._tag === "Left") return { refused: String((summary.left as any)?.code ?? summary.left), verdicts: {}, rows: [], batches: [] }
  const s = summary.right
  const verdicts = Object.fromEntries(Object.entries(s.results).map(([k, v]: any) => [k, v.verdict]))
  return { refused: null, verdicts, rows: s.rows, batches: s.batches, results: s.results }
}

const checks: Array<{ name: string; expected: string; observed: string; pass: boolean }> = []
const check = (name: string, expected: string, observed: unknown) => {
  const o = typeof observed === "string" ? observed : JSON.stringify(observed)
  checks.push({ name, expected, observed: o, pass: o === expected })
}

const board = buildBoard()
Fs.mkdirSync(Path.join(ROOT, "board"), { recursive: true })
Fs.writeFileSync(Path.join(ROOT, "board/reference-board.json"), JSON.stringify(board, null, 2) + "\n")

// DRC 1: compile (decode + validate + bracket + handles)
const compiled = await Effect.runPromise(Effect.either(compileCard(board)))
check("drc.compileCard", "Right", compiled._tag)
// DRC 2: LSP diagnose — errors only
const diags = diagnose(JSON.stringify(board))
check("drc.diagnose.errors", "0", String(diags.filter((d: any) => String(d.severity).toLowerCase() === "error").length))
// DRC 3: netlist ERC
const nl: any = netlist(board as any)
check("erc.openPins", "[]", nl.erc.openPins)
check("erc.cycles", "[]", nl.erc.cycles)

// RUN: golden
const golden = await runBoard(board, BOUND)
check("run.golden.refused", "null", String(golden.refused))
check("run.golden.verdicts", JSON.stringify({ XK1: "PASS", U7: "PASS", XK2: "PASS", U8: "PASS", U9: "PASS" }),
  JSON.stringify(Object.fromEntries(["XK1", "U7", "XK2", "U8", "U9"].map((k) => [k, (golden.verdicts as any)[k]]))))
check("run.golden.batches", JSON.stringify([["XK1"], ["U7"], ["XK2"], ["U8"], ["U9"]]), golden.batches)
check("run.golden.verifyChain", "true", String(verifyChain(golden.rows as any)))

// NEGATIVE 1: K1 sees an out-of-scope output → K1 FAIL → MPSE FAIL → board gate FAIL
const creep = await runBoard(buildBoard((k) => {
  const c = JSON.parse(JSON.stringify(k))
  c.nodes.find((n: any) => n.id === "scope").config.env.outputs.push("src/secrets/keys.ts")
  return c
}), BOUND)
check("neg.creep.XK1", "FAIL", (creep.verdicts as any).XK1)
check("neg.creep.U7", "FAIL", (creep.verdicts as any).U7)
check("neg.creep.U8", "FAIL", (creep.verdicts as any).U8)

// NEGATIVE 2: without the mpse:calibrate rail the executor refuses (E10: CLI binds Shell/Fs/Http only)
const unpowered = await runBoard(board, new Set(["Shell", "Fs", "Http"]))
check("neg.unpowered.refused", "[JESL CAP-UNBOUND]", String(unpowered.refused))

// NEGATIVE 3: a tampered journal row breaks the chain
const tampered = (golden.rows as any[]).map((r) => ({ ...r }))
if (tampered.length > 2) tampered[2] = { ...tampered[2], verdict: tampered[2].verdict === "PASS" ? "FAIL" : "PASS" }
check("neg.tampered.verifyChain", "false", String(verifyChain(tampered as any)))

const ok = checks.every((c) => c.pass)
const out = {
  board: "board/reference-board.json",
  generatedAt: new Date().toISOString(),
  verdict: ok ? "PASS" : "FAIL",
  checks,
  golden: { verdicts: golden.verdicts, batches: golden.batches, journalRows: (golden.rows as any[]).length },
  diagnostics: diags
}
Fs.writeFileSync(Path.join(ROOT, "checks/BRINGUP_RESULTS.json"), JSON.stringify(out, null, 2) + "\n")
for (const c of checks) console.log(`${c.pass ? "PASS" : "FAIL"}  ${c.name}  expected=${c.expected}  observed=${c.observed}`)
console.log(`BRINGUP ${out.verdict}  ${checks.filter((c) => c.pass).length}/${checks.length}`)
process.exit(ok ? 0 : 1)

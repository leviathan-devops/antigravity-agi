// Generated proof for kernels/autoresearch — run from jesl root:
//   bun run kernels/autoresearch/proof.ts
import * as Fs from "node:fs"
import * as Path from "node:path"
import { Effect } from "effect"
import { runProgram } from "../../core/executor"
import { verifyChain } from "../../core/journal"
import { compileCard, toRunContext } from "../../core/compiler"
import "../../nodes/index"
import { MockLlmLive, MockLlmFill } from "./driver"

const rows: Array<[string, string, string, string]> = []
const record = (name: string, expected: string, observed: string, pass: boolean) =>
  rows.push([name, expected, observed, pass ? "PASS" : "FAIL"])

const CASES: ReadonlyArray<{ key: string; expect: string; at: string | null; vars: Record<string, unknown>; mock: string | null }> = [
  {
    "key": "golden",
    "expect": "PASS",
    "at": null,
    "vars": {
      "question": "What is the FINDING grammar contract?"
    },
    "mock": null
  },
  {
    "key": "empty-question",
    "expect": "FAIL",
    "at": "seed",
    "vars": {
      "question": ""
    },
    "mock": null
  },
  {
    "key": "fill-answer",
    "expect": "FAIL",
    "at": "verify",
    "vars": {
      "question": "What is the FINDING grammar contract?"
    },
    "mock": "llm-returns-[FILL]"
  }
]

const main = Effect.gen(function* () {
  const here = Path.dirname(process.argv[1] ?? ".")
  const wfPath = Path.join(here, "workflow.json")
  const raw = JSON.parse(Fs.readFileSync(wfPath, "utf-8"))
  const schemaPath = Path.join(here, "schema.ts")
  record("pinout.schema.ts", "exists", String(Fs.existsSync(schemaPath)), Fs.existsSync(schemaPath))
  const driverPath = Path.join(here, "driver.ts")
  record("pinout.driver.ts", "exists", String(Fs.existsSync(driverPath)), Fs.existsSync(driverPath))
  const circuitPath = Path.join(here, "circuit.json")
  record("pinout.circuit.json", "exists", String(Fs.existsSync(circuitPath)), Fs.existsSync(circuitPath))
  const effectPath = Path.join(here, "effect-program.ts")
  record("pinout.effect-program.ts", "exists", String(Fs.existsSync(effectPath)), Fs.existsSync(effectPath))
  const aetherPath = Path.join(here, "aether-machine.ts")
  record("pinout.aether-machine.ts", "exists", String(Fs.existsSync(aetherPath)), Fs.existsSync(aetherPath))

  for (const c of CASES) {
    const compiled = yield* Effect.either(compileCard(raw, { vars: c.vars as Record<string, unknown> }))
    if (compiled._tag === "Left") {
      const token = String((compiled.left as any)?.code ?? compiled.left)
      const wantFail = c.expect === "FAIL"
      record(`fixture.${c.key}.compile`, c.expect, token, wantFail)
      continue
    }
    const ctx = toRunContext(compiled.right, new Set(["Shell","Fs","Http","Llm"]))
    const layer = (c.mock && String(c.mock).includes("[FILL]")) ? MockLlmFill : MockLlmLive
    const ran = yield* Effect.either(runProgram(compiled.right.doc, ctx).pipe(Effect.provide(layer) as any))
    if (ran._tag === "Left") {
      const token = String((ran.left as any)?.code ?? ran.left)
      record(`fixture.${c.key}.run`, c.expect, token, c.expect === "FAIL")
      continue
    }
    const summary = ran.right as any
    const vals = Object.values(summary.results ?? {}) as any[]
    const verdict = vals.some((r) => r.verdict === "FAIL") ? "FAIL"
      : vals.some((r) => r.verdict === "INCONCLUSIVE") ? "INCONCLUSIVE" : "PASS"
    record(`fixture.${c.key}.verdict`, c.expect, verdict, verdict === c.expect)
    const chain = verifyChain(summary.rows)
    record(`fixture.${c.key}.chain`, "verified", String(chain), chain === true)
    if (c.at && c.expect === "FAIL") {
      const nodeV = summary.results?.[c.at]?.verdict
      record(`fixture.${c.key}.at`, `FAIL@${c.at}`, String(nodeV), nodeV === "FAIL")
    }
    const invokeLie = (summary.rows ?? []).some((row: any) => row?.evidence?.pattern === "executor.invoke")
    record(`fixture.${c.key}.no-invoke-lie`, "false", String(invokeLie), invokeLie === false)
  }

  console.log("| name | expected | observed | verdict |")
  console.log("|---|---|---|---|")
  let allPass = true
  for (const [name, expected, observed, v] of rows) {
    if (v !== "PASS") allPass = false
    console.log(`| ${name} | ${expected} | ${observed} | ${v} |`)
  }
  console.log(`\nTOTAL: ${rows.length} rows, ${rows.filter((r) => r[3] === "PASS").length} PASS, ${rows.filter((r) => r[3] !== "PASS").length} FAIL`)
  if (!allPass) return yield* Effect.fail(new Error("proof failed"))
})

Effect.runPromise(main as any).then(
  () => process.exit(0),
  (e) => { console.error("PROOF DEFECT:", String((e as any)?.message ?? e)); process.exit(1) }
)

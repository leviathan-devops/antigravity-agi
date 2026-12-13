// prove-plant.ts — run every live gate, write jesl-live-v1 receipts.
// A number without a command is not a gate. This file IS the command.
import { spawnSync } from "node:child_process"
import * as Fs from "node:fs"
import * as Path from "node:path"

const ROOT = Path.resolve(process.cwd())
const BUN = process.execPath.includes("bun") ? process.execPath : "bun"

interface Gate {
  id: string
  cmd: string[]
  wantExit: number
  cwd?: string
}

function run(g: Gate) {
  const started = Date.now()
  const r = spawnSync(g.cmd[0]!, g.cmd.slice(1), {
    cwd: g.cwd ?? ROOT,
    encoding: "utf-8",
    maxBuffer: 8 * 1024 * 1024,
    env: { ...process.env, PATH: `${Path.dirname(BUN)}:${process.env.PATH ?? ""}` }
  })
  const exit = r.status ?? 1
  const stdout = r.stdout ?? ""
  const stderr = r.stderr ?? ""
  let parsed: any = null
  const trimmed = stdout.trim()
  if (trimmed.startsWith("{")) {
    try { parsed = JSON.parse(trimmed) } catch { parsed = null }
  }
  const pass = exit === g.wantExit && (parsed ? parsed.verdict !== "FAIL" : true)
  return {
    id: g.id,
    cmd: g.cmd.join(" "),
    exit,
    wantExit: g.wantExit,
    ms: Date.now() - started,
    stdout: stdout.slice(0, 12000),
    stderr: stderr.slice(0, 4000),
    verdict: parsed?.verdict ?? null,
    batches: parsed?.batches ?? null,
    results: parsed?.results ?? null,
    pass
  }
}

const gates: Gate[] = [
  { id: "compile-smoke", cmd: [BUN, "run", "kernels/kernel-builder/compile-smoke.ts"], wantExit: 0 },
  { id: "builder-proof", cmd: [BUN, "run", "kernels/kernel-builder/proof.ts"], wantExit: 0 },
  { id: "cast-guard", cmd: [BUN, "run", "cli/main.ts", "run", "algorithms/guard.json"], wantExit: 0 },
  { id: "cast-oracle", cmd: [BUN, "run", "cli/main.ts", "run", "algorithms/oracle.json"], wantExit: 0 },
  { id: "emit-scope-check", cmd: [BUN, "run", "kernels/kernel-builder/emit.ts", "kernels/kernel-builder/fixtures/scope-check.spec.json"], wantExit: 0 },
  { id: "emit-event-bus", cmd: [BUN, "run", "kernels/kernel-builder/emit.ts", "kernels/kernel-builder/fixtures/event-bus.spec.json"], wantExit: 0 },
  { id: "born-scope-check", cmd: [BUN, "run", "cli/main.ts", "run", "kernels/scope-check/workflow.json"], wantExit: 0 },
  { id: "born-scope-check-proof", cmd: [BUN, "run", "kernels/scope-check/proof.ts"], wantExit: 0 },
  { id: "born-event-bus", cmd: [BUN, "run", "cli/main.ts", "run", "kernels/event-bus/workflow.json"], wantExit: 0 },
  { id: "born-event-bus-proof", cmd: [BUN, "run", "kernels/event-bus/proof.ts"], wantExit: 0 },
  { id: "master-card-e2e", cmd: [BUN, "run", "cli/main.ts", "run", "kernels/kernel-builder/workflow.json"], wantExit: 0 },
  { id: "token-UNKNOWN-NODE", cmd: [BUN, "run", "cli/main.ts", "run", "fixtures/bad-unknown-kind.json"], wantExit: 2 },
  { id: "token-CYCLE", cmd: [BUN, "run", "cli/main.ts", "run", "fixtures/bad-cycle.json"], wantExit: 2 },
  { id: "token-CAP-UNBOUND", cmd: [BUN, "run", "cli/main.ts", "run", "fixtures/needs-llm.json"], wantExit: 2 },
  { id: "tsc", cmd: [BUN, "x", "tsc", "--noEmit"], wantExit: 0 }
]

const results = []
for (const g of gates) {
  console.error(`GATE ${g.id} …`)
  const row = run(g)
  console.error(`GATE ${g.id} exit=${row.exit} want=${row.wantExit} pass=${row.pass} ${row.ms}ms`)
  results.push(row)
}

const tscGate = results.find((r) => r.id === "tsc")
const master = results.find((r) => r.id === "master-card-e2e")
const builder = results.find((r) => r.id === "builder-proof")

const live = {
  schema: "jesl-live-v1",
  when: new Date().toISOString(),
  cwd: ROOT,
  bun: spawnSync(BUN, ["--version"], { encoding: "utf-8" }).stdout?.trim() ?? "unknown",
  effect: "3.22",
  masterNodes: 8,
  mk: "MK-3",
  gates: results,
  summary: {
    total: results.length,
    pass: results.filter((r) => r.pass).length,
    fail: results.filter((r) => !r.pass).length
  },
  notes: {
    tsc: tscGate?.pass ? "EXIT 0" : "FAIL",
    builderProof: (builder?.stdout ?? "").split("\n").find((l) => l.startsWith("TOTAL:")) ?? "",
    masterBatches: master?.batches ?? null,
    eightFrozenTokens: [
      "[JESL UNKNOWN-NODE]",
      "[JESL CYCLE]",
      "[JESL TIER-VIOLATION]",
      "[JESL UNBRACKETED-GENERATION]",
      "[JESL CAP-UNBOUND]",
      "[JESL ORACLE-MISSING]",
      "[JESL CHANNEL-UNSET]",
      "[JESL NO-SEED]"
    ]
  }
}

const publicDir = Path.resolve(ROOT, "../public/jesl")
Fs.mkdirSync(publicDir, { recursive: true })
Fs.mkdirSync(Path.resolve(ROOT, "../artifacts"), { recursive: true })
const body = JSON.stringify(live, null, 2) + "\n"
Fs.writeFileSync(Path.join(publicDir, "live.json"), body)
Fs.writeFileSync(Path.resolve(ROOT, "../artifacts/jesl-live.json"), body)
console.log(JSON.stringify(live.summary, null, 2))
if (live.summary.fail > 0) process.exit(1)

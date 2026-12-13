// kernels/kernel-builder/proof.ts — THE SCRIPT-TEST (Instrument 1).
// exit 0 + PASS/FAIL table = the kernel works. Anything else = it does not.
// 6-part pattern: SANDBOX → IMPORT (real modules) → EXERCISE → OBSERVE → ADVERSARIAL → CLEANUP.
import * as Fs from "node:fs"
import * as Os from "node:os"
import * as Path from "node:path"
import { Effect } from "effect"
import { runProgram } from "../../core/executor"
import { verifyChain } from "../../core/journal"
import type { RunContext, NodeHandle } from "../../core/executor"
// FIX-1 law: the recursion resolves child kinds from the GLOBAL REGISTRY — wire it.
import "../../nodes/index"
import { getRegisteredImplSync } from "../../core/registry"
import { emitKernel, validateBlueprint, type Blueprint } from "./emit"

const rows: Array<[string, string, string, string]> = []
const record = (name: string, expected: string, observed: string, pass: boolean) =>
  rows.push([name, expected, observed, pass ? "PASS" : "FAIL"])

const sandboxRoot = () => Fs.mkdtempSync(Path.join(Os.tmpdir(), "kernel-builder-"))

// A minimal VALID blueprint (self-sufficient: all data in node config.env).
const validBlueprint = (): Blueprint => ({
  name: "proof-kernel",
  description: "proof-of-work kernel emitted by the builder script-test",
  nodes: [
    { id: "seed", kind: "gate" },
    {
      id: "check",
      kind: "math-eval",
      config: {
        env: { outputs: ["a"], pairs: ["x"] },
        expr: { _tag: "lte", left: { _tag: "card", expr: { _tag: "var", name: "outputs" } },
                right: { _tag: "mul", left: { _tag: "literal", value: 2 }, right: { _tag: "card", expr: { _tag: "var", name: "pairs" } } } }
      }
    },
    { id: "assert-check", kind: "gate", config: { asserts: [{ path: "$.result", op: "eq", value: true }] } },
    { id: "receipt", kind: "triplet-writer", config: { triplet: { pattern: "proof.kernel", state: "PASS", anchor: "proof-kernel:1" } } },
    { id: "sink", kind: "journal-sink" }
  ],
  edges: [
    { from: "seed", to: "check", via: "seed" },
    { from: "check", to: "assert-check", via: "result" },
    { from: "assert-check", to: "receipt", via: "gate" },
    { from: "receipt", to: "sink", via: "data" }
  ],
  fixtures: {
    golden: { vars: { note: "golden" }, expect: "PASS" },
    broken: { vars: { note: "negative" }, expect: "FAIL" }
  },
  needsActivities: true,
  skill: { inputs: "config.env.outputs / pairs | arrays | yes | the D2 bound inputs", outputs: "result | boolean | the bound verdict", when: "whenever the D2 bound must hold" }
})

// REAL executor context over the GLOBAL registry (post-nodes/index wiring).
function buildCtx(doc: any): RunContext {
  const handles: Record<string, NodeHandle> = {}
  const capsReq: Record<string, ReadonlyArray<string>> = {}
  for (const n of doc.nodes) {
    const impl = getRegisteredImplSync(n.type) as NodeHandle | undefined
    handles[n.id] = impl as NodeHandle
    capsReq[n.id] = (impl as any)?.requiredCaps ?? []
  }
  return {
    runId: `proof-${Date.now()}`,
    doc,
    caps: {} as any,
    clock: {} as any,
    budget: { startedAt: Date.now(), deadlineMs: 600000, maxNodesFiring: 15 },
    vars: {},
    nodeHandles: handles,
    boundCaps: new Set(["Shell", "Fs", "Http"]),
    capsRequirements: capsReq
  } as unknown as RunContext
}

const main = Effect.gen(function* () {
  // ── MK-3 pin: the master card on disk is the eight-node machine ──
  const masterPath = Path.resolve("kernels/kernel-builder/workflow.json")
  const masterWf = JSON.parse(Fs.readFileSync(masterPath, "utf-8"))
  const masterIds: string[] = (masterWf.nodes ?? []).map((n: { id: string }) => n.id)
  record("master.nodeCount", "8", String(masterIds.length), masterIds.length === 8)
  record("master.tsc-gate", "present", masterIds.includes("tsc-gate") ? "present" : "missing", masterIds.includes("tsc-gate"))
  record("master.prove", "present", masterIds.includes("prove") ? "present" : "missing", masterIds.includes("prove"))
  const expectedIds = ["seed", "emit", "tsc-gate", "validate", "prove", "assert-sub", "receipt", "sink"]
  record("master.idRoster", expectedIds.join(","), masterIds.join(","),
    expectedIds.length === masterIds.length && expectedIds.every((id, i) => masterIds[i] === id))

  // ── 1+2+3: SANDBOX → EXERCISE the emit → OBSERVE files on disk ──
  const dir = sandboxRoot()
  const bp = validBlueprint()
  const outcome = emitKernel(bp, { targetRoot: dir })
  record("emit.ok", "ok=true", `ok=${outcome.ok}`, outcome.ok === true)
  const wfPath = Path.join(dir, "proof-kernel", "workflow.json")
  const wfExists = Fs.existsSync(wfPath)
  record("emit.workflow.json", "exists", String(wfExists), wfExists)
  const emitted = JSON.parse(Fs.readFileSync(wfPath, "utf-8"))
  record("emit.doc.shape", "$schema+meta.name+5 nodes",
    `${emitted["$schema"]}/${emitted.meta?.name}/${emitted.nodes?.length}`,
    emitted["$schema"] === "trident-workflow-v1" && emitted.meta?.name === "proof-kernel" && emitted.nodes?.length === 5)
  const skillText = Fs.readFileSync(Path.join(dir, "proof-kernel", "SKILL.md"), "utf-8")
  record("emit.SKILL.md", "Inputs+Outputs+When+PASS sections",
    `${skillText.includes("## Inputs")}/${skillText.includes("## Outputs")}/${skillText.includes("## When to run")}/${skillText.includes("## What PASS looks like")}`,
    skillText.includes("## Inputs") && skillText.includes("## Outputs") && skillText.includes("## When to run") && skillText.includes("## What PASS looks like"))
  const goldenVars = JSON.parse(Fs.readFileSync(Path.join(dir, "proof-kernel", "fixtures", "golden.vars.json"), "utf-8"))
  record("emit.fixtures", "golden.vars.json readable", JSON.stringify(goldenVars), goldenVars.note === "golden")
  const actPath = Path.join(dir, "proof-kernel", "activities.ts")
  const actText = Fs.readFileSync(actPath, "utf-8")
  record("emit.activities skeleton", "compilable placeholder", String(actText.includes("placeholder")), actText.includes("placeholder"))
  record("emit.schema.ts", "exists", String(Fs.existsSync(Path.join(dir, "proof-kernel", "schema.ts"))), Fs.existsSync(Path.join(dir, "proof-kernel", "schema.ts")))
  record("emit.driver.ts", "exists", String(Fs.existsSync(Path.join(dir, "proof-kernel", "driver.ts"))), Fs.existsSync(Path.join(dir, "proof-kernel", "driver.ts")))
  record("emit.proof.ts", "exists", String(Fs.existsSync(Path.join(dir, "proof-kernel", "proof.ts"))), Fs.existsSync(Path.join(dir, "proof-kernel", "proof.ts")))

  // ── The RECURSIVE PROOF: cast the EMITTED kernel through the REAL executor ──
  const summary: any = yield* Effect.either(runProgram(emitted as any, buildCtx(emitted)))
  const ran = summary._tag === "Right" ? summary.right : null
  const verdict = ran?.results ? (Object.values(ran.results).some((r: any) => r.verdict === "FAIL") ? "FAIL"
    : Object.values(ran.results).some((r: any) => r.verdict === "INCONCLUSIVE") ? "INCONCLUSIVE" : "PASS") : "NO-RUN"
  record("recursive cast", "PASS", String(verdict), verdict === "PASS")
  const patterns = ran ? Object.values(ran.results).map((r: any) => r.evidence?.pattern ?? "") : []
  const allReal = patterns.length === 5 && patterns.every((p: string) => p !== "executor.invoke")
  record("child evidence real", "5 real patterns, 0 executor.invoke", patterns.join(","), allReal)
  const chainOk = ran ? verifyChain(ran.rows as any) : false
  record("journal chain verifies", "true", String(chainOk), chainOk === true)

  // ── 5: ADVERSARIAL — every refusal names its cause, nothing is written ──
  const adversarial: Array<[string, Blueprint, string]> = [
    ["refusal.missing-name", { ...validBlueprint(), name: "" as any }, "BLUEPRINT_NAME_MISSING"],
    ["refusal.bad-name", { ...validBlueprint(), name: "Bad_Name!" }, "BLUEPRINT_NAME_INVALID"],
    ["refusal.empty-nodes", { ...validBlueprint(), nodes: [] }, "BLUEPRINT_NODES_EMPTY"],
    ["refusal.duplicate-id", { ...validBlueprint(), nodes: [...validBlueprint().nodes, { id: "seed", kind: "gate" }] }, "BLUEPRINT_NODE_ID_DUPLICATE"],
    ["refusal.unknown-kind", { ...validBlueprint(), nodes: [{ id: "x", kind: "not-a-kind" }] }, "BLUEPRINT_NODE_KIND_UNKNOWN"],
    ["refusal.bad-edge", { ...validBlueprint(), edges: [...validBlueprint().edges, { from: "seed", to: "ghost", via: "v" }] }, "BLUEPRINT_EDGE_TO_UNKNOWN"],
    // Detached 2-cycle (no entry): in-degree 1 each, never queued, the executor
    // would deadlock — the unreachable refusal exists for exactly this shape.
    // (A bare edge-less node is an ENTRY node — it fires; not a refusal case.)
    ["refusal.unreachable-cycle", { ...validBlueprint(), nodes: [...validBlueprint().nodes, { id: "c1", kind: "gate" }, { id: "c2", kind: "gate" }], edges: [...validBlueprint().edges, { from: "c1", to: "c2", via: "v" }, { from: "c2", to: "c1", via: "v" }] }, "BLUEPRINT_NODE_UNREACHABLE"],
    ["refusal.no-golden", { ...validBlueprint(), fixtures: { only: { vars: {}, expect: "PASS" } } }, "BLUEPRINT_GOLDEN_FIXTURE_MISSING"],
    ["refusal.bad-expect", { ...validBlueprint(), fixtures: { golden: { vars: {}, expect: "MAYBE" as any } } }, "BLUEPRINT_FIXTURE_EXPECT_INVALID"],
    ["refusal.llm-without-driver", { ...validBlueprint(), kind: "tier2-llm", tier: 2, caps: ["Llm"] }, "DRIVER_MISSING_WHEN_LLM"],
    ["refusal.dead-driver", { ...validBlueprint(), kind: "tier1-machine", tier: 1, caps: ["Shell"], driver: "ghost" }, "DRIVER_WITHOUT_LLM"],
    ["refusal.kind-tier-mismatch", { ...validBlueprint(), kind: "tier1-machine", tier: 2, caps: [] }, "KIND_TIER_MISMATCH"],
    ["refusal.unknown-kind-archetype", { ...validBlueprint(), kind: "not-real" as any, tier: 1, caps: [] }, "BLUEPRINT_KIND_UNKNOWN"],
    ["refusal.tier2-gen-no-bracket", {
      ...validBlueprint(),
      kind: "tier2-llm",
      tier: 2,
      caps: ["Llm"],
      driver: "mock-live",
      nodes: [
        { id: "seed", kind: "gate" },
        { id: "gen", kind: "prompt", config: { mode: "llm" } },
        { id: "sink", kind: "journal-sink" }
      ],
      edges: [
        { from: "seed", to: "gen", via: "seed" },
        { from: "gen", to: "sink", via: "text" }
      ]
    }, "BLUEPRINT_BRACKET_MISSING"],
    ["refusal.negative-at-unknown", { ...validBlueprint(), fixtures: { golden: { vars: {}, expect: "PASS" }, negatives: [{ name: "x", expect: "FAIL", at: "nope" }] } as any }, "BLUEPRINT_NEGATIVE_AT_UNKNOWN"]
  ]
  for (const [name, hostile, expectedError] of adversarial) {
    const hdir = sandboxRoot()
    const res = emitKernel(hostile as Blueprint, { targetRoot: hdir })
    const nothingWritten = Fs.readdirSync(hdir).length === 0
    record(name, `${expectedError} + nothing written`,
      `${res.error ?? "no-error"} + empty=${nothingWritten}`,
      res.ok === false && res.error === expectedError && nothingWritten)
    Fs.rmSync(hdir, { recursive: true, force: true })
  }
  // validateBlueprint direct: the validator is the same gate the emit path uses
  const vres = validateBlueprint({ ...validBlueprint(), description: "" })
  record("refusal.missing-description", "BLUEPRINT_DESCRIPTION_MISSING", String(vres?.error), vres?.error === "BLUEPRINT_DESCRIPTION_MISSING")

  // ── FAB: emit KERNEL-SPEC autoresearch from fixtures into a sandbox ──
  const specPath = Path.resolve("kernels/kernel-builder/fixtures/autoresearch.spec.json")
  const specRaw = JSON.parse(Fs.readFileSync(specPath, "utf-8")) as {
    kernels: Array<{
      name: string
      kind: Blueprint["kind"]
      tier: 1 | 2
      caps: string[]
      driver: string
      description: string
      blueprint: Omit<Blueprint, "name" | "description" | "kind" | "tier" | "caps" | "driver" | "skill">
      skill: Blueprint["skill"]
    }>
  }
  const roster = specRaw.kernels[0]!
  const autoBp: Blueprint = {
    ...roster.blueprint,
    name: roster.name,
    description: roster.description,
    kind: roster.kind,
    tier: roster.tier,
    caps: roster.caps,
    driver: roster.driver,
    skill: roster.skill
  }
  const autoDir = sandboxRoot()
  const autoOut = emitKernel(autoBp, { targetRoot: autoDir })
  record("emit.autoresearch.ok", "ok=true", `ok=${autoOut.ok} err=${autoOut.error ?? ""}`, autoOut.ok === true)
  const autoKernelDir = Path.join(autoDir, "autoresearch")
  const requiredFiles = [
    "workflow.json",
    "schema.ts",
    "driver.ts",
    "proof.ts",
    "SKILL.md",
    "circuit.json",
    "effect-program.ts",
    "aether-machine.ts"
  ]
  for (const f of requiredFiles) {
    const exists = Fs.existsSync(Path.join(autoKernelDir, f))
    record(`emit.autoresearch.${f}`, "exists", String(exists), exists)
  }
  const hostileDir = sandboxRoot()
  const hostileBp = { ...autoBp, name: "" as unknown as string }
  const hostileOut = emitKernel(hostileBp as Blueprint, { targetRoot: hostileDir })
  const hostileEmpty = Fs.readdirSync(hostileDir).length === 0
  record(
    "emit.autoresearch.hostile-name",
    "BLUEPRINT_NAME_MISSING + zero files",
    `${hostileOut.error ?? "no-error"} + empty=${hostileEmpty}`,
    hostileOut.ok === false && hostileOut.error === "BLUEPRINT_NAME_MISSING" && hostileEmpty
  )
  Fs.rmSync(autoDir, { recursive: true, force: true })
  Fs.rmSync(hostileDir, { recursive: true, force: true })

  // ── 6: CLEANUP ──
  Fs.rmSync(dir, { recursive: true, force: true })

  // ── THE TABLE ──
  console.log("| name | expected | observed | verdict |")
  console.log("|---|---|---|---|")
  let allPass = true
  for (const [name, expected, observed, verdictCol] of rows) {
    if (verdictCol !== "PASS") allPass = false
    console.log(`| ${name} | ${expected} | ${observed} | ${verdictCol} |`)
  }
  console.log(`\nTOTAL: ${rows.length} rows, ${rows.filter((r) => r[3] === "PASS").length} PASS, ${rows.filter((r) => r[3] !== "PASS").length} FAIL`)
  if (!allPass) process.exit(1)
})

Effect.runPromise(main as any).then(
  () => process.exit(0),
  (e) => { console.error("PROOF DEFECT:", String(e?.message ?? e)); process.exit(1) }
)

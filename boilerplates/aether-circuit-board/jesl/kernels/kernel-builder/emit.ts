// KERNEL BUILDER — emit.ts: Master Kernel domain logic (MK-2).
// Blueprint / KERNEL-SPEC → complete kernel directory:
//   workflow.json + schema.ts + driver.ts + proof.ts + SKILL.md + fixtures/
// Stdout carries ONLY the emitted workflow doc (recursion fuel).
// Emission refusals: plain codes on STDERR, exit 2. Never mint a 9th [JESL …] token.
import * as Fs from "node:fs"
import * as Path from "node:path"
import { ALL_KINDS } from "../../core/registry"

export const KERNEL_KINDS = ["tier1-machine", "tier2-llm", "lifecycle-stage", "emitted-product"] as const
export type KernelKind = (typeof KERNEL_KINDS)[number]
export const LEGAL_CAPS = ["Shell", "Fs", "Http", "Llm", "ToolClient", "Subagent"] as const

export interface BlueprintNode {
  readonly id: string
  readonly kind: string
  readonly config?: Record<string, unknown>
  readonly slot?: string
  readonly bracket?: { contract: string; repair?: { target: string; max: 2 }; confidenceFloor?: number }
}
export interface BlueprintFixture {
  readonly vars?: Record<string, unknown>
  readonly expect: "PASS" | "FAIL"
  readonly token?: string
}
export interface NegativeFixture extends BlueprintFixture {
  readonly name: string
  readonly at?: string
  readonly mock?: string
}
export interface Blueprint {
  readonly name: string
  readonly description: string
  readonly nodes: ReadonlyArray<BlueprintNode>
  readonly edges: ReadonlyArray<{ from: string; to: string; via: string }>
  readonly fixtures: Record<string, BlueprintFixture> | {
    golden: BlueprintFixture
    negatives?: ReadonlyArray<NegativeFixture>
  }
  readonly needsActivities?: boolean
  readonly vars?: Record<string, string>
  readonly skill: { readonly inputs: string; readonly outputs: string; readonly when: string; readonly contracts?: string; readonly trigger?: string }
  readonly kind?: KernelKind
  readonly tier?: 1 | 2
  readonly caps?: ReadonlyArray<string>
  readonly driver?: string
}

export interface EmitOutcome {
  readonly ok: boolean
  readonly targetDir?: string
  readonly files?: ReadonlyArray<string>
  readonly workflow?: unknown
  readonly error?: string
  readonly missing?: string
}

const NAME_RE = /^[a-z0-9][a-z0-9-]*$/
const GENERATION_KINDS = new Set(["prompt", "shadow-agent", "subagent-dispatch", "generation"])

function fail(error: string, missing: string): EmitOutcome {
  return { ok: false, error, missing }
}

export function fixtureMap(bp: Blueprint): Record<string, BlueprintFixture & { at?: string; mock?: string }> {
  const fx = bp.fixtures as any
  if (fx && typeof fx === "object" && fx.golden && (fx.negatives === undefined || Array.isArray(fx.negatives))) {
    const out: Record<string, BlueprintFixture & { at?: string; mock?: string }> = { golden: fx.golden }
    for (const n of (fx.negatives ?? []) as NegativeFixture[]) {
      out[n.name] = n
    }
    return out
  }
  return fx as Record<string, BlueprintFixture>
}

/** AUDIT 2 + AUDIT 3. Refuse at admission. Never write on fail. */
export function validateBlueprint(bp: Blueprint): EmitOutcome | null {
  if (!bp || typeof bp !== "object") return fail("BLUEPRINT_NOT_OBJECT", "blueprint")
  if (typeof bp.name !== "string" || bp.name.trim().length === 0) return fail("BLUEPRINT_NAME_MISSING", "name")
  if (!NAME_RE.test(bp.name)) return fail("BLUEPRINT_NAME_INVALID", "name (slug: /^[a-z0-9][a-z0-9-]*$/)")
  if (typeof bp.description !== "string" || bp.description.trim().length === 0) return fail("BLUEPRINT_DESCRIPTION_MISSING", "description")

  if (bp.kind !== undefined) {
    if (!(KERNEL_KINDS as readonly string[]).includes(bp.kind)) {
      return fail("BLUEPRINT_KIND_UNKNOWN", `kind=${String(bp.kind)}`)
    }
  }
  if (bp.tier !== undefined && bp.tier !== 1 && bp.tier !== 2) {
    return fail("BLUEPRINT_TIER_INVALID", `tier=${String(bp.tier)}`)
  }
  const caps = bp.caps ?? []
  for (const c of caps) {
    if (!(LEGAL_CAPS as readonly string[]).includes(c)) {
      return fail("BLUEPRINT_CAP_UNKNOWN", `caps=${c}`)
    }
  }
  const hasLlm = caps.includes("Llm")
  if (bp.kind === "tier1-machine") {
    if ((bp.tier ?? 1) !== 1 || hasLlm) return fail("KIND_TIER_MISMATCH", "tier1-machine requires tier=1 and Llm∉caps")
  }
  if (bp.kind === "tier2-llm") {
    if ((bp.tier ?? 2) !== 2 || !hasLlm) return fail("KIND_TIER_MISMATCH", "tier2-llm requires tier=2 and Llm∈caps")
  }
  if (hasLlm && (!bp.driver || bp.driver.trim().length === 0)) {
    return fail("DRIVER_MISSING_WHEN_LLM", "driver")
  }
  if (bp.driver && bp.driver.trim().length > 0 && !hasLlm) {
    return fail("DRIVER_WITHOUT_LLM", "driver")
  }

  if (!Array.isArray(bp.nodes) || bp.nodes.length === 0) return fail("BLUEPRINT_NODES_EMPTY", "nodes[]")
  const ids = new Set<string>()
  const tier = bp.tier ?? 1
  for (const n of bp.nodes) {
    if (!n || typeof n.id !== "string" || n.id.length === 0) return fail("BLUEPRINT_NODE_ID_MISSING", "nodes[].id")
    if (ids.has(n.id)) return fail("BLUEPRINT_NODE_ID_DUPLICATE", `nodes[].id=${n.id}`)
    ids.add(n.id)
    const known = ALL_KINDS.some((k) => k.kind === n.kind)
    if (!known) return fail("BLUEPRINT_NODE_KIND_UNKNOWN", `nodes[].kind=${n.kind} (node ${n.id})`)
    if (GENERATION_KINDS.has(n.kind) && tier === 2) {
      if (!n.bracket || typeof n.bracket.contract !== "string") {
        return fail("BLUEPRINT_BRACKET_MISSING", `nodes[].id=${n.id}`)
      }
    }
    if (GENERATION_KINDS.has(n.kind) && (bp.kind === "tier1-machine" || tier === 1)) {
      return fail("KIND_TIER_MISMATCH", `generation node ${n.id} on tier-1 machine`)
    }
  }
  if (!Array.isArray(bp.edges)) return fail("BLUEPRINT_EDGES_MISSING", "edges[]")
  for (const e of bp.edges) {
    if (!ids.has(e.from)) return fail("BLUEPRINT_EDGE_FROM_UNKNOWN", `edges[].from=${e.from}`)
    if (!ids.has(e.to)) return fail("BLUEPRINT_EDGE_TO_UNKNOWN", `edges[].to=${e.to}`)
    if (typeof e.via !== "string" || e.via.length === 0) return fail("BLUEPRINT_EDGE_VIA_MISSING", `edges[].via (${e.from}->${e.to})`)
  }
  const indeg = new Map<string, number>()
  const adj = new Map<string, string[]>()
  for (const n of bp.nodes) { indeg.set(n.id, 0); adj.set(n.id, []) }
  for (const e of bp.edges) { adj.get(e.from)!.push(e.to); indeg.set(e.to, (indeg.get(e.to) ?? 0) + 1) }
  const queue = bp.nodes.filter((n) => (indeg.get(n.id) ?? 0) === 0).map((n) => n.id)
  const seen = new Set<string>(queue)
  let qi = 0
  while (qi < queue.length) {
    const u = queue[qi++]!
    for (const v of adj.get(u) ?? []) {
      if (!seen.has(v)) { seen.add(v); queue.push(v) }
    }
  }
  for (const n of bp.nodes) {
    if (!seen.has(n.id)) return fail("BLUEPRINT_NODE_UNREACHABLE", `nodes[].id=${n.id} (no path from an entry node)`)
  }
  const fmap = fixtureMap(bp)
  if (!fmap["golden"]) return fail("BLUEPRINT_GOLDEN_FIXTURE_MISSING", "fixtures.golden")
  for (const [key, fx] of Object.entries(fmap)) {
    if (fx.expect !== "PASS" && fx.expect !== "FAIL") return fail("BLUEPRINT_FIXTURE_EXPECT_INVALID", `fixtures.${key}.expect`)
    if (fx.at && !ids.has(fx.at)) return fail("BLUEPRINT_NEGATIVE_AT_UNKNOWN", `fixtures.${key}.at=${fx.at}`)
  }
  if (!bp.skill || typeof bp.skill !== "object") return fail("BLUEPRINT_SKILL_MISSING", "skill")
  return null
}

function buildWorkflowDoc(bp: Blueprint): Record<string, unknown> {
  const tier = bp.tier ?? 1
  return {
    $schema: "trident-workflow-v1",
    meta: {
      name: bp.name,
      tier,
      description: bp.description,
      ...(bp.kind ? { kernelKind: bp.kind } : {}),
      ...(bp.caps ? { caps: bp.caps } : {}),
      ...(bp.driver ? { driver: bp.driver } : {})
    },
    nodes: bp.nodes.map((n) => ({
      id: n.id,
      type: n.kind,
      ...(n.config !== undefined ? { config: n.config } : {}),
      ...(n.bracket !== undefined ? { bracket: n.bracket } : {})
    })),
    edges: bp.edges.map((e) => ({ from: e.from, to: e.to, via: e.via })),
    vars: { ...(bp.vars ?? {}) }
  }
}

function buildSkillMd(bp: Blueprint, doc: Record<string, unknown>): string {
  const fmap = fixtureMap(bp)
  const fixtureRows = Object.entries(fmap)
    .map(([key, fx]) => {
      const expected = fx.expect === "PASS" ? "PASS + exit 0" : `FAIL + exit 1${fx.token ? ` (${fx.token})` : ""}${fx.at ? ` @${fx.at}` : ""}`
      return `| ${key} | ${JSON.stringify(fx.vars ?? {})} | ${expected} |`
    })
    .join("\n")
  return [
    `# ${bp.name.toUpperCase()} — SKILL CARD`,
    ``,
    `> Generated by the Master Kernel. ${bp.description}`,
    ``,
    `kind=${bp.kind ?? "unspecified"} · tier=${bp.tier ?? 1} · caps=${(bp.caps ?? []).join(",") || "none"} · driver=${bp.driver ?? "cli"}`,
    ``,
    `## Inputs`,
    `| var/key | type | required | meaning |`,
    `|---|---|---|---|`,
    `| ${bp.skill.inputs} |`,
    ``,
    `## Outputs`,
    `| field | meaning |`,
    `|---|---|`,
    `| verdict | PASS / FAIL (+ exit 0 / 1; refusals exit 2 with a frozen token) |`,
    `| evidence | per-node {pattern, state, anchor} rows + the journal path |`,
    `| ${bp.skill.outputs} |`,
    ``,
    `## When to run`,
    `${bp.skill.when}`,
    bp.skill.trigger ? `\nTrigger: \`${bp.skill.trigger}\`\n` : ``,
    `## What PASS looks like`,
    `Cast: \`bun run cli/main.ts run kernels/${bp.name}/workflow.json\` → verdict PASS, exit 0.`,
    `Node surface: ${bp.nodes.map((n) => n.id).join(", ")}.`,
    ``,
    `## Fixtures`,
    `| key | vars | expected |`,
    `|---|---|---|`,
    `${fixtureRows}`,
    ``,
    `## Graph`,
    `${bp.edges.map((e) => `- ${e.from} → ${e.to} (via \`${e.via}\`)`).join("\n")}`,
    ``,
    `## What FAIL looks like`,
    bp.skill.contracts ? bp.skill.contracts : `No CONTRACTS section was supplied by the blueprint.`,
    ``,
    `_workflow.json sha-stable emit · builder kernel-builder · ${doc["$schema"]}_`,
    ``
  ].join("\n")
}

function buildSchemaTs(bp: Blueprint): string {
  const kinds = [...new Set(bp.nodes.map((n) => n.kind))]
  const kindLits = kinds.map((k) => `"${k}"`).join(" | ")
  return `// Generated pinout for kernels/${bp.name} — do not hand-edit.
import { Schema } from "effect"

export const KernelName = Schema.Literal(${JSON.stringify(bp.name)})
export const KernelTier = Schema.Literal(${bp.tier ?? 1})
export const UsedKinds = Schema.Literal(${kinds.map((k) => JSON.stringify(k)).join(", ")})
export type UsedKind = ${kindLits}

export const KERNEL_CAPS = ${JSON.stringify(bp.caps ?? [])} as const
export const KERNEL_KIND = ${JSON.stringify(bp.kind ?? "tier1-machine")} as const
export const KERNEL_DRIVER = ${JSON.stringify(bp.driver ?? "cli")} as const

export const NodeId = Schema.Literal(${bp.nodes.map((n) => JSON.stringify(n.id)).join(", ")})
`
}

function buildDriverTs(bp: Blueprint): string {
  const caps = bp.caps ?? []
  const hasLlm = caps.includes("Llm")
  if (!hasLlm) {
    return `// Generated driver for ${bp.name}. Caps: ${caps.join(",") || "(none extra)"}.
// No Llm — bind CliLive / TestLive at the jesl run edge.
export const KERNEL_CAPS = ${JSON.stringify(caps)} as const
export const DRIVER_NAME = ${JSON.stringify(bp.driver ?? "cli")} as const
export const hasLlm = false as const
`
  }
  const goldenJson = JSON.stringify({
    answer: "FINDING: grammar contract is machine-checkable",
    xrefs: ["jesl:bracket", "effect:fiber"],
    open: [] as string[]
  })
  const fillJson = JSON.stringify({
    answer: "[FILL]",
    xrefs: ["a:b"],
    open: [] as string[]
  })
  return `// Generated Llm driver "${bp.driver}" for ${bp.name}.
// MOCK callModel — birth tests never spend an API. Bind ResearchLive in the host.
import { Effect, Layer } from "effect"
import { Llm } from "../../core/caps"

const GOLDEN = ${JSON.stringify(goldenJson)}
const FILL = ${JSON.stringify(fillJson)}

export const makeMockLlm = (mode: "golden" | "fill" = "golden") =>
  Layer.succeed(Llm, {
    callModel: (_req) => Effect.succeed({
      text: mode === "fill" ? FILL : GOLDEN,
      output: mode === "fill" ? FILL : GOLDEN,
      confidence: 0.93,
      model: "mock-research"
    })
  })

export const MockLlmLive = makeMockLlm("golden")
export const MockLlmFill = makeMockLlm("fill")

export const KERNEL_CAPS = ${JSON.stringify(caps)} as const
export const DRIVER_NAME = ${JSON.stringify(bp.driver)} as const
export const hasLlm = true as const
`
}

function buildProofTs(bp: Blueprint): string {
  const fmap = fixtureMap(bp)
  const cases = Object.entries(fmap).map(([key, fx]) => ({
    key,
    expect: fx.expect,
    at: fx.at ?? null,
    vars: fx.vars ?? {},
    mock: (fx as { mock?: string }).mock ?? null
  }))
  const hasLlm = (bp.caps ?? []).includes("Llm")
  const capsArr = JSON.stringify([...(new Set(["Shell", "Fs", "Http", ...(bp.caps ?? [])]))])
  const llmImport = hasLlm
    ? `import { MockLlmLive, MockLlmFill } from "./driver"\n`
    : ""
  const runLine = hasLlm
    ? `    const layer = (c.mock && String(c.mock).includes("[FILL]")) ? MockLlmFill : MockLlmLive
    const ran = yield* Effect.either(runProgram(compiled.right.doc, ctx).pipe(Effect.provide(layer) as any))`
    : `    const ran = yield* Effect.either(runProgram(compiled.right.doc, ctx))`
  return `// Generated proof for kernels/${bp.name} — run from jesl root:
//   bun run kernels/${bp.name}/proof.ts
import * as Fs from "node:fs"
import * as Path from "node:path"
import { Effect } from "effect"
import { runProgram } from "../../core/executor"
import { verifyChain } from "../../core/journal"
import { compileCard, toRunContext } from "../../core/compiler"
import "../../nodes/index"
${llmImport}
const rows: Array<[string, string, string, string]> = []
const record = (name: string, expected: string, observed: string, pass: boolean) =>
  rows.push([name, expected, observed, pass ? "PASS" : "FAIL"])

const CASES: ReadonlyArray<{ key: string; expect: string; at: string | null; vars: Record<string, unknown>; mock: string | null }> = ${JSON.stringify(cases, null, 2)}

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
      record(\`fixture.\${c.key}.compile\`, c.expect, token, wantFail)
      continue
    }
    const ctx = toRunContext(compiled.right, new Set(${capsArr}))
${runLine}
    if (ran._tag === "Left") {
      const token = String((ran.left as any)?.code ?? ran.left)
      record(\`fixture.\${c.key}.run\`, c.expect, token, c.expect === "FAIL")
      continue
    }
    const summary = ran.right as any
    const vals = Object.values(summary.results ?? {}) as any[]
    const verdict = vals.some((r) => r.verdict === "FAIL") ? "FAIL"
      : vals.some((r) => r.verdict === "INCONCLUSIVE") ? "INCONCLUSIVE" : "PASS"
    record(\`fixture.\${c.key}.verdict\`, c.expect, verdict, verdict === c.expect)
    const chain = verifyChain(summary.rows)
    record(\`fixture.\${c.key}.chain\`, "verified", String(chain), chain === true)
    if (c.at && c.expect === "FAIL") {
      const nodeV = summary.results?.[c.at]?.verdict
      record(\`fixture.\${c.key}.at\`, \`FAIL@\${c.at}\`, String(nodeV), nodeV === "FAIL")
    }
    const invokeLie = (summary.rows ?? []).some((row: any) => row?.evidence?.pattern === "executor.invoke")
    record(\`fixture.\${c.key}.no-invoke-lie\`, "false", String(invokeLie), invokeLie === false)
  }

  console.log("| name | expected | observed | verdict |")
  console.log("|---|---|---|---|")
  let allPass = true
  for (const [name, expected, observed, v] of rows) {
    if (v !== "PASS") allPass = false
    console.log(\`| \${name} | \${expected} | \${observed} | \${v} |\`)
  }
  console.log(\`\\nTOTAL: \${rows.length} rows, \${rows.filter((r) => r[3] === "PASS").length} PASS, \${rows.filter((r) => r[3] !== "PASS").length} FAIL\`)
  if (!allPass) return yield* Effect.fail(new Error("proof failed"))
})

Effect.runPromise(main as any).then(
  () => process.exit(0),
  (e) => { console.error("PROOF DEFECT:", String((e as any)?.message ?? e)); process.exit(1) }
)
`
}

function buildCircuitJson(bp: Blueprint): string {
  const FAMILY: Record<string, string> = {
    gate: "deterministic", pipeline: "deterministic", parallel: "deterministic",
    prompt: "generation", "triplet-writer": "deterministic", "journal-sink": "deterministic",
    "math-eval": "decision", "shell-exec": "execution", "workflow-machine": "decision"
  }
  const FOOTPRINT: Record<string, string> = {
    gate: "GATE-SOT23", pipeline: "R-0805", parallel: "MIRROR-SOIC",
    prompt: "IC-GEN-QFN", "triplet-writer": "TP-PROBE", "journal-sink": "PAD-GND",
    "math-eval": "ALU-DIP", "shell-exec": "CONN-BENCH", "workflow-machine": "IC-NEST"
  }
  const components = bp.nodes.map((n) => ({
    id: n.id,
    kind: n.kind,
    family: FAMILY[n.kind] ?? "deterministic",
    footprint: FOOTPRINT[n.kind] ?? `FP-${n.kind.toUpperCase()}`,
    pins: [
      ...bp.edges.filter((e) => e.to === n.id).map((e) => `in:${e.via}`),
      ...bp.edges.filter((e) => e.from === n.id).map((e) => `out:${e.via}`)
    ]
  }))
  const nets = bp.edges.map((e) => ({ name: e.via, from: e.from, to: e.to }))
  const netlist = {
    schema: "jesl-netlist-v1",
    name: bp.name,
    kind: bp.kind ?? "tier1-machine",
    tier: bp.tier ?? 1,
    rails: bp.caps ?? [],
    ground: "journal:genesis",
    driver: bp.driver ?? "cli",
    components,
    nets,
    erc: { openPins: [] as string[], cycles: [] as string[], unpowered: [] as string[] }
  }
  return JSON.stringify(netlist, null, 2) + "\n"
}

function buildEffectProgramTs(bp: Blueprint): string {
  const indeg = new Map<string, number>()
  const adj = new Map<string, string[]>()
  for (const n of bp.nodes) { indeg.set(n.id, 0); adj.set(n.id, []) }
  for (const e of bp.edges) { adj.get(e.from)!.push(e.to); indeg.set(e.to, (indeg.get(e.to) ?? 0) + 1) }
  const remaining = new Set(bp.nodes.map((n) => n.id))
  const batches: string[][] = []
  while (remaining.size > 0) {
    const ready = [...remaining].filter((id) => (indeg.get(id) ?? 0) === 0)
    if (ready.length === 0) break
    batches.push(ready)
    for (const u of ready) {
      remaining.delete(u)
      for (const v of adj.get(u) ?? []) indeg.set(v, (indeg.get(v) ?? 1) - 1)
    }
  }
  const batchComments = batches.map((b, i) => `// batch ${i}: ${b.join(", ")}`).join("\n")
  const caps = JSON.stringify(bp.caps ?? [])
  return `// Generated Effect program for kernels/${bp.name}.
// This is a translation of the card, not a second runtime.
import { Effect } from "effect"
import { compileCard, toRunContext } from "../../core/compiler"
import { runProgram } from "../../core/executor"
import "../../nodes/index"
import workflow from "./workflow.json" with { type: "json" }

${batchComments}

export const KERNEL_NAME = ${JSON.stringify(bp.name)} as const
export const KERNEL_CAPS = ${caps} as const

export const program = (vars: Record<string, string> = {}) =>
  Effect.gen(function* () {
    const compiled = yield* compileCard(workflow, { vars })
    const ctx = toRunContext(compiled, new Set(${caps}))
    return yield* runProgram(compiled.doc, ctx)
  })
`
}

function buildAetherMachineTs(bp: Blueprint): string {
  const nodes = bp.nodes.map((n) => {
    const role =
      n.kind === "gate" ? "comparator" :
      n.kind === "pipeline" ? "series-R" :
      n.kind === "prompt" ? "generation-IC" :
      n.kind === "journal-sink" ? "ground-pad" :
      n.kind === "triplet-writer" ? "test-point" :
      n.kind
    return `    { id: ${JSON.stringify(n.id)}, kind: ${JSON.stringify(n.kind)}, role: ${JSON.stringify(role)}, agent: "aether-node" }`
  }).join(",\n")
  return `// Aether embedding for kernels/${bp.name}.
// Aether Agents = circuit nodes. JESL = copper. Tokenflow = current.
export const AETHER_MACHINE = {
  schema: "aether-machine-v1" as const,
  kernel: ${JSON.stringify(bp.name)},
  current: "tokenflow",
  copper: "jesl",
  ground: "journal:genesis",
  rails: ${JSON.stringify(bp.caps ?? [])},
  nodes: [
${nodes}
  ],
  traces: ${JSON.stringify(bp.edges)} as const
} as const
`
}

function buildActivitiesSkeleton(bp: Blueprint): string {
  return [
    `// activities.ts skeleton for ${bp.name} — generated by kernel-builder.`,
    `import { Effect, Clock } from "effect"`,
    ``,
    `export const ${bp.name.replace(/-/g, "_")}_placeholder = Effect.succeed({`,
    `  kernel: "${bp.name}",`,
    `  note: "replace this placeholder with real domain activities",`,
    `  generatedAt: "kernel-builder"`,
    `})`,
    ``,
    `export const nowMs = (): Effect.Effect<number> => Clock.currentTimeMillis`,
    ``
  ].join("\n")
}

export function emitKernel(bp: Blueprint, opts?: { targetRoot?: string }): EmitOutcome {
  const invalid = validateBlueprint(bp)
  if (invalid) return invalid
  const targetRoot = opts?.targetRoot ?? Path.resolve(process.cwd(), "kernels")
  const targetDir = Path.join(targetRoot, bp.name)
  const fixturesDir = Path.join(targetDir, "fixtures")
  try {
    Fs.mkdirSync(fixturesDir, { recursive: true })
    const doc = buildWorkflowDoc(bp)
    const files: string[] = []
    Fs.writeFileSync(Path.join(targetDir, "workflow.json"), JSON.stringify(doc, null, 2) + "\n")
    files.push("workflow.json")
    Fs.writeFileSync(Path.join(targetDir, "SKILL.md"), buildSkillMd(bp, doc))
    files.push("SKILL.md")
    Fs.writeFileSync(Path.join(targetDir, "schema.ts"), buildSchemaTs(bp))
    files.push("schema.ts")
    Fs.writeFileSync(Path.join(targetDir, "driver.ts"), buildDriverTs(bp))
    files.push("driver.ts")
    Fs.writeFileSync(Path.join(targetDir, "proof.ts"), buildProofTs(bp))
    files.push("proof.ts")
    Fs.writeFileSync(Path.join(targetDir, "circuit.json"), buildCircuitJson(bp))
    files.push("circuit.json")
    Fs.writeFileSync(Path.join(targetDir, "effect-program.ts"), buildEffectProgramTs(bp))
    files.push("effect-program.ts")
    Fs.writeFileSync(Path.join(targetDir, "aether-machine.ts"), buildAetherMachineTs(bp))
    files.push("aether-machine.ts")
    const fmap = fixtureMap(bp)
    for (const [key, fx] of Object.entries(fmap)) {
      Fs.writeFileSync(Path.join(fixturesDir, `${key}.vars.json`), JSON.stringify(fx.vars ?? {}, null, 2) + "\n")
      files.push(`fixtures/${key}.vars.json`)
    }
    if (bp.needsActivities) {
      Fs.writeFileSync(Path.join(targetDir, "activities.ts"), buildActivitiesSkeleton(bp))
      files.push("activities.ts")
    }
    return { ok: true, targetDir, files, workflow: doc }
  } catch (e: any) {
    return fail("EMIT_WRITE_FAILED", String(e?.message ?? e))
  }
}

const isDirect = typeof process.argv[1] === "string" && process.argv[1].endsWith("emit.ts")
if (isDirect) {
  const argPath = process.argv[2]
  if (!argPath) {
    console.error(JSON.stringify({ ok: false, error: "BLUEPRINT_PATH_MISSING", missing: "argv[2] (.json)" }))
    process.exit(2)
  }
  try {
    const raw = JSON.parse(Fs.readFileSync(argPath, "utf-8")) as any
    const inner = raw && typeof raw === "object" && raw.blueprint ? raw.blueprint : raw
    const roster = raw && Array.isArray(raw.kernels) ? raw.kernels[0] : null
    const bp: Blueprint = roster
      ? {
          ...roster.blueprint,
          name: roster.name ?? roster.blueprint?.name,
          description: roster.description ?? roster.blueprint?.description,
          kind: roster.kind,
          tier: roster.tier,
          caps: roster.caps,
          driver: roster.driver,
          skill: roster.skill ?? roster.blueprint?.skill
        }
      : inner
    const outcome = emitKernel(bp)
    if (!outcome.ok) {
      console.error(JSON.stringify(outcome))
      process.exit(2)
    }
    process.stdout.write(JSON.stringify(outcome.workflow))
  } catch (e: any) {
    console.error(JSON.stringify({ ok: false, error: "BLUEPRINT_READ_FAILED", missing: String(e?.message ?? e) }))
    process.exit(2)
  }
}

import { Effect, Clock, Context } from "effect"
import * as Fs from "node:fs"
import * as Path from "node:path"
import { decodeDoc, validateDoc } from "../core/schema"
import { JESL_TOKENS } from "../core/errors"
import { verifyChain } from "../core/journal"
import { runProgram, type RunContext, type NodeHandle } from "../core/executor"
import { Shell } from "../core/caps"
import { getRegisteredImplSync } from "../core/registry"
// Importing nodes/index triggers every node module's replaceStubSync registration —
// the registry is the SINGLE SOURCE OF TRUTH for kind→impl resolution. The CLI must
// resolve handles from the registry, never from a local kind map: a forked map is the
// mock-split defect (real impls on the test path, silent PASS-stubs on the live path).
import "../nodes/index"
import { helpText, type ParsedArgs } from "./args"
import { diagnose as diagnoseCard } from "../sdk/lsp"

export interface HandlerResult {
  code: number
  stdout: string
  stderr: string
}

const GENERATION_KINDS = new Set(["prompt", "shadow-agent", "subagent-dispatch", "generation"])

function formatJeslError(e: any): string {
  const code = e?.code ?? e?.message ?? String(e)
  const node = e?.node ?? "workflow"
  const field = e?.field ?? ""
  const actual = e?.actual ?? ""
  const remedy = e?.remedy ?? ""
  return `${code} node=${node} field=${field} actual=${actual} remedy=${remedy}`
}

async function readJsonFile(p: string): Promise<unknown> {
  const txt = await Fs.promises.readFile(p, "utf-8")
  return JSON.parse(txt)
}

function isKnownKindSync(kind: string): boolean {
  const known = new Set([
    "event-filter", "capture-engine", "machine", "gate", "oracle-gate", "circuit-breaker",
    "state-machine", "journal-sink", "triplet-writer", "sqlite-sink", "replay-source",
    "pipeline", "parallel", "retry-chain", "fallback-chain", "pause", "cron-trigger",
    "event-reactivate", "ratio-classifier", "synapse", "intent-classifier", "escalation-memory",
    "evidence-gate", "layer-loader", "math-eval", "oracle-discharge", "claim-gate", "config-lock",
    "workflow-machine", "mpse-discharge", "evidence-machine", "audit-registry",
    "shell-exec", "python-exec", "http-request", "file-io",
    "prompt", "shadow-agent", "subagent-dispatch", "generation"
  ])
  return known.has(kind)
}

function checkUnbracketed(doc: any): any | null {
  if (doc.meta?.tier !== 2) return null
  for (const n of doc.nodes) {
    const isGen = GENERATION_KINDS.has(n.type) || n.class === "generation"
    if (isGen) {
      const hasBracket = n.bracket != null && typeof n.bracket.contract === "string"
      if (!hasBracket) {
        const err: any = new Error(JESL_TOKENS.UNBRACKETED_GENERATION)
        err.code = JESL_TOKENS.UNBRACKETED_GENERATION
        err.node = n.id
        err.field = "bracket"
        err.expected = "{contract, repair≤2, confidenceFloor}"
        err.actual = "absent"
        err.remedy = "declare bracket.contract (output schema) — generation is never unbracketed"
        err._tag = "JeslUnbracketedGeneration"
        return err
      }
    }
  }
  return null
}

function buildNodeHandles(doc: any): { handles: Record<string, NodeHandle>, capsRequirements: Record<string, string[]>, boundCapsFor: (driver: string) => Set<string> } {
  const handles: Record<string, NodeHandle> = {}
  const capsReq: Record<string, string[]> = {}
  for (const n of doc.nodes) {
    const impl = getRegisteredImplSync(n.type)
    if (!impl) {
      // Unknown kind reaching handle-build = the schema validator's known-set drifted from
      // the registry. LOUD fail with the frozen token — a silent PASS-stub here is a lie.
      const err: any = new Error(JESL_TOKENS.UNKNOWN_NODE)
      err.code = JESL_TOKENS.UNKNOWN_NODE
      err.node = n.id
      err.field = "type"
      err.actual = n.type
      err.remedy = "use a kind from core/registry.ts ALL_KINDS"
      throw err
    }
    handles[n.id] = impl as unknown as NodeHandle
    capsReq[n.id] = (impl.requiredCaps ?? []) as string[]
  }
  const boundCapsFor = (driver: string): Set<string> => {
    if (driver === "cli") return new Set(["Shell", "Fs", "Http"])
    if (driver === "test") return new Set(["Shell", "Fs", "Http"])
    return new Set(["Shell", "Fs", "Http"])
  }
  return { handles, capsRequirements: capsReq, boundCapsFor }
}

function buildRunContext(doc: any, vars: Record<string, unknown>, driver: string): RunContext {
  const { handles, capsRequirements, boundCapsFor } = buildNodeHandles(doc)
  const runId = `wf-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  return {
    runId,
    doc,
    caps: Context.empty() as any,
    clock: Clock as any,
    budget: { startedAt: Date.now(), deadlineMs: 600000, maxNodesFiring: 15 },
    vars,
    nodeHandles: handles as any,
    boundCaps: boundCapsFor(driver) as any,
    capsRequirements: capsRequirements as any,
  } as unknown as RunContext
}

export function handleValidate(parsed: ParsedArgs): Effect.Effect<HandlerResult> {
  return Effect.gen(function* () {
    if (!parsed.docPath) {
      return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=workflow field=docPath actual=missing remedy=provide a doc path` }
    }
    const docPath = parsed.docPath!
    let raw: unknown
    try {
      raw = yield* Effect.tryPromise({ try: () => readJsonFile(docPath), catch: (e: any) => e })
    } catch (e: any) {
      const msg = e?.message ?? String(e)
      return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=workflow field=file actual=${msg} remedy=check file exists` }
    }
    const docEff = decodeDoc(raw).pipe(Effect.either)
    const docRes: any = yield* docEff
    if (docRes._tag === "Left") {
      const err: any = docRes.left
      const token = err?.code ?? JESL_TOKENS.UNKNOWN_NODE
      return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + token }
    }
    const doc: any = docRes.right ?? docRes.value ?? docRes
    const actualDoc = docRes.right ? docRes.right : (docRes.value ?? doc)
    const vEff = validateDoc(actualDoc, isKnownKindSync).pipe(Effect.either)
    const vRes: any = yield* vEff
    if (vRes._tag === "Left") {
      const err: any = vRes.left
      const token = err?.code ?? JESL_TOKENS.UNKNOWN_NODE
      return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + token }
    }
    const unbracketed = checkUnbracketed(actualDoc)
    if (unbracketed) {
      return { code: 2, stdout: "", stderr: formatJeslError(unbracketed) + "\n" + JESL_TOKENS.UNBRACKETED_GENERATION }
    }
    return { code: 0, stdout: "ok\n", stderr: "" }
  }).pipe(Effect.catchAllDefect((e: any) => Effect.succeed({ code: 2, stdout: "", stderr: formatJeslError(e) }))) as Effect.Effect<HandlerResult>
}

export function handleRun(parsed: ParsedArgs): Effect.Effect<HandlerResult> {
  return Effect.gen(function* () {
    if (!parsed.docPath) {
      return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=workflow field=docPath actual=missing remedy=provide doc path` }
    }
    const docPath = parsed.docPath!
    let raw: unknown
    try {
      raw = yield* Effect.tryPromise({ try: () => readJsonFile(docPath), catch: (e: any) => e })
    } catch (e: any) {
      const msg = e?.message ?? String(e)
      return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=workflow field=file actual=${msg} remedy=check file exists` }
    }
    const docRes: any = yield* decodeDoc(raw).pipe(Effect.either)
    if (docRes._tag === "Left") {
      const err: any = docRes.left
      return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + (err?.code ?? "") }
    }
    const doc: any = docRes.right ?? docRes.value ?? docRes
    const actualDoc: any = docRes.right ? docRes.right : (docRes.value ?? doc)
    const vRes: any = yield* validateDoc(actualDoc, isKnownKindSync).pipe(Effect.either)
    if (vRes._tag === "Left") {
      const err: any = vRes.left
      return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + (err?.code ?? "") }
    }
    const unbracketed = checkUnbracketed(actualDoc)
    if (unbracketed) {
      return { code: 2, stdout: "", stderr: formatJeslError(unbracketed) + "\n" + JESL_TOKENS.UNBRACKETED_GENERATION }
    }
    let vars: Record<string, unknown> = {}
    if (actualDoc.vars && typeof actualDoc.vars === "object") {
      vars = { ...vars, ...(actualDoc.vars as Record<string, unknown>) }
    }
    if (parsed.varsPath) {
      try {
        const vraw: any = yield* Effect.tryPromise({ try: () => readJsonFile(parsed.varsPath!), catch: (e: any) => e })
        if (vraw && typeof vraw === "object" && !Array.isArray(vraw)) {
          vars = { ...vars, ...(vraw as Record<string, unknown>) }
        } else {
          vars = { ...vars, value: vraw }
        }
      } catch (e: any) {
        const msg = e?.message ?? String(e)
        return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=workflow field=vars actual=${msg} remedy=check vars file` }
      }
    }
    const driver = parsed.driver ?? "cli"
    const ctx = buildRunContext(actualDoc, vars, driver)
    const driverLayer = driver === "test"
      ? (yield* Effect.tryPromise({ try: async () => {
          const mod: any = await import("../core/caps")
          return mod.InMemoryLive
        }, catch: (e) => e }).pipe(Effect.catchAll(() => Effect.succeed(Context.empty())))) as any
      : null
    let summary: any
    const runEff = runProgram(actualDoc, ctx).pipe(Effect.either)
    let runRes: any
    if (driver === "cli") {
      const cliMod: any = yield* Effect.tryPromise({ try: async () => await import("../drivers/cli-live"), catch: () => null }).pipe(Effect.catchAll(() => Effect.succeed(null)))
      if (cliMod && cliMod.CliLive) {
        runRes = yield* runEff.pipe(Effect.provide(cliMod.CliLive))
      } else {
        runRes = yield* runEff
      }
    } else {
      runRes = yield* runEff
      if (runRes._tag === "Left") {
        const err: any = runRes.left
        const token = err?.code ?? ""
        const isCapUnbound = String(token).includes("CAP-UNBOUND") || String(err?.message ?? "").includes("CAP-UNBOUND")
        if (isCapUnbound || token === JESL_TOKENS.CAP_UNBOUND) {
          return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + JESL_TOKENS.CAP_UNBOUND }
        }
        const isJesl = typeof token === "string" && token.startsWith("[JESL")
        if (isJesl) {
          return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + token }
        }
        return { code: 1, stdout: JSON.stringify({ verdict: "FAIL", error: formatJeslError(err), rows: [] }), stderr: formatJeslError(err) }
      }
      if (runRes._tag === "Left") {
        const err: any = runRes.left
        return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + (err?.code ?? "") }
      }
      summary = runRes._tag === "Right" ? runRes.right : runRes.value
      const verdict = (() => {
        const vals = Object.values(summary.results ?? {}) as any[]
        if (vals.length === 0) return "PASS"
        if (vals.some((r: any) => r.verdict === "FAIL")) return "FAIL"
        if (vals.some((r: any) => r.verdict === "INCONCLUSIVE")) return "INCONCLUSIVE"
        return "PASS"
      })()
      const out = {
        verdict,
        results: summary.results,
        batches: summary.batches,
        rows: summary.rows,
        journal: summary.rows
      }
      const stdout = JSON.stringify(out, null, 2)
      if (verdict === "FAIL") return { code: 1, stdout, stderr: "" }
      return { code: 0, stdout, stderr: "" }
    }
    if (runRes._tag === "Left") {
      const err: any = runRes.left
      const token = err?.code ?? ""
      const isCapUnbound = String(token).includes("CAP-UNBOUND") || String(err?.message ?? "").includes("CAP-UNBOUND")
      if (isCapUnbound || token === JESL_TOKENS.CAP_UNBOUND) {
        return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + JESL_TOKENS.CAP_UNBOUND }
      }
      const isJesl = typeof token === "string" && token.startsWith("[JESL")
      if (isJesl) {
        return { code: 2, stdout: "", stderr: formatJeslError(err) + "\n" + token }
      }
      return { code: 1, stdout: JSON.stringify({ verdict: "FAIL", error: formatJeslError(err), rows: [] }), stderr: formatJeslError(err) }
    }
    summary = runRes._tag === "Right" ? runRes.right : (runRes as any).value ?? runRes
    const verdict = (() => {
      const vals = Object.values(summary.results ?? {}) as any[]
      if (vals.length === 0) return "PASS"
      if (vals.some((r: any) => r.verdict === "FAIL")) return "FAIL"
      if (vals.some((r: any) => r.verdict === "INCONCLUSIVE")) return "INCONCLUSIVE"
      return "PASS"
    })()
    const out = {
      verdict,
      results: summary.results,
      batches: summary.batches,
      rows: summary.rows,
      journal: summary.rows
    }
    const stdout = JSON.stringify(out, null, 2)
    if (verdict === "FAIL") return { code: 1, stdout, stderr: "" }
    return { code: 0, stdout, stderr: "" }
  }).pipe(Effect.catchAllDefect((e: any) => {
    const token = e?.code ?? ""
    if (typeof token === "string" && token.startsWith("[JESL")) {
      const isCap = token === JESL_TOKENS.CAP_UNBOUND
      return Effect.succeed({ code: isCap ? 2 : 2, stdout: "", stderr: formatJeslError(e) + "\n" + token })
    }
    return Effect.succeed({ code: 2, stdout: "", stderr: formatJeslError(e) + "\n" + (token ?? "") })
  })) as Effect.Effect<HandlerResult>
}

export function handleDiagnose(parsed: ParsedArgs): Effect.Effect<HandlerResult> {
  return Effect.gen(function* () {
    if (!parsed.docPath) {
      return { code: 2, stdout: "", stderr: "error: missing doc path — usage: jesl diagnose <doc.json>" }
    }
    let txt: string
    try {
      txt = yield* Effect.tryPromise({ try: () => Fs.promises.readFile(parsed.docPath!, "utf-8"), catch: (e: any) => e })
    } catch (e: any) {
      const msg = e?.message ?? String(e)
      return { code: 2, stdout: "", stderr: `error: cannot read ${parsed.docPath}: ${msg}` }
    }
    const diags = diagnoseCard(txt)
    const esc = (s: unknown) => String(s ?? "").replace(/\|/g, "\\|").replace(/\n/g, " ")
    const lines = [
      "| severity | code | node | field | message | expected | actual | remedy |",
      "|---|---|---|---|---|---|---|---|"
    ]
    for (const d of diags) {
      lines.push(`| ${esc(d.severity)} | ${esc(d.code)} | ${esc(d.node)} | ${esc(d.field)} | ${esc(d.message)} | ${esc(d.expected)} | ${esc(d.actual)} | ${esc(d.remedy)} |`)
    }
    if (diags.length === 0) lines.push("| — | — | — | — | 0 diagnostics | — | — | — |")
    const hasError = diags.some((d) => d.severity === "Error" || String(d.severity).toLowerCase() === "error")
    return { code: hasError ? 1 : 0, stdout: lines.join("\n") + "\n", stderr: "" }
  }).pipe(Effect.catchAllDefect((e: any) => Effect.succeed({ code: 2, stdout: "", stderr: formatJeslError(e) }))) as Effect.Effect<HandlerResult>
}

export function handleReplay(parsed: ParsedArgs): Effect.Effect<HandlerResult> {
  return Effect.gen(function* () {
    const p = parsed.journalPath
    if (!p) return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=journal field=path actual=missing remedy=provide journal file` }
    let txt: string
    try {
      txt = yield* Effect.tryPromise({ try: () => Fs.promises.readFile(p, "utf-8"), catch: (e: any) => e })
    } catch (e: any) {
      const msg = e?.message ?? String(e)
      return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=journal field=file actual=${msg} remedy=check file` }
    }
    let rows: any[]
    try {
      const parsedJson = JSON.parse(txt)
      if (Array.isArray(parsedJson)) rows = parsedJson
      else if (parsedJson && Array.isArray(parsedJson.rows)) rows = parsedJson.rows
      else if (parsedJson && Array.isArray(parsedJson.journal)) rows = parsedJson.journal
      else rows = [parsedJson]
    } catch (e: any) {
      return { code: 2, stdout: "", stderr: `${JESL_TOKENS.UNKNOWN_NODE} node=journal field=parse actual=${e?.message ?? String(e)} remedy=valid JSON` }
    }
    let verified = verifyChain(rows as any)
    if (!verified) {
      const isFallback = rows.every((r: any) => typeof r.self === "string" && r.self.startsWith("self-"))
      if (isFallback) {
        let ok = true
        for (let i = 0; i < rows.length; i++) {
          const r: any = rows[i]
          const expectedPrev = i === 0 ? "genesis" : (rows[i-1] as any).self
          if (r.prev !== expectedPrev) { ok = false; break }
          if (r.seq !== i) { const runRows = rows.filter((x: any) => x.run === r.run); const idx = runRows.indexOf(r); if (r.seq !== idx) { ok = false; break } }
        }
        verified = ok
      }
    }
    const verdict = (() => {
      const verdictRows = rows.filter((r: any) => r.verdict)
      if (verdictRows.length === 0) return "PASS"
      if (verdictRows.some((r: any) => r.verdict === "FAIL")) return "FAIL"
      if (verdictRows.some((r: any) => r.verdict === "INCONCLUSIVE")) return "INCONCLUSIVE"
      return "PASS"
    })()
    const out = { verdict, verified, rows, count: rows.length }
    // Law 7 loud-fail: a replay of an unverifiable chain is a FAILURE signal — exit non-zero, never a silent zero.
    return { code: verified ? 0 : 1, stdout: JSON.stringify(out, null, 2), stderr: verified ? "" : "chain invalid" }
  }).pipe(Effect.catchAllDefect((e: any) => Effect.succeed({ code: 2, stdout: "", stderr: formatJeslError(e) }))) as Effect.Effect<HandlerResult>
}

export function dispatch(parsed: ParsedArgs): Effect.Effect<HandlerResult> {
  switch (parsed.command) {
    case "run": return handleRun(parsed)
    case "validate": return handleValidate(parsed)
    case "diagnose": return handleDiagnose(parsed)
    case "replay": return handleReplay(parsed)
    case "help": return Effect.succeed({ code: 0, stdout: helpText(), stderr: "" })
    default: return Effect.succeed({ code: 0, stdout: helpText(), stderr: "" })
  }
}

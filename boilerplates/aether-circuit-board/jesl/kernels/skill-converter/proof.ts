// kernels/skill-converter/proof.ts — THE SCRIPT-TEST (Instrument 1, bible Part 2).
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
import { extractSkill, skillToBlueprint, convertSkillFile } from "./convert"
import { emitKernel } from "../kernel-builder/emit"

const rows: Array<[string, string, string, string]> = []
const record = (name: string, expected: string, observed: string, pass: boolean) =>
  rows.push([name, expected, observed, pass ? "PASS" : "FAIL"])
const sandboxRoot = () => Fs.mkdtempSync(Path.join(Os.tmpdir(), "skill-converter-"))

const conformingMd = `---
name: proof-skill
description: a conforming skill for the script-test
---

## MISSION
Prove the converter end to end with a real extraction target.

## PROCEDURES
1. First deterministic step of the proof skill.
2. Second deterministic step of the proof skill.
3. Third deterministic step of the proof skill.

## CONTRACTS
- Inputs: none; the machine is self-sufficient.
- Outputs: the chain value 3 on channel result.
`

const main = Effect.gen(function* () {
  // ── EXTRACTION (deterministic parser, zero model) ──
  const ex = extractSkill(conformingMd)
  record("extract.ok", "ok=true, name=proof-skill, 3 steps",
    `ok=${ex.ok} ${ex.ok ? `name=${ex.skill.name} steps=${ex.skill.steps.length}` : ""}`,
    ex.ok && ex.skill.name === "proof-skill" && ex.skill.steps.length === 3)

  // ── SKILL → BLUEPRINT → EMITTED KERNEL (files read back from disk) ──
  const dir = sandboxRoot()
  const bp = skillToBlueprint((ex as any).skill)
  const outcome = emitKernel(bp, { targetRoot: dir })
  record("emit.ok", "ok=true", `ok=${outcome.ok}`, outcome.ok === true)
  const wfPath = Path.join(dir, "proof-skill", "workflow.json")
  const emitted = JSON.parse(Fs.readFileSync(wfPath, "utf-8"))
  const nodeIds = (emitted.nodes as any[]).map((n) => n.id).join(",")
  record("emit.shape", "seed,step-1..3,assert-chain,receipt,sink = 7 nodes",
    `${emitted.meta?.name}/${emitted.nodes?.length}: ${nodeIds}`,
    emitted.meta?.name === "proof-skill" && emitted.nodes?.length === 7 && nodeIds === "seed,step-1,step-2,step-3,assert-chain,receipt,sink")
  // The step chain carries REAL payloads: step-i emits value i (PIPED, not passthrough theater)
  const step2 = (emitted.nodes as any[]).find((n) => n.id === "step-2")
  const step2Val = (step2?.config?.steps as any[])?.[0]?.value
  record("step payload", "step-2 emits value 2", String(step2Val), step2Val === 2)
  const skillMd = Fs.readFileSync(Path.join(dir, "proof-skill", "SKILL.md"), "utf-8")
  record("SKILL.md carries CONTRACTS content", "contains the refusals line",
    String(skillMd.includes("Refusals: a malformed payload refuses loud") || skillMd.includes("Inputs: none")),
    skillMd.includes("Inputs: none"))

  // ── THE RECURSIVE PROOF: cast the EMITTED machine through the REAL executor ──
  const summary: any = yield* Effect.either(runProgram(emitted as any, buildCtx(emitted)))
  const ran = summary._tag === "Right" ? summary.right : null
  const verdict = ran?.results ? (Object.values(ran.results).some((r: any) => r.verdict === "FAIL") ? "FAIL"
    : Object.values(ran.results).some((r: any) => r.verdict === "INCONCLUSIVE") ? "INCONCLUSIVE" : "PASS") : "NO-RUN"
  record("recursive cast", "PASS", String(verdict), verdict === "PASS")
  const patterns = ran ? Object.values(ran.results).map((r: any) => r.evidence?.pattern ?? "") : []
  const realCount = patterns.filter((p: string) => p !== "executor.invoke").length
  record("child evidence real", "7 real patterns, 0 executor.invoke", `${patterns.join(",")} (real=${realCount})`, realCount === 7)
  const chainOk = ran ? verifyChain(ran.rows as any) : false
  record("journal chain verifies", "true", String(chainOk), chainOk === true)

  // ── ADVERSARIAL: every refusal names its cause, NOTHING is written ──
  const adversarial: Array<[string, string, string]> = [
    ["refusal.missing-name", conformingMd.replace(/^name:.*$/m, ""), "SKILL_NAME_MISSING"],
    ["refusal.bad-name", conformingMd.replace("proof-skill", "Bad_Name!"), "SKILL_NAME_INVALID"],
    ["refusal.missing-mission", conformingMd.replace("## MISSION", "## PURPOSE"), "SKILL_SECTION_MISSING"],
    ["refusal.missing-contracts", conformingMd.replace("## CONTRACTS", "## GUARANTEES"), "SKILL_SECTION_MISSING"],
    ["refusal.no-steps", conformingMd.replace(/^\s*\d+\.\s+.*$/gm, "unnumbered prose line"), "SKILL_NO_STEPS"],
    ["refusal.empty-doc", "", "SKILL_EMPTY"]
  ]
  for (const [name, hostile, expectedError] of adversarial) {
    const res = extractSkill(hostile)
    record(name, expectedError, `${res.ok ? "ok" : res.error}:${res.ok ? "" : res.missing}`,
      !res.ok && res.error === expectedError)
  }
  // The FILE path: missing section refuses AND the emitted dir stays absent.
  const hdir = sandboxRoot()
  const badMd = Path.join(hdir, "bad.md")
  Fs.writeFileSync(badMd, conformingMd.replace("## CONTRACTS", "## GUARANTEES"))
  const fres = convertSkillFile(badMd, { targetRoot: Path.join(hdir, "out") })
  const nothingBuilt = !Fs.existsSync(Path.join(hdir, "out", "proof-skill"))
  record("refusal.file-path-no-machine", "SKILL_SECTION_MISSING + no machine dir",
    `${fres.ok ? "ok" : (fres as any).error} + absent=${nothingBuilt}`,
    !fres.ok && (fres as any).error === "SKILL_SECTION_MISSING" && nothingBuilt)

  // ── CLEANUP ──
  Fs.rmSync(dir, { recursive: true, force: true })
  Fs.rmSync(hdir, { recursive: true, force: true })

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

Effect.runPromise(main as any).then(
  () => process.exit(0),
  (e) => { console.error("PROOF DEFECT:", String(e?.message ?? e)); process.exit(1) }
)

// SKILL CONVERTER — convert.ts: PATH B domain logic (operator-locked 2026-09-05).
// Skill .md (tier-1 constrained format) → Blueprint → kernels/<name>/ via the
// BUILDER's emitKernel core (validation + emission + refusal vocabulary reused —
// the emit+validate tail is shared, never duplicated).
//
// The CENTRALIZED SECTION CONTRACT (byte-exact headers):
//   frontmatter `name: <slug>`  → the kernel name (REQUIRED)
//   ## MISSION                  → meta.description (REQUIRED, non-empty)
//   ## PROCEDURES               → numbered steps (REQUIRED, >=1) → one pipeline
//                                 node per step, value-chained 1..N
//   ## CONTRACTS                → machine-checkable contracts (REQUIRED, non-empty)
//                                 → the emitted SKILL.md + the chain gate
// Missing/empty section → structured refusal naming it. NEVER a garbage machine.
// No [JESL …] strings here (the 8 frozen tokens are runtime vocabulary).
import * as Fs from "node:fs"
import { emitKernel, type Blueprint } from "../kernel-builder/emit"

export interface ExtractedSkill {
  readonly name: string
  readonly mission: string
  readonly steps: ReadonlyArray<string>
  readonly contracts: string
}

export type ExtractResult = { ok: true; skill: ExtractedSkill } | { ok: false; error: string; missing: string }

const NAME_RE = /^[a-z0-9][a-z0-9-]*$/

function sectionOf(md: string, header: string): { ok: true; body: string } | { ok: false; missing: string } {
  // Byte-exact header match at line start; body = lines until the next `## ` or EOF.
  const lines = md.split(/\r?\n/)
  const start = lines.findIndex((l) => l.trim() === header)
  if (start === -1) return { ok: false, missing: header }
  const body: string[] = []
  for (let i = start + 1; i < lines.length; i++) {
    if (lines[i]!.trim().startsWith("## ")) break
    body.push(lines[i]!)
  }
  return { ok: true, body: body.join("\n").trim() }
}

/** Deterministic, zero-model extraction per the section contract. */
export function extractSkill(md: string): ExtractResult {
  if (typeof md !== "string" || md.trim().length === 0) {
    return { ok: false, error: "SKILL_EMPTY", missing: "the skill document" }
  }
  const nameMatch = md.match(/^name:\s*(.+)$/m)
  const rawName = nameMatch?.[1]?.trim() ?? ""
  if (!rawName) return { ok: false, error: "SKILL_NAME_MISSING", missing: "frontmatter name:" }
  if (!NAME_RE.test(rawName)) return { ok: false, error: "SKILL_NAME_INVALID", missing: `frontmatter name: '${rawName}' (slug required)` }
  const mission = sectionOf(md, "## MISSION")
  if (!mission.ok) return { ok: false, error: "SKILL_SECTION_MISSING", missing: mission.missing }
  if (mission.body.length === 0) return { ok: false, error: "SKILL_SECTION_EMPTY", missing: "## MISSION" }
  const procedures = sectionOf(md, "## PROCEDURES")
  if (!procedures.ok) return { ok: false, error: "SKILL_SECTION_MISSING", missing: procedures.missing }
  const steps = procedures.body
    .split(/\r?\n/)
    .map((l) => l.match(/^\s*\d+\.\s+(.*)$/)?.[1]?.trim() ?? "")
    .filter((s) => s.length > 0)
  if (steps.length === 0) return { ok: false, error: "SKILL_NO_STEPS", missing: "## PROCEDURES (numbered steps)" }
  const contracts = sectionOf(md, "## CONTRACTS")
  if (!contracts.ok) return { ok: false, error: "SKILL_SECTION_MISSING", missing: contracts.missing }
  if (contracts.body.length === 0) return { ok: false, error: "SKILL_SECTION_EMPTY", missing: "## CONTRACTS" }
  return { ok: true, skill: { name: rawName, mission: mission.body, steps, contracts: contracts.body } }
}

/** Skill → Blueprint: one pipeline node per procedure step, value-chained 1..N;
 *  a gate asserts the chain completed (N reached); receipt + sink close the machine. */
export function skillToBlueprint(skill: ExtractedSkill): Blueprint {
  const stepNodes = skill.steps.map((text, i) => ({
    id: `step-${i + 1}`,
    kind: "pipeline",
    config: { steps: [{ value: i + 1 }], note: `PROCEDURE STEP ${i + 1}: ${text.slice(0, 160)}` }
  }))
  const n = skill.steps.length
  const nodes: Blueprint["nodes"] = [
    { id: "seed", kind: "gate" },
    ...stepNodes,
    { id: "assert-chain", kind: "gate", config: { asserts: [{ path: "$.result", op: "eq", value: n }] } },
    { id: "receipt", kind: "triplet-writer", config: { triplet: { pattern: `skill/${skill.name}.converted`, state: "PASS", anchor: `skill:${skill.name}:${n}-steps` } } },
    { id: "sink", kind: "journal-sink" }
  ]
  const edges: Array<{ from: string; to: string; via: string }> = [{ from: "seed", to: "step-1", via: "seed" }]
  for (let i = 1; i < n; i++) edges.push({ from: `step-${i}`, to: `step-${i + 1}`, via: "result" })
  edges.push({ from: `step-${n}`, to: "assert-chain", via: "result" })
  edges.push({ from: "assert-chain", to: "receipt", via: "gate" })
  edges.push({ from: "receipt", to: "sink", via: "data" })
  const whenSentence = skill.mission.split(/(?<=[.!?])\s/)[0] ?? skill.mission
  return {
    name: skill.name,
    description: `E2E machine converted from skill '${skill.name}': ${skill.mission.slice(0, 180)}`,
    nodes,
    edges,
    fixtures: { golden: { vars: { note: "converted skill executes its step chain" }, expect: "PASS" } },
    needsActivities: false,
    vars: {},
    skill: {
      inputs: "any vars | pass through the step chain | no | the machine is self-sufficient until the operator fills step logic",
      outputs: `result | number | the last procedure step index (${n}) on channel \`result\``,
      when: whenSentence,
      contracts: skill.contracts
    }
  }
}

/** Convert a skill FILE into an emitted kernel. Returns the outcome; NEVER throws. */
export function convertSkillFile(path: string, opts?: { targetRoot?: string }) {
  let md: string
  try {
    md = Fs.readFileSync(path, "utf-8")
  } catch (e: any) {
    return { ok: false as const, error: "SKILL_READ_FAILED", missing: String(e?.message ?? e) }
  }
  const extracted = extractSkill(md)
  if (!extracted.ok) return extracted
  return emitKernel(skillToBlueprint(extracted.skill), opts)
}

// --- CLI entry: `bun run kernels/skill-converter/convert.ts <skill.md>` ---
const isDirect = typeof process.argv[1] === "string" && process.argv[1].endsWith("convert.ts")
if (isDirect) {
  const argPath = process.argv[2]
  if (!argPath) {
    console.error(JSON.stringify({ ok: false, error: "SKILL_PATH_MISSING", missing: "argv[2] (.md)" }))
    process.exit(2)
  }
  const outcome = convertSkillFile(argPath)
  if (!outcome.ok) {
    console.error(JSON.stringify(outcome))
    process.exit(2)
  }
  // STDOUT CARRIER: the emitted workflow doc — nothing else — for the card's
  // workflow-machine (workflowKey: "stdout"), identical to the builder's tail.
  process.stdout.write(JSON.stringify((outcome as any).workflow))
}

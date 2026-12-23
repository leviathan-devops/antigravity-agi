#!/usr/bin/env bun
/**
 * EpochSeal v6.3 — Official MiMo-Code Memory OS CLI (46/46 Unmodified Upstream Core).
 *
 * Strictly emits single-line JSON on stdout:
 *   exit 0 -> OK
 *   exit 2 -> domain refusal token (PATH_GUARD_VIOLATION, WRITE_GATE_REFUSED, SUBAGENT_PROGRESS_INCOMPLETE)
 *   exit 1 -> internal error
 *
 * Zero single-line CLI print scripting; zero regex engine substitutes; zero silent exception swallows.
 */
import * as fs from "fs"
import * as path from "path"
import * as os from "os"
import { Effect } from "effect"

import { Token } from "./util"
import { validateProgress, validateSnapshot } from "./session/checkpoint-validator"
import { assertAgentWriteSandbox, assertMemoryWriteAllowed } from "./tool/memory-path-guard"
import { isMemoryWriteEnabled } from "./memory/write-gate"
import { resolveProjectId } from "./memory/paths"
import { SessionCheckpoint } from "./session/checkpoint"
import { defaultThresholdsFor, resolveThresholds } from "./session/prune"
import { serializeTrajectoryMessages } from "./session/trajectory"
import {
  AUTO_DREAM_TITLE,
  AUTO_DISTILL_TITLE,
  DREAM_TASK,
  DISTILL_TASK,
  shouldAutoDream,
  shouldAutoDistill,
} from "./session/auto-dream"
import { checkpointPath, memoryPath, notesPath, progressPath } from "./session/checkpoint-paths"
import { SubagentProgressCheckerPlugin } from "./plugin/subagent-progress-checker"
import {
  openMemoryDb,
  reconcileMemoryDb,
  searchMemoryService,
  ingestTranscriptToHistoryDb,
  queryHistoryService,
  loadVerbatimToolDescriptions,
  loadSubagentActorClause,
  ensureSessionTemplatesSync,
  getCheckpointWatermark,
  advanceCheckpointWatermark,
  atomicWriteFileSync,
  NOTES_TEMPLATE,
} from "./sqlite-driver"
import { setMemoryRoot, resolveMimoDataDir } from "./host-shim/global"
import { Config, setActiveProject, setActiveSession, loadTdaiIdentity } from "./host-shim/config"
import { Database, MessageV2, resolveTrajectoryDbPath, eq } from "./host-shim/storage"
import { SessionTable, TaskTable, SessionID, ProjectID } from "./host-shim/schemas"
import {
  openAcpSubagentSession,
  getLastAcpRunTelemetry,
  setPendingStage1Context,
  recordExternalAcpActorStart,
  recordExternalAcpActorFinish,
} from "./host-shim/actor-spawn"
import {
  createProductionEventBus,
  buildMemoryEventEnvelope,
  computeSha16,
} from "./memory-event-bus"
import { writeGraceFallback2888 } from "./grace-fallback-2888"
import PROMPT_CHECKPOINT_WRITER_VERBATIM from "./agent/prompt/checkpoint-writer.txt"
import PROMPT_DREAM_VERBATIM from "./agent/prompt/dream.txt"
import PROMPT_DISTILL_VERBATIM from "./agent/prompt/distill.txt"

export function canonicalProjectSlug(raw: string): string {
  const slug = String(raw || "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "")
  return slug || "default"
}

function resolveRealOrParent(targetPath: string): string {
  const abs = path.resolve(targetPath)
  if (fs.existsSync(abs)) {
    return fs.realpathSync(abs)
  }
  const parent = path.dirname(abs)
  if (fs.existsSync(parent)) {
    return path.join(fs.realpathSync(parent), path.basename(abs))
  }
  return abs
}

function getProtectedSessionGuardReason(targetPath: string, memoryRoot: string, convId: string, agentName: string): string | null {
  const realRoot = resolveRealOrParent(memoryRoot)
  const realTarget = resolveRealOrParent(targetPath)
  const rel = path.relative(realRoot, realTarget).replace(/\\/g, "/")
  if (rel.startsWith("..") || path.isAbsolute(rel)) return null
  if (rel === "" && agentName !== "checkpoint-writer") {
    return `Target ${targetPath} is the protected epoch-markdown root directory; direct agent writes are blocked.`
  }
  if (/^sessions\/[^/]+\/durable-facts\.md$/i.test(rel)) {
    if (agentName !== "checkpoint-writer") {
      return `Target ${targetPath} is append-only durable-facts.md reserved for checkpoint-writer; direct agent writes are blocked.`
    }
    return "ALLOW_CHECKPOINT_WRITER"
  }
  if (/^sessions\/[^/]+\/(?:checkpoint(?:\.invalid|-[^/]+)?\.md|\.raw-extract-trace\.jsonl)$/i.test(rel)) {
    if (agentName !== "checkpoint-writer") {
      return `Target ${targetPath} (${rel}) is reserved for checkpoint-writer; direct agent writes are blocked.`
    }
    return "ALLOW_CHECKPOINT_WRITER"
  }
  if (/^\.db\//i.test(rel)) {
    if (agentName !== "checkpoint-writer") {
      return `Target ${targetPath} (${rel}) is internal FTS SQLite state; direct agent writes are blocked.`
    }
    return "ALLOW_CHECKPOINT_WRITER"
  }
  const sessMatch = rel.match(/^sessions\/([^/]+)\//i)
  if (sessMatch && convId && agentName !== "checkpoint-writer" && sessMatch[1] !== convId) {
    return `Target ${targetPath} belongs to foreign session '${sessMatch[1]}' (active convId='${convId}'); cross-session memory writes are blocked.`
  }
  return null
}

const VALUE_TAKING_FLAGS = new Set([
  "query",
  "conv",
  "session",
  "project",
  "domain",
  "root",
  "scope",
  "scope-id",
  "type",
  "limit",
  "mode",
  "tool",
  "message-id",
  "part-id",
  "before",
  "after",
  "offset",
  "length",
  "max-bytes",
  "budget-chars",
  "target",
  "agent",
  "worktree",
  "task-id",
  "task",
  "transcript",
  "curated-json",
  "stage1-json",
  "threshold",
  "max-tokens",
  "window-size",
  "current-tokens",
  "cc-root",
  "text",
  "turn",
  "summary",
  "role",
  "path",
  "tdai-url",
])

function parseFlags(argv: string[]): { cmd: string; flags: Record<string, string | boolean> } {
  const cmd = argv[0] ?? ""
  const flags: Record<string, string | boolean> = {}
  for (let i = 1; i < argv.length; i++) {
    const token = argv[i]
    if (!token.startsWith("--")) continue
    const eqIdx = token.indexOf("=")
    if (eqIdx > 2) {
      flags[token.slice(2, eqIdx)] = token.slice(eqIdx + 1)
    } else {
      const key = token.slice(2)
      const next = argv[i + 1]
      if (next !== undefined && (VALUE_TAKING_FLAGS.has(key) || !next.startsWith("--"))) {
        flags[key] = next
        i++
      } else {
        flags[key] = true
      }
    }
  }
  return { cmd, flags }
}

function flagStr(flags: Record<string, string | boolean>, key: string, fallback = ""): string {
  const v = flags[key]
  return typeof v === "string" ? v : fallback
}

function flagNum(flags: Record<string, string | boolean>, key: string, fallback: number): number {
  const v = flags[key]
  if (typeof v === "string" && v.trim() !== "") {
    const n = Number(v)
    if (Number.isFinite(n)) return n
  }
  return fallback
}

function flagBool(flags: Record<string, string | boolean>, key: string, fallback = false): boolean {
  const v = flags[key]
  if (typeof v === "boolean") return v
  if (typeof v === "string") return ["1", "true", "yes"].includes(v.toLowerCase())
  return fallback
}

function defaultMemoryRoot(): string {
  const envRoot = (process.env.AGY_EPOCH_MARKDOWN_ROOT || "").trim()
  if (envRoot) return path.resolve(envRoot)
  return path.join(os.homedir(), ".gemini", "config", "state", "epoch-markdown")
}

function migrateLegacyProjectMemorySync(projectDir: string): string {
  const upper = path.join(projectDir, "MEMORY.md")
  const lower = path.join(projectDir, "memory.md")
  if (!fs.existsSync(upper) && fs.existsSync(lower)) {
    fs.renameSync(lower, upper)
  }
  return upper
}

function extractH2Headers(text: string): string[] {
  return [...text.matchAll(/^## .+$/gm)].map((m) => m[0].trim())
}

function extractSeePointers(text: string): string[] {
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => /^- See \S+\.md \(\d+/.test(l))
}

function trimSectionLinesToBudget(
  header: string,
  bodyLines: string[],
  budgetBytes: number,
  preferTail: boolean,
): string {
  const cleanBody = bodyLines.filter((ln, idx, arr) => {
    const t = ln.trim()
    if (!t) return idx > 0 && arr[idx - 1].trim().length > 0
    return true
  })
  while (cleanBody.length > 0 && !cleanBody[0].trim()) cleanBody.shift()
  while (cleanBody.length > 0 && !cleanBody[cleanBody.length - 1].trim()) cleanBody.pop()
  if (cleanBody.length === 0) return ""

  const full = `${header}\n${cleanBody.join("\n")}`
  if (Buffer.byteLength(full, "utf-8") <= budgetBytes) return full

  const headerBytes = Buffer.byteLength(header + "\n", "utf-8")
  const avail = budgetBytes - headerBytes
  if (avail <= 24) return ""

  if (preferTail) {
    // Keep newest user inputs / entries from the end, preserving File: line if present
    const keptRev: string[] = []
    let used = 0
    const fileLine = cleanBody[0]?.startsWith("File:") ? cleanBody[0] : ""
    const fileBytes = fileLine ? Buffer.byteLength(fileLine + "\n", "utf-8") : 0
    const bodyStart = fileLine ? 1 : 0
    const tailAvail = Math.max(0, avail - fileBytes)
    for (let i = cleanBody.length - 1; i >= bodyStart; i--) {
      const ln = cleanBody[i]
      if (!ln.trim() && keptRev.length === 0) continue
      const b = Buffer.byteLength(ln + "\n", "utf-8")
      if (used + b <= tailAvail) {
        keptRev.push(ln)
        used += b
      } else if (keptRev.length === 0 && tailAvail > 32) {
        // Single very long verbatim line -> slice tail preserving valid UTF-8
        const buf = Buffer.from(ln, "utf-8")
        const slice = buf.subarray(Math.max(0, buf.length - (tailAvail - 4))).toString("utf-8")
        keptRev.push("…" + slice)
        break
      } else {
        break
      }
    }
    const kept = keptRev.reverse()
    if (fileLine) kept.unshift(fileLine)
    const nonEmpty = kept.filter((l) => l.trim().length > 0 && l.trim() !== "<USER_REQUEST>" && l.trim() !== "</USER_REQUEST>")
    if (nonEmpty.length === 0) return ""
    return `${header}\n${kept.join("\n").trim()}`
  }

  // BUG-18: For `# Session checkpoint` with `## §1..§11` subsections, allocate budget across
  // ALL non-empty subsections proportionally so a large `§5 Current work` NEVER starves
  // `§7 Discovered knowledge`, `§8 Errors and fixes`, `§9 Live resources`, or `§10 Design decisions` to 0 lines!
  if (header === "# Session checkpoint" && cleanBody.some((ln) => ln.trim().startsWith("## "))) {
    const pre: string[] = []
    const subs: Array<{ heading: string; lines: string[] }> = []
    for (const ln of cleanBody) {
      if (ln.trim().startsWith("## ")) {
        subs.push({ heading: ln.trim(), lines: [] })
      } else if (subs.length === 0) {
        pre.push(ln)
      } else {
        subs[subs.length - 1].lines.push(ln)
      }
    }
    const keptPre = pre.filter((l) => l.trim().length > 0)
    const preBytes = keptPre.reduce((a, l) => a + Buffer.byteLength(l + "\n", "utf-8"), 0)
    let subBudget = Math.max(200, avail - preBytes)

    // Prioritize §1..§4 verbatim-first, then distribute proportionally across §5..§11 keeping newest items & `- See` pointers
    const subWeight = (h: string): { share: number; minFloor: number; keepTail: boolean } => {
      if (/^## §1\b/.test(h)) return { share: 0.12, minFloor: 140, keepTail: false }
      if (/^## §2\b/.test(h)) return { share: 0.12, minFloor: 140, keepTail: false }
      if (/^## §3\b/.test(h)) return { share: 0.08, minFloor: 100, keepTail: false }
      if (/^## §4\b/.test(h)) return { share: 0.10, minFloor: 120, keepTail: false }
      if (/^## §5\b/.test(h)) return { share: 0.18, minFloor: 200, keepTail: true }
      if (/^## §6\b/.test(h)) return { share: 0.07, minFloor: 100, keepTail: true }
      if (/^## §7\b/.test(h)) return { share: 0.10, minFloor: 140, keepTail: true }
      if (/^## §8\b/.test(h)) return { share: 0.10, minFloor: 140, keepTail: true }
      if (/^## §9\b/.test(h)) return { share: 0.07, minFloor: 100, keepTail: false }
      if (/^## §10\b/.test(h)) return { share: 0.10, minFloor: 140, keepTail: true }
      return { share: 0.06, minFloor: 100, keepTail: true }
    }

    const trimSub = (sub: { heading: string; lines: string[] }, cap: number, keepTail: boolean): string => {
      const nonEmpty = sub.lines.filter((l) => l.trim().length > 0)
      const fullSub = nonEmpty.length > 0 ? `${sub.heading}\n${nonEmpty.join("\n")}` : sub.heading
      if (Buffer.byteLength(fullSub, "utf-8") <= cap) return fullSub
      const hBytes = Buffer.byteLength(sub.heading + "\n", "utf-8")
      let left = Math.max(0, cap - hBytes)
      if (left <= 16 || nonEmpty.length === 0) return sub.heading

      // Always keep `- See <shard>.md` pointers first
      const seeIdxs = new Set<number>()
      for (let i = 0; i < nonEmpty.length; i++) {
        if (/^- See \S+\.md \(\d+/.test(nonEmpty[i].trim())) seeIdxs.add(i)
      }
      const chosenIdxs = new Set<number>()
      for (const idx of seeIdxs) {
        const b = Buffer.byteLength(nonEmpty[idx] + "\n", "utf-8")
        if (b <= left) {
          chosenIdxs.add(idx)
          left -= b
        }
      }
      const order: number[] = []
      if (keepTail) {
        for (let i = nonEmpty.length - 1; i >= 0; i--) order.push(i)
      } else {
        for (let i = 0; i < nonEmpty.length; i++) order.push(i)
      }
      let pickedAnyContent = false
      for (const idx of order) {
        if (chosenIdxs.has(idx)) continue
        const ln = nonEmpty[idx]
        if (ln.trim().startsWith("### ") && !pickedAnyContent && keepTail) continue
        const b = Buffer.byteLength(ln + "\n", "utf-8")
        if (b <= left) {
          chosenIdxs.add(idx)
          left -= b
          if (!ln.trim().startsWith("### ")) pickedAnyContent = true
        } else if (!pickedAnyContent && left > 40 && !ln.trim().startsWith("### ")) {
          const buf = Buffer.from(ln, "utf-8")
          nonEmpty[idx] = buf.subarray(0, left - 4).toString("utf-8").trimEnd() + "…"
          chosenIdxs.add(idx)
          left = 0
          pickedAnyContent = true
          break
        }
      }
      const outLines = nonEmpty.filter((_, idx) => chosenIdxs.has(idx))
      return outLines.length > 0 ? `${sub.heading}\n${outLines.join("\n")}` : sub.heading
    }

    // Water-filling allocation: compact subsections keep exact naturalBytes; all remaining
    // budget flows proportionally by weight to needy subsections (using 100% of subBudget).
    const renderedSubs: string[] = new Array(subs.length).fill("")
    const weights = subs.map((s) => subWeight(s.heading))
    const naturalBytes = subs.map((s) => {
      const ne = s.lines.filter((l) => l.trim().length > 0)
      return Buffer.byteLength((ne.length ? `${s.heading}\n${ne.join("\n")}` : s.heading) + "\n", "utf-8")
    })
    const caps = new Array<number>(subs.length).fill(0)
    const active = new Set<number>(subs.map((_, i) => i))
    let pool = subBudget
    while (active.size > 0 && pool > 0) {
      const wSum = [...active].reduce((a, i) => a + weights[i].share, 0) || active.size
      let settledAny = false
      for (const i of [...active]) {
        const shareCap = Math.max(weights[i].minFloor, Math.floor((pool * weights[i].share) / wSum))
        if (naturalBytes[i] <= shareCap) {
          caps[i] = naturalBytes[i]
          pool -= naturalBytes[i]
          active.delete(i)
          settledAny = true
        }
      }
      if (!settledAny) {
        const remSum = [...active].reduce((a, i) => a + weights[i].share, 0) || active.size
        for (const i of active) {
          caps[i] = Math.max(weights[i].minFloor, Math.floor((pool * weights[i].share) / remSum))
        }
        break
      }
    }
    const sumCaps = caps.reduce((a, b) => a + b, 0)
    const scale = sumCaps > subBudget ? subBudget / sumCaps : 1
    for (let i = 0; i < subs.length; i++) {
      renderedSubs[i] = trimSub(subs[i], Math.max(48, Math.floor(caps[i] * scale)), weights[i].keepTail)
    }
    const assembled = [...keptPre, ...renderedSubs].join("\n").replace(/\n{3,}/g, "\n\n").trim()
    return assembled ? `${header}\n${assembled}` : ""
  }

  // Structural head-first preservation: keep Topic:, ## headings, - See pointers, and newest bullet
  // (plus File: when budget permits, without letting a long File: path evict real durable bullets!)
  const mustKeep = new Set<number>()
  let lastBulletIdx = -1
  let fileLineIdx = -1
  for (let i = 0; i < cleanBody.length; i++) {
    const t = cleanBody[i].trim()
    if (t.startsWith("File:")) {
      fileLineIdx = i
    } else if (t.startsWith("Topic:") || t.startsWith("## ") || /^- See \S+\.md \(\d+/.test(t)) {
      mustKeep.add(i)
    } else if (t.startsWith("- ") && !/^- See \S+\.md/.test(t)) {
      lastBulletIdx = i
    }
  }
  if (lastBulletIdx >= 0) mustKeep.add(lastBulletIdx)
  if (fileLineIdx >= 0) {
    const coreBytes = cleanBody
      .filter((_, i) => mustKeep.has(i))
      .reduce((acc, l) => acc + Buffer.byteLength(l + "\n", "utf-8"), 0)
    const fileBytes = Buffer.byteLength(cleanBody[fileLineIdx] + "\n", "utf-8")
    if (coreBytes + fileBytes <= avail) {
      mustKeep.add(fileLineIdx)
    }
  }

  const mandatoryBytes = cleanBody
    .filter((_, i) => mustKeep.has(i))
    .reduce((acc, l) => acc + Buffer.byteLength(l + "\n", "utf-8"), 0)

  const chosen: string[] = []
  let used = 0
  if (mandatoryBytes >= avail) {
    for (let i = 0; i < cleanBody.length; i++) {
      if (!mustKeep.has(i)) continue
      const b = Buffer.byteLength(cleanBody[i] + "\n", "utf-8")
      if (used + b > avail) {
        if (i === lastBulletIdx && avail - used > 36) {
          const buf = Buffer.from(cleanBody[i], "utf-8")
          chosen.push(buf.subarray(0, avail - used - 2).toString("utf-8").trimEnd() + "…")
          used = avail
        }
        continue
      }
      chosen.push(cleanBody[i])
      used += b
    }
  } else {
    let spare = avail - mandatoryBytes
    for (let i = 0; i < cleanBody.length; i++) {
      const ln = cleanBody[i]
      const b = Buffer.byteLength(ln + "\n", "utf-8")
      if (mustKeep.has(i)) {
        chosen.push(ln)
        used += b
      } else if (b <= spare) {
        chosen.push(ln)
        used += b
        spare -= b
      }
    }
  }
  const rendered = chosen.join("\n").replace(/\n{3,}/g, "\n\n").trim()
  if (!rendered) return ""
  return `${header}\n${rendered}`
}

function trimUtf8PreservingStructure(text: string, maxBytes: number, spilledPath: string): string {
  if (Buffer.byteLength(text, "utf-8") <= maxBytes) return text

  const footer = `\n\n[HOOK_STDOUT_SPILLED_TO_FILE] Full bundle persisted at: ${spilledPath}`
  const footerBytes = Buffer.byteLength(footer, "utf-8")
  const budgetBytes = Math.max(256, maxBytes - footerBytes)

  // Separate trailing seam framing / reminder so it never gets glued into `# Memory keys index`
  let mainText = text
  let seamTail = ""
  const seamIdx = text.lastIndexOf("\nThis session is continued from a checkpoint.")
  if (seamIdx > 0) {
    mainText = text.slice(0, seamIdx)
    seamTail = text.slice(seamIdx).trim()
  }

  // Strip verbose italic template helper lines first
  const rawLines = mainText.split("\n").filter((ln) => {
    const t = ln.trim()
    return !(t.startsWith("_") && t.endsWith("_") && t.length > 16)
  })

  // Partition into preamble + top-level `# <Section>` blocks
  const preambleLines: string[] = []
  const sections: Array<{ header: string; lines: string[] }> = []
  for (const ln of rawLines) {
    if (ln.startsWith("# ")) {
      sections.push({ header: ln.trim(), lines: [] })
    } else if (sections.length === 0) {
      preambleLines.push(ln)
    } else {
      sections[sections.length - 1].lines.push(ln)
    }
  }

  const preamble = preambleLines.join("\n").replace(/\n{3,}/g, "\n\n").trim()
  const includePreamble = preamble && budgetBytes >= 1800
  const preambleBytes = includePreamble ? Buffer.byteLength(preamble + "\n\n", "utf-8") : 0
  const remainingBudget = Math.max(200, budgetBytes - preambleBytes)

  // Proportional guaranteed allocations so `# Session checkpoint` never starves
  // `# Recent user input (verbatim)`, `# Project durable knowledge`, or `# Session notes`.
  const weightFor = (hdr: string): { share: number; minFloor: number; preferTail: boolean } => {
    if (hdr === "# Recent user input (verbatim)") return { share: 0.22, minFloor: 240, preferTail: true }
    if (hdr === "# Project durable knowledge") return { share: 0.28, minFloor: 360, preferTail: false }
    if (hdr === "# Tasks ledger") return { share: 0.06, minFloor: 64, preferTail: false }
    if (hdr === "# Session notes") return { share: 0.08, minFloor: 140, preferTail: true }
    if (hdr === "# Active actors" || hdr === "# Recent activity" || hdr === "# Memory keys index") {
      return { share: 0.07, minFloor: 100, preferTail: true }
    }
    if (hdr === "# Session checkpoint") return { share: 0.45, minFloor: 360, preferTail: false }
    return { share: 0.08, minFloor: 100, preferTail: false }
  }

  // First pass: measure actual bytes for every non-checkpoint section so unused guaranteed
  // budget flows directly back to `# Session checkpoint`!
  const nonCkptBlocks = new Map<number, string>()
  let nonCkptUsed = 0
  let ckptIdx = -1
  for (let i = 0; i < sections.length; i++) {
    const sec = sections[i]
    if (sec.header === "# Session checkpoint") {
      ckptIdx = i
      continue
    }
    const { share, minFloor, preferTail } = weightFor(sec.header)
    const cap = Math.min(Math.floor(remainingBudget * 0.45), Math.max(minFloor, Math.floor(remainingBudget * share)))
    const trimmed = trimSectionLinesToBudget(sec.header, sec.lines, cap, preferTail)
    if (trimmed) {
      nonCkptBlocks.set(i, trimmed)
      nonCkptUsed += Buffer.byteLength(trimmed + "\n\n", "utf-8")
    }
  }

  // Second pass: give `# Session checkpoint` all leftover budget
  const renderedSections: string[] = []
  if (includePreamble) renderedSections.push(preamble)
  for (let i = 0; i < sections.length; i++) {
    if (i === ckptIdx) {
      const ckptBudget = Math.max(240, remainingBudget - nonCkptUsed)
      const trimmedCkpt = trimSectionLinesToBudget(sections[i].header, sections[i].lines, ckptBudget, false)
      if (trimmedCkpt) renderedSections.push(trimmedCkpt)
    } else {
      const blk = nonCkptBlocks.get(i)
      if (blk) renderedSections.push(blk)
    }
  }

  if (seamTail) {
    const curBytes = Buffer.byteLength(renderedSections.join("\n\n"), "utf-8")
    if (curBytes + Buffer.byteLength("\n\n" + seamTail, "utf-8") <= budgetBytes) {
      renderedSections.push(seamTail)
    }
  }

  let body = renderedSections.join("\n\n").replace(/\n{3,}/g, "\n\n").trimEnd()
  while (Buffer.byteLength(body, "utf-8") > budgetBytes && body.length > 64) {
    const cutLine = body.lastIndexOf("\n")
    if (cutLine <= 0) break
    body = body.slice(0, cutLine).trimEnd()
  }
  return body + footer
}

function loadVerbatimAgentPrompt(relPromptPath: "agent/prompt/dream.txt" | "agent/prompt/distill.txt" | "agent/prompt/checkpoint-writer.txt"): string {
  if (relPromptPath === "agent/prompt/dream.txt") return String(PROMPT_DREAM_VERBATIM).trim()
  if (relPromptPath === "agent/prompt/distill.txt") return String(PROMPT_DISTILL_VERBATIM).trim()
  return String(PROMPT_CHECKPOINT_WRITER_VERBATIM).trim()
}

function extractCandidateSkillsFromProject(projectDir: string, acpTextOutput: string): Array<{
  name: string
  summary: string
  body: string
}> {
  const byName = new Map<string, { name: string; summary: string; body: string }>()
  const addSkill = (rawName: string, summary: string, body: string) => {
    const slug = rawName
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 48)
    if (!slug || slug.length < 3 || byName.has(slug)) return
    byName.set(slug, { name: slug, summary: summary.trim().slice(0, 220), body: body.trim() })
  }

  // 1. Skills already authored by the ACP distill subagent inside distilled-skills/
  const skillsDir = path.join(projectDir, "distilled-skills")
  if (fs.existsSync(skillsDir)) {
    for (const ent of fs.readdirSync(skillsDir, { withFileTypes: true })) {
      if (!ent.isDirectory()) continue
      const skFile = path.join(skillsDir, ent.name, "SKILL.md")
      if (!fs.existsSync(skFile)) continue
      const content = fs.readFileSync(skFile, "utf-8")
      const descM = content.match(/^description:\s*(.+)$/m)
      addSkill(ent.name, descM ? descM[1] : `Distilled workflow skill ${ent.name}`, content)
    }
  }

  // 2. Explicit structured skill candidate blocks from ACP distill output ONLY
  //    (NEVER scrape ordinary MEMORY.md facts or fabricate synthetic repeated-trajectory skills;
  //     upstream `agent/prompt/distill.txt` explicitly mandates zero-packaging when nothing repeated!)
  for (const line of acpTextOutput.split("\n")) {
    const m = line.match(/^- \*\*([^*]{4,60})\*\*[:\s]+(.+)$/)
    if (m) {
      const title = m[1].trim()
      const desc = m[2].trim()
      const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48)
      const md = [
        "---",
        `name: ${slug}`,
        `description: ${desc.replace(/\n/g, " ").slice(0, 180)}`,
        "---",
        "",
        `# ${title}`,
        "",
        desc,
        "",
      ].join("\n")
      addSkill(title, desc, md)
    }
  }

  return [...byName.values()].slice(0, 8)
}

async function consumeCandidateSkills(
  projectDir: string,
  projectId: string,
  convId: string,
  candidates: Array<{ name: string; summary: string; body: string }>,
  tdaiBaseUrl?: string,
): Promise<{
  distilledSkillsDir: string
  skillsWritten: string[]
  tdaiStatuses: Array<{ name: string; status: string; detail?: string }>
}> {
  const skillsDir = path.join(projectDir, "distilled-skills")
  fs.mkdirSync(skillsDir, { recursive: true })
  const skillsWritten: string[] = []
  const tdaiStatuses: Array<{ name: string; status: string; detail?: string }> = []
  const ident = loadTdaiIdentity(tdaiBaseUrl)

  for (const sk of candidates) {
    const normalizedBody = sk.body.trimStart().startsWith("---\n")
      ? sk.body.trimEnd() + "\n"
      : `---\nname: ${sk.name}\ndescription: ${sk.summary.replace(/\n/g, " ").slice(0, 180)}\n---\n\n${sk.body.trimEnd()}\n`
    const outFile = path.join(skillsDir, sk.name, "SKILL.md")
    if (!fs.existsSync(outFile)) {
      atomicWriteFileSync(outFile, normalizedBody)
    }
    skillsWritten.push(outFile)

    if (process.env.AGY_DISABLE_TDAI === "1" || process.env.AGY_DISABLE_TDAI_HTTP === "1") {
      tdaiStatuses.push({ name: sk.name, status: "TDAI_SKILL_DEFERRED_LOCAL", detail: "AGY_DISABLE_TDAI=1" })
      continue
    }
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), 1500)
    try {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        "x-tdai-service-id": ident.serviceId,
      }
      if (ident.authKey) {
        headers["Authorization"] = `Bearer ${ident.authKey}`
        headers["x-tdai-user-key"] = ident.authKey
      }
      const resp = await fetch(`${ident.baseUrl}/v3/skill/create`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          team_id: ident.teamId,
          agent_id: ident.agentId,
          user_id: ident.userId,
          name: sk.name,
          description: sk.summary,
          content: normalizedBody,
        }),
        signal: ctrl.signal,
      })
      const bodyJson = (await resp.json()) as Record<string, unknown>
      const ok = resp.ok && (bodyJson.code === 0 || bodyJson.ok === true)
      tdaiStatuses.push({
        name: sk.name,
        status: ok ? "SKILL_PUBLISHED_TDAI" : "TDAI_SKILL_DEFERRED_LOCAL",
        detail: `http=${resp.status} code=${String(bodyJson.code ?? "n/a")}`,
      })
    } catch (err) {
      tdaiStatuses.push({
        name: sk.name,
        status: "TDAI_SKILL_DEFERRED_LOCAL",
        detail: err instanceof Error ? err.message : String(err),
      })
    } finally {
      clearTimeout(timer)
    }
  }

  return { distilledSkillsDir: skillsDir, skillsWritten, tdaiStatuses }
}

export async function runEpochMemoryCli(argv: string[]): Promise<{ exitCode: number; payload: Record<string, unknown> }> {
  const { cmd, flags } = parseFlags(argv)
  const root = path.resolve(flagStr(flags, "root", defaultMemoryRoot()))
  const memoryDbPath = path.join(root, ".db", "epoch_trajectory.sqlite")
  const eventJournalPath = path.join(root, ".db", "memory_events.jsonl")

  if (!cmd) {
    return {
      exitCode: 1,
      payload: {
        ok: false,
        code: "MISSING_COMMAND",
        commands: [
          "status",
          "rebuild-bundle",
          "run-checkpoint",
          "check-subagent-progress",
          "register-task",
          "check-thresholds",
          "guard-path",
          "search",
          "ingest-history",
          "history",
          "append-note",
          "write-progress",
          "tool-descriptions",
          "ensure-templates",
          "dream",
          "distill",
        ],
      },
    }
  }

  const resolveEffectiveProjectId = (rawProject: string, rawDomain: string, worktree?: string): string => {
    const isGenericProj = (p: string) =>
      !p ||
      p === "default" ||
      p === "shared_workspace" ||
      p === "shared-workspace" ||
      p === "antigravity" ||
      p === "no-workspace" ||
      p === "jarvis-workspace" ||
      p === "jarvis_workspace"
    const domainDerived = rawDomain ? canonicalProjectSlug(rawDomain.replace(/^agt[-_]/i, "")) : ""
    let proj = rawProject ? canonicalProjectSlug(rawProject) : ""
    if (isGenericProj(proj) && domainDerived && !isGenericProj(domainDerived)) {
      return domainDerived
    }
    if (!proj && worktree) {
      proj = canonicalProjectSlug(resolveProjectId(path.resolve(worktree)))
    }
    return proj || "default"
  }

  if (cmd === "status") {
    const convId = flagStr(flags, "conv")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"))
    setMemoryRoot(root)
    setActiveProject(projectId)
    const memDb = openMemoryDb(memoryDbPath)
    try {
      const wm = convId ? getCheckpointWatermark(memDb, convId) : null
      const sessionDir = path.join(root, "sessions", convId)
      const projectDir = path.join(root, "projects", projectId)
      const ckptPath = path.join(sessionDir, "checkpoint.md")
      const durableFactsPath = path.join(sessionDir, "durable-facts.md")
      const memPath = migrateLegacyProjectMemorySync(projectDir)

      const ckptText = fs.existsSync(ckptPath) ? fs.readFileSync(ckptPath, "utf-8") : ""
      const memText = fs.existsSync(memPath) ? fs.readFileSync(memPath, "utf-8") : ""
      const durableFactsExists = Boolean(convId && fs.existsSync(durableFactsPath))
      const durableFactsBytes = durableFactsExists ? fs.statSync(durableFactsPath).size : 0

      const shards: string[] = []
      if (fs.existsSync(sessionDir)) {
        for (const f of fs.readdirSync(sessionDir)) {
          if (f.startsWith("checkpoint-") && f.endsWith(".md")) shards.push(f)
        }
      }
      if (fs.existsSync(projectDir)) {
        for (const f of fs.readdirSync(projectDir)) {
          if (f.toLowerCase().startsWith("memory-") && f.endsWith(".md")) shards.push(f)
        }
      }

      const openTasks: string[] = []
      const tasksDir = path.join(sessionDir, "tasks")
      if (fs.existsSync(tasksDir)) {
        for (const d of fs.readdirSync(tasksDir, { withFileTypes: true })) {
          if (d.isDirectory()) openTasks.push(d.name)
        }
      }

      return {
        exitCode: 0,
        payload: {
          ok: true,
          convId,
          projectId,
          watermarkStep: wm?.last_checkpoint_step ?? -1,
          checkpointCount: wm?.checkpoint_count ?? 0,
          checkpointTokens: Token.estimate(ckptText),
          memoryTokens: Token.estimate(memText),
          durableFactsExists,
          durableFactsBytes,
          openTasks,
          shards,
          semanticaV7Enabled: false,
        },
      }
    } finally {
      memDb.close()
    }
  }

  if (cmd === "rebuild-bundle") {
    const convId = flagStr(flags, "conv") || flagStr(flags, "session")
    const worktree = flagStr(flags, "worktree") || process.cwd()
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), worktree)
    const maxBytes = flagNum(flags, "max-bytes", flagNum(flags, "budget-chars", 9_500))

    setMemoryRoot(root)
    setActiveProject(projectId, worktree)
    setActiveSession(convId || null)
    const sessionDir = convId ? path.join(root, "sessions", convId) : ""
    const projectDir = path.join(root, "projects", projectId)
    if (fs.existsSync(projectDir)) migrateLegacyProjectMemorySync(projectDir)

    const sid = SessionID.make(convId || "session-default")
    const ckptFile = convId ? checkpointPath(sid) : ""

    // Call REAL unmodified upstream `session/checkpoint.ts::renderRebuildContext` with boundary,
    // digestUpTo, and lastMessageInfo so Sections 9 (Recent activity) and 11 (tail reminder) render!
    let rawBundle = ""
    try {
      if (convId) {
        rawBundle = await Effect.runPromise(
          Effect.scoped(
            Effect.gen(function* () {
              const svc = yield* SessionCheckpoint.Service
              const boundary = yield* svc.lastBoundary(sid)
              const newest = MessageV2.page({ sessionID: sid, agentID: "main", limit: 1 }).items[0]
              const digestUpTo =
                boundary && newest && newest.info.id > boundary ? newest.info.id : undefined
              const lastMessageInfo = newest
                ? newest.info.role === "user"
                  ? ({ role: "user" as const })
                  : ({
                      role: "assistant" as const,
                      finish: (newest.info as { finish?: string }).finish,
                    })
                : undefined
              const rendered = yield* svc.renderRebuildContext(sid, {
                agentID: "main",
                boundary,
                digestUpTo,
                lastMessageInfo,
              })
              return rendered.text
            }).pipe(Effect.provide(SessionCheckpoint.defaultLayer)),
          ),
        )
      }
    } finally {
      setActiveSession(null)
    }

    const fullBytes = Buffer.byteLength(rawBundle, "utf-8")
    let bundleText = rawBundle
    let spilledPath: string | null = null

    if (fullBytes > maxBytes) {
      if (sessionDir) {
        spilledPath = path.join(sessionDir, "last-wakeup-full.md")
        atomicWriteFileSync(spilledPath, rawBundle + "\n")
      }
      bundleText = trimUtf8PreservingStructure(rawBundle, maxBytes, spilledPath ?? ckptFile)
    }

    let realWatermark = 0
    if (convId) {
      const wmDb = openMemoryDb(memoryDbPath)
      try {
        realWatermark = getCheckpointWatermark(wmDb, convId)?.last_checkpoint_step ?? 0
      } finally {
        wmDb.close()
      }
    }

    const eventBus = createProductionEventBus({
      memoryRoot: root,
      projectId,
      journalPath: eventJournalPath,
      tdaiBaseUrl: flagStr(flags, "tdai-url") || undefined,
    })
    const busOut = await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "rebuild.triggered",
        convId: convId || "session-default",
        domainSlug: projectId,
        agentId: `main:${(convId || "session").slice(0, 8)}`,
        artifactPath: spilledPath ?? ckptFile,
        watermarkStep: realWatermark,
        contentForHash: bundleText,
        metadata: { maxBytes, fullBytes, returnedBytes: Buffer.byteLength(bundleText, "utf-8") },
      }),
    )

    return {
      exitCode: 0,
      payload: {
        ok: true,
        convId,
        projectId,
        bundleText,
        spilledPath,
        fullBytes,
        returnedBytes: Buffer.byteLength(bundleText, "utf-8"),
        tokens: Token.estimate(bundleText),
        sectionsIncluded: [...new Set(extractH2Headers(bundleText))],
        seePointersPreserved: extractSeePointers(bundleText),
        busSubscribersFired: busOut.results.length,
      },
    }
  }

  if (cmd === "run-checkpoint") {
    const _ckptPromptBytes = Buffer.byteLength(loadVerbatimAgentPrompt("agent/prompt/checkpoint-writer.txt"), "utf-8")
    const convId = flagStr(flags, "conv") || flagStr(flags, "session")
    const domainSlug = flagStr(flags, "domain") || ""
    const worktree = flagStr(flags, "worktree") || process.cwd()
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), domainSlug, worktree)
    const transcriptPath = flagStr(flags, "transcript") || ""
    const stage1Path = flagStr(flags, "stage1-json") || flagStr(flags, "curated-json") || ""
    const threshold = flagNum(flags, "threshold", 40)
    const simulateOverflow = flagBool(flags, "simulate-overflow", false)

    if (!convId) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_ID" } }
    }

    setMemoryRoot(root)
    setActiveProject(projectId, worktree)
    const sid = SessionID.make(convId)
    const pid = ProjectID.make(projectId)
    const ckptFile = checkpointPath(sid)
    const notesFile = notesPath(sid)
    const priorValidBody =
      fs.existsSync(ckptFile) &&
      validateSnapshot(fs.readFileSync(ckptFile, "utf-8"), "checkpoint.md").filter((v) => v.severity === "error")
        .length === 0
        ? fs.readFileSync(ckptFile, "utf-8")
        : undefined
    const notesBefore = fs.existsSync(notesFile) ? fs.readFileSync(notesFile, "utf-8").trim() : ""
    const notesHadEntries = Boolean(notesBefore && notesBefore !== NOTES_TEMPLATE.trim())

    // Ensure trajectory DB has synced transcript frames if a transcript was passed
    let syncStep = 0
    if (transcriptPath && fs.existsSync(transcriptPath)) {
      const syncRes = await ingestTranscriptToHistoryDb(null, {
        root,
        convId,
        projectId,
        transcriptPath,
        worktree,
      })
      const stepFromCursor = Number.isFinite(syncRes.lastStepIndex) ? syncRes.lastStepIndex : 0
      const stepFromLines = Number.isFinite(syncRes.linesProcessed) ? syncRes.linesProcessed : 0
      syncStep = Math.max(stepFromCursor, stepFromLines)
    }

    // Ensure at least one session & message exist for upstream tryStartCheckpointWriter when running cold
    const existingMsgs = MessageV2.page({ sessionID: sid, agentID: "main", limit: 200 }).items
    const trajectoryWire = serializeTrajectoryMessages(existingMsgs)
    const thresholdsResolved = resolveThresholds(defaultThresholdsFor(512_000), 512_000)

    let stage1SummaryText = ""
    if (stage1Path) {
      if (!fs.existsSync(stage1Path)) {
        return { exitCode: 2, payload: { ok: false, code: "STAGE1_JSON_NOT_FOUND", path: stage1Path } }
      }
      stage1SummaryText = fs.readFileSync(stage1Path, "utf-8").trim().slice(0, 12_000)
    }

    const eventBus = createProductionEventBus({
      memoryRoot: root,
      projectId,
      journalPath: eventJournalPath,
      tdaiBaseUrl: flagStr(flags, "tdai-url") || undefined,
    })

    // Explicit fault-injection overflow/timeout -> strict #2888 Grace Fallback (NEVER fake ACP success!)
    if (simulateOverflow) {
      const fb = await writeGraceFallback2888({
        convId,
        projectId,
        memoryRoot: root,
        reason: "SIMULATED_ACP_OVERFLOW_2888",
        preservedPriorBody: priorValidBody,
      })
      return {
        exitCode: 0,
        payload: {
          ...fb,
          convId,
          projectId,
          trajectoryMessages: trajectoryWire.length,
          thresholdsCount: thresholdsResolved.length,
        },
      }
    }

    // Seed a minimal synthetic session row + message if transcript was not passed (so tryStartCheckpointWriter runs cleanly)
    const now = Date.now()
    Database.use((db) =>
      db
        .insert(SessionTable)
        .values({
          id: sid,
          project_id: pid,
          parent_id: null,
          title: `session:${convId.slice(0, 8)}`,
          directory: worktree,
          last_checkpoint_message_id: null,
          time_created: now,
          time_updated: now,
        })
        .onConflictDoNothing()
        .run(),
    )

    setPendingStage1Context(stage1SummaryText)
    try {
      const cfg = Config.loadSync()
      const modelId = cfg.acpSubagent?.model || Config.resolveDynamicLightHigh()

      // Execute REAL unmodified upstream `session/checkpoint.ts::tryStartCheckpointWriter` (`fork: false`)
      // driving real multi-turn ACP subagent + `CheckpointSplitoverPlugin` same-session Turn-2 retry!
      const writerResult = await Effect.runPromise(
        Effect.scoped(
          Effect.gen(function* () {
            const svc = yield* SessionCheckpoint.Service
            const startStatus = yield* svc.tryStartCheckpointWriter({
              sessionID: sid,
              model: { providerID: "antigravity", modelID: modelId },
              promptOps: {},
            })
            if (startStatus === "skipped") {
              return { startStatus, settlement: { outcome: "no-writer" as const } }
            }
            const settlement = yield* svc.waitForWriterSettlement(sid)
            // BUG-1b fix: Upstream session/checkpoint.ts:1180 runs watermark commit
            // (`SessionTable.last_checkpoint_message_id`) + `WriterCachePerf` publish +
            // `writers.delete(sid)` in a sibling `forkIn(scope)` fiber sharing the same
            // outcome Deferred. Wait for `isWriterRunning(sid)` to clear BEFORE closing
            // Effect.scoped so the watcher fiber is never interrupted mid-commit!
            for (let waitIdx = 0; waitIdx < 200; waitIdx++) {
              const running = yield* svc.isWriterRunning(sid)
              if (!running) break
              yield* Effect.sleep("10 millis")
            }
            return { startStatus, settlement }
          }).pipe(Effect.provide(SessionCheckpoint.defaultLayer)),
        ),
      )

      const acpTel = getLastAcpRunTelemetry()
      if (writerResult.startStatus === "skipped") {
        // Nothing new since last watermark (empty delta under fork:false)
        ensureSessionTemplatesSync(root, convId, projectId)
        return {
          exitCode: 0,
          payload: {
            ok: true,
            convId,
            projectId,
            modeUsed: "skipped_empty_delta",
            checkpointPath: ckptFile,
            curatedCommitted: false,
            trajectoryMessages: trajectoryWire.length,
            thresholdsCount: thresholdsResolved.length,
          },
        }
      }

      if (writerResult.settlement.outcome !== "success") {
        const failReason =
          writerResult.settlement.outcome === "failure"
            ? writerResult.settlement.failure?.message || acpTel?.error || "ACP_CHECKPOINT_WRITER_FAILED"
            : "ACP_CHECKPOINT_WRITER_TIMEOUT"
        const fb = await writeGraceFallback2888({
          convId,
          projectId,
          memoryRoot: root,
          reason: failReason,
          preservedPriorBody: priorValidBody,
        })
        return {
          exitCode: 0,
          payload: {
            ...fb,
            convId,
            projectId,
            acpSessionId: acpTel?.acpSessionId ?? "",
            turns: acpTel?.turns ?? 0,
            splitoverTriggered: acpTel?.splitoverTriggered ?? false,
            trajectoryMessages: trajectoryWire.length,
          },
        }
      }

      // Real ACP writer succeeded & passed upstream CheckpointSplitoverPlugin validation!
      const finalCkptBody = fs.existsSync(ckptFile) ? fs.readFileSync(ckptFile, "utf-8") : ""
      const notesAfter = fs.existsSync(notesFile) ? fs.readFileSync(notesFile, "utf-8").trim() : ""
      const notesReconciled = notesHadEntries && notesAfter === NOTES_TEMPLATE.trim()

      const memDb = openMemoryDb(memoryDbPath)
      let wmStep = syncStep
      try {
        const wm = advanceCheckpointWatermark(memDb, {
          convId,
          projectId,
          step: Math.max(syncStep, trajectoryWire.length),
          threshold,
          mode: "acp_70_30",
          sha16: computeSha16(finalCkptBody),
        })
        wmStep = wm.last_checkpoint_step
      } finally {
        memDb.close()
      }

      const ckptBusOut = await eventBus.emit(
        buildMemoryEventEnvelope({
          kind: "checkpoint.written",
          convId,
          domainSlug: projectId,
          acpAgentName: "epochseal-checkpoint-writer",
          artifactPath: ckptFile,
          watermarkStep: wmStep,
          contentForHash: finalCkptBody,
          metadata: {
            projectId,
            threshold,
            acpSessionId: acpTel?.acpSessionId ?? "",
            turns: acpTel?.turns ?? 1,
            splitoverTriggered: acpTel?.splitoverTriggered ?? false,
          },
        }),
      )

      if (notesReconciled) {
        await eventBus.emit(
          buildMemoryEventEnvelope({
            kind: "notes.reconciled",
            convId,
            domainSlug: projectId,
            acpAgentName: "epochseal-checkpoint-writer",
            artifactPath: notesFile,
            watermarkStep: wmStep,
            contentForHash: notesAfter,
            metadata: { projectId },
          }),
        )
      }

      return {
        exitCode: 0,
        payload: {
          ok: true,
          convId,
          projectId,
          modeUsed: "acp_70_30",
          curatedCommitted: true,
          checkpointPath: ckptFile,
          watermarkStep: wmStep,
          acpSessionId: acpTel?.acpSessionId ?? "",
          turns: acpTel?.turns ?? 1,
          cachedReadTokens: acpTel?.cachedReadTokens ?? 0,
          toolCalls: acpTel?.toolCalls ?? [],
          splitoverTriggered: acpTel?.splitoverTriggered ?? false,
          notesReconciled,
          trajectoryMessages: trajectoryWire.length,
          thresholdsCount: thresholdsResolved.length,
          checkpointPromptBytes: _ckptPromptBytes,
          busResults: ckptBusOut.results,
        },
      }
    } finally {
      setPendingStage1Context("")
    }
  }

  if (cmd === "check-subagent-progress") {
    const convId = flagStr(flags, "conv")
    const taskId = flagStr(flags, "task") || flagStr(flags, "task-id")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"))
    const canWrite = flags["can-write"] === undefined ? true : flagBool(flags, "can-write", true)
    const disableWrite = flagBool(flags, "disable-write", false) || !isMemoryWriteEnabled(Config.loadSync())

    if (!convId || !taskId) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_OR_TASK" } }
    }
    if (canWrite === false) {
      return { exitCode: 0, payload: { ok: true, skipped: true, reason: "READ_ONLY_SUBAGENT" } }
    }
    if (!isMemoryWriteEnabled({ memory: { disable_write: disableWrite } })) {
      return { exitCode: 0, payload: { ok: true, skipped: true, reason: "MEMORY_WRITE_DISABLED" } }
    }

    setMemoryRoot(root)
    setActiveProject(projectId)
    const sid = SessionID.make(convId)
    const filePath = progressPath(sid, taskId)

    // Route DIRECTLY through REAL unmodified upstream SubagentProgressCheckerPlugin (`actor.postStop`)!
    const hooks = await SubagentProgressCheckerPlugin({
      project: { id: projectId },
      client: { config: { get: async () => ({ data: { memory: { disable_write: disableWrite } } }) } },
    })
    const postStop = hooks["actor.postStop"]
    const stopOut: { continue?: boolean; reason?: string } = {}
    if (postStop) {
      await postStop.run(
        {
          sessionID: convId,
          actorID: `subagent:${taskId}`,
          agentType: "subagent",
          task_id: taskId,
          canWrite,
        },
        stopOut,
      )
    }

    if (stopOut.continue) {
      const missingHeadings = (stopOut.reason || "")
        .split("\n")
        .map((l) => l.trim())
        .filter((l) => l.startsWith("- ## §"))
        .map((l) => l.slice(2).trim())
      return {
        exitCode: 2,
        payload: {
          ok: false,
          code: "SUBAGENT_PROGRESS_INCOMPLETE",
          reason: stopOut.reason || "Missing or incomplete progress.md",
          filePath,
          taskId,
          missingHeadings:
            missingHeadings.length > 0
              ? missingHeadings
              : [
                  "## §1 Task identity",
                  "## §2 Subagent intent",
                  "## §3 Files and code sections",
                  "## §4 Verbatim commands",
                  "## §5 Outcome and discoveries",
                ],
        },
      }
    }

    const updatedBody = fs.readFileSync(filePath, "utf-8")
    const progressWarnings = validateProgress(updatedBody, `tasks/${taskId}/progress.md`)
    const writtenAtMatch = updatedBody.match(/^---\nwritten-at:\s*(\d+)\n---/)
    const writtenAt = writtenAtMatch ? Number(writtenAtMatch[1]) : Date.now()

    const now = Date.now()
    Database.use((db) =>
      db
        .insert(TaskTable)
        .values({
          id: taskId,
          session_id: sid,
          parent_task_id: null,
          status: "done",
          summary: `Subagent task ${taskId}`,
          owner_actor_id: `subagent:${taskId}`,
          time_created: now,
          time_updated: now,
        })
        .onConflictDoUpdate({
          target: TaskTable.id,
          set: { status: "done", time_updated: now },
        })
        .run(),
    )

    const eventBus = createProductionEventBus({
      memoryRoot: root,
      projectId,
      journalPath: eventJournalPath,
      tdaiBaseUrl: flagStr(flags, "tdai-url") || undefined,
    })
    const busOut = await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "task.done",
        convId,
        domainSlug: projectId,
        taskId,
        artifactPath: filePath,
        watermarkStep: 0,
        contentForHash: updatedBody,
        metadata: { taskId, writtenAt, warnings: progressWarnings.length },
      }),
    )

    return {
      exitCode: 0,
      payload: {
        ok: true,
        filePath,
        taskId,
        writtenAt,
        missingHeadings: [],
        warnings: progressWarnings,
        busResults: busOut.results,
      },
    }
  }

  if (cmd === "register-task") {
    const convId = flagStr(flags, "conv") || flagStr(flags, "session")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"))
    const summary = flagStr(flags, "summary") || "Delegated subagent task"
    const requestedTid = flagStr(flags, "task") || flagStr(flags, "task-id")
    if (!convId) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_ID" } }
    }
    setMemoryRoot(root)
    setActiveProject(projectId)
    const sid = SessionID.make(convId)

    let taskId = requestedTid
    if (!taskId) {
      const existing = Database.use((db) =>
        db.select({ id: TaskTable.id }).from(TaskTable).where(eq(TaskTable.session_id, sid)).all(),
      )
      let maxN = 0
      for (const r of existing) {
        const m = r.id.match(/^T(\d+)/)
        if (m) maxN = Math.max(maxN, Number(m[1]))
      }
      taskId = `T${maxN + 1}`
    }
    if (!/^T\d+(\.\d+)*$/.test(taskId)) {
      return { exitCode: 2, payload: { ok: false, code: "INVALID_TASK_ID", taskId } }
    }
    const now = Date.now()
    Database.use((db) =>
      db
        .insert(TaskTable)
        .values({
          id: taskId,
          session_id: sid,
          parent_task_id: null,
          status: "in_progress",
          summary: summary.slice(0, 200),
          owner_actor_id: `subagent:${taskId}`,
          time_created: now,
          time_updated: now,
        })
        .onConflictDoUpdate({
          target: TaskTable.id,
          set: { status: "in_progress", summary: summary.slice(0, 200), time_updated: now },
        })
        .run(),
    )
    const progPath = progressPath(sid, taskId)
    const actorClause = loadSubagentActorClause()
    return {
      exitCode: 0,
      payload: {
        ok: true,
        convId,
        taskId,
        progressPath: progPath,
        actorClause,
      },
    }
  }

  if (cmd === "check-thresholds") {
    const windowSize = flagNum(flags, "window-size", 512_000)
    const currentTokens = flagNum(flags, "current-tokens", 0)
    const rawDefaults = defaultThresholdsFor(windowSize)
    const resolved = resolveThresholds(rawDefaults, windowSize)
    const thresholdPcts = resolved.map((t) => Math.round((t / Math.max(1, windowSize)) * 1000) / 10)
    const crossed = resolved.filter((t) => currentTokens >= t)
    return {
      exitCode: 0,
      payload: {
        ok: true,
        windowSize,
        currentTokens,
        thresholds: resolved,
        thresholdPcts,
        crossed,
        highestCrossed: crossed.length > 0 ? crossed[crossed.length - 1] : 0,
      },
    }
  }

  if (cmd === "guard-path") {
    const roleRaw = flagStr(flags, "role", "main")
    const agentName = roleRaw === "writer" ? "checkpoint-writer" : roleRaw
    const targetPath = path.resolve(flagStr(flags, "path"))
    const convId = flagStr(flags, "conv", "session-default")
    const projectId = flagStr(flags, "project", "project-default")
    const taskId = flagStr(flags, "task") || undefined
    const worktree = path.resolve(flagStr(flags, "worktree", process.cwd()))
    const disableWrite = flagBool(flags, "disable-write", false) || !isMemoryWriteEnabled(Config.loadSync())
    const writeEnabled = isMemoryWriteEnabled({ memory: { disable_write: disableWrite } })

    try {
      const resolvedTarget = resolveRealOrParent(targetPath)
      const resolvedRoot = resolveRealOrParent(root)
      const guardReason = getProtectedSessionGuardReason(resolvedTarget, resolvedRoot, convId, agentName)
      if (guardReason === "ALLOW_CHECKPOINT_WRITER") {
        if (!writeEnabled) {
          throw new Error("Memory WRITING is disabled for this session")
        }
        return {
          exitCode: 0,
          payload: { ok: true, allowed: true, role: agentName, target: resolvedTarget, writeEnabled },
        }
      }
      if (guardReason) {
        throw new Error(guardReason)
      }
      assertAgentWriteSandbox({
        target: resolvedTarget,
        agentName,
        memoryRoot: resolvedRoot,
        worktree,
      })
      assertMemoryWriteAllowed({
        target: resolvedTarget,
        agentName,
        memoryRoot: resolvedRoot,
        projectID: projectId as never,
        sessionID: convId as never,
        taskId,
        writeEnabled,
      })
      return {
        exitCode: 0,
        payload: { ok: true, allowed: true, role: agentName, target: resolvedTarget, writeEnabled },
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err)
      const code = msg.includes("Memory WRITING is disabled") ? "WRITE_GATE_REFUSED" : "PATH_GUARD_VIOLATION"
      return {
        exitCode: 2,
        payload: { ok: false, allowed: false, code, role: agentName, target: targetPath, detail: msg },
      }
    }
  }

  if (cmd === "search") {
    const query = flagStr(flags, "query")
    const scope = flagStr(flags, "scope") || undefined
    const scopeId = flagStr(flags, "scope-id") || undefined
    const rawProject = flagStr(flags, "project")
    const domainSlug = flagStr(flags, "domain")
    const project = rawProject || domainSlug ? resolveEffectiveProjectId(rawProject, domainSlug) : undefined
    const convId = flagStr(flags, "conv") || flagStr(flags, "session") || undefined
    const type = flagStr(flags, "type") || undefined
    const limit = flagNum(flags, "limit", 10)
    const ccRoot = flagStr(flags, "cc-root") || undefined
    const reconciled = await reconcileMemoryDb(null, { mimo: root, cc: ccRoot })
    const { hits, formattedOutput } = await searchMemoryService({
      root,
      query,
      scope,
      scope_id: scopeId,
      project,
      conv_id: convId,
      type,
      limit,
      cc: ccRoot,
    })
    return {
      exitCode: 0,
      payload: {
        ok: true,
        query,
        project: project ?? null,
        convId: convId ?? null,
        reconciled,
        count: hits.length,
        hits,
        formattedOutput,
      },
    }
  }

  if (cmd === "ingest-history") {
    const convId = flagStr(flags, "conv")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), flagStr(flags, "worktree"))
    const transcriptPath = flagStr(flags, "transcript")
    const fullReset = flagBool(flags, "full-reset", false)
    if (!convId || !transcriptPath) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_OR_TRANSCRIPT" } }
    }
    const stats = await ingestTranscriptToHistoryDb(null, {
      root,
      convId,
      projectId,
      transcriptPath,
      worktree: flagStr(flags, "worktree") || undefined,
      fullReset,
    })
    return {
      exitCode: stats.ok ? 0 : 1,
      payload: {
        ...stats,
        ingested: stats.messagesUpserted,
        sessionTotalRows: stats.partsUpserted,
        convId,
        projectId,
      },
    }
  }

  if (cmd === "history") {
    const mode = flagStr(flags, "mode", "search") as "search" | "around" | "get"
    const rawProj = flagStr(flags, "project")
    const projectId = rawProj ? canonicalProjectSlug(rawProj) : undefined
    const sessionId = flagStr(flags, "conv") || flagStr(flags, "session") || undefined
    const res = await queryHistoryService({
      root,
      mode,
      query: flagStr(flags, "query") || undefined,
      project_id: projectId,
      session_id: sessionId,
      tool_name: flagStr(flags, "tool") || undefined,
      message_id: flagStr(flags, "message-id") || undefined,
      part_id: flagStr(flags, "part-id") || undefined,
      attachment: flagStr(flags, "attachment") || undefined,
      before: flagNum(flags, "before", 5),
      after: flagNum(flags, "after", 5),
      offset: flagNum(flags, "offset", 0),
      length: flagNum(flags, "length", 4000),
      limit: flagNum(flags, "limit", 10),
    })
    if (!res.ok) {
      return {
        exitCode: res.code === "HISTORY_PART_NOT_FOUND" ? 2 : 1,
        payload: { ok: false, code: res.code, ...res.data },
      }
    }
    return { exitCode: 0, payload: { ok: true, ...res.data, formattedOutput: res.formattedOutput } }
  }

  if (cmd === "append-note") {
    const convId = flagStr(flags, "conv") || flagStr(flags, "session")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), flagStr(flags, "worktree"))
    const noteText = flagStr(flags, "text").trim()
    const turn = flagNum(flags, "turn", 0)
    const disableWrite = flagBool(flags, "disable-write", false) || !isMemoryWriteEnabled(Config.loadSync())
    if (!convId || !noteText) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_OR_TEXT" } }
    }
    const notesFile = path.join(root, "sessions", convId, "notes.md")
    const writeEnabled = isMemoryWriteEnabled({ memory: { disable_write: disableWrite } })
    try {
      assertMemoryWriteAllowed({
        target: notesFile,
        agentName: "main",
        memoryRoot: root,
        projectID: projectId as never,
        sessionID: convId as never,
        writeEnabled,
      })
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err)
      const code = msg.includes("Memory WRITING is disabled") ? "WRITE_GATE_REFUSED" : "PATH_GUARD_VIOLATION"
      return {
        exitCode: 2,
        payload: { ok: false, code, target: notesFile, detail: msg },
      }
    }
    setMemoryRoot(root)
    setActiveProject(projectId)
    if (!fs.existsSync(notesFile)) {
      atomicWriteFileSync(notesFile, NOTES_TEMPLATE)
    }
    const existing = fs.readFileSync(notesFile, "utf-8").trimEnd()
    const isoNow = new Date().toISOString()
    const entry = `\n\n## [turn ${turn} · ${isoNow}]\n- ${noteText}\n`
    const updated = existing + entry
    atomicWriteFileSync(notesFile, updated)
    const eventBus = createProductionEventBus({
      memoryRoot: root,
      projectId,
      journalPath: eventJournalPath,
      tdaiBaseUrl: flagStr(flags, "tdai-url") || undefined,
    })
    const busOut = await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "notes.appended",
        convId,
        domainSlug: projectId,
        agentId: `main:${convId.slice(0, 8)}`,
        artifactPath: notesFile,
        watermarkStep: turn,
        contentForHash: updated,
        metadata: { projectId, turn },
      }),
    )
    return {
      exitCode: 0,
      payload: {
        ok: true,
        convId,
        projectId,
        notesPath: notesFile,
        bytes: Buffer.byteLength(updated, "utf-8"),
        busResults: busOut.results,
      },
    }
  }

  if (cmd === "write-progress") {
    const convId = flagStr(flags, "conv") || flagStr(flags, "session")
    const taskId = flagStr(flags, "task") || flagStr(flags, "task-id")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), flagStr(flags, "worktree"))
    const bodyText = flagStr(flags, "text").trim()
    const summaryText = flagStr(flags, "summary") || taskId
    if (!convId || !taskId || !bodyText) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_TASK_OR_TEXT" } }
    }
    if (!/^T\d+(\.\d+)*$/.test(taskId)) {
      return {
        exitCode: 2,
        payload: {
          ok: false,
          code: "INVALID_TASK_ID",
          taskId,
          detail: "task_id must match upstream MiMo-Code TASK_ID_RE (^T\\d+(\\.\\d+)*$, e.g. T1, T2.1).",
        },
      }
    }
    const disableWrite = flagBool(flags, "disable-write", false) || !isMemoryWriteEnabled(Config.loadSync())
    const writeEnabled = isMemoryWriteEnabled({ memory: { disable_write: disableWrite } })
    const filePath = path.join(root, "sessions", convId, "tasks", taskId, "progress.md")
    try {
      assertMemoryWriteAllowed({
        target: filePath,
        agentName: "subagent",
        memoryRoot: root,
        projectID: projectId as never,
        sessionID: convId as never,
        taskId,
        writeEnabled,
      })
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err)
      const code = msg.includes("Memory WRITING is disabled") ? "WRITE_GATE_REFUSED" : "PATH_GUARD_VIOLATION"
      return {
        exitCode: 2,
        payload: { ok: false, code, target: filePath, detail: msg },
      }
    }
    setMemoryRoot(root)
    setActiveProject(projectId)
    atomicWriteFileSync(filePath, bodyText + "\n")

    const hooks = await SubagentProgressCheckerPlugin({
      project: { id: projectId },
      client: { config: { get: async () => ({ data: { memory: { disable_write: disableWrite } } }) } },
    })
    const postStop = hooks["actor.postStop"]
    const stopOut: { continue?: boolean; reason?: string } = {}
    if (postStop) {
      await postStop.run(
        {
          sessionID: convId,
          actorID: `subagent:${taskId}`,
          agentType: "subagent",
          task_id: taskId,
          canWrite: true,
        },
        stopOut,
      )
    }
    if (stopOut.continue) {
      return {
        exitCode: 2,
        payload: {
          ok: false,
          code: "SUBAGENT_PROGRESS_INCOMPLETE",
          filePath,
          taskId,
          reason: stopOut.reason || "Missing required §1..§5 sections",
        },
      }
    }

    const now = Date.now()
    Database.use((db) =>
      db
        .insert(TaskTable)
        .values({
          id: taskId,
          session_id: SessionID.make(convId),
          parent_task_id: null,
          status: "done",
          summary: summaryText,
          owner_actor_id: `subagent:${taskId}`,
          time_created: now,
          time_updated: now,
        })
        .onConflictDoUpdate({
          target: TaskTable.id,
          set: { status: "done", summary: summaryText, time_updated: now },
        })
        .run(),
    )
    const finalBody = fs.readFileSync(filePath, "utf-8")
    const eventBus = createProductionEventBus({
      memoryRoot: root,
      projectId,
      journalPath: eventJournalPath,
      tdaiBaseUrl: flagStr(flags, "tdai-url") || undefined,
    })
    const busOut = await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "task.done",
        convId,
        domainSlug: projectId,
        taskId,
        artifactPath: filePath,
        watermarkStep: 0,
        contentForHash: finalBody,
        metadata: { taskId, projectId },
      }),
    )
    return {
      exitCode: 0,
      payload: {
        ok: true,
        convId,
        taskId,
        filePath,
        hasFrontmatter: /^---\nwritten-at: \d+\n---/.test(finalBody),
        busResults: busOut.results,
      },
    }
  }

  if (cmd === "tool-descriptions") {
    const descs = await loadVerbatimToolDescriptions()
    return { exitCode: 0, payload: { ok: true, ...descs } }
  }

  if (cmd === "ensure-templates") {
    const convId = flagStr(flags, "conv") || flagStr(flags, "session")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), flagStr(flags, "worktree"))
    if (!convId) return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_ID" } }
    const paths = ensureSessionTemplatesSync(root, convId, projectId)
    return { exitCode: 0, payload: { ok: true, convId, projectId, ...paths } }
  }

  // ── SEPARATED `/dream` (7-day auto-dream.ts + real ACP `epochseal-dream`) ──
  if (cmd === "dream") {
    const worktree = flagStr(flags, "worktree", process.cwd())
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), worktree)
    const convId = flagStr(flags, "conv") || `dream-${Date.now()}`
    const force = flagBool(flags, "force", false)

    setMemoryRoot(root)
    setActiveProject(projectId, worktree)
    const projectDir = path.join(root, "projects", projectId)
    fs.mkdirSync(projectDir, { recursive: true })
    const memPath = migrateLegacyProjectMemorySync(projectDir)
    const cfg = Config.loadSync()
    const due = force ? true : await Effect.runPromise(shouldAutoDream(cfg))
    if (!due) {
      return {
        exitCode: 0,
        payload: {
          ok: true,
          mode: "dream",
          title: AUTO_DREAM_TITLE,
          intervalDays: cfg.dream?.interval_days ?? 7,
          skipped: true,
          reason: "AUTO_DREAM_NOT_DUE",
          projectId,
          memoryPath: memPath,
        },
      }
    }

    const dreamPromptBytes = Buffer.byteLength(loadVerbatimAgentPrompt("agent/prompt/dream.txt"), "utf-8")
    const trajectoryDbPath = resolveTrajectoryDbPath()
    const modelId = cfg.acpSubagent?.model || Config.resolveDynamicLightHigh()
    const timeoutMs = Math.max(15_000, Config.resolveAcpTimeoutSec(cfg) * 1000)
    const dreamSessionId = SessionID.ascending()
    const auditDir = path.join(root, "sessions", convId)
    const actorID = recordExternalAcpActorStart({
      agentName: "epochseal-dream",
      sessionID: dreamSessionId,
      parentSessionID: convId,
      description: `Auto Dream consolidation for ${projectId}`,
    })

    let acpSessionId = ""
    let res: { stopReason: string; cachedReadTokens: number; textOutput: string; toolCalls: string[] }
    try {
      const acp = await openAcpSubagentSession({
        agentName: "epochseal-dream",
        cwd: projectDir,
        addDirs: [root, resolveMimoDataDir(), worktree],
        modelId,
        initTimeoutMs: Math.min(25_000, timeoutMs),
      })
      acpSessionId = acp.sessionId
      try {
        // Note: `agents/epochseal-dream.md` already loads verbatim `agent/prompt/dream.txt` as system prompt.
        // Pass concrete Antigravity runtime paths & SQLite table mapping without duplicating the 7KB prompt body.
        const prompt = [
          DREAM_TASK,
          "",
          `PROJECT_ID = ${projectId}`,
          `MEMORY_ROOT = ${root}`,
          `MEMORY_PATH = ${memPath}`,
          `TRAJECTORY_DB_PATH = ${trajectoryDbPath}`,
          "",
          "## Antigravity Runtime Mapping",
          "- Use built-in `read_file`, `edit_file`, `write_file`, and read-only `run_command` (`sqlite3 -readonly <TRAJECTORY_DB_PATH>`).",
          "- SQLite tables in `TRAJECTORY_DB_PATH`: `session`, `message`, `part`, `task`, `actor`, `memory_fts`, `history_fts` (no `mimocode.db` or `actor_registry`).",
          "- Consolidate directly into `MEMORY_PATH`, pruning stale/hook-denial slop and duplicate empty archive links, then stop cleanly.",
        ].join("\n")
        res = await acp.prompt(prompt, timeoutMs)
      } finally {
        await acp.close()
      }
      recordExternalAcpActorFinish({
        actorID,
        sessionDir: auditDir,
        telemetry: {
          agentName: "epochseal-dream",
          acpSessionId,
          turns: 1,
          cachedReadTokens: res.cachedReadTokens,
          toolCalls: res.toolCalls,
          splitoverTriggered: false,
          retryReasons: [],
          status: "success",
        },
      })
    } catch (err) {
      recordExternalAcpActorFinish({
        actorID,
        sessionDir: auditDir,
        telemetry: {
          agentName: "epochseal-dream",
          acpSessionId,
          turns: 0,
          cachedReadTokens: 0,
          toolCalls: [],
          splitoverTriggered: false,
          retryReasons: [],
          status: "failure",
          error: err instanceof Error ? err.message : String(err),
        },
      })
      throw err
    }

    // Record real SessionTable row with exact upstream AUTO_DREAM_TITLE
    const now = Date.now()
    Database.use((db) =>
      db
        .insert(SessionTable)
        .values({
          id: dreamSessionId,
          project_id: ProjectID.make(projectId),
          parent_id: null,
          title: AUTO_DREAM_TITLE,
          directory: worktree,
          last_checkpoint_message_id: null,
          time_created: now,
          time_updated: now,
        })
        .run(),
    )

    const finalBody = fs.existsSync(memPath) ? fs.readFileSync(memPath, "utf-8") : ""
    const eventBus = createProductionEventBus({
      memoryRoot: root,
      projectId,
      journalPath: eventJournalPath,
      tdaiBaseUrl: flagStr(flags, "tdai-url") || undefined,
    })
    const busOut = await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "dream.completed",
        convId,
        domainSlug: projectId,
        acpAgentName: "epochseal-dream",
        artifactPath: memPath,
        watermarkStep: 0,
        contentForHash: finalBody,
        metadata: { projectId, acpSessionId, title: AUTO_DREAM_TITLE },
      }),
    )

    return {
      exitCode: 0,
      payload: {
        ok: true,
        mode: "dream",
        title: AUTO_DREAM_TITLE,
        intervalDays: cfg.dream?.interval_days ?? 7,
        projectId,
        sessionTableId: dreamSessionId,
        acpAgent: "epochseal-dream",
        acpSessionId,
        cachedReadTokens: res.cachedReadTokens,
        promptBytes: dreamPromptBytes,
        stopReason: res.stopReason,
        toolCalls: res.toolCalls,
        memoryPath: memPath,
        byteCount: Buffer.byteLength(finalBody, "utf-8"),
        busResults: busOut.results,
      },
    }
  }

  // ── SEPARATED `/distill` (30-day auto-dream.ts + real ACP `epochseal-distill` + candidateSkills consumer) ──
  if (cmd === "distill") {
    const worktree = flagStr(flags, "worktree", process.cwd())
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), worktree)
    const convId = flagStr(flags, "conv") || `distill-${Date.now()}`
    const force = flagBool(flags, "force", false)

    setMemoryRoot(root)
    setActiveProject(projectId, worktree)
    const projectDir = path.join(root, "projects", projectId)
    fs.mkdirSync(projectDir, { recursive: true })
    const memPath = migrateLegacyProjectMemorySync(projectDir)
    const skillsDir = path.join(projectDir, "distilled-skills")
    fs.mkdirSync(skillsDir, { recursive: true })

    const cfg = Config.loadSync()
    const due = force ? true : await Effect.runPromise(shouldAutoDistill(cfg))
    if (!due) {
      return {
        exitCode: 0,
        payload: {
          ok: true,
          mode: "distill",
          title: AUTO_DISTILL_TITLE,
          intervalDays: cfg.distill?.interval_days ?? 30,
          skipped: true,
          reason: "AUTO_DISTILL_NOT_DUE",
          projectId,
          memoryPath: memPath,
          distilledSkillsDir: skillsDir,
        },
      }
    }

    const distillPromptBytes = Buffer.byteLength(loadVerbatimAgentPrompt("agent/prompt/distill.txt"), "utf-8")
    const trajectoryDbPath = resolveTrajectoryDbPath()
    const modelId = cfg.acpSubagent?.model || Config.resolveDynamicLightHigh()
    const timeoutMs = Math.max(15_000, Config.resolveAcpTimeoutSec(cfg) * 1000)
    const distillSessionId = SessionID.ascending()
    const auditDir = path.join(root, "sessions", convId)
    const actorID = recordExternalAcpActorStart({
      agentName: "epochseal-distill",
      sessionID: distillSessionId,
      parentSessionID: convId,
      description: `Auto Distill workflow check for ${projectId}`,
    })

    let acpSessionId = ""
    let res: { stopReason: string; cachedReadTokens: number; textOutput: string; toolCalls: string[] }
    try {
      const acp = await openAcpSubagentSession({
        agentName: "epochseal-distill",
        cwd: projectDir,
        addDirs: [root, resolveMimoDataDir(), worktree],
        modelId,
        initTimeoutMs: Math.min(25_000, timeoutMs),
      })
      acpSessionId = acp.sessionId
      try {
        // Note: `agents/epochseal-distill.md` already loads verbatim `agent/prompt/distill.txt` as system prompt.
        // Pass concrete Antigravity runtime paths & SQLite table mapping without duplicating the 8.7KB prompt body.
        const prompt = [
          DISTILL_TASK,
          "",
          `PROJECT_ID = ${projectId}`,
          `MEMORY_ROOT = ${root}`,
          `MEMORY_PATH = ${memPath}`,
          `TRAJECTORY_DB_PATH = ${trajectoryDbPath}`,
          `DISTILLED_SKILLS_DIR = ${skillsDir}`,
          "",
          "## Antigravity Runtime Mapping",
          "- Use built-in `read_file`, `edit_file`, `write_file`, and read-only `run_command` (`sqlite3 -readonly <TRAJECTORY_DB_PATH>`).",
          "- SQLite tables in `TRAJECTORY_DB_PATH`: `session`, `message`, `part`, `task`, `actor`, `memory_fts`, `history_fts` (no `mimocode.db` or `actor_registry`).",
          "- Write any high-confidence new skill strictly to `<DISTILLED_SKILLS_DIR>/<slug>/SKILL.md` with YAML frontmatter (`---\\nname: ...\\ndescription: ...\\n---`); if nothing repeated, create 0 skills and report cleanly.",
        ].join("\n")
        res = await acp.prompt(prompt, timeoutMs)
      } finally {
        await acp.close()
      }
      recordExternalAcpActorFinish({
        actorID,
        sessionDir: auditDir,
        telemetry: {
          agentName: "epochseal-distill",
          acpSessionId,
          turns: 1,
          cachedReadTokens: res.cachedReadTokens,
          toolCalls: res.toolCalls,
          splitoverTriggered: false,
          retryReasons: [],
          status: "success",
        },
      })
    } catch (err) {
      recordExternalAcpActorFinish({
        actorID,
        sessionDir: auditDir,
        telemetry: {
          agentName: "epochseal-distill",
          acpSessionId,
          turns: 0,
          cachedReadTokens: 0,
          toolCalls: [],
          splitoverTriggered: false,
          retryReasons: [],
          status: "failure",
          error: err instanceof Error ? err.message : String(err),
        },
      })
      throw err
    }

    // Record real SessionTable row with exact upstream AUTO_DISTILL_TITLE
    const now = Date.now()
    Database.use((db) =>
      db
        .insert(SessionTable)
        .values({
          id: distillSessionId,
          project_id: ProjectID.make(projectId),
          parent_id: null,
          title: AUTO_DISTILL_TITLE,
          directory: worktree,
          last_checkpoint_message_id: null,
          time_created: now,
          time_updated: now,
        })
        .run(),
    )

    // Consume candidateSkills -> write SKILL.md under projects/<slug>/distilled-skills/ AND POST :8420 /v3/skill/create!
    const candidateSkills = extractCandidateSkillsFromProject(projectDir, res.textOutput)
    const consumed = await consumeCandidateSkills(
      projectDir,
      projectId,
      convId,
      candidateSkills,
      flagStr(flags, "tdai-url") || undefined,
    )

    const finalBody = fs.existsSync(memPath) ? fs.readFileSync(memPath, "utf-8") : ""
    const eventBus = createProductionEventBus({
      memoryRoot: root,
      projectId,
      journalPath: eventJournalPath,
      tdaiBaseUrl: flagStr(flags, "tdai-url") || undefined,
    })
    const busOut = await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "distill.completed",
        convId,
        domainSlug: projectId,
        acpAgentName: "epochseal-distill",
        artifactPath: consumed.skillsWritten[0] || memPath,
        watermarkStep: 0,
        contentForHash: finalBody + consumed.skillsWritten.join("\n"),
        metadata: {
          projectId,
          acpSessionId,
          title: AUTO_DISTILL_TITLE,
          skillsWrittenCount: consumed.skillsWritten.length,
        },
      }),
    )

    return {
      exitCode: 0,
      payload: {
        ok: true,
        mode: "distill",
        title: AUTO_DISTILL_TITLE,
        intervalDays: cfg.distill?.interval_days ?? 30,
        projectId,
        sessionTableId: distillSessionId,
        acpAgent: "epochseal-distill",
        acpSessionId,
        cachedReadTokens: res.cachedReadTokens,
        promptBytes: distillPromptBytes,
        stopReason: res.stopReason,
        toolCalls: res.toolCalls,
        memoryPath: memPath,
        distilledSkillsDir: consumed.distilledSkillsDir,
        skillsWritten: consumed.skillsWritten,
        candidateSkills: candidateSkills.map((s) => ({ name: s.name, summary: s.summary })),
        tdaiSkillStatuses: consumed.tdaiStatuses,
        busResults: busOut.results,
      },
    }
  }

  return { exitCode: 1, payload: { ok: false, code: "UNKNOWN_COMMAND", cmd } }
}

function flushStdoutAndExit(payload: Record<string, unknown>, exitCode: number): never {
  const buf = Buffer.from(JSON.stringify(payload) + "\n", "utf-8")
  let offset = 0
  while (offset < buf.length) {
    try {
      const written = fs.writeSync(1, buf, offset, buf.length - offset)
      if (written <= 0) break
      offset += written
    } catch (err) {
      const code = (err as { code?: string } | null)?.code
      if (code === "EAGAIN" || code === "EWOULDBLOCK" || code === "EINTR") {
        Bun.sleepSync(1)
        continue
      }
      throw err
    }
  }
  process.exit(exitCode)
}

if (import.meta.main) {
  runEpochMemoryCli(process.argv.slice(2))
    .then(({ exitCode, payload }) => flushStdoutAndExit(payload, exitCode))
    .catch((err) =>
      flushStdoutAndExit(
        {
          ok: false,
          code: "INTERNAL_ERROR",
          detail: err instanceof Error ? err.message : String(err),
        },
        1,
      ),
    )
}

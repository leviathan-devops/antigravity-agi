#!/usr/bin/env bun
/**
 * EpochSeal v6.0 — Official MiMo-Code Memory OS Fast Bun CLI (<40ms cold).
 *
 * Strictly emits single-line JSON on stdout:
 *   exit 0 -> OK
 *   exit 2 -> domain refusal token (PATH_GUARD_VIOLATION, WRITE_GATE_REFUSED, SUBAGENT_PROGRESS_INCOMPLETE)
 *   exit 1 -> internal error
 */
import * as fs from "fs"
import * as path from "path"
import * as os from "os"
import { createHash } from "crypto"

import { Token } from "./util"
import { readBudgetedSectionAware } from "./session/budgeted-read"
import { validateProgress } from "./session/checkpoint-validator"
import { assertAgentWriteSandbox, assertMemoryWriteAllowed } from "./tool/memory-path-guard"
import { isMemoryWriteEnabled } from "./memory/write-gate"
import { resolveProjectId } from "./memory/paths"
import {
  openMemoryDb,
  openHistoryDb,
  reconcileMemoryDb,
  searchMemoryDb,
  ingestTranscriptToHistoryDb,
  searchHistoryDb,
  aroundHistoryDb,
  getHistoryPartDb,
  getCheckpointWatermark,
  atomicWriteFileSync,
} from "./sqlite-driver"
import {
  EpochMemoryEventBus,
  buildMemoryEventEnvelope,
} from "./memory-event-bus"
import {
  writeHydrogenParagonCheckpoint,
  type CurationVerdictV1,
  type WriterMode,
} from "./hydrogen-paragon-writer"

function isSemanticaV7Enabled(): boolean {
  const envVal = (process.env.AGY_ENABLE_SEMANTICA_V7 || "").trim().toLowerCase()
  if (envVal === "1" || envVal === "true" || envVal === "yes" || envVal === "on") return true
  if (envVal === "0" || envVal === "false" || envVal === "no" || envVal === "off") return false
  const cfgPath = (
    process.env.AGY_EPOCHSEAL_CONFIG ||
    path.join(process.env.AGY_STATE_DIR || path.join(os.homedir(), ".gemini", "config", "state"), "epochseal_config.json")
  ).trim()
  if (cfgPath && fs.existsSync(cfgPath)) {
    try {
      const parsed = JSON.parse(fs.readFileSync(cfgPath, "utf-8"))
      if (parsed && typeof parsed === "object" && parsed.enableSemanticaV7 === true) return true
    } catch {
      // default Pure-V6 OFF
    }
  }
  return false
}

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
  try {
    return fs.realpathSync(abs)
  } catch {
    try {
      return path.join(fs.realpathSync(path.dirname(abs)), path.basename(abs))
    } catch {
      return abs
    }
  }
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

const SUBAGENT_PROGRESS_REQUIRED_SECTIONS = [
  "## §1 Task identity",
  "## §2 Subagent intent",
  "## §3 Files and code sections",
  "## §4 Verbatim commands",
  "## §5 Outcome and discoveries",
] as const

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
  "threshold",
  "max-tokens",
  "cc-root",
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
  return path.join(os.homedir(), ".gemini", "config", "state", "epoch-markdown")
}

function migrateLegacyProjectMemorySync(projectDir: string): string {
  const upper = path.join(projectDir, "MEMORY.md")
  const lower = path.join(projectDir, "memory.md")
  if (!fs.existsSync(upper) && fs.existsSync(lower)) {
    try {
      fs.renameSync(lower, upper)
    } catch {
      // race harmless
    }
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

function trimUtf8PreservingStructure(text: string, maxBytes: number, spilledPath: string): string {
  if (Buffer.byteLength(text, "utf-8") <= maxBytes) return text

  const footer = `\n\n[HOOK_STDOUT_SPILLED_TO_FILE] Full bundle persisted at: ${spilledPath}`
  const footerBytes = Buffer.byteLength(footer, "utf-8")
  const budgetBytes = Math.max(256, maxBytes - footerBytes)

  // Drop italic template instruction lines (`_Generated by ..._`) when trimming so actual §1..§11 content survives!
  const lines = text
    .split("\n")
    .filter((ln) => {
      const t = ln.trim()
      if (t.startsWith("_") && t.endsWith("_") && t.length > 16) return false
      return true
    })
  const mustKeep = new Set<number>()
  for (let i = 0; i < lines.length; i++) {
    const t = lines[i].trim()
    if (t.startsWith("# ") || t.startsWith("## ") || /^- See \S+\.md \(\d+/.test(t)) {
      mustKeep.add(i)
    }
  }

  // First try keeping all lines up to budget on clean line boundaries, then include remaining H2 + See pointers
  const chosen: string[] = []
  let usedBytes = 0

  // Reserve bytes for mandatory structural lines (H2 headers + See pointers)
  const mandatoryLines = lines.filter((_, i) => mustKeep.has(i))
  const mandatoryBytes = Buffer.byteLength(mandatoryLines.join("\n"), "utf-8")

  if (mandatoryBytes >= budgetBytes) {
    // Skeleton-only mode: include as many complete H2/See lines as fit without clipping any header mid-line
    for (const ml of mandatoryLines) {
      const b = Buffer.byteLength(ml + "\n", "utf-8")
      if (usedBytes + b > budgetBytes) break
      chosen.push(ml)
      usedBytes += b
    }
    return chosen.join("\n").trimEnd() + footer
  }

  let spareBytes = budgetBytes - mandatoryBytes
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    const b = Buffer.byteLength(line + "\n", "utf-8")
    if (mustKeep.has(i)) {
      chosen.push(line)
      usedBytes += b
    } else if (b <= spareBytes) {
      chosen.push(line)
      usedBytes += b
      spareBytes -= b
    }
  }
  return chosen.join("\n").trimEnd() + footer
}

interface SemanticaBrain4Anchor {
  ok: boolean
  available: boolean
  project?: string
  counts?: { SEALED: number; PROVISIONAL: number; OVERRIDDEN: number }
  topW5?: string[]
  openProvisionals?: string[]
  error?: string
  path?: string
  readMs?: number
}

function resolveContextGraphsRoot(): string {
  const envRoot = (process.env.AGY_CONTEXT_GRAPHS_ROOT || "").trim()
  if (envRoot) return envRoot
  return path.join(os.homedir(), ".antigravity-agi", "data", "context-graphs")
}

function readSemanticaBrain4Anchor(projectId: string, convId = ""): SemanticaBrain4Anchor {
  const t0 = performance.now()
  const root = resolveContextGraphsRoot()
  const normProj = (projectId || "").trim().toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^-|-$/g, "")
  if (!normProj || normProj === "default" || normProj === "workspace") {
    return { ok: true, available: false, readMs: Number((performance.now() - t0).toFixed(2)) }
  }

  let matchedProj = ""
  const regPath = path.join(root, "_registry.json")
  if (fs.existsSync(regPath)) {
    try {
      const reg = JSON.parse(fs.readFileSync(regPath, "utf-8"))
      const projects = reg && typeof reg.projects === "object" && reg.projects ? Object.keys(reg.projects) : []
      if (projects.includes(normProj)) {
        matchedProj = normProj
      } else {
        const nonFail = projects.filter((p) => !p.endsWith("-failures"))
        matchedProj = nonFail.find((p) => normProj.includes(p) || p.includes(normProj)) || ""
      }
    } catch {
      return {
        ok: false,
        available: false,
        error: "ES_SEMANTICA_REGISTRY_CORRUPT",
        path: regPath,
        readMs: Number((performance.now() - t0).toFixed(2)),
      }
    }
  }
  if (!matchedProj) {
    const directLc = path.join(root, normProj, "lifecycle_state.json")
    const directIdx = path.join(root, normProj, "_invariants_index.json")
    if (fs.existsSync(directLc) || fs.existsSync(directIdx)) {
      matchedProj = normProj
    } else {
      return { ok: true, available: false, readMs: Number((performance.now() - t0).toFixed(2)) }
    }
  }

  const pDir = path.join(root, matchedProj)
  const idxPath = path.join(pDir, "_invariants_index.json")
  const lcPath = path.join(pDir, "lifecycle_state.json")
  const lcExists = fs.existsSync(lcPath)
  const lcMtimeMs = lcExists ? Math.floor(fs.statSync(lcPath).mtimeMs) : 0

  let idxObj: any = null
  let idxCorrupt = false
  if (fs.existsSync(idxPath)) {
    try {
      const parsedIdx = JSON.parse(fs.readFileSync(idxPath, "utf-8"))
      if (parsedIdx && typeof parsedIdx === "object" && !Array.isArray(parsedIdx)) {
        idxObj = parsedIdx
      } else {
        idxCorrupt = true
      }
    } catch {
      idxCorrupt = true
    }
  }

  const idxFresh =
    idxObj &&
    typeof idxObj === "object" &&
    (!lcExists || Number(idxObj.lifecycle_mtime_ms || 0) >= lcMtimeMs - 5)

  if (idxFresh && Number(idxObj.provisional_total || 0) === 0) {
    const invs = Array.isArray(idxObj.mechanical_invariants) ? idxObj.mechanical_invariants : []
    const topW5 = invs
      .filter((x: any) => String(x?.weight_tier || "").toUpperCase() === "W5")
      .slice(0, 5)
      .map((x: any) => String(x.canonical_key || x.decision_id || "").slice(0, 48))
      .filter(Boolean)
    return {
      ok: true,
      available: true,
      project: matchedProj,
      counts: {
        SEALED: Number(idxObj.sealed_total || 0),
        PROVISIONAL: Number(idxObj.provisional_total || 0),
        OVERRIDDEN: Number(idxObj.overridden_total || 0),
      },
      topW5,
      openProvisionals: [],
      readMs: Number((performance.now() - t0).toFixed(2)),
    }
  }

  if (!lcExists) {
    if (idxCorrupt) {
      return {
        ok: false,
        available: false,
        project: matchedProj,
        error: "ES_SEMANTICA_STORE_CORRUPT",
        path: idxPath,
        readMs: Number((performance.now() - t0).toFixed(2)),
      }
    }
    return { ok: true, available: false, readMs: Number((performance.now() - t0).toFixed(2)) }
  }

  try {
    const lcObj = JSON.parse(fs.readFileSync(lcPath, "utf-8"))
    if (!lcObj || typeof lcObj.decisions !== "object" || Array.isArray(lcObj.decisions) || !lcObj.decisions) {
      return {
        ok: false,
        available: false,
        project: matchedProj,
        error: "ES_SEMANTICA_STORE_CORRUPT",
        path: lcPath,
        readMs: Number((performance.now() - t0).toFixed(2)),
      }
    }
    let sealed = 0
    let prov = 0
    let over = 0
    const topW5: string[] = []
    const openProvisionals: string[] = []
    for (const [did, rawRec] of Object.entries<any>(lcObj.decisions)) {
      if (!rawRec || typeof rawRec !== "object") continue
      const lc = String(rawRec.lifecycle || "SEALED").toUpperCase()
      if (lc === "SEALED") {
        sealed += 1
        if (String(rawRec.weight_tier || "").toUpperCase() === "W5" && topW5.length < 5) {
          topW5.push(String(rawRec.canonical_key || did).slice(0, 48))
        }
      } else if (lc === "PROVISIONAL") {
        prov += 1
        if (!convId || String(rawRec.creator_session || "") === convId) {
          openProvisionals.push(String(rawRec.decision_id || did))
        }
      } else if (lc === "OVERRIDDEN") {
        over += 1
      }
    }
    return {
      ok: true,
      available: true,
      project: matchedProj,
      counts: { SEALED: sealed, PROVISIONAL: prov, OVERRIDDEN: over },
      topW5,
      openProvisionals,
      readMs: Number((performance.now() - t0).toFixed(2)),
    }
  } catch {
    return {
      ok: false,
      available: false,
      project: matchedProj,
      error: "ES_SEMANTICA_STORE_CORRUPT",
      path: lcPath,
      readMs: Number((performance.now() - t0).toFixed(2)),
    }
  }
}

function countPendingSemanticaQueue(projectDir: string): number {
  const qPath = path.join(projectDir, "semantica_promotion_queue.jsonl")
  if (!fs.existsSync(qPath)) return 0
  let pending = 0
  for (const ln of fs.readFileSync(qPath, "utf-8").split("\n")) {
    const s = ln.trim()
    if (!s) continue
    try {
      const row = JSON.parse(s)
      if (String(row?.status || "PENDING").toUpperCase() === "PENDING") pending += 1
    } catch {
      // ignore malformed count; promote reports loud SEMANTICA_QUEUE_CORRUPT
    }
  }
  return pending
}

function renderSemanticaAnchorMarkdown(anchor: SemanticaBrain4Anchor): string {
  if (!anchor.ok) {
    return `## Brain-4 Semantica Anchor\n- [${anchor.error || "ES_SEMANTICA_STORE_CORRUPT"}: ${anchor.path || "unknown"}]`
  }
  if (!anchor.available || !anchor.project) return ""
  const c = anchor.counts || { SEALED: 0, PROVISIONAL: 0, OVERRIDDEN: 0 }
  const lines = [
    "## Brain-4 Semantica Anchor",
    `- graph: semantica://${anchor.project} | SEALED=${c.SEALED} PROV=${c.PROVISIONAL} OVERRIDDEN=${c.OVERRIDDEN}`,
  ]
  if (anchor.topW5 && anchor.topW5.length > 0) {
    lines.push(`- w5_keys: ${anchor.topW5.join(", ")}`)
  }
  if (anchor.openProvisionals && anchor.openProvisionals.length > 0) {
    lines.push(`- open_provisional: ${anchor.openProvisionals.join(", ")}`)
  }
  lines.push(`- query: semantica_query_decisions(project="${anchor.project}")`)
  return lines.join("\n")
}

export async function runEpochMemoryCli(argv: string[]): Promise<{ exitCode: number; payload: Record<string, unknown> }> {
  const { cmd, flags } = parseFlags(argv)
  const root = path.resolve(flagStr(flags, "root", defaultMemoryRoot()))
  const memoryDbPath = path.join(root, ".db", "memory_fts.sqlite")
  const historyDbPath = path.join(root, ".db", "history_fts.sqlite")
  const eventJournalPath = path.join(root, ".db", "memory_events.jsonl")

  if (!cmd) {
    return { exitCode: 1, payload: { ok: false, code: "MISSING_COMMAND", commands: ["status", "rebuild-bundle", "write-checkpoint", "check-subagent-progress", "guard-path", "search", "ingest-history", "history", "dream", "distill"] } }
  }

  const resolveEffectiveProjectId = (rawProject: string, rawDomain: string, worktree?: string): string => {
    const isGenericProj = (p: string) =>
      !p || p === "default" || p === "workspace"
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

      const v7On = isSemanticaV7Enabled()
      const payload: Record<string, unknown> = {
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
        semanticaV7Enabled: v7On,
      }
      if (v7On) {
        payload.semanticaAnchor = readSemanticaBrain4Anchor(projectId, convId)
        payload.semanticaQueuePending = countPendingSemanticaQueue(projectDir)
      }

      return {
        exitCode: 0,
        payload,
      }
    } finally {
      memDb.close()
    }
  }

  if (cmd === "rebuild-bundle") {
    const convId = flagStr(flags, "conv") || flagStr(flags, "session")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), flagStr(flags, "worktree"))
    const maxBytes = flagNum(flags, "max-bytes", flagNum(flags, "budget-chars", 14_336))
    const sessionDir = convId ? path.join(root, "sessions", convId) : ""
    const projectDir = path.join(root, "projects", projectId)
    const globalMemPath = path.join(root, "global", "MEMORY.md")
    const projectMemPath = migrateLegacyProjectMemorySync(projectDir)
    const ckptPath = sessionDir ? path.join(sessionDir, "checkpoint.md") : ""
    const pinsPath = sessionDir ? path.join(sessionDir, "decisions-and-pins.md") : ""
    const handoverPath = sessionDir ? path.join(sessionDir, "handover-inbox.md") : ""

    // Proportional per-doc UTF-8 byte & token caps so SESSION_CHECKPOINT (checkpoint.md) + PROJECT_MEMORY
    // BOTH survive inside compact Slot 2b budgets (~1520 bytes) with REAL content (zero empty-heading collapse
    // on large checkpoints, zero mid-word cuts — D-M3, D-M16, D-M17, D-H2).
    const trimLineAtWord = (line: string, maxB: number): string => {
      if (Buffer.byteLength(line, "utf-8") <= maxB) return line
      let cut = line
      while (cut.length > 16 && Buffer.byteLength(cut + "…", "utf-8") > maxB) {
        cut = cut.slice(0, Math.max(16, cut.length - Math.max(4, Math.floor((Buffer.byteLength(cut, "utf-8") - maxB) / 2))))
      }
      const sp = cut.lastIndexOf(" ")
      if (sp > 20) cut = cut.slice(0, sp)
      return cut.trimEnd().replace(/[,;:\-]+$/, "") + "…"
    }

    const buildCheckpointExecutiveDigest = (fullDisk: string, filePath: string, byteCap: number): string => {
      const seePtrs = extractSeePointers(fullDisk).slice(0, 2)
      const footerLines = [...seePtrs, `→ Full checkpoint: read("${filePath}")`]
      const footer = footerLines.join("\n")
      const footerBytes = Buffer.byteLength(footer + "\n", "utf-8")
      const usable = Math.max(160, byteCap - footerBytes - 16)
      const out: string[] = []
      let used = 0
      const pushLine = (ln: string, perLineMax = 190): boolean => {
        const clean = trimLineAtWord(ln.trim(), Math.min(perLineMax, Math.max(48, usable - used - 2)))
        const b = Buffer.byteLength(clean + "\n", "utf-8")
        if (!clean || used + b > usable) return false
        out.push(clean)
        used += b
        return true
      }
      const secTargets: Array<{ num: string; heading: string; maxItems: number; lineCap: number }> = [
        { num: "1", heading: "## §1 Active intent", maxItems: 1, lineCap: 185 },
        { num: "2", heading: "## §2 Next concrete action", maxItems: 1, lineCap: 185 },
        { num: "3", heading: "## §3 Directives (this session)", maxItems: 2, lineCap: 135 },
        { num: "5", heading: "## §5 Current work", maxItems: 1, lineCap: 140 },
        { num: "7", heading: "## §7 Discovered knowledge", maxItems: 2, lineCap: 145 },
      ]
      for (const st of secTargets) {
        const re = new RegExp(`^## §${st.num} [^\\n]*\\n([\\s\\S]*?)(?=^## |(?![\\s\\S]))`, "m")
        const m = fullDisk.match(re)
        if (!m) continue
        const items = m[1]
          .split("\n")
          .map((l) => l.trim())
          .filter((l) => l && !(l.startsWith("_") && l.endsWith("_") && l.length > 16))
        if (items.length === 0) continue
        const cleanedItems: string[] = []
        for (const it of items) {
          if (cleanedItems.length >= st.maxItems) break
          const cleanedItem = it.replace(/^>\s*/, "").replace(/^[-*]\s+/, "")
          if (!cleanedItem || cleanedItem.length < 6) continue
          cleanedItems.push(cleanedItem)
        }
        if (cleanedItems.length === 0) continue
        const hBytes = Buffer.byteLength(st.heading + "\n", "utf-8")
        if (used + hBytes + 28 > usable) break
        out.push(st.heading)
        used += hBytes
        for (const ci of cleanedItems) {
          if (!pushLine(`- ${ci}`, st.lineCap)) break
        }
        if (used >= usable - 40) break
      }
      if (out.length === 0) {
        for (const ln of fullDisk.split("\n").map((l) => l.trim()).filter(Boolean)) {
          if (!pushLine(ln, 160)) break
        }
      }
      out.push(footer)
      return out.join("\n").trim()
    }

    const compactSliceLines = (raw: string, byteCap: number, preferTail = false): string => {
      if (Buffer.byteLength(raw, "utf-8") <= byteCap) return raw.trim()
      const lines = raw
        .split("\n")
        .filter((ln) => {
          const tr = ln.trim()
          if (tr.startsWith("_") && tr.endsWith("_") && tr.length > 16) return false
          return true
        })
      if (preferTail) {
        // Keep headings + archive - See pointer + trimmed newest bullets so fresh MEMORY.md discoveries ALWAYS fit (D-M17)
        const headings = lines.filter((l) => l.trim().startsWith("# ") || l.trim().startsWith("## "))
        const seeLines = lines.filter((l) => l.trim().startsWith("- See "))
        const bullets = lines.filter(
          (l) => !l.trim().startsWith("# ") && !l.trim().startsWith("## ") && !l.trim().startsWith("- See ") && l.trim(),
        )
        const outHead: string[] = []
        let used = 0
        for (const h of headings.slice(0, 2)) {
          const b = Buffer.byteLength(h + "\n", "utf-8")
          if (used + b > Math.floor(byteCap * 0.30)) break
          outHead.push(h)
          used += b
        }
        const reservedSee = seeLines.length > 0 ? trimLineAtWord(seeLines[seeLines.length - 1].trim(), 110) : ""
        const seeCost = reservedSee ? Buffer.byteLength(reservedSee + "\n", "utf-8") : 0
        const bulletBudget = Math.max(80, byteCap - used - seeCost)
        let bulletUsed = 0
        const pickedTail: string[] = []
        const perBulletCap = Math.min(165, Math.max(95, Math.floor(bulletBudget / 2)))
        for (let i = bullets.length - 1; i >= 0; i--) {
          const trimmed = trimLineAtWord(bullets[i].trim(), perBulletCap)
          const b = Buffer.byteLength(trimmed + "\n", "utf-8")
          if (bulletUsed + b > bulletBudget) break
          pickedTail.unshift(trimmed)
          bulletUsed += b
          if (pickedTail.length >= 4) break
        }
        const combined = [...outHead, ...pickedTail, ...(reservedSee ? [reservedSee] : [])]
        if (combined.length > outHead.length) return combined.join("\n").trim()
      }
      const out: string[] = []
      let used = 0
      for (const ln of lines) {
        const b = Buffer.byteLength(ln + "\n", "utf-8")
        if (used + b > byteCap) {
          if (out.length === 0) {
            out.push(trimLineAtWord(ln, Math.max(40, byteCap - 8)))
          }
          break
        }
        out.push(ln)
        used += b
      }
      return out.join("\n").trim()
    }

    const budgetTokens = Math.max(200, Math.floor(maxBytes / 4))
    const parts: string[] = []
    const fullRawParts: string[] = []
    const sectionsIncluded: string[] = []
    const sourcesLoaded: string[] = []

    const loadDoc = async (label: string, filePath: string, tokBudget: number, byteCap?: number, preferTail = false) => {
      if (!filePath || !fs.existsSync(filePath)) return
      const fullDisk = fs.readFileSync(filePath, "utf-8").trim()
      if (!fullDisk) return
      fullRawParts.push(`<!-- ${label}: ${filePath} -->\n${fullDisk}`)
      let cleaned = ""
      if (label === "SESSION_CHECKPOINT" && byteCap && byteCap > 0 && Buffer.byteLength(fullDisk, "utf-8") > byteCap) {
        cleaned = buildCheckpointExecutiveDigest(fullDisk, filePath, byteCap)
      } else {
        const readRes = await readBudgetedSectionAware(filePath, Math.max(80, tokBudget))
        cleaned = (readRes?.text || fullDisk).replace(/\n*⚠️ Truncated at ~[\s\S]*$/m, "").trim()
        if (label === "SESSION_CHECKPOINT" && /Only structure shown\./i.test(cleaned)) {
          cleaned = buildCheckpointExecutiveDigest(fullDisk, filePath, byteCap || Math.max(900, tokBudget * 4))
        } else if (byteCap && byteCap > 0) {
          cleaned = compactSliceLines(preferTail ? fullDisk : cleaned, byteCap, preferTail)
        }
      }
      if (!cleaned) return
      sourcesLoaded.push(filePath)
      parts.push(`<!-- ${label}: ${filePath} -->\n${cleaned}`)
      sectionsIncluded.push(...extractH2Headers(cleaned))
    }

    // SESSION_CHECKPOINT FIRST (50%) + PROJECT_MEMORY (34%, newest tail) + HANDOVER/PINS/GLOBAL (16%)
    const ckptCap = maxBytes <= 4096 ? Math.floor(maxBytes * 0.50) : undefined
    const memCap = maxBytes <= 4096 ? Math.floor(maxBytes * 0.34) : undefined
    const auxCap = maxBytes <= 4096 ? Math.floor(maxBytes * 0.12) : undefined
    await loadDoc("SESSION_CHECKPOINT", ckptPath, Math.floor(budgetTokens * 0.50), ckptCap, false)
    await loadDoc("PROJECT_MEMORY", projectMemPath, Math.floor(budgetTokens * 0.34), memCap, true)
    await loadDoc("HANDOVER_INBOX", handoverPath, Math.floor(budgetTokens * 0.06), auxCap, false)
    await loadDoc("DECISIONS_AND_PINS", pinsPath, Math.floor(budgetTokens * 0.05), auxCap, false)
    await loadDoc("GLOBAL_MEMORY", globalMemPath, Math.floor(budgetTokens * 0.05), auxCap, false)

    // EpochSeal v7.0 T7: Hydrate RO Brain-4 Semantica anchor ONLY when V7 opt-in is enabled (benched OFF in Pure V6)
    const v7On = isSemanticaV7Enabled()
    let semanticaAnchor: SemanticaBrain4Anchor | undefined
    if (v7On) {
      semanticaAnchor = readSemanticaBrain4Anchor(projectId, convId)
      const semMd = renderSemanticaAnchorMarkdown(semanticaAnchor)
      if (semMd) {
        const semBlock = `<!-- BRAIN4_SEMANTICA_ANCHOR: semantica://${semanticaAnchor.project || projectId} -->\n${semMd}`
        parts.push(semBlock)
        fullRawParts.push(semBlock)
        sectionsIncluded.push("## Brain-4 Semantica Anchor")
        if (semanticaAnchor.project) {
          sourcesLoaded.push(`semantica://${semanticaAnchor.project}`)
        }
      }
    }

    const fullBundle = parts.join("\n\n").trim()
    const rawUnclipped = fullRawParts.join("\n\n").trim()
    const fullBytes = Buffer.byteLength(rawUnclipped || fullBundle, "utf-8")
    let bundleText = fullBundle
    let spilledPath: string | null = null

    if (fullBytes > maxBytes) {
      if (sessionDir) {
        spilledPath = path.join(sessionDir, "last-wakeup-full.md")
        atomicWriteFileSync(spilledPath, (rawUnclipped || fullBundle) + "\n")
      }
      if (Buffer.byteLength(fullBundle, "utf-8") > maxBytes) {
        bundleText = trimUtf8PreservingStructure(fullBundle, maxBytes, spilledPath ?? ckptPath)
      }
    }

    let realWatermark = 0
    if (convId) {
      try {
        const wmDb = openMemoryDb(memoryDbPath)
        try {
          realWatermark = getCheckpointWatermark(wmDb, convId)?.last_checkpoint_step ?? 0
        } finally {
          wmDb.close()
        }
      } catch {
        realWatermark = 0
      }
    }

    const eventBus = new EpochMemoryEventBus({ journalPath: eventJournalPath })
    await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "rebuild.triggered",
        convId,
        artifactPath: spilledPath ?? ckptPath,
        watermarkStep: realWatermark,
        contentForHash: bundleText,
        metadata: { maxBytes, fullBytes, returnedBytes: Buffer.byteLength(bundleText, "utf-8") },
      }),
    )

    const outPayload: Record<string, unknown> = {
      ok: true,
      convId,
      projectId,
      bundleText,
      spilledPath,
      fullBytes,
      returnedBytes: Buffer.byteLength(bundleText, "utf-8"),
      tokens: Token.estimate(bundleText),
      sectionsIncluded: [...new Set(sectionsIncluded)],
      seePointersPreserved: extractSeePointers(bundleText),
      sourcesLoaded,
    }
    if (v7On && semanticaAnchor) {
      outPayload.semanticaAnchor = semanticaAnchor
    }

    return {
      exitCode: 0,
      payload: outPayload,
    }
  }

  if (cmd === "write-checkpoint") {
    const convId = flagStr(flags, "conv")
    const domainSlug = flagStr(flags, "domain") || undefined
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), domainSlug || "")
    const transcriptPath = flagStr(flags, "transcript") || undefined
    const curatedJsonPath = flagStr(flags, "curated-json") || ""
    const threshold = flagNum(flags, "threshold", 40)
    const mode = (flagStr(flags, "mode", "auto") as WriterMode) || "auto"
    const worktree = flagStr(flags, "worktree") || undefined
    const simulateOverflow = flagBool(flags, "simulate-overflow", false)
    const maxTokens = flagNum(flags, "max-tokens", 11_000)

    if (!convId) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_ID" } }
    }

    let curatedVerdict: CurationVerdictV1 | undefined
    if (curatedJsonPath) {
      if (!fs.existsSync(curatedJsonPath)) {
        return { exitCode: 2, payload: { ok: false, code: "CURATED_JSON_NOT_FOUND", path: curatedJsonPath } }
      }
      try {
        const parsed = JSON.parse(fs.readFileSync(curatedJsonPath, "utf-8"))
        if (
          parsed &&
          typeof parsed === "object" &&
          parsed.schema === "CurationVerdictV1" &&
          typeof parsed.receipt_sha16 === "string" &&
          /^[0-9a-f]{12,64}$/i.test(parsed.receipt_sha16.trim()) &&
          Array.isArray(parsed.kept)
        ) {
          curatedVerdict = parsed as CurationVerdictV1
        } else {
          return { exitCode: 2, payload: { ok: false, code: "CURATED_JSON_INVALID_SCHEMA", path: curatedJsonPath } }
        }
      } catch (err) {
        return {
          exitCode: 2,
          payload: { ok: false, code: "CURATED_JSON_PARSE_ERROR", detail: err instanceof Error ? err.message : String(err) },
        }
      }
    }

    const memDb = openMemoryDb(memoryDbPath)
    try {
      const eventBus = new EpochMemoryEventBus({ journalPath: eventJournalPath })
      const res = await writeHydrogenParagonCheckpoint({
        convId,
        projectId,
        domainSlug,
        transcriptPath,
        memoryRoot: root,
        memoryDb: memDb,
        threshold,
        mode,
        worktree,
        eventBus,
        curatedVerdict,
        simulateOverflow,
        maxCheckpointTokens: maxTokens,
      })
      // Eagerly reconcile FTS5 memory_fts right after commit so memory_fts is NEVER stuck at 0!
      let reconciled: unknown = null
      let reconcileError: string | null = null
      if (res.ok) {
        try {
          reconciled = await reconcileMemoryDb(memDb, { mimo: root })
        } catch (err) {
          reconcileError = err instanceof Error ? err.message : String(err)
        }
      }
      // Clean up any legacy stray 0-byte root history_fts.sqlite outside .db/
      const strayRootHist = path.join(root, "history_fts.sqlite")
      try {
        if (fs.existsSync(strayRootHist) && fs.statSync(strayRootHist).size === 0) {
          fs.unlinkSync(strayRootHist)
        }
      } catch {
        // ignore
      }
      return {
        exitCode: res.ok ? 0 : 2,
        payload: { ...res, reconciled, reconcileError },
      }
    } finally {
      memDb.close()
    }
  }

  if (cmd === "check-subagent-progress") {
    const convId = flagStr(flags, "conv")
    const taskId = flagStr(flags, "task")
    const canWrite = flags["can-write"] === undefined ? true : flagBool(flags, "can-write", true)
    const disableWrite = flagBool(flags, "disable-write", false)

    if (!convId || !taskId) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_OR_TASK" } }
    }
    if (canWrite === false) {
      return { exitCode: 0, payload: { ok: true, skipped: true, reason: "READ_ONLY_SUBAGENT" } }
    }
    if (!isMemoryWriteEnabled({ memory: { disable_write: disableWrite } })) {
      return { exitCode: 0, payload: { ok: true, skipped: true, reason: "MEMORY_WRITE_DISABLED" } }
    }

    const filePath = path.join(root, "sessions", convId, "tasks", taskId, "progress.md")
    if (!fs.existsSync(filePath)) {
      return {
        exitCode: 2,
        payload: {
          ok: false,
          code: "SUBAGENT_PROGRESS_INCOMPLETE",
          reason: "missing",
          filePath,
          missingHeadings: [...SUBAGENT_PROGRESS_REQUIRED_SECTIONS],
        },
      }
    }

    const body = fs.readFileSync(filePath, "utf-8")
    const missing = SUBAGENT_PROGRESS_REQUIRED_SECTIONS.filter((h) => !body.includes(h))
    if (missing.length > 0) {
      return {
        exitCode: 2,
        payload: {
          ok: false,
          code: "SUBAGENT_PROGRESS_INCOMPLETE",
          reason: "incomplete",
          filePath,
          missingHeadings: missing,
        },
      }
    }

    const progressWarnings = validateProgress(body, `tasks/${taskId}/progress.md`)
    // Inject / refresh runtime-owned frontmatter atomically
    const writtenAt = Date.now()
    const fmBlock = `---\nwritten-at: ${writtenAt}\n---\n`
    const existingFm = body.match(/^---\n[\s\S]*?\n---\n/)
    const updatedBody = existingFm ? fmBlock + body.slice(existingFm[0].length) : fmBlock + body
    atomicWriteFileSync(filePath, updatedBody)

    const eventBus = new EpochMemoryEventBus({ journalPath: eventJournalPath })
    await eventBus.emit(
      buildMemoryEventEnvelope({
        kind: "task.done",
        convId,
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
    const disableWrite = flagBool(flags, "disable-write", false)
    const writeEnabled = isMemoryWriteEnabled({ memory: { disable_write: disableWrite } })

    try {
      // Adapter-level guard (zero edits to immutable 51-file tool/memory-path-guard.ts):
      // Resolves symlinks and protects durable-facts.md, checkpoint.md, .raw-extract-trace.jsonl,
      // internal .db/, and foreign session directories from main-agent writes (D-H1).
      const resolvedTarget = resolveRealOrParent(targetPath)
      const guardReason = getProtectedSessionGuardReason(resolvedTarget, root, convId, agentName)
      if (guardReason === "ALLOW_CHECKPOINT_WRITER") {
        if (!writeEnabled) {
          throw new Error("Memory WRITING is disabled for this session")
        }
        return {
          exitCode: 0,
          payload: {
            ok: true,
            allowed: true,
            role: agentName,
            target: resolvedTarget,
            writeEnabled,
          },
        }
      }
      if (guardReason) {
        throw new Error(guardReason)
      }
      assertAgentWriteSandbox({
        target: resolvedTarget,
        agentName,
        memoryRoot: root,
        worktree,
      })
      assertMemoryWriteAllowed({
        target: resolvedTarget,
        agentName,
        memoryRoot: root,
        projectID: projectId as never,
        sessionID: convId as never,
        taskId,
        writeEnabled,
      })
      return {
        exitCode: 0,
        payload: {
          ok: true,
          allowed: true,
          role: agentName,
          target: resolvedTarget,
          writeEnabled,
        },
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err)
      const code = msg.includes("Memory WRITING is disabled")
        ? "WRITE_GATE_REFUSED"
        : "PATH_GUARD_VIOLATION"
      return {
        exitCode: 2,
        payload: {
          ok: false,
          allowed: false,
          code,
          role: agentName,
          target: targetPath,
          detail: msg,
        },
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
    const memDb = openMemoryDb(memoryDbPath)
    try {
      const reconciled = await reconcileMemoryDb(memDb, { mimo: root, cc: ccRoot })
      const hits = searchMemoryDb(memDb, {
        query,
        scope,
        scope_id: scopeId,
        project,
        conv_id: convId,
        type,
        limit,
      })
      return {
        exitCode: 0,
        payload: { ok: true, query, project: project ?? null, convId: convId ?? null, reconciled, count: hits.length, hits },
      }
    } finally {
      memDb.close()
    }
  }

  if (cmd === "ingest-history") {
    const convId = flagStr(flags, "conv")
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), flagStr(flags, "worktree"))
    const transcriptPath = flagStr(flags, "transcript")
    if (!convId || !transcriptPath) {
      return { exitCode: 1, payload: { ok: false, code: "MISSING_CONV_OR_TRANSCRIPT" } }
    }
    const histDb = openHistoryDb(historyDbPath)
    try {
      const stats = await ingestTranscriptToHistoryDb(histDb, {
        convId,
        projectId,
        transcriptPath,
      })
      return { exitCode: 0, payload: { ok: true, convId, projectId, ...stats } }
    } finally {
      histDb.close()
    }
  }

  if (cmd === "history") {
    const mode = flagStr(flags, "mode", "search")
    const histDb = openHistoryDb(historyDbPath)
    try {
      if (mode === "search") {
        const query = flagStr(flags, "query")
        const rawProj = flagStr(flags, "project")
        const projectId = rawProj ? canonicalProjectSlug(rawProj) : undefined
        const sessionId = flagStr(flags, "conv") || flagStr(flags, "session") || undefined
        const toolName = flagStr(flags, "tool") || undefined
        const limit = flagNum(flags, "limit", 10)
        const hits = searchHistoryDb(histDb, {
          query,
          project_id: projectId,
          session_id: sessionId,
          tool_name: toolName,
          limit,
        })
        return { exitCode: 0, payload: { ok: true, mode, query, count: hits.length, hits } }
      }
      if (mode === "around") {
        const messageId = flagStr(flags, "message-id")
        const before = flagNum(flags, "before", 5)
        const after = flagNum(flags, "after", 5)
        const res = aroundHistoryDb(histDb, { message_id: messageId, before, after })
        return { exitCode: 0, payload: { ok: true, mode, ...res } }
      }
      if (mode === "get") {
        const partId = flagStr(flags, "part-id")
        const offset = flagNum(flags, "offset", 0)
        const length = flagNum(flags, "length", 4000)
        const res = getHistoryPartDb(histDb, { part_id: partId, offset, length })
        if (!res) {
          return { exitCode: 2, payload: { ok: false, code: "HISTORY_PART_NOT_FOUND", part_id: partId } }
        }
        return { exitCode: 0, payload: { ok: true, mode, ...res } }
      }
      return { exitCode: 1, payload: { ok: false, code: "UNKNOWN_HISTORY_MODE", mode } }
    } finally {
      histDb.close()
    }
  }

  if (cmd === "dream" || cmd === "distill") {
    const worktree = flagStr(flags, "worktree", process.cwd())
    const projectId = resolveEffectiveProjectId(flagStr(flags, "project"), flagStr(flags, "domain"), worktree)
    const convId = flagStr(flags, "conv")
    const projectDir = path.join(root, "projects", projectId)
    fs.mkdirSync(projectDir, { recursive: true })
    const memPath = migrateLegacyProjectMemorySync(projectDir)
    let body = fs.existsSync(memPath) ? fs.readFileSync(memPath, "utf-8") : ""

    const normalizeMemoryDedupKey = (line: string): string =>
      line
        .trim()
        .replace(/^[-*>\s]+/, "")
        .replace(/…/g, "...")
        .replace(/\.{3,}$/, "")
        .replace(/\*\*/g, "")
        .replace(/\s+/g, " ")
        .toLowerCase()
        .slice(0, 140)

    const isTransientNoiseLine = (line: string): boolean => {
      const tr = line.trim()
      if (!tr) return false
      if (/^- Step \d+:/i.test(tr)) return true
      if (/tool call denied by pre-tool hook/i.test(tr)) return true
      if (/\[TURN-0 SNAPCOMPACT WAKEUP/i.test(tr)) return true
      if (/\b(?:NO_WINDOW_BOUND|APP_EXITED|SESSION_FOREIGN|BAD_ID)\b/.test(tr)) return true
      if (/\[row=\d+\|step=\d+\|/i.test(tr)) return true
      if (/\[CURATION FALLBACK\]|\[EXTRACT \|/i.test(tr)) return true
      const bare = tr.replace(/^[-*>\s]+/, "")
      if (/^learning proposal approved\b/i.test(bare)) return true
      if (/\b(?:i honestly haven't read it|i'm just going to trust you|give me the \/goal-prompt)\b/i.test(bare)) return true
      return false
    }

    const shardName = "MEMORY-dream-archive.md"
    const archivePath = path.join(projectDir, shardName)
    const archivedDedupKeys = new Set<string>()
    if (fs.existsSync(archivePath)) {
      for (const aLn of fs.readFileSync(archivePath, "utf-8").split("\n")) {
        const tr = aLn.trim()
        if (tr.startsWith("- ")) {
          const dk = normalizeMemoryDedupKey(tr)
          if (dk) archivedDedupKeys.add(dk)
        }
      }
    }

    // Strip any legacy empty `(0 entries)` spillover pointers, deduplicate archive pointers (EN-19),
    // deduplicate `...` vs `…` legacy variants (D-M4), and scrub transient §8 / raw chat noise (EN-31)
    const cleanedExistingLines: string[] = []
    const existingDedupKeys = new Set<string>()
    let sawArchivePtr = false
    let cleanedDirty = false
    let scrubbedNoiseCount = 0
    for (const rawLn of body.split("\n")) {
      const tr = rawLn.trim()
      if (/^- See MEMORY-dream-archive\.md \(0 entries\)/i.test(tr)) {
        cleanedDirty = true
        continue
      }
      if (/^- See MEMORY-dream-archive\.md \(\d+ entries\)/i.test(tr)) {
        if (sawArchivePtr) {
          cleanedDirty = true
          continue
        }
        sawArchivePtr = true
        cleanedExistingLines.push(rawLn)
        continue
      }
      if (isTransientNoiseLine(tr)) {
        cleanedDirty = true
        scrubbedNoiseCount += 1
        continue
      }
      if (tr.startsWith("- ")) {
        const dk = normalizeMemoryDedupKey(tr)
        if (dk && existingDedupKeys.has(dk)) {
          cleanedDirty = true
          scrubbedNoiseCount += 1
          continue
        }
        if (dk) existingDedupKeys.add(dk)
      }
      cleanedExistingLines.push(rawLn)
    }
    if (cleanedDirty) {
      body = cleanedExistingLines.join("\n").replace(/\n{3,}/g, "\n\n").trimEnd() + "\n"
      atomicWriteFileSync(memPath, body)
    }

    // On /distill (or empty MEMORY.md), promote deduplicated durable §7 & §10 bullets ONLY (NEVER §8 transient errors!)
    // Deduplicate against BOTH MEMORY.md AND MEMORY-dream-archive.md (preventing zombie re-promotion, D-M4),
    // and APPEND fresh bullets chronologically at the bottom (oldest-at-top archived first; newest-at-bottom prioritized by preferTail).
    const v7On = isSemanticaV7Enabled()
    let promotedCount = 0
    let semanticaCandidatesQueued = 0
    const semanticaQueuePath = path.join(projectDir, "semantica_promotion_queue.jsonl")
    const queuedItems: Array<{ section: string; text: string }> = []
    if (convId) {
      const ckptPath = path.join(root, "sessions", convId, "checkpoint.md")
      if (fs.existsSync(ckptPath)) {
        const ckpt = fs.readFileSync(ckptPath, "utf-8")
        const secMatches = [...ckpt.matchAll(/^## (§(?:7|10) [^\n]+)\n([\s\S]*?)(?=^## |(?![\s\S]))/gm)]
        const toAdd: string[] = []
        for (const sm of secMatches) {
          const secTitle = sm[1].trim()
          for (const rawLn of sm[2].split("\n")) {
            const ln = rawLn.trim()
            if (!ln.startsWith("- ") || ln.length < 14 || ln.startsWith("- See ")) continue
            if (/<USER_REQUEST>|<CONTEXT_SUMMARY>|<SYSTEM_MESSAGE>/i.test(ln)) continue
            if (isTransientNoiseLine(ln)) continue
            const dk = normalizeMemoryDedupKey(ln)
            if (!dk) continue
            queuedItems.push({ section: secTitle, text: ln })
            if (!existingDedupKeys.has(dk) && !archivedDedupKeys.has(dk)) {
              existingDedupKeys.add(dk)
              toAdd.push(ln)
            }
          }
        }
        if (toAdd.length > 0) {
          const freshBlock = toAdd.slice(0, 30)
          if (!body.trim()) {
            body = `# Project Memory — ${projectId}\n\n## Discovered durable knowledge\n`
          }
          // Append chronologically (oldest-at-top -> newest-at-bottom); because archivedDedupKeys
          // blocks zombie re-promotion, newest discoveries stay safely at the bottom (D-M4).
          const existingPtrLines: string[] = []
          const bodyWithoutPtr = body
            .split("\n")
            .filter((ln) => {
              if (/^- See MEMORY-dream-archive\.md \(\d+ entries\)/i.test(ln.trim())) {
                existingPtrLines.push(ln.trim())
                return false
              }
              return true
            })
            .join("\n")
            .trimEnd()
          body =
            bodyWithoutPtr +
            "\n" +
            freshBlock.join("\n") +
            (existingPtrLines.length ? `\n\n${existingPtrLines[0]}\n` : "\n")
          atomicWriteFileSync(memPath, body)
          promotedCount = freshBlock.length
        }
        if (v7On && queuedItems.length > 0) {
          const existingQueueIds = new Set<string>()
          const existingQueueLines: string[] = []
          if (fs.existsSync(semanticaQueuePath)) {
            for (const qln of fs.readFileSync(semanticaQueuePath, "utf-8").split("\n")) {
              const s = qln.trim()
              if (!s) continue
              existingQueueLines.push(s)
              try {
                const parsed = JSON.parse(s)
                if (parsed?.id) existingQueueIds.add(String(parsed.id))
              } catch {
                // preserve existing raw line
              }
            }
          }
          const nowIso = new Date().toISOString()
          for (const item of queuedItems.slice(0, 30)) {
            const cid =
              "promo-" +
              createHash("sha256")
                .update(`${projectId}\n${item.section}\n${item.text}`)
                .digest("hex")
                .slice(0, 16)
            if (existingQueueIds.has(cid)) continue
            existingQueueIds.add(cid)
            const cited = [...item.text.matchAll(/\/(?:home|tmp|var|etc|opt|usr)\/[A-Za-z0-9._/-]+/g)]
              .map((m) => m[0])
              .filter((p) => fs.existsSync(p))
            const evRefs = [...new Set([ckptPath, ...cited])]
            existingQueueLines.push(
              JSON.stringify({
                id: cid,
                project: projectId,
                convId,
                section: item.section,
                text: item.text,
                evidenceRefs: evRefs,
                status: "PENDING",
                createdAt: nowIso,
              }),
            )
            semanticaCandidatesQueued += 1
          }
          if (semanticaCandidatesQueued > 0) {
            atomicWriteFileSync(semanticaQueuePath, existingQueueLines.join("\n") + "\n")
          }
        }
      }
    }

    // Verify cited absolute paths on disk; flag stale citations without hallucinating
    const citedPaths = [...new Set([...body.matchAll(/\/(?:home|tmp|var|etc|opt|usr)\/[A-Za-z0-9._/-]+/g)].map((m) => m[0]))]
    const verifiedPaths: string[] = []
    const stalePaths: string[] = []
    for (const p of citedPaths) {
      if (fs.existsSync(p)) verifiedPaths.push(p)
      else stalePaths.push(p)
    }

    // EN-19 Byte-Safe Spillover (D-M4/D-M10): enforce BOTH <=180 lines AND <=9,600 bytes;
    // preserve ALL `## ` section headings and archive OLDEST entries from the TOP (chronological FIFO),
    // while archive-aware dedup prevents zombie bullets from ever cycling back to the bottom!
    let trimmed = false
    let finalBody = body
    const rawLines = body.split("\n").filter((ln) => !/^- See MEMORY-dream-archive\.md \(\d+ entries\)/i.test(ln.trim()))
    if (rawLines.length > 200 || Buffer.byteLength(body, "utf-8") > 10_240) {
      const keptLines = [...rawLines]
      const spilled: string[] = []
      const buildCandidate = () => keptLines.join("\n").trimEnd()
      while (
        keptLines.length > 4 &&
        (keptLines.length > 180 || Buffer.byteLength(buildCandidate(), "utf-8") > 9_600)
      ) {
        // Find the top-most (oldest) non-heading content line to archive
        let dropIdx = -1
        for (let i = 0; i < keptLines.length; i++) {
          const t = keptLines[i].trim()
          if (t && !t.startsWith("# ") && !t.startsWith("## ")) {
            dropIdx = i
            break
          }
        }
        if (dropIdx < 0) break
        const [dropped] = keptLines.splice(dropIdx, 1)
        if (dropped && dropped.trim()) spilled.push(dropped)
      }
      if (spilled.length > 0) {
        const archiveDedup = new Map<string, string>()
        if (fs.existsSync(archivePath)) {
          for (const ln of fs.readFileSync(archivePath, "utf-8").split("\n")) {
            const tr = ln.trim()
            if (!tr || tr.startsWith("# ") || isTransientNoiseLine(tr)) continue
            const dk = normalizeMemoryDedupKey(tr)
            if (dk && !archiveDedup.has(dk)) archiveDedup.set(dk, tr)
          }
        }
        for (const ln of spilled) {
          const tr = ln.trim()
          if (!tr || isTransientNoiseLine(tr)) continue
          const dk = normalizeMemoryDedupKey(tr)
          if (dk && !archiveDedup.has(dk)) archiveDedup.set(dk, tr)
        }
        const uniqueArchiveLines = [...archiveDedup.values()]
        const updatedArchive = `# Archived MEMORY entries\n\n${uniqueArchiveLines.join("\n")}\n`
        atomicWriteFileSync(archivePath, updatedArchive)
        const totalArchivedEntries = uniqueArchiveLines.length || spilled.length
        finalBody = `${buildCandidate()}\n\n- See ${shardName} (${totalArchivedEntries} entries) — pruned during /${cmd}\n`
        atomicWriteFileSync(memPath, finalBody)
        trimmed = true
      }
    }

    // Extract durable rules/decisions as candidate skills for TencentDB /v3/skill/create
    const candidateSkills: Array<{ name: string; summary: string }> = []
    for (const line of finalBody.split("\n")) {
      const m = line.match(/^- \*\*([^*]{4,60})\*\*[:\s]+(.+)$/)
      if (m) {
        candidateSkills.push({
          name: m[1].toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""),
          summary: m[2].trim(),
        })
      }
    }

    // Eagerly index updated MEMORY.md / checkpoint.md into memory_fts so FTS5 search stays warm immediately
    let reconciled: unknown = null
    let reconcileError: string | null = null
    try {
      const memDb = openMemoryDb(memoryDbPath)
      try {
        reconciled = await reconcileMemoryDb(memDb, { mimo: root })
      } finally {
        memDb.close()
      }
    } catch (err) {
      reconcileError = err instanceof Error ? err.message : String(err)
    }

    const distillPayload: Record<string, unknown> = {
      ok: true,
      mode: cmd,
      intervalDays: cmd === "dream" ? 7 : 30,
      projectId,
      memoryPath: memPath,
      lineCount: finalBody ? finalBody.split("\n").length : 0,
      byteCount: Buffer.byteLength(finalBody, "utf-8"),
      trimmed,
      scrubbedNoiseCount,
      verifiedPathsCount: verifiedPaths.length,
      stalePaths,
      promotedCount,
      semanticaCandidatesQueued,
      candidateSkills,
      reconciled,
      reconcileError,
    }
    if (v7On) {
      distillPayload.semanticaQueuePath = semanticaQueuePath
    }

    return {
      exitCode: 0,
      payload: distillPayload,
    }
  }

  return { exitCode: 1, payload: { ok: false, code: "UNKNOWN_COMMAND", cmd } }
}

if (import.meta.main) {
  runEpochMemoryCli(process.argv.slice(2))
    .then(({ exitCode, payload }) => {
      process.stdout.write(JSON.stringify(payload) + "\n")
      process.exit(exitCode)
    })
    .catch((err) => {
      process.stdout.write(
        JSON.stringify({
          ok: false,
          code: "INTERNAL_ERROR",
          detail: err instanceof Error ? err.message : String(err),
        }) + "\n",
      )
      process.exit(1)
    })
}

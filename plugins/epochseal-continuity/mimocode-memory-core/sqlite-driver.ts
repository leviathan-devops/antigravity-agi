/**
 * EpochSeal v6.0 Direct bun:sqlite WAL Driver for Official MiMo-Code Memory OS & History FTS5.
 * Drops Drizzle/Effect-TS dependencies while preserving exact upstream table/column schemas
 * (memory/fts.sql.ts, history/fts.sql.ts), dual-root reconciliation, BM25 score-floor filtering,
 * Han/CJK search-text isolation, verbatim History FTS5 search/around/get, and atomic file writes.
 */
import { Database } from "bun:sqlite"
import * as fs from "fs"
import * as fsp from "fs/promises"
import * as path from "path"
import { createHash } from "crypto"

import { buildFtsQuery as buildMemoryFtsQuery } from "./memory/fts-query"
import {
  buildSearchIndexText,
  restoreSearchSnippet,
  SNIPPET_START,
  SNIPPET_END,
  SNIPPET_ELLIPSIS,
} from "./memory/search-text"
import {
  parsePath,
  parseCcPath,
  parseCcFrontmatterType,
  type MemoryLocator,
} from "./memory/paths"
import { buildFtsQuery as buildHistoryFtsQuery } from "./history/fts-query"
import { basePartId } from "./history/chunk"
import { cleanDataUrls, summary as summarizeHistoryText } from "./history/media"

export function atomicWriteFileSync(filePath: string, content: string): void {
  const dir = path.dirname(filePath)
  fs.mkdirSync(dir, { recursive: true })
  const tmpPath = `${filePath}.tmp.${process.pid}.${Date.now()}.${Math.random().toString(16).slice(2, 8)}`
  const fd = fs.openSync(tmpPath, "w", 0o644)
  try {
    fs.writeSync(fd, content, 0, "utf-8")
    fs.fsyncSync(fd)
  } finally {
    fs.closeSync(fd)
  }
  fs.renameSync(tmpPath, filePath)
}

export function runTransaction<T>(db: Database, fn: (db: Database) => T): T {
  db.exec("BEGIN IMMEDIATE")
  try {
    const out = fn(db)
    db.exec("COMMIT")
    return out
  } catch (err) {
    try {
      db.exec("ROLLBACK")
    } catch {
      // ignore rollback errors if already rolled back
    }
    throw err
  }
}

function configureWal(db: Database): void {
  db.exec("PRAGMA journal_mode=WAL;")
  db.exec("PRAGMA busy_timeout=8000;")
  db.exec("PRAGMA synchronous=NORMAL;")
  db.exec("PRAGMA foreign_keys=ON;")
}

export function openMemoryDb(dbPath: string): Database {
  fs.mkdirSync(path.dirname(dbPath), { recursive: true })
  const db = new Database(dbPath, { create: true })
  configureWal(db)

  db.exec(`
    CREATE TABLE IF NOT EXISTS memory_fts (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      path TEXT NOT NULL UNIQUE,
      scope TEXT NOT NULL,
      scope_id TEXT NOT NULL DEFAULT '',
      type TEXT NOT NULL,
      body TEXT NOT NULL,
      body_idx TEXT NOT NULL,
      fingerprint TEXT NOT NULL,
      last_indexed_at INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS memory_fts_scope_idx ON memory_fts(scope, scope_id);
    CREATE INDEX IF NOT EXISTS memory_fts_type_idx ON memory_fts(type);

    CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts_idx USING fts5(
      body_idx,
      content='memory_fts',
      content_rowid='id',
      tokenize='unicode61'
    );

    CREATE TRIGGER IF NOT EXISTS memory_fts_ai AFTER INSERT ON memory_fts BEGIN
      INSERT INTO memory_fts_idx(rowid, body_idx) VALUES (new.id, new.body_idx);
    END;
    CREATE TRIGGER IF NOT EXISTS memory_fts_ad AFTER DELETE ON memory_fts BEGIN
      INSERT INTO memory_fts_idx(memory_fts_idx, rowid, body_idx) VALUES('delete', old.id, old.body_idx);
    END;
    CREATE TRIGGER IF NOT EXISTS memory_fts_au AFTER UPDATE ON memory_fts BEGIN
      INSERT INTO memory_fts_idx(memory_fts_idx, rowid, body_idx) VALUES('delete', old.id, old.body_idx);
      INSERT INTO memory_fts_idx(rowid, body_idx) VALUES (new.id, new.body_idx);
    END;

    CREATE TABLE IF NOT EXISTS memory_index_migration (
      version INTEGER PRIMARY KEY,
      cursor INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS epoch_checkpoint_state (
      conv_id TEXT PRIMARY KEY,
      project_id TEXT NOT NULL DEFAULT '',
      last_checkpoint_step INTEGER NOT NULL DEFAULT -1,
      checkpoint_count INTEGER NOT NULL DEFAULT 0,
      last_threshold INTEGER NOT NULL DEFAULT 0,
      last_mode TEXT NOT NULL DEFAULT 'deterministic',
      last_sha16 TEXT NOT NULL DEFAULT '',
      last_written_at_ms INTEGER NOT NULL DEFAULT 0
    );
  `)

  // Ensure migration v1 row exists matching upstream memory/migration.ts
  db.exec(`INSERT OR IGNORE INTO memory_index_migration(version, cursor) VALUES (1, 0);`)
  return db
}

export function openHistoryDb(dbPath: string): Database {
  fs.mkdirSync(path.dirname(dbPath), { recursive: true })
  const db = new Database(dbPath, { create: true })
  configureWal(db)

  db.exec(`
    CREATE TABLE IF NOT EXISTS history_fts (
      part_id TEXT PRIMARY KEY,
      session_id TEXT NOT NULL,
      message_id TEXT NOT NULL,
      project_id TEXT NOT NULL,
      kind TEXT NOT NULL,
      body TEXT NOT NULL,
      body_idx TEXT NOT NULL,
      tool_name TEXT,
      time_created INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS history_fts_session_idx ON history_fts(session_id, time_created);
    CREATE INDEX IF NOT EXISTS history_fts_project_idx ON history_fts(project_id, time_created);
    CREATE INDEX IF NOT EXISTS history_fts_message_idx ON history_fts(message_id);
    CREATE INDEX IF NOT EXISTS history_fts_kind_idx ON history_fts(kind);

    CREATE VIRTUAL TABLE IF NOT EXISTS history_fts_idx USING fts5(
      body_idx,
      content='history_fts',
      content_rowid='rowid',
      tokenize='unicode61'
    );

    CREATE TRIGGER IF NOT EXISTS history_fts_ai AFTER INSERT ON history_fts BEGIN
      INSERT INTO history_fts_idx(rowid, body_idx) VALUES (new.rowid, new.body_idx);
    END;
    CREATE TRIGGER IF NOT EXISTS history_fts_ad AFTER DELETE ON history_fts BEGIN
      INSERT INTO history_fts_idx(history_fts_idx, rowid, body_idx) VALUES('delete', old.rowid, old.body_idx);
    END;
    CREATE TRIGGER IF NOT EXISTS history_fts_au AFTER UPDATE ON history_fts BEGIN
      INSERT INTO history_fts_idx(history_fts_idx, rowid, body_idx) VALUES('delete', old.rowid, old.body_idx);
      INSERT INTO history_fts_idx(rowid, body_idx) VALUES (new.rowid, new.body_idx);
    END;

    CREATE TABLE IF NOT EXISTS history_index_migration (
      version INTEGER PRIMARY KEY,
      phase TEXT NOT NULL CHECK(phase IN ('clean', 'repair', 'finalize', 'done')),
      cursor INTEGER NOT NULL,
      fts_end INTEGER NOT NULL,
      part_end INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS history_media_attachments (
      attachment_id TEXT PRIMARY KEY,
      part_id TEXT NOT NULL,
      mime TEXT NOT NULL,
      url TEXT NOT NULL,
      created_at INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS history_ingest_cursor (
      session_id TEXT PRIMARY KEY,
      transcript_path TEXT NOT NULL,
      last_step_index INTEGER NOT NULL DEFAULT -1,
      last_file_size INTEGER NOT NULL DEFAULT 0,
      updated_at INTEGER NOT NULL
    );
  `)

  db.exec(`INSERT OR IGNORE INTO history_index_migration(version, phase, cursor, fts_end, part_end) VALUES (1, 'done', 0, 0, 0);`)
  return db
}

function isExcludedMarkdownArtifact(filePath: string): boolean {
  const base = path.basename(filePath).toLowerCase()
  if (base.startsWith(".")) return true
  if (base.endsWith(".invalid.md")) return true
  if (base === "last-wakeup-full.md") return true
  if (base.includes(".tmp.")) return true
  return false
}

async function walkMarkdownFiles(root: string): Promise<string[]> {
  const out: string[] = []
  async function recurse(dir: string): Promise<void> {
    const entries = await fsp.readdir(dir, { withFileTypes: true }).catch((e: NodeJS.ErrnoException) => {
      if (e.code === "ENOENT") return [] as fs.Dirent[]
      throw e
    })
    for (const entry of entries) {
      if (entry.name.startsWith(".")) continue
      const full = path.join(dir, entry.name)
      if (entry.isDirectory()) await recurse(full)
      else if (entry.isFile() && full.endsWith(".md") && !isExcludedMarkdownArtifact(full)) out.push(full)
    }
  }
  await recurse(root)
  return out
}

async function walkCcRoot(base: string): Promise<string[]> {
  const slugs = await fsp.readdir(base, { withFileTypes: true }).catch((e: NodeJS.ErrnoException) => {
    if (e.code === "ENOENT") return [] as fs.Dirent[]
    throw e
  })
  const out: string[] = []
  for (const entry of slugs) {
    if (!entry.isDirectory()) continue
    const memDir = path.join(base, entry.name, "memory")
    const exists = await fsp.stat(memDir).then(() => true).catch(() => false)
    if (!exists) continue
    out.push(...(await walkMarkdownFiles(memDir)))
  }
  return out
}

function parseRootRelativeLocator(absPath: string, mimoRoot: string): MemoryLocator | null {
  const direct = parsePath(absPath)
  if (direct) return direct
  // Support custom EpochSeal memory roots that may not contain literal "/memory/" segment
  const normRoot = path.resolve(mimoRoot)
  const normPath = path.resolve(absPath)
  if (!normPath.startsWith(normRoot + path.sep)) return null
  const rel = path.relative(normRoot, normPath).replaceAll(path.sep, "/")
  return parsePath(`/memory/${rel}`)
}

export async function reconcileMemoryDb(
  db: Database,
  roots: { mimo: string; cc?: string },
): Promise<{ indexed: number; pruned: number; total: number }> {
  const mimoFiles = new Set(await walkMarkdownFiles(roots.mimo))
  const ccFiles = roots.cc ? new Set(await walkCcRoot(roots.cc)) : new Set<string>()
  const diskPaths = new Set<string>([...mimoFiles, ...ccFiles])

  const existingRows = db
    .prepare("SELECT path, fingerprint FROM memory_fts")
    .all() as Array<{ path: string; fingerprint: string }>
  const indexed = new Map<string, string>(existingRows.map((r) => [r.path, r.fingerprint]))

  const deleteStmt = db.prepare("DELETE FROM memory_fts WHERE path = ?")
  const upsertStmt = db.prepare(`
    INSERT INTO memory_fts(path, scope, scope_id, type, body, body_idx, fingerprint, last_indexed_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(path) DO UPDATE SET
      scope = excluded.scope,
      scope_id = excluded.scope_id,
      type = excluded.type,
      body = excluded.body,
      body_idx = excluded.body_idx,
      fingerprint = excluded.fingerprint,
      last_indexed_at = excluded.last_indexed_at
  `)

  let pruned = 0
  let indexedCount = 0

  const updates: Array<{
    absPath: string
    scope: string
    scope_id: string
    type: string
    body: string
    body_idx: string
    fingerprint: string
  }> = []

  const processFile = async (absPath: string, loc: MemoryLocator, bodyType: "mimo" | "cc") => {
    const stat = await fsp.stat(absPath).catch(() => null)
    if (!stat) return
    const fingerprint = `${stat.size}-${Math.floor(stat.mtimeMs)}`
    if (indexed.get(absPath) === fingerprint) return
    const body = await Bun.file(absPath).text()
    const body_idx = buildSearchIndexText(body)
    const finalType = bodyType === "cc" ? (parseCcFrontmatterType(body) ?? "free") : loc.type
    updates.push({
      absPath,
      scope: loc.scope,
      scope_id: loc.scope_id,
      type: finalType,
      body,
      body_idx,
      fingerprint,
    })
  }

  for (const p of mimoFiles) {
    const loc = parseRootRelativeLocator(p, roots.mimo)
    if (!loc) continue
    await processFile(p, loc, "mimo")
  }
  for (const p of ccFiles) {
    const loc = parseCcPath(p)
    if (!loc) continue
    await processFile(p, loc, "cc")
  }

  runTransaction(db, () => {
    for (const p of indexed.keys()) {
      if (!diskPaths.has(p)) {
        deleteStmt.run(p)
        pruned++
      }
    }
    const now = Date.now()
    for (const u of updates) {
      upsertStmt.run(u.absPath, u.scope, u.scope_id, u.type, u.body, u.body_idx, u.fingerprint, now)
      indexedCount++
    }
  })

  const totalRow = db.prepare("SELECT COUNT(*) AS c FROM memory_fts").get() as { c: number }
  return { indexed: indexedCount, pruned, total: totalRow.c }
}

export interface MemorySearchHit {
  path: string
  snippet: string
  score: number
  scope: string
  scope_id: string
  type: string
}

export function searchMemoryDb(
  db: Database,
  input: {
    query: string
    scope?: string
    scope_id?: string
    project?: string
    conv_id?: string
    type?: string
    limit?: number
    floorRatio?: number
  },
): MemorySearchHit[] {
  const ftsQuery = buildMemoryFtsQuery(input.query)
  if (!ftsQuery) return []

  const limit = Math.min(Math.max(input.limit ?? 10, 1), 50)
  const floorRatio = input.floorRatio ?? 0.15
  const conditions: string[] = [
    "memory_fts.path NOT LIKE '%.invalid.md'",
    "memory_fts.path NOT LIKE '%/last-wakeup-full.md'",
  ]
  const params: Array<string | number> = []

  if (input.scope) {
    conditions.push("memory_fts.scope = ?")
    params.push(input.scope)
    const effScopeId =
      input.scope_id ||
      (input.scope === "sessions" ? input.conv_id : input.scope === "projects" ? input.project : undefined)
    if (effScopeId) {
      conditions.push("memory_fts.scope_id = ?")
      params.push(effScopeId)
    }
  } else if (input.project || input.conv_id) {
    // Strict project/session isolation: NEVER leak foreign sessions/* when project or conv_id is specified
    const scopeBranches: string[] = ["memory_fts.scope = 'global'"]
    if (input.project) {
      scopeBranches.push("(memory_fts.scope = 'projects' AND memory_fts.scope_id = ?)")
      params.push(input.project)
    }
    if (input.conv_id) {
      scopeBranches.push("(memory_fts.scope = 'sessions' AND memory_fts.scope_id = ?)")
      params.push(input.conv_id)
    }
    conditions.push(`(${scopeBranches.join(" OR ")})`)
  } else if (input.scope_id) {
    conditions.push("memory_fts.scope_id = ?")
    params.push(input.scope_id)
  }
  if (input.type) {
    conditions.push("memory_fts.type = ?")
    params.push(input.type)
  }
  const whereClause = conditions.length > 0 ? `AND ${conditions.join(" AND ")}` : ""
  const fetchLimit = Math.min(limit * 3, 50)

  const sql = `
    SELECT memory_fts.path, memory_fts.scope, memory_fts.scope_id, memory_fts.type, memory_fts.body,
           snippet(memory_fts_idx, 0, ?, ?, ?, 32) AS snippet,
           bm25(memory_fts_idx) AS score
    FROM memory_fts_idx
    JOIN memory_fts ON memory_fts.id = memory_fts_idx.rowid
    WHERE memory_fts_idx MATCH ?
    ${whereClause}
    ORDER BY score
    LIMIT ?
  `

  const rows = db
    .prepare(sql)
    .all(SNIPPET_START, SNIPPET_END, SNIPPET_ELLIPSIS, ftsQuery, ...params, fetchLimit) as Array<{
    path: string
    scope: string
    scope_id: string
    type: string
    body: string
    snippet: string
    score: number
  }>

  const mapped = rows.map((r) => ({
    path: r.path,
    snippet: restoreSearchSnippet(r.body, r.snippet),
    score: -r.score,
    scope: r.scope,
    scope_id: r.scope_id,
    type: r.type,
  }))
  if (mapped.length === 0) return []
  const topScore = mapped[0].score
  const cutoff = floorRatio > 0 ? topScore * floorRatio : -Infinity
  return mapped.filter((r, i) => i === 0 || r.score >= cutoff).slice(0, limit)
}

export interface HistoryPartRecord {
  part_id: string
  session_id: string
  message_id: string
  project_id: string
  kind: string
  body: string
  tool_name: string | null
  time_created: number
}

function extractTextFromTranscriptEntry(entry: Record<string, unknown>): {
  kind: string
  toolName: string | null
  body: string
} | null {
  const stepType = String(entry.type ?? entry.stepType ?? entry.kind ?? "")
  const upper = stepType.toUpperCase()

  // User input frames in Antigravity transcript.jsonl
  if (upper.includes("USER_INPUT") || entry.role === "user") {
    const ui = (entry.userInput ?? entry.user_input ?? {}) as Record<string, unknown>
    let text = ""
    if (typeof ui.userResponse === "string") text = ui.userResponse
    else if (typeof entry.text === "string") text = entry.text
    else if (typeof entry.content === "string") text = entry.content
    else if (Array.isArray(ui.items)) {
      text = ui.items
        .map((it) => (typeof it === "string" ? it : String((it as Record<string, unknown>)?.text ?? "")))
        .filter(Boolean)
        .join("\n")
    }
    text = text.trim()
    return text ? { kind: "user", toolName: null, body: text } : null
  }

  // Planner / assistant response frames
  if (upper.includes("PLANNER_RESPONSE") || entry.role === "assistant") {
    const pr = (entry.plannerResponse ?? entry.planner_response ?? {}) as Record<string, unknown>
    const responseText =
      (typeof pr.modifiedResponse === "string" && pr.modifiedResponse) ||
      (typeof pr.response === "string" && pr.response) ||
      (typeof entry.response === "string" && entry.response) ||
      (typeof entry.text === "string" && entry.text) ||
      (typeof entry.content === "string" && entry.content) ||
      ""
    if (responseText.trim()) {
      return { kind: "assistant", toolName: null, body: responseText.trim() }
    }
    // Also capture tool calls listed on planner response if no visible text
    const calls = pr.toolCalls ?? pr.tool_calls ?? entry.toolCalls ?? entry.tool_calls
    if (Array.isArray(calls) && calls.length > 0) {
      const names = calls
        .map((c) => String((c as Record<string, unknown>)?.name ?? "tool"))
        .join(", ")
      return { kind: "tool_call", toolName: names.split(", ")[0] ?? null, body: `Tool calls: ${names}` }
    }
    return null
  }

  // Generic tool output / run_command / edit / file operations (includes Antigravity native type="GENERIC" entry.content)
  const toolName =
    (typeof entry.toolName === "string" && entry.toolName) ||
    (typeof entry.tool_name === "string" && entry.tool_name) ||
    (typeof entry.name === "string" && entry.name) ||
    (stepType ? stepType.replace(/^CORTEX_STEP_TYPE_/, "").toLowerCase() : null)

  const candidates: string[] = []
  for (const key of ["commandLine", "path", "Path", "content", "text", "stdout", "output", "result", "error", "message", "summary"]) {
    const val = entry[key]
    if (typeof val === "string" && val.trim()) {
      const cleaned = val
        .replace(/^(?:Created At|Completed At):\s*[^\n]+\n?/gm, "")
        .trim()
      if (cleaned) candidates.push(`${key}: ${cleaned}`)
    }
  }
  // Check nested step payloads (runCommand, viewFile, writeToFile, mcpTool, etc.)
  for (const [k, v] of Object.entries(entry)) {
    if (v && typeof v === "object" && !Array.isArray(v) && !["metadata", "timing"].includes(k)) {
      const obj = v as Record<string, unknown>
      for (const nk of ["commandLine", "combinedOutput", "output", "content", "path", "targetFile", "query", "result"]) {
        const nv = obj[nk]
        if (typeof nv === "string" && nv.trim()) {
          candidates.push(`${k}.${nk}: ${nv.trim()}`)
        } else if (nv && typeof nv === "object" && typeof (nv as Record<string, unknown>).full === "string") {
          const full = String((nv as Record<string, unknown>).full).trim()
          if (full) candidates.push(`${k}.${nk}: ${full}`)
        }
      }
    }
  }
  if (candidates.length === 0) return null
  return {
    kind: "tool",
    toolName: toolName || null,
    body: candidates.join("\n").slice(0, 64_000),
  }
}

export async function ingestTranscriptToHistoryDb(
  db: Database,
  input: {
    convId: string
    projectId: string
    transcriptPath: string
  },
): Promise<{ ingested: number; skipped: number; lastStepIndex: number; sessionTotalRows: number }> {
  // Prefer sibling transcript_full.jsonl over compact transcript.jsonl when available and non-empty
  let effectivePath = input.transcriptPath
  if (path.basename(effectivePath) === "transcript.jsonl") {
    const fullSibling = path.join(path.dirname(effectivePath), "transcript_full.jsonl")
    try {
      if (fs.existsSync(fullSibling) && fs.statSync(fullSibling).size > 0) {
        effectivePath = fullSibling
      }
    } catch {
      // fallback to compact transcript.jsonl
    }
  }
  const file = Bun.file(effectivePath)
  if (!(await file.exists())) {
    const existingCnt = (
      db.prepare("SELECT COUNT(*) AS c FROM history_fts WHERE session_id = ?").get(input.convId) as { c: number } | null
    )?.c ?? 0
    return { ingested: 0, skipped: 0, lastStepIndex: -1, sessionTotalRows: existingCnt }
  }

  const stat = await fsp.stat(effectivePath)
  const cursorKey = `v2:${effectivePath}`
  const cursorRow = db
    .prepare("SELECT transcript_path, last_step_index, last_file_size FROM history_ingest_cursor WHERE session_id = ?")
    .get(input.convId) as { transcript_path: string; last_step_index: number; last_file_size: number } | null

  // Force clean re-ingest once when upgrading from v1 cursor (which omitted GENERIC entry.content & step_index)
  const sameSchemaCursor = Boolean(cursorRow && cursorRow.transcript_path === cursorKey)
  const lastSeenStep = sameSchemaCursor ? (cursorRow?.last_step_index ?? -1) : -1
  if (sameSchemaCursor && cursorRow && cursorRow.last_file_size === stat.size && lastSeenStep >= 0) {
    const existingCnt = (
      db.prepare("SELECT COUNT(*) AS c FROM history_fts WHERE session_id = ?").get(input.convId) as { c: number } | null
    )?.c ?? 0
    return { ingested: 0, skipped: 0, lastStepIndex: lastSeenStep, sessionTotalRows: existingCnt }
  }

  const rawText = await file.text()
  const lines = rawText.split("\n")

  const upsertPart = db.prepare(`
    INSERT INTO history_fts(part_id, session_id, message_id, project_id, kind, body, body_idx, tool_name, time_created)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(part_id) DO UPDATE SET
      project_id = excluded.project_id,
      kind = excluded.kind,
      body = excluded.body,
      body_idx = excluded.body_idx,
      tool_name = excluded.tool_name,
      time_created = excluded.time_created
  `)
  const upsertAttachment = db.prepare(`
    INSERT OR REPLACE INTO history_media_attachments(attachment_id, part_id, mime, url, created_at)
    VALUES (?, ?, ?, ?, ?)
  `)
  const upsertCursor = db.prepare(`
    INSERT INTO history_ingest_cursor(session_id, transcript_path, last_step_index, last_file_size, updated_at)
    VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(session_id) DO UPDATE SET
      transcript_path = excluded.transcript_path,
      last_step_index = excluded.last_step_index,
      last_file_size = excluded.last_file_size,
      updated_at = excluded.updated_at
  `)

  let ingested = 0
  let skipped = 0
  let maxStep = lastSeenStep

  runTransaction(db, () => {
    for (let idx = 0; idx < lines.length; idx++) {
      const line = lines[idx]?.trim()
      if (!line) continue
      let entry: Record<string, unknown>
      try {
        entry = JSON.parse(line) as Record<string, unknown>
      } catch {
        skipped++
        continue
      }

      const stepIndex =
        typeof entry.step_index === "number"
          ? entry.step_index
          : typeof entry.stepIndex === "number"
            ? entry.stepIndex
            : typeof entry.step === "number"
              ? entry.step
              : idx
      if (stepIndex <= lastSeenStep) {
        skipped++
        continue
      }
      if (stepIndex > maxStep) maxStep = stepIndex

      const extracted = extractTextFromTranscriptEntry(entry)
      if (!extracted) {
        skipped++
        continue
      }

      const tsRaw =
        entry.timestamp ??
        entry.createdAt ??
        (entry.metadata as Record<string, unknown> | undefined)?.createdAt
      const timeCreated =
        typeof tsRaw === "number"
          ? tsRaw
          : typeof tsRaw === "string" && !Number.isNaN(Date.parse(tsRaw))
            ? Date.parse(tsRaw)
            : Date.now() + stepIndex

      const partId = `${input.convId}:step:${stepIndex}`
      const messageId = `${input.convId}:msg:${stepIndex}`
      const attachments: Array<{ id: string; mime: string; url: string }> = []
      const displayBody = cleanDataUrls(extracted.body, attachments, "display")
      const indexClean = cleanDataUrls(extracted.body, undefined, "index")
      const bodyIdx = buildSearchIndexText(indexClean)

      upsertPart.run(
        partId,
        input.convId,
        messageId,
        input.projectId,
        extracted.kind,
        displayBody,
        bodyIdx,
        extracted.toolName,
        timeCreated,
      )
      for (const att of attachments) {
        const globalAttId = `${partId}#${att.id}`
        upsertAttachment.run(globalAttId, partId, att.mime, att.url, timeCreated)
      }
      ingested++
    }
    upsertCursor.run(input.convId, cursorKey, maxStep, stat.size, Date.now())
  })

  const totalRow = db
    .prepare("SELECT COUNT(*) AS c FROM history_fts WHERE session_id = ?")
    .get(input.convId) as { c: number } | null
  return { ingested, skipped, lastStepIndex: maxStep, sessionTotalRows: totalRow?.c ?? ingested }
}

export interface HistorySearchHit {
  part_id: string
  session_id: string
  message_id: string
  project_id: string
  kind: string
  tool_name: string | null
  snippet: string
  score: number
  time_created: number
}

function buildNormalizedHistoryFtsQuery(raw: string): { fts: string; highlightTokens: string[] } {
  const trimmed = raw.trim()
  if (!trimmed) return { fts: "", highlightTokens: [] }
  const orBranches = trimmed
    .split(/\s+OR\s+/i)
    .map((s) => s.trim())
    .filter(Boolean)
  const compiledBranches: string[] = []
  const highlightTokens: string[] = []
  for (const branch of orBranches) {
    const { fts } = buildHistoryFtsQuery(branch)
    if (fts) {
      compiledBranches.push(orBranches.length > 1 ? `(${fts})` : fts)
    }
    const toks = branch.toLowerCase().match(/[\p{L}\p{N}_.-]+/gu) ?? []
    for (const t of toks) {
      if (t.length >= 2 && t !== "or" && t !== "and") highlightTokens.push(t)
    }
  }
  return {
    fts: compiledBranches.join(" OR "),
    highlightTokens: [...new Set(highlightTokens)],
  }
}

export function searchHistoryDb(
  db: Database,
  input: {
    query: string
    project_id?: string
    session_id?: string
    tool_name?: string
    time_after?: number
    time_before?: number
    limit?: number
  },
): HistorySearchHit[] {
  const { fts: ftsQuery, highlightTokens } = buildNormalizedHistoryFtsQuery(input.query)
  if (!ftsQuery) return []

  const limit = Math.min(Math.max(input.limit ?? 10, 1), 50)
  const fetchLimit = Math.min(limit * 3, 120)
  const conditions: string[] = []
  const params: Array<string | number> = []

  if (input.project_id) {
    conditions.push("history_fts.project_id = ?")
    params.push(input.project_id)
  }
  if (input.session_id) {
    conditions.push("history_fts.session_id = ?")
    params.push(input.session_id)
  }
  if (input.tool_name) {
    conditions.push("history_fts.tool_name = ?")
    params.push(input.tool_name)
  }
  if (input.time_after !== undefined) {
    conditions.push("history_fts.time_created >= ?")
    params.push(input.time_after)
  }
  if (input.time_before !== undefined) {
    conditions.push("history_fts.time_created <= ?")
    params.push(input.time_before)
  }
  const whereClause = conditions.length ? `AND ${conditions.join(" AND ")}` : ""

  const sql = `
    SELECT history_fts.part_id, history_fts.session_id, history_fts.message_id,
           history_fts.project_id, history_fts.kind, history_fts.tool_name,
           history_fts.time_created, history_fts.body AS body_full,
           bm25(history_fts_idx) AS score
    FROM history_fts_idx
    CROSS JOIN history_fts ON history_fts.rowid = history_fts_idx.rowid
    WHERE history_fts_idx MATCH ?
      ${whereClause}
    ORDER BY score
    LIMIT ?
  `

  const rows = db.prepare(sql).all(ftsQuery, ...params, fetchLimit) as Array<{
    part_id: string
    session_id: string
    message_id: string
    project_id: string
    kind: string
    tool_name: string | null
    time_created: number
    body_full: string
    score: number
  }>

  const seen = new Set<string>()
  const hits: HistorySearchHit[] = []

  for (const r of rows) {
    const pid = basePartId(r.part_id)
    if (seen.has(pid)) continue
    seen.add(pid)
    const lowerBody = r.body_full.toLowerCase()
    let matchIdx = -1
    for (const tok of highlightTokens) {
      const i = lowerBody.indexOf(tok)
      if (i >= 0) {
        matchIdx = i
        break
      }
    }
    let start = Math.max(0, (matchIdx >= 0 ? matchIdx : 0) - 180)
    if (start > 0) {
      // Snap forward to next whitespace/newline boundary so we never chop the first character of a word
      const ws = r.body_full.slice(start, start + 40).search(/\s/)
      if (ws >= 0) start += ws + 1
    }
    const slice = r.body_full.slice(start, start + 900)
    hits.push({
      part_id: pid,
      session_id: r.session_id,
      message_id: r.message_id,
      project_id: r.project_id,
      kind: r.kind,
      tool_name: r.tool_name,
      snippet: summarizeHistoryText(slice),
      score: -r.score,
      time_created: r.time_created,
    })
    if (hits.length >= limit) break
  }
  return hits
}

export function aroundHistoryDb(
  db: Database,
  input: { message_id: string; before?: number; after?: number },
): { session_id: string; messages: Array<HistoryPartRecord & { matched: boolean }> } {
  const anchor = db
    .prepare("SELECT session_id, part_id, time_created FROM history_fts WHERE message_id = ? LIMIT 1")
    .get(input.message_id) as { session_id: string; part_id: string; time_created: number } | null
  if (!anchor) return { session_id: "", messages: [] }

  const before = Math.max(0, Math.min(input.before ?? 5, 30))
  const after = Math.max(0, Math.min(input.after ?? 5, 30))

  const prevRows =
    before > 0
      ? (db
          .prepare(
            `SELECT part_id, session_id, message_id, project_id, kind, body, tool_name, time_created
             FROM history_fts
             WHERE session_id = ? AND (time_created < ? OR (time_created = ? AND part_id < ?))
             ORDER BY time_created DESC, part_id DESC LIMIT ?`,
          )
          .all(anchor.session_id, anchor.time_created, anchor.time_created, anchor.part_id, before) as HistoryPartRecord[])
      : []

  const selfRows = db
    .prepare(
      `SELECT part_id, session_id, message_id, project_id, kind, body, tool_name, time_created
       FROM history_fts
       WHERE session_id = ? AND message_id = ?
       ORDER BY time_created ASC, part_id ASC`,
    )
    .all(anchor.session_id, input.message_id) as HistoryPartRecord[]

  const nextRows =
    after > 0
      ? (db
          .prepare(
            `SELECT part_id, session_id, message_id, project_id, kind, body, tool_name, time_created
             FROM history_fts
             WHERE session_id = ? AND (time_created > ? OR (time_created = ? AND part_id > ?))
             ORDER BY time_created ASC, part_id ASC LIMIT ?`,
          )
          .all(anchor.session_id, anchor.time_created, anchor.time_created, anchor.part_id, after) as HistoryPartRecord[])
      : []

  const combined = [...prevRows.reverse(), ...selfRows, ...nextRows]
  return {
    session_id: anchor.session_id,
    messages: combined.map((m) => ({ ...m, matched: m.message_id === input.message_id })),
  }
}

export function getHistoryPartDb(
  db: Database,
  input: { part_id: string; offset?: number; length?: number },
): {
  part_id: string
  session_id: string
  message_id: string
  kind: string
  tool_name: string | null
  time_created: number
  text: string
  offset: number
  length: number
  total_length: number
  has_more: boolean
  attachments: Array<{ attachment_id: string; mime: string }>
} | null {
  const row = db
    .prepare(
      `SELECT part_id, session_id, message_id, project_id, kind, body, tool_name, time_created
       FROM history_fts WHERE part_id = ?`,
    )
    .get(input.part_id) as HistoryPartRecord | null
  if (!row) return null
  const offset = Math.max(0, input.offset ?? 0)
  const length = Math.max(1, Math.min(input.length ?? 4000, 32000))
  const text = row.body.slice(offset, offset + length)
  const attachments = db
    .prepare("SELECT attachment_id, mime FROM history_media_attachments WHERE part_id = ?")
    .all(row.part_id) as Array<{ attachment_id: string; mime: string }>

  return {
    part_id: row.part_id,
    session_id: row.session_id,
    message_id: row.message_id,
    kind: row.kind,
    tool_name: row.tool_name,
    time_created: row.time_created,
    text,
    offset,
    length: text.length,
    total_length: row.body.length,
    has_more: offset + text.length < row.body.length,
    attachments,
  }
}

export function getCheckpointWatermark(
  db: Database,
  convId: string,
): {
  conv_id: string
  project_id: string
  last_checkpoint_step: number
  checkpoint_count: number
  last_threshold: number
  last_mode: string
  last_sha16: string
  last_written_at_ms: number
} | null {
  return (
    (db
      .prepare("SELECT * FROM epoch_checkpoint_state WHERE conv_id = ?")
      .get(convId) as {
      conv_id: string
      project_id: string
      last_checkpoint_step: number
      checkpoint_count: number
      last_threshold: number
      last_mode: string
      last_sha16: string
      last_written_at_ms: number
    } | null) ?? null
  )
}

export function advanceCheckpointWatermark(
  db: Database,
  input: {
    convId: string
    projectId: string
    step: number
    threshold: number
    mode: string
    sha16: string
  },
): void {
  runTransaction(db, () => {
    db.prepare(`
      INSERT INTO epoch_checkpoint_state(
        conv_id, project_id, last_checkpoint_step, checkpoint_count,
        last_threshold, last_mode, last_sha16, last_written_at_ms
      ) VALUES (?, ?, ?, 1, ?, ?, ?, ?)
      ON CONFLICT(conv_id) DO UPDATE SET
        project_id = excluded.project_id,
        last_checkpoint_step = MAX(epoch_checkpoint_state.last_checkpoint_step, excluded.last_checkpoint_step),
        checkpoint_count = epoch_checkpoint_state.checkpoint_count + 1,
        last_threshold = excluded.last_threshold,
        last_mode = excluded.last_mode,
        last_sha16 = excluded.last_sha16,
        last_written_at_ms = excluded.last_written_at_ms
    `).run(
      input.convId,
      input.projectId,
      input.step,
      input.threshold,
      input.mode,
      input.sha16,
      Date.now(),
    )
  })
}

export function computeFileSha256(filePath: string): string {
  const bytes = fs.readFileSync(filePath)
  return createHash("sha256").update(bytes).digest("hex")
}

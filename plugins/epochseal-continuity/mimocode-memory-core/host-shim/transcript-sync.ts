/**
 * host-shim/transcript-sync.ts — Incremental `AntigravityTranscriptSync` bridging Antigravity's
 * `transcript_full.jsonl` (and `transcript.jsonl`) into MiMo-Code's `epoch_trajectory.sqlite`
 * (`session`, `message`, `part`) AND real upstream `history/extract.ts` + `history/chunk-write.ts`.
 *
 * Eliminates the 89.7% `tool_name='generic'` collapse by correlating:
 *   1. Direct `toolCallId` / `call_id` against `PLANNER_RESPONSE.tool_calls[].id` (persisted across
 *      incremental syncs in `transcript_sync_cursor.pending_calls_json`),
 *   2. Explicit nested `toolName` / `tool` / `functionName` / `commandName` fields,
 *   3. Ordered step-adjacency queue fallback against recent `PLANNER_RESPONSE.tool_calls[]`.
 */
import crypto from "crypto"
import fs from "fs"

export function sessionKeyPrefix(sessionId: string): string {
  return crypto.createHash("sha256").update(sessionId).digest("hex").slice(0, 12)
}
import { Database, eq } from "./storage"
import { MessageTable, PartTable, SessionTable, MessageID, PartID, ProjectID, SessionID, type MessageV2Types } from "./schemas"
import { extract } from "../history/extract"
import { upsertHistoryBody } from "../history/chunk-write"

interface PendingToolCall {
  toolName: string
  args: Record<string, unknown>
  messageId: string
  stepIndex: number
  timeCreated: number
}

interface PendingState {
  byId: Record<string, PendingToolCall>
  fifo: Array<PendingToolCall & { callId: string }>
}

export interface EmittedTranscriptPart {
  part: MessageV2Types.Part
  role: "user" | "assistant"
  time: number
}

export interface TranscriptSyncResult {
  ok: boolean
  sessionId: string
  projectId: string
  bytesRead: number
  linesProcessed: number
  lastStepIndex: number
  messagesUpserted: number
  partsUpserted: number
  historyRowsUpserted: number
  toolRowsTotal: number
  toolRowsGeneric: number
  genericRatioPct: number
  emittedParts?: EmittedTranscriptPart[]
  error?: string
}

const TOOL_TYPE_MAP: Record<string, string> = {
  VIEW_FILE: "read_file",
  READ_FILE: "read_file",
  WRITE_TO_FILE: "write_file",
  WRITE_FILE: "write_file",
  REPLACE_FILE_CONTENT: "edit_file",
  MULTI_REPLACE_FILE_CONTENT: "edit_file",
  EDIT_FILE: "edit_file",
  RUN_COMMAND: "run_command",
  COMMAND_STATUS: "command_status",
  SEND_COMMAND_INPUT: "send_command_input",
  GREP_SEARCH: "grep_search",
  FIND_BY_NAME: "find_by_name",
  LIST_DIR: "list_dir",
  SEARCH_WEB: "search_web",
  INVOKE_SUBAGENT: "invoke_subagent",
  SEND_MESSAGE: "send_message",
  UPDATE_FOCUS: "update_focus",
  UPDATE_STEPS: "update_steps",
  MANAGE_TASK: "manage_task",
  MCP_TOOL_CALL: "call_mcp_tool",
}

function parseTimestampMs(raw: unknown, fallbackMs: number): number {
  if (typeof raw === "number" && Number.isFinite(raw)) {
    return raw > 1e12 ? Math.floor(raw) : Math.floor(raw * 1000)
  }
  if (typeof raw === "string" && raw.trim()) {
    const parsed = Date.parse(raw)
    if (Number.isFinite(parsed)) return parsed
  }
  return fallbackMs
}

function inferToolNameFromEntry(obj: Record<string, unknown>, rawType: string): string | null {
  for (const key of ["tool_name", "toolName", "tool", "functionName", "commandName"]) {
    const v = obj[key]
    if (typeof v === "string" && v.trim() && v.trim().toLowerCase() !== "generic") {
      return v.trim()
    }
  }
  const nestedCall = (obj.toolCall || obj.tool_call || obj.call || obj.toolResponse || obj.tool_response) as Record<string, unknown> | undefined
  if (nestedCall && typeof nestedCall === "object") {
    const nv = nestedCall.name || nestedCall.tool_name || nestedCall.toolName
    if (typeof nv === "string" && nv.trim() && nv.trim().toLowerCase() !== "generic") return nv.trim()
  }
  const meta = obj.metadata as Record<string, unknown> | undefined
  if (meta && typeof meta === "object") {
    const mv = meta.toolName || meta.tool_name || meta.tool
    if (typeof mv === "string" && mv.trim() && mv.trim().toLowerCase() !== "generic") return mv.trim()
  }
  const mapped = TOOL_TYPE_MAP[rawType.toUpperCase()]
  if (mapped) return mapped

  // Heuristic inference from Antigravity GENERIC step payload structure
  const content = typeof obj.content === "string" ? obj.content : ""
  if (/^Showing lines \d+-\d+ of \d+/m.test(content)) return "read_file"
  if (/^Command exited with code \d+/m.test(content) || /^Tool is running as a background task/m.test(content)) return "run_command"
  if (/^Made \d+ replacement/m.test(content)) return "edit_file"
  if (/^Created file\.$/m.test(content.trim())) return "write_file"
  if (/^<!-- ripwire map /m.test(content)) return "ripwire_analyze"
  if (content.includes("conversationId") && content.includes("logAbsoluteUri")) return "invoke_subagent"
  if (content.trim() === "OK" && typeof obj.status === "string") return "update_state"
  return null
}

function extractTextContent(obj: Record<string, unknown>): string {
  for (const key of ["content", "text", "output", "result", "message"]) {
    const v = obj[key]
    if (typeof v === "string" && v.trim()) return v
  }
  const ui = obj.userInput as Record<string, unknown> | undefined
  if (ui && typeof ui === "object") {
    if (typeof ui.userResponse === "string" && ui.userResponse.trim()) return ui.userResponse
    if (typeof ui.text === "string" && ui.text.trim()) return ui.text
    if (Array.isArray(ui.items)) {
      const joined = ui.items
        .map((it) => (it && typeof it === "object" ? String((it as Record<string, unknown>).text || "") : String(it || "")))
        .filter(Boolean)
        .join("\n")
      if (joined.trim()) return joined
    }
  }
  const tr = (obj.toolResponse || obj.tool_response) as Record<string, unknown> | undefined
  if (tr && typeof tr === "object") {
    for (const k of ["output", "content", "result", "text"]) {
      if (typeof tr[k] === "string" && String(tr[k]).trim()) return String(tr[k])
    }
  }
  const pr = obj.plannerResponse as Record<string, unknown> | undefined
  if (pr && typeof pr === "object" && typeof pr.response === "string") return pr.response
  return ""
}

function extractToolCalls(obj: Record<string, unknown>): Array<{ id: string; name: string; args: Record<string, unknown> }> {
  const out: Array<{ id: string; name: string; args: Record<string, unknown> }> = []
  const rawList =
    (Array.isArray(obj.tool_calls) ? obj.tool_calls : null) ||
    (Array.isArray(obj.toolCalls) ? obj.toolCalls : null) ||
    (obj.plannerResponse && typeof obj.plannerResponse === "object" && Array.isArray((obj.plannerResponse as Record<string, unknown>).toolCalls)
      ? ((obj.plannerResponse as Record<string, unknown>).toolCalls as unknown[])
      : null)
  if (!rawList) return out
  for (let i = 0; i < rawList.length; i++) {
    const item = rawList[i]
    if (!item || typeof item !== "object") continue
    const rec = item as Record<string, unknown>
    const fnObj = rec.function as Record<string, unknown> | undefined
    const name = String(rec.name || fnObj?.name || rec.tool_name || rec.toolName || "").trim()
    if (!name) continue
    const id = String(rec.id || rec.callId || rec.toolCallId || `call_${i}`).trim()
    let args: Record<string, unknown> = {}
    const rawArgs = rec.args ?? rec.arguments ?? rec.argumentsJson ?? fnObj?.arguments ?? rec.input
    if (rawArgs && typeof rawArgs === "object" && !Array.isArray(rawArgs)) {
      args = rawArgs as Record<string, unknown>
    } else if (typeof rawArgs === "string" && rawArgs.trim().startsWith("{")) {
      try {
        const parsed = JSON.parse(rawArgs)
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) args = parsed as Record<string, unknown>
      } catch (err) {
        args = { raw: rawArgs.slice(0, 400), parseError: String(err) }
      }
    }
    out.push({ id, name, args })
  }
  return out
}

export function syncTranscriptToTrajectoryDb(input: {
  sessionId: string
  projectId: string
  transcriptPath: string
  worktree?: string
  fullReset?: boolean
  deferHistoryToWriter?: boolean
}): TranscriptSyncResult {
  const sessionId = SessionID.make(input.sessionId)
  const projectId = ProjectID.make(input.projectId || "global")
  const tpath = input.transcriptPath
  if (!tpath || !fs.existsSync(tpath)) {
    return {
      ok: false,
      sessionId,
      projectId,
      bytesRead: 0,
      linesProcessed: 0,
      lastStepIndex: 0,
      messagesUpserted: 0,
      partsUpserted: 0,
      historyRowsUpserted: 0,
      toolRowsTotal: 0,
      toolRowsGeneric: 0,
      genericRatioPct: 0,
      error: `TRANSCRIPT_SYNC_ERROR: transcript not found at ${tpath}`,
    }
  }

  const stat = fs.statSync(tpath)
  const db = Database.Client()
  const now = Date.now()

  // Ensure SessionTable row exists
  db.insert(SessionTable)
    .values({
      id: sessionId,
      project_id: projectId,
      parent_id: null,
      title: `session:${sessionId.slice(0, 8)}`,
      directory: input.worktree || "",
      last_checkpoint_message_id: null,
      time_created: now,
      time_updated: now,
    })
    .onConflictDoUpdate({
      target: SessionTable.id,
      set: { project_id: projectId, time_updated: now },
    })
    .run()

  // Load incremental cursor
  const curRow = db.$client
    .prepare("SELECT transcript_path, last_byte_offset, last_step_index, pending_calls_json FROM transcript_sync_cursor WHERE session_id = ?")
    .get(sessionId) as { transcript_path: string; last_byte_offset: number; last_step_index: number; pending_calls_json: string } | null

  let startOffset = 0
  let lastStepIdx = -1
  let pending: PendingState = { byId: {}, fifo: [] }
  if (!input.fullReset && curRow && curRow.transcript_path === tpath && curRow.last_byte_offset <= stat.size) {
    startOffset = curRow.last_byte_offset
    lastStepIdx = curRow.last_step_index
    try {
      const parsed = JSON.parse(curRow.pending_calls_json || "{}") as Partial<PendingState>
      pending = {
        byId: parsed.byId && typeof parsed.byId === "object" ? parsed.byId : {},
        fifo: Array.isArray(parsed.fifo) ? parsed.fifo : [],
      }
    } catch (err) {
      console.error("[epochseal.transcript-sync] corrupt pending_calls_json reset:", err)
      pending = { byId: {}, fifo: [] }
    }
  }

  const bytesToRead = Math.max(0, stat.size - startOffset)
  if (bytesToRead === 0) {
    const counts = db.$client
      .prepare(
        "SELECT COUNT(*) AS tot, SUM(CASE WHEN tool_name = 'generic' THEN 1 ELSE 0 END) AS gen FROM history_fts WHERE session_id = ? AND tool_name IS NOT NULL",
      )
      .get(sessionId) as { tot: number; gen: number | null }
    const tot = counts?.tot ?? 0
    const gen = counts?.gen ?? 0
    return {
      ok: true,
      sessionId,
      projectId,
      bytesRead: 0,
      linesProcessed: 0,
      lastStepIndex: Math.max(0, lastStepIdx),
      messagesUpserted: 0,
      partsUpserted: 0,
      historyRowsUpserted: 0,
      toolRowsTotal: tot,
      toolRowsGeneric: gen,
      genericRatioPct: tot > 0 ? Math.round((1000 * gen) / tot) / 10 : 0,
      emittedParts: [],
    }
  }

  const fd = fs.openSync(tpath, "r")
  const rawBuf = Buffer.allocUnsafe(bytesToRead)
  let actualRead = 0
  try {
    actualRead = fs.readSync(fd, rawBuf, 0, bytesToRead, startOffset)
  } finally {
    fs.closeSync(fd)
  }

  // Only consume up to the last complete newline so partial in-flight lines are never corrupted
  const sliceBuf = rawBuf.subarray(0, actualRead)
  const lastNl = sliceBuf.lastIndexOf(0x0a)
  const consumedBytes = lastNl >= 0 ? lastNl + 1 : actualRead
  const chunkText = sliceBuf.subarray(0, consumedBytes).toString("utf-8")
  const lines = chunkText.split("\n")

  let linesProcessed = 0
  let messagesUpserted = 0
  let partsUpserted = 0
  let historyRowsUpserted = 0
  let earliestMsgTs = Number.POSITIVE_INFINITY
  const nonEmptyLineCount = lines.filter((l) => l.trim().startsWith("{")).length
  const useLiveWriterForAll = Boolean(input.deferHistoryToWriter) && nonEmptyLineCount <= 64
  const emittedParts: EmittedTranscriptPart[] = []

  const upsertMsg = (msgId: MessageID, role: "user" | "assistant", timeCreated: number, extra: Record<string, unknown> = {}) => {
    const data: Record<string, unknown> = {
      id: msgId,
      sessionID: sessionId,
      role,
      agentID: "main",
      time: { created: timeCreated },
      ...extra,
    }
    db.insert(MessageTable)
      .values({ id: msgId, session_id: sessionId, agent_id: "main", time_created: timeCreated, data })
      .onConflictDoUpdate({ target: MessageTable.id, set: { data } })
      .run()
    messagesUpserted++
  }

  const upsertPartAndHistory = (part: MessageV2Types.Part, role: "user" | "assistant", timeCreated: number) => {
    db.insert(PartTable)
      .values({
        id: part.id,
        message_id: part.messageID,
        session_id: sessionId,
        time_created: timeCreated,
        data: part as unknown as Record<string, unknown>,
      })
      .onConflictDoUpdate({
        target: PartTable.id,
        set: { data: part as unknown as Record<string, unknown> },
      })
      .run()
    partsUpserted++

    if (useLiveWriterForAll) {
      emittedParts.push({ part, role, time: timeCreated })
      return
    }

    const extracted = extract(part, role)
    if (extracted) {
      upsertHistoryBody(db, {
        part_id: part.id,
        session_id: sessionId,
        message_id: part.messageID,
        project_id: projectId,
        kind: extracted.kind,
        tool_name: extracted.tool_name,
        body: extracted.body,
        body_idx: extracted.body_idx,
        time_created: timeCreated,
      })
      historyRowsUpserted++
    }
    if (input.deferHistoryToWriter) {
      emittedParts.push({ part, role, time: timeCreated })
      if (emittedParts.length > 16) emittedParts.shift()
    }
  }

  const runTx = db.$client.transaction(() => {
    let seq = Math.max(0, lastStepIdx + 1)
    for (const rawLine of lines) {
      const trimmed = rawLine.trim()
      if (!trimmed.startsWith("{")) continue
      let obj: Record<string, unknown>
      try {
        obj = JSON.parse(trimmed) as Record<string, unknown>
      } catch (err) {
        console.error("[epochseal.transcript-sync] skipping malformed JSONL line:", String(err))
        continue
      }
      linesProcessed++

      const stepIdx = typeof obj.step_index === "number" ? obj.step_index : typeof obj.stepIndex === "number" ? obj.stepIndex : seq
      seq = Math.max(seq + 1, stepIdx + 1)
      lastStepIdx = Math.max(lastStepIdx, stepIdx)

      const rawType = String(obj.type || obj.stepType || "").toUpperCase().replace(/^CORTEX_STEP_TYPE_/, "")
      const metaObj = obj.metadata as Record<string, unknown> | undefined
      const explicitRawTs = obj.timestamp ?? obj.createdAt ?? obj.created_at ?? obj.time ?? metaObj?.createdAt ?? metaObj?.created_at
      const ts = parseTimestampMs(explicitRawTs, now)
      if (explicitRawTs !== undefined && explicitRawTs !== null && ts > 0 && ts < earliestMsgTs) {
        earliestMsgTs = ts
      }
      const sKey = sessionKeyPrefix(sessionId)
      const msgId = MessageID.make(`msg_${sKey}_${String(stepIdx).padStart(7, "0")}`)

      if (rawType === "USER_INPUT") {
        const src = String(obj.source || "").toUpperCase()
        const text = extractTextContent(obj)
        if (!text.trim()) continue
        const isSynthetic = src === "SYSTEM" || text.includes("<SYSTEM_MESSAGE>")
        upsertMsg(msgId, "user", ts, { model: { providerID: "antigravity", modelID: "gemini-4-neon-high" } })
        upsertPartAndHistory(
          {
            id: PartID.make(`prt_${sKey}_${String(stepIdx).padStart(7, "0")}_txt`),
            messageID: msgId,
            sessionID: sessionId,
            type: "text",
            text,
            synthetic: isSynthetic,
          },
          "user",
          ts,
        )
        continue
      }

      if (rawType === "PLANNER_RESPONSE") {
        const model = String(obj.model || "gemini-4-neon-high")
        const toolCalls = extractToolCalls(obj)
        // BUG-1a: Upstream session/checkpoint.ts::computeBoundary requires assistant finish != undefined!
        upsertMsg(msgId, "assistant", ts, {
          modelID: model,
          providerID: "antigravity",
          finish: toolCalls.length > 0 ? "tool-calls" : "stop",
          tokens: { input: 0, output: 0, cache: { read: 0, write: 0 } },
        })
        const respText = extractTextContent(obj)
        if (respText.trim()) {
          upsertPartAndHistory(
            {
              id: PartID.make(`prt_${sKey}_${String(stepIdx).padStart(7, "0")}_resp`),
              messageID: msgId,
              sessionID: sessionId,
              type: "text",
              text: respText,
            },
            "assistant",
            ts,
          )
        }
        const thinking = typeof obj.thinking === "string" ? obj.thinking : ""
        if (thinking.trim()) {
          upsertPartAndHistory(
            {
              id: PartID.make(`prt_${sKey}_${String(stepIdx).padStart(7, "0")}_reas`),
              messageID: msgId,
              sessionID: sessionId,
              type: "reasoning",
              text: thinking,
            },
            "assistant",
            ts,
          )
        }
        for (const tc of toolCalls) {
          const rec: PendingToolCall = {
            toolName: tc.name,
            args: tc.args,
            messageId: msgId,
            stepIndex: stepIdx,
            timeCreated: ts,
          }
          pending.byId[tc.id] = rec
          pending.fifo.push({ ...rec, callId: tc.id })
          if (pending.fifo.length > 256) pending.fifo.shift()
        }
        continue
      }

      // Tool result / GENERIC / typed tool step — correlate with pending PLANNER_RESPONSE.tool_calls[]
      const trObj = (obj.toolResponse || obj.tool_response) as Record<string, unknown> | undefined
      const callId = String(obj.toolCallId || obj.tool_call_id || obj.callId || obj.call_id || trObj?.toolCallId || trObj?.tool_call_id || trObj?.callId || "").trim()
      let matched: PendingToolCall | undefined
      if (callId && pending.byId[callId]) {
        matched = pending.byId[callId]
        delete pending.byId[callId]
        pending.fifo = pending.fifo.filter((x) => x.callId !== callId)
      }

      const inferred = inferToolNameFromEntry(obj, rawType)
      if (!matched && (rawType === "GENERIC" || rawType.includes("TOOL") || inferred)) {
        // Step-adjacency FIFO correlation: pop oldest pending call within 24 steps
        const nextIdx = pending.fifo.findIndex((c) => stepIdx >= c.stepIndex && stepIdx - c.stepIndex <= 24)
        if (nextIdx >= 0) {
          const popped = pending.fifo.splice(nextIdx, 1)[0]
          delete pending.byId[popped.callId]
          matched = popped
        }
      }

      const content = extractTextContent(obj)
      const errText = typeof obj.error === "string" ? obj.error : ""
      if (!content.trim() && !errText.trim() && !matched) continue

      const effToolName = matched?.toolName || inferred || (rawType && rawType !== "GENERIC" ? rawType.toLowerCase() : "generic")
      const parentMsgId = matched ? MessageID.make(matched.messageId) : msgId
      if (!matched) {
        upsertMsg(parentMsgId, "assistant", ts, {
          finish: "tool-calls",
          tokens: { input: 0, output: 0, cache: { read: 0, write: 0 } },
        })
      }

      const toolArgs: Record<string, unknown> =
        matched?.args && Object.keys(matched.args).length > 0
          ? matched.args
          : obj.args && typeof obj.args === "object" && !Array.isArray(obj.args)
            ? (obj.args as Record<string, unknown>)
            : {}

      const isErr = Boolean(errText.trim()) || String(obj.status || "").toUpperCase() === "ERROR"
      const part: MessageV2Types.ToolPart = {
        id: PartID.make(`prt_${sKey}_${String(stepIdx).padStart(7, "0")}_tool`),
        messageID: parentMsgId,
        sessionID: sessionId,
        type: "tool",
        callID: callId || `call_${stepIdx}`,
        tool: effToolName,
        state: isErr
          ? { status: "error", input: toolArgs, error: errText || content || "tool error", time: { start: ts, end: ts } }
          : { status: "completed", input: toolArgs, output: content || "(ok)", time: { start: ts, end: ts } },
      }
      upsertPartAndHistory(part, "assistant", ts)
    }

    // Prune stale pending_calls map so serialized cursor stays small
    const byIdKeys = Object.keys(pending.byId)
    if (byIdKeys.length > 256) {
      for (const k of byIdKeys.slice(0, byIdKeys.length - 256)) delete pending.byId[k]
    }
    if (Number.isFinite(earliestMsgTs) && earliestMsgTs > 0) {
      db.$client
        .prepare("UPDATE session SET time_created = MIN(time_created, ?) WHERE id = ?")
        .run(Math.floor(earliestMsgTs), sessionId)
    }
    const newOffset = startOffset + consumedBytes
    db.$client
      .prepare(
        `INSERT INTO transcript_sync_cursor (session_id, transcript_path, last_byte_offset, last_step_index, pending_calls_json, updated_at)
         VALUES (?, ?, ?, ?, ?, ?)
         ON CONFLICT(session_id) DO UPDATE SET
           transcript_path = excluded.transcript_path,
           last_byte_offset = excluded.last_byte_offset,
           last_step_index = excluded.last_step_index,
           pending_calls_json = excluded.pending_calls_json,
           updated_at = excluded.updated_at`,
      )
      .run(sessionId, tpath, newOffset, lastStepIdx, JSON.stringify(pending), Date.now())
  })

  try {
    runTx()
  } catch (err) {
    return {
      ok: false,
      sessionId,
      projectId,
      bytesRead: consumedBytes,
      linesProcessed,
      lastStepIndex: Math.max(0, lastStepIdx),
      messagesUpserted,
      partsUpserted,
      historyRowsUpserted,
      toolRowsTotal: 0,
      toolRowsGeneric: 0,
      genericRatioPct: 0,
      error: `TRANSCRIPT_SYNC_ERROR: ${String(err)}`,
    }
  }

  const counts = db.$client
    .prepare(
      "SELECT COUNT(*) AS tot, SUM(CASE WHEN tool_name = 'generic' THEN 1 ELSE 0 END) AS gen FROM history_fts WHERE session_id = ? AND tool_name IS NOT NULL",
    )
    .get(sessionId) as { tot: number; gen: number | null }
  const tot = counts?.tot ?? 0
  const gen = counts?.gen ?? 0

  return {
    ok: true,
    sessionId,
    projectId,
    bytesRead: consumedBytes,
    linesProcessed,
    lastStepIndex: Math.max(0, lastStepIdx),
    messagesUpserted,
    partsUpserted,
    historyRowsUpserted,
    toolRowsTotal: tot,
    toolRowsGeneric: gen,
    genericRatioPct: tot > 0 ? Math.round((1000 * gen) / tot) / 10 : 0,
    emittedParts,
  }
}

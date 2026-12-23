/**
 * host-shim/actor-spawn.ts — Native multi-turn Antigravity ACP subagent driver
 * (`agy acp --stdio --agent <name>`), `spawnRef`, `prefixCaptureRef`, `ActorRegistry`,
 * `TaskRegistry`, `Session`, `WriterCachePerf`, and `Tool.define`.
 *
 * ZERO single-line CLI print scripting anywhere in this file.
 * Every MiMo-Code writer (`checkpoint-writer`, `dream`, `distill`) runs as a real native
 * plugin agent under `plugins/epochseal-continuity/agents/*.md` with full native tools
 * (`read_file`, `edit_file`, `write_file`, `run_command`) and prefix-cached Turn-2 retries
 * inside the exact same live ACP `sessionId`.
 */
import crypto from "crypto"
import fs from "fs"
import os from "os"
import path from "path"
import { Context, Deferred, Effect, Layer } from "effect"
import { ActorTable, MessageTable, PartTable, SessionTable, TaskTable, MessageID, PartID, SessionID, ProjectID, type ModelID, type ProviderID, type MessageV2Types } from "./schemas"
import { Database, and, asc, desc, eq, gte, lt } from "./storage"
import { Config, Instance, getActiveSessionId } from "./config"
import { resolveEpochMarkdownRoot, resolveMimoDataDir } from "./global"
import { emitBusEventSync } from "./bus"
import { CheckpointSplitoverPlugin } from "../plugin/checkpoint-splitover"
import { serializeTrajectoryMessages, userQueryText, assistantFinalText, sessionErrorText } from "../session/trajectory"
import type { ActorStopOutput } from "./mimo-plugin"

// ── Types matching upstream `@/actor/spawn` & `@/tool/actor` ────────────────

export interface FailureInfo {
  kind: "transient" | "deterministic" | "timeout" | "overflow"
  name: string
  message: string
  retryable: boolean
}

export type AgentOutcome =
  | { status: "success"; acpSessionId?: string; cachedReadTokens?: number; turns?: number }
  | { status: "failure"; failure: FailureInfo; acpSessionId?: string }
  | { status: "cancelled" }

export interface ForkContext {
  system?: string
  tools?: readonly string[]
  inheritedMessages: Array<{ role: string; content: string }>
  parentPermission?: Record<string, unknown>
  watermarkMsgID: MessageID
  model: { providerID: ProviderID; modelID: ModelID }
}

export interface ActorPromptOps {
  prompt?: (input: Record<string, unknown>) => Promise<unknown>
}

export interface SpawnInput {
  mode: "subagent"
  sessionID: SessionID
  parentSessionID?: SessionID
  agentType: string
  description: string
  task: string
  context?: string
  tools?: readonly string[]
  model?: { providerID: ProviderID; modelID: ModelID }
  background?: boolean
  forkContext?: ForkContext
}

export interface SpawnResult {
  actorID: string
  outcome: Deferred.Deferred<AgentOutcome>
}

export interface ActorSpawner {
  readonly spawn: (input: SpawnInput) => Effect.Effect<SpawnResult>
}

export const WriterCachePerf = {
  type: "actor.writer.cache_perf" as const,
}

// ── Multi-Turn Native Antigravity ACP Subagent Client ───────────────────────

export type NativeEpochAgent = "epochseal-checkpoint-writer" | "epochseal-dream" | "epochseal-distill"

export function mapAgentTypeToNativePluginAgent(agentType: string): NativeEpochAgent {
  const clean = agentType.trim().toLowerCase()
  if (clean === "dream" || clean === "epochseal-dream") return "epochseal-dream"
  if (clean === "distill" || clean === "epochseal-distill") return "epochseal-distill"
  return "epochseal-checkpoint-writer"
}

export function resolveAgyBinary(): string {
  const candidates = [
    (process.env.AGY_CLI_BIN || "").trim(),
    path.join(os.homedir(), ".local", "bin", "agy"),
    "/usr/local/bin/agy",
    "/opt/agy",
  ].filter(Boolean)
  for (const cand of candidates) {
    if (fs.existsSync(cand)) return cand
  }
  return candidates[0] || "agy"
}

export interface AcpPromptResult {
  stopReason: string
  cachedReadTokens: number
  textOutput: string
  toolCalls: string[]
}

export interface AcpSubagentSession {
  readonly agentName: NativeEpochAgent
  readonly modelId: string
  readonly sessionId: string
  prompt(text: string, timeoutMs: number): Promise<AcpPromptResult>
  close(): Promise<void>
}

interface PendingRpc {
  resolve: (val: Record<string, unknown>) => void
  reject: (err: Error) => void
  timer: ReturnType<typeof setTimeout>
}

export async function openAcpSubagentSession(opts: {
  agentName: NativeEpochAgent
  cwd: string
  addDirs: readonly string[]
  modelId: string
  initTimeoutMs?: number
}): Promise<AcpSubagentSession> {
  const agyBin = resolveAgyBinary()
  const uniqueAddDirs = [...new Set(opts.addDirs.map((d) => path.resolve(d)).filter((d) => fs.existsSync(d)))]
  const argv: string[] = [agyBin, "acp", "--stdio", "--agent", opts.agentName]
  for (const dir of uniqueAddDirs) {
    argv.push("--add-dir", dir)
  }
  argv.push("--dangerously-skip-permissions")

  const env: Record<string, string> = {}
  for (const [k, v] of Object.entries(process.env)) {
    if (v !== undefined) env[k] = v
  }
  // AP-F9 recursion-proof env: never trigger host hooks or nested writers inside an ACP child
  env.AGY_DISABLE_HOOKS = "1"
  env.AGY_STOP_REVIEWER_CHILD = "1"
  env.AGY_DISABLE_DETACHED_WRITER = "1"

  fs.mkdirSync(opts.cwd, { recursive: true })
  const proc = Bun.spawn(argv, {
    cwd: opts.cwd,
    env,
    stdin: "pipe",
    stdout: "pipe",
    stderr: "pipe",
  })

  let nextId = 1
  const pending = new Map<number, PendingRpc>()
  let collectedText: string[] = []
  let collectedTools: string[] = []
  let seenToolCallIds = new Set<string>()
  let closed = false

  const failAllPending = (err: Error) => {
    for (const [id, p] of pending.entries()) {
      clearTimeout(p.timer)
      p.reject(err)
      pending.delete(id)
    }
  }

  // Background NDJSON reader on child stdout
  const stdoutReader = (async () => {
    const decoder = new TextDecoder()
    let buf = ""
    const reader = proc.stdout.getReader()
    try {
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buf += decoder.decode(value, { stream: true })
        let nl = buf.indexOf("\n")
        while (nl >= 0) {
          const line = buf.slice(0, nl).trim()
          buf = buf.slice(nl + 1)
          nl = buf.indexOf("\n")
          if (!line.startsWith("{")) continue
          let msg: Record<string, unknown>
          try {
            msg = JSON.parse(line) as Record<string, unknown>
          } catch (parseErr) {
            console.error("[epochseal.acp] malformed JSON line from child:", String(parseErr))
            continue
          }
          if (typeof msg.id === "number" && pending.has(msg.id)) {
            const p = pending.get(msg.id)!
            pending.delete(msg.id)
            clearTimeout(p.timer)
            if (msg.error) {
              p.reject(new Error(`ACP_RPC_ERROR: ${JSON.stringify(msg.error)}`))
            } else {
              p.resolve((msg.result as Record<string, unknown>) ?? {})
            }
          } else if (msg.method === "session/update" && msg.params && typeof msg.params === "object") {
            const params = msg.params as Record<string, unknown>
            const upd = (params.update as Record<string, unknown> | undefined) ?? params
            const kind = String(upd.sessionUpdate || upd.type || "")
            if (kind === "agent_message_chunk") {
              const content = upd.content as Record<string, unknown> | undefined
              if (content && typeof content.text === "string") collectedText.push(content.text)
            } else if (kind === "tool_call" || kind === "tool_call_update") {
              const tName = String(upd.title || upd.name || upd.toolName || "").trim()
              const callId = String(upd.toolCallId || upd.callId || upd.id || "").trim()
              if (tName) {
                if (callId) {
                  if (!seenToolCallIds.has(callId)) {
                    seenToolCallIds.add(callId)
                    collectedTools.push(tName)
                  }
                } else if (kind === "tool_call") {
                  collectedTools.push(tName)
                }
              }
            }
          }
        }
      }
    } catch (readErr) {
      if (!closed) failAllPending(new Error(`ACP_STDOUT_READ_ERROR: ${String(readErr)}`))
    } finally {
      reader.releaseLock()
      if (!closed) failAllPending(new Error("ACP_PROCESS_EOF_BEFORE_RESPONSE"))
    }
  })()
  void stdoutReader

  // Drain stderr asynchronously so pipes never block
  let stderrTail = ""
  const stderrReader = (async () => {
    const decoder = new TextDecoder()
    const reader = proc.stderr.getReader()
    try {
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        stderrTail = (stderrTail + decoder.decode(value, { stream: true })).slice(-2000)
      }
    } catch (err) {
      console.error("[epochseal.acp] stderr drain error:", err)
    } finally {
      reader.releaseLock()
    }
  })()
  void stderrReader

  const sendRpc = (method: string, params: Record<string, unknown>, timeoutMs: number): Promise<Record<string, unknown>> => {
    return new Promise((resolve, reject) => {
      if (closed) {
        reject(new Error("ACP_SESSION_CLOSED"))
        return
      }
      const id = nextId++
      const timer = setTimeout(() => {
        pending.delete(id)
        reject(new Error(`ACP_SUBAGENT_TIMEOUT_2888: method=${method} exceeded ${timeoutMs}ms (stderr=${stderrTail.slice(-300)})`))
      }, timeoutMs)
      pending.set(id, { resolve, reject, timer })
      const wire = JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n"
      try {
        proc.stdin.write(wire)
        proc.stdin.flush()
      } catch (wErr) {
        clearTimeout(timer)
        pending.delete(id)
        reject(new Error(`ACP_STDIN_WRITE_ERROR: ${String(wErr)}`))
      }
    })
  }

  const initTimeout = opts.initTimeoutMs ?? 20_000
  try {
    await sendRpc("initialize", { protocolVersion: 1, clientCapabilities: {} }, initTimeout)
    const created = await sendRpc("session/new", { cwd: opts.cwd, mcpServers: [] }, initTimeout)
    const sessionId = String(created.sessionId || "")
    if (!sessionId) {
      throw new Error(`ACP_SESSION_NEW_MISSING_ID: ${JSON.stringify(created)}`)
    }
    if (opts.modelId) {
      await sendRpc("session/set_model", { sessionId, modelId: opts.modelId }, initTimeout)
    }

    return {
      agentName: opts.agentName,
      modelId: opts.modelId,
      sessionId,
      async prompt(text: string, timeoutMs: number): Promise<AcpPromptResult> {
        collectedText = []
        collectedTools = []
        seenToolCallIds = new Set<string>()
        const res = await sendRpc(
          "session/prompt",
          { sessionId, prompt: [{ type: "text", text }] },
          timeoutMs,
        )
        const usage = (res.usage as Record<string, unknown> | undefined) ?? {}
        const cachedReadTokens = Number(usage.cachedReadTokens ?? usage.cacheReadInputTokens ?? 0) || 0
        return {
          stopReason: String(res.stopReason || "end_turn"),
          cachedReadTokens,
          textOutput: collectedText.join(""),
          toolCalls: [...collectedTools],
        }
      },
      async close(): Promise<void> {
        if (closed) return
        try {
          await sendRpc("session/close", { sessionId }, 800)
        } catch (closeErr) {
          console.error("[epochseal.acp] session/close error:", closeErr)
        }
        closed = true
        failAllPending(new Error("ACP_SESSION_CLOSED"))
        try {
          proc.stdin.end()
        } catch (endErr) {
          console.error("[epochseal.acp] stdin end error:", endErr)
        }
        try {
          proc.kill()
        } catch (killErr) {
          console.error("[epochseal.acp] proc kill error:", killErr)
        }
        await proc.exited.catch((e) => console.error("[epochseal.acp] proc exit wait error:", e))
      },
    }
  } catch (err) {
    closed = true
    failAllPending(err instanceof Error ? err : new Error(String(err)))
    try {
      proc.kill()
    } catch (killErr) {
      console.error("[epochseal.acp] cleanup kill error:", killErr)
    }
    throw err
  }
}

// ── Last ACP Execution Telemetry (observable by CLI & tests) ────────────────

export interface LastAcpRunTelemetry {
  agentName: NativeEpochAgent
  acpSessionId: string
  turns: number
  cachedReadTokens: number
  toolCalls: string[]
  splitoverTriggered: boolean
  retryReasons: string[]
  status: "success" | "failure"
  error?: string
}

let lastAcpRun: LastAcpRunTelemetry | null = null
let pendingStage1Context = ""

export function getLastAcpRunTelemetry(): LastAcpRunTelemetry | null {
  return lastAcpRun
}

export function setPendingStage1Context(ctx: string): void {
  pendingStage1Context = ctx
}

export function sanitizeSingleLineSummary(raw: string, maxChars = 120): string {
  const clean = String(raw || "")
    .replace(/\s+/g, " ")
    .trim()
  if (clean.length <= maxChars) return clean
  return clean.slice(0, Math.max(16, maxChars - 1)).trimEnd() + "…"
}

export function recordExternalAcpActorStart(input: {
  agentName: NativeEpochAgent
  sessionID: string
  parentSessionID: string
  description: string
  acpSessionId?: string | null
}): string {
  const actorID = `act_${crypto.randomBytes(6).toString("hex")}`
  const now = Date.now()
  Database.use((db) =>
    db
      .insert(ActorTable)
      .values({
        actor_id: actorID,
        session_id: SessionID.make(input.sessionID),
        parent_session_id: SessionID.make(input.parentSessionID),
        agent: input.agentName,
        description: sanitizeSingleLineSummary(input.description, 120),
        status: "running",
        acp_session_id: input.acpSessionId ?? null,
        time_created: now,
        time_updated: now,
      })
      .onConflictDoUpdate({
        target: ActorTable.actor_id,
        set: { status: "running", acp_session_id: input.acpSessionId ?? null, time_updated: now },
      })
      .run(),
  )
  return actorID
}

export function recordExternalAcpActorFinish(input: {
  actorID: string
  sessionDir: string
  telemetry: LastAcpRunTelemetry
}): void {
  Database.use((db) =>
    db
      .update(ActorTable)
      .set({
        status: input.telemetry.status === "success" ? "completed" : "failed",
        acp_session_id: input.telemetry.acpSessionId || null,
        time_updated: Date.now(),
      })
      .where(eq(ActorTable.actor_id, input.actorID))
      .run(),
  )
  lastAcpRun = input.telemetry
  appendAcpSessionAudit(input.sessionDir, input.telemetry)
}

function appendAcpSessionAudit(sessionDir: string, rec: LastAcpRunTelemetry): void {
  try {
    fs.mkdirSync(sessionDir, { recursive: true })
    fs.appendFileSync(
      path.join(sessionDir, ".acp-sessions.jsonl"),
      JSON.stringify({ ...rec, timestamp: new Date().toISOString() }) + "\n",
      "utf-8",
    )
  } catch (err) {
    console.error("[epochseal.acp] failed to persist .acp-sessions.jsonl:", err)
  }
}

// ── Late-bound `spawnRef` & `prefixCaptureRef` ──────────────────────────────

function formatDeltaContextForPrompt(forkCtx?: ForkContext): string {
  if (!forkCtx || !forkCtx.inheritedMessages || forkCtx.inheritedMessages.length === 0) return ""
  const lines: string[] = [
    "",
    "## Session Delta Since Last Checkpoint (cold-start fork=false)",
    `Watermark messageID: ${forkCtx.watermarkMsgID}`,
  ]
  for (const m of forkCtx.inheritedMessages.slice(-40)) {
    const body = String(m.content || "").trim()
    if (!body) continue
    lines.push(`- [${m.role}] ${body.slice(0, 600)}`)
  }
  return lines.join("\n")
}

async function executeAcpSpawnLifecycle(input: SpawnInput, actorID: string): Promise<AgentOutcome> {
  const cfg = Config.loadSync()
  const agentName = mapAgentTypeToNativePluginAgent(input.agentType)
  const modelId = cfg.acpSubagent?.model || String(input.model?.modelID || Config.resolveDynamicLightHigh())
  const timeoutMs = Math.max(10_000, Config.resolveAcpTimeoutSec(cfg) * 1000)
  const retryMax = Math.max(1, cfg.checkpoint?.retryMax ?? 2)
  const parentSessionID = input.parentSessionID ?? input.sessionID

  const mdRoot = resolveEpochMarkdownRoot()
  const dataDir = resolveMimoDataDir()
  const sessionDir = path.join(mdRoot, "sessions", parentSessionID)
  fs.mkdirSync(sessionDir, { recursive: true })

  const now = Date.now()
  Database.use((db) =>
    db
      .insert(ActorTable)
      .values({
        actor_id: actorID,
        session_id: input.sessionID,
        parent_session_id: parentSessionID,
        agent: agentName,
        description: sanitizeSingleLineSummary(input.description, 120),
        status: "running",
        acp_session_id: null,
        time_created: now,
        time_updated: now,
      })
      .onConflictDoUpdate({
        target: ActorTable.actor_id,
        set: { status: "running", time_updated: now },
      })
      .run(),
  )

  let acp: AcpSubagentSession | null = null
  const retryReasons: string[] = []
  let splitoverTriggered = false
  let totalCachedReadTokens = 0
  let turns = 0
  const allToolCalls: string[] = []

  try {
    acp = await openAcpSubagentSession({
      agentName,
      cwd: sessionDir,
      addDirs: [mdRoot, dataDir, Instance.worktree],
      modelId,
      initTimeoutMs: Math.min(25_000, timeoutMs),
    })

    Database.use((db) =>
      db
        .update(ActorTable)
        .set({ acp_session_id: acp!.sessionId, time_updated: Date.now() })
        .where(eq(ActorTable.actor_id, actorID))
        .run(),
    )

    const deltaSection = formatDeltaContextForPrompt(input.forkContext)
    const stage1Block = pendingStage1Context
      ? `\n\n## Stage-1 System One (:8090) Classified Durable Facts (Prefilter Kept)\n${pendingStage1Context}\n`
      : ""
    const validatorReminder =
      agentName === "epochseal-checkpoint-writer"
        ? "\n\n## Validator Format Requirement (session/checkpoint-validator.ts)\nEnsure line 1 of checkpoint.md is `Topic: <≤80-char summary>` (no leading `#`) and preserve the sub-sections `### Execution context`, `### Live resources`, `### Session metadata`, `### Discovered`, and `### Dead ends` in order under the 11 `## §1..§11` headings.\n"
        : ""
    const ckptFilePath = path.join(sessionDir, "checkpoint.md")
    const notesFilePath = path.join(sessionDir, "notes.md")
    const hashFile = (p: string): string =>
      fs.existsSync(p) ? crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex") : ""
    const ckptHashBefore = hashFile(ckptFilePath)
    const ckptBytesBefore = fs.existsSync(ckptFilePath) ? fs.statSync(ckptFilePath).size : 0
    const notesBefore = fs.existsSync(notesFilePath) ? fs.readFileSync(notesFilePath, "utf-8") : ""
    const notesHadEntries = /\n## \[/.test(notesBefore)
    const hasIncomingWork = Boolean(deltaSection || stage1Block || notesHadEntries)
    const ckptWriteHint =
      ckptBytesBefore >= 1800
        ? "Because `CHECKPOINT_PATH` already contains populated `§1..§11` sections, update ONLY the changed sections (typically `§2`, `§5`, `§6`, `§7`/`§8`/`§10`) using 1–3 targeted `edit_file` calls in ONE parallel batch rather than rewriting the whole file from scratch"
        : "commit the full updated `CHECKPOINT_PATH` in ONE `write_file(Overwrite=true)` call rather than serial `edit_file` round-trips"

    const agyToolMapping =
      "\n\n## Antigravity Native Tool Mapping\n" +
      "- Use your built-in tools `read_file`, `edit_file`, and `write_file` directly (they map 1:1 to `read`, `edit`, and `write`; never call external MCP `apply_edits` or read MCP schema files).\n" +
      (agentName === "epochseal-checkpoint-writer"
        ? "- If no separate `task` tool is declared, populate `## §4 Task tree` strictly from any `SUBAGENT PROGRESS` block above (or `(none)` if absent). " +
          (notesHadEntries
            ? `Read \`CHECKPOINT_PATH\`, \`MEMORY_PATH\`, and \`NOTES_PATH\` in parallel in one turn, then ${ckptWriteHint} and overwrite \`NOTES_PATH\` with the exact 2-line template in the same parallel batch. `
            : `\`NOTES_PATH\` is currently the empty 2-line template (0 entries) — do NOT read or edit \`NOTES_PATH\`. Read \`CHECKPOINT_PATH\` (and \`MEMORY_PATH\` only if a new cross-session architectural decision emerged) in one turn, skip already-extracted spillover shards, and ${ckptWriteHint}. `) +
          "Once the edit/write succeeds, reply with a single short line `CHECKPOINT_UPDATED` and stop immediately (no recap).\n"
        : "- Use `run_command` for read-only `sqlite3` trajectory queries and `write_file`/`edit_file` to write memory or skill artifacts directly to disk.\n")

    const turn1Prompt = input.task + deltaSection + stage1Block + validatorReminder + agyToolMapping
    const r1 = await acp.prompt(turn1Prompt, timeoutMs)
    turns += 1
    totalCachedReadTokens += r1.cachedReadTokens
    allToolCalls.push(...r1.toolCalls)

    // Real upstream CheckpointSplitoverPlugin `actor.preStop` validation + SAME-SESSION Turn-2 retry!
    if (agentName === "epochseal-checkpoint-writer") {
      const hooks = await CheckpointSplitoverPlugin({
        project: { id: Instance.project.id, worktree: Instance.worktree },
        directory: Instance.directory,
        worktree: Instance.worktree,
        client: { config: { get: async () => ({ data: cfg as unknown as Record<string, unknown> }) } },
      })
      const preStop = hooks["actor.preStop"]
      if (preStop) {
        for (let attempt = 0; attempt <= retryMax; attempt++) {
          const out: ActorStopOutput = {}
          await preStop.run(
            {
              sessionID: input.sessionID,
              parentSessionID,
              actorID,
              agentType: "checkpoint-writer",
            },
            out,
          )
          if (!out.continue || !out.reason) {
            const ckptHashAfter = hashFile(ckptFilePath)
            const notesAfter = fs.existsSync(notesFilePath) ? fs.readFileSync(notesFilePath, "utf-8") : ""
            if (hasIncomingWork && ckptHashAfter === ckptHashBefore) {
              out.continue = true
              out.reason =
                "CHECKPOINT_NOT_UPDATED: CHECKPOINT_PATH on disk was not modified. Use native `edit_file` or `write_file` to update CHECKPOINT_PATH with the new session progress and Stage-1 facts now."
            } else if (notesHadEntries && /\n## \[/.test(notesAfter)) {
              out.continue = true
              out.reason =
                "NOTES_NOT_RECONCILED: NOTES_PATH still has unreconciled entries. Fold them into CHECKPOINT_PATH or MEMORY_PATH and overwrite NOTES_PATH with the exact 2-line NOTES_TEMPLATE using `write_file`."
            }
          }
          if (!out.continue || !out.reason) {
            break
          }
          retryReasons.push(out.reason)
          if (out.reason.includes("extract") || out.reason.includes("budget") || out.reason.includes("spill")) {
            splitoverTriggered = true
          }
          if (attempt >= retryMax) {
            throw new Error(`CHECKPOINT_VALIDATION_EXHAUSTED: ${out.reason.slice(0, 260)}`)
          }
          // Turn 2+ inside the EXACT SAME live ACP sessionId (prefix-cached!)
          const rNext = await acp.prompt(out.reason, timeoutMs)
          turns += 1
          totalCachedReadTokens += rNext.cachedReadTokens
          allToolCalls.push(...rNext.toolCalls)
        }
      }
    }

    const sid = acp.sessionId
    await acp.close()
    acp = null

    Database.use((db) =>
      db
        .update(ActorTable)
        .set({ status: "completed", time_updated: Date.now() })
        .where(eq(ActorTable.actor_id, actorID))
        .run(),
    )

    lastAcpRun = {
      agentName,
      acpSessionId: sid,
      turns,
      cachedReadTokens: totalCachedReadTokens,
      toolCalls: allToolCalls,
      splitoverTriggered,
      retryReasons,
      status: "success",
    }
    appendAcpSessionAudit(sessionDir, lastAcpRun)
    return { status: "success", acpSessionId: sid, cachedReadTokens: totalCachedReadTokens, turns }
  } catch (err) {
    const errMsg = err instanceof Error ? err.message : String(err)
    const sid = acp?.sessionId ?? ""
    if (acp) await acp.close()

    Database.use((db) =>
      db
        .update(ActorTable)
        .set({ status: "failed", time_updated: Date.now() })
        .where(eq(ActorTable.actor_id, actorID))
        .run(),
    )

    const isTimeout = errMsg.includes("TIMEOUT")
    const isOverflow = errMsg.includes("OVERFLOW") || errMsg.includes("VALIDATION_EXHAUSTED")
    lastAcpRun = {
      agentName,
      acpSessionId: sid,
      turns,
      cachedReadTokens: totalCachedReadTokens,
      toolCalls: allToolCalls,
      splitoverTriggered,
      retryReasons,
      status: "failure",
      error: errMsg,
    }
    appendAcpSessionAudit(sessionDir, lastAcpRun)
    return {
      status: "failure",
      acpSessionId: sid,
      failure: {
        kind: isTimeout ? "timeout" : isOverflow ? "overflow" : "transient",
        name: isTimeout ? "ACP_SUBAGENT_TIMEOUT_2888" : "ACP_SUBAGENT_ERROR",
        message: errMsg,
        retryable: !isOverflow,
      },
    }
  }
}

export const defaultActorSpawner: ActorSpawner = {
  spawn(input: SpawnInput): Effect.Effect<SpawnResult> {
    return Effect.gen(function* () {
      const actorID = `act_${crypto.randomBytes(6).toString("hex")}`
      const outcome = yield* Deferred.make<AgentOutcome>()
      // Run real ACP subagent session asynchronously so tryStartCheckpointWriter settles via Deferred.await
      void executeAcpSpawnLifecycle(input, actorID)
        .then((res) => Effect.runPromise(Deferred.succeed(outcome, res)))
        .catch((err) =>
          Effect.runPromise(
            Deferred.succeed(outcome, {
              status: "failure",
              failure: {
                kind: "transient",
                name: "ACP_SPAWN_CRASH",
                message: String(err),
                retryable: true,
              },
            }),
          ),
        )
      return { actorID, outcome }
    })
  },
}

export const spawnRef: { current: ActorSpawner | undefined } = {
  current: defaultActorSpawner,
}

export type PrefixBuilder = (input: {
  sessionID: SessionID
  agentName: string
  providerID: ProviderID
  modelID: ModelID
  msgs: readonly MessageV2Types.WithParts[]
}) => Effect.Effect<{
  system: string
  tools: string[]
  inheritedMessages: Array<{ role: string; content: string }>
  parentPermission: Record<string, unknown>
}>

export const prefixCaptureRef: { current: PrefixBuilder | undefined } = {
  current: (input) =>
    Effect.sync(() => {
      // Genuinely consume upstream session/trajectory.ts serializers so data: URLs are stripped
      // and user/assistant/error text extraction uses upstream MiMo-Code helpers.
      const wireMsgs = serializeTrajectoryMessages([...input.msgs] as never)
      const inheritedMessages: Array<{ role: string; content: string }> = []
      for (let i = 0; i < input.msgs.length; i++) {
        const m = input.msgs[i]
        const wireParts = ((wireMsgs[i] as unknown as { parts?: MessageV2Types.Part[] })?.parts ?? m.parts) as MessageV2Types.Part[]
        const textBits: string[] = []
        if (m.info.role === "user") {
          const uq = userQueryText(wireParts as never).trim()
          if (uq) textBits.push(uq.slice(0, 600))
        } else {
          const af = assistantFinalText(m.info as never, wireParts as never)?.trim()
          if (af) textBits.push(af.slice(0, 600))
          const errTxt = sessionErrorText((m.info as { error?: unknown }).error as never)
          if (errTxt) textBits.push(`[error: ${errTxt.slice(0, 240)}]`)
        }
        for (const p of wireParts) {
          if (p.type === "tool") {
            const out = p.state.status === "completed" ? p.state.output.slice(0, 300) : p.state.status === "error" ? p.state.error.slice(0, 300) : ""
            textBits.push(`[tool:${p.tool}(${JSON.stringify(p.state.input ?? {}).slice(0, 180)}) -> ${out}]`)
          } else if (p.type === "file") {
            textBits.push(`[file:${(p as { url?: string }).url || "attachment"}]`)
          }
        }
        const joined = textBits.join("\n").trim()
        if (joined) inheritedMessages.push({ role: m.info.role, content: joined })
      }
      return {
        system: `agent=${input.agentName}`,
        tools: ["read_file", "edit_file", "write_file", "run_command"],
        inheritedMessages,
        parentPermission: { memoryWrite: true },
      }
    }),
}

// ── ActorRegistry, TaskRegistry, Session & Tool.define ──────────────────────

export namespace ActorRegistry {
  export interface ActiveActor {
    actorID: string
    status: string
    description: string
    agent: string
    sessionID: SessionID
  }

  export interface Interface {
    readonly listActive: () => Effect.Effect<ActiveActor[]>
    readonly renderForAgent: (sessionID: SessionID) => Effect.Effect<string>
    readonly isSystemSpawned: (sessionID: SessionID, actorID: string) => Effect.Effect<boolean>
    readonly servesCheckpoint: (sessionID: SessionID, agentID?: string) => Effect.Effect<boolean>
  }

  export class Service extends Context.Service<Service, Interface>()("@opencode/ActorRegistry") {}

  export const layer: Layer.Layer<Service> = Layer.succeed(
    Service,
    Service.of({
      listActive: () =>
        Effect.sync(() => {
          const activeSid = getActiveSessionId()
          const staleCutoff = Date.now() - 10 * 60_000
          return Database.use((db) => {
            // Sweep zombie `running` actors older than 10 minutes (e.g. SIGKILL'd child)
            db.update(ActorTable)
              .set({ status: "failed", time_updated: Date.now() })
              .where(and(eq(ActorTable.status, "running"), lt(ActorTable.time_updated, staleCutoff)))
              .run()
            const conds = [eq(ActorTable.status, "running"), gte(ActorTable.time_updated, staleCutoff)]
            if (activeSid) {
              conds.push(eq(ActorTable.parent_session_id, SessionID.make(activeSid)))
            }
            return db
              .select()
              .from(ActorTable)
              .where(and(...conds))
              .orderBy(desc(ActorTable.time_created))
              .all()
              .map((r) => ({
                actorID: r.actor_id,
                status: r.status,
                description: sanitizeSingleLineSummary(r.description, 120),
                agent: r.agent,
                sessionID: r.session_id,
              }))
          })
        }),
      renderForAgent: (sessionID) =>
        Effect.sync(() => {
          const rows = Database.use((db) =>
            db
              .select()
              .from(ActorTable)
              .where(eq(ActorTable.parent_session_id, sessionID))
              .orderBy(desc(ActorTable.time_created))
              .limit(10)
              .all(),
          )
          if (rows.length === 0) return ""
          return rows.map((r) => `- ${r.actor_id} (${r.agent}, ${r.status}): ${r.description}`).join("\n")
        }),
      isSystemSpawned: (sessionID, actorID) =>
        Effect.sync(() => {
          if (actorID === "checkpoint-writer" || actorID === "dream" || actorID === "distill") return true
          const row = Database.use((db) =>
            db.select({ title: SessionTable.title }).from(SessionTable).where(eq(SessionTable.id, sessionID)).get(),
          )
          return row?.title === "Auto Dream" || row?.title === "Auto Distill"
        }),
      servesCheckpoint: (_sessionID, agentID) =>
        Effect.sync(() => {
          if (!agentID || agentID === "main" || agentID === "peer") return true
          return false
        }),
    }),
  )

  export const defaultLayer = layer
}

export namespace TaskRegistry {
  export interface TaskRecord {
    id: string
    session_id: SessionID
    parent_task_id: string | null
    status: string
    summary: string
    owner_actor_id: string | null
    time_created: number
    time_updated: number
  }

  export interface Interface {
    readonly list: (input: { session_id: SessionID; include_terminal?: boolean }) => Effect.Effect<TaskRecord[]>
    readonly create: (input: {
      id: string
      session_id: SessionID
      summary: string
      parent_task_id?: string | null
      status?: string
      owner_actor_id?: string | null
    }) => Effect.Effect<TaskRecord>
    readonly updateStatus: (id: string, status: string) => Effect.Effect<void>
  }

  export class Service extends Context.Service<Service, Interface>()("@opencode/TaskRegistry") {}

  export const layer: Layer.Layer<Service> = Layer.succeed(
    Service,
    Service.of({
      list: ({ session_id, include_terminal }) =>
        Effect.sync(() => {
          const rows = Database.use((db) =>
            db
              .select()
              .from(TaskTable)
              .where(eq(TaskTable.session_id, session_id))
              .orderBy(asc(TaskTable.time_created))
              .all(),
          )
          return include_terminal ? rows : rows.filter((r) => r.status !== "done" && r.status !== "abandoned")
        }),
      create: (input) =>
        Effect.sync(() => {
          const now = Date.now()
          const rec: TaskRecord = {
            id: input.id,
            session_id: input.session_id,
            parent_task_id: input.parent_task_id ?? null,
            status: input.status ?? "in_progress",
            summary: input.summary,
            owner_actor_id: input.owner_actor_id ?? null,
            time_created: now,
            time_updated: now,
          }
          Database.use((db) =>
            db
              .insert(TaskTable)
              .values(rec)
              .onConflictDoUpdate({
                target: TaskTable.id,
                set: { status: rec.status, summary: rec.summary, time_updated: now },
              })
              .run(),
          )
          return rec
        }),
      updateStatus: (id, status) =>
        Effect.sync(() => {
          Database.use((db) =>
            db.update(TaskTable).set({ status, time_updated: Date.now() }).where(eq(TaskTable.id, id)).run(),
          )
        }),
    }),
  )

  export const defaultLayer = layer
}

export namespace Session {
  export interface SessionInfo {
    id: SessionID
    projectID: ProjectID
    parentID?: SessionID
    title: string
    directory: string
    contextFrom?: MessageID
    contextWatermark?: MessageID
    time: { created: number; updated: number }
  }

  export interface Interface {
    readonly create: (input: { parentID?: SessionID; title?: string; projectID?: ProjectID; id?: SessionID }) => Effect.Effect<SessionInfo>
    readonly get: (sessionID: SessionID) => Effect.Effect<SessionInfo>
    readonly messages: (input: { sessionID: SessionID; limit?: number; agentID?: string }) => Effect.Effect<MessageV2Types.WithParts[]>
    readonly updateMessage: (info: MessageV2Types.Info) => Effect.Effect<MessageV2Types.Info>
    readonly updatePart: (part: MessageV2Types.Part) => Effect.Effect<MessageV2Types.Part>
  }

  export class Service extends Context.Service<Service, Interface>()("@opencode/Session") {}

  export const layer: Layer.Layer<Service> = Layer.succeed(
    Service,
    Service.of({
      create: (input) =>
        Effect.sync(() => {
          const now = Date.now()
          const id = input.id ?? SessionID.ascending()
          const projectID = input.projectID ?? Instance.project.id
          const rawTitle = input.title ?? ""
          const title = rawTitle === "Auto Dream" || rawTitle === "Auto Distill" ? rawTitle : sanitizeSingleLineSummary(rawTitle, 120)
          const directory = Instance.directory
          Database.use((db) =>
            db
              .insert(SessionTable)
              .values({
                id,
                project_id: projectID,
                parent_id: input.parentID ?? null,
                title,
                directory,
                last_checkpoint_message_id: null,
                time_created: now,
                time_updated: now,
              })
              .onConflictDoUpdate({
                target: SessionTable.id,
                set: { title, time_updated: now },
              })
              .run(),
          )
          return { id, projectID, parentID: input.parentID, title, directory, time: { created: now, updated: now } }
        }),
      get: (sessionID) =>
        Effect.sync(() => {
          const r = Database.use((db) =>
            db.select().from(SessionTable).where(eq(SessionTable.id, sessionID)).get(),
          )
          if (!r) {
            const now = Date.now()
            return {
              id: sessionID,
              projectID: Instance.project.id,
              title: "",
              directory: Instance.directory,
              time: { created: now, updated: now },
            }
          }
          return {
            id: r.id,
            projectID: r.project_id,
            parentID: r.parent_id ?? undefined,
            title: r.title,
            directory: r.directory,
            contextWatermark: r.last_checkpoint_message_id ?? undefined,
            time: { created: r.time_created, updated: r.time_updated },
          }
        }),
      messages: ({ sessionID, limit }) =>
        Effect.sync(() => {
          const msgRows = Database.use((db) =>
            db
              .select()
              .from(MessageTable)
              .where(eq(MessageTable.session_id, sessionID))
              .orderBy(asc(MessageTable.time_created))
              .all(),
          )
          const sliced = limit && msgRows.length > limit ? msgRows.slice(msgRows.length - limit) : msgRows
          return sliced.map((m) => {
            const parts = Database.use((db) =>
              db.select().from(PartTable).where(eq(PartTable.message_id, m.id)).orderBy(asc(PartTable.time_created)).all(),
            )
            return {
              info: { ...(m.data ?? {}), id: m.id, sessionID: m.session_id, time: { created: m.time_created } } as MessageV2Types.Info,
              parts: parts.map((p) => ({ ...(p.data ?? {}), id: p.id, messageID: p.message_id, sessionID: p.session_id })) as MessageV2Types.Part[],
            }
          })
        }),
      updateMessage: (info) =>
        Effect.sync(() => {
          const now = info.time?.created ?? Date.now()
          const id = info.id ?? MessageID.ascending()
          const row = { ...info, id }
          Database.use((db) =>
            db
              .insert(MessageTable)
              .values({
                id,
                session_id: info.sessionID,
                agent_id: info.agentID ?? info.agent ?? "main",
                time_created: now,
                data: row as unknown as Record<string, unknown>,
              })
              .onConflictDoUpdate({
                target: MessageTable.id,
                set: { data: row as unknown as Record<string, unknown> },
              })
              .run(),
          )
          return row
        }),
      updatePart: (part) =>
        Effect.sync(() => {
          const now = Date.now()
          const id = part.id ?? PartID.ascending()
          const row = { ...part, id }
          Database.use((db) =>
            db
              .insert(PartTable)
              .values({
                id,
                message_id: part.messageID,
                session_id: part.sessionID,
                time_created: now,
                data: row as unknown as Record<string, unknown>,
              })
              .onConflictDoUpdate({
                target: PartTable.id,
                set: { data: row as unknown as Record<string, unknown> },
              })
              .run(),
          )
          emitBusEventSync("message.part.updated", { part: row, time: now })
          return row
        }),
    }),
  )

  export const defaultLayer = layer
}

// ── Upstream `Tool.define` adapter used by `tool/memory.ts` & `tool/history.ts` ─

export interface ToolDef<P = any, R = any> {
  readonly id: string
  readonly init: Effect.Effect<
    {
      description: string
      parameters: P
      execute: (args: any, ctx: any) => Effect.Effect<any, any, any>
    },
    any,
    R
  >
}

export function define<P, R>(
  id: string,
  init: Effect.Effect<
    {
      description: string
      parameters: P
      execute: (args: any, ctx: any) => Effect.Effect<any, any, any>
    },
    any,
    R
  >,
): ToolDef<P, R> {
  return { id, init }
}

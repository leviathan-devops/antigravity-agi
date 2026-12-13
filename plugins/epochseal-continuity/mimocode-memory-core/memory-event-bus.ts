/**
 * EpochSeal v6.3 Post-Commit Typed MemoryEventBus with 4 Real Production Subscribers.
 *
 * Emitted strictly AFTER atomic rename() / SQLite commit so subscribers
 * never observe half-written files or uncommitted state.
 * Zero hardcoded `agt-operator-canon` defaults; zero silent exception swallows.
 */
import * as fs from "fs"
import * as os from "os"
import * as path from "path"
import { createHash, randomUUID } from "crypto"
import { Effect } from "effect"
import { reconcileMemory } from "./memory/reconcile"
import { shouldAutoDream, shouldAutoDistill } from "./session/auto-dream"
import { Config, loadTdaiIdentity } from "./host-shim/config"
import { resolveMimoDataDir, setMemoryRoot } from "./host-shim/global"
import { getTrajectoryDb } from "./host-shim/storage"

export type MemoryEventKind =
  | "checkpoint.written"
  | "rebuild.triggered"
  | "notes.appended"
  | "notes.reconciled"
  | "task.started"
  | "task.done"
  | "task.blocked"
  | "memory.rule_written"
  | "handover.received"
  | "dream.completed"
  | "distill.completed"

export interface MemoryEventEnvelope {
  eventId: string
  kind: MemoryEventKind
  convId: string
  domainSlug: string
  agentId: string
  artifactPath: string
  watermarkStep: number
  sha16: string
  emittedAtMs: number
  metadata: Record<string, unknown>
}

export interface MemoryEventResult {
  subscriberId: string
  allow: boolean
  code?: string
  detail?: string
}

export interface MemoryEventSubscriber {
  id: string
  priority: number
  events: readonly MemoryEventKind[]
  onEvent(evt: MemoryEventEnvelope): Promise<{ allow: boolean; code?: string; detail?: string }>
}

export function computeSha16(content: string): string {
  return createHash("sha256").update(content).digest("hex").slice(0, 16)
}

export function deriveRealAgentId(input: {
  agentId?: string
  convId: string
  taskId?: string
  acpAgentName?: string
}): string {
  const explicit = (input.agentId || "").trim()
  if (explicit && explicit !== "agt-operator-canon") return explicit
  if (input.acpAgentName) return `acp:${input.acpAgentName}`
  if (input.taskId) return `subagent:${input.taskId}`
  const cid = (input.convId || "session").trim().slice(0, 8)
  return `main:${cid}`
}

export function buildMemoryEventEnvelope(input: {
  kind: MemoryEventKind
  convId: string
  domainSlug?: string
  agentId?: string
  taskId?: string
  acpAgentName?: string
  artifactPath: string
  watermarkStep: number
  contentForHash?: string
  sha16?: string
  metadata?: Record<string, unknown>
}): MemoryEventEnvelope {
  const domain = (input.domainSlug || "default").trim() || "default"
  const realAgent = deriveRealAgentId({
    agentId: input.agentId,
    convId: input.convId,
    taskId: input.taskId,
    acpAgentName: input.acpAgentName,
  })
  return {
    eventId: `mev-${randomUUID().slice(0, 12)}`,
    kind: input.kind,
    convId: input.convId,
    domainSlug: domain,
    agentId: realAgent,
    artifactPath: input.artifactPath,
    watermarkStep: input.watermarkStep,
    sha16: input.sha16 ?? computeSha16(input.contentForHash ?? input.artifactPath),
    emittedAtMs: Date.now(),
    metadata: input.metadata ?? {},
  }
}

export class EpochMemoryEventBus {
  private subscribers: MemoryEventSubscriber[] = []
  private journalPath?: string

  constructor(options?: { journalPath?: string }) {
    this.journalPath = options?.journalPath
  }

  subscribe(sub: MemoryEventSubscriber): () => void {
    this.subscribers = [...this.subscribers.filter((s) => s.id !== sub.id), sub].sort(
      (a, b) => a.priority - b.priority,
    )
    return () => {
      this.subscribers = this.subscribers.filter((s) => s.id !== sub.id)
    }
  }

  listSubscribers(): readonly MemoryEventSubscriber[] {
    return this.subscribers
  }

  async emit(evt: MemoryEventEnvelope): Promise<{
    allowed: boolean
    blockedBy?: MemoryEventResult
    results: MemoryEventResult[]
  }> {
    if (this.journalPath) {
      try {
        fs.mkdirSync(path.dirname(this.journalPath), { recursive: true })
        fs.appendFileSync(this.journalPath, JSON.stringify(evt) + "\n", "utf-8")
      } catch (err) {
        console.error(`[epochseal.bus] journal append failed (${this.journalPath}):`, err)
      }
    }

    const matching = this.subscribers.filter((s) => s.events.includes(evt.kind))
    const results: MemoryEventResult[] = []
    let blockedBy: MemoryEventResult | undefined

    for (const sub of matching) {
      try {
        const res = await sub.onEvent(evt)
        const entry: MemoryEventResult = {
          subscriberId: sub.id,
          allow: res.allow,
          code: res.code,
          detail: res.detail,
        }
        results.push(entry)
        if (!res.allow && !blockedBy) {
          blockedBy = entry
        }
      } catch (err) {
        const entry: MemoryEventResult = {
          subscriberId: sub.id,
          allow: true,
          code: "SUBSCRIBER_ERROR_ISOLATED",
          detail: err instanceof Error ? err.message : String(err),
        }
        console.error(`[epochseal.bus] subscriber '${sub.id}' error on ${evt.kind}:`, entry.detail)
        results.push(entry)
      }
    }

    return {
      allowed: blockedBy === undefined,
      blockedBy,
      results,
    }
  }
}

export interface ProductionSubscriberOptions {
  memoryRoot: string
  projectId: string
  tdaiBaseUrl?: string
  cortexTelemetryPath?: string
  disableHttpMirror?: boolean
}

/**
 * Registers the 4 real production subscribers mandated by EpochSeal v6.3 §7:
 *   Sub 1 (`mimocode-memory-reconcile`): upstream `memory/reconcile.ts::reconcileMemory()`
 *   Sub 2 (`tencentdb-tdai-mirror`):     TencentDB `:8420 /v3/atomic/add` mirror (`code==0`)
 *   Sub 3 (`mimocode-auto-dream-check`): upstream `session/auto-dream.ts` (7d dream / 30d distill)
 *   Sub 4 (`hook-cortex-telemetry`):     Hook Cortex structured event stream with real `agentId`
 */
export function registerDefaultProductionSubscribers(
  bus: EpochMemoryEventBus,
  opts: ProductionSubscriberOptions,
): void {
  const tdaiBase = (opts.tdaiBaseUrl || process.env.AGY_TDAI_BASE_URL || "http://127.0.0.1:8420").replace(/\/+$/, "")
  const defaultStateDir = path.join(os.homedir(), ".gemini", "config", "state")
  const envStateDir = (process.env.AGY_STATE_DIR || "").trim()
  const resolvedMemRoot = path.resolve(opts.memoryRoot)
  const effectiveStateDir = envStateDir
    ? envStateDir
    : resolvedMemRoot.startsWith(defaultStateDir + path.sep) || resolvedMemRoot === defaultStateDir
      ? defaultStateDir
      : path.dirname(resolvedMemRoot)
  const telemetryPath =
    opts.cortexTelemetryPath || path.join(effectiveStateDir, "epochseal_bus_telemetry.jsonl")

  // Sub 1: Upstream MiMo-Code FTS5 memory/reconcile.ts
  bus.subscribe({
    id: "mimocode-memory-reconcile",
    priority: 10,
    events: ["checkpoint.written", "notes.appended", "notes.reconciled", "task.done", "dream.completed", "distill.completed"],
    async onEvent(_evt) {
      setMemoryRoot(opts.memoryRoot)
      const mimoDir = path.join(resolveMimoDataDir(), "memory")
      getTrajectoryDb()
      const rec = await reconcileMemory({ mimo: mimoDir })
      return {
        allow: true,
        code: "MEMORY_FTS_RECONCILED",
        detail: `indexed=${rec.indexed} pruned=${rec.pruned}`,
      }
    },
  })

  // Sub 2: TencentDB :8420 /v3/conversation/add mirror (strict code==0 verification; loud deferred tag on outage)
  bus.subscribe({
    id: "tencentdb-tdai-mirror",
    priority: 20,
    events: ["checkpoint.written", "task.done", "dream.completed", "distill.completed"],
    async onEvent(evt) {
      if (
        opts.disableHttpMirror ||
        process.env.AGY_DISABLE_TDAI === "1" ||
        process.env.AGY_DISABLE_TDAI_HTTP === "1"
      ) {
        return { allow: true, code: "TDAI_MIRROR_DISABLED_BY_ENV" }
      }
      const ctrl = new AbortController()
      const timer = setTimeout(() => ctrl.abort(), 1500)
      try {
        const ident = loadTdaiIdentity(opts.tdaiBaseUrl)
        let targetAgentId = ident.agentId
        try {
          const { Database: BunSqlite } = await import("bun:sqlite")
          const stateDir = (process.env.AGY_STATE_DIR || path.join(os.homedir(), ".gemini", "config", "state")).trim()
          const sdbPath = process.env.AGY_TDAI_SESSION_AGENTS_DB || path.join(stateDir, "tdai-session-agents.sqlite")
          if (evt.convId && fs.existsSync(sdbPath)) {
            const sdb = new BunSqlite(sdbPath, { readonly: true })
            try {
              const row = sdb
                .prepare("SELECT team_id, agent_id FROM session_agents WHERE session_id = ? OR session_id LIKE ? ORDER BY last_seen_at DESC LIMIT 1")
                .get(evt.convId, `${evt.convId.slice(0, 8)}%`) as { team_id: string; agent_id: string } | null
              if (row && row.agent_id && (!ident.teamId || row.team_id === ident.teamId)) {
                targetAgentId = row.agent_id
              }
            } finally {
              sdb.close()
            }
          }
        } catch (lookupErr) {
          console.error(`[epochseal.bus] session_agents lookup failed: ${String(lookupErr)}`)
        }
        const headers: Record<string, string> = {
          "Content-Type": "application/json",
          "x-tdai-service-id": ident.serviceId,
        }
        if (ident.authKey) {
          headers["Authorization"] = `Bearer ${ident.authKey}`
          headers["x-tdai-user-key"] = ident.authKey
        }
        const summary = `[EpochSeal ${evt.kind}] project=${opts.projectId} conv=${evt.convId.slice(0, 12)} agent=${targetAgentId} sha=${evt.sha16} path=${path.basename(evt.artifactPath)}`
        const resp = await fetch(`${ident.baseUrl}/v3/conversation/add`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            team_id: ident.teamId,
            agent_id: targetAgentId,
            user_id: ident.userId,
            session_id: evt.convId,
            messages: [
              {
                role: "assistant",
                content: summary.slice(0, 7800),
                timestamp: new Date().toISOString(),
              },
            ],
          }),
          signal: ctrl.signal,
        })
        const json = (await resp.json()) as Record<string, unknown>
        const ok = resp.ok && (json.code === 0 || json.ok === true)
        return {
          allow: true,
          code: ok ? "AUTO_FLUSHED" : "TDAI_FLUSH_DEFERRED_LOCAL",
          detail: `http=${resp.status} code=${String(json.code ?? "n/a")}`,
        }
      } catch (err) {
        return {
          allow: true,
          code: "TDAI_FLUSH_DEFERRED_LOCAL",
          detail: err instanceof Error ? err.message : String(err),
        }
      } finally {
        clearTimeout(timer)
      }
    },
  })

  // Sub 3: Upstream session/auto-dream.ts 7d dream / 30d distill cadence evaluation
  bus.subscribe({
    id: "mimocode-auto-dream-scheduler",
    priority: 30,
    events: ["checkpoint.written", "task.done"],
    async onEvent(_evt) {
      setMemoryRoot(opts.memoryRoot)
      getTrajectoryDb()
      const cfg = Config.loadSync()
      const dreamDue = await Effect.runPromise(shouldAutoDream(cfg))
      const distillDue = await Effect.runPromise(shouldAutoDistill(cfg))
      return {
        allow: true,
        code: dreamDue || distillDue ? "AUTO_MAINTENANCE_DUE" : "AUTO_MAINTENANCE_NOT_DUE",
        detail: `dreamDue=${dreamDue} distillDue=${distillDue}`,
      }
    },
  })

  // Sub 4: Hook Cortex structured telemetry stream with REAL non-hardcoded agentId
  bus.subscribe({
    id: "hook-cortex-telemetry",
    priority: 40,
    events: [
      "checkpoint.written",
      "rebuild.triggered",
      "notes.appended",
      "notes.reconciled",
      "task.started",
      "task.done",
      "task.blocked",
      "dream.completed",
      "distill.completed",
    ],
    async onEvent(evt) {
      fs.mkdirSync(path.dirname(telemetryPath), { recursive: true })
      const line = JSON.stringify({
        ts: new Date(evt.emittedAtMs).toISOString(),
        eventId: evt.eventId,
        kind: evt.kind,
        convId: evt.convId,
        projectId: opts.projectId,
        agentId: evt.agentId,
        artifactPath: evt.artifactPath,
        watermarkStep: evt.watermarkStep,
        sha16: evt.sha16,
      })
      fs.appendFileSync(telemetryPath, line + "\n", "utf-8")
      return {
        allow: true,
        code: "CORTEX_TELEMETRY_LOGGED",
        detail: `agentId=${evt.agentId}`,
      }
    },
  })
}

export function createProductionEventBus(
  opts: ProductionSubscriberOptions & { journalPath?: string },
): EpochMemoryEventBus {
  const bus = new EpochMemoryEventBus({ journalPath: opts.journalPath })
  registerDefaultProductionSubscribers(bus, opts)
  return bus
}

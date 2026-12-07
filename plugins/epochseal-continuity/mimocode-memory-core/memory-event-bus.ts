/**
 * EpochSeal v6.0 Post-Commit Typed MemoryEventBus.
 * Emitted strictly AFTER atomic rename() / SQLite commit so subscribers
 * (Hydra warheads, TencentDB TDAI output mirrors, telemetry) never observe
 * half-written files or uncommitted state.
 */
import * as fs from "fs"
import * as path from "path"
import { createHash, randomUUID } from "crypto"

export type MemoryEventKind =
  | "checkpoint.written"
  | "rebuild.triggered"
  | "notes.reconciled"
  | "task.started"
  | "task.done"
  | "task.blocked"
  | "memory.rule_written"
  | "handover.received"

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

export function buildMemoryEventEnvelope(input: {
  kind: MemoryEventKind
  convId: string
  domainSlug?: string
  agentId?: string
  artifactPath: string
  watermarkStep: number
  contentForHash?: string
  sha16?: string
  metadata?: Record<string, unknown>
}): MemoryEventEnvelope {
  return {
    eventId: `mev-${randomUUID().slice(0, 12)}`,
    kind: input.kind,
    convId: input.convId,
    domainSlug: input.domainSlug ?? "agt-operator-canon",
    agentId: input.agentId ?? "agt-operator-canon",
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
      } catch {
        // Non-fatal journal append error; never crashes memory commit path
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

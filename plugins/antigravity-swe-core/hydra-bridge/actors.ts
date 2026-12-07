/**
 * EpochSeal v6.0 — Selective Hydra v4.0 AgentActor Lifecycle FSM & Registry.
 * Ported cleanly from hydra-v4.0/src/actors/{agent-machine,agent-actor,actor-registry}.ts
 * without external runtime bloat. States: spawned -> running <-> degraded|stuck -> finished|killed.
 */

export type AgentActorState =
  | "spawned"
  | "running"
  | "waiting"
  | "stuck"
  | "degraded"
  | "finished"
  | "killed"

export interface AgentActorContext {
  agentId: string
  domainSlug: string
  health: number // 0..1
  lastActivity: number // epoch ms
  stuckCount: number
  currentTask: string | null
  processedMessages: string[] // bounded 100
}

export type AgentActorEvent =
  | { type: "START" }
  | { type: "TASK_ASSIGNED"; taskUuid: string }
  | { type: "MESSAGE_RECEIVED"; uuid: string; classification: string }
  | { type: "TOOL_ACTIVITY"; tool: string; timestamp: number }
  | { type: "HEALTH_CHECK"; health: number; stuck: boolean }
  | { type: "WAIT" }
  | { type: "FINISH_SIGNAL" }
  | { type: "RESPAWN" }
  | { type: "KILL" }

export interface AgentActorSnapshot {
  state: AgentActorState
  context: AgentActorContext
  updatedAtMs: number
}

export type ActorTransitionListener = (
  prev: AgentActorSnapshot,
  next: AgentActorSnapshot,
  event: AgentActorEvent,
) => void

export class AgentActor {
  private _state: AgentActorState = "spawned"
  private _ctx: AgentActorContext
  private _updatedAtMs: number
  private _listeners: ActorTransitionListener[] = []

  constructor(input: { agentId: string; domainSlug?: string; initialHealth?: number }) {
    this._updatedAtMs = Date.now()
    this._ctx = {
      agentId: input.agentId,
      domainSlug: input.domainSlug ?? "agt-operator-canon",
      health: Math.max(0, Math.min(1, input.initialHealth ?? 1.0)),
      lastActivity: this._updatedAtMs,
      stuckCount: 0,
      currentTask: null,
      processedMessages: [],
    }
  }

  get id(): string {
    return this._ctx.agentId
  }

  get state(): AgentActorState {
    return this._state
  }

  snapshot(): AgentActorSnapshot {
    return {
      state: this._state,
      context: {
        ...this._ctx,
        processedMessages: [...this._ctx.processedMessages],
      },
      updatedAtMs: this._updatedAtMs,
    }
  }

  subscribe(listener: ActorTransitionListener): () => void {
    this._listeners.push(listener)
    return () => {
      this._listeners = this._listeners.filter((l) => l !== listener)
    }
  }

  send(event: AgentActorEvent): AgentActorSnapshot {
    const prev = this.snapshot()
    if (this._state === "finished" || this._state === "killed") {
      return prev
    }

    switch (this._state) {
      case "spawned":
        if (event.type === "START") this._state = "running"
        else if (event.type === "KILL") this._state = "killed"
        break

      case "running":
        if (event.type === "TOOL_ACTIVITY") {
          this._ctx.lastActivity = event.timestamp
          this._ctx.health = Math.min(1, Number((this._ctx.health + 0.1).toFixed(3)))
        } else if (event.type === "TASK_ASSIGNED") {
          this._ctx.currentTask = event.taskUuid
        } else if (event.type === "MESSAGE_RECEIVED") {
          if (!this._ctx.processedMessages.includes(event.uuid)) {
            this._ctx.processedMessages = [...this._ctx.processedMessages.slice(-99), event.uuid]
          }
        } else if (event.type === "HEALTH_CHECK") {
          this._ctx.health = Math.max(0, Math.min(1, event.health))
          if (event.stuck) {
            this._state = "stuck"
            this._ctx.stuckCount += 1
          } else if (event.health < 0.4) {
            this._state = "degraded"
          }
        } else if (event.type === "WAIT") {
          this._state = "waiting"
        } else if (event.type === "FINISH_SIGNAL") {
          this._state = "finished"
        } else if (event.type === "KILL") {
          this._state = "killed"
        }
        break

      case "waiting":
        if (event.type === "TASK_ASSIGNED") {
          this._ctx.currentTask = event.taskUuid
          this._state = "running"
        } else if (event.type === "FINISH_SIGNAL") {
          this._state = "finished"
        } else if (event.type === "KILL") {
          this._state = "killed"
        }
        break

      case "stuck":
        if (event.type === "RESPAWN") {
          this._state = "spawned"
        } else if (event.type === "KILL") {
          this._state = "killed"
        } else if (event.type === "TOOL_ACTIVITY") {
          this._ctx.lastActivity = event.timestamp
          this._ctx.health = Math.max(0.5, this._ctx.health)
          this._state = "running"
        }
        break

      case "degraded":
        if (event.type === "HEALTH_CHECK") {
          this._ctx.health = Math.max(0, Math.min(1, event.health))
          if (event.stuck) {
            this._state = "stuck"
            this._ctx.stuckCount += 1
          } else if (event.health >= 0.4) {
            this._state = "running"
          }
        } else if (event.type === "RESPAWN") {
          this._state = "spawned"
        } else if (event.type === "KILL") {
          this._state = "killed"
        }
        break
    }

    this._updatedAtMs = Date.now()
    const next = this.snapshot()
    for (const listener of this._listeners) {
      try {
        listener(prev, next, event)
      } catch {
        // isolate subscriber errors
      }
    }
    return next
  }
}

export class ActorRegistry {
  private readonly actors = new Map<string, AgentActor>()

  register(agentId: string, domainSlug?: string): AgentActor {
    const existing = this.actors.get(agentId)
    if (existing) return existing
    const actor = new AgentActor({ agentId, domainSlug })
    this.actors.set(agentId, actor)
    return actor
  }

  get(agentId: string): AgentActor | undefined {
    return this.actors.get(agentId)
  }

  listSnapshots(): AgentActorSnapshot[] {
    return [...this.actors.values()].map((a) => a.snapshot())
  }

  remove(agentId: string): boolean {
    return this.actors.delete(agentId)
  }
}

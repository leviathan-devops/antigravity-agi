/**
 * EpochSeal v6.0 — Selective Hydra v4.0 Supervisor & WAL Checkpoint.
 * Ported from hydra-v4.0/src/supervision/{supervisor,supervisor-service,wal-checkpoint}.ts.
 * Enforces Erlang-style one_for_one | one_for_all | rest_for_one restart strategies with
 * sliding 60-second intensity budget (MAX_RESTARTS = 10 -> HYDRA_SUPERVISOR_ESCALATED)
 * and append-only supervisor-wal.jsonl durability.
 */
import * as fs from "fs"
import * as path from "path"

export type RestartStrategy = "one_for_one" | "one_for_all" | "rest_for_one"
export type SupervisorState = "monitoring" | "restarting" | "escalating"

export const MAX_RESTARTS = 10
export const WINDOW_MS = 60_000

export interface SupervisorWalRecord {
  ts: number
  event: "REGISTER_CHILD" | "CHILD_FAILED" | "CHILD_RESTARTED" | "RESET_WINDOW" | "ESCALATED"
  childId?: string
  strategy?: RestartStrategy
  restartedTargets?: string[]
  restartCount: number
  state: SupervisorState
  detail?: string
}

export interface FailureHandlingResult {
  state: SupervisorState
  escalated: boolean
  code: "HYDRA_SUPERVISOR_RESTARTING" | "HYDRA_SUPERVISOR_ESCALATED"
  targetsToRestart: string[]
  restartCount: number
}

export class HydraSupervisor {
  private children: string[] = []
  private strategies: Record<string, RestartStrategy> = {}
  private restartCount = 0
  private windowStart = Date.now()
  private state: SupervisorState = "monitoring"
  private readonly walPath: string
  private readonly maxRestarts: number
  private readonly windowMs: number

  constructor(options: { walDir: string; maxRestarts?: number; windowMs?: number }) {
    fs.mkdirSync(options.walDir, { recursive: true })
    this.walPath = path.join(options.walDir, "supervisor-wal.jsonl")
    this.maxRestarts = options.maxRestarts ?? MAX_RESTARTS
    this.windowMs = options.windowMs ?? WINDOW_MS
    this.recoverFromWal()
  }

  get currentState(): SupervisorState {
    return this.state
  }

  get currentRestartCount(): number {
    return this.restartCount
  }

  get walFile(): string {
    return this.walPath
  }

  private appendWal(rec: SupervisorWalRecord): void {
    fs.appendFileSync(this.walPath, JSON.stringify(rec) + "\n", "utf-8")
  }

  private recoverFromWal(): void {
    if (!fs.existsSync(this.walPath)) return
    const lines = fs.readFileSync(this.walPath, "utf-8").split("\n").filter(Boolean)
    for (const line of lines) {
      try {
        const rec = JSON.parse(line) as SupervisorWalRecord
        if (rec.event === "REGISTER_CHILD" && rec.childId && rec.strategy) {
          if (!this.children.includes(rec.childId)) this.children.push(rec.childId)
          this.strategies[rec.childId] = rec.strategy
        } else if (rec.event === "RESET_WINDOW") {
          this.restartCount = 0
          this.windowStart = rec.ts
          if (this.state !== "escalating") this.state = "monitoring"
        } else if (rec.event === "CHILD_RESTARTED" || rec.event === "CHILD_FAILED" || rec.event === "ESCALATED") {
          this.restartCount = rec.restartCount
          this.state = rec.state
        }
      } catch {
        // skip corrupted trailing WAL line cleanly
      }
    }
  }

  registerChild(childId: string, strategy: RestartStrategy = "one_for_one"): void {
    if (!this.children.includes(childId)) {
      this.children.push(childId)
    }
    this.strategies[childId] = strategy
    this.appendWal({
      ts: Date.now(),
      event: "REGISTER_CHILD",
      childId,
      strategy,
      restartCount: this.restartCount,
      state: this.state,
    })
  }

  resetWindow(nowMs = Date.now()): void {
    if (this.state === "escalating") return
    this.restartCount = 0
    this.windowStart = nowMs
    this.state = "monitoring"
    this.appendWal({
      ts: nowMs,
      event: "RESET_WINDOW",
      restartCount: 0,
      state: this.state,
    })
  }

  private resolveRestartTargets(failedChildId: string): string[] {
    const strategy = this.strategies[failedChildId] ?? "one_for_one"
    const idx = this.children.indexOf(failedChildId)
    if (strategy === "one_for_all") return [...this.children]
    if (strategy === "rest_for_one" && idx >= 0) return this.children.slice(idx)
    return [failedChildId]
  }

  handleChildFailed(childId: string, error?: string, nowMs = Date.now()): FailureHandlingResult {
    if (this.state !== "escalating" && nowMs - this.windowStart >= this.windowMs) {
      this.resetWindow(nowMs)
    }

    if (this.state === "escalating" || this.restartCount >= this.maxRestarts) {
      this.state = "escalating"
      this.appendWal({
        ts: nowMs,
        event: "ESCALATED",
        childId,
        restartCount: this.restartCount,
        state: "escalating",
        detail: error ?? "restart_intensity_budget_exhausted",
      })
      return {
        state: "escalating",
        escalated: true,
        code: "HYDRA_SUPERVISOR_ESCALATED",
        targetsToRestart: [],
        restartCount: this.restartCount,
      }
    }

    const targets = this.resolveRestartTargets(childId)
    this.state = "restarting"
    this.appendWal({
      ts: nowMs,
      event: "CHILD_FAILED",
      childId,
      restartedTargets: targets,
      restartCount: this.restartCount,
      state: "restarting",
      detail: error,
    })
    return {
      state: "restarting",
      escalated: false,
      code: "HYDRA_SUPERVISOR_RESTARTING",
      targetsToRestart: targets,
      restartCount: this.restartCount,
    }
  }

  recordChildRestarted(childId: string, nowMs = Date.now()): void {
    if (this.state === "escalating") return
    this.restartCount += 1
    this.state = "monitoring"
    this.appendWal({
      ts: nowMs,
      event: "CHILD_RESTARTED",
      childId,
      restartCount: this.restartCount,
      state: "monitoring",
    })
  }
}

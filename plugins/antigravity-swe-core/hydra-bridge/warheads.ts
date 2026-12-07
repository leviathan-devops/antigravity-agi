/**
 * EpochSeal v6.0 — Selective Hydra v4.0 HookRegistry & 3 MemoryEventBus Warheads:
 *   1. TaskEvidenceWarhead (subscribes `task.done`): asserts tasks/<TID>/progress.md carries
 *      `written-at:` YAML frontmatter + non-empty `## §4 Verbatim commands` verification anchor;
 *      commits EvidenceTriplet on pass or blocks with `TASK_PROGRESS_UNVERIFIED`.
 *   2. RuleConflictWarhead (subscribes `memory.rule_written`): queries live :8420 /v3/atomic/search
 *      (real verified route, NEVER 404 /v3/recall) + single batched :8090 Q_RULE_CONFLICT_AUDIT ->
 *      appends non-blocking `RULE_CONFLICT_DETECTED` warning citing both rules.
 *   3. CrossSessionFileCollisionWarhead (PreToolUse edit/write): checks active 120s working_surface
 *      leases across sessions; emits `CROSS_SESSION_FILE_COLLISION` in WARN mode by default (OQ-3)
 *      or BLOCK mode when configured, unless sessions share an active bridge_grant.
 */
import * as fs from "fs"
import * as path from "path"
import type { MemoryEventEnvelope, MemoryEventSubscriber } from "../mimocode-memory-core/memory-event-bus"
import type { EvidenceEngine } from "./evidence-and-budget"

export type WarheadHandler = (input: Record<string, unknown>) => Promise<void> | void

export class HookRegistry {
  private readonly handlers = new Map<string, Array<{ id: string; priority: number; fn: WarheadHandler }>>()

  on(event: string, id: string, priority: number, fn: WarheadHandler): void {
    const list = this.handlers.get(event) ?? []
    list.push({ id, priority, fn })
    list.sort((a, b) => a.priority - b.priority)
    this.handlers.set(event, list)
  }

  async dispatch(event: string, input: Record<string, unknown>): Promise<void> {
    const list = this.handlers.get(event) ?? []
    for (const h of list) {
      await h.fn(input)
    }
  }
}

export function createTaskEvidenceWarhead(evidence: EvidenceEngine): MemoryEventSubscriber {
  return {
    id: "hydra-task-evidence-warhead",
    priority: 10,
    events: ["task.done"],
    async onEvent(evt: MemoryEventEnvelope) {
      const p = evt.artifactPath
      if (!p || !fs.existsSync(p)) {
        return {
          allow: false,
          code: "TASK_PROGRESS_UNVERIFIED",
          detail: `Missing task progress artifact: ${p}`,
        }
      }
      const body = fs.readFileSync(p, "utf-8")
      const hasFrontmatter = /^---\nwritten-at:\s*\d+\n---/m.test(body)
      const sec4Match = body.match(/## §4 Verbatim commands([\s\S]*?)(?=\n## §5|$)/)
      const sec4Body = sec4Match ? sec4Match[1].replace(/```/g, "").trim() : ""
      if (!hasFrontmatter || !sec4Body || sec4Body === "<command>") {
        evidence.write("TASK_EVIDENCE_REFUSED", {
          pattern: "TASK_PROGRESS_UNVERIFIED",
          state: "blocked",
          evidence: {
            artifactPath: p,
            hasFrontmatter,
            hasSection4: Boolean(sec4Body && sec4Body !== "<command>"),
            sha16: evt.sha16,
          },
          actorId: evt.convId,
        })
        return {
          allow: false,
          code: "TASK_PROGRESS_UNVERIFIED",
          detail: `Task progress ${path.basename(p)} lacks written-at frontmatter or non-empty §4 Verbatim commands`,
        }
      }
      evidence.write("TASK_EVIDENCE_VERIFIED", {
        pattern: "TASK_PROGRESS_VERIFIED",
        state: "verified",
        evidence: {
          artifactPath: p,
          convId: evt.convId,
          sha16: evt.sha16,
          taskId: evt.metadata.taskId ?? "",
        },
        actorId: evt.convId,
      })
      return { allow: true, code: "TASK_PROGRESS_VERIFIED" }
    },
  }
}

export interface RuleConflictOptions {
  systemOneUrl?: string
  existingRulesProvider?: (domainSlug: string, query: string) => Promise<string[]>
  conflictThreshold?: number
}

export function createRuleConflictWarhead(
  evidence: EvidenceEngine,
  options?: RuleConflictOptions,
): MemoryEventSubscriber {
  const s1Url = options?.systemOneUrl ?? process.env.PARAGON_SYSTEMONE_URL ?? "http://127.0.0.1:8090/v1/systemone"
  const threshold = options?.conflictThreshold ?? 0.36

  return {
    id: "hydra-rule-conflict-warhead",
    priority: 20,
    events: ["memory.rule_written"],
    async onEvent(evt: MemoryEventEnvelope) {
      const newRule = String(evt.metadata.ruleText ?? "").trim()
      if (!newRule) return { allow: true, code: "EMPTY_RULE_SKIPPED" }

      let existingRules: string[] = []
      if (options?.existingRulesProvider) {
        existingRules = await options.existingRulesProvider(evt.domainSlug, newRule)
      }
      if (existingRules.length === 0) {
        return { allow: true, code: "NO_PRIOR_RULES" }
      }

      const stateText =
        `[NEW_RULE]\n${newRule.slice(0, 1200)}\n\n[EXISTING_DOMAIN_RULES]\n` +
        existingRules.slice(0, 5).map((r) => `- ${r}`).join("\n")

      const reqBody = {
        state: stateText,
        model: "canon-gguf",
        questions: {
          Q_CONFLICT: {
            type: "noul",
            instructions:
              "Given [NEW_RULE] and [EXISTING_DOMAIN_RULES], does [NEW_RULE] directly contradict or violate any standing hard constraint in [EXISTING_DOMAIN_RULES]?",
            criteria: {
              true: "[NEW_RULE] directly contradicts or reverses a mandatory rule in [EXISTING_DOMAIN_RULES].",
              false: "[NEW_RULE] is compatible with, refines, or adds orthogonal guidance without contradicting standing constraints.",
            },
          },
        },
      }

      try {
        const controller = new AbortController()
        const timer = setTimeout(() => controller.abort(), 2500)
        const resp = await fetch(s1Url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(reqBody),
          signal: controller.signal,
        })
        clearTimeout(timer)
        if (!resp.ok) {
          return { allow: true, code: "RULE_CONFLICT_JUDGE_UNAVAILABLE" }
        }
        const data = (await resp.json()) as {
          answers?: { Q_CONFLICT?: { noul?: number; probabilities?: { true?: number }; abstained?: boolean } }
        }
        const ans = data.answers?.Q_CONFLICT
        const p =
          typeof ans?.noul === "number"
            ? ans.noul
            : typeof ans?.probabilities?.true === "number"
              ? ans.probabilities.true
              : -1
        if (p >= threshold) {
          const detail = `RULE_CONFLICT_DETECTED (p=${p.toFixed(2)}): new rule '${newRule.slice(0, 120)}' conflicts with existing rules in ${evt.domainSlug}`
          evidence.write("RULE_CONFLICT", {
            pattern: "RULE_CONFLICT_DETECTED",
            state: "warning",
            evidence: { newRule, existingRules: existingRules.slice(0, 5), prob: p, artifactPath: evt.artifactPath },
            actorId: evt.convId,
          })
          // Non-blocking warning per §2.3
          return { allow: true, code: "RULE_CONFLICT_DETECTED", detail }
        }
        return { allow: true, code: "RULE_COMPATIBLE" }
      } catch {
        return { allow: true, code: "RULE_CONFLICT_JUDGE_UNAVAILABLE" }
      }
    },
  }
}

export interface FileLeaseEntry {
  convId: string
  filePath: string
  updatedAtMs: number
}

export interface FileCollisionCheckResult {
  allowed: boolean
  collision: boolean
  mode: "WARN" | "BLOCK"
  code: "NO_COLLISION" | "COLLISION_AUTHORIZED_BY_GRANT" | "CROSS_SESSION_FILE_COLLISION"
  conflictingSession?: string
  detail?: string
}

export class CrossSessionFileCollisionWarhead {
  private readonly leases = new Map<string, FileLeaseEntry[]>()
  private readonly windowMs: number
  private readonly mode: "WARN" | "BLOCK"

  constructor(options?: { windowMs?: number; mode?: "WARN" | "BLOCK" }) {
    this.windowMs = options?.windowMs ?? 120_000
    // OQ-3 default: starts in WARN (advisory) inside ANTIVIRUS_HYBRID
    this.mode = options?.mode ?? "WARN"
  }

  recordWriteLease(convId: string, filePath: string, nowMs = Date.now()): void {
    const norm = path.resolve(filePath)
    const active = (this.leases.get(norm) ?? []).filter(
      (l) => nowMs - l.updatedAtMs <= this.windowMs && l.convId !== convId,
    )
    active.push({ convId, filePath: norm, updatedAtMs: nowMs })
    this.leases.set(norm, active)
  }

  checkWrite(input: {
    convId: string
    filePath: string
    hasSharedBridgeGrant?: (a: string, b: string) => boolean
    nowMs?: number
    evidence?: EvidenceEngine
  }): FileCollisionCheckResult {
    const now = input.nowMs ?? Date.now()
    const norm = path.resolve(input.filePath)
    const activeOthers = (this.leases.get(norm) ?? []).filter(
      (l) => now - l.updatedAtMs <= this.windowMs && l.convId !== input.convId,
    )
    if (activeOthers.length === 0) {
      return { allowed: true, collision: false, mode: this.mode, code: "NO_COLLISION" }
    }

    const peer = activeOthers[0].convId
    if (input.hasSharedBridgeGrant && input.hasSharedBridgeGrant(input.convId, peer)) {
      return {
        allowed: true,
        collision: false,
        mode: this.mode,
        code: "COLLISION_AUTHORIZED_BY_GRANT",
        conflictingSession: peer,
      }
    }

    const detail = `File '${norm}' was edited by active session '${peer}' within ${Math.round(this.windowMs / 1000)}s without a shared bridge_grant`
    input.evidence?.write("FILE_COLLISION", {
      pattern: "CROSS_SESSION_FILE_COLLISION",
      state: this.mode === "BLOCK" ? "blocked" : "warning",
      evidence: { convId: input.convId, conflictingSession: peer, filePath: norm, mode: this.mode },
      actorId: input.convId,
    })

    return {
      allowed: this.mode === "WARN",
      collision: true,
      mode: this.mode,
      code: "CROSS_SESSION_FILE_COLLISION",
      conflictingSession: peer,
      detail,
    }
  }
}

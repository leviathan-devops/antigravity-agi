/**
 * MK-1 — compileCard: the one-call typed compiler boundary.
 * decode → validate → unbracketed → handles → CompiledProgram VALUE.
 * NOTHING RUNS. runProgram consumes the program.
 */
import { Effect, Clock, Context } from "effect"
import { decodeDoc, validateDoc, type WorkflowDoc } from "./schema"
import { getRegisteredImplSync } from "./registry"
import {
  JeslUnknownNode,
  JeslUnbracketedGeneration,
  type JeslError
} from "./errors"
import type { NodeHandle, RunBudget, RunContext } from "./executor"

const GENERATION_KINDS = new Set(["prompt", "shadow-agent", "subagent-dispatch", "generation"])

export interface CompiledProgram {
  readonly doc: WorkflowDoc
  readonly handles: Record<string, NodeHandle>
  readonly capsRequirements: Record<string, ReadonlyArray<string>>
  readonly r: ReadonlySet<string>
  readonly budget: RunBudget
  readonly runId: string
  readonly vars: Readonly<Record<string, unknown>>
}

export interface CompileOpts {
  readonly vars?: Readonly<Record<string, unknown>>
  readonly runId?: string
  readonly deadlineMs?: number
  readonly maxNodesFiring?: number
}

function isKnownKind(kind: string): boolean {
  return getRegisteredImplSync(kind) !== undefined
}

function checkUnbracketed(doc: WorkflowDoc): JeslError | null {
  if (doc.meta.tier !== 2) return null
  for (const n of doc.nodes) {
    const isGen = GENERATION_KINDS.has(n.type) || n.class === "generation"
    if (isGen) {
      const hasBracket = n.bracket != null && typeof n.bracket.contract === "string"
      if (!hasBracket) {
        return new JeslUnbracketedGeneration({
          code: "[JESL UNBRACKETED-GENERATION]",
          node: n.id,
          field: "bracket",
          expected: "{contract, repair≤2, confidenceFloor}",
          actual: "absent",
          remedy: "declare bracket.contract (output schema) — generation is never unbracketed"
        })
      }
    }
  }
  return null
}

function buildHandles(doc: WorkflowDoc): {
  handles: Record<string, NodeHandle>
  capsRequirements: Record<string, ReadonlyArray<string>>
  r: Set<string>
} {
  const handles: Record<string, NodeHandle> = {}
  const capsRequirements: Record<string, ReadonlyArray<string>> = {}
  const r = new Set<string>()
  for (const n of doc.nodes) {
    const impl = getRegisteredImplSync(n.type)
    if (!impl) {
      throw new JeslUnknownNode({
        code: "[JESL UNKNOWN-NODE]",
        node: n.id,
        field: "type",
        expected: "registry kind",
        actual: n.type,
        remedy: "append-only registry — fix the typo or register the kind"
      })
    }
    handles[n.id] = impl as unknown as NodeHandle
    const caps = (impl.requiredCaps ?? []) as string[]
    capsRequirements[n.id] = caps
    for (const c of caps) r.add(c)
  }
  return { handles, capsRequirements, r }
}

export const compileCard = (
  raw: unknown,
  opts: CompileOpts = {}
): Effect.Effect<CompiledProgram, JeslError> =>
  Effect.gen(function* () {
    const doc = yield* decodeDoc(raw)
    yield* validateDoc(doc, isKnownKind)
    const unb = checkUnbracketed(doc)
    if (unb) return yield* Effect.fail(unb)
    const { handles, capsRequirements, r } = buildHandles(doc)
    const now = yield* Clock.currentTimeMillis
    const runId = opts.runId ?? `compile-${now}`
    const vars: Record<string, unknown> = {
      ...(doc.vars ?? {}),
      ...(opts.vars ?? {})
    }
    return {
      doc,
      handles,
      capsRequirements,
      r,
      budget: {
        startedAt: now,
        deadlineMs: opts.deadlineMs ?? 600_000,
        maxNodesFiring: opts.maxNodesFiring ?? 15
      },
      runId,
      vars
    } satisfies CompiledProgram
  })

/** Lift a CompiledProgram into a RunContext. Still does not execute. */
export const toRunContext = (
  program: CompiledProgram,
  boundCaps: ReadonlySet<string>
): RunContext => ({
  runId: program.runId,
  doc: program.doc,
  caps: Context.empty() as any,
  clock: Clock as any,
  budget: program.budget,
  vars: program.vars,
  nodeHandles: program.handles,
  boundCaps,
  capsRequirements: program.capsRequirements
})

// Generated Effect program for kernels/autoresearch.
// This is a translation of the card, not a second runtime.
import { Effect } from "effect"
import { compileCard, toRunContext } from "../../core/compiler"
import { runProgram } from "../../core/executor"
import "../../nodes/index"
import workflow from "./workflow.json" with { type: "json" }

// batch 0: seed
// batch 1: desk-context, desk-evidence, desk-architecture
// batch 2: synthesis
// batch 3: verify
// batch 4: prove
// batch 5: sink

export const KERNEL_NAME = "autoresearch" as const
export const KERNEL_CAPS = ["Shell","Fs","Llm"] as const

export const program = (vars: Record<string, string> = {}) =>
  Effect.gen(function* () {
    const compiled = yield* compileCard(workflow, { vars })
    const ctx = toRunContext(compiled, new Set(["Shell","Fs","Llm"]))
    return yield* runProgram(compiled.doc, ctx)
  })

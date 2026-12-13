// Generated Llm driver "research-live" for autoresearch.
// MOCK callModel — birth tests never spend an API. Bind ResearchLive in the host.
import { Effect, Layer } from "effect"
import { Llm } from "../../core/caps"

const GOLDEN = "{\"answer\":\"FINDING: grammar contract is machine-checkable\",\"xrefs\":[\"jesl:bracket\",\"effect:fiber\"],\"open\":[]}"
const FILL = "{\"answer\":\"[FILL]\",\"xrefs\":[\"a:b\"],\"open\":[]}"

export const makeMockLlm = (mode: "golden" | "fill" = "golden") =>
  Layer.succeed(Llm, {
    callModel: (_req) => Effect.succeed({
      text: mode === "fill" ? FILL : GOLDEN,
      output: mode === "fill" ? FILL : GOLDEN,
      confidence: 0.93,
      model: "mock-research"
    })
  })

export const MockLlmLive = makeMockLlm("golden")
export const MockLlmFill = makeMockLlm("fill")

export const KERNEL_CAPS = ["Shell","Fs","Llm"] as const
export const DRIVER_NAME = "research-live" as const
export const hasLlm = true as const

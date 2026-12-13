import { describe, it, expect } from "@effect/vitest"
import {
  spec,
  gate,
  pipeline,
  prompt,
  sink,
  trace,
  diagnose,
  compileToIr,
  emitEffectSource,
  netlist,
  KINDS,
  ALL_KINDS
} from "../sdk"

describe("sdk", () => {
  it("KINDS list matches core/registry.ts ALL_KINDS", () => {
    expect(KINDS).toBe(ALL_KINDS)
    expect(KINDS.map((k) => k.kind)).toEqual(ALL_KINDS.map((k) => k.kind))
  })

  it("diagnose unknown kind → UNKNOWN-NODE or BLUEPRINT_NODE_KIND_UNKNOWN", () => {
    const text = JSON.stringify({
      $schema: "trident-workflow-v1",
      meta: { name: "unk", tier: 1 },
      nodes: [{ id: "n1", type: "totally-unknown-kind-xyz" }],
      edges: []
    })
    const diags = diagnose(text)
    const hit = diags.find((d) =>
      String(d.code).includes("UNKNOWN-NODE") ||
      String(d.code).includes("BLUEPRINT_NODE_KIND_UNKNOWN") ||
      String(d.message).includes("UNKNOWN-NODE")
    )
    expect(hit).toBeDefined()
    expect(hit?.severity).toBe("Error")
  })

  it("diagnose unbracketed tier2 prompt → UNBRACKETED-GENERATION or BRACKET_MISSING", () => {
    const text = JSON.stringify({
      $schema: "trident-workflow-v1",
      meta: { name: "ub", tier: 2 },
      nodes: [{ id: "p", type: "prompt" }],
      edges: []
    })
    const diags = diagnose(text)
    const hit = diags.find((d) =>
      String(d.code).includes("UNBRACKETED-GENERATION") ||
      String(d.code).includes("BRACKET_MISSING")
    )
    expect(hit).toBeDefined()
    expect(hit?.severity).toBe("Error")
    expect(hit?.node).toBe("p")
  })

  it("compileToIr on a tiny 2-node gate→sink card produces Schedule + Invoke ops", () => {
    const doc = {
      $schema: "trident-workflow-v1" as const,
      meta: { name: "tiny", tier: 1 as const },
      nodes: [
        { id: "g", type: "gate" },
        { id: "s", type: "journal-sink" }
      ],
      edges: [{ from: "g", to: "s", via: "gate" }]
    }
    const ir = compileToIr(doc)
    expect(ir.some((op) => op.op === "Schedule")).toBe(true)
    expect(ir.some((op) => op.op === "Invoke")).toBe(true)
    const src = emitEffectSource(doc)
    expect(src).toContain("compileCard")
    expect(src).toContain("runProgram")
  })

  it("spec builder round-trip: toWorkflow has $schema trident-workflow-v1", () => {
    const research = spec("autoresearch")
      .kind("tier2-llm").tier(2).caps("Shell", "Fs", "Llm").driver("research-live")
      .describe("Parallel desks to synthesis to verify")
      .nodes(
        gate("seed").assert("question", "matches", ".+"),
        pipeline("desk-context"),
        prompt("synthesis").llm().bracket({ contract: "json", repair: { target: "json", max: 2 }, confidenceFloor: 0.85 }),
        sink("sink")
      )
      .traces(trace("seed", "desk-context", "seed"))
      .var("question", "")
      .golden({ question: "What is the FINDING grammar contract?" })
      .negative("empty-question", { question: "" }, { expect: "FAIL", at: "seed" })
      .skill({ trigger: "/research <q>", inputs: "question", outputs: "FINDING JSON", when: "bounded research" })

    const wf = research.toWorkflow()
    expect(wf.$schema).toBe("trident-workflow-v1")
    expect(wf.meta.name).toBe("autoresearch")
    expect(wf.meta.tier).toBe(2)
    expect(wf.nodes.length).toBe(4)
    expect(wf.nodes[0]?.type).toBe("gate")
    expect(wf.nodes[2]?.type).toBe("prompt")
    expect(wf.nodes[2]?.bracket?.contract).toBe("json")

    const kspec = research.toSpec()
    expect(kspec.expectedCount).toBe(1)
    expect(kspec.kernels[0]?.name).toBe("autoresearch")
    expect(kspec.kernels[0]?.kind).toBe("tier2-llm")

    const diags = diagnose(JSON.stringify(wf))
    const errors = diags.filter((d) => d.severity === "Error")
    expect(errors).toEqual([])

    compileToIr(wf)
    emitEffectSource(wf)
    const nl = netlist(wf)
    expect(nl.ground).toBe("journal:genesis")
  })

  it("netlist has ground journal:genesis", () => {
    const wf = {
      $schema: "trident-workflow-v1" as const,
      meta: { name: "n", tier: 1 as const },
      nodes: [{ id: "g", type: "gate" }, { id: "s", type: "journal-sink" }],
      edges: [{ from: "g", to: "s", via: "gate" }]
    }
    const nl = netlist(wf)
    expect(nl.ground).toBe("journal:genesis")
    expect(nl.components.find((c) => c.kind === "gate")?.footprint).toBe("GATE-SOT23")
    expect(nl.components.find((c) => c.kind === "journal-sink")?.footprint).toBe("PAD-GND")
  })
})

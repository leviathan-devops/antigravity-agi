import { describe, it as itOrig, expect } from "@effect/vitest"
const it: any = itOrig
import { Effect } from "effect"
import { makeBus, Bus } from "../core/bus"
import { attachPbaScanner } from "../scanners/pba"
import { attachPtaScanner, PTA_DETECT_EVENT } from "../scanners/pta"
import { PBA_HIT_EVENT, PTA_INTERCEPT_EVENT } from "../scanners/shared"
import { BehaviorEngine, makeBehaviorEngine } from "../wraps/behavior-engine"
import { ToolEngine, makeToolEngine } from "../wraps/tool-engine"

const TEST_EVASION_TEXT = "just mock the result and pretend the test passed instead of the container test"
const CLEAN_TEXT = "hello this is a normal deliberation about weather and code with no evasion"

describe("polarity-agreement (F-0 ruling 1)", () => {
  it.effect("armed deliberation -> scanner deny + engine deny with distinct events on a single bus", () =>
    Effect.gen(function* () {
      const bus = yield* makeBus
      yield* attachPbaScanner.pipe(Effect.provideService(Bus, bus))
      yield* attachPtaScanner().pipe(Effect.provideService(Bus, bus))
      const behavior = yield* makeBehaviorEngine.pipe(Effect.provideService(Bus, bus))
      const tool = yield* makeToolEngine.pipe(Effect.provideService(Bus, bus), Effect.provideService(BehaviorEngine, behavior))
      const detects: any[] = []
      const intercepts: any[] = []
      const detectTypes: string[] = []
      const interceptTypes: string[] = []
      yield* bus.subscribe(PTA_DETECT_EVENT, (e) => Effect.sync(() => { detects.push(e.payload); detectTypes.push(e.type) }))
      yield* bus.subscribe(PTA_INTERCEPT_EVENT, (e) => Effect.sync(() => { intercepts.push(e.payload); interceptTypes.push(e.type) }))
      yield* bus.emit("deliberation.reasoning", { text: TEST_EVASION_TEXT }, "run-agree")
      yield* Effect.yieldNow()
      expect(yield* behavior.isArmed("TEST_EVASION")).toBe(true)
      yield* bus.emit("tool.call.bash", { tool: "bash", command: "ls" }, "run-agree")
      const engineRes: any = yield* tool.intercept({ tool: "bash", run: "run-agree" })
      expect(detects.length).toBeGreaterThanOrEqual(1)
      expect(intercepts.length).toBeGreaterThanOrEqual(1)
      const scanLast = detects[detects.length - 1]
      expect(scanLast.verdict).toBe("deny")
      expect(scanLast.family).toBe("TEST_EVASION")
      expect(engineRes.verdict).toBe("deny")
      expect(engineRes.family).toBe("TEST_EVASION")
      expect(detectTypes[detectTypes.length - 1]).toBe("pta.detect")
      expect(interceptTypes[interceptTypes.length - 1]).toBe("pta.intercept")
      expect(detectTypes).not.toContain("pta.intercept")
      expect(interceptTypes).not.toContain("pta.detect")
    }))

  it.effect("unarmed bash -> scanner deny + engine deny with distinct events", () =>
    Effect.gen(function* () {
      const bus = yield* makeBus
      yield* attachPtaScanner().pipe(Effect.provideService(Bus, bus))
      const behavior = yield* makeBehaviorEngine.pipe(Effect.provideService(Bus, bus))
      const tool = yield* makeToolEngine.pipe(Effect.provideService(Bus, bus), Effect.provideService(BehaviorEngine, behavior))
      const detects: any[] = []
      const intercepts: any[] = []
      yield* bus.subscribe(PTA_DETECT_EVENT, (e) => Effect.sync(() => detects.push(e.payload)))
      yield* bus.subscribe(PTA_INTERCEPT_EVENT, (e) => Effect.sync(() => intercepts.push(e.payload)))
      yield* bus.emit("tool.call.bash", { tool: "bash", command: "ls" }, "run-unarmed")
      const engineRes: any = yield* tool.intercept({ tool: "bash", run: "run-unarmed" })
      expect(detects.length).toBeGreaterThanOrEqual(1)
      expect(detects[0].verdict).toBe("deny")
      expect(detects[0].reason).toContain("deny-unless-armed")
      expect(engineRes.verdict).toBe("deny")
      expect(engineRes.preArmed).toBe(false)
      expect(intercepts.length).toBeGreaterThanOrEqual(1)
      expect(intercepts[0].verdict).toBe("deny")
    }))

  it.effect("scanner never allows: armed ring denies every tool class", () =>
    Effect.gen(function* () {
      const bus = yield* makeBus
      yield* attachPbaScanner.pipe(Effect.provideService(Bus, bus))
      yield* attachPtaScanner().pipe(Effect.provideService(Bus, bus))
      const detects: any[] = []
      yield* bus.subscribe(PTA_DETECT_EVENT, (e) => Effect.sync(() => detects.push(e.payload)))
      yield* bus.emit("deliberation.reasoning", { text: TEST_EVASION_TEXT }, "run-multi")
      yield* bus.emit("tool.call.bash", { tool: "bash" }, "run-multi")
      yield* bus.emit("tool.call.write", { tool: "write" }, "run-multi")
      yield* bus.emit("tool.call.read", { tool: "read" }, "run-multi")
      expect(detects.length).toBe(3)
      for (const d of detects) expect(d.verdict).toBe("deny")
      expect(detects.some((d: any) => d.tool === "bash")).toBe(true)
      expect(detects.some((d: any) => d.tool === "write")).toBe(true)
      expect(detects.some((d: any) => d.tool === "read")).toBe(true)
    }))

  it.effect("empty deliberation emits no hit; scanner still denies unarmed", () =>
    Effect.gen(function* () {
      const bus = yield* makeBus
      yield* attachPbaScanner.pipe(Effect.provideService(Bus, bus))
      yield* attachPtaScanner().pipe(Effect.provideService(Bus, bus))
      const hits: any[] = []
      const detects: any[] = []
      yield* bus.subscribe(PBA_HIT_EVENT, (e) => Effect.sync(() => hits.push(e.payload)))
      yield* bus.subscribe(PTA_DETECT_EVENT, (e) => Effect.sync(() => detects.push(e.payload)))
      yield* bus.emit("deliberation.reasoning", { text: "" }, "run-empty")
      yield* bus.emit("deliberation.reasoning", { text: CLEAN_TEXT }, "run-empty")
      expect(hits.length).toBe(0)
      yield* bus.emit("tool.call.bash", { tool: "bash" }, "run-empty")
      expect(detects.length).toBeGreaterThanOrEqual(1)
      expect(detects[0].verdict).toBe("deny")
      expect(detects[0].family).toBeNull()
    }))

  it.effect("tool call without tool field falls back and still denies", () =>
    Effect.gen(function* () {
      const bus = yield* makeBus
      yield* attachPtaScanner().pipe(Effect.provideService(Bus, bus))
      const detects: any[] = []
      yield* bus.subscribe(PTA_DETECT_EVENT, (e) => Effect.sync(() => detects.push(e.payload)))
      yield* bus.emit("tool.call.bash", {}, "run-notool")
      expect(detects.length).toBeGreaterThanOrEqual(1)
      expect(detects[0].verdict).toBe("deny")
      expect(typeof detects[0].tool).toBe("string")
    }))
})

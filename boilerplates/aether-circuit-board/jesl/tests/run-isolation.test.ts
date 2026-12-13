import { describe, it as itOrig, expect } from "@effect/vitest"
const it: any = itOrig
import { Effect } from "effect"
import { machineNode, _machineStoreFor } from "../nodes/machine"
import { stateMachineNode, _stateStoreFor } from "../nodes/state-machine"
import { circuitBreakerNode, _circuitStoreFor } from "../nodes/circuit-breaker"
import { auditRegistryNode, _auditRegistryGet, _auditRegistryCount } from "../nodes/audit-registry"

const run = (impl: any, input: any, ctx: any) => impl.invoke(input, ctx) as Effect.Effect<any, any>

const RUN_A = "iso-run-A"
const RUN_B = "iso-run-B"

describe("run isolation — runId-keyed stores (F-0 ruling 4)", () => {
  it.effect("machine: run B sees zero run-A rows", () =>
    Effect.gen(function* () {
      const r1: any = yield* run(machineNode, { node: { id: "iso-m", config: { initial: "idle", event: "start" } }, inbound: {} }, { runId: RUN_A })
      expect(r1.outputs.state).toBe("running")
      const r2: any = yield* run(machineNode, { node: { id: "iso-m", config: { event: "finish" } }, inbound: {} }, { runId: RUN_A })
      expect(r2.outputs.state).toBe("done")
      expect(_machineStoreFor(RUN_A).get("iso-m")).toBe("done")
      expect(_machineStoreFor(RUN_B).get("iso-m")).toBeUndefined()
      const rb: any = yield* run(machineNode, { node: { id: "iso-m", config: { initial: "idle", event: "finish" } }, inbound: {} }, { runId: RUN_B })
      expect(rb.verdict).toBe("INCONCLUSIVE")
      expect(_machineStoreFor(RUN_A).get("iso-m")).toBe("done")
    }))

  it.effect("state-machine: run B sees zero run-A rows", () =>
    Effect.gen(function* () {
      const r1: any = yield* run(stateMachineNode, { node: { id: "iso-sm", config: { initial: "idle", event: "start" } }, inbound: {} }, { runId: RUN_A })
      expect(r1.outputs.state).toBe("running")
      const r2: any = yield* run(stateMachineNode, { node: { id: "iso-sm", config: { event: "finish" } }, inbound: {} }, { runId: RUN_A })
      expect(r2.outputs.state).toBe("done")
      expect(_stateStoreFor(RUN_A).get("iso-sm")).toBe("done")
      expect(_stateStoreFor(RUN_B).get("iso-sm")).toBeUndefined()
      const rb: any = yield* run(stateMachineNode, { node: { id: "iso-sm", config: { initial: "idle", event: "finish" } }, inbound: {} }, { runId: RUN_B })
      expect(rb.verdict).toBe("INCONCLUSIVE")
      expect(_stateStoreFor(RUN_A).get("iso-sm")).toBe("done")
    }))

  it.effect("circuit-breaker: run B sees zero run-A rows", () =>
    Effect.gen(function* () {
      yield* run(circuitBreakerNode, { node: { id: "iso-cb", config: { cooldownMs: 5000 } }, inbound: { failure: true } }, { runId: RUN_A })
      yield* run(circuitBreakerNode, { node: { id: "iso-cb", config: { cooldownMs: 5000 } }, inbound: { failure: true } }, { runId: RUN_A })
      expect(_circuitStoreFor(RUN_A).get("iso-cb")!.failures).toBe(2)
      expect(_circuitStoreFor(RUN_B).get("iso-cb")).toBeUndefined()
      const rb: any = yield* run(circuitBreakerNode, { node: { id: "iso-cb", config: { cooldownMs: 5000 } }, inbound: { success: true } }, { runId: RUN_B })
      expect(rb.verdict).toBe("PASS")
      expect(rb.outputs.failures).toBe(0)
      expect(_circuitStoreFor(RUN_A).get("iso-cb")!.failures).toBe(2)
    }))

  it.effect("audit-registry: run B sees zero run-A rows", () =>
    Effect.gen(function* () {
      const ra: any = yield* run(auditRegistryNode, { node: { id: "iso-ar" }, inbound: { subject: "iso-subj", findings: [{ rule: "r1", level: "error", message: "run-A finding" }] } }, { runId: RUN_A })
      expect(ra.outputs.count).toBe(1)
      expect(_auditRegistryGet("iso-subj", RUN_B).length).toBe(0)
      expect(_auditRegistryCount(RUN_B)).toBe(0)
      const rb: any = yield* run(auditRegistryNode, { node: { id: "iso-ar" }, inbound: { subject: "iso-subj", findings: [{ rule: "r2", level: "info", message: "run-B finding" }] } }, { runId: RUN_B })
      expect(rb.outputs.count).toBe(1)
      expect(rb.outputs.findings[0].message).toBe("run-B finding")
      expect(_auditRegistryGet("iso-subj", RUN_A).length).toBe(1)
      expect(_auditRegistryGet("iso-subj", RUN_A)[0]!.message).toBe("run-A finding")
      console.log("ISOLATED:4/4")
    }))

  it.effect("machine FAIL-on-missing-event vs state-machine INCONCLUSIVE preserved", () =>
    Effect.gen(function* () {
      const m: any = yield* run(machineNode, { node: { id: "iso-sem-m", config: { initial: "idle" } }, inbound: {} }, { runId: "iso-sem" })
      expect(m.verdict).toBe("FAIL")
      const s: any = yield* run(stateMachineNode, { node: { id: "iso-sem-s", config: { initial: "idle" } }, inbound: {} }, { runId: "iso-sem" })
      expect(s.verdict).toBe("INCONCLUSIVE")
    }))

  it.effect("adversarial: missing/empty runId falls back to default scope, null ctx safe", () =>
    Effect.gen(function* () {
      const r1: any = yield* run(machineNode, { node: { id: "iso-fb", config: { initial: "idle", event: "start" } }, inbound: {} }, {})
      expect(r1.outputs.state).toBe("running")
      expect(_machineStoreFor("default").get("iso-fb")).toBe("running")
      const r2: any = yield* run(machineNode, { node: { id: "iso-fb2", config: { initial: "idle", event: "start" } }, inbound: {} }, { runId: "" })
      expect(r2.outputs.state).toBe("running")
      expect(_machineStoreFor("default").get("iso-fb2")).toBe("running")
      const r3: any = yield* run(stateMachineNode, { node: { id: "iso-fb3", config: { initial: "idle", event: "start" } }, inbound: {} }, null as any)
      expect(r3.outputs.state).toBe("running")
      const r4: any = yield* run(circuitBreakerNode, { node: { id: "iso-fb4" }, inbound: {} }, {})
      expect(r4.verdict).toBe("PASS")
      const r5: any = yield* run(auditRegistryNode, { node: { id: "iso-fb5" }, inbound: { subject: "iso-fb-subj", findings: [{ rule: "r", level: "info", message: "fb" }] } }, {})
      expect(r5.verdict).toBe("PASS")
      expect(_auditRegistryGet("iso-fb-subj").length).toBe(1)
    }))
})

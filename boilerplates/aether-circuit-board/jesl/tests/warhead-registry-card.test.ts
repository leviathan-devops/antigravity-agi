import { describe, it, expect } from "@effect/vitest"
import { Effect } from "effect"
import { handleValidate, handleRun } from "../cli/handlers"
import * as Fs from "node:fs"
import * as Path from "node:path"
import * as Os from "node:os"
import { execFile as execFileCb } from "node:child_process"
import { promisify } from "node:util"

const execFile = promisify(execFileCb)

// Behavior proof (read-only citation, never imported): tests/registry.test.ts 6/6
// (jesl/tests/registry.test.ts:55-89) proves the D28 registry-single-source path —
// subagent-dispatch isKnownKindSync true + decodeDoc/validateDoc good-Right versus
// bad-Left err.code [JESL UNKNOWN-NODE] carrying the bad kind in actual. This card
// is the CAST-time analogue: kind-registry closure enforced on live workflow docs,
// positive PASS plus negative refusal with the same token class.

const jeslRoot = Path.join(import.meta.dirname ?? Path.dirname(new URL(import.meta.url).pathname), "..")
const cardPath = Path.join(jeslRoot, "algorithms", "warhead-registry-guard.json")

function readCard(): any {
  return JSON.parse(Fs.readFileSync(cardPath, "utf-8"))
}

async function cliCast(args: string[]): Promise<{ code: number, stdout: string, stderr: string }> {
  try {
    const res: any = await execFile("bun", args, { cwd: jeslRoot })
    return { code: 0, stdout: String(res.stdout ?? ""), stderr: String(res.stderr ?? "") }
  } catch (e: any) {
    return { code: typeof e?.code === "number" ? e.code : 2, stdout: String(e?.stdout ?? ""), stderr: String(e?.stderr ?? "") }
  }
}

function tmpPath(name: string): string {
  return Path.join(Os.tmpdir(), `jesl-warhead-registry-${name}-${Date.now()}.json`)
}

describe("warhead-registry-guard card", () => {
  it.effect("structure: tier-1 card with inventory/oracle/sink and subagent-dispatch covered", () =>
    Effect.gen(function* () {
      const card: any = readCard()
      expect(card.$schema).toBe("trident-workflow-v1")
      expect(card.meta.name).toBe("warhead-registry-guard")
      expect(card.meta.tier).toBe(1)
      expect(Array.isArray(card.meta.slots)).toBe(true)
      expect(card.meta.slots.length).toBeGreaterThanOrEqual(1)
      const ids = card.nodes.map((n: any) => n.id)
      expect(ids).toEqual(["inventory", "oracle", "sink"])
      const inventory: any = card.nodes.find((n: any) => n.id === "inventory")
      expect(["pipeline", "parallel"]).toContain(inventory.type)
      expect(Array.isArray(inventory.config?.items)).toBe(true)
      expect(inventory.config.items.length).toBe(38)
      expect(inventory.config.items).toContain("subagent-dispatch")
      expect(inventory.config.items).toContain("gate")
      expect(inventory.config.items).toContain("journal-sink")
      const oracle: any = card.nodes.find((n: any) => n.id === "oracle")
      expect(["oracle-discharge", "gate"]).toContain(oracle.type)
      expect(oracle.type).toBe("gate")
      expect(Array.isArray(oracle.config?.asserts)).toBe(true)
      expect(oracle.config.asserts.length).toBeGreaterThanOrEqual(1)
      expect(oracle.config.asserts[0].path).toBe("$.count")
      expect(oracle.config.asserts[0].value).toBe(inventory.config.items.length)
      const sink: any = card.nodes.find((n: any) => n.id === "sink")
      expect(sink.type).toBe("journal-sink")
      const vias = card.edges.map((e: any) => e.via)
      // NOTE: inventory->oracle via MUST name the upstream output field
      // ("count") — the executor keys inbound by via (nodes/parallel.ts:26
      // emits {results, count}; nodes/gate.ts:57 resolves $.count against
      // inbound). A decorative via fails loud with [JESL CHANNEL-UNSET].
      expect(vias).toEqual(["count", "oracleOut"])
      expect(card.vars).toEqual({})
    }))

  it.effect("validate PASS via handler", () =>
    Effect.gen(function* () {
      const res = yield* handleValidate({ command: "validate", docPath: cardPath, raw: [] })
      expect(res.code).toBe(0)
      expect(res.stdout).toContain("ok")
      expect(res.stderr).toBe("")
    }))

  it.effect("run PASS via handler (closure holds: count 38)", () =>
    Effect.gen(function* () {
      const res = yield* handleRun({ command: "run", docPath: cardPath, driver: "test", raw: [] })
      expect(res.code).toBe(0)
      expect(res.stderr).toBe("")
      expect(res.stdout).toContain('"PASS"')
      const parsed = JSON.parse(res.stdout)
      expect(parsed.verdict).toBe("PASS")
      expect(parsed.results["inventory"].outputs.count).toBe(38)
      expect(parsed.results["oracle"].outputs["gate.oracle"]).toBe(true)
    }))

  it.effect("live CLI cast: run PASS exit 0", () =>
    Effect.gen(function* () {
      const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "run", cardPath, "--driver", "test"]))
      expect(res.code).toBe(0)
      expect(res.stdout).toContain('"PASS"')
      expect(JSON.parse(res.stdout).verdict).toBe("PASS")
    }))

  it.effect("negative: doc with unregistered kind refused with UNKNOWN-NODE", () =>
    Effect.gen(function* () {
      const bad = {
        $schema: "trident-workflow-v1",
        meta: { name: "warhead-registry-negative", tier: 1 },
        nodes: [{ id: "inventory", type: "parallel", config: { items: [] } }, { id: "rogue", type: "nope-not-a-kind-here" }],
        edges: [{ from: "inventory", to: "rogue", via: "x" }],
        vars: {}
      }
      const tmp = tmpPath("unknown")
      yield* Effect.promise(() => Fs.promises.writeFile(tmp, JSON.stringify(bad), "utf-8"))
      try {
        const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "validate", tmp]))
        expect(res.code).toBe(2)
        expect(res.stderr).toContain("[JESL UNKNOWN-NODE]")
        expect(res.stderr).toContain("nope-not-a-kind-here")
        expect(res.stdout).toBe("")
      } finally {
        yield* Effect.promise(() => Fs.promises.unlink(tmp).catch(() => {}))
      }
    }))

  it.effect("mutation: tampered inventory (subagent-dispatch dropped) FAILs the oracle at run", () =>
    Effect.gen(function* () {
      const card: any = readCard()
      const variant = {
        ...card,
        meta: { ...card.meta, name: "warhead-registry-tampered" },
        nodes: card.nodes.map((n: any) => n.id === "inventory"
          ? { ...n, config: { items: (n.config.items as string[]).filter((k: string) => k !== "subagent-dispatch") } }
          : n)
      }
      const tmp = tmpPath("tampered")
      yield* Effect.promise(() => Fs.promises.writeFile(tmp, JSON.stringify(variant), "utf-8"))
      try {
        const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "run", tmp, "--driver", "test"]))
        expect(res.code).toBe(1)
        expect(res.stdout).toContain('"FAIL"')
        expect(JSON.parse(res.stdout).verdict).toBe("FAIL")
      } finally {
        yield* Effect.promise(() => Fs.promises.unlink(tmp).catch(() => {}))
      }
    }))

  it.effect("adversarial: empty nodes refused loud (no silent pass)", () =>
    Effect.gen(function* () {
      const tmp = tmpPath("empty")
      yield* Effect.promise(() => Fs.promises.writeFile(tmp, JSON.stringify({ $schema: "trident-workflow-v1", meta: { name: "empty", tier: 1 }, nodes: [], edges: [], vars: {} }), "utf-8"))
      try {
        const res = yield* handleValidate({ command: "validate", docPath: tmp, raw: [] })
        expect(res.code).toBe(2)
        expect(res.stdout).toBe("")
        expect(res.stderr.length).toBeGreaterThan(0)
      } finally {
        yield* Effect.promise(() => Fs.promises.unlink(tmp).catch(() => {}))
      }
    }))

  it.effect("adversarial: missing doc path refused loud (no silent pass)", () =>
    Effect.gen(function* () {
      // NOTE (out-of-scope dependency, documented not extended — same finding
      // as warhead-bracket-card.test.ts:146-150): handleValidate lets ENOENT
      // escape as an effect failure instead of a code-2 HandlerResult
      // (cli/handlers.ts readJsonFile has no existence guard). The real CLI
      // still fails LOUD — non-zero exit + ENOENT on stderr — so this
      // adversarial leg casts via the real CLI.
      const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "validate", Path.join(jeslRoot, "algorithms", "no-such-card.json")]))
      expect(res.code).not.toBe(0)
      expect(res.stdout).toBe("")
      expect(res.stderr.length).toBeGreaterThan(0)
    }))
})

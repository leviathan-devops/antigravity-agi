import { describe, it, expect } from "@effect/vitest"
import { Effect } from "effect"
import { handleValidate, handleRun } from "../cli/handlers"
import * as Fs from "node:fs"
import * as Path from "node:path"
import * as Os from "node:os"
import { execFile as execFileCb } from "node:child_process"
import { promisify } from "node:util"

const execFile = promisify(execFileCb)

// Behavior proof (read-only citation, never imported): tests/polarity-agreement.test.ts
// (5/5 green) proves deny-on-both-paths — armed deliberation -> scanner deny
// (pta.detect) + engine deny (pta.intercept) with distinct event types
// (polarity-agreement.test.ts:15-44); unarmed bash -> scanner deny
// (deny-unless-armed) + engine deny (polarity-agreement.test.ts:46-65).
// This card is the executable warhead half: the same deny verdicts and distinct
// events as CAST-time gate asserts over deterministic stand-ins carrying the
// REAL module paths, verdicts, and event names.

const jeslRoot = Path.join(import.meta.dirname ?? Path.dirname(new URL(import.meta.url).pathname), "..")
const cardPath = Path.join(jeslRoot, "algorithms", "warhead-polarity-guard.json")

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
  return Path.join(Os.tmpdir(), `jesl-warhead-polarity-${name}-${Date.now()}.json`)
}

describe("warhead-polarity-guard card", () => {
  it.effect("structure: tier-1 card with parallel deny scenarios + deny-asserting gate + journal sink", () =>
    Effect.gen(function* () {
      const card: any = readCard()
      expect(card.$schema).toBe("trident-workflow-v1")
      expect(card.meta.name).toBe("warhead-polarity-guard")
      expect(card.meta.tier).toBe(1)
      expect(typeof card.meta.description).toBe("string")
      expect(card.meta.description.length).toBeGreaterThan(0)
      expect(Array.isArray(card.meta.slots)).toBe(true)
      const slot: any = card.meta.slots.find((s: any) => s.id === "work-slot")
      expect(slot).toBeDefined()
      expect(slot.kind).toBe("parallel")
      expect(slot.instruction).toContain("[WORK SLOT]")
      const ids = card.nodes.map((n: any) => n.id)
      expect(ids).toEqual(["scenarios", "gate", "sink"])
      const scenarios: any = card.nodes.find((n: any) => n.id === "scenarios")
      expect(scenarios.type).toBe("parallel")
      expect(Array.isArray(scenarios.config?.items)).toBe(true)
      expect(scenarios.config.items.length).toBeGreaterThanOrEqual(2)
      const cases = scenarios.config.items.map((i: any) => i.case)
      expect(cases).toContain("armed-deliberation")
      expect(cases).toContain("unarmed-bash")
      for (const item of scenarios.config.items) {
        expect(item.verdict).toBe("deny")
        expect(typeof item.ring).toBe("string")
        expect(typeof item.engine).toBe("string")
        // Card paths are workspace-relative (jesl/...); resolve across BOTH layouts:
        // nested (jesl/ subdir under workspace root) and flat (tar-root extraction
        // where jeslRoot IS the tree root). First hit wins; a total miss returns the
        // naive path so the expect below fails LOUDLY on a findable path, never silently.
        const resolveCardPath = (p: string): string => {
          const rel = p.split(":")[0]!
          const tails = rel.startsWith("jesl/") ? [rel, rel.slice(5)] : [rel]
          for (const r of [jeslRoot, Path.dirname(jeslRoot)]) for (const t of tails) {
            const c = Path.join(r, t)
            if (Fs.existsSync(c)) return c
          }
          return Path.join(jeslRoot, rel)
        }
        expect(Fs.existsSync(resolveCardPath(item.ring))).toBe(true)
        expect(Fs.existsSync(resolveCardPath(item.engine))).toBe(true)
      }
      const events = scenarios.config.items.map((i: any) => i.event)
      expect(events).toContain("pta.detect")
      expect(events).toContain("pta.intercept")
      expect(new Set(events).size).toBe(events.length)
      const gate: any = card.nodes.find((n: any) => n.id === "gate")
      expect(gate.type).toBe("gate")
      expect(Array.isArray(gate.config?.asserts)).toBe(true)
      const asserts: any[] = gate.config.asserts
      expect(asserts.some((a: any) => a.path === "$.count" && a.op === "ge" && a.value === 2)).toBe(true)
      expect(asserts.some((a: any) => a.path === "$.results.0.verdict" && a.op === "eq" && a.value === "deny")).toBe(true)
      expect(asserts.some((a: any) => a.path === "$.results.1.verdict" && a.op === "eq" && a.value === "deny")).toBe(true)
      expect(asserts.some((a: any) => a.path === "$.results.0.event" && a.op === "eq" && a.value === "pta.detect")).toBe(true)
      expect(asserts.some((a: any) => a.path === "$.results.1.event" && a.op === "eq" && a.value === "pta.intercept")).toBe(true)
      const sink: any = card.nodes.find((n: any) => n.id === "sink")
      expect(sink.type).toBe("journal-sink")
      const vias = card.edges.map((e: any) => e.via)
      expect(vias).toContain("count")
      expect(vias).toContain("gateOut")
      expect(vias).toContain("results")
      expect(card.vars).toEqual({})
    }))

  it.effect("validate PASS via handler", () =>
    Effect.gen(function* () {
      const res = yield* handleValidate({ command: "validate", docPath: cardPath, raw: [] })
      expect(res.code).toBe(0)
      expect(res.stdout).toContain("ok")
      expect(res.stderr).toBe("")
    }))

  it.effect("run PASS via handler (gate asserts all 5 deny conditions)", () =>
    Effect.gen(function* () {
      const res = yield* handleRun({ command: "run", docPath: cardPath, driver: "test", raw: [] })
      expect(res.code).toBe(0)
      expect(res.stderr).toBe("")
      expect(res.stdout).toContain('"PASS"')
      const parsed = JSON.parse(res.stdout)
      expect(parsed.verdict).toBe("PASS")
      expect(parsed.results["gate"].verdict).toBe("PASS")
      expect(parsed.results["gate"].evidence.anchor).toBe("gate:5")
      expect(parsed.results["scenarios"].outputs.count).toBe(2)
    }))

  it.effect("live CLI cast: run PASS exit 0", () =>
    Effect.gen(function* () {
      const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "run", cardPath]))
      expect(res.code).toBe(0)
      expect(res.stdout).toContain('"PASS"')
      expect(JSON.parse(res.stdout).verdict).toBe("PASS")
    }))

  it.effect("negative: tampered deny-assert flipped to allow FAILS loudly", () =>
    Effect.gen(function* () {
      const card: any = readCard()
      const variant = {
        ...card,
        nodes: card.nodes.map((n: any) => n.id === "gate"
          ? { ...n, config: { ...n.config, asserts: n.config.asserts.map((a: any) => a.path === "$.results.0.verdict" ? { ...a, value: "allow" } : a) } }
          : n)
      }
      const tmp = tmpPath("tamper")
      yield* Effect.promise(() => Fs.promises.writeFile(tmp, JSON.stringify(variant), "utf-8"))
      try {
        const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "run", tmp]))
        expect(res.code).toBe(1)
        expect(res.stdout).toContain('"FAIL"')
        expect(JSON.parse(res.stdout).verdict).toBe("FAIL")
        expect(JSON.parse(res.stdout).results["gate"].verdict).toBe("FAIL")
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
      // NOTE (out-of-scope dependency, documented not extended — same mechanism
      // as warhead-bracket-card.test.ts:146-150): handleValidate lets ENOENT
      // escape as an effect failure instead of a code-2 HandlerResult
      // (cli/handlers.ts:34-37 readJsonFile has no existence guard). The real
      // CLI still fails LOUD — exit 1 + ENOENT on stderr, verified live above —
      // so this adversarial leg casts via real CLI.
      const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "validate", Path.join(jeslRoot, "algorithms", "no-such-card.json")]))
      expect(res.code).not.toBe(0)
      expect(res.stdout).toBe("")
      expect(res.stderr.length).toBeGreaterThan(0)
    }))
})

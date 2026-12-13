import { describe, it, expect } from "@effect/vitest"
import { Effect } from "effect"
import { handleValidate, handleRun } from "../cli/handlers"
import * as Fs from "node:fs"
import * as Path from "node:path"
import * as Os from "node:os"
import { execFile as execFileCb } from "node:child_process"
import { promisify } from "node:util"

const execFile = promisify(execFileCb)

// Behavior proof (read-only citation, never imported): wraps.test.ts t1
// (tests/wraps.test.ts:15-41) proves the fail-closed deny path — TEST_EVASION
// deliberation -> BehaviorEngine arms -> bash intercept DENIED with family.
// This card is the generation-family analogue: unbracketed generation is
// refused at CAST time ([JESL UNBRACKETED-GENERATION]), never passed silently.

const jeslRoot = Path.join(import.meta.dirname ?? Path.dirname(new URL(import.meta.url).pathname), "..")
const cardPath = Path.join(jeslRoot, "algorithms", "warhead-bracket-guard.json")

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
  return Path.join(Os.tmpdir(), `jesl-warhead-${name}-${Date.now()}.json`)
}

describe("warhead-bracket-guard card", () => {
  it.effect("structure: tier-2 card with bracketed generation node + real preSource fixture", () =>
    Effect.gen(function* () {
      const card: any = readCard()
      expect(card.$schema).toBe("trident-workflow-v1")
      expect(card.meta.name).toBe("warhead-bracket-guard")
      expect(card.meta.tier).toBe(2)
      const ids = card.nodes.map((n: any) => n.id)
      expect(ids).toEqual(["gateA", "bracket-prompt", "claim", "sink"])
      const prompt: any = card.nodes.find((n: any) => n.id === "bracket-prompt")
      expect(prompt.type).toBe("pipeline")
      expect(prompt.class).toBe("generation")
      expect(typeof prompt.bracket?.contract).toBe("string")
      expect(prompt.bracket.contract.length).toBeGreaterThan(0)
      const contractAbs = Path.join(jeslRoot, prompt.bracket.contract)
      expect(Fs.existsSync(contractAbs)).toBe(true)
      const claim: any = card.nodes.find((n: any) => n.id === "claim")
      expect(claim.type).toBe("claim-gate")
      expect(typeof claim.config?.subject).toBe("string")
      const prePath: string = claim.config.preSource.filePath
      expect(typeof prePath).toBe("string")
      const preAbs = Path.join(jeslRoot, prePath)
      expect(Fs.existsSync(preAbs)).toBe(true)
      const fixture: any = JSON.parse(Fs.readFileSync(preAbs, "utf-8"))
      expect(fixture.subject).toBe(claim.config.subject)
      expect(fixture.output).toBeDefined()
      const vias = card.edges.map((e: any) => e.via)
      expect(vias).toEqual(["bracketSeed", "promptOut", "claimOut"])
      expect(card.vars).toEqual({})
    }))

  it.effect("validate PASS via handler", () =>
    Effect.gen(function* () {
      const res = yield* handleValidate({ command: "validate", docPath: cardPath, raw: [] })
      expect(res.code).toBe(0)
      expect(res.stdout).toContain("ok")
      expect(res.stderr).toBe("")
    }))

  it.effect("run PASS via handler (claim EVIDENCED)", () =>
    Effect.gen(function* () {
      const res = yield* handleRun({ command: "run", docPath: cardPath, driver: "test", raw: [] })
      expect(res.code).toBe(0)
      expect(res.stderr).toBe("")
      expect(res.stdout).toContain('"PASS"')
      const parsed = JSON.parse(res.stdout)
      expect(parsed.verdict).toBe("PASS")
      expect(parsed.results["claim"].outputs.adjudication).toBe("EVIDENCED")
    }))

  it.effect("live CLI cast: run PASS exit 0", () =>
    Effect.gen(function* () {
      const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "run", cardPath, "--driver", "test"]))
      expect(res.code).toBe(0)
      expect(res.stdout).toContain('"PASS"')
      expect(JSON.parse(res.stdout).verdict).toBe("PASS")
    }))

  it.effect("negative: tier-1 variant without bracket REFUSED with tier token", () =>
    Effect.gen(function* () {
      const card: any = readCard()
      const variant = { ...card, meta: { ...card.meta, tier: 1 }, nodes: card.nodes.map((n: any) => n.id === "bracket-prompt" ? { ...n, bracket: undefined } : n) }
      delete variant.nodes.find((n: any) => n.id === "bracket-prompt").bracket
      const tmp = tmpPath("tier1")
      yield* Effect.promise(() => Fs.promises.writeFile(tmp, JSON.stringify(variant), "utf-8"))
      try {
        const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "validate", tmp]))
        expect(res.code).toBe(2)
        expect(res.stderr).toContain("[JESL TIER-VIOLATION]")
        expect(res.stdout).toBe("")
      } finally {
        yield* Effect.promise(() => Fs.promises.unlink(tmp).catch(() => {}))
      }
    }))

  it.effect("negative: tier-2 unbracketed generation REFUSED with UNBRACKETED-GENERATION", () =>
    Effect.gen(function* () {
      const card: any = readCard()
      const variant = { ...card, nodes: card.nodes.map((n: any) => n.id === "bracket-prompt" ? { ...n, bracket: undefined } : n) }
      delete variant.nodes.find((n: any) => n.id === "bracket-prompt").bracket
      const tmp = tmpPath("unbracketed")
      yield* Effect.promise(() => Fs.promises.writeFile(tmp, JSON.stringify(variant), "utf-8"))
      try {
        const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "run", tmp, "--driver", "test"]))
        expect(res.code).toBe(2)
        expect(res.stderr).toContain("[JESL UNBRACKETED-GENERATION]")
        expect(res.stdout).toBe("")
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
      // NOTE (out-of-scope dependency, documented not extended):
      // handleValidate lets ENOENT escape as an effect failure instead of a
      // code-2 HandlerResult (cli/handlers.ts:34-37 readJsonFile has no
      // existence guard). The real CLI still fails LOUD — exit 1 + ENOENT on
      // stderr, verified live — so this adversarial leg casts via real CLI.
      const res = yield* Effect.promise(() => cliCast(["./cli/main.ts", "validate", Path.join(jeslRoot, "algorithms", "no-such-card.json")]))
      expect(res.code).not.toBe(0)
      expect(res.stdout).toBe("")
      expect(res.stderr.length).toBeGreaterThan(0)
    }))
})

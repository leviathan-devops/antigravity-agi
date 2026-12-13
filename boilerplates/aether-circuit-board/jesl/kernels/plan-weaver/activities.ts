import { Effect, Clock } from "effect"
import * as Fs from "node:fs"
import * as Path from "node:path"
import { Journal, simpleHashExport } from "../../core/journal"
import { JeslUnknownNode, JeslChannelUnset } from "../../core/errors"
import type { JeslError } from "../../core/errors"

export interface AcceptanceRow {
  readonly id: string
  readonly command: string
  readonly expected: string
}

export interface FileEntry {
  readonly path: string
  readonly role: "read" | "write" | "new"
}

export interface SpecCard {
  readonly target: string
  readonly constraints: ReadonlyArray<string>
  readonly fileInventory: ReadonlyArray<FileEntry>
  readonly acceptance: ReadonlyArray<AcceptanceRow>
}

export interface DeskSpec {
  readonly name: string
  readonly files: ReadonlyArray<string>
  readonly deliverable: string
}

export interface GateSpec {
  readonly command: string
  readonly expected: string
  readonly passToken: string
  readonly failToken: string
}

export interface WaveSpec {
  readonly id: string
  readonly desks: ReadonlyArray<DeskSpec>
  readonly gate: GateSpec
  readonly dep: ReadonlyArray<string>
}

export interface WavePlan {
  readonly plan: string
  readonly waves: ReadonlyArray<WaveSpec>
}

export type TodoKind = "WAVE" | "DEP-GATE" | "QC"

export interface TodoRow {
  readonly kind: TodoKind
  readonly id: string
  readonly text: string
}

export interface PlanWeaverInput {
  readonly cards: ReadonlyArray<SpecCard>
  readonly plan?: string
  readonly runId?: string
}

export interface PlanWeaverOutput {
  readonly cards: ReadonlyArray<SpecCard>
  readonly plan: WavePlan
  readonly todos: ReadonlyArray<TodoRow>
  readonly runId: string
  readonly journalTail: string
}

const journalAppend = (
  runId: string,
  node: string,
  kind: string,
  verdict: string,
  pattern: string,
  anchor: string
): Effect.Effect<void, never, Journal> =>
  Effect.gen(function* () {
    const journal = yield* Journal
    const ts = yield* Clock.currentTimeMillis
    yield* journal.append({
      run: runId,
      node,
      kind: kind as any,
      verdict: verdict as any,
      evidence: { pattern, state: verdict, anchor },
      source: `workflow/plan-weaver/${node}`,
      ts
    } as any)
  })

const failUnknown = (node: string, field: string, expected: string, actual: string, remedy: string): JeslError =>
  new JeslUnknownNode({
    code: "[JESL UNKNOWN-NODE]",
    node,
    field,
    expected,
    actual: actual.slice(0, 500),
    remedy
  }) as unknown as JeslError

const failChannel = (node: string, field: string, expected: string, actual: string, remedy: string): JeslError =>
  new JeslChannelUnset({
    code: "[JESL CHANNEL-UNSET]",
    node,
    field,
    expected,
    actual: actual.slice(0, 500),
    remedy
  }) as unknown as JeslError

const isInterfaceCard = (card: SpecCard): boolean =>
  card.target.toLowerCase().includes("interface") ||
  card.constraints.some((c) => c.toLowerCase().includes("interface-first"))

export const assertDisjoint = (
  cards: ReadonlyArray<SpecCard>
): Effect.Effect<ReadonlyMap<string, string>, JeslError> =>
  Effect.gen(function* () {
    if (!cards || !Array.isArray(cards)) {
      return yield* Effect.fail(
        failChannel("derive", "cards", "non-null SpecCard array (I-A input)", String(cards), "pass the decoded cards array from the spec→cards compiler output")
      )
    }
    const owner = new Map<string, string>()
    for (const card of cards) {
      if (!card || typeof card.target !== "string" || card.target.length === 0) {
        return yield* Effect.fail(
          failChannel("derive", "cards[].target", "every card names a non-empty target desk", String(card), "fix the compiler output — every SpecCard needs target")
        )
      }
      const inventory = card.fileInventory ?? []
      for (const entry of inventory) {
        const p = (entry as FileEntry | null)?.path
        if (typeof p !== "string" || p.length === 0) {
          return yield* Effect.fail(
            failUnknown("derive", "fileInventory[].path", "R2: every inventory entry names a path", `card=${card.target} entry=${JSON.stringify(entry)}`, "fix the compiler output — R2 rejects missing paths")
          )
        }
        const prior = owner.get(p)
        if (prior !== undefined && prior !== card.target) {
          return yield* Effect.fail(
            failUnknown("derive", "fileInventory", "R3: files[] disjoint across ALL desks", `file ${p} shared by ${prior}, ${card.target}`, "split the shared file into one owner or merge the two desks into one")
          )
        }
        owner.set(p, card.target)
      }
    }
    return owner as ReadonlyMap<string, string>
  })

const assertAcceptance = (cards: ReadonlyArray<SpecCard>): Effect.Effect<void, JeslError> =>
  Effect.gen(function* () {
    if (cards.length === 0) {
      return yield* Effect.fail(
        failChannel("derive", "cards", "at least one SpecCard — empty input plans nothing", "0 cards", "compile at least one spec section before weaving")
      )
    }
    for (const card of cards) {
      const rows = card.acceptance ?? []
      if (rows.length === 0) {
        return yield* Effect.fail(
          failUnknown("derive", "acceptance", "R1: every card carries ≥1 acceptance row", `card=${card.target} acceptance=[]`, "add the acceptance rows — a card with no oracle rows is unplannable")
        )
      }
      for (const row of rows) {
        if (!row || typeof row.command !== "string" || row.command.length === 0) {
          return yield* Effect.fail(
            failUnknown("derive", "acceptance[].command", "every acceptance row carries a command", `card=${card.target} row=${JSON.stringify(row)}`, "fill the command — gates are built from acceptance commands")
          )
        }
      }
    }
  })

const cardToDesk = (card: SpecCard): DeskSpec => ({
  name: card.target,
  files: card.fileInventory.map((e) => e.path),
  deliverable: card.acceptance.map((a) => a.id).join("+")
})

const waveGate = (waveId: string, cards: ReadonlyArray<SpecCard>): GateSpec => {
  const commands = cards.flatMap((c) => c.acceptance.map((a) => a.command))
  const seen: Array<string> = []
  for (const cmd of commands) {
    if (!seen.includes(cmd)) seen.push(cmd)
  }
  return {
    command: seen.join(" && "),
    expected: "exit 0",
    passToken: `GATE-${waveId}-PASS`,
    failToken: `GATE-${waveId}-FAIL`
  }
}

export const validateWavePlan = (plan: WavePlan): Effect.Effect<void, JeslError> =>
  Effect.gen(function* () {
    if (!plan || !Array.isArray(plan.waves)) {
      return yield* Effect.fail(
        failChannel("validate", "waves", "WavePlan carries a waves array", String(plan), "emit through deriveWavePlan — never hand-build I-B")
      )
    }
    const ids = new Set(plan.waves.map((w) => w.id))
    const seenFiles = new Map<string, string>()
    for (const wave of plan.waves) {
      if (!wave.gate || typeof wave.gate.command !== "string" || wave.gate.command.length === 0) {
        return yield* Effect.fail(
          failUnknown("validate", "gate.command", "R4: every wave carries gate.command (gateless waves fail closed)", `wave=${wave.id}`, "derive gates from the acceptance rows — a wave without a gate is undeployable")
        )
      }
      if (typeof wave.gate.passToken !== "string" || wave.gate.passToken.length === 0) {
        return yield* Effect.fail(
          failUnknown("validate", "gate.passToken", "R4: every gate carries passToken", `wave=${wave.id}`, "compute the pass token from the wave id — tokens are the verdict mechanism")
        )
      }
      for (const desk of wave.desks) {
        for (const f of desk.files) {
          const prior = seenFiles.get(f)
          if (prior !== undefined && prior !== desk.name) {
            return yield* Effect.fail(
              failUnknown("validate", "files", "R3: files[] disjoint across ALL desks/waves", `file ${f} shared by ${prior}, ${desk.name}`, "re-derive — the planner must never emit shared files")
            )
          }
          seenFiles.set(f, desk.name)
        }
      }
      for (const dep of wave.dep ?? []) {
        if (!ids.has(dep)) {
          return yield* Effect.fail(
            failUnknown("validate", "dep", "R5: every dep names an existing wave id", `wave=${wave.id} dangling dep ${dep}`, "fix the ordering — deps reference wave ids emitted in this plan")
          )
        }
        if (dep === wave.id) {
          return yield* Effect.fail(
            failUnknown("validate", "dep", "R5: no self-deps (acyclic wave graph)", `wave=${wave.id} dep=${dep}`, "remove the self-dep — a wave cannot gate on itself")
          )
        }
      }
    }
  })

export const renderTodos = (plan: WavePlan): ReadonlyArray<TodoRow> => {
  const rows: Array<TodoRow> = []
  for (const wave of plan.waves) {
    rows.push({
      kind: "WAVE",
      id: wave.id,
      text: `execute ${wave.id}: ${wave.desks.map((d) => d.name).join(", ")} → ${wave.gate.command}`
    })
    for (const dep of wave.dep ?? []) {
      rows.push({ kind: "DEP-GATE", id: `${wave.id}<=${dep}`, text: `gate ${wave.id} on ${dep} green before dispatch` })
    }
  }
  rows.push({ kind: "QC", id: `${plan.plan}:qc`, text: `audit ${plan.plan}: disjoint files, gated waves, executable gates` })
  return rows
}

export const deriveWavePlan = (input: PlanWeaverInput): Effect.Effect<PlanWeaverOutput, JeslError, Journal> =>
  Effect.gen(function* () {
    const cards = input.cards
    if (!cards || !Array.isArray(cards)) {
      return yield* Effect.fail(
        failChannel("derive", "cards", "non-null SpecCard array (I-A input)", String(cards), "pass the decoded cards array from the spec→cards compiler output")
      )
    }
    const planName = input.plan && input.plan.length > 0 ? input.plan : "wave-plan"
    const runId = input.runId ?? simpleHashExport(JSON.stringify(cards) + " " + String(Date.now())).slice(0, 16)
    yield* journalAppend(runId, "derive", "invoke", "PASS", "plan-weaver.derive.invoke", `${runId}:derive:invoke:${cards.length}`)
    const disjointRes = yield* assertDisjoint(cards).pipe(Effect.either)
    if (disjointRes._tag === "Left") {
      const je = disjointRes.left as JeslError
      yield* journalAppend(runId, "derive", "verdict", "FAIL", "plan-weaver.derive.fail", `${runId}:derive:fail:${(je as any).code ?? "R3"}`)
      return yield* Effect.fail(je)
    }
    const acceptanceRes = yield* assertAcceptance(cards).pipe(Effect.either)
    if (acceptanceRes._tag === "Left") {
      const je = acceptanceRes.left as JeslError
      yield* journalAppend(runId, "derive", "verdict", "FAIL", "plan-weaver.derive.fail", `${runId}:derive:fail:${(je as any).code ?? "R1"}`)
      return yield* Effect.fail(je)
    }
    yield* journalAppend(runId, "derive", "verdict", "PASS", "plan-weaver.derive.pass", `${runId}:derive:pass:owner=${(disjointRes.right as Map<string, string>).size}`)
    const ordered = [...cards].sort((a, b) => Number(isInterfaceCard(b)) - Number(isInterfaceCard(a)))
    const desks = ordered.map(cardToDesk)
    const waveId = "W-1"
    const wave: WaveSpec = { id: waveId, desks, gate: waveGate(waveId, ordered), dep: [] }
    const plan: WavePlan = { plan: planName, waves: [wave] }
    yield* journalAppend(runId, "validate", "invoke", "PASS", "plan-weaver.validate.invoke", `${runId}:validate:invoke:${waveId}`)
    const validRes = yield* validateWavePlan(plan).pipe(Effect.either)
    if (validRes._tag === "Left") {
      const je = validRes.left as JeslError
      yield* journalAppend(runId, "validate", "verdict", "FAIL", "plan-weaver.validate.fail", `${runId}:validate:fail:${(je as any).code ?? "R4"}`)
      return yield* Effect.fail(je)
    }
    yield* journalAppend(runId, "validate", "verdict", "PASS", "plan-weaver.validate.pass", `${runId}:validate:pass:${waveId}`)
    const todos = renderTodos(plan)
    yield* journalAppend(runId, "journal-sink", "verdict", "PASS", "plan-weaver.emit.done", `${runId}:done:waves=1:desks=${desks.length}:todos=${todos.length}`)
    const journal = yield* Journal
    const rows = yield* journal.rows(runId)
    const tail = rows.length > 0 ? ((rows[rows.length - 1] as any).self as string) : "genesis"
    return { cards, plan, todos, runId, journalTail: tail }
  })

const readCardsFile = (cardsPath: string): Effect.Effect<ReadonlyArray<SpecCard>, JeslError> =>
  Effect.gen(function* () {
    if (!cardsPath || typeof cardsPath !== "string") {
      return yield* Effect.fail(
        failChannel("derive", "cardsPath", "non-empty cards JSON path", String(cardsPath), "provide the cards file — e.g. jesl/kernels/plan-weaver/fixtures/cards-happy-single.json")
      )
    }
    let raw: string
    try {
      const resolved = Path.isAbsolute(cardsPath) ? cardsPath : Path.resolve(process.cwd(), cardsPath)
      const alt = Path.resolve(Path.dirname(new URL(import.meta.url).pathname), "fixtures", Path.basename(cardsPath))
      const pick = Fs.existsSync(resolved) ? resolved : Fs.existsSync(alt) ? alt : cardsPath
      raw = Fs.readFileSync(pick, "utf-8")
    } catch (e) {
      return yield* Effect.fail(
        failChannel("derive", "cardsPath", "readable cards JSON file", `${cardsPath}: ${String((e as any)?.message ?? e).slice(0, 200)}`, "check the path — the file must exist and be readable")
      )
    }
    let parsed: unknown
    try {
      parsed = JSON.parse(raw)
    } catch (e) {
      return yield* Effect.fail(
        failUnknown("derive", "cards", "parseable cards JSON (array or {cards} object)", `unparseable: ${String((e as any)?.message ?? e).slice(0, 200)}`, "fix the JSON — I-A input is an array or a {cards} envelope")
      )
    }
    const cards = Array.isArray(parsed) ? (parsed as SpecCard[]) : (parsed as any).cards as SpecCard[]
    if (!Array.isArray(cards)) {
      return yield* Effect.fail(
        failUnknown("derive", "cards", "array or {cards} envelope", `shape=${Object.keys((parsed as any) ?? {}).join(",")}`, "wrap the cards in an array or a {cards} object")
      )
    }
    return cards as ReadonlyArray<SpecCard>
  })

export const runPlanWeaver = (
  cardsPath: string,
  opts?: { runId?: string; plan?: string }
): Effect.Effect<PlanWeaverOutput, JeslError, Journal> =>
  Effect.gen(function* () {
    const cards = yield* readCardsFile(cardsPath)
    return yield* deriveWavePlan({ cards, plan: opts?.plan, runId: opts?.runId })
  })

export const PlanWeaverActivity = {
  name: "plan-weaver" as const,
  run: runPlanWeaver
}

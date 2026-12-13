import { describe, it as itOrig, expect } from "@effect/vitest"
const it: any = itOrig
import { Effect } from "effect"
import { mathEvalNode, MathExprService, MathExprLive, type MathExpr } from "../nodes/math-eval"

const PASS_TOK = "PASS"
const mk = (expr: MathExpr, env: Record<string, unknown> = {}) =>
  Effect.gen(function* () {
    const inp = {
      node: { id: "test", type: "math-eval", config: { expr } },
      inbound: {}
    }
    // NO MathExprService provided → the inline fallback path runs (with the new Wave-A cases)
    const result = yield* (mathEvalNode.invoke as any)(inp, {}) as any
    return result
  })

const cast = <A>(eff: Effect.Effect<A, unknown, unknown>) => Effect.runPromise(eff as any)

describe("mpse-ir-ext — Wave A set-algebra + temporal evaluation", () => {

  // ── card ──

  it.effect("card: empty array → 0 (the |∅|=0 axiom)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "card", expr: { _tag: "list", elements: [] } } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(0)
    }))

  it.effect("card: populated array → length", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "card", expr: { _tag: "list", elements: [
        { _tag: "literal", value: 1 }, { _tag: "literal", value: 2 }, { _tag: "literal", value: 3 }
      ] } } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(3)
    }))

  it.effect("card: non-array operand → LOUD FAIL (not silent undefined)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "card", expr: { _tag: "literal", value: "not-an-array" } } as any)
      expect(r.verdict).toBe("FAIL")
      expect(r.evidence.state).toBe("CARD_NON_ARRAY")
    }))

  // ── subset ──

  it.effect("subset: empty set vacuously contained (∅ ⊆ B for all B)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "subset",
        left: { _tag: "list", elements: [] },
        right: { _tag: "list", elements: [{ _tag: "literal", value: 1 }] }
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(true)
    }))

  it.effect("subset: proper containment → true", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "subset",
        left: { _tag: "list", elements: [{ _tag: "literal", value: 1 }] },
        right: { _tag: "list", elements: [{ _tag: "literal", value: 1 }, { _tag: "literal", value: 2 }] }
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(true)
    }))

  it.effect("subset: outsider → false (the scope-creep detection)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "subset",
        left: { _tag: "list", elements: [{ _tag: "literal", value: "injected" }] },
        right: { _tag: "list", elements: [{ _tag: "literal", value: "a" }, { _tag: "literal", value: "b" }] }
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(false)
    }))

  // ── member ──

  it.effect("member: present → true", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "member",
        item: { _tag: "literal", value: "spec.ts" },
        set: { _tag: "list", elements: [{ _tag: "literal", value: "spec.ts" }, { _tag: "literal", value: "code.ts" }] }
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(true)
    }))

  it.effect("member: absent → false (x ∈ ∅ unsatisfiable)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "member",
        item: { _tag: "literal", value: "phantom.ts" },
        set: { _tag: "list", elements: [] }
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(false)
    }))

  // ── sumAggr ──

  it.effect("sum-aggr: empty set → 0 (the monoid identity e=0)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "sumAggr",
        set: { _tag: "list", elements: [] },
        fn: { _tag: "literal", value: 1 },
        elemVar: "x"
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(0)
    }))

  it.effect("sum-aggr: populated fold → Σ f(x)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "sumAggr",
        set: { _tag: "list", elements: [
          { _tag: "literal", value: 10 }, { _tag: "literal", value: 20 }, { _tag: "literal", value: 30 }
        ] },
        fn: { _tag: "var", name: "x" },
        elemVar: "x"
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(60)
    }))

  it.effect("sum-aggr: non-numeric element → LOUD FAIL (the fold requires the numeric monoid)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "sumAggr",
        set: { _tag: "list", elements: [{ _tag: "literal", value: "not-a-number" }] },
        fn: { _tag: "var", name: "x" },
        elemVar: "x"
      } as any)
      expect(r.verdict).toBe("FAIL")
      expect(r.evidence.state).toBe("SUMAGGR_NON_NUMERIC")
    }))

  // ── temporal ──

  it.effect("temporal prev: evaluates the inner expression (batch-context passthrough)", () =>
    Effect.gen(function* () {
      const r = yield* mk({ _tag: "temporal",
        op: "prev",
        expr: { _tag: "literal", value: 42 }
      } as any)
      expect(r.verdict).toBe(PASS_TOK)
      expect(r.outputs.result).toBe(42)
    }))
})

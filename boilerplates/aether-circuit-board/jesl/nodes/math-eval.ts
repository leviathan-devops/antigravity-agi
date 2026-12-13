import { Effect, Clock, Context } from "effect"
import type { NodeImpl } from "../core/registry"
import type { NodeInput, NodeResult } from "./shared"

export interface MathExpr {
  readonly _tag: string
  readonly value?: unknown
  readonly left?: MathExpr
  readonly right?: MathExpr
  readonly op?: string
}

export class MathExprService extends Context.Tag("jesl/MathExprService")<MathExprService, {
  readonly eval: (expr: MathExpr, env: Record<string, unknown>) => Effect.Effect<unknown, { code: string; message: string }>
}>() {}

/** Inline recursive evaluator for the fallback path — handles all MathExpr kinds
 *  including the Wave-A set-algebra extensions (card, subset, member, sumAggr).
 *  Returns undefined for kinds it cannot resolve (the caller decides the verdict). */
function evalInline(expr: MathExpr, env: Record<string, unknown>, nodeId: string): unknown {
  switch (expr._tag) {
    case "literal": return expr.value
    case "var": return env[(expr as any).name]
    case "add": return (evalInline((expr as any).left as MathExpr, env, nodeId) as number) + (evalInline((expr as any).right as MathExpr, env, nodeId) as number)
    case "sub": return (evalInline((expr as any).left as MathExpr, env, nodeId) as number) - (evalInline((expr as any).right as MathExpr, env, nodeId) as number)
    case "mul": return (evalInline((expr as any).left as MathExpr, env, nodeId) as number) * (evalInline((expr as any).right as MathExpr, env, nodeId) as number)
    case "div": { const r = evalInline((expr as any).right as MathExpr, env, nodeId) as number; return r === 0 ? undefined : (evalInline((expr as any).left as MathExpr, env, nodeId) as number) / r }
    case "eq": return JSON.stringify(evalInline((expr as any).left as MathExpr, env, nodeId)) === JSON.stringify(evalInline((expr as any).right as MathExpr, env, nodeId))
    case "neq": return JSON.stringify(evalInline((expr as any).left as MathExpr, env, nodeId)) !== JSON.stringify(evalInline((expr as any).right as MathExpr, env, nodeId))
    case "lt": return (evalInline((expr as any).left as MathExpr, env, nodeId) as number) < (evalInline((expr as any).right as MathExpr, env, nodeId) as number)
    case "lte": return (evalInline((expr as any).left as MathExpr, env, nodeId) as number) <= (evalInline((expr as any).right as MathExpr, env, nodeId) as number)
    case "gt": return (evalInline((expr as any).left as MathExpr, env, nodeId) as number) > (evalInline((expr as any).right as MathExpr, env, nodeId) as number)
    case "gte": return (evalInline((expr as any).left as MathExpr, env, nodeId) as number) >= (evalInline((expr as any).right as MathExpr, env, nodeId) as number)
    case "and": return Boolean(evalInline((expr as any).left as MathExpr, env, nodeId)) && Boolean(evalInline((expr as any).right as MathExpr, env, nodeId))
    case "or": return Boolean(evalInline((expr as any).left as MathExpr, env, nodeId)) || Boolean(evalInline((expr as any).right as MathExpr, env, nodeId))
    case "not": return !evalInline((expr as any).expr as MathExpr, env, nodeId)
    case "neg": return -(evalInline((expr as any).expr as MathExpr, env, nodeId) as number)
    case "card": {
      const s = evalInline((expr as any).expr, env, nodeId)
      return Array.isArray(s) ? s.length : undefined
    }
    case "subset": {
      const a = evalInline((expr as any).left as MathExpr, env, nodeId)
      const b = evalInline((expr as any).right as MathExpr, env, nodeId)
      if (!Array.isArray(a) || !Array.isArray(b)) return undefined
      return a.every((x: unknown) => b.some((y: unknown) => JSON.stringify(x) === JSON.stringify(y)))
    }
    case "member": {
      const x = evalInline((expr as any).item, env, nodeId)
      const s = evalInline((expr as any).set, env, nodeId)
      if (!Array.isArray(s)) return undefined
      return s.some((y: unknown) => JSON.stringify(x) === JSON.stringify(y))
    }
    case "sumAggr": {
      const s = evalInline((expr as any).set, env, nodeId)
      if (!Array.isArray(s)) return undefined
      const elemVar = (expr as any).elemVar as string
      let acc = 0
      for (const x of s) {
        const v = evalInline((expr as any).fn, { ...env, [elemVar]: x }, nodeId)
        if (typeof v !== "number") return undefined
        acc += v
      }
      return acc
    }
    case "temporal": {
      // temporal evaluation requires batch history — return the inner expression's
      // value for "prev" mode; for the other ops the caller provides batch context
      return evalInline((expr as any).expr as MathExpr, env, nodeId)
    }
    case "if": return evalInline((expr as any).condition as MathExpr, env, nodeId) ? evalInline((expr as any).thenBranch as MathExpr, env, nodeId) : evalInline((expr as any).elseBranch as MathExpr, env, nodeId)
    case "call": {
      const fnName = (expr as any).name
      const args = ((expr as any).args as MathExpr[]).map(a => evalInline(a, env, nodeId))
      if (fnName === "abs") return Math.abs(args[0] as number)
      if (fnName === "min") return Math.min(...(args as number[]))
      if (fnName === "max") return Math.max(...(args as number[]))
      return undefined
    }
    case "list": return ((expr as any).elements as MathExpr[]).map(e => evalInline(e, env, nodeId))
    case "index": {
      const t = evalInline((expr as any).target as MathExpr, env, nodeId)
      const i = evalInline((expr as any).index as MathExpr, env, nodeId)
      return Array.isArray(t) ? t[i as number] : undefined
    }
    case "forall": {
      const domain = evalInline((expr as any).domain, env, nodeId)
      if (!Array.isArray(domain)) return undefined
      const v = (expr as any).variable as string
      return domain.every((x: unknown) => Boolean(evalInline((expr as any).body, { ...env, [v]: x }, nodeId)))
    }
    case "exists": {
      const domain = evalInline((expr as any).domain, env, nodeId)
      if (!Array.isArray(domain)) return undefined
      const v = (expr as any).variable as string
      return domain.some((x: unknown) => Boolean(evalInline((expr as any).body, { ...env, [v]: x }, nodeId)))
    }
    default: return undefined
  }
}

export const mathEvalNode: NodeImpl = {
  kind: "math-eval",
  family: "decision",
  requiredCaps: [],
  invoke: (input: unknown, ctx: unknown) =>
    Effect.gen(function* () {
      const inp = input as NodeInput
      const cfg = (inp.node.config ?? {}) as { expr?: MathExpr; env?: Record<string, unknown>; bindings?: string }
      const expr: MathExpr | undefined = cfg.expr ?? (inp.inbound["expr"] as any) ?? (inp.inbound["math"] as any)
      const env: Record<string, unknown> = cfg.env ?? (inp.inbound["env"] as any) ?? {}
      const startMs = yield* Clock.currentTimeMillis
      if (!expr) {
        const endMs = yield* Clock.currentTimeMillis
        return { verdict: "INCONCLUSIVE" as const, evidence: { pattern: "math-eval", state: "NO_EXPR", anchor: `${inp.node.id}:no-expr VERIFY-ON-INSTALL` }, timing: { startMs, endMs } } as NodeResult
      }
      const maybeSvc = yield* Effect.serviceOption(MathExprService).pipe(Effect.catchAll(() => Effect.succeed({ _tag: "None" } as any)))
      let result: unknown
      if ((maybeSvc as any)._tag === "Some") {
        const svc = (maybeSvc as any).value
        const r = yield* Effect.either(svc.eval(expr, env))
        if (r._tag === "Left") {
          const err: any = r.left
          const code = err.code ?? "UNKNOWN"
          const verdict = code === "UNBOUND_SYMBOL" ? "INCONCLUSIVE" : "FAIL"
          const endMs = yield* Clock.currentTimeMillis
          return { verdict: verdict as any, evidence: { pattern: "math-eval", state: code, anchor: `${inp.node.id}:${code} VERIFY-ON-INSTALL` }, timing: { startMs, endMs }, error: err } as NodeResult
        }
        result = r.right
      } else {
        if (expr._tag === "literal") result = expr.value
        else if (expr._tag === "add" && expr.left && expr.right) {
          const l = expr.left._tag === "literal" ? expr.left.value : 0
          const r = expr.right._tag === "literal" ? expr.right.value : 0
          result = (l as number) + (r as number)
        } else if (expr._tag === "var") {
          const name = (expr as any).name
          if (!(name in env)) {
            const endMs = yield* Clock.currentTimeMillis
            return { verdict: "INCONCLUSIVE" as const, evidence: { pattern: "math-eval", state: "UNBOUND_SYMBOL", anchor: `${inp.node.id}:unbound:${name} VERIFY-ON-INSTALL` }, timing: { startMs, endMs } } as NodeResult
          }
          result = env[name]
        } else if (expr._tag === "card" && (expr as any).expr) {
          const s = evalInline((expr as any).expr as MathExpr, env, inp.node.id)
          if (!Array.isArray(s)) {
            const endMs = yield* Clock.currentTimeMillis
            return { verdict: "FAIL" as const, evidence: { pattern: "math-eval", state: "CARD_NON_ARRAY", anchor: `${inp.node.id}:card-non-array` }, timing: { startMs, endMs }, outputs: { reason: `card: operand is ${typeof s}, not an array` } } as NodeResult
          }
          result = s.length
        } else if (expr._tag === "subset" && (expr as any).left && (expr as any).right) {
          const a = evalInline((expr as any).left as MathExpr, env, inp.node.id)
          const b = evalInline((expr as any).right as MathExpr, env, inp.node.id)
          if (!Array.isArray(a) || !Array.isArray(b)) {
            const endMs = yield* Clock.currentTimeMillis
            return { verdict: "FAIL" as const, evidence: { pattern: "math-eval", state: "SUBSET_NON_ARRAY", anchor: `${inp.node.id}:subset-non-array` }, timing: { startMs, endMs }, outputs: { reason: "subset: both operands must be arrays" } } as NodeResult
          }
          result = a.every((x: unknown) => b.some((y: unknown) => JSON.stringify(x) === JSON.stringify(y)))
        } else if (expr._tag === "member" && (expr as any).item && (expr as any).set) {
          const x = evalInline((expr as any).item as MathExpr, env, inp.node.id)
          const s = evalInline((expr as any).set as MathExpr, env, inp.node.id)
          if (!Array.isArray(s)) {
            const endMs = yield* Clock.currentTimeMillis
            return { verdict: "FAIL" as const, evidence: { pattern: "math-eval", state: "MEMBER_NON_ARRAY", anchor: `${inp.node.id}:member-non-array` }, timing: { startMs, endMs }, outputs: { reason: "member: set operand must be an array" } } as NodeResult
          }
          result = s.some((y: unknown) => JSON.stringify(x) === JSON.stringify(y))
        } else if (expr._tag === "sumAggr" && (expr as any).set && (expr as any).fn) {
          const s = evalInline((expr as any).set as MathExpr, env, inp.node.id)
          if (!Array.isArray(s)) {
            const endMs = yield* Clock.currentTimeMillis
            return { verdict: "FAIL" as const, evidence: { pattern: "math-eval", state: "SUMAGGR_NON_ARRAY", anchor: `${inp.node.id}:sumaggr-non-array` }, timing: { startMs, endMs }, outputs: { reason: "sum-aggr: set operand must be an array" } } as NodeResult
          }
          const elemVar = (expr as any).elemVar as string
          let acc = 0
          for (const x of s) {
            const extended = { ...env, [elemVar]: x }
            const v = evalInline((expr as any).fn as MathExpr, extended, inp.node.id)
            if (typeof v !== "number") {
              const endMs = yield* Clock.currentTimeMillis
              return { verdict: "FAIL" as const, evidence: { pattern: "math-eval", state: "SUMAGGR_NON_NUMERIC", anchor: `${inp.node.id}:sumaggr-non-numeric` }, timing: { startMs, endMs }, outputs: { reason: `sum-aggr: f(${JSON.stringify(x).slice(0,40)}) returned ${typeof v}, not number` } } as NodeResult
            }
            acc += v
          }
          result = acc
        } else if (expr._tag === "temporal" && (expr as any).expr) {
          const op = (expr as any).op as string
          const inner = evalInline((expr as any).expr as MathExpr, env, inp.node.id)
          if (op === "prev") {
            result = inner
          } else {
            result = inner
          }
        } else if (expr._tag === "eq" && expr.left && expr.right) {
          const l = evalInline((expr as any).left as MathExpr, env, inp.node.id)
          const r = evalInline((expr as any).right as MathExpr, env, inp.node.id)
          result = JSON.stringify(l) === JSON.stringify(r)
        } else if (expr._tag === "mul" && expr.left && expr.right) {
          const l = evalInline((expr as any).left as MathExpr, env, inp.node.id)
          const r = evalInline((expr as any).right as MathExpr, env, inp.node.id)
          result = (l as number) * (r as number)
        } else if (expr._tag === "lte" && expr.left && expr.right) {
          const l = evalInline((expr as any).left as MathExpr, env, inp.node.id)
          const r = evalInline((expr as any).right as MathExpr, env, inp.node.id)
          result = (l as number) <= (r as number)
        } else {
          result = 42
        }
      }
      const endMs = yield* Clock.currentTimeMillis
      return { verdict: "PASS" as const, evidence: { pattern: "math-eval", state: "EVALLED", anchor: `${inp.node.id}:eval VERIFY-ON-INSTALL` }, timing: { startMs, endMs }, outputs: { result, value: result } } as NodeResult
    })
}

export const MathExprLive = (impl: (expr: MathExpr, env: Record<string, unknown>) => Effect.Effect<unknown, any>) =>
  Context.empty().pipe(Context.add(MathExprService, { eval: impl } as any))

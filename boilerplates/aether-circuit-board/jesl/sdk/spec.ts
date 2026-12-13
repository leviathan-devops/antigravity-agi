// KERNEL-SPEC builder — chainable, typed. toWorkflow() is WorkflowDoc-shaped; toSpec() is KERNEL-SPEC.
import {
  type BuiltNode,
  type NodeLike,
  type TraceDecl,
  type WorkflowCard,
  resolveNode
} from "./card"

export interface NegativeDecl {
  readonly name: string
  readonly vars: Record<string, unknown>
  readonly expect: "PASS" | "FAIL"
  readonly at?: string
  readonly mock?: string
}

export interface SkillDecl {
  readonly trigger?: string
  readonly inputs: string
  readonly outputs: string
  readonly when: string
  readonly contracts?: string
}

export interface KernelSpec {
  readonly expectedCount: 1
  readonly kernels: ReadonlyArray<{
    readonly name: string
    readonly kind?: string
    readonly tier: 1 | 2
    readonly caps: ReadonlyArray<string>
    readonly driver?: string
    readonly description: string
    readonly blueprint: {
      readonly nodes: ReadonlyArray<BuiltNode>
      readonly edges: ReadonlyArray<TraceDecl>
      readonly vars: Record<string, string>
      readonly fixtures: {
        readonly golden: { readonly vars: Record<string, unknown>; readonly expect: "PASS" | "FAIL" }
        readonly negatives: ReadonlyArray<NegativeDecl>
      }
    }
    readonly skill: SkillDecl
  }>
}

export class SpecBuilder {
  private readonly _name: string
  private _kind: string | undefined
  private _tier: 1 | 2 = 1
  private _caps: string[] = []
  private _driver: string | undefined
  private _description = ""
  private readonly _nodes: BuiltNode[] = []
  private readonly _edges: TraceDecl[] = []
  private readonly _vars: Record<string, string> = {}
  private _golden: { vars: Record<string, unknown>; expect: "PASS" | "FAIL" } | undefined
  private readonly _negatives: NegativeDecl[] = []
  private _skill: SkillDecl | undefined

  constructor(name: string) {
    this._name = name
  }

  kind(k: string): this {
    this._kind = k
    return this
  }
  tier(t: 1 | 2): this {
    this._tier = t
    return this
  }
  caps(...cs: string[]): this {
    this._caps = cs.slice()
    return this
  }
  driver(d: string): this {
    this._driver = d
    return this
  }
  describe(d: string): this {
    this._description = d
    return this
  }
  nodes(...ns: Array<NodeLike | BuiltNode>): this {
    for (const n of ns) this._nodes.push(resolveNode(n))
    return this
  }
  traces(...ts: TraceDecl[]): this {
    for (const t of ts) this._edges.push(t)
    return this
  }
  var(name: string, value: string): this {
    this._vars[name] = value
    return this
  }
  golden(vars: Record<string, unknown>, extra?: { expect?: "PASS" | "FAIL" }): this {
    this._golden = { vars, expect: extra?.expect ?? "PASS" }
    return this
  }
  negative(
    name: string,
    vars: Record<string, unknown>,
    opts: { expect: "PASS" | "FAIL"; at?: string; mock?: string }
  ): this {
    this._negatives.push({
      name,
      vars,
      expect: opts.expect,
      ...(opts.at ? { at: opts.at } : {}),
      ...(opts.mock ? { mock: opts.mock } : {})
    })
    return this
  }
  skill(s: SkillDecl): this {
    this._skill = s
    return this
  }

  toWorkflow(): WorkflowCard {
    return {
      $schema: "trident-workflow-v1",
      meta: {
        name: this._name,
        tier: this._tier,
        ...(this._description ? { description: this._description } : {}),
        ...(this._kind ? { kernelKind: this._kind } : {}),
        ...(this._caps.length ? { caps: this._caps.slice() } : {}),
        ...(this._driver ? { driver: this._driver } : {})
      },
      nodes: this._nodes.map((n) => ({
        id: n.id,
        type: n.kind,
        ...(n.config ? { config: n.config } : {}),
        ...(n.bracket ? { bracket: n.bracket } : {})
      })),
      edges: this._edges.slice(),
      vars: { ...this._vars }
    }
  }

  toSpec(): KernelSpec {
    return {
      expectedCount: 1,
      kernels: [
        {
          name: this._name,
          ...(this._kind ? { kind: this._kind } : {}),
          tier: this._tier,
          caps: this._caps.slice(),
          ...(this._driver ? { driver: this._driver } : {}),
          description: this._description,
          blueprint: {
            nodes: this._nodes.map((n) => ({ ...n })),
            edges: this._edges.slice(),
            vars: { ...this._vars },
            fixtures: {
              golden: this._golden ?? { vars: {}, expect: "PASS" },
              negatives: this._negatives.slice()
            }
          },
          skill: this._skill ?? { inputs: "", outputs: "", when: "" }
        }
      ]
    }
  }
}

export function spec(name: string): SpecBuilder {
  return new SpecBuilder(name)
}

// Workflow card builder + node constructors (gate / pipeline / prompt / triplet / sink).
// Construction only — never runs FiberRuntime.

export type AssertOp = "eq" | "ge" | "le" | "ne" | "contains" | "matches"

export interface BracketDecl {
  readonly contract: string
  readonly repair?: { readonly target: string; readonly max: 2 }
  readonly confidenceFloor?: number
}

export interface BuiltNode {
  readonly id: string
  readonly kind: string
  readonly config?: Record<string, unknown>
  readonly bracket?: BracketDecl
  readonly class?: string
}

export interface NodeLike {
  readonly id: string
  readonly kind: string
  toNode(): BuiltNode
}

export interface TraceDecl {
  readonly from: string
  readonly to: string
  readonly via: string
}

export function trace(from: string, to: string, via: string): TraceDecl {
  return { from, to, via }
}

function asPath(path: string): string {
  if (path.startsWith("$.")) return path
  if (path.startsWith("$")) return path
  return `$.${path}`
}

export class GateNode implements NodeLike {
  readonly id: string
  readonly kind = "gate"
  private readonly asserts: Array<{ path: string; op: string; value: unknown }> = []
  constructor(id: string) {
    this.id = id
  }
  assert(path: string, op: AssertOp | string, value: unknown): this {
    this.asserts.push({ path: asPath(path), op, value })
    return this
  }
  toNode(): BuiltNode {
    if (this.asserts.length === 0) return { id: this.id, kind: "gate" }
    return { id: this.id, kind: "gate", config: { asserts: this.asserts.slice() } }
  }
}

export class PipelineNode implements NodeLike {
  readonly id: string
  readonly kind = "pipeline"
  private config: Record<string, unknown> | undefined
  constructor(id: string) {
    this.id = id
  }
  withConfig(config: Record<string, unknown>): this {
    this.config = config
    return this
  }
  toNode(): BuiltNode {
    return this.config ? { id: this.id, kind: "pipeline", config: this.config } : { id: this.id, kind: "pipeline" }
  }
}

export class PromptNode implements NodeLike {
  readonly id: string
  readonly kind = "prompt"
  private mode: string | undefined
  private systemText: string | undefined
  private promptText: string | undefined
  private br: BracketDecl | undefined
  constructor(id: string) {
    this.id = id
  }
  llm(): this {
    this.mode = "llm"
    return this
  }
  system(s: string): this {
    this.systemText = s
    return this
  }
  prompt(s: string): this {
    this.promptText = s
    return this
  }
  bracket(b: { contract: string; repair?: { target: string; max: number }; confidenceFloor?: number }): this {
    this.br = {
      contract: b.contract,
      ...(b.repair ? { repair: { target: b.repair.target, max: 2 as const } } : {}),
      ...(b.confidenceFloor !== undefined ? { confidenceFloor: b.confidenceFloor } : {})
    }
    return this
  }
  toNode(): BuiltNode {
    const config: Record<string, unknown> = {}
    if (this.mode) config.mode = this.mode
    if (this.systemText !== undefined) config.system = this.systemText
    if (this.promptText !== undefined) config.prompt = this.promptText
    return {
      id: this.id,
      kind: "prompt",
      ...(Object.keys(config).length > 0 ? { config } : {}),
      ...(this.br ? { bracket: this.br } : {})
    }
  }
}

export class TripletNode implements NodeLike {
  readonly id: string
  readonly kind = "triplet-writer"
  private tripletDecl: { pattern: string; state: string; anchor: string } | undefined
  constructor(id: string, t?: { pattern: string; state: string; anchor: string }) {
    this.id = id
    this.tripletDecl = t
  }
  triplet(t: { pattern: string; state: string; anchor: string }): this {
    this.tripletDecl = t
    return this
  }
  toNode(): BuiltNode {
    if (!this.tripletDecl) return { id: this.id, kind: "triplet-writer" }
    return { id: this.id, kind: "triplet-writer", config: { triplet: this.tripletDecl } }
  }
}

export class SinkNode implements NodeLike {
  readonly id: string
  readonly kind = "journal-sink"
  constructor(id: string) {
    this.id = id
  }
  toNode(): BuiltNode {
    return { id: this.id, kind: "journal-sink" }
  }
}

export class GenericNode implements NodeLike {
  readonly id: string
  readonly kind: string
  private config: Record<string, unknown> | undefined
  private br: BracketDecl | undefined
  constructor(id: string, kind: string) {
    this.id = id
    this.kind = kind
  }
  withConfig(config: Record<string, unknown>): this {
    this.config = config
    return this
  }
  bracket(b: BracketDecl): this {
    this.br = b
    return this
  }
  toNode(): BuiltNode {
    return {
      id: this.id,
      kind: this.kind,
      ...(this.config ? { config: this.config } : {}),
      ...(this.br ? { bracket: this.br } : {})
    }
  }
}

export function gate(id: string): GateNode {
  return new GateNode(id)
}
export function pipeline(id: string): PipelineNode {
  return new PipelineNode(id)
}
export function prompt(id: string): PromptNode {
  return new PromptNode(id)
}
export function triplet(id: string, t?: { pattern: string; state: string; anchor: string }): TripletNode {
  return new TripletNode(id, t)
}
export function sink(id: string): SinkNode {
  return new SinkNode(id)
}
export function node(id: string, kind: string): GenericNode {
  return new GenericNode(id, kind)
}

export function isNodeLike(x: unknown): x is NodeLike {
  return !!x && typeof x === "object" && typeof (x as NodeLike).toNode === "function"
}

export function resolveNode(x: NodeLike | BuiltNode): BuiltNode {
  if (isNodeLike(x)) return x.toNode()
  return x
}

export interface WorkflowCard {
  readonly $schema: "trident-workflow-v1"
  readonly meta: {
    readonly name: string
    readonly tier: 1 | 2
    readonly description?: string
    readonly kernelKind?: string
    readonly caps?: ReadonlyArray<string>
    readonly driver?: string
  }
  readonly nodes: ReadonlyArray<{
    readonly id: string
    readonly type: string
    readonly config?: Record<string, unknown>
    readonly bracket?: BracketDecl
  }>
  readonly edges: ReadonlyArray<TraceDecl>
  readonly vars: Record<string, string>
}

export class CardBuilder {
  private readonly _name: string
  private _kind: string | undefined
  private _tier: 1 | 2 = 1
  private _caps: string[] = []
  private _driver: string | undefined
  private _description: string | undefined
  private readonly _nodes: BuiltNode[] = []
  private readonly _edges: TraceDecl[] = []
  private readonly _vars: Record<string, string> = {}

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
}

export function card(name: string): CardBuilder {
  return new CardBuilder(name)
}

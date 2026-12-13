// Netlist / ERC for a WorkflowDoc-shaped card. Ground is always journal:genesis.
import { familyOf, capsOf, isGenerationKind } from "./kinds"

export const FOOTPRINT: Readonly<Record<string, string>> = {
  gate: "GATE-SOT23",
  pipeline: "R-0805",
  prompt: "IC-GEN-QFN",
  "triplet-writer": "TP-PROBE",
  "journal-sink": "PAD-GND"
}

export function footprintOf(kind: string): string {
  return FOOTPRINT[kind] ?? `FP-${kind.toUpperCase()}`
}

export interface NetlistComponent {
  readonly id: string
  readonly kind: string
  readonly family: string
  readonly footprint: string
  readonly pins: ReadonlyArray<string>
}

export interface NetlistNet {
  readonly name: string
  readonly from: string
  readonly to: string
}

export interface NetlistErc {
  readonly openPins: ReadonlyArray<string>
  readonly cycles: ReadonlyArray<string>
  readonly unpowered: ReadonlyArray<string>
}

export interface Netlist {
  readonly schema: "jesl-netlist-v1"
  readonly name: string
  readonly kind: string
  readonly tier: 1 | 2
  readonly rails: ReadonlyArray<string>
  readonly ground: "journal:genesis"
  readonly driver: string
  readonly components: ReadonlyArray<NetlistComponent>
  readonly nets: ReadonlyArray<NetlistNet>
  readonly erc: NetlistErc
}

export interface WorkflowView {
  readonly name: string
  readonly kind: string
  readonly tier: 1 | 2
  readonly caps: ReadonlyArray<string>
  readonly driver: string
  readonly nodes: ReadonlyArray<{ id: string; kind: string }>
  readonly edges: ReadonlyArray<{ from: string; to: string; via: string }>
}

export function viewWorkflow(input: unknown): WorkflowView {
  const obj = (typeof input === "string" ? JSON.parse(input) : input) as Record<string, unknown> | null
  if (!obj || typeof obj !== "object") {
    return { name: "unknown", kind: "tier1-machine", tier: 1, caps: [], driver: "cli", nodes: [], edges: [] }
  }
  if (Array.isArray(obj["kernels"]) && (obj["kernels"] as unknown[])[0]) {
    const k = (obj["kernels"] as Array<Record<string, unknown>>)[0]!
    const bp = (k["blueprint"] as Record<string, unknown> | undefined) ?? k
    const nodes = ((bp["nodes"] as Array<Record<string, unknown>> | undefined) ?? []).map((n) => ({
      id: String(n["id"] ?? ""),
      kind: String(n["kind"] ?? n["type"] ?? "")
    }))
    const edges = ((bp["edges"] as Array<Record<string, unknown>> | undefined) ?? []).map((e) => ({
      from: String(e["from"] ?? ""),
      to: String(e["to"] ?? ""),
      via: String(e["via"] ?? "")
    }))
    return {
      name: String(k["name"] ?? bp["name"] ?? "kernel"),
      kind: String(k["kind"] ?? "tier1-machine"),
      tier: (k["tier"] === 2 ? 2 : 1),
      caps: Array.isArray(k["caps"]) ? (k["caps"] as string[]) : [],
      driver: String(k["driver"] ?? "cli"),
      nodes,
      edges
    }
  }
  const meta = (obj["meta"] as Record<string, unknown> | undefined) ?? {}
  const nodes = ((obj["nodes"] as Array<Record<string, unknown>> | undefined) ?? []).map((n) => ({
    id: String(n["id"] ?? ""),
    kind: String(n["type"] ?? n["kind"] ?? "")
  }))
  const edges = ((obj["edges"] as Array<Record<string, unknown>> | undefined) ?? []).map((e) => ({
    from: String(e["from"] ?? ""),
    to: String(e["to"] ?? ""),
    via: String(e["via"] ?? "")
  }))
  return {
    name: String(meta["name"] ?? obj["name"] ?? "workflow"),
    kind: String(meta["kernelKind"] ?? obj["kind"] ?? "tier1-machine"),
    tier: meta["tier"] === 2 || obj["tier"] === 2 ? 2 : 1,
    caps: Array.isArray(meta["caps"]) ? (meta["caps"] as string[]) : Array.isArray(obj["caps"]) ? (obj["caps"] as string[]) : [],
    driver: String(meta["driver"] ?? obj["driver"] ?? "cli"),
    nodes,
    edges
  }
}

function cycleIds(nodes: ReadonlyArray<{ id: string }>, edges: ReadonlyArray<{ from: string; to: string }>): string[] {
  const indeg = new Map<string, number>()
  const adj = new Map<string, string[]>()
  for (const n of nodes) {
    indeg.set(n.id, 0)
    adj.set(n.id, [])
  }
  for (const e of edges) {
    adj.get(e.from)?.push(e.to)
    indeg.set(e.to, (indeg.get(e.to) ?? 0) + 1)
  }
  const queue = nodes.filter((n) => (indeg.get(n.id) ?? 0) === 0).map((n) => n.id)
  const seen = new Set<string>(queue)
  let qi = 0
  while (qi < queue.length) {
    const u = queue[qi++]!
    for (const v of adj.get(u) ?? []) {
      const d = (indeg.get(v) ?? 0) - 1
      indeg.set(v, d)
      if (d === 0 && !seen.has(v)) {
        seen.add(v)
        queue.push(v)
      }
    }
  }
  return nodes.filter((n) => !seen.has(n.id)).map((n) => n.id)
}

export function netlist(workflow: unknown): Netlist {
  const wf = viewWorkflow(workflow)
  const rails = wf.caps
  const components: NetlistComponent[] = wf.nodes.map((n) => ({
    id: n.id,
    kind: n.kind,
    family: familyOf(n.kind) ?? (isGenerationKind(n.kind) ? "generation" : "deterministic"),
    footprint: footprintOf(n.kind),
    pins: [
      ...wf.edges.filter((e) => e.to === n.id).map((e) => `in:${e.via}`),
      ...wf.edges.filter((e) => e.from === n.id).map((e) => `out:${e.via}`)
    ]
  }))
  const nets: NetlistNet[] = wf.edges.map((e) => ({ name: e.via, from: e.from, to: e.to }))

  const connected = new Set<string>()
  for (const e of wf.edges) {
    connected.add(e.from)
    connected.add(e.to)
  }
  const openPins: string[] = []
  for (const n of wf.nodes) {
    if (!connected.has(n.id)) openPins.push(n.id)
  }
  const cycles = cycleIds(wf.nodes, wf.edges)
  const railSet = new Set(rails)
  const unpowered: string[] = []
  for (const n of wf.nodes) {
    const need = capsOf(n.kind)
    for (const c of need) {
      if (!railSet.has(c)) {
        unpowered.push(n.id)
        break
      }
    }
  }

  return {
    schema: "jesl-netlist-v1",
    name: wf.name,
    kind: wf.kind,
    tier: wf.tier,
    rails,
    ground: "journal:genesis",
    driver: wf.driver,
    components,
    nets,
    erc: { openPins, cycles, unpowered }
  }
}

// JESL language server for cards (workflow.json / KERNEL-SPEC). In-process API.
import { JESL_TOKENS } from "../core/errors"
import { ALL_KINDS, GENERATION_KINDS, LEGAL_CAPS, capsOf, familyOf, isGenerationKind, isKnownKind } from "./kinds"
import { footprintOf } from "./circuit"

export type DiagnosticSeverity = "Error" | "Warning" | "Info"

export interface Diagnostic {
  readonly severity: DiagnosticSeverity
  readonly code: string
  readonly node: string
  readonly field: string
  readonly message: string
  readonly expected: string
  readonly actual: string
  readonly remedy: string
  readonly offset?: number
  readonly length?: number
}

export interface CompletionItem {
  readonly label: string
  readonly kind?: string
  readonly detail?: string
  readonly insertText?: string
}

export interface Hover {
  readonly title: string
  readonly body: string
}

interface ExtractedNode {
  readonly id: string
  readonly kind: string
  readonly bracket?: { contract?: string }
  readonly class?: string
}

interface Extracted {
  readonly isSpec: boolean
  readonly name: string
  readonly tier: 1 | 2
  readonly caps: ReadonlyArray<string>
  readonly driver?: string
  readonly kind?: string
  readonly schema?: string
  readonly nodes: ReadonlyArray<ExtractedNode>
  readonly edges: ReadonlyArray<{ from: string; to: string; via: string }>
  readonly fixtures?: unknown
  readonly description?: string
}

function loc(text: string, needle: string): { offset?: number; length?: number } {
  if (!needle) return {}
  const i = text.indexOf(needle)
  if (i < 0) return {}
  return { offset: i, length: needle.length }
}

function diag(
  text: string,
  partial: Omit<Diagnostic, "offset" | "length"> & { needle?: string }
): Diagnostic {
  const found = partial.needle ? loc(text, partial.needle) : {}
  const { needle: _n, ...rest } = partial as typeof partial & { needle?: string }
  return { ...rest, ...found }
}

function isKernelSpec(obj: Record<string, unknown>): boolean {
  if (Array.isArray(obj["kernels"])) return true
  if (obj["blueprint"] && typeof obj["blueprint"] === "object") return true
  const nodes = obj["nodes"]
  if (Array.isArray(nodes) && nodes[0] && typeof nodes[0] === "object") {
    const n0 = nodes[0] as Record<string, unknown>
    if ("kind" in n0 && !("$schema" in obj)) return true
  }
  return false
}

function extract(obj: Record<string, unknown>): Extracted {
  if (Array.isArray(obj["kernels"]) && (obj["kernels"] as unknown[])[0]) {
    const k = (obj["kernels"] as Array<Record<string, unknown>>)[0]!
    const bp = ((k["blueprint"] as Record<string, unknown> | undefined) ?? k) as Record<string, unknown>
    const nodes = ((bp["nodes"] as Array<Record<string, unknown>> | undefined) ?? []).map((n) => ({
      id: String(n["id"] ?? ""),
      kind: String(n["kind"] ?? n["type"] ?? ""),
      bracket: n["bracket"] as { contract?: string } | undefined,
      class: n["class"] as string | undefined
    }))
    const edges = ((bp["edges"] as Array<Record<string, unknown>> | undefined) ?? []).map((e) => ({
      from: String(e["from"] ?? ""),
      to: String(e["to"] ?? ""),
      via: String(e["via"] ?? "")
    }))
    return {
      isSpec: true,
      name: String(k["name"] ?? bp["name"] ?? ""),
      tier: k["tier"] === 2 || bp["tier"] === 2 ? 2 : 1,
      caps: Array.isArray(k["caps"]) ? (k["caps"] as string[]) : Array.isArray(bp["caps"]) ? (bp["caps"] as string[]) : [],
      driver: (k["driver"] as string | undefined) ?? (bp["driver"] as string | undefined),
      kind: (k["kind"] as string | undefined) ?? (bp["kind"] as string | undefined),
      schema: obj["$schema"] as string | undefined,
      nodes,
      edges,
      fixtures: bp["fixtures"] ?? k["fixtures"],
      description: (k["description"] as string | undefined) ?? (bp["description"] as string | undefined)
    }
  }
  if (obj["blueprint"] && typeof obj["blueprint"] === "object") {
    const bp = obj["blueprint"] as Record<string, unknown>
    const nodes = ((bp["nodes"] as Array<Record<string, unknown>> | undefined) ?? []).map((n) => ({
      id: String(n["id"] ?? ""),
      kind: String(n["kind"] ?? n["type"] ?? ""),
      bracket: n["bracket"] as { contract?: string } | undefined,
      class: n["class"] as string | undefined
    }))
    const edges = ((bp["edges"] as Array<Record<string, unknown>> | undefined) ?? []).map((e) => ({
      from: String(e["from"] ?? ""),
      to: String(e["to"] ?? ""),
      via: String(e["via"] ?? "")
    }))
    return {
      isSpec: true,
      name: String(obj["name"] ?? bp["name"] ?? ""),
      tier: obj["tier"] === 2 || bp["tier"] === 2 ? 2 : 1,
      caps: Array.isArray(obj["caps"]) ? (obj["caps"] as string[]) : [],
      driver: obj["driver"] as string | undefined,
      kind: obj["kind"] as string | undefined,
      schema: obj["$schema"] as string | undefined,
      nodes,
      edges,
      fixtures: bp["fixtures"] ?? obj["fixtures"],
      description: obj["description"] as string | undefined
    }
  }
  const meta = (obj["meta"] as Record<string, unknown> | undefined) ?? {}
  const nodes = ((obj["nodes"] as Array<Record<string, unknown>> | undefined) ?? []).map((n) => ({
    id: String(n["id"] ?? ""),
    kind: String(n["type"] ?? n["kind"] ?? ""),
    bracket: n["bracket"] as { contract?: string } | undefined,
    class: n["class"] as string | undefined
  }))
  const edges = ((obj["edges"] as Array<Record<string, unknown>> | undefined) ?? []).map((e) => ({
    from: String(e["from"] ?? ""),
    to: String(e["to"] ?? ""),
    via: String(e["via"] ?? "")
  }))
  return {
    isSpec: false,
    name: String(meta["name"] ?? obj["name"] ?? "workflow"),
    tier: meta["tier"] === 2 || obj["tier"] === 2 ? 2 : 1,
    caps: Array.isArray(meta["caps"]) ? (meta["caps"] as string[]) : Array.isArray(obj["caps"]) ? (obj["caps"] as string[]) : [],
    driver: (meta["driver"] as string | undefined) ?? (obj["driver"] as string | undefined),
    kind: (meta["kernelKind"] as string | undefined) ?? (obj["kind"] as string | undefined),
    schema: obj["$schema"] as string | undefined,
    nodes,
    edges,
    fixtures: obj["fixtures"],
    description: meta["description"] as string | undefined
  }
}

function hasGolden(fixtures: unknown): boolean {
  if (!fixtures || typeof fixtures !== "object") return false
  const fx = fixtures as Record<string, unknown>
  if (fx["golden"] && typeof fx["golden"] === "object") return true
  return false
}

function cycleNodes(nodes: ReadonlyArray<ExtractedNode>, edges: ReadonlyArray<{ from: string; to: string }>): string[] {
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
  const order: string[] = []
  let qi = 0
  while (qi < queue.length) {
    const u = queue[qi++]!
    order.push(u)
    for (const v of adj.get(u) ?? []) {
      const d = (indeg.get(v) ?? 0) - 1
      indeg.set(v, d)
      if (d === 0) queue.push(v)
    }
  }
  if (order.length < nodes.length) {
    return nodes.filter((n) => (indeg.get(n.id) ?? 0) > 0).map((n) => n.id)
  }
  return []
}

export function diagnose(text: string): Diagnostic[] {
  const src = typeof text === "string" ? text : JSON.stringify(text)
  const out: Diagnostic[] = []
  let obj: Record<string, unknown>
  try {
    obj = JSON.parse(src) as Record<string, unknown>
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : String(e)
    out.push({
      severity: "Error",
      code: JESL_TOKENS.UNKNOWN_NODE,
      node: "workflow",
      field: "json",
      message: `bad JSON: ${msg}`,
      expected: "valid JSON object",
      actual: msg,
      remedy: "fix JSON syntax",
      offset: 0,
      length: Math.min(src.length, 1)
    })
    return out
  }
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
    out.push({
      severity: "Error",
      code: JESL_TOKENS.UNKNOWN_NODE,
      node: "workflow",
      field: "json",
      message: "document must be a JSON object",
      expected: "object",
      actual: Array.isArray(obj) ? "array" : String(obj),
      remedy: "wrap the document in an object"
    })
    return out
  }

  const spec = isKernelSpec(obj)
  const x = extract(obj)

  if (!spec && x.schema !== "trident-workflow-v1") {
    out.push(diag(src, {
      severity: "Error",
      code: JESL_TOKENS.UNKNOWN_NODE,
      node: x.name || "workflow",
      field: "$schema",
      message: "missing or invalid $schema",
      expected: "trident-workflow-v1",
      actual: String(x.schema ?? "absent"),
      remedy: "set $schema to 'trident-workflow-v1'",
      needle: "$schema"
    }))
  }

  const seen = new Set<string>()
  for (const n of x.nodes) {
    if (seen.has(n.id)) {
      out.push(diag(src, {
        severity: "Error",
        code: spec ? "BLUEPRINT_NODE_ID_DUPLICATE" : JESL_TOKENS.UNKNOWN_NODE,
        node: n.id,
        field: "nodes[id]",
        message: `duplicate id '${n.id}'`,
        expected: "unique node ids",
        actual: `duplicate id '${n.id}'`,
        remedy: "rename the duplicate node id",
        needle: n.id
      }))
    }
    seen.add(n.id)
    if (!isKnownKind(n.kind) && !isGenerationKind(n.kind)) {
      out.push(diag(src, {
        severity: "Error",
        code: spec ? "BLUEPRINT_NODE_KIND_UNKNOWN" : JESL_TOKENS.UNKNOWN_NODE,
        node: n.id,
        field: spec ? "kind" : "type",
        message: `unknown kind '${n.kind}'`,
        expected: "one of registry kinds (ALL_KINDS)",
        actual: n.kind,
        remedy: "fix the typo or append the kind to the registry (append-only)",
        needle: n.kind
      }))
    }
  }

  const ids = new Set(x.nodes.map((n) => n.id))
  for (const e of x.edges) {
    if (!ids.has(e.from)) {
      out.push(diag(src, {
        severity: "Error",
        code: spec ? "BLUEPRINT_EDGE_FROM_UNKNOWN" : JESL_TOKENS.UNKNOWN_NODE,
        node: e.from,
        field: "edges[from]",
        message: `edge.from '${e.from}' is not a node`,
        expected: "existing node id",
        actual: e.from,
        remedy: "fix the edge endpoint to a real node id",
        needle: e.from
      }))
    }
    if (!ids.has(e.to)) {
      out.push(diag(src, {
        severity: "Error",
        code: spec ? "BLUEPRINT_EDGE_TO_UNKNOWN" : JESL_TOKENS.UNKNOWN_NODE,
        node: e.to,
        field: "edges[to]",
        message: `edge.to '${e.to}' is not a node`,
        expected: "existing node id",
        actual: e.to,
        remedy: "fix the edge endpoint to a real node id",
        needle: e.to
      }))
    }
  }

  const cyc = cycleNodes(x.nodes, x.edges)
  if (cyc.length > 0) {
    const path = cyc.join("→")
    out.push(diag(src, {
      severity: "Error",
      code: JESL_TOKENS.CYCLE,
      node: cyc[0] ?? x.nodes[0]?.id ?? "workflow",
      field: "edges",
      message: `cycle through [${path}]`,
      expected: "acyclic channel graph",
      actual: `cycle through [${path}]`,
      remedy: "break the cycle with a gate, or re-arm via event-reactivate",
      needle: cyc[0]
    }))
  }

  for (const n of x.nodes) {
    const isGen = isGenerationKind(n.kind) || n.class === "generation" || GENERATION_KINDS.includes(n.kind)
    if (isGen && x.tier === 1) {
      out.push(diag(src, {
        severity: "Error",
        code: JESL_TOKENS.TIER_VIOLATION,
        node: n.id,
        field: "meta.tier",
        message: `tier 1 with generation node ${n.id}`,
        expected: "tier 2 (bracketed generation) or tier 1 with no generation nodes",
        actual: `tier 1 with generation node ${n.id} (type=${n.kind})`,
        remedy: "raise meta.tier to 2 or replace the generator with a deterministic kind",
        needle: n.id
      }))
    }
    if (isGen && x.tier === 2) {
      const hasBracket = n.bracket != null && typeof n.bracket.contract === "string"
      if (!hasBracket) {
        out.push(diag(src, {
          severity: "Error",
          code: spec ? "BLUEPRINT_BRACKET_MISSING" : JESL_TOKENS.UNBRACKETED_GENERATION,
          node: n.id,
          field: "bracket",
          message: `unbracketed generation on ${n.id}`,
          expected: "{contract, repair≤2, confidenceFloor}",
          actual: "absent",
          remedy: "declare bracket.contract (output schema) — generation is never unbracketed",
          needle: n.id
        }))
      }
    }
  }

  const hasLlm = x.caps.includes("Llm")
  if (hasLlm && (!x.driver || x.driver.trim().length === 0)) {
    out.push(diag(src, {
      severity: "Error",
      code: spec ? "DRIVER_MISSING_WHEN_LLM" : JESL_TOKENS.CAP_UNBOUND,
      node: x.name || "workflow",
      field: "driver",
      message: "Llm cap bound without a driver",
      expected: "driver when Llm ∈ caps",
      actual: "absent",
      remedy: "declare driver (e.g. research-live) or drop Llm from caps",
      needle: "Llm"
    }))
  }
  if (x.driver && x.driver.trim().length > 0 && !hasLlm) {
    out.push(diag(src, {
      severity: "Error",
      code: spec ? "DRIVER_WITHOUT_LLM" : JESL_TOKENS.CAP_UNBOUND,
      node: x.name || "workflow",
      field: "driver",
      message: "driver declared without Llm cap",
      expected: "Llm ∈ caps when driver is set",
      actual: `driver=${x.driver} caps=${x.caps.join(",")}`,
      remedy: "add Llm to caps or remove driver",
      needle: x.driver
    }))
  }

  if (spec && !hasGolden(x.fixtures)) {
    out.push({
      severity: "Error",
      code: "BLUEPRINT_GOLDEN_FIXTURE_MISSING",
      node: x.name || "kernel",
      field: "fixtures.golden",
      message: "KERNEL-SPEC missing golden fixture",
      expected: "fixtures.golden",
      actual: "absent",
      remedy: "add fixtures.golden with vars + expect"
    })
  }

  return out
}

function wordAt(text: string, offset: number): string {
  const n = text.length
  let i = Math.max(0, Math.min(offset, n))
  while (i > 0 && /[A-Za-z0-9_-]/.test(text[i - 1]!)) i--
  let j = i
  while (j < n && /[A-Za-z0-9_-]/.test(text[j]!)) j++
  return text.slice(i, j)
}

export function complete(text: string, offset: number): CompletionItem[] {
  const src = typeof text === "string" ? text : JSON.stringify(text)
  const o = Math.max(0, Math.min(offset, src.length))
  const before = src.slice(Math.max(0, o - 80), o)
  const kinds = ALL_KINDS.map((k) => ({
    label: k.kind,
    kind: "kind",
    detail: k.family,
    insertText: k.kind
  }))
  if (/"\s*(type|kind)\s*"\s*:\s*"?[^"]*$/.test(before)) return kinds
  if (/"caps"\s*:/.test(before) || /caps/.test(before) && /[\[,]/.test(before.slice(-4))) {
    return LEGAL_CAPS.map((c) => ({ label: c, kind: "cap", detail: "capability rail", insertText: c }))
  }
  if (/contract/.test(before)) {
    return [
      { label: "json", kind: "contract", detail: "JSON output contract", insertText: "json" }
    ]
  }
  const w = wordAt(src, o)
  if (w) {
    const filtered = kinds.filter((k) => k.label.startsWith(w) || k.label.includes(w))
    if (filtered.length > 0) return filtered
  }
  return kinds
}

export function hover(text: string, offset: number): Hover | null {
  const src = typeof text === "string" ? text : JSON.stringify(text)
  const o = Math.max(0, Math.min(offset, src.length))
  const w = wordAt(src, o)
  if (!w) return null
  const k = ALL_KINDS.find((x) => x.kind === w)
  if (k) {
    const caps = capsOf(k.kind)
    const token = isGenerationKind(k.kind) ? JESL_TOKENS.UNBRACKETED_GENERATION : ""
    return {
      title: k.kind,
      body: [
        `family: ${k.family}`,
        `footprint: ${footprintOf(k.kind)}`,
        `requiredCaps: ${caps.length ? caps.join(", ") : "none"}`,
        token ? `frozen-token: ${token} (tier-2 generation must declare bracket.contract)` : ""
      ].filter(Boolean).join("\n")
    }
  }
  if ((LEGAL_CAPS as readonly string[]).includes(w)) {
    return { title: w, body: `capability rail ${w}` }
  }
  const fam = familyOf(w)
  if (fam) {
    return { title: w, body: `family: ${fam}` }
  }
  return null
}

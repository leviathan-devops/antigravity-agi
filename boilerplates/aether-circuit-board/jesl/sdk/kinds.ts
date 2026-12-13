// SDK kind catalog — MUST stay identical to core/registry.ts ALL_KINDS (append-only).
import { ALL_KINDS, type NodeFamily } from "../core/registry"

export { ALL_KINDS }
export type { NodeFamily }

export const KINDS = ALL_KINDS

export type KindName = (typeof ALL_KINDS)[number]["kind"]

export const GENERATION_KINDS: ReadonlyArray<string> = [
  "prompt",
  "shadow-agent",
  "subagent-dispatch",
  "generation"
]

export const LEGAL_CAPS = ["Shell", "Fs", "Http", "Llm", "ToolClient", "Subagent"] as const
export type LegalCap = (typeof LEGAL_CAPS)[number]

export const KERNEL_KINDS = ["tier1-machine", "tier2-llm", "lifecycle-stage", "emitted-product"] as const
export type KernelKind = (typeof KERNEL_KINDS)[number]

export const CAPS_BY_KIND: Readonly<Record<string, ReadonlyArray<string>>> = {
  prompt: ["Llm"],
  "shadow-agent": ["Llm"],
  generation: ["Llm"],
  "subagent-dispatch": ["Subagent"],
  "shell-exec": ["Shell"],
  "python-exec": ["Shell"],
  "http-request": ["Http"],
  "file-io": ["Fs"]
}

export const isKnownKind = (kind: string): boolean => ALL_KINDS.some((k) => k.kind === kind)

export const isGenerationKind = (kind: string): boolean => GENERATION_KINDS.includes(kind)

export const familyOf = (kind: string): NodeFamily | undefined =>
  ALL_KINDS.find((k) => k.kind === kind)?.family

export const capsOf = (kind: string): ReadonlyArray<string> => CAPS_BY_KIND[kind] ?? []

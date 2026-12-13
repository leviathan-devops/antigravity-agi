// Generated pinout for kernels/autoresearch — do not hand-edit.
import { Schema } from "effect"

export const KernelName = Schema.Literal("autoresearch")
export const KernelTier = Schema.Literal(2)
export const UsedKinds = Schema.Literal("gate", "pipeline", "prompt", "triplet-writer", "journal-sink")
export type UsedKind = "gate" | "pipeline" | "prompt" | "triplet-writer" | "journal-sink"

export const KERNEL_CAPS = ["Shell","Fs","Llm"] as const
export const KERNEL_KIND = "tier2-llm" as const
export const KERNEL_DRIVER = "research-live" as const

export const NodeId = Schema.Literal("seed", "desk-context", "desk-evidence", "desk-architecture", "synthesis", "verify", "prove", "sink")

// Generated pinout for kernels/scope-check — do not hand-edit.
import { Schema } from "effect"

export const KernelName = Schema.Literal("scope-check")
export const KernelTier = Schema.Literal(1)
export const UsedKinds = Schema.Literal("gate", "math-eval", "triplet-writer", "journal-sink")
export type UsedKind = "gate" | "math-eval" | "triplet-writer" | "journal-sink"

export const KERNEL_CAPS = [] as const
export const KERNEL_KIND = "tier1-machine" as const
export const KERNEL_DRIVER = "cli" as const

export const NodeId = Schema.Literal("seed", "scope", "assert-scope", "receipt", "sink")

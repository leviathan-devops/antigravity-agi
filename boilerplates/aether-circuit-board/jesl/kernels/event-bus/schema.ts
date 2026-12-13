// Generated pinout for kernels/event-bus — do not hand-edit.
import { Schema } from "effect"

export const KernelName = Schema.Literal("event-bus")
export const KernelTier = Schema.Literal(1)
export const UsedKinds = Schema.Literal("gate", "triplet-writer", "journal-sink")
export type UsedKind = "gate" | "triplet-writer" | "journal-sink"

export const KERNEL_CAPS = ["Shell","Fs"] as const
export const KERNEL_KIND = "tier1-machine" as const
export const KERNEL_DRIVER = "cli" as const

export const NodeId = Schema.Literal("seed", "receipt", "sink")

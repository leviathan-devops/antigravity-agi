// @jesl/sdk barrel — typed, chainable public API.
export {
  ALL_KINDS,
  KINDS,
  GENERATION_KINDS,
  LEGAL_CAPS,
  KERNEL_KINDS,
  CAPS_BY_KIND,
  isKnownKind,
  isGenerationKind,
  familyOf,
  capsOf
} from "./kinds"
export type { KindName, LegalCap, KernelKind, NodeFamily } from "./kinds"

export {
  gate,
  pipeline,
  prompt,
  triplet,
  sink,
  node,
  trace,
  card,
  CardBuilder
} from "./card"
export type {
  NodeLike,
  BuiltNode,
  BracketDecl,
  TraceDecl,
  WorkflowCard,
  AssertOp
} from "./card"

export { spec, SpecBuilder } from "./spec"
export type { KernelSpec, SkillDecl, NegativeDecl } from "./spec"

export { diagnose, complete, hover } from "./lsp"
export type { Diagnostic, DiagnosticSeverity, CompletionItem, Hover } from "./lsp"

export { compile, compileToIr, emitEffectSource, scheduleBatches } from "./compile"
export type { Op, CompileResult } from "./compile"

export { netlist, footprintOf, FOOTPRINT, viewWorkflow } from "./circuit"
export type { Netlist, NetlistComponent, NetlistNet, NetlistErc, WorkflowView } from "./circuit"

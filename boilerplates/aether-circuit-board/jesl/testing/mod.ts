// jesl/testing/mod.ts — the public surface (frozen contract).
// Every consumer imports from here ONLY. Internals may move; this list may not.
export { withSandbox, type SandboxContext } from "./sandbox";
export { scenario, behaviorTable, type ScenarioHeader, type BehaviorRow } from "./scenario";
export { diskBytes, rows, exitShape, stateOf, emitted, returnedValue } from "./observe";
export { tagOf, isTag, failWith } from "./exit";
export { runProofs, printTable, type RunRow, verdictOf } from "./table";
export { emptyOf, hostileOf, boundaryOf, concurrent, incidentReplay } from "./shapes";
export { declareVirtualClock, declareVirtualRandom, readLedger } from "./ledger";

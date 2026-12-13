// jesl/testing/ledger.ts — the determinism ledger (NN-6).
// Virtual Clock/Random are legal ONLY when the scenario header declares them.
// scenario() cross-checks: declared-without-registered (or vice versa) FAILS
// the run with [EST LEDGER-MISMATCH] — the two records must agree.
import { Effect } from "effect";

const clockDecls = new Set<string>();
const randomDecls = new Set<string>();

export const declareVirtualClock = (name: string): Effect.Effect<void, never, never> =>
  Effect.sync(() => {
    clockDecls.add(name);
  });

export const declareVirtualRandom = (name: string): Effect.Effect<void, never, never> =>
  Effect.sync(() => {
    randomDecls.add(name);
  });

export const readLedger = (): {
  readonly clocks: ReadonlyArray<string>;
  readonly randoms: ReadonlyArray<string>;
} => ({
  clocks: [...clockDecls],
  randoms: [...randomDecls],
});

// Internal cross-check surface for scenario.ts (not re-exported by mod.ts).
export const hasVirtualClock = (name: string): boolean => clockDecls.has(name);
export const hasVirtualRandom = (name: string): boolean => randomDecls.has(name);

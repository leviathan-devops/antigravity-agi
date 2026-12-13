// jesl/testing/shapes.ts — the adversarial generators (NN-4).
// Every generator maps 1:1 to the adversarial catalog the corpus standardizes.
// concurrent uses allSettled (never all — one rejection must not kill the wave).
import { Effect } from "effect";
import { readFileSync } from "node:fs";

export const emptyOf = <T>(kind: "array" | "object" | "string" | "map"): T => {
  switch (kind) {
    case "array":
      return [] as unknown as T;
    case "object":
      return {} as unknown as T;
    case "string":
      return "" as unknown as T;
    case "map":
      return new Map() as unknown as T;
  }
};

export const hostileOf = (
  kind: "null" | "undefined" | "nan" | "infinity" | "wrong-type" | "oversized" | "deep-nest"
): unknown => {
  switch (kind) {
    case "null":
      return null;
    case "undefined":
      return undefined;
    case "nan":
      return NaN;
    case "infinity":
      return Infinity;
    case "wrong-type":
      return { __wrongType: true, expected: "object", got: "string" };
    case "oversized":
      return "X".repeat(1_000_000);
    case "deep-nest": {
      let cur: unknown = "leaf";
      for (let i = 0; i < 50; i++) cur = { next: cur, level: i };
      return cur;
    }
  }
};

export const boundaryOf = (
  n: number
): { readonly min: -1; readonly zero: 0; readonly one: 1; readonly max: number; readonly over: number } => ({
  min: -1,
  zero: 0,
  one: 1,
  max: n,
  over: n + 1,
});

export const concurrent = <T>(
  n: number,
  invoke: (i: number) => Promise<T>
): Promise<ReadonlyArray<PromiseSettledResult<T>>> =>
  Promise.allSettled(Array.from({ length: n }, (_, i) => invoke(i)));

export const incidentReplay = (capturePath: string): Effect.Effect<unknown, never, never> =>
  Effect.sync(() => {
    try {
      const raw = readFileSync(capturePath, "utf8");
      try {
        return JSON.parse(raw) as unknown;
      } catch {
        return raw;
      }
    } catch {
      return null;
    }
  });

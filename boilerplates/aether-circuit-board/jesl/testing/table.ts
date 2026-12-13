// jesl/testing/table.ts — the verdict.
// THE EDGE LAW: runProofs' caller owns the ONE runPromise + process.exit.
// The library itself NEVER calls runPromise (NN-3: exactly one edge, the caller's bottom).
import { Effect } from "effect";

export interface RunRow {
  name: string;
  verdict: "PASS" | "FAIL";
  detail: string;
}

export const runProofs = (
  rs: ReadonlyArray<Effect.Effect<RunRow, never, never>>
): Effect.Effect<ReadonlyArray<RunRow>, never, never> =>
  Effect.all(rs, { concurrency: 1 }); // order is product

export const printTable = (rs: ReadonlyArray<RunRow>): void => {
  for (const r of rs) console.log(`${r.verdict}  ${r.name.padEnd(16)} ${r.detail}`);
};

export const verdictOf = (rs: ReadonlyArray<RunRow>): number =>
  rs.every((r) => r.verdict === "PASS") ? 0 : 1;

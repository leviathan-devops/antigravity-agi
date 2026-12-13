// jesl/testing/scenario.ts — the Behavior Table as code.
// The header IS the R/E/A declaration: the author answers what the behavior
// needs, how it may fail, and which channel carries the proof BEFORE writing
// the body. EXACTLY the kernel's productionInputs shape (§7.3).
import { Effect, Exit } from "effect";
import { withSandbox, type SandboxContext } from "./sandbox";
import { exitShape } from "./observe";
import { failWith } from "./exit";
import { hasVirtualClock, hasVirtualRandom } from "./ledger";
import type { RunRow } from "./table";

export interface ScenarioHeader {
  readonly name: string;
  readonly target: string; // module path + entry, declared
  readonly needs: readonly string[]; // the R declaration
  readonly legalFailures: readonly string[]; // the E declaration — tagged failures allowed
  readonly observable: string; // the A declaration — which channel carries the proof
  readonly virtual?: { readonly clock?: boolean; readonly random?: boolean }; // NN-6
}

export interface BehaviorRow {
  readonly name: string;
  readonly stimulus: unknown;
  readonly expect: "PASS" | "FAIL";
  readonly tag?: string; // required when expect=FAIL — the exact cause
  readonly channel: "disk" | "rows" | "exit" | "state" | "emitted" | "return";
}

export interface ScenarioOutcome {
  readonly ok: boolean;
  readonly detail: string;
}

export type ScenarioBody = (
  stimulus: unknown,
  sb: SandboxContext
) => Effect.Effect<ScenarioOutcome | Exit.Exit<unknown, unknown> | boolean, unknown, never>;

const mismatch = (rowName: string, detail: string): RunRow => ({
  name: rowName,
  verdict: "FAIL",
  detail,
});

export const scenario = (
  header: ScenarioHeader,
  row: BehaviorRow,
  run: ScenarioBody
): Effect.Effect<RunRow, never, never> =>
  withSandbox((sb) =>
    Effect.gen(function* () {
      // NN-6: the ledger cross-check — declaration and registration must agree.
      if (header.virtual?.clock === true && !hasVirtualClock(header.name)) {
        return mismatch(
          row.name,
          `[EST LEDGER-MISMATCH] header ${header.name} declares virtual clock without declareVirtualClock`
        );
      }
      if (header.virtual?.random === true && !hasVirtualRandom(header.name)) {
        return mismatch(
          row.name,
          `[EST LEDGER-MISMATCH] header ${header.name} declares virtual random without declareVirtualRandom`
        );
      }
      const exit = yield* Effect.exit(run(row.stimulus, sb));
      if (Exit.isFailure(exit)) {
        // The body escaped with an error or defect — a defect is NEVER a pass.
        // Ground truth (probed 2026-09-08): Cause.Failure carries the error
        // under `.error`, NOT `.failure`.
        const cause = exit.cause as { _tag?: unknown; error?: unknown };
        let tag = String(cause._tag ?? "Unknown");
        if (cause._tag === "Fail") {
          const f = cause.error as { _tag?: unknown } | null | undefined;
          tag = String(f?._tag ?? "UnknownFail");
        }
        const verdict: RunRow["verdict"] = "FAIL";
        return {
          name: row.name,
          verdict,
          detail: `body escaped with ${tag} — an escape is NEVER a pass`,
        };
      }
      const v = exit.value;
      if (typeof v === "boolean") {
        const verdict: RunRow["verdict"] = v ? "PASS" : "FAIL";
        return { name: row.name, verdict, detail: v ? "body returned true" : "body returned false" };
      }
      if (
        typeof v === "object" &&
        v !== null &&
        "ok" in v &&
        typeof (v as { ok: unknown }).ok === "boolean"
      ) {
        const o = v as ScenarioOutcome;
        const verdict: RunRow["verdict"] = o.ok ? "PASS" : "FAIL";
        return { name: row.name, verdict, detail: o.detail };
      }
      // The body returned an Exit directly — judge it by shape and exact tag.
      const inner = v as Exit.Exit<unknown, unknown>;
      const shape = exitShape(inner);
      if (row.expect === "FAIL" && row.tag !== undefined) {
        const ok = failWith(inner, row.tag);
        const verdict: RunRow["verdict"] = ok ? "PASS" : "FAIL";
        return {
          name: row.name,
          verdict,
          detail: ok
            ? `failed loudly with exact tag ${row.tag}`
            : `expected tag ${row.tag}, saw ${String(shape.tag)}`,
        };
      }
      const verdict: RunRow["verdict"] = shape.ok && !shape.defect ? "PASS" : "FAIL";
      return {
        name: row.name,
        verdict,
        detail: shape.ok ? "exit succeeded" : `exit failed with tag ${String(shape.tag)}`,
      };
    })
  );

export const behaviorTable = (
  header: ScenarioHeader,
  rows: ReadonlyArray<BehaviorRow>,
  run: ScenarioBody
): ReadonlyArray<Effect.Effect<RunRow, never, never>> =>
  rows.map((row) => scenario(header, row, run));

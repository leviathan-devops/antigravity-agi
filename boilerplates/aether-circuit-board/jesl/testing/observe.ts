// jesl/testing/observe.ts — the ONLY asserts that exist (NN-2).
// Six verbs. There is NO spy verb and adding one is a spec violation.
import { Effect, Exit } from "effect";
import { readFileSync } from "node:fs";

export class ObserveFailed {
  readonly _tag = "[EST OBSERVE-FAILED]" as const;
  constructor(
    readonly path: string,
    readonly remedy: string
  ) {}
}

export type ObserveFailure = ObserveFailed;

// 1. what did the code WRITE?
export const diskBytes = (
  sb: { read(r: string): string | null },
  rel: string
): Effect.Effect<string | null, never, never> =>
  Effect.succeed(sb.read(rel)); // null IS a result: "no file"

// 2. what rows did it PERSIST?
export const rows = <R>(
  path: string,
  parse: (l: string) => R
): Effect.Effect<ReadonlyArray<R>, ObserveFailed, never> =>
  Effect.try({
    try: () =>
      readFileSync(path, "utf8")
        .split("\n")
        .filter(Boolean)
        .map(parse),
    catch: () => new ObserveFailed(path, "file unreadable/unparseable"),
  });

// 3. HOW did the execution end?
export const exitShape = <A, E>(
  exit: Exit.Exit<A, E>
): { readonly ok: boolean; readonly tag: string | null; readonly defect: boolean } => ({
  ok: Exit.isSuccess(exit),
  tag: Exit.isFailure(exit)
    ? ((exit.cause as unknown as { error?: { _tag?: string } }).error?._tag ?? null)
    : null,
  defect: Exit.isFailure(exit) && (exit.cause as unknown as { _tag?: string })._tag === "Die",
});

// 4. what STATE did the real store end in?
export const stateOf = <S>(store: { readonly state: S } | (() => S)): S =>
  typeof store === "function" ? (store as () => S)() : store.state;

// 5. what did the code EMIT to a real sink?
export const emitted = (
  sinkPath: string,
  match?: RegExp
): Effect.Effect<ReadonlyArray<string>, ObserveFailed, never> =>
  Effect.try({
    try: () => {
      const lines = readFileSync(sinkPath, "utf8").split("\n").filter(Boolean);
      return match ? lines.filter((l) => (match as RegExp).test(l)) : lines;
    },
    catch: () => new ObserveFailed(sinkPath, "sink unreadable"),
  });

// 6. the typed pass-through — asserts nothing itself.
export const returnedValue = <A>(a: A): A => a;

// jesl/testing/exit.ts — the "must fail with the RIGHT error" law (NN-3).
import { Exit } from "effect";

export const tagOf = (e: unknown): string | null =>
  (e as { _tag?: string } | null | undefined)?._tag ?? null;

export const isTag = (e: unknown, tag: string): boolean => tagOf(e) === tag;

export const failWith = (exit: Exit.Exit<unknown, unknown>, tag: string): boolean =>
  Exit.isFailure(exit) &&
  (exit.cause as unknown as { _tag?: string })._tag === "Fail" &&
  tagOf((exit.cause as unknown as { error?: unknown }).error) === tag;

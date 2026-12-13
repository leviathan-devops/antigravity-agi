// jesl/testing/sandbox.ts — the REAL sandbox (NN-5).
// Driver-layer code: node: imports are LEGAL here, ILLEGAL in core/nodes.
import { Effect } from "effect";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";

export interface SandboxContext {
  readonly dir: string;
  path(...rel: string[]): string;
  write(rel: string, content: string): void;
  read(rel: string): string | null;
}

export const withSandbox = <E, A>(
  use: (sb: SandboxContext) => Effect.Effect<A, E, never>
): Effect.Effect<A, E, never> =>
  Effect.gen(function* () {
    const dir = mkdtempSync(join(tmpdir(), "est-")); // REAL dir
    const sb: SandboxContext = {
      dir,
      path: (...rel) => join(dir, ...rel),
      write: (rel, content) => {
        const p = join(dir, rel);
        mkdirSync(dirname(p), { recursive: true });
        writeFileSync(p, content); // REAL bytes
      },
      read: (rel) => (existsSync(join(dir, rel)) ? readFileSync(join(dir, rel), "utf8") : null),
    };
    yield* Effect.addFinalizer(() =>
      Effect.sync(() => rmSync(dir, { recursive: true, force: true }))
    ); // cleanup even on FAIL
    return yield* use(sb);
  }).pipe(Effect.scoped);

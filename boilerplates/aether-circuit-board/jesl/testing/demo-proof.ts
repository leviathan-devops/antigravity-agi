// jesl/testing/demo-proof.ts — the A1-6 demo: a real proof against the REAL
// core/journal.ts through the public harness surface (./mod only).
// Run: bun run jesl/testing/demo-proof.ts  (from <root>/jesl/) → exit 0 + table.
import { Effect, Exit } from "effect";
import { existsSync } from "node:fs";
import { withSandbox, runProofs, printTable, verdictOf, rows, failWith } from "./mod";
import { makeJournal, verifyChain, type JournalRow } from "../core/journal";

const seenDirs: string[] = [];

// Boundary adapter (consumer-side, NOT library): JournalService declares R=any
// (core/journal.ts:73-82) while requiring no actual services at runtime beyond
// the default Clock that runPromise provides. One documented cast contains the
// mismatch so the library contract (R=never) stays pure.
const runLocal = <A, E>(eff: Effect.Effect<A, E, any>): Effect.Effect<A, E, never> =>
  eff as Effect.Effect<A, E, never>;

const draft = (node: string, anchor: string) => ({
  run: "demo-proof",
  node,
  kind: "verdict",
  verdict: "PASS",
  evidence: { pattern: "demo", state: "FIRED", anchor },
  source: `workflow/demo/${node}`,
});

const golden = withSandbox((sb) =>
  runLocal(
    Effect.gen(function* () {
      seenDirs.push(sb.dir);
      console.log(`sandbox created: ${sb.dir} exists=${existsSync(sb.dir)}`);
      // EXERCISE: the real journal machinery — append two real rows.
      const j = yield* makeJournal;
      yield* j.append(draft("gate", "demo/gate"));
      yield* j.append(draft("sink", "demo/sink"));
      const back = yield* j.rows("demo-proof");
      // Persist as real jsonl bytes, read back through the observation verb.
      sb.write("run.jsonl", back.map((r) => JSON.stringify(r)).join("\n") + "\n");
      const diskExit = yield* Effect.exit(
        rows(sb.path("run.jsonl"), (l: string) => JSON.parse(l) as JournalRow)
      );
      if (Exit.isFailure(diskExit)) {
        return { name: "golden-2-rows", verdict: "FAIL" as const, detail: "disk read-back failed" };
      }
      const disk = diskExit.value;
      const chainOk = verifyChain(back) && verifyChain(disk);
      const pass = chainOk && disk.length === 2;
      return {
        name: "golden-2-rows",
        verdict: pass ? ("PASS" as const) : ("FAIL" as const),
        detail: `${disk.length} rows read back from disk, chain=${chainOk}`,
      };
    })
  )
);

const tampered = withSandbox((sb) =>
  runLocal(
    Effect.gen(function* () {
      seenDirs.push(sb.dir);
      const j = yield* makeJournal;
      yield* j.append(draft("gate", "demo/gate"));
      yield* j.append(draft("sink", "demo/sink"));
      const back = yield* j.rows("demo-proof");
      // Tamper the chain: fake the first row's evidence.
      const fake: JournalRow[] = back.map((r) => ({ ...r }));
      fake[0] = {
        ...fake[0]!,
        evidence: { pattern: "tampered", state: "s", anchor: "x" },
      };
      const refused = verifyChain(fake) === false;
      return {
        name: "tampered-refused",
        verdict: refused ? ("PASS" as const) : ("FAIL" as const),
        detail: "verifyChain refused the fake hash",
      };
    })
  )
);

const malformed = withSandbox((sb) =>
  Effect.gen(function* () {
    seenDirs.push(sb.dir);
    sb.write("bad.jsonl", '{"ok":true}\nBROKEN{{{\n');
    const exit = yield* Effect.exit(
      rows(sb.path("bad.jsonl"), (l: string) => JSON.parse(l) as unknown)
    );
    // Exact-tag discipline on the REAL ObserveFailed surface.
    const exact = failWith(exit, "[EST OBSERVE-FAILED]");
    return {
      name: "malformed-refused",
      verdict: exact ? ("PASS" as const) : ("FAIL" as const),
      detail: "rows() failed with the exact [EST OBSERVE-FAILED] tag",
    };
  })
);

const main = Effect.gen(function* () {
  const outs = yield* runProofs([golden, tampered, malformed]);
  printTable(outs);
  for (const d of [...new Set(seenDirs)]) {
    console.log(`sandbox lifecycle: ${d} removed=${!existsSync(d)}`);
  }
  return verdictOf(outs);
});

// THE one edge (NN-3): exactly one runPromise, at the caller's bottom.
const code = await Effect.runPromise(main);
process.exit(code);

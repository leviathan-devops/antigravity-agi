// jesl/testing/est.test.ts — NN-11: the harness proves ITSELF.
// Every case goes through the PUBLIC surface (./mod) only; the target is the
// REAL core/journal.ts machinery (makeJournal/verifyChain) plus real bytes on
// a real sandbox. Zero mock constructors exist anywhere in this directory.
import { describe, it as itOrig, expect } from "@effect/vitest";
const it: any = itOrig;
import { Effect, Exit } from "effect";
import { existsSync, writeFileSync, appendFileSync, mkdirSync } from "node:fs";
import { join, dirname } from "node:path";
import {
  withSandbox,
  scenario,
  behaviorTable,
  diskBytes,
  rows,
  exitShape,
  stateOf,
  emitted,
  returnedValue,
  tagOf,
  isTag,
  failWith,
  runProofs,
  printTable,
  verdictOf,
  emptyOf,
  hostileOf,
  boundaryOf,
  concurrent,
  incidentReplay,
  declareVirtualClock,
  declareVirtualRandom,
  readLedger,
  type SandboxContext,
  type ScenarioHeader,
  type BehaviorRow,
} from "./mod";
import { makeJournal, verifyChain, type JournalRow } from "../core/journal";

// A REAL Mode-B target: plain-TS code writing real bytes through the real fs.
// The harness wraps the real import — no stub of the unit under test (NN-1).
const realTargetWrite = (dir: string, rel: string, content: string): void => {
  const p = join(dir, rel);
  mkdirSync(dirname(p), { recursive: true });
  writeFileSync(p, content);
};

class NullRefused {
  readonly _tag = "NullRefused" as const;
}

class IncidentRefused {
  readonly _tag = "IncidentRefused" as const;
}

// Boundary adapter (consumer-side, NOT library): JournalService declares R=any
// (core/journal.ts:73-82) while requiring no actual services at runtime beyond
// the default Clock that runPromise/it.effect provide. One documented cast
// contains the mismatch so the library contract (R=never) stays pure.
// Precedent for boundary casts: tests/journal.test.ts:41 `(simpleHashExport as any)`.
const runLocal = <A, E>(eff: Effect.Effect<A, E, any>): Effect.Effect<A, E, never> =>
  eff as Effect.Effect<A, E, never>;

describe("est", () => {
  it.effect("1. sandbox creates a real dir; write+read round-trips; absent read → null", () =>
    Effect.gen(function* () {
      const row = yield* withSandbox((sb) =>
        Effect.gen(function* () {
          expect(existsSync(sb.dir)).toBe(true);
          expect(sb.dir.includes("est-")).toBe(true);
          sb.write("a/b.txt", "real-bytes-123");
          expect(sb.read("a/b.txt")).toBe("real-bytes-123");
          expect(sb.read("nope/missing.txt")).toBe(null);
          // Shape-law spot checks folded into this case.
          expect(emptyOf<unknown[]>("array")).toEqual([]);
          expect(emptyOf<Record<string, unknown>>("object")).toEqual({});
          expect(emptyOf<string>("string")).toBe("");
          expect(emptyOf<Map<string, number>>("map") instanceof Map).toBe(true);
          const b = boundaryOf(10);
          expect([b.min, b.zero, b.one, b.max, b.over]).toEqual([-1, 0, 1, 10, 11]);
          return { name: "case-1", verdict: "PASS" as const, detail: "roundtrip ok" };
        })
      );
      expect(row.verdict).toBe("PASS");
    })
  );

  it.effect("2. finalizer removes the dir even when the scenario FAILS", () =>
    Effect.gen(function* () {
      let seen = "";
      let lived = false;
      const prog = withSandbox((sb) =>
        Effect.gen(function* () {
          seen = sb.dir;
          sb.write("x.txt", "doomed bytes");
          lived = existsSync(seen);
          return yield* Effect.fail({ _tag: "Doomed" } as const);
        })
      );
      const exit = yield* Effect.exit(prog);
      expect(Exit.isFailure(exit)).toBe(true);
      expect(lived).toBe(true);
      expect(existsSync(seen)).toBe(false);
    })
  );

  it.effect("3. diskBytes/emitted/stateOf/returnedValue read the world the code changed", () =>
    Effect.gen(function* () {
      const row = yield* withSandbox((sb) =>
        Effect.gen(function* () {
          realTargetWrite(sb.dir, "out.txt", "hello-runtime");
          sb.write("events.log", "boot\nready\npanic\nready\n");
          const bytes = yield* diskBytes(sb, "out.txt");
          expect(bytes).toBe("hello-runtime");
          const ready = yield* emitted(sb.path("events.log"), /ready/);
          expect(ready).toEqual(["ready", "ready"]);
          expect(stateOf({ state: { writes: 1 } })).toEqual({ writes: 1 });
          expect(stateOf(() => 42)).toBe(42);
          expect(returnedValue("typed-echo")).toBe("typed-echo");
          return { name: "case-3", verdict: "PASS" as const, detail: "verbs read the world" };
        })
      );
      expect(row.verdict).toBe("PASS");
    })
  );

  it("4. exitShape on Exit.succeed → ok:true tag:null defect:false", () => {
    const s = exitShape(Exit.succeed(7));
    expect(s.ok).toBe(true);
    expect(s.tag).toBe(null);
    expect(s.defect).toBe(false);
  });

  it("5. exitShape on Exit.fail(tagged) → ok:false tag exact", () => {
    class XErr {
      readonly _tag = "XErr" as const;
    }
    const s = exitShape(Exit.fail(new XErr()));
    expect(s.ok).toBe(false);
    expect(s.tag).toBe("XErr");
    expect(s.defect).toBe(false);
  });

  it.effect("6. exitShape on a DIE → defect:true, and a defect never passes", () =>
    Effect.gen(function* () {
      const exit = yield* Effect.exit(Effect.die(new Error("kaboom")));
      const s = exitShape(exit);
      expect(s.ok).toBe(false);
      expect(s.defect).toBe(true);
    })
  );

  it("7. failWith true only on the exact tag (the vagueness kill)", () => {
    class TagA {
      readonly _tag = "TagA" as const;
    }
    expect(failWith(Exit.fail(new TagA()), "TagA")).toBe(true);
    expect(failWith(Exit.fail(new TagA()), "TagB")).toBe(false);
    expect(failWith(Exit.succeed(1), "TagA")).toBe(false);
    expect(isTag(new TagA(), "TagA")).toBe(true);
    expect(isTag(null, "TagA")).toBe(false);
  });

  it.effect("8. rows parses jsonl from a real run; malformed → [EST OBSERVE-FAILED] with path", () =>
    Effect.gen(function* () {
      const verdict = yield* withSandbox((sb) =>
        Effect.gen(function* () {
          sb.write("run.jsonl", '{"n":1}\n{"n":2}\n');
          const back = yield* rows(sb.path("run.jsonl"), (l: string) => JSON.parse(l) as { n: number });
          expect(back.length).toBe(2);
          expect(back[1]!.n).toBe(2);
          sb.write("bad.jsonl", '{"n":1}\nNOT-JSON{{{\n');
          const badExit = yield* Effect.exit(
            rows(sb.path("bad.jsonl"), (l: string) => JSON.parse(l) as unknown)
          );
          expect(Exit.isFailure(badExit)).toBe(true);
          if (Exit.isFailure(badExit)) {
            const failure = (badExit.cause as unknown as { error?: unknown }).error;
            expect(tagOf(failure)).toBe("[EST OBSERVE-FAILED]");
            expect((failure as { path?: string }).path).toBe(sb.path("bad.jsonl"));
          }
          return { name: "case-8", verdict: "PASS" as const, detail: "rows + refusal" };
        })
      );
      expect(verdict.verdict).toBe("PASS");
    })
  );

  it.effect("9. behaviorTable+scenario: golden passes, hostile null fails-by-exact-tag", () =>
    Effect.gen(function* () {
      const header: ScenarioHeader = {
        name: "journal-proof",
        target: "core/journal.ts:verifyChain",
        needs: ["Journal"],
        legalFailures: ["NullRefused"],
        observable: "rows",
      };
      const golden: BehaviorRow = {
        name: "golden",
        stimulus: { run: "est-case-9", count: 2 },
        expect: "PASS",
        channel: "rows",
      };
      const hostile: BehaviorRow = {
        name: "hostile-null",
        stimulus: hostileOf("null"),
        expect: "FAIL",
        tag: "NullRefused",
        channel: "exit",
      };
      const run = (stim: unknown, sb: SandboxContext) =>
        runLocal(
          Effect.gen(function* () {
            if (stim === null || stim === undefined) {
              const refusal = yield* Effect.exit(Effect.fail(new NullRefused()));
              return {
                ok: failWith(refusal, "NullRefused"),
                detail: "target refused null loudly with NullRefused",
              };
            }
            // Golden: the REAL journal machinery end to end.
            const s = stim as { run: string; count: number };
            const j = yield* makeJournal;
            yield* j.append({
              run: s.run,
              node: "gate",
              kind: "verdict",
              verdict: "PASS",
              evidence: { pattern: "p", state: "s", anchor: "a:1" },
              source: "workflow/wf/gate",
            });
            yield* j.append({
              run: s.run,
              node: "gate",
              kind: "verdict",
              verdict: "PASS",
              evidence: { pattern: "p", state: "s", anchor: "a:2" },
              source: "workflow/wf/gate",
            });
            const back = yield* j.rows(s.run);
            sb.write("run.jsonl", back.map((r) => JSON.stringify(r)).join("\n") + "\n");
            const diskExit = yield* Effect.exit(
              rows(sb.path("run.jsonl"), (l: string) => JSON.parse(l) as JournalRow)
            );
            if (Exit.isFailure(diskExit)) return { ok: false, detail: "disk read-back failed" };
            const disk = diskExit.value;
            const okChain = verifyChain(back) && verifyChain(disk);
            const ok = okChain && back.length === s.count && disk.length === s.count;
            return { ok, detail: `${disk.length} rows round-tripped, chain=${okChain}` };
          })
        );
      const outs = yield* runProofs(behaviorTable(header, [golden, hostile], run));
      expect(outs.length).toBe(2);
      expect(outs[0]!.verdict).toBe("PASS");
      expect(outs[1]!.verdict).toBe("PASS");
    })
  );

  it.effect("10. ledger: undeclared virtual-clock → [EST LEDGER-MISMATCH]; declared → proceeds", () =>
    Effect.gen(function* () {
      const header: ScenarioHeader = {
        name: "ledger-probe-clock",
        target: "testing/ledger.ts",
        needs: [],
        legalFailures: [],
        observable: "return",
        virtual: { clock: true },
      };
      const row: BehaviorRow = { name: "ledger-row", stimulus: {}, expect: "PASS", channel: "return" };
      const body = (_stim: unknown, _sb: SandboxContext) =>
        Effect.succeed({ ok: true, detail: "clock work" });
      const first = yield* scenario(header, row, body);
      expect(first.verdict).toBe("FAIL");
      expect(first.detail.includes("[EST LEDGER-MISMATCH]")).toBe(true);
      yield* declareVirtualClock("ledger-probe-clock");
      yield* declareVirtualRandom("ledger-probe-random-unused");
      const led = readLedger();
      expect(led.clocks.includes("ledger-probe-clock")).toBe(true);
      const second = yield* scenario(header, row, body);
      expect(second.verdict).toBe("PASS");
    })
  );

  it.effect("11. runProofs returns rows in authored order; verdictOf maps all-PASS→0", () =>
    Effect.gen(function* () {
      const h: ScenarioHeader = {
        name: "order",
        target: "testing/table.ts",
        needs: [],
        legalFailures: [],
        observable: "return",
      };
      const mk = (n: string): BehaviorRow => ({ name: n, stimulus: n, expect: "PASS", channel: "return" });
      const body = (stim: unknown, _sb: SandboxContext) =>
        Effect.succeed({ ok: true, detail: `saw ${String(stim)}` });
      const outs = yield* runProofs(behaviorTable(h, [mk("zeta"), mk("alpha"), mk("mid")], body));
      expect(outs.map((r) => r.name)).toEqual(["zeta", "alpha", "mid"]);
      expect(verdictOf(outs)).toBe(0);
      expect(verdictOf([...outs, { name: "x", verdict: "FAIL", detail: "d" }])).toBe(1);
    })
  );

  it("12. printTable output contains every row name", () => {
    const lines: string[] = [];
    const orig = console.log;
    console.log = (...a: unknown[]) => {
      lines.push(a.map(String).join(" "));
    };
    try {
      printTable([
        { name: "alpha-row", verdict: "PASS", detail: "d1" },
        { name: "beta-row", verdict: "FAIL", detail: "d2" },
      ]);
    } finally {
      console.log = orig;
    }
    const all = lines.join("\n");
    expect(all.includes("alpha-row")).toBe(true);
    expect(all.includes("beta-row")).toBe(true);
    expect(all.includes("PASS")).toBe(true);
    expect(all.includes("FAIL")).toBe(true);
  });

  it.effect("13. concurrent(25, …) allSettled over one real file; final state asserted", () =>
    Effect.gen(function* () {
      const verdict = yield* withSandbox((sb) =>
        Effect.gen(function* () {
          const target = sb.path("shared.log");
          writeFileSync(target, "");
          const settled = yield* Effect.promise(() =>
            concurrent(25, (i) =>
              (async () => {
                appendFileSync(target, `line-${i}\n`);
                return i;
              })()
            )
          );
          expect(settled.length).toBe(25);
          expect(settled.filter((s) => s.status === "fulfilled").length).toBe(25);
          const back = yield* emitted(target);
          expect(back.length).toBe(25);
          expect([...back].sort()).toEqual(Array.from({ length: 25 }, (_, i) => `line-${i}`).sort());
          return { name: "case-13", verdict: "PASS" as const, detail: "25/25 settled, final state pinned" };
        })
      );
      expect(verdict.verdict).toBe("PASS");
    })
  );

  it.effect("14. incidentReplay feeds a stored hostile payload; the real target pins the loud refusal", () =>
    Effect.gen(function* () {
      const verdict = yield* withSandbox((sb) =>
        Effect.gen(function* () {
          sb.write("capture.json", '"just-a-string-not-an-invoke"');
          const exit = yield* Effect.exit(
            Effect.gen(function* () {
              const payload = yield* incidentReplay(sb.path("capture.json"));
              if (
                typeof payload !== "object" ||
                payload === null ||
                (payload as { kind?: unknown }).kind !== "INVOKE"
              ) {
                return yield* Effect.fail(new IncidentRefused());
              }
              return "accepted" as const;
            })
          );
          const ok = failWith(exit, "IncidentRefused");
          expect(ok).toBe(true);
          return {
            name: "case-14",
            verdict: ok ? ("PASS" as const) : ("FAIL" as const),
            detail: "incident pinned to IncidentRefused",
          };
        })
      );
      expect(verdict.verdict).toBe("PASS");
    })
  );
});

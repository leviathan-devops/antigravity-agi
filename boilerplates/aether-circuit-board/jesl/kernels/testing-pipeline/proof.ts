// kernels/testing-pipeline/proof.ts — the self-hosting proof (NN-11).
//
// The kernel proves ITSELF before it touches any foreign target: every scenario
// below drives the REAL CLI (`bun run cli/main.ts run ...` via spawnSync — never a
// re-derived RunContext), reads the journal rows back, round-trips them through
// REAL bytes on disk, and verifyChains them. The receipt IS the run (NN-7):
// verdicts are read from rows, never from printed strings.
//
// Harness surface: ../../testing/mod.ts ONLY (runProofs/printTable/verdictOf,
// withSandbox, rows). verifyChain comes from ../../core/journal.ts — the REAL
// chain algorithm, which the harness does not export and must not re-derive.
//
// Run: bun run kernels/testing-pipeline/proof.ts   (from <root>/jesl/)
// Expected wall time: ~10-15 min (four full Layer-0 tsc+vitest runs). Exit 0/1
// by the row verdicts (the table.ts edge law: exactly ONE runPromise, bottom).
import { Effect } from "effect";
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { withSandbox, runProofs, printTable, verdictOf, rows } from "../../testing/mod";
import { verifyChain, type JournalRow } from "../../core/journal";

const CARD = "kernels/testing-pipeline/workflow.json";
const FIX = "kernels/testing-pipeline/fixtures/";
const REFUSAL_TOKEN = "[JESL UNKNOWN-NODE]";

interface NodeRes {
  readonly verdict: string;
  readonly evidence?: { readonly pattern: string; readonly state: string; readonly anchor: string };
  readonly outputs?: Record<string, unknown>;
}

interface RunJson {
  readonly verdict: string;
  readonly results: Record<string, NodeRes>;
  readonly rows: JournalRow[];
}

interface CastResult {
  readonly exit: number;
  readonly stdout: string;
  readonly stderr: string;
  readonly json: RunJson | null;
  readonly ms: number;
  readonly error: string | null;
}

// ERROR PATHS FIRST: every failure below returns data, never throws — a throw
// inside Effect.sync would be a defect (Die), and a defect is never a pass.
function castCard(card: string, varsPath?: string): CastResult {
  const t0 = Date.now();
  try {
    if (!existsSync("cli/main.ts")) {
      return {
        exit: -1, stdout: "", stderr: "",
        json: null, ms: Date.now() - t0,
        error: `cwd has no cli/main.ts (cwd=${process.cwd()}) — run from <root>/jesl/`,
      };
    }
    const args = ["run", "cli/main.ts", "run", card];
    if (varsPath) args.push("--in", varsPath);
    const r = spawnSync("bun", args, {
      cwd: process.cwd(), encoding: "utf8", timeout: 540000, maxBuffer: 64 * 1024 * 1024,
    });
    const ms = Date.now() - t0;
    if (r.signal) {
      return {
        exit: 124, stdout: String(r.stdout ?? ""), stderr: String(r.stderr ?? ""),
        json: null, ms,
        error: `killed by signal ${String(r.signal)} (likely the 9-min timeout)`,
      };
    }
    const stdout = String(r.stdout ?? "");
    const stderr = String(r.stderr ?? "");
    let json: RunJson | null = null;
    try {
      const p = JSON.parse(stdout) as {
        verdict?: unknown; results?: unknown; rows?: unknown; journal?: unknown;
      };
      const rawRows: unknown[] = Array.isArray(p.rows)
        ? p.rows
        : Array.isArray(p.journal) ? (p.journal as unknown[]) : [];
      if (typeof p.verdict === "string" && typeof p.results === "object" && p.results !== null) {
        json = {
          verdict: p.verdict,
          results: p.results as Record<string, NodeRes>,
          rows: rawRows as JournalRow[],
        };
      }
    } catch {
      json = null; // stdout unparseable (refusals print "" + token on stderr) — data, not shame
    }
    return { exit: r.status ?? 124, stdout, stderr, json, ms, error: null };
  } catch (e) {
    return {
      exit: -1, stdout: "", stderr: "", json: null, ms: Date.now() - t0,
      error: `spawn failed: ${e instanceof Error ? e.message : String(e)}`,
    };
  }
}

const castFixture = (name: string): CastResult => castCard(CARD, `${FIX}${name}`);

const stubCount = (j: RunJson): number =>
  Object.values(j.results).filter((r) =>
    (r.evidence?.pattern ?? "").endsWith(".stub")).length;

const hasInvokeAndVerdict = (j: RunJson, node: string): boolean => {
  const kinds = j.rows.filter((r) => r.node === node).map((r) => r.kind);
  return kinds.includes("invoke") && kinds.includes("verdict");
};

const allNodesSealed = (j: RunJson, nodes: readonly string[]): boolean =>
  nodes.every((n) => hasInvokeAndVerdict(j, n));

const NODES = [
  "seed", "holder", "l0", "l0gate", "l1", "l1gate", "l2", "l2gate", "receipt", "sink",
] as const;

// Disk round-trip through the observation verb: rows are written as real jsonl
// bytes into the sandbox, read back with rows(), and BOTH copies chain-verify.
// A FAIL here means the journal is not disk-real — the loudest failure there is.
const diskRoundTrip = (
  sb: { write(rel: string, content: string): void; path(...rel: string[]): string },
  file: string,
  live: readonly JournalRow[],
) =>
  Effect.gen(function* () {
    sb.write(file, live.map((r) => JSON.stringify(r)).join("\n") + "\n");
    const exit = yield* Effect.exit(rows(sb.path(file), (l: string) => JSON.parse(l) as JournalRow));
    if (exit._tag === "Failure") return { back: [] as JournalRow[], ok: false };
    const back = exit.value as JournalRow[];
    const ok = back.length === live.length && verifyChain(live) && verifyChain(back);
    return { back, ok };
  });

// Scenario 1 — golden: PASS end to end, sealed journal, intact chain on disk.
const golden = Effect.gen(function* () {
  const c = yield* Effect.sync(() => castFixture("golden-node.json"));
  if (!c.json || c.error) {
    return {
      name: "golden-pass", verdict: "FAIL" as const,
      detail: `no parsable run (exit=${c.exit} err=${c.error ?? "stdout-unparseable"})`,
    };
  }
  const j = c.json;
  const sealed = allNodesSealed(j, NODES);
  const stubs = stubCount(j);
  const disk = yield* withSandbox((sb) => diskRoundTrip(sb, "golden.jsonl", j.rows));
  const pass = c.exit === 0 && j.verdict === "PASS" && sealed && stubs === 0 && disk.ok;
  return {
    name: "golden-pass", verdict: pass ? ("PASS" as const) : ("FAIL" as const),
    detail: `exit=${c.exit} verdict=${j.verdict} rows=${j.rows.length} sealed=${sealed} stubs=${stubs} diskChain=${disk.ok} ${c.ms}ms`,
  };
});

// Scenario 2 — broken-type: FAIL with layer 0 NAMED. The executor writes
// outbound channels unconditionally (core/executor.ts:213-221), so L1/L2 still
// fire — fail-fast is verdict-level, and the journal WITNESSES it: the detail
// records the l1 row count instead of asserting its absence (an absence this
// executor cannot produce is not asserted — that would be theater).
const brokenType = Effect.gen(function* () {
  const c = yield* Effect.sync(() => castFixture("broken-type.json"));
  if (!c.json || c.error) {
    return {
      name: "broken-layer0", verdict: "FAIL" as const,
      detail: `no parsable run (exit=${c.exit} err=${c.error ?? "stdout-unparseable"})`,
    };
  }
  const j = c.json;
  const l0 = j.results["l0"];
  const gate = j.results["l0gate"];
  const anchor = gate?.evidence?.anchor ?? "";
  const named = (l0?.verdict === "FAIL") && gate?.verdict === "FAIL"
    && anchor.includes("l0gate") && anchor.includes("exitCode");
  const l1rows = j.rows.filter((r) => r.node === "l1").length;
  const disk = yield* withSandbox((sb) => diskRoundTrip(sb, "broken.jsonl", j.rows));
  const pass = c.exit === 1 && j.verdict === "FAIL" && named && disk.ok;
  return {
    name: "broken-layer0", verdict: pass ? ("PASS" as const) : ("FAIL" as const),
    detail: `exit=${c.exit} l0=${l0?.verdict} anchor=${anchor} l1rows=${l1rows}(verdict-level cascade, executor.ts:213-221) diskChain=${disk.ok}`,
  };
});

// Scenario 3 — broken-card: L1 casts a schema-less file → the REAL refusal
// token in the L1 stderr bytes, l1gate red, kernel exit 1.
const brokenCard = Effect.gen(function* () {
  const c = yield* Effect.sync(() => castFixture("broken-card.json"));
  if (!c.json || c.error) {
    return {
      name: "brokencard-layer1", verdict: "FAIL" as const,
      detail: `no parsable run (exit=${c.exit} err=${c.error ?? "stdout-unparseable"})`,
    };
  }
  const j = c.json;
  const l1 = j.results["l1"];
  const gate = j.results["l1gate"];
  const errBytes = String((l1?.outputs?.["stderr"] as string | undefined) ?? "");
  const token = errBytes.includes(REFUSAL_TOKEN);
  const l1exit = l1?.outputs?.["exitCode"];
  const disk = yield* withSandbox((sb) => diskRoundTrip(sb, "bcard.jsonl", j.rows));
  const pass = c.exit === 1 && gate?.verdict === "FAIL" && token && disk.ok;
  return {
    name: "brokencard-layer1", verdict: pass ? ("PASS" as const) : ("FAIL" as const),
    detail: `exit=${c.exit} l1exit=${String(l1exit)} token=${token} diskChain=${disk.ok}`,
  };
});

// Scenario 4 — hostile-type: wrong-type production shape → documented token,
// l2gate red, kernel exit 1.
const hostileType = Effect.gen(function* () {
  const c = yield* Effect.sync(() => castFixture("hostile-type.json"));
  if (!c.json || c.error) {
    return {
      name: "hostile-token", verdict: "FAIL" as const,
      detail: `no parsable run (exit=${c.exit} err=${c.error ?? "stdout-unparseable"})`,
    };
  }
  const j = c.json;
  const l2 = j.results["l2"];
  const gate = j.results["l2gate"];
  const errBytes = String((l2?.outputs?.["stderr"] as string | undefined) ?? "");
  const token = errBytes.includes(REFUSAL_TOKEN);
  const l2exit = l2?.outputs?.["exitCode"];
  const disk = yield* withSandbox((sb) => diskRoundTrip(sb, "hostile.jsonl", j.rows));
  const pass = c.exit === 1 && gate?.verdict === "FAIL" && token && disk.ok;
  return {
    name: "hostile-token", verdict: pass ? ("PASS" as const) : ("FAIL" as const),
    detail: `exit=${c.exit} l2exit=${String(l2exit)} token=${token} diskChain=${disk.ok}`,
  };
});

// Scenario 5 — hostile-empty: the vacuous law. An EMPTY vars file casts clean.
const hostileEmpty = Effect.gen(function* () {
  const c = yield* Effect.sync(() => castFixture("hostile-empty.json"));
  if (!c.json || c.error) {
    return {
      name: "hostileempty-pass", verdict: "FAIL" as const,
      detail: `no parsable run (exit=${c.exit} err=${c.error ?? "stdout-unparseable"})`,
    };
  }
  const j = c.json;
  const disk = yield* withSandbox((sb) => diskRoundTrip(sb, "hempty.jsonl", j.rows));
  const pass = c.exit === 0 && j.verdict === "PASS" && disk.ok;
  return {
    name: "hostileempty-pass", verdict: pass ? ("PASS" as const) : ("FAIL" as const),
    detail: `exit=${c.exit} verdict=${j.verdict} rows=${j.rows.length} diskChain=${disk.ok}`,
  };
});

// Scenario 6 — chain-tamper (ADVERSARIAL): a fast REAL cast (scope-check,
// seconds), then one flipped evidence byte must break the chain — while the
// untampered rows verify. Both directions, or the check itself is theater.
const tamper = Effect.gen(function* () {
  const c = yield* Effect.sync(() => castCard("kernels/scope-check/workflow.json"));
  if (!c.json || c.error || c.exit !== 0) {
    return {
      name: "chain-tamper", verdict: "FAIL" as const,
      detail: `baseline cast failed (exit=${c.exit} err=${c.error ?? "none"})`,
    };
  }
  const live = c.json.rows;
  const first = live[0];
  if (!first || live.length < 2) {
    return {
      name: "chain-tamper", verdict: "FAIL" as const,
      detail: `baseline journal too short (${live.length} rows)`,
    };
  }
  const intact = verifyChain(live);
  const forged: JournalRow[] = live.map((r) => ({ ...r }));
  forged[0] = {
    ...(forged[0] as JournalRow),
    evidence: { pattern: "forged", state: "s", anchor: "x" },
  };
  const refused = verifyChain(forged) === false;
  const pass = intact && refused;
  return {
    name: "chain-tamper", verdict: pass ? ("PASS" as const) : ("FAIL" as const),
    detail: `rows=${live.length} intact=${intact} forged-refused=${refused}`,
  };
});

const main = Effect.gen(function* () {
  const outs = yield* runProofs([golden, brokenType, brokenCard, hostileType, hostileEmpty, tamper]);
  printTable(outs);
  return verdictOf(outs);
});

// THE one edge (NN-3): exactly one runPromise, at the caller's bottom.
const code = await Effect.runPromise(main);
process.exit(code);

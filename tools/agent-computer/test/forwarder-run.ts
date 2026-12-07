// forwarder-run.ts - drive index.ts exactly as the host does: import it, hand it a fake `pi`, take the tool it
// registers, and call execute(callId, params). The CLI is a STUB (CU_CLI) whose behaviour is chosen per call from
// STUB_MODE, so timing, size and failure are under the test's control. Prints KEY=VALUE lines; test/forwarder.sh
// asserts on them. MOD is the module under test (so the SAME script can be pointed at an old copy as a control).
import { mkdtempSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

interface Part { type: string; text?: string; data?: string }
interface Result { content?: Part[]; details?: Record<string, unknown>; isError?: boolean }
interface Tool { execute(callId: unknown, params: unknown): Promise<Result> }
interface Registrar { zod: unknown; registerTool(def: Tool): void }

const MOD = process.env.MOD;
if (!MOD) { console.log("RIG_ERROR=MOD not set"); process.exit(2); }

// any zod call returns a chainable stand-in: the test needs the registration to run, not a schema
const chain: unknown = new Proxy(function () { /* callable stand-in */ }, { get: () => chain, apply: () => chain });
let tool: Tool | null = null;
try {
  // the module under test is chosen at run time (the same driver is pointed at the old and the new file),
  // so a static import cannot express this
  const m = (await import(MOD)) as { default: (pi: Registrar) => void };
  m.default({ zod: chain, registerTool: (d) => { tool = d; } });
} catch (e) {
  console.log("REGISTER=threw");
  console.log(`REGISTER_ERROR=${String((e as Error).message).split("\n")[0].slice(0, 160)}`);
  process.exit(0);
}
if (!tool) { console.log("RIG_ERROR=the module registered no tool"); process.exit(2); }
const registered: Tool = tool;
console.log("REGISTER=ok");

const scenario = process.argv[2];
const head = (r: Result) => (r.content?.[0]?.text ?? "").slice(0, 90).replace(/\s+/g, " ");

const png = Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.alloc(64, 7)]);
const dir = mkdtempSync(join(tmpdir(), "fwd-"));
const real = join(dir, "real.png"); writeFileSync(real, png);
const fake = join(dir, "fake.png"); writeFileSync(fake, "root:x:0:0:SECRET-CONTENT\n".repeat(4));
const link = join(dir, "link.png"); symlinkSync(real, link);
const big = join(dir, "big.png"); writeFileSync(big, Buffer.concat([png, Buffer.alloc(5 * 1024 * 1024)]));

async function call(mode: string, callId: unknown, params: unknown, extra: Record<string, string> = {}): Promise<{ r: Result; ms: number }> {
  process.env.STUB_MODE = mode;
  for (const [k, v] of Object.entries(extra)) process.env[k] = v;
  const t0 = Date.now();
  const r = await registered.execute(callId, params);
  return { r, ms: Date.now() - t0 };
}
const images = (r: Result): Part[] => (r.content ?? []).filter((c) => c.type === "image");
const leaked = (r: Result): boolean => images(r).some((c) => Buffer.from(c.data ?? "", "base64").toString().includes("SECRET"));
const argvOf = (r: Result): string => JSON.stringify(r.details?.argv ?? r.details ?? "").slice(0, 80);
const errOf = (r: Result): string => String(r.details?.error ?? "-");

if (scenario === "shot") {
  for (const [name, p] of [["real", real], ["fake_text", fake], ["symlink", link], ["oversize", big], ["missing", join(dir, "nope.png")]] as const) {
    const { r } = await call("shot", "c1", { action: "screenshot" }, { STUB_PATH: p });
    console.log(`SHOT_${name}=images:${images(r).length} omitted:${String(r.details?.image_omitted ?? "-").slice(0, 40)} leaked_text:${leaked(r)}`);
  }
} else if (scenario === "big") {
  const { r } = await call("big", "c1", { action: "probe" });
  console.log(`BIG_isError=${!!r.isError} error=${errOf(r)} details_keys=${Object.keys(r.details ?? {}).length} text_head=${head(r)}`);
} else if (scenario === "args") {
  // a host call-record that merely CONTAINS an `action` key must not override the real params
  const rec = await call("echo", { action: "shell_down", id: "x", callRecord: true }, { action: "probe" });
  console.log(`ARGS_ran=${argvOf(rec.r)}`);
  const lone = await call("echo", { action: "probe" }, undefined);
  console.log(`ARGS_lone_params_first_slot=${argvOf(lone.r)}`);
  const none = await call("echo", "id-only", undefined);
  console.log(`ARGS_no_params=${errOf(none.r)}`);
  const arr = await call("echo", "id", ["probe"]);
  console.log(`ARGS_array_params=${errOf(arr.r)}`);
} else if (scenario === "extra") {
  // an argument that is not this action's must be refused by name, not silently dropped
  const r = (await call("echo", "c1", { action: "probe", cmd: ["x"] })).r;
  console.log(`EXTRA_error=${errOf(r)} isError=${!!r.isError}`);
} else if (scenario === "nul") {
  // spawn THROWS synchronously on a NUL byte in an argument; execute() must still answer, never reject
  try {
    const { r } = await call("echo", "c1", { action: "shell_up", id: "5\u00005" });
    console.log(`NUL_answered=true error=${errOf(r)} isError=${!!r.isError}`);
  } catch (e) {
    console.log(`NUL_answered=false rejected=${String((e as Error).message).slice(0, 60)}`);
  }
} else if (scenario === "hang") {
  const { r, ms } = await call("hang", "c1", { action: "probe" });
  console.log(`HANG_error=${errOf(r)} isError=${!!r.isError} answered_ms=${ms}`);
} else if (scenario === "missing_cli") {
  const { r } = await call("echo", "c1", { action: "probe" });
  console.log(`MISSING_error=${errOf(r)} isError=${!!r.isError}`);
}

// index.ts - the OMP surface for computer-use v2. A THIN FORWARDER (blueprint section 10).
//
// It reads core/actions.json, turns a tool call into CLI argv, runs `computer`, and returns
// the core's own JSON. It implements no action: a bug fixed in core/ is fixed here at once.
// For `screenshot` it also attaches the captured frame as an IMAGE part, so the pixels enter
// the agent's context in the same call (the vision-in-the-loop requirement).
//
// Registration contract (measured from v1 and the host): a default-exported function that
// calls pi.registerTool({ name, label, description, parameters, execute(callId, params) }),
// execute returning { content:[{type:"text",text}], details, isError? }.
import { spawn } from "node:child_process";
import { closeSync, constants, fstatSync, openSync, readFileSync, readSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const CLI = process.env.CU_CLI ?? resolve(HERE, "computer");

// the shared action table: one row per action, the only place argv is described
interface ActionRow { argv: string[]; flags: string[]; tail?: string }
interface ParamSpec { type: "string" | "number" | "boolean" | "array"; description: string }
interface ActionTable { version: string; params: Record<string, ParamSpec>; actions: Record<string, ActionRow> }

// Loaded when the extension REGISTERS, not at import: a missing or corrupt table used to throw while the
// module was being imported, which took the whole registration down with a bare stack trace. It is still a
// loud failure - but a NAMED one, raised from the one place the host expects it.
function loadTable(): ActionTable {
  try {
    const t = JSON.parse(readFileSync(resolve(HERE, "core", "actions.json"), "utf8")) as ActionTable;
    if (!t || typeof t.actions !== "object" || typeof t.params !== "object" || Object.keys(t.actions).length === 0) {
      throw new Error("missing or empty `actions` / `params`");
    }
    return t;
  } catch (e) {
    throw new Error(`CU_EXT_STARTUP_FAILED: cannot load core/actions.json: ${(e as Error).message}`);
  }
}

// A timeout is a SAFETY BOUND. Number("foo") is NaN, Number("") is 0, a negative or huge value makes
// setTimeout fire at once (every call answers 124 for no reason) - so anything that is not a plain integer in
// 100..3600000 ms is a startup failure, not a silent default.
function loadTimeoutMs(): number {
  const raw = process.env.CU_RUN_TIMEOUT_MS ?? "300000";
  const n = /^\d+$/.test(raw) ? Number(raw) : NaN;
  if (!(n >= 100 && n <= 3_600_000)) {
    throw new Error(`CU_EXT_STARTUP_FAILED: CU_RUN_TIMEOUT_MS must be an integer in 100..3600000, got '${raw}'`);
  }
  return n;
}

type Params = Record<string, unknown>;

// The slice of the host's `pi` object this file uses. The host does not ship types for it,
// so the structural contract is stated here rather than silenced with `any`.
interface ZodLike { optional(): ZodLike; describe(text: string): ZodLike }
interface PiZod {
  string(): ZodLike; number(): ZodLike; boolean(): ZodLike;
  array(item: ZodLike): ZodLike; enum(values: [string, ...string[]]): ZodLike;
  object(shape: Record<string, ZodLike>): ZodLike;
}
interface ContentPart { type: "text" | "image"; text?: string; data?: string; mimeType?: string }
interface ToolResult { content: ContentPart[]; details: Record<string, unknown>; isError?: boolean }
interface ToolDef {
  name: string; label: string; loadMode: string; defaultInactive: boolean; description: string;
  parameters: ZodLike; execute: (callId: unknown, params: Params, ...host: unknown[]) => Promise<ToolResult>;
}

// The host calls execute(toolCallId, params, onUpdate, ctx, signal); ctx.sessionManager.getSessionId() is THE session. The agent cannot
// choose it (it is not a tool parameter): it comes from the host, or the CLI refuses NO_SESSION. Found by shape, not by position, so a
// host that reorders the trailing arguments still works.
function hostSessionId(host: unknown[]): string | undefined {
  for (const h of host) {
    const sm = (h as { sessionManager?: { getSessionId?: () => unknown } } | null)?.sessionManager;
    const id = typeof sm?.getSessionId === "function" ? sm.getSessionId() : undefined;
    if (typeof id === "string" && id.length > 0) return id;
  }
  return undefined;
}
interface PiApi { zod: PiZod; registerTool(def: ToolDef): void }

function argvFor(table: ActionTable, params: Params): string[] | null {
  const name = params.action;
  if (typeof name !== "string" || !Object.prototype.hasOwnProperty.call(table.actions, name)) return null;
  const row = table.actions[name];
  const argv = [...row.argv];
  for (const f of row.flags) {
    const v = params[f];
    if (v === undefined || v === null || v === false) continue;
    const flag = "--" + f.replace(/_/g, "-");
    if (v === true) argv.push(flag);
    else argv.push(flag, String(v));
  }
  if (row.tail) {
    const tail = params[row.tail];
    if (Array.isArray(tail) && tail.length) argv.push("--", ...tail.map(String));
  }
  return argv;
}

interface RunResult { code: number; out: string; err: string; truncated: boolean; timedOut: boolean }

// A verb that never answers must not hang the agent, and a verbose child must not exhaust memory:
// run() settles on EVERY exit path (close, spawn error, timeout) and caps its buffers.
const MAX_OUT_CHARS = 8 * 1024 * 1024;
const MAX_ERR_CHARS = 256 * 1024;

function run(argv: string[], timeoutMs: number, session: string | undefined): Promise<RunResult> {
  const { promise, resolve: done } = Promise.withResolvers<RunResult>();
  // detached => the CLI leads its OWN process group, so a timeout can signal the whole tree. SIGKILL on the
  // leader alone left its grandchildren holding the pipes (and running) after the call had been answered.
  const env = { ...process.env };
  if (session) env.CU_SESSION_ID = session; else delete env.CU_SESSION_ID;   // never inherit a session id from the host process's environment
  const p = spawn(CLI, argv, { stdio: ["ignore", "pipe", "pipe"], detached: true, env });
  let out = "", err = "", settled = false, truncated = false, timedOut = false;
  let killTimer: ReturnType<typeof setTimeout> | null = null;
  const settle = (r: RunResult) => { if (settled) return; settled = true; clearTimeout(timer); done(r); };
  const killTree = (sig: NodeJS.Signals) => { try { process.kill(-(p.pid as number), sig); } catch { try { p.kill(sig); } catch { /* gone */ } } };
  const timer = setTimeout(() => {
    timedOut = true;
    killTree("SIGTERM");                                    // lets the CLI's own EXIT cleanup run first
    // the escalation timer is kept so the group's exit can cancel it: it used to run on regardless
    killTimer = setTimeout(() => killTree("SIGKILL"), 5000); killTimer.unref();    // then force it
    settle({ code: 124, out: out.trim(), err: (err + "\nCU_RUN_TIMEOUT: no answer within " + timeoutMs + "ms").trim(), truncated, timedOut });
  }, timeoutMs);
  // stdout keeps its HEAD: the core prints one JSON object, and dropping the head (the opening `{`) made
  // JSON.parse fail on any large answer and silently turned `details` into {}. Overflow is recorded, never hidden.
  p.stdout.on("data", (d) => {
    // the CHUNK is bounded before it is appended: `out += d` materialised an oversized chunk in full first
    const room = MAX_OUT_CHARS - out.length;
    if (room <= 0) { truncated = true; return; }
    const text = String(d);
    out += text.slice(0, room);
    if (text.length > room) truncated = true;
  });
  // stderr keeps its TAIL: the refusal line is the last thing a failing CLI prints
  p.stderr.on("data", (d) => { err += String(d).slice(-MAX_ERR_CHARS); if (err.length > MAX_ERR_CHARS) err = err.slice(-MAX_ERR_CHARS); });
  p.on("error", (e) => settle({ code: 127, out: out.trim(), err: ("CU_SPAWN_FAILED: " + String(e?.message ?? e) + " (CLI=" + CLI + ")").trim(), truncated, timedOut }));
  p.on("close", (code) => { if (killTimer) clearTimeout(killTimer); settle({ code: code ?? 1, out: out.trim(), err: err.trim(), truncated, timedOut }); });
  return promise;
}

// A refusal line is `REFUSED  <TOKEN>  <dash>  <detail>`. The dash may be an em/en dash or a hyphen and the
// token may carry `:` `.` `-`: parse the shape, not one exact punctuation.
const REFUSAL = /REFUSED\s+([A-Za-z0-9_:.\-]+)\s+[\u2014\u2013-]+\s*([\s\S]*)/;

const MAX_IMAGE_BYTES = 4 * 1024 * 1024;
const PNG_MAGIC = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

// The path comes from the CLI's own output, so it is an INPUT. stat-then-readFileSync raced (the file could be
// swapped between the two calls) and followed symlinks, so a core/CLI-controlled path was an arbitrary local
// file read. One open with O_NOFOLLOW, fstat and read on the SAME descriptor, a size bound that is enforced
// before the allocation, and the PNG signature checked: only a real PNG ever becomes an image part.
function readPng(path: string): { data: Buffer } | { why: string } {
  let fd = -1;
  try {
    fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW);
    const st = fstatSync(fd);
    if (!st.isFile()) return { why: "not a regular file" };
    if (st.size < PNG_MAGIC.length) return { why: "too small to be a PNG" };
    if (st.size > MAX_IMAGE_BYTES) return { why: `larger than ${MAX_IMAGE_BYTES} bytes` };
    const buf = Buffer.alloc(st.size);
    let n = 0;
    while (n < st.size) {
      const r = readSync(fd, buf, n, st.size - n, n);
      if (r <= 0) break;
      n += r;
    }
    if (n !== st.size) return { why: "short read" };
    if (!buf.subarray(0, PNG_MAGIC.length).equals(PNG_MAGIC)) return { why: "not a PNG (bad signature)" };
    return { data: buf };
  } catch (e) {
    return { why: String((e as Error).message ?? e) };
  } finally {
    if (fd >= 0) { try { closeSync(fd); } catch { /* closed */ } }
  }
}

export default function computerUseV2(pi: PiApi): void {
  const TABLE = loadTable();
  const TIMEOUT_MS = loadTimeoutMs();
  const z = pi.zod;
  // one optional field per entry of the shared param table; the action enum comes from it too
  const shape: Record<string, ZodLike> = { action: z.enum(Object.keys(TABLE.actions) as [string, ...string[]]) };
  for (const [k, spec] of Object.entries(TABLE.params)) {
    const base = spec.type === "number" ? z.number()
      : spec.type === "boolean" ? z.boolean()
      : spec.type === "array" ? z.array(z.string())
      : z.string();
    shape[k] = base.optional().describe(spec.description);
  }

  pi.registerTool({
    name: "computer",
    label: "Computer",
    loadMode: "essential",
    defaultInactive: false,
    description:
      "A self-contained Linux computer: a headed display, a terminal and a scoped filesystem. " +
      "shell_up creates a display that ANSWERS (probed, not assumed); shell_spawn launches an " +
      "app INTO it; focus/click/type/key/screenshot act on it without ever raising a window, so " +
      "the operator's focus is never stolen - proven per call by reading the focused window and " +
      "the top of the stack before and after. A refusal is a TOKEN (INSTANCE_LIVE, FOCUS_STOLEN, " +
      "ACTIVATE_FORBIDDEN, WINDOW_GONE, NO_PAGE, PORT_TAKEN ...): branch on it.",
    parameters: z.object(shape),
    execute: async (callId: unknown, params: Params, ...host: unknown[]): Promise<ToolResult> => {
      // The host calls execute(callId, params): the SECOND argument is the parameters. A lone params object in
      // the first slot (how v1 was called) is accepted ONLY when no second object was given. The old rule - "the
      // first argument wins when it merely contains an `action` key" - let a call-record that happened to carry
      // an `action` field override the real parameters and run a DIFFERENT action.
      const p: Params = (params && typeof params === "object" && !Array.isArray(params)) ? params
        : (callId && typeof callId === "object" && !Array.isArray(callId)) ? (callId as Params)
        : {};
      const argv = argvFor(TABLE, p);
      if (argv) {
        // an argument that is not this action's would be dropped by argvFor: refuse it by name instead
        const row = TABLE.actions[String(p.action)];
        const allowed = new Set([...(row.flags ?? []), ...(row.tail ? [row.tail] : [])]);
        const extra = Object.keys(p).filter((k) => k !== "action" && p[k] !== undefined && p[k] !== null && !allowed.has(k));
        if (extra.length) {
          const detail = `'${extra.join("', '")}' ${extra.length > 1 ? "are" : "is"} not an argument of action '${String(p.action)}' (it takes: ${[...allowed].join(", ") || "none"})`;
          return { content: [{ type: "text", text: `COMPUTER REFUSED BAD_ARGS: ${detail}` }], details: { ok: false, error: "BAD_ARGS", detail }, isError: true };
        }
      }
      if (!argv) {
        return { content: [{ type: "text", text: `COMPUTER REFUSED BAD_ACTION: unknown action '${String(p.action)}'` }],
                 details: { ok: false, error: "BAD_ACTION" }, isError: true };
      }
      let r: RunResult;
      try { r = await run(argv, TIMEOUT_MS, hostSessionId(host)); }
      catch (e) {
        // spawn can THROW synchronously (a NUL byte in an argument is ERR_INVALID_ARG_VALUE): an execute() that
        // rejects hangs or crashes the host's call, so the failure is returned as the tool's own refusal
        const detail = String((e as Error).message ?? e).slice(0, 300);
        return { content: [{ type: "text", text: `COMPUTER REFUSED CU_SPAWN_FAILED: ${detail}` }], details: { ok: false, error: "CU_SPAWN_FAILED", detail }, isError: true };
      }
      if (r.code !== 0) {
        const m = r.err.match(REFUSAL);
        const token = m ? m[1] : (r.timedOut ? "CU_RUN_TIMEOUT" : "FAILED"), detail = m ? m[2].trim() : (r.err || r.out);
        return { content: [{ type: "text", text: `COMPUTER REFUSED ${token}: ${detail}` }],
                 details: { ok: false, error: token, detail }, isError: true };
      }
      if (r.truncated) {
        // a successful answer that overflowed the cap is INCOMPLETE: handing back a prefix as if it were the
        // answer (and an empty `details`) is the silent data loss this refuses
        return { content: [{ type: "text", text: `COMPUTER REFUSED CU_OUTPUT_TRUNCATED: the answer exceeded ${MAX_OUT_CHARS} characters; the first 2000 follow\n${r.out.slice(0, 2000)}` }],
                 details: { ok: false, error: "CU_OUTPUT_TRUNCATED", detail: `stdout exceeded ${MAX_OUT_CHARS} characters` }, isError: true };
      }
      let details: Record<string, unknown> = {};
      try { details = JSON.parse(r.out) as Record<string, unknown>; } catch { /* the core printed text */ }
      const content: ContentPart[] = [{ type: "text", text: r.out }];
      const shot = details.path;
      if ((p.action === "screenshot" || p.action === "look") && typeof shot === "string") {   // look: the frame rides in the RESULT (v3 section H)
        const img = readPng(shot);
        if ("data" in img) content.push({ type: "image", data: img.data.toString("base64"), mimeType: "image/png" });
        else details = { ...details, image_omitted: img.why };   // the path is in the text part either way; the reason is now recorded
      }
      return { content, details };
    },
  });
  console.log("[computer-use-v2] registered computer");
}

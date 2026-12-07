#!/usr/bin/env node
// server.mjs - the MCP surface. A THIN FORWARDER over the CLI (blueprint 7D, risk R7).
//
// It reads core/actions.json, turns a tools/call into CLI argv, runs `computer`, and
// returns { ok, text, details } - or, on a refusal, { ok:false, error:"<TOKEN>", detail }.
// It implements no action itself, so a bug fixed in the core is fixed here too, and a
// foreign runtime (a web agent, Gro, GLM) can branch on `error` because it is a token.
//
// stdio, newline-delimited JSON-RPC 2.0. No dependencies.

import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const CLI = process.env.CU_MCP_CLI ?? resolve(HERE, "..", "computer");

// A timeout is a SAFETY BOUND: Number("foo") is NaN, Number("") is 0, a negative or huge value makes
// setTimeout fire at once - every call would answer MCP_TIMEOUT for no reason. Anything that is not a
// plain integer in 100..3600000 ms is a loud startup failure, not a silent default.
const RAW_TIMEOUT = process.env.CU_MCP_TIMEOUT_MS ?? "300000";
const RUN_TIMEOUT_MS = /^\d+$/.test(String(RAW_TIMEOUT)) ? Number(RAW_TIMEOUT) : NaN;
if (!(RUN_TIMEOUT_MS >= 100 && RUN_TIMEOUT_MS <= 3600000)) {
  console.error(`CU_MCP_STARTUP_FAILED: CU_MCP_TIMEOUT_MS must be an integer in 100..3600000, got '${RAW_TIMEOUT}'`);
  process.exit(2);
}
const MAX_LINE = 1 << 20;   // a JSON-RPC line over 1 MiB is refused, not buffered forever

// A missing or malformed action table is a named startup failure - not an uncaught exception with no hint.
let TABLE;
try {
  TABLE = JSON.parse(readFileSync(resolve(HERE, "..", "core", "actions.json"), "utf8"));
  if (!TABLE || typeof TABLE.actions !== "object" || typeof TABLE.params !== "object") throw new Error("missing `actions` or `params`");
} catch (e) {
  console.error(`CU_MCP_STARTUP_FAILED: cannot load core/actions.json: ${e.message}`);
  process.exit(2);
}

const names = Object.keys(TABLE.actions);
const properties = { action: { type: "string", enum: names, description: "the action to run" } };
for (const [k, v] of Object.entries(TABLE.params)) properties[k] = v;

const TOOL = {
  name: "computer",
  description:
    "A self-contained Linux computer: a headed display, a terminal and a scoped filesystem. " +
    "shell_up creates a display that ANSWERS; shell_spawn launches an app INTO it; the drive " +
    "actions (focus/click/type/key/screenshot) act on it WITHOUT raising a window, so the " +
    "operator's focus is never stolen - proven per call by a behavioural probe. A refusal is " +
    "a TOKEN in `error`, never prose: branch on it.",
  inputSchema: { type: "object", properties, required: ["action"], additionalProperties: false },
};

const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

// Validate against the table BEFORE spawning. `String(v)` on an object gave "[object Object]" and on an
// array "a,b", both forwarded to the CLI as if they were arguments. BAD_ACTION stays the token for an unknown
// action (the gate pins it); everything else malformed is BAD_ARGS. Returns [token, detail] or null.
function validate(p) {
  if (p === null || typeof p !== "object" || Array.isArray(p)) return ["BAD_ARGS", "arguments must be an object"];
  if (typeof p.action !== "string" || !own(TABLE.actions, p.action)) return ["BAD_ACTION", `unknown action '${p.action}'`];
  // the argument must belong to THIS action: validate() accepted any globally-known param for any action, but
  // argvFor() forwards only the row's flags and tail, so `cmd` on `click` passed and was silently dropped - the
  // caller believed it had been honoured
  const row = TABLE.actions[p.action];
  const allowed = new Set([...(row.flags ?? []), ...(row.tail ? [row.tail] : [])]);
  for (const [k, v] of Object.entries(p)) {
    if (k === "action") continue;
    const spec = own(properties, k) ? properties[k] : null;     // own keys only: "constructor" must not pass
    if (!spec) return ["BAD_ARGS", `unknown argument '${k}' (additionalProperties is false)`];
    if (v !== undefined && v !== null && !allowed.has(k)) return ["BAD_ARGS", `'${k}' is not an argument of action '${p.action}' (it takes: ${[...allowed].join(", ") || "none"})`];
    if (v === undefined || v === null) continue;
    if (spec.type === "number" && !(typeof v === "number" && Number.isFinite(v))) return ["BAD_ARGS", `'${k}' must be a finite number`];
    if (spec.type === "boolean" && typeof v !== "boolean") return ["BAD_ARGS", `'${k}' must be a boolean`];
    // a bare integer for a string param (an instance id sent as 5) is harmless and common; an object or array is not
    if (spec.type === "string" && !(typeof v === "string" || (typeof v === "number" && Number.isFinite(v)))) return ["BAD_ARGS", `'${k}' must be a string`];
    if (spec.type === "array" && !(Array.isArray(v) && v.every((e) => typeof e === "string" || typeof e === "number"))) return ["BAD_ARGS", `'${k}' must be an array of strings`];
  }
  return null;
}

// action + params -> CLI argv, from the table alone
function argvFor(params) {
  const row = TABLE.actions[params.action];
  const argv = [...row.argv];
  for (const f of row.flags) {
    const v = params[f];
    if (v === undefined || v === null || v === false) continue;
    const flag = "--" + f.replace(/_/g, "-");
    if (v === true) argv.push(flag); else argv.push(flag, String(v));
  }
  if (row.tail) {
    const tail = params[row.tail];
    if (Array.isArray(tail) && tail.length) argv.push("--", ...tail.map(String));
  }
  return argv;
}

// A stdio MCP server process serves ONE client, so that client is ONE session: the launcher passes CU_SESSION_ID, and a client that does not
// gets a session minted from this process (isolated by default - never a shared "default instance"). The model cannot set it: it is not a
// tool argument, and the CLI is spawned with it in the environment.
const SESSION_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{3,79}$/.test(process.env.CU_SESSION_ID ?? "")
  ? process.env.CU_SESSION_ID
  : `mcp-${process.pid}-${Date.now().toString(36)}`;

function run(argv) {
  const { promise, resolve: done } = Promise.withResolvers();
  // detached => the CLI leads its OWN process group, so a timeout can signal the whole tree: killing only the
  // CLI left its grandchildren holding the stdout pipe, `close` never fired and the call never answered.
  const c = spawn(CLI, argv, { stdio: ["ignore", "pipe", "pipe"], detached: true, env: { ...process.env, CU_SESSION_ID: SESSION_ID } });
  let out = "", err = "", settled = false, timedOut = false;
  const settle = (r) => { if (settled) return; settled = true; clearTimeout(timer); done(r); };
  const killTree = (sig) => { try { process.kill(-c.pid, sig); } catch { try { c.kill(sig); } catch { /* already gone */ } } };
  const timer = setTimeout(() => {
    timedOut = true;
    killTree("SIGTERM");                                   // lets the CLI's own EXIT cleanup run first
    setTimeout(() => killTree("SIGKILL"), 5000).unref();   // then force it
    settle({ code: 124, timedOut: true, out: out.trim(), err: err.trim() });   // answer NOW, never wait on a pipe
  }, RUN_TIMEOUT_MS);
  // keep the TAIL of a runaway stream: the refusal line is the last thing a failing CLI prints
  // the tail is kept, and the CHUNK is bounded before it is appended: `s += chunk` materialised a whole oversized
  // chunk first, so one big write defeated the cap for as long as it took to slice
  const cap = (s, chunk, max) => { s += String(chunk).slice(-max); return s.length > max ? s.slice(-max) : s; };
  c.stdout.on("data", (d) => { out = cap(out, d, 1 << 20); });
  c.stderr.on("data", (d) => { err = cap(err, d, 1 << 18); });
  // a missing or non-executable CLI emits `error` (ENOENT/EACCES); with no listener that is an uncaught
  // exception that kills the server, and the promise never settles
  c.on("error", (e) => settle({ code: 127, spawnError: String(e), out, err }));
  c.on("close", (code) => settle({ code: code ?? 1, timedOut, out: out.trim(), err: err.trim() }));
  return promise;
}

// A refusal line is `REFUSED  <TOKEN>  <dash>  <detail>`. The dash may be an em/en dash or a hyphen and the
// token may carry `:` `.` `-`: parse the shape, not one exact punctuation, and keep every detail line.
const REFUSAL = /REFUSED\s+([A-Za-z0-9_:.\-]+)\s+[\u2014\u2013-]+\s*([\s\S]*)/;

async function callTool(params) {
  const bad = validate(params);
  if (bad) return { ok: false, error: bad[0], detail: bad[1] };
  const r = await run(argvFor(params));
  if (r.spawnError) return { ok: false, error: "CLI_SPAWN_FAILED", detail: `${r.spawnError} (CLI=${CLI})` };
  if (r.timedOut) return { ok: false, error: "MCP_TIMEOUT", detail: `action '${params.action}' did not answer within ${RUN_TIMEOUT_MS}ms and was killed` };
  if (r.code === 0) {
    let details = null;
    try { details = JSON.parse(r.out); } catch { try { details = JSON.parse(r.out.split("\n").pop()); } catch { /* the core printed text, not JSON */ } }
    return { ok: true, text: r.out, details };
  }
  const m = r.err.match(REFUSAL);
  if (m) return { ok: false, error: m[1], detail: m[2].trim().slice(0, 1200) };
  return { ok: false, error: "FAILED", detail: (r.err || r.out || `exit ${r.code}`).slice(0, 1200) };
}

const send = (o) => process.stdout.write(JSON.stringify(o) + "\n");

async function handle(msg) {
  try {
    if (msg.method === "initialize") {
      send({ jsonrpc: "2.0", id: msg.id, result: {
        protocolVersion: msg.params?.protocolVersion ?? "2024-11-05",
        capabilities: { tools: {} },
        serverInfo: { name: "computer-use", version: TABLE.version },
      } });
    } else if (msg.method === "tools/list") {
      send({ jsonrpc: "2.0", id: msg.id, result: { tools: [TOOL] } });
    } else if (msg.method === "tools/call") {
      const r = await callTool(msg.params?.arguments);
      send({ jsonrpc: "2.0", id: msg.id, result: { content: [{ type: "text", text: JSON.stringify(r) }], isError: !r.ok } });
    } else if (msg.method === "ping") {
      send({ jsonrpc: "2.0", id: msg.id, result: {} });
    } else if (msg.id !== undefined && !String(msg.method ?? "").startsWith("notifications/")) {
      send({ jsonrpc: "2.0", id: msg.id, error: { code: -32601, message: `unknown method ${msg.method}` } });
    }
  } catch (e) {
    if (msg?.id !== undefined) send({ jsonrpc: "2.0", id: msg.id, error: { code: -32603, message: String(e?.message || e) } });
  }
}

// FRAMING. The `data` handler used to be `async` and awaited callTool while mutating the shared `buf`: a second
// chunk arriving during that await re-entered the loop on a half-consumed buffer. The handler is now
// SYNCHRONOUS - it only frames and dispatches - and only tools/call is SERIALIZED (instances share a display
// and a port space); initialize, tools/list and ping answer at once, so a healthy server never looks hung
// behind a long action.
let callChain = Promise.resolve();
let buf = "";
let discarding = false;     // inside an oversized line: drop input up to its newline, answering ONCE
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => {
  if (discarding) {
    const nl = chunk.indexOf("\n");
    if (nl < 0) return;                    // still inside the oversized line
    chunk = chunk.slice(nl + 1);
    discarding = false;
  }
  buf += chunk;
  if (buf.length > MAX_LINE && buf.indexOf("\n") < 0) {
    buf = ""; discarding = true;           // one error for the whole line, not one per chunk
    send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error: line exceeds 1 MiB" } });
    return;
  }
  let i;
  while ((i = buf.indexOf("\n")) >= 0) {
    const line = buf.slice(0, i); buf = buf.slice(i + 1);
    if (!line.trim()) continue;
    if (line.length > MAX_LINE) { send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error: line exceeds 1 MiB" } }); continue; }
    let msg;
    try { msg = JSON.parse(line); }
    catch { send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error: not valid JSON" } }); continue; }
    // null, a number, a string or an array parses fine and then threw on `msg.method` outside any try/catch
    if (msg === null || typeof msg !== "object" || Array.isArray(msg)) {
      send({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "invalid request: a JSON-RPC message must be a JSON object" } }); continue;
    }
    if (msg.method === "tools/call") callChain = callChain.then(() => handle(msg)).catch((e) => console.error("MCP_CALL_FAILED", String(e)));
    else handle(msg);
  }
});

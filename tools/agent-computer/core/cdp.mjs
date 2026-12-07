#!/usr/bin/env node
// cdp.mjs - drive a BROWSER window through the DevTools protocol, never through X.
//
// WHY (blueprint section 7A, the drive/capture invariant):
//   "for a BROWSER window the capture goes through Page.captureScreenshot, which is
//    in-process and therefore CANNOT raise the window. The X path is used only for
//    non-browser windows."
// CDP dispatches events INTO the page's own event loop. The window manager is never
// consulted, so nothing is raised or focused. MEASURED on a replica display: screenshot,
// click, type and evaluate each left the operator's focus and stack untouched.
//
// Usage: node cdp.mjs <port> <verb> [args...]       (JSON on stdout, exit 0)
//   targets                       list the page targets
//   screenshot <out.png>          Page.captureScreenshot
//   click <x> <y> [button]        Input.dispatchMouseEvent (page CSS pixels)
//   type <text>                   Input.dispatchKeyEvent per character
//   key <name|ctrl+a|...>         one key chord
//   evaluate <expression>         Runtime.evaluate, awaitPromise, returnByValue
//   wait-load [ms]                resolve when document.readyState is complete
// Env: CDP_URL_CONTAINS selects the target whose URL contains this substring.
// A refusal prints "REFUSED  <TOKEN>  —  <detail>" (two spaces, an EM DASH, two spaces) on stderr and exits 1.

import { lstatSync, writeFileSync } from "node:fs";

const [port, verb, ...args] = process.argv.slice(2);
const refuse = (token, detail) => { console.error(`REFUSED  ${token}  —  ${detail}`); process.exit(1); };
// THE ANSWER IS WRITTEN WHOLE, THEN THE PROCESS EXITS (2026-11-06). `console.log(x); process.exit(0)` exits before node has flushed a
// PIPED stdout: measured, `verify`'s chart probe answer (9.8 KB since the IDE frames all 508 bars) reached the caller cut at exactly
// 8192 bytes, jq could not parse it, and `verify` refused CDP_UNREADABLE with no detail - on every surface, whenever the reader was
// fast (it passed under strace/bash -x, which slowed the reader). Exit from the write's own completion callback instead.
const answer = (obj) => process.stdout.write(JSON.stringify(obj) + "\n", () => process.exit(0));
if (!port || !verb) refuse("BAD_ARGS", "usage: cdp.mjs <port> <verb> [args...]");
if (!/^[0-9]+$/.test(port) || Number(port) < 1 || Number(port) > 65535) refuse("BAD_ARGS", `the port must be 1..65535, got '${port}'`);

// Any rejection that reaches the top level (a CDP_TIMEOUT / CDP_CLOSED / CDP_PROTOCOL from call(), a write that
// throws) used to exit with an unhandled-rejection STACK TRACE instead of the `REFUSED  <TOKEN>  —  <detail>` the
// callers parse. An error message that starts with an UPPER_CASE token keeps it as the refusal token.
const die = (e) => {
  const msg = String(e?.message ?? e);
  const m = msg.match(/^([A-Z][A-Z0-9_]+):\s*([\s\S]*)/);
  refuse(m ? m[1] : "CDP_FAILED", (m ? m[2] : msg).slice(0, 240));
};
process.on("uncaughtException", die);
process.on("unhandledRejection", die);

async function listTargets() {
  const r = await fetch(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.timeout(3000) });
  return r.json();
}

async function pickTarget() {
  const want = process.env.CDP_URL_CONTAINS || "";
  let last = "no attempt", seen = [];
  for (let i = 0; i < 40; i++) {
    try {
      const list = await listTargets();
      seen = list.map((t) => `${t.type}:${t.url}`);
      const pages = list.filter((t) => t.type === "page" && t.webSocketDebuggerUrl);
      const hit = (want ? pages.find((t) => (t.url || "").includes(want)) : pages[0]);
      if (hit) return hit;
      last = `CDP :${port} reachable, no matching page target`;
    } catch (e) {
      last = `CDP :${port} unreachable — ${String(e.message || e).slice(0, 80)}`;
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  refuse("NO_PAGE", `${last}; targets: ${JSON.stringify(seen)}`);
}

if (verb === "targets") {
  try { answer({ ok: true, port: Number(port), targets: await listTargets() }); await new Promise(() => {}); }
  catch (e) { refuse("NO_PAGE", `CDP :${port} unreachable — ${String(e.message || e).slice(0, 80)}`); }
}

const target = await pickTarget();
const ws = new WebSocket(target.webSocketDebuggerUrl);
// the open has a DEADLINE: a target that accepts the TCP connection and never completes the handshake used to block here
// forever, past every other timeout in this file
await new Promise((res, rej) => {
  const t = setTimeout(() => { try { ws.close(); } catch { /* not open yet */ } rej(new Error("websocket open timed out after 10000ms")); }, 10000);
  ws.onopen = () => { clearTimeout(t); res(); };
  ws.onerror = () => { clearTimeout(t); rej(new Error("websocket error")); };
})
  .catch((e) => refuse("NO_PAGE", `cannot open the target websocket: ${e.message}`));

let seq = 0;
const pending = new Map();
const failPending = (reason) => {
  for (const [id, { reject, timer }] of pending) {
    clearTimeout(timer);
    reject(new Error(reason));
    pending.delete(id);
  }
};
ws.onmessage = (ev) => {
  let m;
  try { m = JSON.parse(ev.data); } catch {
    failPending("CDP_BAD_FRAME: malformed JSON from the target");
    return;
  }
  if (m.id && pending.has(m.id)) {
    const { resolve, reject, timer, method } = pending.get(m.id);
    clearTimeout(timer);
    pending.delete(m.id);
    // a protocol-level `{id, error:{code,message}}` is a FAILED call: resolving it let a failed screenshot or
    // evaluate read as success (or as a generic CAPTURE_FAILED that lost the target's own reason)
    if (m.error) reject(new Error(`CDP_PROTOCOL: ${method} failed: ${m.error.code} ${m.error.message}`));
    else resolve(m);
  }
};
ws.onclose = () => failPending("CDP_CLOSED: target websocket closed");
ws.onerror = () => failPending("CDP_ERROR: target websocket error");
const call = (method, params = {}) =>
  new Promise((resolve, reject) => {
    const id = ++seq;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`CDP_TIMEOUT: ${method} did not answer within 30000ms`));
    }, 30000);
    pending.set(id, { resolve, reject, timer, method });
    try { ws.send(JSON.stringify({ id, method, params })); }
    catch (e) { clearTimeout(timer); pending.delete(id); reject(e); }
  });

await call("Runtime.enable");
await call("Page.enable");

const KEYS = {
  Enter: [13, "Enter"], Tab: [9, "Tab"], Escape: [27, "Escape"], Backspace: [8, "Backspace"],
  Delete: [46, "Delete"], ArrowLeft: [37, "ArrowLeft"], ArrowUp: [38, "ArrowUp"],
  ArrowRight: [39, "ArrowRight"], ArrowDown: [40, "ArrowDown"], Home: [36, "Home"],
  End: [35, "End"], PageUp: [33, "PageUp"], PageDown: [34, "PageDown"], Space: [32, " "],
};

let out;
// A SECTION of the page, asked of the page itself: the chart renderer exposes its own elements, and their live layout is the clip. Nothing here is a
// CSS selector, a pixel offset or a fraction of the window - it follows the layout wherever the page puts it. `chart` is the whole chart workspace
// (symbol bar, drawing tools, plot, price axis, time axis); `plot` is the plotting area only.
const SECTION_PROPS = { chart: "dialogHost", plot: "mountContainer" };
async function sectionClip(section) {
  const prop = SECTION_PROPS[section];
  if (!prop) refuse("BAD_ARGS", `a section is one of ${Object.keys(SECTION_PROPS).join("|")}, got '${section}'`);
  const expr = `(() => { const r = window.example_appPineShell?.chart?.rendererControl?.renderer; const el = r && r[${JSON.stringify(prop)}];
    if (!(el instanceof HTMLElement)) return null; const b = el.getBoundingClientRect();
    return JSON.stringify({ x: b.x, y: b.y, width: b.width, height: b.height, vw: innerWidth, vh: innerHeight }); })()`;
  const r = await call("Runtime.evaluate", { expression: expr, returnByValue: true });
  const raw = r.result?.result?.value;
  if (typeof raw !== "string") refuse("SECTION_UNAVAILABLE", `the page exposes no '${section}' section (no chart renderer element '${prop}') - is a chart loaded?`);
  const b = JSON.parse(raw);
  const x = Math.max(0, Math.floor(b.x)), y = Math.max(0, Math.floor(b.y));
  const width = Math.min(b.vw - x, Math.ceil(b.width)), height = Math.min(b.vh - y, Math.ceil(b.height));
  if (!(width >= 50 && height >= 50)) refuse("SECTION_EMPTY", `the '${section}' section measures ${width}x${height} - it is not on screen`);
  return { x, y, width, height, scale: 1 };
}

if (verb === "screenshot") {
  const section = args[1];
  const clip = section ? await sectionClip(section) : undefined;
  const r = await call("Page.captureScreenshot", { format: "png", captureBeyondViewport: false, ...(clip ? { clip } : {}) });
  if (!r.result?.data) refuse("CAPTURE_FAILED", JSON.stringify(r).slice(0, 200));
  const buf = Buffer.from(r.result.data, "base64");
  const path = args[0] || "shot.png";
  // the path is a caller's: only a PNG file, never a symlink (which would redirect the write), and a failed write is a
  // named refusal rather than whatever the runtime throws
  if (!/\.png$/i.test(path)) refuse("BAD_ARGS", `a screenshot path must end in .png, got '${path}'`);
  try { if (lstatSync(path).isSymbolicLink()) refuse("BAD_ARGS", `screenshot path '${path}' is a symlink`); } catch (e) { if (e.code !== "ENOENT") refuse("WRITE_FAILED", String(e.message ?? e).slice(0, 160)); }
  try { writeFileSync(path, buf); } catch (e) { refuse("WRITE_FAILED", `cannot write ${path}: ${String(e.message ?? e).slice(0, 160)}`); }
  out = { ok: true, verb, path, bytes: buf.length, via: "cdp", ...(clip ? { section, clip } : {}) };

} else if (verb === "click") {
  const x = Number(args[0] ?? 0), y = Number(args[1] ?? 0);
  if (!Number.isFinite(x) || !Number.isFinite(y)) refuse("BAD_ARGS", `click needs numeric x and y, got '${args[0]}' '${args[1]}'`);
  const btn = { 1: "left", 2: "middle", 3: "right" }[Number(args[2] ?? 1)] || "left";
  // the point must lie on the page's viewport, as the X path's screen bound: CDP accepted 5000,5000 on a 1626x931
  // page and answered ok:true for a click that landed nowhere (blind run, measured)
  const vp = await call("Runtime.evaluate", { expression: "JSON.stringify([innerWidth, innerHeight])", returnByValue: true });
  let vw, vh;
  try { [vw, vh] = JSON.parse(vp.result?.result?.value); } catch { refuse("INPUT_FAILED", "could not read the page viewport to bound the click"); }
  if (!(Number.isFinite(vw) && Number.isFinite(vh))) refuse("INPUT_FAILED", "could not read the page viewport to bound the click");
  if (!(x >= 0 && x < vw && y >= 0 && y < vh)) refuse("COORD_OUT_OF_SCREEN", `click ${x},${y} is outside the ${vw}x${vh} page`);
  await call("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "none" });
  await call("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: btn, clickCount: 1 });
  await call("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: btn, clickCount: 1 });
  out = { ok: true, verb, x, y, button: btn, via: "cdp" };

} else if (verb === "type") {
  const text = args.join(" ");
  for (const ch of text) {
    await call("Input.dispatchKeyEvent", { type: "keyDown", text: ch, unmodifiedText: ch, key: ch });
    await call("Input.dispatchKeyEvent", { type: "keyUp", key: ch });
  }
  out = { ok: true, verb, chars: [...text].length, via: "cdp" };

} else if (verb === "key") {
  const chord = (args[0] ?? "Enter").split("+");
  const name = chord.pop();
  const mods = chord.reduce((m, c) => m | ({ alt: 1, ctrl: 2, meta: 4, shift: 8 }[c.toLowerCase()] || 0), 0);
  const [vk, key] = KEYS[name] ?? [name.length === 1 ? name.toUpperCase().charCodeAt(0) : 0, name];
  await call("Input.dispatchKeyEvent", { type: "rawKeyDown", windowsVirtualKeyCode: vk, key, modifiers: mods });
  await call("Input.dispatchKeyEvent", { type: "keyUp", windowsVirtualKeyCode: vk, key, modifiers: mods });
  out = { ok: true, verb, key: args[0] ?? "Enter", via: "cdp" };

} else if (verb === "evaluate") {
  const r = await call("Runtime.evaluate", { expression: args.join(" "), awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) refuse("EVAL_FAILED", JSON.stringify(r.result.exceptionDetails).slice(0, 240));
  out = { ok: true, verb, value: r.result?.result?.value ?? null, via: "cdp" };

} else if (verb === "wait-load") {
  const limit = Number(args[0] ?? 15000), t0 = Date.now();
  let state = "";
  while (Date.now() - t0 < limit) {
    const r = await call("Runtime.evaluate", { expression: "document.readyState", returnByValue: true });
    state = r.result?.result?.value;
    if (state === "complete") break;
    await new Promise((r) => setTimeout(r, 200));
  }
  if (state !== "complete") refuse("PAGE_NOT_LOADED", `document.readyState is '${state}' after ${limit}ms`);
  out = { ok: true, verb, readyState: state, via: "cdp" };

} else {
  refuse("BAD_VERB", `unknown cdp verb '${verb}'`);
}

ws.close();
answer(out);

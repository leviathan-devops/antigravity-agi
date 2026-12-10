#!/usr/bin/env node
/**
 * opengrok-mcp/server.mjs — Stdio JSON-RPC 2.0 MCP Server for OpenGrok (127.0.0.1:18080).
 * Macro cross-project Lucene xref/search sibling to ripwire (micro call graph) and grep (line scanner).
 * GET-only, loud named refusals (OPENGROK_DOWN, OPENGROK_HTTP_*, OPENGROK_NEED_FIELD), zero token leaks.
 */
import { createInterface } from "node:readline";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const OPENGROK_BASE = (process.env.OPENGROK_URL || "http://127.0.0.1:18080/api/v1").replace(/\/$/, "");
const PROJECTS_DIR = process.env.OPENGROK_PROJECTS_DIR || join(homedir(), ".omp/agent/opengrok/projects");
const MAX_OUT = 32768;

function readToken() {
  if (process.env.OPENGROK_TOKEN) return process.env.OPENGROK_TOKEN.trim();
  const candidates = [
    process.env.OPENGROK_TOKEN_FILE,
    join(homedir(), ".gemini/config/state/opengrok_api_token"),
    join(homedir(), ".omp/agent/opengrok/etc/webapp_api_token"),
  ].filter(Boolean);
  for (const p of candidates) {
    try {
      if (existsSync(p)) {
        const tok = readFileSync(p, "utf8").trim();
        if (tok) return tok;
      }
    } catch {}
  }
  return null;
}

function truncate(s) {
  if (s.length <= MAX_OUT) return s;
  return `${s.slice(0, MAX_OUT)}\n<!-- truncated shown_bytes=${MAX_OUT} total_bytes=${s.length} capped=1 -->`;
}

function listLocalProjects() {
  try {
    if (!existsSync(PROJECTS_DIR)) return [];
    return readdirSync(PROJECTS_DIR).sort();
  } catch {
    return [];
  }
}

const TOOL_DEF = {
  name: "opengrok",
  description:
    "Macro cross-project Lucene xref/search against the standing local OpenGrok appliance (127.0.0.1:18080). Sibling to ripwire (micro call-graph/blast-radius) and grep (literal line scanner). Ops: ping | projects | search (full/def/symbol/path/hist/projects) | content | defs | history | annotation. Returns loud OPENGROK_DOWN if unreachable; never silently falls back to grep.",
  inputSchema: {
    type: "object",
    properties: {
      op: {
        type: "string",
        enum: ["ping", "projects", "search", "content", "defs", "history", "annotation"],
        description: "OpenGrok operation (default: ping)",
      },
      full: { type: "string", description: "Full-text Lucene query (mentions, not callers)" },
      def: { type: "string", description: "ctags symbol definition query" },
      symbol: { type: "string", description: "ctags symbol reference/mention query" },
      path: { type: "string", description: "Search path filter (op=search) OR OpenGrok-relative file path (op=content|defs|history|annotation)" },
      hist: { type: "string", description: "Commit history search query" },
      projects: { type: "string", description: "Optional project filter (single name or comma-separated)" },
      maxresults: { type: "number", description: "Max matching documents (default: 50)" },
      start: { type: "number", description: "Pagination start offset" },
      maxhitsperfile: { type: "number", description: "Max matching lines per file (default: 8)" },
      sort: { type: "string", enum: ["relevancy", "fullpath", "lastmodtime"], description: "Sort order (default: relevancy)" },
    },
    required: ["op"],
  },
};

async function runOp(params = {}) {
  const op = String(params.op || "ping").trim();
  let url = "";
  if (op === "ping") {
    url = `${OPENGROK_BASE}/system/ping`;
  } else if (op === "projects") {
    url = `${OPENGROK_BASE}/projects`;
  } else if (op === "search") {
    if (!params.full && !params.def && !params.symbol && !params.path && !params.hist) {
      return { isError: true, text: "OPENGROK_NEED_FIELD: search requires at least one of full, def, symbol, path, or hist." };
    }
    const q = new URLSearchParams();
    if (params.full) q.set("full", String(params.full));
    if (params.def) q.set("def", String(params.def));
    if (params.symbol) q.set("symbol", String(params.symbol));
    if (params.path) q.set("path", String(params.path));
    if (params.hist) q.set("hist", String(params.hist));
    if (params.projects) {
      for (const proj of String(params.projects).split(",").map((s) => s.trim()).filter(Boolean)) {
        q.append("projects", proj);
      }
    }
    q.set("maxresults", String(typeof params.maxresults === "number" ? params.maxresults : 50));
    if (typeof params.start === "number") q.set("start", String(params.start));
    q.set("maxhitsperfile", String(typeof params.maxhitsperfile === "number" ? params.maxhitsperfile : 8));
    q.set("sort", String(params.sort || "relevancy"));
    url = `${OPENGROK_BASE}/search?${q.toString()}`;
  } else if (op === "content") {
    if (!params.path) return { isError: true, text: "OPENGROK_NEED_PATH: op=content requires path." };
    url = `${OPENGROK_BASE}/file/content?path=${encodeURIComponent(String(params.path))}`;
  } else if (op === "defs") {
    if (!params.path) return { isError: true, text: "OPENGROK_NEED_PATH: op=defs requires path." };
    url = `${OPENGROK_BASE}/file/defs?path=${encodeURIComponent(String(params.path))}`;
  } else if (op === "history") {
    if (!params.path) return { isError: true, text: "OPENGROK_NEED_PATH: op=history requires path." };
    url = `${OPENGROK_BASE}/history?path=${encodeURIComponent(String(params.path))}&max=50`;
  } else if (op === "annotation") {
    if (!params.path) return { isError: true, text: "OPENGROK_NEED_PATH: op=annotation requires path." };
    url = `${OPENGROK_BASE}/annotation?path=${encodeURIComponent(String(params.path))}`;
  } else {
    return { isError: true, text: `OPENGROK_BAD_OP: unsupported op "${op}"` };
  }

  const ac = new AbortController();
  const timeout = setTimeout(() => ac.abort(), op === "ping" ? 2500 : 10000);
  try {
    const headers = {};
    if (op === "content") headers.Accept = "text/plain";
    const tok = readToken();
    if (tok) headers.Authorization = `Bearer ${tok}`;
    const res = await fetch(url, { signal: ac.signal, headers });
    const body = await res.text();
    clearTimeout(timeout);
    if (!res.ok) {
      return {
        isError: true,
        text: truncate(`OPENGROK_HTTP_${res.status}: ${url}\n${body.slice(0, 1200)}`),
      };
    }
    const cleaned = body.replace(/<\/?b>/gi, "");
    if (op === "ping") {
      return {
        isError: false,
        text: JSON.stringify(
          {
            status: "OPENGROK_OK",
            base: OPENGROK_BASE,
            http: res.status,
            projectsDir: PROJECTS_DIR,
            mountedProjects: listLocalProjects(),
          },
          null,
          2,
        ),
      };
    }
    if (cleaned.trim().length === 0) {
      return {
        isError: false,
        text: `OPENGROK_EMPTY_BODY: ${url} returned HTTP ${res.status} with 0 bytes.`,
      };
    }
    return { isError: false, text: truncate(cleaned) };
  } catch (e) {
    clearTimeout(timeout);
    return {
      isError: true,
      text: `OPENGROK_DOWN: cannot reach ${url} (${e?.message || String(e)}). Check container 'opengrok' on 127.0.0.1:18080.`,
    };
  }
}

function reply(id, result) {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id, result }) + "\n");
}
function replyErr(id, code, message) {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id, error: { code, message } }) + "\n");
}

const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", async (line) => {
  const s = line.trim();
  if (!s) return;
  let req;
  try {
    req = JSON.parse(s);
  } catch {
    return;
  }
  const { id, method, params } = req;
  if (method === "notifications/initialized") return;
  if (method === "initialize") {
    return reply(id, {
      protocolVersion: "2024-11-05",
      capabilities: { tools: {} },
      serverInfo: { name: "opengrok", version: "1.0.0" },
    });
  }
  if (method === "tools/list") {
    return reply(id, { tools: [TOOL_DEF] });
  }
  if (method === "tools/call") {
    if (params?.name !== "opengrok") {
      return replyErr(id, -32601, `Unknown tool: ${params?.name}`);
    }
    const res = await runOp(params?.arguments || {});
    return reply(id, { content: [{ type: "text", text: res.text }], isError: Boolean(res.isError) });
  }
  if (id !== undefined) replyErr(id, -32601, `Method not found: ${method}`);
});

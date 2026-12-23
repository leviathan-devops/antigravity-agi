#!/usr/bin/env node
/**
 * agy-container-test/mcp-server.mjs — Stdio JSON-RPC 2.0 MCP Server for Antigravity Container Testing.
 */
import { createInterface } from "node:readline";
import { AGY_CT_ACTIONS, executeAction } from "./core.mjs";

const TOOL_DEF = {
  name: "agy_container_test",
  description:
    "Antigravity container-testing rig for headed Antigravity CLI (`agy`) crash testing inside NVIDIA OpenShell (`openshell` — Landlock + seccomp + mTLS egress proxy), Linux kernel mount-namespace sandbox (`bwrap`), or Docker (`omp-ct:master`) pinned to the dynamically resolved latest light-tier medium model via `agy-resolve-model`. Zero host `~/.gemini/config` contamination. Enforces 6-section 2000+ char testPlan gate on `setup`, verifies container isolation, drives headed TUI via `send`/`key`/`read`/`screenshot`, inspects container SQLite & transcripts via `inspect-db`, and writes `.agy-ct/container-test-results.json` via `report`.",
  inputSchema: {
    type: "object",
    properties: {
      action: { type: "string", enum: AGY_CT_ACTIONS, description: "Container testing verb" },
      containerName: { type: "string", description: "Unique sandbox container name (default: agy-ct-sandbox)" },
      backend: { type: "string", enum: ["bwrap", "docker", "openshell"], description: "Container backend: openshell (NVIDIA OpenShell Landlock+seccomp+egress policy), bwrap (lightweight mount-namespace), or docker (omp-ct:master)" },
      policyPath: { type: "string", description: "Optional OpenShell YAML policy path (openshell backend only)" },
      modelName: { type: "string", description: "Antigravity model ID (default: dynamically resolved latest light-tier medium via agy-resolve-model)" },
      effort: { type: "string", enum: ["low", "medium", "high", "xhigh"], description: "Reasoning effort (default: medium)" },
      testPlan: { type: "string", description: "6-section 2000+ char crash-test plan (required by setup)" },
      allowSmokeBoot: { type: "boolean", description: "Allow minimal smoke boot check without full 2000-char plan (diagnostic only)" },
      pluginSrc: { type: "string", description: "Host path to candidate plugin directory to copy into container-local plugins/" },
      pluginName: { type: "string", description: "Plugin slug inside container (default: antigravity-swe-core)" },
      prompt: { type: "string", description: "Chat message to send to headed agy CLI session" },
      sendEnter: { type: "boolean" },
      waitForCompletion: { type: "boolean" },
      maxWaitMs: { type: "number" },
      command: { type: "string", description: "Shell command for action=exec inside container" },
      pattern: { type: "string", description: "Regex pattern for action=check" },
      fromBytes: { type: "number", description: "Optional stream byte cursor for action=check" },
      direction: { type: "string", enum: ["to-container", "from-container"], description: "Copy direction for action=cp" },
      src: { type: "string", description: "Source path for action=cp" },
      dest: { type: "string", description: "Destination path for action=cp" },
      path: { type: "string", description: "Directory path for action=files" },
      enable: { type: "string", enum: ["enable", "disable", "status"], description: "Firewall mode for action=firewall" },
      key: { type: "string" },
      keys: { type: "array", items: { type: "string" } },
      out: { type: "string", description: "Output path for screenshot PNG or report JSON" },
      scenarios: { type: "string", description: "JSON array of per-scenario verdicts for action=report" },
      adopt: { type: "boolean" },
      conversationId: { type: "string", description: "Owning Antigravity conversationId so the container attaches strictly to THIS session's right-hand Container Terminal sidebar (zero cross-session hijack)" },
      mode: { type: "string", enum: ["sidecar", "native-cdp"], description: "Sidebar attach mode (default: sidecar — 100% non-disruptive session-scoped sidecar)" },
      cleanup: { type: "boolean" },
      timeoutMs: { type: "number" },
    },
    required: ["action"],
  },
};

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
      serverInfo: { name: "agy-container-test", version: "1.0.0" },
    });
  }
  if (method === "tools/list") {
    return reply(id, { tools: [TOOL_DEF] });
  }
  if (method === "tools/call") {
    if (params?.name !== "agy_container_test") {
      return replyErr(id, -32601, `Unknown tool: ${params?.name}`);
    }
    try {
      const res = await executeAction(params?.arguments || {});
      return reply(id, {
        content: [{ type: "text", text: res.text }],
        isError: Boolean(res.isError),
      });
    } catch (e) {
      return reply(id, {
        content: [{ type: "text", text: `AGY_CT_INTERNAL_ERROR: ${e?.message || String(e)}` }],
        isError: true,
      });
    }
  }
  if (id !== undefined) replyErr(id, -32601, `Method not found: ${method}`);
});

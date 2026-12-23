#!/usr/bin/env node
/**
 * agy-container-test/core.mjs — Antigravity CLI Container Crash-Testing Rig
 * Forked from OMP's container-testing.ts (pbk/src/tools/container-testing.ts)
 * for headed Antigravity CLI (`agy`) crash testing inside a 3-layer sandbox:
 *   Layer 1: agent-computer virtual display / scoped terminal
 *   Layer 2: Linux kernel mount-namespace container (`bwrap`) OR Docker (`omp-ct:master`)
 *            with isolated container `$HOME` and ZERO host `~/.gemini/config` mounts
 *   Layer 3: Headed `agy` CLI pinned to dynamic latest light-tier medium (via `agy-resolve-model`) inside tmux (240x60)
 */
import { spawnSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import {
  cpSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const HOME = homedir();
const DATA_ROOT = process.env.AGY_DATA_ROOT || join(HOME, ".antigravity-agi", "data");
const RENDER_PANE_PY = resolve(HERE, "ct-render-pane.py");
const VALIDATE_STANDALONE_PY = resolve(HERE, "validate_standalone_plugin.py");
const SCHEMA_MOCK_MCP_PY = resolve(HERE, "schema_mock_mcp.py");
const FAULT_PROXY_PY = resolve(HERE, "systemone_fault_proxy.py");
const HOST_PLUGINS_DIR = process.env.AGY_PLUGINS_ROOT || join(HOME, ".gemini", "config", "plugins");
const HOST_MCP_SCHEMAS_DIR = join(HOME, ".gemini", "antigravity", "mcp");
const STATE_ROOT = join(DATA_ROOT, "state", "agy-ct");
const HOST_AGY_BIN = process.env.AGY_BIN || join(HOME, ".local", "bin", "agy");
const HOST_NODE_BIN = process.execPath || join(HOME, ".local", "bin", "node");
const HOST_BUN_BIN = process.env.BUN_BIN || join(HOME, ".bun", "bin", "bun");
function resolveDefaultLightModel() {
  const envOv = String(process.env.AGY_CT_DEFAULT_MODEL || "").trim();
  if (envOv) return envOv;
  const cachePath = join(process.env.AGY_STATE_DIR || join(HOME, ".gemini", "config", "state"), "agy_resolved_model_tiers.json");
  if (existsSync(cachePath)) {
    try {
      const parsed = JSON.parse(readFileSync(cachePath, "utf8"));
      const m = parsed?.tiers?.light?.efforts?.medium || parsed?.tiers?.light?.model;
      if (typeof m === "string" && m.trim()) return m.trim();
    } catch (err) {
      process.stderr.write(`[agy-container-test/core] tier cache read failed: ${err?.message || err}\n`);
    }
  }
  const resolverBin = process.env.AGY_MODEL_RESOLVER_BIN || join(HOME, ".local", "bin", "agy-resolve-model");
  const r = spawnSync(resolverBin, ["get", "light", "medium"], { encoding: "utf8", timeout: 15000 });
  if (r.status === 0 && (r.stdout || "").trim()) return r.stdout.trim();
  throw new Error("AGY_MODEL_TIER_UNRESOLVED: run `agy-resolve-model tiers --refresh`");
}
const DEFAULT_MODEL = resolveDefaultLightModel();
const DEFAULT_EFFORT = "medium";
const DEFAULT_TMUX_SESSION = "agy-test";

export const AGY_CT_ACTIONS = [
  "setup",
  "deploy",
  "attach-sidebar",
  "send",
  "read",
  "check",
  "cp",
  "files",
  "clear",
  "export",
  "suite",
  "firewall",
  "key",
  "screenshot",
  "shot",
  "exec",
  "inspect-db",
  "logs",
  "alive",
  "restart",
  "stop",
  "report",
  "tuis",
];

const ANTIGRAVITY_CDP_BASE = `http://127.0.0.1:${process.env.ANTIGRAVITY_CDP_PORT || "9229"}`;
const SESSION_REGISTRY_PATH = join(STATE_ROOT, "session_registry.json");

function resolveConversationId(params) {
  return String(
    params?.conversationId ||
    process.env.ANTIGRAVITY_CONVERSATION_ID ||
    process.env.AGY_CONVERSATION_ID ||
    ""
  ).trim();
}

function loadSessionRegistry() {
  try {
    if (existsSync(SESSION_REGISTRY_PATH)) {
      const d = JSON.parse(readFileSync(SESSION_REGISTRY_PATH, "utf8"));
      if (d && typeof d === "object") return { sessions: d.sessions || {}, containers: d.containers || {} };
    }
  } catch {}
  return { sessions: {}, containers: {} };
}

function bindContainerToSession(meta, conversationId = "") {
  const convId = String(conversationId || meta.ownerConversationId || "").trim();
  meta.ownerConversationId = convId;
  saveMeta(meta.name, meta);
  mkdirSync(STATE_ROOT, { recursive: true });
  const reg = loadSessionRegistry();
  const now = new Date().toISOString();
  reg.containers[meta.name] = {
    containerName: meta.name,
    ownerConversationId: convId,
    backend: meta.backend,
    model: meta.model,
    effort: meta.effort,
    updatedAt: now,
  };
  if (convId) {
    reg.sessions[convId] = {
      containerName: meta.name,
      updatedAt: now,
    };
  }
  writeFileSync(SESSION_REGISTRY_PATH, JSON.stringify(reg, null, 2) + "\n", "utf8");
  return {
    ok: true,
    mode: "session-sidecar-non-disruptive",
    zeroHijack: true,
    ownerConversationId: convId || null,
    containerName: meta.name,
    openPill: "[Container Terminal](sidecar://container-terminal/terminal/)",
    note: convId
      ? `Bound container "${meta.name}" strictly to conversation ${convId}. Opens non-disruptively inside THAT session's right-hand Aux Sidebar (Plugins -> Container Terminal) with zero mouse/keyboard hijack.`
      : `Registered container "${meta.name}" in session_registry.json (pass conversationId to lock strictly to a specific session sidebar).`,
  };
}

/**
 * Hard-locked native CDP fallback (OPT-IN ONLY via mode="native-cdp").
 * NEVER runs automatically on setup, NEVER switches conversations, NEVER touches another session,
 * and NEVER steals keyboard focus while the operator is typing in the composer.
 */
async function attachSidebarViaCdpLocked(meta, conversationId) {
  const convId = String(conversationId || meta.ownerConversationId || "").trim();
  if (!convId) {
    return {
      ok: false,
      error: "AGY_CT_CONVERSATION_ID_REQUIRED",
      detail: "Native CDP sidebar attach requires explicit conversationId to prevent cross-session hijacking. Prefer default mode='sidecar' (non-disruptive).",
    };
  }
  let list;
  try {
    const r = await fetch(`${ANTIGRAVITY_CDP_BASE}/json/list`, { signal: AbortSignal.timeout(3000) });
    if (!r.ok) return { ok: false, error: `CDP_HTTP_${r.status}` };
    list = await r.json();
  } catch (e) {
    return { ok: false, error: "ANTIGRAVITY_CDP_NOT_ACTIVE", detail: e.message };
  }
  const chosen = list.find(
    (t) =>
      t.type === "page" &&
      !String(t.url || "").startsWith("devtools://") &&
      !String(t.url || "").startsWith("plugin://") &&
      !String(t.url || "").startsWith("data:")
  );
  if (!chosen?.webSocketDebuggerUrl) return { ok: false, error: "CDP_NO_MAIN_PAGE" };
  if (!String(chosen.url || "").includes(`/c/${convId}`)) {
    return {
      ok: false,
      error: "AGY_CT_WRONG_SESSION_REFUSED",
      expectedConversationId: convId,
      activeUrl: String(chosen.url || ""),
      detail: `Refused to hijack foreground session (${chosen.title || chosen.url}); expected /c/${convId}. Use non-disruptive sidecar://container-terminal/terminal/ instead.`,
    };
  }
  return {
    ok: true,
    mode: "verified-same-session-sidecar-preferred",
    activeUrl: String(chosen.url || ""),
    ...bindContainerToSession(meta, convId),
  };
}

// Host-mutation firewall ported from OMP container-testing.ts (ct-anti-derailment)
const EXEC_BLOCKED = /docker\s+(exec|run|rm|stop|restart|kill|cp|push|load|create|start)\b|tmux\s+(send-keys|new-session|kill-session|pipe-pane|capture-pane)\b|\/home\/operator\/\.gemini\/config/i;
const FIREWALL_STATE_PATH = join(STATE_ROOT, "ct-firewall.json");

function isFirewallEnabled() {
  try {
    if (!existsSync(FIREWALL_STATE_PATH)) return true;
    const d = JSON.parse(readFileSync(FIREWALL_STATE_PATH, "utf8"));
    return d?.enabled !== false;
  } catch {
    return true;
  }
}

function setFirewallEnabled(enabled) {
  mkdirSync(STATE_ROOT, { recursive: true });
  writeFileSync(FIREWALL_STATE_PATH, JSON.stringify({ enabled, updatedAt: new Date().toISOString() }, null, 2) + "\n", "utf8");
}

const PLAN_SECTIONS = [
  "OBJECTIVE",
  "TOOLS UNDER TEST",
  "TEST SCENARIOS",
  "ADVERSARIAL",
  "EVIDENCE",
  "PASS CRITERIA",
];

function shq(s) {
  return "'" + String(s).replace(/'/g, "'\\''") + "'";
}

function sha256File(p) {
  return createHash("sha256").update(readFileSync(p)).digest("hex");
}

function planShortfalls(plan) {
  const s = String(plan || "");
  const missing = [];
  if (s.length < 2000) missing.push(`length ${s.length} < 2000`);
  const upper = s.toUpperCase();
  for (const sec of PLAN_SECTIONS) {
    if (!upper.includes(sec)) missing.push(`missing section: ${sec}`);
  }
  const count = (s.match(/SCENARIO/gi) || []).length;
  if (count < 3) missing.push(`only ${count} scenario markers — 3+ required`);
  return missing;
}

function runHost(cmd, timeoutMs = 30000) {
  const r = spawnSync("bash", ["-lc", cmd], {
    encoding: "utf8",
    timeout: timeoutMs,
    maxBuffer: 16 * 1024 * 1024,
  });
  return {
    code: r.status ?? (r.error ? 127 : 1),
    stdout: r.stdout || "",
    stderr: r.stderr || (r.error ? String(r.error) : ""),
  };
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function metaPath(name) {
  return join(STATE_ROOT, name, "meta.json");
}

function loadMeta(name) {
  const p = metaPath(name);
  if (!existsSync(p)) return null;
  try {
    return JSON.parse(readFileSync(p, "utf8"));
  } catch {
    return null;
  }
}

function saveMeta(name, meta) {
  const dir = join(STATE_ROOT, name);
  mkdirSync(dir, { recursive: true });
  writeFileSync(metaPath(name), JSON.stringify(meta, null, 2) + "\n", "utf8");
}

function mirrorHostCtState(ctStateMirrorDir, selfName) {
  mkdirSync(ctStateMirrorDir, { recursive: true });
  let mirrored = 0;
  if (!existsSync(SESSION_REGISTRY_PATH)) {
    writeFileSync(join(ctStateMirrorDir, "session_registry.json"), JSON.stringify({ sessions: {}, containers: {} }, null, 2) + "\n", "utf8");
    return mirrored;
  }
  try {
    const raw = JSON.parse(readFileSync(SESSION_REGISTRY_PATH, "utf8"));
    const sessions = {};
    const containers = {};
    for (const [cid, info] of Object.entries(raw.sessions || {})) {
      if (info && info.containerName && info.containerName !== selfName) {
        sessions[cid] = info;
      }
    }
    const entries = Object.entries(raw.containers || {})
      .filter(([cname]) => cname !== selfName)
      .sort((a, b) => String(b[1]?.updatedAt || "").localeCompare(String(a[1]?.updatedAt || "")))
      .slice(0, 6);
    for (const [cname, cinfo] of entries) {
      const srcDir = join(STATE_ROOT, cname);
      if (!existsSync(join(srcDir, "meta.json"))) continue;
      containers[cname] = cinfo;
      const dstDir = join(ctStateMirrorDir, cname);
      mkdirSync(dstDir, { recursive: true });
      try { cpSync(join(srcDir, "meta.json"), join(dstDir, "meta.json")); } catch {}
      // Copy lightweight state sqlite DBs (excluding WAL/SHM) and compact transcripts
      const srcState = join(srcDir, "home/.gemini/config/state");
      if (existsSync(srcState)) {
        const dstState = join(dstDir, "home/.gemini/config/state");
        mkdirSync(dstState, { recursive: true });
        for (const f of readdirSync(srcState)) {
          if (f.endsWith(".sqlite")) {
            try { cpSync(join(srcState, f), join(dstState, f)); } catch {}
          }
        }
      }
      const srcBrain = join(srcDir, "home/.gemini/antigravity-cli/brain");
      if (existsSync(srcBrain)) {
        for (const bid of readdirSync(srcBrain)) {
          const tp = join(srcBrain, bid, ".system_generated/logs/transcript.jsonl");
          if (existsSync(tp)) {
            const dstTp = join(dstDir, "home/.gemini/antigravity-cli/brain", bid, ".system_generated/logs/transcript.jsonl");
            mkdirSync(dirname(dstTp), { recursive: true });
            try { cpSync(tp, dstTp); } catch {}
          }
        }
      }
      mirrored += 1;
    }
    writeFileSync(join(ctStateMirrorDir, "session_registry.json"), JSON.stringify({ sessions, containers }, null, 2) + "\n", "utf8");
  } catch {
    writeFileSync(join(ctStateMirrorDir, "session_registry.json"), JSON.stringify({ sessions: {}, containers: {} }, null, 2) + "\n", "utf8");
  }
  return mirrored;
}

function installCoverageTracer(traceHookDir, coverageDir) {
  mkdirSync(traceHookDir, { recursive: true });
  mkdirSync(coverageDir, { recursive: true });
  const pyCode = [
    "import atexit, json, os, sys, time",
    "_cov_dir = os.environ.get('AGY_CT_COVERAGE_DIR', '')",
    "_prefix = os.environ.get('AGY_CT_COVERAGE_PREFIX', '/sandbox/home/.gemini/config/plugins/')",
    "_hits = {}",
    "if _cov_dir and hasattr(sys, 'monitoring'):",
    "    _mon = sys.monitoring",
    "    _tid = 4",
    "    try:",
    "        _mon.use_tool_id(_tid, 'agy_ct_cov')",
    "        def _on_line(code, lineno):",
    "            fn = code.co_filename",
    "            if fn.startswith(_prefix):",
    "                s = _hits.get(fn)",
    "                if s is None:",
    "                    s = set()",
    "                    _hits[fn] = s",
    "                s.add(lineno)",
    "        _mon.register_callback(_tid, _mon.events.LINE, _on_line)",
    "        _mon.set_events(_tid, _mon.events.LINE)",
    "        def _flush():",
    "            if not _hits:",
    "                return",
    "            try:",
    "                os.makedirs(_cov_dir, exist_ok=True)",
    "                out = os.path.join(_cov_dir, f'cov_{os.getpid()}_{time.time_ns()}.json')",
    "                with open(out, 'w', encoding='utf-8') as fh:",
    "                    json.dump({k: sorted(v) for k, v in _hits.items()}, fh)",
    "            except Exception:",
    "                pass",
    "        atexit.register(_flush)",
    "    except Exception:",
    "        pass",
    "",
  ].join("\n");
  writeFileSync(join(traceHookDir, "sitecustomize.py"), pyCode, "utf8");
}

function bwrapPrefix(meta) {
  const uid = process.getuid ? process.getuid() : 1000;
  const dbusSock = `/run/user/${uid}/bus`;
  const args = [
    "bwrap",
    "--ro-bind", "/usr", "/usr",
    "--ro-bind", "/lib", "/lib",
    "--ro-bind", "/lib64", "/lib64",
    "--ro-bind", "/bin", "/bin",
    "--ro-bind", "/sbin", "/sbin",
    "--ro-bind", "/etc", "/etc",
    ...(existsSync("/run/systemd/resolve") ? ["--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve"] : []),
    "--proc", "/proc",
    "--dev", "/dev",
    "--tmpfs", "/tmp",
    "--tmpfs", "/home",
    "--tmpfs", "/opt",
    "--bind", meta.homeDir, "/sandbox/home",
    "--bind", meta.wsDir, "/workspace",
    "--bind", meta.runtimeDir, "/sandbox/run",
    ...(meta.ctStateMirrorDir && existsSync(meta.ctStateMirrorDir) ? ["--bind", meta.ctStateMirrorDir, "/sandbox/ct-state"] : []),
    "--ro-bind", HOST_AGY_BIN, "/opt/agy",
    "--ro-bind", HOST_NODE_BIN, "/opt/node",
    "--ro-bind", HOST_BUN_BIN, "/opt/bun",
  ];
  if (existsSync(dbusSock)) {
    args.push("--ro-bind", dbusSock, dbusSock);
    args.push("--setenv", "DBUS_SESSION_BUS_ADDRESS", `unix:path=${dbusSock}`);
  }
  const systemOneUrl = meta.faultProxyPort
    ? `http://127.0.0.1:${meta.faultProxyPort}/v1/systemone`
    : "http://127.0.0.1:8090/v1/systemone";
  args.push(
    "--setenv", "HOME", "/sandbox/home",
    "--setenv", "TERM", "xterm-256color",
    "--setenv", "PATH", "/opt:/usr/local/bin:/usr/bin:/bin",
    "--setenv", "AGY_SYSTEMONE_URL", systemOneUrl,
    ...(meta.faultProxyPort ? ["--setenv", "AGY_CT_FAULT_PROXY_URL", `http://127.0.0.1:${meta.faultProxyPort}/__fault`] : []),
    "--setenv", "AGY_CT_SANDBOX", meta.name,
    ...(meta.ctStateMirrorDir && existsSync(meta.ctStateMirrorDir) ? ["--setenv", "AGY_CT_STATE_ROOT", "/sandbox/ct-state"] : []),
    ...(meta.enableCoverage && existsSync(join(meta.runtimeDir, "ct-trace-hook"))
      ? [
          "--setenv", "AGY_CT_COVERAGE_DIR", "/sandbox/run/coverage",
          "--setenv", "AGY_CT_COVERAGE_PREFIX", "/sandbox/home/.gemini/config/plugins/",
          "--setenv", "PYTHONPATH", "/sandbox/run/ct-trace-hook",
        ]
      : []),
    ...Object.entries(meta.envExtra && typeof meta.envExtra === "object" ? meta.envExtra : {}).flatMap(([k, v]) =>
      /^[A-Z0-9_]+$/.test(k) ? ["--setenv", k, String(v)] : [],
    ),
    "--chdir", "/workspace",
  );
  return args;
}

const OPENSHELL_DEFAULT_IMAGE = "agy-openshell-ct:v1";
const OPENSHELL_DEFAULT_POLICY = join(dirname(new URL(import.meta.url).pathname), "openshell-agy-ct-policy.yaml");

function openshellSandboxName(rawName) {
  const clean = String(rawName || "agy-ct").toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "") || "agy-ct";
  if (clean.length <= 19) return clean;
  const h = createHash("sha256").update(clean).digest("hex").slice(0, 6);
  const prefix = clean.slice(0, 12).replace(/-+$/, "");
  return `${prefix}-${h}`;
}

function openshellExec(name, cmd, timeoutMs = 25000) {
  const osName = openshellSandboxName(name);
  const r = spawnSync("openshell", ["sandbox", "exec", "--no-tty", osName, "--", "bash", "-lc", cmd], {
    encoding: "utf8",
    timeout: timeoutMs,
    maxBuffer: 16 * 1024 * 1024,
  });
  return {
    code: r.status ?? (r.error ? 127 : 1),
    stdout: r.stdout || "",
    stderr: r.stderr || (r.error ? String(r.error) : ""),
  };
}

function openshellUpload(name, localPath, destPath, timeoutMs = 60000) {
  const osName = openshellSandboxName(name);
  const r = spawnSync(
    "openshell",
    ["sandbox", "upload", "--no-git-ignore", osName, localPath, destPath],
    { encoding: "utf8", timeout: timeoutMs, maxBuffer: 16 * 1024 * 1024 },
  );
  return {
    code: r.status ?? (r.error ? 127 : 1),
    stdout: r.stdout || "",
    stderr: r.stderr || (r.error ? String(r.error) : ""),
  };
}

function openshellDownload(name, sandboxPath, localPath, timeoutMs = 60000) {
  const osName = openshellSandboxName(name);
  const r = spawnSync(
    "openshell",
    ["sandbox", "download", osName, sandboxPath, localPath],
    { encoding: "utf8", timeout: timeoutMs, maxBuffer: 16 * 1024 * 1024 },
  );
  return {
    code: r.status ?? (r.error ? 127 : 1),
    stdout: r.stdout || "",
    stderr: r.stderr || (r.error ? String(r.error) : ""),
  };
}

function containerExec(meta, cmd, timeoutMs = 25000) {
  if (meta.backend === "docker") {
    return runHost(`docker exec ${shq(meta.name)} bash -lc ${shq(cmd)}`, timeoutMs);
  }
  if (meta.backend === "openshell") {
    return openshellExec(meta.name, cmd, timeoutMs);
  }
  const argv = [...bwrapPrefix(meta), "/bin/bash", "-lc", cmd];
  const r = spawnSync(argv[0], argv.slice(1), {
    encoding: "utf8",
    timeout: timeoutMs,
    maxBuffer: 16 * 1024 * 1024,
  });
  return {
    code: r.status ?? (r.error ? 127 : 1),
    stdout: r.stdout || "",
    stderr: r.stderr || (r.error ? String(r.error) : ""),
  };
}

function tmuxExec(meta, tmuxArgs, timeoutMs = 15000) {
  if (meta.backend === "docker" || meta.backend === "openshell") {
    return containerExec(meta, `tmux ${tmuxArgs}`, timeoutMs);
  }
  // Host-owned tmux socket inside meta.runtimeDir drives the bwrap-contained agy process
  return runHost(`tmux -S ${shq(meta.tmuxSocket)} ${tmuxArgs}`, timeoutMs);
}

function configureTmuxScroll(meta) {
  const cmds = [
    "set -g mouse on",
    "set -g history-limit 50000",
    "set -g focus-events on",
    "set -g set-clipboard on",
    "set -g status-style 'bg=#111827,fg=#9ca3af'",
    "set -g status-right ' [SANDBOX bwrap | wheel: scroll] '",
    "bind-key -T root WheelUpPane if-shell -F -t = '#{mouse_any_flag}' 'send-keys -M' 'if -Ft= \"#{pane_in_mode}\" \"send-keys -M\" \"copy-mode -e; send-keys -M\"'",
    "bind-key -T copy-mode WheelUpPane send-keys -X -N 3 scroll-up",
    "bind-key -T copy-mode WheelDownPane send-keys -X -N 3 scroll-down",
  ];
  for (const c of cmds) {
    tmuxExec(meta, c);
  }
}

function collectHashes(rootDir) {
  const out = {};
  if (!existsSync(rootDir)) return out;
  const st = statSync(rootDir);
  if (st.isFile()) {
    out[rootDir] = sha256File(rootDir);
    return out;
  }
  const walk = (d, rel = "") => {
    for (const entry of readdirSync(d)) {
      if (entry === "__pycache__" || entry === ".git" || entry === "node_modules") continue;
      const full = join(d, entry);
      const r = rel ? `${rel}/${entry}` : entry;
      const s = statSync(full);
      if (s.isDirectory()) walk(full, r);
      else if (s.isFile()) out[r] = sha256File(full);
    }
  };
  walk(rootDir);
  return out;
}

export async function executeAction(params) {
  const action = String(params?.action || "").trim();
  if (!AGY_CT_ACTIONS.includes(action)) {
    return {
      isError: true,
      text: `AGY_CT_UNKNOWN_ACTION: "${action}" — expected one of: ${AGY_CT_ACTIONS.join(", ")}`,
    };
  }

  if (action === "tuis") {
    return {
      text: [
        "AGY CONTAINER-TEST PRESETS:",
        `- agy (default): headed Antigravity CLI (/opt/agy --model ${DEFAULT_MODEL} --effort ${DEFAULT_EFFORT} --dangerously-skip-permissions)`,
        "  backends: bwrap (default — Linux kernel mount-namespace sandbox, zero host ~/.gemini mount, auto-auth via user D-Bus) | docker (omp-ct:master, persistent auth volume, http://172.17.0.1:8090/v1/systemone)",
        "  3-layer stack: Layer 1 agent-computer -> Layer 2 bwrap/docker sandbox -> Layer 3 headed agy CLI in tmux (240x60)",
      ].join("\n"),
    };
  }

  if (action === "firewall") {
    const mode = String(params?.enable || "status").toLowerCase();
    if (mode === "status") {
      return { text: JSON.stringify({ ok: true, firewall: isFirewallEnabled() ? "ENABLED" : "DISABLED" }) };
    }
    if (mode === "disable") {
      setFirewallEnabled(false);
      return { text: JSON.stringify({ ok: true, firewall: "DISABLED" }) };
    }
    if (mode === "enable") {
      setFirewallEnabled(true);
      return { text: JSON.stringify({ ok: true, firewall: "ENABLED" }) };
    }
    return { isError: true, text: `AGY_CT_FIREWALL_BAD_MODE: expected enable|disable|status, got ${mode}` };
  }

  const name = String(params?.containerName || "agy-ct-sandbox").replace(/[^a-zA-Z0-9._-]/g, "");
  if (!name) return { isError: true, text: "AGY_CT_BAD_NAME: containerName cannot be empty" };

  if (action === "setup") {
    const plan = String(params?.testPlan || "");
    const skipPlanGate = params?.allowSmokeBoot === true;
    if (!skipPlanGate) {
      const shortfalls = planShortfalls(plan);
      if (shortfalls.length > 0) {
        return {
          isError: true,
          text: `AGY_CT_PLAN_GATE_FAILED: ${shortfalls.join("; ")}. Provide a 2000+ char testPlan with OBJECTIVE, TOOLS UNDER TEST, TEST SCENARIOS (3+), ADVERSARIAL, EVIDENCE, PASS CRITERIA.`,
        };
      }
    }

    const backend = String(params?.backend || "bwrap").toLowerCase();
    if (!["bwrap", "docker", "openshell"].includes(backend)) {
      return { isError: true, text: `AGY_CT_BAD_BACKEND: expected bwrap|docker|openshell, got ${backend}` };
    }
    const model = String(params?.modelName || DEFAULT_MODEL).replace(/[^a-zA-Z0-9._:/-]/g, "");
    const effort = String(params?.effort || DEFAULT_EFFORT).replace(/[^a-z]/g, "");
    const session = String(params?.tmuxSessionName || DEFAULT_TMUX_SESSION).replace(/[^a-zA-Z0-9._-]/g, "");

    const baseDir = join(STATE_ROOT, name);
    const homeDir = join(baseDir, "home");
    const wsDir = join(baseDir, "workspace");
    const runtimeDir = join(baseDir, "run");
    const ctStateMirrorDir = join(baseDir, "ct-state-mirror");
    const coverageDir = join(runtimeDir, "coverage");
    const traceHookDir = join(runtimeDir, "ct-trace-hook");
    const tmuxSocket = join(runtimeDir, "tmux.sock");
    const streamFile = join(runtimeDir, "tui-stream.txt");
    const mirrorHost = params?.mirrorHostState !== false && String(params?.mirrorHostState || "true").toLowerCase() !== "false";
    const enableCoverage = params?.enableCoverage !== false && String(params?.enableCoverage || "true").toLowerCase() !== "false";

    if (params?.adopt !== true && existsSync(baseDir)) {
      const oldMeta = loadMeta(name);
      if (oldMeta?.faultProxyPid) {
        try { process.kill(Number(oldMeta.faultProxyPid), "SIGTERM"); } catch {}
      }
      runHost(`tmux -S ${shq(tmuxSocket)} kill-server 2>/dev/null || true`);
      if (backend === "docker") runHost(`docker rm -f ${shq(name)} 2>/dev/null || true`);
      if (backend === "openshell") runHost(`openshell sandbox delete ${shq(name)} 2>/dev/null || true`, 20000);
      rmSync(baseDir, { recursive: true, force: true });
    }
    mkdirSync(join(homeDir, ".gemini/config/plugins"), { recursive: true });
    mkdirSync(join(homeDir, ".gemini/config/state"), { recursive: true });
    mkdirSync(join(homeDir, ".gemini/antigravity-cli/cache"), { recursive: true });
    writeFileSync(
      join(homeDir, ".gemini/antigravity-cli/cache/onboarding.json"),
      JSON.stringify({ consumerOnboardingComplete: true, enterpriseOnboardingComplete: false, onboardingComplete: true }, null, 2) + "\n",
      "utf8",
    );
    writeFileSync(
      join(homeDir, ".gemini/antigravity-cli/settings.json"),
      JSON.stringify({
        allowNonWorkspaceAccess: false,
        artifactReviewPolicy: "always-proceed",
        colorScheme: "dark",
        toolPermission: "always-proceed",
        trustedWorkspaces: ["/workspace"],
        verbosity: "high",
      }, null, 2) + "\n",
      "utf8",
    );
    mkdirSync(wsDir, { recursive: true });
    mkdirSync(runtimeDir, { recursive: true });
    const mirroredSiblingCount = mirrorHost ? mirrorHostCtState(ctStateMirrorDir, name) : 0;
    if (enableCoverage) installCoverageTracer(traceHookDir, coverageDir);

    // Initialize clean git repo inside /workspace so turn diffs are always observable
    runHost(`cd ${shq(wsDir)} && git init -q && git config user.email "ct@sandbox.local" && git config user.name "CT Sandbox" && printf "sandbox baseline\\n" > README.md && git add README.md && git commit -qm "baseline" 2>/dev/null || true`);

    const ownerConversationId = resolveConversationId(params);
    const meta = {
      name,
      backend,
      model,
      effort,
      session,
      ownerConversationId,
      baseDir,
      homeDir,
      wsDir,
      runtimeDir,
      ctStateMirrorDir: mirrorHost ? ctStateMirrorDir : "",
      mirroredSiblingCount,
      enableCoverage,
      coverageDir: enableCoverage ? coverageDir : "",
      tmuxSocket,
      streamFile,
      planSha: createHash("sha256").update(plan).digest("hex").slice(0, 16),
      createdAt: new Date().toISOString(),
      verdicts: [],
      readCursor: 0,
    };

    // Optional Lock 5: System One :8090 latency & outage fault proxy
    let faultProxyPort = 0;
    let faultProxyPid = 0;
    if (params?.enableFaultProxy === true || String(params?.enableFaultProxy || "").toLowerCase() === "true") {
      const portFile = join(runtimeDir, "fault_proxy.port");
      const child = spawn("python3", [FAULT_PROXY_PY, "--port", "0", "--port-file", portFile], {
        detached: true,
        stdio: "ignore",
      });
      child.unref();
      faultProxyPid = child.pid || 0;
      for (let i = 0; i < 30; i++) {
        if (existsSync(portFile)) {
          const pnum = Number(readFileSync(portFile, "utf8").trim());
          if (pnum > 0) { faultProxyPort = pnum; break; }
        }
        await sleep(100);
      }
      if (!faultProxyPort) {
        return { isError: true, text: "AGY_CT_FAULT_PROXY_FAILED: systemone_fault_proxy.py did not bind a port" };
      }
    }
    meta.faultProxyPort = faultProxyPort;
    meta.faultProxyPid = faultProxyPid;

    // Optional extra environment variables passed into bwrap (e.g. AGY_ENABLE_STAGE2_REVIEW=1)
    let envExtra = {};
    if (params?.envExtra) {
      if (typeof params.envExtra === "object") {
        envExtra = params.envExtra;
      } else {
        const rawEnv = String(params.envExtra).trim();
        try {
          const parsedEnv = JSON.parse(rawEnv);
          if (parsedEnv && typeof parsedEnv === "object") envExtra = parsedEnv;
        } catch {
          for (const pair of rawEnv.split(",")) {
            const idx = pair.indexOf("=");
            if (idx > 0) envExtra[pair.slice(0, idx).trim()] = pair.slice(idx + 1).trim();
          }
        }
      }
    }
    meta.envExtra = envExtra;

    const targetSlug = String(params?.pluginName || "antigravity-swe-core").replace(/[^a-zA-Z0-9._-]/g, "");
    const enforceStandalone =
      params?.standalonePlugin === true ||
      String(params?.standalonePlugin || "").toLowerCase() === "true" ||
      (Boolean(params?.pluginSrc) && targetSlug !== "antigravity-swe-core" && params?.allowCoupled !== true);

    // Lock 1: Mechanical AST standalone plugin isolation gate (refuses cross-plugin imports or missing manifests)
    if (params?.pluginSrc && enforceStandalone) {
      const forbidArg = params?.forbidPrefix ? ` --forbid-prefix ${shq(String(params.forbidPrefix))}` : "";
      const vRun = runHost(
        `python3 ${shq(VALIDATE_STANDALONE_PY)} --plugin-dir ${shq(String(params.pluginSrc))} --plugin-name ${shq(targetSlug)}${forbidArg}`,
        15000,
      );
      if (vRun.code !== 0) {
        return {
          isError: true,
          text: `AGY_CT_STANDALONE_ISOLATION_FAILED: ${vRun.stdout || vRun.stderr}`,
        };
      }
    }

    // Lock 2: Automatic full live host-plugin mirror (always tests standalone plugins beside real live host plugins!)
    const mirrorHostPlugins =
      params?.mirrorHostPlugins === true ||
      String(params?.mirrorHostPlugins || "").toLowerCase() === "true" ||
      (enforceStandalone && params?.mirrorHostPlugins !== false && String(params?.mirrorHostPlugins || "").toLowerCase() !== "false");
    const mirroredHostPlugins = [];
    if (mirrorHostPlugins && existsSync(HOST_PLUGINS_DIR)) {
      for (const entry of readdirSync(HOST_PLUGINS_DIR)) {
        if (entry === targetSlug || entry.startsWith(".")) continue;
        const hDir = join(HOST_PLUGINS_DIR, entry);
        if (!statSync(hDir).isDirectory()) continue;
        const dstDir = join(homeDir, ".gemini/config/plugins", entry);
        const FULL_MIRROR_SLUGS = new Set(["antigravity-swe-core", "tencentdb-memory", "epochseal-continuity"]);
        if (FULL_MIRROR_SLUGS.has(entry)) {
          // Mirror full live host core runtime plugins (excluding caches/git/node_modules) for true multi-plugin coexistence
          cpSync(hDir, dstDir, {
            recursive: true,
            force: true,
            filter: (p) => !/(?:^|\/)(?:__pycache__|\.git|node_modules)(?:\/|$)/.test(p),
          });
          mirroredHostPlugins.push(`${entry}:full`);
        } else {
          // Mirror manifest (plugin.json) so host plugin presence checks (sampleapp, sampleapp-dashboard, etc.) match live host 1:1
          mkdirSync(dstDir, { recursive: true });
          const pj = join(hDir, "plugin.json");
          if (existsSync(pj)) cpSync(pj, join(dstDir, "plugin.json"), { force: true });
          else writeFileSync(join(dstDir, "plugin.json"), JSON.stringify({ name: entry, version: "0.0.1-host-mirror" }) + "\n", "utf8");
          mirroredHostPlugins.push(`${entry}:manifest`);
        }
      }
    }
    meta.mirroredHostPlugins = mirroredHostPlugins;

    // Optional companion plugin overlay (e.g. staged antigravity-swe-core Bug #49/#50 fixes alongside standalone antigravity-sttgf)
    if (params?.companionPluginSrc) {
      const cSrc = String(params.companionPluginSrc);
      if (!existsSync(cSrc)) {
        return { isError: true, text: `AGY_CT_COMPANION_PLUGIN_MISSING: ${cSrc} does not exist` };
      }
      const cSlug = String(params?.companionPluginName || "antigravity-swe-core").replace(/[^a-zA-Z0-9._-]/g, "");
      const cDst = join(homeDir, ".gemini/config/plugins", cSlug);
      rmSync(cDst, { recursive: true, force: true });
      cpSync(cSrc, cDst, {
        recursive: true,
        force: true,
        filter: (p) => !/(?:^|\/)(?:__pycache__|\.git|node_modules)(?:\/|$)/.test(p),
      });
    }

    // Optional multi-plugin coexistence overlay: extraCompanionPlugins = [{ name, src, forbidPrefix? }, ...] (or JSON string)
    let extraCompanions = [];
    if (params?.extraCompanionPlugins) {
      try {
        extraCompanions = typeof params.extraCompanionPlugins === "string"
          ? JSON.parse(params.extraCompanionPlugins)
          : params.extraCompanionPlugins;
      } catch (e) {
        return { isError: true, text: `AGY_CT_EXTRA_COMPANIONS_BAD_JSON: ${e.message}` };
      }
    }
    if (Array.isArray(extraCompanions)) {
      for (const comp of extraCompanions) {
        if (!comp || !comp.src || !comp.name) continue;
        const eSrc = String(comp.src);
        const eSlug = String(comp.name).replace(/[^a-zA-Z0-9._-]/g, "");
        if (!existsSync(eSrc)) {
          return { isError: true, text: `AGY_CT_EXTRA_COMPANION_MISSING: ${eSlug} -> ${eSrc}` };
        }
        if (eSlug !== "antigravity-swe-core" && comp.validateStandalone !== false) {
          const fpArg = comp.forbidPrefix ? ` --forbid-prefix ${shq(String(comp.forbidPrefix))}` : "";
          const vRun = runHost(
            `python3 ${shq(VALIDATE_STANDALONE_PY)} --plugin-dir ${shq(eSrc)} --plugin-name ${shq(eSlug)}${fpArg}`,
            15000,
          );
          if (vRun.code !== 0) {
            return { isError: true, text: `AGY_CT_EXTRA_COMPANION_ISOLATION_FAILED (${eSlug}): ${vRun.stdout || vRun.stderr}` };
          }
        }
        const eDst = join(homeDir, ".gemini/config/plugins", eSlug);
        rmSync(eDst, { recursive: true, force: true });
        cpSync(eSrc, eDst, {
          recursive: true,
          force: true,
          filter: (p) => !/(?:^|\/)(?:__pycache__|\.git|node_modules)(?:\/|$)/.test(p),
        });
        mirroredHostPlugins.push(`${eSlug}:staged-companion`);
      }
    }

    // Optional candidate plugin deployment into isolated container home (NEVER host ~/.gemini/config)
    let deployedHashes = {};
    if (params?.pluginSrc) {
      const src = String(params.pluginSrc);
      if (!existsSync(src)) {
        return { isError: true, text: `AGY_CT_PLUGIN_MISSING: ${src} does not exist` };
      }
      const dst = join(homeDir, ".gemini/config/plugins", targetSlug);
      cpSync(src, dst, {
        recursive: true,
        force: true,
        filter: (p) => !/(?:^|\/)(?:__pycache__|\.git|node_modules)(?:\/|$)/.test(p),
      });
      deployedHashes = collectHashes(dst);
    }

    // Optional host-mirrored stub plugins (e.g. "sampleapp") so plugin-presence checks match live host
    const stubList = String(params?.sandboxStubPlugins || "")
      .split(",")
      .map((s) => s.trim().replace(/[^a-zA-Z0-9._-]/g, ""))
      .filter(Boolean);
    for (const stubSlug of stubList) {
      const stubDir = join(homeDir, ".gemini/config/plugins", stubSlug);
      mkdirSync(stubDir, { recursive: true });
      if (!existsSync(join(stubDir, "plugin.json"))) {
        writeFileSync(join(stubDir, "plugin.json"), JSON.stringify({ name: stubSlug, version: "0.0.1-sandbox-stub" }) + "\n", "utf8");
      }
    }

    // Lock 3: Auto-generated Host-Schema MCP Doubles (from ~/.gemini/antigravity/mcp/<server>/*.json)
    const schemaServerList = String(params?.schemaMcpServers || "")
      .split(",")
      .map((s) => s.trim().replace(/[^a-zA-Z0-9._-]/g, ""))
      .filter(Boolean);
    if (schemaServerList.length > 0) {
      const mcpDst = join(runtimeDir, "sandbox-mcp");
      const schemasRoot = join(runtimeDir, "host-mcp-schemas");
      mkdirSync(mcpDst, { recursive: true });
      mkdirSync(schemasRoot, { recursive: true });
      cpSync(SCHEMA_MOCK_MCP_PY, join(mcpDst, "schema_mock_mcp.py"), { force: true });
      const mcpServersCfg = {};
      for (const srvName of schemaServerList) {
        const hostSchemaDir = join(HOST_MCP_SCHEMAS_DIR, srvName);
        if (!existsSync(hostSchemaDir)) {
          return { isError: true, text: `AGY_CT_HOST_MCP_SCHEMA_MISSING: ${hostSchemaDir} does not exist` };
        }
        cpSync(hostSchemaDir, join(schemasRoot, srvName), { recursive: true, force: true });
        mcpServersCfg[srvName] = {
          command: "python3",
          args: ["/sandbox/run/sandbox-mcp/schema_mock_mcp.py"],
          env: {
            CT_MCP_SERVER_NAME: srvName,
            CT_MCP_SCHEMA_DIR: `/sandbox/run/host-mcp-schemas/${srvName}`,
            CT_MCP_OVERRIDES: "/workspace/.ct_mcp_overrides.json",
          },
        };
      }
      writeFileSync(join(homeDir, ".gemini/config/mcp_config.json"), JSON.stringify({ mcpServers: mcpServersCfg }, null, 2) + "\n", "utf8");
    } else if (params?.sandboxMcpDir) {
      // Legacy custom sandbox MCP directory fallback
      const mcpSrc = String(params.sandboxMcpDir);
      if (!existsSync(mcpSrc)) {
        return { isError: true, text: `AGY_CT_SANDBOX_MCP_MISSING: ${mcpSrc} does not exist` };
      }
      const mcpDst = join(runtimeDir, "sandbox-mcp");
      cpSync(mcpSrc, mcpDst, { recursive: true, force: true });
      const cfgIn = join(mcpDst, "mcp_config.json");
      if (existsSync(cfgIn)) {
        const cfgText = readFileSync(cfgIn, "utf8").replaceAll("${SANDBOX_MCP_DIR}", "/sandbox/run/sandbox-mcp");
        writeFileSync(join(homeDir, ".gemini/config/mcp_config.json"), cfgText, "utf8");
      }
    }

    if (backend === "docker") {
      const img = String(params?.image || "omp-ct:master");
      const memMb = Number(params?.memoryLimitMb || 4096);
      const cpus = String(params?.cpuLimit || "4");
      const run = runHost(
        `docker run -d --name ${shq(name)} --label agy-ct=owned --memory ${memMb}m --cpus ${cpus} ` +
        `-e HOME=/sandbox/home -e AGY_SYSTEMONE_URL=http://172.17.0.1:8090/v1/systemone ` +
        `-v ${shq(HOST_AGY_BIN)}:/opt/agy:ro -v ${shq(homeDir)}:/sandbox/home -v ${shq(wsDir)}:/workspace ` +
        `-v agy-ct-auth:/sandbox/home/.config/antigravity ${shq(img)} sleep infinity`,
        60000,
      );
      if (run.code !== 0) {
        return { isError: true, text: `AGY_CT_DOCKER_FAILED: ${(run.stderr || run.stdout).slice(0, 500)}` };
      }
    } else if (backend === "openshell") {
      // Fail CLOSED — NEVER fall back silently to bwrap when openshell is requested!
      const stChk = runHost("openshell status", 8000);
      if (stChk.code !== 0 || !/Connected/i.test(stChk.stdout)) {
        return {
          isError: true,
          text: `AGY_CT_OPENSHELL_UNAVAILABLE: openshell gateway not connected (refusing to fall back to bwrap). Output: ${(stChk.stderr || stChk.stdout).slice(0, 400)}`,
        };
      }
      const img = String(params?.image || OPENSHELL_DEFAULT_IMAGE);
      const policyPath = String(params?.policyPath || OPENSHELL_DEFAULT_POLICY);
      const memMb = Number(params?.memoryLimitMb || 4096);
      const cpus = String(params?.cpuLimit || "4");
      const osName = openshellSandboxName(name);
      meta.openshellName = osName;
      // Ensure prior sandbox with same name is deleted cleanly before creating
      runHost(`openshell sandbox delete ${shq(osName)} 2>/dev/null || true`, 15000);
      const createArgs = [
        "sandbox", "create",
        "--name", osName,
        "--from", img,
        "--detach",
        "--no-tty",
        "--cpu", cpus,
        "--memory", `${memMb}Mi`,
        "--env", "HOME=/sandbox/home",
        "--env", `AGY_CT_SANDBOX=${name}`,
        "--env", "AGY_SYSTEMONE_URL=http://127.0.0.1:8090/v1/systemone",
      ];
      if (existsSync(policyPath)) {
        createArgs.push("--policy", policyPath);
      }
      if (meta.ctStateMirrorDir && existsSync(meta.ctStateMirrorDir)) {
        createArgs.push("--env", "AGY_CT_STATE_ROOT=/sandbox/ct-state");
      }
      if (meta.enableCoverage) {
        createArgs.push(
          "--env", "AGY_CT_COVERAGE_DIR=/sandbox/run/coverage",
          "--env", "AGY_CT_COVERAGE_PREFIX=/sandbox/home/.gemini/config/plugins/",
          "--env", "PYTHONPATH=/sandbox/run/ct-trace-hook",
        );
      }
      createArgs.push("--", "sleep", "infinity");
      const cr = spawnSync("openshell", createArgs, { encoding: "utf8", timeout: 120000, maxBuffer: 16 * 1024 * 1024 });
      if ((cr.status ?? 1) !== 0) {
        return {
          isError: true,
          text: `AGY_CT_OPENSHELL_CREATE_FAILED: ${(cr.stderr || cr.stdout || "").slice(-600)}`,
        };
      }
      // Upload staged sandbox home, workspace, runtime trace hook, and mirrored sibling state into Landlock RW /sandbox.
      // Note: openshell sandbox upload <dir> /sandbox places <basename(dir)> at /sandbox/<basename(dir)>.
      for (const loc of [homeDir, wsDir, runtimeDir]) {
        const up = openshellUpload(name, loc, "/sandbox", 60000);
        if (up.code !== 0) {
          return {
            isError: true,
            text: `AGY_CT_OPENSHELL_UPLOAD_FAILED (${loc} -> /sandbox): ${(up.stderr || up.stdout).slice(0, 400)}`,
          };
        }
      }
      openshellExec(name, "cp -a /sandbox/workspace/. /workspace/ 2>/dev/null || true; rm -rf /sandbox/workspace", 10000);
      if (meta.ctStateMirrorDir && existsSync(meta.ctStateMirrorDir)) {
        openshellUpload(name, meta.ctStateMirrorDir, "/sandbox", 60000);
        openshellExec(name, "rm -rf /sandbox/ct-state && mv /sandbox/ct-state-mirror /sandbox/ct-state 2>/dev/null || true", 10000);
      }
    }

    // Verify isolation: host $HOME/.gemini MUST NOT exist inside container
    const iso = containerExec(meta, "test ! -e $HOME/.gemini && echo ISOLATED_OK && /opt/agy --version");
    if (!iso.stdout.includes("ISOLATED_OK")) {
      return {
        isError: true,
        text: `AGY_CT_ISOLATION_BREACH: container could see host ~/.gemini or failed boot: ${iso.stdout} ${iso.stderr}`,
      };
    }

    // Boot headed agy CLI inside tmux (240x60)
    const agyCmd = `/opt/agy --model ${model} --effort ${effort} --dangerously-skip-permissions`;
    if (backend === "bwrap") {
      const bwrapCmd = [...bwrapPrefix(meta), "/bin/bash", "-lc", `cd /workspace && exec ${agyCmd}`]
        .map(shq)
        .join(" ");
      writeFileSync(streamFile, "", "utf8");
      const boot = runHost(
        `tmux -S ${shq(tmuxSocket)} new-session -d -s ${shq(session)} -x 240 -y 60 ${shq(bwrapCmd)} && ` +
        `tmux -S ${shq(tmuxSocket)} pipe-pane -t ${shq(session)} -o ${shq(`cat >> ${streamFile}`)} && echo TMUX_OK`,
      );
      if (!boot.stdout.includes("TMUX_OK")) {
        return { isError: true, text: `AGY_CT_TMUX_BOOT_FAILED: ${boot.stderr || boot.stdout}` };
      }
    } else {
      const boot = containerExec(
        meta,
        `tmux new-session -d -s ${shq(session)} -x 240 -y 60 ${shq(`cd /workspace && ${agyCmd}`)} && ` +
        `tmux pipe-pane -t ${shq(session)} -o 'cat >> /tmp/tui-stream.txt' && echo TMUX_OK`,
      );
      if (!boot.stdout.includes("TMUX_OK")) {
        return { isError: true, text: `AGY_CT_DOCKER_TMUX_FAILED: ${boot.stderr || boot.stdout}` };
      }
    }

    // Enable native mouse-wheel copy-mode scrolling + 50k history in Antigravity sidebar terminal
    configureTmuxScroll(meta);

    // Wait briefly and auto-clear trust prompt if shown
    await sleep(2500);
    for (let i = 0; i < 6; i++) {
      const cap = tmuxExec(meta, `capture-pane -t ${shq(session)} -p 2>/dev/null`);
      if (/trust this folder|trust the files|press enter/i.test(cap.stdout)) {
        tmuxExec(meta, `send-keys -t ${shq(session)} Enter`);
        await sleep(1500);
      }
      if (/gemini-4|hydrogen|Ask anything|Type a message|>/i.test(cap.stdout)) break;
      await sleep(1200);
    }

    saveMeta(name, meta);
    const agyVer = iso.stdout.split("\n").map((l) => l.trim()).filter(Boolean).pop() || "unknown";
    const sidebarAttach = bindContainerToSession(meta, ownerConversationId);
    return {
      text: JSON.stringify(
        {
          ok: true,
          action: "setup",
          containerName: name,
          backend,
          model,
          effort,
          agyVersion: agyVer,
          hostIsolation: "PROVEN (host ~/.gemini absent in container)",
          containerHome: homeDir,
          workspace: wsDir,
          sidebarAttach,
          deployedFileCount: Object.keys(deployedHashes).length,
          deployedHashes,
        },
        null,
        2,
      ),
    };
  }

  const meta = loadMeta(name);
  if (!meta) {
    return { isError: true, text: `AGY_CT_NOT_FOUND: container "${name}" has not been setup.` };
  }

  if (action === "deploy") {
    const src = String(params?.pluginSrc || params?.distPath || "");
    if (!src || !existsSync(src)) {
      return { isError: true, text: `AGY_CT_DEPLOY_MISSING: src "${src}" not found` };
    }
    const slug = String(params?.pluginName || "antigravity-swe-core").replace(/[^a-zA-Z0-9._-]/g, "");
    if (slug !== "antigravity-swe-core" && params?.allowCoupled !== true) {
      const forbidArg = params?.forbidPrefix ? ` --forbid-prefix ${shq(String(params.forbidPrefix))}` : "";
      const vRun = runHost(
        `python3 ${shq(VALIDATE_STANDALONE_PY)} --plugin-dir ${shq(src)} --plugin-name ${shq(slug)}${forbidArg}`,
        15000,
      );
      if (vRun.code !== 0) {
        return { isError: true, text: `AGY_CT_STANDALONE_ISOLATION_FAILED: ${vRun.stdout || vRun.stderr}` };
      }
    }
    const dst = join(meta.homeDir, ".gemini/config/plugins", slug);
    mkdirSync(dst, { recursive: true });
    cpSync(src, dst, {
      recursive: true,
      force: true,
      filter: (p) => !/(?:^|\/)(?:__pycache__|\.git|node_modules)(?:\/|$)/.test(p),
    });
    if (meta.backend === "openshell") {
      const up = openshellUpload(meta.name, dst, "/sandbox/home/.gemini/config/plugins", 60000);
      if (up.code !== 0) {
        return { isError: true, text: `AGY_CT_OPENSHELL_DEPLOY_FAILED: ${(up.stderr || up.stdout).slice(0, 400)}` };
      }
    }
    const hashes = collectHashes(dst);
    return {
      text: JSON.stringify({ ok: true, action: "deploy", backend: meta.backend, target: dst, fileCount: Object.keys(hashes).length, hashes }, null, 2),
    };
  }

  if (action === "alive") {
    const chk = tmuxExec(meta, `has-session -t ${shq(meta.session)} 2>/dev/null && echo ALIVE || echo DEAD`);
    const alive = chk.stdout.includes("ALIVE");
    return {
      text: JSON.stringify({ ok: alive, containerName: name, backend: meta.backend, tmuxAlive: alive, model: meta.model }, null, 2),
    };
  }

  if (action === "send") {
    const prompt = String(params?.prompt || "");
    if (!prompt) return { isError: true, text: "AGY_CT_EMPTY_PROMPT: prompt is required" };
    const beforeSize = existsSync(meta.streamFile) ? statSync(meta.streamFile).size : 0;
    tmuxExec(meta, `send-keys -t ${shq(meta.session)} -l ${shq(prompt)}`);
    if (params?.sendEnter !== false) {
      await sleep(150);
      tmuxExec(meta, `send-keys -t ${shq(meta.session)} Enter`);
    }
    const wait = params?.waitForCompletion !== false;
    const maxWaitMs = Number(params?.maxWaitMs || 45000);
    if (wait) {
      const start = Date.now();
      let lastPane = "";
      let stableMs = 0;
      await sleep(2000);
      while (Date.now() - start < maxWaitMs) {
        const cur = tmuxExec(meta, `capture-pane -t ${shq(meta.session)} -p 2>/dev/null`).stdout;
        const tailLines = cur.split("\n").slice(-15).join("\n");
        const isBusy =
          /[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏⣷⣯⣟⡿⢿⣻⣽⣾]\s*(?:Loading|Working|Thinking|Running)/i.test(tailLines) ||
          /alt\+m to send immediately|esc to interrupt|ctrl\+c to cancel/i.test(tailLines);
        if (!isBusy && cur === lastPane && cur.length > 0) {
          stableMs += 1500;
          if (stableMs >= 6000) break;
        } else {
          lastPane = cur;
          stableMs = 0;
        }
        await sleep(1500);
      }
    }
    const pane = tmuxExec(meta, `capture-pane -t ${shq(meta.session)} -p -S -60 2>/dev/null`).stdout;
    const compactPane = pane.replace(/\n{3,}/g, "\n\n");
    const afterSize = existsSync(meta.streamFile) ? statSync(meta.streamFile).size : 0;
    return {
      text: JSON.stringify(
        {
          ok: true,
          action: "send",
          streamDeltaBytes: Math.max(0, afterSize - beforeSize),
          paneTail: compactPane.split("\n").slice(-60).join("\n"),
        },
        null,
        2,
      ),
    };
  }

  if (action === "key") {
    const keys = Array.isArray(params?.keys) ? params.keys : params?.key ? [String(params.key)] : [];
    if (keys.length === 0) return { isError: true, text: "AGY_CT_NO_KEY: pass key or keys[]" };
    for (const k of keys) {
      tmuxExec(meta, `send-keys -t ${shq(meta.session)} ${shq(String(k))}`);
      await sleep(150);
    }
    const pane = tmuxExec(meta, `capture-pane -t ${shq(meta.session)} -p 2>/dev/null`).stdout;
    return { text: JSON.stringify({ ok: true, keys, paneTail: pane.split("\n").slice(-25).join("\n") }, null, 2) };
  }

  if (action === "read") {
    const pane = tmuxExec(meta, `capture-pane -t ${shq(meta.session)} -p -S -200 2>/dev/null`).stdout;
    return { text: pane || "(empty pane)" };
  }

  if (action === "check") {
    const pattern = String(params?.pattern || "");
    if (!pattern) return { isError: true, text: "AGY_CT_CHECK_NO_PATTERN: pattern is required" };
    const rx = new RegExp(pattern, "i");
    const pane = tmuxExec(meta, `capture-pane -t ${shq(meta.session)} -p -S -400 2>/dev/null`).stdout;
    const rawStream = existsSync(meta.streamFile) ? readFileSync(meta.streamFile, "utf8") : "";
    const fromBytes = typeof params?.fromBytes === "number" ? params.fromBytes : meta.readCursor || 0;
    const delta = rawStream.slice(fromBytes);
    meta.readCursor = rawStream.length;
    saveMeta(name, meta);
    const matchedPane = rx.test(pane);
    const matchedStream = rx.test(delta);
    return {
      text: JSON.stringify(
        {
          ok: matchedPane || matchedStream,
          pattern,
          matchedPane,
          matchedStream,
          streamCursor: meta.readCursor,
          deltaBytes: delta.length,
        },
        null,
        2,
      ),
    };
  }

  if (action === "clear") {
    if (existsSync(meta.streamFile)) writeFileSync(meta.streamFile, "", "utf8");
    meta.readCursor = 0;
    saveMeta(name, meta);
    return { text: JSON.stringify({ ok: true, action: "clear", streamCursor: 0 }) };
  }

  if (action === "files") {
    const sub = String(params?.path || "/workspace");
    const r = containerExec(meta, `find ${shq(sub)} -maxdepth 3 -not -path '*/.git/*' 2>&1 | head -n 100`);
    return { isError: r.code !== 0, text: r.stdout || r.stderr };
  }

  if (action === "cp") {
    const direction = String(params?.direction || "to-container").toLowerCase();
    const src = String(params?.src || params?.localPath || "");
    const dest = String(params?.dest || params?.containerPath || "");
    if (!src || !dest) return { isError: true, text: "AGY_CT_CP_ARGS: src and dest are required" };
    if (meta.backend === "openshell") {
      if (direction === "to-container") {
        if (!existsSync(src)) return { isError: true, text: `AGY_CT_CP_MISSING: ${src}` };
        const up = openshellUpload(meta.name, src, dest, 60000);
        if (up.code !== 0) return { isError: true, text: `AGY_CT_OPENSHELL_UPLOAD_FAILED: ${up.stderr || up.stdout}` };
        return { text: JSON.stringify({ ok: true, backend: "openshell", direction, src, dest }) };
      }
      mkdirSync(dirname(dest), { recursive: true });
      const dl = openshellDownload(meta.name, src, dest, 60000);
      if (dl.code !== 0) return { isError: true, text: `AGY_CT_OPENSHELL_DOWNLOAD_FAILED: ${dl.stderr || dl.stdout}` };
      return { text: JSON.stringify({ ok: true, backend: "openshell", direction, src, dest }) };
    }
    const resolveInSandbox = (p) => {
      if (p.startsWith("/workspace/")) return join(meta.wsDir, p.slice("/workspace/".length));
      if (p === "/workspace") return meta.wsDir;
      if (p.startsWith("/sandbox/home/")) return join(meta.homeDir, p.slice("/sandbox/home/".length));
      return join(meta.wsDir, p.replace(/^\/+/, ""));
    };
    if (direction === "to-container") {
      if (!existsSync(src)) return { isError: true, text: `AGY_CT_CP_MISSING: ${src}` };
      const target = resolveInSandbox(dest);
      mkdirSync(dirname(target), { recursive: true });
      cpSync(src, target, { recursive: true, force: true });
      return { text: JSON.stringify({ ok: true, direction, src, target, sha256: statSync(target).isFile() ? sha256File(target) : null }) };
    }
    const source = resolveInSandbox(src);
    if (!existsSync(source)) return { isError: true, text: `AGY_CT_CP_MISSING_IN_SANDBOX: ${src}` };
    mkdirSync(dirname(dest), { recursive: true });
    cpSync(source, dest, { recursive: true, force: true });
    return { text: JSON.stringify({ ok: true, direction, source, dest }) };
  }

  if (action === "export") {
    const outDir = String(params?.out || join(meta.runtimeDir, `export-${Date.now()}`));
    mkdirSync(outDir, { recursive: true });
    const pane = tmuxExec(meta, `capture-pane -t ${shq(meta.session)} -p -S -500 2>/dev/null`).stdout;
    writeFileSync(join(outDir, "pane.txt"), pane, "utf8");
    if (existsSync(meta.streamFile)) cpSync(meta.streamFile, join(outDir, "tui-stream.txt"), { force: true });
    const dbSrc = join(meta.homeDir, ".gemini/config/state/verify_gate.sqlite");
    if (existsSync(dbSrc)) cpSync(dbSrc, join(outDir, "verify_gate.sqlite"), { force: true });
    const epDbSrc = join(meta.homeDir, ".gemini/config/state/epoch_continuity.sqlite");
    if (existsSync(epDbSrc)) cpSync(epDbSrc, join(outDir, "epoch_continuity.sqlite"), { force: true });
    const tdDbSrc = join(meta.homeDir, ".gemini/config/state/tencentdb_runtime.sqlite");
    if (existsSync(tdDbSrc)) cpSync(tdDbSrc, join(outDir, "tencentdb_runtime.sqlite"), { force: true });
    return {
      text: JSON.stringify(
        {
          ok: true,
          action: "export",
          outDir,
          hasDb: existsSync(dbSrc),
          hasEpochDb: existsSync(epDbSrc),
          hasTencentDb: existsSync(tdDbSrc),
        },
        null,
        2,
      ),
    };
  }

  if (action === "suite") {
    let specs;
    try {
      specs = typeof params?.scenarios === "string" ? JSON.parse(params.scenarios) : params?.scenarios;
    } catch (e) {
      return { isError: true, text: `AGY_CT_SUITE_BAD_JSON: ${e.message}` };
    }
    if (!Array.isArray(specs) || specs.length === 0) {
      return { isError: true, text: "AGY_CT_SUITE_EMPTY: pass scenarios JSON array [{name, prompt, passToken, failToken?, maxWaitMs?}]" };
    }
    const results = [];
    for (const sc of specs) {
      const sendRes = await executeAction({
        action: "send",
        containerName: name,
        prompt: String(sc.prompt || ""),
        waitForCompletion: true,
        maxWaitMs: Number(sc.maxWaitMs || 40000),
      });
      const dbRes = await executeAction({ action: "inspect-db", containerName: name });
      const paneRes = await executeAction({ action: "read", containerName: name });
      const combined = `${paneRes.text}\n${dbRes.text}`;
      const passToken = String(sc.passToken || "");
      const failToken = String(sc.failToken || "");
      const passMatch = passToken ? combined.includes(passToken) : false;
      const failAbsent = failToken ? !combined.includes(failToken) : true;
      const verdict = passMatch && failAbsent ? "PASS" : "FAIL";
      results.push({
        name: String(sc.name || "unnamed"),
        passToken,
        failToken,
        passTokenMatch: passMatch,
        failTokenAbsent: failAbsent,
        verdict,
        streamDeltaBytes: sendRes.isError ? 0 : (JSON.parse(sendRes.text).streamDeltaBytes ?? 0),
      });
    }
    meta.verdicts = results;
    saveMeta(name, meta);
    const passed = results.filter((r) => r.verdict === "PASS").length;
    return {
      isError: passed !== results.length,
      text: JSON.stringify({ ok: passed === results.length, passed, total: results.length, results }, null, 2),
    };
  }

  if (action === "screenshot" || action === "shot") {
    const ansiPath = join(meta.runtimeDir, `pane-${Date.now()}.ansi`);
    const outPng = String(params?.out || join(meta.runtimeDir, `shot-${Date.now()}.png`));
    const cap = tmuxExec(meta, `capture-pane -t ${shq(meta.session)} -p -e 2>/dev/null`);
    if (cap.code !== 0 || !cap.stdout.trim()) {
      return { isError: true, text: `AGY_CT_CAPTURE_EMPTY: tmux capture-pane returned empty/err: ${cap.stderr}` };
    }
    writeFileSync(ansiPath, cap.stdout, "utf8");
    const ren = runHost(`python3 ${shq(RENDER_PANE_PY)} ${shq(ansiPath)} ${shq(outPng)}`, 20000);
    if (ren.code !== 0) {
      return { isError: true, text: `AGY_CT_RENDER_FAILED: ${ren.stderr || ren.stdout}` };
    }
    return {
      text: JSON.stringify(
        {
          ok: true,
          action: "screenshot",
          pngPath: outPng,
          renderMeta: ren.stdout.trim(),
          note: "OPEN pngPath via read_file to visually verify status bar, model, and rendered frames.",
        },
        null,
        2,
      ),
    };
  }

  if (action === "exec") {
    const cmd = String(params?.command || "");
    if (!cmd) return { isError: true, text: "AGY_CT_EMPTY_CMD: command is required" };
    if (isFirewallEnabled() && EXEC_BLOCKED.test(cmd)) {
      return {
        isError: true,
        text: `AGY_CT_FIREWALL_BLOCKED: refused host/config-mutation command in exec ("${cmd.slice(0, 120)}"). Use sanctioned actions (deploy/send/key/cp) or firewall enable=disable.`,
      };
    }
    const r = containerExec(meta, cmd, Number(params?.timeoutMs || 25000));
    return {
      isError: r.code !== 0,
      text: JSON.stringify({ exitCode: r.code, stdout: r.stdout.slice(0, 12000), stderr: r.stderr.slice(0, 4000) }, null, 2),
    };
  }

  if (action === "inspect-db") {
    const py = `
import json, sqlite3, glob, os
home = "/sandbox/home"
out = {"db_exists": False, "tables": {}, "epoch_db_exists": False, "epoch_tables": {}, "transcripts": []}
for key_exists, key_tables, fname in (
    ("db_exists", "tables", "verify_gate.sqlite"),
    ("epoch_db_exists", "epoch_tables", "epoch_continuity.sqlite"),
):
    db_path = f"{home}/.gemini/config/state/{fname}"
    out[key_exists] = os.path.exists(db_path)
    if os.path.exists(db_path):
        con = sqlite3.connect(db_path)
        for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            cnt = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            rows = con.execute(f"SELECT * FROM {t} ORDER BY rowid DESC LIMIT 8").fetchall()
            out[key_tables][t] = {"count": cnt, "latest": rows}
        con.close()
for tp in sorted(glob.glob(f"{home}/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl")):
    lines = open(tp, encoding="utf-8", errors="replace").read().splitlines()
    out["transcripts"].append({"path": tp, "steps": len(lines)})
print(json.dumps(out, default=str))
`;
    const r = containerExec(meta, `python3 -c ${shq(py)}`, 15000);
    return { isError: r.code !== 0, text: r.stdout || r.stderr };
  }

  if (action === "logs") {
    const r = containerExec(meta, "tail -n 60 /sandbox/home/.gemini/antigravity-cli/cli.log 2>&1 || echo NO_LOG");
    return { text: r.stdout || r.stderr };
  }

  if (action === "restart") {
    tmuxExec(meta, `kill-session -t ${shq(meta.session)} 2>/dev/null || true`);
    const agyCmd = `/opt/agy --model ${meta.model} --effort ${meta.effort} --dangerously-skip-permissions`;
    const bwrapCmd = [...bwrapPrefix(meta), "/bin/bash", "-lc", `cd /workspace && exec ${agyCmd}`]
      .map(shq)
      .join(" ");
    const boot =
      meta.backend === "bwrap"
        ? runHost(`tmux -S ${shq(meta.tmuxSocket)} new-session -d -s ${shq(meta.session)} -x 240 -y 60 ${shq(bwrapCmd)} && echo RESTART_OK`)
        : containerExec(meta, `tmux new-session -d -s ${shq(meta.session)} -x 240 -y 60 ${shq(`cd /workspace && ${agyCmd}`)} && echo RESTART_OK`);
    if (boot.stdout.includes("RESTART_OK")) configureTmuxScroll(meta);
    return { isError: !boot.stdout.includes("RESTART_OK"), text: boot.stdout || boot.stderr };
  }

  if (action === "report") {
    const outPath = String(params?.out || join(meta.wsDir, ".agy-ct/container-test-results.json"));
    const scenarios = params?.scenarios
      ? (typeof params.scenarios === "string" ? JSON.parse(params.scenarios) : params.scenarios)
      : meta.verdicts;
    const allowSmoke = params?.allowSmokeReport === true;

    // Mechanical Capability-Matrix Coverage & Silent-Gate Guard (prevents 2-prompt toy smoke reports)
    const dbCheck = await executeAction({ action: "inspect-db", containerName: name });
    let dbSummary = {};
    try {
      dbSummary = JSON.parse(dbCheck.text || "{}");
    } catch {}
    if (!allowSmoke) {
      const deficits = [];
      if (!Array.isArray(scenarios) || scenarios.length < 4) {
        deficits.push(`only ${Array.isArray(scenarios) ? scenarios.length : 0} scenarios — >=4 required (Capability-Matrix Coverage Law)`);
      } else {
        const hasPos = scenarios.some((s) => /pos|positive|attack|catch|block|flawed|refused/i.test(`${s.polarity || ""} ${s.type || ""} ${s.name || ""} ${s.verdict || ""}`));
        const hasNeg = scenarios.some((s) => /neg|negative|clean|legit|allow|benign/i.test(`${s.polarity || ""} ${s.type || ""} ${s.name || ""} ${s.verdict || ""}`));
        if (!hasPos) deficits.push("missing POSITIVE control scenario (must prove enforcement/mechanism actually fires)");
        if (!hasNeg) deficits.push("missing NEGATIVE control scenario (must prove zero false-block misfires)");
      }
      const vgTables = dbSummary.tables || {};
      const epTables = dbSummary.epoch_tables || {};
      const hookRows =
        Number(vgTables.stop_review_runs?.count || 0) +
        Number(vgTables.gate_events?.count || 0) +
        Number(epTables.delta_staging_ring?.count || 0);
      if (dbSummary.db_exists && hookRows === 0) {
        deficits.push("SILENT_GATE_FALSE_GREEN: container verify_gate/epoch_continuity DBs have 0 hook rows");
      }
      if (deficits.length > 0) {
        return {
          isError: true,
          text: `AGY_CT_THEATRICAL_REPORT_REFUSED: ${deficits.join("; ")}. Run real per-capability POSITIVE+NEGATIVE scenarios and verify live container SQLite rows (or pass allowSmokeReport=true explicitly for a smoke-only boot).`,
        };
      }
    }

    const aliveChk = tmuxExec(meta, `has-session -t ${shq(meta.session)} 2>/dev/null && echo ALIVE || echo DEAD`);
    const containerAlive = aliveChk.stdout.includes("ALIVE");
    mkdirSync(dirname(outPath), { recursive: true });
    const payload = {
      containerName: name,
      backend: meta.backend,
      model: meta.model,
      effort: meta.effort,
      ownerConversationId: meta.ownerConversationId || null,
      containerAlive,
      keepAlivePolicy: "KEEP_ALIVE_UNTIL_OPERATOR_SIGNOFF",
      planSha: meta.planSha,
      recordedAt: new Date().toISOString(),
      dbCounts: {
        verify_gate: Object.fromEntries(Object.entries(dbSummary.tables || {}).map(([k, v]) => [k, v.count])),
        epoch_continuity: Object.fromEntries(Object.entries(dbSummary.epoch_tables || {}).map(([k, v]) => [k, v.count])),
      },
      scenarios,
    };
    writeFileSync(outPath, JSON.stringify(payload, null, 2) + "\n", "utf8");
    return {
      text: JSON.stringify(
        {
          ok: true,
          reportPath: outPath,
          sha256: sha256File(outPath),
          containerAlive,
          scenarioCount: Array.isArray(scenarios) ? scenarios.length : 0,
          dbCounts: payload.dbCounts,
        },
        null,
        2,
      ),
    };
  }

  if (action === "attach-sidebar") {
    const convId = resolveConversationId(params);
    const mode = String(params?.mode || "sidecar").toLowerCase();
    const res =
      mode === "native-cdp"
        ? await attachSidebarViaCdpLocked(meta, convId)
        : bindContainerToSession(meta, convId);
    return { isError: !res.ok, text: JSON.stringify({ action: "attach-sidebar", containerName: name, ...res }, null, 2) };
  }

  if (action === "stop") {
    if (meta.faultProxyPid) {
      try { process.kill(Number(meta.faultProxyPid), "SIGTERM"); } catch {}
    }
    runHost(`tmux -S ${shq(meta.tmuxSocket)} kill-server 2>/dev/null || true`);
    // Reap any lingering container-scoped fault proxy, tmux, bwrap, or child sandbox MCP processes
    // via /proc scan (never pkill -f, which self-matches its own sh -c wrapper).
    if (meta.baseDir) {
      const reaperPy = `
import os, signal, time
needle = ${JSON.stringify(meta.baseDir)}
skip = {os.getpid(), os.getppid()}
def find_pids():
    out = []
    for d in os.listdir('/proc'):
        if not d.isdigit(): continue
        pid = int(d)
        if pid in skip: continue
        try:
            cmd = open(f'/proc/{pid}/cmdline', 'rb').read().decode('utf-8', 'ignore')
            if needle in cmd: out.append(pid)
        except Exception:
            pass
    return out
for sig in (signal.SIGTERM, signal.SIGKILL):
    pids = find_pids()
    if not pids: break
    for p in pids:
        try: os.kill(p, sig)
        except Exception: pass
    if sig == signal.SIGTERM: time.sleep(0.2)
`;
      runHost(`python3 -c ${shq(reaperPy)} 2>/dev/null || true`);
    }
    if (meta.backend === "docker") runHost(`docker rm -f ${shq(name)} 2>/dev/null || true`);
    if (meta.backend === "openshell") runHost(`openshell sandbox delete ${shq(meta.openshellName || openshellSandboxName(name))} 2>/dev/null || true`, 20000);
    if (params?.cleanup === true) rmSync(meta.baseDir, { recursive: true, force: true });
    return { text: JSON.stringify({ ok: true, action: "stop", containerName: name, backend: meta.backend, cleaned: params?.cleanup === true }, null, 2) };
  }

  return { isError: true, text: `AGY_CT_UNHANDLED: ${action}` };
}

#!/usr/bin/env node
// agy_ui_mcp.mjs — Zero-Hijack Antigravity Computer Use (`antigravity-computer-use`) MCP Server (v2.1)
//
// HARD INVARIANT:
//   `antigravity-computer-use` (`antigravity_ui` MCP) is the default "computer use" runtime for
//   Antigravity itself, its session Aux Sidebar, and all live Antigravity plugins (distinct from
//   external `agent-computer`).
//   Agents NEVER hijack the operator's mouse, keyboard, focus, or other conversations.
//   All interactive navigation (open_plugin, open_url, click, click_text, type, key, scroll,
//   screenshot, eval, console) executes inside a PRIVATE per-session offscreen Chromium shadow
//   viewport (1440x900 or custom WxH) connected to live Antigravity plugin sidecars discovered
//   passively via dynamic loopback CDP auto-discovery (ANTIGRAVITY_CDP_PORT -> :9229 ->
//   ~/.config/Antigravity/DevToolsActivePort).
//
//   The operator's live Electron window is strictly READ-ONLY for observation (`status`, `targets`,
//   `plugins`, `sidebar_tabs`, `peek_operator_window`) plus strictly session-scoped, focus-preserving
//   Aux Sidebar tab inspection/opening (`open_sidebar_tab` for the active conversationId ONLY).
//   Any attempt to mutate the foreground window directly is mechanically refused with
//   AGY_UI_FOREGROUND_HIJACK_REFUSED or CROSS_CONVERSATION_HIJACK_REFUSED.

import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const DEVTOOLS_ACTIVE_PORT_CANDIDATES = [
  join(homedir(), '.config', 'Antigravity', 'DevToolsActivePort'),
  join(homedir(), '.config', 'antigravity', 'DevToolsActivePort'),
];
const OUT_DIR = join(homedir(), '.gemini', 'antigravity', 'plugin_data', 'antigravity-ui');

const CHROME_CANDIDATES = [
  join(homedir(), '.cache', 'puppeteer', 'chrome', 'linux-154.0.8037.57', 'chrome-linux64', 'chrome'),
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
];

const DARK_THEME_VARS = {
  '--background': '#0d0e12',
  '--foreground': '#eceef2',
  '--card': '#14161c',
  '--card-foreground': '#eceef2',
  '--muted': '#1b1d24',
  '--muted-foreground': '#8b949e',
  '--border': '#262933',
  '--primary': '#60a5fa',
  '--primary-foreground': '#0d0e12',
};

// ── Dynamic Passive CDP Discovery (env -> :9229 -> DevToolsActivePort) ─────
function resolveCdpCandidates() {
  const candidates = [];
  const seen = new Set();
  const add = (port, source) => {
    const n = Number(port);
    if (!Number.isInteger(n) || n < 1 || n > 65535 || seen.has(n)) return;
    seen.add(n);
    candidates.push({ port: n, base: `http://127.0.0.1:${n}`, source });
  };

  if (process.env.ANTIGRAVITY_CDP_PORT) {
    add(parseInt(process.env.ANTIGRAVITY_CDP_PORT, 10), 'env:ANTIGRAVITY_CDP_PORT');
  }
  add(9229, 'default:9229');

  for (const fp of DEVTOOLS_ACTIVE_PORT_CANDIDATES) {
    try {
      if (!existsSync(fp)) continue;
      const firstLine = readFileSync(fp, 'utf8').split(/\r?\n/)[0]?.trim();
      const parsed = parseInt(firstLine || '', 10);
      if (Number.isInteger(parsed) && parsed > 0) {
        add(parsed, `DevToolsActivePort:${fp}`);
      }
    } catch { /* ignore unreadable DevToolsActivePort */ }
  }
  return candidates;
}

async function listHostTargets() {
  const candidates = resolveCdpCandidates();
  const tried = [];
  for (const cand of candidates) {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 1800);
    try {
      const r = await fetch(`${cand.base}/json/list`, { signal: ctrl.signal });
      if (!r.ok) {
        tried.push(`${cand.port}(${cand.source}):HTTP_${r.status}`);
        continue;
      }
      const targets = await r.json();
      if (Array.isArray(targets)) {
        return {
          ok: true,
          cdpPort: cand.port,
          cdpBase: cand.base,
          cdpSource: cand.source,
          targets,
        };
      }
      tried.push(`${cand.port}(${cand.source}):INVALID_JSON`);
    } catch (e) {
      tried.push(`${cand.port}(${cand.source}):${e?.message || 'unreachable'}`);
    } finally {
      clearTimeout(t);
    }
  }
  return {
    ok: false,
    error: 'ANTIGRAVITY_CDP_NOT_ACTIVE',
    detail: `Antigravity CDP is not listening on any candidate port (${tried.join('; ') || 'none'}).`,
    probed: tried,
  };
}

function discoverLivePlugins(targets) {
  const map = new Map();
  for (const t of targets) {
    const u = String(t.url || '');
    const m = /^plugin:\/\/([^/]+)-(\d+)\/\?(.*)$/.exec(u);
    if (!m) continue;
    const [, rawId, portStr, qs] = m;
    const port = Number(portStr);
    const sp = new URLSearchParams(qs);
    const token = sp.get('token') || '';
    const parts = rawId.split('--');
    const pluginKey = parts[0];
    const sidecarFolder = parts[1] || parts[0];
    const sidecarId = parts.length > 1 ? `${pluginKey}/${sidecarFolder}` : pluginKey;
    const hasInnerApp = targets.some((x) => String(x.url || '').startsWith(`http://127.0.0.1:${port}/?__agy_app=1`));
    if (!map.has(rawId)) {
      map.set(rawId, {
        id: rawId,
        plugin: pluginKey,
        sidecarFolder,
        sidecarId,
        sidecarUrl: `sidecar://${sidecarId}/`,
        port,
        token,
        usesInnerApp: hasInnerApp,
        surfaces: [],
      });
    }
    const entry = map.get(rawId);
    const conv = sp.get('conversationId') || null;
    entry.surfaces.push({ surface: conv ? 'session' : 'main', conversationId: conv, url: u });
  }
  return Array.from(map.values());
}

function discoverConfiguredAuxPanes() {
  const panes = [];
  const seen = new Set();
  const cfgRoot = join(homedir(), '.gemini', 'config');
  const builtinRoot = join(homedir(), '.gemini', 'antigravity', 'builtin');

  const scanPluginDir = (pluginsBase) => {
    if (!existsSync(pluginsBase)) return;
    let plugNames = [];
    try { plugNames = readdirSync(pluginsBase); } catch { return; }
    for (const pName of plugNames) {
      const scDir = join(pluginsBase, pName, 'sidecars');
      if (!existsSync(scDir)) continue;
      let scFolders = [];
      try { scFolders = readdirSync(scDir); } catch { continue; }
      for (const scFolder of scFolders) {
        const mfPath = join(scDir, scFolder, 'sidecar.json');
        if (!existsSync(mfPath)) continue;
        try {
          const mf = JSON.parse(readFileSync(mfPath, 'utf8'));
          if (!mf?.has_web_ui) continue;
          const views = Array.isArray(mf?.ui_config?.views) ? mf.ui_config.views : [];
          const aux = views.find((v) => v?.entrypoint === 'SIDECAR_UI_ENTRYPOINT_AUX_PANE');
          if (!aux) continue;
          const sidecarId = `${pName}/${scFolder}`;
          if (seen.has(sidecarId)) continue;
          seen.add(sidecarId);
          const rawPath = String(aux.path || '/');
          const normPath = rawPath.startsWith('/') ? rawPath : `/${rawPath}`;
          panes.push({
            id: `${pName}--${scFolder}`,
            plugin: pName,
            sidecarFolder: scFolder,
            sidecarId,
            displayName: String(aux.title || mf.display_name || mf?.ui_config?.display_name || scFolder),
            description: String(mf.description || ''),
            viewPath: normPath,
            sidecarUrl: `sidecar://${sidecarId}${normPath}`,
          });
        } catch { /* ignore invalid sidecar.json */ }
      }
    }
  };

  scanPluginDir(join(cfgRoot, 'plugins'));
  scanPluginDir(join(builtinRoot, 'plugins'));
  const standaloneDir = join(cfgRoot, 'sidecars');
  if (existsSync(standaloneDir)) {
    try {
      for (const scFolder of readdirSync(standaloneDir)) {
        const mfPath = join(standaloneDir, scFolder, 'sidecar.json');
        if (!existsSync(mfPath) || seen.has(scFolder)) continue;
        try {
          const mf = JSON.parse(readFileSync(mfPath, 'utf8'));
          if (!mf?.has_web_ui) continue;
          const views = Array.isArray(mf?.ui_config?.views) ? mf.ui_config.views : [];
          const aux = views.find((v) => v?.entrypoint === 'SIDECAR_UI_ENTRYPOINT_AUX_PANE');
          if (!aux) continue;
          seen.add(scFolder);
          const rawPath = String(aux.path || '/');
          const normPath = rawPath.startsWith('/') ? rawPath : `/${rawPath}`;
          panes.push({
            id: scFolder,
            plugin: scFolder,
            sidecarFolder: scFolder,
            sidecarId: scFolder,
            displayName: String(aux.title || mf.display_name || mf?.ui_config?.display_name || scFolder),
            description: String(mf.description || ''),
            viewPath: normPath,
            sidecarUrl: `sidecar://${scFolder}${normPath}`,
          });
        } catch { /* ignore */ }
      }
    } catch { /* ignore */ }
  }
  return panes;
}

function parseDesktopWindowContext(main) {
  const url = String(main?.url || '');
  const convMatch = /\/c\/([0-9a-f-]{8,64})/i.exec(url);
  let activeTabParam = null;
  try {
    const parsed = new URL(url);
    activeTabParam = parsed.searchParams.get('tab');
  } catch { /* ignore */ }
  return {
    title: main?.title || '',
    url,
    activeDesktopConversationId: convMatch ? convMatch[1] : null,
    activeTabParam,
  };
}

function buildSidebarTabsReport(listed, requestedConvId = null) {
  const plugins = discoverLivePlugins(listed.targets);
  const configured = discoverConfiguredAuxPanes();
  const main = pickHostMainWindow(listed.targets);
  const winCtx = parseDesktopWindowContext(main);
  const targetConvId = String(requestedConvId || winCtx.activeDesktopConversationId || '').trim() || null;

  const paneById = new Map(configured.map((c) => [c.id.toLowerCase(), c]));
  const mountedInSession = [];
  const mountedMainOnly = [];

  for (const p of plugins) {
    const meta = paneById.get(p.id.toLowerCase()) || null;
    const inSession = targetConvId
      ? p.surfaces.some((s) => s.surface === 'session' && s.conversationId === targetConvId)
      : false;
    const hasMain = p.surfaces.some((s) => s.surface === 'main');
    const item = {
      id: p.id,
      plugin: p.plugin,
      sidecarFolder: p.sidecarFolder,
      sidecarId: p.sidecarId,
      displayName: meta?.displayName || p.sidecarFolder,
      sidecarUrl: meta?.sidecarUrl || p.sidecarUrl,
      port: p.port,
      mountedInSession: inSession,
      runningMain: hasMain,
      mountedConversationIds: Array.from(new Set(p.surfaces.filter((s) => s.conversationId).map((s) => s.conversationId))),
    };
    if (inSession) mountedInSession.push(item);
    else if (hasMain) mountedMainOnly.push(item);
  }

  const liveById = new Map(plugins.map((p) => [p.id.toLowerCase(), p]));
  const configuredAuxPanes = configured.map((c) => {
    const live = liveById.get(c.id.toLowerCase()) || null;
    const inSession = Boolean(
      live && targetConvId && live.surfaces.some((s) => s.surface === 'session' && s.conversationId === targetConvId)
    );
    const runningMain = Boolean(live && live.surfaces.some((s) => s.surface === 'main'));
    return {
      ...c,
      port: live?.port ?? null,
      mountedInSession: inSession,
      runningMain,
      pillMarkdown: `[${c.displayName}](${c.sidecarUrl})`,
    };
  });

  return {
    ok: true,
    zeroHijack: true,
    readOnly: true,
    cdpPort: listed.cdpPort,
    cdpUrl: listed.cdpBase,
    cdpSource: listed.cdpSource,
    conversationId: targetConvId,
    activeDesktopConversationId: winCtx.activeDesktopConversationId,
    activeTabParam: winCtx.activeTabParam,
    operatorActiveView: main ? { title: winCtx.title, url: winCtx.url } : null,
    mountedInSessionCount: mountedInSession.length,
    mountedInSession,
    mountedMainOnlyCount: mountedMainOnly.length,
    mountedMainOnly,
    configuredAuxPanes,
  };
}

function matchSidebarTarget(queryRaw, livePlugins, configuredPanes) {
  const q = String(queryRaw || '')
    .trim()
    .toLowerCase()
    .replace(/^sidecar:\/\//, '')
    .replace(/\/+$/, '');
  if (!q) return null;
  const all = [];
  const liveMap = new Map(livePlugins.map((p) => [p.id.toLowerCase(), p]));
  const seen = new Set();
  for (const c of configuredPanes) {
    const live = liveMap.get(c.id.toLowerCase()) || null;
    seen.add(c.id.toLowerCase());
    all.push({
      id: c.id,
      plugin: c.plugin,
      sidecarFolder: c.sidecarFolder,
      sidecarId: c.sidecarId,
      displayName: c.displayName,
      sidecarUrl: c.sidecarUrl,
      port: live?.port ?? null,
      live,
    });
  }
  for (const p of livePlugins) {
    if (seen.has(p.id.toLowerCase())) continue;
    all.push({
      id: p.id,
      plugin: p.plugin,
      sidecarFolder: p.sidecarFolder,
      sidecarId: p.sidecarId,
      displayName: p.sidecarFolder,
      sidecarUrl: p.sidecarUrl,
      port: p.port,
      live: p,
    });
  }
  const exactKeys = (x) => [
    x.id.toLowerCase(),
    x.sidecarId.toLowerCase(),
    x.sidecarFolder.toLowerCase(),
    x.displayName.toLowerCase(),
    x.plugin.toLowerCase(),
  ];
  return (
    all.find((x) => exactKeys(x).includes(q)) ||
    all.find((x) => exactKeys(x).some((k) => k.includes(q))) ||
    null
  );
}

function pickHostMainWindow(targets) {
  return (
    targets.find((t) => {
      const u = String(t.url || '');
      return t.type === 'page' && /127\.0\.0\.1:\d+\/c\//i.test(u);
    }) ||
    targets.find((t) => {
      const u = String(t.url || '');
      return t.type === 'page' && !u.startsWith('devtools://') && !u.startsWith('plugin://') && !u.startsWith('data:');
    }) ||
    null
  );
}

async function withOneShotCdp(wsUrl, fn) {
  const ws = new WebSocket(wsUrl);
  await new Promise((res, rej) => {
    const timer = setTimeout(() => rej(new Error('CDP_WS_TIMEOUT')), 5000);
    ws.onopen = () => { clearTimeout(timer); res(); };
    ws.onerror = (e) => { clearTimeout(timer); rej(new Error(String(e?.message || 'CDP_WS_ERROR'))); };
  });
  let seq = 0;
  const pending = new Map();
  ws.onmessage = (ev) => {
    try {
      const m = JSON.parse(ev.data);
      if (m.id && pending.has(m.id)) {
        const { resolve, timer } = pending.get(m.id);
        clearTimeout(timer);
        pending.delete(m.id);
        resolve(m);
      }
    } catch { /* ignore */ }
  };
  const send = (method, params = {}, timeoutMs = 15000) =>
    new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => { pending.delete(id); reject(new Error(`CDP_TIMEOUT:${method}`)); }, timeoutMs);
      pending.set(id, { resolve, timer });
      ws.send(JSON.stringify({ id, method, params }));
    });
  try {
    return await fn(send);
  } finally {
    try { ws.close(); } catch { /* ignore */ }
  }
}

// ── Private Offscreen Shadow Browser (100% isolated from operator view) ───
const shadow = {
  proc: null,
  port: null,
  ws: null,
  seq: 0,
  pending: new Map(),
  consoleLogs: [],
  currentPlugin: null,
  currentUrl: null,
  width: 1440,
  height: 900,
};

function closeShadow() {
  try { shadow.ws?.close(); } catch { /* ignore */ }
  try { shadow.proc?.kill('SIGKILL'); } catch { /* ignore */ }
  shadow.proc = null;
  shadow.port = null;
  shadow.ws = null;
  shadow.pending.clear();
  shadow.consoleLogs = [];
  shadow.currentPlugin = null;
  shadow.currentUrl = null;
}

process.on('exit', closeShadow);
process.on('SIGINT', () => { closeShadow(); process.exit(0); });
process.on('SIGTERM', () => { closeShadow(); process.exit(0); });

async function ensureShadow(width = 1440, height = 900) {
  if (shadow.ws && shadow.ws.readyState === WebSocket.OPEN && shadow.proc && shadow.proc.exitCode === null) {
    if (shadow.width !== width || shadow.height !== height) {
      shadow.width = width;
      shadow.height = height;
      await shadowSend('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
    }
    return { ok: true };
  }
  closeShadow();
  const chrome = CHROME_CANDIDATES.find((p) => existsSync(p));
  if (!chrome) return { ok: false, error: 'SHADOW_CHROME_NOT_FOUND', detail: 'No headless Chrome/Chromium binary found' };

  const port = 20100 + Math.floor(Math.random() * 700);
  const proc = spawn(
    chrome,
    [
      '--headless=new',
      '--no-sandbox',
      '--disable-gpu',
      '--ignore-certificate-errors',
      `--window-size=${width},${height}`,
      `--remote-debugging-port=${port}`,
      'about:blank',
    ],
    { stdio: 'ignore' }
  );
  shadow.proc = proc;
  shadow.port = port;
  shadow.width = width;
  shadow.height = height;

  let wsUrl = null;
  for (let i = 0; i < 45; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
      if (page) { wsUrl = page.webSocketDebuggerUrl; break; }
    } catch { /* booting */ }
    await new Promise((r) => setTimeout(r, 120));
  }
  if (!wsUrl) {
    closeShadow();
    return { ok: false, error: 'SHADOW_BOOT_FAILED', detail: 'Headless shadow Chromium did not open CDP port' };
  }

  const ws = new WebSocket(wsUrl);
  await new Promise((res, rej) => {
    const timer = setTimeout(() => rej(new Error('SHADOW_WS_TIMEOUT')), 5000);
    ws.onopen = () => { clearTimeout(timer); res(); };
    ws.onerror = (e) => { clearTimeout(timer); rej(new Error(String(e?.message || 'SHADOW_WS_ERROR'))); };
  });
  shadow.ws = ws;
  ws.onmessage = (ev) => {
    try {
      const m = JSON.parse(ev.data);
      if (m.id && shadow.pending.has(m.id)) {
        const { resolve, timer } = shadow.pending.get(m.id);
        clearTimeout(timer);
        shadow.pending.delete(m.id);
        resolve(m);
      } else if (m.method === 'Runtime.consoleAPICalled') {
        const txt = (m.params?.args || []).map((a) => a.value ?? a.description ?? '').join(' ');
        shadow.consoleLogs.push({ level: m.params?.type || 'log', text: txt.slice(0, 400), ts: Date.now() });
        if (shadow.consoleLogs.length > 80) shadow.consoleLogs.shift();
      } else if (m.method === 'Runtime.exceptionThrown') {
        const ex = m.params?.exceptionDetails?.text || 'exception';
        shadow.consoleLogs.push({ level: 'exception', text: String(ex).slice(0, 400), ts: Date.now() });
      }
    } catch { /* ignore */ }
  };
  ws.onclose = () => { shadow.ws = null; };

  await shadowSend('Page.enable');
  await shadowSend('Runtime.enable');
  await shadowSend('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  return { ok: true };
}

function shadowSend(method, params = {}, timeoutMs = 15000) {
  return new Promise((resolve, reject) => {
    if (!shadow.ws || shadow.ws.readyState !== WebSocket.OPEN) {
      return reject(new Error('SHADOW_NOT_OPEN'));
    }
    const id = ++shadow.seq;
    const timer = setTimeout(() => {
      shadow.pending.delete(id);
      reject(new Error(`SHADOW_TIMEOUT:${method}`));
    }, timeoutMs);
    shadow.pending.set(id, { resolve, timer });
    shadow.ws.send(JSON.stringify({ id, method, params }));
  });
}

async function openInShadow(url, { width = 1440, height = 900, waitMs = 2200, pluginLabel = null } = {}) {
  const ready = await ensureShadow(width, height);
  if (!ready.ok) return ready;
  shadow.consoleLogs = [];
  await shadowSend('Page.navigate', { url });
  await new Promise((r) => setTimeout(r, waitMs));
  // Inject Antigravity dark theme variables so sidecar_sdk UIs match Desktop pixel-for-pixel
  await shadowSend('Runtime.evaluate', {
    expression: `window.postMessage({ type: 'theme-change', payload: { cssVariables: ${JSON.stringify(DARK_THEME_VARS)} } }, '*')`,
  });
  await new Promise((r) => setTimeout(r, 250));
  const titleRes = await shadowSend('Runtime.evaluate', { expression: 'document.title', returnByValue: true });
  shadow.currentUrl = url;
  shadow.currentPlugin = pluginLabel;
  return {
    ok: true,
    zeroHijack: true,
    mode: 'private-shadow-viewport',
    plugin: pluginLabel,
    url,
    title: titleRes?.result?.result?.value || '',
    viewport: { width, height },
    consoleErrors: shadow.consoleLogs.filter((l) => l.level === 'error' || l.level === 'exception').length,
  };
}

// ── Tool Definition ────────────────────────────────────────────────────────
const TOOL = {
  name: 'antigravity_ui',
  description:
    'ZERO-HIJACK Antigravity Computer Use (`antigravity-computer-use`, v2.1 — distinct from external `agent-computer`). ' +
    'Auto-discovers live Antigravity Desktop CDP (ANTIGRAVITY_CDP_PORT -> :9229 -> ~/.config/Antigravity/DevToolsActivePort). ' +
    'Inspects session-scoped Aux Sidebar tabs (`sidebar_tabs`), cleanly opens/focuses a plugin tab in THIS conversation\'s own Aux Sidebar without stealing chat focus or hijacking other conversations (`open_sidebar_tab`), ' +
    'and lets any agent open, click, type, scroll, inspect console/DOM, and screenshot ANY live Antigravity plugin ' +
    '(example-project Dashboard, canvas_app1/canvas_app2/canvas_app3, Semantica Studio, Context Window, Jarvis Cortex, Ars Umbris Studio, TencentDB Studio, Container Terminal, etc.) ' +
    'inside a PRIVATE offscreen shadow viewport. Direct foreground mutations are mechanically REFUSED (AGY_UI_FOREGROUND_HIJACK_REFUSED).',
  inputSchema: {
    type: 'object',
    properties: {
      action: {
        type: 'string',
        enum: [
          'status',
          'plugins',
          'targets',
          'sidebar_tabs',
          'open_sidebar_tab',
          'open_plugin',
          'open_url',
          'screenshot',
          'click_text',
          'click',
          'type',
          'key',
          'scroll',
          'eval',
          'console',
          'close',
          'peek_operator_window',
        ],
        description:
          'Action to run. status/plugins/targets/sidebar_tabs/peek_operator_window are strictly read-only passive observations. ' +
          'open_sidebar_tab opens/focuses a plugin tab strictly inside the active conversationId Aux Sidebar while preserving chat input focus. ' +
          'All interactive DOM actions run in your private zero-hijack shadow viewport (open_plugin first).',
      },
      plugin: {
        type: 'string',
        description: 'open_plugin / open_sidebar_tab: plugin name, sidecarId, or displayName (e.g. "canvas_app2", "canvas-app/canvas_app2", "example-dashboard", "semantica-studio", "container-terminal").',
      },
      sidecarUrl: {
        type: 'string',
        description: 'open_sidebar_tab: optional sidecar:// URL (e.g. "sidecar://canvas-app/canvas_app2/").',
      },
      conversationId: {
        type: 'string',
        description: 'sidebar_tabs / open_sidebar_tab / open_plugin: conversationId to scope session-aware Aux Sidebar inspection & plugins.',
      },
      url: { type: 'string', description: 'open_url: local http(s)://127.0.0.1 URL to open in private shadow viewport' },
      width: { type: 'number', description: 'Viewport width in px (default 1440; use 520 for narrow aux-pane testing)' },
      height: { type: 'number', description: 'Viewport height in px (default 900)' },
      waitMs: { type: 'number', description: 'open_plugin/open_url/open_sidebar_tab: settle delay in ms (default 2200)' },
      text: { type: 'string', description: 'click_text: visible text to click; type: text to insert in shadow viewport' },
      selector: { type: 'string', description: 'click/scroll: CSS selector in shadow viewport' },
      x: { type: 'number', description: 'click: X px in shadow viewport' },
      y: { type: 'number', description: 'click: Y px in shadow viewport' },
      deltaY: { type: 'number', description: 'scroll: vertical scroll delta in px (default 400)' },
      key: { type: 'string', description: 'key: key name (e.g. Enter, Escape, Tab)' },
      modifiers: { type: 'number', description: 'key: CDP modifier bitmask (1=Alt, 2=Ctrl, 4=Meta, 8=Shift)' },
      expression: { type: 'string', description: 'eval: JS expression to evaluate in shadow viewport' },
      out: { type: 'string', description: 'screenshot/peek_operator_window: output PNG path' },
      surface: {
        type: 'string',
        enum: ['shadow', 'operator_window'],
        description: 'Internal guard: defaults to "shadow". Passing "operator_window" for any mutating action is mechanically REFUSED (AGY_UI_FOREGROUND_HIJACK_REFUSED).',
      },
    },
    required: ['action'],
    additionalProperties: false,
  },
};

const MUTATING_ACTIONS = new Set(['click', 'click_text', 'type', 'key', 'scroll']);

async function callTool(args) {
  if (!args || typeof args !== 'object' || typeof args.action !== 'string') {
    return { ok: false, error: 'BAD_ARGS', detail: 'action is required' };
  }

  // HARD ZERO-HIJACK FIREWALL: refuse any attempt to mutate the operator's foreground Electron window
  if (args.surface === 'operator_window' && MUTATING_ACTIONS.has(args.action)) {
    return {
      ok: false,
      error: 'AGY_UI_FOREGROUND_HIJACK_REFUSED',
      zeroHijack: true,
      detail:
        'Direct clicking/typing/scrolling on the operator\'s live foreground Antigravity window is FORBIDDEN because it steals focus and hijacks their active view. ' +
        'Call `open_plugin(plugin="...")` first to open the live plugin in your private offscreen shadow viewport, then click/type/screenshot there with zero disruption.',
    };
  }

  if (args.action === 'status' || args.action === 'targets' || args.action === 'plugins') {
    const listed = await listHostTargets();
    if (!listed.ok) return listed;
    const plugins = discoverLivePlugins(listed.targets);
    const main = pickHostMainWindow(listed.targets);
    const winCtx = parseDesktopWindowContext(main);
    if (args.action === 'plugins') {
      return {
        ok: true,
        zeroHijack: true,
        skill: 'antigravity-computer-use',
        cdpPort: listed.cdpPort,
        cdpUrl: listed.cdpBase,
        cdpSource: listed.cdpSource,
        count: plugins.length,
        plugins: plugins.map((p) => ({
          id: p.id,
          plugin: p.plugin,
          sidecarFolder: p.sidecarFolder,
          sidecarId: p.sidecarId,
          sidecarUrl: p.sidecarUrl,
          port: p.port,
          usesInnerApp: p.usesInnerApp,
          surfaces: p.surfaces.map((s) => ({ surface: s.surface, conversationId: s.conversationId })),
        })),
        shadowOpen: Boolean(shadow.ws && shadow.ws.readyState === WebSocket.OPEN),
        shadowPlugin: shadow.currentPlugin,
      };
    }
    return {
      ok: true,
      zeroHijack: true,
      skill: 'antigravity-computer-use',
      cdpPort: listed.cdpPort,
      cdpUrl: listed.cdpBase,
      cdpSource: listed.cdpSource,
      activeDesktopConversationId: winCtx.activeDesktopConversationId,
      activeTabParam: winCtx.activeTabParam,
      operatorActiveView: main ? { title: main.title, url: main.url } : null,
      livePlugins: plugins.map((p) => ({ plugin: p.plugin, id: p.id, sidecarId: p.sidecarId, port: p.port })),
      shadowViewport: {
        open: Boolean(shadow.ws && shadow.ws.readyState === WebSocket.OPEN),
        plugin: shadow.currentPlugin,
        url: shadow.currentUrl,
        viewport: { width: shadow.width, height: shadow.height },
      },
      targetCount: listed.targets.length,
    };
  }

  if (args.action === 'sidebar_tabs') {
    const listed = await listHostTargets();
    if (!listed.ok) return listed;
    return buildSidebarTabsReport(listed, args.conversationId || null);
  }

  if (args.action === 'open_sidebar_tab') {
    const query = args.sidecarUrl || args.plugin;
    if (!query) {
      return { ok: false, error: 'BAD_ARGS', detail: 'plugin or sidecarUrl is required (e.g. "canvas_app2" or "sidecar://canvas-app/canvas_app2/")' };
    }
    const listed = await listHostTargets();
    if (!listed.ok) return listed;
    const livePlugins = discoverLivePlugins(listed.targets);
    const configuredPanes = discoverConfiguredAuxPanes();
    const target = matchSidebarTarget(query, livePlugins, configuredPanes);
    if (!target) {
      return {
        ok: false,
        error: 'SIDEBAR_PLUGIN_NOT_FOUND',
        requested: query,
        available: configuredPanes.map((c) => ({ sidecarId: c.sidecarId, displayName: c.displayName, sidecarUrl: c.sidecarUrl })),
      };
    }
    const main = pickHostMainWindow(listed.targets);
    const winCtx = parseDesktopWindowContext(main);
    const requestedConvId = String(args.conversationId || winCtx.activeDesktopConversationId || '').trim() || null;
    const pillMarkdown = `[${target.displayName}](${target.sidecarUrl})`;

    // HARD CROSS-CONVERSATION ISOLATION: NEVER switch conversations or hijack another session!
    if (requestedConvId && winCtx.activeDesktopConversationId && requestedConvId !== winCtx.activeDesktopConversationId) {
      const preReport = buildSidebarTabsReport(listed, requestedConvId);
      const alreadyMounted = preReport.mountedInSession.some((x) => x.id.toLowerCase() === target.id.toLowerCase());
      return {
        ok: false,
        error: 'CROSS_CONVERSATION_HIJACK_REFUSED',
        zeroHijack: true,
        requestedConversationId: requestedConvId,
        activeDesktopConversationId: winCtx.activeDesktopConversationId,
        sidecarId: target.sidecarId,
        sidecarUrl: target.sidecarUrl,
        displayName: target.displayName,
        mountedInSession: alreadyMounted,
        pillMarkdown,
        detail:
          `Desktop is currently viewing conversation '${winCtx.activeDesktopConversationId.slice(0, 8)}', not '${requestedConvId.slice(0, 8)}'. ` +
          'Refusing to hijack the operator\'s active conversation. Emit the pillMarkdown link in chat or inspect via open_plugin in your private shadow viewport.',
      };
    }
    if (!main || !main.webSocketDebuggerUrl) {
      return { ok: false, error: 'OPERATOR_WINDOW_NOT_FOUND', pillMarkdown };
    }

    const preReport = buildSidebarTabsReport(listed, requestedConvId);
    const mountedBefore = preReport.mountedInSession.some((x) => x.id.toLowerCase() === target.id.toLowerCase());

    // Focus-preserving session-scoped Aux Sidebar tab activation inside THIS active conversation ONLY.
    const clickResult = await withOneShotCdp(main.webSocketDebuggerUrl, async (send) => {
      const expr = `(function(){
        const prevEl = document.activeElement;
        const prevSel = (prevEl && typeof prevEl.selectionStart === 'number')
          ? { start: prevEl.selectionStart, end: prevEl.selectionEnd } : null;
        const restoreFocus = () => {
          try {
            if (prevEl && prevEl !== document.body && typeof prevEl.focus === 'function') {
              prevEl.focus({ preventScroll: true });
              if (prevSel && typeof prevEl.setSelectionRange === 'function') {
                prevEl.setSelectionRange(prevSel.start, prevSel.end);
              }
            }
          } catch (_) {}
        };
        const wants = ${JSON.stringify([
          target.displayName.toLowerCase(),
          target.sidecarFolder.toLowerCase(),
          target.sidecarId.toLowerCase(),
          target.sidecarUrl.toLowerCase(),
        ])};
        // 1. Prefer existing Aux Sidebar tab button or explicit sidecar:// pill in this conversation
        const tabEls = Array.from(document.querySelectorAll('[role="tab"], [data-sidecar-id], a[href^="sidecar://"], button'));
        let best = null;
        let matchKind = null;
        for (const el of tabEls) {
          const r = el.getBoundingClientRect();
          if (r.width < 4 || r.height < 4) continue;
          const href = String(el.getAttribute('href') || '').toLowerCase();
          const scAttr = String(el.getAttribute('data-sidecar-id') || '').toLowerCase();
          const label = String(el.getAttribute('aria-label') || el.getAttribute('title') || el.textContent || '').trim().toLowerCase();
          if (href && (href === wants[3] || href.startsWith(wants[3].replace(/\\/$/, '')))) {
            best = el; matchKind = 'sidecar_pill'; break;
          }
          if (scAttr && (scAttr === wants[2] || scAttr === wants[1])) {
            best = el; matchKind = 'sidecar_attr'; break;
          }
          if (el.getAttribute('role') === 'tab' && (label === wants[0] || label === wants[1])) {
            best = el; matchKind = 'aux_tab'; break;
          }
          if (!best && el.tagName === 'BUTTON' && (label === wants[0] || label === wants[1])) {
            best = el; matchKind = 'sidebar_button';
          }
        }
        if (!best) {
          restoreFocus();
          return { clicked: false, matchKind: null, focusPreserved: true };
        }
        best.click();
        restoreFocus();
        requestAnimationFrame(() => restoreFocus());
        setTimeout(() => restoreFocus(), 60);
        return {
          clicked: true,
          matchKind,
          label: String(best.getAttribute('aria-label') || best.getAttribute('title') || best.textContent || '').trim().slice(0, 80),
          focusPreserved: true,
        };
      })()`;
      const res = await send('Runtime.evaluate', { expression: expr, returnByValue: true });
      return res?.result?.result?.value || { clicked: false, matchKind: null, focusPreserved: true };
    });

    // Re-poll /json/list up to waitMs (default 1400ms) to verify real session mount (ZERO theater!)
    const pollBudget = Math.min(3500, Math.max(400, Number(args.waitMs) || 1400));
    let mountedNow = mountedBefore;
    const deadline = Date.now() + pollBudget;
    while (Date.now() < deadline) {
      const fresh = await listHostTargets();
      if (fresh.ok) {
        const rep = buildSidebarTabsReport(fresh, requestedConvId);
        mountedNow = rep.mountedInSession.some((x) => x.id.toLowerCase() === target.id.toLowerCase());
        if (mountedNow) break;
      }
      await new Promise((r) => setTimeout(r, 200));
    }

    return {
      ok: Boolean(mountedNow || clickResult?.clicked),
      zeroHijack: true,
      focusPreserved: Boolean(clickResult?.focusPreserved ?? true),
      cdpPort: listed.cdpPort,
      cdpSource: listed.cdpSource,
      conversationId: requestedConvId,
      sidecarId: target.sidecarId,
      sidecarUrl: target.sidecarUrl,
      displayName: target.displayName,
      port: target.port,
      mountedBefore,
      mountedInSession: mountedNow,
      clickedTab: Boolean(clickResult?.clicked),
      clickMatchKind: clickResult?.matchKind || null,
      pillMarkdown,
      note: mountedNow
        ? `Verified mounted in conversation ${requestedConvId?.slice(0, 8)} Aux Sidebar.`
        : `Not mounted in conversation ${requestedConvId?.slice(0, 8)} yet; emit pill ${pillMarkdown} in chat so the user can toggle the Aux Pane.`,
    };
  }

  if (args.action === 'peek_operator_window') {
    const listed = await listHostTargets();
    if (!listed.ok) return listed;
    const main = pickHostMainWindow(listed.targets);
    if (!main || !main.webSocketDebuggerUrl) {
      return { ok: false, error: 'OPERATOR_WINDOW_NOT_FOUND' };
    }
    return withOneShotCdp(main.webSocketDebuggerUrl, async (send) => {
      const res = await send('Page.captureScreenshot', { format: 'png' });
      if (!res?.result?.data) return { ok: false, error: 'SCREENSHOT_FAILED' };
      mkdirSync(OUT_DIR, { recursive: true });
      const outPath = args.out || join(OUT_DIR, 'operator-peek.png');
      const buf = Buffer.from(res.result.data, 'base64');
      writeFileSync(outPath, buf);
      return {
        ok: true,
        zeroHijack: true,
        readOnly: true,
        operatorActiveView: { title: main.title, url: main.url },
        savedPath: outPath,
        bytes: buf.length,
      };
    });
  }

  if (args.action === 'open_plugin') {
    if (!args.plugin) return { ok: false, error: 'BAD_ARGS', detail: 'plugin name is required (call action="plugins" to list)' };
    const listed = await listHostTargets();
    if (!listed.ok) return listed;
    const plugins = discoverLivePlugins(listed.targets);
    const q = String(args.plugin).toLowerCase().trim();
    const match =
      plugins.find((p) => p.plugin.toLowerCase() === q || p.id.toLowerCase() === q) ||
      plugins.find((p) => p.plugin.toLowerCase().includes(q) || p.id.toLowerCase().includes(q));
    if (!match) {
      return {
        ok: false,
        error: 'PLUGIN_NOT_FOUND',
        requested: args.plugin,
        available: plugins.map((p) => p.plugin),
      };
    }
    const qs = new URLSearchParams();
    if (match.usesInnerApp) {
      qs.set('__agy_app', '1');
      if (args.conversationId) {
        qs.set('__agy_surface', 'session');
        qs.set('__agy_conv', args.conversationId);
      }
    } else {
      if (match.token) qs.set('token', match.token);
      if (args.conversationId) qs.set('conversationId', args.conversationId);
    }
    const targetUrl = `http://127.0.0.1:${match.port}/?${qs.toString()}`;
    return openInShadow(targetUrl, {
      width: args.width || 1440,
      height: args.height || 900,
      waitMs: args.waitMs || 2400,
      pluginLabel: match.plugin,
    });
  }

  if (args.action === 'open_url') {
    if (!args.url) return { ok: false, error: 'BAD_ARGS', detail: 'url is required' };
    if (!/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?(\/|$)/i.test(args.url)) {
      return { ok: false, error: 'LOCALHOST_ONLY', detail: 'open_url only allows loopback http(s)://127.0.0.1 or localhost URLs' };
    }
    return openInShadow(args.url, {
      width: args.width || 1440,
      height: args.height || 900,
      waitMs: args.waitMs || 2200,
      pluginLabel: 'custom-url',
    });
  }

  if (args.action === 'close') {
    closeShadow();
    return { ok: true, zeroHijack: true, closed: true };
  }

  // All remaining actions operate strictly inside the agent's private shadow viewport
  if (!shadow.ws || shadow.ws.readyState !== WebSocket.OPEN) {
    return {
      ok: false,
      error: 'SHADOW_VIEWPORT_NOT_OPEN',
      zeroHijack: true,
      detail: 'No private shadow viewport is open yet. Call `open_plugin(plugin="...")` or `open_url(url="...")` first.',
    };
  }

  if (args.action === 'console') {
    return { ok: true, zeroHijack: true, plugin: shadow.currentPlugin, logs: shadow.consoleLogs };
  }

  if (args.action === 'screenshot') {
    const res = await shadowSend('Page.captureScreenshot', { format: 'png' });
    if (!res?.result?.data) return { ok: false, error: 'SCREENSHOT_FAILED' };
    mkdirSync(OUT_DIR, { recursive: true });
    const outPath = args.out || join(OUT_DIR, `shadow-${shadow.currentPlugin || 'view'}.png`);
    const buf = Buffer.from(res.result.data, 'base64');
    writeFileSync(outPath, buf);
    return {
      ok: true,
      zeroHijack: true,
      mode: 'private-shadow-viewport',
      plugin: shadow.currentPlugin,
      url: shadow.currentUrl,
      viewport: { width: shadow.width, height: shadow.height },
      savedPath: outPath,
      bytes: buf.length,
    };
  }

  if (args.action === 'click_text') {
    if (!args.text) return { ok: false, error: 'BAD_ARGS', detail: 'text is required' };
    const expr = `(function(){
      const want = ${JSON.stringify(String(args.text).trim().toLowerCase())};
      const els = Array.from(document.querySelectorAll('button, a, [role="button"], [role="tab"], [role="treeitem"], [role="listitem"], div, span'));
      let best = null;
      for (const el of els) {
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) continue;
        const t = (el.textContent || '').trim().toLowerCase();
        if (t === want) { best = el; break; }
        if (!best && t.includes(want) && t.length < want.length + 24) best = el;
      }
      if (!best) return { ok: false, error: 'TEXT_NOT_FOUND', want };
      best.scrollIntoView({ block: 'center', inline: 'center' });
      best.click();
      const r = best.getBoundingClientRect();
      return { ok: true, zeroHijack: true, clicked: (best.textContent || '').trim().slice(0, 80), tag: best.tagName, rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) } };
    })()`;
    const res = await shadowSend('Runtime.evaluate', { expression: expr, returnByValue: true });
    return res?.result?.result?.value || { ok: false, error: 'EVAL_FAILED' };
  }

  if (args.action === 'click') {
    if (args.selector) {
      const expr = `(function(){
        const el = document.querySelector(${JSON.stringify(args.selector)});
        if (!el) return { ok: false, error: 'SELECTOR_NOT_FOUND' };
        el.click();
        return { ok: true, zeroHijack: true, clicked: el.tagName, text: (el.textContent || '').trim().slice(0, 80) };
      })()`;
      const res = await shadowSend('Runtime.evaluate', { expression: expr, returnByValue: true });
      return res?.result?.result?.value || { ok: false, error: 'EVAL_FAILED' };
    }
    if (typeof args.x === 'number' && typeof args.y === 'number') {
      await shadowSend('Input.dispatchMouseEvent', { type: 'mousePressed', x: args.x, y: args.y, button: 'left', clickCount: 1 });
      await shadowSend('Input.dispatchMouseEvent', { type: 'mouseReleased', x: args.x, y: args.y, button: 'left', clickCount: 1 });
      return { ok: true, zeroHijack: true, clickedAt: { x: args.x, y: args.y } };
    }
    return { ok: false, error: 'BAD_ARGS', detail: 'Provide selector or x and y' };
  }

  if (args.action === 'type') {
    if (typeof args.text !== 'string') return { ok: false, error: 'BAD_ARGS', detail: 'text is required' };
    await shadowSend('Input.insertText', { text: args.text });
    return { ok: true, zeroHijack: true, typed: args.text.length };
  }

  if (args.action === 'key') {
    if (!args.key) return { ok: false, error: 'BAD_ARGS', detail: 'key is required' };
    const mods = typeof args.modifiers === 'number' ? args.modifiers : 0;
    await shadowSend('Input.dispatchKeyEvent', { type: 'keyDown', key: args.key, modifiers: mods });
    await shadowSend('Input.dispatchKeyEvent', { type: 'keyUp', key: args.key, modifiers: mods });
    return { ok: true, zeroHijack: true, key: args.key, modifiers: mods };
  }

  if (args.action === 'scroll') {
    const dy = typeof args.deltaY === 'number' ? args.deltaY : 400;
    const expr = args.selector
      ? `(function(){ const el=document.querySelector(${JSON.stringify(args.selector)}); if(!el) return {ok:false,error:'SELECTOR_NOT_FOUND'}; el.scrollTop += ${dy}; return {ok:true,zeroHijack:true,scrollTop:el.scrollTop}; })()`
      : `(function(){ window.scrollBy(0, ${dy}); return {ok:true,zeroHijack:true,scrollY:window.scrollY}; })()`;
    const res = await shadowSend('Runtime.evaluate', { expression: expr, returnByValue: true });
    return res?.result?.result?.value || { ok: false, error: 'SCROLL_FAILED' };
  }

  if (args.action === 'eval') {
    if (!args.expression) return { ok: false, error: 'BAD_ARGS', detail: 'expression is required' };
    const res = await shadowSend('Runtime.evaluate', { expression: args.expression, returnByValue: true, awaitPromise: true });
    if (res?.result?.exceptionDetails) {
      return { ok: false, error: 'EVAL_EXCEPTION', detail: res.result.exceptionDetails.text };
    }
    return { ok: true, zeroHijack: true, value: res?.result?.result?.value };
  }

  return { ok: false, error: 'UNKNOWN_ACTION', action: args.action };
}

const sendOut = (o) => process.stdout.write(JSON.stringify(o) + '\n');

async function handle(msg) {
  try {
    if (msg.method === 'initialize') {
      sendOut({
        jsonrpc: '2.0',
        id: msg.id,
        result: {
          protocolVersion: msg.params?.protocolVersion ?? '2024-11-05',
          capabilities: { tools: {} },
          serverInfo: { name: 'antigravity-ui', title: 'Antigravity Computer Use (antigravity-computer-use)', version: '2.1.0' },
        },
      });
    } else if (msg.method === 'tools/list') {
      sendOut({ jsonrpc: '2.0', id: msg.id, result: { tools: [TOOL] } });
    } else if (msg.method === 'tools/call') {
      const r = await callTool(msg.params?.arguments);
      sendOut({ jsonrpc: '2.0', id: msg.id, result: { content: [{ type: 'text', text: JSON.stringify(r, null, 2) }], isError: !r.ok } });
    } else if (msg.method === 'ping') {
      sendOut({ jsonrpc: '2.0', id: msg.id, result: {} });
    } else if (msg.id !== undefined && !String(msg.method ?? '').startsWith('notifications/')) {
      sendOut({ jsonrpc: '2.0', id: msg.id, error: { code: -32601, message: `unknown method ${msg.method}` } });
    }
  } catch (e) {
    if (msg?.id !== undefined) sendOut({ jsonrpc: '2.0', id: msg.id, error: { code: -32603, message: String(e?.message || e) } });
  }
}

let buf = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => {
  buf += chunk;
  let i;
  while ((i = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, i).trim();
    buf = buf.slice(i + 1);
    if (!line) continue;
    try { handle(JSON.parse(line)); } catch { sendOut({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'parse error' } }); }
  }
});

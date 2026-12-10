/**
 * Semantica Context Studio Sidecar — Brain 4 (Durable Context / Swap Cache)
 *
 * Verbatim upstream reverse-proxy over `semantica-explorer` (React 19 + Sigma.js
 * DecisionWorkspace, causal chains, precedents, timeline) with:
 *   - Strict multi-project isolation under Workspace/CONTEXT_GRAPHS/<project>/
 *   - Lazy per-project Explorer process pool + mtime reload + 30-minute idle reaper
 *   - Gateway auth token forwarding (fetch / XHR / WebSocket / Vite lazy chunks)
 *   - Pure-Node RFC 6455 `/__agy/ws` + VisibilityGuardedES (ZERO SSE connection leaks!)
 */
import { spawn } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { createServer, request as httpRequest } from 'node:http';
import { createServer as createNetServer, connect as netConnect } from 'node:net';
import { homedir } from 'node:os';
import { join } from 'node:path';

const BIND_HOST = '127.0.0.1';
const SIDECAR_PORT = Number(process.env.ANTIGRAVITY_SIDECAR_WEB_PORT || 0);
const UI_TOKEN = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';

function _resolveDataRoot() {
  if (process.env.AGY_DATA_ROOT) return process.env.AGY_DATA_ROOT;
  try {
    const cfgp = join(homedir(), '.antigravity-agi', 'config.json');
    if (existsSync(cfgp)) {
      const cfg = JSON.parse(readFileSync(cfgp, 'utf-8'));
      if (cfg?.data_root) return String(cfg.data_root);
    }
  } catch {}
  return join(homedir(), '.antigravity-agi', 'data');
}

const CONTEXT_GRAPHS_ROOT =
  process.env.AGY_CONTEXT_GRAPHS_ROOT ||
  join(_resolveDataRoot(), 'context-graphs');
const EXPLORER_BIN =
  process.env.SEMANTICA_EXPLORER_BIN ||
  join(homedir(), '.local', 'share', 'semantica', 'venv', 'bin', 'semantica-explorer');
const IDLE_REAP_MS = Number(process.env.EXPLORER_IDLE_REAP_SEC || 1800) * 1000;
const PRELOAD_PATH = join(homedir(), '.gemini', 'antigravity', 'lib', 'node_modules', 'sidecar_sdk', 'preload.js');
const PRELOAD_JS = existsSync(PRELOAD_PATH) ? readFileSync(PRELOAD_PATH, 'utf-8') : '';

const SLUG_RE = /^[a-z0-9][a-z0-9_-]{1,63}$/;
const CONTROL_TOKEN = randomBytes(24).toString('hex');

function isLoopbackReq(req) {
  const ip = String(req.socket?.remoteAddress || '');
  return ip === '127.0.0.1' || ip === '::1' || ip === '::ffff:127.0.0.1';
}

/** @type {Map<string, { project: string, port: number, proc: any, graphPath: string, mtimeMs: number, lastAccess: number, booting: Promise<any>|null }>} */
const pool = new Map();
/** @type {Set<import('node:net').Socket>} */
const agyWsClients = new Set();

function listProjects() {
  if (!existsSync(CONTEXT_GRAPHS_ROOT)) return [];
  const entries = [];
  for (const name of readdirSync(CONTEXT_GRAPHS_ROOT).sort()) {
    if (name.startsWith('.') || name.startsWith('_') || !SLUG_RE.test(name)) continue;
    const pdir = join(CONTEXT_GRAPHS_ROOT, name);
    try {
      if (!statSync(pdir).isDirectory()) continue;
    } catch {
      continue;
    }
    const graphPath = join(pdir, 'context_graph.json');
    const lifecyclePath = join(pdir, 'lifecycle_state.json');
    if (!existsSync(graphPath)) continue;
    let counts = { PROVISIONAL: 0, SEALED: 0, OVERRIDDEN: 0 };
    let decisionsTotal = 0;
    let nodes = 0;
    let edges = 0;
    try {
      const st = JSON.parse(readFileSync(lifecyclePath, 'utf-8'));
      const decs = st?.decisions || {};
      decisionsTotal = Object.keys(decs).length;
      for (const rec of Object.values(decs)) {
        const lc = String(rec?.lifecycle || 'SEALED');
        counts[lc] = (counts[lc] || 0) + 1;
      }
    } catch {
      // optional lifecycle file
    }
    try {
      const g = JSON.parse(readFileSync(graphPath, 'utf-8'));
      nodes = Array.isArray(g?.nodes) ? g.nodes.length : Object.keys(g?.nodes || {}).length;
      edges = Array.isArray(g?.edges) ? g.edges.length : Array.isArray(g?.links) ? g.links.length : 0;
    } catch {
      // ignore parse race
    }
    const pooled = pool.get(name);
    const isFailure = name.endsWith('-failures') && name.length > '-failures'.length;
    const parentProject = isFailure ? name.slice(0, -'-failures'.length) : null;
    const linkedFailureGraph = !isFailure && existsSync(join(CONTEXT_GRAPHS_ROOT, `${name}-failures`, 'context_graph.json'))
      ? `${name}-failures`
      : null;
    entries.push({
      project: name,
      graphRole: isFailure ? 'failure_postmortem' : 'authoritative',
      parentProject,
      linkedFailureGraph,
      graphPath,
      nodes,
      edges,
      decisionsTotal,
      counts,
      runningPort: pooled?.port || null,
      mtimeMs: statSync(graphPath).mtimeMs,
    });
  }
  return entries;
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const s = createNetServer();
    s.unref();
    s.on('error', reject);
    s.listen(0, BIND_HOST, () => {
      const addr = s.address();
      const port = typeof addr === 'object' && addr ? addr.port : 0;
      s.close(() => resolve(port));
    });
  });
}

function killProcGracefully(proc, delayMs = 0) {
  if (!proc) return;
  const doKill = () => {
    try {
      proc.kill('SIGTERM');
      setTimeout(() => {
        try {
          proc.kill('SIGKILL');
        } catch {}
      }, 1500).unref();
    } catch {}
  };
  if (delayMs > 0) setTimeout(doKill, delayMs).unref();
  else doKill();
}

function killSlot(project) {
  const slot = pool.get(project);
  if (!slot) return;
  pool.delete(project);
  killProcGracefully(slot.proc, 0);
}

async function waitHealthy(port, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`http://${BIND_HOST}:${port}/api/health`, {
        signal: AbortSignal.timeout(1000),
      });
      if (res.ok) return true;
    } catch {}
    await new Promise((r) => setTimeout(r, 150));
  }
  return false;
}

/** @type {Map<string, Promise<any>>} */
const reloadingMap = new Map();

async function ensureExplorer(project, forceReload = false) {
  if (!SLUG_RE.test(project)) return null;
  const graphPath = join(CONTEXT_GRAPHS_ROOT, project, 'context_graph.json');
  if (!existsSync(graphPath)) return null;
  const mtimeMs = statSync(graphPath).mtimeMs;

  const existing = pool.get(project);
  if (existing && existing.booting) {
    return existing.booting;
  }
  if (existing && !forceReload && existing.mtimeMs === mtimeMs && existing.proc && !existing.proc.killed) {
    existing.lastAccess = Date.now();
    try {
      const ok = await fetch(`http://${BIND_HOST}:${existing.port}/api/health`, {
        signal: AbortSignal.timeout(800),
      });
      if (ok.ok) return existing;
    } catch {}
  }

  // Coalesce concurrent blue-green reloads so in-flight requests never see a 502 mid-swap
  if (reloadingMap.has(project)) {
    return reloadingMap.get(project);
  }

  const slot = {
    project,
    port: 0,
    proc: null,
    graphPath,
    mtimeMs,
    lastAccess: Date.now(),
    booting: null,
  };

  // Only put slot into pool immediately if there is no live healthy existing slot
  if (!existing) pool.set(project, slot);

  const bootPromise = (async () => {
    const port = await getFreePort();
    slot.port = port;
    const child = spawn(
      EXPLORER_BIN,
      ['--graph', graphPath, '--host', BIND_HOST, '--port', String(port), '--no-browser'],
      {
        stdio: ['ignore', 'pipe', 'pipe'],
        env: {
          ...process.env,
          SEMANTICA_ALLOW_ANONYMOUS: 'true',
          ALLOWED_ORIGINS: '*',
          PYTHONUNBUFFERED: '1',
        },
      }
    );
    slot.proc = child;
    child.on('exit', () => {
      if (pool.get(project) === slot) pool.delete(project);
    });
    const healthy = await waitHealthy(port, 18000);
    slot.booting = null;
    if (!healthy) {
      killProcGracefully(child, 0);
      if (pool.get(project) === slot) pool.delete(project);
      throw new Error(`semantica-explorer for '${project}' failed health check on port ${port}`);
    }
    // Atomic blue-green swap: switch pool to healthy new slot, then drain-kill old process after 3s
    pool.set(project, slot);
    if (existing && existing.proc && existing.proc !== child) {
      killProcGracefully(existing.proc, 3000);
    }
    return slot;
  })();

  if (!existing) slot.booting = bootPromise;
  reloadingMap.set(project, bootPromise);
  bootPromise.finally(() => {
    if (reloadingMap.get(project) === bootPromise) reloadingMap.delete(project);
  });

  return bootPromise;
}

// 30-minute idle process reaper
setInterval(() => {
  const now = Date.now();
  for (const [proj, slot] of pool.entries()) {
    if (!slot.booting && now - slot.lastAccess > IDLE_REAP_MS) {
      console.log(`[semantica-studio] reaping idle explorer for ${proj}`);
      killSlot(proj);
    }
  }
}, 60_000).unref();

process.on('SIGTERM', () => {
  for (const proj of Array.from(pool.keys())) killSlot(proj);
  process.exit(0);
});
process.on('SIGINT', () => {
  for (const proj of Array.from(pool.keys())) killSlot(proj);
  process.exit(0);
});

function parseCookies(req) {
  const raw = req.headers.cookie || '';
  const out = {};
  for (const part of raw.split(';')) {
    const idx = part.indexOf('=');
    if (idx === -1) continue;
    out[part.slice(0, idx).trim()] = decodeURIComponent(part.slice(idx + 1).trim());
  }
  return out;
}

function resolveProject(req, urlObj) {
  const projects = listProjects();
  const available = new Set(projects.map((p) => p.project));
  const qProj = (urlObj.searchParams.get('project') || '').trim().toLowerCase();
  if (qProj && available.has(qProj)) return qProj;
  const hdrProj = String(req.headers['x-semantica-project'] || '').trim().toLowerCase();
  if (hdrProj && available.has(hdrProj)) return hdrProj;
  const cookieProj = (parseCookies(req).agy_semantica_project || '').trim().toLowerCase();
  if (cookieProj && available.has(cookieProj)) return cookieProj;
  if (available.has('example-app')) return 'example-app';
  return projects[0]?.project || '';
}

function validateSidecarToken(req, urlObj) {
  if (!UI_TOKEN) return true;
  if (req.method === 'GET' || req.method === 'HEAD' || req.method === 'OPTIONS') return true;
  const provided = req.headers['x-sidecar-token'] || urlObj.searchParams.get('token');
  return provided === UI_TOKEN;
}

function stripProxyParams(rawUrl) {
  const u = new URL(rawUrl, `http://127.0.0.1:${SIDECAR_PORT || 80}`);
  for (const k of ['token', '_sidecar_token', 'urlSync', 'conversationId', 'project']) {
    u.searchParams.delete(k);
  }
  const qs = u.searchParams.toString();
  return u.pathname + (qs ? `?${qs}` : '');
}

function rewriteHtmlAssets(html, token) {
  if (!token) return html;
  const enc = encodeURIComponent(token);
  return html
    .replace(/(src|href)="(\/assets\/[^"?]+)"/g, `$1="$2?token=${enc}"`)
    .replace(/(src|href)="(\/favicon\.svg)"/g, `$1="$2?token=${enc}"`);
}

function rewriteJsDynamicChunks(jsText, token) {
  if (!token) return jsText;
  const enc = encodeURIComponent(token);
  return jsText
    // Keep Vite's __vitePreload CSS detection working when ?token=... is appended
    .replace(/(\w+)\.endsWith\((["'])\.css\2\)/g, '$1.split("?")[0].endsWith($2.css$2)')
    .replace(/(["'])(assets\/[A-Za-z0-9_.-]+\.(?:js|css))\1/g, `$1$2?token=${enc}$1`)
    .replace(/(["'])(\.\/[A-Za-z0-9_.-]+\.(?:js|css))\1/g, `$1$2?token=${enc}$1`);
}

function buildHeadBridge(token, activeProject, projects) {
  const preloadSrc = token ? `/preload.js?token=${encodeURIComponent(token)}` : '/preload.js';
  return `
<script src="${preloadSrc}"></script>
<style>
  :root { color-scheme: dark; }
  *::-webkit-scrollbar { width: 6px; height: 6px; }
  *::-webkit-scrollbar-track { background: transparent; }
  *::-webkit-scrollbar-thumb { background: rgba(148,163,184,0.28); border-radius: 999px; }
  *::-webkit-scrollbar-thumb:hover { background: rgba(148,163,184,0.55); }
  *::-webkit-scrollbar-corner { background: transparent; }
  *::-webkit-scrollbar-button { display: none; width: 0; height: 0; }
  @supports not selector(::-webkit-scrollbar) {
    * { scrollbar-width: thin; scrollbar-color: rgba(148,163,184,0.28) transparent; }
  }
  #agy-semantica-bar {
    position: fixed; top: 0; left: 0; right: 0; height: 38px; z-index: 99999;
    display: flex; align-items: center; gap: 6px; padding: 0 10px;
    background: #0b1120; border-bottom: 1px solid #1e293b; color: #e2e8f0;
    font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; font-size: 12px;
    overflow-x: auto; overflow-y: hidden; scrollbar-width: none;
  }
  #agy-semantica-bar::-webkit-scrollbar { display: none; }
  #agy-semantica-bar .brand { font-weight: 700; color: #38bdf8; letter-spacing: 0.02em; white-space: nowrap; flex-shrink: 0; }
  #agy-semantica-bar select {
    background: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 6px;
    padding: 3px 7px; font-size: 12px; outline: none; white-space: nowrap; flex-shrink: 0;
  }
  #agy-semantica-bar .pill {
    padding: 2px 6px; border-radius: 999px; font-size: 11px; font-weight: 600; white-space: nowrap; flex-shrink: 0;
  }
  #agy-semantica-bar .pill-sealed { background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(52,211,153,0.35); }
  #agy-semantica-bar .pill-prov { background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid rgba(251,191,36,0.35); }
  #agy-semantica-bar .pill-over { background: rgba(167,139,250,0.16); color: #c4b5fd; border: 1px solid rgba(196,181,253,0.35); }
  #agy-semantica-bar .pill-nodes { background: rgba(56,189,248,0.14); color: #7dd3fc; border: 1px solid rgba(125,211,252,0.3); }
  #agy-semantica-bar .pill-failure { background: rgba(239,68,68,0.18); color: #fca5a5; border: 1px solid rgba(248,113,113,0.45); }
  #agy-semantica-bar .track-group { display: inline-flex; border: 1px solid #334155; border-radius: 6px; overflow: hidden; flex-shrink: 0; }
  #agy-semantica-bar .track-btn {
    background: #0f172a; color: #94a3b8; border: none; border-radius: 0; padding: 3px 8px; font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap; flex-shrink: 0;
  }
  #agy-semantica-bar .track-btn.active-auth { background: rgba(16,185,129,0.22); color: #34d399; }
  #agy-semantica-bar .track-btn.active-fail { background: rgba(239,68,68,0.24); color: #fca5a5; }
  #agy-semantica-bar .track-btn:disabled { opacity: 0.4; cursor: not-allowed; }
  #agy-semantica-bar .spacer { flex: 1; min-width: 4px; }
  #agy-semantica-bar button {
    background: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 6px;
    padding: 3px 8px; font-size: 11px; cursor: pointer; white-space: nowrap; flex-shrink: 0;
  }
  #agy-semantica-bar button:hover { background: #334155; }
  html, body { margin: 0; padding: 0; overflow: hidden; background: #0b1120 !important; color: #e2e8f0 !important; }
  #root { margin-top: 38px !important; height: calc(100vh - 38px) !important; overflow: auto; }
</style>
<script>
(function() {
  var tok = new URLSearchParams(location.search).get('token')
    || new URLSearchParams(location.search).get('_sidecar_token')
    || ${JSON.stringify(token)};
  var activeProj = ${JSON.stringify(activeProject)};
  var initialProjects = ${JSON.stringify(projects)};

  // Zero-SSE Leak Guard: prevent background/hidden EventSource pools from saturating Chromium HTTP/1.1 slots
  if (typeof window.EventSource === 'function') {
    var NativeES = window.EventSource;
    window.EventSource = function VisibilityGuardedES(url, cfg) {
      var u = appendParams(String(url));
      var es = new NativeES(u, cfg);
      document.addEventListener('visibilitychange', function() {
        if (document.hidden) { try { es.close(); } catch (_) {} }
      });
      window.addEventListener('pagehide', function() { try { es.close(); } catch (_) {} });
      return es;
    };
  }

  function appendParams(raw) {
    if (typeof raw !== 'string') return raw;
    try {
      var u = new URL(raw, location.href);
      if (u.host !== location.host && !raw.startsWith('/')) return raw;
      if (tok && !u.searchParams.has('token') && !u.searchParams.has('_sidecar_token')) {
        u.searchParams.set('token', tok);
      }
      if (activeProj && !u.searchParams.has('project')) {
        u.searchParams.set('project', activeProj);
      }
      return u.pathname + u.search + u.hash;
    } catch (_) {
      return raw;
    }
  }

  var origFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    var nextInit = init ? Object.assign({}, init) : {};
    var headers = new Headers(nextInit.headers || (input instanceof Request ? input.headers : undefined));
    if (tok) headers.set('X-Sidecar-Token', tok);
    if (activeProj) headers.set('X-Semantica-Project', activeProj);
    nextInit.headers = headers;
    if (typeof input === 'string') return origFetch(appendParams(input), nextInit);
    if (input instanceof URL) return origFetch(appendParams(input.toString()), nextInit);
    if (input instanceof Request) return origFetch(new Request(appendParams(input.url), input), nextInit);
    return origFetch(input, nextInit);
  };

  var origOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function(method, url) {
    var args = Array.prototype.slice.call(arguments);
    if (typeof url === 'string') args[1] = appendParams(url);
    return origOpen.apply(this, args);
  };
  var origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.send = function() {
    try {
      if (tok) this.setRequestHeader('X-Sidecar-Token', tok);
      if (activeProj) this.setRequestHeader('X-Semantica-Project', activeProj);
    } catch (_) {}
    return origSend.apply(this, arguments);
  };

  var NativeWS = window.WebSocket;
  window.WebSocket = function(url, protocols) {
    var finalUrl = url;
    try {
      var u = new URL(String(url), location.href);
      if (tok && !u.searchParams.has('token')) u.searchParams.set('token', tok);
      if (activeProj && !u.searchParams.has('project')) u.searchParams.set('project', activeProj);
      finalUrl = u.toString();
    } catch (_) {}
    return protocols !== undefined ? new NativeWS(finalUrl, protocols) : new NativeWS(finalUrl);
  };
  window.WebSocket.prototype = NativeWS.prototype;

  // Lightweight RFC 6455 sidecar bridge WS (zero SSE!)
  function connectBridgeWs() {
    try {
      var proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
      var wsUrl = proto + '//' + location.host + '/__agy/ws?project=' + encodeURIComponent(activeProj) + (tok ? '&token=' + encodeURIComponent(tok) : '');
      var ws = new NativeWS(wsUrl);
      ws.onmessage = function(ev) {
        try {
          var msg = JSON.parse(ev.data);
          if (msg && msg.type === 'reload' && (!msg.project || msg.project === activeProj)) {
            location.reload();
          }
        } catch (_) {}
      };
      window.addEventListener('pagehide', function() { try { ws.close(); } catch (_) {} });
    } catch (_) {}
  }

  function mountBar() {
    if (document.getElementById('agy-semantica-bar')) return;
    var bar = document.createElement('div');
    bar.id = 'agy-semantica-bar';
    var cur = initialProjects.find(function(p) { return p.project === activeProj; }) || initialProjects[0];
    var isFailureActive = Boolean(cur && cur.graphRole === 'failure_postmortem');
    var baseProj = isFailureActive ? (cur.parentProject || activeProj.replace(/-failures$/, '')) : (cur ? cur.project : activeProj);
    var authEntry = initialProjects.find(function(p) { return p.project === baseProj; }) || null;
    var failSlug = baseProj + '-failures';
    var failEntry = initialProjects.find(function(p) { return p.project === failSlug; }) || null;
    var baseProjects = [];
    var seenBase = {};
    initialProjects.forEach(function(p) {
      var b = p.graphRole === 'failure_postmortem' ? (p.parentProject || p.project.replace(/-failures$/, '')) : p.project;
      if (!seenBase[b]) { seenBase[b] = true; baseProjects.push(b); }
    });
    var opts = baseProjects.map(function(b) {
      return '<option value="' + b + '"' + (b === baseProj ? ' selected' : '') + '>' + b + '</option>';
    }).join('');
    var c = (cur && cur.counts) || { SEALED: 0, PROVISIONAL: 0, OVERRIDDEN: 0 };
    var failCount = failEntry ? (failEntry.decisionsTotal || failEntry.nodes || 0) : 0;
    var authCount = authEntry ? (authEntry.decisionsTotal || authEntry.nodes || 0) : 0;
    var trackSwitch =
      '<div class="track-group" title="Isolated project graphs: Authoritative Context vs Failure Causal-Chain Postmortems">' +
        '<button id="agy-sem-track-auth" class="track-btn' + (!isFailureActive ? ' active-auth' : '') + '"' + (!authEntry ? ' disabled' : '') + '>Authoritative (' + authCount + ')</button>' +
        '<button id="agy-sem-track-fail" class="track-btn' + (isFailureActive ? ' active-fail' : '') + '"' + (!failEntry ? ' disabled' : '') + '>Failure Chains (' + failCount + ')</button>' +
      '</div>';
    var roleBadge = isFailureActive
      ? '<span class="pill pill-failure" title="Negative causal-chain postmortem graph — never treated as authoritative context">POSTMORTEM</span>'
      : '';
    bar.innerHTML =
      '<span class="brand">SEMANTICA · BRAIN 4</span>' +
      '<select id="agy-sem-proj" title="Project">' + (opts || '<option value="">(no projects)</option>') + '</select>' +
      trackSwitch +
      roleBadge +
      '<span id="agy-sem-nodes" class="pill pill-nodes">' + ((cur && cur.nodes) || 0) + ' nodes · ' + ((cur && cur.edges) || 0) + ' edges</span>' +
      '<span id="agy-sem-sealed" class="pill pill-sealed">SEALED ' + (c.SEALED || 0) + '</span>' +
      '<span id="agy-sem-prov" class="pill pill-prov">PROVISIONAL ' + (c.PROVISIONAL || 0) + '</span>' +
      '<span id="agy-sem-over" class="pill pill-over">OVERRIDDEN ' + (c.OVERRIDDEN || 0) + '</span>' +
      '<span class="spacer"></span>' +
      '<button id="agy-sem-reload" title="Reload context_graph.json from disk">Reload Disk</button>';
    document.body.prepend(bar);

    function navProject(slug) {
      var u = new URL(location.href);
      u.searchParams.set('project', slug);
      if (tok) u.searchParams.set('token', tok);
      location.href = u.toString();
    }
    var btnAuth = document.getElementById('agy-sem-track-auth');
    if (btnAuth && authEntry) btnAuth.addEventListener('click', function() { if (activeProj !== baseProj) navProject(baseProj); });
    var btnFail = document.getElementById('agy-sem-track-fail');
    if (btnFail && failEntry) btnFail.addEventListener('click', function() { if (activeProj !== failSlug) navProject(failSlug); });

    var initialMtime = (cur && cur.mtimeMs) || 0;
    function refreshBarStats() {
      if (document.hidden) return;
      fetch('/__agy/projects')
        .then(function(r) { return r.ok ? r.json() : null; })
        .then(function(data) {
          if (!data || !Array.isArray(data.projects)) return;
          var p = data.projects.find(function(x) { return x.project === activeProj; });
          if (!p) return;
          var cc = p.counts || {};
          var elN = document.getElementById('agy-sem-nodes');
          var elS = document.getElementById('agy-sem-sealed');
          var elP = document.getElementById('agy-sem-prov');
          var elO = document.getElementById('agy-sem-over');
          if (elN) elN.textContent = (p.nodes || 0) + ' nodes · ' + (p.edges || 0) + ' edges';
          if (elS) elS.textContent = 'SEALED ' + (cc.SEALED || 0);
          if (elP) elP.textContent = 'PROVISIONAL ' + (cc.PROVISIONAL || 0);
          if (elO) elO.textContent = 'OVERRIDDEN ' + (cc.OVERRIDDEN || 0);
          var fp = data.projects.find(function(x) { return x.project === failSlug; });
          var ap = data.projects.find(function(x) { return x.project === baseProj; });
          var elAuthBtn = document.getElementById('agy-sem-track-auth');
          var elFailBtn = document.getElementById('agy-sem-track-fail');
          if (elAuthBtn && ap) {
            elAuthBtn.textContent = 'Authoritative (' + (ap.decisionsTotal || ap.nodes || 0) + ')';
            elAuthBtn.disabled = false;
          }
          if (elFailBtn && fp) {
            elFailBtn.textContent = 'Failure Chains (' + (fp.decisionsTotal || fp.nodes || 0) + ')';
            if (elFailBtn.disabled) {
              elFailBtn.disabled = false;
              elFailBtn.addEventListener('click', function() { if (activeProj !== failSlug) navProject(failSlug); });
            }
          }
          if (initialMtime && p.mtimeMs && p.mtimeMs !== initialMtime) {
            initialMtime = p.mtimeMs;
            location.reload();
          }
        })
        .catch(function() {});
    }
    document.addEventListener('visibilitychange', function() { if (!document.hidden) refreshBarStats(); });
    window.addEventListener('focus', refreshBarStats);
    setInterval(refreshBarStats, 30000);

    var sel = document.getElementById('agy-sem-proj');
    if (sel) {
      sel.addEventListener('change', function() {
        var next = sel.value;
        var u = new URL(location.href);
        u.searchParams.set('project', next);
        if (tok) u.searchParams.set('token', tok);
        location.href = u.toString();
      });
    }
    var btn = document.getElementById('agy-sem-reload');
    if (btn) {
      btn.addEventListener('click', function() {
        btn.disabled = true;
        btn.textContent = 'Reloading…';
        fetch('/__agy/reload?project=' + encodeURIComponent(activeProj), { method: 'POST' })
          .finally(function() { location.reload(); });
      });
    }
    connectBridgeWs();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountBar);
  } else {
    mountBar();
  }
})();
</script>`;
}

function renderEmptyPage(token) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Semantica Context Studio</title>
  <style>body{background:#0b1120;color:#e2e8f0;font-family:system-ui,sans-serif;padding:40px;max-width:680px;margin:0 auto;}
  code{background:#1e293b;padding:2px 6px;border-radius:4px;color:#38bdf8;}</style></head>
  <body><h2>Semantica Context Studio (Brain 4)</h2>
  <p>No project context graphs found yet under <code>${CONTEXT_GRAPHS_ROOT}</code>.</p>
  <p>Record your first decision via <code>semantica_record_decision(project="&lt;slug&gt;", ...)</code> and reload.</p>
  </body></html>`;
}

function proxyHttp(req, res, port, upstreamPath, transformFn = null, extraResHeaders = {}) {
  const fwdHeaders = { ...req.headers, host: `${BIND_HOST}:${port}` };
  delete fwdHeaders['accept-encoding'];
  delete fwdHeaders['x-sidecar-token'];
  delete fwdHeaders['x-semantica-project'];

  const uReq = httpRequest(
    {
      hostname: BIND_HOST,
      port,
      path: upstreamPath,
      method: req.method,
      headers: fwdHeaders,
      timeout: 25000,
    },
    (uRes) => {
      const status = uRes.statusCode || 502;
      const outHeaders = { ...uRes.headers, ...extraResHeaders };
      delete outHeaders['content-length'];
      delete outHeaders['transfer-encoding'];
      outHeaders['cache-control'] = 'no-store';

      if (!transformFn) {
        res.writeHead(status, outHeaders);
        uRes.pipe(res);
        return;
      }
      const chunks = [];
      uRes.on('data', (c) => chunks.push(c));
      uRes.on('end', async () => {
        try {
          const buf = Buffer.concat(chunks);
          const transformed = await transformFn(buf, outHeaders, status);
          const outBuf = Buffer.isBuffer(transformed) ? transformed : Buffer.from(String(transformed), 'utf-8');
          outHeaders['content-length'] = String(outBuf.length);
          res.writeHead(status, outHeaders);
          res.end(outBuf);
        } catch (err) {
          res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
          res.end(`Semantica proxy transform error: ${err.message}`);
        }
      });
    }
  );
  uReq.on('error', (err) => {
    if (!res.headersSent) {
      res.writeHead(502, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end(`Semantica Explorer unreachable on port ${port}: ${err.message}`);
    }
  });
  req.pipe(uReq);
}

// Pure-Node RFC 6455 handshake + minimal text-frame sender for /__agy/ws
function sendWsText(socket, text) {
  const payload = Buffer.from(text, 'utf-8');
  let header;
  if (payload.length < 126) {
    header = Buffer.from([0x81, payload.length]);
  } else if (payload.length < 65536) {
    header = Buffer.alloc(4);
    header[0] = 0x81;
    header[1] = 126;
    header.writeUInt16BE(payload.length, 2);
  } else {
    header = Buffer.alloc(10);
    header[0] = 0x81;
    header[1] = 127;
    header.writeBigUInt64BE(BigInt(payload.length), 2);
  }
  try {
    socket.write(Buffer.concat([header, payload]));
  } catch {}
}

function acceptAgyWs(req, socket) {
  const key = req.headers['sec-websocket-key'];
  if (!key) {
    socket.destroy();
    return;
  }
  const accept = createHash('sha1')
    .update(String(key) + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11')
    .digest('base64');
  socket.write(
    'HTTP/1.1 101 Switching Protocols\r\n' +
      'Upgrade: websocket\r\n' +
      'Connection: Upgrade\r\n' +
      `Sec-WebSocket-Accept: ${accept}\r\n\r\n`
  );
  agyWsClients.add(socket);
  sendWsText(socket, JSON.stringify({ type: 'hello', bridge: 'semantica-studio-ws', sseClients: 0 }));
  socket.on('close', () => agyWsClients.delete(socket));
  socket.on('error', () => agyWsClients.delete(socket));
}

const server = createServer(async (req, res) => {
  const urlObj = new URL(req.url || '/', `http://127.0.0.1:${SIDECAR_PORT || 80}`);

  if (urlObj.pathname === '/preload.js') {
    res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(PRELOAD_JS);
    return;
  }

  if (urlObj.pathname === '/control/status' || urlObj.pathname === '/__agy/projects') {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(
      JSON.stringify({
        ok: true,
        sidecar: 'semantica-studio',
        root: CONTEXT_GRAPHS_ROOT,
        sseClients: 0,
        wsClients: agyWsClients.size,
        pooled: Array.from(pool.values()).map((s) => ({
          project: s.project,
          port: s.port,
          mtimeMs: s.mtimeMs,
          lastAccess: s.lastAccess,
        })),
        projects: listProjects(),
      })
    );
    return;
  }

  if (urlObj.pathname === '/control/reload' && req.method === 'POST') {
    if (!isLoopbackReq(req) || req.headers.origin || req.headers.referer) {
      res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ ok: false, error: 'forbidden_origin' }));
      return;
    }
    const provided = String(req.headers['x-control-token'] || '');
    if (!provided || provided !== CONTROL_TOKEN) {
      res.writeHead(401, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ ok: false, error: 'unauthorized_control_token' }));
      return;
    }
    const proj = resolveProject(req, urlObj);
    if (proj) {
      try {
        await ensureExplorer(proj, true);
        for (const s of agyWsClients) sendWsText(s, JSON.stringify({ type: 'reload', project: proj }));
      } catch (err) {
        res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ ok: false, error: err.message }));
        return;
      }
    }
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ ok: true, project: proj }));
    return;
  }

  if (!validateSidecarToken(req, urlObj)) {
    res.writeHead(401, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ error: 'unauthorized' }));
    return;
  }

  if (urlObj.pathname === '/__agy/reload' && req.method === 'POST') {
    const proj = resolveProject(req, urlObj);
    if (proj) {
      try {
        await ensureExplorer(proj, true);
        for (const s of agyWsClients) sendWsText(s, JSON.stringify({ type: 'reload', project: proj }));
      } catch (err) {
        res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ ok: false, error: err.message }));
        return;
      }
    }
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ ok: true, project: proj }));
    return;
  }

  const projects = listProjects();
  const activeProject = resolveProject(req, urlObj);
  if (!activeProject) {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(renderEmptyPage(UI_TOKEN));
    return;
  }

  let slot;
  try {
    slot = await ensureExplorer(activeProject, false);
    if (!slot) {
      throw new Error('no explorer slot returned');
    }
  } catch (err) {
    res.writeHead(503, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end(`Semantica Explorer failed to start for '${activeProject}': ${err.message}`);
    return;
  }

  const cleanPath = stripProxyParams(req.url || '/');
  const setCookie = { 'set-cookie': `agy_semantica_project=${encodeURIComponent(activeProject)}; Path=/; SameSite=Lax` };

  // SPA HTML routes (root or client-side routes without /api/ or /assets/)
  const isAsset = cleanPath.startsWith('/assets/') || cleanPath === '/favicon.svg';
  const isApi = cleanPath.startsWith('/api/') || cleanPath === '/docs' || cleanPath === '/openapi.json';

  if (req.method === 'GET' && !isAsset && !isApi) {
    proxyHttp(
      req,
      res,
      slot.port,
      cleanPath,
      (buf, hdrs) => {
        const ct = String(hdrs['content-type'] || '');
        if (!ct.includes('text/html')) return buf;
        let html = buf.toString('utf-8');
        html = rewriteHtmlAssets(html, UI_TOKEN);
        const bridge = buildHeadBridge(UI_TOKEN, activeProject, projects);
        return html.includes('</head>') ? html.replace('</head>', `${bridge}\n</head>`) : bridge + html;
      },
      setCookie
    );
    return;
  }

  if (req.method === 'GET' && cleanPath.startsWith('/assets/') && cleanPath.endsWith('.js')) {
    proxyHttp(req, res, slot.port, cleanPath, (buf) => rewriteJsDynamicChunks(buf.toString('utf-8'), UI_TOKEN));
    return;
  }

  // Default /api/decisions to full project visibility (up to 2000) unless caller set an explicit limit
  let upstreamPath = cleanPath;
  if (req.method === 'GET' && (cleanPath === '/api/decisions' || cleanPath.startsWith('/api/decisions?'))) {
    const du = new URL(cleanPath, `http://127.0.0.1:${SIDECAR_PORT || 80}`);
    if (!du.searchParams.has('limit')) {
      du.searchParams.set('limit', '2000');
      upstreamPath = du.pathname + '?' + du.searchParams.toString();
    }
  }

  proxyHttp(req, res, slot.port, upstreamPath);
});

server.on('upgrade', async (req, socket, head) => {
  const urlObj = new URL(req.url || '/', `http://127.0.0.1:${SIDECAR_PORT || 80}`);
  if (urlObj.pathname === '/__agy/ws') {
    acceptAgyWs(req, socket);
    return;
  }
  const activeProject = resolveProject(req, urlObj);
  if (!activeProject) {
    socket.destroy();
    return;
  }
  try {
    const slot = await ensureExplorer(activeProject, false);
    if (!slot) {
      socket.destroy();
      return;
    }
    const upstreamPath = stripProxyParams(req.url || '/ws/graph-updates');
    const upstream = netConnect(slot.port, BIND_HOST, () => {
      const hdrLines = [`GET ${upstreamPath} HTTP/1.1`];
      for (const [k, v] of Object.entries(req.headers)) {
        if (k.toLowerCase() === 'host') hdrLines.push(`Host: ${BIND_HOST}:${slot.port}`);
        else if (k.toLowerCase() === 'origin') hdrLines.push(`Origin: http://${BIND_HOST}:${slot.port}`);
        else if (v !== undefined) hdrLines.push(`${k}: ${Array.isArray(v) ? v.join(', ') : v}`);
      }
      upstream.write(hdrLines.join('\r\n') + '\r\n\r\n');
      if (head && head.length) upstream.write(head);
      upstream.pipe(socket);
      socket.pipe(upstream);
    });
    upstream.on('error', () => socket.destroy());
    socket.on('error', () => upstream.destroy());
  } catch {
    socket.destroy();
  }
});

server.listen(SIDECAR_PORT, BIND_HOST, () => {
  const addr = server.address();
  const actualPort = typeof addr === 'object' && addr ? addr.port : SIDECAR_PORT;
  try {
    const portsFile = join(CONTEXT_GRAPHS_ROOT, '_runtime_ports.json');
    const tmpFile = `${portsFile}.tmp.${process.pid}`;
    writeFileSync(
      tmpFile,
      JSON.stringify(
        { semantica_studio_port: actualPort, control_token: CONTROL_TOKEN, pid: process.pid, updated_at: new Date().toISOString() },
        null,
        2
      ) + '\n',
      { encoding: 'utf-8', mode: 0o600 }
    );
    renameSync(tmpFile, portsFile);
  } catch {}
  console.log(`[sidecar] listening on ${BIND_HOST}:${actualPort}`);
  console.log(`[semantica-studio] Brain 4 multi-project Explorer root=${CONTEXT_GRAPHS_ROOT}`);
});

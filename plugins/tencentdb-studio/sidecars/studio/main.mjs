/**
 * Verbatim Upstream Reverse-Proxy Sidecar for TencentDB Agent Memory (`MemoryPanel` / Memory Hub).
 *
 * ZERO custom UI wrapper. Proxies 100% of the real upstream TencentDB MemoryPanel web app
 * (`~/TencentDB-Agent-Memory/MemoryPanel`, Hono :8125 + React 18 + tea-component +
 * Sigma/Graphology KnowledgeGraph) directly into Antigravity's sidecar iframe (DeepMind mujoco_studio pattern).
 */
import { spawn } from 'node:child_process';
import { timingSafeEqual } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { createServer, request as httpRequest } from 'node:http';
import { homedir } from 'node:os';
import { join } from 'node:path';

const BIND_HOST = '127.0.0.1';
const SIDECAR_PORT = Number(process.env.ANTIGRAVITY_SIDECAR_WEB_PORT || 0);
const UI_TOKEN = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';
const COOKIE_NAME = 'tdai_sidecar_tok';

function _loadJsonSafe(p) {
  try {
    if (existsSync(p)) return JSON.parse(readFileSync(p, 'utf-8'));
  } catch (err) {
    console.warn(`[tencentdb-studio] _loadJsonSafe(${p}) failed: ${err?.message || err}`);
  }
  return {};
}
const AGI_CFG = _loadJsonSafe(join(homedir(), '.antigravity-agi', 'config.json'));
const TDAI_ID = _loadJsonSafe(join(homedir(), '.gemini', 'config', 'tdai-identity.json'));
const BRAIN1_MODE = String(AGI_CFG?.brain1?.mode || 'lite-sqlite');
const BRAIN1_CORE_URL = String(TDAI_ID?.core || `http://127.0.0.1:${AGI_CFG?.brain1?.port || 8420}`).replace(/\/+$/, '');

const UPSTREAM_HOST = '127.0.0.1';
const UPSTREAM_PORT = Number(process.env.TDAI_MEMORY_PANEL_PORT || 8125);
const UPSTREAM_ORIGIN = `http://${UPSTREAM_HOST}:${UPSTREAM_PORT}`;
const PANEL_DIR = process.env.TDAI_PANEL_DIR || join(homedir(), 'TencentDB-Agent-Memory', 'MemoryPanel');
const ADMIN_KEY_FILE = String(TDAI_ID?.admin_key_file || join(homedir(), '.gemini', 'config', 'tdai-admin.key'));
const PRELOAD_PATH = join(homedir(), '.gemini', 'antigravity', 'lib', 'node_modules', 'sidecar_sdk', 'preload.js');
const PRELOAD_JS = existsSync(PRELOAD_PATH) ? readFileSync(PRELOAD_PATH, 'utf-8') : '';

const PROXY_KEY_SENTINEL = '__SIDECAR_MANAGED_KEY__';
let cachedUserSession = null;
let upstreamBootPromise = null;

function readAdminKey() {
  try {
    return readFileSync(ADMIN_KEY_FILE, 'utf-8').trim();
  } catch (err) {
    console.error(`[tencentdb-studio] readAdminKey failed (${ADMIN_KEY_FILE}): ${err?.message || err}`);
    return '';
  }
}

async function isUpstreamAlive() {
  try {
    const res = await fetch(`${UPSTREAM_ORIGIN}/health`, { signal: AbortSignal.timeout(1200) });
    return res.ok;
  } catch (err) {
    console.warn(`[tencentdb-studio] isUpstreamAlive probe failed: ${err?.message || err}`);
    return false;
  }
}

async function ensureUpstreamPanel() {
  if (await isUpstreamAlive()) return true;
  if (upstreamBootPromise) return upstreamBootPromise;
  upstreamBootPromise = (async () => {
    const entry = join(PANEL_DIR, 'dist', 'index.js');
    if (!existsSync(entry)) return false;
    const child = spawn(process.execPath, [entry], {
      cwd: PANEL_DIR,
      detached: true,
      stdio: 'ignore',
      env: {
        ...process.env,
        HOST: UPSTREAM_HOST,
        PORT: String(UPSTREAM_PORT),
        UI_DIST_DIR: './web/dist',
        METADATA_INSTANCES_CONFIG: './config/metadata-instances.json',
        KNOWLEDGE_LLM_BINDING_SYNC: 'false',
        LOG_FORMAT: 'pretty',
      },
    });
    child.unref();
    for (let i = 0; i < 25; i++) {
      await new Promise((r) => setTimeout(r, 200));
      if (await isUpstreamAlive()) return true;
    }
    return false;
  })();
  try {
    return await upstreamBootPromise;
  } finally {
    upstreamBootPromise = null;
  }
}

async function resolveAutoSession() {
  if (cachedUserSession) return cachedUserSession;
  const key = readAdminKey();
  if (!key) return null;
  try {
    const res = await fetch(`${UPSTREAM_ORIGIN}/api/v1/meta/auth/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Tdai-Service-Id': 'default' },
      body: JSON.stringify({ user_key: key }),
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return null;
    const body = await res.json();
    if (body?.data?.valid && body?.data?.user) {
      cachedUserSession = {
        instanceId: 'default',
        instanceName: 'Antigravity Local MemoryCore (:8420)',
        userKey: PROXY_KEY_SENTINEL,
        user: body.data.user,
      };
      return cachedUserSession;
    }
  } catch (err) {
    console.warn(`[tencentdb-studio] non-fatal error: ${err?.message || err}`);
  }
  return null;
}

function buildHeadBridge(token, sessionObj) {
  const preloadSrc = token ? `/preload.js?token=${encodeURIComponent(token)}` : '/preload.js';
  return `
<script src="${preloadSrc}"></script>
<script>
(function() {
  var tok = new URLSearchParams(location.search).get('token')
    || new URLSearchParams(location.search).get('_sidecar_token')
    || ${JSON.stringify(token)};

  // Ensure localStorage works safely under custom plugin:// schemes & seed verified non-secret session
  try {
    var autoSess = ${JSON.stringify(sessionObj)};
    if (autoSess && !localStorage.getItem('tdai-panel.session')) {
      localStorage.setItem('tdai-panel.session', JSON.stringify(autoSess));
    }
  } catch (err) { console.warn('[tencentdb-studio] non-fatal:', err?.message || err); }

  function appendTok(raw) {
    if (!tok || typeof raw !== 'string') return raw;
    try {
      var u = new URL(raw, location.href);
      if (u.host !== location.host && !raw.startsWith('/')) return raw;
      if (u.searchParams.has('token') || u.searchParams.has('_sidecar_token')) return raw;
      var hashIdx = raw.indexOf('#');
      var base = hashIdx === -1 ? raw : raw.slice(0, hashIdx);
      var hash = hashIdx === -1 ? '' : raw.slice(hashIdx);
      return base + (base.includes('?') ? '&' : '?') + 'token=' + encodeURIComponent(tok) + hash;
    } catch (err) {
      console.warn('[tencentdb-studio] appendTok parse fallback:', err && err.message ? err.message : err);
      return raw;
    }
  }

  var origFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    var nextInit = init ? Object.assign({}, init) : {};
    var headers = new Headers(nextInit.headers || (input instanceof Request ? input.headers : undefined));
    if (tok) headers.set('X-Sidecar-Token', tok);
    nextInit.headers = headers;
    if (typeof input === 'string') {
      return origFetch(appendTok(input), nextInit);
    }
    if (input instanceof URL) {
      return origFetch(appendTok(input.toString()), nextInit);
    }
    if (input instanceof Request) {
      return origFetch(new Request(appendTok(input.url), input), nextInit);
    }
    return origFetch(input, nextInit);
  };

  var origOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function(method, url) {
    var args = Array.prototype.slice.call(arguments);
    if (typeof url === 'string') args[1] = appendTok(url);
    return origOpen.apply(this, args);
  };
  var origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.send = function() {
    try { if (tok) this.setRequestHeader('X-Sidecar-Token', tok); } catch (err) { console.warn('[tencentdb-studio] non-fatal:', err?.message || err); }
    return origSend.apply(this, arguments);
  };

  // Keep upstream MemoryPanel's native dark theme (English UI is compiled directly in MemoryPanel/web/src + Tea ConfigProvider locale="en")
  document.addEventListener('DOMContentLoaded', function() {
    if (document.body) {
      document.body.style.removeProperty('background');
      document.body.style.removeProperty('color');
      document.body.style.removeProperty('font-family');
    }
  });
})();
</script>`;
}

function rewriteHtmlAssets(html, token) {
  if (!token) return html;
  const enc = encodeURIComponent(token);
  return html
    .replace(/(src|href)="(\/assets\/[^"?]+)"/g, `$1="$2?token=${enc}"`)
    .replace(/(src|href)="(\/logo\.png)"/g, `$1="$2?token=${enc}"`);
}

function rewriteJsDynamicChunks(jsText, token) {
  if (!token) return jsText;
  const enc = encodeURIComponent(token);
  // Ensure Vite lazy chunks (e.g. KnowledgeGraph-*.js / .css) and /logo.png carry ?token= through strict gateway
  return jsText
    .replace(/(["'])(assets\/[A-Za-z0-9_.-]+\.(?:js|css))\1/g, `$1$2?token=${enc}$1`)
    .replace(/(["'])(\.\/[A-Za-z0-9_.-]+\.(?:js|css))\1/g, `$1$2?token=${enc}$1`)
    .replace(/(["'])(\/logo\.png)\1/g, `$1$2?token=${enc}$1`);
}

function parseCookies(headerVal) {
  const map = {};
  if (!headerVal || typeof headerVal !== 'string') return map;
  for (const part of headerVal.split(';')) {
    const idx = part.indexOf('=');
    if (idx <= 0) continue;
    const k = part.slice(0, idx).trim();
    const v = part.slice(idx + 1).trim();
    if (k) {
      try {
        map[k] = decodeURIComponent(v);
      } catch (err) {
        console.warn(`[tencentdb-studio] cookie decode failed for ${k}: ${err?.message || err}`);
        map[k] = v;
      }
    }
  }
  return map;
}

function tokensEqual(provided, expected) {
  if (!provided || !expected) return false;
  const a = Buffer.from(String(provided), 'utf-8');
  const b = Buffer.from(String(expected), 'utf-8');
  if (a.length !== b.length) return false;
  return timingSafeEqual(a, b);
}

function extractProvidedToken(req, urlObj) {
  const hdr = req.headers['x-sidecar-token'];
  if (typeof hdr === 'string' && hdr.trim()) return hdr.trim();
  const qTok = urlObj.searchParams.get('token') || urlObj.searchParams.get('_sidecar_token');
  if (qTok && qTok.trim()) return qTok.trim();
  const cookies = parseCookies(req.headers.cookie);
  if (cookies[COOKIE_NAME]) return cookies[COOKIE_NAME];
  return '';
}

function validateSidecarToken(req, urlObj) {
  // Fail-closed: NEVER allow unauthenticated GET or missing UI_TOKEN bypass
  if (!UI_TOKEN) return false;
  if (req.method === 'OPTIONS') return true;
  const provided = extractProvidedToken(req, urlObj);
  return tokensEqual(provided, UI_TOKEN);
}

function stripTokenParam(rawUrl) {
  const u = new URL(rawUrl, `http://127.0.0.1:${SIDECAR_PORT || 80}`);
  u.searchParams.delete('token');
  u.searchParams.delete('_sidecar_token');
  u.searchParams.delete('urlSync');
  u.searchParams.delete('conversationId');
  const qs = u.searchParams.toString();
  return u.pathname + (qs ? `?${qs}` : '');
}

function proxyRequest(req, res, upstreamPath, transformFn = null) {
  const fwdHeaders = { ...req.headers, host: `${UPSTREAM_HOST}:${UPSTREAM_PORT}` };
  delete fwdHeaders['accept-encoding']; // avoid compressed body if transforming
  delete fwdHeaders['x-sidecar-token'];

  // Inject real server-side admin key ONLY when frontend sends our managed sentinel (never exposed to browser)
  const incomingKey = fwdHeaders['x-tdai-user-key'];
  if (incomingKey === PROXY_KEY_SENTINEL) {
    const realKey = readAdminKey();
    if (!realKey) {
      res.writeHead(503, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ error: 'sidecar_admin_key_unavailable' }));
      return;
    }
    fwdHeaders['x-tdai-user-key'] = realKey;
  }

  const upstreamReq = httpRequest(
    {
      hostname: UPSTREAM_HOST,
      port: UPSTREAM_PORT,
      path: upstreamPath,
      method: req.method,
      headers: fwdHeaders,
      timeout: 25000,
    },
    (upstreamRes) => {
      const status = upstreamRes.statusCode || 502;
      const outHeaders = { ...upstreamRes.headers };
      delete outHeaders['content-length'];
      delete outHeaders['transfer-encoding'];
      outHeaders['cache-control'] = 'no-store';

      if (!transformFn) {
        res.writeHead(status, outHeaders);
        upstreamRes.pipe(res);
        return;
      }

      const chunks = [];
      upstreamRes.on('data', (c) => chunks.push(c));
      upstreamRes.on('end', async () => {
        try {
          const buf = Buffer.concat(chunks);
          const transformed = await transformFn(buf, outHeaders, status);
          const outBuf = Buffer.isBuffer(transformed) ? transformed : Buffer.from(String(transformed), 'utf-8');
          outHeaders['content-length'] = String(outBuf.length);
          res.writeHead(status, outHeaders);
          res.end(outBuf);
        } catch (err) {
          res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
          res.end(`Proxy transform error: ${err.message}`);
        }
      });
    }
  );

  upstreamReq.on('error', (err) => {
    if (!res.headersSent) {
      res.writeHead(502, { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(`Upstream TencentDB MemoryPanel (${UPSTREAM_ORIGIN}) unreachable: ${err.message}`);
    }
  });

  req.pipe(upstreamReq);
}

async function fetchCoreJson(route, body = null) {
  const key = readAdminKey();
  const res = await fetch(`${BRAIN1_CORE_URL}${route}`, {
    method: body ? 'POST' : 'GET',
    headers: {
      'Content-Type': 'application/json',
      ...(key ? { Authorization: `Bearer ${key}`, 'x-tdai-user-key': key } : {}),
      'x-tdai-service-id': TDAI_ID?.service_id || 'default',
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
    signal: AbortSignal.timeout(3000),
  });
  return res.json();
}

function renderLiteHubHtml(token) {
  const preloadSrc = token ? `/preload.js?token=${encodeURIComponent(token)}` : '/preload.js';
  const tokQs = token ? `?token=${encodeURIComponent(token)}` : '';
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>TencentDB Memory Hub · Brain 1</title>
<script src="${preloadSrc}"></script>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; background: #0b1120; color: #e2e8f0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; padding: 18px 20px; }
  header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px; gap: 12px; }
  h1 { margin: 0; font-size: 17px; color: #38bdf8; }
  .badge { font-size: 11px; padding: 3px 9px; border-radius: 999px; background: #064e3b; color: #6ee7b7; border: 1px solid #047857; }
  .badge.err { background: #450a0a; color: #fca5a5; border-color: #991b1b; }
  .row { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin-bottom: 14px; }
  .stat { background: #0f172a; border: 1px solid #1e293b; border-radius: 10px; padding: 12px; }
  .stat .k { font-size: 11px; color: #94a3b8; text-transform: uppercase; }
  .stat .v { font-size: 18px; font-weight: 700; color: #f8fafc; margin-top: 4px; word-break: break-all; }
  .bar { display: flex; gap: 8px; margin-bottom: 14px; }
  input { flex: 1; background: #0f172a; border: 1px solid #334155; color: #f8fafc; border-radius: 8px; padding: 8px 10px; font-size: 13px; }
  button { background: #0284c7; color: #fff; border: 0; border-radius: 8px; padding: 8px 14px; font-weight: 600; cursor: pointer; font-size: 12px; }
  .card { background: #0f172a; border: 1px solid #1e293b; border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; }
  .card h2 { margin: 0 0 8px; font-size: 12px; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.05em; }
  .item { border-top: 1px solid #1e293b; padding: 8px 0; font-size: 12px; white-space: pre-wrap; word-break: break-word; }
  .item:first-child { border-top: 0; padding-top: 0; }
  .meta { color: #64748b; font-size: 11px; margin-bottom: 3px; }
  .muted { color: #64748b; font-size: 12px; }
</style></head><body>
  <header>
    <div><h1>TencentDB Memory Hub · Brain 1</h1><div class="meta">Zero-Docker SQLite Engine · ${BRAIN1_CORE_URL}</div></div>
    <span id="status" class="badge">Connecting…</span>
  </header>
  <div class="row">
    <div class="stat"><div class="k">Mode</div><div class="v" id="st-mode">${BRAIN1_MODE}</div></div>
    <div class="stat"><div class="k">Profile</div><div class="v" id="st-prof">${TDAI_ID?.team_name || 'antigravity-swe'}</div></div>
    <div class="stat"><div class="k">L1 Atomic Facts</div><div class="v" id="st-facts">0</div></div>
    <div class="stat"><div class="k">L0 Records</div><div class="v" id="st-msgs">0</div></div>
  </div>
  <div class="bar"><input id="q" placeholder="Search Brain-1 memories (L0 conversations &amp; L1 atomic facts)..." /><button id="go">Search</button><button id="ref" style="background:#334155">Refresh</button></div>
  <div class="card"><h2>L1 Atomic Facts</h2><div id="facts" class="muted">Loading…</div></div>
  <div class="card"><h2>L0 Session Records &amp; Checkpoints</h2><div id="msgs" class="muted">Loading…</div></div>
  <script>
    const QS = ${JSON.stringify(tokQs)};
    const esc = (s) => String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    async function load(query) {
      try {
        const res = await fetch('/api/lite/overview' + QS + (query ? (QS ? '&' : '?') + 'q=' + encodeURIComponent(query) : ''));
        const d = await res.json();
        const st = document.getElementById('status');
        st.textContent = d.health?.ok ? 'Online · ' + (d.health.mode || 'ok') : 'Offline';
        st.className = 'badge' + (d.health?.ok ? '' : ' err');
        const facts = d.facts || []; const msgs = d.messages || [];
        document.getElementById('st-facts').textContent = String(facts.length);
        document.getElementById('st-msgs').textContent = String(msgs.length);
        document.getElementById('facts').innerHTML = facts.length
          ? facts.map(f => '<div class="item"><div class="meta">' + esc(f.id) + ' · ' + esc(f.created_at) + '</div>' + esc(f.content) + '</div>').join('')
          : '<div class="muted">No stored facts yet. Call <code>tdai_store_fact</code> or <code>tdai_checkpoint</code> in chat.</div>';
        document.getElementById('msgs').innerHTML = msgs.length
          ? msgs.map(m => '<div class="item"><div class="meta">' + esc(m.id) + ' · ' + esc(m.created_at) + '</div>' + esc(m.content) + '</div>').join('')
          : '<div class="muted">No L0 session pulses recorded yet.</div>';
      } catch (e) {
        document.getElementById('status').textContent = 'Error: ' + e.message;
        document.getElementById('status').className = 'badge err';
      }
    }
    document.getElementById('go').onclick = () => load(document.getElementById('q').value);
    document.getElementById('ref').onclick = () => load(document.getElementById('q').value);
    document.getElementById('q').addEventListener('keydown', (e) => { if (e.key === 'Enter') load(e.target.value); });
    load('');
  </script>
</body></html>`;
}

const server = createServer(async (req, res) => {
  const urlObj = new URL(req.url || '/', `http://127.0.0.1:${SIDECAR_PORT || 80}`);

  if (urlObj.pathname === '/health' || urlObj.pathname === '/healthz') {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(JSON.stringify({ ok: true, mode: BRAIN1_MODE, upstream: UPSTREAM_ORIGIN }));
    return;
  }

  if (!validateSidecarToken(req, urlObj)) {
    res.writeHead(401, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(JSON.stringify({ error: 'unauthorized' }));
    return;
  }

  const queryTok = urlObj.searchParams.get('token') || urlObj.searchParams.get('_sidecar_token');
  const setCookieHeader =
    queryTok && tokensEqual(queryTok.trim(), UI_TOKEN)
      ? `${COOKIE_NAME}=${encodeURIComponent(UI_TOKEN)}; Path=/; HttpOnly; SameSite=Strict`
      : null;

  if (urlObj.pathname === '/preload.js') {
    const hdrs = { 'Content-Type': 'application/javascript; charset=utf-8', 'Cache-Control': 'no-store' };
    if (setCookieHeader) hdrs['Set-Cookie'] = setCookieHeader;
    res.writeHead(200, hdrs);
    res.end(PRELOAD_JS);
    return;
  }

  // Zero-Docker lite-sqlite mode (or when Docker MemoryPanel isn't installed): serve live Brain-1 Hub directly!
  const useDockerProxy = BRAIN1_MODE === 'docker' && (await ensureUpstreamPanel());
  if (!useDockerProxy) {
    if (urlObj.pathname === '/api/lite/overview') {
      try {
        const q = urlObj.searchParams.get('q') || '';
        const base = {
          team_id: TDAI_ID?.team_id || 'default',
          agent_id: TDAI_ID?.agent_id || 'default',
          user_id: TDAI_ID?.user_id || 'default',
          query: q,
          limit: 30,
        };
        const [health, factsRes, msgsRes] = await Promise.all([
          fetchCoreJson('/health').catch((e) => ({ ok: false, error: String(e.message || e) })),
          fetchCoreJson('/v3/atomic/search', base).catch((e) => {
            console.warn(`[tencentdb-studio] lite atomic search failed: ${e?.message || e}`);
            return { data: { items: [] } };
          }),
          fetchCoreJson('/v3/conversation/search', base).catch((e) => {
            console.warn(`[tencentdb-studio] lite conversation search failed: ${e?.message || e}`);
            return { data: { messages: [] } };
          }),
        ]);
        const out = JSON.stringify({
          ok: true,
          mode: BRAIN1_MODE,
          core: BRAIN1_CORE_URL,
          health,
          facts: factsRes?.data?.items || [],
          messages: msgsRes?.data?.messages || msgsRes?.data?.items || [],
        });
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
        res.end(out);
      } catch (err) {
        res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ ok: false, error: String(err?.message || err) }));
      }
      return;
    }
    const html = renderLiteHubHtml(UI_TOKEN);
    const liteHdrs = { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' };
    if (setCookieHeader) liteHdrs['Set-Cookie'] = setCookieHeader;
    res.writeHead(200, liteHdrs);
    res.end(html);
    return;
  }

  const cleanPath = stripTokenParam(req.url || '/');

  // Root HTML: inject token bridge + verified auto-session into verbatim upstream MemoryPanel index.html
  if (req.method === 'GET' && (cleanPath === '/' || cleanPath === '/index.html')) {
    const autoSession = await resolveAutoSession();
    proxyRequest(req, res, '/', (buf, hdrs) => {
      hdrs['content-type'] = 'text/html; charset=utf-8';
      if (setCookieHeader) hdrs['set-cookie'] = setCookieHeader;
      let html = buf.toString('utf-8');
      html = rewriteHtmlAssets(html, UI_TOKEN);
      const bridge = buildHeadBridge(UI_TOKEN, autoSession);
      html = html.includes('</head>') ? html.replace('</head>', `${bridge}\n</head>`) : bridge + html;
      return html;
    });
    return;
  }

  // Rewrite Vite dynamic chunk URLs inside upstream JS assets so lazy KnowledgeGraph chunk carries ?token=
  if (req.method === 'GET' && cleanPath.startsWith('/assets/') && cleanPath.endsWith('.js')) {
    proxyRequest(req, res, cleanPath, (buf) => rewriteJsDynamicChunks(buf.toString('utf-8'), UI_TOKEN));
    return;
  }

  proxyRequest(req, res, cleanPath);
});

server.listen(SIDECAR_PORT, BIND_HOST, () => {
  const addr = server.address();
  console.log(`[sidecar] listening on ${BIND_HOST}:${typeof addr === 'object' && addr ? addr.port : SIDECAR_PORT}`);
  console.log(`[tencentdb-memory-hub] verbatim reverse-proxy -> ${UPSTREAM_ORIGIN}`);
});

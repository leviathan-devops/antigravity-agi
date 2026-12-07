/**
 * Verbatim Upstream Reverse-Proxy Sidecar for TencentDB Agent Memory (`MemoryPanel` / Memory Hub).
 *
 * ZERO custom UI wrapper. Proxies 100% of the real upstream TencentDB MemoryPanel web app
 * (`~/TencentDB-Agent-Memory/MemoryPanel`, Hono :8125 + React 18 + tea-component +
 * Sigma/Graphology KnowledgeGraph) directly into Antigravity's sidecar iframe (DeepMind mujoco_studio pattern).
 */
import { spawn } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { createServer, request as httpRequest } from 'node:http';
import { homedir } from 'node:os';
import { join } from 'node:path';

const BIND_HOST = '127.0.0.1';
const SIDECAR_PORT = Number(process.env.ANTIGRAVITY_SIDECAR_WEB_PORT || 0);
const UI_TOKEN = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';

const UPSTREAM_HOST = '127.0.0.1';
const UPSTREAM_PORT = Number(process.env.TDAI_MEMORY_PANEL_PORT || 8125);
const UPSTREAM_ORIGIN = `http://${UPSTREAM_HOST}:${UPSTREAM_PORT}`;
const PANEL_DIR = '~/TencentDB-Agent-Memory/MemoryPanel';
const ADMIN_KEY_FILE = '~/TencentDB-Agent-Memory/deploy/global-images/.admin-key';
const PRELOAD_PATH = join(homedir(), '.gemini', 'antigravity', 'lib', 'node_modules', 'sidecar_sdk', 'preload.js');
const PRELOAD_JS = existsSync(PRELOAD_PATH) ? readFileSync(PRELOAD_PATH, 'utf-8') : '';

const PROXY_KEY_SENTINEL = '__SIDECAR_MANAGED_KEY__';
let cachedUserSession = null;
let upstreamBootPromise = null;

function readAdminKey() {
  try {
    return readFileSync(ADMIN_KEY_FILE, 'utf-8').trim();
  } catch {
    return '';
  }
}

async function isUpstreamAlive() {
  try {
    const res = await fetch(`${UPSTREAM_ORIGIN}/health`, { signal: AbortSignal.timeout(1200) });
    return res.ok;
  } catch {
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
  } catch {
    // non-fatal; user can still log in manually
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
  } catch (_) {}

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
    } catch (_) {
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
    try { if (tok) this.setRequestHeader('X-Sidecar-Token', tok); } catch (_) {}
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

function validateSidecarToken(req, urlObj) {
  if (!UI_TOKEN) return true;
  if (req.method === 'GET' || req.method === 'HEAD' || req.method === 'OPTIONS') return true;
  const provided = req.headers['x-sidecar-token'] || urlObj.searchParams.get('token');
  return provided === UI_TOKEN;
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
    if (realKey) fwdHeaders['x-tdai-user-key'] = realKey;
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

const server = createServer(async (req, res) => {
  const urlObj = new URL(req.url || '/', `http://127.0.0.1:${SIDECAR_PORT || 80}`);

  if (urlObj.pathname === '/preload.js') {
    res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(PRELOAD_JS);
    return;
  }

  if (!validateSidecarToken(req, urlObj)) {
    res.writeHead(401, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ error: 'unauthorized' }));
    return;
  }

  const alive = await ensureUpstreamPanel();
  if (!alive) {
    res.writeHead(503, { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(`TencentDB MemoryPanel not running at ${UPSTREAM_ORIGIN}. Build ${PANEL_DIR} first.`);
    return;
  }

  const cleanPath = stripTokenParam(req.url || '/');

  // Root HTML: inject token bridge + verified auto-session into verbatim upstream MemoryPanel index.html
  if (req.method === 'GET' && (cleanPath === '/' || cleanPath === '/index.html')) {
    const autoSession = await resolveAutoSession();
    proxyRequest(req, res, '/', (buf, hdrs) => {
      hdrs['content-type'] = 'text/html; charset=utf-8';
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

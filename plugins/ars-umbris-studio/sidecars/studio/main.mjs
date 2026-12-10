import fs from 'node:fs';
import fsp from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  DaemonSupervisor,
  EngineConnections,
  McpSupervisor,
  ViewStateStore,
  addMember,
  artifactPath,
  createWorkspace,
  declarePeer,
  deleteProfile,
  discoverClosure,
  discoverWorkspaceTemplates,
  engineConfigDir,
  ensurePathsFile,
  hostConfigDir,
  injectManifest,
  inspectGate,
  launchAgent,
  listAdapters,
  listCompositions,
  listDormant,
  listProfiles,
  listWorkspaces,
  loadToolPaths,
  locateMembers,
  materializeWorkspace,
  missingLocations,
  readTerminalPreferences,
  removeMember,
  resumeSelection,
  retentionConfig,
  retentionPreview,
  retireSession,
  saveProfile,
  saveTerminalPreferences,
  saveToolPaths,
  scaffoldEntry,
  scaffoldRegistry,
  scanFor,
  selectAdapter,
  setMemberDisabled,
  setMemberRole,
  setRetentionWindow,
  skillManifest,
  touchComposition,
  touchWorkspace,
} from './lib/au-host-upstream-main.mjs';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

function _resolveDataRoot() {
  if (process.env.AGY_DATA_ROOT) return process.env.AGY_DATA_ROOT;
  try {
    const cfgp = path.join(os.homedir(), '.antigravity-agi', 'config.json');
    if (fs.existsSync(cfgp)) {
      const cfg = JSON.parse(fs.readFileSync(cfgp, 'utf-8'));
      if (cfg?.data_root) return String(cfg.data_root);
    }
  } catch {}
  return path.join(os.homedir(), '.antigravity-agi', 'data');
}

const _DATA_ROOT = _resolveDataRoot();
const UPSTREAM_APP_DIR = process.env.AU_HOST_APP_DIR || path.join(os.homedir(), 'arsumbris', 'au-host', 'app');
const RENDERER_DIR = path.join(UPSTREAM_APP_DIR, 'out', 'renderer');
const SHARED_DEPS_DIR = path.join(UPSTREAM_APP_DIR, 'shared-deps', 'dist');
const SHIM_PATH = path.join(__dirname, 'lib', 'window_main_shim.js');

const UI_TOKEN = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';
const INITIAL_ENTRY = process.env.AU_ENTRY || path.join(_DATA_ROOT, 'knowledge-graphs');
const AU_MAILBOX_DIR = path.join(_DATA_ROOT, 'au-mailbox');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.htm': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.map': 'application/json; charset=utf-8',
  '.pdf': 'application/pdf',
  '.wasm': 'application/wasm',
};

// Real upstream au-host main-process singletons
const supervisor = new DaemonSupervisor();
const mcp = new McpSupervisor();
const viewState = new ViewStateStore();
const connections = new EngineConnections();

// Registered projection directories (mirrors app/src/main/projection-sources.ts)
const projectionSources = new Map();

async function registerProjectionSource(key, directory) {
  const real = await fsp.realpath(directory);
  const stat = await fsp.stat(real);
  if (!stat.isDirectory()) throw new Error(`projection source is not a directory: ${directory}`);
  projectionSources.set(String(key).toLowerCase(), real);
}

function unregisterProjectionSource(key) {
  projectionSources.delete(String(key).toLowerCase());
}

async function resolveProjectionSource(key, root, entry) {
  const packageRoot = await fsp.realpath(root);
  const file = path.resolve(packageRoot, entry);
  const subpath = path.relative(packageRoot, file);
  if (path.isAbsolute(subpath) || subpath.startsWith('..')) {
    throw new Error('Projection entry escapes its package');
  }
  const safeKey = String(key).toLowerCase();
  await registerProjectionSource(safeKey, packageRoot);
  return `/_au/projection/${safeKey}`;
}

// Registered assets (mirrors app/src/main/asset-sources.ts)
const assetsByToken = new Map();
const assetTokensByPath = new Map();
let assetSeq = 0;

async function registerAsset(absPath) {
  let real;
  try {
    real = await fsp.realpath(absPath);
    const stat = await fsp.stat(real);
    if (!stat.isFile()) return null;
  } catch {
    return null;
  }
  const existing = assetTokensByPath.get(real);
  if (existing) return existing;
  const tok = `a${assetSeq++}`;
  assetsByToken.set(tok, real);
  assetTokensByPath.set(real, tok);
  return tok;
}

// SSE client management + per-client subscription/watcher tracking
const sseClients = new Map(); // clientId -> Set<ServerResponse>
const subscriptionsByClient = new Map(); // clientId -> Map<token, detachFn>
const readyWatchersByClient = new Map(); // clientId -> Map<token, { token, entryPath }>

function sendSseToClient(clientId, channel, payload) {
  const set = sseClients.get(clientId);
  if (!set || !set.size) return;
  const frame = `data: ${JSON.stringify({ channel, payload })}\n\n`;
  for (const res of set) {
    try {
      res.write(frame);
    } catch {}
  }
}

function broadcastSse(channel, payload, excludeClientId = null) {
  const frame = `data: ${JSON.stringify({ channel, payload })}\n\n`;
  for (const [cid, set] of sseClients.entries()) {
    if (excludeClientId && cid === excludeClientId) continue;
    for (const res of set) {
      try {
        res.write(frame);
      } catch {}
    }
  }
}

function cleanupClient(clientId) {
  const subs = subscriptionsByClient.get(clientId);
  if (subs) {
    for (const detach of subs.values()) {
      try { detach(); } catch {}
    }
    subscriptionsByClient.delete(clientId);
  }
  const watchers = readyWatchersByClient.get(clientId);
  if (watchers) {
    for (const w of watchers.values()) {
      try { connections.releaseEntry(w.entryPath); } catch {}
    }
    readyWatchersByClient.delete(clientId);
  }
}

supervisor.onLog = (line) => broadcastSse('daemon:log', line);
supervisor.onExit = (code, entryPath) => broadcastSse('daemon:exit', { code, entryPath });
mcp.onLog = (line) => broadcastSse('mcp:log', line);
mcp.onExit = (code) => broadcastSse('mcp:exit', code);
connections.onReadyChange = (entryPath, ready) => {
  for (const [cid, watchers] of readyWatchersByClient.entries()) {
    for (const w of watchers.values()) {
      if (w.entryPath === entryPath) {
        sendSseToClient(cid, 'engine:ready-change', { token: w.token, ready });
      }
    }
  }
};

// Helpers for adapter selection (mirrors app/src/main/index.ts)
async function resolveAdapterSafe(workspace, adapter) {
  try {
    return await selectAdapter(await connections.wireReader(workspace), adapter);
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : String(err) };
  }
}

const templatePaths = { hostConfig: hostConfigDir(), engineConfig: engineConfigDir() };

async function handleRpc(clientId, method, args = []) {
  switch (method) {
    case 'app:initial-entry': return INITIAL_ENTRY;
    case 'daemon:status': return supervisor.status(args[0]);
    case 'daemon:start': {
      const st = await supervisor.status(args[0]);
      if (st && st.running) return { ok: true };
      return supervisor.start(args[0]);
    }
    case 'daemon:stop': return supervisor.stop(args[0]);

    case 'hostbridge:start': return { ok: true, socket: null };
    case 'hostbridge:stop': return undefined;
    case 'hostbridge:command-reply': return undefined;

    case 'mcp:status': return mcp.status(args[0]);
    case 'mcp:start': {
      const { paths } = loadToolPaths();
      if (!paths.auMcp) return { ok: false, error: 'au-mcp CLI path is not set in paths.yaml' };
      return mcp.start({ node: paths.node, nodeArgs: paths.nodeArgs, cliPath: paths.auMcp, workspace: args[0] });
    }
    case 'mcp:stop': return mcp.stop(args[0]);
    case 'mcp:skill-manifest': {
      const sel = await resolveAdapterSafe(args[0], args[1]);
      if (!sel.ok) return { skills: [], skipped: [] };
      return skillManifest(args[0], sel.adapter, (line) => sendSseToClient(clientId, 'mcp:log', line));
    }
    case 'mcp:inject-manifest': {
      const sel = await resolveAdapterSafe(args[0], args[1]);
      if (!sel.ok) return { injects: [], skipped: [] };
      return injectManifest(args[0], sel.adapter, (line) => sendSseToClient(clientId, 'mcp:log', line));
    }
    case 'mcp:list-adapters': {
      try {
        return await listAdapters(await connections.wireReader(args[0]));
      } catch {
        return [];
      }
    }
    case 'mcp:launch': {
      const [workspace, opts] = args;
      let launchOptions = opts || {};
      let adapter = launchOptions.adapter;
      if (launchOptions.resumeSession !== undefined) {
        const result = await listDormant(workspace);
        if (!result.ok) return result;
        try {
          const selected = resumeSelection(result.sessions, launchOptions.resumeSession);
          adapter = selected.adapter;
          launchOptions = selected.options;
        } catch (error) {
          return { ok: false, error: error instanceof Error ? error.message : String(error) };
        }
      }
      const sel = await resolveAdapterSafe(workspace, adapter);
      if (!sel.ok) return { ok: false, error: sel.error };
      return launchAgent(workspace, launchOptions, sel.adapter, (line) => sendSseToClient(clientId, 'mcp:log', line));
    }
    case 'mcp:list-dormant': return listDormant(args[0]);
    case 'mcp:retention-preview': return retentionPreview(args[0], args[1]);
    case 'mcp:retention-config': return retentionConfig(args[0]);
    case 'mcp:set-retention-window': return setRetentionWindow(args[0], args[1]);
    case 'mcp:retire-session': return retireSession(args[0], args[1]);
    case 'mcp:save-profile': return saveProfile(connections, args[0], args[1], args[2]);
    case 'mcp:list-profiles': return listProfiles(connections, args[0]);
    case 'mcp:delete-profile': return deleteProfile(connections, args[0], args[1], args[2]);
    case 'mcp:tool-paths': return loadToolPaths();
    case 'mcp:save-tool-paths': return saveToolPaths(args[0]);
    case 'mcp:path-exists': {
      const p = args[0];
      if (!p || !String(p).trim()) return false;
      try { fs.accessSync(p); return true; } catch { return false; }
    }
    case 'mcp:open-paths-file': return ensurePathsFile();

    case 'workspace:add-member': return addMember(args[0], args[1]);
    case 'workspace:remove-member': return removeMember(args[0], args[1]);
    case 'workspace:set-member-role': return setMemberRole(args[0], args[1], args[2]);
    case 'workspace:set-member-disabled': return setMemberDisabled(args[0], args[1], args[2]);
    case 'workspace:declare-peer': return declarePeer(args[0], args[1], args[2], args[3]);
    case 'workspace:scaffold-registry': return scaffoldRegistry(args[0], args[1], args[2]);

    case 'recents:list-workspaces': return listWorkspaces();
    case 'recents:touch-workspace': return touchWorkspace(args[0]);
    case 'recents:list-compositions': return listCompositions(args[0]);
    case 'recents:touch-composition': return touchComposition(args[0], args[1]);

    case 'viewstate:load': return viewState.loadComposition(args[0]);
    case 'viewstate:load-node': return viewState.loadNode(args[0], args[1]);
    case 'viewstate:set': viewState.set(args[0], args[1], args[2], args[3]); return true;
    case 'viewstate:prune': viewState.prune(args[0], args[1]); return true;
    case 'viewstate:drop': viewState.drop(args[0]); return true;

    case 'theme:changed': broadcastSse('theme:apply', args[0], clientId); return true;

    case 'engine:read': return connections.read(args[0], args[1]);
    case 'engine:register': return connections.register(args[0], args[1], args[2], args[3]);
    case 'engine:device-config': return connections.readDeviceConfig(args[0]);
    case 'engine:subscribe': {
      const [token, entryPath, request] = args;
      const detach = await connections.subscribe(entryPath, request, (subscriptionEvent) => {
        sendSseToClient(clientId, 'engine:subscription-event', { token, event: subscriptionEvent });
      });
      let subs = subscriptionsByClient.get(clientId);
      if (!subs) {
        subs = new Map();
        subscriptionsByClient.set(clientId, subs);
      }
      subs.set(token, detach);
      return { ok: true };
    }
    case 'engine:unsubscribe': {
      const token = args[0];
      const subs = subscriptionsByClient.get(clientId);
      if (subs && subs.has(token)) {
        try { subs.get(token)(); } catch {}
        subs.delete(token);
      }
      return { ok: true };
    }
    case 'engine:watch-ready': {
      const [token, entryPath] = args;
      let watchers = readyWatchersByClient.get(clientId);
      if (!watchers) {
        watchers = new Map();
        readyWatchersByClient.set(clientId, watchers);
      }
      if (!watchers.has(token)) connections.retainEntry(entryPath);
      watchers.set(token, { token, entryPath });
      const ready = connections.watchReady(entryPath);
      sendSseToClient(clientId, 'engine:ready-change', { token, ready });
      return { ready };
    }
    case 'engine:unwatch-ready': {
      const token = args[0];
      const watchers = readyWatchersByClient.get(clientId);
      if (watchers && watchers.has(token)) {
        const w = watchers.get(token);
        watchers.delete(token);
        connections.releaseEntry(w.entryPath);
      }
      return { ok: true };
    }

    case 'projection:development': return false;
    case 'projection:register-source': return registerProjectionSource(args[0], args[1]);
    case 'projection:unregister-source': return unregisterProjectionSource(args[0]);
    case 'projection:resolve-source': return resolveProjectionSource(args[0], args[1], args[2]);
    case 'projection:watch-build': return undefined;

    case 'files:read': return connections.readFile(args[0], args[1]);
    case 'files:write': return connections.writeFile(args[0], args[1], args[2], args[3]);
    case 'files:exists': return connections.fileExists(args[0], args[1]);
    case 'files:delete': return connections.deleteFile(args[0], args[1], args[2]);
    case 'files:rename': return connections.rename(args[0], args[1], args[2]);

    case 'assets:url': {
      const [entryPath, fileRef] = args;
      const target = String(fileRef || '').replace(/^\[\[(.*)\]\]$/, '$1').trim();
      if (!target) return null;
      const abs = await connections.resolveTarget(entryPath, target);
      if (!abs) return null;
      const tok = await registerAsset(abs);
      if (tok === null) return null;
      return /\.html?$/i.test(abs) ? `/_au/artifact/${tok}/index.html` : `/_au/asset/${tok}`;
    }

    case 'scope:setIgnores': return connections.setIgnores(args[0], args[1], args[2]);

    case 'gate:workspace-templates': return discoverWorkspaceTemplates(templatePaths);
    case 'gate:materialize-workspace': {
      const result = materializeWorkspace(templatePaths, args[0]);
      if (result.ok && result.entryPath) touchWorkspace({ root: result.entryPath });
      return result;
    }
    case 'gate:inspect': return inspectGate(args[0]);
    case 'gate:discover-closure': return discoverClosure(args[0]);
    case 'gate:scan-for': return scanFor(args[0], args[1]);
    case 'gate:missing-locations': return missingLocations(args[0]);
    case 'gate:locate-members': return locateMembers(args[0]);
    case 'gate:scaffold-entry': return scaffoldEntry(args[0], args[1]);
    case 'gate:create-workspace': return createWorkspace(args[0], args[1], args[2]);

    case 'terminal:preferences': return readTerminalPreferences();
    case 'terminal:save-preferences': {
      const next = saveTerminalPreferences(args[0]);
      broadcastSse('terminal:preferences-changed', next);
      return next;
    }

    default:
      throw new Error(`Unsupported au-host RPC method: ${method}`);
  }
}

// In-flight gateway-token transport rewrites (never mutates upstream files on disk)
function appendTokenToUrl(raw, tok) {
  if (!tok || raw.includes('token=')) return raw;
  return raw.includes('?') ? `${raw}&token=${encodeURIComponent(tok)}` : `${raw}?token=${encodeURIComponent(tok)}`;
}

function rewriteJsForGatewayToken(source, tok, isAppBundle = false) {
  if (!tok) return source;
  const enc = encodeURIComponent(tok);
  let out = source.replace(
    /((?:from|import)\s*["'])(\.\.?\/[^"'?]+\.(?:js|mjs))(["'])/g,
    `$1$2?token=${enc}$3`,
  );
  out = out.replace(
    /(import\(\s*["'])(\.\.?\/[^"'?]+\.(?:js|mjs))(["']\s*\))/g,
    `$1$2?token=${enc}$3`,
  );
  if (isAppBundle) {
    // Ensure dynamic projection entry imports carry gateway ?token=
    out = out.replace(
      'const entryUrl = new URL(entry, `${baseUrl}/`).toString();',
      'const entryUrl = (() => { const u = new URL(entry, `${baseUrl}/`); if (window.__AU_TOKEN__ && !u.searchParams.has("token")) u.searchParams.set("token", window.__AU_TOKEN__); return u.toString(); })();',
    );
  }
  return out;
}

function rewriteCssForGatewayToken(source, tok) {
  if (!tok) return source;
  const enc = encodeURIComponent(tok);
  return source.replace(
    /url\((['"]?)(\.\.?\/[^)'"?]+)\1\)/g,
    `url($1$2?token=${enc}$1)`,
  );
}

function renderVerbatimIndexHtml(tok) {
  let html = fs.readFileSync(path.join(RENDERER_DIR, 'index.html'), 'utf8');
  const enc = tok ? encodeURIComponent(tok) : '';

  // 1. Rewrite Electron au-shared://dep/v0.0.0/<file> importmap entries to /_au/shared/<file>?token=
  html = html.replace(
    /"au-shared:\/\/dep\/v[^/]+\/([^"]+)"/g,
    (_m, file) => `"${appendTokenToUrl(`/_au/shared/${file}`, tok)}"`,
  );

  // 2. Append ?token= to verbatim ./assets/* references
  if (tok) {
    html = html.replace(
      /(src|href)="(\.\/assets\/[^"?]+)"/g,
      `$1="$2?token=${enc}"`,
    );
  }

  // 3. Inject sidecar preload + window.main transport shim BEFORE importmap and renderer module
  const tokenScript = `<script>window.__AU_TOKEN__=${JSON.stringify(tok)};</script>`;
  const preloadTag = `<script src="${appendTokenToUrl('/preload.js', tok)}"></script>`;
  const shimTag = `<script src="${appendTokenToUrl('/_au/window-main-shim.js', tok)}"></script>`;
  html = html.replace('<script type="importmap">', `${tokenScript}\n    ${preloadTag}\n    ${shimTag}\n    <script type="importmap">`);
  return html;
}

async function readBody(req) {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  return Buffer.concat(chunks).toString('utf8');
}

async function serveContainedFile(res, baseDir, relPath, tok, options = {}) {
  const realBase = await fsp.realpath(baseDir);
  const cleanRel = decodeURIComponent(relPath).replace(/^\/+/, '');
  const requested = path.normalize(path.join(realBase, cleanRel));
  if (requested !== realBase && !requested.startsWith(realBase + path.sep)) {
    res.writeHead(403, { 'Content-Type': 'text/plain' });
    res.end('Forbidden');
    return;
  }
  let realFile;
  try {
    realFile = await fsp.realpath(requested);
  } catch {
    res.writeHead(404, { 'Content-Type': 'text/plain' });
    res.end('Not found');
    return;
  }
  if (realFile !== realBase && !realFile.startsWith(realBase + path.sep)) {
    res.writeHead(403, { 'Content-Type': 'text/plain' });
    res.end('Forbidden');
    return;
  }
  const ext = path.extname(realFile).toLowerCase();
  const mime = MIME[ext] || 'application/octet-stream';
  if (ext === '.js' || ext === '.mjs') {
    const raw = await fsp.readFile(realFile, 'utf8');
    const isApp = options.isRendererAsset && path.basename(realFile).startsWith('app-');
    const rewritten = rewriteJsForGatewayToken(raw, tok, isApp);
    res.writeHead(200, { 'Content-Type': mime, 'Cache-Control': 'no-store' });
    res.end(rewritten);
    return;
  }
  if (ext === '.css') {
    const raw = await fsp.readFile(realFile, 'utf8');
    const rewritten = rewriteCssForGatewayToken(raw, tok);
    res.writeHead(200, { 'Content-Type': mime, 'Cache-Control': 'no-store' });
    res.end(rewritten);
    return;
  }
  const buf = await fsp.readFile(realFile);
  res.writeHead(200, { 'Content-Type': mime, 'Cache-Control': 'public, max-age=60' });
  res.end(buf);
}

const PRELOAD_PATH = path.join(os.homedir(), '.gemini', 'antigravity', 'lib', 'node_modules', 'sidecar_sdk', 'preload.js');
const preloadScript = fs.existsSync(PRELOAD_PATH) ? fs.readFileSync(PRELOAD_PATH, 'utf8') : '';

const httpServer = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url || '/', 'http://127.0.0.1');
    const pathname = url.pathname;
    const reqTok = url.searchParams.get('token') || UI_TOKEN;

    if (pathname === '/healthz' || pathname === '/health') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true, mode: 'upstream-verbatim', upstream: UPSTREAM_APP_DIR }));
      return;
    }

    if (pathname === '/preload.js') {
      res.writeHead(200, { 'Content-Type': 'text/javascript; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(preloadScript || '');
      return;
    }

    if (pathname === '/_au/window-main-shim.js') {
      const code = await fsp.readFile(SHIM_PATH, 'utf8');
      res.writeHead(200, { 'Content-Type': 'text/javascript; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(code);
      return;
    }

    if (pathname === '/_au/events' && req.method === 'GET') {
      const clientId = url.searchParams.get('clientId') || 'default';
      const MAX_TOTAL_SSE = 2;
      if (!globalThis.__auSseFifo) globalThis.__auSseFifo = [];
      const fifo = globalThis.__auSseFifo;
      while (fifo.length >= MAX_TOTAL_SSE) {
        const oldest = fifo.shift();
        if (oldest) { try { oldest.close(); } catch {} }
      }
      res.writeHead(200, {
        'Content-Type': 'text/event-stream; charset=utf-8',
        'Cache-Control': 'no-cache, no-transform',
        Connection: 'keep-alive',
      });
      res.write(': connected\n\n');
      let set = sseClients.get(clientId);
      if (!set) {
        set = new Set();
        sseClients.set(clientId, set);
      }
      set.add(res);
      let closed = false;
      const keepAlive = setInterval(() => {
        if (closed || res.writableEnded || res.destroyed) return;
        try { res.write(': ping\n\n'); } catch { closeStream(); }
      }, 20000);
      const entry = { close: () => closeStream() };
      function closeStream() {
        if (closed) return;
        closed = true;
        clearInterval(keepAlive);
        const idx = fifo.indexOf(entry);
        if (idx >= 0) fifo.splice(idx, 1);
        set.delete(res);
        if (set.size === 0) {
          sseClients.delete(clientId);
          cleanupClient(clientId);
        }
        try { if (!res.writableEnded) res.end(); } catch {}
      }
      fifo.push(entry);
      req.on('close', closeStream);
      res.on('close', closeStream);
      return;
    }

    if (pathname === '/_au/rpc' && req.method === 'POST') {
      const clientId = String(req.headers['x-au-client-id'] || 'default');
      const rawBody = await readBody(req);
      let payload;
      try {
        payload = JSON.parse(rawBody || '{}');
      } catch {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'Invalid JSON RPC body' }));
        return;
      }
      try {
        const result = await handleRpc(clientId, payload.method, payload.args || []);
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ result: result === undefined ? null : result }));
      } catch (err) {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ error: err instanceof Error ? err.message : String(err) }));
      }
      return;
    }

    if (pathname.startsWith('/_au/shared/')) {
      const rel = pathname.slice('/_au/shared/'.length).replace(/^v[^/]+\//, '');
      await serveContainedFile(res, SHARED_DEPS_DIR, rel, reqTok);
      return;
    }

    if (pathname.startsWith('/_au/projection/')) {
      const rest = pathname.slice('/_au/projection/'.length);
      const slash = rest.indexOf('/');
      if (slash < 0) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end('Projection path missing');
        return;
      }
      const key = rest.slice(0, slash).toLowerCase();
      const rel = rest.slice(slash + 1);
      const dir = projectionSources.get(key);
      if (!dir) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end(`No projection source registered as '${key}'`);
        return;
      }
      await serveContainedFile(res, dir, rel, reqTok);
      return;
    }

    if (pathname.startsWith('/_au/asset/')) {
      const tokKey = pathname.slice('/_au/asset/'.length);
      const real = assetsByToken.get(tokKey);
      if (!real) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end('Unknown asset');
        return;
      }
      const buf = await fsp.readFile(real);
      const mime = MIME[path.extname(real).toLowerCase()] || 'application/octet-stream';
      res.writeHead(200, { 'Content-Type': mime, 'Cache-Control': 'no-cache' });
      res.end(buf);
      return;
    }

    if (pathname.startsWith('/_au/artifact/')) {
      const rest = pathname.slice('/_au/artifact/'.length);
      const slash = rest.indexOf('/');
      const tokKey = slash < 0 ? rest : rest.slice(0, slash);
      const subPath = slash < 0 ? '/index.html' : rest.slice(slash);
      const entry = assetsByToken.get(tokKey);
      if (!entry || !/\.html?$/i.test(entry)) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end('Unknown artifact');
        return;
      }
      const target = await artifactPath(entry, subPath);
      if (!target) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end('Not found');
        return;
      }
      const buf = await fsp.readFile(target);
      const mime = MIME[path.extname(target).toLowerCase()] || 'application/octet-stream';
      res.writeHead(200, {
        'Content-Type': mime,
        'Cache-Control': 'no-cache',
        'X-Content-Type-Options': 'nosniff',
      });
      res.end(buf);
      return;
    }

    if (pathname === '/' || pathname === '/index.html') {
      const rendererIndex = path.join(RENDERER_DIR, 'index.html');
      if (fs.existsSync(rendererIndex)) {
        const html = renderVerbatimIndexHtml(reqTok);
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
        res.end(html);
        return;
      }
      // Clean built-in Brain-2 Ars Umbris Canonical Knowledge Studio UI when external au-host renderer is not installed
      const graphs = [];
      try {
        if (fs.existsSync(INITIAL_ENTRY)) {
          for (const ent of fs.readdirSync(INITIAL_ENTRY, { withFileTypes: true })) {
            if (ent.isDirectory() && !ent.name.startsWith('.')) graphs.push(ent.name);
          }
        }
      } catch {}
      const proposals = [];
      try {
        if (fs.existsSync(AU_MAILBOX_DIR)) {
          for (const ent of fs.readdirSync(AU_MAILBOX_DIR)) {
            if (!ent.startsWith('.')) proposals.push(ent);
          }
        }
      } catch {}
      const preloadSrc = reqTok ? `/preload.js?token=${encodeURIComponent(reqTok)}` : '/preload.js';
      const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
      const graphItems = graphs.length
        ? graphs.map((g) => `<li class="pill">${esc(g)}</li>`).join('')
        : '<li class="muted">No canonical knowledge graphs created yet — initialize your first domain graph under <code>knowledge-graphs/&lt;slug&gt;/</code> or call <code>au_propose_append</code>.</li>';
      const propItems = proposals.length
        ? proposals.map((p) => `<li class="pill">${esc(p)}</li>`).join('')
        : '<li class="muted">Proposal mailbox empty (0 pending proposals).</li>';
      const fallbackHtml = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Ars Umbris Studio · Brain 2</title>
<script src="${preloadSrc}"></script>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; background: #0b1120; color: #e2e8f0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; padding: 20px; }
  h1 { margin: 0 0 6px; font-size: 18px; color: #a78bfa; }
  .sub { color: #94a3b8; font-size: 12px; margin-bottom: 18px; }
  .card { background: #0f172a; border: 1px solid #1e293b; border-radius: 10px; padding: 14px 16px; margin-bottom: 14px; }
  .card h2 { margin: 0 0 8px; font-size: 13px; color: #cbd5e1; text-transform: uppercase; letter-spacing: 0.05em; }
  ul { list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 8px; }
  .pill { background: #1e1b4b; border: 1px solid #4338ca; color: #c4b5fd; border-radius: 999px; padding: 4px 10px; font-size: 12px; }
  .muted { color: #64748b; font-size: 12px; }
  code { background: #1e293b; color: #38bdf8; padding: 1px 5px; border-radius: 4px; font-size: 11px; }
  .badge { display: inline-block; background: #064e3b; color: #6ee7b7; border: 1px solid #047857; border-radius: 999px; padding: 2px 8px; font-size: 11px; margin-left: 8px; }
</style></head><body>
  <h1>Ars Umbris Canonical Knowledge Studio <span class="badge">Brain 2 · Ready</span></h1>
  <div class="sub">Isolated canonical belief &amp; episode library · Root: <code>${esc(INITIAL_ENTRY)}</code></div>
  <div class="card"><h2>Canonical Graphs (${graphs.length})</h2><ul>${graphItems}</ul></div>
  <div class="card"><h2>Proposal Mailbox (${proposals.length})</h2><ul>${propItems}</ul></div>
  <div class="card"><h2>MCP Verbs Ready</h2><div class="muted">Use <code>au_list_graphs</code>, <code>au_overview</code>, <code>au_search</code>, <code>au_read_card</code>, <code>au_neighbors</code>, and <code>au_propose_append</code> directly in Antigravity chat.</div></div>
</body></html>`;
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(fallbackHtml);
      return;
    }

    if (pathname.startsWith('/assets/')) {
      const rel = pathname.slice('/assets/'.length);
      await serveContainedFile(res, path.join(RENDERER_DIR, 'assets'), rel, reqTok, { isRendererAsset: true });
      return;
    }

    // Fallback to verbatim renderer dir for any other static asset
    await serveContainedFile(res, RENDERER_DIR, pathname.replace(/^\/+/, ''), reqTok);
  } catch (err) {
    console.error('[ars-umbris-studio au-host error]', err);
    if (!res.headersSent) {
      res.writeHead(500, { 'Content-Type': 'text/plain' });
      res.end(err instanceof Error ? err.message : String(err));
    }
  }
});

const SIDECAR_PORT = Number(process.env.ANTIGRAVITY_SIDECAR_WEB_PORT || 0);
httpServer.listen(SIDECAR_PORT, '127.0.0.1', () => {
  const addr = httpServer.address();
  const port = typeof addr === 'object' && addr ? addr.port : SIDECAR_PORT;
  console.log(`[sidecar] listening on http://127.0.0.1:${port}`);
});

function shutdown() {
  try { connections.dispose(); } catch {}
  try { mcp.dispose(); } catch {}
  try { supervisor.dispose(); } catch {}
  try { viewState.dispose(); } catch {}
  try { httpServer.close(); } catch {}
  process.exit(0);
}
process.on('SIGTERM', shutdown);
process.on('SIGINT', shutdown);

/**
 * Graphify Codebase Studio Sidecar — Plane 5 (Multi-Snapshot Structural Codebase Graph)
 *
 * Mounts Graphify's verbatim native interactive HTML viewers (`graph.html`,
 * `callflow.html`, `GRAPH_TREE.html`, `GRAPH_REPORT.md`) across all per-project
 * snapshots under Workspace/CODEBASE_GRAPHS/<project>/<snapshot>/, plus:
 *   - On-demand detached-worktree commit snapshot builder (zero working-tree mutation)
 *   - Graph-vs-Graph AST diff cross-referenced with Semantica SEALED decisions
 *   - Pure-Node RFC 6455 `/__agy/ws` + VisibilityGuardedES (ZERO SSE connection leaks!)
 */
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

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

const CODEBASE_GRAPHS_ROOT =
  process.env.AGY_CODEBASE_GRAPHS_ROOT ||
  join(_resolveDataRoot(), 'codebase-graphs');
const CTL_BIN = join(homedir(), '.local', 'bin', 'graphify_snapshot_ctl.py');
const PRELOAD_PATH = join(homedir(), '.gemini', 'antigravity', 'lib', 'node_modules', 'sidecar_sdk', 'preload.js');
const PRELOAD_JS = existsSync(PRELOAD_PATH) ? readFileSync(PRELOAD_PATH, 'utf-8') : '';

const SLUG_RE = /^[a-z0-9][a-z0-9_.-]{0,63}$/i;
/** @type {Set<import('node:net').Socket>} */
const agyWsClients = new Set();

async function runCtl(args, timeoutMs = 120_000) {
  const { stdout } = await execFileAsync('python3', [CTL_BIN, ...args], {
    timeout: timeoutMs,
    maxBuffer: 16 * 1024 * 1024,
  });
  return JSON.parse(stdout);
}

function validateSidecarToken(req, urlObj) {
  if (!UI_TOKEN) return true;
  if (req.method === 'GET' || req.method === 'HEAD' || req.method === 'OPTIONS') return true;
  const provided = req.headers['x-sidecar-token'] || urlObj.searchParams.get('token');
  return provided === UI_TOKEN;
}

function readBody(req) {
  return new Promise((resolveBody, reject) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      try {
        const raw = Buffer.concat(chunks).toString('utf-8').trim();
        resolveBody(raw ? JSON.parse(raw) : {});
      } catch (err) {
        reject(err);
      }
    });
    req.on('error', reject);
  });
}

function sendJson(res, status, obj) {
  const buf = Buffer.from(JSON.stringify(obj), 'utf-8');
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': String(buf.length),
    'Cache-Control': 'no-store',
  });
  res.end(buf);
}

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
  sendWsText(socket, JSON.stringify({ type: 'hello', bridge: 'graphify-studio-ws', sseClients: 0 }));
  socket.on('close', () => agyWsClients.delete(socket));
  socket.on('error', () => agyWsClients.delete(socket));
}

function safeSnapshotFile(project, snapshot, filename) {
  if (!SLUG_RE.test(project) || !SLUG_RE.test(snapshot)) return null;
  const allowed = new Set(['graph.html', 'callflow.html', 'GRAPH_TREE.html', 'GRAPH_REPORT.md', 'meta.json', 'graph.json']);
  if (!allowed.has(filename)) return null;
  const root = resolve(CODEBASE_GRAPHS_ROOT);
  const full = resolve(join(root, project, snapshot, filename));
  if (!full.startsWith(root + '/')) return null;
  if (!existsSync(full)) return null;
  return full;
}

const SLEEK_SCROLLBAR_CSS = `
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
`;

function renderShellHtml(token) {
  const preloadSrc = token ? `/preload.js?token=${encodeURIComponent(token)}` : '/preload.js';
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Graphify Codebase Studio · Plane 5</title>
<script src="${preloadSrc}"></script>
<style>
  ${SLEEK_SCROLLBAR_CSS}
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; background: #0b1120 !important; color: #e2e8f0 !important; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; overflow: hidden; display: flex; flex-direction: column; }
  #topbar {
    flex: 0 0 auto; min-height: 42px; display: flex; align-items: center; flex-wrap: wrap; gap: 6px 8px; padding: 6px 12px;
    background: #0f172a; border-bottom: 1px solid #1e293b; font-size: 12px; overflow: hidden;
  }
  .brand { font-weight: 700; color: #38bdf8; letter-spacing: 0.03em; white-space: nowrap; }
  select, input {
    background: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 6px;
    padding: 3px 8px; font-size: 12px; outline: none; white-space: nowrap;
  }
  .tabs { display: flex; gap: 4px; flex-wrap: wrap; }
  .tab {
    background: #1e293b; color: #94a3b8; border: 1px solid #334155; border-radius: 6px;
    padding: 4px 9px; font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap;
  }
  .tab.active { background: #0284c7; color: #ffffff; border-color: #38bdf8; }
  .pill { padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; white-space: nowrap; }
  .pill-ok { background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(52,211,153,0.35); }
  .pill-warn { background: rgba(245,158,11,0.18); color: #fbbf24; border: 1px solid rgba(251,191,36,0.4); }
  .pill-info { background: rgba(56,189,248,0.14); color: #7dd3fc; border: 1px solid rgba(125,211,252,0.3); }
  .spacer { flex: 1 1 8px; }
  .btn {
    background: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 6px;
    padding: 4px 9px; font-size: 11px; cursor: pointer; white-space: nowrap;
  }
  .btn:hover { background: #334155; }
  .btn-primary { background: #0369a1; border-color: #0284c7; color: #fff; }
  #stage { flex: 1 1 auto; min-height: 0; width: 100%; position: relative; overflow: hidden; }
  #viewer-frame { width: 100%; height: 100%; border: 0; background: #0b1120; display: block; }
  #rich-pane {
    display: none; width: 100%; height: 100%; overflow-y: auto; overflow-x: hidden; padding: 16px 18px; background: #0b1120; color: #e2e8f0;
  }
  .diff-controls { display: flex; gap: 10px; align-items: center; margin-bottom: 14px; flex-wrap: wrap; color: #e2e8f0; font-size: 13px; }
  .card-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin-bottom: 16px; }
  .stat-card { background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 12px; }
  .stat-k { font-size: 11px; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.04em; }
  .stat-v { font-size: 22px; font-weight: 700; color: #f8fafc; margin-top: 4px; }
  .panel { background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 14px; margin-bottom: 14px; color: #e2e8f0; }
  .panel h3 { margin: 0 0 10px; font-size: 13px; color: #38bdf8; }
  pre { background: #020617; border: 1px solid #1e293b; border-radius: 6px; padding: 12px; overflow: auto; font-size: 12px; line-height: 1.5; color: #cbd5e1; white-space: pre-wrap; }
  .dec-row { padding: 10px 12px; border-left: 3px solid #f59e0b; background: rgba(245,158,11,0.10); border-radius: 6px; margin-bottom: 8px; color: #e2e8f0; font-size: 12.5px; line-height: 1.5; }
  .dec-row strong { color: #f8fafc; }
  .dec-row small { color: #94a3b8; font-size: 11.5px; }
  .dec-row code { color: #fde68a; background: rgba(2,6,23,0.65); padding: 1px 5px; border-radius: 4px; }
  .sym-list { display: flex; flex-wrap: wrap; gap: 6px; max-height: 220px; overflow: auto; }
  .sym-chip { font-family: ui-monospace, monospace; font-size: 11px; padding: 2px 7px; border-radius: 4px; background: #1e293b; color: #e2e8f0; }
  .sym-add { border: 1px solid rgba(52,211,153,0.4); color: #6ee7b7; }
  .sym-rem { border: 1px solid rgba(248,113,113,0.4); color: #fca5a5; }
  #modal-bg {
    display: none; position: fixed; inset: 0; background: rgba(2,6,23,0.75); z-index: 9999;
    align-items: center; justify-content: center;
  }
  #modal { background: #0f172a; border: 1px solid #334155; border-radius: 10px; padding: 18px; width: 420px; max-width: 92vw; }
  #modal h3 { margin: 0 0 10px; font-size: 14px; color: #38bdf8; }
  #modal label { display: block; font-size: 11px; color: #94a3b8; margin: 8px 0 4px; }
  #modal input { width: 100%; }
  .modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
</style>
</head>
<body>
<div id="topbar">
  <span class="brand">GRAPHIFY · PLANE 5</span>
  <select id="sel-project" title="Project"></select>
  <select id="sel-snapshot" title="Snapshot"></select>
  <span id="badge-stats" class="pill pill-info">—</span>
  <span id="badge-fresh" class="pill pill-ok">—</span>
  <div class="tabs">
    <button class="tab active" data-view="graph">Graph</button>
    <button class="tab" data-view="callflow">Callflow</button>
    <button class="tab" data-view="tree">Tree</button>
    <button class="tab" data-view="report">Report</button>
    <button class="tab" data-view="diff">Diff + Semantica</button>
  </div>
  <span class="spacer"></span>
  <button class="btn btn-primary" id="btn-commit">+ Snapshot SHA</button>
  <button class="btn" id="btn-reload">Reload</button>
</div>
<div id="stage">
  <iframe id="viewer-frame" title="Verbatim Graphify Viewer"></iframe>
  <div id="rich-pane"></div>
</div>
<div id="modal-bg">
  <div id="modal">
    <h3>Build On-Demand Commit Snapshot (Detached Worktree)</h3>
    <label>Git Ref / Commit SHA (e.g. f4ef3cd, HEAD~2)</label>
    <input id="in-ref" placeholder="f4ef3cd" />
    <label>Subdir (optional, e.g. src/example_app_v4)</label>
    <input id="in-subdir" placeholder="src/example_app_v4" />
    <label>Snapshot Name (optional)</label>
    <input id="in-snap" placeholder="commit-f4ef3cd" />
    <div id="modal-status" style="margin-top:8px;font-size:11px;color:#fbbf24;"></div>
    <div class="modal-actions">
      <button class="btn" id="btn-cancel">Cancel</button>
      <button class="btn btn-primary" id="btn-build">Build Snapshot</button>
    </div>
  </div>
</div>
<script>
(function() {
  var params = new URLSearchParams(location.search);
  var tok = params.get('token') || params.get('_sidecar_token') || ${JSON.stringify(token)};
  var state = {
    projects: [],
    project: params.get('project') || '',
    snapshot: params.get('snapshot') || '',
    view: params.get('view') || 'graph',
    diffA: params.get('a') || '',
    diffB: params.get('b') || ''
  };

  function tokUrl(path) {
    var u = new URL(path, location.href);
    if (tok) u.searchParams.set('token', tok);
    return u.pathname + u.search;
  }

  async function api(path, opts) {
    var init = Object.assign({ headers: {} }, opts || {});
    if (tok) init.headers['X-Sidecar-Token'] = tok;
    var res = await fetch(tokUrl(path), init);
    return res.json();
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function(c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }

  function currentProjectObj() {
    return state.projects.find(function(p) { return p.project === state.project; }) || state.projects[0];
  }

  function currentSnapObj() {
    var p = currentProjectObj();
    if (!p) return null;
    return p.snapshots.find(function(s) { return s.snapshot === state.snapshot; }) || p.snapshots[0];
  }

  function renderSelectors() {
    var selP = document.getElementById('sel-project');
    selP.innerHTML = state.projects.map(function(p) {
      return '<option value="' + esc(p.project) + '"' + (p.project === state.project ? ' selected' : '') + '>' + esc(p.project) + '</option>';
    }).join('');
    var p = currentProjectObj();
    if (p) state.project = p.project;
    var selS = document.getElementById('sel-snapshot');
    var snaps = p ? p.snapshots : [];
    if (!snaps.find(function(s) { return s.snapshot === state.snapshot; })) {
      var pref = snaps.find(function(s) { return s.snapshot === 'working-src'; }) || snaps[0];
      state.snapshot = pref ? pref.snapshot : '';
    }
    selS.innerHTML = snaps.map(function(s) {
      return '<option value="' + esc(s.snapshot) + '"' + (s.snapshot === state.snapshot ? ' selected' : '') + '>' + esc(s.snapshot) + '</option>';
    }).join('');
    var snap = currentSnapObj();
    document.getElementById('badge-stats').textContent = snap ? (snap.nodes + ' nodes · ' + snap.edges + ' edges · ctrl=' + (snap.control_hits || 0)) : 'no snapshot';
    var bf = document.getElementById('badge-fresh');
    if (snap && snap.stale_vs_head) {
      bf.className = 'pill pill-warn';
      bf.textContent = 'STALE vs HEAD';
    } else if (snap) {
      bf.className = 'pill pill-ok';
      bf.textContent = 'FRESH · ' + String(snap.git_head || '').slice(0, 7);
    } else {
      bf.className = 'pill pill-warn';
      bf.textContent = 'EMPTY';
    }
    document.querySelectorAll('.tab').forEach(function(b) {
      b.classList.toggle('active', b.dataset.view === state.view);
    });
  }

  async function renderStage() {
    var frame = document.getElementById('viewer-frame');
    var rich = document.getElementById('rich-pane');
    if (!state.project || !state.snapshot) {
      frame.style.display = 'none';
      rich.style.display = 'block';
      rich.innerHTML = '<div class="panel"><h3>No Graphify Snapshots Yet</h3><p>Run <code>graphify_snapshot_ctl.py build ...</code> to populate snapshots.</p></div>';
      return;
    }
    if (state.view === 'graph' || state.view === 'callflow' || state.view === 'tree') {
      var fname = state.view === 'graph' ? 'graph.html' : state.view === 'callflow' ? 'callflow.html' : 'GRAPH_TREE.html';
      rich.style.display = 'none';
      frame.style.display = 'block';
      frame.src = tokUrl('/snapshot/' + encodeURIComponent(state.project) + '/' + encodeURIComponent(state.snapshot) + '/' + fname);
      return;
    }
    frame.style.display = 'none';
    rich.style.display = 'block';
    if (state.view === 'report') {
      rich.innerHTML = '<div class="panel"><h3>Loading GRAPH_REPORT.md…</h3></div>';
      var res = await fetch(tokUrl('/snapshot/' + encodeURIComponent(state.project) + '/' + encodeURIComponent(state.snapshot) + '/GRAPH_REPORT.md'));
      var txt = await res.text();
      rich.innerHTML = '<div class="panel"><h3>GRAPH_REPORT.md — ' + esc(state.project) + ' / ' + esc(state.snapshot) + '</h3><pre>' + esc(txt) + '</pre></div>';
      return;
    }
    if (state.view === 'diff') {
      var p = currentProjectObj();
      var snaps = (p && p.snapshots) || [];
      if (!state.diffA) state.diffA = (snaps.find(function(s){return s.snapshot.includes('baseline');}) || snaps[0] || {}).snapshot || '';
      if (!state.diffB) state.diffB = (snaps.find(function(s){return s.snapshot === 'working-src';}) || snaps[1] || snaps[0] || {}).snapshot || '';
      rich.innerHTML = '<div class="panel"><h3>Computing Graph-vs-Graph AST Diff + Semantica Cross-Reference…</h3></div>';
      var d = await api('/api/v1/diff?project=' + encodeURIComponent(state.project) + '&a=' + encodeURIComponent(state.diffA) + '&b=' + encodeURIComponent(state.diffB));
      if (!d.ok) {
        rich.innerHTML = '<div class="panel"><h3>Diff Error</h3><pre>' + esc(JSON.stringify(d, null, 2)) + '</pre></div>';
        return;
      }
      var optsA = snaps.map(function(s){ return '<option value="' + esc(s.snapshot) + '"' + (s.snapshot === state.diffA ? ' selected' : '') + '>' + esc(s.snapshot) + '</option>'; }).join('');
      var optsB = snaps.map(function(s){ return '<option value="' + esc(s.snapshot) + '"' + (s.snapshot === state.diffB ? ' selected' : '') + '>' + esc(s.snapshot) + '</option>'; }).join('');
      var affected = d.semantica_affected_decisions || [];
      var decHtml = affected.length ? affected.map(function(x) {
        return '<div class="dec-row"><strong>' + esc(x.decision_id) + '</strong> [' + esc(x.lifecycle) + '] — ' + esc(x.scenario) +
          (x.invariant_expr ? '<br/>Invariant: <code>' + esc(x.invariant_expr) + '</code>' : '') +
          '<br/><small>Matched symbols: ' + esc((x.matched_symbols || []).join(', ')) + '</small></div>';
      }).join('') : '<div style="color:#94a3b8;font-size:12px;">No sealed Semantica decisions matched changed symbols yet (seed or link bound_symbols).</div>';

      rich.innerHTML =
        '<div class="diff-controls">' +
          '<strong>Baseline A:</strong> <select id="diff-a">' + optsA + '</select>' +
          '<strong>Target B:</strong> <select id="diff-b">' + optsB + '</select>' +
          '<button class="btn btn-primary" id="btn-run-diff">Compare Snapshots</button>' +
        '</div>' +
        '<div class="card-grid">' +
          '<div class="stat-card"><div class="stat-k">A Nodes / Edges</div><div class="stat-v">' + d.counts.nodes_a + ' / ' + d.counts.edges_a + '</div></div>' +
          '<div class="stat-card"><div class="stat-k">B Nodes / Edges</div><div class="stat-v">' + d.counts.nodes_b + ' / ' + d.counts.edges_b + '</div></div>' +
          '<div class="stat-card"><div class="stat-k">Added Symbols</div><div class="stat-v" style="color:#34d399;">+' + d.counts.added_symbols + '</div></div>' +
          '<div class="stat-card"><div class="stat-k">Removed Symbols</div><div class="stat-v" style="color:#f87171;">-' + d.counts.removed_symbols + '</div></div>' +
          '<div class="stat-card"><div class="stat-k">Retained Symbols</div><div class="stat-v" style="color:#38bdf8;">' + d.counts.retained_symbols + '</div></div>' +
        '</div>' +
        '<div class="panel"><h3>Semantica Brain-4 Bound Decisions Impacted (' + affected.length + ')</h3>' + decHtml + '</div>' +
        '<div class="panel"><h3>Added Symbols (sample ' + (d.added_symbols_sample || []).length + '/' + d.counts.added_symbols + ')</h3><div class="sym-list">' +
          (d.added_symbols_sample || []).map(function(s){ return '<span class="sym-chip sym-add">+ ' + esc(s) + '</span>'; }).join('') +
        '</div></div>' +
        '<div class="panel"><h3>Removed Symbols (sample ' + (d.removed_symbols_sample || []).length + '/' + d.counts.removed_symbols + ')</h3><div class="sym-list">' +
          (d.removed_symbols_sample || []).map(function(s){ return '<span class="sym-chip sym-rem">- ' + esc(s) + '</span>'; }).join('') +
        '</div></div>';

      document.getElementById('btn-run-diff').onclick = function() {
        state.diffA = document.getElementById('diff-a').value;
        state.diffB = document.getElementById('diff-b').value;
        renderStage();
      };
    }
  }

  async function boot() {
    var data = await api('/api/v1/snapshots');
    state.projects = data.projects || [];
    if (!state.project && state.projects[0]) state.project = state.projects[0].project;
    renderSelectors();
    await renderStage();
  }

  document.getElementById('sel-project').onchange = function(e) {
    state.project = e.target.value;
    state.snapshot = '';
    state.diffA = '';
    state.diffB = '';
    renderSelectors();
    renderStage();
  };
  document.getElementById('sel-snapshot').onchange = function(e) {
    state.snapshot = e.target.value;
    renderSelectors();
    renderStage();
  };
  document.querySelectorAll('.tab').forEach(function(b) {
    b.onclick = function() {
      state.view = b.dataset.view;
      renderSelectors();
      renderStage();
    };
  });
  document.getElementById('btn-reload').onclick = boot;

  var modal = document.getElementById('modal-bg');
  document.getElementById('btn-commit').onclick = function() {
    var snap = currentSnapObj();
    document.getElementById('in-subdir').value = (snap && snap.subdir) || '';
    document.getElementById('modal-status').textContent = '';
    modal.style.display = 'flex';
  };
  document.getElementById('btn-cancel').onclick = function() { modal.style.display = 'none'; };
  document.getElementById('btn-build').onclick = async function() {
    var ref = document.getElementById('in-ref').value.trim();
    var subdir = document.getElementById('in-subdir').value.trim();
    var snapName = document.getElementById('in-snap').value.trim();
    var st = document.getElementById('modal-status');
    if (!ref) { st.textContent = 'Enter a git commit SHA or ref.'; return; }
    st.textContent = 'Building detached-worktree Graphify snapshot…';
    var snap = currentSnapObj();
    var res = await api('/api/v1/build-commit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project: state.project, repo: snap && snap.repo, ref: ref, subdir: subdir, snapshot: snapName })
    });
    if (!res.ok) {
      st.textContent = 'Failed: ' + (res.detail || res.error || 'unknown error');
      return;
    }
    modal.style.display = 'none';
    state.snapshot = res.meta.snapshot;
    await boot();
  };

  // Zero-SSE RFC 6455 bridge WS
  try {
    var proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    var ws = new WebSocket(proto + '//' + location.host + '/__agy/ws' + (tok ? '?token=' + encodeURIComponent(tok) : ''));
    window.addEventListener('pagehide', function() { try { ws.close(); } catch (_) {} });
  } catch (_) {}

  boot();
})();
</script>
</body>
</html>`;
}

const server = createServer(async (req, res) => {
  const urlObj = new URL(req.url || '/', `http://127.0.0.1:${SIDECAR_PORT || 80}`);

  if (urlObj.pathname === '/preload.js') {
    res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(PRELOAD_JS);
    return;
  }

  if (urlObj.pathname === '/control/status') {
    try {
      const data = await runCtl(['list']);
      sendJson(res, 200, {
        ok: true,
        sidecar: 'graphify-studio',
        root: CODEBASE_GRAPHS_ROOT,
        sseClients: 0,
        wsClients: agyWsClients.size,
        projects: data.projects || [],
      });
    } catch (err) {
      sendJson(res, 500, { ok: false, error: err.message });
    }
    return;
  }

  if (!validateSidecarToken(req, urlObj)) {
    sendJson(res, 401, { error: 'unauthorized' });
    return;
  }

  if (urlObj.pathname === '/' || urlObj.pathname === '/index.html') {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(renderShellHtml(UI_TOKEN));
    return;
  }

  if (urlObj.pathname === '/api/v1/snapshots' && req.method === 'GET') {
    try {
      const data = await runCtl(['list']);
      sendJson(res, 200, data);
    } catch (err) {
      sendJson(res, 500, { ok: false, error: err.message });
    }
    return;
  }

  if (urlObj.pathname === '/api/v1/diff' && req.method === 'GET') {
    const project = urlObj.searchParams.get('project') || '';
    const a = urlObj.searchParams.get('a') || '';
    const b = urlObj.searchParams.get('b') || '';
    if (!SLUG_RE.test(project) || !SLUG_RE.test(a) || !SLUG_RE.test(b)) {
      sendJson(res, 400, { ok: false, error: 'GRAPHIFY_BAD_DIFF_ARGS' });
      return;
    }
    try {
      const data = await runCtl(['diff', project, '--a', a, '--b', b]);
      sendJson(res, 200, data);
    } catch (err) {
      sendJson(res, 500, { ok: false, error: err.message });
    }
    return;
  }

  if (urlObj.pathname === '/api/v1/build-commit' && req.method === 'POST') {
    try {
      const body = await readBody(req);
      const project = String(body.project || '').trim();
      const repo = String(body.repo || '').trim();
      const ref = String(body.ref || '').trim();
      const subdir = String(body.subdir || '').trim();
      const snap = String(body.snapshot || `commit-${ref.replace(/[^a-zA-Z0-9._-]/g, '-').slice(0, 24)}`);
      if (!SLUG_RE.test(project) || !repo || !ref) {
        sendJson(res, 400, { ok: false, error: 'GRAPHIFY_BAD_BUILD_ARGS' });
        return;
      }
      const cmdArgs = ['build', project, '--repo', repo, '--ref', ref, '--snapshot', snap];
      if (subdir) cmdArgs.push('--subdir', subdir);
      const data = await runCtl(cmdArgs, 180_000);
      sendJson(res, 200, data);
    } catch (err) {
      sendJson(res, 500, { ok: false, error: 'GRAPHIFY_COMMIT_BUILD_FAILED', detail: err.stderr || err.message });
    }
    return;
  }

  // Serve verbatim native Graphify HTML/MD/JSON files: /snapshot/<project>/<snapshot>/<filename>
  const m = urlObj.pathname.match(/^\/snapshot\/([^/]+)\/([^/]+)\/([^/]+)$/);
  if (m && req.method === 'GET') {
    const fpath = safeSnapshotFile(decodeURIComponent(m[1]), decodeURIComponent(m[2]), decodeURIComponent(m[3]));
    if (!fpath) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('Snapshot view not found');
      return;
    }
    const ext = fpath.split('.').pop();
    const ct =
      ext === 'html'
        ? 'text/html; charset=utf-8'
        : ext === 'json'
          ? 'application/json; charset=utf-8'
          : 'text/markdown; charset=utf-8';
    res.writeHead(200, { 'Content-Type': ct, 'Cache-Control': 'no-store' });
    if (ext === 'html') {
      let html = readFileSync(fpath, 'utf-8');
      const styleTag = `<style>${SLEEK_SCROLLBAR_CSS}</style>`;
      html = html.includes('</head>') ? html.replace('</head>', `${styleTag}\n</head>`) : styleTag + html;
      res.end(html);
      return;
    }
    res.end(readFileSync(fpath));
    return;
  }

  res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
  res.end('Not found');
});

server.on('upgrade', (req, socket) => {
  const urlObj = new URL(req.url || '/', `http://127.0.0.1:${SIDECAR_PORT || 80}`);
  if (urlObj.pathname === '/__agy/ws') {
    acceptAgyWs(req, socket);
    return;
  }
  socket.destroy();
});

server.listen(SIDECAR_PORT, BIND_HOST, () => {
  const addr = server.address();
  console.log(`[sidecar] listening on ${BIND_HOST}:${typeof addr === 'object' && addr ? addr.port : SIDECAR_PORT}`);
  console.log(`[graphify-studio] Plane 5 multi-snapshot studio root=${CODEBASE_GRAPHS_ROOT}`);
});

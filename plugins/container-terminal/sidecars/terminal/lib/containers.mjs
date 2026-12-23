import { spawnSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

function _resolveCtStateRoot() {
  if (process.env.AGY_CT_STATE_ROOT) return process.env.AGY_CT_STATE_ROOT;
  try {
    const cfgp = join(homedir(), '.antigravity-agi', 'config.json');
    if (existsSync(cfgp)) {
      const cfg = JSON.parse(readFileSync(cfgp, 'utf8'));
      if (cfg?.data_root) return join(cfg.data_root, 'state', 'agy-ct');
    }
  } catch {}
  return join(homedir(), '.antigravity-agi', 'data', 'state', 'agy-ct');
}

export const STATE_ROOT = _resolveCtStateRoot();
const SESSION_REGISTRY_PATH = join(STATE_ROOT, 'session_registry.json');

function safeName(raw) {
  return String(raw || '').replace(/[^a-zA-Z0-9._-]/g, '');
}

function readJson(p) {
  try {
    if (!existsSync(p)) return null;
    return JSON.parse(readFileSync(p, 'utf8'));
  } catch {
    return null;
  }
}

function tmuxExec(meta, args, timeoutMs = 4000) {
  if (!meta) return { code: 1, stdout: '', stderr: 'NO_META' };
  if (meta.backend === 'docker') {
    const r = spawnSync('docker', ['exec', meta.name, 'tmux', ...args], {
      encoding: 'utf8',
      timeout: timeoutMs,
      maxBuffer: 8 * 1024 * 1024,
    });
    return { code: r.status ?? 1, stdout: r.stdout || '', stderr: r.stderr || '' };
  }
  if (meta.backend === 'openshell') {
    const osName = meta.openshellName || meta.name;
    const r = spawnSync('openshell', ['sandbox', 'exec', '--no-tty', osName, '--', 'tmux', ...args], {
      encoding: 'utf8',
      timeout: Math.max(timeoutMs, 6000),
      maxBuffer: 8 * 1024 * 1024,
    });
    return { code: r.status ?? 1, stdout: r.stdout || '', stderr: r.stderr || '' };
  }
  if (!meta.tmuxSocket || !existsSync(meta.tmuxSocket)) {
    return { code: 1, stdout: '', stderr: 'TMUX_SOCKET_MISSING' };
  }
  const r = spawnSync('tmux', ['-S', meta.tmuxSocket, ...args], {
    encoding: 'utf8',
    timeout: timeoutMs,
    maxBuffer: 8 * 1024 * 1024,
  });
  return { code: r.status ?? 1, stdout: r.stdout || '', stderr: r.stderr || '' };
}

export function isAlive(meta) {
  const r = tmuxExec(meta, ['has-session', '-t', meta.session || 'agy-test'], 2000);
  return r.code === 0;
}

export function loadContainerMeta(name) {
  const clean = safeName(name);
  if (!clean) return null;
  return readJson(join(STATE_ROOT, clean, 'meta.json'));
}

function resolveDynamicDefaultModel() {
  const cachedPath = join(process.env.AGY_STATE_DIR || join(process.env.HOME || '', '.gemini', 'config', 'state'), 'agy_resolved_model_tiers.json');
  const doc = readJson(cachedPath);
  const fromCache = doc?.tiers?.light?.efforts?.medium || doc?.tiers?.light?.model;
  if (typeof fromCache === 'string' && fromCache.trim()) return fromCache.trim();
  const res = spawnSync(join(process.env.HOME || '', '.local', 'bin', 'agy-resolve-model'), ['get', 'light', 'medium'], { encoding: 'utf8', timeout: 10000 });
  if (res.status === 0 && (res.stdout || '').trim()) return res.stdout.trim();
  return 'auto';
}

export function listContainers(conversationId = '') {
  const convId = String(conversationId || '').trim();
  const reg = readJson(SESSION_REGISTRY_PATH) || { sessions: {}, containers: {} };
  const all = [];
  if (existsSync(STATE_ROOT)) {
    for (const entry of readdirSync(STATE_ROOT)) {
      const mPath = join(STATE_ROOT, entry, 'meta.json');
      if (!existsSync(mPath)) continue;
      const meta = readJson(mPath);
      if (!meta || !meta.name) continue;
      const alive = isAlive(meta);
      const regEntry = reg.containers?.[meta.name] || {};
      const ownerConv = String(meta.ownerConversationId || regEntry.ownerConversationId || '').trim();
      let mtimeMs = 0;
      try {
        mtimeMs = statSync(mPath).mtimeMs;
      } catch {}
      all.push({
        name: meta.name,
        backend: meta.backend || 'bwrap',
        model: meta.model || resolveDynamicDefaultModel(),
        effort: meta.effort || 'medium',
        session: meta.session || 'agy-test',
        ownerConversationId: ownerConv || null,
        createdAt: meta.createdAt || null,
        alive,
        mtimeMs,
      });
    }
  }
  all.sort((a, b) => (Number(b.alive) - Number(a.alive)) || (b.mtimeMs - a.mtimeMs));

  if (convId) {
    const owned = all.filter((c) => c.ownerConversationId === convId);
    const preferred = reg.sessions?.[convId]?.containerName || (owned[0]?.name || null);
    return {
      ok: true,
      scope: 'session',
      conversationId: convId,
      preferredContainer: owned.some((c) => c.name === preferred) ? preferred : (owned[0]?.name || null),
      containers: owned,
      allContainerCount: all.length,
    };
  }

  return {
    ok: true,
    scope: 'global',
    conversationId: null,
    preferredContainer: all[0]?.name || null,
    containers: all,
    allContainerCount: all.length,
  };
}

export function capturePane(name, conversationId = '') {
  const meta = loadContainerMeta(name);
  if (!meta) {
    return { ok: false, error: 'CONTAINER_NOT_FOUND', containerName: name };
  }
  const convId = String(conversationId || '').trim();
  if (convId && meta.ownerConversationId && meta.ownerConversationId !== convId) {
    return {
      ok: false,
      error: 'CONTAINER_SESSION_ISOLATION_REFUSED',
      detail: `Container "${meta.name}" belongs to conversation ${meta.ownerConversationId}, not ${convId}.`,
    };
  }
  const alive = isAlive(meta);
  let ansi = '';
  let historySize = 0;
  let cols = 240;
  let rows = 60;
  const cleanSnapPath = meta.streamFile ? join(dirname(meta.streamFile), 'last_clean_pane.ansi') : '';
  if (alive) {
    const cap = tmuxExec(meta, ['capture-pane', '-t', meta.session || 'agy-test', '-e', '-p', '-S', '-4000'], 5000);
    ansi = cap.stdout || '';
    if (cleanSnapPath && ansi.trim()) {
      try { writeFileSync(cleanSnapPath, ansi, 'utf8'); } catch {}
    }
    const info = tmuxExec(
      meta,
      ['display-message', '-t', meta.session || 'agy-test', '-p', '#{history_size}|#{pane_width}|#{pane_height}'],
      2000
    );
    const parts = (info.stdout || '').trim().split('|');
    historySize = parseInt(parts[0] || '0', 10) || 0;
    cols = parseInt(parts[1] || '240', 10) || 240;
    rows = parseInt(parts[2] || '60', 10) || 60;
  } else if (cleanSnapPath && existsSync(cleanSnapPath)) {
    try {
      ansi = readFileSync(cleanSnapPath, 'utf8');
    } catch {}
  } else if (meta.streamFile && existsSync(meta.streamFile)) {
    try {
      // Raw PTY fallback for older stopped containers: strip control/cursor redraw noise & blank-line storms
      ansi = readFileSync(meta.streamFile, 'utf8')
        .slice(-65536)
        .replace(/\r\n/g, '\n')
        .replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '')
        .replace(/\x1b[PX^_][\s\S]*?\x1b\\/g, '')
        .replace(/\x1b\[[><?=][0-9;:]*[\x20-\x2f]*[\x40-\x7e]/g, '')
        .replace(/\x1b\[[0-9;:]*[\x20-\x2f]*[A-LN-Za-ln-z~]/g, '')
        .replace(/\r+/g, '\n')
        .replace(/\n{3,}/g, '\n\n');
    } catch {}
  }

  // Trim trailing completely empty screen rows while preserving full scrollback
  const lines = ansi.split('\n');
  while (lines.length > 1 && lines[lines.length - 1].replace(/\x1b\[[><?=0-9;:]*[\x20-\x2f]*[\x40-\x7e]/g, '').trim() === '') {
    lines.pop();
  }

  return {
    ok: true,
    containerName: meta.name,
    backend: meta.backend,
    model: meta.model,
    effort: meta.effort,
    ownerConversationId: meta.ownerConversationId || null,
    alive,
    historySize,
    cols,
    rows,
    lineCount: lines.length,
    ansi: lines.join('\n'),
    capturedAt: new Date().toISOString(),
  };
}

const ALLOWED_KEYS = new Set([
  'Enter',
  'Escape',
  'C-c',
  'C-d',
  'C-l',
  'Tab',
  'BSpace',
  'Up',
  'Down',
  'Left',
  'Right',
  'PageUp',
  'PageDown',
]);

export function sendContainerInput(name, payload = {}) {
  const meta = loadContainerMeta(name);
  if (!meta) return { ok: false, error: 'CONTAINER_NOT_FOUND', containerName: name };
  const convId = String(payload.conversationId || '').trim();
  if (convId && meta.ownerConversationId && meta.ownerConversationId !== convId) {
    return { ok: false, error: 'CONTAINER_SESSION_ISOLATION_REFUSED' };
  }
  if (!isAlive(meta)) return { ok: false, error: 'CONTAINER_NOT_ALIVE', containerName: name };

  const target = meta.session || 'agy-test';
  if (typeof payload.key === 'string' && payload.key) {
    if (!ALLOWED_KEYS.has(payload.key)) {
      return { ok: false, error: 'KEY_NOT_ALLOWED', key: payload.key };
    }
    const r = tmuxExec(meta, ['send-keys', '-t', target, payload.key], 3000);
    return { ok: r.code === 0, sentKey: payload.key };
  }
  if (typeof payload.text === 'string' && payload.text.length > 0) {
    const r = tmuxExec(meta, ['send-keys', '-t', target, '-l', payload.text.slice(0, 4000)], 3000);
    if (payload.enter !== false) {
      tmuxExec(meta, ['send-keys', '-t', target, 'Enter'], 3000);
    }
    return { ok: r.code === 0, sentBytes: payload.text.length, enter: payload.enter !== false };
  }
  return { ok: false, error: 'EMPTY_INPUT' };
}

export function inspectContainerTelemetry(name, conversationId = '') {
  const meta = loadContainerMeta(name);
  if (!meta) return { ok: false, error: 'CONTAINER_NOT_FOUND', containerName: name };
  const convId = String(conversationId || '').trim();
  if (convId && meta.ownerConversationId && meta.ownerConversationId !== convId) {
    return { ok: false, error: 'CONTAINER_SESSION_ISOLATION_REFUSED' };
  }
  const dbPath = join(meta.homeDir || '', '.gemini/config/state/verify_gate.sqlite');
  let db = { exists: false, convGate: [], gateEvents: [], eventCount: 0 };
  if (existsSync(dbPath)) {
    const py = `
import json, sqlite3, sys
con = sqlite3.connect(sys.argv[1])
con.row_factory = sqlite3.Row
out = {"exists": True, "convGate": [], "gateEvents": [], "eventCount": 0}
tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
if "conv_gate" in tables:
    out["convGate"] = [dict(r) for r in con.execute("SELECT * FROM conv_gate ORDER BY rowid DESC LIMIT 5").fetchall()]
if "gate_events" in tables:
    out["eventCount"] = con.execute("SELECT COUNT(*) FROM gate_events").fetchone()[0]
    out["gateEvents"] = [dict(r) for r in con.execute("SELECT * FROM gate_events ORDER BY rowid DESC LIMIT 25").fetchall()]
con.close()
print(json.dumps(out, default=str))
`;
    const r = spawnSync('python3', ['-c', py, dbPath], { encoding: 'utf8', timeout: 5000 });
    if (r.status === 0 && r.stdout.trim()) {
      try {
        db = JSON.parse(r.stdout.trim());
      } catch {}
    }
  }
  let workspaceFiles = [];
  if (meta.wsDir && existsSync(meta.wsDir)) {
    try {
      workspaceFiles = readdirSync(meta.wsDir)
        .filter((f) => f !== '.git')
        .map((f) => {
          const full = join(meta.wsDir, f);
          let size = 0;
          try { size = statSync(full).size; } catch {}
          return { name: f, size };
        });
    } catch {}
  }
  return {
    ok: true,
    containerName: meta.name,
    backend: meta.backend,
    model: meta.model,
    ownerConversationId: meta.ownerConversationId || null,
    alive: isAlive(meta),
    hostIsolation: 'bwrap mount-ns (host ~/.gemini absent)',
    db,
    workspaceFiles,
    verdicts: meta.verdicts || [],
  };
}

import { execFile } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { promisify } from 'node:util';
import { containsSecret, redactValue, sqlQuote, sqliteJson } from './redact.mjs';
import { resolveThreadGraphBridges } from './multibrain_bridges.mjs';

const execFileAsync = promisify(execFile);

// Post-2026-11-25 Cutover:
// - AGY_DB is the ONLY writable Threads store (origin='antigravity', mirrored under ~/.antigravity-agi/data/threads-mirror/antigravity/).
// - AETHER_RO_DB is strictly READ-ONLY historical Aether context (omp + mimocode).
const AGY_DB =
  process.env.AGY_THREADS_DB || path.join(process.env.AGY_DATA_ROOT || path.join(os.homedir(), '.antigravity-agi', 'data'), 'threads', 'store.sqlite');
const AETHER_RO_DB =
  process.env.AETHER_THREADS_RO_DB || join(homedir(), '.omp', 'threads', 'store.sqlite');
const AGY_THREADS_CLI =
  process.env.AGY_THREADS_CLI || path.join(os.homedir(), '.local', 'bin', 'agy-threads');

function computeStaleness(updatedAtMs, status) {
  if (status === 'closed') return { label: 'closed', level: 'closed', ageDays: null };
  const ts = Number(updatedAtMs) || 0;
  if (!ts) return { label: 'unknown', level: 'stale', ageDays: null };
  const ageDays = Math.max(0, (Date.now() - ts) / 86400000);
  if (ageDays <= 1.5) return { label: 'fresh', level: 'fresh', ageDays: Number(ageDays.toFixed(1)) };
  if (ageDays <= 7) return { label: 'recent', level: 'recent', ageDays: Number(ageDays.toFixed(1)) };
  if (ageDays <= 30) return { label: 'aging', level: 'aging', ageDays: Number(ageDays.toFixed(1)) };
  return { label: 'stale', level: 'stale', ageDays: Number(ageDays.toFixed(1)) };
}

function extractHarnessWatermark(body, fallbackOrigin = '') {
  const raw = String(body || '');
  const trimmed = raw.trimStart();
  const m = /^\(([A-Za-z0-9._-]{2,16})\)(?:\r?\n+|\s+)/.exec(trimmed);
  if (m) {
    const tag = m[1].toUpperCase();
    return {
      harness: tag,
      harnessExplicit: true,
      cleanBody: trimmed.slice(m[0].length).trimStart(),
    };
  }
  const orig = String(fallbackOrigin || '').toLowerCase();
  if (orig.includes('antigravity') || orig === 'agy') return { harness: 'AGY', harnessExplicit: false, cleanBody: raw };
  if (orig.includes('omp')) return { harness: 'OMP', harnessExplicit: false, cleanBody: raw };
  if (orig.includes('mimo')) return { harness: 'MIMO', harnessExplicit: false, cleanBody: raw };
  if (orig.includes('opencode')) return { harness: 'OPENCODE', harnessExplicit: false, cleanBody: raw };
  return { harness: '', harnessExplicit: false, cleanBody: raw };
}

function parseMicroThreads(body, fallbackOrigin = '') {
  if (!body) return [];
  const lines = body.split(/\r?\n/);
  const micros = [];
  let current = null;
  for (const line of lines) {
    const m = /^###\s+micro\/([^\s—]+)(?:\s+—\s+(.+))?$/.exec(line.trim());
    if (m) {
      if (current) micros.push(current);
      current = { name: m[1].trim(), title: (m[2] || m[1]).trim(), tags: [], lines: [] };
      continue;
    }
    if (current) {
      if (!current.tags.length && line.startsWith('tags:')) {
        current.tags = line
          .slice(5)
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean);
      }
      current.lines.push(line);
    }
  }
  if (current) micros.push(current);
  return micros.map((mt) => {
    const text = mt.lines.join('\n').trim();
    const entries = parseMarkdownEntries(text, fallbackOrigin);
    return { name: mt.name, title: mt.title, tags: mt.tags, entryCount: entries.length, entries, body: text };
  });
}

function parseMarkdownEntries(text, fallbackOrigin = '') {
  if (!text) return [];
  const lines = text.split(/\r?\n/);
  const entries = [];
  let cur = null;
  for (const line of lines) {
    const m = /^##\s+\[([^\]]+)\]\s*(.+)$/.exec(line);
    if (m) {
      if (cur) {
        const rawBody = cur.lines.join('\n').trim();
        const wm = extractHarnessWatermark(rawBody, fallbackOrigin);
        cur.body = wm.cleanBody;
        cur.harness = wm.harness;
        cur.harnessExplicit = wm.harnessExplicit;
        delete cur.lines;
        entries.push(cur);
      }
      cur = { ts: m[1].trim(), title: m[2].trim(), tags: [], lines: [] };
      continue;
    }
    if (cur) {
      if (!cur.tags.length && line.trim().startsWith('tags:')) {
        cur.tags = line
          .trim()
          .slice(5)
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean);
      } else {
        cur.lines.push(line);
      }
    }
  }
  if (cur) {
    const rawBody = cur.lines.join('\n').trim();
    const wm = extractHarnessWatermark(rawBody, fallbackOrigin);
    cur.body = wm.cleanBody;
    cur.harness = wm.harness;
    cur.harnessExplicit = wm.harnessExplicit;
    delete cur.lines;
    entries.push(cur);
  }
  return entries;
}

function splitMainBody(body) {
  if (!body) return '';
  const idx = body.search(/^###\s+micro\//m);
  return idx === -1 ? body : body.slice(0, idx).trim();
}

function extractThreadConnections(rows, entriesBySlug, objectsBySlug) {
  const slugSet = new Set(rows.map((r) => r.slug));
  const outMap = new Map();
  const inMap = new Map();
  for (const s of slugSet) {
    outMap.set(s, new Map());
    inMap.set(s, new Map());
  }

  const addLink = (from, to, reason) => {
    if (!from || !to || from === to || !slugSet.has(from) || !slugSet.has(to)) return;
    if (!outMap.get(from).has(to)) outMap.get(from).set(to, new Set());
    outMap.get(from).get(to).add(reason);
    if (!inMap.get(to).has(from)) inMap.get(to).set(from, new Set());
    inMap.get(to).get(from).add(reason);
  };

  for (const r of rows) {
    const text = `${r.purpose || ''}\n${r.body || ''}`;
    for (const m of text.matchAll(/\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]/g)) {
      const target = m[1].trim().toLowerCase();
      if (slugSet.has(target)) addLink(r.slug, target, 'wikilink');
    }
    for (const m of text.matchAll(/`([a-z0-9][a-z0-9-]{2,})`/g)) {
      const candidate = m[1].trim();
      if (slugSet.has(candidate)) addLink(r.slug, candidate, 'mention');
    }
    for (const obj of objectsBySlug.get(r.slug) || []) {
      const blob = `${obj.okey || ''} ${obj.path || ''} ${obj.data || ''}`;
      for (const s of slugSet) {
        if (s.length >= 5 && s !== r.slug && blob.includes(s)) addLink(r.slug, s, `object:${obj.kind}`);
      }
    }
  }
  return { outMap, inMap };
}

async function readStore(dbPath, isAntigravity) {
  if (!existsSync(dbPath)) {
    return { threads: [], pinned: [], entryStats: [], recentEntries: [], objects: [] };
  }
  const [threads, pinned, entryStats, recentEntries, objects] = await Promise.all([
    sqliteJson(
      dbPath,
      'SELECT slug, kind, origin, status, file, purpose, opened, body, updated_at, workspace FROM threads ORDER BY updated_at DESC;'
    ).catch(() => []),
    sqliteJson(dbPath, 'SELECT slug, pinned_at FROM pinned ORDER BY pinned_at ASC;').catch(() => []),
    sqliteJson(dbPath, 'SELECT slug, COUNT(*) as cnt FROM entries GROUP BY slug;').catch(() => []),
    sqliteJson(dbPath, 'SELECT slug, ts, title, tags FROM entries ORDER BY id DESC LIMIT 1200;').catch(() => []),
    sqliteJson(
      dbPath,
      'SELECT id, slug, kind, okey, status, path, data, updated_at FROM thread_objects ORDER BY updated_at DESC LIMIT 800;'
    ).catch(() => []),
  ]);
  for (const r of threads) {
    r._substrate = isAntigravity ? 'antigravity' : 'aether-historical';
    r._writable = isAntigravity && r.status !== 'closed';
    if (!isAntigravity) {
      r.workspace = `aether/${r.workspace || 'omp'} (RO)`;
    }
  }
  return { threads, pinned, entryStats, recentEntries, objects };
}

export async function getThreadsSnapshot() {
  if (!existsSync(AGY_DB) && !existsSync(AETHER_RO_DB)) {
    return { ok: false, error: `Threads SQLite not found at ${AGY_DB}`, threads: [] };
  }

  const [agy, aether] = await Promise.all([readStore(AGY_DB, true), readStore(AETHER_RO_DB, false)]);
  const seen = new Set(agy.threads.map((t) => t.slug));
  const threads = [...agy.threads, ...aether.threads.filter((t) => !seen.has(t.slug))];

  const pinnedMap = new Map(agy.pinned.map((p) => [p.slug, p.pinned_at]));
  const entryCountMap = new Map();
  for (const e of [...aether.entryStats, ...agy.entryStats]) {
    entryCountMap.set(e.slug, Number(e.cnt) || 0);
  }
  const entriesBySlug = new Map();
  for (const e of [...agy.recentEntries, ...aether.recentEntries]) {
    if (!entriesBySlug.has(e.slug)) entriesBySlug.set(e.slug, []);
    entriesBySlug.get(e.slug).push(e);
  }
  const objectsBySlug = new Map();
  for (const o of [...agy.objects, ...aether.objects]) {
    if (!objectsBySlug.has(o.slug)) objectsBySlug.set(o.slug, []);
    objectsBySlug.get(o.slug).push(o);
  }

  const { outMap, inMap } = extractThreadConnections(threads, entriesBySlug, objectsBySlug);

  const enriched = threads.map((r) => {
    let body = r.body || '';
    if (!body && r.file && existsSync(r.file)) {
      try {
        body = readFileSync(r.file, 'utf-8');
      } catch {
        body = '';
      }
    }
    const micros = parseMicroThreads(body, r.origin);
    const dbEntries = entriesBySlug.get(r.slug) || [];
    const mainParsed = parseMarkdownEntries(splitMainBody(body), r.origin);
    const harnessSet = new Set();
    for (const pe of mainParsed) {
      if (pe.harness) harnessSet.add(pe.harness);
    }
    for (const mt of micros) {
      for (const me of mt.entries || []) {
        if (me.harness) harnessSet.add(me.harness);
      }
    }
    if (!harnessSet.size) {
      const wm = extractHarnessWatermark('', r.origin);
      if (wm.harness) harnessSet.add(wm.harness);
    }
    const tagSet = new Set();
    for (const e of dbEntries) {
      for (const t of String(e.tags || '')
        .split(',')
        .map((x) => x.trim())
        .filter(Boolean)) {
        tagSet.add(t);
      }
    }
    const staleness = computeStaleness(r.updated_at, r.status);
    const outLinks = [...(outMap.get(r.slug)?.entries() || [])].map(([slug, reasons]) => ({
      slug,
      reasons: [...reasons],
    }));
    const inLinks = [...(inMap.get(r.slug)?.entries() || [])].map(([slug, reasons]) => ({
      slug,
      reasons: [...reasons],
    }));

    return {
      slug: r.slug,
      kind: r.kind,
      origin: r.origin,
      substrate: r._substrate,
      status: r.status,
      workspace: r.workspace,
      opened: r.opened,
      purpose: r.purpose || '',
      file: r.file || '',
      updatedAt: Number(r.updated_at) || 0,
      pinned: pinnedMap.has(r.slug),
      pinnedAt: pinnedMap.get(r.slug) || null,
      entryCount: entryCountMap.get(r.slug) || mainParsed.length,
      microCount: micros.length,
      microNames: micros.map((m) => m.name),
      objectCount: (objectsBySlug.get(r.slug) || []).length,
      graphBridges: resolveThreadGraphBridges(r.slug, objectsBySlug.get(r.slug) || []),
      harnesses: [...harnessSet],
      tags: [...tagSet].slice(0, 10),
      staleness,
      outgoing: outLinks,
      incoming: inLinks,
      writable: Boolean(r._writable),
    };
  });

  return redactValue({
    ok: true,
    dbPath: AGY_DB,
    historicalRoDbPath: AETHER_RO_DB,
    total: enriched.length,
    antigravityCount: agy.threads.length,
    historicalAetherCount: enriched.length - agy.threads.length,
    pinnedCount: agy.pinned.length,
    threads: enriched,
  });
}

async function queryDetailInDb(dbPath, clean, isAntigravity) {
  if (!existsSync(dbPath)) return null;
  const [rows, entries, objects, pinned] = await Promise.all([
    sqliteJson(
      dbPath,
      `SELECT slug, kind, origin, status, file, purpose, opened, body, updated_at, workspace FROM threads WHERE slug=${sqlQuote(clean)} LIMIT 1;`
    ).catch(() => []),
    sqliteJson(
      dbPath,
      `SELECT id, ts, title, tags, body, origin FROM entries WHERE slug=${sqlQuote(clean)} ORDER BY id DESC LIMIT 120;`
    ).catch(() => []),
    sqliteJson(
      dbPath,
      `SELECT id, kind, okey, status, path, data, sha16, created_at, updated_at FROM thread_objects WHERE slug=${sqlQuote(clean)} ORDER BY updated_at DESC LIMIT 200;`
    ).catch(() => []),
    sqliteJson(dbPath, `SELECT pinned_at FROM pinned WHERE slug=${sqlQuote(clean)} LIMIT 1;`).catch(() => []),
  ]);
  if (!rows.length) return null;
  const r = rows[0];
  let body = r.body || '';
  if (!body && r.file && existsSync(r.file)) {
    try {
      body = readFileSync(r.file, 'utf-8');
    } catch {
      body = '';
    }
  }
  const mainBody = splitMainBody(body);
  const microThreads = parseMicroThreads(body, r.origin);
  const parsedEntries = parseMarkdownEntries(mainBody, r.origin);
  const enrichedDbEntries = entries.map((e) => {
    const wm = extractHarnessWatermark(e.body || '', e.origin || r.origin);
    return { ...e, body: wm.cleanBody, harness: wm.harness, harnessExplicit: wm.harnessExplicit };
  });
  const finalEntries = enrichedDbEntries.length ? enrichedDbEntries : parsedEntries.reverse();
  const harnessSet = new Set();
  for (const e of finalEntries) {
    if (e.harness) harnessSet.add(e.harness);
  }
  for (const mt of microThreads) {
    for (const me of mt.entries || []) {
      if (me.harness) harnessSet.add(me.harness);
    }
  }
  return {
    slug: r.slug,
    kind: r.kind,
    origin: r.origin,
    substrate: isAntigravity ? 'antigravity' : 'aether-historical',
    status: r.status,
    workspace: isAntigravity ? 'antigravity' : `aether/${r.workspace || 'omp'} (RO)`,
    opened: r.opened,
    purpose: r.purpose || '',
    file: r.file || '',
    updatedAt: Number(r.updated_at) || 0,
    pinned: isAntigravity && pinned.length > 0,
    staleness: computeStaleness(r.updated_at, r.status),
    writable: isAntigravity && r.status !== 'closed',
    harnesses: [...harnessSet],
    mainBody,
    entries: finalEntries,
    microThreads,
    objects,
    graphBridges: resolveThreadGraphBridges(r.slug, objects || []),
  };
}

export async function getThreadDetail(slug) {
  const clean = String(slug || '').trim();
  if (!clean || !/^[a-z0-9._-]+$/i.test(clean)) {
    return { ok: false, error: 'Invalid thread slug' };
  }
  const thread =
    (await queryDetailInDb(AGY_DB, clean, true)) || (await queryDetailInDb(AETHER_RO_DB, clean, false));
  if (!thread) return { ok: false, error: `Thread '${clean}' not found` };
  return redactValue({ ok: true, thread });
}

async function runAgyThreads(args) {
  const { stdout, stderr } = await execFileAsync('python3', [AGY_THREADS_CLI, ...args], {
    timeout: 20000,
    maxBuffer: 4 * 1024 * 1024,
  });
  return { stdout: (stdout || '').trim(), stderr: (stderr || '').trim() };
}

export async function appendToThread({ slug, title, tags, body }) {
  const s = String(slug || '').trim();
  const t = String(title || '').trim();
  const g = String(tags || 'antigravity,cortex').trim();
  const b = String(body || '').trim();
  if (!s || !/^[a-z0-9._-]+$/i.test(s)) return { ok: false, error: 'Invalid thread slug' };
  if (!t || !b) return { ok: false, error: 'Title and body are required' };
  if (containsSecret(`${s}\n${t}\n${g}\n${b}`)) {
    return { ok: false, error: 'THREADS_SECRET_REFUSED: remove keys, tokens, or passwords before appending' };
  }
  try {
    const res = await runAgyThreads(['append', s, t, g, b]);
    if (res.stdout.includes('REFUSED') || res.stdout.includes('NOT_FOUND') || res.stdout.includes('CLOSED')) {
      return { ok: false, error: res.stdout };
    }
    return redactValue({ ok: true, slug: s, output: res.stdout || 'appended' });
  } catch (err) {
    return { ok: false, error: err.stderr || err.message || 'agy-threads append failed' };
  }
}

export async function appendToMicroThread({ slug, name, title, tags, body }) {
  const s = String(slug || '').trim();
  const n = String(name || '').trim();
  const t = String(title || '').trim();
  const g = String(tags || 'antigravity,cortex').trim();
  const b = String(body || '').trim();
  if (!s || !/^[a-z0-9._-]+$/i.test(s)) return { ok: false, error: 'Invalid thread slug' };
  if (!n || !/^[a-z0-9._/-]+$/i.test(n)) return { ok: false, error: 'Invalid micro-thread name' };
  if (!t || !b) return { ok: false, error: 'Title and body are required' };
  if (containsSecret(`${s}\n${n}\n${t}\n${g}\n${b}`)) {
    return { ok: false, error: 'THREADS_SECRET_REFUSED: remove keys, tokens, or passwords before appending' };
  }
  try {
    const res = await runAgyThreads(['micro-append', s, n, t, g, b]);
    if (res.stdout.includes('REFUSED') || res.stdout.includes('NOT_FOUND') || res.stdout.includes('CLOSED')) {
      return { ok: false, error: res.stdout };
    }
    return redactValue({ ok: true, slug: s, micro: n, output: res.stdout || 'appended' });
  } catch (err) {
    return { ok: false, error: err.stderr || err.message || 'agy-threads micro-append failed' };
  }
}

export async function setThreadPinned({ slug, pinned }) {
  const s = String(slug || '').trim();
  if (!s || !/^[a-z0-9._-]+$/i.test(s)) return { ok: false, error: 'Invalid thread slug' };
  try {
    const res = await runAgyThreads([pinned ? 'pin' : 'unpin', s]);
    if (res.stdout.includes('REFUSED') || res.stdout.includes('LIMIT') || res.stdout.includes('NOT_FOUND')) {
      return { ok: false, error: res.stdout };
    }
    return redactValue({ ok: true, slug: s, pinned: Boolean(pinned), output: res.stdout || 'ok' });
  } catch (err) {
    return { ok: false, error: err.stderr || err.message || 'agy-threads pin failed' };
  }
}

export function threadsHealth() {
  return {
    available: existsSync(AGY_DB) || existsSync(AETHER_RO_DB),
    dbPath: AGY_DB,
    historicalRoDbPath: AETHER_RO_DB,
    cliAvailable: existsSync(AGY_THREADS_CLI),
  };
}

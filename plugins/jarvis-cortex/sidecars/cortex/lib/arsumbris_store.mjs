import { existsSync, readFileSync, readdirSync, realpathSync } from 'node:fs';
import { createConnection } from 'node:net';
import { homedir } from 'node:os';
import { basename, extname, join, relative } from 'node:path';
import { redactValue } from './redact.mjs';

function loadAgiConfig() {
  try {
    const p = join(homedir(), '.antigravity-agi', 'config.json');
    if (existsSync(p)) return JSON.parse(readFileSync(p, 'utf-8'));
  } catch {}
  return {};
}
const _AGI_CFG = loadAgiConfig();
const _DATA_ROOT = process.env.AGY_DATA_ROOT || _AGI_CFG.data_root || join(homedir(), '.antigravity-agi', 'data');
const KG_ROOT =
  process.env.AU_KG_ROOT || join(_DATA_ROOT, 'knowledge-graphs');
const AU_RUN_DIR = join(homedir(), '.arsumbris', 'au-engine', 'run');

const EXTRA_IN_PROJECT_GRAPHS = {};

const SKIP_DIRS = new Set([
  '.git',
  'node_modules',
  '.omp',
  '.arsumbris',
  'Checkpoints',
  'dist',
  'build',
  '__pycache__',
]);

const WIKILINK_RE = /\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]/g;

function fnv1a64(text) {
  let h = 0xcbf29ce484222325n;
  const prime = 0x100000001b3n;
  const mask = 0xffffffffffffffffn;
  for (const b of Buffer.from(text, 'utf8')) {
    h ^= BigInt(b);
    h = (h * prime) & mask;
  }
  return h.toString(16).padStart(16, '0');
}

function resolveAuRoot(folder) {
  if (existsSync(join(folder, '.arsumbris', 'repo.yaml'))) return folder;
  if (existsSync(join(folder, 'graph', '.arsumbris', 'repo.yaml'))) return join(folder, 'graph');
  if (existsSync(join(folder, '.arsumbris'))) return folder;
  return null;
}

export function discoverGraphs() {
  const graphs = new Map();
  if (existsSync(KG_ROOT)) {
    const entries = readdirSync(KG_ROOT, { withFileTypes: true })
      .filter((d) => d.isDirectory() && !d.name.startsWith('.'))
      .sort((a, b) => a.name.localeCompare(b.name));
    for (const d of entries) {
      const root = join(KG_ROOT, d.name);
      const auRoot = resolveAuRoot(root);
      if (auRoot) {
        graphs.set(d.name, { name: d.name, scope: 'self-contained', root, auRoot });
      }
    }
  }
  for (const [name, p] of Object.entries(EXTRA_IN_PROJECT_GRAPHS)) {
    if (existsSync(p)) {
      const auRoot = resolveAuRoot(p) || p;
      graphs.set(name, { name, scope: 'in-project', root: p, auRoot });
    }
  }
  return graphs;
}

function socketPathFor(auRoot) {
  let real = auRoot;
  try {
    real = realpathSync(auRoot);
  } catch {
    // keep raw path
  }
  return join(AU_RUN_DIR, `${fnv1a64(real)}.sock`);
}

function socketRpc(sockPath, payload, timeoutMs = 1200) {
  return new Promise((resolve, reject) => {
    if (!existsSync(sockPath)) {
      reject(new Error('socket missing'));
      return;
    }
    const client = createConnection(sockPath);
    let settled = false;
    let chunks = [];
    let expectedLen = null;

    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        client.destroy();
        reject(new Error('au-engine RPC timeout'));
      }
    }, timeoutMs);

    const finish = (err, data) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      client.destroy();
      if (err) reject(err);
      else resolve(data);
    };

    client.on('connect', () => {
      const jsonBuf = Buffer.from(JSON.stringify(payload), 'utf8');
      const hdr = Buffer.alloc(4);
      hdr.writeUInt32BE(jsonBuf.length, 0);
      client.write(Buffer.concat([hdr, jsonBuf]));
    });

    client.on('data', (chunk) => {
      chunks.push(chunk);
      const buf = Buffer.concat(chunks);
      if (expectedLen === null && buf.length >= 4) {
        expectedLen = buf.readUInt32BE(0);
      }
      if (expectedLen !== null && buf.length >= 4 + expectedLen) {
        try {
          const body = buf.subarray(4, 4 + expectedLen).toString('utf8');
          finish(null, JSON.parse(body));
        } catch (err) {
          finish(err);
        }
      }
    });

    client.on('error', (err) => finish(err));
    client.on('close', () => {
      if (!settled) finish(new Error('au-engine closed early'));
    });
  });
}

function iterMdFiles(root) {
  const out = [];
  const walk = (dir) => {
    let entries = [];
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const ent of entries) {
      if (ent.name.startsWith('.') || SKIP_DIRS.has(ent.name)) continue;
      const full = join(dir, ent.name);
      if (ent.isDirectory()) {
        walk(full);
      } else if (ent.isFile() && ent.name.endsWith('.md')) {
        out.push(full);
      }
    }
  };
  walk(root);
  out.sort();
  return out;
}

function parseFrontmatter(text) {
  if (!text.startsWith('---\n') && !text.startsWith('---\r\n')) {
    return { fm: {}, body: text, fmRaw: '' };
  }
  const normalized = text.replace(/\r\n/g, '\n');
  const end = normalized.indexOf('\n---', 4);
  if (end === -1) return { fm: {}, body: text, fmRaw: '' };
  const fmRaw = normalized.slice(4, end);
  const body = normalized.slice(end + 4).replace(/^\n+/, '');
  const fm = {};
  for (const line of fmRaw.split('\n')) {
    if (!line || line.startsWith(' ') || line.startsWith('-')) continue;
    const idx = line.indexOf(':');
    if (idx === -1) continue;
    const k = line.slice(0, idx).trim();
    const v = line.slice(idx + 1).trim().replace(/^['"]|['"]$/g, '');
    fm[k] = v;
  }
  return { fm, body, fmRaw };
}

function extractWikilinks(text) {
  const seen = new Set();
  for (const m of text.matchAll(WIKILINK_RE)) {
    const raw = m[1].trim();
    if (raw) seen.add(raw);
  }
  return [...seen];
}

function getTypeNames(auRoot) {
  const typeDir = join(auRoot, 'type');
  if (!existsSync(typeDir)) return [];
  try {
    return readdirSync(typeDir)
      .filter((f) => f.endsWith('.type.yaml'))
      .map((f) => f.replace(/\.type\.yaml$/, ''))
      .sort();
  } catch {
    return [];
  }
}

export async function listGraphs() {
  const graphs = discoverGraphs();
  const rows = await Promise.all(
    [...graphs.values()].map(async (g) => {
      const sock = socketPathFor(g.auRoot);
      let daemonLive = false;
      let nodes = null;
      let edges = null;
      let ownDiagnostics = null;
      try {
        const [ov, dc] = await Promise.all([
          socketRpc(sock, { read: 'overview' }, 700),
          socketRpc(sock, { read: 'diagnostic_counts', scope: 'own' }, 700),
        ]);
        const gs = ov?.result?.overview?.graph_shape || {};
        nodes = gs.nodes ?? gs.node_count ?? null;
        edges = gs.edges ?? gs.edge_count ?? null;
        ownDiagnostics = dc?.result?.diagnostic_counts?.total ?? null;
        daemonLive = true;
      } catch {
        daemonLive = false;
      }

      const mdFiles = iterMdFiles(g.auRoot);
      const types = getTypeNames(g.auRoot);
      const sourceHubs = mdFiles.filter((p) => relative(g.auRoot, p).startsWith('sources/')).length;
      let tldr = '';
      const readme = join(g.auRoot, 'README.md');
      if (existsSync(readme)) {
        try {
          const { fm, body } = parseFrontmatter(readFileSync(readme, 'utf8').slice(0, 2000));
          tldr = fm.tldr || body.split('\n').find((l) => l.trim() && !l.startsWith('#')) || '';
        } catch {
          tldr = '';
        }
      }
      return {
        graph: g.name,
        scope: g.scope,
        auRoot: g.auRoot,
        daemonLive,
        mdFiles: mdFiles.length,
        types,
        typeCount: types.length,
        sourceHubs,
        nodes: nodes ?? mdFiles.length,
        edges,
        ownDiagnostics,
        tldr: String(tldr).slice(0, 220),
      };
    })
  );

  return redactValue({
    ok: true,
    totalGraphs: rows.length,
    graphs: rows,
  });
}

function buildGraphModel(g) {
  const mdFiles = iterMdFiles(g.auRoot);
  const declaredTypes = getTypeNames(g.auRoot);
  const cards = [];
  const lookup = new Map();

  for (const absPath of mdFiles) {
    const relPath = relative(g.auRoot, absPath).replace(/\\/g, '/');
    const stem = basename(absPath, extname(absPath));
    let raw = '';
    try {
      raw = readFileSync(absPath, 'utf8');
    } catch {
      continue;
    }
    const { fm, body } = parseFrontmatter(raw);
    const h1 = body.split('\n').find((l) => l.startsWith('# '))?.replace(/^#\s+/, '').trim();
    const id = fm.id || stem;
    let column = fm.type || '';
    if (!column) {
      if (relPath.startsWith('sources/')) column = 'Source Hubs';
      else if (relPath === 'README.md' || relPath === 'INDEX.md' || !relPath.includes('/')) {
        column = 'Root & Guides';
      } else {
        column = relPath.split('/')[0] || 'Cards';
      }
    }
    const wikilinks = extractWikilinks(`${fm.members || ''}\n${body}`);
    const tldr =
      fm.tldr ||
      fm.statement ||
      body
        .split('\n')
        .find((l) => l.trim() && !l.startsWith('#') && !l.startsWith('---')) ||
      '';

    const card = {
      key: relPath,
      id,
      stem,
      title: fm.title || fm.name || h1 || id,
      type: fm.type || (relPath.startsWith('sources/') ? 'source-hub' : 'doc'),
      column,
      relPath,
      absPath,
      anchor: fm.anchor || '',
      tldr: tldr.slice(0, 240),
      wikilinks,
      outgoing: [],
      incoming: [],
    };
    cards.push(card);

    for (const k of [relPath, relPath.replace(/\.md$/, ''), stem, id]) {
      if (k) lookup.set(k.toLowerCase(), card.key);
    }
  }

  // Strictly isolated link resolution within THIS graph only (zero spillover!)
  const byKey = new Map(cards.map((c) => [c.key, c]));
  let resolvedEdges = 0;
  for (const card of cards) {
    const seenOut = new Set();
    for (const target of card.wikilinks) {
      const clean = target.replace(/\.md$/, '').trim().toLowerCase();
      const targetKey = lookup.get(clean) || lookup.get(basename(clean));
      if (!targetKey || targetKey === card.key || seenOut.has(targetKey)) continue;
      seenOut.add(targetKey);
      const targetCard = byKey.get(targetKey);
      card.outgoing.push({ key: targetKey, id: targetCard.id, title: targetCard.title, column: targetCard.column });
      targetCard.incoming.push({ key: card.key, id: card.id, title: card.title, column: card.column });
      resolvedEdges += 1;
    }
  }

  // Column ordering: declared types first, then remaining types, then Source Hubs, then Root & Guides
  const colCounts = new Map();
  for (const c of cards) {
    colCounts.set(c.column, (colCounts.get(c.column) || 0) + 1);
  }
  const orderedCols = [];
  for (const t of declaredTypes) {
    if (colCounts.has(t)) orderedCols.push(t);
  }
  for (const col of [...colCounts.keys()].sort()) {
    if (!orderedCols.includes(col) && col !== 'Source Hubs' && col !== 'Root & Guides') {
      orderedCols.push(col);
    }
  }
  if (colCounts.has('Source Hubs')) orderedCols.push('Source Hubs');
  if (colCounts.has('Root & Guides')) orderedCols.push('Root & Guides');

  return {
    declaredTypes,
    columns: orderedCols.map((name) => ({ name, count: colCounts.get(name) || 0 })),
    cards,
    resolvedEdges,
  };
}

function resolveGraph(name) {
  const graphs = discoverGraphs();
  if (graphs.has(name)) return graphs.get(name);
  const low = String(name || '').trim().toLowerCase();
  for (const g of graphs.values()) {
    if (g.name.toLowerCase() === low) return g;
  }
  return null;
}

export async function getGraphData(graphName) {
  const g = resolveGraph(graphName);
  if (!g) {
    return { ok: false, error: `Isolated Ars Umbris graph '${graphName}' not found` };
  }

  const model = buildGraphModel(g);
  const sock = socketPathFor(g.auRoot);
  let engineStats = { daemonLive: false, nodes: model.cards.length, edges: model.resolvedEdges, ownDiagnostics: null };
  try {
    const [ov, dc] = await Promise.all([
      socketRpc(sock, { read: 'overview' }, 900),
      socketRpc(sock, { read: 'diagnostic_counts', scope: 'own' }, 900),
    ]);
    const gs = ov?.result?.overview?.graph_shape || {};
    engineStats = {
      daemonLive: true,
      nodes: gs.nodes ?? gs.node_count ?? model.cards.length,
      edges: gs.edges ?? gs.edge_count ?? model.resolvedEdges,
      ownDiagnostics: dc?.result?.diagnostic_counts?.total ?? 0,
      components: gs.components ?? null,
    };
  } catch {
    // Fallback cleanly to local markdown graph stats
  }

  return redactValue({
    ok: true,
    graph: g.name,
    scope: g.scope,
    auRoot: g.auRoot,
    stats: engineStats,
    columns: model.columns,
    cards: model.cards,
  });
}

export async function getGraphCard(graphName, cardRef) {
  const g = resolveGraph(graphName);
  if (!g) {
    return { ok: false, error: `Isolated Ars Umbris graph '${graphName}' not found` };
  }
  const model = buildGraphModel(g);
  const target = String(cardRef || '').trim().replace(/^\/+/, '').toLowerCase();
  const card = model.cards.find(
    (c) =>
      c.key.toLowerCase() === target ||
      c.key.replace(/\.md$/, '').toLowerCase() === target ||
      c.id.toLowerCase() === target ||
      c.stem.toLowerCase() === target
  );
  if (!card) {
    return { ok: false, error: `Card '${cardRef}' not found in isolated graph '${g.name}'` };
  }

  const raw = readFileSync(card.absPath, 'utf8');
  const { fm, body, fmRaw } = parseFrontmatter(raw);

  // Build 2-hop neighborhood within the same isolated graph
  const byKey = new Map(model.cards.map((c) => [c.key, c]));
  const hop1Keys = new Set([
    ...card.outgoing.map((n) => n.key),
    ...card.incoming.map((n) => n.key),
  ]);
  const hop2Map = new Map();
  for (const k1 of hop1Keys) {
    const n1 = byKey.get(k1);
    if (!n1) continue;
    for (const n2 of [...n1.outgoing, ...n1.incoming]) {
      if (n2.key !== card.key && !hop1Keys.has(n2.key) && !hop2Map.has(n2.key)) {
        hop2Map.set(n2.key, { key: n2.key, id: n2.id, title: n2.title, via: n1.id });
      }
    }
  }

  // Enrich with live au-engine references if socket available
  let engineRefs = null;
  const sock = socketPathFor(g.auRoot);
  try {
    const [rOut, rIn] = await Promise.all([
      socketRpc(sock, { read: 'references_out', path: card.relPath }, 700),
      socketRpc(sock, { read: 'references_in', path: card.relPath }, 700),
    ]);
    engineRefs = {
      out: rOut?.result?.references_out || [],
      in: rIn?.result?.references_in || [],
    };
  } catch {
    engineRefs = null;
  }

  return redactValue({
    ok: true,
    graph: g.name,
    card: {
      ...card,
      frontmatter: fm,
      frontmatterRaw: fmRaw,
      body,
      hop2: [...hop2Map.values()].slice(0, 24),
      engineRefs,
    },
  });
}

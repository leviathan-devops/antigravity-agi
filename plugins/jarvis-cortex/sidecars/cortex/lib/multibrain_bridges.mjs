import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

function _loadAgiCfg() {
  try {
    const p = join(homedir(), '.antigravity-agi', 'config.json');
    if (existsSync(p)) return JSON.parse(readFileSync(p, 'utf-8'));
  } catch {}
  return {};
}
const _DATA_ROOT = process.env.AGY_DATA_ROOT || _loadAgiCfg().data_root || join(homedir(), '.antigravity-agi', 'data');

const CONTEXT_GRAPHS_ROOT =
  process.env.AGY_CONTEXT_GRAPHS_ROOT ||
  join(_DATA_ROOT, 'context-graphs');
const CODEBASE_GRAPHS_ROOT =
  process.env.AGY_CODEBASE_GRAPHS_ROOT ||
  join(_DATA_ROOT, 'codebase-graphs');
const AU_GRAPHS_ROOT =
  process.env.AGY_AU_GRAPHS_ROOT ||
  join(_DATA_ROOT, 'knowledge-graphs');

function readJsonSafe(p) {
  try {
    if (!existsSync(p)) return null;
    return JSON.parse(readFileSync(p, 'utf-8'));
  } catch {
    return null;
  }
}

export function getSemanticaSummary(project) {
  const pdir = join(CONTEXT_GRAPHS_ROOT, project);
  const gpath = join(pdir, 'context_graph.json');
  const lpath = join(pdir, 'lifecycle_state.json');
  if (!existsSync(gpath)) return null;
  const g = readJsonSafe(gpath);
  const lf = readJsonSafe(lpath);
  const decs = lf?.decisions || {};
  const counts = { SEALED: 0, PROVISIONAL: 0, OVERRIDDEN: 0 };
  for (const r of Object.values(decs)) {
    const k = String(r?.lifecycle || 'SEALED');
    counts[k] = (counts[k] || 0) + 1;
  }
  const nodes = Array.isArray(g?.nodes) ? g.nodes.length : Object.keys(g?.nodes || {}).length;
  const edges = Array.isArray(g?.edges) ? g.edges.length : Array.isArray(g?.links) ? g.links.length : 0;
  return {
    project,
    exists: true,
    nodes,
    edges,
    decisions: Object.keys(decs).length,
    counts,
  };
}

export function getGraphifySummary(project) {
  const pdir = join(CODEBASE_GRAPHS_ROOT, project);
  if (!existsSync(pdir)) return null;
  const snapshots = [];
  for (const name of readdirSync(pdir).sort()) {
    if (name.startsWith('.') || name.startsWith('_')) continue;
    const sdir = join(pdir, name);
    try {
      if (!statSync(sdir).isDirectory()) continue;
    } catch {
      continue;
    }
    const meta = readJsonSafe(join(sdir, 'meta.json'));
    if (meta) snapshots.push(meta);
  }
  if (!snapshots.length) return null;
  const working = snapshots.find((s) => s.snapshot === 'working-src') || snapshots[0];
  const baseline = snapshots.find((s) => String(s.snapshot || '').includes('baseline')) || null;
  return {
    project,
    exists: true,
    snapshotCount: snapshots.length,
    snapshots: snapshots.map((s) => ({
      snapshot: s.snapshot,
      nodes: s.nodes || 0,
      edges: s.edges || 0,
      gitHead: String(s.git_head || '').slice(0, 7),
    })),
    working,
    baseline,
  };
}

export function getAuGraphSummary(graphName) {
  const cardsDir = join(AU_GRAPHS_ROOT, graphName, 'cards');
  if (!existsSync(cardsDir)) return null;
  try {
    const cards = readdirSync(cardsDir).filter((f) => f.endsWith('.md')).length;
    return { graph: graphName, exists: true, cards };
  } catch {
    return null;
  }
}

export function resolveThreadGraphBridges(slug, threadObjects = []) {
  const bridges = [];
  const seenKeys = new Set();

  for (const obj of threadObjects || []) {
    if (obj.kind !== 'graph-bridge') continue;
    let data = {};
    try {
      data = typeof obj.data === 'string' ? JSON.parse(obj.data) : obj.data || {};
    } catch {
      data = {};
    }
    const plane = String(data.plane || obj.okey || '').toLowerCase();
    const key = `${plane}:${data.project || data.au_graph || obj.okey}`;
    if (seenKeys.has(key)) continue;
    seenKeys.add(key);

    const item = {
      okey: obj.okey,
      plane,
      label: data.label || obj.okey,
      badge: data.badge || '',
      tone: data.tone || 'blue',
      url: obj.path || data.url || '',
      sidecarId: data.sidecarId || '',
      sidecarPath: data.sidecarPath || '/',
      inCortexAction: data.inCortexAction || '',
      inCortexTarget: data.inCortexTarget || '',
      live: true,
    };

    if (plane === 'semantica' && data.project) {
      const s = getSemanticaSummary(data.project);
      if (s) {
        item.badge = `${s.counts.SEALED}S/${s.counts.PROVISIONAL}P · ${s.nodes}n`;
        item.tone = s.counts.PROVISIONAL > 0 ? 'amber' : 'green';
      } else {
        item.badge = 'unseeded';
        item.live = false;
      }
    } else if (plane === 'graphify' && data.project) {
      const g = getGraphifySummary(data.project);
      if (g && g.working) {
        item.badge = `${g.working.snapshot} (${g.working.nodes}n) · ${g.snapshotCount} snaps`;
        item.tone = 'cyan';
      } else {
        item.badge = 'unbuilt';
        item.live = false;
      }
    } else if (plane === 'graphify-diff' && data.project) {
      const g = getGraphifySummary(data.project);
      if (g && g.baseline && g.working) {
        item.badge = `${g.baseline.snapshot} ↔ ${g.working.snapshot}`;
        item.tone = 'purple';
      } else {
        item.badge = 'diff';
        item.tone = 'purple';
      }
    } else if (plane === 'ars-umbris' && data.au_graph) {
      const au = getAuGraphSummary(data.au_graph);
      if (au) {
        item.badge = `${au.graph} (${au.cards}c)`;
        item.tone = 'indigo';
      }
    } else if (plane === 'tencentdb') {
      item.badge = data.badge || 'Hot RAM · :8420';
      item.tone = 'teal';
    }
    bridges.push(item);
  }

  // Merge declarative project bridge mapping (`CONTEXT_GRAPHS/_thread_bridges.json`) + auto-discovery
  const bridgeCfg = readJsonSafe(join(CONTEXT_GRAPHS_ROOT, '_thread_bridges.json')) || {};
  const mapped = (bridgeCfg.threads || {})[slug] || {};
  const projectSlug = mapped.project || String(slug || '').replace(/-build-log$/, '');
  const auGraphName = mapped.au_graph || '';
  const tdaiProj = mapped.tdai_project || projectSlug;

  const sem = projectSlug ? getSemanticaSummary(projectSlug) : null;
  if (sem && !seenKeys.has(`semantica:${projectSlug}`)) {
    seenKeys.add(`semantica:${projectSlug}`);
    bridges.push({
      okey: `semantica:${projectSlug}`,
      plane: 'semantica',
      label: 'Semantica',
      badge: `${sem.counts.SEALED}S/${sem.counts.PROVISIONAL}P · ${sem.nodes}n`,
      tone: sem.counts.PROVISIONAL > 0 ? 'amber' : 'green',
      url: `sidecar://semantica-studio/studio/?project=${encodeURIComponent(projectSlug)}`,
      sidecarId: 'semantica-studio/studio',
      sidecarPath: `/?project=${encodeURIComponent(projectSlug)}`,
      live: true,
    });
  }

  const grp = projectSlug ? getGraphifySummary(projectSlug) : null;
  if (grp && grp.working && !seenKeys.has(`graphify:${projectSlug}`)) {
    seenKeys.add(`graphify:${projectSlug}`);
    bridges.push({
      okey: `graphify:${projectSlug}`,
      plane: 'graphify',
      label: 'Graphify',
      badge: `${grp.working.snapshot} (${grp.working.nodes}n) · ${grp.snapshotCount}s`,
      tone: 'cyan',
      url: `sidecar://graphify-studio/studio/?project=${encodeURIComponent(projectSlug)}&snapshot=${encodeURIComponent(grp.working.snapshot)}`,
      sidecarId: 'graphify-studio/studio',
      sidecarPath: `/?project=${encodeURIComponent(projectSlug)}&snapshot=${encodeURIComponent(grp.working.snapshot)}`,
      live: true,
    });
    if (grp.baseline && !seenKeys.has(`graphify-diff:${projectSlug}`)) {
      seenKeys.add(`graphify-diff:${projectSlug}`);
      bridges.push({
        okey: `graphify-diff:${projectSlug}`,
        plane: 'graphify-diff',
        label: 'Diff Fable↔V4',
        badge: `${grp.baseline.snapshot} ↔ ${grp.working.snapshot}`,
        tone: 'purple',
        url: `sidecar://graphify-studio/studio/?project=${encodeURIComponent(projectSlug)}&view=diff&a=${encodeURIComponent(grp.baseline.snapshot)}&b=${encodeURIComponent(grp.working.snapshot)}`,
        sidecarId: 'graphify-studio/studio',
        sidecarPath: `/?project=${encodeURIComponent(projectSlug)}&view=diff&a=${encodeURIComponent(grp.baseline.snapshot)}&b=${encodeURIComponent(grp.working.snapshot)}`,
        live: true,
      });
    }
  }

  const au = auGraphName ? getAuGraphSummary(auGraphName) : null;
  if (au && !seenKeys.has(`ars-umbris:${auGraphName}`)) {
    seenKeys.add(`ars-umbris:${auGraphName}`);
    bridges.push({
      okey: `ars-umbris:${auGraphName}`,
      plane: 'ars-umbris',
      label: 'Ars Umbris',
      badge: `${au.graph} (${au.cards}c)`,
      tone: 'indigo',
      url: 'sidecar://ars-umbris-studio/studio/',
      sidecarId: 'ars-umbris-studio/studio',
      sidecarPath: '/',
      inCortexAction: 'au',
      inCortexTarget: au.graph,
      live: true,
    });
  }

  if ((sem || grp || au) && !seenKeys.has(`tencentdb:${tdaiProj}`)) {
    seenKeys.add(`tencentdb:${tdaiProj}`);
    bridges.push({
      okey: `tencentdb:${tdaiProj}`,
      plane: 'tencentdb',
      label: 'TencentDB',
      badge: 'Hot RAM · :8420',
      tone: 'teal',
      url: 'sidecar://tencentdb-studio/studio/',
      sidecarId: 'tencentdb-studio/studio',
      sidecarPath: '/',
      inCortexAction: 'kb',
      inCortexTarget: tdaiProj,
      live: true,
    });
  }

  return bridges;
}

export function getMultibrainOverview() {
  const semantica = [];
  if (existsSync(CONTEXT_GRAPHS_ROOT)) {
    for (const name of readdirSync(CONTEXT_GRAPHS_ROOT).sort()) {
      if (name.startsWith('.') || name.startsWith('_')) continue;
      const s = getSemanticaSummary(name);
      if (s) semantica.push(s);
    }
  }
  const graphify = [];
  if (existsSync(CODEBASE_GRAPHS_ROOT)) {
    for (const name of readdirSync(CODEBASE_GRAPHS_ROOT).sort()) {
      if (name.startsWith('.') || name.startsWith('_')) continue;
      const g = getGraphifySummary(name);
      if (g) graphify.push(g);
    }
  }
  return { ok: true, semantica, graphify };
}

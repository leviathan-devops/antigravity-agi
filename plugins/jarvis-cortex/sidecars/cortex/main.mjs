import { readFileSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Response, SidecarApp } from 'sidecar_sdk';
import { discoverGraphs, getGraphCard, getGraphData, listGraphs } from './lib/arsumbris_store.mjs';
import { getContextSnapshot } from './lib/context_store.mjs';
import { getMultibrainOverview } from './lib/multibrain_bridges.mjs';
import { decideMailboxProposal, getMailboxState } from './lib/mailbox_store.mjs';
import { getRsiAndProfile } from './lib/rsi_store.mjs';
import { getActiveSwarms } from './lib/swarm_store.mjs';
import { getTdaiHealth, listCSAs, listKBCards } from './lib/tdai_store.mjs';
import {
  appendToMicroThread,
  appendToThread,
  getThreadDetail,
  getThreadsSnapshot,
  setThreadPinned,
  threadsHealth,
} from './lib/threads_store.mjs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = join(__dirname, '..', '..');

const STATIC = {
  '/styles.css': [join(__dirname, 'styles.css'), 'text/css; charset=utf-8'],
  '/app.js': [join(__dirname, 'app.js'), 'application/javascript; charset=utf-8'],
  '/assets/logo.svg': [join(PLUGIN_ROOT, 'assets', 'logo.svg'), 'image/svg+xml'],
};

function assetQuery(filePath) {
  const tok = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';
  let rev = Date.now();
  try {
    rev = Math.floor(statSync(filePath).mtimeMs);
  } catch {
    // ignore
  }
  const qs = new URLSearchParams();
  if (tok) qs.set('token', tok);
  qs.set('v', String(rev));
  return `?${qs.toString()}`;
}

function renderIndexPage() {
  const tok = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';
  const preloadQs = tok ? `?token=${encodeURIComponent(tok)}` : '';
  const cssQs = assetQuery(join(__dirname, 'styles.css'));
  const jsQs = assetQuery(join(__dirname, 'app.js'));
  const logoQs = assetQuery(join(PLUGIN_ROOT, 'assets', 'logo.svg'));
  let html = readFileSync(join(__dirname, 'index.html'), 'utf-8');
  const tokenScript = `<script>window.__AGY_SIDECAR_TOKEN__=${JSON.stringify(tok)};</script>`;
  html = html
    .replace('<!--SIDECAR_TOKEN_BRIDGE-->', tokenScript)
    .replace('src="/preload.js"', `src="/preload.js${preloadQs}"`)
    .replace('href="/styles.css"', `href="/styles.css${cssQs}"`)
    .replace('src="/app.js"', `src="/app.js${jsQs}"`)
    .replace('src="/assets/logo.svg"', `src="/assets/logo.svg${logoQs}"`);
  return new Response(html, {
    contentType: 'text/html; charset=utf-8',
    headers: { 'Cache-Control': 'no-store' },
  });
}

const app = new SidecarApp();

app.page('/', () => renderIndexPage());

for (const [route, [filePath, contentType]] of Object.entries(STATIC)) {
  app.api(
    route,
    () =>
      new Response(readFileSync(filePath, 'utf-8'), {
        contentType,
        headers: { 'Cache-Control': 'no-store', 'Access-Control-Allow-Origin': '*' },
      }),
    'GET'
  );
}

// Health
app.api(
  '/api/v1/health',
  async () => {
    const [au, tdai] = await Promise.all([listGraphs(), getTdaiHealth()]);
    const th = threadsHealth();
    const mb = getMailboxState();
    const sw = getActiveSwarms(app.config.conversationId || '');
    return {
      ok: true,
      service: 'jarvis-cortex',
      threads: th.available,
      threads_cli: th.cliAvailable,
      arsumbris_graphs: au.totalGraphs || 0,
      tdai_csas: tdai.csaCount || 0,
      tdai_kb: tdai.kbCount || 0,
      tdai_server_online: tdai.serverOnline,
      mailbox_pending: mb.counts.pending,
      mailbox_quota: `${mb.usedToday}/${mb.dailyCap}`,
      swarms_found: sw.totalSwarms,
    };
  },
  'GET'
);

// Tab 1: Threads Kanban-Graph
app.api('/api/v1/threads', async () => getThreadsSnapshot(), 'GET');

app.api('/api/v1/threads/detail', async (data) => getThreadDetail(data.slug), 'GET');

app.api('/api/v1/threads/append', async (data) => appendToThread(data), 'POST');

app.api('/api/v1/threads/micro-append', async (data) => appendToMicroThread(data), 'POST');

app.api('/api/v1/threads/pin', async (data) => setThreadPinned(data), 'POST');

// Tab 2A: Ars Umbris Isolated Canon (Strictly Read-Only)
app.api('/api/v1/au/graphs', async () => listGraphs(), 'GET');

app.api(
  '/api/v1/au/graph',
  async (data) => getGraphData(data.name || data.graph || ''),
  'GET'
);

const graphRouteNames = new Set([
  'JESL',
  'Aether_Knowledge',
  'AetherMachine',
  'AetherCircuit',
  'ASS',
  'Bend',
  'GoalCards',
  'MPSE',
  'example_app_VISION_M1',
  'opencode2-canon',
  'jarvis-intelligence',
  'canvas-app-au',
  'example-project',
  ...discoverGraphs().keys(),
]);
for (const gName of graphRouteNames) {
  app.api(`/api/v1/au/graph/${gName}`, async () => getGraphData(gName), 'GET');
}

app.api(
  '/api/v1/au/card',
  async (data) => getGraphCard(data.graph || '', data.card || ''),
  'GET'
);

// Tab 2B: TencentDB First-Class CSAs & Active KB
app.api('/api/v1/tdai/csa', async (data) => listCSAs(data.q || ''), 'GET');

app.api('/api/v1/tdai/kb', async (data) => listKBCards(data.q || '', data.project || ''), 'GET');

// Tab 2C: 5/Day Ars Umbris Mailbox
app.api('/api/v1/mailbox', async () => getMailboxState(), 'GET');

app.api(
  '/api/v1/mailbox/decide',
  async (data) => decideMailboxProposal(data.file, data.decision),
  'POST'
);

// Tab 3: Swarm Micro-Inspector
app.api(
  '/api/v1/swarm/active',
  async (data) => {
    const conv = data.conversationId || app.config.conversationId || '';
    const res = getActiveSwarms(conv);
    if (data.swarmId) {
      const picked = res.allSwarms.find((s) => s.conversationId === data.swarmId);
      if (picked) res.active = picked;
    }
    return res;
  },
  'GET'
);

// Tab 4: RSI Cycles & Operator Cognitive Profile
app.api('/api/v1/rsi', async () => getRsiAndProfile(), 'GET');

// Live Context Window, Compaction, & Working-Memory Telemetry
app.api(
  '/api/v1/context',
  async (data) => getContextSnapshot(data.conversationId || app.config.conversationId || ''),
  'GET'
);

// 5-Plane Multi-Brain Overview (Semantica Context Graphs + Graphify Multi-Snapshot Codebase Graphs)
app.api('/api/v1/multibrain/bridges', async () => getMultibrainOverview(), 'GET');

app.run();

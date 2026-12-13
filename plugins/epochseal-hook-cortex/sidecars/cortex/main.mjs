import { readFileSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Response, SidecarApp } from 'sidecar_sdk';
import {
  getAuditSnapshot,
  getFsmSnapshot,
  getHealthSnapshot,
  getPipelineSnapshot,
  getWireSnapshot,
} from './lib/hook_store.mjs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = join(__dirname, '..', '..');

const STATIC = {
  '/styles.css': [join(__dirname, 'styles.css'), 'text/css; charset=utf-8'],
  '/app.js': [join(__dirname, 'app.js'), 'application/javascript; charset=utf-8'],
  '/assets/logo.svg': [join(PLUGIN_ROOT, 'assets', 'logo.svg'), 'image/svg+xml'],
  '/favicon.ico': [join(PLUGIN_ROOT, 'assets', 'logo.svg'), 'image/svg+xml'],
};

function assetQuery(filePath) {
  const tok = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';
  let rev = Date.now();
  try {
    rev = Math.floor(statSync(filePath).mtimeMs);
  } catch (err) {
    console.error(`[cortex.main] statSync(${filePath}) error:`, err?.message || err);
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

function jsonNoStore(obj) {
  return new Response(JSON.stringify(obj), {
    contentType: 'application/json; charset=utf-8',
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

app.api('/api/v1/health', async () => jsonNoStore(getHealthSnapshot()), 'GET');
app.api('/api/v1/pipeline', async () => jsonNoStore(getPipelineSnapshot()), 'GET');
app.api(
  '/api/v1/fsm',
  async (data) => jsonNoStore(getFsmSnapshot(data?.sessionId || app.config.conversationId || '')),
  'GET'
);
app.api('/api/v1/audit', async () => jsonNoStore(getAuditSnapshot()), 'GET');
app.api('/api/v1/wire', async (data) => jsonNoStore(getWireSnapshot(data?.q || '')), 'GET');

app.run();

import { readFileSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Response, SidecarApp } from 'sidecar_sdk';
import {
  capturePane,
  inspectContainerTelemetry,
  listContainers,
  sendContainerInput,
} from './lib/containers.mjs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = join(__dirname, '..', '..');

const app = new SidecarApp();

function assetVersion(filePath) {
  try {
    return String(Math.floor(statSync(filePath).mtimeMs));
  } catch {
    return '1';
  }
}

function renderIndexHtml() {
  const tok = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || '';
  const qTok = tok ? `token=${encodeURIComponent(tok)}&` : '';
  const cssV = assetVersion(join(__dirname, 'styles.css'));
  const appV = assetVersion(join(__dirname, 'app.js'));
  const logoV = assetVersion(join(PLUGIN_ROOT, 'assets', 'logo.svg'));

  let html = readFileSync(join(__dirname, 'index.html'), 'utf8');
  const bridge = `<script>window.__AGY_SIDECAR_TOKEN__ = ${JSON.stringify(tok)};</script>`;
  html = html.replace('<!--SIDECAR_TOKEN_BRIDGE-->', bridge);
  html = html.replace('src="/preload.js"', `src="/preload.js?${qTok}v=1"`);
  html = html.replace('href="/styles.css"', `href="/styles.css?${qTok}v=${cssV}"`);
  html = html.replace('src="/app.js"', `src="/app.js?${qTok}v=${appV}"`);
  html = html.replace('src="/assets/logo.svg"', `src="/assets/logo.svg?${qTok}v=${logoV}"`);

  return new Response(html, {
    contentType: 'text/html; charset=utf-8',
    headers: { 'Cache-Control': 'no-store' },
  });
}

function jsonResp(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    contentType: 'application/json; charset=utf-8',
    headers: { 'Cache-Control': 'no-store' },
  });
}

const STATIC = {
  '/styles.css': [join(__dirname, 'styles.css'), 'text/css; charset=utf-8'],
  '/app.js': [join(__dirname, 'app.js'), 'application/javascript; charset=utf-8'],
  '/assets/logo.svg': [join(PLUGIN_ROOT, 'assets', 'logo.svg'), 'image/svg+xml'],
};

app.page('/', () => renderIndexHtml());

for (const [route, [filePath, contentType]] of Object.entries(STATIC)) {
  app.api(
    route,
    () =>
      new Response(readFileSync(filePath, 'utf8'), {
        contentType,
        headers: { 'Cache-Control': 'no-store', 'Access-Control-Allow-Origin': '*' },
      }),
    'GET'
  );
}

app.api(
  '/api/v1/containers',
  (data) => {
    const convId = String(data?.conversationId || '').trim();
    return jsonResp(listContainers(convId));
  },
  'GET'
);

app.api(
  '/api/v1/pane',
  (data) => {
    const name = String(data?.container || '').trim();
    const convId = String(data?.conversationId || '').trim();
    if (!name) return jsonResp({ ok: false, error: 'CONTAINER_REQUIRED' }, 400);
    return jsonResp(capturePane(name, convId));
  },
  'GET'
);

app.api(
  '/api/v1/telemetry',
  (data) => {
    const name = String(data?.container || '').trim();
    const convId = String(data?.conversationId || '').trim();
    if (!name) return jsonResp({ ok: false, error: 'CONTAINER_REQUIRED' }, 400);
    return jsonResp(inspectContainerTelemetry(name, convId));
  },
  'GET'
);

app.api(
  '/api/v1/input',
  (data) => {
    const name = String(data?.container || '').trim();
    if (!name) return jsonResp({ ok: false, error: 'CONTAINER_REQUIRED' }, 400);
    return jsonResp(sendContainerInput(name, data || {}));
  },
  'POST'
);

app.run();

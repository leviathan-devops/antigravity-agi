---
name: antigravity-sidecar-plugin-verify
description: Mandatory build, hot-reload, and mechanical verification protocol for every Antigravity UI Sidecar Plugin. Enforces atomic write ordering (manifests LAST), DeepMind token-forwarding + no-store HTML bridge, zero shadcn CSS variable collisions, real sidecar_sdk spawning behind a strict 401-enforcing gateway proxy inside a cross-origin iframe with host theme-change injection, interactive tab sweep, and opened PNG pixel inspection. MUST run before declaring ANY Antigravity sidecar UI plugin done.
---

# Antigravity Sidecar Plugin Verification Law

NEVER verify an Antigravity UI sidecar plugin against a fake mock `http.createServer` or unauthenticated loopback `curl`. Antigravity Desktop serves every sidecar behind an authenticated per-sidecar gateway (`gateway.go`) under custom scheme `plugin://<id>-<port>/` inside a persistent Electron iframe that injects host shadcn CSS variables via `sidecar_sdk/preload.js` (`theme-change`).

## Mandatory 5-Rule Build Contract (Before Verification)

0. **Gate 0 — `UPSTREAM_ORIGIN` (Build `X`, Never Substitute Wrapper `Y`):**
   - Before writing a single plugin file for an installed upstream tool/repo (e.g., TencentDB `MemoryPanel`, Ars Umbris `au-host`, CanvasApp, example-project), **READ the upstream repository UI source first**.
   - If upstream ships a native UI, you MUST reverse-proxy / mount the **verbatim upstream UI** (DeepMind `mujoco_studio/main.mjs` pattern: HTTP reverse-proxy + injected `<head>` token bridge). Building a lookalike wrapper (`index.html`/`styles.css`/`app.js`) is **FORBIDDEN** and mechanically blocked by `PreToolUse` (`UPSTREAM_RECON_REQUIRED` / `UPSTREAM_UI_SUBSTITUTION_REFUSED`).
   - If an upstream desktop UI hits an unbridgeable Electron/native boundary, STOP and show the exact `file:line` blocker to the operator BEFORE writing any custom UI.

1. **Atomic File Write Order (Prevent Premature Hot-Spawn Crash Loops):**
   - Antigravity hot-watches `~/.gemini/config/plugins/`. The instant `plugin.json` and `sidecar.json` exist, `sidecar_manager.go` spawns `main.mjs` and Electron eagerly mounts the persistent iframe.
   - **ALWAYS** write `assets/`, `package.json`, `lib/*.mjs`, `main.mjs`, `index.html`, `styles.css`, `app.js` **FIRST** (or stage in a temp folder outside `~/.gemini/config/plugins/` and move atomically).
   - Write `sidecar.json` and `plugin.json` **LAST**.
   - To trigger a clean hot-reload of an already-installed plugin WITHOUT restarting Antigravity Desktop: write all updated code/UI files FIRST, verify them via `verify_sidecar_plugin.py`, and ONLY THEN bump `"version"` in `plugin.json` (and optional `env.STUDIO_REV` in `sidecar.json`) so `language_server` cleanly restarts the sidecar on a fresh gateway port and Electron mounts a fresh iframe.

2. **Server-Side Token Bridge & `Cache-Control: no-store` (`main.mjs`):**
   - Never gate `app.run()` behind fragile `fileURLToPath(import.meta.url) === process.argv[1]` checks — put store helpers in `lib/*.mjs` and call `app.run()` unconditionally.
   - `app.page('/')` MUST return `new Response(html, { contentType: 'text/html; charset=utf-8', headers: { 'Cache-Control': 'no-store' } })`.
   - Inject `window.__AGY_SIDECAR_TOKEN__ = process.env.ANTIGRAVITY_SIDECAR_UI_TOKEN || ''` AND append `?token=<token>&v=<mtime>` to `/preload.js`, `/styles.css`, `/app.js`, and `/assets/*` URLs inside rendered HTML.
   - Every API response MUST carry `Cache-Control: no-store`.

3. **Bulletproof Frontend Fetch & Visible Error Diagnostics (`index.html` + `app.js`):**
   - Resolve token as `params.get('token') || params.get('_sidecar_token') || window.__AGY_SIDECAR_TOKEN__ || ''`.
   - Pass BOTH `?token=<tok>` query parameter AND `X-Sidecar-Token` header on every `/api/*` request, with an `AbortController` timeout (`<= 15s`), and read `await res.text()` BEFORE `JSON.parse()` so plain-text `401`/`500` responses never die silently.
   - Install `window.addEventListener('error', ...)`, `unhandledrejection`, AND a boot watchdog (`window.__STUDIO_BOOT_OK__`) in an inline `<script>` BEFORE `<script src="/app.js">` with a `Retry` button (`location.reload()`).

4. **Zero Host Theme CSS Variable Collisions (`styles.css`):**
   - `sidecar_sdk/preload.js` writes host Tailwind/shadcn CSS variables (`--background`, `--foreground`, `--card`, `--muted`, `--muted-foreground`, `--border`, `--primary`) directly onto `document.documentElement.style`.
   - In shadcn dark mode, **`--muted` is a near-black BACKGROUND color**, NOT muted text (`--muted-foreground`).
   - **NEVER** declare unprefixed `--muted`, `--border`, `--primary`, `--background`, or `--foreground` in plugin CSS. Prefix ALL plugin CSS variables (e.g., `--tdb-*`, `--au-*`, `--cx-*`) and bind muted text to `var(--muted-foreground, #96a0b0)`.

## Mandatory Mechanical Verification Command

Run on EVERY new or modified UI sidecar plugin before handoff:

```bash
python3 ~/.gemini/config/skills/antigravity-sidecar-plugin-verify/scripts/verify_sidecar_plugin.py \
  --plugin-dir ~/.gemini/config/plugins/<plugin-name> \
  --out-dir /tmp/sidecar-verify-<plugin-name> \
  --check-live
```

### What the Verifier Mechanically Proves (All 8 Gates Must PASS — Exit 0)
1. **`MANIFEST`**: `agy plugin validate --strict <plugin_dir>` passes (exit 0).
2. **`STATIC_HYGIENE`**: `node --check` passes on `main.mjs` & `app.js`; zero unprefixed `--muted:`/`--border:`/`--primary:` CSS collisions; `window.addEventListener('error'` present in `index.html`; no `isMain` `process.argv[1]` trap in `main.mjs`.
3. **`REAL_SDK_BOOT`**: Spawns the real `main.mjs` via `node --import=file://~/.gemini/antigravity/lib/node_modules/sidecar_sdk/register_loader.js` with a random 32-hex `ANTIGRAVITY_SIDECAR_UI_TOKEN`.
4. **`STRICT_401_GATEWAY`**: Places a strict 401-enforcing gateway proxy in front of the real sidecar (rejecting ANY request lacking `?token=` or `X-Sidecar-Token`, with negative-control verification that unauthenticated `/` and `/app.js` return `401`) and checks `Cache-Control: no-store` on `/`.
5. **`CROSS_ORIGIN_IFRAME_WIDE_AND_NARROW`**: Embeds `http://127.0.0.1:<gw>/?token=<TOK>&urlSync=1` inside a cross-origin parent iframe (`http://localhost:<parent>`) in real headless Chromium at `1200x800` (Sidebar) AND `520x800` (Aux Pane), posts a real Antigravity `theme-change` message, and asserts:
   - `0` console errors, `0` pageerrors, `0` HTTP responses `>= 400`
   - Initial loading placeholder (`connecting…`, `scanning…`, `Loading `, `Running mechanical`) CLEARS to real data
   - `window.__STUDIO_BOOT_OK__` or non-loading `#health-pill` confirmed
6. **`THEME_CONTRAST`**: Computes live WCAG contrast ratio of `#health-pill`, `.tab`, and stage content AFTER `theme-change` injection (`--muted: #1b1d24`) — fails if text collapses dark-on-dark (`< 3.0`).
7. **`INTERACTIVE_TABS`**: Clicks every `.tab[data-tab]` tab inside the iframe and verifies `0` errors across every view.
8. **`SCREENSHOT_RECEIPTS` + Pixel Read**: Writes `wide_1200x800.png` and `narrow_520x800.png`. You (or a dedicated visual inspection subagent if session context >150k tokens) **MUST open the rendered PNGs via `read_file` and inspect the pixels** before claiming DONE.

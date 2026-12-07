#!/usr/bin/env python3
"""Mechanical flight-hardware verifier for Antigravity UI Sidecar Plugins.

Spawns the REAL sidecar main.mjs via sidecar_sdk/register_loader.js, puts a
strict 401-enforcing gateway proxy in front of it, embeds it in a real
cross-origin iframe with host theme-change CSS variable injection, verifies
negative auth controls, contrast, tab clicks, zero console/page/HTTP errors,
and captures wide (1200x800) + narrow (520x800) PNG receipts.
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import re
import secrets
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REGISTER_LOADER = "file://~/.gemini/antigravity/lib/node_modules/sidecar_sdk/register_loader.js"
SIDECAR_DATA_ROOT = Path.home() / ".gemini" / "antigravity" / "sidecar_data"
LOADING_MARKERS = (
    "connecting…",
    "connecting...",
    "scanning…",
    "scanning...",
    "Loading TencentDB",
    "Loading Jarvis Cortex",
    "Running mechanical au-kg-gate",
)
FORBIDDEN_CSS_VARS = ("--muted", "--border", "--primary", "--background", "--foreground")

# Realistic Antigravity Desktop dark theme payload pushed by preload.js
HOST_THEME_VARS = {
    "--background": "#0d0e12",
    "--foreground": "#eceef2",
    "--card": "#13151b",
    "--card-foreground": "#eceef2",
    "--muted": "#1b1d24",  # NOTE: dark background in shadcn! Must NOT break text contrast!
    "--muted-foreground": "#8b949e",
    "--border": "#262934",
    "--primary": "#58a6ff",
    "--font-family": "Inter, system-ui, sans-serif",
    "--editor-font-family": "ui-monospace, SFMono-Regular, Menlo, monospace",
}


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def discover_sidecar(plugin_dir: Path, sidecar_name: str | None) -> tuple[str, Path, dict]:
    sidecars_root = plugin_dir / "sidecars"
    if not sidecars_root.is_dir():
        raise RuntimeError(f"No sidecars/ directory under {plugin_dir}")
    candidates = sorted([p for p in sidecars_root.iterdir() if p.is_dir() and (p / "sidecar.json").is_file()])
    if not candidates:
        raise RuntimeError(f"No sidecar.json found under {sidecars_root}")
    chosen = None
    if sidecar_name:
        for c in candidates:
            if c.name == sidecar_name:
                chosen = c
                break
        if not chosen:
            raise RuntimeError(f"Sidecar '{sidecar_name}' not found under {sidecars_root}")
    else:
        chosen = candidates[0]
    cfg = json.loads((chosen / "sidecar.json").read_text(encoding="utf-8"))
    return chosen.name, chosen, cfg


def gate_manifest(plugin_dir: Path) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not (plugin_dir / "plugin.json").is_file():
        errors.append("Missing plugin.json")
    p = subprocess.run(
        ["agy", "plugin", "validate", "--strict", str(plugin_dir)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if p.returncode != 0:
        errors.append(f"agy plugin validate --strict failed (rc={p.returncode}): {(p.stderr or p.stdout).strip()}")
    return (len(errors) == 0), errors


def gate_static_hygiene(sidecar_dir: Path, upstream_proxy: bool = False) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if upstream_proxy:
        if not (sidecar_dir / "main.mjs").is_file():
            return False, ["Missing required file: main.mjs"]
        for forbidden_wrapper in ("index.html", "styles.css", "app.js"):
            if (sidecar_dir / forbidden_wrapper).exists():
                errors.append(
                    f"Gate 0 UPSTREAM_ORIGIN FAIL: unauthorized custom wrapper file '{forbidden_wrapper}' exists in upstream-proxy sidecar"
                )
        p = subprocess.run(["node", "--check", str(sidecar_dir / "main.mjs")], capture_output=True, text=True, timeout=15)
        if p.returncode != 0:
            errors.append(f"node --check failed on main.mjs: {(p.stderr or p.stdout).strip()}")
        main_src = (sidecar_dir / "main.mjs").read_text(encoding="utf-8")
        if "Cache-Control" not in main_src or "no-store" not in main_src:
            errors.append("main.mjs must set Cache-Control: no-store on HTML responses")
        return (len(errors) == 0), errors

    for req in ("main.mjs", "index.html", "styles.css", "app.js"):
        if not (sidecar_dir / req).is_file():
            errors.append(f"Missing required file: {req}")
    if errors:
        return False, errors

    for js_file in ("main.mjs", "app.js"):
        p = subprocess.run(["node", "--check", str(sidecar_dir / js_file)], capture_output=True, text=True, timeout=15)
        if p.returncode != 0:
            errors.append(f"node --check failed on {js_file}: {(p.stderr or p.stdout).strip()}")

    main_src = (sidecar_dir / "main.mjs").read_text(encoding="utf-8")
    if re.search(r"fileURLToPath\(import\.meta\.url\)\s*===\s*process\.argv\[1\]", main_src):
        errors.append("main.mjs contains fragile isMain process.argv[1] equality guard (extract store to lib/ and call app.run() directly)")
    if "Cache-Control" not in main_src or "no-store" not in main_src:
        errors.append("main.mjs must set Cache-Control: no-store on HTML and static/API responses")

    html_src = (sidecar_dir / "index.html").read_text(encoding="utf-8")
    if "addEventListener('error'" not in html_src and 'addEventListener("error"' not in html_src:
        errors.append("index.html missing early window error handler before /app.js")
    if "unhandledrejection" not in html_src:
        errors.append("index.html missing early unhandledrejection handler before /app.js")

    css_src = (sidecar_dir / "styles.css").read_text(encoding="utf-8")
    for bad_var in FORBIDDEN_CSS_VARS:
        if re.search(rf"(?<![\w-]){re.escape(bad_var)}\s*:", css_src):
            errors.append(
                f"styles.css declares unprefixed '{bad_var}:' which collides with sidecar_sdk/preload.js host theme injection (prefix plugin vars, e.g. --app-muted)"
            )

    return (len(errors) == 0), errors


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_strict_gateway(backend_port: int, token: str) -> tuple[ThreadingHTTPServer, int, list[dict]]:
    """Strict 401-enforcing gateway proxy mirroring Antigravity gateway.go WITHOUT cookie crutches."""
    gw_port = free_port()
    req_log: list[dict] = []
    lock = threading.Lock()

    class GatewayHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _proxy(self, method: str) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            q_tok = (qs.get("token") or qs.get("_sidecar_token") or [""])[0]
            h_tok = self.headers.get("X-Sidecar-Token") or self.headers.get("x-sidecar-token") or ""
            auth_hdr = self.headers.get("Authorization") or ""
            b_tok = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
            authed = (q_tok == token) or (h_tok == token) or (b_tok == token)
            if not authed:
                with lock:
                    req_log.append({"method": method, "path": self.path, "status": 401, "reason": "missing_or_bad_token"})
                body = b"401 Unauthorized: missing or invalid sidecar token\n"
                self.send_response(401)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            length = int(self.headers.get("Content-Length") or 0)
            req_body = self.rfile.read(length) if length > 0 else None
            target = f"http://127.0.0.1:{backend_port}{self.path}"
            fwd_headers = {}
            for k, v in self.headers.items():
                if k.lower() in ("host", "connection", "content-length", "transfer-encoding", "accept-encoding"):
                    continue
                fwd_headers[k] = v
            fwd_headers["X-Sidecar-Token"] = token
            req = urllib.request.Request(target, data=req_body, headers=fwd_headers, method=method)
            try:
                resp = urllib.request.urlopen(req, timeout=20)
                status = resp.status
                hdrs = dict(resp.getheaders())
                ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").lower()
                if "text/event-stream" in ct:
                    with lock:
                        req_log.append({"method": method, "path": self.path, "status": status, "sse": True})
                    self.send_response(status)
                    for k, v in hdrs.items():
                        if k.lower() in ("transfer-encoding", "connection", "content-length"):
                            continue
                        self.send_header(k, v)
                    self.end_headers()
                    try:
                        while True:
                            chunk = resp.read1(1024) if hasattr(resp, "read1") else resp.read(256)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            self.wfile.flush()
                    except Exception:
                        pass
                    finally:
                        try:
                            resp.close()
                        except Exception:
                            pass
                    return
                with resp:
                    data = resp.read()
            except urllib.error.HTTPError as e:
                data = e.read()
                status = e.code
                hdrs = dict(e.headers.items())
            except Exception as exc:
                data = f"Gateway upstream error: {exc}\n".encode("utf-8")
                status = 502
                hdrs = {"Content-Type": "text/plain; charset=utf-8"}

            with lock:
                req_log.append({"method": method, "path": self.path, "status": status})

            self.send_response(status)
            for k, v in hdrs.items():
                if k.lower() in ("transfer-encoding", "connection", "content-length"):
                    continue
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._proxy("GET")

        def do_POST(self) -> None:
            self._proxy("POST")

        def do_PUT(self) -> None:
            self._proxy("PUT")

        def do_DELETE(self) -> None:
            self._proxy("DELETE")

        def do_PATCH(self) -> None:
            self._proxy("PATCH")

        def do_OPTIONS(self) -> None:
            self._proxy("OPTIONS")

    srv = ThreadingHTTPServer(("127.0.0.1", gw_port), GatewayHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, gw_port, req_log


def start_parent_host(gw_port: int, token: str) -> tuple[ThreadingHTTPServer, int]:
    """Cross-origin parent frame simulating Antigravity Desktop Hub + theme-change postMessage."""
    parent_port = free_port()
    iframe_src = f"http://127.0.0.1:{gw_port}/?token={urllib.parse.quote(token)}&urlSync=1"
    theme_json = json.dumps(HOST_THEME_VARS)

    host_html = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Antigravity Host Harness</title>
  <style>
    html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; background: #0d0e12; overflow: hidden; }}
    iframe {{ border: 0; width: 100%; height: 100%; display: block; }}
  </style>
</head>
<body>
  <iframe id="sidecar-frame" src="{iframe_src}" allow="clipboard-read; clipboard-write"></iframe>
  <script>
    const frame = document.getElementById('sidecar-frame');
    const cssVariables = {theme_json};
    function pushTheme() {{
      try {{
        frame.contentWindow.postMessage({{ type: 'theme-change', payload: {{ cssVariables }} }}, '*');
        frame.contentWindow.postMessage({{ type: 'workspace-change', payload: {{ workspaceUris: ['file://~/Workspace'] }} }}, '*');
      }} catch (e) {{}}
    }}
    frame.addEventListener('load', () => {{
      pushTheme();
      setTimeout(pushTheme, 250);
    }});
  </script>
</body>
</html>"""

    class HostHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_GET(self) -> None:
            data = host_html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", parent_port), HostHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, parent_port


def check_live_log(plugin_name: str, sidecar_name: str) -> tuple[bool, dict]:
    log_path = SIDECAR_DATA_ROOT / plugin_name / sidecar_name / "logs" / "sidecar.log"
    if not log_path.is_file():
        return True, {"log_present": False, "note": "No live sidecar.log yet (plugin not yet spawned by Desktop)"}
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    last_start = -1
    for i, ln in enumerate(lines):
        if "started at " in ln:
            last_start = i
    tail = lines[last_start:] if last_start >= 0 else lines[-40:]
    errors = [ln for ln in tail if ("Error:" in ln or "ERR_MODULE_NOT_FOUND" in ln or "ENOENT" in ln)]
    listening = [ln for ln in tail if "[sidecar] listening on " in ln]
    return (len(errors) == 0 and len(listening) >= 1), {
        "log_path": str(log_path),
        "latest_start": tail[0] if tail else "",
        "listening": listening[-1] if listening else "",
        "errors_since_latest_start": errors,
    }


def find_chromium_executable() -> str | None:
    cache = Path.home() / ".cache" / "ms-playwright"
    patterns = [
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
        "chromium-*/chrome-linux64/chrome",
    ]
    for pat in patterns:
        hits = sorted(cache.glob(pat), reverse=True)
        for h in hits:
            if h.is_file() and os.access(h, os.X_OK):
                return str(h)
    for cand in ("~/.local/bin/google-chrome-stable", "/usr/bin/google-chrome", "/usr/bin/chromium"):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify an Antigravity UI Sidecar Plugin behind a strict 401 gateway & cross-origin iframe.")
    ap.add_argument("--plugin-dir", required=True, help="Path to plugin directory (containing plugin.json)")
    ap.add_argument("--sidecar", default=None, help="Optional sidecar folder name under sidecars/")
    ap.add_argument("--out-dir", required=True, help="Directory to write screenshots and JSON receipt")
    ap.add_argument("--check-live", action="store_true", help="Also inspect live sidecar.log for zero errors since latest start")
    args = ap.parse_args()

    plugin_dir = Path(args.plugin_dir).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    report: dict = {"plugin_dir": str(plugin_dir), "gates": {}, "ok": False}

    # Gate 1: Manifest
    ok1, err1 = gate_manifest(plugin_dir)
    report["gates"]["MANIFEST"] = {"ok": ok1, "errors": err1}

    sidecar_name, sidecar_dir, sidecar_cfg = discover_sidecar(plugin_dir, args.sidecar)
    upstream_proxy = (sidecar_cfg.get("env") or {}).get("UI_MODE") == "upstream-proxy"
    plugin_meta = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    plugin_name = plugin_meta.get("name", plugin_dir.name)
    report["plugin_name"] = plugin_name
    report["sidecar_name"] = sidecar_name
    report["ui_mode"] = "upstream-proxy" if upstream_proxy else "custom"

    # Gate 2: Static Hygiene (or Gate 0 UPSTREAM_ORIGIN for upstream-proxy)
    ok2, err2 = gate_static_hygiene(sidecar_dir, upstream_proxy=upstream_proxy)
    report["gates"]["UPSTREAM_ORIGIN" if upstream_proxy else "STATIC_HYGIENE"] = {"ok": ok2, "errors": err2}

    # Gate 3: Spawn REAL main.mjs with real sidecar_sdk register_loader
    backend_port = free_port()
    token = secrets.token_hex(16)
    env = os.environ.copy()
    env.update(
        {
            "ANTIGRAVITY_SIDECAR_WEB_PORT": str(backend_port),
            "ANTIGRAVITY_SIDECAR_UI_TOKEN": token,
            "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:1",
            "ANTIGRAVITY_CSRF_TOKEN": "verify-dummy-csrf",
            "ANTIGRAVITY_CONVERSATION_ID": "6086367e-6e17-4321-93c8-b4e7ab229b73",
        }
    )
    proc = subprocess.Popen(
        ["node", f"--import={REGISTER_LOADER}", str(sidecar_dir / "main.mjs")],
        cwd=str(sidecar_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    gw_srv = None
    parent_srv = None
    try:
        # Wait for backend ready
        boot_ok = False
        deadline = time.time() + 10.0
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            try:
                with socket.create_connection(("127.0.0.1", backend_port), timeout=0.3):
                    boot_ok = True
                    break
            except OSError:
                time.sleep(0.1)
        boot_err = []
        if not boot_ok:
            stderr_out = proc.stderr.read() if proc.stderr else ""
            boot_err.append(f"Sidecar failed to listen on 127.0.0.1:{backend_port} (rc={proc.poll()}): {stderr_out[:600]}")
        report["gates"]["REAL_SDK_BOOT"] = {"ok": boot_ok, "backend_port": backend_port, "errors": boot_err}
        if not boot_ok:
            (out_dir / "verify_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report, indent=2))
            return 1

        # Gate 4: Strict 401-enforcing gateway + negative controls + no-store check
        gw_srv, gw_port, req_log = start_strict_gateway(backend_port, token)
        gw_errors: list[str] = []
        probe_paths = ("/", "/preload.js") if upstream_proxy else ("/", "/app.js", "/styles.css")
        for probe_path in probe_paths:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{gw_port}{probe_path}", timeout=5)
                gw_errors.append(f"Negative control failed: unauthenticated {probe_path} did NOT return 401")
            except urllib.error.HTTPError as e:
                if e.code != 401:
                    gw_errors.append(f"Expected 401 on unauthenticated {probe_path}, got {e.code}")
        with urllib.request.urlopen(f"http://127.0.0.1:{gw_port}/?token={token}", timeout=5) as r:
            cc = r.headers.get("Cache-Control", "")
            body_html = r.read().decode("utf-8", errors="replace")
            if "no-store" not in cc.lower():
                gw_errors.append(f"GET / missing Cache-Control: no-store (got: {cc!r})")
            if f"token={token}" not in body_html:
                gw_errors.append("GET / HTML did not inject ?token=<token> into subresource URLs")
        report["gates"]["STRICT_401_GATEWAY"] = {"ok": len(gw_errors) == 0, "gateway_port": gw_port, "errors": gw_errors}

        # Clear negative control requests from log before browser test
        req_log.clear()

        # Gate 5, 6, 7, 8: Cross-origin iframe Playwright verification (wide + narrow)
        parent_srv, parent_port = start_parent_host(gw_port, token)
        from playwright.sync_api import sync_playwright

        console_errors: list[str] = []
        page_errors: list[str] = []
        http_failures: list[dict] = []
        tab_results: list[dict] = []
        contrast_report: dict = {}
        stage_len = 0
        health_text = ""
        still_loading: list[str] = []

        wide_png = out_dir / f"{plugin_name}_wide_1200x800.png"
        narrow_png = out_dir / f"{plugin_name}_narrow_520x800.png"

        with sync_playwright() as pw:
            exe = find_chromium_executable()
            launch_kw: dict = {"headless": True}
            if exe:
                launch_kw["executable_path"] = exe
            browser = pw.chromium.launch(**launch_kw)
            context = browser.new_context(viewport={"width": 1200, "height": 800})
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on(
                "response",
                lambda r: http_failures.append({"url": r.url, "status": r.status})
                if r.status >= 400 and not r.url.endswith("/favicon.ico")
                else None,
            )

            # Use 'localhost' for parent and '127.0.0.1' for iframe so Chromium treats them as CROSS-ORIGIN!
            page.goto(f"http://localhost:{parent_port}/", wait_until="domcontentloaded", timeout=15000)

            frame = None
            t0 = time.time()
            while time.time() - t0 < 12.0:
                for f in page.frames:
                    if f != page.main_frame and f"127.0.0.1:{gw_port}" in f.url:
                        frame = f
                        break
                if frame:
                    try:
                        if upstream_proxy:
                            st = (frame.evaluate("document.body ? document.body.innerText.trim() : ''") or "").strip()
                            splash = frame.evaluate("Boolean(document.getElementById('boot-splash'))")
                            if len(st) >= 20 and not splash:
                                health_text = "upstream-verbatim"
                                stage_len = len(st)
                                break
                        else:
                            ht = (frame.locator("#health-pill").inner_text(timeout=500) or "").strip()
                            st = (frame.locator("#stage").inner_text(timeout=500) or "").strip()
                            if ht and not any(m.lower() in ht.lower() for m in LOADING_MARKERS) and len(st) >= 80 and not any(m in st for m in LOADING_MARKERS):
                                health_text = ht
                                stage_len = len(st)
                                break
                    except Exception:
                        pass
                page.wait_for_timeout(250)

            if frame is None:
                raise RuntimeError(f"Cross-origin sidecar iframe failed to mount (frames={[f.url for f in page.frames]})")

            # Wait briefly for theme-change postMessage to settle
            page.wait_for_timeout(800)
            if upstream_proxy:
                stage_text = (frame.evaluate("document.body ? document.body.innerText.trim() : ''") or "").strip()
                health_text = (frame.evaluate("document.title || 'upstream-verbatim'") or "").strip()
                stage_len = len(stage_text)
                page.screenshot(path=str(wide_png), full_page=False)
                page.set_viewport_size({"width": 520, "height": 800})
                page.wait_for_timeout(400)
                page.screenshot(path=str(narrow_png), full_page=False)
            else:
                health_text = (frame.locator("#health-pill").inner_text(timeout=2000) or "").strip()
                stage_text = (frame.locator("#stage").inner_text(timeout=2000) or "").strip()
                stage_len = len(stage_text)
                for m in LOADING_MARKERS:
                    if m.lower() in health_text.lower() or m in stage_text:
                        still_loading.append(m)

                # Gate 6: Measure contrast AFTER real Antigravity theme-change injection
                contrast_report = frame.evaluate(
                    """() => {
                      function parseRgb(str) {
                        const m = String(str || '').match(/[\\d.]+/g);
                        if (!m || m.length < 3) return [0, 0, 0];
                        return [Number(m[0]), Number(m[1]), Number(m[2])];
                      }
                      function relLum([r, g, b]) {
                        const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
                        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
                      }
                      function ratio(fg, bg) {
                        const l1 = relLum(fg), l2 = relLum(bg);
                        return Number(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)).toFixed(2));
                      }
                      const bg = parseRgb(getComputedStyle(document.body).backgroundColor);
                      const checks = {};
                      for (const sel of ['#health-pill', '.brand-title', '.tab:not(.active)', '.tab.active', '.stage .card-title', '.stage .sub']) {
                        const el = document.querySelector(sel);
                        if (!el) continue;
                        const cs = getComputedStyle(el);
                        const elBg = cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)' && cs.backgroundColor !== 'transparent'
                          ? parseRgb(cs.backgroundColor) : bg;
                        checks[sel] = {
                          color: cs.color,
                          bg: cs.backgroundColor,
                          ratio: ratio(parseRgb(cs.color), elBg),
                        };
                      }
                      return { bodyBg: getComputedStyle(document.body).backgroundColor, rootMutedVar: document.documentElement.style.getPropertyValue('--muted'), checks };
                    }"""
                )

                # Capture Wide 1200x800 PNG (Sidebar / Full view)
                page.screenshot(path=str(wide_png), full_page=False)

                # Gate 7: Click every tab inside iframe
                tabs = frame.locator(".tab[data-tab]")
                tab_count = tabs.count()
                for idx in range(tab_count):
                    t_el = tabs.nth(idx)
                    t_name = t_el.get_attribute("data-tab") or f"tab-{idx}"
                    t_el.click(timeout=3000)
                    page.wait_for_timeout(800)
                    t_stage = (frame.locator("#stage").inner_text(timeout=3000) or "").strip()
                    tab_results.append({"tab": t_name, "stage_chars": len(t_stage)})
                # Return to first tab before narrow capture
                if tab_count > 0:
                    tabs.nth(0).click(timeout=3000)
                    page.wait_for_timeout(600)

                # Capture Narrow 520x800 PNG (Aux Pane view)
                page.set_viewport_size({"width": 520, "height": 800})
                page.wait_for_timeout(300)
                page.screenshot(path=str(narrow_png), full_page=False)

            browser.close()

        # Check gateway-side 401s or 5xxs during live browser run
        gw_bad = [r for r in req_log if r["status"] >= 400 and not r["path"].startswith("/favicon.ico")]
        iframe_errs = []
        if console_errors:
            iframe_errs.append(f"console errors: {console_errors}")
        if page_errors:
            iframe_errs.append(f"page errors: {page_errors}")
        if http_failures:
            iframe_errs.append(f"HTTP >=400: {http_failures}")
        if gw_bad:
            iframe_errs.append(f"Gateway >=400: {gw_bad}")
        if still_loading:
            iframe_errs.append(f"Still showing loading marker(s): {still_loading}")
        min_chars = 20 if upstream_proxy else 80
        if stage_len < min_chars:
            iframe_errs.append(f"Stage text too short ({stage_len} chars)")

        report["gates"]["CROSS_ORIGIN_IFRAME"] = {
            "ok": len(iframe_errs) == 0,
            "health_pill": health_text,
            "stage_chars": stage_len,
            "gateway_requests": len(req_log),
            "errors": iframe_errs,
        }

        if not upstream_proxy:
            low_contrast = [
                f"{sel} ratio={info['ratio']} (<3.0)"
                for sel, info in (contrast_report.get("checks") or {}).items()
                if info["ratio"] < 3.0
            ]
            report["gates"]["THEME_CONTRAST"] = {
                "ok": len(low_contrast) == 0 and contrast_report.get("rootMutedVar") == HOST_THEME_VARS["--muted"],
                "details": contrast_report,
                "errors": low_contrast,
            }
            report["gates"]["INTERACTIVE_TABS"] = {
                "ok": len(tab_results) > 0 and all(t["stage_chars"] > 10 for t in tab_results),
                "tabs": tab_results,
            }
        report["gates"]["SCREENSHOT_RECEIPTS"] = {
            "ok": wide_png.is_file() and wide_png.stat().st_size > 2000 and narrow_png.is_file() and narrow_png.stat().st_size > 2000,
            "wide_png": str(wide_png),
            "narrow_png": str(narrow_png),
        }

        if args.check_live:
            ok_live, live_info = check_live_log(plugin_name, sidecar_name)
            report["gates"]["LIVE_SIDECAR_LOG"] = {"ok": ok_live, **live_info}

        report["ok"] = all(g.get("ok") for g in report["gates"].values())
        (out_dir / "verify_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    finally:
        if parent_srv:
            parent_srv.shutdown()
        if gw_srv:
            gw_srv.shutdown()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())

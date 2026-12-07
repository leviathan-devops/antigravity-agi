#!/usr/bin/env python3
"""Lock 5 — System One :8090 Latency & Outage Fault Proxy for Container Testing.

Forwards /v1/systemone and /health to upstream http://127.0.0.1:8090 while exposing
POST /__fault to inject deterministic multi-session contention faults inside bwrap:
  {"mode": "normal"}
  {"mode": "delay", "delay_sec": 9.0, "count": 1}
  {"mode": "http_503", "count": 1}
"""
from __future__ import annotations

import argparse
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

UPSTREAM = "http://127.0.0.1:8090"
STATE_LOCK = threading.Lock()
FAULT_STATE: dict[str, Any] = {
    "mode": "normal",
    "delay_sec": 0.0,
    "remaining": 0,
    "faults_injected": 0,
    "requests_total": 0,
}


class FaultProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_json(self, code: int, obj: dict[str, Any]) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/__fault":
            with STATE_LOCK:
                self._send_json(200, dict(FAULT_STATE))
            return
        try:
            with urllib.request.urlopen(f"{UPSTREAM}{self.path}", timeout=5.0) as resp:
                data = resp.read()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except Exception as exc:
            self._send_json(503, {"ok": False, "error": str(exc)})

    def do_POST(self) -> None:
        clen = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(clen) if clen > 0 else b""

        if self.path == "/__fault":
            try:
                cfg = json.loads(raw.decode("utf-8") or "{}")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            with STATE_LOCK:
                mode = str(cfg.get("mode") or "normal")
                FAULT_STATE["mode"] = mode
                FAULT_STATE["delay_sec"] = float(cfg.get("delay_sec") or 0.0)
                FAULT_STATE["remaining"] = int(cfg.get("count", 1 if mode != "normal" else 0))
                snap = dict(FAULT_STATE)
            self._send_json(200, {"ok": True, **snap})
            return

        active_mode = "normal"
        delay_sec = 0.0
        with STATE_LOCK:
            FAULT_STATE["requests_total"] += 1
            if FAULT_STATE["mode"] != "normal" and FAULT_STATE["remaining"] != 0:
                active_mode = FAULT_STATE["mode"]
                delay_sec = float(FAULT_STATE["delay_sec"])
                FAULT_STATE["faults_injected"] += 1
                if FAULT_STATE["remaining"] > 0:
                    FAULT_STATE["remaining"] -= 1
                    if FAULT_STATE["remaining"] == 0:
                        FAULT_STATE["mode"] = "normal"

        if active_mode == "delay" and delay_sec > 0:
            time.sleep(delay_sec)
        if active_mode == "http_503":
            self._send_json(503, {"ok": False, "injected_fault": "http_503"})
            return

        req = urllib.request.Request(
            f"{UPSTREAM}{self.path}",
            data=raw,
            headers={"Content-Type": self.headers.get("Content-Type", "application/json")},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20.0) as resp:
                data = resp.read()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as exc:
            data = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:
            self._send_json(503, {"ok": False, "error": str(exc)})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--port-file", default="")
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), FaultProxyHandler)
    actual_port = srv.server_address[1]
    if args.port_file:
        Path(args.port_file).write_text(str(actual_port), encoding="utf-8")
    print(json.dumps({"ok": True, "port": actual_port, "upstream": UPSTREAM}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

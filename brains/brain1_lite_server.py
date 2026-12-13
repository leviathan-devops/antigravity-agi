#!/usr/bin/env python3
"""Antigravity AGI — Zero-Docker Brain-1 (TencentDB MemoryCore) Local SQLite+FTS5 Server (:8420).

100% Python stdlib — lets macOS, Linux, and WSL2 users run Brain-1 Hot RAM memory
with ZERO Docker required (while staying 100% wire-compatible with full Docker TencentDB MemoryCore).
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import signal
import sqlite3
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS agents (
    agent_id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT DEFAULT '',
    description TEXT DEFAULT '',
    core_memory TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    name TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT DEFAULT 'assistant',
    content TEXT NOT NULL,
    metadata TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS atomic_facts (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT DEFAULT 'fact',
    metadata TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scenarios (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS offloads (
    id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    content TEXT NOT NULL,
    summary TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Brain1LiteStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        with self._conn() as con:
            con.executescript(SCHEMA_SQL)

    def _conn(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=5.0)
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA journal_mode=WAL")
        con.row_factory = sqlite3.Row
        return con

    def _score_rows(self, rows: list[dict[str, Any]], query: str, limit: int) -> list[dict[str, Any]]:
        tokens = [t.lower() for t in (query or "").split() if len(t) >= 2]
        if not tokens:
            return rows[:limit]
        scored = []
        for r in rows:
            txt = str(r.get("content") or "").lower()
            hits = sum(1 for t in tokens if t in txt)
            if hits > 0:
                scored.append((hits, r))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [r for _, r in scored[:limit]] if scored else rows[: min(limit, 3)]

    def handle(self, route: str, body: dict[str, Any]) -> dict[str, Any]:
        team_id = str(body.get("team_id") or "default")
        agent_id = str(body.get("agent_id") or "default")
        user_id = str(body.get("user_id") or "default")
        limit = max(1, min(100, int(body.get("limit") or 10)))

        with self.lock, self._conn() as con:
            if route == "/v3/meta/agent/create":
                aid = str(body.get("agent_id") or "").strip() or f"agy-{uuid.uuid4().hex[:10]}"
                con.execute(
                    "INSERT OR IGNORE INTO agents(agent_id, team_id, user_id, name, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (aid, team_id, str(body.get("owner_user_id") or user_id), str(body.get("name") or aid), str(body.get("description") or ""), _now()),
                )
                return {"code": 0, "ok": True, "data": {"agent_id": aid, "team_id": team_id, "name": str(body.get("name") or aid)}}

            if route == "/v3/meta/agent/update":
                aid = str(body.get("agent_id") or "").strip()
                new_name = str(body.get("name") or "").strip()
                if not aid:
                    return {"code": 400, "ok": False, "error": "MISSING_AGENT_ID"}
                if new_name:
                    con.execute("UPDATE agents SET name = ? WHERE agent_id = ?", (new_name, aid))
                if "description" in body:
                    con.execute("UPDATE agents SET description = ? WHERE agent_id = ?", (str(body.get("description") or ""), aid))
                return {"code": 0, "ok": True, "data": {"agent_id": aid, "name": new_name}}

            if route == "/v3/meta/asset/update":
                asid = str(body.get("asset_id") or "").strip()
                new_name = str(body.get("name") or "").strip()
                if asid:
                    con.execute(
                        "INSERT INTO assets(asset_id, name, updated_at) VALUES (?, ?, ?) ON CONFLICT(asset_id) DO UPDATE SET name = excluded.name, updated_at = excluded.updated_at",
                        (asid, new_name, _now()),
                    )
                return {"code": 0, "ok": True, "data": {"asset_id": asid, "name": new_name}}

            if route == "/v3/meta/agent/list":
                rows = [dict(r) for r in con.execute("SELECT * FROM agents WHERE team_id = ?", (team_id,)).fetchall()]
                return {"code": 0, "ok": True, "data": {"items": rows, "agents": rows}}

            if route == "/v3/core/read":
                row = con.execute("SELECT core_memory FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
                return {"code": 0, "ok": True, "data": {"content": row["core_memory"] if row else ""}}

            if route == "/v3/conversation/add":
                msgs = body.get("messages")
                if not isinstance(msgs, list):
                    msgs = [{"role": body.get("role", "assistant"), "content": body.get("content", "")}]
                ids = []
                for m in msgs:
                    if not isinstance(m, dict):
                        continue
                    content = str(m.get("content") or "").strip()
                    if not content:
                        continue
                    mid = f"msg-{uuid.uuid4().hex[:12]}"
                    meta = json.dumps(m.get("metadata") or body.get("metadata") or {})
                    now = _now()
                    con.execute(
                        "INSERT INTO conversations(id, team_id, agent_id, user_id, role, content, metadata, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (mid, team_id, agent_id, user_id, str(m.get("role") or "assistant"), content, meta, now),
                    )
                    # Also distill atomic L1 mirror entry so atomic/search finds stored facts immediately
                    fid = f"fact-{uuid.uuid4().hex[:12]}"
                    con.execute(
                        "INSERT INTO atomic_facts(id, team_id, agent_id, user_id, content, category, metadata, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (fid, team_id, agent_id, user_id, content[:2000], "fact", meta, now),
                    )
                    ids.append(mid)
                return {"code": 0, "ok": True, "data": {"accepted_ids": ids, "message_ids": ids, "id": ids[0] if ids else ""}}

            if route in {"/v3/conversation/query", "/v3/conversation/search"}:
                rows = [
                    dict(r)
                    for r in con.execute(
                        "SELECT id, role, content, metadata, created_at AS timestamp, created_at FROM conversations WHERE agent_id = ? ORDER BY created_at DESC LIMIT 200",
                        (agent_id,),
                    ).fetchall()
                ]
                matched = self._score_rows(rows, str(body.get("query") or ""), limit)
                return {"code": 0, "ok": True, "data": {"items": matched, "messages": matched}}

            if route == "/v3/conversation/delete":
                del_ids = body.get("message_ids")
                if not isinstance(del_ids, list):
                    single = str(body.get("id") or body.get("message_id") or "")
                    del_ids = [single] if single else []
                for mid in del_ids:
                    con.execute("DELETE FROM conversations WHERE id = ?", (str(mid),))
                return {"code": 0, "ok": True, "data": {"deleted": del_ids}}

            if route == "/v3/atomic/search":
                rows = [
                    dict(r)
                    for r in con.execute(
                        "SELECT id, content, category, metadata, created_at FROM atomic_facts WHERE agent_id = ? ORDER BY created_at DESC LIMIT 300",
                        (agent_id,),
                    ).fetchall()
                ]
                matched = self._score_rows(rows, str(body.get("query") or ""), limit)
                return {"code": 0, "ok": True, "data": {"items": matched}}

            if route == "/v3/atomic/delete":
                fid = str(body.get("id") or "")
                con.execute("DELETE FROM atomic_facts WHERE id = ?", (fid,))
                return {"code": 0, "ok": True, "data": {"deleted": fid}}

            if route == "/v3/scenario/ls":
                rows = [dict(r) for r in con.execute("SELECT id, name, content, updated_at FROM scenarios WHERE agent_id = ? ORDER BY updated_at DESC", (agent_id,)).fetchall()]
                return {"code": 0, "ok": True, "data": {"items": rows, "entries": rows}}

            if route == "/v3/scenario/write":
                sid = str(body.get("id") or f"sc-{uuid.uuid4().hex[:10]}")
                con.execute(
                    "INSERT OR REPLACE INTO scenarios(id, team_id, agent_id, name, content, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (sid, team_id, agent_id, str(body.get("name") or sid), str(body.get("content") or ""), _now()),
                )
                return {"code": 0, "ok": True, "data": {"id": sid}}

            if route == "/v3/skill/create":
                skid = f"sk-{uuid.uuid4().hex[:10]}"
                con.execute(
                    "INSERT INTO skills(id, team_id, agent_id, name, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (skid, team_id, agent_id, str(body.get("name") or skid), str(body.get("content") or ""), _now()),
                )
                return {"code": 0, "ok": True, "data": {"id": skid}}

            if route in {"/v2/offload/ingest", "/v2/offload/compact"}:
                oid = f"off-{uuid.uuid4().hex[:12]}"
                con.execute(
                    "INSERT INTO offloads(id, team_id, agent_id, content, summary, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (oid, team_id, agent_id, str(body.get("content") or ""), str(body.get("summary") or ""), _now()),
                )
                return {"code": 0, "ok": True, "data": {"id": oid, "offload_id": oid}}

            if route == "/v2/offload/query-mmd":
                oid = str(body.get("id") or body.get("offload_id") or "")
                row = con.execute("SELECT id, content, summary, created_at FROM offloads WHERE id = ?", (oid,)).fetchone()
                return {"code": 0, "ok": True, "data": dict(row) if row else {}}

            return {"code": 404, "ok": False, "error": f"UNKNOWN_ROUTE:{route}"}


def create_server(db_path: Path, host: str = "127.0.0.1", port: int = 8420) -> http.server.ThreadingHTTPServer:
    store = Brain1LiteStore(db_path)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            if os.environ.get("BRAIN1_VERBOSE") == "1":
                sys.stderr.write(f"[brain1-lite] {fmt % args}\n")

        def _send(self, code: int, obj: dict[str, Any]) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            if self.path.rstrip("/") in {"/health", ""}:
                self._send(200, {"code": 0, "ok": True, "status": "ok", "mode": "brain1-lite-sqlite", "db": str(db_path)})
                return
            self._send(404, {"code": 404, "ok": False, "error": "NOT_FOUND"})

        def do_POST(self) -> None:  # noqa: N802
            clen = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(clen) if clen > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                self._send(400, {"code": 400, "ok": False, "error": "BAD_JSON"})
                return
            res = store.handle(self.path.split("?", 1)[0].rstrip("/"), body if isinstance(body, dict) else {})
            self._send(200 if res.get("ok") else 404, res)

    httpd = http.server.ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    return httpd


def main() -> int:
    ap = argparse.ArgumentParser(description="Antigravity AGI Zero-Docker Brain-1 Lite Server (:8420)")
    ap.add_argument("--host", default=os.environ.get("BRAIN1_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("BRAIN1_PORT", "8420")))
    ap.add_argument("--db", default=os.environ.get("BRAIN1_DB", str(Path.home() / ".antigravity-agi/data/brain1-lite.sqlite")))
    args = ap.parse_args()

    httpd = create_server(Path(args.db).expanduser(), args.host, args.port)

    def _stop(_sig: int, _frame: Any) -> None:
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    print(json.dumps({"ok": True, "listening": f"http://{args.host}:{args.port}", "db": args.db}), flush=True)
    httpd.serve_forever()
    httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

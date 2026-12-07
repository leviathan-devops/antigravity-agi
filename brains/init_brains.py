#!/usr/bin/env python3
"""Initialize ALL 5 Multi-Brain substrates CLEAN & BLANK (schema only, zero personal data)."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

THREADS_DDL = """
CREATE TABLE IF NOT EXISTS cutover_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS durable_facts_watermarks (
    slug TEXT NOT NULL,
    session_slug TEXT NOT NULL,
    micro_name TEXT NOT NULL,
    last_persisted_ts TEXT DEFAULT '',
    last_persisted_step INTEGER DEFAULT -1,
    entry_count INTEGER DEFAULT 0,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY(slug, session_slug)
);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL,
    ts TEXT,
    title TEXT,
    tags TEXT,
    body TEXT,
    origin TEXT NOT NULL DEFAULT 'antigravity' CHECK(origin = 'antigravity'),
    UNIQUE(slug, ts, title, origin)
);
CREATE TABLE IF NOT EXISTS pinned (
    slug TEXT PRIMARY KEY,
    pinned_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tdai_mirror_hashes (
    sha256 TEXT PRIMARY KEY,
    source_ref TEXT NOT NULL,
    tdai_msg_id TEXT DEFAULT '',
    mirrored_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS thread_objects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL,
    kind TEXT NOT NULL,
    okey TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    data TEXT,
    path TEXT,
    sha16 TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(slug, kind, okey)
);
CREATE INDEX IF NOT EXISTS idx_thread_objects_slug ON thread_objects(slug, kind, status);
CREATE TABLE IF NOT EXISTS threads (
    slug TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    origin TEXT NOT NULL DEFAULT 'antigravity' CHECK(origin = 'antigravity'),
    status TEXT NOT NULL DEFAULT 'open',
    file TEXT,
    purpose TEXT DEFAULT '',
    opened TEXT DEFAULT '',
    body TEXT DEFAULT '',
    updated_at INTEGER NOT NULL,
    workspace TEXT NOT NULL DEFAULT 'antigravity',
    branch TEXT NOT NULL DEFAULT 'antigravity/main',
    provenance TEXT DEFAULT ''
);
"""

TDAI_KB_DDL = """
CREATE TABLE IF NOT EXISTS session_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    workspace TEXT DEFAULT '',
    session_id TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS kb_cards (
    id TEXT PRIMARY KEY,
    domain TEXT DEFAULT '',
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    tags TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS kb_cards_fts USING fts5(id, title, body, tags);
"""


def init_all_brains(data_root: Path, gemini_cfg: Path, workspace_dir: Path) -> dict[str, str]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    state_dir = gemini_cfg / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    data_root.mkdir(parents=True, exist_ok=True)
    workspace_dir.mkdir(parents=True, exist_ok=True)

    report: dict[str, str] = {}

    # Brain 1 — Local identity (fresh unique UUIDs per user/device, 0600 perms) + blank KB catalog
    ident_path = gemini_cfg / "tdai-identity.json"
    if not ident_path.exists():
        ident = {
            "schema": "antigravity.tdai-identity.v1",
            "profile": "antigravity-swe",
            "base_url": "http://127.0.0.1:8420",
            "team_id": f"team-{uuid.uuid4().hex[:12]}",
            "agent_id": f"agy-{uuid.uuid4().hex[:12]}",
            "user_id": f"user-{uuid.uuid4().hex[:12]}",
            "user_key": f"local-{secrets.token_hex(24)}",
            "created_at": now_iso,
        }
        ident_path.write_text(json.dumps(ident, indent=2) + "\n", encoding="utf-8")
        os.chmod(ident_path, 0o600)
        report["brain1_identity"] = f"created ({ident_path})"
    else:
        report["brain1_identity"] = f"preserved ({ident_path})"

    kb_db = state_dir / "tdai-kb-catalog.sqlite"
    con = sqlite3.connect(str(kb_db))
    con.execute("PRAGMA busy_timeout=5000")
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(TDAI_KB_DDL)
    con.commit()
    con.close()
    report["brain1_kb_catalog"] = f"ready ({kb_db})"

    # Pure-V6 EpochSeal config lock (V7 Semantica OFF by default)
    es_cfg = state_dir / "epochseal_config.json"
    if not es_cfg.exists():
        es_cfg.write_text(
            json.dumps({
                "schema": "antigravity.epochseal.config.v1",
                "enableSemanticaV7": False,
                "systemOneUrl": "http://127.0.0.1:8090/v1/systemone",
            }, indent=2) + "\n",
            encoding="utf-8",
        )
    report["epochseal_v6_lock"] = f"enableSemanticaV7=false ({es_cfg})"

    # Brain 2 — Ars Umbris blank canonical graph root + proposal mailbox
    au_root = data_root / "knowledge-graphs"
    au_mailbox = data_root / "au-mailbox"
    au_root.mkdir(parents=True, exist_ok=True)
    au_mailbox.mkdir(parents=True, exist_ok=True)
    report["brain2_arsumbris"] = f"blank ({au_root})"

    # Brain 3 — Threads blank SQLite store + mirror folder
    threads_dir = data_root / "threads"
    threads_mirror = data_root / "threads-mirror"
    threads_dir.mkdir(parents=True, exist_ok=True)
    threads_mirror.mkdir(parents=True, exist_ok=True)
    tdb = threads_dir / "store.sqlite"
    tcon = sqlite3.connect(str(tdb))
    tcon.execute("PRAGMA busy_timeout=5000")
    tcon.execute("PRAGMA journal_mode=WAL")
    tcon.executescript(THREADS_DDL)
    tcon.execute(
        "INSERT OR IGNORE INTO cutover_meta(key, value) VALUES ('initialized_by', 'antigravity-agi')"
    )
    tcon.commit()
    tcon.close()
    report["brain3_threads"] = f"schema-ready ({tdb})"

    # Brain 4 — Semantica blank CONTEXT_GRAPHS registry + invariants index
    cg_root = data_root / "context-graphs"
    cg_root.mkdir(parents=True, exist_ok=True)
    reg_p = cg_root / "_registry.json"
    if not reg_p.exists():
        reg_p.write_text(
            json.dumps({"schema": "semantica.registry.v1", "updated_at": now_iso, "projects": {}}, indent=2) + "\n",
            encoding="utf-8",
        )
    inv_p = cg_root / "_invariants_index.json"
    if not inv_p.exists():
        inv_p.write_text(
            json.dumps({"schema": "semantica.invariants.v1", "updated_at": now_iso, "by_symbol": {}, "by_project": {}}, indent=2) + "\n",
            encoding="utf-8",
        )
    report["brain4_semantica"] = f"blank-registry ({cg_root})"

    # Plane 5 — Codebase Graphs blank root
    cbg_root = data_root / "codebase-graphs"
    cbg_root.mkdir(parents=True, exist_ok=True)
    report["plane5_codebase_graphs"] = f"blank ({cbg_root})"

    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Initialize blank 5-Plane Multi-Brain schemas for antigravity-agi")
    ap.add_argument("--data-root", default=os.environ.get("AGY_DATA_ROOT", str(Path.home() / ".antigravity-agi/data")))
    ap.add_argument("--gemini-config", default=os.environ.get("AGY_GEMINI_CONFIG", str(Path.home() / ".gemini/config")))
    ap.add_argument("--workspace", default=os.environ.get("AGY_WORKSPACE", str(Path.home() / "Workspace")))
    args = ap.parse_args()

    res = init_all_brains(
        Path(args.data_root).expanduser(),
        Path(args.gemini_config).expanduser(),
        Path(args.workspace).expanduser(),
    )
    print(json.dumps({"ok": True, "brains": res}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

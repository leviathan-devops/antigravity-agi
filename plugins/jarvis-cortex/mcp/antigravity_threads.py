#!/usr/bin/env python3
"""Antigravity-Native Threads Engine (Post-2026-11-25 Aether -> Antigravity Cutover).

Architecture:
  - PRIMARY WRITABLE STORE (Antigravity):
      SQLite WAL: ~/.antigravity-agi/data/threads/store.sqlite
      Mirror:     ~/.antigravity-agi/data/threads-mirror/antigravity/
      origin = 'antigravity', workspace = 'antigravity'
  - HISTORICAL CONTEXT (Aether — STRICTLY READ-ONLY, NEVER MUTATED):
      SQLite RO:  ~/.omp/threads/store.sqlite  (omp + mimocode)
      Mirror RO:  data/threads-mirror/{omp,mimocode}/

Laws enforced mechanically:
  1. ZERO writes ever touch ~/.omp/threads/store.sqlite or data/threads-mirror/{omp,mimocode}/.
  2. Attempting to write to a slug that exists only in historical Aether fails closed with
     AETHER_HISTORICAL_FREEZE_REFUSED.
  3. Append-only stream (## [YYYY-MM-DD HH:MM] title + tags:), micro-threads (### micro/<name>),
     per-thread structured thread_objects, max-3 pins in Antigravity store, strict secret refusal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

EMBED_URL = os.environ.get("AGY_EMBED_URL", "http://127.0.0.1:18082/v1/embeddings")
EMBED_MODEL = os.environ.get("AGY_EMBED_MODEL", "nomic-embed")

AGY_HOME = Path(os.environ.get("AGY_HOME", os.environ.get("AGY_DATA_ROOT", str(Path.home() / ".antigravity-agi/data")))).expanduser()
AGY_DB = Path(os.environ.get("AGY_THREADS_DB", str(AGY_HOME / "threads" / "store.sqlite")))
AGY_MIRROR_ROOT = Path(
    os.environ.get(
        "AGY_THREADS_MIRROR",
        str(Path(os.environ.get("AGY_DATA_ROOT", str(Path.home() / ".antigravity-agi/data"))) / "threads-mirror/antigravity"),
    )
)
THREADS_ROOT = AGY_MIRROR_ROOT.parent
AETHER_RO_DB = Path(os.environ.get("AETHER_THREADS_RO_DB", "~/.omp/threads/store.sqlite")).expanduser()
CUTOVER_DATE = "2026-11-25"
MAX_PINS = 3
HARNESS_TAG = (os.environ.get("THREADS_HARNESS_TAG") or "AGY").strip().strip("()") or "AGY"
SYNC_TDAI_DEFAULT = os.environ.get("THREADS_SYNC_TDAI", "1" if HARNESS_TAG.upper() == "AGY" else "0").strip().lower() not in ("0", "false", "no", "off")


def apply_harness_watermark(body: str, tag: str | None = None) -> str:
    """Ensure every written Threads entry begins with (<HARNESS>) at the top (idempotent)."""
    clean = (body or "").strip()
    htag = (tag or HARNESS_TAG).strip().strip("()") or "AGY"
    marker = f"({htag})"
    if re.match(r"^\([A-Za-z0-9._-]{2,16}\)(?:\s|$)", clean):
        return clean
    return f"{marker}\n\n{clean}" if clean else marker

_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(TOKEN|SECRET|PASSWORD|PASSWD|API[_-]?KEY|AUTHORIZATION|X-TDAI-USER-KEY)\b\s*[:=]\s*[^\s'\"]+"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"\b(sk|ghp|gho|glpat|xoxb|xoxp|AIza)[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
]


def check_no_secret(*texts: str) -> str | None:
    joined = "\n".join(t for t in texts if t)
    for pat in _SECRET_PATTERNS:
        if pat.search(joined):
            return "THREADS_SECRET_REFUSED: remove keys, tokens, passwords, or Authorization values (paths and sha prefixes only)"
    return None


def norm_slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", raw.strip().lower()).strip("-")


def now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def now_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def today_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def init_agy_db() -> sqlite3.Connection:
    AGY_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(AGY_DB), timeout=10.0)
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=5000;")
    con.executescript(
        """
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
        CREATE TABLE IF NOT EXISTS pinned (
            slug TEXT PRIMARY KEY,
            pinned_at INTEGER NOT NULL
        );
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
        CREATE TABLE IF NOT EXISTS tdai_mirror_hashes (
            sha256 TEXT PRIMARY KEY,
            source_ref TEXT NOT NULL,
            tdai_msg_id TEXT DEFAULT '',
            mirrored_at TEXT NOT NULL
        );
        """
    )
    con.execute(
        "INSERT OR IGNORE INTO cutover_meta(key, value) VALUES('cutover_date', ?), ('substrate', 'antigravity'), ('historical_freeze', 'aether (omp + mimocode) read-only'), ('git_branch', 'antigravity/main')",
        (CUTOVER_DATE,),
    )
    con.commit()
    return con


def open_aether_ro() -> sqlite3.Connection | None:
    if not AETHER_RO_DB.is_file():
        return None
    try:
        return sqlite3.connect(f"file:{AETHER_RO_DB}?mode=ro", uri=True, timeout=3.0)
    except Exception:
        return None


def _aether_has_slug(slug: str) -> str | None:
    ro = open_aether_ro()
    if not ro:
        return None
    try:
        row = ro.execute("SELECT workspace FROM threads WHERE slug=?", (slug,)).fetchone()
        return row[0] if row else None
    finally:
        ro.close()


def _parse_micros(body: str) -> dict[str, tuple[str, str]]:
    """Return {name: (heading_line, section_body)} for all ### micro/<name> sections."""
    lines = (body or "").splitlines()
    micros: dict[str, list[str]] = {}
    headings: dict[str, str] = {}
    cur: str | None = None
    for ln in lines:
        m = re.match(r"^###\s+micro/([^\s—]+)(?:\s+—\s+.*)?$", ln.strip())
        if m:
            cur = m.group(1).strip()
            headings[cur] = ln.strip()
            micros[cur] = []
            continue
        if cur is not None:
            micros[cur].append(ln)
    return {k: (headings[k], "\n".join(v).strip()) for k, v in micros.items()}


def rebuild_mirror(con: sqlite3.Connection) -> dict:
    """Write-through disk mirror ONLY under data/threads-mirror/antigravity/."""
    AGY_MIRROR_ROOT.mkdir(parents=True, exist_ok=True)
    branches_dir = AGY_MIRROR_ROOT / "_branches"
    db_dir = AGY_MIRROR_ROOT / "db"
    branches_dir.mkdir(parents=True, exist_ok=True)
    db_dir.mkdir(parents=True, exist_ok=True)

    rows = con.execute(
        "SELECT slug, kind, status, purpose, opened, body, updated_at, branch FROM threads ORDER BY slug ASC"
    ).fetchall()
    pinned_set = {r[0] for r in con.execute("SELECT slug FROM pinned").fetchall()}

    index_lines = [
        "# THREADS / ANTIGRAVITY — Active Canonical Journal Mirror",
        "",
        f"_Cutover Date: `{CUTOVER_DATE}` · Active Substrate: `antigravity` · Git Branch: `antigravity/main`_",
        f"_Source of truth: `{AGY_DB}` (SQLite WAL). Historical Aether threads (`../omp/`, `../mimocode/`) are FROZEN READ-ONLY._",
        "",
        "| workspace | slug | kind | status | pinned | sqlite | micros | file |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for slug, kind, status, purpose, opened, body, updated_at, branch in rows:
        md_path = AGY_MIRROR_ROOT / f"{slug}.md"
        micros = _parse_micros(body or "")
        micro_list = " ".join(f"micro/{m}" for m in micros.keys()) if micros else "—"
        db_link = db_dir / f"{slug}.sqlite"
        if db_link.is_symlink() or db_link.exists():
            try:
                if not db_link.is_symlink() or os.readlink(db_link) != str(AGY_DB):
                    db_link.unlink()
                    db_link.symlink_to(AGY_DB)
            except OSError:
                pass
        else:
            try:
                db_link.symlink_to(AGY_DB)
            except OSError:
                pass

        # Write thread markdown file
        md_content = (body or "").strip()
        if not md_content.startswith("# "):
            md_content = (
                f"# {slug}\n\n"
                f"- substrate: `antigravity`\n"
                f"- branch: `{branch}`\n"
                f"- kind: `{kind}` | status: `{status}` | opened: `{opened}`\n"
                f"- purpose: {purpose}\n\n"
                + md_content
            )
        md_path.write_text(md_content + "\n", encoding="utf-8")

        # Write per-micro-thread mirror files
        if micros:
            m_dir = branches_dir / slug / "micro"
            m_dir.mkdir(parents=True, exist_ok=True)
            for mname, (heading, mbody) in micros.items():
                (m_dir / f"{mname}.md").write_text(f"{heading}\n\n{mbody}\n", encoding="utf-8")

        pin_mark = "★" if slug in pinned_set else "—"
        index_lines.append(
            f"| antigravity | {slug} | {kind} | {status} | {pin_mark} | [{slug}.sqlite](db/{slug}.sqlite) | {micro_list} | [{slug}.md]({slug}.md) |"
        )

    (AGY_MIRROR_ROOT / "INDEX.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")

    manifest = {
        "cutover_date": CUTOVER_DATE,
        "active_substrate": "antigravity",
        "git_branch": "antigravity/main",
        "primary_store_sqlite": str(AGY_DB),
        "primary_mirror_dir": str(AGY_MIRROR_ROOT),
        "historical_aether_freeze": {
            "status": "READ_ONLY",
            "store_sqlite": str(AETHER_RO_DB),
            "mirror_dirs": [
                str(THREADS_ROOT / "omp"),
                str(THREADS_ROOT / "mimocode"),
            ],
            "policy": "Zero writes from Antigravity sessions may target Aether/OMP/Mimocode threads or branches.",
        },
        "antigravity_thread_count": len(rows),
        "updated_utc": datetime.now(timezone.utc).isoformat(),
    }
    (AGY_MIRROR_ROOT / "CUTOVER_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def cmd_bootstrap_cutover() -> str:
    con = init_agy_db()
    try:
        # Fork antigravity-journal cleanly from historical RO store if not yet present
        exists = con.execute("SELECT 1 FROM threads WHERE slug='antigravity-journal'").fetchone()
        forked = False
        if not exists:
            ro = open_aether_ro()
            if ro:
                try:
                    row = ro.execute(
                        "SELECT kind, status, purpose, opened, body FROM threads WHERE slug='antigravity-journal'"
                    ).fetchone()
                    entries = ro.execute(
                        "SELECT ts, title, tags, body FROM entries WHERE slug='antigravity-journal' ORDER BY id ASC"
                    ).fetchall()
                finally:
                    ro.close()
                if row:
                    kind, status, purpose, opened, body = row
                    con.execute(
                        """INSERT INTO threads(slug, kind, origin, status, file, purpose, opened, body, updated_at, workspace, branch, provenance)
                           VALUES(?, ?, 'antigravity', ?, ?, ?, ?, ?, ?, 'antigravity', 'antigravity/main', ?)""",
                        (
                            "antigravity-journal",
                            kind or "master",
                            "open",
                            str(AGY_MIRROR_ROOT / "antigravity-journal.md"),
                            purpose or "Antigravity SWE harness master journal",
                            opened or CUTOVER_DATE,
                            body or "",
                            now_ms(),
                            f"forked from historical Aether omp:antigravity-journal on {CUTOVER_DATE}",
                        ),
                    )
                    for ts, title, tags, ebody in entries:
                        con.execute(
                            "INSERT OR IGNORE INTO entries(slug, ts, title, tags, body, origin) VALUES(?,?,?,?,?,'antigravity')",
                            ("antigravity-journal", ts, title, tags, ebody),
                        )
                    forked = True

            if not forked:
                con.execute(
                    """INSERT INTO threads(slug, kind, origin, status, file, purpose, opened, body, updated_at, workspace, branch, provenance)
                       VALUES('antigravity-journal', 'master', 'antigravity', 'open', ?, ?, ?, ?, ?, 'antigravity', 'antigravity/main', ?)""",
                    (
                        str(AGY_MIRROR_ROOT / "antigravity-journal.md"),
                        "Antigravity SWE harness master journal — OS warheads, MCP tools, memory/RSI stack, and system logs",
                        CUTOVER_DATE,
                        "# antigravity-journal\n\nAntigravity-native master engineering journal.\n",
                        now_ms(),
                        f"created native on {CUTOVER_DATE}",
                    ),
                )

        # Pin antigravity-journal in Antigravity store
        con.execute("INSERT OR IGNORE INTO pinned(slug, pinned_at) VALUES('antigravity-journal', ?)", (now_ms(),))

        # Open clean antigravity-rsi master thread for Kernel 1 & Kernel 2 work
        if not con.execute("SELECT 1 FROM threads WHERE slug='antigravity-rsi'").fetchone():
            con.execute(
                """INSERT INTO threads(slug, kind, origin, status, file, purpose, opened, body, updated_at, workspace, branch, provenance)
                   VALUES('antigravity-rsi', 'master', 'antigravity', 'open', ?, ?, ?, ?, ?, 'antigravity', 'antigravity/main', ?)""",
                (
                    str(AGY_MIRROR_ROOT / "antigravity-rsi.md"),
                    "Antigravity Fractal RSI & Thanatos Operator-Mind Architecture (Kernel 1 Engineering-RSI + Kernel 2 Operator-Cortex)",
                    CUTOVER_DATE,
                    "# antigravity-rsi\n\n- substrate: `antigravity`\n- branch: `antigravity/main`\n- purpose: Antigravity Fractal RSI & Thanatos Operator-Mind Architecture (Kernel 1 + Kernel 2)\n",
                    now_ms(),
                    f"created native on {CUTOVER_DATE}",
                ),
            )

        con.commit()
        manifest = rebuild_mirror(con)

        # Write read-only historical freeze notice at THREADS/AETHER_HISTORICAL_FREEZE.md
        freeze_doc = THREADS_ROOT / "AETHER_HISTORICAL_FREEZE.md"
        freeze_doc.write_text(
            f"""# Aether -> Antigravity Threads Cutover & Historical Freeze ({CUTOVER_DATE})

Effective **{CUTOVER_DATE}**, the operator has transitioned primary engineering operations from the **Aether** substrate (`omp/` + `mimocode/` backed by `~/.omp/threads/store.sqlite`) to **Google Antigravity** (`antigravity/` backed by `{AGY_DB}`).

## Non-Negotiable Hygiene Rules
1. **`THREADS/omp/` and `THREADS/mimocode/` are READ-ONLY HISTORICAL AETHER CONTEXT.**
   - Preserved 100% intact for cross-era recall and auditability.
   - Zero Antigravity sessions, hooks, plugins, or MCP calls may append to, edit, close, or merge threads inside `~/.omp/threads/store.sqlite` or `THREADS/{{omp,mimocode}}/`.
2. **`THREADS/antigravity/` is the ONLY active canonical Threads write target from `{CUTOVER_DATE}` onward.**
   - Canonical SQLite WAL store: `{AGY_DB}`
   - Mirror root: `{AGY_MIRROR_ROOT}`
   - Active harness git branch: `antigravity/main`
3. **Mechanical Enforcement:** `threads_mcp_server.py` and `agy-threads` open `~/.omp/threads/store.sqlite` strictly in `?mode=ro` and reject any write targeting a historical Aether-only slug with `AETHER_HISTORICAL_FREEZE_REFUSED`.
""",
            encoding="utf-8",
        )
        return json.dumps({"ok": True, "forked_journal": forked, "manifest": manifest}, indent=2)
    finally:
        con.close()


def cmd_status() -> str:
    con = init_agy_db()
    try:
        agy_cnt = con.execute("SELECT COUNT(*) FROM threads").fetchone()[0]
        agy_open = con.execute("SELECT COUNT(*) FROM threads WHERE status='open'").fetchone()[0]
        agy_pins = con.execute("SELECT COUNT(*) FROM pinned").fetchone()[0]
    finally:
        con.close()
    aether_omp = aether_mimo = 0
    ro = open_aether_ro()
    if ro:
        try:
            for ws, cnt in ro.execute("SELECT workspace, COUNT(*) FROM threads GROUP BY workspace").fetchall():
                if ws == "omp":
                    aether_omp = cnt
                elif ws == "mimocode":
                    aether_mimo = cnt
        finally:
            ro.close()
    return (
        f"ACTIVE SUBSTRATE: antigravity (branch=antigravity/main, cutover={CUTOVER_DATE})\n"
        f"  primary_db:   {AGY_DB} (threads={agy_cnt}, open={agy_open}, pinned={agy_pins}/{MAX_PINS})\n"
        f"  mirror_dir:   {AGY_MIRROR_ROOT}\n"
        f"HISTORICAL AETHER (FROZEN READ-ONLY):\n"
        f"  ro_db:        {AETHER_RO_DB} (omp={aether_omp}, mimocode={aether_mimo}, writable=FALSE)"
    )


def cmd_list(workspace: str = "", include_closed: bool = True) -> str:
    ws_filter = workspace.strip().lower()
    rows_out: list[tuple[int, str, str, str, str, str]] = []
    seen_slugs: set[str] = set()

    if ws_filter in ("", "antigravity"):
        con = init_agy_db()
        try:
            pins = {r[0] for r in con.execute("SELECT slug FROM pinned").fetchall()}
            for slug, kind, status, purpose in con.execute(
                "SELECT slug, kind, status, purpose FROM threads ORDER BY updated_at DESC"
            ).fetchall():
                if not include_closed and status == "closed":
                    continue
                seen_slugs.add(slug)
                rows_out.append((1 if slug in pins else 0, "antigravity", slug, kind, status, (purpose or "")[:100]))
        finally:
            con.close()

    if ws_filter in ("", "aether", "omp", "mimocode"):
        ro = open_aether_ro()
        if ro:
            try:
                for slug, ws, kind, status, purpose in ro.execute(
                    "SELECT slug, workspace, kind, status, purpose FROM threads ORDER BY updated_at DESC"
                ).fetchall():
                    if slug in seen_slugs:
                        continue
                    if ws_filter in ("omp", "mimocode") and ws != ws_filter:
                        continue
                    if not include_closed and status == "closed":
                        continue
                    rows_out.append((0, f"aether/{ws} [RO]", slug, kind, status, (purpose or "")[:100]))
            finally:
                ro.close()

    rows_out.sort(key=lambda r: (-r[0], 0 if r[1] == "antigravity" else 1, r[2]))
    lines = ["pinned\tworkspace\tslug\tkind\tstatus\tpurpose"]
    for p, ws, slug, kind, status, purp in rows_out:
        lines.append(f"{'★' if p else '-'}\t{ws}\t{slug}\t{kind}\t{status}\t{purp}")
    return "\n".join(lines)


def cmd_read(slug: str, max_chars: int = 24000, tail_only: bool = False) -> str:
    s = norm_slug(slug)
    if not s:
        return "THREADS_BAD_ARGS: slug is required"
    con = init_agy_db()
    try:
        row = con.execute(
            "SELECT slug, workspace, kind, origin, status, opened, purpose, body, branch FROM threads WHERE slug=?",
            (s,),
        ).fetchone()
        if row:
            obj_cnt = con.execute("SELECT COUNT(*) FROM thread_objects WHERE slug=?", (s,)).fetchone()[0]
            entry_cnt = con.execute("SELECT COUNT(*) FROM entries WHERE slug=?", (s,)).fetchone()[0]
            pinned = con.execute("SELECT 1 FROM pinned WHERE slug=?", (s,)).fetchone() is not None
            body = row[7] or ""
            total = len(body)
            if max_chars > 0 and total > max_chars:
                body = (body[-max_chars:] if tail_only else body[:max_chars]) + f"\n\n[TRUNCATED shown={max_chars} total={total}]"
            return (
                f"slug={row[0]} workspace={row[1]} branch={row[8]} kind={row[2]} origin={row[3]} status={row[4]} "
                f"opened={row[5]} pinned={pinned} writable=True entries={entry_cnt} objects={obj_cnt} bytes={total}\n"
                f"purpose={row[6]}\n---\n{body}"
            )
    finally:
        con.close()

    # Fallback read-only lookup in historical Aether
    ro = open_aether_ro()
    if ro:
        try:
            row = ro.execute(
                "SELECT slug, workspace, kind, origin, status, opened, purpose, body FROM threads WHERE slug=?",
                (s,),
            ).fetchone()
            if row:
                obj_cnt = ro.execute("SELECT COUNT(*) FROM thread_objects WHERE slug=?", (s,)).fetchone()[0]
                entry_cnt = ro.execute("SELECT COUNT(*) FROM entries WHERE slug=?", (s,)).fetchone()[0]
                pinned = ro.execute("SELECT 1 FROM pinned WHERE slug=?", (s,)).fetchone() is not None
                body = row[7] or ""
                total = len(body)
                if max_chars > 0 and total > max_chars:
                    body = (body[-max_chars:] if tail_only else body[:max_chars]) + f"\n\n[TRUNCATED shown={max_chars} total={total}]"
                return (
                    f"[HISTORICAL AETHER — READ-ONLY FROZEN {CUTOVER_DATE}]\n"
                    f"slug={row[0]} workspace=aether/{row[1]} kind={row[2]} origin={row[3]} status={row[4]} "
                    f"opened={row[5]} pinned={pinned} writable=False entries={entry_cnt} objects={obj_cnt} bytes={total}\n"
                    f"purpose={row[6]}\n---\n{body}"
                )
        finally:
            ro.close()
    return f"THREADS_NOT_FOUND: no thread '{s}'"


def cmd_discover(query: str, workspace: str = "") -> str:
    q = query.strip().lower()
    if not q:
        return "THREADS_BAD_ARGS: query is required"
    ws_filter = workspace.strip().lower()
    hits: list[str] = []
    seen: set[str] = set()

    if ws_filter in ("", "antigravity"):
        con = init_agy_db()
        try:
            for slug, kind, status, purpose, body in con.execute(
                "SELECT slug, kind, status, purpose, body FROM threads ORDER BY updated_at DESC"
            ).fetchall():
                blob = f"{slug}\n{purpose}\n{body}".lower()
                if q in blob:
                    seen.add(slug)
                    cnt = blob.count(q)
                    hits.append(f"[antigravity] {slug} ({kind}/{status}, hits={cnt}) — {(purpose or '')[:100]}")
        finally:
            con.close()

    if ws_filter in ("", "aether", "omp", "mimocode"):
        ro = open_aether_ro()
        if ro:
            try:
                for slug, ws, kind, status, purpose, body in ro.execute(
                    "SELECT slug, workspace, kind, status, purpose, body FROM threads ORDER BY updated_at DESC"
                ).fetchall():
                    if slug in seen:
                        continue
                    if ws_filter in ("omp", "mimocode") and ws != ws_filter:
                        continue
                    blob = f"{slug}\n{purpose}\n{body}".lower()
                    if q in blob:
                        cnt = blob.count(q)
                        hits.append(f"[aether/{ws} RO] {slug} ({kind}/{status}, hits={cnt}) — {(purpose or '')[:100]}")
            finally:
                ro.close()
    return "\n".join(hits[:40]) if hits else f"(no matches for '{query}')"


def cmd_open(slug: str, kind: str = "log", purpose: str = "") -> str:
    s = norm_slug(slug)
    k = (kind or "log").strip().lower()
    if not s:
        return "THREADS_BAD_ARGS: slug is required"
    if err := check_no_secret(s, purpose):
        return err
    con = init_agy_db()
    try:
        if con.execute("SELECT 1 FROM threads WHERE slug=?", (s,)).fetchone():
            return f"THREADS_EXISTS: antigravity thread '{s}' already exists"
        aether_ws = _aether_has_slug(s)
        prov = f"fresh antigravity branch (historical aether/{aether_ws}:{s} remains frozen RO)" if aether_ws else f"created native on {CUTOVER_DATE}"
        body = (
            f"# {s}\n\n"
            f"- substrate: `antigravity`\n"
            f"- branch: `antigravity/main`\n"
            f"- kind: `{k}` | opened: `{today_iso()}`\n"
            f"- purpose: {purpose.strip()}\n"
        )
        con.execute(
            """INSERT INTO threads(slug, kind, origin, status, file, purpose, opened, body, updated_at, workspace, branch, provenance)
               VALUES(?, ?, 'antigravity', 'open', ?, ?, ?, ?, ?, 'antigravity', 'antigravity/main', ?)""",
            (s, k, str(AGY_MIRROR_ROOT / f"{s}.md"), purpose.strip(), today_iso(), body, now_ms(), prov),
        )
        con.commit()
        rebuild_mirror(con)
        return f"OPENED antigravity/{s} (kind={k}, mirror={AGY_MIRROR_ROOT / (s + '.md')})"
    finally:
        con.close()


def _require_agy_writable(con: sqlite3.Connection, slug: str) -> tuple[str | None, str | None]:
    row = con.execute("SELECT status, body FROM threads WHERE slug=?", (slug,)).fetchone()
    if row:
        if row[0] == "closed":
            return None, f"THREADS_CLOSED: antigravity thread '{slug}' is closed"
        return row[1] or "", None
    aether_ws = _aether_has_slug(slug)
    if aether_ws:
        return None, (
            f"AETHER_HISTORICAL_FREEZE_REFUSED: '{slug}' belongs to read-only historical Aether "
            f"(aether/{aether_ws}). Open a dedicated Antigravity thread via threads_open('{slug}', ...) "
            f"or write to 'antigravity-journal' under THREADS/antigravity/."
        )
    return None, f"THREADS_NOT_FOUND: no antigravity thread '{slug}' (call threads_open first)"


def cmd_append(slug: str, title: str, tags: str, body: str) -> str:
    s = norm_slug(slug)
    if not s or not title.strip():
        return "THREADS_BAD_ARGS: slug and title are required"
    if err := check_no_secret(title, tags, body):
        return err
    con = init_agy_db()
    try:
        cur_body, err = _require_agy_writable(con, s)
        if err:
            return err
        ts = now_ts()
        tag_str = tags.strip() or "antigravity"
        stamped_body = apply_harness_watermark(body)
        block = f"\n\n## [{ts}] {title.strip()}\ntags: {tag_str}\n\n{stamped_body}\n"
        # Insert before first ### micro/ section if present so Main stays cleanly above micros
        m = re.search(r"(?m)^###\s+micro/", cur_body)
        if m:
            new_body = cur_body[: m.start()].rstrip() + block + "\n" + cur_body[m.start() :]
        else:
            new_body = cur_body.rstrip() + block
        con.execute("UPDATE threads SET body=?, updated_at=? WHERE slug=?", (new_body, now_ms(), s))
        con.execute(
            "INSERT OR IGNORE INTO entries(slug, ts, title, tags, body, origin) VALUES(?,?,?,?,?,'antigravity')",
            (s, ts, title.strip(), tag_str, stamped_body),
        )
        con.commit()
        rebuild_mirror(con)
        return f"APPENDED antigravity/{s} [{ts}] {title.strip()}"
    finally:
        con.close()


def cmd_micro_list(slug: str) -> str:
    s = norm_slug(slug)
    con = init_agy_db()
    try:
        row = con.execute("SELECT body FROM threads WHERE slug=?", (s,)).fetchone()
    finally:
        con.close()
    source = "antigravity"
    if not row:
        ro = open_aether_ro()
        if ro:
            try:
                row = ro.execute("SELECT body FROM threads WHERE slug=?", (s,)).fetchone()
                source = "aether [RO]"
            finally:
                ro.close()
    if not row:
        return f"THREADS_NOT_FOUND: no thread '{s}'"
    micros = _parse_micros(row[0] or "")
    if not micros:
        return f"({source}/{s}: no micro-threads)"
    return "\n".join(f"[{source}] micro/{k} ({len(v[1])} chars)" for k, v in micros.items())


def cmd_micro_read(slug: str, name: str) -> str:
    s = norm_slug(slug)
    mname = norm_slug(name.replace("micro/", ""))
    con = init_agy_db()
    try:
        row = con.execute("SELECT body FROM threads WHERE slug=?", (s,)).fetchone()
    finally:
        con.close()
    if not row:
        ro = open_aether_ro()
        if ro:
            try:
                row = ro.execute("SELECT body FROM threads WHERE slug=?", (s,)).fetchone()
            finally:
                ro.close()
    if not row:
        return f"THREADS_NOT_FOUND: no thread '{s}'"
    micros = _parse_micros(row[0] or "")
    if mname not in micros:
        return f"THREADS_MICRO_NOT_FOUND: '{s}' has no micro/{mname}"
    heading, body = micros[mname]
    return f"{heading}\n\n{body}"


def cmd_micro_append(slug: str, name: str, title: str, tags: str, body: str) -> str:
    s = norm_slug(slug)
    mname = norm_slug(name.replace("micro/", ""))
    if not s or not mname or not title.strip():
        return "THREADS_BAD_ARGS: slug, micro name, and title are required"
    if err := check_no_secret(mname, title, tags, body):
        return err
    con = init_agy_db()
    try:
        cur_body, err = _require_agy_writable(con, s)
        if err:
            return err
        ts = now_ts()
        tag_str = tags.strip() or "antigravity"
        stamped_body = apply_harness_watermark(body)
        entry = f"\n\n## [{ts}] {title.strip()}\ntags: {tag_str}\n\n{stamped_body}\n"

        pat = re.compile(rf"(?m)^###\s+micro/{re.escape(mname)}(?:\s+—\s+.*)?$")
        hit = pat.search(cur_body)
        if hit:
            # Find next ### micro/ after this one
            nxt = re.search(r"(?m)^###\s+micro/", cur_body[hit.end() :])
            if nxt:
                pos = hit.end() + nxt.start()
                new_body = cur_body[:pos].rstrip() + entry + "\n" + cur_body[pos:]
            else:
                new_body = cur_body.rstrip() + entry
        else:
            new_body = cur_body.rstrip() + f"\n\n### micro/{mname} — {mname}\ntags: {tag_str}" + entry

        con.execute("UPDATE threads SET body=?, updated_at=? WHERE slug=?", (new_body, now_ms(), s))
        con.execute(
            "INSERT OR IGNORE INTO entries(slug, ts, title, tags, body, origin) VALUES(?,?,?,?,?,'antigravity')",
            (s, ts, f"micro/{mname} {title.strip()}", tag_str, stamped_body),
        )
        con.commit()
        rebuild_mirror(con)
        return f"APPENDED antigravity/{s}#micro/{mname} [{ts}] {title.strip()}"
    finally:
        con.close()


def cmd_pinned(include_bodies: bool = False) -> str:
    con = init_agy_db()
    try:
        rows = con.execute(
            "SELECT t.slug, t.kind, t.purpose, t.body FROM pinned p JOIN threads t ON t.slug=p.slug ORDER BY p.pinned_at ASC"
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return "(no pinned antigravity threads)"
    out = []
    for slug, kind, purp, body in rows:
        out.append(f"★ antigravity/{slug} ({kind}) — {purp}")
        if include_bodies:
            out.append((body or "")[:6000])
            out.append("---")
    return "\n".join(out)


def cmd_pin(slug: str) -> str:
    s = norm_slug(slug)
    con = init_agy_db()
    try:
        _, err = _require_agy_writable(con, s)
        if err:
            return err
        cnt = con.execute("SELECT COUNT(*) FROM pinned").fetchone()[0]
        already = con.execute("SELECT 1 FROM pinned WHERE slug=?", (s,)).fetchone()
        if not already and cnt >= MAX_PINS:
            return f"THREADS_PIN_LIMIT: max {MAX_PINS} pinned threads reached; unpin one first"
        con.execute("INSERT OR REPLACE INTO pinned(slug, pinned_at) VALUES(?, ?)", (s, now_ms()))
        con.commit()
        rebuild_mirror(con)
        return f"PINNED antigravity/{s}"
    finally:
        con.close()


def cmd_unpin(slug: str) -> str:
    s = norm_slug(slug)
    con = init_agy_db()
    try:
        con.execute("DELETE FROM pinned WHERE slug=?", (s,))
        con.commit()
        rebuild_mirror(con)
        return f"UNPINNED antigravity/{s}"
    finally:
        con.close()


def cmd_close(slug: str) -> str:
    s = norm_slug(slug)
    con = init_agy_db()
    try:
        _, err = _require_agy_writable(con, s)
        if err:
            return err
        con.execute("UPDATE threads SET status='closed', updated_at=? WHERE slug=?", (now_ms(), s))
        con.execute("DELETE FROM pinned WHERE slug=?", (s,))
        con.commit()
        rebuild_mirror(con)
        return f"CLOSED antigravity/{s}"
    finally:
        con.close()


def cmd_obj(action: str, slug: str, kind: str = "", key: str = "", status: str = "open", data_json: str = "") -> str:
    s = norm_slug(slug)
    act = action.strip().lower()
    if err := check_no_secret(key, data_json):
        return err
    con = init_agy_db()
    try:
        if act == "list":
            q = "SELECT kind, okey, status, path, data, updated_at FROM thread_objects WHERE slug=?"
            params: list = [s]
            if kind:
                q += " AND kind=?"
                params.append(kind)
            if status:
                q += " AND status=?"
                params.append(status)
            rows = con.execute(q + " ORDER BY id DESC", params).fetchall()
            if not rows:
                ro = open_aether_ro()
                if ro:
                    try:
                        rows = ro.execute(q + " ORDER BY id DESC", params).fetchall()
                    finally:
                        ro.close()
            return json.dumps(
                [{"kind": r[0], "key": r[1], "status": r[2], "path": r[3], "data": r[4], "updated_at": r[5]} for r in rows],
                indent=2,
            )
        if act == "get":
            row = con.execute(
                "SELECT kind, okey, status, path, data, updated_at FROM thread_objects WHERE slug=? AND kind=? AND okey=?",
                (s, kind, key),
            ).fetchone()
            return json.dumps(dict(zip(["kind", "key", "status", "path", "data", "updated_at"], row)), indent=2) if row else "NOT_FOUND"
        _, err = _require_agy_writable(con, s)
        if err:
            return err
        if act == "add":
            sha = hashlib.sha256((data_json or key).encode("utf-8")).hexdigest()[:16]
            con.execute(
                """INSERT OR REPLACE INTO thread_objects(slug, kind, okey, status, data, sha16, updated_at)
                   VALUES(?, ?, ?, ?, ?, ?, datetime('now'))""",
                (s, kind, key, status or "open", data_json or "{}", sha),
            )
            con.commit()
            rebuild_mirror(con)
            return f"OBJ ADDED antigravity/{s} {kind}:{key} ({status or 'open'})"
        if act == "set":
            con.execute(
                "UPDATE thread_objects SET status=?, updated_at=datetime('now') WHERE slug=? AND kind=? AND okey=?",
                (status, s, kind, key),
            )
            con.commit()
            rebuild_mirror(con)
            return f"OBJ UPDATED antigravity/{s} {kind}:{key} -> {status}"
        if act == "rm":
            con.execute("DELETE FROM thread_objects WHERE slug=? AND kind=? AND okey=?", (s, kind, key))
            con.commit()
            rebuild_mirror(con)
            return f"OBJ REMOVED antigravity/{s} {kind}:{key}"
        return "THREADS_BAD_ARGS"
    finally:
        con.close()


def _sha256_text(text: str) -> str:
    norm = re.sub(r"\s+", " ", (text or "").strip())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _parse_micro_entries(micro_body: str) -> list[dict]:
    """Parse a microthread body into indexed dated entries with exact line ranges."""
    lines = (micro_body or "").splitlines()
    entries: list[dict] = []
    cur: dict | None = None

    for idx, ln in enumerate(lines, start=1):
        m = re.match(r"^##\s+\[(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})\]\s+(.+)$", ln.strip())
        if m:
            if cur is not None:
                cur["end_line"] = idx - 1
                cur["body"] = "\n".join(cur["_lines"]).strip()
                cur["sha256"] = _sha256_text(cur["title"] + "\n" + cur["body"])
                del cur["_lines"]
                entries.append(cur)
            cur = {
                "entry_index": len(entries) + 1,
                "ts": m.group(1).strip(),
                "title": m.group(2).strip(),
                "tags": "",
                "start_line": idx,
                "end_line": idx,
                "_lines": [],
            }
            continue
        if cur is not None:
            if not cur["tags"] and ln.strip().lower().startswith("tags:") and not cur["_lines"]:
                cur["tags"] = ln.strip()[5:].strip()
            else:
                cur["_lines"].append(ln)

    if cur is not None:
        cur["end_line"] = len(lines)
        cur["body"] = "\n".join(cur["_lines"]).strip()
        cur["sha256"] = _sha256_text(cur["title"] + "\n" + cur["body"])
        del cur["_lines"]
        entries.append(cur)

    # Fallback: if microthread has content without ## [ts] headers, return as 1 entry
    if not entries and (micro_body or "").strip():
        txt = micro_body.strip()
        entries.append(
            {
                "entry_index": 1,
                "ts": "",
                "title": "(unheaded microthread body)",
                "tags": "",
                "start_line": 1,
                "end_line": len(lines),
                "body": txt,
                "sha256": _sha256_text(txt),
            }
        )
    return entries


def _embed_texts(texts: list[str], timeout: float = 2.0) -> list[list[float]] | None:
    """Batch-embed via local 768-dim nomic-embed (:18082); fail open to None if offline."""
    if not texts:
        return None
    try:
        payload = json.dumps(
            {"model": EMBED_MODEL, "input": [t[:3000] for t in texts]},
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            EMBED_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = data.get("data") or []
        if len(items) != len(texts):
            return None
        return [it["embedding"] for it in items]
    except Exception:
        return None


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / (na * nb)


def _split_keywords(raw: str) -> list[str]:
    s = re.sub(r"[\[\]\"']", " ", str(raw or ""))
    toks = [t.strip().lower() for t in re.split(r"[,;\s]+", s) if len(t.strip()) >= 2]
    seen: list[str] = []
    for t in toks:
        if t not in seen:
            seen.append(t)
    return seen


def _keyword_score(entry: dict, kw_tokens: list[str], raw_query: str) -> tuple[float, list[str]]:
    if not kw_tokens:
        return 0.0, []
    title_l = (entry.get("title") or "").lower()
    tags_l = (entry.get("tags") or "").lower()
    body_l = (entry.get("body") or "").lower()
    matched: list[str] = []
    pts = 0.0
    for tok in kw_tokens:
        hit_t = tok in title_l
        hit_g = tok in tags_l
        hit_b = tok in body_l
        if hit_t or hit_g or hit_b:
            matched.append(tok)
            pts += (1.0 if hit_b else 0.0) + (0.8 if hit_t else 0.0) + (0.6 if hit_g else 0.0)
    # Exact phrase bonus
    q_clean = re.sub(r"[\[\]\"',]+", " ", (raw_query or "")).strip().lower()
    if len(q_clean) >= 4 and (q_clean in title_l or q_clean in body_l):
        pts += 1.0
    norm = min(1.0, pts / max(1.0, len(kw_tokens) * 1.4))
    return norm, matched


class _StdlibTdaiBridge:
    """Zero-import stdlib HTTP bridge to local TencentDB (:8420) for one-way Threads -> TencentDB sync."""

    @staticmethod
    def _load_cfg() -> tuple[dict, str] | tuple[None, str]:
        cfg_p = Path(os.environ.get("AGY_TDAI_IDENTITY_PATH", "~/.gemini/config/tdai-identity.json")).expanduser()
        if not cfg_p.is_file():
            return None, ""
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        kf = Path(str(cfg.get("admin_key_file") or "")).expanduser()
        key = kf.read_text(encoding="utf-8").strip() if kf.is_file() else ""
        return cfg, key

    def store_fact(self, *, text: str, title: str = "", tags: str = "", workspace: str = "", session_id: str = "") -> dict:
        import urllib.request

        cfg, key = self._load_cfg()
        if not cfg or not key:
            return {}
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        header = "[AGY-FACT]" + (f" {title.strip()}" if title.strip() else "")
        content = f"{header}\ntimestamp: {ts}\nworkspace: {workspace}\ntags: {tags}\nsession_id: {session_id}\n\n{text}"
        body = {
            "team_id": cfg["team_id"],
            "agent_id": cfg["agent_id"],
            "user_id": cfg["user_id"],
            "session_id": session_id or cfg.get("default_session_id", "antigravity-shared-workspace"),
            "messages": [{"role": "user", "content": content[:8000], "timestamp": ts}],
        }
        req = urllib.request.Request(
            str(cfg["core"]).rstrip("/") + "/v3/conversation/add",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
                "x-tdai-user-key": key,
                "x-tdai-service-id": str(cfg.get("service_id") or "default"),
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            parsed = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
            return parsed.get("data", {}) if isinstance(parsed, dict) else {}

    def kb_card_upsert(self, **_kwargs) -> dict:
        return {"ok": True, "deferred": True}


def _load_tdai_client():
    """Return zero-coupling stdlib HTTP bridge for one-way Threads -> TencentDB synchronization."""
    return _StdlibTdaiBridge()


def sync_entry_to_tdai(
    title: str,
    body: str,
    tags: str = "",
    source_ref: str = "",
    session_slug: str = "",
    conv_id: str = "",
    timeout: float = 2.5,
) -> dict:
    """One-way Threads -> TencentDB atomic fact absorption (idempotent via SHA-256 hash)."""
    sha = _sha256_text(f"{source_ref}\n{title}\n{body}")
    con = init_agy_db()
    try:
        row = con.execute("SELECT tdai_msg_id, mirrored_at FROM tdai_mirror_hashes WHERE sha256=?", (sha,)).fetchone()
        if row:
            return {"ok": True, "status": "already_mirrored", "sha256": sha[:16], "tdai_msg_id": row[0]}
    finally:
        con.close()

    tc = _load_tdai_client()
    if tc is None:
        return {"ok": False, "status": "tdai_client_unavailable", "sha256": sha[:16]}

    # Split large bodies (>3400c) into bounded atomic chunks so TencentDB L0->L1 extracts cleanly
    clean_body = (body or "").strip()
    max_chunk = 3200
    chunks: list[str] = []
    if len(clean_body) <= max_chunk:
        chunks = [clean_body]
    else:
        cur_lines: list[str] = []
        cur_len = 0
        for ln in clean_body.splitlines():
            if cur_len + len(ln) + 1 > max_chunk and cur_lines:
                chunks.append("\n".join(cur_lines))
                cur_lines = [ln]
                cur_len = len(ln)
            else:
                cur_lines.append(ln)
                cur_len += len(ln) + 1
        if cur_lines:
            chunks.append("\n".join(cur_lines))

    msg_ids: list[str] = []
    try:
        for i, ch in enumerate(chunks[:4], start=1):
            suffix = f" ({i}/{len(chunks)})" if len(chunks) > 1 else ""
            fact_title = f"[Threads Sync · {session_slug or source_ref}] {title}{suffix}"[:180]
            fact_text = f"[SOURCE: {source_ref}]\n{ch}"[:3600]
            res = tc.store_fact(
                text=fact_text,
                title=fact_title,
                tags=f"threads-durable-fact,{tags}" if tags else "threads-durable-fact",
                workspace=session_slug or "antigravity",
                session_id=conv_id or f"threads-{session_slug or 'journal'}",
            )
            aids = res.get("accepted_ids") or []
            if aids:
                msg_ids.append(str(aids[0]))
        if session_slug:
            try:
                tc.kb_card_upsert(
                    card_id=f"durable-facts-{norm_slug(session_slug)}",
                    project="Antigravity",
                    category="session-durable-facts",
                    title=f"Durable Facts — {session_slug}",
                    keywords=f"{session_slug},durable-facts,threads,{tags}",
                    summary=f"User-gated durable facts for session '{session_slug}' (mirrored one-way from antigravity-journal#micro/durable-facts-{norm_slug(session_slug)}): {title}"[:400],
                    details=clean_body[:2400],
                    paths=f"data/threads-mirror/antigravity/_branches/antigravity-journal/micro/durable-facts-{norm_slug(session_slug)}.md",
                )
            except Exception:
                pass
    except Exception as e:
        return {"ok": False, "status": "tdai_error", "error": str(e)[:180], "sha256": sha[:16]}

    first_id = msg_ids[0] if msg_ids else "mirrored"
    con = init_agy_db()
    try:
        con.execute(
            "INSERT OR IGNORE INTO tdai_mirror_hashes(sha256, source_ref, tdai_msg_id, mirrored_at) VALUES(?,?,?,?)",
            (sha, source_ref, first_id, datetime.now(timezone.utc).isoformat()),
        )
        con.commit()
    finally:
        con.close()
    return {
        "ok": True,
        "status": "mirrored_to_tdai",
        "sha256": sha[:16],
        "chunks": len(chunks[:4]),
        "tdai_msg_ids": msg_ids,
    }


def absorb_micro_to_tdai(
    slug: str,
    micro_name: str,
    session_slug: str = "",
    max_entries: int = 4,
    timeout: float = 2.0,
) -> dict:
    """One-way absorption of any un-mirrored entries in a Threads microthread into TencentDB."""
    s = norm_slug(slug) or "antigravity-journal"
    mname = norm_slug(micro_name.replace("micro/", ""))
    con = init_agy_db()
    try:
        row = con.execute("SELECT body FROM threads WHERE slug=?", (s,)).fetchone()
        if not row:
            return {"ok": False, "absorbed": 0, "skipped": 0, "error": "THREAD_NOT_FOUND"}
        micros = _parse_micros(row[0] or "")
        if mname not in micros:
            return {"ok": False, "absorbed": 0, "skipped": 0, "error": "MICRO_NOT_FOUND"}
        entries = _parse_micro_entries(micros[mname][1])
        existing_hashes = {r[0] for r in con.execute("SELECT sha256 FROM tdai_mirror_hashes").fetchall()}
    finally:
        con.close()

    absorbed = 0
    skipped = 0
    msg_ids: list[str] = []
    # Prioritize newest un-mirrored entries first
    for ent in reversed(entries):
        src_ref = f"{s}#micro/{mname}#entry-{ent['entry_index']}"
        sha = _sha256_text(f"{src_ref}\n{ent['title']}\n{ent['body']}")
        if sha in existing_hashes:
            skipped += 1
            continue
        if absorbed >= max_entries:
            break
        r = sync_entry_to_tdai(
            title=ent["title"],
            body=ent["body"],
            tags=ent.get("tags") or "",
            source_ref=src_ref,
            session_slug=session_slug or mname.replace("durable-facts-", ""),
            timeout=timeout,
        )
        if r.get("ok"):
            absorbed += 1
            msg_ids.extend(r.get("tdai_msg_ids") or [])
    return {
        "ok": True,
        "micro": f"{s}#micro/{mname}",
        "total_entries": len(entries),
        "absorbed_now": absorbed,
        "already_mirrored": skipped,
        "tdai_msg_ids": msg_ids,
    }


def cmd_persist_durable_facts(
    session: str,
    facts: str,
    title: str = "",
    tags: str = "",
    slug: str = "antigravity-journal",
    conv_id: str = "",
    step_idx: int = -1,
    sync_tdai: bool | None = None,
) -> str:
    """Create or append to `micro/durable-facts-<session>` with gap watermark + one-way TencentDB mirror."""
    do_sync_tdai = SYNC_TDAI_DEFAULT if sync_tdai is None else bool(sync_tdai)
    s = norm_slug(slug) or "antigravity-journal"
    sess_slug = norm_slug(session.replace("durable-facts-", ""))
    if not sess_slug or not (facts or "").strip():
        return "THREADS_BAD_ARGS: session and facts are required"
    mname = f"durable-facts-{sess_slug}"
    clean_title = (title or f"Durable Facts Delta — {sess_slug}").strip()
    clean_tags = (tags or f"durable-facts,{sess_slug},antigravity").strip()
    if err := check_no_secret(sess_slug, clean_title, clean_tags, facts):
        return err

    con = init_agy_db()
    try:
        cur_body, err = _require_agy_writable(con, s)
        if err:
            return err

        # Read prior watermark & existing entries in this session microthread
        wm_row = con.execute(
            "SELECT last_persisted_ts, last_persisted_step, entry_count FROM durable_facts_watermarks WHERE slug=? AND session_slug=?",
            (s, sess_slug),
        ).fetchone()
        prev_ts = wm_row[0] if wm_row else ""
        prev_step = int(wm_row[1]) if wm_row else -1

        micros = _parse_micros(cur_body)
        existing_entries = _parse_micro_entries(micros[mname][1]) if mname in micros else []
        if not prev_ts and existing_entries:
            prev_ts = existing_entries[-1].get("ts") or ""

        new_sha = _sha256_text(clean_title + "\n" + facts.strip())
        dup = next((e for e in existing_entries if e["sha256"] == new_sha), None)
        if dup is not None:
            tdai_res = (
                sync_entry_to_tdai(
                    title=clean_title,
                    body=facts.strip(),
                    tags=clean_tags,
                    source_ref=f"{s}#micro/{mname}#entry-{dup['entry_index']}",
                    session_slug=sess_slug,
                    conv_id=conv_id,
                )
                if do_sync_tdai
                else {"status": "deferred_to_hook"}
            )
            return json.dumps(
                {
                    "ok": True,
                    "action": "SKIPPED_DUPLICATE",
                    "slug": s,
                    "session": sess_slug,
                    "micro_name": mname,
                    "entry_index": dup["entry_index"],
                    "total_entries": len(existing_entries),
                    "watermark": {"prev_ts": prev_ts, "prev_step": prev_step},
                    "tdai_sync": tdai_res,
                },
                indent=2,
            )

        ts = now_ts()
        entry_num = len(existing_entries) + 1
        wm_note = f"({HARNESS_TAG})\n\n_Delta since: {prev_ts or 'session-start'}" + (f" (step {prev_step} -> {step_idx})" if step_idx >= 0 else "") + "_\n\n"
        entry_body = wm_note + facts.strip()
        entry_md = f"\n\n## [{ts}] {clean_title}\ntags: {clean_tags}\n\n{entry_body}\n"

        pat = re.compile(rf"(?m)^###\s+micro/{re.escape(mname)}(?:\s+—\s+.*)?$")
        hit = pat.search(cur_body)
        if hit:
            nxt = re.search(r"(?m)^###\s+micro/", cur_body[hit.end() :])
            if nxt:
                pos = hit.end() + nxt.start()
                new_body = cur_body[:pos].rstrip() + entry_md + "\n" + cur_body[pos:]
            else:
                new_body = cur_body.rstrip() + entry_md
        else:
            new_body = (
                cur_body.rstrip()
                + f"\n\n### micro/{mname} — Durable Facts ({sess_slug})\ntags: {clean_tags}"
                + entry_md
            )

        con.execute("UPDATE threads SET body=?, updated_at=? WHERE slug=?", (new_body, now_ms(), s))
        con.execute(
            "INSERT OR IGNORE INTO entries(slug, ts, title, tags, body, origin) VALUES(?,?,?,?,?,'antigravity')",
            (s, ts, f"micro/{mname} {clean_title}", clean_tags, entry_body),
        )
        con.execute(
            """INSERT INTO durable_facts_watermarks(slug, session_slug, micro_name, last_persisted_ts, last_persisted_step, entry_count, updated_at)
               VALUES(?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(slug, session_slug) DO UPDATE SET
                 last_persisted_ts=excluded.last_persisted_ts,
                 last_persisted_step=CASE WHEN excluded.last_persisted_step >= 0 THEN excluded.last_persisted_step ELSE durable_facts_watermarks.last_persisted_step END,
                 entry_count=excluded.entry_count,
                 updated_at=excluded.updated_at""",
            (s, sess_slug, mname, ts, step_idx, entry_num, now_ms()),
        )
        con.commit()
        rebuild_mirror(con)
    finally:
        con.close()

    src_ref = f"{s}#micro/{mname}#entry-{entry_num}"
    tdai_res = (
        sync_entry_to_tdai(
            title=clean_title,
            body=entry_body,
            tags=clean_tags,
            source_ref=src_ref,
            session_slug=sess_slug,
            conv_id=conv_id,
        )
        if do_sync_tdai
        else {"status": "deferred_to_hook"}
    )
    return json.dumps(
        {
            "ok": True,
            "action": "PERSISTED" if existing_entries else "CREATED_AND_PERSISTED",
            "slug": s,
            "session": sess_slug,
            "micro_name": mname,
            "entry_index": entry_num,
            "entry_anchor": src_ref,
            "timestamp": ts,
            "watermark": {
                "prev_ts": prev_ts or None,
                "prev_step": prev_step,
                "new_ts": ts,
                "new_step": step_idx,
                "total_entries": entry_num,
            },
            "mirror_file": str(AGY_MIRROR_ROOT / "_branches" / s / "micro" / f"{mname}.md"),
            "tdai_one_way_sync": tdai_res,
        },
        indent=2,
    )


def cmd_get_durable_facts(
    session: str = "",
    keywords: str = "",
    slug: str = "antigravity-journal",
    window: int = 1,
    around_entry: int = 0,
    top_k: int = 4,
    max_chars: int = 9000,
    absorb_tdai: bool = True,
) -> str:
    """Hybrid semantic + keyword search & temporal section navigation over `micro/durable-facts-<session>` (+ one-way TencentDB sync/recall)."""
    s = norm_slug(slug) or "antigravity-journal"
    raw_sess = (session or "").strip()
    sess_norm = norm_slug(raw_sess.replace("durable-facts-", "")) if raw_sess and raw_sess.lower() not in ("all", "*") else ""
    win = max(0, min(5, int(window or 0)))
    k_limit = max(1, min(10, int(top_k or 4)))

    con = init_agy_db()
    try:
        row = con.execute("SELECT body FROM threads WHERE slug=?", (s,)).fetchone()
    finally:
        con.close()
    if not row:
        return f"THREADS_NOT_FOUND: no thread '{s}'"

    micros = _parse_micros(row[0] or "")
    df_micros = {k: v for k, v in micros.items() if k.startswith("durable-facts-")}
    if not df_micros:
        return f"DURABLE_FACTS_EMPTY: '{s}' has no micro/durable-facts-* microthreads yet."

    # Resolve target microthreads
    target_micros: list[str] = []
    if sess_norm:
        exact = f"durable-facts-{sess_norm}"
        if exact in df_micros:
            target_micros = [exact]
        else:
            target_micros = [m for m in df_micros if sess_norm in m]
        if not target_micros:
            return json.dumps(
                {
                    "ok": False,
                    "error": "DURABLE_FACTS_SESSION_NOT_FOUND",
                    "requested_session": raw_sess,
                    "available_sessions": [m.replace("durable-facts-", "") for m in sorted(df_micros)],
                },
                indent=2,
            )
    else:
        target_micros = sorted(df_micros.keys())

    # Collect entries across target microthreads
    all_entries: list[dict] = []
    entries_by_micro: dict[str, list[dict]] = {}
    for mname in target_micros:
        ents = _parse_micro_entries(df_micros[mname][1])
        entries_by_micro[mname] = ents
        for e in ents:
            all_entries.append({**e, "micro_name": mname, "session": mname.replace("durable-facts-", "")})

    # One-way Threads -> TencentDB absorption on access (deduplicated via SHA-256)
    tdai_absorb_receipts: list[dict] = []
    if absorb_tdai:
        for mname in target_micros[:3]:
            tdai_absorb_receipts.append(
                absorb_micro_to_tdai(s, mname, session_slug=mname.replace("durable-facts-", ""), max_entries=3, timeout=1.8)
            )

    # Direct chronological navigation if around_entry > 0 on a single session
    kw_tokens = _split_keywords(keywords)
    semantic_used = False
    ranked: list[tuple[float, dict, list[str]]] = []

    if around_entry > 0 and len(target_micros) == 1:
        ents = entries_by_micro[target_micros[0]]
        for e in ents:
            if abs(e["entry_index"] - around_entry) <= win:
                dist = abs(e["entry_index"] - around_entry)
                ranked.append((1.0 - 0.1 * dist, {**e, "micro_name": target_micros[0], "session": target_micros[0].replace("durable-facts-", "")}, []))
    else:
        query_text = f"{sess_norm} {keywords}".strip()
        embs = None
        if query_text and all_entries:
            texts_to_embed = [query_text] + [
                f"{e['session']} | {e['title']} | {e['tags']}\n{e['body'][:1800]}" for e in all_entries
            ]
            embs = _embed_texts(texts_to_embed, timeout=2.0)
            semantic_used = embs is not None

        for idx, e in enumerate(all_entries):
            k_score, matched = _keyword_score(e, kw_tokens, keywords)
            s_score = _cosine(embs[0], embs[idx + 1]) if embs is not None else 0.0
            if kw_tokens and semantic_used:
                score = 0.58 * max(0.0, s_score) + 0.42 * k_score
            elif semantic_used:
                score = max(0.0, s_score)
            elif kw_tokens:
                score = k_score
            else:
                # No keywords: return newest first
                score = 0.5 + (idx / max(1.0, len(all_entries))) * 0.5
            ranked.append((score, e, matched))
        ranked.sort(key=lambda x: (-x[0], -x[1]["entry_index"]))

    top_hits = ranked[:k_limit]

    # Build navigated sections + ±window temporal neighbors around the primary hit
    selected_keys: list[tuple[str, int, str, float, list[str]]] = []
    seen_key_set: set[tuple[str, int]] = set()
    for sc, e, matched in top_hits:
        key = (e["micro_name"], e["entry_index"])
        if key not in seen_key_set:
            seen_key_set.add(key)
            selected_keys.append((e["micro_name"], e["entry_index"], "MATCH", sc, matched))

    if win > 0 and top_hits:
        top_m, top_idx = top_hits[0][1]["micro_name"], top_hits[0][1]["entry_index"]
        for neigh in entries_by_micro.get(top_m, []):
            if neigh["entry_index"] != top_idx and abs(neigh["entry_index"] - top_idx) <= win:
                nkey = (top_m, neigh["entry_index"])
                if nkey not in seen_key_set:
                    seen_key_set.add(nkey)
                    rel = "PREV_CONTEXT" if neigh["entry_index"] < top_idx else "NEXT_CONTEXT"
                    selected_keys.append((top_m, neigh["entry_index"], rel, 0.0, []))

    # Co-recall matching TencentDB L1 atomic facts (one-way synchronous pair)
    tdai_recall_snippet = ""
    tc = _load_tdai_client()
    if tc is not None and (keywords or sess_norm):
        try:
            rec = tc.recall(f"{sess_norm} {keywords}".strip(), limit=4, timeout=2.0)
            l1_items = [
                f"- {it.get('content', '')[:260]}"
                for it in (rec.get("l1") or [])[:4]
                if isinstance(it, dict) and it.get("content")
            ]
            if l1_items:
                tdai_recall_snippet = "\n".join(l1_items)
        except Exception:
            pass

    # Render clean, directly navigable output
    out_lines: list[str] = [
        f"=== THREADS DURABLE FACTS NAVIGATOR (slug={s} | scope={sess_norm or 'ALL'} | semantic={'nomic-embed' if semantic_used else 'keyword-bm25'}) ===",
        f"Query keywords: {keywords or '(latest)'} | Matched microthreads: {', '.join('micro/' + m for m in target_micros)}",
        "",
        "## Temporal Map (Section Index — pass around_entry=<N> to step chronologically)",
    ]
    matched_set = {(e["micro_name"], e["entry_index"]) for _, e, _ in top_hits}
    for mname in target_micros:
        ents = entries_by_micro[mname]
        out_lines.append(f"- `micro/{mname}` ({len(ents)} entries):")
        for e in ents:
            mark = "  <<< MATCH" if (mname, e["entry_index"]) in matched_set else ""
            out_lines.append(f"  #{e['entry_index']} [{e['ts'] or 'undated'}] L{e['start_line']}-L{e['end_line']}: {e['title']}{mark}")

    out_lines.append("")
    out_lines.append("## Navigated Sections")
    used_chars = sum(len(x) + 1 for x in out_lines)
    for mname, eidx, role_tag, sc, matched in selected_keys:
        ents = entries_by_micro.get(mname, [])
        ent = next((x for x in ents if x["entry_index"] == eidx), None)
        if not ent:
            continue
        mirror_p = AGY_MIRROR_ROOT / "_branches" / s / "micro" / f"{mname}.md"
        hdr = (
            f"\n### [{role_tag}] {s}#micro/{mname}#entry-{eidx} "
            f"(score={sc:.3f} | ts={ent['ts'] or 'n/a'} | lines={ent['start_line']}-{ent['end_line']} | mirror={mirror_p})"
        )
        if matched:
            hdr += f"\nmatched_keywords: {', '.join(matched)}"
        hdr += f"\ntitle: {ent['title']}\ntags: {ent['tags']}\n\n"
        body_part = ent["body"]
        rem = max_chars - used_chars - len(hdr) - 400
        if rem <= 200:
            out_lines.append(f"\n[TRUNCATED additional sections at max_chars={max_chars}; pass around_entry={eidx} to inspect directly]")
            break
        if len(body_part) > rem:
            body_part = body_part[:rem] + f"\n...[truncated; pass around_entry={eidx} for full section]"
        out_lines.append(hdr + body_part)
        used_chars += len(hdr) + len(body_part)

    if tdai_recall_snippet:
        out_lines.append("\n## Synchronized TencentDB L1 Atomic Facts (One-Way Mirror)")
        out_lines.append(tdai_recall_snippet)

    if tdai_absorb_receipts:
        abs_total = sum(int(r.get("absorbed_now", 0)) for r in tdai_absorb_receipts)
        mir_total = sum(int(r.get("already_mirrored", 0)) for r in tdai_absorb_receipts)
        out_lines.append(
            f"\n[Threads -> TencentDB One-Way Sync: absorbed_now={abs_total}, already_mirrored={mir_total}]"
        )
    return "\n".join(out_lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Antigravity-native Threads CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("bootstrap-cutover")
    sub.add_parser("status")
    sub.add_parser("mirror")
    p_ls = sub.add_parser("list")
    p_ls.add_argument("--workspace", default="")
    p_ls.add_argument("--open-only", action="store_true")
    p_rd = sub.add_parser("read")
    p_rd.add_argument("slug")
    p_rd.add_argument("--max-chars", type=int, default=24000)
    p_rd.add_argument("--tail", action="store_true")
    p_op = sub.add_parser("open")
    p_op.add_argument("slug")
    p_op.add_argument("kind", nargs="?", default="log")
    p_op.add_argument("--purpose", default="")
    p_ap = sub.add_parser("append")
    p_ap.add_argument("slug")
    p_ap.add_argument("title")
    p_ap.add_argument("tags")
    p_ap.add_argument("body")
    p_ma = sub.add_parser("micro-append")
    p_ma.add_argument("slug")
    p_ma.add_argument("name")
    p_ma.add_argument("title")
    p_ma.add_argument("tags")
    p_ma.add_argument("body")
    p_pin = sub.add_parser("pin")
    p_pin.add_argument("slug")
    p_unpin = sub.add_parser("unpin")
    p_unpin.add_argument("slug")
    p_cl = sub.add_parser("close")
    p_cl.add_argument("slug")
    p_pdf = sub.add_parser("persist-durable-facts")
    p_pdf.add_argument("session")
    p_pdf.add_argument("facts")
    p_pdf.add_argument("--title", default="")
    p_pdf.add_argument("--tags", default="")
    p_pdf.add_argument("--slug", default="antigravity-journal")
    p_gdf = sub.add_parser("get-durable-facts")
    p_gdf.add_argument("--session", default="")
    p_gdf.add_argument("--keywords", default="")
    p_gdf.add_argument("--slug", default="antigravity-journal")
    p_gdf.add_argument("--window", type=int, default=1)
    p_gdf.add_argument("--around-entry", type=int, default=0)

    args = ap.parse_args()
    if args.cmd == "bootstrap-cutover":
        print(cmd_bootstrap_cutover())
    elif args.cmd == "status":
        print(cmd_status())
    elif args.cmd == "mirror":
        con = init_agy_db()
        try:
            print(json.dumps(rebuild_mirror(con), indent=2))
        finally:
            con.close()
    elif args.cmd == "list":
        print(cmd_list(args.workspace, not args.open_only))
    elif args.cmd == "read":
        print(cmd_read(args.slug, args.max_chars, args.tail))
    elif args.cmd == "open":
        print(cmd_open(args.slug, args.kind, args.purpose))
    elif args.cmd == "append":
        print(cmd_append(args.slug, args.title, args.tags, args.body))
    elif args.cmd == "micro-append":
        print(cmd_micro_append(args.slug, args.name, args.title, args.tags, args.body))
    elif args.cmd == "pin":
        print(cmd_pin(args.slug))
    elif args.cmd == "unpin":
        print(cmd_unpin(args.slug))
    elif args.cmd == "close":
        print(cmd_close(args.slug))
    elif args.cmd == "persist-durable-facts":
        print(cmd_persist_durable_facts(args.session, args.facts, args.title, args.tags, args.slug))
    elif args.cmd == "get-durable-facts":
        print(cmd_get_durable_facts(args.session, args.keywords, args.slug, args.window, args.around_entry))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""scs_store.py — L0 Isolated SQLite WAL State Plane for semantica-common-sense.

Standalone persistence layer (zero coupling to antigravity-swe-core or EpochSeal):
  - DB path: $AGY_SCS_DB_PATH or ~/.gemini/config/state/semantica_common_sense.sqlite
  - WAL journal mode, busy_timeout=2000ms, wal_autocheckpoint=200
  - Tables: judge_cache (bounded <= 500 rows, 300s TTL), hook_events (audit trail),
    session_counters (H5 capture tracking), stop_bounces (H7 single-bounce guard),
    reminder_cooldowns (15-min per-file W5 cue throttle), calibration_state.
"""
from __future__ import annotations

import contextlib
import sys
import contextvars
import datetime as dt
import fcntl
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterator

_INIT_LOCKS_GUARD = threading.Lock()
_PATH_INIT_LOCKS: dict[str, threading.Lock] = {}


def _thread_init_lock(path: Path) -> threading.Lock:
    key = str(path.resolve())
    with _INIT_LOCKS_GUARD:
        lk = _PATH_INIT_LOCKS.get(key)
        if lk is None:
            lk = threading.Lock()
            _PATH_INIT_LOCKS[key] = lk
        return lk

ACTIVE_SESSION_CTX: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "SCS_ACTIVE_SESSION_CTX", default=None
)


@contextlib.contextmanager
def scoped_session_context(ctx: dict[str, Any] | None) -> Iterator[None]:
    """Thread-safe per-session context scope (works concurrently under ThreadPoolExecutor AND subprocesses)."""
    token = ACTIVE_SESSION_CTX.set(dict(ctx) if isinstance(ctx, dict) else None)
    try:
        yield
    finally:
        ACTIVE_SESSION_CTX.reset(token)


def get_active_session_context() -> dict[str, Any]:
    ctx = ACTIVE_SESSION_CTX.get()
    return dict(ctx) if isinstance(ctx, dict) else {}


def get_active_session_project() -> str:
    ctx = ACTIVE_SESSION_CTX.get()
    if isinstance(ctx, dict):
        p = str(ctx.get("project") or "").strip().lower()
        if p:
            return p
    return os.environ.get("AGY_SCS_ACTIVE_PROJECT", "").strip().lower()


def get_active_session_mode() -> str:
    ctx = ACTIVE_SESSION_CTX.get()
    if isinstance(ctx, dict):
        m = str(ctx.get("mode") or "").strip().upper()
        if m:
            return m
    return os.environ.get("AGY_SCS_MODE", "FULL").strip().upper() or "FULL"


OPT_IN_TOOL_GUARDS = frozenset({"example_app_domain"})


def is_tool_guard_enabled(guard_name: str) -> bool:
    g = (guard_name or "").strip().lower()
    ctx = ACTIVE_SESSION_CTX.get()
    if isinstance(ctx, dict) and isinstance(ctx.get("tool_guards"), list):
        return g in {str(x).strip().lower() for x in ctx["tool_guards"]}
    env_g = os.environ.get("AGY_SCS_TOOL_GUARDS", "").strip()
    if env_g:
        return g in {x.strip().lower() for x in env_g.split(",") if x.strip()}
    return g not in OPT_IN_TOOL_GUARDS


def get_active_graph_providers() -> list[dict[str, Any]]:
    ctx = ACTIVE_SESSION_CTX.get()
    if isinstance(ctx, dict) and isinstance(ctx.get("graph_providers"), list):
        return list(ctx["graph_providers"])
    raw = os.environ.get("AGY_SCS_GRAPH_PROVIDERS_JSON", "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return parsed
        except Exception as _exc:
            sys.stderr.write(f"[scs_store] {type(_exc).__name__}: {_exc}\n")
    return []

DEFAULT_DB_PATH = Path.home() / ".gemini" / "config" / "state" / "semantica_common_sense.sqlite"
DEFAULT_CALIBRATION_PATH = Path(__file__).resolve().parent.parent / "config" / "scs_calibration.json"
JUDGE_CACHE_TTL_SEC = 300.0
JUDGE_CACHE_MAX_ROWS = 500
REMINDER_COOLDOWN_SEC = 900.0
SCHEMA_VERSION = 4

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS judge_cache (
  cache_key TEXT PRIMARY KEY,
  response_json TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS hook_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  session_id TEXT NOT NULL,
  project TEXT NOT NULL,
  hook_id TEXT NOT NULL,
  verdict TEXT NOT NULL,
  token TEXT NOT NULL,
  latency_ms REAL NOT NULL,
  detail_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_hook_events_session ON hook_events(session_id, hook_id);
CREATE TABLE IF NOT EXISTS session_counters (
  session_id TEXT NOT NULL,
  project TEXT NOT NULL,
  edited_files_json TEXT NOT NULL DEFAULT '[]',
  verified_runs INTEGER NOT NULL DEFAULT 0,
  decisions_recorded INTEGER NOT NULL DEFAULT 0,
  tools_since_nudge INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (session_id, project)
);
CREATE TABLE IF NOT EXISTS stop_bounces (
  session_id TEXT NOT NULL,
  project TEXT NOT NULL,
  provisional_hash TEXT NOT NULL,
  bounce_count INTEGER NOT NULL DEFAULT 0,
  updated_at REAL NOT NULL,
  PRIMARY KEY (session_id, project)
);
CREATE TABLE IF NOT EXISTS reminder_cooldowns (
  session_id TEXT NOT NULL,
  project TEXT NOT NULL,
  file_key TEXT NOT NULL,
  last_emitted_at REAL NOT NULL,
  PRIMARY KEY (session_id, project, file_key)
);
CREATE TABLE IF NOT EXISTS calibration_state (
  gate_id TEXT PRIMARY KEY,
  act_threshold REAL NOT NULL,
  flag_threshold REAL NOT NULL,
  armed INTEGER NOT NULL DEFAULT 0,
  holdout_precision REAL NOT NULL DEFAULT 0.0,
  holdout_fpr REAL NOT NULL DEFAULT 1.0,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_advisories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  message TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pending_advisories_session ON pending_advisories(session_id, id);
CREATE TABLE IF NOT EXISTS canvas_app_session_state (
  session_id TEXT NOT NULL,
  instance TEXT NOT NULL,
  last_verb TEXT NOT NULL DEFAULT '',
  target_surface TEXT NOT NULL DEFAULT 'session',
  shell_loaded INTEGER NOT NULL DEFAULT 0,
  bars_loaded INTEGER NOT NULL DEFAULT 0,
  drawings INTEGER NOT NULL DEFAULT 0,
  ticker TEXT NOT NULL DEFAULT '',
  week TEXT NOT NULL DEFAULT '',
  visible_range_days REAL,
  geometry_span_ratio REAL,
  focus_mode_active INTEGER NOT NULL DEFAULT 0,
  last_pine_path TEXT NOT NULL DEFAULT '',
  last_shot_path TEXT NOT NULL DEFAULT '',
  stage1_verified INTEGER NOT NULL DEFAULT 0,
  oracle_verified INTEGER NOT NULL DEFAULT 0,
  stage2_exported INTEGER NOT NULL DEFAULT 0,
  stage2_replayed INTEGER NOT NULL DEFAULT 0,
  table_overlay_count INTEGER NOT NULL DEFAULT 0,
  line_chart_verified INTEGER NOT NULL DEFAULT 0,
  replay_mp4_reads INTEGER NOT NULL DEFAULT 0,
  e3_e4_disabled INTEGER NOT NULL DEFAULT 1,
  updated_at REAL NOT NULL,
  PRIMARY KEY (session_id, instance)
);
CREATE TABLE IF NOT EXISTS canvas_app_open_violations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  instance TEXT NOT NULL,
  token TEXT NOT NULL,
  decision_id TEXT NOT NULL,
  detail TEXT NOT NULL,
  remedy TEXT NOT NULL,
  created_at REAL NOT NULL,
  resolved_at REAL
);
CREATE INDEX IF NOT EXISTS idx_canvas_app_open_viol_session ON canvas_app_open_violations(session_id, resolved_at, instance);
CREATE TABLE IF NOT EXISTS pending_post_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  step_idx INTEGER NOT NULL,
  transcript_path TEXT NOT NULL,
  tool_name TEXT NOT NULL,
  tool_input_json TEXT NOT NULL,
  cwd TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pending_post_session ON pending_post_events(session_id, id);
CREATE TABLE IF NOT EXISTS example_app_open_violations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  anti_pattern_id TEXT NOT NULL,
  token TEXT NOT NULL,
  file_path TEXT NOT NULL,
  detail TEXT NOT NULL,
  created_at REAL NOT NULL,
  resolved_at REAL
);
CREATE INDEX IF NOT EXISTS idx_example_app_open_viol_session ON example_app_open_violations(session_id, resolved_at, file_path);
"""

DEFAULT_CALIBRATION: dict[str, dict[str, Any]] = {
    "H3B_EDIT_DRIFT": {
        "actThreshold": 0.82,
        "flagThreshold": 0.58,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H5_DECISION_WORTH": {
        "actThreshold": 0.72,
        "flagThreshold": 0.55,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H7_PROV_SLOP": {
        "actThreshold": 0.78,
        "flagThreshold": 0.55,
        "armed": True,
        "holdout_precision": 1.0,
        "holdout_fpr": 0.0,
    },
    "H7_PROSE_CONFLICT": {
        "actThreshold": 0.72,
        "flagThreshold": 0.52,
        "armed": True,
        "holdout_precision": 1.0,
        "holdout_fpr": 0.0,
    },
    "H8B_CANVAS_APP_BYPASS": {
        "actThreshold": 0.82,
        "flagThreshold": 0.58,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H8B_CANVAS_APP_ISOLATION": {
        "actThreshold": 0.82,
        "flagThreshold": 0.58,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H9B_CANVAS_APP_ZOOM_SIZING": {
        "actThreshold": 0.80,
        "flagThreshold": 0.56,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H10B_CANVAS_APP_STOP_PROOF": {
        "actThreshold": 0.78,
        "flagThreshold": 0.55,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H11B_example_app_PHYSICS": {
        "actThreshold": 0.82,
        "flagThreshold": 0.58,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H11B_example_app_ARCH": {
        "actThreshold": 0.82,
        "flagThreshold": 0.58,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H11B_example_app_METRIC": {
        "actThreshold": 0.82,
        "flagThreshold": 0.58,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
    "H12B_EXAMPLE_APP_STOP": {
        "actThreshold": 0.80,
        "flagThreshold": 0.56,
        "armed": False,
        "holdout_precision": 0.0,
        "holdout_fpr": 1.0,
    },
}


class ScsStoreError(RuntimeError):
    """Named loud failure for SQLite WAL errors."""

    def __init__(self, token: str, detail: str):
        super().__init__(f"{token}: {detail}")
        self.token = token
        self.detail = detail


def get_db_path() -> Path:
    ctx = ACTIVE_SESSION_CTX.get()
    if isinstance(ctx, dict) and str(ctx.get("db_path") or "").strip():
        return Path(str(ctx["db_path"]).strip())
    override = os.environ.get("AGY_SCS_DB_PATH", "").strip()
    return Path(override) if override else DEFAULT_DB_PATH


def get_calibration_path() -> Path:
    ctx = ACTIVE_SESSION_CTX.get()
    if isinstance(ctx, dict) and str(ctx.get("calibration_path") or "").strip():
        return Path(str(ctx["calibration_path"]).strip())
    override = os.environ.get("AGY_SCS_CALIBRATION_PATH", "").strip()
    return Path(override) if override else DEFAULT_CALIBRATION_PATH


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    conn: sqlite3.Connection | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=5.0, isolation_level=None)
        conn.execute("PRAGMA busy_timeout=5000")
        need_init = False
        try:
            ver = int(conn.execute("PRAGMA user_version").fetchone()[0] or 0)
            need_init = ver < SCHEMA_VERSION
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc).lower():
                need_init = True
            else:
                raise
        if need_init:
            lock_path = Path(f"{path}.init.lock")
            with _thread_init_lock(path):
                with lock_path.open("a+", encoding="utf-8") as lfh:
                    fcntl.flock(lfh.fileno(), fcntl.LOCK_EX)
                    try:
                        ver = int(conn.execute("PRAGMA user_version").fetchone()[0] or 0)
                        if ver < SCHEMA_VERSION:
                            conn.execute("PRAGMA journal_mode=WAL")
                            conn.execute("PRAGMA synchronous=NORMAL")
                            conn.execute("PRAGMA wal_autocheckpoint=200")
                            conn.execute("BEGIN IMMEDIATE")
                            try:
                                for stmt in SCHEMA_SQL.split(";"):
                                    s = stmt.strip()
                                    if s:
                                        conn.execute(s)
                                existing_pb_cols = {
                                    str(r[1])
                                    for r in conn.execute("PRAGMA table_info(canvas_app_session_state)").fetchall()
                                }
                                for col_name, col_def in (
                                    ("table_overlay_count", "INTEGER NOT NULL DEFAULT 0"),
                                    ("line_chart_verified", "INTEGER NOT NULL DEFAULT 0"),
                                    ("replay_mp4_reads", "INTEGER NOT NULL DEFAULT 0"),
                                    ("e3_e4_disabled", "INTEGER NOT NULL DEFAULT 1"),
                                ):
                                    if col_name not in existing_pb_cols:
                                        conn.execute(f"ALTER TABLE canvas_app_session_state ADD COLUMN {col_name} {col_def}")
                                conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                                conn.execute("COMMIT")
                            except Exception:
                                conn.execute("ROLLBACK")
                                raise
                    finally:
                        fcntl.flock(lfh.fileno(), fcntl.LOCK_UN)
        return conn
    except sqlite3.OperationalError as exc:
        if conn is not None:
            try:
                conn.close()
            except Exception as _exc:
                sys.stderr.write(f"[scs_store] {type(_exc).__name__}: {_exc}\n")
        tok = "SCS_DB_LOCKED" if "locked" in str(exc).lower() else "SCS_DB_ERROR"
        raise ScsStoreError(tok, f"{path}: {exc}") from exc
    except Exception as exc:
        if conn is not None:
            try:
                conn.close()
            except Exception as _exc:
                sys.stderr.write(f"[scs_store] {type(_exc).__name__}: {_exc}\n")
        raise ScsStoreError("SCS_DB_ERROR", f"{path}: {exc}") from exc


@contextlib.contextmanager
def _immediate_tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Acquire SQLite write lock up-front via BEGIN IMMEDIATE (prevents WAL SQLITE_BUSY_SNAPSHOT)."""
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except sqlite3.OperationalError as exc:
        try:
            conn.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[scs_store] {type(_exc).__name__}: {_exc}\n")
        tok = "SCS_DB_LOCKED" if "locked" in str(exc).lower() else "SCS_DB_ERROR"
        raise ScsStoreError(tok, str(exc)) from exc
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[scs_store] {type(_exc).__name__}: {_exc}\n")
        raise


def iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def log_hook_event(
    *,
    session_id: str,
    project: str,
    hook_id: str,
    verdict: str,
    token: str,
    latency_ms: float,
    detail: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> int:
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            cur = conn.execute(
                """
                INSERT INTO hook_events (ts, session_id, project, hook_id, verdict, token, latency_ms, detail_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    iso_now(),
                    str(session_id or "unknown"),
                    str(project or ""),
                    str(hook_id),
                    str(verdict),
                    str(token or ""),
                    round(float(latency_ms), 3),
                    json.dumps(detail or {}, ensure_ascii=False, separators=(",", ":")),
                ),
            )
            return int(cur.lastrowid or 0)
    finally:
        conn.close()


def get_cached_judge(
    cache_key: str,
    *,
    ttl_sec: float = JUDGE_CACHE_TTL_SEC,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT response_json, created_at FROM judge_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
        if not row:
            return None
        payload_str, created_at = row[0], float(row[1])
        if (time.time() - created_at) > ttl_sec:
            with _immediate_tx(conn):
                conn.execute("DELETE FROM judge_cache WHERE cache_key = ?", (cache_key,))
            return None
        return json.loads(payload_str)
    finally:
        conn.close()


def set_cached_judge(
    cache_key: str,
    response_obj: dict[str, Any],
    *,
    db_path: Path | None = None,
) -> None:
    now = time.time()
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute(
                """
                INSERT INTO judge_cache (cache_key, response_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET response_json=excluded.response_json, created_at=excluded.created_at
                """,
                (cache_key, json.dumps(response_obj, ensure_ascii=False, separators=(",", ":")), now),
            )
            # Enforce strict <= 500 row cap (evict oldest first)
            cnt = conn.execute("SELECT COUNT(*) FROM judge_cache").fetchone()[0]
            if cnt > JUDGE_CACHE_MAX_ROWS:
                overflow = int(cnt) - JUDGE_CACHE_MAX_ROWS
                conn.execute(
                    """
                    DELETE FROM judge_cache WHERE cache_key IN (
                      SELECT cache_key FROM judge_cache ORDER BY created_at ASC LIMIT ?
                    )
                    """,
                    (overflow,),
                )
    finally:
        conn.close()


def should_emit_reminder(
    session_id: str,
    project: str,
    file_key: str,
    *,
    cooldown_sec: float = REMINDER_COOLDOWN_SEC,
    db_path: Path | None = None,
) -> bool:
    now = time.time()
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            row = conn.execute(
                "SELECT last_emitted_at FROM reminder_cooldowns WHERE session_id=? AND project=? AND file_key=?",
                (session_id, project, file_key),
            ).fetchone()
            if row and (now - float(row[0])) < cooldown_sec:
                return False
            conn.execute(
                """
                INSERT INTO reminder_cooldowns (session_id, project, file_key, last_emitted_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id, project, file_key) DO UPDATE SET last_emitted_at=excluded.last_emitted_at
                """,
                (session_id, project, file_key, now),
            )
            return True
    finally:
        conn.close()


def update_session_counter(
    session_id: str,
    project: str,
    *,
    edited_file: str | None = None,
    verified_run_delta: int = 0,
    decision_recorded_delta: int = 0,
    reset_tools_since_nudge: bool = False,
    tools_delta: int = 1,
    db_path: Path | None = None,
) -> dict[str, Any]:
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            row = conn.execute(
                """
                SELECT edited_files_json, verified_runs, decisions_recorded, tools_since_nudge
                FROM session_counters WHERE session_id=? AND project=?
                """,
                (session_id, project),
            ).fetchone()
            if row:
                files = list(json.loads(row[0] or "[]"))
                verified = int(row[1])
                recorded = int(row[2])
                tools_since = int(row[3])
            else:
                files, verified, recorded, tools_since = [], 0, 0, 0

            if edited_file and edited_file not in files:
                files.append(edited_file)
            verified = max(0, verified + int(verified_run_delta))
            recorded = max(0, recorded + int(decision_recorded_delta))
            tools_since = 0 if reset_tools_since_nudge else max(0, tools_since + int(tools_delta))

            conn.execute(
                """
                INSERT INTO session_counters
                  (session_id, project, edited_files_json, verified_runs, decisions_recorded, tools_since_nudge)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id, project) DO UPDATE SET
                  edited_files_json=excluded.edited_files_json,
                  verified_runs=excluded.verified_runs,
                  decisions_recorded=excluded.decisions_recorded,
                  tools_since_nudge=excluded.tools_since_nudge
                """,
                (session_id, project, json.dumps(files), verified, recorded, tools_since),
            )
            return {
                "edited_files": files,
                "verified_runs": verified,
                "decisions_recorded": recorded,
                "tools_since_nudge": tools_since,
            }
    finally:
        conn.close()


def get_session_counters(
    session_id: str,
    project: str,
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    conn = connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT edited_files_json, verified_runs, decisions_recorded, tools_since_nudge
            FROM session_counters WHERE session_id=? AND project=?
            """,
            (session_id, project),
        ).fetchone()
        if not row:
            return {"edited_files": [], "verified_runs": 0, "decisions_recorded": 0, "tools_since_nudge": 0}
        return {
            "edited_files": list(json.loads(row[0] or "[]")),
            "verified_runs": int(row[1]),
            "decisions_recorded": int(row[2]),
            "tools_since_nudge": int(row[3]),
        }
    finally:
        conn.close()


def get_and_bump_stop_bounce(
    session_id: str,
    project: str,
    provisional_hash: str,
    *,
    db_path: Path | None = None,
) -> int:
    """Return prior bounce count for identical provisional_hash and increment atomically."""
    now = time.time()
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            row = conn.execute(
                "SELECT provisional_hash, bounce_count FROM stop_bounces WHERE session_id=? AND project=?",
                (session_id, project),
            ).fetchone()
            prior = int(row[1]) if (row and row[0] == provisional_hash) else 0
            nxt = prior + 1
            conn.execute(
                """
                INSERT INTO stop_bounces (session_id, project, provisional_hash, bounce_count, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(session_id, project) DO UPDATE SET
                  provisional_hash=excluded.provisional_hash,
                  bounce_count=excluded.bounce_count,
                  updated_at=excluded.updated_at
                """,
                (session_id, project, provisional_hash, nxt, now),
            )
            return prior
    finally:
        conn.close()


def clear_stop_bounce(session_id: str, project: str, *, db_path: Path | None = None) -> None:
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute("DELETE FROM stop_bounces WHERE session_id=? AND project=?", (session_id, project))
    finally:
        conn.close()


def enqueue_advisory(session_id: str, message: str, *, db_path: Path | None = None) -> None:
    msg = str(message or "").strip()
    if not msg:
        return
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute(
                "INSERT INTO pending_advisories (session_id, message, created_at) VALUES (?, ?, ?)",
                (str(session_id or "unknown"), msg[:4000], time.time()),
            )
            # Keep bounded <= 16 pending advisories per session
            conn.execute(
                """
                DELETE FROM pending_advisories
                WHERE session_id = ? AND id NOT IN (
                  SELECT id FROM pending_advisories WHERE session_id = ? ORDER BY id DESC LIMIT 16
                )
                """,
                (str(session_id or "unknown"), str(session_id or "unknown")),
            )
    finally:
        conn.close()


def drain_advisories(session_id: str, *, max_age_sec: float = 1800.0, db_path: Path | None = None) -> list[str]:
    sid = str(session_id or "unknown")
    cutoff = time.time() - max_age_sec
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            rows = conn.execute(
                "SELECT id, message FROM pending_advisories WHERE session_id = ? AND created_at >= ? ORDER BY id ASC",
                (sid, cutoff),
            ).fetchall()
            conn.execute("DELETE FROM pending_advisories WHERE session_id = ? OR created_at < ?", (sid, cutoff))
            return [str(r[1]) for r in rows]
    finally:
        conn.close()


def load_calibration(cal_path: Path | None = None) -> dict[str, dict[str, Any]]:
    merged = {k: dict(v) for k, v in DEFAULT_CALIBRATION.items()}
    path = cal_path or get_calibration_path()
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            gates = raw.get("gates", raw) if isinstance(raw, dict) else {}
            if isinstance(gates, dict):
                for gid, cfg in gates.items():
                    if isinstance(cfg, dict):
                        base = merged.get(gid, {})
                        base.update(cfg)
                        merged[gid] = base
        except Exception as _exc:
            sys.stderr.write(f"[scs_store] {type(_exc).__name__}: {_exc}\n")
    return merged


def get_gate_calibration(gate_id: str, cal: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    cfg = cal if cal is not None else load_calibration()
    if gate_id in cfg:
        return dict(cfg[gate_id])
    return {"actThreshold": 0.80, "flagThreshold": 0.55, "armed": False, "holdout_precision": 0.0, "holdout_fpr": 1.0}


# ── CanvasApp Firewall Session FSM & Open Violation Ledger Helpers (Schema v3) ──

_canvas_app_STATE_COLS = (
    "last_verb", "target_surface", "shell_loaded", "bars_loaded", "drawings",
    "ticker", "week", "visible_range_days", "geometry_span_ratio",
    "focus_mode_active", "last_pine_path", "last_shot_path",
    "stage1_verified", "oracle_verified", "stage2_exported", "stage2_replayed",
    "table_overlay_count", "line_chart_verified", "replay_mp4_reads", "e3_e4_disabled",
)


def get_canvas_app_state(
    session_id: str,
    instance: str = "canvas_app1",
    *,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        cols = ", ".join(_canvas_app_STATE_COLS)
        row = conn.execute(
            f"SELECT {cols}, updated_at FROM canvas_app_session_state WHERE session_id=? AND instance=?",
            (str(session_id or "unknown"), str(instance or "canvas_app1").lower()),
        ).fetchone()
        if not row:
            return None
        out = {k: row[i] for i, k in enumerate(_canvas_app_STATE_COLS)}
        out["session_id"] = str(session_id or "unknown")
        out["instance"] = str(instance or "canvas_app1").lower()
        out["updated_at"] = float(row[-1])
        return out
    finally:
        conn.close()


def list_canvas_app_states(session_id: str, *, db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = connect(db_path)
    try:
        cols = ", ".join(_canvas_app_STATE_COLS)
        rows = conn.execute(
            f"SELECT instance, {cols}, updated_at FROM canvas_app_session_state WHERE session_id=? ORDER BY instance ASC",
            (str(session_id or "unknown"),),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            rec = {k: r[i + 1] for i, k in enumerate(_canvas_app_STATE_COLS)}
            rec["session_id"] = str(session_id or "unknown")
            rec["instance"] = str(r[0])
            rec["updated_at"] = float(r[-1])
            out.append(rec)
        return out
    finally:
        conn.close()


def upsert_canvas_app_state(
    session_id: str,
    instance: str,
    updates: dict[str, Any],
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    sid = str(session_id or "unknown")
    inst = str(instance or "canvas_app1").lower()
    now = time.time()
    cur = get_canvas_app_state(sid, inst, db_path=db_path) or {
        "last_verb": "",
        "target_surface": "session",
        "shell_loaded": 0,
        "bars_loaded": 0,
        "drawings": 0,
        "ticker": "",
        "week": "",
        "visible_range_days": None,
        "geometry_span_ratio": None,
        "focus_mode_active": 0,
        "last_pine_path": "",
        "last_shot_path": "",
        "stage1_verified": 0,
        "oracle_verified": 0,
        "stage2_exported": 0,
        "stage2_replayed": 0,
        "table_overlay_count": 0,
        "line_chart_verified": 0,
        "replay_mp4_reads": 0,
        "e3_e4_disabled": 1,
    }
    for k, v in (updates or {}).items():
        if k in _canvas_app_STATE_COLS:
            cur[k] = v
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            placeholders = ", ".join(["?"] * (len(_canvas_app_STATE_COLS) + 3))
            col_list = ", ".join(["session_id", "instance", *_canvas_app_STATE_COLS, "updated_at"])
            set_clause = ", ".join([f"{c}=excluded.{c}" for c in _canvas_app_STATE_COLS] + ["updated_at=excluded.updated_at"])
            vals = [sid, inst, *[cur[c] for c in _canvas_app_STATE_COLS], now]
            conn.execute(
                f"INSERT INTO canvas_app_session_state ({col_list}) VALUES ({placeholders}) "
                f"ON CONFLICT(session_id, instance) DO UPDATE SET {set_clause}",
                vals,
            )
        cur["session_id"] = sid
        cur["instance"] = inst
        cur["updated_at"] = now
        return cur
    finally:
        conn.close()


def record_canvas_app_violation(
    session_id: str,
    instance: str,
    token: str,
    decision_id: str,
    detail: str,
    remedy: str,
    *,
    db_path: Path | None = None,
) -> int:
    sid = str(session_id or "unknown")
    inst = str(instance or "canvas_app1").lower()
    now = time.time()
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            # Deduplicate identical unresolved (session_id, instance, token) rows by updating detail/timestamp
            existing = conn.execute(
                "SELECT id FROM canvas_app_open_violations WHERE session_id=? AND instance=? AND token=? AND resolved_at IS NULL",
                (sid, inst, token),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE canvas_app_open_violations SET decision_id=?, detail=?, remedy=?, created_at=? WHERE id=?",
                    (decision_id, detail[:1200], remedy[:600], now, int(existing[0])),
                )
                return int(existing[0])
            cur = conn.execute(
                """
                INSERT INTO canvas_app_open_violations
                  (session_id, instance, token, decision_id, detail, remedy, created_at, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (sid, inst, token, decision_id, detail[:1200], remedy[:600], now),
            )
            return int(cur.lastrowid or 0)
    finally:
        conn.close()


def resolve_canvas_app_violations(
    session_id: str,
    instance: str,
    tokens: tuple[str, ...] | list[str],
    *,
    db_path: Path | None = None,
) -> int:
    if not tokens:
        return 0
    sid = str(session_id or "unknown")
    inst = str(instance or "canvas_app1").lower()
    now = time.time()
    qs = ", ".join(["?"] * len(tokens))
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            cur = conn.execute(
                f"UPDATE canvas_app_open_violations SET resolved_at=? "
                f"WHERE session_id=? AND instance=? AND resolved_at IS NULL AND token IN ({qs})",
                [now, sid, inst, *tokens],
            )
            return int(cur.rowcount or 0)
    finally:
        conn.close()


def list_open_canvas_app_violations(
    session_id: str,
    *,
    instance: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    sid = str(session_id or "unknown")
    conn = connect(db_path)
    try:
        if instance:
            rows = conn.execute(
                "SELECT id, instance, token, decision_id, detail, remedy, created_at "
                "FROM canvas_app_open_violations WHERE session_id=? AND instance=? AND resolved_at IS NULL ORDER BY id ASC",
                (sid, instance.lower()),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, instance, token, decision_id, detail, remedy, created_at "
                "FROM canvas_app_open_violations WHERE session_id=? AND resolved_at IS NULL ORDER BY id ASC",
                (sid,),
            ).fetchall()
        return [
            {
                "id": int(r[0]),
                "instance": str(r[1]),
                "token": str(r[2]),
                "decision_id": str(r[3]),
                "detail": str(r[4]),
                "remedy": str(r[5]),
                "created_at": float(r[6]),
            }
            for r in rows
        ]
    finally:
        conn.close()


def count_recent_canvas_app_violations(
    session_id: str,
    instance: str,
    *,
    window_sec: float = 600.0,
    db_path: Path | None = None,
) -> int:
    cutoff = time.time() - window_sec
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM canvas_app_open_violations WHERE session_id=? AND instance=? AND created_at>=?",
            (str(session_id or "unknown"), str(instance or "canvas_app1").lower(), cutoff),
        ).fetchone()
        return int(row[0] if row else 0)
    finally:
        conn.close()


def enqueue_pending_post_event(
    session_id: str,
    *,
    kind: str,
    step_idx: int,
    transcript_path: str,
    tool_name: str,
    tool_input: dict[str, Any],
    cwd: str = "",
    db_path: Path | None = None,
) -> int:
    sid = str(session_id or "unknown")
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            cur = conn.execute(
                """
                INSERT INTO pending_post_events
                  (session_id, kind, step_idx, transcript_path, tool_name, tool_input_json, cwd, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    str(kind),
                    int(step_idx),
                    str(transcript_path or ""),
                    str(tool_name or ""),
                    json.dumps(tool_input or {}, ensure_ascii=False),
                    str(cwd or ""),
                    time.time(),
                ),
            )
            conn.execute(
                """
                DELETE FROM pending_post_events
                WHERE session_id=? AND id NOT IN (
                  SELECT id FROM pending_post_events WHERE session_id=? ORDER BY id DESC LIMIT 64
                )
                """,
                (sid, sid),
            )
            return int(cur.lastrowid or 0)
    finally:
        conn.close()


def list_pending_post_events(session_id: str, *, db_path: Path | None = None) -> list[dict[str, Any]]:
    sid = str(session_id or "unknown")
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, kind, step_idx, transcript_path, tool_name, tool_input_json, cwd, created_at
            FROM pending_post_events WHERE session_id=? ORDER BY id ASC
            """,
            (sid,),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                ti = json.loads(r[5])
                if not isinstance(ti, dict):
                    ti = {}
            except Exception:
                ti = {}
            out.append({
                "id": int(r[0]),
                "session_id": sid,
                "kind": str(r[1]),
                "step_idx": int(r[2]),
                "transcript_path": str(r[3]),
                "tool_name": str(r[4]),
                "tool_input": ti,
                "cwd": str(r[6]),
                "created_at": float(r[7]),
            })
        return out
    finally:
        conn.close()


def delete_pending_post_event(event_id: int, *, db_path: Path | None = None) -> None:
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute("DELETE FROM pending_post_events WHERE id=?", (int(event_id),))
    finally:
        conn.close()


# ── example-project Domain Firewall Open Violation Ledger Helpers (Schema v4) ─────────

def record_example_app_violation(
    session_id: str,
    anti_pattern_id: str,
    token: str,
    file_path: str,
    detail: str,
    *,
    db_path: Path | None = None,
) -> int:
    sid = str(session_id or "unknown")
    now = time.time()
    fpath = str(file_path or "")
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            existing = conn.execute(
                "SELECT id FROM example_app_open_violations WHERE session_id=? AND token=? AND file_path=? AND resolved_at IS NULL",
                (sid, token, fpath),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE example_app_open_violations SET anti_pattern_id=?, detail=?, created_at=? WHERE id=?",
                    (anti_pattern_id, detail[:1200], now, int(existing[0])),
                )
                return int(existing[0])
            cur = conn.execute(
                """
                INSERT INTO example_app_open_violations
                  (session_id, anti_pattern_id, token, file_path, detail, created_at, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (sid, anti_pattern_id, token, fpath, detail[:1200], now),
            )
            return int(cur.lastrowid or 0)
    finally:
        conn.close()


def resolve_example_app_violations(
    session_id: str,
    *,
    file_path: str | None = None,
    tokens: list[str] | tuple[str, ...] | None = None,
    db_path: Path | None = None,
) -> int:
    sid = str(session_id or "unknown")
    now = time.time()
    conn = connect(db_path)
    try:
        with _immediate_tx(conn):
            if file_path and tokens:
                qs = ", ".join(["?"] * len(tokens))
                cur = conn.execute(
                    f"UPDATE example_app_open_violations SET resolved_at=? WHERE session_id=? AND file_path=? AND resolved_at IS NULL AND token IN ({qs})",
                    [now, sid, str(file_path), *tokens],
                )
            elif file_path:
                cur = conn.execute(
                    "UPDATE example_app_open_violations SET resolved_at=? WHERE session_id=? AND file_path=? AND resolved_at IS NULL",
                    (now, sid, str(file_path)),
                )
            elif tokens:
                qs = ", ".join(["?"] * len(tokens))
                cur = conn.execute(
                    f"UPDATE example_app_open_violations SET resolved_at=? WHERE session_id=? AND resolved_at IS NULL AND token IN ({qs})",
                    [now, sid, *tokens],
                )
            else:
                cur = conn.execute(
                    "UPDATE example_app_open_violations SET resolved_at=? WHERE session_id=? AND resolved_at IS NULL",
                    (now, sid),
                )
            return int(cur.rowcount or 0)
    finally:
        conn.close()


def list_open_example_app_violations(
    session_id: str,
    *,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    sid = str(session_id or "unknown")
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, anti_pattern_id, token, file_path, detail, created_at
            FROM example_app_open_violations WHERE session_id=? AND resolved_at IS NULL ORDER BY id ASC
            """,
            (sid,),
        ).fetchall()
        return [
            {
                "id": int(r[0]),
                "anti_pattern_id": str(r[1]),
                "token": str(r[2]),
                "file_path": str(r[3]),
                "detail": str(r[4]),
                "created_at": float(r[5]),
            }
            for r in rows
        ]
    finally:
        conn.close()


def session_turn_is_pure_foreign_project(
    session_id: str,
    active_project: str,
    *,
    db_path: Path | None = None,
) -> bool:
    """Return True iff >=1 non-CanvasApp/non-example-project hook_event ran since the last Stop and EVERY one belonged to a foreign project (!= active_project)."""
    sid = str(session_id or "unknown")
    act = (active_project or "").strip().lower()
    if not act:
        return False
    conn = connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT COALESCE(MAX(id), 0) FROM hook_events
            WHERE session_id=? AND hook_id IN (
                'H10_CANVAS_APP_STOP', 'H10B_CANVAS_APP_STOP_PROOF', 'H12B_EXAMPLE_APP_STOP', 'H7_STOP_AUDIT'
            )
            """,
            (sid,),
        ).fetchone()
        last_stop_id = int(row[0] or 0) if row else 0
        recent = conn.execute(
            """
            SELECT project, hook_id FROM hook_events
            WHERE session_id=? AND id > ? AND hook_id NOT IN ('PRE_INVOCATION_DRAIN', 'H1_SESSION_BOOT')
            ORDER BY id ASC
            """,
            (sid, last_stop_id),
        ).fetchall()
        if not recent:
            return False
        for proj_val, hid in recent:
            p_norm = str(proj_val or "").strip().lower()
            h_str = str(hid or "")
            if h_str.startswith(("H8", "H9", "H10", "H11", "H12")):
                return False
            if not p_norm or p_norm == act:
                return False
        return True
    finally:
        conn.close()

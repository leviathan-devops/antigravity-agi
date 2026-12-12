#!/usr/bin/env python3
"""tencentdb_state_store.py — Dedicated Brain-1 TencentDB Runtime SQLite WAL & JSON State Store.

Strictly standalone (zero imports from antigravity-swe-core or epochseal-continuity):
  - SQLite WAL: `~/.gemini/config/state/tencentdb_runtime.sqlite`
      Owns the Brain-1 TencentDB runtime tables:
        1. session_domain_anchor
        2. domain_repo_sessions
        3. tdai_clean_prompt_cache
        4. tdai_output_retry_wal
        5. tdai_scenario_mirror_state
  - Idempotent one-time read-only migration: on first open, if legacy `verify_gate.sqlite`
    exists and `session_domain_anchor` is empty, copies active domain anchor & repo-session
    rows via `?mode=ro` so active sessions keep sticky domain routing with zero state loss.
  - Hook state JSON: `~/.gemini/config/state/tencentdb-hook-state.json` (fcntl.flock atomic).
  - Error log: `~/.gemini/config/state/tencentdb_hook_errors.log` (auto-rotated at 256 KB).
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

HOOK_STDOUT_HARD_CAP_BYTES = 14_336
ERROR_LOG_MAX_BYTES = 262_144
TAIL_READ_MAX_BYTES = 262_144
COMPACTION_STEP_TYPES = frozenset({
    "CHECKPOINT",
    "CORTEX_STEP_TYPE_CHECKPOINT",
    "CONVERSATION_COMPACTED",
    "COMPACTION",
})
_SUBAGENT_PROMPT_MARKERS = (
    "<system-reminder>\nyou are now operating in",
    "you are now operating in checkpoint-writer",
    "you are an independent,",
    "you are an independent, zero-context",
    "you are a zero-context",
    "zero-context",
    "extraction required: the following files exceed their token",
    "phase c1",
    "phase c2",
)
_MIGRATED_DBS: set[str] = set()


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def resolve_state_dir() -> Path:
    raw = os.environ.get("TDAI_STATE_DIR") or os.environ.get("AGY_STATE_DIR")
    return Path(raw if raw else str(Path.home() / ".gemini/config/state")).expanduser()


def resolve_runtime_db_path(db_path: Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path).expanduser()
    raw = os.environ.get("AGY_TENCENTDB_RUNTIME_DB") or os.environ.get("TDAI_RUNTIME_DB")
    return Path(raw).expanduser() if raw else (resolve_state_dir() / "tencentdb_runtime.sqlite")


def resolve_hook_state_path() -> Path:
    raw = os.environ.get("AGY_TENCENTDB_HOOK_STATE_FILE", "").strip()
    if raw:
        return Path(raw).expanduser()
    return resolve_state_dir() / "tencentdb-hook-state.json"


def _resolve_watermark_path() -> Path:
    return resolve_state_dir() / "tdai-transcript-watermarks.json"


def log_hook_error(hook: str, location: str, exc: BaseException | str) -> None:
    try:
        st_dir = resolve_state_dir()
        st_dir.mkdir(parents=True, exist_ok=True)
        log_path = st_dir / "tencentdb_hook_errors.log"
        if log_path.is_file():
            try:
                if log_path.stat().st_size >= ERROR_LOG_MAX_BYTES:
                    os.replace(log_path, log_path.with_suffix(".log.1"))
            except OSError as _rot_exc:
                sys.stderr.write(f"[tencentdb_state_store] log rotate: {_rot_exc}\n")
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        detail = f"{type(exc).__name__}: {exc}" if isinstance(exc, BaseException) else str(exc)
        line = f"{ts} [{hook}] {location} :: {detail.replace(chr(10), ' ')[:500]}\n"
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] log_hook_error: {type(_exc).__name__}: {_exc}\n")


def _ensure_tables(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS session_domain_anchor (
            conv_id TEXT PRIMARY KEY,
            domain_slug TEXT NOT NULL,
            agent_id TEXT NOT NULL DEFAULT '',
            scores_json TEXT NOT NULL DEFAULT '{}',
            challenger_slug TEXT NOT NULL DEFAULT '',
            consecutive_challenger_turns INTEGER NOT NULL DEFAULT 0,
            turn_count INTEGER NOT NULL DEFAULT 0,
            last_turn_id TEXT NOT NULL DEFAULT '',
            turn_signals_json TEXT NOT NULL DEFAULT '{}',
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS domain_repo_sessions (
            repo_slug TEXT NOT NULL,
            conv_id TEXT NOT NULL,
            first_seen REAL NOT NULL,
            PRIMARY KEY (repo_slug, conv_id)
        );
        CREATE TABLE IF NOT EXISTS tdai_clean_prompt_cache (
            conv_id TEXT PRIMARY KEY,
            raw_user_text TEXT NOT NULL,
            sha16 TEXT NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tdai_output_retry_wal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            error TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tdai_scenario_mirror_state (
            conv_id TEXT NOT NULL,
            scene_path TEXT NOT NULL,
            content_sha16 TEXT NOT NULL,
            updated_at REAL NOT NULL,
            PRIMARY KEY (conv_id, scene_path)
        );
        """
    )
    con.commit()


def migrate_legacy_tdai_tables_from_verify_gate(
    con: sqlite3.Connection,
    legacy_db_path: Path | None = None,
) -> int:
    """Idempotent one-time RO copy of legacy domain anchor tables out of verify_gate.sqlite."""
    try:
        cur_cnt = int(con.execute("SELECT COUNT(*) FROM session_domain_anchor").fetchone()[0])
        if cur_cnt > 0:
            return 0
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] migrate_legacy_tdai_tables_from_verify_gate: {type(_exc).__name__}: {_exc}\n")
        return 0

    src = legacy_db_path
    if src is None:
        env_vg = os.environ.get("AGY_VERIFY_GATE_DB", "").strip()
        src = Path(env_vg).expanduser() if env_vg else (resolve_state_dir() / "verify_gate.sqlite")
    if not src.is_file():
        return 0

    copied = 0
    ro: sqlite3.Connection | None = None
    try:
        ro = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=3.0)
        tables = {r[0] for r in ro.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "session_domain_anchor" in tables:
            cols = {r[1] for r in ro.execute("PRAGMA table_info(session_domain_anchor)").fetchall()}
            has_turn = "last_turn_id" in cols and "turn_signals_json" in cols
            if has_turn:
                rows = ro.execute(
                    "SELECT conv_id, domain_slug, agent_id, scores_json, challenger_slug, "
                    "consecutive_challenger_turns, turn_count, last_turn_id, turn_signals_json, updated_at "
                    "FROM session_domain_anchor"
                ).fetchall()
            else:
                raw_rows = ro.execute(
                    "SELECT conv_id, domain_slug, agent_id, scores_json, challenger_slug, "
                    "consecutive_challenger_turns, turn_count, updated_at FROM session_domain_anchor"
                ).fetchall()
                rows = [(*r[:7], "", "{}", r[7]) for r in raw_rows]
            for r in rows:
                con.execute(
                    "INSERT OR IGNORE INTO session_domain_anchor("
                    "conv_id, domain_slug, agent_id, scores_json, challenger_slug, "
                    "consecutive_challenger_turns, turn_count, last_turn_id, turn_signals_json, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    r,
                )
                copied += 1
        if "domain_repo_sessions" in tables:
            for r in ro.execute("SELECT repo_slug, conv_id, first_seen FROM domain_repo_sessions").fetchall():
                con.execute(
                    "INSERT OR IGNORE INTO domain_repo_sessions(repo_slug, conv_id, first_seen) VALUES (?, ?, ?)",
                    r,
                )
        if "tdai_clean_prompt_cache" in tables:
            for r in ro.execute("SELECT conv_id, raw_user_text, sha16, updated_at FROM tdai_clean_prompt_cache").fetchall():
                con.execute(
                    "INSERT OR IGNORE INTO tdai_clean_prompt_cache(conv_id, raw_user_text, sha16, updated_at) VALUES (?, ?, ?, ?)",
                    r,
                )
        con.commit()
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] migrate_legacy_tdai_tables_from_verify_gate: {type(_exc).__name__}: {_exc}\n")
    finally:
        if ro is not None:
            try:
                ro.close()
            except Exception as _exc:
                sys.stderr.write(f"[tencentdb_state_store] migrate_legacy_tdai_tables_from_verify_gate: {type(_exc).__name__}: {_exc}\n")
    return copied


def open_db(db_path: Path | None = None, *, autocommit: bool = False) -> sqlite3.Connection:
    target = resolve_runtime_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(target), timeout=8.0, isolation_level=None if autocommit else "")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=8000")
    _ensure_tables(con)
    key = str(target.resolve())
    if db_path is None and key not in _MIGRATED_DBS:
        _MIGRATED_DBS.add(key)
        migrate_legacy_tdai_tables_from_verify_gate(con)
    return con


def run_write_tx(fn: Callable[[sqlite3.Connection], Any], db_path: Path | None = None) -> Any:
    """Execute a SQLite write callback inside BEGIN IMMEDIATE on an autocommit connection with busy retry."""
    import random

    last_exc: Exception | None = None
    for attempt in range(6):
        con = open_db(db_path, autocommit=True)
        try:
            con.execute("BEGIN IMMEDIATE")
            res = fn(con)
            con.execute("COMMIT")
            return res
        except sqlite3.OperationalError as exc:
            try:
                con.execute("ROLLBACK")
            except Exception as _exc:
                sys.stderr.write(f"[tencentdb_state_store] run_write_tx: {type(_exc).__name__}: {_exc}\n")
            low = str(exc).lower()
            if ("locked" in low or "busy" in low) and attempt < 5:
                last_exc = exc
                time.sleep(0.015 * (2 ** attempt) + random.uniform(0.0, 0.025))
                continue
            raise
        except Exception:
            try:
                con.execute("ROLLBACK")
            except Exception as _exc:
                sys.stderr.write(f"[tencentdb_state_store] run_write_tx: {type(_exc).__name__}: {_exc}\n")
            raise
        finally:
            con.close()
    if last_exc:
        raise last_exc
    raise RuntimeError("tencentdb run_write_tx exhausted retries")


@contextlib.contextmanager
def _state_lock():
    st_file = resolve_hook_state_path()
    st_file.parent.mkdir(parents=True, exist_ok=True)
    lock_path = st_file.with_suffix(".lock")
    fh = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()


def _load_state() -> dict[str, Any]:
    st_file = resolve_hook_state_path()
    if not st_file.is_file():
        return {"conversations": {}}
    try:
        data = json.loads(st_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("conversations", {})
            return data
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] _load_state: {type(_exc).__name__}: {_exc}\n")
    return {"conversations": {}}


def _save_state_atomic(data: dict[str, Any]) -> None:
    st_file = resolve_hook_state_path()
    st_file.parent.mkdir(parents=True, exist_ok=True)
    convs = data.get("conversations", {})
    if len(convs) > 64:
        ordered = sorted(convs.items(), key=lambda kv: float(kv[1].get("updated_at", 0.0)), reverse=True)
        data["conversations"] = dict(ordered[:48])
    fd, tmp_name = tempfile.mkstemp(prefix=".tdai-state-", suffix=".tmp", dir=str(st_file.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        os.replace(tmp_name, st_file)
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] _save_state_atomic: {type(_exc).__name__}: {_exc}\n")
        try:
            os.unlink(tmp_name)
        except OSError as _unlink_exc:
            sys.stderr.write(f"[tencentdb_state_store] _save_state_atomic unlink: {_unlink_exc}\n")


def update_conv_state(conv_id: str, mutator: Callable[[dict[str, Any], bool], Any]) -> Any:
    if not conv_id:
        return None
    with _state_lock():
        state = _load_state()
        convs = state.setdefault("conversations", {})
        existed = conv_id in convs
        entry = convs.get(conv_id) or {
            "is_primary": True,
            "offloads": [],
            "last_checkpoint_ts": None,
            "last_fact_ts": None,
            "last_thread_sync_ts": None,
            "last_scenario_mirror_ts": 0.0,
            "last_scenario_hash": "",
            "updated_at": time.time(),
        }
        res = mutator(entry, existed)
        entry["updated_at"] = time.time()
        convs[conv_id] = entry
        _save_state_atomic(state)
        return res


def resolve_transcript_path(payload: dict[str, Any]) -> str:
    tp = str(payload.get("transcriptPath") or payload.get("transcript_path") or "").strip()
    if tp and Path(tp).is_file():
        return tp
    conv_id = str(payload.get("conversationId") or "").strip()
    if conv_id:
        for sub in ("antigravity", "antigravity-cli", "antigravity-ide"):
            cand = Path.home() / ".gemini" / sub / "brain" / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
            if cand.is_file():
                return str(cand)
    return tp


def _first_obj_is_subagent(obj: dict[str, Any]) -> bool:
    if obj.get("isSubagent") is True or obj.get("parentConversationId") or obj.get("parent_conversation_id"):
        return True
    src = str(obj.get("source") or "")
    typ = str(obj.get("type") or "")
    if src != "USER_EXPLICIT" and typ != "USER_INPUT":
        return True
    # Detect ACP / native subagent children even when line 1 has type == USER_INPUT
    content_head = str(obj.get("content") or obj.get("text") or "").lstrip()[:400].lower()
    if any(marker in content_head for marker in _SUBAGENT_PROMPT_MARKERS):
        return True
    return False


def is_subagent_transcript(transcript_path: str | Path | None) -> bool:
    if not transcript_path:
        return False
    p = Path(transcript_path)
    if not p.is_file():
        return False
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            first = fh.readline().strip()
        if not first or first[0] != "{":
            return False
        obj = json.loads(first)
        return _first_obj_is_subagent(obj) if isinstance(obj, dict) else False
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] is_subagent_transcript: {type(_exc).__name__}: {_exc}\n")
        return False


def read_tail_lines(
    path: str | Path,
    *,
    max_bytes: int = TAIL_READ_MAX_BYTES,
    max_lines: int = 120,
) -> list[str]:
    """O(1)-memory reverse-seek tail reader for huge (55MB+) transcript JSONL files."""
    p = Path(path)
    if not p.is_file():
        return []
    try:
        size = p.stat().st_size
        start = max(0, size - max_bytes)
        with p.open("rb") as fh:
            if start > 0:
                fh.seek(start)
            raw = fh.read()
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        if start > 0 and lines:
            # First fragment after arbitrary byte seek may be a partial JSONL line
            lines = lines[1:]
        return lines[-max_lines:]
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] read_tail_lines: {type(_exc).__name__}: {_exc}\n")
        return []


def _load_watermarks() -> dict[str, Any]:
    wp = _resolve_watermark_path()
    if not wp.is_file():
        return {}
    try:
        data = json.loads(wp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] _load_watermarks: {type(_exc).__name__}: {_exc}\n")
        return {}


def _save_watermarks(data: dict[str, Any]) -> None:
    wp = _resolve_watermark_path()
    wp.parent.mkdir(parents=True, exist_ok=True)
    if len(data) > 32:
        ordered = sorted(data.items(), key=lambda kv: float((kv[1] or {}).get("updated_at", 0.0)), reverse=True)
        data = dict(ordered[:24])
    fd, tmp_name = tempfile.mkstemp(prefix=".tdai-wm-", suffix=".tmp", dir=str(wp.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, separators=(",", ":"))
        os.replace(tmp_name, wp)
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_state_store] _save_watermarks: {type(_exc).__name__}: {_exc}\n")
        try:
            os.unlink(tmp_name)
        except OSError as _unlink_exc:
            sys.stderr.write(f"[tencentdb_state_store] _save_watermarks unlink: {_unlink_exc}\n")


def analyze_transcript_light(transcript_path: str | Path | None) -> dict[str, Any]:
    """Incremental byte-offset transcript analyzer (<2ms on 55MB+ transcripts)."""
    empty = {
        "is_subagent": False,
        "total_steps": 0,
        "compactions": 0,
        "user_turns_since_compaction": 0,
        "tool_calls_since_compaction": 0,
        "active_window_est_tokens": 0,
        "effective_compact_pct": 0.0,
    }
    if not transcript_path:
        return empty
    p = Path(transcript_path)
    if not p.is_file():
        return empty
    try:
        st = p.stat()
    except OSError as _exc:
        sys.stderr.write(f"[tencentdb_state_store] analyze_transcript_light stat: {_exc}\n")
        return empty

    key = str(p.resolve())
    wms = _load_watermarks()
    prev = wms.get(key) if isinstance(wms.get(key), dict) else None
    if (
        prev
        and int(prev.get("ino", -1)) == st.st_ino
        and int(prev.get("offset", 0)) <= st.st_size
    ):
        offset = int(prev["offset"])
        total_steps = int(prev.get("total_steps", 0))
        compactions = int(prev.get("compactions", 0))
        user_turns = int(prev.get("user_turns", 0))
        tool_calls = int(prev.get("tool_calls", 0))
        chars_since = int(prev.get("chars_since", 0))
        is_sub = bool(prev.get("is_sub", False))
    else:
        offset = 0
        total_steps = 0
        compactions = 0
        user_turns = 0
        tool_calls = 0
        chars_since = 0
        is_sub = False

    if offset < st.st_size:
        try:
            with p.open("rb") as fh:
                if offset > 0:
                    fh.seek(offset)
                while True:
                    raw_line = fh.readline()
                    if not raw_line:
                        break
                    if not raw_line.endswith(b"\n"):
                        # Partial unflushed line at EOF — stop before advancing offset past it
                        break
                    offset = fh.tell()
                    s = raw_line.decode("utf-8", errors="replace").strip()
                    if not s or s[0] != "{":
                        continue
                    total_steps += 1
                    try:
                        obj = json.loads(s)
                    except Exception as _exc:
                        sys.stderr.write(f"[tencentdb_state_store] analyze_transcript_light: {type(_exc).__name__}: {_exc}\n")
                        continue
                    if total_steps == 1 and isinstance(obj, dict):
                        is_sub = _first_obj_is_subagent(obj)
                    t = str(obj.get("type") or "").upper()
                    c = str(obj.get("content") or "")
                    if t in COMPACTION_STEP_TYPES or "<CONTEXT_SUMMARY>" in c[:160]:
                        compactions += 1
                        user_turns = 0
                        tool_calls = 0
                        chars_since = 0
                    else:
                        chars_since += len(s)
                        if t == "USER_INPUT":
                            user_turns += 1
                        tcs = obj.get("tool_calls")
                        if isinstance(tcs, list):
                            tool_calls += len(tcs)
            wms[key] = {
                "ino": st.st_ino,
                "offset": offset,
                "total_steps": total_steps,
                "compactions": compactions,
                "user_turns": user_turns,
                "tool_calls": tool_calls,
                "chars_since": chars_since,
                "is_sub": is_sub,
                "updated_at": time.time(),
            }
            _save_watermarks(wms)
        except Exception as _exc:
            sys.stderr.write(f"[tencentdb_state_store] analyze_transcript_light scan: {type(_exc).__name__}: {_exc}\n")
            return empty

    est_tokens = 38_000 + (chars_since // 4)
    ceiling = 512_000
    return {
        "is_subagent": is_sub,
        "total_steps": total_steps,
        "compactions": compactions,
        "user_turns_since_compaction": user_turns,
        "tool_calls_since_compaction": tool_calls,
        "active_window_est_tokens": est_tokens,
        "effective_compact_pct": round(min(100.0, (est_tokens / ceiling) * 100.0), 2),
    }


def extract_step_output(transcript_path: str, step_idx: int | None) -> str:
    """Extract tool output for `step_idx` using O(1) tail seek and `step_index` (or legacy `step`)."""
    if not transcript_path:
        return ""
    lines = read_tail_lines(transcript_path, max_bytes=TAIL_READ_MAX_BYTES, max_lines=60)
    for raw in reversed(lines):
        s = raw.strip()
        if not s or s[0] != "{":
            continue
        try:
            obj = json.loads(s)
        except Exception as _exc:
            sys.stderr.write(f"[tencentdb_state_store] extract_step_output: {type(_exc).__name__}: {_exc}\n")
            continue
        row_step = obj.get("step_index") if obj.get("step_index") is not None else obj.get("step")
        if step_idx is not None and row_step is not None:
            try:
                if int(row_step) != int(step_idx):
                    continue
            except (TypeError, ValueError):
                continue
        for key in ("tool_output", "output", "result", "content"):
            val = obj.get(key)
            if isinstance(val, str) and len(val) >= 80:
                return val
            if isinstance(val, dict):
                txt = json.dumps(val, ensure_ascii=False)
                if len(txt) >= 80:
                    return txt
    return ""


def extract_assistant_tail(transcript_path: str, max_chars: int = 4000) -> str:
    if not transcript_path:
        return ""
    lines = read_tail_lines(transcript_path, max_bytes=TAIL_READ_MAX_BYTES, max_lines=40)
    for raw in reversed(lines):
        s = raw.strip()
        if not s or s[0] != "{":
            continue
        try:
            obj = json.loads(s)
        except Exception as _exc:
            sys.stderr.write(f"[tencentdb_state_store] extract_assistant_tail: {type(_exc).__name__}: {_exc}\n")
            continue
        if str(obj.get("type") or "").upper() == "PLANNER_RESPONSE":
            for key in ("response", "content", "text"):
                val = obj.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()[:max_chars]
    return ""


def step_returned_mcp_error(transcript_path: str, step_idx: int | None) -> bool:
    out = extract_step_output(transcript_path, step_idx)
    if not out:
        return False
    head = out.lstrip()[:240]
    return head.startswith(("TDAI_ERROR:", "THREADS_ERROR:", "ERROR:")) or '"ok": false' in head.lower()


def emit_bounded_hook_json(out: dict[str, Any]) -> str:
    raw = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) <= HOOK_STDOUT_HARD_CAP_BYTES:
        return raw
    steps = out.get("injectSteps")
    if isinstance(steps, list):
        trimmed = dict(out)
        new_steps = []
        for st in steps:
            if isinstance(st, dict) and isinstance(st.get("systemMessage"), dict):
                sm = str(st["systemMessage"].get("systemMessage") or "")
                new_steps.append({"systemMessage": {"systemMessage": sm[:6000]}})
            else:
                new_steps.append(st)
        trimmed["injectSteps"] = new_steps
        return json.dumps(trimmed, ensure_ascii=False, separators=(",", ":"))
    return "{}"

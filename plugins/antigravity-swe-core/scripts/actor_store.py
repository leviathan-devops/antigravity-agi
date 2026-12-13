#!/usr/bin/env python3
"""actor_store.py — L1 SQLite-WAL Persistence, Dial Loader, Calibration Loader & Shared Memory Cursor.

Manages all durable hook state in `verify_gate.sqlite` using atomic `BEGIN IMMEDIATE`
transactions and strict retention caps:
  - paragon_actor      (per-conversation BehaviorWatchdogFSM ActorRecord; load_or_fresh resets corrupt JSON to IDLE)
  - paragon_triads     (bounded newest 2,000 EvidenceTriad rows)
  - warhead_injected   (deduplicates dynamic PreInvocation Warhead Cards per (conv_id, compaction_epoch, card_id))
  - judge_cache        (5-min SHA-256 cache for :8090 /v1/systemone, bounded newest 500 rows)
  - memory_cursor      (shared cursor between PreInvocation dumb floor 48/10 and PostInvocation Smart Memory Nudge)
  - memory_nudges      (telemetry measuring nudges_sent vs writes_within_2_turns for dumb-floor retirement)
"""
from __future__ import annotations
import sys

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from paragon_fsm import ActorRecord, EvidenceTriad

def _resolve_state_dir() -> Path:
    raw = os.environ.get("PARAGON_STATE_DIR") or os.environ.get("AGY_STATE_DIR")
    return Path(raw if raw else str(Path.home() / ".gemini/config/state")).expanduser()


def _resolve_db_path(db_path: Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path).expanduser()
    raw = os.environ.get("PARAGON_VERIFY_GATE_DB") or os.environ.get("AGY_VERIFY_GATE_DB")
    return Path(raw).expanduser() if raw else (_resolve_state_dir() / "verify_gate.sqlite")


def _resolve_dial_path(dial_path: Path | None = None) -> Path:
    if dial_path is not None:
        return Path(dial_path).expanduser()
    raw = os.environ.get("PARAGON_DIAL_FILE") or os.environ.get("AGY_PARAGON_DIAL_FILE")
    return Path(raw).expanduser() if raw else (_resolve_state_dir() / "paragon_dial.json")


def _resolve_calibration_path(cal_path: Path | None = None) -> Path:
    if cal_path is not None:
        return Path(cal_path).expanduser()
    raw = os.environ.get("PARAGON_CALIBRATION_FILE") or os.environ.get("AGY_LASME_CALIBRATION_FILE")
    if raw:
        return Path(raw).expanduser()
    candidate = _resolve_state_dir() / "lasme_calibration.json"
    if candidate.exists():
        return candidate
    for bundled in (
        Path(__file__).resolve().parent.parent / "calibration" / "corpus" / "lasme_calibration.json",
        Path(__file__).resolve().parent / "calibration_corpus" / "lasme_calibration.json",
    ):
        if bundled.exists():
            return bundled
    return candidate


STATE_DIR = _resolve_state_dir()
VERIFY_DB = _resolve_db_path()
DIAL_FILE = _resolve_dial_path()
CALIBRATION_FILE = _resolve_calibration_path()


def log_hook_error(hook: str, location: str, exc: BaseException | str) -> None:
    """Record unexpected hook exceptions to state/epoch_hook_errors.log so crashes are never invisible false-greens."""
    try:
        st_dir = _resolve_state_dir()
        st_dir.mkdir(parents=True, exist_ok=True)
        log_path = st_dir / "epoch_hook_errors.log"
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        detail = f"{type(exc).__name__}: {exc}" if isinstance(exc, BaseException) else str(exc)
        line = f"{ts} [{hook}] {location} :: {detail.replace(chr(10), ' ')[:500]}\n"
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception as _exc:
        sys.stderr.write(f"[actor_store] log_hook_error: {type(_exc).__name__}: {_exc}\n")


def log_gate_event(
    conv_id: str,
    event: str,
    hook: str = "",
    detail: Any = "",
    db_path: Path | None = None,
) -> None:
    """Persist structured gate telemetry (e.g. PLUGIN_OWNER_LOCK_REFUSED, PARAGON_JUDGE_DEGRADED) to gate_events."""
    try:
        con = open_db(db_path)
        try:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS gate_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    conv_id TEXT NOT NULL,
                    event TEXT NOT NULL,
                    detail TEXT NOT NULL
                )
                """
            )
            if isinstance(detail, (dict, list)):
                detail_s = json.dumps(detail, ensure_ascii=False)[:1000]
            else:
                detail_s = str(detail or "")[:1000]
            prefix = f"[{hook}] " if hook else ""
            con.execute(
                "INSERT INTO gate_events(ts, conv_id, event, detail) VALUES (?, ?, ?, ?)",
                (time.time(), str(conv_id or ""), str(event or ""), f"{prefix}{detail_s}".strip()),
            )
            con.commit()
        finally:
            con.close()
    except Exception as _exc:
        sys.stderr.write(f"[actor_store] log_gate_event: {type(_exc).__name__}: {_exc}\n")

VALID_DIAL_MODES = {"OFF", "OBSERVE", "STEER", "FULL", "ANTIVIRUS_HYBRID"}
DEFAULT_DIAL: dict[str, Any] = {
    "schema": "ParagonDial.v2",
    "mode": "ANTIVIRUS_HYBRID",
    "postInvocationForceCap": 1,
    "stopBounceCap": 2,
    "allowDynamicWarheads": True,
    "enableSmartMemoryNudge": True,
    "enableThreeTurnAutoHarvest": True,
    "enableHotContextGC": True,
    "enableDumbCadenceFloor": True,
    "dumbFloorTools": 48,
    "dumbFloorTurns": 10,
    "requireArmedCalibrationForBlock": True,
    "skipSemanticStopOnReadOnlyTurns": True,
    "hotL1Cap": 24,
    "l1ToL2DownshiftEpochs": 4,
    "snapFlushCeilingPct": 82.0,
}


def open_db(db_path: Path | None = None) -> sqlite3.Connection:
    target = _resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(target), timeout=8.0)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=8000")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS paragon_actor (
            conv_id TEXT PRIMARY KEY,
            record_json TEXT NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS paragon_triads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            hook TEXT NOT NULL,
            member_id TEXT NOT NULL,
            family_id TEXT NOT NULL,
            judge_status TEXT NOT NULL,
            judge_p REAL NOT NULL,
            judge_policy TEXT NOT NULL,
            to_state TEXT NOT NULL,
            tier INTEGER NOT NULL,
            triad_json TEXT NOT NULL,
            ts REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS warhead_injected (
            conv_id TEXT NOT NULL,
            compaction_epoch INTEGER NOT NULL,
            card_id TEXT NOT NULL,
            ts REAL NOT NULL,
            PRIMARY KEY (conv_id, compaction_epoch, card_id)
        );
        CREATE TABLE IF NOT EXISTS judge_cache (
            cache_key TEXT PRIMARY KEY,
            response_json TEXT NOT NULL,
            ts REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memory_cursor (
            conv_id TEXT PRIMARY KEY,
            compaction_epoch INTEGER NOT NULL DEFAULT 0,
            last_sync_step INTEGER NOT NULL DEFAULT 0,
            last_sync_turns INTEGER NOT NULL DEFAULT 0,
            last_sync_tools INTEGER NOT NULL DEFAULT 0,
            last_sync_ts REAL NOT NULL DEFAULT 0,
            last_nudge_step INTEGER NOT NULL DEFAULT 0,
            last_nudge_turns INTEGER NOT NULL DEFAULT 0,
            last_nudge_tools INTEGER NOT NULL DEFAULT 0,
            last_nudge_ts REAL NOT NULL DEFAULT 0,
            nudges_in_epoch INTEGER NOT NULL DEFAULT 0,
            dumb_floor_fires INTEGER NOT NULL DEFAULT 0,
            updated_at REAL NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS memory_nudges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            step_idx INTEGER NOT NULL,
            member_id TEXT NOT NULL,
            verb_suggested TEXT NOT NULL,
            judge_p REAL NOT NULL,
            judge_status TEXT NOT NULL,
            nudge_emitted INTEGER NOT NULL DEFAULT 0,
            accepted_ts REAL NOT NULL DEFAULT 0,
            actual_verb TEXT NOT NULL DEFAULT '',
            ts REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS model_dispatch_tickets (
            ticket_id          TEXT PRIMARY KEY,
            conv_id            TEXT NOT NULL,
            issued_at_step     INTEGER NOT NULL,
            issued_at_ts       REAL NOT NULL,
            issued_epoch       INTEGER NOT NULL DEFAULT 0,
            verbatim_directive TEXT NOT NULL,
            task_signature     TEXT NOT NULL,
            target_model       TEXT NOT NULL,
            target_effort      TEXT NOT NULL DEFAULT 'high',
            requested_count    INTEGER NOT NULL DEFAULT 1,
            remaining_count    INTEGER NOT NULL DEFAULT 1,
            state              TEXT NOT NULL DEFAULT 'PENDING',
            claimed_children   TEXT NOT NULL DEFAULT '[]',
            closed_reason      TEXT DEFAULT NULL,
            hmac_sig           TEXT NOT NULL,
            updated_at         REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_mdt_conv_state ON model_dispatch_tickets(conv_id, state);
        CREATE TABLE IF NOT EXISTS ticket_ingest_cursor (
            conv_id            TEXT PRIMARY KEY,
            last_ingested_step INTEGER NOT NULL DEFAULT -1,
            updated_at         REAL NOT NULL
        );
        """
    )
    con.commit()
    return con


def load_dial(dial_path: Path | None = None) -> dict[str, Any]:
    """Load paragon_dial.json with instant PARAGON_DIAL env override (<1 ms kill switch)."""
    out = dict(DEFAULT_DIAL)
    p = _resolve_dial_path(dial_path)
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                out.update(raw)
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] load_dial: {type(_exc).__name__}: {_exc}\n")
    env_mode = str(os.environ.get("PARAGON_DIAL") or "").strip().upper()
    if env_mode in VALID_DIAL_MODES:
        out["mode"] = env_mode
    mode = str(out.get("mode") or "OBSERVE").upper()
    out["mode"] = mode if mode in VALID_DIAL_MODES else "OBSERVE"
    return out


def save_dial(dial: dict[str, Any], dial_path: Path | None = None) -> Path:
    p = _resolve_dial_path(dial_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    merged = dict(DEFAULT_DIAL)
    merged.update(dial)
    merged["updatedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return p


def load_calibration(cal_path: Path | None = None) -> dict[str, Any]:
    """Load train/holdout calibrated thresholds. Falls back to bundled calibration/corpus/lasme_calibration.json
    so fresh sandboxes/installs boot armed with 13/13 calibrated gates."""
    p = _resolve_calibration_path(cal_path)
    if not p.exists():
        return {"schema": "LasmeCalibration.v1", "status": "CALIBRATION_UNARMED", "gates": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("gates"), dict):
            return data
    except Exception as _exc:
        sys.stderr.write(f"[actor_store] load_calibration: {type(_exc).__name__}: {_exc}\n")
    return {"schema": "LasmeCalibration.v1", "status": "CALIBRATION_UNARMED", "gates": {}}


def get_gate_calibration(gate_id: str, cal: dict[str, Any] | None = None) -> dict[str, Any]:
    c = cal if cal is not None else load_calibration()
    g = (c.get("gates") or {}).get(gate_id)
    if isinstance(g, dict):
        return {
            "actThreshold": float(g.get("actThreshold", 0.69)),
            "flagThreshold": float(g.get("flagThreshold", 0.45)),
            "armed": bool(g.get("armed", False)),
        }
    return {"actThreshold": 0.69, "flagThreshold": 0.45, "armed": False}


def load_or_fresh_actor(conv_id: str, db_path: Path | None = None) -> tuple[ActorRecord, bool]:
    """Hydrate ActorRecord from SQLite-WAL; corrupt JSON resets safely to IDLE (never LEGIT)."""
    con = open_db(db_path)
    try:
        row = con.execute("SELECT record_json FROM paragon_actor WHERE conv_id = ?", (conv_id,)).fetchone()
        if not row:
            return ActorRecord(conv_id=conv_id), False
        try:
            data = json.loads(row[0])
            return ActorRecord.from_json_dict(conv_id, data), False
        except Exception:
            return ActorRecord(conv_id=conv_id, state="IDLE"), True
    finally:
        con.close()


def save_actor(record: ActorRecord, db_path: Path | None = None) -> None:
    con = open_db(db_path)
    now = time.time()
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            """
            INSERT INTO paragon_actor(conv_id, record_json, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(conv_id) DO UPDATE SET record_json=excluded.record_json, updated_at=excluded.updated_at
            """,
            (record.conv_id, json.dumps(record.to_json_dict(), ensure_ascii=False), now),
        )
        con.execute("DELETE FROM paragon_actor WHERE updated_at < ?", (now - 30 * 86400,))
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] save_actor: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()


def record_triad(conv_id: str, hook: str, triad: EvidenceTriad, db_path: Path | None = None) -> None:
    triad.validate()
    con = open_db(db_path)
    now = time.time()
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        p, s = triad.pattern, triad.state
        con.execute(
            """
            INSERT INTO paragon_triads(
                conv_id, hook, member_id, family_id, judge_status, judge_p,
                judge_policy, to_state, tier, triad_json, ts
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conv_id,
                hook,
                str(p["memberId"]),
                str(p["familyId"]),
                str(p.get("judgeStatus") or "SKIPPED"),
                float(p.get("judgeP", -1.0)),
                str(p.get("judgePolicy") or "unclassified"),
                str(s["toState"]),
                int(s.get("tier", 0)),
                json.dumps(triad.to_dict(), ensure_ascii=False),
                now,
            ),
        )
        con.execute(
            "DELETE FROM paragon_triads WHERE id NOT IN (SELECT id FROM paragon_triads ORDER BY id DESC LIMIT 2000)"
        )
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] record_triad: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()


def was_warhead_injected(conv_id: str, compaction_epoch: int, card_id: str, db_path: Path | None = None) -> bool:
    con = open_db(db_path)
    try:
        row = con.execute(
            "SELECT 1 FROM warhead_injected WHERE conv_id = ? AND compaction_epoch = ? AND card_id = ?",
            (conv_id, compaction_epoch, card_id),
        ).fetchone()
        return row is not None
    finally:
        con.close()


def mark_warhead_injected(conv_id: str, compaction_epoch: int, card_id: str, db_path: Path | None = None) -> None:
    con = open_db(db_path)
    now = time.time()
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "INSERT OR REPLACE INTO warhead_injected(conv_id, compaction_epoch, card_id, ts) VALUES (?, ?, ?, ?)",
            (conv_id, compaction_epoch, card_id, now),
        )
        con.execute("DELETE FROM warhead_injected WHERE ts < ?", (now - 30 * 86400,))
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] mark_warhead_injected: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()


def get_cached_judge(cache_key: str, ttl_sec: float = 300.0, db_path: Path | None = None) -> dict[str, Any] | None:
    con = open_db(db_path)
    try:
        row = con.execute("SELECT response_json, ts FROM judge_cache WHERE cache_key = ?", (cache_key,)).fetchone()
        if not row:
            return None
        if time.time() - float(row[1]) > ttl_sec:
            return None
        return json.loads(row[0])
    except Exception as _exc:
        sys.stderr.write(f"[actor_store] get_cached_judge: {type(_exc).__name__}: {_exc}\n")
        return None
    finally:
        con.close()


def set_cached_judge(cache_key: str, response: dict[str, Any], db_path: Path | None = None) -> None:
    con = open_db(db_path)
    now = time.time()
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "INSERT OR REPLACE INTO judge_cache(cache_key, response_json, ts) VALUES (?, ?, ?)",
            (cache_key, json.dumps(response, ensure_ascii=False), now),
        )
        con.execute(
            "DELETE FROM judge_cache WHERE cache_key NOT IN (SELECT cache_key FROM judge_cache ORDER BY ts DESC LIMIT 500)"
        )
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] set_cached_judge: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()


def get_memory_cursor(conv_id: str, db_path: Path | None = None) -> dict[str, Any]:
    con = open_db(db_path)
    try:
        row = con.execute(
            """
            SELECT compaction_epoch, last_sync_step, last_sync_turns, last_sync_tools, last_sync_ts,
                   last_nudge_step, last_nudge_turns, last_nudge_tools, last_nudge_ts,
                   nudges_in_epoch, dumb_floor_fires
            FROM memory_cursor WHERE conv_id = ?
            """,
            (conv_id,),
        ).fetchone()
        if not row:
            return {
                "compaction_epoch": 0,
                "last_sync_step": 0,
                "last_sync_turns": 0,
                "last_sync_tools": 0,
                "last_sync_ts": 0.0,
                "last_nudge_step": 0,
                "last_nudge_turns": 0,
                "last_nudge_tools": 0,
                "last_nudge_ts": 0.0,
                "nudges_in_epoch": 0,
                "dumb_floor_fires": 0,
            }
        return {
            "compaction_epoch": int(row[0]),
            "last_sync_step": int(row[1]),
            "last_sync_turns": int(row[2]),
            "last_sync_tools": int(row[3]),
            "last_sync_ts": float(row[4]),
            "last_nudge_step": int(row[5]),
            "last_nudge_turns": int(row[6]),
            "last_nudge_tools": int(row[7]),
            "last_nudge_ts": float(row[8]),
            "nudges_in_epoch": int(row[9]),
            "dumb_floor_fires": int(row[10]),
        }
    finally:
        con.close()


def save_memory_cursor(conv_id: str, cur: dict[str, Any], db_path: Path | None = None) -> None:
    con = open_db(db_path)
    now = time.time()
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            """
            INSERT INTO memory_cursor(
                conv_id, compaction_epoch, last_sync_step, last_sync_turns, last_sync_tools, last_sync_ts,
                last_nudge_step, last_nudge_turns, last_nudge_tools, last_nudge_ts,
                nudges_in_epoch, dumb_floor_fires, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(conv_id) DO UPDATE SET
                compaction_epoch=excluded.compaction_epoch,
                last_sync_step=excluded.last_sync_step,
                last_sync_turns=excluded.last_sync_turns,
                last_sync_tools=excluded.last_sync_tools,
                last_sync_ts=excluded.last_sync_ts,
                last_nudge_step=excluded.last_nudge_step,
                last_nudge_turns=excluded.last_nudge_turns,
                last_nudge_tools=excluded.last_nudge_tools,
                last_nudge_ts=excluded.last_nudge_ts,
                nudges_in_epoch=excluded.nudges_in_epoch,
                dumb_floor_fires=excluded.dumb_floor_fires,
                updated_at=excluded.updated_at
            """,
            (
                conv_id,
                int(cur.get("compaction_epoch", 0)),
                int(cur.get("last_sync_step", 0)),
                int(cur.get("last_sync_turns", 0)),
                int(cur.get("last_sync_tools", 0)),
                float(cur.get("last_sync_ts", 0.0)),
                int(cur.get("last_nudge_step", 0)),
                int(cur.get("last_nudge_turns", 0)),
                int(cur.get("last_nudge_tools", 0)),
                float(cur.get("last_nudge_ts", 0.0)),
                int(cur.get("nudges_in_epoch", 0)),
                int(cur.get("dumb_floor_fires", 0)),
                now,
            ),
        )
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] save_memory_cursor: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()


def record_memory_nudge(
    conv_id: str,
    step_idx: int,
    member_id: str,
    verb_suggested: str,
    judge_p: float,
    judge_status: str,
    nudge_emitted: bool,
    db_path: Path | None = None,
) -> None:
    con = open_db(db_path)
    now = time.time()
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            """
            INSERT INTO memory_nudges(
                conv_id, step_idx, member_id, verb_suggested, judge_p, judge_status, nudge_emitted, ts
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (conv_id, step_idx, member_id, verb_suggested, float(judge_p), judge_status, 1 if nudge_emitted else 0, now),
        )
        con.execute(
            "DELETE FROM memory_nudges WHERE id NOT IN (SELECT id FROM memory_nudges ORDER BY id DESC LIMIT 1000)"
        )
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] record_memory_nudge: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()


def stamp_nudge_accepted(conv_id: str, actual_verb: str, db_path: Path | None = None) -> None:
    """When agent calls tdai_* within 600s of a soft nudge, stamp telemetry acceptance."""
    con = open_db(db_path)
    now = time.time()
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            """
            SELECT id FROM memory_nudges
            WHERE conv_id = ? AND nudge_emitted = 1 AND accepted_ts = 0 AND ts >= ?
            ORDER BY id DESC LIMIT 1
            """,
            (conv_id, now - 600.0),
        ).fetchone()
        if row:
            con.execute(
                "UPDATE memory_nudges SET accepted_ts = ?, actual_verb = ? WHERE id = ?",
                (now, actual_verb, int(row[0])),
            )
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception as _exc:
            sys.stderr.write(f"[actor_store] stamp_nudge_accepted: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()

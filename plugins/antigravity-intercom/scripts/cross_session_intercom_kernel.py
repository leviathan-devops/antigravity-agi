#!/usr/bin/env python3
"""Antigravity Cross-Session Intercom Kernel (v1.1 — SQLite WAL, User-Gated, 15-Minute Auto-Expiring Leases).

Mechanics:
  - Deny-by-default: two Antigravity conversations can ONLY exchange messages while an active,
    non-expired lease exists in `~/.gemini/config/state/antigravity_intercom.sqlite`.
  - Mechanically user-gated: opening/renewing a lease requires explicit operator authorization
    in the last 3 USER_INPUT turns of either session's real transcript.jsonl (revocation in a
    newer turn strictly overrides prior approval).
  - Hard 15-minute TTL ceiling (900s): every read/send/hook tick sweeps expired leases to
    `EXPIRED` and refuses sends (`INTERCOM_LEASE_EXPIRED`) until re-authorized.
  - Hierarchical roles (`parent_sender` -> `peer_recipient`) + non-interrupting `after_current_task`
    queue policy so active container tests are never interrupted mid-run.
  - True liveness detection: inspects transcript.jsonl, `.system_generated/tasks/*.log`, and
    active `agy-ct` sandboxes so sessions running background tasks report `BUSY_BACKGROUND_TASK`
    (never mislabeled `IDLE`).
"""
from __future__ import annotations

import hashlib
import json
import math
import mimetypes
import os
import random
import re
import sqlite3
import stat
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

_T = TypeVar("_T")

DEFAULT_TTL_SEC = 900          # 15 minutes
MAX_TTL_SEC = 900              # Hard ceiling: 15 minutes
MAX_MESSAGES_PER_LEASE = 40    # Anti-runaway ping-pong circuit breaker
MAX_BODY_CHARS = 4000
MAX_ATTACHMENTS_PER_MESSAGE = 8
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024  # 25 MB per staged attachment
HOOK_STDOUT_CAP_BYTES = 14_336
INTERCOM_PARAGON_THRESHOLD = 0.72

_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg"})
_FALLBACK_MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".md": "text/markdown",
    ".json": "application/json",
    ".txt": "text/plain",
    ".log": "text/plain",
    ".csv": "text/csv",
    ".py": "text/x-python",
    ".ts": "text/typescript",
    ".js": "text/javascript",
}
_FORBIDDEN_ATTACHMENT_BASENAMES = frozenset({
    "tdai-identity.json",
    "antigravity_intercom.sqlite",
    "antigravity_intercom.sqlite-wal",
    "antigravity_intercom.sqlite-shm",
    "verify_gate.sqlite",
    "epoch_continuity.sqlite",
    "tencentdb_runtime.sqlite",
    "tencentdb_runtime.sqlite-wal",
    "tencentdb_runtime.sqlite-shm",
    "store.sqlite",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "authorized_keys",
    "known_hosts",
    "credentials.json",
    "secrets.json",
    "token.json",
    ".netrc",
    "netrc",
    ".pgpass",
    ".npmrc",
    ".pypirc",
    "shadow",
    "gshadow",
    "sudoers",
})
_FORBIDDEN_ATTACHMENT_EXTS = frozenset({".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".kdbx"})
_FORBIDDEN_ATTACHMENT_SEGMENTS = frozenset({".ssh", ".gnupg", ".aws", ".kube"})
_FORBIDDEN_ATTACHMENT_NAME_SUBSTRS = (
    ".paragon_",
    "admin_key",
    "api_key",
    "antigravity_intercom.sqlite",
    "verify_gate.sqlite",
    "epoch_continuity.sqlite",
    "tencentdb_runtime.sqlite",
    "tencentdb_runtime.sqlite-wal",
    "tencentdb_runtime.sqlite-shm",
    "store.sqlite",
)
BRAIN_DIR_DEFAULT = Path("~/.gemini/antigravity/brain").expanduser()
CLI_BRAIN_DIR_DEFAULT = Path("~/.gemini/antigravity-cli/brain").expanduser()
IDE_BRAIN_DIR_DEFAULT = Path("~/.gemini/antigravity-ide/brain").expanduser()
CT_STATE_DIR_DEFAULT = Path("~/.antigravity-agi/data/state/agy-ct").expanduser()

MESSAGE_TYPES = (
    "HANDOVER_PACKAGE",
    "HANDOVER_ACK",
    "TASK_ASSIGNMENT",
    "STATUS_REPORT",
    "URGENT_DIRECTIVE",
)
SEVERITIES = ("AMBIENT", "NORMAL", "HIGH", "CRITICAL")
JOB_STATES = ("SPAWNED", "CLAIMED", "WORKING", "BLOCKED", "VERIFIED_DONE")

_INITIALIZED_DBS: set[str] = set()


def _now_ts() -> float:
    return time.time()


def _now_iso(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path:
        return Path(db_path).expanduser()
    env_db = os.environ.get("AGY_INTERCOM_DB", "").strip()
    if env_db:
        return Path(env_db).expanduser()
    state_dir = Path(os.environ.get("AGY_STATE_DIR", "~/.gemini/config/state")).expanduser()
    return state_dir / "antigravity_intercom.sqlite"


def resolve_brain_dir(brain_dir: str | Path | None = None) -> Path:
    if brain_dir:
        return Path(brain_dir).expanduser()
    env_b = os.environ.get("AGY_BRAIN_DIR", "").strip()
    if env_b:
        return Path(env_b).expanduser()
    return BRAIN_DIR_DEFAULT


def resolve_brain_dirs(brain_dir: str | Path | None = None) -> list[Path]:
    """Return all Antigravity brain roots (desktop + CLI + IDE) across surfaces; keep isolated temp test dirs isolated."""
    def _expand_home_siblings(root: Path) -> list[Path]:
        # AUD-IC3-01: When root is a real `.gemini/antigravity*/brain` surface root (host or bwrap sandbox),
        # ALWAYS include sibling desktop/CLI/IDE brain dirs so cross-surface top-level detection & PostToolUse never fail open!
        out: list[Path] = [root]
        gemini_parent = root.parent.parent if len(root.parents) >= 2 else None
        if gemini_parent is not None and gemini_parent.name == ".gemini":
            for sub in ("antigravity", "antigravity-cli", "antigravity-ide"):
                sib = gemini_parent / sub / "brain"
                if sib not in out:
                    out.append(sib)
        return out

    if brain_dir:
        return _expand_home_siblings(Path(brain_dir).expanduser())
    env_b = os.environ.get("AGY_BRAIN_DIR", "").strip()
    if env_b:
        return _expand_home_siblings(Path(env_b).expanduser())
    out: list[Path] = []
    for d in (BRAIN_DIR_DEFAULT, CLI_BRAIN_DIR_DEFAULT, IDE_BRAIN_DIR_DEFAULT):
        if d not in out:
            out.append(d)
    return out


def locate_session_brain_dir(sid: str, brain_dir: str | Path | None = None) -> Path:
    """Locate the brain root containing `sid`'s transcript (desktop or CLI), falling back to primary root."""
    dirs = resolve_brain_dirs(brain_dir)
    clean = (sid or "").strip()
    if clean:
        for d in dirs:
            if (d / clean / ".system_generated/logs/transcript.jsonl").exists() or (
                d / clean / ".system_generated/logs/transcript_full.jsonl"
            ).exists():
                return d
    return dirs[0]


def canonical_pair_key(session_a: str, session_b: str) -> tuple[str, str, str]:
    a = session_a.strip()
    b = session_b.strip()
    if not a or not b:
        raise ValueError("Both session IDs must be non-empty")
    if a == b:
        raise ValueError("Cannot open intercom lease from a session to itself")
    lo, hi = (a, b) if a < b else (b, a)
    return f"{lo}::{hi}", lo, hi


def _connect(db_path: str | Path | None = None, *, autocommit: bool = False) -> sqlite3.Connection:
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(target), timeout=8.0, isolation_level=None if autocommit else "")
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    con.execute("PRAGMA busy_timeout=8000;")
    tkey = str(target.resolve()) if target.exists() else str(target)
    if tkey not in _INITIALIZED_DBS:
        for attempt in range(6):
            try:
                con.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS intercom_leases (
                        lease_id TEXT PRIMARY KEY,
                        pair_key TEXT NOT NULL,
                        session_a TEXT NOT NULL,
                        session_b TEXT NOT NULL,
                        opened_by TEXT NOT NULL,
                        authorized_step INTEGER NOT NULL DEFAULT 0,
                        authorized_excerpt TEXT NOT NULL DEFAULT '',
                        topic TEXT NOT NULL DEFAULT '',
                        status TEXT NOT NULL DEFAULT 'OPEN',
                        ttl_sec INTEGER NOT NULL DEFAULT 900,
                        max_messages INTEGER NOT NULL DEFAULT 40,
                        message_count INTEGER NOT NULL DEFAULT 0,
                        opened_at REAL NOT NULL,
                        expires_at REAL NOT NULL,
                        closed_at REAL,
                        close_reason TEXT NOT NULL DEFAULT ''
                    );
                    CREATE INDEX IF NOT EXISTS idx_intercom_leases_pair
                        ON intercom_leases(pair_key, status, expires_at);

                    CREATE TABLE IF NOT EXISTS intercom_messages (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        lease_id TEXT NOT NULL,
                        pair_key TEXT NOT NULL,
                        from_session TEXT NOT NULL,
                        to_session TEXT NOT NULL,
                        from_label TEXT NOT NULL DEFAULT '',
                        sender_role TEXT NOT NULL DEFAULT 'parent_sender',
                        recipient_role TEXT NOT NULL DEFAULT 'peer_recipient',
                        deliver_policy TEXT NOT NULL DEFAULT 'after_current_task',
                        subject TEXT NOT NULL DEFAULT '',
                        body TEXT NOT NULL,
                        attachments_json TEXT NOT NULL DEFAULT '[]',
                        created_at REAL NOT NULL,
                        created_iso TEXT NOT NULL,
                        delivered_at REAL,
                        read_at REAL
                    );
                    CREATE INDEX IF NOT EXISTS idx_intercom_msg_to_pending
                        ON intercom_messages(to_session, delivered_at, seq);
                    CREATE INDEX IF NOT EXISTS idx_intercom_msg_pair
                        ON intercom_messages(pair_key, seq);

                    CREATE TABLE IF NOT EXISTS intercom_audit (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        event_type TEXT NOT NULL,
                        actor_session TEXT NOT NULL DEFAULT '',
                        peer_session TEXT NOT NULL DEFAULT '',
                        lease_id TEXT NOT NULL DEFAULT '',
                        detail TEXT NOT NULL DEFAULT '',
                        created_iso TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS intercom_ui_cards (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        from_session TEXT NOT NULL,
                        to_session TEXT NOT NULL,
                        from_label TEXT NOT NULL DEFAULT '',
                        body_hash TEXT NOT NULL,
                        body TEXT NOT NULL,
                        source TEXT NOT NULL DEFAULT 'post_tool_use',
                        created_at REAL NOT NULL,
                        rendered_at REAL
                    );
                    CREATE INDEX IF NOT EXISTS idx_intercom_ui_cards_to
                        ON intercom_ui_cards(to_session, rendered_at, created_at);
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_intercom_ui_cards_dedupe
                        ON intercom_ui_cards(to_session, from_session, body_hash);

                    CREATE TABLE IF NOT EXISTS bridge_grants (
                        pair_key TEXT PRIMARY KEY,
                        session_a TEXT NOT NULL,
                        session_b TEXT NOT NULL,
                        armed_a INTEGER NOT NULL DEFAULT 0,
                        armed_b INTEGER NOT NULL DEFAULT 0,
                        granted_at_ms INTEGER NOT NULL,
                        granted_in TEXT NOT NULL,
                        grant_evidence TEXT NOT NULL,
                        paragon_prob REAL NOT NULL,
                        last_wake_a_ms INTEGER,
                        last_wake_b_ms INTEGER,
                        revoked_at_ms INTEGER DEFAULT NULL,
                        revoked_step INTEGER DEFAULT NULL
                    );

                    CREATE TABLE IF NOT EXISTS intercom_jobs (
                        job_id TEXT PRIMARY KEY,
                        pair_key TEXT NOT NULL,
                        from_session TEXT NOT NULL,
                        to_session TEXT NOT NULL,
                        target_domain TEXT NOT NULL DEFAULT 'agt-intercom-board',
                        message_type TEXT NOT NULL DEFAULT 'HANDOVER_PACKAGE',
                        severity TEXT NOT NULL DEFAULT 'HIGH',
                        state TEXT NOT NULL DEFAULT 'SPAWNED',
                        tdai_kb_card_id TEXT NOT NULL,
                        tdai_offload_id TEXT DEFAULT NULL,
                        attachments_json TEXT NOT NULL DEFAULT '[]',
                        read_at_ms INTEGER DEFAULT NULL,
                        processed_at_ms INTEGER DEFAULT NULL,
                        cold_unloaded INTEGER NOT NULL DEFAULT 0,
                        created_at_ms INTEGER NOT NULL,
                        updated_at_ms INTEGER NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_intercom_jobs_to_state
                        ON intercom_jobs(to_session, state, created_at_ms);

                    CREATE TABLE IF NOT EXISTS evidence_triplets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        pattern TEXT NOT NULL,
                        state TEXT NOT NULL,
                        evidence TEXT NOT NULL,
                        actor_id TEXT NOT NULL,
                        observed_at TEXT NOT NULL
                    );
                    """
                )
                # Forward-compatible migration for v1.0 DBs missing v1.1/v3.1 columns
                cols = {r[1] for r in con.execute("PRAGMA table_info(intercom_messages)").fetchall()}
                if "sender_role" not in cols:
                    con.execute("ALTER TABLE intercom_messages ADD COLUMN sender_role TEXT NOT NULL DEFAULT 'parent_sender'")
                if "recipient_role" not in cols:
                    con.execute("ALTER TABLE intercom_messages ADD COLUMN recipient_role TEXT NOT NULL DEFAULT 'peer_recipient'")
                if "deliver_policy" not in cols:
                    con.execute("ALTER TABLE intercom_messages ADD COLUMN deliver_policy TEXT NOT NULL DEFAULT 'after_current_task'")
                if "attachments_json" not in cols:
                    con.execute("ALTER TABLE intercom_messages ADD COLUMN attachments_json TEXT NOT NULL DEFAULT '[]'")
                jcols = {r[1] for r in con.execute("PRAGMA table_info(intercom_jobs)").fetchall()}
                if "attachments_json" not in jcols:
                    con.execute("ALTER TABLE intercom_jobs ADD COLUMN attachments_json TEXT NOT NULL DEFAULT '[]'")
                gcols = {r[1] for r in con.execute("PRAGMA table_info(bridge_grants)").fetchall()}
                if "revoked_step" not in gcols:
                    con.execute("ALTER TABLE bridge_grants ADD COLUMN revoked_step INTEGER DEFAULT NULL")
                _INITIALIZED_DBS.add(tkey)
                break
            except sqlite3.OperationalError as exc:
                if ("locked" in str(exc).lower() or "busy" in str(exc).lower()) and attempt < 5:
                    time.sleep(0.015 * (2 ** attempt) + random.uniform(0.0, 0.02))
                    continue
                raise
    return con


def _run_write_tx(db_path: str | Path | None, fn: Callable[[sqlite3.Connection], _T]) -> _T:
    last_exc: Exception | None = None
    for attempt in range(6):
        con = _connect(db_path, autocommit=True)
        try:
            con.execute("BEGIN IMMEDIATE")
            res = fn(con)
            con.execute("COMMIT")
            return res
        except sqlite3.OperationalError as exc:
            try:
                con.execute("ROLLBACK")
            except Exception:
                pass
            if ("locked" in str(exc).lower() or "busy" in str(exc).lower()) and attempt < 5:
                last_exc = exc
                time.sleep(0.015 * (2 ** attempt) + random.uniform(0.0, 0.02))
                continue
            raise
        except Exception:
            try:
                con.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            con.close()
    assert last_exc is not None
    raise last_exc


def _sweep_expired_in_tx(con: sqlite3.Connection, now: float) -> int:
    cur = con.execute(
        """
        UPDATE intercom_leases
        SET status = 'EXPIRED', closed_at = ?, close_reason = 'ttl_15m_expired'
        WHERE status = 'OPEN' AND expires_at <= ?
        """,
        (now, now),
    )
    return cur.rowcount or 0


_INJECTED_USER_PREFIXES = (
    "[INTERCOM MESSAGE RECEIVED",
    "[SNAPCOMPACT",
    "[EPOCH-PINS",
    "[PRE-COMPACTION",
    "[WORKING-MEMORY",
    "[AUTO_HANDOVER_HYDRATED_OK",
    "[HYDRA PRIMARY SESSION HEAD",
    "[EXACT_MODEL_WORKER",
)


def _extract_recent_user_turns(
    transcript_path: Path,
    limit: int = 3,
) -> list[tuple[int, str]]:
    tp = transcript_path
    full_tp = tp.parent / "transcript_full.jsonl"
    if full_tp.exists():
        tp = full_tp
    if not tp.exists():
        return []
    turns: list[tuple[int, str]] = []
    try:
        with tp.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, line in enumerate(fh, 1):
                if '"USER_INPUT"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("type") != "USER_INPUT":
                    continue
                # IC3-C1-D01: Reject SYSTEM_SDK / hook-injected userMessage bubbles so inbound messages
                # can NEVER self-authorize outbound intercom grants!
                src = str(obj.get("source") or "").strip()
                if src and src not in ("USER_EXPLICIT", "USER"):
                    continue
                raw = str(obj.get("content") or "")
                m = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw)
                txt = (m.group(1) if m else raw).strip()
                if not txt or txt.startswith(_INJECTED_USER_PREFIXES):
                    continue
                step = int(obj.get("step_index") if obj.get("step_index") is not None else idx)
                turns.append((step, txt))
    except Exception:
        return []
    return turns[-limit:]


def _systemone_classify_intercom_intent(
    user_text: str,
    active_grants_summary: str = "(none)",
    timeout_sec: float = 2.5,
    *,
    target_id: str = "",
    target_label: str = "",
) -> tuple[str, float, str]:
    """Zero-regex System One (:8090) target-scoped Q_INTERCOM_ARM_GRANT classifier."""
    url = (
        os.environ.get("PARAGON_SYSTEMONE_URL")
        or os.environ.get("AGY_SYSTEMONE_URL")
        or "http://127.0.0.1:8090/v1/systemone"
    )
    target_block = ""
    questions: dict[str, Any] = {
        "Q_IC_AUTH": {
            "type": "choice",
            "instructions": (
                "Look ONLY at [NEW_USER_INPUT]. Classify whether the human operator is directing or authorizing this session "
                "to message, coordinate with, or hand work/context off to another session/agent (A), forbidding/revoking "
                "cross-session messaging (B), or giving ordinary local single-session instructions (C)."
            ),
            "criteria": {
                "A_ARM_GRANT": (
                    "[NEW_USER_INPUT] tells or authorizes the agent to hand work/context off to another session, pass specs to "
                    "another agent, open an intercom bridge, ping/message another session, or coordinate across sessions "
                    "(e.g. 'Great, hand all of this off to System Admin', 'pass this context to Agent B', 'message AG-Setup', "
                    "'send the handover package to session X', 'open intercom', 'check your intercom')."
                ),
                "B_REVOKE_GRANT": (
                    "[NEW_USER_INPUT] forbids, stops, closes, or revokes cross-session messaging (e.g. 'do not message example-project', "
                    "'close the intercom bridge', 'revoke intercom permission', 'stop messaging other sessions')."
                ),
                "C_LOCAL_NO_OP": (
                    "[NEW_USER_INPUT] is ordinary local coding, testing, git status, renaming, or schema Q&A within this session "
                    "with zero request to contact or block another session."
                ),
            },
        }
    }
    if target_id or target_label:
        target_block = (
            f"\n\n[TARGET_PEER]\nsession_id={target_id or '(unspecified)'} | "
            f"label_or_first_prompt={target_label or '(unspecified)'}"
        )
        questions["Q_IC_TARGET_CONFLICT"] = {
            "type": "choice",
            "instructions": (
                "Compare the peer/target requested in [NEW_USER_INPUT] against [TARGET_PEER]. "
                "Note: `label_or_first_prompt` may be either a session name (like example-project / System Admin) or just "
                "an ordinary snippet of that session's first message. Is [TARGET_PEER] compatible with or authorized "
                "by [NEW_USER_INPUT] (A), or does [NEW_USER_INPUT] clearly contradict [TARGET_PEER] by exclusively "
                "naming a DIFFERENT distinct session/peer (B)?"
            ),
            "criteria": {
                "A_TARGET_MATCH_OR_GENERAL": (
                    "[NEW_USER_INPUT] names/matches [TARGET_PEER] (by name, ID prefix, or compatible role/description "
                    "such as 'Agent B' for 'Worker B' or 'Cold Worker' for 'Older pre-restart session'), OR gives a "
                    "general/multi-session authorization, OR [TARGET_PEER] has no conflicting named identity."
                ),
                "B_DIFFERENT_PEER_CONFLICT": (
                    "[NEW_USER_INPUT] explicitly directs work ONLY to a DIFFERENT distinct named peer that clearly "
                    "contradicts [TARGET_PEER] (for example, naming 'example-project' when [TARGET_PEER] is 'System Admin' or "
                    "'Worker B', or naming 'Agent B' when [TARGET_PEER] is 'Agent C' / 'System Admin')."
                ),
            },
        }
    payload = {
        "state": f"[NEW_USER_INPUT]\n{(user_text or '')[:2200]}{target_block}\n\n[ACTIVE_BRIDGE_GRANTS]\n{active_grants_summary}",
        "model": os.environ.get("PARAGON_SYSTEMONE_MODEL") or "canon-gguf",
        "questions": questions,
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if resp.status != 200:
                return "JUDGE_UNAVAILABLE", 0.0, f"HTTP_{resp.status}"
            parsed = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return "JUDGE_UNAVAILABLE", 0.0, f"{type(exc).__name__}"

    ans = (parsed.get("answers") or {}).get("Q_IC_AUTH")
    if not isinstance(ans, dict):
        return "JUDGE_UNAVAILABLE", 0.0, "MISSING_ANSWER"
    ch = str(ans.get("choice") or ans.get("answer") or "")
    probs = ans.get("probabilities") if isinstance(ans.get("probabilities"), dict) else {}
    best_p = 0.0
    if ch and ch in probs and isinstance(probs[ch], (int, float)) and math.isfinite(probs[ch]):
        best_p = float(probs[ch])
    elif probs:
        best_k, best_v = max(
            ((str(k), float(v)) for k, v in probs.items() if isinstance(v, (int, float)) and math.isfinite(v)),
            key=lambda kv: kv[1],
            default=("", 0.0),
        )
        ch, best_p = best_k, best_v
    if ch == "A_ARM_GRANT" and best_p >= INTERCOM_PARAGON_THRESHOLD and (target_id or target_label):
        ans_tc = (parsed.get("answers") or {}).get("Q_IC_TARGET_CONFLICT")
        if isinstance(ans_tc, dict):
            tc_probs = ans_tc.get("probabilities") or ans_tc.get("probs") or {}
            tc_choice = str(ans_tc.get("choice") or "")
            raw_p = tc_probs.get("B_DIFFERENT_PEER_CONFLICT") if isinstance(tc_probs, dict) else None
            try:
                p_conflict = float(raw_p) if raw_p is not None else 0.0
            except Exception:
                p_conflict = 0.0
            if math.isfinite(p_conflict) and p_conflict >= 0.55:
                return "C_LOCAL_NO_OP", round(p_conflict, 4), "OK"
    return ch or "C_LOCAL_NO_OP", round(best_p, 4), "OK"


def verify_user_authorization(
    authorizing_session: str,
    transcript_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
    turn_window: int = 3,
    *,
    target_session: str = "",
) -> tuple[bool, int, str, str]:
    """Zero-regex System One (:8090) target-scoped Q_INTERCOM_ARM_GRANT authorization verifier."""
    if not authorizing_session:
        return False, 0, "", "missing_authorizing_session"
    tp = Path(transcript_path).expanduser() if transcript_path else (
        locate_session_brain_dir(authorizing_session, brain_dir) / authorizing_session / ".system_generated/logs/transcript.jsonl"
    )
    turns = _extract_recent_user_turns(tp, limit=turn_window)
    if not turns:
        return False, 0, "", f"no_user_turns_found:{tp}"

    target_lbl = ""
    if target_session:
        t_bdir = locate_session_brain_dir(target_session, brain_dir)
        target_lbl = _infer_session_label(target_session, t_bdir / target_session / ".system_generated/logs/transcript.jsonl")

    for step, txt in reversed(turns):
        choice, prob, status = _systemone_classify_intercom_intent(
            txt, target_id=target_session, target_label=target_lbl
        )
        if status != "OK":
            return False, step, txt[:180], f"paragon_judge_unavailable:{status}"
        if choice == "B_REVOKE_GRANT" and prob >= INTERCOM_PARAGON_THRESHOLD:
            return False, step, txt[:180], "operator_revoked_intercom"
        if choice == "A_ARM_GRANT" and prob >= INTERCOM_PARAGON_THRESHOLD:
            return True, step, re.sub(r"\s+", " ", txt)[:200], f"operator_authorized_systemone_p_{prob:.2f}"
    return False, 0, "", "no_explicit_operator_intercom_authorization_in_last_3_turns"


def _infer_session_label(sid: str, tp: Path) -> str:
    known = {
        "f602c583": "example-project",
        "6086367e": "AG SETUP",
        "d68acf80": "System Admin",
    }
    if sid[:8] in known:
        return known[sid[:8]]
    turns = _extract_recent_user_turns(tp, limit=2)
    if turns:
        return re.sub(r"\s+", " ", turns[-1][1])[:60]
    return sid[:8]


def measure_session_liveness(
    sid: str,
    *,
    brain_dir: str | Path | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """Accurately detect ACTIVE vs BUSY_BACKGROUND_TASK vs RECENT vs IDLE by checking BOTH
    transcript.jsonl AND `.system_generated/tasks/*.log` mtimes."""
    tnow = now if now is not None else _now_ts()
    sdir = locate_session_brain_dir(sid, brain_dir) / sid
    tp = sdir / ".system_generated/logs/transcript.jsonl"
    tx_age = max(0.0, tnow - tp.stat().st_mtime) if tp.exists() else 9e9
    tx_bytes = tp.stat().st_size if tp.exists() else 0

    task_dir = sdir / ".system_generated/tasks"
    latest_task_age = 9e9
    latest_task_name = ""
    if task_dir.exists():
        try:
            for f in task_dir.iterdir():
                if f.is_file() and f.suffix == ".log":
                    age = max(0.0, tnow - f.stat().st_mtime)
                    if age < latest_task_age:
                        latest_task_age = age
                        latest_task_name = f.name
        except OSError:
            pass

    effective_age = min(tx_age, latest_task_age)
    if tx_age < 120:
        liveness = "ACTIVE"
    elif latest_task_age < 600:
        liveness = "BUSY_BACKGROUND_TASK"
    elif effective_age < 900:
        liveness = "RECENT"
    else:
        liveness = "IDLE"

    return {
        "liveness": liveness,
        "transcript_age_sec": round(tx_age, 1) if tx_age < 1e9 else None,
        "latest_task_age_sec": round(latest_task_age, 1) if latest_task_age < 1e9 else None,
        "latest_task_log": latest_task_name,
        "last_activity_age_sec": round(effective_age, 1) if effective_age < 1e9 else None,
        "transcript_bytes": tx_bytes,
    }


def list_sessions(
    brain_dir: str | Path | None = None,
    max_age_hours: float = 48.0,
    limit: int = 20,
) -> list[dict[str, Any]]:
    bdirs = [d for d in resolve_brain_dirs(brain_dir) if d.exists()]
    if not bdirs:
        return []
    now = _now_ts()
    max_age_sec = max_age_hours * 3600.0
    by_sid: dict[str, dict[str, Any]] = {}
    for bdir in bdirs:
        for child in bdir.iterdir():
            if not child.is_dir():
                continue
            tp = child / ".system_generated/logs/transcript.jsonl"
            if not tp.exists():
                continue
            live = measure_session_liveness(child.name, brain_dir=bdir, now=now)
            eff = live["last_activity_age_sec"]
            if eff is None or eff > max_age_sec:
                continue
            rec = {
                "session_id": child.name,
                "short_id": child.name[:8],
                "label": _infer_session_label(child.name, tp),
                **live,
            }
            prev = by_sid.get(child.name)
            if prev is None or (eff < (prev.get("last_activity_age_sec") or 9e9)):
                by_sid[child.name] = rec
    out = list(by_sid.values())
    out.sort(key=lambda r: r["last_activity_age_sec"] if r["last_activity_age_sec"] is not None else 9e9)
    return out[:limit]


def resolve_session_id(ref: str, brain_dir: str | Path | None = None) -> str:
    raw = (ref or "").strip()
    if not raw:
        raise ValueError("Empty session reference")
    bdirs = resolve_brain_dirs(brain_dir)
    alias_prefixes = {
        "system-admin": "d68acf80",
        "system admin": "d68acf80",
        "sysadmin": "d68acf80",
        "example-project": "f602c583",
        "ag-setup": "6086367e",
        "ag setup": "6086367e",
    }
    lookup = alias_prefixes.get(raw.lower(), raw)
    for bdir in bdirs:
        if (bdir / lookup / ".system_generated/logs/transcript.jsonl").exists():
            return lookup
    matches: set[str] = set()
    for bdir in bdirs:
        if not bdir.exists():
            continue
        for p in bdir.iterdir():
            if (
                p.is_dir()
                and p.name.lower().startswith(lookup.lower())
                and (p / ".system_generated/logs/transcript.jsonl").exists()
            ):
                matches.add(p.name)
    if len(matches) == 1:
        return next(iter(matches))
    if len(matches) > 1:
        raise ValueError(f"Ambiguous session prefix {raw!r}: {sorted(matches)}")
    return lookup


def open_lease(
    from_session: str,
    to_session: str,
    *,
    topic: str = "",
    ttl_sec: int = DEFAULT_TTL_SEC,
    transcript_path: str | Path | None = None,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    sid_from = resolve_session_id(from_session, brain_dir=brain_dir)
    sid_to = resolve_session_id(to_session, brain_dir=brain_dir)
    pkey, sa, sb = canonical_pair_key(sid_from, sid_to)

    # IC3-C1-D02: Subagents NEVER have authority to open cross-session peer leases!
    if get_subagent_parent_session(sid_from, brain_dir=brain_dir):
        return {
            "ok": False,
            "code": "INTERCOM_SUBAGENT_LEASE_REFUSED",
            "error": "INTERCOM_SUBAGENT_LEASE_REFUSED",
            "detail": "Subagent sessions may not open cross-session intercom leases.",
        }

    ok, auth_step, excerpt, reason = verify_user_authorization(
        sid_from, transcript_path=transcript_path, brain_dir=brain_dir, target_session=sid_to
    )
    # AUD-IC3-04: Explicit sender revocation STRICTLY overrides any peer approval!
    if not ok and reason == "operator_revoked_intercom":
        def _log_rev_deny(con: sqlite3.Connection) -> None:
            con.execute(
                "INSERT INTO intercom_audit (event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                ("OPEN_DENIED_SENDER_REVOKED", sid_from, sid_to, reason, _now_iso()),
            )
        _run_write_tx(db_path, _log_rev_deny)
        return {
            "ok": False,
            "code": "INTERCOM_USER_AUTH_REVOKED",
            "error": "INTERCOM_USER_AUTH_REVOKED",
            "reason": reason,
            "detail": "Sender explicitly revoked intercom authorization in a newer turn; peer approval cannot override sender revocation.",
        }

    # AUD-IC3-04: Refuse same-turn re-open if this pair was already revoked/closed at >= auth_step!
    if ok:
        _allowed_g, _gcode_g, grow_chk = check_bridge_grant_armed(sid_from, sid_to, db_path=db_path)
        if grow_chk is not None and grow_chk.get("revoked_at_ms") is not None:
            rev_step = grow_chk.get("revoked_step")
            if rev_step is not None and int(auth_step) <= int(rev_step):
                return {
                    "ok": False,
                    "code": "INTERCOM_USER_AUTH_REVOKED",
                    "error": "INTERCOM_USER_AUTH_REVOKED",
                    "reason": f"revoked_at_step_{rev_step}",
                    "detail": "Bridge was revoked/closed on or after the authorizing turn; a new operator authorization turn is required.",
                }

    if not ok:
        ok_peer, auth_step_p, excerpt_p, reason_p = verify_user_authorization(
            sid_to, brain_dir=brain_dir, target_session=sid_from
        )
        if ok_peer:
            ok, auth_step, excerpt, reason = True, auth_step_p, excerpt_p, f"peer_{reason_p}"
        else:
            judge_down = reason.startswith("paragon_judge_unavailable") or reason_p.startswith("paragon_judge_unavailable")
            err_code = "PARAGON_JUDGE_DEGRADED" if judge_down else "INTERCOM_USER_AUTH_REQUIRED"
            def _log_deny(con: sqlite3.Connection) -> None:
                con.execute(
                    "INSERT INTO intercom_audit (event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                    ("OPEN_DENIED", sid_from, sid_to, f"{reason} | peer={reason_p}", _now_iso()),
                )
            _run_write_tx(db_path, _log_deny)
            return {
                "ok": False,
                "code": err_code,
                "error": err_code,
                "reason": reason,
                "detail": (
                    "System One (:8090) unavailable/degraded; failing closed without opening lease."
                    if judge_down
                    else "Operator must explicitly authorize intercom in either session (e.g. 'message System Admin' / 'open intercom')."
                ),
            }

    clamped_ttl = max(60, min(int(ttl_sec or DEFAULT_TTL_SEC), MAX_TTL_SEC))
    now = _now_ts()
    expires = now + clamped_ttl
    lease_id = f"ic-{sa[:8]}-{sb[:8]}-{int(now * 1000)}"

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        _sweep_expired_in_tx(con, now)
        con.execute(
            """
            UPDATE intercom_leases
            SET status = 'RENEWED', closed_at = ?, close_reason = ?
            WHERE pair_key = ? AND status = 'OPEN'
            """,
            (now, f"renewed_by:{lease_id}", pkey),
        )
        con.execute(
            """
            INSERT INTO intercom_leases (
                lease_id, pair_key, session_a, session_b, opened_by,
                authorized_step, authorized_excerpt, topic, status,
                ttl_sec, max_messages, message_count, opened_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, 0, ?, ?)
            """,
            (
                lease_id, pkey, sa, sb, sid_from,
                auth_step, excerpt[:240], (topic or "")[:200],
                clamped_ttl, MAX_MESSAGES_PER_LEASE, now, expires,
            ),
        )
        # IC3-C1-D05: Clear any revoked/disarmed bridge_grant row when a fresh authorized lease opens
        # so PreToolUse stays consistent with open_lease (note bridge_grants uses _pair_key_v3 'a|b')!
        pkey_v3, _, _ = _pair_key_v3(sid_from, sid_to)
        cols_bg = {r[1] for r in con.execute("PRAGMA table_info(bridge_grants)").fetchall()}
        if "disarmed_step" in cols_bg:
            con.execute(
                """
                UPDATE bridge_grants
                SET revoked_at_ms = NULL, revoked_step = NULL, disarmed_step = NULL, armed_a = 1, armed_b = 1
                WHERE pair_key = ?
                """,
                (pkey_v3,),
            )
        else:
            con.execute(
                """
                UPDATE bridge_grants
                SET revoked_at_ms = NULL, revoked_step = NULL, armed_a = 1, armed_b = 1
                WHERE pair_key = ?
                """,
                (pkey_v3,),
            )
        con.execute(
            "INSERT INTO intercom_audit (event_type, actor_session, peer_session, lease_id, detail, created_iso) VALUES (?, ?, ?, ?, ?, ?)",
            ("LEASE_OPENED", sid_from, sid_to, lease_id, f"ttl={clamped_ttl}s auth={reason} step={auth_step}", _now_iso(now)),
        )
        from_bdir = locate_session_brain_dir(sid_from, brain_dir)
        to_bdir = locate_session_brain_dir(sid_to, brain_dir)
        from_lbl = _infer_session_label(sid_from, from_bdir / sid_from / ".system_generated/logs/transcript.jsonl")
        to_lbl = _infer_session_label(sid_to, to_bdir / sid_to / ".system_generated/logs/transcript.jsonl")
        return {
            "ok": True,
            "lease_id": lease_id,
            "pair_key": pkey,
            "from_session": sid_from,
            "to_session": sid_to,
            "from_label": from_lbl,
            "to_label": to_lbl,
            "status": "OPEN",
            "ttl_sec": clamped_ttl,
            "expires_at_iso": _now_iso(expires),
            "remaining_sec": round(expires - now, 1),
            "authorized_step": auth_step,
            "authorization_reason": reason,
            "max_messages": MAX_MESSAGES_PER_LEASE,
            "transport": "NATIVE_SEND_MESSAGE",
            "native_recipient_uuid": sid_to,
            "next_step": (
                f"Call native Antigravity tool send_message(Recipient='{sid_to}', "
                f"Message='[INTERCOM lease={lease_id} | from={from_lbl} ({sid_from[:8]})] ...') "
                "IMMEDIATELY to wake the peer session from IDLE and deliver visibly in its chat stream."
            ),
        }

    return _run_write_tx(db_path, _op)


def close_lease(
    actor_session: str,
    peer_session: str,
    *,
    reason: str = "closed_by_session",
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    sid_actor = resolve_session_id(actor_session, brain_dir=brain_dir)
    sid_peer = resolve_session_id(peer_session, brain_dir=brain_dir)
    pkey, _, _ = canonical_pair_key(sid_actor, sid_peer)
    v3_pkey, sa_v3, sb_v3 = _pair_key_v3(sid_actor, sid_peer)
    now = _now_ts()
    now_ms = int(now * 1000)
    # AUD-IC3-04: Capture latest actor USER_INPUT step so same-turn re-arming is blocked after explicit close!
    actor_bdir = locate_session_brain_dir(sid_actor, brain_dir)
    actor_turns = _extract_recent_user_turns(actor_bdir / sid_actor / ".system_generated/logs/transcript.jsonl", limit=1)
    rev_step = actor_turns[-1][0] if actor_turns else None

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        _sweep_expired_in_tx(con, now)
        cur = con.execute(
            """
            UPDATE intercom_leases
            SET status = 'CLOSED', closed_at = ?, close_reason = ?
            WHERE pair_key IN (?, ?) AND status IN ('OPEN', 'DISARMED_BY_COMPACTION')
            """,
            (now, reason[:160], pkey, v3_pkey),
        )
        con.execute(
            """
            INSERT INTO bridge_grants(
                pair_key, session_a, session_b, armed_a, armed_b,
                granted_at_ms, granted_in, grant_evidence, paragon_prob,
                last_wake_a_ms, last_wake_b_ms, revoked_at_ms, revoked_step
            ) VALUES (?, ?, ?, 0, 0, ?, ?, ?, 0.0, NULL, NULL, ?, ?)
            ON CONFLICT(pair_key) DO UPDATE SET
                armed_a = 0,
                armed_b = 0,
                revoked_at_ms = excluded.revoked_at_ms,
                revoked_step = COALESCE(excluded.revoked_step, bridge_grants.revoked_step)
            """,
            (v3_pkey, sa_v3, sb_v3, now_ms, sid_actor, f"closed:{reason[:160]}", now_ms, rev_step),
        )
        con.execute(
            "INSERT INTO intercom_audit (event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
            ("LEASE_CLOSED", sid_actor, sid_peer, f"closed={cur.rowcount} reason={reason} rev_step={rev_step}", _now_iso(now)),
        )
        return {"ok": True, "pair_key": pkey, "closed_count": cur.rowcount or 0, "status": "CLOSED"}

    return _run_write_tx(db_path, _op)


def _is_forbidden_attachment_path(path_obj: Path) -> bool:
    """Fail-closed check blocking secrets, credentials, signing keys, and protected harness DBs."""
    name_low = path_obj.name.lower()
    full_low = str(path_obj).lower()
    if name_low in _FORBIDDEN_ATTACHMENT_BASENAMES:
        return True
    if name_low == ".env" or name_low.startswith(".env."):
        return True
    if path_obj.suffix.lower() in _FORBIDDEN_ATTACHMENT_EXTS:
        return True
    if any(sub in name_low for sub in _FORBIDDEN_ATTACHMENT_NAME_SUBSTRS):
        return True
    parts_low = {p.lower() for p in path_obj.parts}
    if parts_low & _FORBIDDEN_ATTACHMENT_SEGMENTS:
        return True
    if "/.docker/config.json" in full_low or full_low.startswith("/proc/") or full_low in ("/etc/shadow", "/etc/gshadow", "/etc/sudoers"):
        return True
    return False


def _sanitize_attachment_display_name(name: str) -> str:
    """Strip markdown link/header metacharacters and control chars to prevent link/prompt injection."""
    clean = re.sub(r"[\x00-\x1f\x7f\[\]()\\`<>]", "_", str(name or ""))
    clean = re.sub(r"\s+", " ", clean).strip().lstrip(".")
    return clean[:120] or "attachment.bin"


def _human_size(num_bytes: int) -> str:
    n = max(0, int(num_bytes))
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024.0:.1f} KB"
    return f"{n / (1024.0 * 1024.0):.2f} MB"


def _parse_attachments_json(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
        return [x for x in parsed if isinstance(x, dict)] if isinstance(parsed, list) else []
    except Exception:
        return []


def stage_intercom_attachments(
    attachments: list[str] | str | None,
    *,
    db_path: str | Path | None = None,
    validate_only: bool = False,
) -> tuple[bool, list[dict[str, Any]], str, str]:
    """Validate and content-address stage image/file attachments for cross-session Intercom messages.

    Two-pass atomic guarantee (zero partial-batch leaks, zero TOCTOU):
      - Pass 1 validates EVERY item (forbidden paths/DBs/-wal/-shm, existence, symlink targets,
        regular-file check, size ceiling) before writing a single byte to disk.
      - Pass 2 (skipped when `validate_only=True`) opens each file ONCE with `O_RDONLY | O_NONBLOCK`,
        verifies `stat.S_ISREG(os.fstat(fd).st_mode)` and size on the open FD, and streams bytes in a
        single pass into BOTH SHA-256 and a temp file before atomic `os.replace`.
    """
    if not attachments:
        return True, [], "", ""
    raw_list = [attachments] if isinstance(attachments, str) else list(attachments)
    cleaned = [str(x).strip() for x in raw_list if str(x or "").strip()]
    if not cleaned:
        return True, [], "", ""
    if len(cleaned) > MAX_ATTACHMENTS_PER_MESSAGE:
        return (
            False,
            [],
            "INTERCOM_ATTACHMENT_TOO_MANY",
            f"At most {MAX_ATTACHMENTS_PER_MESSAGE} attachments per message (got {len(cleaned)}).",
        )

    db_raw = resolve_db_path(db_path)
    db_resolved = db_raw.resolve()
    db_forbidden_raw = {str(db_raw), f"{db_raw}-wal", f"{db_raw}-shm"}
    db_forbidden_res = {db_resolved, Path(f"{db_resolved}-wal"), Path(f"{db_resolved}-shm")}
    stage_dir = db_resolved.parent / "intercom-attachments"

    # Pass 1: Validate every item completely BEFORE writing anything to disk
    validated: list[tuple[Path, Path]] = []
    seen_real: set[str] = set()
    for raw_p in cleaned:
        p = Path(raw_p).expanduser()
        if _is_forbidden_attachment_path(p) or str(p) in db_forbidden_raw:
            return (
                False,
                [],
                "INTERCOM_ATTACHMENT_FORBIDDEN",
                f"Refusing to attach sensitive/protected file: {_sanitize_attachment_display_name(p.name)}",
            )
        if not p.exists():
            return (
                False,
                [],
                "INTERCOM_ATTACHMENT_NOT_FOUND",
                f"Attachment does not exist: {raw_p}",
            )
        try:
            rp = p.resolve(strict=True)
            st = rp.stat()
        except OSError as exc:
            return (
                False,
                [],
                "INTERCOM_ATTACHMENT_NOT_FOUND",
                f"Cannot stat attachment '{raw_p}': {exc}",
            )
        if _is_forbidden_attachment_path(rp) or rp in db_forbidden_res:
            return (
                False,
                [],
                "INTERCOM_ATTACHMENT_FORBIDDEN",
                f"Refusing to attach sensitive/protected symlink target: {_sanitize_attachment_display_name(rp.name)}",
            )
        if not stat.S_ISREG(st.st_mode):
            return (
                False,
                [],
                "INTERCOM_ATTACHMENT_NOT_FOUND",
                f"Attachment is not a regular file: {raw_p}",
            )
        if st.st_size > MAX_ATTACHMENT_BYTES:
            return (
                False,
                [],
                "INTERCOM_ATTACHMENT_TOO_LARGE",
                f"Attachment '{_sanitize_attachment_display_name(p.name)}' exceeds {_human_size(MAX_ATTACHMENT_BYTES)} limit ({_human_size(st.st_size)}).",
            )
        rkey = str(rp)
        if rkey in seen_real:
            continue
        seen_real.add(rkey)
        validated.append((p, rp))

    if validate_only:
        return True, [], "", ""

    # Pass 2: Single-pass O_RDONLY | O_NONBLOCK + fstat + simultaneous SHA-256 & atomic staging
    stage_dir.mkdir(parents=True, exist_ok=True)
    staged: list[dict[str, Any]] = []
    open_flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)

    for p, rp in validated:
        display_name = _sanitize_attachment_display_name(p.name)
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", display_name).lstrip(".")[:80] or "attachment.bin"
        tmp_path = stage_dir / f".stage.{os.getpid()}.{uuid.uuid4().hex[:10]}.tmp"
        fd = -1
        try:
            fd = os.open(str(rp), open_flags)
            fst = os.fstat(fd)
            if not stat.S_ISREG(fst.st_mode):
                return (
                    False,
                    [],
                    "INTERCOM_ATTACHMENT_NOT_FOUND",
                    f"Attachment is not a regular file: {display_name}",
                )
            if fst.st_size > MAX_ATTACHMENT_BYTES:
                return (
                    False,
                    [],
                    "INTERCOM_ATTACHMENT_TOO_LARGE",
                    f"Attachment '{display_name}' exceeds {_human_size(MAX_ATTACHMENT_BYTES)} limit ({_human_size(fst.st_size)}).",
                )
            h = hashlib.sha256()
            bytes_written = 0
            with os.fdopen(fd, "rb") as src_fh:
                fd = -1  # Ownership transferred to src_fh
                with tmp_path.open("wb") as dst_fh:
                    while True:
                        buf = src_fh.read(65536)
                        if not buf:
                            break
                        bytes_written += len(buf)
                        if bytes_written > MAX_ATTACHMENT_BYTES:
                            return (
                                False,
                                [],
                                "INTERCOM_ATTACHMENT_TOO_LARGE",
                                f"Attachment '{display_name}' exceeded {_human_size(MAX_ATTACHMENT_BYTES)} while streaming.",
                            )
                        h.update(buf)
                        dst_fh.write(buf)
                    dst_fh.flush()
                    os.fsync(dst_fh.fileno())
            sha16 = h.hexdigest()[:16]
            staged_path = (stage_dir / f"{sha16}_{safe_name}").resolve()
            if staged_path.is_file() and staged_path.stat().st_size == bytes_written:
                tmp_path.unlink(missing_ok=True)
            else:
                os.replace(tmp_path, staged_path)
            tmp_path = None
        except OSError as exc:
            return (
                False,
                [],
                "INTERCOM_ATTACHMENT_STAGE_FAILED",
                f"Failed to stage attachment '{display_name}': {exc}",
            )
        finally:
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass

        ext_low = rp.suffix.lower()
        mime = _FALLBACK_MIME_BY_EXT.get(ext_low) or mimetypes.guess_type(rp.name)[0] or "application/octet-stream"
        is_image = ext_low in _IMAGE_EXTENSIONS or mime.startswith("image/")
        staged.append({
            "name": display_name,
            "original_path": str(p),
            "staged_path": str(staged_path),
            "mime": mime,
            "bytes": int(bytes_written),
            "sha16": sha16,
            "is_image": bool(is_image),
        })

    return True, staged, "", ""


def format_attachments_markdown(attachments: list[dict[str, Any]] | None) -> str:
    """Render staged image/file attachments as clean markdown inside native collapsible disclosures."""
    items = [a for a in (attachments or []) if isinstance(a, dict) and a.get("staged_path")]
    if not items:
        return ""
    lines = [f"**Attachments ({len(items)}):**"]
    for att in items:
        raw_name = str(att.get("name") or Path(str(att["staged_path"])).name)
        name = _sanitize_attachment_display_name(raw_name)
        staged_p = Path(str(att["staged_path"])).resolve()
        uri = staged_p.as_uri()
        mime = _sanitize_attachment_display_name(str(att.get("mime") or "application/octet-stream"))
        sz = _human_size(int(att.get("bytes") or 0))
        sha16 = re.sub(r"[^0-9a-fA-F]", "", str(att.get("sha16") or ""))[:16]
        is_img = bool(att.get("is_image"))
        if is_img:
            lines.append(f"![{name}]({uri})")
            lines.append(f"- Image: [{name}]({uri}) (`{mime}`, {sz}, sha16=`{sha16}`) — inspect via `read_file`")
        else:
            lines.append(f"- File: [{name}]({uri}) (`{mime}`, {sz}, sha16=`{sha16}`) — inspect via `read_file`")
    return "\n".join(lines)


def format_native_peer_message(
    *,
    from_label: str,
    from_session: str,
    to_label: str,
    to_session: str,
    lease_id: str,
    subject: str,
    body: str,
    remaining_sec: float,
    seq: int | None = None,
    sender_role: str = "parent_sender",
    recipient_role: str = "peer_recipient",
    attachments: list[dict[str, Any]] | None = None,
) -> str:
    mins = int(max(0.0, remaining_sec) // 60)
    secs = int(max(0.0, remaining_sec) % 60)
    seq_tag = f"seq=#{seq} | " if seq is not None else ""
    subj_line = f"Subject: {subject}\n\n" if subject else ""
    att_md = format_attachments_markdown(attachments)
    att_block = f"\n\n{att_md}" if att_md else ""
    return (
        f"[ANTIGRAVITY INTERCOM | {seq_tag}lease={lease_id} ({mins}m{secs:02d}s left)]\n"
        f"From: {from_label} ({from_session[:8]}) [{sender_role}] -> To: {to_label} ({to_session[:8]}) [{recipient_role}]\n"
        f"{subj_line}"
        f"{body}{att_block}\n\n"
        f"[Reply directly via native send_message(Recipient='{from_session}', Message='...') — wakes peer automatically.]"
    )


def send_message(
    from_session: str,
    to_session: str,
    body: str,
    *,
    subject: str = "",
    from_label: str = "",
    sender_role: str = "parent_sender",
    recipient_role: str = "peer_recipient",
    deliver_policy: str = "after_current_task",
    attachments: list[str] | None = None,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    sid_from = resolve_session_id(from_session, brain_dir=brain_dir)
    sid_to = resolve_session_id(to_session, brain_dir=brain_dir)
    pkey, _, _ = canonical_pair_key(sid_from, sid_to)
    clean_body = (body or "").strip()
    if not clean_body:
        return {"ok": False, "error": "INTERCOM_EMPTY_MESSAGE"}
    if len(clean_body) > MAX_BODY_CHARS:
        clean_body = clean_body[:MAX_BODY_CHARS] + "\n...[truncated at 4000c]"

    # Pass 1: validate attachments before checking DB or writing anything to disk
    att_ok, _, att_code, att_detail = stage_intercom_attachments(attachments, db_path=db_path, validate_only=True)
    if not att_ok:
        return {"ok": False, "code": att_code, "error": att_code, "detail": att_detail}

    now = _now_ts()
    iso = _now_iso(now)
    from_bdir = locate_session_brain_dir(sid_from, brain_dir)
    label = from_label or _infer_session_label(sid_from, from_bdir / sid_from / ".system_generated/logs/transcript.jsonl")

    # Pre-check OPEN lease & quota BEFORE staging attachment bytes to disk (zero pre-auth disk writes!)
    staged_attachments: list[dict[str, Any]] = []
    if attachments:
        con_chk = _connect(db_path)
        try:
            chk_row = con_chk.execute(
                """
                SELECT expires_at, message_count, max_messages
                FROM intercom_leases
                WHERE pair_key = ? AND status = 'OPEN'
                ORDER BY opened_at DESC LIMIT 1
                """,
                (pkey,),
            ).fetchone()
        finally:
            con_chk.close()
        lease_pre_ok = bool(chk_row and float(chk_row[0]) > now and int(chk_row[1]) < int(chk_row[2]))
        if lease_pre_ok:
            att_ok2, staged_attachments, att_code2, att_detail2 = stage_intercom_attachments(
                attachments, db_path=db_path, validate_only=False
            )
            if not att_ok2:
                return {"ok": False, "code": att_code2, "error": att_code2, "detail": att_detail2}
    att_json = json.dumps(staged_attachments, ensure_ascii=False)

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        _sweep_expired_in_tx(con, now)
        row = con.execute(
            """
            SELECT lease_id, expires_at, message_count, max_messages
            FROM intercom_leases
            WHERE pair_key = ? AND status = 'OPEN'
            ORDER BY opened_at DESC LIMIT 1
            """,
            (pkey,),
        ).fetchone()
        if not row:
            last = con.execute(
                "SELECT status, close_reason FROM intercom_leases WHERE pair_key = ? ORDER BY opened_at DESC LIMIT 1",
                (pkey,),
            ).fetchone()
            err = "INTERCOM_LEASE_EXPIRED" if (last and last[0] == "EXPIRED") else "INTERCOM_LEASE_REQUIRED"
            con.execute(
                "INSERT INTO intercom_audit (event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                ("SEND_REFUSED", sid_from, sid_to, err, iso),
            )
            return {
                "ok": False,
                "error": err,
                "detail": "No active user-gated intercom lease between these sessions (or 15-minute timer expired). Operator must re-authorize.",
            }
        lease_id, expires_at, msg_cnt, max_msgs = row
        if msg_cnt >= max_msgs:
            con.execute(
                "UPDATE intercom_leases SET status = 'QUOTA_CLOSED', closed_at = ?, close_reason = 'max_messages_reached' WHERE lease_id = ?",
                (now, lease_id),
            )
            return {
                "ok": False,
                "error": "INTERCOM_QUOTA_EXCEEDED",
                "detail": f"Lease {lease_id} hit safety cap ({max_msgs} messages / 15m).",
            }
        cur = con.execute(
            """
            INSERT INTO intercom_messages (
                lease_id, pair_key, from_session, to_session, from_label,
                sender_role, recipient_role, deliver_policy,
                subject, body, attachments_json, created_at, created_iso
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lease_id, pkey, sid_from, sid_to, label[:48],
                (sender_role or "parent_sender")[:32],
                (recipient_role or "peer_recipient")[:32],
                (deliver_policy or "after_current_task")[:32],
                (subject or "")[:120], clean_body, att_json, now, iso,
            ),
        )
        seq = cur.lastrowid
        con.execute(
            "UPDATE intercom_leases SET message_count = message_count + 1 WHERE lease_id = ?",
            (lease_id,),
        )
        return {
            "ok": True,
            "seq": seq,
            "lease_id": lease_id,
            "from_session": sid_from,
            "to_session": sid_to,
            "sender_role": sender_role,
            "recipient_role": recipient_role,
            "deliver_policy": deliver_policy,
            "attachments": staged_attachments,
            "remaining_sec": round(max(0.0, expires_at - now), 1),
            "messages_used": msg_cnt + 1,
            "max_messages": max_msgs,
            "created_iso": iso,
        }

    res = _run_write_tx(db_path, _op)
    if res.get("ok"):
        to_bdir = locate_session_brain_dir(sid_to, brain_dir)
        live = measure_session_liveness(sid_to, brain_dir=to_bdir)
        to_label = _infer_session_label(sid_to, to_bdir / sid_to / ".system_generated/logs/transcript.jsonl")
        native_msg = format_native_peer_message(
            from_label=label,
            from_session=sid_from,
            to_label=to_label,
            to_session=sid_to,
            lease_id=res["lease_id"],
            subject=(subject or "")[:120],
            body=clean_body,
            remaining_sec=res["remaining_sec"],
            seq=res["seq"],
            sender_role=sender_role,
            recipient_role=recipient_role,
            attachments=staged_attachments,
        )
        res["peer_liveness"] = live["liveness"]
        res["peer_last_activity_age_sec"] = live["last_activity_age_sec"]
        res["peer_latest_task_log"] = live["latest_task_log"]
        res["delivered_live"] = False
        res["transport"] = "NATIVE_SEND_MESSAGE_REQUIRED"
        res["native_send_message_args"] = {"Recipient": sid_to, "Message": native_msg}
        res["required_next_action"] = (
            f"SQLite audit logged seq=#{res['seq']} ONLY (passive mailbox cannot wake IDLE peer). "
            f"IMMEDIATELY call native send_message(Recipient='{sid_to}', Message=<native_send_message_args.Message>) "
            "to wake the peer session and deliver visibly in its chat stream."
        )
    return res


def read_messages(
    session_id: str,
    *,
    peer_session: str = "",
    since_seq: int = 0,
    unread_only: bool = False,
    mark_read: bool = True,
    limit: int = 20,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    sid = resolve_session_id(session_id, brain_dir=brain_dir)
    peer = resolve_session_id(peer_session, brain_dir=brain_dir) if peer_session else ""
    now = _now_ts()

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        _sweep_expired_in_tx(con, now)
        params: list[Any] = [int(since_seq)]
        where = ["seq > ?"]
        if peer:
            pkey, _, _ = canonical_pair_key(sid, peer)
            where.append("pair_key = ?")
            params.append(pkey)
        else:
            where.append("(to_session = ? OR from_session = ?)")
            params.extend([sid, sid])
        if unread_only:
            where.append("to_session = ? AND read_at IS NULL")
            params.append(sid)
        params.append(max(1, min(int(limit), 100)))
        rows = con.execute(
            f"""
            SELECT seq, lease_id, from_session, to_session, from_label,
                   sender_role, recipient_role, deliver_policy,
                   subject, body, attachments_json, created_iso, delivered_at, read_at
            FROM intercom_messages
            WHERE {' AND '.join(where)}
            ORDER BY seq ASC
            LIMIT ?
            """,
            params,
        ).fetchall()
        msgs = []
        to_mark = []
        for seq, lid, frm, to, flbl, srole, rrole, dpol, subj, body, att_json, ciso, deliv, r_at in rows:
            msgs.append({
                "seq": seq,
                "lease_id": lid,
                "from_session": frm,
                "to_session": to,
                "from_label": flbl,
                "sender_role": srole,
                "recipient_role": rrole,
                "deliver_policy": dpol,
                "subject": subj,
                "body": body,
                "attachments": _parse_attachments_json(att_json),
                "created_iso": ciso,
                "delivered": deliv is not None,
                "read": r_at is not None,
            })
            if mark_read and to == sid and r_at is None:
                to_mark.append(seq)
        if to_mark:
            placeholders = ",".join("?" for _ in to_mark)
            con.execute(
                f"UPDATE intercom_messages SET read_at = ?, delivered_at = COALESCE(delivered_at, ?) WHERE seq IN ({placeholders})",
                [now, now, *to_mark],
            )
        return {"ok": True, "session_id": sid, "count": len(msgs), "messages": msgs}

    return _run_write_tx(db_path, _op)


def wait_for_reply(
    session_id: str,
    peer_session: str,
    *,
    since_seq: int = 0,
    timeout_sec: float = 30.0,
    poll_interval_sec: float = 0.5,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    sid = resolve_session_id(session_id, brain_dir=brain_dir)
    peer = resolve_session_id(peer_session, brain_dir=brain_dir)
    pkey, _, _ = canonical_pair_key(sid, peer)
    deadline = _now_ts() + max(0.2, min(float(timeout_sec), 120.0))

    while True:
        now = _now_ts()
        con = _connect(db_path)
        try:
            lease = con.execute(
                "SELECT lease_id, status, expires_at FROM intercom_leases WHERE pair_key = ? AND status = 'OPEN' ORDER BY opened_at DESC LIMIT 1",
                (pkey,),
            ).fetchone()
            rows = con.execute(
                """
                SELECT seq FROM intercom_messages
                WHERE pair_key = ? AND from_session = ? AND to_session = ? AND seq > ?
                ORDER BY seq ASC LIMIT 1
                """,
                (pkey, peer, sid, int(since_seq)),
            ).fetchall()
        finally:
            con.close()

        if rows:
            res = read_messages(sid, peer_session=peer, since_seq=since_seq, mark_read=True, db_path=db_path, brain_dir=brain_dir)
            res["woke_reason"] = "reply_received"
            return res
        if not lease or lease[2] <= now:
            return {
                "ok": False,
                "woke_reason": "lease_expired_or_closed",
                "error": "INTERCOM_LEASE_EXPIRED",
                "messages": [],
            }
        if now >= deadline:
            return {
                "ok": True,
                "woke_reason": "timeout",
                "remaining_sec": round(max(0.0, lease[2] - now), 1),
                "messages": [],
            }
        time.sleep(max(0.05, min(poll_interval_sec, deadline - now)))


def get_status(
    session_id: str = "",
    *,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    sid = resolve_session_id(session_id, brain_dir=brain_dir) if session_id else ""
    now = _now_ts()

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        expired = _sweep_expired_in_tx(con, now)
        if sid:
            rows = con.execute(
                """
                SELECT lease_id, pair_key, session_a, session_b, opened_by, topic, status,
                       message_count, max_messages, expires_at, close_reason
                FROM intercom_leases
                WHERE session_a = ? OR session_b = ?
                ORDER BY opened_at DESC LIMIT 10
                """,
                (sid, sid),
            ).fetchall()
            unread = con.execute(
                "SELECT COUNT(*) FROM intercom_messages WHERE to_session = ? AND read_at IS NULL",
                (sid,),
            ).fetchone()[0]
        else:
            rows = con.execute(
                """
                SELECT lease_id, pair_key, session_a, session_b, opened_by, topic, status,
                       message_count, max_messages, expires_at, close_reason
                FROM intercom_leases
                ORDER BY opened_at DESC LIMIT 15
                """
            ).fetchall()
            unread = con.execute(
                "SELECT COUNT(*) FROM intercom_messages WHERE read_at IS NULL"
            ).fetchone()[0]

        leases = []
        for lid, pk, sa, sb, ob, top, st, mc, mm, exp, cr in rows:
            leases.append({
                "lease_id": lid,
                "pair_key": pk,
                "session_a": sa,
                "session_b": sb,
                "opened_by": ob,
                "topic": top,
                "status": st,
                "messages_used": mc,
                "max_messages": mm,
                "remaining_sec": round(max(0.0, exp - now), 1) if st == "OPEN" else 0.0,
                "expires_at_iso": _now_iso(exp),
                "close_reason": cr,
            })
        return {"ok": True, "expired_swept": expired, "unread_count": unread, "leases": leases}

    return _run_write_tx(db_path, _op)


def peek_undelivered_for_hook(
    session_id: str,
    *,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Read undelivered messages for `session_id` on OPEN leases WITHOUT burning delivered_at yet."""
    if not session_id:
        return []
    target = resolve_db_path(db_path)
    if not target.exists():
        return []
    now = _now_ts()

    con_ro = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=1.0)
    try:
        mcols = {r[1] for r in con_ro.execute("PRAGMA table_info(intercom_messages)").fetchall()}
        att_col = "m.attachments_json" if "attachments_json" in mcols else "'[]'"
        rows = con_ro.execute(
            f"""
            SELECT m.seq, m.lease_id, m.from_session, m.from_label,
                   m.sender_role, m.recipient_role, m.deliver_policy,
                   m.subject, m.body, {att_col}, m.created_iso, l.expires_at, l.topic
            FROM intercom_messages m
            JOIN intercom_leases l ON l.lease_id = m.lease_id
            WHERE m.to_session = ? AND m.delivered_at IS NULL
              AND l.status = 'OPEN' AND l.expires_at > ?
            ORDER BY m.seq ASC
            LIMIT 10
            """,
            (session_id, now),
        ).fetchall()
    except Exception:
        return []
    finally:
        con_ro.close()

    return [
        {
            "seq": r[0],
            "lease_id": r[1],
            "from_session": r[2],
            "from_label": r[3],
            "sender_role": r[4],
            "recipient_role": r[5],
            "deliver_policy": r[6],
            "subject": r[7],
            "body": r[8],
            "attachments": _parse_attachments_json(r[9]),
            "created_iso": r[10],
            "remaining_sec": round(max(0.0, r[11] - now), 1),
            "topic": r[12],
        }
        for r in rows
    ]


def ack_delivered_seqs(
    seqs: list[int],
    *,
    db_path: str | Path | None = None,
) -> int:
    """Commit delivered_at ONLY after hook payload formatting + serialization succeeds."""
    if not seqs:
        return 0
    now = _now_ts()

    def _op(con: sqlite3.Connection) -> int:
        placeholders = ",".join("?" for _ in seqs)
        cur = con.execute(
            f"UPDATE intercom_messages SET delivered_at = ? WHERE seq IN ({placeholders}) AND delivered_at IS NULL",
            [now, *seqs],
        )
        return cur.rowcount or 0

    return _run_write_tx(db_path, _op)


def mark_native_push_sent(
    from_session: str,
    to_session: str,
    *,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> int:
    """Called by PostToolUse(send_message): marks queued SQLite rows from->to as delivered via native push."""
    if not from_session or not to_session:
        return 0
    target = resolve_db_path(db_path)
    if not target.exists():
        return 0
    sid_from = resolve_session_id(from_session, brain_dir=brain_dir)
    sid_to = resolve_session_id(to_session, brain_dir=brain_dir)
    # IC3-D08: zero write-lock overhead on benign subagent send_message calls
    if not is_top_level_session(sid_to, brain_dir=brain_dir):
        return 0
    now = _now_ts()
    iso = _now_iso(now)

    def _op(con: sqlite3.Connection) -> int:
        cur = con.execute(
            """
            UPDATE intercom_messages
            SET delivered_at = COALESCE(delivered_at, ?)
            WHERE from_session = ? AND to_session = ? AND delivered_at IS NULL
            """,
            (now, sid_from, sid_to),
        )
        if (cur.rowcount or 0) > 0:
            con.execute(
                "INSERT INTO intercom_audit (event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                ("NATIVE_PUSH_ACK", sid_from, sid_to, f"acked={cur.rowcount}", iso),
            )
        return cur.rowcount or 0

    return _run_write_tx(db_path, _op)


def find_unpushed_recent_sends(
    from_session: str,
    *,
    window_sec: float = 180.0,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Fast-path check for PostInvocation: detects intercom_send writes that were NOT pushed via native send_message."""
    if not from_session:
        return []
    target = resolve_db_path(db_path)
    if not target.exists():
        return []
    now = _now_ts()
    cutoff = now - window_sec

    con_ro = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=1.0)
    try:
        mcols = {r[1] for r in con_ro.execute("PRAGMA table_info(intercom_messages)").fetchall()}
        att_col = "m.attachments_json" if "attachments_json" in mcols else "'[]'"
        rows = con_ro.execute(
            f"""
            SELECT m.seq, m.lease_id, m.to_session, m.from_label, m.subject, m.body, {att_col}, l.expires_at
            FROM intercom_messages m
            JOIN intercom_leases l ON l.lease_id = m.lease_id
            WHERE m.from_session = ? AND m.delivered_at IS NULL
              AND m.created_at >= ? AND l.status = 'OPEN' AND l.expires_at > ?
              AND NOT EXISTS (
                SELECT 1 FROM intercom_audit a
                WHERE a.event_type = 'NATIVE_PUSH_NUDGE'
                  AND a.actor_session = m.from_session
                  AND a.detail = ('seq=' || m.seq)
              )
            ORDER BY m.seq ASC
            LIMIT 5
            """,
            (from_session, cutoff, now),
        ).fetchall()
    except Exception:
        return []
    finally:
        con_ro.close()

    if not rows:
        return []

    seqs = [r[0] for r in rows]
    iso = _now_iso(now)

    def _record_nudge(con: sqlite3.Connection) -> None:
        for seq in seqs:
            con.execute(
                "INSERT INTO intercom_audit (event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                ("NATIVE_PUSH_NUDGE", from_session, rows[0][2], f"seq={seq}", iso),
            )

    _run_write_tx(db_path, _record_nudge)
    return [
        {
            "seq": r[0],
            "lease_id": r[1],
            "to_session": r[2],
            "from_label": r[3],
            "subject": r[4],
            "body": r[5],
            "attachments": _parse_attachments_json(r[6]),
            "remaining_sec": round(max(0.0, r[7] - now), 1),
        }
        for r in rows
    ]


def pop_undelivered_for_hook(
    session_id: str,
    *,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Fast-path PreInvocation/SessionStart delivery for `session_id` on OPEN leases (0 write locks when empty)."""
    msgs = peek_undelivered_for_hook(session_id, db_path=db_path)
    if not msgs:
        return []
    ack_delivered_seqs([m["seq"] for m in msgs], db_path=db_path)
    return msgs


_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
_NATIVE_MSG_RE = re.compile(
    r"\[Message\]\s+timestamp=(\S+)\s+sender=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\s+priority=\S+\s+content=([\s\S]+?)(?:\s*</SYSTEM_MESSAGE>)?\s*$",
    re.I,
)


def is_top_level_session(session_id: str, *, brain_dir: str | Path | None = None) -> bool:
    """Fast (<0.5ms) local check: top-level operator conversations begin with USER_INPUT; subagents do not."""
    sid = (session_id or "").strip()
    if not _UUID_RE.match(sid):
        return False
    for bdir in resolve_brain_dirs(brain_dir):
        for fname in ("transcript.jsonl", "transcript_full.jsonl"):
            tp = bdir / sid / ".system_generated" / "logs" / fname
            if tp.exists():
                try:
                    with tp.open("r", encoding="utf-8", errors="replace") as fh:
                        head = fh.read(65536)
                    if '"USER_INPUT"' in head:
                        return True
                except Exception:
                    pass
    return False


def get_subagent_parent_session(session_id: str, *, brain_dir: str | Path | None = None) -> str:
    """Return the parent conversation UUID if `session_id` is a subagent (host-written leading SYSTEM_MESSAGE)."""
    sid = (session_id or "").strip()
    if not _UUID_RE.match(sid) or is_top_level_session(sid, brain_dir=brain_dir):
        return ""
    for bdir in resolve_brain_dirs(brain_dir):
        for fname in ("transcript.jsonl", "transcript_full.jsonl"):
            tp = bdir / sid / ".system_generated" / "logs" / fname
            if tp.exists():
                try:
                    with tp.open("r", encoding="utf-8", errors="replace") as fh:
                        for _ in range(25):
                            line = fh.readline()
                            if not line:
                                break
                            obj = json.loads(line)
                            typ = str(obj.get("type") or "")
                            if typ in ("USER_INPUT", "PLANNER_RESPONSE"):
                                break
                            if typ == "SYSTEM_MESSAGE":
                                m = _NATIVE_MSG_RE.search(str(obj.get("content") or ""))
                                if m:
                                    return m.group(2).strip()
                except Exception:
                    pass
    return ""


def _body_hash(text: str) -> str:
    import hashlib
    norm = re.sub(r"\s+", " ", (text or "").strip())
    return hashlib.sha256(norm.encode("utf-8", errors="replace")).hexdigest()[:24]


def record_native_ui_card_pending(
    from_session: str,
    to_session: str,
    message_body: str,
    *,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> bool:
    """Called by sender PostToolUse(send_message): queues an uncollapsed inline UI card for a top-level peer."""
    frm = (from_session or "").strip()
    to = (to_session or "").strip()
    body = (message_body or "").strip()
    if not frm or not to or not body or frm == to:
        return False
    if not (is_top_level_session(frm, brain_dir=brain_dir) and is_top_level_session(to, brain_dir=brain_dir)):
        return False
    bdir = locate_session_brain_dir(frm, brain_dir)
    from_lbl = _infer_session_label(frm, bdir / frm / ".system_generated/logs/transcript.jsonl")
    bh = _body_hash(body)
    now = _now_ts()

    def _op(con: sqlite3.Connection) -> bool:
        cur = con.execute(
            """
            INSERT OR IGNORE INTO intercom_ui_cards
            (from_session, to_session, from_label, body_hash, body, source, created_at, rendered_at)
            VALUES (?, ?, ?, ?, ?, 'post_tool_use', ?, NULL)
            """,
            (frm, to, from_lbl, bh, body[:MAX_BODY_CHARS], now),
        )
        return (cur.rowcount or 0) > 0

    return _run_write_tx(db_path, _op)


def peek_pending_native_ui_cards(
    session_id: str,
    *,
    max_age_sec: float = 300.0,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Collects unrendered top-level peer messages for `session_id` from both SQLite queue and transcript tail."""
    sid = (session_id or "").strip()
    if not sid or not is_top_level_session(sid, brain_dir=brain_dir):
        return []
    now = _now_ts()
    cutoff = now - max_age_sec
    bdir = locate_session_brain_dir(sid, brain_dir)

    pending: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()
    target = resolve_db_path(db_path)
    if target.exists():
        con_ro = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=1.0)
        try:
            tbl = con_ro.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='intercom_ui_cards'"
            ).fetchone()
            if tbl:
                rows = con_ro.execute(
                    """
                    SELECT id, from_session, from_label, body_hash, body, created_at
                    FROM intercom_ui_cards
                    WHERE to_session = ? AND rendered_at IS NULL AND created_at >= ?
                    ORDER BY created_at ASC, id ASC
                    LIMIT 5
                    """,
                    (sid, cutoff),
                ).fetchall()
                for rid, frm, flbl, bh, body, cat in rows:
                    seen_keys.add((frm, bh))
                    pending.append({
                        "card_id": rid,
                        "from_session": frm,
                        "from_label": flbl or _infer_session_label(frm, bdir / frm / ".system_generated/logs/transcript.jsonl"),
                        "body_hash": bh,
                        "body": body,
                        "created_at": cat,
                    })
                done_rows = con_ro.execute(
                    """
                    SELECT from_session, body_hash
                    FROM intercom_ui_cards
                    WHERE to_session = ? AND rendered_at IS NOT NULL AND created_at >= ?
                    """,
                    (sid, cutoff - 600.0),
                ).fetchall()
                for frm, bh in done_rows:
                    seen_keys.add((frm, bh))
        except Exception:
            pass
        finally:
            con_ro.close()

    tp_full = bdir / sid / ".system_generated" / "logs" / "transcript_full.jsonl"
    tp = tp_full if tp_full.exists() else (bdir / sid / ".system_generated" / "logs" / "transcript.jsonl")
    if tp.exists():
        try:
            sz = tp.stat().st_size
            with tp.open("rb") as fh:
                if sz > 65536:
                    fh.seek(sz - 65536)
                    fh.readline()
                tail_lines = fh.read().decode("utf-8", errors="replace").splitlines()
            for ln in tail_lines[-20:]:
                if '"SYSTEM_MESSAGE"' not in ln or "[Message]" not in ln:
                    continue
                try:
                    obj = json.loads(ln)
                except Exception:
                    continue
                if obj.get("type") != "SYSTEM_MESSAGE" or obj.get("source") != "SYSTEM":
                    continue
                content = str(obj.get("content") or "")
                m = _NATIVE_MSG_RE.search(content)
                if not m:
                    continue
                ts_str, sender, body = m.group(1), m.group(2).strip(), m.group(3).strip()
                if sender == sid or not is_top_level_session(sender, brain_dir=brain_dir):
                    continue
                try:
                    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                    msg_ts = dt.timestamp()
                except Exception:
                    msg_ts = now
                if msg_ts < cutoff:
                    continue
                bh = _body_hash(body)
                if (sender, bh) in seen_keys:
                    continue
                seen_keys.add((sender, bh))
                pending.append({
                    "card_id": None,
                    "from_session": sender,
                    "from_label": _infer_session_label(sender, bdir / sender / ".system_generated/logs/transcript.jsonl"),
                    "body_hash": bh,
                    "body": body[:MAX_BODY_CHARS],
                    "created_at": msg_ts,
                })
        except Exception:
            pass

    return pending


def ack_rendered_native_ui_cards(
    session_id: str,
    cards: list[dict[str, Any]],
    *,
    db_path: str | Path | None = None,
) -> int:
    """Marks UI cards as rendered ONLY after hook JSON output succeeds."""
    if not session_id or not cards:
        return 0
    now = _now_ts()

    def _op(con: sqlite3.Connection) -> int:
        cnt = 0
        for c in cards:
            if c.get("card_id") is not None:
                cur = con.execute(
                    "UPDATE intercom_ui_cards SET rendered_at = ? WHERE id = ? AND rendered_at IS NULL",
                    (now, int(c["card_id"])),
                )
                cnt += cur.rowcount or 0
            else:
                cur = con.execute(
                    """
                    INSERT OR REPLACE INTO intercom_ui_cards
                    (from_session, to_session, from_label, body_hash, body, source, created_at, rendered_at)
                    VALUES (?, ?, ?, ?, ?, 'transcript_tail', ?, ?)
                    """,
                    (
                        c["from_session"],
                        session_id,
                        c.get("from_label", ""),
                        c["body_hash"],
                        c["body"],
                        float(c.get("created_at") or now),
                        now,
                    ),
                )
                cnt += cur.rowcount or 0
        return cnt

    return _run_write_tx(db_path, _op)


# ==============================================================================
# ACTIVE INTERCOM v3.0 — TWO-STATE FIREWALL, SELECTIVE 30% HYDRA, R11 HANDOVER,
# DUAL-PLANE TENCENTDB OFFLOAD & BUG-IC-01 COLD-SESSION AUTO-HYDRATION
# ==============================================================================


def _resolve_epoch_md_root(epoch_md_root: str | Path | None = None) -> Path:
    if epoch_md_root:
        return Path(epoch_md_root).expanduser()
    env_r = os.environ.get("AGY_EPOCH_MARKDOWN_ROOT", "").strip()
    if env_r:
        return Path(env_r).expanduser()
    state_dir = Path(os.environ.get("AGY_STATE_DIR", "~/.gemini/config/state")).expanduser()
    return state_dir / "epoch-markdown"


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.tmp.{os.getpid()}.{int(time.time() * 1000)}")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, target)


def _pair_key_v3(session_a: str, session_b: str) -> tuple[str, str, str]:
    a = session_a.strip()
    b = session_b.strip()
    if not a or not b or a == b:
        raise ValueError("Two distinct non-empty session IDs required")
    lo, hi = (a, b) if a < b else (b, a)
    return f"{lo}|{hi}", lo, hi


def classify_intercom_message(
    *,
    message_type: str = "",
    severity: str = "",
    subject: str = "",
    body: str = "",
) -> tuple[str, str]:
    """Selective 30% Hydra MessageLexicon + SeverityLexicon classifier."""
    mt = (message_type or "").strip().upper()
    if mt not in MESSAGE_TYPES:
        low = f"{subject} {body}".lower()
        if "handover" in low or "handoff" in low:
            mt = "HANDOVER_PACKAGE"
        elif "urgent" in low or "critical" in low or "abort" in low:
            mt = "URGENT_DIRECTIVE"
        elif "ack" in low:
            mt = "HANDOVER_ACK"
        elif "status" in low or "report" in low:
            mt = "STATUS_REPORT"
        else:
            mt = "TASK_ASSIGNMENT"
    sev = (severity or "").strip().upper()
    if sev not in SEVERITIES:
        sev = "CRITICAL" if mt == "URGENT_DIRECTIVE" else ("HIGH" if mt in ("HANDOVER_PACKAGE", "TASK_ASSIGNMENT") else "NORMAL")
    return mt, sev


def arm_bridge_grant_direct(
    session_a: str,
    session_b: str,
    *,
    granted_in: str,
    grant_evidence: str,
    paragon_prob: float,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    pkey, sa, sb = _pair_key_v3(session_a, session_b)
    now_ms = int(time.time() * 1000)

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        con.execute(
            """
            INSERT INTO bridge_grants(
                pair_key, session_a, session_b, armed_a, armed_b,
                granted_at_ms, granted_in, grant_evidence, paragon_prob,
                last_wake_a_ms, last_wake_b_ms, revoked_at_ms, revoked_step
            ) VALUES (?, ?, ?, 1, 1, ?, ?, ?, ?, NULL, NULL, NULL, NULL)
            ON CONFLICT(pair_key) DO UPDATE SET
                armed_a = 1,
                armed_b = 1,
                granted_at_ms = excluded.granted_at_ms,
                granted_in = excluded.granted_in,
                grant_evidence = excluded.grant_evidence,
                paragon_prob = excluded.paragon_prob,
                revoked_at_ms = NULL,
                revoked_step = NULL
            """,
            (pkey, sa, sb, now_ms, granted_in, grant_evidence[:400], float(paragon_prob)),
        )
        con.execute(
            "INSERT INTO intercom_audit(event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
            ("BRIDGE_GRANT_ARMED", session_a, session_b, f"pair={pkey} p={paragon_prob:.2f}", _now_iso()),
        )
        return {
            "ok": True,
            "code": "BRIDGE_GRANT_ARMED",
            "pair_key": pkey,
            "session_a": sa,
            "session_b": sb,
            "armed_a": 1,
            "armed_b": 1,
            "paragon_prob": float(paragon_prob),
        }

    return _run_write_tx(db_path, _op)


def revoke_bridge_grant(
    session_a: str,
    session_b: str,
    *,
    reason: str = "operator_revoked",
    revoked_step: int | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    pkey, sa, sb = _pair_key_v3(session_a, session_b)
    canon_pkey, _, _ = canonical_pair_key(session_a, session_b)
    now_ms = int(time.time() * 1000)
    now_s = _now_ts()

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        cur = con.execute(
            """
            INSERT INTO bridge_grants(
                pair_key, session_a, session_b, armed_a, armed_b,
                granted_at_ms, granted_in, grant_evidence, paragon_prob,
                last_wake_a_ms, last_wake_b_ms, revoked_at_ms, revoked_step
            ) VALUES (?, ?, ?, 0, 0, ?, ?, ?, 0.0, NULL, NULL, ?, ?)
            ON CONFLICT(pair_key) DO UPDATE SET
                armed_a = 0,
                armed_b = 0,
                revoked_at_ms = excluded.revoked_at_ms,
                revoked_step = COALESCE(excluded.revoked_step, bridge_grants.revoked_step)
            """,
            (pkey, sa, sb, now_ms, session_a, f"revoked:{reason[:160]}", now_ms, revoked_step),
        )
        # IC3-D03: close OPEN leases matching EITHER canonical ('lo::hi') OR v3 ('lo|hi') pair_key!
        con.execute(
            """
            UPDATE intercom_leases
            SET status = 'CLOSED', closed_at = ?, close_reason = ?
            WHERE pair_key IN (?, ?) AND status IN ('OPEN', 'DISARMED_BY_COMPACTION')
            """,
            (now_s, f"revoked:{reason[:120]}", canon_pkey, pkey),
        )
        con.execute(
            "INSERT INTO intercom_audit(event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
            ("BRIDGE_GRANT_REVOKED", session_a, session_b, f"pair={pkey} reason={reason} rev_step={revoked_step}", _now_iso()),
        )
        return {"ok": True, "code": "BRIDGE_GRANT_REVOKED", "pair_key": pkey, "updated": cur.rowcount or 0}

    return _run_write_tx(db_path, _op)


def list_armed_peers(session_id: str, *, db_path: str | Path | None = None) -> list[str]:
    """Fast (<1ms) RO lookup returning peers with an armed bridge_grant OR OPEN lease for `session_id`."""
    sid = (session_id or "").strip()
    if not sid:
        return []
    target = resolve_db_path(db_path)
    if not target.exists():
        return []
    con = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=1.0)
    peers: list[str] = []
    seen: set[str] = set()
    try:
        tbl_bg = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bridge_grants'").fetchone()
        if tbl_bg:
            rows = con.execute(
                """
                SELECT session_a, session_b, armed_a, armed_b
                FROM bridge_grants
                WHERE revoked_at_ms IS NULL AND ((session_a = ? AND armed_a = 1) OR (session_b = ? AND armed_b = 1))
                """,
                (sid, sid),
            ).fetchall()
            for sa, sb, aa, ab in rows:
                peer = sb if (sa == sid and int(aa) == 1) else (sa if (sb == sid and int(ab) == 1) else "")
                if peer and peer not in seen:
                    seen.add(peer)
                    peers.append(peer)
        # IC3-D04: also include peers with active OPEN v2.1 intercom_leases
        tbl_ls = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='intercom_leases'").fetchone()
        if tbl_ls:
            now_s = _now_ts()
            lrows = con.execute(
                """
                SELECT session_a, session_b
                FROM intercom_leases
                WHERE status = 'OPEN' AND expires_at > ? AND (session_a = ? OR session_b = ?)
                """,
                (now_s, sid, sid),
            ).fetchall()
            for sa, sb in lrows:
                peer = sb if sa == sid else sa
                if peer and peer not in seen:
                    seen.add(peer)
                    peers.append(peer)
        return peers
    except Exception:
        return []
    finally:
        con.close()


def _systemone_classify_peer_revocations(
    user_text: str,
    peer_entries: list[tuple[str, str]],
    *,
    timeout_sec: float = 2.0,
) -> tuple[dict[str, float], str]:
    """AUD-IC3-05: ONE batched :8090 noul pass scoring per-peer alias-aware revocation (0 intent regex!)."""
    url = (
        os.environ.get("PARAGON_SYSTEMONE_URL")
        or os.environ.get("AGY_SYSTEMONE_URL")
        or "http://127.0.0.1:8090/v1/systemone"
    )
    peer_lines = [f"- P{i}: id={sid[:8]} label={lbl!r}" for i, (sid, lbl) in enumerate(peer_entries)]
    questions: dict[str, dict[str, Any]] = {}
    for i, (sid, lbl) in enumerate(peer_entries):
        questions[f"Q_REV_{i}"] = {
            "type": "noul",
            "instructions": (
                f"Look ONLY at [NEW_USER_INPUT]. Is the human operator revoking, stopping, closing, or forbidding "
                f"cross-session messaging with peer '{lbl}' (id {sid[:8]}) — either by specifically naming/referencing "
                f"'{lbl}' ({sid[:8]}) OR by issuing a blanket ban stopping ALL cross-session intercom messaging?"
            ),
            "criteria": {
                "true": (
                    f"The operator stops, forbids, or revokes messaging '{lbl}' ({sid[:8]}) specifically, "
                    "OR issues a global ban revoking ALL cross-session intercom messaging."
                ),
                "false": (
                    f"The operator keeps working with '{lbl}', only stops a DIFFERENT named peer, "
                    "or gives ordinary local instructions without revoking intercom."
                ),
            },
        }
    payload = {
        "state": f"[NEW_USER_INPUT]\n{(user_text or '')[:2200]}\n\n[ARMED_PEERS]\n" + "\n".join(peer_lines),
        "model": os.environ.get("PARAGON_SYSTEMONE_MODEL") or "canon-gguf",
        "questions": questions,
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if resp.status != 200:
                return {}, f"HTTP_{resp.status}"
            parsed = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {}, f"{type(exc).__name__}"

    answers = parsed.get("answers")
    if not isinstance(answers, dict):
        return {}, "BAD_JSON"
    scores: dict[str, float] = {}
    for i, (sid, _lbl) in enumerate(peer_entries):
        ans = answers.get(f"Q_REV_{i}")
        if not isinstance(ans, dict):
            return {}, f"MISSING_ANSWER_Q_REV_{i}"
        probs = ans.get("probabilities")
        raw_noul = ans.get("noul")
        p_true: float | None = None
        if isinstance(raw_noul, (int, float)) and not isinstance(raw_noul, bool):
            p_true = float(raw_noul)
        elif isinstance(probs, dict):
            for k in ("true", "yes", "True", "YES"):
                if k in probs and isinstance(probs[k], (int, float)):
                    p_true = float(probs[k])
                    break
        elif raw_noul is True:
            p_true = 1.0
        elif raw_noul is False:
            p_true = 0.0
        if p_true is None or not math.isfinite(p_true):
            return {}, f"INVALID_PROB_Q_REV_{i}"
        scores[sid] = round(p_true, 4)
    return scores, "OK"


def sync_user_revocation_on_turn(
    session_id: str,
    *,
    transcript_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    timeout_sec: float = 4.5,
) -> dict[str, Any]:
    """AUD-IC3-05: Uncooperative USER_INPUT revocation on PreInvocation (0ms when 0 peers armed;
    single batched :8090 per-peer alias-aware pass; fail-closed disarm on :8090 outage!)."""
    peers = list_armed_peers(session_id, db_path=db_path)
    if not peers:
        return {"checked": False, "revoked": []}
    tp = (
        Path(transcript_path).expanduser()
        if transcript_path
        else (locate_session_brain_dir(session_id, brain_dir) / session_id / ".system_generated/logs/transcript.jsonl")
    )
    turns = _extract_recent_user_turns(tp, limit=1)
    if not turns:
        return {"checked": False, "revoked": []}
    turn_step, latest_txt = turns[-1]
    peer_entries: list[tuple[str, str]] = []
    for p in peers:
        pbdir = locate_session_brain_dir(p, brain_dir)
        plbl = _infer_session_label(p, pbdir / p / ".system_generated/logs/transcript.jsonl")
        peer_entries.append((p, plbl))

    scores, status = _systemone_classify_peer_revocations(latest_txt, peer_entries, timeout_sec=timeout_sec)
    if status != "OK":
        # AUD-IC3-05: Fail CLOSED on :8090 outage/timeout by disarming armed grants & leases (never fail-open!)
        dis = disarm_grants_on_compaction(session_id, db_path=db_path)
        def _log_deg(con: sqlite3.Connection) -> None:
            con.execute(
                "INSERT INTO intercom_audit(event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                (
                    "PARAGON_JUDGE_DEGRADED",
                    session_id,
                    "",
                    f"pre_invocation_sync status={status} fail_closed_disarmed={dis.get('disarmed', 0)}",
                    _now_iso(),
                ),
            )
        try:
            _run_write_tx(db_path, _log_deg)
        except Exception:
            pass
        return {
            "checked": True,
            "status": "PARAGON_JUDGE_DEGRADED",
            "degraded": True,
            "fail_closed_disarmed": int(dis.get("disarmed", 0)) + int(dis.get("leases_disarmed", 0)),
            "revoked": [],
        }

    to_revoke = [p for p in peers if scores.get(p, 0.0) >= INTERCOM_PARAGON_THRESHOLD]
    for peer in to_revoke:
        revoke_bridge_grant(
            session_id,
            peer,
            reason=f"pre_invocation_systemone_p_{scores.get(peer, 0.0):.2f}",
            revoked_step=turn_step,
            db_path=db_path,
        )
    max_p = max(scores.values(), default=0.0)
    return {
        "checked": True,
        "choice": "B_REVOKE_GRANT" if to_revoke else "C_LOCAL_NO_OP",
        "prob": max_p,
        "peer_scores": scores,
        "status": status,
        "revoked": to_revoke,
    }


def evaluate_and_arm_bridge_grant(
    from_session: str,
    to_session: str,
    user_text: str,
    *,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
    timeout_sec: float = 2.5,
) -> dict[str, Any]:
    """Classify operator turn via live :8090 target-scoped Q_INTERCOM_ARM_GRANT (threshold 0.72) and arm/revoke grant."""
    to_bdir = locate_session_brain_dir(to_session, brain_dir)
    to_lbl = _infer_session_label(to_session, to_bdir / to_session / ".system_generated/logs/transcript.jsonl")
    choice, prob, status = _systemone_classify_intercom_intent(
        user_text, timeout_sec=timeout_sec, target_id=to_session, target_label=to_lbl
    )
    if status != "OK":
        return {"ok": False, "code": "PARAGON_JUDGE_DEGRADED", "detail": status}
    if choice == "B_REVOKE_GRANT" and prob >= INTERCOM_PARAGON_THRESHOLD:
        res = revoke_bridge_grant(from_session, to_session, reason=f"systemone_p_{prob:.2f}", db_path=db_path)
        res["paragon_prob"] = prob
        return res
    if choice == "A_ARM_GRANT" and prob >= INTERCOM_PARAGON_THRESHOLD:
        return arm_bridge_grant_direct(
            from_session,
            to_session,
            granted_in=from_session,
            grant_evidence=user_text,
            paragon_prob=prob,
            db_path=db_path,
        )
    return {
        "ok": False,
        "code": "BRIDGE_GRANT_NO_OP",
        "choice": choice,
        "paragon_prob": prob,
    }


def disarm_grants_on_compaction(
    session_id: str,
    *,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
    disarmed_step: int | None = None,
) -> dict[str, Any]:
    """Compaction Disarm Law: clears armed_a / armed_b = 0, records disarmed_step, AND closes OPEN leases."""
    sid = (session_id or "").strip()
    if not sid:
        return {"ok": False, "disarmed": 0}
    now_s = _now_ts()
    eff_dis_step = disarmed_step
    if eff_dis_step is None:
        try:
            sbdir = locate_session_brain_dir(sid, brain_dir)
            turns = _extract_recent_user_turns(sbdir / sid / ".system_generated/logs/transcript.jsonl", limit=1)
            eff_dis_step = int(turns[-1][0]) if turns else 0
        except Exception:
            eff_dis_step = 0

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        cols_bg = {r[1] for r in con.execute("PRAGMA table_info(bridge_grants)").fetchall()}
        if "disarmed_step" not in cols_bg:
            try:
                con.execute("ALTER TABLE bridge_grants ADD COLUMN disarmed_step INTEGER DEFAULT NULL")
            except Exception:
                pass
        c1 = con.execute(
            "UPDATE bridge_grants SET armed_a = 0, disarmed_step = ? WHERE session_a = ? AND revoked_at_ms IS NULL",
            (eff_dis_step, sid),
        ).rowcount or 0
        c2 = con.execute(
            "UPDATE bridge_grants SET armed_b = 0, disarmed_step = ? WHERE session_b = ? AND revoked_at_ms IS NULL",
            (eff_dis_step, sid),
        ).rowcount or 0
        # IC3-D03: also disarm OPEN legacy leases so has_active_lease() cannot bypass compaction disarm!
        c3 = con.execute(
            """
            UPDATE intercom_leases
            SET status = 'DISARMED_BY_COMPACTION', closed_at = ?, close_reason = 'compaction_disarm'
            WHERE (session_a = ? OR session_b = ?) AND status = 'OPEN'
            """,
            (now_s, sid, sid),
        ).rowcount or 0
        if c1 + c2 + c3 > 0:
            con.execute(
                "INSERT INTO intercom_audit(event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                ("BRIDGE_COMPACTION_DISARM", sid, "", f"disarmed={c1 + c2} leases_disarmed={c3} step={eff_dis_step}", _now_iso()),
            )
        return {"ok": True, "session_id": sid, "disarmed": c1 + c2, "leases_disarmed": c3, "disarmed_step": eff_dis_step}

    return _run_write_tx(db_path, _op)


def rearm_on_inbound_wake(
    from_session: str,
    to_session: str,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Wake-on-Inbound Law: authorized peer waking `to_session` re-arms `to_session`'s side of the grant."""
    pkey, sa, sb = _pair_key_v3(from_session, to_session)
    now_ms = int(time.time() * 1000)

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        if to_session == sa:
            cur = con.execute(
                "UPDATE bridge_grants SET armed_a = 1, last_wake_a_ms = ? WHERE pair_key = ? AND revoked_at_ms IS NULL",
                (now_ms, pkey),
            )
        else:
            cur = con.execute(
                "UPDATE bridge_grants SET armed_b = 1, last_wake_b_ms = ? WHERE pair_key = ? AND revoked_at_ms IS NULL",
                (now_ms, pkey),
            )
        return {"ok": True, "pair_key": pkey, "rearmed": (cur.rowcount or 0) > 0}

    return _run_write_tx(db_path, _op)


def has_active_lease(
    session_a: str,
    session_b: str,
    *,
    db_path: str | Path | None = None,
) -> bool:
    """Return True iff an unexpired OPEN lease exists between session_a and session_b."""
    if not session_a or not session_b or session_a.strip() == session_b.strip():
        return False
    pair_key, _, _ = canonical_pair_key(session_a, session_b)
    con = _connect(db_path)
    try:
        row = con.execute(
            "SELECT 1 FROM intercom_leases WHERE pair_key = ? AND status = 'OPEN' AND expires_at > ? LIMIT 1",
            (pair_key, time.time()),
        ).fetchone()
        return row is not None
    finally:
        con.close()


def check_bridge_grant_armed(
    from_session: str,
    to_session: str,
    *,
    db_path: str | Path | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Check whether `from_session` has an active, armed, non-revoked pairwise bridge_grant to `to_session`."""
    pkey, sa, _sb = _pair_key_v3(from_session, to_session)
    con = _connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute("SELECT * FROM bridge_grants WHERE pair_key = ?", (pkey,)).fetchone()
        if not row:
            return False, "BRIDGE_GRANT_DENIED", None
        g = dict(row)
        if g.get("revoked_at_ms") is not None:
            return False, "BRIDGE_GRANT_DENIED", g
        sender_armed = int(g["armed_a"]) if from_session == sa else int(g["armed_b"])
        if sender_armed != 1:
            return False, "BRIDGE_DISARMED_BY_COMPACTION", g
        return True, "BRIDGE_GRANT_ARMED", g
    finally:
        con.close()


def get_language_server_boot_time_from_proc_stat() -> float | None:
    """BUG-IC-01: inspect /proc/<ls_pid>/stat boot epoch of running Antigravity language_server."""
    try:
        clk_tck = float(os.sysconf("SC_CLK_TCK"))
        btime = 0.0
        for line in Path("/proc/stat").read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("btime "):
                btime = float(line.split()[1])
                break
        if btime <= 0.0:
            return None
        latest_ls_start: float | None = None
        latest_cli_start: float | None = None
        for proc_dir in Path("/proc").iterdir():
            if not proc_dir.name.isdigit():
                continue
            try:
                raw_cmd = (proc_dir / "cmdline").read_bytes()
                if not raw_cmd:
                    continue
                argv0 = raw_cmd.split(b"\x00", 1)[0].decode("utf-8", errors="ignore")
                cmdline = raw_cmd.replace(b"\x00", b" ").decode("utf-8", errors="ignore")
                is_ls = "language_server" in cmdline
                is_cli = (
                    (not is_ls)
                    and (argv0.endswith("/agy") or argv0 == "agy" or "antigravity" in argv0.lower())
                    and "python" not in argv0.lower()
                )
                if not is_ls and not is_cli:
                    continue
                stat_raw = (proc_dir / "stat").read_text(encoding="utf-8", errors="ignore")
                rparen = stat_raw.rfind(")")
                if rparen < 0:
                    continue
                fields = stat_raw[rparen + 2 :].split()
                # Field 22 in /proc/[pid]/stat is index 19 after comm + state
                starttime_ticks = float(fields[19])
                proc_boot = btime + (starttime_ticks / clk_tck)
                if is_ls:
                    if latest_ls_start is None or proc_boot > latest_ls_start:
                        latest_ls_start = proc_boot
                elif is_cli:
                    if latest_cli_start is None or proc_boot > latest_cli_start:
                        latest_cli_start = proc_boot
            except Exception:
                continue
        return latest_ls_start if latest_ls_start is not None else latest_cli_start
    except Exception:
        return None


def _tdai_post_optional(path_suffix: str, body: dict[str, Any], timeout: float = 4.0) -> tuple[bool, dict[str, Any]]:
    """Best-effort live `:8420` REST call using ~/.gemini/config/tdai-identity.json without hard import coupling."""
    cfg_path = Path(os.environ.get("AGY_TDAI_IDENTITY_PATH", "~/.gemini/config/tdai-identity.json")).expanduser()
    if not cfg_path.is_file():
        return False, {"error": "tdai_identity_missing"}
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        key = Path(cfg["admin_key_file"]).expanduser().read_text(encoding="utf-8").strip()
        url = cfg["core"].rstrip("/") + path_suffix
        req = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
                "x-tdai-user-key": key,
                "x-tdai-service-id": cfg.get("service_id", "default"),
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            parsed = json.loads(resp.read().decode("utf-8", errors="replace"))
        return parsed.get("code") in (0, None), parsed
    except Exception as exc:
        return False, {"error": f"{type(exc).__name__}: {exc}"}


def _resolve_intercom_board_agent_id() -> tuple[str, str, str]:
    """Return (team_id, agent_id, user_id) for agt-intercom-board from domain cache or tdai-identity."""
    cfg_path = Path(os.environ.get("AGY_TDAI_IDENTITY_PATH", "~/.gemini/config/tdai-identity.json")).expanduser()
    team_id, agent_id, user_id = "", "", ""
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            team_id = str(cfg.get("team_id") or "")
            agent_id = str(cfg.get("agent_id") or "")
            user_id = str(cfg.get("user_id") or "")
        except Exception:
            pass
    cache_path = Path(os.environ.get("AGY_TDAI_DOMAIN_CACHE", "~/.gemini/config/state/tdai-domain-agents.json")).expanduser()
    if cache_path.is_file():
        try:
            c = json.loads(cache_path.read_text(encoding="utf-8"))
            agents = c.get("agents") if isinstance(c.get("agents"), dict) else {}
            if agents.get("agt-intercom-board"):
                agent_id = str(agents["agt-intercom-board"])
        except Exception:
            pass
    return team_id, agent_id, user_id


def compile_auto_handover_bundle(
    from_session: str,
    directive: str,
    *,
    subject: str = "",
    extra_payload: str = "",
    files: list[str] | None = None,
    staged_attachments: list[dict[str, Any]] | None = None,
    epoch_md_root: str | Path | None = None,
) -> dict[str, Any]:
    """R11 North Star Auto-Compiler: synthesizes live checkpoint, pins, files, staged attachments & graph pointers with zero manual prep."""
    md_root = _resolve_epoch_md_root(epoch_md_root)
    sess_dir = md_root / "sessions" / from_session
    ckpt_path = sess_dir / "checkpoint.md"
    pins_path = sess_dir / "decisions-and-pins.md"

    ckpt_text = ckpt_path.read_text(encoding="utf-8", errors="replace").strip() if ckpt_path.is_file() else ""
    pins_text = pins_path.read_text(encoding="utf-8", errors="replace").strip() if pins_path.is_file() else ""

    file_entries: list[str] = []
    for fp in (files or []):
        p = Path(fp).expanduser()
        if p.is_file():
            sha12 = hashlib.sha256(p.read_bytes()).hexdigest()[:12]
            file_entries.append(f"- `{p}` (sha256={sha12}, {p.stat().st_size}B)")
        elif fp.strip():
            file_entries.append(f"- `{fp.strip()}`")

    att_md = format_attachments_markdown(staged_attachments)

    team_id, board_agent_id, _ = _resolve_intercom_board_agent_id()
    sections = [
        f"# HYDRA AUTO-COMPILED HANDOVER PACKAGE",
        f"- **From Session:** `{from_session}`",
        f"- **Subject:** {subject or 'Direct Hydra Context Handoff'}",
        f"- **Compiled At:** `{_now_iso()}`",
        f"- **TencentDB Context Graph:** `team_id={team_id or 'default'}` | `board_agent_id={board_agent_id or 'agt-intercom-board'}`",
        "",
        "## 1. Active Directive",
        directive.strip() or "(see attached checkpoint and payload)",
    ]
    if extra_payload.strip():
        sections.extend(["", "## 2. Explicit Payload & Rulings", extra_payload.strip()])
    if file_entries:
        sections.extend(["", "## 3. Referenced Files & Checksums", *file_entries])
    if att_md:
        sections.extend(["", "## 3b. Staged Attachments", att_md])
    if pins_text:
        sections.extend(["", "## 4. Standing Decisions & Pins (`decisions-and-pins.md`)", pins_text[:8000]])
    if ckpt_text:
        sections.extend(["", "## 5. Originating Session Checkpoint (`checkpoint.md`)", ckpt_text[:12_000]])

    bundle_md = "\n".join(sections).strip() + "\n"
    return {
        "bundle_markdown": bundle_md,
        "byte_length": len(bundle_md.encode("utf-8")),
        "sha16": hashlib.sha256(bundle_md.encode("utf-8")).hexdigest()[:16],
        "included_checkpoint": bool(ckpt_text),
        "included_pins": bool(pins_text),
        "files_count": len(file_entries),
        "attachments_count": len(staged_attachments or []),
    }


def _record_evidence_triplet(
    con: sqlite3.Connection,
    *,
    pattern: str,
    state: str,
    evidence: dict[str, Any],
    actor_id: str,
) -> None:
    con.execute(
        "INSERT INTO evidence_triplets(pattern, state, evidence, actor_id, observed_at) VALUES (?, ?, ?, ?, ?)",
        (pattern, state, json.dumps(evidence, ensure_ascii=False), actor_id, _now_iso()),
    )


def execute_intercom_handover(
    from_session: str,
    to_sessions: list[str] | str,
    directive: str,
    *,
    subject: str = "",
    payload: str = "",
    files: list[str] | None = None,
    attachments: list[str] | None = None,
    auto_compile: bool = True,
    message_type: str = "HANDOVER_PACKAGE",
    severity: str = "HIGH",
    target_domain: str = "agt-intercom-board",
    operator_utterance: str = "",
    ls_boot_ts_override: float | None = None,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
    epoch_md_root: str | Path | None = None,
) -> dict[str, Any]:
    """Active Intercom v3.1 1 -> N Dual-Plane Handover Engine (R11 + BUG-IC-01 + Staged Attachments).

    Order of invariants (NEVER violated):
      0. Validate and content-address stage any `attachments` (fail closed on missing/forbidden files).
      1. Enforce pairwise bridge_grants (or same-turn :8090 Q_INTERCOM_ARM_GRANT arming on R11 utterance).
      2. Compile handover bundle (auto_compile=True harvests live checkpoint.md + pins + files + staged attachments + graph pointers).
      3. DUAL-PLANE COMMIT BEFORE WAKE:
           a. If >4000 chars: POST :8420/v2/offload/ingest -> tdai_offload_id
           b. Record handover-<job_id> KB card in agt-intercom-board (:8420)
           c. Atomically write target `epoch-markdown/sessions/<target>/handover-inbox.md`
           d. Insert SQLite `intercom_jobs` (with `attachments_json`) + `evidence_triplets`
      4. BUG-IC-01 Cold-Session Check (`target_transcript_mtime < ls_boot_ts`):
           Marks `cold_unloaded=1` and returns `COLD_SESSION_PENDING_HYDRATION` (auto-hydrated on SessionStart).
      5. Live Warm Wake:
           Re-arms recipient grant inbound, records audit card, returns exact `native_send_message_args` (including rendered attachments).
    """
    sid_from = resolve_session_id(from_session, brain_dir=brain_dir)
    raw_targets = [to_sessions] if isinstance(to_sessions, str) else list(to_sessions or [])
    targets = [resolve_session_id(t, brain_dir=brain_dir) for t in raw_targets if str(t).strip()]
    if not targets:
        return {"ok": False, "code": "INTERCOM_NO_TARGETS", "detail": "At least one target session is required"}

    # Pass 1: Validate attachments up front (zero disk writes!)
    att_ok, _, att_code, att_detail = stage_intercom_attachments(attachments, db_path=db_path, validate_only=True)
    if not att_ok:
        return {
            "ok": False,
            "code": att_code,
            "error": att_code,
            "detail": att_detail,
            "deliveries": [],
        }

    mtype, sev = classify_intercom_message(message_type=message_type, severity=severity, subject=subject, body=directive)
    md_root = _resolve_epoch_md_root(epoch_md_root)
    bdir = resolve_brain_dir(brain_dir)
    ls_boot_ts = ls_boot_ts_override if ls_boot_ts_override is not None else get_language_server_boot_time_from_proc_stat()
    from_bdir = locate_session_brain_dir(sid_from, brain_dir)
    from_lbl = _infer_session_label(sid_from, from_bdir / sid_from / ".system_generated/logs/transcript.jsonl")

    deliveries: list[dict[str, Any]] = []
    authorized_targets: list[str] = []
    any_denied = False

    # Authorize all targets BEFORE staging any attachment bytes to disk!
    for sid_to in targets:
        if sid_to == sid_from:
            any_denied = True
            deliveries.append({
                "ok": False,
                "to_session": sid_to,
                "status": "INTERCOM_SELF_SEND_REFUSED",
                "code": "INTERCOM_SELF_SEND_REFUSED",
                "detail": "Cannot hand over from a session to itself.",
            })
            continue
        allowed, gcode, _grow = check_bridge_grant_armed(sid_from, sid_to, db_path=db_path)
        if not allowed and gcode in ("BRIDGE_GRANT_DENIED", "BRIDGE_DISARMED_BY_COMPACTION"):
            # IC3-D02 + AUD-IC3-04 + IC3-C1-D05: NEVER trust model-supplied `operator_utterance` to self-arm,
            # NEVER re-arm on the same turn after explicit revocation/intercom_close (`turn_step <= revoked_step`),
            # AND after compaction disarm, ONLY re-arm when a genuinely NEW post-compaction USER_EXPLICIT turn arrives (`turn_step > disarmed_step`)!
            tp_from = from_bdir / sid_from / ".system_generated/logs/transcript.jsonl"
            turns = _extract_recent_user_turns(tp_from, limit=1)
            if turns:
                turn_step, auth_utter = turns[-1]
                rev_step = _grow.get("revoked_step") if isinstance(_grow, dict) else None
                rev_ms = _grow.get("revoked_at_ms") if isinstance(_grow, dict) else None
                dis_step = _grow.get("disarmed_step") if isinstance(_grow, dict) else None
                same_turn_revoked = rev_ms is not None and rev_step is not None and int(turn_step) <= int(rev_step)
                pre_compaction_turn = (
                    gcode == "BRIDGE_DISARMED_BY_COMPACTION"
                    and (dis_step is None or int(turn_step) <= int(dis_step))
                )
                if not same_turn_revoked and not pre_compaction_turn:
                    arm_res = evaluate_and_arm_bridge_grant(
                        sid_from, sid_to, auth_utter, db_path=db_path, brain_dir=brain_dir
                    )
                    if arm_res.get("ok") and arm_res.get("code") == "BRIDGE_GRANT_ARMED":
                        allowed, gcode = True, "BRIDGE_GRANT_ARMED"
                    elif arm_res.get("code") == "PARAGON_JUDGE_DEGRADED":
                        gcode = "PARAGON_JUDGE_DEGRADED"

        if not allowed:
            any_denied = True
            detail_msg = (
                "Sender side disarmed after compaction; re-authorize or await peer wake."
                if gcode == "BRIDGE_DISARMED_BY_COMPACTION"
                else (
                    "System One (:8090) unavailable/degraded; failing closed without arming bridge grant."
                    if gcode == "PARAGON_JUDGE_DEGRADED"
                    else "No armed bridge_grant for this pair; authoritative transcript USER_INPUT authorization required."
                )
            )
            deliveries.append({
                "ok": False,
                "to_session": sid_to,
                "status": gcode,
                "code": gcode,
                "detail": detail_msg,
            })
            continue
        authorized_targets.append(sid_to)

    if not authorized_targets:
        return {
            "ok": False,
            "from_session": sid_from,
            "auto_compiled": auto_compile,
            "bundle_bytes": 0,
            "bundle_sha16": "",
            "attachments": [],
            "targets_count": len(deliveries),
            "deliveries": deliveries,
        }

    # Pass 2: Stage attachments ONLY after >= 1 target is authorized!
    att_ok2, staged_attachments, att_code2, att_detail2 = stage_intercom_attachments(
        attachments, db_path=db_path, validate_only=False
    )
    if not att_ok2:
        return {
            "ok": False,
            "code": att_code2,
            "error": att_code2,
            "detail": att_detail2,
            "deliveries": deliveries,
        }
    att_json = json.dumps(staged_attachments, ensure_ascii=False)
    att_md = format_attachments_markdown(staged_attachments)

    if auto_compile:
        compiled = compile_auto_handover_bundle(
            sid_from,
            directive,
            subject=subject,
            extra_payload=payload,
            files=files,
            staged_attachments=staged_attachments,
            epoch_md_root=md_root,
        )
    else:
        raw_parts = [f"# HANDOVER: {subject or mtype}", directive, payload]
        if att_md:
            raw_parts.extend(["## Staged Attachments", att_md])
        raw_md = "\n\n".join(p for p in raw_parts if str(p or "").strip()).strip() + "\n"
        compiled = {
            "bundle_markdown": raw_md,
            "byte_length": len(raw_md.encode("utf-8")),
            "sha16": hashlib.sha256(raw_md.encode("utf-8")).hexdigest()[:16],
            "included_checkpoint": False,
            "included_pins": False,
            "files_count": len(files or []),
            "attachments_count": len(staged_attachments),
        }

    bundle_md = compiled["bundle_markdown"]

    for sid_to in authorized_targets:

        pkey, _sa, _sb = _pair_key_v3(sid_from, sid_to)
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        kb_card_id = f"handover-{job_id}"
        now_ms = int(time.time() * 1000)

        # Dual-plane commit (a): offload full bundle to live :8420 /v2/offload/ingest when > 4,000 chars
        tdai_offload_id: str | None = None
        tdai_status = "OK"
        tdai_error = ""
        if len(bundle_md) > 4000:
            offload_sid = re.sub(r"[^a-zA-Z0-9_.\-:]", "-", f"intercom-{job_id}")
            off_ok, off_resp = _tdai_post_optional(
                "/v2/offload/ingest",
                {
                    "session_id": offload_sid,
                    "tool_pairs": [
                        {
                            "tool_name": "intercom_handover",
                            "tool_call_id": job_id,
                            "params": {"from_session": sid_from, "to_session": sid_to, "kb_card_id": kb_card_id},
                            "result": bundle_md[:64_000],
                            "timestamp": _now_iso(),
                        }
                    ],
                },
                timeout=4.0,
            )
            if off_ok:
                tdai_offload_id = offload_sid
            else:
                tdai_status = "TDAI_OUTPUT_DEGRADED"
                tdai_error = str(off_resp.get("error") or "offload_failed")

        # Dual-plane commit (b): publish handover-<job_id> pointer card to agt-intercom-board on :8420
        team_id, board_agent_id, user_id = _resolve_intercom_board_agent_id()
        if team_id and board_agent_id and user_id:
            card_ok, card_resp = _tdai_post_optional(
                "/v3/conversation/add",
                {
                    "team_id": team_id,
                    "agent_id": board_agent_id,
                    "user_id": user_id,
                    "session_id": f"handover-board-{sid_to[:12]}",
                    "messages": [
                        {
                            "role": "assistant",
                            "content": (
                                f"[INTERCOM_HANDOVER_CARD id={kb_card_id} job={job_id} from={sid_from} to={sid_to} "
                                f"type={mtype} sev={sev} offload={tdai_offload_id or 'inline'} sha16={compiled['sha16']}]\n"
                                f"{bundle_md[:3500]}"
                            ),
                            "timestamp": _now_iso(),
                        }
                    ],
                },
                timeout=4.0,
            )
            if not card_ok:
                tdai_status = "TDAI_OUTPUT_DEGRADED"
                tdai_error = tdai_error or str(card_resp.get("error") or "board_card_failed")
        else:
            tdai_status = "TDAI_OUTPUT_DEGRADED"
            tdai_error = tdai_error or "tdai_identity_missing"

        # Dual-plane commit (c): IC3-D06 per-job archive + non-destructive append into `handover-inbox.md`
        inbox_dir = md_root / "sessions" / sid_to / "handover-inbox"
        job_inbox_path = inbox_dir / f"{job_id}.md"
        inbox_path = md_root / "sessions" / sid_to / "handover-inbox.md"
        inbox_entry = (
            f"<!-- INTERCOM_JOB job_id={job_id} kb_card={kb_card_id} offload={tdai_offload_id or 'inline'} "
            f"from={sid_from} type={mtype} sev={sev} sha16={compiled['sha16']} -->\n"
            f"{bundle_md}"
        )
        _atomic_write_text(job_inbox_path, inbox_entry)
        # Preserve any existing unread SPAWNED jobs in handover-inbox.md instead of overwriting them!
        existing_entries: list[str] = []
        if inbox_path.is_file():
            prev_txt = inbox_path.read_text(encoding="utf-8", errors="replace").strip()
            if prev_txt:
                existing_entries.append(prev_txt)
        existing_entries.append(inbox_entry.strip())
        _atomic_write_text(inbox_path, "\n\n---\n\n".join(existing_entries) + "\n")

        # BUG-IC-01 liveness check: compare target transcript mtime vs language_server boot time
        to_bdir = locate_session_brain_dir(sid_to, brain_dir)
        target_tp = to_bdir / sid_to / ".system_generated" / "logs" / "transcript.jsonl"
        target_mtime = target_tp.stat().st_mtime if target_tp.is_file() else 0.0
        cold_unloaded = 1 if (ls_boot_ts is not None and target_mtime < ls_boot_ts) else 0

        # Dual-plane commit (d): insert intercom_jobs + evidence_triplets in SQLite WAL
        def _commit_job(con: sqlite3.Connection) -> None:
            con.execute(
                """
                INSERT INTO intercom_jobs(
                    job_id, pair_key, from_session, to_session, target_domain,
                    message_type, severity, state, tdai_kb_card_id, tdai_offload_id,
                    attachments_json, read_at_ms, processed_at_ms, cold_unloaded, created_at_ms, updated_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'SPAWNED', ?, ?, ?, NULL, NULL, ?, ?, ?)
                """,
                (
                    job_id, pkey, sid_from, sid_to, target_domain,
                    mtype, sev, kb_card_id, tdai_offload_id,
                    att_json, cold_unloaded, now_ms, now_ms,
                ),
            )
            if tdai_status != "OK":
                con.execute(
                    "INSERT INTO intercom_audit(event_type, actor_session, peer_session, detail, created_iso) VALUES (?, ?, ?, ?, ?)",
                    ("TDAI_OUTPUT_DEGRADED", sid_from, sid_to, f"job={job_id} err={tdai_error[:160]}", _now_iso()),
                )
            _record_evidence_triplet(
                con,
                pattern="HANDOVER_COMMITTED",
                state="spawned",
                evidence={
                    "job_id": job_id,
                    "kb_card_id": kb_card_id,
                    "tdai_offload_id": tdai_offload_id,
                    "tdai_status": tdai_status,
                    "inbox_path": str(inbox_path),
                    "job_inbox_path": str(job_inbox_path),
                    "cold_unloaded": bool(cold_unloaded),
                    "attachments_count": len(staged_attachments),
                    "sha16": compiled["sha16"],
                },
                actor_id=sid_from,
            )

        _run_write_tx(db_path, _commit_job)

        if cold_unloaded:
            deliveries.append({
                "ok": True,
                "to_session": sid_to,
                "job_id": job_id,
                "status": "COLD_SESSION_PENDING_HYDRATION",
                "code": "COLD_SESSION_PENDING_HYDRATION",
                "cold_unloaded": True,
                "auto_hydrate_on_boot": True,
                "tdai_kb_card_id": kb_card_id,
                "tdai_offload_id": tdai_offload_id,
                "tdai_status": tdai_status,
                "tdai_error": tdai_error,
                "inbox_path": str(inbox_path),
                "job_inbox_path": str(job_inbox_path),
                "attachments": staged_attachments,
                "sha16": compiled["sha16"],
            })
            continue

        # Live warm peer: wake-on-inbound re-arm + native send_message args (clean collapsible disclosure + rendered attachments)
        rearm_on_inbound_wake(sid_from, sid_to, db_path=db_path)
        att_section = f"\n\n{att_md}" if att_md else ""
        concise_bubble = (
            f"[HYDRA HANDOVER | job={job_id} | type={mtype} | sev={sev} | from={from_lbl} ({sid_from[:8]})]\n"
            f"Subject: {subject or 'Hydra Context Handoff'}\n"
            f"Directive: {directive.strip()[:500]}\n"
            f"Hydrated Bundle: `{inbox_path}` | KB Card: `{kb_card_id}` | Offload: `{tdai_offload_id or 'inline'}`"
            f"{att_section}"
        )
        record_native_ui_card_pending(sid_from, sid_to, concise_bubble, db_path=db_path, brain_dir=brain_dir)
        deliveries.append({
            "ok": True,
            "to_session": sid_to,
            "job_id": job_id,
            "status": "READY_FOR_ACTIVE_WAKE",
            "code": "HANDOVER_DUAL_COMMITTED",
            "cold_unloaded": False,
            "tdai_kb_card_id": kb_card_id,
            "tdai_offload_id": tdai_offload_id,
            "tdai_status": tdai_status,
            "tdai_error": tdai_error,
            "inbox_path": str(inbox_path),
            "job_inbox_path": str(job_inbox_path),
            "attachments": staged_attachments,
            "sha16": compiled["sha16"],
            "native_send_message_args": {
                "Recipient": sid_to,
                "Message": concise_bubble,
            },
        })

    return {
        "ok": not any_denied and len(deliveries) > 0,
        "from_session": sid_from,
        "auto_compiled": auto_compile,
        "bundle_bytes": compiled["byte_length"],
        "bundle_sha16": compiled["sha16"],
        "attachments": staged_attachments,
        "targets_count": len(deliveries),
        "deliveries": deliveries,
    }


_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{12,64}$")


def intercom_ack(
    job_id: str,
    session_id: str,
    *,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Two-Stage Job Lifecycle Stage 1: verifies recipient ownership, records `read_at_ms`, SPAWNED -> CLAIMED."""
    now_ms = int(time.time() * 1000)
    actor = resolve_session_id(session_id, brain_dir=brain_dir) if (session_id or "").strip() else ""

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        row = con.execute("SELECT to_session, state FROM intercom_jobs WHERE job_id = ?", (job_id,)).fetchone()
        if not row:
            return {"ok": False, "code": "JOB_NOT_FOUND", "job_id": job_id}
        to_sid, cur_state = str(row[0]), str(row[1])
        # IC3-D05: only the assigned recipient (`to_session`) may acknowledge/claim a handover job!
        if not actor or actor != to_sid:
            return {
                "ok": False,
                "code": "INTERCOM_JOB_UNAUTHORIZED_ACTOR",
                "job_id": job_id,
                "detail": f"Only recipient {to_sid[:12]} may acknowledge job {job_id} (got {actor[:12] or 'empty'}).",
            }
        if cur_state == "VERIFIED_DONE":
            return {
                "ok": False,
                "code": "INVALID_STATE_TRANSITION",
                "job_id": job_id,
                "state": cur_state,
                "detail": "Cannot acknowledge a job already in terminal VERIFIED_DONE state.",
            }
        con.execute(
            """
            UPDATE intercom_jobs
            SET read_at_ms = COALESCE(read_at_ms, ?),
                state = CASE WHEN state = 'SPAWNED' THEN 'CLAIMED' ELSE state END,
                updated_at_ms = ?
            WHERE job_id = ?
            """,
            (now_ms, now_ms, job_id),
        )
        _record_evidence_triplet(
            con,
            pattern="HANDOVER_ACK",
            state="claimed",
            evidence={"job_id": job_id, "read_at_ms": now_ms},
            actor_id=actor,
        )
        return {"ok": True, "code": "INTERCOM_JOB_CLAIMED", "job_id": job_id, "read_at_ms": now_ms, "state": "CLAIMED"}

    return _run_write_tx(db_path, _op)


def intercom_report(
    job_id: str,
    session_id: str,
    state: str,
    summary: str = "",
    *,
    evidence_triplet: dict[str, Any] | None = None,
    db_path: str | Path | None = None,
    brain_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Two-Stage Job Lifecycle Stage 2 + Strict EvidenceWarhead (`EVIDENCE_DROP` on fake/unverified VERIFIED_DONE)."""
    target_state = (state or "").strip().upper()
    if target_state not in ("WORKING", "BLOCKED", "VERIFIED_DONE"):
        return {"ok": False, "code": "INVALID_JOB_STATE", "state": target_state}

    actor = resolve_session_id(session_id, brain_dir=brain_dir) if (session_id or "").strip() else ""
    now_ms = int(time.time() * 1000)

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        row = con.execute("SELECT to_session, state FROM intercom_jobs WHERE job_id = ?", (job_id,)).fetchone()
        if not row:
            return {"ok": False, "code": "JOB_NOT_FOUND", "job_id": job_id}
        to_sid, cur_state = str(row[0]), str(row[1])
        # IC3-D05: recipient ownership check + monotonic state transitions!
        if not actor or actor != to_sid:
            return {
                "ok": False,
                "code": "INTERCOM_JOB_UNAUTHORIZED_ACTOR",
                "job_id": job_id,
                "detail": f"Only recipient {to_sid[:12]} may report on job {job_id} (got {actor[:12] or 'empty'}).",
            }
        if cur_state == "VERIFIED_DONE":
            return {
                "ok": False,
                "code": "INVALID_STATE_TRANSITION",
                "job_id": job_id,
                "state": cur_state,
                "detail": "Terminal VERIFIED_DONE job cannot be overwritten.",
            }
        if target_state == "VERIFIED_DONE" and cur_state == "SPAWNED":
            return {
                "ok": False,
                "code": "INVALID_STATE_TRANSITION",
                "job_id": job_id,
                "state": cur_state,
                "detail": "Job must be acknowledged (CLAIMED/WORKING) via intercom_ack before VERIFIED_DONE.",
            }

        # EvidenceWarhead (IC3-D05 + AUD-IC3-03 hardened): strict int exit_code==0, real existing files,
        # AND sha16 MUST cryptographically match the real SHA-256 prefix of an evidence file (or combined bundle)!
        if target_state == "VERIFIED_DONE":
            ev = evidence_triplet if isinstance(evidence_triplet, dict) else {}
            files = ev.get("files")
            exit_code = ev.get("exit_code")
            sha16 = str(ev.get("sha16") or "").strip().lower()
            valid_exit = isinstance(exit_code, int) and not isinstance(exit_code, bool) and exit_code == 0
            valid_files = (
                isinstance(files, list)
                and len(files) > 0
                and all(isinstance(f, str) and f.strip() and Path(f).expanduser().is_file() for f in files)
            )
            valid_sha = False
            if valid_files and bool(_HEX_SHA_RE.fullmatch(sha16)):
                combined_h = hashlib.sha256()
                for f in sorted(str(Path(x).expanduser()) for x in files):
                    raw_b = Path(f).read_bytes()
                    file_hex = hashlib.sha256(raw_b).hexdigest()
                    combined_h.update(raw_b)
                    if file_hex.startswith(sha16):
                        valid_sha = True
                if combined_h.hexdigest().startswith(sha16):
                    valid_sha = True
            if not (valid_exit and valid_files and valid_sha):
                _record_evidence_triplet(
                    con,
                    pattern="EVIDENCE_DROP",
                    state="blocked",
                    evidence={
                        "job_id": job_id,
                        "reason": f"valid_exit={valid_exit} valid_files={valid_files} valid_sha={valid_sha}",
                        "provided": ev,
                    },
                    actor_id=actor,
                )
                return {
                    "ok": False,
                    "code": "EVIDENCE_DROP",
                    "job_id": job_id,
                    "detail": (
                        "EvidenceWarhead refused VERIFIED_DONE: requires real existing files, strict int exit_code==0 "
                        "(not bool), and sha16 matching the real SHA-256 prefix of an evidence file."
                    ),
                }

        proc_ms = now_ms if target_state in ("VERIFIED_DONE", "BLOCKED") else None
        con.execute(
            """
            UPDATE intercom_jobs
            SET state = ?,
                read_at_ms = COALESCE(read_at_ms, ?),
                processed_at_ms = COALESCE(?, processed_at_ms),
                updated_at_ms = ?
            WHERE job_id = ?
            """,
            (target_state, now_ms, proc_ms, now_ms, job_id),
        )
        _record_evidence_triplet(
            con,
            pattern="JOB_REPORTED",
            state=target_state.lower(),
            evidence={"job_id": job_id, "summary": summary[:500], "triplet": evidence_triplet or {}},
            actor_id=actor,
        )
        return {
            "ok": True,
            "code": "INTERCOM_JOB_REPORTED",
            "job_id": job_id,
            "state": target_state,
            "processed_at_ms": proc_ms,
        }

    return _run_write_tx(db_path, _op)


def intercom_board(session_id: str = "", *, limit: int = 30, db_path: str | Path | None = None) -> dict[str, Any]:
    """Fleet view across active intercom_jobs, bridge_grants, and recent evidence_triplets."""
    con = _connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        if session_id:
            jobs = [
                dict(r)
                for r in con.execute(
                    "SELECT * FROM intercom_jobs WHERE from_session = ? OR to_session = ? ORDER BY updated_at_ms DESC LIMIT ?",
                    (session_id, session_id, limit),
                ).fetchall()
            ]
            grants = [
                dict(r)
                for r in con.execute(
                    "SELECT * FROM bridge_grants WHERE session_a = ? OR session_b = ? ORDER BY granted_at_ms DESC LIMIT ?",
                    (session_id, session_id, limit),
                ).fetchall()
            ]
        else:
            jobs = [
                dict(r)
                for r in con.execute("SELECT * FROM intercom_jobs ORDER BY updated_at_ms DESC LIMIT ?", (limit,)).fetchall()
            ]
            grants = [
                dict(r)
                for r in con.execute("SELECT * FROM bridge_grants ORDER BY granted_at_ms DESC LIMIT ?", (limit,)).fetchall()
            ]
        triplets = [
            dict(r)
            for r in con.execute("SELECT * FROM evidence_triplets ORDER BY id DESC LIMIT 20").fetchall()
        ]
        for j in jobs:
            j["attachments"] = _parse_attachments_json(j.get("attachments_json"))
        return {
            "ok": True,
            "jobs_count": len(jobs),
            "grants_count": len(grants),
            "jobs": jobs,
            "bridge_grants": grants,
            "recent_triplets": triplets,
        }
    finally:
        con.close()


def mark_handover_jobs_read(
    job_ids: list[str],
    *,
    db_path: str | Path | None = None,
) -> int:
    """IC3-D06: Commit read_at_ms ONLY AFTER hook payload capping & JSON serialization succeed."""
    clean = [str(j).strip() for j in (job_ids or []) if str(j).strip()]
    if not clean:
        return 0
    now_ms = int(time.time() * 1000)

    def _mark(con_w: sqlite3.Connection) -> int:
        cnt = 0
        for jid in clean:
            cur = con_w.execute(
                "UPDATE intercom_jobs SET read_at_ms = COALESCE(read_at_ms, ?), cold_unloaded = 0, updated_at_ms = ? WHERE job_id = ?",
                (now_ms, now_ms, jid),
            )
            cnt += cur.rowcount or 0
        return cnt

    return _run_write_tx(db_path, _mark)


def collect_pending_handover_hydration(
    session_id: str,
    *,
    mark_read: bool = False,
    db_path: str | Path | None = None,
    epoch_md_root: str | Path | None = None,
) -> dict[str, Any]:
    """Pulls pending SPAWNED/cold_unloaded handover jobs + per-job inbox files for target session auto-hydration."""
    sid = (session_id or "").strip()
    if not sid:
        return {"has_handover": False, "jobs": [], "hydrated_text": ""}
    con = _connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = [
            dict(r)
            for r in con.execute(
                """
                SELECT * FROM intercom_jobs
                WHERE to_session = ? AND read_at_ms IS NULL AND state = 'SPAWNED'
                ORDER BY created_at_ms ASC LIMIT 5
                """,
                (sid,),
            ).fetchall()
        ]
    finally:
        con.close()

    if not rows:
        return {"has_handover": False, "jobs": [], "hydrated_text": ""}

    md_root = _resolve_epoch_md_root(epoch_md_root)
    inbox_dir = md_root / "sessions" / sid / "handover-inbox"
    inbox_path = md_root / "sessions" / sid / "handover-inbox.md"
    per_job_bodies: list[str] = []
    for r in rows:
        jp = inbox_dir / f"{r['job_id']}.md"
        if jp.is_file():
            txt = jp.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                per_job_bodies.append(txt)
    if per_job_bodies:
        inbox_body = "\n\n---\n\n".join(per_job_bodies)
    else:
        inbox_body = inbox_path.read_text(encoding="utf-8", errors="replace").strip() if inbox_path.is_file() else ""

    header_lines = [
        f"[AUTO_HANDOVER_HYDRATED_OK | recipient={sid[:8]} | pending_jobs={len(rows)}]",
    ]
    for r in rows:
        atts = _parse_attachments_json(r.get("attachments_json"))
        r["attachments"] = atts
        att_tag = f" | attachments={len(atts)}" if atts else ""
        header_lines.append(
            f"- job={r['job_id']} | from={r['from_session'][:8]} | type={r['message_type']} | "
            f"sev={r['severity']} | kb_card={r['tdai_kb_card_id']} | offload={r['tdai_offload_id'] or 'inline'} | "
            f"cold_recovered={bool(r['cold_unloaded'])}{att_tag}"
        )
    hydrated_text = "\n".join(header_lines) + "\n\n" + inbox_body

    if mark_read:
        mark_handover_jobs_read([r["job_id"] for r in rows], db_path=db_path)

    return {
        "has_handover": True,
        "jobs": rows,
        "inbox_path": str(inbox_path),
        "hydrated_text": hydrated_text,
    }


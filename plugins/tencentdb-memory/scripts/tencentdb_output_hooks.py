#!/usr/bin/env python3
"""tdai_output_hooks.py — Multi-Agent TencentDB MemoryCore Native TDAI Output Hooks (EpochSeal v6.0).

Clean architectural separation between Antigravity's 6 synchronous input hooks (<150ms, <=14,336B)
and TencentDB MemoryCore's server-side REST output hooks on VERIFIED LIVE `:8420` & `:8421` routes
(NEVER calling non-existent 404 `/v3/recall`!):
  - SessionStart:   `auto_recall_and_load_mmd()` -> POST `/v3/atomic/search`, `/v3/conversation/search`,
                    `/v3/scenario/ls`, `/v3/core/read`, `/v2/offload/query-mmd` (2.5s timeout -> TDAI_OUTPUT_DEGRADED)
                    + `drain_output_retry_wal()` bounded WAL replay.
  - PreInvocation:  `cache_clean_user_prompt()` (saves raw `originalUserText` in SQLite BEFORE any injection)
                    + `before_prompt_build_compact()` -> POST `/v2/offload/compact` when fill >= 70%
  - PostToolUse:    `after_tool_call_offload()` -> POST `/v2/offload/ingest` (`>8,192B` or `>=4` pairs; role='assistant')
  - PostInvocation: `mirror_scenario_delta()` -> POST `/v3/scenario/write` (`<=25,600B` MAX_SCENE_BYTES, hash-deduped)
  - Stop (Primary): `clean_swap_auto_capture()` -> strips ALL `<relevant-memories>` / `[SNAPCOMPACT WAKEUP]` /
                    `[EPOCH-PINS-REFRESH]` / `[INTERCOM MESSAGE RECEIVED]` echo wrappers (BUG-TDAI-02: 0 echo!)
                    before POST `/v3/conversation/add` (L0 -> L1 -> L2 -> L3)
  - /dream /distill & MCP: `prune_atomic_facts()` -> POST `/v3/atomic/delete`,
                    `publish_verified_skill()` -> POST `/v3/skill/create`
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tencentdb_client as tdai_client
import tencentdb_domain_router as domain_router
import tencentdb_session_agents as session_agents
from tencentdb_state_store import open_db, run_write_tx

MAX_SCENE_BYTES = 25_600
OFFLOAD_BYTE_THRESHOLD = 8_192
OFFLOAD_PAIR_THRESHOLD = 4
SAFE_SESSION_ID_RE = re.compile(r"[^a-zA-Z0-9_.\-:]")
RETRY_WAL_MAX_ROWS = 100

# Deterministic echo-stripping patterns (BUG-TDAI-02: zero self-reinforcing recall->capture pollution)
_ECHO_BLOCK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"<relevant-memories>[\s\S]*?</relevant-memories>", re.IGNORECASE),
    re.compile(r"<SYSTEM_MESSAGE>[\s\S]*?</SYSTEM_MESSAGE>", re.IGNORECASE),
    re.compile(r"\[SNAPCOMPACT WAKEUP[^\]]*\][\s\S]*?(?=\n\n[^\[]|\Z)", re.IGNORECASE),
    re.compile(r"\[EPOCH-PINS-REFRESH[^\]]*\][\s\S]*?(?=\n\n[^\[]|\Z)", re.IGNORECASE),
    re.compile(r"\[WORKING-MEMORY CADENCE FLOOR[^\]]*\][\s\S]*?(?=\n\n[^\[]|\Z)", re.IGNORECASE),
    re.compile(r"\[PRE-COMPACTION SNAPFLUSH[^\]]*\][\s\S]*?(?=\n\n[^\[]|\Z)", re.IGNORECASE),
    re.compile(r"\[INTERCOM MESSAGE RECEIVED[^\]]*\][\s\S]*?(?=\n\n[^\[]|\Z)", re.IGNORECASE),
)

ECHO_SENTINEL_TOKENS = (
    "<relevant-memories>",
    "</relevant-memories>",
    "[SNAPCOMPACT WAKEUP",
    "[EPOCH-PINS-REFRESH",
    "[PRE-COMPACTION SNAPFLUSH",
    "[WORKING-MEMORY CADENCE FLOOR",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def sanitize_offload_session_id(session_id: str) -> str:
    """Enforce MemoryCore offload SafeSessionId schema (`^[a-zA-Z0-9_.-:]+$`, max 500)."""
    cleaned = SAFE_SESSION_ID_RE.sub("-", (session_id or "session-default").strip())
    return (cleaned or "session-default")[:480]


def _ensure_output_tables(con: sqlite3.Connection) -> None:
    con.executescript(
        """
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


def _log_degraded_retry(conv_id: str, endpoint: str, payload: dict[str, Any], err: str, db_path: Path | None = None) -> None:
    try:
        def _op(con: sqlite3.Connection) -> None:
            _ensure_output_tables(con)
            con.execute(
                "INSERT INTO tdai_output_retry_wal(conv_id, endpoint, payload_json, error, created_at) VALUES (?, ?, ?, ?, ?)",
                (conv_id, endpoint, json.dumps(payload, ensure_ascii=False)[:16_000], str(err)[:400], time.time()),
            )
            con.execute(
                "DELETE FROM tdai_output_retry_wal WHERE id NOT IN ("
                "SELECT id FROM tdai_output_retry_wal ORDER BY id DESC LIMIT ?)",
                (RETRY_WAL_MAX_ROWS,),
            )
        run_write_tx(_op, db_path=db_path)
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_output_hooks] _log_degraded_retry: {type(_exc).__name__}: {_exc}\n")


def drain_output_retry_wal(
    *,
    max_items: int = 5,
    max_age_sec: float = 86_400.0,
    timeout: float = 2.0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Bounded consumer for `tdai_output_retry_wal`: replays valid queued REST writes and prunes expired rows."""
    now = time.time()
    cutoff = now - max_age_sec
    con = open_db(db_path)
    _ensure_output_tables(con)
    try:
        rows = con.execute(
            "SELECT id, endpoint, payload_json, created_at FROM tdai_output_retry_wal ORDER BY id ASC LIMIT ?",
            (max(1, min(int(max_items), 25)),),
        ).fetchall()
    finally:
        con.close()

    replayed = 0
    expired = 0
    failed = 0
    delete_ids: list[int] = []
    _REPLAYABLE_WRITE_ENDPOINTS = frozenset({
        "/v3/conversation/add",
        "/v3/scenario/write",
        "/v2/offload/ingest",
        "/v2/offload/compact",
    })
    for rid, endpoint, payload_json, created_at in rows:
        if float(created_at or 0.0) < cutoff:
            delete_ids.append(int(rid))
            expired += 1
            continue
        ep = str(endpoint or "").strip()
        if ep not in _REPLAYABLE_WRITE_ENDPOINTS:
            # Read-only degraded entries (e.g. historical /v3/atomic/search) should be dropped cleanly
            delete_ids.append(int(rid))
            expired += 1
            continue
        try:
            body = json.loads(str(payload_json or "{}"))
            if not isinstance(body, dict) or not body:
                delete_ids.append(int(rid))
                expired += 1
                continue
            tdai_client._post(ep, body, timeout=timeout)
            delete_ids.append(int(rid))
            replayed += 1
        except Exception as _exc:
            failed += 1
            sys.stderr.write(f"[tencentdb_output_hooks] drain_output_retry_wal id={rid}: {type(_exc).__name__}: {_exc}\n")

    if delete_ids:
        def _del(c: sqlite3.Connection) -> None:
            placeholders = ",".join("?" for _ in delete_ids)
            c.execute(f"DELETE FROM tdai_output_retry_wal WHERE id IN ({placeholders})", delete_ids)
        run_write_tx(_del, db_path=db_path)
    return {"replayed": replayed, "expired": expired, "failed": failed}


def strip_echo_wrappers(text: str) -> str:
    """Deterministically strip injected wakeup/recall/system wrappers prior to auto-capture (BUG-TDAI-02)."""
    cleaned = str(text or "")
    for pat in _ECHO_BLOCK_PATTERNS:
        cleaned = pat.sub("", cleaned)
    lines = []
    for ln in cleaned.splitlines():
        if any(tok in ln for tok in ECHO_SENTINEL_TOKENS):
            continue
        lines.append(ln)
    return "\n".join(lines).strip()


def has_echo_pollution(text: str) -> bool:
    s = str(text or "")
    return any(tok in s for tok in ECHO_SENTINEL_TOKENS)


def cache_clean_user_prompt(conv_id: str, raw_user_text: str, *, db_path: Path | None = None) -> str:
    """PreInvocation hook: cache raw operator prompt BEFORE any recall/wakeup injection."""
    clean = strip_echo_wrappers(raw_user_text)
    if not conv_id or not clean:
        return ""
    sha16 = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:16]
    _init_con = open_db(db_path)
    try:
        _ensure_output_tables(_init_con)
    finally:
        _init_con.close()

    def _op(con: sqlite3.Connection) -> None:
        con.execute(
            """
            INSERT INTO tdai_clean_prompt_cache(conv_id, raw_user_text, sha16, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(conv_id) DO UPDATE SET
              raw_user_text = excluded.raw_user_text,
              sha16 = excluded.sha16,
              updated_at = excluded.updated_at
            """,
            (conv_id, clean[:12_000], sha16, time.time()),
        )

    run_write_tx(_op, db_path=db_path)
    return clean


def get_cached_clean_user_prompt(conv_id: str, *, db_path: Path | None = None) -> str:
    con = open_db(db_path)
    _ensure_output_tables(con)
    try:
        row = con.execute(
            "SELECT raw_user_text FROM tdai_clean_prompt_cache WHERE conv_id = ?",
            (conv_id,),
        ).fetchone()
        return str(row[0]) if row else ""
    finally:
        con.close()


def _domain_identity(
    domain_slug: str,
    timeout: float = 2.5,
    *,
    session_id: str = "",
    use_vault: bool = False,
) -> tuple[dict[str, str], dict[str, Any]]:
    cfg = tdai_client.load_config()
    team_id = cfg["team_id"]
    user_id = cfg["user_id"]
    vault_id = str(cfg.get("shared_vault_agent_id") or cfg.get("agent_id") or session_agents.TEAM_SHARED_VAULT_AGENT_ID)
    if use_vault or not (session_id or "").strip():
        prov = {"ok": True, "team_id": team_id, "agent_id": vault_id, "user_id": user_id, "agent_name": session_agents.TEAM_SHARED_VAULT_NAME}
    else:
        cfg_with_key = {**cfg, "_auth_key": tdai_client._key(cfg)}
        res = session_agents.resolve_agy_session_agent(cfg_with_key, session_id=session_id, workspace=domain_slug)
        aid = str(res.get("agent_id") or vault_id)
        prov = {"ok": bool(aid), "team_id": team_id, "agent_id": aid, "user_id": user_id, "agent_name": res.get("agent_name", "")}
    ident = {
        "team_id": prov["team_id"],
        "agent_id": prov["agent_id"],
        "user_id": prov["user_id"],
    }
    return ident, prov


def auto_recall_and_load_mmd(
    conv_id: str,
    domain_slug: str,
    query: str,
    *,
    limit: int = 6,
    timeout: float = 2.5,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """SessionStart TDAI output hook using verified live `:8420` routes (NEVER 404 `/v3/recall`)."""
    ident, prov = _domain_identity(domain_slug, timeout=timeout, session_id=conv_id)
    safe_sid = sanitize_offload_session_id(conv_id)
    q = (query or domain_slug or "active project context").strip()[:400]

    result: dict[str, Any] = {
        "ok": True,
        "code": "TDAI_AUTO_RECALL_OK",
        "domain_slug": domain_slug,
        "agent_id": ident["agent_id"],
        "l0": [],
        "l1": [],
        "l2": [],
        "l3": {},
        "mmd": None,
        "errors": [],
    }
    if not prov.get("ok"):
        result["ok"] = False
        result["code"] = "TDAI_OUTPUT_DEGRADED"
        err_s = str(prov.get("error", "agent_resolve_failed"))
        result["errors"].append(err_s)
        return result

    try:
        r_l1 = tdai_client._post("/v3/atomic/search", {**ident, "query": q, "limit": limit}, timeout=timeout)
        result["l1"] = (r_l1.get("data") or {}).get("items") or []
    except Exception as exc:
        result["errors"].append(f"l1:{exc}")

    try:
        r_l0 = tdai_client._post("/v3/conversation/search", {**ident, "query": q, "limit": limit}, timeout=timeout)
        result["l0"] = (r_l0.get("data") or {}).get("messages") or []
    except Exception as exc:
        result["errors"].append(f"l0:{exc}")

    try:
        r_l2 = tdai_client._post("/v3/scenario/ls", ident, timeout=timeout)
        raw_l2 = (r_l2.get("data") or {}).get("entries") or []
        result["l2"] = [
            e for e in raw_l2 if isinstance(e, dict) and not str(e.get("path") or "").lstrip("/").startswith(".archive")
        ][:limit]
    except Exception as exc:
        result["errors"].append(f"l2:{exc}")

    try:
        r_l3 = tdai_client._post("/v3/core/read", ident, timeout=timeout)
        result["l3"] = r_l3.get("data") or {}
    except Exception as exc:
        result["errors"].append(f"l3:{exc}")

    try:
        r_mmd = tdai_client._post("/v2/offload/query-mmd", {"session_id": safe_sid, "limit": 5}, timeout=timeout)
        result["mmd"] = r_mmd.get("data")
    except Exception as exc:
        result["errors"].append(f"mmd:{exc}")

    if result["errors"] and not (result["l1"] or result["l0"] or result["l2"] or result["mmd"]):
        result["ok"] = False
        result["code"] = "TDAI_OUTPUT_DEGRADED"

    return result


def after_tool_call_offload(
    conv_id: str,
    domain_slug: str,
    tool_name: str,
    output_text: str,
    *,
    params: dict[str, Any] | None = None,
    pending_pairs: int = 1,
    force: bool = False,
    timeout: float = 4.0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """PostToolUse TDAI output hook: fires POST `:8420/v2/offload/ingest` when output > 8KB or >= 4 pairs."""
    raw = tdai_client.redact(str(output_text or ""))
    byte_len = len(raw.encode("utf-8"))
    if not force and byte_len <= OFFLOAD_BYTE_THRESHOLD and pending_pairs < OFFLOAD_PAIR_THRESHOLD:
        return {"ok": True, "skipped": True, "reason": "BELOW_OFFLOAD_THRESHOLD", "bytes": byte_len}

    safe_sid = sanitize_offload_session_id(conv_id)
    call_id = f"tc-{uuid.uuid4().hex[:12]}"
    body = {
        "session_id": safe_sid,
        "tool_pairs": [
            {
                "tool_name": str(tool_name or "tool"),
                "tool_call_id": call_id,
                "params": params or {"domain_slug": domain_slug},
                "result": raw[:64_000],
                "timestamp": _now_iso(),
            }
        ],
    }
    try:
        resp = tdai_client._post("/v2/offload/ingest", body, timeout=timeout)
        return {
            "ok": True,
            "code": "TDAI_OFFLOAD_INGESTED",
            "session_id": safe_sid,
            "tool_call_id": call_id,
            "bytes": byte_len,
            "data": resp.get("data") or {},
        }
    except Exception as exc:
        _log_degraded_retry(conv_id, "/v2/offload/ingest", body, str(exc), db_path=db_path)
        return {
            "ok": False,
            "code": "TDAI_OUTPUT_DEGRADED",
            "session_id": safe_sid,
            "tool_call_id": call_id,
            "error": str(exc)[:300],
        }


def before_prompt_build_compact(
    conv_id: str,
    messages: list[dict[str, Any]],
    *,
    fill_ratio: float = 0.75,
    timeout: float = 4.0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """PreInvocation / PostInvocation offload compaction hook (`POST :8420/v2/offload/compact`)."""
    if fill_ratio < 0.70 or not messages:
        return {"ok": True, "skipped": True, "reason": "BELOW_COMPACT_THRESHOLD"}
    safe_sid = sanitize_offload_session_id(conv_id)
    sanitized_msgs = [
        {"role": str(m.get("role") or "assistant"), "content": tdai_client.redact(str(m.get("content") or ""))[:16_000]}
        for m in messages
        if str(m.get("content") or "").strip()
    ]
    if not sanitized_msgs:
        return {"ok": True, "skipped": True, "reason": "NO_COMPACTABLE_MESSAGES"}
    body = {
        "session_id": safe_sid,
        "messages": sanitized_msgs,
        "ratio": max(0.0, min(2.0, float(fill_ratio))),
    }
    try:
        resp = tdai_client._post("/v2/offload/compact", body, timeout=timeout)
        return {"ok": True, "code": "TDAI_OFFLOAD_COMPACTED", "data": resp.get("data") or {}}
    except Exception as exc:
        _log_degraded_retry(conv_id, "/v2/offload/compact", body, str(exc), db_path=db_path)
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": str(exc)[:300]}


def mirror_scenario_delta(
    conv_id: str,
    domain_slug: str,
    scene_path: str,
    markdown: str,
    *,
    timeout: float = 4.0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """PostInvocation L2 Scenario Sync (`<= 25,600B` MAX_SCENE_BYTES, content-hash deduped).

    Updates existing L2 scenarios via `/v3/scenario/write`. When `rel_path` does not exist yet on
    MemoryCore (whose `/v3/scenario/write` is update-only), seeds AT MOST ONCE per distinct content
    hash via `/v3/conversation/add` (role=assistant) so identical working surfaces NEVER spam L0.
    """
    ident, prov = _domain_identity(domain_slug, timeout=timeout, session_id=conv_id)
    if not prov.get("ok"):
        err_s = str(prov.get("error", "agent_resolve_failed"))
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": err_s}
    clean_md = tdai_client.redact(str(markdown or "")).strip()
    if not clean_md:
        return {"ok": True, "skipped": True, "reason": "EMPTY_SCENARIO"}
    encoded = clean_md.encode("utf-8")
    if len(encoded) > MAX_SCENE_BYTES:
        clean_md = encoded[: MAX_SCENE_BYTES - 64].decode("utf-8", errors="ignore").rstrip() + "\n\n[TRUNCATED_AT_MAX_SCENE_BYTES]\n"
    rel_path = scene_path.lstrip("/")
    if not rel_path.endswith(".md"):
        rel_path += ".md"

    sha16 = hashlib.sha256(clean_md.encode("utf-8")).hexdigest()[:16]
    con = open_db(db_path)
    _ensure_output_tables(con)
    try:
        prev_row = con.execute(
            "SELECT content_sha16 FROM tdai_scenario_mirror_state WHERE conv_id = ? AND scene_path = ?",
            (conv_id, rel_path),
        ).fetchone()
    finally:
        con.close()
    if prev_row and str(prev_row[0]) == sha16:
        return {"ok": True, "skipped": True, "reason": "SCENARIO_UNCHANGED", "path": rel_path}

    existing_paths: set[str] = set()
    try:
        ls_resp = tdai_client._post("/v3/scenario/ls", ident, timeout=timeout)
        for ent in (ls_resp.get("data") or {}).get("entries") or []:
            if isinstance(ent, dict) and ent.get("path"):
                existing_paths.add(str(ent["path"]).lstrip("/"))
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_output_hooks] scenario/ls: {type(_exc).__name__}: {_exc}\n")
        existing_paths = set()

    def _stamp_hash() -> None:
        def _op(c: sqlite3.Connection) -> None:
            _ensure_output_tables(c)
            c.execute(
                """
                INSERT INTO tdai_scenario_mirror_state(conv_id, scene_path, content_sha16, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(conv_id, scene_path) DO UPDATE SET
                  content_sha16 = excluded.content_sha16,
                  updated_at = excluded.updated_at
                """,
                (conv_id, rel_path, sha16, time.time()),
            )
        run_write_tx(_op, db_path=db_path)

    if rel_path in existing_paths:
        body = {**ident, "path": rel_path, "content": clean_md}
        try:
            resp = tdai_client._post("/v3/scenario/write", body, timeout=timeout)
            _stamp_hash()
            return {
                "ok": True,
                "code": "TDAI_SCENARIO_WRITTEN",
                "domain_slug": domain_slug,
                "agent_id": ident["agent_id"],
                "path": rel_path,
                "bytes": len(clean_md.encode("utf-8")),
                "data": resp.get("data") or {},
            }
        except Exception as exc:
            _log_degraded_retry(conv_id, "/v3/scenario/write", body, str(exc), db_path=db_path)
            return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": str(exc)[:300]}

    # New scenario path -> seed ONCE per distinct hash via /v3/conversation/add (bounded <=8000c, role=assistant)
    seed_content = tdai_client._bound_conversation_content(
        f"[EPOCHSEAL-SCENARIO-DELTA path={rel_path}]\n{clean_md}",
        tdai_client.CONVERSATION_ADD_MAX_CHARS,
    )
    seed_body = {
        **ident,
        "session_id": sanitize_offload_session_id(f"scene-{conv_id}"),
        "messages": [
            {
                "role": "assistant",
                "content": seed_content,
                "timestamp": _now_iso(),
            }
        ],
    }
    try:
        resp = tdai_client._post("/v3/conversation/add", seed_body, timeout=timeout)
        _stamp_hash()
        return {
            "ok": True,
            "code": "TDAI_SCENARIO_SEEDED",
            "domain_slug": domain_slug,
            "agent_id": ident["agent_id"],
            "path": rel_path,
            "bytes": len(clean_md.encode("utf-8")),
            "data": resp.get("data") or {},
        }
    except Exception as exc:
        _log_degraded_retry(conv_id, "/v3/conversation/add", seed_body, str(exc), db_path=db_path)
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": str(exc)[:300]}


def clean_swap_auto_capture(
    conv_id: str,
    domain_slug: str,
    assistant_reply: str,
    *,
    injected_or_raw_prompt: str = "",
    timeout: float = 5.0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Stop (Primary) clean-swap `auto-capture` (BUG-TDAI-02: ZERO recall/wakeup echo pollution!)."""
    cached_clean = get_cached_clean_user_prompt(conv_id, db_path=db_path)
    user_text = cached_clean if cached_clean else strip_echo_wrappers(injected_or_raw_prompt)
    user_text = tdai_client.redact(strip_echo_wrappers(user_text))
    reply_text = tdai_client.redact(strip_echo_wrappers(assistant_reply))

    assert not has_echo_pollution(user_text), "ECHO_POLLUTION_LEAKED_USER_TEXT"
    assert not has_echo_pollution(reply_text), "ECHO_POLLUTION_LEAKED_REPLY_TEXT"

    messages: list[dict[str, str]] = []
    if user_text:
        messages.append({"role": "user", "content": user_text[:8000], "timestamp": _now_iso()})
    if reply_text:
        messages.append({"role": "assistant", "content": reply_text[:8000], "timestamp": _now_iso()})
    if not messages:
        return {"ok": True, "skipped": True, "reason": "EMPTY_CLEAN_CAPTURE", "echo_count": 0}

    ident, prov = _domain_identity(domain_slug, timeout=timeout, session_id=conv_id)
    if not prov.get("ok"):
        err_s = str(prov.get("error", "agent_resolve_failed"))
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": err_s, "echo_count": 0}

    body = {
        **ident,
        "session_id": sanitize_offload_session_id(conv_id),
        "messages": messages,
    }
    try:
        resp = tdai_client._post("/v3/conversation/add", body, timeout=timeout)
        return {
            "ok": True,
            "code": "TDAI_CLEAN_CAPTURE_OK",
            "domain_slug": domain_slug,
            "agent_id": ident["agent_id"],
            "messages_sent": len(messages),
            "echo_count": 0,
            "captured_user_preview": user_text[:200],
            "data": resp.get("data") or {},
        }
    except Exception as exc:
        _log_degraded_retry(conv_id, "/v3/conversation/add", body, str(exc), db_path=db_path)
        return {
            "ok": False,
            "code": "TDAI_OUTPUT_DEGRADED",
            "echo_count": 0,
            "error": str(exc)[:300],
        }


def publish_verified_skill(
    domain_slug: str,
    name: str,
    content: str,
    *,
    description: str = "",
    timeout: float = 5.0,
) -> dict[str, Any]:
    """/distill & MCP hook: publish verified skill via POST `:8420/v3/skill/create`."""
    ident, prov = _domain_identity(domain_slug, timeout=timeout, use_vault=True)
    if not prov.get("ok"):
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": str(prov.get("error", "agent_resolve_failed"))}
    clean_name = name.strip()[:80]
    clean_desc = tdai_client.redact(str(description or f"Verified distilled skill: {clean_name}")).strip()[:300]
    clean_content = tdai_client.redact(str(content or "")).strip()
    body = {**ident, "name": clean_name, "description": clean_desc, "content": clean_content}
    try:
        resp = tdai_client._post("/v3/skill/create", body, timeout=timeout)
        return {"ok": True, "code": "TDAI_SKILL_PUBLISHED", "agent_id": ident["agent_id"], "data": resp.get("data") or {}}
    except Exception as exc:
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": str(exc)[:300]}


def prune_atomic_facts(
    domain_slug: str,
    fact_ids: list[str],
    *,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """/dream & MCP hook: prune superseded L1 atomic facts via POST `:8420/v3/atomic/delete`."""
    clean_ids = [str(i).strip() for i in fact_ids if str(i).strip()]
    if not clean_ids:
        return {"ok": True, "deleted": 0}
    ident, prov = _domain_identity(domain_slug, timeout=timeout)
    if not prov.get("ok"):
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": str(prov.get("error", "agent_resolve_failed"))}
    try:
        resp = tdai_client._post("/v3/atomic/delete", {**ident, "ids": clean_ids}, timeout=timeout)
        return {"ok": True, "deleted": len(clean_ids), "data": resp.get("data") or {}}
    except Exception as exc:
        return {"ok": False, "code": "TDAI_OUTPUT_DEGRADED", "error": str(exc)[:300]}

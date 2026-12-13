#!/usr/bin/env python3
"""epochseal_tdai_http_bridge.py — Stdlib-Only Local HTTP + RO SQLite Bridge for EpochSeal Continuity.

Zero cross-plugin Python imports (passes `validate_standalone_plugin.py` Lock 1):
  - Speaks directly to local TencentDB MemoryCore REST (:8420) and local `tdai-kb-catalog.sqlite` (?mode=ro)
    for SnapCompact Section-0/2/3 recall and `VIRTUAL_PRE_COMPACT` emergency checkpoints/harvests.
  - Reads sticky `domain_slug` read-only from `tencentdb_runtime.sqlite` (falling back to legacy
    `verify_gate.sqlite` RO or deterministic path classification) for MiMo-Code `--domain`.
  - Speaks directly to local System One Paragon (:8090/v1/systemone) via stdlib `urllib.request`
    for delta-harvest filtering, Phase-2 curation shortlisting, and Turn-1 behavioral recall audits.
"""
from __future__ import annotations
import sys

import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FALLBACK_DOMAIN = "agt-operator-canon"
SYSTEMONE_URL = os.environ.get("AGY_SYSTEMONE_URL") or os.environ.get("AGY_JEV_URL", "http://127.0.0.1:8090/v1/systemone")

_SECRET_RES = (
    re.compile(r"(?i)\b(TOKEN|SECRET|PASSWORD|PASSWD|API[_-]?KEY|AUTHORIZATION|X-TDAI-USER-KEY)\b\s*[:=]\s*[^\s'\"]+"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"\b(sk|ghp|gho|glpat|xoxb|xoxp|AIza)[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
)

_DOMAIN_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    
    ("agt-epoch-seal", ("epoch-seal", "epochseal", "epochseal-continuity", "tencentdb-memory", "antigravity-swe-core")),
    ("agt-intercom-board", ("antigravity-intercom", "intercom")),
    ("agt-media-hyperframes", ("hyperframes", "gflow", "flow-studio")),
    ("agt-aether-graphs", ("arsumbris", "ars-umbris", "graphify", "semantica", "ripwire")),
    ("agt-jarvis-factory", ("jarvis-factory", "jarvis-agent-manager", "jarvis-dashboard")),
    ("agt-ag-setup", ("container-testing", "agy-container-test", "antigravity", ".gemini")),
)


def resolve_state_dir() -> Path:
    raw = os.environ.get("AGY_STATE_DIR", "").strip()
    return Path(raw).expanduser() if raw else (Path.home() / ".gemini/config/state")


def redact(text: str) -> str:
    out = str(text or "")
    for pat in _SECRET_RES:
        out = pat.sub("[REDACTED]", out)
    return out


def log_hook_error(hook: str, location: str, exc: BaseException | str) -> None:
    try:
        st_dir = resolve_state_dir()
        st_dir.mkdir(parents=True, exist_ok=True)
        log_path = st_dir / "epoch_hook_errors.log"
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        detail = f"{type(exc).__name__}: {exc}" if isinstance(exc, BaseException) else str(exc)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"{ts} [{hook}] {location} :: {detail.replace(chr(10), ' ')[:500]}\n")
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_memory_http_bridge] log_hook_error: {type(_exc).__name__}: {_exc}\n")


def classify_domain_fallback(path_or_text: str) -> str:
    low = (path_or_text or "").lower()
    for slug, cues in _DOMAIN_PATTERNS:
        if any(c in low for c in cues):
            return slug
    return FALLBACK_DOMAIN


def read_domain_anchor_ro(conv_id: str, project_slug: str = "", worktree: str = "") -> str:
    """Read sticky multi-agent domain_slug read-only from tencentdb_runtime.sqlite (or legacy verify_gate.sqlite)."""
    if conv_id:
        st_dir = resolve_state_dir()
        cands = []
        env_td = os.environ.get("AGY_TENCENTDB_RUNTIME_DB", "").strip()
        if env_td:
            cands.append(Path(env_td).expanduser())
        cands.append(st_dir / "tencentdb_runtime.sqlite")
        cands.append(st_dir / "verify_gate.sqlite")
        for dbp in cands:
            if not dbp.is_file():
                continue
            ro: sqlite3.Connection | None = None
            try:
                ro = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=1.5)
                row = ro.execute(
                    "SELECT domain_slug FROM session_domain_anchor WHERE conv_id = ? LIMIT 1",
                    (conv_id,),
                ).fetchone()
                if row and row[0]:
                    cand_dom = str(row[0])
                    if cand_dom != FALLBACK_DOMAIN:
                        return cand_dom
                    refined = classify_domain_fallback(f"{worktree} {project_slug}")
                    return refined if refined != FALLBACK_DOMAIN else cand_dom
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_memory_http_bridge] read_domain_anchor_ro: {type(_exc).__name__}: {_exc}\n")
            finally:
                if ro is not None:
                    try:
                        ro.close()
                    except Exception as _exc:
                        sys.stderr.write(f"[epochseal_memory_http_bridge] read_domain_anchor_ro: {type(_exc).__name__}: {_exc}\n")
    return classify_domain_fallback(f"{worktree} {project_slug}")


def _load_tdai_identity() -> dict[str, Any] | None:
    if os.environ.get("AGY_DISABLE_TDAI") == "1":
        return None
    candidates: list[Path] = []
    for env_k in ("AGY_TDAI_IDENTITY_PATH", "TDAI_IDENTITY_FILE"):
        env_p = os.environ.get(env_k, "").strip()
        if env_p:
            candidates.append(Path(env_p).expanduser())
    candidates.append(Path.home() / ".gemini" / "config" / "tdai_memory_config.json")
    candidates.append(Path.home() / ".gemini" / "config" / "tdai-identity.json")
    candidates.append(resolve_state_dir() / "tdai-identity.json")
    for p in candidates:
        if not p.is_file():
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict) and (d.get("core") or d.get("base_url")):
                return d
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_memory_http_bridge] _load_tdai_identity: {type(_exc).__name__}: {_exc}\n")
            continue
    return None


def _resolve_tdai_key(ident: dict[str, Any]) -> str:
    kf = str(ident.get("admin_key_file") or "").strip()
    if kf:
        kp = Path(kf).expanduser()
        if kp.is_file():
            try:
                val = kp.read_text(encoding="utf-8").strip()
                if val:
                    return val
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_memory_http_bridge] _resolve_tdai_key: {type(_exc).__name__}: {_exc}\n")
    return str(ident.get("user_key") or ident.get("api_key") or "").strip()


def _tdai_post(path: str, body: dict[str, Any], timeout: float = 3.0) -> dict[str, Any]:
    ident = _load_tdai_identity()
    if not ident:
        return {"ok": False, "code": "TDAI_BRIDGE_UNAVAILABLE"}
    base = str(ident.get("core") or ident.get("base_url") or "http://127.0.0.1:8420").rstrip("/")
    headers = {
        "Content-Type": "application/json",
        "x-tdai-service-id": str(ident.get("service_id") or "default"),
    }
    ukey = _resolve_tdai_key(ident)
    if ukey:
        headers["Authorization"] = f"Bearer {ukey}"
        headers["x-tdai-user-key"] = ukey
    req = urllib.request.Request(
        f"{base}{path}",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw.strip() else {}
            if isinstance(data, dict):
                if "ok" not in data:
                    data["ok"] = True
                return data
            return {"ok": True, "data": data}
    except Exception as exc:
        return {"ok": False, "code": "TDAI_BRIDGE_UNAVAILABLE", "error": str(exc)[:240]}


def is_tdai_response_ok(resp: Any) -> bool:
    """EN-20 fix: TencentDB REST returns `{\"code\": 0, \"data\": ...}` on HTTP 200 success.
    Treat `ok == True` AND (`code` absent OR numeric/string `0`) as success; fail on non-zero/string error codes."""
    if not isinstance(resp, dict):
        return False
    if not bool(resp.get("ok", True)):
        return False
    code = resp.get("code")
    if code is None or code == 0 or str(code).strip() == "0":
        return True
    return False


def _lookup_session_agent_ro(team_id: str, session_id: str) -> str:
    """Lock-1 standalone read-only lookup of per-session agent_id from tdai-session-agents.sqlite."""
    sid = (session_id or "").strip()
    for pfx in ("ws-ck-", "offload-", "scene-"):
        if sid.startswith(pfx):
            sid = sid[len(pfx):]
            break
    if not sid or sid.startswith(("kb-", "csa-", "threads-", "ws-pulse-feed")):
        return ""
    db_env = os.environ.get("AGY_TDAI_SESSION_AGENTS_DB", "").strip()
    db_path = Path(db_env).expanduser() if db_env else (resolve_state_dir() / "tdai-session-agents.sqlite")
    if not db_path.is_file():
        return ""
    ro: sqlite3.Connection | None = None
    try:
        ro = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=1.5)
        row = ro.execute(
            "SELECT team_id, agent_id FROM session_agents WHERE session_id = ?",
            (sid,),
        ).fetchone()
        if not row and len(sid) >= 8:
            row = ro.execute(
                "SELECT team_id, agent_id FROM session_agents WHERE session_id LIKE ? ORDER BY last_seen_at DESC LIMIT 1",
                (f"{sid[:8]}%",),
            ).fetchone()
        if row and row[1] and (not team_id or str(row[0]) == team_id):
            return str(row[1]).strip()
    except Exception:
        return ""
    finally:
        if ro is not None:
            ro.close()
    return ""


def _tdai_agent_ids(ident: dict[str, Any], session_id: str = "") -> tuple[str, str, str]:
    team_id = str(ident.get("team_id") or "")
    default_agent = str(ident.get("shared_vault_agent_id") or ident.get("agent_id") or "")
    user_id = str(ident.get("user_id") or ident.get("owner_user_id") or "")
    resolved_agent = _lookup_session_agent_ro(team_id, session_id) if session_id else ""
    return (team_id, resolved_agent or default_agent, user_id)


def recall_layers(
    query: str,
    layers: tuple[str, ...] = ("l1",),
    limit: int = 8,
    timeout: float = 3.0,
    session_id: str = "",
) -> dict[str, Any]:
    out: dict[str, Any] = {"l0": [], "l1": [], "l2": [], "l3": []}
    ident = _load_tdai_identity()
    if not ident:
        return out
    team_id, agent_id, user_id = _tdai_agent_ids(ident, session_id=session_id)
    base_ids = {"team_id": team_id, "agent_id": agent_id, "user_id": user_id}
    if "l3" in layers:
        r3 = _tdai_post("/v3/core/read", {**base_ids}, timeout=timeout)
        d3 = r3.get("data") if isinstance(r3.get("data"), dict) else {}
        c3 = d3.get("content") or r3.get("content")
        if c3:
            out["l3"] = [{"content": redact(str(c3))}]
    if "l1" in layers:
        r1 = _tdai_post("/v3/atomic/search", {**base_ids, "query": query, "limit": limit}, timeout=timeout)
        d1 = r1.get("data") if isinstance(r1.get("data"), dict) else {}
        items = d1.get("items") or r1.get("items") or r1.get("results") or (r1.get("data") if isinstance(r1.get("data"), list) else [])
        if isinstance(items, list):
            out["l1"] = [x for x in items if isinstance(x, dict)]
    if "l0" in layers:
        r0 = _tdai_post("/v3/conversation/search", {**base_ids, "query": query, "limit": limit}, timeout=timeout)
        d0 = r0.get("data") if isinstance(r0.get("data"), dict) else {}
        items = d0.get("messages") or d0.get("items") or r0.get("messages") or r0.get("items") or r0.get("results") or (r0.get("data") if isinstance(r0.get("data"), list) else [])
        if isinstance(items, list):
            out["l0"] = [x for x in items if isinstance(x, dict)]
    return out


def latest_l0_records_ro(
    marker: str,
    limit: int = 8,
    timeout: float = 3.0,
    session_id: str = "",
    workspace: str = "",
) -> list[dict[str, Any]]:
    """Read mirrored L0 checkpoints/facts from local tdai-kb-catalog.sqlite (?mode=ro) + best-effort :8420 search."""
    rows: list[dict[str, Any]] = []
    kb_env = os.environ.get("TDAI_KB_CATALOG_DB", "").strip()
    kb_db = Path(kb_env).expanduser() if kb_env else (resolve_state_dir() / "tdai-kb-catalog.sqlite")
    if kb_db.is_file():
        ro: sqlite3.Connection | None = None
        try:
            ro = sqlite3.connect(f"file:{kb_db}?mode=ro", uri=True, timeout=1.5)
            kind_filter = "checkpoint" if "CHECKPOINT" in marker else ("fact" if "FACT" in marker else "")
            if session_id and kind_filter:
                q = ro.execute(
                    "SELECT id, content, timestamp, workspace, session_id FROM session_events "
                    "WHERE kind = ? AND session_id = ? ORDER BY timestamp DESC LIMIT ?",
                    (kind_filter, session_id, limit),
                ).fetchall()
            elif kind_filter:
                q = ro.execute(
                    "SELECT id, content, timestamp, workspace, session_id FROM session_events "
                    "WHERE kind = ? ORDER BY timestamp DESC LIMIT ?",
                    (kind_filter, limit),
                ).fetchall()
            else:
                q = ro.execute(
                    "SELECT id, content, timestamp, workspace, session_id FROM session_events "
                    "WHERE content LIKE ? ORDER BY timestamp DESC LIMIT ?",
                    (f"%{marker}%", limit),
                ).fetchall()
            for rid, content, ts, ws, sid in q:
                if workspace and ws and ws != workspace and (not session_id or sid != session_id):
                    continue
                rows.append({"id": f"local-{rid}", "content": content, "timestamp": ts, "workspace": ws, "session_id": sid})
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_memory_http_bridge] latest_l0_records_ro: {type(_exc).__name__}: {_exc}\n")
        finally:
            if ro is not None:
                try:
                    ro.close()
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_memory_http_bridge] latest_l0_records_ro: {type(_exc).__name__}: {_exc}\n")
    if not rows:
        remote = recall_layers(marker, layers=("l0",), limit=max(limit * 2, 10), timeout=timeout).get("l0") or []
        sid8 = (session_id or "")[:8].lower()
        ws_low = (workspace or "").strip().lower()
        for it in remote:
            txt = str(it.get("content") or "")
            if marker not in txt:
                continue
            # D-H7: Strict session/workspace scoping on remote L0 fallback — prevent foreign session bleed
            it_sid = str(it.get("session_id") or it.get("conversation_id") or "").strip().lower()
            it_ws = str(it.get("workspace") or "").strip().lower()
            if session_id:
                if it_sid:
                    if it_sid != session_id.lower() and not it_sid.startswith(sid8):
                        continue
                elif sid8 and sid8 not in txt.lower():
                    if not (ws_low and it_ws and it_ws == ws_low):
                        continue
            elif ws_low and it_ws and it_ws != ws_low:
                continue
            rows.append(it)
    return rows[:limit]


def store_checkpoint_http(
    *,
    objective: str,
    state: str,
    decisions: str = "",
    modified_files: str = "",
    branch: str = "",
    workspace: str = "",
    session_id: str = "",
    timeout: float = 3.5,
) -> dict[str, Any]:
    ident = _load_tdai_identity()
    if not ident:
        return {"ok": False, "code": "TDAI_CONFIG_MISSING"}
    team_id, agent_id, user_id = _tdai_agent_ids(ident, session_id=session_id)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    body_lines = [
        "[AGY-CHECKPOINT]",
        f"TIMESTAMP: {ts}",
        f"OBJECTIVE: {redact(objective)}",
        f"WORKSPACE: {workspace}",
        f"BRANCH: {branch}",
        f"SESSION_ID: {session_id}",
        f"STATE:\n{redact(state)}",
    ]
    if decisions.strip():
        body_lines.append(f"DECISIONS:\n{redact(decisions)}")
    if modified_files.strip():
        body_lines.append(f"MODIFIED_FILES:\n{modified_files}")
    resp = _tdai_post(
        "/v3/conversation/add",
        {
            "team_id": team_id,
            "agent_id": agent_id,
            "user_id": user_id,
            "session_id": session_id or "epoch-seal",
            "messages": [{"role": "assistant", "content": "\n".join(body_lines)[:12_000], "timestamp": ts}],
        },
        timeout=timeout,
    )
    if isinstance(resp, dict) and isinstance(resp.get("data"), dict) and "accepted_ids" not in resp:
        ids = resp["data"].get("accepted_ids")
        if isinstance(ids, list):
            resp["accepted_ids"] = ids
    return resp


def store_fact_http(
    *,
    text: str,
    title: str = "",
    tags: str = "",
    workspace: str = "",
    session_id: str = "",
    timeout: float = 3.0,
) -> dict[str, Any]:
    ident = _load_tdai_identity()
    if not ident:
        return {"ok": False, "code": "TDAI_CONFIG_MISSING"}
    team_id, agent_id, user_id = _tdai_agent_ids(ident, session_id=session_id)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    header = "[AGY-FACT]" + (f" {title}" if title else "")
    content = f"{header}\ntimestamp: {ts}\nworkspace: {workspace}\ntags: {tags}\nsession_id: {session_id}\n\n{redact(text)}"
    return _tdai_post(
        "/v3/conversation/add",
        {
            "team_id": team_id,
            "agent_id": agent_id,
            "user_id": user_id,
            "session_id": session_id or "epoch-seal",
            "messages": [{"role": "assistant", "content": content[:8000], "timestamp": ts}],
        },
        timeout=timeout,
    )


@dataclass(frozen=True)
class JudgeAns:
    status: str
    prob: float
    raw: dict[str, Any]


def get_systemone_url() -> str:
    return (
        os.environ.get("PARAGON_SYSTEMONE_URL")
        or os.environ.get("AGY_SYSTEMONE_URL")
        or os.environ.get("AGY_JEV_URL")
        or SYSTEMONE_URL
    )


def _extract_noul_prob(r: dict[str, Any]) -> tuple[float | None, bool]:
    """Extract p_true from imajev-4b (:8090) answer dict (`probabilities.true` / `noul` / legacy keys)."""
    abstained = bool(r.get("abstained", False))
    raw_noul = r.get("noul")
    if isinstance(raw_noul, (int, float)) and not isinstance(raw_noul, bool):
        return float(raw_noul), abstained
    for pkey in ("probabilities", "probs"):
        pmap = r.get(pkey)
        if isinstance(pmap, dict):
            for k in ("true", "yes", "True", "YES"):
                val = pmap.get(k)
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    return float(val), abstained
    for skey in ("prob", "true_prob", "p_true"):
        val = r.get(skey)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val), abstained
    if raw_noul is True:
        return 1.0, abstained
    if raw_noul is False:
        return 0.0, abstained
    return None, abstained


def call_systemone_batch(
    state_text: str,
    questions: dict[str, dict[str, Any]],
    *,
    timeout_sec: float = 3.0,
) -> tuple[dict[str, JudgeAns], str]:
    """Minimal stdlib HTTP POST client for local System One (:8090/v1/systemone)."""
    if not questions or os.environ.get("AGY_DISABLE_SYSTEMONE") == "1":
        return {}, "UNAVAILABLE"
    model_id = (
        os.environ.get("PARAGON_SYSTEMONE_MODEL")
        or os.environ.get("AGY_SYSTEMONE_MODEL")
        or "imajev-4b"
    )
    payload = {"state": state_text[:8000], "model": model_id, "questions": questions}
    req = urllib.request.Request(
        get_systemone_url(),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if getattr(resp, "status", 200) != 200:
                return {}, "UNAVAILABLE"
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return {}, "UNAVAILABLE"
    results = data.get("answers") or data.get("results") or (data if isinstance(data, dict) else {})
    if not isinstance(results, dict):
        return {}, "UNAVAILABLE"
    out: dict[str, JudgeAns] = {}
    for qid in questions:
        r = results.get(qid)
        if not isinstance(r, dict):
            continue
        p_true, abstained = _extract_noul_prob(r)
        if p_true is None or p_true < 0.0 or p_true > 1.0:
            out[qid] = JudgeAns(status="UNCLASSIFIED", prob=-1.0, raw=r)
        else:
            out[qid] = JudgeAns(status=("ABSTAINED" if abstained else "OK"), prob=p_true, raw=r)
    return out, ("OK" if out else "UNAVAILABLE")

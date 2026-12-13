#!/usr/bin/env python3
"""Antigravity Per-Session Brain-1 (TencentDB) Agent Provisioner.

Maps every primary Antigravity session to its own dedicated `agent_id` inside the
user's configured Brain-1 `team_id` (from `~/.gemini/config/tdai-identity.json`),
using the session's REAL human-readable Antigravity Desktop title cached atomically
in `~/.gemini/config/state/tdai-session-agents.sqlite`.

Live Rename Sync:
  Whenever the user renames a session in Antigravity Desktop, Antigravity updates
  `~/.gemini/antigravity/annotations/<session_id>.pbtxt` (`title:"..."`) and
  `~/.gemini/antigravity/conversation_summaries.db`. On the next hook/MCP resolution,
  `resolve_agy_session_agent()` detects the title change vs the local SQLite cache and
  immediately syncs the Brain-1 agent name in place via `POST :8420/v3/meta/agent/update`
  (and updates its paired `chat_memory` asset label) without changing `agent_id`.

Invariants:
  1. Team Shared Vault (configured `agent_id` / `shared_vault_agent_id` from `tdai-identity.json`)
     is reserved strictly for team-wide artifacts (`kb-*`, `csa-*`, `threads-*`, `ws-pulse-feed`, skills, wiki).
  2. Subagent / ACP Anti-Spam Guard: child subagents (`AGY_DISABLE_HOOKS=1`,
     `AGY_STOP_REVIEWER_CHILD=1`, `AGY_PARENT_SESSION_ID`, `conversation_summaries.db`
     `parent_conversation_id` / `conversation_parents`, or subagent transcripts) NEVER mint
     new agents — they inherit their root parent session's `agent_id`.
  3. Zero personal UUIDs or host paths hardcoded — 100% driven by local `tdai-identity.json`.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import sqlite3
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TEAM_SHARED_VAULT_NAME = "Antigravity Shared Vault"
CORE_PINNED_SESSION_AGENTS: dict[str, tuple[str, str]] = {}
CORE_PREFIX_MAP: dict[str, tuple[str, str]] = {}

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_PBTXT_TITLE_RE = re.compile(r'^\s*title\s*:\s*"((?:\\.|[^"\\])*)"', re.MULTILINE)


def _agy_app_data_dir() -> Path:
    explicit = (os.environ.get("AGY_APP_DATA_DIR") or "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    return (Path.home() / ".gemini" / "antigravity").resolve()


def resolve_session_agents_db_path() -> Path:
    explicit = (os.environ.get("AGY_TDAI_SESSION_AGENTS_DB") or os.environ.get("TDAI_SESSION_AGENTS_DB") or "").strip()
    if explicit:
        p = Path(explicit).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    state_dir = Path(
        os.environ.get("TDAI_STATE_DIR") or os.environ.get("AGY_STATE_DIR") or str(Path.home() / ".gemini" / "config" / "state")
    ).expanduser().resolve()
    state_dir.mkdir(parents=True, exist_ok=True)
    return state_dir / "tdai-session-agents.sqlite"


def normalize_session_id(raw: str) -> str:
    s = (raw or "").strip()
    for pfx in ("ws-ck-", "offload-", "scene-"):
        if s.startswith(pfx):
            s = s[len(pfx):]
            break
    return s.strip()


def _sanitize_human_title(raw: str) -> str:
    clean = re.sub(r"[\r\n\t]+", " ", (raw or "")).strip()
    clean = re.sub(r"\s{2,}", " ", clean)
    if len(clean) > 72:
        clean = clean[:71].rstrip() + "…"
    return clean


def read_live_agy_session_title(session_id: str) -> str:
    """Read the authoritative live Antigravity Desktop session title (annotations pbtxt -> summaries DB)."""
    sid = normalize_session_id(session_id)
    if not sid:
        return ""
    app_dir = _agy_app_data_dir()

    pbtxt = app_dir / "annotations" / f"{sid}.pbtxt"
    if pbtxt.is_file():
        try:
            text = pbtxt.read_text(encoding="utf-8", errors="replace")
            m = _PBTXT_TITLE_RE.search(text)
            if m:
                raw_title = m.group(1).replace('\\"', '"').replace("\\\\", "\\")
                cleaned = _sanitize_human_title(raw_title)
                if cleaned:
                    return cleaned
        except Exception as exc:
            sys.stderr.write(f"[agy_tdai_session_agents] read_pbtxt_err({sid}): {exc}\n")

    cdb = app_dir / "conversation_summaries.db"
    if cdb.is_file():
        con = None
        try:
            con = sqlite3.connect(f"file:{cdb}?mode=ro", uri=True, timeout=1.0)
            row = con.execute(
                "SELECT title FROM conversation_summaries WHERE conversation_id = ? LIMIT 1",
                (sid,),
            ).fetchone()
            if row and row[0]:
                cleaned = _sanitize_human_title(str(row[0]))
                if cleaned:
                    return cleaned
        except Exception as exc:
            sys.stderr.write(f"[agy_tdai_session_agents] read_summaries_title_err({sid}): {exc}\n")
        finally:
            if con is not None:
                con.close()

    return ""


def resolve_parent_session_from_db(session_id: str) -> str:
    """Walk conversation_summaries.db parent_conversation_id / conversation_parents to root primary session."""
    sid = normalize_session_id(session_id)
    if not sid:
        return ""
    cdb = _agy_app_data_dir() / "conversation_summaries.db"
    if not cdb.is_file():
        return ""
    con = None
    try:
        con = sqlite3.connect(f"file:{cdb}?mode=ro", uri=True, timeout=1.0)
        cur = con.cursor()
        curr = sid
        seen: set[str] = set()
        found_parent = ""
        while curr and curr not in seen and len(seen) < 8:
            seen.add(curr)
            row = cur.execute(
                "SELECT parent_conversation_id FROM conversation_summaries WHERE conversation_id = ? LIMIT 1",
                (curr,),
            ).fetchone()
            nxt = str(row[0]).strip() if (row and row[0]) else ""
            if not nxt:
                try:
                    prow = cur.execute(
                        "SELECT parent_conversation_id FROM conversation_parents WHERE child_conversation_id = ? LIMIT 1",
                        (curr,),
                    ).fetchone()
                    if prow and prow[0]:
                        nxt = str(prow[0]).strip()
                except sqlite3.OperationalError:
                    nxt = ""
            if not nxt:
                break
            found_parent = nxt
            curr = nxt
        return found_parent
    except Exception as exc:
        sys.stderr.write(f"[agy_tdai_session_agents] resolve_parent_err({sid}): {exc}\n")
        return ""
    finally:
        if con is not None:
            con.close()


def _open_db(team_id: str = "") -> sqlite3.Connection:
    db_path = resolve_session_agents_db_path()
    con = sqlite3.connect(str(db_path), timeout=5.0)
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=5000;")
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS session_agents (
            session_id TEXT PRIMARY KEY,
            team_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            workspace TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL
        );
        """
    )
    con.commit()
    return con


def build_agy_session_agent_name(session_id: str, workspace: str = "", explicit_title: str = "") -> str:
    """Build the human-readable Brain-1 agent display name for an Antigravity session."""
    norm = normalize_session_id(session_id)
    cleaned_explicit = _sanitize_human_title(explicit_title)
    if cleaned_explicit:
        return cleaned_explicit
    live = read_live_agy_session_title(norm)
    if live:
        return live
    sid8 = re.sub(r"[^a-zA-Z0-9]", "", norm)[:8].lower() or "session"
    ws = Path(workspace).name if workspace else ""
    return f"AGY {ws} ({sid8})" if ws else f"AGY Session ({sid8})"


def get_cached_session_agent(session_id: str, expected_team_id: str = "") -> dict[str, str] | None:
    sid = normalize_session_id(session_id)
    if not sid:
        return None
    con = _open_db(expected_team_id)
    try:
        row = con.execute(
            "SELECT team_id, agent_id, agent_name FROM session_agents WHERE session_id = ?",
            (sid,),
        ).fetchone()
        if not row and len(sid) >= 8:
            row = con.execute(
                "SELECT team_id, agent_id, agent_name FROM session_agents WHERE session_id LIKE ? ORDER BY last_seen_at DESC LIMIT 1",
                (f"{sid[:8]}%",),
            ).fetchone()
        if not row or not row[1]:
            return None
        if expected_team_id and row[0] != expected_team_id:
            return None
        return {"team_id": str(row[0]), "agent_id": str(row[1]), "agent_name": str(row[2])}
    finally:
        con.close()


def cache_session_agent(session_id: str, team_id: str, agent_id: str, agent_name: str, workspace: str = "") -> None:
    sid = normalize_session_id(session_id)
    if not sid or not team_id or not agent_id:
        return
    now = datetime.now(timezone.utc).isoformat()
    con = _open_db(team_id)
    try:
        con.execute(
            """
            INSERT INTO session_agents (session_id, team_id, agent_id, agent_name, workspace, created_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                team_id = excluded.team_id,
                agent_id = excluded.agent_id,
                agent_name = excluded.agent_name,
                workspace = CASE WHEN excluded.workspace != '' THEN excluded.workspace ELSE session_agents.workspace END,
                last_seen_at = excluded.last_seen_at
            """,
            (sid, team_id, agent_id, agent_name, workspace or "", now, now),
        )
        con.commit()
    finally:
        con.close()


def _http_post(base_url: str, path: str, body: dict[str, Any], service_id: str, auth_key: str, timeout: float = 2.5) -> dict[str, Any]:
    headers = {
        "Content-Type": "application/json",
        "x-tdai-service-id": service_id or "default",
    }
    if auth_key:
        headers["Authorization"] = f"Bearer {auth_key}"
        headers["x-tdai-user-key"] = auth_key
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


def sync_agy_session_agent_name(
    cfg: dict[str, Any],
    session_id: str,
    agent_id: str,
    new_title: str,
    *,
    workspace: str = "",
) -> dict[str, Any]:
    """Live-sync an Antigravity session's renamed title to Brain-1 + local cache."""
    norm_sid = normalize_session_id(session_id)
    clean_title = _sanitize_human_title(new_title)
    team_id = str(cfg.get("team_id") or "").strip()
    base_url = str(cfg.get("core") or cfg.get("base_url") or "http://127.0.0.1:8420").rstrip("/")
    service_id = str(cfg.get("service_id") or "default").strip()
    auth_key = str(cfg.get("_auth_key") or "").strip()
    if not norm_sid or not agent_id or not clean_title or not team_id:
        return {"ok": False, "code": "RENAME_INVALID_ARGS", "agent_id": agent_id, "agent_name": clean_title}

    try:
        res = _http_post(
            base_url,
            "/v3/meta/agent/update",
            {"agent_id": agent_id, "name": clean_title},
            service_id,
            auth_key,
        )
        if res.get("code") not in (None, 0):
            return {"ok": False, "code": "TDAI_AGENT_RENAME_FAILED", "agent_id": agent_id, "agent_name": clean_title, "detail": res}
        asset_id = f"chat_memory-{team_id}-{agent_id}"
        try:
            _http_post(
                base_url,
                "/v3/meta/asset/update",
                {"asset_id": asset_id, "name": f"Memory of {clean_title}"},
                service_id,
                auth_key,
                timeout=1.5,
            )
        except Exception as aexc:
            sys.stderr.write(f"[agy_tdai_session_agents] asset_rename_warn({asset_id}): {aexc}\n")
        cache_session_agent(norm_sid, team_id, agent_id, clean_title, workspace)
        return {"ok": True, "code": "RENAMED_LIVE_SESSION_AGENT", "team_id": team_id, "agent_id": agent_id, "agent_name": clean_title}
    except Exception as exc:
        sys.stderr.write(f"[agy_tdai_session_agents] TDAI_AGENT_RENAME_ERR agent={agent_id} title={clean_title!r}: {exc}\n")
        return {"ok": False, "code": "TDAI_AGENT_RENAME_ERR", "agent_id": agent_id, "agent_name": clean_title, "error": str(exc)}


def _is_disk_subagent_session(session_id: str) -> bool:
    """Auto-detect Antigravity child/subagent/ACP transcripts on disk so they NEVER mint new agents."""
    sid = normalize_session_id(session_id)
    if not sid:
        return False
    if resolve_parent_session_from_db(sid):
        return True
    try:
        import tencentdb_state_store as _ss  # same plugin (Lock-1 compliant)

        tp = _ss.resolve_transcript_path({"conversationId": sid})
        if tp and _ss.is_subagent_transcript(tp):
            return True
    except Exception as exc:
        sys.stderr.write(f"[agy_tdai_session_agents] _is_disk_subagent_session({sid}): {exc}\n")
    return False


def _is_child_or_ephemeral(session_id: str, is_subagent: bool = False) -> bool:
    if is_subagent:
        return True
    if os.environ.get("AGY_DISABLE_HOOKS") == "1" or os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1":
        return True
    s = normalize_session_id(session_id).lower()
    if not s or s in (
        "bootstrap",
        "default",
        "active",
        "global",
        "shared",
        "main",
        "antigravity-shared-workspace",
        "antigravity-shared-vault",
        "epoch-seal",
    ):
        return True
    if not _UUID_RE.match(s):
        return True
    if _is_disk_subagent_session(s):
        return True
    return False


def resolve_agy_session_agent(
    cfg: dict[str, Any],
    session_id: str = "",
    workspace: str = "",
    *,
    is_subagent: bool = False,
    allow_provision: bool = True,
    explicit_title: str = "",
) -> dict[str, Any]:
    """Resolve, live-sync title, or provision the dedicated Antigravity agent_id for a primary session."""
    team_id = str(cfg.get("team_id") or "").strip()
    user_id = str(cfg.get("user_id") or cfg.get("owner_user_id") or "").strip()
    vault_id = str(cfg.get("shared_vault_agent_id") or cfg.get("agent_id") or "").strip()
    base_url = str(cfg.get("core") or cfg.get("base_url") or "http://127.0.0.1:8420").rstrip("/")
    service_id = str(cfg.get("service_id") or "default").strip()
    auth_key = str(cfg.get("_auth_key") or "").strip()

    if not team_id:
        return {"ok": False, "code": "TDAI_IDENTITY_MISSING_TEAM", "team_id": "", "agent_id": "", "agent_name": ""}

    raw_sid = (session_id or "").strip()
    if raw_sid.startswith(("kb-", "csa-", "threads-", "ws-pulse-feed")):
        return {"ok": True, "code": "SHARED_VAULT", "team_id": team_id, "agent_id": vault_id, "agent_name": TEAM_SHARED_VAULT_NAME}

    norm_raw = normalize_session_id(raw_sid)
    parent_sid = normalize_session_id(os.environ.get("AGY_PARENT_SESSION_ID") or "")
    if not parent_sid and _UUID_RE.match(norm_raw.lower()):
        parent_sid = resolve_parent_session_from_db(norm_raw)
    if _is_child_or_ephemeral(raw_sid, is_subagent=is_subagent):
        if parent_sid:
            cached_parent = get_cached_session_agent(parent_sid, team_id)
            if cached_parent:
                return {"ok": True, "code": "INHERITED_PARENT_SESSION_AGENT", **cached_parent}
        return {"ok": True, "code": "SUBAGENT_OR_EPHEMERAL_VAULT", "team_id": team_id, "agent_id": vault_id, "agent_name": TEAM_SHARED_VAULT_NAME}

    norm_sid = norm_raw

    # 1. Fast SQLite cache hit + automatic live rename sync when Desktop session title changed
    cached = get_cached_session_agent(norm_sid, team_id)
    if cached:
        live_title = _sanitize_human_title(explicit_title) or read_live_agy_session_title(norm_sid)
        if allow_provision and live_title and live_title != cached["agent_name"]:
            synced = sync_agy_session_agent_name(cfg, norm_sid, cached["agent_id"], live_title, workspace=workspace)
            if synced.get("ok"):
                return {"ok": True, "code": "SYNCED_RENAMED_SESSION_AGENT", "team_id": team_id, "agent_id": cached["agent_id"], "agent_name": live_title}
        return {"ok": True, "code": "CACHED_SESSION_AGENT", **cached}

    if not allow_provision:
        return {"ok": True, "code": "UNCACHED_FALLBACK_VAULT", "team_id": team_id, "agent_id": vault_id, "agent_name": TEAM_SHARED_VAULT_NAME}

    lock_path = resolve_session_agents_db_path().with_suffix(".lock")
    agent_name = build_agy_session_agent_name(norm_sid, workspace, explicit_title=explicit_title)
    default_ws = os.environ.get("AGY_WORKSPACE") or "Workspace"

    with open(lock_path, "a+") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            cached = get_cached_session_agent(norm_sid, team_id)
            if cached:
                return {"ok": True, "code": "CACHED_SESSION_AGENT", **cached}

            # 2. Recover live existing agent by name OR by session UUID tag in description
            try:
                listed = _http_post(
                    base_url,
                    "/v3/meta/agent/list",
                    {"team_id": team_id, "owner_user_id": user_id, "page_num": 1, "page_size": 100},
                    service_id,
                    auth_key,
                )
                items = (listed.get("data") or {}).get("items") or (listed.get("data") or {}).get("agents") or []
                for item in items:
                    if not isinstance(item, dict) or not item.get("agent_id"):
                        continue
                    desc_txt = str(item.get("description") or "")
                    item_name = str(item.get("name") or "").strip()
                    if norm_sid in desc_txt or item_name == agent_name:
                        aid = str(item["agent_id"]).strip()
                        if item_name != agent_name and norm_sid in desc_txt:
                            sync_agy_session_agent_name(cfg, norm_sid, aid, agent_name, workspace=workspace)
                        else:
                            cache_session_agent(norm_sid, team_id, aid, agent_name, workspace)
                        return {"ok": True, "code": "RECOVERED_LIVE_SESSION_AGENT", "team_id": team_id, "agent_id": aid, "agent_name": agent_name}
            except Exception as exc:
                sys.stderr.write(f"[agy_tdai_session_agents] TDAI_AGENT_LIST_ERR session={norm_sid}: {exc}\n")

            # 3. Create dedicated agent inside user's local Brain-1 team with human-readable title
            try:
                created = _http_post(
                    base_url,
                    "/v3/meta/agent/create",
                    {
                        "team_id": team_id,
                        "owner_user_id": user_id,
                        "name": agent_name,
                        "description": f"Antigravity primary session {norm_sid} | workspace={workspace or default_ws}",
                        "visibility": "team",
                    },
                    service_id,
                    auth_key,
                )
                data = created.get("data") or {}
                obj = data.get("agent") if isinstance(data.get("agent"), dict) else data
                aid = str((obj or {}).get("agent_id") or "").strip()
                if aid and (created.get("code") in (None, 0)):
                    cache_session_agent(norm_sid, team_id, aid, agent_name, workspace)
                    return {"ok": True, "code": "PROVISIONED_SESSION_AGENT", "team_id": team_id, "agent_id": aid, "agent_name": agent_name}
                sys.stderr.write(f"[agy_tdai_session_agents] TDAI_AGENT_PROVISION_UNAVAILABLE session={norm_sid}: {created}\n")
            except Exception as exc:
                sys.stderr.write(f"[agy_tdai_session_agents] TDAI_AGENT_PROVISION_UNAVAILABLE session={norm_sid}: {exc}\n")
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    return {"ok": True, "code": "PROVISION_FAILED_VAULT_FALLBACK", "team_id": team_id, "agent_id": vault_id, "agent_name": TEAM_SHARED_VAULT_NAME}

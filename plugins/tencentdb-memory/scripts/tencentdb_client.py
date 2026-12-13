"""Isolated Antigravity TencentDB Agent Memory client.

Uses ~/.gemini/config/tdai-identity.json (dedicated antigravity-swe team/agent/task)
so Antigravity memory never collides with or pollutes other harnesses.
Secrets are read from disk on demand and never logged or written to memory.
"""
from __future__ import annotations
import sys

import concurrent.futures
import json
import os
import re
import sqlite3
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import tencentdb_session_agents as _session_agents

CONFIG_PATH = Path(
    os.environ.get("AGY_TDAI_IDENTITY_PATH", "~/.gemini/config/tdai-identity.json")
).expanduser()
KB_DB_PATH = Path(
    os.environ.get("AGY_TDAI_KB_DB_PATH", "~/.gemini/config/state/tdai-kb-catalog.sqlite")
).expanduser()
DOMAIN_CACHE_PATH = Path(
    os.environ.get("AGY_TDAI_DOMAIN_CACHE", "~/.gemini/config/state/tdai-domain-agents.json")
).expanduser()
EMBED_BRIDGE_URL = os.environ.get("AGY_TDAI_EMBED_BRIDGE_URL", "http://172.17.0.1:18082/v1/embeddings")
_FTS5_RESERVED = frozenset({"AND", "OR", "NOT", "NEAR"})

# BUG-SEC-A1 fix: `PRIVATE KEY`, `Bearer <tok>`, and raw `eyJ...` JWT run BEFORE generic
# `AUTHORIZATION: <single-tok>` so "Authorization: Bearer <JWT>" scrubs the JWT completely!
_SECRET_PATTERNS = [
    (
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY_HEADER]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}"), "Bearer [REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"\b(sk|ghp|gho|glpat|xoxb|xoxp|AIza)[A-Za-z0-9_-]{16,}\b"), "[REDACTED_SECRET]"),
    (
        re.compile(
            r"(?i)\b(PRIME_AGENT_INTERNAL_DAEMON_WORKER_TOKEN|TOKEN|SECRET|PASSWORD|PASSWD|API[_-]?KEY|AUTHORIZATION|X-TDAI-USER-KEY)\b\s*[:=]\s*[^\s'\"]+"
        ),
        r"\1: [REDACTED]",
    ),
]


class TdaiMemoryError(RuntimeError):
    """Named TencentDB Agent Memory error."""


def redact(text: str) -> str:
    out = str(text)
    for pattern, replacement in _SECRET_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def assert_no_secret(text: str) -> None:
    if any(pattern.search(text) for pattern, _ in _SECRET_PATTERNS):
        raise TdaiMemoryError(
            "TDAI_SECRET_REFUSED: remove keys, tokens, passwords, or Authorization values before storing in memory"
        )


def load_config() -> dict[str, Any]:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TdaiMemoryError(f"TDAI_CONFIG_MISSING:{CONFIG_PATH}") from exc
    except json.JSONDecodeError as exc:
        raise TdaiMemoryError(f"TDAI_CONFIG_INVALID:{CONFIG_PATH}:{exc}") from exc


def _key(cfg: dict[str, Any]) -> str:
    path = Path(cfg["admin_key_file"]).expanduser()
    try:
        val = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise TdaiMemoryError(f"TDAI_KEY_MISSING:{path}") from exc
    if not val:
        raise TdaiMemoryError(f"TDAI_KEY_EMPTY:{path}")
    return val


def _identity(cfg: dict[str, Any], session_id: str | None = None, *, use_vault: bool = False) -> dict[str, str]:
    team_id = cfg["team_id"]
    user_id = cfg["user_id"]
    vault_id = str(cfg.get("shared_vault_agent_id") or cfg.get("agent_id") or _session_agents.TEAM_SHARED_VAULT_AGENT_ID)
    sid = (session_id or "").strip()
    if use_vault or not sid or sid.startswith(("kb-", "csa-", "threads-", "ws-pulse-feed")):
        return {"team_id": team_id, "agent_id": vault_id, "user_id": user_id}
    try:
        cfg_with_key = {**cfg, "_auth_key": _key(cfg)}
        resolved = _session_agents.resolve_agy_session_agent(cfg_with_key, session_id=sid)
        if resolved.get("ok") and resolved.get("agent_id"):
            return {"team_id": team_id, "agent_id": str(resolved["agent_id"]), "user_id": user_id}
    except Exception as exc:
        sys.stderr.write(f"[tencentdb_client] _identity session resolve error: {exc}\n")
    return {"team_id": team_id, "agent_id": vault_id, "user_id": user_id}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _post(path: str, body: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
    cfg = load_config()
    key = _key(cfg)
    req = urllib.request.Request(
        cfg["core"].rstrip("/") + path,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "x-tdai-user-key": key,
            "x-tdai-service-id": cfg.get("service_id", "default"),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise TdaiMemoryError(f"TDAI_HTTP_{exc.code}:{path}:{detail}") from exc
    except urllib.error.URLError as exc:
        raise TdaiMemoryError(f"TDAI_UNREACHABLE:{cfg['core']}{path}:{exc.reason}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TdaiMemoryError(f"TDAI_BAD_JSON:{path}:{raw[:200]}") from exc
    if parsed.get("code") not in (0, None):
        raise TdaiMemoryError(f"TDAI_API_{parsed.get('code')}:{parsed.get('message', '')}")
    return parsed


def _get(url: str, timeout: float = 3.0) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {"status": "unreachable", "error": str(exc)[:200]}


def _probe_embed_bridge(timeout: float = 3.0) -> dict[str, Any]:
    """Actively probe the container-facing 768d embedding bridge instead of trusting static /health flags."""
    try:
        req = urllib.request.Request(
            EMBED_BRIDGE_URL,
            data=json.dumps({"model": "nomic-embed", "input": "health-probe"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        emb = ((body.get("data") or [{}])[0] or {}).get("embedding") or []
        dims = len(emb) if isinstance(emb, list) else 0
        return {"ok": dims == 768, "dims": dims, "url": EMBED_BRIDGE_URL}
    except Exception as exc:
        return {"ok": False, "dims": 0, "url": EMBED_BRIDGE_URL, "error": str(exc)[:200]}


def _load_domain_agents() -> dict[str, str]:
    """List live agents strictly inside Antigravity's team (team-adidn0gxzr; zero cross-team bleed)."""
    agents: dict[str, str] = {}
    try:
        cfg = load_config()
        team_id = cfg.get("team_id", "")
        user_id = cfg.get("user_id", "")
        if team_id and user_id:
            data = _post("/v3/meta/agent/list", {"team_id": team_id, "owner_user_id": user_id}, timeout=4.0).get("data", {})
            items = data.get("items") or data.get("agents") or []
            for item in items:
                if isinstance(item, dict) and item.get("agent_id"):
                    name = str(item.get("name") or item["agent_id"]).strip()
                    agents[name] = str(item["agent_id"]).strip()
    except Exception as exc:
        sys.stderr.write(f"[tencentdb_client] _load_domain_agents: {type(exc).__name__}: {exc}\n")
    return agents


def git_context(cwd: str | None = None) -> dict[str, Any]:
    raw_root = str(cwd).strip() if cwd else os.getcwd()
    if not raw_root or raw_root.startswith(("/proc/", "/sys/", "/dev/")) or raw_root in ("/proc", "/sys", "/dev"):
        return {"cwd": "", "branch": "", "workspace": "", "modified": []}
    try:
        resolved = Path(raw_root).expanduser().resolve()
    except OSError:
        return {"cwd": "", "branch": "", "workspace": "", "modified": []}
    home = Path.home().resolve()
    plugin_root = Path(__file__).resolve().parent.parent
    # Ban $HOME/.git and never misattribute un-passed MCP cwd to the tencentdb-memory plugin itself
    if resolved == home or (cwd is None and (resolved == plugin_root or plugin_root in resolved.parents)):
        return {"cwd": "", "branch": "", "workspace": "", "modified": []}

    info: dict[str, Any] = {"cwd": str(resolved), "branch": "", "workspace": resolved.name or "", "modified": []}
    try:
        top_r = subprocess.run(
            ["git", "-C", str(resolved), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if top_r.returncode != 0:
            return info
        git_top = Path(top_r.stdout.strip()).resolve()
        if git_top == home:
            return info
        info["workspace"] = git_top.name or info["workspace"]
        r = subprocess.run(
            ["git", "-C", str(git_top), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if r.returncode == 0:
            info["branch"] = r.stdout.strip()
        r2 = subprocess.run(
            ["git", "-C", str(git_top), "status", "--short"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if r2.returncode == 0:
            lines = [ln.strip() for ln in r2.stdout.splitlines() if ln.strip() and "../" not in ln]
            info["modified"] = lines[:30]
    except Exception as exc:
        sys.stderr.write(f"[tencentdb_client] git_context: {type(exc).__name__}: {exc}\n")
    return info


def health() -> dict[str, Any]:
    cfg = load_config()
    core_h = _get(cfg["core"].rstrip("/") + "/health")
    kn_url = cfg.get("knowledge_url", "http://127.0.0.1:8421").rstrip("/")
    kn_h = _get(kn_url + "/health", timeout=1.5)
    emb_h = _probe_embed_bridge(timeout=2.5)
    return {
        "core": core_h,
        "embedding_bridge": emb_h,
        "knowledge": kn_h,
        "domain_agents_cached": len(_load_domain_agents()),
        "profile": {
            "team_id": cfg.get("team_id"),
            "team_name": cfg.get("team_name"),
            "agent_id": cfg.get("agent_id"),
            "agent_name": cfg.get("agent_name"),
            "task_id": cfg.get("task_id"),
            "user_id": cfg.get("user_id"),
            "default_session_id": cfg.get("default_session_id"),
        },
        "panel_url": cfg.get("panel_url", "http://127.0.0.1:8125"),
    }


def _filter_l2_entries(entries: list[Any], limit: int) -> list[dict[str, Any]]:
    filtered: list[dict[str, Any]] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        p = str(item.get("path") or "").lstrip("/")
        if p.startswith(".archive/") or p == ".archive":
            continue
        filtered.append(item)
        if len(filtered) >= limit:
            break
    return filtered


def recall(
    query: str,
    limit: int = 8,
    layers: Iterable[str] = ("l0", "l1", "l2", "l3"),
    timeout: float = 12.0,
    domain: str = "",
    include_domains: bool = True,
    scope: str = "team",
    session_id: str = "",
) -> dict[str, Any]:
    cfg = load_config()
    q = str(query).strip()
    if not q:
        raise TdaiMemoryError("TDAI_QUERY_EMPTY")
    n = max(1, min(int(limit), 50))
    use_session_only = (scope or "team").strip().lower() == "session"
    base = _identity(cfg, session_id=session_id, use_vault=not use_session_only)
    layer_set = {x.lower().strip() for x in layers}
    out: dict[str, Any] = {"query": q, "l0": [], "l1": [], "l2": [], "l3": [], "errors": []}

    domain_map = {} if use_session_only else _load_domain_agents()
    target_agents: list[tuple[str, str]] = []
    want_dom = domain.strip()
    if use_session_only:
        target_agents.append(("session", base["agent_id"]))
    elif want_dom:
        if want_dom in domain_map:
            target_agents.append((want_dom, domain_map[want_dom]))
        elif want_dom.startswith("agt-"):
            slug_hit = next((k for k, v in domain_map.items() if v == want_dom), want_dom)
            target_agents.append((slug_hit, want_dom))
        else:
            target_agents.append(("primary", base["agent_id"]))
    else:
        target_agents.append(("primary", base["agent_id"]))
        if include_domains and domain_map:
            seen_ids = {base["agent_id"]}
            for slug, aid in sorted(domain_map.items()):
                if aid and aid not in seen_ids:
                    seen_ids.add(aid)
                    target_agents.append((slug, aid))

    fan_timeout = min(timeout, 4.0) if len(target_agents) > 1 else timeout

    def _search_one(layer: str, slug: str, aid: str) -> tuple[str, list[dict[str, Any]], str | None]:
        ident = {**base, "agent_id": aid}
        try:
            if layer == "l0":
                rows = (
                    _post("/v3/conversation/search", {**ident, "query": q, "limit": n}, timeout=fan_timeout)
                    .get("data", {})
                    .get("messages", [])
                )
            else:
                rows = (
                    _post("/v3/atomic/search", {**ident, "query": q, "limit": n}, timeout=fan_timeout)
                    .get("data", {})
                    .get("items", [])
                )
            tagged: list[dict[str, Any]] = []
            for row in rows:
                if isinstance(row, dict):
                    item = dict(row)
                    if slug != "primary":
                        item.setdefault("domain_slug", slug)
                    tagged.append(item)
            return layer, tagged, None
        except TdaiMemoryError as exc:
            return layer, [], f"{layer}:{slug}:{exc}"

    tasks: list[tuple[str, str, str]] = []
    for layer in ("l0", "l1"):
        if layer in layer_set:
            for slug, aid in target_agents:
                tasks.append((layer, slug, aid))

    if tasks:
        if len(tasks) == 1:
            layer, rows, err = _search_one(*tasks[0])
            if err:
                out["errors"].append(err)
            else:
                out[layer].extend(rows)
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(tasks))) as pool:
                futs = [pool.submit(_search_one, lyr, slug, aid) for lyr, slug, aid in tasks]
                for fut in concurrent.futures.as_completed(futs):
                    layer, rows, err = fut.result()
                    if err:
                        out["errors"].append(err)
                    else:
                        out[layer].extend(rows)

        for layer in ("l0", "l1"):
            if out[layer]:
                dedup: dict[str, dict[str, Any]] = {}
                for item in out[layer]:
                    key = str(item.get("id") or item.get("record_id") or "") or str(item.get("content") or item.get("text") or "")[:160]
                    prev = dedup.get(key)
                    cur_sc = float(item.get("score") or 0.0)
                    prev_sc = float(prev.get("score") or 0.0) if prev else -1.0
                    if prev is None or cur_sc > prev_sc:
                        dedup[key] = item
                ranked = sorted(
                    dedup.values(),
                    key=lambda it: (float(it.get("score") or 0.0), _extract_record_ts(it)),
                    reverse=True,
                )
                out[layer] = ranked[:n]

    if "l2" in layer_set:
        try:
            l2_ident = {**base, "agent_id": target_agents[0][1]}
            raw_l2 = (
                _post("/v3/scenario/ls", l2_ident, timeout=timeout)
                .get("data", {})
                .get("entries", [])
            )
            out["l2"] = _filter_l2_entries(raw_l2, n)
        except TdaiMemoryError as exc:
            out["errors"].append(str(exc))

    if "l3" in layer_set:
        try:
            l3_ident = {**base, "agent_id": target_agents[0][1]}
            out["l3"] = [_post("/v3/core/read", l3_ident, timeout=timeout).get("data", {})]
        except TdaiMemoryError as exc:
            out["errors"].append(str(exc))

    for layer in ("l0", "l1", "l2", "l3"):
        for item in out[layer]:
            if isinstance(item, dict):
                for field in ("content", "text", "message", "summary"):
                    if isinstance(item.get(field), str):
                        item[field] = redact(item[field])
    return out


CONVERSATION_ADD_MAX_CHARS = 8000  # MemoryCore /v3/conversation/add hard cap is 8192 chars


def _bound_conversation_content(content: str, max_chars: int = CONVERSATION_ADD_MAX_CHARS) -> str:
    """Single-chokepoint guard: enforce <=8000 chars for every /v3/conversation/add message (hard server cap=8192)."""
    s = str(content or "")
    if len(s) <= max_chars:
        return s
    marker = f"\n\n... [BOUNDED_AT_{max_chars}C_OF_{len(s)}C] ...\n\n"
    avail = max(64, max_chars - len(marker))
    head_len = int(avail * 0.58)
    tail_len = avail - head_len
    return s[:head_len] + marker + s[-tail_len:]


def _add_messages_batch(
    contents: list[str],
    session_id: str | None = None,
    role: str = "user",
    timeout: float = 12.0,
    *,
    use_vault: bool = False,
) -> dict[str, Any]:
    cfg = load_config()
    ts = _now()
    msgs = [
        {"role": role, "content": _bound_conversation_content(c), "timestamp": ts}
        for c in contents
        if str(c or "").strip()
    ]
    if not msgs:
        return {}
    sid = (session_id or "").strip() or cfg.get("default_session_id", "antigravity-shared-workspace")
    body = {
        **_identity(cfg, session_id=sid, use_vault=use_vault),
        "session_id": sid,
        "messages": msgs,
    }
    return _post("/v3/conversation/add", body, timeout=timeout).get("data", {})


def _add_message(
    content: str,
    session_id: str | None = None,
    role: str = "user",
    timeout: float = 12.0,
    *,
    use_vault: bool = False,
) -> dict[str, Any]:
    return _add_messages_batch([content], session_id=session_id, role=role, timeout=timeout, use_vault=use_vault)


def _query_l0_chronological(session_id: str, limit: int = 10, timeout: float = 4.0) -> list[dict[str, Any]]:
    """Chronological paginated L0 read for a dedicated working-state shelf."""
    cfg = load_config()
    try:
        data = _post(
            "/v3/conversation/query",
            {**_identity(cfg, session_id=session_id), "session_id": session_id, "limit": max(1, min(limit, 50)), "offset": 0},
            timeout=timeout,
        ).get("data", {})
        return list(data.get("messages") or [])
    except Exception:
        return []


def _rotate_working_shelf(shelf_session_id: str, keep: int = 1, timeout: float = 4.0) -> None:
    """Strictly rotate ONLY a dedicated working-state shelf (`ws-ck-*` or `ws-pulse-feed`), NEVER reference shelves."""
    if not (shelf_session_id.startswith("ws-ck-") or shelf_session_id == "ws-pulse-feed"):
        return
    cfg = load_config()
    msgs = _query_l0_chronological(shelf_session_id, limit=30, timeout=timeout)
    if len(msgs) <= keep:
        return
    ordered = sorted(msgs, key=lambda m: str(m.get("timestamp") or ""), reverse=True)
    stale_ids = [str(m.get("id") or "") for m in ordered[keep:] if m.get("id")]
    if stale_ids:
        try:
            _post("/v3/conversation/delete", {**_identity(cfg, session_id=shelf_session_id), "message_ids": stale_ids}, timeout=timeout)
        except Exception as _exc:
            sys.stderr.write(f"[tencentdb_client] _rotate_working_shelf: {type(_exc).__name__}: {_exc}\n")


def store_fact(
    text: str,
    title: str = "",
    tags: str = "",
    branch: str = "",
    workspace: str = "",
    session_id: str = "",
    category: str = "",
    timeout: float = 12.0,
) -> dict[str, Any]:
    body_text = str(text).strip()
    if not body_text:
        raise TdaiMemoryError("TDAI_TEXT_EMPTY")
    assert_no_secret(body_text)
    ts = _now()
    header = "[AGY-FACT]" + (f" {title.strip()}" if title.strip() else "")
    meta = [f"timestamp: {ts}"]
    if workspace.strip():
        meta.append(f"workspace: {workspace.strip()}")
    if branch.strip():
        meta.append(f"branch: {branch.strip()}")
    merged_tags = ",".join(t for t in (tags.strip(), category.strip()) if t)
    if merged_tags:
        meta.append(f"tags: {merged_tags}")
    if session_id.strip():
        meta.append(f"session_id: {session_id.strip()}")
    payload = header + "\n" + "\n".join(meta) + "\n\n" + body_text
    res = _add_message(payload, session_id=session_id, timeout=timeout)
    msg_id = str((res.get("accepted_ids") or [""])[0])
    _record_session_event("fact", payload, ts, workspace.strip(), session_id.strip(), msg_id)
    return res


def store_checkpoint(
    objective: str,
    canvas_graph: str = "",
    state: str = "",
    decisions: str = "",
    modified_files: str = "",
    open_bugs: str = "",
    branch: str = "",
    workspace: str = "",
    session_id: str = "",
) -> dict[str, Any]:
    if not str(objective).strip():
        raise TdaiMemoryError("TDAI_OBJECTIVE_EMPTY")
    combined = "\n".join([objective, canvas_graph, state, decisions, modified_files, open_bugs])
    assert_no_secret(combined)
    ts = _now()
    parts = [
        "[AGY-CHECKPOINT]",
        f"TIMESTAMP: {ts}",
        f"OBJECTIVE: {objective.strip()}",
    ]
    if workspace.strip():
        parts.append(f"WORKSPACE: {workspace.strip()}")
    if branch.strip():
        parts.append(f"BRANCH: {branch.strip()}")
    if session_id.strip():
        parts.append(f"SESSION_ID: {session_id.strip()}")
    if state.strip():
        parts.append(f"STATE:\n{state.strip()}")
    if canvas_graph.strip():
        parts.append(f"[AGY-CANVAS]\n{canvas_graph.strip()}")
    if decisions.strip():
        parts.append(f"DECISIONS:\n{decisions.strip()}")
    if modified_files.strip():
        parts.append(f"MODIFIED_FILES:\n{modified_files.strip()}")
    if open_bugs.strip():
        parts.append(f"OPEN_BUGS:\n{open_bugs.strip()}")
    payload = "\n".join(parts)
    # Dedicated rolling working-state shelf in TencentDB (role="assistant" avoids redundant L2 lock contention)
    shelf_sid = f"ws-ck-{session_id.strip()}" if session_id.strip() else "ws-ck-active"
    res = _add_message(payload, session_id=shelf_sid, role="assistant")
    _rotate_working_shelf(shelf_sid, keep=1)
    msg_id = str((res.get("accepted_ids") or [""])[0])
    _record_session_event("checkpoint", payload, ts, workspace.strip(), session_id.strip(), msg_id)
    return res


def store_pulse(
    summary: str,
    branch: str = "",
    workspace: str = "",
    modified_files: list[str] | None = None,
    session_id: str = "",
    timeout: float = 5.0,
) -> dict[str, Any]:
    clean_summary = redact(summary).strip()[:1200]
    ts = _now()
    mod_list = (modified_files or [])[:20]
    mod_str = ", ".join(mod_list)

    # Anti-bloat deduplication: skip identical pulse for same session within 5 minutes
    try:
        con = _open_kb_db()
        try:
            row = con.execute(
                """
                SELECT timestamp, content FROM session_events
                WHERE kind = 'pulse' AND session_id = ?
                ORDER BY timestamp DESC, id DESC LIMIT 1
                """,
                (session_id.strip(),),
            ).fetchone()
            if row:
                prev_ts_s, prev_body = str(row[0] or ""), str(row[1] or "")
                try:
                    prev_dt = datetime.fromisoformat(prev_ts_s.replace("Z", "+00:00"))
                    age_s = (datetime.now(timezone.utc) - prev_dt).total_seconds()
                except Exception:
                    age_s = 9999.0
                if age_s < 300.0 and f"SUMMARY: {clean_summary}" in prev_body:
                    if (not mod_str and "MODIFIED_FILES:" not in prev_body) or (
                        mod_str and f"MODIFIED_FILES: {mod_str}" in prev_body
                    ):
                        return {"deduplicated": True, "skipped": True}
        finally:
            con.close()
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_client] store_pulse: {type(_exc).__name__}: {_exc}\n")

    parts = [
        "[AGY-PULSE]",
        f"TIMESTAMP: {ts}",
        f"WORKSPACE: {workspace or 'no-workspace'}",
        f"BRANCH: {branch or 'n/a'}",
        f"SESSION_ID: {session_id or 'unknown'}",
        f"SUMMARY: {clean_summary}",
    ]
    if mod_list:
        parts.append("MODIFIED_FILES: " + mod_str)
    payload = "\n".join(parts)
    # Phase M1 Isolation Fix: role="assistant" keeps pulses L0-searchable while rounds===0
    # in tdai-memory-core v2-router.ts:730 (ZERO L1/L2/L3 typo hallucination contamination).
    res = _add_message(payload, session_id="ws-pulse-feed", role="assistant", timeout=timeout)
    _rotate_working_shelf("ws-pulse-feed", keep=5, timeout=timeout)
    msg_id = str((res.get("accepted_ids") or [""])[0])
    _record_session_event("pulse", payload, ts, workspace or "no-workspace", session_id.strip(), msg_id)
    return res


def store_offload(
    ref_id: str,
    tool_name: str,
    raw_output: str,
    conversation_id: str = "",
    step_idx: int = -1,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """Chunked >8KB tool-output offload into TencentDB L0 with every message strictly <=8000 chars (0 HTTP 400)."""
    clean = redact(raw_output)
    total_chars = len(raw_output)
    # Keep up to 22.8k chars (3 chunks x 7600c) preserving head+tail so every /v3/conversation/add message stays <=8000c
    max_total = 22_800
    truncated_note = ""
    if len(clean) > max_total:
        head = clean[:12_000]
        tail = clean[-(max_total - 12_000 - 60) :]
        clean = head + "\n\n... [MIDDLE TRUNCATED IN OFFLOAD] ...\n\n" + tail
        truncated_note = f" (total_chars={total_chars})"
    ts = _now()
    chunk_body_cap = 7_500
    raw_chunks = [clean[i : i + chunk_body_cap] for i in range(0, len(clean), chunk_body_cap)] or [""]
    n_parts = len(raw_chunks)
    messages_payload: list[str] = []
    for idx, ch in enumerate(raw_chunks, 1):
        part_tag = f" part={idx}/{n_parts}" if n_parts > 1 else ""
        hdr = (
            f"[AGY-OFFLOAD] ref={ref_id}{part_tag} tool={tool_name} conv={conversation_id} step={step_idx}{truncated_note}\n"
            f"TIMESTAMP: {ts}\n\n"
        )
        messages_payload.append(_bound_conversation_content(hdr + ch, CONVERSATION_ADD_MAX_CHARS))
    # Phase M1 Isolation Fix: role="assistant" keeps raw tool offloads L0-searchable without polluting L1/L2/L3.
    res = _add_messages_batch(
        messages_payload,
        session_id=f"offload-{conversation_id[:12]}" if conversation_id else None,
        role="assistant",
        timeout=timeout,
    )
    msg_id = str((res.get("accepted_ids") or [""])[0])
    _record_session_event("offload", messages_payload[0][:1600], ts, "", conversation_id.strip(), msg_id)
    return res


def offload_get(
    ref_id_or_query: str,
    *,
    session_id: str = "",
    limit: int = 4,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """Retrieve offloaded tool output: checks `/v2/offload/query-mmd` first, then L0 `[AGY-OFFLOAD]` search."""
    q = str(ref_id_or_query or "").strip()
    out: dict[str, Any] = {"query": q, "mmd": [], "l0": [], "errors": []}
    cand_sid = session_id.strip()
    if not cand_sid:
        m = re.match(r"^offload-([a-zA-Z0-9_.-]+?)-s\d+$", q)
        if m:
            cand_sid = m.group(1)
    if cand_sid:
        try:
            mmd_resp = _post(
                "/v2/offload/query-mmd",
                {"session_id": re.sub(r"[^a-zA-Z0-9_.\-:]", "-", cand_sid)[:480], "limit": max(1, min(limit, 10))},
                timeout=min(timeout, 4.0),
            )
            mmd_data = mmd_resp.get("data")
            if isinstance(mmd_data, list):
                out["mmd"] = mmd_data
            elif isinstance(mmd_data, dict):
                out["mmd"] = mmd_data.get("items") or mmd_data.get("records") or ([mmd_data] if mmd_data else [])
        except TdaiMemoryError as exc:
            out["errors"].append(f"mmd:{exc}")

    search_q = q if "[AGY-OFFLOAD]" in q else f"[AGY-OFFLOAD] {q}"
    l0_res = recall(search_q, limit=limit, layers=("l0",), timeout=timeout, include_domains=False)
    out["l0"] = [
        item for item in (l0_res.get("l0") or [])
        if str(item.get("content") or "").strip()
    ]
    out["errors"].extend(l0_res.get("errors") or [])
    return out


def _post_knowledge(path: str, body: dict[str, Any], timeout: float = 4.0) -> dict[str, Any]:
    cfg = load_config()
    kn_base = cfg.get("knowledge_url", "http://127.0.0.1:8421").rstrip("/")
    req = urllib.request.Request(
        f"{kn_base}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-tdai-service-id": cfg.get("service_id", "default"),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def knowledge_search(query: str, limit: int = 6, timeout: float = 8.0) -> dict[str, Any]:
    """Unified LLM-Wiki search across local FTS5 `kb_cards`, live `:8421` MemoryKnowledge wikis, and `:8420` L0/L1/L2."""
    q = str(query or "").strip()
    if not q:
        raise TdaiMemoryError("TDAI_QUERY_EMPTY")
    n = max(1, min(int(limit), 20))
    cfg = load_config()

    wiki_cards = kb_lookup(q, category="wiki", limit=n)
    catalog_hits = list(wiki_cards.get("catalog_hits") or [])
    if len(catalog_hits) < n:
        all_cards = kb_lookup(q, limit=n)
        seen_ids = {h["card_id"] for h in catalog_hits}
        for h in all_cards.get("catalog_hits") or []:
            if h["card_id"] not in seen_ids:
                catalog_hits.append(h)
                seen_ids.add(h["card_id"])
            if len(catalog_hits) >= n:
                break

    mk_hits: list[dict[str, Any]] = []
    mk_errors: list[str] = []
    try:
        wlist = _post_knowledge("/v3/wiki/list", {"team_id": cfg["team_id"], "limit": 10}, timeout=min(timeout, 3.0))
        wikis = ((wlist.get("data") or {}).get("items") or [])
        for w in wikis[:5]:
            wid = str(w.get("wiki_id") or "").strip()
            if not wid or w.get("status") != "ready":
                continue
            try:
                sres = _post_knowledge(
                    "/v3/wiki/search",
                    {"wiki_id": wid, "query": q, "limit": min(n, 4)},
                    timeout=min(timeout, 3.0),
                )
                for hit in ((sres.get("data") or {}).get("results") or []):
                    if isinstance(hit, dict):
                        mk_hits.append({**hit, "wiki_id": wid, "wiki_name": w.get("name", wid)})
            except Exception as exc:
                mk_errors.append(f"wiki:{wid}:{exc}")
    except Exception as exc:
        mk_errors.append(f"knowledge_list:{exc}")

    tdai_hits = recall(q, limit=n, layers=("l0", "l1", "l2"), timeout=timeout, include_domains=True)
    return {
        "query": q,
        "catalog_hits": catalog_hits[:n],
        "memory_knowledge_hits": mk_hits[:n],
        "memory_knowledge_errors": mk_errors,
        "tencentdb_hits": tdai_hits,
    }


def knowledge_upsert(title: str, content: str, tags: str = "") -> dict[str, Any]:
    """Store a structured LLM-Wiki architecture entry cleanly in TencentDB L0/L1 + local FTS5 KB catalog."""
    assert_no_secret(title + "\n" + content)
    clean_title = title.strip()
    clean_tags = [t.strip() for t in tags.split(",") if t.strip()]
    slug = re.sub(r"[^a-z0-9]+", "-", clean_title.lower()).strip("-")[:64] or "wiki-entry"
    project = clean_tags[0] if clean_tags else "antigravity-wiki"
    try:
        return kb_card_upsert(
            card_id=f"wiki:{project}:{slug}",
            project=project,
            category="wiki",
            title=clean_title,
            keywords=",".join(clean_tags) or slug,
            summary=content.strip().splitlines()[0][:240] if content.strip() else clean_title,
            details=content.strip(),
            paths="",
        )
    except Exception:
        stored = store_fact(
            text=content,
            title=f"[AGY-WIKI] {clean_title}",
            tags=f"wiki,{tags}".strip(","),
        )
        return {"stored": stored}


def skill_publish(name: str, description: str, content: str, tags: str = "") -> dict[str, Any]:
    cfg = load_config()
    assert_no_secret(name + "\n" + description + "\n" + content)
    try:
        return _post(
            "/v3/skill/create",
            {
                **_identity(cfg),
                "name": name.strip(),
                "description": description.strip(),
                "content": content.strip(),
            },
        )
    except TdaiMemoryError as exc:
        fallback = store_fact(
            text=f"DESCRIPTION: {description.strip()}\n\n{content.strip()}",
            title=f"[AGY-RSI-SKILL] {name.strip()}",
            tags=f"rsi-skill,{tags}".strip(","),
        )
        return {"fallback": True, "reason": str(exc), "stored": fallback}


# ── Structured Knowledge Base (TencentDB L0/L1/L2/L3 + local SQLite FTS5 catalog) ──

_STOP_WORDS = {
    "the", "and", "for", "that", "this", "with", "from", "into", "what", "when", "where",
    "which", "have", "need", "like", "just", "all", "are", "was", "were", "will", "would",
    "should", "could", "about", "there", "their", "them", "then", "than", "here", "does",
    "actually", "really", "look", "looks", "something", "exact", "write", "through", "before",
    "after", "inside", "instead", "goes", "going", "only", "also", "been", "being", "some",
    "your", "our", "you", "can", "not", "but", "how", "why", "its", "it's", "use", "using",
}


def _open_kb_db() -> sqlite3.Connection:
    KB_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(KB_DB_PATH), timeout=10.0)
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=5000;")
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_cards (
            card_id TEXT PRIMARY KEY,
            project TEXT NOT NULL,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            keywords TEXT NOT NULL,
            summary TEXT NOT NULL,
            details TEXT NOT NULL,
            paths TEXT NOT NULL,
            tdai_msg_id TEXT DEFAULT '',
            updated_at TEXT NOT NULL
        );
        """
    )
    con.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(
            card_id UNINDEXED,
            project,
            category,
            title,
            keywords,
            summary,
            details,
            paths,
            tokenize='unicode61'
        );
        """
    )
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS csa_cards (
            csa_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            domain TEXT NOT NULL,
            when_to_use TEXT NOT NULL,
            architecture_shape TEXT NOT NULL,
            components_and_contracts TEXT NOT NULL,
            adaptation_checklist TEXT NOT NULL,
            boilerplate_paths TEXT NOT NULL,
            au_canon_refs TEXT NOT NULL,
            keywords TEXT NOT NULL,
            tdai_msg_id TEXT DEFAULT '',
            updated_at TEXT NOT NULL
        );
        """
    )
    con.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS csa_fts USING fts5(
            csa_id UNINDEXED,
            name,
            domain,
            keywords,
            when_to_use,
            architecture_shape,
            components_and_contracts,
            adaptation_checklist,
            boilerplate_paths,
            au_canon_refs,
            tokenize='unicode61'
        );
        """
    )
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS session_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            msg_id TEXT DEFAULT '',
            timestamp TEXT NOT NULL,
            workspace TEXT DEFAULT '',
            session_id TEXT DEFAULT '',
            content TEXT NOT NULL
        );
        """
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_session_events_kind_ts ON session_events(kind, timestamp DESC);"
    )
    return con


_EVENT_PREFIX_TO_KIND = {
    "[AGY-CHECKPOINT]": "checkpoint",
    "[AGY-PULSE]": "pulse",
    "[AGY-FACT]": "fact",
}
_EVENT_KIND_CAP = {
    "checkpoint": 80,
    "pulse": 80,
    "fact": 150,
    "offload": 80,
}
_TS_LINE_RE = re.compile(r"(?im)^timestamp\s*:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.+-]+Z?)\s*$")
_SID_LINE_RE = re.compile(r"(?im)^session_id\s*:\s*(\S+)\s*$")
_WS_LINE_RE = re.compile(r"(?im)^workspace\s*:\s*(\S+)\s*$")


def _extract_record_ts(item: dict[str, Any]) -> str:
    """Return an ISO-8601 UTC timestamp string suitable for chronological sorting (newest-first)."""
    content = str(item.get("content") or item.get("text") or "")
    m = _TS_LINE_RE.search(content)
    if m:
        return m.group(1)
    for k in ("timestamp", "updated_at", "created_at"):
        val = item.get(k)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _extract_record_sid(item: dict[str, Any]) -> str:
    """Extract canonical conversation UUID for strict session isolation.

    BUG-04 Fix: Chronological shelf messages carry `session_id="ws-ck-<conv_id>"` or `"ws-ck-active"`.
    Prefer the verbatim `SESSION_ID:` body header when `item.session_id` is a shelf wrapper, or strip
    the `ws-ck-` prefix so chronological shelf checkpoints are NEVER rejected by `own_items` filtering!
    """
    raw_sid = str(item.get("session_id") or "").strip()
    content = str(item.get("content") or item.get("text") or "")
    m = _SID_LINE_RE.search(content)
    body_sid = m.group(1).strip() if m else ""
    if raw_sid and not raw_sid.startswith("ws-"):
        return raw_sid
    if body_sid:
        return body_sid
    if raw_sid.startswith("ws-ck-") and raw_sid != "ws-ck-active":
        return raw_sid[len("ws-ck-") :].strip()
    return raw_sid


def _extract_record_ws(item: dict[str, Any]) -> str:
    ws = str(item.get("workspace") or "").strip()
    if ws:
        return ws
    content = str(item.get("content") or item.get("text") or "")
    m = _WS_LINE_RE.search(content)
    return m.group(1).strip() if m else ""


_META_HEADER_RE = re.compile(r"(?im)^(?:timestamp|workspace|branch|session_id|tags)\s*:.*$")


def _norm_body_key(content: str) -> str:
    """Normalize body ignoring volatile metadata headers so MCP & PostToolUse mirrors always merge cleanly."""
    stripped = _META_HEADER_RE.sub("", str(content or ""))
    return " ".join(stripped.split())[:180]


def _record_session_event(
    kind: str,
    content: str,
    timestamp: str,
    workspace: str = "",
    session_id: str = "",
    msg_id: str = "",
) -> None:
    """Best-effort local SQLite write so latest checkpoints/pulses/facts never depend on vector-search order."""
    try:
        clean_content = redact(content)
        bkey = _norm_body_key(clean_content)
        cap = _EVENT_KIND_CAP.get(kind, 120)
        con = _open_kb_db()
        try:
            # Deduplicate near-identical writes within last 10s (e.g. MCP + PostToolUse mirror)
            recent = con.execute(
                "SELECT id, msg_id, timestamp, content FROM session_events WHERE kind = ? ORDER BY id DESC LIMIT 3",
                (kind,),
            ).fetchall()
            for rid, rmid, rts, rbody in recent:
                if _norm_body_key(str(rbody or "")) == bkey:
                    try:
                        age = abs(
                            (
                                datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                                - datetime.fromisoformat(str(rts).replace("Z", "+00:00"))
                            ).total_seconds()
                        )
                    except Exception:
                        age = 999.0
                    if age < 15.0:
                        if msg_id and not rmid:
                            con.execute("UPDATE session_events SET msg_id = ? WHERE id = ?", (msg_id, rid))
                            con.commit()
                        return

            con.execute(
                """
                INSERT INTO session_events (kind, msg_id, timestamp, workspace, session_id, content)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (kind, msg_id, timestamp, workspace, session_id, clean_content),
            )
            con.execute(
                """
                DELETE FROM session_events
                WHERE kind = ? AND id NOT IN (
                    SELECT id FROM session_events WHERE kind = ? ORDER BY timestamp DESC, id DESC LIMIT ?
                )
                """,
                (kind, kind, cap),
            )
            con.commit()
        finally:
            con.close()
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_client] _record_session_event: {type(_exc).__name__}: {_exc}\n")


def mirror_session_event(
    kind: str,
    content: str,
    timestamp: str = "",
    workspace: str = "",
    session_id: str = "",
    msg_id: str = "",
) -> None:
    """Public hook-side SQLite mirror so long-running MCP processes never leave local index blind."""
    _record_session_event(
        kind=kind,
        content=content,
        timestamp=timestamp or _now(),
        workspace=workspace,
        session_id=session_id,
        msg_id=msg_id,
    )


def latest_l0_records(
    prefix: str,
    limit: int = 3,
    timeout: float = 4.0,
    session_id: str = "",
    workspace: str = "",
) -> list[dict[str, Any]]:
    """Return the strictly newest L0 records matching `prefix`, merged from local SQLite + TencentDB.

    When `session_id` or `workspace` is supplied, matching records are preferred first (newest-first)
    so parallel sessions never hijack another conversation's compaction recovery checkpoint.
    """
    n = max(1, min(int(limit), 30))
    kind = _EVENT_PREFIX_TO_KIND.get(prefix, "")
    merged: list[dict[str, Any]] = []

    if kind:
        try:
            con = _open_kb_db()
            try:
                rows = []
                # BUG-04 Fix: When session_id is known, query THIS session's rows directly FIRST so busy
                # parallel sessions can never push this session's newest checkpoint out of LIMIT 16.
                if session_id.strip():
                    rows.extend(
                        con.execute(
                            """
                            SELECT msg_id, timestamp, workspace, session_id, content
                            FROM session_events
                            WHERE kind = ? AND session_id = ?
                            ORDER BY timestamp DESC, id DESC
                            LIMIT ?
                            """,
                            (kind, session_id.strip(), max(n * 3, 12)),
                        ).fetchall()
                    )
                ws_want = workspace.strip()
                if ws_want and ws_want != "no-workspace" and (not session_id.strip() or prefix != "[AGY-CHECKPOINT]"):
                    rows.extend(
                        con.execute(
                            """
                            SELECT msg_id, timestamp, workspace, session_id, content
                            FROM session_events
                            WHERE kind = ? AND lower(workspace) = lower(?)
                            ORDER BY timestamp DESC, id DESC
                            LIMIT ?
                            """,
                            (kind, ws_want, max(n * 3, 12)),
                        ).fetchall()
                    )
                if not session_id.strip() or prefix != "[AGY-CHECKPOINT]":
                    rows.extend(
                        con.execute(
                            """
                            SELECT msg_id, timestamp, workspace, session_id, content
                            FROM session_events
                            WHERE kind = ?
                            ORDER BY timestamp DESC, id DESC
                            LIMIT ?
                            """,
                            (kind, max(n * 4, 16)),
                        ).fetchall()
                    )
                for mid, ts, ws, sid, body in rows:
                    if str(body).lstrip().startswith(prefix):
                        merged.append(
                            {
                                "id": mid or f"local-{kind}",
                                "timestamp": ts,
                                "workspace": ws,
                                "session_id": sid,
                                "content": redact(str(body)),
                            }
                        )
            finally:
                con.close()
        except Exception as _exc:
            sys.stderr.write(f"[tencentdb_client] latest_l0_records: {type(_exc).__name__}: {_exc}\n")

    # Chronological shelf queries (never dropped by vector similarity over weeks; fail-safe if :8420 unreachable)
    try:
        if prefix == "[AGY-CHECKPOINT]":
            shelf_sids = ([f"ws-ck-{session_id.strip()}"] if session_id.strip() else []) + ["ws-ck-active"]
            for ssid in shelf_sids:
                for item in _query_l0_chronological(ssid, limit=max(10, n * 3), timeout=timeout):
                    body = str(item.get("content") or "")
                    if body.lstrip().startswith(prefix):
                        merged.append(item)
        elif prefix == "[AGY-PULSE]":
            for item in _query_l0_chronological("ws-pulse-feed", limit=max(6, n * 2), timeout=timeout):
                body = str(item.get("content") or "")
                if body.lstrip().startswith(prefix):
                    merged.append(item)
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_client] latest_l0_records: {type(_exc).__name__}: {_exc}\n")

    try:
        res = recall(prefix, limit=max(30, n * 6), layers=("l0",), timeout=timeout, include_domains=False)
        for item in res.get("l0") or []:
            if not isinstance(item, dict):
                continue
            body = str(item.get("content") or "")
            if body.lstrip().startswith(prefix):
                merged.append(item)
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_client] latest_l0_records: {type(_exc).__name__}: {_exc}\n")

    # Deduplicate by msg_id or normalized content head (ignoring metadata header drift), keeping newest
    dedup: dict[str, dict[str, Any]] = {}
    for item in merged:
        mid = str(item.get("id") or "").strip()
        body_key = _norm_body_key(str(item.get("content") or ""))
        key = mid if (mid and not mid.startswith("local-")) else body_key
        if not key:
            continue
        ts = _extract_record_ts(item)
        prev = dedup.get(key)
        if prev is None or ts > _extract_record_ts(prev):
            dedup[key] = item

    # Secondary dedup by normalized body key so local mirror + TencentDB msg_id merge into 1 record
    by_body: dict[str, dict[str, Any]] = {}
    for item in dedup.values():
        bkey = _norm_body_key(str(item.get("content") or ""))
        prev = by_body.get(bkey)
        if prev is None:
            by_body[bkey] = item
        else:
            cur_is_msg = str(item.get("id") or "").startswith("msg-")
            prev_is_msg = str(prev.get("id") or "").startswith("msg-")
            if (cur_is_msg and not prev_is_msg) or (
                cur_is_msg == prev_is_msg and _extract_record_ts(item) > _extract_record_ts(prev)
            ):
                by_body[bkey] = item

    sid_want = session_id.strip()
    all_items = list(by_body.values())

    # STRICT SESSION ISOLATION FOR CHECKPOINTS:
    # When session_id is supplied for [AGY-CHECKPOINT], NEVER fall back to another session's checkpoint
    # (prevents EpochSeal / container-testing checkpoints from spilling into a parallel project /goal session).
    if prefix == "[AGY-CHECKPOINT]" and sid_want:
        own_items = [it for it in all_items if _extract_record_sid(it) == sid_want]
        own_items.sort(key=_extract_record_ts, reverse=True)
        return own_items[:n]

    ws_want = workspace.strip().lower()
    if ws_want == "no-workspace":
        ws_want = ""

    # Non-checkpoint feeds (e.g. workspace pulse) rank own session first, then matching workspace, then newest
    def _rank_key(item: dict[str, Any]) -> tuple[int, str]:
        it_sid = _extract_record_sid(item)
        it_ws = _extract_record_ws(item).lower()
        it_ts = _extract_record_ts(item)
        if sid_want and it_sid == sid_want:
            tier = 2
        elif ws_want and it_ws == ws_want:
            tier = 1
        else:
            tier = 0
        return (tier, it_ts)

    ranked = sorted(all_items, key=_rank_key, reverse=True)
    return ranked[:n]


def kb_card_upsert(
    card_id: str,
    project: str,
    category: str,
    title: str,
    keywords: str,
    summary: str,
    details: str,
    paths: str = "",
) -> dict[str, Any]:
    cid = re.sub(r"[^a-zA-Z0-9_.:/-]+", "-", card_id.strip()).strip("-")
    proj = project.strip()
    cat = category.strip().lower() or "architecture"
    if not cid or not proj or not title.strip() or not summary.strip():
        raise TdaiMemoryError("TDAI_KB_BAD_ARGS: card_id, project, title, and summary are required")

    combined = "\n".join([cid, proj, cat, title, keywords, summary, details, paths])
    assert_no_secret(combined)

    # 1. Push structured knowledge card into TencentDB L0 (embedded via nomic-embed + distilled to L1/L2/L3)
    ts = _now()
    payload = (
        f"[AGY-KB] id={cid} | project={proj} | category={cat}\n"
        f"TITLE: {title.strip()}\n"
        f"KEYWORDS: {keywords.strip()}\n"
        f"PATHS: {paths.strip() or 'n/a'}\n"
        f"SUMMARY: {summary.strip()}\n\n"
        f"{details.strip()}"
    )
    tdai_res = _add_message(payload, session_id=f"kb-{re.sub(r'[^a-z0-9-]+', '-', proj.lower()).strip('-')}", timeout=15.0)
    accepted = tdai_res.get("accepted_ids") or []
    msg_id = str(accepted[0]) if accepted else ""

    # 2. Upsert into local SQLite FTS5 catalog for instant exact-acronym + multi-term decomposition
    con = _open_kb_db()
    try:
        con.execute(
            """
            INSERT INTO kb_cards(card_id, project, category, title, keywords, summary, details, paths, tdai_msg_id, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(card_id) DO UPDATE SET
              project=excluded.project, category=excluded.category, title=excluded.title,
              keywords=excluded.keywords, summary=excluded.summary, details=excluded.details,
              paths=excluded.paths, tdai_msg_id=excluded.tdai_msg_id, updated_at=excluded.updated_at
            """,
            (cid, proj, cat, title.strip(), keywords.strip(), summary.strip(), details.strip(), paths.strip(), msg_id, ts),
        )
        con.execute("DELETE FROM kb_fts WHERE card_id=?", (cid,))
        con.execute(
            "INSERT INTO kb_fts(card_id, project, category, title, keywords, summary, details, paths) VALUES (?,?,?,?,?,?,?,?)",
            (cid, proj, cat, title.strip(), keywords.strip(), summary.strip(), details.strip(), paths.strip()),
        )
        con.commit()
    finally:
        con.close()

    return {"ok": True, "card_id": cid, "project": proj, "category": cat, "tdai_msg_id": msg_id}


def _extract_query_terms(query: str) -> list[str]:
    raw = re.findall(r"[A-Za-z0-9][A-Za-z0-9_./-]{1,}", query)
    terms: list[str] = []
    seen: set[str] = set()
    for tok in raw:
        low = tok.lower()
        if low in _STOP_WORDS or len(low) < 2:
            continue
        if low not in seen:
            seen.add(low)
            terms.append(tok)
    return terms[:24]


def _build_fts5_or_expr(terms: list[str]) -> str:
    """Safely quote FTS5 terms (especially reserved operators AND/OR/NOT/NEAR) to prevent SQLite syntax crashes."""
    parts: list[str] = []
    for t in terms:
        clean = t.replace('"', "").strip()
        if not clean:
            continue
        if clean.upper() in _FTS5_RESERVED:
            parts.append(f'"{clean}"')
        elif re.fullmatch(r"[A-Za-z0-9]+", clean) and len(clean) >= 4:
            parts.append(f'"{clean}"*')
        else:
            parts.append(f'"{clean}"')
    return " OR ".join(parts)


def kb_lookup(query: str, project: str = "", category: str = "", limit: int = 10) -> dict[str, Any]:
    q = str(query).strip()
    if not q:
        raise TdaiMemoryError("TDAI_QUERY_EMPTY")
    n = max(1, min(int(limit), 30))
    terms = _extract_query_terms(q)
    fts_hits: list[dict[str, Any]] = []

    # 1. Exact/BM25 multi-term FTS5 search over structured KB catalog
    if KB_DB_PATH.exists():
        con = _open_kb_db()
        try:
            # Build OR query across extracted terms so compound multi-project sentences hit EVERY mentioned system
            fts_expr = _build_fts5_or_expr(terms)
            if fts_expr:
                sql = (
                    "SELECT c.card_id, c.project, c.category, c.title, c.keywords, c.summary, c.details, c.paths, "
                    "bm25(kb_fts, 0.0, 2.0, 1.5, 4.0, 5.0, 3.0, 1.0, 2.0) AS rank "
                    "FROM kb_fts JOIN kb_cards c ON c.card_id = kb_fts.card_id "
                    "WHERE kb_fts MATCH ?"
                )
                params: list[Any] = [fts_expr]
                if project.strip():
                    sql += " AND lower(c.project) LIKE ?"
                    params.append(f"%{project.strip().lower()}%")
                if category.strip():
                    sql += " AND lower(c.category) = ?"
                    params.append(category.strip().lower())
                sql += " ORDER BY rank ASC LIMIT ?"
                params.append(n)
                for row in con.execute(sql, params):
                    # Count how many distinct query terms appear in this card for crisp relevance reporting
                    hay = f"{row[1]} {row[3]} {row[4]} {row[5]} {row[6]} {row[7]}".lower()
                    matched = [t for t in terms if t.lower() in hay]
                    fts_hits.append(
                        {
                            "card_id": row[0],
                            "project": row[1],
                            "category": row[2],
                            "title": row[3],
                            "keywords": row[4],
                            "summary": redact(row[5]),
                            "details": redact(row[6])[:1600],
                            "paths": row[7],
                            "matched_terms": matched,
                            "bm25": round(float(row[8]), 3),
                        }
                    )
        finally:
            con.close()

    # 2. TencentDB semantic vector + hybrid recall (L0 + L1 + L2) — exclude working-state checkpoints/pulses
    semantic_query = f"[AGY-KB] {project} {q}".strip()
    tdai_hits = recall(semantic_query, limit=min(n + 4, 14), layers=("l0", "l1", "l2"), timeout=10.0)
    tdai_hits["l0"] = [
        item
        for item in (tdai_hits.get("l0") or [])
        if not str((item or {}).get("content") or "").lstrip().startswith(("[AGY-CHECKPOINT]", "[AGY-PULSE]"))
    ][: min(n, 8)]
    return {
        "query": q,
        "terms_extracted": terms,
        "catalog_hits": fts_hits,
        "tencentdb_hits": tdai_hits,
    }


def kb_catalog(project: str = "") -> dict[str, Any]:
    if not KB_DB_PATH.exists():
        return {"total_cards": 0, "projects": {}, "db_path": str(KB_DB_PATH)}
    con = _open_kb_db()
    try:
        where = ""
        params: list[Any] = []
        if project.strip():
            where = " WHERE lower(project) LIKE ?"
            params.append(f"%{project.strip().lower()}%")
        total = con.execute(f"SELECT COUNT(*) FROM kb_cards{where}", params).fetchone()[0]
        by_proj: dict[str, dict[str, Any]] = {}
        for proj, cat, cnt in con.execute(
            f"SELECT project, category, COUNT(*) FROM kb_cards{where} GROUP BY project, category ORDER BY project, category",
            params,
        ):
            entry = by_proj.setdefault(proj, {"total": 0, "categories": {}, "sample_cards": []})
            entry["total"] += cnt
            entry["categories"][cat] = cnt
        for proj in by_proj:
            rows = con.execute(
                "SELECT card_id, title, keywords FROM kb_cards WHERE project=? ORDER BY updated_at DESC LIMIT 6",
                (proj,),
            ).fetchall()
            by_proj[proj]["sample_cards"] = [{"card_id": r[0], "title": r[1], "keywords": r[2]} for r in rows]
        return {"total_cards": total, "projects": by_proj, "db_path": str(KB_DB_PATH)}
    finally:
        con.close()


def csa_upsert(
    csa_id: str,
    name: str,
    domain: str,
    when_to_use: str,
    architecture_shape: str,
    components_and_contracts: str,
    adaptation_checklist: str,
    boilerplate_paths: str,
    au_canon_refs: str = "",
    keywords: str = "",
) -> dict[str, Any]:
    """Upsert a First-Class Canonical Software Architecture (CSA) runtime template into TencentDB + FTS5 catalog."""
    cid = re.sub(r"[^a-zA-Z0-9_.:/-]+", "-", csa_id.strip().lower()).strip("-")
    if not cid or not name.strip() or not domain.strip() or not when_to_use.strip() or not architecture_shape.strip():
        raise TdaiMemoryError("TDAI_CSA_BAD_ARGS: csa_id, name, domain, when_to_use, and architecture_shape are required")

    combined = "\n".join(
        [cid, name, domain, when_to_use, architecture_shape, components_and_contracts, adaptation_checklist, boilerplate_paths, au_canon_refs, keywords]
    )
    assert_no_secret(combined)

    ts = _now()
    payload = (
        f"[AGY-CSA] id={cid} | name={name.strip()} | domain={domain.strip()}\n"
        f"KEYWORDS: {keywords.strip()}\n"
        f"BOILERPLATE_PATHS: {boilerplate_paths.strip()}\n"
        f"AU_CANON_REFS: {au_canon_refs.strip() or 'n/a'}\n"
        f"WHEN_TO_USE: {when_to_use.strip()}\n"
        f"ARCHITECTURE_SHAPE: {architecture_shape.strip()}\n"
        f"COMPONENTS_AND_CONTRACTS: {components_and_contracts.strip()}\n"
        f"ADAPTATION_CHECKLIST: {adaptation_checklist.strip()}"
    )
    tdai_res = _add_message(payload, session_id=f"csa-{cid}", timeout=15.0)
    accepted = tdai_res.get("accepted_ids") or []
    msg_id = str(accepted[0]) if accepted else ""

    con = _open_kb_db()
    try:
        con.execute(
            """
            INSERT INTO csa_cards(
                csa_id, name, domain, when_to_use, architecture_shape, components_and_contracts,
                adaptation_checklist, boilerplate_paths, au_canon_refs, keywords, tdai_msg_id, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(csa_id) DO UPDATE SET
              name=excluded.name, domain=excluded.domain, when_to_use=excluded.when_to_use,
              architecture_shape=excluded.architecture_shape, components_and_contracts=excluded.components_and_contracts,
              adaptation_checklist=excluded.adaptation_checklist, boilerplate_paths=excluded.boilerplate_paths,
              au_canon_refs=excluded.au_canon_refs, keywords=excluded.keywords,
              tdai_msg_id=excluded.tdai_msg_id, updated_at=excluded.updated_at
            """,
            (
                cid, name.strip(), domain.strip(), when_to_use.strip(), architecture_shape.strip(),
                components_and_contracts.strip(), adaptation_checklist.strip(), boilerplate_paths.strip(),
                au_canon_refs.strip(), keywords.strip(), msg_id, ts,
            ),
        )
        con.execute("DELETE FROM csa_fts WHERE csa_id=?", (cid,))
        con.execute(
            """INSERT INTO csa_fts(
                csa_id, name, domain, keywords, when_to_use, architecture_shape,
                components_and_contracts, adaptation_checklist, boilerplate_paths, au_canon_refs
            ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                cid, name.strip(), domain.strip(), keywords.strip(), when_to_use.strip(),
                architecture_shape.strip(), components_and_contracts.strip(), adaptation_checklist.strip(),
                boilerplate_paths.strip(), au_canon_refs.strip(),
            ),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "csa_id": cid, "name": name.strip(), "domain": domain.strip(), "tdai_msg_id": msg_id}


def csa_lookup(query: str, domain: str = "", limit: int = 8) -> dict[str, Any]:
    """Lookup First-Class Canonical Software Architectures (CSA) via exact/BM25 FTS5 + TencentDB semantic recall."""
    q = str(query).strip()
    if not q:
        raise TdaiMemoryError("TDAI_QUERY_EMPTY")
    n = max(1, min(int(limit), 20))
    terms = _extract_query_terms(q)
    hits: list[dict[str, Any]] = []
    if KB_DB_PATH.exists():
        con = _open_kb_db()
        try:
            fts_expr = _build_fts5_or_expr(terms)
            if fts_expr:
                sql = (
                    "SELECT c.csa_id, c.name, c.domain, c.when_to_use, c.architecture_shape, "
                    "c.components_and_contracts, c.adaptation_checklist, c.boilerplate_paths, c.au_canon_refs, c.keywords, "
                    "bm25(csa_fts, 0.0, 5.0, 3.0, 5.0, 3.0, 2.5, 2.0, 1.5, 2.0, 2.0) AS rank "
                    "FROM csa_fts JOIN csa_cards c ON c.csa_id = csa_fts.csa_id WHERE csa_fts MATCH ?"
                )
                params: list[Any] = [fts_expr]
                if domain.strip():
                    sql += " AND lower(c.domain) LIKE ?"
                    params.append(f"%{domain.strip().lower()}%")
                sql += " ORDER BY rank ASC LIMIT ?"
                params.append(n)
                for row in con.execute(sql, params):
                    hits.append(
                        {
                            "csa_id": row[0],
                            "name": row[1],
                            "domain": row[2],
                            "when_to_use": redact(row[3]),
                            "architecture_shape": redact(row[4]),
                            "components_and_contracts": redact(row[5])[:1600],
                            "adaptation_checklist": redact(row[6])[:1000],
                            "boilerplate_paths": row[7],
                            "au_canon_refs": row[8],
                            "keywords": row[9],
                            "bm25": round(float(row[10]), 3),
                        }
                    )
        finally:
            con.close()
    tdai_hits = recall(f"[AGY-CSA] {domain} {q}".strip(), limit=min(n, 6), layers=("l0", "l1", "l2"), timeout=10.0)
    return {"query": q, "terms_extracted": terms, "csa_hits": hits, "tencentdb_hits": tdai_hits}


def csa_list(domain: str = "") -> dict[str, Any]:
    if not KB_DB_PATH.exists():
        return {"total_csas": 0, "csas": []}
    con = _open_kb_db()
    try:
        where = ""
        params: list[Any] = []
        if domain.strip():
            where = " WHERE lower(domain) LIKE ?"
            params.append(f"%{domain.strip().lower()}%")
        rows = con.execute(
            f"SELECT csa_id, name, domain, when_to_use, boilerplate_paths, au_canon_refs, keywords FROM csa_cards{where} ORDER BY domain, csa_id",
            params,
        ).fetchall()
        return {
            "total_csas": len(rows),
            "csas": [
                {
                    "csa_id": r[0],
                    "name": r[1],
                    "domain": r[2],
                    "when_to_use": r[3][:220],
                    "boilerplate_paths": r[4],
                    "au_canon_refs": r[5],
                    "keywords": r[6],
                }
                for r in rows
            ],
        }
    finally:
        con.close()

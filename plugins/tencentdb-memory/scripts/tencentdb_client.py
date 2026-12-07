"""Isolated Antigravity TencentDB Agent Memory client.

Uses ~/.gemini/config/tdai-identity.json (dedicated antigravity-swe team/agent/task)
so Antigravity memory never collides with or pollutes other harnesses.
Secrets are read from disk on demand and never logged or written to memory.
"""
from __future__ import annotations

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

CONFIG_PATH = Path(
    os.environ.get("AGY_TDAI_IDENTITY_PATH", "~/.gemini/config/tdai-identity.json")
).expanduser()
KB_DB_PATH = Path(
    os.environ.get("AGY_TDAI_KB_DB_PATH", "~/.gemini/config/state/tdai-kb-catalog.sqlite")
).expanduser()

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


def _identity(cfg: dict[str, Any]) -> dict[str, str]:
    return {
        "team_id": cfg["team_id"],
        "agent_id": cfg["agent_id"],
        "user_id": cfg["user_id"],
    }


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


def git_context(cwd: str | None = None) -> dict[str, Any]:
    root = str(cwd or os.getcwd()).strip()
    if not root or root.startswith(("/proc/", "/sys/", "/dev/")) or root in ("/proc", "/sys", "/dev"):
        return {"cwd": "", "branch": "", "workspace": "no-workspace", "modified": []}
    info: dict[str, Any] = {"cwd": root, "branch": "", "workspace": Path(root).name or "no-workspace", "modified": []}
    try:
        r = subprocess.run(
            ["git", "-C", root, "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if r.returncode == 0:
            info["branch"] = r.stdout.strip()
        r2 = subprocess.run(
            ["git", "-C", root, "status", "--short"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if r2.returncode == 0:
            lines = [ln.strip() for ln in r2.stdout.splitlines() if ln.strip()]
            info["modified"] = lines[:30]
    except (PermissionError, OSError, Exception):
        pass
    return info


def health() -> dict[str, Any]:
    cfg = load_config()
    core_h = _get(cfg["core"].rstrip("/") + "/health")
    kn_url = cfg.get("knowledge_url", "http://127.0.0.1:8421").rstrip("/")
    kn_h = _get(kn_url + "/health", timeout=1.5)
    return {
        "core": core_h,
        "knowledge": kn_h,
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


def recall(
    query: str,
    limit: int = 8,
    layers: Iterable[str] = ("l0", "l1", "l2", "l3"),
    timeout: float = 12.0,
) -> dict[str, Any]:
    cfg = load_config()
    q = str(query).strip()
    if not q:
        raise TdaiMemoryError("TDAI_QUERY_EMPTY")
    n = max(1, min(int(limit), 50))
    base = _identity(cfg)
    layer_set = {x.lower().strip() for x in layers}
    out: dict[str, Any] = {"query": q, "l0": [], "l1": [], "l2": [], "l3": [], "errors": []}

    if "l0" in layer_set:
        try:
            out["l0"] = (
                _post("/v3/conversation/search", {**base, "query": q, "limit": n}, timeout=timeout)
                .get("data", {})
                .get("messages", [])
            )
        except TdaiMemoryError as exc:
            out["errors"].append(str(exc))

    if "l1" in layer_set:
        try:
            out["l1"] = (
                _post("/v3/atomic/search", {**base, "query": q, "limit": n}, timeout=timeout)
                .get("data", {})
                .get("items", [])
            )
        except TdaiMemoryError as exc:
            out["errors"].append(str(exc))

    if "l2" in layer_set:
        try:
            out["l2"] = (
                _post("/v3/scenario/ls", base, timeout=timeout)
                .get("data", {})
                .get("entries", [])
            )
        except TdaiMemoryError as exc:
            out["errors"].append(str(exc))

    if "l3" in layer_set:
        try:
            out["l3"] = [_post("/v3/core/read", base, timeout=timeout).get("data", {})]
        except TdaiMemoryError as exc:
            out["errors"].append(str(exc))

    for layer in ("l0", "l1", "l2", "l3"):
        for item in out[layer]:
            if isinstance(item, dict):
                for field in ("content", "text", "message", "summary"):
                    if isinstance(item.get(field), str):
                        item[field] = redact(item[field])
    return out


def _add_message(content: str, session_id: str | None = None, role: str = "user", timeout: float = 12.0) -> dict[str, Any]:
    cfg = load_config()
    body = {
        **_identity(cfg),
        "session_id": (session_id or "").strip() or cfg.get("default_session_id", "antigravity-shared-workspace"),
        "messages": [{"role": role, "content": content, "timestamp": _now()}],
    }
    return _post("/v3/conversation/add", body, timeout=timeout).get("data", {})


def _query_l0_chronological(session_id: str, limit: int = 10, timeout: float = 4.0) -> list[dict[str, Any]]:
    """Chronological paginated L0 read for a dedicated working-state shelf."""
    cfg = load_config()
    try:
        data = _post(
            "/v3/conversation/query",
            {**_identity(cfg), "session_id": session_id, "limit": max(1, min(limit, 50)), "offset": 0},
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
            _post("/v3/conversation/delete", {**_identity(cfg), "message_ids": stale_ids}, timeout=timeout)
        except Exception:
            pass


def store_fact(
    text: str,
    title: str = "",
    tags: str = "",
    branch: str = "",
    workspace: str = "",
    session_id: str = "",
    category: str = "",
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
    res = _add_message(payload, session_id=session_id)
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
    # Dedicated rolling working-state shelf in TencentDB (overwritten in-place via rotation, NEVER pollutes reference library)
    shelf_sid = f"ws-ck-{session_id.strip()}" if session_id.strip() else "ws-ck-active"
    res = _add_message(payload, session_id=shelf_sid)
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
    except Exception:
        pass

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
    clean = redact(raw_output)
    # Keep up to 24k chars per offloaded chunk to stay well within gateway limits
    truncated_note = ""
    if len(clean) > 24000:
        head = clean[:12000]
        tail = clean[-10000:]
        clean = head + "\n\n... [MIDDLE TRUNCATED IN OFFLOAD] ...\n\n" + tail
        truncated_note = f" (total_chars={len(raw_output)})"
    ts = _now()
    payload = (
        f"[AGY-OFFLOAD] ref={ref_id} tool={tool_name} conv={conversation_id} step={step_idx}{truncated_note}\n"
        f"TIMESTAMP: {ts}\n\n"
        f"{clean}"
    )
    # Phase M1 Isolation Fix: role="assistant" keeps raw tool offloads L0-searchable without polluting L1/L2/L3.
    res = _add_message(payload, session_id=f"offload-{conversation_id[:12]}" if conversation_id else None, role="assistant", timeout=timeout)
    msg_id = str((res.get("accepted_ids") or [""])[0])
    _record_session_event("offload", payload[:1600], ts, "", conversation_id.strip(), msg_id)
    return res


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
    except Exception:
        pass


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
        except Exception:
            pass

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
    except Exception:
        pass

    try:
        res = recall(prefix, limit=max(30, n * 6), layers=("l0",), timeout=timeout)
        for item in res.get("l0") or []:
            if not isinstance(item, dict):
                continue
            body = str(item.get("content") or "")
            if body.lstrip().startswith(prefix):
                merged.append(item)
    except Exception:
        pass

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
    # (prevents EpochSeal / container-testing checkpoints from spilling into a parallel example-project /goal session).
    if prefix == "[AGY-CHECKPOINT]" and sid_want:
        own_items = [it for it in all_items if _extract_record_sid(it) == sid_want]
        own_items.sort(key=_extract_record_ts, reverse=True)
        return own_items[:n]

    # Non-checkpoint feeds (e.g. workspace pulse) still rank own session newest-first
    def _rank_key(item: dict[str, Any]) -> tuple[int, str]:
        it_sid = _extract_record_sid(item)
        it_ts = _extract_record_ts(item)
        tier = 2 if (sid_want and it_sid == sid_want) else 0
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
            if terms:
                fts_parts: list[str] = []
                for t in terms:
                    clean = t.replace('"', "")
                    if re.fullmatch(r"[A-Za-z0-9]+", clean) and len(clean) >= 4:
                        fts_parts.append(f"{clean}*")
                    else:
                        fts_parts.append(f'"{clean}"')
                fts_expr = " OR ".join(fts_parts)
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
            if terms:
                fts_parts = [
                    f"{t.replace(chr(34), '')}*" if re.fullmatch(r"[A-Za-z0-9]+", t) and len(t) >= 4 else f'"{t.replace(chr(34), "")}"'
                    for t in terms
                ]
                sql = (
                    "SELECT c.csa_id, c.name, c.domain, c.when_to_use, c.architecture_shape, "
                    "c.components_and_contracts, c.adaptation_checklist, c.boilerplate_paths, c.au_canon_refs, c.keywords, "
                    "bm25(csa_fts, 0.0, 5.0, 3.0, 5.0, 3.0, 2.5, 2.0, 1.5, 2.0, 2.0) AS rank "
                    "FROM csa_fts JOIN csa_cards c ON c.csa_id = csa_fts.csa_id WHERE csa_fts MATCH ?"
                )
                params: list[Any] = [" OR ".join(fts_parts)]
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

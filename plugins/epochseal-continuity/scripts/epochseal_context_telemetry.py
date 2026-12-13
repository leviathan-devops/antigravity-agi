#!/usr/bin/env python3
"""context_telemetry.py — Shared transcript, compaction, and working-memory telemetry for Antigravity.

Single source of truth used by:
  - tdai_hook.py (PreInvocation SnapCompact, Pre-Compaction SnapFlush, Working-Memory Cadence)
  - agy-context-status.py (CLI /context diagnostic output)
"""
from __future__ import annotations
import sys

import glob
import json
import os
import re
import sqlite3
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BRAIN_DIR = Path(os.environ.get("AGY_BRAIN_DIR", str(Path.home() / ".gemini/antigravity/brain")))
SKILLS_DIR = Path(os.environ.get("AGY_SKILLS_DIR", str(Path.home() / ".gemini/config/skills")))
AGENTS_MD = Path(os.environ.get("AGY_AGENTS_MD", str(Path.home() / ".gemini/config/AGENTS.md")))
VERIFY_DB = Path(os.environ.get("AGY_VERIFY_GATE_DB", str(Path.home() / ".gemini/config/state/verify_gate.sqlite")))
EPOCH_DB = Path(os.environ.get("AGY_EPOCH_CONTINUITY_DB", str(Path.home() / ".gemini/config/state/epoch_continuity.sqlite")))
KB_DB = Path(os.environ.get("AGY_TDAI_KB_DB_PATH", str(Path.home() / ".gemini/config/state/tdai-kb-catalog.sqlite")))
THREADS_DB = Path(os.environ.get("AGY_THREADS_DB", str(Path(os.environ.get("AGY_DATA_ROOT", str(Path.home() / ".antigravity-agi/data"))) / "threads/store.sqlite"))).expanduser()
AETHER_RO_THREADS_DB = Path(os.environ.get("AETHER_THREADS_RO_DB", str(Path.home() / ".omp/threads/store.sqlite")))
HOOK_STATE_FILE = Path(os.environ.get("AGY_HOOK_STATE_FILE", str(Path.home() / ".gemini/config/state/tdai-hook-state.json")))

WINDOW_MAX_TOKENS = 1_000_000
DESKTOP_DEFAULT_COMPACT_TOKENS = 512_000  # Empirically measured across 14/14 Gemini 4 Desktop compactions (~483K-513K)
BASE_SYSTEM_OVERHEAD_TOKENS = 38_000
CLI_ENV_CONF_PATH = Path.home() / ".config/environment.d/90-antigravity.conf"


def _read_env_d_override() -> str:
    try:
        if CLI_ENV_CONF_PATH.exists():
            for line in CLI_ENV_CONF_PATH.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s.startswith("AGY_CLI_AUTO_COMPACT_OVERRIDE="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_context_telemetry] _read_env_d_override: {type(_exc).__name__}: {_exc}\n")
    return ""


def _parse_token_spec(raw: str, window_limit: int) -> int | None:
    u = (raw or "").strip().upper()
    if not u:
        return None
    try:
        if u.endswith("%"):
            pct = float(u[:-1])
            if 10.0 <= pct <= 99.0:
                return int(round(window_limit * (pct / 100.0)))
        elif u.endswith("M"):
            tok = int(round(float(u[:-1]) * 1_000_000))
            if 50_000 <= tok <= window_limit:
                return tok
        elif u.endswith("K"):
            tok = int(round(float(u[:-1]) * 1_000))
            if 50_000 <= tok <= window_limit:
                return tok
        else:
            tok = int(float(u))
            if 50_000 <= tok <= window_limit:
                return tok
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_context_telemetry] _parse_token_spec: {type(_exc).__name__}: {_exc}\n")
        return None
    return None


def _is_desktop_runtime(transcript_path: str | Path | None = None) -> bool:
    """True when running inside Antigravity Desktop GUI (where CLI auto-compact overrides are ignored).

    systemd `environment.d/90-antigravity.conf` exports `AGY_CLI_AUTO_COMPACT_OVERRIDE=950K` into the
    entire user desktop session, but Electron Desktop ignores it and compacts at ~503K–512K.
    Honoring 950K in Desktop keeps EpochSealFSM permanently in CRUISING (52%) and silently disables
    VIRTUAL_PRE_COMPACT / SNAPFLUSH (BUG-01).
    """
    if os.environ.get("AGY_FORCE_DESKTOP_COMPACT_OVERRIDE") == "1":
        return False
    if os.environ.get("AGY_CLI_SESSION") or os.environ.get("AGY_CT_SANDBOX"):
        return False
    tp_str = str(transcript_path or "")
    if "antigravity-cli" in tp_str:
        return False
    if os.environ.get("AGY_REQUIRE_AUTHENTICATED_UI_BOOTSTRAP"):
        return True
    if os.environ.get("AGY_BROWSER_ACTIVE_PORT_FILE"):
        return True
    if "/.gemini/antigravity/brain/" in tp_str and not os.environ.get("AGY_CLI_SESSION"):
        return True
    return False


def _empirical_session_ceiling(
    session_id: str,
    db_path: Path | None = None,
) -> tuple[int | None, int]:
    """Self-calibrate compaction ceiling from a session's own historical `epoch_ledger.pre_tokens`.

    When a session has >= 2 recorded real compactions (`pre_tokens >= 150_000`), returns
    `(int(median(last_5_valid) * 1.02), median_pre)` so ceiling drift is mathematically impossible.
    """
    sid = (session_id or "").strip()
    if not sid:
        return None, 0
    target = Path(db_path) if db_path else Path(os.environ.get("AGY_EPOCH_CONTINUITY_DB", str(EPOCH_DB)))
    if not target.is_file():
        return None, 0
    try:
        con = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=1.5)
        try:
            rows = con.execute(
                """
                SELECT pre_tokens FROM epoch_ledger
                WHERE session_id = ? AND pre_tokens >= 150000
                ORDER BY epoch_num DESC
                LIMIT 5
                """,
                (sid,),
            ).fetchall()
        finally:
            con.close()
        vals = [int(r[0]) for r in rows if r and int(r[0]) >= 150_000]
        if len(vals) >= 2:
            med = int(round(statistics.median(vals)))
            cal = int(round(med * 1.02))
            if cal >= 180_000:
                return cal, med
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_context_telemetry] _empirical_session_ceiling: {type(_exc).__name__}: {_exc}\n")
    return None, 0


def resolve_effective_compact_tokens(
    window_limit: int = WINDOW_MAX_TOKENS,
    transcript_path: str | Path | None = None,
    session_id: str = "",
    db_path: Path | None = None,
) -> tuple[int, str]:
    """Return (effective_auto_compact_tokens, source_label).

    BUG-01 Fix:
      1) Honors `AGY_CLI_AUTO_COMPACT_OVERRIDE` ONLY in real CLI / sandbox sessions (NEVER when leaked
         from systemd `environment.d` into Antigravity Desktop where Desktop compacts at ~503K–512K).
      2) Empirically self-calibrates against `epoch_ledger.pre_tokens` median when >= 2 prior
         compactions exist for `session_id` so ceiling drift can never silence VIRTUAL_PRE_COMPACT.
    """
    desktop = _is_desktop_runtime(transcript_path)
    raw = str(os.environ.get("AGY_CLI_AUTO_COMPACT_OVERRIDE") or "").strip()
    source = "env:AGY_CLI_AUTO_COMPACT_OVERRIDE"
    resolved: int | None = None
    label = ""

    if not desktop:
        if not raw and (os.environ.get("AGY_CLI_SESSION") or os.environ.get("AGY_CT_SANDBOX")):
            raw = _read_env_d_override()
            source = "env.d:AGY_CLI_AUTO_COMPACT_OVERRIDE"
        if raw:
            parsed = _parse_token_spec(raw, window_limit)
            if parsed is not None:
                resolved = parsed
                label = f"{source}={raw}"

    if resolved is None:
        resolved = min(DESKTOP_DEFAULT_COMPACT_TOKENS, int(round(window_limit * 0.85)))
        label = (
            "desktop-default(~512K,cli-override-ignored)"
            if (desktop and raw)
            else "desktop-default(~512K)"
        )

    # Empirical self-calibration from this session's own observed compaction history
    emp_ceil, emp_med = _empirical_session_ceiling(session_id, db_path=db_path)
    if emp_ceil is not None and emp_ceil < resolved:
        resolved = emp_ceil
        label = f"{label}|empirical-median({emp_med // 1000}K->ceil={resolved // 1000}K)"

    return resolved, label

COMPACTION_STEP_TYPES = {
    "CHECKPOINT",
    "CORTEX_STEP_TYPE_CHECKPOINT",
    "CONVERSATION_COMPACTED",
    "COMPACTION",
}

_TS_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::(\d{2}))?")
_SAFE_CONV_RE = re.compile(r"^[a-zA-Z0-9_-]{1,128}$")


def find_transcript(conv_arg: str | None = None, primary_only: bool = False) -> Path | None:
    """Locate a transcript.jsonl by validated conversationId or newest modified transcript."""
    if conv_arg and _SAFE_CONV_RE.match(conv_arg.strip()):
        p = BRAIN_DIR / conv_arg.strip() / ".system_generated/logs/transcript.jsonl"
        if p.exists():
            return p
    cands = sorted(
        glob.glob(str(BRAIN_DIR / "*" / ".system_generated/logs/transcript.jsonl")),
        key=lambda x: os.path.getmtime(x),
        reverse=True,
    )
    if not cands:
        return None
    if not primary_only:
        return Path(cands[0])
    for c in cands[:25]:
        cp = Path(c)
        if not is_subagent_transcript(cp):
            return cp
    return Path(cands[0])


def is_subagent_transcript(transcript_path: str | Path) -> bool:
    """True iff step 0 originated from SYSTEM_SDK/SYSTEM rather than USER_EXPLICIT."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return False
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            first = fh.readline().strip()
        if not first:
            return False
        obj = json.loads(first)
        return str(obj.get("source") or "") != "USER_EXPLICIT" and str(obj.get("type") or "") != "USER_INPUT"
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_context_telemetry] is_subagent_transcript: {type(_exc).__name__}: {_exc}\n")
        return False


def _is_compaction_step(obj: dict[str, Any]) -> bool:
    step_type = str(obj.get("type") or "").upper()
    if step_type in COMPACTION_STEP_TYPES or "COMPACT" in step_type:
        return True
    # Only treat CONTEXT_SUMMARY content as compaction when emitted by SYSTEM
    if str(obj.get("source") or "").upper() == "SYSTEM":
        content = str(obj.get("content") or "")
        if "<CONTEXT_SUMMARY>" in content:
            return True
    return False


def analyze_transcript(transcript_path: str | Path, window_limit: int = WINDOW_MAX_TOKENS) -> dict[str, Any]:
    """Compute accurate post-CHECKPOINT active context window metrics from transcript.jsonl."""
    p = Path(transcript_path) if transcript_path else None
    conv_id = ""
    if p and len(p.parents) >= 3:
        conv_id = p.parents[2].name

    rules_tokens = (AGENTS_MD.stat().st_size // 4) if AGENTS_MD.exists() else 0
    skills_count = len(list(SKILLS_DIR.glob("*/SKILL.md"))) if SKILLS_DIR.exists() else 0
    overhead_tokens = BASE_SYSTEM_OVERHEAD_TOKENS + rules_tokens

    empty_pct = min(100.0, round(overhead_tokens / window_limit * 100.0, 1))
    empty_filled = max(0, min(20, int(round(empty_pct / 5.0))))
    empty_bar = "#" * empty_filled + "-" * (20 - empty_filled)
    empty = {
        "conversation_id": conv_id,
        "transcript_path": str(p) if p else "",
        "is_subagent": False,
        "active_window_est_tokens": overhead_tokens,
        "window_limit_tokens": window_limit,
        "usage_pct": empty_pct,
        "usage_bar": f"[{empty_bar}] {empty_pct}%",
        "total_steps": 0,
        "max_step_index": 0,
        "latest_planner_step_index": 0,
        "latest_planner_tool_count": 0,
        "planner_responses_since_compaction": 0,
        "completed_tool_steps_since_compaction": 0,
        "compactions": 0,
        "last_compaction_step": 0,
        "last_compaction_ts": "none",
        "steps_since_compaction": 0,
        "user_turns_since_compaction": 0,
        "tool_calls_since_compaction": 0,
        "global_rules_est_tokens": rules_tokens,
        "global_skills_count": skills_count,
        "transcript_bytes": 0,
    }
    if not p or not p.exists():
        return empty

    total_steps = 0
    max_step_index = 0
    latest_planner_step_index = 0
    latest_planner_tool_count = 0
    planner_responses_since_compact = 0
    completed_tool_steps_since_compact = 0
    compactions = 0
    last_compaction_step = 0
    last_compaction_ts = "none"
    steps_since_compact = 0
    chars_since_compact = 0
    user_turns_since_compact = 0
    tool_calls_since_compact = 0
    latest_exact_tokens = 0
    is_subagent = False

    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                s = line.strip()
                if not s or s[0] != "{":
                    continue
                total_steps += 1
                try:
                    obj = json.loads(s)
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_context_telemetry] analyze_transcript: {type(_exc).__name__}: {_exc}\n")
                    continue

                raw_idx = obj.get("step_index")
                if not isinstance(raw_idx, int):
                    raw_idx = obj.get("step")
                step_num = int(raw_idx) if isinstance(raw_idx, int) else total_steps
                if step_num > max_step_index:
                    max_step_index = step_num

                if total_steps == 1:
                    is_subagent = (
                        str(obj.get("source") or "") != "USER_EXPLICIT"
                        and str(obj.get("type") or "") != "USER_INPUT"
                    )

                if _is_compaction_step(obj):
                    compactions += 1
                    idx = obj.get("step_index")
                    last_compaction_step = int(idx) if idx is not None else total_steps
                    last_compaction_ts = str(obj.get("created_at") or "unknown")
                    steps_since_compact = 0
                    chars_since_compact = len(str(obj.get("content") or ""))
                    user_turns_since_compact = 0
                    tool_calls_since_compact = 0
                    planner_responses_since_compact = 0
                    completed_tool_steps_since_compact = 0
                    latest_planner_step_index = 0
                    latest_planner_tool_count = 0
                    latest_exact_tokens = 0
                else:
                    steps_since_compact += 1
                    content = str(obj.get("content") or "")
                    thinking = str(obj.get("thinking") or "")
                    tcalls = obj.get("tool_calls")
                    tcalls_len = len(json.dumps(tcalls, ensure_ascii=False, separators=(",", ":"))) if tcalls else 0
                    chars_since_compact += len(content) + len(thinking) + tcalls_len
                    raw_type = str(obj.get("type") or "").upper()
                    if raw_type == "PLANNER_RESPONSE":
                        planner_responses_since_compact += 1
                        latest_planner_step_index = step_num
                        latest_planner_tool_count = len(tcalls) if isinstance(tcalls, list) else 0
                        inp = obj.get("input_tokens")
                        cr = obj.get("cache_read_tokens")
                        if inp is not None or cr is not None:
                            latest_exact_tokens = int(inp or 0) + int(cr or 0)
                    elif raw_type == "USER_INPUT":
                        user_turns_since_compact += 1
                    elif raw_type and raw_type not in ("SYSTEM", "EPHEMERAL_MESSAGE", "CONVERSATION_HISTORY"):
                        if (
                            "TOOL" in raw_type
                            or "COMMAND" in raw_type
                            or "FILE" in raw_type
                            or "MCP" in raw_type
                            or "SEARCH" in raw_type
                            or obj.get("tool_output") is not None
                            or obj.get("tool_result") is not None
                        ):
                            completed_tool_steps_since_compact += 1
                    if isinstance(tcalls, list) and tcalls:
                        tool_calls_since_compact += len(tcalls)
    except Exception:
        return empty

    est_tokens = overhead_tokens + (chars_since_compact // 4)
    active_tokens = latest_exact_tokens if latest_exact_tokens > 0 else est_tokens
    effective_compact_tokens, compact_source = resolve_effective_compact_tokens(
        window_limit, transcript_path=p, session_id=conv_id
    )
    pct = min(100.0, round(active_tokens / window_limit * 100.0, 1))
    effective_compact_pct = min(100.0, round(active_tokens / max(1, effective_compact_tokens) * 100.0, 1))
    filled = max(0, min(20, int(round(pct / 5.0))))
    bar = "#" * filled + "-" * (20 - filled)

    try:
        tbytes = p.stat().st_size
    except Exception:
        tbytes = 0

    return {
        "conversation_id": conv_id,
        "transcript_path": str(p),
        "is_subagent": is_subagent,
        "active_window_est_tokens": active_tokens,
        "telemetry_source": "exact-model-usage" if latest_exact_tokens > 0 else "transcript-estimate",
        "window_limit_tokens": window_limit,
        "effective_compact_tokens": effective_compact_tokens,
        "effective_compact_source": compact_source,
        "effective_compact_pct": effective_compact_pct,
        "usage_pct": pct,
        "usage_bar": f"[{bar}] {pct}%",
        "total_steps": total_steps,
        "max_step_index": max(max_step_index, total_steps),
        "latest_planner_step_index": latest_planner_step_index,
        "latest_planner_tool_count": latest_planner_tool_count,
        "planner_responses_since_compaction": planner_responses_since_compact,
        "completed_tool_steps_since_compaction": completed_tool_steps_since_compact,
        "compactions": compactions,
        "last_compaction_step": last_compaction_step,
        "last_compaction_ts": last_compaction_ts,
        "steps_since_compaction": steps_since_compact,
        "user_turns_since_compaction": user_turns_since_compact,
        "tool_calls_since_compaction": tool_calls_since_compact,
        "global_rules_est_tokens": rules_tokens,
        "global_skills_count": skills_count,
        "transcript_bytes": tbytes,
    }


def extract_latest_user_requests(
    transcript_path: str | Path,
    limit: int = 2,
    max_chars_each: int = 420,
) -> list[dict[str, Any]]:
    """Extract the newest verbatim USER_INPUT texts directly from transcript.jsonl.

    Ground-truth X-contract source: NEVER paraphrased by the LLM, so compaction
    cannot overwrite the operator's actual request with a derailed agent summary.
    """
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return []
    # Fix 2: prefer sibling transcript_full.jsonl so long /goal prompts & corrections are NEVER pre-truncated
    if p.name == "transcript.jsonl":
        full_p = p.with_name("transcript_full.jsonl")
        if full_p.exists():
            p = full_p
    by_step: dict[Any, dict[str, Any]] = {}
    order: list[Any] = []
    unanswered_keys: list[Any] = []
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, line in enumerate(fh, 1):
                if '"USER_INPUT"' not in line and '"PLANNER_RESPONSE"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_context_telemetry] extract_latest_user_requests: {type(_exc).__name__}: {_exc}\n")
                    continue
                typ = obj.get("type")
                if typ == "PLANNER_RESPONSE":
                    # BUG-ES-04 + BUG-ES-11 Fix: mark ALL unanswered USER_INPUT turns in the
                    # coalesced batch as answered once a final PLANNER_RESPONSE completes them.
                    if unanswered_keys:
                        content_s = str(obj.get("content") or "").strip()
                        tcalls = obj.get("tool_calls") or []
                        if content_s and not tcalls:
                            ans_step = obj.get("step_index") if obj.get("step_index") is not None else idx
                            for uk in unanswered_keys:
                                if uk in by_step:
                                    by_step[uk]["answered_at_step"] = int(ans_step)
                            unanswered_keys.clear()
                    continue
                if typ != "USER_INPUT":
                    continue
                raw = str(obj.get("content") or "")
                # Strip XML wrapper & metadata tail to keep only verbatim operator words
                m = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw)
                txt = (m.group(1) if m else raw).strip()
                txt = re.sub(r"\s+", " ", txt)
                if not txt:
                    continue
                step_key = obj.get("step_index") if obj.get("step_index") is not None else f"line:{idx}"
                if step_key not in by_step:
                    order.append(step_key)
                if step_key not in unanswered_keys:
                    unanswered_keys.append(step_key)
                # Keep newest revision for edited USER_INPUT steps (prevents duplicate slots)
                # BUG-03 Fix: preserve head+tail (never head-only) and record exact raw_len + 1-based line_no
                raw_len = len(txt)
                if raw_len > max_chars_each and max_chars_each >= 80:
                    half = max(32, (max_chars_each - 12) // 2)
                    clipped = txt[:half] + " [...] " + txt[-half:]
                else:
                    clipped = txt[:max_chars_each]
                by_step[step_key] = {
                    "step": obj.get("step_index"),
                    "ts": str(obj.get("created_at") or ""),
                    "text": clipped,
                    "raw_len": raw_len,
                    "full_line_no": idx,
                    "full_path": str(p),
                    "answered_at_step": None,
                }
    except Exception:
        return []
    found = [by_step[k] for k in order]
    return found[-max(1, int(limit)) :]


def latest_threads_entries(
    limit: int = 3,
    project_tokens: list[str] | None = None,
) -> list[dict[str, str]]:
    """Read newest entries from Antigravity Threads SQLite (<5ms), strictly filtered by `project_tokens` when supplied.
    Prevents unrelated project threads (e.g. epoch-seal) from leaking into a parallel session's (e.g. another project) wakeup."""
    db = THREADS_DB if THREADS_DB.exists() else AETHER_RO_THREADS_DB
    if not db.exists():
        return []
    n = max(1, min(int(limit), 10))
    toks = [t.strip().lower() for t in (project_tokens or []) if t and len(t.strip()) >= 3]
    if project_tokens is not None and not toks:
        # Caller requested strict project isolation but session has no project slug yet -> never bleed global entries
        return []
    con = None
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2.0)
        fetch_n = 40 if toks else n
        rows = con.execute(
            "SELECT slug, ts, title, body FROM entries ORDER BY ts DESC, id DESC LIMIT ?",
            (fetch_n,),
        ).fetchall()
        out: list[dict[str, str]] = []
        for slug, ts, title, body in rows:
            slug_s = str(slug or "")
            title_s = str(title or "")[:120]
            if toks:
                slug_l = slug_s.strip().lower()
                title_l = title_s.strip().lower()
                if slug_l == "antigravity-journal":
                    # Shared journal: match strictly against the micro-thread slug prefix (e.g. micro/durable-facts-container-testing),
                    # never arbitrary prose words in the entry title.
                    first_tok = title_l.split(None, 1)[0] if title_l.startswith("micro/") else ""
                    if not first_tok or not any(tk in first_tok for tk in toks):
                        continue
                else:
                    # Dedicated project thread: match strictly against the thread slug (never prose inside another project's title).
                    if not any(
                        tk == slug_l or tk in slug_l or (len(slug_l) >= 4 and slug_l in tk)
                        for tk in toks
                    ):
                        continue
            snippet = " ".join(str(body or "").split())[:220]
            out.append(
                {
                    "slug": slug_s,
                    "ts": str(ts or ""),
                    "title": title_s,
                    "snippet": snippet,
                }
            )
            if len(out) >= n:
                break
        return out
    except Exception:
        return []
    finally:
        if con is not None:
            try:
                con.close()
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_context_telemetry] latest_threads_entries: {type(_exc).__name__}: {_exc}\n")


def latest_local_session_event(kind: str, session_id: str = "") -> dict[str, str] | None:
    """Read newest local SQLite session_event (preferring session_id if supplied)."""
    if not KB_DB.exists():
        return None
    con = None
    try:
        con = sqlite3.connect(f"file:{KB_DB}?mode=ro", uri=True, timeout=2.0)
        row = None
        if session_id:
            row = con.execute(
                """
                SELECT msg_id, timestamp, workspace, session_id, content
                FROM session_events
                WHERE kind = ? AND session_id = ?
                ORDER BY timestamp DESC, id DESC LIMIT 1
                """,
                (kind, session_id),
            ).fetchone()
        if row is None:
            row = con.execute(
                """
                SELECT msg_id, timestamp, workspace, session_id, content
                FROM session_events
                WHERE kind = ?
                ORDER BY timestamp DESC, id DESC LIMIT 1
                """,
                (kind,),
            ).fetchone()
        if not row:
            return None
        return {
            "msg_id": str(row[0] or ""),
            "timestamp": str(row[1] or ""),
            "workspace": str(row[2] or ""),
            "session_id": str(row[3] or ""),
            "content": str(row[4] or ""),
        }
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_context_telemetry] latest_local_session_event: {type(_exc).__name__}: {_exc}\n")
        return None
    finally:
        if con is not None:
            try:
                con.close()
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_context_telemetry] latest_local_session_event: {type(_exc).__name__}: {_exc}\n")


def read_verify_gate_summary(conv_id: str) -> dict[str, Any]:
    """Read verify_gate.sqlite status for conv_id in read-only mode."""
    default: dict[str, Any] = {
        "clean": True,
        "code_files": [],
        "ui_files": [],
        "code_run_ok": True,
        "ui_visual_ok": True,
        "bounces": 0,
        "summary": "clean (no unverified code/UI edits)",
    }
    if not conv_id or not VERIFY_DB.exists():
        return default
    con = None
    try:
        con = sqlite3.connect(f"file:{VERIFY_DB}?mode=ro", uri=True, timeout=2.0)
        row = con.execute(
            """
            SELECT code_files, ui_files, last_code_edit_ts, last_live_run_ts,
                   last_ui_edit_ts, last_visual_ts, bounce_count
            FROM conv_gate WHERE conv_id = ?
            """,
            (conv_id,),
        ).fetchone()
        if not row:
            return default
        cf = json.loads(row[0] or "[]")
        uf = json.loads(row[1] or "[]")
        code_ok = float(row[3]) >= float(row[2]) if float(row[2]) > 0 else True
        ui_ok = float(row[5]) >= float(row[4]) if float(row[4]) > 0 else True
        bounces = int(row[6] or 0)
        return {
            "clean": code_ok and ui_ok,
            "code_files": [Path(x).name for x in cf[-8:]],
            "ui_files": [Path(x).name for x in uf[-8:]],
            "code_run_ok": code_ok,
            "ui_visual_ok": ui_ok,
            "bounces": bounces,
            "summary": f"code_files={len(cf)} (run_ok={code_ok}), ui_files={len(uf)} (visual_ok={ui_ok}), bounces={bounces}",
        }
    except Exception:
        return default
    finally:
        if con is not None:
            try:
                con.close()
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_context_telemetry] read_verify_gate_summary: {type(_exc).__name__}: {_exc}\n")


def parse_ts_age_minutes(ts_str: str) -> float | None:
    """Return approximate age in minutes from ISO-8601 UTC or 'YYYY-MM-DD HH:MM' timestamp."""
    if not ts_str:
        return None
    s = ts_str.strip()
    try:
        if s.endswith("Z"):
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        else:
            m = _TS_RE.search(s)
            if not m:
                return None
            iso = f"{m.group(1)}T{m.group(2)}:{m.group(3) or '00'}+00:00"
            dt = datetime.fromisoformat(iso)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 60.0)
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_context_telemetry] parse_ts_age_minutes: {type(_exc).__name__}: {_exc}\n")
        return None


def read_hook_conv_state(conv_id: str) -> dict[str, Any]:
    if not conv_id or not HOOK_STATE_FILE.exists():
        return {}
    try:
        data = json.loads(HOOK_STATE_FILE.read_text(encoding="utf-8"))
        val = data.get(conv_id)
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}

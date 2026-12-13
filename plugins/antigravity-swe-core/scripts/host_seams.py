#!/usr/bin/env python3
"""host_seams.py — Decoupled Host Integration Seams for System One Paragon Kernel v1.

Replaces the ONLY two Antigravity-host-specific imports from the live plugin:
  1. `context_telemetry.{is_subagent_transcript, analyze_transcript}` -> transcript epoch/turn/tool counter
  2. `tdai_client.redact` -> AP-4 secret redaction patterns (verbatim from tdai_client.py:27-52)

Hosts embedding this boilerplate into a different agent harness can either use these
zero-dependency defaults as-is or override them via `configure_host_seams(...)`.
"""
from __future__ import annotations
import sys

import json
import re
from pathlib import Path
from typing import Any, Callable

COMPACTION_STEP_TYPES = {
    "CHECKPOINT",
    "CORTEX_STEP_TYPE_CHECKPOINT",
    "CONVERSATION_COMPACTED",
    "COMPACTION",
}

# Ported from ~/.gemini/config/plugins/antigravity-swe-core/scripts/tdai_client.py:27-41
# Audit Finding A1 fix: `Bearer <tok>` and `PRIVATE KEY` run BEFORE generic `AUTHORIZATION: <single-tok>`
# so "Authorization: Bearer <JWT>" scrubs the token instead of only replacing "Bearer" and leaking the JWT!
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

_custom_is_subagent: Callable[[str | Path], bool] | None = None
_custom_analyze_transcript: Callable[[str | Path], dict[str, Any]] | None = None
_custom_redact: Callable[[str], str] | None = None


def configure_host_seams(
    *,
    is_subagent_fn: Callable[[str | Path], bool] | None = None,
    analyze_transcript_fn: Callable[[str | Path], dict[str, Any]] | None = None,
    redact_fn: Callable[[str], str] | None = None,
) -> None:
    """Optional constructor seam allowing non-Antigravity hosts to inject custom transcript/redaction adapters."""
    global _custom_is_subagent, _custom_analyze_transcript, _custom_redact
    _custom_is_subagent = is_subagent_fn
    _custom_analyze_transcript = analyze_transcript_fn
    _custom_redact = redact_fn


def redact(text: str) -> str:
    """Scrub raw credential/key/token literals before telemetry, nudges, or judge state formatting."""
    if _custom_redact is not None:
        return _custom_redact(text)
    out = str(text)
    for pattern, replacement in _SECRET_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def is_subagent_transcript(transcript_path: str | Path) -> bool:
    """True iff step 0 originated from SYSTEM_SDK/SYSTEM rather than USER_EXPLICIT (verbatim from context_telemetry.py)."""
    if _custom_is_subagent is not None:
        return _custom_is_subagent(transcript_path)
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
        sys.stderr.write(f"[host_seams] is_subagent_transcript: {type(_exc).__name__}: {_exc}\n")
        return False


def _is_compaction_step(obj: dict[str, Any]) -> bool:
    t = str(obj.get("type") or "").upper()
    if t in COMPACTION_STEP_TYPES:
        return True
    c = str(obj.get("content") or "")
    return "<CONTEXT_SUMMARY>" in c[:160]


def analyze_transcript(transcript_path: str | Path) -> dict[str, Any]:
    """Lightweight standalone transcript epoch/turn/tool counter (decoupled from host AGENTS.md/skills paths)."""
    if _custom_analyze_transcript is not None:
        return _custom_analyze_transcript(transcript_path)
    p = Path(transcript_path) if transcript_path else None
    empty = {
        "is_subagent": False,
        "total_steps": 0,
        "compactions": 0,
        "steps_since_compaction": 0,
        "user_turns_since_compaction": 0,
        "tool_calls_since_compaction": 0,
    }
    if not p or not p.exists():
        return empty

    total_steps = 0
    compactions = 0
    steps_since_compact = 0
    user_turns_since_compact = 0
    tool_calls_since_compact = 0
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
                    sys.stderr.write(f"[host_seams] analyze_transcript: {type(_exc).__name__}: {_exc}\n")
                    continue
                if total_steps == 1:
                    is_subagent = (
                        str(obj.get("source") or "") != "USER_EXPLICIT"
                        and str(obj.get("type") or "") != "USER_INPUT"
                    )
                if _is_compaction_step(obj):
                    compactions += 1
                    steps_since_compact = 0
                    user_turns_since_compact = 0
                    tool_calls_since_compact = 0
                else:
                    steps_since_compact += 1
                    raw_type = str(obj.get("type") or "").upper()
                    if raw_type == "USER_INPUT":
                        user_turns_since_compact += 1
                    tcalls = obj.get("tool_calls")
                    if isinstance(tcalls, list) and tcalls:
                        tool_calls_since_compact += len(tcalls)
    except Exception:
        return empty

    return {
        "is_subagent": is_subagent,
        "total_steps": total_steps,
        "compactions": compactions,
        "steps_since_compaction": steps_since_compact,
        "user_turns_since_compaction": user_turns_since_compact,
        "tool_calls_since_compaction": tool_calls_since_compact,
    }

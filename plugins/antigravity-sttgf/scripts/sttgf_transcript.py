#!/usr/bin/env python3
"""Self-contained Antigravity transcript JSONL reader for standalone antigravity-sttgf.

Zero imports from antigravity-swe-core (no context_telemetry, no role_gate).
Uses head+tail slicing on long operator messages so late explicit restrictions
are never clipped.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_SYSTEM_INJECTED_USER_PREFIXES = (
    "[SNAPCOMPACT WAKEUP",
    "[EPOCH-PINS-REFRESH",
    "[PRE-COMPACTION SNAPFLUSH",
    "[WORKING-MEMORY CADENCE",
    "Stop hook blocked termination:",
    "[Message] timestamp=",
    "The following is a <SYSTEM_MESSAGE>",
)


@dataclass
class ModelTurnSlice:
    step_idx: int = -1
    thinking: str = ""
    content: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    non_assistant_drops: int = 0
    schema_drift: bool = False
    error_token: str = ""


def _slice_head_tail(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    half = max(100, (max_chars - 24) // 2)
    return f"{text[:half]} ... [truncated] ... {text[-half:]}"


def is_subagent_transcript(transcript_path: str | Path) -> bool:
    """True iff step 0 originated from SYSTEM/SYSTEM_SDK rather than USER_EXPLICIT."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return False
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            first = fh.readline().strip()
        if not first:
            return False
        obj = json.loads(first)
        return str(obj.get("source") or "") != "USER_EXPLICIT" or str(obj.get("type") or "") != "USER_INPUT"
    except Exception:
        return False


def extract_clean_user_requests(
    transcript_path: str | Path,
    limit: int = 2,
    max_chars_each: int = 1600,
) -> list[dict[str, Any]]:
    """Extract newest real operator USER_INPUT requests with head+tail preservation."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return []
    found: list[dict[str, Any]] = []
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"USER_INPUT"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("type") != "USER_INPUT":
                    continue
                raw = str(obj.get("content") or "")
                matches = re.findall(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw)
                txt = " ".join(m.strip() for m in matches) if matches else raw.strip()
                txt = re.sub(r"\s+", " ", txt).strip()
                if not txt:
                    continue
                if any(txt.startswith(pfx) for pfx in _SYSTEM_INJECTED_USER_PREFIXES):
                    continue
                found.append(
                    {
                        "step": int(obj.get("step_index") or -1),
                        "ts": str(obj.get("created_at") or ""),
                        "text": _slice_head_tail(txt, max_chars_each),
                    }
                )
    except Exception:
        return []
    return found[-limit:]


def _read_tail_lines(p: Path, max_bytes: int = 262144) -> list[str]:
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                fh.readline()
            raw = fh.read().decode("utf-8", errors="replace")
        return [ln for ln in raw.splitlines() if ln.strip()]
    except Exception:
        return []


def _read_specific_full_line(compact_path: Path, step_idx: int) -> dict[str, Any] | None:
    full_path = compact_path.with_name("transcript_full.jsonl")
    if not full_path.is_file():
        return None
    needle = f'"step_index": {step_idx}'
    needle2 = f'"step_index":{step_idx}'
    try:
        with full_path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if needle not in line and needle2 not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if int(obj.get("step_index") or -1) == step_idx:
                    return obj
    except Exception:
        return None
    return None


def read_latest_model_turn(transcript_path: str | Path) -> ModelTurnSlice:
    """Strict fail-closed MODEL/PLANNER_RESPONSE reader over transcript.jsonl."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return ModelTurnSlice(error_token="ROLEGATE_EMPTY")

    lines = _read_tail_lines(p)
    if not lines:
        return ModelTurnSlice(error_token="ROLEGATE_EMPTY")

    drops = 0
    schema_drift = False
    chosen: dict[str, Any] | None = None
    for line in reversed(lines):
        try:
            obj = json.loads(line)
        except Exception:
            drops += 1
            continue
        if not isinstance(obj, dict):
            drops += 1
            continue
        src = obj.get("source")
        typ = obj.get("type")
        if src is None or typ is None:
            schema_drift = True
            drops += 1
            continue
        if str(src) != "MODEL" or str(typ) != "PLANNER_RESPONSE":
            drops += 1
            continue
        chosen = obj
        break

    if chosen is None:
        return ModelTurnSlice(
            non_assistant_drops=drops,
            schema_drift=schema_drift,
            error_token="ROLEGATE_SCHEMA_DRIFT" if schema_drift else "ROLEGATE_EMPTY",
        )

    step_idx = int(chosen.get("step_index") or -1)
    trunc = chosen.get("truncated_fields") or []
    if isinstance(trunc, list) and any(f in trunc for f in ("content", "thinking")) and step_idx >= 0:
        full_obj = _read_specific_full_line(p, step_idx)
        if full_obj and str(full_obj.get("source")) == "MODEL" and str(full_obj.get("type")) == "PLANNER_RESPONSE":
            chosen = full_obj

    tcalls = chosen.get("tool_calls")
    return ModelTurnSlice(
        step_idx=step_idx,
        thinking=str(chosen.get("thinking") or ""),
        content=str(chosen.get("content") or ""),
        tool_calls=[tc for tc in tcalls if isinstance(tc, dict)] if isinstance(tcalls, list) else [],
        non_assistant_drops=drops,
        schema_drift=schema_drift,
        error_token="",
    )

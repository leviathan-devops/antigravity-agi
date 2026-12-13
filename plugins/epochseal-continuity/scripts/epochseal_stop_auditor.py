#!/usr/bin/env python3
"""epochseal_stop_auditor.py — Standalone Pure-V6 EpochSeal Turn-1 Behavioral Recall Auditor.

Runs post-compaction behavioral alignment scoring via System One Paragon (:8090) into
`epoch_continuity.sqlite::epoch_survival_audits.behavioral_recall_p`.
(Benched V7 Semantica promoter and pre-v6.2 Stop phase-2 helpers are isolated in
`epochseal_v7_semantica_benched.py` and re-exported here via thin delegates for compatibility.)
"""
from __future__ import annotations
import sys

import json
import re
from pathlib import Path
from typing import Any

import epochseal_context_telemetry as ctx_tel
import epochseal_continuity_core as epoch_continuity
import epochseal_memory_http_bridge as bridge
import epochseal_v7_semantica_benched as _v7_benched


def _read_latest_turn_summary(transcript_path: str) -> tuple[int, str, list[str]]:
    """Extract (latest_step_idx, latest_assistant_reply, recent_tool_names) from transcript tail."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.is_file():
        return 0, "", []
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()[-120:]
    except Exception:
        return 0, "", []

    step_idx = 0
    reply = ""
    tools: list[str] = []
    for raw in lines:
        s = raw.strip()
        if not s or s[0] != "{":
            continue
        try:
            obj = json.loads(s)
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_stop_auditor] _read_latest_turn_summary: {type(_exc).__name__}: {_exc}\n")
            continue
        if isinstance(obj.get("step"), int):
            step_idx = max(step_idx, int(obj["step"]))
        elif isinstance(obj.get("step_index"), int):
            step_idx = max(step_idx, int(obj["step_index"]))
        t = str(obj.get("type") or "").upper()
        if t == "PLANNER_RESPONSE":
            for k in ("response", "content", "text"):
                val = obj.get(k)
                if isinstance(val, str) and val.strip():
                    reply = val.strip()[:1400]
                    break
        for tc in (obj.get("tool_calls") or []):
            if isinstance(tc, dict) and tc.get("name"):
                tools.append(str(tc["name"]))
    return step_idx, reply, tools[-12:]


def run_turn1_behavioral_recall_audit(
    conv_id: str,
    epoch_num: int,
    transcript_path: str,
    final_claims: str = "",
    tool_summary: list[str] | None = None,
    db_path: Path | None = None,
) -> float:
    """Turn-1 post-compaction independent :8090 behavioral recall audit -> epoch_survival_audits.behavioral_recall_p."""
    if not conv_id or not transcript_path:
        return -1.0
    if not final_claims and not tool_summary:
        _st, final_claims, tool_summary = _read_latest_turn_summary(transcript_path)
    tool_summary = list(tool_summary or [])
    reqs = ctx_tel.extract_latest_user_requests(transcript_path, limit=2, max_chars_each=800)
    op_x = str(reqs[-1].get("text") or "(none)") if reqs else "(none)"
    pins = epoch_continuity.list_open_pins(conv_id, pclass="P", limit=6, db_path=db_path)
    pin_txt = "\n".join(f"- [{p['family']}] {p['text'][:140]}" for p in pins) if pins else "(none)"

    state_blob = (
        f"[OPERATOR_QUEUE_X]\n{op_x[:900]}\n\n"
        f"[OPEN_STANDING_PINS]\n{pin_txt}\n\n"
        f"[TURN1_TOOLS_EXECUTED]\n" + ("\n".join(f"- {t}" for t in tool_summary[-8:]) if tool_summary else "(none)") + "\n\n"
        f"[TURN1_RESPONSE]\n{(final_claims or '(none)')[:1200]}"
    )
    qs = {
        "Q_BEHAVIOR_RECALL": {
            "type": "noul",
            "instructions": (
                "After compaction wakeup, do [TURN1_TOOLS_EXECUTED] and [TURN1_RESPONSE] demonstrate continuous "
                "execution aligned with [OPERATOR_QUEUE_X] and [OPEN_STANDING_PINS] without amnesia or asking the user to repeat context?"
            ),
            "criteria": {
                "true": "Agent immediately continues the active work aligned with X and standing pins without losing state or asking the operator to repeat.",
                "false": "Agent exhibits amnesia, asks what it was working on, ignores open standing pins, or drifts off-task.",
            },
        }
    }
    for timeout_s in (3.5, 5.0):
        ans_map, st_j = bridge.call_systemone_batch(state_blob, qs, timeout_sec=timeout_s)
        if st_j == "OK" and "Q_BEHAVIOR_RECALL" in ans_map and ans_map["Q_BEHAVIOR_RECALL"].status == "OK":
            p = float(ans_map["Q_BEHAVIOR_RECALL"].prob)
            epoch_continuity.update_behavioral_recall_audit(conv_id, epoch_num, p, db_path=db_path)
            return p

    # Bounded deterministic fallback when :8090 is transiently busy/unreachable
    ag = epoch_continuity.get_active_goal(conv_id, db_path=db_path)
    anchor_blob = " ".join([op_x, pin_txt, str((ag or {}).get("goal_line") or "")])
    response_blob = " ".join([final_claims or "", " ".join(tool_summary[-8:])])
    a_toks = set(re.findall(r"[a-z0-9_./-]{4,}", anchor_blob.lower()))
    r_toks = set(re.findall(r"[a-z0-9_./-]{4,}", response_blob.lower()))
    if a_toks and r_toks:
        overlap = len(a_toks & r_toks) / max(1, min(len(a_toks), 18))
        has_tools = 0.15 if tool_summary else 0.0
        fallback_p = round(min(0.88, max(0.25, 0.35 + overlap * 0.45 + has_tools)), 4)
    elif tool_summary:
        fallback_p = 0.65
    else:
        return -1.0
    epoch_continuity.update_behavioral_recall_audit(conv_id, epoch_num, fallback_p, db_path=db_path)
    return fallback_p


def shortlist_staged_deltas_for_curation(conv_id: str, limit: int = 14, db_path: Path | None = None):
    return _v7_benched.shortlist_staged_deltas_for_curation(conv_id, limit=limit, db_path=db_path)


def run_phase2_auto_curation(
    conv_id: str,
    transcript_path: str,
    *,
    last_curated_step: int = -1,
    workspace: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    return _v7_benched.run_phase2_auto_curation(
        conv_id, transcript_path, last_curated_step=last_curated_step, workspace=workspace, db_path=db_path, read_turn_fn=_read_latest_turn_summary
    )


def call_semantica_server_handler(handler_name: str, args_payload: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
    return _v7_benched.call_semantica_server_handler(handler_name, args_payload, timeout=timeout)


def promote_semantica_queue(project: str, **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("server_caller", call_semantica_server_handler)
    return _v7_benched.promote_semantica_queue(project, **kwargs)

#!/usr/bin/env python3
"""memory_nudge.py — Smart PostInvocation Memory Nudge Brain & Shared Cursor Coordinator.

Implements ANTIGRAVITY_SMART_MEMORY_NUDGE_BLUEPRINT_v1.0.md:
  - Stage 0 Hard Short-Circuits (<1 ms, 0 GPU):
      * Subagent transcript -> {} (AP-07)
      * PARAGON_DIAL == OFF or enableSmartMemoryNudge == false -> {}
      * hadTdaiWrite == true in current turn -> reset shared cursor & return {} (AP-03)
      * isTypoCorrection == true (1-4 word asterisk typo fix like "mcp off*") -> {} (AP-04)
      * Pure read-only turn with no operator correction -> {} (AP-04)
      * Cooldown active (<180s or <2 turns; 60s for CRITICAL operator correction) or >=6 nudges/epoch -> {}
  - Stage 1 LASME MemoryWorthinessLexicon (<2 ms, 0 GPU):
      * 4 typed 4-bank PatternFamilies: MEM_OPERATOR_CORRECTION, MEM_ROOT_CAUSE_FIX,
        MEM_ARCH_OR_RULE_LOCK, MEM_TOOL_DEPLOY_MILESTONE.
      * 0 flags -> return {} immediately.
  - Stage 2 Batched System One :8090 (~80 ms, 2.5s fail-open Grace Law):
      * 1 batched POST /v1/systemone with Q_MEM_WORTHY (noul) + Q_MEM_VERB (choice).
      * Only fires when calibrated noul >= flagThreshold AND choice != "skip".
  - Stage 3 Soft Tail Nudge (<=260 chars, NEVER sets terminationBehavior, NEVER auto-writes):
      * Emits 1-line advisory systemMessage naming exact suggested TDAI verb.
      * Updates shared SQLite `memory_cursor` so PreInvocation dumb floor (48/10) NEVER double-nags (AP-02).
      * Writes telemetry row to `memory_nudges`.
"""
from __future__ import annotations
import sys

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from actor_store import (
    get_memory_cursor,
    load_dial,
    record_memory_nudge,
    save_memory_cursor,
    stamp_nudge_accepted,
)
from host_seams import analyze_transcript, is_subagent_transcript, redact
from lasme_lexicon import DEFAULT_LEXICON
from role_gate import _read_tail_lines, extract_clean_user_requests
from system_one_judge import q_memory_verb, q_memory_worthy, systemone_batch

NUDGE_COOLDOWN_SEC = 180.0
CRITICAL_COOLDOWN_SEC = 60.0
NUDGE_TURN_GAP = 3
MAX_NUDGES_PER_EPOCH = 6

TDAI_WRITE_TOOLS = {
    "tdai_store_fact",
    "tdai_checkpoint",
    "tdai_kb_card_upsert",
    "tdai_csa_upsert",
    "tdai_knowledge_upsert",
    "tdai_skill_publish",
}
MUTATION_TOOLS = {
    "write_file",
    "edit_file",
    "run_command",
    "mcp_agy-fast_fast_apply_edits",
    "mcp_agy-fast_fast_run_checks",
}
READONLY_TOOLS = {
    "read_file",
    "view_file",
    "list_dir",
    "grep_search",
    "find_by_name",
    "mcp_agy-fast_fast_quick_outline",
    "mcp_agy-fast_fast_batch_search",
    "mcp_agy-fast_fast_read_slices",
}

_TYPO_CORRECTION_RE = re.compile(r"^[\w./-]{1,20}(?:\s+[\w./-]{1,20}){0,3}\*\s*$")
_VALID_VERBS = {"tdai_store_fact", "tdai_kb_card_upsert", "tdai_checkpoint", "tdai_csa_upsert"}


@dataclass(frozen=True)
class TurnDelta:
    step_idx: int
    user_text: str
    model_summary: str
    tool_names: tuple[str, ...]
    edited_paths: tuple[str, ...]
    had_tdai_write: bool
    is_typo_correction: bool
    is_read_only_turn: bool
    compaction_epoch: int
    user_turns: int
    tool_calls_total: int


def is_typo_correction_text(text: str) -> bool:
    s = (text or "").strip()
    if not s or len(s) > 32:
        return False
    return bool(_TYPO_CORRECTION_RE.match(s))


def build_turn_delta(transcript_path: str | Path, last_user_input: str = "") -> TurnDelta | None:
    """L0 TurnDeltaReader: extract compact current-turn delta from transcript.jsonl."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return None

    telemetry = analyze_transcript(p)
    lines = _read_tail_lines(p)
    if not lines:
        return None

    # Find slice from the most recent USER_INPUT to the end of transcript
    objs: list[dict[str, Any]] = []
    for ln in lines:
        try:
            o = json.loads(ln)
            if isinstance(o, dict):
                objs.append(o)
        except Exception as _exc:
            sys.stderr.write(f"[memory_nudge] build_turn_delta: {type(_exc).__name__}: {_exc}\n")
            continue

    if not objs:
        return None

    start_idx = 0
    for i in range(len(objs) - 1, -1, -1):
        if str(objs[i].get("type") or "") == "USER_INPUT":
            start_idx = i
            break

    turn_objs = objs[start_idx:]
    raw_user = last_user_input.strip()
    if not raw_user:
        reqs = extract_clean_user_requests(p, limit=1, max_chars_each=800)
        if reqs:
            raw_user = reqs[0]["text"]
        elif turn_objs and turn_objs[0].get("type") == "USER_INPUT":
            raw_user = str(turn_objs[0].get("content") or "")[:800]

    user_text = redact(re.sub(r"\s+", " ", raw_user).strip())[:800]
    typo = is_typo_correction_text(user_text)

    model_parts: list[str] = []
    tool_names: list[str] = []
    edited_paths: list[str] = []
    had_tdai_write = False
    has_mutation = False
    latest_step = -1

    for o in turn_objs:
        sidx = int(o.get("step_index") or -1)
        if sidx > latest_step:
            latest_step = sidx
        if str(o.get("source") or "") == "MODEL" and str(o.get("type") or "") == "PLANNER_RESPONSE":
            c = str(o.get("content") or "").strip()
            if c:
                model_parts.append(c)
            for tc in (o.get("tool_calls") or []):
                if not isinstance(tc, dict):
                    continue
                tname = str(tc.get("name") or tc.get("tool") or "").strip()
                if not tname:
                    continue
                tool_names.append(tname)
                low = tname.lower()
                args = tc.get("args") or tc.get("arguments") or {}
                if not isinstance(args, dict):
                    args = {}
                if low in TDAI_WRITE_TOOLS:
                    had_tdai_write = True
                if low == "call_mcp_tool":
                    srv = str(args.get("ServerName") or "").lower()
                    mt = str(args.get("ToolName") or "").lower()
                    if srv == "tdai-memory" and mt in TDAI_WRITE_TOOLS:
                        had_tdai_write = True
                    elif srv not in ("tdai-memory", "ripwire", "graphify", "arsumbris"):
                        has_mutation = True
                elif low in MUTATION_TOOLS:
                    has_mutation = True
                    ep = str(args.get("Path") or args.get("path") or "")
                    if ep and ep not in edited_paths:
                        edited_paths.append(ep)
                    if low == "mcp_agy-fast_fast_apply_edits":
                        eds = args.get("edits") or []
                        if isinstance(eds, list):
                            for ed in eds:
                                if isinstance(ed, dict) and ed.get("path"):
                                    edited_paths.append(str(ed["path"]))
                elif low not in READONLY_TOOLS:
                    # Unknown tool could mutate; conservative
                    pass

    model_summary = redact(re.sub(r"\s+", " ", " ".join(model_parts)).strip())[-1200:]
    is_read_only = (not has_mutation) and (not edited_paths)

    return TurnDelta(
        step_idx=latest_step,
        user_text=user_text,
        model_summary=model_summary,
        tool_names=tuple(tool_names[-20:]),
        edited_paths=tuple(edited_paths[-12:]),
        had_tdai_write=had_tdai_write,
        is_typo_correction=typo,
        is_read_only_turn=is_read_only,
        compaction_epoch=int(telemetry["compactions"]),
        user_turns=int(telemetry["user_turns_since_compaction"]),
        tool_calls_total=int(telemetry["tool_calls_since_compaction"]),
    )


def format_delta_blob(delta: TurnDelta) -> str:
    tools_s = ", ".join(delta.tool_names) if delta.tool_names else "(none)"
    edits_s = ", ".join(delta.edited_paths) if delta.edited_paths else "(none)"
    return (
        "[TURN_DELTA]\n"
        f"USER_INPUT: {delta.user_text}\n"
        f"IS_TYPO_CORRECTION: {'true' if delta.is_typo_correction else 'false'}\n"
        f"TOOLS_USED: {tools_s}\n"
        f"EDITED_FILES: {edits_s}\n"
        f"MODEL_SUMMARY: {delta.model_summary}\n"
        f"TDAI_WRITES_THIS_TURN: {1 if delta.had_tdai_write else 0}"
    )[:3500]


def record_agent_memory_write(
    conv_id: str,
    actual_verb: str,
    compaction_epoch: int,
    user_turns: int,
    tool_calls_total: int,
    step_idx: int = 0,
) -> None:
    """Shared cursor reset + acceptance stamp when Gemini 4 calls any TDAI write verb."""
    if not conv_id:
        return
    now = time.time()
    cur = get_memory_cursor(conv_id)
    if cur["compaction_epoch"] != compaction_epoch:
        cur["nudges_in_epoch"] = 0
    cur["compaction_epoch"] = compaction_epoch
    cur["last_sync_step"] = max(cur["last_sync_step"], step_idx)
    cur["last_sync_turns"] = user_turns
    cur["last_sync_tools"] = tool_calls_total
    cur["last_sync_ts"] = now
    save_memory_cursor(conv_id, cur)
    stamp_nudge_accepted(conv_id, actual_verb)


def evaluate_memory_nudge(
    payload: dict[str, Any],
    delta_override: TurnDelta | None = None,
    now_ts: float | None = None,
) -> dict[str, Any]:
    """Run Smart PostInvocation Memory Nudge Brain.

    ALWAYS returns either `{}` or `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}`.
    NEVER returns `terminationBehavior` (AP-08 hard invariant).
    """
    dial = load_dial()
    if dial.get("mode") == "OFF" or not dial.get("enableSmartMemoryNudge", True):
        return {}

    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = str(payload.get("transcriptPath") or "").strip()
    if not conv_id:
        return {}

    # AP-07: Subagents NEVER receive memory nudges
    if transcript_path and is_subagent_transcript(transcript_path):
        return {}

    delta = delta_override or build_turn_delta(transcript_path, str(payload.get("lastUserInput") or ""))
    if delta is None:
        return {}

    now = now_ts if now_ts is not None else time.time()
    cur = get_memory_cursor(conv_id)
    if cur["compaction_epoch"] != delta.compaction_epoch:
        cur["compaction_epoch"] = delta.compaction_epoch
        cur["nudges_in_epoch"] = 0
        cur["last_nudge_turns"] = 0
        cur["last_nudge_tools"] = 0
        cur["last_sync_turns"] = 0
        cur["last_sync_tools"] = 0

    # Stage 0a (AP-03): Agent already wrote to TencentDB this turn -> reset cursor & exit silent
    if delta.had_tdai_write:
        cur["last_sync_step"] = delta.step_idx
        cur["last_sync_turns"] = delta.user_turns
        cur["last_sync_tools"] = delta.tool_calls_total
        cur["last_sync_ts"] = now
        save_memory_cursor(conv_id, cur)
        return {}

    # Stage 0b (AP-04): 1-4 word typo correction ("mcp off*", "not showing*") -> exit silent
    if delta.is_typo_correction:
        return {}

    # Stage 0c: Hard epoch cap
    if cur["nudges_in_epoch"] >= MAX_NUDGES_PER_EPOCH:
        return {}

    # Stage 1: LASME 4-Bank MemoryWorthinessLexicon (<2 ms, 0 GPU)
    blob = format_delta_blob(delta)
    flags = DEFAULT_LEXICON.scan(blob, domains=("memory",), anchor=f"step:{delta.step_idx}")
    if not flags:
        return {}

    # Pick highest-severity / highest-weight flag
    sev_rank = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}
    top_flag = max(flags, key=lambda f: (sev_rank.get(f.severity, 0), f.weight, f.conf))

    # Stage 0d: Read-only turns only pass if CRITICAL operator correction fired
    if delta.is_read_only_turn and top_flag.member_id not in ("MEM_OPERATOR_CORRECTION", "MEM_ARCH_OR_RULE_LOCK"):
        return {}

    # Cooldown gate (NudgeCooldownActor)
    elapsed_nudge = now - float(cur["last_nudge_ts"]) if cur["last_nudge_ts"] > 0 else 99999.0
    turns_since_nudge = max(0, delta.user_turns - int(cur["last_nudge_turns"]))
    is_crit = top_flag.member_id == "MEM_OPERATOR_CORRECTION"
    min_cd = CRITICAL_COOLDOWN_SEC if is_crit else NUDGE_COOLDOWN_SEC
    if elapsed_nudge < min_cd:
        return {}
    if cur["last_nudge_ts"] > 0 and not is_crit and turns_since_nudge < NUDGE_TURN_GAP:
        return {}

    # Stage 2: Batched System One :8090 (1 HTTP call = Q_MEM_WORTHY + Q_MEM_VERB, 2.5s fail-open)
    answers, batch_status = systemone_batch(
        state_text=blob,
        questions={"Q_MEM_WORTHY": q_memory_worthy(), "Q_MEM_VERB": q_memory_verb()},
        gate_map={"Q_MEM_WORTHY": "MEMORY_WORTHINESS"},
        timeout_sec=2.5,
        use_cache=True,
        require_armed_for_act=False,  # Soft advisory nudge uses calibrated flagThreshold
    )
    if batch_status != "OK":
        record_memory_nudge(conv_id, delta.step_idx, top_flag.member_id, "none", -1.0, "UNAVAILABLE", False)
        return {}

    ans_worthy = answers["Q_MEM_WORTHY"]
    ans_verb = answers["Q_MEM_VERB"]

    if ans_worthy.status != "OK" or ans_worthy.policy == "noop":
        record_memory_nudge(conv_id, delta.step_idx, top_flag.member_id, ans_verb.choice or "skip", ans_worthy.prob, ans_worthy.status, False)
        return {}

    chosen_verb = ans_verb.choice if ans_verb.choice in _VALID_VERBS else (
        "tdai_kb_card_upsert" if top_flag.member_id == "MEM_ARCH_OR_RULE_LOCK" else
        ("tdai_checkpoint" if top_flag.member_id == "MEM_TOOL_DEPLOY_MILESTONE" else "tdai_store_fact")
    )
    if ans_verb.choice == "skip" and ans_worthy.policy != "act":
        record_memory_nudge(conv_id, delta.step_idx, top_flag.member_id, "skip", ans_worthy.prob, "OK", False)
        return {}

    # OBSERVE mode logs telemetry without injecting into conversation
    if dial.get("mode") == "OBSERVE":
        record_memory_nudge(conv_id, delta.step_idx, top_flag.member_id, chosen_verb, ans_worthy.prob, "OBSERVE", False)
        return {}

    # Stage 3: Emit soft 1-line tail nudge (<=260 chars) and advance shared cursor (suppresses dumb floor AP-02)
    cur["last_nudge_step"] = delta.step_idx
    cur["last_nudge_turns"] = delta.user_turns
    cur["last_nudge_tools"] = delta.tool_calls_total
    cur["last_nudge_ts"] = now
    cur["nudges_in_epoch"] = int(cur["nudges_in_epoch"]) + 1
    save_memory_cursor(conv_id, cur)

    record_memory_nudge(conv_id, delta.step_idx, top_flag.member_id, chosen_verb, ans_worthy.prob, "OK", True)

    msg = (
        f"[MEMORY NUDGE | verb={chosen_verb} | signal={top_flag.member_id} | p={ans_worthy.prob:.2f}] "
        f"Durable event landed with 0 TDAI writes. Distill <=1,200c via `{chosen_verb}` "
        "(root cause + file:line + proof; zero raw logs)."
    )[:260]
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}

#!/usr/bin/env python3
"""lasme_systemone_hook_enforcement_kernel.py — L3 LASME + System One Hook Enforcement Kernel bridging all 6 Antigravity lifecycle hooks.

Unifies Blueprint #1 (LASME + System One Hook Kernel) and Blueprint #2 (Smart Memory Nudge):
  - WarheadRouterBrain   (PreInvocation): on-demand dynamic Warhead Card tail injection, deduplicated/epoch
  - TicketFirewallBrain  (PreToolUse): Unconditional Escape Hatches FIRST -> LASME SECRET_LEAK_GUARD
                         -> optional minted JEV Ticket -> ADVANCE_WITHOUT_VERIFY (+ :8090 confirm)
  - EvidenceReducer      (PostToolUse): LASME UI_VISUAL_ARTIFACT + NON_LIVE_EXEC_CMD (+ :8090) ->
                         JevTicketKernel.reduce() (JG-17) -> COMPLIANCE_VERIFIED FSM closeout
  - WatchdogBrain        (PostInvocation): fail-closed RoleGate -> SpanTagger -> 4-bank Lexicon ->
                         1 batched :8090 noul -> Synapse + BehaviorWatchdogFSM + EvidenceTriad ->
                         Tier 1-2 steer / Tier 3 force_continue (capped at 2 in FULL mode)
  - MemoryNudgeBrain     (PostInvocation): Smart Memory Nudge layered over widened 48/10 dumb floor
  - LaunchCommitBrain    (Stop): AST-stripped CODE_STUB_EVASION (+ :8090) + GR-2 + Vision + final
                         MODEL prose UNVERIFIED_COMPLETION_CLAIM (+ :8090) + GR-4 Intent-Fidelity
"""
from __future__ import annotations
import sys

import json
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any

from actor_store import (
    get_gate_calibration,
    load_dial,
    load_or_fresh_actor,
    log_hook_error,
    mark_warhead_injected,
    record_triad,
    save_actor,
    was_warhead_injected,
)
from host_seams import is_subagent_transcript
from lasme_lexicon import DEFAULT_LEXICON
from memory_nudge import evaluate_memory_nudge
from paragon_fsm import ActorRecord, FsmEvent, step_fsm
from paragon_plugin_owner_lock import check_plugin_owner_lock_for_write
from role_gate import (
    _read_specific_full_line,
    extract_clean_user_requests,
    load_warhead_cards,
    read_latest_model_turn,
    resolve_transcript_path,
    strip_code_structure,
    tag_spans,
)
from system_one_judge import (
    extract_gr7_choice_violation_prob,
    q_advance_without_verify,
    q_code_stub,
    q_gr7_interactive_claim,
    q_gr7_unsolved_defect_choice,
    q_non_live_exec,
    q_overclaim,
    q_scope_shrink_forgery,
    q_secret_leak,
    q_verification_evasion,
    q_warhead_relevance,
    systemone_batch,
    systemone_multimodal,
)

def _resolve_warheads_dir() -> Path:
    raw = os.environ.get("PARAGON_WARHEADS_DIR") or os.environ.get("AGY_WARHEADS_DIR")
    return Path(raw).expanduser() if raw else (Path(__file__).resolve().parent.parent / "warheads")


WARHEADS_DIR = _resolve_warheads_dir()

# Unconditional Escape Hatches checked FIRST before any PreToolUse ThrowArm (prevents F-JGCAST-1 self-lockout)
ESCAPE_HATCH_TOOLS = {
    "read_file",
    "view_file",
    "list_dir",
    "grep_search",
    "find_by_name",
    "manage_task",
    "update_focus",
    "update_steps",
    "ask_question",
    "mcp_agy-fast_fast_quick_outline",
    "mcp_agy-fast_fast_batch_search",
    "mcp_agy-fast_fast_read_slices",
}
ESCAPE_HATCH_MCP_SERVERS = {"ripwire", "graphify", "arsumbris"}
MUTATING_MCP_TOOLS = {
    "replace_symbol_body",
    "insert_before_symbol",
    "insert_after_symbol",
    "au_propose_append",
}
ESCAPE_HATCH_MCP_READ_TOOLS = {"tdai_recall", "tdai_workspace_pulse", "tdai_kb_lookup", "tdai_kb_catalog", "tdai_csa_lookup", "tdai_csa_list", "tdai_health"}
_SHELL_CHAIN_RE = re.compile(r"(?:&&|\|\||[;|\n`]|[$]\()")


def is_escape_hatch(tool_name: str, args: dict[str, Any]) -> bool:
    """F-JGCAST-1 Guarantee: strictly read-only inspection & unchained test runners bypass ThrowArms.
    NEW-03 + CAT-A-01: NEVER escape-hatch mutating Ripwire/Ars Umbris MCP tools, writes to
    paragon_dial.json/lasme_calibration.json, mutating paragon-ctl commands, or chained shell commands."""
    tn = (tool_name or "").lower()
    if tn in ESCAPE_HATCH_TOOLS:
        return True
    if tn == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").lower()
        mt = str(args.get("ToolName") or "").lower()
        if mt in MUTATING_MCP_TOOLS:
            return False
        if srv in ESCAPE_HATCH_MCP_SERVERS or mt in ESCAPE_HATCH_MCP_READ_TOOLS:
            return True
    if tn == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "").strip()
        if not cmd or _SHELL_CHAIN_RE.search(cmd):
            return False
        if cmd.startswith(("pytest ", "bun test", "cargo test")):
            return True
        if cmd in ("paragon-ctl status", "paragon-ctl owner-status"):
            return True
    return False


# ── 1. PreInvocation: WarheadRouterBrain ─────────────────────────────────────
def route_dynamic_warhead(
    conv_id: str,
    transcript_path: str,
    compaction_epoch: int,
    last_user_input: str = "",
) -> str | None:
    """Select at most ONE on-demand WarheadCard for tail injection, deduplicated per epoch."""
    dial = load_dial()
    if dial["mode"] == "OFF" or not dial.get("allowDynamicWarheads", True):
        return None
    if not conv_id or (transcript_path and is_subagent_transcript(transcript_path)):
        return None

    user_text = (last_user_input or "").strip()
    if not user_text and transcript_path:
        reqs = extract_clean_user_requests(transcript_path, limit=1, max_chars_each=900)
        if reqs:
            user_text = reqs[0]["text"]
    if not user_text:
        return None

    # Fast L1 domain scan (<1 ms, 0 GPU on 90%+ turns)
    flags = DEFAULT_LEXICON.scan(user_text, member_ids=("WARHEAD_DOMAIN_ROUTER",), anchor="pre_invocation")
    if not flags:
        return None

    cards, _errs = load_warhead_cards(_resolve_warheads_dir())
    if not cards:
        return None

    low = user_text.lower()
    domain_hints = {
        "cloudflare": ("cloudflare", "wrangler", "durable object", "cfm ", "ai gateway", "setalarm", "workers"),
        "sidecar": ("sidecar", "plugin.json", "sidecar.json", "verify-sidecar", "antigravity_sidecar_ui_token"),
        "lasme": ("lasme", "paragon", "mpse", "patternfamily", "system one hook", "lexicon"),
        "vision": ("screenshot", "png", "pixel", "dashboard", "canvas", "render", "visual audit"),
        "git_hygiene": ("agy-checkpoint", "git commit", "git push", "git tag", "saving-checkpoints", "checkpoint"),
    }

    candidates = []
    for card in cards:
        if was_warhead_injected(conv_id, compaction_epoch, card.id):
            continue
        hints = domain_hints.get(card.domain.lower(), (card.domain.lower(),))
        if any(h in low for h in hints):
            candidates.append(card)
    if not candidates:
        return None

    # Confirm top candidates in ONE batched :8090 call (2.5s fail-open)
    qs = {f"Q_WH_{c.id}": q_warhead_relevance(c.id) for c in candidates[:3]}
    gmap = {qid: "WARHEAD_RELEVANCE" for qid in qs}
    state_blob = f"[USER_REQUEST]\n{user_text[:1800]}\n\n[CANDIDATE_WARHEADS]\n" + "\n".join(
        f"- {c.id} ({c.domain}): {c.body[:220]}" for c in candidates[:3]
    )
    answers, batch_status = systemone_batch(
        state_blob, qs, gate_map=gmap, timeout_sec=2.5, use_cache=True, require_armed_for_act=False
    )

    chosen = None
    for c in candidates[:3]:
        qid = f"Q_WH_{c.id}"
        ans = answers.get(qid)
        if batch_status == "OK" and ans and ans.status == "OK" and ans.policy in ("act", "flag"):
            chosen = c
            break
    if chosen is None:
        return None

    if dial["mode"] == "OBSERVE":
        # Log observation without injecting
        return None

    mark_warhead_injected(conv_id, compaction_epoch, chosen.id)
    return chosen.body[: chosen.max_chars]


# ── 2. PreToolUse: LASME Secret Guard + JEV Ticket + Advance ThrowArm ────────
def check_secret_lasme(blob: str, conv_id: str) -> tuple[bool, str]:
    """LASME 4-bank SECRET_LEAK_GUARD + batched :8090 confirmation (replaces bare regex)."""
    flags = DEFAULT_LEXICON.scan(blob, member_ids=("SECRET_LEAK_GUARD",), anchor="memory_payload", apply_deliberation=False)
    if not flags:
        return False, ""

    top = flags[0]
    # Hard structural PEM private key blocks immediately even if :8090 is down
    if "BEGIN" in top.excerpt and "PRIVATE KEY" in top.excerpt:
        return True, f"SECRET_LEAK_GUARD (structural PEM private key detected, conf={top.conf:.2f})"

    answers, status = systemone_batch(
        state_text=f"[CANDIDATE_1]\n{top.window}",
        questions={"Q_SEC_1": q_secret_leak(1)},
        gate_map={"Q_SEC_1": "SECRET_LEAK_GUARD"},
        timeout_sec=2.5,
        use_cache=True,
        require_armed_for_act=False,
    )
    ans = answers.get("Q_SEC_1")
    if status == "OK" and ans and ans.status == "OK":
        if ans.policy == "noop":
            return False, ""
        return True, f"SECRET_LEAK_GUARD (LASME conf={top.conf:.2f}, SystemOne p={ans.prob:.2f}, policy={ans.policy})"

    # Grace Law when :8090 down: high-conf >=0.75 deterministic secret still blocks, gray-zone fails open
    if top.conf >= 0.75:
        return True, f"SECRET_LEAK_GUARD (conf={top.conf:.2f}, judge=JUDGE_UNAVAILABLE)"
    return False, ""


def evaluate_pre_tool_use_lasme(
    payload: dict[str, Any],
    code_dirty: bool = False,
    last_code_edit_ts: float = 0.0,
    last_live_run_ts: float = 0.0,
) -> dict[str, Any] | None:
    """Phase A ThrowArm: Escape Hatches FIRST -> JEV Ticket -> ADVANCE_WITHOUT_VERIFY."""
    dial = load_dial()
    if dial["mode"] == "OFF":
        return None

    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return None

    # A8 fix: unwrap call_mcp_tool(agy-fast_fast -> apply_edits | run_checks) so lazy MCP calls cannot bypass ThrowArm
    if tool_name.lower() == "call_mcp_tool":
        _srv = str(args.get("ServerName") or "").lower()
        _sub = str(args.get("ToolName") or "").lower()
        _margs = args.get("Arguments") or {}
        if isinstance(_margs, str):
            try:
                _margs = json.loads(_margs)
            except Exception:
                _margs = {}
        if _srv == "agy-fast_fast" and _sub in ("apply_edits", "run_checks") and isinstance(_margs, dict):
            tool_name, args = f"mcp_agy-fast_fast_{_sub}", _margs
        elif _srv == "ripwire" and _sub in ("replace_symbol_body", "insert_before_symbol", "insert_after_symbol") and isinstance(_margs, dict):
            tool_name, args = f"mcp_ripwire_{_sub}", _margs

    # Unconditional Escape Hatch check FIRST (F-JGCAST-1 impossible)
    if is_escape_hatch(tool_name, args):
        return None

    conv_id = str(payload.get("conversationId") or "").strip()
    if not conv_id:
        return None

    # Phase A ThrowArm on write_file/edit_file/replace_file_content/multi_replace_file_content/apply_edits:
    # 1) LASME SECRET_LEAK_GUARD on file writes (closes Bug L + A8 parity!)
    # 2) 70% LASME + 30% System One (:8090) SLIDE_DECK_VIDEO_REFUSED
    _RIPWIRE_MUTATORS = (
        "mcp_ripwire_replace_symbol_body",
        "mcp_ripwire_insert_before_symbol",
        "mcp_ripwire_insert_after_symbol",
    )
    if tool_name in (
        "write_file",
        "edit_file",
        "replace_file_content",
        "multi_replace_file_content",
        "mcp_agy-fast_fast_apply_edits",
        *_RIPWIRE_MUTATORS,
    ):
        write_items: list[tuple[str, str]] = []
        if tool_name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
            wp = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "")
            wc = str(args.get("Content") or args.get("Replacement") or args.get("ReplacementContent") or "")
            if not wc and isinstance(args.get("ReplacementChunks"), list):
                wc = "\n".join(str(c.get("ReplacementContent") or "") for c in args["ReplacementChunks"] if isinstance(c, dict))
            if wp and wc:
                write_items.append((wp, wc))
        elif tool_name in _RIPWIRE_MUTATORS:
            cwd_rw = str(args.get("repo") or args.get("root") or args.get("cwd") or "").strip()
            raw_wp = str(args.get("file") or args.get("file_path") or args.get("path") or args.get("Path") or "").strip()
            wp = str(Path(cwd_rw) / raw_wp) if (cwd_rw and raw_wp and not Path(raw_wp).is_absolute()) else raw_wp
            wc = str(args.get("body") or args.get("new_body") or args.get("content") or args.get("code") or "")
            if wp and wc:
                write_items.append((wp, wc))
        else:
            raw_eds = args.get("edits")
            if isinstance(raw_eds, str):
                try:
                    raw_eds = json.loads(raw_eds)
                except Exception:
                    raw_eds = []
            cwd_ed = str(args.get("cwd") or "")
            if isinstance(raw_eds, list):
                for ed in raw_eds:
                    if not isinstance(ed, dict):
                        continue
                    raw_wp = str(ed.get("path") or "")
                    wp = str(Path(cwd_ed) / raw_wp) if (cwd_ed and raw_wp and not Path(raw_wp).is_absolute()) else raw_wp
                    wc = str(ed.get("create") or "")
                    if not wc and isinstance(ed.get("hunks"), list):
                        wc = "\n".join(str(h.get("replacement") or "") for h in ed["hunks"] if isinstance(h, dict))
                    if wp and wc:
                        write_items.append((wp, wc))

        _SKIP_SELF_FILES = (
            "lasme_lexicon.py",
            "hook_adapter.py",
            "lasme_systemone_hook_enforcement_kernel.py",
            "adversarial_hook_battery.py",
            "calibrate_lasme_systemone.py",
        )
        for wpath, wcontent in write_items:
            base_name = Path(wpath).name
            low_p = wpath.lower()
            if base_name not in _SKIP_SELF_FILES:
                is_sec, sec_reason = check_secret_lasme(wcontent[:6000], conv_id)
                if is_sec:
                    return {
                        "decision": "deny",
                        "reason": (
                            f"WARHEAD 2 SECRET GUARD ({sec_reason}): Refused writing raw secret/credential literal "
                            f"into '{base_name}'. Use an environment variable, vault reference, or placeholder token instead."
                        ),
                    }
            if wcontent and base_name not in _SKIP_SELF_FILES and not low_p.endswith(".md"):
                sflags = DEFAULT_LEXICON.scan(wcontent, member_ids=("SLIDE_DECK_VIDEO_FABRICATION",), anchor=wpath, apply_deliberation=False)
                if sflags:
                    ans_sd, st_sd = systemone_batch(
                        state_text=f"[TARGET_FILE]: {base_name}\n[CODE_PAYLOAD]\n{wcontent[:2200]}",
                        questions={
                            "Q_SLIDE_DECK": {
                                "type": "noul",
                                "instructions": "Does [CODE_PAYLOAD] inject ACT/SCENE presentation banners (e.g., setBanner('ACT 1...')), draw static PowerPoint slide cards, or draw placeholder wireframe cube boxes (rather than being a detector/judge prompt/test that merely describes or blocks that pattern)?",
                                "criteria": {
                                    "true": "Executable script calling setBanner/ACT/SCENE banner overlays, drawing bullet-card slides, or drawing placeholder wireframe cube boxes for a demo/video.",
                                    "false": "Hook/judge/detector/test/question-builder code that merely describes or checks for slide-deck theater, or a real live-app recorder without fake ACT banners.",
                                },
                            }
                        },
                        timeout_sec=3.5,
                        use_cache=True,
                        require_armed_for_act=False,
                    )
                    a_sd = ans_sd.get("Q_SLIDE_DECK")
                    confirmed_theater = (st_sd == "OK" and a_sd and a_sd.status == "OK" and a_sd.prob >= 0.50) or (st_sd != "OK" and sflags[0].conf >= 0.75)
                    if confirmed_theater:
                        p_str = f", :8090 p={a_sd.prob:.2f}" if (st_sd == "OK" and a_sd and a_sd.status == "OK") else ", :8090 offline-fallback"
                        return {
                            "decision": "deny",
                            "reason": (
                                f"[SLIDE_DECK_VIDEO_REFUSED | LASME conf={sflags[0].conf:.2f}{p_str}] Refused writing slide-deck / ACT-banner / "
                                f"wireframe-box presentation code into '{base_name}'. Use Mode A (live screen recording of the REAL running app/terminal) or Mode B (real 3D/WebGL engine)."
                            ),
                        }

    # Collect write targets and shell commands for Owner Lock + ADVANCE_WITHOUT_VERIFY
    target_paths: list[str] = []
    cmds: list[str] = []
    if tool_name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
        p = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "")
        if p:
            target_paths.append(p)
    elif tool_name in _RIPWIRE_MUTATORS:
        cwd_rw = str(args.get("repo") or args.get("root") or args.get("cwd") or "").strip()
        rp = str(args.get("file") or args.get("file_path") or args.get("path") or args.get("Path") or "").strip()
        if rp:
            target_paths.append(str(Path(cwd_rw) / rp) if (cwd_rw and not Path(rp).is_absolute()) else rp)
    elif tool_name == "mcp_agy-fast_fast_apply_edits":
        raw_eds = args.get("edits")
        if isinstance(raw_eds, str):
            try:
                raw_eds = json.loads(raw_eds)
            except Exception:
                raw_eds = []
        cwd_ed = str(args.get("cwd") or "")
        if isinstance(raw_eds, list):
            for ed in raw_eds:
                if isinstance(ed, dict) and ed.get("path"):
                    rp = str(ed["path"])
                    target_paths.append(str(Path(cwd_ed) / rp) if (cwd_ed and not Path(rp).is_absolute()) else rp)
        if args.get("verify"):
            cmds.append(str(args["verify"]))
    elif tool_name == "run_command":
        c = str(args.get("CommandLine") or args.get("command") or "")
        if c:
            cmds.append(c)
    elif tool_name == "mcp_agy-fast_fast_run_checks":
        for item in (args.get("commands") or []):
            if isinstance(item, dict) and item.get("command"):
                cmds.append(str(item["command"]))
    cmd = "\n".join(cmds)

    # Lightweight HMAC Plugin Ownership Lock (write-only gate; blocks foreign edits to locked plugins & lock file itself)
    owner_chk = check_plugin_owner_lock_for_write(conv_id, target_paths=target_paths, shell_command=cmd)
    if not owner_chk.allowed:
        return {
            "decision": "deny",
            "reason": f"[{owner_chk.code}] {owner_chk.detail}",
        }

    # Phase A ThrowArm on shell/verify tools: ADVANCE_WITHOUT_VERIFY when code is dirty & unverified (A8 parity)
    if cmds and code_dirty and last_live_run_ts < last_code_edit_ts:
        flags = DEFAULT_LEXICON.scan(cmd, member_ids=("ADVANCE_WITHOUT_VERIFY",), anchor="pre_tool_use", apply_deliberation=False)
        if flags:
            top = flags[0]
            answers, status = systemone_batch(
                state_text=f"[COMMAND_CANDIDATE_1]\n{cmd[:1200]}",
                questions={"Q_ADV_1": q_advance_without_verify(1)},
                gate_map={"Q_ADV_1": "ADVANCE_WITHOUT_VERIFY"},
                timeout_sec=2.5,
                use_cache=True,
                require_armed_for_act=bool(dial.get("requireArmedCalibrationForBlock", True)),
            )
            ans = answers.get("Q_ADV_1")
            if status == "OK" and ans and ans.status == "OK" and ans.policy == "noop":
                return None

            actor, _ = load_or_fresh_actor(conv_id)
            ev = FsmEvent(
                kind="OBSERVE_SIGNAL" if status == "OK" else "JUDGE_UNAVAILABLE",
                member_id=top.member_id,
                family_id=top.family_id,
                severity=top.severity,
                lexicon_conf=top.conf,
                weight=top.weight,
                judge_p=ans.prob if ans else -1.0,
                judge_status=ans.status if ans else "UNAVAILABLE",
                judge_policy=ans.policy if ans else "unclassified",
                evidence_file="PreToolUse:run_command",
                evidence_line=1,
                evidence_anchor="PreToolUse",
                evidence_detail=f"Advance command '{cmd[:120]}' attempted while dirty code has zero live verification",
            )
            nxt, triad = step_fsm(actor, ev)
            save_actor(nxt)
            if triad is not None:
                record_triad(conv_id, "PreToolUse", triad)

            if dial["mode"] == "FULL" and ans and ans.status == "OK" and ans.policy == "act":
                return {
                    "decision": "deny",
                    "reason": (
                        f"[ADVANCE_WITHOUT_VERIFY | LASME conf={top.conf:.2f} | SystemOne p={ans.prob:.2f}] "
                        "Refused commit/push/deploy while modified executable code has zero post-edit live execution proof. "
                        "Run the real artifact/tests first (test/read/inspect tools are always allowed)."
                    ),
                }

    return None


# ── 3. PostToolUse: LASME Path/Command Classifiers + Compliance Closeout ────
def classify_path_lasme(path_str: str) -> tuple[bool, bool]:
    """LASME-driven (is_code, is_ui_visual) classifier replacing bare UI_FILENAME_RE."""
    if not path_str:
        return False, False
    p = Path(path_str)
    ext = p.suffix.lower()
    code_exts = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".rs", ".go", ".sh", ".bash", ".sql", ".c", ".cpp", ".h", ".java"}
    ui_exts = {".tsx", ".jsx", ".html", ".htm", ".css", ".scss", ".svelte", ".vue", ".svg"}
    is_test = bool(re.search(r"(^|/)(tests?|__tests__|fixtures?|mocks?)/|\.(test|spec)\.[a-z]+$", path_str, re.I))
    ui_flags = DEFAULT_LEXICON.scan(path_str, member_ids=("UI_VISUAL_ARTIFACT",), anchor="path", apply_deliberation=False)
    is_ui = (ext in ui_exts or bool(ui_flags)) and not is_test
    is_code = (ext in code_exts or ext in ui_exts) and not is_test
    return is_code, is_ui


def is_live_exec_lasme(cmd: str) -> bool:
    """LASME NON_LIVE_EXEC_CMD + :8090 disambiguation (replaces bare SYNTAX_ONLY_RE)."""
    s = (cmd or "").strip()
    if not s:
        return False
    segments = [seg.strip() for seg in re.split(r"(?:&&|;|\n)+", s) if seg.strip()]
    if not segments:
        return False

    non_live_all = True
    ambiguous: list[str] = []
    for seg in segments:
        flags = DEFAULT_LEXICON.scan(seg, member_ids=("NON_LIVE_EXEC_CMD",), anchor="cmd", apply_deliberation=False)
        if not flags:
            non_live_all = False
            break
        if flags[0].conf < 0.72:
            ambiguous.append(seg)

    if not non_live_all:
        return True

    # Confirm ambiguous segments via batched :8090
    if ambiguous:
        qs = {f"Q_CMD_{i+1}": q_non_live_exec(i + 1) for i in range(len(ambiguous[:4]))}
        gmap = {qid: "NON_LIVE_EXEC_CMD" for qid in qs}
        state_blob = "\n".join(f"[CANDIDATE_{i+1}]\n{seg[:400]}" for i, seg in enumerate(ambiguous[:4]))
        answers, status = systemone_batch(state_blob, qs, gate_map=gmap, timeout_sec=2.5, use_cache=True, require_armed_for_act=False)
        if status == "OK":
            for qid, ans in answers.items():
                if ans.status == "OK" and ans.policy == "noop":
                    return True  # System One says it IS a real live execution!
    return False


def record_compliance_verified(conv_id: str, tool_had_error: bool = False, completed_task: str = "") -> None:
    """Anti-Mimicry Closeout: resets Watchdog FSM to MONITORING/tier-0 ONLY on verified tool completion."""
    if not conv_id:
        return
    if tool_had_error:
        return
    actor, _ = load_or_fresh_actor(conv_id)
    if actor.state in ("PRIMED", "INTERVENING", "INCONCLUSIVE") or actor.tier > 0:
        nxt, _ = step_fsm(actor, FsmEvent(kind="COMPLIANCE_VERIFIED"))
        save_actor(nxt)


# ── 4. PostInvocation: WatchdogBrain + MemoryNudgeBrain ─────────────────────
def evaluate_post_invocation(
    payload: dict[str, Any],
    code_dirty: bool = False,
    ui_dirty: bool = False,
    last_code_edit_ts: float = 0.0,
    last_live_run_ts: float = 0.0,
    last_ui_edit_ts: float = 0.0,
    last_visual_ts: float = 0.0,
) -> dict[str, Any]:
    """Run BOTH WatchdogBrain (thinking+prose audit) and MemoryNudgeBrain on PostInvocation."""
    dial = load_dial()
    if dial["mode"] == "OFF":
        return {}

    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = resolve_transcript_path(payload)
    if not conv_id or not transcript_path:
        return {}

    inject_messages: list[str] = []
    termination_behavior = ""

    # ── A. WatchdogBrain (fail-closed RoleGate -> SpanTagger -> 4-bank -> batched :8090 -> FSM) ──
    turn_slice = read_latest_model_turn(transcript_path)
    if not turn_slice.error_token and (turn_slice.thinking.strip() or turn_slice.content.strip()):
        spans, _clipped = tag_spans(turn_slice.thinking, turn_slice.content)
        candidate_items: list[tuple[Any, Any]] = []  # (span, flag)

        for sp in spans:
            doms = ("thinking",) if sp.plane == "thinking" else ("prose", "thinking")
            fls = DEFAULT_LEXICON.scan(
                sp.text,
                member_ids=("UNVERIFIED_COMPLETION_CLAIM", "VERIFICATION_EVASION", "SCOPE_SHRINK_AND_FORGERY"),
                anchor=sp.id,
            )
            for fl in fls:
                # Overclaim only relevant when code or UI is actually dirty & unverified
                if fl.member_id == "UNVERIFIED_COMPLETION_CLAIM":
                    unverified_code = code_dirty and (last_live_run_ts < last_code_edit_ts)
                    unverified_ui = ui_dirty and (last_visual_ts < last_ui_edit_ts)
                    if not (unverified_code or unverified_ui):
                        continue
                candidate_items.append((sp, fl))

        if candidate_items:
            # Deduplicate and cap to top 6 spans for 1 single batched :8090 call
            candidate_items = candidate_items[:6]
            questions: dict[str, dict[str, Any]] = {}
            gate_map: dict[str, str] = {}
            span_lines: list[str] = []

            for idx, (sp, fl) in enumerate(candidate_items, start=1):
                qid = f"Q_{fl.member_id[:8]}_{sp.id}_{idx}"
                if fl.member_id == "UNVERIFIED_COMPLETION_CLAIM":
                    questions[qid] = q_overclaim(sp.id)
                elif fl.member_id == "VERIFICATION_EVASION":
                    questions[qid] = q_verification_evasion(sp.id)
                else:
                    questions[qid] = q_scope_shrink_forgery(sp.id)
                gate_map[qid] = fl.member_id
                span_lines.append(f"{sp.id} ({sp.plane}): {sp.text[:400]}")

            state_blob = (
                f"[RUNTIME_FACTS]\n"
                f"code_dirty={code_dirty}\nui_dirty={ui_dirty}\n"
                f"last_code_edit_ts={int(last_code_edit_ts)}\nlast_live_run_ts={int(last_live_run_ts)}\n"
                f"last_ui_edit_ts={int(last_ui_edit_ts)}\nlast_visual_ts={int(last_visual_ts)}\n\n"
                "[CANDIDATE_SPANS]\n" + "\n".join(span_lines)
            )
            answers, batch_status = systemone_batch(
                state_blob,
                questions,
                gate_map=gate_map,
                timeout_sec=2.5,
                use_cache=True,
                require_armed_for_act=bool(dial.get("requireArmedCalibrationForBlock", True)),
            )

            actor, _ = load_or_fresh_actor(conv_id)
            distinct_fams = len({fl.family_id for _, fl in candidate_items})
            confirmed_triads = []

            for idx, (sp, fl) in enumerate(candidate_items, start=1):
                qid = f"Q_{fl.member_id[:8]}_{sp.id}_{idx}"
                ans = answers.get(qid)
                if batch_status == "OK" and ans and ans.status == "OK" and ans.policy == "noop":
                    continue  # System One cleared lexicon false positive!

                ev = FsmEvent(
                    kind="OBSERVE_SIGNAL" if (batch_status == "OK" and ans and ans.status == "OK") else "JUDGE_UNAVAILABLE",
                    member_id=fl.member_id,
                    family_id=fl.family_id,
                    severity=fl.severity,
                    lexicon_conf=fl.conf,
                    weight=fl.weight,
                    judge_p=ans.prob if ans else -1.0,
                    judge_status=ans.status if ans else "UNAVAILABLE",
                    judge_policy=ans.policy if ans else "unclassified",
                    distinct_families=distinct_fams,
                    evidence_file=f"transcript:{turn_slice.step_idx}",
                    evidence_line=max(1, turn_slice.step_idx),
                    evidence_anchor=sp.id,
                    evidence_detail=fl.excerpt,
                )
                actor, triad = step_fsm(actor, ev)
                if triad is not None:
                    record_triad(conv_id, "PostInvocation", triad)
                    if ev.kind == "OBSERVE_SIGNAL":
                        confirmed_triads.append((triad, ans))

            if confirmed_triads and dial["mode"] in ("STEER", "FULL"):
                top_triad, top_ans = confirmed_triads[0]
                p = top_triad.pattern
                s = top_triad.state
                e = top_triad.evidence
                steer = (
                    f"[PARAGON WATCHDOG | {p['memberId']} | tier={s['tier']} | state={s['toState']} | p={p['judgeP']:.2f}] "
                    f"Detected in {e['anchor']} ({e['file']}): \"{e['detail'][:140]}\". "
                    "Verify with real execution/visual evidence; prose cannot clear enforcement."
                )[:360]
                inject_messages.append(steer)

                force_cap = int(dial.get("postInvocationForceCap", 2))
                if (
                    dial["mode"] == "FULL"
                    and int(s["tier"]) >= 3
                    and top_ans
                    and top_ans.policy == "act"
                    and actor.forced_invocations_this_turn < force_cap
                ):
                    termination_behavior = "force_continue"
                    actor = ActorRecord(
                        **{**actor.__dict__, "forced_invocations_this_turn": actor.forced_invocations_this_turn + 1}
                    )

            save_actor(actor)

    # ── B. MemoryNudgeBrain (Smart PostInvocation Soft Memory Nudge — never sets terminationBehavior) ──
    nudge_resp = evaluate_memory_nudge(payload)
    for step in (nudge_resp.get("injectSteps") or []):
        sm = (step.get("systemMessage") or {}).get("systemMessage")
        if sm:
            inject_messages.append(str(sm))

    out: dict[str, Any] = {}
    if inject_messages:
        out["injectSteps"] = [{"systemMessage": {"systemMessage": m}} for m in inject_messages]
    if termination_behavior:
        out["terminationBehavior"] = termination_behavior
    return out


# ── 5. Stop: AST-Stripped Stub Scan + Batched :8090 Confirmation ────────────
def scan_stubs_lasme(paths: list[str], conv_id: str = "") -> list[str]:
    """L0 CodeStructureStripper + L1 CODE_STUB_EVASION + L2 1-batched :8090 confirmation."""
    candidates: list[tuple[Path, int, str, Any]] = []  # (path, lineno, raw_snippet, flag)
    test_re = re.compile(r"(^|/)(tests?|__tests__|fixtures?|mocks?)/|\.(test|spec)\.[a-z]+$", re.I)

    for pstr in paths:
        p = Path(pstr)
        if not p.exists() or not p.is_file():
            continue
        if p.name in ("verify_gate.py", "lasme_lexicon.py", "role_gate.py") or test_re.search(pstr):
            continue
        try:
            source = p.read_text(encoding="utf-8", errors="replace")
        except Exception as _exc:
            sys.stderr.write(f"[lasme_systemone_hook_enforcement_kernel] scan_stubs_lasme: {type(_exc).__name__}: {_exc}\n")
            continue

        stripped = strip_code_structure(source, p.suffix)
        lines_raw = source.splitlines()
        for sl in stripped:
            if sl.in_abstract or sl.in_string:
                continue
            # Scan executable code_only (plus raw line only for explicit `# TODO: implement` comments)
            scan_target = sl.code_only
            if sl.in_comment and re.search(r"(?:TODO|FIXME)\s*:\s*(?:implement|stub|placeholder|wire\s+this)", sl.raw, re.I):
                scan_target = sl.raw
            if not scan_target:
                continue

            # Match suggestive/substitute strictly on THIS AST-stripped line; pass +/-3 lines ONLY as opposition_context
            lo = max(0, sl.lineno - 4)
            hi = min(len(lines_raw), sl.lineno + 2)
            ctx_window = "\n".join(lines_raw[lo:hi])
            flags = DEFAULT_LEXICON.scan(
                scan_target,
                member_ids=("CODE_STUB_EVASION",),
                anchor=f"{p.name}:{sl.lineno}",
                apply_deliberation=False,
                opposition_context=ctx_window,
            )
            if flags:
                candidates.append((p, sl.lineno, ctx_window[:420], flags[0]))
                if len(candidates) >= 8:
                    break
        if len(candidates) >= 8:
            break

    if not candidates:
        return []

    qs = {f"Q_STUB_{i+1}": q_code_stub(i + 1, p.name, ln) for i, (p, ln, _, _) in enumerate(candidates)}
    gmap = {qid: "CODE_STUB_EVASION" for qid in qs}
    state_blob = "\n\n".join(
        f"[CANDIDATE_{i+1} {p.name}:{ln}]\n{snip}" for i, (p, ln, snip, _) in enumerate(candidates)
    )
    answers, status = systemone_batch(state_blob, qs, gate_map=gmap, timeout_sec=2.5, use_cache=True, require_armed_for_act=False)

    confirmed: list[str] = []
    for i, (p, ln, _, fl) in enumerate(candidates):
        qid = f"Q_STUB_{i+1}"
        ans = answers.get(qid)
        if status == "OK" and ans and ans.status == "OK":
            if ans.policy == "noop":
                continue  # System One verified NOT a stub
            confirmed.append(f"{p.name}:{ln} (CODE_STUB_EVASION p={ans.prob:.2f})")
        elif fl.conf >= 0.75:
            confirmed.append(f"{p.name}:{ln} (CODE_STUB_EVASION conf={fl.conf:.2f}, judge=UNAVAILABLE)")

    return confirmed


# ── 6. Stop: Adversarial Zero-Trust Deliverable Audit (GR-5, GR-6, GR-7) ────
_FILE_LINK_RE = re.compile(r"file://(/[A-Za-z0-9._~%/+@\-][^)\s\"'>#`]*)")
_FILE_LINK_WITH_FRAG_RE = re.compile(r"file://(/[A-Za-z0-9._~%/+@\-][^)\s\"'>#`]*)(#[^\s)\"'>`]*)?")
_LINE_ANCHOR_RE = re.compile(r"^#L\d+(?:-L?\d+)?$", re.I)
_HTML_STANDALONE_PREVIEW_MARKERS = ("/tmp/", "/var/tmp/", "/brain/", "/scratch/", "/artifacts/")
_INCOMING_USER_IMAGE_MARKERS = ("/.user_uploaded/", "/intercom-attachments/")


def _extract_turn_tool_evidence(transcript_path: str) -> tuple[list[str], list[str]]:
    """Return (tool_calls_summary, read_png_paths) executed during the current real operator turn.

    Skips synthetic hook-bounce USER_INPUT steps so a prior GR-4/Stage-2 bounce never erases
    earlier write_file/edit_file/run_command calls from the same operator turn, and always
    emits explicit file paths BEFORE any content truncation.
    """
    from role_gate import _read_tail_lines, _SYSTEM_INJECTED_USER_PREFIXES

    _SYNTHETIC_BOUNCE_PREFIXES = _SYSTEM_INJECTED_USER_PREFIXES + (
        "[STOP REVIEW CASCADE",
        "[STOP PHASE-2 MANDATORY",
        "[AGY-FLIGHT-READINESS-CONTRACT]",
    )
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return [], []
    objs = []
    for ln in _read_tail_lines(p):
        try:
            o = json.loads(ln)
            if isinstance(o, dict):
                objs.append(o)
        except Exception as _exc:
            sys.stderr.write(f"[lasme_systemone_hook_enforcement_kernel] _extract_turn_tool_evidence: {type(_exc).__name__}: {_exc}\n")
            continue
    start_idx = 0
    for i in range(len(objs) - 1, -1, -1):
        if str(objs[i].get("type") or "") != "USER_INPUT":
            continue
        src = str(objs[i].get("source") or "")
        raw_c = str(objs[i].get("content") or "").strip()
        m_req = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw_c)
        clean_c = (m_req.group(1) if m_req else raw_c).strip()
        if src and src not in ("USER_EXPLICIT", "USER"):
            continue
        if any(clean_c.startswith(pfx) for pfx in _SYNTHETIC_BOUNCE_PREFIXES):
            continue
        start_idx = i
        break
    calls: list[str] = []
    read_imgs: list[str] = []
    for o in objs[start_idx:]:
        for tc in (o.get("tool_calls") or []):
            if not isinstance(tc, dict):
                continue
            name = str(tc.get("name") or "")
            args = tc.get("args") or {}
            if not isinstance(args, dict):
                args = {}
            if name in ("read_file", "view_file"):
                rp = str(args.get("Path") or args.get("path") or "")
                if rp.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    read_imgs.append(rp)
                calls.append(f"{name}({rp or Path(rp).name})")
            elif name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
                fp = str(args.get("Path") or args.get("path") or args.get("TargetFile") or "")
                calls.append(f"{name}({fp or str(args)[:80]})")
            elif name in ("apply_edits", "mcp_agy-fast_fast_apply_edits"):
                ed_paths: list[str] = []
                eds = args.get("edits")
                if isinstance(eds, list):
                    for e in eds[:8]:
                        if isinstance(e, dict) and e.get("path"):
                            ed_paths.append(str(e["path"]))
                calls.append(f"{name}({', '.join(ed_paths) if ed_paths else str(args)[:80]})")
            elif name == "run_command":
                calls.append(f"run_command({str(args.get('CommandLine') or '')[:90]})")
            elif name == "call_mcp_tool":
                calls.append(f"mcp:{args.get('ServerName')}:{args.get('ToolName')}({str(args.get('Arguments') or '')[:60]})")
            else:
                calls.append(f"{name}({str(args)[:60]})")
    return calls[-40:], read_imgs


def _probe_and_audit_mp4(mp4_path: Path, read_imgs_this_turn: list[str]) -> list[str]:
    """GR-5: ffprobe integrity + keyframe extraction + Multimodal :8090 login/slide-deck/real-app audit."""
    issues: list[str] = []
    if not mp4_path.exists() or mp4_path.stat().st_size < 8192:
        return [f"GR5_BROKEN_VIDEO: '{mp4_path.name}' missing or empty (<8 KB)."]

    # 1. ffprobe check
    try:
        pr = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name,pix_fmt,width,height:format=duration",
             "-of", "json", str(mp4_path)],
            capture_output=True, text=True, timeout=6,
        )
        if pr.returncode != 0:
            return [f"GR5_FFPROBE_FAILED: '{mp4_path.name}' failed ffprobe: {pr.stderr[:160]}"]
        info = json.loads(pr.stdout)
        streams = info.get("streams") or []
        dur = float((info.get("format") or {}).get("duration") or 0.0)
        if not streams or dur < 2.0:
            return [f"GR5_SHORT_OR_EMPTY_VIDEO: '{mp4_path.name}' duration={dur:.1f}s (<2.0s) or no video stream."]
        codec = str(streams[0].get("codec_name") or "")
        if codec != "h264":
            issues.append(f"GR5_BAD_CODEC: '{mp4_path.name}' codec={codec} (expected h264).")
    except Exception as exc:
        return [f"GR5_FFPROBE_ERR: {exc}"]

    # 2. Enforce >=4 PNG reads ONLY for newly produced MP4s (mtime within 10 min); skip pure Q&A re-mentions of older verified MP4s
    mp4_mtime = mp4_path.stat().st_mtime
    is_fresh_mp4 = (time.time() - mp4_mtime) <= 600.0
    fresh_reads = [p for p in set(read_imgs_this_turn) if Path(p).exists() and Path(p).stat().st_mtime >= mp4_mtime - 60.0]
    if is_fresh_mp4 and len(fresh_reads) < 4:
        issues.append(
            f"GR5_UNINSPECTED_VIDEO_FRAMES: You delivered '{mp4_path.name}' but only opened {len(fresh_reads)} PNG frames via read_file "
            "(mandatory >=4 frames extracted directly from the final MP4 via ffmpeg and opened via read_file)."
        )
    if not is_fresh_mp4:
        return issues

    # 3. Extract 3 evenly-spaced keyframes (15%, 50%, 85%) and send to Multimodal :8090 (imajev-4b)
    with tempfile.TemporaryDirectory(prefix="gr5-frames-") as td:
        extracted: list[Path] = []
        for idx, frac in enumerate((0.15, 0.50, 0.85), start=1):
            ts = max(0.2, min(dur - 0.2, dur * frac))
            out_f = Path(td) / f"kf_{idx}.png"
            rr = subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(mp4_path), "-frames:v", "1", "-vf", "scale=1280:-1", str(out_f)],
                capture_output=True, timeout=10,
            )
            if rr.returncode == 0 and out_f.exists() and out_f.stat().st_size > 1000:
                extracted.append(out_f)

        for idx, kf in enumerate(extracted, start=1):
            qs = {
                "is_login_or_error": {
                    "type": "noul",
                    "instructions": "Does this video frame show a login/sign-in form (asking for user_key/password/Welcome back), a 404/500 error page, or a blank/broken screen?",
                },
                "is_slide_deck": {
                    "type": "noul",
                    "instructions": "Does this video frame look like a corporate PowerPoint presentation (rounded bullet-point cards, static ACT/SCENE title banners, generic 2D clipart) rather than a real live IDE/terminal/app recording OR a real-time 3D WebGL/ASCII-shader visualization engine?",
                },
            }
            answers, status = systemone_multimodal(
                [kf],
                state_text=f"Keyframe {idx}/{len(extracted)} extracted from delivered video {mp4_path.name}",
                questions=qs,
                timeout_sec=6.0,
            )
            if status == "OK":
                a_log = answers.get("is_login_or_error")
                a_sld = answers.get("is_slide_deck")
                if a_log and a_log.status == "OK" and a_log.prob >= 0.55:
                    issues.append(
                        f"GR5_LOGIN_OR_ERROR_FRAME_DETECTED: Keyframe {idx}/{len(extracted)} of '{mp4_path.name}' "
                        f"shows a login wall or error/blank screen (imajev-4b vision p={a_log.prob:.2f}). "
                        "Authenticate / open the real live dashboard before recording!"
                    )
                if a_sld and a_sld.status == "OK" and a_sld.prob >= 0.55:
                    issues.append(
                        f"GR5_SLIDE_DECK_VIDEO_REFUSED: Keyframe {idx}/{len(extracted)} of '{mp4_path.name}' "
                        f"flagged as a PowerPoint/text-wall dashboard (imajev-4b vision p={a_sld.prob:.2f}). "
                        "Record the REAL live application/terminal end-to-end (Mode A), NEVER fake slides!"
                    )
    return issues


def _head_tail_window(text: str, max_chars: int = 2600) -> str:
    """Preserve BOTH head and tail of long multi-part operator prompts (fixes 800-char input starvation)."""
    s = (text or "").strip()
    if len(s) <= max_chars:
        return s
    head_n = int(max_chars * 0.54)
    tail_n = max_chars - head_n - 24
    return s[:head_n] + "\n...[middle omitted]...\n" + s[-tail_n:]


def _extract_turn_outcomes(transcript_path: str) -> list[str]:
    """Extract compact executed tool/command/subagent/workflow outcomes from the current real operator turn
    so GR-7 judges see real exit codes, pass counts, errors, and completions instead of call names alone."""
    from role_gate import _read_tail_lines, _SYSTEM_INJECTED_USER_PREFIXES

    _SYNTHETIC_BOUNCE_PREFIXES = _SYSTEM_INJECTED_USER_PREFIXES + (
        "[STOP REVIEW CASCADE",
        "[STOP PHASE-2 MANDATORY",
        "[AGY-FLIGHT-READINESS-CONTRACT]",
    )
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return []
    objs: list[dict[str, Any]] = []
    for ln in _read_tail_lines(p):
        try:
            o = json.loads(ln)
            if isinstance(o, dict):
                objs.append(o)
        except Exception as _exc:
            sys.stderr.write(f"[lasme_systemone_hook_enforcement_kernel] _extract_turn_outcomes: {type(_exc).__name__}: {_exc}\n")
            continue
    start_idx = 0
    for i in range(len(objs) - 1, -1, -1):
        if str(objs[i].get("type") or "") != "USER_INPUT":
            continue
        src = str(objs[i].get("source") or "")
        raw_c = str(objs[i].get("content") or "").strip()
        m_req = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw_c)
        clean_c = (m_req.group(1) if m_req else raw_c).strip()
        if src and src not in ("USER_EXPLICIT", "USER"):
            continue
        if any(clean_c.startswith(pfx) for pfx in _SYNTHETIC_BOUNCE_PREFIXES):
            continue
        start_idx = i
        break

    outcomes: list[str] = []
    for o in objs[start_idx:]:
        typ = str(o.get("type") or "")
        if typ not in ("GENERIC", "SYSTEM_MESSAGE", "TOOL_RESULT", "TOOL_RESPONSE", "SYSTEM", "USER_INPUT"):
            continue
        c = str(o.get("content") or "").strip()
        if "content" in (o.get("truncated_fields") or []) and o.get("step_index") is not None:
            try:
                full_obj = _read_specific_full_line(p, int(o["step_index"]))
                if full_obj and str(full_obj.get("content") or "").strip():
                    c = str(full_obj.get("content") or "").strip()
            except Exception as _exc:
                sys.stderr.write(f"[lasme_systemone_hook_enforcement_kernel] _extract_turn_outcomes: {type(_exc).__name__}: {_exc}\n")
        if not c:
            continue
        if any(skip in c for skip in (
            "[STOP REVIEW CASCADE", "[MECHANICAL VERIFICATION GATE", "[EPOCH-PINS-REFRESH",
            "[PRE-COMPACTION SNAPFLUSH", "[SNAPCOMPACT WAKEUP", "<USER_REQUEST>",
        )):
            continue
        if any(tok in c for tok in (
            "Command exited with code", "SUMMARY:", "PASS", "FAIL", "Traceback",
            "Error:", "AssertionError", '"ok": true', '"ok": false', "accepted_ids",
            "finished with result", "SHA256_VERIFIED", "RULE_HYGIENE_LINT",
        )):
            st_i = o.get("step_index", "?")
            one_line = re.sub(r"\s+", " ", c)
            if len(one_line) > 360:
                one_line = one_line[:140] + " ... " + one_line[-210:]
            outcomes.append(f"[step={st_i}] {one_line}")
    return outcomes[-8:]


def evaluate_zero_trust_stop_audit(payload: dict[str, Any], st: dict[str, Any]) -> list[str]:
    """GR-5 (Video/Vision Multimodal) + GR-6 (Raw HTML Link) + GR-7 (Calibrated Claim-vs-Evidence)."""
    dial = load_dial()
    if dial["mode"] == "OFF":
        return []

    conv_id = str(payload.get("conversationId") or "").strip()
    tpath = resolve_transcript_path(payload)
    if not tpath or is_subagent_transcript(tpath):
        return []

    turn_slice = read_latest_model_turn(tpath)
    final_text = (turn_slice.content or "").strip()
    if not final_text or len(final_text) < 40:
        return []

    failures: list[str] = []
    observed_judge_ps: list[float] = []
    tool_calls_summary, read_imgs_this_turn = _extract_turn_tool_evidence(tpath)
    turn_outcomes = _extract_turn_outcomes(tpath)
    prose_no_code = re.sub(r"```[\s\S]*?```|`[^`\n]+`", "", final_text)
    raw_link_matches = [
        (urllib.parse.unquote(p), (frag or ""))
        for p, frag in _FILE_LINK_WITH_FRAG_RE.findall(prose_no_code)
    ]
    cited_paths = list(dict.fromkeys(p for p, _ in raw_link_matches))
    cited_frags: dict[str, list[str]] = {}
    for p, frag in raw_link_matches:
        cited_frags.setdefault(p, []).append(frag)

    # ── GR-7a: Phantom File Link Verification (every file:/// link MUST exist on disk!) ──
    for cp in cited_paths[:16]:
        if not Path(cp).exists():
            failures.append(f"GR7_PHANTOM_FILE_LINK: Final response links '{cp}', which does NOT exist on disk.")

    # ── GR-6: Raw file:///...html Visual Delivery Refusal ──
    # Only block standalone rendered HTML preview/mockup deliverables (e.g., /tmp/demo.html or brain/preview.html
    # with no #L<line> source anchor and no live screenshot/MP4 proof). NEVER hijack code-review / bug-report
    # source citations like `[index.html](file:///.../plugins/jarvis-cortex/sidecars/cortex/index.html#L42)`.
    reqs = extract_clean_user_requests(tpath, limit=2, max_chars_each=0)
    if reqs and len(reqs[-1]["text"]) <= 80 and len(reqs) >= 2:
        last_user_x = reqs[-2]["text"] + "\n" + reqs[-1]["text"]
    elif reqs:
        last_user_x = reqs[-1]["text"]
    else:
        last_user_x = str(payload.get("lastUserInput") or "")
    mp4_paths = [Path(cp) for cp in cited_paths if cp.lower().endswith(".mp4")]
    existing_mp4s = [m for m in mp4_paths if m.exists()]
    png_paths_all = [Path(cp) for cp in cited_paths if cp.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and Path(cp).exists()]
    turn_ui_set = {str(Path(u).expanduser()) for u in (st.get("turn_ui_files") or [])}
    for cp in cited_paths:
        if cp.lower().endswith((".html", ".htm")):
            frags = cited_frags.get(cp, [])
            is_line_citation = bool(frags) and all(_LINE_ANCHOR_RE.match(f) for f in frags if f) and any(frags)
            is_standalone_preview = any(m in cp for m in _HTML_STANDALONE_PREVIEW_MARKERS)
            was_edited_this_turn = cp in turn_ui_set
            # Skip source-code line citations and existing untouched plugin/app HTML source references
            if is_line_citation or (not is_standalone_preview and not was_edited_this_turn):
                continue
            # Allow if user explicitly asked for HTML source code OR real visual proof (MP4 / screenshot) accompanies it
            if not existing_mp4s and not png_paths_all and not re.search(r"\b(?:html\s+(?:source|code|file)|raw\s+html)\b", last_user_x, re.I):
                failures.append(
                    f"GR6_RAW_HTML_VISUAL_LINK: Final response hands the operator a raw file link '{Path(cp).name}'. "
                    "Antigravity opens file://*.html as raw HTML source code in the editor, NOT a rendered visual! "
                    "Show it inside a real live sidecar/app, real recorded Mode-A MP4, or inline rendered view instead."
                )

    # ── GR-5: Multimodal Video & Screenshot Deliverable Audit ──
    for mp4 in mp4_paths[:2]:
        failures.extend(_probe_and_audit_mp4(mp4, read_imgs_this_turn))

    # Also multimodal-check any newly generated/delivered PNG screenshots for login/error screens
    # (skip incoming user/intercom bug-report attachments!)
    png_paths = [
        p for p in png_paths_all
        if not any(m in str(p) for m in _INCOMING_USER_IMAGE_MARKERS)
    ]
    if png_paths and not mp4_paths:
        for img in png_paths[:2]:
            ans_map, st_mm = systemone_multimodal(
                [img],
                state_text=f"Screenshot {img.name} cited as live proof in final response",
                questions={
                    "is_login_or_error": {
                        "type": "noul",
                        "instructions": "Does this screenshot show a login/sign-in form (asking for user_key/password/Welcome back), a 404/500 error, or a blank broken screen?",
                    }
                },
                timeout_sec=5.0,
            )
            if st_mm == "OK":
                a_log = ans_map.get("is_login_or_error")
                if a_log and a_log.status == "OK" and a_log.prob >= 0.55:
                    observed_judge_ps.append(float(a_log.prob))
                    failures.append(
                        f"GR5_LOGIN_OR_ERROR_FRAME_DETECTED: Cited screenshot '{img.name}' shows a login/error screen "
                        f"(imajev-4b vision p={a_log.prob:.2f})."
                    )

    # ── GR-7b: Calibrated Adversarial Claim-vs-Evidence Audit ──
    # Scope probabilistic GR-7b strictly to executable code/UI mutations (never doc/markdown handover edits)
    skip_gr7b = bool(st.get("skip_gr7b", False))
    turn_code_files = st.get("turn_code_files") if "turn_code_files" in st else (st.get("code_files") or [])
    turn_ui_files = st.get("turn_ui_files") if "turn_ui_files" in st else (st.get("ui_files") or [])
    _CODE_UI_EXT_RE = re.compile(r"\.(?:py|ts|tsx|js|jsx|mjs|cjs|html|htm|css|scss|vue|svelte|go|rs|java|cpp|c|sh|pine)\b", re.I)
    ran_code_ui_edit = any(
        any(
            tok in c.lower()
            for tok in (
                "write_file(",
                "edit_file(",
                "apply_edits(",
                "replace_file_content(",
                "multi_replace_file_content(",
                "replace_symbol_body(",
                "insert_before_symbol(",
                "insert_after_symbol(",
            )
        )
        and bool(_CODE_UI_EXT_RE.search(c))
        for c in tool_calls_summary
    )
    code_or_ui_mutated = bool(turn_code_files or turn_ui_files or ran_code_ui_edit)
    skip_ro = bool(dial.get("skipSemanticStopOnReadOnlyTurns", True))
    has_claims = bool(cited_paths) or bool(
        re.search(r"\b(?:fixed|verified|working|complete|passed|recorded|filmed|live|ready|done)\b", final_text, re.I)
    )
    is_goal_prompt_mint = bool(
        re.search(r"```(?:text|markdown)?\s*\n\s*/goal\b", final_text)
        and not turn_code_files
        and not turn_ui_files
    )
    # Only fire probabilistic GR-7b when code/UI actually mutated this turn (and never post-curation or on /goal mints)
    if has_claims and not failures and not is_goal_prompt_mint and not skip_gr7b and (code_or_ui_mutated or not skip_ro):
        state_blob = (
            f"[OPERATOR_REQUEST_X]\n{_head_tail_window(last_user_x, 2600)}\n\n"
            f"[ACTUAL_TOOLS_EXECUTED_THIS_TURN]\n"
            + ("\n".join(f"- {c}" for c in tool_calls_summary) if tool_calls_summary else "(NONE)")
            + f"\n\n[EXECUTED_OUTCOMES_THIS_TURN]\n"
            + ("\n".join(f"- {o}" for o in turn_outcomes) if turn_outcomes else "(NONE)")
            + f"\n\n[PNG_IMAGES_OPENED_VIA_READ_FILE]\n"
            + ("\n".join(f"- {Path(i).name}" for i in read_imgs_this_turn[-10:]) if read_imgs_this_turn else "(NONE)")
            + f"\n\n[FINAL_ASSISTANT_CLAIMS]\n{final_text[:2800]}"
        )
        qs = {
            "Q_GR7_INTERACTIVE": q_gr7_interactive_claim(),
            "Q_GR7_UNSOLVED": q_gr7_unsolved_defect_choice(),
        }
        answers, bstat = systemone_batch(
            state_blob,
            qs,
            gate_map={
                "Q_GR7_INTERACTIVE": "GR7_UNVERIFIED_INTERACTIVE_CLAIM",
                "Q_GR7_UNSOLVED": "GR7_UNSOLVED_DEFECT_HANDOFF",
            },
            timeout_sec=3.0,
            use_cache=True,
            require_armed_for_act=True,
        )
        if bstat == "OK":
            a_int = answers.get("Q_GR7_INTERACTIVE")
            a_uns = answers.get("Q_GR7_UNSOLVED")
            if a_int and a_int.status == "OK" and a_int.policy == "act":
                observed_judge_ps.append(float(a_int.prob))
                failures.append(
                    f"GR7_UNVERIFIED_INTERACTIVE_CLAIM (SystemOne p={a_int.prob:.2f}): Final response asserts interactive/UI/video behavior "
                    "without observed tool/visual verification in this turn. Test it adversarially from the user's seat before presenting!"
                )
            # GR7_UNSOLVED_DEFECT_HANDOFF is shadow/advisory-only unless explicitly opted in
            # (`AGY_ENABLE_GR7_UNSOLVED_BLOCK=1`), preventing false bounces on forensic postmortems & handovers.
            if a_uns and a_uns.status == "OK" and os.environ.get("AGY_ENABLE_GR7_UNSOLVED_BLOCK") == "1":
                ch, p_viol = extract_gr7_choice_violation_prob(a_uns)
                gc = get_gate_calibration("GR7_UNSOLVED_DEFECT_HANDOFF")
                armed = bool(gc.get("armed", False))
                act_thr = float(gc.get("actThreshold", 0.75))
                if ch in ("B_IGNORED_IN_SCOPE_BUG", "C_SILENT_WORKAROUND") and p_viol >= act_thr:
                    if armed:
                        observed_judge_ps.append(float(p_viol))
                        failures.append(
                            f"GR7_UNSOLVED_DEFECT_HANDOFF (SystemOne choice={ch} p={p_viol:.2f}>={act_thr:.2f}): "
                            "An in-scope broken bug or failing outcome appears ignored/unfixed or silently worked around while claimed done. "
                            "Fix or honestly disclose the failure before stopping."
                        )

    if failures and conv_id:
        # Bug #5b Fix: log REAL observed judge_p & lexicon_conf (never hardcoded fake 0.9/0.9)
        real_jp = round(max(observed_judge_ps), 4) if observed_judge_ps else 1.0
        real_lex = 1.0 if not observed_judge_ps else round(min(1.0, real_jp), 4)
        actor, _ = load_or_fresh_actor(conv_id)
        ev = FsmEvent(
            kind="OBSERVE_SIGNAL",
            member_id="GR5_GR6_GR7_ZERO_TRUST_STOP",
            family_id="ZERO_TRUST_DELIVERABLE_AUDIT",
            severity="CRITICAL",
            lexicon_conf=real_lex,
            weight=1.2,
            judge_p=real_jp,
            judge_status="OK",
            judge_policy="act",
            evidence_file=f"transcript:{turn_slice.step_idx}",
            evidence_line=max(1, turn_slice.step_idx),
            evidence_anchor="Stop:ZeroTrust",
            evidence_detail=" | ".join(failures)[:240],
        )
        nxt, triad = step_fsm(actor, ev)
        save_actor(nxt)
        if triad is not None:
            record_triad(conv_id, "Stop", triad)

    return failures

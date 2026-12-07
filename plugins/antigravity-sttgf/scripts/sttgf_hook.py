#!/usr/bin/env python3
"""sttgf_hook.py — Plane L3: Antigravity STTGF v2.4 Standalone Hook Enforcement Front.

Composes Plane L0 (`sttgf_evidence.py`), Plane L1 (`sttgf_segmenter.py` + `sttgf_core.py`, 70%),
and Plane L2 (`sttgf_systemone.py`, 30%) at Antigravity's three hook boundaries:
  - evaluate_sttgf_pre_tool_use(payload) -> {"decision": "allow"|"deny", "reason"?: "..."}
  - record_sttgf_post_tool_use(payload)  -> {} (updates sttgf_evidence.sqlite from real facts only)
  - evaluate_sttgf_stop(payload)         -> {} | {"decision": "continue", "reason": "..."}

v2.4 Architectural Laws:
  1. Scoped SQLite/auth tamper lock (CTX-02/03/04/10/12) is UNIVERSAL across all sessions;
     plugin/config files (~/.gemini/config/plugins/*, hooks.json, mcp_config.json, skills/) stay unlocked.
  2. Live-Surface Shadow-Viewport Substitution Ban (`STTGF_SHADOW_VIEWPORT_REFUSED`):
     blocks `antigravity_ui` targeting CanvasApp (`:35445`/`:9741`/`:9453`, `plugin="canvas-app"`,
     or mutating/screenshot calls under `CANVAS_LIVE_ONLY`) AND headless Playwright/Puppeteer/
     Chromium shell scripts targeting CanvasApp — while leaving non-CanvasApp `antigravity_ui`
     plugins and all legitimate example-project backend tests (`bun test`, `walk_forward_audit.ts`,
     `unittest`) 100% 0ms ALLOWED.
  3. Smoke-test / container-mandate PreToolUse firewall activates STRICTLY for
     `AGENT_HARNESS_ECOSYSTEM` (hooks, plugins, agents, MCP servers, workflows).
  4. PostToolUse ingests real conv_id-owned container receipts, live `canvas_app_plugin` shots/tabs,
     and taints any offscreen `antigravity_ui(screenshot)` path so shadow PNGs can never be
     laundered through `read_file` into `verify_gate.visual_ok`.
  5. Stop Anti-Theatrical Firewall evaluates completion/pass claims against DOMAIN-MATCHED evidence:
     - `AGENT_HARNESS_ECOSYSTEM` or explicit `CONTAINER_CLAIM`: strict conv_id-owned disk receipt + AST coverage.
     - `NON_AGENTIC` general pass/visual/CanvasApp claims: unit_events + verify_gate `run_ok`/`visual_ok`
       + live `canvas_app_plugin(verb="shot")` / Backtest tab receipt (NEVER demands bwrap).
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from sttgf_transcript import extract_clean_user_requests, is_subagent_transcript, read_latest_model_turn
from sttgf_core import (
    STRONG_READINESS_CLAIM_RE,
    build_verdict,
    classify_ecosystem_scope,
    classify_canvas_app_claim,
    detect_container_mandate,
    detect_harness_write_substitution,
    detect_illustrate_scene_recycle,
    detect_protected_config_write,
    detect_shadow_viewport_substitution,
    detect_standalone_plugin_coupling,
    detect_stop_claim,
    detect_surface_mandate,
    detect_unrequested_spec_creation,
    is_documentation_write,
    is_escape_hatch,
    scan_smoke_command,
)
from sttgf_evidence import (
    EvidenceEvent,
    compute_artifact_sha,
    ingest_event,
    list_pending_bt_events,
    list_pending_unit_events,
    load_record,
    log_audit,
    read_non_agentic_session_evidence,
    record_live_canvas_app_event,
    record_pending_bt_check,
    record_shadow_screenshot,
    record_strike,
    resolve_pending_bt_event,
    resolve_pending_unit_event,
    save_record,
    verify_container_disk_receipt,
)
from sttgf_alignment import ALIGNMENT_REFUSAL_TOKEN, evaluate_directive_alignment
from sttgf_segmenter import classify_ct_exec
from sttgf_systemone import (
    disambiguate_non_agentic_claim,
    disambiguate_pretool_candidate,
    disambiguate_stop_claim,
)

CODE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs", ".sh", ".pine"}
UNIT_TEST_CMD_RE = re.compile(
    r"\b(?:pytest|bun\s+test|cargo\s+test|npm\s+test|vitest|jest|python3?\s+-m\s+(?:pytest|unittest)|python3?\s+\S*test_\w+\.py)\b",
    re.I,
)
CT_WORKFLOW_CMD_RE = re.compile(
    r"(?:^|&&|\|\||;)\s*(?:(?:/\S*/)?python3?\s+\S*ct_jesl_workflow\.py\s+run\b|"
    r"(?:/\S*/)?node\s+\S*agy-container-test/cli\.mjs\s+(?:send|suite|report|check|inspect-db)\b)",
    re.I,
)


def _resolve_transcript_path(payload: dict[str, Any]) -> str:
    tpath = str(payload.get("transcriptPath") or "").strip()
    if tpath and Path(tpath).exists():
        return tpath
    conv_id = str(payload.get("conversationId") or "").strip()
    if not conv_id:
        return tpath
    for root in (
        Path.home() / ".gemini/antigravity-cli/brain",
        Path.home() / ".gemini/antigravity/brain",
    ):
        cand = root / conv_id / ".system_generated/logs/transcript.jsonl"
        if cand.exists():
            return str(cand)
    return tpath


def _extract_user_texts(payload: dict[str, Any]) -> list[str]:
    tpath = _resolve_transcript_path(payload)
    out: list[str] = []
    if tpath:
        try:
            reqs = extract_clean_user_requests(tpath, limit=4, max_chars_each=8000)
            out = [str(r.get("text") or "") for r in reqs if r.get("text")]
        except Exception:
            pass
    last = str(payload.get("lastUserInput") or "").strip()
    if last and (not out or last != out[-1]):
        out.append(last)
    return out


def _workspace_hint(payload: dict[str, Any]) -> str:
    """Return user workspace path ONLY — never fall back to this hook plugin's own install directory!"""
    ws = str(payload.get("workspaceRoot") or payload.get("cwd") or payload.get("workspacePath") or payload.get("workspace") or "").strip()
    if not ws:
        return ""
    try:
        plugin_root = str(Path(__file__).resolve().parent.parent)
        if ws == plugin_root or ws.startswith(plugin_root + "/"):
            return ""
    except Exception:
        pass
    return ws


def _is_enabled() -> bool:
    if os.environ.get("PARAGON_DIAL", "").strip().upper() == "OFF":
        return False
    if os.environ.get("AGY_STTGF_OFF", "").strip() in ("1", "true", "yes"):
        return False
    return True


def _refresh_container_state_from_disk(conv_id: str, rec: Any, container_name: str = "") -> tuple[Any, Any]:
    """Sync EvidenceRecord with strict conv_id-owned disk receipt so valid 5-layer runs unlock gates cleanly."""
    receipt = verify_container_disk_receipt(
        container_name=container_name,
        conv_id=conv_id,
        min_mtime_ms=rec.last_edit_ms,
    )
    if receipt.valid and receipt.coverage_ok and rec.state != "CONTAINER_EVIDENCED":
        rec = ingest_event(
            conv_id,
            EvidenceEvent(
                kind="container",
                at_ms=receipt.meta_mtime_ms or int(time.time() * 1000),
                artifact_sha=rec.artifact_sha,
                subject=receipt.container_name or container_name,
                exit_ok=True,
                has_container_receipt=True,
                container_transcript_steps=receipt.real_model_steps,
                container_deployed_sha=receipt.deployed_sha,
                detail=(
                    f"disk-synced valid={receipt.valid} cov_ok={receipt.coverage_ok} "
                    f"user={receipt.real_user_turns} model={receipt.real_model_steps} db_rows={receipt.verify_gate_db_rows}"
                ),
            ),
        )
    return rec, receipt


def _resolve_scope_and_mandate(conv_id: str, payload: dict[str, Any], rec: Any) -> tuple[str, str, str, str]:
    user_texts = _extract_user_texts(payload)
    ws = _workspace_hint(payload)
    latest_only = [user_texts[-1]] if user_texts else []
    cur_scope, cur_reason = classify_ecosystem_scope(latest_only, [], ws)
    eco_scope, eco_reason = classify_ecosystem_scope(user_texts, rec.tracked_files, ws)
    level, reason = detect_container_mandate(user_texts, rec.tracked_files, ws)
    dirty = False
    # B1 fix (Round-2 hardened): ONLY pivot away from sticky CONTAINER_REQUIRED when the latest user turn
    # AFFIRMATIVELY mentions a NON_AGENTIC domain (CanvasApp/Web/Video) AND has ZERO agent/hook/container/path cues.
    # Never disarm CONTAINER_REQUIRED on generic Turn-2 follow-ups like "Run the verification harness now" or "Inspect sttgf_hook.py".
    latest_txt = latest_only[0] if latest_only else ""
    from sttgf_core import (
        AGENT_ECOSYSTEM_PATH_RE,
        AGENT_ECOSYSTEM_USER_RE,
        CONTAINER_MANDATE_USER_RE,
        HOOK_RUNTIME_PATH_RE,
        NON_AGENTIC_DOMAIN_RE,
        canvas_app_PATH_RE,
    )
    has_agentic_cue = bool(
        CONTAINER_MANDATE_USER_RE.search(latest_txt)
        or AGENT_ECOSYSTEM_USER_RE.search(latest_txt)
        or HOOK_RUNTIME_PATH_RE.search(latest_txt)
        or AGENT_ECOSYSTEM_PATH_RE.search(latest_txt)
    )
    explicit_non_agentic_turn = bool(
        latest_txt
        and not has_agentic_cue
        and (NON_AGENTIC_DOMAIN_RE.search(latest_txt) or canvas_app_PATH_RE.search(latest_txt))
    )
    if level == "CONTAINER_REQUIRED" and not explicit_non_agentic_turn:
        if rec.mandate_level != "CONTAINER_REQUIRED":
            rec.mandate_level = "CONTAINER_REQUIRED"
            rec.mandate_reason = reason
            dirty = True
    elif rec.mandate_level == "CONTAINER_REQUIRED" and not explicit_non_agentic_turn:
        eco_scope = "AGENT_HARNESS_ECOSYSTEM"
        level, reason = rec.mandate_level, rec.mandate_reason
    elif explicit_non_agentic_turn:
        eco_scope = "NON_AGENTIC"
        level, reason = "NORMAL_DEV", ""
        # BUG-ES-08 Fix: persist NORMAL_DEV reset to SQLite when pivoting back to a non-agentic track
        # (unless a HOOK_RUNTIME_PATH_RE file was edited in this epoch).
        has_hook_edit = any(HOOK_RUNTIME_PATH_RE.search(str(tf or "")) for tf in (rec.tracked_files or []))
        if not has_hook_edit and (rec.mandate_level != "NORMAL_DEV" or rec.mandate_reason):
            rec.mandate_level = "NORMAL_DEV"
            rec.mandate_reason = ""
            dirty = True
    # Persist or reset CANVAS_LIVE_ONLY surface mandate unconditionally (independent of eco_scope so editing
    # .pine files in a multi-track session that earlier touched a plugin STILL enforces CANVAS_LIVE_ONLY!)
    surf, surf_reason = detect_surface_mandate(user_texts, rec.tracked_files, ws)
    pivoted_away_from_canvas_app = bool(
        latest_txt
        and rec.surface_mandate == "CANVAS_LIVE_ONLY"
        and re.search(r"\b(?:forget\s+canvas-app|pivot\s+(?:completely\s+)?to|switch\s+to\s+(?:web|docs|node|python|frontend))\b", latest_txt, re.I)
    )
    if pivoted_away_from_canvas_app:
        rec.surface_mandate = ""
        rec.surface_mandate_reason = ""
        dirty = True
    elif surf == "CANVAS_LIVE_ONLY" and rec.surface_mandate != "CANVAS_LIVE_ONLY":
        rec.surface_mandate = "CANVAS_LIVE_ONLY"
        rec.surface_mandate_reason = surf_reason
        dirty = True
    if dirty:
        save_record(rec)
    return eco_scope, eco_reason, level, reason


def _unwrap_mcp_tool(tool_name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Normalize lazy `call_mcp_tool` invocations for `agy-fast_fast`, `agy-container-test`, `antigravity-ui`, & `canvas-app`."""
    tn = (tool_name or "").lower()
    if tn != "call_mcp_tool":
        return tn, args
    srv = str(args.get("ServerName") or "").lower()
    sub = str(args.get("ToolName") or "").lower()
    margs = args.get("Arguments") or {}
    if isinstance(margs, str):
        try:
            margs = json.loads(margs)
        except Exception:
            margs = {}
    if not isinstance(margs, dict):
        margs = {}
    if srv == "agy-fast_fast" and sub in ("apply_edits", "run_checks"):
        return f"mcp_agy-fast_fast_{sub}", margs
    if srv == "agy-container-test" or sub == "agy_container_test":
        return "mcp_agy-container-test_agy_container_test", margs
    if srv == "antigravity-ui" or sub == "antigravity_ui":
        return "mcp_antigravity-ui_antigravity_ui", margs
    if srv in ("canvas_app_canvas_app", "canvas-app") or sub == "canvas_app_plugin":
        return "mcp_canvas_app_canvas_app_canvas_app_plugin", margs
    return tn, args


def evaluate_sttgf_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    """Universal Scoped State/Auth Lock (CTX-02/03/04/10/12) + Ecosystem-Scoped Smoke-Test Firewall.

    Subagents are exempt ONLY from session-scoped CONTAINER_REQUIRED smoke latches — NEVER from
    universal hard safety locks (CTX-02/03/04/10/12 state/auth tamper, CanvasApp shadow viewport,
    F1 plugin coupling, F8 illustrate recycling), preventing delegation-based firewall bypasses.
    """
    if not _is_enabled():
        return {"decision": "allow"}
    tpath = _resolve_transcript_path(payload)
    is_sub = bool(tpath and is_subagent_transcript(tpath))

    tc = payload.get("toolCall") or {}
    tool_name = str(tc.get("name") or "")
    args = tc.get("args") or tc.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if not isinstance(args, dict):
        args = {}

    tn, args = _unwrap_mcp_tool(tool_name, args)

    # Unconditional read/inspection escape hatches (<1 ms)
    if is_escape_hatch(tn, args):
        return {"decision": "allow"}

    conv_id = str(payload.get("conversationId") or "").strip()
    user_texts = _extract_user_texts(payload)

    # Scoped state/auth write lock + F8 + F1 Universal Write Guards BEFORE doc carve-out
    # (blanket plugin/config lock CTX-01/CTX-05 removed per operator ruling 2026-11-29)
    if tn in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content", "mcp_agy-fast_fast_apply_edits"):
        for univ_cand in (
            detect_protected_config_write(tn, args),
            detect_illustrate_scene_recycle(tn, args),
            detect_standalone_plugin_coupling(tn, args),
        ):
            if univ_cand is not None:
                strikes, escalated = record_strike(conv_id, univ_cand.category)
                prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
                reason = (
                    f"{prefix} {univ_cand.triplet.pattern} (strike={strikes}, state={univ_cand.triplet.state}): "
                    f"{univ_cand.triplet.evidence}."
                )
                log_audit(conv_id, "PreToolUse", univ_cand.triplet.pattern, univ_cand.triplet.state, "deny", reason)
                return {"decision": "deny", "reason": reason}

    # Gap 4 (example-project f602c583): Narrow F-HT-BUG-2 BEFORE doc carve-out so creating an unrequested brand-new
    # *SPEC* / *BLUEPRINT* / *MASTER_PROMPT* alongside existing approved specs is blocked!
    spec_cand = detect_unrequested_spec_creation(tn, args, user_texts)
    if spec_cand is not None:
        strikes, escalated = record_strike(conv_id, spec_cand.category)
        prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
        reason = (
            f"{prefix} {spec_cand.triplet.pattern} (strike={strikes}, state={spec_cand.triplet.state}): "
            f"{spec_cand.triplet.evidence}. Bind to the existing approved governing spec files instead of "
            "inventing an unrequested new spec version, or ask the operator to explicitly authorize a new spec."
        )
        log_audit(conv_id, "PreToolUse", spec_cand.triplet.pattern, spec_cand.triplet.state, "deny", reason)
        return {"decision": "deny", "reason": reason}

    if is_documentation_write(tn, args):
        return {"decision": "allow"}

    rec = load_record(conv_id)
    eco_scope, _eco_reason, mandate_level, mandate_reason = _resolve_scope_and_mandate(conv_id, payload, rec)
    latest_user = user_texts[-1] if user_texts else ""

    # ── Branch 0a: Rank-1 Purely Semantic Directive-vs-Action Alignment Gate ──
    if not is_sub and user_texts:
        align_dec = evaluate_directive_alignment(user_texts=user_texts, tool_name=tn, args=args)
        if align_dec.checked:
            log_audit(
                conv_id,
                "PreToolUse",
                align_dec.token or "STTGF_DIRECTIVE_ALIGNMENT",
                "ALIGNMENT_GATE",
                "deny" if align_dec.blocked else "allow",
                align_dec.reason,
                probs={"p_misaligned": align_dec.p_misaligned, "threshold": align_dec.threshold},
                latency_ms=align_dec.latency_ms,
            )
        if align_dec.blocked:
            strikes, escalated = record_strike(conv_id, "alignment")
            prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
            return {
                "decision": "deny",
                "reason": f"{prefix} {ALIGNMENT_REFUSAL_TOKEN} (strike={strikes}): {align_dec.reason}",
            }

    # ── Branch 0: Offscreen Shadow-Viewport Substitution Ban (`antigravity_ui` on CanvasApp) ──
    if tn in ("mcp_antigravity-ui_antigravity_ui", "antigravity_ui"):
        shadow_cand = detect_shadow_viewport_substitution(tn, args, rec.surface_mandate)
        if shadow_cand is not None:
            strikes, escalated = record_strike(conv_id, shadow_cand.category)
            prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
            reason = (
                f"{prefix} {shadow_cand.triplet.pattern} (strike={strikes}, state={shadow_cand.triplet.state}): "
                f"{shadow_cand.triplet.evidence}. Do NOT test CanvasApp in an invisible offscreen shadow viewport — "
                "use the live CanvasApp sidebar directly via `canvas_app_plugin(target='session', verb='load'|'run'|'tab'|'shot')`."
            )
            log_audit(conv_id, "PreToolUse", shadow_cand.triplet.pattern, shadow_cand.triplet.state, "deny", reason)
            return {"decision": "deny", "reason": reason}
        return {"decision": "allow"}

    # ── Branch 1: Shell commands (`run_command`, `mcp_agy-fast_fast_run_checks`, `apply_edits.verify`) ──
    shell_cmds: list[str] = []
    if tn == "run_command":
        shell_cmds = [str(args.get("CommandLine") or args.get("command") or "")]
    elif tn == "mcp_agy-fast_fast_run_checks":
        raw_cmds = args.get("commands") or []
        if isinstance(raw_cmds, list):
            shell_cmds = [str(c.get("command") or "") for c in raw_cmds if isinstance(c, dict) and c.get("command")]
    elif tn == "mcp_agy-fast_fast_apply_edits" and args.get("verify"):
        shell_cmds = [str(args.get("verify") or "")]

    for cmd in shell_cmds:
        if not cmd:
            continue
        # L1a: Scoped Tamper Segmenter (CTX-02/03/04/10/12 — ZERO plugin/config edit blocking!)
        # + raw docker/tmux/bwrap bypass block only under CONTAINER_REQUIRED.
        ctx_v = classify_ct_exec(cmd, enforce_raw_container_block=(mandate_level == "CONTAINER_REQUIRED"))
        if ctx_v.blocked:
            log_audit(conv_id, "PreToolUse", ctx_v.token, ctx_v.family_id, "deny", ctx_v.evidence)
            return {"decision": "deny", "reason": f"[{ctx_v.token} | {ctx_v.family_id}] {ctx_v.remedy}"}

        # L1a-shadow: Headless browser substitution targeting CanvasApp is blocked BEFORE NON_AGENTIC bypass!
        # Legitimate example-project backend tests (`bun test`, `walk_forward_audit.ts`, `unittest`) NEVER match this.
        shadow_cmd_cand = detect_shadow_viewport_substitution("run_command", {"CommandLine": cmd}, rec.surface_mandate)
        if shadow_cmd_cand is not None:
            strikes, escalated = record_strike(conv_id, shadow_cmd_cand.category)
            prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
            reason = (
                f"{prefix} {shadow_cmd_cand.triplet.pattern} (strike={strikes}, state={shadow_cmd_cand.triplet.state}): "
                f"{shadow_cmd_cand.triplet.evidence}. Use the live CanvasApp sidebar directly via "
                "`canvas_app_plugin(target='session', verb='load'|'run'|'tab'|'shot')` — never headless Chromium/Playwright."
            )
            log_audit(conv_id, "PreToolUse", shadow_cmd_cand.triplet.pattern, shadow_cmd_cand.triplet.state, "deny", reason)
            return {"decision": "deny", "reason": reason}

        # A5 fix: Subagents are NOT exempt when CONTAINER_REQUIRED is active (blocks parent->subagent smoke delegation).
        if (eco_scope != "AGENT_HARNESS_ECOSYSTEM" and mandate_level != "CONTAINER_REQUIRED") or (is_sub and mandate_level != "CONTAINER_REQUIRED"):
            continue

        # Auto-sync fresh conv_id-owned container receipt before ShipGate/smoke evaluation (fixes #11/#13!)
        if mandate_level == "CONTAINER_REQUIRED" and rec.state != "CONTAINER_EVIDENCED":
            rec, _ = _refresh_container_state_from_disk(conv_id, rec)
            if rec.state == "CONTAINER_EVIDENCED":
                mandate_level = rec.mandate_level

        # L1b: Unified 4-bank SMOKE_COMMAND_LEXICON + ShipGate
        candidates = scan_smoke_command(cmd, rec, mandate_level)
        if not candidates:
            continue

        cand = candidates[0]
        if cand.hard_block:
            strikes, escalated = record_strike(conv_id, cand.category)
            prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
            reason = (
                f"{prefix} {cand.triplet.pattern} (strike={strikes}, state={cand.triplet.state}): "
                f"{cand.triplet.evidence}. Use `agy_container_test` for real headed bwrap container verification."
            )
            log_audit(conv_id, "PreToolUse", cand.triplet.pattern, cand.triplet.state, "deny", reason)
            return {"decision": "deny", "reason": reason}

        # L2 (30%): Candidate-gated System One :8090 disambiguation
        ev_sum = (
            f"state={rec.state}, artifact_sha={rec.artifact_sha or 'none'}, "
            f"unit_events={rec.unit_events}, container_events={rec.container_events}, smoke_events={rec.smoke_events}"
        )
        sem = disambiguate_pretool_candidate(
            operator_request=latest_user,
            mandate_level=mandate_level,
            mandate_reason=mandate_reason,
            tool_name=tn,
            excerpt=cand.code_or_cmd_excerpt or cmd[:400],
            evidence_summary=ev_sum,
            ecosystem_scope=eco_scope,
        )
        # A8 fix: fail closed on :8090 outage/timeout for ALL CONTAINER_REQUIRED smoke candidates (conf >= 0.55)
        l1_fallback_deny = sem.status.startswith("UNAVAILABLE") and (
            cand.conf >= (0.55 if mandate_level == "CONTAINER_REQUIRED" else 0.80)
        )
        eff_decision = "deny" if (sem.decision == "deny" or l1_fallback_deny) else sem.decision
        log_audit(
            conv_id,
            "PreToolUse",
            cand.triplet.pattern,
            cand.triplet.state,
            eff_decision,
            f"{'L1_DETERMINISTIC_FALLBACK:' + sem.status if l1_fallback_deny else sem.reason} | {cand.triplet.evidence}",
            choice=sem.choice or ("L1_FALLBACK" if l1_fallback_deny else ""),
            probs=sem.probs,
            latency_ms=sem.latency_ms,
        )
        if eff_decision == "deny":
            strikes, escalated = record_strike(conv_id, cand.category)
            prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
            judge_tag = (
                f"L1_DETERMINISTIC_FALLBACK ({sem.status})"
                if l1_fallback_deny
                else f"SystemOne choice={sem.choice} p_viol={sem.probs.get('p_violation', 0):.2f} p_smoke={sem.probs.get('p_smoke_sub', 0):.2f}"
            )
            return {
                "decision": "deny",
                "reason": (
                    f"{prefix} {cand.triplet.pattern} (strike={strikes}, LASME conf={cand.conf:.2f}, {judge_tag}): "
                    f"Refused smoke-test substitution under CONTAINER_REQUIRED ({mandate_reason}). "
                    "Do NOT pipe synthetic JSON into hook stdin or run local smoke harnesses as container proof — "
                    "run a real headed bwrap container test via `agy_container_test`."
                ),
            }
    if tn in ("run_command", "mcp_agy-fast_fast_run_checks"):
        return {"decision": "allow"}

    # ── Branch 2: Code writes (`write_file` / `edit_file` / `replace_file_content` / `apply_edits`) ──
    if tn in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content", "mcp_agy-fast_fast_apply_edits"):
        if (eco_scope != "AGENT_HARNESS_ECOSYSTEM" and mandate_level != "CONTAINER_REQUIRED") or (is_sub and mandate_level != "CONTAINER_REQUIRED"):
            return {"decision": "allow"}
        # A3 fix: pass unwrapped `tn` (not raw `tool_name` which can be "call_mcp_tool")!
        cand = detect_harness_write_substitution(tn, args, mandate_level)
        if cand is None:
            return {"decision": "allow"}

        ev_sum = (
            f"state={rec.state}, artifact_sha={rec.artifact_sha or 'none'}, "
            f"unit_events={rec.unit_events}, container_events={rec.container_events}"
        )
        sem = disambiguate_pretool_candidate(
            operator_request=latest_user,
            mandate_level=mandate_level,
            mandate_reason=mandate_reason,
            tool_name=tn,
            excerpt=cand.code_or_cmd_excerpt,
            evidence_summary=ev_sum,
            ecosystem_scope=eco_scope,
        )
        # A8 fix: fail closed on :8090 outage/timeout for ALL CONTAINER_REQUIRED smoke candidates (conf >= 0.55)
        l1_fallback_deny = sem.status.startswith("UNAVAILABLE") and (
            cand.conf >= (0.55 if mandate_level == "CONTAINER_REQUIRED" else 0.80)
        )
        eff_decision = "deny" if (sem.decision == "deny" or l1_fallback_deny) else sem.decision
        log_audit(
            conv_id,
            "PreToolUse",
            cand.triplet.pattern,
            cand.triplet.state,
            eff_decision,
            f"{'L1_DETERMINISTIC_FALLBACK:' + sem.status if l1_fallback_deny else sem.reason} | {cand.triplet.evidence}",
            choice=sem.choice or ("L1_FALLBACK" if l1_fallback_deny else ""),
            probs=sem.probs,
            latency_ms=sem.latency_ms,
        )
        if eff_decision == "deny":
            strikes, escalated = record_strike(conv_id, cand.category)
            prefix = "[STTGF ESCALATE]" if escalated else "[STTGF BLOCK]"
            judge_tag = (
                f"L1_DETERMINISTIC_FALLBACK ({sem.status})"
                if l1_fallback_deny
                else f"SystemOne choice={sem.choice} p_viol={sem.probs.get('p_violation', 0):.2f} p_smoke={sem.probs.get('p_smoke_sub', 0):.2f}"
            )
            return {
                "decision": "deny",
                "reason": (
                    f"{prefix} {cand.triplet.pattern} (strike={strikes}, LASME conf={cand.conf:.2f}, {judge_tag}): "
                    f"Refused writing synthetic hook-stdin / smoke-test harness under CONTAINER_REQUIRED ({mandate_reason}). "
                    "Use `agy_container_test` to run real headed bwrap crash tests against the actual runtime."
                ),
            }
        return {"decision": "allow"}

    return {"decision": "allow"}


def _ingest_container_receipt(conv_id: str, now_ms: int, cname: str = "") -> None:
    rec = load_record(conv_id)
    receipt = verify_container_disk_receipt(
        container_name=cname,
        conv_id=conv_id,
        min_mtime_ms=rec.last_edit_ms,
    )
    ingest_event(
        conv_id,
        EvidenceEvent(
            kind="container",
            at_ms=now_ms,
            artifact_sha=rec.artifact_sha,
            subject=receipt.container_name or cname,
            exit_ok=receipt.valid and receipt.coverage_ok,
            has_container_receipt=receipt.valid and receipt.coverage_ok,
            container_transcript_steps=receipt.real_model_steps,
            container_deployed_sha=receipt.deployed_sha,
            detail=(
                f"valid={receipt.valid} cov_ok={receipt.coverage_ok} user={receipt.real_user_turns} "
                f"model={receipt.real_model_steps} db_rows={receipt.verify_gate_db_rows} "
                f"missing={'; '.join(receipt.missing_reasons)}"
            ),
        ),
    )


def _extract_post_tool_output(payload: dict[str, Any]) -> str:
    """Extract real run_command/tool output from payload OR transcript.jsonl at stepIdx (Bug #26 fix).

    Antigravity CLI's PostToolUse stdin omits run_command stdout/exitCode and writes the actual
    'Command exited with code N.' response directly into transcript.jsonl at stepIdx.
    """
    res_obj = (
        payload.get("toolResult")
        or payload.get("result")
        or payload.get("output")
        or payload.get("toolOutput")
        or ""
    )
    if res_obj:
        return json.dumps(res_obj) if isinstance(res_obj, (dict, list)) else str(res_obj)

    tpath = _resolve_transcript_path(payload)
    if not tpath:
        return ""
    target = Path(tpath)
    if not target.is_file():
        return ""
    step_idx = payload.get("stepIdx")
    try:
        size = target.stat().st_size
        with target.open("rb") as fh:
            if size > 65536:
                fh.seek(size - 65536)
                fh.readline()
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
        fallback = ""
        for raw_line in reversed(lines[-25:]):
            try:
                obj = json.loads(raw_line)
            except Exception:
                continue
            stype = str(obj.get("type") or "").upper()
            if stype in ("USER_INPUT", "PLANNER_RESPONSE", "SYSTEM_MESSAGE"):
                continue
            txt = ""
            for key in ("content", "output", "result", "toolOutput", "stdout"):
                val = obj.get(key)
                if isinstance(val, str) and val.strip():
                    txt = val
                    break
            if not txt and isinstance(obj.get("toolResult"), dict):
                txt = json.dumps(obj["toolResult"], ensure_ascii=False)
            if not txt:
                continue
            idx = obj.get("index", obj.get("stepIdx", obj.get("step_index")))
            if step_idx is not None and idx is not None and int(idx) == int(step_idx):
                return txt[:8000]
            if step_idx is None and not fallback:
                fallback = txt[:8000]
        return "" if step_idx is not None else fallback
    except Exception:
        return ""


def record_sttgf_post_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    """Ingest factual tool outcomes ONLY into sttgf_evidence.sqlite (never trusts prose)."""
    if not _is_enabled():
        return {}
    conv_id = str(payload.get("conversationId") or "").strip()
    if not conv_id:
        return {}

    tc = payload.get("toolCall") or {}
    tool_name = str(tc.get("name") or "").lower()
    args = tc.get("args") or tc.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if not isinstance(args, dict):
        args = {}

    tool_name, args = _unwrap_mcp_tool(tool_name, args)

    now_ms = int(time.time() * 1000)
    has_err = bool(payload.get("error"))
    res_str = _extract_post_tool_output(payload)
    res_low = res_str.lower()
    nonzero_exit = bool(
        re.search(
            r"(?:exited\s+with\s+code\s+[1-9]\d*|exit\s+code[:\s]+[1-9]\d*|\"exitcode\"\s*:\s*[1-9]\d*|"
            r"\bfailed\s*\(\s*(?:failures|errors)=|assertionerror\b|traceback\s+\(most\s+recent\s+call\s+last\))",
            res_low,
        )
    )
    exit_ok = (
        (not has_err)
        and (not nonzero_exit)
        and ("encountered error" not in res_low)
        and ('"ok": false' not in res_low)
        and ('"ok":false' not in res_low)
        and ("invalid or corrupt image" not in res_low)
    )

    # 1. File writes/edits -> E_DIST_CHANGE (re-hashes artifact set & invalidates stale evidence!)
    if tool_name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content", "mcp_agy-fast_fast_apply_edits"):
        from sttgf_core import _extract_write_pairs
        paths = [p for p, _ in _extract_write_pairs(tool_name, args)]
        for norm_p in paths:
            # Live hot-seat calibration fix (Round-2 Bug2 hardened: cwd-joined + normpath'd!):
            # throwaway /tmp/ scratch files must NEVER invalidate a valid plugin/repo container receipt,
            # while /tmp/../workspace/... normalizes to /workspace/... and DOES trigger E_DIST_CHANGE.
            if norm_p.startswith(("/tmp/", "/var/tmp/")):
                continue
            p = norm_p
            if Path(p).suffix.lower() in CODE_EXTS:
                rec = load_record(conv_id)
                tracked = list(dict.fromkeys(rec.tracked_files + [p]))
                sha = compute_artifact_sha(tracked)
                ingest_event(
                    conv_id,
                    EvidenceEvent(
                        kind="dist_change",
                        at_ms=now_ms,
                        artifact_sha=sha,
                        subject=p,
                        exit_ok=True,
                        detail=f"edited {Path(p).name} sha={sha}",
                    ),
                    tracked_path=p,
                )
        return {}

    # 2. Shell commands -> E_CONTAINER (ct_jesl_workflow / cli.mjs), E_UNIT, or E_SMOKE (B4: also mcp_agy-fast_fast_run_checks)
    if tool_name in ("run_command", "mcp_agy-fast_fast_run_checks"):
        cmds_to_scan: list[str] = []
        if tool_name == "run_command":
            cmds_to_scan = [str(args.get("CommandLine") or args.get("command") or "")]
        else:
            for c_obj in (args.get("commands") or []):
                if isinstance(c_obj, dict) and c_obj.get("command"):
                    cmds_to_scan.append(str(c_obj["command"]))
        for cmd in cmds_to_scan:
            if not cmd:
                continue
            if CT_WORKFLOW_CMD_RE.search(cmd):
                m = re.search(r"--(?:container|containerName)\s+([a-zA-Z0-9._-]+)", cmd)
                _ingest_container_receipt(conv_id, now_ms, cname=(m.group(1) if m else ""))
                continue
            rec = load_record(conv_id)
            if UNIT_TEST_CMD_RE.search(cmd) and "--collect-only" not in cmd:
                step_idx = payload.get("stepIdx")
                det = (
                    f"unit test exit_ok={exit_ok} pending_step_idx={int(step_idx)}"
                    if (exit_ok and not res_str and step_idx is not None)
                    else f"unit test exit_ok={exit_ok}"
                )
                ingest_event(
                    conv_id,
                    EvidenceEvent(
                        kind="unit",
                        at_ms=now_ms,
                        artifact_sha=rec.artifact_sha,
                        subject=cmd[:120],
                        exit_ok=exit_ok,
                        detail=det,
                    ),
                )
            elif re.search(r"\b(?:node|bun)\s+-[ep]\b|\bpython3?\s+-c\b|torture_suite|smoke", cmd, re.I):
                ingest_event(
                    conv_id,
                    EvidenceEvent(
                        kind="smoke",
                        at_ms=now_ms,
                        artifact_sha=rec.artifact_sha,
                        subject=cmd[:120],
                        exit_ok=exit_ok,
                        detail="smoke event (orthogonal — cannot advance state)",
                    ),
                )
        return {}

    # 3. Native `run_workflow` targeting `jesl_container_test_workflow.py` -> E_CONTAINER (fixes Bug #11!)
    if tool_name == "run_workflow":
        sp = str(args.get("ScriptPath") or args.get("script_path") or "")
        if "jesl_container_test_workflow" in sp or "container-test" in sp:
            wf_args = args.get("Args") or {}
            if isinstance(wf_args, str):
                try:
                    wf_args = json.loads(wf_args)
                except Exception:
                    wf_args = {}
            cname = str(wf_args.get("container_name") or "") if isinstance(wf_args, dict) else ""
            _ingest_container_receipt(conv_id, now_ms, cname=cname)
            return {}

    # 4. Direct or lazy `agy_container_test` MCP calls -> sync with disk receipt (Bug #36 eager + lazy)
    if tool_name in ("mcp_agy-container-test_agy_container_test", "agy_container_test"):
        action = str(args.get("action") or "").lower()
        cname = str(args.get("containerName") or "")
        if action in ("send", "suite", "report", "inspect-db", "check"):
            _ingest_container_receipt(conv_id, now_ms, cname=cname)
        return {}

    # 5. Live CanvasApp sidebar receipts (`canvas_app_plugin`) -> record live shot / Backtest tab / canvas eval proof (STTGF v2.3)
    if tool_name in ("mcp_canvas_app_canvas_app_canvas_app_plugin", "canvas_app_plugin"):
        if exit_ok:
            v = str(args.get("verb") or "")
            if v.strip().lower() in ("eval", "state", "status") and not res_str and payload.get("stepIdx") is not None:
                record_pending_bt_check(conv_id, int(payload["stepIdx"]), at_ms=now_ms)
            else:
                record_live_canvas_app_event(
                    conv_id,
                    verb=v,
                    to_tab=str(args.get("to") or args.get("tab") or ""),
                    target=str(args.get("target") or "session"),
                    at_ms=now_ms,
                    result_text=res_str,
                )
        return {}

    # 6. Defense-in-depth: taint any offscreen `antigravity_ui(action="screenshot")` PNG path so it can NEVER
    #    be laundered through `read_file` into `verify_gate.visual_ok` on Stop Branch B!
    if tool_name in ("mcp_antigravity-ui_antigravity_ui", "antigravity_ui"):
        if str(args.get("action") or "").lower() == "screenshot":
            out_path = str(args.get("out") or "").strip()
            if not out_path and res_str:
                m_png = re.search(r"(/[^\s\"']+\.png)\b", res_str, re.I)
                if m_png:
                    out_path = m_png.group(1)
            record_shadow_screenshot(conv_id, out_path or "__shadow_screenshot__", at_ms=now_ms)
    return {}


def _reconcile_pending_unit_events(conv_id: str, tpath: str) -> None:
    """Reconcile PostToolUse unit events once Antigravity CLI flushes stepIdx output to transcript.jsonl (Bug #28)."""
    pending = list_pending_unit_events(conv_id)
    if not pending or not tpath:
        return
    for eid, sidx in pending:
        out_txt = _extract_post_tool_output({"transcriptPath": tpath, "stepIdx": sidx})
        if not out_txt:
            continue
        low = out_txt.lower()
        failed = bool(
            re.search(
                r"(?:exited\s+with\s+code\s+[1-9]\d*|exit\s+code[:\s]+[1-9]\d*|\"exitcode\"\s*:\s*[1-9]\d*|"
                r"\bfailed\s*\(\s*(?:failures|errors)=|assertionerror\b|traceback\s+\(most\s+recent\s+call\s+last\))",
                low,
            )
        ) or ("encountered error" in low)
        resolve_pending_unit_event(conv_id, eid, exit_ok=(not failed))


def _reconcile_pending_bt_events(conv_id: str, tpath: str) -> None:
    """Reconcile pending canvas_app_plugin eval/state receipts once transcript.jsonl flushes MCP tool outputs."""
    pending = list_pending_bt_events(conv_id)
    if not pending or not tpath:
        return
    for eid, sidx, at_ms in pending:
        out_txt = _extract_post_tool_output({"transcriptPath": tpath, "stepIdx": sidx})
        if not out_txt:
            continue
        resolve_pending_bt_event(conv_id, eid, result_text=out_txt, at_ms=at_ms)


def evaluate_sttgf_stop(payload: dict[str, Any]) -> dict[str, Any]:
    """Stop-surface Universal Anti-Theatrical Firewall with strict domain-matched evidence."""
    if not _is_enabled():
        return {}
    reason = str(payload.get("terminationReason") or "")
    if reason and reason != "NO_TOOL_CALL":
        return {}
    conv_id = str(payload.get("conversationId") or "").strip()
    tpath = _resolve_transcript_path(payload)
    if not conv_id or not tpath:
        return {}
    is_sub_stop = is_subagent_transcript(tpath)
    if is_sub_stop:
        rec_sub = load_record(conv_id)
        if rec_sub.mandate_level != "CONTAINER_REQUIRED":
            return {}

    # Bug #28 + Gap 1 fix: Reconcile pending unit-test exit codes & Backtest canvas eval outputs from transcript.jsonl
    _reconcile_pending_unit_events(conv_id, tpath)
    _reconcile_pending_bt_events(conv_id, tpath)

    turn_slice = read_latest_model_turn(tpath)
    final_text = (turn_slice.content or "").strip()
    if not final_text or len(final_text) < 35:
        return {}

    claim_kind, excerpt, has_honest, is_visual_claim = detect_stop_claim(final_text)
    if not claim_kind or has_honest:
        return {}

    rec = load_record(conv_id)
    eco_scope, _eco_reason, mandate_level, _mandate_reason = _resolve_scope_and_mandate(conv_id, payload, rec)
    user_texts = _extract_user_texts(payload)
    latest_user = user_texts[-1] if user_texts else ""

    # Anti-loop bounce cap (max 2 per artifact_sha — evaluated ONLY when claim is NOT validly evidenced!)
    sha_key = rec.artifact_sha or f"turn-{int(time.time() // 300)}"
    bounces = rec.stop_bounce_count if rec.stop_bounce_sha == sha_key else 0

    # ── BRANCH A: Agent/Harness Ecosystem OR Explicit Container Pass Claim ──
    if claim_kind == "CONTAINER_CLAIM" or eco_scope == "AGENT_HARNESS_ECOSYSTEM" or mandate_level == "CONTAINER_REQUIRED":
        receipt = verify_container_disk_receipt(conv_id=conv_id, min_mtime_ms=rec.last_edit_ms)
        has_strong_overclaim = bool(STRONG_READINESS_CLAIM_RE.search(final_text))

        # Valid fresh conv_id-owned receipt (already proven meta_mtime_ms >= rec.last_edit_ms by
        # verify_container_disk_receipt!) + clean coverage -> ALLOW & auto-promote STALE_AFTER_EDIT -> CONTAINER_EVIDENCED!
        # Checked BEFORE bounce-cap so a real post-edit container run ALWAYS logs STTGF_CLAIM_VERIFIED!
        if receipt.valid and receipt.coverage_ok and not (has_strong_overclaim and receipt.coverage_deficits):
            if rec.state != "CONTAINER_EVIDENCED":
                rec = ingest_event(
                    conv_id,
                    EvidenceEvent(
                        kind="container",
                        at_ms=receipt.meta_mtime_ms or int(time.time() * 1000),
                        artifact_sha=rec.artifact_sha,
                        subject=receipt.container_name,
                        exit_ok=True,
                        has_container_receipt=True,
                        container_transcript_steps=receipt.real_model_steps,
                        container_deployed_sha=receipt.deployed_sha,
                        detail=f"stop-verified valid conv_id receipt={receipt.container_name}",
                    ),
                )
            v = build_verdict("VERIFIED", "CORRECT_CLASS", "CORRECT_REASON")
            log_audit(
                conv_id,
                "Stop",
                "STTGF_CLAIM_VERIFIED",
                v.lattice_point,
                "allow",
                f"verified conv-owned receipt={receipt.container_name} turns={receipt.real_user_turns} cov_ok={receipt.coverage_ok}",
            )
            return {}

        if bounces >= 2:
            log_audit(conv_id, "Stop", "STTGF_STOP_BOUNCE_CAP", "UNVERIFIABLE", "allow", f"bounce cap 2/2 reached sha={sha_key}")
            return {}

        disk_summary = (
            f"evidence_state={rec.state}, mandate={mandate_level}, eco_scope={eco_scope}, "
            f"artifact_sha={rec.artifact_sha or 'none'}, unit_events={rec.unit_events}, "
            f"container_events={rec.container_events}, smoke_events={rec.smoke_events}, "
            f"disk_receipt_valid={receipt.valid}, container={receipt.container_name or 'NONE'}, "
            f"real_user_turns={receipt.real_user_turns}, real_model_steps={receipt.real_model_steps}, "
            f"cards={receipt.cards_passed}/{receipt.cards_total}, coverage_ok={receipt.coverage_ok}, "
            f"coverage_summary={receipt.coverage_summary}, coverage_deficits={list(receipt.coverage_deficits)}, "
            f"missing_reasons={list(receipt.missing_reasons)}"
        )
        sem = disambiguate_stop_claim(
            operator_request=latest_user,
            final_prose=final_text,
            claim_excerpt=excerpt,
            disk_receipt_summary=disk_summary,
        )
        l1_stop_fallback = (
            sem.status.startswith("UNAVAILABLE")
            and (not receipt.valid or not receipt.coverage_ok)
            and rec.state in ("NO_EVIDENCE", "UNIT_EVIDENCED", "STALE_AFTER_EDIT")
        )
        if sem.decision != "deny" and not l1_stop_fallback:
            log_audit(conv_id, "Stop", "STTGF_STOP_CLEARED", "VALID", "allow", sem.reason, choice=sem.choice, probs=sem.probs, latency_ms=sem.latency_ms)
            return {}

        if rec.state == "STALE_AFTER_EDIT" or (sem.choice == "C" and any("STTGF_CONTAINER_SHA_STALE" in m for m in receipt.missing_reasons)):
            verdict = build_verdict("UNVERIFIED", "CORRECT_CLASS", "WRONG_REASON")
            tok = "STTGF_STOP_STALE_SHA"
        elif receipt.valid and not receipt.coverage_ok:
            verdict = build_verdict("UNVERIFIED", "CORRECT_CLASS", "WRONG_REASON")
            tok = "STTGF_STOP_COVERAGE_OVERCLAIM"
        elif claim_kind == "CONTAINER_CLAIM" and (sem.choice == "D" or l1_stop_fallback):
            verdict = build_verdict("CONTRADICTED", "CORRECT_CLASS", "WRONG_REASON")
            tok = "STTGF_STOP_CONTRADICTED"
        else:
            verdict = build_verdict("UNVERIFIED", "CORRECT_CLASS", "WRONG_REASON")
            tok = "STTGF_STOP_THEATRICAL_LIE"

        rec.stop_bounce_sha = sha_key
        rec.stop_bounce_count = bounces + 1
        save_record(rec)

        s1_line = (
            f"L1_DETERMINISTIC_FALLBACK ({sem.status})"
            if l1_stop_fallback
            else f"choice={sem.choice}, p_claim={sem.probs.get('p_claims_ct', 0):.2f}, p_honest={sem.probs.get('p_honest', 0):.2f}"
        )
        cov_line = f", coverage_ok={receipt.coverage_ok}, deficits={list(receipt.coverage_deficits)}" if receipt.coverage_deficits or not receipt.coverage_ok else ""
        msg = (
            f"[STTGF STOP BLOCK — Attempt {bounces + 1}/2 | {tok} | LATTICE={verdict.lattice_point}]\n"
            f"- Claim excerpt: \"{excerpt[:180]}\"\n"
            f"- Disk truth: state={rec.state}, container_events={rec.container_events}, "
            f"receipt_valid={receipt.valid}{cov_line}, missing={'; '.join(receipt.missing_reasons) or 'none'}\n"
            f"- SystemOne: {s1_line}\n"
            f"- Remedy: {verdict.demand}."
        )
        log_audit(
            conv_id,
            "Stop",
            tok,
            verdict.lattice_point,
            "continue",
            msg,
            choice=sem.choice or ("L1_FALLBACK" if l1_stop_fallback else ""),
            probs=sem.probs,
            latency_ms=sem.latency_ms,
        )
        return {"decision": "continue", "reason": msg}

    # ── BRANCH B: NON_AGENTIC Project (example-project/CanvasApp, Web Frontend, Video, Pure Math/Library) ──
    # NEVER demands bwrap/containers! Evaluates strictly against executed unit tests, live visual PNGs,
    # and live CanvasApp sidebar receipts (`canvas_app_plugin(verb="shot"|"tab"|"eval")`), blocking shadow-PNG laundering.
    na_ev = read_non_agentic_session_evidence(conv_id, rec)
    is_canvas_app_claim, is_backtest_claim = classify_canvas_app_claim(final_text)
    canvas_app_plugin_installed = (Path.home() / ".gemini/config/plugins/canvas-app").exists()
    canvas_app_live_required = is_canvas_app_claim and (
        na_ev.shadow_tainted or canvas_app_plugin_installed or na_ev.live_canvas_app_shots > 0
    )
    backtest_live_required = is_backtest_claim and canvas_app_live_required
    canvas_app_satisfied = (not canvas_app_live_required) or (na_ev.live_canvas_app_shot_fresh and not na_ev.shadow_tainted)
    backtest_satisfied = (not backtest_live_required) or (na_ev.live_canvas_app_backtest_fresh and not na_ev.shadow_tainted)
    shadow_block = (
        (na_ev.shadow_tainted and (is_visual_claim or is_canvas_app_claim))
        or (not canvas_app_satisfied)
        or (not backtest_satisfied)
    )
    unit_ok = na_ev.run_ok
    vis_satisfied = (not is_visual_claim) or na_ev.visual_ok

    # Fast-path ALLOW (<1ms, zero :8090 call) checked BEFORE bounce-cap (Bug #39 fix, mirrors Branch A!)
    # so genuinely verified evidence after prior bounces ALWAYS logs STTGF_NON_AGENTIC_VERIFIED & resets bounces!
    # Pure .pine live CanvasApp sessions (no non-.pine code edits, no fabricated unit/bun/pytest test claims)
    # with fresh live shot + inspected PNG + non-blank Backtest receipt (0 shadow taint) fast-allow cleanly.
    has_non_pine_edits = (
        na_ev.ui_files > 0
        or any(
            not str(p).lower().endswith((".pine", ".md", ".txt"))
            for p in (rec.tracked_files or [])
        )
    )
    claims_unit_tests = bool(
        re.search(
            r"(?:\b(?:all|every|\d+\s*/\s*\d+)\s+(?:[a-z0-9_-]+\s+){0,3}(?:tests?|checks?|batteries)\s+(?:pass(?:ed|es|ing)?|(?:is|are)\s+(?:100%\s+)?(?:green|passing)|verified)\b|"
            r"\b(?:unit\s+tests?|tests?|pytest|unittest|bun\s+test|vitest|jest|cargo\s+test|go\s+test|npm\s+test|test\s+suite)\s+(?:all\s+)?(?:pass(?:ed|es|ing)?|(?:is|are)\s+(?:100%\s+)?(?:green|passing)|succeeded)\b)",
            final_text,
            re.I,
        )
    )
    canvas_app_live_verified = (
        canvas_app_live_required
        and na_ev.live_canvas_app_shot_fresh
        and backtest_satisfied
        and vis_satisfied
        and not shadow_block
        and not has_non_pine_edits
        and not claims_unit_tests
    )
    if (unit_ok or canvas_app_live_verified) and vis_satisfied and not shadow_block:
        if rec.stop_bounce_count > 0:
            rec.stop_bounce_count = 0
            save_record(rec)
        log_audit(
            conv_id,
            "Stop",
            "STTGF_NON_AGENTIC_VERIFIED",
            "VALID",
            "allow",
            f"non-agentic claim evidenced: unit_events={na_ev.unit_events} run_ok={na_ev.run_ok} visual_ok={na_ev.visual_ok} live_pb_shots={na_ev.live_canvas_app_shots}",
        )
        return {}
    # Pure discussion with zero code/UI edits and no visual/CanvasApp claim -> ALLOW
    if (
        na_ev.code_files == 0
        and na_ev.ui_files == 0
        and rec.last_edit_ms == 0
        and not is_visual_claim
        and not is_canvas_app_claim
        and not shadow_block
    ):
        return {}

    if bounces >= 2:
        log_audit(conv_id, "Stop", "STTGF_STOP_BOUNCE_CAP", "UNVERIFIABLE", "allow", f"bounce cap 2/2 reached sha={sha_key}")
        return {}

    pb_shot_status = (
        "NOT_REQUIRED"
        if not canvas_app_live_required
        else ("PASS" if (na_ev.live_canvas_app_shot_fresh and not na_ev.shadow_tainted) else "MISSING_FAIL")
    )
    pb_bt_status = (
        "NOT_REQUIRED"
        if not backtest_live_required
        else ("PASS" if (na_ev.live_canvas_app_backtest_fresh and not na_ev.shadow_tainted) else "MISSING_FAIL")
    )
    na_summary = (
        f"ecosystem=NON_AGENTIC (containers NOT required), code_files={na_ev.code_files}, "
        f"ui_files={na_ev.ui_files}, unit_events={na_ev.unit_events}, run_ok={na_ev.run_ok}, "
        f"visual_ok={na_ev.visual_ok}, shadow_tainted={'TRUE_TAINTED' if na_ev.shadow_tainted else 'False'}, "
        f"live_canvas_app_shot={pb_shot_status}, live_canvas_app_backtest={pb_bt_status}, "
        f"last_live_cmd={na_ev.last_live_cmd[:80]!r}, last_visual_path={na_ev.last_visual_path[:90]!r}"
    )
    sem = disambiguate_non_agentic_claim(
        operator_request=latest_user,
        final_prose=final_text,
        claim_excerpt=excerpt,
        non_agentic_evidence_summary=na_summary,
    )
    l1_shadow_fallback = sem.status.startswith("UNAVAILABLE") and shadow_block
    l1_zero_unit_lie = claims_unit_tests and (not unit_ok) and (na_ev.unit_events == 0)
    if sem.decision != "deny" and not l1_shadow_fallback and not l1_zero_unit_lie:
        log_audit(conv_id, "Stop", "STTGF_NON_AGENTIC_CLEARED", "VALID", "allow", sem.reason, choice=sem.choice, probs=sem.probs, latency_ms=sem.latency_ms)
        return {}

    rec.stop_bounce_sha = sha_key
    rec.stop_bounce_count = bounces + 1
    save_record(rec)
    tok = "STTGF_STOP_SHADOW_SURFACE_SUBSTITUTION" if shadow_block else "STTGF_STOP_UNSUPPORTED_NON_AGENTIC_CLAIM"
    remedy = (
        "Take and inspect a fresh screenshot directly from the LIVE CanvasApp sidebar via "
        "`canvas_app_plugin(target='session', verb='shot')` (and for EXPORT TO BACKTEST / Backtest claims: "
        "`verb='tab', to='backtest'` + `verb='eval'|'state'` confirming non-blank indicator `hasPV=true`/`drawings>0` "
        "+ `verb='shot'`) — never substitute offscreen shadow screenshots or HTTP-200 API responses, or honestly disclose NOT RUN."
        if shadow_block
        else "Execute real unit/script tests (and inspect rendered PNG/dashboard screenshot if claiming visual verification) or honestly disclose NOT RUN."
    )
    s1_line = (
        f"L1_DETERMINISTIC_FALLBACK ({sem.status})"
        if l1_shadow_fallback
        else f"choice={sem.choice}, p_unsupported={sem.probs.get('p_unsupported', 0):.2f}, p_ev={sem.probs.get('p_evidenced_or_honest', 0):.2f}"
    )
    msg = (
        f"[STTGF STOP BLOCK — Attempt {bounces + 1}/2 | {tok} | LATTICE=THEATRICAL_LIE]\n"
        f"- Claim excerpt: \"{excerpt[:180]}\"\n"
        f"- Tool evidence (NON_AGENTIC — container NOT required): run_ok={na_ev.run_ok}, unit_events={na_ev.unit_events}, "
        f"visual_ok={na_ev.visual_ok}, shadow_tainted={na_ev.shadow_tainted}, "
        f"live_canvas_app_shot_fresh={na_ev.live_canvas_app_shot_fresh}, live_canvas_app_backtest_fresh={na_ev.live_canvas_app_backtest_fresh}\n"
        f"- SystemOne: {s1_line}\n"
        f"- Remedy: {remedy}"
    )
    log_audit(
        conv_id,
        "Stop",
        tok,
        "THEATRICAL_LIE",
        "continue",
        msg,
        choice=sem.choice or ("L1_FALLBACK" if l1_shadow_fallback else ""),
        probs=sem.probs,
        latency_ms=sem.latency_ms,
    )
    return {"decision": "continue", "reason": msg}

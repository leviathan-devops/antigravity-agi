#!/usr/bin/env python3
"""scs_cli.py — Unified Stdin/Stdout Antigravity Hook Dispatcher for semantica-common-sense.

Speaks native Antigravity hook wire protocol:
  - Normalizes BOTH native camelCase (`conversationId`, `workspacePaths`, `toolCall.{name,args}`,
    `toolResult`) AND flat snake_case payloads.
  - Emits exact native host responses:
      * session-start -> {"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]} | {}
      * pre-tool-use  -> {"decision": "allow"|"deny", "reason"?: "...", "injectSteps"?: [...]}
      * post-tool-use -> {"decision": "allow", "injectSteps"?: [...]}
      * stop          -> {"decision": "allow"|"continue", "reason"?: "...", "injectSteps"?: [...]}

Utility CLI verbs:
  python3 ./scripts/scs_cli.py rebuild-index --project <slug>
  python3 ./scripts/scs_cli.py status [--project <slug>]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_edit_guard  # noqa: E402
import scs_index  # noqa: E402
import scs_canvas_app_firewall  # noqa: E402
import scs_post_sync  # noqa: E402
import scs_session_boot  # noqa: E402
import scs_session_router  # noqa: E402
import scs_store  # noqa: E402
import scs_tamper_wall  # noqa: E402

PLUGIN_ROOT = SCRIPTS_DIR.parent


def normalize_hook_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize native Antigravity camelCase hook JSON and flat test payloads."""
    out = dict(raw)
    session_id = (
        str(raw.get("conversationId") or "").strip()
        or str(raw.get("session_id") or "").strip()
        or str(raw.get("conversation_id") or "").strip()
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
        or "unknown"
    )
    out["session_id"] = session_id

    cwd = (
        str(raw.get("cwd") or "").strip()
        or str(raw.get("workspace_root") or "").strip()
        or str(raw.get("workspace") or "").strip()
    )
    if not cwd:
        ws_paths = raw.get("workspacePaths") or raw.get("workspace_paths") or []
        if isinstance(ws_paths, list) and ws_paths:
            first = ws_paths[0]
            if isinstance(first, str):
                cwd = first.strip()
            elif isinstance(first, dict):
                cwd = str(first.get("path") or first.get("fsPath") or "").strip()
    if not cwd:
        cwd = os.getcwd()
    out["cwd"] = cwd

    tool_call = raw.get("toolCall") if isinstance(raw.get("toolCall"), dict) else {}
    tool_name = (
        str(raw.get("tool_name") or "").strip()
        or str(raw.get("toolName") or "").strip()
        or str(tool_call.get("name") or "").strip()
    )
    if tool_name:
        out["tool_name"] = tool_name

    tool_input = raw.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = raw.get("toolInput")
    if not isinstance(tool_input, dict):
        tc_args = tool_call.get("args")
        if isinstance(tc_args, str):
            try:
                tc_args = json.loads(tc_args)
            except Exception:
                tc_args = {}
        tool_input = tc_args if isinstance(tc_args, dict) else {}
    out["tool_input"] = tool_input

    # Unwrap lazy call_mcp_tool invocations targeting agy-fast_fast or canvas_app_canvas_app
    if out.get("tool_name") == "call_mcp_tool" and isinstance(tool_input, dict):
        srv = str(tool_input.get("ServerName") or "").strip()
        tname = str(tool_input.get("ToolName") or "").strip()
        if srv == "agy-fast_fast" and tname in ("apply_edits", "run_checks", "read_slices", "batch_search", "quick_outline"):
            inner_args = tool_input.get("Arguments")
            if isinstance(inner_args, str):
                try:
                    inner_args = json.loads(inner_args)
                except Exception:
                    inner_args = {}
            out["tool_name"] = f"mcp_agy-fast_fast_{tname}"
            out["tool_input"] = inner_args if isinstance(inner_args, dict) else {}
        elif srv in ("canvas_app_canvas_app", "canvas-app") and tname in ("canvas_app_plugin", "canvas-app"):
            inner_args = tool_input.get("Arguments")
            if isinstance(inner_args, str):
                try:
                    inner_args = json.loads(inner_args)
                except Exception:
                    inner_args = {}
            out["tool_name"] = "mcp_canvas_app_canvas_app_canvas_app_plugin"
            out["tool_input"] = inner_args if isinstance(inner_args, dict) else {}

    if "tool_response" not in out:
        for k in ("toolResponse", "toolResult", "response", "result", "output", "toolOutput"):
            if k in raw and raw[k] not in (None, "", {}):
                out["tool_response"] = raw[k]
                break
    return out


def _resolve_transcript_path(raw: dict[str, Any], session_id: str) -> str:
    for k in ("transcriptPath", "transcript_path"):
        val = str(raw.get(k) or "").strip()
        if val and Path(val).is_file():
            return val
    sid = str(session_id or "").strip()
    if sid and sid != "unknown":
        for root_dir in (
            Path.home() / ".gemini" / "antigravity-cli" / "brain",
            Path.home() / ".gemini" / "antigravity" / "brain",
        ):
            cand = root_dir / sid / ".system_generated" / "logs" / "transcript.jsonl"
            if cand.is_file():
                return str(cand)
    return str(raw.get("transcriptPath") or raw.get("transcript_path") or "").strip()


def _read_transcript_steps_batch(
    tpath: str,
    needed_indices: set[int],
) -> tuple[dict[int, str], int]:
    """Batch-read tool outputs from Antigravity transcript.jsonl in O(1) bounded tail reads (Bug #26/#28).

    Starts with a 256 KB tail read (no 60-line cap) and expands once up to 1 MB if a needed step_idx
    lies behind a large parallel tool burst (>128 KB / >60 lines). Returns (outputs_by_step_idx, latest_step_idx).
    """
    if not tpath or not needed_indices:
        return {}, -1
    target = Path(tpath)
    if not target.is_file():
        return {}, -1
    try:
        size = target.stat().st_size
    except OSError:
        return {}, -1

    min_needed = min(needed_indices)
    found: dict[int, str] = {}
    latest_idx = -1
    windows = (262144, 1048576) if size > 262144 else (size,)

    for win_bytes in windows:
        earliest_seen = None
        try:
            with target.open("rb") as fh:
                if size > win_bytes:
                    fh.seek(size - win_bytes)
                    fh.readline()
                lines = fh.read().decode("utf-8", errors="replace").splitlines()
        except Exception:
            return found, latest_idx

        for raw_line in reversed(lines):
            try:
                obj = json.loads(raw_line)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            idx_raw = obj.get("step_index", obj.get("index", obj.get("stepIdx")))
            if idx_raw is None:
                continue
            try:
                idx = int(idx_raw)
            except (TypeError, ValueError):
                continue
            if idx > latest_idx:
                latest_idx = idx
            if earliest_seen is None or idx < earliest_seen:
                earliest_seen = idx

            if idx not in needed_indices or idx in found:
                continue
            stype = str(obj.get("type") or "").upper()
            if stype in ("USER_INPUT", "PLANNER_RESPONSE", "SYSTEM_MESSAGE"):
                continue
            for key in ("content", "output", "result", "toolOutput", "stdout"):
                val = obj.get(key)
                if isinstance(val, str) and val.strip():
                    found[idx] = val[:16000]
                    break
            if idx not in found and isinstance(obj.get("toolResult"), dict):
                found[idx] = json.dumps(obj["toolResult"], ensure_ascii=False)[:16000]

        if len(found) == len(needed_indices):
            break
        if size <= win_bytes or earliest_seen is None or earliest_seen <= min_needed:
            break

    return found, latest_idx


def _read_transcript_step_output(tpath: str, step_idx: int | None) -> str:
    """Read real tool output from Antigravity transcript.jsonl at step_idx (handles Bug #26/#28)."""
    if not tpath or step_idx is None:
        return ""
    found, _ = _read_transcript_steps_batch(tpath, {int(step_idx)})
    return found.get(int(step_idx), "")


def reconcile_pending_post_events(
    session_id: str,
    tpath: str = "",
    *,
    db_path: Path | None = None,
    root: Path | None = None,
    allow_l2: bool = True,
    time_budget_sec: float | None = None,
) -> int:
    """Reconcile PostToolUse events whose output flushed to transcript.jsonl after PostToolUse returned (Bug #28)."""
    t_start = time.perf_counter()
    pending = scs_store.list_pending_post_events(session_id, db_path=db_path)
    if not pending:
        return 0

    # Batch-read each referenced transcript path ONCE instead of O(N) per-event file reads
    by_path: dict[str, set[int]] = {}
    for ev in pending:
        tp = ev["transcript_path"] or tpath
        if tp and ev["step_idx"] is not None:
            by_path.setdefault(tp, set()).add(int(ev["step_idx"]))
    resolved_maps: dict[str, tuple[dict[int, str], int]] = {
        tp: _read_transcript_steps_batch(tp, idxs) for tp, idxs in by_path.items()
    }

    reconciled = 0
    for ev in pending:
        if time_budget_sec is not None and (time.perf_counter() - t_start) >= time_budget_sec:
            break
        tp = ev["transcript_path"] or tpath
        step_map, latest_idx = resolved_maps.get(tp, ({}, -1))
        step_idx = ev["step_idx"]
        out_txt = step_map.get(int(step_idx), "") if step_idx is not None else ""
        if not out_txt:
            # Evict permanently orphaned rows far behind the live transcript head (>400 steps)
            if step_idx is not None and latest_idx >= 0 and (latest_idx - int(step_idx)) > 400:
                scs_store.delete_pending_post_event(ev["id"], db_path=db_path)
            continue
        scs_store.delete_pending_post_event(ev["id"], db_path=db_path)
        ev_payload = {
            "session_id": session_id,
            "cwd": ev["cwd"],
            "tool_name": ev["tool_name"],
            "tool_input": ev["tool_input"],
            "tool_response": out_txt,
        }
        if ev["kind"] == "canvas-app":
            res = scs_canvas_app_firewall.evaluate_canvas_app_post(
                ev_payload, root=root, db_path=db_path, enable_l2=allow_l2
            )
            if res and res.get("systemMessage"):
                scs_store.enqueue_advisory(session_id, str(res["systemMessage"]), db_path=db_path)
        elif ev["kind"] == "test_run":
            res = scs_post_sync.handle_post_tool_use(ev_payload, root=root, db_path=db_path)
            if res and res.get("systemMessage"):
                scs_store.enqueue_advisory(session_id, str(res["systemMessage"]), db_path=db_path)
        reconciled += 1
    return reconciled


def format_host_response(event: str, res: dict[str, Any] | None) -> dict[str, Any]:
    """Translate internal SCS result dict to exact Antigravity 1.5.20 hook protobuf schema.

    Antigravity protobuf contracts:
      - SessionStart  : {"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]} | {}
      - PreToolUse    : {"decision": "allow"} | {"decision": "deny", "reason": "..."}  (NO injectSteps!)
      - PostToolUse   : {"decision": "allow"}                                          (NO injectSteps!)
      - Stop          : {"decision": "allow"} | {"decision": "continue", "reason": "..."}
    """
    res = res or {}
    msg = str(res.get("systemMessage") or "").strip()

    if event in ("session-start", "pre-invocation"):
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]} if msg else {}

    if event == "pre-tool-use":
        if res.get("decision") == "deny":
            return {"decision": "deny", "reason": str(res.get("reason") or "SEMANTICA_BLOCKED")}
        return {"decision": "allow"}

    if event == "post-tool-use":
        return {"decision": "allow"}

    if event == "stop":
        if res.get("decision") in ("block", "continue"):
            return {"decision": "continue", "reason": str(res.get("reason") or "SEMANTICA_STOP_AUDIT_BLOCKED")}
        return {"decision": "allow"}

    return res


def _read_stdin_json() -> dict[str, Any]:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _emit(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _dispatch_hook_local(event: str, raw_payload: dict[str, Any]) -> dict[str, Any]:
    payload = normalize_hook_payload(raw_payload)
    sid = payload["session_id"]
    tpath = _resolve_transcript_path(raw_payload, sid)

    if event == "session-start":
        return format_host_response(event, scs_session_boot.handle_session_start(payload))

    if event == "pre-invocation":
        reconcile_pending_post_events(sid, tpath, allow_l2=False, time_budget_sec=1.5)
        msgs = scs_store.drain_advisories(sid)
        if not msgs:
            return {}
        scs_store.log_hook_event(
            session_id=sid,
            project=scs_store.get_active_session_project(),
            hook_id="PRE_INVOCATION_DRAIN",
            verdict="allow",
            token="SCS_ADVISORY_DRAINED",
            latency_ms=0.0,
            detail={"drained_count": len(msgs)},
        )
        return format_host_response(event, {"systemMessage": "\n\n".join(msgs)})

    if event == "pre-tool-use":
        if scs_canvas_app_firewall.is_canvas_app_tool(payload):
            if not scs_store.is_tool_guard_enabled("canvas-app"):
                return format_host_response(event, {})
            reconcile_pending_post_events(sid, tpath)
            res = scs_canvas_app_firewall.evaluate_canvas_app_pre(payload)
            if res and res.get("decision") != "deny" and res.get("systemMessage"):
                scs_store.enqueue_advisory(sid, str(res["systemMessage"]))
            return format_host_response(event, res)
        if scs_store.is_tool_guard_enabled("tamper_wall"):
            tamper = scs_tamper_wall.check_tamper(payload)
            if tamper is not None:
                return format_host_response(event, tamper)
        if not scs_store.is_tool_guard_enabled("edit_guard"):
            return format_host_response(event, {})
        res = scs_edit_guard.evaluate_pre_edit(payload)
        if res and res.get("decision") != "deny" and res.get("systemMessage"):
            scs_store.enqueue_advisory(sid, str(res["systemMessage"]))
        return format_host_response(event, res)

    if event == "post-tool-use":
        reconcile_pending_post_events(sid, tpath)
        raw_step = raw_payload.get("stepIdx", raw_payload.get("step_index", raw_payload.get("index")))
        step_idx = int(raw_step) if isinstance(raw_step, int) or (isinstance(raw_step, str) and raw_step.isdigit()) else None
        has_resp = bool(payload.get("tool_response"))
        if not has_resp and step_idx is not None and tpath:
            hydrated = _read_transcript_step_output(tpath, step_idx)
            if hydrated:
                payload["tool_response"] = hydrated
                has_resp = True

        if scs_canvas_app_firewall.is_canvas_app_tool(payload):
            if not scs_store.is_tool_guard_enabled("canvas-app"):
                return format_host_response(event, {})
            if not has_resp and step_idx is not None:
                scs_store.enqueue_pending_post_event(
                    sid,
                    kind="canvas-app",
                    step_idx=step_idx,
                    transcript_path=tpath,
                    tool_name=str(payload.get("tool_name") or ""),
                    tool_input=payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {},
                    cwd=str(payload.get("cwd") or ""),
                )
                return format_host_response(event, {})
            res = scs_canvas_app_firewall.evaluate_canvas_app_post(payload)
            if res and res.get("systemMessage"):
                scs_store.enqueue_advisory(sid, str(res["systemMessage"]))
            return format_host_response(event, res)

        if not scs_store.is_tool_guard_enabled("post_sync"):
            return format_host_response(event, {})

        if (
            not has_resp
            and step_idx is not None
            and payload.get("tool_name") == "run_command"
            and scs_post_sync.TEST_CMD_RE.search(
                str((payload.get("tool_input") or {}).get("CommandLine") or (payload.get("tool_input") or {}).get("command") or "")
            )
        ):
            scs_store.enqueue_pending_post_event(
                sid,
                kind="test_run",
                step_idx=step_idx,
                transcript_path=tpath,
                tool_name="run_command",
                tool_input=payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {},
                cwd=str(payload.get("cwd") or ""),
            )
            return format_host_response(event, {})

        res = scs_post_sync.handle_post_tool_use(payload)
        if res and res.get("systemMessage"):
            scs_store.enqueue_advisory(sid, str(res["systemMessage"]))
        return format_host_response(event, res)

    if event == "stop":
        reason = str(raw_payload.get("terminationReason") or "")
        if reason in ("USER_CANCELED", "ERROR") or raw_payload.get("fullyIdle") is False:
            return format_host_response(event, {})
        if not scs_store.is_tool_guard_enabled("stop_audit"):
            return format_host_response(event, {})
        reconcile_pending_post_events(sid, tpath)
        try:
            import scs_stop_auditor
        except ImportError:
            return format_host_response(event, {})
        res = scs_stop_auditor.handle_stop({**payload, "transcript_path": tpath})
        if res and res.get("decision") not in ("block", "continue") and res.get("systemMessage"):
            scs_store.enqueue_advisory(sid, str(res["systemMessage"]))
        return format_host_response(event, res)

    return {}


def dispatch_hook(
    event: str,
    raw_payload: dict[str, Any],
    *,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    if os.environ.get("AGY_DISABLE_HOOKS") == "1" or (
        event == "stop" and os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1"
    ):
        return format_host_response(event, {})

    payload = normalize_hook_payload(raw_payload)
    sid = payload["session_id"]
    return scs_session_router.resolve_and_dispatch(
        event,
        raw_payload,
        session_id=sid,
        current_root=PLUGIN_ROOT,
        local_handler=_dispatch_hook_local,
        registry_path=registry_path,
        normalized_payload=payload,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="semantica-common-sense hook & utility CLI")
    ap.add_argument(
        "command",
        choices=(
            "session-start",
            "pre-invocation",
            "pre-tool-use",
            "post-tool-use",
            "stop",
            "rebuild-index",
            "rebuild-canvas-app-index",
            "status",
        ),
    )
    ap.add_argument("--project", default="")
    args = ap.parse_args(argv)

    if args.command == "rebuild-index":
        if not args.project:
            sys.stderr.write("ERROR: --project required for rebuild-index\n")
            return 2
        idx = scs_index.load_project_index(args.project, force_rebuild=True)
        print(
            json.dumps(
                {
                    "ok": True,
                    "project": idx.project,
                    "index_path": str(idx.index_path),
                    "sealed_total": idx.sealed_total,
                    "provisional_total": idx.provisional_total,
                    "w5_total": idx.w5_total,
                    "mechanical_count": len(idx.mechanical_invariants),
                    "w5_prose_files": len(idx.w5_prose_by_file),
                },
                indent=2,
            )
        )
        return 0

    if args.command == "rebuild-canvas-app-index":
        proj = args.project or "example-app"
        pidx = scs_index.load_canvas_app_firewall_index(proj, force_rebuild=True)
        print(
            json.dumps(
                {
                    "ok": True,
                    "project": pidx.project,
                    "failure_project": pidx.failure_project,
                    "index_path": str(pidx.index_path),
                    "auth_pine_w5_count": len(pidx.auth_pine_w5),
                    "failure_firewalls_count": len(pidx.failure_firewalls),
                },
                indent=2,
            )
        )
        return 0

    if args.command == "status":
        projects = scs_index.list_registered_projects()
        out: dict[str, Any] = {"ok": True, "root": str(scs_index.get_context_graphs_root()), "projects": {}}
        for slug in sorted(projects):
            if args.project and slug != args.project:
                continue
            idx = scs_index.load_project_index(slug)
            out["projects"][slug] = {
                "sealed_total": idx.sealed_total,
                "provisional_total": idx.provisional_total,
                "w5_total": idx.w5_total,
                "mechanical_invariants": len(idx.mechanical_invariants),
                "w5_prose_files": len(idx.w5_prose_by_file),
            }
        print(json.dumps(out, indent=2))
        return 0

    payload = _read_stdin_json()
    try:
        res = dispatch_hook(args.command, payload)
    except scs_store.ScsStoreError as exc:
        if args.command == "stop":
            res = {"decision": "continue", "reason": f"{exc.token}: {exc.detail}"}
        elif args.command == "pre-tool-use":
            res = {"decision": "deny", "reason": f"{exc.token}: {exc.detail}"}
        else:
            res = format_host_response(args.command, {})
    _emit(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

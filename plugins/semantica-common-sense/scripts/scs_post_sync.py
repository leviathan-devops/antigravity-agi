#!/usr/bin/env python3
"""scs_post_sync.py — L1 H4 Live Sidecar/Index Sync & H5 Counter Update (<15ms).

Triggers on PostToolUse:
  - Semantica write tools -> verify _invariants_index freshness, increment
    session_counters.decisions_recorded, and fire-and-forget reload ping (0.2s max).
  - Code edits -> track edited_files in session_counters.
  - Passing verification commands -> increment verified_runs and invoke H5 capture nudge.
"""
from __future__ import annotations

import http.client
import json
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any

import scs_index
import scs_store

SEMANTICA_WRITE_TOOLS = frozenset({
    "semantica_record_decision",
    "semantica_refine_decision",
    "semantica_override_decision",
    "semantica_seal_decisions",
    "mcp_semantica-context_semantica_record_decision",
    "mcp_semantica-context_semantica_refine_decision",
    "mcp_semantica-context_semantica_override_decision",
    "mcp_semantica-context_semantica_seal_decisions",
})

CODE_EDIT_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "mcp_agy-fast_fast_apply_edits",
})

TEST_CMD_RE = re.compile(r"\b(?:pytest|unittest|shock_check|evaluate_v4|firewall|vitest|jest|bun\s+test)\b")


def _extract_semantica_write_project(tool_name: str, tool_input: dict[str, Any]) -> str | None:
    if tool_name in SEMANTICA_WRITE_TOOLS:
        return str(tool_input.get("project") or "").strip().lower() or None
    if tool_name == "call_mcp_tool":
        srv = str(tool_input.get("ServerName") or "")
        tname = str(tool_input.get("ToolName") or "")
        if srv == "semantica-context" and tname in SEMANTICA_WRITE_TOOLS:
            args = tool_input.get("Arguments") or {}
            if isinstance(args, dict):
                return str(args.get("project") or "").strip().lower() or None
    return None


def _ping_sidecar_reload(project: str, cg_root: Path) -> tuple[bool, str]:
    ports_file = cg_root / "_runtime_ports.json"
    if not ports_file.is_file():
        return False, "SCS_SYNC_NO_PORT_FILE"
    try:
        info = json.loads(ports_file.read_text(encoding="utf-8"))
        port = int(info.get("semantica_studio_port") or 0)
        ctrl_tok = str(info.get("control_token") or "")
        if port <= 0:
            return False, "SCS_SYNC_INVALID_PORT"
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.2)
        try:
            headers = {"Content-Type": "application/json"}
            if ctrl_tok:
                headers["X-Control-Token"] = ctrl_tok
            q_proj = urllib.parse.quote(project, safe="")
            conn.request("POST", f"/control/reload?project={q_proj}", body=b"{}", headers=headers)
            resp = conn.getresponse()
            resp.read()
            return (resp.status == 200), f"HTTP_{resp.status}"
        finally:
            conn.close()
    except Exception as exc:
        return False, f"SCS_SYNC_SIDECAR_OFFLINE:{type(exc).__name__}"


def _is_passing_test_run(tool_name: str, tool_input: dict[str, Any], payload: dict[str, Any]) -> bool:
    if tool_name == "run_command":
        cmd = str(tool_input.get("CommandLine") or tool_input.get("command") or "")
    elif tool_name == "mcp_agy-fast_fast_run_checks":
        raw_cmds = tool_input.get("commands")
        if isinstance(raw_cmds, str):
            try:
                raw_cmds = json.loads(raw_cmds)
            except Exception:
                raw_cmds = [raw_cmds]
        parts: list[str] = []
        if isinstance(raw_cmds, list):
            for item in raw_cmds:
                if isinstance(item, dict):
                    parts.append(str(item.get("command") or ""))
                else:
                    parts.append(str(item))
        cmd = " && ".join(parts)
    else:
        return False
    if not TEST_CMD_RE.search(cmd):
        return False
    resp = payload.get("tool_response") or payload.get("toolResponse") or payload.get("response") or ""
    resp_str = json.dumps(resp) if isinstance(resp, (dict, list)) else str(resp)
    if (
        "exited with code 0" in resp_str
        or '"exit_code": 0' in resp_str
        or '"exitCode": 0' in resp_str
        or '"ok": true' in resp_str.lower()
        or " passed" in resp_str
    ):
        if "failed" not in resp_str.lower() or "0 failed" in resp_str.lower():
            return True
    return False


def handle_post_tool_use(
    payload: dict[str, Any],
    *,
    root: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    tool_name = str(payload.get("tool_name") or payload.get("toolName") or "")
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    session_id = str(payload.get("session_id") or payload.get("conversation_id") or "unknown")
    cwd = str(payload.get("cwd") or payload.get("workspace_root") or "")
    cg_root = root or scs_index.get_context_graphs_root()

    # 1. Semantica Brain-4 Write -> H4 Index Freshness + Sidecar Reload Ping
    sem_proj = _extract_semantica_write_project(tool_name, tool_input)
    if sem_proj:
        resp_raw = payload.get("tool_response") or payload.get("toolResponse") or payload.get("response") or ""
        resp_txt = json.dumps(resp_raw) if isinstance(resp_raw, (dict, list)) else str(resp_raw)
        write_failed = (
            '"ok": false' in resp_txt.lower()
            or '"isError": true' in resp_txt
            or "SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED" in resp_txt
            or "SEMANTICA_DECISION_NOT_FOUND" in resp_txt
            or "Traceback (most recent call last)" in resp_txt
        )
        try:
            idx = scs_index.load_project_index(sem_proj, root=cg_root)
            if not write_failed:
                scs_store.update_session_counter(
                    session_id,
                    sem_proj,
                    decision_recorded_delta=1,
                    reset_tools_since_nudge=True,
                    db_path=db_path,
                )
            ok_ping, ping_tok = _ping_sidecar_reload(sem_proj, cg_root)
            lat_ms = (time.perf_counter() - t0) * 1000.0
            scs_store.log_hook_event(
                session_id=session_id,
                project=sem_proj,
                hook_id="H4_POST_SYNC",
                verdict="allow",
                token="SCS_SYNC_OK" if ok_ping else ping_tok,
                latency_ms=lat_ms,
                detail={"rebuilt_index": idx.rebuilt, "sealed": idx.sealed_total, "provisional": idx.provisional_total},
                db_path=db_path,
            )
        except scs_index.ScsStoreCorruptError as exc:
            lat_ms = (time.perf_counter() - t0) * 1000.0
            scs_store.log_hook_event(
                session_id=session_id,
                project=sem_proj,
                hook_id="H4_POST_SYNC",
                verdict="error",
                token=exc.token,
                latency_ms=lat_ms,
                detail={"error": exc.detail},
                db_path=db_path,
            )
            return {"systemMessage": f"[{exc.token}] {exc.detail}"}
        return {}

    # 2. Track code edits & verified test runs for H5 Capture Nudge
    paths: list[str] = []
    if tool_name in CODE_EDIT_TOOLS:
        for k in ("Path", "path", "TargetFile", "file_path"):
            v = tool_input.get(k)
            if isinstance(v, str) and v.strip():
                paths.append(v.strip())
        if tool_name == "mcp_agy-fast_fast_apply_edits":
            raw_e = tool_input.get("edits")
            if isinstance(raw_e, str):
                try:
                    raw_e = json.loads(raw_e)
                except Exception:
                    raw_e = []
            if isinstance(raw_e, list):
                for item in raw_e:
                    if isinstance(item, dict) and item.get("path"):
                        paths.append(str(item["path"]))

    # Extract explicit absolute paths from shell commands so foreign-repo test runs resolve to that repo (not pinned project)
    cmd_paths: list[str] = []
    if not paths and tool_name in ("run_command", "mcp_agy-fast_fast_run_checks"):
        cmd_texts: list[str] = []
        if tool_name == "run_command":
            c_val = tool_input.get("CommandLine") or tool_input.get("command") or ""
            if isinstance(c_val, str) and c_val:
                cmd_texts.append(c_val)
        else:
            raw_c = tool_input.get("commands")
            if isinstance(raw_c, list):
                for item in raw_c:
                    if isinstance(item, dict) and isinstance(item.get("command"), str):
                        cmd_texts.append(item["command"])
                    elif isinstance(item, str):
                        cmd_texts.append(item)
        for ct in cmd_texts:
            for tok in re.findall(r"/[^\s'\"`;|&<>()=]+", ct):
                cmd_paths.append(tok)

    try:
        proj = scs_index.resolve_project(cwd=cwd, file_paths=paths or cmd_paths, root=cg_root)
    except scs_index.ScsStoreCorruptError:
        return {}
    if not proj:
        return {}

    counters = None
    if paths:
        for p in paths:
            counters = scs_store.update_session_counter(
                session_id, proj, edited_file=Path(p).name, tools_delta=1, db_path=db_path
            )
    elif _is_passing_test_run(tool_name, tool_input, payload):
        counters = scs_store.update_session_counter(
            session_id, proj, verified_run_delta=1, tools_delta=1, db_path=db_path
        )
    else:
        counters = scs_store.update_session_counter(session_id, proj, tools_delta=1, db_path=db_path)

    # Optional H5 Capture Nudge (wired in W2 via scs_capture_nudge)
    try:
        import scs_capture_nudge
    except ImportError:
        return {}
    return scs_capture_nudge.maybe_nudge(
        session_id=session_id,
        project=proj,
        counters=counters,
        cwd=cwd,
        db_path=db_path,
    )

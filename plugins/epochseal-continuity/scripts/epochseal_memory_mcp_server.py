#!/usr/bin/env python3
"""EpochSeal v6.3 Continuity & Real MiMo-Code Memory OS MCP Server (5 Pure-V6 Tools).

Exposes all 5 Pure-V6 EpochSeal / MiMo-Code MCP tools (all <=64 chars):
  - epoch_memory_search  (verbatim MiMo-Code `tool/memory.txt` + `tool/memory.checkpoint.txt`)
  - epoch_history_query  (verbatim MiMo-Code `tool/history.txt`)
  - epoch_memory_status
  - epoch_memory_note    (main-agent scratchpad -> `sessions/<cid>/notes.md`)
  - epoch_task_progress  (subagent task journal -> `sessions/<cid>/tasks/<TID>/progress.md`)
(V7 `epoch_semantica_promote` remains strictly benched OFF unless `enableSemanticaV7=true`.)
Zero third-party pip dependencies (pure Python 3 stdlib JSON-RPC 2.0 stdio transport).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import epochseal_continuity_core as _epoch_core  # noqa: E402
import epochseal_memory_http_bridge as _bridge  # noqa: E402
import epochseal_stop_auditor as _stop_auditor  # noqa: E402

_MIMO_TOOL_DIR = Path(__file__).resolve().parent.parent / "mimocode-memory-core" / "tool"


def _load_verbatim_tool_text(filename: str, fallback: str) -> str:
    fp = _MIMO_TOOL_DIR / filename
    try:
        if fp.is_file():
            txt = fp.read_text(encoding="utf-8").strip()
            if txt:
                return txt
    except OSError as exc:
        _bridge.log_hook_error("MCP", f"epochseal.load_tool_txt.{filename}", exc)
    return fallback


def _build_memory_description() -> str:
    base = _load_verbatim_tool_text(
        "memory.txt",
        "Search session/project/global memory using BM25 over markdown bodies.",
    )
    if os.environ.get("MIMOCODE_DISABLE_CHECKPOINT", "").strip() == "1":
        return base
    ckpt = _load_verbatim_tool_text("memory.checkpoint.txt", "")
    return f"{base}\n\n{ckpt}".strip() if ckpt else base


def _build_history_description() -> str:
    return _load_verbatim_tool_text(
        "history.txt",
        "Search RAW conversation trajectory: prior user/assistant messages, tool inputs, tool errors.",
    )


def _run_epoch_memory_cli(args: list[str], timeout: float = 15.0) -> str:
    cli = Path(__file__).resolve().parent.parent / "mimocode-memory-core" / "epoch-memory-cli.ts"
    bun_bin = shutil.which("bun") or str(Path.home() / ".bun/bin/bun")
    root = os.environ.get("AGY_EPOCH_MARKDOWN_ROOT") or str(Path.home() / ".gemini/config/state/epoch-markdown")
    if not cli.is_file():
        return json.dumps({"ok": False, "code": "EPOCH_MEMORY_CLI_MISSING", "path": str(cli)})
    try:
        res = subprocess.run(
            [bun_bin, str(cli), *args, "--root", root],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        out = (res.stdout or "").strip()
        if out:
            return out
        return json.dumps({"ok": False, "code": f"CLI_EXIT_{res.returncode}", "stderr": (res.stderr or "")[-400:]})
    except Exception as exc:
        _bridge.log_hook_error("MCP", "epochseal.run_epoch_memory_cli", exc)
        return json.dumps({"ok": False, "code": "EPOCH_MEMORY_CLI_ERROR", "detail": str(exc)})


def _opt_int(d: dict[str, Any], key: str, default: int) -> int:
    val = d.get(key)
    if val is None or val == "":
        return default
    return int(val)


def _resolve_conv_arg(d: dict[str, Any]) -> str:
    return str(d.get("conv_id") or d.get("session_id") or d.get("sessionId") or "").strip()


def epoch_memory_search(
    query: str,
    scope: str = "",
    scope_id: str = "",
    project: str = "",
    conv_id: str = "",
    type: str = "",
    limit: int = 10,
) -> str:
    """FTS5 full-text search across MiMo-Code epoch-markdown memory via real upstream Memory.Service."""
    cmd = ["search", f"--query={query}", f"--limit={limit}"]
    if scope:
        cmd.append(f"--scope={scope}")
    if scope_id:
        cmd.append(f"--scope-id={scope_id}")
    if project:
        cmd.append(f"--project={_epoch_core.canonical_project_slug(project)}")
    if conv_id:
        cmd.append(f"--conv={conv_id}")
    if type:
        cmd.append(f"--type={type}")
    return _run_epoch_memory_cli(cmd)


def _find_live_transcript_path(conv_id: str) -> str:
    cid = str(conv_id or "").strip()
    if not cid:
        return ""
    brain_root = Path(
        os.environ.get("AGY_BRAIN_DIR") or (Path.home() / ".gemini" / "antigravity" / "brain")
    ).expanduser()
    logs_dir = brain_root / cid / ".system_generated" / "logs"
    for fname in ("transcript_full.jsonl", "transcript.jsonl"):
        cand = logs_dir / fname
        if cand.is_file() and cand.stat().st_size > 0:
            return str(cand)
    return ""


def _auto_sync_transcript_for_history(conv_id: str, project: str) -> None:
    """BUG-8 fix: Incrementally ingest live unread transcript bytes before history queries so
    fresh sessions return real verbatim hits immediately without waiting for first checkpoint."""
    eff_conv = str(conv_id or "").strip() or _resolve_latest_active_conv_id(project=project)
    if not eff_conv:
        return
    tpath = _find_live_transcript_path(eff_conv)
    if not tpath:
        return
    eff_proj = _epoch_core.canonical_project_slug(project) if str(project or "").strip() else "default"
    _run_epoch_memory_cli(
        [
            "ingest-history",
            f"--conv={eff_conv}",
            f"--project={eff_proj}",
            f"--transcript={tpath}",
        ],
        timeout=8.0,
    )


def epoch_history_query(
    mode: str = "search",
    query: str = "",
    conv_id: str = "",
    project: str = "",
    tool_name: str = "",
    message_id: str = "",
    part_id: str = "",
    attachment: str = "",
    before: int = 5,
    after: int = 5,
    offset: int = 0,
    length: int = 4000,
    limit: int = 10,
) -> str:
    """Query verbatim session transcript history via real upstream History.Service (mode='search' | 'around' | 'get')."""
    eff_mode = str(mode or "search").strip().lower()
    if eff_mode == "around" and not str(message_id or "").strip():
        return json.dumps(
            {
                "ok": False,
                "code": "MISSING_MESSAGE_ID",
                "mode": "around",
                "hint": "Provide message_id (or camelCase alias messageId) when mode='around'.",
            },
            ensure_ascii=False,
        )
    if eff_mode == "get" and not str(part_id or "").strip():
        return json.dumps(
            {
                "ok": False,
                "code": "MISSING_PART_ID",
                "mode": "get",
                "hint": "Provide part_id (or camelCase alias partId) when mode='get'.",
            },
            ensure_ascii=False,
        )
    if eff_mode in ("search", "around"):
        try:
            _auto_sync_transcript_for_history(conv_id, project)
        except Exception as exc:
            _bridge.log_hook_error("MCP", "epochseal.history_auto_sync", exc)
    cmd = ["history", f"--mode={eff_mode}"]
    if query:
        cmd.append(f"--query={query}")
    if conv_id:
        cmd.append(f"--conv={conv_id}")
    if project:
        cmd.append(f"--project={_epoch_core.canonical_project_slug(project)}")
    if tool_name:
        cmd.append(f"--tool={tool_name}")
    if message_id:
        cmd.extend([f"--message-id={message_id}", f"--before={before}", f"--after={after}"])
    if part_id:
        cmd.extend([f"--part-id={part_id}", f"--offset={offset}", f"--length={length}"])
    if attachment:
        cmd.append(f"--attachment={attachment}")
    cmd.append(f"--limit={limit}")
    return _run_epoch_memory_cli(cmd)


def _resolve_latest_active_conv_id(project: str = "") -> str:
    """BUG-4 / ES-BUG-09: Auto-resolve the newest active primary session_id, strictly scoped by
    `project` against `epoch_trajectory.sqlite` when a non-generic project slug is provided."""
    import sqlite3

    raw_proj = str(project or "").strip()
    canon_proj = _epoch_core.canonical_project_slug(raw_proj) if raw_proj else ""
    generic_projects = {"", "default", "shared_workspace", "shared-workspace", "antigravity", "no-workspace"}
    md_root = Path(
        os.environ.get("AGY_EPOCH_MARKDOWN_ROOT")
        or (Path(os.environ.get("AGY_STATE_DIR") or (Path.home() / ".gemini/config/state")) / "epoch-markdown")
    ).expanduser()
    traj_db = Path(
        os.environ.get("AGY_EPOCH_TRAJECTORY_DB") or str(md_root / ".db" / "epoch_trajectory.sqlite")
    ).expanduser()

    if canon_proj not in generic_projects and traj_db.is_file():
        try:
            con = sqlite3.connect(f"file:{traj_db}?mode=ro", uri=True, timeout=2.0)
            try:
                row = con.execute(
                    "SELECT id FROM session WHERE project_id = ? AND parent_id IS NULL ORDER BY time_updated DESC LIMIT 1",
                    (canon_proj,),
                ).fetchone()
                if row and row[0]:
                    return str(row[0]).strip()
                row2 = con.execute(
                    "SELECT conv_id FROM epoch_checkpoint_state WHERE project_id = ? ORDER BY last_written_at_ms DESC LIMIT 1",
                    (canon_proj,),
                ).fetchone()
                if row2 and row2[0]:
                    return str(row2[0]).strip()
            finally:
                con.close()
        except Exception as exc:
            _bridge.log_hook_error("MCP", "epochseal.resolve_latest_conv.trajectory", exc)

    try:
        con = _epoch_core._connect()
        try:
            row = con.execute(
                "SELECT session_id FROM epoch_fsm_state ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
            if row and row[0]:
                return str(row[0]).strip()
        finally:
            con.close()
    except Exception as exc:
        _bridge.log_hook_error("MCP", "epochseal.resolve_latest_conv.sqlite", exc)
    try:
        sess_root = md_root / "sessions"
        if sess_root.is_dir():
            cands = sorted(
                sess_root.glob("*/checkpoint.md"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if cands:
                return cands[0].parent.name
    except Exception as exc:
        _bridge.log_hook_error("MCP", "epochseal.resolve_latest_conv.fs", exc)
    return ""


def epoch_memory_status(conv_id: str = "", project: str = "default") -> str:
    """Inspect Pure-V6 MiMo-Code memory status (watermark, checkpoint/MEMORY tokens, shards, open tasks, durable-facts)."""
    eff_conv = str(conv_id or "").strip() or _resolve_latest_active_conv_id(project=project)
    cmd = ["status", f"--project={_epoch_core.canonical_project_slug(project)}"]
    if eff_conv:
        cmd.append(f"--conv={eff_conv}")
    return _run_epoch_memory_cli(cmd)


def epoch_memory_note(
    text: str,
    conv_id: str = "",
    project: str = "default",
    turn: int = 0,
) -> str:
    """Append a structured scratchpad entry to `sessions/<conv_id>/notes.md` (guarded by MiMo-Code memory-path-guard)."""
    eff_conv = str(conv_id or "").strip() or _resolve_latest_active_conv_id(project=project)
    if not eff_conv:
        return json.dumps({"ok": False, "code": "MISSING_CONV_ID"})
    if not str(text or "").strip():
        return json.dumps({"ok": False, "code": "MISSING_NOTE_TEXT"})
    cmd = [
        "append-note",
        f"--conv={eff_conv}",
        f"--project={_epoch_core.canonical_project_slug(project)}",
        f"--turn={int(turn)}",
        f"--text={text}",
    ]
    return _run_epoch_memory_cli(cmd)


def epoch_task_progress(
    task_id: str,
    conv_id: str = "",
    summary: str = "",
    intent: str = "",
    files: str = "",
    commands: str = "",
    outcome: str = "",
    body: str = "",
    project: str = "default",
) -> str:
    """Write validated `§1..§5` subagent task progress journal to `sessions/<conv_id>/tasks/<task_id>/progress.md`."""
    eff_conv = str(conv_id or "").strip() or _resolve_latest_active_conv_id(project=project)
    tid = str(task_id or "").strip()
    if not eff_conv or not tid:
        return json.dumps({"ok": False, "code": "MISSING_CONV_OR_TASK"})
    if not str(body or "").strip():
        body = (
            f"## §1 Task identity\n- task_id: {tid}\n- short summary: {summary or tid}\n\n"
            f"## §2 Subagent intent\n{intent or summary or 'Execute assigned subagent task.'}\n\n"
            f"## §3 Files and code sections\n{files or '- (none modified)'}\n\n"
            f"## §4 Verbatim commands\n```\n{commands or '(none)'}\n```\n\n"
            f"## §5 Outcome and discoveries\n- Outcome: {outcome or 'completed'}\n"
        )
    cmd = [
        "write-progress",
        f"--conv={eff_conv}",
        f"--task={tid}",
        f"--project={_epoch_core.canonical_project_slug(project)}",
        f"--text={body}",
    ]
    return _run_epoch_memory_cli(cmd)


def _call_semantica_server_handler(handler_name: str, args_payload: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
    return _stop_auditor.call_semantica_server_handler(handler_name, args_payload, timeout=timeout)


def epoch_semantica_promote(
    project: str,
    candidate_id: str = "",
    limit: int = 5,
    category: str = "architecture",
    weight_tier: str = "W4",
    session_id: str = "",
    evidence_refs: list[str] | None = None,
    bound_symbols: list[str] | None = None,
    dry_run: bool = False,
) -> str:
    """V7 Semantica promotion helper (strictly benched OFF in Pure V6 unless enableSemanticaV7=true)."""
    if not _epoch_core.is_semantica_v7_enabled():
        return json.dumps({"ok": False, "code": "SEMANTICA_V7_BENCHED", "project": project}, ensure_ascii=False)
    res = _stop_auditor.promote_semantica_queue(
        project=project,
        candidate_id=candidate_id,
        limit=limit,
        category=category,
        weight_tier=weight_tier,
        session_id=session_id,
        evidence_refs=evidence_refs,
        bound_symbols=bound_symbols,
        dry_run=dry_run,
    )
    return json.dumps(res, ensure_ascii=False)


_V6_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "epoch_memory_search",
        "description": _build_memory_description(),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "project": {"type": "string", "default": ""},
                "conv_id": {"type": "string", "default": ""},
                "session_id": {"type": "string", "default": ""},
                "sessionId": {"type": "string", "default": ""},
                "scope": {"type": "string", "default": ""},
                "scope_id": {"type": "string", "default": ""},
                "type": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "epoch_history_query",
        "description": _build_history_description(),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "default": "search"},
                "query": {"type": "string", "default": ""},
                "conv_id": {"type": "string", "default": ""},
                "session_id": {"type": "string", "default": ""},
                "sessionId": {"type": "string", "default": ""},
                "project": {"type": "string", "default": ""},
                "tool_name": {"type": "string", "default": ""},
                "toolName": {"type": "string", "default": ""},
                "message_id": {"type": "string", "default": ""},
                "messageId": {"type": "string", "default": ""},
                "part_id": {"type": "string", "default": ""},
                "partId": {"type": "string", "default": ""},
                "attachment": {"type": "string", "default": ""},
                "before": {"type": "integer", "default": 5},
                "after": {"type": "integer", "default": 5},
                "offset": {"type": "integer", "default": 0},
                "length": {"type": "integer", "default": 4000},
                "limit": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "epoch_memory_status",
        "description": "Inspect Pure-V6 MiMo-Code memory status (watermark, checkpoint/MEMORY tokens, shards, open tasks, notes, durable-facts).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conv_id": {"type": "string", "default": ""},
                "session_id": {"type": "string", "default": ""},
                "sessionId": {"type": "string", "default": ""},
                "project": {"type": "string", "default": "default"},
            },
        },
    },
    {
        "name": "epoch_memory_note",
        "description": "Append a free-form working scratchpad entry (`## [turn N · ISO-Z]`) to `sessions/<conv_id>/notes.md` for reconciliation at the next checkpoint pass. Sandboxed by MiMo-Code memory-path-guard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Scratchpad note bullet or decision to record in notes.md"},
                "conv_id": {"type": "string", "default": ""},
                "session_id": {"type": "string", "default": ""},
                "sessionId": {"type": "string", "default": ""},
                "project": {"type": "string", "default": "default"},
                "turn": {"type": "integer", "default": 0},
            },
            "required": ["text"],
        },
    },
    {
        "name": "epoch_task_progress",
        "description": "Write and validate a subagent's 5-section (`§1..§5`) progress journal at `sessions/<conv_id>/tasks/<task_id>/progress.md` with runtime-owned `written-at:` frontmatter for parent checkpoint reconciliation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Assigned MiMo-Code task ID matching ^T\\d+(\\.\\d+)*$ (e.g. T1, T2.1)"},
                "conv_id": {"type": "string", "default": ""},
                "session_id": {"type": "string", "default": ""},
                "sessionId": {"type": "string", "default": ""},
                "project": {"type": "string", "default": "default"},
                "summary": {"type": "string", "default": ""},
                "intent": {"type": "string", "default": ""},
                "files": {"type": "string", "default": ""},
                "commands": {"type": "string", "default": ""},
                "outcome": {"type": "string", "default": ""},
                "body": {"type": "string", "default": "", "description": "Optional full §1..§5 markdown body"},
            },
            "required": ["task_id"],
        },
    },
]

_V7_SEMANTICA_TOOL_SCHEMA: dict[str, Any] = {
    "name": "epoch_semantica_promote",
    "description": "V7 Semantica promotion helper (strictly benched OFF in Pure V6 unless enableSemanticaV7=true).",
    "inputSchema": {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "candidate_id": {"type": "string", "default": ""},
            "limit": {"type": "integer", "default": 5},
            "category": {"type": "string", "default": "architecture"},
            "weight_tier": {"type": "string", "default": "W4"},
            "session_id": {"type": "string", "default": ""},
            "evidence_refs": {"type": "array", "items": {"type": "string"}},
            "bound_symbols": {"type": "array", "items": {"type": "string"}},
            "dry_run": {"type": "boolean", "default": False},
        },
        "required": ["project"],
    },
}


def _active_tools_schema() -> list[dict[str, Any]]:
    tools = list(_V6_TOOLS_SCHEMA)
    if _epoch_core.is_semantica_v7_enabled():
        tools.append(_V7_SEMANTICA_TOOL_SCHEMA)
    return tools


def _dispatch_tool(tname: str, targs: dict[str, Any]) -> tuple[str, bool]:
    if tname == "epoch_memory_search":
        res = epoch_memory_search(
            query=str(targs.get("query") or ""),
            scope=str(targs.get("scope") or ""),
            scope_id=str(targs.get("scope_id") or ""),
            project=str(targs.get("project") or ""),
            conv_id=_resolve_conv_arg(targs),
            type=str(targs.get("type") or ""),
            limit=_opt_int(targs, "limit", 10),
        )
        return res, False
    if tname == "epoch_history_query":
        res = epoch_history_query(
            mode=str(targs.get("mode") or "search"),
            query=str(targs.get("query") or ""),
            conv_id=_resolve_conv_arg(targs),
            project=str(targs.get("project") or ""),
            tool_name=str(targs.get("tool_name") or targs.get("toolName") or ""),
            message_id=str(targs.get("message_id") or targs.get("messageId") or ""),
            part_id=str(targs.get("part_id") or targs.get("partId") or ""),
            attachment=str(targs.get("attachment") or ""),
            before=_opt_int(targs, "before", 5),
            after=_opt_int(targs, "after", 5),
            offset=_opt_int(targs, "offset", 0),
            length=_opt_int(targs, "length", 4000),
            limit=_opt_int(targs, "limit", 10),
        )
        return res, False
    if tname == "epoch_memory_status":
        res = epoch_memory_status(
            conv_id=_resolve_conv_arg(targs),
            project=str(targs.get("project") or "default"),
        )
        return res, False
    if tname == "epoch_memory_note":
        res = epoch_memory_note(
            text=str(targs.get("text") or ""),
            conv_id=_resolve_conv_arg(targs),
            project=str(targs.get("project") or "default"),
            turn=_opt_int(targs, "turn", 0),
        )
        return res, False
    if tname == "epoch_task_progress":
        res = epoch_task_progress(
            task_id=str(targs.get("task_id") or targs.get("taskId") or ""),
            conv_id=_resolve_conv_arg(targs),
            summary=str(targs.get("summary") or ""),
            intent=str(targs.get("intent") or ""),
            files=str(targs.get("files") or ""),
            commands=str(targs.get("commands") or ""),
            outcome=str(targs.get("outcome") or ""),
            body=str(targs.get("body") or ""),
            project=str(targs.get("project") or "default"),
        )
        return res, False
    if tname == "epoch_semantica_promote":
        if not _epoch_core.is_semantica_v7_enabled():
            return json.dumps({"ok": False, "code": "SEMANTICA_V7_BENCHED"}), True
        res = epoch_semantica_promote(
            project=str(targs.get("project") or ""),
            candidate_id=str(targs.get("candidate_id") or ""),
            limit=int(targs.get("limit") or 5),
            category=str(targs.get("category") or "architecture"),
            weight_tier=str(targs.get("weight_tier") or "W4"),
            session_id=str(targs.get("session_id") or ""),
            evidence_refs=targs.get("evidence_refs"),
            bound_symbols=targs.get("bound_symbols"),
            dry_run=bool(targs.get("dry_run", False)),
        )
        return res, False
    return json.dumps({"ok": False, "code": "UNKNOWN_TOOL", "tool": tname}), True


def _handle_rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = str(msg.get("method") or "")
    req_id = msg.get("id")
    if req_id is None or method.startswith("notifications/"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "epochseal-memory", "version": "6.3.0"},
                "instructions": (
                    "Pure-V6.3 EpochSeal Continuity & Real 46/46 MiMo-Code Markdown Memory OS "
                    "(FTS5 memory search, verbatim trajectory history, session notes, subagent task progress, and status)."
                ),
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": _active_tools_schema()}}
    if method == "tools/call":
        params = msg.get("params") or {}
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        if not isinstance(targs, dict):
            targs = {}
        try:
            text_out, is_err = _dispatch_tool(tname, targs)
        except Exception as exc:
            _bridge.log_hook_error("MCP", f"epochseal.tool_call.{tname}", exc)
            text_out = json.dumps({"ok": False, "code": "MCP_TOOL_EXCEPTION", "detail": f"{type(exc).__name__}: {exc}"})
            is_err = True
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": text_out}],
                "isError": is_err,
            },
        }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


class _StdlibMCPShim:
    """Compatibility handle exposing `async list_tools()` and `run(transport='stdio')` with zero pip dependencies."""

    name = "epochseal-memory"

    async def list_tools(self) -> list[SimpleNamespace]:
        return [SimpleNamespace(name=t["name"], description=t["description"]) for t in _active_tools_schema()]

    def tool(self) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _dec(fn: Callable[..., Any]) -> Callable[..., Any]:
            return fn
        return _dec

    def run(self, transport: str = "stdio") -> int:
        _ = transport
        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception as exc:
                _bridge.log_hook_error("MCP", "epochseal.stdio_json_parse", exc)
                continue
            if not isinstance(msg, dict):
                continue
            resp = _handle_rpc(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        return 0


mcp = _StdlibMCPShim()


if __name__ == "__main__":
    raise SystemExit(mcp.run(transport="stdio"))

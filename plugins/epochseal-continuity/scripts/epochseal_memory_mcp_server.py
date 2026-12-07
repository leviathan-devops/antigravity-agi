#!/usr/bin/env python3
"""EpochSeal Continuity & MiMo-Code Memory OS MCP Server (Zero-Dependency Stdlib Pure-V6 Plugin).

Exposes strictly the 3 Pure-V6 EpochSeal / MiMo-Code MCP tools (all <=64 chars):
  - epoch_memory_search
  - epoch_history_query
  - epoch_memory_status
(V7 `epoch_semantica_promote` is strictly benched OFF unless `enableSemanticaV7=true` / `AGY_ENABLE_SEMANTICA_V7=1`.)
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
import epochseal_stop_auditor as _stop_auditor  # noqa: E402


def _run_epoch_memory_cli(args: list[str], timeout: float = 10.0) -> str:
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
    """FTS5 full-text search across MiMo-Code epoch-markdown memory (checkpoint.md, shards, projects/*/MEMORY.md)."""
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


def epoch_history_query(
    mode: str = "search",
    query: str = "",
    conv_id: str = "",
    project: str = "",
    tool_name: str = "",
    message_id: str = "",
    part_id: str = "",
    before: int = 5,
    after: int = 5,
    offset: int = 0,
    length: int = 4000,
    limit: int = 10,
) -> str:
    """Query verbatim session transcript history from MiMo-Code history_fts.sqlite (mode='search' | 'around' | 'get')."""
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
    cmd.append(f"--limit={limit}")
    return _run_epoch_memory_cli(cmd)


def epoch_memory_status(conv_id: str = "", project: str = "default") -> str:
    """Inspect Pure-V6 MiMo-Code memory status (watermark step, checkpoint/MEMORY tokens, shards, open tasks, durable-facts log)."""
    cmd = ["status", f"--project={_epoch_core.canonical_project_slug(project)}"]
    if conv_id:
        cmd.append(f"--conv={conv_id}")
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
        "description": "FTS5 full-text search across MiMo-Code epoch-markdown memory (checkpoint.md, shards, projects/*/MEMORY.md). Scoped by project/conv_id to prevent foreign session leaks.",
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
        "description": "Query verbatim session transcript history from MiMo-Code history_fts.sqlite (mode='search' | 'around' | 'get'). Supports OR queries and conv_id/sessionId.",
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
        "description": "Inspect Pure-V6 MiMo-Code memory status (watermark step, checkpoint/MEMORY tokens, shards, open tasks, durable-facts log).",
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
                "serverInfo": {"name": "epochseal-memory", "version": "6.2.3"},
                "instructions": (
                    "Pure-V6 EpochSeal Continuity & MiMo-Code Markdown Memory OS "
                    "(FTS5 checkpoint/MEMORY search, verbatim transcript history, and durable-facts status)."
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
            except Exception:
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

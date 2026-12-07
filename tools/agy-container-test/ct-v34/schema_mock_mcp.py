#!/usr/bin/env python3
"""Lock 3 — Host-Schema-Derived Sandbox MCP Server Double.

Reads REAL host MCP tool JSON schemas (copied from ~/.gemini/antigravity/mcp/<server>/*.json)
so tool names, required fields, allowed parameter keys, and enum values inside bwrap match
live Antigravity 1:1. Fails loudly with SCHEMA_VALIDATION_ERROR on unknown or missing fields.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any


def load_host_schemas(schema_dir: Path) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    if not schema_dir.is_dir():
        return tools
    for jf in sorted(schema_dir.glob("*.json")):
        try:
            raw = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        name = str(raw.get("name") or jf.stem)
        desc = str(raw.get("description") or f"Host-schema mock for {name}")
        params = raw.get("parameters") or raw.get("inputSchema") or {"type": "object", "properties": {}}
        tools.append({"name": name, "description": desc, "inputSchema": params})
    return tools


def validate_against_schema(tool_def: dict[str, Any], args: dict[str, Any]) -> str | None:
    schema = tool_def.get("inputSchema") or {}
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    for req in required:
        if req not in args or args[req] is None:
            return f"SCHEMA_VALIDATION_ERROR: tool '{tool_def['name']}' missing required field '{req}'"
    if props:
        unknown = [k for k in args.keys() if k not in props]
        if unknown:
            return f"SCHEMA_VALIDATION_ERROR: tool '{tool_def['name']}' got unknown fields {unknown} (allowed={sorted(props.keys())})"
        for k, v in args.items():
            pdef = props.get(k) or {}
            enum_vals = pdef.get("enum")
            if enum_vals and v not in enum_vals:
                return f"SCHEMA_VALIDATION_ERROR: tool '{tool_def['name']}' field '{k}'={v!r} not in enum {enum_vals}"
    return None


def load_overrides(override_path: Path) -> dict[str, Any]:
    if not override_path.is_file():
        return {}
    try:
        data = json.loads(override_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def handle_tool_call(server_name: str, tool_def: dict[str, Any], args: dict[str, Any], override_path: Path) -> dict[str, Any]:
    err = validate_against_schema(tool_def, args)
    if err:
        return {"isError": True, "content": [{"type": "text", "text": err}]}

    tname = tool_def["name"]
    ov = load_overrides(override_path)

    # Check exact override keys: "<tool>:<action|verb>:<subtarget>" -> "<tool>:<action|verb>" -> "<tool>"
    sub = str(args.get("verb") or args.get("action") or "").strip()
    sub2 = str(args.get("to") or args.get("plugin") or "").strip()
    for key in (f"{tname}:{sub}:{sub2}", f"{tname}:{sub}", tname):
        if key in ov:
            payload = ov[key]
            txt = payload if isinstance(payload, str) else json.dumps(payload)
            return {"content": [{"type": "text", "text": txt}]}

    # Deterministic realistic defaults for known host surfaces (valid 1x1 RGBA PNG via stdlib zlib/struct)
    import struct as _struct, zlib as _zlib
    def _valid_png_1x1() -> bytes:
        def _chunk(tag: bytes, data: bytes) -> bytes:
            return _struct.pack(">I", len(data)) + tag + data + _struct.pack(">I", _zlib.crc32(tag + data) & 0xFFFFFFFF)
        ihdr = _struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
        idat = _zlib.compress(b"\x00\x20\x80\xff\xff")
        return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    _PNG_1X1 = _valid_png_1x1()
    if tname == "canvas_app_plugin":
        verb = str(args.get("verb") or "status")
        if verb == "shot":
            out_path = str(args.get("out") or "/workspace/canvas_app_live_shot.png")
            try:
                p_out = Path(out_path)
                p_out.parent.mkdir(parents=True, exist_ok=True)
                p_out.write_bytes(_PNG_1X1)
            except Exception:
                pass
            return {"content": [{"type": "text", "text": json.dumps({"ok": True, "verb": "shot", "target": args.get("target", "session"), "path": out_path, "live_sidebar": True})}]}
        if verb == "tab":
            return {"content": [{"type": "text", "text": json.dumps({"ok": True, "verb": "tab", "active_tab": args.get("to", "backtest"), "target": args.get("target", "session")})}]}
        if verb == "eval":
            return {"content": [{"type": "text", "text": json.dumps({"ok": True, "verb": "eval", "hasPV": True, "drawings": 14, "http_status": 200})}]}
        return {"content": [{"type": "text", "text": json.dumps({"ok": True, "verb": verb, "target": args.get("target", "session")})}]}

    if tname == "antigravity_ui":
        action = str(args.get("action") or "plugins")
        if action == "screenshot":
            out_p = str(args.get("out") or "/workspace/shadow_ctx.png")
            try:
                p_out = Path(out_p)
                p_out.parent.mkdir(parents=True, exist_ok=True)
                p_out.write_bytes(_PNG_1X1)
            except Exception:
                pass
            return {"content": [{"type": "text", "text": json.dumps({"ok": True, "action": "screenshot", "out": out_p, "offscreen": True})}]}
        return {"content": [{"type": "text", "text": json.dumps({"ok": True, "action": action, "plugin": args.get("plugin", ""), "url": args.get("url", ""), "offscreen": True})}]}

    if server_name == "threads-manager":
        return {"content": [{"type": "text", "text": json.dumps({"ok": True, "action": "PERSISTED_SANDBOX", "tool": tname, "slug": args.get("slug", "antigravity-journal"), "session": args.get("session", "")})}]}

    return {"content": [{"type": "text", "text": json.dumps({"ok": True, "server": server_name, "tool": tname, "args": args})}]}


def send_rpc(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    server_name = os.environ.get("CT_MCP_SERVER_NAME", "sandbox-mock")
    schema_dir = Path(os.environ.get("CT_MCP_SCHEMA_DIR", "/sandbox/run/host-mcp-schemas/" + server_name))
    override_path = Path(os.environ.get("CT_MCP_OVERRIDES", "/workspace/.ct_mcp_overrides.json"))
    tools = load_host_schemas(schema_dir)
    tool_map = {t["name"]: t for t in tools}

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        rid = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            send_rpc({
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": f"schema-mock-{server_name}", "version": "2.2.0"},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            send_rpc({"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}})
        elif method == "tools/call":
            tname = str(params.get("name") or "")
            targs = params.get("arguments") or {}
            if tname not in tool_map:
                send_rpc({
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {"isError": True, "content": [{"type": "text", "text": f"UNKNOWN_HOST_TOOL: '{tname}' not in {sorted(tool_map.keys())}"}]},
                })
            else:
                res = handle_tool_call(server_name, tool_map[tname], targs, override_path)
                send_rpc({"jsonrpc": "2.0", "id": rid, "result": res})
        elif rid is not None:
            send_rpc({"jsonrpc": "2.0", "id": rid, "result": {}})


if __name__ == "__main__":
    main()

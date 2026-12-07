#!/usr/bin/env python3
"""Antigravity Cross-Session Intercom MCP Server (v2.1 — JSON-RPC 2.0 over stdio, pure stdlib)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cross_session_intercom_kernel as ic

SERVER_INFO = {"name": "antigravity-intercom", "version": "3.1.0"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "intercom_sessions",
        "description": "List recent Antigravity sessions with full UUID (ready for native send_message Recipient), friendly label, true liveness (ACTIVE / BUSY_BACKGROUND_TASK / RECENT / IDLE), and latest task log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_age_hours": {"type": "number", "default": 48.0},
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "intercom_open",
        "description": "Open or renew a user-gated 15-minute intercom lease between two Antigravity sessions. After opening, IMMEDIATELY send your message via Antigravity's native built-in send_message(Recipient='<peer_uuid>', Message='...') tool so an IDLE peer wakes automatically with a native visible chat-stream card.",
        "inputSchema": {
            "type": "object",
            "required": ["from_session", "to_session"],
            "properties": {
                "from_session": {"type": "string"},
                "to_session": {"type": "string"},
                "topic": {"type": "string", "default": ""},
                "ttl_sec": {"type": "integer", "default": 900},
            },
        },
    },
    {
        "name": "intercom_send",
        "description": "Audit-log a message (with optional validated/staged image or file attachments) under the 15-minute lease in SQLite and return ready-to-call native_send_message_args. IMPORTANT: SQLite alone cannot wake an idle peer — you MUST immediately call Antigravity's native send_message(Recipient=..., Message=...) right after this tool.",
        "inputSchema": {
            "type": "object",
            "required": ["from_session", "to_session", "body"],
            "properties": {
                "from_session": {"type": "string"},
                "to_session": {"type": "string"},
                "subject": {"type": "string", "default": ""},
                "body": {"type": "string"},
                "attachments": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of local image/file paths to validate, content-address stage, persist in SQLite, and embed as clickable markdown image/file links inside native_send_message_args.Message.",
                },
                "sender_role": {"type": "string", "default": "parent_sender"},
                "recipient_role": {"type": "string", "default": "peer_recipient"},
                "deliver_policy": {"type": "string", "default": "after_current_task"},
            },
        },
    },
    {
        "name": "intercom_read",
        "description": "Read intercom messages for a session (optionally filtered to a peer or unread_only).",
        "inputSchema": {
            "type": "object",
            "required": ["session_id"],
            "properties": {
                "session_id": {"type": "string"},
                "peer_session": {"type": "string", "default": ""},
                "since_seq": {"type": "integer", "default": 0},
                "unread_only": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "intercom_wait",
        "description": "Zero-token SQLite-WAL wait until the peer session replies (seq > since_seq) or the 15-minute lease expires.",
        "inputSchema": {
            "type": "object",
            "required": ["session_id", "peer_session"],
            "properties": {
                "session_id": {"type": "string"},
                "peer_session": {"type": "string"},
                "since_seq": {"type": "integer", "default": 0},
                "timeout_sec": {"type": "number", "default": 30.0},
            },
        },
    },
    {
        "name": "intercom_status",
        "description": "Inspect active/expired intercom leases, remaining TTL seconds, and unread counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "intercom_close",
        "description": "Immediately close an active intercom lease or revoke a pairwise bridge grant between two sessions.",
        "inputSchema": {
            "type": "object",
            "required": ["actor_session", "peer_session"],
            "properties": {
                "actor_session": {"type": "string"},
                "peer_session": {"type": "string"},
                "reason": {"type": "string", "default": "closed_by_session"},
            },
        },
    },
    {
        "name": "intercom_handover",
        "description": (
            "Active Intercom v3.0 Zero-Friction Hydra Handoff (R11): automatically compiles caller's live checkpoint.md, "
            "decisions-and-pins.md, referenced files, and TencentDB context-graph pointers (auto_compile=True), "
            "dual-commits (>4KB -> :8420 /v2/offload/ingest + handover-<job_id> KB card + target handover-inbox.md + SQLite), "
            "checks BUG-IC-01 cold_unloaded state, and returns exact native_send_message_args for <1s active wakeup (1->N targets)."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["from_session", "to_sessions", "directive"],
            "properties": {
                "from_session": {"type": "string"},
                "to_sessions": {"type": "array", "items": {"type": "string"}},
                "directive": {"type": "string"},
                "subject": {"type": "string", "default": ""},
                "payload": {"type": "string", "default": ""},
                "files": {"type": "array", "items": {"type": "string"}},
                "attachments": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of local image/file paths to validate, content-address stage, persist in intercom_jobs, embed in handover-inbox.md, and render inside native_send_message_args.Message.",
                },
                "auto_compile": {"type": "boolean", "default": True},
                "message_type": {"type": "string", "default": "HANDOVER_PACKAGE"},
                "severity": {"type": "string", "default": "HIGH"},
                "operator_utterance": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "intercom_ack",
        "description": "Two-Stage Job Lifecycle Stage 1: mark an incoming intercom_job as read (read_at_ms) and CLAIMED.",
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "session_id"],
            "properties": {
                "job_id": {"type": "string"},
                "session_id": {"type": "string"},
            },
        },
    },
    {
        "name": "intercom_report",
        "description": (
            "Two-Stage Job Lifecycle Stage 2: report WORKING | BLOCKED | VERIFIED_DONE (sets processed_at_ms). "
            "EvidenceWarhead enforces that VERIFIED_DONE includes evidence_triplet {files:[...], exit_code:0, sha16:...} (else EVIDENCE_DROP)."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["job_id", "session_id", "state"],
            "properties": {
                "job_id": {"type": "string"},
                "session_id": {"type": "string"},
                "state": {"type": "string", "enum": ["WORKING", "BLOCKED", "VERIFIED_DONE"]},
                "summary": {"type": "string", "default": ""},
                "evidence_triplet": {"type": "object"},
            },
        },
    },
    {
        "name": "intercom_board",
        "description": "Live fleet view across active intercom_jobs, pairwise bridge_grants, and recent evidence_triplets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 30},
            },
        },
    },
]


def _coerce_str_list(val: Any) -> list[str] | None:
    if val is None:
        return None
    if isinstance(val, str):
        return [val] if val.strip() else []
    if isinstance(val, list):
        return [str(x) for x in val]
    return [str(val)]


def _dispatch_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "intercom_sessions":
        sessions = ic.list_sessions(
            max_age_hours=float(args.get("max_age_hours", 48.0)),
            limit=int(args.get("limit", 20)),
        )
        return {"ok": True, "count": len(sessions), "sessions": sessions}
    if name == "intercom_open":
        return ic.open_lease(
            from_session=str(args["from_session"]),
            to_session=str(args["to_session"]),
            topic=str(args.get("topic", "")),
            ttl_sec=int(args.get("ttl_sec", ic.DEFAULT_TTL_SEC)),
        )
    if name == "intercom_send":
        return ic.send_message(
            from_session=str(args["from_session"]),
            to_session=str(args["to_session"]),
            subject=str(args.get("subject", "")),
            body=str(args["body"]),
            attachments=_coerce_str_list(args.get("attachments")),
            sender_role=str(args.get("sender_role", "parent_sender")),
            recipient_role=str(args.get("recipient_role", "peer_recipient")),
            deliver_policy=str(args.get("deliver_policy", "after_current_task")),
        )
    if name == "intercom_read":
        return ic.read_messages(
            session_id=str(args["session_id"]),
            peer_session=str(args.get("peer_session", "")),
            since_seq=int(args.get("since_seq", 0)),
            unread_only=bool(args.get("unread_only", False)),
            limit=int(args.get("limit", 20)),
        )
    if name == "intercom_wait":
        return ic.wait_for_reply(
            session_id=str(args["session_id"]),
            peer_session=str(args["peer_session"]),
            since_seq=int(args.get("since_seq", 0)),
            timeout_sec=float(args.get("timeout_sec", 30.0)),
        )
    if name == "intercom_status":
        return ic.get_status(session_id=str(args.get("session_id", "")))
    if name == "intercom_close":
        ic.revoke_bridge_grant(
            str(args["actor_session"]),
            str(args["peer_session"]),
            reason=str(args.get("reason", "closed_by_session")),
        )
        return ic.close_lease(
            actor_session=str(args["actor_session"]),
            peer_session=str(args["peer_session"]),
            reason=str(args.get("reason", "closed_by_session")),
        )
    if name == "intercom_handover":
        return ic.execute_intercom_handover(
            from_session=str(args["from_session"]),
            to_sessions=list(args.get("to_sessions") or []),
            directive=str(args.get("directive", "")),
            subject=str(args.get("subject", "")),
            payload=str(args.get("payload", "")),
            files=list(args.get("files") or []),
            attachments=_coerce_str_list(args.get("attachments")),
            auto_compile=bool(args.get("auto_compile", True)),
            message_type=str(args.get("message_type", "HANDOVER_PACKAGE")),
            severity=str(args.get("severity", "HIGH")),
            operator_utterance=str(args.get("operator_utterance", "")),
        )
    if name == "intercom_ack":
        return ic.intercom_ack(
            job_id=str(args["job_id"]),
            session_id=str(args["session_id"]),
        )
    if name == "intercom_report":
        return ic.intercom_report(
            job_id=str(args["job_id"]),
            session_id=str(args["session_id"]),
            state=str(args["state"]),
            summary=str(args.get("summary", "")),
            evidence_triplet=args.get("evidence_triplet") if isinstance(args.get("evidence_triplet"), dict) else None,
        )
    if name == "intercom_board":
        return ic.intercom_board(
            session_id=str(args.get("session_id", "")),
            limit=int(args.get("limit", 30)),
        )
    return {"ok": False, "error": f"UNKNOWN_TOOL:{name}"}


def _write_msg(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            _write_msg({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            _write_msg({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            tname = str(params.get("name") or "")
            targs = params.get("arguments") or {}
            try:
                res = _dispatch_tool(tname, targs)
                is_err = not bool(res.get("ok", True))
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                        "isError": is_err,
                    },
                })
            except Exception as exc:
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}],
                        "isError": True,
                    },
                })
        elif req_id is not None:
            _write_msg({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })


if __name__ == "__main__":
    main()

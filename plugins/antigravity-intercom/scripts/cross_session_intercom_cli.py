#!/usr/bin/env python3
"""CLI entrypoint for Antigravity Cross-Session Intercom v1.1 (immediate access before MCP reload)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cross_session_intercom_kernel as ic


def main() -> None:
    ap = argparse.ArgumentParser(prog="cross_session_intercom_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ls = sub.add_parser("sessions")
    p_ls.add_argument("--hours", type=float, default=48.0)

    p_open = sub.add_parser("open")
    p_open.add_argument("--from", dest="frm", required=True)
    p_open.add_argument("--to", dest="to", required=True)
    p_open.add_argument("--topic", default="")
    p_open.add_argument("--ttl", type=int, default=ic.DEFAULT_TTL_SEC)

    p_send = sub.add_parser("send")
    p_send.add_argument("--from", dest="frm", required=True)
    p_send.add_argument("--to", dest="to", required=True)
    p_send.add_argument("--subject", default="")
    p_send.add_argument("--body", required=True)
    p_send.add_argument("--sender-role", default="parent_sender")
    p_send.add_argument("--recipient-role", default="peer_recipient")
    p_send.add_argument("--deliver-policy", default="after_current_task")
    p_send.add_argument("--attach", action="append", default=[])

    p_read = sub.add_parser("read")
    p_read.add_argument("--session", required=True)
    p_read.add_argument("--peer", default="")
    p_read.add_argument("--since", type=int, default=0)
    p_read.add_argument("--unread", action="store_true")

    p_wait = sub.add_parser("wait")
    p_wait.add_argument("--session", required=True)
    p_wait.add_argument("--peer", required=True)
    p_wait.add_argument("--since", type=int, default=0)
    p_wait.add_argument("--timeout", type=float, default=30.0)

    p_stat = sub.add_parser("status")
    p_stat.add_argument("--session", default="")

    p_close = sub.add_parser("close")
    p_close.add_argument("--from", dest="frm", required=True)
    p_close.add_argument("--to", dest="to", required=True)
    p_close.add_argument("--reason", default="closed_by_cli")

    ns = ap.parse_args()
    if ns.cmd == "sessions":
        res = {"ok": True, "sessions": ic.list_sessions(max_age_hours=ns.hours)}
    elif ns.cmd == "open":
        res = ic.open_lease(ns.frm, ns.to, topic=ns.topic, ttl_sec=ns.ttl)
    elif ns.cmd == "send":
        res = ic.send_message(
            ns.frm, ns.to, ns.body,
            subject=ns.subject,
            sender_role=ns.sender_role,
            recipient_role=ns.recipient_role,
            deliver_policy=ns.deliver_policy,
            attachments=ns.attach or None,
        )
    elif ns.cmd == "read":
        res = ic.read_messages(ns.session, peer_session=ns.peer, since_seq=ns.since, unread_only=ns.unread)
    elif ns.cmd == "wait":
        res = ic.wait_for_reply(ns.session, ns.peer, since_seq=ns.since, timeout_sec=ns.timeout)
    elif ns.cmd == "status":
        res = ic.get_status(ns.session)
    elif ns.cmd == "close":
        res = ic.close_lease(ns.frm, ns.to, reason=ns.reason)
    else:
        res = {"ok": False, "error": "UNKNOWN_CMD"}

    print(json.dumps(res, indent=2))
    sys.exit(0 if res.get("ok", False) else 1)


if __name__ == "__main__":
    main()

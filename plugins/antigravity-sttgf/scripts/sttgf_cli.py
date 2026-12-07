#!/usr/bin/env python3
"""Standalone CLI Hook Dispatcher for antigravity-sttgf (PreToolUse | PostToolUse | Stop).

Zero imports from antigravity-swe-core. Reads Antigravity hook JSON on stdin, invokes
sttgf_hook, logs unexpected exceptions to ~/.gemini/config/state/sttgf_hook_errors.log,
and writes strict JSON to stdout (fail-safe exit 0 so it never bricks the workspace).
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _log_error(stage: str, exc: BaseException) -> None:
    try:
        err_path = Path.home() / ".gemini/config/state/sttgf_hook_errors.log"
        err_path.parent.mkdir(parents=True, exist_ok=True)
        with err_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{stage}] {type(exc).__name__}: {exc}\n{traceback.format_exc()}\n")
    except Exception:
        pass


def main() -> None:
    stage = sys.argv[1].strip().lower() if len(sys.argv) > 1 else ""
    raw = sys.stdin.read() if not sys.stdin.isatty() else "{}"
    try:
        payload = json.loads(raw or "{}")
    except Exception:
        payload = {}

    if (
        os.environ.get("AGY_STTGF_DISABLE", "").strip() in ("1", "true", "yes")
        or os.environ.get("AGY_DISABLE_HOOKS", "").strip() == "1"
        or os.environ.get("AGY_STOP_REVIEWER_CHILD", "").strip() == "1"
    ):
        sys.stdout.write(json.dumps({"decision": "allow"} if stage in ("pre-tool-use", "stop") else {}) + "\n")
        return

    try:
        import sttgf_hook  # type: ignore

        if stage == "pre-tool-use":
            res = sttgf_hook.evaluate_sttgf_pre_tool_use(payload)
            sys.stdout.write(json.dumps(res or {"decision": "allow"}) + "\n")
        elif stage == "post-tool-use":
            sttgf_hook.record_sttgf_post_tool_use(payload)
            sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")
        elif stage == "stop":
            res = sttgf_hook.evaluate_sttgf_stop(payload)
            sys.stdout.write(json.dumps(res or {"decision": "allow"}) + "\n")
        else:
            sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")
    except Exception as exc:
        _log_error(stage or "unknown", exc)
        sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")


if __name__ == "__main__":
    main()

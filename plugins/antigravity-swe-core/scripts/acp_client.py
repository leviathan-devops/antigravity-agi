#!/usr/bin/env python3
"""acp_client.py — Shared multi-turn `agy acp --stdio` JSON-RPC 2.0 client for antigravity-swe-core.

Eliminates all single-line CLI print scripting by running real Antigravity ACP sessions:
  initialize -> session/new -> session/set_model -> session/prompt (multi-turn capable) -> session/close.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any


class AcpRpcError(RuntimeError):
    """Raised when an ACP JSON-RPC call fails, times out, or hits premature EOF."""


class AcpClientSession:
    """Live multi-turn Antigravity ACP JSON-RPC session over stdio."""

    def __init__(
        self,
        *,
        agy_bin: str,
        cwd: str,
        model_id: str = "",
        agent_name: str = "",
        add_dirs: tuple[str, ...] | list[str] = (),
        env_overrides: dict[str, str] | None = None,
        allow_permissions: bool = True,
        init_timeout_sec: float = 20.0,
    ) -> None:
        self.agy_bin = agy_bin
        self.cwd = cwd if (cwd and Path(cwd).is_dir()) else os.getcwd()
        self.model_id = (model_id or "").strip()
        self.agent_name = (agent_name or "").strip()
        self.session_id = ""
        self._next_id = 1
        self._lock = threading.Lock()
        self._pending: dict[int, dict[str, Any]] = {}
        self._collected_text: list[str] = []
        self._collected_tools: list[str] = []
        self._stderr_chunks: list[str] = []
        self._closed = False
        self._proc: subprocess.Popen[str] | None = None

        argv: list[str] = [agy_bin, "acp", "--stdio"]
        if self.agent_name:
            argv.extend(["--agent", self.agent_name])
        seen_dirs: set[str] = set()
        for raw_dir in add_dirs:
            if not raw_dir:
                continue
            resolved = str(Path(raw_dir).resolve())
            if resolved not in seen_dirs and Path(resolved).is_dir():
                seen_dirs.add(resolved)
                argv.extend(["--add-dir", resolved])
        if allow_permissions:
            argv.append("--dangerously-skip-permissions")

        env = dict(os.environ)
        if env_overrides:
            env.update(env_overrides)

        self._proc = subprocess.Popen(
            argv,
            cwd=self.cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        self._stdout_thread = threading.Thread(target=self._read_stdout_loop, daemon=True)
        self._stderr_thread = threading.Thread(target=self._read_stderr_loop, daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

        try:
            self._send_rpc("initialize", {"protocolVersion": 1, "clientCapabilities": {}}, init_timeout_sec)
            created = self._send_rpc("session/new", {"cwd": self.cwd, "mcpServers": []}, init_timeout_sec)
            self.session_id = str(created.get("sessionId") or "")
            if not self.session_id:
                raise AcpRpcError(f"ACP_SESSION_NEW_MISSING_ID: {json.dumps(created)}")
            if self.model_id:
                self._send_rpc(
                    "session/set_model",
                    {"sessionId": self.session_id, "modelId": self.model_id},
                    init_timeout_sec,
                )
        except Exception:
            self.close()
            raise

    @property
    def stderr_tail(self) -> str:
        return "".join(self._stderr_chunks)[-2000:]

    def _fail_all_pending(self, err: Exception) -> None:
        with self._lock:
            items = list(self._pending.values())
            self._pending.clear()
        for slot in items:
            slot["error"] = err
            slot["event"].set()

    def _read_stderr_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        try:
            for line in proc.stderr:
                self._stderr_chunks.append(line)
                if len(self._stderr_chunks) > 200:
                    self._stderr_chunks = self._stderr_chunks[-100:]
        except Exception as exc:
            sys.stderr.write(f"[acp_client] stderr read error: {type(exc).__name__}: {exc}\n")

    def _read_stdout_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    msg = json.loads(line)
                except Exception as exc:
                    sys.stderr.write(f"[acp_client] malformed JSON line from child: {type(exc).__name__}: {exc}\n")
                    continue
                if not isinstance(msg, dict):
                    continue
                msg_id = msg.get("id")
                if isinstance(msg_id, int):
                    with self._lock:
                        slot = self._pending.pop(msg_id, None)
                    if slot is not None:
                        if msg.get("error"):
                            slot["error"] = AcpRpcError(f"ACP_RPC_ERROR: {json.dumps(msg['error'])}")
                        else:
                            res = msg.get("result")
                            slot["result"] = res if isinstance(res, dict) else {}
                        slot["event"].set()
                elif msg.get("method") == "session/update":
                    params = msg.get("params")
                    if isinstance(params, dict):
                        upd = params.get("update") if isinstance(params.get("update"), dict) else params
                        kind = str(upd.get("sessionUpdate") or upd.get("type") or "")
                        if kind == "agent_message_chunk":
                            content = upd.get("content")
                            if isinstance(content, dict) and isinstance(content.get("text"), str):
                                self._collected_text.append(content["text"])
                        elif kind in ("tool_call", "tool_call_update"):
                            tname = str(upd.get("title") or upd.get("name") or upd.get("toolName") or "")
                            if tname:
                                self._collected_tools.append(tname)
        except Exception as exc:
            if not self._closed:
                self._fail_all_pending(AcpRpcError(f"ACP_STDOUT_READ_ERROR: {type(exc).__name__}: {exc}"))
        finally:
            if not self._closed:
                self._fail_all_pending(AcpRpcError("ACP_PROCESS_EOF_BEFORE_RESPONSE"))

    def _send_rpc(self, method: str, params: dict[str, Any], timeout_sec: float) -> dict[str, Any]:
        proc = self._proc
        if self._closed or proc is None or proc.stdin is None:
            raise AcpRpcError("ACP_SESSION_CLOSED")
        ev = threading.Event()
        slot: dict[str, Any] = {"event": ev, "result": None, "error": None}
        with self._lock:
            req_id = self._next_id
            self._next_id += 1
            self._pending[req_id] = slot
        wire = json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}) + "\n"
        try:
            proc.stdin.write(wire)
            proc.stdin.flush()
        except Exception as exc:
            with self._lock:
                self._pending.pop(req_id, None)
            raise AcpRpcError(f"ACP_STDIN_WRITE_ERROR: {type(exc).__name__}: {exc}") from exc

        if not ev.wait(timeout=max(1.0, float(timeout_sec))):
            with self._lock:
                self._pending.pop(req_id, None)
            raise AcpRpcError(
                f"ACP_TIMEOUT: method={method} exceeded {timeout_sec:.1f}s (stderr={self.stderr_tail[-300:]})"
            )
        if slot["error"] is not None:
            raise slot["error"]
        return slot["result"] if isinstance(slot["result"], dict) else {}

    def prompt(self, text: str, timeout_sec: float = 120.0) -> dict[str, Any]:
        cleaned = str(text or "")
        if not cleaned.strip():
            raise AcpRpcError("ACP_EMPTY_PROMPT_REFUSED: session/prompt requires non-empty text")
        self._collected_text = []
        self._collected_tools = []
        res = self._send_rpc(
            "session/prompt",
            {"sessionId": self.session_id, "prompt": [{"type": "text", "text": cleaned}]},
            timeout_sec,
        )
        usage = res.get("usage") if isinstance(res.get("usage"), dict) else {}
        cached_tokens = int(usage.get("cachedReadTokens") or usage.get("cacheReadInputTokens") or 0)
        return {
            "stop_reason": str(res.get("stopReason") or "end_turn"),
            "cached_read_tokens": cached_tokens,
            "text_output": "".join(self._collected_text),
            "tool_calls": list(self._collected_tools),
        }

    def close(self) -> int:
        if self._closed:
            return self._proc.returncode if (self._proc and self._proc.returncode is not None) else 0
        if self.session_id and self._proc is not None and self._proc.poll() is None:
            try:
                self._send_rpc("session/close", {"sessionId": self.session_id}, 5.0)
            except Exception as exc:
                sys.stderr.write(f"[acp_client] session/close warning: {type(exc).__name__}: {exc}\n")
        self._closed = True
        self._fail_all_pending(AcpRpcError("ACP_SESSION_CLOSED"))
        rc = 0
        proc = self._proc
        if proc is not None:
            if proc.stdin is not None:
                try:
                    proc.stdin.close()
                except Exception as exc:
                    sys.stderr.write(f"[acp_client] stdin close warning: {type(exc).__name__}: {exc}\n")
            if proc.poll() is None:
                try:
                    proc.terminate()
                    rc = proc.wait(timeout=3.0)
                except Exception as exc:
                    sys.stderr.write(f"[acp_client] terminate fallback kill: {type(exc).__name__}: {exc}\n")
                    try:
                        proc.kill()
                        rc = proc.wait(timeout=3.0)
                    except Exception as kexc:
                        sys.stderr.write(f"[acp_client] kill wait error: {type(kexc).__name__}: {kexc}\n")
                        rc = -1
            else:
                rc = proc.returncode if proc.returncode is not None else 0
        return rc


def run_acp_prompt_session(
    *,
    agy_bin: str,
    prompt: str,
    cwd: str = "",
    model_id: str = "",
    agent_name: str = "",
    add_dirs: tuple[str, ...] | list[str] = (),
    env_overrides: dict[str, str] | None = None,
    allow_permissions: bool = True,
    timeout_sec: float = 120.0,
    init_timeout_sec: float = 20.0,
) -> dict[str, Any]:
    """Run a bounded multi-turn-capable ACP session for one prompt and close cleanly."""
    t0 = time.monotonic()
    sess: AcpClientSession | None = None
    try:
        sess = AcpClientSession(
            agy_bin=agy_bin,
            cwd=cwd,
            model_id=model_id,
            agent_name=agent_name,
            add_dirs=add_dirs,
            env_overrides=env_overrides,
            allow_permissions=allow_permissions,
            init_timeout_sec=min(init_timeout_sec, max(5.0, float(timeout_sec))),
        )
        remaining = max(5.0, float(timeout_sec) - (time.monotonic() - t0))
        turn = sess.prompt(prompt, timeout_sec=remaining)
        session_id = sess.session_id
        stderr_tail = sess.stderr_tail
        sess.close()
        return {
            "ok": True,
            "returncode": 0,
            "session_id": session_id,
            "stdout": turn["text_output"],
            "stderr": stderr_tail,
            "stop_reason": turn["stop_reason"],
            "tool_calls": turn["tool_calls"],
            "cached_read_tokens": turn["cached_read_tokens"],
            "error": "",
        }
    except Exception as exc:
        session_id = sess.session_id if sess else ""
        stderr_tail = sess.stderr_tail if sess else ""
        rc = -1
        if sess is not None:
            rc = sess.close()
        return {
            "ok": False,
            "returncode": rc if rc != 0 else 1,
            "session_id": session_id,
            "stdout": "",
            "stderr": stderr_tail,
            "stop_reason": "",
            "tool_calls": [],
            "cached_read_tokens": 0,
            "error": f"{type(exc).__name__}: {exc}",
        }

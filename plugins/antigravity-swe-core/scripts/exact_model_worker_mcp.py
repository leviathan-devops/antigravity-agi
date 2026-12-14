#!/usr/bin/env python3
"""exact_model_worker_mcp.py — Exact-Model Ticket Worker & Heavy-Tier Hydra Primary Session Launcher (EpochSeal v6.0).

Stdio JSON-RPC 2.0 MCP server exposing two tools:
  1. `exact_model_worker_spawn`:
       - Verifies `ticket_id` exists in `verify_gate.sqlite::model_dispatch_tickets`,
         `state == 'CLAIMED'`, and `verify_ticket_hmac(row) == True` (`cf2:` seal).
       - Blocks `heavy` tier (Carbon) with `HEAVY_TIER_SUBAGENT_BLOCKED_USE_HYDRA_PRIMARY`
         and routes heavy work exclusively to `hydra_primary_session_spawn`.
       - Spawns detached `agy --model <target_model> --effort <target_effort>` child process,
         resolves its real transcript from `~/.gemini/antigravity-cli/brain/<child_id>/.system_generated/logs/transcript.jsonl`,
         verifies `PLANNER_RESPONSE.model == ticket.target_model`, checks `SubagentProgressChecker`
         when `task_id` is provided, and settles the ticket monotonically via `finalize_ticket_launch`
         (`JG-17` rollback `CLAIMED -> PENDING` on launch failure so operator tickets are never burned!).
  2. `hydra_primary_session_spawn`:
       - Exclusive route for `heavy` tier (`gemini-4-carbon-high`) and top-level Hydra primary heads.
       - Launches a named top-level `agy` primary session pre-hydrated with `handover_path` + `goal_prompt`,
         returning verified `PLANNER_RESPONSE.model` and transcript path from `~/.gemini/antigravity-cli/brain/`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from acp_client import run_acp_prompt_session  # noqa: E402
from temporal_ticket_fsm import (  # noqa: E402
    finalize_ticket_launch,
    get_ticket,
    is_heavy_tier_model,
    load_model_tiers,
    normalize_model_id,
    read_latest_planner_model,
    try_lock_claimed_ticket,
    verify_ticket_hmac,
)

CLI_BRAIN_ROOT = Path(
    os.environ.get("AGY_CLI_BRAIN_ROOT", str(Path.home() / ".gemini" / "antigravity-cli" / "brain"))
).expanduser()
DESKTOP_BRAIN_ROOT = Path(
    os.environ.get("AGY_DESKTOP_BRAIN_ROOT", str(Path.home() / ".gemini" / "antigravity" / "brain"))
).expanduser()

UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)


def _snapshot_brain_dirs() -> set[str]:
    dirs: set[str] = set()
    for root in (CLI_BRAIN_ROOT, DESKTOP_BRAIN_ROOT):
        if root.is_dir():
            for child in root.iterdir():
                if child.is_dir():
                    dirs.add(child.name)
    return dirs


def _find_child_transcript(
    before_dirs: set[str],
    stdout_text: str,
    stderr_text: str,
    started_at: float,
    marker: str = "",
    session_id: str = "",
) -> tuple[str, Path | None]:
    """Locate `agy acp` child conversation ID & transcript.jsonl inside ~/.gemini/antigravity-cli/brain/."""
    # 0. Exact ACP session_id match (returned directly by `session/new`)
    sid = (session_id or "").strip()
    if sid:
        for _ in range(10):
            for root in (CLI_BRAIN_ROOT, DESKTOP_BRAIN_ROOT):
                tr = root / sid / ".system_generated" / "logs" / "transcript.jsonl"
                if tr.is_file():
                    return sid, tr
            time.sleep(0.1)

    # 1. Exact prompt-marker match (100% deterministic even with concurrent sibling subagents / sessions!)
    if marker:
        marker_cand: tuple[float, str, Path] | None = None
        for root in (CLI_BRAIN_ROOT, DESKTOP_BRAIN_ROOT):
            if not root.is_dir():
                continue
            for child in root.iterdir():
                if not child.is_dir():
                    continue
                tr = child / ".system_generated" / "logs" / "transcript.jsonl"
                if not tr.is_file():
                    continue
                mtime = tr.stat().st_mtime
                if child.name in before_dirs and mtime < started_at - 2.0:
                    continue
                try:
                    with tr.open("r", encoding="utf-8", errors="replace") as fh:
                        head = fh.read(8192)
                    if marker in head:
                        if marker_cand is None or mtime > marker_cand[0]:
                            marker_cand = (mtime, child.name, tr)
                except Exception as exc:
                    sys.stderr.write(f"[exact_model_worker_mcp] transcript read error {tr}: {exc}\n")
                    continue
        if marker_cand is not None:
            return marker_cand[1], marker_cand[2]

    # 2. Newly created brain directories ONLY (never hijack a pre-existing concurrent session in before_dirs!)
    newest_cand: tuple[float, str, Path] | None = None
    for root in (CLI_BRAIN_ROOT, DESKTOP_BRAIN_ROOT):
        if not root.is_dir():
            continue
        for child in root.iterdir():
            if not child.is_dir() or child.name in before_dirs:
                continue
            tr = child / ".system_generated" / "logs" / "transcript.jsonl"
            if not tr.is_file():
                continue
            mtime = tr.stat().st_mtime
            if newest_cand is None or mtime > newest_cand[0]:
                newest_cand = (mtime, child.name, tr)
    if newest_cand is not None:
        return newest_cand[1], newest_cand[2]

    # 3. Fallback: extract UUID from stdout/stderr
    for match in UUID_RE.findall((stdout_text or "") + "\n" + (stderr_text or "")):
        for root in (CLI_BRAIN_ROOT, DESKTOP_BRAIN_ROOT):
            tr = root / match / ".system_generated" / "logs" / "transcript.jsonl"
            if tr.is_file():
                return match, tr

    return "", None


def _run_subagent_progress_check(conv_id: str, task_id: str, memory_root: str = "") -> dict[str, Any]:
    if not task_id:
        return {"ok": True, "skipped": True}
    cli_candidates = [
        SCRIPTS_DIR.parent / "mimocode-memory-core" / "epoch-memory-cli.ts",
        SCRIPTS_DIR.parent.parent.parent / "mimocode-memory-core" / "epoch-memory-cli.ts",
    ]
    cli_path = next((p for p in cli_candidates if p.is_file()), None)
    if cli_path is None:
        return {"ok": True, "skipped": True, "reason": "cli_not_found"}
    cmd = ["bun", str(cli_path), "check-subagent-progress", "--conv", conv_id, "--task", task_id]
    if memory_root:
        cmd.extend(["--root", memory_root])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        parsed = json.loads(r.stdout.strip() or "{}")
        return parsed if isinstance(parsed, dict) else {"ok": r.returncode == 0}
    except Exception as exc:
        return {"ok": False, "code": "PROGRESS_CHECK_ERROR", "detail": str(exc)}


def exact_model_worker_spawn(
    *,
    ticket_id: str,
    role: str,
    prompt: str,
    caller_conv_id: str = "",
    workspace: str = "",
    task_id: str = "",
    memory_root: str = "",
    timeout_sec: int = 900,
    async_launch: bool = False,
    db_path: Path | None = None,
    agy_bin: str = "agy",
) -> dict[str, Any]:
    """Verify CLAIMED cf2:-HMAC ticket and spawn exact `agy --model <target_model> --effort <effort>` worker."""
    tid = (ticket_id or "").strip()
    if not tid:
        return {"ok": False, "code": "EXACT_MODEL_TICKET_REQUIRED", "detail": "ticket_id is required"}

    row = get_ticket(tid, db_path=db_path)
    if not row:
        return {"ok": False, "code": "EXACT_MODEL_TICKET_REQUIRED", "detail": f"Ticket {tid!r} not found"}
    if not verify_ticket_hmac(row):
        return {"ok": False, "code": "TICKET_TAMPERED", "detail": f"cf2: HMAC verification failed for {tid}"}
    # CAT-A-02: Require non-empty caller_conv_id strictly matching ticket owner session!
    caller_cid = (caller_conv_id or "").strip()
    if not caller_cid or row["conv_id"] != caller_cid:
        return {
            "ok": False,
            "code": "EXACT_MODEL_TICKET_REQUIRED",
            "detail": (
                f"Ticket {tid} requires matching caller_conv_id "
                f"(ticket owner={row['conv_id'][:12]}, caller={caller_cid[:12] or 'missing'})"
            ),
        }
    if row["state"] != "CLAIMED":
        return {
            "ok": False,
            "code": "EXACT_MODEL_TICKET_REQUIRED",
            "detail": f"Ticket {tid} state is {row['state']!r}, expected 'CLAIMED'",
        }

    cleaned_prompt = str(prompt or "").strip()
    if not cleaned_prompt:
        rollback = finalize_ticket_launch(
            tid, "", spawn_ok=False, expire_on_error=True, error_reason="empty_prompt", db_path=db_path
        )
        return {
            "ok": False,
            "code": "EXACT_MODEL_PROMPT_REQUIRED",
            "ticket_id": tid,
            "rollback": rollback,
            "detail": "exact_model_worker_spawn requires a non-empty prompt; stale CLAIMED ticket auto-expired.",
        }

    tiers = load_model_tiers()
    target_model = normalize_model_id(row["target_model"])
    target_effort = str(row.get("target_effort") or "high")

    if is_heavy_tier_model(target_model, tiers):
        finalize_ticket_launch(tid, "", spawn_ok=False, db_path=db_path)
        return {
            "ok": False,
            "code": "HEAVY_TIER_SUBAGENT_BLOCKED_USE_HYDRA_PRIMARY",
            "target_model": target_model,
            "route": "hydra_primary_session_spawn",
            "detail": f"Heavy tier ({target_model}) NEVER runs as a subagent; use hydra_primary_session_spawn.",
        }

    # CAT-A-02: Atomic SQLite CAS CLAIMED -> LAUNCHING prevents concurrent double-spawn!
    locked, lock_row = try_lock_claimed_ticket(tid, allowed_states=("CLAIMED",), db_path=db_path)
    if not locked:
        st_now = (lock_row or {}).get("state", "UNKNOWN")
        return {
            "ok": False,
            "code": "EXACT_MODEL_TICKET_LOCK_BUSY",
            "ticket_id": tid,
            "detail": f"Ticket {tid} could not be atomically locked for launch (state={st_now!r}).",
        }

    before_dirs = _snapshot_brain_dirs()
    started_at = time.time()
    run_id = uuid.uuid4().hex[:10]
    run_marker = f"ticket={tid} | run={run_id}"
    worker_prompt = f"[EXACT_MODEL_WORKER | {run_marker} | role={role}]\n{prompt}"
    cwd = workspace if (workspace and Path(workspace).is_dir()) else os.getcwd()
    resolved_bin = shutil.which(agy_bin) if "/" not in str(agy_bin) else (str(agy_bin) if Path(str(agy_bin)).is_file() else None)
    if not resolved_bin:
        rollback = finalize_ticket_launch(tid, "", spawn_ok=False, db_path=db_path)
        return {
            "ok": False,
            "code": "WORKER_SPAWN_FAILED_ROLLBACK",
            "ticket_id": tid,
            "rollback": rollback,
            "detail": f"Executable not found: {agy_bin}",
        }

    if async_launch:
        log_dir = Path(os.environ.get("AGY_STATE_DIR", str(Path.home() / ".gemini/config/state"))).expanduser() / "exact-workers"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"{run_id}.log"
        result_path = log_dir / f"{run_id}.result.json"
        job_path = log_dir / f"{run_id}.job.json"
        job_payload = {
            "agy_bin": resolved_bin,
            "worker_prompt": worker_prompt,
            "cwd": cwd,
            "log_path": str(log_path),
            "result_path": str(result_path),
            "ticket_id": tid,
            "conv_id": row["conv_id"],
            "task_id": task_id,
            "memory_root": str(memory_root) if memory_root else "",
            "target_model": target_model,
            "target_effort": target_effort,
            "run_id": run_id,
            "run_marker": run_marker,
            "before_dirs": sorted(before_dirs),
            "started_at": started_at,
            "timeout_sec": max(10, int(timeout_sec)),
            "db_path": str(db_path) if db_path else "",
        }
        try:
            tmp_job = job_path.with_suffix(".job.tmp")
            with tmp_job.open("w", encoding="utf-8") as fh:
                fh.write(json.dumps(job_payload, ensure_ascii=False))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_job, job_path)
            settler_proc = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "--settle-async", str(job_path)],
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
        except Exception as exc:
            try:
                job_path.unlink(missing_ok=True)
            except OSError as uexc:
                sys.stderr.write(f"[exact_model_worker_mcp] job_path unlink error: {uexc}\n")
            rollback = finalize_ticket_launch(tid, "", spawn_ok=False, db_path=db_path)
            return {
                "ok": False,
                "code": "WORKER_SPAWN_FAILED_ROLLBACK",
                "ticket_id": tid,
                "rollback": rollback,
                "detail": f"{type(exc).__name__}: {exc}",
            }

        return {
            "ok": True,
            "code": "EXACT_MODEL_WORKER_LAUNCHED_ASYNC",
            "ticket_id": tid,
            "role": role,
            "target_model": target_model,
            "target_effort": target_effort,
            "pid": settler_proc.pid,
            "run_id": run_id,
            "log_path": str(log_path),
            "result_path": str(result_path),
            "non_blocking": True,
        }

    acp_res = run_acp_prompt_session(
        agy_bin=resolved_bin,
        prompt=worker_prompt,
        cwd=cwd,
        model_id=target_model,
        env_overrides={"AGY_DISABLE_HOOKS": "1"},
        timeout_sec=max(10, int(timeout_sec)),
    )
    child_conv_id, transcript_path = _find_child_transcript(
        before_dirs,
        acp_res["stdout"],
        acp_res["stderr"],
        started_at,
        marker=run_marker,
        session_id=acp_res["session_id"],
    )
    verified_model = read_latest_planner_model(transcript_path) if transcript_path else ""
    spawn_ok = bool(acp_res["ok"]) and acp_res["returncode"] == 0

    if not spawn_ok:
        err_txt = str(acp_res.get("error") or acp_res.get("stderr") or "")
        is_acp_err = ("AcpRpcError" in err_txt) or ("ACP_RPC_ERROR" in err_txt) or ("Empty prompt" in err_txt)
        rollback = finalize_ticket_launch(
            tid,
            child_conv_id,
            spawn_ok=False,
            expire_on_error=is_acp_err,
            error_reason=err_txt[:140],
            db_path=db_path,
        )
        return {
            "ok": False,
            "code": "WORKER_ACP_ERROR_EXPIRED" if is_acp_err else "WORKER_NONZERO_EXIT_ROLLBACK",
            "ticket_id": tid,
            "exit_code": acp_res["returncode"],
            "child_conv_id": child_conv_id,
            "verified_model": verified_model,
            "rollback": rollback,
            "stderr": (acp_res["stderr"] or acp_res["error"] or "")[:800],
            "stdout": (acp_res["stdout"] or "")[:800],
        }

    progress_check = _run_subagent_progress_check(row["conv_id"], task_id, memory_root=memory_root)
    model_matches = (normalize_model_id(verified_model) == target_model) if verified_model else False
    # CAT-A-02: Fail closed if transcript model cannot be verified OR contradicts target_model!
    if not verified_model:
        rollback = finalize_ticket_launch(tid, child_conv_id, spawn_ok=False, db_path=db_path)
        return {
            "ok": False,
            "code": "CHILD_MODEL_UNVERIFIED_ROLLBACK",
            "ticket_id": tid,
            "target_model": target_model,
            "verified_model": "",
            "model_matches_target": False,
            "child_conv_id": child_conv_id,
            "rollback": rollback,
            "detail": "Child transcript produced no verifiable PLANNER_RESPONSE.model; rolled back ticket to PENDING.",
        }
    if not model_matches:
        rollback = finalize_ticket_launch(tid, child_conv_id, spawn_ok=False, db_path=db_path)
        return {
            "ok": False,
            "code": "CHILD_MODEL_MISMATCH_ROLLBACK",
            "ticket_id": tid,
            "target_model": target_model,
            "verified_model": verified_model,
            "model_matches_target": False,
            "child_conv_id": child_conv_id,
            "rollback": rollback,
            "detail": f"Child ran on {verified_model!r} instead of authorized {target_model!r}; rolled back ticket to PENDING.",
        }
    settled = finalize_ticket_launch(tid, child_conv_id or f"cli-{int(started_at)}", spawn_ok=True, db_path=db_path)
    return {
        "ok": True,
        "code": "EXACT_MODEL_WORKER_COMPLETED",
        "ticket_id": tid,
        "role": role,
        "target_model": target_model,
        "target_effort": target_effort,
        "verified_model": verified_model,
        "model_matches_target": model_matches,
        "child_conv_id": child_conv_id,
        "transcript_path": str(transcript_path) if transcript_path else "",
        "progress_check": progress_check,
        "ticket_settlement": settled,
        "exit_code": acp_res["returncode"],
        "output_preview": (acp_res["stdout"] or "")[:2000],
    }


def hydra_primary_session_spawn(
    *,
    role: str,
    goal_prompt: str,
    handover_path: str = "",
    target_model: str = "",
    target_effort: str = "high",
    workspace: str = "",
    timeout_sec: int = 900,
    caller_conv_id: str = "",
    ticket_id: str = "",
    pretool_authorized: bool = False,
    db_path: Path | None = None,
    agy_bin: str = "agy",
) -> dict[str, Any]:
    """Exclusive legal route for `heavy` tier (Carbon) & named Hydra primary sessions with auto-hydrated handover."""
    tiers = load_model_tiers()
    resolved_model = normalize_model_id(target_model) or normalize_model_id(tiers["heavy"]["model"])
    resolved_effort = (target_effort or str(tiers["heavy"].get("default_effort", "high"))).strip().lower()
    if "carbon" in resolved_model and resolved_effort == "xhigh":
        resolved_effort = "high"

    # CAT-A-02: Always require EITHER a valid cf2: HMAC ticket OR pretool_authorized=True (zero empty caller_conv_id bypass)!
    tid = (ticket_id or "").strip()
    caller_cid = (caller_conv_id or "").strip()
    locked_ticket = False
    if tid:
        trow = get_ticket(tid, db_path=db_path)
        if not trow or not verify_ticket_hmac(trow):
            return {"ok": False, "code": "TICKET_TAMPERED" if trow else "HYDRA_PRIMARY_AUTH_REQUIRED", "detail": f"Invalid ticket {tid!r}"}
        if not caller_cid or trow["conv_id"] != caller_cid:
            return {"ok": False, "code": "HYDRA_PRIMARY_AUTH_REQUIRED", "detail": "Ticket requires matching caller_conv_id"}
        if trow["state"] not in ("PENDING", "CLAIMED"):
            return {"ok": False, "code": "HYDRA_PRIMARY_AUTH_REQUIRED", "detail": f"Ticket {tid} state is {trow['state']!r}"}
        ok_lock, _ = try_lock_claimed_ticket(tid, allowed_states=("PENDING", "CLAIMED"), db_path=db_path)
        if not ok_lock:
            return {"ok": False, "code": "HYDRA_PRIMARY_TICKET_LOCK_BUSY", "detail": f"Ticket {tid} is already locked/consumed"}
        locked_ticket = True
    elif not pretool_authorized:
        return {
            "ok": False,
            "code": "HYDRA_PRIMARY_AUTH_REQUIRED",
            "detail": (
                f"hydra_primary_session_spawn ({resolved_model}) requires explicit operator authorization "
                "verified by PreToolUse or a valid cf2: HMAC ticket."
            ),
        }

    handover_block = ""
    if handover_path and Path(handover_path).is_file():
        handover_block = Path(handover_path).read_text(encoding="utf-8", errors="replace")[:12_000]

    run_id = uuid.uuid4().hex[:10]
    run_marker = f"model={resolved_model} | run={run_id}"
    composed_prompt = "\n\n".join(
        p
        for p in [
            f"[HYDRA PRIMARY SESSION HEAD | role={role} | tier=heavy | {run_marker}]",
            f"[HYDRATED HANDOVER PACKAGE: {handover_path}]\n{handover_block}" if handover_block else "",
            f"[PINNED GOAL PROMPT]\n{goal_prompt}",
        ]
        if p
    )

    before_dirs = _snapshot_brain_dirs()
    started_at = time.time()
    cwd = workspace if (workspace and Path(workspace).is_dir()) else os.getcwd()
    resolved_bin = shutil.which(agy_bin) if "/" not in str(agy_bin) else (str(agy_bin) if Path(str(agy_bin)).is_file() else None)
    if not resolved_bin:
        if locked_ticket and tid:
            finalize_ticket_launch(tid, "", spawn_ok=False, db_path=db_path)
        return {"ok": False, "code": "HYDRA_PRIMARY_SPAWN_ERROR", "detail": f"Executable not found: {agy_bin}"}

    acp_res = run_acp_prompt_session(
        agy_bin=resolved_bin,
        prompt=composed_prompt,
        cwd=cwd,
        model_id=resolved_model,
        timeout_sec=max(10, int(timeout_sec)),
    )
    child_conv_id, transcript_path = _find_child_transcript(
        before_dirs,
        acp_res["stdout"],
        acp_res["stderr"],
        started_at,
        marker=run_marker,
        session_id=acp_res["session_id"],
    )
    verified_model = read_latest_planner_model(transcript_path) if transcript_path else ""
    ok_run = bool(acp_res["ok"]) and acp_res["returncode"] == 0
    settled = None
    if locked_ticket and tid:
        settled = finalize_ticket_launch(
            tid, child_conv_id or f"hydra-{int(started_at)}", spawn_ok=ok_run, db_path=db_path
        )
    return {
        "ok": ok_run,
        "code": "HYDRA_PRIMARY_SESSION_COMPLETED" if ok_run else "HYDRA_PRIMARY_SESSION_FAILED",
        "role": role,
        "target_model": resolved_model,
        "target_effort": resolved_effort,
        "verified_model": verified_model,
        "session_id": child_conv_id,
        "transcript_path": str(transcript_path) if transcript_path else "",
        "handover_hydrated": bool(handover_block),
        "ticket_settlement": settled,
        "exit_code": acp_res["returncode"],
        "output_preview": (acp_res["stdout"] or acp_res["error"] or "")[:2000],
    }


TOOLS_SCHEMA = [
    {
        "name": "exact_model_worker_spawn",
        "description": (
            "Spawn an authorized non-default exact-model worker (e.g. gemini-4-neon-xhigh) using a CLAIMED, "
            "cf2:-HMAC-sealed causal ticket from verify_gate.sqlite. Blocks heavy tier (Carbon) and routes heavy "
            "work exclusively to hydra_primary_session_spawn. Rolls back CLAIMED -> PENDING on launch failure (JG-17)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string"},
                "role": {"type": "string"},
                "prompt": {"type": "string"},
                "caller_conv_id": {"type": "string"},
                "workspace": {"type": "string"},
                "task_id": {"type": "string"},
                "timeout_sec": {"type": "integer", "default": 900},
                "async_launch": {
                    "type": "boolean",
                    "default": False,
                    "description": "When true, spawn detached in background and return immediately with pid/run_id/log_path without blocking the caller session.",
                },
            },
            "required": ["ticket_id", "role", "prompt"],
        },
    },
    {
        "name": "hydra_primary_session_spawn",
        "description": (
            "Spawn a named top-level Hydra primary session (exclusive route for heavy tier / gemini-4-carbon-high) "
            "auto-hydrated with a compiled handover package and pinned goal prompt."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "role": {"type": "string"},
                "goal_prompt": {"type": "string"},
                "handover_path": {"type": "string"},
                "target_model": {"type": "string"},
                "target_effort": {"type": "string", "default": "high"},
                "workspace": {"type": "string"},
                "ticket_id": {"type": "string"},
                "caller_conv_id": {"type": "string"},
                "timeout_sec": {"type": "integer", "default": 900},
            },
            "required": ["role", "goal_prompt"],
        },
    },
]


def _handle_rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = str(msg.get("method") or "")
    req_id = msg.get("id")
    # JSON-RPC 2.0 notifications carry no `id` (e.g. notifications/initialized, notifications/cancelled,
    # notifications/roots/list_changed) and MUST NEVER receive a response or Go's mcp_manager kills the server!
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
                "serverInfo": {"name": "exact-model-worker", "version": "6.0.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SCHEMA}}
    if method == "tools/call":
        params = msg.get("params") or {}
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        try:
            if tname == "exact_model_worker_spawn":
                out = exact_model_worker_spawn(
                    ticket_id=str(targs.get("ticket_id") or ""),
                    role=str(targs.get("role") or targs.get("Role") or "Worker"),
                    prompt=str(targs.get("prompt") or targs.get("Prompt") or ""),
                    caller_conv_id=str(targs.get("caller_conv_id") or ""),
                    workspace=str(targs.get("workspace") or ""),
                    task_id=str(targs.get("task_id") or ""),
                    timeout_sec=int(targs.get("timeout_sec") or 900),
                    async_launch=bool(targs.get("async_launch", False)),
                )
            elif tname == "hydra_primary_session_spawn":
                out = hydra_primary_session_spawn(
                    role=str(targs.get("role") or "Hydra Primary"),
                    goal_prompt=str(targs.get("goal_prompt") or ""),
                    handover_path=str(targs.get("handover_path") or ""),
                    target_model=str(targs.get("target_model") or ""),
                    target_effort=str(targs.get("target_effort") or "high"),
                    workspace=str(targs.get("workspace") or ""),
                    timeout_sec=int(targs.get("timeout_sec") or 900),
                    caller_conv_id=str(targs.get("caller_conv_id") or ""),
                    ticket_id=str(targs.get("ticket_id") or ""),
                    pretool_authorized=bool(targs.get("pretool_authorized", False)),
                )
            else:
                out = {"ok": False, "code": "UNKNOWN_TOOL", "tool": tname}
        except Exception as exc:
            out = {"ok": False, "code": "MCP_TOOL_EXCEPTION", "detail": f"{type(exc).__name__}: {exc}"}
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(out, indent=2)}],
                "isError": not bool(out.get("ok")),
            },
        }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _run_async_settler(job_path_str: str) -> int:
    """Detached settler subprocess for `async_launch=True`: survives parent MCP stdio EOF, runs the ACP child,
    writes log safely, verifies child model + subagent progress, and atomically settles the ticket."""
    job_path = Path(job_path_str)
    if not job_path.is_file():
        return 1
    try:
        job = json.loads(job_path.read_text(encoding="utf-8"))
    except Exception as exc:
        sys.stderr.write(f"[exact_model_worker_mcp] async settler job read error: {exc}\n")
        return 1

    tid = str(job.get("ticket_id") or "")
    conv_id = str(job.get("conv_id") or "")
    task_id = str(job.get("task_id") or "")
    memory_root = Path(job["memory_root"]) if job.get("memory_root") else None
    db_path = Path(job["db_path"]) if job.get("db_path") else None
    target_model = str(job.get("target_model") or "")
    run_id = str(job.get("run_id") or "")
    run_marker = str(job.get("run_marker") or "")
    before_dirs = set(job.get("before_dirs") or [])
    started_at = float(job.get("started_at") or time.time())
    timeout_sec = max(10, int(job.get("timeout_sec") or 900))
    agy_bin = str(job.get("agy_bin") or "agy")
    worker_prompt = str(job.get("worker_prompt") or "")
    cwd = str(job.get("cwd") or os.getcwd())
    log_path = Path(str(job.get("log_path") or ""))
    result_path = Path(str(job.get("result_path") or ""))

    acp_res = (
        {
            "ok": False,
            "returncode": 1,
            "session_id": "",
            "stdout": "",
            "stderr": "",
            "error": "AcpRpcError: ACP_EMPTY_PROMPT_REFUSED: empty worker_prompt in job file",
        }
        if not worker_prompt.strip()
        else run_acp_prompt_session(
            agy_bin=agy_bin,
            prompt=worker_prompt,
            cwd=cwd,
            model_id=target_model,
            env_overrides={"AGY_DISABLE_HOOKS": "1"},
            timeout_sec=timeout_sec,
        )
    )
    rc = int(acp_res["returncode"])
    spawn_err = str(acp_res["error"] or "")
    log_txt = (acp_res["stdout"] or "") + ("\n[STDERR]\n" + acp_res["stderr"] if acp_res["stderr"] else "")
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(log_txt or spawn_err, encoding="utf-8")
    except Exception as exc:
        sys.stderr.write(f"[exact_model_worker_mcp] async settler log write error: {exc}\n")

    c_id, tr_p = _find_child_transcript(
        before_dirs,
        acp_res["stdout"],
        acp_res["stderr"],
        started_at,
        marker=run_marker,
        session_id=acp_res["session_id"],
    )
    v_mod = read_latest_planner_model(tr_p) if tr_p else ""
    progress_check = _run_subagent_progress_check(conv_id, task_id, memory_root=str(memory_root or "")) if rc == 0 else None
    model_matches = bool(v_mod) and (normalize_model_id(v_mod) == target_model)
    ok_fin = bool(acp_res["ok"]) and (rc == 0) and model_matches
    is_acp_err = (not ok_fin) and (
        ("AcpRpcError" in spawn_err) or ("ACP_RPC_ERROR" in spawn_err) or ("Empty prompt" in spawn_err)
    )
    settlement: dict[str, Any] = {}
    try:
        if db_path is None or db_path.parent.exists():
            settlement = finalize_ticket_launch(
                tid,
                c_id or f"async-{run_id}",
                spawn_ok=ok_fin,
                expire_on_error=is_acp_err,
                error_reason=spawn_err[:140],
                db_path=db_path,
            )
    except Exception as exc:
        settlement = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    try:
        if result_path.parent.exists():
            result_path.write_text(
                json.dumps(
                    {
                        "ok": ok_fin,
                        "ticket_id": tid,
                        "run_id": run_id,
                        "exit_code": rc,
                        "child_conv_id": c_id,
                        "verified_model": v_mod,
                        "model_matches_target": model_matches,
                        "progress_check": progress_check,
                        "settlement": settlement,
                        "error": spawn_err,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
    except Exception as exc:
        sys.stderr.write(f"[exact_model_worker_mcp] async settler result write error: {exc}\n")
    try:
        job_path.unlink(missing_ok=True)
    except OSError as exc:
        sys.stderr.write(f"[exact_model_worker_mcp] async settler job unlink error: {exc}\n")
    return 0 if ok_fin else 1


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--settle-async":
        return _run_async_settler(sys.argv[2])
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as exc:
            sys.stderr.write(f"[exact_model_worker_mcp] malformed JSON-RPC stdin: {exc}\n")
            continue
        resp = _handle_rpc(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

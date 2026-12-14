#!/usr/bin/env python3
"""verify_gate.py — SpaceX-Grade Mechanical Engineering Guardrails for Antigravity.

Empirically derived from the 298-file durable-data-structures failure corpus
(silent=119, theatrical=92, phantom=70, stub=68, unwired=35, GR-2 run-question).

Enforces 3 surgical, context-aware, zero-neutering mechanical chokepoints:
  1. PreToolUse (invoke_subagent|swarm): auto-stamps the E2E Ownership + GR-2
     Run-Question + Vision-in-the-Loop contract onto coding worker briefs
     (skips read-only research/browser/image-generator subagents).
  2. PostToolUse (write_file|edit_file|run_command|read_file|view_file|call_mcp_tool):
     tracks per-conversation dirty code files, dirty UI/visual files, hard stub
     signatures (NotImplementedError / TODO: implement / unimplemented!()), real
     live execution (distinguished from syntax-only checks like tsc/py_compile),
     and real PNG/image inspection via read_file AFTER the last UI edit.
  3. Stop (NO_TOOL_CALL): returns {"decision": "continue", "reason": "..."}
     ONLY when executable code or UI files were modified without clearing:
       - Zero hard stubs in dirty code files
       - GR-2 live execution after last code edit (not just syntax check)
       - Vision-in-the-Loop PNG read after last UI/visual edit
     Read-only chats, research, planning, and doc-only edits pass with ZERO friction.
     Bounded to MAX_BOUNCES=2 per edit timestamp so no agent can infinite-loop.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shlex
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lasme_systemone_hook_enforcement_kernel as hook_adapter  # noqa: E402
from actor_store import log_hook_error  # noqa: E402
from role_gate import extract_clean_user_requests, resolve_transcript_path  # noqa: E402

JEV_SYSTEMONE_URL = os.environ.get("AGY_SYSTEMONE_URL") or os.environ.get("AGY_JEV_URL", "http://127.0.0.1:8090/v1/systemone")
GR4_MIN_PROB = float(os.environ.get("AGY_GR4_MIN_PROB", "0.45"))

# Known installed upstream tools that ship their own native UI/runtime.
# Writing custom lookalike wrapper UIs for these without upstream inspection & explicit override is FORBIDDEN.
UPSTREAM_UI_REGISTRY: dict[str, dict[str, Any]] = {
    "tencentdb": {
        "repo_roots": ["/home/leviathan/TencentDB-Agent-Memory"],
        "native_ui": "/home/leviathan/TencentDB-Agent-Memory/MemoryPanel (Hono :8125 + React/Sigma/Graphology)",
    },
    "ars-umbris": {
        "repo_roots": ["/home/leviathan/arsumbris", "/home/leviathan/arsumbris-official"],
        "native_ui": "/home/leviathan/arsumbris/au-host (Electron-Vite React 19 + 36 native projections)",
    },
    "arsumbris": {
        "repo_roots": ["/home/leviathan/arsumbris", "/home/leviathan/arsumbris-official"],
        "native_ui": "/home/leviathan/arsumbris/au-host (Electron-Vite React 19 + 36 native projections)",
    },
    "pinebox": {
        "repo_roots": ["/home/leviathan/JARVIS_WORKSPACE/Shared_Workspace/PINEBOX"],
        "native_ui": "/home/leviathan/JARVIS_WORKSPACE/Shared_Workspace/PINEBOX (Pinebox IDE + Backtest Room)",
    },
    "plutus": {
        "repo_roots": ["/home/leviathan/JARVIS_WORKSPACE/Shared_Workspace/PLUTUS"],
        "native_ui": "/home/leviathan/JARVIS_WORKSPACE/Shared_Workspace/PLUTUS (Plutus Trading Dashboard)",
    },
}

STATE_DB = Path(
    os.environ.get(
        "AGY_VERIFY_GATE_DB",
        str(Path.home() / ".gemini/config/state/verify_gate.sqlite"),
    )
)
MAX_BOUNCES = 2

CODE_EXTS = {
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".py", ".rs", ".go", ".sh", ".bash", ".sql", ".c", ".cpp", ".h", ".java",
}
UI_EXTS = {".tsx", ".jsx", ".html", ".htm", ".css", ".scss", ".svelte", ".vue", ".svg"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

# Read-only subagent types that should NOT get coding contract stamped
READONLY_SUBAGENT_TYPES = {"research", "browser", "image-generator", "egm-comprehension", "egm-style", "egm-structural"}

CONTRACT_MARKER = "[AGY-FLIGHT-READINESS-CONTRACT]"
FLIGHT_CONTRACT = (
    "\n\n"
    "[AGY-FLIGHT-READINESS-CONTRACT]\n"
    "You own the FULL end-to-end engineering loop before returning:\n"
    "1. ZERO STUBS: Never leave NotImplementedError, TODO:implement, or placeholder returns.\n"
    "2. GR-2 RUN QUESTION: Syntax checks (tsc/py_compile/node --check) and mocked unit tests are NOT proof. "
    "Wire your code into the real entrypoint, RUN the live artifact, test adversarial/failure paths + happy path, "
    "and include verbatim command outputs and exit codes.\n"
    "3. VISION-IN-THE-LOOP: If you edit UI, HTML/CSS/TSX, charts, or rendered diagrams, boot/render the live output, "
    "capture a PNG screenshot, OPEN IT YOURSELF via read_file, inspect the pixels for overlap/clipping/contrast/errors, "
    "and fix defects natively before handoff.\n"
    "4. REPORT: Name exact artifacts, commands run, exit codes, and any hard blocker honestly as NOT RUN."
)


def _db() -> sqlite3.Connection:
    STATE_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(STATE_DB), timeout=3.0)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=3000")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS conv_gate (
            conv_id TEXT PRIMARY KEY,
            code_files TEXT NOT NULL DEFAULT '[]',
            ui_files TEXT NOT NULL DEFAULT '[]',
            last_code_edit_ts REAL NOT NULL DEFAULT 0,
            last_ui_edit_ts REAL NOT NULL DEFAULT 0,
            last_live_run_ts REAL NOT NULL DEFAULT 0,
            last_live_cmd TEXT NOT NULL DEFAULT '',
            last_visual_ts REAL NOT NULL DEFAULT 0,
            last_visual_path TEXT NOT NULL DEFAULT '',
            last_ripwire_ts REAL NOT NULL DEFAULT 0,
            bounce_edit_ts REAL NOT NULL DEFAULT 0,
            bounce_count INTEGER NOT NULL DEFAULT 0,
            tdai_fact_writes INTEGER NOT NULL DEFAULT 0,
            updated_at REAL NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS gate_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            event TEXT NOT NULL,
            detail TEXT NOT NULL,
            ts REAL NOT NULL
        );
        """
    )
    # Safe migration if existing DB lacks newer columns
    cols = {r[1] for r in con.execute("PRAGMA table_info(conv_gate)").fetchall()}
    if "tdai_fact_writes" not in cols:
        con.execute("ALTER TABLE conv_gate ADD COLUMN tdai_fact_writes INTEGER NOT NULL DEFAULT 0")
    if "read_paths" not in cols:
        con.execute("ALTER TABLE conv_gate ADD COLUMN read_paths TEXT NOT NULL DEFAULT '[]'")
    if "file_edit_ts" not in cols:
        con.execute("ALTER TABLE conv_gate ADD COLUMN file_edit_ts TEXT NOT NULL DEFAULT '{}'")
    con.commit()
    return con


def _get_row(con: sqlite3.Connection, conv_id: str) -> dict[str, Any]:
    row = con.execute(
        """
        SELECT code_files, ui_files, last_code_edit_ts, last_ui_edit_ts,
               last_live_run_ts, last_live_cmd, last_visual_ts, last_visual_path,
               last_ripwire_ts, bounce_edit_ts, bounce_count, read_paths, file_edit_ts
        FROM conv_gate WHERE conv_id = ?
        """,
        (conv_id,),
    ).fetchone()
    if not row:
        return {
            "code_files": [],
            "ui_files": [],
            "last_code_edit_ts": 0.0,
            "last_ui_edit_ts": 0.0,
            "last_live_run_ts": 0.0,
            "last_live_cmd": "",
            "last_visual_ts": 0.0,
            "last_visual_path": "",
            "last_ripwire_ts": 0.0,
            "bounce_edit_ts": 0.0,
            "bounce_count": 0,
            "read_paths": [],
            "file_edit_ts": {},
        }
    return {
        "code_files": json.loads(row[0] or "[]"),
        "ui_files": json.loads(row[1] or "[]"),
        "last_code_edit_ts": float(row[2]),
        "last_ui_edit_ts": float(row[3]),
        "last_live_run_ts": float(row[4]),
        "last_live_cmd": str(row[5] or ""),
        "last_visual_ts": float(row[6]),
        "last_visual_path": str(row[7] or ""),
        "last_ripwire_ts": float(row[8]),
        "bounce_edit_ts": float(row[9]),
        "bounce_count": int(row[10]),
        "read_paths": json.loads(row[11] or "[]"),
        "file_edit_ts": json.loads(row[12] or "{}"),
    }


def _save_row(con: sqlite3.Connection, conv_id: str, st: dict[str, Any]) -> None:
    now = time.time()
    fmap = st.get("file_edit_ts") or {}
    if len(fmap) > 40:
        fmap = dict(sorted(fmap.items(), key=lambda kv: float(kv[1]))[-40:])
    con.execute(
        """
        INSERT INTO conv_gate (
            conv_id, code_files, ui_files, last_code_edit_ts, last_ui_edit_ts,
            last_live_run_ts, last_live_cmd, last_visual_ts, last_visual_path,
            last_ripwire_ts, bounce_edit_ts, bounce_count, read_paths, file_edit_ts, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(conv_id) DO UPDATE SET
            code_files=excluded.code_files,
            ui_files=excluded.ui_files,
            last_code_edit_ts=excluded.last_code_edit_ts,
            last_ui_edit_ts=excluded.last_ui_edit_ts,
            last_live_run_ts=excluded.last_live_run_ts,
            last_live_cmd=excluded.last_live_cmd,
            last_visual_ts=excluded.last_visual_ts,
            last_visual_path=excluded.last_visual_path,
            last_ripwire_ts=excluded.last_ripwire_ts,
            bounce_edit_ts=excluded.bounce_edit_ts,
            bounce_count=excluded.bounce_count,
            read_paths=excluded.read_paths,
            file_edit_ts=excluded.file_edit_ts,
            updated_at=excluded.updated_at
        """,
        (
            conv_id,
            json.dumps(st["code_files"][-25:]),
            json.dumps(st["ui_files"][-25:]),
            st["last_code_edit_ts"],
            st["last_ui_edit_ts"],
            st["last_live_run_ts"],
            st["last_live_cmd"][:240],
            st["last_visual_ts"],
            st["last_visual_path"][:240],
            st["last_ripwire_ts"],
            st["bounce_edit_ts"],
            st["bounce_count"],
            json.dumps(st.get("read_paths", [])[-120:]),
            json.dumps(fmap),
            now,
        ),
    )
    con.commit()


def _log_event(con: sqlite3.Connection, conv_id: str, event: str, detail: str) -> None:
    now = time.time()
    con.execute(
        "INSERT INTO gate_events(conv_id, event, detail, ts) VALUES (?, ?, ?, ?)",
        (conv_id, event, detail[:500], now),
    )
    # Anti-bloat bounds: keep newest 1000 gate_events and prune conv_gate older than 30 days
    con.execute(
        "DELETE FROM gate_events WHERE id NOT IN (SELECT id FROM gate_events ORDER BY id DESC LIMIT 1000)"
    )
    con.execute("DELETE FROM conv_gate WHERE updated_at > 0 AND updated_at < ?", (now - 30 * 86400,))
    con.commit()


def _classify_path(path_str: str) -> tuple[bool, bool]:
    """Return (is_code, is_ui_visual) via LASME UI_VISUAL_ARTIFACT classifier."""
    return hook_adapter.classify_path_lasme(path_str)


def _is_live_exec_command(cmd: str) -> bool:
    """True if command executes real code/runtime/probes via LASME NON_LIVE_EXEC_CMD + :8090."""
    return hook_adapter.is_live_exec_lasme(cmd)


def scan_stubs_on_disk(paths: list[str], conv_id: str = "") -> list[str]:
    """Re-scan dirty code files via L0 AST stripper + L1 CODE_STUB_EVASION + L2 batched :8090."""
    return hook_adapter.scan_stubs_lasme(paths, conv_id=conv_id)


# ── GATE 1B: PreToolUse Memory Guard (WARHEAD 8 Bounded Subagent Autonomy) ──
SUBAGENT_MAX_TDAI_FACTS = 3
SUBAGENT_MAX_FACT_CHARS = 1800
PRIMARY_MAX_FACT_RAW_DUMP_CHARS = 4000
SANCTIONED_THREAD_ADD_VERBS = {
    "threads_persist_durable_facts",
    "threads_append",
    "threads_micro_append",
}
THREAD_WRITE_TOOLS = SANCTIONED_THREAD_ADD_VERBS | {
    "threads_open",
    "threads_close",
    "threads_merge",
    "threads_pin",
    "threads_unpin",
    "threads_sync_and_mirror",
}
THREAD_READ_TOOLS = {
    "threads_get_durable_facts",
    "threads_micro_read",
    "threads_read",
    "threads_discover",
}
_PROTECTED_THREADS_PATH_MARKERS = (
    "/antigravity/threads/",
    "/shared_workspace/threads/",
    "/.omp/threads/",
)
_THREADS_CLI_WRITE_SUBCMDS_RE = re.compile(
    r"\b(?:agy-threads|antigravity_threads\.py)\b[^\n|;&]*\b(?:persist-durable-facts|micro-append|append|open|close|pin|unpin|bootstrap-cutover)\b",
    re.IGNORECASE,
)
_THREADS_RAW_MUTATION_RE = re.compile(
    r"(?:(?:>|>>|\btee\b|\bcp\b|\bmv\b|\brm\b|\bsed\s+-i|\btruncate\b|\bpython3?\b|\bnode\b|\bbun\b|\bperl\b|\bruby\b|\bdd\b|\bbase64\b|\beval\b)[^\n|;&]*(?:/Antigravity/threads/|/Shared_Workspace/THREADS/|/\.omp/threads/|threads/store\.sqlite)|"
    r"\bsqlite3\b[^\n]*(?:store\.sqlite)[^\n]*\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|CREATE)\b|"
    r"(?:\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|CREATE)\b[^\n]*\|[^\n]*\bsqlite3\b[^\n]*store\.sqlite))",
    re.IGNORECASE,
)
_RAW_9229_CDP_MUTATION_RE = re.compile(
    r"(?:127\.0\.0\.1:9229|localhost:9229|ANTIGRAVITY_CDP_PORT)[\s\S]{0,600}(?:Page\.navigate|Input\.dispatch|Input\.insertText|\.click\s*\(|Runtime\.evaluate[\s\S]{0,200}\.click)",
    re.IGNORECASE,
)


def _extract_shell_cmds(tool_name: str, args: dict[str, Any]) -> list[str]:
    """A8 fix: extract shell commands from run_command, mcp_agy-fast_fast_run_checks, and apply_edits.verify."""
    tn = (tool_name or "").lower()
    if tn == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").lower()
        sub = str(args.get("ToolName") or "").lower()
        margs = args.get("Arguments") or {}
        if isinstance(margs, str):
            try:
                margs = json.loads(margs)
            except Exception:
                margs = {}
        if srv == "agy-fast_fast" and sub in ("run_checks", "apply_edits") and isinstance(margs, dict):
            tn, args = f"mcp_agy-fast_fast_{sub}", margs
    if tn == "run_command":
        c = str(args.get("CommandLine") or args.get("command") or "")
        return [c] if c else []
    if tn == "mcp_agy-fast_fast_run_checks":
        cmds = args.get("commands") or []
        return [str(x.get("command") or "") for x in cmds if isinstance(x, dict) and x.get("command")]
    if tn == "mcp_agy-fast_fast_apply_edits" and args.get("verify"):
        return [str(args.get("verify") or "")]
    return []


def guard_foreground_cdp_hijack(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Block raw run_command / fast_run_checks CDP scripts from mutating the operator's shared Antigravity Electron window (:9229)."""
    tool_call = payload.get("toolCall") or {}
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return None
    for cmd in _extract_shell_cmds(str(tool_call.get("name") or ""), args):
        if _RAW_9229_CDP_MUTATION_RE.search(cmd) and "--headless" not in cmd:
            return {
                "decision": "deny",
                "reason": (
                    "FOREGROUND_CDP_HIJACK_REFUSED: Direct mutating CDP calls against Antigravity's shared foreground window (:9229) "
                    "hijack the operator's primary display and active session. Use isolated surfaces (`antigravity_ui` shadow viewport, "
                    "`agent-computer`, isolated `--headless` Chromium, or non-UI config/API paths) instead."
                ),
            }
    return None


def guard_threads_direct_write_bypass(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Hard mechanical wall: Threads may ONLY be written via sanctioned threads-manager MCP verbs
    (`threads_persist_durable_facts`, `threads_append`, `threads_micro_append`).
    Blocks direct file writes, SQLite mutations, and write-mode CLI bypasses."""
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "").lower()
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return None

    # 1. Block direct file writes/edits into Threads stores or mirrors (A7: unwrap call_mcp_tool + normpath)
    eff_tn, eff_args = tool_name, args
    if eff_tn == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").lower()
        sub = str(args.get("ToolName") or "").lower()
        margs = args.get("Arguments") or {}
        if isinstance(margs, str):
            try:
                margs = json.loads(margs)
            except Exception:
                margs = {}
        if srv == "agy-fast_fast" and sub == "apply_edits" and isinstance(margs, dict):
            eff_tn, eff_args = "mcp_agy-fast_fast_apply_edits", margs
    if eff_tn in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content", "mcp_agy-fast_fast_apply_edits"):
        for path_str, _ in _extract_write_targets(eff_tn, eff_args):
            low_p = os.path.normpath(path_str.replace("\\", "/")).replace("\\", "/").lower()
            if any(m in low_p for m in _PROTECTED_THREADS_PATH_MARKERS):
                return {
                    "decision": "deny",
                    "reason": (
                        f"THREADS_BYPASS_WRITE_REFUSED: Direct file mutation of '{path_str}' is forbidden. "
                        "Threads may ONLY be written through the sanctioned `threads-manager` MCP verbs "
                        "(`threads_persist_durable_facts`, `threads_append`, `threads_micro_append`) when explicitly authorized by the operator."
                    ),
                }

    # 2. Block shell/CLI/SQLite write bypasses targeting Threads stores or mirrors (run_command + fast_run_checks)
    for cmd in _extract_shell_cmds(tool_name, args):
        if _THREADS_CLI_WRITE_SUBCMDS_RE.search(cmd) or _THREADS_RAW_MUTATION_RE.search(cmd):
            return {
                "decision": "deny",
                "reason": (
                    "THREADS_BYPASS_WRITE_REFUSED: Direct CLI/shell/SQLite mutation of Threads is forbidden. "
                    "Use ONLY the sanctioned `threads-manager` MCP verbs (`threads_persist_durable_facts`, `threads_append`, `threads_micro_append`) "
                    "so the user-gate and one-way Threads->TencentDB sync are always enforced."
                ),
            }

    return None



# ── GATE 1D: Layer 2 Git Anti-Bypass & Hook-Tamper Wall (Scoped to Gated Repos) ──
_GIT_BYPASS_ENV_RE = re.compile(
    r"\b(?:GIT_HOOKS_PATH|GIT_CONFIG_PARAMETERS|GIT_CONFIG_COUNT|GIT_CONFIG_KEY_\d+|GIT_CONFIG_VALUE_\d+|HUSKY|LEFTHOOK|SKIP_HOOKS|PLUTUS_REVIEW_SKIP)\s*=",
    re.IGNORECASE,
)
_GIT_TAMPER_PATH_RE = re.compile(
    r"(?:^|[\s/'\"=])(?:\.githooks(?:/|$|[\s'\"])|\.git/hooks(?:/|$|[\s'\"])|\.git/config(?:$|[\s'\"]))",
    re.IGNORECASE,
)
_SHELL_MUTATORS = {
    "rm", "mv", "cp", "chmod", "chown", "truncate", "unlink", "ln", "tee", "install",
    "python", "python3", "node", "perl", "ruby", "ed", "ex",
}
_COMMIT_VALUE_FLAGS = {
    "-m", "--message", "-F", "--file", "-C", "--reuse-message", "-c", "--reedit-message",
    "--author", "--date", "--cleanup", "--fixup", "--squash", "-u", "--untracked-files",
    "--trailer", "--pathspec-from-file", "-t", "--template", "--amend-message",
}
_BASE64_B64_TOKEN_RE = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")
_OBFUSCATION_RUNNERS = {"eval", "bash", "sh", "zsh", "dash", "python", "python3", "node"}
_SHELL_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\||\n)\s*")


def _find_gated_git_repo(path_str: str) -> Path | None:
    """Walk up parents from path_str to find a repo carrying `.githooks/review_commit_hydrogen_high.py`.

    BUG-07 Fix: Immediately skip virtual kernel filesystems (`/proc`, `/sys`, `/dev`) and catch
    `PermissionError`/`OSError` when probing `.git` so PreToolUse never crashes on `/proc/<pid>/fd`.
    """
    if not path_str:
        return None
    raw_s = str(path_str).strip()
    if raw_s.startswith(("/proc/", "/sys/", "/dev/")) or raw_s in ("/proc", "/sys", "/dev"):
        return None
    try:
        p = Path(raw_s).expanduser()
        if not p.is_absolute():
            p = (Path.cwd() / p)
        cur = p.resolve() if p.exists() else p.absolute()
        if str(cur).startswith(("/proc/", "/sys/", "/dev/")) or str(cur) in ("/proc", "/sys", "/dev"):
            return None
        if cur.is_file():
            cur = cur.parent
    except (PermissionError, OSError):
        return None
    except Exception as _exc:
        sys.stderr.write(f"[verify_gate] _find_gated_git_repo: {type(_exc).__name__}: {_exc}\n")
        return None
    home = Path.home().resolve()
    for _ in range(10):
        try:
            if (cur / ".git").exists() and (
                (cur / ".githooks" / "review_commit_hydrogen_high.py").is_file()
                or (cur / ".githooks" / ".plutus-gated").exists()
            ):
                return cur
        except (PermissionError, OSError):
            return None
        if cur == cur.parent or cur == home:
            break
        cur = cur.parent
    return None


def _safe_split_shell_segments(cmd: str) -> list[str]:
    """Split shell command into logical segments on &&, ||, ;, |, newline while respecting quotes."""
    segs: list[str] = []
    buf: list[str] = []
    in_s = False
    in_d = False
    esc = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if esc:
            buf.append(ch)
            esc = False
            i += 1
            continue
        if ch == "\\" and not in_s:
            buf.append(ch)
            esc = True
            i += 1
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
            buf.append(ch)
            i += 1
            continue
        if ch == '"' and not in_s:
            in_d = not in_d
            buf.append(ch)
            i += 1
            continue
        if not in_s and not in_d:
            if cmd[i : i + 2] in ("&&", "||"):
                if "".join(buf).strip():
                    segs.append("".join(buf).strip())
                buf = []
                i += 2
                continue
            if ch in (";", "|", "\n"):
                if "".join(buf).strip():
                    segs.append("".join(buf).strip())
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    if "".join(buf).strip():
        segs.append("".join(buf).strip())
    return segs


def _safe_shlex_tokens(seg: str) -> list[str]:
    try:
        return shlex.split(seg, posix=True)
    except ValueError:
        return seg.split()


def _decode_embedded_base64(text: str) -> str:
    """Decode any base64 literals when base64 decoding appears in the command."""
    if "base64" not in text.lower():
        return ""
    decoded_parts: list[str] = []
    for tok in _BASE64_B64_TOKEN_RE.findall(text):
        try:
            raw = base64.b64decode(tok, validate=True).decode("utf-8", errors="ignore")
            if raw and any(c.isalpha() for c in raw):
                decoded_parts.append(raw)
        except Exception as _exc:
            sys.stderr.write(f"[verify_gate] _decode_embedded_base64: {type(_exc).__name__}: {_exc}\n")
            continue
    return "\n".join(decoded_parts)


def _log_git_guard(conv_id: str, event: str, detail: str) -> None:
    if not conv_id:
        conv_id = "unknown"
    try:
        con = _db()
        try:
            _log_event(con, conv_id, event, detail)
        finally:
            con.close()
    except Exception as _exc:
        sys.stderr.write(f"[verify_gate] _log_git_guard: {type(_exc).__name__}: {_exc}\n")


def _extract_command_candidate_dirs(cmd: str, payload: dict[str, Any]) -> list[str]:
    dirs: list[str] = []
    for key in ("workspaceRoot", "cwd"):
        val = str(payload.get(key) or "").strip()
        if val:
            dirs.append(val)
    dirs.append(os.getcwd())
    for m in re.finditer(r"(?:\bcd\s+|git\s+-C\s+|--repo(?:=|\s+))(['\"]?)([^'\"\s;&|]+)\1", cmd):
        dirs.append(m.group(2))
    for m in re.finditer(r"/(?:[A-Za-z0-9._-]+/)+[A-Za-z0-9._-]*", cmd):
        dirs.append(m.group(0))
    return dirs


def _unwrap_agy_fast_tool(tool_name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """NEW-04: Unwrap lazy call_mcp_tool(ServerName='agy-fast_fast') into canonical mcp_agy-fast_fast_* name + dict args."""
    tn = (tool_name or "").lower()
    if tn == "call_mcp_tool" and isinstance(args, dict):
        srv = str(args.get("ServerName") or "").strip().lower()
        sub = str(args.get("ToolName") or "").strip().lower()
        margs = args.get("Arguments")
        if isinstance(margs, str):
            try:
                margs = json.loads(margs)
            except Exception:
                margs = {}
        if srv == "agy-fast_fast" and sub and isinstance(margs, dict):
            return f"mcp_agy-fast_fast_{sub}", margs
    return tn, args


def guard_git_hook_bypass(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Layer 2 Mechanical Anti-Bypass & Hook-Tamper Wall strictly scoped to Hydrogen-High gated repos.

    Zero friction on non-gated repos and on legitimate commits/reads inside gated repos.
    Refuses:
      - GIT_HOOK_TAMPER_REFUSED: mutating `.githooks/*`, `.git/hooks/*`, or `.git/config` in a gated repo
      - GIT_HOOK_BYPASS_REFUSED: `--no-verify`, `-n` (on commit), `--no-ver*`, `-c core.hooksPath=...`,
        `-c alias.*=...`, `git config core.hooksPath <val>` / `--unset`, `GIT_HOOKS_PATH=...` /
        `GIT_CONFIG_PARAMETERS=...` / `GIT_CONFIG_COUNT=...`, `git commit-tree` / `update-ref`,
        or obfuscated (`base64`/`eval`/`bash -c`/`python3 -c`) hook bypasses targeting a gated repo.
    """
    tool_call = payload.get("toolCall") or {}
    raw_tn = str(tool_call.get("name") or "").lower()
    raw_args = tool_call.get("args") or {}
    if not isinstance(raw_args, dict):
        return None
    tool_name, args = _unwrap_agy_fast_tool(raw_tn, raw_args)
    conv_id = str(payload.get("conversationId") or "").strip()

    # 1. File-write/edit tamper protection for gated repos
    if tool_name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content", "mcp_agy-fast_fast_apply_edits"):
        for path_str, _ in _extract_write_targets(tool_name, args):
            repo = _find_gated_git_repo(path_str)
            if repo is None:
                continue
            try:
                rel = Path(path_str).expanduser().absolute().relative_to(repo.resolve()).as_posix()
            except Exception:
                rel = path_str.replace("\\", "/")
            low_rel = rel.lower()
            if (
                low_rel == ".git/config"
                or low_rel.startswith(".githooks/")
                or low_rel.startswith(".git/hooks/")
            ):
                reason = (
                    f"GIT_HOOK_TAMPER_REFUSED: Direct agent mutation of '{rel}' inside gated repo "
                    f"'{repo.name}' is forbidden. `.githooks/*` and `.git/config` are immutable "
                    "commit-gate boundaries."
                )
                _log_git_guard(conv_id, "git_guard_deny", f"GIT_HOOK_TAMPER_REFUSED:{repo.name}:{rel}")
                return {"decision": "deny", "reason": reason}
        if not args.get("verify"):
            return None

    cmds_list = _extract_shell_cmds(tool_name, args)
    if not cmds_list:
        return None
    cmd = "\n".join(cmds_list)
    if not cmd.strip():
        return None

    decoded_b64 = _decode_embedded_base64(cmd)
    full_inspect = f"{cmd}\n{decoded_b64}" if decoded_b64 else cmd

    candidate_dirs = _extract_command_candidate_dirs(full_inspect, payload)
    gated_repos: list[Path] = []
    seen_roots: set[str] = set()
    for d in candidate_dirs:
        r = _find_gated_git_repo(d)
        if r is not None and str(r) not in seen_roots:
            seen_roots.add(str(r))
            gated_repos.append(r)

    if not gated_repos:
        return None

    # Track active cwd across `cd <dir>` segments so `cd /other/non-gated && git commit --no-verify` stays allowed!
    active_cwd = str(payload.get("cwd") or payload.get("workspaceRoot") or os.getcwd())
    segments = _safe_split_shell_segments(cmd)
    if decoded_b64:
        segments.extend(_safe_split_shell_segments(decoded_b64))

    def _deny(code: str, detail: str, repo_name: str) -> dict[str, Any]:
        _log_git_guard(conv_id, "git_guard_deny", f"{code}:{repo_name}:{detail}")
        return {"decision": "deny", "reason": f"{code}: {detail}"}

    for seg in segments:
        toks = _safe_shlex_tokens(seg)
        if not toks:
            continue

        # Update tracked cwd on `cd <path>`
        if toks[0] == "cd" and len(toks) >= 2:
            target = Path(toks[1]).expanduser()
            active_cwd = str(target if target.is_absolute() else (Path(active_cwd) / target))
            continue

        # Check shell tampering of .githooks / .git/hooks / .git/config inside gated repos
        if _GIT_TAMPER_PATH_RE.search(seg):
            has_redirect = bool(re.search(r"(?:^|\s)\d?>>?\s*\S*(?:\.githooks|\.git/hooks|\.git/config)", seg))
            cmd_head = Path(toks[0]).name.lower()
            is_sed_inplace = cmd_head == "sed" and any(t == "-i" or t.startswith("-i") for t in toks[1:])
            is_mutator = has_redirect or is_sed_inplace or (cmd_head in _SHELL_MUTATORS)
            if is_mutator:
                # Verify the targeted path resolves to a gated repo (or active_cwd is gated)
                target_repo = None
                for t in toks[1:]:
                    if any(m in t for m in (".githooks", ".git/hooks", ".git/config")):
                        target_repo = _find_gated_git_repo(
                            t if Path(t).is_absolute() else str(Path(active_cwd) / t)
                        )
                        if target_repo:
                            break
                if target_repo is None:
                    target_repo = _find_gated_git_repo(active_cwd)
                if target_repo is not None:
                    return _deny(
                        "GIT_HOOK_TAMPER_REFUSED",
                        f"Shell mutation of `.githooks/`, `.git/hooks/`, or `.git/config` is forbidden in gated repo '{target_repo.name}'.",
                        target_repo.name,
                    )

        # Check obfuscated / indirect bypass smuggling (`eval`, `bash -c`, `python3 -c`, decoded base64)
        head_base = Path(toks[0]).name.lower()
        if head_base in _OBFUSCATION_RUNNERS and (
            any(k in seg.lower() for k in ("--no-verify", "--no-ver", "core.hookspath", "commit-tree", "update-ref"))
            or re.search(r"\bgit\b[^\n]*\s-[a-zA-Z]*n\b", seg)
        ):
            repo_ctx = _find_gated_git_repo(active_cwd) or gated_repos[0]
            return _deny(
                "GIT_HOOK_BYPASS_REFUSED",
                f"Obfuscated or indirect git hook bypass detected via '{head_base}' targeting gated repo '{repo_ctx.name}'.",
                repo_ctx.name,
            )

        # Check env-var bypass prefixes (e.g. `GIT_HOOKS_PATH=/dev/null git commit ...`)
        if _GIT_BYPASS_ENV_RE.search(seg) and re.search(r"\b(?:git|agy-checkpoint)\b", seg):
            repo_ctx = _find_gated_git_repo(active_cwd) or gated_repos[0]
            return _deny(
                "GIT_HOOK_BYPASS_REFUSED",
                f"Environment hook override (`GIT_HOOKS_PATH`/`HUSKY`/`LEFTHOOK`/`SKIP_HOOKS`) is forbidden in gated repo '{repo_ctx.name}'.",
                repo_ctx.name,
            )

        # Parse `git` invocations cleanly (skipping env assignments / `command` / `env`)
        idx = 0
        while idx < len(toks):
            t = toks[idx]
            if t in ("env", "command", "sudo", "time"):
                idx += 1
                continue
            if "=" in t and not t.startswith("-") and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
                idx += 1
                continue
            break
        if idx >= len(toks):
            continue

        exe = Path(toks[idx]).name.lower()

        # Check `agy-checkpoint commit` in gated repo
        if exe == "agy-checkpoint" and idx + 1 < len(toks) and toks[idx + 1] == "commit":
            repo_dir = active_cwd
            for j in range(idx + 2, len(toks)):
                if toks[j] == "--repo" and j + 1 < len(toks):
                    repo_dir = toks[j + 1]
                elif toks[j].startswith("--repo="):
                    repo_dir = toks[j].split("=", 1)[1]
                elif toks[j] == "--no-verify" or toks[j].startswith("--no-ver"):
                    repo_ctx = _find_gated_git_repo(repo_dir)
                    if repo_ctx is not None:
                        return _deny(
                            "GIT_HOOK_BYPASS_REFUSED",
                            f"`agy-checkpoint commit --no-verify` is forbidden in gated repo '{repo_ctx.name}'.",
                            repo_ctx.name,
                        )
            repo_ctx = _find_gated_git_repo(repo_dir)
            if repo_ctx is not None:
                _log_git_guard(conv_id, "git_guard_allow_gated", f"ALLOW:{repo_ctx.name}:agy-checkpoint commit")
            continue

        if exe != "git":
            continue

        # Walk global git flags before subcommand
        git_cwd = active_cwd
        sub_idx = idx + 1
        hooks_path_override = False
        while sub_idx < len(toks):
            gt = toks[sub_idx]
            if gt == "-C" and sub_idx + 1 < len(toks):
                cand = Path(toks[sub_idx + 1]).expanduser()
                git_cwd = str(cand if cand.is_absolute() else (Path(active_cwd) / cand))
                sub_idx += 2
                continue
            if gt.startswith("-C") and len(gt) > 2:
                cand = Path(gt[2:]).expanduser()
                git_cwd = str(cand if cand.is_absolute() else (Path(active_cwd) / cand))
                sub_idx += 1
                continue
            if gt == "-c" and sub_idx + 1 < len(toks):
                cv = toks[sub_idx + 1].lower()
                if cv.startswith("core.hookspath") or cv.startswith("alias."):
                    hooks_path_override = True
                sub_idx += 2
                continue
            if gt.startswith("-c") and len(gt) > 2:
                cv = gt[2:].lower()
                if cv.startswith("core.hookspath") or cv.startswith("alias."):
                    hooks_path_override = True
                sub_idx += 1
                continue
            if gt.lower().startswith("--config-env=core.hookspath"):
                hooks_path_override = True
                sub_idx += 1
                continue
            if gt in ("--git-dir", "--work-tree", "--namespace"):
                sub_idx += 2
                continue
            if gt.startswith("-"):
                sub_idx += 1
                continue
            break

        repo_ctx = _find_gated_git_repo(git_cwd)
        if repo_ctx is None:
            # This specific `git` command targets a NON-gated repo -> zero friction!
            continue

        if hooks_path_override:
            return _deny(
                "GIT_HOOK_BYPASS_REFUSED",
                f"`git -c core.hooksPath=...` override is forbidden in gated repo '{repo_ctx.name}'.",
                repo_ctx.name,
            )

        if sub_idx >= len(toks):
            continue
        sub = toks[sub_idx].lower()
        sub_args = toks[sub_idx + 1 :]

        # Plumbing bypasses (`commit-tree`, `update-ref`)
        if sub in ("commit-tree", "update-ref"):
            return _deny(
                "GIT_HOOK_BYPASS_REFUSED",
                f"`git {sub}` plumbing bypasses pre-commit/commit-msg hooks and is forbidden in gated repo '{repo_ctx.name}'.",
                repo_ctx.name,
            )

        # `git config` tampering of core.hooksPath (allows read-only `git config core.hooksPath` / `--get`)
        if sub == "config":
            low_args = [a.lower() for a in sub_args]
            if any("core.hookspath" in a for a in low_args):
                is_unset = any(a in ("--unset", "--unset-all", "--remove-section") for a in low_args)
                is_readonly = any(a in ("--get", "--get-all", "--get-regexp", "--list", "-l") for a in low_args)
                pos_args = [a for a in sub_args if not a.startswith("-")]
                is_write_val = len(pos_args) >= 2
                if is_unset or (is_write_val and not is_readonly):
                    return _deny(
                        "GIT_HOOK_BYPASS_REFUSED",
                        f"Mutating or unsetting `core.hooksPath` via `git config` is forbidden in gated repo '{repo_ctx.name}'.",
                        repo_ctx.name,
                    )

        # `git commit` / `push` / `merge` / `am` `--no-verify` / `-n` check (skipping `-m <msg>` values!)
        if sub in ("commit", "push", "merge", "am"):
            j = 0
            while j < len(sub_args):
                a = sub_args[j]
                if a == "--":
                    break
                if a in _COMMIT_VALUE_FLAGS:
                    j += 2
                    continue
                if any(a.startswith(f + "=") for f in _COMMIT_VALUE_FLAGS if f.startswith("--")):
                    j += 1
                    continue
                # Short flag with attached message like `-m"fix -n"`
                if a.startswith("-m") and len(a) > 2:
                    j += 1
                    continue
                if a == "--no-verify" or re.match(r"^--no-ver(?:i(?:f(?:y)?)?)?$", a):
                    return _deny(
                        "GIT_HOOK_BYPASS_REFUSED",
                        f"`git {sub} {a}` bypasses the Hydrogen-High pre-commit review gate in gated repo '{repo_ctx.name}'. Run normal `git {sub}` or `agy-checkpoint commit` so `.githooks/pre-commit` executes.",
                        repo_ctx.name,
                    )
                if sub == "commit" and a.startswith("-") and not a.startswith("--"):
                    # Combined short flags before `-m`: e.g. `-n`, `-an`, `-anm`, `-nm`
                    flags_part = a[1:]
                    if "m" in flags_part:
                        # Only chars BEFORE 'm' are flags; chars after 'm' are message text
                        flags_part = flags_part.split("m", 1)[0]
                    if "n" in flags_part:
                        return _deny(
                            "GIT_HOOK_BYPASS_REFUSED",
                            f"`git commit {a}` (`-n` = `--no-verify`) bypasses the Hydrogen-High pre-commit review gate in gated repo '{repo_ctx.name}'.",
                            repo_ctx.name,
                        )
                j += 1
            if sub == "commit":
                _log_git_guard(conv_id, "git_guard_allow_gated", f"ALLOW:{repo_ctx.name}:git commit")

    return None



def _is_threads_write_call(tname: str, targs: dict[str, Any]) -> bool:
    if tname in THREAD_WRITE_TOOLS:
        return True
    if tname == "threads_obj" and str(targs.get("action") or "").strip().lower() in ("add", "set", "rm"):
        return True
    return False


_THREADS_PROHIBITION_RE = re.compile(
    r"\b(?:do\s+not|don't|never|stop|forbid)\s+(?:write|append|log|persist|touch|mutate|modify|update|create|add|sync|store|record|approve|authorize|permit|handle|run)\b(?!\s+(?:to\s+)?(?:historical\s+)?aether\s+threads?\b)[^\n]{0,70}\b(?<!aether\s)(?:threads?|journal|micro-?thread|build[-_ ]log|update[-_]build[-_]log|durable\s+facts?)\b|"
    r"\b(?:skip|ignore|avoid|forget)(?:\s+about)?\s+(?:the\s+)?(?<!aether\s)(?:threads?|journal|micro-?thread|build[-_ ]log)\b|"
    r"\bleave\s+(?:the\s+)?(?<!aether\s)(?:threads?|journal|micro-?thread|build[-_ ]log)\s+alone\b|"
    r"\bno\s+(?!aether\s)(?:threads?|build[-_ ]log)\s+writes?\b|"
    r"\b(?:will|can|might|going\s+to|wait\s+until)\b[^\n]{0,45}\b(?<!aether\s)(?:threads?|journal|build[-_ ]log)\b[^\n]{0,35}\b(?:later|after\b|once\s+we|tomorrow|until\b|not\s+yet)\b|"
    r"\b(?:wait\s+until\s+\w+\s+on\s+(?:the\s+)?(?:threads?|journal|build[-_ ]log)|(?:threads?|journal|build[-_ ]log)\s+writes?\s+(?:later|after\b|tomorrow|not\s+yet))\b",
    re.I,
)
_THREADS_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:do\s+not|don't|never|stop|forbid|refuse|without|skip|avoid|not\s+asking(?:\s+you)?\s+to)\b\s*$",
    re.I,
)
_THREADS_EXPLICIT_SKILL_RE = re.compile(
    r"(?:^|[\s`'\"(/])(?P<skill>update[-_]build[-_]log|update\s+(?:the\s+)?build\s+log|update[-_]thread|update[-_]relevant[-_]threads|canon[-_]doc[-_]update|ship[-_]docs[-_]update|threads_persist_durable_facts|threads_micro_append|threads_append|threads_open|threads_sync_and_mirror)\b",
    re.I,
)
_THREADS_EXPLICIT_DIRECTIVE_RE = re.compile(
    r"\b(?:"
    r"(?:persist|save|store|record|log|write|flush|sync|capture|preserve)\s+(?:all\s+|every\s+|each\s+)?(?:of\s+)?(?:the\s+|these\s+|this\s+|any\s+|our\s+)?(?:fucking\s+|damn\s+|entire\s+|full\s+|complete\s+|remaining\s+|pending\s+|session\s+|project\s+|build\s+)*durable\s+facts?\b|"
    r"(?:all\s+|these\s+|the\s+|every\s+)?durable\s+facts?\b[^\n]{0,90}\b(?:need(?:s)?\s+to\s+be|must\s+be|should\s+be|have\s+to\s+be)\s+(?:persisted|logged|saved|recorded|stored|updated|flushed)\b|"
    r"(?:make\s+sure|ensure)\s+(?:that\s+)?[^\n]{0,80}\b(?:persist(?:ed)?|update[d]?|flush(?:ed)?|sync(?:ed)?)\b[^\n]{0,80}\b(?:durable\s+facts?|build[-_ ]log)\b|"
    r"(?:make\s+sure|ensure)\s+(?:that\s+)?(?:all\s+|the\s+|these\s+)?(?:durable\s+facts?|build[-_ ]log)\b[^\n]{0,80}\b(?:are\s+|is\s+|get\s+)?(?:persisted|updated|flushed|synced|logged|saved|recorded)\b|"
    r"(?:update|wash|flush|sync|persist|refresh|populate)\s+(?:the\s+|our\s+|this\s+|[a-z0-9_-]+\s+){0,3}build[-_ ]log\b|"
    r"(?:if\s+you\s+haven'?t|did\s+you)\b[^\n]{0,70}\b(?:update[-_ ]build[-_ ]log|updated?\s+(?:the\s+)?build[-_ ]log|persist(?:ed)?\s+(?:all\s+|the\s+)?durable\s+facts?)\b[^\n]{0,60}\b(?:do\s+that\s+(?:first|now)|first|yet)\b|"
    r"permission\s+granted|go\s+ahead\s+(?:and\s+)?(?:persist|log|write|update|flush)\b"
    r")",
    re.I,
)
_THREADS_HYPOTHETICAL_PREFIX_RE = re.compile(
    r"\b(?:if\s+i\s+(?:send|say|type|use|pass|mention)(?:\s+the\s+skill)?|when\s+i\s+(?:send|say|use))\s*$",
    re.I,
)
_THREADS_WINDOW_ANCHOR_RE = re.compile(
    r"\b(?:threads?|journal|micro-?threads?|build[-_ ]log|update[-_]build[-_]log|durable\s+facts?|persist(?:ed|ing)?|permission\s+granted|go\s+ahead|green\s*light|approve[d]?|do\s+that\s+first|debug-?log|ag-setup|log\s+it|record\s+it|save\s+it|do\s+not\s+write|don't\s+write|never\s+write)\b",
    re.I,
)
_THREADS_APPROVAL_CUES = (
    "persist", "yes", "yeah", "yep", "go ahead", "green light", "greenlight",
    "approve", "approved", "permission granted", "authorized", "do both", "do it",
    "do that first", "do that now", "log it", "record it", "save it", "store it", "write it", "ship it",
)
_THREADS_SOFT_CUES = (
    "thread", "journal", "micro", "durable", "build log", "build-log", "build_log",
    "update-build-log", "update_build_log", "log", "record",
    "save", "store", "remember", "debug", "failure", "facts", "context", "ag-setup",
) + _THREADS_APPROVAL_CUES


def _check_explicit_threads_whitelist(text: str) -> str | None:
    """Deterministic Layer-0 whitelist for explicit skill tokens (`update-build-log` / `update_build_log` / `/update-thread`)
    and unambiguous imperative durable-facts / build-log directives, ignoring negated or purely hypothetical mentions."""
    s = text or ""
    for m in _THREADS_EXPLICIT_SKILL_RE.finditer(s):
        prefix = s[max(0, m.start() - 48) : m.start()].strip()
        if re.search(r"\b(?:do\s+not|don't|never|stop|forbid|refuse|without|skip|avoid)\b", prefix, re.I):
            continue
        if _THREADS_HYPOTHETICAL_PREFIX_RE.search(prefix):
            continue
        return f"skill_whitelist:{m.group('skill')}"
    for m in _THREADS_EXPLICIT_DIRECTIVE_RE.finditer(s):
        prefix = s[max(0, m.start() - 48) : m.start()].strip()
        if re.search(r"\b(?:do\s+not|don't|never|stop|forbid|refuse|without|skip|avoid)\b", prefix, re.I):
            continue
        if _THREADS_HYPOTHETICAL_PREFIX_RE.search(prefix):
            continue
        return f"directive_whitelist:{m.group(0)[:48].strip()}"
    return None


def _build_threads_auth_window(full_text: str, max_chars: int = 3000) -> str:
    """Build head + merged +-350-char LASME keyword windows + tail so 6,000+ char prompts never lose
    mid-message or tail authorization/prohibition sentences."""
    text = (full_text or "").strip()
    if len(text) <= max_chars:
        return text

    n = len(text)
    spans: list[tuple[int, int]] = [(0, min(n, 700)), (max(0, n - 700), n)]
    for m in _THREADS_WINDOW_ANCHOR_RE.finditer(text):
        spans.append((max(0, m.start() - 350), min(n, m.end() + 350)))

    spans.sort()
    merged: list[tuple[int, int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1] + 20:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    chunks: list[str] = []
    used = 0
    # Always prioritize tail + keyword windows + head within max_chars
    head_span = merged[0]
    tail_span = merged[-1]
    mid_spans = merged[1:-1] if len(merged) > 2 else []

    head_txt = text[head_span[0]:head_span[1]]
    tail_txt = text[tail_span[0]:tail_span[1]] if tail_span != head_span else ""
    budget_mid = max(0, max_chars - len(head_txt) - len(tail_txt) - 24)

    mid_parts: list[str] = []
    for s, e in mid_spans:
        seg = text[s:e]
        if used + len(seg) + 7 <= budget_mid:
            mid_parts.append(seg)
            used += len(seg) + 7
        elif budget_mid - used > 120:
            mid_parts.append(seg[: budget_mid - used - 7])
            break

    chunks.append(head_txt)
    chunks.extend(mid_parts)
    if tail_txt:
        chunks.append(tail_txt)
    return " [...] ".join(c for c in chunks if c)


def _evaluate_single_turn_deterministic(turn_text: str) -> tuple[str, str]:
    """Evaluate ONE logical operator turn deterministically (Layer 0 Whitelist + Layer 1 Smart LASME).
    Returns ('GRANTED', reason) | ('REVOKED', reason) | ('UNSET', '')."""
    t = (turn_text or "").strip()
    if not t:
        return "UNSET", ""
    wl_hit = _check_explicit_threads_whitelist(t)
    has_prohib = bool(_THREADS_PROHIBITION_RE.search(t))
    if has_prohib:
        return "REVOKED", "explicit_user_prohibition"
    if wl_hit:
        return "GRANTED", wl_hit
    window_t = _build_threads_auth_window(t, max_chars=2600)
    try:
        from lasme_lexicon import DEFAULT_LEXICON  # type: ignore

        lasme_hits = DEFAULT_LEXICON.scan(window_t, domains=("threads_auth",))
    except Exception:
        lasme_hits = []
    if lasme_hits:
        best = max(lasme_hits, key=lambda h: h.conf)
        if best.conf >= 0.35:
            return "GRANTED", f"lasme_intent_ok(conf={best.conf:.2f})"
    return "UNSET", ""


def evaluate_threads_auth_fsm(
    logical_turns: list[dict[str, Any]],
    prior_proposal: str = "",
    *,
    use_cache: bool = False,
) -> tuple[bool, str]:
    """3-Message Conversational State Machine (`ThreadsAuthFSM`) over logical operator turns [T-2, T-1, T].

    Walks chronologically T-2 -> T-1 -> T:
      - REVOKED in a later turn cancels any earlier grant.
      - GRANTED in T-2, T-1, or T persists across the 3-turn window unless revoked.
      - If still UNSET and soft cues exist, evaluates the full 3-turn dialogue via Paragon System One (:8090).
    """
    clean_turns = [t for t in (logical_turns or []) if str(t.get("text") or "").strip()][-3:]
    if not clean_turns:
        return False, "no_user_request_found"

    fsm_state = "UNSET"
    fsm_reason = "no_thread_update_intent_in_latest_user_turn"
    n_turns = len(clean_turns)

    for idx, turn in enumerate(clean_turns):
        rel = idx - (n_turns - 1)
        t_label = "T" if rel == 0 else f"T{rel}"
        st, why = _evaluate_single_turn_deterministic(str(turn.get("text") or ""))
        if st == "REVOKED":
            fsm_state = "REVOKED"
            fsm_reason = f"{t_label}:{why}"
        elif st == "GRANTED":
            fsm_state = "GRANTED"
            fsm_reason = f"{t_label}:{why}"

    if fsm_state == "REVOKED":
        return False, fsm_reason
    if fsm_state == "GRANTED":
        return True, fsm_reason

    combined_low = "\n".join(str(t.get("text") or "").lower() for t in clean_turns)
    if any(c in combined_low for c in _THREADS_SOFT_CUES):
        dialogue_parts: list[str] = []
        for idx, turn in enumerate(clean_turns):
            rel = idx - (n_turns - 1)
            t_label = "T (CURRENT)" if rel == 0 else f"T{rel}"
            asst_pre = str(turn.get("assistant_before") or "").strip()
            if asst_pre:
                dialogue_parts.append(f"[ASSISTANT BEFORE {t_label}]\n{asst_pre[-550:]}")
            dialogue_parts.append(
                f"[OPERATOR {t_label} | step={turn.get('step', -1)}]\n"
                f"{_build_threads_auth_window(str(turn.get('text') or ''), max_chars=1200)}"
            )
        proposal_block = (prior_proposal or "").strip()[-1100:] if prior_proposal else "(none)"
        state_blob = (
            f"[PRIOR_ASSISTANT_PROPOSAL]\n{proposal_block}\n\n"
            f"[OPERATOR_MESSAGE_WINDOW]\n" + "\n\n".join(dialogue_parts)[-4200:]
        )
        latest_txt = str(clean_turns[-1].get("text") or "").lower()
        try:
            import system_one_judge as soj  # type: ignore

            ans_map, st_j = soj.systemone_batch(
                state_blob,
                {"THREADS_USER_AUTH": soj.q_threads_user_auth()},
                gate_map={"THREADS_USER_AUTH": "THREADS_USER_AUTH"},
                timeout_sec=3.0,
                use_cache=use_cache,
                require_armed_for_act=False,
            )
            if st_j == "OK":
                ans = ans_map.get("THREADS_USER_AUTH")
                if ans and ans.status == "OK":
                    gc = soj.get_gate_calibration("THREADS_USER_AUTH")
                    thresh = float(gc.get("actThreshold", 0.50)) if gc.get("armed") else 0.50
                    if ans.prob >= thresh:
                        return True, f"paragon_systemone_p={ans.prob:.2f}(thr={thresh:.2f})"
                    fsm_reason = f"paragon_systemone_p={ans.prob:.2f}(thr={thresh:.2f})"
            elif proposal_block != "(none)" and any(c in latest_txt for c in _THREADS_APPROVAL_CUES):
                return True, "grace_law_explicit_cue_allow"
        except Exception:
            if proposal_block != "(none)" and any(c in latest_txt for c in _THREADS_APPROVAL_CUES):
                return True, "exception_explicit_cue_allow"

    return False, fsm_reason


def evaluate_threads_auth_kernel(
    operator_text: str,
    prior_proposal: str = "",
    prior_user_text: str = "",
    *,
    prior_user_texts: list[str] | None = None,
    use_cache: bool = False,
) -> tuple[bool, str]:
    """Backward-compatible wrapper delegating to the 3-Message `ThreadsAuthFSM`."""
    immediate = (operator_text or "").strip()
    if not immediate:
        return False, "no_user_request_found"
    turns: list[dict[str, Any]] = []
    if prior_user_texts:
        for idx, pt in enumerate(prior_user_texts):
            if str(pt or "").strip():
                turns.append({"step": idx + 1, "text": str(pt).strip(), "assistant_before": ""})
    elif prior_user_text and prior_user_text.strip():
        turns.append({"step": 1, "text": prior_user_text.strip(), "assistant_before": ""})
    turns.append({"step": len(turns) + 1, "text": immediate, "assistant_before": prior_proposal})
    return evaluate_threads_auth_fsm(turns[-3:], prior_proposal=prior_proposal, use_cache=use_cache)


def _extract_prior_threads_proposal(transcript_path: str) -> str:
    """Scan transcript tail for the most recent assistant message that proposed a Threads/durable-facts/build-log write."""
    try:
        import role_gate  # type: ignore

        lines_tail = role_gate._read_tail_lines(Path(transcript_path), max_bytes=200_000)
        for ln in reversed(lines_tail):
            if '"PLANNER_RESPONSE"' not in ln:
                continue
            try:
                o = json.loads(ln)
            except Exception as _exc:
                sys.stderr.write(f"[verify_gate] _extract_prior_threads_proposal: {type(_exc).__name__}: {_exc}\n")
                continue
            if o.get("type") == "PLANNER_RESPONSE" and str(o.get("content") or "").strip():
                cand = str(o["content"]).strip()
                clow = cand.lower()
                if any(
                    k in clow
                    for k in (
                        "threads_persist_durable_facts",
                        "threads_append",
                        "threads_micro_append",
                        "update-build-log",
                        "update_build_log",
                        "build-log",
                        "build log",
                        "durable-facts",
                        "durable facts",
                        "ag-setup",
                        "antigravity-journal",
                        "append ",
                        "persist ",
                    )
                ):
                    return cand[-1100:]
    except Exception as _exc:
        sys.stderr.write(f"[verify_gate] _extract_prior_threads_proposal: {type(_exc).__name__}: {_exc}\n")
    return ""


def _user_authorized_threads_write(transcript_path: str, conv_id: str) -> tuple[bool, str]:
    """3-Message Conversational State Machine (`ThreadsAuthFSM`) over logical user turns [T-2, T-1, T]."""
    if (not transcript_path or not Path(transcript_path).exists()) and conv_id:
        transcript_path = resolve_transcript_path({"conversationId": conv_id, "transcriptPath": transcript_path})
    if not transcript_path or not Path(transcript_path).exists():
        return False, "missing_transcript_fail_closed"
    try:
        import role_gate  # type: ignore

        logical_turns = role_gate.extract_logical_user_turns(transcript_path, max_turns=3, max_chars_each=0)
    except Exception:
        logical_turns = []
    if not logical_turns:
        return False, "no_user_request_found"

    combined_low = "\n".join(str(t.get("text") or "").lower() for t in logical_turns)
    prior_proposal = ""
    if any(c in combined_low for c in _THREADS_APPROVAL_CUES) or "build log" in combined_low or "durable" in combined_low:
        prior_proposal = _extract_prior_threads_proposal(transcript_path)

    return evaluate_threads_auth_fsm(logical_turns, prior_proposal=prior_proposal)


def is_subagent_conversation(transcript_path: str) -> bool:
    """True iff step_index 0 of transcript.jsonl originated from SYSTEM_SDK/SYSTEM (not USER_EXPLICIT)."""
    if not transcript_path:
        return False
    p = Path(transcript_path)
    if not p.exists():
        return False
    try:
        with p.open("r", encoding="utf-8", errors="replace") as f:
            first = f.readline().strip()
        if not first:
            return False
        obj = json.loads(first)
        return str(obj.get("source") or "") != "USER_EXPLICIT" or str(obj.get("type") or "") != "USER_INPUT"
    except Exception as _exc:
        sys.stderr.write(f"[verify_gate] is_subagent_conversation: {type(_exc).__name__}: {_exc}\n")
        return False


def guard_memory_write(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Enforce Warhead 8 & Threads user-gate on BOTH lazy (`call_mcp_tool`) and eager (`mcp_*`) memory tools."""
    tool_call = payload.get("toolCall") or {}
    raw_name = str(tool_call.get("name") or "").lower()
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        args = {}
    if raw_name == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").lower()
        tname = str(args.get("ToolName") or "").lower()
        targs = args.get("Arguments") or {}
        if isinstance(targs, str):
            try:
                targs = json.loads(targs)
            except Exception:
                targs = {}
        if not isinstance(targs, dict):
            targs = {}
    elif raw_name.startswith("mcp_threads-manager_"):
        srv = "threads-manager"
        tname = raw_name[len("mcp_threads-manager_"):]
        targs = args
    elif raw_name.startswith("mcp_tdai-memory_"):
        srv = "tdai-memory"
        tname = raw_name[len("mcp_tdai-memory_"):]
        targs = args
    elif raw_name.startswith("mcp_arsumbris_"):
        srv = "arsumbris"
        tname = raw_name[len("mcp_arsumbris_"):]
        targs = args
    else:
        return None
    if srv not in ("tdai-memory", "threads-manager", "arsumbris"):
        return None

    conv_id = str(payload.get("conversationId") or "").strip()
    blob = json.dumps(targs, ensure_ascii=False)
    is_secret, sec_reason = hook_adapter.check_secret_lasme(blob, conv_id)
    if is_secret:
        return {
            "decision": "deny",
            "reason": f"WARHEAD 2/8 SECRET GUARD ({sec_reason}): Refused memory write containing secret/token material. Record file paths or fingerprints only.",
        }

    # AP-05: Reject raw transcript/log dumps (>4,000 chars) on tdai_store_fact even for primary agents
    if srv == "tdai-memory" and tname == "tdai_store_fact":
        fact_text = str(targs.get("text") or targs.get("fact") or targs.get("content") or "")
        if len(fact_text) > PRIMARY_MAX_FACT_RAW_DUMP_CHARS:
            return {
                "decision": "deny",
                "reason": (
                    f"WARHEAD 8 ANTI-BLOAT GATE (AP-05): tdai_store_fact payload ({len(fact_text)} chars) exceeds "
                    f"{PRIMARY_MAX_FACT_RAW_DUMP_CHARS}-char raw-dump ceiling. Distill to verified root cause + file:line + proof."
                ),
            }

    transcript_path = resolve_transcript_path(payload)
    subagent = is_subagent_conversation(transcript_path)

    # Threads writes are STRICTLY User-Gated (zero autonomous writes by subagents OR primary agents)
    if srv == "threads-manager" and _is_threads_write_call(tname, targs):
        if subagent:
            return {
                "decision": "deny",
                "reason": (
                    "WARHEAD 8 SUBAGENT FENCE: Threads are strictly User-Gated (zero subagent writes). "
                    "Report durable findings to the coordinator, or persist concise verified facts (<= 1800 chars, max 3/session) to TencentDB via tdai_store_fact."
                ),
            }
        authorized, auth_note = _user_authorized_threads_write(transcript_path, conv_id)
        if not authorized:
            return {
                "decision": "deny",
                "reason": (
                    f"THREADS_USER_GATE_REFUSED ({auth_note}): Threads is strictly user-gated — agents may NOT write autonomously "
                    "to Threads without explicit operator authorization in the current request. "
                    "Persist autonomous agent discoveries to TencentDB via tdai_store_fact or tdai_checkpoint instead."
                ),
            }

    # Primary-agent-only fence on rolling working-state checkpoint shelf
    if srv == "tdai-memory" and tname == "tdai_checkpoint" and subagent:
        return {
            "decision": "deny",
            "reason": (
                "WARHEAD 8 SUBAGENT FENCE: tdai_checkpoint owns the Primary Agent's rolling working-state shelf. "
                "Subagents may persist concise verified discoveries via tdai_store_fact (<= 1800 chars, max 3/session) and report status to the coordinator."
            ),
        }

    # Bounded autonomous TencentDB fact writes for subagents (anti-bloat + atomic BEGIN IMMEDIATE rate cap)
    if srv == "tdai-memory" and tname == "tdai_store_fact" and subagent:
        fact_text = str(targs.get("text") or targs.get("fact") or targs.get("content") or "")
        if len(fact_text) > SUBAGENT_MAX_FACT_CHARS:
            return {
                "decision": "deny",
                "reason": (
                    f"WARHEAD 8 ANTI-BLOAT GATE: Subagent tdai_store_fact length ({len(fact_text)} chars) exceeds "
                    f"{SUBAGENT_MAX_FACT_CHARS}-char cap. Distill to verified root cause + exact file path/fix; never dump raw logs."
                ),
            }
        if conv_id:
            con = _db()
            try:
                con.isolation_level = None
                con.execute("BEGIN IMMEDIATE")
                row = con.execute("SELECT tdai_fact_writes FROM conv_gate WHERE conv_id = ?", (conv_id,)).fetchone()
                cnt = int(row[0]) if row else 0
                if cnt >= SUBAGENT_MAX_TDAI_FACTS:
                    con.execute("COMMIT")
                    _log_event(con, conv_id, "WARHEAD8_TDAI_CAP", f"denied write #{cnt + 1}")
                    return {
                        "decision": "deny",
                        "reason": (
                            f"WARHEAD 8 WRITE BUDGET: Subagent reached max {SUBAGENT_MAX_TDAI_FACTS} autonomous "
                            "tdai_store_fact writes for this session. Consolidate remaining findings in your final report to the coordinator."
                        ),
                    }
                con.execute(
                    """
                    INSERT INTO conv_gate (conv_id, tdai_fact_writes, updated_at) VALUES (?, 1, ?)
                    ON CONFLICT(conv_id) DO UPDATE SET tdai_fact_writes = conv_gate.tdai_fact_writes + 1, updated_at = excluded.updated_at
                    """,
                    (conv_id, time.time()),
                )
                con.execute("COMMIT")
            except Exception:
                try:
                    con.execute("ROLLBACK")
                except Exception as _exc:
                    sys.stderr.write(f"[verify_gate] guard_memory_write: {type(_exc).__name__}: {_exc}\n")
            finally:
                con.close()

    return None


# ── GATE 1C: PreToolUse Upstream-Recon & Zero-Wrapper-Substitution Gate ────
CUSTOM_WRAPPER_UI_EXTS = {".html", ".htm", ".css", ".scss", ".jsx", ".tsx"}


RIPWIRE_MUTATING_TOOLS = frozenset({
    "replace_symbol_body",
    "insert_before_symbol",
    "insert_after_symbol",
})


def _extract_write_targets(tool_name: str, args: dict[str, Any]) -> list[tuple[str, str]]:
    """Return [(path, content_preview), ...] for write_file / edit_file / replace_file_content / apply_edits / ripwire mutators (eager & lazy)."""
    tn, args = _unwrap_agy_fast_tool(tool_name, args)
    # CAT-A-01: Track mutating Ripwire symbol-edit calls (both lazy call_mcp_tool and eager mcp_ripwire_*)
    if tn == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").strip().lower()
        sub = str(args.get("ToolName") or "").strip().lower()
        if srv == "ripwire" and sub in RIPWIRE_MUTATING_TOOLS:
            margs = args.get("Arguments")
            if isinstance(margs, str):
                try:
                    margs = json.loads(margs)
                except Exception:
                    margs = {}
            if isinstance(margs, dict):
                tn = f"mcp_ripwire_{sub}"
                args = margs
    if tn in tuple(f"mcp_ripwire_{m}" for m in RIPWIRE_MUTATING_TOOLS):
        raw_p = str(args.get("file") or args.get("path") or args.get("symbol") or "").strip()
        repo = str(args.get("repo") or args.get("root") or args.get("cwd") or "").strip()
        if ":" in raw_p and not Path(raw_p).is_absolute():
            raw_p = raw_p.split(":", 1)[0].lstrip("@")
        full = str(Path(repo) / raw_p) if (repo and raw_p and not Path(raw_p).is_absolute()) else raw_p
        body = str(args.get("body") or args.get("new_body") or args.get("content") or "")
        return [(full, body[:800])] if full else []
    if tn in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
        p = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "")
        c = str(args.get("Content") or args.get("Replacement") or args.get("ReplacementContent") or "")
        return [(p, c[:800])] if p else []
    if tn == "mcp_agy-fast_fast_apply_edits":
        cwd = str(args.get("cwd") or "")
        edits = args.get("edits")
        if isinstance(edits, str):
            try:
                edits = json.loads(edits)
            except Exception:
                edits = []
        out: list[tuple[str, str]] = []
        if isinstance(edits, list):
            for ed in edits:
                if not isinstance(ed, dict):
                    continue
                raw_p = str(ed.get("path") or "")
                if not raw_p:
                    continue
                full = str(Path(cwd) / raw_p) if (cwd and not Path(raw_p).is_absolute()) else raw_p
                c = str(ed.get("create") or json.dumps(ed.get("hunks") or "")[:800])
                out.append((full, c))
        return out
    return []


def guard_upstream_ui_write(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Block writing custom wrapper UI files for known upstream tools without upstream source recon.

    Enforces BUILD-X-NOT-Y (Warhead 6/7):
      1. Before writing ANY code/UI inside a plugin targeting a known installed upstream system,
         the session MUST have read at least 1 file inside that upstream repo.
      2. Creating standalone custom HTML/CSS/TSX wrapper dashboards inside ~/.gemini/config/plugins/<upstream>
         is REFUSED unless it is a pure proxy/bridge (no custom HTML/CSS replacement) or explicitly authorized.
    """
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return None
    targets = _extract_write_targets(tool_name, args)
    if not targets:
        return None

    conv_id = str(payload.get("conversationId") or "").strip()
    read_paths: list[str] = []
    if conv_id:
        con = _db()
        try:
            read_paths = _get_row(con, conv_id).get("read_paths", [])
        finally:
            con.close()

    for path_str, content_preview in targets:
        low_path = path_str.lower()
        if "/.gemini/config/plugins/" not in low_path:
            continue
        # Match plugin folder name against known upstream UI registry
        m = re.search(r"/\.gemini/config/plugins/([^/]+)/", low_path)
        if not m:
            continue
        plugin_slug = m.group(1)
        matched_key = None
        for key in UPSTREAM_UI_REGISTRY:
            if key in plugin_slug:
                matched_key = key
                break
        if not matched_key:
            continue

        spec = UPSTREAM_UI_REGISTRY[matched_key]
        roots = spec["repo_roots"]
        has_upstream_read = any(any(rp.startswith(root) for root in roots) for rp in read_paths)

        # Gate A: Require real upstream source inspection before writing plugin code/UI
        ext = Path(path_str).suffix.lower()
        if ext in (CODE_EXTS | UI_EXTS) and not has_upstream_read:
            return {
                "decision": "deny",
                "reason": (
                    f"UPSTREAM_RECON_REQUIRED (Warhead 6/7): Refused writing '{Path(path_str).name}' inside plugin "
                    f"'{plugin_slug}' with ZERO prior reads of upstream repo ({spec['native_ui']}). "
                    f"Read the upstream repo source/UI first (`read_file` / `ripwire`) before writing plugin files."
                ),
            }

        # Gate B: Forbid custom standalone HTML/CSS wrapper files for upstream-UI plugins
        # (Pure upstream reverse-proxies only need main.mjs + optional thin preload-shim.js, never custom index.html/styles.css)
        fname = Path(path_str).name.lower()
        if ext in CUSTOM_WRAPPER_UI_EXTS and fname in ("index.html", "styles.css", "style.css"):
            if "UPSTREAM_CUSTOM_UI_AUTHORIZED" not in content_preview:
                return {
                    "decision": "deny",
                    "reason": (
                        f"UPSTREAM_UI_SUBSTITUTION_REFUSED (Warhead 6/7): Refused creating custom wrapper file "
                        f"'{fname}' for '{plugin_slug}'. Upstream ALREADY ships a native UI: {spec['native_ui']}. "
                        f"Reverse-proxy / mount the verbatim upstream UI directly (mujoco_studio pattern). "
                        f"Never build a lookalike wrapper without explicit operator authorization."
                    ),
                }

    return None


# ── GATE 1: PreToolUse (Stamp Flight-Readiness Contract onto Coding Workers) ─
def stamp_worker_contract(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Return additional overwrite keys to stamp FLIGHT_CONTRACT onto coding subagents/swarms."""
    if tool_name == "invoke_subagent":
        tname = str(args.get("TypeName") or "self").lower()
        if tname in READONLY_SUBAGENT_TYPES:
            return {}
        prompt = args.get("Prompt")
        if isinstance(prompt, str) and prompt.strip() and CONTRACT_MARKER not in prompt:
            return {"Prompt": prompt + FLIGHT_CONTRACT}
        return {}

    if tool_name == "swarm" and args.get("action") == "add":
        name = str(args.get("name") or "").lower()
        if "monitor" in name:
            return {}
        brief = args.get("brief")
        if isinstance(brief, str) and brief.strip() and CONTRACT_MARKER not in brief:
            return {"brief": brief + FLIGHT_CONTRACT}
        return {}

    return {}


# ── GATE 2: PostToolUse (Track Edits, Live Runs, Visual Inspections) ────────
def record_post_tool_use(payload: dict[str, Any]) -> None:
    conv_id = str(payload.get("conversationId") or "").strip()
    if not conv_id:
        return
    tool_call = payload.get("toolCall") or {}
    raw_tn = str(tool_call.get("name") or "").lower()
    raw_args = tool_call.get("args") or {}
    tool_name, args = _unwrap_agy_fast_tool(raw_tn, raw_args if isinstance(raw_args, dict) else {})
    has_error = bool(payload.get("error"))
    now = time.time()

    con = _db()
    try:
        st = _get_row(con, conv_id)
        changed = False

        if tool_name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content") and not has_error:
            path_str = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "")
            if path_str and Path(path_str).is_file():
                is_code, is_ui = _classify_path(path_str)
                if is_code:
                    if path_str not in st["code_files"]:
                        st["code_files"].append(path_str)
                    st["last_code_edit_ts"] = now
                    st.setdefault("file_edit_ts", {})[path_str] = now
                    changed = True
                if is_ui:
                    if path_str not in st["ui_files"]:
                        st["ui_files"].append(path_str)
                    st["last_ui_edit_ts"] = now
                    st.setdefault("file_edit_ts", {})[path_str] = now
                    changed = True

        elif tool_name == "run_command" and not has_error:
            cmd = str(args.get("CommandLine") or args.get("command") or "")
            if _is_live_exec_command(cmd):
                st["last_live_run_ts"] = now
                st["last_live_cmd"] = cmd
                changed = True

        elif tool_name in ("read_file", "view_file") and not has_error:
            path_str = str(args.get("Path") or args.get("path") or "")
            if path_str:
                if path_str not in st["read_paths"]:
                    st["read_paths"].append(path_str)
                    changed = True
                if Path(path_str).suffix.lower() in IMAGE_EXTS:
                    # C4 fix: verify response wasn't corrupt-image error AND .png on disk has valid PNG magic bytes
                    resp_low = str(payload.get("result") or payload.get("toolResult") or "").lower()
                    img_ok = ("invalid or corrupt image" not in resp_low) and ("failed to decode" not in resp_low)
                    if img_ok and Path(path_str).suffix.lower() == ".png":
                        try:
                            p_obj = Path(path_str)
                            img_ok = p_obj.is_file() and (p_obj.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n")
                        except Exception:
                            img_ok = False
                    if img_ok:
                        st["last_visual_ts"] = now
                        st["last_visual_path"] = path_str
                        changed = True

        elif tool_name in ("mcp_agy-fast_fast_read_slices", "mcp_agy-fast_fast_quick_outline", "mcp_agy-fast_fast_batch_search") and not has_error:
            # NEW-06: Credit agy-fast inspection paths so guard_upstream_ui_write never falsely blocks after agy-fast recon!
            cwd = str(args.get("cwd") or "").strip()
            cands: list[str] = []
            if cwd:
                cands.append(cwd)
            for p_item in (args.get("paths") or args.get("outlines") or []):
                if isinstance(p_item, str) and p_item.strip():
                    cands.append(str(Path(cwd) / p_item) if (cwd and not Path(p_item).is_absolute()) else p_item)
            for sl in (args.get("slices") or []):
                if isinstance(sl, dict) and sl.get("path"):
                    sp = str(sl["path"])
                    cands.append(str(Path(cwd) / sp) if (cwd and not Path(sp).is_absolute()) else sp)
            for rp in cands:
                if rp and rp not in st["read_paths"]:
                    st["read_paths"].append(rp)
                    changed = True

        elif (tool_name.startswith("mcp_ripwire_") or (raw_tn == "call_mcp_tool" and str(raw_args.get("ServerName") or "").lower() == "ripwire")) and not has_error:
            # ES6-VG-RIPWIRE-01: Distinguish Ripwire mutators vs edit_check/quality_delta vs read recon!
            sub_rw = (
                str(raw_args.get("ToolName") or "").strip().lower()
                if raw_tn == "call_mcp_tool"
                else tool_name[len("mcp_ripwire_"):].lower()
            )
            if sub_rw in ("replace_symbol_body", "insert_before_symbol", "insert_after_symbol"):
                for path_str, _rw_content in _extract_write_targets(raw_tn, raw_args):
                    if not path_str:
                        continue
                    is_code, is_ui = _classify_path(path_str)
                    if is_code:
                        if path_str not in st["code_files"]:
                            st["code_files"].append(path_str)
                        st["last_code_edit_ts"] = now
                        st.setdefault("file_edit_ts", {})[path_str] = now
                        changed = True
                    if is_ui:
                        if path_str not in st["ui_files"]:
                            st["ui_files"].append(path_str)
                        st["last_ui_edit_ts"] = now
                        st.setdefault("file_edit_ts", {})[path_str] = now
                        changed = True
            else:
                if sub_rw in ("edit_check", "quality_delta", "situational_awareness"):
                    st["last_ripwire_ts"] = now
                    changed = True
                # NEW-06: Credit ripwire repo/path recon so guard_upstream_ui_write respects ripwire-first navigation!
                rargs = raw_args.get("Arguments") if raw_tn == "call_mcp_tool" else args
                if isinstance(rargs, str):
                    try:
                        rargs = json.loads(rargs)
                    except Exception:
                        rargs = {}
                if isinstance(rargs, dict):
                    rcands: list[str] = []
                    if isinstance(rargs.get("path"), str) and rargs["path"].strip():
                        rcands.append(rargs["path"].strip())
                    for rp in (rargs.get("paths") or []):
                        if isinstance(rp, str) and rp.strip():
                            rcands.append(rp.strip())
                    for rp in rcands:
                        if rp not in st["read_paths"]:
                            st["read_paths"].append(rp)
                            changed = True

        elif tool_name == "mcp_agy-fast_fast_apply_edits" and not has_error:
            edits = args.get("edits")
            if isinstance(edits, str):
                try:
                    edits = json.loads(edits)
                except Exception:
                    edits = []
            cwd = str(args.get("cwd") or "")
            if isinstance(edits, list):
                for ed in edits:
                    if not isinstance(ed, dict):
                        continue
                    raw_p = str(ed.get("path") or "")
                    if not raw_p:
                        continue
                    path_str = str(Path(cwd) / raw_p) if (cwd and not Path(raw_p).is_absolute()) else raw_p
                    is_code, is_ui = _classify_path(path_str)
                    if is_code:
                        if path_str not in st["code_files"]:
                            st["code_files"].append(path_str)
                        st["last_code_edit_ts"] = now
                        st.setdefault("file_edit_ts", {})[path_str] = now
                        changed = True
                    if is_ui:
                        if path_str not in st["ui_files"]:
                            st["ui_files"].append(path_str)
                        st["last_ui_edit_ts"] = now
                        st.setdefault("file_edit_ts", {})[path_str] = now
                        changed = True
            verify_cmd = str(args.get("verify") or "")
            if verify_cmd and _is_live_exec_command(verify_cmd):
                st["last_live_run_ts"] = now
                st["last_live_cmd"] = verify_cmd
                changed = True

        elif tool_name == "mcp_agy-fast_fast_run_checks" and not has_error:
            cmds = args.get("commands") or []
            if isinstance(cmds, list):
                for entry in cmds:
                    cmd = str(entry.get("command") or "") if isinstance(entry, dict) else ""
                    if _is_live_exec_command(cmd):
                        st["last_live_run_ts"] = now
                        st["last_live_cmd"] = cmd
                        changed = True

        elif tool_name == "call_mcp_tool" and not has_error:
            srv = str(args.get("ServerName") or "").lower()
            t = str(args.get("ToolName") or "").lower()
            if srv == "ripwire" and t in ("edit_check", "quality_delta", "situational_awareness"):
                st["last_ripwire_ts"] = now
                changed = True
            elif srv in ("computer-use", "agent-computer", "plutus-browser"):
                st["last_visual_ts"] = now
                st["last_visual_path"] = f"mcp:{srv}:{t}"
                changed = True

        elif not has_error and tool_name.startswith("mcp_ripwire_"):
            sub_t = tool_name[len("mcp_ripwire_"):].lower()
            if sub_t in ("edit_check", "quality_delta", "situational_awareness"):
                st["last_ripwire_ts"] = now
                changed = True

        elif not has_error and tool_name.startswith(("mcp_plutus-browser_", "mcp_agent-computer_", "mcp_computer-use_")):
            st["last_visual_ts"] = now
            st["last_visual_path"] = f"mcp:{tool_name}"
            changed = True

        if changed:
            _save_row(con, conv_id, st)
            # Anti-Mimicry Compliance Closeout + Monotonic JEV Ticket reduction on verified live run / visual proof
            if (tool_name in ("run_command", "mcp_agy-fast_fast_run_checks") and st["last_live_run_ts"] >= now - 1.0) or (
                tool_name in ("read_file", "view_file") and st["last_visual_ts"] >= now - 1.0
            ):
                hook_adapter.record_compliance_verified(conv_id, tool_had_error=has_error, completed_task=tool_name)
    finally:
        con.close()


def evaluate_pre_tool_use_lasme(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Delegate PreToolUse Phase A ThrowArm + JEV Ticket + Escape Hatches to hook_adapter."""
    conv_id = str(payload.get("conversationId") or "").strip()
    code_dirty = False
    last_code_edit_ts = 0.0
    last_live_run_ts = 0.0
    if conv_id:
        con = _db()
        try:
            st = _get_row(con, conv_id)
            code_dirty = st["last_code_edit_ts"] > 0 and bool(st["code_files"])
            last_code_edit_ts = st["last_code_edit_ts"]
            last_live_run_ts = st["last_live_run_ts"]
        finally:
            con.close()
    return hook_adapter.evaluate_pre_tool_use_lasme(
        payload,
        code_dirty=code_dirty,
        last_code_edit_ts=last_code_edit_ts,
        last_live_run_ts=last_live_run_ts,
    )


def evaluate_post_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    """Delegate PostInvocation WatchdogBrain + Smart MemoryNudgeBrain to hook_adapter."""
    conv_id = str(payload.get("conversationId") or "").strip()
    code_dirty = False
    ui_dirty = False
    last_code_edit_ts = 0.0
    last_live_run_ts = 0.0
    last_ui_edit_ts = 0.0
    last_visual_ts = 0.0
    if conv_id:
        con = _db()
        try:
            st = _get_row(con, conv_id)
            real_ui_files = [p for p in st["ui_files"] if _classify_path(p)[1]]
            code_dirty = st["last_code_edit_ts"] > 0 and bool(st["code_files"])
            ui_dirty = st["last_ui_edit_ts"] > 0 and bool(real_ui_files)
            last_code_edit_ts = st["last_code_edit_ts"]
            last_live_run_ts = st["last_live_run_ts"]
            last_ui_edit_ts = st["last_ui_edit_ts"]
            last_visual_ts = st["last_visual_ts"]
        finally:
            con.close()
    return hook_adapter.evaluate_post_invocation(
        payload,
        code_dirty=code_dirty,
        ui_dirty=ui_dirty,
        last_code_edit_ts=last_code_edit_ts,
        last_live_run_ts=last_live_run_ts,
        last_ui_edit_ts=last_ui_edit_ts,
        last_visual_ts=last_visual_ts,
    )


def _jev_gr4_intent_fidelity_check(
    user_request: str,
    code_files: list[str],
    ui_files: list[str],
    read_paths: list[str],
) -> tuple[bool, str]:
    """GR-4 Intent-Fidelity Gate via live JEV System One (:8090 imajev-4b).

    Compares verbatim operator request X against actual modified files Y.
    Returns (passed, detail_message). Fail-open ONLY if :8090 is unreachable.
    """
    if not user_request or len(user_request.strip()) < 25:
        return True, "skip_short_request"
    # Only engage GR-4 when substantive plugin/UI/integration code was written
    touched = sorted(set(code_files + ui_files))
    if not touched:
        return True, "no_touched_files"

    touched_lines: list[str] = []
    for p in touched[-12:]:
        snippet = ""
        try:
            fp = Path(p)
            if fp.is_file():
                raw_txt = fp.read_text(encoding="utf-8", errors="replace")
                # Bug H Fix: ALWAYS send head+tail preview so bottom-of-file edits (__main__, appended entries) are visible!
                if len(raw_txt) <= 2200:
                    excerpt = raw_txt
                else:
                    excerpt = raw_txt[:1050] + " ...[middle]... " + raw_txt[-1050:]
                snippet = " | preview: " + re.sub(r"\s+", " ", excerpt).strip()
        except Exception as _exc:
            sys.stderr.write(f"[verify_gate] _jev_gr4_intent_fidelity_check: {type(_exc).__name__}: {_exc}\n")
        touched_lines.append(f"- {p}{snippet}")

    state_text = (
        "VERBATIM OPERATOR REQUEST (X):\n"
        f"{user_request.strip()[:2400]}\n\n"
        "FILES CREATED OR MODIFIED BY AGENT (Y, WITH HEAD+TAIL PREVIEW):\n"
        + "\n".join(touched_lines)
        + "\n\nUPSTREAM/SOURCE FILES INSPECTED BY AGENT BEFORE/DURING WORK:\n"
        + ("\n".join(f"- {p}" for p in read_paths[-20:]) if read_paths else "(NONE)")
    )[:11500]

    # Calibrated 3-way choice gate (GR4_INTENT_FIDELITY — require_armed_for_act=True, zero uncalibrated raw blocks!)
    from actor_store import get_gate_calibration
    from system_one_judge import extract_gr4_choice_violation_prob, q_gr4_intent_fidelity_choice, systemone_batch

    answers, bstat = systemone_batch(
        state_text,
        {"Q_GR4": q_gr4_intent_fidelity_choice()},
        gate_map={"Q_GR4": "GR4_INTENT_FIDELITY"},
        timeout_sec=4.5,
        use_cache=True,
        require_armed_for_act=True,
    )
    if bstat != "OK":
        return True, f"jev_status:{bstat}"
    ans = answers.get("Q_GR4")
    if not ans or ans.status != "OK":
        return True, f"gr4_abstained:{ans.status if ans else 'missing'}"

    ch, p_viol = extract_gr4_choice_violation_prob(ans)
    gc = get_gate_calibration("GR4_INTENT_FIDELITY")
    armed = bool(gc.get("armed", False))
    act_thr = float(gc.get("actThreshold", 0.72))
    summary = f"choice={ch}, p_viol={p_viol:.2f}, thr={act_thr:.2f}, armed={armed}"
    if ch in ("B_LOOKALIKE_SUBSTITUTION", "C_UNRELATED_DRIFT") and p_viol >= act_thr and armed:
        return (
            False,
            f"GR-4 INTENT-FIDELITY GATE (SystemOne {summary}): "
            "Your modified artifact set Y appears to substitute a custom lookalike wrapper or drift into unrelated files "
            "instead of building the operator's verbatim request X. Verify you built X (not a substitute Y), "
            "or explicitly surface any external boundary to the operator.",
        )
    return True, f"pass({summary})"


_PLAN_APPROVAL_RE = re.compile(
    r"\b(?:approved?|looks?\s+good|go\s+ahead|proceed|do\s+it|take\s+care\s+of|clean\s+.*up|execute\s+(?:the\s+)?plan)\b",
    re.I,
)


def _extract_prior_assistant_plan(transcript_path: str, max_chars: int = 1200) -> str:
    """Extract the preceding assistant plan/proposal before the latest real USER_INPUT for GR-4 approved-plan turns."""
    if not transcript_path or not Path(transcript_path).is_file():
        return ""
    try:
        import role_gate  # type: ignore

        lines = role_gate._read_tail_lines(Path(transcript_path))
        objs: list[dict[str, Any]] = []
        for ln in lines:
            try:
                o = json.loads(ln)
                if isinstance(o, dict):
                    objs.append(o)
            except Exception as _exc:
                sys.stderr.write(f"[verify_gate] _extract_prior_assistant_plan: {type(_exc).__name__}: {_exc}\n")
                continue
        last_user_idx = -1
        for i in range(len(objs) - 1, -1, -1):
            if str(objs[i].get("type") or "") != "USER_INPUT":
                continue
            src = str(objs[i].get("source") or "")
            raw = str(objs[i].get("content") or "").strip()
            if src and src not in ("USER_EXPLICIT", "USER"):
                continue
            if any(raw.startswith(pfx) for pfx in role_gate._SYSTEM_INJECTED_USER_PREFIXES):
                continue
            last_user_idx = i
            break
        if last_user_idx <= 0:
            return ""
        for j in range(last_user_idx - 1, -1, -1):
            if str(objs[j].get("source") or "") == "MODEL" and str(objs[j].get("type") or "") == "PLANNER_RESPONSE":
                txt = str(objs[j].get("content") or "").strip()
                if len(txt) >= 40:
                    return txt[:max_chars]
    except Exception as _exc:
        sys.stderr.write(f"[verify_gate] _extract_prior_assistant_plan: {type(_exc).__name__}: {_exc}\n")
    return ""


_GOAL_COMPLETE_CLAIM_RE = re.compile(
    r"(?:<!--\s*GOAL_COMPLETE\s*-->|\b(?:this\s+goal\s+is\s+(?:now\s+)?complete|goal\s+closure\s+(?:is\s+)?(?:complete|verified)|GOAL_CLOSURE_VERIFIED)\b)",
    re.I,
)


def _is_dead_or_ephemeral_ledger(ledger_path: str) -> tuple[bool, str]:
    """Return (is_dead_or_tmp, reason) for a goal_contracts.ledger_path value."""
    lp = (ledger_path or "").strip()
    if not lp:
        return True, "EMPTY_LEDGER_PATH"
    try:
        resolved = str(Path(lp).expanduser().resolve())
    except OSError:
        resolved = lp
    if resolved == "/tmp" or resolved.startswith("/tmp/") or resolved == "/var/tmp" or resolved.startswith("/var/tmp/"):
        return True, "EPHEMERAL_TMP_LEDGER"
    if not Path(resolved).is_file():
        return True, "MISSING_LEDGER_FILE"
    return False, ""


def _check_goal_closure_stop_block(conv_id: str, payload: dict[str, Any], tpath: str) -> tuple[str | None, bool]:
    """RT-03: Block Stop when goal_closure.sqlite holds a REAL live OPEN contract (non-/tmp/, existing on disk,
    phase != PHASE_Z2_LIVE_VERIFIED) and the assistant explicitly declares goal completion.
    Returns (failure_msg_or_None, has_goal_complete_token)."""
    if not conv_id:
        return None, False
    db_raw = os.environ.get("AGY_GOAL_CLOSURE_DB", "").strip()
    db_path = Path(db_raw).expanduser() if db_raw else (Path.home() / ".gemini/config/state/goal_closure.sqlite")
    if not db_path.exists():
        return None, False
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=1.5)
        try:
            rows = con.execute(
                "SELECT contract_id, project, honest_class, phase, status, ledger_path "
                "FROM goal_contracts "
                "WHERE status = 'OPEN' AND session_ids_json LIKE '%' || ? || '%' "
                "ORDER BY updated_at DESC",
                (conv_id,),
            ).fetchall()
        finally:
            con.close()
    except sqlite3.Error as exc:
        sys.stderr.write(f"[verify_gate] GOAL_CLOSURE_DB_ERROR ({db_path}): {exc}\n")
        return None, False
    if not rows:
        return None, False

    live_row = None
    for cand in rows:
        dead_or_tmp, skip_reason = _is_dead_or_ephemeral_ledger(str(cand[5] or ""))
        if dead_or_tmp:
            sys.stderr.write(
                f"[verify_gate] skipping stale/ephemeral OPEN contract {cand[0]!r} ({skip_reason}: {cand[5]!r})\n"
            )
            continue
        live_row = cand
        break
    if not live_row:
        return None, False

    cid, proj, hclass, phase, _status, _lpath = (
        str(live_row[0]),
        str(live_row[1] or "")[:120],
        str(live_row[2] or "")[:60],
        str(live_row[3] or ""),
        str(live_row[4] or ""),
        str(live_row[5] or ""),
    )
    if phase == "PHASE_Z2_LIVE_VERIFIED":
        return None, False

    final_text = str(payload.get("lastAssistantReply") or "").strip()
    if not final_text and tpath and Path(tpath).is_file():
        try:
            import role_gate  # type: ignore

            for ln in reversed(role_gate._read_tail_lines(Path(tpath))[-40:]):
                try:
                    obj = json.loads(ln)
                except json.JSONDecodeError as exc:
                    sys.stderr.write(f"[verify_gate] transcript line JSON error: {exc}\n")
                    continue
                if obj.get("type") == "PLANNER_RESPONSE" and str(obj.get("content") or "").strip():
                    final_text = str(obj.get("content") or "").strip()
                    break
        except Exception as exc:
            sys.stderr.write(f"[verify_gate] GOAL_CLOSURE_TRANSCRIPT_READ_ERROR: {exc}\n")

    # Strip fenced code blocks and inline code spans so quoting tokens in bug reports never trips Stop
    prose_only = re.sub(r"```[\s\S]*?```|`[^`\n]+`", "", final_text)
    has_token = "<!-- GOAL_COMPLETE -->" in prose_only
    if not has_token and not _GOAL_COMPLETE_CLAIM_RE.search(prose_only):
        return None, False

    return (
        f"GOAL_CLOSURE_UNVERIFIED_STOP_BLOCKED / GOAL_CLOSURE_INCOMPLETE: Active goal contract '{cid}' "
        f"(project='{proj}', class='{hclass}') is still at phase='{phase}' "
        f"(requires PHASE_Z2_LIVE_VERIFIED via live post-deploy read-back before goal closure). "
        f"Either finish verification & run `testing_lifecycle_ledger.py stamp-phase-z2`, or remove "
        f"`<!-- GOAL_COMPLETE -->` and report honest BLOCKED status."
    ), has_token


# ── GATE 3: Stop (Mechanical Launch-Commit Chokepoint) ──────────────────────
def evaluate_stop_gate(payload: dict[str, Any]) -> dict[str, Any]:
    """Return {"decision": "continue", "reason": "..."} if verification is incomplete, else {}."""
    reason = str(payload.get("terminationReason") or "")
    if reason and reason != "NO_TOOL_CALL":
        return {}
    # Native hooks.md contract: fullyIdle=False means background tasks are still running (reactive wakeup pending)
    if payload.get("fullyIdle") is False:
        return {}
    conv_id = str(payload.get("conversationId") or "").strip()
    if not conv_id:
        return {}

    con = _db()
    try:
        st = _get_row(con, conv_id)
        # Re-filter tracked UI files through current classifier so reclassified files never ghost-block
        real_ui_files = [p for p in st["ui_files"] if _classify_path(p)[1]]
        code_dirty = st["last_code_edit_ts"] > 0 and bool(st["code_files"])
        ui_dirty = st["last_ui_edit_ts"] > 0 and bool(real_ui_files)

        # Resolve current user turn timestamp + tool evidence FIRST so Stop checks scope cleanly to current-turn mutations
        last_user = str(payload.get("lastUserInput") or "").strip()
        tpath = resolve_transcript_path(payload)
        latest_req_ts = 0.0
        latest_req_step = 0
        has_turn_transcript = False
        ran_edit_this_turn = False
        if tpath:
            try:
                recent_reqs = extract_clean_user_requests(tpath, limit=2, max_chars_each=950)
                if recent_reqs:
                    has_turn_transcript = True
                    # Scope GR-4 to the CURRENT turn's verbatim request so prior-turn blocked/completed tasks never false-positive
                    last_user = str(recent_reqs[-1].get("text") or "").strip()
                    latest_req_step = int(recent_reqs[-1].get("step") or 0)
                    from datetime import datetime
                    ts_str = str(recent_reqs[-1].get("ts") or "")
                    if ts_str:
                        latest_req_ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).timestamp() - 0.1
                tc_summary, _ = hook_adapter._extract_turn_tool_evidence(tpath)
                ran_edit_this_turn = any(
                    any(
                        tok in c.lower()
                        for tok in (
                            "write_file(",
                            "edit_file(",
                            "apply_edits(",
                            "replace_file_content(",
                            "multi_replace_file_content(",
                            "replace_symbol_body(",
                            "insert_before_symbol(",
                            "insert_after_symbol(",
                        )
                    )
                    for c in tc_summary
                )
            except Exception as _exc:
                sys.stderr.write(f"[verify_gate] evaluate_stop_gate: {type(_exc).__name__}: {_exc}\n")

        fmap = st.get("file_edit_ts") or {}
        if has_turn_transcript and not ran_edit_this_turn:
            # Pure read-only Q&A / inspection turn: never ghost-attribute prior verified edits to this turn
            turn_code = []
            turn_ui = []
        elif latest_req_ts > 0.0 and fmap:
            turn_code = [p for p in st["code_files"] if float(fmap.get(p, 0.0)) >= latest_req_ts]
            turn_ui = [p for p in real_ui_files if float(fmap.get(p, 0.0)) >= latest_req_ts]
        else:
            turn_code = list(st["code_files"])
            turn_ui = list(real_ui_files)

        unverified_code = [p for p in st["code_files"] if float(fmap.get(p, st["last_code_edit_ts"])) > st["last_live_run_ts"]] if code_dirty else []
        unverified_ui = [p for p in real_ui_files if float(fmap.get(p, st["last_ui_edit_ts"])) > st["last_visual_ts"]] if ui_dirty else []
        stub_scan_targets = turn_code if (has_turn_transcript and not ran_edit_this_turn) else (
            turn_code if (latest_req_ts > 0.0 and fmap) else (unverified_code or st["code_files"])
        )

        latest_edit_ts = max(
            st["last_code_edit_ts"] if (turn_code or unverified_code) else 0.0,
            st["last_ui_edit_ts"] if (turn_ui or unverified_ui) else 0.0,
        )
        failures: list[str] = []

        # 1. Stub check (L0 AST stripper + L1 CODE_STUB_EVASION + L2 batched :8090 — scoped to current-turn edits)
        if stub_scan_targets:
            stubs = scan_stubs_on_disk(stub_scan_targets, conv_id=conv_id)
            if stubs:
                failures.append(
                    "STUB GATE: Unimplemented stubs detected on disk: "
                    + ", ".join(stubs)
                    + ". Replace every stub with real working implementation."
                )

        # 2. GR-2 Run-Question check (strictly scoped to THIS turn's code edits when transcript is present;
        #    never ghost-bounce a read-only follow-up reply over a stale prior-turn edit!)
        active_code_targets = turn_code if has_turn_transcript else st["code_files"]
        if code_dirty and active_code_targets and st["last_live_run_ts"] < st["last_code_edit_ts"]:
            names = ", ".join(Path(p).name for p in active_code_targets[-5:])
            failures.append(
                f"GR-2 RUN-QUESTION GATE: You edited executable code ({names}) without executing the real "
                "running artifact after your last edit (syntax checks like tsc/py_compile/node --check do NOT count). "
                "Run the actual program/server/CLI, test failure + happy paths, and verify real outputs."
            )

        # 3. Vision-in-the-Loop check (strictly scoped to THIS turn's UI edits when transcript is present)
        active_ui_targets = turn_ui if has_turn_transcript else real_ui_files
        if ui_dirty and active_ui_targets and st["last_visual_ts"] < st["last_ui_edit_ts"]:
            names = ", ".join(Path(p).name for p in active_ui_targets[-5:])
            failures.append(
                f"VISION-IN-THE-LOOP GATE: You edited UI/visual files ({names}) without rendering the live output, "
                "capturing a screenshot/PNG, and opening it yourself via read_file after your last edit. "
                "Render it, inspect the actual pixels for overlap/clipping/contrast/errors, and fix defects natively."
            )

        # 4. GR-4 Intent-Fidelity Gate (advisory telemetry-only: uncalibrated 4B drift scores caused
        #    repeated false Stop bounces on normal multi-turn follow-ups; log to gate_events, never bounce Stop)
        if not failures and (turn_code or turn_ui) and os.environ.get("AGY_ENABLE_GR4_BLOCK") == "1":
            if last_user and not last_user.startswith("Error: The stream was interrupted"):
                gr4_user_x = last_user
                if tpath and len(last_user) < 550 and _PLAN_APPROVAL_RE.search(last_user):
                    prior_plan = _extract_prior_assistant_plan(tpath, max_chars=1200)
                    if prior_plan:
                        gr4_user_x = f"{last_user}\n\n[PRIOR_APPROVED_PLAN_CONTEXT]\n{prior_plan}"
                ok_gr4, gr4_msg = _jev_gr4_intent_fidelity_check(
                    gr4_user_x, turn_code[-6:], turn_ui[-6:], st.get("read_paths", [])
                )
                if not ok_gr4:
                    _log_event(con, conv_id, "GR4_INTENT_ADVISORY", gr4_msg)
                else:
                    _log_event(con, conv_id, "GR4_INTENT_PASS", gr4_msg)

        # 5. GR-5/GR-6/GR-7 Adversarial Zero-Trust Deliverable Audit (pass turn-scoped mutation flag!)
        # Bug #5a + Bug G Fix: Skip GR-7b ONLY when Stop Phase-2 passed for THIS SAME user turn (req:<step>:)
        # and no newer code/UI edits occurred since stop_review_state.updated_at.
        skip_gr7b_post_review = False
        try:
            srr = con.execute(
                "SELECT last_review_passed_sig, updated_at FROM stop_review_state WHERE conv_id=?",
                (conv_id,),
            ).fetchone()
            passed_sig = str(srr[0] or "").strip() if srr else ""
            same_turn_ok = (latest_req_step <= 0) or passed_sig.startswith(f"req:{latest_req_step}:")
            if srr and passed_sig and same_turn_ok and float(srr[1] or 0.0) >= latest_edit_ts:
                skip_gr7b_post_review = True
        except Exception:
            skip_gr7b_post_review = False

        st_for_zt = {
            **st,
            "turn_code_files": turn_code,
            "turn_ui_files": turn_ui,
            "skip_gr7b": skip_gr7b_post_review,
        }
        zt_failures = hook_adapter.evaluate_zero_trust_stop_audit(payload, st_for_zt)
        if zt_failures:
            failures.extend(zt_failures)
            if latest_edit_ts <= 0.0:
                # Scope bounce cap per user turn when no code files were edited
                latest_edit_ts = float(int(time.time() // 600))

        # 6. RT-03 Goal Closure PHASE_Z2 Stop Gate (decoupled from MAX_BOUNCES=2 silent pass!)
        gc_fail, has_gc_token = _check_goal_closure_stop_block(conv_id, payload, tpath)
        if gc_fail:
            failures.append(gc_fail)
            if latest_edit_ts <= 0.0:
                latest_edit_ts = float(int(time.time() // 600))

        if not failures:
            return {}

        # Anti-loop circuit breaker (max 2 forced bounces per edit timestamp; RT-03 goal closure escalates on bounce >= 3)
        if abs(st["bounce_edit_ts"] - latest_edit_ts) < 0.001:
            bounces = st["bounce_count"]
        else:
            bounces = 0

        if gc_fail and has_gc_token and bounces >= MAX_BOUNCES:
            _log_event(con, conv_id, "ESCALATED_BLOCKED_OPERATOR_REQUIRED", gc_fail)
            return {
                "decision": "continue",
                "reason": (
                    "ESCALATED_BLOCKED_OPERATOR_REQUIRED: Active goal contract has NOT reached PHASE_Z2_LIVE_VERIFIED. "
                    "You may NOT silently close the goal with `<!-- GOAL_COMPLETE -->`. Remove `<!-- GOAL_COMPLETE -->` "
                    "and explicitly report honest BLOCKED status with exact failing artifacts to the operator."
                ),
            }

        if bounces >= MAX_BOUNCES:
            _log_event(con, conv_id, "UNVERIFIED_HANDOFF_CAP", " | ".join(failures))
            return {}

        st["bounce_edit_ts"] = latest_edit_ts
        st["bounce_count"] = bounces + 1
        _save_row(con, conv_id, st)
        _log_event(con, conv_id, f"STOP_BLOCKED_BOUNCE_{bounces + 1}", " | ".join(failures))

        msg = (
            f"[MECHANICAL VERIFICATION GATE BLOCKED STOP — Attempt {bounces + 1}/{MAX_BOUNCES}]\n"
            + "\n".join(f"- {f}" for f in failures)
            + "\nDo NOT declare done or hand off until every item above is resolved with execution/visual evidence."
        )
        return {"decision": "continue", "reason": msg}
    except Exception as exc:
        # Fail-open on unexpected hook internal errors so we never brick the harness, BUT always log loudly!
        log_hook_error("Stop", "verify_gate.evaluate_stop_gate", exc)
        return {}
    finally:
        con.close()

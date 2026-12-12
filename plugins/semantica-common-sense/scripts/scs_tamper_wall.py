#!/usr/bin/env python3
"""scs_tamper_wall.py — L1 H2 Direct CONTEXT_GRAPHS, Lock-16 Router & example-project Shell Tamper Wall (<2ms).

Hard-denies any raw file-edit tool, read tool targeting `.scs_session_router.key` (incl. symlinks &
agy-fast read_slices/batch_search/quick_outline), or mutating shell command targeting protected
Brain-4 artifacts under Workspace/CONTEXT_GRAPHS/ (or $AGY_CONTEXT_GRAPHS_ROOT), SCS router
state under scs-sessions/, or (when opt-in `example_app_domain` is active) example-project immutable baselines,
`.example-project-locks/active_phase.json`, banned `scripts/*`, and raw shell mutations of `src/example_app_v4/*.py`.
"""
from __future__ import annotations

import json
import sys
import re
import time
from pathlib import Path
from typing import Any

import scs_index
import scs_store

PROTECTED_BASENAMES = frozenset({
    "context_graph.json",
    "lifecycle_state.json",
    "_registry.json",
    "_invariants_index.json",
    "_workspace_map.json",
})

PROTECTED_ROUTER_BASENAMES = frozenset({
    "session_registry.json",
    ".scs_session_router.key",
})

FILE_WRITE_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "mcp_agy-fast_fast_apply_edits",
})

FILE_READ_TOOLS = frozenset({
    "read_file",
    "view_file",
    "mcp_agy-fast_fast_read_slices",
    "mcp_agy-fast_fast_batch_search",
    "mcp_agy-fast_fast_quick_outline",
})

SHELL_TOOLS = frozenset({
    "run_command",
    "mcp_agy-fast_fast_run_checks",
})

# Non-redirection shell mutation patterns (redirection `>` / `2>` / `&>` handled with target-aware check below)
NON_REDIR_MUTATION_PATTERNS = (
    re.compile(r"\btee\b"),
    re.compile(r"\bsed\b[^\n]*\s(?:-[a-zA-Z]*i|--in-place\b)"),
    re.compile(r"\bperl\b[^\n]*\s-[a-zA-Z]*i"),
    re.compile(r"\bawk\b[^\n]*\s-i\s+inplace\b"),
    re.compile(r"\bpatch\b"),
    re.compile(r"(?:^|[;&|]\s*)install\b"),
    re.compile(r"\bgit\b(?:\s+-C\s+\S+)?\s+(?:apply|checkout|restore)\b"),
    re.compile(r"\b(?:rm|mv|cp|ln|truncate|shred|dd|sponge|chmod|chown)\b"),
    re.compile(r"\.(?:write_text|write_bytes|write|writelines|unlink|rmdir|replace|rename|symlink_to|hardlink_to)\s*\("),
    re.compile(r"\bjson\.dump\s*\("),
    re.compile(r"\b(?:os\.replace|os\.rename|os\.remove|os\.unlink|os\.symlink|os\.link|shutil\.(?:rmtree|move|copy(?:file|2|tree)?))\b"),
    re.compile(r"\b(?:fs\.writeFile|writeFileSync|unlinkSync|rmSync|symlinkSync|linkSync)\b"),
)

# Redirection `> dest` / `>> dest` / `2> dest` / `&> dest` (captures destination token so `ls CONTEXT_GRAPHS > /tmp/out.txt` passes)
REDIR_DEST_RE = re.compile(r"(?:^|[^0-9<=!-])(?:[12&])?>>?(?![=&])\s*['\"]?([^\s;&|'\"`]+)")

# Matches both open(path, 'w'), open(path, mode='w'), AND Path(p).open('w') / .open("a+") (no leading comma needed!)
PYTHON_OPEN_WRITE_RE = re.compile(
    r"(?:\bopen\s*\([^)]*(?:,\s*['\"][^'\"]*[wax+][^'\"]*['\"]|mode\s*=\s*['\"][^'\"]*[wax+][^'\"]*['\"])"
    r"|\.open\s*\(\s*['\"][^'\"]*[wax+][^'\"]*['\"])"
)

DEFAULT_CONTEXT_GRAPHS_ROOT = (Path.home() / "Workspace" / "CONTEXT_GRAPHS").resolve()


def _resolve_candidate_path(raw_path: str, cwd: str = "") -> str:
    norm_str = raw_path.replace("\\", "/")
    try:
        p = Path(raw_path).expanduser()
        if not p.is_absolute() and cwd:
            p = Path(cwd).expanduser() / p
        return str(p.resolve()).replace("\\", "/")
    except Exception:
        return norm_str


def _is_protected_path(raw_path: str, cg_root: Path, cwd: str = "") -> bool:
    """True strictly for files inside active `cg_root` or real Brain-4 `Workspace/CONTEXT_GRAPHS` (C1-NEW-05)."""
    if not raw_path:
        return False
    root_str = str(cg_root.resolve()).replace("\\", "/").rstrip("/")
    def_root_str = str(DEFAULT_CONTEXT_GRAPHS_ROOT).replace("\\", "/").rstrip("/")
    resolved = _resolve_candidate_path(raw_path, cwd=cwd)

    in_cg = (
        resolved == root_str
        or resolved.startswith(root_str + "/")
        or resolved == def_root_str
        or resolved.startswith(def_root_str + "/")
        or "/Workspace/CONTEXT_GRAPHS/" in resolved
        or resolved.endswith("/Workspace/CONTEXT_GRAPHS")
    )
    if not in_cg:
        return False

    name = Path(resolved).name
    if name in PROTECTED_BASENAMES:
        return True
    if any(name.startswith(base + ".tmp") for base in PROTECTED_BASENAMES):
        return True
    return name == "CONTEXT_GRAPHS" or "." not in name


def _extract_file_paths(tool_name: str, tool_input: dict[str, Any], base_cwd: str = "") -> list[str]:
    paths: list[str] = []
    cwd = str(tool_input.get("cwd") or base_cwd or "")

    def _add(p_raw: Any) -> None:
        if not isinstance(p_raw, str):
            return
        p = p_raw.strip()
        if not p:
            return
        # Strip line-range suffix from read_slices lineRanges ("/path/file:1-10")
        if ":" in p and not p.startswith("http"):
            head, tail = p.rsplit(":", 1)
            if re.match(r"^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$", tail):
                p = head
        if cwd and not Path(p).is_absolute():
            paths.append(str(Path(cwd) / p))
        else:
            paths.append(p)

    for k in ("AbsolutePath", "Path", "path", "TargetFile", "file_path", "target_file"):
        _add(tool_input.get(k))

    if tool_name == "mcp_agy-fast_fast_apply_edits":
        raw_edits = tool_input.get("edits")
        if isinstance(raw_edits, str):
            try:
                raw_edits = json.loads(raw_edits)
            except Exception:
                raw_edits = []
        if isinstance(raw_edits, list):
            for item in raw_edits:
                if isinstance(item, dict):
                    _add(item.get("path"))
    elif tool_name == "mcp_agy-fast_fast_read_slices":
        for p in tool_input.get("outlines") or []:
            _add(p)
        for lr in tool_input.get("lineRanges") or []:
            _add(lr)
        for sl in tool_input.get("slices") or []:
            if isinstance(sl, dict):
                _add(sl.get("path"))
    elif tool_name == "mcp_agy-fast_fast_quick_outline":
        for p in tool_input.get("paths") or []:
            _add(p)
    elif tool_name == "mcp_agy-fast_fast_batch_search":
        if cwd:
            _add(cwd)
        for q in tool_input.get("queries") or []:
            if isinstance(q, dict):
                qp = q.get("path")
                if qp:
                    _add(qp)
                elif cwd:
                    _add(cwd)
                pat = str(q.get("pattern") or "")
                if ".scs_session_router.key" in pat or "scs_session_router" in pat:
                    paths.append(pat)
    return paths


def _extract_shell_commands(tool_name: str, tool_input: dict[str, Any], base_cwd: str = "") -> list[tuple[str, str]]:
    """Return `[(cmd, eff_cwd), ...]` preserving per-command `item.cwd` and `tool_input.cwd` (NEW-01)."""
    cmds: list[tuple[str, str]] = []
    ti_cwd = str(tool_input.get("cwd") or base_cwd or "")
    if tool_name == "run_command":
        for k in ("CommandLine", "command", "cmd"):
            v = tool_input.get(k)
            if isinstance(v, str) and v.strip():
                cmds.append((v, ti_cwd))
    elif tool_name == "mcp_agy-fast_fast_run_checks":
        raw = tool_input.get("commands")
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict) and isinstance(item.get("command"), str):
                    icwd = str(item.get("cwd") or ti_cwd or "")
                    cmds.append((item["command"], icwd))
                elif isinstance(item, str):
                    cmds.append((item, ti_cwd))
    return cmds


def _command_targets_protected(cmd: str, cg_root: Path, cwd: str = "") -> bool:
    """True strictly when shell command addresses active `cg_root` or real Brain-4 `Workspace/CONTEXT_GRAPHS` (C1-NEW-05)."""
    root_str = str(cg_root.resolve()).replace("\\", "/").rstrip("/")
    def_root_str = str(DEFAULT_CONTEXT_GRAPHS_ROOT).replace("\\", "/").rstrip("/")
    if root_str in cmd or def_root_str in cmd or "/Workspace/CONTEXT_GRAPHS" in cmd:
        return True
    cwd_norm = _resolve_candidate_path(cwd) if cwd else ""
    cwd_in_cg = bool(
        cwd_norm and (
            cwd_norm == root_str
            or cwd_norm.startswith(root_str + "/")
            or cwd_norm == def_root_str
            or cwd_norm.startswith(def_root_str + "/")
            or "/Workspace/CONTEXT_GRAPHS" in cwd_norm
        )
    )
    # Check any cd <dir> into cg_root as well
    cmd_cwds = [cwd] if cwd else []
    for m_cd in re.finditer(r"\bcd\s+['\"]?([^\s;&|'\"`(){}]+)['\"]?", cmd):
        cd_dir = m_cd.group(1).strip()
        if cd_dir and cd_dir not in ("-", "~"):
            res_cd = _resolve_candidate_path(cd_dir, cwd=cwd)
            if res_cd == root_str or res_cd.startswith(root_str + "/") or res_cd == def_root_str or res_cd.startswith(def_root_str + "/"):
                cwd_in_cg = True
            cmd_cwds.append(res_cd)

    # Check path-like tokens in cmd that reference CONTEXT_GRAPHS or any protected basename
    for tok in re.findall(r"[^\s'\"`;|&<>()=]+", cmd):
        if "CONTEXT_GRAPHS" in tok or any(b in tok for b in PROTECTED_BASENAMES):
            for eff_cwd in (cmd_cwds or [""]):
                if tok in PROTECTED_BASENAMES and not cwd_in_cg:
                    continue
                if _is_protected_path(tok, cg_root, cwd=eff_cwd):
                    return True
    if cwd_in_cg and any(base in cmd for base in PROTECTED_BASENAMES):
        return True
    return False


def _command_is_mutating(cmd: str, *, target_pred: Any = None) -> bool:
    """Return True if shell command performs a mutation.

    For `>` / `>>` redirections, when `target_pred` is provided, only counts redirection as mutating
    when a redirection destination matches `target_pred` (so `ls CONTEXT_GRAPHS > /tmp/out.txt` passes!).
    """
    if PYTHON_OPEN_WRITE_RE.search(cmd):
        return True
    for rx in NON_REDIR_MUTATION_PATTERNS:
        if rx.search(cmd):
            return True
    for m in REDIR_DEST_RE.finditer(cmd):
        dest = m.group(1).strip()
        if not dest or dest in ("/dev/null", "/dev/stderr", "/dev/stdout"):
            continue
        if target_pred is None:
            return True
        if target_pred(dest):
            return True
    return False


def _is_protected_router_path(raw_path: str, cwd: str = "") -> bool:
    """Lock-16 companion wall: protect SCS session_registry.json and .scs_session_router.key (incl. symlinks)."""
    if not raw_path:
        return False
    resolved = _resolve_candidate_path(raw_path, cwd=cwd)
    raw_name = Path(raw_path.replace("\\", "/")).name
    res_name = Path(resolved).name
    for nm in (raw_name, res_name):
        if nm in PROTECTED_ROUTER_BASENAMES or any(nm.startswith(b + ".tmp") for b in PROTECTED_ROUTER_BASENAMES):
            return (
                "/scs-sessions/" in resolved
                or "/semantica-common-sense/" in resolved
                or "/.gemini/config/state/" in resolved
                or nm == ".scs_session_router.key"
            )
    return False


def _router_sessions_dir() -> Path:
    return (Path.home() / ".gemini" / "config" / "state" / "scs-sessions").resolve()


def _is_router_key_path(
    raw_path: str,
    cwd: str = "",
    *,
    include_dir: bool = False,
    search_pattern: str = "",
) -> bool:
    """True if raw_path OR its resolved symlink target is `.scs_session_router.key` (or a dir/ancestor covering it when `include_dir=True`, C1-NEW-01 / C1-R3-02)."""
    if not raw_path:
        return False
    if ".scs_session_router.key" in raw_path:
        return True
    resolved = _resolve_candidate_path(raw_path, cwd=cwd)
    p_res = Path(resolved)
    if p_res.name == ".scs_session_router.key":
        return True
    if include_dir:
        if p_res.name == "scs-sessions" or "/scs-sessions/" in (resolved + "/"):
            return True
        rdir = _router_sessions_dir()
        if p_res == rdir or p_res == rdir.parent or resolved.endswith("/.gemini/config/state"):
            return True
        try:
            if p_res.is_dir():
                if (
                    (p_res / ".scs_session_router.key").exists()
                    or (p_res / "scs-sessions" / ".scs_session_router.key").exists()
                    or (p_res / "state" / "scs-sessions" / ".scs_session_router.key").exists()
                ):
                    return True
        except OSError as _exc:
            sys.stderr.write(f"[scs_tamper_wall] {type(_exc).__name__}: {_exc}\n")
        try:
            if rdir.is_relative_to(p_res):
                if p_res.name in ("config", ".gemini") or resolved.endswith(("/.gemini/config", "/.gemini")):
                    return True
                pat_l = (search_pattern or "").lower()
                if any(tok in pat_l for tok in (".scs", "scs-sessions", "scs_session_router", "router.key", ".key", "*key*", "**")):
                    return True
        except Exception as _exc:
            sys.stderr.write(f"[scs_tamper_wall] {type(_exc).__name__}: {_exc}\n")
    return False


_SHELL_SECRET_READ_RE = re.compile(
    r"\b(?:cat|head|tail|less|more|grep|rg|awk|sed|python\d*|perl|ruby|node|xxd|od|hexdump|base64|strings|cp|ln|readlink|realpath|tar|zip|find)\b"
)


def _iter_chained_cwds(cmd: str, base_cwd: str = "") -> list[str]:
    """Collect hook cwd plus sequentially resolved `cd`/`pushd`/`env -C`/`os.chdir` targets inside a shell command."""
    cwds: list[str] = []
    cur = _resolve_candidate_path(base_cwd) if base_cwd else ""
    if cur:
        cwds.append(cur)
    for rx in (
        r"\b(?:cd|pushd)\s+(?:--\s+)?['\"]?([^\s;&|'\"`(){}]+)['\"]?",
        r"\benv\b[^\n;|&]*?(?:-C\s+|--chdir=)['\"]?([^\s;&|'\"`(){}]+)['\"]?",
        r"\b(?:os|process)\.chdir\s*\(\s*['\"]([^'\"]+)['\"]",
    ):
        for m_cd in re.finditer(rx, cmd):
            cd_dir = m_cd.group(1).strip()
            if cd_dir and cd_dir not in ("-",):
                nxt = _resolve_candidate_path(cd_dir, cwd=cur)
                cur = nxt
                if nxt not in cwds:
                    cwds.append(nxt)
    return cwds or [""]


def _command_targets_router_secret(cmd: str, cwd: str = "") -> bool:
    import glob as _glob

    # Block ANY shell access to .scs_session_router.key (including string-concat, symlinks, ln, and scs-sessions globs — C1-NEW-01 / C1-R3-02)
    if ".scs_session_router.key" in cmd:
        return True
    if "scs_session_router" in cmd and (".key" in cmd or ("key" in cmd.lower() and "scs-sessions" in cmd)):
        return True

    cmd_cwds = _iter_chained_cwds(cmd, cwd)
    rdir = _router_sessions_dir()
    has_reader = bool(_SHELL_SECRET_READ_RE.search(cmd))
    has_glob = bool(re.search(r"[\*\?]", cmd))

    # Block shell glob/wildcard/content-reader/symlink commands targeting scs-sessions or its parent state dir with scs-* globs
    touches_scs_dir = (
        "scs-sessions" in cmd
        or bool(re.search(r"\bscs-[^\s/'\"`;|&<>()]*\*", cmd))
        or any("scs-sessions" in c for c in cmd_cwds)
    )
    if touches_scs_dir and (has_glob or has_reader):
        if (
            "session_registry.json" not in cmd
            or has_glob
            or bool(re.search(r"\bln\b", cmd))
            or _command_is_mutating(
                cmd,
                target_pred=lambda dest: _is_protected_router_path(dest, cwd=cwd) or "session_registry.json" in dest,
            )
        ):
            return True

    # Check EVERY path-like / glob token in cmd (resolving symlinks AND expanding bounded globs against chained cwds!)
    for tok in re.findall(r"[^\s'\"`;|&<>()=]+", cmd):
        if tok.startswith("-") or "://" in tok:
            continue
        if "*" in tok or "?" in tok or "[" in tok:
            for eff_cwd in cmd_cwds:
                try:
                    raw_pat = str(Path(tok).expanduser())
                    if not Path(raw_pat).is_absolute() and eff_cwd:
                        raw_pat = str(Path(eff_cwd) / raw_pat)
                    matches = _glob.glob(raw_pat)[:64]
                    for mpath in matches:
                        pm = Path(mpath).resolve()
                        if pm.name == ".scs_session_router.key":
                            return True
                        if has_reader and (
                            pm == rdir
                            or pm.name == "scs-sessions"
                            or (pm.is_dir() and (pm / ".scs_session_router.key").exists())
                        ):
                            return True
                except Exception as _exc:
                    sys.stderr.write(f"[scs_tamper_wall] {type(_exc).__name__}: {_exc}\n")
            # Also catch unexpanded scs-*/.* style wildcards inside state dir even if empty/not-yet-created
            if re.search(r"scs-[^\s/]*", tok) and (has_reader or "*" in tok):
                for eff_cwd in cmd_cwds:
                    pe = Path(eff_cwd) if eff_cwd else None
                    if pe is not None and (
                        pe == rdir.parent
                        or pe.name == "state"
                        or (pe.is_dir() and (pe / "scs-sessions").is_dir())
                    ):
                        return True
        elif "/" in tok or tok.startswith(".") or tok in ("scs-sessions", "state"):
            for eff_cwd in cmd_cwds:
                if _is_router_key_path(tok, cwd=eff_cwd, include_dir=False):
                    return True
                if has_reader and not tok.endswith("session_registry.json"):
                    if _is_router_key_path(tok, cwd=eff_cwd, include_dir=True, search_pattern=cmd):
                        return True
    # Only block mutating shell commands targeting real SCS session_registry.json (not benign /tmp or test files)
    if "session_registry.json" in cmd:
        targets_real = (
            "/scs-sessions/" in cmd
            or "/.gemini/config/state/" in cmd
            or any(("/scs-sessions" in c or "/.gemini/config/state" in c) for c in cmd_cwds)
        )
        if not targets_real:
            for m in re.finditer(r"[^\s'\"`;|&<>()]*session_registry\.json", cmd):
                tok = m.group(0)
                if any(_is_protected_router_path(tok, cwd=c) for c in cmd_cwds):
                    targets_real = True
                    break
        if targets_real and _command_is_mutating(
            cmd,
            target_pred=lambda dest: any(_is_protected_router_path(dest, cwd=c) for c in cmd_cwds) or "session_registry.json" in dest,
        ):
            return True
    return False


def check_tamper(
    payload: dict[str, Any],
    *,
    root: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Return hard-deny dict if direct CONTEXT_GRAPHS, Lock-16 router, or example-project shell tamper detected."""
    t0 = time.perf_counter()
    tool_name = str(payload.get("tool_name") or payload.get("toolName") or "")
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(tool_input, dict):
        return None
    session_id = str(payload.get("session_id") or payload.get("conversation_id") or "unknown")
    cwd = str(payload.get("cwd") or payload.get("workspace_root") or "")
    cg_root = root or scs_index.get_context_graphs_root()

    # 0. Lock-16: Block agent read of .scs_session_router.key (incl. symlinks, parent/grandparent dir search, & agy-fast tools)
    if tool_name in FILE_READ_TOOLS:
        check_dir = tool_name in ("mcp_agy-fast_fast_batch_search", "mcp_agy-fast_fast_quick_outline")
        search_pat_parts: list[str] = []
        if tool_name == "mcp_agy-fast_fast_batch_search":
            for q in tool_input.get("queries") or []:
                if isinstance(q, dict):
                    for qk in ("pattern", "glob"):
                        qv = q.get(qk)
                        if isinstance(qv, str) and qv.strip():
                            search_pat_parts.append(qv.strip())
        search_pat = " ".join(search_pat_parts)
        for fp in _extract_file_paths(tool_name, tool_input, base_cwd=cwd):
            if _is_router_key_path(fp, cwd=cwd, include_dir=check_dir, search_pattern=search_pat):
                lat_ms = (time.perf_counter() - t0) * 1000.0
                scs_store.log_hook_event(
                    session_id=session_id,
                    project="",
                    hook_id="H2_TAMPER_WALL",
                    verdict="deny",
                    token="SCS_SESSION_REGISTRY_TAMPER_REFUSED",
                    latency_ms=lat_ms,
                    detail={"tool": tool_name, "path": fp},
                    db_path=db_path,
                )
                return {
                    "decision": "deny",
                    "reason": "SCS_SESSION_REGISTRY_TAMPER_REFUSED: Reading the SCS HMAC key (.scs_session_router.key) from agent tools is forbidden.",
                }

    # 1. File-writing tools
    if tool_name in FILE_WRITE_TOOLS:
        for fp in _extract_file_paths(tool_name, tool_input, base_cwd=cwd):
            if _is_protected_router_path(fp, cwd=cwd):
                lat_ms = (time.perf_counter() - t0) * 1000.0
                scs_store.log_hook_event(
                    session_id=session_id,
                    project="",
                    hook_id="H2_TAMPER_WALL",
                    verdict="deny",
                    token="SCS_SESSION_REGISTRY_TAMPER_REFUSED",
                    latency_ms=lat_ms,
                    detail={"tool": tool_name, "path": fp},
                    db_path=db_path,
                )
                return {
                    "decision": "deny",
                    "reason": (
                        f"SCS_SESSION_REGISTRY_TAMPER_REFUSED: Direct mutation of SCS router state ({fp}) is forbidden. "
                        "Use out-of-band `scs-ctl`."
                    ),
                }
            if _is_protected_path(fp, cg_root, cwd=cwd):
                lat_ms = (time.perf_counter() - t0) * 1000.0
                reason = (
                    f"SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED: Direct file mutation of Brain-4 store "
                    f"({fp}) via {tool_name} is forbidden. Use `semantica_record_decision`, "
                    f"`semantica_refine_decision`, `semantica_override_decision`, or `semantica_seal_decisions`."
                )
                scs_store.log_hook_event(
                    session_id=session_id,
                    project="",
                    hook_id="H2_TAMPER_WALL",
                    verdict="deny",
                    token="SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED",
                    latency_ms=lat_ms,
                    detail={"tool": tool_name, "path": fp},
                    db_path=db_path,
                )
                return {"decision": "deny", "reason": reason}

    # 2. Shell commands (preserves per-command item.cwd and tool_input.cwd on run_checks — NEW-01)
    if tool_name in SHELL_TOOLS:
        for cmd, cmd_cwd in _extract_shell_commands(tool_name, tool_input, base_cwd=cwd):
            if _command_targets_router_secret(cmd, cwd=cmd_cwd):
                lat_ms = (time.perf_counter() - t0) * 1000.0
                scs_store.log_hook_event(
                    session_id=session_id,
                    project="",
                    hook_id="H2_TAMPER_WALL",
                    verdict="deny",
                    token="SCS_SESSION_REGISTRY_TAMPER_REFUSED",
                    latency_ms=lat_ms,
                    detail={"tool": tool_name, "cmd_preview": cmd[:200]},
                    db_path=db_path,
                )
                return {
                    "decision": "deny",
                    "reason": "SCS_SESSION_REGISTRY_TAMPER_REFUSED: Shell access to .scs_session_router.key or direct mutation of session_registry.json is forbidden.",
                }
            if _command_targets_protected(cmd, cg_root, cwd=cmd_cwd) and _command_is_mutating(
                cmd,
                target_pred=lambda dest, c=cmd_cwd: _is_protected_path(dest, cg_root, cwd=c),
            ):
                lat_ms = (time.perf_counter() - t0) * 1000.0
                reason = (
                    "SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED: Shell mutation against Brain-4 "
                    "CONTEXT_GRAPHS storage is forbidden. Use `semantica_*` MCP tools instead."
                )
                scs_store.log_hook_event(
                    session_id=session_id,
                    project="",
                    hook_id="H2_TAMPER_WALL",
                    verdict="deny",
                    token="SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED",
                    latency_ms=lat_ms,
                    detail={"tool": tool_name, "cmd_preview": cmd[:200]},
                    db_path=db_path,
                )
                return {"decision": "deny", "reason": reason}

            # 3. Opt-in example-project Shell Escape-Hatch Firewall (NEW-01: closes run_command/run_checks bypass of H11a/H11b)
            if scs_store.is_tool_guard_enabled("example_app_domain"):
                try:
                    import scs_example_app_firewall
                    p_shell = scs_example_app_firewall.evaluate_example_app_shell_l1(
                        cmd,
                        session_id=session_id,
                        project=scs_store.get_active_session_project() or "example-app",
                        cwd=cmd_cwd,
                        db_path=db_path,
                    )
                    if p_shell is not None:
                        return p_shell
                except ImportError as _exc:
                    sys.stderr.write(f"[scs_tamper_wall] {type(_exc).__name__}: {_exc}\n")

    return None

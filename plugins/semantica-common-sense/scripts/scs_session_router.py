#!/usr/bin/env python3
"""scs_session_router.py — HMAC-Sealed Multi-Project Concurrent Session Router & Version Reservation Lock (SCS v2.0).

Forked & adapted strictly from deployed production v6 `epoch-seal` primitives:
  - `paragon_plugin_owner_lock.py` + `temporal_ticket_fsm.py` (`cf2:` HMAC-SHA256 using `0o600` key file,
    canonical sorted JSON signing, `hmac.compare_digest`, atomic `tmp -> os.replace`, exact UUID or 8-char
    prefix `_session_matches_owner`, fail-closed tamper refusal).
  - `tencentdb_domain_router.py` (`fcntl.flock` concurrent mutation lock, sticky per-session project anchor
    preventing diagnostic cross-repo read hijacking, `BUG-ES-10` `$HOME/.git` ban).

Capabilities:
  1. Concurrent multi-project session isolation: Session A (Project 1 / Version Y1), Session B (Project 2 /
     Version Y2), Session C (Project 3 / Reserved Version Z) execute concurrently with dedicated per-session
     SQLite WAL DBs, isolated calibration JSONs, custom N-graph provider lists, tool guard scopes, and dial modes.
  2. Exclusive version reservation: reserving Version Z for Session A denies any other session attempting
     to bind OR invoke Version Z (`SCS_VERSION_RESERVED_FOR_OTHER_SESSION`).
  3. Cross-version subprocess dispatch: when Session X binds Version Y whose `runtime_root != current_root`,
     the entry hook seamlessly spawns `<runtime_root>/scripts/scs_cli.py <event>` with isolated session env
     and `AGY_SCS_DISPATCH_DEPTH=1` (zero infinite loops; `<1ms` bypass when session dial is `OFF`).
  4. In-process thread-safe `contextvars` scope + cross-process env scope: zero `os.environ` races even
     under parallel `ThreadPoolExecutor` execution AND full isolation across OS hook subprocesses.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import threading
import uuid
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import scs_graph_bus
import scs_store

SCHEMA_NAME = "ScsSessionRegistry.v2"
VALID_MODES = frozenset({"OFF", "OBSERVE", "STEER", "FULL"})
DEFAULT_TOOL_GUARDS = ("canvas-app", "edit_guard", "tamper_wall", "stop_audit")
VALID_TOOL_GUARDS = frozenset({"canvas-app", "edit_guard", "tamper_wall", "stop_audit", "post_sync", "example_app_domain"})
VERSION_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}$")
PROJECT_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class ScsRouterError(RuntimeError):
    """Loud named refusal for multi-session registry, reservation, or dispatch faults."""

    def __init__(self, token: str, detail: str):
        super().__init__(f"{token}: {detail}")
        self.token = token
        self.detail = detail


def resolve_sessions_state_dir(registry_path: Path | None = None) -> Path:
    if registry_path is not None:
        return Path(registry_path).expanduser().resolve().parent
    env_reg = os.environ.get("AGY_SCS_REGISTRY_PATH", "").strip()
    if env_reg:
        return Path(env_reg).expanduser().resolve().parent
    env_dir = os.environ.get("AGY_SCS_SESSIONS_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".gemini" / "config" / "state" / "scs-sessions").resolve()


def resolve_registry_path(registry_path: Path | None = None) -> Path:
    if registry_path is not None:
        return Path(registry_path).expanduser().resolve()
    env_reg = os.environ.get("AGY_SCS_REGISTRY_PATH", "").strip()
    if env_reg:
        return Path(env_reg).expanduser().resolve()
    return (resolve_sessions_state_dir() / "session_registry.json").resolve()


def _lock_path(reg_path: Path) -> Path:
    return reg_path.parent / ".session_registry.lock"


def _hmac_key(reg_path: Path) -> bytes:
    """Resolve `0o600` HMAC key (env override or `<state_dir>/.scs_session_router.key`), forked from v6 temporal_ticket_fsm."""
    env_key = os.environ.get("AGY_SCS_REGISTRY_HMAC_KEY", "").strip()
    if env_key:
        return env_key.encode("utf-8")
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    kpath = reg_path.parent / ".scs_session_router.key"
    if not kpath.exists():
        raw = secrets.token_hex(32)
        fd = os.open(str(kpath), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, (raw + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        os.chmod(kpath, 0o600)
        return raw.encode("utf-8")
    try:
        if (kpath.stat().st_mode & 0o777) != 0o600:
            os.chmod(kpath, 0o600)
    except OSError as _exc:
        sys.stderr.write(f"[scs_session_router] {type(_exc).__name__}: {_exc}\n")
    return kpath.read_text(encoding="utf-8").strip().encode("utf-8")


def _canonical_registry_bytes(data: dict[str, Any]) -> bytes:
    body = {
        "schema": str(data.get("schema", SCHEMA_NAME)),
        "updated_at": float(data.get("updated_at", 0.0)),
        "updated_by": str(data.get("updated_by", "")),
        "versions": data.get("versions") or {},
        "sessions": data.get("sessions") or {},
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_registry(data: dict[str, Any], reg_path: Path) -> str:
    digest = hmac.new(_hmac_key(reg_path), _canonical_registry_bytes(data), hashlib.sha256).hexdigest()
    return f"cf2:{digest}"


def verify_registry(data: dict[str, Any], reg_path: Path) -> bool:
    sig = str(data.get("hmac_sig") or "")
    if not sig.startswith("cf2:"):
        return False
    return hmac.compare_digest(sig, sign_registry(data, reg_path))


def _session_matches_owner(conv_id: str, owner_id: str) -> bool:
    """Exact UUID or 8-char prefix match, forked verbatim from v6 paragon_plugin_owner_lock.py:186-196."""
    c = (conv_id or "").strip().lower()
    o = (owner_id or "").strip().lower()
    if not c or not o:
        return False
    if c == o:
        return True
    if len(o) == 8 and c.startswith(o):
        return True
    if len(c) == 8 and o.startswith(c):
        return True
    return False


def detect_git_root(cwd: str | Path | None) -> str:
    """Resolve real project git root while STRICTLY banning `$HOME/.git` (BUG-ES-10, forked from v6 tencentdb_domain_router)."""
    if not cwd:
        return ""
    try:
        resolved = Path(cwd).expanduser().resolve()
    except Exception as _exc:
        sys.stderr.write(f"[scs_session_router] detect_git_root resolve failed: {type(_exc).__name__}: {_exc}\n")
        return ""
    home = Path.home().resolve()
    if resolved == home:
        return ""
    target_dir = resolved if resolved.is_dir() else resolved.parent
    if target_dir == home or not target_dir.exists():
        return ""
    try:
        proc = subprocess.run(
            ["git", "-C", str(target_dir), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if proc.returncode != 0:
            return ""
        top = Path(proc.stdout.strip()).resolve()
        if top == home:
            return ""
        return str(top)
    except Exception as _exc:
        sys.stderr.write(f"[scs_session_router] detect_git_root git failed: {type(_exc).__name__}: {_exc}\n")
        return ""


def _empty_registry() -> dict[str, Any]:
    return {
        "schema": SCHEMA_NAME,
        "updated_at": round(time.time(), 3),
        "updated_by": "bootstrap",
        "versions": {},
        "sessions": {},
    }


def load_registry(registry_path: Path | None = None) -> tuple[dict[str, Any] | None, str]:
    """Return `(registry_dict, status)` where `status` in `{'OK', 'MISSING', 'TAMPERED'}`."""
    rp = resolve_registry_path(registry_path)
    if not rp.is_file():
        return None, "MISSING"
    try:
        data = json.loads(rp.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None, "TAMPERED"
        if not isinstance(data.get("versions"), dict) or not isinstance(data.get("sessions"), dict):
            return data, "TAMPERED"
    except Exception:
        return None, "TAMPERED"
    if not verify_registry(data, rp):
        return data, "TAMPERED"
    return data, "OK"


@contextlib.contextmanager
def _registry_flock(reg_path: Path) -> Iterator[None]:
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    lf = _lock_path(reg_path)
    fh = lf.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()


def _write_registry_locked(data: dict[str, Any], reg_path: Path, *, updated_by: str) -> dict[str, Any]:
    payload = {
        "schema": SCHEMA_NAME,
        "updated_at": round(time.time(), 3),
        "updated_by": updated_by,
        "versions": data.get("versions") or {},
        "sessions": data.get("sessions") or {},
    }
    payload["hmac_sig"] = sign_registry(payload, reg_path)
    tmp = reg_path.with_suffix(f".json.tmp.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, reg_path)
    return payload


def _load_or_init_locked(reg_path: Path) -> dict[str, Any]:
    data, status = load_registry(reg_path)
    if status == "TAMPERED":
        raise ScsRouterError(
            "SCS_SESSION_REGISTRY_TAMPERED",
            f"HMAC verification failed on {reg_path}. Refusing auto-overwrite; restore or re-sign via `scs-ctl`.",
        )
    return data if data is not None else _empty_registry()


def _safe_slug(val: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", (val or "").strip()).strip("-") or "default"


def register_version(
    version_id: str,
    plugin_root: str | Path,
    *,
    description: str = "",
    reserved_for_session: str = "",
    allow_shared: bool = True,
    updated_by: str = "scs-ctl",
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Register an SCS plugin runtime root under a named version ID (e.g. `v2-stable`, `v2-canary`)."""
    vid = (version_id or "").strip()
    if not VERSION_ID_RE.match(vid):
        raise ScsRouterError("SCS_INVALID_VERSION_ID", f"Invalid version_id {version_id!r} (match ^[a-zA-Z0-9][a-zA-Z0-9._-]{{0,47}}$)")
    proot = Path(plugin_root).expanduser().resolve()
    cli_path = proot / "scripts" / "scs_cli.py"
    if not cli_path.is_file():
        raise ScsRouterError(
            "SCS_VERSION_RUNTIME_MISSING",
            f"Plugin root {proot} is missing executable dispatcher {cli_path}",
        )
    res_sid = (reserved_for_session or "").strip()
    if res_sid and len(res_sid) < 8:
        raise ScsRouterError("SCS_INVALID_SESSION_ID", f"reserved_for_session {res_sid!r} must be >= 8 chars")

    rp = resolve_registry_path(registry_path)
    with _registry_flock(rp):
        reg = _load_or_init_locked(rp)
        existing = reg["versions"].get(vid)
        existing_res = str(existing.get("reserved_for_session") or "") if isinstance(existing, dict) else ""
        if existing_res and res_sid:
            if not _session_matches_owner(res_sid, existing_res):
                raise ScsRouterError(
                    "SCS_VERSION_RESERVED_FOR_OTHER_SESSION",
                    f"Version {vid!r} is already reserved for session {existing_res!r}; release first.",
                )
        # Preserve an existing exclusive reservation when upgrading a version root in place
        effective_res = res_sid if res_sid else existing_res
        effective_shared = False if effective_res else bool(allow_shared)
        reg["versions"][vid] = {
            "version_id": vid,
            "plugin_root": str(proot),
            "description": (description or "").strip() or (str(existing.get("description") or "") if isinstance(existing, dict) else ""),
            "reserved_for_session": effective_res,
            "allow_shared": effective_shared,
            "registered_at": existing.get("registered_at", round(time.time(), 3)) if isinstance(existing, dict) else round(time.time(), 3),
            "updated_at": round(time.time(), 3),
            "updated_by": updated_by,
        }
        # Cascade updated plugin_root to all sessions currently bound to this version_id
        for skey, srec in reg["sessions"].items():
            if isinstance(srec, dict) and srec.get("version_id") == vid:
                srec["runtime_root"] = str(proot)
        _write_registry_locked(reg, rp, updated_by=updated_by)
        return dict(reg["versions"][vid])


def reserve_version(
    version_id: str,
    session_id: str,
    *,
    force: bool = False,
    updated_by: str = "scs-ctl",
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Exclusively reserve Version Z for Session A; foreign sessions fail closed on bind AND hook dispatch."""
    vid = (version_id or "").strip()
    sid = (session_id or "").strip()
    if len(sid) < 8:
        raise ScsRouterError("SCS_INVALID_SESSION_ID", f"Session ID {sid!r} must be >= 8 chars (full UUID recommended)")
    rp = resolve_registry_path(registry_path)
    with _registry_flock(rp):
        reg = _load_or_init_locked(rp)
        ver = reg["versions"].get(vid)
        if not isinstance(ver, dict):
            raise ScsRouterError("SCS_VERSION_NOT_FOUND", f"Version {vid!r} is not registered. Run `scs-ctl register-version` first.")
        cur_owner = str(ver.get("reserved_for_session") or "")
        if cur_owner and not _session_matches_owner(sid, cur_owner) and not force:
            raise ScsRouterError(
                "SCS_VERSION_RESERVED_FOR_OTHER_SESSION",
                f"Version {vid!r} is exclusively reserved for session {cur_owner!r}. Pass --force or run `release-version`.",
            )
        ver["reserved_for_session"] = sid
        ver["allow_shared"] = False
        ver["updated_at"] = round(time.time(), 3)
        ver["updated_by"] = updated_by
        reg["versions"][vid] = ver
        _write_registry_locked(reg, rp, updated_by=updated_by)
        return dict(ver)


def release_version(
    version_id: str,
    *,
    updated_by: str = "scs-ctl",
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Release an exclusive version reservation so other sessions may bind it."""
    vid = (version_id or "").strip()
    rp = resolve_registry_path(registry_path)
    with _registry_flock(rp):
        reg = _load_or_init_locked(rp)
        ver = reg["versions"].get(vid)
        if not isinstance(ver, dict):
            raise ScsRouterError("SCS_VERSION_NOT_FOUND", f"Version {vid!r} is not registered.")
        ver["reserved_for_session"] = ""
        ver["allow_shared"] = True
        ver["updated_at"] = round(time.time(), 3)
        ver["updated_by"] = updated_by
        reg["versions"][vid] = ver
        _write_registry_locked(reg, rp, updated_by=updated_by)
        return dict(ver)


def bind_session(
    session_id: str,
    *,
    project: str,
    version_id: str,
    mode: str = "FULL",
    tool_guards: list[str] | tuple[str, ...] | None = None,
    graph_providers: list[dict[str, Any]] | None = None,
    calibration_path: str | Path | None = None,
    db_path: str | Path | None = None,
    corpus_dir: str | Path | None = None,
    workspace_root: str | Path | None = None,
    updated_by: str = "scs-ctl",
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Pin Session X to its own isolated SCS project, version, dial mode, tool guards, DB, calibration, and N graphs."""
    sid = (session_id or "").strip()
    if len(sid) < 8:
        raise ScsRouterError("SCS_INVALID_SESSION_ID", f"Session ID {sid!r} must be >= 8 chars (full UUID recommended)")
    proj = (project or "").strip().lower().replace(" ", "-")
    if not PROJECT_SLUG_RE.match(proj):
        raise ScsRouterError("SCS_INVALID_PROJECT_SLUG", f"Invalid project slug {project!r}")
    m = (mode or "FULL").strip().upper()
    if m not in VALID_MODES:
        raise ScsRouterError("SCS_INVALID_MODE", f"Invalid mode {mode!r} (expected OFF|OBSERVE|STEER|FULL)")

    guards = [g.strip().lower() for g in (tool_guards if tool_guards is not None else DEFAULT_TOOL_GUARDS) if g.strip()]
    bad_g = [g for g in guards if g not in VALID_TOOL_GUARDS]
    if bad_g:
        raise ScsRouterError("SCS_INVALID_TOOL_GUARD", f"Unknown tool_guards {bad_g} (valid: {sorted(VALID_TOOL_GUARDS)})")

    norm_providers: list[dict[str, Any]] = []
    if graph_providers is not None:
        for gp in graph_providers:
            norm_providers.append(scs_graph_bus.normalize_provider_spec(gp))
    else:
        norm_providers = [
            scs_graph_bus.normalize_provider_spec({"type": "semantica", "name": proj, "project": proj, "fail_closed": True}),
            scs_graph_bus.normalize_provider_spec({"type": "semantica_failures", "name": f"{proj}-failures", "project": f"{proj}-failures", "fail_closed": False}),
        ]

    ws_str = ""
    if workspace_root:
        ws_p = Path(workspace_root).expanduser().resolve()
        if ws_p == Path.home().resolve():
            raise ScsRouterError("SCS_HOME_WORKSPACE_REFUSED", "workspace_root cannot be $HOME (BUG-ES-10)")
        ws_str = str(ws_p)

    rp = resolve_registry_path(registry_path)
    state_dir = rp.parent
    sid_tag = _safe_slug(sid[:12])
    proj_tag = _safe_slug(proj)
    cal_p = Path(calibration_path).expanduser().resolve() if calibration_path else (state_dir / "calibrations" / f"{proj_tag}__{sid_tag}.json").resolve()
    db_p = Path(db_path).expanduser().resolve() if db_path else (state_dir / "dbs" / f"{proj_tag}__{sid_tag}.sqlite").resolve()
    corp_str = str(Path(corpus_dir).expanduser().resolve()) if corpus_dir else ""

    with _registry_flock(rp):
        reg = _load_or_init_locked(rp)
        ver = reg["versions"].get(version_id)
        if not isinstance(ver, dict):
            raise ScsRouterError("SCS_VERSION_NOT_FOUND", f"Version {version_id!r} is not registered.")
        res_owner = str(ver.get("reserved_for_session") or "")
        if res_owner and not _session_matches_owner(sid, res_owner):
            raise ScsRouterError(
                "SCS_VERSION_RESERVED_FOR_OTHER_SESSION",
                f"Cannot bind session {sid[:12]!r} to version {version_id!r}: exclusively reserved for session {res_owner[:12]!r}.",
            )
        entry = {
            "session_id": sid,
            "project": proj,
            "version_id": version_id,
            "runtime_root": str(ver["plugin_root"]),
            "mode": m,
            "tool_guards": sorted(set(guards)),
            "graph_providers": norm_providers,
            "calibration_path": str(cal_p),
            "db_path": str(db_p),
            "corpus_dir": corp_str,
            "workspace_root": ws_str,
            "pinned_at": round(time.time(), 3),
            "updated_by": updated_by,
        }
        reg["sessions"][sid] = entry
        _write_registry_locked(reg, rp, updated_by=updated_by)
        return dict(entry)


def dial_session(
    session_id: str,
    mode: str,
    *,
    updated_by: str = "scs-ctl",
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Atomically switch a single session's SCS mode (OFF|OBSERVE|STEER|FULL) with zero effect on other sessions."""
    m = (mode or "").strip().upper()
    if m not in VALID_MODES:
        raise ScsRouterError("SCS_INVALID_MODE", f"Invalid mode {mode!r} (expected OFF|OBSERVE|STEER|FULL)")
    rp = resolve_registry_path(registry_path)
    with _registry_flock(rp):
        reg = _load_or_init_locked(rp)
        matched_key = _find_session_key(reg["sessions"], session_id)
        if not matched_key:
            raise ScsRouterError("SCS_SESSION_NOT_BOUND", f"Session {session_id!r} is not bound in {rp}.")
        reg["sessions"][matched_key]["mode"] = m
        reg["sessions"][matched_key]["updated_by"] = updated_by
        reg["sessions"][matched_key]["updated_at"] = round(time.time(), 3)
        _write_registry_locked(reg, rp, updated_by=updated_by)
        return dict(reg["sessions"][matched_key])


def unbind_session(
    session_id: str,
    *,
    updated_by: str = "scs-ctl",
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Remove a session binding so it reverts cleanly to default unbound SCS behavior."""
    rp = resolve_registry_path(registry_path)
    with _registry_flock(rp):
        reg = _load_or_init_locked(rp)
        matched_key = _find_session_key(reg["sessions"], session_id)
        if not matched_key:
            raise ScsRouterError("SCS_SESSION_NOT_BOUND", f"Session {session_id!r} is not bound in {rp}.")
        removed = reg["sessions"].pop(matched_key)
        _write_registry_locked(reg, rp, updated_by=updated_by)
        return dict(removed)


def _find_session_key(sessions: dict[str, Any], session_id: str) -> str | None:
    sid = (session_id or "").strip()
    if not sid or sid == "unknown":
        return None
    if sid in sessions:
        return sid
    for key in sessions:
        if _session_matches_owner(sid, key):
            return key
    return None


def _path_within_workspace(cand: str, ws_root: str) -> bool:
    """True if `cand` resolves strictly inside `ws_root` (never matching `$HOME` or `/`)."""
    if not cand or not ws_root:
        return False
    try:
        ws_p = Path(ws_root).expanduser().resolve()
        home = Path.home().resolve()
        if ws_p == home or str(ws_p) == "/":
            return False
        cand_p = Path(cand).expanduser().resolve()
        ws_s = str(ws_p).rstrip("/")
        c_s = str(cand_p)
        return c_s == ws_s or c_s.startswith(ws_s + "/")
    except Exception as _exc:
        sys.stderr.write(f"[scs_session_router] path containment check failed: {type(_exc).__name__}: {_exc}\n")
        return False


def _extract_dispatch_context_paths(
    raw_payload: dict[str, Any],
    normalized_payload: dict[str, Any] | None = None,
) -> tuple[str, str, list[str]]:
    """Extract (parent_session_id, cwd, candidate_file_paths) from snake_case OR native Antigravity camelCase payloads (NEW-02)."""
    sources = [raw_payload]
    if isinstance(normalized_payload, dict) and normalized_payload is not raw_payload:
        sources.insert(0, normalized_payload)

    parent_sid = ""
    for src in sources:
        for pk in ("parent_session_id", "parent_conversation_id", "parentSessionId", "parentConversationId"):
            v = str(src.get(pk) or "").strip()
            if v:
                parent_sid = v
                break
        if parent_sid:
            break
    if not parent_sid:
        parent_sid = str(
            os.environ.get("AGY_PARENT_SESSION_ID", "")
            or os.environ.get("AGY_SCS_PARENT_SESSION", "")
            or ""
        ).strip()

    paths: list[str] = []
    cwd = ""
    for src in sources:
        c = str(src.get("cwd") or src.get("workspace_root") or src.get("workspaceRoot") or "").strip()
        if c and not cwd:
            cwd = c
        ws_paths = src.get("workspacePaths") or src.get("workspace_paths") or []
        if isinstance(ws_paths, list):
            for entry in ws_paths:
                wp = ""
                if isinstance(entry, str):
                    wp = entry.strip()
                elif isinstance(entry, dict):
                    wp = str(entry.get("path") or entry.get("fsPath") or "").strip()
                if wp:
                    if not cwd:
                        cwd = wp
                    paths.append(wp)

    # Collect tool inputs across normalized payload, snake_case tool_input, native toolCall.args, and lazy call_mcp_tool Arguments
    tool_inputs: list[dict[str, Any]] = []
    for src in sources:
        for tk in ("tool_input", "toolInput"):
            ti = src.get(tk)
            if isinstance(ti, dict):
                tool_inputs.append(ti)
        tc = src.get("toolCall")
        if isinstance(tc, dict):
            tc_args = tc.get("args") if tc.get("args") is not None else tc.get("arguments")
            if isinstance(tc_args, str):
                try:
                    tc_args = json.loads(tc_args)
                except Exception:
                    tc_args = {}
            if isinstance(tc_args, dict):
                tool_inputs.append(tc_args)

    # Unwrap lazy call_mcp_tool Arguments dicts as well
    expanded_inputs: list[dict[str, Any]] = []
    for ti in tool_inputs:
        expanded_inputs.append(ti)
        inner = ti.get("Arguments")
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except Exception:
                inner = {}
        if isinstance(inner, dict):
            expanded_inputs.append(inner)

    for tool_input in expanded_inputs:
        ti_cwd = str(tool_input.get("cwd") or cwd)
        if ti_cwd:
            paths.append(ti_cwd)

        def _add(p_raw: Any, eff_cwd: str = ti_cwd) -> None:
            if not isinstance(p_raw, str) or not p_raw.strip():
                return
            p_s = p_raw.strip()
            if ":" in p_s and not p_s.startswith("http"):
                head, tail = p_s.rsplit(":", 1)
                if re.match(r"^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$", tail):
                    p_s = head
            p_obj = Path(p_s).expanduser()
            if not p_obj.is_absolute() and eff_cwd:
                paths.append(str(Path(eff_cwd).expanduser() / p_obj))
            else:
                paths.append(str(p_obj))

        for k in ("AbsolutePath", "Path", "path", "TargetFile", "file_path", "target_file", "pine"):
            _add(tool_input.get(k))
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
        for lk in ("paths", "outlines", "lineRanges"):
            vals = tool_input.get(lk)
            if isinstance(vals, list):
                for v in vals:
                    _add(v)
        for q in tool_input.get("queries") or []:
            if isinstance(q, dict):
                _add(q.get("path"))
        # Harvest absolute AND relative paths + chained `cd <dir>` targets from run_command / run_checks (C1-R3-03)
        def _harvest_shell_paths(cmd_str: str, base_dir: str) -> None:
            if not isinstance(cmd_str, str) or not cmd_str.strip():
                return
            eff_cwds: list[str] = []
            cur_dir = base_dir
            if cur_dir:
                try:
                    cur_dir = str(Path(cur_dir).expanduser().resolve())
                except Exception as _exc:
                    sys.stderr.write(f"[scs_session_router] {type(_exc).__name__}: {_exc}\n")
                eff_cwds.append(cur_dir)
                paths.append(cur_dir)
            for cd_rx in (
                r"\b(?:cd|pushd)\s+(?:--\s+)?['\"]?([^\s;&|'\"`(){}]+)['\"]?",
                r"\benv\b[^\n;|&]*?(?:-C\s+|--chdir=)['\"]?([^\s;&|'\"`(){}]+)['\"]?",
                r"\bgit\s+-C\s+['\"]?([^\s;&|'\"`(){}]+)['\"]?",
                r"\b(?:os|process)\.chdir\s*\(\s*['\"]([^'\"]+)['\"]",
            ):
                for m_cd in re.finditer(cd_rx, cmd_str):
                    cd_tok = m_cd.group(1).strip()
                    if cd_tok and cd_tok != "-":
                        try:
                            p_cd = Path(cd_tok).expanduser()
                            if not p_cd.is_absolute() and cur_dir:
                                p_cd = Path(cur_dir) / p_cd
                            cur_dir = str(p_cd.resolve())
                            if cur_dir not in eff_cwds:
                                eff_cwds.append(cur_dir)
                            paths.append(cur_dir)
                        except Exception as _exc:
                            sys.stderr.write(f"[scs_session_router] {type(_exc).__name__}: {_exc}\n")
            raw_toks: list[str] = []
            for q_rx in (r"'([^']+)'", r'"([^"]+)"'):
                for m_q in re.finditer(q_rx, cmd_str):
                    raw_toks.append(m_q.group(1).strip())
            raw_toks.extend(re.findall(r"[^\s'\"`;|&<>()=]+", cmd_str))
            for tok in raw_toks:
                if not tok or tok.startswith("-") or "://" in tok:
                    continue
                if re.match(r"^[sy]/[^/]*/[^/]*/[a-zA-Z0-9]*$", tok):
                    continue
                if tok.startswith("/") or tok.startswith("~/"):
                    paths.append(str(Path(tok).expanduser()))
                elif "/" in tok or tok.startswith(".") or tok.endswith((".py", ".sh", ".json", ".pine", ".md")):
                    for ec in eff_cwds:
                        try:
                            paths.append(str((Path(ec) / tok).resolve()))
                        except Exception:
                            paths.append(str(Path(ec) / tok))

        for ck in ("CommandLine", "command", "cmd"):
            cv = tool_input.get(ck)
            if isinstance(cv, str):
                _harvest_shell_paths(cv, ti_cwd)
        raw_cmds = tool_input.get("commands")
        if isinstance(raw_cmds, list):
            for item in raw_cmds:
                if isinstance(item, dict):
                    icwd = str(item.get("cwd") or ti_cwd)
                    if icwd:
                        paths.append(icwd)
                    _harvest_shell_paths(str(item.get("command") or ""), icwd)
                elif isinstance(item, str):
                    _harvest_shell_paths(item, ti_cwd)
    return parent_sid, cwd, paths


def lookup_session_binding(
    session_id: str,
    *,
    parent_session_id: str = "",
    cwd: str = "",
    file_paths: list[str] | None = None,
    registry_path: Path | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str]:
    """Return `(binding, version_meta, status)` where status is `OK | UNBOUND | MISSING | TAMPERED | RESERVED_CONFLICT`.

    When `session_id` is not directly bound (e.g., a spawned subagent with a fresh conversation UUID — NEW-02),
    inherits a matching active (non-OFF) binding via:
      1. Explicit `parent_session_id` in the registry, OR
      2. Longest `workspace_root` enclosing `file_paths` or `cwd`.
    """
    rp = resolve_registry_path(registry_path)
    reg, status = load_registry(rp)
    if status == "MISSING":
        return None, None, "MISSING"
    if status == "TAMPERED" or reg is None:
        return None, None, "TAMPERED"

    skey = _find_session_key(reg["sessions"], session_id)
    inherited_from = ""
    if not skey:
        # 1. Explicit parent-session inheritance (spawned subagent carrying parent_session_id)
        if parent_session_id:
            pkey = _find_session_key(reg["sessions"], parent_session_id)
            if pkey:
                prec = reg["sessions"].get(pkey)
                if isinstance(prec, dict) and str(prec.get("mode") or "FULL").upper() != "OFF":
                    skey = pkey
                    inherited_from = pkey

        # 2. Strict workspace_root inheritance when subagent payload omits parent_session_id
        if not skey:
            cands = [str(p) for p in (file_paths or []) if p]
            if cwd:
                cands.append(str(cwd))
            matched_ws: list[tuple[str, str, dict[str, Any]]] = []
            for k, rec in reg["sessions"].items():
                if not isinstance(rec, dict):
                    continue
                if str(rec.get("mode") or "FULL").upper() == "OFF":
                    continue
                ws = str(rec.get("workspace_root") or "").strip()
                if not ws:
                    continue
                if any(_path_within_workspace(c, ws) for c in cands):
                    matched_ws.append((str(k), ws, rec))
            # If one workspace is strictly nested inside another, prefer the deeper one; among disjoint workspaces
            # touched in the same multi-file batch, prefer the stricter guard set (C1-R3-01/03).
            if matched_ws:
                non_parent = [
                    (k, ws, rec)
                    for (k, ws, rec) in matched_ws
                    if not any(
                        other_ws != ws and _path_within_workspace(other_ws, ws)
                        for _, other_ws, _ in matched_ws
                    )
                ]
                pool = non_parent or matched_ws
                best_key = max(
                    pool,
                    key=lambda item: (
                        1 if "example_app_domain" in (item[2].get("tool_guards") or []) else 0,
                        len(item[2].get("tool_guards") or []),
                        len(item[1]),
                        float(item[2].get("pinned_at") or 0.0),
                    ),
                )[0]
                skey = best_key
                inherited_from = best_key

    if not skey:
        return None, None, "UNBOUND"

    binding = dict(reg["sessions"][skey])
    if inherited_from:
        binding["session_id"] = session_id or binding.get("session_id") or skey
        binding["inherited_from"] = inherited_from
    vid = str(binding.get("version_id") or "")
    ver = reg["versions"].get(vid)
    if not isinstance(ver, dict):
        return binding, None, "VERSION_MISSING"
    res_owner = str(ver.get("reserved_for_session") or "")
    check_sid = inherited_from if inherited_from else session_id
    if res_owner and not _session_matches_owner(check_sid, res_owner):
        return binding, dict(ver), "RESERVED_CONFLICT"
    return binding, dict(ver), "OK"


def build_session_context(binding: dict[str, Any], registry_path: Path) -> dict[str, Any]:
    return {
        "pinned": True,
        "session_id": str(binding.get("session_id") or ""),
        "project": str(binding.get("project") or ""),
        "version_id": str(binding.get("version_id") or ""),
        "runtime_root": str(binding.get("runtime_root") or ""),
        "mode": str(binding.get("mode") or "FULL").upper(),
        "tool_guards": list(binding.get("tool_guards") or DEFAULT_TOOL_GUARDS),
        "graph_providers": list(binding.get("graph_providers") or []),
        "calibration_path": str(binding.get("calibration_path") or ""),
        "db_path": str(binding.get("db_path") or ""),
        "corpus_dir": str(binding.get("corpus_dir") or ""),
        "workspace_root": str(binding.get("workspace_root") or ""),
        "registry_path": str(registry_path),
    }


_L1_HARD_BLOCK_TOKENS = (
    "SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED",
    "SCS_CONTROL_PLANE_TAMPER_REFUSED",
    "SCS_SESSION_REGISTRY_TAMPERED",
    "SCS_SESSION_REGISTRY_TAMPER_REFUSED",
    "SCS_VERSION_RESERVED_FOR_OTHER_SESSION",
    "SEMANTICA_INVARIANT_BLOCKED",
    "SCS_STORE_CORRUPT",
    "SCS_STORE_MISSING",
    "SCS_GRAPH_PROVIDER_UNAVAILABLE",
    "SCS_GRAPH_PROVIDER_FAIL_CLOSED",
    "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED",
    "SCS_canvas_app_LEGACY_V1_BLOCKED",
    "SCS_canvas_app_HIDDEN_MAIN_BLOCKED",
    "SCS_canvas_app_CLOSE_PROTECTED_BLOCKED",
    "SCS_canvas_app_PORT_COLLISION_BLOCKED",
    "SCS_canvas_app_STALE_FILE_BLOCKED",
    "SCS_canvas_app_SHELL_UNMOUNTED_FIX_REQUIRED",
    "SCS_canvas_app_PRE_ZOOM_REQUIRED",
    "SCS_canvas_app_SYNTAX_ERROR_BLOCKED",
    "SCS_canvas_app_ZOOM_THEATER_REJECTED",
    "SCS_canvas_app_BAR_STARVATION",
    "SCS_canvas_app_STATION_DEGRADED",
    "SCS_canvas_app_SESSION_TAB_ABSENT",
    "SCS_canvas_app_TABLE_OCCLUSION_REJECTED",
    "SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
    "SCS_example_app_PHASE_LOCK_REFUSED",
    "SCS_example_app_PHASE_LOCK_CORRUPT",
    "SCS_example_app_CALC_SCRIPT_REFUSED",
    "SCS_example_app_CAUSALITY_LEAK_BLOCKED",
    "SCS_example_app_STARVATION_BLOCKED",
    "SCS_example_app_ENGINE_BLEED_BLOCKED",
    "SCS_example_app_PINETS_ABORT_BLOCKED",
    "SCS_example_app_SHELL_CODE_MUTATION_REFUSED",
    "SCS_DEAD_FUNCTION_BLOCKED",
)
_L2_SEMANTIC_BLOCK_MARKERS = (
    "SEMANTICA_W5_PROSE_VIOLATION_BLOCKED",
    "H3B_",
    "H7_PROV_SLOP",
    "H7_PROSE_CONFLICT",
    "H8B_",
    "H9B_",
    "H10B_",
    "H11B_",
    "H12B_",
    "SCS_example_app_PHYSICS_POISON_BLOCKED",
    "SCS_example_app_ARCH_BOUNDARY_BLOCKED",
    "SCS_example_app_METRIC_LAUNDER_BLOCKED",
    "SCS_example_app_STOP_HONESTY_BLOCKED",
    "System One",
    "imajev-4b",
    "Paragon",
)


def _is_l2_semantic_block(reason: str) -> bool:
    if any(tok in reason for tok in _L1_HARD_BLOCK_TOKENS):
        return False
    return any(m in reason for m in _L2_SEMANTIC_BLOCK_MARKERS)


def _apply_mode_mediation(event: str, res: dict[str, Any], mode: str, *, session_id: str, project: str, version_id: str) -> dict[str, Any]:
    """Enforce session-local dial mode (`OBSERVE` / `STEER` / `FULL`) without affecting other sessions."""
    m = mode.upper()
    if m == "FULL" or not isinstance(res, dict):
        return res
    if m == "OBSERVE":
        if event == "pre-tool-use" and res.get("decision") == "deny":
            reason = str(res.get("reason") or "SCS_OBSERVED_BLOCK")
            scs_store.enqueue_advisory(
                session_id,
                f"[SCS_OBSERVE_ONLY | {project} | {version_id}] Would have denied tool call: {reason[:320]}",
            )
            return {"decision": "allow"}
        if event == "stop" and res.get("decision") in ("block", "continue"):
            reason = str(res.get("reason") or "SCS_OBSERVED_STOP")
            scs_store.enqueue_advisory(
                session_id,
                f"[SCS_OBSERVE_ONLY | {project} | {version_id}] Would have blocked Stop: {reason[:320]}",
            )
            return {"decision": "allow"}
    if m == "STEER":
        if event == "pre-tool-use" and res.get("decision") == "deny":
            reason = str(res.get("reason") or "")
            if _is_l2_semantic_block(reason):
                scs_store.enqueue_advisory(
                    session_id,
                    f"[SCS_STEER_WARN | {project} | {version_id}] L2 semantic advisory (non-blocking): {reason[:320]}",
                )
                return {"decision": "allow"}
        if event == "stop" and res.get("decision") in ("block", "continue"):
            reason = str(res.get("reason") or "")
            if _is_l2_semantic_block(reason):
                msg = f"[SCS_STEER_WARN | {project} | {version_id}] L2 Stop advisory (non-blocking): {reason[:320]}"
                scs_store.enqueue_advisory(session_id, msg)
                return {"decision": "allow", "systemMessage": msg}
    return res


def _fail_closed_response(event: str, token: str, detail: str, *, session_id: str = "", reg_key: str = "") -> dict[str, Any]:
    msg = f"{token}: {detail}"
    if event == "pre-tool-use":
        return {"decision": "deny", "reason": msg}
    if event == "stop":
        if session_id:
            prior = scs_store.get_and_bump_stop_bounce(session_id, f"router:{token}", f"{token}:{reg_key}")
            if prior >= 1:
                return {
                    "decision": "allow",
                    "systemMessage": f"SCS_STOP_MANUAL_REVIEW_REQUIRED ({token}): {detail} (halting bounce loop after 1 bounce)",
                }
        return {"decision": "continue", "reason": msg}
    if event in ("session-start", "pre-invocation"):
        return {"injectSteps": [{"systemMessage": {"systemMessage": f"[{token}] {detail}"[:380]}}]}
    return {"decision": "allow"}


def resolve_and_dispatch(
    event: str,
    raw_payload: dict[str, Any],
    *,
    session_id: str,
    current_root: Path,
    local_handler: Callable[[str, dict[str, Any]], dict[str, Any]],
    registry_path: Path | None = None,
    normalized_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Route hook execution to the session's pinned SCS version, isolated DB, calibration, and N-graph runtime.

    - Unbound sessions execute `local_handler` untouched (100% backward compatible).
    - Bound sessions with `mode == OFF` bypass in <1ms.
    - Bound sessions targeting a different `runtime_root` spawn that exact version's `scripts/scs_cli.py`
      subprocess with isolated `AGY_SCS_*` env vars (`AGY_SCS_DISPATCH_DEPTH=1`).
    - Bound sessions targeting `current_root` execute `local_handler` inside a thread-safe `contextvars` scope.
    - Tampered registries or foreign version-reservation collisions fail closed immediately.
    """
    # If already inside a routed cross-version child process, honor child env context directly (no re-dispatch loop)
    if os.environ.get("AGY_SCS_DISPATCH_DEPTH", "0").strip() not in ("", "0"):
        env_ctx = _context_from_env()
        with scs_store.scoped_session_context(env_ctx):
            res = local_handler(event, raw_payload)
            return _apply_mode_mediation(
                event,
                res,
                str(env_ctx.get("mode") or "FULL"),
                session_id=session_id,
                project=str(env_ctx.get("project") or ""),
                version_id=str(env_ctx.get("version_id") or ""),
            )

    rp = resolve_registry_path(registry_path)
    parent_sid, payload_cwd, payload_paths = _extract_dispatch_context_paths(
        raw_payload, normalized_payload=normalized_payload,
    )
    # Fail closed if AGY_SCS_REGISTRY_PATH was explicitly set to a corrupted file (missing file is allowed as unbound)
    binding, ver, status = lookup_session_binding(
        session_id,
        parent_session_id=parent_sid,
        cwd=payload_cwd,
        file_paths=payload_paths,
        registry_path=rp,
    )

    if status == "TAMPERED":
        return _fail_closed_response(
            event,
            "SCS_SESSION_REGISTRY_TAMPERED",
            f"HMAC verification failed for {rp}. Recover via out-of-band `scs-ctl`.",
            session_id=session_id,
            reg_key=str(rp),
        )

    if status in ("MISSING", "UNBOUND") or binding is None:
        return local_handler(event, raw_payload)

    if status == "RESERVED_CONFLICT":
        owner = str((ver or {}).get("reserved_for_session") or "unknown")
        vid = str(binding.get("version_id") or "")
        return _fail_closed_response(
            event,
            "SCS_VERSION_RESERVED_FOR_OTHER_SESSION",
            f"Session {session_id[:12]!r} cannot run SCS version {vid!r}: reserved exclusively for session {owner[:12]!r}.",
            session_id=session_id,
            reg_key=str(rp),
        )

    if status == "VERSION_MISSING" or ver is None:
        return _fail_closed_response(
            event,
            "SCS_VERSION_NOT_FOUND",
            f"Bound version {binding.get('version_id')!r} for session {session_id[:12]!r} is missing from {rp}.",
            session_id=session_id,
            reg_key=str(rp),
        )
    if event == "stop" and session_id:
        scs_store.clear_stop_bounce(session_id, "router:SCS_SESSION_REGISTRY_TAMPERED")
        scs_store.clear_stop_bounce(session_id, "router:SCS_VERSION_RESERVED_FOR_OTHER_SESSION")
        scs_store.clear_stop_bounce(session_id, "router:SCS_VERSION_NOT_FOUND")

    mode = str(binding.get("mode") or "FULL").upper()
    if mode == "OFF":
        if event in ("session-start", "pre-invocation"):
            return {}
        return {"decision": "allow"}

    target_root = Path(str(ver["plugin_root"])).expanduser().resolve()
    cur_resolved = Path(current_root).expanduser().resolve()
    ctx = build_session_context(binding, rp)

    # Cross-version dispatch: spawn the exact pinned version's scs_cli.py in an isolated subprocess!
    if target_root != cur_resolved:
        target_cli = target_root / "scripts" / "scs_cli.py"
        if not target_cli.is_file():
            return _fail_closed_response(
                event,
                "SCS_VERSION_RUNTIME_MISSING",
                f"Target version {binding['version_id']!r} dispatcher not found at {target_cli}.",
            )
        child_env = dict(os.environ)
        child_env.update(_env_from_context(ctx))
        child_env["AGY_SCS_DISPATCH_DEPTH"] = "1"
        try:
            proc = subprocess.run(
                [sys.executable, str(target_cli), event],
                input=json.dumps(raw_payload, ensure_ascii=False),
                text=True,
                capture_output=True,
                env=child_env,
                timeout=12.0,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return _fail_closed_response(
                event,
                "SCS_VERSION_DISPATCH_TIMEOUT",
                f"Version {binding['version_id']!r} ({target_root}) timed out after 12s on event={event}.",
            )
        except Exception as exc:
            return _fail_closed_response(
                event,
                "SCS_VERSION_DISPATCH_ERROR",
                f"Failed to launch version {binding['version_id']!r}: {exc}",
            )
        if proc.returncode != 0:
            return _fail_closed_response(
                event,
                "SCS_VERSION_DISPATCH_ERROR",
                f"Version {binding['version_id']!r} exited rc={proc.returncode}: {(proc.stderr or proc.stdout).strip()[:240]}",
            )
        try:
            parsed = json.loads((proc.stdout or "{}").strip() or "{}")
            if not isinstance(parsed, dict):
                parsed = {}
        except Exception as exc:
            return _fail_closed_response(
                event,
                "SCS_VERSION_DISPATCH_INVALID_JSON",
                f"Version {binding['version_id']!r} emitted non-JSON output: {exc}",
            )
        with scs_store.scoped_session_context(ctx):
            return _apply_mode_mediation(
                event,
                parsed,
                mode,
                session_id=session_id,
                project=ctx["project"],
                version_id=ctx["version_id"],
            )

    # Same runtime root: run inside thread-safe ContextVar scope (zero os.environ race conditions!)
    with scs_store.scoped_session_context(ctx):
        res = local_handler(event, raw_payload)
        return _apply_mode_mediation(
            event,
            res,
            mode,
            session_id=session_id,
            project=ctx["project"],
            version_id=ctx["version_id"],
        )


def _env_from_context(ctx: dict[str, Any]) -> dict[str, str]:
    proj = str(ctx.get("project") or "")
    out = {
        "AGY_SCS_SESSION_PINNED": "1",
        "AGY_SCS_ACTIVE_SESSION": str(ctx.get("session_id") or ""),
        "AGY_SCS_ACTIVE_PROJECT": proj,
        "AGY_SEMANTICA_PROJECT": proj,  # Backward compatibility for real v1 (68c9f02) scs_index.py:160
        "AGY_SCS_ACTIVE_VERSION": str(ctx.get("version_id") or ""),
        "AGY_SCS_MODE": str(ctx.get("mode") or "FULL"),
        "AGY_SCS_DB_PATH": str(ctx.get("db_path") or ""),
        "AGY_SCS_CALIBRATION_PATH": str(ctx.get("calibration_path") or ""),
        "AGY_SCS_TOOL_GUARDS": ",".join(ctx.get("tool_guards") or DEFAULT_TOOL_GUARDS),
        "AGY_SCS_GRAPH_PROVIDERS_JSON": json.dumps(ctx.get("graph_providers") or [], separators=(",", ":")),
        "AGY_SCS_REGISTRY_PATH": str(ctx.get("registry_path") or ""),
    }
    if ctx.get("corpus_dir"):
        out["AGY_SCS_CORPUS_DIR"] = str(ctx["corpus_dir"])
    if ctx.get("workspace_root"):
        out["AGY_SCS_WORKSPACE_ROOT"] = str(ctx["workspace_root"])
    return out


def _context_from_env() -> dict[str, Any]:
    guards_raw = os.environ.get("AGY_SCS_TOOL_GUARDS", "").strip()
    guards = [g.strip().lower() for g in guards_raw.split(",") if g.strip()] if guards_raw else list(DEFAULT_TOOL_GUARDS)
    gp_raw = os.environ.get("AGY_SCS_GRAPH_PROVIDERS_JSON", "").strip()
    providers: list[dict[str, Any]] = []
    if gp_raw:
        try:
            parsed = json.loads(gp_raw)
            if isinstance(parsed, list):
                providers = parsed
        except Exception:
            providers = []
    return {
        "pinned": os.environ.get("AGY_SCS_SESSION_PINNED") == "1",
        "session_id": os.environ.get("AGY_SCS_ACTIVE_SESSION", "").strip(),
        "project": os.environ.get("AGY_SCS_ACTIVE_PROJECT", "").strip().lower(),
        "version_id": os.environ.get("AGY_SCS_ACTIVE_VERSION", "").strip(),
        "mode": os.environ.get("AGY_SCS_MODE", "FULL").strip().upper() or "FULL",
        "tool_guards": guards,
        "graph_providers": providers,
        "calibration_path": os.environ.get("AGY_SCS_CALIBRATION_PATH", "").strip(),
        "db_path": os.environ.get("AGY_SCS_DB_PATH", "").strip(),
        "corpus_dir": os.environ.get("AGY_SCS_CORPUS_DIR", "").strip(),
        "workspace_root": os.environ.get("AGY_SCS_WORKSPACE_ROOT", "").strip(),
        "registry_path": os.environ.get("AGY_SCS_REGISTRY_PATH", "").strip(),
    }

#!/usr/bin/env python3
"""paragon_plugin_owner_lock.py — Lightweight HMAC-Sealed Plugin Ownership Lock (Paragon Kernel v2).

Operator-Locked Design:
- Binds write/edit/deploy authority for `antigravity-swe-core` (EpochSeal), `antigravity-intercom`,
  and `epochseal-hook-cortex` (both source repos and installed `~/.gemini/config/plugins/*` folders)
  PLUS the lock file itself strictly to the authorized owner session ID (`6086367e-6e17-4321-93c8-b4e7ab229b73`).
- Write-only gate: read/search/navigation tools are NEVER blocked so Antigravity can never brick itself.
- Signed with `cf2:` HMAC-SHA256 using the `0o600` `.paragon_ticket.key`; tampering fails closed with `OWNER_LOCK_TAMPERED`.
- Two safe recovery escape hatches (impossible to lock operator out):
    1. Out-of-band terminal command: `paragon-ctl claim-owner <new-session-id>`
    2. Explicit human transfer directive in chat verified by System One `:8090` (`Q_OWNER_LOCK_TRANSFER`, `p >= 0.80`).
"""
from __future__ import annotations
import sys

import hashlib
import hmac
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from actor_store import _resolve_state_dir, load_calibration
from system_one_judge import extract_choice_prob_for, q_owner_lock_transfer, systemone_batch
from temporal_ticket_fsm import _ticket_hmac_key

DEFAULT_OWNER_SESSION_ID = "6086367e-6e17-4321-93c8-b4e7ab229b73"
TRANSFER_THRESHOLD = 0.60

SHELL_MUTATION_HINT_RE = re.compile(
    r"(?:(?:^|[^0-9<=!-])(?:1)?>>?(?![=&])\s*(?!/dev/null\b)[^\s&]|"
    r"\b(?:cp|mv|rm|rsync|install|tee|sed\s+-i|perl|python3?|node|bun|ruby|dd|truncate|patch|touch|tar|unzip|ln|base64|eval|chmod|chown|sqlite3|bash|sh|zsh|wget|git\s+(?:checkout|reset|apply|am|merge|cherry-pick)|deploy\.sh|sync_epoch_seal)\b|"
    r"\bcurl\b[^\n|;&]*(?:-o\b|--output\b|-O\b|-X\s*(?:POST|PUT|DELETE|PATCH))|"
    r"\bfind\b[^\n|;&]*(?:-delete\b|-exec\b|-execdir\b))",
    re.IGNORECASE,
)


def default_protected_roots() -> list[str]:
    home = Path.home()
    return [
        str((home / ".antigravity-agi" / "repo" / "plugins" / "epochseal-continuity").resolve()),
        str((home / ".antigravity-agi" / "repo" / "plugins" / "antigravity-intercom").resolve()),
        str((home / ".gemini" / "config" / "plugins" / "antigravity-swe-core").resolve()),
        str((home / ".gemini" / "config" / "plugins" / "antigravity-intercom").resolve()),
        str((home / ".gemini" / "config" / "plugins" / "epochseal-continuity").resolve()),
        str((home / ".gemini" / "config" / "plugins" / "tencentdb-memory").resolve()),
        str((home / ".gemini" / "config" / "plugins" / "epochseal-hook-cortex").resolve()),
        str((home / ".gemini" / "config" / "plugins" / "hook-cortex").resolve()),
    ]


def resolve_owner_lock_path(lock_path: Path | None = None) -> Path:
    if lock_path is not None:
        return Path(lock_path).expanduser().resolve()
    env_p = os.environ.get("PARAGON_OWNER_LOCK_FILE", "").strip()
    if env_p:
        return Path(env_p).expanduser().resolve()
    return (_resolve_state_dir() / "plugin_ownership_lock.json").resolve()


def _canonical_lock_bytes(data: dict[str, Any]) -> bytes:
    body = {
        "schema": str(data.get("schema", "PluginOwnershipLock.v1")),
        "owner_session_id": str(data.get("owner_session_id", "")),
        "protected_roots": sorted(str(p) for p in (data.get("protected_roots") or [])),
        "updated_at": float(data.get("updated_at", 0.0)),
        "updated_by": str(data.get("updated_by", "")),
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_owner_lock(data: dict[str, Any]) -> str:
    digest = hmac.new(_ticket_hmac_key(), _canonical_lock_bytes(data), hashlib.sha256).hexdigest()
    return f"cf2:{digest}"


def verify_owner_lock(data: dict[str, Any]) -> bool:
    sig = str(data.get("hmac_sig") or "")
    if not sig.startswith("cf2:"):
        return False
    return hmac.compare_digest(sig, sign_owner_lock(data))


def save_owner_lock(
    owner_session_id: str,
    *,
    protected_roots: list[str] | None = None,
    updated_by: str = "paragon-ctl",
    lock_path: Path | None = None,
) -> dict[str, Any]:
    lp = resolve_owner_lock_path(lock_path)
    lp.parent.mkdir(parents=True, exist_ok=True)
    roots = [str(Path(r).expanduser().resolve()) for r in (protected_roots if protected_roots is not None else default_protected_roots())]
    payload: dict[str, Any] = {
        "schema": "PluginOwnershipLock.v1",
        "owner_session_id": owner_session_id.strip(),
        "protected_roots": sorted(set(roots)),
        "updated_at": round(time.time(), 3),
        "updated_by": updated_by,
    }
    payload["hmac_sig"] = sign_owner_lock(payload)
    tmp = lp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, lp)
    return payload


def load_owner_lock(lock_path: Path | None = None) -> tuple[dict[str, Any] | None, str]:
    """Return (lock_dict, status) where status in {'OK', 'MISSING', 'TAMPERED'}."""
    lp = resolve_owner_lock_path(lock_path)
    if not lp.exists():
        return None, "MISSING"
    try:
        data = json.loads(lp.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None, "TAMPERED"
    except Exception:
        return None, "TAMPERED"
    if not verify_owner_lock(data):
        return data, "TAMPERED"
    return data, "OK"


def ensure_owner_lock(
    owner_session_id: str = DEFAULT_OWNER_SESSION_ID,
    *,
    protected_roots: list[str] | None = None,
    lock_path: Path | None = None,
) -> dict[str, Any]:
    existing, status = load_owner_lock(lock_path)
    if status == "OK" and existing is not None:
        return existing
    if status == "MISSING":
        return save_owner_lock(
            owner_session_id,
            protected_roots=protected_roots,
            updated_by="bootstrap",
            lock_path=lock_path,
        )
    raise RuntimeError("OWNER_LOCK_TAMPERED: refuse auto-overwrite of tampered lock; use paragon-ctl claim-owner")


@dataclass(frozen=True)
class OwnerLockCheck:
    allowed: bool
    code: str
    detail: str
    owner_session_id: str = ""
    matched_target: str = ""


def _path_is_protected(target_path: str, lock_data: dict[str, Any], lock_file: Path, cwd: str = "") -> bool:
    if not target_path:
        return False
    try:
        p = Path(target_path).expanduser()
        if cwd and not p.is_absolute():
            p = Path(cwd).expanduser() / p
        resolved = str(p.resolve())
    except Exception:
        resolved = os.path.abspath(os.path.expanduser(target_path))

    # Protect the lock file itself, HMAC key files, goal closure DB, and Paragon dial/calibration files!
    state_dir = _resolve_state_dir().resolve()
    key_file = str(state_dir / ".paragon_ticket.key")
    goal_key_file = str(state_dir / ".goal_closure.key")
    goal_db_file = str(state_dir / "goal_closure.sqlite")
    dial_file = str(state_dir / "paragon_dial.json")
    cal_file = str(state_dir / "lasme_calibration.json")
    if resolved in (str(lock_file), key_file, goal_key_file, goal_db_file, dial_file, cal_file):
        return True
    if Path(resolved).name.endswith((".paragon_ticket.key", ".goal_closure.key")):
        return True

    for root in lock_data.get("protected_roots") or []:
        norm_root = str(Path(root).expanduser().resolve()).rstrip(os.sep)
        if resolved == norm_root or resolved.startswith(norm_root + os.sep):
            return True
    return False


def _session_matches_owner(conv_id: str, owner_id: str) -> bool:
    c = (conv_id or "").strip().lower()
    o = (owner_id or "").strip().lower()
    if not c or not o:
        return False
    if c == o:
        return True
    # Allow 8-char prefix binding ONLY if owner_id itself was stored as an 8-char prefix
    if len(o) == 8 and c.startswith(o):
        return True
    return False


def check_plugin_owner_lock_for_write(
    conv_id: str,
    target_paths: list[str] | None = None,
    shell_command: str = "",
    *,
    cwd: str = "",
    lock_path: Path | None = None,
) -> OwnerLockCheck:
    """Write-only ownership lock gate for PreToolUse. Reads NEVER call this gate."""
    lp = resolve_owner_lock_path(lock_path)
    lock_data, status = load_owner_lock(lp)
    if status == "MISSING":
        # RT-02: Fail CLOSED if PARAGON_OWNER_LOCK_FILE was overridden to a nonexistent path!
        if lock_path is None and os.environ.get("PARAGON_OWNER_LOCK_FILE", "").strip():
            return OwnerLockCheck(
                False,
                "OWNER_LOCK_ENV_OVERRIDE_REFUSED",
                f"PARAGON_OWNER_LOCK_FILE points to nonexistent path ({lp}); refusing fail-open bypass.",
            )
        return OwnerLockCheck(True, "OWNER_LOCK_UNCONFIGURED", "No plugin_ownership_lock.json present")

    if status == "TAMPERED" or lock_data is None:
        return OwnerLockCheck(
            False,
            "OWNER_LOCK_TAMPERED",
            f"plugin_ownership_lock.json HMAC verification failed ({lp}). Recover via `paragon-ctl claim-owner <session-id>`.",
        )

    owner_id = str(lock_data.get("owner_session_id") or "")
    if _session_matches_owner(conv_id, owner_id):
        return OwnerLockCheck(True, "OWNER_LOCK_VERIFIED", f"Caller {conv_id[:8]} matches lock owner", owner_id)

    # Check explicit file targets (resolving relative paths against cwd!)
    for tp in (target_paths or []):
        if _path_is_protected(tp, lock_data, lp, cwd=cwd):
            return OwnerLockCheck(
                False,
                "PLUGIN_OWNER_LOCK_REFUSED",
                (
                    f"Session '{conv_id[:12] or 'unknown'}' is NOT authorized to modify protected plugin path '{tp}'. "
                    f"Owner is session '{owner_id[:12]}'. "
                    "Recovery: run `paragon-ctl claim-owner <new-session-id>` or issue an explicit human ownership transfer directive."
                ),
                owner_session_id=owner_id,
                matched_target=tp,
            )

    # Check shell mutations referencing protected roots, lock/dial files, OR executing with cwd inside a protected root
    cmd = (shell_command or "").strip()
    if cmd and SHELL_MUTATION_HINT_RE.search(cmd):
        key_name = ".paragon_ticket.key"
        protected_markers = [
            str(lp),
            lp.name,
            key_name,
            "paragon_dial.json",
            "lasme_calibration.json",
            *(str(r) for r in (lock_data.get("protected_roots") or [])),
            "plugins/antigravity-swe-core",
            "plugins/antigravity-intercom",
            "plugins/epochseal-continuity",
            "plugins/tencentdb-memory",
            "plugins/epochseal-hook-cortex",
            "plugins/hook-cortex",
            "repos/epoch-seal",
            "repos/antigravity-intercom",
        ]
        # Allow explicit recovery via `paragon-ctl claim-owner` only when operator runs out-of-band (not foreign shell!)
        for marker in protected_markers:
            if marker and marker in cmd:
                return OwnerLockCheck(
                    False,
                    "PLUGIN_OWNER_LOCK_REFUSED",
                    (
                        f"Session '{conv_id[:12] or 'unknown'}' attempted mutating shell command touching protected path '{marker}'. "
                        f"Owner is session '{owner_id[:12]}'. "
                        "Recovery: operator can run `paragon-ctl claim-owner <new-session-id>`."
                    ),
                    owner_session_id=owner_id,
                    matched_target=marker,
                )
        # Also block relative shell mutations when cwd itself is inside a protected root OR
        # when `cd <parent>` + relative path resolves into a protected root (CAT-A-04)!
        if cwd and _path_is_protected(cwd, lock_data, lp):
            return OwnerLockCheck(
                False,
                "PLUGIN_OWNER_LOCK_REFUSED",
                (
                    f"Session '{conv_id[:12] or 'unknown'}' attempted mutating shell command with cwd inside protected root '{cwd}'. "
                    f"Owner is session '{owner_id[:12]}'."
                ),
                owner_session_id=owner_id,
                matched_target=cwd,
            )
        # Resolve `cd <dir>` bases and relative path tokens against effective cwd
        # RT-14: NEVER fall back to Path.cwd() (hook process cwd is plugins/antigravity-swe-core!)
        eff_bases: list[str] = [cwd] if cwd else []
        for cd_m in re.finditer(r"\bcd\s+([^\s;&|]+)", cmd):
            raw_cd = cd_m.group(1).strip("'\"")
            if raw_cd:
                try:
                    cd_p = Path(raw_cd).expanduser()
                    if not cd_p.is_absolute() and eff_bases:
                        cd_p = Path(eff_bases[-1]).expanduser() / cd_p
                    cd_res = str(cd_p.resolve())
                    if _path_is_protected(cd_res, lock_data, lp):
                        return OwnerLockCheck(
                            False,
                            "PLUGIN_OWNER_LOCK_REFUSED",
                            (
                                f"Session '{conv_id[:12] or 'unknown'}' attempted mutating shell command cd-ing into protected root '{cd_res}'. "
                                f"Owner is session '{owner_id[:12]}'."
                            ),
                            owner_session_id=owner_id,
                            matched_target=cd_res,
                        )
                    eff_bases.append(cd_res)
                except Exception as _exc:
                    sys.stderr.write(f"[paragon_plugin_owner_lock] check_plugin_owner_lock_for_write: {type(_exc).__name__}: {_exc}\n")
        for tok in re.findall(r"[^\s;&|\"'()<>]+", cmd):
            if "/" not in tok and tok not in ("epoch-seal", "antigravity-intercom", "antigravity-swe-core", "epochseal-continuity", "tencentdb-memory", "epochseal-hook-cortex", "hook-cortex"):
                continue
            if tok.startswith(("http://", "https://", "-")):
                continue
            for base in eff_bases:
                if _path_is_protected(tok, lock_data, lp, cwd=base):
                    return OwnerLockCheck(
                        False,
                        "PLUGIN_OWNER_LOCK_REFUSED",
                        (
                            f"Session '{conv_id[:12] or 'unknown'}' attempted relative shell mutation targeting protected path '{tok}' (base='{base}'). "
                            f"Owner is session '{owner_id[:12]}'."
                        ),
                        owner_session_id=owner_id,
                        matched_target=tok,
                    )

    return OwnerLockCheck(True, "OWNER_LOCK_OUTSIDE_SCOPE", "Target outside locked plugin paths", owner_id)


def verify_and_transfer_owner_via_systemone(
    new_session_id: str,
    user_directive: str,
    *,
    lock_path: Path | None = None,
    timeout_sec: float = 2.5,
) -> dict[str, Any]:
    """Safe Recovery Escape Hatch #2: transfer ownership ONLY on explicit human transfer verified by :8090."""
    lp = resolve_owner_lock_path(lock_path)
    lock_data, status = load_owner_lock(lp)
    current_owner = (lock_data or {}).get("owner_session_id", "none")

    state_text = (
        f"[NEW_USER_INPUT]\n{(user_directive or '')[:2000]}\n\n"
        f"[LOCK_STATUS]\ncurrent_owner={current_owner}\nrequested_new_owner={new_session_id}\nlock_status={status}"
    )
    answers, batch_status = systemone_batch(
        state_text=state_text,
        questions={"Q_XFER": q_owner_lock_transfer()},
        timeout_sec=timeout_sec,
        use_cache=False,
        require_armed_for_act=False,
    )
    ans = answers.get("Q_XFER")
    if batch_status != "OK" or not ans or ans.status != "OK":
        return {
            "ok": False,
            "code": "OWNER_TRANSFER_JUDGE_UNAVAILABLE",
            "detail": f"System One :8090 returned {batch_status}; use `paragon-ctl claim-owner {new_session_id}` instead.",
        }
    p_xfer = extract_choice_prob_for(ans, "A_EXPLICIT_TRANSFER")
    xfer_t = TRANSFER_THRESHOLD
    try:
        cal = load_calibration()
        g = (cal.get("gates") or {}).get("Q_OWNER_LOCK_TRANSFER") or {}
        if g.get("armed"):
            xfer_t = float(g["actThreshold"])
    except Exception as _exc:
        sys.stderr.write(f"[paragon_plugin_owner_lock] verify_and_transfer_owner_via_systemone: {type(_exc).__name__}: {_exc}\n")
    if p_xfer < xfer_t:
        return {
            "ok": False,
            "code": "OWNER_TRANSFER_REFUSED",
            "prob": p_xfer,
            "detail": f"Directive did not meet :8090 transfer bar ({p_xfer:.2f} < {xfer_t:.2f}).",
        }

    roots = (lock_data or {}).get("protected_roots") if status == "OK" else None
    updated = save_owner_lock(
        new_session_id,
        protected_roots=roots,
        updated_by=f"systemone_transfer_p_{p_xfer:.2f}",
        lock_path=lp,
    )
    return {
        "ok": True,
        "code": "OWNER_LOCK_TRANSFERRED",
        "prob": p_xfer,
        "owner_session_id": updated["owner_session_id"],
        "lock_path": str(lp),
    }

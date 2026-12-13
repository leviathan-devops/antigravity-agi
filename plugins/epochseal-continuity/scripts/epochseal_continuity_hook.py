#!/usr/bin/env python3
"""epochseal_continuity_hook.py — Standalone EpochSeal Continuity & MiMo-Code Memory OS Hook Runtime.

Strictly self-contained (ZERO imports from antigravity-swe-core or tencentdb-memory; passes Lock 1):
  - session-start  : Cold-boot `epoch_fsm_state` (Desktop 512K / CLI 950K empirical ceiling).
  - pre-invocation : Turn-0 Dual Trigger (compaction increment OR >55% token drop -> 13,600c proportional
                     SnapCompact Wakeup + MiMo-Code `rebuild-bundle` + Brain-4 Semantica `Slot 1e` +
                     4-axis `audit_epoch_survival` + Intercom grant disarm) + SnapFlush (>=82%) +
                     Mid-Epoch Pin Refresh (F-14).
  - pre-tool-use   : Fast-path (<2ms shell guard in hooks.json) handling ONLY:
                     (1) Turn-0 delayed SnapCompact wakeup fallback (`turn0_pending`),
                     (2) MiMo-Code `guard-path` write sandbox for `epoch-markdown/`,
                     (3) Brain-4 `semantica_record/refine/override_decision` `session_id` auto-stamp (T3a).
  - post-tool-use  : Deterministic `working_surface` capture + `<35ms` 0-HTTP `delta_staging_ring` +
                     RL recall boost (`hot_fact_index`) & `ingest_checkpoint_state` on `tdai_*` tools.
  - post-invocation: ContextWindowMeter + EpochSealFSM (`CRUISING`/`ARMED`/`CRITICAL_SEAL`) +
                     `VIRTUAL_HARVEST_TICK` + `VIRTUAL_PRE_COMPACT` (SHA-16 `EpochSealCard.v1` +
                     stdlib HTTP `:8420` emergency checkpoint) + detached MiMo-Code `write-checkpoint`
                     at 40/60/80/88% + Turn-1 behavioral recall audit.
  - stop           : Subagent progress.md check (when task_id bound) + Phase-2 non-blocking durable-fact
                     curation + pin backfill + `epochseal_hot_fact_gc` sweep + detached MiMo-Code
                     checkpoint + distill + Brain-4 Semantica promotion flush.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import epochseal_context_telemetry as ctx_tel  # noqa: E402
import epochseal_continuity_core as epoch_continuity  # noqa: E402
import epochseal_hot_fact_gc as hot_gc  # noqa: E402
import epochseal_stop_auditor as stop_auditor  # noqa: E402
import epochseal_memory_http_bridge as bridge  # noqa: E402

OPERATOR_PROFILE_PATH = Path(
    "$HOME/WORKSPACE/Antigravity/docs/OPERATOR_COGNITIVE_PROFILE_V1.md"
)
HOOK_STDOUT_HARD_CAP_BYTES = 14_336
DETACHED_CHECKPOINT_THRESHOLDS = (40, 60, 80, 88, 94)
_GENERIC_WORKSPACE_NAMES = frozenset({
    "shared_workspace", "shared-workspace", "antigravity", "jarvis_workspace",
    "repos", "worktrees", "no-workspace", "default", "tmp", "home",
})
PRE_COMPACT_WARN_PCT = float(os.environ.get("AGY_PRE_COMPACT_WARN_PCT", "82.0"))
PIN_REFRESH_TURN_INTERVAL = int(os.environ.get("AGY_PIN_REFRESH_TURNS", "12"))
PIN_REFRESH_TOOL_INTERVAL = int(os.environ.get("AGY_PIN_REFRESH_TOOLS", "35"))
PIN_REFRESH_COOLDOWN_SEC = float(os.environ.get("AGY_PIN_REFRESH_COOLDOWN_SEC", "600.0"))
MUTATING_FILE_TOOLS = frozenset({
    "write_file", "edit_file", "replace_file_content", "multi_replace_file_content",
    "mcp_agy-fast_fast_apply_edits",
    "mcp_ripwire_replace_symbol_body", "mcp_ripwire_insert_before_symbol", "mcp_ripwire_insert_after_symbol",
})


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _effective_state_dir() -> Path:
    return bridge.resolve_state_dir()


def _hook_state_file() -> Path:
    env_p = os.environ.get("AGY_EPOCHSEAL_HOOK_STATE_FILE", "").strip()
    if env_p:
        return Path(env_p).expanduser()
    return _effective_state_dir() / "epochseal-hook-state.json"


def _turn0_sentinel_path() -> Path:
    return _effective_state_dir() / "turn0_pending"


def _epoch_markdown_root() -> Path:
    env_root = os.environ.get("AGY_EPOCH_MARKDOWN_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser()
    return _effective_state_dir() / "epoch-markdown"


def _resolve_epoch_memory_cli() -> Path | None:
    plugin_root = Path(__file__).resolve().parent.parent
    bundled = plugin_root / "mimocode-memory-core" / "epoch-memory-cli.ts"
    if bundled.is_file():
        return bundled
    return None


def _resolve_transcript_path(payload: dict[str, Any]) -> str:
    tp = str(payload.get("transcriptPath") or payload.get("transcript_path") or "").strip()
    if tp and Path(tp).is_file():
        return tp
    conv_id = str(payload.get("conversationId") or "").strip()
    if conv_id:
        for sub in ("antigravity", "antigravity-cli", "antigravity-ide"):
            cand = Path.home() / ".gemini" / sub / "brain" / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
            if cand.is_file():
                return str(cand)
    return tp


def _trim_word_boundary(text: str, max_chars: int) -> str:
    s = (text or "").strip()
    if len(s) <= max_chars:
        return s
    cut = s.rfind(" ", 0, max_chars)
    return (s[:cut] if cut > int(max_chars * 0.6) else s[:max_chars]).rstrip(" ,;:") + "..."


def _read_stdin() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@contextlib.contextmanager
def _state_lock():
    sf = _hook_state_file()
    sf.parent.mkdir(parents=True, exist_ok=True)
    lp = sf.with_suffix(".lock")
    fh = lp.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()


def _load_state() -> dict[str, Any]:
    sf = _hook_state_file()
    if not sf.is_file():
        return {"conversations": {}}
    try:
        d = json.loads(sf.read_text(encoding="utf-8"))
        if isinstance(d, dict):
            d.setdefault("conversations", {})
            return d
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _load_state: {type(_exc).__name__}: {_exc}\n")
    return {"conversations": {}}


def _save_state_atomic(data: dict[str, Any]) -> None:
    sf = _hook_state_file()
    sf.parent.mkdir(parents=True, exist_ok=True)
    convs = data.get("conversations", {})
    if len(convs) > 64:
        ordered = sorted(convs.items(), key=lambda kv: float(kv[1].get("updated_at", 0.0)), reverse=True)
        data["conversations"] = dict(ordered[:48])
    fd, tmp_name = tempfile.mkstemp(prefix=".epochseal-state-", suffix=".tmp", dir=str(sf.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        os.replace(tmp_name, sf)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def _update_conv_state(conv_id: str, mutator: Callable[[dict[str, Any], bool], Any]) -> Any:
    if not conv_id:
        return None
    with _state_lock():
        state = _load_state()
        convs = state.setdefault("conversations", {})
        existed = conv_id in convs
        entry = convs.get(conv_id) or {
            "is_primary": True,
            "compactions": 0,
            "pre_warn_compaction": -1,
            "peak_pre_tokens": 0,
            "peak_epoch": 0,
            "last_pre_compaction_peak": 0,
            "last_drop_wakeup_peak": 0,
            "last_pin_refresh_epoch": -1,
            "last_pin_refresh_turns": 0,
            "last_pin_refresh_tools": 0,
            "last_pin_refresh_ts": 0.0,
            "last_rolling_epoch": -1,
            "last_rolling_turns": 0,
            "last_harvest_tokens": 0,
            "last_crit_seal_epoch": -1,
            "last_crit_seal_tools": -99,
            "last_mimo_ckpt_epoch": -1,
            "last_mimo_ckpt_thr": 0,
            "last_mimo_stop_ts": 0.0,
            "last_curated_step": -1,
            "needs_turn1_behavior_audit": False,
            "turn1_audit_epoch": 0,
            "updated_at": time.time(),
        }
        res = mutator(entry, existed)
        entry["updated_at"] = time.time()
        convs[conv_id] = entry
        _save_state_atomic(state)
        return res


def _load_turn0_sentinel_map() -> dict[str, Any]:
    p = _turn0_sentinel_path()
    if not p.is_file():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_turn0_sentinel_map(data: dict[str, Any]) -> None:
    p = _turn0_sentinel_path()
    if not data:
        try:
            p.unlink(missing_ok=True)
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] _save_turn0_sentinel_map: {type(_exc).__name__}: {_exc}\n")
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _arm_turn0_sentinel(conv_id: str, epoch_num: int, force_wakeup: bool = False) -> None:
    if not conv_id:
        return
    with _state_lock():
        data = _load_turn0_sentinel_map()
        data[conv_id] = {"epoch": int(epoch_num), "armed_at": time.time(), "force_wakeup": bool(force_wakeup)}
        _save_turn0_sentinel_map(data)


def _clear_turn0_sentinel(conv_id: str) -> None:
    if not conv_id:
        return
    with _state_lock():
        data = _load_turn0_sentinel_map()
        if conv_id in data:
            data.pop(conv_id, None)
            _save_turn0_sentinel_map(data)


def _get_turn0_sentinel_entry(conv_id: str) -> dict[str, Any] | None:
    if not conv_id:
        return None
    ent = _load_turn0_sentinel_map().get(conv_id)
    return ent if isinstance(ent, dict) else None


def _disarm_intercom_grants_on_compaction(conv_id: str) -> int:
    if not conv_id:
        return 0
    ic_raw = os.environ.get("AGY_INTERCOM_DB", "").strip()
    ic_db = Path(ic_raw).expanduser() if ic_raw else (_effective_state_dir() / "antigravity_intercom.sqlite")
    if not ic_db.is_file():
        return 0
    try:
        con = sqlite3.connect(str(ic_db), timeout=2.0)
        try:
            con.execute("PRAGMA busy_timeout=2000")
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bridge_grants'").fetchone():
                return 0
            c1 = con.execute("UPDATE bridge_grants SET armed_a = 0 WHERE session_a = ? AND armed_a = 1", (conv_id,))
            c2 = con.execute("UPDATE bridge_grants SET armed_b = 0 WHERE session_b = ? AND armed_b = 1", (conv_id,))
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='intercom_leases'").fetchone():
                con.execute(
                    "UPDATE intercom_leases SET status = 'DISARMED_BY_COMPACTION', closed_at = ?, "
                    "close_reason = 'compaction_disarm' WHERE status = 'OPEN' AND (session_a = ? OR session_b = ?)",
                    (time.time(), conv_id, conv_id),
                )
            con.commit()
            return int((c1.rowcount or 0) + (c2.rowcount or 0))
        finally:
            con.close()
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _disarm_intercom_grants_on_compaction: {type(_exc).__name__}: {_exc}\n")
        return 0


def _is_virtual_fs_path(path_str: str) -> bool:
    s = str(path_str or "").strip()
    return s == "/proc" or s.startswith(("/proc/", "/sys/", "/dev/")) or s in ("/sys", "/dev")


def _find_git_root_for_path(path_str: str) -> str:
    if not path_str or _is_virtual_fs_path(path_str):
        return ""
    home = Path.home().resolve()
    try:
        p = Path(path_str).expanduser().resolve()
        start = p if p.is_dir() else p.parent
        if not start.exists() or start == home:
            return ""
        cur = start
        while True:
            if cur == home or _is_virtual_fs_path(str(cur)):
                return ""
            if (cur / ".git").exists():
                return str(cur)
            if cur.parent == cur:
                return ""
            cur = cur.parent
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _find_git_root_for_path: {type(_exc).__name__}: {_exc}\n")
        return ""


def _canonical_repo_name_for_git_root(git_root: str) -> str:
    """ES-BUG-04: Resolve canonical parent repo name for git worktrees via --git-common-dir."""
    if not git_root:
        return ""
    home = Path.home().resolve()
    gr_path = Path(git_root).expanduser().resolve()
    fallback = gr_path.name
    try:
        cd = subprocess.run(
            ["git", "-C", str(gr_path), "rev-parse", "--git-common-dir"],
            capture_output=True, text=True, timeout=1.5,
        )
        if cd.returncode == 0 and (cd.stdout or "").strip():
            raw_cd = cd.stdout.strip()
            cd_path = (gr_path / raw_cd).resolve() if not Path(raw_cd).is_absolute() else Path(raw_cd).resolve()
            if cd_path.name == ".git" and cd_path.parent != home:
                parent_name = cd_path.parent.name
                if parent_name and parent_name.lower() not in _GENERIC_WORKSPACE_NAMES:
                    return parent_name
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _canonical_repo_name_for_git_root: {type(_exc).__name__}: {_exc}\n")
    return fallback


def _resolve_surface_git_root(conv_id: str) -> str:
    """ES-BUG-04: Infer the active non-generic git repo/worktree from conv_id's recent write-weighted working_surface."""
    if not conv_id:
        return ""
    specific_scores: dict[str, float] = {}
    generic_scores: dict[str, float] = {}
    try:
        con = epoch_continuity._connect()
        try:
            rows = con.execute(
                "SELECT item_key, status FROM working_surface WHERE session_id = ? AND kind = 'file' ORDER BY updated_at DESC LIMIT 24",
                (conv_id,),
            ).fetchall()
        finally:
            con.close()
        if not rows:
            rows = [(fp, "edited") for fp in epoch_continuity.get_working_surface_files(conv_id, limit=24)]
        for rank_idx, (fp, status) in enumerate(rows):
            gr = _find_git_root_for_path(str(fp or ""))
            if not gr:
                continue
            st = str(status or "").lower()
            w = (3.0 if st in ("edited", "written", "shell_written", "created") else 1.0) * (1.0 / (1.0 + 0.12 * rank_idx))
            bname = Path(gr).name.lower()
            if bname in _GENERIC_WORKSPACE_NAMES:
                generic_scores[gr] = generic_scores.get(gr, 0.0) + w
            else:
                specific_scores[gr] = specific_scores.get(gr, 0.0) + w
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _resolve_surface_git_root: {type(_exc).__name__}: {_exc}\n")
    if specific_scores:
        return max(specific_scores.items(), key=lambda kv: kv[1])[0]
    try:
        ag = epoch_continuity.get_active_goal(conv_id) or {}
        for fp in (ag.get("governing_spec_paths") or []) + (ag.get("oracle_paths") or []):
            gr = _find_git_root_for_path(str(fp))
            if gr:
                bname = Path(gr).name.lower()
                if bname not in _GENERIC_WORKSPACE_NAMES:
                    specific_scores[gr] = specific_scores.get(gr, 0.0) + 1.0
                else:
                    generic_scores[gr] = generic_scores.get(gr, 0.0) + 1.0
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _resolve_surface_git_root: {type(_exc).__name__}: {_exc}\n")
    if specific_scores:
        return max(specific_scores.items(), key=lambda kv: kv[1])[0]
    if generic_scores:
        return max(generic_scores.items(), key=lambda kv: kv[1])[0]
    return ""


def _resolve_workspace_cwd(payload: dict[str, Any]) -> str:
    """BUG-ES-02 + OPEN-05 + ES-BUG-04: Resolve active repo/worktree root, preferring working_surface over generic Workspace/Antigravity containers."""
    raw_cwd = str(payload.get("cwd") or payload.get("workspacePath") or "").strip()
    if not raw_cwd:
        wpaths = payload.get("workspacePaths")
        if isinstance(wpaths, list) and wpaths:
            raw_cwd = str(wpaths[0] or "").strip()
    home = Path.home().resolve()
    conv_id = str(payload.get("conversationId") or "").strip()
    resolved_raw = ""
    if raw_cwd and not _is_virtual_fs_path(raw_cwd):
        try:
            rp = Path(raw_cwd).expanduser().resolve()
            if rp != home and rp.exists():
                resolved_raw = str(rp)
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] _resolve_workspace_cwd: {type(_exc).__name__}: {_exc}\n")
    if resolved_raw and Path(resolved_raw).name.lower() not in _GENERIC_WORKSPACE_NAMES:
        return resolved_raw
    if conv_id:
        surf_root = _resolve_surface_git_root(conv_id)
        if surf_root:
            return surf_root
    return resolved_raw


def _workspace_git_context(payload: dict[str, Any], *, include_git_status: bool = True) -> dict[str, Any]:
    cwd = _resolve_workspace_cwd(payload)
    home = Path.home().resolve()
    ws_name = Path(cwd).name if cwd else "no-workspace"
    branch = ""
    modified: list[str] = []
    if cwd and not _is_virtual_fs_path(cwd):
        try:
            top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=1.5)
            if top.returncode == 0 and Path(top.stdout.strip()).resolve() != home:
                git_root = top.stdout.strip()
                ws_name = _canonical_repo_name_for_git_root(git_root)
                if include_git_status:
                    br = subprocess.run(["git", "-C", git_root, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, timeout=1.5)
                    if br.returncode == 0:
                        branch = br.stdout.strip()
                    st = subprocess.run(["git", "-C", git_root, "status", "--short"], capture_output=True, text=True, timeout=1.5)
                    if st.returncode == 0:
                        modified = [ln.strip() for ln in st.stdout.splitlines() if ln.strip()][:24]
        except Exception as exc:
            bridge.log_hook_error("WorkspaceGit", "epochseal._workspace_git_context", exc)
    return {"cwd": cwd, "workspace": ws_name, "branch": branch, "modified": modified}


def _load_operator_profile_digest(max_chars: int = 450) -> str:
    try:
        if not OPERATOR_PROFILE_PATH.is_file():
            return ""
        txt = OPERATOR_PROFILE_PATH.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"##\s*Compact Wakeup Digest[\s\S]*?(?=\n##\s|\Z)", txt)
        raw = re.sub(r"^##[^\n]*\n+", "", m.group(0)).strip() if m else txt.strip()
        return epoch_continuity.trim_at_sentence_boundary(raw, max_chars)
    except Exception as exc:
        bridge.log_hook_error("Wakeup", "epochseal._load_operator_profile_digest", exc)
        return ""


def _resolve_checkpoint_runner() -> Path | None:
    runner = Path(__file__).resolve().parent / "epochseal_checkpoint_runner.py"
    return runner if runner.is_file() else None


def _spawn_detached_checkpoint_writer(
    conv_id: str,
    transcript_path: str,
    project_slug: str,
    threshold: int,
    worktree: str = "",
    *,
    chain_distill: bool = False,
    drain_all: bool = False,
) -> bool:
    if os.environ.get("AGY_DISABLE_DETACHED_WRITER") == "1":
        return False
    if not conv_id:
        return False
    md_root = str(_epoch_markdown_root())
    proj = epoch_continuity.canonical_project_slug(project_slug)
    runner = _resolve_checkpoint_runner()
    if runner is not None:
        cmd = [
            sys.executable,
            str(runner),
            "--conv", conv_id,
            "--project", proj,
            "--threshold", str(int(threshold)),
            "--root", md_root,
            "--db", str(epoch_continuity._resolve_db_target()),
        ]
        if transcript_path:
            cmd.extend(["--transcript", transcript_path])
        if worktree:
            cmd.extend(["--worktree", worktree])
        if chain_distill:
            cmd.append("--chain-distill")
        if drain_all:
            cmd.append("--drain-all")
        err_fh = None
        try:
            sess_dir = Path(md_root) / "sessions" / conv_id
            sess_dir.mkdir(parents=True, exist_ok=True)
            err_log = sess_dir / ".runner.stderr.log"
            # Truncate stderr log if >64KB so it never grows unbounded (D-H5)
            mode = "w" if (err_log.exists() and err_log.stat().st_size > 65_536) else "a"
            err_fh = err_log.open(mode, encoding="utf-8")
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_fh,
                start_new_session=True,
                close_fds=True,
            )
            return True
        except Exception as exc:
            bridge.log_hook_error("DetachedRunner", "epochseal.spawn_checkpoint_runner", exc)
            return False
        finally:
            if err_fh is not None:
                try:
                    err_fh.close()
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_continuity_hook] _spawn_detached_checkpoint_writer: {type(_exc).__name__}: {_exc}\n")

    cli = _resolve_epoch_memory_cli()
    bun_bin = shutil.which("bun") or (str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else "")
    if not cli or not bun_bin:
        return False
    dom_slug = bridge.read_domain_anchor_ro(conv_id, proj, worktree)
    write_cmd = [
        bun_bin, str(cli), "run-checkpoint",
        "--conv", conv_id, "--project", proj, "--domain", dom_slug,
        "--threshold", str(int(threshold)), "--root", md_root,
    ]
    if transcript_path:
        write_cmd.extend(["--transcript", transcript_path])
    if worktree:
        write_cmd.extend(["--worktree", worktree])
    try:
        subprocess.Popen(
            write_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, close_fds=True,
        )
        return True
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _spawn_detached_checkpoint_writer: {type(_exc).__name__}: {_exc}\n")
        return False


_PRUNE_THRESHOLD_CACHE: dict[int, tuple[float, ...]] = {}


def _resolve_prune_thresholds_pct(effective_ceiling: int) -> tuple[float, ...]:
    """Resolve checkpoint trigger percentage ladder via real upstream `session/prune.ts`
    (`epoch-memory-cli.ts check-thresholds`), cached per window size with safe fallback."""
    win = max(64_000, int(effective_ceiling or 512_000))
    cached = _PRUNE_THRESHOLD_CACHE.get(win)
    if cached:
        return cached
    cli = _resolve_epoch_memory_cli()
    bun_bin = shutil.which("bun") or (
        str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else ""
    )
    if cli and bun_bin:
        try:
            proc = subprocess.run(
                [bun_bin, str(cli), "check-thresholds", "--window-size", str(win), "--current-tokens", "0"],
                capture_output=True,
                text=True,
                timeout=3.0,
            )
            if proc.returncode == 0 and (proc.stdout or "").strip():
                data = json.loads(proc.stdout.strip().splitlines()[-1])
                raw_pcts = data.get("thresholdPcts")
                if not isinstance(raw_pcts, list) or not raw_pcts:
                    raw_toks = data.get("thresholds") or []
                    raw_pcts = [round((float(t) / float(win)) * 100.0, 1) for t in raw_toks if float(t) > 0]
                pcts = tuple(sorted({float(p) for p in raw_pcts if 0.0 < float(p) < 100.0}))
                if pcts:
                    _PRUNE_THRESHOLD_CACHE[win] = pcts
                    return pcts
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] _resolve_prune_thresholds_pct: {type(_exc).__name__}: {_exc}\n")
    return tuple(float(t) for t in DETACHED_CHECKPOINT_THRESHOLDS)


def _fetch_mimocode_rebuild_bundle(
    conv_id: str,
    project_slug: str,
    max_bytes: int = 9500,
    domain_slug: str = "",
    worktree: str = "",
) -> str:
    cli = _resolve_epoch_memory_cli()
    bun_bin = shutil.which("bun") or (str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else "")
    if not cli or not bun_bin or not conv_id:
        return ""
    md_root = _epoch_markdown_root()
    if not md_root.exists():
        return ""
    try:
        cmd = [
            bun_bin, str(cli), "rebuild-bundle", "--conv", conv_id, "--project", project_slug or "default",
            "--root", str(md_root), "--max-bytes", str(max(800, int(max_bytes))),
        ]
        if domain_slug:
            cmd.extend(["--domain", domain_slug])
        if worktree:
            cmd.extend(["--worktree", worktree])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=6.5)
        if proc.returncode != 0 or not (proc.stdout or "").strip():
            bridge.log_hook_error("PreInvocation", "epochseal._fetch_mimocode_rebuild_bundle", f"rc={proc.returncode} stderr={(proc.stderr or '')[-180:]}")
            return ""
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        raw_bundle = str(data.get("bundleText") or data.get("bundle") or "").strip()
        if not raw_bundle:
            return ""
        kept = [
            ln for ln in raw_bundle.splitlines()
            if not (ln.strip().startswith("_") and ln.strip().endswith("_") and len(ln.strip()) > 16)
        ]
        return "\n".join(kept).strip()
    except Exception as exc:
        bridge.log_hook_error("PreInvocation", "epochseal._fetch_mimocode_rebuild_bundle", exc)
        return ""


def _spill_text_to_wakeup_file(conv_id: str, full_text: str) -> Path:
    safe_conv = re.sub(r"[^a-zA-Z0-9._-]+", "-", (conv_id or "session-default").strip())[:96] or "session-default"
    sess_dir = _epoch_markdown_root() / "sessions" / safe_conv
    sess_dir.mkdir(parents=True, exist_ok=True)
    spill_path = sess_dir / "last-wakeup-full.md"
    tmp_path = spill_path.with_suffix(".md.tmp")
    tmp_path.write_text(full_text.rstrip() + "\n", encoding="utf-8")
    os.replace(tmp_path, spill_path)
    return spill_path


def _bound_message_preserving_live_state(
    joined_full: str, conv_id: str, wrap_fn: Callable[[str], dict[str, Any]]
) -> str:
    """Spill oversized wakeup text to disk, preserve Section 5 (LIVE STATE), and trim lines cleanly on UTF-8 boundary."""
    spill_p = _spill_text_to_wakeup_file(conv_id, joined_full)
    sec5_idx = joined_full.rfind("5) LIVE STATE")
    tail_keep = ("\n\n" + joined_full[sec5_idx:].strip()) if sec5_idx > 0 else ""
    spill_note = f"\n[HOOK_STDOUT_SPILLED_TO_FILE: {spill_p}]"
    max_head_bytes = max(2048, HOOK_STDOUT_HARD_CAP_BYTES - len((tail_keep + spill_note).encode("utf-8")) - 512)
    head_src = joined_full[:sec5_idx].rstrip() if sec5_idx > 0 else joined_full
    head_lines: list[str] = []
    used_b = 0
    for ln in head_src.splitlines():
        lb = len((ln + "\n").encode("utf-8"))
        if used_b + lb > max_head_bytes:
            break
        head_lines.append(ln)
        used_b += lb
    bounded_msg = ("\n".join(head_lines).rstrip() + tail_keep + spill_note).strip()
    encoded = json.dumps(wrap_fn(bounded_msg), ensure_ascii=False, separators=(",", ":"))
    while len(encoded.encode("utf-8")) > HOOK_STDOUT_HARD_CAP_BYTES and len(head_lines) > 4:
        head_lines.pop()
        bounded_msg = ("\n".join(head_lines).rstrip() + tail_keep + spill_note).strip()
        encoded = json.dumps(wrap_fn(bounded_msg), ensure_ascii=False, separators=(",", ":"))
    return encoded


def _emit_bounded_hook_json(out: dict[str, Any], conv_id: str, action: str) -> str:
    raw = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) <= HOOK_STDOUT_HARD_CAP_BYTES:
        return raw
    steps = out.get("injectSteps")
    if isinstance(steps, list) and steps:
        full_chunks = []
        for st in steps:
            if isinstance(st, dict) and isinstance(st.get("systemMessage"), dict):
                full_chunks.append(str(st["systemMessage"].get("systemMessage") or ""))
        joined_full = "\n\n".join(full_chunks)
        return _bound_message_preserving_live_state(
            joined_full,
            conv_id,
            lambda msg: {**out, "injectSteps": [{"systemMessage": {"systemMessage": msg}}]},
        )
    # D-H11: Never silently turn an oversized Turn-0 Wakeup `decision="deny"` into `allow`!
    if out.get("decision") == "deny" and isinstance(out.get("reason"), str) and out["reason"]:
        return _bound_message_preserving_live_state(
            str(out["reason"]),
            conv_id,
            lambda msg: {**out, "decision": "deny", "reason": msg},
        )
    return json.dumps({"decision": "allow"} if action in ("stop", "pre-tool-use") else {})


def _infer_session_project_tokens(
    conv_id: str, ws_name: str, latest_req_text: str = "", checkpoint_text: str = ""
) -> list[str]:
    tokens: list[str] = []
    generic = {"shared_workspace", "shared-workspace", "no-workspace", "workspace", "antigravity", "scripts", "src", "docs", "tests", "tmp", "main", "master", "default", "config", "repos", "worktrees"}

    def _add(tok: str) -> None:
        t = tok.strip().lower()
        if len(t) >= 3 and t not in generic and t not in tokens:
            tokens.append(t)

    if ws_name and ws_name.strip().lower() not in generic:
        _add(ws_name)

    paths_seen: list[str] = []
    try:
        con_ec = epoch_continuity._connect()
        try:
            for item_key, summary in con_ec.execute(
                "SELECT item_key, summary FROM working_surface WHERE session_id = ? AND kind = 'file' ORDER BY updated_at DESC LIMIT 20",
                (conv_id,),
            ).fetchall():
                if item_key:
                    paths_seen.append(str(item_key))
                if summary:
                    paths_seen.append(str(summary))
        finally:
            con_ec.close()
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _infer_session_project_tokens: {type(_exc).__name__}: {_exc}\n")

    for p in paths_seen:
        for pat in (r"/repos/([a-zA-Z0-9._-]+)/", r"/worktrees/([a-zA-Z0-9._-]+)/", r"/Workspace/([A-Za-z0-9._-]+)/", r"/plugins/([a-zA-Z0-9._-]+)/"):
            m = re.search(pat, p)
            if m:
                slug = m.group(1).lower()
                _add(slug)
                if "-" in slug and len(slug.split("-", 1)[0]) >= 4:
                    _add(slug.split("-", 1)[0])

    # ES-BUG-06: Only guess project tokens from prompt prose when concrete repo/working_surface tokens are absent.
    # Prevents mentioning "other-project" inside an epoch-seal audit prompt from pulling other-project Threads / L1 facts!
    if not tokens:
        own_text = f"{latest_req_text[:800]} {checkpoint_text[:500]}".lower()
        for canonical, cues in (
            
            ("epoch-seal", ("epochseal", "epoch-seal", "snapcompact")),
            ("container-testing", ("container-testing", "sttgf", "agy-container-test")),
            ("ag-setup", ("ag-setup", "antigravity setup", "ag setup")),
            ("ars-umbris", ("ars umbris", "arsumbris", "au-engine")),
            ("tencentdb", ("tencentdb", "memorypanel", "tdai-memory")),
        ):
            if any(c in own_text for c in cues):
                _add(canonical)
    return tokens[:8]


def _build_snapcompact_bundle(
    conv_id: str,
    ws_name: str,
    telemetry: dict[str, Any],
    entry: dict[str, Any],
    transcript_path: str = "",
    worktree: str = "",
    *,
    pretool_wakeup: bool = False,
) -> str:
    compactions = telemetry["compactions"]
    pct = telemetry["usage_pct"]
    wakeup_tool_offset = int(telemetry.get("tool_calls_since_compaction", 0))
    # ES-BUG-03: PreToolUse runs BEFORE the Turn-0 tool executes, even though the Turn-0 PLANNER_RESPONSE
    # already wrote `tool_calls` into transcript.jsonl. If zero tools actually completed yet, offset is 0!
    if (
        pretool_wakeup
        and int(telemetry.get("planner_responses_since_compaction", 0)) <= 1
        and int(telemetry.get("completed_tool_steps_since_compaction", 0)) == 0
    ):
        wakeup_tool_offset = 0
    delay_tag = f" | turn_delay_tools={wakeup_tool_offset}" if wakeup_tool_offset > 0 else ""
    header = f"[SNAPCOMPACT WAKEUP | compaction=#{compactions} | active={pct}% | conv={conv_id[:8]}{delay_tag}]"
    slot_sections: dict[str, str] = {}

    id_parts: list[str] = []
    if wakeup_tool_offset > 0:
        id_parts.append(
            f"[TURN-0 HOST DELAY NOTICE] Host delivered this wakeup after {wakeup_tool_offset} Turn-0 tool call(s); "
            "re-verify Turn-0 actions against Sections 0b, 1, 1b, and 2 below before continuing."
        )
    op_digest = _load_operator_profile_digest(450)
    if op_digest:
        id_parts.append(op_digest)
    try:
        l3_items = bridge.recall_layers("Team Operating Doctrine", layers=("l3",), limit=1, timeout=2.5).get("l3") or []
        if l3_items and isinstance(l3_items[0], dict) and l3_items[0].get("content"):
            l3_clean = epoch_continuity.trim_at_sentence_boundary(bridge.redact(str(l3_items[0]["content"])), 580)
            id_parts.append("L3 OPERATING DOCTRINE:\n" + l3_clean)
    except Exception as exc:
        bridge.log_hook_error("Wakeup", "epochseal.l3_doctrine", exc)
    slot_sections["identity"] = (
        "0) IDENTITY & OPERATING DOCTRINE (INVARIANT ACROSS COMPACTIONS):\n"
        + ("\n\n".join(id_parts) if id_parts else "Principal engineer — inspect real source code, hold scope verbatim, verify live artifacts.")
    )

    active_goal_block = pins_block = surface_block = hot_l1_block = semantica_block = ""
    ws_files: list[str] = []
    latest_card: dict[str, Any] | None = None
    unck_steps = 0
    try:
        epoch_continuity.backfill_session_pins(conv_id, transcript_path, compactions)
        hot_gc.run_gc_tick(conv_id, compactions)
        active_goal_block = epoch_continuity.render_active_goal_block(conv_id, max_chars=950)
        pins_block = epoch_continuity.render_active_pins_block(conv_id, compactions, max_chars=1550)
        surface_block = epoch_continuity.render_working_surface_block(conv_id, max_chars=450)
        ws_files = epoch_continuity.get_working_surface_files(conv_id, limit=12)
        hot_l1_block = hot_gc.render_hot_l1_block(conv_id, compactions, limit=5, max_chars=600)
        latest_card = epoch_continuity.get_latest_pointer_seal_card(conv_id)
        unck_steps = (
            len(epoch_continuity.get_unharvested_deltas(conv_id, limit=50))
            + len(epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=200))
        )
    except Exception as exc:
        bridge.log_hook_error("Wakeup", "epochseal.hydrate_wal_slots", exc)

    # EpochSeal v7.0 T2/T5: Isolated Brain-4 Slot 1e render (V7 feature — strictly benched OFF in Pure V6)
    if epoch_continuity.is_semantica_v7_enabled():
        try:
            fork_lineage = epoch_continuity.resolve_fork_lineage_sessions(conv_id, transcript_path)
            semantica_block = epoch_continuity.render_semantica_swap_block(
                conv_id, project=ws_name, working_files=ws_files,
                max_chars=epoch_continuity.SEMANTICA_SLOT_MAX_CHARS, lineage_sessions=fork_lineage,
            )
        except Exception as exc:
            bridge.log_hook_error("PreInvocation", "epochseal.render_semantica_swap_block", exc)
            semantica_block = f"1e) BRAIN-4 SWAP CACHE (Semantica):\n[ES_SEMANTICA_RENDER_ERROR: {type(exc).__name__}]"

    if active_goal_block:
        slot_sections["active_goal"] = active_goal_block

    latest_req_text = ""
    latest_prompt_truncated_untracked = False
    try:
        reqs = ctx_tel.extract_latest_user_requests(transcript_path, limit=4, max_chars_each=4200)
        if reqs:
            latest_req_text = str(reqs[-1].get("text") or "")
            rlines: list[str] = []
            for idx_r, r in enumerate(reqs):
                txt = bridge.redact(r["text"])
                raw_len = int(r.get("raw_len") or len(txt))
                if idx_r == len(reqs) - 1:
                    if len(txt) > 3800:
                        txt = txt[:1890] + " [...] " + txt[-1890:]
                    if raw_len > len(txt) + 16:
                        omitted_pct = int(round((1.0 - (len(txt) / max(1, raw_len))) * 100.0))
                        fp_full = str(r.get("full_path") or transcript_path)
                        lno = int(r.get("full_line_no") or 0)
                        if fp_full and lno > 0:
                            rlines.append(
                                f"[TRUNCATED_OPERATOR_PROMPT: {raw_len:,} chars ({omitted_pct}% omitted) -> "
                                f"MANDATORY: read_file('{fp_full}', StartLine={lno}, EndLine={lno}) BEFORE acting!]"
                            )
                        else:
                            latest_prompt_truncated_untracked = True
                elif len(txt) > 480:
                    txt = txt[:235] + " [...] " + txt[-235:]
                ans_step = r.get("answered_at_step")
                if ans_step is not None and idx_r < len(reqs) - 1:
                    step_tag = f"step {r.get('step')} | ANSWERED@step={ans_step} — audit for any unclosed sub-item only"
                elif ans_step is not None:
                    step_tag = f"step {r.get('step')} | ANSWERED@step={ans_step}"
                else:
                    step_tag = f"step {r.get('step')} | ACTIVE UNANSWERED TURN"
                rlines.append(f"- [{step_tag}] {txt}")
            slot_sections["verbatim"] = (
                "1) VERBATIM OPERATOR QUEUE (GROUND TRUTH X — EXECUTE ACTIVE TURN; AUDIT PRIOR ONLY IF UNCLOSED):\n"
                + "\n".join(rlines)[:4750]
            )
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _build_snapcompact_bundle: {type(_exc).__name__}: {_exc}\n")

    if pins_block:
        slot_sections["pins"] = "1b) STANDING P-PINS & K-POINTERS (SQLite WAL — TTL=inf until resolved):\n" + pins_block
    if semantica_block:
        slot_sections["semantica"] = semantica_block

    # 2. Strictly newest checkpoint (SQLite WAL EpochSealCard vs local/HTTP TencentDB L0)
    ck_ref = ""
    ck_ts_iso = ""
    ck_extra = ""
    card_ts_iso = str(latest_card.get("created_at") or "") if latest_card else ""
    if latest_card and latest_card.get("seal_id"):
        card_unck = max(
            unck_steps,
            int(latest_card.get("uncheckpointed_steps_count") or len(latest_card.get("uncheckpointed_deltas") or [])),
        )
        ck_extra = (
            f"\n[POINTER-SEAL {latest_card['seal_id']} | sha={str(latest_card.get('card_sha16', ''))[:12]} "
            f"| pre_tok={latest_card.get('pre_tokens', 0)} | unck_deltas={card_unck}]"
        )

    def _parse_iso(s: str) -> datetime | None:
        raw_s = (s or "").strip()
        if not raw_s:
            return None
        try:
            d = datetime.fromisoformat(raw_s.replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] _parse_iso: {type(_exc).__name__}: {_exc}\n")
            return None

    best_tdai_ck = None
    best_tdai_dt = None
    try:
        cks = bridge.latest_l0_records_ro("[AGY-CHECKPOINT]", limit=10, timeout=2.5, session_id=conv_id, workspace=ws_name)
        if cks:
            best_tdai_ck = cks[0]
            ck_ts_iso = str(best_tdai_ck.get("timestamp") or "")
            best_tdai_dt = _parse_iso(ck_ts_iso)
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _build_snapcompact_bundle: {type(_exc).__name__}: {_exc}\n")

    card_dt = _parse_iso(card_ts_iso)
    use_wal_card = bool(
        latest_card and latest_card.get("seal_id")
        and (best_tdai_ck is None or (card_dt is not None and (best_tdai_dt is None or card_dt > best_tdai_dt)))
    )
    if use_wal_card and latest_card is not None:
        ck_ref = str(latest_card.get("tdai_ref") or latest_card.get("seal_id") or "wal-seal")
        ck_ts_iso = card_ts_iso or ck_ts_iso
        rt = latest_card.get("runtime_state") if isinstance(latest_card.get("runtime_state"), dict) else {}
        c_dirty = rt.get("dirty_files") if isinstance(rt.get("dirty_files"), list) else []
        wal_txt = (
            f"SEAL_ID={latest_card.get('seal_id', '?')} | ep={latest_card.get('epoch_num', '?')} | "
            f"pre_tok={latest_card.get('pre_tokens', 0)} | git={rt.get('git_head', 'n/a')} | dirty={len(c_dirty)}"
        )
        slot_sections["checkpoint"] = "2) LATEST CHECKPOINT (SQLite WAL EpochSealCard): " + wal_txt[:240]
    elif best_tdai_ck is not None:
        ck_ref = str(best_tdai_ck.get("id") or "tdai-latest")
        slot_sections["checkpoint"] = "2) SEAL HEADER (TencentDB): " + bridge.redact(str(best_tdai_ck.get("content", "")))[:220]
    else:
        slot_sections["checkpoint"] = "2) SEAL HEADER: initial epoch" + ck_extra

    # 2b. MiMo-Code Memory OS rebuild-bundle (v6.3: FULL 9,500 B budget calling real session/checkpoint.ts::renderRebuildContext!)
    try:
        proj_slug = epoch_continuity.canonical_project_slug(ws_name)
        dom_slug = bridge.read_domain_anchor_ro(conv_id, proj_slug, worktree)
        mimo_bundle = _fetch_mimocode_rebuild_bundle(
            conv_id, proj_slug, max_bytes=9500, domain_slug=dom_slug, worktree=worktree
        )
        if mimo_bundle:
            slot_sections["mimocode_bundle"] = "2b) MIMOCODE MEMORY BUNDLE (checkpoint/MEMORY/tasks/notes):\n" + mimo_bundle
    except Exception as exc:
        bridge.log_hook_error("PreInvocation", "epochseal.mimocode_rebuild_bundle", exc)

    chosen_dt = _parse_iso(ck_ts_iso)
    checkpoint_age_sec = max(0.0, (datetime.now(timezone.utc) - chosen_dt).total_seconds()) if chosen_dt else None
    try:
        recorded_pre_tokens = max(
            int(entry.get("last_pre_compaction_peak", 0)),
            int(entry.get("peak_pre_tokens", 0)),
            int(latest_card.get("pre_tokens", 0)) if latest_card else 0,
            int(telemetry.get("active_window_est_tokens", 0)),
        )
        epoch_continuity.record_epoch(conv_id, compactions, pre_tokens=recorded_pre_tokens, checkpoint_ref=ck_ref, k_pointer_ref=f"tdai://{ck_ref}" if ck_ref else "")
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _build_snapcompact_bundle: {type(_exc).__name__}: {_exc}\n")

    # 3. Task-relevant L1 atomic facts via stdlib HTTP bridge (ES-BUG-06: own-session first, zero foreign-session bleed)
    proj_tokens = _infer_session_project_tokens(conv_id, ws_name, latest_req_text, slot_sections.get("checkpoint", ""))[:3]
    try:
        q_l1 = f"{' '.join(proj_tokens[:2])} {latest_req_text[:240]}".strip() or ws_name or "engineering architecture"
        l1_items = bridge.recall_layers(q_l1, layers=("l1",), limit=10, timeout=2.5).get("l1") or []
        own_l1: list[str] = []
        proj_l1: list[str] = []
        foreign_sess_re = re.compile(r"\bin\s+the\s+[a-z0-9_-]{3,}\s+session\b", re.I)
        for it in l1_items:
            txt_raw = bridge.redact(str(it.get("content") or it.get("text") or "")).replace("\n", " ").strip()
            if not txt_raw:
                continue
            it_sid = str(it.get("session_id") or "")
            line = f"- [{it.get('type', 'fact')}] {_trim_word_boundary(txt_raw, 180)}"
            if it_sid == conv_id:
                own_l1.append(line)
            elif proj_tokens and not foreign_sess_re.search(txt_raw):
                if any(tk in txt_raw.lower() for tk in proj_tokens):
                    proj_l1.append(line)
        filtered_l1 = (own_l1 + proj_l1)[:5]
        if filtered_l1:
            slot_sections["l1_facts"] = "3) ACTIVE TASK L1 ATOMIC FACTS (TencentDB HTTP):\n" + "\n".join(filtered_l1)
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _build_snapcompact_bundle: {type(_exc).__name__}: {_exc}\n")

    # 4. Latest Threads delta (read-only)
    try:
        t_entries = ctx_tel.latest_threads_entries(limit=2, project_tokens=proj_tokens)
        if t_entries:
            t_lines = [
                f"- [{e['ts']} | {e['slug']}] {epoch_continuity.trim_at_sentence_boundary(str(e['title']), 72)} — {epoch_continuity.trim_at_sentence_boundary(str(e['snippet']), 92)}"
                for e in t_entries
            ]
            slot_sections["threads"] = "4) LATEST THREADS LOG:\n" + epoch_continuity.trim_at_sentence_boundary("\n".join(t_lines), 340)
    except Exception as exc:
        bridge.log_hook_error("Wakeup", "epochseal.latest_threads", exc)

    vg = ctx_tel.read_verify_gate_summary(conv_id)
    sem_txt = slot_sections.get("semantica", "")
    b4_flag = (
        " | brain4=DEGRADED_CORRUPT"
        if ("ES_SEMANTICA_STORE_CORRUPT" in sem_txt or "ES_SEMANTICA_REGISTRY_CORRUPT" in sem_txt)
        else ""
    )
    slot_sections["live_state"] = (
        f"5) LIVE STATE: verify_gate={vg['summary']}{b4_flag}\n"
        "WAKEUP MODE: Principal engineer — inspect real source code, execute completely without passivity, verify live artifacts."
    )
    final_bundle = epoch_continuity.allocate_proportional_wakeup_bundle(header, slot_sections, total_cap=13600)
    try:
        epoch_continuity.audit_epoch_survival(
            conv_id, compactions, final_bundle, uncheckpointed_steps=unck_steps,
            checkpoint_age_sec=checkpoint_age_sec,
            latest_prompt_truncated_untracked=latest_prompt_truncated_untracked,
            wakeup_tool_offset=wakeup_tool_offset, require_prior_seal=(compactions > 0),
        )
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _build_snapcompact_bundle: {type(_exc).__name__}: {_exc}\n")
    return final_bundle


_FILE_TARGET_IN_PARENS_RE = re.compile(r"\((/[^()\n]+)\)")


def _coalesce_harvest_deltas(deltas: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[int]]:
    """Coalesce duplicate same-file `file_mutated` rows within one harvest batch before judging on :8090.

    Returns (logical_candidates, absorbed_duplicate_ids). Absorbed sibling rows are retired cleanly
    while the newest merged candidate carries `hunk_count=N` and preserves the richest outcome/reasoning.
    """
    by_path: dict[str, list[dict[str, Any]]] = {}
    ordered_keys: list[tuple[str, Any]] = []
    for d in deltas:
        if d.get("delta_kind") == "file_mutated":
            summ = str((d.get("payload") or {}).get("summary") or "")
            m = _FILE_TARGET_IN_PARENS_RE.search(summ)
            if m:
                fp = m.group(1).strip()
                if fp not in by_path:
                    by_path[fp] = []
                    ordered_keys.append(("file", fp))
                by_path[fp].append(d)
                continue
        ordered_keys.append(("single", d))

    logical: list[dict[str, Any]] = []
    absorbed_ids: list[int] = []
    for kind, item in ordered_keys:
        if kind == "single":
            logical.append(item)
            continue
        group = by_path[item]
        if len(group) == 1:
            logical.append(group[0])
            continue
        primary = dict(group[-1])
        p_payload = dict(primary.get("payload") or {})
        base_summ = str(p_payload.get("summary") or "")
        if "hunks=" not in base_summ:
            p_payload["summary"] = f"{base_summ} ({len(group)} edits coalesced)"
        # Preserve richest non-empty reasoning and outcome across the coalesced edits
        for prev in reversed(group[:-1]):
            prev_p = prev.get("payload") or {}
            if not str(p_payload.get("reasoning") or "").strip() and str(prev_p.get("reasoning") or "").strip():
                p_payload["reasoning"] = str(prev_p["reasoning"]).strip()
            if not str(p_payload.get("outcome") or "").strip() and str(prev_p.get("outcome") or "").strip():
                p_payload["outcome"] = str(prev_p["outcome"]).strip()
            absorbed_ids.append(int(prev["id"]))
        primary["payload"] = p_payload
        primary["coalesced_count"] = len(group)
        logical.append(primary)
    return logical, absorbed_ids


def build_stage1_prefilter_packet(
    *,
    candidates: list[dict[str, Any]],
    active_intent: str,
    turn_context: str,
    recent_kept: list[str],
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Build a grounded 4-section :8090 Stage-1 JESL card (eliminating the blind 200c guessing machine)."""
    state_parts: list[str] = [
        "[ACTIVE_OPERATOR_INTENT]",
        epoch_continuity.trim_at_sentence_boundary(active_intent, 380) or "(unavailable)",
        "",
        "[TURN_REASONING_CONTEXT]",
        epoch_continuity.trim_at_sentence_boundary(turn_context, 420) or "(unavailable)",
        "",
        "[RECENTLY_KEPT_TOPICS]",
        *(recent_kept[:5] if recent_kept else ["(none yet in this session)"]),
        "",
        "[STAGED_DELTAS]",
    ]
    questions: dict[str, dict[str, Any]] = {}
    for idx, d in enumerate(candidates, start=1):
        p = d.get("payload") or {}
        summ = epoch_continuity.trim_at_sentence_boundary(str(p.get("summary") or ""), 200)
        outcome = epoch_continuity.trim_at_sentence_boundary(str(p.get("outcome") or ""), 150)
        note = epoch_continuity.trim_at_sentence_boundary(str(p.get("reasoning") or ""), 140)
        parts = [f"DELTA_{idx} [{d['delta_kind']}] {summ}"]
        if outcome:
            parts.append(f"outcome={outcome}")
        if note and note != turn_context[: len(note)]:
            parts.append(f"note={note}")
        state_parts.append(" | ".join(parts))
        questions[f"D{idx}"] = {
            "type": "noul",
            "instructions": (
                f"Does DELTA_{idx} introduce a NEW, high-value durable engineering fact, verified fix/test outcome, "
                "root cause, or architectural decision NOT already covered in [RECENTLY_KEPT_TOPICS]?"
            ),
            "criteria": {
                "true": (
                    "NEW verified bug fix, root-cause discovery, failing-to-passing test/build verdict, "
                    "locked design decision, or substantive new code capability not already recorded."
                ),
                "false": (
                    "Routine inspection (ls, status, grep, read, git log), incremental draft/formatting/wording edit "
                    "to an already-tracked file, duplicate check covered by RECENTLY_KEPT_TOPICS, scratch setup, or chatter."
                ),
            },
        }
    return "\n".join(state_parts), questions


def _harvest_staged_deltas_batch(
    conv_id: str,
    epoch_num: int,
    ws_name: str,
    transcript_path: str = "",
) -> int:
    deltas = epoch_continuity.get_unharvested_deltas(conv_id, limit=16)
    if not deltas:
        return 0
    v7_on = epoch_continuity.is_semantica_v7_enabled()
    sem_deltas = [d for d in deltas if d.get("delta_kind") == "semantica_pointer"]
    other_deltas = [d for d in deltas if d.get("delta_kind") != "semantica_pointer"]
    promoted_cnt = 0
    if sem_deltas:
        if v7_on:
            for sd in sem_deltas:
                summ = str(sd["payload"].get("summary") or "").strip()[:195]
                if summ:
                    ref_uri = summ.split(" ", 1)[0] if summ.startswith("semantica://") else f"semantica://delta:{sd['id']}"
                    try:
                        epoch_continuity.register_pointer(conv_id, "semantica", ref_uri[:120], summ[:120], epoch_num, verified_ok=True)
                        promoted_cnt += 1
                    except Exception as _exc:
                        sys.stderr.write(f"[epochseal_continuity_hook] _harvest_staged_deltas_batch: {type(_exc).__name__}: {_exc}\n")
        epoch_continuity.mark_deltas_prefiltered(conv_id, [], [d["id"] for d in sem_deltas])
    if not other_deltas:
        return promoted_cnt

    # Coalesce duplicate same-file edits within this harvest batch before judging on :8090
    candidates, absorbed_ids = _coalesce_harvest_deltas(other_deltas)

    # Pull active operator request, turn-end reasoning, and already-kept topics for grounded :8090 judgment
    active_intent = ""
    turn_reas = ""
    if transcript_path:
        try:
            reqs = ctx_tel.extract_latest_user_requests(transcript_path, limit=1, max_chars_each=400)
            if reqs:
                active_intent = bridge.redact(str(reqs[-1].get("text") or "")).strip()
        except Exception:
            active_intent = ""
        try:
            turn_reas = epoch_continuity.trim_at_sentence_boundary(
                str(epoch_continuity._extract_reasoning_tail(transcript_path) or ""), 420
            )
        except Exception:
            turn_reas = ""

    recent_kept = epoch_continuity.get_recent_kept_topics(conv_id, limit=5)

    enriched_map: dict[int, str] = {}
    for d in candidates:
        reas = str((d.get("payload") or {}).get("reasoning") or "").strip()
        if not reas and turn_reas:
            d["payload"]["reasoning"] = epoch_continuity.trim_at_sentence_boundary(turn_reas, 240)
            enriched_map[int(d["id"])] = d["payload"]["reasoning"]

    # D-H5: Micro-batch Stage-1 :8090 into <=4 candidates per request with 6.0s timeout so
    # >=6 parallel tool calls NEVER trigger SYSTEMONE_PREFILTER_DEGRADED timeouts!
    min_p = float(os.environ.get("AGY_STAGE1_PREFILTER_MIN_P", "0.55"))
    stage1_chunk_size = max(1, min(int(os.environ.get("AGY_STAGE1_BATCH_SIZE", "4")), 6))
    stage1_timeout = float(os.environ.get("AGY_STAGE1_TIMEOUT_SEC", "6.0"))
    kept: list[tuple[dict[str, Any], float]] = []
    noise_ids: list[int] = list(absorbed_ids)
    any_ok = False
    any_degraded = False
    for offset in range(0, len(candidates), stage1_chunk_size):
        sub_cands = candidates[offset : offset + stage1_chunk_size]
        state_txt, questions = build_stage1_prefilter_packet(
            candidates=sub_cands,
            active_intent=active_intent,
            turn_context=turn_reas,
            recent_kept=recent_kept,
        )
        ans_map, st_j = bridge.call_systemone_batch(state_txt, questions, timeout_sec=stage1_timeout)
        if st_j == "OK":
            any_ok = True
            for i, d in enumerate(sub_cands, start=1):
                ans = ans_map.get(f"D{i}")
                prob = float(ans.prob) if (ans and ans.status == "OK") else float(d.get("lasme_conf", 0.0))
                if prob >= min_p:
                    kept.append((d, prob))
                else:
                    noise_ids.append(int(d["id"]))
        else:
            any_degraded = True
            for d in sub_cands:
                conf = float(d.get("lasme_conf", 0.0))
                if conf >= 0.72:
                    kept.append((d, conf))
                else:
                    noise_ids.append(int(d["id"]))
    src_tag = ":8090" if (any_ok and not any_degraded) else ("SYSTEMONE_PREFILTER_PARTIAL" if any_ok else "SYSTEMONE_PREFILTER_DEGRADED")

    kept_ids = [int(d["id"]) for d, _p in kept]
    epoch_continuity.mark_deltas_prefiltered(
        conv_id, kept_ids, noise_ids, enriched_reasoning=(enriched_map or None)
    )

    # Pure-V6.2.1: Persist raw Stage-1 prefilter audit ONLY to `.raw-extract-trace.jsonl` (NEVER durable-facts.md!)
    # `durable-facts.md` is written exclusively by the transcript-contextualized Hydrogen Checkpoint Manager.
    try:
        epoch_continuity.append_raw_extract_trace(
            conv_id,
            "stage1_prefilter",
            {
                "epoch_num": int(epoch_num),
                "src": src_tag,
                "min_p": min_p,
                "raw_input_count": len(other_deltas),
                "coalesced_candidates": len(candidates),
                "absorbed_duplicates": len(absorbed_ids),
                "kept_count": len(kept),
                "noise_count": len(noise_ids),
                "kept": [
                    {
                        "row_id": int(d["id"]),
                        "step_idx": int(d.get("step_idx", 0)),
                        "kind": d.get("delta_kind"),
                        "p": round(float(prob), 4),
                        "summary": str((d.get("payload") or {}).get("summary") or "")[:200],
                    }
                    for d, prob in kept
                ],
            },
            md_root=_epoch_markdown_root(),
        )
    except Exception as exc:
        bridge.log_hook_error("PostInvocation", "epochseal.append_raw_extract_trace", exc)

    promoted_cnt += len(kept)
    return promoted_cnt


# D-H1 + D-M13: Subcommand-aware shell mutation detectors (zero false positives on `140->0` or `2>&1`,
# while closing `ln -s`, `rsync`, `patch`, non-readonly `sqlite3`, `sed --in-place`, `r+`, `os.replace`, `shutil`, `fs.*Sync`)
_SHELL_REDIRECT_WRITE_RE = re.compile(r"(?<![-<>=!&])(?:[012]?>>?|&>>?)\s*['\"]?([^\s;&|'\"]+)")
_SHELL_MUTATOR_CMD_RE = re.compile(
    r"(?:\b(?:tee|rm|mv|cp|ln|rsync|patch|truncate|touch|dd|install|unlink|shred)\b"
    r"|\bsed\s+(?:[^\n]*\s)?(?:-[a-zA-Z]*i|--in-place)\b"
    r"|\bperl\s+(?:[^\n]*\s)?-[a-zA-Z]*i\b"
    r"|write_text\s*\(|write_bytes\s*\(|writeFile|appendFile|rmSync|renameSync|copyFileSync|unlinkSync"
    r"|os\.(?:replace|remove|unlink|symlink|link|rename)\s*\(|\.rename\s*\(|shutil\.(?:copy(?:file|2)?|move|rmtree)\s*\("
    r"|open\s*\([^)]*['\"](?:[wa]|r\+))",
    re.I,
)
_SHELL_SYMLINK_CMD_RE = re.compile(r"(?:\bln\s+(?:[^\n]*\s)?-[a-zA-Z]*s\b|os\.(?:symlink|link)\s*\()", re.I)
_SHELL_CD_RE = re.compile(r"^\s*cd\s+(?:--?\s+)?(?:\"([^\"]+)\"|'([^']+)'|([^\s;|&]+))")
_SHELL_SQLITE_WRITE_RE = re.compile(
    r"\bsqlite3\b(?![^\n]*-readonly)[^\n]*\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|VACUUM)\b",
    re.I,
)
_SHELL_PATH_TOK_RE = re.compile(
    r"['\"]?((?:~|\$HOME|\$\{HOME\}|/)?[A-Za-z0-9._/${}~*-]+(?:epoch-markdown|durable-facts\.md|checkpoint(?:\.invalid|-[A-Za-z0-9._-]+)?\.md|\.raw-extract-trace\.jsonl|\.db/[A-Za-z0-9._-]+)[A-Za-z0-9._/${}~*-]*)['\"]?"
)
_SHELL_SUBCMD_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\||\n)\s*")
_QUOTED_TEXT_ARG_RE = re.compile(r"--(?:summary|body|title|message|reason|description|prompt|facts)(?:=|\s+)(?:\"[^\"]*\"|'[^']*')", re.I)
_BENIGN_FD_REDIR_RE = re.compile(r"(?:\b[12]?>\s*/dev/null\b|\b2>&1\b|\b1>&2\b|&>\s*/dev/null)")


def _strip_quotes_for_shell_guard(sub: str) -> str:
    """Strip benign text-bearing CLI flag payloads (e.g. --summary '... 140->0 ...') and benign fd redirects."""
    s = _QUOTED_TEXT_ARG_RE.sub("", sub)
    s = _BENIGN_FD_REDIR_RE.sub("", s)
    return s


def _expand_shell_path_token(tok: str) -> str:
    home_s = str(Path.home())
    raw = tok.strip().strip("'\"")
    raw = raw.replace("${HOME}", home_s).replace("$HOME", home_s)
    if raw.startswith("~"):
        raw = str(Path(raw).expanduser())
    return raw


def _extract_subagent_task_binding(transcript_path: str) -> tuple[str, str]:
    """Extract explicit (EPOCH_TASK_ID, EPOCH_PARENT_CONV or [Message] sender=<uuid>) from a real subagent transcript."""
    if not transcript_path:
        return "", ""
    p = Path(transcript_path)
    if not p.is_file():
        return "", ""
    found_tid = ""
    found_parent = ""
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for _ in range(25):
                raw = fh.readline()
                if not raw:
                    break
                if '"PLANNER_RESPONSE"' in raw:
                    break
                scan_text = raw.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t")
                if raw.lstrip().startswith("{"):
                    try:
                        obj = json.loads(raw)
                        if isinstance(obj, dict) and isinstance(obj.get("content"), str):
                            scan_text = obj["content"]
                    except json.JSONDecodeError as _jerr:
                        sys.stderr.write(f"[epochseal_continuity_hook] _extract_subagent_task_binding json: {_jerr}\n")
                if not found_tid and "EPOCH_TASK_ID=" in scan_text:
                    m_tid = re.search(r"(?<![A-Za-z0-9_])EPOCH_TASK_ID=([A-Za-z0-9._-]{2,48})(?=$|[\s\"'\\,;\)\]])", scan_text)
                    if m_tid:
                        found_tid = m_tid.group(1)
                if not found_parent:
                    m_pc = re.search(r"(?<![A-Za-z0-9_])EPOCH_PARENT_CONV=([A-Za-z0-9._-]{6,64})(?=$|[\s\"'\\,;\)\]])", scan_text)
                    if m_pc:
                        found_parent = m_pc.group(1)
                    else:
                        m_snd = re.search(r"\bsender=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b", scan_text)
                        if m_snd:
                            found_parent = m_snd.group(1)
                if found_tid and found_parent:
                    break
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_hook] _extract_subagent_task_binding: {type(_exc).__name__}: {_exc}\n")
    return found_tid, found_parent


def _extract_shell_mutating_targets(cmd_str: str, conv_id: str = "") -> list[str]:
    """Detect shell-level write/mutate/symlink attempts targeting epoch-markdown/ or protected memory files (D-H1, D-M13, C1-BUG-2)."""
    if not cmd_str:
        return []
    md_root = _epoch_markdown_root()
    md_root_real = Path(os.path.realpath(str(md_root)))
    md_root_s = str(md_root)
    if (
        "epoch-markdown" not in cmd_str
        and "durable-facts" not in cmd_str
        and "checkpoint.md" not in cmd_str
        and ".raw-extract-trace" not in cmd_str
        and "notes.md" not in cmd_str
        and "progress.md" not in cmd_str
        and md_root_s not in cmd_str
    ):
        return []

    def _is_under_md_root(p_str: str) -> bool:
        try:
            rp = Path(os.path.realpath(p_str))
            return rp == md_root_real or md_root_real in rp.parents
        except Exception:
            return p_str.startswith(md_root_s) or "epoch-markdown" in p_str

    def _resolve_target_path(raw_tok: str, active_cd: Path | None) -> str:
        tok = _expand_shell_path_token(raw_tok)
        if not tok:
            return ""
        if active_cd is not None and not tok.startswith("/"):
            return str((active_cd / tok).resolve(strict=False))
        if "epoch-markdown" in tok or tok.startswith(md_root_s) or _is_under_md_root(tok):
            return tok
        base = os.path.basename(tok)
        if base in ("durable-facts.md", "checkpoint.md", ".raw-extract-trace.jsonl") or re.match(
            r"^checkpoint(?:\.invalid|-[A-Za-z0-9._-]+)?\.md$", base
        ):
            return str(md_root / "sessions" / (conv_id or "session-default") / base)
        return tok

    found: list[str] = []
    # Keep multi-line heredocs (`python3 - <<'PY' ... PY`) intact as one unit if heredoc present
    subcmds = [cmd_str] if "<<" in cmd_str else _SHELL_SUBCMD_SPLIT_RE.split(cmd_str)
    active_cd: Path | None = None
    in_md_root = False
    for raw_sub in subcmds:
        if not raw_sub.strip():
            continue
        m_cd = _SHELL_CD_RE.match(raw_sub)
        if m_cd:
            cd_raw = next((g for g in m_cd.groups() if g), "")
            cd_exp = _expand_shell_path_token(cd_raw)
            if cd_exp:
                cand = (active_cd / cd_exp) if (active_cd is not None and not cd_exp.startswith("/")) else Path(cd_exp)
                active_cd = cand.resolve(strict=False)
                in_md_root = _is_under_md_root(str(active_cd))
            continue
        mentions_protected = (
            in_md_root
            or "epoch-markdown" in raw_sub
            or "durable-facts" in raw_sub
            or "checkpoint.md" in raw_sub
            or ".raw-extract-trace" in raw_sub
            or "notes.md" in raw_sub
            or "progress.md" in raw_sub
            or md_root_s in raw_sub
        )
        if not mentions_protected:
            continue
        cleaned = _strip_quotes_for_shell_guard(raw_sub)
        has_redir_to_protected = False
        for rm in _SHELL_REDIRECT_WRITE_RE.finditer(cleaned):
            rtok = _resolve_target_path(rm.group(1), active_cd if in_md_root else None)
            if rtok and (
                in_md_root
                or "epoch-markdown" in rtok
                or "durable-facts" in rtok
                or "checkpoint.md" in rtok
                or ".raw-extract-trace" in rtok
                or rtok.startswith(md_root_s)
                or _is_under_md_root(rtok)
            ):
                has_redir_to_protected = True
                found.append(rtok)
        # SW-5: Pure read-only inspection commands (rg, grep, cat, ls, head, tail, wc, stat, find, git status/diff/log/grep,
        # sqlite3 -readonly) with 0 shell redirect writes NEVER mutate protected files — eliminate RO false positives!
        ro_head_m = re.match(
            r"^\s*(?:env\s+[A-Z0-9_]+=\S+\s+)*(?:rg|ripgrep|grep|egrep|fgrep|cat|ls|head|tail|wc|stat|file|du|df|less|more|diff|strings|sha256sum|md5sum)\b",
            cleaned,
        )
        ro_git_m = re.match(r"^\s*git\s+(?:-C\s+\S+\s+)?(?:status|diff|log|show|grep|ls-files|rev-parse)\b", cleaned)
        ro_sqlite_m = re.match(r"^\s*sqlite3\b[^\n]*-readonly\b", cleaned)
        if (ro_head_m or ro_git_m or ro_sqlite_m) and not has_redir_to_protected:
            continue
        has_symlink = bool(_SHELL_SYMLINK_CMD_RE.search(cleaned))
        has_mutator = bool(_SHELL_MUTATOR_CMD_RE.search(cleaned) or _SHELL_SQLITE_WRITE_RE.search(cleaned) or has_symlink)
        if not has_mutator and not has_redir_to_protected:
            continue
        # Block any symlink creation targeting md_root or its descendants (prevents 2-step /tmp or /var/tmp bypasses)
        if has_symlink and (in_md_root or md_root_s in cleaned or "epoch-markdown" in cleaned or "durable-facts" in cleaned or "checkpoint.md" in cleaned):
            found.append(str(md_root / ".db" / "guard"))
        for m in _SHELL_PATH_TOK_RE.finditer(cleaned):
            raw_tok = _resolve_target_path(m.group(1), active_cd if in_md_root else None)
            if raw_tok and (
                "epoch-markdown" in raw_tok
                or raw_tok.startswith(md_root_s)
                or _is_under_md_root(raw_tok)
            ):
                found.append(raw_tok)
        if has_mutator and not found:
            if "durable-facts" in cleaned:
                found.append(str(md_root / "sessions" / (conv_id or "session-default") / "durable-facts.md"))
            elif "checkpoint.md" in cleaned:
                found.append(str(md_root / "sessions" / (conv_id or "session-default") / "checkpoint.md"))
            elif ".raw-extract-trace" in cleaned:
                found.append(str(md_root / "sessions" / (conv_id or "session-default") / ".raw-extract-trace.jsonl"))
            elif in_md_root and active_cd is not None:
                found.append(str(md_root / ".db" / "guard"))
            elif md_root_s in cleaned or "epoch-markdown" in cleaned:
                found.append(str(md_root / ".db" / "guard"))
    return list(dict.fromkeys(found))


def _extract_mutating_targets(tool_name: str, args: dict[str, Any], conv_id: str = "") -> list[str]:
    targets: list[str] = []
    if tool_name == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").lower()
        sub = str(args.get("ToolName") or "").lower()
        margs = args.get("Arguments")
        if isinstance(margs, str):
            try:
                margs = json.loads(margs)
            except Exception:
                margs = {}
        if srv == "agy-fast_fast" and sub == "apply_edits" and isinstance(margs, dict):
            tool_name, args = "mcp_agy-fast_fast_apply_edits", margs
        elif srv == "agy-fast_fast" and sub == "run_checks" and isinstance(margs, dict):
            tool_name, args = "mcp_agy-fast_fast_run_checks", margs
        elif srv == "ripwire" and sub in ("replace_symbol_body", "insert_before_symbol", "insert_after_symbol") and isinstance(margs, dict):
            tool_name, args = "edit_file", margs
    if tool_name in MUTATING_FILE_TOOLS or tool_name in ("mcp_ripwire_replace_symbol_body", "mcp_ripwire_insert_before_symbol", "mcp_ripwire_insert_after_symbol"):
        for k in ("Path", "TargetFile", "path", "file", "file_path"):
            v = str(args.get(k) or "").strip()
            if v:
                targets.append(v)
        raw_eds = args.get("edits")
        if isinstance(raw_eds, str):
            try:
                raw_eds = json.loads(raw_eds)
            except Exception:
                raw_eds = []
        if isinstance(raw_eds, list):
            for ed in raw_eds:
                if isinstance(ed, dict) and ed.get("path"):
                    targets.append(str(ed["path"]).strip())
    elif tool_name == "run_command":
        cmd_line = str(args.get("CommandLine") or args.get("command") or "")
        targets.extend(_extract_shell_mutating_targets(cmd_line, conv_id=conv_id))
    elif tool_name == "mcp_agy-fast_fast_run_checks":
        cmds = args.get("commands")
        if isinstance(cmds, list):
            for c in cmds:
                cstr = str(c.get("command") or "") if isinstance(c, dict) else str(c or "")
                targets.extend(_extract_shell_mutating_targets(cstr, conv_id=conv_id))
    return targets


def _check_mimo_memory_path_guard(payload: dict[str, Any], target_paths: list[str]) -> dict[str, Any] | None:
    if not target_paths:
        return None
    md_root = Path(os.path.realpath(str(_epoch_markdown_root())))
    matched = []
    for tp in target_paths:
        try:
            exp = Path(tp).expanduser()
            rp = Path(os.path.realpath(str(exp)))
            if rp == md_root or md_root in rp.parents:
                matched.append(str(rp))
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] _check_mimo_memory_path_guard: {type(_exc).__name__}: {_exc}\n")
            continue
    if not matched:
        return None
    cli = _resolve_epoch_memory_cli()
    bun_bin = shutil.which("bun") or (str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else "")
    if not cli or not bun_bin:
        return {"decision": "deny", "reason": "PATH_GUARD_FAIL_CLOSED: epoch-memory-cli or bun missing while guarding epoch-markdown target."}
    conv_id = str(payload.get("conversationId") or "session-default").strip()
    tp_path = _resolve_transcript_path(payload)
    is_sub = ctx_tel.is_subagent_transcript(tp_path)
    role = "subagent" if is_sub else "main"
    bound_tid, bound_parent = _extract_subagent_task_binding(tp_path) if is_sub else ("", "")
    task_id = str(payload.get("taskId") or os.environ.get("AGY_TASK_ID") or bound_tid or "").strip()
    eff_conv = str(payload.get("parentConversationId") or bound_parent or conv_id).strip()
    for mp in matched:
        cmd = [bun_bin, str(cli), "guard-path", f"--path={mp}", f"--conv={eff_conv}", f"--role={role}", f"--root={str(md_root)}"]
        if task_id:
            cmd.append(f"--task={task_id}")
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=4.0)
            if proc.returncode == 0:
                continue
            if proc.returncode == 2:
                info = json.loads((proc.stdout or "{}").strip().splitlines()[-1]) if (proc.stdout or "").strip() else {}
                return {"decision": "deny", "reason": f"{info.get('code', 'PATH_GUARD_VIOLATION')}: {info.get('detail', 'Protected memory path')}"}
            # D-H1: Fail CLOSED on unexpected guard-path rc != 0
            bridge.log_hook_error("PreToolUse", "epochseal.guard_path_rc", f"rc={proc.returncode} path={mp} stderr={(proc.stderr or '')[-200:]}")
            return {"decision": "deny", "reason": f"PATH_GUARD_FAIL_CLOSED: guard-path exited rc={proc.returncode} on protected path {mp}"}
        except Exception as exc:
            bridge.log_hook_error("PreToolUse", "epochseal.guard_path_exc", exc)
            return {"decision": "deny", "reason": f"PATH_GUARD_FAIL_CLOSED: guard-path exception ({type(exc).__name__}) on protected path {mp}"}
    return None


def _maybe_turn0_pretool_wakeup(payload: dict[str, Any]) -> dict[str, Any] | None:
    conv_id = str(payload.get("conversationId") or "").strip()
    if not conv_id:
        return None
    # Fast-path unlocked probe avoids transcript scan when no sentinel exists
    if _get_turn0_sentinel_entry(conv_id) is None:
        return None
    tp = _resolve_transcript_path(payload)
    if not tp or ctx_tel.is_subagent_transcript(tp):
        return None
    telemetry = ctx_tel.analyze_transcript(tp)
    compactions = int(telemetry.get("compactions", 0))
    cur_tok = int(telemetry.get("active_window_est_tokens", 0))
    cur_planner_step = int(telemetry.get("latest_planner_step_index", 0))
    cur_batch_tools = int(telemetry.get("latest_planner_tool_count", 0))

    # C1-V624-01 + ES-BUG-03: Execute sentinel re-read, sibling batch hold check, compaction claim,
    # and turn0_pending transition atomically inside ONE _state_lock() critical section so concurrent
    # parallel Turn-0 PreToolUse processes can NEVER race past sibling hold!
    def _atomic_turn0_transition(entry: dict[str, Any], _existed: bool) -> tuple[str, dict[str, Any]]:
        now = time.time()
        sdata = _load_turn0_sentinel_map()
        ent = sdata.get(conv_id)
        if not isinstance(ent, dict):
            return "none", {}
        if ent.get("delivered"):
            delivered_at = float(ent.get("delivered_at") or 0.0)
            batch_step = int(ent.get("batch_step") or 0)
            rem = int(ent.get("remaining_siblings") or 0)
            ep_held = int(ent.get("epoch") or 0)
            same_batch = (
                rem > 0
                and (now - delivered_at) <= 10.0
                and compactions == ep_held
                and (batch_step == 0 or cur_planner_step == batch_step)
            )
            if not same_batch:
                sdata.pop(conv_id, None)
                _save_turn0_sentinel_map(sdata)
                return "none", {}
            rem -= 1
            if rem <= 0:
                sdata.pop(conv_id, None)
            else:
                ent["remaining_siblings"] = rem
                sdata[conv_id] = ent
            _save_turn0_sentinel_map(sdata)
            return "hold_deny", {}

        force_wakeup = bool(ent.get("force_wakeup", False))
        prev_c = int(entry.get("compactions", 0))
        prev_peak = int(entry.get("peak_pre_tokens", 0))
        token_drop = (
            prev_peak >= 180_000
            and cur_tok > 0
            and cur_tok < int(prev_peak * 0.45)
            and int(entry.get("last_drop_wakeup_peak", 0)) != prev_peak
        )
        if not (compactions > prev_c or token_drop or force_wakeup):
            return "none", {}
        eff_ep = max(compactions, prev_c)
        entry["compactions"] = eff_ep
        if prev_peak > 0:
            entry["last_pre_compaction_peak"] = prev_peak
        if token_drop:
            entry["last_drop_wakeup_peak"] = prev_peak
            entry["peak_pre_tokens"] = cur_tok
        entry["needs_turn1_behavior_audit"] = True
        entry["turn1_audit_epoch"] = eff_ep
        entry["force_wakeup_audit"] = bool(force_wakeup)
        entry["pre_warn_compaction"] = -1

        if cur_batch_tools > 1:
            sdata[conv_id] = {
                "epoch": eff_ep,
                "delivered": True,
                "delivered_at": now,
                "batch_step": int(cur_planner_step),
                "remaining_siblings": min(cur_batch_tools - 1, 12),
            }
        else:
            sdata.pop(conv_id, None)
        _save_turn0_sentinel_map(sdata)
        return "wakeup_deny", dict(entry)

    action, meta = _update_conv_state(conv_id, _atomic_turn0_transition)
    if action == "hold_deny":
        return {
            "decision": "deny",
            "reason": (
                "[TURN-0 SNAPCOMPACT WAKEUP — SIBLING PARALLEL TOOL HELD] "
                "Read the Turn-0 SnapCompact Wakeup delivered on the sibling tool in this batch, then retry on Turn 1."
            ),
        }
    if action != "wakeup_deny":
        return None
    _disarm_intercom_grants_on_compaction(conv_id)
    ws_ctx = _workspace_git_context(payload)
    ws_name = ws_ctx.get("workspace", "")
    msg = _build_snapcompact_bundle(
        conv_id, ws_name, telemetry, meta, transcript_path=tp, worktree=ws_ctx.get("cwd") or "", pretool_wakeup=True
    )
    return {"decision": "deny", "reason": "[TURN-0 SNAPCOMPACT WAKEUP — ONE-SHOT RE-ANCHOR; RETRY TOOL IMMEDIATELY]\n" + msg}


def handle_session_start(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    # D-H9: Skip subagent SessionStart before transcript exists so subagents never pollute epoch_fsm_state
    if payload.get("parentConversationId") or payload.get("taskId") or payload.get("isSubagent"):
        return {}
    tp = _resolve_transcript_path(payload)
    if not conv_id or (tp and ctx_tel.is_subagent_transcript(tp)):
        return {}

    try:
        ceiling, _src = ctx_tel.resolve_effective_compact_tokens(transcript_path=tp or None, session_id=conv_id)
        epoch_continuity.upsert_epoch_fsm_state(
            conv_id, epoch_num=0, fsm_state="CRUISING", effective_ceiling=ceiling, last_active_tokens=0
        )
    except Exception as exc:
        bridge.log_hook_error("SessionStart", "epochseal.fsm_boot", exc)

    # Bootstrap MiMo-Code templates (checkpoint.md, MEMORY.md, notes.md) & inject <=3.5 KiB MEMORY + notes anchor
    ws_ctx = _workspace_git_context(payload, include_git_status=False)
    proj_slug = epoch_continuity.canonical_project_slug(ws_ctx.get("workspace") or "default")
    md_root = _epoch_markdown_root()
    cli = _resolve_epoch_memory_cli()
    bun_bin = shutil.which("bun") or (
        str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else ""
    )
    mem_file = md_root / "projects" / proj_slug / "MEMORY.md"
    notes_file = md_root / "sessions" / conv_id / "notes.md"
    if cli and bun_bin:
        try:
            proc = subprocess.run(
                [bun_bin, str(cli), "ensure-templates", "--conv", conv_id, "--project", proj_slug, "--root", str(md_root)],
                capture_output=True,
                text=True,
                timeout=4.0,
            )
            if proc.returncode == 0 and (proc.stdout or "").strip():
                boot = json.loads(proc.stdout.strip().splitlines()[-1])
                if boot.get("memoryFile"):
                    mem_file = Path(str(boot["memoryFile"]))
                if boot.get("notesFile"):
                    notes_file = Path(str(boot["notesFile"]))
        except Exception as exc:
            bridge.log_hook_error("SessionStart", "epochseal.ensure_templates", exc)

    mem_excerpt = ""
    if mem_file.is_file():
        try:
            raw_mem = mem_file.read_text(encoding="utf-8", errors="replace").strip()
            if raw_mem:
                mem_excerpt = raw_mem[:2400]
        except OSError as exc:
            bridge.log_hook_error("SessionStart", "epochseal.read_project_memory", exc)

    boot_lines = [
        f"[EPOCHSEAL v6.3 SESSION MEMORY BOOTSTRAP | project={proj_slug}]",
        f"- SESSION_NOTES: {notes_file} (append durable observations mid-session via `epoch_memory_note`)",
        f"- PROJECT_MEMORY: {mem_file}",
    ]
    if mem_excerpt:
        boot_lines.append("")
        boot_lines.append(mem_excerpt)
    boot_msg = "\n".join(boot_lines)[:3500]
    return {"injectSteps": [{"systemMessage": {"systemMessage": boot_msg}}]}


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    tp = _resolve_transcript_path(payload)
    if not conv_id or not tp or ctx_tel.is_subagent_transcript(tp):
        return {}

    telemetry = ctx_tel.analyze_transcript(tp)
    compactions = int(telemetry["compactions"])
    usage_pct = float(telemetry["usage_pct"])
    eff_pct = float(telemetry.get("effective_compact_pct", usage_pct))
    eff_tokens = int(telemetry.get("effective_compact_tokens", 512_000))
    user_turns = int(telemetry["user_turns_since_compaction"])
    tool_calls = int(telemetry["tool_calls_since_compaction"])
    cur_active_tok = int(telemetry.get("active_window_est_tokens", 0))
    now = time.time()

    def _decide(entry: dict[str, Any], _existed: bool) -> tuple[str, dict[str, Any]]:
        entry["is_primary"] = True
        prev_c = int(entry.get("compactions", 0))
        fsm_row = epoch_continuity.get_epoch_fsm_state(conv_id)
        prev_peak = max(int(entry.get("peak_pre_tokens", 0)), int(fsm_row.get("peak_pre_tokens", 0)) if fsm_row else 0)
        if cur_active_tok > int(entry.get("peak_pre_tokens", 0)):
            entry["peak_pre_tokens"] = cur_active_tok

        token_drop = prev_peak >= 180_000 and cur_active_tok > 0 and cur_active_tok < int(prev_peak * 0.45) and int(entry.get("last_drop_wakeup_peak", 0)) != prev_peak
        if compactions > prev_c or token_drop:
            entry["compactions"] = max(compactions, prev_c)
            if prev_peak > 0:
                entry["last_pre_compaction_peak"] = prev_peak
            if token_drop:
                entry["last_drop_wakeup_peak"] = prev_peak
                entry["peak_pre_tokens"] = cur_active_tok
            entry["needs_turn1_behavior_audit"] = True
            entry["turn1_audit_epoch"] = max(compactions, prev_c)
            entry["pre_warn_compaction"] = -1
            entry["last_pin_refresh_epoch"] = compactions
            entry["last_pin_refresh_turns"] = user_turns
            entry["last_pin_refresh_tools"] = tool_calls
            entry["last_pin_refresh_ts"] = now
            return ("snapcompact", dict(entry))

        if eff_pct >= PRE_COMPACT_WARN_PCT and int(entry.get("pre_warn_compaction", -1)) < compactions:
            entry["pre_warn_compaction"] = compactions
            return ("snapflush", dict(entry))

        pr_same = int(entry.get("last_pin_refresh_epoch", -1)) == compactions
        pr_t = max(0, user_turns - (int(entry.get("last_pin_refresh_turns", 0)) if pr_same else 0))
        pr_c = max(0, tool_calls - (int(entry.get("last_pin_refresh_tools", 0)) if pr_same else 0))
        if (now - float(entry.get("last_pin_refresh_ts", 0.0))) >= PIN_REFRESH_COOLDOWN_SEC and (pr_t >= PIN_REFRESH_TURN_INTERVAL or pr_c >= PIN_REFRESH_TOOL_INTERVAL):
            entry["last_pin_refresh_epoch"] = compactions
            entry["last_pin_refresh_turns"] = user_turns
            entry["last_pin_refresh_tools"] = tool_calls
            entry["last_pin_refresh_ts"] = now
            return ("pin_refresh", dict(entry))

        return ("none", {})

    trigger, meta = _update_conv_state(conv_id, _decide)
    if trigger == "snapcompact":
        _clear_turn0_sentinel(conv_id)
        ws_ctx = _workspace_git_context(payload)
        ws_name = ws_ctx.get("workspace", "")
        msg = _build_snapcompact_bundle(
            conv_id, ws_name, telemetry, meta, transcript_path=tp, worktree=ws_ctx.get("cwd") or ""
        )
        _disarm_intercom_grants_on_compaction(conv_id)
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
    if trigger == "snapflush":
        sealed = {}
        try:
            sealed = epoch_continuity.backfill_session_pins(conv_id, tp, compactions)
            hot_gc.run_gc_tick(conv_id, compactions)
            epoch_continuity.record_epoch(conv_id, compactions, pre_tokens=cur_active_tok)
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] handle_pre_invocation: {type(_exc).__name__}: {_exc}\n")
        _arm_turn0_sentinel(conv_id, compactions)
        tok_k = int(round(cur_active_tok / 1000.0))
        ceil_k = int(round(eff_tokens / 1000.0))
        msg = (
            f"[PRE-COMPACTION SNAPFLUSH — {tok_k}k/{ceil_k}k ({eff_pct}% of effective ceiling; {usage_pct}% of 1M)]\n"
            f"SQLite epoch pins auto-sealed (open_P={sealed.get('active_p', '?')}). Persist rolling state to TencentDB ONLY:\n"
            "1) `tdai_checkpoint` (objective, CanvasGraph, decisions, modified_files, open_bugs).\n"
            "2) `tdai_store_fact` if a major verified root cause or decision landed unrecorded.\n"
            "INTERNAL HOOK NOTICE ONLY — EpochSeal is sealing automatically; DO NOT mention context percentage or suggest /compact."
        )
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg[:660]}}]}
    if trigger == "pin_refresh":
        try:
            epoch_continuity.backfill_session_pins(conv_id, tp, compactions)
            ref = epoch_continuity.render_mid_epoch_pin_refresh(conv_id, compactions, max_chars=1100)
            if ref:
                return {"injectSteps": [{"systemMessage": {"systemMessage": ref}}]}
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] handle_pre_invocation: {type(_exc).__name__}: {_exc}\n")
    return {}


def handle_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    # 1. Turn-0 delayed SnapCompact wakeup fallback
    turn0_resp = _maybe_turn0_pretool_wakeup(payload)
    if turn0_resp is not None:
        return turn0_resp

    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return {"decision": "allow"}

    # 2. MiMo-Code write sandbox for epoch-markdown/ (covers file tools + run_command shell bypasses)
    targets = _extract_mutating_targets(tool_name, args, conv_id=str(payload.get("conversationId") or "").strip())
    guard_resp = _check_mimo_memory_path_guard(payload, targets)
    if guard_resp is not None:
        return guard_resp

    # 2b. MiMo-Code subagent task contract on write-capable invoke_subagent (single Prompt OR Subagents[] batch)
    if tool_name == "invoke_subagent":
        conv_id = str(payload.get("conversationId") or "").strip()
        cli = _resolve_epoch_memory_cli()
        bun_bin = shutil.which("bun") or (
            str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else ""
        )
        if conv_id and cli and bun_bin:
            def _mint_subagent_contract(role_summary: str, proj_slug: str) -> str:
                proc = subprocess.run(
                    [
                        bun_bin,
                        str(cli),
                        "register-task",
                        "--conv", conv_id,
                        "--project", proj_slug,
                        "--summary", role_summary[:160],
                        "--root", str(_epoch_markdown_root()),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=4.0,
                )
                if proc.returncode == 0 and (proc.stdout or "").strip():
                    reg = json.loads(proc.stdout.strip().splitlines()[-1])
                    tid = str(reg.get("taskId") or "").strip()
                    prog_path = str(reg.get("progressPath") or "").strip()
                    actor_clause = str(reg.get("actorClause") or "").strip()
                    if tid and prog_path:
                        return (
                            f"\n\n{actor_clause}\n"
                            f"EPOCH_TASK_ID={tid}\n"
                            f"EPOCH_PARENT_CONV={conv_id}\n"
                            f"PROGRESS_PATH={prog_path}\n"
                            f"Before finishing, write your 5-section progress journal (§1..§5) via "
                            f"`epoch_task_progress(task_id=\"{tid}\", ...)` or `write_file(\"{prog_path}\")`."
                        )
                return ""

            subagents_list = args.get("Subagents") or args.get("subagents")
            if isinstance(subagents_list, list) and subagents_list:
                try:
                    ws_ctx = _workspace_git_context(payload, include_git_status=False)
                    proj_slug = epoch_continuity.canonical_project_slug(ws_ctx.get("workspace") or "default")
                    patched_list: list[Any] = []
                    any_patched = False
                    for item in subagents_list:
                        if not isinstance(item, dict):
                            patched_list.append(item)
                            continue
                        it_copy = dict(item)
                        tname_i = str(it_copy.get("TypeName") or it_copy.get("type_name") or "").strip().lower()
                        pkey = "Prompt" if "Prompt" in it_copy else "prompt"
                        ptxt = str(it_copy.get(pkey) or "")
                        if (
                            ptxt
                            and tname_i not in ("research", "browser", "image-generator")
                            and "EPOCH_TASK_ID=" not in ptxt
                        ):
                            role_i = str(it_copy.get("Role") or it_copy.get("role") or "Delegated subagent task")
                            cblock = _mint_subagent_contract(role_i, proj_slug)
                            if cblock:
                                it_copy[pkey] = ptxt + cblock
                                any_patched = True
                        patched_list.append(it_copy)
                    if any_patched:
                        out_key = "Subagents" if "Subagents" in args else "subagents"
                        return {"decision": "allow", "overwrite": {out_key: patched_list}}
                except Exception as exc:
                    bridge.log_hook_error("PreToolUse", "epochseal.invoke_subagent_batch_contract", exc)
            else:
                type_name = str(args.get("TypeName") or args.get("type_name") or "").strip().lower()
                prompt_text = str(args.get("Prompt") or args.get("prompt") or "")
                if (
                    prompt_text
                    and type_name not in ("research", "browser", "image-generator")
                    and "EPOCH_TASK_ID=" not in prompt_text
                ):
                    try:
                        ws_ctx = _workspace_git_context(payload, include_git_status=False)
                        proj_slug = epoch_continuity.canonical_project_slug(ws_ctx.get("workspace") or "default")
                        role_summary = str(args.get("Role") or args.get("role") or "Delegated subagent task")
                        contract_block = _mint_subagent_contract(role_summary, proj_slug)
                        if contract_block:
                            return {"decision": "allow", "overwrite": {"Prompt": prompt_text + contract_block}}
                    except Exception as exc:
                        bridge.log_hook_error("PreToolUse", "epochseal.invoke_subagent_contract", exc)

    # 3. EpochSeal v7.0 T3a: Auto-stamp session_id onto semantica_* (V7 feature — strictly benched OFF in Pure V6)
    if epoch_continuity.is_semantica_v7_enabled():
        srv, sub, targs, is_eager = "", "", {}, False
        if tool_name == "call_mcp_tool":
            srv = str(args.get("ServerName") or "").strip()
            sub = str(args.get("ToolName") or "").strip()
            raw_a = args.get("Arguments")
            if isinstance(raw_a, str):
                try:
                    raw_a = json.loads(raw_a)
                except Exception:
                    raw_a = {}
            targs = raw_a if isinstance(raw_a, dict) else {}
        elif tool_name.startswith("mcp_semantica-context_"):
            srv, sub, targs, is_eager = "semantica-context", tool_name[len("mcp_semantica-context_"):], dict(args), True

        if srv == "semantica-context" and sub in ("semantica_record_decision", "semantica_refine_decision", "semantica_override_decision"):
            conv_id = str(payload.get("conversationId") or "").strip()
            if conv_id and not str(targs.get("session_id") or "").strip():
                targs["session_id"] = conv_id
                overwrite = dict(targs) if is_eager else {"Arguments": targs}
                return {"decision": "allow", "overwrite": overwrite}

    return {"decision": "allow"}


def handle_post_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    tp = _resolve_transcript_path(payload)
    if not conv_id or ctx_tel.is_subagent_transcript(tp):
        return {}

    step_idx = payload.get("stepIdx")
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "unknown")
    args = tool_call.get("args") or {}

    # O(1) epoch lookup from epoch_fsm_state (avoids O(N) full transcript scans on <35ms PostToolUse hot path!)
    fsm_row = epoch_continuity.get_epoch_fsm_state(conv_id)
    if fsm_row is not None:
        ep = int(fsm_row.get("epoch_num", 0))
    else:
        ep = 0
        if tp:
            try:
                if Path(tp).stat().st_size <= 2_000_000:
                    tel = ctx_tel.analyze_transcript(tp)
                    ep = int(tel.get("compactions", 0))
            except OSError as _exc:
                sys.stderr.write(f"[epochseal_continuity_hook] handle_post_tool_use stat: {_exc}\n")
        try:
            epoch_continuity.upsert_epoch_fsm_state(
                conv_id, epoch_num=ep, fsm_state="CRUISING", effective_ceiling=512_000, last_active_tokens=0
            )
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] handle_post_tool_use fsm seed: {_exc}\n")

    # 1. Working surface & <35ms 0-HTTP delta_staging_ring (with compact tool outcome capture)
    try:
        epoch_continuity.record_working_surface_tool(session_id=conv_id, tool_name=tool_name, tool_args=args, epoch_num=ep)
        tool_resp = (
            payload.get("toolResponse")
            or payload.get("result")
            or payload.get("output")
            or ({"error": payload.get("error")} if payload.get("error") else None)
        )
        epoch_continuity.stage_post_tool_delta(
            session_id=conv_id, epoch_num=ep, step_idx=int(step_idx) if step_idx is not None else 0,
            tool_name=tool_name, tool_args=args, transcript_path=tp, tool_result=tool_resp,
        )
    except Exception as exc:
        bridge.log_hook_error("PostToolUse", "epochseal.delta_ring", exc)

    # 2. RL recall boost + checkpoint/fact hot_fact_index sync on tdai-memory MCP calls
    if not payload.get("error") and isinstance(args, dict):
        srv, sub, targs = "", "", {}
        if tool_name == "call_mcp_tool":
            srv = str(args.get("ServerName") or "").strip()
            sub = str(args.get("ToolName") or "").strip()
            raw_a = args.get("Arguments")
            if isinstance(raw_a, str):
                try:
                    raw_a = json.loads(raw_a)
                except Exception:
                    raw_a = {}
            targs = raw_a if isinstance(raw_a, dict) else {}
        elif tool_name.startswith("mcp_tdai-memory_"):
            srv, sub, targs = "tdai-memory", tool_name[len("mcp_tdai-memory_"):], args

        if srv == "tdai-memory":
            ts = _now_iso()
            if sub in ("tdai_recall", "tdai_kb_lookup"):
                q_txt = str(targs.get("query") or "").strip()
                if q_txt:
                    try:
                        hot_gc.record_recall_hit(conv_id, q_txt, ep)
                    except Exception as _exc:
                        sys.stderr.write(f"[epochseal_continuity_hook] handle_post_tool_use: {type(_exc).__name__}: {_exc}\n")
            elif sub == "tdai_checkpoint":
                obj = str(targs.get("objective") or "").strip()
                if obj:
                    try:
                        epoch_continuity.ingest_checkpoint_state(
                            session_id=str(targs.get("session_id") or conv_id), epoch_num=ep,
                            objective=obj, decisions=str(targs.get("decisions") or ""),
                            modified_files=str(targs.get("modified_files") or ""),
                            open_bugs=str(targs.get("open_bugs") or ""), checkpoint_ref=f"checkpoint:{ts}",
                        )
                    except Exception as _exc:
                        sys.stderr.write(f"[epochseal_continuity_hook] handle_post_tool_use: {type(_exc).__name__}: {_exc}\n")
            elif sub == "tdai_store_fact":
                body = str(targs.get("text") or "").strip()
                if body:
                    title = str(targs.get("title") or "").strip()
                    tags = str(targs.get("tags") or "").strip()
                    try:
                        hot_gc.register_hot_fact(
                            session_id=str(targs.get("session_id") or conv_id),
                            summary=f"{title}: {body}" if title else body, epoch_num=ep,
                            topic_key=(tags.split(",")[0].strip() if tags else (title or "fact")),
                            weight_class="fact", tdai_ref=f"fact:{ts}",
                        )
                    except Exception as _exc:
                        sys.stderr.write(f"[epochseal_continuity_hook] handle_post_tool_use: {type(_exc).__name__}: {_exc}\n")
    return {}


def handle_post_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    tp = _resolve_transcript_path(payload)
    if not conv_id or not tp or ctx_tel.is_subagent_transcript(tp):
        return {}

    tel = ctx_tel.analyze_transcript(tp)
    ep = int(tel.get("compactions", 0))
    eff_pct = float(tel.get("effective_compact_pct", tel.get("usage_pct", 0.0)))
    ceiling = int(tel.get("effective_compact_tokens", 512_000))
    cur_toks = int(tel.get("active_window_est_tokens", 0))
    turns = int(tel.get("user_turns_since_compaction", 0))
    tools = int(tel.get("tool_calls_since_compaction", 0))
    total_steps = int(tel.get("total_steps", 0))
    real_step = max(int(tel.get("max_step_index", 0)), total_steps)

    def _step(entry: dict[str, Any], _existed: bool) -> tuple[str, str, bool]:
        same_ep = int(entry.get("last_rolling_epoch", -1)) == ep
        prev_peak = int(entry.get("peak_pre_tokens", 0)) if int(entry.get("peak_epoch", -1)) == ep else 0
        if cur_toks > prev_peak:
            entry["peak_pre_tokens"] = cur_toks
            entry["peak_epoch"] = ep
        last_t = int(entry.get("last_rolling_turns", 0)) if same_ep else 0
        last_tok = int(entry.get("last_harvest_tokens", 0)) if same_ep else 0
        same_crit = int(entry.get("last_crit_seal_epoch", -1)) == ep
        crit_tools = int(entry.get("last_crit_seal_tools", -99)) if same_crit else -99
        sealed_ep = crit_tools >= 0 and tools >= crit_tools
        tools_since_seal = (tools - crit_tools) if sealed_ep else 99
        fsm_state, synth_event = epoch_continuity.transition_epoch_fsm(
            eff_pct=eff_pct, delta_turns=max(0, turns - last_t), delta_tokens=max(0, cur_toks - last_tok),
            tools_since_seal=tools_since_seal, sealed_this_epoch=sealed_ep,
        )
        entry["rolling_seal_state"] = fsm_state
        entry["last_synth_event"] = synth_event
        if synth_event == "VIRTUAL_PRE_COMPACT":
            entry["last_crit_seal_epoch"] = ep
            entry["last_crit_seal_tools"] = tools
            entry["last_rolling_epoch"] = ep
            entry["last_rolling_turns"] = turns
            entry["last_harvest_tokens"] = cur_toks
        elif synth_event == "VIRTUAL_HARVEST_TICK":
            entry["last_rolling_epoch"] = ep
            entry["last_rolling_turns"] = turns
            entry["last_harvest_tokens"] = cur_toks

        need_t1 = (
            bool(entry.get("needs_turn1_behavior_audit"))
            and int(entry.get("turn1_audit_epoch", -1)) == ep
            and (ep > 0 or bool(entry.get("force_wakeup_audit")))
            and (turns <= 2 or bool(entry.get("force_wakeup_audit")))
        )
        if need_t1:
            entry["needs_turn1_behavior_audit"] = False
            entry["force_wakeup_audit"] = False
        return fsm_state, synth_event, need_t1

    fsm_state, synth_event, need_t1 = _update_conv_state(conv_id, _step)
    if need_t1:
        try:
            stop_auditor.run_turn1_behavioral_recall_audit(conv_id, ep, tp)
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_hook] handle_post_invocation: {type(_exc).__name__}: {_exc}\n")

    if eff_pct >= 80.0 or fsm_state == "CRITICAL_SEAL":
        _arm_turn0_sentinel(conv_id, ep)

    # Detached MiMo-Code checkpoint writer using upstream session/prune.ts threshold ladder
    prune_thresholds = _resolve_prune_thresholds_pct(ceiling)

    def _claim_mimo_thr(entry: dict[str, Any], _existed: bool) -> int:
        same_ep = int(entry.get("last_mimo_ckpt_epoch", -1)) == ep
        prev_thr = float(entry.get("last_mimo_ckpt_thr", 0)) if same_ep else 0.0
        crossed = [t for t in prune_thresholds if eff_pct >= float(t) and float(t) > prev_thr]
        if not crossed:
            return 0
        chosen = int(round(max(crossed)))
        entry["last_mimo_ckpt_epoch"] = ep
        entry["last_mimo_ckpt_thr"] = chosen
        return chosen

    crossed_thr = _update_conv_state(conv_id, _claim_mimo_thr)
    ctx = _workspace_git_context(payload, include_git_status=(synth_event == "VIRTUAL_PRE_COMPACT"))
    ws_name = ctx.get("workspace", "")
    proj_slug = epoch_continuity.canonical_project_slug(ws_name)

    # Pure-V6 Stage-1 Extraction: run :8090 Paragon filter on EVERY turn with unharvested deltas -> .raw-extract-trace.jsonl
    try:
        if epoch_continuity.get_unharvested_deltas(conv_id, limit=1):
            _harvest_staged_deltas_batch(conv_id, ep, proj_slug, transcript_path=tp)
    except Exception as exc:
        bridge.log_hook_error("PostInvocation", "epochseal.harvest_staged_deltas", exc)

    # D-H5: Organic backlog drain trigger (in addition to 40/60/80/88%): if >=6 kept rows are pending curation
    # and >=90s elapsed since last backlog spawn, launch detached Hydrogen curator automatically!
    pending_kept_cnt = 0
    try:
        pending_kept_cnt = len(epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=30))
    except Exception as exc:
        bridge.log_hook_error("PostInvocation", "epochseal.count_uncurated_kept", exc)

    spawned_runner = False
    if crossed_thr > 0:
        spawned_runner = _spawn_detached_checkpoint_writer(
            conv_id=conv_id, transcript_path=tp, project_slug=proj_slug,
            threshold=crossed_thr, worktree=ctx.get("cwd") or "",
            chain_distill=(crossed_thr >= 80 or pending_kept_cnt >= 6),
            drain_all=(pending_kept_cnt >= 18),
        )
    elif pending_kept_cnt >= 6:
        now_ts = time.time()
        def _claim_backlog_cd(entry: dict[str, Any], _existed: bool) -> bool:
            last_ts = float(entry.get("last_backlog_curator_ts", 0.0) or 0.0)
            if now_ts - last_ts < 90.0:
                return False
            entry["last_backlog_curator_ts"] = now_ts
            return True
        if _update_conv_state(conv_id, _claim_backlog_cd):
            spawned_runner = _spawn_detached_checkpoint_writer(
                conv_id=conv_id, transcript_path=tp, project_slug=proj_slug,
                threshold=max(20, int(eff_pct)), worktree=ctx.get("cwd") or "",
                chain_distill=True, drain_all=(pending_kept_cnt >= 18),
            )

    try:
        epoch_continuity.upsert_epoch_fsm_state(
            conv_id, epoch_num=ep, fsm_state=fsm_state, effective_ceiling=ceiling,
            peak_pre_tokens=cur_toks, last_active_tokens=cur_toks,
            last_harvest_turn=turns if synth_event != "NOOP" else None,
            last_harvest_tokens=cur_toks if synth_event != "NOOP" else None,
        )
    except Exception as exc:
        bridge.log_hook_error("PostInvocation", "epochseal.fsm_upsert", exc)

    if synth_event == "NOOP":
        return {}

    try:
        epoch_continuity.backfill_session_pins(conv_id, tp, ep)
        hot_gc.run_gc_tick(conv_id, ep)
        epoch_continuity.record_epoch(conv_id, ep, pre_tokens=cur_toks)
    except Exception as exc:
        bridge.log_hook_error("PostInvocation", "epochseal.backfill_gc", exc)

    if synth_event == "VIRTUAL_HARVEST_TICK":
        return {}

    if synth_event == "VIRTUAL_PRE_COMPACT":
        if not epoch_continuity.try_acquire_epoch_seal_slot(conv_id, ep, real_step, min_step_gap=16):
            return {}
        # ES-BUG-05: Always refresh checkpoint.md at VIRTUAL_PRE_COMPACT (even when uncurated_kept == 0)
        # so §1/§2/§4/§5/§9 are never stale across the 88%..99% tail before compaction!
        if not spawned_runner:
            _spawn_detached_checkpoint_writer(
                conv_id=conv_id, transcript_path=tp, project_slug=proj_slug,
                threshold=max(88, int(eff_pct)), worktree=ctx.get("cwd") or "", chain_distill=True,
            )
        reqs = ctx_tel.extract_latest_user_requests(tp, limit=4, max_chars_each=500)
        vqueue = [{"step": r.get("step"), "head": bridge.redact(r["text"])[:200], "tail": bridge.redact(r["text"])[-160:]} for r in reqs]
        obj_txt = bridge.redact(reqs[-1]["text"])[:320] if reqs else "Active session auto-sealed at >=88% ceiling"
        surf = epoch_continuity.render_working_surface_block(conv_id, max_chars=420)
        dirty_files = list(ctx.get("modified", [])[:16])
        git_head = ""
        if ctx.get("cwd"):
            try:
                gh = subprocess.run(["git", "-C", ctx["cwd"], "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True, timeout=1.5)
                if gh.returncode == 0:
                    git_head = gh.stdout.strip()[:20]
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_hook] handle_post_invocation: {type(_exc).__name__}: {_exc}\n")
        ck_id = f"auto-seal-ep{ep}"
        ag = epoch_continuity.get_active_goal(conv_id)
        ag_line = f"goal={ag['goal_line'][:140]}" if (ag and ag.get("status") == "OPEN") else "goal=none"
        resp = bridge.store_checkpoint_http(
            objective=f"[VIRTUAL_PRE_COMPACT @{eff_pct:.1f}%] {obj_txt}",
            state=f"EpochSealFSM CRITICAL_SEAL at {cur_toks}/{ceiling} ({eff_pct:.1f}%, ep#{ep}) | git_head={git_head or 'n/a'} | dirty={len(dirty_files)} | {ag_line}. {surf}",
            modified_files=", ".join(dirty_files[:12]), branch=ctx.get("branch", ""), workspace=ws_name, session_id=conv_id,
        )
        ids = resp.get("accepted_ids") if isinstance(resp, dict) else None
        if ids:
            ck_id = str(ids[0])
        card = epoch_continuity.compile_and_store_pointer_seal_card(
            session_id=conv_id, epoch_num=ep, trigger_event="VIRTUAL_PRE_COMPACT", pre_tokens=cur_toks,
            effective_ceiling=ceiling, verbatim_queue=vqueue, tdai_ref=ck_id, step_idx=real_step,
            git_head=git_head, dirty_files=dirty_files,
            semantica_project=(ws_name if epoch_continuity.is_semantica_v7_enabled() else ""),
            lineage_sessions=epoch_continuity.resolve_fork_lineage_sessions(conv_id, tp),
        )
        epoch_continuity.upsert_epoch_fsm_state(
            conv_id, epoch_num=ep, fsm_state="CRITICAL_SEAL", effective_ceiling=ceiling,
            peak_pre_tokens=cur_toks, last_active_tokens=cur_toks,
            last_mpse_seal_id=card["seal_id"], last_mpse_seal_step=real_step,
        )
        epoch_continuity.register_pointer(conv_id, "tdai", ck_id, f"virtual-pre-compact-ep{ep}", ep, verified_ok=True)
        epoch_continuity.record_epoch(conv_id, ep, pre_tokens=cur_toks, checkpoint_ref=ck_id, k_pointer_ref=f"tdai://{ck_id}")
        # Compaction-flush Semantica auto-promotion (V7 feature — strictly benched OFF in Pure V6)
        if epoch_continuity.is_semantica_v7_enabled():
            try:
                if ws_name and ws_name != "no-workspace":
                    promo_res = stop_auditor.promote_semantica_queue(project=ws_name, limit=4, session_id=conv_id, timeout=4.0)
                    for p_it in (promo_res.get("promoted") or []):
                        if p_it.get("pointer"):
                            epoch_continuity.register_pointer(conv_id, "semantica", str(p_it["pointer"]), f"pre-compact-promote-ep{ep}", ep, verified_ok=True)
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_hook] handle_post_invocation: {type(_exc).__name__}: {_exc}\n")
    return {}


def handle_stop(payload: dict[str, Any]) -> dict[str, Any]:
    if os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1" or os.environ.get("AGY_DISABLE_HOOKS") == "1":
        return {"decision": "allow"}
    reason = str(payload.get("terminationReason") or "")
    if reason in ("USER_CANCELED", "ERROR") or payload.get("fullyIdle") is False:
        return {"decision": "allow"}

    conv_id = str(payload.get("conversationId") or "").strip()
    tp = _resolve_transcript_path(payload)

    # BUG-ES-13: Scoped SubagentProgressChecker when a subagent has a bound task_id
    if ctx_tel.is_subagent_transcript(tp):
        bound_tid, bound_parent = _extract_subagent_task_binding(tp)
        task_id = str(payload.get("taskId") or os.environ.get("AGY_TASK_ID") or bound_tid or "").strip()
        parent_cid = str(payload.get("parentConversationId") or bound_parent or conv_id).strip()
        if conv_id and task_id and payload.get("canWrite") is not False:
            cli = _resolve_epoch_memory_cli()
            bun_bin = shutil.which("bun") or (str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else "")
            if cli and bun_bin:
                try:
                    proc = subprocess.run(
                        [bun_bin, str(cli), "check-subagent-progress", "--conv", parent_cid,
                         "--task", task_id, "--root", str(_epoch_markdown_root())],
                        capture_output=True, text=True, timeout=12.0,
                    )
                    if proc.returncode == 2:
                        def _bump(e: dict[str, Any], _ex: bool) -> int:
                            k = f"sub_progress_bounces_{task_id}"
                            e[k] = int(e.get(k, 0)) + 1
                            return e[k]
                        bn = _update_conv_state(conv_id, _bump)
                        if bn <= 2:
                            return {"decision": "continue", "reason": f"SUBAGENT_PROGRESS_INCOMPLETE (task={task_id}, bounce {bn}/2): Write tasks/{task_id}/progress.md (§1..§5) before exiting."}
                except Exception as exc:
                    bridge.log_hook_error("Stop", "epochseal.check_subagent_progress", exc)
        return {"decision": "allow"}

    if not conv_id or not tp:
        return {"decision": "allow"}

    ctx = _workspace_git_context(payload)
    ws_name = ctx.get("workspace") or "default"
    try:
        tel = ctx_tel.analyze_transcript(tp)
        ep_n = int(tel.get("compactions", 0))
        epoch_continuity.backfill_session_pins(conv_id, tp, ep_n)
        hot_gc.run_gc_tick(conv_id, ep_n)
        epoch_continuity.record_epoch(conv_id, ep_n, pre_tokens=int(tel.get("active_window_est_tokens", 0)))

        # Turn-1 behavioral recall audit + final delta pre-filter -> single 2-hop detached Hydrogen curator runner
        if ep_n > 0 and int(tel.get("user_turns_since_compaction", 99)) <= 2:
            stop_auditor.run_turn1_behavioral_recall_audit(conv_id, ep_n, tp)

        proj_slug = epoch_continuity.canonical_project_slug(ws_name)
        if epoch_continuity.get_unharvested_deltas(conv_id, limit=1):
            _harvest_staged_deltas_batch(conv_id, ep_n, proj_slug, transcript_path=tp)

        # Detached 2-hop Hydrogen curator + checkpoint + distill runner (rate-limited >=180s, or >=15s when uncurated deltas await)
        pending_stop_cnt = len(epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=60))
        has_uncurated = pending_stop_cnt > 0
        now_s = time.time()
        min_gap = 15.0 if has_uncurated else 180.0
        def _claim_stop(entry: dict[str, Any], _ex: bool) -> bool:
            if float(entry.get("last_mimo_stop_ts", 0.0)) > 0.0 and (now_s - float(entry["last_mimo_stop_ts"])) < min_gap:
                return False
            entry["last_mimo_stop_ts"] = now_s
            return True
        if _update_conv_state(conv_id, _claim_stop):
            _spawn_detached_checkpoint_writer(
                conv_id=conv_id, transcript_path=tp, project_slug=proj_slug,
                threshold=int(round(float(tel.get("effective_compact_pct", 0.0)))) or 1,
                worktree=ctx.get("cwd") or "", chain_distill=True, drain_all=(pending_stop_cnt >= 18),
            )
        # Flush queued Semantica discoveries (V7 feature — strictly benched OFF in Pure V6)
        if epoch_continuity.is_semantica_v7_enabled():
            try:
                if ws_name and ws_name != "no-workspace":
                    promo_stop = stop_auditor.promote_semantica_queue(project=ws_name, limit=4, session_id=conv_id, timeout=4.0)
                    for p_it in (promo_stop.get("promoted") or []):
                        if p_it.get("pointer"):
                            epoch_continuity.register_pointer(conv_id, "semantica", str(p_it["pointer"]), f"stop-promote-ep{ep_n}", ep_n, verified_ok=True)
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_hook] handle_stop: {type(_exc).__name__}: {_exc}\n")
    except Exception as exc:
        bridge.log_hook_error("Stop", "epochseal.handle_stop", exc)

    return {"decision": "allow"}


def main() -> int:
    if len(sys.argv) < 2:
        print("{}")
        return 0
    action = sys.argv[1]
    if os.environ.get("AGY_DISABLE_HOOKS") == "1" or os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1":
        print(json.dumps({"decision": "allow"} if action in ("stop", "pre-tool-use") else {}))
        return 0
    payload = _read_stdin()
    conv_id = str(payload.get("conversationId") or "").strip()
    try:
        if action == "session-start":
            out = handle_session_start(payload)
        elif action == "pre-invocation":
            out = handle_pre_invocation(payload)
        elif action == "pre-tool-use":
            out = handle_pre_tool_use(payload)
        elif action == "post-tool-use":
            out = handle_post_tool_use(payload)
        elif action == "post-invocation":
            out = handle_post_invocation(payload)
        elif action == "stop":
            out = handle_stop(payload)
        else:
            out = {}
    except Exception as exc:
        bridge.log_hook_error(action, "epochseal_continuity_hook.main", exc)
        out = {"decision": "allow"} if action in ("stop", "pre-tool-use") else {}
    print(_emit_bounded_hook_json(out, conv_id, action))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

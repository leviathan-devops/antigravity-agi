#!/usr/bin/env python3
"""scs_capture_nudge.py — L1/L2 H5 Decision-Capture Nudge.

Fires ONLY when:
  - >= 3 distinct code files edited in session (`H5_MIN_EDITED_FILES = 3`)
  - >= 1 verified test/check run passed (`verified_runs >= 1`)
  - 0 Semantica decisions recorded yet (`decisions_recorded == 0`)
  - Cooldown respected (`tools_since_nudge >= 25` or first crossing `tools_since_nudge == 0` avoided -> `>= 3` on initial crossing, then every 25 tools)
Queries batched System One :8090 (`Q_WORTH_RECORDING`) on compact `git diff --stat`
so boilerplate/typo edits produce zero noise.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import scs_paragon_fsm
import scs_store
import scs_systemone_bridge

H5_MIN_EDITED_FILES = 3
H5_NUDGE_COOLDOWN_TOOLS = 25


def _candidate_git_repos(cwd: str, project: str = "") -> list[Path]:
    """Return candidate git repo roots in specificity order (nested project repos BEFORE parent cwd/.git)."""
    raw_cands: list[Path] = []
    # 1. Most-specific registered repo_paths for `project` (longest path first so /workspace/example-app beats /workspace)
    try:
        import scs_index
        projs = scs_index.list_registered_projects()
        meta = projs.get(project) if project else None
        if isinstance(meta, dict):
            rps = [Path(str(rp)) for rp in (meta.get("repo_paths") or []) if rp]
            rps.sort(key=lambda x: len(str(x)), reverse=True)
            raw_cands.extend(rps)
    except Exception as _exc:
        sys.stderr.write(f"[scs_capture_nudge] {type(_exc).__name__}: {_exc}\n")
    # 2. Nested project subdirs under cwd (e.g. /workspace/example-app or /workspace/repos/example-app)
    if cwd:
        p = Path(cwd)
        if project:
            raw_cands.extend([
                p / project,
                p / project.replace("-", "_"),
                p / "repos" / project,
            ])
        # 3. Direct cwd or enclosing git toplevel last so an empty parent .git never shadows a nested project repo
        if (p / ".git").exists():
            raw_cands.append(p)
        else:
            try:
                top = subprocess.run(
                    ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=1.0,
                )
                if top.returncode == 0 and top.stdout.strip():
                    raw_cands.append(Path(top.stdout.strip()))
            except Exception as _exc:
                sys.stderr.write(f"[scs_capture_nudge] {type(_exc).__name__}: {_exc}\n")

    out: list[Path] = []
    seen: set[str] = set()
    for c in raw_cands:
        try:
            key = str(c.resolve())
        except Exception:
            key = str(c)
        if key in seen:
            continue
        seen.add(key)
        if (c / ".git").exists():
            out.append(c)
    return out


def _git_diff_summary(cwd: str, project: str = "") -> str:
    repos = _candidate_git_repos(cwd, project=project)
    for repo in repos:
        repo_s = str(repo)
        parts: list[str] = []
        try:
            p1 = subprocess.run(
                ["git", "-C", repo_s, "diff", "--stat"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=1.0,
            )
            if p1.returncode == 0 and p1.stdout.strip():
                parts.append(p1.stdout.strip()[:1200])
            p2 = subprocess.run(
                ["git", "-C", repo_s, "diff", "-U0"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=1.0,
            )
            if p2.returncode == 0 and p2.stdout.strip():
                parts.append(p2.stdout.strip()[:1800])
        except Exception as _exc:
            sys.stderr.write(f"[scs_capture_nudge] {type(_exc).__name__}: {_exc}\n")
        if parts:
            return "\n".join(parts)
    return ""


def maybe_nudge(
    *,
    session_id: str,
    project: str,
    counters: dict[str, Any],
    cwd: str = "",
    bridge: Any = scs_systemone_bridge,
    db_path: Path | None = None,
    cal_path: Path | None = None,
) -> dict[str, Any]:
    edited_files = list(counters.get("edited_files") or [])
    verified_runs = int(counters.get("verified_runs") or 0)
    recorded = int(counters.get("decisions_recorded") or 0)
    tools_since = int(counters.get("tools_since_nudge") or 0)

    if len(edited_files) < H5_MIN_EDITED_FILES or verified_runs < 1 or recorded > 0:
        return {}
    # Fire on first crossing (verified_runs == 1 and tools_since >= H5_MIN_EDITED_FILES) or after 25-tool cooldown
    if verified_runs > 1 and tools_since < H5_NUDGE_COOLDOWN_TOOLS:
        return {}

    t0 = time.perf_counter()
    diff_summary = _git_diff_summary(cwd, project=project)
    state = (
        f"=== [VERIFIED_DIFF_SUMMARY] ===\n"
        f"project: {project}\n"
        f"edited_files ({len(edited_files)}): {', '.join(edited_files[:12])}\n"
        f"verified_test_runs: {verified_runs}\n"
        f"git_diff:\n{diff_summary or '(no git diff)'}\n"
    )
    answers, status = bridge.systemone_batch(
        state,
        {"Q_WORTH_RECORDING": bridge.build_h5_question()},
        gate_map={"Q_WORTH_RECORDING": "H5_DECISION_WORTH"},
        db_path=db_path,
        cal_path=cal_path,
    )
    ans = answers.get("Q_WORTH_RECORDING")
    cal = scs_store.load_calibration(cal_path)
    action, token = scs_paragon_fsm.fuse_decision(
        gate_id="H5_DECISION_WORTH", answer=ans, batch_status=status, cal=cal
    )
    lat_ms = (time.perf_counter() - t0) * 1000.0

    # Reset tool cooldown whenever threshold evaluated
    scs_store.update_session_counter(
        session_id, project, reset_tools_since_nudge=True, tools_delta=0, db_path=db_path
    )

    if action in ("deny", "warn") or (action == "unavailable" and len(edited_files) >= H5_MIN_EDITED_FILES):
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H5_CAPTURE_NUDGE",
            verdict="nudge",
            token=token,
            latency_ms=lat_ms,
            detail={"edited_count": len(edited_files), "prob": ans.prob if ans else -1.0},
            db_path=db_path,
        )
        prob_str = f"p={ans.prob:.2f}" if (ans and ans.prob >= 0) else "judge=offline"
        return {
            "systemMessage": (
                f"[SEMANTICA H5 CAPTURE CUE | {project} | {prob_str}] "
                f"{len(edited_files)} files edited + verified tests green with 0 Brain-4 decisions recorded. "
                f"If a root cause or threshold choice changed, call `semantica_record_decision(project='{project}', ...)`."
            )
        }

    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H5_CAPTURE_NUDGE",
        verdict="noop",
        token=token,
        latency_ms=lat_ms,
        detail={"edited_count": len(edited_files), "prob": ans.prob if ans else -1.0},
        db_path=db_path,
    )
    return {}

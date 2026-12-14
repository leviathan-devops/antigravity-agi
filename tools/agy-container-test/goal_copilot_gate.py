#!/usr/bin/env python3
"""goal_copilot_gate.py — Mechanical Co-Pilot Engine for Antigravity /goal Runs (v3.0).

Turns /goal into a real mechanical co-pilot (zero prose theater, zero self-typed floats):
  1. `init_goal_contract`: Validates the goal pin (validate-goal-prompt v3.0 G0..G9),
     verifies `git config core.hooksPath == .githooks` when `.githooks/` exists, runs every
     non-agent `SCORE_PRODUCER` and `ABLATION_PROBE` live on starting HEAD to capture real
     baselines + protected organ line counts, seals `goal_contract.json` with `cf2:` HMAC,
     and mirrors `status='OPEN'` into `goal_closure.sqlite` (activating live Stop locks).
  2. `check_commit`: Per-commit mechanical co-pilot gate run BEFORE every commit:
     - Verifies `cf2:` HMAC + monotonic hash chain (refuses contract tampering).
     - Enforces `core.hooksPath == .githooks` anti-silent-unplug guard.
     - Enforces `CALIBRATION_SPRINT` commit budget & consecutive zero-gain streak cap.
     - Enforces Anti-Lobotomy `PROTECTED_ORGANS` diff wall (blocks >35% organ deletion).
     - Enforces Anti-Self-Typed-Float AST lint (blocks `*_eye_pct` / `self_grade_*` args).
     - Runs every frozen `SCORE_PRODUCER` live (ZERO agent-supplied floats) + paired
       non-regression check against best/baseline.
     - Runs every frozen `ABLATION_PROBE` live (blocks 0-sensitivity organ lobotomy).
  3. `stamp_plateau_handoff`: First-class legal exit for `CALIBRATION_SPRINT` when budget
     or zero-gain streak hits cap — re-runs all `SCORE_PRODUCER` commands live, verifies
     failure exhibits on disk, flips SQLite `status='PLATEAU_HANDOFF'`, and prevents
     Goodhart reward-hacking.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import math
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goal_closure_ledger as gcl  # noqa: E402

COPILOT_SCHEMA = "agy.goal-copilot-contract.v1"
DEFAULT_MAX_DELETE_PCT = 0.35
DEFAULT_MAX_ZERO_GAIN_STREAK = 2

_SCORE_PRODUCER_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?SCORE_PRODUCER\s*:\s*(?P<cmd>.+?)\s*->\s*"
    r"(?P<json_path>[A-Za-z0-9_.\[\]]+)\s*(?P<op>>=|<=|==|>|<)\s*"
    r"(?P<threshold>-?\d+(?:\.\d+)?)(?P<opts>[^\n]*)$",
    re.M,
)
_ABLATION_PROBE_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?ABLATION_PROBE\s*:\s*(?P<cmd>.+?)\s*->\s*"
    r"(?P<json_path>[A-Za-z0-9_.\[\]]+)\s*(?:>=|>)\s*"
    r"(?P<min_delta>\d+(?:\.\d+)?)\s*$",
    re.M,
)
_GOAL_MODE_RE = re.compile(r"^\s*GOAL_MODE\s*:\s*(BUILD_WAVE|CALIBRATION_SPRINT)\b", re.M)
_HONEST_CLASS_RE = re.compile(
    r"^\s*HONEST_CLASS\s*:\s*(product_tui|product_browser|artifact_skill|wiring_only|algorithm_engine)\b",
    re.M,
)
_BLUEPRINT_RE = re.compile(r"^\s*BLUEPRINT_PATH\s*:\s*(\S+)", re.M)
_MAX_COMMITS_RE = re.compile(r"^\s*MAX_COMMITS\s*:\s*(\d+)\b", re.M)
_MAX_STREAK_RE = re.compile(r"^\s*MAX_ZERO_GAIN_STREAK\s*:\s*(\d+)\b", re.M)
_MAX_DEL_PCT_RE = re.compile(r"^\s*MAX_ORGAN_DELETE_PCT\s*:\s*(\d+(?:\.\d+)?)\b", re.M)
_PROTECTED_ORGANS_RE = re.compile(r"^\s*PROTECTED_ORGANS\s*:\s*(.+)$", re.M)

_SELF_TYPED_PARAM_RE = re.compile(
    r"^(?:(?:e[1-4]|pred|model)_)?(?:eye|visual|subjective|self_?grade|manual_?grade|human_?guess)_(?:pct|score|grade|rating)$"
    r"|^eye_test_score$|^self_typed_score$",
    re.I,
)
_TS_PARAM_RE = re.compile(
    r"\b(?:e[1-4]_)?(?:eye_pct|eye_score|eye_test_score|self_grade_pct|self_typed_score)\s*(?:\??\s*:\s*number|\s*=)",
    re.I,
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_goal_validator():
    """Load validate-goal-prompt.py v3.0 from live skills dir or repo mirror."""
    candidates = [
        Path.home() / ".gemini/config/skills/goal-prompt/scripts/validate-goal-prompt.py",
        Path(__file__).resolve().parents[2] / "skills/goal-prompt/scripts/validate-goal-prompt.py",
    ]
    for p in candidates:
        if p.is_file():
            spec = importlib.util.spec_from_file_location("validate_goal_prompt_v3", str(p))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    return None


def check_git_hooks_wired(repo_root: str | Path) -> dict[str, Any]:
    """Fail-closed check: if `.githooks/pre-commit` or `review_commit_hydrogen_high.py` exists,
    verify `git config --get core.hooksPath` actually points to `.githooks` (catches git-clone unplug!)."""
    root = Path(repo_root).expanduser().resolve()
    if not (root / ".git").exists():
        return {"ok": True, "code": "NOT_A_GIT_REPO", "repo": str(root)}
    gh_dir = root / ".githooks"
    has_hooks = (gh_dir / "pre-commit").is_file() or (gh_dir / "review_commit_hydrogen_high.py").is_file()
    if not has_hooks:
        return {"ok": True, "code": "NO_REPO_GITHOOKS", "repo": str(root)}

    pr = subprocess.run(
        ["git", "-C", str(root), "config", "--get", "core.hooksPath"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    raw_val = (pr.stdout or "").strip()
    if pr.returncode != 0 or not raw_val:
        return {
            "ok": False,
            "code": "GIT_HOOKS_PATH_UNCONFIGURED",
            "repo": str(root),
            "configured": "",
            "expected": str(gh_dir),
            "fix": f"git -C {root} config core.hooksPath .githooks",
        }
    cfg_path = Path(raw_val).expanduser()
    resolved_cfg = (root / cfg_path).resolve() if not cfg_path.is_absolute() else cfg_path.resolve()
    if resolved_cfg != gh_dir.resolve():
        return {
            "ok": False,
            "code": "GIT_HOOKS_PATH_MISMATCH",
            "repo": str(root),
            "configured": str(resolved_cfg),
            "expected": str(gh_dir.resolve()),
            "fix": f"git -C {root} config core.hooksPath .githooks",
        }
    return {
        "ok": True,
        "code": "GIT_HOOKS_WIRED",
        "repo": str(root),
        "configured": str(resolved_cfg),
    }


def parse_goal_directives(goal_text: str) -> dict[str, Any]:
    """Deterministically parse GOAL_MODE, SCORE_PRODUCER, ABLATION_PROBE, PROTECTED_ORGANS from goal pin."""
    m_mode = _GOAL_MODE_RE.search(goal_text)
    mode = m_mode.group(1) if m_mode else "BUILD_WAVE"
    m_hc = _HONEST_CLASS_RE.search(goal_text)
    honest_class = m_hc.group(1) if m_hc else "product_tui"
    m_bp = _BLUEPRINT_RE.search(goal_text)
    blueprint_path = str(Path(m_bp.group(1)).expanduser()) if m_bp else ""

    m_mc = _MAX_COMMITS_RE.search(goal_text)
    max_commits = int(m_mc.group(1)) if m_mc else (5 if mode == "CALIBRATION_SPRINT" else 0)
    m_ms = _MAX_STREAK_RE.search(goal_text)
    max_streak = int(m_ms.group(1)) if m_ms else DEFAULT_MAX_ZERO_GAIN_STREAK
    m_md = _MAX_DEL_PCT_RE.search(goal_text)
    max_del_pct = float(m_md.group(1)) / 100.0 if m_md and float(m_md.group(1)) > 1.0 else (
        float(m_md.group(1)) if m_md else DEFAULT_MAX_DELETE_PCT
    )

    protected_organs: list[str] = []
    for m_po in _PROTECTED_ORGANS_RE.finditer(goal_text):
        for item in re.split(r"[,\s]+", m_po.group(1).strip()):
            tok = item.strip("`'\",;")
            if tok and tok not in protected_organs:
                protected_organs.append(tok)

    score_producers: list[dict[str, Any]] = []
    for idx, m in enumerate(_SCORE_PRODUCER_LINE_RE.finditer(goal_text), 1):
        op = m.group("op")
        opts = m.group("opts") or ""
        lower_better = bool(re.search(r"lower_is_better", opts, re.I)) or op in ("<=", "<")
        m_reg = re.search(r"max_regression\s*=\s*(\d+(?:\.\d+)?)", opts, re.I)
        max_reg = float(m_reg.group(1)) if m_reg else 0.0
        score_producers.append(
            {
                "id": f"sp_{idx}",
                "cmd": m.group("cmd").strip(),
                "json_path": m.group("json_path").strip(),
                "op": op,
                "threshold": float(m.group("threshold")),
                "higher_is_better": not lower_better,
                "max_regression": max_reg,
            }
        )

    ablation_probes: list[dict[str, Any]] = []
    for idx, m in enumerate(_ABLATION_PROBE_LINE_RE.finditer(goal_text), 1):
        ablation_probes.append(
            {
                "id": f"ab_{idx}",
                "cmd": m.group("cmd").strip(),
                "json_path": m.group("json_path").strip(),
                "min_delta": float(m.group("min_delta")),
            }
        )

    return {
        "goal_mode": mode,
        "honest_class": honest_class,
        "blueprint_path": blueprint_path,
        "max_commits": max_commits,
        "max_zero_gain_streak": max_streak,
        "max_organ_delete_pct": max_del_pct,
        "protected_organs": protected_organs,
        "score_producers": score_producers,
        "ablation_probes": ablation_probes,
    }


_INLINE_FAKE_VERIFIER_RE = re.compile(
    r"(?:^\s*(?:echo|printf|cat|jq|true|false)\b|"
    r"\b(?:python(?:\d+(?:\.\d+)?)?|bash|sh|zsh)\s+[^\n]*\s-c\b|"
    r"\b(?:node|bun|perl|ruby)\s+[^\n]*\s-e\b|"
    r"[;&|`<>]|\$\()",
    re.I,
)
_HASHABLE_EXTS = {".py", ".mjs", ".js", ".ts", ".sh", ".json", ".yaml", ".yml", ".toml"}
_PRECOMMIT_BEGIN = "# >>> AGY-GOAL-COPILOT-GATE BEGIN >>>"
_PRECOMMIT_END = "# <<< AGY-GOAL-COPILOT-GATE END <<<"


def _sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _expand_verifier_py_helpers(entry_files: list[Path], repo_root: Path) -> list[Path]:
    """Transitively hash local non-src helper `.py` modules imported by a verifier script (closes helper-tamper bypass)."""
    root_res = repo_root.resolve()
    out: list[Path] = list(entry_files)
    seen: set[str] = {str(p.resolve()) for p in entry_files}
    queue: list[Path] = [p for p in entry_files if p.suffix.lower() == ".py"]

    def _is_non_src_repo_file(cand: Path) -> bool:
        if not cand.is_file():
            return False
        res = cand.resolve()
        try:
            rel_parts = res.relative_to(root_res).parts
        except ValueError:
            return False
        return "src" not in rel_parts and not any(part in gcl.IGNORE_DIRS for part in rel_parts)

    while queue and len(out) < 40:
        cur = queue.pop(0)
        try:
            tree = ast.parse(cur.read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError):
            continue
        mod_names: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name:
                        mod_names.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    mod_names.append(node.module)
                elif node.level and node.level > 0:
                    for alias in node.names:
                        if alias.name and alias.name != "*":
                            mod_names.append(alias.name)
        for mname in mod_names:
            rel_mod = mname.replace(".", "/")
            for base in (cur.parent, root_res):
                for cand in (base / f"{rel_mod}.py", base / rel_mod / "__init__.py"):
                    if _is_non_src_repo_file(cand):
                        r = cand.resolve()
                        if str(r) not in seen:
                            seen.add(str(r))
                            out.append(r)
                            queue.append(r)
    return out


def _count_git_commits_since(repo_root: Path, base_sha: str) -> int:
    """Count live git commits since baseline_head_sha (blocks `--no-verify` and `--dry-run` budget drift)."""
    if not base_sha or not (repo_root / ".git").exists():
        return 0
    pr = subprocess.run(
        ["git", "-C", str(repo_root), "rev-list", "--count", f"{base_sha}..HEAD"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    if pr.returncode != 0:
        return 0
    raw = (pr.stdout or "").strip()
    return int(raw) if raw.isdigit() else 0


def resolve_verifier_files(cmd: str, repo_root: Path) -> tuple[list[Path], str]:
    """Validate verifier command is non-inline/non-chained and resolve all hashable script/fixture/helper paths."""
    if not cmd.strip() or _INLINE_FAKE_VERIFIER_RE.search(cmd):
        return [], f"INLINE_OR_CHAINED_VERIFIER_FORBIDDEN: {cmd!r}"
    try:
        toks = shlex.split(cmd)
    except ValueError as exc:
        return [], f"VERIFIER_CMD_PARSE_ERROR: {exc}"
    files: list[Path] = []
    seen: set[str] = set()

    def _add_if_file(cand: Path) -> None:
        if cand.is_file():
            r = cand.resolve()
            if str(r) not in seen:
                seen.add(str(r))
                files.append(r)

    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok == "-m" and i + 1 < len(toks):
            mod_rel = toks[i + 1].replace(".", "/")
            for base in (repo_root, repo_root / "src"):
                _add_if_file(base / f"{mod_rel}.py")
                _add_if_file(base / mod_rel / "__init__.py")
                _add_if_file(base / mod_rel / "__main__.py")
            i += 2
            continue
        # Handle `--flag=path` or positional file tokens
        raw_val = tok.split("=", 1)[1] if (tok.startswith("--") and "=" in tok) else tok
        if not raw_val.startswith("-"):
            cand = Path(raw_val).expanduser()
            full = cand if cand.is_absolute() else (repo_root / cand)
            if full.suffix.lower() in _HASHABLE_EXTS:
                _add_if_file(full)
        i += 1
    if not files:
        return [], f"VERIFIER_SCRIPT_NOT_HASHABLE: command {cmd!r} resolved 0 existing script/module files under {repo_root}"
    return _expand_verifier_py_helpers(files, repo_root), ""


def collect_verifier_hashes(
    score_producers: list[dict[str, Any]],
    ablation_probes: list[dict[str, Any]],
    repo_root: Path,
) -> tuple[dict[str, str], list[str]]:
    """Freeze SHA-256 hashes of every SCORE_PRODUCER & ABLATION_PROBE script/fixture at init-goal."""
    hashes: dict[str, str] = {}
    errors: list[str] = []
    for kind, items in (("SCORE_PRODUCER", score_producers), ("ABLATION_PROBE", ablation_probes)):
        for it in items:
            files, err = resolve_verifier_files(str(it.get("cmd") or ""), repo_root)
            if err:
                errors.append(f"{kind}({it.get('id')}): {err}")
                continue
            for fp in files:
                hashes[str(fp)] = _sha256_file(fp)
    return hashes, errors


def verify_frozen_verifier_hashes(expected: dict[str, str]) -> list[str]:
    """Fail-closed tamper check: refuses commit/handoff if any byte of a scorer or ablation script changed!"""
    failures: list[str] = []
    for raw_p, want_sha in sorted((expected or {}).items()):
        p = Path(raw_p)
        if not p.is_file():
            failures.append(f"VERIFIER_SCRIPT_TAMPERED: frozen verifier file deleted/missing: {p.name}")
            continue
        live_sha = _sha256_file(p)
        if live_sha != want_sha:
            failures.append(
                f"VERIFIER_SCRIPT_TAMPERED({p.name}): sha256 changed mid-sprint "
                f"({want_sha[:12]} -> {live_sha[:12]}). Modifying SCORE_PRODUCER/ABLATION_PROBE scripts is forbidden!"
            )
    return failures


def install_copilot_precommit_hook(repo_root: Path, contract_path: Path) -> dict[str, Any]:
    """Configure core.hooksPath=.githooks and install an idempotent pre-commit block running check-commit at commit time."""
    root = Path(repo_root).expanduser().resolve()
    cpath = Path(contract_path).expanduser().resolve()
    if not (root / ".git").exists():
        return {"ok": False, "code": "NOT_A_GIT_REPO", "repo": str(root)}
    subprocess.run(["git", "-C", str(root), "config", "core.hooksPath", ".githooks"], check=True)
    gh_dir = root / ".githooks"
    gh_dir.mkdir(parents=True, exist_ok=True)
    hook_file = gh_dir / "pre-commit"
    gcl_bin = Path(__file__).resolve().parent / "goal_closure_ledger.py"
    block = (
        f"{_PRECOMMIT_BEGIN}\n"
        f'if [ -f "{cpath}" ]; then\n'
        f'  python3 "{gcl_bin}" check-commit --contract "{cpath}" --dry-run || exit 1\n'
        f"fi\n"
        f"{_PRECOMMIT_END}\n"
    )
    if hook_file.is_file():
        existing = hook_file.read_text(encoding="utf-8", errors="replace")
        if _PRECOMMIT_BEGIN in existing and _PRECOMMIT_END in existing:
            pre = existing.split(_PRECOMMIT_BEGIN, 1)[0]
            post = existing.split(_PRECOMMIT_END, 1)[1].lstrip("\n")
            updated = pre + block + post
        else:
            # Insert immediately after shebang (+ optional set -e/u/o lines) so prior `exec` or `exit 0` never bypasses!
            ex_lines = existing.splitlines(keepends=True)
            ins_idx = 0
            if ex_lines and ex_lines[0].startswith("#!"):
                ins_idx = 1
                while ins_idx < len(ex_lines) and (
                    not ex_lines[ins_idx].strip()
                    or ex_lines[ins_idx].lstrip().startswith(("set -", "#"))
                ):
                    ins_idx += 1
            updated = "".join(ex_lines[:ins_idx]) + block + "\n" + "".join(ex_lines[ins_idx:])
    else:
        updated = "#!/bin/sh\nset -e\n\n" + block
    hook_file.write_text(updated, encoding="utf-8")
    os.chmod(hook_file, 0o755)
    gh_chk = check_git_hooks_wired(root)
    return {
        "ok": gh_chk["ok"],
        "code": "COPILOT_PRECOMMIT_INSTALLED" if gh_chk["ok"] else gh_chk["code"],
        "hook_file": str(hook_file),
        "contract_path": str(cpath),
        "git_hooks": gh_chk,
    }


def _extract_json_payload(stdout: str) -> dict[str, Any] | None:
    raw = (stdout or "").strip()
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        sys.stderr.write("[goal_copilot_gate] stdout not single JSON object; scanning trailing JSON lines\n")
    for line in reversed(raw.splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue
    return None


def extract_json_path(obj: Any, path: str) -> Any:
    cur = obj
    tokens = [t for t in re.split(r"\.|\[|\]", path) if t != ""]
    for tok in tokens:
        if isinstance(cur, dict) and tok in cur:
            cur = cur[tok]
        elif isinstance(cur, list) and tok.isdigit() and int(tok) < len(cur):
            cur = cur[int(tok)]
        else:
            raise KeyError(f"JSON path '{path}' missing segment '{tok}'")
    return cur


def _compare_threshold(val: float, op: str, thr: float) -> bool:
    if op == ">=":
        return val >= thr
    if op == ">":
        return val > thr
    if op == "<=":
        return val <= thr
    if op == "<":
        return val < thr
    if op == "==":
        return abs(val - thr) <= 1e-9
    return False


def run_score_producers(
    producers: list[dict[str, Any]],
    cwd: str | Path,
    timeout_sec: int = 120,
) -> dict[str, Any]:
    """Execute every frozen SCORE_PRODUCER command live; extract strict finite numeric values."""
    results: dict[str, dict[str, Any]] = {}
    failures: list[str] = []
    for sp in producers:
        sp_id = str(sp["id"])
        cmd = str(sp["cmd"])
        jpath = str(sp["json_path"])
        try:
            pr = subprocess.run(
                cmd,
                shell=True,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired:
            failures.append(f"SCORE_PRODUCER_TIMEOUT({sp_id}): >{timeout_sec}s")
            results[sp_id] = {"ok": False, "code": "TIMEOUT", "cmd": cmd}
            continue
        if pr.returncode != 0:
            failures.append(f"SCORE_PRODUCER_EXIT({sp_id}): rc={pr.returncode} stderr={(pr.stderr or '').strip()[:160]}")
            results[sp_id] = {"ok": False, "code": "NONZERO_EXIT", "rc": pr.returncode, "stderr": (pr.stderr or "")[-200:]}
            continue
        payload = _extract_json_payload(pr.stdout)
        if payload is None:
            failures.append(f"SCORE_PRODUCER_BAD_JSON({sp_id}): stdout is not valid JSON object")
            results[sp_id] = {"ok": False, "code": "BAD_JSON", "stdout_tail": (pr.stdout or "")[-200:]}
            continue
        try:
            raw_val = extract_json_path(payload, jpath)
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                raise TypeError(f"expected float/int at {jpath}, got {type(raw_val).__name__}")
            val = float(raw_val)
            if not math.isfinite(val):
                raise ValueError(f"non-finite value {val} at {jpath}")
        except Exception as exc:
            failures.append(f"SCORE_PRODUCER_KEY_ERROR({sp_id}): {exc}")
            results[sp_id] = {"ok": False, "code": "KEY_ERROR", "detail": str(exc)}
            continue

        met = _compare_threshold(val, str(sp["op"]), float(sp["threshold"]))
        results[sp_id] = {
            "ok": True,
            "value": round(val, 6),
            "json_path": jpath,
            "op": sp["op"],
            "threshold": float(sp["threshold"]),
            "target_met": met,
            "higher_is_better": bool(sp.get("higher_is_better", True)),
            "max_regression": float(sp.get("max_regression", 0.0)),
            "stdout_sha256": hashlib.sha256((pr.stdout or "").encode("utf-8")).hexdigest()[:16],
        }
    return {"ok": len(failures) == 0, "failures": failures, "scores": results}


def run_ablation_probes(
    probes: list[dict[str, Any]],
    cwd: str | Path,
    timeout_sec: int = 120,
) -> dict[str, Any]:
    """Execute every frozen ABLATION_PROBE live; fail-closed if organ sensitivity < min_delta."""
    results: dict[str, dict[str, Any]] = {}
    failures: list[str] = []
    for ab in probes:
        ab_id = str(ab["id"])
        cmd = str(ab["cmd"])
        jpath = str(ab["json_path"])
        min_d = float(ab["min_delta"])
        try:
            pr = subprocess.run(
                cmd,
                shell=True,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired:
            failures.append(f"ABLATION_PROBE_TIMEOUT({ab_id}): >{timeout_sec}s")
            results[ab_id] = {"ok": False, "code": "TIMEOUT"}
            continue
        if pr.returncode != 0:
            failures.append(f"ABLATION_PROBE_EXIT({ab_id}): rc={pr.returncode} stderr={(pr.stderr or '').strip()[:160]}")
            results[ab_id] = {"ok": False, "code": "NONZERO_EXIT", "rc": pr.returncode}
            continue
        payload = _extract_json_payload(pr.stdout)
        if payload is None:
            failures.append(f"ABLATION_PROBE_BAD_JSON({ab_id})")
            results[ab_id] = {"ok": False, "code": "BAD_JSON"}
            continue
        try:
            raw_val = extract_json_path(payload, jpath)
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                raise TypeError(f"expected float/int at {jpath}")
            delta = abs(float(raw_val))
            if not math.isfinite(delta):
                raise ValueError("non-finite delta")
        except Exception as exc:
            failures.append(f"ABLATION_PROBE_KEY_ERROR({ab_id}): {exc}")
            results[ab_id] = {"ok": False, "code": "KEY_ERROR", "detail": str(exc)}
            continue

        ok_ab = delta >= min_d
        if not ok_ab:
            failures.append(
                f"ABLATION_SENSITIVITY_ZERO_LOBOTOMY({ab_id}): |{jpath}|={delta:.4f} < min_delta={min_d:.4f} "
                "(upstream organ output is ignored or lobotomized!)"
            )
        results[ab_id] = {
            "ok": ok_ab,
            "delta": round(delta, 6),
            "min_delta": min_d,
            "json_path": jpath,
        }
    return {"ok": len(failures) == 0, "failures": failures, "probes": results}


def count_substantive_code_lines(file_path: Path) -> int:
    if not file_path.is_file():
        return 0
    lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
    count = 0
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith(("#", "//", "/*", "*", "'''", '"""')):
            continue
        count += 1
    return count


def measure_protected_organs(repo_root: Path, protected_organs: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for rel in protected_organs:
        p = Path(rel)
        full = p.resolve() if p.is_absolute() else (repo_root / p).resolve()
        out[rel] = count_substantive_code_lines(full)
    return out


def scan_self_typed_grade_signatures(repo_root: Path, src_dirs: list[str]) -> list[dict[str, Any]]:
    """AST + regex scan rejecting functions that accept agent-free-typed eye/self-grade float parameters."""
    hits: list[dict[str, Any]] = []
    targets: list[Path] = []
    for sd in src_dirs:
        p = Path(sd).expanduser().resolve()
        if p.is_file():
            targets.append(p)
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if any(part in gcl.IGNORE_DIRS for part in f.parts):
                    continue
                if f.is_file() and f.suffix.lower() in (".py", ".ts", ".tsx", ".js", ".mjs"):
                    targets.append(f)

    for fp in targets:
        try:
            txt = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = fp.relative_to(repo_root).as_posix() if str(fp).startswith(str(repo_root)) else str(fp)
        if fp.suffix.lower() == ".py":
            try:
                tree = ast.parse(txt)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    all_args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
                    for arg in all_args:
                        if _SELF_TYPED_PARAM_RE.match(arg.arg):
                            hits.append(
                                {
                                    "file": rel,
                                    "line": int(getattr(arg, "lineno", node.lineno)),
                                    "function": node.name,
                                    "param": arg.arg,
                                    "code": "SELF_TYPED_GRADE_SIGNATURE_REFUSED",
                                }
                            )
        else:
            for lineno, line in enumerate(txt.splitlines(), 1):
                m = _TS_PARAM_RE.search(line)
                if m:
                    hits.append(
                        {
                            "file": rel,
                            "line": lineno,
                            "function": "",
                            "param": m.group(0).strip(),
                            "code": "SELF_TYPED_GRADE_SIGNATURE_REFUSED",
                        }
                    )
    return hits


def _save_contract(
    contract_path: Path,
    data: dict[str, Any],
    *,
    key_path: Path | None = None,
    db_path: Path | None = None,
) -> None:
    data["updated_at"] = _now()
    gcl.save_signed_json_and_mirror(
        contract_path,
        data,
        schema=COPILOT_SCHEMA,
        key_path=key_path,
        db_path=db_path,
        session_id=gcl.resolve_active_session_id("", data),
    )


def _load_contract(contract_path: Path, *, key_path: Path | None = None) -> tuple[dict[str, Any] | None, str]:
    if not contract_path.is_file():
        return None, f"CONTRACT_MISSING: {contract_path}"
    try:
        data = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"CONTRACT_CORRUPT: {exc}"
    if not isinstance(data, dict) or data.get("schema") != COPILOT_SCHEMA:
        return None, f"CONTRACT_BAD_SCHEMA: {data.get('schema') if isinstance(data, dict) else type(data)}"
    ok_sig, code = gcl.verify_ledger_signature(data, key_path=key_path)
    if not ok_sig:
        return None, f"CONTRACT_TAMPERED ({code})"
    return data, ""


def init_goal_contract(
    *,
    contract_path: Path,
    goal_path: Path,
    repo_root: Path,
    src_dirs: list[str],
    project: str = "",
    session_id: str = "",
    skip_pin_validate: bool = False,
    allow_thin_pin: bool = False,
    key_path: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Turn-1 Mechanical Co-Pilot Contract Lock."""
    gp = Path(goal_path).expanduser().resolve()
    if not gp.is_file():
        return {"ok": False, "code": "GOAL_FILE_MISSING", "detail": str(gp)}
    goal_text = gp.read_text(encoding="utf-8")

    # 1. Validate goal pin against validate-goal-prompt v3.0 (G0..G9)
    if not skip_pin_validate:
        vmod = _load_goal_validator()
        if vmod is None:
            return {"ok": False, "code": "GOAL_VALIDATOR_MISSING", "detail": "validate-goal-prompt.py v3.0 not found"}
        v_errs = vmod.validate(goal_text, allow_thin=allow_thin_pin)
        if v_errs:
            return {
                "ok": False,
                "code": "GOAL_PIN_INVALID",
                "errors": v_errs,
                "detail": "Refusing to lock an invalid or circular /goal pin. Fix validate-goal-prompt.py errors first.",
            }

    rroot = Path(repo_root).expanduser().resolve()
    # 2. Verify git core.hooksPath == .githooks if repo uses .githooks/
    gh_chk = check_git_hooks_wired(rroot)
    if not gh_chk["ok"]:
        return {"ok": False, "code": gh_chk["code"], "git_hooks": gh_chk, "detail": gh_chk.get("fix", "")}

    parsed = parse_goal_directives(goal_text)
    eff_src = [str(Path(d).expanduser().resolve()) for d in (src_dirs or [str(rroot)])]
    tree_sha = gcl.compute_tree_sha256(eff_src)

    # 3. Verify no pre-existing self-typed float grade signatures in src_dirs
    self_grade_hits = scan_self_typed_grade_signatures(rroot, eff_src)
    if self_grade_hits:
        return {
            "ok": False,
            "code": "SELF_TYPED_GRADE_SIGNATURE_REFUSED",
            "hits": self_grade_hits[:10],
            "detail": "Remove self-typed float grade parameters (e.g. *_eye_pct) before locking /goal.",
        }

    # 3b. Freeze cryptographic SHA-256 hashes of every SCORE_PRODUCER & ABLATION_PROBE script/fixture!
    verifier_hashes, vhash_errs = collect_verifier_hashes(
        parsed["score_producers"], parsed["ablation_probes"], rroot
    )
    if vhash_errs:
        return {
            "ok": False,
            "code": "VERIFIER_SCRIPT_NOT_HASHABLE",
            "errors": vhash_errs,
            "detail": "Every SCORE_PRODUCER/ABLATION_PROBE must invoke a real non-inline script file so mid-sprint tampering is impossible.",
        }

    # 4. Run baseline SCORE_PRODUCERs and ABLATION_PROBEs live
    sp_res = run_score_producers(parsed["score_producers"], cwd=rroot) if parsed["score_producers"] else {"ok": True, "failures": [], "scores": {}}
    if not sp_res["ok"]:
        return {"ok": False, "code": "BASELINE_SCORE_PRODUCER_FAILED", "failures": sp_res["failures"], "scores": sp_res["scores"]}

    ab_res = run_ablation_probes(parsed["ablation_probes"], cwd=rroot) if parsed["ablation_probes"] else {"ok": True, "failures": [], "probes": {}}
    if not ab_res["ok"]:
        return {"ok": False, "code": "BASELINE_ABLATION_PROBE_FAILED", "failures": ab_res["failures"], "probes": ab_res["probes"]}

    organ_lines = measure_protected_organs(rroot, parsed["protected_organs"])
    missing_organs = [k for k, v in organ_lines.items() if v <= 0]
    if missing_organs:
        return {
            "ok": False,
            "code": "PROTECTED_ORGAN_MISSING_OR_EMPTY",
            "missing_organs": missing_organs,
            "detail": "Every declared PROTECTED_ORGAN must exist with >0 substantive code lines on disk.",
        }

    head_sha = ""
    if (rroot / ".git").exists():
        pr_h = subprocess.run(["git", "-C", str(rroot), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
        head_sha = (pr_h.stdout or "").strip()

    bp_sha = ""
    bp_p = Path(parsed["blueprint_path"]).expanduser() if parsed["blueprint_path"] else None
    if bp_p and bp_p.is_file():
        bp_sha = hashlib.sha256(bp_p.read_bytes()).hexdigest()[:16]

    baseline_vals = {k: v["value"] for k, v in sp_res["scores"].items() if v.get("ok")}
    eff_session = gcl.resolve_active_session_id(session_id)
    if not eff_session:
        return {
            "ok": False,
            "code": "SESSION_ID_MISSING",
            "detail": "Pass --session-id <conversation-uuid> or run inside Antigravity (ANTIGRAVITY_CONVERSATION_ID) so goal_closure.sqlite binds Stop locks to this session.",
        }

    data: dict[str, Any] = {
        "schema": COPILOT_SCHEMA,
        "project": project or rroot.name,
        "session_id": eff_session,
        "repo_root": str(rroot),
        "src_dirs": eff_src,
        "goal_path": str(gp),
        "goal_sha256": hashlib.sha256(goal_text.encode("utf-8")).hexdigest()[:16],
        "blueprint_path": parsed["blueprint_path"],
        "blueprint_sha256": bp_sha,
        "honest_class": parsed["honest_class"],
        "goal_mode": parsed["goal_mode"],
        "phase": "CONTRACT_LOCKED",
        "status": "OPEN",
        "current_tree_sha256": tree_sha,
        "baseline_head_sha": head_sha,
        "max_commits": parsed["max_commits"],
        "commits_used": 0,
        "max_zero_gain_streak": parsed["max_zero_gain_streak"],
        "zero_gain_streak": 0,
        "max_organ_delete_pct": parsed["max_organ_delete_pct"],
        "protected_organs": parsed["protected_organs"],
        "baseline_organ_lines": organ_lines,
        "score_producers": parsed["score_producers"],
        "ablation_probes": parsed["ablation_probes"],
        "verifier_file_hashes": verifier_hashes,
        "baseline_scores": baseline_vals,
        "best_scores": dict(baseline_vals),
        "latest_scores": dict(baseline_vals),
        "defects": [],
        "commit_log": [],
        "history": [],
    }
    gcl.append_chained_history(
        data,
        {
            "event": "INIT_GOAL_CONTRACT",
            "goal_mode": parsed["goal_mode"],
            "head_sha": head_sha,
            "tree_sha256": tree_sha[:16],
            "baseline_scores": baseline_vals,
        },
    )
    _save_contract(contract_path, data, key_path=key_path, db_path=db_path)
    return {
        "ok": True,
        "code": "GOAL_CONTRACT_LOCKED",
        "contract_path": str(contract_path.resolve()),
        "project": data["project"],
        "goal_mode": data["goal_mode"],
        "status": "OPEN",
        "phase": "CONTRACT_LOCKED",
        "git_hooks": gh_chk["code"],
        "baseline_scores": baseline_vals,
        "protected_organs_lines": organ_lines,
        "max_commits": data["max_commits"],
    }


def check_commit(
    *,
    contract_path: Path,
    commit_note: str = "",
    dry_run: bool = False,
    key_path: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Per-Commit Mechanical Co-Pilot Gate (blocks regressions, lobotomies, self-typed floats, & budget breaches)."""
    data, err = _load_contract(contract_path, key_path=key_path)
    if data is None:
        return {"ok": False, "code": "COPILOT_CONTRACT_INVALID", "detail": err}

    if data.get("phase") in ("PLATEAU_HANDOFF", "PHASE_Z2_LIVE_VERIFIED", "CANCELLED"):
        return {
            "ok": False,
            "code": "GOAL_CONTRACT_ALREADY_TERMINAL",
            "phase": data.get("phase"),
            "detail": "Contract is already in a terminal state; open a new sprint contract to continue.",
        }

    rroot = Path(data["repo_root"])
    src_dirs = list(data.get("src_dirs") or [str(rroot)])
    failures: list[str] = []

    # Check 1: core.hooksPath guard
    gh_chk = check_git_hooks_wired(rroot)
    if not gh_chk["ok"]:
        failures.append(f"{gh_chk['code']}: {gh_chk.get('fix', '')}")

    # Check 1b: Cryptographic Verifier Script SHA-256 Tamper Wall (runs BEFORE executing any scorer/probe!)
    v_tamper = verify_frozen_verifier_hashes(data.get("verifier_file_hashes") or {})
    if v_tamper:
        failures.extend(v_tamper)

    # Check 2: CALIBRATION_SPRINT commit budget & zero-gain plateau cap
    # Count BOTH recorded check-commit count AND live git commits since baseline_head_sha
    # (prevents `--dry-run` pre-commit or `git commit --no-verify` from bypassing MAX_COMMITS!).
    mode = str(data.get("goal_mode") or "BUILD_WAVE")
    max_commits = int(data.get("max_commits") or 0)
    recorded_commits = int(data.get("commits_used") or 0)
    live_git_commits = _count_git_commits_since(rroot, str(data.get("baseline_head_sha") or ""))
    commits_used = max(recorded_commits, live_git_commits)
    max_streak = int(data.get("max_zero_gain_streak") or DEFAULT_MAX_ZERO_GAIN_STREAK)
    zero_streak = int(data.get("zero_gain_streak") or 0)
    if mode == "CALIBRATION_SPRINT":
        if max_commits > 0 and commits_used >= max_commits:
            failures.append(
                f"CALIBRATION_BUDGET_EXHAUSTED_EMIT_PLATEAU_HANDOFF: used {commits_used}/{max_commits} commits "
                f"(recorded={recorded_commits}, git_since_baseline={live_git_commits}). "
                "Stop tuning and run `stamp-plateau-handoff` with honest measured telemetry."
            )
        if zero_streak >= max_streak:
            failures.append(
                f"ZERO_GAIN_STREAK_HIT_EMIT_PLATEAU_HANDOFF: {zero_streak}/{max_streak} consecutive commits had 0 score gain. "
                "Stop tuning and run `stamp-plateau-handoff` to hand off to operator."
            )

    # Check 3: Anti-Lobotomy PROTECTED_ORGANS diff wall
    base_organs = data.get("baseline_organ_lines") or {}
    max_del_pct = float(data.get("max_organ_delete_pct") or DEFAULT_MAX_DELETE_PCT)
    live_organs = measure_protected_organs(rroot, list(data.get("protected_organs") or []))
    organ_deltas: dict[str, dict[str, Any]] = {}
    for rel, base_n in base_organs.items():
        live_n = int(live_organs.get(rel, 0))
        drop_pct = (float(base_n - live_n) / float(base_n)) if base_n > 0 else 0.0
        organ_deltas[rel] = {"baseline_lines": base_n, "live_lines": live_n, "delete_pct": round(max(0.0, drop_pct), 4)}
        if base_n > 0 and drop_pct > max_del_pct:
            failures.append(
                f"ORGAN_LOBOTOMY_DIFF_BLOCKED({rel}): deleted {drop_pct*100:.1f}% of substantive code "
                f"({base_n} -> {live_n} lines > {max_del_pct*100:.0f}% cap)."
            )

    # Check 4: Anti-Self-Typed-Float AST lint
    sg_hits = scan_self_typed_grade_signatures(rroot, src_dirs)
    if sg_hits:
        samples = ", ".join(f"{h['file']}:{h['line']}({h['param']})" for h in sg_hits[:4])
        failures.append(f"SELF_TYPED_GRADE_SIGNATURE_REFUSED: {samples}")

    # Check 5: Live Unforgeable SCORE_PRODUCER execution + Paired Non-Regression
    sp_list = list(data.get("score_producers") or [])
    sp_res = run_score_producers(sp_list, cwd=rroot) if sp_list else {"ok": True, "failures": [], "scores": {}}
    if not sp_res["ok"]:
        failures.extend(sp_res["failures"])

    best_scores = dict(data.get("best_scores") or {})
    live_vals: dict[str, float] = {}
    improved_any = False
    all_targets_met = bool(sp_list)
    for sp_id, srec in sp_res["scores"].items():
        if not srec.get("ok"):
            all_targets_met = False
            continue
        v = float(srec["value"])
        live_vals[sp_id] = v
        if not srec.get("target_met"):
            all_targets_met = False
        if sp_id in best_scores:
            prev_best = float(best_scores[sp_id])
            max_reg = float(srec.get("max_regression", 0.0))
            if srec.get("higher_is_better", True):
                if v < prev_best - max_reg - 1e-9:
                    failures.append(
                        f"SCORE_REGRESSION_BLOCKED({sp_id}): live={v:.4f} < best={prev_best:.4f} "
                        f"(max_regression={max_reg}). Revert or fix regression!"
                    )
                elif v > prev_best + 1e-6:
                    improved_any = True
                    best_scores[sp_id] = v
            else:
                if v > prev_best + max_reg + 1e-9:
                    failures.append(
                        f"SCORE_REGRESSION_BLOCKED({sp_id}): live={v:.4f} > best={prev_best:.4f} "
                        f"(lower_is_better, max_regression={max_reg}). Revert or fix regression!"
                    )
                elif v < prev_best - 1e-6:
                    improved_any = True
                    best_scores[sp_id] = v

    # Check 6: Anti-Lobotomy ABLATION_PROBE causal sensitivity check
    ab_list = list(data.get("ablation_probes") or [])
    ab_res = run_ablation_probes(ab_list, cwd=rroot) if ab_list else {"ok": True, "failures": [], "probes": {}}
    if not ab_res["ok"]:
        failures.extend(ab_res["failures"])

    if failures:
        return {
            "ok": False,
            "code": "COPILOT_COMMIT_BLOCKED",
            "failures": failures,
            "scores": live_vals,
            "best_scores": data.get("best_scores") or {},
            "ablation": ab_res["probes"],
            "organ_deltas": organ_deltas,
        }

    # All checks passed -> record hash-chained commit receipt!
    live_tree_sha = gcl.compute_tree_sha256(src_dirs)
    new_commits_used = commits_used + 1
    new_streak = 0 if (improved_any or not sp_list) else (zero_streak + 1)

    if not dry_run:
        data["commits_used"] = new_commits_used
        data["zero_gain_streak"] = new_streak
        data["best_scores"] = best_scores
        data["latest_scores"] = live_vals
        data["current_tree_sha256"] = live_tree_sha
        entry = {
            "seq": new_commits_used,
            "at": _now(),
            "tree_sha256": live_tree_sha[:16],
            "note": commit_note[:200],
            "scores": live_vals,
            "improved": improved_any,
            "all_targets_met": all_targets_met,
            "ablation": {k: v.get("delta") for k, v in ab_res["probes"].items()},
        }
        data.setdefault("commit_log", []).append(entry)
        gcl.append_chained_history(data, {"event": "COPILOT_COMMIT_APPROVED", **entry})
        _save_contract(contract_path, data, key_path=key_path, db_path=db_path)

    return {
        "ok": True,
        "code": "COPILOT_COMMIT_APPROVED",
        "commits_used": new_commits_used,
        "max_commits": max_commits,
        "zero_gain_streak": new_streak,
        "improved": improved_any,
        "all_targets_met": all_targets_met,
        "scores": live_vals,
        "best_scores": best_scores,
        "ablation": ab_res["probes"],
        "organ_deltas": organ_deltas,
        "dry_run": dry_run,
    }


def stamp_plateau_handoff(
    *,
    contract_path: Path,
    reason: str,
    exhibits: list[str],
    key_path: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """First-class legal CALIBRATION_SPRINT exit with live re-measured scores and verified exhibits."""
    data, err = _load_contract(contract_path, key_path=key_path)
    if data is None:
        return {"ok": False, "code": "COPILOT_CONTRACT_INVALID", "detail": err}

    if data.get("goal_mode") != "CALIBRATION_SPRINT":
        return {
            "ok": False,
            "code": "PLATEAU_HANDOFF_ONLY_FOR_CALIBRATION_SPRINT",
            "goal_mode": data.get("goal_mode"),
            "detail": "BUILD_WAVE goals must finish deterministically (verify-goal-closure) or declare external BLOCKED.",
        }

    missing_ex = [ex for ex in exhibits if not Path(ex).expanduser().is_file()]
    if not exhibits or missing_ex:
        return {
            "ok": False,
            "code": "PLATEAU_EXHIBITS_MISSING",
            "missing": missing_ex,
            "detail": "Provide >=1 existing disk exhibit path (PNG/JSON failure evidence) for operator review.",
        }

    rroot = Path(data["repo_root"])
    v_tamper = verify_frozen_verifier_hashes(data.get("verifier_file_hashes") or {})
    if v_tamper:
        return {
            "ok": False,
            "code": "VERIFIER_SCRIPT_TAMPERED",
            "failures": v_tamper,
        }
    sp_res = run_score_producers(list(data.get("score_producers") or []), cwd=rroot)
    if not sp_res["ok"]:
        return {
            "ok": False,
            "code": "PLATEAU_SCORE_PRODUCER_FAILED",
            "failures": sp_res["failures"],
        }

    final_vals = {k: v["value"] for k, v in sp_res["scores"].items() if v.get("ok")}
    live_git_commits = _count_git_commits_since(rroot, str(data.get("baseline_head_sha") or ""))
    eff_commits = max(int(data.get("commits_used") or 0), live_git_commits)
    data["commits_used"] = eff_commits
    data["phase"] = "PLATEAU_HANDOFF"
    data["status"] = "PLATEAU_HANDOFF"
    data["latest_scores"] = final_vals
    data["plateau_handoff"] = {
        "at": _now(),
        "reason": reason[:400],
        "exhibits": [str(Path(e).expanduser().resolve()) for e in exhibits],
        "baseline_scores": data.get("baseline_scores") or {},
        "best_scores": data.get("best_scores") or {},
        "final_scores": final_vals,
        "commits_used": eff_commits,
        "max_commits": int(data.get("max_commits") or 0),
    }
    gcl.append_chained_history(
        data,
        {
            "event": "STAMP_PLATEAU_HANDOFF",
            "reason": reason[:200],
            "final_scores": final_vals,
            "commits_used": int(data.get("commits_used") or 0),
        },
    )
    _save_contract(contract_path, data, key_path=key_path, db_path=db_path)
    return {
        "ok": True,
        "code": "PLATEAU_HANDOFF_VERIFIED",
        "project": data["project"],
        "status": "PLATEAU_HANDOFF",
        "phase": "PLATEAU_HANDOFF",
        "baseline_scores": data.get("baseline_scores") or {},
        "best_scores": data.get("best_scores") or {},
        "final_scores": final_vals,
        "commits_used": int(data.get("commits_used") or 0),
        "exhibits": data["plateau_handoff"]["exhibits"],
    }

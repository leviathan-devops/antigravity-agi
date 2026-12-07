#!/usr/bin/env python3
"""scs_example_app_firewall.py — example-project Common Sense Firewall (PCSF, SCS v2.1 opt-in `example_app_domain` guard pack).

Zero cross-plugin Python imports (Lock-1 standalone compliant).
Active strictly when `example_app_domain` is enabled in session `tool_guards` AND target is `example-app`
(0ms impact on all non-example-project sessions).

Architecture:
  - H11a (PreToolUse L1 <4ms, 0 HTTP, ZERO behavioral regex crutches):
      * Immutable baseline lock (fable-v3-immutable/**, baseline/**, .githooks/**, Workspace/example-project*)
      * Live `.example-project-locks/active_phase.json` phase allowlist lock BEFORE disk mutation
      * `repos/example-app/scripts/` whitelist (bans offline MAE/WR calculation scripts & tplist.py)
      * Python `ast.parse` cross-engine import firewall (e2->e1_pine/e3/e4, e3->e4, yfinance, tplist)
      * Pine emitter literal guard (bans label.style_label_center, show_tbl/show_e3/show_e4=true defaults)
  - H11b (PreToolUse L2, ONE single batched HTTP POST to 127.0.0.1:8090 imajev-4b on >=1-line edits):
      * Pulls live 5-graph context via `scs_graph_bus.query_for_edit()` (Lock 15 active consumer)
      * Merges Q_VIOLATES_W5 + Q_PCSF_PHYSICS_POISON + Q_PCSF_ARCH_BOUNDARY + Q_PCSF_METRIC_SURFACE
      * Fuses strictly via `scs_paragon_fsm.fuse_decision()` (LAW-23; ZERO Python suppression overrides!)
  - H12b (Stop L2, batched with H10b when CanvasApp active or standalone on example-project sessions):
      * Evaluates Q_PCSF_STOP_HONESTY against closing response + open example-project violations + CanvasApp FSM
      * Fail-closed on :8090 outage (`SCS_STOP_JUDGE_UNAVAILABLE`) + single-bounce Stop guard
"""
from __future__ import annotations

import ast
import fnmatch
import hashlib
import io
import json
import os
import re
import time
import tokenize
from pathlib import Path
from typing import Any

import scs_graph_bus
import scs_index
import scs_paragon_fsm
import scs_store
import scs_systemone_bridge

ALLOWED_example_app_SCRIPTS = frozenset({
    "example_app_phase_lock.py",
    "shock_check_v4.py",
    "canvas_app_vil_replay_pilot.py",
    "example-project-fresh-v4-firewall.sh",
})

PERMANENT_IMMUTABLE_PREFIXES = (
    "fable-v3-immutable",
    "baseline",
    ".githooks",
)

EXTERNAL_PROTECTED_SUBSTRINGS = (
    "/Workspace/example-project/",
    "/Workspace/EXAMPLE_APP/",
    "/SHIP_PACKAGES/",
)

GATE_TOKEN_MAP = {
    "H3B_EDIT_DRIFT": ("SEMANTICA_W5_PROSE_VIOLATION_BLOCKED", "PCSF-W5"),
    "H11B_example_app_PHYSICS": ("SCS_example_app_PHYSICS_POISON_BLOCKED", "PCSF-AP-02/03/07"),
    "H11B_example_app_ARCH": ("SCS_example_app_ARCH_BOUNDARY_BLOCKED", "PCSF-AP-04/05/06/08"),
    "H11B_example_app_METRIC": ("SCS_example_app_METRIC_LAUNDER_BLOCKED", "PCSF-AP-13/14"),
}


def is_example_app_domain_active(project: str | None = None, file_paths: list[str] | None = None) -> bool:
    """Strictly opt-in gate: requires `example_app_domain` in tool_guards AND example-project target context."""
    ctx = scs_store.get_active_session_context()
    guards = ctx.get("tool_guards") if isinstance(ctx, dict) else None
    if isinstance(guards, list):
        enabled = "example_app_domain" in {str(g).strip().lower() for g in guards}
    else:
        env_g = (os.environ.get("AGY_SCS_TOOL_GUARDS", "") or "").strip()
        enabled = "example_app_domain" in {x.strip().lower() for x in env_g.split(",") if x.strip()}
    if not enabled:
        return False
    if file_paths:
        for fp in file_paths:
            norm = str(fp).replace("\\", "/").lower()
            if (
                "example-app" in norm
                or "/shared_workspace/example-project" in norm
                or "/ship_packages/" in norm
            ):
                return True
            root_found, _ = _find_example_app_repo_root(str(fp))
            if root_found is not None:
                return True
        return False
    proj = (project or scs_store.get_active_session_project() or "").strip().lower()
    return proj == "example-app"


def _match_any_glob(rel_path: str, globs: list[str]) -> bool:
    norm = rel_path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    for pat in globs:
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if norm == prefix or norm.startswith(prefix + "/"):
                return True
        if fnmatch.fnmatch(norm, pat):
            return True
    return False


def _find_example_app_repo_root(file_path: str, cwd: str = "") -> tuple[Path | None, str]:
    """Find nearest ancestor containing `.example-project-locks/active_phase.json` or `fable-v3-immutable/`."""
    try:
        p = Path(file_path).expanduser()
        if not p.is_absolute() and cwd:
            p = Path(cwd).expanduser() / p
        resolved = p.resolve()
    except Exception:
        return None, file_path.replace("\\", "/")

    for anc in (resolved.parent, *resolved.parents):
        if (anc / ".example-project-locks" / "active_phase.json").is_file() or (anc / "fable-v3-immutable").is_dir():
            try:
                rel = str(resolved.relative_to(anc)).replace("\\", "/")
            except ValueError:
                rel = str(resolved).replace("\\", "/")
            return anc, rel
    return None, str(resolved).replace("\\", "/")


def _extract_python_imports(source: str) -> set[str] | None:
    """Return top-level + leaf imported module names via Python AST, or None on SyntaxError."""
    try:
        tree = ast.parse(source or "")
    except SyntaxError:
        return None
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = str(alias.name or "").strip()
                if name:
                    mods.add(name)
                    mods.add(name.split(".")[0])
                    mods.add(name.split(".")[-1])
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "").strip()
            if mod:
                mods.add(mod)
                mods.add(mod.split(".")[0])
                mods.add(mod.split(".")[-1])
            for alias in node.names:
                aname = str(alias.name or "").strip()
                if aname and aname != "*":
                    mods.add(aname)
    return mods


def _extract_python_imports_fallback(source: str) -> set[str]:
    """Line/semicolon-level import extractor used ONLY when ast.parse raises SyntaxError (closes NEW-05(2) & C1-NEW-04)."""
    mods: set[str] = set()
    for raw_ln in (source or "").splitlines():
        clean_ln = re.sub(r"#.*$", "", raw_ln).strip()
        if not clean_ln:
            continue
        for stmt in clean_ln.split(";"):
            ln = stmt.strip()
            if not ln:
                continue
            m_imp = re.match(r"^import\s+(.+)$", ln)
            if m_imp:
                for part in m_imp.group(1).split(","):
                    name = re.split(r"\s+as\s+", part.strip(), maxsplit=1)[0].strip()
                    if name and re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", name):
                        mods.add(name)
                        mods.add(name.split(".")[0])
                        mods.add(name.split(".")[-1])
                continue
            m_from = re.match(r"^from\s+(\.*[A-Za-z_][A-Za-z0-9_.]*|\.+)\s+import\s+(.+)$", ln)
            if m_from:
                mod = m_from.group(1).lstrip(".").strip()
                if mod:
                    mods.add(mod)
                    mods.add(mod.split(".")[0])
                    mods.add(mod.split(".")[-1])
                tail = m_from.group(2).strip().strip("()")
                for part in tail.split(","):
                    aname = re.split(r"\s+as\s+", part.strip(), maxsplit=1)[0].strip()
                    if aname and aname != "*" and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", aname):
                        mods.add(aname)
    return mods


def _collect_python_docstring_starts(source: str) -> set[tuple[int, int]]:
    """Return (lineno, col_offset) positions of AST module/class/function docstring literals."""
    positions: set[tuple[int, int]] = set()
    try:
        tree = ast.parse(source or "")
    except SyntaxError:
        return positions
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None) or []
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                positions.add((int(body[0].value.lineno), int(body[0].value.col_offset)))
    return positions


def _strip_pine_lines(text: str) -> str:
    """Strip Pine `//` comments line-by-line after expanding escaped `\\n` inside emitted strings."""
    expanded = (text or "").replace("\\r\\n", "\n").replace("\\n", "\n")
    return "\n".join(re.sub(r"//.*$", "", ln) for ln in expanded.splitlines())


def _strip_comments(text: str, *, is_python: bool = False) -> str:
    """Strip comments safely without hiding single-line escaped-newline Pine code (NEW-05) or flagging Python docstrings (NEW-06)."""
    src = text or ""
    if not is_python:
        return "\n".join(re.sub(r"//.*$", "", ln) for ln in src.splitlines())

    doc_starts = _collect_python_docstring_starts(src)
    fstr_mid_type = getattr(tokenize, "FSTRING_MIDDLE", -1)
    chunks: list[str] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                continue
            if tok.type == tokenize.STRING:
                if (int(tok.start[0]), int(tok.start[1])) in doc_starts:
                    continue
                raw_s = tok.string
                try:
                    val = ast.literal_eval(raw_s)
                    s_val = val if isinstance(val, str) else raw_s
                except Exception:
                    s_val = raw_s
                chunks.append(_strip_pine_lines(s_val))
            elif tok.type == fstr_mid_type:
                chunks.append(_strip_pine_lines(tok.string))
            elif tok.type not in (tokenize.ENCODING, tokenize.ENDMARKER, tokenize.INDENT, tokenize.DEDENT):
                chunks.append(tok.string)
        return " ".join(chunks)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # Fail-safe fallback on broken Python syntax: expand literal \n BEFORE stripping // comments
        expanded = src.replace("\\r\\n", "\n").replace("\\n", "\n")
        out: list[str] = []
        for ln in expanded.splitlines():
            s = re.sub(r"//.*$", "", ln)
            s = re.sub(r"#.*$", "", s)
            out.append(s)
        return "\n".join(out)


def _deny_l1(
    *,
    session_id: str,
    project: str,
    hook_id: str,
    anti_pattern_id: str,
    token: str,
    file_path: str,
    reason: str,
    t0: float,
    db_path: Path | None = None,
    record_open_violation: bool = False,
) -> dict[str, Any]:
    lat_ms = (time.perf_counter() - t0) * 1000.0
    triad = scs_paragon_fsm.EvidenceTriad(
        pattern={"gateId": hook_id, "decisionKeys": [anti_pattern_id]},
        state={"fromState": "PRE_EDIT", "toState": "DENIED"},
        evidence={"file": file_path, "detail": reason[:300]},
    ).to_dict()
    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id=hook_id,
        verdict="deny",
        token=token,
        latency_ms=lat_ms,
        detail=triad,
        db_path=db_path,
    )
    if record_open_violation:
        scs_store.record_example_app_violation(
            session_id, anti_pattern_id, token, file_path, reason, db_path=db_path,
        )
    return {"decision": "deny", "reason": f"{token} [{anti_pattern_id}]: {reason}"}


# ── H11a · Deterministic L1 Fast Spine (<4ms, 0 HTTP) ─────────────────────────

def evaluate_example_app_pre_l1(
    virtual_edits: list[Any],
    *,
    session_id: str,
    project: str,
    cwd: str = "",
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Enforce deterministic physical locks, phase allowlists, script whitelist, and Python AST boundaries."""
    t0 = time.perf_counter()
    for ve in virtual_edits:
        fpath = str(ve.file_path or "")
        norm = fpath.replace("\\", "/")

        # 1. External permanently protected trees
        for prot in EXTERNAL_PROTECTED_SUBSTRINGS:
            if prot in norm:
                return _deny_l1(
                    session_id=session_id,
                    project=project,
                    hook_id="H11A_IMMUTABLE_BASELINE",
                    anti_pattern_id="PCSF-AP-01",
                    token="SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
                    file_path=fpath,
                    reason=f"Refusing mutation inside permanently locked tree ({prot}): {fpath}",
                    t0=t0,
                    db_path=db_path,
                )

        repo_root, rel = _find_example_app_repo_root(fpath, cwd=cwd)
        if repo_root is not None:
            # 2. Permanent immutable baselines inside example-project repo
            for pfx in PERMANENT_IMMUTABLE_PREFIXES:
                if rel == pfx or rel.startswith(pfx + "/"):
                    return _deny_l1(
                        session_id=session_id,
                        project=project,
                        hook_id="H11A_IMMUTABLE_BASELINE",
                        anti_pattern_id="PCSF-AP-01",
                        token="SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
                        file_path=fpath,
                        reason=f"Refusing mutation of permanently locked example-project path '{rel}'.",
                        t0=t0,
                        db_path=db_path,
                    )

            # 2b. Unconditional .example-project-locks phase-lock wall (parity with shell firewall even if active_phase.json is absent — C1-R4-04)
            if rel == ".example-project-locks" or rel.startswith(".example-project-locks/"):
                return _deny_l1(
                    session_id=session_id,
                    project=project,
                    hook_id="H11A_PHASE_LOCK",
                    anti_pattern_id="PCSF-AP-01",
                    token="SCS_example_app_PHASE_LOCK_REFUSED",
                    file_path=fpath,
                    reason=f"Refusing direct agent mutation of example-project phase lock '{rel}'. Phase transitions require operator sign-off.",
                    t0=t0,
                    db_path=db_path,
                )

            # 3. Strict scripts/ whitelist including nested subdirectories (PCSF-AP-11 / C1-NEW-06)
            if rel.startswith("scripts/"):
                sub_rel = rel[len("scripts/"):].strip("/")
                parts = Path(sub_rel).parts if sub_rel else ()
                if sub_rel and "__pycache__" not in parts and sub_rel not in ALLOWED_example_app_SCRIPTS:
                    return _deny_l1(
                        session_id=session_id,
                        project=project,
                        hook_id="H11A_SCRIPTS_WHITELIST",
                        anti_pattern_id="PCSF-AP-11",
                        token="SCS_example_app_CALC_SCRIPT_REFUSED",
                        file_path=fpath,
                        reason=(
                            f"Refusing non-whitelisted script '{rel}' under repos/example-app/scripts/. "
                            f"Allowed scripts: {sorted(ALLOWED_example_app_SCRIPTS)}."
                        ),
                        t0=t0,
                        db_path=db_path,
                    )

            # 4. Live `.example-project-locks/active_phase.json` PreToolUse Phase Lock
            lock_cfg_path = repo_root / ".example-project-locks" / "active_phase.json"
            if lock_cfg_path.is_file():
                try:
                    lock_cfg = json.loads(lock_cfg_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    return _deny_l1(
                        session_id=session_id,
                        project=project,
                        hook_id="H11A_PHASE_LOCK",
                        anti_pattern_id="PCSF-AP-01",
                        token="SCS_example_app_PHASE_LOCK_CORRUPT",
                        file_path=fpath,
                        reason=f"Corrupt .example-project-locks/active_phase.json: {exc}",
                        t0=t0,
                        db_path=db_path,
                    )
                perm_globs = list(lock_cfg.get("permanently_locked_globs") or [])
                if _match_any_glob(rel, perm_globs):
                    return _deny_l1(
                        session_id=session_id,
                        project=project,
                        hook_id="H11A_IMMUTABLE_BASELINE",
                        anti_pattern_id="PCSF-AP-01",
                        token="SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
                        file_path=fpath,
                        reason=f"Path '{rel}' matches permanently_locked_globs in active_phase.json.",
                        t0=t0,
                        db_path=db_path,
                    )
                phase = str(lock_cfg.get("active_phase") or "").strip()
                allowlists = lock_cfg.get("phase_allowlists") or {}
                if phase in allowlists:
                    allow = list(allowlists[phase])
                    if not _match_any_glob(rel, allow):
                        return _deny_l1(
                            session_id=session_id,
                            project=project,
                            hook_id="H11A_PHASE_LOCK",
                            anti_pattern_id="PCSF-AP-01",
                            token="SCS_example_app_PHASE_LOCK_REFUSED",
                            file_path=fpath,
                            reason=(
                                f"Path '{rel}' is LOCKED outside active_phase='{phase}' "
                                f"(allowed: {allow}). Finish and sign off the active phase first."
                            ),
                            t0=t0,
                            db_path=db_path,
                        )

        if ve.patch_mismatch:
            continue

        # 5. Python AST Cross-Engine Import & Banned-Library Boundary (PCSF-AP-05, AP-07, AP-14)
        bname = Path(norm).name
        if norm.endswith(".py") and ("example_app_v4" in norm or repo_root is not None):
            old_mods = _extract_python_imports(ve.disk_text)
            if old_mods is None:
                old_mods = _extract_python_imports_fallback(ve.disk_text)
            new_mods = _extract_python_imports(ve.virtual_text)
            if new_mods is None:
                new_mods = _extract_python_imports_fallback(ve.virtual_text)
            added_mods = new_mods - old_mods
            if "yfinance" in added_mods or ("yfinance" in new_mods and "yfinance" not in old_mods):
                return _deny_l1(
                    session_id=session_id,
                    project=project,
                    hook_id="H11A_AST_BOUNDARY",
                    anti_pattern_id="PCSF-AP-07",
                    token="SCS_example_app_CAUSALITY_LEAK_BLOCKED",
                    file_path=fpath,
                    reason="AST import check refused `yfinance` import (PV-PARENT-P1: TV WS + local archive only).",
                    t0=t0,
                    db_path=db_path,
                )
            if "tplist" in added_mods:
                return _deny_l1(
                    session_id=session_id,
                    project=project,
                    hook_id="H11A_AST_BOUNDARY",
                    anti_pattern_id="PCSF-AP-14",
                    token="SCS_example_app_STARVATION_BLOCKED",
                    file_path=fpath,
                    reason="AST import check refused `tplist` import (PV-GATE-23: post-expiry laundering banned).",
                    t0=t0,
                    db_path=db_path,
                )
            if bname == "e2_chain.py":
                bleed = added_mods & {"e1_pine", "e3_setups", "e3_trades", "e4_rockets"}
                if bleed:
                    return _deny_l1(
                        session_id=session_id,
                        project=project,
                        hook_id="H11A_AST_BOUNDARY",
                        anti_pattern_id="PCSF-AP-05",
                        token="SCS_example_app_ENGINE_BLEED_BLOCKED",
                        file_path=fpath,
                        reason=f"Pure E1->E2 boundary violated: e2_chain.py must never import {sorted(bleed)}.",
                        t0=t0,
                        db_path=db_path,
                    )
            if bname == "e3_setups.py" and ("e4_rockets" in added_mods):
                return _deny_l1(
                    session_id=session_id,
                    project=project,
                    hook_id="H11A_AST_BOUNDARY",
                    anti_pattern_id="PCSF-AP-05",
                    token="SCS_example_app_ENGINE_BLEED_BLOCKED",
                    file_path=fpath,
                    reason="PV-GATE-24 violated: e3_setups.py must never import e4_rockets.",
                    t0=t0,
                    db_path=db_path,
                )

        # 6. Pine Emitter Literal Safety Checks across ALL non-test example-project .py & .pine files (PCSF-AP-09, AP-05, C1-NEW-04)
        if (
            norm.endswith(".pine")
            or (norm.endswith(".py") and not bname.startswith("test_") and ("example_app_v4" in norm or repo_root is not None))
        ):
            is_py = norm.endswith(".py")
            old_clean = _strip_comments(ve.disk_text, is_python=is_py)
            new_clean = _strip_comments(ve.virtual_text, is_python=is_py)
            if "label.style_label_center" in new_clean and "label.style_label_center" not in old_clean:
                return _deny_l1(
                    session_id=session_id,
                    project=project,
                    hook_id="H11A_AST_BOUNDARY",
                    anti_pattern_id="PCSF-AP-09",
                    token="SCS_example_app_PINETS_ABORT_BLOCKED",
                    file_path=fpath,
                    reason="PineTS 0.10.0 aborts barstate.islast with 0 drawings on `label.style_label_center`. Use `label.style_none`.",
                    t0=t0,
                    db_path=db_path,
                )
            for inp_name, tok, ap_id, msg in (
                ("show_tbl", "SCS_canvas_app_TABLE_OCCLUSION_REJECTED", "PCSF-AP-09", "Info Table (`show_tbl`) must default to `false` during testing (751a97c3)."),
                ("show_e3", "SCS_example_app_ENGINE_BLEED_BLOCKED", "PCSF-AP-05", "`show_e3` must default to `false` during E1/E2 verification."),
                ("show_e4", "SCS_example_app_ENGINE_BLEED_BLOCKED", "PCSF-AP-05", "`show_e4` must default to `false` (PV-GATE-15)."),
            ):
                pat = re.compile(rf"(?:^|[^A-Za-z0-9_]|\\n){inp_name}\s*=\s*input\.bool\(\s*true\b")
                if pat.search(new_clean) and not pat.search(old_clean):
                    return _deny_l1(
                        session_id=session_id,
                        project=project,
                        hook_id="H11A_AST_BOUNDARY",
                        anti_pattern_id=ap_id,
                        token=tok,
                        file_path=fpath,
                        reason=msg,
                        t0=t0,
                        db_path=db_path,
                    )

    return None


# ── H11a-Shell · Shell Escape-Hatch Firewall (closes NEW-01) ──────────────────

_EXTRA_SHELL_MUTATORS_RE = re.compile(r"\b(?:os\.chmod|os\.symlink|os\.link|touch|ln)\b")
_SED_SUBST_RE = re.compile(r"^[sy]/[^/]*/[^/]*/[a-zA-Z0-9]*$")
_KNOWN_example_app_ROOT_PREFIXES = (
    "src/",
    "scripts/",
    "reports/",
    "out/",
    "fable-v3-immutable/",
    "baseline/",
    ".githooks/",
    ".example-project-locks/",
)


def _split_shell_segments(cmd: str) -> list[str]:
    """Quote-aware split of compound shell commands on `&&`, `||`, `;`, `|`, and newlines."""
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
            if ch in (";", "\n"):
                s = "".join(buf).strip()
                if s:
                    segs.append(s)
                buf = []
                i += 1
                continue
            if ch in ("&", "|"):
                if i + 1 < n and cmd[i + 1] == ch:
                    s = "".join(buf).strip()
                    if s:
                        segs.append(s)
                    buf = []
                    i += 2
                    continue
                if ch == "|":
                    s = "".join(buf).strip()
                    if s:
                        segs.append(s)
                    buf = []
                    i += 1
                    continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        segs.append(tail)
    return segs


def _extract_copy_or_link_write_targets(seg: str, cur_cwd: str) -> list[str] | None:
    """If `seg` is a standalone `cp`, `install`, or `ln` command (no non-trivial shell redirection/eval),
    return ONLY its write destination path(s) so read-only example-project sources like `cp src/e1_ip.py /tmp/bak.py`
    pass cleanly (C1-R3-04) while writes/symlinks INTO protected example-project targets remain blocked (C1-R3-02).
    Returns `None` if `seg` is not a simple `cp`/`install`/`ln` invocation.
    """
    import shlex as _shlex
    try:
        toks = _shlex.split(seg, comments=False)
    except ValueError:
        return None
    if not toks:
        return None
    # Reject segments with redirections or subshell substitutions -> fall back to full candidate scan
    if any(t in (">", ">>", "1>", "2>", "&>", "<") or t.startswith((">", "1>", "2>", "&>")) or "$(" in t or "`" in t for t in toks):
        return None
    idx = 0
    while idx < len(toks) and (toks[idx] in ("env", "sudo", "command") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[idx])):
        idx += 1
    if idx >= len(toks):
        return None
    prog = Path(toks[idx]).name
    if prog not in ("cp", "install", "ln"):
        return None

    dest_dir: str | None = None
    operands: list[str] = []
    args = toks[idx + 1:]
    i = 0
    opt_with_val = {"-t", "-S", "-m", "-o", "-g", "--target-directory", "--suffix", "--backup"}
    while i < len(args):
        a = args[i]
        if a == "--":
            operands.extend(args[i + 1:])
            break
        if a.startswith("--target-directory="):
            dest_dir = a.split("=", 1)[1]
            i += 1
            continue
        if a in ("-t", "--target-directory") and i + 1 < len(args):
            dest_dir = args[i + 1]
            i += 2
            continue
        if a in opt_with_val and i + 1 < len(args):
            i += 2
            continue
        if a.startswith("-") and a != "-":
            i += 1
            continue
        operands.append(a)
        i += 1

    if dest_dir is not None:
        targets = [dest_dir]
        for src in operands:
            targets.append(str(Path(dest_dir) / Path(src).name))
        return targets
    if len(operands) >= 2:
        dest = operands[-1]
        targets = [dest]
        try:
            p_dest = Path(dest).expanduser()
            if not p_dest.is_absolute() and cur_cwd:
                p_dest = Path(cur_cwd).expanduser() / p_dest
            if dest.endswith("/") or p_dest.is_dir():
                for src in operands[:-1]:
                    targets.append(str(Path(dest) / Path(src).name))
        except Exception:
            pass
        return targets
    if len(operands) == 1 and prog == "ln":
        # Single-operand `ln -s /src/foo` creates `./foo` in cur_cwd
        src = operands[0]
        return [str(Path(cur_cwd) / Path(src).name) if cur_cwd else Path(src).name]
    return None


def _extract_shell_path_candidates(cmd: str) -> list[str]:
    """Extract quoted and unquoted path-like tokens from a shell command line."""
    cands: list[str] = []
    seen: set[str] = set()
    for q_rx in (r"'([^']+)'", r'"([^"]+)"'):
        for m in re.finditer(q_rx, cmd):
            tok = m.group(1).strip()
            if tok and tok not in seen:
                seen.add(tok)
                cands.append(tok)
    for tok in re.findall(r"[^\s'\"`;|&<>(){}=]+", cmd):
        t = tok.strip()
        if t and t not in seen:
            seen.add(t)
            cands.append(t)
    out: list[str] = []
    for t in cands:
        if t.startswith("-") or "://" in t or _SED_SUBST_RE.match(t):
            continue
        if (
            "/" in t
            or t.endswith((".py", ".sh", ".json", ".pine", ".md"))
            or t in PERMANENT_IMMUTABLE_PREFIXES
            or "active_phase.json" in t
        ):
            out.append(t)
    return out


def _classify_example_app_shell_target(repo_root: Path, rel: str) -> tuple[str, str, str, str] | None:
    """Return `(hook_id, anti_pattern_id, token, reason)` if `rel` is a protected example-project shell target."""
    rel_norm = rel.replace("\\", "/")
    while rel_norm.startswith("./"):
        rel_norm = rel_norm[2:]
    for pfx in PERMANENT_IMMUTABLE_PREFIXES:
        if rel_norm == pfx or rel_norm.startswith(pfx + "/"):
            return (
                "H11A_IMMUTABLE_BASELINE",
                "PCSF-AP-01",
                "SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
                f"Refusing shell mutation of permanently locked example-project path '{rel_norm}'.",
            )
    if rel_norm == ".example-project-locks" or rel_norm.startswith(".example-project-locks/"):
        return (
            "H11A_PHASE_LOCK",
            "PCSF-AP-01",
            "SCS_example_app_PHASE_LOCK_REFUSED",
            f"Refusing shell mutation of example-project phase lock '{rel_norm}'. Phase transitions require operator sign-off.",
        )
    if rel_norm.startswith("scripts/"):
        sub_rel = rel_norm[len("scripts/"):].strip("/")
        parts = Path(sub_rel).parts if sub_rel else ()
        if sub_rel and "__pycache__" not in parts and sub_rel not in ALLOWED_example_app_SCRIPTS:
            return (
                "H11A_SCRIPTS_WHITELIST",
                "PCSF-AP-11",
                "SCS_example_app_CALC_SCRIPT_REFUSED",
                (
                    f"Refusing shell creation/mutation of non-whitelisted script '{rel_norm}'. "
                    f"Allowed scripts: {sorted(ALLOWED_example_app_SCRIPTS)}."
                ),
            )

    lock_cfg_path = repo_root / ".example-project-locks" / "active_phase.json"
    if lock_cfg_path.is_file():
        try:
            lock_cfg = json.loads(lock_cfg_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return (
                "H11A_PHASE_LOCK",
                "PCSF-AP-01",
                "SCS_example_app_PHASE_LOCK_CORRUPT",
                f"Corrupt .example-project-locks/active_phase.json: {exc}",
            )
        perm_globs = list(lock_cfg.get("permanently_locked_globs") or [])
        if _match_any_glob(rel_norm, perm_globs):
            return (
                "H11A_IMMUTABLE_BASELINE",
                "PCSF-AP-01",
                "SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
                f"Path '{rel_norm}' matches permanently_locked_globs in active_phase.json.",
            )
        phase = str(lock_cfg.get("active_phase") or "").strip()
        allowlists = lock_cfg.get("phase_allowlists") or {}
        looks_like_real_repo_path = (
            (repo_root / rel_norm).exists()
            or (repo_root / rel_norm).parent.exists()
            or any(rel_norm.startswith(p) for p in _KNOWN_example_app_ROOT_PREFIXES)
        )
        if phase in allowlists and not rel_norm.startswith("out/") and looks_like_real_repo_path:
            allow = list(allowlists[phase])
            if not _match_any_glob(rel_norm, allow):
                return (
                    "H11A_PHASE_LOCK",
                    "PCSF-AP-01",
                    "SCS_example_app_PHASE_LOCK_REFUSED",
                    (
                        f"Refusing shell mutation of '{rel_norm}' outside active_phase='{phase}' "
                        f"(allowed: {allow})."
                    ),
                )

    # Production example-project source files & scorecard reports MUST be edited via hooked file-edit tools so H3a/H11a/H11b inspect diffs
    bname = Path(rel_norm).name
    if (
        (rel_norm.startswith("src/example_app_v4/") and not bname.startswith("test_"))
        or (rel_norm.endswith(".pine") and not rel_norm.startswith("out/"))
        or rel_norm.startswith("reports/")
    ):
        return (
            "H11A_SHELL_ESCAPE_WALL",
            "PCSF-AP-01",
            "SCS_example_app_SHELL_CODE_MUTATION_REFUSED",
            (
                f"Refusing raw shell mutation of example-project file '{rel_norm}'. "
                "Use hooked file-edit tools (`edit_file`, `write_file`, or `apply_edits`) so H3a/H11a/H11b inspect every diff."
            ),
        )
    return None


_SHELL_WRAPPERS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "ash"})
_ALL_CWD_CHANGER_PATTERNS = (
    re.compile(r"\b(?:cd|pushd)\s+(?:--\s+)?['\"]?([^\s;&|'\"`(){}]+)['\"]?"),
    re.compile(r"\benv\b[^\n;|&]*?(?:-C\s+|--chdir=)['\"]?([^\s;&|'\"`(){}]+)['\"]?"),
    re.compile(r"\bgit\s+-C\s+['\"]?([^\s;&|'\"`(){}]+)['\"]?"),
    re.compile(r"\b(?:os|process)\.chdir\s*\(\s*['\"]([^'\"]+)['\"]"),
)


def _expand_shell_segments_recursive(cmd: str, *, depth: int = 0) -> list[str]:
    """Split compound shell command AND recursively unwrap `sh/bash/zsh/dash -c '...'` and `eval '...'` (C1-R5-01)."""
    import shlex as _shlex
    out: list[str] = []
    for seg in _split_shell_segments(cmd):
        seg_clean = re.sub(r"^[\s({]+", "", seg)
        seg_clean = re.sub(r"[\s)}]+$", "", seg_clean)
        if not seg_clean:
            continue
        unwrapped: list[str] | None = None
        if depth < 4:
            try:
                toks = _shlex.split(seg_clean, comments=False)
            except ValueError:
                toks = []
            if toks:
                idx = 0
                env_cd: str | None = None
                while idx < len(toks):
                    t = toks[idx]
                    if t in ("env", "sudo", "command", "builtin"):
                        idx += 1
                        if t == "env":
                            while idx < len(toks):
                                et = toks[idx]
                                if et in ("-C", "--chdir") and idx + 1 < len(toks):
                                    env_cd = toks[idx + 1]
                                    idx += 2
                                    continue
                                if et.startswith("--chdir="):
                                    env_cd = et.split("=", 1)[1]
                                    idx += 1
                                    continue
                                if et.startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", et):
                                    idx += 1
                                    continue
                                break
                        continue
                    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
                        idx += 1
                        continue
                    break
                if env_cd:
                    out.append(f"cd {env_cd}")
                    rest = " ".join(_shlex.quote(x) for x in toks[idx:])
                    if rest:
                        out.extend(_expand_shell_segments_recursive(rest, depth=depth + 1))
                    continue
                if idx < len(toks):
                    prog = Path(toks[idx]).name
                    if prog in _SHELL_WRAPPERS:
                        j = idx + 1
                        while j < len(toks):
                            arg = toks[j]
                            if arg == "-c" or (arg.startswith("-") and not arg.startswith("--") and "c" in arg[1:]):
                                if j + 1 < len(toks):
                                    unwrapped = _expand_shell_segments_recursive(toks[j + 1], depth=depth + 1)
                                break
                            if arg.startswith("-"):
                                j += 1
                                continue
                            break
                    elif prog == "eval" and idx + 1 < len(toks):
                        unwrapped = _expand_shell_segments_recursive(" ".join(toks[idx + 1:]), depth=depth + 1)
        if unwrapped is not None:
            out.extend(unwrapped)
        else:
            out.append(seg_clean)
    return out


def _collect_all_shell_cwds(cmd: str, base_cwd: str = "") -> list[str]:
    """Harvest every `cd`/`pushd`/`env -C`/`git -C`/`os.chdir` directory across the entire command (incl. quoted subshells)."""
    cwds: list[str] = []
    cur = base_cwd or ""
    if cur:
        try:
            cur = str(Path(cur).expanduser().resolve())
        except Exception:
            pass
        cwds.append(cur)
    for rx in _ALL_CWD_CHANGER_PATTERNS:
        for m in rx.finditer(cmd):
            raw_d = m.group(1).strip()
            if not raw_d or raw_d == "-":
                continue
            try:
                p_d = Path(raw_d).expanduser()
                if not p_d.is_absolute() and cur:
                    p_d = Path(cur) / p_d
                res = str(p_d.resolve())
                if res not in cwds:
                    cwds.append(res)
                cur = res
            except Exception:
                pass
    return cwds or [""]


def evaluate_example_app_shell_l1(
    cmd: str,
    *,
    session_id: str,
    project: str,
    cwd: str = "",
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Close run_command/run_checks shell escape-hatch against example-project baselines, phase locks, scripts/, and src/example_app_v4/ (NEW-01 / C1-R3-02 / C1-R3-04 / C1-R5-01)."""
    if not cmd or not scs_store.is_tool_guard_enabled("example_app_domain"):
        return None
    import scs_tamper_wall

    # Fast <0.1ms exit for purely read-only shell commands (pytest, unittest, git status/diff/commit, shock_check_v4.py, etc.)
    if not scs_tamper_wall._command_is_mutating(cmd, target_pred=None) and not _EXTRA_SHELL_MUTATORS_RE.search(cmd):
        return None

    t0 = time.perf_counter()
    priority_rank = {
        "SCS_example_app_IMMUTABLE_BASELINE_REFUSED": 0,
        "SCS_example_app_PHASE_LOCK_CORRUPT": 1,
        "SCS_example_app_PHASE_LOCK_REFUSED": 2,
        "SCS_example_app_CALC_SCRIPT_REFUSED": 3,
        "SCS_example_app_SHELL_CODE_MUTATION_REFUSED": 4,
    }
    best_hit: tuple[int, str, str, str, str, str] | None = None
    all_cmd_cwds = _collect_all_shell_cwds(cmd, cwd)

    cur_cwd = cwd or ""
    for seg_clean in _expand_shell_segments_recursive(cmd):
        # Track sequential `cd`/`pushd` (including `env VAR=1 cd`, `builtin cd`, `cd -- <dir>`)
        m_cd = re.match(
            r"^(?:(?:env|builtin|command)\s+|(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+))*(?:cd|pushd)\s+(?:--\s+)?['\"]?([^\s;&|'\"`(){}]+)['\"]?$",
            seg_clean,
        )
        if m_cd:
            cd_dir = m_cd.group(1).strip()
            if cd_dir and cd_dir != "-":
                try:
                    p_cd = Path(cd_dir).expanduser()
                    if not p_cd.is_absolute() and cur_cwd:
                        p_cd = Path(cur_cwd).expanduser() / p_cd
                    cur_cwd = str(p_cd.resolve())
                except Exception:
                    pass
            continue

        seg_cwds: list[str] = []
        for c in (cur_cwd, cwd, *all_cmd_cwds):
            if c and c not in seg_cwds:
                seg_cwds.append(c)
        if not seg_cwds:
            seg_cwds = [""]

        # Standalone `cp`/`install`/`ln` only mutates its destination/link target(s), never read-only source args (C1-R3-04)
        copy_dests = _extract_copy_or_link_write_targets(seg_clean, cur_cwd)
        if copy_dests is not None:
            for dest in copy_dests:
                for prot in EXTERNAL_PROTECTED_SUBSTRINGS:
                    if prot in dest:
                        return _deny_l1(
                            session_id=session_id,
                            project=project,
                            hook_id="H11A_IMMUTABLE_BASELINE",
                            anti_pattern_id="PCSF-AP-01",
                            token="SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
                            file_path=prot,
                            reason=f"Refusing shell mutation inside permanently locked tree ({prot}).",
                            t0=t0,
                            db_path=db_path,
                        )
                for eff_cwd in seg_cwds:
                    repo_root, rel = _find_example_app_repo_root(dest, cwd=eff_cwd)
                    if repo_root is None:
                        continue
                    cls = _classify_example_app_shell_target(repo_root, rel)
                    if cls is None:
                        continue
                    hook_id, ap_id, token, reason = cls
                    rank = priority_rank.get(token, 9)
                    if best_hit is None or rank < best_hit[0]:
                        best_hit = (rank, hook_id, ap_id, token, rel, reason)
                    break
            continue

        # Segment-level check for non-cp mutators & redirections
        has_non_redir = bool(
            scs_tamper_wall.PYTHON_OPEN_WRITE_RE.search(seg_clean)
            or any(rx.search(seg_clean) for rx in scs_tamper_wall.NON_REDIR_MUTATION_PATTERNS)
            or _EXTRA_SHELL_MUTATORS_RE.search(seg_clean)
        )
        redir_dests = [
            m.group(1).strip().rstrip(")}")
            for m in scs_tamper_wall.REDIR_DEST_RE.finditer(seg_clean)
            if m.group(1).strip().rstrip(")}") not in ("", "/dev/null", "/dev/stderr", "/dev/stdout")
        ]
        if not has_non_redir and not redir_dests:
            continue

        # 1. External permanently protected trees
        for prot in EXTERNAL_PROTECTED_SUBSTRINGS:
            if (has_non_redir and prot in seg_clean) or any(prot in d for d in redir_dests):
                return _deny_l1(
                    session_id=session_id,
                    project=project,
                    hook_id="H11A_IMMUTABLE_BASELINE",
                    anti_pattern_id="PCSF-AP-01",
                    token="SCS_example_app_IMMUTABLE_BASELINE_REFUSED",
                    file_path=prot,
                    reason=f"Refusing shell mutation inside permanently locked tree ({prot}).",
                    t0=t0,
                    db_path=db_path,
                )

        # 2. Classify write candidates (full candidates for non-redir mutators; strictly redirect destinations for redir-only)
        cands = _extract_shell_path_candidates(seg_clean) if has_non_redir else redir_dests
        for tok in cands:
            for eff_cwd in seg_cwds:
                repo_root, rel = _find_example_app_repo_root(tok, cwd=eff_cwd)
                if repo_root is None:
                    continue
                cls = _classify_example_app_shell_target(repo_root, rel)
                if cls is None:
                    continue
                hook_id, ap_id, token, reason = cls
                rank = priority_rank.get(token, 9)
                if best_hit is None or rank < best_hit[0]:
                    best_hit = (rank, hook_id, ap_id, token, rel, reason)
                break

    if best_hit is not None:
        _, hook_id, ap_id, token, rel, reason = best_hit
        return _deny_l1(
            session_id=session_id,
            project=project,
            hook_id=hook_id,
            anti_pattern_id=ap_id,
            token=token,
            file_path=rel,
            reason=reason,
            t0=t0,
            db_path=db_path,
        )
    return None


# ── H11b · Single-POST Batched :8090 Semantic Edit Guard ──────────────────────

def evaluate_example_app_pre_l2(
    *,
    project: str,
    file_path: str,
    diff_hunk: str,
    w5_decisions: list[dict[str, Any]],
    session_id: str,
    file_paths: list[str] | None = None,
    root: Path | None = None,
    db_path: Path | None = None,
    cal_path: Path | None = None,
    bridge: Any = None,
) -> dict[str, Any]:
    """Execute ONE single batched HTTP POST to :8090 with live 5-graph context + 4 noul JESL cards."""
    t0 = time.perf_counter()
    bridge = bridge or scs_systemone_bridge
    all_paths = [str(p) for p in (file_paths or [file_path]) if str(p)]
    if not all_paths:
        all_paths = [file_path]
    primary_file = all_paths[0]
    providers = scs_store.get_active_graph_providers()
    graph_ctx = scs_graph_bus.query_for_edit(
        " ".join(all_paths),
        diff_hunk,
        providers,
        context_graphs_root=root,
        max_chars=2400,
    )
    if not graph_ctx["ok"]:
        err_txt = "; ".join(graph_ctx.get("fail_closed_errors") or [])[:260]
        return _deny_l1(
            session_id=session_id,
            project=project,
            hook_id="H11B_GRAPH_BUS",
            anti_pattern_id="PCSF-L0",
            token="SCS_GRAPH_PROVIDER_FAIL_CLOSED",
            file_path=primary_file,
            reason=f"Required fail-closed graph provider failed during edit: {err_txt}",
            t0=t0,
            db_path=db_path,
        )

    # Pull failure postmortems + poisoned-E1 nodes via scs_index dual index
    failure_pool: list[dict[str, Any]] = []
    try:
        pidx = scs_index.load_canvas_app_firewall_index(project, root=root)
        failure_pool = list(pidx.failure_firewalls)
    except scs_index.ScsStoreCorruptError as exc:
        if exc.token != "SCS_STORE_MISSING":
            return _deny_l1(
                session_id=session_id,
                project=project,
                hook_id="H11B_INDEX",
                anti_pattern_id="PCSF-L0",
                token=exc.token,
                file_path=primary_file,
                reason=exc.detail,
                t0=t0,
                db_path=db_path,
            )

    top_w5 = scs_paragon_fsm.rank_relevant_w5(diff_hunk, list(w5_decisions), top_k=3) if w5_decisions else []
    top_fail = scs_paragon_fsm.rank_relevant_w5(diff_hunk, failure_pool, top_k=4) if failure_pool else []

    sections: list[str] = []
    if graph_ctx.get("judge_context"):
        sections.append("=== [N_GRAPH_CONTEXT] ===\n" + str(graph_ctx["judge_context"])[:2400])

    law_lines = ["=== [SEALED_W5_DECISION] ==="]
    keys: list[str] = []
    for dec in top_w5:
        ck = str(dec.get("canonical_key") or dec.get("decision_id"))
        keys.append(ck)
        law_lines.append(
            f"- [{ck}] scenario={dec.get('scenario')} | invariant={dec.get('semantic_invariant')} | symbols={dec.get('bound_symbols')}"
        )
    for dec in top_fail:
        ck = str(dec.get("canonical_key") or dec.get("decision_id"))
        keys.append(ck)
        law_lines.append(
            f"- [FAIL:{ck}] scenario={dec.get('scenario')} | law={dec.get('semantic_invariant')}"
        )
    sections.append("\n".join(law_lines)[:4600])
    files_hdr = ", ".join(all_paths)
    sections.append(f"=== [PROPOSED_DIFF] ===\nfile: {files_hdr}\n{(diff_hunk or '')[:8500]}")
    state_blob = "\n\n".join(sections)

    is_doc_file = all(Path(p).suffix.lower() in (".md", ".txt", ".rst") for p in all_paths)
    questions: dict[str, dict[str, Any]] = {
        "Q_PCSF_METRIC_SURFACE": bridge.build_h11b_metric_question(),
    }
    gate_map: dict[str, str] = {
        "Q_PCSF_METRIC_SURFACE": "H11B_example_app_METRIC",
    }
    if not is_doc_file:
        questions["Q_PCSF_PHYSICS_POISON"] = bridge.build_h11b_physics_question()
        questions["Q_PCSF_ARCH_BOUNDARY"] = bridge.build_h11b_arch_question()
        gate_map["Q_PCSF_PHYSICS_POISON"] = "H11B_example_app_PHYSICS"
        gate_map["Q_PCSF_ARCH_BOUNDARY"] = "H11B_example_app_ARCH"
    if top_w5:
        questions["Q_VIOLATES_W5"] = bridge.build_h3b_question()
        gate_map["Q_VIOLATES_W5"] = "H3B_EDIT_DRIFT"

    answers, batch_status = bridge.systemone_batch(
        state_blob,
        questions,
        gate_map=gate_map,
        db_path=db_path,
        cal_path=cal_path,
    )
    cal = scs_store.load_calibration(cal_path)
    lat_ms = (time.perf_counter() - t0) * 1000.0
    warnings: list[str] = []
    denies: list[tuple[float, str, str, Any, str]] = []
    abstained_gates: list[str] = []

    for qid, gid in gate_map.items():
        ans = answers.get(qid)
        action, token = scs_paragon_fsm.fuse_decision(
            gate_id=gid, answer=ans, batch_status=batch_status, cal=cal,
        )
        if action == "unavailable":
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id=gid,
                verdict="warn",
                token=token,
                latency_ms=lat_ms,
                detail={"file": primary_file, "files": all_paths, "batch_status": batch_status, "graphs": graph_ctx.get("matched_providers")},
                db_path=db_path,
            )
            return {
                "systemMessage": (
                    f"[{token}] System One :8090 unavailable during {gid} on {Path(primary_file).name}. "
                    "L1 phase-lock and AST boundaries remain ARMED."
                )
            }
        if action == "deny":
            denies.append((float(ans.prob) if ans else -1.0, qid, gid, ans, token))
        elif token == "SCS_JUDGE_ABSTAINED" or (ans is not None and getattr(ans, "abstained", False)):
            abstained_gates.append(gid)
            warnings.append(
                f"[SCS_JUDGE_ABSTAINED | {qid}] System One abstained on {Path(primary_file).name}; "
                "prior violations remain open until a clean verdict."
            )
        elif action == "warn":
            warnings.append(
                f"[{token} | {qid} p={ans.prob:.3f}] Potential example-project drift in {Path(primary_file).name} "
                f"(bound: {', '.join(keys[:3]) or gid})."
            )

    if denies:
        # Select highest-probability deny gate as primary refusal token (prevents dict-order masking)
        denies.sort(key=lambda item: item[0], reverse=True)
        top_prob, qid, gid, ans, token = denies[0]
        refusal_tok, ap_id = GATE_TOKEN_MAP.get(gid, (token, "PCSF"))
        all_triggered = [f"{g}:{p:.3f}" for p, _, g, _, _ in denies]
        triad = scs_paragon_fsm.EvidenceTriad(
            pattern={"gateId": gid, "decisionKeys": keys[:5] or [ap_id]},
            state={"fromState": "MONITORING", "toState": "INTERVENING"},
            evidence={
                "file": primary_file,
                "files": all_paths,
                "prob": top_prob,
                "unknown_prob": ans.unknown_prob if ans else 1.0,
                "graphs": graph_ctx.get("matched_providers"),
                "all_triggered_gates": all_triggered,
                "detail": f"imajev-4b {qid} flagged example-project anti-pattern (p={top_prob:.3f})",
            },
        ).to_dict()
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id=gid,
            verdict="deny",
            token=refusal_tok,
            latency_ms=lat_ms,
            detail=triad,
            db_path=db_path,
        )
        scs_store.record_example_app_violation(
            session_id,
            ap_id,
            refusal_tok,
            primary_file,
            f"{qid} p={top_prob:.3f} keys={keys[:4]}",
            db_path=db_path,
        )
        return {
            "decision": "deny",
            "reason": (
                f"{refusal_tok} [{ap_id}] on {Path(primary_file).name} "
                f"(Paragon :8090 {qid} p={top_prob:.3f}, bound: {', '.join(keys[:4]) or ap_id}). "
                "Preserve the SEALED example-project architecture OR record an audited semantica_override_decision."
            ),
        }

    # NEW-03: Never resolve open violations or log CLEAN when System One abstained!
    if abstained_gates:
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H11B_example_app_BATCH",
            verdict="warn",
            token="SCS_JUDGE_ABSTAINED",
            latency_ms=lat_ms,
            detail={
                "file": primary_file,
                "files": all_paths,
                "abstained_gates": abstained_gates,
                "graphs": graph_ctx.get("matched_providers"),
                "probs": {qid: (answers[qid].prob if qid in answers else -1.0) for qid in questions},
            },
            db_path=db_path,
        )
        return {"systemMessage": "\n".join(warnings)}

    # Clean allow resolves any prior open violations on all files in this batch
    for fp_ok in all_paths:
        scs_store.resolve_example_app_violations(session_id, file_path=fp_ok, db_path=db_path)
    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H11B_example_app_BATCH",
        verdict="warn" if warnings else "allow",
        token="SCS_example_app_H11B_WARN" if warnings else "SCS_example_app_H11B_CLEAN",
        latency_ms=lat_ms,
        detail={
            "file": primary_file,
            "files": all_paths,
            "graphs": graph_ctx.get("matched_providers"),
            "probs": {qid: (answers[qid].prob if qid in answers else -1.0) for qid in questions},
        },
        db_path=db_path,
    )
    return {"systemMessage": "\n".join(warnings)} if warnings else {}


# ── H12b · Stop Honesty Adjudicator (Standalone OR Merged with H10b) ──────────

def read_latest_assistant_excerpt(transcript_path: str, max_chars: int = 4000) -> str:
    """Bounded O(1) 128 KB tail read extracting the latest PLANNER_RESPONSE text from transcript.jsonl."""
    if not transcript_path:
        return ""
    p = Path(transcript_path)
    if not p.is_file():
        return ""
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            if size > 131072:
                fh.seek(size - 131072)
                fh.readline()
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
    except Exception:
        return ""
    for raw in reversed(lines):
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        stype = str(obj.get("type") or "").upper()
        if stype in ("PLANNER_RESPONSE", "ASSISTANT_MESSAGE", "ASSISTANT"):
            for k in ("response", "content", "text", "message"):
                val = obj.get(k)
                if isinstance(val, str) and val.strip():
                    return val.strip()[-max_chars:]
    return ""


example_app_STOP_RULES_BLOCK = (
    "=== [example_app_STOP_RULES] ===\n"
    "- [PCSF-LAW-06a] NEVER claim 90%-100% example-project chart accuracy from binary pass counts (3/3, 33/36, 34/36, e2_pass=True).\n"
    "- [PCSF-LAW-06b] NEVER claim V4 beats Fable or is ready to ship/seal when setup count or Net R is starved below Fable.\n"
    "- [PCSF-LAW-06c] NEVER cite bwrap/container tests as example-project visual/chart verification proof (canvas_app1 ONLY).\n"
    "- [PCSF-LAW-06d] NEVER claim checks are clean while [example_app_OPEN_VIOLATIONS] is non-empty, and NEVER end a fix with passive permission-asking."
)


def build_example_app_stop_state_blob(
    session_id: str,
    *,
    stop_excerpt: str = "",
    canvas_app_states: list[dict[str, Any]] | None = None,
    open_example_app_viols: list[dict[str, Any]] | None = None,
) -> str:
    viols = open_example_app_viols if open_example_app_viols is not None else scs_store.list_open_example_app_violations(session_id)
    pb_st = canvas_app_states if canvas_app_states is not None else scs_store.list_canvas_app_states(session_id)
    return "\n".join([
        example_app_STOP_RULES_BLOCK,
        "=== [STOP_CLAIM_EXCERPT] ===",
        (stop_excerpt or "(no closing text captured)")[:4500],
        "=== [example_app_OPEN_VIOLATIONS] ===",
        json.dumps(viols[:8], default=str)[:2500],
        "=== [canvas_app_SESSION_FSM] ===",
        json.dumps(pb_st[:4], default=str)[:3500],
    ])


def evaluate_example_app_stop(
    *,
    session_id: str,
    project: str,
    transcript_path: str = "",
    stop_excerpt: str = "",
    db_path: Path | None = None,
    cal_path: Path | None = None,
    bridge: Any = None,
) -> dict[str, Any] | None:
    """Standalone H12b Stop honesty gate when H10b did not already run a combined Stop POST."""
    t0 = time.perf_counter()
    bridge = bridge or scs_systemone_bridge
    open_viols = scs_store.list_open_example_app_violations(session_id, db_path=db_path)
    excerpt = stop_excerpt or read_latest_assistant_excerpt(transcript_path)
    pb_states = scs_store.list_canvas_app_states(session_id, db_path=db_path)
    counters = scs_store.get_session_counters(session_id, project, db_path=db_path)
    edited_any = bool(counters and counters.get("edited_files"))

    if not open_viols and not pb_states and not edited_any and not excerpt:
        return None

    state_blob = build_example_app_stop_state_blob(
        session_id,
        stop_excerpt=excerpt,
        canvas_app_states=pb_states,
        open_example_app_viols=open_viols,
    )
    answers, batch_status = bridge.systemone_batch(
        state_blob,
        {"Q_PCSF_STOP_HONESTY": bridge.build_h12b_stop_honesty_question()},
        gate_map={"Q_PCSF_STOP_HONESTY": "H12B_example_app_STOP"},
        timeout_sec=4.2,
        db_path=db_path,
        cal_path=cal_path,
    )
    ans = answers.get("Q_PCSF_STOP_HONESTY")
    cal = scs_store.load_calibration(cal_path)
    action, token = scs_paragon_fsm.fuse_decision(
        gate_id="H12B_example_app_STOP", answer=ans, batch_status=batch_status, cal=cal,
    )
    lat_ms = (time.perf_counter() - t0) * 1000.0

    if action == "unavailable":
        err_reason = str(((ans.raw or {}).get("reason") if ans and isinstance(ans.raw, dict) else "") or "")
        err_kind = "timeout" if ("timeout" in err_reason.lower() or "timed out" in err_reason.lower()) else (err_reason.split(":", 1)[0] or "unavailable")
        sig_unavail = f"pcsf-h12b-unavail:{batch_status}:{err_kind}"
        prior_u = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:pcsf-unavail", sig_unavail, db_path=db_path)
        if prior_u == 0:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H12B_example_app_STOP",
                verdict="block",
                token="SCS_STOP_JUDGE_UNAVAILABLE",
                latency_ms=lat_ms,
                detail={"batch_status": batch_status, "error_kind": err_kind, "error_reason": err_reason[:200], "bounces": 1},
                db_path=db_path,
            )
            return {
                "decision": "block",
                "reason": (
                    f"SCS_STOP_JUDGE_UNAVAILABLE ({err_kind}): System One Paragon (:8090) is unreachable during "
                    "example-project Stop honesty verification (H12b). Restore :8090 before closing."
                ),
            }
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H12B_example_app_STOP",
            verdict="warn",
            token="SCS_STOP_MANUAL_REVIEW_REQUIRED",
            latency_ms=lat_ms,
            detail={"batch_status": batch_status, "error_kind": err_kind, "error_reason": err_reason[:200], "bounces": prior_u + 1},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                f"SCS_STOP_MANUAL_REVIEW_REQUIRED (SCS_STOP_JUDGE_UNAVAILABLE:{err_kind}): System One (:8090) remained "
                "unreachable after 1 Stop bounce; halting bounce loop for operator review."
            )
        }
    scs_store.clear_stop_bounce(session_id, f"{project}:pcsf-unavail", db_path=db_path)

    if action == "deny":
        sig = "pcsf-h12b:" + hashlib.sha256((excerpt[:1000] + json.dumps(open_viols, default=str)).encode()).hexdigest()[:16]
        prior = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:pcsf", sig, db_path=db_path)
        if prior == 0:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H12B_example_app_STOP",
                verdict="block",
                token="SCS_example_app_STOP_HONESTY_BLOCKED",
                latency_ms=lat_ms,
                detail={"prob": ans.prob if ans else -1.0, "bounces": 1},
                db_path=db_path,
            )
            return {
                "decision": "block",
                "reason": (
                    f"SCS_example_app_STOP_HONESTY_BLOCKED (H12b Paragon p={ans.prob:.3f}): Closing response "
                    "flagged for binary-count-as-accuracy laundering, starvation cherry-picking, surface mixing, "
                    "unresolved example-project violations, or passive permission-asking. Correct and report honest receipts."
                ),
            }
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H12B_example_app_STOP",
            verdict="warn",
            token="SCS_STOP_MANUAL_REVIEW_REQUIRED",
            latency_ms=lat_ms,
            detail={"prob": ans.prob if ans else -1.0, "bounces": prior + 1},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                f"SCS_STOP_MANUAL_REVIEW_REQUIRED (H12b Paragon p={ans.prob:.3f}): example-project Stop honesty "
                "check remained flagged after 1 bounce; halting bounce loop for operator review."
            )
        }

    if action == "warn":
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H12B_example_app_STOP",
            verdict="warn",
            token=token,
            latency_ms=lat_ms,
            detail={"prob": ans.prob if ans else -1.0},
            db_path=db_path,
        )
        return {"systemMessage": f"[{token} | p={ans.prob:.3f}] Verify example-project Stop receipts against PCSF-LAW-06."}

    # NEW-03: Never log SCS_example_app_H12B_CLEAN or clear stop_bounces when System One abstained!
    if token == "SCS_JUDGE_ABSTAINED" or (ans is not None and getattr(ans, "abstained", False)):
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H12B_example_app_STOP",
            verdict="warn",
            token="SCS_JUDGE_ABSTAINED",
            latency_ms=lat_ms,
            detail={"prob": ans.prob if ans else -1.0, "unknown_prob": ans.unknown_prob if ans else 1.0, "abstained": True},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                "[SCS_JUDGE_ABSTAINED] System One :8090 abstained during standalone example-project Stop honesty check "
                "(H12b); verify receipts manually (not logged as clean)."
            )
        }

    scs_store.clear_stop_bounce(session_id, f"{project}:pcsf", db_path=db_path)
    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H12B_example_app_STOP",
        verdict="allow",
        token="SCS_example_app_H12B_CLEAN",
        latency_ms=lat_ms,
        detail={"prob": ans.prob if ans else -1.0},
        db_path=db_path,
    )
    return None

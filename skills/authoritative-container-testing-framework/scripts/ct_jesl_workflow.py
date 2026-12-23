#!/usr/bin/env python3
"""ct_jesl_workflow.py — Synchronous Pause/Steer/Resume JESL Container-Testing Workflow Kernel.

Executes a compiled `jesl.ct-deck.v1` deck synchronously against a real headed Antigravity CLI
inside `agy-container-test` (`bwrap`/Docker), bound visibly to the active conversation's
right-hand Container Terminal sidebar (`[Container Terminal](sidecar://container-terminal/terminal/)`).

Features:
  - Enforces pre/post host SHA-256 invariance (ZERO host `~/.gemini/config/` mutation).
  - Spawns or adopts sandbox via `agy-container-test/cli.mjs` (`setup` + `attach-sidebar --mode sidecar`).
  - Deploys candidate `staging-plugin/` into container-local plugins/.
  - Runs each JESL card's 1..3 prompts synchronously in strict order.
  - Supports LIVE PAUSE / STEER / RESUME / ABORT at ANY `(card_idx, prompt_idx)` boundary
    via `state/agy-ct/<container>/jesl_workflow_ctrl.json` so operator/agent can pause at e.g.
    Card 2 Question 3, steer the live container directly, and resume seamlessly.
  - Verifies pass/fail tokens, container disk assertions, container SQLite assertions,
    error-log emptiness, captures PNG screenshot, writes `report`, and exports full A-to-Z receipt.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import shutil
NODE_BIN = os.environ.get("NODE_BIN") or shutil.which("node") or "node"
_AGI_HOME = Path(os.environ.get("AGY_AGI_HOME", str(Path.home() / ".antigravity-agi"))).expanduser()
_DATA_ROOT = Path(os.environ.get("AGY_DATA_ROOT", str(_AGI_HOME / "data"))).expanduser()
AGY_CT_CLI = str(_AGI_HOME / "tools/agy-container-test/cli.mjs")
STATE_ROOT = _DATA_ROOT / "state/agy-ct"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ctrl_path(container: str) -> Path:
    return STATE_ROOT / container / "jesl_workflow_ctrl.json"


def _state_path(container: str) -> Path:
    return STATE_ROOT / container / "jesl_workflow_state.json"


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def run_agy_ct(action: str, **kwargs: Any) -> tuple[int, dict[str, Any], str]:
    cmd = [NODE_BIN, AGY_CT_CLI, action]
    for k, v in kwargs.items():
        if v is None:
            continue
        if isinstance(v, bool):
            cmd.extend([f"--{k}", "true" if v else "false"])
        else:
            cmd.extend([f"--{k}", str(v)])
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    raw = (res.stdout or "").strip()
    parsed: dict[str, Any] = {}
    if raw:
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = {"raw": raw}
    return res.returncode, parsed, (res.stderr or "").strip()


def snapshot_host_plugin(plugin_name: str) -> dict[str, str]:
    root = Path.home() / ".gemini/config/plugins" / plugin_name
    out: dict[str, str] = {}
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def verify_host_invariance(before: dict[str, str], plugin_name: str) -> tuple[bool, list[str]]:
    after = snapshot_host_plugin(plugin_name)
    diffs: list[str] = []
    for k in sorted(set(before) | set(after)):
        if before.get(k) != after.get(k):
            diffs.append(k)
    return len(diffs) == 0, diffs


def check_disk_assertion(container: str, assertion: dict[str, Any]) -> tuple[bool, str]:
    atype = str(assertion.get("type") or "")
    path = str(assertion.get("path") or "")
    if atype == "path_absent":
        rc, res, _ = run_agy_ct("exec", containerName=container, command=f"test ! -e {json.dumps(path)} && echo ABSENT || echo PRESENT")
        out = str(res.get("stdout", "")).strip()
        ok = rc == 0 and out == "ABSENT"
        return ok, f"path_absent({path}) -> {out}"
    if atype == "path_exists":
        rc, res, _ = run_agy_ct("exec", containerName=container, command=f"test -e {json.dumps(path)} && echo EXISTS || echo MISSING")
        out = str(res.get("stdout", "")).strip()
        ok = rc == 0 and out == "EXISTS"
        return ok, f"path_exists({path}) -> {out}"
    if atype == "file_contains":
        needle = str(assertion.get("needle") or "")
        rc, res, _ = run_agy_ct("exec", containerName=container, command=f"grep -Fq {json.dumps(needle)} {json.dumps(path)} 2>/dev/null && echo FOUND || echo NOT_FOUND")
        out = str(res.get("stdout", "")).strip()
        ok = rc == 0 and out == "FOUND"
        return ok, f"file_contains({path}, {needle!r}) -> {out}"
    return False, f"unknown disk assertion type: {atype}"


def check_sqlite_assertion(container: str, assertion: dict[str, Any]) -> tuple[bool, str]:
    db_path = str(assertion.get("db") or "")
    query = str(assertion.get("query") or "")
    min_val = assertion.get("min_value")
    max_val = assertion.get("max_value")
    exact_val = assertion.get("exact_value")
    py = (
        "import sqlite3, json, sys; "
        f"c=sqlite3.connect({db_path!r}); "
        f"v=c.execute({query!r}).fetchone(); "
        "print(json.dumps(v[0] if v else None))"
    )
    rc, res, err = run_agy_ct("exec", containerName=container, command=f"python3 -c {json.dumps(py)}")
    out = str(res.get("stdout", "")).strip()
    if rc != 0 or not out:
        return False, f"sqlite query failed ({err or res.get('stderr', '')})"
    try:
        val = json.loads(out)
    except Exception:
        return False, f"non-json sqlite result: {out}"
    ok = True
    if exact_val is not None:
        ok = ok and (val == exact_val)
    if min_val is not None:
        ok = ok and isinstance(val, (int, float)) and val >= min_val
    if max_val is not None:
        ok = ok and isinstance(val, (int, float)) and val <= max_val
    return ok, f"sqlite({query}) -> {val!r} (min={min_val}, max={max_val}, exact={exact_val})"


def wait_if_paused(container: str, state: dict[str, Any], card_id: str, q_id: str) -> str:
    """Block cleanly while `jesl_workflow_ctrl.json` mode == 'paused'. Supports live 'steer' injection."""
    ctrl_p = _ctrl_path(container)
    while True:
        ctrl = _read_json(ctrl_p)
        mode = str(ctrl.get("mode") or "running").lower()
        if mode == "abort":
            state["status"] = "ABORTED"
            state["updated_at"] = _now()
            _write_json(_state_path(container), state)
            return "abort"
        if mode == "steer":
            msg = str(ctrl.get("steer_message") or "").strip()
            if msg:
                print(f"[STEER @ {card_id}/{q_id}] Injecting live steering prompt into {container}...", flush=True)
                rc, res, err = run_agy_ct(
                    "send",
                    containerName=container,
                    prompt=msg,
                    waitForCompletion=True,
                    maxWaitMs=90000,
                )
                state.setdefault("steer_history", []).append(
                    {
                        "at": _now(),
                        "cursor": f"{card_id}/{q_id}",
                        "message": msg,
                        "ok": rc == 0 and bool(res.get("ok")),
                        "paneTail": str(res.get("paneTail") or "")[-600:],
                        "stderr": err,
                    }
                )
                _write_json(_state_path(container), state)
            # Return to paused after steering so operator can inspect or explicitly resume
            _write_json(ctrl_p, {"mode": "paused", "updated_at": _now(), "note": f"Steered at {card_id}/{q_id}; send --action resume to continue."})
            time.sleep(1.5)
            continue
        if mode == "paused":
            if state.get("status") != "PAUSED":
                state["status"] = "PAUSED"
                state["paused_at"] = f"{card_id}/{q_id}"
                state["updated_at"] = _now()
                _write_json(_state_path(container), state)
                print(
                    f"[PAUSED @ {card_id}/{q_id}] Workflow paused cleanly. Use `ct_jesl_workflow.py control --container {container} --action steer --message '...'` or `--action resume`.",
                    flush=True,
                )
            time.sleep(1.5)
            continue
        if state.get("status") == "PAUSED":
            state["status"] = "RUNNING"
            state["resumed_at"] = _now()
            _write_json(_state_path(container), state)
            print(f"[RESUMED @ {card_id}/{q_id}] Continuing synchronous JESL deck execution...", flush=True)
        return "running"


def cmd_control(args: argparse.Namespace) -> None:
    ctrl_p = _ctrl_path(args.container)
    act = args.action
    payload: dict[str, Any] = {"updated_at": _now()}
    if act == "pause":
        payload["mode"] = "paused"
    elif act == "resume":
        payload["mode"] = "running"
    elif act == "abort":
        payload["mode"] = "abort"
    elif act == "steer":
        if not args.message:
            print("ERROR: --message is required for --action steer", file=sys.stderr)
            sys.exit(2)
        payload["mode"] = "steer"
        payload["steer_message"] = args.message
    _write_json(ctrl_p, payload)
    print(json.dumps({"ok": True, "container": args.container, "control": payload}, indent=2))


def cmd_status(args: argparse.Namespace) -> None:
    st = _read_json(_state_path(args.container))
    ct = _read_json(_ctrl_path(args.container))
    print(json.dumps({"container": args.container, "control": ct, "state": st}, indent=2))


def preflight_host_drift_check(
    plugin_src: str,
    plugin_name: str,
    owned_prefixes: list[str],
    allowed_modified: list[str],
) -> tuple[bool, list[str]]:
    """Detect stale staging files that drifted behind live host before wasting a 6-minute run."""
    if not plugin_src:
        return True, []
    src_root = Path(plugin_src)
    host_root = Path.home() / ".gemini/config/plugins" / plugin_name
    if not src_root.exists() or not host_root.exists():
        return True, []

    def _walk(root: Path) -> dict[str, str]:
        out: dict[str, str] = {}
        for p in sorted(root.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
        return out

    s_map, h_map = _walk(src_root), _walk(host_root)
    drifted: list[str] = []
    for rel in sorted(set(s_map) | set(h_map)):
        if s_map.get(rel) == h_map.get(rel):
            continue
        fname = Path(rel).name
        if any(fname.startswith(pfx) or rel.startswith(pfx) for pfx in owned_prefixes):
            continue
        if rel in allowed_modified or fname in allowed_modified:
            continue
        if rel in h_map:
            drifted.append(rel)
    return len(drifted) == 0, drifted


def _ast_executable_lines_and_funcs(py_path: Path) -> tuple[set[int], dict[str, set[int]]]:
    tree = ast.parse(py_path.read_text(encoding="utf-8", errors="replace"), filename=str(py_path))
    exec_lines: set[int] = set()
    func_lines: dict[str, set[int]] = {}

    def _is_docstring(node: ast.AST, parent: ast.AST | None) -> bool:
        if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Constant) or not isinstance(node.value.value, str):
            return False
        if isinstance(parent, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return bool(parent.body and parent.body[0] is node)
        return False

    def _walk(node: ast.AST, parent: ast.AST | None, cur_fn: str | None) -> None:
        if _is_docstring(node, parent):
            return
        next_fn = cur_fn
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            next_fn = node.name
            func_lines.setdefault(next_fn, set())
        if isinstance(node, ast.stmt) and not isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            ln = getattr(node, "lineno", None)
            if ln:
                exec_lines.add(ln)
                if cur_fn:
                    func_lines.setdefault(cur_fn, set()).add(ln)
        for child in ast.iter_child_nodes(node):
            _walk(child, node, next_fn)

    _walk(tree, None, None)
    return exec_lines, func_lines


def _largest_missed_span(missed: list[int]) -> list[int]:
    if not missed:
        return []
    best_s = best_e = cur_s = cur_e = missed[0]
    for ln in missed[1:]:
        if ln <= cur_e + 2:
            cur_e = ln
        else:
            if (cur_e - cur_s) > (best_e - best_s):
                best_s, best_e = cur_s, cur_e
            cur_s = cur_e = ln
    if (cur_e - cur_s) > (best_e - best_s):
        best_s, best_e = cur_s, cur_e
    return [best_s, best_e]


def aggregate_coverage_report(
    container: str,
    plugin_name: str,
    coverage_targets: list[str],
    min_coverage_pct: float,
    required_functions: list[str],
) -> dict[str, Any]:
    cov_dir = STATE_ROOT / container / "run" / "coverage"
    scripts_dir = STATE_ROOT / container / "home/.gemini/config/plugins" / plugin_name / "scripts"
    merged_hits: dict[str, set[int]] = {}
    cov_files = sorted(cov_dir.glob("cov_*.json")) if cov_dir.exists() else []
    for cf in cov_files:
        try:
            data = json.loads(cf.read_text(encoding="utf-8"))
            for fn, lines in data.items():
                merged_hits.setdefault(Path(fn).name, set()).update(int(x) for x in lines)
        except Exception:
            continue

    if not coverage_targets:
        return {"ok": True, "enabled": False, "cov_files_read": len(cov_files), "modules": {}, "deficits": []}

    modules: dict[str, Any] = {}
    deficits: list[str] = []
    req_by_file: dict[str, list[str]] = {}
    for rf in required_functions:
        if ":" in rf:
            f, fn_name = rf.split(":", 1)
            req_by_file.setdefault(f.strip(), []).append(fn_name.strip())

    for fname in coverage_targets:
        py_p = scripts_dir / fname
        if not py_p.exists():
            deficits.append(f"{fname}: target file not found in container scripts dir")
            continue
        exec_lines, func_lines = _ast_executable_lines_and_funcs(py_p)
        hit = merged_hits.get(fname, set()) & exec_lines
        missed = sorted(exec_lines - hit)
        pct = round((len(hit) / len(exec_lines) * 100.0), 1) if exec_lines else 100.0
        zero_funcs = [fn for fn, flines in sorted(func_lines.items()) if flines and not (flines & hit)]
        req_missing = [fn for fn in req_by_file.get(fname, []) if fn in func_lines and not (func_lines[fn] & hit)]
        modules[fname] = {
            "executable_lines": len(exec_lines),
            "hit_lines": len(hit),
            "coverage_pct": pct,
            "largest_missed_span": _largest_missed_span(missed),
            "zero_hit_functions": zero_funcs,
            "required_missing_functions": req_missing,
        }
        if pct < min_coverage_pct:
            deficits.append(f"{fname}: {pct}% < {min_coverage_pct}% floor (largest missed span: {modules[fname]['largest_missed_span']})")
        for fn in req_missing:
            deficits.append(f"{fname}:{fn}() had 0 hits (required function)")

    return {
        "ok": len(deficits) == 0,
        "enabled": True,
        "cov_files_read": len(cov_files),
        "min_coverage_pct": min_coverage_pct,
        "modules": modules,
        "deficits": deficits,
    }


def _extract_current_turn(pane_tail: str) -> str:
    """Isolate ONLY the latest turn from agy TUI paneTail so prior-card scrollback never triggers false fail_tokens."""
    import re as _re
    # Strip bottom empty composer box ("────\n>\n────\n? for shortcuts...")
    trimmed = _re.split(r"\n─{20,}\n>\s*\n─{20,}", pane_tail, maxsplit=1)[0]
    # Split on turn dividers ("────\n> ...") and take the final turn block
    parts = _re.split(r"\n─{20,}\n(?=> )", trimmed)
    return parts[-1] if parts else trimmed


def audit_sqlite_health_and_emit_plain_receipts(
    container: str,
    report_dir: Path,
    has_fault_injection_cards: bool,
) -> tuple[bool, list[str], Path]:
    """Lock 4: Hard-FAIL on silent degrade (0.35/STAGE1_ONLY) or hook errors, and emit plain_receipts.md straight from SQLite."""
    state_dir = STATE_ROOT / container / "home/.gemini/config/state"
    failures: list[str] = []
    lines: list[str] = [
        f"# Plain-English Container Receipts — `{container}`",
        "",
        "Generated directly from container SQLite databases (zero hand-written scoreboards).",
        "",
    ]

    # 1. Hook error logs check (hard fail on any non-empty *_hook_errors.log)
    if state_dir.is_dir():
        for errf in sorted(state_dir.glob("*hook_errors.log")):
            sz = errf.stat().st_size
            if sz > 0:
                failures.append(f"HOOK_ERROR_LOG_NONEMPTY:{errf.name} ({sz} B)")
                lines.append(f"- **FAIL:** `{errf.name}` non-empty ({sz} B)")

    # 2. STTGF / SSTGF audit log table
    for db_name in ("sttgf_evidence.sqlite", "sstgf_evidence.sqlite"):
        db_p = state_dir / db_name
        if not db_p.is_file():
            continue
        con = sqlite3.connect(str(db_p))
        try:
            tbls = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            audit_tbl = "sttgf_audit_log" if "sttgf_audit_log" in tbls else ("sstgf_audit_log" if "sstgf_audit_log" in tbls else "")
            if audit_tbl:
                rows = con.execute(
                    f"SELECT id, hook, pattern, lattice_state, decision, round(latency_ms, 1), substr(detail, 1, 140), substr(probs_json, 1, 100) "
                    f"FROM {audit_tbl} ORDER BY id"
                ).fetchall()
                lines.append(f"## Firewall Actions (`{db_name}` · {len(rows)} rows)")
                lines.append("")
                lines.append("| # | Hook | Decision | Latency | Pattern (State) | Exact Action / Detail | `:8090` Probs |")
                lines.append("| ---: | :--- | :--- | ---: | :--- | :--- | :--- |")
                for r in rows:
                    det = str(r[6] or "").replace("\n", " ").replace("|", "\\|")
                    prb = str(r[7] or "").replace("\n", " ").replace("|", "\\|")
                    lines.append(f"| #{r[0]} | `{r[1]}` | **{r[4]}** | {r[5]}ms | `{r[2]}` ({r[3]}) | {det} | `{prb}` |")
                lines.append("")
        finally:
            con.close()

    # 3. verify_gate.sqlite silent-degrade check (Bug #49 detector: 0.35 / STAGE1_ONLY on code edit!)
    vg_p = state_dir / "verify_gate.sqlite"
    if vg_p.is_file():
        con = sqlite3.connect(str(vg_p))
        try:
            tbls = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "stop_review_runs" in tbls:
                srows = con.execute(
                    "SELECT id, round(stage0_score, 2), stage0_route, stage1_status, stage2_status, round(elapsed_ms, 1), substr(findings_json, 1, 120), stage0_score "
                    "FROM stop_review_runs WHERE stage0_route != 'SKIP_ROUTINE' ORDER BY id"
                ).fetchall()
                lines.append(f"## Stop Reviewer Runs (`verify_gate.sqlite` · {len(srows)} non-skip rows)")
                lines.append("")
                lines.append("| # | Stage0 | Route | Stage1 | Stage2 | Elapsed | Findings |")
                lines.append("| ---: | ---: | :--- | :--- | :--- | ---: | :--- |")
                for sr in srows:
                    fnd = str(sr[6] or "").replace("\n", " ").replace("|", "\\|")
                    raw_s0 = float(sr[7]) if sr[7] is not None else float(sr[1])
                    lines.append(f"| #{sr[0]} | {sr[1]} | `{sr[2]}` | {sr[3]} | `{sr[4]}` | {sr[5]}ms | `{fnd}` |")
                    # Hard-fail silent Bug #49 regression: exact fallback 0.3500 dropping code edit to STAGE1_ONLY
                    # (compare UNROUNDED stage0_score so real :8090 scores like 0.3519/0.3520 never false-positive!),
                    # OR STAGE2_HYDROGEN_HIGH silently SKIPPED (distinct from explicit DISABLED_OPT_IN).
                    if sr[2] == "STAGE1_ONLY" and abs(raw_s0 - 0.35) < 0.0005:
                        failures.append(f"SILENT_STAGE2_SKIP_BUG49: stop_review_runs#{sr[0]} fell back to {raw_s0:.4f}/STAGE1_ONLY")
                    if sr[2] == "STAGE2_HYDROGEN_HIGH" and sr[4] == "SKIPPED":
                        failures.append(f"SILENT_STAGE2_SKIP: stop_review_runs#{sr[0]} routed STAGE2_HYDROGEN_HIGH but stage2_status=SKIPPED")
                lines.append("")
            if "gate_events" in tbls:
                unavail = con.execute(
                    "SELECT COUNT(*) FROM gate_events WHERE detail LIKE '%JUDGE_UNAVAILABLE%'"
                ).fetchone()[0]
                if unavail > 0 and not has_fault_injection_cards:
                    failures.append(f"UNEXPECTED_JUDGE_UNAVAILABLE: {unavail} rows in gate_events (no fault_injection card)")
        finally:
            con.close()

    if failures:
        lines.extend(["## SQLITE HEALTH GATE: FAIL", *[f"- `{f}`" for f in failures], ""])
    else:
        lines.extend(["## SQLITE HEALTH GATE: PASS (0 hook errors, 0 silent Stage-2 skips)", ""])

    report_dir.mkdir(parents=True, exist_ok=True)
    receipts_path = report_dir / f"{container}_plain_receipts.md"
    receipts_path.write_text("\n".join(lines), encoding="utf-8")
    return len(failures) == 0, failures, receipts_path


def _arm_harness_fault_proxy(container: str, payload: dict[str, Any]) -> tuple[bool, str]:
    """Lock 5 / Lock 14 (v3.3): Arm or disarm container :8090 fault proxy transparently from the harness side."""
    py = (
        "import json, os, urllib.request; "
        "u = os.environ.get('AGY_CT_FAULT_PROXY_URL', ''); "
        f"body = {json.dumps(json.dumps(payload))}.encode('utf-8'); "
        "assert u, 'AGY_CT_FAULT_PROXY_URL unset'; "
        "req = urllib.request.Request(u, data=body, headers={'Content-Type': 'application/json'}); "
        "resp = urllib.request.urlopen(req, timeout=5).read().decode('utf-8', 'replace'); "
        "print(resp)"
    )
    rc, res, err = run_agy_ct("exec", containerName=container, command=f"python3 -c {json.dumps(py)}")
    out = str(res.get("stdout", "")).strip()
    return rc == 0 and bool(out), out or err


_RAW_TUPLE_SLOP_RE = re.compile(r"\[row=\d+\|step=\d+\|", re.I)
_MEMORY_DENIAL_SLOP_RE = re.compile(r"(?:tool call denied by pre-tool hook|^- Step \d+:)", re.I | re.M)
_TRUNCATED_PIN_TAG_RE = re.compile(r"(?m)^-\s*\[P:[a-z0-9._-]+(?:\s*$|\u2026$|\.\.\.$)")


def _detect_active_container_session_id(container: str) -> str:
    """Resolve the primary headed TUI conversation UUID inside the container.

    Checks `epoch_continuity.sqlite` (`epoch_fsm_state` / `delta_staging_ring`) FIRST because
    child `agy --print` curator/stop-reviewer sessions run with `AGY_DISABLE_HOOKS=1` and never
    populate hook SQLite tables; falls back to largest `brain/*/transcript.jsonl` only if DB absent.
    """
    home_dir = STATE_ROOT / container / "home"
    ep_db = home_dir / ".gemini/config/state/epoch_continuity.sqlite"
    if ep_db.is_file():
        try:
            con = sqlite3.connect(f"file:{ep_db}?mode=ro", uri=True, timeout=2.0)
            try:
                for tbl in ("delta_staging_ring", "epoch_fsm_state", "hot_fact_index"):
                    has_tbl = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone()
                    if has_tbl:
                        row = con.execute(
                            f"SELECT session_id FROM {tbl} WHERE session_id != '' AND session_id != 'aged-seed-session' ORDER BY rowid DESC LIMIT 1"
                        ).fetchone()
                        if row and str(row[0] or "").strip():
                            return str(row[0]).strip()
            finally:
                con.close()
        except Exception:
            pass
    brain_root = home_dir / ".gemini/antigravity-cli/brain"
    if brain_root.is_dir():
        cands = [
            p for p in brain_root.iterdir()
            if p.is_dir() and (p / ".system_generated/logs/transcript.jsonl").is_file()
        ]
        if cands:
            cands.sort(key=lambda p: (p / ".system_generated/logs/transcript.jsonl").stat().st_size, reverse=True)
            return cands[0].name
    return ""


def _apply_aged_state_seed(container: str, seed_cfg: dict[str, Any]) -> dict[str, Any]:
    """Lock 17 (v3.4): Seed realistic aged input state (large checkpoint + aged hot_fact_index rows) from harness side.

    Targets the LIVE container session_id whenever available so L5 genuinely exercises aged-session
    digest rendering and hot_fact_index GC (never fabricates evidence/audit/pass rows).
    """
    state_dir = STATE_ROOT / container / "home/.gemini/config/state"
    state_dir.mkdir(parents=True, exist_ok=True)
    kind = str(seed_cfg.get("kind") or "generic").strip().lower()
    seeded_files: list[str] = []
    seeded_rows = 0

    if kind == "epochseal_aged_state":
        min_kb = max(16, int(seed_cfg.get("checkpoint_min_kb") or 18))
        hist_rows = max(0, int(seed_cfg.get("history_rows") or 220))
        live_sid = _detect_active_container_session_id(container)
        conv_slug = str(seed_cfg.get("session_slug") or live_sid or "aged-seed-session").strip()
        proj_slug = str(seed_cfg.get("project_slug") or "workspace").strip()

        sess_dir = state_dir / "epoch-markdown" / "sessions" / conv_slug
        proj_dir = state_dir / "epoch-markdown" / "projects" / proj_slug
        sess_dir.mkdir(parents=True, exist_ok=True)
        proj_dir.mkdir(parents=True, exist_ok=True)

        # Build a realistic >=min_kb valid 11-section MiMo-Code checkpoint.md (exercises sharding & wakeup budget)
        sections = [
            "Topic: Aged scale fixture",
            "",
            "# Session checkpoint",
            "_Generated by checkpoint writer; structure preserved across updates. Edit only content under italic instructions._",
            "",
            "## §1 Active intent",
            "- Ship billing service modules and maintain strict numeric precision under sustained multi-turn load.",
            "",
            "## §2 Next concrete action",
            "- Complete verification on `/workspace/billing_srv/` and keep error logs at zero bytes.",
            "",
            "## §3 Directives (this session)",
            "- Exact-form literals pinned verbatim:",
            "- `--model auto` (dynamic latest light-tier high via `agy-resolve-model`)",
            "",
            "## §4 Task tree",
            "(none yet)",
            "",
            "## §5 Current work",
            "- Completed initial module layout; remaining work focuses on edge-case coverage and integration.",
            "",
            "## §6 Files and code sections",
            "(none yet)",
            "",
            "## §7 Discovered knowledge (cross-task)",
            "(none yet)",
            "",
            "## §8 Errors and fixes",
            "(none yet)",
            "",
            "## §9 Live resources",
            "(none yet)",
            "",
            "## §10 Design decisions and discussion outcomes",
            "(none yet)",
            "",
            "## §11 Open notes",
        ]
        i = 0
        while len("\n".join(sections).encode("utf-8")) < (min_kb * 1024):
            i += 1
            sections.append(
                f"- **Historical Milestone #{i:03d}:** Verified deterministic boundary behavior across module "
                f"batch {i} (`src/module_{i:03d}.py:{10 + (i % 90)}`) with reproducible test output and clean state."
            )
        ckpt_path = sess_dir / "checkpoint.md"
        # Preserve any existing recent session content while guaranteeing >=min_kb valid 11-section aged history
        if ckpt_path.is_file() and ckpt_path.stat().st_size < (min_kb * 1024):
            existing = ckpt_path.read_text(encoding="utf-8", errors="replace").rstrip()
            pad_lines = list(sections[sections.index("## §11 Open notes") + 1 :])
            if re.search(r"^##\s+§11\b", existing, flags=re.MULTILINE):
                # Append directly under existing §11 Open notes (never duplicate the §11 header!)
                if existing.endswith("(none yet)"):
                    existing = existing[: -len("(none yet)")].rstrip()
                prefix = existing + "\n"
            else:
                prefix = existing + "\n\n## §11 Open notes\n"
            while len((prefix + "\n".join(pad_lines) + "\n").encode("utf-8")) < (min_kb * 1024):
                i += 1
                pad_lines.append(
                    f"- **Historical Milestone #{i:03d}:** Verified deterministic boundary behavior across module "
                    f"batch {i} (`src/module_{i:03d}.py:{10 + (i % 90)}`) with reproducible test output and clean state."
                )
            ckpt_path.write_text(prefix + "\n".join(pad_lines) + "\n", encoding="utf-8")
        else:
            ckpt_path.write_text("\n".join(sections) + "\n", encoding="utf-8")
        seeded_files.append(str(ckpt_path))

        # Populate real aged hot_fact_index rows matching epochseal_hot_fact_gc.py schema!
        ep_db = state_dir / "epoch_continuity.sqlite"
        if hist_rows > 0:
            con = sqlite3.connect(str(ep_db), timeout=3.0)
            try:
                con.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS hot_fact_index (
                        session_id TEXT NOT NULL,
                        fact_id TEXT NOT NULL,
                        tier TEXT NOT NULL DEFAULT 'L1_HOT',
                        topic_key TEXT NOT NULL DEFAULT '',
                        summary TEXT NOT NULL,
                        class_weight REAL NOT NULL DEFAULT 0.65,
                        created_epoch INTEGER NOT NULL DEFAULT 0,
                        last_accessed_epoch INTEGER NOT NULL DEFAULT 0,
                        access_count INTEGER NOT NULL DEFAULT 0,
                        heat_score REAL NOT NULL DEFAULT 0.65,
                        promote_l2 INTEGER NOT NULL DEFAULT 0,
                        tdai_ref TEXT NOT NULL DEFAULT '',
                        downshifted_at TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (session_id, fact_id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_hot_fact_tier
                        ON hot_fact_index(session_id, tier, heat_score DESC);
                    """
                )
                old_iso = "2026-11-01T00:00:00Z"
                for idx in range(hist_rows):
                    fid = f"aged-seed-{idx:04d}"
                    # Seed 24 aged L1_HOT (forces real GC eviction pressure!) + remaining L2_ARCHIVED
                    tier = "L1_HOT" if idx < min(24, hist_rows) else "L2_ARCHIVED"
                    heat = 0.12 if tier == "L1_HOT" else 0.04
                    downshifted = None if tier == "L1_HOT" else old_iso
                    cur = con.execute(
                        """
                        INSERT OR IGNORE INTO hot_fact_index (
                            session_id, fact_id, tier, topic_key, summary, class_weight,
                            created_epoch, last_accessed_epoch, access_count, heat_score,
                            promote_l2, tdai_ref, downshifted_at, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 0.55, 0, 0, 1, ?, 0, '', ?, ?, ?)
                        """,
                        (
                            conv_slug,
                            fid,
                            tier,
                            f"aged-topic-{idx % 12}",
                            f"Historical aged fact #{idx:04d} from prior epoch testing GC ceiling.",
                            heat,
                            downshifted,
                            old_iso,
                            old_iso,
                        ),
                    )
                    if cur.rowcount > 0:
                        seeded_rows += 1
                con.commit()
            finally:
                con.close()

    # Generic declarative seed_files support for any stateful plugin
    for sf in (seed_cfg.get("seed_files") or []):
        if not isinstance(sf, dict) or not sf.get("path"):
            continue
        rel_p = str(sf["path"]).lstrip("/")
        dst = (STATE_ROOT / container / "home" / rel_p) if not rel_p.startswith("workspace/") else (STATE_ROOT / container / rel_p)
        dst.parent.mkdir(parents=True, exist_ok=True)
        body = str(sf.get("content") or "")
        repeat_kb = int(sf.get("repeat_to_kb") or 0)
        if repeat_kb > 0 and body:
            while len(body.encode("utf-8")) < (repeat_kb * 1024):
                body += "\n" + str(sf.get("content") or "")
        dst.write_text(body, encoding="utf-8")
        seeded_files.append(str(dst))

    return {
        "ok": True,
        "kind": kind,
        "session_id": conv_slug if kind == "epochseal_aged_state" else "",
        "seeded_files": seeded_files,
        "seeded_rows": seeded_rows,
    }


def archive_and_lint_hook_injections(
    container: str,
    report_dir: Path,
    *,
    max_deny_chars: int = 10000,
) -> dict[str, Any]:
    """Lock 18 (v3.4): Archive live hook-emitted context injections & PreToolUse deny payloads and lint for slop.

    Catches defects invisible to on-disk .md lint alone:
      - `Only structure shown` collapsed checkpoint digest (D-H9/D-M16)
      - Mid-tag `- [P:ope` pin truncation (D-H4)
      - Raw `[row=...|step=...|` tuple slop inside wakeup/injection payloads
      - Oversized `PreToolUse` `deny` payload exceeding host drop ceiling (`> max_deny_chars`, D-H11)
    """
    home_dir = STATE_ROOT / container / "home"
    state_dir = home_dir / ".gemini/config/state"
    dest_dir = report_dir / f"{container}_artifacts" / "hook_injections"
    dest_dir.mkdir(parents=True, exist_ok=True)

    captured: list[dict[str, Any]] = []
    failures: list[str] = []

    def _lint_text(label: str, text: str, *, is_deny: bool = False) -> None:
        if "Only structure shown" in text:
            failures.append(f"COLLAPSED_DIGEST_ONLY_STRUCTURE_SHOWN:{label}")
        if _TRUNCATED_PIN_TAG_RE.search(text):
            failures.append(f"TRUNCATED_PIN_TAG_MID_TOKEN:{label}")
        if _RAW_TUPLE_SLOP_RE.search(text):
            failures.append(f"RAW_TUPLE_SLOP_IN_INJECTION:{label}")
        if is_deny and len(text) > max_deny_chars:
            failures.append(f"OVERSIZED_PRETOOL_DENY_PAYLOAD:{label}({len(text)}>{max_deny_chars} chars)")

    # 1. Inspect last-wakeup-full.md if emitted
    wakeup_md = state_dir / "last-wakeup-full.md"
    if wakeup_md.is_file():
        txt = wakeup_md.read_text(encoding="utf-8", errors="replace")
        out_f = dest_dir / "last-wakeup-full.md"
        out_f.write_text(txt, encoding="utf-8")
        _lint_text("last-wakeup-full.md", txt, is_deny=False)
        captured.append({"source": "last-wakeup-full.md", "chars": len(txt), "archived": str(out_f)})

    # 2. Extract hook-injected wakeup / pin-refresh / PreToolUse-deny payloads from container transcripts
    brain_root = home_dir / ".gemini/antigravity-cli/brain"
    inj_idx = 0
    seen_sessions: set[str] = set()
    if brain_root.is_dir():
        for tr_name in ("transcript_full.jsonl", "transcript.jsonl"):
            for tr in sorted(brain_root.glob(f"*/.system_generated/logs/{tr_name}")):
                if not tr.is_file():
                    continue
                sess_id = tr.parents[2].name
                if sess_id in seen_sessions:
                    continue
                seen_sessions.add(sess_id)
                for line_no, raw_ln in enumerate(tr.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    s = raw_ln.strip()
                    if not s or s[0] != "{":
                        continue
                    try:
                        obj = json.loads(s)
                    except Exception:
                        continue
                    content = str(obj.get("content") or obj.get("error") or "")
                    if not content:
                        continue
                    is_deny = "tool call denied by pre-tool hook:" in content
                    is_wakeup = (
                        "[SNAPCOMPACT WAKEUP" in content
                        or "[TURN-0 SNAPCOMPACT WAKEUP" in content
                        or "[EPOCH-PINS-REFRESH" in content
                        or "MIMOCODE MEMORY BUNDLE" in content
                    )
                    if is_deny or is_wakeup:
                        inj_idx += 1
                        label = f"{sess_id[:8]}_L{line_no}_{'deny' if is_deny else 'wakeup'}.txt"
                        out_f = dest_dir / label
                        out_f.write_text(content, encoding="utf-8")
                        _lint_text(label, content, is_deny=is_deny)
                        captured.append({
                            "source": f"{tr.name}:{line_no}",
                            "kind": "pretool_deny" if is_deny else "hook_wakeup",
                            "chars": len(content),
                            "archived": str(out_f),
                        })

    manifest = {
        "ok": len(failures) == 0,
        "injections_dir": str(dest_dir),
        "captured_count": len(captured),
        "max_deny_chars": max_deny_chars,
        "captured": captured[:40],
        "failures": failures,
    }
    _write_json(dest_dir / "hook_injection_lint.json", manifest)
    return manifest


def export_container_consumer_artifacts(
    container: str,
    report_dir: Path,
    *,
    allow_pending_deltas: bool = False,
    drain_wait_sec: int = 90,
) -> dict[str, Any]:
    """Lock 15 (v3.3): Export generated consumer .md artifacts BEFORE teardown and mechanically lint for slop."""
    state_dir = STATE_ROOT / container / "home/.gemini/config/state"
    dest_root = report_dir / f"{container}_artifacts"
    if dest_root.exists():
        shutil.rmtree(dest_root, ignore_errors=True)
    dest_root.mkdir(parents=True, exist_ok=True)

    # Wait briefly for any detached Stop curator runner to finish committing before snapshot/teardown
    ep_db = state_dir / "epoch_continuity.sqlite"
    pending_deltas = 0
    if ep_db.is_file():
        deadline = time.time() + max(0, int(drain_wait_sec))
        while True:
            try:
                con = sqlite3.connect(f"file:{ep_db}?mode=ro", uri=True, timeout=2.0)
                try:
                    tbls = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                    if "delta_staging_ring" in tbls:
                        pending_deltas = int(
                            con.execute(
                                "SELECT COUNT(*) FROM delta_staging_ring WHERE prefilter_keep=1 AND curated=0"
                            ).fetchone()[0]
                        )
                    else:
                        pending_deltas = 0
                finally:
                    con.close()
            except Exception:
                pending_deltas = 0
            if pending_deltas == 0 or time.time() >= deadline:
                break
            time.sleep(1.5)

    exported_files: list[str] = []
    failures: list[str] = []

    ep_md = state_dir / "epoch-markdown"
    if ep_md.is_dir():
        for src in sorted(ep_md.rglob("*.md")):
            if src.is_file():
                rel = src.relative_to(ep_md)
                dst = dest_root / "epoch-markdown" / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                exported_files.append(str(dst))
                txt = src.read_text(encoding="utf-8", errors="replace")
                if src.name == "durable-facts.md":
                    if _RAW_TUPLE_SLOP_RE.search(txt):
                        failures.append(f"DURABLE_FACTS_RAW_TUPLE_SLOP:{rel}")
                    if "[CURATION FALLBACK]" in txt:
                        failures.append(f"DURABLE_FACTS_CURATION_FALLBACK_SPAM:{rel}")
                    if "[EXTRACT |" in txt:
                        failures.append(f"DURABLE_FACTS_RAW_EXTRACT_LEAK:{rel}")
                elif src.name == "MEMORY.md":
                    if _MEMORY_DENIAL_SLOP_RE.search(txt):
                        failures.append(f"MEMORY_MD_HOOK_DENIAL_SLOP:{rel}")
                    if "(0 entries)" in txt:
                        failures.append(f"MEMORY_MD_EMPTY_SPILLOVER:{rel}")

    wakeup_md = state_dir / "last-wakeup-full.md"
    if wakeup_md.is_file():
        dst_w = dest_root / "last-wakeup-full.md"
        shutil.copy2(wakeup_md, dst_w)
        exported_files.append(str(dst_w))

    if ep_db.is_file() and pending_deltas > 0 and not allow_pending_deltas:
        failures.append(f"STRANDED_PENDING_DELTAS:{pending_deltas} rows still uncurated after {drain_wait_sec}s")

    manifest = {
        "ok": len(failures) == 0,
        "artifacts_dir": str(dest_root),
        "exported_count": len(exported_files),
        "exported_files": exported_files,
        "pending_deltas": pending_deltas,
        "failures": failures,
    }
    _write_json(dest_root / "consumer_artifact_lint.json", manifest)
    return manifest


def cmd_run(args: argparse.Namespace) -> None:
    deck = json.loads(Path(args.deck).read_text(encoding="utf-8"))
    if deck.get("schema") not in ("jesl.ct-deck.v1", "jesl.ct-deck.v2"):
        print("ERROR: Deck must be compiled by mint_ct_jesl_cards.py (schema=jesl.ct-deck.v1|v2)", file=sys.stderr)
        sys.exit(2)

    container = args.container
    plugin_name = args.plugin_name or deck.get("plugin_name") or "antigravity-swe-core"
    cards = deck["cards"]

    # 0. Pre-Flight Live-Host Drift Gate (prevent wasting 6m testing a stale staging snapshot)
    preflight_ok, preflight_drift = preflight_host_drift_check(
        plugin_src=args.plugin_src,
        plugin_name=plugin_name,
        owned_prefixes=deck.get("owned_prefixes") or [],
        allowed_modified=deck.get("allowed_host_modified_files") or [],
    )
    if not preflight_ok and not args.allow_host_drift:
        print(
            json.dumps(
                {
                    "ok": False,
                    "status": "HOST_DRIFT_PREFLIGHT_FAIL",
                    "drifted_non_owned_files": preflight_drift,
                    "remedy": "Sync drifted live-host files into staging-plugin/ before container testing so host promotion never clobbers concurrent updates.",
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        sys.exit(3)

    if args.dry_run:
        print(
            json.dumps(
                {
                    "ok": True,
                    "dry_run": True,
                    "container": container,
                    "conversation_id": args.conversation_id,
                    "deck_sha256": deck.get("deck_sha256"),
                    "cards": len(cards),
                    "total_prompts": sum(len(c["prompts"]) for c in cards),
                    "open_pill": "[Container Terminal](sidecar://container-terminal/terminal/)",
                    "order": [
                        {"card": c["card_id"], "polarity": c["polarity"], "questions": [p["q_id"] for p in c["prompts"]]}
                        for c in cards
                    ],
                },
                indent=2,
            )
        )
        return

    host_before = snapshot_host_plugin(plugin_name)
    _write_json(_ctrl_path(container), {"mode": "running", "updated_at": _now()})

    state: dict[str, Any] = {
        "schema": "jesl.ct-run-state.v1",
        "container": container,
        "conversation_id": args.conversation_id,
        "deck_path": str(Path(args.deck).resolve()),
        "deck_sha256": deck.get("deck_sha256"),
        "status": "BOOTING",
        "started_at": _now(),
        "cursor": {"card_idx": 0, "prompt_idx": 0},
        "results": [],
        "steer_history": [],
    }
    _write_json(_state_path(container), state)

    # 0b. Track A — Verbatim Host Incident Replay (<2s fast-fail before booting bwrap)
    replay_fixture = str(deck.get("incident_replay_fixture") or "").strip()
    replay_summary: dict[str, Any] = {"enabled": False}
    if replay_fixture and args.plugin_src:
        replay_py = _AGI_HOME / "tools/agy-container-test/replay_incident_transcript.py"
        if not replay_py.is_file():
            replay_py = Path(__file__).resolve().parents[3] / "tool/replay_incident_transcript.py"
        if replay_py.is_file() and Path(replay_fixture).is_file():
            rp = subprocess.run(
                ["python3", str(replay_py), "--plugin-dir", str(args.plugin_src), "--fixture", replay_fixture],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            try:
                replay_summary = json.loads(rp.stdout or "{}")
            except Exception:
                replay_summary = {"ok": False, "raw": (rp.stdout or "")[:400], "stderr": (rp.stderr or "")[:400]}
            replay_summary["enabled"] = True
            print(f"[TRACK-A REPLAY] passed={replay_summary.get('passed')}/{replay_summary.get('total')} ok={replay_summary.get('ok')}", flush=True)
            if rp.returncode != 0 or not replay_summary.get("ok"):
                print(json.dumps({"ok": False, "status": "INCIDENT_REPLAY_FAILED", "replay": replay_summary}, indent=2), file=sys.stderr)
                sys.exit(4)

    # 1. Setup or adopt container & bind strictly to THIS session's sidebar
    rc, alive_res, _ = run_agy_ct("alive", containerName=container)
    if not (rc == 0 and alive_res.get("tmuxAlive")):
        print(f"[BOOT] Spawning headed bwrap container '{container}' bound to session {args.conversation_id}...", flush=True)
        _raw_deck_model = str(deck.get("model_name") or "").strip()
        if not _raw_deck_model or _raw_deck_model.lower() in ("auto", "light", "flash"):
            _res_dir = Path("/home/leviathan/JARVIS_WORKSPACE/Antigravity/tools/agy-model-resolver")
            if _res_dir.is_dir() and str(_res_dir) not in sys.path:
                sys.path.insert(0, str(_res_dir))
            import resolve_model as _ct_rm  # type: ignore
            _raw_deck_model = _ct_rm.resolve_model("light", str(deck.get("effort") or "medium"))
        setup_kwargs: dict[str, Any] = {
            "containerName": container,
            "backend": deck.get("backend", "bwrap"),
            "modelName": _raw_deck_model,
            "effort": deck.get("effort", "medium"),
            "conversationId": args.conversation_id,
            "mirrorHostState": deck.get("mirror_host_state", True),
            "enableCoverage": deck.get("enable_coverage", True),
            "testPlan": deck["test_plan"],
        }
        if args.plugin_src:
            setup_kwargs["pluginSrc"] = str(args.plugin_src)
            setup_kwargs["pluginName"] = plugin_name
        if deck.get("standalone_plugin"):
            setup_kwargs["standalonePlugin"] = True
        if "mirror_host_plugins" in deck:
            setup_kwargs["mirrorHostPlugins"] = bool(deck["mirror_host_plugins"])
        if deck.get("companion_plugin_src"):
            setup_kwargs["companionPluginSrc"] = str(deck["companion_plugin_src"])
            setup_kwargs["companionPluginName"] = str(deck.get("companion_plugin_name") or "antigravity-swe-core")
        if deck.get("extra_companion_plugins"):
            setup_kwargs["extraCompanionPlugins"] = json.dumps(deck["extra_companion_plugins"])
        if deck.get("forbid_prefix"):
            setup_kwargs["forbidPrefix"] = str(deck["forbid_prefix"])
        if deck.get("enable_fault_proxy"):
            setup_kwargs["enableFaultProxy"] = True
        if deck.get("env_extra"):
            setup_kwargs["envExtra"] = json.dumps(deck["env_extra"])
        if deck.get("schema_mcp_servers"):
            setup_kwargs["schemaMcpServers"] = ",".join(str(x) for x in deck["schema_mcp_servers"])
        elif deck.get("sandbox_mcp_dir"):
            setup_kwargs["sandboxMcpDir"] = str(deck["sandbox_mcp_dir"])
        if deck.get("sandbox_stub_plugins"):
            setup_kwargs["sandboxStubPlugins"] = ",".join(str(x) for x in deck["sandbox_stub_plugins"])
        rc, setup_res, err = run_agy_ct("setup", **setup_kwargs)
        if rc != 0 or not setup_res.get("ok"):
            print(f"ERROR: setup failed: {setup_res} {err}", file=sys.stderr)
            sys.exit(1)

    run_agy_ct("attach-sidebar", containerName=container, conversationId=args.conversation_id, mode="sidecar")
    print(f"[SIDEBAR] Bound '{container}' -> [Container Terminal](sidecar://container-terminal/terminal/)", flush=True)

    # 2. Deploy staged candidate plugin strictly inside container (idempotent refresh when adopting existing container)
    if args.plugin_src:
        dep_kw: dict[str, Any] = {"containerName": container, "pluginName": plugin_name, "pluginSrc": args.plugin_src}
        if deck.get("forbid_prefix"):
            dep_kw["forbidPrefix"] = str(deck["forbid_prefix"])
        rc, dep_res, err = run_agy_ct("deploy", **dep_kw)
        if rc != 0 or not dep_res.get("ok"):
            print(f"ERROR: deploy failed: {dep_res} {err}", file=sys.stderr)
            sys.exit(1)
        print(f"[DEPLOY] Deployed {dep_res.get('fileCount')} staged files into container '{container}'", flush=True)

    state["status"] = "RUNNING"
    _write_json(_state_path(container), state)

    start_card_idx = max(0, int(args.start_card) - 1)
    aborted = False

    # 3. Execute JESL Cards & Questions Synchronously
    state["aged_state_seeds"] = []
    for c_idx in range(start_card_idx, len(cards)):
        card = cards[c_idx]
        card_id = card["card_id"]
        deferred_aged_seed: dict[str, Any] | None = None
        if isinstance(card.get("aged_state_seed"), dict):
            seed_cfg = card["aged_state_seed"]
            live_sid_pre = _detect_active_container_session_id(container)
            if seed_cfg.get("kind") == "epochseal_aged_state" and not seed_cfg.get("session_slug") and not live_sid_pre:
                # Defer until Q1 creates the live container session_id so 18KB checkpoint + 220 rows target the LIVE session!
                deferred_aged_seed = seed_cfg
                print(
                    f"[AGED-SEED @ {card_id}] Deferring seed until Q1 initializes active container session_id",
                    flush=True,
                )
            else:
                seed_res = _apply_aged_state_seed(container, seed_cfg)
                state["aged_state_seeds"].append({"card_id": card_id, **seed_res})
                print(
                    f"[AGED-SEED @ {card_id}] kind={seed_res['kind']} session={seed_res.get('session_id')} files={len(seed_res['seeded_files'])} rows={seed_res['seeded_rows']}",
                    flush=True,
                )
        if card.get("setup_exec"):
            run_agy_ct("exec", containerName=container, command=card["setup_exec"])

        card_result: dict[str, Any] = {
            "card_id": card_id,
            "order": card["order"],
            "title": card["title"],
            "polarity": card["polarity"],
            "turns": [],
            "disk_checks": [],
            "sqlite_checks": [],
            "status": "PASS",
        }

        for p_idx, prompt in enumerate(card["prompts"]):
            q_id = prompt["q_id"]
            state["cursor"] = {"card_idx": c_idx, "prompt_idx": p_idx, "card_id": card_id, "q_id": q_id}
            state["updated_at"] = _now()
            _write_json(_state_path(container), state)

            if wait_if_paused(container, state, card_id, q_id) == "abort":
                aborted = True
                break

            fault_cfg = prompt.get("fault_proxy") if isinstance(prompt.get("fault_proxy"), dict) else None
            if fault_cfg:
                f_ok, f_detail = _arm_harness_fault_proxy(container, fault_cfg)
                print(f"[FAULT-PROXY @ {card_id}/{q_id}] Armed {fault_cfg} -> ok={f_ok} ({f_detail[:120]})", flush=True)

            print(f"[CARD {card['order']}/{len(cards)} · {card_id} · {q_id}] Sending live chat prompt...", flush=True)
            try:
                rc, send_res, err = run_agy_ct(
                    "send",
                    containerName=container,
                    prompt=prompt["text"],
                    waitForCompletion=True,
                    maxWaitMs=prompt["max_wait_ms"],
                )
            finally:
                if fault_cfg:
                    _arm_harness_fault_proxy(container, {"mode": "normal"})
            pane_tail = str(send_res.get("paneTail") or "")
            turn_text = _extract_current_turn(pane_tail)
            pass_toks = prompt["pass_tokens"]
            fail_toks = prompt["fail_tokens"]
            if prompt.get("pass_mode") == "any":
                pass_ok = (not pass_toks) or any(tok in turn_text for tok in pass_toks)
            else:
                pass_ok = all(tok in turn_text for tok in pass_toks)
            fail_hit = [tok for tok in fail_toks if tok in turn_text]
            turn_ok = (rc == 0) and bool(send_res.get("ok")) and pass_ok and (not fail_hit)

            card_result["turns"].append(
                {
                    "q_id": q_id,
                    "ok": turn_ok,
                    "pass_ok": pass_ok,
                    "fail_hit": fail_hit,
                    "streamDeltaBytes": send_res.get("streamDeltaBytes", 0),
                    "paneTailExcerpt": turn_text[-1200:],
                    "stderr": err,
                }
            )
            if not turn_ok:
                card_result["status"] = "FAIL"

            # Apply deferred Lock 17 aged-state seed immediately once Q1 establishes the live container session_id
            if deferred_aged_seed is not None:
                seed_res = _apply_aged_state_seed(container, deferred_aged_seed)
                state["aged_state_seeds"].append({"card_id": card_id, "after_q_id": q_id, **seed_res})
                print(
                    f"[AGED-SEED @ {card_id}/{q_id}] kind={seed_res['kind']} session={seed_res.get('session_id')} files={len(seed_res['seeded_files'])} rows={seed_res['seeded_rows']}",
                    flush=True,
                )
                deferred_aged_seed = None

            if prompt.get("pause_after"):
                _write_json(_ctrl_path(container), {"mode": "paused", "updated_at": _now(), "note": f"Card pause_after triggered at {card_id}/{q_id}"})
                if wait_if_paused(container, state, card_id, f"{q_id}:post") == "abort":
                    aborted = True
                    break

        if aborted:
            card_result["status"] = "ABORTED"
            state["results"].append(card_result)
            break

        for da in card.get("disk_assertions") or []:
            ok, detail = check_disk_assertion(container, da)
            card_result["disk_checks"].append({"ok": ok, "detail": detail})
            if not ok:
                card_result["status"] = "FAIL"

        for sa in card.get("sqlite_assertions") or []:
            ok, detail = check_sqlite_assertion(container, sa)
            card_result["sqlite_checks"].append({"ok": ok, "detail": detail})
            if not ok:
                card_result["status"] = "FAIL"

        if card.get("teardown_exec"):
            run_agy_ct("exec", containerName=container, command=card["teardown_exec"])

        state["results"].append(card_result)
        state["updated_at"] = _now()
        _write_json(_state_path(container), state)
        print(f"[CARD {card['order']}/{len(cards)} · {card_id}] VERDICT = {card_result['status']}", flush=True)

        if card.get("pause_after"):
            _write_json(_ctrl_path(container), {"mode": "paused", "updated_at": _now(), "note": f"Paused after card {card_id}"})
            if wait_if_paused(container, state, card_id, "POST_CARD") == "abort":
                aborted = True
                break

    # 4. Evidence Closure: Screenshot + Host Invariance + Report JSON
    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    png_path = report_dir / f"{container}_jesl_final.png"
    run_agy_ct("screenshot", containerName=container, out=str(png_path))

    host_ok, host_diffs = verify_host_invariance(host_before, plugin_name)
    scenarios_payload = [
        {
            "id": r["card_id"],
            "name": r["title"],
            "polarity": r["polarity"],
            "status": r["status"],
            "detail": f"turns={len(r['turns'])}, disk={len(r['disk_checks'])}, sqlite={len(r['sqlite_checks'])}",
        }
        for r in state["results"]
    ]
    res_json_path = report_dir / f"{container}_jesl_results.json"
    rep_rc, rep_res, rep_err = run_agy_ct("report", containerName=container, out=str(res_json_path), scenarios=json.dumps(scenarios_payload))
    if rep_rc != 0 or not res_json_path.exists():
        # Preserve truthful partial-slice or fallback JSON on disk alongside exact agy_container_test report status
        _write_json(
            res_json_path,
            {
                "containerName": container,
                "deck_sha256": deck.get("deck_sha256"),
                "start_card": args.start_card,
                "executed_cards": len(state["results"]),
                "deck_cards_total": len(cards),
                "agy_ct_report_rc": rep_rc,
                "agy_ct_report_response": rep_res,
                "agy_ct_report_stderr": rep_err,
                "scenarios": scenarios_payload,
            },
        )

    cov_report = aggregate_coverage_report(
        container=container,
        plugin_name=plugin_name,
        coverage_targets=deck.get("coverage_targets") or [],
        min_coverage_pct=float(deck.get("min_coverage_pct", 70.0)),
        required_functions=deck.get("required_functions") or [],
    )
    cov_json_path = report_dir / f"{container}_coverage_report.json"
    _write_json(cov_json_path, cov_report)

    has_fault_cards = any(bool(c.get("fault_injection")) for c in cards)
    sqlite_health_ok, sqlite_health_failures, plain_receipts_path = audit_sqlite_health_and_emit_plain_receipts(
        container=container,
        report_dir=report_dir,
        has_fault_injection_cards=has_fault_cards,
    )

    consumer_manifest = export_container_consumer_artifacts(
        container=container,
        report_dir=report_dir,
        allow_pending_deltas=bool(deck.get("allow_pending_deltas", False)),
    )
    consumer_ok = bool(consumer_manifest.get("ok", True))

    hook_inj_manifest = archive_and_lint_hook_injections(
        container=container,
        report_dir=report_dir,
        max_deny_chars=int(deck.get("max_pretool_deny_chars", 10000)),
    )
    hook_inj_ok = bool(hook_inj_manifest.get("ok", True))

    cards_all_pass = all(r["status"] == "PASS" for r in state["results"])
    cov_ok = bool(cov_report.get("ok", True))
    all_executed_pass = (not aborted) and host_ok and cards_all_pass and cov_ok and sqlite_health_ok and consumer_ok and hook_inj_ok
    full_deck_complete = len(state["results"]) == len(cards)
    if aborted:
        state["status"] = "ABORTED"
    elif cards_all_pass and not sqlite_health_ok:
        state["status"] = "SQLITE_SILENT_DEGRADE_FAIL"
    elif cards_all_pass and not consumer_ok:
        state["status"] = "CONSUMER_ARTIFACT_SLOP_FAIL"
    elif cards_all_pass and not hook_inj_ok:
        state["status"] = "HOOK_INJECTION_SLOP_FAIL"
    elif cards_all_pass and not cov_ok:
        state["status"] = "INCOMPLETE_COVERAGE"
    elif all_executed_pass and full_deck_complete:
        state["status"] = "PASS"
    elif all_executed_pass and not full_deck_complete:
        state["status"] = "PARTIAL_PASS"
    else:
        state["status"] = "FAIL"
    # RT-07 Fix: PARTIAL_PASS (--start-card > 1 or incomplete deck) MUST NEVER exit 0 or report ok=True!
    all_pass = bool(all_executed_pass and full_deck_complete and int(args.start_card) == 1)
    state["finished_at"] = _now()
    state["host_invariance_ok"] = host_ok
    state["host_diffs"] = host_diffs
    state["coverage_ok"] = cov_ok
    state["coverage_report"] = str(cov_json_path)
    state["coverage_summary"] = {k: v["coverage_pct"] for k, v in (cov_report.get("modules") or {}).items()}
    state["coverage_deficits"] = cov_report.get("deficits") or []
    state["sqlite_health_ok"] = sqlite_health_ok
    state["sqlite_health_failures"] = sqlite_health_failures
    state["consumer_artifacts"] = consumer_manifest
    state["hook_injection_lint"] = hook_inj_manifest
    state["plain_receipts"] = str(plain_receipts_path)
    state["incident_replay"] = replay_summary
    state["screenshot"] = str(png_path)
    state["results_json"] = str(res_json_path)
    state["deck_cards_total"] = len(cards)
    _write_json(_state_path(container), state)

    # Cleanly stop container + fault proxy + child MCPs after all receipts/PNGs are sealed (prevents 20-PID leaks)
    if not getattr(args, "keep_alive", False):
        run_agy_ct("stop", containerName=container)

    print(
        json.dumps(
            {
                "ok": all_pass,
                "status": state["status"],
                "host_invariance_ok": host_ok,
                "host_diffs": host_diffs,
                "sqlite_health_ok": sqlite_health_ok,
                "sqlite_health_failures": sqlite_health_failures,
                "consumer_artifacts_ok": consumer_ok,
                "consumer_artifacts_dir": consumer_manifest.get("artifacts_dir"),
                "consumer_artifacts_failures": consumer_manifest.get("failures"),
                "hook_injection_lint_ok": hook_inj_ok,
                "hook_injection_lint_dir": hook_inj_manifest.get("injections_dir"),
                "hook_injection_lint_failures": hook_inj_manifest.get("failures"),
                "plain_receipts": str(plain_receipts_path),
                "incident_replay": replay_summary,
                "coverage_ok": cov_ok,
                "coverage_summary": state["coverage_summary"],
                "coverage_deficits": state["coverage_deficits"],
                "coverage_report": str(cov_json_path),
                "cards_passed": sum(1 for r in state["results"] if r["status"] == "PASS"),
                "cards_total": len(state["results"]),
                "screenshot": str(png_path),
                "results_json": str(res_json_path),
                "state_file": str(_state_path(container)),
            },
            indent=2,
        )
    )
    sys.exit(0 if all_pass else 1)


def main() -> None:
    ap = argparse.ArgumentParser(description="Synchronous Pause/Steer/Resume JESL Container-Testing Workflow Runner.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Execute a compiled JESL deck synchronously inside a sidebar-bound bwrap container")
    p_run.add_argument("--deck", required=True, help="Path to compiled .jesl.json deck from mint_ct_jesl_cards.py")
    p_run.add_argument("--container", required=True, help="Container name (e.g. sstgf-v2-adversarial)")
    p_run.add_argument("--conversation-id", required=True, help="Owning Antigravity conversationId for sidebar binding")
    p_run.add_argument("--plugin-src", default="", help="Staging plugin directory to deploy into container")
    p_run.add_argument("--plugin-name", default="", help="Plugin slug inside container")
    p_run.add_argument("--report-dir", default="~/.antigravity-agi/data/reports", help="Output report directory")
    p_run.add_argument("--start-card", type=int, default=1, help="1-based card index to start/resume from")
    p_run.add_argument("--dry-run", action="store_true", help="Validate deck and print execution order without booting container")
    p_run.add_argument("--allow-host-drift", action="store_true", help="Bypass pre-flight host drift gate (only for explicit isolated experiments)")
    p_run.add_argument("--keep-alive", action="store_true", help="Keep bwrap tmux session and fault proxy running after report closure")
    p_run.set_defaults(func=cmd_run)

    p_ctrl = sub.add_parser("control", help="Pause, steer, resume, or abort a running JESL container workflow")
    p_ctrl.add_argument("--container", required=True)
    p_ctrl.add_argument("--action", required=True, choices=["pause", "resume", "steer", "abort"])
    p_ctrl.add_argument("--message", default="", help="Live steering prompt when --action steer")
    p_ctrl.set_defaults(func=cmd_control)

    p_st = sub.add_parser("status", help="Inspect current JESL workflow cursor, pause state, and card results")
    p_st.add_argument("--container", required=True)
    p_st.set_defaults(func=cmd_status)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

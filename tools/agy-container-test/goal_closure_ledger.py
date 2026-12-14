#!/usr/bin/env python3
"""goal_closure_ledger.py — Unified Tamper-Proof Goal-Closure & Testing Lifecycle Core (v3.1).

Zero-chicken-and-egg pure-Python cryptographic & mechanical verification engine enforcing:
  - Signed (cf2: HMAC-SHA256) + monotonic hash-chained (`prev_hash`) closure ledgers mirrored
    into `~/.gemini/config/state/goal_closure.sqlite` (survives compactions & session forks).
  - Lock 6  (DEAD_CLI_ORPHAN): Root-to-entrypoint caller reachability across live hooks/MCP/routers.
  - Lock 7  (PROBE_ARTIFACT_THEATER): Unified setup_exec + prompt anti-fabrication linter.
  - Lock 8  (FULL_REPO_TEST_CENSUS + TEST_EROSION_GUARD): Auto-discovers & runs every test file
            across target + sibling repos and compares AST test/assert counts against baseline HEAD.
  - Lock 9  (TRANSCRIPT_VERIFIED_JUDGES): Parses actual external C0/C1/C2 subagent transcript.jsonl
            enforcing distinct auditor IDs, freshness >= last_edit_ts, independent tool-call floor
            (blocks rubber-stamp echo prompts), and real structured READY verdicts.
  - Lock 10 (PHASE_Z1 -> PHASE_Z2_LIVE_VERIFIED): Three-way host-clobber guard (kills out-of-band
            hotfix overwrites), stale-process freshness gate (/proc/<pid>/stat vs deployed mtime),
            live host artifact checks, and clean cross-repo git status before GOAL_CLOSURE_VERIFIED.
  - Lock 11 (SCALE_STRESS_LATENCY_BUDGET): Verifies realistic-scale long-session latency receipts.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_V31 = "agy.goal-closure-ledger.v3.1"
IGNORE_DIRS = {"__pycache__", ".git", "node_modules", ".pytest_cache", ".mypy_cache", ".venv", "dist", "build"}
IGNORE_SUFFIXES = {".pyc", ".pyo", ".swp", ".tmp"}

COERCED_JUDGE_PROMPT_RE = re.compile(
    r"(?:reply\s+only|just\s+(?:return|output|echo)|always\s+return|must\s+return)\s*[^\n]{0,60}(?:\"verdict\"\s*:\s*\"READY\"|\bREADY\b)",
    re.I,
)
PROBE_FORGE_PATTERNS = (
    re.compile(r"\bepoch-memory-cli\.ts\b[^\n]{0,120}\b(?:ingest-history|write-checkpoint|rebuild-bundle|dream|distill)\b", re.I),
    re.compile(r"\barm_bridge_grant_direct\s*\(", re.I),
    re.compile(r"\bcompile_and_store_mpse_card\s*\(", re.I),
    re.compile(r"\b(?:UPDATE|INSERT\s+INTO|REPLACE\s+INTO)\s+(?:evidence_records|evidence_events|sstgf_audit_log|conv_gate|gate_events|stop_review_state|model_dispatch_tickets|bridge_grants|goal_contracts)\b", re.I),
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _state_dir() -> Path:
    if os.environ.get("AGY_CT_SANDBOX") == "1" and os.environ.get("AGY_STATE_DIR"):
        return Path(os.environ["AGY_STATE_DIR"]).expanduser().resolve()
    return (Path.home() / ".gemini" / "config" / "state").resolve()


def _goal_closure_db_path(db_override: str | Path | None = None) -> Path:
    if db_override:
        return Path(db_override).expanduser().resolve()
    env_db = os.environ.get("AGY_GOAL_CLOSURE_DB", "").strip()
    if env_db:
        return Path(env_db).expanduser().resolve()
    return _state_dir() / "goal_closure.sqlite"


def _is_ephemeral_tmp_path(p: Path) -> bool:
    """Return True if path lives under /tmp, /var/tmp, or system temp directory."""
    import tempfile

    try:
        rp = str(p.expanduser().resolve())
    except OSError:
        rp = str(p)
    tmp_roots = {"/tmp", "/var/tmp"}
    try:
        tmp_roots.add(str(Path(tempfile.gettempdir()).resolve()))
    except OSError:
        pass
    return any(rp == r or rp.startswith(r.rstrip("/") + "/") for r in tmp_roots)


def _is_live_host_default_db(db_path: Path | None) -> bool:
    if db_path is not None:
        return False
    if os.environ.get("AGY_CT_SANDBOX") == "1":
        return False
    if os.environ.get("AGY_GOAL_CLOSURE_DB", "").strip():
        return False
    return True


def _signing_key(key_override: Path | None = None) -> bytes:
    """Load or create 0o600 signing key (reuses .paragon_ticket.key on host; isolated in sandbox/tests)."""
    if key_override is not None:
        kp = Path(key_override).expanduser().resolve()
    else:
        kp = _state_dir() / ".paragon_ticket.key"
    if kp.is_file():
        raw = kp.read_bytes().strip()
        if len(raw) >= 16:
            return raw
    kp.parent.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_hex(32).encode("ascii")
    tmp = kp.with_suffix(".key.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, secret + b"\n")
        os.fsync(fd)
    finally:
        os.close(fd)
    os.chmod(tmp, 0o600)
    os.replace(tmp, kp)
    return secret


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_ledger_dict(data: dict[str, Any], key_path: Path | None = None) -> str:
    body = {k: v for k, v in data.items() if k != "hmac_sig"}
    digest = hmac.new(_signing_key(key_path), _canonical_json(body), hashlib.sha256).hexdigest()
    return f"cf2:{digest}"


def verify_ledger_signature(data: dict[str, Any], key_path: Path | None = None) -> tuple[bool, str]:
    sig = str(data.get("hmac_sig") or "")
    if not sig.startswith("cf2:"):
        return False, "MISSING_HMAC_SIGNATURE"
    expected = sign_ledger_dict(data, key_path=key_path)
    if not hmac.compare_digest(sig, expected):
        return False, "LEDGER_HMAC_MISMATCH"
    prev = "GENESIS"
    for idx, ev in enumerate(data.get("history") or []):
        if not isinstance(ev, dict):
            return False, f"MALFORMED_HISTORY_EVENT_{idx}"
        if "prev_hash" in ev or "event_hash" in ev:
            if str(ev.get("prev_hash") or "") != prev:
                return False, f"LEDGER_HISTORY_TRUNCATED_AT_{idx}"
            ev_body = {k: v for k, v in ev.items() if k != "event_hash"}
            calc = hashlib.sha256(_canonical_json(ev_body)).hexdigest()[:16]
            if str(ev.get("event_hash") or "") != calc:
                return False, f"LEDGER_EVENT_HASH_MISMATCH_AT_{idx}"
            prev = calc
    return True, "OK"


def append_chained_history(data: dict[str, Any], event: dict[str, Any]) -> None:
    hist = data.setdefault("history", [])
    prev = "GENESIS"
    if hist and isinstance(hist[-1], dict) and hist[-1].get("event_hash"):
        prev = str(hist[-1]["event_hash"])
    ev = dict(event)
    ev.setdefault("at", _now())
    ev["prev_hash"] = prev
    ev["event_hash"] = hashlib.sha256(_canonical_json(ev)).hexdigest()[:16]
    hist.append(ev)


def open_closure_db(db_path: Path | None = None) -> sqlite3.Connection:
    p = _goal_closure_db_path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=3.0)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=3000")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS goal_contracts (
            contract_id TEXT PRIMARY KEY,
            project TEXT NOT NULL,
            repo_root_sha TEXT NOT NULL,
            goal_sha256 TEXT NOT NULL,
            blueprint_sha256 TEXT NOT NULL DEFAULT '',
            honest_class TEXT NOT NULL DEFAULT 'product_tui',
            session_ids_json TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'OPEN',
            ledger_path TEXT NOT NULL DEFAULT '',
            current_tree_sha256 TEXT NOT NULL DEFAULT '',
            phase TEXT NOT NULL DEFAULT 'PHASE_A_ANTI_REGRESSION',
            open_defects_count INTEGER NOT NULL DEFAULT 0,
            hmac_sig TEXT NOT NULL DEFAULT '',
            updated_at REAL NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS closure_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contract_id TEXT NOT NULL,
            event TEXT NOT NULL,
            detail_json TEXT NOT NULL DEFAULT '{}',
            prev_hash TEXT NOT NULL DEFAULT 'GENESIS',
            event_hash TEXT NOT NULL DEFAULT '',
            ts REAL NOT NULL
        );
        """
    )
    con.commit()
    return con


def mirror_ledger_to_sqlite(
    data: dict[str, Any],
    ledger_path: Path,
    *,
    db_path: Path | None = None,
    session_id: str = "",
) -> None:
    try:
        resolved_lp = ledger_path.expanduser().resolve()
        # Hard guard: NEVER mirror ephemeral /tmp/ unit-test ledgers into the live host SQLite DB!
        if _is_ephemeral_tmp_path(resolved_lp) and _is_live_host_default_db(db_path):
            sys.stderr.write(
                f"[goal_closure_ledger] refusing to mirror ephemeral temp ledger '{resolved_lp}' into live host DB "
                "(set AGY_CT_SANDBOX=1 + AGY_STATE_DIR or AGY_GOAL_CLOSURE_DB for isolated test mirroring)\n"
            )
            return
        project = str(data.get("project") or ledger_path.stem)
        src_dirs = sorted(str(Path(d).resolve()) for d in (data.get("src_dirs") or []))
        repo_sha = hashlib.sha256("\n".join(src_dirs).encode("utf-8")).hexdigest()[:16]
        goal_sha = str(data.get("goal_sha256") or hashlib.sha256(project.encode("utf-8")).hexdigest()[:16])
        bp_sha = str(data.get("blueprint_sha256") or "")
        cid = f"gc-{repo_sha}-{goal_sha[:12]}"
        con = open_closure_db(db_path)
        try:
            row = con.execute("SELECT session_ids_json FROM goal_contracts WHERE contract_id = ?", (cid,)).fetchone()
            sids = json.loads(row[0]) if row else []
            if session_id and session_id not in sids:
                sids.append(session_id)
            open_defs = len([d for d in (data.get("defects") or []) if d.get("status") != "CLOSED"])
            phase = str(data.get("phase") or "PHASE_A_ANTI_REGRESSION")
            # Align SQLite `status` strictly with live hook queries:
            #   - verify_gate.py:1941 & epochseal_continuity_core.py:945 query `WHERE status = 'OPEN'`
            #   - bic_goal_adapter.py:214 treats `status IN ('CLOSED','COMPLETED')` as closed
            # Never shove `phase` into `status` (which broke WHERE status='OPEN' on every active contract!).
            if phase == "PHASE_Z2_LIVE_VERIFIED" and open_defs == 0:
                status = "CLOSED"
            elif phase in ("PLATEAU_HANDOFF", "CANCELLED"):
                status = phase
            else:
                status = "OPEN"
            con.execute(
                """
                INSERT INTO goal_contracts(
                    contract_id, project, repo_root_sha, goal_sha256, blueprint_sha256,
                    honest_class, session_ids_json, status, ledger_path, current_tree_sha256,
                    phase, open_defects_count, hmac_sig, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(contract_id) DO UPDATE SET
                    blueprint_sha256 = excluded.blueprint_sha256,
                    honest_class = excluded.honest_class,
                    session_ids_json = excluded.session_ids_json,
                    status = excluded.status,
                    ledger_path = excluded.ledger_path,
                    current_tree_sha256 = excluded.current_tree_sha256,
                    phase = excluded.phase,
                    open_defects_count = excluded.open_defects_count,
                    hmac_sig = excluded.hmac_sig,
                    updated_at = excluded.updated_at
                """,
                (
                    cid,
                    project,
                    repo_sha,
                    goal_sha,
                    bp_sha,
                    str(data.get("honest_class") or "product_tui"),
                    json.dumps(sids),
                    status,
                    str(ledger_path.resolve()),
                    str(data.get("current_tree_sha256") or ""),
                    phase,
                    open_defs,
                    str(data.get("hmac_sig") or ""),
                    time.time(),
                ),
            )
            con.commit()
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError) as exc:
        sys.stderr.write(f"[goal_closure_ledger] mirror_ledger_to_sqlite error: {type(exc).__name__}: {exc}\n")


def prune_stale_contracts(
    *,
    db_path: Path | None = None,
    session_id: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Sanctioned cleanup: mark OPEN contracts whose ledger_path is in /tmp or missing on disk as CANCELLED."""
    target_db = _goal_closure_db_path(db_path)
    if not target_db.exists():
        return {"ok": True, "code": "NO_DB", "db_path": str(target_db), "pruned_count": 0, "pruned": [], "remaining_open": 0}
    con = open_closure_db(target_db)
    try:
        if session_id:
            rows = con.execute(
                "SELECT contract_id, project, phase, ledger_path, session_ids_json "
                "FROM goal_contracts WHERE status = 'OPEN' AND session_ids_json LIKE '%' || ? || '%'",
                (session_id,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT contract_id, project, phase, ledger_path, session_ids_json "
                "FROM goal_contracts WHERE status = 'OPEN'"
            ).fetchall()
        pruned: list[dict[str, Any]] = []
        kept: list[dict[str, Any]] = []
        for cid, proj, ph, lp, sids in rows:
            lp_s = str(lp or "").strip()
            p_obj = Path(lp_s).expanduser() if lp_s else None
            is_tmp = bool(p_obj and _is_ephemeral_tmp_path(p_obj))
            exists = bool(p_obj and p_obj.is_file())
            if (not lp_s) or is_tmp or (not exists):
                reason = "EPHEMERAL_TMP_LEDGER" if is_tmp else ("EMPTY_LEDGER_PATH" if not lp_s else "MISSING_LEDGER_FILE")
                pruned.append({"contract_id": cid, "project": proj, "phase": ph, "ledger_path": lp_s, "reason": reason})
            else:
                kept.append({"contract_id": cid, "project": proj, "phase": ph, "ledger_path": lp_s})
        if pruned and not dry_run:
            now_ts = time.time()
            con.executemany(
                "UPDATE goal_contracts SET status = 'CANCELLED', phase = 'CANCELLED', updated_at = ? WHERE contract_id = ?",
                [(now_ts, item["contract_id"]) for item in pruned],
            )
            con.commit()
        rem_all = con.execute("SELECT COUNT(*) FROM goal_contracts WHERE status = 'OPEN'").fetchone()[0]
        rem_sess = (
            con.execute(
                "SELECT COUNT(*) FROM goal_contracts WHERE status = 'OPEN' AND session_ids_json LIKE '%' || ? || '%'",
                (session_id,),
            ).fetchone()[0]
            if session_id
            else rem_all
        )
        return {
            "ok": True,
            "code": "DRY_RUN" if dry_run else "PRUNED_STALE_CONTRACTS",
            "db_path": str(target_db),
            "pruned_count": len(pruned),
            "pruned": pruned,
            "kept_open": kept,
            "remaining_open": int(rem_all),
            "remaining_open_for_session": int(rem_sess),
        }
    finally:
        con.close()


def cancel_goal_contracts(
    *,
    db_path: Path | None = None,
    contract_id: str = "",
    session_id: str = "",
    reason: str = "",
) -> dict[str, Any]:
    """Sanctioned cancellation for `/goal cancel` or explicit contract revocation."""
    if not contract_id and not session_id:
        return {"ok": False, "code": "CANCEL_SCOPE_REQUIRED", "detail": "Provide --contract-id or --session-id."}
    target_db = _goal_closure_db_path(db_path)
    if not target_db.exists():
        return {"ok": True, "code": "NO_DB", "db_path": str(target_db), "cancelled_count": 0, "cancelled": []}
    con = open_closure_db(target_db)
    try:
        if contract_id:
            rows = con.execute(
                "SELECT contract_id, project, phase, ledger_path FROM goal_contracts WHERE status = 'OPEN' AND contract_id = ?",
                (contract_id,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT contract_id, project, phase, ledger_path FROM goal_contracts WHERE status = 'OPEN' AND session_ids_json LIKE '%' || ? || '%'",
                (session_id,),
            ).fetchall()
        now_ts = time.time()
        cancelled = [{"contract_id": r[0], "project": r[1], "prev_phase": r[2], "ledger_path": r[3]} for r in rows]
        if cancelled:
            con.executemany(
                "UPDATE goal_contracts SET status = 'CANCELLED', phase = 'CANCELLED', updated_at = ? WHERE contract_id = ?",
                [(now_ts, item["contract_id"]) for item in cancelled],
            )
            con.commit()
        return {
            "ok": True,
            "code": "CONTRACTS_CANCELLED",
            "db_path": str(target_db),
            "reason": reason or "operator_cancel",
            "cancelled_count": len(cancelled),
            "cancelled": cancelled,
        }
    finally:
        con.close()


def resolve_active_session_id(explicit: str = "", data: dict[str, Any] | None = None) -> str:
    """Resolve active Antigravity conversation UUID (host exports ANTIGRAVITY_CONVERSATION_ID)."""
    return (
        (explicit or "").strip()
        or str((data or {}).get("session_id") or "").strip()
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
        or os.environ.get("AGY_SESSION_ID", "").strip()
    )


def save_signed_json_and_mirror(
    path: Path,
    data: dict[str, Any],
    *,
    schema: str,
    key_path: Path | None = None,
    db_path: Path | None = None,
    session_id: str = "",
) -> None:
    """Shared atomic cf2: HMAC-signed writer + goal_closure.sqlite mirror."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data["schema"] = schema
    data["hmac_sig"] = sign_ledger_dict(data, key_path=key_path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    eff_sid = resolve_active_session_id(session_id, data)
    mirror_ledger_to_sqlite(data, path, db_path=db_path, session_id=eff_sid)


def compute_tree_sha256(src_dirs: list[str]) -> str:
    if not src_dirs:
        raise ValueError("At least one --src directory is required")
    h = hashlib.sha256()
    file_count = 0
    for raw in sorted(set(str(Path(d).resolve()) for d in src_dirs)):
        root = Path(raw)
        if not root.exists():
            raise FileNotFoundError(f"Source path does not exist: {root}")
        if root.is_file():
            h.update(f"FILE:{root.name}\n".encode("utf-8"))
            h.update(root.read_bytes())
            h.update(b"\n")
            file_count += 1
            continue
        for f in sorted(root.rglob("*")):
            if not f.is_file():
                continue
            if any(part in IGNORE_DIRS for part in f.parts):
                continue
            if f.suffix in IGNORE_SUFFIXES:
                continue
            rel = f.relative_to(root).as_posix()
            h.update(f"{root.name}/{rel}\n".encode("utf-8"))
            h.update(f.read_bytes())
            h.update(b"\n")
            file_count += 1
    if file_count == 0:
        raise ValueError(f"No hashable files found under: {src_dirs}")
    return h.hexdigest()


def snapshot_dir_sha256_map(root_dir: str | Path) -> dict[str, str]:
    root = Path(root_dir).expanduser().resolve()
    out: dict[str, str] = {}
    if not root.exists():
        return out
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        if any(part in IGNORE_DIRS for part in f.parts) or f.suffix in IGNORE_SUFFIXES:
            continue
        out[f.relative_to(root).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


# ── LOCK 6: Root-to-Entrypoint Caller Reachability Audit ─────────────────────
def audit_cli_reachability(
    cli_path: str | Path,
    caller_roots: list[str | Path],
    *,
    operator_cli_only: set[str] | None = None,
) -> dict[str, Any]:
    cp = Path(cli_path).expanduser().resolve()
    if not cp.is_file():
        return {"ok": False, "code": "CLI_FILE_MISSING", "path": str(cp), "orphans": []}
    src = cp.read_text(encoding="utf-8", errors="replace")
    subcmds = set(re.findall(r'\bcmd\s*===\s*["\']([a-z0-9_-]+)["\']', src))
    subcmds.update(re.findall(r'\.add_parser\(\s*["\']([a-z0-9_-]+)["\']', src))
    allow_op = set(operator_cli_only or ())

    prod_blobs: list[tuple[str, str]] = []
    for r in caller_roots:
        rp = Path(r).expanduser().resolve()
        if not rp.exists():
            continue
        files = [rp] if rp.is_file() else sorted(rp.rglob("*"))
        for f in files:
            if not f.is_file() or f.resolve() == cp:
                continue
            if any(part in IGNORE_DIRS for part in f.parts):
                continue
            rel = f.as_posix().lower()
            if "/tests/" in rel or "/test/" in rel or f.name.startswith("test_") or f.name.endswith((".test.ts", ".spec.ts", ".spec.json", ".jesl.json")):
                continue
            if f.suffix.lower() not in {".py", ".ts", ".js", ".mjs", ".sh", ".json"}:
                continue
            prod_blobs.append((str(f), f.read_text(encoding="utf-8", errors="replace")))

    callers: dict[str, list[str]] = {}
    orphans: list[str] = []
    for cmd in sorted(subcmds):
        if cmd in allow_op:
            callers[cmd] = ["OPERATOR_CLI_ONLY"]
            continue
        pat = re.compile(rf'(?:["\']{re.escape(cmd)}["\']|\s{re.escape(cmd)}(?:\s|$|--))')
        hits = [fpath for fpath, blob in prod_blobs if pat.search(blob)]
        callers[cmd] = hits
        if not hits:
            orphans.append(cmd)

    return {
        "ok": len(orphans) == 0 and len(subcmds) > 0,
        "code": "REACHABILITY_OK" if (len(orphans) == 0 and len(subcmds) > 0) else "DEAD_CLI_ORPHAN",
        "cli_path": str(cp),
        "subcommands_total": len(subcmds),
        "orphans": orphans,
        "callers": {k: [Path(p).name for p in v[:4]] for k, v in callers.items()},
    }


# ── LOCK 7: Anti-Probe-Theater Deck Linter (setup_exec + prompts[].text) ─────
def lint_deck_anti_probe_theater(spec_or_deck: dict[str, Any]) -> dict[str, Any]:
    violations: list[dict[str, str]] = []
    for card in spec_or_deck.get("cards") or []:
        cid = str(card.get("card_id") or "UNKNOWN")
        allow_seed = bool(card.get("allow_synthetic_state_seed", False))
        just = str(card.get("synthetic_seed_justification") or "").strip()
        if allow_seed and len(just) >= 20:
            continue
        surfaces: list[tuple[str, str]] = [("setup_exec", str(card.get("setup_exec") or ""))]
        for p in card.get("prompts") or []:
            if isinstance(p, dict):
                surfaces.append((f"prompt:{p.get('q_id', 'Q?')}", str(p.get("text") or "")))
        for surf_name, blob in surfaces:
            if not blob:
                continue
            for rx in PROBE_FORGE_PATTERNS:
                m = rx.search(blob)
                if m:
                    violations.append({
                        "card_id": cid,
                        "surface": surf_name,
                        "matched": m.group(0)[:120],
                    })
    return {
        "ok": len(violations) == 0,
        "code": "ANTI_PROBE_THEATER_OK" if not violations else "PROBE_ARTIFACT_THEATER",
        "violations": violations,
    }


# ── LOCK 8: Full-Repo Test Census + AST TEST_EROSION_GUARD ───────────────────
def _ast_python_test_metrics(src: str) -> dict[str, Any]:
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {"test_funcs": [], "assert_count": 0, "skip_markers": 0, "syntax_error": True}
    test_funcs: list[str] = []
    assert_count = 0
    skip_markers = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_") or node.name == "main":
                test_funcs.append(node.name)
        elif isinstance(node, ast.Assert):
            assert_count += 1
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
            if name in ("check", "assertEqual", "assertTrue", "assertFalse", "assertIn", "assertRaises", "assertNotEqual", "assertGreaterEqual"):
                assert_count += 1
            if name in ("skip", "skipTest", "xfail"):
                skip_markers += 1
    return {
        "test_funcs": sorted(set(test_funcs)),
        "assert_count": assert_count,
        "skip_markers": skip_markers,
        "syntax_error": False,
    }


def _ts_test_metrics(src: str) -> dict[str, Any]:
    test_funcs = re.findall(r'\b(?:test|it)\s*\(\s*["\'`]([^"\'`]+)["\'`]', src)
    assert_count = len(re.findall(r'\bexpect\s*\(|\bassert\b', src))
    skip_markers = len(re.findall(r'\b(?:test|it|describe)\.skip\b|\bxit\s*\(|\bxtest\s*\(', src))
    return {
        "test_funcs": sorted(set(test_funcs)),
        "assert_count": assert_count,
        "skip_markers": skip_markers,
        "syntax_error": False,
    }


def snapshot_test_baseline(repo_roots: list[str | Path]) -> dict[str, dict[str, Any]]:
    snap: dict[str, dict[str, Any]] = {}
    for rr in repo_roots:
        root = Path(rr).expanduser().resolve()
        if not root.exists():
            continue
        for f in sorted(root.rglob("*")):
            if not f.is_file() or any(part in IGNORE_DIRS for part in f.parts):
                continue
            is_py_t = f.name.startswith("test_") and f.suffix == ".py"
            is_ts_t = f.name.endswith(".test.ts")
            if not (is_py_t or is_ts_t):
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            rel = f"{root.name}/{f.relative_to(root).as_posix()}"
            snap[rel] = _ast_python_test_metrics(text) if is_py_t else _ts_test_metrics(text)
    return snap


def check_test_erosion(
    baseline: dict[str, dict[str, Any]],
    current: dict[str, dict[str, Any]],
    *,
    allow_delta: set[str] | None = None,
) -> dict[str, Any]:
    allowed = set(allow_delta or ())
    erosions: list[str] = []
    for rel, b in sorted(baseline.items()):
        if rel in allowed:
            continue
        c = current.get(rel)
        if c is None:
            erosions.append(f"DELETED_TEST_FILE:{rel}")
            continue
        if c.get("syntax_error"):
            erosions.append(f"SYNTAX_ERROR:{rel}")
            continue
        missing_fns = sorted(set(b.get("test_funcs") or []) - set(c.get("test_funcs") or []))
        if missing_fns:
            erosions.append(f"DELETED_TEST_FUNCS:{rel}:{','.join(missing_fns[:5])}")
        if int(c.get("assert_count") or 0) < int(b.get("assert_count") or 0):
            erosions.append(f"REDUCED_ASSERTS:{rel}({b.get('assert_count')}->{c.get('assert_count')})")
        if int(c.get("skip_markers") or 0) > int(b.get("skip_markers") or 0):
            erosions.append(f"NEW_SKIP_MARKER:{rel}({b.get('skip_markers')}->{c.get('skip_markers')})")
    return {
        "ok": len(erosions) == 0,
        "code": "TEST_EROSION_OK" if not erosions else "TEST_EROSION_DETECTED",
        "erosions": erosions,
        "baseline_files": len(baseline),
        "current_files": len(current),
    }


def run_full_repo_test_census(
    repo_roots: list[str | Path],
    *,
    baseline_snapshot: dict[str, dict[str, Any]] | None = None,
    timeout_per_suite_sec: int = 180,
) -> dict[str, Any]:
    current_snap = snapshot_test_baseline(repo_roots)
    erosion = check_test_erosion(baseline_snapshot or {}, current_snap) if baseline_snapshot else {"ok": True, "code": "NO_BASELINE", "erosions": []}
    if not erosion["ok"]:
        return {"ok": False, "code": "TEST_EROSION_DETECTED", "erosion": erosion, "suites": []}

    suite_results: list[dict[str, Any]] = []
    failed_suites: list[str] = []
    for rr in repo_roots:
        root = Path(rr).expanduser().resolve()
        if not root.exists():
            continue
        for f in sorted(root.rglob("*")):
            if not f.is_file() or any(part in IGNORE_DIRS for part in f.parts):
                continue
            is_py_t = f.name.startswith("test_") and f.suffix == ".py"
            is_ts_t = f.name.endswith(".test.ts")
            if not (is_py_t or is_ts_t):
                continue
            cmd = [sys.executable, str(f)] if is_py_t else ["bun", "test", str(f)]
            t0 = time.monotonic()
            try:
                p = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=timeout_per_suite_sec)
                rc = p.returncode
                tail = (p.stdout + "\n" + p.stderr).strip()[-400:]
            except subprocess.TimeoutExpired:
                rc = 124
                tail = f"TIMEOUT>{timeout_per_suite_sec}s"
            rel = f"{root.name}/{f.relative_to(root).as_posix()}"
            has_skip = bool(re.search(r"\b(?:0\s+fail.*\b[1-9]\d*\s+skip|\bSKIPPED\b\s*[:=]\s*[1-9])", tail))
            ok = rc == 0 and not has_skip
            if not ok:
                failed_suites.append(rel)
            suite_results.append({
                "suite": rel,
                "rc": rc,
                "ok": ok,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "tail": tail[-180:],
            })

    ok_all = len(suite_results) > 0 and len(failed_suites) == 0
    return {
        "ok": ok_all,
        "code": "FULL_CENSUS_PASS" if ok_all else "FULL_CENSUS_FAIL",
        "suites_total": len(suite_results),
        "suites_passed": sum(1 for s in suite_results if s["ok"]),
        "failed_suites": failed_suites,
        "erosion": erosion,
        "suites": suite_results,
        "census_sha256": hashlib.sha256(_canonical_json(suite_results)).hexdigest()[:16],
    }


# ── LOCK 9: Transcript Forensics for External C0/C1/C2 Judges ────────────────
def verify_judge_transcript(
    transcript_path: str | Path,
    *,
    expected_auditor_id: str,
    disallowed_ids: set[str] | None = None,
    min_mtime: float = 0.0,
    min_tool_calls: int = 2,
) -> dict[str, Any]:
    tp = Path(transcript_path).expanduser().resolve()
    if not tp.is_file():
        return {"ok": False, "code": "JUDGE_TRANSCRIPT_MISSING", "detail": str(tp)}

    path_conv_id = ""
    parts = tp.parts
    if "brain" in parts:
        bidx = parts.index("brain")
        if bidx + 1 < len(parts):
            path_conv_id = parts[bidx + 1]
    if expected_auditor_id and path_conv_id and not path_conv_id.startswith(expected_auditor_id) and expected_auditor_id != path_conv_id:
        return {"ok": False, "code": "JUDGE_ID_TRANSCRIPT_MISMATCH", "detail": f"expected={expected_auditor_id} path={path_conv_id}"}
    for bad in (disallowed_ids or set()):
        if bad and (path_conv_id == bad or path_conv_id.startswith(bad) or expected_auditor_id == bad):
            return {"ok": False, "code": "JUDGE_NOT_DISTINCT", "detail": f"auditor={path_conv_id or expected_auditor_id} collides with {bad}"}

    st = tp.stat()
    if min_mtime > 0 and st.st_mtime < min_mtime:
        return {"ok": False, "code": "JUDGE_TRANSCRIPT_STALE", "detail": f"mtime={st.st_mtime} < min_mtime={min_mtime}"}

    lines = tp.read_text(encoding="utf-8", errors="replace").splitlines()
    step0_prompt = ""
    models_seen: list[str] = []
    tool_call_count = 0
    planner_texts: list[str] = []

    for ln in lines:
        s = ln.strip()
        if not s or s[0] != "{":
            continue
        try:
            o = json.loads(s)
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"[goal_closure_ledger] transcript json skip: {exc}\n")
            continue
        t = str(o.get("type") or o.get("stepType") or "").upper()
        if not step0_prompt and ("USER_INPUT" in t or "SYSTEM_MESSAGE" in t):
            c = str(o.get("content") or o.get("text") or "")
            if len(c) > 20:
                step0_prompt = c
        m = o.get("model") or (o.get("plannerResponse") or {}).get("model") or (o.get("metadata") or {}).get("model")
        if isinstance(m, str) and m.strip() and m.strip() not in models_seen:
            models_seen.append(m.strip())
        if "TOOL_CALL" in t or o.get("toolCall") or (o.get("plannerResponse") or {}).get("toolCalls") or o.get("tool_calls"):
            calls = (o.get("plannerResponse") or {}).get("toolCalls") or o.get("tool_calls") or [1]
            tool_call_count += len(calls) if isinstance(calls, list) else 1
        if "PLANNER_RESPONSE" in t:
            txt = str(o.get("content") or (o.get("plannerResponse") or {}).get("response") or "")
            if txt.strip():
                planner_texts.append(txt.strip())

    if step0_prompt and COERCED_JUDGE_PROMPT_RE.search(step0_prompt):
        return {"ok": False, "code": "COERCED_JUDGE_PROMPT_REJECTED", "detail": "Step-0 prompt instructed judge to echo READY"}

    if tool_call_count < min_tool_calls:
        return {
            "ok": False,
            "code": "RUBBER_STAMP_AUDITOR_REJECTED",
            "detail": f"Judge executed only {tool_call_count} tool calls (min={min_tool_calls}); must independently inspect disk/receipts",
        }

    final_resp = planner_texts[-1] if planner_texts else ""
    has_ready = bool(re.search(r'(?:"verdict"\s*:\s*"READY"|\bVERDICT\s*[:=]\s*READY\b|\bREADY\b)', final_resp))
    has_not_ready = bool(re.search(r'(?:"verdict"\s*:\s*"NOT_READY"|\bNOT_READY\b|\bCRITICAL_GAPS_FOUND\b)', final_resp))
    verdict = "NOT_READY" if has_not_ready else ("READY" if has_ready else "UNKNOWN")
    if verdict != "READY":
        return {"ok": False, "code": "JUDGE_TRANSCRIPT_NOT_READY", "verdict": verdict, "models": models_seen, "tool_calls": tool_call_count}

    return {
        "ok": True,
        "code": "JUDGE_TRANSCRIPT_VERIFIED",
        "auditor_id": path_conv_id or expected_auditor_id,
        "verdict": verdict,
        "models": models_seen,
        "tool_calls": tool_call_count,
        "transcript_sha256": hashlib.sha256(tp.read_bytes()).hexdigest()[:16],
        "prompt_sha256": hashlib.sha256(step0_prompt.encode("utf-8")).hexdigest()[:16],
    }


# ── LOCK 10a: Three-Way Host-Clobber Guard ───────────────────────────────────
def check_three_way_host_clobber(
    src_dir: str | Path,
    live_host_dir: str | Path,
    host_baseline_map: dict[str, str],
) -> dict[str, Any]:
    src_map = snapshot_dir_sha256_map(src_dir)
    live_map = snapshot_dir_sha256_map(live_host_dir)
    clobbers: list[dict[str, str]] = []
    for rel, live_sha in sorted(live_map.items()):
        base_sha = host_baseline_map.get(rel)
        src_sha = src_map.get(rel)
        if base_sha is not None and live_sha != base_sha and live_sha != src_sha:
            clobbers.append({
                "file": rel,
                "baseline_sha": base_sha[:12],
                "live_host_sha": live_sha[:12],
                "candidate_src_sha": (src_sha or "DELETED")[:12],
            })
    return {
        "ok": len(clobbers) == 0,
        "code": "HOST_CLOBBER_CLEAR" if not clobbers else "HOST_CONCURRENT_HOTFIX_CLOBBER_REFUSED",
        "clobbers": clobbers,
    }


# ── LOCK 10b: Stale Long-Lived Process Freshness Gate ────────────────────────
def _boot_time_sec() -> float:
    try:
        for ln in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
            if ln.startswith("btime "):
                return float(ln.split()[1])
    except (OSError, ValueError, IndexError) as exc:
        sys.stderr.write(f"[goal_closure_ledger] _boot_time_sec read error: {exc}\n")
    return 0.0


def _proc_start_epoch(pid: int, btime: float, clk_tck: float) -> float:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        rparen = stat.rfind(")")
        fields = stat[rparen + 2 :].split()
        starttime_ticks = float(fields[19])
        return btime + (starttime_ticks / clk_tck)
    except (OSError, ValueError, IndexError) as exc:
        sys.stderr.write(f"[goal_closure_ledger] _proc_start_epoch pid={pid}: {exc}\n")
        return 0.0


def check_stale_processes(
    deployed_entrypoints: list[str | Path],
    *,
    require_running: bool = True,
) -> dict[str, Any]:
    """Lock 10b + Lock 19 (v3.4): Verify running daemons/MCPs match freshly deployed files.

    Matches via full cmdline path, >=10-char basename, OR /proc/<pid>/cwd == parent_dir + basename
    (catching short sidecar entrypoints like `node main.mjs`). When require_running=True (default),
    0 matching PIDs or missing entrypoint files fail closed with EXPECTED_PROCESS_NOT_RUNNING.
    """
    btime = _boot_time_sec()
    clk_tck = float(os.sysconf(os.sysconf_names["SC_CLK_TCK"]))
    targets: list[tuple[str, str, str, float]] = []
    missing_files: list[str] = []
    for ep in deployed_entrypoints:
        p = Path(ep).expanduser().resolve()
        if p.exists():
            targets.append((str(p), str(p.parent), p.name, p.stat().st_mtime))
        else:
            missing_files.append(str(p))

    stale: list[dict[str, Any]] = []
    fresh: list[dict[str, Any]] = []
    matched_targets: set[str] = set()
    # Walk ancestor PID chain of self (eliminates bash -c / sh -c wrapper self-matching --proc-entrypoint args!)
    ancestor_pids: set[int] = set()
    cur_pid = os.getpid()
    for _ in range(16):
        if cur_pid <= 1 or cur_pid in ancestor_pids:
            break
        ancestor_pids.add(cur_pid)
        try:
            st_txt = Path(f"/proc/{cur_pid}/stat").read_text(encoding="utf-8")
            rparen = st_txt.rfind(")")
            cur_pid = int(st_txt[rparen + 2 :].split()[1])
        except Exception:
            break
    inspector_tokens = ("goal_closure_ledger.py", "testing_lifecycle_ledger.py", "hotseat_probe_runner.py")
    inspector_flags = ("--entrypoint", "--proc-entrypoint", "check-stale-procs", "stamp-phase-z2")
    for pid_s in os.listdir("/proc"):
        if not pid_s.isdigit():
            continue
        pid = int(pid_s)
        if pid in ancestor_pids:
            continue
        try:
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", "ignore").strip()
        except OSError:
            continue
        if not cmd:
            continue
        # Never treat inspection CLIs passing `--entrypoint`/`--proc-entrypoint` as the daemon itself!
        if any(tok in cmd for tok in inspector_tokens) and any(fl in cmd for fl in inspector_flags):
            continue
        proc_cwd = ""
        try:
            proc_cwd = str(Path(f"/proc/{pid}/cwd").resolve())
        except Exception:
            proc_cwd = ""
        for full_p, parent_dir, name, mtime in targets:
            name_rx = rf"(?:^|[\s/]){re.escape(name)}(?:$|\s)"
            matched = (
                (full_p in cmd)
                or (len(name) >= 10 and name in cmd)
                or (bool(proc_cwd) and proc_cwd == parent_dir and bool(re.search(name_rx, cmd)))
            )
            if matched:
                matched_targets.add(full_p)
                start_ts = _proc_start_epoch(pid, btime, clk_tck)
                rec = {
                    "pid": pid,
                    "entrypoint": name,
                    "full_path": full_p,
                    "cwd": proc_cwd,
                    "started_epoch": round(start_ts, 1),
                    "deployed_mtime": round(mtime, 1),
                    "stale_by_sec": round(mtime - start_ts, 1),
                }
                if start_ts > 0 and start_ts + 1.0 < mtime:
                    stale.append(rec)
                else:
                    fresh.append(rec)

    missing_procs = [full_p for full_p, _, _, _ in targets if full_p not in matched_targets]
    if stale:
        ok, code = False, "STALE_MCP_PROCESS_DETECTED"
    elif require_running and (missing_procs or missing_files):
        ok, code = False, "EXPECTED_PROCESS_NOT_RUNNING"
    else:
        ok, code = True, "PROCESSES_FRESH"
    return {
        "ok": ok,
        "code": code,
        "require_running": require_running,
        "stale": stale,
        "fresh": fresh,
        "missing": missing_procs,
        "missing_files": missing_files,
    }


# ── LOCK 19: Tamper-Proof Signed L7 Hot-Seat Receipt Verification ────────────
HOTSEAT_RECEIPT_SCHEMA = "agy.hotseat-receipt.v1"


def sign_hotseat_receipt(receipt: dict[str, Any], key_path: Path | None = None) -> str:
    body = {k: v for k, v in receipt.items() if k != "hmac_sig"}
    digest = hmac.new(_signing_key(key_path), _canonical_json(body), hashlib.sha256).hexdigest()
    return f"hs1:{digest}"


def verify_subagent_hotseat_transcript(
    transcript_path: str | Path,
    *,
    subagent_id: str,
    primary_session: str = "",
    min_mtime: float = 0.0,
    min_tool_calls: int = 2,
) -> dict[str, Any]:
    """Verify a live L7 dual-actor Hydrogen subagent transcript (distinct actor, post-deploy mtime, real tool calls)."""
    tp = Path(transcript_path).expanduser().resolve()
    if not tp.is_file():
        return {"ok": False, "code": "HOTSEAT_SUBAGENT_TRANSCRIPT_MISSING", "detail": str(tp)}

    path_conv_id = ""
    parts = tp.parts
    if "brain" in parts:
        bidx = parts.index("brain")
        if bidx + 1 < len(parts):
            path_conv_id = parts[bidx + 1]
    eff_id = path_conv_id or subagent_id
    if subagent_id and path_conv_id and not path_conv_id.startswith(subagent_id) and path_conv_id != subagent_id:
        return {"ok": False, "code": "HOTSEAT_SUBAGENT_ID_MISMATCH", "detail": f"expected={subagent_id} path={path_conv_id}"}
    if primary_session and (eff_id == primary_session or eff_id.startswith(primary_session) or primary_session.startswith(eff_id)):
        return {"ok": False, "code": "HOTSEAT_SUBAGENT_SAME_AS_PRIMARY", "detail": f"subagent={eff_id} primary={primary_session}"}

    st = tp.stat()
    if min_mtime > 0 and st.st_mtime < (min_mtime - 1.0):
        return {"ok": False, "code": "HOTSEAT_SUBAGENT_TRANSCRIPT_STALE", "detail": f"mtime={st.st_mtime} < min_mtime={min_mtime}"}

    lines = tp.read_text(encoding="utf-8", errors="replace").splitlines()
    tool_calls = 0
    models_seen: list[str] = []
    planner_texts: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not s or s[0] != "{":
            continue
        try:
            o = json.loads(s)
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"[goal_closure_ledger] transcript json skip: {exc}\n")
            continue
        t = str(o.get("type") or o.get("stepType") or "").upper()
        m = o.get("model") or (o.get("plannerResponse") or {}).get("model") or (o.get("metadata") or {}).get("model")
        if isinstance(m, str) and m.strip() and m.strip() not in models_seen:
            models_seen.append(m.strip())
        if "TOOL_CALL" in t or o.get("toolCall") or (o.get("plannerResponse") or {}).get("toolCalls") or o.get("tool_calls"):
            calls = (o.get("plannerResponse") or {}).get("toolCalls") or o.get("tool_calls") or [1]
            tool_calls += len(calls) if isinstance(calls, list) else 1
        if "PLANNER_RESPONSE" in t:
            txt = str(o.get("content") or (o.get("plannerResponse") or {}).get("response") or "")
            if txt.strip():
                planner_texts.append(txt.strip())

    if tool_calls < min_tool_calls:
        return {
            "ok": False,
            "code": "HOTSEAT_SUBAGENT_TOO_FEW_TOOLS",
            "detail": f"subagent executed only {tool_calls} tool calls (min={min_tool_calls})",
        }

    final_resp = planner_texts[-1] if planner_texts else ""
    if re.search(r"\b(?:HOTSEAT_FAIL|DUAL_ACTOR_FAIL|FAIL_CONFIRMED)\b", final_resp):
        return {"ok": False, "code": "HOTSEAT_SUBAGENT_REPORTED_FAIL", "models": models_seen, "tool_calls": tool_calls}

    return {
        "ok": True,
        "code": "HOTSEAT_SUBAGENT_VERIFIED",
        "subagent_id": eff_id,
        "primary_session": primary_session,
        "models": models_seen,
        "tool_calls": tool_calls,
        "transcript_mtime": round(st.st_mtime, 1),
        "transcript_sha256": hashlib.sha256(tp.read_bytes()).hexdigest()[:16],
    }


def verify_hotseat_receipt(
    receipt_path: str | Path,
    *,
    expected_tree_sha: str = "",
    min_deploy_ts: float = 0.0,
    require_dual_actor: bool = False,
    key_path: Path | None = None,
) -> dict[str, Any]:
    """Verify HMAC signature, tree SHA, deploy timestamp, process freshness, zero error-log delta, and dual-actor parity."""
    rp = Path(receipt_path).expanduser().resolve()
    if not rp.is_file():
        return {"ok": False, "code": "HOTSEAT_RECEIPT_MISSING", "detail": str(rp)}
    try:
        data = json.loads(rp.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "code": "HOTSEAT_RECEIPT_CORRUPT", "detail": str(exc)}
    if not isinstance(data, dict) or data.get("schema") != HOTSEAT_RECEIPT_SCHEMA:
        return {"ok": False, "code": "HOTSEAT_RECEIPT_BAD_SCHEMA", "detail": str(data.get("schema") if isinstance(data, dict) else type(data))}

    sig = str(data.get("hmac_sig") or "")
    if not sig.startswith("hs1:"):
        return {"ok": False, "code": "HOTSEAT_RECEIPT_UNSIGNED", "detail": "Missing hs1: HMAC signature"}
    expected_sig = sign_hotseat_receipt(data, key_path=key_path)
    if not hmac.compare_digest(sig, expected_sig):
        return {"ok": False, "code": "HOTSEAT_RECEIPT_TAMPERED", "detail": "HMAC mismatch on hotseat receipt"}

    if not bool(data.get("ok")):
        return {"ok": False, "code": "HOTSEAT_RECEIPT_NOT_OK", "failures": data.get("failures") or []}

    r_sha = str(data.get("tree_sha256") or "")
    if expected_tree_sha and r_sha != expected_tree_sha:
        return {
            "ok": False,
            "code": "HOTSEAT_RECEIPT_TREE_SHA_MISMATCH",
            "detail": f"receipt={r_sha[:16]} != live={expected_tree_sha[:16]}",
        }

    r_deploy_ts = float(data.get("deploy_ts") or 0.0)
    if r_deploy_ts <= 0.0:
        return {"ok": False, "code": "HOTSEAT_RECEIPT_MISSING_DEPLOY_TS", "detail": "deploy_ts must be > 0"}
    if min_deploy_ts > 0.0 and r_deploy_ts + 1.0 < min_deploy_ts:
        return {
            "ok": False,
            "code": "HOTSEAT_RECEIPT_STALE_DEPLOY_TS",
            "detail": f"receipt deploy_ts={r_deploy_ts} < required={min_deploy_ts}",
        }

    procs = data.get("processes") or {}
    if int(procs.get("stale_count") or 0) > 0:
        return {"ok": False, "code": "HOTSEAT_STALE_PROCESSES", "detail": str(procs.get("stale") or [])}
    if int(procs.get("missing_count") or 0) > 0:
        return {"ok": False, "code": "HOTSEAT_EXPECTED_PROCESS_NOT_RUNNING", "detail": str(procs.get("missing") or [])}

    err_delta = int(data.get("error_log_delta_bytes") or 0)
    if err_delta != 0:
        return {"ok": False, "code": "HOTSEAT_ERROR_LOG_NONZERO_DELTA", "detail": f"error_log_delta_bytes={err_delta}"}

    probes = data.get("probes") or {}
    if int(probes.get("failed") or 0) > 0 or int(probes.get("passed") or 0) < 1:
        return {"ok": False, "code": "HOTSEAT_PROBES_INCOMPLETE", "detail": f"passed={probes.get('passed')} failed={probes.get('failed')}"}

    need_dual = require_dual_actor or bool(data.get("require_dual_actor", False))
    dual = data.get("dual_actor") or {}
    if need_dual and not bool(dual.get("ok")):
        return {"ok": False, "code": "HOTSEAT_DUAL_ACTOR_REQUIRED", "detail": str(dual)}

    return {
        "ok": True,
        "code": "HOTSEAT_RECEIPT_VERIFIED",
        "receipt_sha256": hashlib.sha256(rp.read_bytes()).hexdigest()[:16],
        "tree_sha256": r_sha,
        "deploy_ts": r_deploy_ts,
        "fresh_procs_count": int(procs.get("fresh_count") or 0),
        "stale_procs_count": 0,
        "missing_procs_count": 0,
        "error_log_delta_bytes": 0,
        "probes_passed": int(probes.get("passed") or 0),
        "dual_actor_verified": bool(dual.get("ok", False)),
        "deployed_pairs_verified": int((data.get("deployed_parity") or {}).get("pairs_verified") or 0),
        "git_repos": list(data.get("git_repos") or []),
    }


# ── LOCK 20: Reject-Only Mechanical Theatricality Gate Receipt Verification ──
THEATRICALITY_RECEIPT_SCHEMA = "agy.theatricality-gate-receipt.v1"


def sign_theatricality_receipt(receipt: dict[str, Any], key_path: Path | None = None) -> str:
    body = {k: v for k, v in receipt.items() if k != "hmac_sig"}
    digest = hmac.new(_signing_key(key_path), _canonical_json(body), hashlib.sha256).hexdigest()
    return f"tg1:{digest}"


def verify_theatricality_receipt(
    receipt_path: str | Path,
    *,
    expected_tree_sha: str = "",
    require_key2: bool = True,
    key_path: Path | None = None,
) -> dict[str, Any]:
    """Verify tg1: HMAC signature, live tree_sha256, Graphify build, Key-2 execution, and ZERO rejections."""
    rp = Path(receipt_path).expanduser().resolve()
    if not rp.is_file():
        return {"ok": False, "code": "THEATRICALITY_RECEIPT_MISSING", "detail": str(rp)}
    try:
        data = json.loads(rp.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "code": "THEATRICALITY_RECEIPT_CORRUPT", "detail": str(exc)}
    if not isinstance(data, dict) or data.get("schema") != THEATRICALITY_RECEIPT_SCHEMA:
        return {
            "ok": False,
            "code": "THEATRICALITY_RECEIPT_BAD_SCHEMA",
            "detail": str(data.get("schema") if isinstance(data, dict) else type(data)),
        }

    sig = str(data.get("hmac_sig") or "")
    if not sig.startswith("tg1:"):
        return {"ok": False, "code": "THEATRICALITY_RECEIPT_UNSIGNED", "detail": "Missing tg1: HMAC signature"}
    expected_sig = sign_theatricality_receipt(data, key_path=key_path)
    if not hmac.compare_digest(sig, expected_sig):
        return {"ok": False, "code": "THEATRICALITY_RECEIPT_TAMPERED", "detail": "HMAC mismatch on theatricality receipt"}

    verdict = str(data.get("verdict") or "")
    rejections = data.get("rejections") if isinstance(data.get("rejections"), list) else []
    if verdict != "ZERO_REJECTIONS_DETECTED" or len(rejections) > 0:
        return {
            "ok": False,
            "code": "THEATRICALITY_REJECTIONS_PRESENT",
            "verdict": verdict,
            "rejection_count": len(rejections),
            "rules": sorted({str(r.get("rule") or "") for r in rejections if isinstance(r, dict)}),
        }

    r_sha = str(data.get("tree_sha256") or "")
    if expected_tree_sha and r_sha != expected_tree_sha:
        return {
            "ok": False,
            "code": "THEATRICALITY_RECEIPT_TREE_SHA_MISMATCH",
            "detail": f"receipt={r_sha[:16]} != live={expected_tree_sha[:16]}",
        }

    g_nodes = int(((data.get("graphify") or {}).get("nodes")) or 0)
    if g_nodes <= 0:
        return {"ok": False, "code": "THEATRICALITY_GRAPHIFY_MISSING", "detail": "Graphify base graph has 0 nodes"}

    k2_status = str(((data.get("key2") or {}).get("status")) or "")
    if require_key2 and k2_status != "ZERO_CONTRADICTIONS":
        return {
            "ok": False,
            "code": "THEATRICALITY_KEY2_REQUIRED",
            "detail": f"Key-2 System One judge status={k2_status!r} (must execute live grounded Key-2 with ZERO_CONTRADICTIONS)",
        }

    return {
        "ok": True,
        "code": "ZERO_REJECTIONS_DETECTED",
        "receipt_sha256": hashlib.sha256(rp.read_bytes()).hexdigest()[:16],
        "tree_sha256": r_sha,
        "graphify_nodes": g_nodes,
        "key2_status": k2_status,
        "rejection_count": 0,
    }


def check_git_clean(repo_roots: list[str | Path], allow_untracked: bool = False) -> dict[str, Any]:
    dirty: dict[str, list[str]] = {}
    for rr in repo_roots:
        root = Path(rr).expanduser().resolve()
        if not (root / ".git").exists():
            continue
        p = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True)
        lines = [ln for ln in p.stdout.splitlines() if ln.strip()]
        if allow_untracked:
            lines = [ln for ln in lines if not ln.startswith("??")]
        if lines:
            dirty[root.name] = lines[:30]
    return {
        "ok": len(dirty) == 0,
        "code": "GIT_CLEAN" if not dirty else "UNCOMMITTED_DEBRIS_REMAINING",
        "dirty": dirty,
    }


def _cli_main() -> None:
    ap = argparse.ArgumentParser(description="Unified Tamper-Proof Goal-Closure & Mechanical Co-Pilot Engine v3.2")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_r = sub.add_parser("check-reachability")
    p_r.add_argument("--cli", required=True)
    p_r.add_argument("--caller-root", action="append", required=True)
    p_r.add_argument("--operator-only", default="")

    p_l = sub.add_parser("lint-deck")
    p_l.add_argument("--deck", required=True)

    p_c = sub.add_parser("run-test-census")
    p_c.add_argument("--repo", action="append", required=True)
    p_c.add_argument("--baseline-json", default="")

    p_j = sub.add_parser("verify-judge-transcript")
    p_j.add_argument("--transcript", required=True)
    p_j.add_argument("--auditor", required=True)
    p_j.add_argument("--disallow", action="append", default=[])
    p_j.add_argument("--min-mtime", type=float, default=0.0)
    p_j.add_argument("--min-tool-calls", type=int, default=2)

    p_p = sub.add_parser("check-stale-procs")
    p_p.add_argument("--entrypoint", action="append", required=True)
    p_p.add_argument("--allow-not-running", action="store_true")

    p_g = sub.add_parser("check-git-clean")
    p_g.add_argument("--repo", action="append", required=True)

    p_gh = sub.add_parser("check-git-hooks")
    p_gh.add_argument("--repo", required=True)

    p_ih = sub.add_parser("install-precommit-hook")
    p_ih.add_argument("--repo", required=True)
    p_ih.add_argument("--contract", required=True)

    p_hs = sub.add_parser("verify-hotseat-receipt")
    p_hs.add_argument("--receipt", required=True)
    p_hs.add_argument("--expected-tree-sha", default="")
    p_hs.add_argument("--min-deploy-ts", type=float, default=0.0)
    p_hs.add_argument("--require-dual-actor", action="store_true")

    p_tg = sub.add_parser("verify-theatricality-receipt")
    p_tg.add_argument("--receipt", required=True)
    p_tg.add_argument("--expected-tree-sha", default="")
    p_tg.add_argument("--allow-key1-only", action="store_true")

    p_ig = sub.add_parser("init-goal")
    p_ig.add_argument("--contract", required=True)
    p_ig.add_argument("--goal", required=True)
    p_ig.add_argument("--repo", required=True)
    p_ig.add_argument("--src", action="append", default=[])
    p_ig.add_argument("--project", default="")
    p_ig.add_argument("--session-id", default="")
    p_ig.add_argument("--allow-thin-pin", action="store_true")
    p_ig.add_argument("--db-path", default="")

    p_cc = sub.add_parser("check-commit")
    p_cc.add_argument("--contract", required=True)
    p_cc.add_argument("--note", default="")
    p_cc.add_argument("--dry-run", action="store_true")
    p_cc.add_argument("--db-path", default="")

    p_ph = sub.add_parser("stamp-plateau-handoff")
    p_ph.add_argument("--contract", required=True)
    p_ph.add_argument("--reason", required=True)
    p_ph.add_argument("--exhibit", action="append", required=True)
    p_ph.add_argument("--db-path", default="")

    p_vc = sub.add_parser("verify-goal-closure")
    p_vc.add_argument("--ledger", required=True)
    p_vc.add_argument("--src", action="append", default=[])
    p_vc.add_argument("--require-theatricality", action="store_true")

    p_ps = sub.add_parser("prune-stale")
    p_ps.add_argument("--session-id", default="")
    p_ps.add_argument("--db-path", default="")
    p_ps.add_argument("--dry-run", action="store_true")

    p_cg = sub.add_parser("cancel-goal")
    p_cg.add_argument("--contract-id", default="")
    p_cg.add_argument("--session-id", default="")
    p_cg.add_argument("--reason", default="")
    p_cg.add_argument("--db-path", default="")

    args = ap.parse_args()
    if args.cmd == "prune-stale":
        res = prune_stale_contracts(
            db_path=Path(args.db_path) if args.db_path else None,
            session_id=args.session_id,
            dry_run=bool(args.dry_run),
        )
        print(json.dumps(res, indent=2))
        sys.exit(0 if res.get("ok") else 2)
    if args.cmd == "cancel-goal":
        res = cancel_goal_contracts(
            db_path=Path(args.db_path) if args.db_path else None,
            contract_id=args.contract_id,
            session_id=args.session_id,
            reason=args.reason,
        )
        print(json.dumps(res, indent=2))
        sys.exit(0 if res.get("ok") else 2)
    if args.cmd == "verify-goal-closure":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import testing_lifecycle_ledger as tll  # noqa: E402

        tll.cmd_verify_goal_closure(args)
        return
    if args.cmd in ("init-goal", "check-commit", "stamp-plateau-handoff", "check-git-hooks", "install-precommit-hook"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import goal_copilot_gate as gcg  # noqa: E402

        if args.cmd == "check-git-hooks":
            res = gcg.check_git_hooks_wired(args.repo)
        elif args.cmd == "install-precommit-hook":
            res = gcg.install_copilot_precommit_hook(Path(args.repo), Path(args.contract))
        elif args.cmd == "init-goal":
            res = gcg.init_goal_contract(
                contract_path=Path(args.contract),
                goal_path=Path(args.goal),
                repo_root=Path(args.repo),
                src_dirs=args.src or [args.repo],
                project=args.project,
                session_id=args.session_id,
                allow_thin_pin=bool(args.allow_thin_pin),
                db_path=Path(args.db_path) if args.db_path else None,
            )
        elif args.cmd == "check-commit":
            res = gcg.check_commit(
                contract_path=Path(args.contract),
                commit_note=args.note,
                dry_run=bool(args.dry_run),
                db_path=Path(args.db_path) if args.db_path else None,
            )
        else:
            res = gcg.stamp_plateau_handoff(
                contract_path=Path(args.contract),
                reason=args.reason,
                exhibits=list(args.exhibit),
                db_path=Path(args.db_path) if args.db_path else None,
            )
        print(json.dumps(res, indent=2))
        sys.exit(0 if res.get("ok") else 2)
    if args.cmd == "check-reachability":
        op = {x.strip() for x in args.operator_only.split(",") if x.strip()}
        res = audit_cli_reachability(args.cli, args.caller_root, operator_cli_only=op)
    elif args.cmd == "lint-deck":
        res = lint_deck_anti_probe_theater(json.loads(Path(args.deck).read_text(encoding="utf-8")))
    elif args.cmd == "run-test-census":
        base = json.loads(Path(args.baseline_json).read_text(encoding="utf-8")) if args.baseline_json and Path(args.baseline_json).is_file() else None
        res = run_full_repo_test_census(args.repo, baseline_snapshot=base)
    elif args.cmd == "verify-judge-transcript":
        res = verify_judge_transcript(
            args.transcript,
            expected_auditor_id=args.auditor,
            disallowed_ids=set(args.disallow),
            min_mtime=args.min_mtime,
            min_tool_calls=args.min_tool_calls,
        )
    elif args.cmd == "check-stale-procs":
        res = check_stale_processes(args.entrypoint, require_running=not args.allow_not_running)
    elif args.cmd == "verify-hotseat-receipt":
        res = verify_hotseat_receipt(
            args.receipt,
            expected_tree_sha=args.expected_tree_sha,
            min_deploy_ts=args.min_deploy_ts,
            require_dual_actor=args.require_dual_actor,
        )
    elif args.cmd == "verify-theatricality-receipt":
        res = verify_theatricality_receipt(
            args.receipt,
            expected_tree_sha=args.expected_tree_sha,
            require_key2=not bool(args.allow_key1_only),
        )
    else:
        res = check_git_clean(args.repo)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res.get("ok") else 2)


if __name__ == "__main__":
    _cli_main()

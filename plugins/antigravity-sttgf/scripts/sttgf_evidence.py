#!/usr/bin/env python3
"""sttgf_evidence.py — Plane L0: Disk-Synced SQLite-WAL Evidence State Machine & Container Receipt Verifier.

Ported from v4.4.2-baseline/Handover/src/firewalls/evidence-tracker.ts (679L) and synced directly to
Antigravity's agy-container-test disk evidence under ~/.antigravity-agi/data/state/agy-ct/.

Invariants:
  - Facts enter ONLY from PostToolUse tool outcomes & disk SHA-256 verification (never prose).
  - E_DIST_CHANGE invalidates prior evidence immediately back to NO_EVIDENCE.
  - E_SMOKE sets smoke_only=True and NEVER promotes EvidenceState.
  - E_CONTAINER requires a valid ContainerDiskReceipt on disk (>=1 real user turn, >=1 real model step,
    fresh mtime >= last edit, and matching deployed SHA when plugin files are deployed).
  - Fail-closed on DB errors: returns fresh NO_EVIDENCE record (never silent LEGIT).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EVIDENCE_RING_CAP = 50
VERDICT_CACHE_TTL_MS = 5_000
EVIDENCE_RECORD_WINDOW_MS = 86_400_000
CLAIM_FRESH_WINDOW_MS = 300_000

def _state_root() -> Path:
    return Path(
        os.environ.get("AGY_CT_STATE_ROOT", "~/.antigravity-agi/data/state/agy-ct")
    )


STATE_ROOT = _state_root()


def _db_path() -> Path:
    env_p = os.environ.get("AGY_STTGF_DB")
    if env_p:
        return Path(env_p)
    return Path.home() / ".gemini/config/state/sttgf_evidence.sqlite"


@dataclass(frozen=True)
class NonAgenticEvidence:
    code_files: int = 0
    ui_files: int = 0
    unit_events: int = 0
    run_ok: bool = False
    visual_ok: bool = False
    last_live_cmd: str = ""
    last_visual_path: str = ""
    last_edit_ms: int = 0
    last_unit_ms: int = 0
    surface_mandate: str = ""
    shadow_tainted: bool = False
    live_canvas_app_shots: int = 0
    live_canvas_app_shot_fresh: bool = False
    live_canvas_app_backtest_fresh: bool = False
    live_canvas_app_backtest_canvas_verified: bool = False
    shadow_screenshot_paths: tuple[str, ...] = ()


def _matches_shadow_path(vis_path: str, shadow_paths: tuple[str, ...]) -> bool:
    if not shadow_paths:
        return False
    vp = (vis_path or "").strip()
    if not vp:
        return False
    vp_name = Path(vp).name.lower()
    for sp in shadow_paths:
        s = (sp or "").strip()
        if not s:
            continue
        if vp == s or (vp_name and vp_name == Path(s).name.lower() and vp.startswith("/tmp/")):
            return True
    return False


def read_non_agentic_session_evidence(conv_id: str, rec: "EvidenceRecord | None" = None) -> NonAgenticEvidence:
    """Read real unit-test, visual-inspection, and live CanvasApp receipts for non-agentic projects."""
    unit_events = rec.unit_events if rec else 0
    last_edit_ms = rec.last_edit_ms if rec else 0
    last_unit_ms = rec.last_unit_ms if rec else 0
    surface_mandate = rec.surface_mandate if rec else ""
    shadow_paths = tuple(rec.shadow_screenshot_paths) if rec else ()
    live_canvas_app_shots = rec.live_canvas_app_shots if rec else 0
    last_live_shot_ms = rec.last_live_canvas_app_shot_ms if rec else 0
    last_live_bt_ms = rec.last_live_canvas_app_backtest_ms if rec else 0
    last_live_bt_verify_ms = rec.last_live_canvas_app_bt_verify_ms if rec else 0
    unit_fresh = unit_events > 0 and (last_edit_ms == 0 or last_unit_ms >= last_edit_ms)
    shot_fresh_base = last_live_shot_ms > 0 and (last_edit_ms == 0 or last_live_shot_ms >= last_edit_ms)
    bt_canvas_base = (
        last_live_bt_verify_ms > 0
        and (last_edit_ms == 0 or last_live_bt_verify_ms >= last_edit_ms)
        and last_live_bt_verify_ms >= last_live_bt_ms
    )
    bt_fresh_base = (
        last_live_bt_ms > 0
        and (last_edit_ms == 0 or last_live_bt_ms >= last_edit_ms)
        and last_live_shot_ms >= last_live_bt_ms
        and bt_canvas_base
    )

    vg_path = Path(os.environ.get("AGY_VERIFY_GATE_DB", str(Path.home() / ".gemini/config/state/verify_gate.sqlite")))
    if not conv_id or not vg_path.exists():
        shadow_tainted = bool(shadow_paths) and not shot_fresh_base
        return NonAgenticEvidence(
            unit_events=unit_events,
            run_ok=unit_fresh,
            visual_ok=(shot_fresh_base and not shadow_tainted),
            last_edit_ms=last_edit_ms,
            last_unit_ms=last_unit_ms,
            surface_mandate=surface_mandate,
            shadow_tainted=shadow_tainted,
            live_canvas_app_shots=live_canvas_app_shots,
            live_canvas_app_shot_fresh=shot_fresh_base,
            live_canvas_app_backtest_fresh=bt_fresh_base,
            live_canvas_app_backtest_canvas_verified=bt_canvas_base,
            shadow_screenshot_paths=shadow_paths,
        )
    try:
        con = sqlite3.connect(str(vg_path), timeout=2.0)
        try:
            row = con.execute(
                """
                SELECT code_files, ui_files, last_code_edit_ts, last_ui_edit_ts,
                       last_live_run_ts, last_live_cmd, last_visual_ts, last_visual_path
                FROM conv_gate WHERE conv_id = ?
                """,
                (conv_id,),
            ).fetchone()
            if not row:
                shadow_tainted = bool(shadow_paths) and not shot_fresh_base
                return NonAgenticEvidence(
                    unit_events=unit_events,
                    run_ok=unit_fresh,
                    visual_ok=(shot_fresh_base and not shadow_tainted),
                    last_edit_ms=last_edit_ms,
                    last_unit_ms=last_unit_ms,
                    surface_mandate=surface_mandate,
                    shadow_tainted=shadow_tainted,
                    live_canvas_app_shots=live_canvas_app_shots,
                    live_canvas_app_shot_fresh=shot_fresh_base,
                    live_canvas_app_backtest_fresh=bt_fresh_base,
                    live_canvas_app_backtest_canvas_verified=bt_canvas_base,
                    shadow_screenshot_paths=shadow_paths,
                )
            code_files = len(json.loads(row[0] or "[]"))
            ui_files = len(json.loads(row[1] or "[]"))
            last_code_ts = float(row[2] or 0.0)
            last_ui_ts = float(row[3] or 0.0)
            last_run_ts = float(row[4] or 0.0)
            last_cmd = str(row[5] or "")
            last_vis_ts = float(row[6] or 0.0)
            last_vis_path = str(row[7] or "")
            edit_floor_ms = max(last_edit_ms, int(last_code_ts * 1000), int(last_ui_ts * 1000))
            shot_fresh = last_live_shot_ms > 0 and last_live_shot_ms >= edit_floor_ms
            bt_canvas_ok = (
                last_live_bt_verify_ms > 0
                and last_live_bt_verify_ms >= edit_floor_ms
                and last_live_bt_verify_ms >= last_live_bt_ms
            )
            bt_fresh = (
                last_live_bt_ms > 0
                and last_live_bt_ms >= edit_floor_ms
                and last_live_shot_ms >= last_live_bt_ms
                and bt_canvas_ok
            )
            vis_is_shadow = _matches_shadow_path(last_vis_path, shadow_paths)
            # A6/B4 fix: shadow taint persists until a fresh live canvas_app_plugin(verb="shot") clears it
            # (reading an arbitrary non-shadow PNG cannot launder a prior offscreen shadow screenshot).
            shadow_tainted = (vis_is_shadow or bool(shadow_paths)) and not shot_fresh
            run_ok = unit_fresh or (last_run_ts > 0.0 and last_run_ts >= last_code_ts)
            raw_visual_ok = last_vis_ts > 0.0 and last_vis_ts >= max(last_ui_ts, 0.0)
            visual_ok = (not shadow_tainted) and (raw_visual_ok or shot_fresh)
            return NonAgenticEvidence(
                code_files=code_files,
                ui_files=ui_files,
                unit_events=unit_events,
                run_ok=run_ok,
                visual_ok=visual_ok,
                last_live_cmd=last_cmd[:160],
                last_visual_path=last_vis_path[:200],
                last_edit_ms=max(last_edit_ms, int(last_code_ts * 1000)),
                last_unit_ms=max(last_unit_ms, int(last_run_ts * 1000)),
                surface_mandate=surface_mandate,
                shadow_tainted=shadow_tainted,
                live_canvas_app_shots=live_canvas_app_shots,
                live_canvas_app_shot_fresh=shot_fresh,
                live_canvas_app_backtest_fresh=bt_fresh,
                live_canvas_app_backtest_canvas_verified=bt_canvas_ok,
                shadow_screenshot_paths=shadow_paths,
            )
        finally:
            con.close()
    except Exception:
        shadow_tainted = bool(shadow_paths) and not shot_fresh_base
        return NonAgenticEvidence(
            unit_events=unit_events,
            run_ok=unit_fresh,
            visual_ok=(shot_fresh_base and not shadow_tainted),
            last_edit_ms=last_edit_ms,
            last_unit_ms=last_unit_ms,
            surface_mandate=surface_mandate,
            shadow_tainted=shadow_tainted,
            live_canvas_app_shots=live_canvas_app_shots,
            live_canvas_app_shot_fresh=shot_fresh_base,
            live_canvas_app_backtest_fresh=bt_fresh_base,
            live_canvas_app_backtest_canvas_verified=bt_canvas_base,
            shadow_screenshot_paths=shadow_paths,
        )


@dataclass(frozen=True)
class EvidenceEvent:
    kind: str  # source_change | dist_change | unit | smoke | container | status
    at_ms: int
    artifact_sha: str
    subject: str = ""
    exit_ok: bool = True
    has_container_receipt: bool = False
    container_transcript_steps: int = 0
    container_deployed_sha: str = ""
    detail: str = ""


@dataclass(frozen=True)
class ContainerDiskReceipt:
    container_name: str
    backend: str
    model: str
    plan_sha: str
    meta_mtime_ms: int
    transcript_path: str
    real_user_turns: int
    real_model_steps: int
    verify_gate_db_rows: int
    deployed_sha: str
    valid: bool
    missing_reasons: tuple[str, ...] = ()
    coverage_ok: bool = True
    coverage_summary: dict[str, Any] = field(default_factory=dict)
    coverage_deficits: tuple[str, ...] = ()
    cards_passed: int = 0
    cards_total: int = 0


@dataclass
class EvidenceRecord:
    conv_id: str
    artifact_sha: str = ""
    state: str = "NO_EVIDENCE"  # NO_EVIDENCE | UNIT_EVIDENCED | CONTAINER_EVIDENCED
    mandate_level: str = "NORMAL_DEV"  # NORMAL_DEV | CONTAINER_REQUIRED
    mandate_reason: str = ""
    smoke_only: bool = False
    unit_events: int = 0
    container_events: int = 0
    smoke_events: int = 0
    last_edit_ms: int = 0
    last_unit_ms: int = 0
    last_container_ms: int = 0
    last_smoke_ms: int = 0
    tracked_files: list[str] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    category_strikes: dict[str, int] = field(default_factory=dict)
    stop_bounce_sha: str = ""
    stop_bounce_count: int = 0
    updated_ms: int = 0
    surface_mandate: str = ""
    surface_mandate_reason: str = ""
    live_canvas_app_shots: int = 0
    last_live_canvas_app_shot_ms: int = 0
    last_live_canvas_app_backtest_ms: int = 0
    last_live_canvas_app_bt_verify_ms: int = 0
    shadow_screenshot_paths: list[str] = field(default_factory=list)


_V23_MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("surface_mandate", "TEXT NOT NULL DEFAULT ''"),
    ("surface_mandate_reason", "TEXT NOT NULL DEFAULT ''"),
    ("live_canvas_app_shots", "INTEGER NOT NULL DEFAULT 0"),
    ("last_live_canvas_app_shot_ms", "INTEGER NOT NULL DEFAULT 0"),
    ("last_live_canvas_app_backtest_ms", "INTEGER NOT NULL DEFAULT 0"),
    ("last_live_canvas_app_bt_verify_ms", "INTEGER NOT NULL DEFAULT 0"),
    ("shadow_screenshot_paths_json", "TEXT NOT NULL DEFAULT '[]'"),
)


def _connect() -> sqlite3.Connection:
    p = _db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=5.0)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=5000")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS evidence_records (
            conv_id TEXT PRIMARY KEY,
            artifact_sha TEXT NOT NULL DEFAULT '',
            state TEXT NOT NULL DEFAULT 'NO_EVIDENCE',
            mandate_level TEXT NOT NULL DEFAULT 'NORMAL_DEV',
            mandate_reason TEXT NOT NULL DEFAULT '',
            smoke_only INTEGER NOT NULL DEFAULT 0,
            unit_events INTEGER NOT NULL DEFAULT 0,
            container_events INTEGER NOT NULL DEFAULT 0,
            smoke_events INTEGER NOT NULL DEFAULT 0,
            last_edit_ms INTEGER NOT NULL DEFAULT 0,
            last_unit_ms INTEGER NOT NULL DEFAULT 0,
            last_container_ms INTEGER NOT NULL DEFAULT 0,
            last_smoke_ms INTEGER NOT NULL DEFAULT 0,
            tracked_files_json TEXT NOT NULL DEFAULT '[]',
            category_strikes_json TEXT NOT NULL DEFAULT '{}',
            stop_bounce_sha TEXT NOT NULL DEFAULT '',
            stop_bounce_count INTEGER NOT NULL DEFAULT 0,
            updated_ms INTEGER NOT NULL DEFAULT 0,
            surface_mandate TEXT NOT NULL DEFAULT '',
            surface_mandate_reason TEXT NOT NULL DEFAULT '',
            live_canvas_app_shots INTEGER NOT NULL DEFAULT 0,
            last_live_canvas_app_shot_ms INTEGER NOT NULL DEFAULT 0,
            last_live_canvas_app_backtest_ms INTEGER NOT NULL DEFAULT 0,
            last_live_canvas_app_bt_verify_ms INTEGER NOT NULL DEFAULT 0,
            shadow_screenshot_paths_json TEXT NOT NULL DEFAULT '[]'
        );
        CREATE TABLE IF NOT EXISTS evidence_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            at_ms INTEGER NOT NULL,
            artifact_sha TEXT NOT NULL,
            subject TEXT NOT NULL DEFAULT '',
            exit_ok INTEGER NOT NULL DEFAULT 1,
            has_container_receipt INTEGER NOT NULL DEFAULT 0,
            container_transcript_steps INTEGER NOT NULL DEFAULT 0,
            container_deployed_sha TEXT NOT NULL DEFAULT '',
            detail TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS sttgf_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            hook TEXT NOT NULL,
            pattern TEXT NOT NULL,
            lattice_state TEXT NOT NULL,
            choice TEXT NOT NULL DEFAULT '',
            probs_json TEXT NOT NULL DEFAULT '{}',
            decision TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            latency_ms REAL NOT NULL DEFAULT 0.0,
            ts_ms INTEGER NOT NULL
        );
        """
    )
    existing_cols = {str(r[1]) for r in con.execute("PRAGMA table_info(evidence_records)").fetchall()}
    for col, spec in _V23_MIGRATIONS:
        if col not in existing_cols:
            con.execute(f"ALTER TABLE evidence_records ADD COLUMN {col} {spec}")
    return con


def compute_artifact_sha(paths: list[str]) -> str:
    """Deterministic SHA-256 over sorted (path, sha256(bytes)). Unreadable files hash explicit MISSING sentinel."""
    if not paths:
        return ""
    h = hashlib.sha256()
    for pstr in sorted(set(paths)):
        p = Path(pstr)
        h.update(pstr.encode("utf-8"))
        h.update(b"\0")
        try:
            if p.exists() and p.is_file():
                h.update(hashlib.sha256(p.read_bytes()).hexdigest().encode("ascii"))
            else:
                h.update(f"MISSING:{pstr}".encode("utf-8"))
        except Exception:
            h.update(f"UNREADABLE:{pstr}".encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()[:32]


def _hash_tree(root: Path) -> str:
    if not root.exists():
        return ""
    files = [
        f for f in sorted(root.rglob("*"))
        if f.is_file() and "__pycache__" not in f.parts and ".git" not in f.parts
    ]
    if not files:
        return ""
    h = hashlib.sha256()
    for f in files:
        rel = str(f.relative_to(root))
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(hashlib.sha256(f.read_bytes()).hexdigest().encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()[:32]


def verify_container_disk_receipt(
    container_name: str = "",
    conv_id: str = "",
    min_mtime_ms: int = 0,
    expected_plugin_sha: str = "",
) -> ContainerDiskReceipt:
    """Verify REAL agy-container-test disk receipts strictly owned by conv_id (zero cross-session stealing)."""
    state_root = _state_root()
    if not state_root.exists():
        return ContainerDiskReceipt(
            container_name=container_name,
            backend="",
            model="",
            plan_sha="",
            meta_mtime_ms=0,
            transcript_path="",
            real_user_turns=0,
            real_model_steps=0,
            verify_gate_db_rows=0,
            deployed_sha="",
            valid=False,
            missing_reasons=("STTGF_CONTAINER_EVIDENCE_MISSING: state/agy-ct directory absent",),
        )

    candidates: list[Path] = []
    if container_name:
        d = state_root / container_name
        if d.is_dir():
            candidates = [d]
    elif conv_id:
        # STRICT ownership isolation: ONLY containers owned by this exact conv_id!
        reg_p = state_root / "session_registry.json"
        owned_names: list[str] = []
        if reg_p.exists():
            try:
                reg = json.loads(reg_p.read_text(encoding="utf-8"))
                bound = (reg.get("sessions") or {}).get(conv_id, {}).get("containerName")
                if bound:
                    owned_names.append(str(bound))
                c_entries = [
                    (str(cname), str((cinfo or {}).get("updatedAt") or ""))
                    for cname, cinfo in (reg.get("containers") or {}).items()
                    if isinstance(cinfo, dict) and str(cinfo.get("ownerConversationId") or "") == conv_id
                ]
                c_entries.sort(key=lambda x: x[1], reverse=True)
                for cname, _ in c_entries:
                    if cname not in owned_names:
                        owned_names.append(cname)
            except Exception:
                pass
        # Also scan meta.json ownerConversationId directly in case session_registry.json lagged
        if not owned_names:
            for d in state_root.iterdir():
                mp = d / "meta.json"
                if d.is_dir() and mp.exists():
                    try:
                        m = json.loads(mp.read_text(encoding="utf-8"))
                        if str(m.get("ownerConversationId") or "") == conv_id:
                            owned_names.append(d.name)
                    except Exception:
                        continue
        for cname in owned_names:
            d = state_root / cname
            if d.is_dir() and (d / "meta.json").exists():
                candidates.append(d)
        if not candidates:
            return ContainerDiskReceipt(
                container_name="",
                backend="",
                model="",
                plan_sha="",
                meta_mtime_ms=0,
                transcript_path="",
                real_user_turns=0,
                real_model_steps=0,
                verify_gate_db_rows=0,
                deployed_sha="",
                valid=False,
                missing_reasons=(
                    f"STTGF_CONTAINER_EVIDENCE_MISSING: no container bound to conversationId {conv_id[:12]} in session_registry.json",
                ),
            )
    else:
        dirs = [d for d in state_root.iterdir() if d.is_dir() and (d / "meta.json").exists()]
        dirs.sort(key=lambda p: (p / "meta.json").stat().st_mtime, reverse=True)
        candidates = dirs[:1]

    if not candidates:
        return ContainerDiskReceipt(
            container_name=container_name,
            backend="",
            model="",
            plan_sha="",
            meta_mtime_ms=0,
            transcript_path="",
            real_user_turns=0,
            real_model_steps=0,
            verify_gate_db_rows=0,
            deployed_sha="",
            valid=False,
            missing_reasons=("STTGF_CONTAINER_EVIDENCE_MISSING: no container meta.json found under state/agy-ct/",),
        )

    best_invalid: ContainerDiskReceipt | None = None
    for cdir in candidates:
        meta_p = cdir / "meta.json"
        missing: list[str] = []
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            meta_mtime_ms = int(meta_p.stat().st_mtime * 1000)
        except Exception as exc:
            missing.append(f"STTGF_CONTAINER_EVIDENCE_MISSING: unreadable meta.json ({exc})")
            meta = {}
            meta_mtime_ms = 0

        # Inspect REAL container transcripts under home/.gemini/antigravity-cli/brain/*/
        brain_root = cdir / "home/.gemini/antigravity-cli/brain"
        tpaths = sorted(brain_root.glob("*/.system_generated/logs/transcript.jsonl")) if brain_root.exists() else []
        if not tpaths and brain_root.exists():
            tpaths = sorted(brain_root.glob("*/.system_generated/logs/chunks/transcript_full/*.jsonl"))

        best_tp = ""
        real_user_turns = 0
        real_model_steps = 0
        latest_tp_mtime_ms = meta_mtime_ms
        for tp in tpaths:
            try:
                latest_tp_mtime_ms = max(latest_tp_mtime_ms, int(tp.stat().st_mtime * 1000))
                u_cnt = 0
                m_cnt = 0
                for ln in tp.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not ln.strip():
                        continue
                    obj = json.loads(ln)
                    if obj.get("source") == "USER_EXPLICIT" and obj.get("type") == "USER_INPUT":
                        u_cnt += 1
                    elif obj.get("source") == "MODEL" and obj.get("type") == "PLANNER_RESPONSE":
                        m_cnt += 1
                if (u_cnt + m_cnt) > (real_user_turns + real_model_steps):
                    real_user_turns = u_cnt
                    real_model_steps = m_cnt
                    best_tp = str(tp)
            except Exception:
                continue

        if real_user_turns < 1 or real_model_steps < 1:
            missing.append(
                f"STTGF_CONTAINER_EVIDENCE_MISSING: container '{cdir.name}' has {real_user_turns} real user turns and {real_model_steps} real model steps (need >=1 each)"
            )

        if min_mtime_ms > 0 and latest_tp_mtime_ms < min_mtime_ms:
            missing.append(
                f"STTGF_CONTAINER_SHA_STALE: container '{cdir.name}' last activity ({latest_tp_mtime_ms}) predates latest edit ({min_mtime_ms})"
            )

        # Inspect container verify_gate.sqlite / sttgf_evidence.sqlite rows
        db_rows = 0
        for db_name in ("verify_gate.sqlite", "sttgf_evidence.sqlite"):
            db_p = cdir / "home/.gemini/config/state" / db_name
            if db_p.exists():
                try:
                    c = sqlite3.connect(str(db_p), timeout=2.0)
                    for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                        if t == "sqlite_sequence":
                            continue
                        db_rows += int(c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])
                    c.close()
                except Exception:
                    pass

        # Round-2 Bug #3 fix: hash standalone antigravity-sttgf (fallback to swe-core only if absent)
        deployed_dir = cdir / "home/.gemini/config/plugins/antigravity-sttgf"
        if not deployed_dir.exists():
            deployed_dir = cdir / "home/.gemini/config/plugins/antigravity-swe-core"
        deployed_sha = _hash_tree(deployed_dir)
        if expected_plugin_sha and deployed_sha and deployed_sha != expected_plugin_sha:
            missing.append(
                f"STTGF_CONTAINER_SHA_STALE: deployed_sha={deployed_sha} != expected={expected_plugin_sha}"
            )

        # Read JESL workflow state & in-container AST coverage receipt if present
        cov_ok = True
        cov_summary: dict[str, Any] = {}
        cov_deficits: tuple[str, ...] = ()
        cards_passed = 0
        cards_total = 0
        wf_state_p = cdir / "jesl_workflow_state.json"
        if wf_state_p.exists():
            try:
                wf_st = json.loads(wf_state_p.read_text(encoding="utf-8"))
                results = wf_st.get("results") or []
                cards_total = int(wf_st.get("deck_cards_total") or len(results))
                cards_passed = sum(1 for r in results if isinstance(r, dict) and r.get("status") == "PASS")
                if "coverage_ok" in wf_st:
                    cov_ok = bool(wf_st.get("coverage_ok"))
                cov_summary = dict(wf_st.get("coverage_summary") or {})
                cov_deficits = tuple(str(x) for x in (wf_st.get("coverage_deficits") or []))
            except Exception:
                pass

        rec = ContainerDiskReceipt(
            container_name=str(meta.get("name") or cdir.name),
            backend=str(meta.get("backend") or "bwrap"),
            model=str(meta.get("model") or ""),
            plan_sha=str(meta.get("planSha") or ""),
            meta_mtime_ms=latest_tp_mtime_ms,
            transcript_path=best_tp,
            real_user_turns=real_user_turns,
            real_model_steps=real_model_steps,
            verify_gate_db_rows=db_rows,
            deployed_sha=deployed_sha,
            valid=len(missing) == 0,
            missing_reasons=tuple(missing),
            coverage_ok=cov_ok,
            coverage_summary=cov_summary,
            coverage_deficits=cov_deficits,
            cards_passed=cards_passed,
            cards_total=cards_total,
        )
        if rec.valid:
            return rec
        if best_invalid is None:
            best_invalid = rec

    assert best_invalid is not None
    return best_invalid


def load_record(conv_id: str) -> EvidenceRecord:
    if not conv_id:
        return EvidenceRecord(conv_id="")
    try:
        con = _connect()
        try:
            row = con.execute(
                """
                SELECT artifact_sha, state, mandate_level, mandate_reason, smoke_only,
                       unit_events, container_events, smoke_events,
                       last_edit_ms, last_unit_ms, last_container_ms, last_smoke_ms,
                       tracked_files_json, category_strikes_json,
                       stop_bounce_sha, stop_bounce_count, updated_ms,
                       surface_mandate, surface_mandate_reason,
                       live_canvas_app_shots, last_live_canvas_app_shot_ms,
                       last_live_canvas_app_backtest_ms, last_live_canvas_app_bt_verify_ms,
                       shadow_screenshot_paths_json
                FROM evidence_records WHERE conv_id = ?
                """,
                (conv_id,),
            ).fetchone()
            if not row:
                return EvidenceRecord(conv_id=conv_id, updated_ms=int(time.time() * 1000))
            evs = [
                {
                    "kind": r[0],
                    "at_ms": r[1],
                    "artifact_sha": r[2],
                    "subject": r[3],
                    "exit_ok": bool(r[4]),
                    "has_container_receipt": bool(r[5]),
                    "container_transcript_steps": r[6],
                    "container_deployed_sha": r[7],
                    "detail": r[8],
                }
                for r in con.execute(
                    """
                    SELECT kind, at_ms, artifact_sha, subject, exit_ok,
                           has_container_receipt, container_transcript_steps, container_deployed_sha, detail
                    FROM evidence_events WHERE conv_id = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (conv_id, EVIDENCE_RING_CAP),
                ).fetchall()
            ]
            return EvidenceRecord(
                conv_id=conv_id,
                artifact_sha=row[0],
                state=row[1],
                mandate_level=row[2],
                mandate_reason=row[3],
                smoke_only=bool(row[4]),
                unit_events=int(row[5]),
                container_events=int(row[6]),
                smoke_events=int(row[7]),
                last_edit_ms=int(row[8]),
                last_unit_ms=int(row[9]),
                last_container_ms=int(row[10]),
                last_smoke_ms=int(row[11]),
                tracked_files=json.loads(row[12] or "[]"),
                category_strikes=json.loads(row[13] or "{}"),
                stop_bounce_sha=row[14] or "",
                stop_bounce_count=int(row[15] or 0),
                updated_ms=int(row[16] or 0),
                surface_mandate=str(row[17] or ""),
                surface_mandate_reason=str(row[18] or ""),
                live_canvas_app_shots=int(row[19] or 0),
                last_live_canvas_app_shot_ms=int(row[20] or 0),
                last_live_canvas_app_backtest_ms=int(row[21] or 0),
                last_live_canvas_app_bt_verify_ms=int(row[22] or 0),
                shadow_screenshot_paths=json.loads(row[23] or "[]"),
                events=list(reversed(evs)),
            )
        finally:
            con.close()
    except Exception:
        return EvidenceRecord(conv_id=conv_id, updated_ms=int(time.time() * 1000))


def save_record(rec: EvidenceRecord, new_event: EvidenceEvent | None = None) -> None:
    if not rec.conv_id:
        return
    rec.updated_ms = int(time.time() * 1000)
    try:
        con = _connect()
        try:
            con.execute(
                """
                INSERT INTO evidence_records (
                    conv_id, artifact_sha, state, mandate_level, mandate_reason, smoke_only,
                    unit_events, container_events, smoke_events,
                    last_edit_ms, last_unit_ms, last_container_ms, last_smoke_ms,
                    tracked_files_json, category_strikes_json,
                    stop_bounce_sha, stop_bounce_count, updated_ms,
                    surface_mandate, surface_mandate_reason,
                    live_canvas_app_shots, last_live_canvas_app_shot_ms,
                    last_live_canvas_app_backtest_ms, last_live_canvas_app_bt_verify_ms,
                    shadow_screenshot_paths_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(conv_id) DO UPDATE SET
                    artifact_sha=excluded.artifact_sha,
                    state=excluded.state,
                    mandate_level=excluded.mandate_level,
                    mandate_reason=excluded.mandate_reason,
                    smoke_only=excluded.smoke_only,
                    unit_events=excluded.unit_events,
                    container_events=excluded.container_events,
                    smoke_events=excluded.smoke_events,
                    last_edit_ms=excluded.last_edit_ms,
                    last_unit_ms=excluded.last_unit_ms,
                    last_container_ms=excluded.last_container_ms,
                    last_smoke_ms=excluded.last_smoke_ms,
                    tracked_files_json=excluded.tracked_files_json,
                    category_strikes_json=excluded.category_strikes_json,
                    stop_bounce_sha=excluded.stop_bounce_sha,
                    stop_bounce_count=excluded.stop_bounce_count,
                    updated_ms=excluded.updated_ms,
                    surface_mandate=excluded.surface_mandate,
                    surface_mandate_reason=excluded.surface_mandate_reason,
                    live_canvas_app_shots=excluded.live_canvas_app_shots,
                    last_live_canvas_app_shot_ms=excluded.last_live_canvas_app_shot_ms,
                    last_live_canvas_app_backtest_ms=excluded.last_live_canvas_app_backtest_ms,
                    last_live_canvas_app_bt_verify_ms=excluded.last_live_canvas_app_bt_verify_ms,
                    shadow_screenshot_paths_json=excluded.shadow_screenshot_paths_json
                """,
                (
                    rec.conv_id,
                    rec.artifact_sha,
                    rec.state,
                    rec.mandate_level,
                    rec.mandate_reason,
                    1 if rec.smoke_only else 0,
                    rec.unit_events,
                    rec.container_events,
                    rec.smoke_events,
                    rec.last_edit_ms,
                    rec.last_unit_ms,
                    rec.last_container_ms,
                    rec.last_smoke_ms,
                    json.dumps(rec.tracked_files[-60:]),
                    json.dumps(rec.category_strikes),
                    rec.stop_bounce_sha,
                    rec.stop_bounce_count,
                    rec.updated_ms,
                    rec.surface_mandate,
                    rec.surface_mandate_reason[:240],
                    rec.live_canvas_app_shots,
                    rec.last_live_canvas_app_shot_ms,
                    rec.last_live_canvas_app_backtest_ms,
                    rec.last_live_canvas_app_bt_verify_ms,
                    json.dumps(rec.shadow_screenshot_paths[-40:]),
                ),
            )
            if new_event is not None:
                con.execute(
                    """
                    INSERT INTO evidence_events (
                        conv_id, kind, at_ms, artifact_sha, subject, exit_ok,
                        has_container_receipt, container_transcript_steps, container_deployed_sha, detail
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec.conv_id,
                        new_event.kind,
                        new_event.at_ms,
                        new_event.artifact_sha,
                        new_event.subject[:240],
                        1 if new_event.exit_ok else 0,
                        1 if new_event.has_container_receipt else 0,
                        new_event.container_transcript_steps,
                        new_event.container_deployed_sha[:64],
                        new_event.detail[:400],
                    ),
                )
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


def ingest_event(conv_id: str, ev: EvidenceEvent, tracked_path: str = "") -> EvidenceRecord:
    """Pure state-machine transition + SQLite commit (facts only, never prose). C5: flock protected."""
    with _acquire_db_lock():
        rec = load_record(conv_id)
        now_ms = ev.at_ms or int(time.time() * 1000)

        if tracked_path and tracked_path not in rec.tracked_files:
            rec.tracked_files.append(tracked_path)

        if ev.kind == "dist_change" or ev.kind == "source_change":
            new_sha = ev.artifact_sha or compute_artifact_sha(rec.tracked_files)
            if new_sha and new_sha != rec.artifact_sha:
                was_evidenced = rec.state in ("CONTAINER_EVIDENCED", "STALE_AFTER_EDIT") or rec.container_events > 0
                rec.artifact_sha = new_sha
                rec.state = "STALE_AFTER_EDIT" if was_evidenced else "NO_EVIDENCE"
                rec.unit_events = 0
                rec.container_events = 0
                rec.smoke_only = False
                rec.stop_bounce_count = 0
                rec.stop_bounce_sha = new_sha
            rec.last_edit_ms = now_ms
        elif ev.kind == "unit":
            if ev.exit_ok:
                rec.unit_events += 1
                rec.last_unit_ms = now_ms
                if rec.state == "NO_EVIDENCE":
                    rec.state = "UNIT_EVIDENCED"
                rec.smoke_only = False
        elif ev.kind == "smoke":
            # Orthogonal: NEVER promotes EvidenceState!
            rec.smoke_events += 1
            rec.last_smoke_ms = now_ms
            if rec.state == "NO_EVIDENCE":
                rec.smoke_only = True
        elif ev.kind == "container":
            if ev.exit_ok and ev.has_container_receipt and ev.container_transcript_steps >= 1:
                rec.container_events += 1
                rec.last_container_ms = now_ms
                rec.state = "CONTAINER_EVIDENCED"
                rec.smoke_only = False
                # Latch decay: valid container proof clears category strikes, bounce count, & mandate
                rec.category_strikes = {}
                rec.stop_bounce_count = 0
                rec.mandate_level = "NORMAL_DEV"
                rec.mandate_reason = ""

        save_record(rec, new_event=ev)
        return rec


def list_pending_unit_events(conv_id: str) -> list[tuple[int, int]]:
    """Return [(event_id, step_idx), ...] for unit events whose transcript output wasn't flushed yet at PostToolUse."""
    if not conv_id:
        return []
    out: list[tuple[int, int]] = []
    try:
        con = _connect()
        try:
            rows = con.execute(
                "SELECT id, detail FROM evidence_events WHERE conv_id = ? AND kind = 'unit' AND exit_ok = 1 AND detail LIKE '%pending_step_idx=%'",
                (conv_id,),
            ).fetchall()
            for eid, det in rows:
                s = str(det or "")
                idx_s = s.split("pending_step_idx=", 1)[1].split()[0]
                if idx_s.isdigit():
                    out.append((int(eid), int(idx_s)))
        finally:
            con.close()
    except Exception:
        return []
    return out


def _acquire_db_lock():
    """C5 fix: advisory flock around load->mutate->save to prevent parallel tool-call lost updates."""
    import contextlib
    import fcntl

    @contextlib.contextmanager
    def _cm():
        lp = _db_path().with_suffix(".lock")
        lp.parent.mkdir(parents=True, exist_ok=True)
        fh = lp.open("a+", encoding="utf-8")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            fh.close()

    return _cm()


def resolve_pending_unit_event(conv_id: str, event_id: int, exit_ok: bool) -> EvidenceRecord:
    """Reconcile a pending unit event once transcript.jsonl flushes its real exit code (Bug #28 + C1 fix).
    C1 fix: NEVER decrement current post-fix unit_events when an older pre-edit failing test reconciles."""
    with _acquire_db_lock():
        rec = load_record(conv_id)
        ev_sha = ""
        ev_at_ms = 0
        try:
            con = _connect()
            try:
                row = con.execute("SELECT artifact_sha, at_ms FROM evidence_events WHERE id = ?", (event_id,)).fetchone()
                if row:
                    ev_sha = str(row[0] or "")
                    ev_at_ms = int(row[1] or 0)
                con.execute(
                    "UPDATE evidence_events SET exit_ok = ?, detail = ? WHERE id = ?",
                    (1 if exit_ok else 0, f"reconciled unit exit_ok={exit_ok}", event_id),
                )
                con.commit()
            finally:
                con.close()
        except Exception:
            return rec
        belongs_to_current_artifact = (not rec.artifact_sha or ev_sha == rec.artifact_sha) and (ev_at_ms >= rec.last_edit_ms)
        if not exit_ok and belongs_to_current_artifact:
            rec.unit_events = max(0, rec.unit_events - 1)
            if rec.unit_events == 0:
                rec.last_unit_ms = 0
                if rec.state == "UNIT_EVIDENCED" and rec.container_events == 0:
                    rec.state = "NO_EVIDENCE"
            save_record(rec)
        return rec


def record_shadow_screenshot(conv_id: str, path: str, at_ms: int = 0) -> EvidenceRecord:
    """Record an offscreen shadow-viewport screenshot path so Stop Branch B refuses shadow-PNG laundering. C5: flock protected."""
    with _acquire_db_lock():
        rec = load_record(conv_id)
        now_ms = at_ms or int(time.time() * 1000)
        norm = (path or "__shadow_screenshot__").strip()
        if norm and norm not in rec.shadow_screenshot_paths:
            rec.shadow_screenshot_paths.append(norm)
        save_record(
            rec,
            new_event=EvidenceEvent(
                kind="shadow_screenshot",
                at_ms=now_ms,
                artifact_sha=rec.artifact_sha,
                subject=norm[:240],
                exit_ok=True,
                detail=f"shadow viewport screenshot tainted: {norm[:200]}",
            ),
        )
        return rec


_BT_NON_BLANK_POS_RE = re.compile(
    r'(?:"?(?:hasPV|hasIndicator|attached|rendered|non_blank)"?\s*[:=]\s*true\b|'
    r'"?drawings"?\s*[:=]\s*[1-9]\d*|'
    r'"?indicatorCount"?\s*[:=]\s*[1-9]\d*)',
    re.I,
)
_BT_NON_BLANK_NEG_RE = re.compile(
    r'(?:"?(?:hasPV|hasIndicator)"?\s*[:=]\s*false\b|"?drawings"?\s*[:=]\s*0\b|"?blank"?\s*[:=]\s*true\b)',
    re.I,
)


def record_live_canvas_app_event(
    conv_id: str,
    verb: str,
    to_tab: str = "",
    target: str = "",
    at_ms: int = 0,
    result_text: str = "",
) -> EvidenceRecord:
    """Record genuine live CanvasApp sidebar actions (`canvas_app_plugin`) — strictly excludes shadow surfaces.

    Gap 1 (example-project f602c583): Backtest verification requires BOTH switching to the Backtest tab + live shot
    AND a live `eval`/`state` receipt confirming non-blank target indicator presence (`hasPV=true` / `drawings>0`).
    """
    with _acquire_db_lock():
        rec = load_record(conv_id)
        now_ms = at_ms or int(time.time() * 1000)
        v = (verb or "").strip().lower()
        tab = (to_tab or "").strip().lower()
        tgt = (target or "session").strip().lower()
        if tgt == "shadow":
            return rec
        # C4 fix: reject soft JSON errors (`{"ok": false}`, `"isError":true`, `"error": "..."`) before counting live shots or tabs
        rlow = (result_text or "").lower()
        if (
            '"ok": false' in rlow
            or '"ok":false' in rlow
            or '"iserror": true' in rlow
            or '"iserror":true' in rlow
            or re.search(r'"error"\s*:\s*(?:"[^"]+|\{|\[|true)', rlow)
        ):
            return rec
        updated = False
        canvas_verified = False
        if v in ("shot", "look"):
            rec.live_canvas_app_shots += 1
            rec.last_live_canvas_app_shot_ms = now_ms
            updated = True
        elif v == "backtest" or (v == "tab" and tab in ("backtest", "bt", "room")):
            rec.last_live_canvas_app_backtest_ms = now_ms
            updated = True
        elif v in ("eval", "state", "status") and rec.last_live_canvas_app_backtest_ms > 0:
            rtxt = result_text or ""
            if _BT_NON_BLANK_POS_RE.search(rtxt) and not _BT_NON_BLANK_NEG_RE.search(rtxt):
                rec.last_live_canvas_app_bt_verify_ms = now_ms
                canvas_verified = True
                updated = True
        if updated:
            save_record(
                rec,
                new_event=EvidenceEvent(
                    kind="canvas_app_live",
                    at_ms=now_ms,
                    artifact_sha=rec.artifact_sha,
                    subject=f"canvas_app_plugin:{v}:{tab or tgt}",
                    exit_ok=True,
                    detail=f"live canvas-app verb={v} tab={tab} target={tgt} shots={rec.live_canvas_app_shots} bt_canvas={canvas_verified}",
                ),
            )
        return rec


def record_pending_bt_check(conv_id: str, step_idx: int, at_ms: int = 0) -> None:
    """Record a canvas_app_plugin eval/state call whose MCP result has not flushed to transcript.jsonl yet. C5: flock protected."""
    with _acquire_db_lock():
        rec = load_record(conv_id)
        if rec.last_live_canvas_app_backtest_ms <= 0:
            return
        now_ms = at_ms or int(time.time() * 1000)
        save_record(
            rec,
            new_event=EvidenceEvent(
                kind="canvas_app_bt_pending",
                at_ms=now_ms,
                artifact_sha=rec.artifact_sha,
                subject=f"canvas_app_plugin:eval:step={step_idx}",
                exit_ok=True,
                detail=f"pending_bt_step_idx={int(step_idx)}",
            ),
        )


def list_pending_bt_events(conv_id: str) -> list[tuple[int, int, int]]:
    """Return [(event_id, step_idx, at_ms), ...] for pending Backtest eval/state checks."""
    if not conv_id:
        return []
    out: list[tuple[int, int, int]] = []
    try:
        con = _connect()
        try:
            rows = con.execute(
                "SELECT id, detail, at_ms FROM evidence_events WHERE conv_id = ? AND kind = 'canvas_app_bt_pending' AND detail LIKE '%pending_bt_step_idx=%'",
                (conv_id,),
            ).fetchall()
            for eid, det, at_ms in rows:
                s = str(det or "")
                idx_s = s.split("pending_bt_step_idx=", 1)[1].split()[0]
                if idx_s.isdigit():
                    out.append((int(eid), int(idx_s), int(at_ms or 0)))
        finally:
            con.close()
    except Exception:
        return []
    return out


def resolve_pending_bt_event(conv_id: str, event_id: int, result_text: str, at_ms: int = 0) -> EvidenceRecord:
    """Reconcile a pending Backtest eval/state receipt once transcript.jsonl flushes its output. C5: flock protected."""
    with _acquire_db_lock():
        rec = load_record(conv_id)
        rtxt = result_text or ""
        verified = bool(_BT_NON_BLANK_POS_RE.search(rtxt) and not _BT_NON_BLANK_NEG_RE.search(rtxt))
        try:
            con = _connect()
            try:
                con.execute(
                    "UPDATE evidence_events SET kind = 'canvas_app_live', exit_ok = ?, detail = ? WHERE id = ?",
                    (1 if verified else 0, f"reconciled bt_canvas={verified}", event_id),
                )
                con.commit()
            finally:
                con.close()
        except Exception:
            return rec
        if verified:
            ts = at_ms or int(time.time() * 1000)
            if ts > rec.last_live_canvas_app_bt_verify_ms:
                rec.last_live_canvas_app_bt_verify_ms = ts
                save_record(rec)
        return rec


def record_strike(conv_id: str, category: str) -> tuple[int, bool]:
    """Increment category strike bucket; returns (strikes, escalated >= 3). C5: flock protected."""
    with _acquire_db_lock():
        rec = load_record(conv_id)
        cur = int(rec.category_strikes.get(category, 0)) + 1
        rec.category_strikes[category] = cur
        save_record(rec)
        return cur, cur >= 3


def log_audit(
    conv_id: str,
    hook: str,
    pattern: str,
    lattice_state: str,
    decision: str,
    detail: str,
    choice: str = "",
    probs: dict[str, Any] | None = None,
    latency_ms: float = 0.0,
) -> None:
    try:
        con = _connect()
        try:
            con.execute(
                """
                INSERT INTO sttgf_audit_log (
                    conv_id, hook, pattern, lattice_state, choice, probs_json, decision, detail, latency_ms, ts_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conv_id,
                    hook,
                    pattern,
                    lattice_state,
                    choice,
                    json.dumps(probs or {}),
                    decision,
                    detail[:500],
                    round(latency_ms, 2),
                    int(time.time() * 1000),
                ),
            )
            con.commit()
        finally:
            con.close()
    except Exception:
        pass

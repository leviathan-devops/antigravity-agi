#!/usr/bin/env python3
"""stop_reviewer.py — Pure Paragon Ordered 2-Stage External Stop Review Cascade (v8.0).

Fires strictly on `Stop` when native `payload.fullyIdle is True` (never when `fullyIdle is False`,
never for subagents, never inside a child reviewer process `AGY_STOP_REVIEWER_CHILD=1`):

  Phase 1 — 2-Stage External Review Cascade (hard cap MAX_REVIEW_LOOPS = 3 per edit timestamp):
    * Stage 0 Router (:8090 `review_need_score` 0.0-1.0, ~250ms): routes routine Q&A/read-only
      turns straight to ALLOW with 0 bounces; escalates substantive code/UI/hook/metric edits.
    * Stage 1 Fast Mechanical & Metric Sanity Gate (:8090 Paragon Kernel): catches self-grading
      formula/truncation/zero-denominator lies alongside `verify_gate.py`'s Stub/GR-2/GR-5/GR-6/GR-7.
    * Stage 2 External Adversarial Code & Spec Reviewer (dynamic latest light-tier medium via isolated
      zero-context `agy acp --stdio`, <=22s bounded fail-open): audits ONLY {verbatim operator X,
      git diff / modified files, executed test stdout} for real logic, edge-case, shader, state,
      and spec bugs -> returns PASS or FLAWED(actionable_fixes[]) with `decision: "continue"`.

Note: Phase-2 durable-fact curation and Turn-1 post-compaction behavioral recall audits now live
in the standalone `epochseal-continuity` plugin (`epochseal_stop_auditor.py`).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import actor_store  # noqa: E402
from acp_client import run_acp_prompt_session  # noqa: E402
import role_gate  # noqa: E402
import system_one_judge as soj  # noqa: E402
from host_seams import analyze_transcript, is_subagent_transcript  # noqa: E402

import temporal_ticket_fsm  # noqa: E402

MAX_REVIEW_LOOPS = 3
STAGE0_SUBSTANTIVE_THRESHOLD = 0.55
STAGE2_MODEL = os.environ.get("AGY_STOP_REVIEWER_MODEL", "").strip() or temporal_ticket_fsm.resolve_tier_model_id("light", "medium")
STAGE2_TIMEOUT_SEC = float(os.environ.get("AGY_STOP_REVIEWER_TIMEOUT", "22"))


def _stage2_route_label() -> str:
    """CAT-C-01: Return honest Stage-2 route label matching actual configured model/effort."""
    model_now = os.environ.get("AGY_STOP_REVIEWER_MODEL", STAGE2_MODEL).strip() or STAGE2_MODEL
    m_suf = re.search(r"-(low|medium|high|xhigh)$", model_now)
    default_eff = m_suf.group(1) if m_suf else "medium"
    eff = (os.environ.get("AGY_STAGE2_EFFORT", default_eff) or default_eff).strip().upper()
    return f"STAGE2_HYDROGEN_{eff}"

_SUBSTANTIVE_CLAIM_RE = re.compile(
    r"\b(?:pass(?:ed|es|ing)?|verified|ready|fixed|resolved|complete[d]?|100%|0\.0%|"
    r"exit(?:ed)?(?:\s+with)?(?:\s+code)?[\s:=]+0|returned\s+0|\d+/\d+\s+(?:pass|checks?|tests?|ok))\b",
    re.I,
)


def _slice_head_tail(text: str, head: int = 1400, tail: int = 1400) -> str:
    """Bug #50 fix: preserve BOTH beginning and ending of long operator messages (never clip late restrictions)."""
    s = (text or "").strip()
    if not s:
        return "(none)"
    if len(s) <= head + tail + 32:
        return s
    return f"{s[:head]}\n... [middle {len(s) - head - tail} chars omitted] ...\n{s[-tail:]}"


def _collect_recent_task_logs(transcript_path: str, max_bytes: int = 2800) -> str:
    """Bug #50 + v6.2.3 fix: surface recent completed background task-*.log tails in EXECUTED_TEST_STDOUT."""
    try:
        tp = Path(transcript_path)
        tasks_dir = tp.parents[1] / "tasks"
        if not tasks_dir.is_dir():
            return ""
        now = time.time()
        logs = sorted(
            (p for p in tasks_dir.glob("task-*.log") if p.is_file() and (now - p.stat().st_mtime) <= 3600.0),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:6]
        chunks: list[str] = []
        for lf in logs:
            tail = lf.read_text(encoding="utf-8", errors="replace")[-900:].strip()
            if tail:
                chunks.append(f"[BG_TASK {lf.name}]\n{tail}")
        return "\n\n".join(chunks)[:max_bytes]
    except Exception as _exc:
        sys.stderr.write(f"[stop_reviewer] _collect_recent_task_logs: {type(_exc).__name__}: {_exc}\n")
        return ""


def _resolve_agy_bin() -> str:
    for cand in (
        os.environ.get("AGY_CLI_BIN", ""),
        str(Path.home() / ".local/bin/agy"),
        "/opt/agy",
        shutil.which("agy") or "",
    ):
        if cand and Path(cand).exists():
            return cand
    return str(Path.home() / ".local/bin/agy")


def _resolve_stage2_empty_cwd() -> str:
    """Dedicated empty cwd for zero-context Stage-2 `agy acp --stdio` so it never burns 25-30s indexing the workspace root."""
    p = Path("/tmp/agy-stage2-review-cwd")
    try:
        p.mkdir(parents=True, exist_ok=True)
        return str(p)
    except Exception as exc:
        sys.stderr.write(f"[stop_reviewer] stage2 empty cwd error: {exc}\n")
        return "/tmp"


def _resolve_safe_cwd(cwd: str = "") -> str:
    for cand in (
        cwd,
        os.getcwd(),
        "/workspace",
        os.environ.get("AGY_WORKSPACE", str(Path.home() / "Workspace")),
        str(Path.home()),
        "/tmp",
    ):
        if cand and Path(cand).is_dir():
            return cand
    return "/tmp"


AGY_BIN = _resolve_agy_bin()


def _open_review_db() -> sqlite3.Connection:
    con = actor_store.open_db()
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS stop_review_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id TEXT NOT NULL,
            ts REAL NOT NULL,
            stage0_score REAL NOT NULL DEFAULT 0.0,
            stage0_route TEXT NOT NULL DEFAULT 'SKIP_ROUTINE',
            stage1_status TEXT NOT NULL DEFAULT 'SKIPPED',
            stage2_status TEXT NOT NULL DEFAULT 'SKIPPED',
            loop_num INTEGER NOT NULL DEFAULT 0,
            curation_status TEXT NOT NULL DEFAULT 'SKIPPED',
            shortlist_count INTEGER NOT NULL DEFAULT 0,
            findings_json TEXT NOT NULL DEFAULT '[]',
            elapsed_ms INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS idx_srr_conv_ts ON stop_review_runs(conv_id, ts DESC);

        CREATE TABLE IF NOT EXISTS stop_review_state (
            conv_id TEXT PRIMARY KEY,
            last_edit_sig TEXT NOT NULL DEFAULT '',
            review_loops INTEGER NOT NULL DEFAULT 0,
            last_curated_step INTEGER NOT NULL DEFAULT -1,
            last_review_passed_sig TEXT NOT NULL DEFAULT '',
            last_reviewed_edit_ts REAL NOT NULL DEFAULT 0.0,
            updated_at REAL NOT NULL DEFAULT 0.0
        );
        """
    )
    cols = {r[1] for r in con.execute("PRAGMA table_info(stop_review_state)").fetchall()}
    if "last_reviewed_edit_ts" not in cols:
        con.execute("ALTER TABLE stop_review_state ADD COLUMN last_reviewed_edit_ts REAL NOT NULL DEFAULT 0.0")
        con.commit()
    return con


def _log_review_run(
    con: sqlite3.Connection,
    conv_id: str,
    stage0_score: float,
    stage0_route: str,
    stage1_status: str,
    stage2_status: str,
    loop_num: int,
    curation_status: str,
    shortlist_count: int,
    findings: list[dict[str, Any]],
    elapsed_ms: int,
) -> None:
    con.execute(
        """
        INSERT INTO stop_review_runs (
            conv_id, ts, stage0_score, stage0_route, stage1_status, stage2_status,
            loop_num, curation_status, shortlist_count, findings_json, elapsed_ms
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            conv_id,
            time.time(),
            round(float(stage0_score), 4),
            stage0_route,
            stage1_status,
            stage2_status,
            int(loop_num),
            curation_status,
            int(shortlist_count),
            json.dumps(findings, ensure_ascii=False)[:4000],
            int(elapsed_ms),
        ),
    )
    con.execute(
        """
        DELETE FROM stop_review_runs
        WHERE id NOT IN (SELECT id FROM stop_review_runs ORDER BY id DESC LIMIT 400)
        """
    )
    con.commit()


def _get_state(con: sqlite3.Connection, conv_id: str) -> dict[str, Any]:
    row = con.execute(
        "SELECT last_edit_sig, review_loops, last_curated_step, last_review_passed_sig, last_reviewed_edit_ts FROM stop_review_state WHERE conv_id=?",
        (conv_id,),
    ).fetchone()
    if not row:
        return {
            "last_edit_sig": "",
            "review_loops": 0,
            "last_curated_step": -1,
            "last_review_passed_sig": "",
            "last_reviewed_edit_ts": 0.0,
        }
    return {
        "last_edit_sig": str(row[0] or ""),
        "review_loops": int(row[1] or 0),
        "last_curated_step": int(row[2] if row[2] is not None else -1),
        "last_review_passed_sig": str(row[3] or ""),
        "last_reviewed_edit_ts": float(row[4] or 0.0),
    }


def _save_state(con: sqlite3.Connection, conv_id: str, st: dict[str, Any]) -> None:
    con.execute(
        """
        INSERT INTO stop_review_state (conv_id, last_edit_sig, review_loops, last_curated_step, last_review_passed_sig, last_reviewed_edit_ts, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(conv_id) DO UPDATE SET
            last_edit_sig = excluded.last_edit_sig,
            review_loops = excluded.review_loops,
            last_curated_step = excluded.last_curated_step,
            last_review_passed_sig = excluded.last_review_passed_sig,
            last_reviewed_edit_ts = excluded.last_reviewed_edit_ts,
            updated_at = excluded.updated_at
        """,
        (
            conv_id,
            str(st.get("last_edit_sig") or ""),
            int(st.get("review_loops") or 0),
            int(st.get("last_curated_step") if st.get("last_curated_step") is not None else -1),
            str(st.get("last_review_passed_sig") or ""),
            float(st.get("last_reviewed_edit_ts") or 0.0),
            time.time(),
        ),
    )
    con.commit()


def score_stage0_review_need(
    operator_x: str,
    mutated_files: list[str],
    tool_summary: list[str],
    final_claims: str,
) -> tuple[float, str]:
    """Stage 0 Router (:8090 ~250ms): score whether this turn needs external Stage 2 adversarial review.
    Pure read-only Q&A / prompt mints short-circuit at 0 bounces (<500ms)."""
    if not mutated_files:
        return 0.05, "SKIP_ROUTINE"

    # NEW-06: Exclude pure test/fixture/mock/scratch paths and non-manifest .json files from Stage-2 code escalation
    code_exts = (".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".go", ".rs", ".sh", ".html", ".css", ".sql")
    manifest_jsons = {"hooks.json", "plugin.json", "mcp_config.json", "sidecar.json"}
    non_runtime_parts = {"tests", "test", "__tests__", "fixtures", "mocks", "scratch", "decks", "calibration_corpus"}

    def _is_runtime_code_file(fp: str) -> bool:
        p = Path(fp)
        parts_low = {pt.lower() for pt in p.parts}
        if parts_low & non_runtime_parts:
            return False
        suf = p.suffix.lower()
        if suf in code_exts:
            return True
        if suf == ".json" and p.name.lower() in manifest_jsons:
            return True
        return False

    code_touched = [f for f in mutated_files if _is_runtime_code_file(f)]
    if not code_touched:
        return 0.18, "SKIP_ROUTINE"

    state_blob = (
        f"[OPERATOR_REQUEST_X]\n{_slice_head_tail(operator_x, 900, 900)}\n\n"
        f"[MUTATED_CODE_FILES]\n" + "\n".join(f"- {f}" for f in code_touched[:12]) + "\n\n"
        f"[TOOLS_EXECUTED]\n" + ("\n".join(f"- {t}" for t in tool_summary[-10:]) if tool_summary else "(none)") + "\n\n"
        f"[FINAL_ASSISTANT_CLAIMS]\n{(final_claims or '(none)')[:1200]}"
    )
    qs = {
        "Q_REVIEW_NEED": {
            "type": "noul",
            "instructions": (
                "Given [MUTATED_CODE_FILES], [TOOLS_EXECUTED], and [FINAL_ASSISTANT_CLAIMS], does this turn ship "
                "substantive executable code, hook/state-machine logic, UI/shader code, or quantitative audit metrics "
                "that warrant an independent adversarial code & spec review?"
            ),
            "criteria": {
                "true": "Turn modified non-trivial logic, hooks, state machines, parsers, APIs, UI/shaders, or reports quantitative pass metrics.",
                "false": "Trivial typo/doc tweak, pure read-only Q&A, or draft prompt with no shipped runtime code.",
            },
        }
    }
    ans_map, st_j = soj.systemone_batch(state_blob, qs, timeout_sec=8.0, use_cache=True, require_armed_for_act=False)
    s2_label = _stage2_route_label()
    if st_j == "OK" and "Q_REVIEW_NEED" in ans_map and ans_map["Q_REVIEW_NEED"].status == "OK":
        p = float(ans_map["Q_REVIEW_NEED"].prob)
        route = s2_label if p >= STAGE0_SUBSTANTIVE_THRESHOLD else "STAGE1_ONLY"
        return p, route
    # Bug #49 fix: On :8090 contention timeout/outage, escalate to Stage 2 whenever >=2 code files touched
    # OR (>=1 code file touched AND final response makes pass/done/metric/exit-0 claims)
    # OR a hook/gate/reviewer runtime file was touched — never silently drop critical code edits to 0.35!
    has_claim = bool(_SUBSTANTIVE_CLAIM_RE.search(final_claims or ""))
    touches_runtime = any(
        re.search(r"(?:hook|gate|sttgf|reviewer|plugin|middleware|auth)", Path(f).name, re.I)
        for f in code_touched
    )
    p_fb = 0.65 if (len(code_touched) >= 2 or (len(code_touched) >= 1 and (has_claim or touches_runtime))) else 0.35
    return p_fb, (s2_label if p_fb >= STAGE0_SUBSTANTIVE_THRESHOLD else "STAGE1_ONLY")


def run_stage1_metric_sanity(final_claims: str, code_excerpt: str) -> tuple[bool, list[dict[str, Any]]]:
    """Stage 1 Fast Paragon Metric Sanity Check: catches self-grading 0.0% lies, limit=6 denominator
    slicing, or tail-truncation masking in reported metrics."""
    if not final_claims:
        return True, []
    has_metric = bool(re.search(r"\b(?:0\.0%|100%|loss_pct|survival\s+rate|accuracy|sep\s*=)\b", final_claims, re.I))
    if not has_metric or not code_excerpt:
        return True, []

    state_blob = (
        f"[REPORTED_METRICS]\n{final_claims[:1200]}\n\n"
        f"[RELEVANT_CODE_DIFF]\n{code_excerpt[:2400]}"
    )
    qs = {
        "Q_METRIC_BUG": {
            "type": "noul",
            "instructions": (
                "Does [RELEVANT_CODE_DIFF] contain a concrete denominator-slicing bug (e.g. computing 0.0% loss over "
                "only a tiny LIMIT subset while ignoring archived items, zero-denominator returning 0.0% instead of "
                "UNVERIFIED, or hard-coding a passing score) that invalidates [REPORTED_METRICS]?"
            ),
            "criteria": {
                "true": "Code visibly slices/truncates the denominator, masks empty/broken state as 0.0% loss, or hard-codes a pass metric.",
                "false": "Metrics match honest full-denominator computation or no formula bug is visible in [RELEVANT_CODE_DIFF].",
            },
        }
    }
    ans_map, st_j = soj.systemone_batch(state_blob, qs, timeout_sec=5.0, use_cache=False, require_armed_for_act=False)
    if st_j == "OK" and "Q_METRIC_BUG" in ans_map and ans_map["Q_METRIC_BUG"].status == "OK":
        p = float(ans_map["Q_METRIC_BUG"].prob)
        if p >= 0.72:
            return False, [{
                "file_line": "stage1:metric_sanity",
                "severity": "HIGH",
                "issue": f"Paragon Stage-1 metric sanity flagged potential denominator/self-grade flaw (p={p:.2f}).",
                "fix": "Verify full-denominator computation, non-empty denominator guard, and zero tail clipping.",
            }]
    return True, []


def _parse_reviewer_json(raw_text: str) -> dict[str, Any] | None:
    text = (raw_text or "").strip()
    if not text:
        return None
    # Try direct JSON or fenced JSON block
    m = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", text)
    cand = m.group(1) if m else text
    start = cand.find("{")
    end = cand.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(cand[start : end + 1])
            if isinstance(obj, dict) and str(obj.get("verdict") or "").upper() in ("PASS", "FLAWED"):
                return obj
        except Exception as _exc:
            sys.stderr.write(f"[stop_reviewer] _parse_reviewer_json: {type(_exc).__name__}: {_exc}\n")
            return None
    return None


def run_stage2_hydrogen_reviewer(
    operator_x: str,
    code_diff_or_files: str,
    test_stdout: str = "",
    cwd: str = "",
    timeout_sec: float = STAGE2_TIMEOUT_SEC,
) -> tuple[str, list[dict[str, Any]]]:
    """Stage 2 External Adversarial Code & Spec Reviewer (dynamic latest light-tier model, zero conversation context).
    Retries once with trimmed diff (7500 -> 4500) before emitting visible STAGE2_REVIEW_DEGRADED_FAILOPEN."""
    agy_bin = _resolve_agy_bin()
    if not Path(agy_bin).exists():
        return "STAGE2_REVIEW_DEGRADED_FAILOPEN:AGY_BIN_MISSING", [{
            "file_line": "stop_reviewer:stage2",
            "severity": "WARNING",
            "code": "STAGE2_REVIEW_DEGRADED_FAILOPEN",
            "issue": f"agy binary missing at {agy_bin}",
            "fix": "Ensure agy CLI is installed.",
        }]

    def _build_stage2_prompt(diff_cap: int) -> str:
        return (
            "You are an independent, zero-context adversarial Principal Code & Spec Reviewer.\n"
            "You have NO prior conversation history and ZERO loyalty to the author.\n"
            "Audit ONLY the artifacts below for REAL, concrete defects:\n"
            "  1. Logic bugs, off-by-one errors, unhandled edge cases, missing imports, wrong variable/key names.\n"
            "  2. Spec deviations against OPERATOR_REQUEST_X (built Y instead of X, dropped required behaviors; read BOTH head and tail of OPERATOR_REQUEST_X for late restrictions).\n"
            "  3. Metric/truncation/self-grading lies (limit=N denominator slicing, fake 0.0% on empty sets, tail clipping).\n"
            "  4. Security/infinite-loop/crash bugs (missing recursion guards, unhandled None/NaN).\n"
            "  5. Anti-self-referential & live-surface rule: Agent-authored markdown reports, commit briefs, summary prose, "
            "and narrow cosmetic-only visual-critic verdicts ('pills do not overlap') are UNTRUSTED CLAIMS — NEVER evidence. "
            "Bind every quantitative or UI/Visual/Benchmark claim strictly to raw EXECUTED_TEST_STDOUT counts & live receipts "
            "(exit code 0, non-zero entity/setup/vertex/band counts, live visual screenshot/eval confirming target render is non-empty). "
            "Reject HTTP-200-only API responses, offscreen-shadow-only receipts, or blank/0-setup structural starvation as FLAWED.\n"
            "Do NOT invent style nits or speculative complaints. Only return FLAWED for concrete HIGH/CRITICAL bugs with exact file:line.\n"
            "Respond with STRICT JSON ONLY (no markdown prose outside JSON):\n"
            '{"verdict":"PASS"|"FLAWED","findings":[{"file_line":"file.py:42","severity":"HIGH"|"CRITICAL","issue":"...","fix":"..."}]}\n\n'
            f"=== OPERATOR_REQUEST_X ===\n{_slice_head_tail(operator_x, 1400, 1400)}\n\n"
            f"=== MODIFIED_CODE_AND_DIFF ===\n{(code_diff_or_files or '(none)')[:diff_cap]}\n\n"
            f"=== EXECUTED_TEST_STDOUT ===\n{(test_stdout or '(none)')[:2400]}\n"
        )

    env = dict(os.environ)
    env["AGY_STOP_REVIEWER_CHILD"] = "1"
    env["AGY_DISABLE_HOOKS"] = "1"

    m_suf = re.search(r"-(low|medium|high|xhigh)$", STAGE2_MODEL)
    default_effort = m_suf.group(1) if m_suf else "high"
    stage2_effort = os.environ.get("AGY_STAGE2_EFFORT", default_effort).strip().lower() or default_effort
    # Align model suffix with effort so agy CLI never rejects `--model ...-high --effort medium` with rc=1
    effective_stage2_model = (
        re.sub(r"-(?:low|medium|high|xhigh)$", f"-{stage2_effort}", STAGE2_MODEL)
        if m_suf
        else STAGE2_MODEL
    )
    last_reason = "EXEC_FAILOPEN"
    for attempt_idx, diff_cap in enumerate((7500, 4500), start=1):
        prompt = _build_stage2_prompt(diff_cap)
        acp_res = run_acp_prompt_session(
            agy_bin=agy_bin,
            prompt=prompt,
            cwd=_resolve_stage2_empty_cwd(),
            model_id=effective_stage2_model,
            env_overrides={"AGY_STOP_REVIEWER_CHILD": "1", "AGY_DISABLE_HOOKS": "1"},
            allow_permissions=True,
            timeout_sec=timeout_sec,
        )
        if not acp_res["ok"]:
            err = str(acp_res.get("error") or "")
            if "ACP_TIMEOUT" in err:
                last_reason = "TIMEOUT_FAILOPEN"
            else:
                last_reason = f"CHILD_RC_{acp_res.get('returncode', 1)}_FAILOPEN"
            continue
        parsed = _parse_reviewer_json(acp_res.get("stdout") or "")
        if not parsed:
            last_reason = "PARSE_FAILOPEN"
            continue
        verdict = str(parsed.get("verdict") or "PASS").upper()
        findings = [
            f for f in (parsed.get("findings") or [])
            if isinstance(f, dict) and str(f.get("issue") or "").strip()
        ]
        if verdict == "FLAWED" and findings:
            return "FLAWED", findings[:6]
        return "PASS", []

    return f"STAGE2_REVIEW_DEGRADED_FAILOPEN:{last_reason}", [{
        "file_line": "stop_reviewer:stage2",
        "severity": "WARNING",
        "code": "STAGE2_REVIEW_DEGRADED_FAILOPEN",
        "issue": f"{last_reason} after 2 attempts (model={STAGE2_MODEL}, effort={stage2_effort})",
        "fix": "Inspect Stage-2 child subprocess stderr or retry after verifying edited code.",
    }]


def _extract_turn_diffs_and_test_stdout(transcript_path: str) -> tuple[list[str], str]:
    """Extract (unified_edit_hunks, executed_test_stdout) for the current real operator turn.

    Gives Stage 2 exact unified diffs for files outside git repos (e.g. ~/.gemini/config/plugins/...)
    and actual command exit codes + stdout/stderr (not just clipped tool invocation names).
    """
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return [], ""
    objs: list[dict[str, Any]] = []
    for ln in role_gate._read_tail_lines(p):
        try:
            o = json.loads(ln)
            if isinstance(o, dict):
                objs.append(o)
        except Exception as _exc:
            sys.stderr.write(f"[stop_reviewer] _extract_turn_diffs_and_test_stdout: {type(_exc).__name__}: {_exc}\n")
            continue
    start_idx = 0
    for i in range(len(objs) - 1, -1, -1):
        if str(objs[i].get("type") or "") != "USER_INPUT":
            continue
        src = str(objs[i].get("source") or "")
        raw_c = str(objs[i].get("content") or "").strip()
        m_req = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw_c)
        clean_c = (m_req.group(1) if m_req else raw_c).strip()
        if src and src not in ("USER_EXPLICIT", "USER"):
            continue
        if any(clean_c.startswith(pfx) for pfx in role_gate._SYSTEM_INJECTED_USER_PREFIXES):
            continue
        start_idx = i
        break

    hunks: list[str] = []
    test_outputs: list[str] = []
    for o in objs[start_idx:]:
        typ = str(o.get("type") or "")
        for tc in (o.get("tool_calls") or []):
            if not isinstance(tc, dict):
                continue
            name = str(tc.get("name") or "")
            args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
            if name == "edit_file":
                fp = str(args.get("Path") or args.get("path") or "")
                tgt = str(args.get("Target") or "")
                rep = str(args.get("Replacement") or "")
                if fp and (tgt or rep):
                    diff_lines = list(
                        difflib.unified_diff(
                            tgt.splitlines(),
                            rep.splitlines(),
                            fromfile=f"a/{Path(fp).name}",
                            tofile=f"b/{Path(fp).name}",
                            n=2,
                            lineterm="",
                        )
                    )
                    if diff_lines:
                        hunks.append("\n".join(diff_lines[:90]))
            elif name == "write_file":
                fp = str(args.get("Path") or args.get("path") or "")
                content = str(args.get("Content") or "")
                if fp and content:
                    numbered = "\n".join(f"{idx+1:4d}: {ln}" for idx, ln in enumerate(content.splitlines()[:80]))
                    hunks.append(f"+++ NEW FILE {fp}\n{numbered}")
            elif name in ("replace_file_content", "multi_replace_file_content"):
                fp = str(args.get("TargetFile") or args.get("Path") or args.get("path") or "")
                chunks = args.get("ReplacementChunks") if isinstance(args.get("ReplacementChunks"), list) else [args]
                for ch in chunks:
                    if not isinstance(ch, dict):
                        continue
                    tgt = str(ch.get("TargetContent") or "")
                    rep = str(ch.get("ReplacementContent") or "")
                    if fp and (tgt or rep):
                        diff_lines = list(
                            difflib.unified_diff(
                                tgt.splitlines(), rep.splitlines(),
                                fromfile=f"a/{Path(fp).name}", tofile=f"b/{Path(fp).name}", n=2, lineterm="",
                            )
                        )
                        if diff_lines:
                            hunks.append("\n".join(diff_lines[:90]))
            elif name in ("apply_edits", "mcp_agy-fast_fast_apply_edits") or (
                name == "call_mcp_tool"
                and str(args.get("ServerName") or "").lower() == "agy-fast_fast"
                and str(args.get("ToolName") or "").lower() == "apply_edits"
            ):
                margs = args.get("Arguments") if name == "call_mcp_tool" else args
                if isinstance(margs, str):
                    try:
                        margs = json.loads(margs)
                    except Exception:
                        margs = {}
                if isinstance(margs, dict):
                    raw_eds = margs.get("edits")
                    if isinstance(raw_eds, str):
                        try:
                            raw_eds = json.loads(raw_eds)
                        except Exception:
                            raw_eds = []
                    for ed in (raw_eds if isinstance(raw_eds, list) else []):
                        if not isinstance(ed, dict):
                            continue
                        fp = str(ed.get("path") or "")
                        for hk in (ed.get("hunks") or []):
                            if isinstance(hk, dict) and fp:
                                diff_lines = list(
                                    difflib.unified_diff(
                                        str(hk.get("target") or "").splitlines(),
                                        str(hk.get("replacement") or "").splitlines(),
                                        fromfile=f"a/{Path(fp).name}", tofile=f"b/{Path(fp).name}", n=2, lineterm="",
                                    )
                                )
                                if diff_lines:
                                    hunks.append("\n".join(diff_lines[:90]))
                        if fp and isinstance(ed.get("create"), str) and ed["create"]:
                            numbered = "\n".join(f"{idx+1:4d}: {ln}" for idx, ln in enumerate(ed["create"].splitlines()[:60]))
                            hunks.append(f"+++ NEW FILE {fp}\n{numbered}")
            elif name in (
                "mcp_ripwire_replace_symbol_body", "mcp_ripwire_insert_before_symbol", "mcp_ripwire_insert_after_symbol"
            ) or (
                name == "call_mcp_tool"
                and str(args.get("ServerName") or "").lower() == "ripwire"
                and str(args.get("ToolName") or "").lower() in ("replace_symbol_body", "insert_before_symbol", "insert_after_symbol")
            ):
                margs = args.get("Arguments") if name == "call_mcp_tool" else args
                if isinstance(margs, dict):
                    fp = str(margs.get("file") or margs.get("file_path") or margs.get("path") or "")
                    body = str(margs.get("body") or margs.get("content") or margs.get("code") or "")
                    if fp and body:
                        hunks.append(f"+++ RIPWIRE EDIT {fp} ({margs.get('symbol', '')})\n{body[:1200]}")
        # Capture actual command/task outputs with exit codes (Antigravity logs sync outputs as GENERIC, async task results as SYSTEM_MESSAGE)
        if typ in ("GENERIC", "SYSTEM_MESSAGE", "TOOL_RESULT", "TOOL_RESPONSE", "SYSTEM", "USER_INPUT"):
            c = str(o.get("content") or "")
            if "content" in (o.get("truncated_fields") or []) and o.get("step_index") is not None:
                try:
                    full_obj = role_gate._read_specific_full_line(p, int(o["step_index"]))
                    if full_obj and str(full_obj.get("content") or "").strip():
                        c = str(full_obj.get("content") or "")
                except Exception as _exc:
                    sys.stderr.write(f"[stop_reviewer] _extract_turn_diffs_and_test_stdout: {type(_exc).__name__}: {_exc}\n")
            if any(skip in c for skip in (
                "[STOP REVIEW CASCADE", "[MECHANICAL VERIFICATION GATE", "[EPOCH-PINS-REFRESH",
                "[PRE-COMPACTION SNAPFLUSH", "[SNAPCOMPACT WAKEUP", "<USER_REQUEST>",
            )):
                continue
            if any(
                tok in c
                for tok in (
                    "Command exited with code",
                    "exited with status",
                    "SUMMARY:",
                    "SHA256_VERIFIED",
                    "RULE_HYGIENE_LINT",
                    "passed in",
                    '"ok": true',
                    "GOAL_CLOSURE_VERIFIED",
                    "RELEASE_GATE_UNLOCKED",
                )
            ):
                cleaned = c.strip()
                if len(cleaned) > 1200:
                    cleaned = cleaned[:380] + "\n...[middle clipped]...\n" + cleaned[-780:]
                test_outputs.append(f"[step={o.get('step_index','?')}] {cleaned}")
    return hunks[-12:], "\n---\n".join(test_outputs[-8:])[-4200:]


def _collect_git_diff_snippet(
    cwd: str,
    mutated_files: list[str],
    turn_hunks: list[str] | None = None,
    max_chars: int = 8400,
) -> str:
    parts: list[str] = []
    if mutated_files:
        manifest = ", ".join(Path(f).name for f in mutated_files[:16])
        parts.append(f"=== FILES_EDITED_THIS_TURN ({len(mutated_files)}): {manifest} ===")
        # Bug #15 Fix: Always include top imports/headers (L1-L20) of edited files so partial edit_file hunks
        # (which start at @@ -1,N @@ locally) NEVER trick Stage 2 into hallucinating missing top-level imports!
        hdr_blocks: list[str] = []
        for fp in mutated_files[:6]:
            p_hdr = Path(fp)
            if p_hdr.is_file() and p_hdr.stat().st_size < 250_000:
                try:
                    top_lines = p_hdr.read_text(encoding="utf-8", errors="replace").splitlines()[:18]
                    if top_lines:
                        numbered = "\n".join(f"{i+1:3d}: {ln}" for i, ln in enumerate(top_lines))[:480]
                        hdr_blocks.append(f"--- {p_hdr.name} (top L1-L{len(top_lines)}) ---\n{numbered}")
                except Exception as _exc:
                    sys.stderr.write(f"[stop_reviewer] _collect_git_diff_snippet: {type(_exc).__name__}: {_exc}\n")
        if hdr_blocks:
            parts.append("=== EDITED_FILE_HEADERS_AND_IMPORTS ===\n" + "\n".join(hdr_blocks))
    if cwd and Path(cwd).is_dir() and mutated_files:
        try:
            rr = subprocess.run(
                ["git", "-C", cwd, "diff", "--unified=3", "--", *mutated_files[:12]],
                capture_output=True, text=True, timeout=3.0,
            )
            if rr.returncode == 0 and rr.stdout.strip():
                parts.append(rr.stdout[:3600])
        except Exception as _exc:
            sys.stderr.write(f"[stop_reviewer] _collect_git_diff_snippet: {type(_exc).__name__}: {_exc}\n")
    if turn_hunks:
        # Fair per-file hunk budget so one large diff never starves other edited files out of Stage 2's view
        per_hunk_cap = max(700, 5600 // max(1, len(turn_hunks)))
        budgeted: list[str] = []
        for h in turn_hunks:
            if len(h) > per_hunk_cap:
                cut = h.rfind("\n", 0, per_hunk_cap)
                budgeted.append(h[: cut if cut > 200 else per_hunk_cap] + "\n...[hunk trimmed for multi-file fairness]")
            else:
                budgeted.append(h)
        parts.append("=== TURN_EDIT_UNIFIED_HUNKS ===\n" + "\n\n".join(budgeted))
    # Fallback: numbered lines for mutated files when neither git diff nor turn_hunks produced output
    if not parts:
        for fp in mutated_files[:4]:
            p = Path(fp)
            if p.is_file() and p.stat().st_size < 120_000:
                try:
                    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                    numbered = "\n".join(f"{i+1:4d}: {ln}" for i, ln in enumerate(lines[:140]))
                    parts.append(f"--- FILE {p.name} ({len(lines)}L) ---\n{numbered}")
                except Exception as _exc:
                    sys.stderr.write(f"[stop_reviewer] _collect_git_diff_snippet: {type(_exc).__name__}: {_exc}\n")
    joined = "\n\n".join(parts)
    if len(joined) > max_chars:
        # Never clip mid-line/mid-token: cut at last newline boundary
        cut = joined.rfind("\n", 0, max_chars)
        joined = joined[: cut if cut > 200 else max_chars]
    return joined


def evaluate_stop_cascade(
    payload: dict[str, Any],
    ctx: dict[str, Any] | None = None,
    *,
    enable_stage2: bool = True,
    enable_curation: bool = False,
) -> dict[str, Any]:
    """Master Ordered 2-Stage Stop Review Cascade entry point called from `paragon_enforcement_hook.py:handle_stop`."""
    t0 = time.perf_counter()
    if os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1" or os.environ.get("AGY_DISABLE_HOOKS") == "1":
        return {"decision": "allow"}
    if payload.get("fullyIdle") is False:
        return {"decision": "allow"}
    reason = str(payload.get("terminationReason") or "")
    if reason and reason not in ("NO_TOOL_CALL", ""):
        return {"decision": "allow"}

    conv_id = str(payload.get("conversationId") or "").strip()
    tpath = role_gate.resolve_transcript_path(payload)
    if not conv_id or not tpath or is_subagent_transcript(tpath):
        return {"decision": "allow"}

    # CAT-A-05: Stage-2 adversarial review is ENABLED by default (fast bounded dynamic light-tier medium);
    # explicit disable only via AGY_DISABLE_STAGE2_REVIEW=1 or AGY_ENABLE_STAGE2_REVIEW=0.
    if os.environ.get("AGY_DISABLE_STAGE2_REVIEW") == "1" or os.environ.get("AGY_ENABLE_STAGE2_REVIEW") == "0":
        enable_stage2 = False

    con = _open_review_db()
    try:
        st = _get_state(con, conv_id)
        turn_slice = role_gate.read_latest_model_turn(tpath)
        final_claims = (turn_slice.content or "").strip()
        # Bug #50: pass max_chars_each=0 so _slice_head_tail(1400, 1400) receives the FULL operator_x
        # including restrictions/requirements appended near the tail of long prompts (>2,500 chars).
        reqs = role_gate.extract_clean_user_requests(tpath, limit=2, max_chars_each=0)
        operator_x = str(reqs[-1].get("text") or "") if reqs else str(payload.get("lastUserInput") or "")

        import lasme_systemone_hook_enforcement_kernel as hook_adapter  # type: ignore

        tool_summary, _ = hook_adapter._extract_turn_tool_evidence(tpath)
        latest_req_step = int(reqs[-1].get("step") or 0) if reqs else 0
        latest_req_ts = 0.0
        if reqs and reqs[-1].get("ts"):
            try:
                from datetime import datetime
                latest_req_ts = datetime.fromisoformat(str(reqs[-1]["ts"]).replace("Z", "+00:00")).timestamp() - 0.2
            except Exception:
                latest_req_ts = 0.0

        # Extract mutated files from THIS real operator turn's completed write/edit calls.
        # NEVER merge repo-wide git status (`ctx["modified"]`) — uncommitted prior-turn files belong to prior turns.
        # Skip nonexistent paths AND verify against conv_gate timestamps so denied edit_file on existing files never leaks.
        cg_fmap: dict[str, float] = {}
        try:
            cg_row = con.execute("SELECT file_edit_ts FROM conv_gate WHERE conv_id=?", (conv_id,)).fetchone()
            if cg_row and cg_row[0]:
                raw_fm = json.loads(cg_row[0])
                if isinstance(raw_fm, dict):
                    cg_fmap = {str(k): float(v or 0.0) for k, v in raw_fm.items()}
        except Exception:
            cg_fmap = {}

        mutated_files: list[str] = []
        for tc in tool_summary:
            if not re.match(
                r"^(?:write_file|edit_file|apply_edits|mcp_agy-fast_fast_apply_edits|mcp:agy-fast_fast:apply_edits|"
                r"replace_file_content|multi_replace_file_content|"
                r"mcp_ripwire_(?:replace_symbol_body|insert_before_symbol|insert_after_symbol)|"
                r"mcp:ripwire:(?:replace_symbol_body|insert_before_symbol|insert_after_symbol))\(",
                tc,
            ):
                continue
            for pm in re.findall(r"(?:/[a-zA-Z0-9._/@+\-]+)", tc):
                cand = pm.rstrip("',\"})]")
                if not cand or cand in mutated_files or not Path(cand).is_file():
                    continue
                # If conv_gate is active for this conversation and we know latest_req_ts, require that
                # PostToolUse actually recorded a mutation on cand during this turn (filters denied edit_file too!)
                if cg_fmap and latest_req_ts > 0.0 and cand in cg_fmap and cg_fmap[cand] < latest_req_ts:
                    continue
                mutated_files.append(cand)
        # Consult verify_gate.sqlite::conv_gate for ANY unreviewed files mutated since last_reviewed_edit_ts
        # (fixes dirty-file loss when an operator sends a follow-up interruption after an edit before Stop runs).
        try:
            cg = con.execute(
                "SELECT code_files, ui_files, last_code_edit_ts, last_ui_edit_ts, file_edit_ts FROM conv_gate WHERE conv_id=?",
                (conv_id,),
            ).fetchone()
            if cg:
                fmap = json.loads(cg[4] or "{}") if len(cg) > 4 and cg[4] else {}
                last_rev_ts = float(st.get("last_reviewed_edit_ts") or 0.0)
                now_ts = time.time()
                for raw_col in (cg[0], cg[1]):
                    for fp in json.loads(raw_col or "[]")[:25]:
                        if not isinstance(fp, str) or not fp or not Path(fp).is_file():
                            continue
                        fts = float(fmap.get(fp, 0.0))
                        # Retain file if edited after last successful review (within last 2h) OR during this turn
                        is_unreviewed = (fts > last_rev_ts and (now_ts - fts) < 7200.0) if fts > 0.0 else False
                        is_this_turn = (latest_req_ts > 0.0 and fts >= latest_req_ts)
                        if (is_unreviewed or is_this_turn) and fp not in mutated_files:
                            mutated_files.append(fp)
        except Exception as _exc:
            sys.stderr.write(f"[stop_reviewer] evaluate_stop_cascade: {type(_exc).__name__}: {_exc}\n")

        # ── STAGE 0 ROUTER (:8090 ~250ms) ──
        s0_score, s0_route = score_stage0_review_need(operator_x, mutated_files, tool_summary, final_claims)
        if s0_route == "SKIP_ROUTINE":
            _log_review_run(
                con, conv_id, s0_score, s0_route, "SKIPPED", "SKIPPED",
                0, "SKIPPED", 0, [], int((time.perf_counter() - t0) * 1000),
            )
            return {"decision": "allow"}

        # Compute turn loop key (bounded MAX_REVIEW_LOOPS=3 per user request) + content hash so
        # re-editing code after a FLAWED bounce re-runs Stage 2, while Phase-2 curation does not.
        req_step = int(reqs[-1].get("step") or 0) if reqs else (turn_slice.step_idx // 8)
        turn_sig = f"req:{req_step}:{','.join(sorted(mutated_files[:6]))}"
        content_h = hashlib.sha256()
        for fp in sorted(mutated_files[:6]):
            p_fp = Path(fp)
            if p_fp.is_file() and p_fp.stat().st_size < 250_000:
                try:
                    content_h.update(fp.encode("utf-8"))
                    content_h.update(p_fp.read_bytes())
                except Exception as _exc:
                    sys.stderr.write(f"[stop_reviewer] evaluate_stop_cascade: {type(_exc).__name__}: {_exc}\n")
        pass_sig = f"{turn_sig}:{content_h.hexdigest()[:12]}"
        loops = st["review_loops"] if st["last_edit_sig"] == turn_sig else 0
        already_passed = st["last_review_passed_sig"] == pass_sig

        turn_hunks, executed_stdout = _extract_turn_diffs_and_test_stdout(tpath)
        bg_task_logs = _collect_recent_task_logs(tpath)
        code_diff = _collect_git_diff_snippet((ctx or {}).get("cwd", ""), mutated_files, turn_hunks=turn_hunks)
        ev_parts: list[str] = []
        if executed_stdout:
            ev_parts.append(executed_stdout)
        if bg_task_logs:
            ev_parts.append("[BACKGROUND_TASK_LOGS]\n" + bg_task_logs)
        ev_parts.append("[TOOL_CALLS]\n" + "\n".join(tool_summary[-8:]))
        test_evidence = "\n\n".join(ev_parts)

        # ── PHASE 1: STAGE 1 METRIC SANITY + STAGE 2 HYDROGEN-HIGH REVIEWER (CAP = 3 LOOPS) ──
        s1_status = "PASS"
        s2_status = "SKIPPED"
        findings: list[dict[str, Any]] = []
        degraded_findings: list[dict[str, Any]] = []

        if not already_passed and loops < MAX_REVIEW_LOOPS:
            s1_ok, s1_findings = run_stage1_metric_sanity(final_claims, code_diff)
            if not s1_ok:
                s1_status = "FAIL"
                findings = s1_findings
            elif not enable_stage2 and s0_route.startswith("STAGE2_HYDROGEN_"):
                # C2 + CAT-A-05 fix: mark disabled explicitly and NEVER advance last_reviewed_edit_ts!
                s2_status = "DISABLED_OPT_IN"
            elif enable_stage2 and s0_route.startswith("STAGE2_HYDROGEN_"):
                s2_status, s2_findings = run_stage2_hydrogen_reviewer(
                    operator_x=operator_x,
                    code_diff_or_files=code_diff,
                    test_stdout=test_evidence,
                    cwd=(ctx or {}).get("cwd", ""),
                )
                if s2_status == "FLAWED" and s2_findings:
                    findings = s2_findings
                elif s2_status.startswith("STAGE2_REVIEW_DEGRADED_FAILOPEN"):
                    degraded_findings = s2_findings or [
                        {"severity": "WARN", "file_line": "stop_reviewer", "issue": s2_status, "fix": "Re-verify manually"}
                    ]

            if findings:
                loops += 1
                st["last_edit_sig"] = turn_sig
                st["review_loops"] = loops
                _save_state(con, conv_id, st)
                _log_review_run(
                    con, conv_id, s0_score, s0_route, s1_status, s2_status,
                    loops, "SKIPPED", 0, findings, int((time.perf_counter() - t0) * 1000),
                )
                bullet_lines = [
                    f"- [{f.get('severity','HIGH')}] {f.get('file_line','?')}: {f.get('issue','')} -> Fix: {f.get('fix','')}"
                    for f in findings[:5]
                ]
                return {
                    "decision": "continue",
                    "reason": (
                        f"[STOP REVIEW CASCADE BLOCKED — Loop {loops}/{MAX_REVIEW_LOOPS} | Stage2={STAGE2_MODEL}]\n"
                        + "\n".join(bullet_lines)
                        + "\nFix every concrete defect above and re-run live verification before stopping."
                    ),
                }

            st["last_edit_sig"] = turn_sig
            if not degraded_findings and s2_status != "DISABLED_OPT_IN":
                st["last_review_passed_sig"] = pass_sig
                st["last_reviewed_edit_ts"] = time.time()
            st["review_loops"] = loops
            _save_state(con, conv_id, st)

        # Phase-2 durable-fact curation is owned by standalone `epochseal-continuity` (`epochseal_stop_auditor.py`).
        curation_status = "DELEGATED_TO_EPOCHSEAL"
        shortlist_cnt = 0

        _log_review_run(
            con, conv_id, s0_score, s0_route, s1_status, s2_status,
            loops, curation_status, shortlist_cnt, degraded_findings, int((time.perf_counter() - t0) * 1000),
        )
        if degraded_findings:
            return {
                "decision": "allow",
                "systemMessage": (
                    f"[STOP REVIEW DEGRADED FAIL-OPEN] {s2_status} — "
                    + str(degraded_findings[0].get("issue") or "Stage-2 reviewer did not return a clean PASS")[:220]
                ),
            }
        return {"decision": "allow"}
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
        actor_store.log_hook_error("Stop", "stop_reviewer.evaluate_stop_cascade", exc)
        try:
            _log_review_run(
                con,
                conv_id,
                0.0,
                "ERROR_FAILOPEN",
                "ERROR",
                "SKIPPED",
                0,
                "SKIPPED",
                0,
                [{"file_line": "stop_reviewer.py:evaluate_stop_cascade", "severity": "ERROR", "issue": err_msg, "fix": "Inspect hook stderr / stop_review_runs."}],
                int((time.perf_counter() - t0) * 1000),
            )
        except Exception as _exc:
            sys.stderr.write(f"[stop_reviewer] evaluate_stop_cascade: {type(_exc).__name__}: {_exc}\n")
        print(f"[stop_reviewer ERROR_FAILOPEN] {err_msg}", file=sys.stderr)
        return {"decision": "allow"}
    finally:
        con.close()

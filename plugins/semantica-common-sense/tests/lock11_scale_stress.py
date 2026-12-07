#!/usr/bin/env python3
"""lock11_scale_stress.py — Lock 11 500-Turn / 15K-Step Transcript + Populated WAL Scale Stress Benchmark.

Verifies scs_cli.py stateful transcript reconciliation and all 4 lifecycle hooks under realistic
long-session load in an isolated ephemeral temp directory (zero mutation to any live host/container DB):
  1. Generates a realistic 500-turn / 15,000-step (>2.5 MB) transcript.jsonl.
  2. Populates an isolated SQLite WAL via scs_store APIs with 550 hook_events + 500 judge_cache rows.
  3. Tests deferred pending_post_events reconciliation (Bug #26/#28) for BOTH:
       - step_idx=14910 sitting >85 lines AND >150 KB behind the tail (proves >60-line / >128 KB seek), AND
       - step_idx=14998 at the immediate tail.
  4. Benchmarks real subprocess p99 latency across all 4 hooks (pre-invocation, post-tool-use,
     pre-tool-use, stop) against the 50% hook-timeout law:
       PreInvocation (3s) <= 1500ms | PostToolUse (6s) <= 3000ms | PreToolUse (8s) <= 4000ms | Stop (45s) <= 22500ms.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
FIXTURE_CG = PLUGIN_ROOT / "tests" / "container_decks" / "fixtures" / "CONTEXT_GRAPHS"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_store  # noqa: E402

HOOK_BUDGETS_MS = {
    "pre-invocation": 1500.0,  # 50% of 3.0s timeout
    "post-tool-use": 3000.0,   # 50% of 6.0s timeout
    "pre-tool-use": 4000.0,    # 50% of 8.0s timeout
    "stop": 22500.0,           # 50% of 45.0s timeout
}


def _pctl(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _run_cli(subcmd: str, payload: dict[str, Any], env: dict[str, str]) -> tuple[int, dict[str, Any], float]:
    cli = str(SCRIPTS_DIR / "scs_cli.py")
    raw = json.dumps(payload, ensure_ascii=False)
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, cli, subcmd],
        input=raw,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    ms = (time.perf_counter() - t0) * 1000.0
    parsed = json.loads(proc.stdout.strip()) if proc.stdout.strip() else {}
    return proc.returncode, parsed, ms


def _build_500turn_15kstep_transcript(path: Path) -> dict[str, int]:
    """Write 500 turns / 15,000 JSONL steps (>2.5 MB) with deferred CanvasApp outputs at steps 14910 & 14998."""
    total_steps = 15000
    deep_step = 14910
    tail_step = 14998
    filler_1800b = "x" * 1800  # forces steps 14911..14997 alone to exceed >155 KB (>128 KB window)

    with path.open("w", encoding="utf-8") as fh:
        for step in range(total_steps):
            turn = step // 30
            if step == deep_step:
                obj = {
                    "step_index": step,
                    "source": "MODEL",
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": (
                        "Created At: 2026-12-01T21:00:01+04:00\n"
                        "Completed At: 2026-12-01T21:00:02+04:00\n"
                        + json.dumps({
                            "ok": True,
                            "width": 1280,
                            "height": 800,
                            "visibleRangeDays": 138.4,
                            "geometrySpanRatio": 0.08,
                            "zoomWarning": "MULTI_MONTH_RANGE",
                            "focusModeActive": False,
                            "stationError": None,
                            "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
                        })
                    ),
                }
            elif step == tail_step:
                obj = {
                    "step_index": step,
                    "source": "MODEL",
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": (
                        "Created At: 2026-12-01T21:04:01+04:00\n"
                        "Completed At: 2026-12-01T21:04:02+04:00\n"
                        + json.dumps({
                            "ok": False,
                            "loaded": True,
                            "stationError": "PINE_STATION_DOWN",
                            "state": {"pine": {"shellLoaded": True, "barsLoaded": 400, "drawings": 0, "week": "2026-W28", "status": "PINE_STATION_DOWN"}},
                        })
                    ),
                }
            elif deep_step < step < tail_step:
                obj = {
                    "step_index": step,
                    "source": "MODEL",
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": f"turn={turn} step={step} burst_tool_payload={filler_1800b}",
                }
            elif step % 30 == 0:
                obj = {
                    "step_index": step,
                    "source": "USER_EXPLICIT",
                    "type": "USER_INPUT",
                    "status": "DONE",
                    "content": f"<USER_REQUEST>Turn {turn} verification check on example-project Vision DXY 2026-W28</USER_REQUEST>",
                }
            elif step % 3 == 1:
                obj = {
                    "step_index": step,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "content": f"Turn {turn} step {step} planner response summary.",
                }
            else:
                obj = {
                    "step_index": step,
                    "source": "MODEL",
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": f"Turn {turn} step {step} tool result ok=true bars=10000 drawings=124.",
                }
            fh.write(json.dumps(obj, separators=(",", ":")) + "\n")

    size_bytes = path.stat().st_size
    trailing_lines = (total_steps - 1) - deep_step
    trailing_bytes = (tail_step - deep_step - 1) * (len(filler_1800b) + 120)
    return {
        "turns": 500,
        "steps": total_steps,
        "size_bytes": size_bytes,
        "deep_step_idx": deep_step,
        "tail_step_idx": tail_step,
        "trailing_lines_after_deep": trailing_lines,
        "trailing_bytes_after_deep": trailing_bytes,
    }


def run_lock11_scale_stress(*, iterations: int = 12, out_path: Path | None = None) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="scs_lock11_scale_") as td:
        td_p = Path(td)
        db = td_p / "scs_scale.sqlite"
        tr = td_p / "transcript.jsonl"
        sid = "s-lock11-scale-500t"

        # 1. Generate realistic 500-turn / 15,000-step (>2.5 MB) transcript.jsonl
        tr_meta = _build_500turn_15kstep_transcript(tr)

        # 2. Populate isolated SQLite WAL via scs_store APIs: 550 hook_events + 500 judge_cache rows
        for i in range(550):
            scs_store.log_hook_event(
                session_id=f"hist-sess-{i % 10}",
                project="example-app",
                hook_id="H8A_PRE_CLEAN",
                verdict="allow",
                token="SCS_canvas_app_H8A_CLEAN",
                latency_ms=1.5,
                detail={"i": i},
                db_path=db,
            )
        for i in range(510):
            scs_store.set_cached_judge(
                f"scale-cache-key-{i:04d}",
                {"answers": {"Q_SCALE": {"type": "noul", "noul": 0.05, "unknown_probability": 0.01}}},
                db_path=db,
            )

        con = scs_store.connect(db)
        try:
            hook_rows = int(con.execute("SELECT COUNT(*) FROM hook_events").fetchone()[0])
            cache_rows = int(con.execute("SELECT COUNT(*) FROM judge_cache").fetchone()[0])
        finally:
            con.close()

        cg_copy = td_p / "CONTEXT_GRAPHS"
        shutil.copytree(FIXTURE_CG, cg_copy)
        env = dict(os.environ)
        env["AGY_SCS_DB_PATH"] = str(db)
        env["AGY_CONTEXT_GRAPHS_ROOT"] = str(cg_copy)

        # 3. Enqueue BOTH deep (>60 lines & >128 KB back, step=14910) and tail (step=14998) deferred PostToolUse events
        #    plus one ancient orphaned step (step=100) to prove >400-step orphan eviction!
        rc_p1, out_p1, ms_p1 = _run_cli(
            "post-tool-use",
            {
                "session_id": sid,
                "cwd": "/workspace",
                "transcript_path": str(tr),
                "step_index": tr_meta["deep_step_idx"],
                "tool_name": "canvas_app_plugin",
                "tool_input": {"verb": "shot", "target": "session", "out": "/workspace/scale_deep.png"},
                "tool_response": "",
            },
            env,
        )
        rc_p2, out_p2, ms_p2 = _run_cli(
            "post-tool-use",
            {
                "session_id": sid,
                "cwd": "/workspace",
                "transcript_path": str(tr),
                "step_index": tr_meta["tail_step_idx"],
                "tool_name": "canvas_app_plugin",
                "tool_input": {"verb": "load", "target": "session", "code": 'indicator("example-project VISION")'},
                "tool_response": "",
            },
            env,
        )
        scs_store.enqueue_pending_post_event(
            sid,
            kind="canvas-app",
            step_idx=100,
            transcript_path=str(tr),
            tool_name="canvas_app_plugin",
            tool_input={"verb": "shot", "target": "session"},
            cwd="/workspace",
            db_path=db,
        )
        assert rc_p1 == 0 and out_p1.get("decision") == "allow"
        assert rc_p2 == 0 and out_p2.get("decision") == "allow"

        # 3b. Seed 50 example_app_open_violations rows + verify pending_advisories FIFO cap (18 -> 16) + live PRE_INVOCATION_DRAIN
        for idx in range(50):
            scs_store.record_example_app_violation(
                f"{sid}-pv-{idx % 10}",
                "PCSF-AP-02",
                f"SCS_example_app_STRESS_TOK_{idx}",
                f"/workspace/example-app/src/example_app_v4/e1_ip_{idx}.py",
                "scale stress synthetic row",
                db_path=db,
            )
        fifo_sid = f"{sid}-fifo"
        for idx in range(18):
            scs_store.enqueue_advisory(fifo_sid, f"advisory-{idx:02d}", db_path=db)
        con_f = scs_store.connect(db)
        try:
            fifo_capped = int(con_f.execute("SELECT COUNT(*) FROM pending_advisories WHERE session_id=?", (fifo_sid,)).fetchone()[0])
        finally:
            con_f.close()
        rc_fifo, out_fifo, ms_fifo = _run_cli(
            "pre-invocation",
            {"session_id": fifo_sid, "cwd": "/workspace", "transcript_path": str(tr)},
            env,
        )
        con_f2 = scs_store.connect(db)
        try:
            fifo_after = int(con_f2.execute("SELECT COUNT(*) FROM pending_advisories WHERE session_id=?", (fifo_sid,)).fetchone()[0])
        finally:
            con_f2.close()
        fifo_ok = (rc_fifo == 0 and fifo_capped == 16 and fifo_after == 0 and bool(out_fifo.get("injectSteps")))

        # Seed all 5 graph providers inside td_p so query_for_edit benchmarks ALL 5 providers under 500-turn load
        (cg_copy / "example-project-poisoned-e1-context").mkdir(parents=True, exist_ok=True)
        (cg_copy / "example-project-poisoned-e1-context" / "context_graph.json").write_text(
            json.dumps({"nodes": [{"id": "PC-01", "properties": {"label": "W1-3b 90d poison"}}], "edges": []}),
            encoding="utf-8",
        )
        gf_tmp = td_p / "graphify_working.json"
        gf_tmp.write_text(
            json.dumps({"nodes": [{"id": "n1", "name": "build_ips", "source_file": "src/example_app_v4/e1_ip.py"}], "links": []}),
            encoding="utf-8",
        )
        au_tmp = td_p / "arsumbris_canon"
        au_tmp.mkdir(parents=True, exist_ok=True)
        (au_tmp / "01_e1_physics.md").write_text("# E1 Physics\nOwn-TF wm_own >= 3.0 only.\n", encoding="utf-8")
        five_providers = [
            {"type": "semantica", "project": "example-app", "fail_closed": True},
            {"type": "semantica_failures", "project": "example-app-failures", "fail_closed": True},
            {"type": "semantica", "project": "example-project-poisoned-e1-context", "fail_closed": True},
            {"type": "graphify", "project": "example-app", "root": str(gf_tmp), "fail_closed": True},
            {"type": "arsumbris", "graph": "example_app_canon", "root": str(au_tmp), "fail_closed": True},
        ]

        # Seed isolated example-app repo under td_p so example_app_domain stress exercises .example-project-locks + AST under 500-turn load
        example_app_tmp = td_p / "example-app"
        (example_app_tmp / "src" / "example_app_v4").mkdir(parents=True, exist_ok=True)
        (example_app_tmp / ".example-project-locks").mkdir(parents=True, exist_ok=True)
        (example_app_tmp / "src" / "example_app_v4" / "e1_ip.py").write_text("def build_ips(bars):\n    return bars\n", encoding="utf-8")
        (example_app_tmp / "src" / "example_app_v4" / "e2_chain.py").write_text("def run_e2():\n    return {}\n", encoding="utf-8")
        (example_app_tmp / ".example-project-locks" / "active_phase.json").write_text(
            json.dumps({
                "schema_version": "2.1",
                "active_phase": "PHASE_1_E1_ONLY",
                "phase_allowlists": {"PHASE_1_E1_ONLY": ["src/example_app_v4/e1_ip.py"]},
            }),
            encoding="utf-8",
        )

        # 4. Run real pre-invocation subprocess -> reconciles BOTH step=14910 (>150 KB back) & step=14998, evicts step=100
        rc_preinv, out_preinv, ms_reconcile = _run_cli(
            "pre-invocation",
            {"session_id": sid, "cwd": "/workspace", "transcript_path": str(tr)},
            env,
        )
        pending_after = scs_store.list_pending_post_events(sid, db_path=db)
        open_viols = scs_store.list_open_canvas_app_violations(sid, db_path=db)
        viol_tokens = sorted({v["token"] for v in open_viols})
        expected_tokens = sorted([
            "SCS_canvas_app_ZOOM_THEATER_REJECTED",
            "SCS_canvas_app_BAR_STARVATION",
            "SCS_canvas_app_STATION_DEGRADED",
        ])
        reconciliation_ok = (
            rc_preinv == 0
            and len(pending_after) == 0
            and all(tok in viol_tokens for tok in expected_tokens)
            and bool(out_preinv.get("injectSteps"))
            and fifo_ok
        )

        # 5. Measure real subprocess p50/p99 latency across all 4 hooks against the 15K-step transcript + 500-row WAL
        lat: dict[str, list[float]] = {k: [] for k in HOOK_BUDGETS_MS}
        lat["pre-invocation"].extend([ms_reconcile, ms_fifo])
        lat["post-tool-use"].extend([ms_p1, ms_p2])

        for i in range(iterations):
            rc, _, ms = _run_cli(
                "pre-invocation",
                {"session_id": sid, "cwd": "/workspace", "transcript_path": str(tr)},
                env,
            )
            assert rc == 0
            lat["pre-invocation"].append(ms)

            rc, out, ms = _run_cli(
                "pre-tool-use",
                {
                    "session_id": sid,
                    "cwd": "/workspace",
                    "transcript_path": str(tr),
                    "tool_name": "canvas_app_plugin",
                    "tool_input": {
                        "verb": "load",
                        "target": "session",
                        "code": '//@version=6\nindicator("example-project VISION DXY")\nshow_lsz_reach = input.bool(true, "Reach")\n',
                    },
                },
                env,
            )
            assert rc == 0 and out.get("decision") == "deny"
            lat["pre-tool-use"].append(ms)

            # Stress opt-in example_app_domain H11a fast path (.example-project-locks phase-lock + AST import yfinance) under 500-turn load
            example_app_env = {**env, "AGY_SCS_TOOL_GUARDS": "canvas-app,edit_guard,tamper_wall,stop_audit,example_app_domain", "AGY_SCS_ACTIVE_PROJECT": "example-app"}
            if i % 2 == 0:
                p_in = {"Path": str(example_app_tmp / "src" / "example_app_v4" / "e2_chain.py"), "Target": "return {}", "Replacement": "return {1: 1}"}
            else:
                p_in = {"Path": str(example_app_tmp / "src" / "example_app_v4" / "e1_ip.py"), "Target": "def build_ips(bars):", "Replacement": "import yfinance as yf\ndef build_ips(bars):"}
            rc_p, out_p, ms_p = _run_cli(
                "pre-tool-use",
                {
                    "session_id": sid,
                    "cwd": str(example_app_tmp),
                    "transcript_path": str(tr),
                    "tool_name": "edit_file",
                    "tool_input": p_in,
                },
                example_app_env,
            )
            assert rc_p == 0 and out_p.get("decision") == "deny"
            lat["pre-tool-use"].append(ms_p)

            # Stress L2 ALL-5-GRAPH query_for_edit() bus latency under 500-turn load
            import scs_graph_bus
            t_gb = time.perf_counter()
            gb_res = scs_graph_bus.query_for_edit(
                str(example_app_tmp / "src" / "example_app_v4" / "e1_ip.py"),
                "+return [b for b in bars if b.get('wm_own', 0) >= 3.0]",
                five_providers,
                context_graphs_root=cg_copy,
            )
            assert gb_res["ok"] is True and gb_res["provider_count"] == 5
            lat["pre-tool-use"].append((time.perf_counter() - t_gb) * 1000.0)

            rc, out, ms = _run_cli(
                "post-tool-use",
                {
                    "session_id": sid,
                    "cwd": "/workspace",
                    "transcript_path": str(tr),
                    "step_index": tr_meta["tail_step_idx"],
                    "tool_name": "canvas_app_plugin",
                    "tool_input": {"verb": "status", "target": "session"},
                    "tool_response": json.dumps({"ok": True, "sessionTabOpenForConversation": True}),
                },
                env,
            )
            assert rc == 0 and out.get("decision") == "allow"
            lat["post-tool-use"].append(ms)

            # Stress Stop WITH example_app_domain enabled (exercises read_latest_assistant_excerpt + 50-row WAL)
            rc, out, ms = _run_cli(
                "stop",
                {"session_id": f"{sid}-stop-{i}", "cwd": str(example_app_tmp), "transcript_path": str(tr)},
                example_app_env if i % 2 == 0 else env,
            )
            assert rc == 0
            lat["stop"].append(ms)

        # Also measure Stop with active unhealed CanvasApp violations (H10a deterministic lockout)
        rc_stop_blk, out_stop_blk, ms_stop_blk = _run_cli(
            "stop",
            {"session_id": sid, "cwd": "/workspace", "transcript_path": str(tr)},
            env,
        )
        assert rc_stop_blk == 0 and out_stop_blk.get("decision") == "continue"
        lat["stop"].append(ms_stop_blk)

        latency_summary: dict[str, dict[str, Any]] = {}
        latency_ok = True
        for hook, budget in HOOK_BUDGETS_MS.items():
            p50 = _pctl(lat[hook], 50)
            p99 = _pctl(lat[hook], 99)
            ok = p99 <= budget
            if not ok:
                latency_ok = False
            latency_summary[hook] = {
                "samples": len(lat[hook]),
                "p50_ms": p50,
                "p99_ms": p99,
                "budget_50pct_ms": budget,
                "within_budget": ok,
            }

        report = {
            "scale_stress_ok": bool(reconciliation_ok and latency_ok and cache_rows == 500 and hook_rows >= 550),
            "transcript": tr_meta,
            "wal": {
                "hook_events_seeded": hook_rows,
                "judge_cache_rows_capped": cache_rows,
                "pending_post_events_after_reconcile": len(pending_after),
                "reconciled_violation_tokens": viol_tokens,
            },
            "reconciliation_ok": reconciliation_ok,
            "reconcile_first_call_ms": round(ms_reconcile, 2),
            "latency_ok": latency_ok,
            "hooks": latency_summary,
        }
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Lock 11 500-turn/15K-step transcript + WAL scale stress benchmark")
    ap.add_argument("--iterations", type=int, default=12)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    out_p = Path(args.out) if args.out else None
    rep = run_lock11_scale_stress(iterations=args.iterations, out_path=out_p)
    print(json.dumps(rep, indent=2))
    return 0 if rep["scale_stress_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

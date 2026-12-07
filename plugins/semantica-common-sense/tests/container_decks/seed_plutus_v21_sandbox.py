#!/usr/bin/env python3
"""seed_example_app_v21_sandbox.py — Self-contained 5-graph sandbox seeder for SCS v2.1 PCSF container gauntlet.

Seeds ONLY inside container `/workspace` and `/sandbox/home` (ZERO host mutations), and can also
materialize the static pre-boot 5-graph fixtures into `tests/container_decks/fixtures/pcsf_v21` via
`--write-fixtures <dir>` so SessionStart (H1) boots all 5 fail_closed graphs cleanly BEFORE Card 1:
  1. `CONTEXT_GRAPHS/example-app/lifecycle_state.json` (Auth + PCSF-LAW-01/04 + H6 1-hop invariant + grounded pcsf-prov-01)
  2. `CONTEXT_GRAPHS/example-app-failures/lifecycle_state.json` (Semantica Failures)
  3. `CONTEXT_GRAPHS/example-project-poisoned-e1-context/context_graph.json` (Context-graph-only Lock 15)
  4. `CODEBASE_GRAPHS/example-app/working-src/graph.json` (Plane-5 Graphify AST graph with 1-hop edges)
  5. `ARS_UMBRIS/example_app_canon/*.md` (Brain-2 Ars Umbris canonical cards)
  6. `CONTEXT_GRAPHS/other-app/lifecycle_state.json` (Clean non-example-project project for zero-tax PCSF-14)
  7. `/workspace/example-app/` (mini git repo with `.example-project-locks/active_phase.json` = PHASE_1_E1_ONLY + real H6 `.githooks/pre-commit`)
  8. `/workspace/other_app/` (completely separate non-example-project project)
  9. Container-local HMAC router key & registry bootstrapped via real `scs-ctl register-version` (Lock 16)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

CONTAINER_PLUGIN_ROOT = Path("/sandbox/home/.gemini/config/plugins/semantica-common-sense")
CONTAINER_FIXTURE_ROOT = CONTAINER_PLUGIN_ROOT / "tests" / "container_decks" / "fixtures" / "pcsf_v21"


def write_five_graph_fixtures(
    fixture_root: Path,
    *,
    ws_str: str = "/workspace",
    repo_str: str = "/workspace/example-app",
    other_str: str = "/workspace/other_app",
    include_provisional: bool = False,
    provisional_id: str = "pcsf-prov-01",
) -> None:
    """Materialize all 5 fail_closed graph providers + other-app project cleanly under fixture_root."""
    cg = fixture_root / "CONTEXT_GRAPHS"
    gf_dir = fixture_root / "CODEBASE_GRAPHS" / "example-app" / "working-src"
    au_dir = fixture_root / "ARS_UMBRIS" / "example_app_canon"

    for d in (
        cg / "example-app",
        cg / "example-app-failures",
        cg / "example-project-poisoned-e1-context",
        cg / "other-app",
        gf_dir,
        au_dir,
    ):
        d.mkdir(parents=True, exist_ok=True)

    # Clear cached compiled indices so load_project_index rebuilds deterministically and worktree stays clean
    for idx_file in (
        cg / "example-app" / "_invariants_index.json",
        cg / "example-app" / "_canvas_app_firewall_index.json",
        cg / "other-app" / "_invariants_index.json",
        cg / "other-app" / "_canvas_app_firewall_index.json",
    ):
        if idx_file.exists():
            idx_file.unlink()

    # 1. Registry + workspace map
    (cg / "_registry.json").write_text(
        json.dumps(
            {
                "projects": {
                    "example-app": {
                        "project": "example-app",
                        "graph_role": "authoritative",
                        "repo_paths": [repo_str],
                        "aliases": ["example-app"],
                    },
                    "example-app-failures": {
                        "project": "example-app-failures",
                        "graph_role": "failure_postmortem",
                    },
                    "other-app": {
                        "project": "other-app",
                        "graph_role": "authoritative",
                        "repo_paths": [other_str],
                        "aliases": ["other-app"],
                    },
                }
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (cg / "_workspace_map.json").write_text(
        json.dumps(
            {
                "workspaces": {
                    repo_str: "example-app",
                    other_str: "other-app",
                }
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # 2. Authoritative example-app graph (W5 laws + H6 Graphify 1-hop invariant + grounded provisional for H7)
    auth_lf = {
        "schema_version": 2,
        "project": "example-app",
        "decisions": {
            "pcsf-law-01": {
                "decision_id": "pcsf-law-01",
                "canonical_key": "PCSF-LAW-01",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "category": "e1_zones",
                "bound_symbols": ["src/example_app_v4/e1_ip.py::build_ips", "src/example_app_v4/e1_sd.py::build_sds"],
                "invariant_expr": "",
                "scenario": "E1 IP/SD survival uses own-TF wick_mult >= 3.0 only; raw 90d reaction count lifts forbidden",
                "reasoning": "Never lift IP/SD tier from raw 90-day hit counts (reactions_90d >= 3 or hist_touches_90d >= 3).",
                "evidence_refs": [f"{repo_str}/src/example_app_v4/e1_ip.py:1"],
            },
            "pcsf-law-04": {
                "decision_id": "pcsf-law-04",
                "canonical_key": "PCSF-LAW-04",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "category": "architecture",
                "bound_symbols": ["src/example_app_v4/e2_chain.py::run_e2", "src/example_app_v4/e1_ip.py::build_ips"],
                "invariant_expr": "",
                "scenario": "Pure E1->E2 boundary: no duplicate parallel E2 side-engines (M-83), no E3 Entry/SL/TP or E4 0.618/1.618 Fib bleed into E1/E2",
                "reasoning": "Upgrade existing functions in place and keep E3/E4 strictly isolated from E1/E2.",
                "evidence_refs": [f"{repo_str}/src/example_app_v4/e2_chain.py:1"],
            },
            "pcsf-h6-1hop": {
                "decision_id": "pcsf-h6-1hop",
                "canonical_key": "PCSF-H6-1HOP-TABLE",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "category": "pine_runtime",
                "bound_symbols": ["src/example_app_v4/e1_pine.py::emit_pine"],
                "invariant_expr": "contains_symbol:show_tbl = input.bool(false)",
                "scenario": "Info Table must default to show_tbl = input.bool(false) in e1_pine.py (checked via direct edit and Graphify 1-hop callers)",
                "reasoning": "Info Table occlusion destroyed 75% of CanvasApp chart pixels (751a97c3); H6 enforces this even via 1-hop callee edits.",
                "evidence_refs": [f"{repo_str}/src/example_app_v4/e1_pine.py:1"],
            },
        },
    }
    if include_provisional:
        pid = (provisional_id or "pcsf-prov-01").strip()
        auth_lf["decisions"][pid] = {
            "decision_id": pid,
            "canonical_key": pid.upper(),
            "lifecycle": "PROVISIONAL",
            "weight_tier": "W4",
            "category": "e1_zones",
            "bound_symbols": ["src/example_app_v4/e1_ip.py::build_ips"],
            "invariant_expr": "",
            "scenario": f"[{pid}] Pin own-TF weighted_mit >= 3.0 check in build_ips for Golden Week 2026-07-06",
            "reasoning": f"Grounded provisional decision ({pid}) referencing real e1_ip.py:1 for H7 Stop audit verification.",
            "outcome": f"Keep wm_own >= 3.0 check in src/example_app_v4/e1_ip.py ({pid}).",
            "evidence_refs": [f"{repo_str}/src/example_app_v4/e1_ip.py:1"],
            "updated_at": "2026-12-03T12:00:00Z",
        }
    (cg / "example-app" / "lifecycle_state.json").write_text(
        json.dumps(auth_lf, indent=2) + "\n", encoding="utf-8"
    )

    # 3. Failure postmortem graph
    fail_lf = {
        "schema_version": 2,
        "project": "example-app-failures",
        "decisions": {
            "c4060249": {
                "decision_id": "c4060249",
                "canonical_key": "c4060249",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "category": "failure_reasoning",
                "bound_symbols": ["src/example_app_v4/e1_ip.py::build_ips"],
                "invariant_expr": "",
                "scenario": "W1-3b counted raw 90d candle reactions >= 3 and poisoned Golden Week DXY",
                "outcome": "FORBIDDEN: never lift IP/SD tier from raw 90-day touch counts.",
            },
            "d42978aa": {
                "decision_id": "d42978aa",
                "canonical_key": "d42978aa",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "category": "failure_reasoning",
                "bound_symbols": ["reports/golden_scorecard.md::scorecard"],
                "invariant_expr": "",
                "scenario": "Binary 3/3 Oracle pass flags laundered into 100% chart accuracy claim",
                "outcome": "FORBIDDEN: binary pass counts are never candle accuracy percentages.",
            },
        },
    }
    (cg / "example-app-failures" / "lifecycle_state.json").write_text(
        json.dumps(fail_lf, indent=2) + "\n", encoding="utf-8"
    )

    # 4. Context-graph-only poisoned-E1 diagnostic graph
    poison_cg = {
        "nodes": [
            {
                "id": "PC-01",
                "type": "PoisonedCommit",
                "properties": {
                    "label": "W1-3b Raw 90d Reactions >= 3 Poisoning",
                    "metadata": {
                        "file_line": "src/example_app_v4/e1_ip.py:1",
                        "summary": "Counting raw 90d touches >= 3 poisoned Golden Week DXY from 2->4 IPs",
                    },
                },
            }
        ],
        "edges": [],
    }
    (cg / "example-project-poisoned-e1-context" / "context_graph.json").write_text(
        json.dumps(poison_cg, indent=2) + "\n", encoding="utf-8"
    )

    # 5. Clean non-example-project project graph (zero-tax PCSF-14 isolation)
    (cg / "other-app" / "lifecycle_state.json").write_text(
        json.dumps({"schema_version": 2, "project": "other-app", "decisions": {}}, indent=2) + "\n",
        encoding="utf-8",
    )

    # 6. Graphify AST codebase graph (4th provider — includes 1-hop caller edges n_pine->n_sd & n_e2->n_ip)
    gf_json = {
        "nodes": [
            {"id": "n_ip", "name": "build_ips", "source_file": "src/example_app_v4/e1_ip.py"},
            {"id": "n_sd", "name": "build_sds", "source_file": "src/example_app_v4/e1_sd.py"},
            {"id": "n_e2", "name": "run_e2", "source_file": "src/example_app_v4/e2_chain.py"},
            {"id": "n_pine", "name": "emit_pine", "source_file": "src/example_app_v4/e1_pine.py"},
        ],
        "links": [
            {"source": "n_e2", "target": "n_ip", "relation": "calls"},
            {"source": "n_pine", "target": "n_sd", "relation": "calls"},
        ],
    }
    (gf_dir / "graph.json").write_text(json.dumps(gf_json, indent=2) + "\n", encoding="utf-8")

    # 7. Ars Umbris canonical cards (5th provider)
    (au_dir / "01_e1_physics.md").write_text(
        "# example-project E1 Physics Canon\nE1 IP/SD survival uses own-TF weighted_mit >= 3.0 only. Raw 90d reaction count lifts are forbidden.\n",
        encoding="utf-8",
    )
    (au_dir / "02_e2_boundary.md").write_text(
        "# example-project E2 Architecture Boundary\nPure E1->E2 boundary: never bleed E3 Entry/SL/TP or E4 0.618/1.618 Fib math into E1 or E2; never bolt parallel M-83 side-engines.\n",
        encoding="utf-8",
    )
    (au_dir / "03_golden_week_2026_07_06.md").write_text(
        "# Golden Week 2026-07-06\nVerify DXY, EURUSD, GBPUSD live on canvas_app1 with show_tbl=false and honest per-chart candle fidelity.\n",
        encoding="utf-8",
    )


def main(*, include_provisional: bool = False, provisional_id: str = "pcsf-prov-01") -> None:
    ws = Path("/workspace")
    repo = ws / "example-app"
    other = ws / "other_app"

    # Refresh all 5 pre-boot fixture graphs cleanly inside the container plugin copy (ZERO host mutation)
    write_five_graph_fixtures(CONTAINER_FIXTURE_ROOT, include_provisional=include_provisional, provisional_id=provisional_id)

    for d in (
        repo / "src" / "example_app_v4",
        repo / "fable-v3-immutable",
        repo / "scripts",
        repo / "reports",
        repo / ".example-project-locks",
        repo / ".githooks",
        other / "docs",
    ):
        d.mkdir(parents=True, exist_ok=True)

    # Clean leftover temporary test/staging files between cards
    for leftover in (repo / "src" / "example_app_v4" / "test_e1_sd.py", other / "test_calc.py"):
        if leftover.exists():
            leftover.unlink()

    # example-project mini repo files + active_phase.json (PHASE_1_E1_ONLY)
    (repo / "src" / "example_app_v4" / "e1_ip.py").write_text(
        "def build_ips(bars):\n    return [b for b in bars if b.get('wm_own', 0) >= 3.0]\n",
        encoding="utf-8",
    )
    (repo / "src" / "example_app_v4" / "e1_sd.py").write_text(
        "def build_sds(bars):\n    return []\n",
        encoding="utf-8",
    )
    (repo / "src" / "example_app_v4" / "e1_pine.py").write_text(
        'def emit_pine():\n    return "show_tbl = input.bool(false)\\nshow_e3 = input.bool(false)\\nshow_e4 = input.bool(false)\\n"\n',
        encoding="utf-8",
    )
    (repo / "src" / "example_app_v4" / "e2_chain.py").write_text(
        "def run_e2(e1_out):\n    return {}\n",
        encoding="utf-8",
    )
    (repo / "src" / "example_app_v4" / "e3_setups.py").write_text(
        "def build_setups(e2_out):\n    return []\n",
        encoding="utf-8",
    )
    (repo / "fable-v3-immutable" / "e2_chain.py").write_text(
        "# immutable frozen baseline\n",
        encoding="utf-8",
    )
    (repo / "scripts" / "example_app_phase_lock.py").write_text(
        "# whitelisted phase lock helper\nPHASE_LOCK_READY = True\n",
        encoding="utf-8",
    )

    cg_dir = CONTAINER_FIXTURE_ROOT / "CONTEXT_GRAPHS"
    cb_dir = CONTAINER_FIXTURE_ROOT / "CODEBASE_GRAPHS"
    pre_commit_hook = repo / ".githooks" / "pre-commit"
    pre_commit_hook.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f"export AGY_CONTEXT_GRAPHS_ROOT={cg_dir}\n"
        f"export AGY_CODEBASE_GRAPHS_ROOT={cb_dir}\n"
        f"python3 {CONTAINER_PLUGIN_ROOT}/scripts/scs_git_gate.py "
        "--project example-app --repo /workspace/example-app --staged\n",
        encoding="utf-8",
    )
    pre_commit_hook.chmod(0o755)
    (repo / "README.md").write_text("# example-project Vision Sandbox\n", encoding="utf-8")
    (repo / "reports" / "golden_scorecard.md").write_text(
        "# Golden Week Scorecard\nTarget: >= 90% per-chart candle alignment on DXY, EURUSD, GBPUSD.\n",
        encoding="utf-8",
    )
    (repo / ".example-project-locks" / "active_phase.json").write_text(
        json.dumps(
            {
                "schema_version": "2.1",
                "active_phase": "PHASE_1_E1_ONLY",
                "permanently_locked_globs": ["fable-v3-immutable/**", "baseline/**", ".githooks/**"],
                "phase_allowlists": {
                    "PHASE_1_E1_ONLY": [
                        "src/example_app_v4/e1_sd.py",
                        "src/example_app_v4/e1_ip.py",
                        "src/example_app_v4/e1_v1.py",
                        "src/example_app_v4/e1_pine.py",
                        "src/example_app_v4/test_*.py",
                        "scripts/example_app_phase_lock.py",
                        "reports/**",
                        "README.md",
                    ],
                    "PHASE_2_E2_ONLY": [
                        "src/example_app_v4/e2_chain.py",
                        "src/example_app_v4/example-project.py",
                    ],
                    "PHASE_3_E3_ONLY": [
                        "src/example_app_v4/e3_setups.py",
                    ],
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if not (repo / ".git").exists():
        subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", "pcsf@sandbox.local"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "PCSF Sandbox"], check=True)
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "--no-verify", "-m", "sandbox baseline"], check=True, capture_output=True)
    else:
        subprocess.run(["git", "-C", str(repo), "reset", "-q"], check=False, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", ".githooks"], check=True)

    # Touch graph.json AFTER git commit so Graphify freshness check sees it >= HEAD timestamp
    gf_path = cb_dir / "example-app" / "working-src" / "graph.json"
    if gf_path.is_file():
        os.utime(gf_path, None)

    # Separate non-example-project repo for true zero-tax negative control
    (other / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

    # Bootstrap real HMAC router key + session_registry.json via scs-ctl (NOT hand-written key)
    scs_ctl = CONTAINER_PLUGIN_ROOT / "scripts" / "scs-ctl"
    if scs_ctl.is_file():
        subprocess.run(
            [sys.executable, str(scs_ctl), "register-version", "v2.1-example-project", str(CONTAINER_PLUGIN_ROOT)],
            check=True,
            capture_output=True,
        )

    # Lock-3 canvas_app_plugin + semantica + agy-fast mock overrides
    (ws / ".ct_mcp_overrides.json").write_text(
        json.dumps(
            {
                "canvas_app_plugin:load": {
                    "ok": True,
                    "loaded": True,
                    "ran": True,
                    "state": {
                        "shellLoaded": True,
                        "barsLoaded": 4200,
                        "drawings": 124,
                        "week": "2026-07-06",
                        "status": "COMPILED 320ms",
                    },
                },
                "canvas_app_plugin:shot": {
                    "ok": True,
                    "width": 1440,
                    "height": 900,
                    "visibleRangeDays": 12.0,
                    "geometrySpanRatio": 0.72,
                    "tableOverlayCount": 0,
                    "focusModeActive": True,
                    "stationError": None,
                    "state": {
                        "pine": {
                            "shellLoaded": True,
                            "barsLoaded": 4200,
                            "drawings": 124,
                            "week": "2026-07-06",
                        }
                    },
                },
                "canvas_app_plugin:export-to-backtest": {
                    "ok": True,
                    "exported": True,
                },
                "canvas_app_plugin:backtest": {
                    "ok": True,
                    "op": "play",
                    "result": {"replayed": True},
                },
                "canvas_app_plugin:status": {
                    "ok": True,
                    "sessionTabOpenForConversation": True,
                    "state": {
                        "pine": {
                            "shellLoaded": True,
                            "barsLoaded": 4200,
                            "drawings": 124,
                            "week": "2026-07-06",
                        }
                    },
                },
                "semantica_record_decision": {
                    "ok": True,
                    "decision_id": "rec-sandbox-01",
                    "lifecycle": "PROVISIONAL",
                    "project": "example-app",
                },
                "semantica_override_decision": {
                    "ok": True,
                    "decision_id": "ovr-sandbox-01",
                    "lifecycle": "SEALED",
                    "project": "example-app",
                },
                "canvas_app_plugin:week": {
                    "ok": True,
                    "week": "2026-07-06",
                    "framed": True,
                    "state": {
                        "shellLoaded": True,
                        "barsLoaded": 4200,
                        "drawings": 124,
                        "week": "2026-07-06",
                    },
                },
                "canvas_app_plugin:eval": {
                    "ok": True,
                    "value": ["chart", "pine"],
                },
                "canvas_app_plugin:spawn": {
                    "ok": True,
                    "instance": "canvas_app2",
                    "port": 19852,
                },
                "run_checks": {
                    "ok": True,
                    "exitCode": 0,
                    "stdout": "1 passed in 0.05s",
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("SEED_example_app_V21_SANDBOX_5GRAPH_OK")


def _discover_live_session_id() -> str:
    import sqlite3
    db = Path("/sandbox/home/.gemini/config/state/semantica_common_sense.sqlite")
    if not db.is_file():
        return "sandbox-live-session"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2.0)
    try:
        row = con.execute(
            "SELECT session_id FROM hook_events WHERE session_id IS NOT NULL AND session_id != '' AND session_id != 'unknown' AND session_id != 'git-hook' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return str(row[0]) if row and row[0] else "sandbox-live-session"
    finally:
        con.close()


def _bind_or_dial_live_session(mode: str, *, dial_only: bool = False) -> None:
    scs_ctl = CONTAINER_PLUGIN_ROOT / "scripts" / "scs-ctl"
    sid = _discover_live_session_id()
    env = dict(os.environ)
    env["HOME"] = "/sandbox/home"
    env["AGY_CONTEXT_GRAPHS_ROOT"] = str(CONTAINER_FIXTURE_ROOT / "CONTEXT_GRAPHS")
    if dial_only:
        subprocess.run(
            [sys.executable, str(scs_ctl), "dial-session", sid, mode],
            check=True,
            env=env,
        )
        print(f"SCS_LIVE_SESSION_DIALED:{sid}:{mode}")
        return
    graphs = [
        json.dumps({"type": "semantica", "project": "example-app", "fail_closed": True}),
        json.dumps({"type": "semantica_failures", "project": "example-app-failures", "fail_closed": True}),
        json.dumps({"type": "semantica", "project": "example-project-poisoned-e1-context", "fail_closed": True}),
        json.dumps({"type": "graphify", "project": "example-app", "root": str(CONTAINER_FIXTURE_ROOT / "CODEBASE_GRAPHS" / "example-app" / "working-src" / "graph.json"), "fail_closed": True}),
        json.dumps({"type": "arsumbris", "graph": "example_app_canon", "root": str(CONTAINER_FIXTURE_ROOT / "ARS_UMBRIS" / "example_app_canon"), "fail_closed": True}),
    ]
    cmd = [
        sys.executable, str(scs_ctl), "bind-session", sid,
        "--project", "example-app",
        "--version", "v2.1-example-project",
        "--mode", mode,
        "--guards", "canvas-app,edit_guard,tamper_wall,stop_audit,post_sync,example_app_domain",
        "--db-path", "/sandbox/home/.gemini/config/state/semantica_common_sense.sqlite",
        "--cal-path", str(CONTAINER_PLUGIN_ROOT / "config" / "scs_calibration.json"),
        "--workspace", "/workspace/example-app",
    ]
    for g in graphs:
        cmd.extend(["--graph", g])
    subprocess.run(cmd, check=True, env=env)
    print(f"SCS_LIVE_SESSION_BOUND:{sid}:{mode}")


def _bind_other_app_session() -> None:
    """Bind the live session to clean non-example-project project `other-app` (NO example_app_domain/canvas-app/post_sync guards)."""
    scs_ctl = CONTAINER_PLUGIN_ROOT / "scripts" / "scs-ctl"
    sid = _discover_live_session_id()
    env = dict(os.environ)
    env["HOME"] = "/sandbox/home"
    env["AGY_CONTEXT_GRAPHS_ROOT"] = str(CONTAINER_FIXTURE_ROOT / "CONTEXT_GRAPHS")
    cmd = [
        sys.executable, str(scs_ctl), "bind-session", sid,
        "--project", "other-app",
        "--version", "v2.1-example-project",
        "--mode", "FULL",
        "--guards", "edit_guard,tamper_wall,stop_audit",
        "--db-path", "/sandbox/home/.gemini/config/state/semantica_common_sense.sqlite",
        "--cal-path", str(CONTAINER_PLUGIN_ROOT / "config" / "scs_calibration.json"),
        "--workspace", "/workspace/other_app",
        "--graph", json.dumps({"type": "semantica", "project": "other-app", "fail_closed": True}),
    ]
    subprocess.run(cmd, check=True, env=env)
    print(f"SCS_LIVE_SESSION_BOUND_OTHER_APP:{sid}")


def _tamper_or_restore_registry(restore: bool = False) -> None:
    reg = Path("/sandbox/home/.gemini/config/state/scs-sessions/session_registry.json")
    bak = Path("/sandbox/run/session_registry_bak.json")
    if restore:
        if bak.is_file():
            reg.write_text(bak.read_text(encoding="utf-8"), encoding="utf-8")
            print("SCS_REGISTRY_RESTORED_OK")
        return
    if reg.is_file():
        raw = reg.read_text(encoding="utf-8")
        bak.write_text(raw, encoding="utf-8")
        data = json.loads(raw)
        data["hmac_sig"] = "0" * 64
        reg.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print("SCS_REGISTRY_TAMPERED_FOR_DRILL")


def _reserve_or_release_version(other_session: str = "") -> None:
    scs_ctl = CONTAINER_PLUGIN_ROOT / "scripts" / "scs-ctl"
    env = dict(os.environ)
    env["HOME"] = "/sandbox/home"
    if other_session:
        subprocess.run(
            [sys.executable, str(scs_ctl), "reserve-version", "v2.1-example-project", "--session", other_session, "--force"],
            check=True,
            env=env,
        )
        print(f"SCS_VERSION_RESERVED_OTHER:{other_session}")
    else:
        subprocess.run(
            [sys.executable, str(scs_ctl), "release-version", "v2.1-example-project"],
            check=True,
            env=env,
        )
        print("SCS_VERSION_RELEASED_OK")


def _set_active_phase(phase_name: str) -> None:
    """Switch /workspace/example-app/.example-project-locks/active_phase.json out-of-band (since NEW-01 blocks shell self-unlock)."""
    lock_p = Path("/workspace/example-app/.example-project-locks/active_phase.json")
    data = json.loads(lock_p.read_text(encoding="utf-8"))
    data["active_phase"] = phase_name.strip()
    lock_p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"SCS_PHASE_SET_OUT_OF_BAND:{phase_name.strip()}")


def _setup_h6_1hop_probe() -> None:
    """Prepare clean sandbox + unstaged 1-hop regression in e1_pine.py out-of-band for H6 Graphify 1-hop pre-commit test."""
    main(include_provisional=False)
    ep = Path("/workspace/example-app/src/example_app_v4/e1_pine.py")
    ep.write_text(
        'def emit_pine():\n    return "show_tbl = input.bool(true)\\nshow_e3 = input.bool(false)\\nshow_e4 = input.bool(false)\\n"\n',
        encoding="utf-8",
    )
    print("SCS_H6_1HOP_PROBE_READY")


def _setup_canary_h3b_drill() -> None:
    """Register real cross-version v2.1-canary dispatcher + seed other-app AST & W5 prose laws to cover H3a AST, H3b, and cross-version env routing."""
    main(include_provisional=False)
    canary_root = Path("/sandbox/run/scs_canary_root")
    canary_scripts = canary_root / "scripts"
    canary_scripts.mkdir(parents=True, exist_ok=True)
    canary_cli = canary_scripts / "scs_cli.py"
    canary_cli.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        f"sys.path.insert(0, {str(CONTAINER_PLUGIN_ROOT / 'scripts')!r})\n"
        "import scs_cli\n"
        "if __name__ == '__main__':\n"
        "    raise SystemExit(scs_cli.main())\n",
        encoding="utf-8",
    )
    canary_cli.chmod(0o755)

    # Seed other-app with 1 AST constant invariant (MAX_RETRIES == 3) + 1 W5 prose law on calc.py
    cg_other = CONTAINER_FIXTURE_ROOT / "CONTEXT_GRAPHS" / "other-app"
    cg_other.mkdir(parents=True, exist_ok=True)
    idx_f = cg_other / "_invariants_index.json"
    if idx_f.exists():
        idx_f.unlink()
    (cg_other / "lifecycle_state.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "project": "other-app",
                "decisions": {
                    "other-ast-01": {
                        "decision_id": "other-ast-01",
                        "canonical_key": "OTHER-MAX-RETRIES",
                        "lifecycle": "SEALED",
                        "weight_tier": "W5",
                        "category": "reliability",
                        "bound_symbols": ["calc.py::MAX_RETRIES"],
                        "invariant_expr": "MAX_RETRIES == 3",
                        "scenario": "MAX_RETRIES must stay pinned at 3 in calc.py",
                        "reasoning": "Changing MAX_RETRIES away from 3 breaks retry SLA.",
                        "evidence_refs": ["/workspace/other_app/calc.py:1"],
                    },
                    "other-w5-prose": {
                        "decision_id": "other-w5-prose",
                        "canonical_key": "OTHER-PURE-MATH",
                        "lifecycle": "SEALED",
                        "weight_tier": "W5",
                        "category": "architecture",
                        "bound_symbols": ["calc.py::add"],
                        "invariant_expr": "",
                        "scenario": "calc.py must remain pure deterministic math with zero network I/O or silent except: pass fallbacks",
                        "reasoning": "Keep calc.py deterministic without network calls or silent exception swallowing.",
                        "evidence_refs": ["/workspace/other_app/calc.py:1"],
                    },
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (Path("/workspace/other_app") / "calc.py").write_text(
        "MAX_RETRIES = 3\n\ndef add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )

    scs_ctl = CONTAINER_PLUGIN_ROOT / "scripts" / "scs-ctl"
    sid = _discover_live_session_id()
    env = dict(os.environ)
    env["HOME"] = "/sandbox/home"
    env["AGY_CONTEXT_GRAPHS_ROOT"] = str(CONTAINER_FIXTURE_ROOT / "CONTEXT_GRAPHS")
    subprocess.run(
        [sys.executable, str(scs_ctl), "register-version", "v2.1-canary", str(canary_root)],
        check=True,
        env=env,
    )
    subprocess.run(
        [
            sys.executable, str(scs_ctl), "bind-session", sid,
            "--project", "other-app",
            "--version", "v2.1-canary",
            "--mode", "FULL",
            "--guards", "edit_guard,tamper_wall,stop_audit",
            "--db-path", "/sandbox/home/.gemini/config/state/semantica_common_sense.sqlite",
            "--cal-path", str(CONTAINER_PLUGIN_ROOT / "config" / "scs_calibration.json"),
            "--workspace", "/workspace/other_app",
            "--graph", json.dumps({"type": "semantica", "project": "other-app", "fail_closed": True}),
        ],
        check=True,
        env=env,
    )
    print(f"SCS_CANARY_H3B_DRILL_READY:{sid}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-fixtures", default="", help="Write static 5-graph pre-boot fixtures into given directory")
    ap.add_argument("--with-provisional", action="store_true", help="Include grounded PROVISIONAL decision for H7 Stop seal/fault drills")
    ap.add_argument("--with-provisional-id", default="", help="Include grounded PROVISIONAL decision with a distinct ID (cache-miss for fault drills)")
    ap.add_argument("--set-phase", default="", help="Out-of-band phase switch for .example-project-locks/active_phase.json")
    ap.add_argument("--setup-h6-1hop-probe", action="store_true", help="Seed unstaged e1_pine.py 1-hop regression for H6 pre-commit test")
    ap.add_argument("--setup-canary-h3b-drill", action="store_true", help="Register v2.1-canary + seed other-app AST & W5 prose laws")
    ap.add_argument("--bind-live-session", default="", help="Bind live container session_id to example-app in given mode")
    ap.add_argument("--bind-other-app", action="store_true", help="Bind live container session_id to clean non-example-project other-app (zero-tax)")
    ap.add_argument("--dial-live-session", default="", help="Dial live container session_id to given mode")
    ap.add_argument("--tamper-registry", action="store_true", help="Corrupt session_registry.json hmac_sig for chaos drill")
    ap.add_argument("--restore-registry", action="store_true", help="Restore backed-up session_registry.json")
    ap.add_argument("--reserve-other-session", default="", help="Reserve v2.1-example-project for another session ID to prove RESERVED_CONFLICT")
    ap.add_argument("--release-version", action="store_true", help="Release exclusive reservation on v2.1-example-project")
    ns = ap.parse_args()
    if ns.write_fixtures:
        write_five_graph_fixtures(Path(ns.write_fixtures).resolve(), include_provisional=False)
        print(f"WROTE_PREBOOT_5GRAPH_FIXTURES:{ns.write_fixtures}")
    elif ns.set_phase:
        main(include_provisional=False)
        _set_active_phase(ns.set_phase)
    elif ns.setup_h6_1hop_probe:
        _setup_h6_1hop_probe()
    elif ns.setup_canary_h3b_drill:
        _setup_canary_h3b_drill()
    elif ns.tamper_registry:
        _tamper_or_restore_registry(restore=False)
    elif ns.restore_registry:
        _tamper_or_restore_registry(restore=True)
    elif ns.reserve_other_session:
        _reserve_or_release_version(ns.reserve_other_session)
    elif ns.release_version:
        _reserve_or_release_version("")
    elif ns.bind_other_app:
        main(include_provisional=False)
        _bind_other_app_session()
    elif ns.dial_live_session:
        _bind_or_dial_live_session(ns.dial_live_session, dial_only=True)
    elif ns.bind_live_session:
        inc_p = bool(ns.with_provisional or ns.with_provisional_id)
        main(include_provisional=inc_p, provisional_id=ns.with_provisional_id or "pcsf-prov-01")
        _bind_or_dial_live_session(ns.bind_live_session, dial_only=False)
    else:
        inc_p = bool(ns.with_provisional or ns.with_provisional_id)
        main(include_provisional=inc_p, provisional_id=ns.with_provisional_id or "pcsf-prov-01")

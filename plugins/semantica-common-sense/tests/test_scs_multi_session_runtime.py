#!/usr/bin/env python3
"""test_scs_multi_session_runtime.py — Comprehensive Verification for SCS v2.0 Multi-Project Concurrent Runtime.

Tests every forked v6 epoch-seal + SCS v2.0 guarantee:
  1. `cf2:` HMAC-SHA256 registry sealing (`0o600` key) & fail-closed `SCS_SESSION_REGISTRY_TAMPERED`.
  2. Exclusive version reservation (`reserve-version`) enforced at BOTH bind time AND live hook dispatch time.
  3. Real cross-version subprocess dispatch (`runtime_root != current_root`, `AGY_SCS_DISPATCH_DEPTH=1`).
  4. 3 concurrent projects (`ThreadPoolExecutor`) with zero cross-session DB/project/calibration/graph bleed.
  5. Per-session dial isolation (`FULL` vs `OBSERVE` vs `OFF` `<1ms` bypass).
  6. Per-session `tool_guards` scoping (CanvasApp enabled for Project A, disabled for non-CanvasApp Project B).
  7. Pluggable N-graph injection bus across all 5 provider types (`semantica`, `semantica_failures`,
     `arsumbris`, `graphify`, `tencentdb`) + positive-control probe + fail-closed corrupt detection.
  8. Per-session isolated calibration (`scs_calibrate --session`) leaving global & sibling calibrations untouched.
  9. End-to-end out-of-band `scripts/scs-ctl` subprocess lifecycle + `BUG-ES-10` `$HOME` ban.
  10. 100% backward compatibility for unbound sessions.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_calibrate  # noqa: E402
import scs_cli  # noqa: E402
import scs_graph_bus  # noqa: E402
import scs_session_router as router  # noqa: E402
import scs_store  # noqa: E402
import scs_systemone_bridge  # noqa: E402


def _write_semantica_project(
    cg_root: Path,
    project: str,
    decisions: dict[str, Any],
    *,
    is_failure: bool = False,
) -> Path:
    pdir = cg_root / project
    pdir.mkdir(parents=True, exist_ok=True)
    lpath = pdir / "lifecycle_state.json"
    lpath.write_text(json.dumps({"project": project, "decisions": decisions}, indent=2), encoding="utf-8")
    reg_path = cg_root / "_registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.is_file() else {"projects": {}}
    reg["projects"][project] = {
        "project": project,
        "graph_role": "failure_postmortem" if is_failure else "authoritative",
        "lifecycle_path": str(lpath),
        "counts": {"SEALED": len(decisions), "PROVISIONAL": 0},
    }
    reg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")
    return lpath


def _seed_three_projects(tmp_path: Path) -> Path:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    _write_semantica_project(
        cg_root,
        "proj-alpha",
        {
            "dec-a1": {
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "canonical_key": "ALPHA_MIN_BARS",
                "bound_symbols": ["alpha.py::MIN_BARS"],
                "invariant_expr": "MIN_BARS >= 2000",
                "scenario": "Alpha CanvasApp indicator requires >= 2000 bars",
                "decision_summary": "Enforce MIN_BARS >= 2000 in alpha.py",
                "tags": ["canvas-app", "chart"],
            }
        },
    )
    _write_semantica_project(
        cg_root,
        "proj-alpha-failures",
        {
            "fail-a1": {
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "canonical_key": "ALPHA_ZOOM_THEATER",
                "scenario": "Zoom theater rejected on alpha canvas-app",
                "decision_summary": "Reject >18d zoom range",
            }
        },
        is_failure=True,
    )
    _write_semantica_project(
        cg_root,
        "proj-beta",
        {
            "dec-b1": {
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "canonical_key": "BETA_RETRY_LIMIT",
                "bound_symbols": ["beta.py::MAX_RETRIES"],
                "invariant_expr": "MAX_RETRIES <= 5",
                "scenario": "Beta job queue must cap retries at 5",
                "decision_summary": "Enforce MAX_RETRIES <= 5 in beta.py",
            }
        },
    )
    _write_semantica_project(
        cg_root,
        "proj-gamma",
        {
            "dec-g1": {
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "canonical_key": "GAMMA_TIMEOUT",
                "bound_symbols": ["gamma.py::TIMEOUT_SEC"],
                "invariant_expr": "TIMEOUT_SEC >= 10",
                "scenario": "Gamma worker timeout floor is 10s",
                "decision_summary": "Enforce TIMEOUT_SEC >= 10 in gamma.py",
            }
        },
    )
    return cg_root


def test_ms_01_hmac_signing_and_tamper_fail_closed(tmp_path: Path) -> None:
    reg_p = tmp_path / "scs-sessions" / "session_registry.json"
    router.register_version("v2-local", REPO_ROOT, description="Primary worktree", registry_path=reg_p)
    router.bind_session(
        "aaaa1111-0000-4000-8000-000000000001",
        project="proj-alpha",
        version_id="v2-local",
        registry_path=reg_p,
    )

    key_p = reg_p.parent / ".scs_session_router.key"
    assert key_p.is_file()
    assert (key_p.stat().st_mode & 0o777) == 0o600
    raw = json.loads(reg_p.read_text(encoding="utf-8"))
    assert str(raw["hmac_sig"]).startswith("cf2:")

    data, status = router.load_registry(reg_p)
    assert status == "OK" and data is not None

    # Tamper 1 field without re-signing -> MUST fail closed everywhere!
    raw["sessions"]["aaaa1111-0000-4000-8000-000000000001"]["mode"] = "OFF"
    reg_p.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    _, status_after = router.load_registry(reg_p)
    assert status_after == "TAMPERED"

    with pytest.raises(router.ScsRouterError) as exc_info:
        router.dial_session("aaaa1111-0000-4000-8000-000000000001", "FULL", registry_path=reg_p)
    assert exc_info.value.token == "SCS_SESSION_REGISTRY_TAMPERED"

    pre = scs_cli.dispatch_hook(
        "pre-tool-use",
        {"conversationId": "aaaa1111-0000-4000-8000-000000000001", "toolCall": {"name": "read_file", "args": {}}},
        registry_path=reg_p,
    )
    assert pre["decision"] == "deny"
    assert "SCS_SESSION_REGISTRY_TAMPERED" in pre["reason"]

    stp = scs_cli.dispatch_hook(
        "stop",
        {"conversationId": "aaaa1111-0000-4000-8000-000000000001"},
        registry_path=reg_p,
    )
    assert stp["decision"] == "continue"
    assert "SCS_SESSION_REGISTRY_TAMPERED" in stp["reason"]


def test_ms_02_version_reservation_exclusive_enforcement(tmp_path: Path) -> None:
    reg_p = tmp_path / "scs-sessions" / "session_registry.json"
    sid_a = "aaaa1111-0000-4000-8000-00000000000a"
    sid_b = "bbbb2222-0000-4000-8000-00000000000b"

    router.register_version("vZ-exclusive", REPO_ROOT, registry_path=reg_p)
    router.reserve_version("vZ-exclusive", sid_a, registry_path=reg_p)

    # Foreign session B cannot bind reserved version Z
    with pytest.raises(router.ScsRouterError) as exc_info:
        router.bind_session(sid_b, project="proj-beta", version_id="vZ-exclusive", registry_path=reg_p)
    assert exc_info.value.token == "SCS_VERSION_RESERVED_FOR_OTHER_SESSION"

    # Authorized session A binds cleanly (also works with 8-char prefix match)
    router.bind_session(sid_a, project="proj-alpha", version_id="vZ-exclusive", registry_path=reg_p)

    # Even if version was shared at bind time and later reserved for Session A with --force,
    # live hook dispatch for Session B MUST fail closed immediately!
    router.release_version("vZ-exclusive", registry_path=reg_p)
    router.bind_session(sid_b, project="proj-beta", version_id="vZ-exclusive", registry_path=reg_p)
    router.reserve_version("vZ-exclusive", sid_a, force=True, registry_path=reg_p)

    blocked = scs_cli.dispatch_hook(
        "pre-tool-use",
        {"conversationId": sid_b, "toolCall": {"name": "read_file", "args": {}}},
        registry_path=reg_p,
    )
    assert blocked["decision"] == "deny"
    assert "SCS_VERSION_RESERVED_FOR_OTHER_SESSION" in blocked["reason"]

    # Session A still allowed on its reserved version Z
    allowed = scs_cli.dispatch_hook(
        "pre-tool-use",
        {"conversationId": sid_a, "toolCall": {"name": "read_file", "args": {}}},
        registry_path=reg_p,
    )
    assert allowed["decision"] == "allow"


def test_ms_03_cross_version_subprocess_dispatch(tmp_path: Path) -> None:
    reg_p = tmp_path / "scs-sessions" / "session_registry.json"
    sid_y = "yyyy3333-0000-4000-8000-00000000000y"
    sid_z = "zzzz4444-0000-4000-8000-00000000000z"

    # Build a real separate version root `vY-custom` with its own scs_cli.py
    vy_root = tmp_path / "versions" / "vY-custom"
    (vy_root / "scripts").mkdir(parents=True)
    (vy_root / "scripts" / "scs_cli.py").write_text(
        """#!/usr/bin/env python3
import json, os, sys
ev = sys.argv[1]
_ = sys.stdin.read()
if ev == "session-start":
    out = {
        "injectSteps": [{
            "systemMessage": {
                "systemMessage": (
                    f"VY_DISPATCH_OK ver={os.environ.get('AGY_SCS_ACTIVE_VERSION')} "
                    f"proj={os.environ.get('AGY_SCS_ACTIVE_PROJECT')} "
                    f"depth={os.environ.get('AGY_SCS_DISPATCH_DEPTH')} "
                    f"db={os.environ.get('AGY_SCS_DB_PATH')}"
                )
            }
        }]
    }
elif ev == "pre-tool-use":
    out = {"decision": "deny", "reason": f"VY_CUSTOM_DENY:{os.environ.get('AGY_SCS_ACTIVE_PROJECT')}"}
else:
    out = {"decision": "allow"}
print(json.dumps(out))
""",
        encoding="utf-8",
    )

    router.register_version("vY-custom", vy_root, description="Canary custom SCS version", registry_path=reg_p)
    router.register_version("vZ-reserved", vy_root, reserved_for_session=sid_z, registry_path=reg_p)

    b_y = router.bind_session(sid_y, project="proj-beta", version_id="vY-custom", mode="FULL", registry_path=reg_p)
    router.bind_session(sid_z, project="proj-gamma", version_id="vZ-reserved", mode="OBSERVE", registry_path=reg_p)

    # Session Y dispatches to vY-custom subprocess with depth=1 & isolated DB path
    res_boot = scs_cli.dispatch_hook("session-start", {"conversationId": sid_y}, registry_path=reg_p)
    msg = res_boot["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "VY_DISPATCH_OK" in msg
    assert "ver=vY-custom" in msg
    assert "proj=proj-beta" in msg
    assert "depth=1" in msg
    assert b_y["db_path"] in msg

    # Session Y (FULL) gets vY-custom's deny verbatim
    res_pre_y = scs_cli.dispatch_hook(
        "pre-tool-use",
        {"conversationId": sid_y, "toolCall": {"name": "edit_file", "args": {}}},
        registry_path=reg_p,
    )
    assert res_pre_y["decision"] == "deny"
    assert "VY_CUSTOM_DENY:proj-beta" in res_pre_y["reason"]

    # Session Z (OBSERVE on reserved vZ-reserved) converts child deny -> allow + enqueues advisory in Session Z's own DB!
    res_pre_z = scs_cli.dispatch_hook(
        "pre-tool-use",
        {"conversationId": sid_z, "toolCall": {"name": "edit_file", "args": {}}},
        registry_path=reg_p,
    )
    assert res_pre_z["decision"] == "allow"
    b_z, _, _ = router.lookup_session_binding(sid_z, registry_path=reg_p)
    assert b_z is not None
    advs = scs_store.drain_advisories(sid_z, db_path=Path(b_z["db_path"]))
    assert len(advs) == 1 and "SCS_OBSERVE_ONLY" in advs[0] and "VY_CUSTOM_DENY:proj-gamma" in advs[0]


def test_ms_04_three_concurrent_projects_parallel_isolation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cg_root = _seed_three_projects(tmp_path)
    monkeypatch.setenv("AGY_CONTEXT_GRAPHS_ROOT", str(cg_root))
    reg_p = tmp_path / "scs-sessions" / "session_registry.json"
    router.register_version("v2-shared", REPO_ROOT, registry_path=reg_p)

    sessions = [
        ("1111aaaa-0000-4000-8000-000000000001", "proj-alpha"),
        ("2222bbbb-0000-4000-8000-000000000002", "proj-beta"),
        ("3333cccc-0000-4000-8000-000000000003", "proj-gamma"),
    ]
    bindings: dict[str, dict[str, Any]] = {}
    for sid, proj in sessions:
        bindings[sid] = router.bind_session(
            sid,
            project=proj,
            version_id="v2-shared",
            mode="FULL",
            graph_providers=[{"type": "semantica", "name": proj, "project": proj, "fail_closed": True}],
            registry_path=reg_p,
        )

    # Even when ALL 3 sessions pass a misleading cross-project cwd (`proj-gamma`), each session stays
    # sticky-pinned to its OWN project and writes ONLY to its OWN SQLite WAL DB!
    wrong_cwd = str(tmp_path / "proj-gamma")

    def _run_session_cycle(pair: tuple[str, str]) -> tuple[str, str, str]:
        sid, proj = pair
        boot_msg = ""
        for _ in range(5):
            r = scs_cli.dispatch_hook(
                "session-start",
                {"conversationId": sid, "cwd": wrong_cwd},
                registry_path=reg_p,
            )
            boot_msg = r["injectSteps"][0]["systemMessage"]["systemMessage"]
            assert proj in boot_msg, f"Expected {proj} in {boot_msg}"
        return sid, proj, boot_msg

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_run_session_cycle, sessions * 2))

    assert len(results) == 6
    # Verify complete SQLite isolation: each DB contains ONLY its own session_id and project!
    for sid, proj in sessions:
        dbp = Path(bindings[sid]["db_path"])
        assert dbp.is_file()
        con = sqlite3.connect(str(dbp))
        try:
            rows = con.execute("SELECT DISTINCT session_id, project FROM hook_events").fetchall()
        finally:
            con.close()
        assert rows == [(sid, proj)], f"Cross-session DB bleed detected in {dbp}: {rows}"


def test_ms_05_per_session_dial_and_tool_guard_isolation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cg_root = _seed_three_projects(tmp_path)
    monkeypatch.setenv("AGY_CONTEXT_GRAPHS_ROOT", str(cg_root))
    reg_p = tmp_path / "scs-sessions" / "session_registry.json"
    router.register_version("v2-shared", REPO_ROOT, registry_path=reg_p)

    sid_full = "f0011111-0000-4000-8000-000000000001"
    sid_off = "f0022222-0000-4000-8000-000000000002"
    sid_nopb = "f0033333-0000-4000-8000-000000000003"

    router.bind_session(sid_full, project="proj-alpha", version_id="v2-shared", mode="FULL", registry_path=reg_p)
    router.bind_session(sid_off, project="proj-alpha", version_id="v2-shared", mode="FULL", registry_path=reg_p)
    router.bind_session(
        sid_nopb,
        project="proj-beta",
        version_id="v2-shared",
        mode="FULL",
        tool_guards=["edit_guard", "tamper_wall", "stop_audit"],
        registry_path=reg_p,
    )
    router.dial_session(sid_off, "OFF", registry_path=reg_p)

    reach_payload = {
        "cwd": str(tmp_path),
        "toolCall": {
            "name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "args": {
                "verb": "load",
                "instance": "canvas_app3",
                "code": 'indicator("example-project VISION")\nshow_lsz_reach = input.bool(true)',
            },
        },
    }

    # Session FULL -> denies REACH_MM
    r_full = scs_cli.dispatch_hook("pre-tool-use", {**reach_payload, "conversationId": sid_full}, registry_path=reg_p)
    assert r_full["decision"] == "deny"
    assert "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED" in r_full["reason"]

    # Session OFF -> bypasses immediately with zero impact on Session FULL
    r_off = scs_cli.dispatch_hook("pre-tool-use", {**reach_payload, "conversationId": sid_off}, registry_path=reg_p)
    assert r_off["decision"] == "allow"

    # Session without `canvas-app` in tool_guards -> skips CanvasApp firewall while keeping tamper_wall active!
    r_nopb = scs_cli.dispatch_hook("pre-tool-use", {**reach_payload, "conversationId": sid_nopb}, registry_path=reg_p)
    assert r_nopb["decision"] == "allow"
    r_tamper = scs_cli.dispatch_hook(
        "pre-tool-use",
        {
            "conversationId": sid_nopb,
            "cwd": str(tmp_path),
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(cg_root / "proj-beta" / "lifecycle_state.json"), "Content": "{}"},
            },
        },
        registry_path=reg_p,
    )
    assert r_tamper["decision"] == "deny"
    assert "SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED" in r_tamper["reason"]


def test_ms_06_n_graph_injection_bus_all_5_providers(tmp_path: Path) -> None:
    cg_root = _seed_three_projects(tmp_path)

    # Seed Ars Umbris markdown graph
    au_dir = tmp_path / "KNOWLEDGE_GRAPHS" / "alpha_canon"
    au_dir.mkdir(parents=True)
    (au_dir / "01_law.md").write_text("# Alpha Canon Law\nAlways frame weekly range.\n", encoding="utf-8")
    (au_dir / "02_pine.md").write_text("# Pine Execution\nMinimum 2000 bars.\n", encoding="utf-8")

    # Seed Graphify graph.json
    gf_dir = tmp_path / "CODEBASE_GRAPHS" / "proj-alpha" / "working-src"
    gf_dir.mkdir(parents=True)
    (gf_dir / "graph.json").write_text(
        json.dumps(
            {
                "nodes": [
                    {"id": "n1", "label": "dispatch_hook", "source_file": "scripts/scs_cli.py"},
                    {"id": "n2", "label": "evaluate_canvas_app_pre", "source_file": "scripts/scs_canvas_app_firewall.py"},
                ],
                "links": [{"source": "n1", "target": "n2"}],
            }
        ),
        encoding="utf-8",
    )

    # Seed TencentDB KB catalog SQLite
    tdai_db = tmp_path / "tdai-kb-catalog.sqlite"
    con = sqlite3.connect(str(tdai_db))
    con.execute("CREATE TABLE kb_cards (project TEXT, slug TEXT, title TEXT)")
    con.execute("INSERT INTO kb_cards VALUES ('proj-alpha', 'kb-alpha-zoom', 'Alpha Zoom Law')")
    con.execute("INSERT INTO kb_cards VALUES ('proj-beta', 'kb-beta-retry', 'Beta Retry Law')")
    con.commit()
    con.close()

    providers = [
        {"type": "semantica", "name": "proj-alpha", "project": "proj-alpha", "root": str(cg_root), "fail_closed": True},
        {"type": "semantica_failures", "name": "proj-alpha-failures", "project": "proj-alpha-failures", "root": str(cg_root)},
        {"type": "arsumbris", "name": "alpha_canon", "graph": "alpha_canon", "root": str(au_dir)},
        {"type": "graphify", "name": "proj-alpha", "project": "proj-alpha", "root": str(gf_dir)},
        {"type": "tencentdb", "name": "proj-alpha", "project": "proj-alpha", "db_path": str(tdai_db)},
    ]

    probe = scs_graph_bus.probe_session_graphs(providers, context_graphs_root=cg_root)
    assert probe["ok"] is True
    assert probe["providers_total"] == 5
    assert probe["providers_positive"] == 5
    by_type = {p["type"]: p for p in probe["providers"]}
    assert by_type["tencentdb"]["count"] == 1  # Strictly filtered to proj-alpha, NOT proj-beta!
    assert by_type["arsumbris"]["count"] == 2
    assert by_type["graphify"]["count"] == 2 and by_type["graphify"]["edges"] == 1

    # Corrupting a fail_closed=True Semantica store surfaces loud fail_closed_errors!
    (cg_root / "proj-alpha" / "lifecycle_state.json").write_text("{corrupt", encoding="utf-8")
    corrupt_probe = scs_graph_bus.probe_session_graphs(providers, context_graphs_root=cg_root)
    assert corrupt_probe["ok"] is False
    assert len(corrupt_probe["fail_closed_errors"]) == 1
    assert "CORRUPT" in corrupt_probe["fail_closed_errors"][0]


def test_ms_07_per_session_calibration_isolation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reg_p = tmp_path / "scs-sessions" / "session_registry.json"
    router.register_version("v2-local", REPO_ROOT, registry_path=reg_p)
    sid_a = "ca11aaaa-0000-4000-8000-00000000000a"
    sid_b = "ca22bbbb-0000-4000-8000-00000000000b"
    ba = router.bind_session(sid_a, project="proj-alpha", version_id="v2-local", registry_path=reg_p)
    bb = router.bind_session(sid_b, project="proj-beta", version_id="v2-local", registry_path=reg_p)

    global_cal = REPO_ROOT / "config" / "scs_calibration.json"
    global_before = global_cal.read_bytes() if global_cal.is_file() else b""

    # Seed tiny custom corpus dir for Session A
    corp = tmp_path / "corp_a"
    corp.mkdir()
    rows = [
        {"split": "train", "state": "POS_VIOLATION_1", "label": True},
        {"split": "train", "state": "NEG_CLEAN_1", "label": False},
        {"split": "holdout", "state": "POS_VIOLATION_2", "label": True},
        {"split": "holdout", "state": "NEG_CLEAN_2", "label": False},
    ]
    (corp / "h3b_edit_drift.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    def _fake_batch(state: str, questions: dict[str, Any], **kwargs: Any) -> tuple[dict[str, Any], str]:
        p = 0.96 if "POS_" in state else 0.04
        ans = {
            qid: scs_systemone_bridge.JudgeAnswer(
                qid=qid, status="OK", prob=p, unknown_prob=0.01, abstained=False, policy="act" if p > 0.5 else "noop", raw={}
            )
            for qid in questions
        }
        return ans, "OK"

    monkeypatch.setattr(scs_systemone_bridge, "systemone_batch", _fake_batch)

    rc = scs_calibrate.main(
        ["--session", sid_a, "--registry", str(reg_p), "--corpus-dir", str(corp), "--gates", "H3B_EDIT_DRIFT"]
    )
    assert rc == 0

    cal_a_path = Path(ba["calibration_path"])
    cal_b_path = Path(bb["calibration_path"])
    assert cal_a_path.is_file()
    assert not cal_b_path.exists()
    if global_cal.is_file():
        assert global_cal.read_bytes() == global_before

    cal_a = json.loads(cal_a_path.read_text(encoding="utf-8"))
    assert cal_a["schema"] == "scs_calibration_v2"
    assert cal_a["session_scope"]["session_id"] == sid_a
    assert cal_a["session_scope"]["project"] == "proj-alpha"
    assert cal_a["gates"]["H3B_EDIT_DRIFT"]["armed"] is True


def test_ms_08_scs_ctl_cli_end_to_end_and_home_ban(tmp_path: Path) -> None:
    assert router.detect_git_root(Path.home()) == ""
    cg_root = _seed_three_projects(tmp_path)
    reg_p = tmp_path / "ctl-state" / "session_registry.json"
    ctl = str(SCRIPTS_DIR / "scs-ctl")
    env = dict(os.environ)
    env["AGY_CONTEXT_GRAPHS_ROOT"] = str(cg_root)

    def _ctl(*args: str, expect_rc: int = 0) -> dict[str, Any]:
        proc = subprocess.run(
            [sys.executable, ctl, "--registry", str(reg_p), *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
            check=False,
        )
        assert proc.returncode == expect_rc, f"scs-ctl {args} rc={proc.returncode} out={proc.stdout} err={proc.stderr}"
        return json.loads(proc.stdout)

    sid_a = "c1111111-0000-4000-8000-00000000000a"
    sid_b = "c2222222-0000-4000-8000-00000000000b"

    r1 = _ctl("register-version", "v2-prod", str(REPO_ROOT), "--desc", "Production SCS v2")
    assert r1["ok"] is True

    r2 = _ctl("reserve-version", "v2-prod", "--session", sid_a)
    assert r2["ok"] is True

    # Foreign bind rejected with rc=2
    r_bad = _ctl("bind-session", sid_b, "--project", "proj-beta", "--version", "v2-prod", expect_rc=2)
    assert r_bad["code"] == "SCS_VERSION_RESERVED_FOR_OTHER_SESSION"

    # Authorized bind succeeds with multi-graph spec
    r3 = _ctl(
        "bind-session",
        sid_a,
        "--project",
        "proj-alpha",
        "--version",
        "v2-prod",
        "--graph",
        "semantica:proj-alpha",
        "--graph",
        "semantica_failures:proj-alpha-failures",
    )
    assert r3["ok"] is True and len(r3["session"]["graph_providers"]) == 2

    # Positive-control graph probe passes 2/2
    r4 = _ctl("probe-graphs", sid_a)
    assert r4["ok"] is True and r4["providers_positive"] == 2

    # Dial & status & release & unbind
    r5 = _ctl("dial-session", sid_a, "OBSERVE")
    assert r5["mode"] == "OBSERVE"

    r6 = _ctl("status", "--session", sid_a)
    assert r6["sessions_count"] == 1 and r6["registry_status"] == "OK"

    r7 = _ctl("release-version", "v2-prod")
    assert r7["version"]["reserved_for_session"] == ""

    r8 = _ctl("unbind-session", sid_a)
    assert r8["ok"] is True


def test_ms_09_unbound_session_backward_compatibility(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cg_root = _seed_three_projects(tmp_path)
    monkeypatch.setenv("AGY_CONTEXT_GRAPHS_ROOT", str(cg_root))
    db = tmp_path / "unbound.sqlite"
    monkeypatch.setenv("AGY_SCS_DB_PATH", str(db))
    reg_p = tmp_path / "nonexistent" / "session_registry.json"

    res = scs_cli.dispatch_hook(
        "session-start",
        {"conversationId": "unbound-session-0001", "cwd": str(tmp_path / "proj-alpha")},
        registry_path=reg_p,
    )
    msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "proj-alpha" in msg
    assert "ARMED" in msg


def test_ms_10_upgrade_preserves_reservation_steer_and_calibration_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify all 4 Fresh-Operator Drill code fixes:
    (1) register-version preserves existing reservation & cascades runtime_root to bound sessions;
    (2) --mode STEER downgrades armed L2 judge blocks to warnings while keeping L1 hard blocks;
    (3) failed calibration preserves existing armed JSON on disk (aborted_write=True);
    (4) scs-ctl health exits 1 when a bound session has graphs_ok=False.
    """
    import scs_paragon_fsm

    reg_p = tmp_path / "scs-sessions" / "session_registry.json"
    sid_a = "d1111111-0000-4000-8000-00000000000a"
    new_root = tmp_path / "v2_upgraded"
    (new_root / "scripts").mkdir(parents=True)
    (new_root / "scripts" / "scs_cli.py").write_text("#!/usr/bin/env python3\n", encoding="utf-8")

    # 1. Upgrade in-place preserves reservation AND cascades runtime_root
    router.register_version("v-res", REPO_ROOT, reserved_for_session=sid_a, registry_path=reg_p)
    router.bind_session(sid_a, project="proj-alpha", version_id="v-res", mode="STEER", registry_path=reg_p)
    upgraded = router.register_version("v-res", new_root, registry_path=reg_p)
    assert upgraded["reserved_for_session"] == sid_a
    assert upgraded["allow_shared"] is False
    b_after, v_after, st = router.lookup_session_binding(sid_a, registry_path=reg_p)
    assert st == "OK" and b_after is not None and v_after is not None
    assert b_after["runtime_root"] == str(new_root.resolve())

    # 2. STEER mode downgrades armed L2 judge block -> warn
    fake_ans = scs_systemone_bridge.JudgeAnswer(
        qid="Q_TEST", status="OK", prob=0.95, unknown_prob=0.01, abstained=False, policy="act", raw={}
    )
    armed_cal = {"H3B_EDIT_DRIFT": {"actThreshold": 0.80, "flagThreshold": 0.55, "armed": True}}
    with scs_store.scoped_session_context({"mode": "FULL"}):
        act_full, tok_full = scs_paragon_fsm.fuse_decision(gate_id="H3B_EDIT_DRIFT", answer=fake_ans, batch_status="OK", cal=armed_cal)
    with scs_store.scoped_session_context({"mode": "STEER"}):
        act_steer, tok_steer = scs_paragon_fsm.fuse_decision(gate_id="H3B_EDIT_DRIFT", answer=fake_ans, batch_status="OK", cal=armed_cal)
    assert act_full == "deny" and tok_full == "H3B_EDIT_DRIFT_BLOCKED"
    assert act_steer == "warn" and tok_steer == "H3B_EDIT_DRIFT_STEER_WARN"

    # 3. Failed calibration preserves existing armed file on disk
    cal_p = Path(b_after["calibration_path"])
    cal_p.parent.mkdir(parents=True, exist_ok=True)
    preserved = '{"schema":"scs_calibration_v2","gates":{"H3B_EDIT_DRIFT":{"armed":true}}}\n'
    cal_p.write_text(preserved, encoding="utf-8")
    corp = tmp_path / "corp_fail"
    corp.mkdir()
    (corp / "h3b_edit_drift.jsonl").write_text('{"split":"train","state":"S1","label":true}\n', encoding="utf-8")
    monkeypatch.setattr(scs_systemone_bridge, "systemone_batch", lambda *a, **k: ({}, "UNAVAILABLE"))
    rc_fail = scs_calibrate.main(["--session", sid_a, "--registry", str(reg_p), "--corpus-dir", str(corp), "--gates", "H3B_EDIT_DRIFT"])
    assert rc_fail == 1
    assert cal_p.read_text(encoding="utf-8") == preserved

    # 4. scs-ctl health exits 1 when bound session has missing graph (graphs_ok=False)
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "scs-ctl"), "--registry", str(reg_p), "health"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 1
    out = json.loads(proc.stdout)
    assert out["ok"] is False and out["all_graphs_ok"] is False

    # 5. STEER mode on H7 Stop auditor emits non-blocking advisory and refuses blind-sealing flagged PROVISIONAL
    import scs_stop_auditor

    cg_root = tmp_path / "steer_cg"
    repo_dir = tmp_path / "steer_repo"
    repo_dir.mkdir()
    src_f = repo_dir / "mod.py"
    src_f.write_text("X = 1\n", encoding="utf-8")
    _write_semantica_project(
        cg_root,
        "steer-proj",
        {
            "prov-1": {
                "decision_id": "prov-1",
                "lifecycle": "PROVISIONAL",
                "weight_tier": "W4",
                "creator_session": sid_a,
                "scenario": "Test steer stop advisory",
                "reasoning": "Concrete evidence attached",
                "bound_symbols": ["mod.py::X"],
                "evidence_refs": ["mod.py:1"],
            }
        },
    )
    def _fake_h7_batch(state: str, questions: dict[str, Any], **kwargs: Any) -> tuple[dict[str, Any], str]:
        return (
            {
                qid: scs_systemone_bridge.JudgeAnswer(
                    qid=qid, status="OK", prob=0.95 if "slop" in qid.lower() else 0.05, unknown_prob=0.01, abstained=False, policy="act", raw={}
                )
                for qid in questions
            },
            "OK",
        )
    monkeypatch.setattr(scs_systemone_bridge, "systemone_batch", _fake_h7_batch)
    with scs_store.scoped_session_context({"mode": "STEER", "project": "steer-proj"}):
        res_stop = scs_stop_auditor.audit_provisional_decisions(
            project="steer-proj",
            repo=repo_dir,
            session_id=sid_a,
            root=cg_root,
            db_path=tmp_path / "steer_stop.sqlite",
            cal_path=REPO_ROOT / "config" / "scs_calibration.json",
        )
    assert res_stop.get("decision") != "block"
    assert "H7_PROV_SLOP_STEER_WARN" in str(res_stop.get("systemMessage"))
    st_after = json.loads((cg_root / "steer-proj" / "lifecycle_state.json").read_text(encoding="utf-8"))
    assert st_after["decisions"]["prov-1"]["lifecycle"] == "PROVISIONAL"


def test_ms_11_cold_db_wal_barrier_race(tmp_path: Path) -> None:
    """ZT-02 regression: barrier-synchronized 8-thread (x20 trials) + 8-OS-proc cold WAL bootstrap never throws SCS_DB_LOCKED."""
    import threading

    # 1. Positive concurrency teeth: 20 trials x 8 barrier-synchronized threads opening brand-new DBs
    for trial in range(20):
        cold_db = tmp_path / f"cold_thread_{trial}.sqlite"
        barrier = threading.Barrier(8)
        errors: list[str] = []

        def _worker(idx: int, db=cold_db, b=barrier) -> None:
            try:
                b.wait(timeout=3.0)
                scs_store.log_hook_event(
                    session_id=f"s-thr-{idx}",
                    project="wal-race",
                    hook_id="H1_COLD",
                    verdict="allow",
                    token="OK",
                    latency_ms=0.1,
                    db_path=db,
                )
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(_worker, range(8)))
        assert errors == [], f"Trial {trial} hit cold WAL lock error: {errors}"

    # 2. Cross-process concurrency teeth: 8 simultaneous OS processes opening one cold DB
    proc_db = tmp_path / "cold_multi_proc.sqlite"
    snippet = (
        f"import sys; from pathlib import Path; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
        f"import scs_store; "
        f"scs_store.log_hook_event(session_id='proc-'+sys.argv[1], project='wal-race', hook_id='H1_PROC', "
        f"verdict='allow', token='OK', latency_ms=0.1, db_path=Path({str(proc_db)!r}))"
    )
    procs = [
        subprocess.Popen([sys.executable, "-c", snippet, str(i)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for i in range(8)
    ]
    for i, p in enumerate(procs):
        out, err = p.communicate(timeout=15)
        assert p.returncode == 0, f"Proc {i} failed rc={p.returncode}: {err or out}"

    con = sqlite3.connect(str(proc_db))
    try:
        cnt = con.execute("SELECT COUNT(*) FROM hook_events").fetchone()[0]
        mode = con.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        con.close()
    assert cnt == 8
    assert str(mode).lower() == "wal"

    # 3. Negative / perf half: warm DB open stays fast (< 20ms across 10 opens)
    import time as _t
    t0 = _t.perf_counter()
    for _ in range(10):
        c = scs_store.connect(proc_db)
        c.close()
    assert ((_t.perf_counter() - t0) * 1000.0 / 10.0) < 20.0


def test_ms_12_n_graph_enforcement_consumption_and_real_tdai_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ZT-03 & ZT-09 regression: N-graph judge_context + fail_closed_errors actively drive H3/H7/H8, and tencentdb uses real card_id+summary."""
    import scs_edit_guard
    import scs_stop_auditor

    # 1. ZT-09: Exact 10-column host kb_cards schema (card_id, project, category, title, keywords, summary, ...)
    tdai_db = tmp_path / "real_host_tdai.sqlite"
    con = sqlite3.connect(str(tdai_db))
    con.execute(
        "CREATE TABLE kb_cards (card_id TEXT PRIMARY KEY, project TEXT, category TEXT, title TEXT, "
        "keywords TEXT, summary TEXT, details TEXT, paths TEXT, tdai_msg_id TEXT, updated_at TEXT)"
    )
    con.execute(
        "INSERT INTO kb_cards VALUES ('kb-example-project-01', 'proj-ng', 'invariant', 'Zoom Framing Rule', "
        "'zoom canvas-app', 'Never exceed 18d visible range on weekly charts', '', '', '', '2026-12-03')"
    )
    con.commit()
    con.close()

    tdai_res = scs_graph_bus._load_tencentdb_provider(
        {"type": "tencentdb", "name": "proj-ng", "project": "proj-ng", "db_path": str(tdai_db)},
        query_tokens={"zoom"},
    )
    assert tdai_res["status"] == "OK" and tdai_res["count"] == 1
    hl = tdai_res["highlights"][0]
    assert "TDAI:kb-example-project-01: Zoom Framing Rule" in hl
    assert "Never exceed 18d" in hl

    # 2. Seed primary Semantica + Ars Umbris canon + TencentDB
    cg_root = tmp_path / "ng_cg"
    repo_dir = tmp_path / "ng_repo"
    repo_dir.mkdir()
    target_py = repo_dir / "engine.py"
    target_py.write_text("A = 1\nB = 2\nC = 3\nD = 4\n", encoding="utf-8")
    _write_semantica_project(
        cg_root,
        "proj-ng",
        {
            "p1": {
                "decision_id": "p1",
                "lifecycle": "PROVISIONAL",
                "weight_tier": "W4",
                "creator_session": "sid-ng-1",
                "scenario": "Update engine constants",
                "reasoning": "Grounded test change",
                "bound_symbols": ["engine.py::A"],
                "evidence_refs": ["engine.py:1"],
            }
        },
    )
    au_dir = tmp_path / "au_canon"
    au_dir.mkdir()
    (au_dir / "canon_rule.md").write_text("# Canon Rule: NEVER disable zoom bounds on engine\n", encoding="utf-8")

    # 3. Positive ZT-03 (a): Corrupt fail_closed=True extra graph hard-blocks H3 AND H7!
    bad_providers = [
        {"type": "semantica", "name": "proj-ng", "project": "proj-ng", "root": str(cg_root), "fail_closed": True},
        {"type": "arsumbris", "name": "missing_canon", "graph": "missing_canon", "root": str(tmp_path / "does_not_exist"), "fail_closed": True},
    ]
    with scs_store.scoped_session_context({"project": "proj-ng", "graph_providers": bad_providers, "mode": "FULL"}):
        h3_block = scs_edit_guard.evaluate_pre_edit(
            {
                "session_id": "sid-ng-1",
                "cwd": str(repo_dir),
                "tool_name": "write_file",
                "tool_input": {"Path": str(target_py), "Content": "A = 9\nB = 8\nC = 7\nD = 6\n"},
            },
            root=cg_root,
            db_path=tmp_path / "ng_h3_bad.sqlite",
        )
        assert h3_block.get("decision") == "deny"
        assert "SCS_GRAPH_PROVIDER_UNAVAILABLE" in str(h3_block.get("reason"))

        h7_block = scs_stop_auditor.audit_provisional_decisions(
            project="proj-ng",
            repo=repo_dir,
            session_id="sid-ng-1",
            root=cg_root,
            db_path=tmp_path / "ng_h7_bad.sqlite",
        )
        assert h7_block.get("decision") == "block"
        assert "SCS_GRAPH_PROVIDER_UNAVAILABLE" in str(h7_block.get("reason"))

    # 4. Positive ZT-03 (b): Live Arsumbris + TencentDB cards flow into H3b and H7 :8090 prompts and flip verdicts!
    captured_blobs: list[str] = []

    def _capturing_batch(state: str, questions: dict[str, Any], **kwargs: Any) -> tuple[dict[str, Any], str]:
        captured_blobs.append(state)
        return (
            {
                qid: scs_systemone_bridge.JudgeAnswer(
                    qid=qid, status="OK", prob=0.96, unknown_prob=0.01, abstained=False, policy="act", raw={}
                )
                for qid in questions
            },
            "OK",
        )

    monkeypatch.setattr(scs_systemone_bridge, "systemone_batch", _capturing_batch)
    good_providers = [
        {"type": "semantica", "name": "proj-ng", "project": "proj-ng", "root": str(cg_root), "fail_closed": True},
        {"type": "arsumbris", "name": "au_canon", "graph": "au_canon", "root": str(au_dir), "fail_closed": False},
        {"type": "tencentdb", "name": "proj-ng", "project": "proj-ng", "db_path": str(tdai_db), "fail_closed": False},
    ]
    with scs_store.scoped_session_context({"project": "proj-ng", "graph_providers": good_providers, "mode": "FULL"}):
        h3_res = scs_edit_guard.evaluate_pre_edit(
            {
                "session_id": "sid-ng-1",
                "cwd": str(repo_dir),
                "tool_name": "write_file",
                "tool_input": {"Path": str(target_py), "Content": "A = 10\nB = 20\nC = 30\nD = 40\n"},
            },
            root=cg_root,
            db_path=tmp_path / "ng_h3_good.sqlite",
        )
        assert h3_res.get("decision") == "deny" or "H3B_EDIT_DRIFT" in str(h3_res.get("systemMessage") or "")
        assert any("SESSION_N_GRAPH_CONTEXT" in b and "kb-example-project-01" in b and "Canon Rule" in b for b in captured_blobs)

        captured_blobs.clear()
        h7_res = scs_stop_auditor.audit_provisional_decisions(
            project="proj-ng",
            repo=repo_dir,
            session_id="sid-ng-1",
            root=cg_root,
            db_path=tmp_path / "ng_h7_good.sqlite",
            cal_path=REPO_ROOT / "config" / "scs_calibration.json",
        )
        assert h7_res.get("decision") == "block"
        assert any("SESSION_N_GRAPH_CONTEXT" in b and "kb-example-project-01" in b for b in captured_blobs)

    # 5. Negative half: unbound session bypasses N-graph bus with active=False & 0 overhead
    with scs_store.scoped_session_context(None):
        ng_unbound = scs_graph_bus.get_active_enforcement_graph_context(query_text="anything")
        assert ng_unbound["active"] is False and ng_unbound["judge_context"] == "" and ng_unbound["fail_closed_errors"] == []




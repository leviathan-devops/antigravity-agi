"""AP-1, AP-4, AP-6 degradation & hard-fail tests: dead :8090, corrupt store, NaN, unarmed gate."""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scs_edit_guard  # noqa: E402
import scs_git_gate  # noqa: E402
import scs_index  # noqa: E402
import scs_paragon_fsm  # noqa: E402
import scs_session_boot  # noqa: E402
import scs_stop_auditor  # noqa: E402
import scs_systemone_bridge  # noqa: E402


def test_dead_8090_fails_closed_on_stop_never_blind_seals(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGY_SYSTEMONE_URL", "http://127.0.0.1:19999/v1/systemone")
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "demo"
    pdir.mkdir(parents=True)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("X = 1\n", encoding="utf-8")

    lf = {
        "project": "demo",
        "version": 1,
        "decisions": {
            "p-1": {
                "decision_id": "p-1",
                "lifecycle": "PROVISIONAL",
                "weight_tier": "W4",
                "creator_session": "s1",
                "updated_at": "2026-12-01T00:00:00+00:00",
                "scenario": "Pin X=1",
                "reasoning": "Concrete measured fix in app.py:1",
                "outcome": "X==1",
                "bound_symbols": ["app.py::X"],
                "invariant_expr": "X == 1",
                "evidence_refs": ["app.py:1"],
            }
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf, indent=2), encoding="utf-8")
    db = tmp_path / "scs.sqlite"

    res = scs_stop_auditor.audit_provisional_decisions(
        project="demo", repo=repo, session_id="s1", root=cg_root, db_path=db
    )
    assert res.get("decision") == "block"
    assert "SCS_STOP_JUDGE_UNAVAILABLE" in res.get("reason", "")
    # Verify PROVISIONAL was NOT silently sealed!
    after = json.loads((pdir / "lifecycle_state.json").read_text(encoding="utf-8"))
    assert after["decisions"]["p-1"]["lifecycle"] == "PROVISIONAL"


def test_dead_8090_emits_loud_warning_on_h3b_while_l1_still_blocks(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGY_SYSTEMONE_URL", "http://127.0.0.1:19999/v1/systemone")
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "example-app"
    pdir.mkdir(parents=True)
    repo = tmp_path / "repos" / "example-app"
    repo.mkdir(parents=True)
    lf = {
        "project": "example-app",
        "version": 1,
        "decisions": {
            "d1": {
                "decision_id": "d1",
                "canonical_key": "FABLE-D-105",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e1_pine.py::REACH_MM"],
                "invariant_expr": "REACH_MM == False",
                "scenario": "Keep REACH_MM False",
                "reasoning": "L1 hard invariant",
            },
            "d2": {
                "decision_id": "d2",
                "canonical_key": "W5-PROSE",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e1_pine.py::generate"],
                "invariant_expr": "",
                "scenario": "Preserve chart clarity",
                "reasoning": "Prose invariant",
            },
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf, indent=2), encoding="utf-8")
    (cg_root / "_registry.json").write_text(json.dumps({"projects": {"example-app": {"project": "example-app"}}}), encoding="utf-8")
    (cg_root / "_workspace_map.json").write_text(json.dumps({"workspaces": {str(repo): "example-app"}}), encoding="utf-8")
    scs_index.load_project_index("example-app", root=cg_root, force_rebuild=True)

    f = repo / "e1_pine.py"
    f.write_text("REACH_MM = False\ndef generate():\n    a = 1\n    b = 2\n    return a + b\n", encoding="utf-8")
    db = tmp_path / "scs.sqlite"

    # L1 STILL hard-blocks REACH_MM = True even with :8090 dead!
    r_l1 = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "s-dead",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {"Path": str(f), "Target": "REACH_MM = False", "Replacement": "REACH_MM = True"},
        },
        root=cg_root,
        db_path=db,
        enable_l2=True,
    )
    assert r_l1.get("decision") == "deny"

    # H3b emits loud SCS_SYSTEMONE_UNAVAILABLE warning on >=3-line prose edit
    r_l2 = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "s-dead",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {
                "Path": str(f),
                "Target": "    a = 1\n    b = 2\n    return a + b",
                "Replacement": "    a = 10\n    b = 20\n    c = 30\n    return a + b + c",
            },
        },
        root=cg_root,
        db_path=db,
        enable_l2=True,
    )
    assert "SCS_SYSTEMONE_UNAVAILABLE" in r_l2.get("systemMessage", "")


def test_corrupt_store_refused_across_h1_h3a_h6_h7(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "example-app"
    pdir.mkdir(parents=True)
    repo = tmp_path / "repos" / "example-app"
    repo.mkdir(parents=True)
    (pdir / "lifecycle_state.json").write_text("{corrupt", encoding="utf-8")
    (cg_root / "_registry.json").write_text(json.dumps({"projects": {"example-app": {"project": "example-app"}}}), encoding="utf-8")
    (cg_root / "_workspace_map.json").write_text(json.dumps({"workspaces": {str(repo): "example-app"}}), encoding="utf-8")
    f = repo / "e1_pine.py"
    f.write_text("REACH_MM = False\n", encoding="utf-8")
    db = tmp_path / "scs.sqlite"

    r_h1 = scs_session_boot.handle_session_start({"session_id": "c", "cwd": str(repo)}, root=cg_root, db_path=db)
    assert "SCS_STORE_CORRUPT" in r_h1.get("systemMessage", "")

    r_h3 = scs_edit_guard.evaluate_pre_edit(
        {"session_id": "c", "cwd": str(repo), "tool_name": "edit_file", "tool_input": {"Path": str(f), "Target": "False", "Replacement": "True"}},
        root=cg_root,
        db_path=db,
    )
    assert r_h3.get("decision") == "deny" and "SCS_STORE_CORRUPT" in r_h3.get("reason", "")

    rc_h6, out_h6 = scs_git_gate.run_git_gate(project="example-app", repo=repo, audit_dir=str(repo), root=cg_root)
    assert rc_h6 == 2 and out_h6["error"] == "SCS_STORE_CORRUPT"

    r_h7 = scs_stop_auditor.audit_provisional_decisions(project="example-app", repo=repo, session_id="c", root=cg_root, db_path=db)
    assert r_h7.get("decision") == "block" and "SCS_STORE_CORRUPT" in r_h7.get("reason", "")


def test_ap6_unarmed_gate_and_nan_rejection() -> None:
    cal = {"H3B_EDIT_DRIFT": {"actThreshold": 0.80, "flagThreshold": 0.55, "armed": False}}
    ans_high = scs_systemone_bridge.JudgeAnswer("Q", "OK", 0.96, 0.01, False, "flag", {})
    act, tok = scs_paragon_fsm.fuse_decision(gate_id="H3B_EDIT_DRIFT", answer=ans_high, batch_status="OK", cal=cal)
    assert act == "warn" and tok == "H3B_EDIT_DRIFT_UNARMED_HIGH"

    ans_nan = scs_systemone_bridge.JudgeAnswer("Q", "NAN_REJECTED", -1.0, 0.0, True, "unclassified", {})
    act2, tok2 = scs_paragon_fsm.fuse_decision(gate_id="H3B_EDIT_DRIFT", answer=ans_nan, batch_status="OK", cal=cal)
    assert act2 == "unavailable" and tok2 == "SCS_JUDGE_NAN_REJECTED"


def test_ap4_zero_epochseal_or_swe_core_coupling() -> None:
    forbidden = ("epoch_continuity", "tdai_hot_gc", "tdai_hook")
    for pyf in sorted(SCRIPTS_DIR.glob("*.py")):
        txt = pyf.read_text(encoding="utf-8")
        for tok in forbidden:
            assert tok not in txt, f"AP-4 coupling violation: {tok} found in {pyf.name}"

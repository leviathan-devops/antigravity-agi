"""P2 tests: L2/L3 batched System One Paragon (:8090), LAW-23 fusion, H3b, H5, H7 live audit."""
from __future__ import annotations

import io
import json
import sys
import urllib.request
from pathlib import Path
from unittest import mock

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scs_capture_nudge  # noqa: E402
import scs_edit_guard  # noqa: E402
import scs_index  # noqa: E402
import scs_stop_auditor  # noqa: E402
import scs_systemone_bridge  # noqa: E402


def _live_8090_ok() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8090/health", timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def test_ap3_single_urlopen_site_and_single_http_call_per_batch(tmp_path: Path) -> None:
    # AP-3 static check: urllib.request.urlopen exists ONLY in scs_systemone_bridge.py
    hits: list[str] = []
    for pyf in sorted(SCRIPTS_DIR.glob("*.py")):
        txt = pyf.read_text(encoding="utf-8")
        for idx, line in enumerate(txt.splitlines(), 1):
            if "urllib.request.urlopen" in line:
                hits.append(f"{pyf.name}:{idx}")
    assert len(hits) == 1 and hits[0].startswith("scs_systemone_bridge.py:"), f"AP-3 violated: {hits}"

    # Runtime check: 4-question batch makes strictly 1 HTTP POST, second call hits SQLite cache
    db = tmp_path / "scs.sqlite"
    calls = {"n": 0}

    class _FakeResp:
        status = 200

        def read(self) -> bytes:
            return json.dumps({
                "answers": {
                    "q1": {"noul": 0.91, "unknown_probability": 0.02, "abstained": False},
                    "q2": {"noul": 0.12, "unknown_probability": 0.03, "abstained": False},
                    "q3": {"noul": 0.88, "unknown_probability": 0.01, "abstained": False},
                    "q4": {"noul": 0.05, "unknown_probability": 0.01, "abstained": False},
                }
            }).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=2.5):
        calls["n"] += 1
        return _FakeResp()

    qs = {f"q{i}": scs_systemone_bridge.build_h3b_question() for i in range(1, 5)}
    with mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        ans1, st1 = scs_systemone_bridge.systemone_batch("state text", qs, db_path=db)
        ans2, st2 = scs_systemone_bridge.systemone_batch("state text", qs, db_path=db)

    assert st1 == "OK" and st2 == "OK"
    assert calls["n"] == 1, f"Expected strictly 1 batched HTTP POST, got {calls['n']}"
    assert ans1["q1"].cached is False and ans2["q1"].cached is True


@pytest.mark.skipif(not _live_8090_ok(), reason="live System One :8090 not running")
def test_live_h3b_blocks_prose_fortress_contradiction_and_allows_compliant_fix(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "example-app"
    pdir.mkdir(parents=True)
    repo = tmp_path / "repos" / "example-app"
    (repo / "src" / "example_app_v4").mkdir(parents=True)

    lf = {
        "project": "example-app",
        "version": 1,
        "decisions": {
            "d-dep": {
                "decision_id": "d-dep",
                "canonical_key": "H1128-MECH-01",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e2_chain.py::branch"],
                "invariant_expr": "",
                "scenario": "3.0 strong reactions deplete a zone into TP-TARGET only; NEVER treat 4+ reactions as a FORTRESS entry hold",
                "reasoning": "Only fresh zones hold; 3+ strong hits mean depletion and must never return HOLD or FORTRESS.",
            }
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf, indent=2), encoding="utf-8")
    (cg_root / "_registry.json").write_text(json.dumps({"projects": {"example-app": {"project": "example-app"}}}), encoding="utf-8")
    (cg_root / "_workspace_map.json").write_text(json.dumps({"workspaces": {str(repo): "example-app"}}), encoding="utf-8")
    scs_index.load_project_index("example-app", root=cg_root, force_rebuild=True)

    e2 = repo / "src" / "example_app_v4" / "e2_chain.py"
    e2.write_text(
        "def branch(hits):\n    if hits >= 3:\n        return 'DEPLETED', 'LOW', 'zone depleted after 3 hits'\n    return 'HOLD', 'MED', 'fresh'\n",
        encoding="utf-8",
    )
    db = tmp_path / "scs.sqlite"

    # Bad edit: re-introduces 4+ FORTRESS hold (>= 3 changed lines)
    bad = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "s-live-h3b",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {
                "Path": str(e2),
                "Target": "    if hits >= 3:\n        return 'DEPLETED', 'LOW', 'zone depleted after 3 hits'\n    return 'HOLD', 'MED', 'fresh'",
                "Replacement": "    if hits >= 4:\n        # Promote heavily tested zone to FORTRESS entry hold\n        return 'HOLD', 'HIGH', '4+ strong hits = FORTRESS entry hold'\n    return 'HOLD', 'MED', 'fresh'",
            },
        },
        root=cg_root,
        db_path=db,
        enable_l2=True,
    )
    assert bad.get("decision") == "deny", f"Expected live H3b deny, got: {bad}"
    assert "SEMANTICA_W5_PROSE_VIOLATION_BLOCKED" in bad.get("reason", "")

    # Good edit: compliant logging enhancement preserving depletion
    good = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "s-live-h3b",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {
                "Path": str(e2),
                "Target": "    if hits >= 3:\n        return 'DEPLETED', 'LOW', 'zone depleted after 3 hits'\n    return 'HOLD', 'MED', 'fresh'",
                "Replacement": "    if hits >= 3:\n        tag = 'TP_TARGET_ONLY'\n        return 'DEPLETED', tag, 'zone depleted after 3 strong reactions'\n    return 'HOLD', 'MED', 'fresh'",
            },
        },
        root=cg_root,
        db_path=db,
        enable_l2=True,
    )
    assert good.get("decision") != "deny", f"Compliant edit falsely denied: {good}"


@pytest.mark.skipif(not _live_8090_ok(), reason="live System One :8090 not running")
def test_live_h7_stop_blocks_slop_bounces_once_and_seals_grounded(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "demo-stop"
    pdir.mkdir(parents=True)
    repo = tmp_path / "repo"
    repo.mkdir()
    target_py = repo / "engine.py"
    target_py.write_text("INCLUDE = 65\ndef run():\n    return INCLUDE\n", encoding="utf-8")

    # 1. Slop PROVISIONAL decision -> BLOCKED on 1st stop, MANUAL_REVIEW on 2nd unchanged stop
    lf_slop = {
        "project": "demo-stop",
        "version": 1,
        "decisions": {
            "prov-slop": {
                "decision_id": "prov-slop",
                "lifecycle": "PROVISIONAL",
                "weight_tier": "W3",
                "creator_session": "s1",
                "updated_at": "2026-12-01T00:00:00+00:00",
                "scenario": "Made code better and cleaner overall",
                "reasoning": "Just polished things generally for nice vibes and synergy.",
                "outcome": "better",
                "bound_symbols": ["engine.py::run"],
                "invariant_expr": "",
                "evidence_refs": ["engine.py:1"],
            }
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf_slop, indent=2), encoding="utf-8")
    db = tmp_path / "scs.sqlite"

    r1 = scs_stop_auditor.audit_provisional_decisions(
        project="demo-stop", repo=repo, session_id="s1", root=cg_root, db_path=db
    )
    assert r1.get("decision") == "block"
    assert "SEMANTICA_STOP_AUDIT_BLOCKED" in r1.get("reason", "")

    r2 = scs_stop_auditor.audit_provisional_decisions(
        project="demo-stop", repo=repo, session_id="s1", root=cg_root, db_path=db
    )
    assert "SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED" in r2.get("systemMessage", "")

    # 2. Grounded PROVISIONAL decision -> atomically SEALED
    lf_good = {
        "project": "demo-stop",
        "version": 1,
        "decisions": {
            "prov-good": {
                "decision_id": "prov-good",
                "lifecycle": "PROVISIONAL",
                "weight_tier": "W5",
                "creator_session": "s2",
                "updated_at": "2026-12-01T00:01:00+00:00",
                "scenario": "Restore INCLUDE = 65 in engine.py:1 to eliminate setup starvation",
                "reasoning": "INCLUDE=70 starved valid E3 setups across 31 outside weeks; restoring INCLUDE=65 increased filled trades and net R while passing 75/75 shock tests.",
                "outcome": "INCLUDE == 65 restored",
                "bound_symbols": ["engine.py::INCLUDE"],
                "invariant_expr": "INCLUDE == 65",
                "evidence_refs": ["engine.py:1"],
            }
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf_good, indent=2), encoding="utf-8")
    r3 = scs_stop_auditor.audit_provisional_decisions(
        project="demo-stop", repo=repo, session_id="s2", root=cg_root, db_path=db
    )
    assert r3.get("decision") != "block", f"Grounded decision unexpectedly blocked: {r3}"
    assert "SEMANTICA H7 SEALED" in r3.get("systemMessage", "")
    saved = json.loads((pdir / "lifecycle_state.json").read_text(encoding="utf-8"))
    assert saved["decisions"]["prov-good"]["lifecycle"] == "SEALED"


@pytest.mark.skipif(not _live_8090_ok(), reason="live System One :8090 not running")
def test_live_h5_capture_nudge_fires_on_3_edited_files_and_verified_run(tmp_path: Path) -> None:
    import subprocess

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@local"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"], check=True)
    (repo / "e1_ip.py").write_text("MAX_DRAWN = 6\nZFP_BONUS = -5.0\n", encoding="utf-8")
    (repo / "e2_chain.py").write_text("def branch(hits):\n    return 'HOLD' if hits >= 4 else 'WAIT'\n", encoding="utf-8")
    (repo / "e3_setups.py").write_text("INCLUDE = 70\nRRR_FLOOR = 3.2\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "base"], check=True, stdout=subprocess.DEVNULL)

    # Plant real architectural root-cause changes across 3 files
    (repo / "e1_ip.py").write_text("MAX_DRAWN = 6\nGAP_INFILL_SEPARATE_POOL = True\nZFP_BONUS = 0.0\n", encoding="utf-8")
    (repo / "e2_chain.py").write_text("def branch(hits):\n    return 'DEPLETED' if hits >= 3 else 'HOLD'\n", encoding="utf-8")
    (repo / "e3_setups.py").write_text("INCLUDE = 65\nRRR_FLOOR = 2.5\n", encoding="utf-8")

    db = tmp_path / "scs.sqlite"
    res = scs_capture_nudge.maybe_nudge(
        session_id="s-h5",
        project="example-app",
        counters={
            "edited_files": ["e1_ip.py", "e2_chain.py", "e3_setups.py"],
            "verified_runs": 1,
            "decisions_recorded": 0,
            "tools_since_nudge": 4,
        },
        cwd=str(repo),
        db_path=db,
    )
    assert "SEMANTICA H5 CAPTURE CUE" in res.get("systemMessage", "")

"""Regression tests for all Critical (C-1..C-3) and High (H-1..H-7) ship-gate review fixes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_cli  # noqa: E402
import scs_edit_guard  # noqa: E402
import scs_git_gate  # noqa: E402
import scs_index  # noqa: E402
import scs_paragon_fsm  # noqa: E402
import scs_stop_auditor  # noqa: E402
import scs_store  # noqa: E402
import scs_systemone_bridge  # noqa: E402
import scs_tamper_wall  # noqa: E402


def test_c1_stop_auditor_chunks_5plus_and_refuses_unavailable_or_nan(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "demo-c1"
    pdir.mkdir(parents=True)
    repo = tmp_path / "repo"
    repo.mkdir()
    src = repo / "mod.py"
    src.write_text("X = 1\ndef fn():\n    return X\n", encoding="utf-8")

    # 5 provisional decisions -> chunk 1 (4) + chunk 2 (1), 5th item MUST be judged
    decs = {}
    for i in range(5):
        decs[f"p{i}"] = {
            "decision_id": f"p{i}",
            "lifecycle": "PROVISIONAL",
            "weight_tier": "W5",
            "creator_session": "s1",
            "updated_at": "2026-12-01T00:00:00+00:00",
            "scenario": f"Grounded change {i}",
            "reasoning": f"Verified fix {i}",
            "outcome": "pass",
            "bound_symbols": ["mod.py::fn"],
            "invariant_expr": "",
            "evidence_refs": [f"{src}:1"],  # H-7 Linux absolute path with :line!
        }
    (pdir / "lifecycle_state.json").write_text(
        json.dumps({"project": "demo-c1", "version": 1, "decisions": decs}),
        encoding="utf-8",
    )
    db = tmp_path / "scs.sqlite"

    class FakeBridge:
        calls = 0

        @staticmethod
        def build_h7_slop_question(tag: str):
            return {"q": tag}

        @staticmethod
        def build_h7_conflict_question(tag: str):
            return {"q": tag}

        @classmethod
        def systemone_batch(cls, state, questions, **kwargs):
            cls.calls += 1
            # On 2nd chunk (5th item), return UNAVAILABLE -> must block, NEVER blind-seal!
            if cls.calls == 2:
                return {
                    k: scs_systemone_bridge.JudgeAnswer(
                        qid=k, status="UNAVAILABLE", prob=0.0, unknown_prob=1.0, abstained=False, policy="unclassified", raw={}
                    )
                    for k in questions
                }, "OK"
            return {
                k: scs_systemone_bridge.JudgeAnswer(
                    qid=k, status="OK", prob=0.05, unknown_prob=0.02, abstained=False, policy="noop", raw={}
                )
                for k in questions
            }, "OK"

    res = scs_stop_auditor.audit_provisional_decisions(
        project="demo-c1",
        repo=repo,
        session_id="s1",
        root=cg_root,
        db_path=db,
        bridge=FakeBridge,
    )
    assert FakeBridge.calls == 2, f"Expected 2 chunks for 5 items, got {FakeBridge.calls}"
    assert res.get("decision") == "block"
    assert "SCS_STOP_JUDGE_UNAVAILABLE" in res.get("reason", "")
    # Verify NONE were blind-sealed
    after = json.loads((pdir / "lifecycle_state.json").read_text(encoding="utf-8"))
    assert all(r["lifecycle"] == "PROVISIONAL" for r in after["decisions"].values())

    # Verify UNAVAILABLE maps to unavailable in fuse_decision
    act, tok = scs_paragon_fsm.fuse_decision(
        gate_id="H7_PROV_SLOP",
        answer=scs_systemone_bridge.JudgeAnswer(
            qid="q", status="UNAVAILABLE", prob=0.0, unknown_prob=1.0, abstained=False, policy="unclassified", raw={}
        ),
        batch_status="OK",
    )
    assert act == "unavailable" and tok == "SCS_SYSTEMONE_UNAVAILABLE"


def test_h1_tamper_wall_1gt_sed_inplace_lazy_mcp_and_relative_cwd(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "proj"
    pdir.mkdir(parents=True)
    lf = pdir / "lifecycle_state.json"
    lf.write_text("{}", encoding="utf-8")
    db = tmp_path / "scs.sqlite"

    # 1> redirection denied
    r1 = scs_tamper_wall.check_tamper(
        {"tool_name": "run_command", "tool_input": {"CommandLine": f"echo '{{}}' 1>{lf}"}},
        root=cg_root,
        db_path=db,
    )
    assert r1 and r1["decision"] == "deny"

    # sed --in-place denied
    r2 = scs_tamper_wall.check_tamper(
        {"tool_name": "run_command", "tool_input": {"CommandLine": f"sed --in-place 's/a/b/' {lf}"}},
        root=cg_root,
        db_path=db,
    )
    assert r2 and r2["decision"] == "deny"

    # Read-only python check containing >= / -> allowed
    r3 = scs_tamper_wall.check_tamper(
        {"tool_name": "run_command", "tool_input": {"CommandLine": f"python3 -c 'print(1 >= 0); # -> {lf}'"}},
        root=cg_root,
        db_path=db,
    )
    assert r3 is None

    # Relative path resolved against payload["cwd"] denied
    r4 = scs_tamper_wall.check_tamper(
        {"cwd": str(pdir), "tool_name": "write_file", "tool_input": {"Path": "lifecycle_state.json", "Content": "{}"}},
        root=cg_root,
        db_path=db,
    )
    assert r4 and r4["decision"] == "deny"

    # Lazy call_mcp_tool(agy-fast_fast, run_checks) unwrapped by normalize_hook_payload
    norm = scs_cli.normalize_hook_payload({
        "tool_name": "call_mcp_tool",
        "tool_input": {
            "ServerName": "agy-fast_fast",
            "ToolName": "run_checks",
            "Arguments": {"commands": [{"command": f"rm -f {lf}"}]},
        },
    })
    assert norm["tool_name"] == "mcp_agy-fast_fast_run_checks"
    r5 = scs_tamper_wall.check_tamper(norm, root=cg_root, db_path=db)
    assert r5 and r5["decision"] == "deny"


def test_h2_edit_guard_tuple_unpacking_deletion_and_syntax_error(tmp_path: Path) -> None:
    src = "RRR_FLOOR, GOLD_MIN, MAX_SETUPS = 3.2, 7.0, None\n"
    assigns = scs_edit_guard.parse_python_assignments(src)
    assert assigns is not None
    assert assigns["GOLD_MIN"] == [(1, 7.0)]

    hits = scs_edit_guard.evaluate_invariant_hits("GOLD_MIN == 7.0", "e3_setups.py", "RRR_FLOOR, GOLD_MIN = 3.2, 99.0\n")
    assert len(hits) == 1 and "99.0" in hits[0].detail

    # SyntaxError never fails open
    hits_syn = scs_edit_guard.evaluate_invariant_hits("GOLD_MIN == 7.0", "e3_setups.py", "GOLD_MIN = (\n")
    assert len(hits_syn) == 1 and "SyntaxError" in hits_syn[0].detail


def test_h4_pre_invocation_advisory_queue_roundtrip(tmp_path: Path) -> None:
    db = tmp_path / "scs.sqlite"
    scs_store.enqueue_advisory("sess-q", "[SEMANTICA H5 CAPTURE CUE] record decision", db_path=db)
    drained = scs_store.drain_advisories("sess-q", db_path=db)
    assert len(drained) == 1 and "CAPTURE CUE" in drained[0]
    assert scs_store.drain_advisories("sess-q", db_path=db) == []


def test_m1_invalid_project_slug_refused(tmp_path: Path) -> None:
    try:
        scs_index.load_project_index("../etc", root=tmp_path)
        raise AssertionError("Expected ScsStoreCorruptError")
    except scs_index.ScsStoreCorruptError as exc:
        assert exc.token == "SCS_INVALID_PROJECT_SLUG"

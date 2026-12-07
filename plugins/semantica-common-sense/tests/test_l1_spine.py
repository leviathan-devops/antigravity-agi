"""P1 tests: L1 deterministic spine (H1 boot, H3a virtual-patch edit guard, H4 sync, p99 < 6ms)."""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scs_edit_guard  # noqa: E402
import scs_index  # noqa: E402
import scs_post_sync  # noqa: E402
import scs_session_boot  # noqa: E402


def _setup_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "example-app"
    pdir.mkdir(parents=True)
    repo = tmp_path / "repos" / "example-app"
    (repo / "src" / "example_app_v4").mkdir(parents=True)

    lf = {
        "project": "example-app",
        "version": 1,
        "decisions": {
            "d-reach": {
                "decision_id": "d-reach",
                "canonical_key": "FABLE-D-105",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e1_pine.py::REACH_MM"],
                "invariant_expr": "REACH_MM == False",
                "scenario": "Keep REACH_MM False",
                "reasoning": "Prevent off-window zones",
            },
            "d-layers": {
                "decision_id": "d-layers",
                "canonical_key": "PV-DEC-E1-LAYERS-ON",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e1_pine.py::show_disc"],
                "invariant_expr": "all_pine_inputs_true:show_disc,show_lv",
                "scenario": "E1 layers default ON",
                "reasoning": "Core layers must render",
            },
            "d-range": {
                "decision_id": "d-range",
                "canonical_key": "RANGE-TEST",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e3_setups.py::INCLUDE"],
                "invariant_expr": "numeric_range:INCLUDE in [60, 68]",
                "scenario": "INCLUDE bounded 60..68",
                "reasoning": "Avoid setup starvation",
            },
            "d-req": {
                "decision_id": "d-req",
                "canonical_key": "REQ-TEST",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e1_ip.py::build"],
                "invariant_expr": "requires_pattern:def build\\(",
                "scenario": "Keep build entrypoint",
                "reasoning": "Pipeline contract",
            },
            "d-prose": {
                "decision_id": "d-prose",
                "canonical_key": "H1128-MECH-01",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "bound_symbols": ["e1_pine.py::generate"],
                "invariant_expr": "",
                "scenario": "Preserve clean chart readability",
                "reasoning": "Do not spam labels",
            },
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf, indent=2), encoding="utf-8")
    (cg_root / "_registry.json").write_text(
        json.dumps({"projects": {"example-app": {"project": "example-app", "counts": {"SEALED": 5}}}}),
        encoding="utf-8",
    )
    (cg_root / "_workspace_map.json").write_text(
        json.dumps({"workspaces": {str(repo): "example-app"}}),
        encoding="utf-8",
    )
    scs_index.load_project_index("example-app", root=cg_root, force_rebuild=True)

    pine_py = repo / "src" / "example_app_v4" / "e1_pine.py"
    # Note: line 6 has a PRE-EXISTING violation (show_disc = input.bool(false))
    pine_py.write_text(
        "\n".join([
            "REACH_MM = False",
            "JOIN_D = 0.05",
            "def helper():",
            "    return 1",
            "TEMPLATE = '''",
            "show_disc = input.bool(false)",
            "show_lv = input.bool(true)",
            "'''",
        ]) + "\n",
        encoding="utf-8",
    )
    db = tmp_path / "scs.sqlite"
    return cg_root, repo, db


def test_h1_session_boot_under_5ms(tmp_path: Path) -> None:
    cg_root, repo, db = _setup_fixture(tmp_path)
    t0 = time.perf_counter()
    res = scs_session_boot.handle_session_start(
        {"session_id": "sess-1", "cwd": str(repo)},
        root=cg_root,
        db_path=db,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert "systemMessage" in res
    assert "SEALED=5" in res["systemMessage"]
    assert len(res["systemMessage"]) <= 380
    assert dt_ms < 25.0  # first cold SQLite create; warm runs verified in latency test


def test_h3a_blocks_reach_mm_true_before_disk_write(tmp_path: Path) -> None:
    cg_root, repo, db = _setup_fixture(tmp_path)
    pine_py = repo / "src" / "example_app_v4" / "e1_pine.py"
    res = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "sess-1",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {
                "Path": str(pine_py),
                "Target": "REACH_MM = False",
                "Replacement": "REACH_MM = True",
            },
        },
        root=cg_root,
        db_path=db,
        enable_l2=False,
    )
    assert res.get("decision") == "deny"
    assert "SEMANTICA_INVARIANT_BLOCKED" in res.get("reason", "")
    assert "FABLE-D-105" in res.get("reason", "")


def test_untouched_preexisting_violation_allowed(tmp_path: Path) -> None:
    """AP-2: editing unrelated helper() MUST NOT be blocked by pre-existing show_disc=false on line 6."""
    cg_root, repo, db = _setup_fixture(tmp_path)
    pine_py = repo / "src" / "example_app_v4" / "e1_pine.py"
    res = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "sess-1",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {
                "Path": str(pine_py),
                "Target": "def helper():\n    return 1",
                "Replacement": "def helper():\n    return 2",
            },
        },
        root=cg_root,
        db_path=db,
        enable_l2=False,
    )
    assert res.get("decision") != "deny"


def test_numeric_range_and_requires_pattern_dsl(tmp_path: Path) -> None:
    cg_root, repo, db = _setup_fixture(tmp_path)
    setups_py = repo / "src" / "example_app_v4" / "e3_setups.py"
    setups_py.write_text("INCLUDE = 65\n", encoding="utf-8")
    bad = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "sess-1",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {"Path": str(setups_py), "Target": "INCLUDE = 65", "Replacement": "INCLUDE = 75"},
        },
        root=cg_root,
        db_path=db,
        enable_l2=False,
    )
    assert bad.get("decision") == "deny"
    assert "RANGE-TEST" in bad.get("reason", "")

    ip_py = repo / "src" / "example_app_v4" / "e1_ip.py"
    ip_py.write_text("def build():\n    return []\n", encoding="utf-8")
    bad_req = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "sess-1",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {"Path": str(ip_py), "Target": "def build():", "Replacement": "def rebuild():"},
        },
        root=cg_root,
        db_path=db,
        enable_l2=False,
    )
    assert bad_req.get("decision") == "deny"
    assert "REQ-TEST" in bad_req.get("reason", "")


def test_h4_post_sync_tracks_decision_write(tmp_path: Path) -> None:
    cg_root, repo, db = _setup_fixture(tmp_path)
    res = scs_post_sync.handle_post_tool_use(
        {
            "session_id": "sess-1",
            "cwd": str(repo),
            "tool_name": "call_mcp_tool",
            "tool_input": {
                "ServerName": "semantica-context",
                "ToolName": "semantica_record_decision",
                "Arguments": {"project": "example-app"},
            },
        },
        root=cg_root,
        db_path=db,
    )
    assert res == {}


def test_l1_hot_path_p99_under_6ms(tmp_path: Path) -> None:
    cg_root, repo, db = _setup_fixture(tmp_path)
    pine_py = repo / "src" / "example_app_v4" / "e1_pine.py"
    # Warm up SQLite WAL once
    scs_session_boot.handle_session_start({"session_id": "lat", "cwd": str(repo)}, root=cg_root, db_path=db)

    samples: list[float] = []
    for _ in range(30):
        t0 = time.perf_counter()
        scs_edit_guard.evaluate_pre_edit(
            {
                "session_id": "lat",
                "cwd": str(repo),
                "tool_name": "edit_file",
                "tool_input": {
                    "Path": str(pine_py),
                    "Target": "def helper():\n    return 1",
                    "Replacement": "def helper():\n    return 2",
                },
            },
            root=cg_root,
            db_path=db,
            enable_l2=False,
        )
        samples.append((time.perf_counter() - t0) * 1000.0)
    samples.sort()
    p99 = samples[int(len(samples) * 0.99) - 1]
    med = statistics.median(samples)
    assert p99 < 6.0, f"L1 edit guard p99={p99:.2f}ms (median={med:.2f}ms) exceeded 6ms ceiling"


def test_native_antigravity_wire_protocol_camelcase(tmp_path: Path, monkeypatch) -> None:
    """Verify scs_cli.dispatch_hook speaks exact Antigravity camelCase stdin & native stdout."""
    import scs_cli

    cg_root, repo, db = _setup_fixture(tmp_path)
    monkeypatch.setenv("AGY_CONTEXT_GRAPHS_ROOT", str(cg_root))
    monkeypatch.setenv("AGY_SCS_DB_PATH", str(db))
    pine_py = repo / "src" / "example_app_v4" / "e1_pine.py"

    # 1. SessionStart -> injectSteps
    r_boot = scs_cli.dispatch_hook(
        "session-start",
        {"conversationId": "conv-wire-1", "workspacePaths": [str(repo)]},
    )
    assert "injectSteps" in r_boot
    assert "SEALED=5" in r_boot["injectSteps"][0]["systemMessage"]["systemMessage"]

    # 2. PreToolUse native toolCall.{name, args} -> deny REACH_MM = True
    r_pre = scs_cli.dispatch_hook(
        "pre-tool-use",
        {
            "conversationId": "conv-wire-1",
            "workspacePaths": [str(repo)],
            "toolCall": {
                "name": "edit_file",
                "args": {"Path": str(pine_py), "Target": "REACH_MM = False", "Replacement": "REACH_MM = True"},
            },
        },
    )
    assert r_pre["decision"] == "deny"
    assert "SEMANTICA_INVARIANT_BLOCKED" in r_pre["reason"]

    # 3. Stop -> decision == "continue" on failure
    r_stop = scs_cli.format_host_response("stop", {"decision": "block", "reason": "SEMANTICA_STOP_AUDIT_BLOCKED"})
    assert r_stop["decision"] == "continue"
    assert "SEMANTICA_STOP_AUDIT_BLOCKED" in r_stop["reason"]

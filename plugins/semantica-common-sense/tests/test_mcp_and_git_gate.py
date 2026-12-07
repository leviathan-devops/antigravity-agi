"""P3 tests: Live MCP verbs 28..31 round-trip + H6 Git Gate v2 (Graphify 1-hop caller expansion)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scs_git_gate  # noqa: E402
import scs_index  # noqa: E402

SEMANTICA_VENV_PY = Path("~/.local/share/semantica/venv/bin/python").expanduser()
SEMANTICA_MCP_SERVER = Path("~/.gemini/config/plugins/semantica-studio/mcp/server.py").expanduser()


def _mcp_rpc(requests: list[dict]) -> list[dict]:
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    proc = subprocess.run(
        [str(SEMANTICA_VENV_PY), str(SEMANTICA_MCP_SERVER)],
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"MCP server exited {proc.returncode}: {proc.stderr}"
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


def test_mcp_verbs_28_to_31_live_positive_controls() -> None:
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "semantica_detect_conflicts", "arguments": {"project": "example-app"}},
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "semantica_check_policy",
                "arguments": {"project": "example-app", "target_symbol": "e1_pine.py"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "semantica_state_at",
                "arguments": {"project": "example-app", "timestamp": "2026-12-02T00:00:00+00:00"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "semantica_drift_search",
                "arguments": {"project": "example-app", "query": "FORTRESS depletion reactions", "top_k": 5},
            },
        },
    ]
    resps = {r["id"]: r for r in _mcp_rpc(reqs)}

    tool_names = {t["name"] for t in resps[2]["result"]["tools"]}
    for expected in (
        "semantica_detect_conflicts",
        "semantica_check_policy",
        "semantica_state_at",
        "semantica_drift_search",
    ):
        assert expected in tool_names, f"Missing MCP tool: {expected}"
    assert len(tool_names) >= 31, f"Expected >= 31 MCP tools, got {len(tool_names)}"

    # Positive controls (Never Read Zero As An Answer!)
    r_conf = json.loads(resps[3]["result"]["content"][0]["text"])
    assert r_conf["ok"] is True
    assert r_conf["checked_decisions"] >= 516
    assert r_conf["checked_symbols"] > 50

    r_pol = json.loads(resps[4]["result"]["content"][0]["text"])
    assert r_pol["ok"] is True
    assert r_pol["applicable_w5_count"] > 0

    r_state = json.loads(resps[5]["result"]["content"][0]["text"])
    assert r_state["ok"] is True
    assert r_state["node_count"] >= 1004

    r_drift = json.loads(resps[6]["result"]["content"][0]["text"])
    assert r_drift["ok"] is True
    assert r_drift["hit_count"] > 0
    assert len(r_drift["facets"]) > 0


def test_h6_git_gate_blocks_staged_regression_and_expands_graphify_callers(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    pdir = cg_root / "example-app"
    pdir.mkdir(parents=True)
    code_root = tmp_path / "CODEBASE_GRAPHS"
    gdir = code_root / "example-app" / "working-src"
    gdir.mkdir(parents=True)

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@local"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)

    (repo / "helper.py").write_text("def calc():\n    return 1\n", encoding="utf-8")
    (repo / "e1_pine.py").write_text("REACH_MM = True\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, stdout=subprocess.DEVNULL)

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
                "reasoning": "Hard invariant",
            }
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf, indent=2), encoding="utf-8")
    scs_index.load_project_index("example-app", root=cg_root, force_rebuild=True)

    # Plant Graphify edge: e1_pine.py calls helper.py
    graph = {
        "nodes": [
            {"id": "n_pine", "source_file": "e1_pine.py"},
            {"id": "n_help", "source_file": "helper.py"},
        ],
        "links": [{"source": "n_pine", "target": "n_help", "relation": "calls"}],
    }
    (gdir / "graph.json").write_text(json.dumps(graph, indent=2), encoding="utf-8")

    # Stage ONLY helper.py -> Graphify 1-hop expands caller e1_pine.py and catches REACH_MM=True!
    (repo / "helper.py").write_text("def calc():\n    return 2\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "helper.py"], check=True)

    rc, out = scs_git_gate.run_git_gate(
        project="example-app",
        repo=repo,
        staged=True,
        root=cg_root,
        code_graphs_root=code_root,
    )
    assert rc == 2
    assert out["error"] == "SEMANTICA_REGRESSION_BLOCKED"
    assert "e1_pine.py" in out["graphify_expanded_callers"]
    assert any(v["via_graphify_caller"] is True for v in out["violations"])

    # Missing graph.json emits loud SCS_GRAPHIFY_CALLERS_STALE while still blocking direct violation
    (repo / "e1_pine.py").write_text("REACH_MM = True\n# touched\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "e1_pine.py"], check=True)
    rc2, out2 = scs_git_gate.run_git_gate(
        project="example-app",
        repo=repo,
        staged=True,
        root=cg_root,
        code_graphs_root=tmp_path / "MISSING_CODE_ROOT",
    )
    assert rc2 == 2
    assert any("SCS_GRAPHIFY_CALLERS_STALE" in n for n in out2["notices"])

    # Fixing REACH_MM = False makes gate exit 0
    (repo / "e1_pine.py").write_text("REACH_MM = False\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "e1_pine.py"], check=True)
    rc3, out3 = scs_git_gate.run_git_gate(
        project="example-app",
        repo=repo,
        staged=True,
        root=cg_root,
        code_graphs_root=code_root,
    )
    assert rc3 == 0 and out3["ok"] is True

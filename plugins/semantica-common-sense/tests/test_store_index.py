"""P0 tests: L0 SQLite WAL store, atomic _invariants_index freshness, and corrupt store refusal."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scs_index  # noqa: E402
import scs_store  # noqa: E402


def _seed_project(root: Path, slug: str = "demo-proj") -> Path:
    pdir = root / slug
    pdir.mkdir(parents=True, exist_ok=True)
    lf = {
        "project": slug,
        "version": 1,
        "decisions": {
            "d-mech-1": {
                "decision_id": "d-mech-1",
                "canonical_key": "FABLE-D-105",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "category": "pine",
                "bound_symbols": ["e1_pine.py::REACH_MM"],
                "invariant_expr": "REACH_MM == False",
                "scenario": "Keep REACH_MM False",
                "reasoning": "Prevents off-window boxes",
            },
            "d-prose-1": {
                "decision_id": "d-prose-1",
                "canonical_key": "H1128-MECH-01",
                "lifecycle": "SEALED",
                "weight_tier": "W5",
                "category": "mechanics",
                "bound_symbols": ["e2_chain.py::reaction_counter"],
                "invariant_expr": "",
                "scenario": "3.0 strong reactions deplete a zone",
                "reasoning": "Never treat 4+ reactions as FORTRESS hold",
            },
            "d-prov-1": {
                "decision_id": "d-prov-1",
                "canonical_key": "PROV-1",
                "lifecycle": "PROVISIONAL",
                "weight_tier": "W4",
                "creator_session": "sess-A",
                "bound_symbols": ["example-project.py::daily_anchor"],
                "invariant_expr": "",
                "scenario": "Reslice e3_setups on daily anchor",
                "reasoning": "Avoid stale setups",
            },
        },
    }
    (pdir / "lifecycle_state.json").write_text(json.dumps(lf, indent=2), encoding="utf-8")
    reg = {"projects": {slug: {"project": slug, "counts": {"SEALED": 2, "PROVISIONAL": 1, "OVERRIDDEN": 0}}}}
    (root / "_registry.json").write_text(json.dumps(reg, indent=2), encoding="utf-8")
    return pdir


def test_store_wal_and_cache_cap(tmp_path: Path) -> None:
    db = tmp_path / "scs.sqlite"
    row_id = scs_store.log_hook_event(
        session_id="s1",
        project="demo",
        hook_id="H1_SESSION_BOOT",
        verdict="allow",
        token="SCS_BOOT_OK",
        latency_ms=1.2,
        detail={"ok": True},
        db_path=db,
    )
    assert row_id >= 1
    scs_store.set_cached_judge("k1", {"answers": {"q": {"noul": 0.9}}}, db_path=db)
    assert scs_store.get_cached_judge("k1", db_path=db) == {"answers": {"q": {"noul": 0.9}}}
    assert scs_store.get_cached_judge("k1", ttl_sec=-1.0, db_path=db) is None

    # Verify <= 500 cap enforcement
    for i in range(515):
        scs_store.set_cached_judge(f"cap-{i}", {"n": i}, db_path=db)
    conn = scs_store.connect(db)
    cnt = conn.execute("SELECT COUNT(*) FROM judge_cache").fetchone()[0]
    conn.close()
    assert cnt <= scs_store.JUDGE_CACHE_MAX_ROWS


def test_index_build_freshness_and_rebuild(tmp_path: Path) -> None:
    pdir = _seed_project(tmp_path)
    idx = scs_index.load_project_index("demo-proj", root=tmp_path)
    assert idx.rebuilt is True
    assert idx.sealed_total == 2
    assert idx.provisional_total == 1
    assert len(idx.mechanical_invariants) == 1
    assert "e2_chain.py" in idx.w5_prose_by_file

    # Second load hits cached index without rebuild
    idx2 = scs_index.load_project_index("demo-proj", root=tmp_path)
    assert idx2.rebuilt is False

    # Touch lifecycle_state.json forward -> forces automatic freshness rebuild
    lf_path = pdir / "lifecycle_state.json"
    future = time.time() + 10.0
    os.utime(lf_path, (future, future))
    idx3 = scs_index.load_project_index("demo-proj", root=tmp_path)
    assert idx3.rebuilt is True


def test_corrupt_store_refuses_loudly(tmp_path: Path) -> None:
    pdir = tmp_path / "broken-proj"
    pdir.mkdir(parents=True)
    (pdir / "lifecycle_state.json").write_text("{not valid json", encoding="utf-8")
    with pytest.raises(scs_index.ScsStoreCorruptError) as ei:
        scs_index.load_project_index("broken-proj", root=tmp_path)
    assert ei.value.token == "SCS_STORE_CORRUPT"


def test_live_example_app_vision_index_sealed_516() -> None:
    live_root = Path(os.environ.get("AGY_CONTEXT_GRAPHS_ROOT", os.path.expanduser("~/.antigravity-agi/data/context-graphs")))
    if not (live_root / "example-app" / "lifecycle_state.json").is_file():
        pytest.skip("live example-app graph absent")
    t0 = time.perf_counter()
    idx = scs_index.load_project_index("example-app", root=live_root)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert idx.sealed_total >= 516
    # Live example-app formally OVERRODE 5 legacy mechanical invariants on 2026-12-03 (3->18 overridden, 11 active)
    assert len(idx.mechanical_invariants) >= 10
    assert len(idx.w5_prose_by_file) >= 10
    # Warm cached read must be well under 5ms
    t1 = time.perf_counter()
    idx_warm = scs_index.load_project_index("example-app", root=live_root)
    warm_ms = (time.perf_counter() - t1) * 1000.0
    assert idx_warm.rebuilt is False
    assert warm_ms < 5.0, f"warm index load took {warm_ms:.2f}ms (cold={dt_ms:.2f}ms)"


def test_failure_postmortem_graphs_never_auto_bound(tmp_path: Path) -> None:
    """Negative failure-chain graphs (`<project>-failures` or graph_role='failure_postmortem')
    must never pollute or override authoritative workspace project resolution."""
    _seed_project(tmp_path, "demo-proj")
    _seed_project(tmp_path, "demo-proj-failures")
    # Also seed an explicit graph_role='failure_postmortem' project without suffix
    _seed_project(tmp_path, "custom-neg")
    reg_path = tmp_path / "_registry.json"
    reg = {
        "projects": {
            "demo-proj": {
                "project": "demo-proj",
                "graph_role": "authoritative",
                "linked_failure_graph": "demo-proj-failures",
                "counts": {"SEALED": 2, "PROVISIONAL": 1, "OVERRIDDEN": 0},
            },
            "demo-proj-failures": {
                "project": "demo-proj-failures",
                "graph_role": "failure_postmortem",
                "parent_project": "demo-proj",
                "counts": {"SEALED": 2, "PROVISIONAL": 1, "OVERRIDDEN": 0},
            },
            "custom-neg": {
                "project": "custom-neg",
                "graph_role": "failure_postmortem",
                "parent_project": "demo-proj",
                "counts": {"SEALED": 1, "PROVISIONAL": 0, "OVERRIDDEN": 0},
            },
        }
    }
    reg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    assert scs_index.is_failure_postmortem_graph("demo-proj-failures") is True
    assert scs_index.is_failure_postmortem_graph("custom-neg", reg["projects"]["custom-neg"]) is True
    assert scs_index.is_failure_postmortem_graph("demo-proj", reg["projects"]["demo-proj"]) is False

    # Explicit request for failure graph returns None (never auto-bound as authoritative rules)
    assert scs_index.resolve_project(explicit_project="demo-proj-failures", root=tmp_path) is None
    assert scs_index.resolve_project(explicit_project="custom-neg", root=tmp_path) is None
    # Workspace path under demo-proj resolves strictly to authoritative demo-proj
    assert scs_index.resolve_project(cwd="/tmp/Workspace/demo-proj", root=tmp_path) == "demo-proj"
    # Even if ONLY a failure graph exists, resolve_project returns None
    only_fail = tmp_path / "only_fail"
    _seed_project(only_fail, "solo-failures")
    assert scs_index.resolve_project(cwd="/tmp/Workspace/solo-failures", root=only_fail) is None

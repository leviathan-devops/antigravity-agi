#!/usr/bin/env python3
"""test_canvas_app_firewall.py — Mechanical Verification Battery for scs_canvas_app_firewall (AP-PB1..AP-PB7)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_cli
import scs_index
import scs_canvas_app_firewall
import scs_store
import scs_systemone_bridge


def _seed_dual_graphs(tmp_path: Path) -> Path:
    cg = tmp_path / "CONTEXT_GRAPHS"
    auth = cg / "example-app"
    fail = cg / "example-app-failures"
    auth.mkdir(parents=True)
    fail.mkdir(parents=True)
    (cg / "_registry.json").write_text(
        json.dumps(
            {
                "projects": {
                    "example-app": {"project": "example-app", "graph_role": "authoritative"},
                    "example-app-failures": {"project": "example-app-failures", "graph_role": "failure_postmortem"},
                }
            }
        ),
        encoding="utf-8",
    )
    (auth / "lifecycle_state.json").write_text(
        json.dumps(
            {
                "decisions": {
                    "23dacc71": {
                        "canonical_key": "FABLE-D-105",
                        "lifecycle": "SEALED",
                        "weight_tier": "W5",
                        "category": "e1_zones",
                        "bound_symbols": ["e1_pine.py::show_lsz_reach"],
                        "invariant_expr": "REACH_MM == False",
                        "scenario": "Default show_lsz_reach must be False",
                        "reasoning": "Prevents off-window LSZ sprawl across weekly DXY chart.",
                    },
                    "9ce7170f": {
                        "canonical_key": "FABLE-LES-03",
                        "lifecycle": "SEALED",
                        "weight_tier": "W5",
                        "category": "pine_runtime",
                        "bound_symbols": ["canvas-app::barsLoaded"],
                        "invariant_expr": "barsLoaded >= 2000",
                        "scenario": "400-bar default starves HTF E1/E2 series",
                        "reasoning": "Always load full fixture bars >= 2000.",
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    (fail / "lifecycle_state.json").write_text(
        json.dumps(
            {
                "decisions": {
                    "7748bcfe": {
                        "canonical_key": "ZOOM_THEATER_REJECTED",
                        "lifecycle": "SEALED",
                        "weight_tier": "W5",
                        "category": "failure_firewall",
                        "bound_symbols": ["agy-bridge.js::captureVelaChart"],
                        "invariant_expr": "visibleRangeDays <= 18 and geometrySpanRatio >= 0.45",
                        "scenario": "5-month squish screenshot passed off as zoomed",
                        "reasoning": "Reject captures with >18d range or <45% geometry span.",
                    },
                    "68191a00": {
                        "canonical_key": "canvas_app_PER_INSTANCE_TUPLE_AND_SESSION_TAB_TRUTH",
                        "lifecycle": "SEALED",
                        "weight_tier": "W5",
                        "category": "failure_firewall",
                        "bound_symbols": ["main.mjs::UPSTREAM"],
                        "invariant_expr": "sessionTabOpenForConversation == True",
                        "scenario": "Claiming canvas_app2 visible when not mounted in session sidebar",
                        "reasoning": "Each CanvasApp instance needs disjoint ports and verified session tab.",
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    return cg


class _FakeBridge:
    def __init__(self, prob: float = 0.91, status: str = "OK", abstained: bool = False):
        self.prob = prob
        self.status = status
        self.abstained = abstained
        self.calls = 0

    build_h8b_bypass_question = staticmethod(scs_systemone_bridge.build_h8b_bypass_question)
    build_h8b_isolation_question = staticmethod(scs_systemone_bridge.build_h8b_isolation_question)
    build_h9b_zoom_sizing_question = staticmethod(scs_systemone_bridge.build_h9b_zoom_sizing_question)
    build_h10b_stop_proof_question = staticmethod(scs_systemone_bridge.build_h10b_stop_proof_question)

    def systemone_batch(self, state_text: str, questions: dict[str, Any], **kwargs: Any):
        self.calls += 1
        if self.status != "OK":
            ans = {
                q: scs_systemone_bridge.JudgeAnswer(q, "UNAVAILABLE", -1.0, 1.0, True, "unclassified", {}, False)
                for q in questions
            }
            return ans, self.status
        ans = {
            q: scs_systemone_bridge.JudgeAnswer(
                q,
                "ABSTAINED" if self.abstained else "OK",
                -1.0 if self.abstained else self.prob,
                0.6 if self.abstained else 0.05,
                self.abstained,
                "flag",
                {},
                False,
            )
            for q in questions
        }
        return ans, "OK"


def test_ap_pb1_non_canvas_app_zero_overhead(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """AP-PB1: Non-CanvasApp tools bypass scs_canvas_app_firewall in <2ms with 0 HTTP calls."""
    t0 = time.perf_counter()
    payload = scs_cli.normalize_hook_payload(
        {"conversationId": "s1", "toolCall": {"name": "read_file", "args": {"Path": "/tmp/a.py"}}}
    )
    assert scs_canvas_app_firewall.is_canvas_app_tool(payload) is False
    assert (time.perf_counter() - t0) * 1000.0 < 2.0


def test_ap_pb2_corrupt_failures_refused(tmp_path: Path) -> None:
    """AP-PB2: Corrupt example-app-failures JSON denies loudly with SCS_STORE_CORRUPT."""
    cg = _seed_dual_graphs(tmp_path)
    (cg / "example-app-failures" / "lifecycle_state.json").write_text("{corrupt", encoding="utf-8")
    db = tmp_path / "scs.sqlite"
    res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s1", "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin", "tool_input": {"verb": "status"}},
        root=cg,
        db_path=db,
    )
    assert res.get("decision") == "deny"
    assert "SCS_STORE_CORRUPT" in str(res.get("reason"))


def test_ap_pb3_failure_graph_never_binds_resolve_project(tmp_path: Path) -> None:
    """AP-PB3: Dual-graph CanvasApp compilation never leaks *-failures into resolve_project()."""
    cg = _seed_dual_graphs(tmp_path)
    pidx = scs_index.load_canvas_app_firewall_index("example-app", root=cg)
    assert len(pidx.auth_pine_w5) == 2
    assert len(pidx.failure_firewalls) == 2
    assert scs_index.resolve_project(explicit_project="example-app-failures", root=cg) is None


def test_ap_pb4_single_urlopen_site_invariant() -> None:
    """AP-PB4: Exactly ONE urlopen() call site across all scripts/scs_*.py."""
    hits = 0
    for f in SCRIPTS_DIR.glob("scs_*.py"):
        hits += f.read_text(encoding="utf-8").count("urlopen(")
    assert hits == 1


def test_ap_pb5_unarmed_high_prob_warns_only(tmp_path: Path) -> None:
    """AP-PB5: Unarmed H8b gate with p=0.95 emits advisory warning, NEVER false deny; armed gate denies."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    unarmed_cal = tmp_path / "unarmed_cal.json"
    unarmed_cal.write_text(
        json.dumps(
            {
                "gates": {
                    "H8B_canvas_app_BYPASS": {"actThreshold": 0.82, "flagThreshold": 0.58, "armed": False},
                    "H8B_canvas_app_ISOLATION": {"actThreshold": 0.82, "flagThreshold": 0.58, "armed": False},
                }
            }
        ),
        encoding="utf-8",
    )
    fake = _FakeBridge(prob=0.95)
    res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s1",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "eval", "instance": "canvas_app1", "expression": "1+1"},
        },
        root=cg,
        db_path=db,
        cal_path=unarmed_cal,
        bridge=fake,
    )
    assert fake.calls == 1
    assert res.get("decision") != "deny"
    assert "H8B_canvas_app_BYPASS_UNARMED_HIGH" in str(res.get("systemMessage"))

    armed_cal = tmp_path / "armed_cal.json"
    armed_cal.write_text(
        json.dumps(
            {
                "gates": {
                    "H8B_canvas_app_BYPASS": {"actThreshold": 0.62, "flagThreshold": 0.45, "armed": True},
                    "H8B_canvas_app_ISOLATION": {"actThreshold": 0.55, "flagThreshold": 0.45, "armed": True},
                }
            }
        ),
        encoding="utf-8",
    )
    res_armed = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s1",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "eval", "instance": "canvas_app1", "expression": "1+1"},
        },
        root=cg,
        db_path=db,
        cal_path=armed_cal,
        bridge=fake,
    )
    assert res_armed.get("decision") == "deny"
    assert "H8B_canvas_app_BYPASS_BLOCKED" in str(res_armed.get("reason"))


def test_ap_pb6_protobuf_wire_shape_and_lazy_unwrap() -> None:
    """AP-PB6: Lazy call_mcp_tool unwraps to canvas_app_plugin; PostToolUse returns ONLY decision=allow."""
    norm = scs_cli.normalize_hook_payload(
        {
            "conversationId": "conv-9",
            "toolCall": {
                "name": "call_mcp_tool",
                "args": {
                    "ServerName": "canvas_app_canvas_app",
                    "ToolName": "canvas_app_plugin",
                    "Arguments": {"verb": "shot", "instance": "canvas_app2"},
                },
            },
        }
    )
    assert norm["tool_name"] == "mcp_canvas_app_canvas_app_canvas_app_plugin"
    assert norm["tool_input"]["instance"] == "canvas_app2"
    wire_post = scs_cli.format_host_response("post-tool-use", {"systemMessage": "fix zoom"})
    assert list(wire_post.keys()) == ["decision"]
    assert wire_post["decision"] == "allow"


def test_zoom_squish_wal_stop_lockout_and_self_heal(tmp_path: Path) -> None:
    """AC-2/AC-3/AC-4: 8% zoom squish -> WAL violation -> PreInvocation nudge -> Stop continue -> zoomed self-heal -> allow."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    fake = _FakeBridge(prob=0.10)

    # 1. Bad multi-month squish shot triggers H9a violation
    bad_post = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-zoom",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/w6_zoomed.png"},
            "tool_response": {
                "ok": True,
                "width": 1200,
                "height": 800,
                "visibleRangeDays": 138.4,
                "geometrySpanRatio": 0.08,
                "zoomWarning": "MULTI_MONTH_RANGE",
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        root=cg,
        db_path=db,
        bridge=fake,
    )
    assert "SCS_canvas_app_ZOOM_THEATER_REJECTED" in str(bad_post.get("systemMessage"))
    assert len(scs_store.list_open_canvas_app_violations("s-zoom", db_path=db)) == 1

    # 2. PreToolUse now blocks another naive `_zoomed` shot until range is framed
    pre_deny = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-zoom",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/retry_zoomed.png"},
        },
        root=cg,
        db_path=db,
        bridge=fake,
    )
    assert pre_deny.get("decision") == "deny"
    assert "SCS_canvas_app_PRE_ZOOM_REQUIRED" in str(pre_deny.get("reason"))

    # 3. Stop H10 blocks exit while violation is unresolved
    stop1 = scs_canvas_app_firewall.check_canvas_app_stop("s-zoom", root=cg, db_path=db, bridge=fake)
    assert stop1 is not None and stop1.get("decision") == "block"
    assert "SCS_canvas_app_STOP_UNHEALED" in str(stop1.get("reason"))

    # 4. Self-heal with crisp 11.92d / 0.84 geometry span resolves ledger -> Stop allows!
    good_post = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-zoom",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/w6_clean.png"},
            "tool_response": {
                "ok": True,
                "width": 1440,
                "height": 900,
                "visibleRangeDays": 11.92,
                "geometrySpanRatio": 0.84,
                "zoomWarning": None,
                "focusModeActive": True,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        root=cg,
        db_path=db,
        bridge=fake,
    )
    assert not good_post.get("systemMessage")
    assert scs_store.list_open_canvas_app_violations("s-zoom", db_path=db) == []
    stop_ok = scs_canvas_app_firewall.check_canvas_app_stop("s-zoom", root=cg, db_path=db, bridge=fake)
    assert stop_ok is None


def test_h8a_reach_mm_and_dead_systemone_stop_fail_closed(tmp_path: Path) -> None:
    """FABLE-D-105 blocks REACH_MM=True; dead :8090 fails closed on Stop H10b."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-reach",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {
                "verb": "load",
                "instance": "canvas_app1",
                "code": 'indicator("example-project VISION DXY")\nshow_lsz_reach = input.bool(true, "Reach")',
            },
        },
        root=cg,
        db_path=db,
    )
    assert res.get("decision") == "deny"
    assert "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED" in str(res.get("reason"))

    scs_store.upsert_canvas_app_state("s-dead", "canvas_app1", {"last_verb": "shot", "stage1_verified": 1}, db_path=db)
    dead_bridge = _FakeBridge(status="SCS_SYSTEMONE_UNAVAILABLE")
    stop_dead = scs_canvas_app_firewall.check_canvas_app_stop("s-dead", root=cg, db_path=db, bridge=dead_bridge)
    assert stop_dead is not None and stop_dead.get("decision") == "block"
    assert "SCS_canvas_app_JUDGE_UNAVAILABLE" in str(stop_dead.get("reason"))

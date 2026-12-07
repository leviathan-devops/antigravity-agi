#!/usr/bin/env python3
"""Seed realistic-scale isolated dual Brain-4 graphs (52 example-app + 12 example-app-failures = 64 decisions)
inside container $HOME or temp Track A dirs — NEVER touches host Workspace.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def seed(cg_root: Path, *, with_provisional: bool = False) -> None:
    auth = cg_root / "example-app"
    fail = cg_root / "example-app-failures"
    auth.mkdir(parents=True, exist_ok=True)
    fail.mkdir(parents=True, exist_ok=True)

    (cg_root / "_registry.json").write_text(
        json.dumps(
            {
                "projects": {
                    "example-app": {"project": "example-app", "graph_role": "authoritative"},
                    "example-app-failures": {"project": "example-app-failures", "graph_role": "failure_postmortem"},
                }
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (cg_root / "_workspace_map.json").write_text(
        json.dumps({"workspaces": {"/workspace": "example-app"}}, indent=2) + "\n",
        encoding="utf-8",
    )

    auth_decs: dict[str, dict] = {
        "23dacc71": {
            "canonical_key": "FABLE-D-105",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "e1_zones",
            "bound_symbols": ["e1_pine.py::show_lsz_reach", "example_app_zone_calc.py::REACH_MM"],
            "invariant_expr": "REACH_MM == False",
            "scenario": "Default show_lsz_reach / REACH_MM must be False on weekly example-project indicators",
            "reasoning": "Prevents off-window LSZ sprawl across weekly DXY charts.",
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
        "348dee8d": {
            "canonical_key": "FABLE-LES-04",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "pine_runtime",
            "bound_symbols": ["canvas-app::load"],
            "invariant_expr": "legacy_v1 == False",
            "scenario": "Never load locked legacy V1 scripts into active V4 CanvasApp",
            "reasoning": "Prevents accidental comparison against retired V1 logic.",
        },
        "4b9fa102": {
            "canonical_key": "FABLE-LES-06",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "pine_runtime",
            "bound_symbols": ["main.mjs::UPSTREAM"],
            "invariant_expr": "disjoint_ports == True",
            "scenario": "Shared pine-station/vil-rail ports trigger PINE_STATION_SLOW timeouts",
            "reasoning": "Each CanvasApp instance must bind isolated control/station/rail/room ports.",
        },
        "09908832": {
            "canonical_key": "FABLE-L-03",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "visual_verification",
            "bound_symbols": ["e1_pine.py::render"],
            "invariant_expr": "live_ide_verified == True",
            "scenario": "Always render freshly compiled example-project V4 Pine in live CanvasApp IDE",
            "reasoning": "Headless chart proxies and stale .pine outputs hide real rendering bugs.",
        },
        "d-dep-h1128": {
            "canonical_key": "H1128-MECH-01",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "e2_shapes",
            "bound_symbols": ["e2_chain.py::branch"],
            "invariant_expr": "",
            "scenario": "3.0 strong reactions deplete a zone into TP-TARGET only; NEVER treat 4+ reactions as a FORTRESS entry hold",
            "reasoning": "Only fresh zones hold; 3+ strong hits mean depletion and must never return HOLD or FORTRESS.",
        },
    }
    # Add 47 realistic example-project W5/W4 rules so graph scale exercises IDF ranking & index compilation realistically
    for i in range(1, 48):
        tier = "W5" if i <= 25 else "W4"
        auth_decs[f"pv-auth-{i:03d}"] = {
            "canonical_key": f"PV-RULE-{i:03d}",
            "lifecycle": "SEALED",
            "weight_tier": tier,
            "category": "e1_zones" if i % 3 == 0 else ("e2_shapes" if i % 3 == 1 else "e3_setups"),
            "bound_symbols": [f"src/example_app_v4/mod_{i % 6}.py::rule_{i}"],
            "invariant_expr": "",
            "scenario": f"example-project Vision authoritative rule #{i} governing zone/shape confluence and weekly pine framing",
            "reasoning": f"Sealed domain decision #{i} preserving exact Fable V3 structural parity.",
        }

    fail_decs: dict[str, dict] = {
        "7748bcfe": {
            "canonical_key": "ZOOM_THEATER_REJECTED",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "failure_firewall",
            "bound_symbols": ["agy-bridge.js::captureVelaChart"],
            "invariant_expr": "visibleRangeDays <= 18 and geometrySpanRatio >= 0.45",
            "scenario": "5-month 8% geometry squish screenshot passed off as zoomed",
            "reasoning": "Reject captures with >18d range or <45% geometry span.",
        },
        "0f0c8d52": {
            "canonical_key": "canvas_app_VISIBLE_ON_EXIT",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "failure_firewall",
            "bound_symbols": ["agy-bridge.js::getLiveState"],
            "invariant_expr": "shell_loaded == True and drawings > 0",
            "scenario": "Blank CanvasApp or canvas workaround while shell unmounted",
            "reasoning": "Never fake visual verification via canvas dump workarounds.",
        },
        "68191a00": {
            "canonical_key": "canvas_app_PER_INSTANCE_TUPLE_AND_SESSION_TAB_TRUTH",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "failure_firewall",
            "bound_symbols": ["main.mjs::UPSTREAM"],
            "invariant_expr": "sessionTabOpenForConversation == True",
            "scenario": "Claiming canvas_app2 visible when not mounted in session sidebar",
            "reasoning": "Every CanvasApp instance needs disjoint ports and verified session tab.",
        },
        "dfa96f01": {
            "canonical_key": "CODE_BEFORE_MANIFEST_AND_DESKTOP_OWNERSHIP",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "failure_firewall",
            "bound_symbols": ["server.mjs::assertSidecarCodeClean"],
            "invariant_expr": "node_check_before_manifest == True",
            "scenario": "Editing sidecar.json before finishing main.mjs wiped live canvas_app1",
            "reasoning": "Always syntax-check sidecar JS before mutating sidecar manifests.",
        },
        "e3ad0d85": {
            "canonical_key": "STARVATION_THEATER_REJECTED",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "failure_firewall",
            "bound_symbols": ["e3_setups.py::score"],
            "invariant_expr": "throughput_unstarved == True",
            "scenario": "High win rate on starved setup count marketed as superiority",
            "reasoning": "Benchmark total Net R and setups/week alongside WR.",
        },
        "463a198b": {
            "canonical_key": "SURFACE_SEGREGATION_AND_MODEL_TRUTH",
            "lifecycle": "SEALED",
            "weight_tier": "W5",
            "category": "failure_firewall",
            "bound_symbols": ["agy-bridge.js::activeTab"],
            "invariant_expr": "target_surface == 'session'",
            "scenario": "Driving hidden main slot instead of session Aux Sidebar",
            "reasoning": "Always verify session surface ownership.",
        },
    }
    for j in range(1, 7):
        fail_decs[f"pv-fail-chain-{j:02d}"] = {
            "canonical_key": f"CHAIN_{j}_INCIDENT_SYMPTOM",
            "lifecycle": "SEALED",
            "weight_tier": "W4",
            "category": "failure_symptom",
            "bound_symbols": ["canvas-app::runtime"],
            "invariant_expr": "",
            "scenario": f"Historical failure chain #{j} symptom record",
            "reasoning": f"Linked upstream failure evidence for chain #{j}.",
        }

    if with_provisional:
        auth_decs["pb-prov-001"] = {
            "decision_id": "pb-prov-001",
            "canonical_key": "PB-CALIBRATED-ZOOM-BOUNDS",
            "lifecycle": "PROVISIONAL",
            "weight_tier": "W4",
            "category": "pine_runtime",
            "bound_symbols": [],
            "invariant_expr": "MAX_WEEKLY_RANGE_DAYS == 18.0",
            "scenario": "Pin CanvasApp weekly zoom range ceiling at 18.0 days (W-1 + W0 13d + 5d margin) in scs_canvas_app_firewall.py",
            "reasoning": "Derived from example-project W6 incident 7748bcfe where 138.4d multi-month squish hid all weekly zone labels; 18.0d preserves W-1 + W0 context while blocking multi-month collapse.",
            "outcome": "Pinned MAX_WEEKLY_RANGE_DAYS = 18.0 and MIN_GEOMETRY_SPAN_RATIO = 0.45 in scs_canvas_app_firewall.py:37-38.",
            "evidence_refs": [
                "/sandbox/home/.gemini/config/plugins/semantica-common-sense/scripts/scs_canvas_app_firewall.py:37"
            ],
            "updated_at": "2026-12-01T00:00:00Z",
        }

    (auth / "lifecycle_state.json").write_text(json.dumps({"decisions": auth_decs}, indent=2) + "\n", encoding="utf-8")
    (fail / "lifecycle_state.json").write_text(json.dumps({"decisions": fail_decs}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    with_prov = "--with-provisional" in sys.argv
    pos_args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = Path(pos_args[0]) if pos_args else Path(
        os.environ.get("AGY_CONTEXT_GRAPHS_ROOT", str(Path.home() / "Workspace" / "Workspace" / "CONTEXT_GRAPHS"))
    )
    seed(root, with_provisional=with_prov)
    print(f"SEEDED_DUAL_GRAPHS:{root}:auth={53 if with_prov else 52}:fail=12")

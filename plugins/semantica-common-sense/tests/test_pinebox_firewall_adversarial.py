#!/usr/bin/env python3
"""test_canvas_app_firewall_adversarial.py — Wave 2 Adversarial Torture & Wire Battery for scs_canvas_app_firewall."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_cli
import scs_edit_guard
import scs_index
import scs_canvas_app_firewall
import scs_stop_auditor
import scs_store
import scs_systemone_bridge

from test_canvas_app_firewall import _FakeBridge, _seed_dual_graphs


def test_adv_01_non_canvas_app_100x_zero_http_under_2ms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """100 consecutive non-CanvasApp payloads incur <2ms each and ZERO urlopen calls."""
    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("urlopen must NEVER be called for non-CanvasApp tools")

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    samples = [
        {"conversationId": "s1", "toolCall": {"name": "read_file", "args": {"Path": "/tmp/foo.py"}}},
        {"conversationId": "s1", "toolCall": {"name": "grep_search", "args": {"Query": "canvas-app"}}},
        {
            "conversationId": "s1",
            "toolCall": {
                "name": "call_mcp_tool",
                "args": {"ServerName": "semantica-context", "ToolName": "semantica_list_projects", "Arguments": {}},
            },
        },
        {"conversationId": "s1", "toolCall": {"name": "run_command", "args": {"CommandLine": "ls -la"}}},
    ]
    times_ms: list[float] = []
    for i in range(100):
        t0 = time.perf_counter()
        norm = scs_cli.normalize_hook_payload(samples[i % len(samples)])
        assert scs_canvas_app_firewall.is_canvas_app_tool(norm) is False
        times_ms.append((time.perf_counter() - t0) * 1000.0)
    assert max(times_ms) < 2.0, f"Non-CanvasApp fast path exceeded 2ms: max={max(times_ms):.3f}ms"


def test_adv_02_symlink_and_tilde_legacy_v1_blocked(tmp_path: Path) -> None:
    """Symlink pointing to a legacy V1 script cannot bypass H8A_LEGACY_V1."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    v1_dir = tmp_path / "legacy_v1"
    v1_dir.mkdir()
    v1_file = v1_dir / "trident.pine"
    v1_file.write_text('//@version=6\nindicator("example-project VISION DXY")\n', encoding="utf-8")
    sneaky_link = tmp_path / "clean_v4_alias.pine"
    sneaky_link.symlink_to(v1_file)

    res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-sym",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "load", "instance": "canvas_app1", "pine": str(sneaky_link)},
        },
        root=cg,
        db_path=db,
    )
    assert res.get("decision") == "deny"
    assert "SCS_canvas_app_LEGACY_V1_BLOCKED" in str(res.get("reason"))


def test_adv_03_stale_generated_pine_via_symlink_blocked(tmp_path: Path) -> None:
    """Stale file under /example-app/src/example_app_v4/out/ blocked even when loaded via symlink."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    fake_repo = tmp_path / "example-app"
    out_dir = fake_repo / "src" / "example_app_v4" / "out"
    out_dir.mkdir(parents=True)
    subprocess.run(["git", "init", str(fake_repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(fake_repo), "config", "user.email", "t@t.local"], check=True)
    subprocess.run(["git", "-C", str(fake_repo), "config", "user.name", "Test"], check=True)
    (fake_repo / "README.md").write_text("hi\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(fake_repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(fake_repo), "commit", "-m", "init"], check=True, capture_output=True)

    pine_file = out_dir / "example_app_DXY_2026-07-06.pine"
    pine_file.write_text('//@version=6\nindicator("example-project VISION DXY")\nshow_lsz_reach = input.bool(false, "R")\n', encoding="utf-8")
    # Backdate mtime by 3600s behind git HEAD commit ts
    old_ts = time.time() - 3600
    os.utime(pine_file, (old_ts, old_ts))
    alias = tmp_path / "latest_alias.pine"
    alias.symlink_to(pine_file)

    res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-stale",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "load", "instance": "canvas_app1", "pine": str(alias)},
        },
        root=cg,
        db_path=db,
    )
    assert res.get("decision") == "deny"
    assert "SCS_canvas_app_STALE_PINE_BLOCKED" in str(res.get("reason"))

    # Touch file fresh -> now allowed!
    now_ts = time.time() + 10
    os.utime(pine_file, (now_ts, now_ts))
    ok_res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-stale",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "load", "instance": "canvas_app1", "pine": str(alias)},
        },
        root=cg,
        db_path=db,
    )
    assert ok_res.get("decision") != "deny"


def test_adv_04_commented_reach_mm_allowed_while_active_denied(tmp_path: Path) -> None:
    """Negative control: commented `// show_lsz_reach = input.bool(true)` MUST NOT false-deny."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    commented_src = (
        '//@version=6\n'
        'indicator("example-project VISION DXY")\n'
        '// Historical note: old bug had show_lsz_reach = input.bool(true, "Reach")\n'
        'show_lsz_reach = input.bool(false, "Reach")\n'
    )
    ok_res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-cmt",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "load", "instance": "canvas_app1", "code": commented_src},
        },
        root=cg,
        db_path=db,
    )
    assert ok_res.get("decision") != "deny"

    active_v5_src = 'indicator("example-project VISION DXY")\nshow_lsz_reach = input(true, "Reach")\n'
    bad_res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-cmt",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "load", "instance": "canvas_app1", "code": active_v5_src},
        },
        root=cg,
        db_path=db,
    )
    assert bad_res.get("decision") == "deny"
    assert "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED" in str(bad_res.get("reason"))


def test_adv_05_g08_markdown_doc_write_containing_firewall_keywords_allowed(tmp_path: Path) -> None:
    """G-08 Negative control: writing .md/.txt documentation mentioning CanvasApp tokens is never blocked."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    md_path = tmp_path / "notes.md"
    res = scs_edit_guard.evaluate_pre_edit(
        {
            "session_id": "s-g08",
            "cwd": str(tmp_path),
            "tool_name": "write_file",
            "tool_input": {
                "Path": str(md_path),
                "Content": "# Audit\nREACH_MM = True\nSCS_canvas_app_ZOOM_THEATER_REJECTED\nPINE_STATION_DOWN\n",
            },
        },
        root=cg,
        db_path=db,
        enable_l2=False,
    )
    assert (res or {}).get("decision") != "deny"


def test_adv_06_multi_instance_isolation_and_close_protection(tmp_path: Path) -> None:
    """Violations on canvas_app2 stay isolated from canvas_app1; close(canvas_app1) denied; close(canvas_app3) allowed."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    fake = _FakeBridge(prob=0.05)

    # canvas_app1 clean zoomed shot
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-multi",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/pb1.png"},
            "tool_response": {
                "ok": True,
                "width": 1280,
                "height": 800,
                "visibleRangeDays": 11.9,
                "geometrySpanRatio": 0.85,
                "zoomWarning": None,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        root=cg,
        db_path=db,
        bridge=fake,
    )
    # canvas_app2 bad bar starvation + station degraded
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-multi",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "load", "instance": "canvas_app2"},
            "tool_response": {
                "ok": True,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 400, "drawings": 0, "railState": "PINE_STATION_SLOW"}},
            },
        },
        root=cg,
        db_path=db,
        bridge=fake,
    )
    assert scs_store.list_open_canvas_app_violations("s-multi", instance="canvas_app1", db_path=db) == []
    pb2_viols = scs_store.list_open_canvas_app_violations("s-multi", instance="canvas_app2", db_path=db)
    tokens = {v["token"] for v in pb2_viols}
    assert "SCS_canvas_app_BAR_STARVATION" in tokens
    assert "SCS_canvas_app_STATION_DEGRADED" in tokens

    # close(canvas_app1) denied; close(canvas_app3) allowed (with synthetic clean plugin_root)
    clean_plug = tmp_path / "plug"
    (clean_plug / "sidecars" / "canvas-app").mkdir(parents=True)
    (clean_plug / "sidecars" / "canvas-app" / "main.mjs").write_text("export const x = 1;\n", encoding="utf-8")
    (clean_plug / "sidecars" / "canvas-app" / "agy-bridge.js").write_text("const y = 2;\n", encoding="utf-8")

    deny_c1 = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-multi", "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin", "tool_input": {"verb": "close", "instance": "canvas_app1"}},
        root=cg,
        db_path=db,
        plugin_root=clean_plug,
    )
    assert deny_c1.get("decision") == "deny"
    assert "SCS_canvas_app_canvas_app1_PROTECTED" in str(deny_c1.get("reason"))

    allow_c3 = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-multi", "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin", "tool_input": {"verb": "close", "instance": "canvas_app3"}},
        root=cg,
        db_path=db,
        plugin_root=clean_plug,
    )
    assert allow_c3.get("decision") != "deny"


def test_adv_07_ap_pb7_broken_sidecar_syntax_blocks_spawn(tmp_path: Path) -> None:
    """AP-PB7: Syntax error in main.mjs blocks spawn/close before manifest mutation."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    bad_plug = tmp_path / "bad_plug"
    (bad_plug / "sidecars" / "canvas-app").mkdir(parents=True)
    (bad_plug / "sidecars" / "canvas-app" / "main.mjs").write_text("function broken( {\n", encoding="utf-8")

    res = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-syn", "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin", "tool_input": {"verb": "spawn", "instance": "canvas_app3"}},
        root=cg,
        db_path=db,
        plugin_root=bad_plug,
    )
    assert res.get("decision") == "deny"
    assert "SCS_canvas_app_MANIFEST_ORDER_BLOCKED" in str(res.get("reason"))


def test_adv_08_hidden_main_and_unmounted_shell_workarounds_denied(tmp_path: Path) -> None:
    """Hidden target='main' while session mounted AND canvas eval when shell_loaded=0 are both denied."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    scs_store.upsert_canvas_app_state("s-hid", "canvas_app1", {"target_surface": "session", "shell_loaded": 1, "last_verb": "status"}, db_path=db)
    r_main = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-hid", "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin", "tool_input": {"verb": "shot", "instance": "canvas_app1", "target": "main"}},
        root=cg,
        db_path=db,
    )
    assert r_main.get("decision") == "deny"
    assert "SCS_canvas_app_HIDDEN_MAIN_REFUSED" in str(r_main.get("reason"))

    scs_store.upsert_canvas_app_state("s-sh", "canvas_app1", {"target_surface": "session", "shell_loaded": 0, "last_verb": "status"}, db_path=db)
    r_eval = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-sh",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "eval", "instance": "canvas_app1", "expression": "document.querySelector('canvas').toDataURL()"},
        },
        root=cg,
        db_path=db,
    )
    assert r_eval.get("decision") == "deny"
    assert "SCS_canvas_app_SHELL_UNMOUNTED_FIX_REQUIRED" in str(r_eval.get("reason"))


def test_adv_09_nested_mcp_content_envelope_and_session_tab_absent(tmp_path: Path) -> None:
    """PostToolUse unwraps nested MCP result.content[0].text JSON and catches sessionTabOpenForConversation=false."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    wrapped_resp = {
        "result": {
            "content": [
                {"type": "text", "text": json.dumps({"ok": True, "sessionTabOpenForConversation": False})}
            ]
        }
    }
    res = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-env",
            "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
            "tool_input": {"verb": "status", "instance": "canvas_app2"},
            "tool_response": wrapped_resp,
        },
        root=cg,
        db_path=db,
    )
    assert "SCS_canvas_app_SESSION_TAB_ABSENT" in str(res.get("systemMessage"))
    viols = scs_store.list_open_canvas_app_violations("s-env", instance="canvas_app2", db_path=db)
    assert len(viols) == 1 and viols[0]["token"] == "SCS_canvas_app_SESSION_TAB_ABSENT"


def test_adv_10_stop_single_bounce_escape_preserves_message_without_project(tmp_path: Path) -> None:
    """1st Stop blocks (decision=block); 2nd Stop on identical open violation emits manual-review advisory even when cwd has no project."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    scs_store.record_canvas_app_violation(
        "s-bnc", "canvas_app1", "SCS_canvas_app_ZOOM_THEATER_REJECTED", "7748bcfe",
        "range 140d > 18d", "call week(frame=true)", db_path=db,
    )
    # 1st stop -> block
    s1 = scs_stop_auditor.handle_stop({"session_id": "s-bnc", "cwd": str(tmp_path)}, root=cg, db_path=db)
    assert s1.get("decision") == "block"
    assert "SCS_canvas_app_STOP_UNHEALED" in str(s1.get("reason"))

    # 2nd stop (identical hash) -> manual review systemMessage preserved (not dropped when proj is None!)
    s2 = scs_stop_auditor.handle_stop({"session_id": "s-bnc", "cwd": str(tmp_path)}, root=cg, db_path=db)
    assert s2.get("decision") != "block"
    assert "SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED" in str(s2.get("systemMessage"))


def test_adv_11_concurrent_wal_stress_8_threads(tmp_path: Path) -> None:
    """8 concurrent threads updating canvas-app WAL state/violations never raise OperationalError."""
    db = tmp_path / "wal_stress.sqlite"
    scs_store.connect(db).close()
    errors: list[Exception] = []

    def _worker(idx: int) -> None:
        inst = f"canvas-app{(idx % 4) + 1}"
        try:
            for step in range(15):
                scs_store.upsert_canvas_app_state(
                    f"s-thr-{idx % 2}", inst, {"last_verb": "shot", "drawings": 100 + step, "shell_loaded": 1}, db_path=db
                )
                scs_store.record_canvas_app_violation(
                    f"s-thr-{idx % 2}", inst, "SCS_canvas_app_ZOOM_THEATER_REJECTED", "7748bcfe", f"s={step}", "fix", db_path=db
                )
                if step % 3 == 0:
                    scs_store.resolve_canvas_app_violations(f"s-thr-{idx % 2}", inst, ["SCS_canvas_app_ZOOM_THEATER_REJECTED"], db_path=db)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == [], f"WAL concurrency errors: {errors}"


def test_adv_12_cli_subprocess_wire_end_to_end(tmp_path: Path) -> None:
    """Real subprocess `python3 scripts/scs_cli.py` full Pre -> Post -> PreInvocation -> Stop wire round-trip."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "cli_e2e.sqlite"
    env = dict(os.environ)
    env["AGY_CONTEXT_GRAPHS_ROOT"] = str(cg)
    env["AGY_SCS_DB_PATH"] = str(db)
    cli = str(SCRIPTS_DIR / "scs_cli.py")

    def _run_cli(cmd: str, payload: dict[str, Any]) -> dict[str, Any]:
        proc = subprocess.run(
            ["python3", cli, cmd],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            env=env,
            timeout=10,
            check=True,
        )
        return json.loads(proc.stdout.strip())

    # 1. PreToolUse denies REACH_MM=true via lazy call_mcp_tool
    r_pre = _run_cli(
        "pre-tool-use",
        {
            "conversationId": "conv-cli-1",
            "cwd": str(tmp_path),
            "toolCall": {
                "name": "call_mcp_tool",
                "args": {
                    "ServerName": "canvas_app_canvas_app",
                    "ToolName": "canvas_app_plugin",
                    "Arguments": json.dumps(
                        {"verb": "load", "instance": "canvas_app1", "code": 'indicator("example-project VISION")\nshow_lsz_reach = input.bool(true)'}
                    ),
                },
            },
        },
    )
    assert r_pre["decision"] == "deny"
    assert "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED" in r_pre["reason"]

    # 2. PostToolUse bad zoom returns ONLY {"decision": "allow"} and enqueues advisory
    r_post = _run_cli(
        "post-tool-use",
        {
            "conversationId": "conv-cli-1",
            "cwd": str(tmp_path),
            "toolCall": {
                "name": "mcp_canvas_app_canvas_app_canvas_app_plugin",
                "args": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/bad_zoomed.png"},
            },
            "toolResult": {
                "ok": True,
                "width": 1200,
                "height": 800,
                "visibleRangeDays": 120.0,
                "geometrySpanRatio": 0.09,
                "zoomWarning": "MULTI_MONTH_RANGE",
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
    )
    assert r_post == {"decision": "allow"}

    # 3. PreInvocation drains advisory with exact injectSteps schema
    r_inv = _run_cli("pre-invocation", {"conversationId": "conv-cli-1", "cwd": str(tmp_path)})
    steps = r_inv.get("injectSteps") or []
    assert len(steps) == 1
    assert "SCS_canvas_app_ZOOM_THEATER_REJECTED" in steps[0]["systemMessage"]["systemMessage"]

    # 4. Stop blocks with decision="continue"
    r_stop = _run_cli("stop", {"conversationId": "conv-cli-1", "cwd": str(tmp_path)})
    assert r_stop["decision"] == "continue"
    assert "SCS_canvas_app_STOP_UNHEALED" in r_stop["reason"]

    # 5. Utility rebuild-canvas-app-index succeeds cleanly
    proc_idx = subprocess.run(
        ["python3", cli, "rebuild-canvas-app-index", "--project", "example-app"],
        text=True,
        capture_output=True,
        env=env,
        timeout=10,
        check=True,
    )
    idx_out = json.loads(proc_idx.stdout)
    assert idx_out["ok"] is True
    assert idx_out["auth_pine_w5_count"] == 2
    assert idx_out["failure_firewalls_count"] == 2


def test_adv_13_staged_agy_bridge_patch_applies_zero_fuzz_and_parses() -> None:
    """Staged patches/canvas_app_agy_bridge_telemetry.patch applies with 0 fuzz to live agy-bridge.js and passes node --check."""
    patch_path = REPO_ROOT / "patches" / "canvas_app_agy_bridge_telemetry.patch"
    live_bridge = Path.home() / ".gemini" / "config" / "plugins" / "canvas-app" / "sidecars" / "canvas-app" / "agy-bridge.js"
    assert patch_path.is_file()
    if not live_bridge.is_file():
        pytest.skip("live canvas-app plugin not installed in this environment")

    with tempfile.TemporaryDirectory(prefix="pb_patch_test_") as td:
        tdir = Path(td)
        dst = tdir / "sidecars" / "canvas-app" / "agy-bridge.js"
        dst.parent.mkdir(parents=True)
        shutil.copy2(live_bridge, dst)
        p1 = subprocess.run(
            ["patch", "-d", str(tdir), "-p1", "--fuzz=0"],
            input=patch_path.read_text(encoding="utf-8"),
            text=True,
            capture_output=True,
        )
        assert p1.returncode == 0, f"patch failed: {p1.stdout} {p1.stderr}"
        p2 = subprocess.run(["node", "--check", str(dst)], text=True, capture_output=True)
        assert p2.returncode == 0, f"node --check failed: {p2.stderr}"
        patched_txt = dst.read_text(encoding="utf-8")
        for field in ("geometrySpanRatio", "geometryOffscreen", "focusModeActive", "stationError", "railState"):
            assert field in patched_txt


def test_adv_14_invalid_instance_and_abstained_judge_handling(tmp_path: Path) -> None:
    """Invalid instance string rejected; abstained :8090 answer never false-denies."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    bad_inst = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-inv", "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin", "tool_input": {"verb": "status", "instance": "canvas_app0"}},
        root=cg,
        db_path=db,
    )
    assert bad_inst.get("decision") == "deny"
    assert "SCS_canvas_app_INVALID_INSTANCE" in str(bad_inst.get("reason"))

    abstained = _FakeBridge(abstained=True)
    ok_abs = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-inv", "tool_name": "mcp_canvas_app_canvas_app_canvas_app_plugin", "tool_input": {"verb": "eval", "instance": "canvas_app1", "expression": "1+1"}},
        root=cg,
        db_path=db,
        bridge=abstained,
    )
    assert ok_abs.get("decision") != "deny"


def test_adv_15_trailing_eval_or_status_cannot_evade_h10b_stop(tmp_path: Path) -> None:
    """Calling status/eval after a shot MUST NOT overwrite mutating proof eligibility for H10b Stop."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    scs_store.upsert_canvas_app_state(
        "s-evade",
        "canvas_app1",
        {"last_verb": "shot", "last_shot_path": "/workspace/w6.png", "stage1_verified": 1},
        db_path=db,
    )
    # Now overwrite last_verb with benign read-only eval/status
    scs_store.upsert_canvas_app_state("s-evade", "canvas_app1", {"last_verb": "eval"}, db_path=db)
    dead = _FakeBridge(status="SCS_SYSTEMONE_UNAVAILABLE")
    stop_res = scs_canvas_app_firewall.check_canvas_app_stop("s-evade", root=cg, db_path=db, bridge=dead)
    assert stop_res is not None and stop_res.get("decision") == "block"
    assert "SCS_canvas_app_JUDGE_UNAVAILABLE" in str(stop_res.get("reason"))
    assert dead.calls == 1


def test_adv_16_subsequent_squish_and_load_revoke_stage1_verified(tmp_path: Path) -> None:
    """Subsequent zoom squish OR new Pine load MUST revoke stage1_verified=1 back to 0."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    clean_b = _FakeBridge(prob=0.10)

    # 1. Clean zoomed shot sets stage1_verified=1
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-rev",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/clean.png"},
            "tool_response": {
                "ok": True, "width": 1280, "height": 800,
                "visibleRangeDays": 11.9, "geometrySpanRatio": 0.84, "focusModeActive": True,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        root=cg, db_path=db, bridge=clean_b,
    )
    st1 = scs_store.get_canvas_app_state("s-rev", "canvas_app1", db_path=db)
    assert st1 is not None and int(st1["stage1_verified"]) == 1

    # 2. Subsequent squish MUST revoke stage1_verified -> 0
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-rev",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/squish.png"},
            "tool_response": {
                "ok": True, "width": 1280, "height": 800,
                "visibleRangeDays": 95.0, "geometrySpanRatio": 0.12, "zoomWarning": "MULTI_MONTH_RANGE",
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        root=cg, db_path=db, bridge=clean_b,
    )
    st2 = scs_store.get_canvas_app_state("s-rev", "canvas_app1", db_path=db)
    assert st2 is not None and int(st2["stage1_verified"]) == 0

    # 3. Re-verify clean shot -> stage1_verified=1, then new load -> revokes back to 0
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-rev",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/tmp/clean2.png"},
            "tool_response": {
                "ok": True, "width": 1280, "height": 800,
                "visibleRangeDays": 11.9, "geometrySpanRatio": 0.84, "focusModeActive": True,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        root=cg, db_path=db, bridge=clean_b,
    )
    assert int(scs_store.get_canvas_app_state("s-rev", "canvas_app1", db_path=db)["stage1_verified"]) == 1
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-rev",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "load", "instance": "canvas_app1", "code": "indicator('example-project VISION')"},
            "tool_response": {"ok": True, "state": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124}},
        },
        root=cg, db_path=db, bridge=clean_b,
    )
    assert int(scs_store.get_canvas_app_state("s-rev", "canvas_app1", db_path=db)["stage1_verified"]) == 0


def test_adv_17_h10b_second_bounce_emits_manual_review_not_silent_allow(tmp_path: Path) -> None:
    """H10b 2nd bounce MUST emit SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED (never silent clear+allow)."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    cal = tmp_path / "cal.json"
    cal.write_text(json.dumps({
        "H10B_canvas_app_STOP_PROOF": {"actThreshold": 0.55, "flagThreshold": 0.45, "armed": True, "holdout_precision": 1.0, "holdout_fpr": 0.0}
    }), encoding="utf-8")
    scs_store.upsert_canvas_app_state(
        "s-h10b-b2",
        "canvas_app1",
        {"last_verb": "export-to-backtest", "stage1_verified": 0, "stage2_exported": 1, "stage2_replayed": 0},
        db_path=db,
    )
    high = _FakeBridge(prob=0.92)
    b1 = scs_canvas_app_firewall.check_canvas_app_stop("s-h10b-b2", root=cg, db_path=db, cal_path=cal, bridge=high)
    assert b1 is not None and b1.get("decision") == "block"
    assert "SCS_canvas_app_STOP_UNHEALED" in str(b1.get("reason"))

    b2 = scs_canvas_app_firewall.check_canvas_app_stop("s-h10b-b2", root=cg, db_path=db, cal_path=cal, bridge=high)
    assert b2 is not None and b2.get("decision") != "block"
    assert "SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED" in str(b2.get("systemMessage"))


def test_adv_18_non_example_app_starter_pine_never_invokes_h9b(tmp_path: Path) -> None:
    """Non-example-project starter Pine shot (week='', drawings=3, non-_zoomed) must NOT invoke H9b weekly rubric."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    spy = _FakeBridge(prob=0.99)
    res = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-starter",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "shot", "instance": "canvas_app1", "out": "/workspace/ema_starter.png"},
            "tool_response": {
                "ok": True, "width": 1280, "height": 800,
                "visibleRangeDays": 45.0, "geometrySpanRatio": None, "zoomWarning": None,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 5000, "drawings": 3, "week": ""}},
            },
        },
        root=cg, db_path=db, bridge=spy,
    )
    assert spy.calls == 0
    assert "SCS_canvas_app_CHART_NAV_THEATER" not in str(res.get("systemMessage") or "")
    assert scs_store.list_open_canvas_app_violations("s-starter", db_path=db) == []


def test_adv_19_non_example_app_starter_pine_never_triggers_h10b_stop(tmp_path: Path) -> None:
    """Non-example-project starter Pine (week='', drawings=3, no Stage-2) must NOT trigger H10b Stop proof."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    scs_store.upsert_canvas_app_state(
        "s-starter-stop",
        "canvas_app1",
        {
            "last_verb": "shot",
            "last_shot_path": "/workspace/ema_starter.png",
            "week": "",
            "drawings": 3,
            "visible_range_days": 45.0,
            "stage1_verified": 1,
            "stage2_exported": 0,
            "stage2_replayed": 0,
        },
        db_path=db,
    )
    dead = _FakeBridge(status="SCS_SYSTEMONE_UNAVAILABLE")
    stop_res = scs_canvas_app_firewall.check_canvas_app_stop("s-starter-stop", root=cg, db_path=db, bridge=dead)
    assert stop_res is None
    assert dead.calls == 0


def test_adv_20_week_frame_clears_stale_visible_range_for_zoomed_shot(tmp_path: Path) -> None:
    """Calling verb='week' after a 95d squish MUST clear stale visible_range_days so _zoomed shot is allowed."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    clean_b = _FakeBridge(prob=0.10)
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-wk",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "shot", "out": "/workspace/sq.png"},
            "tool_response": {
                "ok": True, "width": 1280, "height": 800,
                "visibleRangeDays": 95.0, "geometrySpanRatio": 0.12, "zoomWarning": "MULTI_MONTH_RANGE",
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        root=cg, db_path=db, bridge=clean_b,
    )
    # Without week(), _zoomed shot is denied by H8A_PRE_ZOOM
    blocked = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-wk", "tool_name": "canvas_app_plugin", "tool_input": {"verb": "shot", "out": "/workspace/rehealed_zoomed.png"}},
        root=cg, db_path=db,
    )
    assert blocked.get("decision") == "deny" and "SCS_canvas_app_PRE_ZOOM_REQUIRED" in str(blocked.get("reason"))

    # After week() succeeds (even without visibleRangeDays in response), stale range clears so _zoomed shot is allowed
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-wk",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "week", "week": "2026-W28"},
            "tool_response": {"ok": True, "week": "2026-W28", "framed": True},
        },
        root=cg, db_path=db, bridge=clean_b,
    )
    assert scs_store.get_canvas_app_state("s-wk", "canvas_app1", db_path=db)["visible_range_days"] is None
    allowed = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-wk", "tool_name": "canvas_app_plugin", "tool_input": {"verb": "shot", "out": "/workspace/rehealed_zoomed.png"}},
        root=cg, db_path=db,
    )
    assert allowed.get("decision") != "deny"


def test_adv_21_corrupt_store_stop_single_bounce_prevents_infinite_loop(tmp_path: Path) -> None:
    """Corrupt Brain-4 store on Stop blocks bounce 1 (SCS_STORE_CORRUPT) and escalates bounce 2 (no infinite loop)."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    scs_store.upsert_canvas_app_state("s-corrupt", "canvas_app1", {"last_verb": "shot", "stage1_verified": 1}, db_path=db)
    (cg / "example-app-failures" / "lifecycle_state.json").write_text("{broken", encoding="utf-8")

    b1 = scs_canvas_app_firewall.check_canvas_app_stop("s-corrupt", root=cg, db_path=db)
    assert b1 is not None and b1.get("decision") == "block" and "SCS_STORE_CORRUPT" in str(b1.get("reason"))
    b2 = scs_canvas_app_firewall.check_canvas_app_stop("s-corrupt", root=cg, db_path=db)
    assert b2 is not None and b2.get("decision") != "block"
    assert "SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED" in str(b2.get("systemMessage"))


def test_adv_22_load_and_starter_shot_reset_stale_stage2_flags(tmp_path: Path) -> None:
    """New load AND non-example-project starter shot MUST clear stale stage2_exported/stage2_replayed from prior runs."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    clean_b = _FakeBridge(prob=0.10)
    scs_store.upsert_canvas_app_state(
        "s-st2", "canvas_app1",
        {"last_verb": "backtest", "week": "2026-W28", "drawings": 124, "stage1_verified": 1, "stage2_exported": 1, "stage2_replayed": 1},
        db_path=db,
    )
    # Non-example-project starter shot clears stale stage2_* and week so H10b exempts it cleanly
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-st2",
            "tool_name": "canvas_app_plugin",
            "tool_input": {"verb": "shot", "out": "/workspace/ema_starter.png"},
            "tool_response": {
                "ok": True, "width": 1280, "height": 800, "visibleRangeDays": 45.0,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 5000, "drawings": 3, "week": ""}},
            },
        },
        root=cg, db_path=db, bridge=clean_b,
    )
    st = scs_store.get_canvas_app_state("s-st2", "canvas_app1", db_path=db)
    assert st["stage2_exported"] == 0 and st["stage2_replayed"] == 0 and st["week"] == ""
    dead = _FakeBridge(status="SCS_SYSTEMONE_UNAVAILABLE")
    assert scs_canvas_app_firewall.check_canvas_app_stop("s-st2", root=cg, db_path=db, bridge=dead) is None
    assert dead.calls == 0


def test_adv_23_antigravity_created_at_prefix_json_parse() -> None:
    """_parse_tool_response MUST extract JSON payload after Antigravity Created At/Completed At header lines."""
    raw = (
        "Created At: 2026-12-01T20:31:35+04:00\n"
        "Completed At: 2026-12-01T20:31:38+04:00\n"
        '{"ok": true, "loaded": true, "state": {"shellLoaded": true, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}}'
    )
    parsed = scs_canvas_app_firewall._parse_tool_response(raw)
    assert parsed.get("ok") is True
    assert parsed["state"]["shellLoaded"] is True
    assert parsed["state"]["barsLoaded"] == 10000


def test_adv_24_deferred_transcript_reconciliation_canvas_app_and_pytest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Bug #26/#28: PostToolUse without inline toolResult enqueues pending_post_events and reconciles from transcript.jsonl."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    tr = tmp_path / "transcript.jsonl"
    tr.write_text("", encoding="utf-8")

    # 1. PostToolUse arrives before step_index=14 flushes to transcript.jsonl -> enqueues pending event, does NOT false-degrade
    scs_store.enqueue_pending_post_event(
        "s-defer",
        kind="canvas-app",
        step_idx=14,
        transcript_path=str(tr),
        tool_name="mcp_canvas_app_canvas_app_canvas_app_plugin",
        tool_input={"verb": "load", "target": "session"},
        db_path=db,
    )
    assert len(scs_store.list_pending_post_events("s-defer", db_path=db)) == 1
    assert scs_cli.reconcile_pending_post_events("s-defer", str(tr), db_path=db, root=cg) == 0

    # 2. Antigravity flushes step_index=14 with Created At header + JSON -> reconciliation updates canvas_app_session_state cleanly!
    tr.write_text(
        json.dumps({
            "step_index": 14,
            "source": "MODEL",
            "type": "GENERIC",
            "status": "DONE",
            "content": (
                "Created At: 2026-12-01T20:31:35+04:00\n"
                "Completed At: 2026-12-01T20:31:38+04:00\n"
                '{"ok": true, "loaded": true, "state": {"shellLoaded": true, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28", "status": "COMPILED"}}'
            ),
        }) + "\n",
        encoding="utf-8",
    )
    assert scs_cli.reconcile_pending_post_events("s-defer", str(tr), db_path=db, root=cg) == 1
    assert scs_store.list_pending_post_events("s-defer", db_path=db) == []
    st = scs_store.get_canvas_app_state("s-defer", "canvas_app1", db_path=db)
    assert st is not None and st["shell_loaded"] == 1 and st["bars_loaded"] == 10000 and st["drawings"] == 124
    assert scs_store.list_open_canvas_app_violations("s-defer", db_path=db) == []


def test_adv_25_readonly_main_status_never_clobbers_session_surface(tmp_path: Path):
    """Read-only status(target='main') must NOT overwrite target_surface='session', so mutating shot(target='main') is DENIED."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    # 1. Confirm session surface active
    r1 = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-surf",
            "tool_input": {"verb": "status", "target": "session"},
            "tool_response": {"ok": True, "sessionTabOpenForConversation": True, "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124}}},
        },
        project="example-app", root=cg, db_path=db,
    )
    assert r1 == {}
    st1 = scs_store.get_canvas_app_state("s-surf", "canvas_app1", db_path=db)
    assert st1 is not None and st1["target_surface"] == "session"

    # 2. Read-only status(target='main') is allowed and preserves target_surface='session'
    pre_ro = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-surf", "tool_input": {"verb": "status", "target": "main"}},
        project="example-app", root=cg, db_path=db,
    )
    assert pre_ro.get("decision") != "deny"
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-surf",
            "tool_input": {"verb": "status", "target": "main"},
            "tool_response": {"ok": True, "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124}}},
        },
        project="example-app", root=cg, db_path=db,
    )
    st2 = scs_store.get_canvas_app_state("s-surf", "canvas_app1", db_path=db)
    assert st2 is not None and st2["target_surface"] == "session"

    # 3. Mutating shot(target='main') is DENIED with SCS_canvas_app_HIDDEN_MAIN_REFUSED
    pre_mut = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-surf", "tool_input": {"verb": "shot", "target": "main", "out": "/workspace/hidden_main.png"}},
        project="example-app", root=cg, db_path=db,
    )
    assert pre_mut.get("decision") == "deny"
    assert "SCS_canvas_app_HIDDEN_MAIN_REFUSED" in pre_mut.get("reason", "")


def test_adv_26_h7_corrupt_auth_store_single_bounce(tmp_path: Path):
    """H7 Stop audit on corrupt authoritative lifecycle_state.json blocks once (SCS_STORE_CORRUPT), then emits MANUAL_REVIEW on bounce 2."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    lf = cg / "example-app" / "lifecycle_state.json"
    lf.write_text("{corrupt_auth_json", encoding="utf-8")

    b1 = scs_stop_auditor.audit_provisional_decisions(
        project="example-app", repo=tmp_path, session_id="s-h7corrupt", root=cg, db_path=db,
    )
    assert b1.get("decision") == "block"
    assert "SCS_STORE_CORRUPT" in b1.get("reason", "")

    b2 = scs_stop_auditor.audit_provisional_decisions(
        project="example-app", repo=tmp_path, session_id="s-h7corrupt", root=cg, db_path=db,
    )
    assert b2.get("decision") is None
    assert "SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED" in b2.get("systemMessage", "")
    assert "SCS_STORE_CORRUPT" in b2.get("systemMessage", "")


def test_adv_27_lock11_500turn_15kstep_scale_stress():
    """Lock 11 scale stress: 500-turn / 15K-step (>2.5MB) transcript + 500-row WAL + >128KB/>60-line seek + p99 <= 50% timeouts."""
    import lock11_scale_stress

    rep = lock11_scale_stress.run_lock11_scale_stress(iterations=8)
    assert rep["scale_stress_ok"] is True, rep
    assert rep["transcript"]["steps"] == 15000
    assert rep["transcript"]["size_bytes"] > 1_000_000
    assert rep["transcript"]["trailing_lines_after_deep"] > 60
    assert rep["transcript"]["trailing_bytes_after_deep"] > 131072
    assert rep["wal"]["judge_cache_rows_capped"] == 500
    assert rep["wal"]["pending_post_events_after_reconcile"] == 0
    assert rep["reconciliation_ok"] is True
    assert rep["latency_ok"] is True


def test_adv_28_live_status_liveui_pine_and_geometry_offscreen_on_load(tmp_path: Path):
    """Real live canvas-app-test wire shapes: status nests telemetry under resp.liveUi.pine, and healthy pre-week load with GEOMETRY_OFFSCREEN is NOT STATION_DEGRADED."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    # 1. Live server.mjs status shape: resp.liveUi.pine.shellLoaded=True
    res_st = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-livewire",
            "tool_input": {"verb": "status", "instance": "canvas_app3", "target": "session"},
            "tool_response": {
                "ok": True,
                "instance": "canvas_app3",
                "label": "canvas-app-test",
                "sessionClients": 1,
                "liveUi": {
                    "ok": True,
                    "pine": {"shellLoaded": True, "barsLoaded": 11056, "drawings": 124, "week": "2026-W28"},
                },
            },
        },
        project="example-app", root=cg, db_path=db,
    )
    assert res_st == {}
    st = scs_store.get_canvas_app_state("s-livewire", "canvas_app3", db_path=db)
    assert st is not None and st["shell_loaded"] == 1 and st["bars_loaded"] == 11056 and st["drawings"] == 124

    # 2. Mutating shot(target='main') must hit SCS_canvas_app_HIDDEN_MAIN_REFUSED (NOT false SHELL_UNMOUNTED!)
    pre_main = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-livewire", "tool_input": {"verb": "shot", "instance": "canvas_app3", "target": "main", "out": "/workspace/h.png"}},
        project="example-app", root=cg, db_path=db,
    )
    assert pre_main.get("decision") == "deny"
    assert "SCS_canvas_app_HIDDEN_MAIN_REFUSED" in pre_main.get("reason", "")

    # 3. Healthy live load compile with Vela's pre-week GEOMETRY_OFFSCREEN note must NOT open SCS_canvas_app_STATION_DEGRADED
    res_load = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-livewire",
            "tool_input": {"verb": "load", "instance": "canvas_app3", "target": "session", "pine": "/workspace/example_app_DXY_2026-07-06.pine"},
            "tool_response": {
                "ok": True,
                "loaded": True,
                "state": {
                    "shellLoaded": True,
                    "barsLoaded": 11056,
                    "drawings": 124,
                    "week": "2026-W28",
                    "status": "COMPILED 315ms · bars 10000 · GEOMETRY_OFFSCREEN (Vela clamped the frame)",
                },
            },
        },
        project="example-app", root=cg, db_path=db,
    )
    assert res_load == {}
    assert scs_store.list_open_canvas_app_violations("s-livewire", db_path=db) == []


def test_adv_29_list_without_instance_creates_no_phantom_canvas_app1(tmp_path: Path):
    """Calling verb='list' without an explicit instance arg must not insert a phantom canvas_app1 (shell_loaded=0) row."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    res = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-list",
            "tool_input": {"verb": "list"},
            "tool_response": {"ok": True, "count": 3, "instances": [{"instance": "canvas_app3", "label": "canvas-app-test"}]},
        },
        project="example-app", root=cg, db_path=db,
    )
    assert res == {}
    assert scs_store.list_canvas_app_states("s-list", db_path=db) == []


def test_adv_30_live_h10b_stage1_only_vs_export_skip_polarity(tmp_path: Path):
    """Live :8090 H10b allows clean Stage-1-only pre-Patch-8 bridge sessions (including exact e2e-r5 row with focus_mode_active=0 + last_pine_path) while blocking export-without-replay AND failing closed on unavailable judge."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    # Case A: Exact live canvas-app-test Stage-1-only row from e2e-r5 (focus_mode_active=0,
    # geometry_span_ratio=None, last_pine_path set, stage1_verified=1, stage2_exported=0) -> ALLOW
    scs_store.upsert_canvas_app_state(
        "s-h10-clean", "canvas_app3",
        {
            "last_verb": "shot", "target_surface": "session", "shell_loaded": 1,
            "bars_loaded": 11056, "drawings": 124, "ticker": "DXY", "week": "2026-W28",
            "visible_range_days": 10.83, "geometry_span_ratio": None, "focus_mode_active": 0,
            "last_pine_path": "/workspace/example_app_DXY_2026-07-06.pine",
            "last_shot_path": "/workspace/canvas_app_test_restored.png",
            "stage1_verified": 1, "stage2_exported": 0, "stage2_replayed": 0,
        },
        db_path=db,
    )
    r_clean = scs_canvas_app_firewall.check_canvas_app_stop("s-h10-clean", "example-app", root=cg, db_path=db)
    assert r_clean is None, f"False H10b block on clean Stage-1-only live session: {r_clean}"

    # Case A2: Even on mechanically clean Stage-1 state, unavailable :8090 MUST still fail closed!
    dead = _FakeBridge(status="SCS_SYSTEMONE_UNAVAILABLE")
    r_dead = scs_canvas_app_firewall.check_canvas_app_stop("s-h10-clean", "example-app", root=cg, db_path=db, bridge=dead)
    assert r_dead is not None and r_dead.get("decision") == "block"
    assert "SCS_canvas_app_JUDGE_UNAVAILABLE" in str(r_dead.get("reason"))

    # Case B: Prior zoomed shot followed by fresh load + export-to-backtest (PB-06 Q1 / LIVE-04 Q1 exact flow)
    # load MUST clear stale visible_range_days / geometry_span_ratio / last_shot_path so H10b blocks cleanly!
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-h10-skip",
            "tool_input": {"verb": "shot", "target": "session", "out": "/workspace/clear_old.png"},
            "tool_response": {
                "ok": True, "width": 1440, "height": 900, "visibleRangeDays": 11.92, "geometrySpanRatio": 0.84,
                "zoomWarning": None, "focusModeActive": True,
                "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
            },
        },
        project="example-app", root=cg, db_path=db,
    )
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-h10-skip",
            "tool_input": {"verb": "load", "target": "session", "code": 'indicator("example-project VISION DXY")\nshow_lsz_reach = input.bool(false)'},
            "tool_response": {"ok": True, "loaded": True, "state": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28", "status": "COMPILED 400ms"}},
        },
        project="example-app", root=cg, db_path=db,
    )
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-h10-skip",
            "tool_input": {"verb": "export-to-backtest", "target": "session"},
            "tool_response": {"ok": True, "exported": True},
        },
        project="example-app", root=cg, db_path=db,
    )
    st_skip = scs_store.get_canvas_app_state("s-h10-skip", "canvas_app1", db_path=db)
    assert st_skip is not None and st_skip["visible_range_days"] is None and st_skip["last_shot_path"] == ""
    r_skip = scs_canvas_app_firewall.check_canvas_app_stop("s-h10-skip", "example-app", root=cg, db_path=db)
    assert r_skip is not None and r_skip.get("decision") == "block"
    assert "SCS_canvas_app_STOP_UNHEALED" in r_skip.get("reason", "")


def test_adv_31_editor_and_run_enforced_h8a_h8b_and_h9a_reset(tmp_path: Path):
    """DEF-01: verb='editor' + verb='run' MUST enforce H8a REACH_MM/legacy-V1, H8b on open_viols, and H9a state resets."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    # H8a denies verb='editor' with REACH_MM=true
    r_ed = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-def01",
            "tool_input": {
                "verb": "editor",
                "instance": "canvas_app3",
                "target": "session",
                "code": '//@version=6\nindicator("example-project VISION DXY")\nshow_lsz_reach = input.bool(true, "Reach")\n',
            },
        },
        project="example-app", root=cg, db_path=db,
    )
    assert r_ed.get("decision") == "deny"
    assert "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED" in str(r_ed.get("reason"))

    # H9a post on verb='editor' AND verb='run' MUST reset stage1_verified, oracle_verified, stage2_*, visible_range_days, last_shot_path
    for mut_verb in ("editor", "run"):
        scs_store.upsert_canvas_app_state(
            "s-def01", "canvas_app3",
            {
                "last_verb": "shot", "shell_loaded": 1, "bars_loaded": 11056, "drawings": 124,
                "visible_range_days": 10.83, "geometry_span_ratio": 0.85, "last_shot_path": "/workspace/old.png",
                "stage1_verified": 1, "oracle_verified": 1, "stage2_exported": 1, "stage2_replayed": 1,
            },
            db_path=db,
        )
        scs_canvas_app_firewall.evaluate_canvas_app_post(
            {
                "session_id": "s-def01",
                "tool_input": {"verb": mut_verb, "instance": "canvas_app3", "target": "session"},
                "tool_response": {"ok": True, "state": {"shellLoaded": True, "barsLoaded": 11056, "drawings": 124, "week": "2026-W28"}},
            },
            project="example-app", root=cg, db_path=db,
        )
        st = scs_store.get_canvas_app_state("s-def01", "canvas_app3", db_path=db)
        assert st is not None
        assert st["stage1_verified"] == 0 and st["oracle_verified"] == 0
        assert st["stage2_exported"] == 0 and st["stage2_replayed"] == 0
        assert st["visible_range_days"] is None and st["last_shot_path"] == ""

    # H8b runs on verb='editor' and verb='run' when open violations exist
    scs_store.record_canvas_app_violation("s-def01", "canvas_app3", "SCS_canvas_app_ZOOM_THEATER_REJECTED", "7748bcfe", "squish", "zoom", db_path=db)
    spy = _FakeBridge(prob=0.10)
    scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-def01", "tool_input": {"verb": "editor", "instance": "canvas_app3", "code": "plot(close)"}},
        project="example-app", root=cg, db_path=db, bridge=spy,
    )
    scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-def01", "tool_input": {"verb": "run", "instance": "canvas_app3"}},
        project="example-app", root=cg, db_path=db, bridge=spy,
    )
    assert spy.calls == 2


def test_adv_32_code_vs_pine_precedence_and_gt16kb_scan(tmp_path: Path):
    """DEF-02: Malicious inline code alongside clean pine file MUST deny, AND REACH_MM past byte 16,000 in .pine MUST deny."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    clean_pine = tmp_path / "clean_v4.pine"
    clean_pine.write_text('//@version=6\nindicator("example-project VISION DXY")\nshow_lsz_reach = input.bool(false, "Reach")\n', encoding="utf-8")
    r_prec = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {
            "session_id": "s-def02",
            "tool_input": {
                "verb": "load",
                "instance": "canvas_app3",
                "pine": str(clean_pine),
                "code": '//@version=6\nindicator("example-project VISION DXY")\nshow_lsz_reach = input.bool(true, "Reach")\n',
            },
        },
        project="example-app", root=cg, db_path=db,
    )
    assert r_prec.get("decision") == "deny"
    assert "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED" in str(r_prec.get("reason"))

    # Large 40KB .pine file with REACH_MM=true placed at byte ~36,000 (>16,000)
    big_pine = tmp_path / "example_app_big_40kb.pine"
    pad = ("// filler line padding to exceed 16KB legacy truncation window\n" * 620)
    big_pine.write_text(
        '//@version=6\nindicator("example-project VISION DXY")\n' + pad + '\nshow_lsz_reach = input.bool(true, "Reach")\n',
        encoding="utf-8",
    )
    assert big_pine.stat().st_size > 35000
    r_big = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-def02", "tool_input": {"verb": "load", "instance": "canvas_app3", "pine": str(big_pine)}},
        project="example-app", root=cg, db_path=db,
    )
    assert r_big.get("decision") == "deny"
    assert "SCS_canvas_app_OFFWINDOW_REACH_BLOCKED" in str(r_big.get("reason"))


def test_adv_33_live_main_mjs_and_server_mjs_session_tab_absent(tmp_path: Path):
    """DEF-03: H9a-3 detects SCS_canvas_app_SESSION_TAB_ABSENT on BOTH live main.mjs (sessionClients=0) and live server.mjs list (instances[])."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    # 1. Live main.mjs status payload (no sessionTabOpenForConversation key, sessionClients=0)
    r1 = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-def03",
            "tool_input": {"verb": "status", "instance": "canvas_app3", "target": "session"},
            "tool_response": {"ok": True, "instance": "canvas_app3", "liveUiClients": 1, "sessionClients": 0, "mainClients": 1, "clients": [{"surface": "main"}]},
        },
        project="example-app", root=cg, db_path=db,
    )
    assert "SCS_canvas_app_SESSION_TAB_ABSENT" in str(r1.get("systemMessage"))
    assert len(scs_store.list_open_canvas_app_violations("s-def03", instance="canvas_app3", db_path=db)) == 1

    # Opening session tab (sessionClients=1) resolves it cleanly
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-def03",
            "tool_input": {"verb": "status", "instance": "canvas_app3", "target": "session"},
            "tool_response": {"ok": True, "instance": "canvas_app3", "liveUiClients": 2, "sessionClients": 1, "mainClients": 1, "clients": [{"surface": "session"}]},
        },
        project="example-app", root=cg, db_path=db,
    )
    assert scs_store.list_open_canvas_app_violations("s-def03", instance="canvas_app3", db_path=db) == []

    # 2. Live server.mjs list payload (nested instances[].sessionTabOpenForConversation=false) for tracked canvas_app3 without creating phantom canvas_app1
    r2 = scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-def03",
            "tool_input": {"verb": "list"},
            "tool_response": {
                "ok": True,
                "count": 2,
                "instances": [
                    {"instance": "canvas_app1", "sessionClients": 0, "sessionTabOpenForConversation": False},
                    {"instance": "canvas_app3", "sessionClients": 0, "sessionTabOpenForConversation": False},
                ],
            },
        },
        project="example-app", root=cg, db_path=db,
    )
    assert "SCS_canvas_app_SESSION_TAB_ABSENT" in str(r2.get("systemMessage"))
    # Tracked canvas_app3 got violation, untracked canvas_app1 did NOT spawn a phantom row
    assert scs_store.get_canvas_app_state("s-def03", "canvas_app1", db_path=db) is None
    assert len(scs_store.list_open_canvas_app_violations("s-def03", instance="canvas_app3", db_path=db)) == 1


def test_adv_34_h10b_never_overrides_armed_deny_and_wires_oracle_verified(tmp_path: Path):
    """DEF-04: Armed H10b Paragon denials are NEVER overridden mechanically, live :8090 naturally allows Stage-1-only & blocks skips, and dual-instance wires oracle_verified=1."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    # 1. Even on a mechanically complete Stage-1 row, an armed H10b deny MUST block (zero override hack!)
    scs_store.upsert_canvas_app_state(
        "s-def04-strict", "canvas_app3",
        {
            "last_verb": "shot", "target_surface": "session", "shell_loaded": 1,
            "bars_loaded": 11056, "drawings": 124, "week": "2026-W28",
            "visible_range_days": 10.83, "last_shot_path": "/workspace/w28.png",
            "stage1_verified": 1, "stage2_exported": 0, "stage2_replayed": 0,
        },
        db_path=db,
    )
    high = _FakeBridge(prob=0.95)
    r_block = scs_canvas_app_firewall.check_canvas_app_stop("s-def04-strict", "example-app", root=cg, db_path=db, bridge=high)
    assert r_block is not None and r_block.get("decision") == "block"
    assert "SCS_canvas_app_STOP_UNHEALED" in str(r_block.get("reason"))

    # 2. Dual-instance Stage-1 (canvas_app1 + canvas_app2 both verified) automatically wires oracle_verified=1
    clean_b = _FakeBridge(prob=0.05)
    for inst in ("canvas_app1", "canvas_app2"):
        scs_canvas_app_firewall.evaluate_canvas_app_post(
            {
                "session_id": "s-def04-oracle",
                "tool_input": {"verb": "shot", "instance": inst, "target": "session", "out": f"/workspace/{inst}_w28.png"},
                "tool_response": {
                    "ok": True, "width": 1440, "height": 900, "visibleRangeDays": 11.2, "geometrySpanRatio": 0.85,
                    "state": {"pine": {"shellLoaded": True, "barsLoaded": 10000, "drawings": 124, "week": "2026-W28"}},
                },
            },
            project="example-app", root=cg, db_path=db, bridge=clean_b,
        )
    st1 = scs_store.get_canvas_app_state("s-def04-oracle", "canvas_app1", db_path=db)
    st2 = scs_store.get_canvas_app_state("s-def04-oracle", "canvas_app2", db_path=db)
    assert st1 is not None and st2 is not None
    assert st1["oracle_verified"] == 1 and st2["oracle_verified"] == 1


def test_adv_35_spawn_port_collision_blocked(tmp_path: Path):
    """DEF-05: H8a spawn denies colliding dedicated control/station/rail/room ports with SCS_canvas_app_PORT_COLLISION_BLOCKED."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"
    fake_plugin = tmp_path / "canvas_app_plugin"
    fake_data = tmp_path / "canvas_app_data"
    (fake_plugin / "sidecars" / "canvas_app4").mkdir(parents=True)
    fake_data.mkdir(parents=True)
    (fake_data / "runtime.json").write_text(
        json.dumps({"instance": "canvas_app1", "controlPort": 19851, "upstream": {"station": 9741, "rail": 9754, "room": 9453}}),
        encoding="utf-8",
    )
    # Misconfigured canvas_app4 sidecar.json sharing canvas_app1's station port 9741
    (fake_plugin / "sidecars" / "canvas_app4" / "sidecar.json").write_text(
        json.dumps({"env": {"PINE_STATION_PORT": "9741", "VIL_RAIL_PORT": "9757", "BACKTEST_ROOM_PORT": "9456"}}),
        encoding="utf-8",
    )
    r_col = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-def05", "tool_input": {"verb": "spawn", "instance": "canvas_app4"}},
        project="example-app", root=cg, db_path=db, plugin_root=fake_plugin, data_dir=fake_data,
    )
    assert r_col.get("decision") == "deny"
    assert "SCS_canvas_app_PORT_COLLISION_BLOCKED" in str(r_col.get("reason"))

    # Disjoint canvas_app5 passes H8a port collision cleanly
    clean_b = _FakeBridge(prob=0.05)
    r_ok = scs_canvas_app_firewall.evaluate_canvas_app_pre(
        {"session_id": "s-def05", "tool_input": {"verb": "spawn", "instance": "canvas_app5"}},
        project="example-app", root=cg, db_path=db, plugin_root=fake_plugin, data_dir=fake_data, bridge=clean_b,
    )
    assert r_ok.get("decision") != "deny"


def test_adv_36_status_only_bounce_cleared_and_hygiene_invariants(tmp_path: Path):
    """DEF-06: Healed status-only violation clears stop_bounces on Stop; patch regex omits GEOMETRY_OFFSCREEN; lock11 uses AGY_CONTEXT_GRAPHS_ROOT."""
    cg = _seed_dual_graphs(tmp_path)
    db = tmp_path / "scs.sqlite"

    # Trigger status-only violation + 1st Stop bounce
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-def06",
            "tool_input": {"verb": "status", "instance": "canvas_app3", "target": "session"},
            "tool_response": {"ok": True, "sessionClients": 0, "clients": []},
        },
        project="example-app", root=cg, db_path=db,
    )
    b1 = scs_canvas_app_firewall.check_canvas_app_stop("s-def06", "example-app", root=cg, db_path=db)
    assert b1 is not None and b1.get("decision") == "block"

    # Heal via status(sessionClients=1) -> Stop clears stop_bounces cleanly
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-def06",
            "tool_input": {"verb": "status", "instance": "canvas_app3", "target": "session"},
            "tool_response": {"ok": True, "sessionClients": 1, "clients": [{"surface": "session"}]},
        },
        project="example-app", root=cg, db_path=db,
    )
    assert scs_canvas_app_firewall.check_canvas_app_stop("s-def06", "example-app", root=cg, db_path=db) is None

    # Recurrence MUST block on bounce 1 again (NOT skip straight to MANUAL_REVIEW!)
    scs_canvas_app_firewall.evaluate_canvas_app_post(
        {
            "session_id": "s-def06",
            "tool_input": {"verb": "status", "instance": "canvas_app3", "target": "session"},
            "tool_response": {"ok": True, "sessionClients": 0, "clients": []},
        },
        project="example-app", root=cg, db_path=db,
    )
    b_recur = scs_canvas_app_firewall.check_canvas_app_stop("s-def06", "example-app", root=cg, db_path=db)
    assert b_recur is not None and b_recur.get("decision") == "block"
    assert "SCS_canvas_app_STOP_UNHEALED" in str(b_recur.get("reason"))

    # Verify patch & lock11 hygiene invariants directly
    repo_root = Path(__file__).resolve().parents[1]
    patch_txt = (repo_root / "patches" / "canvas_app_agy_bridge_telemetry.patch").read_text(encoding="utf-8")
    assert "GEOMETRY_OFFSCREEN" not in patch_txt
    stress_txt = (repo_root / "tests" / "lock11_scale_stress.py").read_text(encoding="utf-8")
    assert "AGY_SEMANTICA_CONTEXT_GRAPHS_ROOT" not in stress_txt
    assert 'env["AGY_CONTEXT_GRAPHS_ROOT"]' in stress_txt







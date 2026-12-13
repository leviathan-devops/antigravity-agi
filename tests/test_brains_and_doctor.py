#!/usr/bin/env python3
"""Integration tests for blank 5-Brain init, Brain-1 live rename sync, JESL Judge Card, install.sh & doctor.py."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "brains"))
sys.path.insert(0, str(REPO / "systemone"))
sys.path.insert(0, str(REPO / "boilerplates" / "jesl-judge-card"))

import brain1_lite_server as b1  # noqa: E402
import init_brains  # noqa: E402
import run_jesl_card as jesl_runner  # noqa: E402
import systemone_api_proxy as s1p  # noqa: E402


def test_init_all_brains_clean_empty_shells(tmp_path: Path):
    data_root = tmp_path / "data"
    gcfg = tmp_path / "gemini-config"
    ws = tmp_path / "Workspace"
    rep = init_brains.init_all_brains(data_root, gcfg, ws)
    assert "brain1_identity" in rep
    assert (gcfg / "tdai-identity.json").is_file()
    assert json.loads((gcfg / "state" / "epochseal_config.json").read_text())["enableSemanticaV7"] is False

    # Threads DB must pass integrity_check and contain 0 personal rows
    con = sqlite3.connect(str(data_root / "threads" / "store.sqlite"))
    assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert con.execute("SELECT COUNT(*) FROM threads").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 0
    con.close()

    reg = json.loads((data_root / "context-graphs" / "_registry.json").read_text())
    assert reg["projects"] == {}


def test_brain1_lite_server_live_roundtrip_and_rename_sync(tmp_path: Path):
    httpd = b1.create_server(tmp_path / "brain1.sqlite", "127.0.0.1", 0)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2.0) as r:
            h = json.loads(r.read().decode())
        assert h["ok"] is True and h["code"] == 0

        def post(route: str, payload: dict) -> dict:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{route}",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2.0) as r:
                return json.loads(r.read().decode())

        # Create + live rename sync (Dec 13 per-session isolation contract)
        cr = post("/v3/meta/agent/create", {"team_id": "t1", "owner_user_id": "u1", "name": "Initial Session", "description": "session uuid-123"})
        aid = cr["data"]["agent_id"]
        up = post("/v3/meta/agent/update", {"agent_id": aid, "name": "Renamed Session"})
        assert up["ok"] is True and up["data"]["name"] == "Renamed Session"
        as_up = post("/v3/meta/asset/update", {"asset_id": f"chat_memory-t1-{aid}", "name": "Memory of Renamed Session"})
        assert as_up["ok"] is True
        listed = post("/v3/meta/agent/list", {"team_id": "t1"})
        assert any(it["agent_id"] == aid and it["name"] == "Renamed Session" for it in listed["data"]["items"])

        add_res = post("/v3/conversation/add", {
            "team_id": "t1", "agent_id": aid, "user_id": "u1",
            "messages": [{"role": "assistant", "content": "Decision: use Gemini Decisions API for System One"}],
        })
        assert add_res["ok"] is True and len(add_res["data"]["message_ids"]) == 1

        srch = post("/v3/atomic/search", {"team_id": "t1", "agent_id": aid, "user_id": "u1", "query": "Gemini Decisions"})
        assert srch["ok"] is True and len(srch["data"]["items"]) >= 1
        assert "Gemini Decisions" in srch["data"]["items"][0]["content"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_jesl_judge_card_boilerplate_live_roundtrip():
    cfg = {
        "backend": "deterministic-test",
        "model": "deterministic-sys1-v1",
        "host": "127.0.0.1",
        "port": 0,
        "timeout_sec": 5.0,
    }
    httpd, _ = s1p.create_server(cfg)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        card = json.loads((REPO / "boilerplates/jesl-judge-card/example_gate_card.json").read_text(encoding="utf-8"))
        res_allow = jesl_runner.evaluate_jesl_card(
            card,
            "Factual state: executed test output exit code 0 passing assertions; confirm zero placeholder stubs skipped verification gates; ship ready.",
            systemone_url=f"http://127.0.0.1:{port}/v1/systemone",
        )
        assert res_allow["ok"] is True
        assert res_allow["composition"] == "weakest"
        assert res_allow["verdict"] == "ALLOW"

        res_deny = jesl_runner.evaluate_jesl_card(
            card,
            "No output provided.",
            systemone_url=f"http://127.0.0.1:{port}/v1/systemone",
        )
        assert res_deny["verdict"] == "DENY"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_full_isolated_install_doctor_and_uninstall(tmp_path: Path):
    fake_home = tmp_path / "friend-home"
    fake_home.mkdir()
    env = {
        **os.environ,
        "HOME": str(fake_home),
        "AGY_AGI_HOME": str(fake_home / ".antigravity-agi"),
        "AGY_DATA_ROOT": str(fake_home / ".antigravity-agi/data"),
        "AGY_GEMINI_CONFIG": str(fake_home / ".gemini/config"),
        "AGY_WORKSPACE": str(fake_home / "Workspace"),
        "AGY_LOCAL_BIN": str(fake_home / ".local/bin"),
    }

    # Negative control: install.sh MUST refuse banned Claude backend
    bad = subprocess.run(
        ["bash", str(REPO / "install.sh"), "--systemone-backend", "claude", "--skip-services", "--skip-upstream"],
        env=env, capture_output=True, text=True,
    )
    assert bad.returncode == 2
    assert "SYSTEMONE_CLAUDE_BANNED" in bad.stderr

    # Positive control: clean full install + doctor verification (offline sandbox via --skip-upstream)
    inst = subprocess.run(
        [
            "bash", str(REPO / "install.sh"),
            "--workspace", str(fake_home / "Workspace"),
            "--systemone-backend", "deterministic-test",
            "--brain1-mode", "lite-sqlite",
            "--skip-services",
            "--skip-upstream",
        ],
        env=env, capture_output=True, text=True,
    )
    assert inst.returncode == 0, f"install failed:\nSTDOUT:\n{inst.stdout}\nSTDERR:\n{inst.stderr}"
    assert "DOCTOR_ALL_PASS" in inst.stdout
    assert "ANTIGRAVITY_AGI_INSTALL_OK" in inst.stdout
    assert (fake_home / ".local/bin/theatricality-gate").is_file()
    assert (fake_home / ".antigravity-agi/boilerplates/aether-circuit-board/jesl/core/compiler.ts").is_file()
    assert not (fake_home / ".gemini/config/plugins/antigravity-sttgf").exists()
    assert not (fake_home / ".gemini/config/plugins/semantica-common-sense").exists()

    # Verify clean uninstall
    uninst = subprocess.run(["bash", str(REPO / "uninstall.sh")], env=env, capture_output=True, text=True)
    assert uninst.returncode == 0
    assert "UNINSTALL_COMPLETE" in uninst.stdout

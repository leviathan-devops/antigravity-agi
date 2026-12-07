#!/usr/bin/env python3
"""Integration tests for blank 5-Brain initialization, zero-Docker Brain-1 server, install.sh & doctor.py."""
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

import brain1_lite_server as b1  # noqa: E402
import init_brains  # noqa: E402


def test_init_all_brains_clean_blank_schemas(tmp_path: Path):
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


def test_brain1_lite_server_live_roundtrip(tmp_path: Path):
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

        add_res = post("/v3/conversation/add", {
            "team_id": "t1", "agent_id": "a1", "user_id": "u1",
            "messages": [{"role": "assistant", "content": "Decision: use Gemini Decisions API for System One"}],
        })
        assert add_res["ok"] is True and len(add_res["data"]["message_ids"]) == 1

        srch = post("/v3/atomic/search", {"team_id": "t1", "agent_id": "a1", "user_id": "u1", "query": "Gemini Decisions"})
        assert srch["ok"] is True and len(srch["data"]["items"]) >= 1
        assert "Gemini Decisions" in srch["data"]["items"][0]["content"]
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
        ["bash", str(REPO / "install.sh"), "--systemone-backend", "claude", "--skip-services"],
        env=env, capture_output=True, text=True,
    )
    assert bad.returncode == 2
    assert "SYSTEMONE_CLAUDE_BANNED" in bad.stderr

    # Positive control: clean full install + doctor verification
    inst = subprocess.run(
        [
            "bash", str(REPO / "install.sh"),
            "--workspace", str(fake_home / "Workspace"),
            "--systemone-backend", "deterministic-test",
            "--brain1-mode", "lite-sqlite",
            "--skip-services",
        ],
        env=env, capture_output=True, text=True,
    )
    assert inst.returncode == 0, f"install failed:\nSTDOUT:\n{inst.stdout}\nSTDERR:\n{inst.stderr}"
    assert "DOCTOR_ALL_PASS" in inst.stdout
    assert "ANTIGRAVITY_AGI_INSTALL_OK" in inst.stdout

    # Verify clean uninstall
    uninst = subprocess.run(["bash", str(REPO / "uninstall.sh")], env=env, capture_output=True, text=True)
    assert uninst.returncode == 0
    assert "UNINSTALL_COMPLETE" in uninst.stdout

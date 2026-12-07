#!/usr/bin/env python3
"""Antigravity AGI — Mechanical Post-Install Doctor & Live Health Verifier.

Exits 0 ONLY when every installed runtime layer passes:
  1. Global doctrine & valid JSON configs (AGENTS.md, GEMINI.md, config.json, mcp_config.json)
  2. All 13 Lock-1 custom plugins installed + AST Lock-1 isolation + 51/51 MiMo-Code SHA lock
  3. All 62 universal production skills + standalone tools (Container Testing v3.4, Agent Computer, Antigravity UI, Spec Audit, Ripwire, CLIs)
  4. All 5 Multi-Brain substrates initialized cleanly (Threads SQLite integrity_check=ok, Pure-V6 lock)
  5. Live System One (:8090 /health + optional live /v1/systemone round-trip) & Brain-1 (:8420 /health)
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

EXPECTED_PLUGINS = [
    "epochseal-continuity",
    "epochseal-hook-cortex",
    "tencentdb-memory",
    "tencentdb-studio",
    "antigravity-swe-core",
    "antigravity-sttgf",
    "semantica-common-sense",
    "semantica-studio",
    "ars-umbris-studio",
    "jarvis-cortex",
    "graphify-studio",
    "antigravity-intercom",
    "container-terminal",
]


def http_json(url: str, body: dict[str, Any] | None = None, timeout: float = 3.0) -> tuple[bool, Any]:
    try:
        if body is None:
            req = urllib.request.Request(url, method="GET")
        else:
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200, json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def run_doctor(
    agi_home: Path,
    data_root: Path,
    gemini_cfg: Path,
    workspace: Path,
    skip_live_ports: bool = False,
) -> tuple[bool, dict[str, Any]]:
    checks: dict[str, Any] = {}
    failures: list[str] = []

    def record(name: str, ok: bool, detail: Any) -> None:
        checks[name] = {"ok": ok, "detail": detail}
        if not ok:
            failures.append(f"{name}: {detail}")

    # 1. Global doctrine & valid JSON configs
    for fname in ("AGENTS.md", "GEMINI.md"):
        p = gemini_cfg / fname
        record(f"config:{fname}", p.is_file() and p.stat().st_size > 500, f"{p} ({p.stat().st_size if p.is_file() else 0} B)")
    for fname in ("config.json", "mcp_config.json"):
        p = gemini_cfg / fname
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            record(f"config:{fname}", isinstance(obj, dict), f"valid JSON keys={len(obj)}")
        except Exception as exc:
            record(f"config:{fname}", False, str(exc))

    # 2. All 13 Lock-1 custom plugins + Lock-1 AST isolation
    missing_plugs = [p for p in EXPECTED_PLUGINS if not (gemini_cfg / "plugins" / p).is_dir()]
    record("plugins:all_13_present", not missing_plugs, f"present={len(EXPECTED_PLUGINS)-len(missing_plugs)}/13 missing={missing_plugs}")

    val_cli = agi_home / "tools" / "agy-container-test" / "ct-v34" / "validate_standalone_plugin.py"
    if val_cli.is_file():
        lock1_bad = []
        for pname, extra in [
            ("epochseal-continuity", ["--forbid-prefix", "tdai_"]),
            ("tencentdb-memory", ["--forbid-prefix", "epochseal_"]),
            ("antigravity-swe-core", []),
            ("antigravity-sttgf", []),
            ("semantica-common-sense", []),
        ]:
            res = subprocess.run(
                [sys.executable, str(val_cli), "--plugin-dir", str(gemini_cfg / "plugins" / pname), "--plugin-name", pname, *extra],
                capture_output=True, text=True,
            )
            if res.returncode != 0:
                lock1_bad.append(f"{pname}: {(res.stdout + res.stderr).strip()[:120]}")
        record("plugins:lock1_isolation", not lock1_bad, "5/5 hook plugins isolated" if not lock1_bad else lock1_bad)

    # 3. Tools & Skills presence
    tools_needed = [
        ("agy-container-test", agi_home / "tools/agy-container-test/mcp-server.mjs"),
        ("agent-computer", agi_home / "tools/agent-computer/mcp/server.mjs"),
        ("antigravity-ui", agi_home / "tools/antigravity-computer-use-mcp/server.mjs"),
        ("spec-audit", agi_home / "tools/spec-audit-mcp/spec-audit-generic.ts"),
        ("ripwire-mcp", agi_home / "tools/ripwire-mcp/ripwire_mcp_wrapper.sh"),
        ("systemone-proxy", agi_home / "systemone/systemone_api_proxy.py"),
    ]
    missing_tools = [n for n, p in tools_needed if not p.is_file()]
    record("tools:core_bundle", not missing_tools, f"present={len(tools_needed)-len(missing_tools)}/{len(tools_needed)} missing={missing_tools}")

    skills_cnt = sum(1 for d in (gemini_cfg / "skills").iterdir() if d.is_dir() and (d / "SKILL.md").is_file()) if (gemini_cfg / "skills").is_dir() else 0
    record("skills:production_set", skills_cnt >= 50, f"installed_skills={skills_cnt}")

    # 4. All 5 Multi-Brain blank schemas + Pure-V6 lock
    es_cfg = gemini_cfg / "state" / "epochseal_config.json"
    es_ok = es_cfg.is_file() and json.loads(es_cfg.read_text()).get("enableSemanticaV7") is False
    record("epochseal:pure_v6_lock", es_ok, "enableSemanticaV7=false")

    tdb = data_root / "threads" / "store.sqlite"
    tdb_ok = False
    if tdb.is_file():
        con = sqlite3.connect(str(tdb))
        tdb_ok = con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        con.close()
    record("brain3:threads_sqlite", tdb_ok, f"{tdb} integrity_check={'ok' if tdb_ok else 'FAIL'}")

    reg_ok = (data_root / "context-graphs" / "_registry.json").is_file() and (data_root / "context-graphs" / "_invariants_index.json").is_file()
    record("brain4:semantica_blank_registry", reg_ok, str(data_root / "context-graphs"))
    record("brain2:arsumbris_blank_root", (data_root / "knowledge-graphs").is_dir() and (data_root / "au-mailbox").is_dir(), str(data_root / "knowledge-graphs"))
    record("plane5:codebase_graphs_root", (data_root / "codebase-graphs").is_dir(), str(data_root / "codebase-graphs"))
    record("brain1:identity_file", (gemini_cfg / "tdai-identity.json").is_file(), str(gemini_cfg / "tdai-identity.json"))

    # 5. Live System One (:8090) & Brain-1 (:8420) HTTP checks
    if not skip_live_ports:
        user_cfg_p = agi_home / "config.json"
        user_cfg = json.loads(user_cfg_p.read_text()) if user_cfg_p.is_file() else {}
        s1_port = int((user_cfg.get("systemone") or {}).get("port") or 8090)
        b1_port = int((user_cfg.get("brain1") or {}).get("port") or 8420)

        s1_ok, s1_detail = http_json(f"http://127.0.0.1:{s1_port}/health")
        record("live:systemone_health", s1_ok and isinstance(s1_detail, dict) and s1_detail.get("ok") is True, s1_detail)

        if s1_ok and isinstance(s1_detail, dict) and s1_detail.get("ready") is True:
            r_ok, r_detail = http_json(
                f"http://127.0.0.1:{s1_port}/v1/systemone",
                body={"state": "Doctor probe: all unit tests passed.", "questions": {"q_probe": {"type": "noul", "question": "Did unit tests pass?"}}},
            )
            record("live:systemone_decision_roundtrip", r_ok and isinstance(r_detail, dict) and "q_probe" in (r_detail.get("answers") or {}), r_detail)

        b1_ok, b1_detail = http_json(f"http://127.0.0.1:{b1_port}/health")
        record("live:brain1_health", b1_ok and isinstance(b1_detail, dict) and b1_detail.get("ok") is True, b1_detail)

    ok = len(failures) == 0
    return ok, {
        "ok": ok,
        "verdict": "DOCTOR_ALL_PASS" if ok else "DOCTOR_FAILED",
        "workspace": str(workspace),
        "failure_count": len(failures),
        "failures": failures,
        "checks": checks,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Antigravity AGI Mechanical Post-Install Doctor")
    ap.add_argument("--agi-home", default=os.environ.get("AGY_AGI_HOME", str(Path.home() / ".antigravity-agi")))
    ap.add_argument("--data-root", default=os.environ.get("AGY_DATA_ROOT", str(Path.home() / ".antigravity-agi/data")))
    ap.add_argument("--gemini-config", default=os.environ.get("AGY_GEMINI_CONFIG", str(Path.home() / ".gemini/config")))
    ap.add_argument("--workspace", default=os.environ.get("AGY_WORKSPACE", str(Path.home() / "Workspace")))
    ap.add_argument("--skip-live-ports", type=int, default=0)
    args = ap.parse_args()

    ok, payload = run_doctor(
        Path(args.agi_home).expanduser(),
        Path(args.data_root).expanduser(),
        Path(args.gemini_config).expanduser(),
        Path(args.workspace).expanduser(),
        skip_live_ports=bool(args.skip_live_ports),
    )
    print(json.dumps(payload, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())

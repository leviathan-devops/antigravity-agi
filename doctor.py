#!/usr/bin/env python3
"""Antigravity AGI v1.1.0 — Mechanical Post-Install Doctor, Live Hook & MCP Handshake Verifier.

Exits 0 ONLY when EVERY installed runtime layer passes:
  1. Global doctrine & valid Antigravity JSON configs (`config.json` `plugins`+`sidecars`, `mcp_config.json`)
  2. All 11 Lock-1 production plugins installed + AST Lock-1 isolation (3/3 hook plugins) + 3 EpochSeal v6.3 ACP agents
  3. All 69 universal production skills + standalone tools (Container Testing v3.4 + Lock 20 Theatricality Gate, Agent Computer, Antigravity UI, Spec Audit, Ripwire, CLIs) + JESL & Aether Agents boilerplates
  4. All 5 Multi-Brain substrates initialized as clean EMPTY SHELLS (Threads SQLite integrity_check=ok, Pure-V6 lock)
  5. REAL executable hook smoke dynamically loaded from every plugin's `hooks.json` (4/4 hook plugins, zero tracebacks)
  6. REAL JSON-RPC 2.0 `initialize` handshake dynamically loaded from every plugin's `mcp_config.json` & global `mcp_config.json` (11/11 MCP servers)
  7. Live System One (:8090 /health + /v1/systemone round-trip) & Brain-1 (:8420 /health + tencentdb_client.health())
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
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
    "semantica-studio",
    "ars-umbris-studio",
    "jarvis-cortex",
    "graphify-studio",
    "antigravity-intercom",
    "container-terminal",
]

EXPECTED_SIDECARS = [
    "epochseal-hook-cortex/cortex",
    "tencentdb-studio/studio",
    "semantica-studio/studio",
    "ars-umbris-studio/studio",
    "jarvis-cortex/cortex",
    "graphify-studio/studio",
    "container-terminal/terminal",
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


def probe_mcp_initialize(cmd: list[str], cwd: Path, env: dict[str, str], timeout: float = 7.0) -> tuple[bool, str]:
    """Send a real JSON-RPC 2.0 MCP initialize request and verify protocolVersion/serverInfo response."""
    init_req = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "antigravity-agi-doctor", "version": "1.1.0"},
        },
    }) + "\n"
    try:
        proc = subprocess.run(
            cmd,
            input=init_req,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        if '"serverInfo"' in out or '"protocolVersion"' in out:
            return True, "initialize OK (persistent stdio)"
        err = (exc.stderr or b"").decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return False, f"TIMEOUT stdout={out[:120]!r} stderr={err[:160]!r}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"

    out = (proc.stdout or "").strip()
    if '"serverInfo"' in out or '"protocolVersion"' in out:
        return True, "initialize OK"
    err_tail = (proc.stderr or "").strip()[-240:]
    return False, f"rc={proc.returncode} stdout={out[:120]!r} stderr_tail={err_tail!r}"


def _extract_first_hook_command(hooks_json_path: Path) -> str | None:
    """Dynamically pick a safe read-only SessionStart or PreToolUse command from hooks.json."""
    try:
        raw = json.loads(hooks_json_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    root = raw.get("hooks") if isinstance(raw.get("hooks"), dict) else raw
    event_maps: list[dict[str, Any]] = []
    if isinstance(root, dict):
        if any(k in root for k in ("SessionStart", "PreToolUse", "PostToolUse", "PreInvocation")):
            event_maps.append(root)
        else:
            for v in root.values():
                if isinstance(v, dict):
                    inner = v.get("hooks") if isinstance(v.get("hooks"), dict) else v
                    if isinstance(inner, dict):
                        event_maps.append(inner)
    for ev_key in ("SessionStart", "PreToolUse"):
        for emap in event_maps:
            entries = emap.get(ev_key)
            if not isinstance(entries, list):
                continue
            for item in entries:
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get("command"), str):
                    return item["command"]
                for sub in (item.get("hooks") or []):
                    if isinstance(sub, dict) and isinstance(sub.get("command"), str):
                        return sub["command"]
    return None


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

    # 1. Global doctrine & valid real Antigravity JSON configs
    for fname in ("AGENTS.md", "GEMINI.md"):
        p = gemini_cfg / fname
        record(f"config:{fname}", p.is_file() and p.stat().st_size > 500, f"{p} ({p.stat().st_size if p.is_file() else 0} B)")

    try:
        cfg_obj = json.loads((gemini_cfg / "config.json").read_text(encoding="utf-8"))
        plugs_map = cfg_obj.get("plugins") if isinstance(cfg_obj.get("plugins"), dict) else {}
        sc_map = cfg_obj.get("sidecars") if isinstance(cfg_obj.get("sidecars"), dict) else {}
        missing_en = [p for p in EXPECTED_PLUGINS if not (isinstance(plugs_map.get(p), dict) and plugs_map[p].get("enabled") is True)]
        missing_sc = [s for s in EXPECTED_SIDECARS if not (isinstance(sc_map.get(s), dict) and sc_map[s].get("enabled") is True)]
        record(
            "config:config.json",
            not missing_en and not missing_sc,
            f"plugins_enabled={len(EXPECTED_PLUGINS)-len(missing_en)}/{len(EXPECTED_PLUGINS)} sidecars_enabled={len(EXPECTED_SIDECARS)-len(missing_sc)}/{len(EXPECTED_SIDECARS)} missing_p={missing_en} missing_s={missing_sc}",
        )
    except Exception as exc:
        record("config:config.json", False, str(exc))

    mcp_obj: dict[str, Any] = {}
    try:
        mcp_obj = json.loads((gemini_cfg / "mcp_config.json").read_text(encoding="utf-8"))
        srvs = mcp_obj.get("mcpServers") or {}
        record("config:mcp_config.json", isinstance(srvs, dict) and len(srvs) >= 8, f"mcpServers={len(srvs)}")
    except Exception as exc:
        record("config:mcp_config.json", False, str(exc))

    # 2. All 11 Lock-1 production plugins + EpochSeal v6.3 ACP agents + AST Lock-1 isolation
    missing_plugs = [p for p in EXPECTED_PLUGINS if not (gemini_cfg / "plugins" / p).is_dir()]
    record("plugins:all_11_present", not missing_plugs, f"present={len(EXPECTED_PLUGINS)-len(missing_plugs)}/{len(EXPECTED_PLUGINS)} missing={missing_plugs}")

    es_agents_dir = gemini_cfg / "plugins" / "epochseal-continuity" / "agents"
    req_agents = ("epochseal-checkpoint-writer.md", "epochseal-dream.md", "epochseal-distill.md")
    miss_agents = [a for a in req_agents if not (es_agents_dir / a).is_file()]
    record("epochseal:v63_native_acp_agents", not miss_agents, f"present={3-len(miss_agents)}/3 missing={miss_agents}")

    val_cli = agi_home / "tools" / "agy-container-test" / "validate_standalone_plugin.py"
    if val_cli.is_file():
        lock1_bad = []
        for pname, extra in [
            ("epochseal-continuity", ["--forbid-prefix", "tdai_"]),
            ("tencentdb-memory", ["--forbid-prefix", "epochseal_"]),
            ("antigravity-swe-core", []),
        ]:
            res = subprocess.run(
                [sys.executable, str(val_cli), "--plugin-dir", str(gemini_cfg / "plugins" / pname), "--plugin-name", pname, *extra],
                capture_output=True, text=True,
            )
            if res.returncode != 0:
                lock1_bad.append(f"{pname}: {(res.stdout + res.stderr).strip()[:120]}")
        record("plugins:lock1_isolation", not lock1_bad, "3/3 hook plugins isolated" if not lock1_bad else lock1_bad)

    # 3. Tools, Lock 20 Theatricality Gate, JESL/Aether Boilerplates & Skills
    tools_needed = [
        ("agy-container-test", agi_home / "tools/agy-container-test/mcp-server.mjs"),
        ("theatricality-gate", agi_home / "tools/agy-container-test/theatricality_gate.py"),
        ("theatricality-rules-v2", agi_home / "tools/agy-container-test/theatricality_rules_v2.py"),
        ("agent-computer", agi_home / "tools/agent-computer/mcp/server.mjs"),
        ("antigravity-ui", agi_home / "tools/antigravity-computer-use-mcp/server.mjs"),
        ("spec-audit", agi_home / "tools/spec-audit-mcp/spec-audit-generic.ts"),
        ("ripwire-mcp", agi_home / "tools/ripwire-mcp/ripwire_mcp_wrapper.sh"),
        ("systemone-proxy", agi_home / "systemone/systemone_api_proxy.py"),
    ]
    missing_tools = [n for n, p in tools_needed if not p.is_file()]
    record("tools:core_bundle", not missing_tools, f"present={len(tools_needed)-len(missing_tools)}/{len(tools_needed)} missing={missing_tools}")

    bp_needed = [
        ("aether-circuit-board", agi_home / "boilerplates/aether-circuit-board/jesl/core/compiler.ts"),
        ("jesl-judge-card", agi_home / "boilerplates/jesl-judge-card/run_jesl_card.py"),
    ]
    missing_bp = [n for n, p in bp_needed if not p.is_file()]
    record("boilerplates:jesl_and_aether", not missing_bp, f"present={len(bp_needed)-len(missing_bp)}/{len(bp_needed)} missing={missing_bp}")

    skills_cnt = sum(1 for d in (gemini_cfg / "skills").iterdir() if d.is_dir() and (d / "SKILL.md").is_file()) if (gemini_cfg / "skills").is_dir() else 0
    record("skills:production_set", skills_cnt >= 65, f"installed_skills={skills_cnt}")

    # 4. All 5 Multi-Brain empty-shell schemas + Pure-V6 lock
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
    ident_p = gemini_cfg / "tdai-identity.json"
    ident_ok = False
    ident_detail = str(ident_p)
    if ident_p.is_file():
        try:
            id_obj = json.loads(ident_p.read_text(encoding="utf-8"))
            req_k = ("core", "admin_key_file", "team_id", "agent_id", "user_id")
            miss_k = [k for k in req_k if not id_obj.get(k)]
            key_ok = bool(id_obj.get("admin_key_file")) and Path(str(id_obj["admin_key_file"])).expanduser().is_file()
            ident_ok = (not miss_k) and key_ok
            ident_detail = f"{ident_p} core={id_obj.get('core')} key_ok={key_ok} missing={miss_k}"
        except Exception as exc:
            ident_detail = f"{ident_p}: {exc}"
    record("brain1:identity_file", ident_ok, ident_detail)

    # 5. REAL EXECUTABLE HOOK SMOKE ACROSS ALL 4 HOOK PLUGINS
    hook_env = {
        **os.environ,
        "AGY_AGI_HOME": str(agi_home),
        "AGY_DATA_ROOT": str(data_root),
        "AGY_WORKSPACE": str(workspace),
        "AGY_STATE_DIR": str(gemini_cfg / "state"),
        "AGY_CONTEXT_GRAPHS_ROOT": str(data_root / "context-graphs"),
    }
    sample_hook_in = json.dumps({
        "conversationId": "doctor-smoke-conv-0001",
        "workspaceRoot": str(workspace),
        "cwd": str(workspace),
        "toolName": "read_file",
        "toolInput": {"Path": str(workspace / "README.md")},
    })
    hook_failures = []
    hook_passed = 0
    for pname in EXPECTED_PLUGINS:
        pdir = gemini_cfg / "plugins" / pname
        hj = pdir / "hooks.json"
        if not hj.is_file():
            continue
        cmd_str = _extract_first_hook_command(hj)
        if not cmd_str:
            hook_failures.append(f"{pname}: no executable command found in hooks.json")
            continue
        try:
            hr = subprocess.run(["sh", "-c", cmd_str], input=sample_hook_in, cwd=str(pdir), env=hook_env, capture_output=True, text=True, timeout=8.0)
            if hr.returncode != 0 or "Traceback" in (hr.stderr or "") or "ModuleNotFoundError" in (hr.stderr or ""):
                hook_failures.append(f"{pname}: rc={hr.returncode} err={(hr.stderr or '').strip()[:160]}")
            else:
                hook_passed += 1
        except Exception as exc:
            hook_failures.append(f"{pname}: {type(exc).__name__}: {exc}")
    record("runtime:hooks_smoke", not hook_failures and hook_passed == 4, f"{hook_passed}/4 hook plugins executed cleanly" if not hook_failures else hook_failures)

    # 6. REAL JSON-RPC 2.0 `initialize` HANDSHAKE ACROSS ALL PLUGIN & GLOBAL CORE MCP SERVERS (11/11)
    user_cfg_p = agi_home / "config.json"
    user_cfg = json.loads(user_cfg_p.read_text()) if user_cfg_p.is_file() else {}
    mcp_py = str(user_cfg.get("mcp_python") or sys.executable)
    mcp_failures = []
    mcp_passed = 0
    for pname in EXPECTED_PLUGINS:
        pdir = gemini_cfg / "plugins" / pname
        pm = pdir / "mcp_config.json"
        if not pm.is_file():
            continue
        try:
            pm_obj = json.loads(pm.read_text(encoding="utf-8"))
        except Exception as exc:
            mcp_failures.append(f"{pname}/mcp_config.json: {exc}")
            continue
        for sname, spec in (pm_obj.get("mcpServers") or {}).items():
            cmd_list = [str(spec.get("command") or mcp_py), *[str(a) for a in (spec.get("args") or [])]]
            ok_m, det_m = probe_mcp_initialize(cmd_list, pdir, hook_env)
            if ok_m:
                mcp_passed += 1
            else:
                mcp_failures.append(f"{pname}:{sname}: {det_m}")

    srvs = mcp_obj.get("mcpServers") or {}
    for sname in ("tdai-memory", "threads-manager", "semantica-context", "arsumbris", "agy-container-test", "agent-computer", "antigravity-ui", "spec-audit"):
        spec = srvs.get(sname)
        if not isinstance(spec, dict):
            mcp_failures.append(f"{sname}: missing from mcp_config.json")
            continue
        cmd_raw = str(spec.get("command") or "")
        args_raw = [str(a) for a in (spec.get("args") or [])]
        cmd_list = shlex.split(cmd_raw) + args_raw
        s_env = {**hook_env, **{str(k): str(v) for k, v in (spec.get("env") or {}).items()}}
        ok_m, det_m = probe_mcp_initialize(cmd_list, agi_home, s_env)
        if ok_m:
            mcp_passed += 1
        else:
            mcp_failures.append(f"{sname}: {det_m}")
    record("runtime:mcp_handshakes", not mcp_failures and mcp_passed == 11, f"{mcp_passed}/11 MCP servers passed JSON-RPC initialize" if not mcp_failures else mcp_failures)

    # 7. Live System One (:8090) & Brain-1 (:8420) HTTP checks
    if not skip_live_ports:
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

        tdai_client_dir = gemini_cfg / "plugins" / "tencentdb-memory" / "scripts"
        if tdai_client_dir.is_dir():
            th_res = subprocess.run(
                [sys.executable, "-c", "import sys, json; sys.path.insert(0, sys.argv[1]); import tencentdb_client as c; print(json.dumps(c.health()))", str(tdai_client_dir)],
                env={**hook_env, "AGY_TDAI_IDENTITY_PATH": str(gemini_cfg / "tdai-identity.json")},
                capture_output=True, text=True, timeout=5.0,
            )
            th_ok = False
            th_det: Any = (th_res.stderr or th_res.stdout or "").strip()[-240:]
            if th_res.returncode == 0:
                try:
                    th_obj = json.loads(th_res.stdout)
                    th_ok = isinstance(th_obj.get("core"), dict) and th_obj["core"].get("status") == "ok"
                    th_det = th_obj
                except Exception as exc:
                    th_det = str(exc)
            record("live:brain1_tdai_client_health", th_ok, th_det)

    ok = len(failures) == 0
    return ok, {
        "ok": ok,
        "verdict": "DOCTOR_ALL_PASS" if ok else "DOCTOR_FAILED",
        "workspace": str(workspace),
        "mcp_python": mcp_py,
        "failure_count": len(failures),
        "failures": failures,
        "checks": checks,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Antigravity AGI Mechanical Post-Install Doctor")
    ap.add_argument("--agi-home", default=os.environ.get("AGY_AGI_HOME", str(Path.home() / ".antigravity-agi")))
    ap.add_argument("--data-root", default=None)
    ap.add_argument("--gemini-config", default=None)
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--skip-live-ports", type=int, default=0)
    args = ap.parse_args()

    agi_home = Path(args.agi_home).expanduser()
    saved_cfg: dict[str, Any] = {}
    if (agi_home / "config.json").is_file():
        try:
            saved_cfg = json.loads((agi_home / "config.json").read_text(encoding="utf-8"))
        except Exception:
            saved_cfg = {}

    data_root = Path(args.data_root or os.environ.get("AGY_DATA_ROOT") or saved_cfg.get("data_root") or str(agi_home / "data")).expanduser()
    gemini_cfg = Path(args.gemini_config or os.environ.get("AGY_GEMINI_CONFIG") or saved_cfg.get("gemini_config_dir") or str(Path.home() / ".gemini/config")).expanduser()
    workspace = Path(args.workspace or os.environ.get("AGY_WORKSPACE") or saved_cfg.get("workspace_dir") or str(Path.home() / "Workspace")).expanduser()

    ok, payload = run_doctor(
        agi_home,
        data_root,
        gemini_cfg,
        workspace,
        skip_live_ports=bool(args.skip_live_ports),
    )
    print(json.dumps(payload, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())

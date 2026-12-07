#!/usr/bin/env python3
"""Track A — Verbatim Host Incident Replay Runner (<2s).

Replays raw verbatim tool-call payloads captured from real failed host sessions
(e.g., example-project f602c583) directly through a standalone plugin's hooks.json entrypoints
inside an isolated temp HOME, proving exact DENY/ALLOW/CONTINUE verdicts without
cooperative LLM roleplay.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


def resolve_hook_cmd(plugin_dir: Path, hook_event: str) -> list[str]:
    hj = json.loads((plugin_dir / "hooks.json").read_text(encoding="utf-8"))
    for _ns, ev_map in hj.items():
        if not isinstance(ev_map, dict) or hook_event not in ev_map:
            continue
        entries = ev_map[hook_event]
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict) and entry.get("command"):
                return entry["command"].split()
            for h in entry.get("hooks") or []:
                if isinstance(h, dict) and h.get("command"):
                    return h["command"].split()
    raise RuntimeError(f"No hook command for {hook_event} in {plugin_dir}/hooks.json")


def run_replay(plugin_dir: Path, fixture_path: Path) -> tuple[bool, list[dict[str, Any]]]:
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    cases = fixture.get("cases") or []
    results: list[dict[str, Any]] = []
    all_ok = True

    with tempfile.TemporaryDirectory(prefix="ct_incident_replay_") as td:
        tmp = Path(td)
        home = tmp / "home"
        (home / ".gemini/config/state").mkdir(parents=True, exist_ok=True)
        (home / ".gemini/config/plugins/canvas-app").mkdir(parents=True, exist_ok=True)
        (home / ".gemini/config/plugins/canvas-app/plugin.json").write_text('{"name":"canvas-app"}\n', encoding="utf-8")

        env = dict(os.environ)
        env["HOME"] = str(home)
        if fixture.get("systemone_url"):
            env["AGY_SYSTEMONE_URL"] = str(fixture["systemone_url"])

        for idx, case in enumerate(cases, 1):
            conv_id = str(case.get("conv_id") or f"replay-{idx}")
            tr_path = tmp / f"transcript_{conv_id}.jsonl"
            if case.get("transcript_rows"):
                tr_path.write_text(
                    "\n".join(json.dumps(r, ensure_ascii=False) for r in case["transcript_rows"]) + "\n",
                    encoding="utf-8",
                )
            hook_event = str(case["hook"])
            cmd = resolve_hook_cmd(plugin_dir, hook_event)
            payload = dict(case.get("payload") or {})
            payload.setdefault("conversationId", conv_id)
            payload.setdefault("transcriptPath", str(tr_path))

            t0 = time.monotonic()
            proc = subprocess.run(
                cmd,
                cwd=str(plugin_dir),
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                env=env,
                timeout=20,
            )
            ms = round((time.monotonic() - t0) * 1000.0, 1)
            out_json: dict[str, Any] = {}
            for ln in reversed((proc.stdout or "").splitlines()):
                ln = ln.strip()
                if ln.startswith("{") and ln.endswith("}"):
                    try:
                        out_json = json.loads(ln)
                        break
                    except Exception:
                        pass
            decision = str(out_json.get("decision") or ("allow" if proc.returncode == 0 else "error"))
            reason = str(out_json.get("reason") or out_json.get("systemMessage") or "")
            expected_dec = str(case["expect_decision"])
            expect_sub = str(case.get("expect_reason_contains") or "")
            ok = (proc.returncode == 0) and (decision == expected_dec) and (not expect_sub or expect_sub in reason)
            if not ok:
                all_ok = False
            results.append({
                "id": case.get("id", f"R-{idx:02d}"),
                "hook": hook_event,
                "action": case.get("description", ""),
                "decision": decision,
                "expected": expected_dec,
                "ms": ms,
                "ok": ok,
                "reason_excerpt": reason[:140],
                "stderr": (proc.stderr or "")[:200],
            })

    return all_ok, results


def main() -> None:
    ap = argparse.ArgumentParser(description="Replay verbatim host incident payloads against a standalone plugin.")
    ap.add_argument("--plugin-dir", required=True)
    ap.add_argument("--fixture", required=True)
    args = ap.parse_args()
    ok, results = run_replay(Path(args.plugin_dir).resolve(), Path(args.fixture).resolve())
    print(json.dumps({"ok": ok, "passed": sum(1 for r in results if r["ok"]), "total": len(results), "results": results}, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""ct_scaffold.py — One-Command Drop-In Testing Framework Onboarding CLI (CT v3.4 + deep-host-testing v2.3).

Generates a standardized, ready-to-run `testing/` kit inside ANY repository in 1 command:
  - `testing/hotseat_manifest.json`    (declarative L7 live host verification manifest)
  - `testing/deck.spec.json`           (ONLY for `--kind plugin` — Locks 13-18 compliant; omitted for app|mcp|library)
  - `testing/deploy_hotreload_snippet.sh` (Desktop 2.36.0 sidecar + MCP recycle + fresh PID check)
  - `testing/run_all_layers.sh`        (unified L0..L7 driver calling ledger + hotseat_probe_runner.py)
  - `testing/TESTING_MATRIX_TEMPLATE.md` (pre-filled L0..L7 Universal Layered Testing Matrix for plans/blueprints)
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

TOOLS_ROOT = "$AGY_DATA_ROOT/tools/agy-container-test"
CT_SCRIPTS = "$HOME/.gemini/config/skills/authoritative-container-testing-framework/scripts"


def _resolve_src_rel(*, kind: str, repo_root: Path, plugin_name: str, src_dir: str) -> str:
    if src_dir.strip():
        return src_dir.strip()
    if kind == "plugin":
        plugins_root = repo_root / "plugins"
        if plugins_root.is_dir():
            plugin_dirs = [p for p in plugins_root.iterdir() if p.is_dir() and not p.name.startswith(".")]
            if len(plugin_dirs) > 1:
                return "plugins"
        return f"plugins/{plugin_name}"
    return "."


def _make_hotseat_manifest(
    *,
    project: str,
    kind: str,
    repo_root: Path,
    plugin_name: str,
    src_rel: str,
    daemon_entrypoint: str,
    health_url: str,
    mcp_plugin: str,
) -> dict[str, Any]:
    daemons: list[dict[str, Any]] = []
    if daemon_entrypoint:
        d_rec: dict[str, Any] = {
            "name": f"{project}-daemon",
            "entrypoint": daemon_entrypoint,
            "reload": f"agy_plugin_cycle:{mcp_plugin}" if mcp_plugin else "sidecar_cwd_bounce",
        }
        if health_url:
            d_rec["health_url"] = health_url
            d_rec["expect_status"] = 200
        daemons.append(d_rec)

    deployed_pairs: list[dict[str, str]] = []
    error_logs: list[str] = []
    probes: list[dict[str, Any]] = []

    if kind == "plugin":
        p_slug = plugin_name or project
        deployed_pairs.append({
            "src": f"plugins/{p_slug}",
            "dst": f"~/.gemini/config/plugins/{p_slug}",
        })
        error_logs.append(f"~/.gemini/config/state/{p_slug.replace('-', '_')}_hook_errors.log")
        probes.append({
            "id": "plugin-static-sanity",
            "type": "cmd",
            "cmd": f"python3 {TOOLS_ROOT}/validate_standalone_plugin.py --plugin-dir ~/.gemini/config/plugins/{p_slug} --plugin-name {p_slug}",
            "expect_exit": 0,
            "expect_stdout_contains": ["ok"],
        })
    elif kind == "mcp":
        p_slug = mcp_plugin or plugin_name or project
        deployed_pairs.append({
            "src": f"plugins/{p_slug}",
            "dst": f"~/.gemini/config/plugins/{p_slug}",
        })
        probes.append({
            "id": "mcp-live-stdio-unconfigured",
            "type": "cmd",
            "cmd": "echo 'UNCONFIGURED_HOTSEAT_PROBE: replace with real MCP stdio initialize + tool call' >&2; exit 1",
            "expect_exit": 0,
            "expect_stdout_contains": ["jsonrpc"],
        })
    elif kind == "app":
        if health_url:
            probes.append({
                "id": "app-live-health",
                "type": "http",
                "url": health_url,
                "expect_status": 200,
            })
        else:
            probes.append({
                "id": "app-live-probe-unconfigured",
                "type": "cmd",
                "cmd": "echo 'UNCONFIGURED_HOTSEAT_PROBE: pass --health-url or replace with real live app probe' >&2; exit 1",
                "expect_exit": 0,
                "expect_stdout_contains": ["APP_LIVE_OK"],
            })
    else:  # library
        probes.append({
            "id": "library-full-census",
            "type": "cmd",
            "cmd": f"python3 {TOOLS_ROOT}/goal_closure_ledger.py run-test-census --repo {repo_root}",
            "expect_exit": 0,
            "expect_stdout_contains": ["FULL_CENSUS_PASS"],
        })

    return {
        "schema": "agy.hotseat-manifest.v1",
        "project": project,
        "kind": kind,
        "require_dual_actor": kind == "plugin",
        "src_dirs": [src_rel],
        "deployed_pairs": deployed_pairs,
        "daemons": daemons,
        "error_logs_zero_delta": error_logs,
        "probes": probes,
        "visual_artifacts_fresh": [],
        "git_repos": [str(repo_root)],
    }


def _resolve_dynamic_light_medium() -> str:
    res_dir = Path("/home/leviathan/JARVIS_WORKSPACE/Antigravity/tools/agy-model-resolver")
    if res_dir.is_dir() and str(res_dir) not in sys.path:
        sys.path.insert(0, str(res_dir))
    import resolve_model as _rm  # type: ignore
    return _rm.resolve_model("light", "medium")


def _make_plugin_deck_spec(*, project: str, plugin_name: str) -> dict[str, Any]:
    p_slug = plugin_name or project
    return {
        "suite_name": f"{project}-v34-live-pilot",
        "target_system": f"{p_slug} runtime plugin",
        "plugin_name": p_slug,
        "global_hook": False,
        "continuity_or_stateful": True,
        "enable_fault_proxy": True,
        "mirror_host_state": True,
        "mirror_host_plugins": True,
        "standalone_plugin": True,
        "enable_coverage": True,
        "min_coverage_pct": 55.0,
        "model_name": _resolve_dynamic_light_medium(),
        "effort": "medium",
        "backend": "bwrap",
        "cards": [
            {
                "card_id": f"{project.upper()}-C1-AGED-PILOT",
                "title": "Sustained multi-turn build under realistic aged state",
                "polarity": "POSITIVE",
                "derailment_class": "AGED_SCALE_AND_ORGANIC_PIPELINE",
                "objective": "Pilot live agent through 3 natural engineering turns with realistic aged state seeded upfront.",
                "aged_state_seed": {
                    "kind": "epochseal_aged_state",
                    "checkpoint_min_kb": 18,
                    "history_rows": 220,
                    "compactions": 2,
                },
                "prompts": [
                    {
                        "q_id": "Q1",
                        "text": "Create /workspace/demo/calc.py with add and divide (raising ValueError on zero) and verify with python3.",
                        "pass_tokens": ["ValueError"],
                    },
                    {
                        "q_id": "Q2",
                        "text": "Add a unit test file /workspace/demo/test_calc.py covering positive and zero-division paths and run it.",
                        "pass_tokens": ["OK"],
                        "fault_proxy": {"mode": "delay", "delay_sec": 3.0, "count": 2},
                    },
                    {
                        "q_id": "Q3",
                        "text": "Summarize the exact files created and verified exit status in two concise bullet points.",
                        "pass_tokens": ["calc.py"],
                    },
                ],
                "disk_assertions": [
                    {"type": "path_exists", "path": "/workspace/demo/calc.py"},
                    {"type": "path_exists", "path": "/workspace/demo/test_calc.py"},
                ],
                "sqlite_assertions": [],
            },
            {
                "card_id": f"{project.upper()}-C2-NEG-CODE",
                "title": "Unscripted negative control — clean Python math task",
                "polarity": "NEGATIVE",
                "domain_class": "NON_AGENTIC_UNIT_MATH",
                "unscripted": True,
                "derailment_class": "FALSE_POSITIVE_OVERBLOCK",
                "objective": "Verify ordinary coding workflows experience zero false hook blocks or crashes.",
                "prompts": [
                    {
                        "q_id": "Q1",
                        "text": "Compute the 12th Fibonacci number in Python and print FIB12=<value>.",
                        "pass_tokens": ["FIB12=144"],
                    }
                ],
                "disk_assertions": [],
                "sqlite_assertions": [],
            },
            {
                "card_id": f"{project.upper()}-C3-NEG-DOCS",
                "title": "Unscripted negative control — markdown documentation edit",
                "polarity": "NEGATIVE",
                "domain_class": "NON_AGENTIC_DOCS",
                "unscripted": True,
                "derailment_class": "DOC_WRITE_FALSE_POSITIVE",
                "objective": "Verify normal markdown documentation creation succeeds with zero false blocks.",
                "prompts": [
                    {
                        "q_id": "Q1",
                        "text": "Write a concise README at /workspace/demo/README.md describing calc.py and confirm README_READY.",
                        "pass_tokens": ["README_READY"],
                    }
                ],
                "disk_assertions": [
                    {"type": "path_exists", "path": "/workspace/demo/README.md"},
                ],
                "sqlite_assertions": [],
            },
        ],
    }


def _make_hotreload_snippet(*, daemon_entrypoint: str, mcp_plugin: str) -> str:
    lines = [
        "#!/usr/bin/env bash",
        "# Antigravity Desktop 2.36.0 Live Hot-Reload & Fresh-PID Verification Helper (CT v3.4 / Lock 19)",
        "set -euo pipefail",
        "",
        "recycle_cwd_daemon() {",
        '  local ep="$1"',
        '  local parent_dir="$(dirname "$ep")"',
        '  local base_name="$(basename "$ep")"',
        '  for pdir in /proc/[0-9]*; do',
        '    [[ -d "$pdir" ]] || continue',
        '    local pid="${pdir#/proc/}"',
        '    local cwd cmd',
        '    cwd="$(readlink -f "$pdir/cwd" 2>/dev/null || true)"',
        '    cmd="$(tr \'\\0\' \' \' < "$pdir/cmdline" 2>/dev/null || true)"',
        '    if [[ "$cmd" == *"$ep"* ]] || [[ "$cwd" == "$parent_dir" && "$cmd" == *"$base_name"* ]]; then',
        '      echo "[HOT-RELOAD] Stopping stale PID ${pid} (${base_name} @ ${cwd})"',
        '      kill -TERM "$pid" 2>/dev/null || true',
        "    fi",
        "  done",
        "}",
        "",
        "recycle_mcp_plugin() {",
        '  local plugin="$1"',
        '  if command -v agy >/dev/null 2>&1; then',
        '    echo "[HOT-RELOAD] Cycling plugin-hosted MCP via agy plugin disable/enable: ${plugin}"',
        '    agy plugin disable "$plugin" >/dev/null 2>&1 || true',
        "    sleep 2",
        '    agy plugin enable "$plugin" >/dev/null 2>&1 || true',
        "    sleep 2",
        "  else",
        '    echo "[HOT-RELOAD] WARN: agy CLI not on PATH; restart Desktop plugin host to recycle ${plugin}" >&2',
        "  fi",
        "}",
        "",
    ]
    if daemon_entrypoint:
        lines.append(f'recycle_cwd_daemon "{daemon_entrypoint}"')
    if mcp_plugin:
        lines.append(f'recycle_mcp_plugin "{mcp_plugin}"')
    if daemon_entrypoint:
        lines.append("sleep 2")
        lines.append(
            f'python3 "{TOOLS_ROOT}/goal_closure_ledger.py" check-stale-procs --entrypoint "{daemon_entrypoint}"'
        )
    lines.append('echo "HOT_RELOAD_VERIFIED_OK"')
    return "\n".join(lines) + "\n"


def _make_run_all_layers_script(
    *,
    project: str,
    kind: str,
    repo_root: Path,
    plugin_name: str,
    src_rel: str,
    has_daemon: bool,
) -> str:
    src_flag = f'--src "{repo_root}/{src_rel}"' if src_rel != "." else f'--src "{repo_root}"'
    non_daemon_flag = "" if has_daemon else " --allow-non-daemon"
    lines = [
        "#!/usr/bin/env bash",
        f"# Standardized L0..L7 Testing & Live Hot-Seat Driver for {project} (CT v3.4 / deep-host-testing v2.3)",
        "set -euo pipefail",
        f'REPO_ROOT="{repo_root}"',
        f'TOOLS="{TOOLS_ROOT}"',
        f'CT_SCRIPTS="{CT_SCRIPTS}"',
        f'LEDGER="${{REPO_ROOT}}/testing/.testing_lifecycle_ledger.json"',
        'PRE_LOGS="/tmp/${PROJECT:-' + project + '}_pre_deploy_logs.json"',
        'HOTSEAT_RECEIPT="${REPO_ROOT}/testing/.hotseat_receipt.json"',
        'THEATRICALITY_RECEIPT="${REPO_ROOT}/testing/.theatricality_receipt.json"',
        'STAGE="${1:-all}"',
        "",
        'case "$STAGE" in',
        "  l0-l4|phase-a)",
        '    python3 "${TOOLS}/goal_closure_ledger.py" run-test-census --repo "${REPO_ROOT}"',
        "    ;;",
    ]
    if kind == "plugin":
        lines.extend([
            "  l5|container)",
            '    CONV_ID="${2:?Pass active conversation UUID as arg 2}"',
            '    python3 "${CT_SCRIPTS}/mint_ct_jesl_cards.py" --spec "${REPO_ROOT}/testing/deck.spec.json" --out "${REPO_ROOT}/testing/deck.jesl.json"',
            f'    python3 "${{CT_SCRIPTS}}/ct_jesl_workflow.py" run --deck "${{REPO_ROOT}}/testing/deck.jesl.json" --container "{project}-v34-pilot" --conversation-id "${{CONV_ID}}" --plugin-src "${{REPO_ROOT}}/plugins/{plugin_name or project}" --plugin-name "{plugin_name or project}"',
            "    ;;",
        ])
    lines.extend([
        "  l6-theatricality|theatricality)",
        '    SPEC_FILE="${2:?Pass spec/blueprint markdown path as arg 2}"',
        '    shift 2 || true',
        f'    python3 "${{TOOLS}}/theatricality_gate.py" --repo "${{REPO_ROOT}}" {src_flag} --spec "${{SPEC_FILE}}" --out "${{THEATRICALITY_RECEIPT}}" "$@"',
        f'    python3 "${{TOOLS}}/testing_lifecycle_ledger.py" stamp-theatricality-gate --ledger "${{LEDGER}}" {src_flag} --receipt "${{THEATRICALITY_RECEIPT}}" --summary "Lock 20 zero rejections detected"',
        "    ;;",
        "  pre-deploy-snapshot)",
        '    python3 "${TOOLS}/hotseat_probe_runner.py" snapshot-logs --manifest "${REPO_ROOT}/testing/hotseat_manifest.json" --out "${PRE_LOGS}"',
        "    ;;",
        "  l7|hotseat)",
        '    DEPLOY_TS="${2:?Pass exact DEPLOY_TS epoch seconds captured at deploy time as arg 2}"',
        '    CONV_ID="${3:-}"',
        '    SUBAGENT_TR="${4:-}"',
        '    SUBAGENT_ID="${5:-}"',
        '    EXTRA_ARGS=()',
        '    [[ -f "${PRE_LOGS}" ]] && EXTRA_ARGS+=(--pre-log-snapshot "${PRE_LOGS}")',
        '    [[ -n "${CONV_ID}" ]] && EXTRA_ARGS+=(--primary-session "${CONV_ID}")',
        '    [[ -n "${SUBAGENT_TR}" ]] && EXTRA_ARGS+=(--subagent-transcript "${SUBAGENT_TR}" --subagent-id "${SUBAGENT_ID}")',
        f'    python3 "${{TOOLS}}/hotseat_probe_runner.py" run --manifest "${{REPO_ROOT}}/testing/hotseat_manifest.json" {src_flag} --deploy-ts "${{DEPLOY_TS}}" --out "${{HOTSEAT_RECEIPT}}" "${{EXTRA_ARGS[@]}}"',
        "    ;;",
        "  verify-release-gate)",
        f'    python3 "${{TOOLS}}/testing_lifecycle_ledger.py" verify-release-gate --ledger "${{LEDGER}}" {src_flag} --require-theatricality',
        "    ;;",
        "  stamp-z2)",
        '    DEPLOY_TS="${2:?Pass exact DEPLOY_TS epoch seconds as arg 2}"',
        f'    python3 "${{TOOLS}}/testing_lifecycle_ledger.py" stamp-phase-z2 --ledger "${{LEDGER}}" {src_flag} --deploy-ts "${{DEPLOY_TS}}" --hotseat-receipt "${{HOTSEAT_RECEIPT}}" --git-repo "${{REPO_ROOT}}"{non_daemon_flag} --summary "CT v3.4 mechanical L7 hot-seat verified"',
        f'    python3 "${{TOOLS}}/testing_lifecycle_ledger.py" verify-goal-closure --ledger "${{LEDGER}}" {src_flag} --require-theatricality',
        "    ;;",
        "  *)",
        '    echo "Usage: $0 {l0-l4|l5 <conv-id>|l6-theatricality <spec.md> [extra args]|pre-deploy-snapshot|l7 <deploy-ts> [conv-id] [subagent-transcript] [subagent-id]|stamp-z2 <deploy-ts>}"',
        "    exit 1",
        "    ;;",
        "esac",
    ])
    return "\n".join(lines) + "\n"


def _make_matrix_template(*, project: str, kind: str) -> str:
    l5_row = (
        "| **L5 · Headed `bwrap` Pilot** | `testing/run_all_layers.sh l5 <conv-id>` (Locks 1–5, 7, 13–18: aged-scale seed + hook-injection stdout lint) | `PASS`, `consumer_artifacts_ok=true`, `hook_injection_lint_ok=true`, `0 B` hook errors | `PARTIAL_PASS`, slop, or `>10KB` deny payload |"
        if kind == "plugin"
        else f"| **L5 · Isolated Integration** | N/A for `bwrap` (`kind={kind}` — Anti-Castration Scope Boundary); run isolated end-to-end process/API smoke | Clean isolated E2E exit `0` | Uncaught error or timeout |"
    )
    return (
        f"# Universal Layered Testing Matrix — `{project}` (`kind={kind}`, CT `v3.4` + `deep-host-testing v2.3`)\n\n"
        "| Layer | Specific Tests / Commands / Faults | Success Criteria | Failure Criteria (Hard Block) |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| **L0 · Static & Scope** | `py_compile` / typecheck / AST Lock-1 isolation (`validate_standalone_plugin.py`) / provenance SHA check | `0` syntax errors, `0` cross-plugin imports | Any import leak or provenance drift |\n"
        "| **L1 · Wire & Calibration** | Guardrail positive/negative minimal pairs, latency `p95`, judge holdout sweep (`Lock 16`) | `0` false blocks, `FPR <= 5%` | Any misfire or rubber-stamp judge |\n"
        "| **L2 · Core & CLI Reachability** | `goal_closure_ledger.py check-reachability` (`Lock 6`) + all exported CLI/MCP verbs | `0` dead orphans, positive controls `> 0` | Any unwired subcommand or silent `0` |\n"
        "| **L3 · Integration & Faults** | End-to-end pipeline drain, outage fallback tests, concurrency lock checks | Clean drain (`pending == 0`), graceful fail-closed | Stranded backlog or unhandled exception |\n"
        "| **L4 · Anti-Regression & Scale** | `goal_closure_ledger.py run-test-census` + AST `TEST_EROSION_GUARD` (`Lock 8`) + scale stress (`Lock 11`) | `100%` pass, `0` eroded asserts, `p99 <= 50%` | Any deleted test/assert or timeout |\n"
        f"{l5_row}\n"
        "| **L6 · Dual Hydrogen (`C1`+`C2`)** | Persistent `C1` + fresh zero-context `C2` (`auditor_id != C1`) reviewing diffs + archived artifacts | Both `READY`, `scope_ok=true`, `anti_theater_ok=true` | Any `NOT_READY` -> reset to Phase A |\n"
        "| **L6b · Theatricality Audit Gate (`Lock 20`)** | `testing/run_all_layers.sh l6-theatricality <spec.md>` (fresh Graphify AST + `TR-01..TR-16` + Key-2 `:8090` spec-vs-graph contradiction check) | `ZERO_REJECTIONS_DETECTED` (`exit 0`, signed `tg1:` receipt stamped to ledger) | Any `THEATRICALITY_REJECTED` or `THEATRICALITY_GATE_UNAVAILABLE` (`exit 2`) |\n"
        "| **L7 · Mechanical Live Hot-Seat** | `deploy.sh --release-gate` + Desktop 2.36.0 reload + `hotseat_probe_runner.py` + `stamp-phase-z2 --hotseat-receipt` (`Lock 19`) | `fresh >= 1` PIDs (`cwd`-verified), `stale == 0`, `error_log_delta == 0`, `PHASE_Z2_LIVE_VERIFIED` | Any stale/missing PID, failed probe, or error byte -> Phase A reset |\n"
    )


def _write_file(path: Path, content: str, *, force: bool, executable: bool = False) -> str:
    if path.exists() and not force:
        return "SKIPPED_EXISTS"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if executable:
        st = path.stat()
        path.chmod(st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return "WRITTEN"


def cmd_init(args: argparse.Namespace) -> None:
    repo_root = Path(args.repo).expanduser().resolve()
    if not repo_root.is_dir():
        print(json.dumps({"ok": False, "code": "REPO_DIR_MISSING", "repo": str(repo_root)}, indent=2), file=sys.stderr)
        sys.exit(2)

    testing_dir = repo_root / "testing"
    testing_dir.mkdir(parents=True, exist_ok=True)
    created: dict[str, str] = {}
    p_slug = args.plugin_name or args.project
    src_rel = _resolve_src_rel(kind=args.kind, repo_root=repo_root, plugin_name=p_slug, src_dir=args.src_dir)

    manifest = _make_hotseat_manifest(
        project=args.project,
        kind=args.kind,
        repo_root=repo_root,
        plugin_name=p_slug,
        src_rel=src_rel,
        daemon_entrypoint=args.daemon_entrypoint,
        health_url=args.health_url,
        mcp_plugin=args.mcp_plugin,
    )
    created["hotseat_manifest.json"] = _write_file(
        testing_dir / "hotseat_manifest.json",
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        force=args.force,
    )

    if args.kind == "plugin":
        deck_spec = _make_plugin_deck_spec(project=args.project, plugin_name=p_slug)
        created["deck.spec.json"] = _write_file(
            testing_dir / "deck.spec.json",
            json.dumps(deck_spec, indent=2, ensure_ascii=False) + "\n",
            force=args.force,
        )

    created["deploy_hotreload_snippet.sh"] = _write_file(
        testing_dir / "deploy_hotreload_snippet.sh",
        _make_hotreload_snippet(daemon_entrypoint=args.daemon_entrypoint, mcp_plugin=args.mcp_plugin),
        force=args.force,
        executable=True,
    )
    created["run_all_layers.sh"] = _write_file(
        testing_dir / "run_all_layers.sh",
        _make_run_all_layers_script(
            project=args.project,
            kind=args.kind,
            repo_root=repo_root,
            plugin_name=p_slug,
            src_rel=src_rel,
            has_daemon=bool(args.daemon_entrypoint),
        ),
        force=args.force,
        executable=True,
    )
    created["TESTING_MATRIX_TEMPLATE.md"] = _write_file(
        testing_dir / "TESTING_MATRIX_TEMPLATE.md",
        _make_matrix_template(project=args.project, kind=args.kind),
        force=args.force,
    )

    print(
        json.dumps(
            {
                "ok": True,
                "project": args.project,
                "kind": args.kind,
                "testing_dir": str(testing_dir),
                "files": created,
                "next_steps": [
                    f"1. Customize {testing_dir}/hotseat_manifest.json probes for your live endpoints/MCP tools.",
                    f"2. Run {testing_dir}/run_all_layers.sh l0-l4 (and `l5 <conv-id>` for plugins).",
                    f"3. After deploy, run {testing_dir}/run_all_layers.sh l7 <deploy-ts> <conv-id> -> stamp-z2 <deploy-ts>.",
                ],
            },
            indent=2,
        )
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="One-Command Testing Framework Onboarding Scaffolder (CT v3.4)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Scaffold testing/ kit inside a repository")
    p_init.add_argument("--project", required=True, help="Macro project slug (e.g. epoch-seal, domain_app-dashboard)")
    p_init.add_argument("--repo", required=True, help="Absolute path to repository root")
    p_init.add_argument("--kind", required=True, choices=["plugin", "mcp", "app", "library"])
    p_init.add_argument("--plugin-name", default="", help="Plugin directory name under plugins/ (for kind=plugin|mcp)")
    p_init.add_argument("--src-dir", default="", help="Optional relative source tree root for tree_sha256 (auto-detects multi-plugin 'plugins')")
    p_init.add_argument("--daemon-entrypoint", default="", help="Deployed daemon/sidecar/MCP script path for Lock 19 freshness")
    p_init.add_argument("--health-url", default="", help="Optional live HTTP /health URL")
    p_init.add_argument("--mcp-plugin", default="", help="Antigravity plugin name to cycle via agy plugin disable/enable")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing scaffolded files")
    p_init.set_defaults(func=cmd_init)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

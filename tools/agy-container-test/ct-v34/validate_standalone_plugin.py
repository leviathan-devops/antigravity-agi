#!/usr/bin/env python3
"""Lock 1 — Mechanical Standalone Plugin Isolation & Manifest Validator.

Refuses container boot (exit 2) if a standalone plugin:
  1. Lacks a valid plugin.json or hooks.json (when scripts exist)
  2. Imports ANY module owned by antigravity-swe-core or another sibling plugin
  3. Mixes forbidden legacy prefixes (e.g. --forbid-prefix sstgf)
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

HOST_PLUGINS_DIR = Path.home() / ".gemini/config/plugins"

# Well-known internal runtime modules owned by sibling core plugins that any OTHER
# standalone plugin MUST NEVER import across plugin boundaries (Lock 1).
FORBIDDEN_EXTERNAL_PLUGIN_MODS = {
    # Legacy monolith (strictly forbidden everywhere)
    "tdai_hook",
    "tdai_hot_gc",
    # Brain-1 TencentDB plugin (`tencentdb-memory`)
    "tdai_client",
    "tencentdb_client",
    "tencentdb_domain_router",
    "tencentdb_output_hooks",
    "tencentdb_state_store",
    "tencentdb_memory_hook",
    "domain_router",
    "tdai_output_hooks",
    # EpochSeal Continuity plugin (`epochseal-continuity`)
    "epoch_continuity",
    "context_telemetry",
    "epochseal_continuity_core",
    "epochseal_context_telemetry",
    "epochseal_hot_fact_gc",
    "epochseal_continuity_hook",
    "epochseal_stop_auditor",
    "epochseal_memory_http_bridge",
    # Paragon Enforcement plugin (`antigravity-swe-core`)
    "paragon_enforcement_hook",
    "role_gate",
    "verify_gate",
    "stop_reviewer",
    "lasme_lexicon",
    "lasme_systemone_hook_enforcement_kernel",
    "actor_store",
    "paragon_fsm",
    "paragon_plugin_owner_lock",
    "temporal_ticket_fsm",
    "jev_ticket",
    "hook_adapter",
    "memory_nudge",
    "system_one_judge",
    "au_kg_gate",
    "antigravity_threads",
}


def collect_local_modules(plugin_dir: Path) -> set[str]:
    mods: set[str] = set()
    for p in plugin_dir.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        mods.add(p.stem)
        rel = p.relative_to(plugin_dir)
        if len(rel.parts) >= 2:
            mods.add(rel.parts[0])
    return mods


def collect_sibling_plugin_modules(plugin_name: str) -> dict[str, str]:
    siblings: dict[str, str] = {}
    if not HOST_PLUGINS_DIR.is_dir():
        return siblings
    for plug in HOST_PLUGINS_DIR.iterdir():
        if not plug.is_dir() or plug.name == plugin_name:
            continue
        for p in plug.rglob("*.py"):
            if "__pycache__" in p.parts or "node_modules" in p.parts:
                continue
            siblings[p.stem] = plug.name
    return siblings


def validate_plugin(plugin_dir: Path, plugin_name: str, forbid_prefixes: list[str]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not plugin_dir.is_dir():
        return False, [f"MISSING_DIR: {plugin_dir}"]

    pj = plugin_dir / "plugin.json"
    if not pj.is_file():
        errors.append(f"MISSING_MANIFEST: {pj} (standalone plugin must declare plugin.json)")
    else:
        try:
            data = json.loads(pj.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not data.get("name"):
                errors.append(f"INVALID_PLUGIN_JSON: {pj} missing 'name'")
        except Exception as exc:
            errors.append(f"BAD_JSON:{pj}: {exc}")

    hj = plugin_dir / "hooks.json"
    if not hj.is_file():
        errors.append(f"MISSING_HOOKS_JSON: {hj} (standalone hook plugin must declare its own hooks.json)")
    else:
        try:
            hdata = json.loads(hj.read_text(encoding="utf-8"))
            if not isinstance(hdata, dict) or not hdata:
                errors.append(f"EMPTY_HOOKS_JSON: {hj}")
            raw_h = hj.read_text(encoding="utf-8")
            if "tdai_hook.py" in raw_h:
                errors.append(f"COUPLED_HOOK_ENTRY:{hj}: plugin '{plugin_name}' must NOT invoke deprecated tdai_hook.py")
        except Exception as exc:
            errors.append(f"BAD_JSON:{hj}: {exc}")

    local_mods = collect_local_modules(plugin_dir)
    sibling_mods = collect_sibling_plugin_modules(plugin_name)
    stdlib = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}

    py_files = sorted(p for p in plugin_dir.rglob("*.py") if "__pycache__" not in p.parts)
    for pf in py_files:
        rel = str(pf.relative_to(plugin_dir))
        for fp in forbid_prefixes:
            if fp and fp.lower() in pf.name.lower():
                errors.append(f"FORBIDDEN_PREFIX:{rel}: filename contains deprecated prefix '{fp}'")
        try:
            tree = ast.parse(pf.read_text(encoding="utf-8"), filename=str(pf))
        except SyntaxError as exc:
            errors.append(f"SYNTAX_ERROR:{rel}:{exc.lineno}: {exc.msg}")
            continue

        for node in ast.walk(tree):
            targets: list[tuple[str, int]] = []
            if isinstance(node, ast.Import):
                for alias in node.names:
                    targets.append((alias.name.split(".")[0], node.lineno))
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    targets.append((node.module.split(".")[0], node.lineno))
            for mod, lineno in targets:
                if mod in local_mods or mod in stdlib:
                    continue
                if mod in FORBIDDEN_EXTERNAL_PLUGIN_MODS:
                    errors.append(
                        f"CROSS_PLUGIN_IMPORT:{rel}:{lineno}: imports '{mod}' from antigravity-swe-core "
                        f"(standalone plugin '{plugin_name}' must have ZERO swe-core imports)"
                    )
                elif mod in sibling_mods:
                    errors.append(
                        f"CROSS_PLUGIN_IMPORT:{rel}:{lineno}: imports '{mod}' owned by sibling plugin '{sibling_mods[mod]}'"
                    )

    return len(errors) == 0, errors


def main() -> None:
    ap = argparse.ArgumentParser(description="Validate standalone plugin isolation before container boot.")
    ap.add_argument("--plugin-dir", required=True)
    ap.add_argument("--plugin-name", required=True)
    ap.add_argument("--forbid-prefix", action="append", default=[])
    args = ap.parse_args()

    ok, errs = validate_plugin(Path(args.plugin_dir).resolve(), args.plugin_name, args.forbid_prefix)
    print(json.dumps({"ok": ok, "plugin_name": args.plugin_name, "plugin_dir": str(Path(args.plugin_dir).resolve()), "errors": errs}, indent=2))
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()

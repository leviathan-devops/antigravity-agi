#!/usr/bin/env python3
"""Mechanical surface-completeness & ASCII-law audit for show-me / engineering-report drafts.

Exits 0 ONLY when 100% of load-bearing components from every supplied manifest
(hooks.json, CLI verbs, MCP schemas, container gauntlet cards) appear accurately
in the draft (including inside ASCII diagrams for hook events), container TUI
evidence is present when --container-dir is given, and all ASCII diagrams obey
the <=76-col box law with E>=1 edges. Exits 2 on ANY omission or violation.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

HOOK_EVENT_NAMES = {
    "SessionStart",
    "PreInvocation",
    "PreToolUse",
    "PostToolUse",
    "PostInvocation",
    "Stop",
    "PreCompact",
    "UserPromptSubmit",
}


def extract_hooks_from_json(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    found: set[str] = set()

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in HOOK_EVENT_NAMES and v:
                    found.add(k)
                else:
                    walk(v)
        elif isinstance(obj, list):
            for it in obj:
                walk(it)

    walk(data)
    return sorted(found)


def extract_cli_verbs(path: Path) -> list[str]:
    txt = path.read_text(encoding="utf-8", errors="replace")
    verbs: set[str] = set()
    # TypeScript / JS switch or if (cmd === "verb")
    for m in re.finditer(r'(?:cmd\s*===|case)\s*["\']([a-z][a-z0-9_-]{1,40})["\']', txt):
        verbs.add(m.group(1))
    # Python argparse subparsers.add_parser("verb")
    for m in re.finditer(r'add_parser\(\s*["\']([a-z][a-z0-9_-]{1,40})["\']', txt):
        verbs.add(m.group(1))
    return sorted(verbs)


def extract_mcp_tools(mcp_dir: Path) -> list[str]:
    tools: set[str] = set()
    for p in sorted(mcp_dir.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            name = d.get("name")
            if isinstance(name, str) and name.strip():
                tools.add(name.strip())
                continue
        except Exception:
            pass
        tools.add(p.stem)
    return sorted(tools)


def extract_fenced_blocks(text: str) -> list[tuple[int, int, str, list[tuple[int, str]]]]:
    lines = text.splitlines()
    blocks: list[tuple[int, int, str, list[tuple[int, str]]]] = []
    in_b = False
    lang = ""
    cur: list[tuple[int, str]] = []
    start = 0
    for idx, line in enumerate(lines, 1):
        if line.startswith("```"):
            if not in_b:
                in_b = True
                lang = line[3:].strip().lower()
                cur = []
                start = idx
            else:
                blocks.append((start, idx, lang, cur))
                in_b = False
        elif in_b:
            cur.append((idx, line))
    return blocks


def is_diagram_block(lang: str, bl: list[tuple[int, str]]) -> bool:
    if lang in ("json", "bash", "sh", "python", "py", "ts", "typescript", "js", "sql", "yaml", "markdown", "md"):
        return False
    joined = "\n".join(l for _, l in bl)
    if "════ TUI SCREEN" in joined or "════ END SCREEN" in joined:
        return False
    return any(c in joined for c in "┌┐└┘│─├┤┬┴┼")


def audit_ascii_blocks(blocks: list[tuple[int, int, str, list[tuple[int, str]]]]) -> tuple[int, list[str]]:
    errors: list[str] = []
    diagram_count = 0
    for s, e, lang, bl in blocks:
        if not is_diagram_block(lang, bl):
            continue
        diagram_count += 1
        maxw = max((len(l) for _, l in bl), default=0)
        if maxw > 76:
            over = [i for i, l in bl if len(l) > 76]
            errors.append(f"ASCII_OVER_76: block L{s}-L{e} maxw={maxw} lines={over[:5]}")
        plain = [i for i, l in bl if re.search(r"(\+--+|\|.*\|)", l)]
        if plain:
            errors.append(f"ASCII_PLAIN_BOX: block L{s}-L{e} lines={plain[:5]}")
        has_edge = any(any(c in l for c in "▼▲►◄├─└┴┬┼") for _, l in bl)
        if not has_edge:
            errors.append(f"ASCII_ZERO_EDGES: block L{s}-L{e} E=0 (boxed list, not a diagram)")
    return diagram_count, errors


def audit_container_dir(cdir: Path, draft_text: str) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    info: dict[str, Any] = {"container_dir": str(cdir), "cards_expected": [], "cards_missing": []}
    wf_path = cdir / "jesl_workflow_state.json"
    if not wf_path.exists():
        errors.append(f"CONTAINER_STATE_MISSING: {wf_path}")
        return info, errors
    wf = json.loads(wf_path.read_text(encoding="utf-8"))
    results = wf.get("results") or []
    for r in results:
        cid = str(r.get("card_id") or "")
        if not cid:
            continue
        info["cards_expected"].append(cid)
        # Accept either full card_id or short prefix like ES6-C1
        short = "-".join(cid.split("-")[:2])
        if cid not in draft_text and short not in draft_text:
            info["cards_missing"].append(cid)
    if info["cards_missing"]:
        errors.append(f"CONTAINER_CARDS_OMITTED: {info['cards_missing']}")
    if "════ TUI SCREEN" not in draft_text:
        errors.append("CONTAINER_TUI_SCREEN_MISSING: draft lacks verbatim '════ TUI SCREEN' frame per /container-tui-session-log")
    return info, errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Mechanical completeness & ASCII audit for show-me / engineering-report drafts.")
    ap.add_argument("--draft", required=True, help="Path to markdown report or saved draft text")
    ap.add_argument("--hooks-json", action="append", default=[], help="Path to hooks.json manifest (repeatable)")
    ap.add_argument("--cli", action="append", default=[], help="Path to CLI entrypoint file to extract subcommands (repeatable)")
    ap.add_argument("--mcp-dir", action="append", default=[], help="Path to MCP schema directory to extract tools (repeatable)")
    ap.add_argument("--require-token", action="append", default=[], help="Additional mandatory component/symbol name (repeatable)")
    ap.add_argument("--container-dir", default="", help="Optional agy-ct container dir to verify verbatim TUI screen + all cards")
    ap.add_argument("--require-hooks-in-diagram", action="store_true", default=True,
                    help="Require every hooks.json event to appear INSIDE an ASCII diagram block (default: True)")
    ap.add_argument("--no-require-hooks-in-diagram", action="store_false", dest="require_hooks_in_diagram")
    args = ap.parse_args()

    draft_path = Path(args.draft)
    if not draft_path.exists():
        print(f"FAIL: draft file not found: {draft_path}", file=sys.stderr)
        return 2
    draft_text = draft_path.read_text(encoding="utf-8")
    blocks = extract_fenced_blocks(draft_text)
    diagram_blocks = [
        (s, e, "\n".join(l for _, l in bl))
        for s, e, lang, bl in blocks
        if is_diagram_block(lang, bl)
    ]

    failures: list[str] = []
    report: dict[str, Any] = {"draft": str(draft_path), "hooks": {}, "cli": {}, "mcp": {}, "ascii": {}}

    # 1. Hooks manifest completeness (per hooks.json: at least ONE single diagram must cover 100% of its hooks!)
    per_manifest_hooks: list[dict[str, Any]] = []
    all_hooks_seen = False
    for hp in args.hooks_json:
        p = Path(hp)
        if not p.exists():
            failures.append(f"MANIFEST_MISSING: {hp}")
            continue
        hooks = extract_hooks_from_json(p)
        if hooks:
            all_hooks_seen = True
        missing_in_draft = [h for h in hooks if h not in draft_text]
        best_missing: list[str] = list(hooks)
        best_block = None
        for s, e, dtxt in diagram_blocks:
            miss = [h for h in hooks if h not in dtxt]
            if len(miss) < len(best_missing):
                best_missing = miss
                best_block = f"L{s}-L{e}"
        entry = {
            "manifest": str(p),
            "expected": hooks,
            "missing_in_draft": missing_in_draft,
            "best_single_diagram": best_block,
            "missing_in_best_single_diagram": best_missing if args.require_hooks_in_diagram else [],
        }
        per_manifest_hooks.append(entry)
        if missing_in_draft:
            failures.append(f"OMITTED_HOOK_IN_DRAFT ({p.name}): {missing_in_draft}")
        if args.require_hooks_in_diagram and best_missing:
            failures.append(
                f"OMITTED_HOOK_IN_SINGLE_DIAGRAM ({p.name}, best={best_block}): {best_missing}"
            )
    report["hooks"] = per_manifest_hooks

    # 2. CLI verb completeness
    all_verbs: list[str] = []
    for cp in args.cli:
        p = Path(cp)
        if not p.exists():
            failures.append(f"CLI_MISSING: {cp}")
            continue
        all_verbs.extend(extract_cli_verbs(p))
    all_verbs = sorted(set(all_verbs))
    missing_verbs = [v for v in all_verbs if v not in draft_text]
    report["cli"] = {"expected": all_verbs, "missing": missing_verbs}
    if missing_verbs:
        failures.append(f"OMITTED_CLI_VERBS: {missing_verbs}")

    # 3. MCP tool completeness
    all_mcp: list[str] = []
    for md in args.mcp_dir:
        p = Path(md)
        if not p.is_dir():
            failures.append(f"MCP_DIR_MISSING: {md}")
            continue
        all_mcp.extend(extract_mcp_tools(p))
    all_mcp = sorted(set(all_mcp))
    missing_mcp = [t for t in all_mcp if t not in draft_text]
    report["mcp"] = {"expected": all_mcp, "missing": missing_mcp}
    if missing_mcp:
        failures.append(f"OMITTED_MCP_TOOLS: {missing_mcp}")

    # 4. Extra required tokens
    missing_req = [t for t in args.require_token if t not in draft_text]
    if missing_req:
        failures.append(f"OMITTED_REQUIRED_TOKENS: {missing_req}")

    # 5. Container TUI & card completeness
    if args.container_dir:
        cinfo, cerrs = audit_container_dir(Path(args.container_dir), draft_text)
        report["container"] = cinfo
        failures.extend(cerrs)

    # 6. ASCII box-law audit
    diag_cnt, ascii_errs = audit_ascii_blocks(blocks)
    report["ascii"] = {"diagram_blocks": diag_cnt, "errors": ascii_errs}
    if all_hooks_seen and diag_cnt == 0:
        failures.append("NO_ASCII_DIAGRAM_FOUND: manifest hooks supplied but 0 box-drawing diagrams found")
    failures.extend(ascii_errs)

    report["failures"] = failures
    report["verdict"] = "PASS" if not failures else "FAIL"
    print(json.dumps(report, indent=2))
    print(f"SHOW_ME_AUDIT: {report['verdict']} (failures={len(failures)}) [EXIT={0 if not failures else 2}]")
    return 0 if not failures else 2


if __name__ == "__main__":
    raise SystemExit(main())

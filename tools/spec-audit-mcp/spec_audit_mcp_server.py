#!/usr/bin/env python3
"""First-class spec-audit MCP server for Google Antigravity.

Wraps ~/.omp/agent/bin/spec-audit-generic.ts (GS-1..GS-8 mechanical spec gates)
so any Antigravity session or subagent can gate specs/blueprints/goal-pins before dispatch.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from mcp.server.fastmcp import FastMCP

BUN_BIN = os.environ.get("BUN_BIN", os.environ.get("BUN_BIN", os.path.expanduser("~/.bun/bin/bun")))
AUDIT_SCRIPT = os.environ.get(
    "SPEC_AUDIT_SCRIPT", str(Path(__file__).resolve().parent / "spec-audit-generic.ts")
)

mcp = FastMCP(
    "spec-audit",
    instructions=(
        "Mechanical spec gate (GS-1..GS-8): audits specs, blueprints, and goal-pins for liveness criteria, "
        "non-stub proof, mission-noun coverage, test-shape freeze, battery-only detection, checklist liveness, "
        "translation diff, and class declaration. A REJECTED spec must not be dispatched."
    ),
)


@mcp.tool()
def spec_audit(spec_path: str, root: str = "", nouns: str = "") -> str:
    """Run GS-1..GS-8 mechanical spec gates against a spec/blueprint/goal-pin markdown file."""
    if not Path(BUN_BIN).exists():
        return f"SPEC_AUDIT_MISSING: bun not found at {BUN_BIN}"
    if not Path(AUDIT_SCRIPT).exists():
        return f"SPEC_AUDIT_MISSING: audit script not found at {AUDIT_SCRIPT}"

    sp = str(Path(spec_path).expanduser().resolve())
    if sp.startswith("-"):
        return "SPEC_AUDIT_BAD_PATH: spec_path cannot start with '-'"

    cmd = [BUN_BIN, AUDIT_SCRIPT, sp]
    if root.strip():
        cmd.extend(["--root", str(Path(root).expanduser().resolve())])
    if nouns.strip():
        cmd.extend(["--nouns", nouns.strip()])

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        combined = "\n".join(x for x in (out, err) if x)
        return combined or f"SPEC-AUDIT: exit={proc.returncode}"
    except subprocess.TimeoutExpired:
        return "SPEC-AUDIT: BLOCKED (timeout after 30s)"
    except Exception as exc:
        return f"SPEC-AUDIT: BLOCKED ({exc})"


if __name__ == "__main__":
    mcp.run(transport="stdio")

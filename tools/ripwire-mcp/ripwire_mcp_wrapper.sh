#!/usr/bin/env bash
# Persistent ripwire MCP stdio launcher for Google Antigravity.
# Resolves the git root of CWD (or CWD itself) as the initial warm index;
# every ripwire MCP tool also accepts explicit `path` / `paths` per call.
set -euo pipefail
BIN="${RIPWIRE_BIN:-$HOME/.local/bin/ripwire}"
ROOT="${AGY_RIPWIRE_ROOT:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
exec "${BIN}" "${ROOT}" --mcp

#!/usr/bin/env python3
"""rule_hygiene_lint.py — Mechanical AP-01 Gate for Antigravity Inference-Fuel Rule Stack.

Enforces EPOCH_SEAL_AND_ANTIVIRUS_OVERHAUL_BLUEPRINT_v1.0.md §11 AP-01:
  - Combined managed Antigravity rule bytes <= 18,000 B (prevents context/attention bloat)
  - Combined ALL-CAPS prohibition count <= 12 (prevents HR compliance timidity)
  - Zero duplicated Warhead headings across managed rule files

Exit 0 = PASS, Exit 1 = FAIL (prints exact violating file and token counts).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MANAGED_RULES = [
    Path("~/.gemini/config/AGENTS.md").expanduser(),
    Path("~/.gemini/config/GEMINI.md").expanduser(),
    Path("~/.gemini/config/plugins/antigravity-swe-core/rules/AGENTS.md").expanduser(),
    Path("~/Workspace/.agents/rules/00-antigravity-swe-laws.md").expanduser(),
]

MAX_TOTAL_BYTES = 8_000
MAX_ALLCAPS_PROHIBITIONS = 6
NEG_RE = re.compile(
    r"\b(NEVER|FORBIDDEN|MUST|STOP|REFUSED|BLOCK|MANDATORY|HARD-BLOCK|TERMINATABLE|VIOLATE|STRICTLY|ZERO)\b"
)
WARHEAD_RE = re.compile(r"(?im)^#+\s*WARHEAD\s+\d+\b")


def main() -> int:
    total_bytes = 0
    total_prohib = 0
    warhead_seen: dict[str, list[str]] = {}
    failures: list[str] = []

    print("=== ANTIGRAVITY RULE HYGIENE LINT (AP-01) ===")
    for p in MANAGED_RULES:
        if not p.exists():
            failures.append(f"MISSING_RULE_FILE: {p}")
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        b = len(txt.encode("utf-8"))
        negs = NEG_RE.findall(txt)
        total_bytes += b
        total_prohib += len(negs)
        for m in WARHEAD_RE.findall(txt):
            k = re.sub(r"\s+", " ", m.strip().upper())
            warhead_seen.setdefault(k, []).append(str(p))
        print(f"  {b:6d} B (~{b // 4:4d} tok) | {len(negs):2d} ALL-CAPS prohibitions | {p}")

    dupes = {k: v for k, v in warhead_seen.items() if len(v) > 1}
    print(f"  TOTAL: {total_bytes} B (~{total_bytes // 4} tok) | {total_prohib} ALL-CAPS prohibitions | dupes={len(dupes)}")

    if total_bytes > MAX_TOTAL_BYTES:
        failures.append(f"RULE_BLOAT_EXCEEDED: {total_bytes} B > {MAX_TOTAL_BYTES} B")
    if total_prohib > MAX_ALLCAPS_PROHIBITIONS:
        failures.append(f"PROHIBITION_BLOAT_EXCEEDED: {total_prohib} > {MAX_ALLCAPS_PROHIBITIONS}")
    if dupes:
        failures.append(f"DUPLICATE_WARHEAD_PROSE: {dupes}")

    if failures:
        for f in failures:
            print(f"FAIL {f}")
        return 1
    print("RULE_HYGIENE_LINT: PASS (0 failures)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

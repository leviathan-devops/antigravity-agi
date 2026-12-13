#!/usr/bin/env python3
"""Box law: every line inside an untagged ``` fence (a diagram) is <= 76 display columns.
Tagged fences (```json, ```ts ...) are data, not diagrams, and are skipped.
Usage: check_ascii_width.py FILE.md [MAX]   exit 0 = pass, 1 = violations (listed)."""
import re, sys, unicodedata
def width(s): return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)
path, mx = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 76
bad, inside, diagram = [], False, False
for n, line in enumerate(open(path, encoding="utf-8"), 1):
    if line.startswith("```"):
        if not inside: diagram = line.strip() == "```"
        inside = not inside; continue
    if inside and diagram and width(line.rstrip("\n")) > mx: bad.append((n, width(line.rstrip("\n"))))
for n, w in bad: print(f"{path}:{n}: {w} cols > {mx}")
print(f"{'FAIL' if bad else 'PASS'} {len(bad)} over-width fence lines")
sys.exit(1 if bad else 0)

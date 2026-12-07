#!/usr/bin/env python3
"""validate_bug_report.py — Mechanical Gate for the `bug-report` Skill (Tiers 1, 2, 3).

Usage:
  python3 validate_bug_report.py <report.md> [--tier 1|2|3] [--skip-path-exists]
  python3 validate_bug_report.py --selftest

Exit codes:
  0 = BUG_REPORT_PASS
  1 = BUG_REPORT_REJECTED (every violation named with line number)
  2 = CLI usage error
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

BLAME_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\b(?:the\s+)?(?:model|llm|ai|agent)\s+(?:is|was)\s+(?:stupid|lazy|careless|malicious|dumb)\b", "BLAME_MODEL_QUALITY"),
    (r"\b(?:just\s+)?be\s+more\s+careful\b", "BLAME_TRY_HARDER"),
    (r"\broot\s+cause\s*[:\-]\s*(?:the\s+)?(?:environment|platform)\s+(?:is|was)\s+broken\b", "BLAME_ENVIRONMENT"),
    (r"\btry\s+harder\s+next\s+time\b", "BLAME_TRY_HARDER"),
)

PLAIN_BOX_RE = re.compile(r"(?:\+[-=]{3,}\+|-->|<--)")
BOX_CHAR_RE = re.compile(r"[┌┐└┘├┤┬┴┼─│▼▲►◄→←]")
FILE_URI_RE = re.compile(r"file://(/[^)#\s]+)")
FILE_LINE_RE = re.compile(r"(?:[\w./-]+\.(?:py|ts|tsx|js|mjs|sh|json|yaml|yml|md|sql|go|rs)(?::\d+|#L\d+))")


class Rejections:
    def __init__(self) -> None:
        self.items: list[tuple[str, int, str]] = []

    def add(self, code: str, line: int, detail: str) -> None:
        self.items.append((code, line, detail.strip()[:140]))

    def failed(self) -> bool:
        return bool(self.items)


def _detect_tier(text: str, cli_tier: int | None) -> int:
    if cli_tier in (1, 2, 3):
        return cli_tier
    m = re.search(r"(?im)^\s*[-*]?\s*\*\*Tier:?\*\*\s*`?([123])`?", text)
    if m:
        return int(m.group(1))
    if re.search(r"(?i)12-rung|containment\s+ladder|jesl|warhead\s+card", text):
        return 3
    if re.search(r"(?i)5-why|verbatim\s+operator", text):
        return 2
    return 1


def _extract_fences(lines: list[str]) -> list[tuple[str, int, list[str]]]:
    out: list[tuple[str, int, list[str]]] = []
    in_f = False
    lang = ""
    start = 0
    buf: list[str] = []
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if s.startswith("```"):
            if not in_f:
                in_f = True
                lang = s[3:].strip().lower()
                start = i
                buf = []
            else:
                out.append((lang, start, buf))
                in_f = False
        elif in_f:
            buf.append(raw)
    return out


def validate_text(text: str, *, tier: int | None = None, check_paths: bool = True, label: str = "report.md") -> tuple[int, str]:
    lines = text.splitlines()
    eff_tier = _detect_tier(text, tier)
    rej = Rejections()

    # 1. Header provenance checks
    head = "\n".join(lines[:25])
    if not re.search(r"(?i)Report\s+ID|Incident\s+ID", head):
        rej.add("MISSING_REPORT_ID", 1, "Header missing Report ID / Incident ID")
    if not re.search(r"(?i)Severity", head):
        rej.add("MISSING_SEVERITY", 1, "Header missing Severity (P0..P3 / CRIT..LOW)")
    if not re.search(r"(?i)Parity|SHA|@ `[0-9a-f]{6,}`|@ [0-9a-f]{6,}|Commit", head):
        rej.add("MISSING_REPO_PARITY", 1, "Header missing repo SHA / live-host parity check")
    if not re.search(r"(?i)Mutation\s+Status|READ-ONLY|Code\s+Mutation|Audit\s+Policy", head):
        rej.add("MISSING_MUTATION_STATUS", 1, "Header missing explicit Mutation Status (e.g., READ-ONLY AUDIT)")

    # 2. Zero blame language (outside quoted anti-pattern examples)
    for i, ln in enumerate(lines, 1):
        if "BANNED" in ln.upper() or "NEVER" in ln.upper():
            continue
        for pat, code in BLAME_PATTERNS:
            if re.search(pat, ln, re.I):
                rej.add(code, i, f"Blame phrasing banned: {ln}")
                break

    # 3. Exact file:line anchors + verify file:// links exist on disk
    anchors = FILE_LINE_RE.findall(text)
    if len(anchors) < 1:
        rej.add("MISSING_FILE_LINE_ANCHOR", 0, "Zero exact file:line code anchors found")

    if check_paths:
        for i, ln in enumerate(lines, 1):
            for m in FILE_URI_RE.finditer(ln):
                p = m.group(1)
                if "/abs/path/" in p or "<" in p:
                    continue
                if not os.path.exists(p):
                    rej.add("PHANTOM_FILE_LINK", i, f"file:// link target does not exist on disk: {p}")

    # 4. Live schema / runtime contract verification (§2)
    if not re.search(r"(?i)schema|PRAGMA\s+table_info|/health|runtime\s+contract|hardware|stdout\s+cap", text):
        rej.add("MISSING_SCHEMA_CONTRACT_CHECK", 0, "Missing verified live schema / runtime contract check (§2)")

    # 5. Copy-paste reproducer + observed vs expected (§3)
    fences = _extract_fences(lines)
    has_shell_repro = any(lang in ("bash", "sh", "zsh", "shell", "python", "py") and len(buf) >= 1 for lang, _, buf in fences)
    has_obs_exp = bool(re.search(r"(?i)observed", text) and re.search(r"(?i)expected", text))
    if not (has_shell_repro and has_obs_exp):
        rej.add("MISSING_REPRODUCER", 0, "Missing executable copy-paste reproducer block with Observed + Expected output (§3)")

    # 6. Anti-overcorrection negative controls (`MUST STILL ALLOW`)
    neg_hits = re.findall(r"(?i)negative\s+control|must\s+(?:still\s+)?allow|hard\s+negative|anti-castration|anti-overcorrection", text)
    if len(neg_hits) < 2:
        rej.add("MISSING_NEGATIVE_CONTROLS", 0, "Missing mandatory Anti-Overcorrection Negative Controls (`MUST STILL ALLOW`)")

    # 7. Silent-swallow / sibling blast-radius sweep
    if not re.search(r"(?i)blast[- ]radius|silent[- ]swallow|sibling|counterfactual|sweep", text):
        rej.add("MISSING_SWEEP", 0, "Missing cross-layer blast-radius / sibling silent-swallow sweep")

    # 8. Named residuals (what was NOT tested)
    if not re.search(r"(?i)named\s+residual|not\s+tested|unverified|not\s+yet\s+(?:tested|swept|measured)", text):
        rej.add("MISSING_NAMED_RESIDUALS", 0, "Missing Named Residuals section listing what was NOT tested")

    # 9. ASCII diagram hygiene (<=76 cols, Unicode box-drawing only)
    max_diag_w = 0
    diag_count = 0
    for lang, start_ln, buf in fences:
        blk = "\n".join(buf)
        if lang in ("", "text", "ascii", "diagram", "box") and BOX_CHAR_RE.search(blk):
            diag_count += 1
            for off, dl in enumerate(buf, 1):
                w = len(dl.rstrip())
                if w > max_diag_w:
                    max_diag_w = w
                if w > 76:
                    rej.add("DIAGRAM_WIDTH_OVERFLOW", start_ln + off, f"ASCII diagram line width {w} > 76 cols")
                    break
                if PLAIN_BOX_RE.search(dl):
                    rej.add("PLAIN_ASCII_BOX_BANNED", start_ln + off, "Plain ASCII +---+/--> found in diagram; use Unicode ┌─┐│└┘├┤┬┴┼▼►")
                    break

    # 10. Tier 2+ gates
    if eff_tier >= 2:
        if not re.search(r"(?i)verbatim|ground\s+truth\s+`?x`?|step_index", text):
            rej.add("T2_MISSING_VERBATIM_LEDGER", 0, "Tier 2+ requires Verbatim Operator Instruction Ledger (`step_index` / quotes)")
        if not re.search(r"(?i)5-why|why\s+1|why\s+5", text):
            rej.add("T2_MISSING_5WHY", 0, "Tier 2+ requires a 5-Why causal chain to the system mechanism")

    # 11. Tier 3 full forensic autopsy gates
    if eff_tier >= 3:
        if not re.search(r"(?i)12-rung|containment\s+ladder", text):
            rej.add("T3_MISSING_CONTAINMENT_LADDER", 0, "Tier 3 requires the 12-Rung Containment Ladder (`WHY-ALLOWED`)")
        if diag_count < 1:
            rej.add("T3_MISSING_ASCII_DIAGRAM", 0, "Tier 3 requires >=1 Unicode <=76-col ASCII failure/RCA diagram")

        # Validate JSON blocks for calibration corpus (with positive + negative + unseen generalization) & JESL card
        json_objs: list[dict] = []
        for lang, start_ln, buf in fences:
            if lang == "json":
                raw_blk = "\n".join(buf)
                try:
                    parsed = json.loads(raw_blk)
                    if isinstance(parsed, dict):
                        json_objs.append(parsed)
                except Exception as exc:
                    if re.search(r'"(?:corpus_id|failure_class|questions|thresholds|enforcement|cases)"', raw_blk):
                        rej.add("T3_INVALID_JSON_BLOCK", start_ln, f"Malformed corpus/warhead JSON block: {exc}")

        has_corpus = False
        has_corpus_neg = False
        has_warhead = False
        for obj in json_objs:
            if "cases" in obj and isinstance(obj["cases"], list):
                has_corpus = True
                if any(isinstance(c, dict) and c.get("label") is False for c in obj["cases"]):
                    has_corpus_neg = True
            if "questions" in obj and isinstance(obj["questions"], dict):
                has_warhead = True
                for qname, qdef in obj["questions"].items():
                    if isinstance(qdef, dict) and str(qdef.get("type", "")).lower() == "rank":
                        rej.add("T3_UNSUPPORTED_RANK_PRIMITIVE", 0, f"JESL question {qname} uses unsupported `:8090` primitive `rank`")
        if not (has_corpus and has_corpus_neg):
            rej.add("T3_MISSING_CALIBRATION_CORPUS", 0, "Tier 3 requires a valid JSON calibration corpus block with both positive (label:true) and hard-negative (label:false) cases")
        if not has_warhead:
            rej.add("T3_MISSING_JESL_WARHEAD_CARD", 0, "Tier 3 requires a valid JSON JESL V2 warhead card block (`questions` + `thresholds` + `enforcement`)")

    stats = (
        f"tier={eff_tier}, lines={len(lines)}, anchors={len(anchors)}, "
        f"neg_controls={len(neg_hits)}, diagrams={diag_count}, max_diag_w={max_diag_w}/76"
    )
    if rej.failed():
        body = [f"BUG_REPORT_REJECTED: {label} ({stats}, {len(rej.items)} rejections)"]
        for code, ln, det in rej.items:
            body.append(f"  REJECT {code} @L{ln}: {det}")
        return 1, "\n".join(body)
    return 0, f"BUG_REPORT_PASS: {label} ({stats})"


def run_selftest() -> int:
    skill_root = Path(__file__).resolve().parent.parent
    t1 = skill_root / "assets" / "bug-report-tier1-template.md"
    t3 = skill_root / "assets" / "bug-report-tier3-template.md"
    failures = 0

    for path, tier in ((t1, 1), (t3, 3)):
        rc, msg = validate_text(path.read_text(encoding="utf-8"), tier=tier, check_paths=True, label=path.name)
        print(msg)
        if rc != 0:
            failures += 1

    # Negative fixture 1: blame language + missing negative controls + missing reproducer
    neg_blame = "# Bad Report\n- Report ID: X\n- Severity: P1\nThe model was lazy and just be more careful next time.\n"
    rc1, msg1 = validate_text(neg_blame, tier=1, check_paths=False, label="neg-blame.md")
    if rc1 == 0:
        print("SELFTEST_FAIL: neg-blame.md unexpectedly passed")
        failures += 1
    else:
        print(f"selftest ok: neg-blame.md rejected ({msg1.splitlines()[0]})")

    # Negative fixture 2: Tier 3 with unsupported `:8090` `rank` primitive + >76 col diagram
    neg_rank = t3.read_text(encoding="utf-8").replace('"type": "noul"', '"type": "rank"').replace(
        "│ TRIGGER        <Proximate condition exposing latent defect>            │",
        "│ TRIGGER        " + "X" * 70 + " │",
    )
    rc2, msg2 = validate_text(neg_rank, tier=3, check_paths=False, label="neg-rank-and-width.md")
    if rc2 == 0 or "T3_UNSUPPORTED_RANK_PRIMITIVE" not in msg2 or "DIAGRAM_WIDTH_OVERFLOW" not in msg2:
        print(f"SELFTEST_FAIL: neg-rank-and-width.md missed expected rejections:\n{msg2}")
        failures += 1
    else:
        print("selftest ok: neg-rank-and-width.md rejected (rank + >76 col caught)")

    print("SELFTEST_PASS" if failures == 0 else f"SELFTEST_FAIL ({failures} failures)")
    return 0 if failures == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate an engineering/forensic bug report against the bug-report skill contract.")
    ap.add_argument("path", nargs="?", help="Path to bug report markdown file")
    ap.add_argument("--tier", type=int, choices=(1, 2, 3), default=None, help="Enforce specific tier (1=Surgical, 2=Cross-Layer, 3=Forensic Autopsy)")
    ap.add_argument("--skip-path-exists", action="store_true", help="Skip checking whether file:// links exist on disk")
    ap.add_argument("--selftest", action="store_true", help="Run built-in positive and negative validator selftests")
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()
    if not args.path:
        ap.print_help()
        return 2
    p = Path(args.path)
    if not p.is_file():
        print(f"BUG_REPORT_REJECTED: file not found: {p}")
        return 1
    rc, msg = validate_text(p.read_text(encoding="utf-8"), tier=args.tier, check_paths=not args.skip_path_exists, label=p.name)
    print(msg)
    return rc


if __name__ == "__main__":
    sys.exit(main())

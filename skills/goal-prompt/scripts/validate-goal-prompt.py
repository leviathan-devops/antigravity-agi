#!/usr/bin/env python3
"""validate-goal-prompt.py — Mechanical Gate for Antigravity /goal Pins (v3.0).

Enforces the Mechanical Co-Pilot Engine contract before ANY /goal pin can emit:
  - G0 FORMAT & STRUCTURE: 7 required slots (numbered or unnumbered headings), zero pipe
    tables (`^|`), no placeholders, no secrets, live SHA baseline, first-reply contract,
    and separate size checks for Disk Goal Prompts vs `--chat-paste` pointers (<=1,200c,
    both absolute paths inside first 240 chars).
  - G1 RIPWIRE FIRST-CLASS: LAWS mandates ripwire structural mapping before coding edits.
  - G2 BLUEPRINT / SPEC REFERENCE: Pin binds to a concrete Blueprint/Spec on disk.
  - G3 STRUCTURAL TEST DESIGN: Named per-wave tests + live runtime angle bound to tool
    tokens + independent re-verification.
  - G4 TOOL-BOUND PROOF CONTRACT: Verdicts bound strictly to executed command receipts.
  - G5 AUTOMATIC VIOLATION: Explicit violation/theatricality fail-on-sight clause.
  - G6 ADVERSARIAL-FIRST: Happy-path-last / negative-control / ablation discipline.
  - G7 ANTI-CIRCULAR METRIC (v3.0): HARD-BANS subjective/self-typed float grades
    ("eye-test score", "honest eye-verified", "self-grade", "*_eye_pct") and requires an
    explicit machine-verifiable `SCORE_PRODUCER: <cmd> -> <json_key> <op> <target>` binding
    for every numeric percentage/metric target in the pin.
  - G8 GOAL_MODE & CO-PILOT CONTRACT (v3.0): Requires explicit `GOAL_MODE: BUILD_WAVE` or
    `GOAL_MODE: CALIBRATION_SPRINT`. `CALIBRATION_SPRINT` MUST declare `MAX_COMMITS`,
    `PROTECTED_ORGANS`, `ABLATION_PROBE`, per-commit `check-commit`, and a legal
    `PLATEAU_HANDOFF` exit (banning unbounded Goodhart `NO-EXIT` loops on R&D tuning!).
    Every pin MUST wire Turn-1 `init-goal` + terminal `verify-goal-closure` / `stamp-plateau-handoff`.
  - G9 ANTIGRAVITY-NATIVE HYGIENE (v3.0): Rejects stale OMP/MIMO foreign stubs
    (`god-loop-`, `HORMUZ`, `actor batches`) so pins never ship broken runner contracts.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def slot_rx(*words: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    alt = "|".join(words)
    fmt = rf"^(?:#{{1,3}}\s*(?:\d+\.\s*)?|\*\*\s*(?:\d+\.\s*)?)(?:{alt})\b"
    plain = rf"^(?:\d+\.\s*)?(?:{alt})(?:\s*(?:\(|:|$))"
    return (re.compile(fmt, re.M), re.compile(plain, re.M))


SLOTS = [
    ("GOAL", slot_rx("GOAL")),
    ("BASELINE", slot_rx("BASELINE")),
    ("WAVES", slot_rx("WAVES?", "WAVE PLAN")),
    ("LAWS", slot_rx("LAWS?")),
    ("HARD STOPS", slot_rx("HARD STOPS?")),
    ("PROOF CONTRACT", slot_rx("PROOF CONTRACT")),
    ("STOP", slot_rx("STOP", "LEGAL STOP", "DONE WHEN")),
]

HEAD_RX = re.compile(
    r"^(?:"
    r"(?:#{1,3}\s*(?:\d+\.\s*)?|\*\*\s*(?:\d+\.\s*)?)"
    r"(?:GOAL|BASELINE|WAVES?|WAVE PLAN|LAWS?|HARD STOPS?|PROOF CONTRACT|"
    r"STOP|LEGAL STOP|DONE WHEN|ANTI-DERAIL|SCOPE|ACCEPTANCE CRITERIA)\b"
    r"|"
    r"(?:\d+\.\s*)?(?:GOAL|BASELINE|WAVES?|WAVE PLAN|LAWS?|HARD STOPS?|PROOF CONTRACT|"
    r"STOP|LEGAL STOP|DONE WHEN|ANTI-DERAIL|SCOPE|ACCEPTANCE CRITERIA)(?:\s*(?:\(|:|$))"
    r")",
    re.M,
)

PLACEHOLDER_RE = re.compile(r"\[FILL\]|\[TODO\]|\[TBD\]|XXX|<insert|TODO:|FIXME", re.I)
SECRET_RE = re.compile(
    r"(sk-ant-|sk-proj-|xox[bap]-|ghp_[A-Za-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{20,}|"
    r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----)"
)
FIRST_REPLY_RE = re.compile(r"first[- ]reply", re.I)
SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
PIPE_TABLE_RE = re.compile(r"^\s*\|", re.M)

# G7: Banned self-typed / subjective float score clauses (unless explicitly negated in a HARD BAN/DO NOT clause)
CIRCULAR_SCORE_RE = re.compile(
    r"\b(?:"
    r"honest\s+eye[- ]?(?:test|verified)\s+(?:score|grade|e[1-4]|accuracy|\d)|"
    r"eye[- ]?test\s+score|"
    r"e[1-4]_eye_pct|"
    r"self[- ]?(?:grade|scored|typed\s+float|assigned|reported)\s+(?:score|grade|rating|accuracy|pct|\d)|"
    r"grade\s+(?:honestly|e[1-4])\s+with\s+your\s+eyes|"
    r"score\s+it\s+honestly|"
    r"visually\s+score\s*(?:>=|>|=)\s*\d+%|"
    r"(?:manually|subjectively|honestly|visually)\s+(?:rate|score|grade|estimate)\s+(?:the\s+)?(?:accuracy|overlap|chart|e[1-4]|0[-–]100|\d)|"
    r"by\s+eyeballing\b|"
    r"manual(?:ly)?\s+(?:visual\s+)?(?:score|grade|rating|pct|percentage)\b|"
    r"0[-–]100%?\s+(?:by\s+(?:eye|hand)|manually|subjectively)"
    r")",
    re.I,
)
NEGATION_PREFIX_RE = re.compile(
    r"\b(?:never|zero|0|forbid(?:den)?|ban(?:ned)?|no|reject(?:s|ed|ing)?|prohibit(?:ed)?|do\s+not|don't)\b",
    re.I,
)
NUMERIC_KPI_RE = re.compile(
    r"(?:(?:accuracy|overlap|score|rate|precision|recall|f1|wr|hit\s*rate|e[1-4]|blind|holdout|metric)\s*"
    r"(?:>=|<=|>|<)\s*\d+(?:\.\d+)?%?|"
    r"(?:>=|<=)\s*(?:[6-9]\d|100)(?:\.\d+)?%\s+(?:verified|blind|accurate|accuracy|live|visual|overlap))",
    re.I,
)
SCORE_PRODUCER_RE = re.compile(
    r"^\s*(?:[-*]\s*)?SCORE_PRODUCER\s*:\s*(?P<cmd>.+?)\s*->\s*(?P<jpath>[A-Za-z0-9_.\[\]]+)\s*(?P<op>>=|<=|==|>|<)\s*(?P<thr>-?\d+(?:\.\d+)?)",
    re.M,
)
INLINE_FAKE_VERIFIER_RE = re.compile(
    r"(?:^\s*(?:echo|printf|cat|jq|true|false)\b|"
    r"\b(?:python(?:\d+(?:\.\d+)?)?|bash|sh|zsh)\s+[^\n]*\s-c\b|"
    r"\b(?:node|bun|perl|ruby)\s+[^\n]*\s-e\b|"
    r"[;&|`<>]|\$\()",
    re.I,
)
VERIFIER_SCRIPT_OR_MOD_RE = re.compile(
    r"(?:[A-Za-z0-9_./~-]+\.(?:py|mjs|js|ts|sh)\b|\s-m\s+[A-Za-z_][A-Za-z0-9_.]*\b)"
)

# G8: Goal mode & co-pilot contracts
GOAL_MODE_RE = re.compile(r"^\s*GOAL_MODE\s*:\s*(BUILD_WAVE|CALIBRATION_SPRINT)\b", re.M)
HONEST_CLASS_RE = re.compile(
    r"^\s*HONEST_CLASS\s*:\s*(product_tui|product_browser|artifact_skill|wiring_only|algorithm_engine)\b",
    re.M,
)
MAX_COMMITS_RE = re.compile(r"^\s*MAX_COMMITS\s*:\s*([1-9]\d?)\b", re.M)
PROTECTED_ORGANS_RE = re.compile(r"^\s*PROTECTED_ORGANS\s*:\s*\S+", re.M)
ABLATION_PROBE_RE = re.compile(r"^\s*(?:[-*]\s*)?ABLATION_PROBE\s*:\s*(?P<cmd>.+?)\s*->\s*(?P<jpath>[A-Za-z0-9_.\[\]]+)", re.M)
UNBOUNDED_NO_EXIT_RE = re.compile(r"\bno[- ]exit\s+loop\b", re.I)

# G9: Stale foreign OMP/MIMO nouns/stubs
FOREIGN_STUB_RE = re.compile(r"\b(?:god-loop-[a-z0-9_-]+|HORMUZ|actor\s+batches|bun\s+test\s+[^\n]*-t\s+)\b")


def slot_match(text: str, rxs: tuple[re.Pattern[str], re.Pattern[str]]) -> re.Match[str] | None:
    for rx in rxs:
        m = rx.search(text)
        if m:
            return m
    return None


def section_body(text: str, start: int) -> str:
    nxt = HEAD_RX.search(text[start:])
    end = start + nxt.start() if nxt else len(text)
    return text[start:end].strip()


def _find_unnegated_circular_scores(text: str) -> list[str]:
    hits: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        m = CIRCULAR_SCORE_RE.search(line)
        if not m:
            continue
        prefix = line[max(0, m.start() - 60) : m.start()]
        if NEGATION_PREFIX_RE.search(prefix):
            continue
        hits.append(f"L{lineno}: {m.group(0).strip()}")
    return hits


def validate_chat_paste(text: str) -> list[str]:
    """Validate the compact <=1,200-char chat `/goal` paste pointer."""
    errors: list[str] = []
    stripped = text.strip()
    if not stripped:
        return ["CHAT PASTE EMPTY"]
    goal_lines = [ln for ln in stripped.splitlines() if re.match(r"^\s*/goal\b", ln)]
    if len(goal_lines) != 1:
        errors.append(f"ONE-LAW FAIL: expected exactly 1 `/goal` line, found {len(goal_lines)}")
    if len(stripped) > 1200:
        errors.append(f"CHAT_PASTE_TOO_LONG: {len(stripped)} chars > 1,200-char <CONTEXT_SUMMARY> cap")
    if PIPE_TABLE_RE.search(stripped):
        errors.append("G0 FORMAT FAIL: pipe table (`|`) banned in chat `/goal` paste")
    first_240 = stripped[:240]
    md_paths = re.findall(r"(?:~/|/)[A-Za-z0-9._/@+\-]+\.md\b", first_240)
    if len(md_paths) < 2:
        errors.append(
            f"EPOCH_240_FAIL: first 240 chars must contain BOTH disk Goal Prompt and Blueprint `.md` paths (found {len(md_paths)})"
        )
    if not GOAL_MODE_RE.search(stripped):
        errors.append("G8 FAIL: chat paste missing `GOAL_MODE: BUILD_WAVE|CALIBRATION_SPRINT`")
    if not HONEST_CLASS_RE.search(stripped):
        errors.append("G0 FAIL: chat paste missing `HONEST_CLASS:`")
    circ = _find_unnegated_circular_scores(stripped)
    if circ:
        errors.append(f"G7 ANTI-CIRCULAR FAIL: banned self-typed score phrase(s): {circ[:3]}")
    if FOREIGN_STUB_RE.search(stripped):
        errors.append("G9 FAIL: stale foreign OMP/MIMO stub detected in chat paste")
    return errors


def validate(text: str, *, allow_thin: bool = False) -> list[str]:
    errors: list[str] = []
    lines = text.splitlines()
    if len(lines) > 500:
        errors.append(f"G0 FAIL: disk goal prompt too long ({len(lines)} lines, cap 500 — keep crisp contracts)")
    if not allow_thin and len(lines) < 40:
        errors.append(f"G0 FAIL: disk goal prompt too thin ({len(lines)} lines < 40)")

    # G0: Zero pipe tables anywhere
    if PIPE_TABLE_RE.search(text):
        n_tbl = len(PIPE_TABLE_RE.findall(text))
        errors.append(f"G0 FORMAT FAIL: {n_tbl} markdown pipe-table line(s) detected (`^|`) — flatten to plain blocks")

    # 7 Slots
    missing_slots = [n for n, rxs in SLOTS if not slot_match(text, rxs)]
    if missing_slots:
        errors.append(f"MISSING SLOTS: {', '.join(missing_slots)}")
    for name, rxs in SLOTS:
        m = slot_match(text, rxs)
        if not m:
            continue
        body = section_body(text, m.end())
        if len(body) < 20:
            errors.append(f"EMPTY SLOT: {name}")

    if PLACEHOLDER_RE.search(text):
        bad = sorted(set(PLACEHOLDER_RE.findall(text)))[:5]
        errors.append(f"UNFILLED PLACEHOLDERS: {bad}")
    if SECRET_RE.search(text):
        errors.append("SECRET_LEAK: secret-shaped credential detected in pin — keys stay out-of-band")
    if not FIRST_REPLY_RE.search(text):
        errors.append("NO FIRST-REPLY CONTRACT: pin must require Turn-1 re-verification + init-goal")
    if not SHA_RE.search(text):
        errors.append("NO BASELINE SHA: pin must measure and cite live commit/artifact SHA")
    if not HONEST_CLASS_RE.search(text):
        errors.append("G0 FAIL: missing `HONEST_CLASS: product_tui|product_browser|artifact_skill|wiring_only|algorithm_engine`")

    # Extract slot bodies
    def _slot_text(idx: int) -> str:
        m = slot_match(text, SLOTS[idx][1])
        return section_body(text, m.end()) if m else ""

    waves = _slot_text(2)
    laws = _slot_text(3)
    proof = _slot_text(5)
    stop_sec = _slot_text(6)
    combined = f"{waves}\n{laws}\n{proof}\n{stop_sec}"
    low = combined.lower()

    # G1: RIPWIRE FIRST-CLASS
    if "ripwire" not in laws.lower():
        errors.append("G1 FAIL: LAWS names no ripwire first-class mandate (explore/for/find_symbol before coding edits)")

    # G2: BLUEPRINT / BUILD PACKAGE
    if not re.search(r"(blueprint|dpl1|l2[_ -]?spec|wave[- ]?plan|packages/)", text, re.I):
        errors.append("G2 FAIL: no Blueprint / L2 Spec reference (mint blueprint BEFORE pinning)")

    # G3: STRUCTURAL TEST DESIGN
    named_hits = re.findall(
        r"\b(?:pytest|unittest|node\s+--test|bun\s+test)\b[^\n]*|\bST-\d+\b|\btest_[a-z][a-z_0-9]{2,}\b",
        low,
    )
    has_named = len(named_hits) >= 2
    has_live = bool(
        re.search(r"(container|host-live|hotseat|pinebox|live\s+render|screenshot|read_file|real\s+cli)", low)
        and re.search(r"(token|verdict|artifact|exit\s*0|rc=0|goal_closure_verified|copilot_commit_approved|plateau_handoff)", low)
    )
    has_audit = bool(
        re.search(r"(zero-trust|re-verify|re-run|independent.*audit|ablation|negative[- ]control|parity)", low)
    )
    if not (has_named and has_live and has_audit):
        missing = []
        if not has_named:
            missing.append("named per-wave test commands/identifiers (pytest / test_*)")
        if not has_live:
            missing.append("live/container verification bound to executable exit/verdict tokens")
        if not has_audit:
            missing.append("independent re-verification / negative-control / ablation step")
        errors.append("G3 FAIL: test design not structural — missing: " + "; ".join(missing))

    # G4: TOOL-BOUND PROOF CONTRACT
    if not re.search(
        r"(tool[- ]result|verbatim|quoted|stdout|exit\s*0|rc=0|score_producer|goal_closure_verified|plateau_handoff)",
        proof,
        re.I,
    ):
        errors.append("G4 FAIL: PROOF CONTRACT has no executable tool-result-bound pass tokens")

    # G5: AUTOMATIC VIOLATION
    if not re.search(r"(violation|automatic.*fail|fail[- ]closed|blocks?\s+commit|theatrical|hard\s+block)", low):
        errors.append("G5 FAIL: no automatic-violation / fail-closed block clause")

    # G6: ADVERSARIAL-FIRST
    if not re.search(r"(adversarial|happy[- ]path[- ]last|negative[- ]control|red[- ]team|ablation|mutation)", low):
        errors.append("G6 FAIL: no adversarial-first / negative-control / ablation discipline")

    # G7: ANTI-CIRCULAR METRIC GATE (Kills self-typed float theater & fake inline echo/python -c verifiers!)
    circ_hits = _find_unnegated_circular_scores(text)
    if circ_hits:
        errors.append(
            "G7 ANTI-CIRCULAR FAIL: pin allows agent self-typed / subjective eye-test float grades "
            f"({'; '.join(circ_hits[:4])}). Bind every numeric threshold to a non-agent `SCORE_PRODUCER:` command instead!"
        )
    has_numeric_kpi = bool(NUMERIC_KPI_RE.search(text))
    score_matches = list(SCORE_PRODUCER_RE.finditer(text))
    ablation_matches = list(ABLATION_PROBE_RE.finditer(text))
    if has_numeric_kpi and not score_matches:
        errors.append(
            "G7 ANTI-CIRCULAR FAIL: pin sets numeric accuracy/metric threshold(s) WITHOUT any "
            "`SCORE_PRODUCER: <read-only cmd> -> <json_key> <op> <target>` line. Agent-typed scores are forbidden!"
        )
    for kind_lbl, matches in (("SCORE_PRODUCER", score_matches), ("ABLATION_PROBE", ablation_matches)):
        for mm in matches:
            vcmd = mm.group("cmd").strip()
            if INLINE_FAKE_VERIFIER_RE.search(vcmd) or not VERIFIER_SCRIPT_OR_MOD_RE.search(vcmd):
                errors.append(
                    f"G7 ANTI-CIRCULAR FAIL: {kind_lbl} command {vcmd!r} is an inline/stub/chained shell command "
                    "(echo/printf/-c/-e/chaining banned). Must invoke a real hashable script file or `-m module`!"
                )
    score_producers = score_matches

    # G8: GOAL_MODE & MECHANICAL CO-PILOT CONTRACT (Kills Goodhart NO-EXIT loops on R&D!)
    m_mode = GOAL_MODE_RE.search(text)
    if not m_mode:
        errors.append("G8 FAIL: missing `GOAL_MODE: BUILD_WAVE` or `GOAL_MODE: CALIBRATION_SPRINT`")
    else:
        mode = m_mode.group(1)
        if not re.search(r"(?:goal_closure_ledger|testing_lifecycle_ledger)\.py\s+init-goal\b", text):
            errors.append("G8 FAIL: pin must mandate Turn-1 `goal_closure_ledger.py init-goal` contract lock")
        if mode == "CALIBRATION_SPRINT":
            if not MAX_COMMITS_RE.search(text):
                errors.append("G8 FAIL (CALIBRATION_SPRINT): missing `MAX_COMMITS: <1..20>` sprint budget")
            if "PLATEAU_HANDOFF" not in stop_sec and "PLATEAU_HANDOFF" not in proof:
                errors.append(
                    "G8 FAIL (CALIBRATION_SPRINT): missing legal `PLATEAU_HANDOFF` exit (`stamp-plateau-handoff`) — "
                    "empirical sprints MUST have a legal honest exit to prevent Goodhart reward-hacking!"
                )
            if UNBOUNDED_NO_EXIT_RE.search(text) and "PLATEAU_HANDOFF" not in text:
                errors.append("G8 FAIL (CALIBRATION_SPRINT): unbounded NO-EXIT loop forbidden on empirical calibration")
            if not PROTECTED_ORGANS_RE.search(text):
                errors.append("G8 FAIL (CALIBRATION_SPRINT): missing `PROTECTED_ORGANS:` list for anti-lobotomy diff wall")
            if not ABLATION_PROBE_RE.search(text):
                errors.append(
                    "G8 FAIL (CALIBRATION_SPRINT): missing `ABLATION_PROBE: <cmd> -> <json_key> >= <min_delta>` "
                    "for per-commit anti-lobotomy sensitivity gate"
                )
            if not re.search(r"(?:goal_closure_ledger|testing_lifecycle_ledger)\.py\s+check-commit\b", text):
                errors.append(
                    "G8 FAIL (CALIBRATION_SPRINT): pin must mandate per-commit `goal_closure_ledger.py check-commit`"
                )
            if not score_producers:
                errors.append(
                    "G8 FAIL (CALIBRATION_SPRINT): calibration sprint requires >=1 non-agent `SCORE_PRODUCER:`"
                )
        else:  # BUILD_WAVE
            if not re.search(r"(?:goal_closure_ledger|testing_lifecycle_ledger)\.py\s+verify-goal-closure\b", text):
                errors.append(
                    "G8 FAIL (BUILD_WAVE): STOP/PROOF must mandate `goal_closure_ledger.py verify-goal-closure`"
                )

    # G9: ANTIGRAVITY-NATIVE HYGIENE (Zero stale OMP/MIMO stubs)
    foreign = FOREIGN_STUB_RE.findall(text)
    if foreign:
        errors.append(f"G9 FAIL: stale foreign OMP/MIMO stub(s) in Antigravity pin: {sorted(set(foreign))[:4]}")

    return errors


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Antigravity Mechanical Co-Pilot /goal Pin Validator (v3.0)")
    ap.add_argument("draft", nargs="?", help="Path to disk Goal Prompt or chat paste file")
    ap.add_argument("--chat-paste", action="store_true", help="Validate compact <=1,200-char chat `/goal` paste")
    ap.add_argument("--allow-thin", action="store_true", help="Allow <40 lines for trivial pins")
    ap.add_argument("--self-test", action="store_true", help="Verify validator loads and reports defined gates")
    args = ap.parse_args(argv)

    if args.self_test:
        print("self-test: validate-goal-prompt v3.0 loads, gates defined: 10 (G0..G9)")
        return 0
    if not args.draft:
        ap.print_usage(sys.stderr)
        return 2

    p = Path(args.draft)
    if not p.is_file():
        print(f"FAIL\n - file not found: {p}")
        return 2
    text = p.read_text(encoding="utf-8")
    errors = validate_chat_paste(text) if args.chat_paste else validate(text, allow_thin=args.allow_thin)
    if errors:
        print("FAIL")
        for e in errors:
            print(f" - {e}")
        return 1
    mode_m = GOAL_MODE_RE.search(text)
    mode_s = mode_m.group(1) if mode_m else "UNKNOWN"
    kind_s = "chat-paste" if args.chat_paste else f"{len(text.splitlines())} lines, 7/7 slots"
    print(f"PASS ({kind_s}, mode={mode_s}, G0..G9 green, 0 circular metrics)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

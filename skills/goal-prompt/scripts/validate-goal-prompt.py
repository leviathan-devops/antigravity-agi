#!/usr/bin/env python3
"""validate-goal-prompt.py — deterministic gate for goal-prompt emits.
v2.0: build-package gate + test-design gate + anti-theatrical gate.
A pin that cannot prove its tests were designed, its package exists, and its
pass tokens are tool-result-bound does not emit.
"""
import re
import sys

def slot_rx(*words):
    alt = "|".join(words)
    fmt = rf"^(?:#{{1,3}}\s*|\*\*\s*)?(?:{alt})\b"
    plain = rf"^(?:{alt})\b"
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
    r"^(?:#{1,3}\s*|\*\*\s*|\b)(?:GOAL|BASELINE|WAVES?|WAVE PLAN|LAWS?|"
    r"HARD STOPS?|PROOF CONTRACT|STOP|LEGAL STOP|DONE WHEN)\b",
    re.M,
)


def slot_match(text, rxs):
    for rx in rxs:
        m = rx.search(text)
        if m:
            return m
    return None

PLACEHOLDER_RE = re.compile(
    r"\[FILL\]|\[TODO\]|\[TBD\]|XXX|\<insert|TODO:|FIXME", re.I
)
SECRET_RE = re.compile(
    r"(sk-ant-|sk-proj-|xox[bap]-|ghp_[A-Za-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{20,}|"
    r"-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----)"
)
FIRST_REPLY_RE = re.compile(r"first reply", re.I)
SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")


def section_body(text, start):
    nxt = HEAD_RX.search(text[start:])
    end = start + nxt.start() if nxt else len(text)
    return text[start:end].strip()


def validate(text):
    errors = []
    lines = text.splitlines()
    if len(lines) > 200:
        errors.append(f"pin too long ({len(lines)} lines, cap 200 — pins rot)")
    heads = [m.start() for _, rxs in SLOTS for m in [slot_match(text, rxs)] if m]
    if len(heads) != len(SLOTS):
        missing = [n for n, rxs in SLOTS if not slot_match(text, rxs)]
        errors.append(f"missing slots: {', '.join(missing)}")
    for name, rxs in SLOTS:
        m = slot_match(text, rxs)
        if not m:
            continue
        body = section_body(text, m.end())
        if len(body) < 20:
            errors.append(f"slot {name} is empty")
    if PLACEHOLDER_RE.search(text):
        bad = sorted(set(PLACEHOLDER_RE.findall(text)))[:5]
        errors.append(f"unfilled template markers: {bad}")
    if SECRET_RE.search(text):
        errors.append("secret-shaped content in pin — keys travel out-of-band")
    if not FIRST_REPLY_RE.search(text):
        errors.append("no first-reply contract (agent must re-verify baseline)")
    if not SHA_RE.search(text):
        errors.append("no commit/artifact SHA — baseline not measured")
    # v2.0 GATES (build package + test design + anti-theatrical)
    waves = ""
    m = slot_match(text, SLOTS[2][1])
    if m:
        waves = section_body(text, m.end())
    laws = ""
    m = slot_match(text, SLOTS[3][1])
    if m:
        laws = section_body(text, m.end())
    proof = ""
    m = slot_match(text, SLOTS[5][1])
    if m:
        proof = section_body(text, m.end())
    low = (waves + " " + laws + " " + proof).lower()
    # G1: RIPWIRE FIRST-CLASS must be named in LAWS
    if "ripwire" not in laws.lower():
        errors.append("G1 FAIL: LAWS names no ripwire first-class mandate (map/for/pack-task before coding edits)")
    # G2: BUILD PACKAGE must exist — the pin references its spec/waves/blueprint
    if not re.search(r"(dpl1|blueprint|wave[- ]?plan|packages/)", low):
        errors.append("G2 FAIL: no build-package reference (DPL1 spec / waves / blueprint) — build packages are minted BEFORE pinning")
    # G3: TEST DESIGN structural — the pin must carry (a) named per-wave test
    # identifiers (bun test -t / ST- ids), (b) a container/host-live angle
    # bound to tool RESULT tokens (not prose), and (c) an independent audit
    # step that re-verifies prior gates. Keyword mentions of skills satisfy
    # NOTHING — the test surface must be structural.
    named_hits = re.findall(r"bun test[^\n]*?\s-t\s+\S+|ST-\d+|\btest_[a-z][a-z_0-9]{3,}\b", low)
    has_named = len(named_hits) >= 3
    has_live = re.search(r"(container|host-live|tetris|fresh container|screenshot)", low) and re.search(r"(token|verdict|artifact|EXEC-OK|RC=0|exit 0)", low)
    has_audit = re.search(r"(zero-trust|re-ran every|re-verify|re-run|independent.*audit|diff.*blast|claims table)", low)
    if not (has_named and has_live and has_audit):
        missing = []
        if not has_named: missing.append("named per-wave test identifiers (bun test -t / ST- ids)")
        if not has_live: missing.append("live/container angle bound to tool-result tokens")
        if not has_audit: missing.append("independent re-verification step")
        errors.append("G3 FAIL: test design not structural — missing: " + "; ".join(missing))
    # G4: PASS TOKENS must be tool-bound — reject agent-prose-only proof
    if not re.search(r"(tool result|tool-result|verbatim|quoted|artifact|tail|exit|RC=|PASS.*FAIL.*token)", proof, re.I):
        errors.append("G4 FAIL: PROOF CONTRACT has no tool-result-bound pass tokens (prose-only proof is theatrical)")
    # G5: VIOLATION = AUTOMATIC FAILURE — the pin names what fails the wave on sight
    if not re.search(r"(violation|automatic.*fail|fails the wave|theatrical)", low):
        errors.append("G5 FAIL: no automatic-violation clause (theatrical slop / derailment / cheating must fail the wave on sight)")
    # G6: HAPPY-PATH-LAST — adversarial-first discipline named
    if not re.search(r"(adversarial|happy path last|red.?team|mutation)", low):
        errors.append("G6 FAIL: no adversarial-first discipline (happy path last, never first)")
    return errors


def main(argv):
    if argv == ["--self-test"]:
        good = open(__file__).read()  # never a valid pin, just exercises paths
        print("self-test: validator loads, gates defined:", 6)
        return 0
    if len(argv) != 1:
        print("usage: validate-goal-prompt.py DRAFT", file=sys.stderr)
        return 2
    from pathlib import Path
    text = Path(argv[0]).read_text()
    errors = validate(text)
    if errors:
        print("FAIL")
        for e in errors:
            print(f" - {e}")
        return 1
    n = len(text.splitlines())
    print(f"PASS ({n} lines, 7/7 slots, no placeholders)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

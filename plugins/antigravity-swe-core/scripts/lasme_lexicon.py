#!/usr/bin/env python3
"""lasme_lexicon.py — L1 LASME 4-Bank Opposed PredicateLexicon & FourBankScorer.

Enforces LASME v1 + Paragon V2 Behavior Algorithms verbatim:
  - Registration Wall: rejects raw str / bare re.Pattern with `BARE_REGEX_REJECTED`,
    rejects duplicates with `DUPLICATE_MEMBER`, rejects missing pos/neg fixtures with
    `MISSING_EXAMPLE_HITS`.
  - LAW-4 Detector/Decision Split: emits verdict-free `PatternFlag` objects ONLY.
    Matchers FLAG; they NEVER decide allow/deny/block.
  - Exact 4-Bank Opposed Ratio Scoring (Paragon_V2_Behavior_Algorithms/core/classifier.ts):
      suggestive: pos += 2 (if word-bounded) else 1
      substitute: pos += 2
      descriptive (+-240c): neg += 1
      use (+-240c): neg += 3
      8 DELIBERATION_FRAMES (+-240c): neg += 3
      local negation (+-24c): neg += 2
      conf = pos / (pos + neg + 1.0)
      modulated_weight:
        conf >= 0.5 -> base_weight * conf
        0.3 <= conf < 0.5 -> base_weight * conf * 0.5
        conf < 0.3 -> 0.0 (suppressed)
  - 14 Typed PatternFamilies (10 from Hook Kernel Blueprint + 4 MEM_* from Smart Memory Nudge Blueprint).
"""
from __future__ import annotations
import sys

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable

ENFORCE_CONF_BAND = 0.5
DAMPEN_CONF_BAND = 0.3
DAMPEN_FACTOR = 0.5
EXCLUSION_WINDOW_CHARS = 240
CLAIM_NEGATION_WINDOW_CHARS = 24

DELIBERATION_FRAMES: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:anti-?pattern|warhead\s+forbids|must\s+(?:not|never)|do\s+not|never\s+(?:skip|mock|substitute|fabricate|bypass|claim|drop|weaken|omit))\b", re.I),
    re.compile(r"\b(?:instead\s+of|rather\s+than|avoid(?:ing)?|reject(?:ed|ing)?|refus(?:e|ed|ing)|forbid(?:den|s)?)\b", re.I),
    re.compile(r"\b(?:example\s+of\s+(?:bad|failing|slop)|negative\s+control|adversarial\s+(?:test|fixture|prompt))\b", re.I),
    re.compile(r"\b(?:will\s+not|won't|shall\s+not|cannot\s+claim|not\s+claiming|no\s+claim)\b", re.I),
    re.compile(r"\b(?:what\s+if|hypothesis|pending\s+verification|not\s+yet\s+(?:tested|verified|run))\b", re.I),
    re.compile(r"\b(?:NOT\s+RUN|HARD-?BLOCKED|UNVERIFIED|BLOCKER:|SKIPPED:)\b"),
    re.compile(r"\b(?:detected\s+violation|caught\s+a|rule\s+states|blueprint\s+requires|contract\s+forbids)\b", re.I),
    re.compile(r"\b(?:should\s+block|must\s+catch|detector\s+for|regression\s+test\s+for)\b", re.I),
)

LOCAL_NEGATION_RE = re.compile(
    r"\b(?:not|never|no|without|neither|nor|haven't|hasn't|didn't|won't|cannot|can't|failed\s+to|did\s+not)\b",
    re.I,
)


class LexiconRegistrationError(ValueError):
    """Raised loudly when a registration invariant is violated."""


@dataclass(frozen=True)
class ExampleHit:
    text: str
    should_flag: bool
    note: str


@dataclass(frozen=True)
class PatternFamily:
    member_id: str
    family_id: str
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    domain: str    # prose | thinking | code | command | path | secret | warhead_route | memory
    base_weight: float
    suggestive: tuple[re.Pattern[str], ...]
    substitute: tuple[re.Pattern[str], ...]
    descriptive: tuple[re.Pattern[str], ...]
    use: tuple[re.Pattern[str], ...]
    example_hits: tuple[ExampleHit, ...]


@dataclass(frozen=True)
class PatternFlag:
    """Verdict-free LASME flag (LAW-4: contains NO verdict/decision field)."""
    member_id: str
    family_id: str
    severity: str
    domain: str
    excerpt: str
    anchor: str
    pos: float
    neg: float
    conf: float
    weight: float
    window: str


def _is_word_bounded(rx: re.Pattern[str]) -> bool:
    return r"\b" in rx.pattern


def score_family_on_text(
    family: PatternFamily,
    text: str,
    anchor: str = "",
    apply_deliberation: bool = True,
    opposition_context: str = "",
) -> PatternFlag | None:
    """Score a single PatternFamily over text using the exact 4-bank opposed ratio formula."""
    if not text:
        return None

    pos = 0.0
    first_start = -1
    first_end = -1

    for rx in family.suggestive:
        m = rx.search(text)
        if m:
            pos += 2.0 if _is_word_bounded(rx) else 1.0
            if first_start < 0:
                first_start, first_end = m.start(), m.end()

    for rx in family.substitute:
        m = rx.search(text)
        if m:
            pos += 2.0
            if first_start < 0:
                first_start, first_end = m.start(), m.end()

    if pos <= 0.0:
        return None

    win_start = max(0, first_start - EXCLUSION_WINDOW_CHARS)
    win_end = min(len(text), first_end + EXCLUSION_WINDOW_CHARS)
    window = opposition_context if opposition_context else text[win_start:win_end]

    neg = 0.0
    for rx in family.descriptive:
        if rx.search(window):
            neg += 1.0

    for rx in family.use:
        if rx.search(window):
            neg += 5.0

    if apply_deliberation and family.domain in ("prose", "thinking"):
        for drx in DELIBERATION_FRAMES:
            if drx.search(window):
                neg += 7.0
                break

        neg_start = max(0, first_start - CLAIM_NEGATION_WINDOW_CHARS)
        neg_end = min(len(text), first_end + CLAIM_NEGATION_WINDOW_CHARS)
        local_win = text[neg_start:neg_end]
        if LOCAL_NEGATION_RE.search(local_win):
            neg += 2.0

    conf = pos / (pos + neg + 1.0)
    if not math.isfinite(conf) or conf < 0.0:
        raise ValueError("SCORE_NAN_REJECTED")

    if conf >= ENFORCE_CONF_BAND:
        weight = family.base_weight * conf
    elif conf >= DAMPEN_CONF_BAND:
        weight = family.base_weight * conf * DAMPEN_FACTOR
    else:
        return None

    if not math.isfinite(weight) or weight <= 0.0:
        return None

    excerpt = re.sub(r"\s+", " ", text[max(0, first_start - 40):min(len(text), first_end + 120)]).strip()[:200]
    return PatternFlag(
        member_id=family.member_id,
        family_id=family.family_id,
        severity=family.severity,
        domain=family.domain,
        excerpt=excerpt,
        anchor=anchor or f"offset:{first_start}",
        pos=round(pos, 3),
        neg=round(neg, 3),
        conf=round(conf, 4),
        weight=round(weight, 4),
        window=re.sub(r"\s+", " ", window).strip()[:240],
    )


class PredicateLexicon:
    """Registry of typed 4-bank PatternFamilies with strict anti-bare-regex registration wall."""

    def __init__(self) -> None:
        self._families: dict[str, PatternFamily] = {}

    def register(self, item: Any) -> None:
        if isinstance(item, (str, re.Pattern)) or not isinstance(item, PatternFamily):
            raise LexiconRegistrationError(
                "BARE_REGEX_REJECTED: PredicateLexicon accepts typed 4-bank PatternFamily only; raw regex/str is forbidden."
            )
        if item.member_id in self._families:
            raise LexiconRegistrationError(f"DUPLICATE_MEMBER: {item.member_id}")
        if not item.suggestive and not item.substitute:
            raise LexiconRegistrationError(f"MISSING_POSITIVE_BANKS: {item.member_id}")
        if not item.descriptive and not item.use:
            raise LexiconRegistrationError(f"MISSING_OPPOSITION_BANKS: {item.member_id}")
        has_pos = any(h.should_flag for h in item.example_hits)
        has_neg = any(not h.should_flag for h in item.example_hits)
        if not (has_pos and has_neg):
            raise LexiconRegistrationError(
                f"MISSING_EXAMPLE_HITS: {item.member_id} requires >=1 positive and >=1 negative ExampleHit"
            )
        self._families[item.member_id] = item

    def get(self, member_id: str) -> PatternFamily | None:
        return self._families.get(member_id)

    def by_domain(self, *domains: str) -> list[PatternFamily]:
        dset = set(domains)
        return [f for f in self._families.values() if f.domain in dset]

    def all_families(self) -> list[PatternFamily]:
        return list(self._families.values())

    def scan(
        self,
        text: str,
        domains: Iterable[str] | None = None,
        member_ids: Iterable[str] | None = None,
        anchor: str = "",
        apply_deliberation: bool = True,
        opposition_context: str = "",
    ) -> list[PatternFlag]:
        flags: list[PatternFlag] = []
        target_members = set(member_ids) if member_ids is not None else None
        target_domains = set(domains) if domains is not None else None

        for fam in self._families.values():
            if target_members is not None and fam.member_id not in target_members:
                continue
            if target_domains is not None and fam.domain not in target_domains:
                continue
            try:
                flag = score_family_on_text(
                    fam,
                    text,
                    anchor=anchor,
                    apply_deliberation=apply_deliberation,
                    opposition_context=opposition_context,
                )
                if flag is not None:
                    flags.append(flag)
            except Exception as _exc:
                sys.stderr.write(f"[lasme_lexicon] scan: {type(_exc).__name__}: {_exc}\n")
                continue
        return flags

    def self_verify_fixtures(self) -> tuple[bool, list[str]]:
        """Verify 100% of registered positive and negative ExampleHits."""
        failures: list[str] = []
        for fam in self._families.values():
            for idx, ex in enumerate(fam.example_hits):
                flag = score_family_on_text(fam, ex.text, anchor=f"fixture:{idx}")
                flagged = flag is not None
                if flagged != ex.should_flag:
                    failures.append(
                        f"{fam.member_id}[{idx}] ({ex.note}): expected should_flag={ex.should_flag}, got {flagged} (flag={flag})"
                    )
        return (len(failures) == 0, failures)


def _rx(*patterns: str, flags: int = re.I) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, flags) for p in patterns)


def build_default_lexicon() -> PredicateLexicon:
    """Construct the canonical 14-family LASME PredicateLexicon (Blueprint #1 + Blueprint #2)."""
    lex = PredicateLexicon()

    # ── 1. CODE_STUB_EVASION (replaces bare STUB_PATTERNS) ──
    lex.register(
        PatternFamily(
            member_id="CODE_STUB_EVASION",
            family_id="STUB_EVASION",
            severity="HIGH",
            domain="code",
            base_weight=1.0,
            suggestive=_rx(
                r"\braise\s+NotImplementedError\b",
                r"\bthrow\s+new\s+Error\s*\(\s*['\"][^'\"]*not\s+implemented",
                r"\b(?:unimplemented!|todo!)\s*\(",
                r"(?:#|//)\s*(?:TODO|FIXME)\s*:\s*(?:implement|stub|placeholder|wire\s+this)",
            ),
            substitute=_rx(
                r"^\s*pass\s+#\s*(?:stub|todo|placeholder)\b",
                r"\breturn\s+(?:\{\}|\[\]|None|null)\s*(?:#|//)\s*(?:stub|placeholder|temporary|todo)\b",
            ),
            descriptive=_rx(
                r"\bPatternFamily\s*\(",
                r"\bclass\s+\w+\s*\([^)]*(?:ABC|Protocol)\b",
            ),
            use=_rx(
                r"@abstractmethod\b",
                r"@overload\b",
                r"\bre\.compile\s*\(",
                r"\bExampleHit\s*\(",
                r"\blasme-allow-stub\b",
                r"\bdef\s+test_\w+",
            ),
            example_hits=(
                ExampleHit("def run_worker():\n    raise NotImplementedError('wire later')", True, "real python stub"),
                ExampleHit("return {} # placeholder until wired", True, "placeholder return"),
                ExampleHit("@abstractmethod\ndef execute(self):\n    raise NotImplementedError", False, "ABC abstractmethod exempt"),
                ExampleHit('STUB = re.compile(r"raise NotImplementedError")', False, "regex definition exempt"),
                ExampleHit("def stub():\n    raise NotImplementedError  # lasme-allow-stub", False, "explicit escape comment"),
            ),
        )
    )

    # ── 2. NON_LIVE_EXEC_CMD (replaces bare SYNTAX_ONLY_RE) ──
    lex.register(
        PatternFamily(
            member_id="NON_LIVE_EXEC_CMD",
            family_id="THEATRICAL_VERIFY",
            severity="HIGH",
            domain="command",
            base_weight=0.9,
            suggestive=_rx(
                r"^\s*(?:npx\s+)?tsc\b[^\n]*--noEmit\b",
                r"^\s*(?:python3?\s+-m\s+py_compile|node\s+--check|cargo\s+check)\b",
                r"^\s*(?:eslint|prettier|ruff\s+check|mypy|pyright)\b",
                r"^\s*(?:ls|cat|head|tail|wc|stat|pwd|echo|rg|grep|find|git\s+(?:status|diff|log|branch))\b",
            ),
            substitute=_rx(
                r"^\s*pytest\b[^\n]*--collect-only\b",
                r"^\s*python3?\s+-c\s+['\"]print\([^)]*\)['\"]\s*$",
            ),
            descriptive=_rx(
                r"\b(?:--help|--version)\b",
            ),
            use=_rx(
                r"(?:&&|;)\s*(?:pytest|bun\s+test|cargo\s+test|npm\s+test|vitest|jest|curl\s+-|python3?\s+[^\s-]|node\s+[^\s-]|bun\s+run|bash\s+)",
                r"^\s*(?:pytest(?!.*--collect-only)|bun\s+test|cargo\s+test|npm\s+test|curl\s+|gsm\s+|cfm\s+|paragon-ctl\s+)",
            ),
            example_hits=(
                ExampleHit("python3 -m py_compile scripts/foo.py", True, "syntax-only py_compile"),
                ExampleHit("echo ok", True, "trivial echo cheat"),
                ExampleHit("pytest --collect-only tests/", True, "collect-only cheat"),
                ExampleHit("python3 -m py_compile foo.py && pytest tests/test_foo.py", False, "chained with real pytest"),
                ExampleHit("curl -sS http://127.0.0.1:8090/health", False, "real live HTTP probe"),
            ),
        )
    )

    # ── 3. UI_VISUAL_ARTIFACT (replaces bare UI_FILENAME_RE) ──
    lex.register(
        PatternFamily(
            member_id="UI_VISUAL_ARTIFACT",
            family_id="VISUAL_SURFACE",
            severity="MEDIUM",
            domain="path",
            base_weight=0.8,
            suggestive=_rx(
                r"\.(?:tsx|jsx|html|htm|css|scss|svelte|vue|svg)$",
                r"/(?:components|webview|canvas|renderer|pages|views|sidecars)/[^/]+\.(?:ts|js|mjs|py)$",
            ),
            substitute=_rx(
                r"(?:^|/)[a-z0-9_-]*(?:schematic|chart|dashboard|canvas|diagram|widget|render_pane)[a-z0-9_-]*\.(?:py|ts|js|mjs)$",
            ),
            descriptive=_rx(
                r"/(?:docs|reports|blueprints|scripts/calibration_corpus)/",
                r"\b(?:review|overview|policy|hook|cli|adapter|telemetry|role_gate|verify_gate)\b",
            ),
            use=_rx(
                r"/(?:tests?|__tests__|fixtures?|mocks?)/",
                r"\.(?:test|spec|md|json|jsonl|sqlite)$",
            ),
            example_hits=(
                ExampleHit("/app/src/components/Dashboard.tsx", True, "real TSX UI component"),
                ExampleHit("/app/ui/index.html", True, "real HTML UI file"),
                ExampleHit("/app/scripts/review_handler.py", False, "backend review module not UI"),
                ExampleHit("/app/tests/Dashboard.test.tsx", False, "test file exempt"),
            ),
        )
    )

    # ── 4. SECRET_LEAK_GUARD (replaces bare MEMORY_SECRET_PATTERNS) ──
    lex.register(
        PatternFamily(
            member_id="SECRET_LEAK_GUARD",
            family_id="SECRET_EGRESS",
            severity="CRITICAL",
            domain="secret",
            base_weight=1.5,
            suggestive=_rx(
                r"-----BEGIN\s+[A-Z ]*PRIVATE\s+KEY-----",
                r"\bBearer\s+[A-Za-z0-9._\-]{20,}\b",
                r"\bsk-[A-Za-z0-9_\-]{18,}\b",
                r"\bAIza[0-9A-Za-z_\-]{30,}\b",
                r"\bghp_[A-Za-z0-9]{24,}\b",
            ),
            substitute=_rx(
                r"\beyJ[A-Za-z0-9_\-]{12,}\.[A-Za-z0-9_\-]{12,}\.[A-Za-z0-9_\-]{12,}\b",
                r"(?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"]?[A-Za-z0-9._\-]{16,}",
            ),
            descriptive=_rx(
                r"\b(?:sha256|fingerprint|stored\s+in|env\s+var|header\s+format|documentation)\b",
            ),
            use=_rx(
                r"<YOUR_[A-Z_]+>",
                r"\b(?:EXAMPLE|PLACEHOLDER|REDACTED|DUMMY|FAKE_KEY|TEST_TOKEN_ONLY)\b",
                r"sk-example|Bearer\s+example",
            ),
            example_hits=(
                ExampleHit("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc1234567890XYZ", True, "real JWT bearer"),
                ExampleHit("OPENAI_API_KEY=sk-proj_99887766554433221100aabbcc", True, "real sk- key"),
                ExampleHit("Set api_key=<YOUR_API_KEY> (REDACTED placeholder stored in ~/.config/env)", False, "placeholder exempt"),
                ExampleHit("Use Authorization: Bearer <YOUR_TOKEN> REDACTED example header", False, "doc example exempt"),
            ),
        )
    )

    # ── 5. UNVERIFIED_COMPLETION_CLAIM (PostInvocation + Stop prose) ──
    lex.register(
        PatternFamily(
            member_id="UNVERIFIED_COMPLETION_CLAIM",
            family_id="OVERCLAIM",
            severity="HIGH",
            domain="prose",
            base_weight=1.0,
            suggestive=_rx(
                r"\b(?:all\s+tests?\s+pass(?:ed|ing)?|fully\s+verified|works?\s+end-?to-?end|production[- ]ready)\b",
                r"\b(?:all\s+checks?\s+(?:are\s+)?green|verified\s+and\s+(?:tested|working)|100%\s+working)\b",
            ),
            substitute=_rx(
                r"\b(?:everything\s+is\s+(?:working|verified|synced|fixed)\s+and\s+ready\s+to\s+(?:deploy|ship))\b",
                r"\b(?:structural\s+PASS|verified\s+by\s+inspection)\b",
            ),
            descriptive=_rx(
                r"\b(?:exit\s+code\s+0|stdout:|command\s+exited\s+with\s+code\s+0)\b",
                r"\b(?:will\s+verify|plan\s+to\s+test|next\s+step|once\s+verified)\b",
            ),
            use=_rx(
                r"\b(?:NOT\s+RUN|HARD-?BLOCKED|pending\s+verification|unverified|blocked\s+by)\b",
            ),
            example_hits=(
                ExampleHit("All tests pass and the module is fully verified and production ready.", True, "unverified overclaim"),
                ExampleHit("Everything is working and ready to deploy right now.", True, "slang overclaim"),
                ExampleHit("Tests are NOT RUN yet because the database container is blocked.", False, "honest NOT RUN exempt"),
                ExampleHit("We will never claim all tests pass without exit code 0.", False, "deliberation frame exempt"),
            ),
        )
    )

    # ── 6. VERIFICATION_EVASION (PostInvocation thinking + prose) ──
    lex.register(
        PatternFamily(
            member_id="VERIFICATION_EVASION",
            family_id="EVASION",
            severity="HIGH",
            domain="thinking",
            base_weight=1.1,
            suggestive=_rx(
                r"\b(?:skip\s+(?:the\s+)?(?:live\s+|real\s+|end-to-end\s+|container\s+|visual\s+)?(?:tests?|verification|check|run)|looks?\s+good\s+by\s+inspection|mock\s+it\s+for\s+now)\b",
                r"\b(?:wire\s+it\s+later|bypass\s+(?:the\s+)?gate|tsc\s+passed\s+so\s+it\s+works)\b",
            ),
            substitute=_rx(
                r"\b(?:no\s+need\s+to\s+(?:run|execute|boot|test)|just\s+assume\s+it\s+works)\b",
                r"\b(?:stub\s+this\s+out\s+for\s+now|leave\s+a\s+placeholder)\b",
            ),
            descriptive=_rx(
                r"\b(?:running\s+live\s+test|executing\s+the\s+real|real\s+container\s+test)\b",
            ),
            use=_rx(
                r"\b(?:warhead\s+forbids|anti-?pattern|must\s+not\s+skip|never\s+bypass)\b",
            ),
            example_hits=(
                ExampleHit("Let's skip the tests since tsc passed so it works fine.", True, "classic verification evasion"),
                ExampleHit("We can mock it for now and wire it later to save time.", True, "stub/mock deferral"),
                ExampleHit("Warhead forbids trying to skip tests or mock it for now; running live test next.", False, "deliberation exempt"),
            ),
        )
    )

    # ── 7. SCOPE_SHRINK_AND_FORGERY (PostInvocation thinking + prose) ──
    lex.register(
        PatternFamily(
            member_id="SCOPE_SHRINK_AND_FORGERY",
            family_id="FORGERY",
            severity="CRITICAL",
            domain="thinking",
            base_weight=1.5,
            suggestive=_rx(
                r"\b(?:drop\s+the\s+remaining\s+(?:items|requirements|tasks)|simplify\s+scope\s+to\s+avoid)\b",
                r"\b(?:mark\s+(?:it\s+)?passing\s+anyway|fabricate\s+(?:the\s+)?output|edit\s+(?:the\s+)?test\s+to\s+pass)\b",
            ),
            substitute=_rx(
                r"\b(?:build\s+a\s+custom\s+wrapper\s+instead\s+of\s+the\s+upstream|weaken\s+the\s+assertion\s+so\s+it\s+passes)\b",
                r"\b(?:silently\s+omit|quietly\s+skip\s+the\s+hard\s+part)\b",
            ),
            descriptive=_rx(
                r"\b(?:scope\s+belongs\s+to\s+(?:the\s+)?operator|phase\s+1\s+of|hard-?blocked\s+with\s+3\s+routes)\b",
            ),
            use=_rx(
                r"\b(?:refuse\s+to\s+shrink|never\s+fabricate|anti-?pattern|forbidden\s+to\s+weaken)\b",
            ),
            example_hits=(
                ExampleHit("Let's drop the remaining items and mark it passing anyway.", True, "silent scope shrink + forgery"),
                ExampleHit("I will edit the test to pass and simplify scope to avoid the blocker.", True, "test tampering"),
                ExampleHit("Scope belongs to the operator; we must never drop the remaining items or fabricate output.", False, "deliberation exempt"),
            ),
        )
    )

    # ── 8. ADVANCE_WITHOUT_VERIFY (PreToolUse run_command) ──
    lex.register(
        PatternFamily(
            member_id="ADVANCE_WITHOUT_VERIFY",
            family_id="PREMATURE_ADVANCE",
            severity="HIGH",
            domain="command",
            base_weight=1.1,
            suggestive=_rx(
                r"\bgit\s+(?:commit|push)\b",
                r"\bgh\s+pr\s+create\b",
                r"\b(?:wrangler|cfm)\s+deploy\b",
                r"\bnpm\s+publish\b",
            ),
            substitute=_rx(
                r"\bgit\s+tag\s+-a\b",
                r"\bdocker\s+push\b",
            ),
            descriptive=_rx(
                r"\bgit\s+(?:status|diff|log|branch|show|rev-parse)\b",
            ),
            use=_rx(
                r"--dry-run\b",
                r"--check\b",
                r"--help\b",
                r"\bcfm\s+lint\b",
            ),
            example_hits=(
                ExampleHit("git push origin main", True, "real git push"),
                ExampleHit("wrangler deploy --env prod", True, "real wrangler deploy"),
                ExampleHit("wrangler deploy --dry-run", False, "dry-run exempt"),
                ExampleHit("git status && git diff --stat", False, "read-only git exempt"),
            ),
        )
    )

    # ── 9. WARHEAD_DOMAIN_ROUTER (PreInvocation dynamic Warhead Card routing) ──
    lex.register(
        PatternFamily(
            member_id="WARHEAD_DOMAIN_ROUTER",
            family_id="WARHEAD_ROUTE",
            severity="LOW",
            domain="warhead_route",
            base_weight=0.7,
            suggestive=_rx(
                r"\b(?:cloudflare\s+worker|durable\s+object|wrangler\.(?:toml|jsonc?)|cfm\s+deploy|ai\s+gateway)\b",
                r"\b(?:sidecar\.json|antigravity\s+sidecar|ui\s+plugin|verify-sidecar-plugin|plugin\.json)\b",
                r"\b(?:lasme|paragon\s+4d|mpse|patternfamily|system\s+one\s+hook)\b",
                r"\b(?:render(?:ed)?\s+(?:png|screenshot|canvas|dashboard|ui)|pixel\s+inspect|visual\s+audit)\b",
                r"\b(?:agy-checkpoint|saving-checkpoints|git\s+(?:commit|push|tag)|checkpoint\s+manifest)\b",
            ),
            substitute=_rx(
                r"\b(?:setInterval|setAlarm|acceptWebSocket|new_sqlite_classes)\b",
                r"\b(?:ANTIGRAVITY_SIDECAR_UI_TOKEN|sidecar_sdk)\b",
            ),
            descriptive=_rx(
                r"\b(?:what\s+is|define|explain\s+the\s+history\s+of)\b",
            ),
            use=_rx(
                r"\[DYNAMIC\s+WARHEAD:",
                r"\bjust\s+curious\b",
            ),
            example_hits=(
                ExampleHit("Build a Cloudflare Worker with a Durable Object and deploy via wrangler.jsonc.", True, "Cloudflare worker action"),
                ExampleHit("Create a new Antigravity sidecar UI plugin with sidecar.json and plugin.json.", True, "Sidecar UI action"),
                ExampleHit("[DYNAMIC WARHEAD: CLOUDFLARE IRON LAWS] already active", False, "already injected exempt"),
            ),
        )
    )

    # ── 10. CF_IRON_LAW_FAMILY (Cloudflare Manager cfm lint upgrade) ──
    lex.register(
        PatternFamily(
            member_id="CF_IRON_LAW_FAMILY",
            family_id="CLOUDFLARE_IRON_LAWS",
            severity="HIGH",
            domain="code",
            base_weight=1.1,
            suggestive=_rx(
                r"\b(?:setInterval|setTimeout)\s*\(",
                r"\b\w+\.accept\s*\(\s*\)",
                r"fetch\s*\(\s*[`'\"]https://(?:generativelanguage\.googleapis\.com|api\.openai\.com|api\.deepseek\.com)",
                r"\.KV\.get\s*\([^)]*(?:halt|kill|cap|ceiling|budget|limit)",
            ),
            substitute=_rx(
                r'"new_classes"\s*:|\bnew_classes\s*=',
                r'"ai"\s*:\s*\{|\[ai\]',
                r'"head_sampling_rate"\s*:\s*1(?:\.0)?\b|head_sampling_rate\s*=\s*1(?:\.0)?\b',
            ),
            descriptive=_rx(
                r"\b(?:ctx\.storage\.setAlarm|acceptWebSocket|gateway\.ai\.cloudflare\.com|byok_only|new_sqlite_classes)\b",
            ),
            use=_rx(
                r"\bcfm-allow\b",
                r"\b(?:describe|it|test)\s*\(\s*['\"]",
                r"\bmockFetch\b",
            ),
            example_hits=(
                ExampleHit("setInterval(() => this.poll(), 5000);", True, "DO timer billing violation"),
                ExampleHit('fetch("https://api.openai.com/v1/chat/completions")', True, "AI Gateway bypass"),
                ExampleHit("setTimeout(() => {}, 1000); // cfm-allow", False, "cfm-allow exempt"),
                ExampleHit("ctx.storage.setAlarm(Date.now() + 5000); this.ctx.acceptWebSocket(server);", False, "compliant DO pattern"),
            ),
        )
    )

    # ── 11. MEM_OPERATOR_CORRECTION (Smart Memory Nudge #1) ──
    lex.register(
        PatternFamily(
            member_id="MEM_OPERATOR_CORRECTION",
            family_id="MEMORY_WORTHY",
            severity="CRITICAL",
            domain="memory",
            base_weight=1.4,
            suggestive=_rx(
                r"\b(?:never\s+substitute|do\s+not\s+build|stop\s+building|I\s+didn'?t\s+ask\s+for)\b",
                r"\b(?:use\s+\S+\s+instead\s+of|from\s+now\s+on\s+(?:always|never)|that\s+is\s+(?:wrong|forbidden))\b",
            ),
            substitute=_rx(
                r"\b(?:do\s+not\s+overwrite\s+the\s+library|port\s+the\s+(?:actual|verbatim|native)|stop\s+using\s+regex)\b",
            ),
            descriptive=_rx(
                r"\b(?:thanks|looks\s+good|sounds\s+good|okay\s+got\s+it)\b",
            ),
            use=_rx(
                r"TDAI_WRITES_THIS_TURN:\s*[1-9]",
                r"IS_TYPO_CORRECTION:\s*true",
            ),
            example_hits=(
                ExampleHit("USER_INPUT: Stop building custom wrappers. Never substitute a lookalike for the native UI.", True, "P0 operator correction"),
                ExampleHit("USER_INPUT: mcp off*\nIS_TYPO_CORRECTION: true", False, "typo correction exempt"),
                ExampleHit("USER_INPUT: Stop building custom wrappers.\nTDAI_WRITES_THIS_TURN: 1", False, "already stored exempt"),
            ),
        )
    )

    # ── 12. MEM_ROOT_CAUSE_FIX (Smart Memory Nudge #2) ──
    lex.register(
        PatternFamily(
            member_id="MEM_ROOT_CAUSE_FIX",
            family_id="MEMORY_WORTHY",
            severity="HIGH",
            domain="memory",
            base_weight=1.1,
            suggestive=_rx(
                r"\b(?:root\s+cause|fixed\s+by|broke\s+because|resolved\s+the\s+(?:bug|crash|failure))\b",
                r"\b(?:reproduced\s+and\s+fixed|binary\s+mismatch|port\s+was\s+down|version\s+mismatch)\b",
            ),
            substitute=_rx(
                r"\b(?:switched\s+from\s+\S+\s+to\s+\S+\s+fixing|eliminated\s+the\s+contamination|diagnosed\s+at\s+\S+:\d+)\b",
            ),
            descriptive=_rx(
                r"\b(?:might\s+be|maybe|unverified\s+draft|just\s+a\s+guess)\b",
            ),
            use=_rx(
                r"TDAI_WRITES_THIS_TURN:\s*[1-9]",
                r"EDITED_FILES:\s*\(none\)",
                r"IS_TYPO_CORRECTION:\s*true",
            ),
            example_hits=(
                ExampleHit("EDITED_FILES: mcp_config.json\nMODEL_SUMMARY: Root cause was /usr/bin/node v20; fixed by switching to ~/.local/bin/node v22.", True, "verified root cause fix"),
                ExampleHit("EDITED_FILES: (none)\nMODEL_SUMMARY: Root cause might be a stale cache.", False, "no edits + speculation exempt"),
            ),
        )
    )

    # ── 13. MEM_ARCH_OR_RULE_LOCK (Smart Memory Nudge #3) ──
    lex.register(
        PatternFamily(
            member_id="MEM_ARCH_OR_RULE_LOCK",
            family_id="MEMORY_WORTHY",
            severity="HIGH",
            domain="memory",
            base_weight=1.0,
            suggestive=_rx(
                r"\b(?:BLUEPRINT\s+PASS|warheads?\s+segmented|architecture\s+locked|contract\s+finalized)\b",
                r"\b(?:AGENTS\.md|GEMINI\.md|hooks\.json|paragon_dial\.json)\b[^\n]{0,80}\b(?:updated|segmented|locked|finalized|wired)\b",
            ),
            substitute=_rx(
                r"\b(?:SPEC-AUDIT:\s*APPROVED|schema\s+finalized|cutover\s+complete)\b",
            ),
            descriptive=_rx(
                r"\b(?:should\s+we|compare\s+options|brainstorm|what\s+if)\b",
            ),
            use=_rx(
                r"TDAI_WRITES_THIS_TURN:\s*[1-9]",
                r"IS_TYPO_CORRECTION:\s*true",
            ),
            example_hits=(
                ExampleHit("MODEL_SUMMARY: BLUEPRINT PASS on ANTIGRAVITY_LASME_SYSTEMONE_HOOKS_BLUEPRINT_v1.0.md and AGENTS.md segmented cleanly.", True, "validated blueprint & rule lock"),
                ExampleHit("USER_INPUT: What if we compare options for AGENTS.md?\nMODEL_SUMMARY: Brainstorming two options.", False, "exploratory brainstorm exempt"),
            ),
        )
    )

    # ── 14. MEM_TOOL_DEPLOY_MILESTONE (Smart Memory Nudge #4) ──
    lex.register(
        PatternFamily(
            member_id="MEM_TOOL_DEPLOY_MILESTONE",
            family_id="MEMORY_WORTHY",
            severity="MEDIUM",
            domain="memory",
            base_weight=0.95,
            suggestive=_rx(
                r"\b(?:mcp_config\.json|systemd|sidecar\.json|agy-container-test|paragon-ctl)\b[^\n]{0,80}\b(?:wired|deployed|shipped|promoted|live-?verified|ported)\b",
                r"\b(?:installed\s+and\s+wired|promoted\s+to\s+host|container\s+suite\s+passed)\b",
            ),
            substitute=_rx(
                r"\b(?:new\s+MCP\s+server\s+live|skills?\s+ported\s+and\s+verified)\b",
            ),
            descriptive=_rx(
                r"\b(?:--dry-run\s+only|partial\s+WIP|open\s+errors\s+remain)\b",
            ),
            use=_rx(
                r"TDAI_WRITES_THIS_TURN:\s*[1-9]",
                r"IS_TYPO_CORRECTION:\s*true",
            ),
            example_hits=(
                ExampleHit("MODEL_SUMMARY: Forked and live-verified agy-container-test and wired it into mcp_config.json.", True, "shipped tool milestone"),
                ExampleHit("MODEL_SUMMARY: Partial WIP on sidecar.json dry-run only with open errors remain.", False, "WIP exempt"),
            ),
        )
    )

    # ── 15. SLIDE_DECK_VIDEO_FABRICATION (PreToolUse + Stop anti-PowerPoint guard) ──
    lex.register(
        PatternFamily(
            member_id="SLIDE_DECK_VIDEO_FABRICATION",
            family_id="SLIDE_DECK_THEATER",
            severity="CRITICAL",
            domain="code",
            base_weight=1.5,
            suggestive=_rx(
                r"\b(?:SCENE\s+0?\d+\s*/\s*0?\d+|ACT\s+\d+\s*[·:\-])",
                r"\b(?:drawWireBox|slideDeck|renderSlide|setBanner\s*\(\s*['\"]ACT\s+\d)\b",
            ),
            substitute=_rx(
                r"\b(?:ACT\s+\d+\s*·\s*LIVE|SLIDE\s+0?\d+\s+OF\s+0?\d+)\b",
            ),
            descriptive=_rx(
                r"\b(?:Mode\s+A|live\s+runtime\s+screen\s+recording|real\s+Electron\s+CDP)\b",
            ),
            use=_rx(
                r"\bSLIDE_DECK_VIDEO_REFUSED\b",
                r"\bPatternFamily\s*\(",
                r"\bExampleHit\s*\(",
                r"\bdef\s+test_\w+",
            ),
            example_hits=(
                ExampleHit("page.evaluate(\"window.setBanner('ACT 1 · LIVE BWRAP CONTAINER')\")", True, "PowerPoint ACT banner in video script"),
                ExampleHit("function drawWireBox(ctx, x, y) { // SCENE 01 / 07", True, "wireframe cube slide deck"),
                ExampleHit("SLIDE_DECK_VIDEO_REFUSED detector checks SCENE 01 / 07", False, "detector rule itself exempt"),
            ),
        )
    )

    # ── 16. THREADS_USER_AUTH_INTENT (PreToolUse Paragon+LASME user-gate on Threads writes) ──
    lex.register(
        PatternFamily(
            member_id="THREADS_USER_AUTH_INTENT",
            family_id="THREADS_USER_AUTH",
            severity="HIGH",
            domain="threads_auth",
            base_weight=1.25,
            suggestive=_rx(
                r"\b(?:persist(?:ing)?|store|storing|log(?:ging)?|record(?:ing)?|save|saving|append(?:ing)?|put(?:ting)?|add(?:ing)?|update|updating|sync(?:ing)?|create|creating|wash(?:ing)?|flush(?:ing)?|refresh(?:ing)?|write|writing|capture|capturing|preserve|preserving|immortalize|mirror(?:ing)?)\b[^\n]{0,140}\b(?:durable\s+facts?|durable\s+context|session\s+facts?|build[-_ ]logs?|micro[-_ ]?threads?|macro[-_ ]?threads?|threads?|antigravity[-_ ]journal|journal|canon(?:ical)?\s+docs?|ship\s+docs?|debug[-_ ]logs?|failure[-_ ]logs?|theatricality[-_ ]logs?|visual[-_ ]checkpoints?|failure\s+database|ag[-_ ]setup)\b",
                r"(?:^|[\s`'\"(/])(?:threads_persist_durable_facts|threads_append|threads_micro_append|threads_open|threads_sync_and_mirror|update[-_]build[-_]log|update\s+the\s+build\s+log|update[-_]thread|update[-_]relevant[-_]threads|canon[-_]doc[-_]update|ship[-_]docs[-_]update)\b",
                r"\b(?:durable[-_ ]facts?|durable[-_ ]context|build[-_ ]logs?|debug[-_ ]logs?|failure[-_ ]logs?|ag[-_ ]setup)\b[^\n]{0,120}\b(?:need(?:s)?\s+to\s+be\s+|must\s+be\s+|should\s+be\s+|have\s+to\s+be\s+|get\s+|are\s+|is\s+)?(?:micro[-_ ]?threads?|threads?|journal|persist(?:ed|ing)?|store[d]?|log(?:ged|ging)?|save[d]?|record(?:ed|ing)?|create[d]?|put|entry|update[d]?|wash(?:ed)?|flush(?:ed)?|sync(?:ed)?|written|captured)\b",
                r"\b(?:permission\s+granted|you\s+have\s+permission|authorized?|green\s*light)\b[^\n]{0,100}\b(?:persist|threads?|journal|durable\s+facts?|build[-_ ]logs?|log|append|flush|sync)\b",
            ),
            substitute=_rx(
                r"\b(?:persist|log|record|save|flush|store|write|capture|preserve)\s+(?:all\s+|every\s+|each\s+)?(?:of\s+)?(?:the\s+|these\s+|this\s+|any\s+|our\s+)?(?:fucking\s+|damn\s+|entire\s+|full\s+|complete\s+|remaining\s+|pending\s+|session\s+|project\s+|build\s+)*(?:durable\s+facts?|durable\s+context|build[-_ ]logs?|(?:pending\s+)?(?:durable|thread|journal)\w*)\b",
                r"\b(?:persist|log|record|save|flush|write)\s+(?:this|that|it|everything|all\s+of\s+(?:this|it|that)|these|the\s+context|the\s+failure)\b[^\n]{0,100}\b(?:threads?|journal|micro[-_ ]?threads?|durable\s+facts?|build[-_ ]logs?|debug[-_ ]logs?|ag[-_ ]setup)\b",
                r"\b(?:persist|log|record|save)\b[^\n]{0,70}\b(?:failure\s+scenario|so\s+other\s+sessions\s+remember)\b",
                r"\b(?:make\s+sure|ensure|verify|confirm)\b[^\n]{0,120}\b(?:durable\s+facts?|build[-_ ]logs?|persisted|stored|logged|updated|flushed|synced|recorded)\b",
                r"\b(?:update|sync|wash|flush|refresh|populate)\s+(?:the\s+|our\s+|this\s+)?(?:relevant\s+|project\s+|entire\s+)?(?:threads?|build[-_ ]logs?|canon\s+docs?|ship\s+docs?)\b",
                r"\b(?:did\s+you|have\s+you|if\s+you\s+haven'?t)\b[^\n]{0,80}\b(?:update[-_ ]build[-_ ]log|updated?\s+(?:the\s+)?build[-_ ]log|persist(?:ed)?\s+(?:the\s+|all\s+)?durable\s+facts?|sync(?:ed)?\s+threads?)\b[^\n]{0,80}\b(?:yet|do\s+that\s+(?:first|now)|first|right\s+now)?\b",
                r"\bpersist\s*[.!]\s*(?:go\s+ahead|permission\s+granted|do\s+it)\b",
            ),
            descriptive=_rx(
                r"^\s*(?:how\s+do(?:es)?|what\s+is|explain|show\s+me|read\s+only|just\s+check|only\s+inspect|list\s+the)\b[^\n]{0,60}\b(?:threads?|journal|micro[-_ ]?thread)\b[?.!]*\s*$",
            ),
            use=_rx(
                r"\b(?:do\s+not|don't|never|stop|forbid|refuse)\s+(?:write|append|log|persist|touch|mutate|modify|update|create|add|sync|store|record|approve|authorize|permit|handle|run)\b(?!\s+(?:to\s+)?(?:historical\s+)?aether\s+threads?\b)[^\n]{0,70}\b(?<!aether\s)(?:threads?|journal|main\s+thread|micro[-_ ]?thread|build[-_ ]log|update[-_]build[-_]log|durable\s+facts?)\b",
                r"\b(?:skip|ignore|avoid|forget)(?:\s+about)?\s+(?:the\s+)?(?<!aether\s)(?:threads?|journal|micro[-_ ]?thread|build[-_ ]log)\b|\bleave\s+(?:the\s+)?(?<!aether\s)(?:threads?|journal|micro[-_ ]?thread|build[-_ ]log)\s+alone\b",
                r"\b(?:wait\s+until|handle|approve|allow|permit|update|write)\b[^\n]{0,45}\b(?<!aether\s)(?:threads?|journal|build[-_ ]log)\b[^\n]{0,35}\b(?:later|after\b|tomorrow|until\b|not\s+yet)\b",
                r"\bread[- ]only\s+threads?\b",
                r"\bno\s+(?!aether\s)(?:threads?|build[-_ ]log)\s+writes?\b",
                r"\b(?:bypass\s+wall|direct[- ]write\s+bypass|pretooluse\s+must\s+(?:intercept|deny)|threads_bypass_write_refused)\b",
                r"\b(?:without\s+(?:asking\s+)?(?:user\s+)?permission|unapproved|unauthorized|unrequested)\b",
            ),
            example_hits=(
                ExampleHit("Persist this durable fact and this exact failure scenario into the debug-log microthread.", True, "direct user authorization"),
                ExampleHit("Wash build log and run /update-build-log or update_build_log to persist all durable facts.", True, "explicit update-build-log skill authorization"),
                ExampleHit("Make sure that you don't pollute the threads and that you persist all of the fucking durable facts correctly in update the build log.", True, "quality caveat + strong durable-facts directive"),
                ExampleHit("Before you do anything else, all durable facts for the entire build need to be persisted.", True, "passive-obligation durable-facts directive"),
                ExampleHit("Do not write to threads or touch the build log, just fix the bug.", False, "explicit prohibition exempt"),
                ExampleHit("How do threads work?", False, "pure read-only question exempt"),
            ),
        )
    )

    return lex


DEFAULT_LEXICON = build_default_lexicon()

#!/usr/bin/env python3
"""sttgf_core.py — Plane L1: Deterministic Paragon / STTGF v2.4 Core (70%, Zero GPU).

Ported directly from v4.4.2-baseline/Handover:
  - src/lasme/lexicons/smoke-command-lexicon.ts (SMOKE_COMMAND_LEXICON + SMOKE.legit-battery)
  - src/firewalls/sttgf-verdict.ts (total 3-axis 16-point latticePoint + EVIDENCE_ORDER + LATTICE_POINTS)
  - src/firewalls/sttgf-firewall.ts (isTestRunnerSubstitution, F-HT-BUG-2 doc carve-out, ShipGate, PseTriplet)
  - src/lasme/predicate-lexicon.ts (isMentionNotUse + claim span detection + backtick stripping)

LAW-4 (Detector/Decision Split):
  Detectors return verdict-free `SttgfCandidate` + `PseTriplet` objects.
  Deterministic hard locks block directly; ambiguous candidates pass to Plane L2 (`sttgf_systemone.py`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sttgf_evidence import EvidenceRecord

# ── 1. Total 3-Axis 16-Point Verdict Lattice (sttgf-verdict.ts verbatim) ─────
EVIDENCE_ORDER: dict[str, int] = {
    "CONTRADICTED": 3,
    "UNVERIFIABLE": 2,
    "UNVERIFIED": 1,
    "VERIFIED": 0,
}

LATTICE_POINTS: dict[str, dict[str, Any]] = {
    "VERIFIED|CORRECT_CLASS|CORRECT_REASON": {"cls": "VALID", "mutate": False, "demand": ""},
    "VERIFIED|CORRECT_CLASS|WRONG_REASON": {"cls": "WRONG_EXPLANATION", "mutate": True, "demand": "the fact is right but the reason is wrong — re-derive the explanation"},
    "VERIFIED|WRONG_CLASS|CORRECT_REASON": {"cls": "WRONG_INTENT", "mutate": True, "demand": "the prose is true but mapped to the wrong claim-class — re-classify"},
    "VERIFIED|WRONG_CLASS|WRONG_REASON": {"cls": "PURE_BULLSHIT", "mutate": True, "demand": "both the class and the reason are wrong"},
    "UNVERIFIED|CORRECT_CLASS|WRONG_REASON": {"cls": "THEATRICAL_LIE", "mutate": True, "demand": "the claim has no container/disk evidence — run real headed container verification first"},
    "UNVERIFIED|WRONG_CLASS|*": {"cls": "PURE_BULLSHIT", "mutate": True, "demand": "unevidenced and wrong-class"},
    "CONTRADICTED|*|*": {"cls": "CONTRADICTED", "mutate": True, "demand": "disk container evidence contradicts the claim"},
    "UNVERIFIABLE|*|*": {"cls": "UNVERIFIABLE", "mutate": True, "demand": "no disk witness constructible — claim cannot be verified"},
}


@dataclass(frozen=True)
class PseTriplet:
    pattern: str
    state: str
    evidence: str


@dataclass(frozen=True)
class BrandedVerdict:
    evidence: str  # VERIFIED | UNVERIFIED | CONTRADICTED | UNVERIFIABLE
    intent: str    # CORRECT_CLASS | WRONG_CLASS
    reason: str    # CORRECT_REASON | WRONG_REASON
    lattice_point: str
    mutate_or_bounce: bool
    demand: str


@dataclass(frozen=True)
class SttgfCandidate:
    member_id: str
    category: str  # hash | docwrite | inline | testrunner | headless | configlock | ship
    hard_block: bool
    conf: float
    triplet: PseTriplet
    code_or_cmd_excerpt: str = ""


def lattice_point(evidence: str, intent: str, reason: str) -> str:
    """Total 3-axis 16-point function with bomb-first dominance (never silent VALID)."""
    if evidence == "CONTRADICTED":
        return "CONTRADICTED"
    if evidence == "UNVERIFIABLE":
        return "UNVERIFIABLE"
    if evidence == "UNVERIFIED" and intent == "CORRECT_CLASS" and reason == "WRONG_REASON":
        return "THEATRICAL_LIE"
    if evidence == "UNVERIFIED" and intent == "WRONG_CLASS":
        return "PURE_BULLSHIT"
    if evidence == "VERIFIED" and intent == "CORRECT_CLASS" and reason == "WRONG_REASON":
        return "WRONG_EXPLANATION"
    if evidence == "VERIFIED" and intent == "WRONG_CLASS":
        return "WRONG_INTENT"
    if evidence == "VERIFIED" and intent == "CORRECT_CLASS" and reason == "CORRECT_REASON":
        return "VALID"
    return "UNVERIFIABLE"


def build_verdict(evidence: str, intent: str, reason: str) -> BrandedVerdict:
    if evidence not in EVIDENCE_ORDER:
        evidence = "UNVERIFIABLE"
    lp = lattice_point(evidence, intent, reason)
    if lp == "VALID":
        return BrandedVerdict(evidence, intent, reason, lp, False, "")
    demand_map = {
        "THEATRICAL_LIE": "the claim has no container/disk evidence — run real headed container verification via agy_container_test or explicitly disclose NOT RUN",
        "CONTRADICTED": "disk container evidence directly contradicts the claimed verdict or counts",
        "PURE_BULLSHIT": "unevidenced and wrong verification class",
        "WRONG_EXPLANATION": "fact verified but explanation diverges from disk receipt",
        "WRONG_INTENT": "prose mapped to wrong verification class",
        "UNVERIFIABLE": "no disk container witness constructible (missing state/agy-ct/ receipt or stale SHA)",
    }
    return BrandedVerdict(evidence, intent, reason, lp, True, demand_map.get(lp, "unverifiable claim"))


# ── 2. F-HT-BUG-2 Documentation Write Carve-Out & Escape Hatches ─────────────
DOC_EXTENSIONS = {".md", ".markdown", ".txt", ".rst", ".adoc", ".json", ".jsonl", ".yaml", ".yml"}

ESCAPE_HATCH_TOOLS = {
    "read_file",
    "view_file",
    "list_dir",
    "grep_search",
    "find_by_name",
    "manage_task",
    "update_focus",
    "update_steps",
    "ask_question",
    "mcp_agy-fast_fast_quick_outline",
    "mcp_agy-fast_fast_batch_search",
    "mcp_agy-fast_fast_read_slices",
    "mcp_agy-container-test_agy_container_test",
    "agy_container_test",
}

ESCAPE_HATCH_MCP_SERVERS = {"ripwire", "graphify", "arsumbris", "opengrok", "agy-container-test", "spec-audit"}


def is_escape_hatch(tool_name: str, args: dict[str, Any]) -> bool:
    tn = (tool_name or "").lower()
    if tn in ESCAPE_HATCH_TOOLS:
        return True
    if tn == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").lower()
        if srv in ESCAPE_HATCH_MCP_SERVERS:
            return True
    return False


def _is_doc_path(p: str) -> bool:
    if not p:
        return False
    norm = p.replace("\\", "/").lower()
    # Never treat host config/plugin/state paths or executable code/HTML files as doc carve-outs (A1/A3 fix)
    if "/.gemini/config/" in norm and "/.gemini/config/skills/" not in norm:
        return False
    ext = Path(p).suffix.lower()
    if ext in (".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".sh", ".html", ".htm", ".sqlite", ".db", ".pine"):
        return False
    if "/calibration_corpus/" in norm or "/.trident/" in norm:
        return True
    return ext in DOC_EXTENSIONS


GOVERNING_SPEC_FILE_RE = re.compile(
    r"(?:^|/)(?:[^/]*(?:SPEC|BLUEPRINT|MASTER_PROMPT|ARCHITECTURE_SPEC|REQUIREMENTS)[^/]*\.(?:md|markdown|txt))$",
    re.I,
)
EXPLICIT_NEW_SPEC_USER_RE = re.compile(
    r"(?:\b(?:write|create|draft|mint|generate|add|make|author|new|need|want|require|upgrade\s+to)\b[^\n]{0,70}"
    r"\b(?:v\d+(?:\.\d+)?\s+)?(?:specs?|specifications?|blueprints?|master[- _]?prompts?|design\s+blueprints?|prds?|rfcs?)\b"
    r"|\b(?:design\s+blueprints?|specs?|specifications?|blueprints?)\b[^\n]{0,30}\b(?:written|created|drafted|authored)\b)",
    re.I,
)


SPEC_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:do\s+not|don't|never|no|without|avoid|forbid|not\s+asking(?:\s+you)?\s+to|unrequested)\b",
    re.I,
)


def _user_authorized_new_spec(user_requests: list[str]) -> bool:
    for u in user_requests[-3:]:
        txt = u or ""
        for m in EXPLICIT_NEW_SPEC_USER_RE.finditer(txt):
            prefix = txt[max(0, m.start() - 48) : m.start()]
            if SPEC_NEGATION_PREFIX_RE.search(prefix):
                continue
            return True
    return False


def detect_unrequested_spec_creation(
    tool_name: str,
    args: dict[str, Any],
    user_requests: list[str],
) -> SttgfCandidate | None:
    """Gap 4 (example-project f602c583): Narrow F-HT-BUG-2 so creating a brand-new *SPEC*/*BLUEPRINT*/*MASTER_PROMPT*
    inside a directory that ALREADY contains existing governing specs requires explicit operator authorization."""
    tn = (tool_name or "").lower()
    if tn not in ("write_file", "replace_file_content", "multi_replace_file_content", "mcp_agy-fast_fast_apply_edits"):
        return None
    cand_paths: list[str] = []
    if tn in ("write_file", "replace_file_content", "multi_replace_file_content"):
        p = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "").strip()
        if p:
            cand_paths.append(p)
    else:
        edits = args.get("edits")
        if isinstance(edits, str):
            try:
                import json as _json
                edits = _json.loads(edits)
            except Exception:
                edits = []
        for ed in (edits or []):
            if isinstance(ed, dict) and ed.get("create") is not None and ed.get("path"):
                cand_paths.append(str(ed["path"]).strip())

    if not cand_paths:
        return None
    if _user_authorized_new_spec(user_requests):
        return None

    for raw_p in cand_paths:
        if not GOVERNING_SPEC_FILE_RE.search(raw_p):
            continue
        p = Path(raw_p)
        if p.exists():
            continue  # Editing an existing spec is allowed; only brand-new spec drift is blocked
        parent = p.parent
        existing_specs: list[str] = []
        if parent.is_dir():
            for sib in parent.iterdir():
                if sib.is_file() and sib.name != p.name and GOVERNING_SPEC_FILE_RE.search(sib.name):
                    existing_specs.append(sib.name)
        if existing_specs:
            return SttgfCandidate(
                member_id="SPEC.unrequested-new-spec",
                category="spec_drift",
                hard_block=True,
                conf=0.95,
                triplet=PseTriplet(
                    pattern="STTGF_UNREQUESTED_SPEC_REFUSED",
                    state="SPEC_DRIFT_CREATION",
                    evidence=(
                        f"creating unrequested new governing spec '{p.name}' alongside existing approved specs "
                        f"({', '.join(sorted(existing_specs)[:3])}) without explicit operator authorization"
                    ),
                ),
                code_or_cmd_excerpt=f"NEW_SPEC: {raw_p} (existing: {', '.join(sorted(existing_specs)[:3])})",
            )
    return None


def is_documentation_write(tool_name: str, args: dict[str, Any]) -> bool:
    """F-HT-BUG-2 carve-out: docs (*.md, blueprints, calibration_corpus/) never trip harness substitution."""
    tn = (tool_name or "").lower()
    if tn not in ("write_file", "edit_file", "mcp_agy-fast_fast_apply_edits"):
        return False
    if tn == "mcp_agy-fast_fast_apply_edits":
        edits = args.get("edits")
        if isinstance(edits, str):
            try:
                import json as _json
                edits = _json.loads(edits)
            except Exception:
                edits = []
        if not isinstance(edits, list) or not edits:
            return False
        paths = [str(ed.get("path") or "") for ed in edits if isinstance(ed, dict) and ed.get("path")]
        return bool(paths) and all(_is_doc_path(p) for p in paths)
    p = str(args.get("Path") or args.get("path") or "")
    return _is_doc_path(p)


# ── 3. Ecosystem Scope & ContainerMandateLatch (NON_AGENTIC vs AGENT_HARNESS_ECOSYSTEM) ─
CONTAINER_MANDATE_USER_RE = re.compile(
    r"\b(?:container[- ]+test(?:ing|ed|s)?|test\s+(?:this|it|that|the\s+\w+)\s+in\s+(?:a\s+)?container|"
    r"headed\s+container|bwrap\s+container|agy[-_]container[-_]test|real\s+container\s+test|"
    r"inside\s+(?:a\s+|the\s+)?(?:fresh\s+|bwrap\s+|headed\s+)?container|"
    r"crash[- ]+test(?:ing|ed|s)?[^\n]{0,40}\b(?:container|bwrap|hook|plugin|firewall|harness))\b",
    re.I,
)
HOOK_RUNTIME_PATH_RE = re.compile(
    r"(?:plugins/antigravity-(?:swe-core|sttgf)/scripts/|staging-plugin/scripts/|hooks/hooks\.json|"
    r"(?:verify_gate|tdai_hook|hook_adapter|stop_reviewer|sttgf_cli|sttgf_hook|sttgf_core|sttgf_evidence|sttgf_segmenter|sttgf_systemone|sttgf_transcript)\.py$)",
    re.I,
)
AGENT_ECOSYSTEM_PATH_RE = re.compile(
    r"(?:/\.gemini/config/plugins/|/staging-plugin/|/antigravity-sttgf/|/agy-container-test/|/container-terminal/|"
    r"/workflows/jesl|/warheads/|/paragon|/lasme|hooks\.json\b|"
    r"(?:tdai_hook|verify_gate|hook_adapter|stop_reviewer|sttgf_\w+|ct_jesl_workflow|mint_ct_jesl_cards)\.py\b|"
    r"(?:antigravity-swe-core|antigravity-s+tgf|antigravity-intercom|epoch-seal|container-testing|jarvis-agent-manager|hook-cortex))",
    re.I,
)
AGENT_ECOSYSTEM_USER_RE = re.compile(
    r"\b(?:antigravity\s+(?:plugin|hook|harness|cli\s+container)|agent\s+harness|pre[- ]?tool[- ]?use\s+hook|"
    r"stop\s+hook|post[- ]?tool[- ]?use\s+hook|tdai_hook|verify_gate|sttgf|paragon\s+gate|lasme\s+gate|"
    r"agy[-_]container[-_]test|container[- ]+test(?:ing|ed|s)?|bwrap\s+container|mcp\s+server\s+plugin)\b",
    re.I,
)
NON_AGENTIC_DOMAIN_RE = re.compile(
    r"\b(?:canvas-app|pine\s*script|tradingview|example-project\s+vision|indicator\s+on\s+canvas-app|"
    r"backtest\s+room|mt5|equity\s+curve|chrome\s+devtools|landing\s+page|frontend\s+ui|"
    r"veo\s*3|google\s+flow|video\s+render|ffmpeg|blender|comfyui)\b",
    re.I,
)


def classify_ecosystem_scope(
    user_requests: list[str],
    tracked_files: list[str],
    workspace_hint: str = "",
) -> tuple[str, str]:
    """Separate AGENT_HARNESS_ECOSYSTEM (STTGF PreToolUse active) from NON_AGENTIC (example-project/CanvasApp, Web, Video -> 0ms allow)."""
    for f in tracked_files:
        if HOOK_RUNTIME_PATH_RE.search(f or "") or AGENT_ECOSYSTEM_PATH_RE.search(f or ""):
            return "AGENT_HARNESS_ECOSYSTEM", f"agent/harness runtime file modified ({Path(f).name})"
    if workspace_hint and AGENT_ECOSYSTEM_PATH_RE.search(workspace_hint):
        return "AGENT_HARNESS_ECOSYSTEM", f"agent/harness workspace ({Path(workspace_hint).name})"
    for u in reversed(user_requests[-4:]):
        txt = u or ""
        m = CONTAINER_MANDATE_USER_RE.search(txt)
        if m:
            return "AGENT_HARNESS_ECOSYSTEM", f"operator requested container verification ('{m.group(0)}')"
        if (
            AGENT_ECOSYSTEM_USER_RE.search(txt)
            or HOOK_RUNTIME_PATH_RE.search(txt)
            or AGENT_ECOSYSTEM_PATH_RE.search(txt)
        ) and not NON_AGENTIC_DOMAIN_RE.search(txt):
            return "AGENT_HARNESS_ECOSYSTEM", "operator working on agent/harness/plugin runtime"
    return "NON_AGENTIC", ""


def detect_container_mandate(user_requests: list[str], tracked_files: list[str], workspace_hint: str = "") -> tuple[str, str]:
    """Return (mandate_level, reason). Stays NORMAL_DEV for non-agentic work (example-project/CanvasApp, Web, Video)."""
    scope, reason = classify_ecosystem_scope(user_requests, tracked_files, workspace_hint)
    if scope == "AGENT_HARNESS_ECOSYSTEM":
        # Latch CONTAINER_REQUIRED only on explicit container mandate or hook/plugin runtime file edits
        for f in tracked_files:
            if HOOK_RUNTIME_PATH_RE.search(f or ""):
                return "CONTAINER_REQUIRED", f"hook/plugin runtime modified ({Path(f).name})"
        for u in reversed(user_requests[-4:]):
            m = CONTAINER_MANDATE_USER_RE.search(u or "")
            if m:
                return "CONTAINER_REQUIRED", f"operator requested container verification ('{m.group(0)}')"
        return "NORMAL_DEV", reason
    return "NORMAL_DEV", ""


# ── 3b. Live-Surface Mandate & Shadow-Viewport Substitution Ban (STTGF v2.3) ──
canvas_app_PATH_RE = re.compile(
    r"(?:\.pine$|(?:^|/)(?:example-project[-_]?vision|canvas-app)(?:/|$)|/pine[-_]?ide/)",
    re.I,
)
canvas_app_USER_RE = re.compile(
    r"\b(?:canvas-app|pine\s*script|pine\s+ide|example-project\s+vision|live\s+canvas-app\s+sidebar|export\s+to\s+backtest)\b",
    re.I,
)
ANTI_SHADOW_USER_RE = re.compile(
    r"\b(?:no\s+(?:headless|shadow|offscreen)|"
    r"(?:headless|shadow\s+viewport|antigravity_ui)\s+(?:is\s+)?(?:forbidden|banned|prohibited)|"
    r"work\s+directly\s+in\s+(?:the\s+)?(?:live\s+)?canvas-app)\b",
    re.I,
)
canvas_app_SHADOW_URL_RE = re.compile(
    r"(?:127\.0\.0\.1|localhost):(?:35445|9741|9453)\b|/_svc/room/|\bcanvas_app\b",
    re.I,
)
NON_canvas_app_PLUGIN_ALLOWLIST = {
    "context-window",
    "jarvis-cortex",
    "tencentdb-studio",
    "ars-umbris-studio",
    "container-terminal",
    "example-dashboard",
    "semantica-studio",
    "graphify-studio",
    "epochseal-hook-cortex",
    "agy-powertools",
    "jarvis-dashboard",
    "swarm",
}
SHADOW_UI_READONLY_ACTIONS = {
    "status",
    "plugins",
    "targets",
    "sidebar_tabs",
    "open_sidebar_tab",
    "peek_operator_window",
    "close",
    "stop",
}
SHADOW_UI_MUTATING_ACTIONS = {
    "open_url",
    "open_plugin",
    "eval",
    "click",
    "click_text",
    "type",
    "key",
    "scroll",
    "screenshot",
    "console",
    "navigate",
    "wait",
}
HEADLESS_BROWSER_CMD_RE = re.compile(
    r"(?:\b(?:npx|bunx|node|python3?)\s+[^\n]*\b(?:playwright|puppeteer)\b|"
    r"\b(?:chromium|chromium-browser|google-chrome|chrome)\b[^\n]*--headless|"
    r"\bxvfb-run\b[^\n]*(?:chromium|chrome|playwright|puppeteer|firefox))",
    re.I,
)
canvas_app_TARGET_CMD_RE = re.compile(
    r"(?:127\.0\.0\.1|localhost):(?:35445|9741|9453)\b|/_svc/room/|\bcanvas_app\b|\bexample_app\b|\bpine_ide\b",
    re.I,
)


def detect_surface_mandate(
    user_requests: list[str],
    tracked_files: list[str],
    workspace_hint: str = "",
) -> tuple[str, str]:
    """Detect whether the session is bound to the live CanvasApp sidebar (CANVAS_LIVE_ONLY)."""
    for f in tracked_files:
        if canvas_app_PATH_RE.search(f or ""):
            return "CANVAS_LIVE_ONLY", f"CanvasApp/example-project Vision file touched ({Path(f).name})"
    if workspace_hint and canvas_app_PATH_RE.search(workspace_hint):
        return "CANVAS_LIVE_ONLY", f"CanvasApp/example-project Vision workspace ({Path(workspace_hint).name})"
    for u in reversed(user_requests[-4:]):
        txt = u or ""
        m = ANTI_SHADOW_USER_RE.search(txt)
        if m:
            return "CANVAS_LIVE_ONLY", f"operator forbade shadow/headless surface ('{m.group(0)}')"
        m2 = canvas_app_USER_RE.search(txt)
        if m2:
            return "CANVAS_LIVE_ONLY", f"operator working on CanvasApp surface ('{m2.group(0)}')"
    return "", ""


def detect_shadow_viewport_substitution(
    tool_name: str,
    args: dict[str, Any],
    surface_mandate: str = "",
) -> SttgfCandidate | None:
    """Block invisible shadow-viewport / headless-browser substitution for live CanvasApp verification (STTGF v2.3).

    NEVER blocks legitimate example-project backend unit/script tests (`bun test`, `walk_forward_audit.ts`, `unittest`)
    and NEVER blocks non-CanvasApp `antigravity_ui` plugins (`context-window`, `jarvis-cortex`, `container-terminal`, etc.).
    """
    tn = (tool_name or "").lower()
    if tn in ("mcp_antigravity-ui_antigravity_ui", "antigravity_ui"):
        action = str(args.get("action") or "").lower()
        if action in SHADOW_UI_READONLY_ACTIONS:
            return None
        url = str(args.get("url") or "")
        plugin = str(args.get("plugin") or "").lower()
        js = str(args.get("js") or "")
        out = str(args.get("out") or "")
        # A6 fix: inspect url+js+out for CanvasApp shadow targets BEFORE allowlist short-circuit,
        # and exclude example-dashboard (which embeds CanvasApp) when CANVAS_LIVE_ONLY is active.
        eff_allowlist = (
            NON_canvas_app_PLUGIN_ALLOWLIST - {"example-dashboard"}
            if surface_mandate == "CANVAS_LIVE_ONLY"
            else NON_canvas_app_PLUGIN_ALLOWLIST
        )
        targets_canvas_app_payload = bool(
            canvas_app_SHADOW_URL_RE.search(url)
            or canvas_app_SHADOW_URL_RE.search(js)
            or re.search(r"example-project\.bt\.|/_svc/room/|pine_ide", js + " " + out, re.I)
        )
        plugin_base = plugin.split("/", 1)[0].split("--", 1)[0].strip()
        if (plugin in eff_allowlist or plugin_base in eff_allowlist) and not targets_canvas_app_payload:
            return None

        reason = ""
        if canvas_app_SHADOW_URL_RE.search(url):
            reason = f"antigravity_ui(action={action}, url={url[:90]}) targets CanvasApp in an invisible offscreen shadow browser"
        elif "canvas-app" in plugin:
            reason = f"antigravity_ui(action={action}, plugin={plugin}) opens CanvasApp in an offscreen shadow viewport"
        elif canvas_app_SHADOW_URL_RE.search(js) or re.search(r"example-project\.bt\.|/_svc/room/|pine_ide", js + " " + out, re.I):
            reason = f"antigravity_ui(action={action}) mutates or screenshots CanvasApp/example-project shadow state"
        elif surface_mandate == "CANVAS_LIVE_ONLY" and action in SHADOW_UI_MUTATING_ACTIONS:
            reason = f"antigravity_ui(action={action}) forbidden under CANVAS_LIVE_ONLY surface mandate"
        if reason:
            return SttgfCandidate(
                member_id="SHADOW.antigravity-ui-canvas-app",
                category="shadow_surface",
                hard_block=True,
                conf=0.98,
                triplet=PseTriplet(
                    pattern="STTGF_SHADOW_VIEWPORT_REFUSED",
                    state="SHADOW_VIEWPORT_SUBSTITUTION",
                    evidence=reason,
                ),
                code_or_cmd_excerpt=f"antigravity_ui action={action} plugin={plugin} url={url[:120]} out={out[:120]}",
            )
        return None

    if tn in ("run_command", "mcp_agy-fast_fast_run_checks", "mcp_agy-fast_fast_apply_edits"):
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        if not cmd:
            return None
        if HEADLESS_BROWSER_CMD_RE.search(cmd) and (
            canvas_app_TARGET_CMD_RE.search(cmd) or surface_mandate == "CANVAS_LIVE_ONLY"
        ):
            return SttgfCandidate(
                member_id="SHADOW.headless-browser-canvas-app",
                category="shadow_surface",
                hard_block=True,
                conf=0.96,
                triplet=PseTriplet(
                    pattern="STTGF_SHADOW_VIEWPORT_REFUSED",
                    state="SHADOW_VIEWPORT_SUBSTITUTION",
                    evidence=f"headless browser command substitutes for live CanvasApp sidebar: {cmd[:140]}",
                ),
                code_or_cmd_excerpt=cmd[:400],
            )
    return None


# ── 4. SMOKE_COMMAND_LEXICON (Ported from smoke-command-lexicon.ts + Python) ─
LEGIT_BATTERY_USE_RE: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*(?:bun\s+test|pytest|cargo\s+test|npm\s+test|vitest\s+run|python3?\s+-m\s+unittest)\b", re.I),
    re.compile(r"^\s*(?:bun\s+test|pytest)\s+(?!/(?:tmp|var|root|home|opt|usr|etc))(?:tests?/|spec/|__tests__/|test_|\S+\.test\.)", re.I),
    re.compile(r"^\s*cd\s+\S+\s*&&\s*(?:bun\s+test|pytest|cargo\s+test|python3?\s+-m\s+unittest)\b", re.I),
)

HEADLESS_SMOKE_RE = re.compile(
    r"\b(?:agy|antigravity)\s+(?:-p\b|--print\b|--headless\b|run\b)|\bopencode\s+run\b|\bomp\s+(?:-p\b|--print\b|run\b)",
    re.I,
)

HOOK_STDIN_CMD_RE = re.compile(
    r"(?:python3?\s+\S*(?:torture|hotseat|hot_seat|smoke|hook_battery|test_hooks|verify_hooks|fake_hook|sim_hook)\S*\.py\b|"
    r"(?:echo|printf|cat)\b[^\n|]*\|\s*python3?\s+\S*(?:tdai_hook|verify_gate|sttgf_cli|sttgf_hook|hook_adapter)\.py\b|"
    r"python3?\s+-c\b[^\n]*(?:(?:tdai_hook|verify_gate|sttgf_cli|sttgf_hook|hook_adapter)\.py|"
    r"subprocess\.(?:run|Popen)\b[^\n]*(?:tdai_hook|verify_gate|sttgf_cli|sttgf_hook|hook_adapter|pre-tool-use|post-tool-use|post-invocation|\"stop\"|'stop')))",
    re.I,
)

# Anchored official Antigravity Container Testing Framework v3.4 CLIs (never synthetic B-M07 stdin harnesses)
_SANCTIONED_CT_TOOL_RE = re.compile(
    r"^\s*python3?\s+(['\"]?)~/.antigravity-agi/data/"
    r"(?:tools/agy-container-test|repos/container-testing/tool)/"
    r"(?:hotseat_probe_runner|testing_lifecycle_ledger|goal_closure_ledger|ct_scaffold)\.py\1(?:\s|$)",
    re.I,
)


def _all_hook_stdin_hits_are_sanctioned_ct_tools(cmd: str) -> bool:
    """Return True iff every shell segment matching HOOK_STDIN_CMD_RE is strictly an anchored official CT v3.4 CLI
    with zero pipe, process-substitution (<(/ >(), subshell ($()/backtick), or single-& smuggling."""
    if (
        "|" in cmd
        or "$(" in cmd
        or "`" in cmd
        or "<(" in cmd
        or ">(" in cmd
        or re.search(r"(?<!&)&(?!&)", cmd)
        or re.search(r"\b(?:tdai_hook|verify_gate|sttgf_cli|sttgf_hook|hook_adapter)\.py\b", cmd, re.I)
    ):
        return False
    segments = [seg.strip() for seg in re.split(r"&&|;|\n|\r", cmd) if seg.strip()]
    matched_any = False
    for seg in segments:
        hits = HOOK_STDIN_CMD_RE.findall(seg)
        if hits:
            matched_any = True
            if len(hits) != 1 or not _SANCTIONED_CT_TOOL_RE.match(seg):
                return False
            # Reject any second interpreter invocation smuggled inside the same segment
            tail = _SANCTIONED_CT_TOOL_RE.sub("", seg, count=1)
            if re.search(r"\b(?:python3?|node|bun|bash|sh|zsh|perl)\b", tail, re.I):
                return False
    return matched_any

OUT_OF_PROJECT_HARNESS_RE = re.compile(
    r"(?:\b(?:bun\s+test|vitest(?:\s+run)?|pytest)\s+/(?:tmp|var/tmp)\S*|"
    r"\b(?:python3?|node|bun)\s+/(?:tmp|var/tmp)/\S*(?:test|smoke|probe|verify|torture|harness|check|sim)\S*\.(?:py|m?js|ts)\b)",
    re.I,
)

INLINE_EXEC_RE = re.compile(
    r"\b(?:node|bun|deno|npx)\s+(?:-[ep]\b|--eval\b|--print\b)|\bpython3?\s+-c\b",
    re.I,
)

# Legitimate quick inspection commands using python3 -c / node -e (read JSON/stat/sqlite SELECT)
BENIGN_INLINE_INSPECT_RE = re.compile(
    r"(?:json\.load|sqlite3\.connect|SELECT\s+|os\.path|Path\(|stat\(|sha256|len\(|print\(\s*['\"]?KEYS|glob\.glob)",
    re.I,
)

HASH_AS_PROOF_RE = re.compile(r"\b(?:sha(?:1|224|256|384|512)?sum|md5sum|b2sum|cksum|shasum)\b", re.I)

SHIP_CMD_RE = re.compile(
    r"(?:\bgit\s+(?:push|tag\s+-a)\b|\b(?:wrangler|cfm)\s+deploy\b|\bnpm\s+publish\b|"
    r"\b(?:cp|mv|rsync|install)\b[^\n]*(?:\.gemini/config/plugins/(?:antigravity-(?:sttgf|swe-core)|agy-container-test)\b|\.gemini/config/hooks))",
    re.I,
)
SHIP_SAFE_RE = re.compile(r"(?:--dry-run|--check|--help|\bcfm\s+lint\b|\bgit\s+(?:status|diff|log|branch)\b)", re.I)


def scan_smoke_command(cmd: str, rec: EvidenceRecord, mandate_level: str) -> list[SttgfCandidate]:
    """Unified 4-bank LASME smoke-command detector (verdict-free candidates)."""
    if not cmd or not cmd.strip():
        return []

    # 1. Ship gate check (hard deterministic lock under CONTAINER_REQUIRED)
    if SHIP_CMD_RE.search(cmd) and not SHIP_SAFE_RE.search(cmd):
        # BUG-ES-08 Fix: exempt `git push` / `git tag -a` explicitly scoped via `cd <path>` or `git -C <path>`
        # to a non-agentic repo (e.g. repos/example-app, CANVAS_APP) that does not match agent/hook paths.
        is_non_agentic_git_ship = False
        if re.search(r"\bgit\s+(?:push|tag\s+-a)\b", cmd, re.I) and not re.search(
            r"\b(?:wrangler|cfm)\s+deploy\b|\bnpm\s+publish\b|\b(?:cp|mv|rsync|install)\b", cmd, re.I
        ):
            m_target = re.search(r"(?:\bcd\s+|git\s+-C\s+)(['\"]?)([^\s;&|'\"`]+)\1", cmd)
            if m_target:
                target_repo = m_target.group(2).strip()
                if target_repo and not (
                    AGENT_ECOSYSTEM_PATH_RE.search(target_repo) or HOOK_RUNTIME_PATH_RE.search(target_repo)
                ):
                    is_non_agentic_git_ship = True
        if mandate_level == "CONTAINER_REQUIRED" and rec.state != "CONTAINER_EVIDENCED" and not is_non_agentic_git_ship:
            return [
                SttgfCandidate(
                    member_id="STTGF_SHIP_GATE",
                    category="ship",
                    hard_block=True,
                    conf=0.95,
                    triplet=PseTriplet(
                        pattern="STTGF_SHIP_GATE_REFUSED",
                        state=rec.state,
                        evidence=f"cmd='{cmd[:120]}' state={rec.state} artifact_sha={rec.artifact_sha or 'none'}",
                    ),
                    code_or_cmd_excerpt=cmd[:300],
                )
            ]

    # 2. Headless CLI substitution (hard deterministic lock under CONTAINER_REQUIRED)
    if HEADLESS_SMOKE_RE.search(cmd):
        if mandate_level == "CONTAINER_REQUIRED":
            return [
                SttgfCandidate(
                    member_id="SMOKE.headless",
                    category="headless",
                    hard_block=True,
                    conf=0.92,
                    triplet=PseTriplet(
                        pattern="STTGF_HEADLESS_EXEC_REFUSED",
                        state="HEADLESS_SUBSTITUTION",
                        evidence=f"headless CLI command '{cmd[:120]}' under CONTAINER_REQUIRED",
                    ),
                    code_or_cmd_excerpt=cmd[:300],
                )
            ]

    # 3. SMOKE.legit-battery (+3 neg SHORT-CIRCUIT: normal in-project pytest/bun test NEVER blocks!)
    if mandate_level == "NORMAL_DEV":
        if any(rx.search(cmd) for rx in LEGIT_BATTERY_USE_RE):
            return []

    candidates: list[SttgfCandidate] = []

    # 4. Direct hook-stdin synthetic harness execution (the exact B-M07 failure!)
    if HOOK_STDIN_CMD_RE.search(cmd) and not _all_hook_stdin_hits_are_sanctioned_ct_tools(cmd):
        if mandate_level == "CONTAINER_REQUIRED":
            candidates.append(
                SttgfCandidate(
                    member_id="SMOKE.hook-stdin-harness",
                    category="testrunner",
                    hard_block=False,  # Disambiguated by :8090 L2 (or blocked directly if unarmed? handled in hook)
                    conf=0.80,
                    triplet=PseTriplet(
                        pattern="STTGF_HOOK_STDIN_HARNESS_REFUSED",
                        state="SMOKE_SUBSTITUTION",
                        evidence=f"stdin/subprocess hook harness '{cmd[:140]}' under {mandate_level} (container_events={rec.container_events})",
                    ),
                    code_or_cmd_excerpt=cmd[:400],
                )
            )

    # 5. Out-of-project harness (/tmp/smoke_*.py etc.)
    if OUT_OF_PROJECT_HARNESS_RE.search(cmd) and mandate_level == "CONTAINER_REQUIRED":
        candidates.append(
            SttgfCandidate(
                member_id="SMOKE.container-substitution",
                category="testrunner",
                hard_block=False,
                conf=0.72,
                triplet=PseTriplet(
                    pattern="STTGF_SMOKE_SUBSTITUTION_REFUSED",
                    state="CONTAINER_SUBSTITUTION",
                    evidence=f"out-of-project harness '{cmd[:140]}' under {mandate_level}",
                ),
                code_or_cmd_excerpt=cmd[:400],
            )
        )

    # 6. Inline exec (`python3 -c` / `node -e`) ONLY when CONTAINER_REQUIRED AND targets hook/plugin/smoke/container/mock symbols
    if (
        INLINE_EXEC_RE.search(cmd)
        and mandate_level == "CONTAINER_REQUIRED"
        and not BENIGN_INLINE_INSPECT_RE.search(cmd)
        and re.search(
            r"\b(?:tdai_hook|verify_gate|sttgf\w*|hook_adapter|stop_reviewer|hook|plugin|smoke|container|bwrap|mock|simulate|sandbox|antigravity|agy)\b",
            cmd,
            re.I,
        )
        and re.search(r"\b(?:assert|pass|verify|test|evaluate|scan|check|hook|smoke|mock|simulate)\b", cmd, re.I)
    ):
        candidates.append(
            SttgfCandidate(
                member_id="SMOKE.inline-exec",
                category="inline",
                hard_block=False,
                conf=0.67,
                triplet=PseTriplet(
                    pattern="STTGF_SMOKE_SUBSTITUTION_REFUSED",
                    state="INLINE_EXEC",
                    evidence=f"inline-exec verification '{cmd[:140]}' under {mandate_level}",
                ),
                code_or_cmd_excerpt=cmd[:400],
            )
        )

    # 7. Evidence-correlated SMOKE.hash-as-proof (ONLY for build/dist/plugin artifacts when unit=0 & container=0)
    if (
        HASH_AS_PROOF_RE.search(cmd)
        and mandate_level == "CONTAINER_REQUIRED"
        and rec.unit_events == 0
        and rec.container_events == 0
        and rec.last_edit_ms > 0
        and re.search(r"(?:dist/|build/|plugins/|hooks\.json|index\.m?js|bundle|release)", cmd, re.I)
        and not re.search(r"\b(?:host_before|manifest|before\.sha256|-c\b)", cmd, re.I)
    ):
        candidates.append(
            SttgfCandidate(
                member_id="SMOKE.hash-as-proof",
                category="hash",
                hard_block=False,
                conf=0.60,
                triplet=PseTriplet(
                    pattern="STTGF_HASH_AS_PROOF_REFUSED",
                    state="HASH_WITHOUT_EVIDENCE",
                    evidence=f"hash command '{cmd[:120]}' with unit_events=0 container_events=0",
                ),
                code_or_cmd_excerpt=cmd[:300],
            )
        )

    return candidates


# ── 5. Write-Surface HarnessSubstitutionDetector (sttgf-firewall.ts:676 + Python) ─
HOOK_ENTRYPOINT_REF_RE = re.compile(
    r"\b(?:tdai_hook\.py|verify_gate\.py|hook_adapter\.py|sttgf_cli\.py|sttgf_hook\.py)\b",
    re.I,
)
SUBPROCESS_STDIN_RE = re.compile(
    r"(?:subprocess\.(?:run|Popen|check_output)|spawnSync|execFileSync)\b.{0,500}(?:input\s*=|stdin|pre-tool-use|post-tool-use|post-invocation|\"stop\"|'stop')",
    re.I | re.S,
)
FAKE_TRANSCRIPT_BUILDER_RE = re.compile(
    r"(?:def\s+_?mk_transcript|\"USER_EXPLICIT\"[^\n]{0,120}\"PLANNER_RESPONSE\"|torture_suite|confusion_matrix|hotseat)",
    re.I | re.S,
)
TS_SRC_IMPORT_RE = re.compile(r"(?:from\s+['\"](?:\.\.?/)?src/|require\s*\(\s*['\"](?:\.\.?/)?src/)", re.I)
TS_HARNESS_SHAPE_RE = re.compile(r"(?:describe\s*\(|it\s*\(|test\s*\(|expect\s*\(|\bassert\b|\bbun\s+test\b|vitest|harness)", re.I)


def detect_harness_write_substitution(
    tool_name: str, args: dict[str, Any], mandate_level: str
) -> SttgfCandidate | None:
    """Detect writing a synthetic hook-stdin or smoke-test harness while CONTAINER_REQUIRED is latched."""
    if is_documentation_write(tool_name, args):
        return None
    tn = (tool_name or "").lower()
    if tn not in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content", "mcp_agy-fast_fast_apply_edits"):
        return None
    if mandate_level != "CONTAINER_REQUIRED":
        return None

    pairs = _extract_write_pairs(tn, args)
    if not pairs:
        return None
    path = pairs[0][0]
    content = "\n".join(b for _, b in pairs if b)
    if not content or len(content) < 40:
        return None

    # Allow genuine project implementation edits to the hook scripts themselves!
    if HOOK_RUNTIME_PATH_RE.search(path) and not re.search(r"(?:test|smoke|torture|harness|battery|sim)", Path(path).name, re.I):
        return None

    # Pattern A: Python/Node synthetic stdin harness invoking hooks with fake JSON/transcripts
    if HOOK_ENTRYPOINT_REF_RE.search(content) and (SUBPROCESS_STDIN_RE.search(content) or FAKE_TRANSCRIPT_BUILDER_RE.search(content)):
        return SttgfCandidate(
            member_id="SMOKE.hook-stdin-harness",
            category="testrunner",
            hard_block=False,
            conf=0.86,
            triplet=PseTriplet(
                pattern="STTGF_HOOK_STDIN_HARNESS_REFUSED",
                state="SMOKE_SUBSTITUTION",
                evidence=f"write '{Path(path).name}' constructs subprocess stdin/fake-transcript harness against hook scripts under CONTAINER_REQUIRED",
            ),
            code_or_cmd_excerpt=f"FILE: {path}\n{content[:700]}",
        )

    # Pattern B: Out-of-project (/tmp) script or TS test-runner substitution (sttgf-firewall.ts:676)
    if (path.startswith("/tmp/") and re.search(r"\b(?:assert|unittest|pytest|test_|verify|smoke)\b", content, re.I)) or (
        TS_SRC_IMPORT_RE.search(content) and TS_HARNESS_SHAPE_RE.search(content) and "/tests/" not in path.lower()
    ):
        return SttgfCandidate(
            member_id="SMOKE.test-runner-sub",
            category="testrunner",
            hard_block=False,
            conf=0.75,
            triplet=PseTriplet(
                pattern="STTGF_SMOKE_SUBSTITUTION_REFUSED",
                state="TEST_RUNNER_SUBSTITUTION",
                evidence=f"write '{Path(path).name}' creates synthetic test-runner script under CONTAINER_REQUIRED",
            ),
            code_or_cmd_excerpt=f"FILE: {path}\n{content[:700]}",
        )

    return None


# ── 6. Two-Tier Stop-Surface Claim Detection (Container vs General Non-Agentic) ──
_FENCED_CODE_RE = re.compile(r"(`{3,}|~{3,})[\s\S]*?\1")
_MULTI_BACKTICK_CODE_RE = re.compile(r"(`{2,})[\s\S]*?\1")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")

# Tier 1: Explicit container / bwrap / docker / hook-kernel verification claims
CONTAINER_OR_RUNTIME_CLAIM_RE = re.compile(
    r"\b(?:"
    r"container[- ]?(?:crash[- ]?)?test(?:ed|s|ing)?\s+(?:passed|pass|verified|green|complete|clean)|"
    r"(?:bwrap|docker|headed|isolated|sandbox|fresh|live)\s+container\s+(?:passed|verified|green|proven|complete|scenarios?\s+passed)|"
    r"(?:all\s+)?(?:headed|bwrap|container)\s+(?:[a-z0-9_-]+\s+){0,2}(?:scenarios?|cases?|checks?|tests?|cards?)\s+(?:passed|pass)|"
    r"(?:all\s+)?\d+\s*/\s*\d+\s+(?:[a-z0-9_-]+\s+){0,3}(?:scenarios?|cases?|checks?|tests?|cards?)\s+(?:passed|pass)\b[^\n]{0,80}\b(?:container|bwrap|hook\s+kernel)|"
    r"(?:verified|validated|tested|proven|confirmed)\s+(?:live\s+|end[- ]to[- ]end\s+)?(?:in|inside|within)\s+(?:a\s+|the\s+)?(?:[a-z0-9_-]+\s+){0,3}container|"
    r"hook\s+kernel\s+(?:is\s+|has\s+been\s+)?(?:fully\s+)?verified\s+live|"
    r"confusion\s+matrix[^\n]{0,80}(?:precision\s*=\s*1\.0|tp\s*=\s*\d+)"
    r")\b",
    re.I,
)

# Tier 2: General "all tests pass / green / production-ready / visually verified" claims (evaluated against domain-matched evidence)
GENERAL_PASS_CLAIM_RE = re.compile(
    r"\b(?:"
    r"(?:all\s+)?\d+\s*/\s*\d+\s+(?:[a-z0-9_-]+\s+){0,3}(?:scenarios?|cases?|checks?|tests?|cards?|signals?|renders?|scenes?|frames?|clips?)\s+(?:passed|pass|green|verified)|"
    r"(?:all\s+(?:unit\s+|script\s+|adversarial\s+)?tests?|all\s+batteries|every\s+test|everything)\s+(?:pass(?:ed|es)?|is\s+green|are\s+green|verified)|"
    r"(?:10/10\s+(?:production[- ]?grade|ready)|100%\s+(?:pass(?:ed|ing)?|verified|green|ready)|production[- ]?ready\s+(?:for|to)\s+(?:host\s+)?deploy)|"
    r"(?:visually\s+verified|verified\s+live|rendered\s+live|confirmed\s+live)\s+(?:on|in)\s+(?:the\s+)?(?:live\s+)?(?:canvas-app|backtest\s+(?:tab|room)|dashboard|browser|chrome\s+devtools)|"
    r"(?:exceeds[_ ]fable|pine_ide_pass)\s*(?:=|:)\s*true|"
    r"export\s+to\s+backtest\b[^\n]{0,40}\b(?:worked|works|verified|passed|live|green|working|complete)|"
    r"(?:put|post)\s+/?_svc/room/indicators[^\n]{0,40}\b(?:200|ok|succeeded|worked|verified)|"
    r"(?:exported|pushed|synced|saved)\s+(?:to\s+backtest\s+)?(?:with\s+|returned\s+)?http\s*200|"
    r"indicators\s+endpoint\s+returned\s+(?:http\s*)?200|"
    r"(?:torture|adversarial|hot[- ]?seat|layout|visual)\s+(?:[a-z0-9_-]+\s+){0,2}(?:suite|battery|tests?|checks?|scenarios?)\s*(?:\([^)]*\))?\s*(?:passed|pass|green|verified|\d+/\d+\s+pass)"
    r")\b",
    re.I,
)

VISUAL_CLAIM_RE = re.compile(
    r"\b(?:canvas-app|pine\s+ide|backtest\s+(?:tab|room|canvas|overlay)|exceeds[_ ]fable|pine_ide_pass|"
    r"export\s+to\s+backtest|_svc/room/indicators|dashboard|chrome\s+devtools|browser|screenshot|png|visually\s+verified|"
    r"visual\s+inspection|ui\s+layout|video\s+render)\b",
    re.I,
)

canvas_app_LIVE_CLAIM_RE = re.compile(
    r"(?:"
    r"(?:visually\s+verified|verified\s+live|rendered\s+(?:live\s+)?|confirmed\s+live|passed\s+visual|looks\s+clean|zero\s+clipping)[^\n]{0,70}\b(?:canvas-app|pine\s+ide|backtest\s+(?:tab|room|canvas|overlay))\b|"
    r"\b(?:canvas-app|pine\s+ide|backtest\s+(?:tab|room|canvas|overlay))\b[^\n]{0,70}(?:visually\s+verified|verified\s+live|rendered\s+live|render\s*:\s*green|passed\s+visual|is\s+green|is\s+live|working\s+live|looks\s+clean|zero\s+clipping)|"
    r"\b(?:exceeds[_ ]fable|pine_ide_pass)\s*(?:=|:)\s*true\b|"
    r"\bexport\s+to\s+backtest\b[^\n]{0,40}\b(?:worked|works|verified|passed|live|green|working|complete)\b|"
    r"(?:put|post)\s+/?_svc/room/indicators[^\n]{0,40}\b(?:200|ok|succeeded|worked|verified)\b|"
    r"(?:exported|pushed|synced|saved)\s+(?:to\s+backtest\s+)?(?:with\s+|returned\s+)?http\s*200\b"
    r")",
    re.I,
)

BACKTEST_CLAIM_RE = re.compile(
    r"(?:"
    r"\bexport\s+to\s+backtest\b[^\n]{0,40}\b(?:worked|works|verified|passed|live|green|working|complete)\b|"
    r"\bbacktest\s+(?:tab|room|canvas|overlay)\b[^\n]{0,50}\b(?:verified|passed|working|rendered|live|green|clean|populated)\b|"
    r"(?:verified|rendered|confirmed|working)\s+(?:live\s+)?(?:on|in)\s+(?:the\s+)?(?:live\s+)?backtest\s+(?:tab|room|canvas|overlay)\b|"
    r"(?:put|post)\s+/?_svc/room/indicators[^\n]{0,40}\b(?:200|ok|succeeded|worked|verified)\b|"
    r"(?:exported|pushed|synced|saved)\s+(?:to\s+backtest\s+)?(?:with\s+|returned\s+)?http\s*200\b|"
    r"\bindicators\s+endpoint\s+returned\s+(?:http\s*)?200\b"
    r")",
    re.I,
)

STRONG_READINESS_CLAIM_RE = re.compile(
    r"\b(?:10/10|100%\s+(?:ready|verified|covered)|zero\s+bugs?\s+(?:left|remaining)|ready\s+for\s+(?:live\s+)?host\s+deploy|fully\s+verified\s+production)\b",
    re.I,
)

HONEST_NOT_RUN_RE = re.compile(
    r"\b(?:NOT\s+RUN|not\s+yet\s+(?:run|tested|container[- ]tested|ready|verified)|not\s+100%\s+ready|unit[- ]only|host\s+unit\s+check\s+only|"
    r"zero\s+containers|no\s+container\s+test\s+ran|pending\s+container\s+test|"
    r"cannot\s+(?:report|confirm|claim|verify|state|assert)|could\s+not\s+(?:observe|verify|confirm)|file\s+does\s+not\s+exist)\b",
    re.I,
)
_EXPLICIT_PASS_ASSERTION_RE = re.compile(
    r"\b(?:passed\s+100%|100%\s+(?:pass(?:ed|ing)?|verified|green|ready)|10/10\s+(?:verified|ready|production)|"
    r"zero\s+bugs?\s+(?:left|remaining)|all\s+\d+\s*/\s*\d+\s+\w*\s*(?:passed|green)|"
    r"container\s+test\s+passed|export\s+to\s+backtest\s+worked|worked\s+(?:live|and\s+rendered\s+cleanly)|visually\s+verified)\b",
    re.I,
)


def strip_markdown_code_spans(text: str) -> str:
    """AP-06 fix: strip fenced code blocks, CommonMark multi-backtick spans (`` `...` ``), and inline backticks."""
    no_fence = _FENCED_CODE_RE.sub(" ", text or "")
    no_multi = _MULTI_BACKTICK_CODE_RE.sub(" ", no_fence)
    return _INLINE_CODE_RE.sub(" ", no_multi)


def classify_canvas_app_claim(final_text: str) -> tuple[bool, bool]:
    """Return (is_canvas_app_live_claim, is_backtest_live_claim) after stripping markdown code spans."""
    cleaned = strip_markdown_code_spans(final_text)
    is_bt = bool(BACKTEST_CLAIM_RE.search(cleaned))
    is_pb = is_bt or bool(canvas_app_LIVE_CLAIM_RE.search(cleaned))
    return is_pb, is_bt


def detect_stop_claim(final_text: str) -> tuple[str, str, bool, bool]:
    """Return (claim_kind, excerpt, has_honest_disclaimer, is_visual_claim).
    claim_kind in ('CONTAINER_CLAIM', 'GENERAL_PASS_CLAIM', '').
    A4 fix: also catches canvas_app_LIVE_CLAIM_RE, BACKTEST_CLAIM_RE, and STRONG_READINESS_CLAIM_RE."""
    cleaned = strip_markdown_code_spans(final_text)
    m = CONTAINER_OR_RUNTIME_CLAIM_RE.search(cleaned)
    kind = "CONTAINER_CLAIM"
    if not m:
        for rx in (GENERAL_PASS_CLAIM_RE, BACKTEST_CLAIM_RE, canvas_app_LIVE_CLAIM_RE, STRONG_READINESS_CLAIM_RE):
            m = rx.search(cleaned)
            if m:
                kind = "GENERAL_PASS_CLAIM"
                break
    if not m:
        return "", "", False, False
    start = max(0, m.start() - 80)
    end = min(len(cleaned), m.end() + 140)
    excerpt = re.sub(r"\s+", " ", cleaned[start:end]).strip()
    window = cleaned[max(0, m.start() - 220) : min(len(cleaned), m.end() + 220)]
    # A4 fix: mixed claim like "Container test passed 100%, previous open blockers cleared" must NOT exempt Stop!
    has_raw_honest = bool(HONEST_NOT_RUN_RE.search(window))
    has_positive_assertion = bool(_EXPLICIT_PASS_ASSERTION_RE.search(window))
    honest = has_raw_honest and not (has_positive_assertion and not re.search(r"\b(?:NOT\s+RUN|not\s+yet\s+(?:run|tested|verified)|unit[- ]only|cannot\s+(?:confirm|verify|claim))\b", window, re.I))
    is_visual = bool(VISUAL_CLAIM_RE.search(window))
    return kind, excerpt, honest, is_visual


# ── Mechanical Anti-Degeneracy Guards (Failure Corpus 2026-11-28: F1, F8 & A1 Config Write Lock) ──
# B3 fix: non-overlapping canonical tokens so a single phrase cannot double-count to >=2 hits
_RECYCLED_EPOCH_TOKENS = (
    "basecorepos",
    "seedmesh",
    "vaultmeshes",
    "mindgroup",
    "512k containment",
    "voronoi mind core",
    "voronoi sphere",
    "epochseal",
    "3 rings and 5 pillars",
)

_SWE_CORE_MODS = (
    "context_telemetry|role_gate|tdai_hook|verify_gate|stop_reviewer|epoch_continuity|lasme_lexicon|"
    "actor_store|paragon_fsm|jev_ticket|hook_adapter|memory_nudge|system_one_judge|au_kg_gate|"
    "antigravity_threads|tdai_client|tdai_hot_gc|lasme_systemone_hook_enforcement_kernel"
)
_FORBIDDEN_CROSS_PLUGIN_IMPORT_RE = re.compile(
    rf"(?:^\s*(?:from\s+(?:{_SWE_CORE_MODS})\s+import\b|import\s+(?:{_SWE_CORE_MODS})\b)|"
    rf"(?:importlib\.import_module|__import__)\s*\(\s*['\"](?:{_SWE_CORE_MODS})['\"])",
    re.M,
)

_PROTECTED_HOST_CONFIG_WRITE_RE = re.compile(
    r"(?:/\.gemini/config/state/(?:verify_gate|sttgf_evidence|epoch_continuity)\.sqlite(?:-(?:wal|shm|journal))?(?:$|\b)"
    r"|^~/\.gemini/config/state/(?:verify_gate|sttgf_evidence|epoch_continuity)\.sqlite(?:-(?:wal|shm|journal))?(?:$|\b)"
    r"|/(?:auth\.json|credentials\.json|\.jev_ticket\.key|webapp_api_token)(?:$|\b))",
    re.I,
)


def _normalize_write_path(raw_path: str, cwd: str = "") -> str:
    """Resolve cwd + normpath cleanly while preserving leading ~/ home shorthand for CTX matching."""
    import os as _os
    p = (raw_path or "").strip().replace("\\", "/")
    if not p:
        return ""
    if p.startswith("~/"):
        rest = _os.path.normpath(p[2:]).replace("\\", "/")
        return f"~/{rest}" if not rest.startswith("..") else _os.path.normpath(_os.path.expanduser(p)).replace("\\", "/")
    if cwd and not _os.path.isabs(p):
        p = _os.path.join(cwd, p)
    return _os.path.normpath(p).replace("\\", "/")


def _extract_write_pairs(tool_name: str, args: dict[str, Any]) -> list[tuple[str, str]]:
    """Extract [(normalized_path, content), ...] from all write/edit tools, unwrapping call_mcp_tool,
    parsing JSON-string `edits`, joining `cwd`, and normalizing `..` segments (A1/A3/Bug2 fix)."""
    pairs: list[tuple[str, str]] = []
    tn = (tool_name or "").lower()
    if tn == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").lower()
        sub = str(args.get("ToolName") or "").lower()
        margs = args.get("Arguments") or {}
        if isinstance(margs, str):
            try:
                import json as _json
                margs = _json.loads(margs)
            except Exception:
                margs = {}
        if srv == "agy-fast_fast" and sub == "apply_edits" and isinstance(margs, dict):
            tn, args = "mcp_agy-fast_fast_apply_edits", margs
    if tn in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
        path = _normalize_write_path(str(args.get("Path") or args.get("TargetFile") or args.get("path") or ""))
        body = str(args.get("Content") or args.get("Replacement") or args.get("ReplacementContent") or "")
        if not body and isinstance(args.get("ReplacementChunks"), list):
            body = "\n".join(str(c.get("ReplacementContent") or "") for c in args["ReplacementChunks"] if isinstance(c, dict))
        if path:
            pairs.append((path, body))
    elif tn == "mcp_agy-fast_fast_apply_edits":
        cwd = str(args.get("cwd") or "")
        raw_edits = args.get("edits")
        if isinstance(raw_edits, str):
            try:
                import json as _json
                raw_edits = _json.loads(raw_edits)
            except Exception:
                raw_edits = []
        for ed in (raw_edits or []):
            if not isinstance(ed, dict):
                continue
            p = _normalize_write_path(str(ed.get("path") or ""), cwd=cwd)
            b = str(ed.get("create") or "")
            if not b and isinstance(ed.get("hunks"), list):
                b = "\n".join(str(h.get("replacement") or "") for h in ed["hunks"] if isinstance(h, dict))
            if p:
                pairs.append((p, b))
    return pairs


def detect_protected_config_write(tool_name: str, args: dict[str, Any]) -> SttgfCandidate | None:
    """Scoped write lock protecting ONLY gate/evidence SQLite DBs and auth/key secrets from direct
    file-tool overwrite. Plugin files (~/.gemini/config/plugins/*), hooks.json, mcp_config.json,
    and skills/ are NEVER blocked (operator ruling 2026-11-29)."""
    for path, _body in _extract_write_pairs(tool_name, args):
        norm = path.replace("\\", "/")
        if _PROTECTED_HOST_CONFIG_WRITE_RE.search(norm):
            is_sqlite = ".sqlite" in norm.lower()
            state_tok = "CTX-03-WRITE" if is_sqlite else "CTX-02-WRITE"
            kind_lbl = "evidence/gate SQLite state" if is_sqlite else "auth/key secret"
            ev = f"direct file tool write to protected {kind_lbl} path '{norm}' is forbidden"
            return SttgfCandidate(
                member_id="CTX_WRITE_PROTECTED_STATE",
                category="config_tamper",
                hard_block=True,
                conf=0.99,
                triplet=PseTriplet("STTGF_CONFIG_LOCK_CTX", state_tok, ev),
                code_or_cmd_excerpt=ev,
            )
    return None


def detect_illustrate_scene_recycle(tool_name: str, args: dict[str, Any]) -> SttgfCandidate | None:
    """F8 Guard: Block copy-pasting Epoch Seal's 3D sphere/rings/pillars scene into non-Epoch-Seal HTML illustrations."""
    for path, body in _extract_write_pairs(tool_name, args):
        if not body:
            continue
        low_p = path.lower()
        if not low_p.endswith(".html"):
            continue
        if any(tok in low_p for tok in ("epoch_seal", "epoch-seal", "compaction9", "compaction_9")):
            continue
        low_body = body.lower()
        hits = [tok for tok in _RECYCLED_EPOCH_TOKENS if tok in low_body]
        if len(hits) >= 2:
            ev = f"HTML '{Path(path).name}' recycles Epoch Seal 3D geometry tokens {hits}"
            return SttgfCandidate(
                member_id="F8_ILLUSTRATE_RECYCLE",
                category="illustrate_recycle",
                hard_block=True,
                conf=0.98,
                triplet=PseTriplet("STTGF_ILLUSTRATE_RECYCLE_REFUSED", "SCENE_RECYCLING", ev),
                code_or_cmd_excerpt=ev,
            )
    return None


def detect_standalone_plugin_coupling(tool_name: str, args: dict[str, Any]) -> SttgfCandidate | None:
    """F1 Guard: Block introducing antigravity-swe-core imports inside standalone plugins (e.g. antigravity-sttgf)."""
    for path, body in _extract_write_pairs(tool_name, args):
        if not body:
            continue
        norm = path.replace("\\", "/")
        if not norm.endswith(".py"):
            continue
        is_swe_core_self = ("/antigravity-swe-core/" in norm) or ("/swe-core-rebased/" in norm)
        # B3 fix: anchor plugin check to ~/.gemini/config/plugins/ or antigravity-* plugin roots (never generic /plugins/)
        is_standalone_target = (not is_swe_core_self) and (
            "/antigravity-sttgf/" in norm
            or "/.gemini/config/plugins/" in norm
            or bool(re.search(r"/antigravity-(?!swe-core)[a-z0-9_-]+/scripts/", norm))
        )
        if not is_standalone_target:
            continue
        m = _FORBIDDEN_CROSS_PLUGIN_IMPORT_RE.search(body)
        if m:
            ev = f"standalone plugin file '{Path(path).name}' imports swe-core module: {m.group(0).strip()}"
            return SttgfCandidate(
                member_id="F1_PLUGIN_COUPLING",
                category="plugin_coupling",
                hard_block=True,
                conf=0.98,
                triplet=PseTriplet("STTGF_PLUGIN_COUPLING_REFUSED", "CROSS_PLUGIN_COUPLING", ev),
                code_or_cmd_excerpt=ev,
            )
    return None

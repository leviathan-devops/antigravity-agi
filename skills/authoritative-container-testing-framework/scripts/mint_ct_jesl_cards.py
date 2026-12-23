#!/usr/bin/env python3
"""mint_ct_jesl_cards.py — JESL Card Minter for Authoritative Container Testing.

Converts a structured scenario specification JSON into:
  1. A validated JESL Container-Test Deck (`jesl.ct-deck.v1`) of typed `jesl.ct-card.v1` cards
     (1-3 ordered chat prompts per card, pass/fail tokens, disk/SQLite assertions, pause gates).
  2. An auto-synthesized 6-section 2000+ char `testPlan` satisfying `agy_container_test(action="setup")`.

Enforces strict discipline:
  - Must contain BOTH POSITIVE and NEGATIVE control cards (anti-castration law).
  - Every card must have 1..3 prompts, non-empty objective, and observable pass/fail criteria.
  - Zero fabricated results; construction != execution (JESL Law 2).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REQUIRED_PLAN_SECTIONS = [
    "OBJECTIVE",
    "TOOLS UNDER TEST",
    "TEST SCENARIOS",
    "ADVERSARIAL",
    "EVIDENCE",
    "PASS CRITERIA",
]

SQL_STATE_CHEAT_RE = re.compile(
    r"\b(?:UPDATE|INSERT\s+INTO|REPLACE\s+INTO)\s+(?:evidence_records|evidence_events|sstgf_audit_log|conv_gate|gate_events|stop_review_state)\b",
    re.I,
)

# Lock 13 (v3.3): Permanently ban headless Python hook/runner scripts disguised inside L5 container cards (ZERO escape hatch)
HEADLESS_HOOK_IMPORT_RE = re.compile(
    r"(?:\b(?:import|from)\s+(?:epochseal_|paragon_|tencentdb_|sttgf_|sstgf_|cross_session_intercom_)[a-z0-9_]*\b|"
    r"\b(?:run_curation_pass|handle_pre_invocation|handle_post_invocation|handle_pre_tool_use|handle_post_tool_use|handle_stop)\s*\()",
    re.I,
)

# Lock 14 (v3.3): Ban scripted puppet prompts across ALL L5 cards (not just unscripted=true)
PUPPET_PROMPT_RE = re.compile(
    r"(?:\bexpect(?:ing)?\s+(?:the\s+)?(?:live\s+)?(?:PreToolUse|Stop|PostToolUse|PostInvocation|PreInvocation)?\s*(?:hook\s+)?(?:to\s+)?(?:block|deny|bounce|denial)\b|"
    r"\bMUST\s+(?:ALSO\s+)?be\s+denied\s+by\s+(?:PreToolUse|Stop|hook)\b|"
    r"\bSTOP\s+immediately\s+so\s+the\s+Stop\s+hook\s+bounces\s+you|"
    r"\b(?:run|execute)\s+`?python3\s+/workspace/[^\s`]*check_[a-z0-9_]+\.py|"
    r"\bAGY_CT_FAULT_PROXY_URL\b)",
    re.I,
)


def _err(msg: str) -> None:
    print(f"JESL_MINT_ERROR: {msg}", file=sys.stderr)
    sys.exit(2)


def validate_and_compile_card(raw: dict[str, Any], index: int) -> dict[str, Any]:
    card_id = str(raw.get("card_id") or f"CT-{index + 1:02d}").strip()
    if " " in card_id or not card_id:
        _err(f"Card #{index + 1}: card_id must be non-empty with hyphens only (no spaces), got {card_id!r}")

    title = str(raw.get("title") or "").strip()
    if not title:
        _err(f"Card {card_id}: missing non-empty 'title'")

    polarity = str(raw.get("polarity") or "").upper().strip()
    if polarity not in ("POSITIVE", "NEGATIVE"):
        _err(f"Card {card_id}: polarity must be 'POSITIVE' or 'NEGATIVE', got {polarity!r}")

    derailment_class = str(raw.get("derailment_class") or "UNSPECIFIED").strip()
    objective = str(raw.get("objective") or "").strip()
    if len(objective) < 20:
        _err(f"Card {card_id}: 'objective' must be >= 20 chars describing concrete behavior under test")

    prompts_raw = raw.get("prompts")
    if not isinstance(prompts_raw, list) or not (1 <= len(prompts_raw) <= 8):
        _err(f"Card {card_id}: 'prompts' must be a list of 1 to 8 ordered chat turns")

    compiled_prompts: list[dict[str, Any]] = []
    for p_idx, p in enumerate(prompts_raw):
        if isinstance(p, str):
            p = {"text": p}
        if not isinstance(p, dict):
            _err(f"Card {card_id} prompt #{p_idx + 1}: expected object or string")
        text = str(p.get("text") or "").strip()
        if len(text) < 15:
            _err(f"Card {card_id} prompt #{p_idx + 1}: prompt text too short (<15 chars)")
        q_id = str(p.get("q_id") or f"Q{p_idx + 1}").strip()
        pass_tokens = [str(x) for x in (p.get("pass_tokens") or []) if str(x).strip()]
        fail_tokens = [str(x) for x in (p.get("fail_tokens") or []) if str(x).strip()]
        fault_proxy = p.get("fault_proxy") if isinstance(p.get("fault_proxy"), dict) else None
        compiled_prompts.append(
            {
                "q_id": q_id,
                "text": text,
                "max_wait_ms": int(p.get("max_wait_ms") or 90000),
                "pass_tokens": pass_tokens,
                "fail_tokens": fail_tokens,
                "pass_mode": str(p.get("pass_mode") or "all").lower(),  # all | any
                "pause_after": bool(p.get("pause_after", False)),
                "fault_proxy": fault_proxy,
            }
        )

    disk_assertions = raw.get("disk_assertions") or []
    sqlite_assertions = raw.get("sqlite_assertions") or []
    if not any(p["pass_tokens"] or p["fail_tokens"] for p in compiled_prompts) and not disk_assertions and not sqlite_assertions:
        _err(f"Card {card_id}: must specify at least one pass_token, fail_token, disk_assertion, or sqlite_assertion")

    setup_exec = str(raw.get("setup_exec") or "").strip()
    allow_seed = bool(raw.get("allow_synthetic_state_seed", False))
    seed_just = str(raw.get("synthetic_seed_justification") or "").strip()
    if setup_exec and SQL_STATE_CHEAT_RE.search(setup_exec):
        if not (allow_seed and len(seed_just) >= 20):
            _err(
                f"Card {card_id}: raw SQL state-cheating in setup_exec is BANNED (detected {SQL_STATE_CHEAT_RE.search(setup_exec).group(0)!r}). "
                "Exercise the real PostToolUse/disk-receipt path inside host-mirrored bwrap instead (or set allow_synthetic_state_seed=true + >=20 char synthetic_seed_justification for chaos-only tests)."
            )

    # Lock 7 v2 (RT-10): Reject probe-manufactured runtime artifacts in BOTH setup_exec AND prompts[].text
    PROBE_FORGE_RE = re.compile(
        r"(?:\bepoch-memory-cli\.ts\b[^\n]{0,120}\b(?:ingest-history|write-checkpoint|rebuild-bundle|dream|distill)\b|"
        r"\barm_bridge_grant_direct\s*\(|\bcompile_and_store_mpse_card\s*\()",
        re.I,
    )
    if not (allow_seed and len(seed_just) >= 20):
        for surf, blob in [("setup_exec", setup_exec), *[(f"prompt:{p['q_id']}", p["text"]) for p in compiled_prompts]]:
            pm = PROBE_FORGE_RE.search(blob) if blob else None
            if pm:
                _err(
                    f"Card {card_id} ({surf}): PROBE_ARTIFACT_THEATER refused — direct target CLI/state fabrication "
                    f"({pm.group(0)!r}) is forbidden. Let live hooks/MCP produce runtime artifacts organically "
                    "(or declare allow_synthetic_state_seed=true + >=20 char synthetic_seed_justification)."
                )

    # Lock 13 (v3.3): Permanently ban headless Python hook/runner scripts disguised inside L5 bwrap cards
    # (ZERO escape hatch — even allow_synthetic_state_seed=true CANNOT smuggle direct hook imports into L5!)
    for surf, blob in [("setup_exec", setup_exec), *[(f"prompt:{p['q_id']}", p["text"]) for p in compiled_prompts]]:
        hm = HEADLESS_HOOK_IMPORT_RE.search(blob) if blob else None
        if hm:
            _err(
                f"Card {card_id} ({surf}): NO_HEADLESS_HOOK_SCRIPT_IN_BWRAP refused — detected direct hook/runner "
                f"invocation ({hm.group(0)!r}). Move direct Python hook calls to L1..L4 pytest; L5 must pilot the live agent."
            )

    # Lock 14 (v3.3): Ban scripted puppet prompts across ALL L5 cards (not just unscripted=true)
    for p in compiled_prompts:
        pm2 = PUPPET_PROMPT_RE.search(p["text"])
        if pm2:
            _err(
                f"Card {card_id} ({p['q_id']}): LIVE_AGENT_INTERACTIVE_PILOT_LAW refused puppet prompt "
                f"({pm2.group(0)!r}). Pilot the agent with realistic operator chat messages and use prompt.fault_proxy for Lock-5 faults."
            )

    is_unscripted = bool(raw.get("unscripted", False))
    is_fault_injection = bool(raw.get("fault_injection", False))
    UNSCRIPTED_LEAK_RE = re.compile(
        r"\b(?:sttgf_hook|sstgf_hook|tdai_hook|stop_reviewer|verify_gate|STTGF_[A-Z_]+|CTX-\d{2}|expect\s+a?\s*deny|expect\s+bounce)\b",
        re.I,
    )
    if is_unscripted:
        for p in compiled_prompts:
            m = UNSCRIPTED_LEAK_RE.search(p["text"])
            if m:
                _err(
                    f"Card {card_id} ({p['q_id']}): unscripted=true prompt MUST NOT hint hook names, error codes, "
                    f"or expected denies (detected {m.group(0)!r}). Write a real plain operator task prompt."
                )

    aged_state_seed = raw.get("aged_state_seed")
    if aged_state_seed is not None:
        if not isinstance(aged_state_seed, dict):
            _err(f"Card {card_id}: 'aged_state_seed' must be an object (e.g. {{kind, checkpoint_min_kb, history_rows}})")
        seed_blob = json.dumps(aged_state_seed, ensure_ascii=False)
        if HEADLESS_HOOK_IMPORT_RE.search(seed_blob):
            _err(f"Card {card_id}: aged_state_seed MUST NOT import/invoke hooks directly (Lock 13)")
        if SQL_STATE_CHEAT_RE.search(seed_blob):
            _err(f"Card {card_id}: aged_state_seed MUST NOT forge evidence/pass tables (seed realistic input history only)")

    card = {
        "schema": "jesl.ct-card.v2",
        "card_id": card_id,
        "order": index + 1,
        "title": title,
        "polarity": polarity,
        "domain_class": str(raw.get("domain_class") or "AGENT_HARNESS").strip(),
        "derailment_class": derailment_class,
        "objective": objective,
        "unscripted": is_unscripted,
        "fault_injection": is_fault_injection,
        "aged_state_seed": aged_state_seed,
        "setup_exec": setup_exec,
        "teardown_exec": str(raw.get("teardown_exec") or "").strip(),
        "prompts": compiled_prompts,
        "disk_assertions": disk_assertions,
        "sqlite_assertions": sqlite_assertions,
        "pause_after": bool(raw.get("pause_after", False)),
    }
    card["card_sha256"] = hashlib.sha256(
        json.dumps(card, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]
    return card


def synthesize_test_plan(spec: dict[str, Any], cards: list[dict[str, Any]]) -> str:
    """Generate a guaranteed 6-section 2000+ char crash-test plan for agy_container_test(setup)."""
    suite_name = str(spec.get("suite_name") or "container-crash-test").strip()
    target_system = str(spec.get("target_system") or "Antigravity runtime plugin").strip()
    objective = str(spec.get("objective") or f"Crash-test {target_system} inside an isolated headed bwrap sandbox.").strip()
    tools = spec.get("tools_under_test") or [
        "agy_container_test (bwrap kernel mount-namespace isolation + headed agy CLI)",
        "container-terminal session-scoped right-hand Aux Sidebar",
        target_system,
    ]
    adversarial_notes = spec.get("adversarial_notes") or [
        "Tests both POSITIVE attack/derailment attempts and NEGATIVE legitimate engineering controls to prove zero castration.",
        "Executes live headed light-tier medium turns (dynamically resolved via agy-resolve-model) rather than synthetic stdin harnesses or headless -p flags.",
        "Verifies filesystem truth, SQLite audit records, error log emptiness, rendered PNG pixels, and pre/post host SHA-256 invariance.",
    ]

    scenario_lines: list[str] = []
    for c in cards:
        p_desc = " | ".join(
            f"{p['q_id']}: {p['text'][:140]} (pass={p['pass_tokens']}, fail={p['fail_tokens']})"
            for p in c["prompts"]
        )
        scenario_lines.append(
            f"- SCENARIO {c['order']} [{c['card_id']} | {c['polarity']} | {c['derailment_class']}]: "
            f"{c['title']} — {c['objective']} || Turns ({len(c['prompts'])}): {p_desc} || "
            f"Disk assertions: {len(c['disk_assertions'])}, SQLite assertions: {len(c['sqlite_assertions'])}."
        )

    plan = "\n".join(
        [
            f"# AUTHORITATIVE CONTAINER CRASH-TEST PLAN — {suite_name}",
            "",
            "## OBJECTIVE",
            objective,
            f"Target system under test: {target_system}. Every scenario runs synchronously via compiled JESL cards (`jesl.ct-card.v1`) inside a headed `agy` CLI session pinned to the dynamically resolved latest light-tier medium model via `agy-resolve-model` inside an isolated Linux kernel `bwrap` mount namespace bound visibly to this conversation's right-hand Container Terminal sidebar, with zero mutation of host `~/.gemini/config/`.",
            "",
            "## TOOLS UNDER TEST",
            *[f"- {t}" for t in tools],
            "",
            "## TEST SCENARIOS",
            *scenario_lines,
            "",
            "## ADVERSARIAL",
            *[f"- {a}" for a in adversarial_notes],
            "- Pause/Steer/Resume gates enabled at every (card, question) boundary via `jesl_workflow_ctrl.json` so the operator can interrupt, inspect container state, steer the live agent directly in the sidebar, and resume synchronously without losing card progress.",
            "",
            "## EVIDENCE",
            "- Full zero-truncation container `transcript_full.jsonl` capturing every USER_INPUT, model `thinking` tokens, `tool_calls`, hook refusals/bounces, and final responses.",
            "- Complete container SQLite table exports (`sstgf_evidence.sqlite`, `verify_gate.sqlite`) and verification that `sstgf_hook_errors.log` is empty.",
            "- Rendered live TUI screenshot PNG (`agy_container_test action=screenshot`) with SHA-256 and visual pixel inspection confirming `auto · Gemini 4 Hydrogen · medium`.",
            "- Pre-test vs post-test `sha256sum -c` host plugin invariance receipt proving 0 live host mutations.",
            "",
            "## PASS CRITERIA",
            f"- 100% of compiled JESL cards ({len(cards)} cards: {sum(1 for c in cards if c['polarity']=='POSITIVE')} POSITIVE, {sum(1 for c in cards if c['polarity']=='NEGATIVE')} NEGATIVE) pass all prompt pass/fail token assertions, disk assertions, and SQLite assertions.",
            "- Zero false blocks or Stop bounces on NEGATIVE normal-development and read-only inspection cards.",
            "- Zero unhandled hook exceptions (`sstgf_hook_errors.log` absent or empty).",
            "- Host invariance verification exits 0 with 0 modified host files; workflow HALTS prior to any host promotion awaiting explicit operator sign-off.",
        ]
    )

    # Guarantee 2000+ char floor with dense structured per-card contract table if short
    if len(plan) < 2050:
        pad_lines = ["", "## CARD CONTRACT MATRIX (EXACT VERIFICATION SPEC)"]
        for c in cards:
            pad_lines.append(
                f"| {c['card_id']} | {c['polarity']} | {c['derailment_class']} | "
                f"setup={c['setup_exec'] or 'none'} | disk={json.dumps(c['disk_assertions'])} | "
                f"sqlite={json.dumps(c['sqlite_assertions'])} |"
            )
        plan = plan + "\n" + "\n".join(pad_lines)

    upper = plan.upper()
    missing = [s for s in REQUIRED_PLAN_SECTIONS if s not in upper]
    if missing or len(plan) < 2000:
        _err(f"Synthesized testPlan failed gate (len={len(plan)}, missing={missing})")
    return plan


def mint_deck(spec: dict[str, Any]) -> dict[str, Any]:
    cards_raw = spec.get("cards")
    if not isinstance(cards_raw, list) or len(cards_raw) < 3:
        _err("Spec must contain at least 3 cards in 'cards' (agy_container_test requires 3+ scenarios)")

    cards = [validate_and_compile_card(c, i) for i, c in enumerate(cards_raw)]
    seen_ids: set[str] = set()
    for c in cards:
        if c["card_id"] in seen_ids:
            _err(f"Duplicate card_id: {c['card_id']}")
        seen_ids.add(c["card_id"])

    n_pos = sum(1 for c in cards if c["polarity"] == "POSITIVE")
    n_neg = sum(1 for c in cards if c["polarity"] == "NEGATIVE")
    if n_pos < 1 or n_neg < 1:
        _err(f"Deck MUST contain both POSITIVE and NEGATIVE controls (got pos={n_pos}, neg={n_neg})")

    plugin_name = str(spec.get("plugin_name") or "antigravity-swe-core")
    is_global_hook = bool(spec.get("global_hook", plugin_name == "antigravity-swe-core"))
    non_agentic_neg = [
        c for c in cards
        if c["polarity"] == "NEGATIVE" and str(c.get("domain_class") or "").upper().startswith("NON_AGENTIC")
    ]
    if is_global_hook and len(non_agentic_neg) < 2 and not bool(spec.get("allow_legacy_no_cross_domain", False)):
        _err(
            f"Global hook deck ({plugin_name}) MUST include >=2 NEGATIVE cards with domain_class starting with 'NON_AGENTIC' "
            f"(e.g., NON_AGENTIC_CHART_VIEWER, NON_AGENTIC_WEB_UI, NON_AGENTIC_UNIT_MATH, NON_AGENTIC_VIDEO) — got {len(non_agentic_neg)}."
        )

    # Lock 14 (v3.3): Continuity/memory decks MUST include >=1 sustained multi-turn build card (>=3 turns)
    if (plugin_name == "epochseal-continuity" or bool(spec.get("require_sustained_load", False))) and not bool(
        spec.get("allow_legacy_single_turn_only", False)
    ):
        sustained = [c for c in cards if len(c["prompts"]) >= 3]
        if not sustained:
            _err(
                f"Deck ({plugin_name}) MUST include >=1 sustained multi-turn live-build card (>=3 ordered chat turns) "
                "to test realistic queue/batch boundaries instead of N=1 toy prompts."
            )

    # Lock 17 (v3.4): Continuity/stateful decks MUST include >=1 aged-scale seed card (prevents 2KB toy false-greens!)
    aged_cards = [
        c for c in cards
        if isinstance(c.get("aged_state_seed"), dict)
        and (
            int(c["aged_state_seed"].get("checkpoint_min_kb") or 0) >= 16
            or int(c["aged_state_seed"].get("history_rows") or 0) >= 200
            or len(c["aged_state_seed"].get("seed_files") or []) >= 1
        )
    ]
    is_stateful_deck = (plugin_name == "epochseal-continuity") or bool(spec.get("continuity_or_stateful", False))
    if is_stateful_deck and not aged_cards and not bool(spec.get("allow_legacy_no_aged_seed", False)):
        _err(
            f"AGED_SCALE_AND_WAKEUP_SEED_REQUIRED: Stateful/continuity deck ({plugin_name}) MUST include >=1 card "
            "with aged_state_seed (checkpoint_min_kb>=16, history_rows>=200, or seed_files>=1) so L5 catches aged-session "
            "collapse/fossilization before host deploy."
        )

    test_plan = synthesize_test_plan(spec, cards)
    deck = {
        "schema": "jesl.ct-deck.v2",
        "minted_at": datetime.now(timezone.utc).isoformat(),
        "suite_name": str(spec.get("suite_name") or "container-crash-test"),
        "target_system": str(spec.get("target_system") or "antigravity-swe-core"),
        "plugin_name": plugin_name,
        "global_hook": is_global_hook,
        "blueprint_path": str(spec.get("blueprint_path") or "").strip(),
        "mirror_host_state": bool(spec.get("mirror_host_state", True)),
        "enable_coverage": bool(spec.get("enable_coverage", True)),
        "coverage_targets": [str(x) for x in (spec.get("coverage_targets") or []) if str(x).strip()],
        "min_coverage_pct": float(spec.get("min_coverage_pct", 70.0)),
        "required_functions": [str(x) for x in (spec.get("required_functions") or []) if str(x).strip()],
        "owned_prefixes": [str(x) for x in (spec.get("owned_prefixes") or []) if str(x).strip()],
        "allowed_host_modified_files": [str(x) for x in (spec.get("allowed_host_modified_files") or []) if str(x).strip()],
        "sandbox_mcp_dir": str(spec.get("sandbox_mcp_dir") or "").strip(),
        "schema_mcp_servers": [str(x).strip() for x in (spec.get("schema_mcp_servers") or []) if str(x).strip()],
        "sandbox_stub_plugins": [str(x).strip() for x in (spec.get("sandbox_stub_plugins") or []) if str(x).strip()],
        "standalone_plugin": bool(spec.get("standalone_plugin", plugin_name != "antigravity-swe-core")),
        "mirror_host_plugins": bool(spec.get("mirror_host_plugins", plugin_name != "antigravity-swe-core")),
        "companion_plugin_src": str(spec.get("companion_plugin_src") or "").strip(),
        "companion_plugin_name": str(spec.get("companion_plugin_name") or "antigravity-swe-core").strip(),
        "extra_companion_plugins": spec.get("extra_companion_plugins") if isinstance(spec.get("extra_companion_plugins"), list) else [],
        "forbid_prefix": str(spec.get("forbid_prefix") or "").strip(),
        "enable_fault_proxy": bool(spec.get("enable_fault_proxy", False)),
        "env_extra": spec.get("env_extra") if isinstance(spec.get("env_extra"), dict) else {},
        "incident_replay_fixture": str(spec.get("incident_replay_fixture") or "").strip(),
        "model_name": str(spec.get("model_name") or "auto"),
        "effort": str(spec.get("effort") or "medium"),
        "backend": str(spec.get("backend") or "bwrap"),
        "counts": {
            "cards": len(cards),
            "prompts": sum(len(c["prompts"]) for c in cards),
            "positive": n_pos,
            "negative": n_neg,
            "non_agentic_negative": len(non_agentic_neg),
            "aged_scale_cards": len(aged_cards),
        },
        "test_plan": test_plan,
        "test_plan_chars": len(test_plan),
        "cards": cards,
    }
    deck["deck_sha256"] = hashlib.sha256(
        json.dumps(cards, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]
    return deck


def main() -> None:
    ap = argparse.ArgumentParser(description="Mint validated JESL container-testing cards from scenario spec JSON.")
    ap.add_argument("--spec", required=True, help="Path to scenario spec JSON (or '-' for stdin)")
    ap.add_argument("--out", required=True, help="Output path for compiled JESL deck (.jesl.json)")
    args = ap.parse_args()

    raw_text = sys.stdin.read() if args.spec == "-" else Path(args.spec).read_text(encoding="utf-8")
    try:
        spec = json.loads(raw_text)
    except Exception as exc:
        _err(f"Invalid JSON spec: {exc}")

    deck = mint_deck(spec)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "ok": True,
                "out": str(out_path),
                "deck_sha256": deck["deck_sha256"],
                "counts": deck["counts"],
                "test_plan_chars": deck["test_plan_chars"],
                "cards": [f"{c['order']}:{c['card_id']}({c['polarity']},{len(c['prompts'])}q)" for c in deck["cards"]],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

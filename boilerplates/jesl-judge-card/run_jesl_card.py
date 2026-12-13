#!/usr/bin/env python3
"""JESL Judge Card Runner — 3-Layer System One Paragon Kernel Boilerplate.

Zero external pip dependencies (100% Python 3.10+ stdlib).
Executes any JESL Judge Card (Warhead V2 JSON schema) against your local System One
endpoint (`http://127.0.0.1:8090/v1/systemone` — Gemini Decisions `gemini-decision-1`,
Cloudflare Workers AI `@cf/cloudflare/clef-2`, TypeSafe `jev-latest`, or `deterministic-test`).

Architecture (3-Layer System One Machine):
  L1 (Disk/Input State) -> Clamped factual state (<= 12,000 chars, zero agent prose)
  L2 (Single Batched Decision Pass) -> ONE POST to :8090/v1/systemone with typed noul/choice/score questions
  L3 (Pure-Code Composition) -> `compose("weakest")` (minimum passing clause, NEVER average!) -> ALLOW | DENY | ESCALATE
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_SYSTEMONE_URL = "http://127.0.0.1:8090/v1/systemone"
STATE_CHAR_LIMIT = 12_000


def evaluate_jesl_card(
    card: dict[str, Any],
    state: str,
    *,
    systemone_url: str | None = None,
    timeout_sec: float = 12.0,
) -> dict[str, Any]:
    """Run L1 -> L2 -> L3 over a JESL Judge Card and return a deterministic verdict."""
    url = (systemone_url or os.environ.get("PARAGON_SYSTEMONE_URL") or DEFAULT_SYSTEMONE_URL).strip()
    questions = card.get("questions")
    if not isinstance(questions, dict) or not questions:
        raise ValueError("JESL_CARD_INVALID: 'questions' must be a non-empty object")

    payload = {
        "state": (state or "")[:STATE_CHAR_LIMIT],
        "questions": questions,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        raw = json.loads(resp.read().decode("utf-8", errors="replace"))

    answers = raw.get("answers") if isinstance(raw.get("answers"), dict) else {}
    policy = card.get("policy") if isinstance(card.get("policy"), dict) else {}
    allow_floor = float(policy.get("allow_floor", 0.75))
    deny_ceiling = float(policy.get("deny_ceiling", 0.35))
    clauses = policy.get("required_true") or [
        qid for qid, qspec in questions.items() if str(qspec.get("type", "noul")).lower() == "noul"
    ]
    invert_clauses = set(policy.get("required_false") or [])

    clause_scores: dict[str, float] = {}
    abstained_clauses: list[str] = []
    for qid in clauses:
        ans = answers.get(qid) if isinstance(answers.get(qid), dict) else {}
        if ans.get("abstained"):
            abstained_clauses.append(qid)
        p_true = float(ans.get("noul", (ans.get("probabilities") or {}).get("true", 0.0)))
        clause_scores[qid] = round(1.0 - p_true, 4) if qid in invert_clauses else round(p_true, 4)

    for qid in invert_clauses:
        if qid not in clause_scores:
            ans = answers.get(qid) if isinstance(answers.get(qid), dict) else {}
            if ans.get("abstained"):
                abstained_clauses.append(qid)
            p_true = float(ans.get("noul", (ans.get("probabilities") or {}).get("true", 0.0)))
            clause_scores[qid] = round(1.0 - p_true, 4)

    # Weakest-clause composition (minimum, NEVER average!)
    weakest_score = min(clause_scores.values()) if clause_scores else 0.0
    weakest_clause = min(clause_scores, key=lambda k: clause_scores[k]) if clause_scores else ""

    if abstained_clauses:
        verdict = "ESCALATE"
    elif weakest_score >= allow_floor:
        verdict = "ALLOW"
    elif weakest_score <= deny_ceiling:
        verdict = "DENY"
    else:
        verdict = "ESCALATE"

    return {
        "ok": True,
        "card_id": card.get("id", "unnamed-card"),
        "verdict": verdict,
        "composition": "weakest",
        "weakest_clause": weakest_clause,
        "weakest_score": weakest_score,
        "allow_floor": allow_floor,
        "deny_ceiling": deny_ceiling,
        "abstained_clauses": abstained_clauses,
        "clause_scores": clause_scores,
        "backend": raw.get("backend"),
        "model": raw.get("model"),
        "answers": answers,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Execute a JESL Judge Card against local System One (:8090)")
    ap.add_argument("--card", required=True, help="Path to JESL Judge Card JSON file")
    ap.add_argument("--state-file", default=None, help="Path to factual state text file")
    ap.add_argument("--state", default=None, help="Inline factual state string")
    ap.add_argument("--url", default=None, help="Override System One URL (default: http://127.0.0.1:8090/v1/systemone)")
    args = ap.parse_args()

    card = json.loads(Path(args.card).expanduser().read_text(encoding="utf-8"))
    if args.state_file:
        state = Path(args.state_file).expanduser().read_text(encoding="utf-8")
    elif args.state is not None:
        state = args.state
    else:
        state = sys.stdin.read()

    result = evaluate_jesl_card(card, state, systemone_url=args.url)
    print(json.dumps(result, indent=2))
    return 0 if result["verdict"] == "ALLOW" else (2 if result["verdict"] == "DENY" else 1)


if __name__ == "__main__":
    raise SystemExit(main())

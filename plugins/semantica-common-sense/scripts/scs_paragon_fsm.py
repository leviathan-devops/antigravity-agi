#!/usr/bin/env python3
"""scs_paragon_fsm.py — L3 Paragon V2 Decision Fusion, EvidenceTriad & H3b Semantic Adjudicator.

Standalone zero-coupling fusion layer:
  - Enforces EvidenceTriad {pattern, state, evidence} on every fired block.
  - Enforces LAW-23 Fusion Guard: act ONLY when calibrated gate is armed AND
    prob >= actThreshold AND !abstained AND unknown_prob < 0.45.
  - Unarmed high-prob or [flagThreshold..actThreshold) -> loud warning (never silent).
  - Dead :8090 on H3b -> loud SCS_SYSTEMONE_UNAVAILABLE warning (never silent pass).
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import scs_store

TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
STOPWORDS = frozenset({
    "def", "return", "true", "false", "none", "and", "not", "for", "with", "from",
    "import", "else", "elif", "self", "class", "the", "that", "this", "when", "only",
    "must", "not", "into", "after", "before", "all", "any", "line", "file", "code",
})


class ScsTriadError(RuntimeError):
    """Raised if a fired enforcement action lacks a complete EvidenceTriad."""


@dataclass(frozen=True)
class EvidenceTriad:
    pattern: dict[str, Any]
    state: dict[str, Any]
    evidence: dict[str, Any]

    def validate(self) -> None:
        if not (self.pattern.get("gateId") and self.pattern.get("decisionKeys")):
            raise ScsTriadError("I2_TRIAD_REQUIRED: missing pattern.gateId/decisionKeys")
        if not (self.state.get("fromState") and self.state.get("toState")):
            raise ScsTriadError("I2_TRIAD_REQUIRED: missing state transition fields")
        if not (self.evidence.get("file") and self.evidence.get("detail")):
            raise ScsTriadError("I2_TRIAD_REQUIRED: missing evidence file/detail")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {"pattern": dict(self.pattern), "state": dict(self.state), "evidence": dict(self.evidence)}


def rank_relevant_w5(diff_hunk: str, w5_decisions: list[dict[str, Any]], top_k: int = 4) -> list[dict[str, Any]]:
    """Select top-K most relevant W5 decisions via IDF-weighted overlap + exact bound_symbol boost."""
    diff_tokens = {t.lower() for t in TOKEN_RE.findall(diff_hunk or "") if t.lower() not in STOPWORDS}
    n_docs = max(1, len(w5_decisions))
    doc_tokens_list: list[set[str]] = []
    df: dict[str, int] = {}

    for dec in w5_decisions:
        blob = " ".join([
            str(dec.get("canonical_key") or ""),
            str(dec.get("scenario") or ""),
            str(dec.get("semantic_invariant") or ""),
            " ".join(str(s) for s in (dec.get("bound_symbols") or [])),
        ])
        dtoks = {t.lower() for t in TOKEN_RE.findall(blob) if t.lower() not in STOPWORDS}
        doc_tokens_list.append(dtoks)
        for tok in dtoks:
            df[tok] = df.get(tok, 0) + 1

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, (dec, dtoks) in enumerate(zip(w5_decisions, doc_tokens_list)):
        overlap = diff_tokens & dtoks
        score = sum(math.log(1.0 + n_docs / (1.0 + df.get(t, 1))) for t in overlap)
        # Boost exact bound_symbol identifier match (e.g., e2_chain.py::branch)
        for sym in dec.get("bound_symbols") or []:
            if "::" in str(sym):
                ident = str(sym).split("::", 1)[1].strip().lower()
                if ident and ident in diff_tokens:
                    score += 3.5
        scored.append((round(score, 4), -idx, dec))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    if not scored:
        return []
    best_score = scored[0][0]
    if best_score <= 0.0:
        return [item[2] for item in scored[: min(2, top_k)]]
    min_keep = max(1.5, 0.35 * best_score)
    kept = [item[2] for item in scored if item[0] >= min_keep][: min(3, top_k)]
    return kept or [scored[0][2]]


def fuse_decision(
    *,
    gate_id: str,
    answer: Any,
    batch_status: str,
    cal: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """LAW-23 Fusion Guard -> (action: 'deny'|'warn'|'allow'|'unavailable', token)."""
    if batch_status != "OK" or answer is None:
        return "unavailable", "SCS_SYSTEMONE_UNAVAILABLE"
    if answer.status == "NAN_REJECTED":
        return "unavailable", "SCS_JUDGE_NAN_REJECTED"
    if answer.status == "UNAVAILABLE":
        return "unavailable", "SCS_SYSTEMONE_UNAVAILABLE"
    if answer.status == "ABSTAINED" or answer.abstained or answer.unknown_prob >= 0.45:
        return "allow", "SCS_JUDGE_ABSTAINED"

    gc = scs_store.get_gate_calibration(gate_id, cal)
    act_t = float(gc["actThreshold"])
    flag_t = float(gc["flagThreshold"])
    armed = bool(gc["armed"])

    if answer.prob >= act_t:
        if armed:
            if scs_store.get_active_session_mode() == "STEER":
                return "warn", f"{gate_id}_STEER_WARN"
            return "deny", f"{gate_id}_BLOCKED"
        return "warn", f"{gate_id}_UNARMED_HIGH"
    if answer.prob >= flag_t:
        return "warn", f"{gate_id}_FLAGGED"
    return "allow", f"{gate_id}_CLEAN"


def evaluate_h3b_edit_drift(
    *,
    project: str,
    file_path: str,
    diff_hunk: str,
    w5_decisions: list[dict[str, Any]],
    session_id: str,
    bridge: Any,
    db_path: Path | None = None,
    cal_path: Path | None = None,
    extra_graph_context: str = "",
) -> dict[str, Any]:
    """Run single-request batched :8090 H3b semantic edit-drift adjudication."""
    t0 = time.perf_counter()
    top_w5 = rank_relevant_w5(diff_hunk, w5_decisions, top_k=4)
    extra_ctx = (extra_graph_context or "").strip()
    if not top_w5 and not extra_ctx:
        return {}

    lines = ["=== [SEALED_W5_DECISION] ==="]
    keys: list[str] = []
    for dec in top_w5:
        ck = str(dec.get("canonical_key") or dec.get("decision_id"))
        keys.append(ck)
        lines.append(
            f"- [{ck}] scenario={dec.get('scenario')} | "
            f"invariant={dec.get('semantic_invariant')} | symbols={dec.get('bound_symbols')}"
        )
    if extra_ctx:
        lines.append("\n=== [SESSION_N_GRAPH_CONTEXT] ===")
        lines.append(extra_ctx[:2000])
        if not keys:
            keys.append("SESSION_N_GRAPH")
    lines.append("\n=== [PROPOSED_DIFF] ===")
    lines.append(f"file: {file_path}\n{diff_hunk}")
    state_blob = "\n".join(lines)

    answers, status = bridge.systemone_batch(
        state_blob,
        {"Q_VIOLATES_W5": bridge.build_h3b_question()},
        gate_map={"Q_VIOLATES_W5": "H3B_EDIT_DRIFT"},
        db_path=db_path,
        cal_path=cal_path,
    )
    ans = answers.get("Q_VIOLATES_W5")
    cal = scs_store.load_calibration(cal_path)
    action, token = fuse_decision(gate_id="H3B_EDIT_DRIFT", answer=ans, batch_status=status, cal=cal)
    lat_ms = (time.perf_counter() - t0) * 1000.0

    if action == "unavailable":
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H3B_EDIT_DRIFT",
            verdict="warn",
            token=token,
            latency_ms=lat_ms,
            detail={"file": file_path, "keys": keys, "batch_status": status},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                f"[{token}] System One :8090 unavailable during H3b W5 prose check on "
                f"{Path(file_path).name} ({', '.join(keys)}). L1 mechanical gates remain active."
            )
        }

    if action == "deny":
        triad = EvidenceTriad(
            pattern={"gateId": "H3B_EDIT_DRIFT", "decisionKeys": keys},
            state={"fromState": "MONITORING", "toState": "INTERVENING"},
            evidence={
                "file": file_path,
                "prob": ans.prob,
                "unknown_prob": ans.unknown_prob,
                "detail": f"imajev-4b flagged semantic W5 contradiction (p={ans.prob:.3f})",
            },
        ).to_dict()
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H3B_EDIT_DRIFT",
            verdict="deny",
            token="SEMANTICA_W5_PROSE_VIOLATION_BLOCKED",
            latency_ms=lat_ms,
            detail=triad,
            db_path=db_path,
        )
        return {
            "decision": "deny",
            "reason": (
                f"SEMANTICA_W5_PROSE_VIOLATION_BLOCKED on {Path(file_path).name} "
                f"(p={ans.prob:.3f}, bound W5: {', '.join(keys)}). "
                f"Preserve the SEALED W5 behavioral law OR record an audited "
                f"semantica_override_decision(project='{project}', evidence_refs=[...])."
            ),
        }

    if action == "warn":
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H3B_EDIT_DRIFT",
            verdict="warn",
            token=token,
            latency_ms=lat_ms,
            detail={"file": file_path, "prob": ans.prob, "keys": keys},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                f"[{token} | p={ans.prob:.3f}] Potential drift against SEALED W5 prose laws "
                f"({', '.join(keys)}) in {Path(file_path).name}. Verify compliance or record override."
            )
        }

    if token == "SCS_JUDGE_ABSTAINED" or (ans is not None and getattr(ans, "abstained", False)):
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H3B_EDIT_DRIFT",
            verdict="warn",
            token="SCS_JUDGE_ABSTAINED",
            latency_ms=lat_ms,
            detail={"file": file_path, "prob": ans.prob if ans else -1.0, "keys": keys, "cached": bool(ans and ans.cached)},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                f"[SCS_JUDGE_ABSTAINED | H3B_EDIT_DRIFT] System One abstained on {Path(file_path).name}; "
                "verify SEALED W5 compliance manually (not logged as clean)."
            )
        }

    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H3B_EDIT_DRIFT",
        verdict="allow",
        token=token,
        latency_ms=lat_ms,
        detail={"file": file_path, "prob": ans.prob if ans else -1.0, "keys": keys, "cached": bool(ans and ans.cached)},
        db_path=db_path,
    )
    return {}

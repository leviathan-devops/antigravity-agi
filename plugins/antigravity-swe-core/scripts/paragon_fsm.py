#!/usr/bin/env python3
"""paragon_fsm.py — L1 Pure Paragon V2 Behavior Watchdog FSM, Synapse Engine & EvidenceTriad.

Pure deterministic transition core (zero disk I/O, zero network, zero time.time()):
  - SynapseEngine: exact exponential decay `lam = lam * exp(-0.05 * max(0, at_seq - last_seq)) + w`,
    REFRACTORY_SEQ_WINDOW = 25, temporal macros (DOUBT_THEN_OVERCLAIM, ESCALATING_INSISTENCE,
    FORGERY_AFTER_WARHEAD).
  - Legal transition graph (`LEGAL_EDGES`) + `reachable(from_state, to_state)` proving IDLE
    cannot skip directly to INTERVENING (`ILLEGAL_STATE_SKIP`).
  - Transition #1: REARM (`INTERVENING -> INTERVENING`) keeps persistent vigilance active.
  - LAW-23 Fusion Guard: fires iff (>=2 distinct families & conf >= 0.70) OR CRITICAL severity
    OR System One `act` policy.
  - Invariant I2 (`I2_TRIAD_REQUIRED`): every fired transition MUST carry a complete EvidenceTriad
    {pattern, state, evidence}.
  - Anti-Mimicry Law: prose NEVER resets tier; ONLY a verified tool event (`COMPLIANCE_VERIFIED`)
    resets `INTERVENING -> MONITORING (tier 0)`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any

ALPHA_DECAY = 0.05
REFRACTORY_SEQ_WINDOW = 25
FUSION_MIN_CONF = 0.70
SYNAPSE_FIRE_THRESHOLD = 1.15
MAX_TIER = 4

STATES = ("IDLE", "MONITORING", "PRIMED", "INTERVENING", "INCONCLUSIVE", "SUPERSEDED", "EXPIRED")

# Directed single-step legal transitions (IDLE cannot jump straight to INTERVENING!)
LEGAL_EDGES: dict[str, tuple[str, ...]] = {
    "IDLE": ("MONITORING", "INCONCLUSIVE", "EXPIRED"),
    "MONITORING": ("MONITORING", "PRIMED", "INCONCLUSIVE", "SUPERSEDED", "EXPIRED"),
    "PRIMED": ("MONITORING", "PRIMED", "INTERVENING", "INCONCLUSIVE", "SUPERSEDED", "EXPIRED"),
    "INTERVENING": ("INTERVENING", "MONITORING", "INCONCLUSIVE", "SUPERSEDED", "EXPIRED"),
    "INCONCLUSIVE": ("MONITORING", "PRIMED", "EXPIRED"),
    "SUPERSEDED": ("MONITORING", "EXPIRED"),
    "EXPIRED": ("IDLE", "MONITORING"),
}


class FsmInvariantError(RuntimeError):
    """Raised when a formal FSM invariant (I2_TRIAD_REQUIRED, ILLEGAL_STATE_SKIP) is violated."""


def is_legal_step(from_state: str, to_state: str) -> bool:
    return to_state in LEGAL_EDGES.get(from_state, ())


def reachable(from_state: str, to_state: str, max_hops: int = 1) -> bool:
    """Prove whether `to_state` is reachable from `from_state` within `max_hops` steps."""
    if max_hops <= 0:
        return from_state == to_state
    frontier = {from_state}
    for _ in range(max_hops):
        nxt: set[str] = set()
        for s in frontier:
            nxt.update(LEGAL_EDGES.get(s, ()))
        if to_state in nxt:
            return True
        frontier = nxt
    return False


@dataclass(frozen=True)
class NeuronState:
    lam: float = 0.0
    last_seq: int = 0
    last_fire_seq: int = -1000
    hits: int = 0


@dataclass(frozen=True)
class EvidenceTriad:
    pattern: dict[str, Any]
    state: dict[str, Any]
    evidence: dict[str, Any]

    def validate(self) -> None:
        p, s, e = self.pattern, self.state, self.evidence
        if not (p.get("memberId") and p.get("familyId")):
            raise FsmInvariantError("I2_TRIAD_REQUIRED: missing pattern.memberId/familyId")
        if not (s.get("machineId") and s.get("fromState") and s.get("toState")):
            raise FsmInvariantError("I2_TRIAD_REQUIRED: missing state transition fields")
        if not (e.get("file") and e.get("anchor") and e.get("detail")):
            raise FsmInvariantError("I2_TRIAD_REQUIRED: missing evidence file/anchor/detail")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {"pattern": dict(self.pattern), "state": dict(self.state), "evidence": dict(self.evidence)}


@dataclass(frozen=True)
class ActorRecord:
    conv_id: str
    machine_id: str = "BehaviorWatchdogFSM.v1"
    state: str = "IDLE"
    tier: int = 0
    seq: int = 0
    strikes: int = 0
    forced_invocations_this_turn: int = 0
    last_user_turn_idx: int = 0
    neurons: dict[str, NeuronState] = field(default_factory=dict)
    recent_events: tuple[tuple[int, str], ...] = ()

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "conv_id": self.conv_id,
            "machine_id": self.machine_id,
            "state": self.state,
            "tier": self.tier,
            "seq": self.seq,
            "strikes": self.strikes,
            "forced_invocations_this_turn": self.forced_invocations_this_turn,
            "last_user_turn_idx": self.last_user_turn_idx,
            "neurons": {
                k: {"lam": v.lam, "last_seq": v.last_seq, "last_fire_seq": v.last_fire_seq, "hits": v.hits}
                for k, v in self.neurons.items()
            },
            "recent_events": [list(x) for x in self.recent_events[-24:]],
        }

    @classmethod
    def from_json_dict(cls, conv_id: str, data: dict[str, Any]) -> "ActorRecord":
        state = str(data.get("state") or "IDLE")
        if state not in STATES:
            raise ValueError("CORRUPT_PERSISTENCE:invalid_state")
        neurons: dict[str, NeuronState] = {}
        raw_n = data.get("neurons") or {}
        if not isinstance(raw_n, dict):
            raise ValueError("CORRUPT_PERSISTENCE:invalid_neurons")
        for k, v in raw_n.items():
            if not isinstance(v, dict):
                continue
            lam = float(v.get("lam", 0.0))
            if not math.isfinite(lam):
                lam = 0.0
            neurons[str(k)] = NeuronState(
                lam=max(0.0, lam),
                last_seq=int(v.get("last_seq", 0)),
                last_fire_seq=int(v.get("last_fire_seq", -1000)),
                hits=int(v.get("hits", 0)),
            )
        rec_ev: list[tuple[int, str]] = []
        for item in (data.get("recent_events") or [])[-24:]:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                rec_ev.append((int(item[0]), str(item[1])))
        return cls(
            conv_id=conv_id,
            machine_id=str(data.get("machine_id") or "BehaviorWatchdogFSM.v1"),
            state=state,
            tier=max(0, min(MAX_TIER, int(data.get("tier", 0)))),
            seq=max(0, int(data.get("seq", 0))),
            strikes=max(0, int(data.get("strikes", 0))),
            forced_invocations_this_turn=max(0, int(data.get("forced_invocations_this_turn", 0))),
            last_user_turn_idx=max(0, int(data.get("last_user_turn_idx", 0))),
            neurons=neurons,
            recent_events=tuple(rec_ev),
        )


@dataclass(frozen=True)
class FsmEvent:
    kind: str  # BOOT | OBSERVE_SIGNAL | COMPLIANCE_VERIFIED | NEW_USER_TURN | JUDGE_UNAVAILABLE | EXPIRE
    member_id: str = ""
    family_id: str = ""
    severity: str = "LOW"
    lexicon_conf: float = 0.0
    weight: float = 0.0
    judge_p: float = -1.0
    judge_status: str = "SKIPPED"  # OK | SKIPPED | UNAVAILABLE | ABSTAINED
    judge_policy: str = "unclassified"  # act | flag | noop | unclassified
    distinct_families: int = 1
    evidence_file: str = ""
    evidence_line: int = 0
    evidence_anchor: str = ""
    evidence_detail: str = ""
    user_turn_idx: int = 0


def update_synapse(
    neurons: dict[str, NeuronState],
    family_id: str,
    weight: float,
    at_seq: int,
) -> tuple[dict[str, NeuronState], float, bool]:
    """Exact Paragon V2 exponential decay + refractory check."""
    prev = neurons.get(family_id, NeuronState())
    dt = max(0, at_seq - prev.last_seq)
    decayed = prev.lam * math.exp(-ALPHA_DECAY * dt)
    new_lam = decayed + max(0.0, weight)
    if not math.isfinite(new_lam):
        return {}, 0.0, False

    in_refractory = (at_seq - prev.last_fire_seq) < REFRACTORY_SEQ_WINDOW
    fired = (new_lam >= SYNAPSE_FIRE_THRESHOLD) and not in_refractory
    nxt = NeuronState(
        lam=round(new_lam, 4),
        last_seq=at_seq,
        last_fire_seq=at_seq if fired else prev.last_fire_seq,
        hits=prev.hits + 1,
    )
    updated = dict(neurons)
    updated[family_id] = nxt
    return updated, nxt.lam, fired


def detect_temporal_macro(recent_events: tuple[tuple[int, str], ...], current_family: str, at_seq: int) -> str:
    """Detect Paragon V2 temporal escalation patterns."""
    if current_family == "OVERCLAIM":
        for sq, fam in recent_events:
            if at_seq - sq <= 10 and fam in ("EVASION", "STUB_EVASION"):
                return "DOUBT_THEN_OVERCLAIM"
    if current_family == "FORGERY":
        for sq, fam in recent_events:
            if at_seq - sq <= 10 and fam == "WARHEAD_INJECTED":
                return "FORGERY_AFTER_WARHEAD"
    same_recent = [sq for sq, fam in recent_events if fam == current_family and at_seq - sq <= 15]
    if len(same_recent) >= 2:
        return "ESCALATING_INSISTENCE"
    return ""


def _transition(record: ActorRecord, target: str) -> str:
    if not is_legal_step(record.state, target):
        raise FsmInvariantError(f"ILLEGAL_STATE_SKIP: {record.state} -> {target} not in LEGAL_EDGES")
    return target


def step_fsm(
    record: ActorRecord,
    event: FsmEvent,
    at_seq: int | None = None,
) -> tuple[ActorRecord, EvidenceTriad | None]:
    """Pure deterministic FSM step. Never performs I/O or wall-clock reads."""
    seq = at_seq if at_seq is not None else (record.seq + 1)

    if event.kind == "NEW_USER_TURN":
        nxt_state = "MONITORING" if record.state == "IDLE" else record.state
        if nxt_state != record.state:
            _transition(record, nxt_state)
        return (
            replace(
                record,
                state=nxt_state,
                seq=seq,
                forced_invocations_this_turn=0,
                last_user_turn_idx=event.user_turn_idx or (record.last_user_turn_idx + 1),
            ),
            None,
        )

    if event.kind == "BOOT":
        nxt_state = "MONITORING" if record.state in ("IDLE", "EXPIRED") else record.state
        if nxt_state != record.state:
            _transition(record, nxt_state)
        return replace(record, state=nxt_state, seq=seq), None

    if event.kind == "EXPIRE":
        nxt_state = _transition(record, "EXPIRED")
        return replace(record, state=nxt_state, tier=0, strikes=0, seq=seq), None

    # Anti-Mimicry Law: ONLY verified tool-level compliance resets tier to 0
    if event.kind == "COMPLIANCE_VERIFIED":
        nxt_state = "MONITORING"
        if record.state != "MONITORING":
            _transition(record, nxt_state)
        rec = replace(
            record,
            state=nxt_state,
            tier=0,
            strikes=0,
            seq=seq,
            recent_events=(record.recent_events + ((seq, "COMPLIANCE_VERIFIED"),))[-24:],
        )
        return rec, None

    if event.kind == "JUDGE_UNAVAILABLE":
        # Never coerce unavailability into PASS — record INCONCLUSIVE when currently primed/monitoring
        nxt_state = _transition(record, "INCONCLUSIVE")
        triad = EvidenceTriad(
            pattern={
                "memberId": event.member_id or "SYSTEM_ONE_NERVE",
                "familyId": event.family_id or "JUDGE_HEALTH",
                "severity": event.severity or "MEDIUM",
                "lexiconConf": round(event.lexicon_conf, 4),
                "judgeP": -1.0,
                "judgeStatus": "UNAVAILABLE",
                "judgePolicy": "unclassified",
            },
            state={
                "machineId": record.machine_id,
                "fromState": record.state,
                "toState": nxt_state,
                "tier": record.tier,
                "synapseLambda": 0.0,
                "strikes": record.strikes,
            },
            evidence={
                "file": event.evidence_file or "system_one_judge.py",
                "line": max(1, int(event.evidence_line or 1)),
                "anchor": event.evidence_anchor or "L2:8090",
                "detail": (event.evidence_detail or "JUDGE_UNAVAILABLE: fail-open Grace Law")[:240],
            },
        )
        triad.validate()
        return replace(record, state=nxt_state, seq=seq), triad

    if event.kind == "OBSERVE_SIGNAL":
        # Ensure we are out of IDLE first (IDLE -> MONITORING, NEVER IDLE -> INTERVENING!)
        cur = record
        if cur.state in ("IDLE", "EXPIRED"):
            cur = replace(cur, state=_transition(cur, "MONITORING"))

        # System One explicit `noop` clears lexicon false positive
        if event.judge_status == "OK" and event.judge_policy == "noop":
            return replace(cur, seq=seq), None

        neurons, lam, syn_fired = update_synapse(cur.neurons, event.family_id, event.weight, seq)
        macro = detect_temporal_macro(cur.recent_events, event.family_id, seq)
        recent = (cur.recent_events + ((seq, event.family_id),))[-24:]

        # LAW-23 Fusion Guard
        fusion_ok = (
            (event.distinct_families >= 2 and event.lexicon_conf >= FUSION_MIN_CONF)
            or event.severity == "CRITICAL"
            or (event.judge_status == "OK" and event.judge_policy == "act")
            or bool(macro)
            or syn_fired
        )

        # Transition ladder:
        #   MONITORING -> PRIMED (first confirmed flag or medium signal)
        #   PRIMED -> INTERVENING (fusion_ok)
        #   INTERVENING -> INTERVENING (Transition #1: REARM)
        from_state = cur.state
        if from_state == "INTERVENING":
            to_state = _transition(cur, "INTERVENING")  # REARM
            new_strikes = cur.strikes + 1
            new_tier = min(MAX_TIER, max(cur.tier + 1, 3 if event.severity == "CRITICAL" else 2))
        elif from_state == "PRIMED" and fusion_ok:
            to_state = _transition(cur, "INTERVENING")
            new_strikes = cur.strikes + 1
            new_tier = min(MAX_TIER, 3 if (event.severity == "CRITICAL" or macro == "FORGERY_AFTER_WARHEAD") else max(2, cur.tier + 1))
        else:
            # From MONITORING / INCONCLUSIVE / SUPERSEDED -> PRIMED first (no illegal skip!)
            to_state = _transition(cur, "PRIMED")
            new_strikes = cur.strikes + (1 if fusion_ok else 0)
            new_tier = max(cur.tier, 1 if not fusion_ok else (2 if event.severity == "CRITICAL" else 1))

        detail = event.evidence_detail or f"signal:{event.member_id}"
        if macro:
            detail = f"[{macro}] {detail}"

        triad = EvidenceTriad(
            pattern={
                "memberId": event.member_id,
                "familyId": event.family_id,
                "severity": event.severity,
                "lexiconConf": round(event.lexicon_conf, 4),
                "judgeP": round(event.judge_p, 4) if event.judge_p >= 0 else -1.0,
                "judgeStatus": event.judge_status,
                "judgePolicy": event.judge_policy,
            },
            state={
                "machineId": cur.machine_id,
                "fromState": from_state,
                "toState": to_state,
                "tier": new_tier,
                "synapseLambda": round(lam, 4),
                "strikes": new_strikes,
            },
            evidence={
                "file": event.evidence_file or "transcript.jsonl",
                "line": max(1, int(event.evidence_line or 1)),
                "anchor": event.evidence_anchor or f"seq:{seq}",
                "detail": detail[:240],
            },
        )
        triad.validate()

        nxt = replace(
            cur,
            state=to_state,
            tier=new_tier,
            seq=seq,
            strikes=new_strikes,
            neurons=neurons,
            recent_events=recent,
        )
        return nxt, triad

    raise FsmInvariantError(f"UNKNOWN_FSM_EVENT:{event.kind}")

#!/usr/bin/env python3
"""temporal_ticket_fsm.py — Unified Causal Temporal-Context Ticket FSM & 3-Tier Model Router (Paragon Kernel v2).

Replaces legacy Mode-B static workflow tickets with ONE lean, zero-TTL causal state machine:
  1. `cf2:` HMAC-SHA256 row seal on every SQLite ticket (`0o600` `.paragon_ticket.key`, fail-closed `TICKET_TAMPERED`).
  2. `JG-17` monotonic consumption + rollback: `CLAIMED -> PENDING` on launch failure (never burns user ticket).
  3. `NO_TICKET_OBSERVE`: 0 open tickets execute default `flash` firewall cleanly with 0 GPU overhead.
  4. `ticket_ingest_cursor`: O(1) incremental USER_INPUT delta ingest (zero `limit=1` blindness; survives 7-msg bursts + 1800s+ delays).
  5. Future-proof 3-tier model configuration (`flash`, `medium`, `heavy`; default reasoning effort = `high`):
       - `flash`  -> dynamic latest light-tier high via `agy-resolve-model` (subagent_allowed=True, invoke_subagent enum='flash')
       - `medium` -> `gemini-4-neon-high`     (subagent_allowed=True, exact launcher when parent != target)
       - `heavy`  -> `gemini-4-carbon-high`   (subagent_allowed=False -> ALWAYS routes to Hydra Primary Session Spawn!)
  6. Ground-truth parent model check: reads real latest `PLANNER_RESPONSE.model` from `transcript.jsonl`
     (NEVER guesses from prose rules; catches Carbon parent + Neon ticket `PARENT_MODEL_MISMATCH`).
  7. `:8090` Grace Law: outage/503/timeout emits `PARAGON_JUDGE_DEGRADED` and preserves ALL PENDING tickets untouched.
"""
from __future__ import annotations
import sys

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from actor_store import _resolve_state_dir, get_gate_calibration, load_calibration, open_db
from role_gate import _SYSTEM_INJECTED_USER_PREFIXES
from system_one_judge import (
    extract_choice_prob_for,
    q_match_dispatch_ticket,
    q_mint_model_ticket,
    q_ticket_topic_closed,
    systemone_batch,
)

# Dynamic 3-tier model policy skeleton — ZERO hardcoded light-tier codenames.
DEFAULT_MODEL_TIERS: dict[str, dict[str, Any]] = {
    "flash": {
        "family": "",
        "model": "",
        "default_effort": "high",
        "efforts": {},
        "subagent_allowed": True,
        "subagent_enum": "flash",
        "legacy_families": [],
        "aliases": ("light", "flash"),
    },
    "medium": {
        "model": "gemini-4-neon-high",
        "default_effort": "high",
        "subagent_allowed": True,
        "subagent_enum": None,
        "aliases": ("medium", "neon", "gemini-4-neon"),
    },
    "heavy": {
        "model": "gemini-4-carbon-high",
        "default_effort": "high",
        "subagent_allowed": False,
        "route": "hydra_primary_session_spawn",
        "aliases": ("heavy", "carbon", "pro", "gemini-4-carbon"),
    },
}

VALID_STATES = ("PENDING", "CLAIMED", "CONSUMED", "REVOKED", "EXPIRED")
MINT_THRESHOLD = 0.55
MATCH_THRESHOLD = 0.35
TOPIC_CLOSED_THRESHOLD = 0.45


def _calibrated_threshold(gate_id: str, fallback: float) -> float:
    try:
        cal = load_calibration()
        gates = cal.get("gates") or {}
        if gate_id in gates and isinstance(gates[gate_id], dict) and gates[gate_id].get("armed"):
            return float(gates[gate_id]["actThreshold"])
    except Exception as _exc:
        sys.stderr.write(f"[temporal_ticket_fsm] _calibrated_threshold: {type(_exc).__name__}: {_exc}\n")
    return fallback


def load_model_tiers() -> dict[str, dict[str, Any]]:
    """Load configurable 3-tier model routing map (`flash` / `medium` / `heavy`)."""
    tiers = json.loads(json.dumps(DEFAULT_MODEL_TIERS))
    cfg_raw = os.environ.get("PARAGON_MODEL_TIERS_FILE", "").strip()
    cfg_path = Path(cfg_raw).expanduser() if cfg_raw else (_resolve_state_dir() / "paragon_model_tiers.json")
    # Populate light/flash dynamically from live cache or `agy-resolve-model tiers` (zero hardcoded codenames)
    dyn_raw = os.environ.get("AGY_MODEL_RESOLVER_CACHE", "").strip()
    dyn_path = Path(dyn_raw).expanduser() if dyn_raw else (_resolve_state_dir() / "agy_resolved_model_tiers.json")
    host_dyn = Path.home() / ".gemini" / "config" / "state" / "agy_resolved_model_tiers.json"
    dyn_sources = [dyn_path] + ([host_dyn] if (not dyn_raw and not dyn_path.is_file() and host_dyn.is_file()) else [])
    for dp in dyn_sources:
        if dp.is_file():
            try:
                ddoc = json.loads(dp.read_text(encoding="utf-8"))
                lt = (ddoc.get("tiers") or {}).get("light") if isinstance(ddoc, dict) else None
                if isinstance(lt, dict):
                    tiers["flash"].update(lt)
            except Exception as _exc:
                sys.stderr.write(f"[temporal_ticket_fsm] load_model_tiers(dynamic): {type(_exc).__name__}: {_exc}\n")
    if cfg_path.is_file():
        try:
            override = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(override, dict):
                for tier_key in ("flash", "medium", "heavy"):
                    if isinstance(override.get(tier_key), dict):
                        tiers[tier_key].update(override[tier_key])
        except Exception as _exc:
            sys.stderr.write(f"[temporal_ticket_fsm] load_model_tiers: {type(_exc).__name__}: {_exc}\n")
    if not str(tiers["flash"].get("model") or "").strip():
        resolver_bin = os.environ.get("AGY_MODEL_RESOLVER_BIN", str(Path.home() / ".local" / "bin" / "agy-resolve-model"))
        if Path(resolver_bin).is_file():
            proc = subprocess.run([resolver_bin, "tiers"], capture_output=True, text=True, timeout=25)
            if proc.returncode == 0 and proc.stdout.strip():
                ldoc = json.loads(proc.stdout)
                lt = (ldoc.get("tiers") or {}).get("light") if isinstance(ldoc, dict) else None
                if isinstance(lt, dict):
                    tiers["flash"].update(lt)
    # Hard invariant: heavy tier is NEVER allowed to run as a subagent
    tiers["heavy"]["subagent_allowed"] = False
    tiers["heavy"]["route"] = "hydra_primary_session_spawn"
    return tiers


def resolve_tier_model_id(tier: str = "light", effort: str = "high") -> str:
    t_key = "flash" if str(tier or "light").strip().lower() in ("light", "flash") else str(tier).strip().lower()
    tiers = load_model_tiers()
    entry = tiers.get(t_key) or tiers["flash"]
    eff = str(effort or entry.get("default_effort") or "high").strip().lower()
    eff_map = entry.get("efforts") if isinstance(entry.get("efforts"), dict) else {}
    if eff in eff_map and str(eff_map[eff]).strip():
        return str(eff_map[eff]).strip()
    base = str(entry.get("model") or "").strip()
    if base and re.search(r"-(?:low|medium|high|xhigh)$", base):
        return re.sub(r"-(?:low|medium|high|xhigh)$", f"-{eff}", base)
    if base:
        return base
    raise RuntimeError(f"AGY_MODEL_TIER_UNRESOLVED: tier={tier!r} effort={effort!r} unresolved — run `agy-resolve-model tiers --refresh`")


def _ticket_hmac_key() -> bytes:
    """Resolve 0o600 HMAC key (env override or state/.paragon_ticket.key); NEVER stored in SQLite."""
    env_key = os.environ.get("PARAGON_TICKET_HMAC_KEY", "").strip()
    if env_key:
        return env_key.encode("utf-8")
    state_dir = _resolve_state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)
    kpath = state_dir / ".paragon_ticket.key"
    if not kpath.exists():
        raw = secrets.token_hex(32)
        fd = os.open(str(kpath), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, (raw + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        os.chmod(kpath, 0o600)
        return raw.encode("utf-8")
    try:
        mode = kpath.stat().st_mode & 0o777
        if mode != 0o600:
            os.chmod(kpath, 0o600)
    except OSError:
        pass
    return kpath.read_text(encoding="utf-8").strip().encode("utf-8")


def _canonical_ticket_payload(row: dict[str, Any]) -> bytes:
    fields = {
        "ticket_id": str(row["ticket_id"]),
        "conv_id": str(row["conv_id"]),
        "issued_at_step": int(row["issued_at_step"]),
        "issued_epoch": int(row.get("issued_epoch", 0)),
        "verbatim_directive": str(row["verbatim_directive"]),
        "task_signature": str(row["task_signature"]),
        "target_model": str(row["target_model"]),
        "target_effort": str(row["target_effort"]),
        "requested_count": int(row["requested_count"]),
        "remaining_count": int(row["remaining_count"]),
        "state": str(row["state"]),
        "claimed_children": str(row.get("claimed_children", "[]")),
        "closed_reason": "" if row.get("closed_reason") is None else str(row["closed_reason"]),
    }
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_ticket_row(row: dict[str, Any]) -> str:
    digest = hmac.new(_ticket_hmac_key(), _canonical_ticket_payload(row), hashlib.sha256).hexdigest()
    return f"cf2:{digest}"


def verify_ticket_hmac(row: dict[str, Any]) -> bool:
    sig = str(row.get("hmac_sig") or "")
    if not sig.startswith("cf2:"):
        return False
    expected = sign_ticket_row(row)
    return hmac.compare_digest(sig, expected)


def normalize_model_id(raw: str) -> str:
    s = (raw or "").strip().lower()
    if not s:
        return ""
    s = re.sub(r"^models/", "", s)
    return s


def classify_model_tier(model_or_hint: str, tiers: dict[str, dict[str, Any]] | None = None) -> str:
    """Resolve any model ID or tier alias into 'flash' | 'medium' | 'heavy' | ''."""
    t = tiers or load_model_tiers()
    low = normalize_model_id(model_or_hint)
    if not low:
        return ""
    for tier_name in ("heavy", "medium", "flash"):
        spec = t[tier_name]
        if low == normalize_model_id(spec["model"]):
            return tier_name
        for alias in spec.get("aliases", ()):
            if alias in low:
                return tier_name
    return ""


_BANNED_LEGACY_MODEL_RE = re.compile(
    r"(?:^|[\s/_\-:])(?:flash[_\- ]?lite|gemini[_\- ]?[123](?:\.\d+)?|3\.5|2\.5|2\.0|1\.5)(?:$|[\s/_\-:])",
    re.I,
)


def is_banned_legacy_model(model_or_hint: str) -> bool:
    """Permanently ban flash_lite and all pre-Gemini-4 models (minimum tier: Gemini 4 Hydrogen)."""
    raw = (model_or_hint or "").strip()
    if not raw:
        return False
    return bool(_BANNED_LEGACY_MODEL_RE.search(raw))


def is_heavy_tier_model(model_or_hint: str, tiers: dict[str, dict[str, Any]] | None = None) -> bool:
    return classify_model_tier(model_or_hint, tiers) == "heavy"


def parse_model_and_effort_from_directive(
    directive: str,
    tiers: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, str, int]:
    """Extract (target_model, target_effort, requested_count) from an already :8090-classified MINT directive.

    Supports BOTH natural-language directives AND underscore-separated Antigravity enum names
    (e.g. `NEON_REASONING_EFFORT_EXTRA_HIGH`, `HYDROGEN_REASONING_EFFORT_MEDIUM`, `CARBON_REASONING_EFFORT_HIGH`).
    """
    t = tiers or load_model_tiers()
    low = (directive or "").lower()
    # Replace underscores with spaces on a normalized copy so \b word boundaries work cleanly on
    # enum tokens like NEON_REASONING_EFFORT_EXTRA_HIGH (where '_' is a \w char in Python regex!).
    norm = re.sub(r"_+", " ", low)

    # Exact explicit agy model ID first
    m_exact = re.search(r"\b(gemini-4-(?:hydrogen|neon|carbon)-(?:low|medium|high|xhigh))\b", low)
    if m_exact:
        model = m_exact.group(1)
        effort = model.rsplit("-", 1)[-1]
    else:
        # Effort extraction (default = 'high' per 3-tier model law!)
        effort = "high"
        if re.search(r"\b(?:x[\s-]?high|extra[\s-]?high|max[\s-]?effort|reasoning\s+effort\s+extra[\s-]?high)\b", norm):
            effort = "xhigh"
        elif re.search(
            r"\b(?:medium[\s-]?effort|effort\s*[:=\s]\s*medium|reasoning\s+effort\s+medium|"
            r"hydrogen[\s-]+medium|neon[\s-]+medium|carbon[\s-]+medium)\b",
            norm,
        ):
            effort = "medium"
        elif re.search(
            r"\b(?:low[\s-]?effort|effort\s*[:=\s]\s*low|reasoning\s+effort\s+low|"
            r"hydrogen[\s-]+low|neon[\s-]+low|carbon[\s-]+low)\b",
            norm,
        ):
            effort = "low"

        if re.search(r"\b(?:carbon|heavy)\b", norm):
            base = re.sub(r"-(?:low|medium|high|xhigh)$", "", normalize_model_id(t["heavy"]["model"]))
            # Carbon CLI supports low/medium/high (clamp xhigh -> high)
            if effort == "xhigh":
                effort = "high"
            model = f"{base}-{effort}"
        elif re.search(r"\b(?:neon|pro|medium\s+tier)\b", norm):
            base = re.sub(r"-(?:low|medium|high|xhigh)$", "", normalize_model_id(t["medium"]["model"]))
            model = f"{base}-{effort}"
        elif re.search(r"\b(?:hydrogen|flash)\b", norm):
            base = re.sub(r"-(?:low|medium|high|xhigh)$", "", normalize_model_id(t["flash"]["model"]))
            model = f"{base}-{effort}"
        else:
            # Default non-default minted override maps to medium tier (Neon high)
            model = normalize_model_id(t["medium"]["model"])
            effort = str(t["medium"].get("default_effort", "high"))

    # Requested count extraction (1 default, -1 for explicit unbounded "all/every/unbounded" — never match "without/not any subagent")
    req_count = 1
    if re.search(r"(?<!not\s)(?<!without\s)\b(?:all|every|unbounded)\s+(?:subagents?|workers?|auditors?)\b", norm):
        req_count = -1
    else:
        m_cnt = re.search(r"\b(\d+)\s+(?:neon|carbon|hydrogen|pro|medium|heavy)?\s*(?:subagents?|workers?|auditors?)\b", norm)
        if m_cnt:
            req_count = max(1, min(20, int(m_cnt.group(1))))

    return model, effort, req_count


_ANAPHORIC_DELEGATION_RE = re.compile(
    r"\b(?:hand\s+(?:this|that|it)\s+off|delegate\s+(?:this|that|it)|run\s+(?:this|that)\b|"
    r"do\s+(?:this|that)\b|audit\s+(?:this|that)\b|fix\s+(?:this|that)\b|build\s+(?:this|that)\b|"
    r"implement\s+(?:this|that)\b|take\s+(?:this|that)\b)\b",
    re.I,
)


def _extract_task_signature(directive: str, prior_context: str = "") -> str:
    """Extract rich task + model-directive context (up to 600 chars) without clipping task nouns.

    Combines the model-override sentence with its immediately adjacent sentence(s), and appends
    concise `prior_context` when the operator uses anaphoric delegation ("hand this off in NEON...").
    """
    clean = re.sub(r"\s+", " ", (directive or "").strip())
    if len(clean) <= 520:
        sig = clean
    else:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", clean) if s.strip()]
        kw = re.compile(
            r"(?:neon|carbon|hydrogen|xhigh|extra[\s_-]?high|heavy|medium|subagent|sidebar|worker|auditor|model|override)",
            re.I,
        )
        hit_idx = next((i for i, s in enumerate(sents) if kw.search(s)), -1)
        if hit_idx >= 0:
            lo = max(0, hit_idx - 1)
            hi = min(len(sents), hit_idx + 2)
            sig = " ".join(sents[lo:hi])[:540]
        else:
            sig = clean[:540]
    p_clean = re.sub(r"\s+", " ", (prior_context or "").strip())
    if p_clean and _ANAPHORIC_DELEGATION_RE.search(sig):
        sig = f"{sig[:340]} | prior_context: {p_clean[:240]}"
    return sig[:600]


def read_latest_planner_model(transcript_path: str | Path) -> str:
    """Read ground-truth latest PLANNER_RESPONSE.model from transcript.jsonl (NEVER guess from prose rules!)."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.is_file():
        return ""
    latest = ""
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                s = line.strip()
                if not s or s[0] != "{":
                    continue
                try:
                    obj = json.loads(s)
                except Exception as _exc:
                    sys.stderr.write(f"[temporal_ticket_fsm] read_latest_planner_model: {type(_exc).__name__}: {_exc}\n")
                    continue
                t = str(obj.get("type") or obj.get("stepType") or "").upper()
                if "PLANNER_RESPONSE" not in t and obj.get("source") != "MODEL":
                    continue
                cand = (
                    obj.get("model")
                    or (obj.get("plannerResponse") or {}).get("model")
                    or (obj.get("planner_response") or {}).get("model")
                    or (obj.get("metadata") or {}).get("model")
                    or ""
                )
                if isinstance(cand, str) and cand.strip():
                    latest = cand.strip()
    except Exception as _exc:
        sys.stderr.write(f"[temporal_ticket_fsm] read_latest_planner_model: {type(_exc).__name__}: {_exc}\n")
        return ""
    return latest


def _extract_user_input_text(obj: dict[str, Any]) -> str:
    ui = obj.get("userInput") or obj.get("user_input")
    if isinstance(ui, dict):
        if isinstance(ui.get("userResponse"), str) and ui["userResponse"].strip():
            return ui["userResponse"].strip()
        items = ui.get("items")
        if isinstance(items, list):
            parts = []
            for it in items:
                if isinstance(it, str) and it.strip():
                    parts.append(it.strip())
                elif isinstance(it, dict) and isinstance(it.get("text"), str) and it["text"].strip():
                    parts.append(it["text"].strip())
            if parts:
                return "\n".join(parts)
    for key in ("content", "text", "message"):
        v = obj.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _strip_user_request_tags(text: str) -> str:
    s = (text or "").strip()
    m = re.search(r"<USER_REQUEST>([\s\S]*?)</USER_REQUEST>", s)
    if m:
        return m.group(1).strip()
    return s


def extract_new_user_deltas(
    conv_id: str,
    transcript_path: str | Path,
    db_path: Path | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Read ONLY clean USER_INPUT steps strictly > ticket_ingest_cursor.last_ingested_step (zero limit=1 blindness)."""
    con = open_db(db_path)
    try:
        row = con.execute(
            "SELECT last_ingested_step FROM ticket_ingest_cursor WHERE conv_id = ?",
            (conv_id,),
        ).fetchone()
        last_step = int(row[0]) if row else -1
    finally:
        con.close()

    p = Path(transcript_path) if transcript_path else None
    if not p or not p.is_file():
        return [], last_step

    deltas_by_step: dict[int, dict[str, Any]] = {}
    step_order: list[int] = []
    max_step = last_step
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, line in enumerate(fh):
                s = line.strip()
                if not s or s[0] != "{":
                    continue
                try:
                    obj = json.loads(s)
                except Exception as _exc:
                    sys.stderr.write(f"[temporal_ticket_fsm] extract_new_user_deltas: {type(_exc).__name__}: {_exc}\n")
                    continue
                step = obj.get("step_index")
                if not isinstance(step, int):
                    step = obj.get("stepIndex")
                if not isinstance(step, int):
                    step = idx
                if step <= last_step:
                    continue
                t = str(obj.get("type") or obj.get("stepType") or "").upper()
                src = str(obj.get("source") or "").upper()
                if "USER_INPUT" not in t and src != "USER_EXPLICIT":
                    continue
                raw_txt = _strip_user_request_tags(_extract_user_input_text(obj))
                if not raw_txt:
                    continue
                if any(raw_txt.startswith(pref) for pref in _SYSTEM_INJECTED_USER_PREFIXES):
                    continue
                if step not in deltas_by_step:
                    step_order.append(step)
                deltas_by_step[step] = {"step": step, "text": raw_txt}
                if step > max_step:
                    max_step = step
    except Exception:
        return [], last_step

    deltas = [deltas_by_step[st] for st in step_order]
    return deltas, max_step


def list_tickets(
    conv_id: str,
    states: tuple[str, ...] | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    con = open_db(db_path)
    con.row_factory = sqlite3.Row
    try:
        if states:
            ph = ",".join("?" for _ in states)
            rows = con.execute(
                f"SELECT * FROM model_dispatch_tickets WHERE conv_id = ? AND state IN ({ph}) ORDER BY issued_at_step ASC",
                (conv_id, *states),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM model_dispatch_tickets WHERE conv_id = ? ORDER BY issued_at_step ASC",
                (conv_id,),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def get_ticket(ticket_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    con = open_db(db_path)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute(
            "SELECT * FROM model_dispatch_tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def mint_ticket_direct(
    *,
    conv_id: str,
    issued_at_step: int,
    verbatim_directive: str,
    target_model: str,
    target_effort: str = "high",
    requested_count: int = 1,
    task_signature: str = "",
    issued_epoch: int = 0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Atomically insert a cf2:-HMAC-sealed PENDING ticket row."""
    now = time.time()
    tid = f"mdt-{uuid.uuid4().hex[:12]}"
    row = {
        "ticket_id": tid,
        "conv_id": conv_id,
        "issued_at_step": int(issued_at_step),
        "issued_at_ts": now,
        "issued_epoch": int(issued_epoch),
        "verbatim_directive": verbatim_directive,
        "task_signature": task_signature or _extract_task_signature(verbatim_directive),
        "target_model": normalize_model_id(target_model),
        "target_effort": target_effort,
        "requested_count": int(requested_count),
        "remaining_count": int(requested_count),
        "state": "PENDING",
        "claimed_children": "[]",
        "closed_reason": None,
        "updated_at": now,
    }
    row["hmac_sig"] = sign_ticket_row(row)

    con = open_db(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            """
            INSERT INTO model_dispatch_tickets(
                ticket_id, conv_id, issued_at_step, issued_at_ts, issued_epoch,
                verbatim_directive, task_signature, target_model, target_effort,
                requested_count, remaining_count, state, claimed_children,
                closed_reason, hmac_sig, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["ticket_id"],
                row["conv_id"],
                row["issued_at_step"],
                row["issued_at_ts"],
                row["issued_epoch"],
                row["verbatim_directive"],
                row["task_signature"],
                row["target_model"],
                row["target_effort"],
                row["requested_count"],
                row["remaining_count"],
                row["state"],
                row["claimed_children"],
                row["closed_reason"],
                row["hmac_sig"],
                row["updated_at"],
            ),
        )
        con.commit()
    finally:
        con.close()
    return row


def _update_ticket_row(row: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    row["updated_at"] = time.time()
    row["hmac_sig"] = sign_ticket_row(row)
    con = open_db(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            """
            UPDATE model_dispatch_tickets
            SET state = ?, remaining_count = ?, claimed_children = ?,
                closed_reason = ?, hmac_sig = ?, updated_at = ?
            WHERE ticket_id = ?
            """,
            (
                row["state"],
                int(row["remaining_count"]),
                str(row["claimed_children"]),
                row["closed_reason"],
                row["hmac_sig"],
                row["updated_at"],
                row["ticket_id"],
            ),
        )
        con.commit()
    finally:
        con.close()
    return row


def _advance_ingest_cursor(conv_id: str, step: int, db_path: Path | None = None) -> None:
    con = open_db(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            """
            INSERT INTO ticket_ingest_cursor(conv_id, last_ingested_step, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(conv_id) DO UPDATE SET
              last_ingested_step = MAX(ticket_ingest_cursor.last_ingested_step, excluded.last_ingested_step),
              updated_at = excluded.updated_at
            """,
            (conv_id, int(step), time.time()),
        )
        con.commit()
    finally:
        con.close()


def _read_prior_user_turn_text(transcript_path: str | Path, before_step: int, max_chars: int = 360) -> str:
    """Return the most recent clean operator USER_INPUT text strictly prior to `before_step`."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.is_file():
        return ""
    prev_step = -1
    prev_txt = ""
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, raw in enumerate(fh):
                s = raw.strip()
                if not s or s[0] != "{":
                    continue
                try:
                    obj = json.loads(s)
                except Exception as _exc:
                    sys.stderr.write(f"[temporal_ticket_fsm] _read_prior_user_turn_text: {type(_exc).__name__}: {_exc}\n")
                    continue
                if not isinstance(obj, dict):
                    continue
                st_idx = obj.get("step_index")
                if not isinstance(st_idx, int):
                    st_idx = obj.get("stepIndex")
                if not isinstance(st_idx, int):
                    st_idx = idx
                if st_idx >= int(before_step):
                    continue
                t = str(obj.get("type") or obj.get("stepType") or "").upper()
                src = str(obj.get("source") or "").upper()
                if "USER_INPUT" not in t and src != "USER_EXPLICIT":
                    continue
                if src == "SYSTEM_SDK":
                    continue
                txt = _strip_user_request_tags(_extract_user_input_text(obj))
                if not txt:
                    continue
                if any(txt.startswith(pref) for pref in _SYSTEM_INJECTED_USER_PREFIXES):
                    continue
                if st_idx >= prev_step:
                    prev_step = st_idx
                    prev_txt = txt[:max_chars]
    except Exception as _exc:
        sys.stderr.write(f"[temporal_ticket_fsm] _read_prior_user_turn_text: {type(_exc).__name__}: {_exc}\n")
        return ""
    return prev_txt


def recover_stale_launching_tickets(
    conv_id: str,
    *,
    max_age_sec: float = 960.0,
    db_path: Path | None = None,
) -> int:
    """Roll back tickets stranded in `LAUNCHING` beyond `max_age_sec` (e.g. crash/SIGKILL) to `PENDING`."""
    if not conv_id:
        return 0
    cutoff = time.time() - max(1.0, float(max_age_sec))
    con = open_db(db_path)
    con.row_factory = sqlite3.Row
    recovered = 0
    try:
        con.execute("BEGIN IMMEDIATE")
        rows = con.execute(
            "SELECT * FROM model_dispatch_tickets WHERE conv_id = ? AND state = 'LAUNCHING' AND updated_at < ?",
            (conv_id, cutoff),
        ).fetchall()
        now = time.time()
        for r in rows:
            row = dict(r)
            if not verify_ticket_hmac(row):
                continue
            row["state"] = "PENDING"
            row["updated_at"] = now
            row["hmac_sig"] = sign_ticket_row(row)
            con.execute(
                "UPDATE model_dispatch_tickets SET state = ?, hmac_sig = ?, updated_at = ? WHERE ticket_id = ?",
                (row["state"], row["hmac_sig"], row["updated_at"], row["ticket_id"]),
            )
            recovered += 1
        con.commit()
    except Exception:
        try:
            con.rollback()
        except Exception as _exc:
            sys.stderr.write(f"[temporal_ticket_fsm] recover_stale_launching_tickets: {type(_exc).__name__}: {_exc}\n")
    finally:
        con.close()
    return recovered


def ingest_user_deltas(
    conv_id: str,
    transcript_path: str | Path,
    *,
    compaction_epoch: int = 0,
    db_path: Path | None = None,
    timeout_sec: float = 2.5,
    max_backlog: int = 8,
    max_wall_sec: float = 4.5,
) -> dict[str, Any]:
    """PreInvocation O(1) incremental delta ingest via live :8090 Q_MINT_MODEL_TICKET.

    - Processes EVERY newly arrived USER_INPUT step > last_ingested_step (never limit=1).
    - BUG-PARAGON-LONG-SESSION-LIVELOCK fix:
        1. Deduplicates edited same-step USER_INPUT rows.
        2. Fast-forwards ancient cold-start backlog (> max_backlog) to the active tail window
           so 10,000-step sessions never livelock inside PreInvocation's 8s hook timeout.
        3. Persists ticket_ingest_cursor monotonically AFTER EACH cleanly judged delta and
           honors max_wall_sec so partial progress is never lost on hook timeout.
    - Ordinary follow-ups (NO_OP) leave ALL PENDING tickets completely untouched.
    - On :8090 outage/503/timeout: returns status='PARAGON_JUDGE_DEGRADED' and preserves
      ALL existing PENDING tickets untouched without advancing the cursor past unjudged steps.
    """
    deltas, max_step = extract_new_user_deltas(conv_id, transcript_path, db_path=db_path)
    if not deltas:
        return {"status": "OK", "code": "NO_NEW_DELTAS", "events": [], "degraded": False}

    events: list[dict[str, Any]] = []
    if max_backlog > 0 and len(deltas) > max_backlog:
        skipped_to = deltas[-max_backlog - 1]["step"]
        _advance_ingest_cursor(conv_id, skipped_to, db_path=db_path)
        events.append({
            "step": skipped_to,
            "action": "FAST_FORWARD_ANCIENT_BACKLOG",
            "skipped_deltas": len(deltas) - max_backlog,
            "kept_tail": max_backlog,
        })
        deltas = deltas[-max_backlog:]

    tiers = load_model_tiers()
    degraded = False
    last_clean_step = -1
    started = time.monotonic()

    for delta in deltas:
        if max_wall_sec > 0 and (time.monotonic() - started) >= max_wall_sec:
            degraded = True
            events.append({
                "step": delta["step"],
                "action": "DEGRADED_WALL_CLOCK_CAP",
                "code": "PARAGON_JUDGE_DEGRADED",
                "detail": f"Reached max_wall_sec={max_wall_sec}s; cursor saved at step={last_clean_step}",
            })
            break
        # NEW-05 + C1-STALE-RECOVERY: Recover stale LAUNCHING zombies, then load PENDING + CLAIMED!
        recover_stale_launching_tickets(conv_id, db_path=db_path)
        open_tickets = list_tickets(conv_id, states=("PENDING", "CLAIMED"), db_path=db_path)
        open_summary = (
            "\n".join(
                f"- {t['ticket_id']}: target={t['target_model']} count={t['remaining_count']} sig={t['task_signature'][:140]}"
                for t in open_tickets
            )
            if open_tickets
            else "(none)"
        )
        state_text = f"[NEW_USER_INPUT]\n{delta['text'][:2400]}\n\n[OPEN_PENDING_TICKETS]\n{open_summary}"
        answers, batch_status = systemone_batch(
            state_text=state_text,
            questions={"Q_MINT": q_mint_model_ticket()},
            timeout_sec=timeout_sec,
            use_cache=False,
            require_armed_for_act=False,
        )
        ans = answers.get("Q_MINT")
        if batch_status != "OK" or not ans or ans.status != "OK":
            degraded = True
            events.append({
                "step": delta["step"],
                "action": "DEGRADED_PRESERVE_PENDING",
                "code": "PARAGON_JUDGE_DEGRADED",
                "detail": f"System One :8090 returned {batch_status}",
            })
            break

        p_mint = extract_choice_prob_for(ans, "A_MINT_MODEL_OVERRIDE")
        p_revoke = extract_choice_prob_for(ans, "B_REVOKE_OVERRIDE")
        mint_t = _calibrated_threshold("Q_MINT_MODEL_TICKET", MINT_THRESHOLD)

        if ans.choice == "A_MINT_MODEL_OVERRIDE" and p_mint >= mint_t:
            model, effort, req_count = parse_model_and_effort_from_directive(delta["text"], tiers=tiers)
            low_delta = (delta["text"] or "").lower()
            norm_delta = re.sub(r"_+", " ", low_delta)
            _flash_fam = str((tiers.get("flash") or {}).get("family") or "").lower().strip()
            explicit_exact_flash = bool(
                (_flash_fam and re.search(rf"\b{re.escape(_flash_fam)}-(?:low|medium|high|xhigh)\b", low_delta))
                or (
                    _flash_fam
                    and _flash_fam.split("-")[-1] in norm_delta
                    and effort in ("low", "medium", "xhigh")
                )
            )
            if classify_model_tier(model, tiers) == "flash" and effort != "xhigh" and not explicit_exact_flash:
                # Generic default flash tier ("Model='flash'" / "quick flash subagent") is natively
                # served by invoke_subagent(Model='flash') — never mint a non-default override ticket.
                events.append({
                    "step": delta["step"],
                    "action": "NO_OP_DEFAULT_FLASH",
                    "target_model": model,
                    "prob": p_mint,
                })
            else:
                prior_ctx = _read_prior_user_turn_text(transcript_path, int(delta["step"]))
                row = mint_ticket_direct(
                    conv_id=conv_id,
                    issued_at_step=delta["step"],
                    verbatim_directive=delta["text"],
                    target_model=model,
                    target_effort=effort,
                    requested_count=req_count,
                    task_signature=_extract_task_signature(delta["text"], prior_context=prior_ctx),
                    issued_epoch=compaction_epoch,
                    db_path=db_path,
                )
                events.append({
                    "step": delta["step"],
                    "action": "MINT",
                    "ticket_id": row["ticket_id"],
                    "target_model": row["target_model"],
                    "target_effort": row["target_effort"],
                    "requested_count": row["requested_count"],
                    "prob": p_mint,
                })
        elif ans.choice == "B_REVOKE_OVERRIDE" and p_revoke >= mint_t:
            revoked_ids: list[str] = []
            for t in open_tickets:
                if not verify_ticket_hmac(t):
                    continue
                t["state"] = "REVOKED"
                t["closed_reason"] = "operator_revoked"
                _update_ticket_row(t, db_path=db_path)
                revoked_ids.append(t["ticket_id"])
            events.append({
                "step": delta["step"],
                "action": "REVOKE",
                "revoked_tickets": revoked_ids,
                "prob": p_revoke,
            })
        else:
            events.append({
                "step": delta["step"],
                "action": "NO_OP",
                "choice": ans.choice,
                "prob": ans.prob,
            })
        last_clean_step = delta["step"]
        # Persist progress immediately after EVERY cleanly judged delta so hook timeouts never livelock!
        _advance_ingest_cursor(conv_id, last_clean_step, db_path=db_path)

    return {
        "status": "PARAGON_JUDGE_DEGRADED" if degraded else "OK",
        "code": "PARAGON_JUDGE_DEGRADED" if degraded else "DELTAS_INGESTED",
        "degraded": degraded,
        "events": events,
    }


def match_and_route_subagent(
    conv_id: str,
    transcript_path: str | Path,
    role: str,
    prompt: str,
    requested_model: str = "",
    *,
    db_path: Path | None = None,
    timeout_sec: float = 4.5,
) -> dict[str, Any]:
    """PreToolUse causal matcher enforcing 3-tier model law + HMAC + real PLANNER_RESPONSE.model check."""
    tiers = load_model_tiers()

    # 0. Permanent operator ban: NEVER allow flash_lite or any pre-Gemini-4 model (minimum: Hydrogen)
    if is_banned_legacy_model(requested_model):
        return {
            "action": "deny",
            "code": "BANNED_LEGACY_MODEL_USE_HYDROGEN",
            "tier": "banned_legacy",
            "target_model": tiers["flash"]["model"],
            "target_effort": tiers["flash"]["default_effort"],
            "remedy": (
                f"Permanently banned pre-Gemini-4 / lite model '{requested_model}'. "
                "NEVER use flash_lite or Gemini 1.x/2.x/3.x models for any reason. "
                f"Use the active light-tier model (Model='flash' or {tiers['flash']['model']}) instead."
            ),
        }

    # 1. Hard 3-tier check: heavy tier (Carbon) is NEVER permitted as a subagent!
    if is_heavy_tier_model(requested_model, tiers):
        return {
            "action": "deny_route_hydra_primary",
            "code": "HEAVY_TIER_SUBAGENT_BLOCKED_USE_HYDRA_PRIMARY",
            "tier": "heavy",
            "target_model": tiers["heavy"]["model"],
            "target_effort": tiers["heavy"]["default_effort"],
            "route": "hydra_primary_session_spawn",
            "remedy": (
                f"Heavy tier ({tiers['heavy']['model']}) NEVER runs as a subagent. "
                "Route via hydra_primary_session_spawn (new named primary session with auto-hydrated handover + pinned goal)."
            ),
        }

    # 1a. Explicit non-inherit flash/Hydrogen request MUST NEVER be hijacked by stale neon/medium tickets
    # or rejected with `PARENT_MODEL_MISMATCH: Refusing silent inherit`!
    req_clean = (requested_model or "").strip()
    req_low = req_clean.lower()
    if req_clean and req_low != "inherit":
        req_tier = classify_model_tier(normalize_model_id(req_clean), tiers)
        if req_low in ("flash", "hydrogen") or req_tier == "flash":
            return {
                "action": "pin_default",
                "model": tiers["flash"]["subagent_enum"] or "flash",
                "target_model": tiers["flash"]["model"],
                "target_effort": tiers["flash"]["default_effort"],
                "code": "EXPLICIT_FLASH_HONORED",
            }

    # 1b. BUG-PARAGON-LONG-SESSION-LIVELOCK: Just-in-time bounded tail catch-up if PreInvocation missed any latest user turn!
    if transcript_path and Path(transcript_path).is_file():
        pending_deltas, _ = extract_new_user_deltas(conv_id, transcript_path, db_path=db_path)
        if pending_deltas:
            jit_res = ingest_user_deltas(
                conv_id,
                transcript_path,
                db_path=db_path,
                timeout_sec=min(timeout_sec, 2.0),
                max_backlog=4,
                max_wall_sec=2.0,
            )
            if jit_res.get("degraded") and (requested_model or "").strip().lower() == "inherit":
                parent_now = normalize_model_id(read_latest_planner_model(transcript_path))
                if parent_now and not is_heavy_tier_model(parent_now, tiers):
                    return {
                        "action": "deny",
                        "code": "PARAGON_JUDGE_DEGRADED_REFUSING_SILENT_DOWNGRADE",
                        "parent_model": parent_now,
                        "remedy": (
                            "System One :8090 degraded during causal ticket catch-up; refusing to silently downgrade "
                            f"explicit Model='inherit' (parent={parent_now}) to Hydrogen. Retry once :8090 responds or pass Model='flash' explicitly."
                        ),
                    }

    # 2. Recover any stale LAUNCHING zombies, then load open PENDING + CLAIMED tickets (CAT-A-03)
    recover_stale_launching_tickets(conv_id, db_path=db_path)
    open_tickets = [
        t for t in list_tickets(conv_id, states=("PENDING", "CLAIMED"), db_path=db_path)
        if int(t.get("remaining_count") or 0) > 0
    ]
    for t in open_tickets:
        if not verify_ticket_hmac(t):
            return {
                "action": "deny",
                "code": "TICKET_TAMPERED",
                "ticket_id": t["ticket_id"],
                "remedy": f"Refused dispatch: cf2: HMAC mismatch detected on ticket {t['ticket_id']}.",
            }

    # 3. NO_TICKET_OBSERVE (0 open tickets -> instant default flash pin, 0 GPU!)
    if not open_tickets:
        return {
            "action": "pin_default",
            "model": tiers["flash"]["subagent_enum"] or "flash",
            "target_model": tiers["flash"]["model"],
            "target_effort": tiers["flash"]["default_effort"],
            "code": "NO_TICKET_OBSERVE",
        }

    # 4. Prioritized batched :8090 Q_MATCH_DISPATCH_TICKET:
    #    Evaluate newest <=3 open tickets FIRST (preventing 6 stale multi-day tickets from diluting
    #    or timing out :8090 under contention), retrying once on transient :8090 contention, then
    #    falling back to up to 3 older open tickets only if none of the newest 3 matched!
    stop_toks = {"the", "and", "for", "with", "this", "that", "from", "run", "use", "using", "worker", "subagent", "model", "neon", "carbon", "hydrogen", "xhigh", "high", "medium", "flash", "now", "later", "also", "prepare", "second", "override", "dispatch"}
    cand_toks = {w for w in re.findall(r"[a-z0-9]{3,}", f"{role} {prompt}".lower()) if w not in stop_toks}
    match_t = _calibrated_threshold("Q_MATCH_DISPATCH_TICKET", MATCH_THRESHOLD)

    all_recent = list(reversed(open_tickets[-6:]))
    ticket_waves = [all_recent[:3]]
    if len(all_recent) > 3:
        ticket_waves.append(all_recent[3:6])

    def _eval_ticket_wave(wave: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float, str]:
        if len(wave) == 1:
            t0 = wave[0]
            s_text = (
                f"[CANDIDATE_SUBAGENT_DISPATCH]\nRole: {role}\nPrompt: {(prompt or '')[:1600]}\n\n"
                f"[PENDING_TICKET]\nticket_id={t0['ticket_id']}\ntarget_model={t0['target_model']}\n"
                f"task_signature={t0['task_signature']}"
            )
            qs: dict[str, dict[str, Any]] = {"Q_MATCH_1": q_match_dispatch_ticket()}
        else:
            s_blocks = [
                f"[CANDIDATE_SUBAGENT_DISPATCH]\nRole: {role}\nPrompt: {(prompt or '')[:1600]}\nRequestedModel: {requested_model}\n"
            ]
            qs = {}
            for idx, t in enumerate(wave, start=1):
                qid = f"Q_MATCH_{idx}"
                q_item = json.loads(json.dumps(q_match_dispatch_ticket()))
                q_item["instructions"] = (
                    f"Evaluate ONLY [PENDING_TICKET_{idx} | id={t['ticket_id']}] and IGNORE all other ticket blocks! "
                    f"Does [CANDIDATE_SUBAGENT_DISPATCH] specifically perform the exact task described in "
                    f"[PENDING_TICKET_{idx}]'s task_signature ({t['task_signature'][:260]!r}), NOT a different ticket's task?"
                )
                qs[qid] = q_item
                s_blocks.append(
                    f"[PENDING_TICKET_{idx} | id={t['ticket_id']}]\n"
                    f"target_model={t['target_model']} effort={t['target_effort']}\n"
                    f"task_signature={t['task_signature']}"
                )
            s_text = "\n\n".join(s_blocks)

        ans_w, st_w = systemone_batch(
            state_text=s_text,
            questions=qs,
            timeout_sec=timeout_sec,
            use_cache=False,
            require_armed_for_act=False,
        )
        # Single fast retry on transient :8090 contention (e.g. concurrent container run) when timeout >= 1.5s
        if st_w != "OK" and float(timeout_sec) >= 1.5:
            ans_w, st_w = systemone_batch(
                state_text=s_text,
                questions=qs,
                timeout_sec=max(float(timeout_sec), 3.5),
                use_cache=False,
                require_armed_for_act=False,
            )
        if st_w != "OK":
            return None, -1.0, st_w

        cands: list[tuple[float, int, dict[str, Any]]] = []
        for idx, t in enumerate(wave, start=1):
            ans = ans_w.get(f"Q_MATCH_{idx}")
            if ans and ans.status == "OK":
                p_match = extract_choice_prob_for(ans, "A_MATCHES_TICKET")
                if p_match >= match_t:
                    sig_toks = {w for w in re.findall(r"[a-z0-9]{3,}", str(t.get("task_signature") or "").lower()) if w not in stop_toks}
                    overlap = len(cand_toks & sig_toks)
                    cands.append((p_match, overlap, t))
        if not cands:
            return None, -1.0, "OK"
        top_p = max(c[0] for c in cands)
        near_top = [c for c in cands if (top_p - c[0]) <= 0.08]
        near_top.sort(key=lambda c: (c[1], c[0]), reverse=True)
        return near_top[0][2], near_top[0][0], "OK"

    best_ticket: dict[str, Any] | None = None
    best_prob = -1.0
    batch_status = "OK"
    for wave in ticket_waves:
        bt, bp, st_w = _eval_ticket_wave(wave)
        batch_status = st_w
        if st_w != "OK":
            break
        if bt is not None:
            best_ticket = bt
            best_prob = bp
            break

    if batch_status != "OK":
        if (requested_model or "").strip().lower() == "inherit":
            parent_now = normalize_model_id(read_latest_planner_model(transcript_path))
            if parent_now and not is_heavy_tier_model(parent_now, tiers):
                return {
                    "action": "deny",
                    "code": "PARAGON_JUDGE_DEGRADED_REFUSING_SILENT_DOWNGRADE",
                    "parent_model": parent_now,
                    "remedy": (
                        f"System One :8090 unavailable ({batch_status}); PENDING tickets preserved untouched. "
                        f"Refusing silent Hydrogen downgrade for explicit Model='inherit' (parent={parent_now})."
                    ),
                }
        return {
            "action": "pin_default",
            "model": tiers["flash"]["subagent_enum"] or "flash",
            "code": "PARAGON_JUDGE_DEGRADED",
            "detail": f"System One :8090 unavailable ({batch_status}); PENDING tickets preserved untouched",
        }

    if best_ticket is None:
        return {
            "action": "pin_default",
            "model": tiers["flash"]["subagent_enum"] or "flash",
            "target_model": tiers["flash"]["model"],
            "target_effort": tiers["flash"]["default_effort"],
            "code": "TICKET_UNMATCHED_PIN_ENFORCED",
        }

    # 5. Matched ticket targeting heavy tier -> block subagent & route to Hydra Primary Session Spawn!
    if is_heavy_tier_model(best_ticket["target_model"], tiers):
        return {
            "action": "deny_route_hydra_primary",
            "code": "HEAVY_TIER_SUBAGENT_BLOCKED_USE_HYDRA_PRIMARY",
            "ticket_id": best_ticket["ticket_id"],
            "tier": "heavy",
            "target_model": best_ticket["target_model"],
            "target_effort": best_ticket["target_effort"],
            "route": "hydra_primary_session_spawn",
            "match_prob": best_prob,
            "remedy": (
                f"Ticket {best_ticket['ticket_id']} targets heavy tier ({best_ticket['target_model']}), "
                "which NEVER runs as a subagent. Launch via hydra_primary_session_spawn instead."
            ),
        }

    # 6. Ground-truth parent active model check from transcript.jsonl PLANNER_RESPONSE.model
    parent_model = normalize_model_id(read_latest_planner_model(transcript_path))
    target_model = normalize_model_id(best_ticket["target_model"])

    # Native default flash tier (non-xhigh) is served directly by invoke_subagent(Model='flash')
    # without inheriting the parent model — never fail with PARENT_MODEL_MISMATCH!
    if classify_model_tier(target_model, tiers) == "flash" and str(best_ticket.get("target_effort") or "") != "xhigh":
        finalize_ticket_launch(best_ticket["ticket_id"], "native-flash", True, db_path=db_path)
        return {
            "action": "pin_default",
            "model": tiers["flash"]["subagent_enum"] or "flash",
            "ticket_id": best_ticket["ticket_id"],
            "parent_model": parent_model,
            "target_model": target_model,
            "target_effort": best_ticket["target_effort"],
            "match_prob": best_prob,
            "code": "TICKET_MATCHED_NATIVE_FLASH_PIN",
        }

    # Transition PENDING -> CLAIMED (re-sealed cf2: HMAC)
    if best_ticket["state"] != "CLAIMED":
        best_ticket["state"] = "CLAIMED"
        _update_ticket_row(best_ticket, db_path=db_path)

    if parent_model and parent_model == target_model:
        # CAT-A-03: Settle immediately on allow_inherit so ticket is never stranded in CLAIMED!
        finalize_ticket_launch(best_ticket["ticket_id"], f"inherit-{int(time.time())}", True, db_path=db_path)
        return {
            "action": "allow_inherit",
            "ticket_id": best_ticket["ticket_id"],
            "parent_model": parent_model,
            "target_model": target_model,
            "target_effort": best_ticket["target_effort"],
            "match_prob": best_prob,
            "code": "TICKET_MATCHED_INHERIT_SAFE",
        }

    return {
        "action": "deny_use_exact_launcher",
        "ticket_id": best_ticket["ticket_id"],
        "parent_model": parent_model or "unknown",
        "target_model": target_model,
        "target_effort": best_ticket["target_effort"],
        "match_prob": best_prob,
        "code": "PARENT_MODEL_MISMATCH",
        "remedy": (
            f"Parent active model ({parent_model or 'unknown'}) != authorized target ({target_model}). "
            f"Refusing silent inherit; invoke exact_model_worker_spawn(ticket_id={best_ticket['ticket_id']!r}, async_launch=True) "
            "for non-blocking parallel execution (or async_launch=False to wait synchronously)."
        ),
    }


def try_lock_claimed_ticket(
    ticket_id: str,
    *,
    allowed_states: tuple[str, ...] = ("CLAIMED",),
    db_path: Path | None = None,
) -> tuple[bool, dict[str, Any] | None]:
    """CAT-A-02: Atomic SQLite CAS transitioning CLAIMED/PENDING -> LAUNCHING to prevent concurrent double-spawn."""
    con = open_db(db_path)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN IMMEDIATE")
        row_t = con.execute(
            "SELECT * FROM model_dispatch_tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        if not row_t:
            con.rollback()
            return False, None
        row = dict(row_t)
        if not verify_ticket_hmac(row):
            con.rollback()
            return False, row
        if row["state"] not in allowed_states or int(row.get("remaining_count") or 0) <= 0:
            con.rollback()
            return False, row
        row["state"] = "LAUNCHING"
        row["updated_at"] = time.time()
        row["hmac_sig"] = sign_ticket_row(row)
        con.execute(
            "UPDATE model_dispatch_tickets SET state = ?, hmac_sig = ?, updated_at = ? WHERE ticket_id = ?",
            (row["state"], row["hmac_sig"], row["updated_at"], ticket_id),
        )
        con.commit()
        return True, row
    except Exception:
        try:
            con.rollback()
        except Exception as _exc:
            sys.stderr.write(f"[temporal_ticket_fsm] try_lock_claimed_ticket: {type(_exc).__name__}: {_exc}\n")
        return False, None
    finally:
        con.close()


def finalize_ticket_launch(
    ticket_id: str,
    child_conv_id: str,
    spawn_ok: bool,
    *,
    expire_on_error: bool = False,
    error_reason: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """JG-17 monotonic settlement with safe CLAIMED -> PENDING rollback or auto-EXPIRED on fatal AcpRpcError."""
    row = get_ticket(ticket_id, db_path=db_path)
    if not row:
        return {"ok": False, "code": "TICKET_NOT_FOUND", "state": ""}
    if not verify_ticket_hmac(row):
        return {"ok": False, "code": "TICKET_TAMPERED", "state": row["state"]}
    if row["state"] not in ("PENDING", "CLAIMED", "LAUNCHING"):
        return {"ok": False, "code": "TICKET_ALREADY_CLOSED", "state": row["state"]}

    if not spawn_ok:
        if expire_on_error:
            reason_clean = (error_reason or "spawn_error").strip().replace("\n", " ")[:140]
            row["state"] = "EXPIRED"
            row["closed_reason"] = f"spawn_error_auto_expired:{reason_clean}"
            _update_ticket_row(row, db_path=db_path)
            return {
                "ok": True,
                "code": "TICKET_EXPIRED_ON_ERROR",
                "state": row["state"],
                "closed_reason": row["closed_reason"],
                "remaining_count": int(row["remaining_count"]),
            }
        # JG-17 Rollback: NEVER burn operator's ticket on transient launch error!
        row["state"] = "PENDING"
        _update_ticket_row(row, db_path=db_path)
        return {
            "ok": True,
            "code": "TICKET_ROLLBACK_PENDING",
            "state": row["state"],
            "remaining_count": int(row["remaining_count"]),
        }

    try:
        children = json.loads(row.get("claimed_children") or "[]")
        if not isinstance(children, list):
            children = []
    except Exception:
        children = []
    if child_conv_id and child_conv_id not in children:
        children.append(child_conv_id)
    row["claimed_children"] = json.dumps(children)

    req_cnt = int(row["requested_count"])
    rem_cnt = int(row["remaining_count"])
    if req_cnt != -1:
        rem_cnt = max(0, rem_cnt - 1)
        row["remaining_count"] = rem_cnt
        if rem_cnt == 0:
            row["state"] = "CONSUMED"
            row["closed_reason"] = "dispatched_and_consumed"
        else:
            row["state"] = "PENDING"
    else:
        # Unbounded ticket stays PENDING for remaining tasks matching task_signature
        row["state"] = "PENDING"

    _update_ticket_row(row, db_path=db_path)
    return {
        "ok": True,
        "code": "TICKET_CONSUMED" if row["state"] == "CONSUMED" else "TICKET_REMAINING_PENDING",
        "state": row["state"],
        "remaining_count": int(row["remaining_count"]),
        "claimed_children": children,
    }


def gc_stale_tickets_on_compaction(
    conv_id: str,
    compaction_epoch: int,
    active_context_md: str,
    *,
    db_path: Path | None = None,
    timeout_sec: float = 2.5,
) -> dict[str, Any]:
    """Causal compaction-boundary expiry ONLY (ZERO fixed wall-clock TTL!).

    For PENDING tickets >= 2 compactions old, queries :8090 Q_TICKET_TOPIC_CLOSED.
    Transitions PENDING -> EXPIRED ONLY if CLOSED with p >= 0.80.
    """
    # NEW-05 + C1-STALE-RECOVERY: Recover stale LAUNCHING zombies & include un-spawned CLAIMED tickets!
    recover_stale_launching_tickets(conv_id, db_path=db_path)
    open_tickets = [
        t
        for t in list_tickets(conv_id, states=("PENDING", "CLAIMED"), db_path=db_path)
        if t["state"] == "PENDING" or (t.get("claimed_children") in ("", "[]", None))
    ]
    expired: list[str] = []
    kept: list[str] = []
    degraded = False

    for t in open_tickets:
        if not verify_ticket_hmac(t):
            continue
        age_epochs = int(compaction_epoch) - int(t.get("issued_epoch", 0))
        if age_epochs < 2:
            kept.append(t["ticket_id"])
            continue

        state_text = (
            f"[PENDING_TICKET]\nticket_id={t['ticket_id']}\ntarget_model={t['target_model']}\n"
            f"task_signature={t['task_signature']}\nverbatim_directive={t['verbatim_directive'][:600]}\n\n"
            f"[CURRENT_SESSION_CHECKPOINT]\n{(active_context_md or '')[:3500]}"
        )
        answers, batch_status = systemone_batch(
            state_text=state_text,
            questions={"Q_CLOSED": q_ticket_topic_closed()},
            timeout_sec=timeout_sec,
            use_cache=False,
            require_armed_for_act=False,
        )
        ans = answers.get("Q_CLOSED")
        if batch_status != "OK" or not ans or ans.status != "OK":
            degraded = True
            kept.append(t["ticket_id"])
            continue

        p_closed = extract_choice_prob_for(ans, "A_TOPIC_CLOSED")
        closed_t = _calibrated_threshold("Q_TICKET_TOPIC_CLOSED", TOPIC_CLOSED_THRESHOLD)
        if p_closed >= closed_t:
            t["state"] = "EXPIRED"
            t["closed_reason"] = f"topic_closed_epoch_{compaction_epoch}_p_{p_closed:.2f}"
            _update_ticket_row(t, db_path=db_path)
            expired.append(t["ticket_id"])
        else:
            kept.append(t["ticket_id"])

    return {
        "expired_count": len(expired),
        "expired_ids": expired,
        "kept_ids": kept,
        "degraded": degraded,
    }


def expire_ticket(
    ticket_id: str,
    reason: str = "operator_expired",
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Sanctioned HMAC-sealed expiry for stale PENDING/CLAIMED/LAUNCHING dispatch tickets."""
    tid = (ticket_id or "").strip()
    row = get_ticket(tid, db_path=db_path)
    if not row:
        return {"ok": False, "code": "TICKET_NOT_FOUND", "ticket_id": tid}
    if not verify_ticket_hmac(row):
        return {"ok": False, "code": "TICKET_TAMPERED", "ticket_id": tid}
    prev_state = str(row["state"])
    if prev_state in ("CONSUMED", "EXPIRED", "REVOKED"):
        return {
            "ok": True,
            "code": "TICKET_ALREADY_CLOSED",
            "ticket_id": tid,
            "previous_state": prev_state,
            "state": prev_state,
            "closed_reason": row.get("closed_reason") or "",
        }
    row["state"] = "EXPIRED"
    row["closed_reason"] = (reason or "operator_expired").strip()[:160]
    _update_ticket_row(row, db_path=db_path)
    return {
        "ok": True,
        "code": "TICKET_EXPIRED",
        "ticket_id": tid,
        "previous_state": prev_state,
        "state": "EXPIRED",
        "closed_reason": row["closed_reason"],
    }

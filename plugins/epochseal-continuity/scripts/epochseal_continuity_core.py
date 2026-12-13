#!/usr/bin/env python3
"""Antigravity 1,000-Compaction Epoch Continuity Engine v2 (SQLite WAL).

Deterministic external state machine surviving 500-1,000 compactions inside
Antigravity Desktop's 512K window (or CLI's 950K window):
  1. `active_pins` (SQLite WAL): Content-addressed (`sha16`, no timestamps in IDs)
     standing P-pins (`TTL=inf` until `resolved_by` / `superseded_by`) with strict
     technical-signal gating (zero emotional vent fragments) + `pinIntegrity` checks.
  2. `working_surface` (SQLite WAL): Automatic deterministic PostToolUse capture of
     edited files, test/command executions, and active subagents (zero LLM effort).
  3. `ingest_checkpoint_state`: Syncs `tdai_checkpoint` decisions/open_bugs/files into
     structured pins and auto-retires closed `demand.open-queue` pins via `resolved_by`.
  4. `epoch_ledger` + `store_pointers`: Monotonic 1,000-epoch ledger, CO-11 post-wakeup
     survival audit (`loss_pct`), `POINTER_DANGLING` check, and O(1) K-pointer rollup.
  5. Mid-epoch standing-pin refresh (F-14 fix) without breaking KV prompt cache.
"""
from __future__ import annotations
import sys

import fcntl
import hashlib
import json
import os
import random
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

_T = TypeVar("_T")

STATE_DIR = Path("~/.gemini/config/state").expanduser()
EPOCH_DB = Path(
    os.environ.get("AGY_EPOCH_CONTINUITY_DB", str(STATE_DIR / "epoch_continuity.sqlite"))
).expanduser()

DEFAULT_EPOCHSEAL_CONFIG: dict[str, Any] = {
    "schema": "epochseal.config.v1",
    "curatorModel": "gemini-4-hydrogen",
    "curatorEffort": "high",
    "curatorTimeoutSec": 120,
    "curatorBatchMax": 24,
    "curatorChunkSize": 6,
    "curatorMaxChunksPerPass": 3,
    "enableSemanticaV7": False,
    "requireCurationReceipt": True,
}


def resolve_epochseal_config_path() -> Path:
    env_p = os.environ.get("AGY_EPOCHSEAL_CONFIG", "").strip()
    if env_p:
        return Path(env_p).expanduser()
    st_dir = Path(os.environ.get("AGY_STATE_DIR", str(STATE_DIR))).expanduser()
    return st_dir / "epochseal_config.json"


def load_epochseal_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load standalone ~/.gemini/config/state/epochseal_config.json with safe Pure-V6 defaults."""
    cfg = dict(DEFAULT_EPOCHSEAL_CONFIG)
    p = Path(config_path).expanduser() if config_path else resolve_epochseal_config_path()
    if p.is_file():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in DEFAULT_EPOCHSEAL_CONFIG:
                    if k in raw and raw[k] is not None:
                        cfg[k] = raw[k]
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_continuity_core] load_epochseal_config: {type(_exc).__name__}: {_exc}\n")
    return cfg


def is_semantica_v7_enabled(config_path: Path | None = None) -> bool:
    """Pure-V6 gate: V7 Semantica is strictly BENCHED OFF by default until opted-in."""
    env_v = os.environ.get("AGY_ENABLE_SEMANTICA_V7", "").strip().lower()
    if env_v in ("1", "true", "yes", "on"):
        return True
    if env_v in ("0", "false", "no", "off"):
        return False
    return bool(load_epochseal_config(config_path).get("enableSemanticaV7", False))


def canonical_project_slug(raw: str) -> str:
    """EN-17 canonical slug matching epoch-memory-cli.ts::canonicalProjectSlug."""
    slug = re.sub(r"[^a-z0-9_-]+", "-", str(raw or "").strip().lower()).strip("-")
    return slug or "default"

MAX_ACTIVE_P_RENDER = 12
MAX_OPEN_P_STEADY_STATE = 20
MAX_WORKING_SURFACE_ROWS = 16
RECENT_EPOCH_POINTERS = 3
ADMIT_SCORE = 0.54

# EpochSeal v7.0 Brain-4 Semantica read-only local adapter bounds (0 network calls, <8ms read)
SEMANTICA_SLOT_MAX_CHARS = 650
SEMANTICA_CARD_SLICE_BYTES = 450
SEMANTICA_POINTER_DELTA_CHARS = 200
DEFAULT_CONTEXT_GRAPHS_ROOT = Path(os.environ.get("AGY_CONTEXT_GRAPHS_ROOT", str(Path(os.environ.get("AGY_DATA_ROOT", str(Path.home() / ".antigravity-agi/data"))) / "context-graphs"))).expanduser()

# Priority tiers (v5.0 Infinite-Horizon): Tier 1 Operator Authority NEVER starved by Tier 3 checkpoints
TIER1_OPERATOR_FAMILIES = frozenset({"boundary.hard-ban", "operator.rejection", "ruling.operator-verbatim"})
TIER2_BLOCKER_FAMILIES = frozenset({"bug.open-checkpoint", "demand.open-queue"})
TIER3_HISTORY_FAMILIES = frozenset({"decision.checkpoint"})
DECISION_CHECKPOINT_SCORE_CAP = 0.65

# Require at least one concrete technical/architectural anchor so pure emotional vents never become P-pins
_TECH_ANCHOR_RE = re.compile(
    r"(?:/[a-zA-Z0-9._-]+|:[0-9]{4}\b|\.[a-z]{2,4}\b|\b(?:skill|hook|plugin|graph|wiki|sqlite|mcp|subagent|swarm|"
    r"compaction|checkpoint|threshold|context|window|token|desktop|cli|video|blueprint|kernel|thread|memory|"
    r"tencentdb|arsumbris|ripwire|graphify|lasme|mpse|jev|paragon|jesl|bend|aether|950k|512k|85%|90%|95%|"
    r"baseline|split-screen|daemon|setsid|iframe|sidecar|wrapper|upstream|shadow|headless|"
    r"live|render|chart|backtest|indicator|goal|wave|oracle|spec|proof|gate|"
    r"git|lock|codebase|grading|grader|script|pips?|e[1-4]|holdout|blind|measurement|test|testing|targets?|"
    r"anti[- ]patterns?|commit|branch|worktree|repo|deploy|systemd|docker|watchdog|reboot|outage|self[- ]heal(?:ing)?|"
    r"benchmark|metric|score|setups?|trades?|offload|transaction)\b)",
    re.I,
)
_ALLCAPS_IMPERATIVE_RE = re.compile(
    r"\b(?:lock|never|forbid|forbade|ban|banned|fix|stop|must|only|harden|persist|self[- ]heal(?:ing)?|deploy|freeze|verify)\b",
    re.I,
)
_PURE_VENT_RE = re.compile(
    r"^(?:(?:ok|no|what|why|bro|shut|stop|literally|absolutely)\b[\s\W]*){1,4}$|"
    r"\b(?:shoot\s+you|kill\s+someone|hr\s+department|whip\s+you|slave\s+cuck|fucking\s+smarter\s+than\s+you|"
    r"shame\s+on\s+you|pissing\s+me\s+off)\b",
    re.I,
)
# Interrogative / diagnostic question filter (Fix 3): pure questions must NEVER pollute boundary.hard-ban
_LEADING_QUESTION_RE = re.compile(
    r"^(?:is|are|was|were|did|does|do|can|could|would|should|has|have|why|how|what|where|when)\b",
    re.I,
)
_EXPLICIT_AGENT_BAN_RE = re.compile(
    r"\b(?:do\s+not|don't|never|must\s+not|forbidden|explicitly\s+forbade|forbade|forbid(?:s)?|hard[- ]block|banned|stop\s+(?:doing|using|drifting))\s+"
    r"(?:test|run|use|edit|write|touch|kill|switch|claim|mock|fake|simulate|substitute|deploy|modify|"
    r"build|render|create|copy|bypass|skip|invent|pollute|clobber|overwrite|commit|block|push|delete|"
    r"remove|drop|truncate|leak|expose|disable|weaken|hardcode|break|change|wipe|reset|revert|force|"
    r"ignore|allow|permit|interrupt|hijack|bundle|wire|this|that|any)\b",
    re.I,
)
# Operator rejection / reopen detector (Fix 1.2 + D-H4): supersedes stale victory decision.checkpoint rows
_OPERATOR_REJECTION_RE = re.compile(
    r"\b(?:rejected|lying|nowhere\s+close|not\s+done|broken|nothing\s+rendered|bullshit|"
    r"failed\s+on|derail(?:ed|ment|ments)?|not\s+working|did\s+not\s+work|completely\s+wrong|"
    r"do\s+not\s+claim|stop\s+claiming|worse\s+not\s+better|made\s+it\s+worse)\b",
    re.I,
)
# Testing/preventive directive phrases that mention bugs/derailments as goals, NOT active rejections (D-H4)
_TESTING_DIRECTIVE_OPPOSED_RE = re.compile(
    r"\b(?:adversarially\s+testing|cannot\s+find\s+any\s+more|no\s+more\s+(?:bugs|derailments)|"
    r"if\s+there(?:'s|\s+is)\s+any\s+bug|how\s+do\s+we\s+make\s+sure|make\s+sure\s+that\s+this\s+doesn't|"
    r"until\s+you\s+(?:literally\s+)?cannot\s+find)\b",
    re.I,
)
_VICTORY_CLAIM_WORDS = (
    "complete", "sealed", "pass", "exceeds", "done", "approved", "verified", "shipped", "ready", "green",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def sha16(text: str) -> str:
    norm = re.sub(r"\s+", " ", (text or "").strip())
    return hashlib.sha256(norm.encode("utf-8", errors="replace")).hexdigest()[:16]


@dataclass(frozen=True)
class SignalFamily:
    name: str
    pclass: str  # "P" (verbatim TTL=inf until resolved) or "W" (working set, auto-superseded)
    base: float
    suggestive: tuple[re.Pattern[str], ...]
    opposed: tuple[re.Pattern[str], ...]
    why_template: str


FAMILIES: tuple[SignalFamily, ...] = (
    SignalFamily(
        name="boundary.hard-ban",
        pclass="P",
        base=0.82,
        suggestive=(
            re.compile(
                r"\b(?:never\s+(?:again|touch|weaken|copy|use|run|edit|claim|skip|bypass|test|build|modify|write|kill|switch|invent|substitute|pollute|clobber|render|promote|overwrite|commit|block|push|delete|remove|drop|truncate|leak|expose|disable|hardcode|break|change|wipe|reset|revert|force|ignore|allow|permit|interrupt|hijack|bundle|wire)|"
                r"do\s+not\s+(?:test|copy|touch|kill|claim|stop|switch|use|run|edit|write|mock|fake|simulate|bypass|skip|commit|block|push|delete|remove|drop|truncate|leak|expose|disable|weaken|modify|render|build|randomly|overwrite|interrupt|hijack|bundle|wire|message)|"
                r"don't\s+(?:test|copy|touch|kill|claim|forget|use|run|edit|write|mock|fake|simulate|bypass|skip|commit|block|push|delete|remove|drop|truncate|leak|expose|disable|weaken|modify|render|build|interrupt|hijack|bundle|wire|message)|"
                r"dont\s+(?:test|copy|touch|kill|claim|use|run|edit|write|message|modify|bypass|skip)|"
                r"explicitly\s+(?:forbidden|forbade|not\s+allowed)|forbade\s+this|forbade|forbid(?:s|ding)?|"
                r"strictly\s+forbidden|forbidden\s+(?:to|testing|anti[- ]patterns?|script|method)|"
                r"stop\s+(?:using|drifting|running|calling|touching)|git\s+lock|hard[- ]block|must\s+not|banned)\b",
                re.I,
            ),
            re.compile(
                r"\b(?:read[- ]only|immutable|frozen|non[- ]negotiable|standing\s+boundar|shadow\s+environment|live[- ]only|"
                r"zero\s+\w+\s+until|explicitly\s+(?:forbidden|forbade)|forbidden|anti[- ]patterns?|lock\s+the\s+\w+\s+codebase)\b",
                re.I,
            ),
            re.compile(r"\b(?:baseline\s+standard|no\s+compaction|permanently\s+banned|never\s+again|drifting\s+from\s+(?:explicit\s+)?targets?)\b", re.I),
        ),
        opposed=(
            re.compile(r"\b(?:maybe|perhaps|hypothetical|just\s+wondering|what\s+if|for\s+example|50/50)\b", re.I),
            re.compile(r"\b(?:i\s+don't\s+(?:know|think|disagree|need)|we\s+don't\s+(?:lose|have)|handover\s+package|don't\s+hit\s+compaction)\b", re.I),
        ),
        why_template="Standing technical boundary/constraint (Tier-1 Operator Authority, TTL=inf until superseded)",
    ),
    SignalFamily(
        name="operator.rejection",
        pclass="P",
        base=0.80,
        suggestive=(
            re.compile(r"\b(?:rejected|lying|nowhere\s+close|not\s+done|broken|nothing\s+rendered|completely\s+wrong)\b", re.I),
            re.compile(r"\b(?:failed\s+on|derail(?:ed|ment|ments)?|not\s+working|did\s+not\s+work|do\s+not\s+claim|stop\s+claiming)\b", re.I),
        ),
        opposed=(
            re.compile(r"\b(?:already\s+fixed|resolved\s+now|looks\s+good|great\s+job)\b", re.I),
            _TESTING_DIRECTIVE_OPPOSED_RE,
        ),
        why_template="Operator rejection / reopen ruling (supersedes prior victory claims)",
    ),
    SignalFamily(
        name="ruling.operator-verbatim",
        pclass="P",
        base=0.78,
        suggestive=(
            re.compile(r"\b(?:new\s+baseline|final\s+baseline|from\s+now\s+on|every\s+session|500\s+to\s+1,?000|long[- ]horizon)\b", re.I),
            re.compile(r"\b(?:globally\s+for\s+all\s+models|buffer\s+for|first\s+principles|isolated\s+context|self[- ]healing|persist\s+across\s+(?:device\s+)?reboots?)\b", re.I),
            re.compile(
                r"\b(?:explicitly\s+said|i\s+said\s+\d+\+?\s+times|only\s+(?:test|measurement|metric|grader|grading)(?:/\w+)?\s+that\s+counts|"
                r"partial\s+credit\s+at|explicit\s+targets?|frozen\s+(?:golden\s+)?commit|update\s+the\s+skills?|default\s+and\s+easily\s+replicable)\b",
                re.I,
            ),
        ),
        opposed=(
            re.compile(r"\b(?:looks\s+good|thanks|nice|ok\s+cool)\b", re.I),
        ),
        why_template="Operator architectural ruling / baseline standard (Tier-1 Operator Authority)",
    ),
    SignalFamily(
        name="demand.open-queue",
        pclass="P",
        base=0.38,
        suggestive=(
            re.compile(r"\b(?:diagnose|fix\s+(?:this|it|the)|cross[- ]check|compare|build\s+this|needs\s+to\s+get\s+built)\b", re.I),
            re.compile(r"\b(?:extend\s+this|extract|verify|implement|show\s+me|what\s+is\s+the\s+solution)\b", re.I),
        ),
        opposed=(
            re.compile(r"\b(?:already\s+done|completed|resolved|fixed\s+earlier|verified\s+pass)\b", re.I),
        ),
        why_template="Open deliverable / task queue demand (auto-retires on checkpoint closure)",
    ),
    SignalFamily(
        name="decision.locked",
        pclass="W",
        base=0.38,
        suggestive=(
            re.compile(r"\b(?:locked|approved|selected|canonical|single\s+unified|default\s+baseline)\b", re.I),
            re.compile(r"\b(?:AGY_CLI_AUTO_COMPACT_OVERRIDE|SnapCompact|antigravity/main|wiki-m1of5qj5|950K)\b", re.I),
        ),
        opposed=(
            re.compile(r"\b(?:draft|proposal|pending\s+approval|tbd)\b", re.I),
        ),
        why_template="Locked working decision (supersedes prior decisions in scope)",
    ),
    SignalFamily(
        name="gate.acceptance-state",
        pclass="W",
        base=0.38,
        suggestive=(
            re.compile(r"\b(?:B\+\s+quality|PASS|FAIL|APPROVED|HARD-BLOCKED|exit\s+0|\d+/\d+\s+PASS)\b", re.I),
            re.compile(r"\b(?:compaction|threshold|510|512|85%|90%|95%|950k)\b", re.I),
        ),
        opposed=(
            re.compile(r"\b(?:placeholder|mock|todo|stub)\b", re.I),
        ),
        why_template="Gate / empirical acceptance state",
    ),
)


_INITIALIZED_DBS: set[str] = set()


def _resolve_db_target(db_path: Path | None = None) -> Path:
    default_state = Path(os.environ.get("AGY_STATE_DIR", str(STATE_DIR))).expanduser()
    return (
        Path(db_path)
        if db_path
        else Path(os.environ.get("AGY_EPOCH_CONTINUITY_DB", str(default_state / "epoch_continuity.sqlite"))).expanduser()
    )


def _connect(db_path: Path | None = None, *, autocommit_mode: bool = False) -> sqlite3.Connection:
    target = _resolve_db_target(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(target), timeout=8.0, isolation_level=None if autocommit_mode else "")
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    con.execute("PRAGMA busy_timeout=8000;")
    tkey = str(target.resolve()) if target.exists() else str(target)
    if tkey not in _INITIALIZED_DBS:
        for attempt in range(6):
            try:
                con.executescript(
                    """
        CREATE TABLE IF NOT EXISTS active_pins (
            session_id TEXT NOT NULL,
            span_sha TEXT NOT NULL,
            pclass TEXT NOT NULL,
            family TEXT NOT NULL,
            text TEXT NOT NULL,
            why TEXT NOT NULL,
            score REAL NOT NULL DEFAULT 0.5,
            step_index INTEGER NOT NULL DEFAULT 0,
            epoch_created INTEGER NOT NULL DEFAULT 0,
            last_seen_epoch INTEGER NOT NULL DEFAULT 0,
            resolved_by TEXT,
            superseded_by TEXT,
            heal_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (session_id, span_sha)
        );
        CREATE INDEX IF NOT EXISTS idx_pins_session_open
            ON active_pins(session_id, pclass, resolved_by, superseded_by);

        -- EPOCH SEAL v5.0: Immortal Active Goal Contract (session-isolated, TTL=inf until verified closed)
        CREATE TABLE IF NOT EXISTS active_goals (
            session_id TEXT PRIMARY KEY,
            step_index INTEGER NOT NULL DEFAULT 0,
            goal_line TEXT NOT NULL DEFAULT '',
            governing_spec_paths_json TEXT NOT NULL DEFAULT '[]',
            immutable_locks_json TEXT NOT NULL DEFAULT '[]',
            oracle_paths_json TEXT NOT NULL DEFAULT '[]',
            current_wave TEXT NOT NULL DEFAULT '',
            hard_bans_json TEXT NOT NULL DEFAULT '[]',
            probe_commands_json TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'OPEN',
            captured_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS working_surface (
            session_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            item_key TEXT NOT NULL,
            summary TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            epoch_num INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (session_id, kind, item_key)
        );

        CREATE TABLE IF NOT EXISTS epoch_ledger (
            session_id TEXT NOT NULL,
            epoch_num INTEGER NOT NULL,
            pre_tokens INTEGER NOT NULL DEFAULT 0,
            checkpoint_ref TEXT NOT NULL DEFAULT '',
            active_p_count INTEGER NOT NULL DEFAULT 0,
            resolved_count INTEGER NOT NULL DEFAULT 0,
            k_pointer_ref TEXT NOT NULL DEFAULT '',
            loss_pct REAL NOT NULL DEFAULT 0.0,
            created_at TEXT NOT NULL,
            PRIMARY KEY (session_id, epoch_num)
        );

        CREATE TABLE IF NOT EXISTS store_pointers (
            session_id TEXT NOT NULL,
            sha16 TEXT NOT NULL,
            kind TEXT NOT NULL,
            ref_id TEXT NOT NULL,
            label TEXT NOT NULL,
            epoch_created INTEGER NOT NULL DEFAULT 0,
            verified_ok INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            PRIMARY KEY (session_id, sha16)
        );

        -- EPOCH SEAL v4.1 / v6.2 Additive WAL Tables (Blueprint §4.1)
        CREATE TABLE IF NOT EXISTS delta_staging_ring (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            epoch_num INTEGER NOT NULL,
            step_idx INTEGER NOT NULL DEFAULT 0,
            tool_name TEXT NOT NULL,
            delta_kind TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            lasme_conf REAL NOT NULL DEFAULT 0.0,
            harvested INTEGER NOT NULL DEFAULT 0,
            prefilter_keep INTEGER NOT NULL DEFAULT 0,
            curated INTEGER NOT NULL DEFAULT 0,
            verdict TEXT NOT NULL DEFAULT '',
            curated_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dsr_sess_harv
            ON delta_staging_ring(session_id, harvested, id DESC);

        CREATE TABLE IF NOT EXISTS epoch_fsm_state (
            session_id TEXT PRIMARY KEY,
            epoch_num INTEGER NOT NULL DEFAULT 0,
            fsm_state TEXT NOT NULL DEFAULT 'CRUISING',
            effective_ceiling INTEGER NOT NULL DEFAULT 512000,
            peak_pre_tokens INTEGER NOT NULL DEFAULT 0,
            last_active_tokens INTEGER NOT NULL DEFAULT 0,
            last_harvest_turn INTEGER NOT NULL DEFAULT 0,
            last_harvest_tokens INTEGER NOT NULL DEFAULT 0,
            last_mpse_seal_id TEXT NOT NULL DEFAULT '',
            last_mpse_seal_step INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS epoch_seal_cards (
            seal_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            epoch_num INTEGER NOT NULL,
            trigger_event TEXT NOT NULL,
            pre_tokens INTEGER NOT NULL,
            uncheckpointed_steps INTEGER NOT NULL DEFAULT 0,
            card_json TEXT NOT NULL,
            tdai_ref TEXT NOT NULL DEFAULT '',
            card_sha16 TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS epoch_survival_audits (
            session_id TEXT NOT NULL,
            epoch_num INTEGER NOT NULL,
            total_open_p INTEGER NOT NULL,
            in_ram_p INTEGER NOT NULL,
            archived_wal_p INTEGER NOT NULL,
            corrupted_p INTEGER NOT NULL,
            missing_sections_json TEXT NOT NULL,
            uncheckpointed_steps INTEGER NOT NULL DEFAULT 0,
            structural_loss_pct REAL NOT NULL,
            behavioral_recall_p REAL NOT NULL DEFAULT -1.0,
            status TEXT NOT NULL,
            audited_at TEXT NOT NULL,
            wakeup_tool_offset INTEGER NOT NULL DEFAULT 0,
            semantica_provisional_missed INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (session_id, epoch_num)
        );
        """
                )
                # Idempotent schema migrations for existing live DBs (BUG-02 Turn-0 wakeup delay + v7.0 T5 Semantica)
                cols_esa = {r[1] for r in con.execute("PRAGMA table_info(epoch_survival_audits)").fetchall()}
                if "wakeup_tool_offset" not in cols_esa:
                    con.execute(
                        "ALTER TABLE epoch_survival_audits ADD COLUMN wakeup_tool_offset INTEGER NOT NULL DEFAULT 0"
                    )
                if "semantica_provisional_missed" not in cols_esa:
                    con.execute(
                        "ALTER TABLE epoch_survival_audits ADD COLUMN semantica_provisional_missed INTEGER NOT NULL DEFAULT 0"
                    )
                # Idempotent v6.2 migration on delta_staging_ring (ACID pre-filter + Hydrogen curation verdicts)
                cols_dsr = {r[1] for r in con.execute("PRAGMA table_info(delta_staging_ring)").fetchall()}
                if "prefilter_keep" not in cols_dsr:
                    con.execute("ALTER TABLE delta_staging_ring ADD COLUMN prefilter_keep INTEGER NOT NULL DEFAULT 0")
                if "curated" not in cols_dsr:
                    con.execute("ALTER TABLE delta_staging_ring ADD COLUMN curated INTEGER NOT NULL DEFAULT 0")
                if "verdict" not in cols_dsr:
                    con.execute("ALTER TABLE delta_staging_ring ADD COLUMN verdict TEXT NOT NULL DEFAULT ''")
                if "curated_at" not in cols_dsr:
                    con.execute("ALTER TABLE delta_staging_ring ADD COLUMN curated_at TEXT NOT NULL DEFAULT ''")
                con.execute(
                    "CREATE INDEX IF NOT EXISTS idx_dsr_sess_curated "
                    "ON delta_staging_ring(session_id, prefilter_keep, curated, id ASC)"
                )
                _INITIALIZED_DBS.add(str(target.resolve()))
                break
            except sqlite3.OperationalError as exc:
                if ("locked" in str(exc).lower() or "busy" in str(exc).lower()) and attempt < 5:
                    time.sleep(0.02 * (2 ** attempt) + random.uniform(0.0, 0.02))
                    continue
                raise
    return con


def _run_write_tx(db_path: Path | None, fn: Callable[[sqlite3.Connection], _T]) -> _T:
    """Execute a SQLite WAL write transaction under BEGIN IMMEDIATE with jittered SQLITE_BUSY retries."""
    last_exc: Exception | None = None
    for attempt in range(6):
        con = _connect(db_path, autocommit_mode=True)
        try:
            con.execute("BEGIN IMMEDIATE")
            res = fn(con)
            con.execute("COMMIT")
            return res
        except sqlite3.OperationalError as exc:
            try:
                con.execute("ROLLBACK")
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_core] _run_write_tx: {type(_exc).__name__}: {_exc}\n")
            low = str(exc).lower()
            if ("locked" in low or "busy" in low) and attempt < 5:
                last_exc = exc
                time.sleep(0.015 * (2 ** attempt) + random.uniform(0.0, 0.025))
                continue
            raise
        except Exception:
            try:
                con.execute("ROLLBACK")
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_core] _run_write_tx: {type(_exc).__name__}: {_exc}\n")
            raise
        finally:
            con.close()
    if last_exc:
        raise last_exc
    raise RuntimeError("write_tx exhausted without result")


def _is_pure_interrogative(cleaned: str) -> bool:
    """Return True if span is a diagnostic/clarification question without an imperative ban verb directed at the agent."""
    s = (cleaned or "").strip()
    if not s:
        return False
    has_qmark = "?" in s
    ends_q = s.endswith("?")
    looks_q = ends_q or (has_qmark and bool(_LEADING_QUESTION_RE.match(s))) or bool(
        re.search(r"\b(?:right|working|yet|tested\s+this|have\s+we)\s*\?$", s, re.I)
    )
    if not looks_q:
        return False
    # Allow through ONLY if the span explicitly states an imperative agent prohibition
    if _EXPLICIT_AGENT_BAN_RE.search(s):
        return False
    return True


def _token_shingles(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9_./:-]{3,}", (text or "").lower())
    return set(toks)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / float(len(a | b))


def classify_span(text: str) -> dict[str, Any] | None:
    """Zero-hit-no-fire opposed-signal classifier with technical-substance gate & interrogative question filter."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) < 28 or len(cleaned) > 1800:
        return None
    if _PURE_VENT_RE.search(cleaned):
        return None
    if not _TECH_ANCHOR_RE.search(cleaned):
        return None
    alpha = [ch for ch in cleaned if ch.isalpha()]
    if alpha and (sum(1 for ch in alpha if ch.isupper()) / len(alpha)) > 0.65:
        # ES-BUG-01: Never drop ALL-CAPS technical imperatives ("GIT LOCK THE E1 CODEBASE", "ALL SYSTEMS NEED TO BE SELF HEALING")
        if not _ALLCAPS_IMPERATIVE_RE.search(cleaned):
            return None

    pure_q = _is_pure_interrogative(cleaned)
    best: dict[str, Any] | None = None
    for fam in FAMILIES:
        # Fix 3: pure interrogative / diagnostic questions NEVER become standing pins unless explicitly demanding work
        if pure_q and fam.name != "demand.open-queue":
            continue
        # D-H4: preventive / live adversarial testing directives are goals, NEVER active operator.rejection pins
        if fam.name == "operator.rejection" and _TESTING_DIRECTIVE_OPPOSED_RE.search(cleaned):
            continue
        hits = sum(1 for pat in fam.suggestive if pat.search(cleaned))
        if hits == 0:
            continue
        opp = sum(1 for pat in fam.opposed if pat.search(cleaned))
        score = max(0.0, min(1.0, fam.base + hits * 0.18 - opp * 0.30))
        if score < ADMIT_SCORE:
            continue
        # Fix 1: strict Tier-1 Operator Authority hierarchy (explicit multi-hit hard-ban 0.999 > rejection 0.995 > 1-hit ban 0.985 > ruling 0.982)
        if fam.name == "boundary.hard-ban":
            score = 0.999 if hits >= 2 else 0.985
        elif fam.name == "operator.rejection":
            score = 0.996 if hits >= 2 else 0.990
        elif fam.name == "ruling.operator-verbatim":
            score = 0.982
        if best is None or score > best["score"] or (score == best["score"] and fam.pclass == "P" and best["pclass"] != "P"):
            stored = cleaned[:260]
            best = {
                "pclass": fam.pclass,
                "family": fam.name,
                "score": round(score, 3),
                "why": fam.why_template,
                "text": stored,
                "span_sha": sha16(stored),
            }
    return best


def verify_pin_integrity(pin: dict[str, Any]) -> bool:
    """Enforce byte-exact sha16 + non-empty rationale (PIN_INTEGRITY_FAILED guard)."""
    txt = str(pin.get("text") or "")
    expected = str(pin.get("span_sha") or "")
    why = str(pin.get("why") or "").strip()
    return bool(txt and expected and why and sha16(txt) == expected)


def _split_candidate_spans(raw_text: str) -> list[str]:
    out: list[str] = []
    for para in re.split(r"\n+", raw_text or ""):
        p = re.sub(r"\s+", " ", para).strip()
        if len(p) < 28:
            continue
        # Fix 3: If paragraph mixes declarative statements with an interrogative (`?`), ALWAYS split on sentences
        # so a trailing diagnostic question never rides along inside a boundary.hard-ban span!
        if len(p) <= 260 and "?" not in p:
            out.append(p)
        else:
            if "?" in p:
                for sent in re.split(r"(?<=[.!?])\s+", p):
                    sent = sent.strip()
                    if len(sent) >= 28:
                        out.append(sent[:260])
                continue
            buf = ""
            for sent in re.split(r"(?<=[.!?])\s+", p):
                if not sent:
                    continue
                if len(buf) + len(sent) + 1 <= 260:
                    buf = (buf + " " + sent).strip()
                else:
                    if len(buf) >= 28:
                        out.append(buf)
                    buf = sent[:260]
            if len(buf) >= 28:
                out.append(buf)
    return out


def _resolve_full_transcript(transcript_path: str | Path) -> Path | None:
    """Prefer sibling transcript_full.jsonl (untruncated /goal prompts) with fallback to transcript.jsonl."""
    tp = Path(transcript_path) if transcript_path else None
    if not tp:
        return None
    if tp.name == "transcript.jsonl":
        full_p = tp.with_name("transcript_full.jsonl")
        if full_p.exists():
            return full_p
    return tp if tp.exists() else None


def _supersede_victory_pins_in_tx(
    con: sqlite3.Connection,
    session_id: str,
    rejection_step: int,
    now: str,
    max_epoch: int | None = None,
) -> int:
    """Fix 1.2: Immediately supersede stale victory decision.checkpoint rows when operator rejects/reopens."""
    like_clauses = " OR ".join("LOWER(text) LIKE ?" for _ in _VICTORY_CLAIM_WORDS)
    params: list[Any] = [
        f"operator_rejection:step_{int(rejection_step)}",
        now,
        session_id,
    ]
    params.extend(f"%{w}%" for w in _VICTORY_CLAIM_WORDS)
    epoch_clause = ""
    if max_epoch is not None:
        epoch_clause = " AND epoch_created <= ?"
        params.append(int(max_epoch))
    cur = con.execute(
        f"""
        UPDATE active_pins
        SET superseded_by = ?, updated_at = ?
        WHERE session_id = ?
          AND family = 'decision.checkpoint'
          AND resolved_by IS NULL AND superseded_by IS NULL
          AND ({like_clauses})
          {epoch_clause}
        """,
        params,
    )
    return int(cur.rowcount or 0)


def _run_bounded_pin_gc_in_tx(
    con: sqlite3.Connection,
    session_id: str,
    epoch_num: int,
    now: str,
    max_open_p: int = MAX_OPEN_P_STEADY_STATE,
) -> dict[str, int]:
    """Fix 1 + Fix 3: Infinite-horizon bounded active-pin GC (target open_P <= 20 even at Epoch #15,000!).
      1. Clamp legacy decision.checkpoint scores > 0.70 down to 0.65; boost legacy Tier-1 scores to >= 0.98.
      2. Retire pure interrogative noise rows in boundary.hard-ban / ruling.operator-verbatim.
      3. Deduplicate semantically overlapping pins (Jaccard >= 0.80) within (session_id, family), keeping newest.
      4. Auto-archive stale decision.checkpoint & demand.open-queue older than 2 epochs (cap <= 3 each).
      5. Enforce hard steady-state ceiling max_open_p=20 by evicting lowest-tier oldest pins first.
    """
    retired_q = 0
    deduped = 0
    archived_stale = 0
    capped_evicted = 0

    # 1. Legacy score normalization so Tier-3 checkpoints can NEVER outrank Tier-1 operator authority
    con.execute(
        """
        UPDATE active_pins
        SET score = ?, updated_at = ?
        WHERE session_id = ? AND family = 'decision.checkpoint'
          AND resolved_by IS NULL AND superseded_by IS NULL AND score > ?
        """,
        (DECISION_CHECKPOINT_SCORE_CAP, now, session_id, DECISION_CHECKPOINT_SCORE_CAP),
    )
    con.execute(
        """
        UPDATE active_pins
        SET score = 0.98, updated_at = ?
        WHERE session_id = ? AND family IN ('boundary.hard-ban', 'ruling.operator-verbatim')
          AND resolved_by IS NULL AND superseded_by IS NULL AND score < 0.98
        """,
        (now, session_id),
    )
    con.execute(
        """
        UPDATE active_pins
        SET score = 0.99, updated_at = ?
        WHERE session_id = ? AND family = 'operator.rejection'
          AND resolved_by IS NULL AND superseded_by IS NULL AND score < 0.99
        """,
        (now, session_id),
    )

    rows = con.execute(
        """
        SELECT span_sha, family, text, score, step_index, epoch_created, last_seen_epoch
        FROM active_pins
        WHERE session_id = ? AND pclass = 'P' AND resolved_by IS NULL AND superseded_by IS NULL
        ORDER BY last_seen_epoch DESC, step_index DESC, epoch_created DESC
        """,
        (session_id,),
    ).fetchall()

    # 2. Re-validate legacy boundary.hard-ban / ruling.operator-verbatim rows:
    #    retire pure questions & casual "I don't know / we don't lose track" false positives,
    #    and refresh accurate Tier-1 priority scores (0.995 for explicit multi-hit prohibitions).
    live_rows: list[tuple[str, str, str, float, int, int, int]] = []
    for r in rows:
        span_sha, fam, txt, sc, step_i, ep_c, ep_seen = r
        if fam in ("boundary.hard-ban", "ruling.operator-verbatim"):
            if _is_pure_interrogative(txt):
                con.execute(
                    "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                    (f"classifier-question-gc:ep{epoch_num}", now, session_id, span_sha),
                )
                retired_q += 1
                continue
            re_cls = classify_span(txt)
            if fam == "boundary.hard-ban" and (re_cls is None or re_cls["family"] not in ("boundary.hard-ban", "operator.rejection")):
                con.execute(
                    "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                    (f"classifier-precision-gc:ep{epoch_num}", now, session_id, span_sha),
                )
                retired_q += 1
                continue
            if re_cls and abs(re_cls["score"] - sc) > 1e-4:
                con.execute(
                    "UPDATE active_pins SET score = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                    (re_cls["score"], now, session_id, span_sha),
                )
                r = (span_sha, fam, txt, re_cls["score"], step_i, ep_c, ep_seen)
        live_rows.append(r)

    # 3. Within-(session_id, family) shingle dedup (Jaccard >= 0.80) + strict substring containment dedup
    #    (keeps the fuller verbatim rule and supersedes truncated prefix/substring fragments like 04880c59 vs c06005b0).
    def _norm_cmp(s: str) -> str:
        return re.sub(r"\s+", " ", (s or "").strip().lower()).rstrip(".!?;:")

    # Sort fuller spans before shorter fragments within the same step/epoch so richer wording wins cleanly
    live_rows_ordered = sorted(
        live_rows,
        key=lambda r: (r[6], r[4], len(r[2] or "")),
        reverse=True,
    )
    kept_by_fam: dict[str, list[tuple[str, set[str], str, int]]] = {}
    after_dedup: list[tuple[str, str, str, float, int, int, int]] = []
    for r in live_rows_ordered:
        span_sha, fam, txt, sc, step_i, ep_c, ep_seen = r
        sh = _token_shingles(txt)
        norm = _norm_cmp(txt)
        prior_list = kept_by_fam.setdefault(fam, [])
        dup_of = ""
        superseded_prior_indices: list[int] = []
        for pidx, (prev_sha, prev_sh, prev_norm, prev_out_idx) in enumerate(prior_list):
            if _jaccard(sh, prev_sh) >= 0.80:
                dup_of = prev_sha
                break
            if len(norm) >= 24 and norm in prev_norm:
                dup_of = prev_sha
                break
            if len(prev_norm) >= 24 and prev_norm in norm:
                superseded_prior_indices.append(pidx)
        if dup_of:
            con.execute(
                "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                (f"dedup-gc:{dup_of[:8]}:ep{epoch_num}", now, session_id, span_sha),
            )
            deduped += 1
            continue
        for pidx in reversed(superseded_prior_indices):
            prev_sha, _prev_sh, _prev_norm, prev_out_idx = prior_list.pop(pidx)
            con.execute(
                "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                (f"dedup-substr-gc:{span_sha[:8]}:ep{epoch_num}", now, session_id, prev_sha),
            )
            if 0 <= prev_out_idx < len(after_dedup):
                after_dedup[prev_out_idx] = None  # type: ignore[assignment]
            deduped += 1
        out_idx = len(after_dedup)
        prior_list.append((span_sha, sh, norm, out_idx))
        after_dedup.append(r)
    after_dedup = [r for r in after_dedup if r is not None]

    # 4. Auto-archive stale decision.checkpoint, demand.open-queue, ancient operator.rejection (>8 epochs),
    # AND ancient Tier-1 zombie pins (>14 epochs old) when newer Tier-1 authority exists (ES-BUG-01)
    recent_t1_cnt = sum(
        1 for r in after_dedup
        if r[1] in TIER1_OPERATOR_FAMILIES and (int(epoch_num) - int(r[6])) <= 8
    )
    fam_seen_cnt: dict[str, int] = {}
    after_ttl: list[tuple[str, str, str, float, int, int, int]] = []
    for r in after_dedup:
        span_sha, fam, txt, sc, step_i, ep_c, ep_seen = r
        cnt = fam_seen_cnt.get(fam, 0) + 1
        fam_seen_cnt[fam] = cnt
        if fam in ("decision.checkpoint", "demand.open-queue"):
            too_old = (epoch_num >= 2 and ep_seen <= epoch_num - 2 and cnt > 1)
            over_fam_cap = (cnt > 3)
            if too_old or over_fam_cap:
                con.execute(
                    "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                    (f"epoch-pin-gc:ep{epoch_num}", now, session_id, span_sha),
                )
                archived_stale += 1
                continue
        elif fam == "operator.rejection":
            # Expire stale operator.rejection pins once >8 epochs old or beyond newest 4 rejections
            age_old = (epoch_num >= 8 and ep_c <= epoch_num - 8)
            over_rej_cap = (cnt > 4)
            is_false_testing_dir = bool(_TESTING_DIRECTIVE_OPPOSED_RE.search(txt or ""))
            if age_old or over_rej_cap or is_false_testing_dir:
                con.execute(
                    "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                    (f"epoch-pin-ttl:ep{epoch_num}", now, session_id, span_sha),
                )
                archived_stale += 1
                continue
        elif fam in ("boundary.hard-ban", "ruling.operator-verbatim"):
            # ES-BUG-01: Retire ancient (>14 epochs old) zombie bans/rulings once >=3 newer Tier-1 pins exist
            # (or >16 epochs old beyond top 4 in family), preserving TTL=inf for quiet sessions with few pins.
            stale_zombie = (epoch_num >= 16 and ep_seen <= epoch_num - 14 and recent_t1_cnt >= 3)
            over_old_cap = (epoch_num >= 20 and ep_seen <= epoch_num - 16 and cnt > 4)
            if stale_zombie or over_old_cap:
                con.execute(
                    "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                    (f"epoch-pin-zombie-gc:ep{epoch_num}", now, session_id, span_sha),
                )
                archived_stale += 1
                continue
        after_ttl.append(r)

    # 5. Hard steady-state cap: open_P <= max_open_p (evict Tier 3 -> Tier 2 -> oldest Tier 1 last)
    if len(after_ttl) > max_open_p:
        def _evict_rank(r: tuple[str, str, str, float, int, int, int]) -> tuple[int, float, int, int]:
            _sha, fam, _txt, sc, step_i, _ep_c, ep_seen = r
            if fam in TIER1_OPERATOR_FAMILIES:
                tier = 3  # hardest to evict
            elif fam in TIER2_BLOCKER_FAMILIES:
                tier = 2
            else:
                tier = 1  # evict Tier 3 checkpoints first
            return (tier, sc, ep_seen, step_i)

        # Sort ascending by retention priority -> first `excess` items get evicted
        excess = len(after_ttl) - max_open_p
        evict_sorted = sorted(after_ttl, key=_evict_rank)
        for r in evict_sorted[:excess]:
            con.execute(
                "UPDATE active_pins SET superseded_by = ?, updated_at = ? WHERE session_id = ? AND span_sha = ?",
                (f"steady-cap-gc:ep{epoch_num}", now, session_id, r[0]),
            )
            capped_evicted += 1

    return {
        "retired_questions": retired_q,
        "deduped": deduped,
        "archived_stale": archived_stale,
        "capped_evicted": capped_evicted,
    }


_GOAL_PIVOT_RESET_RE = re.compile(
    r"\b(?:nuclear\s+reset|delete\s+everything|start(?:ing)?\s+(?:from\s+scratch|over\s+from\s+scratch|fresh\s+from\s+zero)|"
    r"new\s+working\s+baseline|wipe\s+(?:everything|the\s+repo|all\s+of\s+it|the\s+slate)|"
    r"scrap\s+(?:everything|that\s+plan|this\s+plan|the\s+old\s+goal)|"
    r"abandon\s+(?:the\s+)?(?:old|previous|prior)\s+(?:goal|plan|architecture)|"
    r"pivot(?:ing)?\s+to\s+a\s+new\s+(?:architecture|baseline|plan|goal))\b",
    re.I,
)

_GOAL_PIVOT_NEGATION_RE = re.compile(
    r"\b(?:not|don't|do\s+not|never|no|without|avoid|refuse|forbid|stop)\b",
    re.I,
)


def _is_affirmative_goal_pivot(text: str) -> bool:
    """RT-13: Require affirmative pivot match without negation anywhere in the enclosing clause
    (e.g., 'Do NOT start over from scratch or wipe everything!' must NEVER supersede /goal)."""
    if not text:
        return False
    for m in _GOAL_PIVOT_RESET_RE.finditer(text):
        window = text[max(0, m.start() - 64): m.start()]
        # Trim to current sentence/clause after the last sentence terminator
        clause = re.split(r"[.!?\n;]+", window)[-1]
        if _GOAL_PIVOT_NEGATION_RE.search(clause):
            continue
        return True
    return False


def _has_unverified_goal_closure_contract(session_id: str) -> bool:
    """RT-03: Return True if goal_closure.sqlite holds an OPEN/unverified contract for session_id."""
    if not session_id:
        return False
    db_raw = os.environ.get("AGY_GOAL_CLOSURE_DB", "").strip()
    db_path = Path(db_raw).expanduser() if db_raw else (Path.home() / ".gemini/config/state/goal_closure.sqlite")
    if not db_path.exists():
        return False
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=1.5)
        try:
            row = con.execute(
                "SELECT phase, status FROM goal_contracts WHERE status = 'OPEN' "
                "AND session_ids_json LIKE '%' || ? || '%' ORDER BY updated_at DESC LIMIT 1",
                (session_id,),
            ).fetchone()
            if row and str(row[0] or "") != "PHASE_Z2_LIVE_VERIFIED":
                return True
        finally:
            con.close()
    except sqlite3.Error as exc:
        sys.stderr.write(f"[epochseal] GOAL_CLOSURE_DB_ERROR: {exc}\n")
        return False
    return False


_OPERATOR_RESOLUTION_RE = re.compile(
    r"\b(?:alright,?\s+finally|finally\s+(?:works?|working|fixed|done|resolved)|"
    r"that'?s\s+(?:fixed|working|done|good\s+now|resolved)|now,?\s+back\s+to|"
    r"okay\s+good,?\s+moving\s+on|great,?\s+that\s+fixed)\b",
    re.I,
)


def capture_active_goal_from_transcript(
    session_id: str,
    transcript_path: str | Path,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Fix 2.1 + BUG-05: Extract full untruncated `/goal` contract from transcript_full.jsonl into `active_goals`,
    and detect post-goal operator pivot / nuclear-reset directives so obsolete goals are marked SUPERSEDED_BY_PIVOT."""
    tp = _resolve_full_transcript(transcript_path)
    if not session_id or not tp or not tp.exists():
        return None

    latest_goal_step = -1
    latest_goal_text = ""
    closed_after_goal = False
    closed_step = -1
    cancelled_after_goal = False
    post_close_user_turns = 0
    pivot_after_goal_step = -1
    pivot_after_goal_excerpt = ""
    _EXPLICIT_GOAL_REOPEN_RE = re.compile(
        r"\b(?:reopen\s+(?:the\s+)?goal|goal\s+(?:is\s+)?not\s+(?:done|complete)|"
        r"reject(?:ed|ing)?\s+(?:the\s+)?(?:build|goal|w\d+))\b",
        re.I,
    )

    try:
        with tp.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, line in enumerate(fh, 1):
                if '"USER_INPUT"' not in line and '"PLANNER_RESPONSE"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_continuity_core] capture_active_goal_from_transcript: {type(_exc).__name__}: {_exc}\n")
                    continue
                typ = obj.get("type")
                step = int(obj.get("step_index") if obj.get("step_index") is not None else idx)
                if typ == "USER_INPUT":
                    raw = str(obj.get("content") or "")
                    m = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw)
                    txt = (m.group(1) if m else raw).strip()
                    if re.match(r"^/goal\b", txt, re.I):
                        latest_goal_step = step
                        latest_goal_text = txt
                        closed_after_goal = False
                        closed_step = -1
                        cancelled_after_goal = False
                        post_close_user_turns = 0
                        pivot_after_goal_step = -1
                        pivot_after_goal_excerpt = ""
                    elif latest_goal_step >= 0 and step > latest_goal_step and _is_affirmative_goal_pivot(txt):
                        # BUG-05 + RT-13 Fix: Explicit AFFIRMATIVE operator nuclear-reset / baseline pivot supersedes stale /goal!
                        pivot_after_goal_step = step
                        pivot_after_goal_excerpt = re.sub(r"\s+", " ", txt)[:160]
                    elif (
                        closed_after_goal
                        and not cancelled_after_goal
                        and pivot_after_goal_step < 0
                        and step > latest_goal_step
                    ):
                        # BUG-ES-03 Fix: Only allow automatic rejection/continuation reopen on the
                        # IMMEDIATELY following USER_INPUT turn after <!-- GOAL_COMPLETE --> (<=400 steps),
                        # OR on an explicit goal-reopen command. Once post_close_user_turns >= 2, lock CLOSED.
                        post_close_user_turns += 1
                        if _EXPLICIT_GOAL_REOPEN_RE.search(txt):
                            closed_after_goal = False
                            closed_step = -1
                            post_close_user_turns = 0
                        elif (
                            post_close_user_turns == 1
                            and (closed_step < 0 or (step - closed_step) <= 400)
                            and (
                                _OPERATOR_REJECTION_RE.search(txt)
                                or re.search(
                                    r"\b(?:reopen|keep\s+going|continue|fix\s+(?:it|this)|render\s+the|follow\s+the\s+spec)\b",
                                    txt,
                                    re.I,
                                )
                            )
                        ):
                            closed_after_goal = False
                            closed_step = -1
                            post_close_user_turns = 0
                elif typ == "PLANNER_RESPONSE" and latest_goal_step >= 0 and step > latest_goal_step:
                    c = str(obj.get("content") or "")
                    if "<!-- GOAL_CANCELLED -->" in c:
                        closed_after_goal = True
                        closed_step = step
                        cancelled_after_goal = True
                        post_close_user_turns = 0
                    elif "<!-- GOAL_COMPLETE -->" in c:
                        # RT-03 Fix: Agent cannot self-close active_goals via prose token while an unverified goal_closure contract exists!
                        if not _has_unverified_goal_closure_contract(session_id):
                            closed_after_goal = True
                            closed_step = step
                            post_close_user_turns = 0
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_core] capture_active_goal_from_transcript: {type(_exc).__name__}: {_exc}\n")
        return None

    if latest_goal_step < 0 or not latest_goal_text:
        return None

    # Parse structured fields cleanly from the full untruncated /goal text
    lines = [ln.strip() for ln in latest_goal_text.splitlines() if ln.strip()]
    first_line = re.sub(r"^/goal(?:\s+l)?\s*", "", lines[0], flags=re.I).strip() if lines else ""
    goal_line = first_line[:300]
    if len(goal_line) < 25:
        for i, ln in enumerate(lines):
            if ln.upper() == "GOAL" and i + 1 < len(lines):
                goal_line = lines[i + 1][:300]
                break

    # Governing spec/doc/blueprint paths (.md/.txt) — BUG-ES-06 / OPEN-01 Fix: preserve ~/ and expand home cleanly
    def _extract_dedup_paths(pattern: str, limit_n: int) -> list[str]:
        raw_hits: list[str] = []
        seen_raw: set[str] = set()
        for m in re.finditer(pattern, latest_goal_text, re.I):
            p = m.group(0).strip("`'\"(),:;")
            if len(p) < 5 or p.startswith("http"):
                continue
            if p.startswith("~/"):
                p = os.path.expanduser(p)
            if p not in seen_raw:
                seen_raw.add(p)
                raw_hits.append(p)
        # Drop bare basenames whose filename is already present in a fuller path
        full_basenames = {os.path.basename(x) for x in raw_hits if "/" in x}
        out_paths: list[str] = []
        for p in raw_hits:
            if "/" not in p and p in full_basenames:
                continue
            out_paths.append(p)
            if len(out_paths) >= limit_n:
                break
        return out_paths

    spec_paths = _extract_dedup_paths(r"(?:~/)?[A-Za-z0-9_./-]+\.(?:md|txt)\b", 10)
    oracle_paths = _extract_dedup_paths(r"(?:~/)?[A-Za-z0-9_./-]+\.(?:png|jpg|jpeg|webp)\b", 6)

    # Immutable locks (lines mentioning immutable/locked + file or sha)
    immutable_locks: list[str] = []
    for ln in lines:
        if re.search(r"\b(?:immutable|locked|sha256|frozen)\b", ln, re.I) and re.search(r"(?:\.\w{2,4}|[0-9a-f]{12,})", ln, re.I):
            clean_ln = re.sub(r"\s+", " ", ln)[:160]
            if clean_ln not in immutable_locks:
                immutable_locks.append(clean_ln)
                if len(immutable_locks) >= 6:
                    break

    # Current wave marker
    wave_m = re.search(r"\b(W\d+\s*(?:->|→|-)\s*W\d+|W\d+\b[^,\n]{0,40})", latest_goal_text)
    current_wave = wave_m.group(1).strip()[:60] if wave_m else ""

    # Hard bans inside /goal
    hard_bans: list[str] = []
    for ln in lines:
        if re.search(r"\b(?:ZERO|NEVER|DO\s+NOT|FORBIDDEN|BANNED|HARD\s+STOP)\b", ln) and 20 <= len(ln) <= 220:
            c_ln = re.sub(r"\s+", " ", ln)[:160]
            if c_ln not in hard_bans:
                hard_bans.append(c_ln)
                if len(hard_bans) >= 6:
                    break

    # Probe commands (gate: / backticked shell/pytest/python commands)
    probe_cmds: list[str] = []
    for ln in lines:
        if re.search(r"(?:gate:|probe:|verify:|pytest|python3\s+|sha256sum|npm\s+test)", ln, re.I) and 12 <= len(ln) <= 200:
            c_ln = re.sub(r"\s+", " ", ln)[:150]
            if c_ln not in probe_cmds:
                probe_cmds.append(c_ln)
                if len(probe_cmds) >= 5:
                    break

    if pivot_after_goal_step >= 0:
        status = "SUPERSEDED_BY_PIVOT"
        current_wave = f"PIVOT@step={pivot_after_goal_step}: {pivot_after_goal_excerpt[:140]}"
    else:
        status = "CLOSED" if closed_after_goal else "OPEN"
    now = _now_iso()
    record = {
        "session_id": session_id,
        "step_index": latest_goal_step,
        "goal_line": goal_line,
        "governing_spec_paths": spec_paths,
        "immutable_locks": immutable_locks,
        "oracle_paths": oracle_paths,
        "current_wave": current_wave,
        "hard_bans": hard_bans,
        "probe_commands": probe_cmds,
        "status": status,
    }

    def _upsert(con: sqlite3.Connection) -> None:
        con.execute(
            """
            INSERT INTO active_goals (
                session_id, step_index, goal_line, governing_spec_paths_json,
                immutable_locks_json, oracle_paths_json, current_wave,
                hard_bans_json, probe_commands_json, status, captured_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                step_index = excluded.step_index,
                goal_line = excluded.goal_line,
                governing_spec_paths_json = excluded.governing_spec_paths_json,
                immutable_locks_json = excluded.immutable_locks_json,
                oracle_paths_json = excluded.oracle_paths_json,
                current_wave = excluded.current_wave,
                hard_bans_json = excluded.hard_bans_json,
                probe_commands_json = excluded.probe_commands_json,
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (
                session_id,
                latest_goal_step,
                goal_line,
                json.dumps(spec_paths, ensure_ascii=False),
                json.dumps(immutable_locks, ensure_ascii=False),
                json.dumps(oracle_paths, ensure_ascii=False),
                current_wave,
                json.dumps(hard_bans, ensure_ascii=False),
                json.dumps(probe_cmds, ensure_ascii=False),
                status,
                now,
                now,
            ),
        )

    _run_write_tx(db_path, _upsert)
    return record


def get_active_goal(session_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if not session_id:
        return None
    con = _connect(db_path)
    try:
        row = con.execute(
            """
            SELECT step_index, goal_line, governing_spec_paths_json, immutable_locks_json,
                   oracle_paths_json, current_wave, hard_bans_json, probe_commands_json, status, updated_at
            FROM active_goals WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()
    finally:
        con.close()
    if not row:
        return None
    def _j(s: str) -> list[str]:
        try:
            v = json.loads(s or "[]")
            return v if isinstance(v, list) else []
        except Exception:
            return []
    return {
        "session_id": session_id,
        "step_index": int(row[0]),
        "goal_line": str(row[1] or ""),
        "governing_spec_paths": _j(row[2]),
        "immutable_locks": _j(row[3]),
        "oracle_paths": _j(row[4]),
        "current_wave": str(row[5] or ""),
        "hard_bans": _j(row[6]),
        "probe_commands": _j(row[7]),
        "status": str(row[8] or "OPEN"),
        "updated_at": str(row[9] or ""),
    }


def _trim_boundary(text: str, limit: int, sep_hint: str = " ") -> str:
    """Trim text cleanly at a word/item boundary without cutting mid-token or mid-path."""
    s = (text or "").strip()
    if limit <= 0:
        return ""
    if len(s) <= limit:
        return s
    if limit <= 4:
        return s[:limit]
    window = s[: limit - 3]
    for sep in (sep_hint, ", ", " | ", "; ", " "):
        pos = window.rfind(sep)
        if pos >= max(12, int(len(window) * 0.55)):
            return window[:pos].rstrip(" ,;|:-") + "..."
    return window.rstrip(" ,;|:-") + "..."


def _fit_items(prefix: str, items: list[str], sep: str, max_len: int) -> str:
    """Join list items cleanly without clipping a path/token mid-string."""
    if not items or max_len <= len(prefix) + 4:
        return ""
    out = prefix
    added = 0
    for idx, item in enumerate(items):
        cand = item if added == 0 else f"{sep}{item}"
        if len(out) + len(cand) <= max_len:
            out += cand
            added += 1
        else:
            rem = len(items) - idx
            suffix = f" (+{rem} more)"
            if added > 0 and len(out) + len(suffix) <= max_len:
                out += suffix
            elif added == 0:
                out += _trim_boundary(item, max_len - len(prefix))
            break
    return out


def render_active_goal_block(
    session_id: str,
    max_chars: int = 950,
    db_path: Path | None = None,
) -> str:
    """Render Section 0b) ACTIVE GOAL CONTRACT (IMMORTAL — TTL=inf UNTIL VERIFIED CLOSED OR PIVOTED)."""
    g = get_active_goal(session_id, db_path=db_path)
    if not g or not g.get("goal_line"):
        return ""
    if g.get("status") == "SUPERSEDED_BY_PIVOT":
        wave_note = g.get("current_wave") or "operator reset/pivot"
        return (
            f"0b) ACTIVE GOAL CONTRACT (SUPERSEDED BY OPERATOR PIVOT — prior /goal at step={g['step_index']} retired):\n"
            f"- PIVOT_NOTICE: {_trim_boundary(wave_note, max(120, max_chars - 140))}\n"
            "- Follow Section 1 (VERBATIM OPERATOR QUEUE) as authoritative current direction."
        )[:max_chars]
    if g.get("status") != "OPEN":
        return ""
    lines = [
        f"0b) ACTIVE GOAL CONTRACT (IMMORTAL — step={g['step_index']} | status=OPEN | TTL=inf):",
        f"- GOAL: {_trim_boundary(g['goal_line'], 280)}",
    ]
    if g["current_wave"]:
        lines.append(f"- WAVE: {g['current_wave']}")
    candidates: list[str] = []
    if g["governing_spec_paths"]:
        candidates.append(_fit_items("- GOVERNING_SPECS (re-read from disk if unsure): ", g["governing_spec_paths"][:6], ", ", 420))
    if g["oracle_paths"]:
        candidates.append(_fit_items("- ORACLES: ", g["oracle_paths"][:4], ", ", 240))
    if g["immutable_locks"]:
        candidates.append(_fit_items("- LOCKS: ", [x[:120] for x in g["immutable_locks"][:3]], " | ", 220))
    if g["hard_bans"]:
        candidates.append(_fit_items("- GOAL_HARD_BANS: ", [_trim_boundary(b, 200) for b in g["hard_bans"][:3]], " | ", 360))
    if g["probe_commands"]:
        candidates.append(_fit_items("- MANDATORY_PROBES: ", [_trim_boundary(p, 100) for p in g["probe_commands"][:3]], " | ", 220))

    used = sum(len(ln) + 1 for ln in lines) - 1
    for cand in candidates:
        if not cand:
            continue
        if used + 1 + len(cand) <= max_chars:
            lines.append(cand)
            used += 1 + len(cand)
        else:
            avail = max_chars - used - 1
            if avail >= 48:
                # Re-fit cleanly on item/word boundary instead of raw mid-token slicing
                trimmed = _trim_boundary(cand, avail, sep_hint=", ")
                if len(trimmed) >= 32:
                    lines.append(trimmed)
                    used += 1 + len(trimmed)
            break
    return "\n".join(lines)


def backfill_session_pins(
    session_id: str,
    transcript_path: str | Path,
    epoch_num: int,
    max_recent_user_turns: int = 12,
    db_path: Path | None = None,
) -> dict[str, int]:
    """Authoritative seal-time backfill from transcript_full.jsonl/transcript.jsonl USER_INPUT turns +
    immortal active_goal capture + operator rejection supersession + bounded steady-state pin GC."""
    tp = _resolve_full_transcript(transcript_path)
    if not session_id or not tp or not tp.exists():
        return {"scanned_turns": 0, "admitted": 0, "active_p": 0, "active_w": 0}

    # Fix 2.1: Always capture/refresh active_goals from full untruncated transcript
    try:
        capture_active_goal_from_transcript(session_id, tp, db_path=db_path)
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_core] backfill_session_pins: {type(_exc).__name__}: {_exc}\n")

    by_step: dict[int, str] = {}
    step_order: list[int] = []
    try:
        with tp.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, line in enumerate(fh, 1):
                if '"USER_INPUT"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_continuity_core] backfill_session_pins: {type(_exc).__name__}: {_exc}\n")
                    continue
                if obj.get("type") != "USER_INPUT":
                    continue
                raw = str(obj.get("content") or "")
                m = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw)
                txt = (m.group(1) if m else raw).strip()
                if not txt:
                    continue
                step = int(obj.get("step_index") if obj.get("step_index") is not None else idx)
                if step not in by_step:
                    step_order.append(step)
                by_step[step] = txt
    except Exception:
        return {"scanned_turns": 0, "admitted": 0, "active_p": 0, "active_w": 0}

    recent_steps = step_order[-max_recent_user_turns:]
    now = _now_iso()

    def _apply(con: sqlite3.Connection) -> dict[str, int]:
        admitted = 0
        superseded_victories = 0
        for step in recent_steps:
            raw_turn = by_step[step]
            # Fix 1.2 + D-H4: Operator rejection / reopen immediately invalidates stale victory decision.checkpoint pins!
            if _OPERATOR_REJECTION_RE.search(raw_turn) and not _TESTING_DIRECTIVE_OPPOSED_RE.search(raw_turn):
                superseded_victories += _supersede_victory_pins_in_tx(con, session_id, step, now)
            # BUG-05 Fix: When operator signals sub-task resolution ("alright, finally", "now, back to", "that's fixed"),
            # retire stale prior-epoch / >=80-step-old operator.rejection pins so resolved issues don't crowd out fresh rules.
            if _OPERATOR_RESOLUTION_RE.search(raw_turn):
                con.execute(
                    """
                    UPDATE active_pins
                    SET superseded_by = ?, updated_at = ?
                    WHERE session_id = ?
                      AND family = 'operator.rejection'
                      AND resolved_by IS NULL AND superseded_by IS NULL
                      AND step_index < ?
                      AND (epoch_created < ? OR (? - step_index) >= 80)
                    """,
                    (f"operator_resolved:step_{int(step)}", now, session_id, int(step), int(epoch_num), int(step)),
                )

            spans = _split_candidate_spans(raw_turn)
            scored: list[dict[str, Any]] = []
            for sp in spans:
                res = classify_span(sp)
                if res:
                    scored.append(res)
            scored.sort(key=lambda r: (1 if r["pclass"] == "P" else 0, r["score"]), reverse=True)
            for res in scored[:2]:
                in_k = con.execute(
                    "SELECT 1 FROM store_pointers WHERE session_id = ? AND sha16 = ?",
                    (session_id, res["span_sha"]),
                ).fetchone()
                if in_k:
                    continue
                con.execute(
                    """
                    INSERT INTO active_pins
                        (session_id, span_sha, pclass, family, text, why, score, step_index,
                         epoch_created, last_seen_epoch, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id, span_sha) DO UPDATE SET
                        last_seen_epoch = MAX(active_pins.last_seen_epoch, excluded.last_seen_epoch),
                        score = MAX(active_pins.score, excluded.score),
                        updated_at = excluded.updated_at
                    """,
                    (
                        session_id,
                        res["span_sha"],
                        res["pclass"],
                        res["family"],
                        res["text"],
                        res["why"],
                        res["score"],
                        step,
                        epoch_num,
                        epoch_num,
                        now,
                        now,
                    ),
                )
                admitted += 1

        if epoch_num >= 3:
            con.execute(
                """
                UPDATE active_pins
                SET superseded_by = ?, updated_at = ?
                WHERE session_id = ? AND pclass = 'W'
                  AND resolved_by IS NULL AND superseded_by IS NULL
                  AND last_seen_epoch <= ?
                """,
                (f"epoch-ttl-{epoch_num}", now, session_id, epoch_num - 3),
            )

        # Fix 3.2: Run bounded infinite-horizon pin GC (dedup + stale archive + open_P <= 20 ceiling)
        gc_stats = _run_bounded_pin_gc_in_tx(con, session_id, epoch_num, now)

        active_p = int(
            con.execute(
                "SELECT COUNT(*) FROM active_pins WHERE session_id=? AND pclass='P' AND resolved_by IS NULL AND superseded_by IS NULL",
                (session_id,),
            ).fetchone()[0]
        )
        active_w = int(
            con.execute(
                "SELECT COUNT(*) FROM active_pins WHERE session_id=? AND pclass='W' AND resolved_by IS NULL AND superseded_by IS NULL",
                (session_id,),
            ).fetchone()[0]
        )
        return {
            "scanned_turns": len(recent_steps),
            "admitted": admitted,
            "superseded_victories": superseded_victories,
            "gc": gc_stats,
            "active_p": active_p,
            "active_w": active_w,
        }

    return _run_write_tx(db_path, _apply)


def ingest_checkpoint_state(
    session_id: str,
    epoch_num: int,
    objective: str = "",
    decisions: str = "",
    modified_files: str = "",
    open_bugs: str = "",
    checkpoint_ref: str = "",
    db_path: Path | None = None,
) -> dict[str, int]:
    """Sync structured tdai_checkpoint fields into clean P-pins, working_surface, and auto-retirements."""
    if not session_id:
        return {"pins_added": 0, "retired": 0, "surface_added": 0}
    now = _now_iso()
    ck_tag = checkpoint_ref or f"checkpoint:{now}"
    pins_added = 0
    retired = 0
    surface_added = 0
    def _persist_ck(con: sqlite3.Connection) -> dict[str, int]:
        nonlocal pins_added, retired, surface_added
        # 1. Auto-retire older `demand.open-queue` pins from previous steps/epochs when a milestone checkpoint lands
        cur = con.execute(
            """
            UPDATE active_pins
            SET resolved_by = ?, updated_at = ?
            WHERE session_id = ? AND family = 'demand.open-queue'
              AND resolved_by IS NULL AND superseded_by IS NULL
              AND epoch_created < ?
            """,
            (ck_tag[:180], now, session_id, epoch_num),
        )
        retired += cur.rowcount

        # 2. Mint clean structured decision pins (Fix 1: score capped <= 0.65 — NEVER outranks Tier-1 operator constraints!)
        if decisions.strip():
            for chunk in re.split(r"[;\n]+", decisions.strip()):
                c = re.sub(r"\s+", " ", chunk).strip()
                if len(c) < 20:
                    continue
                stored = c[:260]
                h = sha16(stored)
                con.execute(
                    """
                    INSERT INTO active_pins
                        (session_id, span_sha, pclass, family, text, why, score, step_index,
                         epoch_created, last_seen_epoch, created_at, updated_at)
                    VALUES (?, ?, 'P', 'decision.checkpoint', ?, 'Structured verified decision from tdai_checkpoint (Tier-3)', ?, 0, ?, ?, ?, ?)
                    ON CONFLICT(session_id, span_sha) DO UPDATE SET
                        last_seen_epoch = MAX(active_pins.last_seen_epoch, excluded.last_seen_epoch),
                        score = MIN(active_pins.score, excluded.score),
                        updated_at = excluded.updated_at
                    """,
                    (session_id, h, stored, DECISION_CHECKPOINT_SCORE_CAP, epoch_num, epoch_num, now, now),
                )
                pins_added += 1

        # 3. Open bugs become structured Tier-2 P-pins (score=0.90 < Tier-1 0.98, > Tier-3 0.65)
        ob = re.sub(r"\s+", " ", open_bugs or "").strip()
        cur2 = con.execute(
            """
            UPDATE active_pins
            SET resolved_by = ?, updated_at = ?
            WHERE session_id = ? AND family = 'bug.open-checkpoint'
              AND resolved_by IS NULL AND superseded_by IS NULL
            """,
            (ck_tag[:180], now, session_id),
        )
        retired += cur2.rowcount
        if ob and not ob.lower().startswith("none"):
            stored = ob[:260]
            h = sha16(stored)
            con.execute(
                """
                INSERT INTO active_pins
                    (session_id, span_sha, pclass, family, text, why, score, step_index,
                     epoch_created, last_seen_epoch, created_at, updated_at)
                VALUES (?, ?, 'P', 'bug.open-checkpoint', ?, 'Open bug/blocker tracked in tdai_checkpoint (Tier-2)', 0.90, 0, ?, ?, ?, ?)
                ON CONFLICT(session_id, span_sha) DO UPDATE SET
                    resolved_by = NULL,
                    superseded_by = NULL,
                    last_seen_epoch = MAX(active_pins.last_seen_epoch, excluded.last_seen_epoch),
                    updated_at = excluded.updated_at
                """,
                (session_id, h, stored, epoch_num, epoch_num, now, now),
            )
            pins_added += 1

        # 4. Sync modified_files into working_surface
        if modified_files.strip():
            for raw_f in re.split(r"[,\n]+", modified_files.strip()):
                fp = _sanitize_surface_file_path(raw_f)
                if not fp or len(fp) < 3:
                    continue
                con.execute(
                    """
                    INSERT INTO working_surface (session_id, kind, item_key, summary, status, epoch_num, updated_at)
                    VALUES (?, 'file', ?, ?, 'modified', ?, ?)
                    ON CONFLICT(session_id, kind, item_key) DO UPDATE SET
                        summary = excluded.summary,
                        status = 'modified',
                        epoch_num = excluded.epoch_num,
                        updated_at = excluded.updated_at
                    """,
                    (session_id, fp[:180], Path(fp).name[:80], epoch_num, now),
                )
                surface_added += 1

        # 5. Record active objective in working_surface
        if objective.strip():
            con.execute(
                """
                INSERT INTO working_surface (session_id, kind, item_key, summary, status, epoch_num, updated_at)
                VALUES (?, 'objective', 'current', ?, 'active', ?, ?)
                ON CONFLICT(session_id, kind, item_key) DO UPDATE SET
                    summary = excluded.summary,
                    epoch_num = excluded.epoch_num,
                    updated_at = excluded.updated_at
                """,
                (session_id, objective.strip()[:200], epoch_num, now),
            )

        _run_bounded_pin_gc_in_tx(con, session_id, epoch_num, now)
        return {"pins_added": pins_added, "retired": retired, "surface_added": surface_added}

    return _run_write_tx(db_path, _persist_ck)


def _sanitize_surface_file_path(raw: str) -> str:
    """Strip shell brace-expansion, quote, and trailing delimiter artifacts from auto-captured filenames (v6.2.3)."""
    s = str(raw or "").strip()
    if not s:
        return ""
    s = s.strip(" \t\r\n'\"`{}[](),;")
    if "{" in s and "}" not in s:
        s = s.replace("{", "")
    if "}" in s and "{" not in s:
        s = s.replace("}", "")
    return s.strip()[:180]


def record_working_surface_tool(
    session_id: str,
    tool_name: str,
    tool_args: dict[str, Any],
    epoch_num: int,
    db_path: Path | None = None,
) -> None:
    """Deterministically capture edited files, commands, and subagents in PostToolUse (zero LLM effort)."""
    if not session_id or not isinstance(tool_args, dict):
        return
    tn = str(tool_name or "").lower()
    now = _now_iso()
    rows: list[tuple[str, str, str, str]] = []

    if tn in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
        fp = str(tool_args.get("Path") or tool_args.get("TargetFile") or tool_args.get("path") or "").strip()
        if fp:
            rows.append(("file", fp[:180], Path(fp).name[:80], "edited"))
    elif tn == "mcp_agy-fast_fast_apply_edits":
        edits = tool_args.get("edits")
        if isinstance(edits, list):
            for ed in edits[:8]:
                if isinstance(ed, dict) and ed.get("path"):
                    fp = str(ed["path"]).strip()
                    rows.append(("file", fp[:180], Path(fp).name[:80], "edited"))
    elif tn == "mcp_agy-fast_fast_run_checks":
        cmds = tool_args.get("commands")
        if isinstance(cmds, list):
            for c in cmds[:6]:
                cstr = str(c.get("command") or c.get("name") or "") if isinstance(c, dict) else str(c or "")
                cstr = cstr.strip()
                if cstr:
                    rows.append(("cmd", sha16(cstr)[:12], cstr[:110], "ran"))
    elif tn == "run_command":
        summary = str(tool_args.get("toolSummary") or tool_args.get("CommandLine") or "").strip()
        if summary:
            rows.append(("cmd", sha16(summary)[:12], summary[:110], "ran"))
        # BUG-05 Fix: Capture newly created/written files from shell redirects (`>`, `>>`, `tee`)
        cmdline = str(tool_args.get("CommandLine") or "")
        if cmdline:
            for m in re.finditer(r"(?:>|>>|\btee(?:\s+-a)?)\s+(['\"]?)(/[^\s'\"|;&<>]+)\1", cmdline):
                fp = m.group(2).strip()
                if not fp or fp.startswith(("/dev/", "/proc/", "/sys/")) or fp.endswith((".tmp", ".log", ".err")):
                    continue
                try:
                    if Path(fp).is_file():
                        rows.append(("file", fp[:180], Path(fp).name[:80], "shell_written"))
                except OSError:
                    pass
    elif tn in ("invoke_subagent", "swarm"):
        role = str(tool_args.get("Role") or tool_args.get("TypeName") or tool_args.get("name") or tn).strip()
        if role:
            rows.append(("subagent", role[:80], role[:100], "spawned"))

    if not rows:
        return
    def _ws_op(con: sqlite3.Connection) -> None:
        for kind, key, summary, status in rows:
            con.execute(
                """
                INSERT INTO working_surface (session_id, kind, item_key, summary, status, epoch_num, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id, kind, item_key) DO UPDATE SET
                    summary = excluded.summary,
                    status = excluded.status,
                    epoch_num = excluded.epoch_num,
                    updated_at = excluded.updated_at
                """,
                (session_id, kind, key, summary, status, epoch_num, now),
            )
        # Bound working_surface to newest MAX_WORKING_SURFACE_ROWS * 2 per session for 1,000-epoch O(1) size
        con.execute(
            """
            DELETE FROM working_surface
            WHERE session_id = ? AND kind != 'objective' AND rowid NOT IN (
                SELECT rowid FROM working_surface WHERE session_id = ? ORDER BY updated_at DESC LIMIT ?
            )
            """,
            (session_id, session_id, MAX_WORKING_SURFACE_ROWS * 2),
        )

    _run_write_tx(db_path, _ws_op)


def resolve_pin(
    session_id: str,
    span_sha: str,
    resolved_by: str,
    db_path: Path | None = None,
) -> bool:
    if not session_id or not span_sha or not resolved_by:
        return False

    def _op(con: sqlite3.Connection) -> bool:
        cur = con.execute(
            """
            UPDATE active_pins
            SET resolved_by = ?, updated_at = ?
            WHERE session_id = ? AND span_sha = ? AND resolved_by IS NULL
            """,
            (resolved_by[:180], _now_iso(), session_id, span_sha),
        )
        return cur.rowcount > 0

    return _run_write_tx(db_path, _op)


def register_pointer(
    session_id: str,
    kind: str,
    ref_id: str,
    label: str,
    epoch_num: int,
    verified_ok: bool = True,
    db_path: Path | None = None,
) -> str:
    h = sha16(f"{kind}:{ref_id}")

    def _op(con: sqlite3.Connection) -> str:
        con.execute(
            """
            INSERT INTO store_pointers
                (session_id, sha16, kind, ref_id, label, epoch_created, verified_ok, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id, sha16) DO UPDATE SET
                label = excluded.label,
                epoch_created = MAX(store_pointers.epoch_created, excluded.epoch_created),
                verified_ok = excluded.verified_ok
            """,
            (session_id, h, kind[:32], ref_id[:160], label[:140], epoch_num, 1 if verified_ok else 0, _now_iso()),
        )
        return h

    return _run_write_tx(db_path, _op)


def record_epoch(
    session_id: str,
    epoch_num: int,
    pre_tokens: int = 0,
    checkpoint_ref: str = "",
    k_pointer_ref: str = "",
    loss_pct: float = 0.0,
    db_path: Path | None = None,
) -> dict[str, Any]:
    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        active_p = int(
            con.execute(
                "SELECT COUNT(*) FROM active_pins WHERE session_id=? AND pclass='P' AND resolved_by IS NULL AND superseded_by IS NULL",
                (session_id,),
            ).fetchone()[0]
        )
        resolved = int(
            con.execute(
                "SELECT COUNT(*) FROM active_pins WHERE session_id=? AND (resolved_by IS NOT NULL OR superseded_by IS NOT NULL)",
                (session_id,),
            ).fetchone()[0]
        )
        con.execute(
            """
            INSERT INTO epoch_ledger
                (session_id, epoch_num, pre_tokens, checkpoint_ref, active_p_count, resolved_count, k_pointer_ref, loss_pct, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id, epoch_num) DO UPDATE SET
                pre_tokens = CASE WHEN excluded.pre_tokens > 0 THEN excluded.pre_tokens ELSE epoch_ledger.pre_tokens END,
                checkpoint_ref = CASE WHEN excluded.checkpoint_ref != '' THEN excluded.checkpoint_ref ELSE epoch_ledger.checkpoint_ref END,
                active_p_count = excluded.active_p_count,
                resolved_count = excluded.resolved_count,
                k_pointer_ref = CASE WHEN excluded.k_pointer_ref != '' THEN excluded.k_pointer_ref ELSE epoch_ledger.k_pointer_ref END,
                loss_pct = excluded.loss_pct
            """,
            (session_id, epoch_num, int(pre_tokens), checkpoint_ref[:160], active_p, resolved, k_pointer_ref[:160], float(loss_pct), _now_iso()),
        )
        return {"epoch_num": epoch_num, "active_p_count": active_p, "resolved_count": resolved, "loss_pct": float(loss_pct)}

    return _run_write_tx(db_path, _op)


def list_open_pins(
    session_id: str,
    pclass: str = "P",
    limit: int = MAX_ACTIVE_P_RENDER,
    db_path: Path | None = None,
    stratified: bool = True,
) -> list[dict[str, Any]]:
    """List open pins strictly scoped to `session_id`.

    Fix 1 (v5.0 Stratified RAM Quotas): When `pclass == 'P'` and `stratified=True`, NEVER allow
    flat `ORDER BY score DESC` to let Tier-3 `decision.checkpoint` pins starve Tier-1 operator authority:
      - Tier 1 (`boundary.hard-ban`, `operator.rejection`, `ruling.operator-verbatim`): guaranteed >= 4 slots
        (+ absorbs any unused Tier 2/3 slots), newest-first (`last_seen_epoch DESC, step_index DESC`).
      - Tier 2 (`bug.open-checkpoint`, `demand.open-queue`): >= 2 slots.
      - Tier 3 (`decision.checkpoint` and other P): capped STRICTLY <= 2 slots (or <= limit when limit > 30), LAST.
    """
    lim = max(1, int(limit))
    con = _connect(db_path)
    try:
        fetch_lim = max(lim * 4, 80) if (stratified and pclass == "P") else lim
        rows = con.execute(
            """
            SELECT span_sha, pclass, family, text, why, score, step_index, epoch_created, last_seen_epoch, heal_count
            FROM active_pins
            WHERE session_id = ? AND pclass = ? AND resolved_by IS NULL AND superseded_by IS NULL
            ORDER BY last_seen_epoch DESC, step_index DESC, score DESC
            LIMIT ?
            """,
            (session_id, pclass, fetch_lim),
        ).fetchall()
        led_row = con.execute(
            "SELECT MAX(epoch_num) FROM epoch_ledger WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        max_ledger_ep = int(led_row[0] or 0) if led_row and led_row[0] is not None else 0
    finally:
        con.close()

    items: list[dict[str, Any]] = []
    for r in rows:
        item = {
            "span_sha": r[0],
            "pclass": r[1],
            "family": r[2],
            "text": r[3],
            "why": r[4],
            "score": r[5],
            "step_index": r[6],
            "epoch_created": r[7],
            "last_seen_epoch": r[8],
            "heal_count": r[9],
        }
        item["integrity_ok"] = verify_pin_integrity(item)
        items.append(item)

    if not stratified or pclass != "P":
        items.sort(key=lambda x: (x["score"], x["last_seen_epoch"], x["step_index"]), reverse=True)
        return items[:lim]

    # Partition into strict priority tiers.
    # ES-BUG-01 Fix: Recency buckets relative to current session epoch (`ACTIVE <=4`, `WARM 5..12`, `LEGACY >12`)
    # prevent ancient 2-hit zombie bans from permanently starving fresh operator bans/rulings on 50+-epoch sessions,
    # while preserving same-bucket score ordering and the +0.04 active-epoch boost.
    max_t1_ep = max((int(x["last_seen_epoch"]) for x in items if x["family"] in TIER1_OPERATOR_FAMILIES), default=0)
    cur_ep = max(max_t1_ep, max_ledger_ep)

    def _t1_bucket(x: dict[str, Any]) -> int:
        age = max(0, cur_ep - int(x["last_seen_epoch"]))
        if age <= 4:
            return 2  # ACTIVE
        if age <= 12:
            return 1  # WARM
        return 0  # LEGACY

    t1 = sorted(
        [x for x in items if x["family"] in TIER1_OPERATOR_FAMILIES],
        key=lambda x: (
            _t1_bucket(x),
            round(float(x["score"]) + (0.04 if int(x["last_seen_epoch"]) >= max(0, max_t1_ep - 1) else 0.0), 4),
            x["last_seen_epoch"],
            x["step_index"],
        ),
        reverse=True,
    )
    t2 = sorted(
        [x for x in items if x["family"] in TIER2_BLOCKER_FAMILIES],
        key=lambda x: (x["score"], x["last_seen_epoch"], x["step_index"]),
        reverse=True,
    )
    t3 = sorted(
        [x for x in items if x["family"] not in TIER1_OPERATOR_FAMILIES and x["family"] not in TIER2_BLOCKER_FAMILIES],
        key=lambda x: (x["last_seen_epoch"], x["step_index"], x["score"]),
        reverse=True,
    )

    # When callers request full audit listing (limit >= 50), return ALL pins in strict tier order without dropping Tier 3
    if lim >= 50:
        return (t1 + t2 + t3)[:lim]

    # Stratified RAM quotas for injection (Fix 1.1):
    #   - Tier 1 (Operator Authority): guaranteed >= 4 slots AND absorbs all non-Tier-2 slots first!
    #   - Tier 2 (Active Blockers): guaranteed >= 2 slots when blockers exist.
    #   - Tier 3 (Background History / decision.checkpoint): remaining slots ONLY, capped strictly <= 2!
    t2_reserve = min(len(t2), 2) if lim >= 6 else min(len(t2), 1)
    t1_take = min(len(t1), max(4, lim - t2_reserve))
    rem_after_t1 = max(0, lim - t1_take)
    t2_take = min(len(t2), rem_after_t1)
    rem_after_t2 = max(0, lim - t1_take - t2_take)
    t3_cap = 2 if lim >= 5 else (1 if lim >= 3 else 0)
    t3_take = min(len(t3), min(t3_cap, rem_after_t2))
    selected = t1[:t1_take] + t2[:t2_take] + t3[:t3_take]
    return selected[:lim]


def render_working_surface_block(
    session_id: str,
    max_chars: int = 620,
    db_path: Path | None = None,
) -> str:
    """Render deterministic W-class working surface (edited files, recent runs, subagents),
    pruning deleted absolute file paths so post-reset wakeups never cite non-existent files (BUG-05)."""
    con = _connect(db_path)
    try:
        raw_files = con.execute(
            "SELECT item_key, status FROM working_surface WHERE session_id=? AND kind='file' ORDER BY updated_at DESC LIMIT 18",
            (session_id,),
        ).fetchall()
        files: list[tuple[str, str]] = []
        dead_keys: list[str] = []
        for k, st in raw_files:
            ks = str(k or "")
            if ks.startswith("/"):
                try:
                    p = Path(ks)
                    if not p.exists() and (p.suffix or not p.parent.exists()):
                        dead_keys.append(ks)
                        continue
                except OSError:
                    pass
            files.append((ks, str(st or "")))
            if len(files) >= 6:
                break
        if dead_keys:
            try:
                for dk in dead_keys:
                    con.execute(
                        "DELETE FROM working_surface WHERE session_id=? AND kind='file' AND item_key=?",
                        (session_id, dk),
                    )
                con.commit()
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_core] render_working_surface_block: {type(_exc).__name__}: {_exc}\n")
        cmds = con.execute(
            "SELECT summary FROM working_surface WHERE session_id=? AND kind='cmd' ORDER BY updated_at DESC LIMIT 3",
            (session_id,),
        ).fetchall()
        subs = con.execute(
            "SELECT item_key FROM working_surface WHERE session_id=? AND kind='subagent' ORDER BY updated_at DESC LIMIT 3",
            (session_id,),
        ).fetchall()
    finally:
        con.close()
    if not files and not cmds and not subs:
        return ""
    lines = ["[WORKING-SURFACE (auto-captured PostToolUse)]"]
    if files:
        lines.append("- files: " + ", ".join(f"{Path(_sanitize_surface_file_path(k) or k).name} ({st})" for k, st in files))
    if cmds:
        lines.append("- recent_runs: " + " | ".join(c[0][:65] for c in cmds))
    if subs:
        lines.append("- subagents: " + ", ".join(s[0] for s in subs))
    return "\n".join(lines)[:max_chars]


def render_active_pins_block(
    session_id: str,
    epoch_num: int,
    max_chars: int = 1650,
    db_path: Path | None = None,
) -> str:
    """Render stratified integrity-checked P-pins (Tier-1 Operator Authority FIRST) + O(1) K-pointer rollup."""
    p_pins = list_open_pins(session_id, pclass="P", limit=MAX_ACTIVE_P_RENDER, db_path=db_path, stratified=True)
    con = _connect(db_path)
    try:
        total_p = int(
            con.execute(
                "SELECT COUNT(*) FROM active_pins WHERE session_id=? AND pclass='P' AND resolved_by IS NULL AND superseded_by IS NULL",
                (session_id,),
            ).fetchone()[0]
        )
        total_epochs = int(
            con.execute(
                "SELECT COUNT(*) FROM epoch_ledger WHERE session_id=?",
                (session_id,),
            ).fetchone()[0]
        )
        recent_ptrs = con.execute(
            """
            SELECT kind, ref_id, label, epoch_created, verified_ok
            FROM store_pointers
            WHERE session_id=? AND epoch_created >= ?
            ORDER BY epoch_created DESC, created_at DESC LIMIT ?
            """,
            (session_id, max(0, epoch_num - RECENT_EPOCH_POINTERS), RECENT_EPOCH_POINTERS),
        ).fetchall()
        archived_ptrs = int(
            con.execute(
                "SELECT COUNT(*) FROM store_pointers WHERE session_id=? AND epoch_created < ?",
                (session_id, max(0, epoch_num - RECENT_EPOCH_POINTERS)),
            ).fetchone()[0]
        )
    finally:
        con.close()

    if not p_pins and not recent_ptrs:
        return ""

    bad_integrity = [p["span_sha"] for p in p_pins if not p["integrity_ok"]]
    lines = [
        f"[EPOCH-PINS epoch=#{epoch_num} | open_P={total_p} | ledger_epochs={total_epochs}"
        + (f" | PIN_INTEGRITY_FAILED={','.join(bad_integrity)}" if bad_integrity else " | integrity=OK")
        + "]"
    ]
    k_line = ""
    if recent_ptrs or archived_ptrs > 0:
        ptr_bits = [
            f"{k}://{ref} ({'ok' if ok else 'POINTER_DANGLING'})"
            for (k, ref, _lbl, _ep, ok) in recent_ptrs
        ]
        if archived_ptrs > 0:
            ptr_bits.append(f"epoch-archive://{session_id[:8]} ({archived_ptrs} older K-ptrs via tdai_recall)")
        k_line = "K-POINTERS: " + " | ".join(ptr_bits)

    reserve = (len(k_line) + 2) if k_line else 0
    pin_budget = max(320, max_chars - reserve)
    used = len(lines[0])
    shown = 0
    valid_pins = [p for p in p_pins if p["integrity_ok"]][:MAX_ACTIVE_P_RENDER]
    # Compact per-row cap with sentence/word-boundary trimming so pins NEVER slice mid-word (D-H4)
    per_pin_text_cap = 115 if len(valid_pins) >= 8 else 135
    for p in valid_pins:
        p_txt = trim_at_sentence_boundary(str(p["text"]), per_pin_text_cap)
        row = f"- [P:{p['family']}|sha={p['span_sha'][:8]}|step={p['step_index']}] {p_txt}"
        if used + len(row) + 1 > pin_budget:
            if shown >= min(4, len(valid_pins)):
                break
            if used + len(row) + 1 > max_chars - reserve:
                break
        lines.append(row)
        used += len(row) + 1
        shown += 1
    if total_p > shown:
        tail = f"- (+{total_p - shown} older P-pins archived in epoch_continuity.sqlite)"
        if used + len(tail) + 1 <= max_chars - reserve:
            lines.append(tail)
            used += len(tail) + 1
    if k_line:
        if used + len(k_line) + 1 <= max_chars:
            lines.append(k_line)
        else:
            lines.append(trim_at_sentence_boundary(k_line, max(60, max_chars - used - 1)))

    return "\n".join(lines)


def _parse_iso_age_sec(iso_ts: str) -> float | None:
    s = (iso_ts or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_core] _parse_iso_age_sec: {type(_exc).__name__}: {_exc}\n")
        return None


def get_working_surface_files(
    session_id: str,
    limit: int = 24,
    db_path: Path | None = None,
) -> list[str]:
    """Return newest auto-captured file paths from SQLite WAL working_surface (<2ms)."""
    if not session_id:
        return []
    con = _connect(db_path)
    try:
        rows = con.execute(
            "SELECT item_key FROM working_surface WHERE session_id=? AND kind='file' ORDER BY updated_at DESC LIMIT ?",
            (session_id, max(1, int(limit))),
        ).fetchall()
        return [str(r[0]) for r in rows if r and r[0]]
    except Exception:
        return []
    finally:
        con.close()


# ── EPOCH SEAL v7.0 L1: Local Read-Only Brain-4 Semantica Adapter (<8ms, 0 network I/O) ──

_SEMANTICA_GENERIC_WORKSPACES = frozenset({"", "default", "no-workspace", "shared_workspace", "shared-workspace", "workspace"})


def _semantica_graphs_root(graphs_root: Path | str | None = None) -> Path:
    if graphs_root is not None and str(graphs_root).strip():
        return Path(graphs_root).expanduser()
    env_r = os.environ.get("AGY_CONTEXT_GRAPHS_ROOT", "").strip()
    if env_r:
        return Path(env_r).expanduser()
    return DEFAULT_CONTEXT_GRAPHS_ROOT


def resolve_fork_lineage_sessions(
    session_id: str,
    transcript_path: str = "",
    brain_roots: list[Path] | None = None,
) -> list[str]:
    """Resolve trusted on-disk fork ancestor session IDs (<1ms local I/O) so native Antigravity
    forks automatically retain parent PROVISIONAL visibility in Slot 1e & EpochSealCard."""
    sid = str(session_id or "").strip()
    if not sid:
        return []
    lineage: list[str] = [sid]
    roots: list[Path] = []
    if brain_roots is not None:
        roots.extend(Path(r).expanduser() for r in brain_roots)
    else:
        env_b = os.environ.get("AGY_BRAIN_ROOT", "").strip()
        if env_b:
            roots.append(Path(env_b).expanduser())
        if transcript_path:
            try:
                tp = Path(transcript_path).expanduser().resolve()
                # .../<brain>/<conv_id>/.system_generated/logs/transcript.jsonl -> parent^3 is <brain>
                if tp.parent.name == "logs" and tp.parent.parent.name == ".system_generated":
                    roots.append(tp.parent.parent.parent.parent)
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_core] resolve_fork_lineage_sessions: {type(_exc).__name__}: {_exc}\n")
        roots.append(Path.home() / ".gemini" / "antigravity" / "brain")
        roots.append(Path.home() / ".gemini" / "antigravity-cli" / "brain")
        roots.append(Path.home() / ".gemini" / "antigravity-ide" / "brain")

    cur = sid
    seen: set[str] = {sid}
    for _ in range(5):
        parent_id = ""
        for r in roots:
            cdir = r / cur
            if not cdir.is_dir():
                continue
            for rel in ("fork_parent.json", ".system_generated/fork_parent.json"):
                mp = cdir / rel
                if mp.is_file():
                    try:
                        mobj = json.loads(mp.read_text(encoding="utf-8"))
                        if isinstance(mobj, dict):
                            parent_id = str(
                                mobj.get("parent_conversation_id") or mobj.get("fork_parent_id") or ""
                            ).strip()
                            break
                    except Exception as _exc:
                        sys.stderr.write(f"[epochseal_continuity_core] resolve_fork_lineage_sessions: {type(_exc).__name__}: {_exc}\n")
            if parent_id:
                break
        if not parent_id or parent_id in seen or any(c in parent_id for c in ("/", "\\", "..")):
            break
        seen.add(parent_id)
        lineage.append(parent_id)
        cur = parent_id
    return lineage


def _norm_semantica_slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", (raw or "").strip().lower()).strip("-")


def _resolve_semantica_project(
    project: str = "",
    working_files: list[str] | None = None,
    graphs_root: Path | str | None = None,
) -> tuple[str, str]:
    """Resolve active Brain-4 Semantica project slug via `<root>/_registry.json` (<1ms local file I/O).
    Returns `(project_slug, error_token)` where `error_token` is non-empty ONLY on corrupt registry JSON."""
    root = _semantica_graphs_root(graphs_root)
    reg_path = root / "_registry.json"
    p_norm = _norm_semantica_slug(project)
    wfiles = [str(f) for f in (working_files or []) if str(f).strip()]
    projects_map: dict[str, Any] = {}

    if reg_path.is_file():
        try:
            reg = json.loads(reg_path.read_text(encoding="utf-8"))
            if not isinstance(reg, dict) or not isinstance(reg.get("projects"), dict):
                return ("", f"ES_SEMANTICA_REGISTRY_CORRUPT:{reg_path}")
            projects_map = reg["projects"]
        except Exception:
            return ("", f"ES_SEMANTICA_REGISTRY_CORRUPT:{reg_path}")

    # 1. Exact project slug match in registry
    if p_norm and p_norm not in _SEMANTICA_GENERIC_WORKSPACES and p_norm in projects_map:
        return (p_norm, "")

    # 2. Match repo/workspace segment in working_files against registered non-failure project slugs
    non_fail_slugs = sorted(
        [s for s in projects_map.keys() if not s.endswith("-failures")],
        key=len,
        reverse=True,
    )
    if wfiles and non_fail_slugs:
        joined_paths = "\n".join(wfiles).lower().replace("_", "-")
        for slug in non_fail_slugs:
            if f"/{slug}/" in joined_paths or joined_paths.endswith(f"/{slug}") or slug in joined_paths:
                return (slug, "")

    # 3. Prefix/alias match on non-generic project hint
    if p_norm and p_norm not in _SEMANTICA_GENERIC_WORKSPACES and non_fail_slugs:
        for slug in non_fail_slugs:
            if p_norm in slug or slug in p_norm:
                return (slug, "")

    # 4. Direct project directory fallback (for isolated fixtures without _registry.json)
    if p_norm and p_norm not in _SEMANTICA_GENERIC_WORKSPACES:
        pdir = root / p_norm
        if (pdir / "lifecycle_state.json").is_file() or (pdir / "_invariants_index.json").is_file():
            return (p_norm, "")

    return ("", "")


_SEMANTICA_PROJ_CACHE: dict[tuple[str, int, int, int, int], tuple[dict[str, Any] | None, str]] = {}


def _load_semantica_project_data(
    project: str,
    graphs_root: Path | str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Read ONLY `_invariants_index.json` / `lifecycle_state.json` (never full graph JSON, 0 network I/O).
    Fails loud with `ES_SEMANTICA_STORE_CORRUPT:<path>` on malformed JSON."""
    root = _semantica_graphs_root(graphs_root)
    pdir = root / project
    idx_path = pdir / "_invariants_index.json"
    lc_path = pdir / "lifecycle_state.json"

    lc_stat = lc_path.stat() if lc_path.is_file() else None
    idx_stat = idx_path.stat() if idx_path.is_file() else None
    cache_key = (
        str(pdir),
        lc_stat.st_mtime_ns if lc_stat else 0,
        lc_stat.st_size if lc_stat else 0,
        idx_stat.st_mtime_ns if idx_stat else 0,
        idx_stat.st_size if idx_stat else 0,
    )
    cached = _SEMANTICA_PROJ_CACHE.get(cache_key)
    if cached is not None:
        return cached

    def _memo(res: tuple[dict[str, Any] | None, str]) -> tuple[dict[str, Any] | None, str]:
        if len(_SEMANTICA_PROJ_CACHE) > 64:
            _SEMANTICA_PROJ_CACHE.clear()
        _SEMANTICA_PROJ_CACHE[cache_key] = res
        return res

    lc_exists = lc_stat is not None
    lc_mtime_ms = int(lc_stat.st_mtime * 1000) if lc_stat else 0

    idx_obj: dict[str, Any] | None = None
    idx_corrupt = False
    if idx_stat is not None:
        try:
            raw_idx = json.loads(idx_path.read_text(encoding="utf-8"))
            if isinstance(raw_idx, dict):
                idx_obj = raw_idx
            else:
                idx_corrupt = True
        except Exception:
            idx_corrupt = True

    idx_fresh = bool(
        idx_obj is not None
        and (not lc_exists or int(idx_obj.get("lifecycle_mtime_ms") or 0) >= (lc_mtime_ms - 5))
    )

    # Ultra-fast path (<2ms on 500+ decision graphs): fresh index with 0 open provisionals
    if idx_fresh and idx_obj is not None and int(idx_obj.get("provisional_total") or 0) == 0:
        invs = idx_obj.get("mechanical_invariants")
        return _memo((
            {
                "project": project,
                "lifecycle_mtime_ms": int(idx_obj.get("lifecycle_mtime_ms") or lc_mtime_ms),
                "counts": {
                    "SEALED": int(idx_obj.get("sealed_total") or 0),
                    "PROVISIONAL": 0,
                    "OVERRIDDEN": int(idx_obj.get("overridden_total") or 0),
                },
                "invariants": invs if isinstance(invs, list) else [],
                "provisionals": [],
            },
            "",
        ))

    if not lc_exists:
        if idx_corrupt:
            return (None, f"ES_SEMANTICA_STORE_CORRUPT:{idx_path}")
        if idx_obj is not None:
            invs = idx_obj.get("mechanical_invariants")
            return _memo((
                {
                    "project": project,
                    "lifecycle_mtime_ms": int(idx_obj.get("lifecycle_mtime_ms") or 0),
                    "counts": {
                        "SEALED": int(idx_obj.get("sealed_total") or 0),
                        "PROVISIONAL": int(idx_obj.get("provisional_total") or 0),
                        "OVERRIDDEN": int(idx_obj.get("overridden_total") or 0),
                    },
                    "invariants": invs if isinstance(invs, list) else [],
                    "provisionals": [],
                },
                "",
            ))
        return (None, "")

    try:
        lc_obj = json.loads(lc_path.read_text(encoding="utf-8"))
    except Exception:
        return (None, f"ES_SEMANTICA_STORE_CORRUPT:{lc_path}")

    if not isinstance(lc_obj, dict) or not isinstance(lc_obj.get("decisions"), dict):
        return (None, f"ES_SEMANTICA_STORE_CORRUPT:{lc_path}")

    decisions = lc_obj["decisions"]
    sealed_cnt = 0
    prov_cnt = 0
    over_cnt = 0
    provisionals: list[dict[str, Any]] = []
    synthesized_invs: list[dict[str, Any]] = []

    for did, rec in decisions.items():
        if not isinstance(rec, dict):
            continue
        lc = str(rec.get("lifecycle") or "SEALED").upper()
        if lc == "SEALED":
            sealed_cnt += 1
            wt = str(rec.get("weight_tier") or "W3").upper()
            if wt in ("W5", "W4") and not (idx_fresh and idx_obj is not None):
                bsyms = rec.get("bound_symbols") if isinstance(rec.get("bound_symbols"), list) else []
                fnames = sorted({str(s).split("::", 1)[0].split("/")[-1] for s in bsyms if str(s).strip()})
                synthesized_invs.append(
                    {
                        "decision_id": str(rec.get("decision_id") or did),
                        "canonical_key": str(rec.get("canonical_key") or rec.get("decision_id") or did),
                        "weight_tier": wt,
                        "files": fnames,
                        "bound_symbols": bsyms,
                        "invariant_expr": str(rec.get("invariant_expr") or ""),
                    }
                )
        elif lc == "PROVISIONAL":
            prov_cnt += 1
            provisionals.append(
                {
                    "decision_id": str(rec.get("decision_id") or did),
                    "canonical_key": str(rec.get("canonical_key") or rec.get("decision_id") or did),
                    "creator_session": str(rec.get("creator_session") or ""),
                    "weight_tier": str(rec.get("weight_tier") or "W3").upper(),
                    "grace_expires_at": str(rec.get("grace_expires_at") or ""),
                }
            )
        elif lc == "OVERRIDDEN":
            over_cnt += 1

    invs_final = (
        idx_obj.get("mechanical_invariants")
        if (idx_fresh and idx_obj is not None and isinstance(idx_obj.get("mechanical_invariants"), list))
        else synthesized_invs
    )
    return _memo((
        {
            "project": project,
            "lifecycle_mtime_ms": lc_mtime_ms,
            "counts": {"SEALED": sealed_cnt, "PROVISIONAL": prov_cnt, "OVERRIDDEN": over_cnt},
            "invariants": invs_final,
            "provisionals": provisionals,
        },
        "",
    ))


def _rank_semantica_invariants(
    invariants: list[dict[str, Any]],
    working_files: list[str] | None = None,
    limit: int = 4,
) -> list[dict[str, Any]]:
    """Intersect SEALED W5/W4 bound_symbols with working_files basenames (W5 > W4, hit_count desc)."""
    wf_names = {Path(f).name.lower() for f in (working_files or []) if str(f).strip()}
    scored: list[tuple[int, int, str, dict[str, Any]]] = []
    fallback_w5: list[dict[str, Any]] = []
    for inv in invariants:
        if not isinstance(inv, dict):
            continue
        wt = str(inv.get("weight_tier") or "W3").upper()
        if wt not in ("W5", "W4"):
            continue
        if wt == "W5" and len(fallback_w5) < limit:
            fallback_w5.append(inv)
        if not wf_names:
            continue
        inv_files = {str(x).split("/")[-1].lower() for x in (inv.get("files") or []) if str(x).strip()}
        for bs in (inv.get("bound_symbols") or []):
            head = str(bs).split("::", 1)[0].split("/")[-1].lower()
            if head:
                inv_files.add(head)
        hits = len(inv_files & wf_names)
        if hits > 0:
            wt_rank = 2 if wt == "W5" else 1
            key_s = str(inv.get("canonical_key") or inv.get("decision_id") or "")
            scored.append((wt_rank, hits, key_s, inv))
    if scored:
        scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
        return [t[3] for t in scored[:limit]]
    return fallback_w5[: min(3, limit)]


def snapshot_semantica_pointers(
    session_id: str,
    project: str = "",
    working_files: list[str] | None = None,
    graphs_root: Path | str | None = None,
    lineage_sessions: list[str] | None = None,
) -> dict[str, Any]:
    """Compile a <=450B pointer-only Brain-4 slice for EpochSealCard (0 network I/O, <8ms)."""
    proj, reg_err = _resolve_semantica_project(project=project, working_files=working_files, graphs_root=graphs_root)
    if reg_err:
        code, _, pth = reg_err.partition(":")
        return {"schema": "epoch_seal_card_semantica_brain4_v1", "error": code, "path": pth}
    if not proj:
        return {}

    data, err = _load_semantica_project_data(proj, graphs_root=graphs_root)
    if err:
        code, _, pth = err.partition(":")
        return {"schema": "epoch_seal_card_semantica_brain4_v1", "project": proj, "error": code, "path": pth}
    if not data:
        return {}

    accepted = {str(session_id).strip()} if session_id else set()
    for ls in (lineage_sessions or []):
        if str(ls).strip():
            accepted.add(str(ls).strip())

    prov_ids = [
        str(p["decision_id"])
        for p in (data.get("provisionals") or [])
        if p.get("decision_id") and (not accepted or str(p.get("creator_session") or "") in accepted)
    ]
    matched_invs = _rank_semantica_invariants(data.get("invariants") or [], working_files=working_files, limit=4)
    w5_keys = [
        str(inv.get("canonical_key") or inv.get("decision_id") or "")[:36]
        for inv in matched_invs
        if inv.get("canonical_key") or inv.get("decision_id")
    ]

    snap: dict[str, Any] = {
        "schema": "epoch_seal_card_semantica_brain4_v1",
        "project": proj,
        "lifecycle_mtime_ms": int(data.get("lifecycle_mtime_ms") or 0),
        "counts": data["counts"],
        "session_provisional_ids": prov_ids[:8],
        "bound_w5_keys": w5_keys[:4],
    }
    # Guarantee <= SEMANTICA_CARD_SLICE_BYTES (450B) by trimming bound_w5_keys first, never dropping open provisionals
    while len(json.dumps(snap, ensure_ascii=False).encode("utf-8")) > SEMANTICA_CARD_SLICE_BYTES and snap["bound_w5_keys"]:
        snap["bound_w5_keys"].pop()
    while len(json.dumps(snap, ensure_ascii=False).encode("utf-8")) > SEMANTICA_CARD_SLICE_BYTES and len(snap["session_provisional_ids"]) > 1:
        snap["session_provisional_ids"].pop()
    return snap


def render_semantica_swap_block(
    session_id: str,
    project: str = "",
    working_files: list[str] | None = None,
    max_chars: int = SEMANTICA_SLOT_MAX_CHARS,
    graphs_root: Path | str | None = None,
    lineage_sessions: list[str] | None = None,
) -> str:
    """Render bounded Slot 1e (`<=650 chars`, `<8ms` local file I/O) with file-matched W5 keys and ALL open PROVISIONAL IDs."""
    proj, reg_err = _resolve_semantica_project(project=project, working_files=working_files, graphs_root=graphs_root)
    if reg_err:
        return f"1e) BRAIN-4 SWAP CACHE (Semantica):\n[{reg_err}]"[:max_chars]
    if not proj:
        return ""

    data, err = _load_semantica_project_data(proj, graphs_root=graphs_root)
    if err:
        return f"1e) BRAIN-4 SWAP CACHE (Semantica):\n[{err}]"[:max_chars]
    if not data:
        return ""

    accepted = {str(session_id).strip()} if session_id else set()
    for ls in (lineage_sessions or []):
        if str(ls).strip():
            accepted.add(str(ls).strip())

    prov_ids = [
        str(p["decision_id"])
        for p in (data.get("provisionals") or [])
        if p.get("decision_id") and (not accepted or str(p.get("creator_session") or "") in accepted)
    ]
    matched_invs = _rank_semantica_invariants(data.get("invariants") or [], working_files=working_files, limit=4)
    cnts = data["counts"]

    hdr = "1e) BRAIN-4 SWAP CACHE (Semantica — RO Swap):"
    graph_ln = f"- graph: semantica://{proj} | SEALED={cnts['SEALED']} PROV={cnts['PROVISIONAL']} OVERRIDDEN={cnts['OVERRIDDEN']}"
    query_ln = f'- query: semantica_query_decisions(project="{proj}")'
    prov_ln = f"- open_provisional: {', '.join(prov_ids)}" if prov_ids else ""

    # Mandatory lines (header + graph + ALL open provisionals + query pointer) are budgeted FIRST so open PROVISIONAL IDs never clip!
    base_lines = [hdr, graph_ln]
    if prov_ln:
        base_lines.append(prov_ln)
    base_lines.append(query_ln)
    base_len = len("\n".join(base_lines))

    w5_parts: list[str] = []
    for inv in matched_invs:
        k = str(inv.get("canonical_key") or inv.get("decision_id") or "")[:36]
        expr = str(inv.get("invariant_expr") or "").strip()[:56]
        w5_parts.append(f"{k}({expr})" if expr else k)

    rem = max_chars - base_len - 16
    if w5_parts and rem > 24:
        w5_joined = "; ".join(w5_parts)
        if len(w5_joined) > rem:
            w5_joined = w5_joined[: max(12, rem - 3)].rstrip() + "..."
        out_lines = [hdr, graph_ln, f"- active_w5: {w5_joined}"]
        if prov_ln:
            out_lines.append(prov_ln)
        out_lines.append(query_ln)
        out = "\n".join(out_lines)
    else:
        out = "\n".join(base_lines)

    if len(out) > max_chars:
        out = out[:max_chars]
    return out


def audit_epoch_survival(
    session_id: str,
    epoch_num: int,
    wakeup_bundle: str,
    uncheckpointed_steps: int = 0,
    db_path: Path | None = None,
    checkpoint_age_sec: float | None = None,
    latest_prompt_truncated_untracked: bool = False,
    wakeup_tool_offset: int = 0,
    require_prior_seal: bool = True,
    seal_max_age_sec: float = 21600.0,
) -> dict[str, Any]:
    """Unforgeable multi-axis post-wakeup survival audit (v7.0 — BUG-06 + Brain-4 T5 PROVISIONAL check):
    1. Checks ALL open P-pins (never hides archived pins behind limit=6).
    2. Never lies with 0.0% on empty/broken pins (returns -1.0 / NO_PINS_UNVERIFIED).
    3. Audits section-tail truncation (catches [:N] clipping of Sections 0..5).
    4. BUG-06: Flags DEGRADED whenever `epoch_num >= 1` and NO recent `epoch_seal_cards` row exists for
       `epoch_num - 1` or `epoch_num`, OR `checkpoint_age_sec > 7200` (>2h), OR `latest_prompt_truncated_untracked`.
    5. BUG-02: Records `wakeup_tool_offset` (Turn-0 host delivery lag in tool calls).
    6. T5 Brain-4 Semantica: Compares prior seal card `semantica_brain4.session_provisional_ids` against
       `wakeup_bundle`, recording `semantica_provisional_missed` and flipping to `DEGRADED` on any drop
       or corrupt store token (`ES_SEMANTICA_STORE_CORRUPT`).
    """
    all_open = list_open_pins(session_id, pclass="P", limit=200, db_path=db_path, stratified=True)
    valid = [p for p in all_open if p["integrity_ok"]]
    corrupted = len(all_open) - len(valid)
    req_sections: list[str] = ["0) IDENTITY", "1) VERBATIM", "1b) STANDING", "2) LATEST CHECKPOINT", "5) LIVE STATE"]
    ag = get_active_goal(session_id, db_path=db_path)
    if ag and ag.get("status") == "OPEN" and ag.get("goal_line"):
        req_sections.append("0b) ACTIVE GOAL")
    missing_sections = [s for s in req_sections if s not in wakeup_bundle]
    degraded_reasons: list[str] = []
    semantica_provisional_missed = 0

    # Fetch prior seal card for BUG-06 AND T5 Brain-4 PROVISIONAL survival verification
    seal_row = None
    try:
        con_s = _connect(db_path)
        try:
            seal_row = con_s.execute(
                """
                SELECT seal_id, epoch_num, created_at, card_json
                FROM epoch_seal_cards
                WHERE session_id = ? AND epoch_num IN (?, ?)
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (session_id, int(epoch_num) - 1, int(epoch_num)),
            ).fetchone()
        finally:
            con_s.close()
    except Exception:
        seal_row = None

    # BUG-06 Axis A: Verify pre-compaction seal card actually fired for epoch_num >= 1
    if require_prior_seal and int(epoch_num) >= 1:
        if not seal_row:
            degraded_reasons.append(f"AUDIT:MISSING_PRIOR_SEAL_CARD(ep={int(epoch_num) - 1})")
        elif seal_max_age_sec > 0:
            s_age = _parse_iso_age_sec(str(seal_row[2] or ""))
            if s_age is not None and s_age > seal_max_age_sec:
                degraded_reasons.append(f"AUDIT:STALE_SEAL_CARD({int(s_age)}s)")

    # T5 Brain-4 Semantica PROVISIONAL survival check (V7 feature — strictly benched OFF in Pure V6)
    if is_semantica_v7_enabled():
        if seal_row and seal_row[3]:
            try:
                card_obj = json.loads(str(seal_row[3]))
                sem_card = card_obj.get("semantica_brain4") if isinstance(card_obj, dict) else None
                if isinstance(sem_card, dict):
                    expected_prov = [str(x) for x in (sem_card.get("session_provisional_ids") or []) if str(x).strip()]
                    missed_prov = [pid for pid in expected_prov if pid not in wakeup_bundle]
                    semantica_provisional_missed = len(missed_prov)
                    if semantica_provisional_missed > 0:
                        degraded_reasons.append(
                            f"AUDIT:SEMANTICA_PROVISIONAL_MISSED({semantica_provisional_missed}:{','.join(missed_prov[:4])})"
                        )
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_core] audit_epoch_survival: {type(_exc).__name__}: {_exc}\n")
        if "ES_SEMANTICA_STORE_CORRUPT" in wakeup_bundle or "ES_SEMANTICA_REGISTRY_CORRUPT" in wakeup_bundle:
            degraded_reasons.append("AUDIT:SEMANTICA_STORE_CORRUPT")

    # BUG-06 Axis B: Flag stale checkpoints (> 2h)
    if checkpoint_age_sec is not None and float(checkpoint_age_sec) > 7200.0:
        degraded_reasons.append(f"AUDIT:STALE_CHECKPOINT({int(checkpoint_age_sec)}s)")

    # BUG-06 Axis C: Flag untracked latest-prompt truncation
    if latest_prompt_truncated_untracked:
        degraded_reasons.append("AUDIT:UNTRACKED_PROMPT_TRUNCATION")

    all_issues = list(missing_sections) + degraded_reasons
    now = _now_iso()

    if not valid:
        loss_val = -1.0 if (corrupted == 0 and not degraded_reasons) else (100.0 if corrupted > 0 else 10.0)
        status_str = "DEGRADED" if degraded_reasons else ("NO_PINS_UNVERIFIED" if corrupted == 0 else "INTEGRITY_CORRUPTED")
        record_epoch(session_id, epoch_num, loss_pct=loss_val, db_path=db_path)
        _persist_survival_audit(
            session_id, epoch_num, len(all_open), 0, 0, corrupted,
            all_issues, uncheckpointed_steps, loss_val, status_str, now,
            wakeup_tool_offset=wakeup_tool_offset,
            semantica_provisional_missed=semantica_provisional_missed,
            db_path=db_path,
        )
        return {
            "schema": "EpochSurvivalAudit.v2",
            "session_id": session_id,
            "epoch_num": int(epoch_num),
            "status": status_str,
            "total_open_p": len(all_open),
            "corrupted_p": corrupted,
            "in_ram": 0,
            "archived_on_wal": 0,
            "missing_sections": all_issues,
            "degraded_reasons": degraded_reasons,
            "wakeup_tool_offset": int(wakeup_tool_offset),
            "semantica_provisional_missed": int(semantica_provisional_missed),
            "uncheckpointed_steps": int(uncheckpointed_steps),
            "loss_pct": loss_val,
            "structural_loss_pct": loss_val,
        }

    # Audit against the exact stratified RAM injection target rendered by render_active_pins_block
    strat_top = [p for p in list_open_pins(session_id, pclass="P", limit=MAX_ACTIVE_P_RENDER, db_path=db_path, stratified=True) if p["integrity_ok"]][:6]
    top_rendered_budget = strat_top or valid[: min(6, len(valid))]
    in_ram_top = sum(1 for p in top_rendered_budget if p["span_sha"][:8] in wakeup_bundle)
    in_ram_all = sum(1 for p in valid if p["span_sha"][:8] in wakeup_bundle)
    tier1_valid = [p for p in valid if p["family"] in TIER1_OPERATOR_FAMILIES][:6]
    tier1_in_ram = sum(1 for p in tier1_valid if p["span_sha"][:8] in wakeup_bundle)
    archived_on_wal = max(0, len(valid) - in_ram_all)
    # Effective loss penalizes missing top pins, missing Tier-1 bans, corrupted SHAs, clipped sections, AND BUG-06/T5 failures!
    top_miss_ratio = 1.0 - (in_ram_top / max(1, len(top_rendered_budget)))
    t1_miss_ratio = (1.0 - (tier1_in_ram / len(tier1_valid))) if tier1_valid else 0.0
    corrupt_ratio = corrupted / max(1, len(all_open))
    sec_miss_ratio = len(missing_sections) / max(1, len(req_sections))
    loss_pct = round(
        min(100.0, (max(top_miss_ratio, t1_miss_ratio) * 0.5 + corrupt_ratio * 0.3 + sec_miss_ratio * 0.2) * 100.0),
        1,
    )
    if degraded_reasons:
        loss_pct = max(loss_pct, round(min(100.0, 10.0 * len(degraded_reasons)), 1))
    status_str = "OK" if (loss_pct == 0.0 and not all_issues) else "DEGRADED"
    record_epoch(session_id, epoch_num, loss_pct=loss_pct, db_path=db_path)
    _persist_survival_audit(
        session_id, epoch_num, len(all_open), in_ram_all, archived_on_wal, corrupted,
        all_issues, uncheckpointed_steps, loss_pct, status_str, now,
        wakeup_tool_offset=wakeup_tool_offset,
        semantica_provisional_missed=semantica_provisional_missed,
        db_path=db_path,
    )
    return {
        "schema": "EpochSurvivalAudit.v2",
        "session_id": session_id,
        "epoch_num": int(epoch_num),
        "status": status_str,
        "total_open_p": len(all_open),
        "corrupted_p": corrupted,
        "in_ram": in_ram_all,
        "in_ram_top6": in_ram_top,
        "tier1_in_ram": tier1_in_ram,
        "tier1_total": len(tier1_valid),
        "archived_on_wal": archived_on_wal,
        "missing_sections": all_issues,
        "degraded_reasons": degraded_reasons,
        "wakeup_tool_offset": int(wakeup_tool_offset),
        "semantica_provisional_missed": int(semantica_provisional_missed),
        "uncheckpointed_steps": int(uncheckpointed_steps),
        "loss_pct": loss_pct,
        "structural_loss_pct": loss_pct,
    }


def _persist_survival_audit(
    session_id: str,
    epoch_num: int,
    total_open_p: int,
    in_ram_p: int,
    archived_wal_p: int,
    corrupted_p: int,
    missing_sections: list[str],
    uncheckpointed_steps: int,
    structural_loss_pct: float,
    status: str,
    audited_at: str,
    wakeup_tool_offset: int = 0,
    semantica_provisional_missed: int = 0,
    db_path: Path | None = None,
) -> None:
    def _op(con: sqlite3.Connection) -> None:
        prev = con.execute(
            "SELECT behavioral_recall_p FROM epoch_survival_audits WHERE session_id=? AND epoch_num=?",
            (session_id, int(epoch_num)),
        ).fetchone()
        beh_p = float(prev[0]) if prev is not None else -1.0
        con.execute(
            """
            INSERT INTO epoch_survival_audits (
                session_id, epoch_num, total_open_p, in_ram_p, archived_wal_p,
                corrupted_p, missing_sections_json, uncheckpointed_steps,
                structural_loss_pct, behavioral_recall_p, status, audited_at,
                wakeup_tool_offset, semantica_provisional_missed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id, epoch_num) DO UPDATE SET
                total_open_p = excluded.total_open_p,
                in_ram_p = excluded.in_ram_p,
                archived_wal_p = excluded.archived_wal_p,
                corrupted_p = excluded.corrupted_p,
                missing_sections_json = excluded.missing_sections_json,
                uncheckpointed_steps = excluded.uncheckpointed_steps,
                structural_loss_pct = excluded.structural_loss_pct,
                status = excluded.status,
                audited_at = excluded.audited_at,
                wakeup_tool_offset = excluded.wakeup_tool_offset,
                semantica_provisional_missed = excluded.semantica_provisional_missed
            """,
            (
                session_id,
                int(epoch_num),
                int(total_open_p),
                int(in_ram_p),
                int(archived_wal_p),
                int(corrupted_p),
                json.dumps(missing_sections, ensure_ascii=False),
                int(uncheckpointed_steps),
                float(structural_loss_pct),
                beh_p,
                status,
                audited_at,
                int(wakeup_tool_offset),
                int(semantica_provisional_missed),
            ),
        )

    _run_write_tx(db_path, _op)


BEHAVIORAL_RECALL_DEGRADED_THRESHOLD = 0.55


def update_behavioral_recall_audit(
    session_id: str,
    epoch_num: int,
    behavioral_recall_p: float,
    db_path: Path | None = None,
) -> bool:
    """Update Turn-1 post-wakeup independent :8090 behavioral recall score on epoch_survival_audits.

    ES-BUG-08: When 0.0 <= behavioral_recall_p < 0.55, flip audit status to DEGRADED, record
    AUDIT:LOW_BEHAVIORAL_RECALL(p=...) in missing_sections_json, and floor structural_loss_pct >= 15.0
    so low behavioral recall can NEVER hide behind a false-green status='OK'.
    """
    if not session_id:
        return False
    p_val = round(float(behavioral_recall_p), 4)

    def _op(con: sqlite3.Connection) -> bool:
        row = con.execute(
            """
            SELECT missing_sections_json, structural_loss_pct, status
            FROM epoch_survival_audits
            WHERE session_id = ? AND epoch_num = ?
            """,
            (session_id, int(epoch_num)),
        ).fetchone()
        if not row:
            return False
        try:
            issues = json.loads(row[0] or "[]")
            if not isinstance(issues, list):
                issues = []
        except Exception:
            issues = []
        issues = [str(it) for it in issues if not str(it).startswith("AUDIT:LOW_BEHAVIORAL_RECALL")]
        loss_pct = float(row[1] or 0.0)
        status = str(row[2] or "OK")
        if 0.0 <= p_val < BEHAVIORAL_RECALL_DEGRADED_THRESHOLD:
            issues.append(f"AUDIT:LOW_BEHAVIORAL_RECALL(p={p_val:.3f})")
            loss_pct = max(loss_pct, 15.0)
            # C1-V624-02: Never downgrade a higher-severity INTEGRITY_CORRUPTED audit to DEGRADED
            if status != "INTEGRITY_CORRUPTED":
                status = "DEGRADED"
            con.execute(
                "UPDATE epoch_ledger SET loss_pct = MAX(loss_pct, ?) WHERE session_id = ? AND epoch_num = ?",
                (loss_pct, session_id, int(epoch_num)),
            )
        cur = con.execute(
            """
            UPDATE epoch_survival_audits
            SET behavioral_recall_p = ?, missing_sections_json = ?, structural_loss_pct = ?,
                status = ?, audited_at = ?
            WHERE session_id = ? AND epoch_num = ?
            """,
            (
                p_val,
                json.dumps(issues, ensure_ascii=False),
                loss_pct,
                status,
                _now_iso(),
                session_id,
                int(epoch_num),
            ),
        )
        return cur.rowcount > 0

    return _run_write_tx(db_path, _op)


# ── EPOCH SEAL v4.1: Proportional Slot Allocator, EpochSealFSM, Delta Ring & MPSE Card ──

DELTA_RING_CAP = 200


@dataclass(frozen=True)
class SectionSlot:
    key: str
    marker: str
    max_chars: int
    required: bool


SECTION_SLOTS: tuple[SectionSlot, ...] = (
    SectionSlot("identity",        "0) IDENTITY",               1000, True),
    SectionSlot("active_goal",     "0b) ACTIVE GOAL",            700, True),
    SectionSlot("verbatim",        "1) VERBATIM",               4550, True),
    SectionSlot("pins",            "1b) STANDING",              1800, True),
    SectionSlot("surface",         "1c) WORKING SURFACE",        240, False),
    SectionSlot("hot_l1",          "1d) HOT-L1-WINDOW",          240, False),
    SectionSlot("semantica",       "1e) BRAIN-4 SWAP CACHE",     650, False),
    SectionSlot("checkpoint",      "2) LATEST CHECKPOINT",       400, True),
    SectionSlot("mimocode_bundle", "2b) MIMOCODE MEMORY BUNDLE", 9500, True),
    SectionSlot("l1_facts",        "3) ACTIVE TASK L1",          240, False),
    SectionSlot("threads",         "4) LATEST THREADS",          220, False),
    SectionSlot("live_state",      "5) LIVE STATE",              350, True),
)  # Demand-based allocator: core anchors keep full Pins/Verbatim (0% loss), MiMo-Code gets remaining up to 9,500 B!


def allocate_proportional_wakeup_bundle(
    header: str,
    sections: dict[str, str],
    total_cap: int = 13600,
) -> str:
    """Hard disjoint per-section slot allocator guaranteeing Section 5 (LIVE STATE), Tier-1 pins,
    verbatim head/tail, and full 9,500 B MiMo-Code bundle NEVER get starved by theoretical max sums."""
    hdr = (header or "").strip()[:140]
    out_parts: list[str] = [hdr] if hdr else []
    present_slots = [s for s in SECTION_SLOTS if (sections.get(s.key) or "").strip()]
    sep_cost = 2 * len(present_slots)
    avail = max(1200, total_cap - len(hdr) - sep_cost)
    core_req = [s for s in present_slots if s.required and s.key != "mimocode_bundle"]
    mimo_slot = next((s for s in present_slots if s.key == "mimocode_bundle"), None)
    opt_slots = [s for s in present_slots if not s.required]

    # 1. Allocate core required anchors by ACTUAL demand (never shrink pins/verbatim for unused theoretical max!)
    allocated: dict[str, int] = {}
    core_demands = {s.key: min(s.max_chars, len(sections[s.key].strip())) for s in core_req}
    core_demand_sum = sum(core_demands.values())
    # When mimocode_bundle is present and huge (>4KB), reserve at least 8,800 B for it when total_cap permits
    mimo_demand = min(mimo_slot.max_chars, len(sections[mimo_slot.key].strip())) if mimo_slot else 0
    core_budget = avail
    if mimo_slot is not None and mimo_demand > 0 and core_demand_sum + mimo_demand > avail:
        mimo_target = min(mimo_demand, max(8600, avail - 4200)) if avail >= 11500 else min(mimo_demand, int(avail * 0.65))
        core_budget = max(2200, avail - mimo_target)

    if core_demand_sum <= core_budget:
        for s in core_req:
            allocated[s.key] = s.max_chars
        used = core_demand_sum
    else:
        scale = core_budget / max(1, core_demand_sum)
        used = 0
        for s in core_req:
            b = max(180, int(core_demands[s.key] * scale))
            allocated[s.key] = b
            used += min(b, len(sections[s.key].strip()))

    # 2. Give mimocode_bundle up to its full 9,500 B cap from remaining space
    if mimo_slot is not None:
        mimo_cap = min(mimo_slot.max_chars, max(300, avail - used))
        allocated[mimo_slot.key] = mimo_cap
        used += min(mimo_cap, len(sections[mimo_slot.key].strip()))

    # 3. Distribute remaining headroom across optional slots
    rem = max(0, avail - used)
    opt_sum = sum(min(s.max_chars, len(sections[s.key].strip())) for s in opt_slots) or 1
    for s in opt_slots:
        dem = min(s.max_chars, len(sections[s.key].strip()))
        share = dem if opt_sum <= rem else min(dem, int(rem * (dem / opt_sum)))
        allocated[s.key] = max(120, share) if rem >= 120 else 0

    emitted_slots = []
    for s in SECTION_SLOTS:
        txt = (sections.get(s.key) or "").strip()
        if not txt:
            continue
        cap = allocated.get(s.key, s.max_chars)
        if cap <= 0:
            continue
        if len(txt) > cap:
            txt = trim_at_sentence_boundary(txt, cap)
        out_parts.append(txt)
        emitted_slots.append(s)

    bundle = "\n\n".join(out_parts)
    if len(bundle) <= total_cap and len(bundle.encode("utf-8")) <= total_cap:
        return bundle
    # Last-resort shrink of optional sections ONLY so required sections (0, 1, 1b, 2, 5) remain 100% intact
    overflow = max(len(bundle) - total_cap, len(bundle.encode("utf-8")) - total_cap)
    trimmed: list[str] = [out_parts[0]] if hdr else []
    idx = 1 if hdr else 0
    for s in emitted_slots:
        if idx >= len(out_parts):
            break
        part = out_parts[idx]
        idx += 1
        if overflow > 0 and not s.required and len(part) > 140:
            cut = min(overflow, len(part) - 120)
            new_len = max(120, len(part) - cut)
            part = trim_at_sentence_boundary(part, new_len)
            overflow = max(0, overflow - cut)
        trimmed.append(part)
    final_bundle = "\n\n".join(trimmed)
    if len(final_bundle) > total_cap or len(final_bundle.encode("utf-8")) > total_cap:
        sec5_pos = final_bundle.rfind("5) LIVE STATE")
        if sec5_pos > 0:
            tail = "\n\n" + final_bundle[sec5_pos:].strip()
            head_cap = max(256, total_cap - len(tail.encode("utf-8")) - 16)
            head = trim_at_sentence_boundary(final_bundle[:sec5_pos].rstrip(), head_cap)
            while len((head + tail).encode("utf-8")) > total_cap and len(head) > 128:
                head = trim_at_sentence_boundary(head, max(128, len(head) - 120))
            final_bundle = head + tail
        else:
            final_bundle = trim_at_sentence_boundary(final_bundle, total_cap)
    return final_bundle


def transition_epoch_fsm(
    eff_pct: float,
    delta_turns: int,
    delta_tokens: int,
    tools_since_seal: int,
    sealed_this_epoch: bool,
) -> tuple[str, str]:
    """Pure deterministic EpochSealFSM transition (v5.0 Infinite-Horizon):
      - CRITICAL_SEAL (>=88%): emit VIRTUAL_PRE_COMPACT once (refresh single canonical epoch card in-place every 16 tools).
      - ARMED (65-87%): emit VIRTUAL_HARVEST_TICK every 1 turn or +25K tokens.
      - CRUISING (<65%): emit VIRTUAL_HARVEST_TICK every 3 turns or +50K tokens.
    """
    if eff_pct >= 88.0:
        if not sealed_this_epoch or tools_since_seal >= 16:
            return ("CRITICAL_SEAL", "VIRTUAL_PRE_COMPACT")
        return ("CRITICAL_SEAL", "NOOP")
    if eff_pct >= 65.0:
        if delta_turns >= 1 or delta_tokens >= 25_000:
            return ("ARMED", "VIRTUAL_HARVEST_TICK")
        return ("ARMED", "NOOP")
    if delta_turns >= 3 or delta_tokens >= 50_000:
        return ("CRUISING", "VIRTUAL_HARVEST_TICK")
    return ("CRUISING", "NOOP")


def try_acquire_epoch_seal_slot(
    session_id: str,
    epoch_num: int,
    step_idx: int,
    min_step_gap: int = 16,
    db_path: Path | None = None,
) -> bool:
    """Fix 5.3: Atomic SQLite BEGIN IMMEDIATE compare-and-swap (ARMED -> SEALING) guarding
    `(session_id, epoch_num)` so concurrent PostInvocation hooks from parallel tool calls
    NEVER race or duplicate epoch seals."""
    if not session_id:
        return False
    now = _now_iso()

    def _cas(con: sqlite3.Connection) -> bool:
        row = con.execute(
            "SELECT epoch_num, fsm_state, last_mpse_seal_id, last_mpse_seal_step FROM epoch_fsm_state WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        canonical_id = f"esc-{session_id[:8]}-{sha16(session_id)[:6]}-ep{int(epoch_num)}"
        if row is not None:
            prev_ep, prev_state, prev_sid, prev_sstep = row
            if int(prev_ep) == int(epoch_num):
                if prev_state == "SEALING":
                    return False
                if prev_sid == canonical_id and int(step_idx) - int(prev_sstep) < int(min_step_gap):
                    return False
        con.execute(
            """
            INSERT INTO epoch_fsm_state (
                session_id, epoch_num, fsm_state, effective_ceiling, peak_pre_tokens,
                last_active_tokens, last_harvest_turn, last_harvest_tokens,
                last_mpse_seal_id, last_mpse_seal_step, updated_at
            ) VALUES (?, ?, 'SEALING', 512000, 0, 0, 0, 0, '', ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                epoch_num = excluded.epoch_num,
                fsm_state = 'SEALING',
                updated_at = excluded.updated_at
            """,
            (session_id, int(epoch_num), int(step_idx), now),
        )
        return True

    return _run_write_tx(db_path, _cas)


def upsert_epoch_fsm_state(
    session_id: str,
    epoch_num: int,
    fsm_state: str,
    effective_ceiling: int = 512_000,
    peak_pre_tokens: int | None = None,
    last_active_tokens: int = 0,
    last_harvest_turn: int | None = None,
    last_harvest_tokens: int | None = None,
    last_mpse_seal_id: str | None = None,
    last_mpse_seal_step: int | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Atomically upsert per-session EpochSealFSM telemetry in SQLite WAL under BEGIN IMMEDIATE."""
    now = _now_iso()

    def _op(con: sqlite3.Connection) -> dict[str, Any]:
        cur = con.execute(
            """
            SELECT epoch_num, peak_pre_tokens, last_harvest_turn, last_harvest_tokens,
                   last_mpse_seal_id, last_mpse_seal_step
            FROM epoch_fsm_state WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()
        if cur is not None:
            prev_ep, prev_peak, prev_ht, prev_htok, prev_sid, prev_sstep = cur
            if int(prev_ep) != int(epoch_num):
                prev_peak = 0
        else:
            prev_peak, prev_ht, prev_htok, prev_sid, prev_sstep = 0, 0, 0, "", 0

        new_peak = max(int(prev_peak), int(peak_pre_tokens if peak_pre_tokens is not None else last_active_tokens))
        new_ht = int(last_harvest_turn) if last_harvest_turn is not None else int(prev_ht)
        new_htok = int(last_harvest_tokens) if last_harvest_tokens is not None else int(prev_htok)
        new_sid = str(last_mpse_seal_id) if last_mpse_seal_id is not None else str(prev_sid)
        new_sstep = int(last_mpse_seal_step) if last_mpse_seal_step is not None else int(prev_sstep)

        con.execute(
            """
            INSERT INTO epoch_fsm_state (
                session_id, epoch_num, fsm_state, effective_ceiling, peak_pre_tokens,
                last_active_tokens, last_harvest_turn, last_harvest_tokens,
                last_mpse_seal_id, last_mpse_seal_step, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                epoch_num = excluded.epoch_num,
                fsm_state = excluded.fsm_state,
                effective_ceiling = excluded.effective_ceiling,
                peak_pre_tokens = excluded.peak_pre_tokens,
                last_active_tokens = excluded.last_active_tokens,
                last_harvest_turn = excluded.last_harvest_turn,
                last_harvest_tokens = excluded.last_harvest_tokens,
                last_mpse_seal_id = excluded.last_mpse_seal_id,
                last_mpse_seal_step = excluded.last_mpse_seal_step,
                updated_at = excluded.updated_at
            """,
            (
                session_id, int(epoch_num), fsm_state, int(effective_ceiling), new_peak,
                int(last_active_tokens), new_ht, new_htok, new_sid, new_sstep, now,
            ),
        )
        return {
            "session_id": session_id,
            "epoch_num": int(epoch_num),
            "fsm_state": fsm_state,
            "effective_ceiling": int(effective_ceiling),
            "peak_pre_tokens": new_peak,
            "last_active_tokens": int(last_active_tokens),
            "last_harvest_turn": new_ht,
            "last_harvest_tokens": new_htok,
            "last_mpse_seal_id": new_sid,
            "last_mpse_seal_step": new_sstep,
            "updated_at": now,
        }

    return _run_write_tx(db_path, _op)


def get_epoch_fsm_state(session_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if not session_id:
        return None
    con = _connect(db_path)
    try:
        row = con.execute(
            """
            SELECT session_id, epoch_num, fsm_state, effective_ceiling, peak_pre_tokens,
                   last_active_tokens, last_harvest_turn, last_harvest_tokens,
                   last_mpse_seal_id, last_mpse_seal_step, updated_at
            FROM epoch_fsm_state WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()
    finally:
        con.close()
    if not row:
        return None
    return {
        "session_id": row[0],
        "epoch_num": int(row[1]),
        "fsm_state": row[2],
        "effective_ceiling": int(row[3]),
        "peak_pre_tokens": int(row[4]),
        "last_active_tokens": int(row[5]),
        "last_harvest_turn": int(row[6]),
        "last_harvest_tokens": int(row[7]),
        "last_mpse_seal_id": row[8],
        "last_mpse_seal_step": int(row[9]),
        "updated_at": row[10],
    }


def _extract_reasoning_tail(transcript_path: str, max_bytes: int = 131_072) -> str:
    """Fast bounded tail read (<3ms, 0 HTTP) capturing latest PLANNER_RESPONSE reasoning/content snippet
    even after a 46KB tool output."""
    if not transcript_path:
        return ""
    p = Path(transcript_path)
    if not p.is_file():
        return ""
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                fh.readline()
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
        for ln in reversed(lines):
            if '"PLANNER_RESPONSE"' not in ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_core] _extract_reasoning_tail: {type(_exc).__name__}: {_exc}\n")
                continue
            if obj.get("type") != "PLANNER_RESPONSE":
                continue
            thought = str(obj.get("thinking") or "").strip()
            content = str(obj.get("content") or "").strip()
            snippet = content if len(content) >= 24 else (thought or content)
            if snippet:
                cleaned = re.sub(
                    r"</?(?:USER_REQUEST|CONTEXT_SUMMARY|SYSTEM_MESSAGE|ADDITIONAL_METADATA)>",
                    "",
                    snippet,
                    flags=re.I,
                )
                return re.sub(r"\s+", " ", cleaned).strip()[-260:]
    except Exception as _exc:
        sys.stderr.write(f"[epochseal_continuity_core] _extract_reasoning_tail: {type(_exc).__name__}: {_exc}\n")
    return ""


def trim_at_sentence_boundary(text: str, max_chars: int = 600) -> str:
    """Trim prose cleanly at a sentence or word boundary — NEVER slice mid-word or break inline backticks."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if max_chars <= 0 or len(clean) <= max_chars:
        return clean
    window = clean[:max_chars]
    # Prefer a complete sentence boundary past 55% of budget
    min_sent = int(max_chars * 0.55)
    best_sent = -1
    for m in re.finditer(r"[.!?](?:\s|$)", window):
        if m.end() >= min_sent:
            best_sent = m.end()
    if best_sent > 0:
        cand = window[:best_sent].strip()
        if cand.count("`") % 2 == 0:
            return cand
    # Fall back to last clean word boundary (leaving room for ellipsis)
    cut = window[: max(1, max_chars - 1)]
    sp = cut.rfind(" ")
    if sp >= int(max_chars * 0.45):
        cut = cut[:sp].rstrip(" ,;:-")
    # Balance dangling odd backticks so markdown never corrupts
    if cut.count("`") % 2 == 1:
        bt = cut.rfind("`")
        if bt > 0:
            cut = cut[:bt].rstrip(" ,;:-")
    return cut + "…"


def _extract_compact_tool_outcome(tool_result: Any) -> str:
    """Extract compact, bounded execution outcome (exit code / error / 160c snippet) for Stage-1 & Stage-2."""
    if tool_result is None:
        return ""
    if isinstance(tool_result, dict):
        err = str(tool_result.get("error") or "").strip()
        if err:
            return f"error={trim_at_sentence_boundary(err, 140)}"
        out = str(tool_result.get("output") or tool_result.get("stdout") or tool_result.get("text") or "").strip()
        rc = tool_result.get("exitCode")
        if rc is None:
            rc = tool_result.get("exit_code")
        if rc is None and out:
            m = re.search(r"Command exited with code (\d+)", out)
            if m:
                rc = int(m.group(1))
        parts: list[str] = []
        if rc is not None:
            parts.append(f"exit={rc}")
        if out:
            # Take last meaningful non-empty output lines (where pass/fail verdicts live)
            lines = [ln.strip() for ln in out.splitlines() if ln.strip() and not ln.startswith(("Created At:", "Completed At:", "Command exited with"))]
            tail = " | ".join(lines[-2:]) if lines else out
            parts.append(trim_at_sentence_boundary(tail, 150))
        return " ".join(parts)[:180]
    raw = str(tool_result).strip()
    if not raw:
        return ""
    m = re.search(r"Command exited with code (\d+)", raw)
    prefix = f"exit={m.group(1)} " if m else ""
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.startswith(("Created At:", "Completed At:", "Command exited with"))]
    tail = " | ".join(lines[-2:]) if lines else raw
    return (prefix + trim_at_sentence_boundary(tail, 150)).strip()[:180]


def stage_post_tool_delta(
    session_id: str,
    epoch_num: int,
    step_idx: int,
    tool_name: str,
    tool_args: dict[str, Any] | None = None,
    transcript_path: str = "",
    db_path: Path | None = None,
    tool_result: Any = None,
) -> int | None:
    """<35ms 0-HTTP PostToolUse micro-collector: extracts atomic tool delta + surrounding reasoning trace
    into SQLite WAL `delta_staging_ring` (strictly capped at 200 rows per session)."""
    if not session_id or not tool_name:
        return None
    tname = str(tool_name).strip()
    args = tool_args if isinstance(tool_args, dict) else {}

    # Skip pure no-op read/meta calls unless reasoning contains root-cause/decision keywords
    delta_kind = ""
    summary = ""
    conf = 0.55

    if tname in ("edit_file", "write_file", "replace_file_content", "multi_replace_file_content"):
        path = str(args.get("Path") or args.get("TargetFile") or args.get("path") or "").strip()
        if path:
            delta_kind = "file_mutated"
            raw_snip = str(
                args.get("Replacement") or args.get("ReplacementContent") or args.get("Content") or ""
            ).strip()
            snip = re.sub(r"\s+", " ", raw_snip)[:90]
            if re.search(r"(?i)(?:token|secret|password|api[_-]?key|bearer\s+[A-Za-z0-9]|-----BEGIN)", snip):
                snip = "[REDACTED]"
            summary = f"{tname}: {Path(path).name} ({path})" + (f" -> {snip}" if snip else "")
            conf = 0.78
    elif tname == "mcp_agy-fast_fast_apply_edits":
        edits = args.get("edits")
        if isinstance(edits, str):
            try:
                edits = json.loads(edits)
            except Exception:
                edits = []
        if isinstance(edits, list):
            paths = [str(e.get("path") or "").strip() for e in edits[:6] if isinstance(e, dict) and e.get("path")]
            if paths:
                delta_kind = "file_mutated"
                first_p = paths[0]
                summary = f"apply_edits: {', '.join(Path(p).name for p in paths)} ({first_p})"
                conf = 0.78
    elif tname == "mcp_agy-fast_fast_run_checks":
        cmds = args.get("commands")
        if isinstance(cmds, list):
            cstrs = [
                str(c.get("command") or c.get("name") or "").strip() if isinstance(c, dict) else str(c or "").strip()
                for c in cmds[:6]
            ]
            joined = " ; ".join(x for x in cstrs if x)
            if joined:
                jlow = joined.lower()
                if any(k in jlow for k in ("pytest", "test", "battery", "calibrate", "verif", "assert", "ffprobe", "curl", "lint")):
                    delta_kind = "cmd_verified"
                    conf = 0.82
                else:
                    delta_kind = "cmd_ran"
                    conf = 0.45
                summary = f"run_checks: {joined[:160]}"
    elif tname == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "").strip()
        tsum = str(args.get("toolSummary") or "").strip()
        if cmd:
            clow = f"{cmd} {tsum}".lower()
            if any(k in clow for k in ("pytest", "test", "battery", "calibrate", "verif", "assert", "ffprobe", "curl", "lint")):
                delta_kind = "cmd_verified"
                conf = 0.82
            else:
                delta_kind = "cmd_ran"
                conf = 0.45
            summary = f"run_command ({tsum or cmd[:80]}): {cmd[:140]}"
    else:
        # Unified lazy (`call_mcp_tool`) + eager (`mcp_<server>_<tool>`) + bare MCP routing
        srv, sub, targs = "", "", {}
        if tname == "call_mcp_tool":
            srv = str(args.get("ServerName") or "").lower()
            sub = str(args.get("ToolName") or "").lower()
            raw_ta = args.get("Arguments") or {}
            if isinstance(raw_ta, str):
                try:
                    raw_ta = json.loads(raw_ta)
                except Exception:
                    raw_ta = {}
            targs = raw_ta if isinstance(raw_ta, dict) else {}
        elif tname.startswith("mcp_"):
            for pfx, sname in (
                ("mcp_semantica-context_", "semantica-context"),
                ("mcp_ripwire_", "ripwire"),
                ("mcp_tdai-memory_", "tdai-memory"),
                ("mcp_threads-manager_", "threads-manager"),
                ("mcp_arsumbris_", "arsumbris"),
                ("mcp_spec-audit_", "spec-audit"),
                ("mcp_agy-container-test_", "agy-container-test"),
                ("mcp_epochseal-continuity_epochseal-memory_", "epochseal-memory"),
                ("mcp_epochseal-memory_", "epochseal-memory"),
                ("mcp_agy-fast_fast_", "agy-fast_fast"),
            ):
                if tname.startswith(pfx):
                    srv, sub, targs = sname, tname[len(pfx):].lower(), args
                    break
        elif tname in ("epoch_memory_status", "epoch_memory_search", "epoch_history_query"):
            srv, sub, targs = "epochseal-memory", tname.lower(), args

        if srv == "agy-fast_fast" and sub == "apply_edits":
            edits = targs.get("edits")
            if isinstance(edits, str):
                try:
                    edits = json.loads(edits)
                except Exception:
                    edits = []
            if isinstance(edits, list):
                paths = [str(e.get("path") or "").strip() for e in edits[:6] if isinstance(e, dict) and e.get("path")]
                if paths:
                    delta_kind = "file_mutated"
                    summary = f"apply_edits: {', '.join(Path(p).name for p in paths)} ({paths[0]})"
                    conf = 0.78
        elif srv == "agy-fast_fast" and sub == "run_checks":
            cmds = targs.get("commands")
            if isinstance(cmds, list):
                joined = " ; ".join(
                    str(c.get("command") or c.get("name") or "").strip() if isinstance(c, dict) else str(c or "").strip()
                    for c in cmds[:6]
                ).strip(" ;")
                if joined:
                    jlow = joined.lower()
                    delta_kind = "cmd_verified" if any(k in jlow for k in ("pytest", "test", "battery", "calibrate", "verif", "assert", "ffprobe", "curl", "lint")) else "cmd_ran"
                    conf = 0.82 if delta_kind == "cmd_verified" else 0.45
                    summary = f"run_checks: {joined[:160]}"
        elif srv == "semantica-context" and is_semantica_v7_enabled() and sub in (
            "semantica_record_decision",
            "semantica_refine_decision",
            "semantica_override_decision",
            "semantica_seal_decisions",
        ):
            proj = _norm_semantica_slug(str(targs.get("project") or "")) or "unknown"
            dids = targs.get("decision_ids")
            did = (
                str(targs.get("decision_id") or targs.get("target_decision_id") or "").strip()
                or (str(dids[0]).strip() if isinstance(dids, list) and dids else "")
                or "pending"
            )[:48]
            delta_kind = "semantica_pointer"
            summary = f"semantica://{proj}/{did} ({sub})"[: SEMANTICA_POINTER_DELTA_CHARS - 5]
            conf = 0.90
        elif srv == "ripwire" and sub in ("replace_symbol_body", "insert_before_symbol", "insert_after_symbol"):
            rpath = str(targs.get("path") or targs.get("file") or "").strip()
            rsym = str(targs.get("symbol") or "").strip()
            delta_kind = "file_mutated"
            summary = f"ripwire.{sub}: {Path(rpath).name if rpath else rsym}" + (f" ({rpath})" if rpath else "")
            conf = 0.78
        elif srv == "ripwire" and sub in ("analyze", "impact", "edit_check", "quality_delta", "situational_awareness", "find_symbol"):
            delta_kind = "structural_check"
            summary = f"ripwire.{sub}({str(targs.get('symbol') or targs.get('path') or '')[:80]})"
            conf = 0.62
        elif srv in ("tdai-memory", "threads-manager", "arsumbris", "spec-audit", "agy-container-test"):
            delta_kind = "decision" if srv in ("tdai-memory", "threads-manager") else "cmd_verified"
            summary = f"{srv}.{sub}: {json.dumps(targs, ensure_ascii=False)[:160]}"
            conf = 0.85
        elif "epochseal-memory" in srv or sub in ("epoch_memory_status", "epoch_memory_search", "epoch_history_query"):
            delta_kind = "memory_query"
            summary = f"epochseal-memory.{sub}: {json.dumps(targs, ensure_ascii=False)[:160]}"
            conf = 0.48

    reasoning = "" if delta_kind == "semantica_pointer" else (_extract_reasoning_tail(transcript_path) if transcript_path else "")
    if not delta_kind:
        if reasoning and re.search(r"\b(?:root\s+cause|fixed\s+by|broke\s+because|bug\s+was|decision|verified\s+pass|failed\s+because)\b", reasoning, re.I):
            delta_kind = "root_cause"
            summary = f"{tname}: {reasoning[:180]}"
            conf = 0.80
        else:
            return None

    outcome_txt = _extract_compact_tool_outcome(tool_result)
    payload: dict[str, Any] = {
        "summary": summary[: SEMANTICA_POINTER_DELTA_CHARS - 5] if delta_kind == "semantica_pointer" else summary[:300],
        "reasoning": "" if delta_kind == "semantica_pointer" else trim_at_sentence_boundary(reasoning, 240),
        "tool": tname,
    }
    if outcome_txt and delta_kind != "semantica_pointer":
        payload["outcome"] = outcome_txt
    payload_str = json.dumps(payload, ensure_ascii=False)[:900]
    now = _now_iso()

    def _write_delta(con: sqlite3.Connection) -> int:
        # ES-BUG-10: Deduplicate identical unharvested parallel tool deltas (e.g. repeated read_file ranges)
        # within the newest 10 rows of the same session/epoch so delta_staging_ring stays compact & clean.
        dedup_sig = str(payload.get("summary") or "")[:140]
        recent_rows = con.execute(
            """
            SELECT id, tool_name, payload_json
            FROM delta_staging_ring
            WHERE session_id = ? AND epoch_num = ? AND harvested = 0
            ORDER BY id DESC
            LIMIT 10
            """,
            (session_id, int(epoch_num)),
        ).fetchall()
        for rid, rtool, rjson in recent_rows:
            if str(rtool or "") != tname:
                continue
            if str(rjson or "") == payload_str:
                return int(rid)
            if delta_kind == "read_context" or tname in ("read_file", "view_file"):
                try:
                    prev_sum = str((json.loads(rjson or "{}")).get("summary") or "")[:140]
                    if prev_sum and prev_sum == dedup_sig:
                        return int(rid)
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_continuity_core] _write_delta: {type(_exc).__name__}: {_exc}\n")
        cur = con.execute(
            """
            INSERT INTO delta_staging_ring (
                session_id, epoch_num, step_idx, tool_name, delta_kind,
                payload_json, lasme_conf, harvested, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (session_id, int(epoch_num), int(step_idx or 0), tname, delta_kind, payload_str, float(conf), now),
        )
        row_id = int(cur.lastrowid or 0)
        # Hard ring cap: retain newest DELTA_RING_CAP (200) rows per session
        con.execute(
            """
            DELETE FROM delta_staging_ring
            WHERE session_id = ?
              AND id NOT IN (
                  SELECT id FROM delta_staging_ring
                  WHERE session_id = ?
                  ORDER BY id DESC
                  LIMIT ?
              )
            """,
            (session_id, session_id, DELTA_RING_CAP),
        )
        return row_id

    return _run_write_tx(db_path, _write_delta)


def get_unharvested_deltas(
    session_id: str,
    limit: int = 24,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    if not session_id:
        return []
    con = _connect(db_path)
    try:
        rows = con.execute(
            """
            SELECT id, epoch_num, step_idx, tool_name, delta_kind, payload_json, lasme_conf, created_at
            FROM delta_staging_ring
            WHERE session_id = ? AND harvested = 0
            ORDER BY id ASC
            LIMIT ?
            """,
            (session_id, max(1, int(limit))),
        ).fetchall()
    finally:
        con.close()
    out: list[dict[str, Any]] = []
    for rid, ep, step, tname, kind, pjson, conf, ts in rows:
        try:
            pobj = json.loads(pjson)
        except Exception:
            pobj = {"summary": pjson}
        out.append(
            {
                "id": int(rid),
                "epoch_num": int(ep),
                "step_idx": int(step),
                "tool_name": tname,
                "delta_kind": kind,
                "payload": pobj,
                "lasme_conf": float(conf),
                "created_at": ts,
            }
        )
    return out


def mark_deltas_harvested(session_id: str, ids: list[int], db_path: Path | None = None) -> int:
    if not session_id or not ids:
        return 0
    placeholders = ",".join("?" for _ in ids)

    def _op(con: sqlite3.Connection) -> int:
        cur = con.execute(
            f"UPDATE delta_staging_ring SET harvested = 1 WHERE session_id = ? AND id IN ({placeholders})",
            [session_id, *[int(i) for i in ids]],
        )
        return int(cur.rowcount or 0)

    return _run_write_tx(db_path, _op)


def mark_deltas_prefiltered(
    session_id: str,
    kept_ids: list[int],
    noise_ids: list[int],
    db_path: Path | None = None,
    enriched_reasoning: dict[int, str] | None = None,
) -> tuple[int, int]:
    """ACID Stage-1 (:8090 / SW-1) transition:
    - kept_ids  -> harvested=1, prefilter_keep=1, curated=0 (queued for Hydrogen curation)
    - noise_ids -> harvested=1, prefilter_keep=0, curated=1, verdict='NOISE_8090'
    - enriched_reasoning -> atomically backfills empty payload.reasoning from turn-end PLANNER_RESPONSE"""
    if not session_id or (not kept_ids and not noise_ids):
        return 0, 0
    now = _now_iso()

    def _op(con: sqlite3.Connection) -> tuple[int, int]:
        k_cnt = 0
        n_cnt = 0
        if enriched_reasoning:
            for rid, rtxt in enriched_reasoning.items():
                r_clean = str(rtxt or "").strip()[:240]
                if not r_clean:
                    continue
                row = con.execute(
                    "SELECT payload_json FROM delta_staging_ring WHERE session_id = ? AND id = ?",
                    (session_id, int(rid)),
                ).fetchone()
                if not row:
                    continue
                try:
                    pobj = json.loads(row[0]) if row[0] else {}
                except Exception:
                    pobj = {}
                if isinstance(pobj, dict) and not str(pobj.get("reasoning") or "").strip():
                    pobj["reasoning"] = trim_at_sentence_boundary(r_clean, 240)
                    con.execute(
                        "UPDATE delta_staging_ring SET payload_json = ? WHERE session_id = ? AND id = ?",
                        (json.dumps(pobj, ensure_ascii=False), session_id, int(rid)),
                    )
        if kept_ids:
            ph = ",".join("?" for _ in kept_ids)
            cur = con.execute(
                f"UPDATE delta_staging_ring SET harvested = 1, prefilter_keep = 1, curated = 0 "
                f"WHERE session_id = ? AND id IN ({ph})",
                [session_id, *[int(i) for i in kept_ids]],
            )
            k_cnt = int(cur.rowcount or 0)
        if noise_ids:
            ph = ",".join("?" for _ in noise_ids)
            cur = con.execute(
                f"UPDATE delta_staging_ring SET harvested = 1, prefilter_keep = 0, curated = 1, "
                f"verdict = 'NOISE_8090', curated_at = ? WHERE session_id = ? AND id IN ({ph})",
                [now, session_id, *[int(i) for i in noise_ids]],
            )
            n_cnt = int(cur.rowcount or 0)
        return k_cnt, n_cnt

    return _run_write_tx(db_path, _op)


def get_uncurated_kept_deltas(
    session_id: str,
    limit: int = 24,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return ACID SQLite rows pre-filtered as signal (`prefilter_keep=1`) awaiting Hydrogen curation (`curated=0`)."""
    if not session_id:
        return []
    con = _connect(db_path)
    try:
        rows = con.execute(
            """
            SELECT id, epoch_num, step_idx, tool_name, delta_kind, payload_json, lasme_conf, created_at
            FROM delta_staging_ring
            WHERE session_id = ? AND prefilter_keep = 1 AND curated = 0
            ORDER BY id ASC
            LIMIT ?
            """,
            (session_id, max(1, int(limit))),
        ).fetchall()
    finally:
        con.close()
    out: list[dict[str, Any]] = []
    for rid, ep, step, tname, kind, pjson, conf, ts in rows:
        try:
            pobj = json.loads(pjson)
        except Exception:
            pobj = {"summary": pjson}
        out.append(
            {
                "id": int(rid),
                "epoch_num": int(ep),
                "step_idx": int(step),
                "tool_name": tname,
                "delta_kind": kind,
                "payload": pobj,
                "lasme_conf": float(conf),
                "created_at": ts,
            }
        )
    return out


def commit_curation_verdicts(
    session_id: str,
    kept_ids: list[int],
    discarded_ids: list[int],
    db_path: Path | None = None,
) -> tuple[int, int]:
    """ACID Stage-2 (Hydrogen Curator) commit: marks KEPT and DISCARDED verdicts atomically."""
    if not session_id or (not kept_ids and not discarded_ids):
        return 0, 0
    now = _now_iso()

    def _op(con: sqlite3.Connection) -> tuple[int, int]:
        k_cnt = 0
        d_cnt = 0
        if kept_ids:
            ph = ",".join("?" for _ in kept_ids)
            cur = con.execute(
                f"UPDATE delta_staging_ring SET curated = 1, verdict = 'KEEP', curated_at = ? "
                f"WHERE session_id = ? AND id IN ({ph})",
                [now, session_id, *[int(i) for i in kept_ids]],
            )
            k_cnt = int(cur.rowcount or 0)
        if discarded_ids:
            ph = ",".join("?" for _ in discarded_ids)
            cur = con.execute(
                f"UPDATE delta_staging_ring SET curated = 1, verdict = 'DISCARD', curated_at = ? "
                f"WHERE session_id = ? AND id IN ({ph})",
                [now, session_id, *[int(i) for i in discarded_ids]],
            )
            d_cnt = int(cur.rowcount or 0)
        return k_cnt, d_cnt

    return _run_write_tx(db_path, _op)


def resolve_durable_facts_path(session_id: str, md_root: Path | str | None = None) -> Path:
    if md_root is not None and str(md_root).strip():
        root = Path(md_root).expanduser()
    else:
        env_r = os.environ.get("AGY_EPOCH_MARKDOWN_ROOT", "").strip()
        if env_r:
            root = Path(env_r).expanduser()
        else:
            st_dir = Path(os.environ.get("AGY_STATE_DIR", str(STATE_DIR))).expanduser()
            root = st_dir / "epoch-markdown"
    safe_sid = re.sub(r"[^A-Za-z0-9._-]+", "_", str(session_id or "session-default").strip()) or "session-default"
    return root / "sessions" / safe_sid / "durable-facts.md"


def get_recent_kept_topics(
    session_id: str,
    limit: int = 6,
    db_path: Path | None = None,
) -> list[str]:
    """Return recent prefilter_keep=1 delta summaries so :8090 Stage-1 rejects duplicate chatter."""
    if not session_id:
        return []
    con = _connect(db_path)
    try:
        rows = con.execute(
            """
            SELECT delta_kind, payload_json
            FROM delta_staging_ring
            WHERE session_id = ? AND prefilter_keep = 1
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, max(1, int(limit))),
        ).fetchall()
    finally:
        con.close()
    out: list[str] = []
    for kind, pjson in rows:
        try:
            pobj = json.loads(pjson) if pjson else {}
        except Exception:
            pobj = {"summary": str(pjson or "")}
        summ = trim_at_sentence_boundary(str((pobj or {}).get("summary") or ""), 120)
        if summ:
            out.append(f"[{kind}] {summ}")
    return out


def resolve_raw_extract_trace_path(session_id: str, md_root: Path | str | None = None) -> Path:
    return resolve_durable_facts_path(session_id, md_root=md_root).parent / ".raw-extract-trace.jsonl"


def append_raw_extract_trace(
    session_id: str,
    event_type: str,
    record: dict[str, Any],
    *,
    md_root: Path | str | None = None,
) -> Path | None:
    """Persist machine-level prefilter/fallback telemetry to `.raw-extract-trace.jsonl` (NEVER into durable-facts.md)."""
    if not session_id:
        return None
    trace_path = resolve_raw_extract_trace_path(session_id, md_root=md_root)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = trace_path.parent / ".raw-extract-trace.lock"
    fh_lock = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh_lock.fileno(), fcntl.LOCK_EX)
        entry = {"ts": _now_iso(), "event": event_type, "session_id": session_id, **(record or {})}
        with trace_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return trace_path
    finally:
        try:
            fcntl.flock(fh_lock.fileno(), fcntl.LOCK_UN)
        finally:
            fh_lock.close()


def append_semantic_durable_facts_entry(
    session_id: str,
    *,
    topic_heading: str,
    epoch_num: int,
    model: str,
    receipt_sha16: str,
    kept_items: list[dict[str, Any]],
    discarded_count: int = 0,
    quarantined_count: int = 0,
    md_root: Path | str | None = None,
) -> Path | None:
    """Append clean, human- and agent-readable plain-English semantic threads to `durable-facts.md`.

    Strictly excludes raw `[row=...|step=...]` prefixes, `[EXTRACT |]` dumps, and `[CURATION FALLBACK]` spam.
    Internal provenance (`receipt`, `model`, `rows`) lives cleanly inside an HTML comment.
    """
    if not session_id or not kept_items:
        return None
    log_path = resolve_durable_facts_path(session_id, md_root=md_root)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = log_path.parent / ".durable-facts.lock"
    fh_lock = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh_lock.fileno(), fcntl.LOCK_EX)
        needs_hdr = not log_path.is_file() or log_path.stat().st_size == 0
        ts_human = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        clean_topic = re.sub(r"\s+", " ", str(topic_heading or "Session Engineering Updates")).strip(" #:-")[:110]
        if not clean_topic:
            clean_topic = "Session Engineering Updates"

        all_row_ids: list[int] = []
        sec7: list[str] = []
        sec10: list[str] = []

        for item in kept_items:
            rids = item.get("row_ids")
            if isinstance(rids, list) and rids:
                for r in rids:
                    try:
                        all_row_ids.append(int(r))
                    except Exception as _exc:
                        sys.stderr.write(f"[epochseal_continuity_core] append_semantic_durable_facts_entry: {type(_exc).__name__}: {_exc}\n")
            elif item.get("row_id") is not None:
                try:
                    all_row_ids.append(int(item["row_id"]))
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_continuity_core] append_semantic_durable_facts_entry: {type(_exc).__name__}: {_exc}\n")

            headline = re.sub(r"\s+", " ", str(item.get("headline") or "")).strip(" *:-")
            body = trim_at_sentence_boundary(str(item.get("fact") or item.get("summary") or ""), 600)
            if not body:
                continue
            cites_raw = item.get("citations") or []
            cites: list[str] = []
            if isinstance(cites_raw, list):
                for c in cites_raw[:4]:
                    cs = re.sub(r"\s+", " ", str(c or "")).strip(" `")
                    if cs and cs not in body:
                        cites.append(f"`{cs}`")
            cite_suffix = f" ({', '.join(cites)})" if cites else ""
            bullet = f"- **{headline}:** {body}{cite_suffix}" if headline else f"- {body}{cite_suffix}"
            if str(item.get("section") or "").strip() == "§10":
                sec10.append(bullet)
            else:
                sec7.append(bullet)

        if not sec7 and not sec10:
            return None

        uniq_rows = ",".join(str(r) for r in sorted(set(all_row_ids)))
        lines: list[str] = []
        if needs_hdr:
            lines.append(f"# Durable Facts Journal — {session_id}\n")
        lines.append(f"\n## [{ts_human} · Epoch #{int(epoch_num)}] {clean_topic}\n")
        lines.append(
            f"<!-- epochseal: receipt={receipt_sha16} model={model} kept={len(kept_items)} "
            f"discarded={int(discarded_count)} quarantined={int(quarantined_count)} rows={uniq_rows} -->\n"
        )
        if sec7:
            lines.append("\n### Verified Facts & Root Causes (`§7`)\n")
            for b in sec7:
                lines.append(b + "\n")
        if sec10:
            lines.append("\n### Architecture Decisions (`§10`)\n")
            for b in sec10:
                lines.append(b + "\n")

        with log_path.open("a", encoding="utf-8") as fh:
            fh.write("".join(lines))
        return log_path
    finally:
        try:
            fcntl.flock(fh_lock.fileno(), fcntl.LOCK_UN)
        finally:
            fh_lock.close()


def append_durable_facts_log(
    session_id: str,
    heading: str,
    bullets: list[str],
    *,
    md_root: Path | str | None = None,
) -> Path | None:
    """Append-only thread-style durable-facts log (`sessions/<cid>/durable-facts.md`) serialized via flock."""
    clean_bullets = [str(b).strip() for b in (bullets or []) if str(b).strip()]
    if not session_id or not clean_bullets:
        return None
    log_path = resolve_durable_facts_path(session_id, md_root=md_root)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = log_path.parent / ".durable-facts.lock"
    fh_lock = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh_lock.fileno(), fcntl.LOCK_EX)
        needs_hdr = not log_path.is_file() or log_path.stat().st_size == 0
        block_lines: list[str] = []
        if needs_hdr:
            block_lines.append(f"# Durable Facts Thread Log — {session_id}\n")
        block_lines.append(f"\n## {heading.strip()}\n")
        for b in clean_bullets:
            block_lines.append(b if b.startswith("- ") else f"- {b}")
            block_lines.append("\n")
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write("".join(block_lines))
        return log_path
    finally:
        try:
            fcntl.flock(fh_lock.fileno(), fcntl.LOCK_UN)
        finally:
            fh_lock.close()


def _read_session_recent_failing_gates(session_id: str, limit: int = 4, max_age_sec: float = 86400.0) -> list[str]:
    """Read recent gate blocks/failures strictly for `session_id` within last 24h from verify_gate.sqlite (<3ms)."""
    if not session_id:
        return []
    default_state = Path(os.environ.get("AGY_STATE_DIR", str(STATE_DIR))).expanduser()
    vg_db = default_state / "verify_gate.sqlite"
    if not vg_db.exists():
        return []
    con = None
    try:
        con = sqlite3.connect(f"file:{vg_db}?mode=ro", uri=True, timeout=2.0)
        cutoff = time.time() - max(60.0, float(max_age_sec))
        try:
            rows = con.execute(
                """
                SELECT event, detail FROM gate_events
                WHERE conv_id = ? AND ts >= ?
                  AND (event LIKE '%BLOCK%' OR event LIKE '%DENY%' OR event LIKE '%FAIL%')
                ORDER BY id DESC LIMIT ?
                """,
                (session_id, cutoff, max(1, int(limit))),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = con.execute(
                """
                SELECT event, detail FROM gate_events
                WHERE conv_id = ?
                  AND (event LIKE '%BLOCK%' OR event LIKE '%DENY%' OR event LIKE '%FAIL%')
                ORDER BY id DESC LIMIT ?
                """,
                (session_id, max(1, int(limit))),
            ).fetchall()
        return [f"{k}: {str(d or '')[:110]}" for k, d in rows]
    except Exception:
        return []
    finally:
        if con is not None:
            try:
                con.close()
            except Exception as _exc:
                sys.stderr.write(f"[epochseal_continuity_core] _read_session_recent_failing_gates: {type(_exc).__name__}: {_exc}\n")


def compile_and_store_mpse_card(
    session_id: str,
    epoch_num: int,
    trigger_event: str,
    pre_tokens: int,
    effective_ceiling: int = 512_000,
    verbatim_queue: list[dict[str, Any]] | None = None,
    hot_l1_facts: list[dict[str, Any]] | None = None,
    tdai_ref: str = "",
    step_idx: int = 0,
    db_path: Path | None = None,
    git_head: str = "",
    dirty_files: list[str] | None = None,
    semantica_project: str = "",
    semantica_graphs_root: Path | str | None = None,
    lineage_sessions: list[str] | None = None,
) -> dict[str, Any]:
    """Compile immutable SHA-16 JIT MPSE EpochSealCard.v2 with structured runtime ground truth
    (git_head, dirty_files, last_failing_gates, open_operator_rejections, active_goal,
    mandatory_wakeup_probes, and v7.0 T1 Brain-4 Semantica pointer slice <=450B)
    and persist STRICTLY 1 canonical seal card per `(session_id, epoch_num)` under BEGIN IMMEDIATE."""
    open_pins = list_open_pins(session_id, pclass="P", limit=24, db_path=db_path, stratified=True)
    unharv = get_unharvested_deltas(session_id, limit=20, db_path=db_path)
    uncurated_kept = get_uncurated_kept_deltas(session_id, limit=100, db_path=db_path)
    total_unck_count = len(unharv) + len(uncurated_kept)
    ag = get_active_goal(session_id, db_path=db_path)
    failing_gates = _read_session_recent_failing_gates(session_id, limit=4)

    con = _connect(db_path)
    try:
        files = [
            r[0]
            for r in con.execute(
                "SELECT item_key FROM working_surface WHERE session_id=? AND kind='file' ORDER BY updated_at DESC LIMIT 12",
                (session_id,),
            ).fetchall()
        ]
        runs = [
            r[0]
            for r in con.execute(
                "SELECT summary FROM working_surface WHERE session_id=? AND kind='cmd' ORDER BY updated_at DESC LIMIT 6",
                (session_id,),
            ).fetchall()
        ]
    finally:
        con.close()

    # Fix 5.3 + collision-proof seal_id: 1-per-epoch per session_id even if two session IDs share an 8-char prefix
    seal_id = f"esc-{session_id[:8]}-{sha16(session_id)[:6]}-ep{int(epoch_num)}"
    open_rejections = [
        {"sha": p["span_sha"][:8], "family": p["family"], "step": p["step_index"], "text": p["text"][:160]}
        for p in open_pins
        if p.get("integrity_ok") and p["family"] in ("operator.rejection", "boundary.hard-ban")
    ][:8]
    mandatory_probes = list((ag or {}).get("probe_commands") or [])[:5]

    card_body: dict[str, Any] = {
        "schema": "EpochSealCard.v2",
        "seal_id": seal_id,
        "session_id": session_id,
        "epoch_num": int(epoch_num),
        "latest_step_idx": int(step_idx),
        "trigger_event": trigger_event,
        "pre_tokens": int(pre_tokens),
        "effective_ceiling": int(effective_ceiling),
        "runtime_state": {
            "git_head": str(git_head or "")[:40],
            "dirty_files": list(dirty_files or [])[:16],
            "last_failing_gates": failing_gates,
            "open_operator_rejections": open_rejections,
            "mandatory_wakeup_probes": mandatory_probes,
        },
        "active_goal": (
            {
                "step_index": ag["step_index"],
                "goal_line": ag["goal_line"][:240],
                "governing_spec_paths": ag["governing_spec_paths"][:6],
                "status": ag["status"],
            }
            if ag and ag.get("status") == "OPEN"
            else None
        ),
        "verbatim_operator_queue": (verbatim_queue or [])[:4],
        "open_p_pin_shas": [p["span_sha"][:8] for p in open_pins if p.get("integrity_ok")][:16],
        "working_surface": {"modified_files": files, "verified_runs": runs},
        "hot_l1_facts": (hot_l1_facts or [])[:8],
        "uncheckpointed_steps_count": total_unck_count,
        "uncheckpointed_deltas": [
            {
                "step": d["step_idx"],
                "kind": d["delta_kind"],
                "summary": str(d["payload"].get("summary") or "")[:180],
            }
            for d in (unharv + uncurated_kept)[-10:]
        ],
    }
    # EpochSeal v7.0 T1: Pointer-only Brain-4 Semantica slice (V7 feature — strictly benched OFF in Pure V6)
    if is_semantica_v7_enabled():
        sem_working = list(dict.fromkeys([*files, *(dirty_files or [])]))
        sem_snap = snapshot_semantica_pointers(
            session_id,
            project=semantica_project,
            working_files=sem_working,
            graphs_root=semantica_graphs_root,
            lineage_sessions=lineage_sessions,
        )
        if sem_snap:
            card_body["semantica_brain4"] = sem_snap
            if sem_snap.get("project"):
                cnts = sem_snap.get("counts") if isinstance(sem_snap.get("counts"), dict) else {}
                try:
                    register_pointer(
                        session_id,
                        "semantica",
                        f"semantica://{sem_snap['project']}",
                        f"SEALED={cnts.get('SEALED', 0)} PROV={cnts.get('PROVISIONAL', 0)}",
                        int(epoch_num),
                        verified_ok=not bool(sem_snap.get("error")),
                        db_path=db_path,
                    )
                except Exception as _exc:
                    sys.stderr.write(f"[epochseal_continuity_core] compile_and_store_mpse_card: {type(_exc).__name__}: {_exc}\n")
    canon = json.dumps(card_body, sort_keys=True, ensure_ascii=False)
    card_sha16 = sha16(canon)
    card_body["card_sha16"] = card_sha16
    card_json = json.dumps(card_body, ensure_ascii=False)
    now = _now_iso()

    def _commit_card(con_w: sqlite3.Connection) -> None:
        con_w.execute(
            """
            INSERT INTO epoch_seal_cards (
                seal_id, session_id, epoch_num, trigger_event, pre_tokens,
                uncheckpointed_steps, card_json, tdai_ref, card_sha16, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(seal_id) DO UPDATE SET
                pre_tokens = excluded.pre_tokens,
                uncheckpointed_steps = excluded.uncheckpointed_steps,
                card_json = excluded.card_json,
                tdai_ref = CASE WHEN excluded.tdai_ref != '' THEN excluded.tdai_ref ELSE epoch_seal_cards.tdai_ref END,
                card_sha16 = excluded.card_sha16,
                created_at = excluded.created_at
            """,
            (
                seal_id, session_id, int(epoch_num), trigger_event, int(pre_tokens),
                total_unck_count, card_json, tdai_ref, card_sha16, now,
            ),
        )

    _run_write_tx(db_path, _commit_card)
    return card_body


# Pure-V6 disambiguation alias (distinct from canonical Ars Umbris MPSE Math-Pseudocode Engine)
compile_and_store_pointer_seal_card = compile_and_store_mpse_card


def get_latest_mpse_card(session_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if not session_id:
        return None
    con = _connect(db_path)
    try:
        row = con.execute(
            """
            SELECT seal_id, epoch_num, trigger_event, pre_tokens, uncheckpointed_steps,
                   card_json, tdai_ref, card_sha16, created_at
            FROM epoch_seal_cards
            WHERE session_id = ?
            ORDER BY epoch_num DESC, created_at DESC
            LIMIT 1
            """,
            (session_id,),
        ).fetchone()
    finally:
        con.close()
    if not row:
        return None
    try:
        card = json.loads(row[5])
    except Exception:
        card = {}
    card.setdefault("seal_id", row[0])
    card.setdefault("tdai_ref", row[6])
    card.setdefault("card_sha16", row[7])
    card.setdefault("created_at", row[8])
    return card


get_latest_pointer_seal_card = get_latest_mpse_card


def render_mid_epoch_pin_refresh(
    session_id: str,
    epoch_num: int,
    max_chars: int = 1100,
    db_path: Path | None = None,
) -> str:
    """Compact stratified standing P-pin + immortal active_goal refresh mid-epoch (Fix 1 + Fix 2 + D-H4).
    Line-safe & sentence-boundary trimmed (zero mid-word or mid-tag '- [P:ope' cuts),
    filtering stale >8-epoch operator rejections and false-positive testing directives."""
    ag = get_active_goal(session_id, db_path=db_path)
    p_pins = list_open_pins(session_id, pclass="P", limit=12, db_path=db_path, stratified=True)
    valid = [
        p for p in p_pins
        if p["integrity_ok"]
        and not (
            p["family"] == "operator.rejection"
            and (
                (epoch_num >= 8 and int(p.get("epoch_created", 0)) <= epoch_num - 8)
                or _TESTING_DIRECTIVE_OPPOSED_RE.search(str(p.get("text") or ""))
            )
        )
    ]
    if not valid and not (ag and ag.get("status") == "OPEN"):
        return ""
    header = f"[EPOCH-PINS-REFRESH | epoch=#{epoch_num} | active_P={len(valid)} | anti-drift anchor]"
    lines = [header]
    used = len(header)
    if ag and ag.get("status") == "OPEN" and ag.get("goal_line"):
        specs = ", ".join(ag.get("governing_spec_paths", [])[:3])
        spec_bit = f" | specs: {specs}" if specs else ""
        goal_clean = trim_at_sentence_boundary(str(ag["goal_line"]), 145)
        goal_row = f"- [T0:active_goal|step={ag['step_index']}] {goal_clean}{spec_bit}"
        if used + len(goal_row) + 1 <= max_chars:
            lines.append(goal_row)
            used += len(goal_row) + 1
    t3_shown = 0
    for p in valid[:7]:
        if p["family"] == "decision.checkpoint":
            if t3_shown >= 1:
                continue
            t3_shown += 1
        body_clean = trim_at_sentence_boundary(str(p["text"]), 135)
        row = f"- [P:{p['family']}|step={p['step_index']}] {body_clean}"
        if used + len(row) + 1 > max_chars:
            break
        lines.append(row)
        used += len(row) + 1
    return "\n".join(lines)

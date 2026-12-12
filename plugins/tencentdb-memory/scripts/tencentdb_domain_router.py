#!/usr/bin/env python3
"""domain_router.py — Multi-Agent TencentDB Domain Router & Sticky Hysteresis Anchor (EpochSeal v6.0).

Eliminates monolithic single-agent memory pollution (`agt-adid2y8rg7`) while preventing
cross-repo diagnostic read hijacking and `$HOME/.git` poisoning:
  1. BUG-ES-10: Explicitly bans `Path.home()` (`$HOME/.git`) as a git/project root.
  2. Sticky Write-Weighted Hysteresis (`verify_gate.sqlite::session_domain_anchor`):
       Weights: goal_pin=10, file_write=5, shell_cmd=3, file_read=1.
       Re-anchors from current domain_slug -> challenger ONLY when challenger holds
       >= 65% of total weighted score for 2 consecutive turns (`consecutive_challenger_turns >= 2`).
       Pure diagnostic reads into another repo NEVER flip the session's domain anchor!
  3. BUG-TDAI-01 Zero-HTTP-403 Provisioning:
       Acquires `fcntl.flock` on `state/.tdai-domain-agents.lock`, reads `tdai-domain-agents.json`,
       syncs against live `POST :8420/v3/meta/agent/list`, and calls `POST :8420/v3/meta/agent/create`
       with `{team_id, owner_user_id, name: domain_slug}` for any missing domain — caching real
       server-returned `agent_id`s (zero hardcoded raw IDs!).
"""
from __future__ import annotations
import sys

import fcntl
import json
import os
import re
import sqlite3
import subprocess
import time
from pathlib import Path
from typing import Any

import tencentdb_client as tdai_client
from tencentdb_state_store import open_db, resolve_state_dir as _resolve_state_dir, run_write_tx

CANONICAL_DOMAINS: tuple[dict[str, str], ...] = (
    {"slug": "agt-visual-app", "desc": "Visual application, canvas IDE, and visual evaluation domain"},
    {"slug": "agt-ag-setup", "desc": "Antigravity harness, plugin engineering, container testing, and platform ops"},
    {"slug": "agt-epoch-seal", "desc": "EpochSeal v6.0 memory OS, Paragon Kernel v2, Hydra bridge, and lifecycle hooks"},
    {"slug": "agt-jarvis-factory", "desc": "Jarvis factory, OMP desks, worker fleets, and orchestration pipelines"},
    {"slug": "agt-media-hyperframes", "desc": "HyperFrames HTML-to-video engine, media pipelines, and Flow Studio"},
    {"slug": "agt-aether-graphs", "desc": "Ars Umbris SSD, Graphify, Ripwire, and multi-layer knowledge graph engineering"},
    {"slug": "agt-intercom-board", "desc": "Active Intercom v3.0 handover cards, working_surface leases, and evidence triplets"},
    {"slug": "agt-operator-canon", "desc": "Cross-project operator canon, fallback workspace domain, and global guidelines"},
)

SIGNAL_WEIGHTS: dict[str, int] = {
    "goal_pin": 10,
    "file_write": 5,
    "shell_cmd": 3,
    "file_read": 1,
}

HYSTERESIS_SHARE_THRESHOLD = 0.65
HYSTERESIS_CONSECUTIVE_TURNS = 2
FALLBACK_DOMAIN = "agt-operator-canon"


def _ensure_router_tables(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS session_domain_anchor (
            conv_id TEXT PRIMARY KEY,
            domain_slug TEXT NOT NULL,
            agent_id TEXT NOT NULL DEFAULT '',
            scores_json TEXT NOT NULL DEFAULT '{}',
            challenger_slug TEXT NOT NULL DEFAULT '',
            consecutive_challenger_turns INTEGER NOT NULL DEFAULT 0,
            turn_count INTEGER NOT NULL DEFAULT 0,
            last_turn_id TEXT NOT NULL DEFAULT '',
            turn_signals_json TEXT NOT NULL DEFAULT '{}',
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS domain_repo_sessions (
            repo_slug TEXT NOT NULL,
            conv_id TEXT NOT NULL,
            first_seen REAL NOT NULL,
            PRIMARY KEY (repo_slug, conv_id)
        );
        """
    )
    cols = {r[1] for r in con.execute("PRAGMA table_info(session_domain_anchor)").fetchall()}
    if "last_turn_id" not in cols:
        con.execute("ALTER TABLE session_domain_anchor ADD COLUMN last_turn_id TEXT NOT NULL DEFAULT ''")
    if "turn_signals_json" not in cols:
        con.execute("ALTER TABLE session_domain_anchor ADD COLUMN turn_signals_json TEXT NOT NULL DEFAULT '{}'")
    con.commit()


def detect_git_root(cwd: str | Path | None) -> str:
    """Resolve real project git root while STRICTLY banning `$HOME/.git` (BUG-ES-10)."""
    if not cwd:
        return ""
    try:
        resolved = Path(cwd).expanduser().resolve()
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_domain_router] detect_git_root: {type(_exc).__name__}: {_exc}\n")
        return ""
    home = Path.home().resolve()
    if resolved == home:
        return ""
    target_dir = resolved if resolved.is_dir() else resolved.parent
    if target_dir == home or not target_dir.exists():
        return ""
    try:
        r = subprocess.run(
            ["git", "-C", str(target_dir), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if r.returncode != 0:
            return ""
        top = Path(r.stdout.strip()).resolve()
        if top == home:
            return ""
        return str(top)
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_domain_router] detect_git_root: {type(_exc).__name__}: {_exc}\n")
        return ""


def classify_path_to_domain(path_or_text: str) -> str:
    """Map a file path, repo path, or goal text to one of the 8 canonical domains (or agt-repo-<slug>)."""
    raw = (path_or_text or "").strip()
    if not raw:
        return FALLBACK_DOMAIN
    low = raw.lower()

    if any(k in low for k in ("visual-app", "canvas-ide", "canvas_ide")):
        return "agt-visual-app"
    if any(k in low for k in ("antigravity-intercom", "intercom_jobs", "bridge_grants", "handover-inbox")):
        return "agt-intercom-board"
    if any(k in low for k in ("epoch-seal", "epochseal", "mimocode-memory-core", "hydra-bridge", "paragon-kernel", "antigravity-swe-core", "hook-cortex")):
        return "agt-epoch-seal"
    if any(k in low for k in ("hyperframes", "gflow", "flow-studio", "reverse-any-video", "remotion", "ffmpeg")):
        return "agt-media-hyperframes"
    if any(k in low for k in ("arsumbris", "ars-umbris", "graphify", "ripwire", "semantica", "knowledge-graph", "c2kg")):
        return "agt-aether-graphs"
    if any(k in low for k in ("jarvis-agent-manager", "jarvis_factory", "mimocode", "herdr", "hydra-mode")) or re.search(
        r"(?:^|[/_\-\s])omp(?:-src|[/_\-\s]|$)", low
    ):
        return "agt-jarvis-factory"
    if any(k in low for k in ("container-testing", "agy-container-test", "cloudflare-manager", "gemini-suite", "antigravity/tools", ".gemini/config")):
        return "agt-ag-setup"

    # Dynamic repo slug if path lives inside Antigravity/repos/<slug>
    m_repo = re.search(r"/repos/([a-zA-Z0-9._-]+)/?", raw)
    if m_repo:
        slug = re.sub(r"[^a-z0-9-]+", "-", m_repo.group(1).lower()).strip("-")[:32]
        if slug:
            return f"agt-repo-{slug}"

    return FALLBACK_DOMAIN


def _cache_file_path() -> Path:
    raw = os.environ.get("AGY_TDAI_DOMAIN_CACHE", "").strip()
    if raw:
        return Path(raw).expanduser()
    return _resolve_state_dir() / "tdai-domain-agents.json"


def _lock_file_path() -> Path:
    return _resolve_state_dir() / ".tdai-domain-agents.lock"


def _load_domain_cache() -> dict[str, str]:
    cf = _cache_file_path()
    if not cf.is_file():
        return {}
    try:
        data = json.loads(cf.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            agents = data.get("agents") if isinstance(data.get("agents"), dict) else data
            return {str(k): str(v) for k, v in agents.items() if isinstance(v, str) and v}
    except Exception:
        return {}
    return {}


def _save_domain_cache(team_id: str, owner_user_id: str, mapping: dict[str, str]) -> None:
    cf = _cache_file_path()
    cf.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "TdaiDomainAgents.v1",
        "team_id": team_id,
        "owner_user_id": owner_user_id,
        "updated_at": round(time.time(), 3),
        "agents": dict(sorted(mapping.items())),
    }
    tmp = cf.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, cf)


def list_live_team_agents(timeout: float = 5.0) -> list[dict[str, Any]]:
    """Query live `:8420 /v3/meta/agent/list` under shared team_id."""
    cfg = tdai_client.load_config()
    team_id = cfg["team_id"]
    out: list[dict[str, Any]] = []
    page = 1
    while page <= 10:
        resp = tdai_client._post(
            "/v3/meta/agent/list",
            {"team_id": team_id, "page": page, "page_size": 100},
            timeout=timeout,
        )
        data = resp.get("data") or {}
        items = data.get("items") or data.get("agents") or (data if isinstance(data, list) else [])
        if not isinstance(items, list) or not items:
            break
        out.extend(it for it in items if isinstance(it, dict))
        if len(items) < 100:
            break
        page += 1
    return out


def resolve_agent_id(
    domain_slug: str,
    *,
    description: str = "",
    force_refresh: bool = False,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """flock-serialized zero-403 domain meta_agent resolver & provisioner (BUG-TDAI-01)."""
    slug = (domain_slug or FALLBACK_DOMAIN).strip()
    try:
        cfg = tdai_client.load_config()
    except Exception as exc:
        return {
            "ok": False,
            "code": "TDAI_OUTPUT_DEGRADED",
            "domain_slug": slug,
            "agent_id": "",
            "team_id": "",
            "user_id": "",
            "source": "config_missing",
            "error": str(exc)[:300],
        }
    team_id = cfg["team_id"]
    owner_user_id = cfg["user_id"]

    if not force_refresh:
        cached = _load_domain_cache()
        if slug in cached and cached[slug]:
            return {
                "ok": True,
                "domain_slug": slug,
                "agent_id": cached[slug],
                "team_id": team_id,
                "user_id": owner_user_id,
                "source": "cache",
            }

    lf = _lock_file_path()
    lf.parent.mkdir(parents=True, exist_ok=True)
    with lf.open("a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            cached = _load_domain_cache()
            if not force_refresh and slug in cached and cached[slug]:
                return {
                    "ok": True,
                    "domain_slug": slug,
                    "agent_id": cached[slug],
                    "team_id": team_id,
                    "user_id": owner_user_id,
                    "source": "cache_post_lock",
                }

            # Sync with live :8420 /v3/meta/agent/list first so we never create duplicate names
            try:
                live_agents = list_live_team_agents(timeout=timeout)
                for ag in live_agents:
                    name = str(ag.get("name") or "").strip()
                    aid = str(ag.get("agent_id") or ag.get("id") or "").strip()
                    if name and aid:
                        cached[name] = aid
                if slug in cached and cached[slug]:
                    _save_domain_cache(team_id, owner_user_id, cached)
                    return {
                        "ok": True,
                        "domain_slug": slug,
                        "agent_id": cached[slug],
                        "team_id": team_id,
                        "user_id": owner_user_id,
                        "source": "live_list",
                    }

                # Provision missing domain meta_agent via POST /v3/meta/agent/create
                desc_map = {d["slug"]: d["desc"] for d in CANONICAL_DOMAINS}
                desc = description or desc_map.get(slug, f"Auto-provisioned EpochSeal v6.0 domain agent for {slug}")
                created = tdai_client._post(
                    "/v3/meta/agent/create",
                    {
                        "team_id": team_id,
                        "owner_user_id": owner_user_id,
                        "name": slug,
                        "description": desc,
                    },
                    timeout=timeout,
                )
                cdata = created.get("data") or {}
                new_aid = str(cdata.get("agent_id") or cdata.get("id") or "").strip()
                if not new_aid:
                    raise tdai_client.TdaiMemoryError(f"MISSING_AGENT_ID_IN_CREATE_RESPONSE:{cdata}")
                cached[slug] = new_aid
                _save_domain_cache(team_id, owner_user_id, cached)
                return {
                    "ok": True,
                    "domain_slug": slug,
                    "agent_id": new_aid,
                    "team_id": team_id,
                    "user_id": owner_user_id,
                    "source": "live_created",
                }
            except Exception as exc:
                # Graceful degradation to default configured agent_id when :8420 is offline
                return {
                    "ok": False,
                    "code": "TDAI_OUTPUT_DEGRADED",
                    "domain_slug": slug,
                    "agent_id": cfg["agent_id"],
                    "team_id": team_id,
                    "user_id": owner_user_id,
                    "source": "degraded_fallback",
                    "error": str(exc)[:300],
                }
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def ensure_canonical_domains_provisioned(timeout: float = 5.0) -> dict[str, Any]:
    """Ensure all 8 canonical domain meta_agents exist on live :8420 (zero HTTP 403)."""
    provisioned: dict[str, str] = {}
    errors: list[str] = []
    for item in CANONICAL_DOMAINS:
        res = resolve_agent_id(item["slug"], description=item["desc"], timeout=timeout)
        provisioned[item["slug"]] = res["agent_id"]
        if not res.get("ok"):
            errors.append(f"{item['slug']}:{res.get('error', '')}")
    return {
        "ok": len(errors) == 0,
        "count": len(provisioned),
        "domains": provisioned,
        "errors": errors,
    }


def record_domain_turn_signals(
    conv_id: str,
    signals: list[tuple[str, str]],
    *,
    cwd: str | Path | None = None,
    turn_id: str = "",
    provision_live: bool = False,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Update sticky write-weighted session_domain_anchor with true >=65% x 2-turn hysteresis (CAT-B-02).

    `signals` is a list of `(signal_kind, path_or_text)` where `signal_kind` is one of
    `goal_pin` (10), `file_write` (5), `shell_cmd` (3), `file_read` (1).
    - Pure diagnostic `file_read` signals NEVER flip an already-anchored domain!
    - Multiple `PostToolUse` calls within the SAME `turn_id` accumulate into ONE turn's bucket and
      increment `turn_count` / `consecutive_challenger_turns` AT MOST ONCE per distinct turn!
    - Generic unattributed `shell_cmd`s (which classify to `FALLBACK_DOMAIN`) NEVER challenge an
      already-anchored project domain!
    """
    def _tx(con: sqlite3.Connection) -> dict[str, Any]:
        row = con.execute(
            "SELECT domain_slug, agent_id, scores_json, challenger_slug, consecutive_challenger_turns, "
            "turn_count, last_turn_id, turn_signals_json "
            "FROM session_domain_anchor WHERE conv_id = ?",
            (conv_id,),
        ).fetchone()

        current_slug = str(row[0]) if row else ""
        current_agent_id = str(row[1]) if row else ""
        scores: dict[str, float] = json.loads(row[2]) if (row and row[2]) else {}
        challenger = str(row[3]) if row else ""
        consec = int(row[4]) if row else 0
        turn_count = int(row[5]) if row else 0
        prev_turn_id = str(row[6]) if (row and len(row) > 6 and row[6]) else ""
        prev_turn_bucket: dict[str, float] = json.loads(row[7]) if (row and len(row) > 7 and row[7]) else {}

        same_turn = bool(turn_id and prev_turn_id and turn_id == prev_turn_id)
        raw_prev_bucket: dict[str, Any] = dict(prev_turn_bucket) if same_turn else {}
        prev_mutating_counted = bool(raw_prev_bucket.pop("__mutating_counted__", False))
        turn_scores: dict[str, float] = {
            str(k): float(v) for k, v in raw_prev_bucket.items() if isinstance(v, (int, float))
        }
        has_mutating_or_goal_signal = False
        had_effective_signal = False
        for kind, raw_target in signals:
            w = float(SIGNAL_WEIGHTS.get(kind, 1))
            dom = classify_path_to_domain(raw_target)
            # CAT-B-02: Generic unattributed shell commands / scratch writes yielding FALLBACK_DOMAIN
            # must NOT hijack an already-anchored specific project domain!
            if current_slug and current_slug != FALLBACK_DOMAIN and dom == FALLBACK_DOMAIN and kind in ("shell_cmd", "file_write", "file_read"):
                continue
            had_effective_signal = True
            if kind in ("goal_pin", "file_write", "shell_cmd"):
                has_mutating_or_goal_signal = True
            # NEW-06: Dynamic agt-repo-<slug> promotes on Session 1 when mutating/goal signals exist;
            # passive read-only browsing still requires distinct_sessions >= 2 before creating a new domain.
            if dom.startswith("agt-repo-"):
                con.execute(
                    "INSERT OR IGNORE INTO domain_repo_sessions(repo_slug, conv_id, first_seen) VALUES (?, ?, ?)",
                    (dom, conv_id, time.time()),
                )
                cnt = con.execute(
                    "SELECT COUNT(DISTINCT conv_id) FROM domain_repo_sessions WHERE repo_slug = ?",
                    (dom,),
                ).fetchone()[0]
                if cnt < 2 and kind not in ("goal_pin", "file_write", "shell_cmd"):
                    dom = FALLBACK_DOMAIN
            turn_scores[dom] = turn_scores.get(dom, 0.0) + w
            scores[dom] = round(scores.get(dom, 0.0) * 0.75 + w, 3)

        # If already anchored and every incoming signal was ignored FALLBACK_DOMAIN noise, leave turn state untouched!
        if current_slug and not had_effective_signal:
            return {
                "conv_id": conv_id,
                "domain_slug": current_slug,
                "agent_id": current_agent_id,
                "flipped": False,
                "challenger_slug": challenger,
                "consecutive_challenger_turns": consec,
                "turn_count": turn_count,
                "scores": scores,
            }

        # Fallback git root detection if no explicit signals and no current anchor yet
        if not turn_scores and not current_slug:
            git_root = detect_git_root(cwd)
            inferred = classify_path_to_domain(git_root) if git_root else FALLBACK_DOMAIN
            turn_scores[inferred] = 1.0
            scores[inferred] = 1.0

        flipped = False
        mutating_counted = prev_mutating_counted
        if not current_slug:
            # First anchor assignment
            current_slug = max(turn_scores.items(), key=lambda kv: kv[1])[0] if turn_scores else FALLBACK_DOMAIN
            challenger = ""
            consec = 0
            mutating_counted = has_mutating_or_goal_signal
        elif turn_scores and has_mutating_or_goal_signal:
            # Compute challenger share on THIS turn (write/goal/cmd weighted)
            total_turn = sum(turn_scores.values())
            top_dom, top_val = max(turn_scores.items(), key=lambda kv: kv[1])
            share = (top_val / total_turn) if total_turn > 0 else 0.0
            if top_dom != current_slug and share >= HYSTERESIS_SHARE_THRESHOLD:
                if same_turn and prev_mutating_counted:
                    # Already counted this operator turn's challenger increment; keep same consec!
                    if top_dom != challenger:
                        challenger = top_dom
                        consec = max(1, consec)
                else:
                    if top_dom == challenger:
                        consec += 1
                    else:
                        challenger = top_dom
                        consec = 1
                mutating_counted = True
                if consec >= HYSTERESIS_CONSECUTIVE_TURNS:
                    current_slug = top_dom
                    challenger = ""
                    consec = 0
                    flipped = True
            elif not (same_turn and prev_mutating_counted):
                challenger = ""
                consec = 0
                mutating_counted = True
        else:
            # Pure diagnostic file_read turns NEVER flip anchor or burn mutating_counted!
            pass

        if not same_turn:
            turn_count += 1
        eff_turn_id = turn_id or prev_turn_id
        persisted_bucket: dict[str, Any] = dict(turn_scores)
        if mutating_counted:
            persisted_bucket["__mutating_counted__"] = True

        con.execute(
            """
            INSERT INTO session_domain_anchor(
                conv_id, domain_slug, agent_id, scores_json,
                challenger_slug, consecutive_challenger_turns, turn_count,
                last_turn_id, turn_signals_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(conv_id) DO UPDATE SET
                domain_slug = excluded.domain_slug,
                agent_id = excluded.agent_id,
                scores_json = excluded.scores_json,
                challenger_slug = excluded.challenger_slug,
                consecutive_challenger_turns = excluded.consecutive_challenger_turns,
                turn_count = excluded.turn_count,
                last_turn_id = excluded.last_turn_id,
                turn_signals_json = excluded.turn_signals_json,
                updated_at = excluded.updated_at
            """,
            (
                conv_id,
                current_slug,
                current_agent_id,
                json.dumps(scores),
                challenger,
                consec,
                turn_count,
                eff_turn_id,
                json.dumps(persisted_bucket),
                time.time(),
            ),
        )
        return {
            "conv_id": conv_id,
            "domain_slug": current_slug,
            "agent_id": current_agent_id,
            "flipped": flipped,
            "challenger_slug": challenger,
            "consecutive_challenger_turns": consec,
            "turn_count": turn_count,
            "scores": scores,
        }

    # Ensure tables exist before opening write tx (never hold SQLite lock during live HTTP provisioning!)
    _init_con = open_db(db_path)
    try:
        _ensure_router_tables(_init_con)
    finally:
        _init_con.close()

    res = run_write_tx(_tx, db_path=db_path)
    if provision_live and (res["flipped"] or not res["agent_id"]):
        prov = resolve_agent_id(res["domain_slug"])
        new_aid = str(prov.get("agent_id") or "")
        if new_aid:
            def _stamp_aid(con: sqlite3.Connection) -> None:
                con.execute(
                    "UPDATE session_domain_anchor SET agent_id = ?, updated_at = ? WHERE conv_id = ?",
                    (new_aid, time.time(), conv_id),
                )
            run_write_tx(_stamp_aid, db_path=db_path)
            res["agent_id"] = new_aid
    return res


def get_session_domain_anchor(conv_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    con = open_db(db_path)
    _ensure_router_tables(con)
    try:
        row = con.execute(
            "SELECT domain_slug, agent_id, scores_json, challenger_slug, consecutive_challenger_turns, turn_count "
            "FROM session_domain_anchor WHERE conv_id = ?",
            (conv_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "conv_id": conv_id,
            "domain_slug": row[0],
            "agent_id": row[1],
            "scores": json.loads(row[2] or "{}"),
            "challenger_slug": row[3],
            "consecutive_challenger_turns": int(row[4]),
            "turn_count": int(row[5]),
        }
    finally:
        con.close()

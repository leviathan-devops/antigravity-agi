#!/usr/bin/env python3
"""tdai_hot_gc.py — L1 TencentDB Hot External Context Window & Relevance Garbage Collector.

Implements EPOCH_SEAL_AND_ANTIVIRUS_OVERHAUL_BLUEPRINT_v1.0.md §4–§5, §7, §10 (Phase 1):
  - Maintains `hot_fact_index` inside `~/.gemini/config/state/epoch_continuity.sqlite` (WAL).
  - Computes derived Heat Score per fact:
      H(fact) = 0.50 * exp(-delta_epochs / 3.0)
              + 0.35 * min(1.0, log2(1 + access_count) / 3.0)
              + 0.15 * class_weight
  - Keeps top HOT_L1_CAP (24) hottest facts in `L1_HOT` for instant SnapCompact recall.
  - Automatically downshifts idle unaccessed facts (H < 0.35 and delta_epochs >= 4) from
    `L1_HOT` -> `L2_WARM_ARCHIVED` + O(1) `epoch-archive://` K-pointer (never deletes from
    TencentDB; keeps the hot top bounded across 500–1,000 compactions).
  - Flags frequently recalled facts (access_count >= 3 across >= 2 epochs) as `promote_l2=1`.
"""
from __future__ import annotations
import sys

import hashlib
import math
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import epochseal_continuity_core as epoch_continuity

HOT_L1_CAP = int(os.environ.get("AGY_HOT_L1_CAP", "24"))
DOWNSHIFT_THRESHOLD = float(os.environ.get("AGY_HOT_GC_THRESHOLD", "0.35"))
DOWNSHIFT_IDLE_EPOCHS = int(os.environ.get("AGY_L1_TO_L2_DOWNSHIFT_EPOCHS", "4"))
PROMOTE_ACCESS_MIN = 3
PROMOTE_EPOCH_SPAN_MIN = 2

CLASS_WEIGHTS: dict[str, float] = {
    "W5": 1.00,
    "W4": 0.90,
    "W3": 0.75,
    "W2": 0.55,
    "W1": 0.25,
    "decision": 0.85,
    "root_cause": 0.85,
    "fact": 0.65,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _fact_id(topic_key: str, summary: str) -> str:
    raw = re.sub(r"\s+", " ", f"{topic_key}:{summary}".strip().lower())
    return "hf-" + hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:14]


def compute_heat(
    delta_epochs: int,
    access_count: int,
    class_weight: float = 0.65,
) -> float:
    """Derived heat formula with exponential epoch decay on both recency and access_count (D-H3)."""
    d = max(0, int(delta_epochs))
    ac = max(0, int(access_count))
    cw = max(0.0, min(1.0, float(class_weight)))
    recency = 0.50 * math.exp(-d / 3.0)
    freq_decay = math.exp(-d / 4.0)
    freq = 0.35 * min(1.0, math.log2(1.0 + ac) / 3.0) * freq_decay
    cls = 0.15 * cw
    return round(recency + freq + cls, 4)


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    con = epoch_continuity._connect(db_path)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS hot_fact_index (
            session_id TEXT NOT NULL,
            fact_id TEXT NOT NULL,
            tier TEXT NOT NULL DEFAULT 'L1_HOT',
            topic_key TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL,
            class_weight REAL NOT NULL DEFAULT 0.65,
            created_epoch INTEGER NOT NULL DEFAULT 0,
            last_accessed_epoch INTEGER NOT NULL DEFAULT 0,
            access_count INTEGER NOT NULL DEFAULT 0,
            heat_score REAL NOT NULL DEFAULT 0.65,
            promote_l2 INTEGER NOT NULL DEFAULT 0,
            tdai_ref TEXT NOT NULL DEFAULT '',
            downshifted_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (session_id, fact_id)
        );
        CREATE INDEX IF NOT EXISTS idx_hot_fact_tier
            ON hot_fact_index(session_id, tier, heat_score DESC);
        """
    )
    return con


def register_hot_fact(
    session_id: str,
    summary: str,
    epoch_num: int,
    topic_key: str = "",
    weight_class: str = "fact",
    tdai_ref: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Insert or refresh an atomic fact in L1_HOT with initial Heat Score >= 0.55."""
    clean = re.sub(r"\s+", " ", (summary or "").strip())[:260]
    if not session_id or len(clean) < 12:
        return {"ok": False, "reason": "EMPTY_OR_SHORT"}
    tk = re.sub(r"[^a-zA-Z0-9._:/-]+", "-", (topic_key or "general").strip().lower())[:64] or "general"
    # EpochSeal v7.0 T4 Zero-Cloning Law: Brain-4 Semantica reasoning/pointers NEVER clone into Brain-1 L1_HOT
    raw_tk_low = (topic_key or "").strip().lower()
    if (
        tk in ("semantica_pointer", "semantica-pointer", "semantica_reasoning", "semantica-reasoning")
        or tk.startswith(("semantica_reasoning", "semantica-reasoning"))
        or "semantica_reasoning" in raw_tk_low
    ):
        return {"ok": False, "reason": "ZERO_CLONING_SKIPPED"}
    cw = CLASS_WEIGHTS.get(weight_class, 0.65)
    fid = _fact_id(tk, clean)
    now = _now_iso()
    heat = compute_heat(0, 0, cw)

    con = _connect(db_path)
    try:
        con.execute(
            """
            INSERT INTO hot_fact_index
                (session_id, fact_id, tier, topic_key, summary, class_weight,
                 created_epoch, last_accessed_epoch, access_count, heat_score,
                 promote_l2, tdai_ref, created_at, updated_at)
            VALUES (?, ?, 'L1_HOT', ?, ?, ?, ?, ?, 0, ?, 0, ?, ?, ?)
            ON CONFLICT(session_id, fact_id) DO UPDATE SET
                tier = 'L1_HOT',
                last_accessed_epoch = MAX(hot_fact_index.last_accessed_epoch, excluded.last_accessed_epoch),
                access_count = hot_fact_index.access_count + 1,
                heat_score = MAX(hot_fact_index.heat_score, excluded.heat_score),
                tdai_ref = CASE WHEN excluded.tdai_ref != '' THEN excluded.tdai_ref ELSE hot_fact_index.tdai_ref END,
                downshifted_at = NULL,
                updated_at = excluded.updated_at
            """,
            (session_id, fid, tk, clean, cw, int(epoch_num), int(epoch_num), heat, tdai_ref[:140], now, now),
        )
        con.commit()
    finally:
        con.close()

    if tdai_ref:
        try:
            epoch_continuity.register_pointer(
                session_id, "tdai", tdai_ref, f"hot-l1:{tk}", int(epoch_num), verified_ok=True, db_path=db_path
            )
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_hot_fact_gc] register_hot_fact: {type(_exc).__name__}: {_exc}\n")
    return {"ok": True, "fact_id": fid, "tier": "L1_HOT", "heat_score": heat}


_RECALL_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "what", "how", "why",
    "when", "where", "which", "does", "did", "was", "were", "are", "have", "has",
    "into", "about", "using", "check", "show", "get", "all", "our", "your",
})


def _tokenize_recall(text: str) -> list[str]:
    """Extract normalized alphanumeric tokens (>=3 chars), splitting hyphens/underscores and stripping stopwords."""
    raw = re.findall(r"[a-zA-Z0-9]{3,}", (text or "").lower())
    seen: set[str] = set()
    out: list[str] = []
    for tok in raw:
        if tok in _RECALL_STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
    return out[:14]


def record_recall_hit(
    session_id: str,
    query: str,
    epoch_num: int,
    fact_ids: list[str] | None = None,
    db_path: Path | None = None,
) -> dict[str, int]:
    """Boost heat & access_count for facts matched by tdai_recall / tdai_kb_lookup (RL frequency feedback).
    Matches on explicit fact_ids, normalized topic_key token overlap, OR >=2 summary keyword hits."""
    if not session_id:
        return {"boosted": 0, "promoted": 0}
    terms = _tokenize_recall(query)
    now = _now_iso()
    boosted = 0
    promoted = 0
    con = _connect(db_path)
    try:
        rows = con.execute(
            """
            SELECT fact_id, topic_key, summary, class_weight, created_epoch, access_count, tier
            FROM hot_fact_index
            WHERE session_id = ? AND tier IN ('L1_HOT', 'L2_WARM_ARCHIVED')
            """,
            (session_id,),
        ).fetchall()
        for fid, tk, summ, cw, cr_ep, ac, tier in rows:
            tk_low = str(tk or "").strip().lower()
            # D-H3: Never let generic query tokens ("epoch", "seal") resurrect ancient raw tool rows into L1_HOT
            if tk_low in ("file_mutated", "cmd_ran", "cmd_verified") and not (fact_ids and fid in fact_ids):
                continue
            matched = False
            if fact_ids and fid in fact_ids:
                matched = True
            elif terms:
                tk_tokens = set(_tokenize_recall(str(tk or "")))
                hay_tokens = set(_tokenize_recall(f"{tk} {summ}"))
                hay_str = f"{tk} {summ}".lower()
                topic_overlap = any(len(t) >= 4 and (t in tk_tokens or t in str(tk or "").lower()) for t in terms)
                kw_hits = sum(1 for t in terms if (t in hay_tokens or t in hay_str))
                matched = topic_overlap or (kw_hits >= min(2, len(terms)))
            if not matched:
                continue
            new_ac = int(ac) + 1
            new_heat = compute_heat(0, new_ac, float(cw))
            # Promote to L2 durable candidate when RL recall hits reach >= PROMOTE_ACCESS_MIN (3)
            should_promote = 1 if new_ac >= PROMOTE_ACCESS_MIN else 0
            if should_promote:
                promoted += 1
            con.execute(
                """
                UPDATE hot_fact_index
                SET tier = 'L1_HOT',
                    last_accessed_epoch = ?,
                    access_count = ?,
                    heat_score = ?,
                    promote_l2 = MAX(promote_l2, ?),
                    downshifted_at = NULL,
                    updated_at = ?
                WHERE session_id = ? AND fact_id = ?
                """,
                (int(epoch_num), new_ac, new_heat, should_promote, now, session_id, fid),
            )
            boosted += 1
        con.commit()
    finally:
        con.close()
    return {"boosted": boosted, "promoted": promoted}


_FILE_PATH_IN_PARENS_RE = re.compile(r"\((/[^()\n]+)\)")


def _extract_mutated_file_path(topic_key: str, summary: str) -> str | None:
    """Return absolute file path embedded in a `file_mutated` summary, if any."""
    if topic_key != "file_mutated":
        return None
    m = _FILE_PATH_IN_PARENS_RE.search(summary or "")
    if not m:
        return None
    cand = m.group(1).strip()
    # Ignore visibly truncated paths (e.g., ".../scripts/tdai_hook" cut at summary cap) unless exact file/dir exists
    return cand if cand.startswith("/") else None


def _is_dead_mutated_path(topic_key: str, summary: str) -> bool:
    """BUG-05 Fix: True when a `file_mutated` entry points to a deleted file or deleted parent directory."""
    cand = _extract_mutated_file_path(topic_key, summary)
    if not cand:
        return False
    try:
        p = Path(cand)
        if p.exists():
            return False
        # Only declare dead if path looks complete (has extension or closed paren matched a full path)
        # OR its immediate parent directory was deleted (e.g. nuclear-reset deleted `m1/` directory!).
        if p.suffix or not p.parent.exists():
            return True
    except OSError:
        return False
    return False


def run_gc_tick(
    session_id: str,
    epoch_num: int,
    hot_cap: int = HOT_L1_CAP,
    downshift_threshold: float = DOWNSHIFT_THRESHOLD,
    idle_epochs: int = DOWNSHIFT_IDLE_EPOCHS,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Recompute Heat Scores, prune deleted `file_mutated` paths, downshift cold L1 -> L2, and enforce HOT_L1_CAP."""
    if not session_id:
        return {"hot_l1": 0, "downshifted_now": 0, "promoted_candidates": 0, "pruned_dead_files": 0}
    now = _now_iso()
    downshifted_now = 0
    promoted_candidates = 0
    pruned_dead_files = 0
    con = _connect(db_path)
    try:
        rows = con.execute(
            """
            SELECT fact_id, topic_key, summary, class_weight, created_epoch,
                   last_accessed_epoch, access_count, tdai_ref
            FROM hot_fact_index
            WHERE session_id = ? AND tier = 'L1_HOT'
            """,
            (session_id,),
        ).fetchall()

        scored: list[tuple[float, str, int, int, str, str]] = []
        for fid, tk, summ, cw, cr_ep, last_ep, ac, ref in rows:
            # BUG-05 Fix: Immediately archive `file_mutated` rows whose file/directory no longer exists on disk
            if _is_dead_mutated_path(str(tk or ""), str(summ or "")):
                con.execute(
                    """
                    UPDATE hot_fact_index
                    SET tier = 'L2_WARM_ARCHIVED', heat_score = 0.0, promote_l2 = 0,
                        downshifted_at = ?, updated_at = ?
                    WHERE session_id = ? AND fact_id = ?
                    """,
                    (now, now, session_id, fid),
                )
                downshifted_now += 1
                pruned_dead_files += 1
                continue

            delta = max(0, int(epoch_num) - int(last_ep))
            age_epochs = max(0, int(epoch_num) - int(cr_ep))
            h = compute_heat(delta, int(ac), float(cw))
            tk_low = str(tk or "").strip().lower()
            is_stale_raw_tool = tk_low in ("file_mutated", "cmd_ran", "cmd_verified") and age_epochs >= 3
            promote = 1 if (not is_stale_raw_tool and int(ac) >= PROMOTE_ACCESS_MIN and age_epochs >= PROMOTE_EPOCH_SPAN_MIN) else 0
            if promote:
                promoted_candidates += 1
            if is_stale_raw_tool or (h < downshift_threshold and delta >= idle_epochs):
                con.execute(
                    """
                    UPDATE hot_fact_index
                    SET tier = 'L2_WARM_ARCHIVED', heat_score = ?, promote_l2 = MAX(promote_l2, ?),
                        downshifted_at = ?, updated_at = ?
                    WHERE session_id = ? AND fact_id = ?
                    """,
                    (h, promote, now, now, session_id, fid),
                )
                downshifted_now += 1
            else:
                con.execute(
                    """
                    UPDATE hot_fact_index
                    SET heat_score = ?, promote_l2 = MAX(promote_l2, ?), updated_at = ?
                    WHERE session_id = ? AND fact_id = ?
                    """,
                    (h, promote, now, session_id, fid),
                )
                scored.append((h, fid, int(ac), delta, tk, ref))

        # Enforce hard HOT_L1_CAP by downshifting lowest-heat overflow to L2_WARM_ARCHIVED
        if len(scored) > hot_cap:
            scored.sort(key=lambda x: (x[0], x[2]), reverse=True)
            for h, fid, _ac, _d, _tk, _ref in scored[hot_cap:]:
                con.execute(
                    """
                    UPDATE hot_fact_index
                    SET tier = 'L2_WARM_ARCHIVED', heat_score = ?, downshifted_at = ?, updated_at = ?
                    WHERE session_id = ? AND fact_id = ?
                    """,
                    (h, now, now, session_id, fid),
                )
                downshifted_now += 1

        con.commit()
        hot_l1 = int(
            con.execute(
                "SELECT COUNT(*) FROM hot_fact_index WHERE session_id = ? AND tier = 'L1_HOT'",
                (session_id,),
            ).fetchone()[0]
        )
        warm_l2 = int(
            con.execute(
                "SELECT COUNT(*) FROM hot_fact_index WHERE session_id = ? AND tier = 'L2_WARM_ARCHIVED'",
                (session_id,),
            ).fetchone()[0]
        )
        return {
            "hot_l1": hot_l1,
            "warm_l2": warm_l2,
            "downshifted_now": downshifted_now,
            "promoted_candidates": promoted_candidates,
            "pruned_dead_files": pruned_dead_files,
        }
    finally:
        con.close()


def render_hot_l1_block(
    session_id: str,
    epoch_num: int,
    limit: int = 6,
    max_chars: int = 850,
    db_path: Path | None = None,
) -> str:
    """Render top hot L1 facts + L2 archive rollup with deleted-file pruning & exponential epoch decay (BUG-05)."""
    con = _connect(db_path)
    try:
        raw_rows = con.execute(
            """
            SELECT fact_id, topic_key, summary, heat_score, access_count, promote_l2, last_accessed_epoch, updated_at
            FROM hot_fact_index
            WHERE session_id = ? AND tier = 'L1_HOT'
            ORDER BY updated_at DESC
            LIMIT 40
            """,
            (session_id,),
        ).fetchall()
        l2_cnt = int(
            con.execute(
                "SELECT COUNT(*) FROM hot_fact_index WHERE session_id = ? AND tier = 'L2_WARM_ARCHIVED'",
                (session_id,),
            ).fetchone()[0]
        )
        # Filter out deleted file_mutated paths and rank by epoch-decayed effective heat
        live_scored: list[tuple[float, str, str, str, float, int, int, int, str]] = []
        dead_ids: list[str] = []
        for fid, tk, summ, h, ac, prom, last_ep, upd in raw_rows:
            if _is_dead_mutated_path(str(tk or ""), str(summ or "")):
                dead_ids.append(str(fid))
                continue
            delta = max(0, int(epoch_num) - int(last_ep or 0))
            decay = 0.5 ** delta
            decayed_hits = float(ac or 0) * decay
            eff_score = float(h or 0.0) * decay + (0.08 * decayed_hits)
            live_scored.append(
                (eff_score, str(fid), str(tk), str(summ), float(h or 0.0), int(ac or 0), int(prom or 0), int(last_ep or 0), str(upd or ""))
            )
        if dead_ids:
            now = _now_iso()
            for dfid in dead_ids:
                con.execute(
                    """
                    UPDATE hot_fact_index
                    SET tier = 'L2_WARM_ARCHIVED', heat_score = 0.0, promote_l2 = 0,
                        downshifted_at = ?, updated_at = ?
                    WHERE session_id = ? AND fact_id = ?
                    """,
                    (now, now, session_id, dfid),
                )
            con.commit()
            l2_cnt += len(dead_ids)
        hot_cnt = len(live_scored)
    finally:
        con.close()

    # ES-BUG-07: Break flat-heat ties by newest (last_accessed_epoch, updated_at) so latest curated facts always surface first
    live_scored.sort(key=lambda x: (round(x[0], 6), x[7], x[8], x[4], x[5]), reverse=True)
    rows = live_scored[: max(1, int(limit))]
    if not rows and l2_cnt == 0:
        return ""
    lines = [f"[HOT-L1-WINDOW epoch=#{epoch_num} | L1_HOT={hot_cnt}/{HOT_L1_CAP} | L2_ARCHIVED={l2_cnt}]"]
    used = len(lines[0])
    footer = f"- (L2 archive: {l2_cnt} cold facts downshifted; query via tdai_recall)" if l2_cnt > 0 else ""
    footer_cost = (len(footer) + 1) if footer else 0
    for _eff, _fid, tk, summ, h, ac, prom, _lep, _upd in rows:
        badge = "★L2" if prom else f"H={h:.2f}"
        clean_summ = epoch_continuity.trim_at_sentence_boundary(summ, 120)
        row_line = f"- [{tk}|{badge}|hits={ac}] {clean_summ}"
        if used + len(row_line) + 1 + footer_cost > max_chars:
            break
        lines.append(row_line)
        used += len(row_line) + 1
    if footer and used + footer_cost <= max_chars:
        lines.append(footer)
    return "\n".join(lines)

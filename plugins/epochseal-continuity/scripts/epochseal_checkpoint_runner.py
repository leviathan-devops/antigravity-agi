#!/usr/bin/env python3
"""epochseal_checkpoint_runner.py — Single 2-Hop Detached Hydrogen Curator & Unified Pure-V6 Sink Runner.

Standalone (ZERO cross-plugin Python imports; passes Lock 1 AST isolation):
  1. Acquires non-blocking exclusive fcntl.flock on `sessions/<cid>/.runner.lock` (exits 0 if busy).
  2. Loads standalone `~/.gemini/config/state/epochseal_config.json` (curatorModel, curatorEffort,
     curatorTimeoutSec=25, curatorBatchMax=24, enableSemanticaV7=false).
  3. Reads ACID SQLite `delta_staging_ring WHERE session_id=? AND prefilter_keep=1 AND curated=0 LIMIT 24`.
  4. Invokes ONE isolated `agy --print` Hydrogen curator subprocess:
     - cwd=/tmp/agy-epochseal-curator-cwd (empty dir; zero workspace indexing delay)
     - AGY_DISABLE_HOOKS=1 + AGY_STOP_REVIEWER_CHILD=1 (AP-F9 zero hook recursion bomb)
     - aligned `--model gemini-4-hydrogen-<effort> --effort <effort>` + `--print-timeout`
  5. Verifies strict `CurationVerdictV1` grounding (`verify_curator_grounding`: row_id membership,
     zero `<USER_REQUEST>`/`<CONTEXT_SUMMARY>` tags, disk-path existence or batch provenance -> `receipt_sha16`).
  6. Appends `## [CURATION REVIEW | ...]` (`KEPT`/`DISCARDED` + reasons + `receipt_sha16`) to
     append-only `sessions/<cid>/durable-facts.md`.
  7. Runs unified fan-out:
     - `bun epoch-memory-cli.ts write-checkpoint --mode hydrogen --curated-json <tmp>` (writes checkpoint.md + memory_fts)
     - `bun epoch-memory-cli.ts ingest-history` (verbatim history_fts when transcript exists)
     - `bun epoch-memory-cli.ts distill` (byte-safe MEMORY.md + memory_fts reconcile)
     - `hot_fact_index` (`L1_HOT`) + TencentDB `:8420` (`is_tdai_response_ok` -> `AUTO_FLUSHED` or `TDAI_FLUSH_DEFERRED_LOCAL`)
     - Atomically commits SQLite `curated=1, verdict='KEEP'|'DISCARD'`.
  8. On timeout / malformed JSON / ungrounded error (`SW-2`): invokes deterministic `#2888` Grace Fallback
     (`modeUsed="grace_fallback_2888"`), leaves `curated=0` untouched for retry, and emits explicit telemetry.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import epochseal_continuity_core as epoch_continuity  # noqa: E402
import epochseal_hot_fact_gc as hot_gc  # noqa: E402
import epochseal_memory_http_bridge as bridge  # noqa: E402

CURATOR_EMPTY_CWD = Path("/tmp/agy-epochseal-curator-cwd")
_KNOWN_FS_ROOTS = frozenset({
    "home", "tmp", "var", "etc", "opt", "usr", "workspace", "sandbox",
    "root", "srv", "mnt", "data", "nonexistent", "fake", "app", "src", "proc", "sys", "dev",
})
_ABS_PATH_RE = re.compile(r"(?<![A-Za-z0-9_.:/])/([a-z][a-z0-9_-]{1,24})/[A-Za-z0-9._/@:-]+")
_RAW_CHAT_TAG_RE = re.compile(r"<(?:USER_REQUEST|CONTEXT_SUMMARY|SYSTEM_MESSAGE|ADDITIONAL_METADATA)>", re.I)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def resolve_agy_bin() -> str:
    for cand in (
        os.environ.get("AGY_CLI_BIN", ""),
        str(Path.home() / ".local/bin/agy"),
        "/opt/agy",
        shutil.which("agy") or "",
    ):
        if cand and Path(cand).exists():
            return cand
    return str(Path.home() / ".local/bin/agy")


def resolve_bun_bin() -> str:
    return shutil.which("bun") or (
        str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else ""
    )


def resolve_epoch_memory_cli() -> Path | None:
    cli = Path(__file__).resolve().parent.parent / "mimocode-memory-core" / "epoch-memory-cli.ts"
    return cli if cli.is_file() else None


def resolve_curator_empty_cwd() -> str:
    try:
        CURATOR_EMPTY_CWD.mkdir(parents=True, exist_ok=True)
        return str(CURATOR_EMPTY_CWD)
    except Exception:
        return "/tmp"


def resolve_curator_isolated_home() -> str:
    """Create/reuse a zero-MCP, zero-plugin, zero-DB curator HOME so `agy --print` boots in ~2-4s
    without starting host MCP servers or locking/polluting Antigravity Desktop's antigravity.db."""
    real_home = Path.home()
    h8 = hashlib.sha256(str(real_home).encode("utf-8")).hexdigest()[:8]
    iso = Path(tempfile.gettempdir()) / f"agy-epochseal-curator-home-{os.getuid()}-{h8}"
    try:
        (iso / ".gemini" / "antigravity").mkdir(parents=True, exist_ok=True)
        (iso / ".gemini" / "config" / "plugins").mkdir(parents=True, exist_ok=True)
        (iso / ".gemini" / "config" / "skills").mkdir(parents=True, exist_ok=True)
        (iso / ".gemini" / "config" / "state").mkdir(parents=True, exist_ok=True)
        for mc in (
            iso / ".gemini" / "config" / "mcp_config.json",
            iso / ".gemini" / "antigravity" / "mcp_config.json",
        ):
            if not mc.is_file():
                mc.write_text('{"mcpServers":{}}\n', encoding="utf-8")

        for rel in (
            ".config/antigravity",
            ".gemini/antigravity/installation_id",
            ".gemini/antigravity/user_settings.pb",
            ".gemini/oauth_creds.json",
            ".gemini/google_accounts.json",
            ".gemini/settings.json",
        ):
            src = real_home / rel
            dst = iso / rel
            if src.exists() and not dst.exists() and not dst.is_symlink():
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    dst.symlink_to(src)
                except OSError:
                    pass

        ag_dir = real_home / ".gemini" / "antigravity"
        if ag_dir.is_dir():
            skip_names = {
                "brain", "mcp", "mcp_config.json", "logs", "code_tracker",
                "implicit", "knowledge", "conversations", "browser_recordings",
            }
            for item in sorted(ag_dir.iterdir()):
                if item.name in skip_names or item.name.endswith(
                    (".db", ".sqlite", ".sqlite-wal", ".sqlite-shm", ".log")
                ):
                    continue
                dst = iso / ".gemini" / "antigravity" / item.name
                if not dst.exists() and not dst.is_symlink():
                    try:
                        dst.symlink_to(item)
                    except OSError:
                        pass
        return str(iso)
    except Exception:
        return str(real_home)


def build_curator_subprocess_env() -> dict[str, str]:
    """AP-F9 recursion-proof child env: strictly disables all hooks, stop-reviewer recursion, and host MCP boot."""
    env = dict(os.environ)
    env["HOME"] = resolve_curator_isolated_home()
    env["AGY_DISABLE_HOOKS"] = "1"
    env["AGY_STOP_REVIEWER_CHILD"] = "1"
    env["AGY_DISABLE_DETACHED_WRITER"] = "1"
    return env


def build_aligned_hydrogen_model(base_model: str, effort: str) -> tuple[str, str]:
    eff = (effort or "high").strip().lower()
    if eff not in ("low", "medium", "high", "xhigh"):
        eff = "high"
    m = (base_model or "gemini-4-hydrogen").strip()
    if re.search(r"-(?:low|medium|high|xhigh)$", m):
        aligned = re.sub(r"-(?:low|medium|high|xhigh)$", f"-{eff}", m)
    else:
        aligned = f"{m}-{eff}"
    return aligned, eff


def _parse_json_object(raw: str) -> dict[str, Any] | None:
    txt = (raw or "").strip()
    if not txt:
        return None
    # 1. Try direct JSON parse first (D-H10: never let an inner fenced block clobber a valid outer JSON object)
    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # 2. Try outer {...} span across the entire response
    start = txt.find("{")
    end = txt.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(txt[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    # 3. Try markdown fenced ```json ... ``` blocks without mutating txt
    for m in re.finditer(r"```(?:json)?\s*([\s\S]*?)```", txt):
        cand = m.group(1).strip()
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _extract_section1_macro_intent(md_root: Path, conv_id: str) -> str:
    ckpt_path = md_root / "sessions" / conv_id / "checkpoint.md"
    if not ckpt_path.is_file():
        return "(none yet)"
    try:
        txt = ckpt_path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^## §1 [^\n]*\n([\s\S]*?)(?=^## |\Z)", txt, re.M)
        if m:
            return m.group(1).strip()[:500]
    except Exception:
        pass
    return "(none yet)"


_FILE_TARGET_RE = re.compile(r"\((/[^()\n]+)\)")
_XML_BLOCK_STRIP_RE = re.compile(r"<(?:ADDITIONAL_METADATA|CONTEXT_SUMMARY|SYSTEM_MESSAGE)>[\s\S]*?</(?:ADDITIONAL_METADATA|CONTEXT_SUMMARY|SYSTEM_MESSAGE)>", re.I)


def _strip_xml_wrappers(text: str) -> str:
    s = _XML_BLOCK_STRIP_RE.sub("", str(text or ""))
    s = re.sub(r"</?(?:USER_REQUEST|ADDITIONAL_METADATA|CONTEXT_SUMMARY|SYSTEM_MESSAGE)>", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def extract_transcript_context_window(
    transcript_path: str,
    step_indices: list[int],
    *,
    max_chars: int = 3600,
) -> str:
    """Read real `transcript.jsonl` (or `transcript_full.jsonl` fallback) around `[min(steps)-4 .. max(steps)+2]`
    so Hydrogen sees the FULL macro conversation story surrounding each staged durable fact!"""
    if not transcript_path:
        return "(transcript unavailable)"
    tp = Path(transcript_path).expanduser()
    if not tp.is_file():
        return "(transcript unavailable)"
    # Prefer transcript_full.jsonl only when compact transcript lacks entries; default to compact for speed
    valid_steps = sorted({int(s) for s in (step_indices or []) if int(s) > 0})
    lo = max(0, valid_steps[0] - 5) if valid_steps else -1
    hi = (valid_steps[-1] + 3) if valid_steps else -1

    latest_user_before: tuple[int, str] | None = None
    window_events: list[tuple[int, str]] = []
    tail_fallback: list[tuple[int, str]] = []

    def _summarize_row(obj: dict[str, Any]) -> tuple[int, str] | None:
        step = int(obj.get("step_index") or obj.get("stepIdx") or 0)
        rtype = str(obj.get("type") or "").upper()
        if rtype == "USER_INPUT" and str(obj.get("source") or "").upper() != "SYSTEM":
            txt = _strip_xml_wrappers(str(obj.get("content") or ""))
            if txt:
                return step, f"[Step {step} OPERATOR]: {epoch_continuity.trim_at_sentence_boundary(txt, 420)}"
        elif rtype == "PLANNER_RESPONSE":
            txt = _strip_xml_wrappers(str(obj.get("content") or obj.get("response") or ""))
            if txt:
                return step, f"[Step {step} ASSISTANT]: {epoch_continuity.trim_at_sentence_boundary(txt, 380)}"
            # Also capture tool call intents if response text is empty
            tcs = obj.get("tool_calls") or obj.get("toolCalls")
            if isinstance(tcs, list) and tcs:
                names = [str((tc.get("name") if isinstance(tc, dict) else tc) or "") for tc in tcs[:4]]
                names = [n for n in names if n]
                if names:
                    return step, f"[Step {step} TOOLS]: {', '.join(names)}"
        elif rtype in ("TOOL_RESULT", "RUN_COMMAND", "COMMAND_STATUS", "GENERIC"):
            raw_out = str(obj.get("output") or obj.get("content") or obj.get("error") or "")
            # Strip Antigravity GENERIC timestamp boilerplate ("Created At: ... / Completed At: ...")
            kept_lines = [
                ln.strip()
                for ln in raw_out.splitlines()
                if ln.strip() and not ln.strip().startswith(("Created At:", "Completed At:", "Showing lines ", "Showing binary file"))
            ]
            out = _strip_xml_wrappers(" | ".join(kept_lines[-4:]) if kept_lines else raw_out)
            if out and not out.startswith("OK"):
                return step, f"[Step {step} OUTCOME]: {epoch_continuity.trim_at_sentence_boundary(out, 240)}"
        return None

    try:
        with tp.open("r", encoding="utf-8", errors="replace") as fh:
            for raw_line in fh:
                ln = raw_line.strip()
                if not ln or not ln.startswith("{"):
                    continue
                try:
                    obj = json.loads(ln)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                summ = _summarize_row(obj)
                if not summ:
                    continue
                st_i, label = summ
                tail_fallback.append(summ)
                if len(tail_fallback) > 14:
                    tail_fallback.pop(0)
                if valid_steps:
                    if st_i <= lo and "[Step" in label and " OPERATOR]:" in label:
                        latest_user_before = summ
                    if lo <= st_i <= hi:
                        window_events.append(summ)
    except Exception:
        return "(transcript unreadable)"

    chosen: list[str] = []
    if window_events:
        if latest_user_before and (not window_events or latest_user_before[0] < window_events[0][0]):
            chosen.append(latest_user_before[1])
        for _s, lbl in window_events:
            chosen.append(lbl)
    elif tail_fallback:
        chosen = [lbl for _s, lbl in tail_fallback[-10:]]
    else:
        return "(no transcript context found)"

    out_lines: list[str] = []
    used = 0
    for ln in chosen:
        if used + len(ln) + 1 > max_chars:
            break
        out_lines.append(ln)
        used += len(ln) + 1
    return "\n".join(out_lines) if out_lines else "(transcript window empty)"


def coalesce_batch_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Coalesce duplicate same-file `file_mutated` rows while preserving ALL merged SQLite row IDs."""
    by_path: dict[str, list[dict[str, Any]]] = {}
    ordered: list[tuple[str, Any]] = []
    for r in rows:
        if r.get("delta_kind") == "file_mutated":
            summ = str((r.get("payload") or {}).get("summary") or "")
            m = _FILE_TARGET_RE.search(summ)
            if m:
                fp = m.group(1).strip()
                if fp not in by_path:
                    by_path[fp] = []
                    ordered.append(("file", fp))
                by_path[fp].append(r)
                continue
        ordered.append(("single", r))

    out: list[dict[str, Any]] = []
    for kind, item in ordered:
        if kind == "single":
            cp = dict(item)
            cp["merged_row_ids"] = [int(item["id"])]
            out.append(cp)
            continue
        grp = by_path[item]
        primary = dict(grp[-1])
        p_pay = dict(primary.get("payload") or {})
        merged_ids = [int(g["id"]) for g in grp]
        if len(grp) > 1:
            base_s = str(p_pay.get("summary") or "")
            if "edits coalesced" not in base_s:
                p_pay["summary"] = f"{base_s} ({len(grp)} edits coalesced)"
            for prev in reversed(grp[:-1]):
                pp = prev.get("payload") or {}
                if not str(p_pay.get("reasoning") or "").strip() and str(pp.get("reasoning") or "").strip():
                    p_pay["reasoning"] = str(pp["reasoning"]).strip()
                if not str(p_pay.get("outcome") or "").strip() and str(pp.get("outcome") or "").strip():
                    p_pay["outcome"] = str(pp["outcome"]).strip()
        primary["payload"] = p_pay
        primary["merged_row_ids"] = merged_ids
        out.append(primary)
    return out


def build_curator_prompt(
    *,
    conv_id: str,
    project_slug: str,
    macro_intent: str,
    batch_rows: list[dict[str, Any]],
    transcript_context: str = "",
) -> str:
    items_txt: list[str] = []
    for r in batch_rows:
        p = r.get("payload") or {}
        rids = r.get("merged_row_ids") or [int(r["id"])]
        summ = epoch_continuity.trim_at_sentence_boundary(str(p.get("summary") or ""), 240)
        outcome = epoch_continuity.trim_at_sentence_boundary(str(p.get("outcome") or ""), 160)
        reas = epoch_continuity.trim_at_sentence_boundary(str(p.get("reasoning") or ""), 220)
        out_seg = f" | outcome={outcome}" if outcome else ""
        items_txt.append(
            f"- row_id={r['id']} (covers={rids}) | step={r.get('step_idx', 0)} | kind={r.get('delta_kind', '')} | "
            f"event={summ}{out_seg} | note={reas or '(none)'}"
        )
    tx_block = (
        f"SESSION_TRANSCRIPT_WINDOW (full macro context when these events occurred):\n{transcript_context[:3600]}\n\n"
        if transcript_context and not transcript_context.startswith("(")
        else ""
    )
    return (
        "You are the EpochSeal Pure-V6 Transcript-Contextualized Durable-Facts Curator.\n"
        "You write the clean, human- and agent-readable markdown journal (`durable-facts.md`) and checkpoint summary "
        "(`checkpoint.md` §7/§10) that future turns and post-compaction agents will read mid-turn.\n"
        "Read SESSION_TRANSCRIPT_WINDOW first to understand the REAL engineering story behind each candidate row.\n"
        "Classify EVERY input row_id into EITHER:\n"
        "  - `kept`: genuine durable engineering fact, bug root cause, verified fix/test result, or locked architecture decision.\n"
        "  - `discarded`: routine inspection/ls/status/read noise, duplicate or superseded attempt, scratch setup, or chatter.\n"
        "HARD WRITING & GROUNDING RULES:\n"
        "1. Write EVERY kept `summary` as 1–2 COMPLETE, natural plain-English sentences that make immediate sense to an engineer "
        "or agent with zero hash/debug jargon (NEVER write `[row=...]`, raw CLI flag dumps, or chopped mid-word fragments!).\n"
        "2. Give each kept item a crisp 3–6 word `headline` and a `citations` array of real verified file paths / commits / symbols "
        "present in the candidates or transcript window.\n"
        "3. Give the batch a concise 4–8 word `topic_heading` summarizing this work cluster.\n"
        "4. NEVER invent file paths, symbols, or test results not grounded in the candidates or transcript window.\n"
        "5. NEVER include raw XML tags (<USER_REQUEST>, <CONTEXT_SUMMARY>, <SYSTEM_MESSAGE>).\n"
        "6. Every input primary `row_id` MUST appear in EITHER `kept` or `discarded` (never omit or fabricate row_ids).\n"
        "7. Assign `section` strictly to \"§7\" (verified facts/fixes/root causes) or \"§10\" (architecture/design decisions).\n"
        "Respond with STRICT JSON ONLY (no markdown fences or prose outside JSON):\n"
        '{"topic_heading":"Concise 4-8 word engineering topic",'
        '"kept":[{"row_id":1,"section":"§7","headline":"Short bold label","summary":"Complete plain-English sentence explaining what changed, why it mattered, and the verified outcome.","citations":["path/file.py"],"rationale":"short why"}],'
        '"discarded":[{"row_id":2,"reason":"routine status check / duplicate"}]}\n\n'
        f"PROJECT: {project_slug} | SESSION: {conv_id[:12]}\n"
        f"ACTIVE_INTENT:\n{macro_intent[:450]}\n\n"
        + tx_block
        + "CANDIDATE_ROWS:\n"
        + "\n".join(items_txt)
        + "\n"
    )


def _clean_cited_path(raw: str) -> str:
    p = raw.rstrip(".,;:`\"')]}>")
    p = re.sub(r":\d+(?:-\d+)?$", "", p)
    return p.rstrip(".,;:`\"')]}>")


def verify_curator_grounding(
    raw_verdict: dict[str, Any] | None,
    batch_rows: list[dict[str, Any]],
    *,
    conv_id: str,
    model: str,
    effort: str,
    transcript_context: str = "",
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
    """SW-3 Grounding Verifier (v6.2.1):
    - Enforces row_id membership in batch_rows and expands coalesced `merged_row_ids`
    - Rejects raw chat XML tags and raw `[row=...|step=...]` tuple slop
    - Rejects fabricated absolute disk paths (must exist on disk OR appear verbatim in source row/transcript window)
    - Preserves complete plain-English sentences up to 600 chars via sentence-boundary trimming (ZERO mid-word cuts)
    - Stamps canonical 16-hex `receipt_sha16` for CurationVerdictV1."""
    if not isinstance(raw_verdict, dict):
        return None, [], "CURATOR_SCHEMA_INVALID"
    raw_kept = raw_verdict.get("kept")
    raw_disc = raw_verdict.get("discarded")
    if not isinstance(raw_kept, list) or (raw_disc is not None and not isinstance(raw_disc, list)):
        return None, [], "CURATOR_SCHEMA_INVALID"
    raw_disc = raw_disc or []

    row_by_id: dict[int, dict[str, Any]] = {}
    primary_for_id: dict[int, int] = {}
    for r in batch_rows:
        pid = int(r["id"])
        row_by_id[pid] = r
        primary_for_id[pid] = pid
        for mid in (r.get("merged_row_ids") or [pid]):
            primary_for_id[int(mid)] = pid
    valid_ids = set(primary_for_id.keys())

    verified_kept: list[dict[str, Any]] = []
    verified_disc: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    seen_primaries: set[int] = set()

    for item in raw_kept:
        if not isinstance(item, dict):
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "non_dict_kept_item"})
            continue
        # Accept either `row_id` or `row_ids` list
        cand_ids: list[int] = []
        if isinstance(item.get("row_ids"), list) and item["row_ids"]:
            for x in item["row_ids"]:
                try:
                    cand_ids.append(int(x))
                except Exception:
                    pass
        elif item.get("row_id") is not None:
            try:
                cand_ids.append(int(item["row_id"]))
            except Exception:
                pass
        if not cand_ids or any(cid not in valid_ids for cid in cand_ids):
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "unknown_or_invalid_row_id", "item": item})
            continue

        primaries = sorted({primary_for_id[cid] for cid in cand_ids})
        if any(pid in seen_primaries for pid in primaries):
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "duplicate_row_id", "row_ids": cand_ids})
            continue

        raw_summary = str(item.get("summary") or item.get("fact") or "").strip()
        summary = re.sub(r"\s+", " ", raw_summary).strip()
        if not summary:
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "empty_summary", "row_id": primaries[0]})
            continue
        if _RAW_CHAT_TAG_RE.search(summary):
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "raw_chat_xml_tag", "row_id": primaries[0]})
            continue
        # Strip any accidental raw `[row=...|step=...]` prefix if model echoed input formatting
        summary = re.sub(r"^\[row=\d+\|[^\]]+\]\s*", "", summary).strip()

        raw_cites = item.get("citations") if isinstance(item.get("citations"), list) else []
        clean_cites = [re.sub(r"\s+", " ", str(c or "")).strip(" `")[:160] for c in raw_cites[:5] if str(c or "").strip()]
        check_blob = summary + " " + " ".join(clean_cites)

        # Disk-path grounding: every cited absolute path must exist on disk OR appear in input rows / transcript window
        src_blob = json.dumps([row_by_id[pid] for pid in primaries], ensure_ascii=False) + "\n" + (transcript_context or "")
        bad_paths: list[str] = []
        for m in _ABS_PATH_RE.finditer(check_blob):
            top_seg = m.group(1)
            cp = _clean_cited_path(m.group(0))
            if not cp or len(cp) < 5:
                continue
            if top_seg not in _KNOWN_FS_ROOTS and "." not in Path(cp).name:
                continue
            if cp in src_blob:
                continue
            try:
                if Path(cp).exists():
                    continue
            except OSError:
                pass
            bad_paths.append(cp)
        if bad_paths:
            quarantined.append({
                "code": "CURATOR_UNGROUNDED_HALLUCINATION",
                "reason": "fabricated_nonexistent_path",
                "row_id": primaries[0],
                "paths": bad_paths,
            })
            continue

        sec = "§10" if str(item.get("section") or "").strip() == "§10" else "§7"
        headline = epoch_continuity.trim_at_sentence_boundary(str(item.get("headline") or "").strip(" *:-"), 80)
        rationale = epoch_continuity.trim_at_sentence_boundary(str(item.get("rationale") or ""), 200)
        expanded_ids: list[int] = []
        for pid in primaries:
            seen_primaries.add(pid)
            expanded_ids.extend(int(mid) for mid in (row_by_id[pid].get("merged_row_ids") or [pid]))
        expanded_ids = sorted(set(expanded_ids))

        kept_entry: dict[str, Any] = {
            "row_id": primaries[0],
            "row_ids": expanded_ids,
            "section": sec,
            "summary": epoch_continuity.trim_at_sentence_boundary(summary, 600),
            "rationale": rationale,
        }
        if headline:
            kept_entry["headline"] = headline
        if clean_cites:
            kept_entry["citations"] = clean_cites
        verified_kept.append(kept_entry)

    for item in raw_disc:
        if not isinstance(item, dict):
            continue
        cand_ids = []
        if isinstance(item.get("row_ids"), list) and item["row_ids"]:
            for x in item["row_ids"]:
                try:
                    cand_ids.append(int(x))
                except Exception:
                    pass
        elif item.get("row_id") is not None:
            try:
                cand_ids.append(int(item["row_id"]))
            except Exception:
                pass
        if not cand_ids:
            continue
        primaries = sorted({primary_for_id[cid] for cid in cand_ids if cid in valid_ids})
        primaries = [pid for pid in primaries if pid not in seen_primaries]
        if not primaries:
            continue
        expanded_ids = []
        for pid in primaries:
            seen_primaries.add(pid)
            expanded_ids.extend(int(mid) for mid in (row_by_id[pid].get("merged_row_ids") or [pid]))
        reason = epoch_continuity.trim_at_sentence_boundary(str(item.get("reason") or "noise"), 160)
        verified_disc.append({"row_id": primaries[0], "row_ids": sorted(set(expanded_ids)), "reason": reason})

    if not verified_kept and not verified_disc:
        code = "CURATOR_UNGROUNDED_HALLUCINATION" if quarantined else "CURATOR_SCHEMA_INVALID"
        return None, quarantined, code

    topic_heading = epoch_continuity.trim_at_sentence_boundary(
        str(raw_verdict.get("topic_heading") or "").strip(" #:-"), 100
    ) or "Session Engineering Updates"

    canon_payload = {
        "conv_id": conv_id,
        "model": model,
        "effort": effort,
        "batch_ids": sorted(row_by_id.keys()),
        "kept": verified_kept,
        "discarded": verified_disc,
    }
    receipt_sha16 = hashlib.sha256(
        json.dumps(canon_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]

    verdict: dict[str, Any] = {
        "schema": "CurationVerdictV1",
        "receipt_sha16": receipt_sha16,
        "topic_heading": topic_heading,
        "model": model,
        "effort": effort,
        "kept": verified_kept,
        "discarded": verified_disc,
    }
    return verdict, quarantined, "OK"


def invoke_hydrogen_curator_cli(
    prompt: str,
    *,
    base_model: str = "gemini-4-hydrogen",
    effort: str = "high",
    timeout_sec: int = 25,
) -> tuple[dict[str, Any] | None, str, float, str]:
    """Invoke ONE isolated `agy --print` Hydrogen curator subprocess (AP-F9 safe)."""
    agy_bin = resolve_agy_bin()
    aligned_model, eff = build_aligned_hydrogen_model(base_model, effort)
    print_timeout = max(1, int(timeout_sec) - (4 if int(timeout_sec) >= 12 else 1))
    cmd = [
        agy_bin,
        "--model", aligned_model,
        "--effort", eff,
        "--disable-slash-commands",
        "--output-format", "text",
        "--print-timeout", f"{print_timeout}s",
        f"--print={prompt}",
    ]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=resolve_curator_empty_cwd(),
            env=build_curator_subprocess_env(),
            capture_output=True,
            text=True,
            timeout=float(timeout_sec),
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        parsed = _parse_json_object(proc.stdout)
        if parsed is None:
            stderr_snip = re.sub(r"\s+", " ", (proc.stderr or "").strip())[-220:]
            if proc.returncode != 0 and not (proc.stdout or "").strip():
                err = f"CURATOR_CLI_TIMEOUT_OR_ERR(rc={proc.returncode})"
                if stderr_snip:
                    err = f"{err}:{stderr_snip[:120]}"
            else:
                err = f"CURATOR_SCHEMA_INVALID(rc={proc.returncode})"
            return None, err, elapsed_ms, aligned_model
        return parsed, "OK", elapsed_ms, aligned_model
    except subprocess.TimeoutExpired:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return None, "CURATOR_TIMEOUT_2888", elapsed_ms, aligned_model
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return None, f"CURATOR_EXEC_ERROR:{type(exc).__name__}", elapsed_ms, aligned_model


def _run_bun_cli(args: list[str], *, timeout_sec: float = 15.0) -> tuple[int, dict[str, Any]]:
    cli = resolve_epoch_memory_cli()
    bun_bin = resolve_bun_bin()
    if not cli or not bun_bin:
        return 1, {"ok": False, "code": "EPOCH_MEMORY_CLI_OR_BUN_MISSING"}
    try:
        proc = subprocess.run(
            [bun_bin, str(cli), *args],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        out = (proc.stdout or "").strip()
        if out:
            try:
                return proc.returncode, json.loads(out.splitlines()[-1])
            except Exception:
                pass
        return proc.returncode, {"ok": False, "code": f"CLI_EXIT_{proc.returncode}", "stderr": (proc.stderr or "")[-400:]}
    except Exception as exc:
        return 1, {"ok": False, "code": f"CLI_ERROR:{type(exc).__name__}", "detail": str(exc)}


def run_curation_pass(
    *,
    conv_id: str,
    project_slug: str,
    threshold: int = 40,
    transcript_path: str = "",
    worktree: str = "",
    md_root: Path | str | None = None,
    db_path: Path | str | None = None,
    config_path: Path | str | None = None,
    chain_distill: bool = False,
    simulate_timeout: bool = False,
    drain_all: bool = False,
    curator_fn: Callable[[str, str, str, int], tuple[dict[str, Any] | None, str, float, str]] | None = None,
) -> dict[str, Any]:
    """Execute one serialized 2-hop Transcript-Contextualized Hydrogen curation + chunked non-starving drain pass."""
    if not conv_id:
        return {"ok": False, "code": "MISSING_CONV_ID"}

    proj = epoch_continuity.canonical_project_slug(project_slug)
    root = Path(md_root).expanduser() if md_root else Path(
        os.environ.get("AGY_EPOCH_MARKDOWN_ROOT", str(bridge.resolve_state_dir() / "epoch-markdown"))
    ).expanduser()
    db_p = Path(db_path).expanduser() if db_path else epoch_continuity._resolve_db_target()
    cfg = epoch_continuity.load_epochseal_config(Path(config_path) if config_path else None)

    sess_dir = root / "sessions" / conv_id
    sess_dir.mkdir(parents=True, exist_ok=True)
    lock_path = sess_dir / ".runner.lock"
    lock_fh = lock_path.open("a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"ok": True, "code": "RUNNER_ALREADY_LOCKED", "conv_id": conv_id, "skipped": True}

        chunk_size = max(1, min(int(cfg.get("curatorChunkSize", 6)), 12))
        max_chunks = 64 if drain_all else max(1, min(int(cfg.get("curatorMaxChunksPerPass", 3)), 16))
        fetch_cap = max(chunk_size * max_chunks, int(cfg.get("curatorBatchMax", 24)))
        if drain_all:
            fetch_cap = 500
        timeout_sec = max(2, min(int(cfg.get("curatorTimeoutSec", 35)), 90))
        base_model = str(cfg.get("curatorModel") or "gemini-4-hydrogen")
        effort = str(cfg.get("curatorEffort") or "high")
        aligned_model, eff = build_aligned_hydrogen_model(base_model, effort)
        dom_slug = bridge.read_domain_anchor_ro(conv_id, proj, worktree)

        raw_pending = epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=fetch_cap, db_path=db_p)
        coalesced_all = coalesce_batch_rows(raw_pending)
        chunks: list[list[dict[str, Any]]] = [
            coalesced_all[i : i + chunk_size] for i in range(0, len(coalesced_all), chunk_size)
        ][:max_chunks]

        macro_intent = _extract_section1_macro_intent(root, conv_id)
        all_kept: list[dict[str, Any]] = []
        all_disc: list[dict[str, Any]] = []
        all_quarantined: list[dict[str, Any]] = []
        chunk_receipts: list[str] = []
        curator_status = "NO_UNCURATED_ROWS"
        total_curator_ms = 0.0
        committed_kept = 0
        committed_disc = 0
        hot_registered = 0
        tdai_status = "SKIPPED_NO_KEPT"
        chunks_processed = 0
        any_chunk_failed = False

        consecutive_failures = 0
        max_ep_seen = 0

        def _evaluate_subchunk(sub_rows: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str, float, str]:
            step_ids = [int(r.get("step_idx", 0)) for r in sub_rows if int(r.get("step_idx", 0)) > 0]
            tx_window = extract_transcript_context_window(transcript_path, step_ids, max_chars=3600)
            prompt = build_curator_prompt(
                conv_id=conv_id,
                project_slug=proj,
                macro_intent=macro_intent,
                batch_rows=sub_rows,
                transcript_context=tx_window,
            )
            if simulate_timeout:
                raw_out, raw_status, ch_ms, used_model = None, "CURATOR_TIMEOUT_2888", 0.0, aligned_model
            elif curator_fn is not None:
                raw_out, raw_status, ch_ms, used_model = curator_fn(prompt, base_model, eff, timeout_sec)
            else:
                raw_out, raw_status, ch_ms, used_model = invoke_hydrogen_curator_cli(
                    prompt, base_model=base_model, effort=eff, timeout_sec=timeout_sec
                )
            if raw_status == "OK" and raw_out is not None:
                sub_v, sub_q, sub_st = verify_curator_grounding(
                    raw_out,
                    sub_rows,
                    conv_id=conv_id,
                    model=used_model,
                    effort=eff,
                    transcript_context=tx_window,
                )
                return sub_v, sub_q, sub_st, ch_ms, used_model
            return None, [], raw_status, ch_ms, used_model

        work_queue: list[tuple[int, list[dict[str, Any]], bool]] = [
            (idx, ch, False) for idx, ch in enumerate(chunks, start=1)
        ]
        while work_queue:
            ch_idx, chunk_rows, is_split_retry = work_queue.pop(0)
            ch_verdict, ch_quar, ch_status, ch_ms, aligned_model = _evaluate_subchunk(chunk_rows)
            total_curator_ms += ch_ms
            all_quarantined.extend(ch_quar)

            if ch_verdict is None:
                # D-H5: On transient CLI timeout / schema glitch for a multi-row chunk (not simulated timeout),
                # split 6 -> 3 + 3 once instead of immediately stranding the entire backlog!
                if not simulate_timeout and not is_split_retry and len(chunk_rows) >= 2:
                    mid = len(chunk_rows) // 2
                    work_queue.insert(0, (ch_idx, chunk_rows[mid:], True))
                    work_queue.insert(0, (ch_idx, chunk_rows[:mid], True))
                    epoch_continuity.append_raw_extract_trace(
                        conv_id,
                        "stage2_split_retry",
                        {
                            "chunk_index": ch_idx,
                            "curator_status": ch_status,
                            "split_sizes": [mid, len(chunk_rows) - mid],
                        },
                        md_root=root,
                    )
                    continue
                curator_status = ch_status
                any_chunk_failed = True
                consecutive_failures += 1
                # SW-2: Log fallback telemetry to `.raw-extract-trace.jsonl` ONLY (NEVER pollute durable-facts.md!)
                epoch_continuity.append_raw_extract_trace(
                    conv_id,
                    "stage2_fallback",
                    {
                        "chunk_index": ch_idx,
                        "curator_status": ch_status,
                        "mode": "grace_fallback_2888",
                        "rows_kept_pending": sum(len(r.get("merged_row_ids") or [r["id"]]) for r in chunk_rows),
                        "quarantined_count": len(ch_quar),
                    },
                    md_root=root,
                )
                if simulate_timeout or consecutive_failures >= 2:
                    break
                continue

            consecutive_failures = 0
            chunks_processed += 1
            curator_status = "OK"
            chunk_receipts.append(ch_verdict["receipt_sha16"])
            kept_items = list(ch_verdict.get("kept") or [])
            disc_items = list(ch_verdict.get("discarded") or [])
            all_kept.extend(kept_items)
            all_disc.extend(disc_items)

            # Write clean plain-English semantic thread to durable-facts.md (ONLY when kept_items > 0!)
            ep_num = max((int(r.get("epoch_num", 0)) for r in chunk_rows), default=0)
            if ep_num > max_ep_seen:
                max_ep_seen = ep_num
            if kept_items:
                epoch_continuity.append_semantic_durable_facts_entry(
                    conv_id,
                    topic_heading=str(ch_verdict.get("topic_heading") or "Session Engineering Updates"),
                    epoch_num=ep_num,
                    model=aligned_model,
                    receipt_sha16=ch_verdict["receipt_sha16"],
                    kept_items=kept_items,
                    discarded_count=len(disc_items),
                    quarantined_count=len(ch_quar),
                    md_root=root,
                )

            # Always record full machine audit trail in `.raw-extract-trace.jsonl`
            epoch_continuity.append_raw_extract_trace(
                conv_id,
                "stage2_curation",
                {
                    "chunk_index": ch_idx,
                    "model": aligned_model,
                    "receipt_sha16": ch_verdict["receipt_sha16"],
                    "topic_heading": ch_verdict.get("topic_heading"),
                    "kept_count": len(kept_items),
                    "discarded_count": len(disc_items),
                    "quarantined_count": len(ch_quar),
                    "discarded": disc_items,
                    "quarantined": ch_quar,
                },
                md_root=root,
            )

            # Register ONLY verified KEPT facts in Brain-1 hot_fact_index
            for k in kept_items:
                try:
                    hot_label = f"{k['headline']}: {k['summary']}" if k.get("headline") else str(k["summary"])
                    hot_gc.register_hot_fact(
                        session_id=conv_id,
                        summary=epoch_continuity.trim_at_sentence_boundary(hot_label, 260),
                        epoch_num=ep_num,
                        topic_key=f"curated_{k.get('section', 's7')}",
                        weight_class="fact",
                        tdai_ref=f"curated:{ch_verdict['receipt_sha16']}:{k['row_id']}",
                        db_path=db_p,
                    )
                    hot_registered += 1
                except Exception as exc:
                    bridge.log_hook_error("CheckpointRunner", "checkpoint_runner.register_hot_fact", exc)

            # Flush chunk KEPT digest to TencentDB :8420 (SW-4 safe fallback if :8420 unreachable)
            if kept_items:
                digest = "\n".join(
                    f"- [{k.get('section', '§7')}] "
                    + (f"**{k['headline']}:** " if k.get("headline") else "")
                    + str(k["summary"])
                    for k in kept_items[:12]
                )
                t_resp = bridge.store_fact_http(
                    text=f"Curated durable facts (receipt={ch_verdict['receipt_sha16']}, model={aligned_model}):\n{digest}",
                    title=f"[EPOCH-CURATED ep#{ep_num}] {ch_verdict.get('topic_heading', 'Updates')[:60]} ({conv_id[:8]})",
                    tags=f"epoch-curated,ep{ep_num},{proj}",
                    workspace=proj,
                    session_id=conv_id,
                )
                tdai_status = "AUTO_FLUSHED" if bridge.is_tdai_response_ok(t_resp) else "TDAI_FLUSH_DEFERRED_LOCAL"

            # Atomic SQLite commit IMMEDIATELY per verified chunk so backlogs drain monotonically!
            kept_row_ids: list[int] = []
            for k in kept_items:
                kept_row_ids.extend(int(i) for i in (k.get("row_ids") or [k["row_id"]]))
            disc_row_ids: list[int] = []
            for d in disc_items:
                disc_row_ids.extend(int(i) for i in (d.get("row_ids") or [d["row_id"]]))
            # Also mark any unmentioned rows in this chunk only if explicitly verified; never silently drop unjudged rows
            ck_k, ck_d = epoch_continuity.commit_curation_verdicts(
                conv_id,
                sorted(set(kept_row_ids)),
                sorted(set(disc_row_ids)),
                db_path=db_p,
            )
            committed_kept += ck_k
            committed_disc += ck_d

        # D-H3: Enforce HOT_L1_CAP after registering new curated facts so L1_HOT never overflows cap=24
        if hot_registered > 0:
            try:
                hot_gc.run_gc_tick(conv_id, max_ep_seen, db_path=db_p)
            except Exception as exc:
                bridge.log_hook_error("CheckpointRunner", "checkpoint_runner.hot_gc_tick", exc)

        # Build combined receipt verdict for checkpoint.md commit
        combined_verdict: dict[str, Any] | None = None
        if chunks_processed > 0:
            comb_receipt = (
                chunk_receipts[0]
                if len(chunk_receipts) == 1
                else hashlib.sha256(",".join(chunk_receipts).encode("utf-8")).hexdigest()[:16]
            )
            combined_verdict = {
                "schema": "CurationVerdictV1",
                "receipt_sha16": comb_receipt,
                "model": aligned_model,
                "effort": eff,
                "kept": all_kept,
                "discarded": all_disc,
            }

        # Write checkpoint via Bun CLI (NEVER impersonate hydrogen_70_30 without verified verdict!)
        base_cli_args = [
            "write-checkpoint",
            "--conv", conv_id,
            "--project", proj,
            "--domain", dom_slug,
            "--threshold", str(int(threshold)),
            "--root", str(root),
        ]
        if transcript_path and Path(transcript_path).is_file():
            base_cli_args.extend(["--transcript", transcript_path])
        if worktree:
            base_cli_args.extend(["--worktree", worktree])

        ckpt_rc = 1
        ckpt_res: dict[str, Any] = {}
        tmp_verdict_file: Path | None = None
        try:
            if combined_verdict is not None:
                with tempfile.NamedTemporaryFile(
                    mode="w", suffix=".json", prefix="epochseal_verdict_", dir=str(sess_dir), delete=False, encoding="utf-8"
                ) as tf:
                    json.dump(combined_verdict, tf, ensure_ascii=False)
                    tmp_verdict_file = Path(tf.name)
                ckpt_rc, ckpt_res = _run_bun_cli([*base_cli_args, "--mode", "hydrogen", "--curated-json", str(tmp_verdict_file)])
            elif raw_pending:
                # SW-2: Curator failed/timed out/hallucinated -> commit #2888 Grace Fallback & KEEP curated=0 for retry!
                ckpt_rc, ckpt_res = _run_bun_cli([*base_cli_args, "--mode", "hydrogen", "--simulate-overflow", "true"])
            else:
                ckpt_rc, ckpt_res = _run_bun_cli([*base_cli_args, "--mode", "deterministic"])
        finally:
            if tmp_verdict_file and tmp_verdict_file.exists():
                try:
                    tmp_verdict_file.unlink()
                except OSError:
                    pass

        # Ingest verbatim transcript into history_fts with domain-scoped project_id (D-M1)
        hist_res: dict[str, Any] = {}
        if transcript_path and Path(transcript_path).is_file():
            hist_args = [
                "ingest-history",
                "--transcript", transcript_path,
                "--conv", conv_id,
                "--project", proj,
                "--root", str(root),
            ]
            if dom_slug:
                hist_args.extend(["--domain", dom_slug])
            if worktree:
                hist_args.extend(["--worktree", worktree])
            _hrc, hist_res = _run_bun_cli(hist_args)

        # Distill into byte-safe domain-scoped MEMORY.md (§7/§10 ONLY) + reconcile memory_fts
        distill_res: dict[str, Any] = {}
        should_distill = bool(chain_distill or threshold >= 80 or all_kept)
        if ckpt_rc == 0 and should_distill:
            distill_args = [
                "distill",
                "--conv", conv_id,
                "--project", proj,
                "--root", str(root),
            ]
            if dom_slug:
                distill_args.extend(["--domain", dom_slug])
            if worktree:
                distill_args.extend(["--worktree", worktree])
            _drc, distill_res = _run_bun_cli(distill_args)

        remaining_pending = len(epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=500, db_path=db_p))
        return {
            "ok": ckpt_rc == 0,
            "conv_id": conv_id,
            "project": proj,
            "batch_size": len(raw_pending),
            "coalesced_candidates": len(coalesced_all),
            "chunks_processed": chunks_processed,
            "remaining_pending": remaining_pending,
            "curator_status": curator_status if (chunks_processed == 0 or not any_chunk_failed) else f"PARTIAL_DRAIN:{curator_status}",
            "curator_model": aligned_model,
            "curator_effort": eff,
            "curator_ms": round(total_curator_ms, 1),
            "receipt_sha16": combined_verdict["receipt_sha16"] if combined_verdict else None,
            "kept_count": len(all_kept),
            "discarded_count": len(all_disc),
            "quarantined_count": len(all_quarantined),
            "quarantined": all_quarantined,
            "committed_kept": committed_kept,
            "committed_discarded": committed_disc,
            "hot_registered": hot_registered,
            "tdai_status": tdai_status,
            "mode_used": ckpt_res.get("modeUsed"),
            "checkpoint_ok": bool(ckpt_res.get("ok")),
            "checkpoint_error": None if ckpt_res.get("ok") else (ckpt_res.get("detail") or ckpt_res.get("code") or ckpt_res.get("stderr")),
            "history_ok": bool(hist_res.get("ok")) if hist_res else None,
            "history_ingested": hist_res.get("ingested") if hist_res else None,
            "history_session_rows": hist_res.get("sessionTotalRows") if hist_res else None,
            "distill_ok": bool(distill_res.get("ok")) if distill_res else None,
            "fallback_reason": ckpt_res.get("fallbackReason"),
        }
    finally:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        finally:
            lock_fh.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="EpochSeal v6.2.1 Transcript-Contextualized Hydrogen Curator Runner")
    ap.add_argument("--conv", required=True)
    ap.add_argument("--project", default="default")
    ap.add_argument("--threshold", type=int, default=40)
    ap.add_argument("--transcript", default="")
    ap.add_argument("--worktree", default="")
    ap.add_argument("--root", default="")
    ap.add_argument("--db", default="")
    ap.add_argument("--config", default="")
    ap.add_argument("--chain-distill", action="store_true")
    ap.add_argument("--simulate-timeout", action="store_true")
    ap.add_argument("--drain-all", action="store_true", help="Loop bounded chunks until delta_staging_ring pending == 0")
    args = ap.parse_args()

    res = run_curation_pass(
        conv_id=args.conv,
        project_slug=args.project,
        threshold=args.threshold,
        transcript_path=args.transcript,
        worktree=args.worktree,
        md_root=args.root or None,
        db_path=args.db or None,
        config_path=args.config or None,
        chain_distill=args.chain_distill,
        simulate_timeout=args.simulate_timeout,
        drain_all=args.drain_all,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

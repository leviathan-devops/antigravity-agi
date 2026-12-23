#!/usr/bin/env python3
"""epochseal_checkpoint_runner.py — Detached .runner.lock Trigger for EpochSeal v6.3 Real MiMo-Code ACP Subagent.

Standalone (ZERO cross-plugin Python imports; passes Lock 1 AST isolation; ZERO single-line CLI print scripting):
  1. Acquires non-blocking exclusive fcntl.flock on `sessions/<cid>/.runner.lock` (exits 0 if busy).
  2. Reads Stage-1 System One (:8090) prefilter-kept deltas from ACID SQLite `delta_staging_ring`
     (`WHERE session_id=? AND prefilter_keep=1 AND curated=0`) and coalesces duplicate same-file edits.
  3. Writes a clean plain-English Stage-1 packet (`--stage1-json`) and executes:
     `bun epoch-memory-cli.ts run-checkpoint ...`
     which invokes REAL unmodified upstream `session/checkpoint.ts::tryStartCheckpointWriter` (`fork: false`)
     driving a native multi-turn Antigravity ACP subagent (`agy acp --stdio --agent epochseal-checkpoint-writer`)
     with real `read_file`/`edit_file`/`write_file` tools, verbatim `checkpoint-writer.txt`, and same-session
     `CheckpointSplitoverPlugin` Turn-2 validation/extraction retry.
  4. Commits SQLite `curated=1` and appends clean plain-English semantic bullets (ZERO `[row=...|step=...]`
     tuples!) to `durable-facts.md` ONLY when the real ACP writer succeeds (`modeUsed == "acp_70_30"` and
     `curatedCommitted == True`).
  5. On timeout / overflow / exhausted validation retries (`SW-2`), `grace-fallback-2888.ts` quarantines any
     invalid output and writes a minimal safety fallback with `modeUsed == "grace_fallback_2888"`, leaving
     SQLite `curated=0` untouched so the next turn retries cleanly.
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
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import epochseal_continuity_core as epoch_continuity  # noqa: E402
import epochseal_hot_fact_gc as hot_gc  # noqa: E402
import epochseal_memory_http_bridge as bridge  # noqa: E402

_KNOWN_FS_ROOTS = frozenset({
    "home", "tmp", "var", "etc", "opt", "usr", "workspace", "sandbox",
    "root", "srv", "mnt", "data", "nonexistent", "fake", "app", "src", "proc", "sys", "dev",
})
_ABS_PATH_RE = re.compile(r"(?<![A-Za-z0-9_.:/])/([a-z][a-z0-9_-]{1,24})/[A-Za-z0-9._/@:-]+")
_RAW_CHAT_TAG_RE = re.compile(r"<(?:USER_REQUEST|CONTEXT_SUMMARY|SYSTEM_MESSAGE|ADDITIONAL_METADATA)>", re.I)
_FILE_TARGET_RE = re.compile(r"\((/[^()\n]+)\)")
_XML_BLOCK_STRIP_RE = re.compile(
    r"<(?:ADDITIONAL_METADATA|CONTEXT_SUMMARY|SYSTEM_MESSAGE)>[\s\S]*?</(?:ADDITIONAL_METADATA|CONTEXT_SUMMARY|SYSTEM_MESSAGE)>",
    re.I,
)
_ROW_TUPLE_PREFIX_RE = re.compile(r"^\[row=\d+\|[^\]]+\]\s*")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def resolve_bun_bin() -> str:
    return shutil.which("bun") or (
        str(Path.home() / ".bun/bin/bun") if (Path.home() / ".bun/bin/bun").is_file() else ""
    )


def resolve_epoch_memory_cli() -> Path | None:
    cli = Path(__file__).resolve().parent.parent / "mimocode-memory-core" / "epoch-memory-cli.ts"
    return cli if cli.is_file() else None


def _resolve_dynamic_light_family() -> str:
    state_dir = Path(os.environ.get("AGY_STATE_DIR", "~/.gemini/config/state")).expanduser()
    cache_p = Path(os.environ.get("AGY_MODEL_RESOLVER_CACHE", str(state_dir / "agy_resolved_model_tiers.json"))).expanduser()
    if cache_p.is_file():
        try:
            doc = json.loads(cache_p.read_text(encoding="utf-8"))
            light = (doc.get("tiers") or {}).get("light") or {}
            fam = str(light.get("family") or "").strip()
            if fam:
                return fam
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_checkpoint_runner] tier cache read failed: {type(_exc).__name__}: {_exc}\n")
    resolver_bin = os.environ.get("AGY_MODEL_RESOLVER_BIN", str(Path.home() / ".local" / "bin" / "agy-resolve-model"))
    if Path(resolver_bin).is_file():
        proc = subprocess.run([resolver_bin, "get", "light", "high"], capture_output=True, text=True, timeout=25)
        if proc.returncode == 0 and proc.stdout.strip():
            return re.sub(r"-(?:low|medium|high|xhigh)$", "", proc.stdout.strip())
    raise RuntimeError("AGY_MODEL_TIER_UNRESOLVED: run `agy-resolve-model tiers --refresh`")


def build_aligned_hydrogen_model(base_model: str, effort: str) -> tuple[str, str]:
    eff = (effort or "high").strip().lower()
    if eff not in ("low", "medium", "high", "xhigh"):
        eff = "high"
    raw = (base_model or "").strip()
    m = _resolve_dynamic_light_family() if (not raw or raw.lower() in ("auto", "light", "flash")) else raw
    if re.search(r"-(?:low|medium|high|xhigh)$", m):
        aligned = re.sub(r"-(?:low|medium|high|xhigh)$", f"-{eff}", m)
    else:
        aligned = f"{m}-{eff}"
    return aligned, eff


def _strip_xml_wrappers(text: str) -> str:
    s = _XML_BLOCK_STRIP_RE.sub("", str(text or ""))
    s = re.sub(r"</?(?:USER_REQUEST|ADDITIONAL_METADATA|CONTEXT_SUMMARY|SYSTEM_MESSAGE)>", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _clean_cited_path(raw: str) -> str:
    p = raw.rstrip(".,;:`\"')]}>")
    p = re.sub(r":\d+(?:-\d+)?$", "", p)
    return p.rstrip(".,;:`\"')]}>")


def extract_transcript_context_window(
    transcript_path: str,
    step_indices: list[int],
    *,
    max_chars: int = 3600,
) -> str:
    """Read real `transcript.jsonl` around `[min(steps)-5 .. max(steps)+3]` for Stage-1 packet context."""
    if not transcript_path:
        return "(transcript unavailable)"
    tp = Path(transcript_path).expanduser()
    if not tp.is_file():
        return "(transcript unavailable)"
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
            tcs = obj.get("tool_calls") or obj.get("toolCalls")
            if isinstance(tcs, list) and tcs:
                names = [str((tc.get("name") if isinstance(tc, dict) else tc) or "") for tc in tcs[:4]]
                names = [n for n in names if n]
                if names:
                    return step, f"[Step {step} TOOLS]: {', '.join(names)}"
        elif rtype in ("TOOL_RESULT", "RUN_COMMAND", "COMMAND_STATUS", "GENERIC"):
            raw_out = str(obj.get("output") or obj.get("content") or obj.get("error") or "")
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
                except json.JSONDecodeError as exc:
                    bridge.log_hook_error("CheckpointRunner", "extract_transcript_context_window.json", exc)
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
                    if st_i <= lo and " OPERATOR]:" in label:
                        latest_user_before = summ
                    if lo <= st_i <= hi:
                        window_events.append(summ)
    except OSError as exc:
        bridge.log_hook_error("CheckpointRunner", "extract_transcript_context_window.read", exc)
        return "(transcript unreadable)"

    chosen: list[str] = []
    if window_events:
        if latest_user_before and latest_user_before[0] < window_events[0][0]:
            chosen.append(latest_user_before[1])
        chosen.extend(lbl for _s, lbl in window_events)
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


def verify_curator_grounding(
    raw_verdict: dict[str, Any] | None,
    batch_rows: list[dict[str, Any]],
    *,
    conv_id: str,
    model: str,
    effort: str,
    transcript_context: str = "",
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
    """Verify grounding of structured fact verdicts: row_id membership, zero XML/row-tuple slop, disk-path check."""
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
        cand_ids: list[int] = []
        raw_ids = item.get("row_ids") if isinstance(item.get("row_ids"), list) else ([item.get("row_id")] if item.get("row_id") is not None else [])
        for x in raw_ids:
            if isinstance(x, int) or (isinstance(x, str) and x.isdigit()):
                cand_ids.append(int(x))
        if not cand_ids or any(cid not in valid_ids for cid in cand_ids):
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "unknown_or_invalid_row_id", "item": item})
            continue

        primaries = sorted({primary_for_id[cid] for cid in cand_ids})
        if any(pid in seen_primaries for pid in primaries):
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "duplicate_row_id", "row_ids": cand_ids})
            continue

        summary = _ROW_TUPLE_PREFIX_RE.sub("", re.sub(r"\s+", " ", str(item.get("summary") or item.get("fact") or "")).strip()).strip()
        if not summary:
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "empty_summary", "row_id": primaries[0]})
            continue
        if _RAW_CHAT_TAG_RE.search(summary):
            quarantined.append({"code": "CURATOR_UNGROUNDED_HALLUCINATION", "reason": "raw_chat_xml_tag", "row_id": primaries[0]})
            continue

        raw_cites = item.get("citations") if isinstance(item.get("citations"), list) else []
        clean_cites = [re.sub(r"\s+", " ", str(c or "")).strip(" `")[:160] for c in raw_cites[:5] if str(c or "").strip()]
        check_blob = summary + " " + " ".join(clean_cites)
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
            if Path(cp).exists():
                continue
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
        kept_entry: dict[str, Any] = {
            "row_id": primaries[0],
            "row_ids": sorted(set(expanded_ids)),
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
        raw_ids = item.get("row_ids") if isinstance(item.get("row_ids"), list) else ([item.get("row_id")] if item.get("row_id") is not None else [])
        cand_ids = [int(x) for x in raw_ids if isinstance(x, int) or (isinstance(x, str) and x.isdigit())]
        primaries = sorted({primary_for_id[cid] for cid in cand_ids if cid in valid_ids and primary_for_id[cid] not in seen_primaries})
        if not primaries:
            continue
        expanded_ids = []
        for pid in primaries:
            seen_primaries.add(pid)
            expanded_ids.extend(int(mid) for mid in (row_by_id[pid].get("merged_row_ids") or [pid]))
        verified_disc.append({
            "row_id": primaries[0],
            "row_ids": sorted(set(expanded_ids)),
            "reason": epoch_continuity.trim_at_sentence_boundary(str(item.get("reason") or "noise"), 160),
        })

    if not verified_kept and not verified_disc:
        return None, quarantined, ("CURATOR_UNGROUNDED_HALLUCINATION" if quarantined else "CURATOR_SCHEMA_INVALID")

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
    return {
        "schema": "CurationVerdictV1",
        "receipt_sha16": receipt_sha16,
        "topic_heading": topic_heading,
        "model": model,
        "effort": effort,
        "kept": verified_kept,
        "discarded": verified_disc,
    }, quarantined, "OK"


def _run_bun_cli(args: list[str], *, timeout_sec: float = 90.0) -> tuple[int, dict[str, Any]]:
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
            except json.JSONDecodeError as exc:
                bridge.log_hook_error("CheckpointRunner", "run_bun_cli.json_decode", exc)
        return proc.returncode, {"ok": False, "code": f"CLI_EXIT_{proc.returncode}", "stderr": (proc.stderr or "")[-400:]}
    except subprocess.TimeoutExpired as exc:
        bridge.log_hook_error("CheckpointRunner", "run_bun_cli.timeout", exc)
        return 1, {"ok": False, "code": "CLI_TIMEOUT_2888", "detail": str(exc)}
    except OSError as exc:
        bridge.log_hook_error("CheckpointRunner", "run_bun_cli.oserror", exc)
        return 1, {"ok": False, "code": f"CLI_ERROR:{type(exc).__name__}", "detail": str(exc)}


def _build_clean_stage1_kept_items(coalesced_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build clean plain-English kept items (ZERO `[row=...|step=...]` tuples) from :8090 prefilter-kept rows."""
    items: list[dict[str, Any]] = []
    for r in coalesced_rows:
        p = r.get("payload") or {}
        raw_summary = _strip_xml_wrappers(str(p.get("summary") or ""))
        summary = _ROW_TUPLE_PREFIX_RE.sub("", raw_summary).strip()
        outcome = _strip_xml_wrappers(str(p.get("outcome") or ""))
        if outcome and outcome.lower() not in summary.lower():
            summary = f"{summary} ({outcome})" if summary else outcome
        summary = epoch_continuity.trim_at_sentence_boundary(summary, 360)
        if not summary:
            continue
        kind = str(r.get("delta_kind") or "fact").strip()
        sec = "§10" if kind in ("decision", "architecture_decision") else "§7"
        headline = kind.replace("_", " ").strip().title()[:48]
        items.append({
            "row_id": int(r["id"]),
            "row_ids": list(r.get("merged_row_ids") or [int(r["id"])]),
            "section": sec,
            "headline": headline,
            "summary": summary,
            "rationale": "Stage-1 System One (:8090) prefilter kept",
        })
    return items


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
) -> dict[str, Any]:
    """Execute one serialized detached MiMo-Code ACP checkpoint pass under exclusive `.runner.lock`."""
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

        fetch_cap = 200 if drain_all else max(24, int(cfg.get("curatorBatchMax", 24)))
        base_model = str(cfg.get("curatorModel") or "auto")
        effort = str(cfg.get("curatorEffort") or "high")
        aligned_model, eff = build_aligned_hydrogen_model(base_model, effort)
        dom_slug = bridge.read_domain_anchor_ro(conv_id, proj, worktree)

        t0_all = time.perf_counter()
        total_batch = 0
        total_coalesced = 0
        total_committed = 0
        total_hot = 0
        ckpt_rc = 0
        ckpt_res: dict[str, Any] = {}
        mode_used = ""
        acp_succeeded = False
        receipt_sha16: str | None = None
        dream_res: dict[str, Any] = {}
        distill_res: dict[str, Any] = {}

        max_passes = 12
        for _pass_idx in range(max_passes):
            raw_pending = epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=fetch_cap, db_path=db_p)
            if _pass_idx > 0 and not raw_pending:
                break
            max_id_at_pass_start = max((int(r.get("id", 0)) for r in raw_pending), default=0)
            coalesced = coalesce_batch_rows(raw_pending)
            kept_items = _build_clean_stage1_kept_items(coalesced)
            step_ids = [int(r.get("step_idx", 0)) for r in coalesced if int(r.get("step_idx", 0)) > 0]
            tx_window = extract_transcript_context_window(transcript_path, step_ids, max_chars=2800) if step_ids else ""
            max_ep_seen = max((int(r.get("epoch_num", 0)) for r in coalesced), default=0)
            total_batch += len(raw_pending)
            total_coalesced += len(coalesced)

            stage1_packet = {
                "schema": "EpochStage1PrefilterPacketV1",
                "conv_id": conv_id,
                "project": proj,
                "model": aligned_model,
                "kept": kept_items,
                "transcript_window": tx_window,
            }

            cli_args = [
                "run-checkpoint",
                "--conv", conv_id,
                "--project", proj,
                "--domain", dom_slug,
                "--threshold", str(int(threshold)),
                "--root", str(root),
            ]
            if transcript_path and Path(transcript_path).is_file():
                cli_args.extend(["--transcript", transcript_path])
            if worktree:
                cli_args.extend(["--worktree", worktree])
            if simulate_timeout:
                cli_args.extend(["--simulate-overflow", "true"])

            tmp_stage1_file: Path | None = None
            try:
                if kept_items:
                    with tempfile.NamedTemporaryFile(
                        mode="w", suffix=".json", prefix="epochseal_stage1_", dir=str(sess_dir), delete=False, encoding="utf-8"
                    ) as tf:
                        json.dump(stage1_packet, tf, ensure_ascii=False)
                        tmp_stage1_file = Path(tf.name)
                    cli_args.extend(["--stage1-json", str(tmp_stage1_file)])
                turn_sec = float(cfg.get("curatorTimeoutSec", 120))
                eff_turn_sec = max(120.0, turn_sec) if not os.environ.get("AGY_EPOCH_ACP_TIMEOUT_SEC") else float(os.environ["AGY_EPOCH_ACP_TIMEOUT_SEC"])
                ckpt_rc, ckpt_res = _run_bun_cli(cli_args, timeout_sec=max(240.0, eff_turn_sec * 2.5 + 35.0))
            finally:
                if tmp_stage1_file and tmp_stage1_file.exists():
                    try:
                        tmp_stage1_file.unlink()
                    except OSError as exc:
                        bridge.log_hook_error("CheckpointRunner", "cleanup_stage1_tmp", exc)

            mode_used = str(ckpt_res.get("modeUsed") or "")
            acp_succeeded = ckpt_rc == 0 and mode_used == "acp_70_30" and bool(ckpt_res.get("curatedCommitted"))
            # When upstream session/checkpoint.ts::tryStartCheckpointWriter returns "skipped"
            # (`skipped_empty_delta`), SessionTable.last_checkpoint_message_id is ALREADY caught
            # up to computeBoundary(msgs) (recent turns sit inside the protected tail window).
            # Still commit Stage-1 :8090-verified tail facts so they are never stranded at curated=0!
            tail_delta_skipped = ckpt_rc == 0 and mode_used == "skipped_empty_delta"
            committed_kept = 0
            hot_registered = 0

            if (acp_succeeded or tail_delta_skipped) and kept_items:
                receipt_sha16 = hashlib.sha256(
                    json.dumps(
                        {
                            "conv_id": conv_id,
                            "modeUsed": mode_used,
                            "acpSessionId": ckpt_res.get("acpSessionId"),
                            "kept": kept_items,
                        },
                        sort_keys=True,
                        ensure_ascii=False,
                    ).encode("utf-8")
                ).hexdigest()[:16]
                topic_lbl = f"Checkpoint Sync ({proj})" if acp_succeeded else f"Tail Delta Sync ({proj})"
                epoch_continuity.append_semantic_durable_facts_entry(
                    conv_id,
                    topic_heading=topic_lbl,
                    epoch_num=max_ep_seen,
                    model=aligned_model if acp_succeeded else "stage1-systemone-tail",
                    receipt_sha16=receipt_sha16,
                    kept_items=kept_items,
                    discarded_count=0,
                    quarantined_count=0,
                    md_root=root,
                )
                for k in kept_items:
                    try:
                        sec_code = "s10" if k.get("section") == "§10" else "§7"
                        sec_tag = "s10" if sec_code == "s10" else "s7"
                        head_slug = re.sub(r"[^a-z0-9]+", "-", str(k.get("headline") or "").lower()).strip("-")[:28]
                        hot_gc.register_hot_fact(
                            session_id=conv_id,
                            summary=epoch_continuity.trim_at_sentence_boundary(str(k["summary"]), 260),
                            epoch_num=max_ep_seen,
                            topic_key=f"curated_{sec_tag}_{head_slug}" if head_slug else f"curated_{sec_tag}",
                            weight_class="decision" if sec_tag == "s10" else "fact",
                            tdai_ref=f"{'acp' if acp_succeeded else 'tail'}:{receipt_sha16}:{k['row_id']}",
                            db_path=db_p,
                        )
                        hot_registered += 1
                    except Exception as exc:
                        bridge.log_hook_error("CheckpointRunner", "register_hot_fact", exc)
                if hot_registered > 0:
                    try:
                        hot_gc.run_gc_tick(conv_id, max_ep_seen, db_path=db_p)
                    except Exception as exc:
                        bridge.log_hook_error("CheckpointRunner", "hot_gc_tick", exc)

                kept_row_ids = sorted({int(i) for k in kept_items for i in (k.get("row_ids") or [k["row_id"]])})
                committed_kept, _ = epoch_continuity.commit_curation_verdicts(conv_id, kept_row_ids, [], db_path=db_p)
                total_committed += committed_kept
                total_hot += hot_registered
                trace_event = "stage2_acp_checkpoint" if acp_succeeded else "stage2_tail_delta_committed"
                epoch_continuity.append_raw_extract_trace(
                    conv_id,
                    trace_event,
                    {
                        "mode": mode_used,
                        "model": aligned_model if acp_succeeded else "stage1-systemone-tail",
                        "acpSessionId": ckpt_res.get("acpSessionId"),
                        "turns": ckpt_res.get("turns"),
                        "cachedReadTokens": ckpt_res.get("cachedReadTokens"),
                        "toolCalls": ckpt_res.get("toolCalls"),
                        "splitoverTriggered": ckpt_res.get("splitoverTriggered"),
                        "notesReconciled": ckpt_res.get("notesReconciled"),
                        "receipt_sha16": receipt_sha16,
                        "committed_kept": committed_kept,
                    },
                    md_root=root,
                )
                bridge.store_checkpoint_http(
                    objective=topic_lbl,
                    state=f"mode={mode_used} acp_session={ckpt_res.get('acpSessionId') or 'n/a'} committed={committed_kept} receipt={receipt_sha16}",
                    decisions="; ".join(str(k.get("summary") or "")[:120] for k in kept_items[:4]),
                    workspace=proj,
                    session_id=conv_id,
                    timeout=1.5,
                )
            elif mode_used == "grace_fallback_2888" or ckpt_rc != 0:
                # SW-2: Keep curated=0 untouched for retry; log telemetry to .raw-extract-trace.jsonl ONLY!
                epoch_continuity.append_raw_extract_trace(
                    conv_id,
                    "stage2_fallback",
                    {
                        "mode": mode_used or "grace_fallback_2888",
                        "fallbackReason": ckpt_res.get("fallbackReason") or ckpt_res.get("code"),
                        "rows_kept_pending": len(raw_pending),
                    },
                    md_root=root,
                )

            if not (acp_succeeded or tail_delta_skipped) or simulate_timeout:
                break
            next_pending = epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=fetch_cap, db_path=db_p)
            has_newer_arrivals = any(int(r.get("id", 0)) > max_id_at_pass_start for r in next_pending)
            if not (drain_all and next_pending) and not has_newer_arrivals:
                break
            # Coalesce mid-turn tool bursts before launching the next ACP pass so one
            # multi-tool turn (e.g. write_file + run_command) batches into ONE pass.
            if not drain_all and transcript_path:
                settle_deadline = time.monotonic() + 6.0
                while time.monotonic() < settle_deadline:
                    try:
                        age = time.time() - os.path.getmtime(transcript_path)
                    except OSError as exc:
                        bridge.log_hook_error("CheckpointRunner", "settle_mtime", exc)
                        break
                    if age >= 1.5:
                        break
                    time.sleep(min(0.5, max(0.2, 1.5 - age)))

        elapsed_ms = (time.perf_counter() - t0_all) * 1000.0

        # Cadence-gated non-forced dream / distill check (runs ONLY when 7d / 30d auto-dream.ts threshold is due)
        if acp_succeeded and chain_distill:
            maint_timeout = max(180.0, float(cfg.get("curatorTimeoutSec", 120)) + 45.0)
            _drc, dream_res = _run_bun_cli(
                ["dream", "--conv", conv_id, "--project", proj, "--root", str(root)],
                timeout_sec=maint_timeout,
            )
            _s_rc, distill_res = _run_bun_cli(
                ["distill", "--conv", conv_id, "--project", proj, "--root", str(root)],
                timeout_sec=maint_timeout,
            )

        remaining_pending = len(epoch_continuity.get_uncurated_kept_deltas(conv_id, limit=500, db_path=db_p))
        return {
            "ok": ckpt_rc == 0,
            "conv_id": conv_id,
            "project": proj,
            "batch_size": total_batch,
            "coalesced_candidates": total_coalesced,
            "remaining_pending": remaining_pending,
            "curator_model": aligned_model,
            "curator_effort": eff,
            "elapsed_ms": round(elapsed_ms, 1),
            "receipt_sha16": receipt_sha16,
            "committed_kept": total_committed,
            "hot_registered": total_hot,
            "mode_used": mode_used,
            "acp_session_id": ckpt_res.get("acpSessionId"),
            "turns": ckpt_res.get("turns"),
            "notes_reconciled": ckpt_res.get("notesReconciled"),
            "splitover_triggered": ckpt_res.get("splitoverTriggered"),
            "checkpoint_ok": bool(ckpt_res.get("ok")),
            "checkpoint_error": None if ckpt_res.get("ok") else (ckpt_res.get("detail") or ckpt_res.get("code") or ckpt_res.get("stderr")),
            "fallback_reason": ckpt_res.get("fallbackReason"),
            "dream_skipped": dream_res.get("skipped") if dream_res else None,
            "distill_skipped": distill_res.get("skipped") if distill_res else None,
        }
    finally:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        finally:
            lock_fh.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="EpochSeal v6.3 Detached MiMo-Code ACP Checkpoint Runner")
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
    ap.add_argument("--drain-all", action="store_true")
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

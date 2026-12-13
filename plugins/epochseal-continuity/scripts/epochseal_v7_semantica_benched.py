#!/usr/bin/env python3
"""epochseal_v7_semantica_benched.py — Dormant V7 Semantica & Legacy Stop Phase-2 Helpers (Strictly Benched OFF in Pure V6).

Isolated out of `epochseal_stop_auditor.py` so Pure-V6 runtime modules stay crisp and auditable
while preserving full backward-compatible imports for opt-in V7 (`AGY_ENABLE_SEMANTICA_V7=1`) and
legacy Phase-A regression suites.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import epochseal_continuity_core as epoch_continuity
import epochseal_memory_http_bridge as bridge


def shortlist_staged_deltas_for_curation(
    conv_id: str,
    limit: int = 14,
    db_path: Path | None = None,
) -> tuple[list[dict[str, Any]], list[int], list[int]]:
    deltas = epoch_continuity.get_unharvested_deltas(conv_id, limit=limit, db_path=db_path)
    if not deltas:
        return [], [], []

    lines: list[str] = []
    questions: dict[str, dict[str, Any]] = {}
    for idx, d in enumerate(deltas, start=1):
        summ = str(d["payload"].get("summary") or "")[:200]
        reas = str(d["payload"].get("reasoning") or "")[:160]
        lines.append(f"ITEM_{idx} [{d['delta_kind']}] {summ} | reasoning={reas or '(none)'}")
        questions[f"C{idx}"] = {
            "type": "noul",
            "instructions": (
                f"Is ITEM_{idx} a high-signal durable engineering fact (bug root cause, verified test/command result, "
                "architecture/schema lock, or substantive file fix) worth retaining in L1 working memory?"
            ),
            "criteria": {
                "true": "Substantive file fix, root-cause diagnosis, verified test/command result, or locked architecture decision.",
                "false": "Routine navigation, trivial ls/status/read chatter, or redundant noise with zero durable value.",
            },
        }

    state_blob = "[STAGED_TURN_DELTAS]\n" + "\n".join(lines)
    shortlist: list[dict[str, Any]] = []
    signal_ids: list[int] = []
    noise_ids: list[int] = []

    ans_map, st_j = bridge.call_systemone_batch(state_blob, questions, timeout_sec=3.0)
    if st_j == "OK":
        for idx, d in enumerate(deltas, start=1):
            ans = ans_map.get(f"C{idx}")
            p = float(ans.prob) if (ans and ans.status == "OK") else float(d.get("lasme_conf", 0.0))
            if p >= 0.55:
                shortlist.append({**d, "paragon_p": round(p, 3)})
                signal_ids.append(d["id"])
            else:
                noise_ids.append(d["id"])
    else:
        for d in deltas:
            if float(d.get("lasme_conf", 0.0)) >= 0.72:
                shortlist.append({**d, "paragon_p": float(d.get("lasme_conf", 0.72))})
                signal_ids.append(d["id"])
            else:
                noise_ids.append(d["id"])

    return shortlist, signal_ids, noise_ids


def run_phase2_auto_curation(
    conv_id: str,
    transcript_path: str,
    *,
    last_curated_step: int = -1,
    workspace: str = "",
    db_path: Path | None = None,
    read_turn_fn: Any = None,
) -> dict[str, Any]:
    """Legacy pre-v6.2 Stop auto-curation helper (replaced in v6.2 by detached `epochseal_checkpoint_runner.py`)."""
    cur_step, _reply, tool_names = read_turn_fn(transcript_path) if read_turn_fn else (0, "", [])
    ran_tdai_write = any("tdai_store_fact" in c.lower() or "tdai_checkpoint" in c.lower() for c in tool_names)
    if ran_tdai_write:
        unharv = epoch_continuity.get_unharvested_deltas(conv_id, limit=24, db_path=db_path)
        if unharv:
            epoch_continuity.mark_deltas_harvested(conv_id, [d["id"] for d in unharv], db_path=db_path)
        return {"status": "DONE", "cur_step": cur_step, "shortlist_count": 0}

    if cur_step > 0 and cur_step <= last_curated_step:
        return {"status": "SKIPPED_SAME_STEP", "cur_step": cur_step, "shortlist_count": 0}

    shortlist, sig_ids, noise_ids = shortlist_staged_deltas_for_curation(conv_id, limit=14, db_path=db_path)
    if noise_ids:
        epoch_continuity.mark_deltas_harvested(conv_id, noise_ids, db_path=db_path)
    if not shortlist:
        return {"status": "NO_CANDIDATES", "cur_step": cur_step, "shortlist_count": 0}

    epoch_continuity.mark_deltas_harvested(conv_id, sig_ids, db_path=db_path)
    items_md = "\n".join(
        f"- [{d['delta_kind']}|p={d.get('paragon_p', 0):.2f}] {str(d['payload'].get('summary') or '')[:170]}"
        for d in shortlist[:6]
    )
    resp = bridge.store_fact_http(
        text=f"Auto-curated Stop Phase-2 deltas (step={cur_step}, {len(shortlist)} kept, {len(noise_ids)} pruned):\n{items_md}",
        title=f"Stop Auto-Curation step={cur_step} ({conv_id[:8]})",
        tags="stop-auto-curation,phase2",
        workspace=workspace,
        session_id=conv_id,
    )
    status = "AUTO_FLUSHED" if bridge.is_tdai_response_ok(resp) else "HARVESTED_LOCAL"
    return {"status": status, "cur_step": cur_step, "shortlist_count": len(shortlist)}


def call_semantica_server_handler(handler_name: str, args_payload: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
    """Invoke a sanctioned handler inside `semantica-studio/mcp/server.py` (V7 opt-in only)."""
    studio_mcp_dir = Path(
        os.environ.get(
            "AGY_SEMANTICA_STUDIO_MCP_DIR",
            str(Path.home() / ".gemini/config/plugins/semantica-studio/mcp"),
        )
    ).expanduser()
    server_py = studio_mcp_dir / "server.py"
    if not server_py.is_file():
        return {"ok": False, "code": "SEMANTICA_SERVER_UNAVAILABLE", "path": str(server_py)}
    sem_py = Path(
        os.environ.get(
            "AGY_SEMANTICA_PYTHON",
            str(Path.home() / ".local/share/semantica/venv/bin/python"),
        )
    ).expanduser()
    py_exe = str(sem_py) if sem_py.is_file() else sys.executable
    driver = "\n".join([
        "import json, sys",
        f"sys.path.insert(0, {str(studio_mcp_dir)!r})",
        "import server, lifecycle as LC",
        "payload = json.loads(sys.stdin.read())",
        "try:",
        f"    res = getattr(server, {handler_name!r})(payload)",
        "    print(json.dumps(res, ensure_ascii=False))",
        "except LC.SemanticaRefusal as ref:",
        "    print(json.dumps({'ok': False, 'code': ref.token, 'detail': str(ref)}, ensure_ascii=False))",
    ])
    proc = subprocess.run(
        [py_exe, "-c", driver],
        input=json.dumps(args_payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=os.environ.copy(),
    )
    out = (proc.stdout or "").strip()
    if out:
        try:
            return json.loads(out.splitlines()[-1])
        except Exception as _exc:
            sys.stderr.write(f"[epochseal_v7_semantica_benched] call_semantica_server_handler: {type(_exc).__name__}: {_exc}\n")
    return {
        "ok": False,
        "code": "SEMANTICA_SERVER_CALL_FAILED",
        "rc": proc.returncode,
        "stderr": (proc.stderr or "")[-400:],
    }


def promote_semantica_queue(
    project: str,
    *,
    candidate_id: str = "",
    limit: int = 5,
    category: str = "architecture",
    weight_tier: str = "W4",
    session_id: str = "",
    evidence_refs: list[str] | None = None,
    bound_symbols: list[str] | None = None,
    dry_run: bool = False,
    timeout: float = 15.0,
    server_caller: Any = None,
) -> dict[str, Any]:
    """Promote grounded MiMo-Code `semantica_promotion_queue.jsonl` discoveries into Brain-4 Semantica (V7 opt-in only)."""
    if not epoch_continuity.is_semantica_v7_enabled():
        return {
            "ok": False,
            "code": "SEMANTICA_V7_BENCHED",
            "project": epoch_continuity.canonical_project_slug(project),
            "promoted": [],
            "skipped": [],
            "pending_remaining": 0,
        }
    proj = epoch_continuity.canonical_project_slug(project)
    if not project or not str(project).strip():
        return {"ok": False, "code": "SEMANTICA_PROJECT_REQUIRED"}
    root = Path(
        os.environ.get("AGY_EPOCH_MARKDOWN_ROOT") or str(Path.home() / ".gemini/config/state/epoch-markdown")
    ).expanduser()
    proj_dir = root / "projects" / proj
    queue_path = proj_dir / "semantica_promotion_queue.jsonl"
    if not queue_path.is_file():
        return {
            "ok": True,
            "project": proj,
            "promoted": [],
            "skipped": [],
            "pending_remaining": 0,
            "note": "No semantica_promotion_queue.jsonl found yet; run distill first.",
        }

    rows: list[dict[str, Any]] = []
    for raw_ln in queue_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw_ln.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                rows.append(obj)
        except Exception:
            return {"ok": False, "code": "SEMANTICA_QUEUE_CORRUPT", "path": str(queue_path)}

    selected_idxs: list[int] = []
    for idx, row in enumerate(rows):
        if str(row.get("status") or "PENDING").upper() != "PENDING":
            continue
        if candidate_id and str(row.get("id") or "") != candidate_id:
            continue
        selected_idxs.append(idx)
        if len(selected_idxs) >= max(1, min(int(limit), 20)):
            break

    if not selected_idxs:
        pending_left = sum(1 for r in rows if str(r.get("status") or "PENDING").upper() == "PENDING")
        return {
            "ok": True,
            "project": proj,
            "promoted": [],
            "skipped": [],
            "pending_remaining": pending_left,
        }

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "project": proj,
            "candidates": [rows[i] for i in selected_idxs],
        }

    promoted: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    backlinks: list[str] = []
    caller_sess = (session_id or os.environ.get("AGY_SESSION_ID") or "epoch-semantica-promote").strip()
    call_fn = server_caller or call_semantica_server_handler

    for idx in selected_idxs:
        row = rows[idx]
        text = str(row.get("text") or "").strip()
        cand_ev = [str(e).strip() for e in (row.get("evidenceRefs") or []) if str(e).strip()]
        extra_ev = [str(e).strip() for e in (evidence_refs or []) if str(e).strip()]
        merged_ev = list(dict.fromkeys([*cand_ev, *extra_ev]))
        if not merged_ev:
            skipped.append({"id": row.get("id"), "code": "SEMANTICA_PROMOTION_EVIDENCE_REQUIRED"})
            continue

        sec_hdr = str(row.get("section") or "MiMo-Code distilled discovery").strip()
        scenario = f"{sec_hdr}: {text[:160]}"
        reasoning = f"Distilled from MiMo-Code frontend ({row.get('id') or 'queue'}) with grounded evidence: {text}"
        outcome = text[:260]
        res_rec = call_fn(
            "_handle_record_decision",
            {
                "project": proj,
                "session_id": str(row.get("convId") or caller_sess),
                "category": category,
                "scenario": scenario,
                "reasoning": reasoning,
                "outcome": outcome,
                "confidence": 0.85,
                "weight_tier": weight_tier if weight_tier in ("W3", "W4", "W5") else "W4",
                "lifecycle": "PROVISIONAL",
                "bound_symbols": list(bound_symbols or []),
                "evidence_refs": merged_ev,
                "source_layer": "mimocode-frontend",
            },
            timeout=timeout,
        )
        if not res_rec.get("ok"):
            skipped.append({
                "id": row.get("id"),
                "code": res_rec.get("code", "SEMANTICA_PROMOTE_ERROR"),
                "detail": res_rec.get("detail") or res_rec.get("stderr", ""),
            })
            continue
        did = str(res_rec["decision_id"])
        rec = res_rec.get("lifecycle_record") or {}
        row["status"] = "PROMOTED"
        row["decision_id"] = did
        row["promoted_at"] = rec.get("created_at", "")
        promoted.append({
            "candidate_id": row.get("id"),
            "decision_id": did,
            "pointer": f"semantica://{proj}/{did}",
            "lifecycle": rec.get("lifecycle", "PROVISIONAL"),
        })
        backlinks.append(f"- [semantica://{proj}/{did}] {text.lstrip('- ').strip()[:180]}")

    if promoted:
        tmp_q = queue_path.with_suffix(".jsonl.tmp")
        tmp_q.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        os.replace(tmp_q, queue_path)

    if backlinks:
        mem_path = proj_dir / "MEMORY.md"
        existing = mem_path.read_text(encoding="utf-8", errors="replace") if mem_path.is_file() else f"# Project Memory — {proj}\n"
        new_lines = [bl for bl in backlinks if bl not in existing]
        if new_lines:
            section_hdr = "## Brain-4 Semantica Back-Links"
            if section_hdr not in existing:
                updated = existing.rstrip() + f"\n\n{section_hdr}\n" + "\n".join(new_lines) + "\n"
            else:
                updated = existing.rstrip() + "\n" + "\n".join(new_lines) + "\n"
            tmp_m = mem_path.with_suffix(".md.tmp")
            tmp_m.write_text(updated, encoding="utf-8")
            os.replace(tmp_m, mem_path)

    pending_left = sum(1 for r in rows if str(r.get("status") or "PENDING").upper() == "PENDING")
    return {
        "ok": True,
        "project": proj,
        "promoted": promoted,
        "skipped": skipped,
        "pending_remaining": pending_left,
    }

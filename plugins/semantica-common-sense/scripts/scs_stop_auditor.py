#!/usr/bin/env python3
"""scs_stop_auditor.py — L1/L2/L3 H7 Grounded End-of-Build Stop-Hook Auditor.

Zero-cost 0ms bypass when 0 PROVISIONAL decisions exist for the session/project.
When >= 1 PROVISIONAL decision exists:
  - Pass 1 (Deterministic Grounding):
      * Non-empty evidence_refs
      * Repo-relative file:line exists and line <= file length
      * Bound symbols file::ident exist in repo source
      * Mechanical invariant conflict check against SEALED decisions on same symbol
  - Pass 1.5 (Structural Conflict + Policy Check):
      * Detects contradictory outcome/invariant values on shared bound_symbols or
        upstream ConflictDetector / PolicyEngine when running in semantica venv
  - Pass 2 (Single Batched System One :8090 Critic):
      * Evaluates Q_PROV_SLOP + Q_PROSE_CONFLICT for every PROVISIONAL item in ONE HTTP POST
      * HARD FAIL-CLOSED: if :8090 is unreachable/timeout -> returns `decision="block"`
        with `SCS_STOP_JUDGE_UNAVAILABLE` (NEVER blind-seals unaudited PROVISIONAL!)
  - Pass 3 (Atomic Seal or Bounce-Guarded Block):
      * Clean items atomically sealed via lifecycle.py `seal_provisional_decisions`
      * Rejected items block Stop (`SEMANTICA_STOP_AUDIT_BLOCKED`); single-bounce guard
        via SQLite stop_bounces emits `SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED` if unchanged.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import scs_graph_bus
import scs_index
import scs_paragon_fsm
import scs_post_sync
import scs_store
import scs_systemone_bridge


def _resolve_ref_file(repo: Path, ref: str) -> tuple[Path | None, int | None]:
    if ":" in ref and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", ref):
        parts = ref.split(":")
        line_num = None
        if re.match(r"^\d+(?:-\d+)?$", parts[-1]):
            line_num = int(parts[-1].split("-")[0])
            path_str = ":".join(parts[:-1])
        else:
            path_str = ref
    else:
        path_str = ref
        line_num = None

    if re.match(r"^[0-9a-f]{7,40}:", path_str):
        return None, None
    p = Path(path_str)
    if p.is_absolute():
        return p, line_num
    for base in (repo, Path.home() / "Workspace"):
        cand = base / path_str
        if cand.exists():
            return cand, line_num
    return repo / path_str, line_num


def _symbol_exists(repo: Path, sym: str) -> tuple[bool, str]:
    if "::" not in sym:
        return True, "non-file-qualified"
    fname, ident = sym.split("::", 1)
    fname, ident = fname.strip(), ident.strip()
    matches = [
        m for m in repo.rglob(Path(fname).name)
        if m.is_file() and "__pycache__" not in m.parts and ".git" not in m.parts
    ]
    if not matches:
        return False, f"file matching {fname!r} not found under {repo}"
    for m in matches:
        txt = m.read_text(encoding="utf-8", errors="replace")
        if re.search(rf"\b{re.escape(ident)}\b", txt):
            return True, f"verified {ident} in {m.relative_to(repo)}"
    return False, f"symbol {ident!r} not found in {fname!r} under {repo}"


def pass1_grounding(
    rec: dict[str, Any],
    repo: Path,
    sealed_by_sym: dict[str, list[dict[str, Any]]],
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    ev = list(rec.get("evidence_refs") or [])
    if not ev:
        issues.append({"code": "UNGROUNDED_NO_EVIDENCE", "detail": "PROVISIONAL decision has zero evidence_refs"})
    for ref in ev:
        fpath, lineno = _resolve_ref_file(repo, str(ref))
        if fpath is None:
            continue
        if not fpath.exists():
            issues.append({"code": "BROKEN_FILE_LINE_ANCHOR", "detail": f"evidence file not found: {ref}"})
            continue
        if lineno is not None and fpath.is_file():
            nlines = len(fpath.read_text(encoding="utf-8", errors="replace").splitlines())
            if lineno < 1 or lineno > nlines:
                issues.append({
                    "code": "BROKEN_FILE_LINE_ANCHOR",
                    "detail": f"evidence line {lineno} out of range (1..{nlines}) in {ref}",
                })

    for sym in rec.get("bound_symbols") or []:
        ok, detail = _symbol_exists(repo, str(sym))
        if not ok:
            issues.append({"code": "PHANTOM_BOUND_SYMBOL", "detail": detail})
        for srec in sealed_by_sym.get(str(sym), []):
            s_inv = str(srec.get("invariant_expr") or "").strip()
            p_inv = str(rec.get("invariant_expr") or "").strip()
            if s_inv and p_inv and s_inv != p_inv and rec.get("overrides_target") != srec.get("decision_id"):
                issues.append({
                    "code": "UNOVERRIDDEN_SEALED_CONFLICT",
                    "detail": (
                        f"PROVISIONAL invariant `{p_inv}` conflicts with SEALED "
                        f"{srec.get('canonical_key') or srec.get('decision_id')} (`{s_inv}`) on {sym}"
                    ),
                })
    return issues


def pass1_5_structural_conflicts(
    provisional_items: list[dict[str, Any]],
    sealed_items: list[dict[str, Any]],
) -> dict[str, list[dict[str, str]]]:
    """Check value/policy conflicts on overlapping symbols and categories (Pass 1.5)."""
    issues_by_id: dict[str, list[dict[str, str]]] = {}
    sealed_by_sym: dict[str, list[dict[str, Any]]] = {}
    for s in sealed_items:
        for sym in s.get("bound_symbols") or []:
            sealed_by_sym.setdefault(str(sym), []).append(s)

    # Optional upstream Semantica ConflictDetector if running in semantica venv
    upstream_detector = None
    try:
        from semantica.conflicts.conflict_detector import ConflictDetector  # type: ignore

        upstream_detector = ConflictDetector()
    except Exception:
        upstream_detector = None

    for p in provisional_items:
        did = str(p.get("decision_id") or "")
        if p.get("overrides_target"):
            continue
        p_syms = [str(s) for s in (p.get("bound_symbols") or [])]
        p_inv = str(p.get("invariant_expr") or "").strip()
        p_out = str(p.get("outcome") or "").strip().lower()
        for sym in p_syms:
            for s in sealed_by_sym.get(sym, []):
                s_inv = str(s.get("invariant_expr") or "").strip()
                s_out = str(s.get("outcome") or "").strip().lower()
                if upstream_detector is not None and s_inv and p_inv and s_inv != p_inv:
                    try:
                        entities = [
                            {"id": sym, "name": sym, "invariant_expr": s_inv, "source": s.get("decision_id")},
                            {"id": sym, "name": sym, "invariant_expr": p_inv, "source": did},
                        ]
                        conflicts = upstream_detector.detect_conflicts(entities, property_name="invariant_expr")
                        if conflicts:
                            issues_by_id.setdefault(did, []).append({
                                "code": "UPSTREAM_CONFLICT_DETECTED",
                                "detail": f"ConflictDetector flagged `{p_inv}` vs SEALED `{s_inv}` on {sym}",
                            })
                            continue
                    except Exception:
                        pass
                # Polarity inversion check on same symbol outcome (e.g., approved/enabled vs rejected/disabled)
                if (
                    ("disable" in p_out and "enable" in s_out)
                    or ("enable" in p_out and "disable" in s_out)
                    or ("allow" in p_out and "forbid" in s_out)
                    or ("forbid" in p_out and "allow" in s_out)
                ):
                    issues_by_id.setdefault(did, []).append({
                        "code": "POLICY_POLARITY_CONFLICT",
                        "detail": (
                            f"PROVISIONAL outcome ({p_out[:60]}) inverts SEALED "
                            f"{s.get('canonical_key') or s.get('decision_id')} ({s_out[:60]}) on {sym} without OVERRIDES"
                        ),
                    })
    return issues_by_id


def _git_diff_stat(repo: Path) -> str:
    if not (repo / ".git").exists():
        return ""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "diff", "--stat", "HEAD"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=2.0,
        )
        return proc.stdout.strip()[:2000] if proc.returncode == 0 else ""
    except Exception:
        return ""


def _seal_provisional_atomic(project: str, decision_ids: list[str], root: Path) -> dict[str, Any]:
    """Atomically graduate verified PROVISIONAL -> SEALED under flock, syncing context_graph.json & sidecar."""
    pdir = root / project
    lf_path = pdir / "lifecycle_state.json"
    cg_path = pdir / "context_graph.json"
    lock_path = pdir / ".lifecycle.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            st = scs_index._read_json_strict(lf_path)
            decs = st.get("decisions") or {}
            now = scs_store.iso_now()
            id_set = set(decision_ids)
            sealed: list[str] = []
            for did, rec in decs.items():
                if did in id_set and isinstance(rec, dict) and str(rec.get("lifecycle", "")).upper() == "PROVISIONAL":
                    rec["lifecycle"] = "SEALED"
                    rec["updated_at"] = now
                    rec["sealed_at"] = now
                    rec.setdefault("provenance_log", []).append({
                        "ts": now,
                        "action": "SEAL",
                        "note": "scs-stop-hook-audit-pass",
                    })
                    sealed.append(did)
            st["updated_at"] = now
            scs_index._atomic_write_json(lf_path, st)

            # Sync lifecycle="SEALED" onto context_graph.json nodes if present
            if sealed and cg_path.is_file():
                cg_obj = scs_index._read_json_strict(cg_path)
                sealed_set = set(sealed)
                changed_cg = False
                for coll_key in ("nodes", "entities"):
                    items = cg_obj.get(coll_key)
                    if isinstance(items, list):
                        for node in items:
                            if not isinstance(node, dict):
                                continue
                            nid = str(node.get("id") or node.get("decision_id") or "")
                            props = node.get("properties") if isinstance(node.get("properties"), dict) else None
                            meta = node.get("metadata") if isinstance(node.get("metadata"), dict) else None
                            if nid in sealed_set or (props and str(props.get("decision_id") or "") in sealed_set):
                                if props is not None:
                                    props["lifecycle"] = "SEALED"
                                    props["sealed_at"] = now
                                if meta is not None:
                                    meta["lifecycle"] = "SEALED"
                                    meta["sealed_at"] = now
                                if "lifecycle" in node:
                                    node["lifecycle"] = "SEALED"
                                changed_cg = True
                if changed_cg:
                    scs_index._atomic_write_json(cg_path, cg_obj)

            idx = scs_index.compile_invariants_index(project, lf_path)
            scs_index._atomic_write_json(pdir / "_invariants_index.json", idx)

            reg_path = root / "_registry.json"
            reg: dict[str, Any] = {"updated_at": now, "projects": {}}
            if reg_path.is_file():
                loaded = scs_index._read_json_strict(reg_path)
                if isinstance(loaded.get("projects"), dict):
                    reg = loaded
                else:
                    raise scs_index.ScsStoreCorruptError(
                        "SCS_STORE_CORRUPT",
                        f"_registry.json missing 'projects' object at {reg_path}",
                        str(reg_path),
                    )
            reg["updated_at"] = now
            reg["projects"][project] = {
                "project": project,
                "graph_path": str(cg_path),
                "lifecycle_path": str(lf_path),
                "updated_at": now,
                "decisions_total": idx["decisions_total"],
                "counts": {
                    "PROVISIONAL": idx["provisional_total"],
                    "SEALED": idx["sealed_total"],
                    "OVERRIDDEN": idx["overridden_total"],
                },
            }
            scs_index._atomic_write_json(reg_path, reg)
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
    scs_post_sync._ping_sidecar_reload(project, root)
    return {"ok": True, "project": project, "sealed": sealed}


def audit_provisional_decisions(
    *,
    project: str,
    repo: Path,
    session_id: str,
    session_filter: str | None = None,
    root: Path | None = None,
    db_path: Path | None = None,
    cal_path: Path | None = None,
    bridge: Any = scs_systemone_bridge,
    seal_on_pass: bool = True,
) -> dict[str, Any]:
    """Run full H7 Stop audit pipeline (Pass 1 -> Pass 1.5 -> Pass 2 :8090 -> Pass 3 Seal/Block)."""
    t0 = time.perf_counter()
    cg_root = root or scs_index.get_context_graphs_root()
    lf_path = cg_root / project / "lifecycle_state.json"

    def _corrupt_store_stop(tok: str, detail: str, path_str: str) -> dict[str, Any]:
        lat_ms = (time.perf_counter() - t0) * 1000.0
        prior = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:h7-store", tok, db_path=db_path)
        if prior >= 1:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H7_STOP_AUDIT",
                verdict="warn",
                token="SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED",
                latency_ms=lat_ms,
                detail={"error": detail, "path": path_str, "store_error": tok, "bounces": prior + 1},
                db_path=db_path,
            )
            return {
                "systemMessage": (
                    f"SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED ({tok}): Brain-4 authoritative store remains unreadable "
                    f"after 1 bounce; halting bounce loop for operator repair: {detail}"
                )
            }
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H7_STOP_AUDIT",
            verdict="block",
            token=tok,
            latency_ms=lat_ms,
            detail={"error": detail, "path": path_str, "bounces": 1},
            db_path=db_path,
        )
        return {"decision": "block", "reason": f"{tok}: {detail}"}

    try:
        st = scs_index._read_json_strict(lf_path)
    except scs_index.ScsStoreCorruptError as exc:
        return _corrupt_store_stop(exc.token, exc.detail, exc.path)

    decs = st.get("decisions")
    if not isinstance(decs, dict):
        return _corrupt_store_stop("SCS_STORE_CORRUPT", f"invalid decisions map at {lf_path}", str(lf_path))

    # Active Session N-Graph Bus check (0ms no-op on unbound sessions; fail-closed if any fail_closed=True graph corrupt)
    ng_ctx = scs_graph_bus.get_active_enforcement_graph_context(
        query_text=project,
        context_graphs_root=cg_root,
        max_chars=2000,
        extra_only=True,
    )
    if ng_ctx["fail_closed_errors"]:
        return _corrupt_store_stop(
            "SCS_GRAPH_PROVIDER_UNAVAILABLE",
            f"Session fail_closed graph provider error: {'; '.join(ng_ctx['fail_closed_errors'])}",
            str(cg_root),
        )
    scs_store.clear_stop_bounce(session_id, f"{project}:h7-store", db_path=db_path)
    ng_judge_context = str(ng_ctx.get("judge_context") or "")

    provisional: list[dict[str, Any]] = []
    sealed: list[dict[str, Any]] = []
    sealed_by_sym: dict[str, list[dict[str, Any]]] = {}

    for did, rec in decs.items():
        if not isinstance(rec, dict):
            continue
        lc = str(rec.get("lifecycle", "SEALED")).upper()
        if lc == "SEALED":
            sealed.append(rec)
            for sym in rec.get("bound_symbols") or []:
                sealed_by_sym.setdefault(str(sym), []).append(rec)
        elif lc == "PROVISIONAL":
            creator = str(rec.get("creator_session") or "")
            if session_filter and creator and creator != session_filter:
                continue
            # Skip legacy un-symbolled auto-extracted checkpoint fragments so H7 audits real build decisions cleanly
            if str(rec.get("source_layer") or "") == "mimocode-frontend" and not (rec.get("bound_symbols") or []):
                continue
            provisional.append(rec)

    # Zero-cost 0ms fast path when 0 PROVISIONAL decisions exist
    if not provisional:
        return {}

    prov_ids = sorted(str(r.get("decision_id") or "") for r in provisional)
    prov_hash = hashlib.sha256(
        json.dumps([(r.get("decision_id"), r.get("updated_at"), r.get("reasoning")) for r in provisional], sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]

    # Pass 1 + Pass 1.5 deterministic checks
    pass1_rejects: dict[str, list[dict[str, str]]] = {}
    p15_issues = pass1_5_structural_conflicts(provisional, sealed)
    for rec in provisional:
        did = str(rec.get("decision_id") or "")
        issues = pass1_grounding(rec, repo, sealed_by_sym) + p15_issues.get(did, [])
        if issues:
            pass1_rejects[did] = issues

    # Build nearest SEALED context for Pass 2
    prov_syms = {str(s) for r in provisional for s in (r.get("bound_symbols") or [])}
    prov_files = {Path(s.split("::", 1)[0]).name for s in prov_syms if "::" in s}
    matched_sealed = [
        s for s in sealed
        if any(
            str(sym) in prov_syms or Path(str(sym).split("::", 1)[0]).name in prov_files
            for sym in (s.get("bound_symbols") or [])
        )
    ][:10]

    # Pass 2: Batched POST /v1/systemone call(s) in chunks of <=4 items (8 questions/chunk).
    # EVERY non-Pass1-rejected provisional item MUST be judged before sealing (never blind-seal #5+!).
    all_candidates = [r for r in provisional if str(r.get("decision_id")) not in pass1_rejects]
    judge_rejects: dict[str, str] = {}
    steer_advisories: list[str] = []
    judged_ok_ids: set[str] = set()
    cal = scs_store.load_calibration(cal_path)

    for chunk_start in range(0, len(all_candidates), 4):
        chunk = all_candidates[chunk_start : chunk_start + 4]
        lines = ["=== [NEAREST_SEALED_DECISION] ==="]
        for s in matched_sealed:
            lines.append(
                f"- [{s.get('canonical_key') or s.get('decision_id')}] {s.get('scenario')} | "
                f"invariant={s.get('invariant_expr') or 'none'} | outcome={s.get('outcome')}"
            )
        lines.append("\n=== [GIT_DIFF] ===")
        lines.append(_git_diff_stat(repo) or "(no working tree diff)")
        if ng_judge_context:
            lines.append("\n=== [SESSION_N_GRAPH_CONTEXT] ===")
            lines.append(ng_judge_context)
        lines.append("\n=== [PROVISIONAL_DECISION] ===")

        questions: dict[str, dict[str, Any]] = {}
        gate_map: dict[str, str] = {}
        for idx_i, rec in enumerate(chunk):
            tag = f"D{idx_i}"
            lines.append(
                f"[{tag}] id={rec.get('decision_id')}\n"
                f"  scenario: {rec.get('scenario')}\n"
                f"  reasoning: {rec.get('reasoning')}\n"
                f"  outcome: {rec.get('outcome')}\n"
                f"  bound_symbols: {rec.get('bound_symbols')}\n"
                f"  invariant_expr: {rec.get('invariant_expr')}\n"
                f"  overrides_target: {rec.get('overrides_target')}\n"
                f"  evidence_refs: {rec.get('evidence_refs')}"
            )
            questions[f"{tag}_slop"] = bridge.build_h7_slop_question(tag)
            gate_map[f"{tag}_slop"] = "H7_PROV_SLOP"
            if matched_sealed:
                questions[f"{tag}_conflict"] = bridge.build_h7_conflict_question(tag)
                gate_map[f"{tag}_conflict"] = "H7_PROSE_CONFLICT"

        answers, status = bridge.systemone_batch(
            "\n".join(lines),
            questions,
            gate_map=gate_map,
            timeout_sec=4.2,
            db_path=db_path,
            cal_path=cal_path,
        )
        # HARD FAIL-CLOSED: dead :8090 MUST refuse blind sealing (with single-bounce cap so Stop never loops)!
        if status != "OK":
            lat_ms = (time.perf_counter() - t0) * 1000.0
            prior_u = scs_store.get_and_bump_stop_bounce(
                session_id, f"{project}:h7-judge", f"h7-unavail:{status}", db_path=db_path
            )
            if prior_u >= 1:
                scs_store.log_hook_event(
                    session_id=session_id,
                    project=project,
                    hook_id="H7_STOP_AUDIT",
                    verdict="warn",
                    token="SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED",
                    latency_ms=lat_ms,
                    detail={"provisional_ids": prov_ids, "batch_status": status, "bounces": prior_u + 1},
                    db_path=db_path,
                )
                return {
                    "systemMessage": (
                        f"SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED (SCS_STOP_JUDGE_UNAVAILABLE): System One (:8090) "
                        f"remained unreachable ({status}) after 1 Stop bounce; 0 PROVISIONAL decisions sealed."
                    )
                }
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H7_STOP_AUDIT",
                verdict="block",
                token="SCS_STOP_JUDGE_UNAVAILABLE",
                latency_ms=lat_ms,
                detail={"provisional_ids": prov_ids, "batch_status": status, "bounces": 1},
                db_path=db_path,
            )
            return {
                "decision": "block",
                "reason": (
                    f"SCS_STOP_JUDGE_UNAVAILABLE: System One Paragon (:8090 imajev-4b) is unreachable "
                    f"({status}). Refusing to blind-seal {len(all_candidates)} PROVISIONAL decision(s) "
                    f"in project '{project}'. Restore :8090 and retry Stop."
                ),
            }
        scs_store.clear_stop_bounce(session_id, f"{project}:h7-judge", db_path=db_path)

        for idx_i, rec in enumerate(chunk):
            tag = f"D{idx_i}"
            did = str(rec.get("decision_id") or "")
            slop_ans = answers.get(f"{tag}_slop")
            slop_act, slop_tok = scs_paragon_fsm.fuse_decision(
                gate_id="H7_PROV_SLOP", answer=slop_ans, batch_status=status, cal=cal
            )
            if matched_sealed:
                conf_ans = answers.get(f"{tag}_conflict")
                conf_act, conf_tok = scs_paragon_fsm.fuse_decision(
                    gate_id="H7_PROSE_CONFLICT", answer=conf_ans, batch_status=status, cal=cal
                )
            else:
                conf_ans, conf_act, conf_tok = None, "allow", "H7_PROSE_CONFLICT_NO_SEALED"
            if slop_act == "unavailable" or conf_act == "unavailable":
                bad_tok = slop_tok if slop_act == "unavailable" else conf_tok
                lat_ms = (time.perf_counter() - t0) * 1000.0
                scs_store.log_hook_event(
                    session_id=session_id,
                    project=project,
                    hook_id="H7_STOP_AUDIT",
                    verdict="block",
                    token="SCS_STOP_JUDGE_UNAVAILABLE",
                    latency_ms=lat_ms,
                    detail={"decision_id": did, "sub_token": bad_tok},
                    db_path=db_path,
                )
                return {
                    "decision": "block",
                    "reason": (
                        f"SCS_STOP_JUDGE_UNAVAILABLE ({bad_tok}): Incomplete or corrupted judge verdict "
                        f"for PROVISIONAL decision '{did}' in '{project}'. Refusing blind seal."
                    ),
                }
            if slop_act == "deny":
                judge_rejects[did] = f"{slop_tok}: System One rejected decision as ungrounded/slop (p={slop_ans.prob:.3f})"
            elif conf_act == "deny":
                judge_rejects[did] = f"{conf_tok}: System One detected un-overridden contradiction with SEALED law (p={conf_ans.prob:.3f})"
            elif slop_act == "warn" or conf_act == "warn":
                w_tok = slop_tok if slop_act == "warn" else conf_tok
                w_prob = slop_ans.prob if slop_act == "warn" else conf_ans.prob
                if w_tok.endswith("_STEER_WARN"):
                    # In STEER mode, refuse blind-sealing flagged PROVISIONAL items but emit an advisory (non-blocking)
                    steer_advisories.append(
                        f"- {did}: [{w_tok}] System One flagged risk (p={w_prob:.3f}) in STEER mode; left PROVISIONAL for refinement."
                    )
                else:
                    judge_rejects[did] = f"{w_tok}: System One flagged borderline risk (p={w_prob:.3f}); refine or explicitly override before sealing"
            elif slop_tok == "SCS_JUDGE_ABSTAINED" or conf_tok == "SCS_JUDGE_ABSTAINED":
                judge_rejects[did] = "SCS_JUDGE_ABSTAINED: System One abstained on audit question; refine evidence/reasoning before sealing"
            else:
                judged_ok_ids.add(did)

    # Partition clean vs rejected (STRICTLY only decisions explicitly verified clean by Pass 1 + Pass 2)
    clean_ids = [
        str(r.get("decision_id"))
        for r in provisional
        if str(r.get("decision_id")) in judged_ok_ids
        and str(r.get("decision_id")) not in pass1_rejects
        and str(r.get("decision_id")) not in judge_rejects
    ]

    if not pass1_rejects and not judge_rejects:
        if clean_ids and seal_on_pass:
            _seal_provisional_atomic(project, clean_ids, cg_root)
            scs_store.clear_stop_bounce(session_id, project, db_path=db_path)
        lat_ms = (time.perf_counter() - t0) * 1000.0
        if steer_advisories:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H7_STOP_AUDIT",
                verdict="warn",
                token="H7_STEER_WARN",
                latency_ms=lat_ms,
                detail={"sealed_ids": clean_ids, "steer_advisories": steer_advisories},
                db_path=db_path,
            )
            return {
                "systemMessage": (
                    f"[SEMANTICA H7 STEER | {project}] Left {len(steer_advisories)} flagged PROVISIONAL "
                    f"decision(s) unsealed (non-blocking STEER advisory):\n" + "\n".join(steer_advisories[:6])
                )
            }
        if clean_ids and seal_on_pass:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H7_STOP_AUDIT",
                verdict="allow",
                token="SCS_STOP_SEALED_OK",
                latency_ms=lat_ms,
                detail={"sealed_ids": clean_ids},
                db_path=db_path,
            )
            return {
                "systemMessage": (
                    f"[SEMANTICA H7 SEALED | {project}] Audited and sealed {len(clean_ids)} PROVISIONAL "
                    f"decision(s) via Pass 1 + Pass 1.5 + System One :8090."
                )
            }
        return {}

    # Any rejections -> single-bounce Stop guard
    prior_bounces = scs_store.get_and_bump_stop_bounce(session_id, project, prov_hash, db_path=db_path)
    rejection_lines: list[str] = []
    for did, iss_list in pass1_rejects.items():
        for iss in iss_list:
            rejection_lines.append(f"- {did}: [{iss['code']}] {iss['detail']}")
    for did, msg in judge_rejects.items():
        rejection_lines.append(f"- {did}: {msg}")

    lat_ms = (time.perf_counter() - t0) * 1000.0
    if prior_bounces >= 1:
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H7_STOP_AUDIT",
            verdict="warn",
            token="SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED",
            latency_ms=lat_ms,
            detail={"rejections": rejection_lines, "bounces": prior_bounces + 1},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                "SEMANTICA_STOP_MANUAL_REVIEW_REQUIRED: PROVISIONAL decisions remain unsealed after retry; "
                "halting bounce loop for operator review:\n" + "\n".join(rejection_lines[:6])
            )
        }

    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H7_STOP_AUDIT",
        verdict="block",
        token="SEMANTICA_STOP_AUDIT_BLOCKED",
        latency_ms=lat_ms,
        detail={"rejections": rejection_lines, "bounces": 1},
        db_path=db_path,
    )
    return {
        "decision": "block",
        "reason": (
            f"SEMANTICA_STOP_AUDIT_BLOCKED ({len(pass1_rejects) + len(judge_rejects)} rejected PROVISIONAL "
            f"decision(s) in '{project}'):\n"
            + "\n".join(rejection_lines[:8])
            + "\nFix via semantica_refine_decision or record formal semantica_override_decision before stopping."
        ),
    }


def handle_stop(
    payload: dict[str, Any],
    *,
    root: Path | None = None,
    db_path: Path | None = None,
    cal_path: Path | None = None,
) -> dict[str, Any]:
    session_id = str(payload.get("session_id") or payload.get("conversation_id") or "unknown")
    cwd = str(payload.get("cwd") or payload.get("workspace_root") or os.getcwd())
    tpath = str(payload.get("transcript_path") or payload.get("transcriptPath") or "")
    stop_excerpt = str(payload.get("stop_excerpt") or payload.get("assistant_response") or "")
    cg_root = root or scs_index.get_context_graphs_root()

    # H10 (+ merged H12b when example_app_domain active): Enforce unhealed CanvasApp firewall lockout
    pb_stop: dict[str, Any] | None = None
    pb_meta: dict[str, Any] = {}
    if scs_store.is_tool_guard_enabled("canvas-app"):
        import scs_canvas_app_firewall
        pb_proj = scs_store.get_active_session_project() or "example-app"
        pb_stop = scs_canvas_app_firewall.check_canvas_app_stop(
            session_id=session_id,
            project=pb_proj,
            root=cg_root,
            db_path=db_path,
            cal_path=cal_path,
            transcript_path=tpath,
            stop_excerpt=stop_excerpt,
            _meta=pb_meta,
        )
        if pb_stop and pb_stop.get("decision") == "block":
            return pb_stop

    # H12b Standalone example-project Stop Honesty Check (runs when example_app_domain active, H10b did not evaluate H12b,
    # AND this session actually has example-project activity/violations/CanvasApp state or is inside a example-project repo — NEW-06(3))
    if not pb_meta.get("h12b_evaluated"):
        try:
            import scs_example_app_firewall
            p_proj = scs_store.get_active_session_project() or ""
            if scs_example_app_firewall.is_example_app_domain_active(p_proj):
                p_open = scs_store.list_open_example_app_violations(session_id, db_path=db_path)
                p_pb = scs_store.list_canvas_app_states(session_id, db_path=db_path)
                p_cnt = scs_store.get_session_counters(session_id, p_proj or "example-app", db_path=db_path)
                p_edited = list((p_cnt or {}).get("edited_files") or [])
                p_cwd_root, _ = scs_example_app_firewall._find_example_app_repo_root(cwd)
                cwd_is_example_app = (
                    p_cwd_root is not None
                    or "example-app" in cwd.replace("\\", "/").lower()
                )
                has_example_app_edits = any(
                    "example-app" in str(ef).replace("\\", "/").lower()
                    or scs_example_app_firewall._find_example_app_repo_root(str(ef))[0] is not None
                    for ef in p_edited
                )
                # Also honor explicit non-empty stop_excerpt when cwd is default /workspace (not an explicit foreign repo)
                cwd_resolved_proj = None
                try:
                    cwd_resolved_proj = scs_index.resolve_project(file_paths=[cwd], root=cg_root) if cwd else None
                except Exception:
                    cwd_resolved_proj = None
                in_foreign_project = bool(cwd_resolved_proj and cwd_resolved_proj != "example-app")
                pure_foreign_turn = (
                    not p_open
                    and not p_pb
                    and scs_store.session_turn_is_pure_foreign_project(session_id, p_proj or "example-app", db_path=db_path)
                )
                should_run_h12b = (not pure_foreign_turn) and (
                    bool(p_open)
                    or bool(p_pb)
                    or has_example_app_edits
                    or cwd_is_example_app
                    or (not in_foreign_project and bool(stop_excerpt or tpath))
                )
                if should_run_h12b:
                    p_stop = scs_example_app_firewall.evaluate_example_app_stop(
                        session_id=session_id,
                        project=p_proj or "example-app",
                        transcript_path=tpath,
                        stop_excerpt=stop_excerpt,
                        db_path=db_path,
                        cal_path=cal_path,
                    )
                    if p_stop and p_stop.get("decision") == "block":
                        return p_stop
                    if p_stop and p_stop.get("systemMessage"):
                        pb_stop = p_stop
        except ImportError:
            pass

    try:
        proj = scs_index.resolve_project(cwd=cwd, root=cg_root)
    except scs_index.ScsStoreCorruptError as exc:
        return {"decision": "block", "reason": f"{exc.token}: {exc.detail}"}
    if not proj:
        return pb_stop or {}

    res = audit_provisional_decisions(
        project=proj,
        repo=Path(cwd),
        session_id=session_id,
        session_filter=None if session_id == "unknown" else session_id,
        root=cg_root,
        db_path=db_path,
        cal_path=cal_path,
    )
    if pb_stop and pb_stop.get("systemMessage") and res.get("decision") not in ("block", "continue"):
        prev_msg = str(res.get("systemMessage") or "").strip()
        merged = f"{pb_stop['systemMessage']}\n\n{prev_msg}".strip()
        return {**res, "systemMessage": merged}
    return res

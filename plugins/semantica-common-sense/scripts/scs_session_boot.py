#!/usr/bin/env python3
"""scs_session_boot.py — L1 H1 SessionStart Brain-4 Health Banner (<5ms, 0 HTTP).

Reads _registry.json and _invariants_index.json only (NEVER parses context_graph.json).
On corrupt storage, emits a loud SCS_STORE_CORRUPT banner instead of failing silently.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import scs_graph_bus
import scs_index
import scs_store


def handle_session_start(
    payload: dict[str, Any],
    *,
    root: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    session_id = str(payload.get("session_id") or payload.get("conversation_id") or "unknown")
    cwd = str(payload.get("cwd") or payload.get("workspace_root") or "")
    sctx = scs_store.get_active_session_context()
    providers = scs_store.get_active_graph_providers()
    ver_tag = str(sctx.get("version_id") or "")
    mode_tag = str(sctx.get("mode") or "")

    try:
        graph_bundle = (
            scs_graph_bus.load_session_graph_bundle(providers, context_graphs_root=root)
            if providers
            else None
        )
        if graph_bundle and not graph_bundle["ok"]:
            err_txt = "; ".join(graph_bundle["fail_closed_errors"])[:220]
            lat_ms = (time.perf_counter() - t0) * 1000.0
            scs_store.log_hook_event(
                session_id=session_id,
                project=str(sctx.get("project") or ""),
                hook_id="H1_SESSION_BOOT",
                verdict="error",
                token="SCS_GRAPH_PROVIDER_FAIL_CLOSED",
                latency_ms=lat_ms,
                detail={"errors": graph_bundle["fail_closed_errors"], "version_id": ver_tag},
                db_path=db_path,
            )
            return {"systemMessage": f"[SCS_GRAPH_PROVIDER_FAIL_CLOSED | {ver_tag or 'scs'}] {err_txt}"[:380]}

        proj = scs_index.resolve_project(cwd=cwd, root=root)
        if not proj:
            if graph_bundle and graph_bundle["provider_count"] > 0:
                lat_ms = (time.perf_counter() - t0) * 1000.0
                p_label = str(sctx.get("project") or "session")
                msg = (
                    f"[SCS | {p_label} | ver={ver_tag or 'local'} | {mode_tag or 'FULL'}] "
                    f"Graphs: {graph_bundle['boot_summary']} ({lat_ms:.1f}ms)."
                )[:380]
                scs_store.log_hook_event(
                    session_id=session_id,
                    project=p_label,
                    hook_id="H1_SESSION_BOOT",
                    verdict="allow",
                    token="SCS_BOOT_PINNED_GRAPHS",
                    latency_ms=lat_ms,
                    detail={"version_id": ver_tag, "mode": mode_tag, "graphs": graph_bundle["boot_summary"]},
                    db_path=db_path,
                )
                return {"systemMessage": msg}
            projects = scs_index.list_registered_projects(root=root)
            if not projects:
                lat_ms = (time.perf_counter() - t0) * 1000.0
                scs_store.log_hook_event(
                    session_id=session_id,
                    project="",
                    hook_id="H1_SESSION_BOOT",
                    verdict="allow",
                    token="SCS_NO_PROJECTS",
                    latency_ms=lat_ms,
                    detail={"cwd": cwd},
                    db_path=db_path,
                )
                return {}
            # Multi-project root summary (<= 380 chars)
            parts = []
            for slug, meta in sorted(projects.items())[:4]:
                cnt = meta.get("counts") or {}
                parts.append(f"{slug}(S={cnt.get('SEALED', 0)},P={cnt.get('PROVISIONAL', 0)})")
            msg = (
                f"[SEMANTICA-COMMON-SENSE] Active graphs: {', '.join(parts)}. "
                "H2 tamper wall + H3 edit guard ARMED."
            )[:380]
            lat_ms = (time.perf_counter() - t0) * 1000.0
            scs_store.log_hook_event(
                session_id=session_id,
                project="*",
                hook_id="H1_SESSION_BOOT",
                verdict="allow",
                token="SCS_BOOT_MULTI",
                latency_ms=lat_ms,
                detail={"projects": list(projects.keys())},
                db_path=db_path,
            )
            return {"systemMessage": msg}

        idx = scs_index.load_project_index(proj, root=root)
        lat_ms = (time.perf_counter() - t0) * 1000.0
        extra_graphs = f" | Graphs: {graph_bundle['boot_summary']}" if graph_bundle and graph_bundle["boot_summary"] else ""
        ver_suffix = f" | ver={ver_tag} | {mode_tag}" if ver_tag else ""
        msg = (
            f"[SEMANTICA-COMMON-SENSE | {proj}{ver_suffix}] "
            f"SEALED={idx.sealed_total} PROV={idx.provisional_total} "
            f"W5={idx.w5_total} MECH={len(idx.mechanical_invariants)}{extra_graphs} | "
            f"ARMED ({lat_ms:.1f}ms)."
        )[:380]
        scs_store.log_hook_event(
            session_id=session_id,
            project=proj,
            hook_id="H1_SESSION_BOOT",
            verdict="allow",
            token="SCS_BOOT_OK",
            latency_ms=lat_ms,
            detail={
                "sealed": idx.sealed_total,
                "provisional": idx.provisional_total,
                "w5": idx.w5_total,
                "mech": len(idx.mechanical_invariants),
                "rebuilt": idx.rebuilt,
                "version_id": ver_tag,
                "mode": mode_tag,
                "graphs": graph_bundle["boot_summary"] if graph_bundle else "",
            },
            db_path=db_path,
        )
        return {"systemMessage": msg}
    except scs_index.ScsStoreCorruptError as exc:
        lat_ms = (time.perf_counter() - t0) * 1000.0
        scs_store.log_hook_event(
            session_id=session_id,
            project="",
            hook_id="H1_SESSION_BOOT",
            verdict="error",
            token=exc.token,
            latency_ms=lat_ms,
            detail={"error": exc.detail, "path": exc.path},
            db_path=db_path,
        )
        msg = (
            f"[{exc.token}] Brain-4 store corrupt/unreadable at {exc.path or 'CONTEXT_GRAPHS'}: "
            f"{exc.detail[:180]}"
        )[:380]
        return {"systemMessage": msg}

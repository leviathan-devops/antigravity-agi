#!/usr/bin/env python3
"""First-class Threads Manager MCP server for Google Antigravity (Post-2026-11-25 Cutover).

Routes ALL writes exclusively to the Antigravity-native SQLite WAL store
(`~/.antigravity-agi/data/threads/store.sqlite`) and disk mirror
(`~/.antigravity-agi/data/threads-mirror/antigravity/`).

Historical Aether threads (`~/.omp/threads/store.sqlite` -> `THREADS/{omp,mimocode}/`)
are strictly READ-ONLY historical context. Any write attempting to mutate an Aether-only
slug is mechanically refused with `AETHER_HISTORICAL_FREEZE_REFUSED`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import antigravity_threads as agy_th

mcp = FastMCP(
    "threads-manager",
    instructions=(
        "Universal Threads Manager (19 tools, Post-2026-11-25 Cutover). "
        "Writes EXCLUSIVELY to ~/.antigravity-agi/data/threads/store.sqlite "
        "(mirrored to ~/.antigravity-agi/data/threads-mirror/antigravity/); historical Aether is READ-ONLY. "
        "Set THREADS_HARNESS_TAG=<ACRONYM> (AGY, ZCode, OMP, ExternalModel) so every write stamps (<ACRONYM>) "
        "at the top, and set THREADS_SYNC_TDAI=0 on non-AGY harnesses. "
        "Threads writes are strictly user-gated (zero autonomous writes). "
        "Use threads_get_durable_facts(session, keywords, window=1, around_entry=0) autonomously anytime. "
        "Use threads_persist_durable_facts(session, facts, title?, tags?) ONLY when operator-authorized."
    ),
)


@mcp.tool()
def threads_status() -> str:
    """Return active Antigravity Threads store status and read-only historical Aether counts."""
    return agy_th.cmd_status()


@mcp.tool()
def threads_list(workspace: str = "", include_closed: bool = True) -> str:
    """List threads across active 'antigravity' (writable) and historical 'aether'/'omp'/'mimocode' (read-only)."""
    return agy_th.cmd_list(workspace=workspace, include_closed=include_closed)


@mcp.tool()
def threads_read(slug: str, max_chars: int = 24000, tail_only: bool = False) -> str:
    """Read a thread (Antigravity primary first; falls back to read-only historical Aether)."""
    return agy_th.cmd_read(slug=slug, max_chars=max_chars, tail_only=tail_only)


@mcp.tool()
def threads_discover(query: str, workspace: str = "") -> str:
    """Search active Antigravity and read-only historical Aether threads for a keyword or phrase."""
    return agy_th.cmd_discover(query=query, workspace=workspace)


@mcp.tool()
def threads_open(slug: str, kind: str = "log", purpose: str = "") -> str:
    """Open a new writable Antigravity-native thread under THREADS/antigravity/ (never writes to Aether)."""
    return agy_th.cmd_open(slug=slug, kind=kind, purpose=purpose)


@mcp.tool()
def threads_append(slug: str, title: str, tags: str, body: str) -> str:
    """Append a dated entry to an open Antigravity thread (refuses historical Aether-only slugs)."""
    return agy_th.cmd_append(slug=slug, title=title, tags=tags, body=body)


@mcp.tool()
def threads_micro_list(slug: str) -> str:
    """List all micro-threads inside a thread (Antigravity first, then historical Aether RO)."""
    return agy_th.cmd_micro_list(slug=slug)


@mcp.tool()
def threads_micro_toc(slug: str) -> str:
    """Return the micro-thread ToC of a thread."""
    return agy_th.cmd_micro_list(slug=slug)


@mcp.tool()
def threads_micro_read(slug: str, name: str) -> str:
    """Read a specific micro-thread (`micro/<name>`) inside a thread."""
    return agy_th.cmd_micro_read(slug=slug, name=name)


@mcp.tool()
def threads_micro_append(slug: str, name: str, title: str, tags: str, body: str) -> str:
    """Append a dated entry to a micro-thread inside an Antigravity thread (refuses historical Aether-only slugs)."""
    return agy_th.cmd_micro_append(slug=slug, name=name, title=title, tags=tags, body=body)


@mcp.tool()
def threads_persist_durable_facts(
    session: str,
    facts: str,
    title: str = "",
    tags: str = "",
    slug: str = "antigravity-journal",
    conv_id: str = "",
    step_idx: int = -1,
) -> str:
    """Create or update `micro/durable-facts-<session>` with the delta since the last persisted durable fact, and mirror one-way into TencentDB L0->L1 atomic facts + FTS5 KB catalog (user-gated)."""
    return agy_th.cmd_persist_durable_facts(
        session=session,
        facts=facts,
        title=title,
        tags=tags,
        slug=slug,
        conv_id=conv_id,
        step_idx=step_idx,
        sync_tdai=agy_th.SYNC_TDAI_DEFAULT,
    )


@mcp.tool()
def threads_get_durable_facts(
    session: str = "",
    keywords: str = "",
    slug: str = "antigravity-journal",
    window: int = 1,
    around_entry: int = 0,
    top_k: int = 4,
    max_chars: int = 9000,
) -> str:
    """Hybrid semantic (nomic-embed :18082) + keyword search and chronological section navigator over `micro/durable-facts-<session>` (or all sessions if session is empty/'all'). Synchronously absorbs un-mirrored Threads entries one-way into TencentDB and co-recalls linked L1 atomic facts."""
    return agy_th.cmd_get_durable_facts(
        session=session,
        keywords=keywords,
        slug=slug,
        window=window,
        around_entry=around_entry,
        top_k=top_k,
        max_chars=max_chars,
        absorb_tdai=agy_th.SYNC_TDAI_DEFAULT,
    )


@mcp.tool()
def threads_pinned(include_bodies: bool = False) -> str:
    """List pinned Antigravity threads (max 3)."""
    return agy_th.cmd_pinned(include_bodies=include_bodies)


@mcp.tool()
def threads_pin(slug: str) -> str:
    """Pin an Antigravity thread (max 3)."""
    return agy_th.cmd_pin(slug=slug)


@mcp.tool()
def threads_unpin(slug: str) -> str:
    """Unpin an Antigravity thread."""
    return agy_th.cmd_unpin(slug=slug)


@mcp.tool()
def threads_obj(
    action: str,
    slug: str,
    kind: str = "",
    key: str = "",
    status: str = "open",
    data_json: str = "",
) -> str:
    """Manage structured per-thread objects in Antigravity store (list/get fallback to historical Aether RO)."""
    return agy_th.cmd_obj(action=action, slug=slug, kind=kind, key=key, status=status, data_json=data_json)


@mcp.tool()
def threads_close(slug: str) -> str:
    """Close an Antigravity thread (refuses historical Aether-only slugs)."""
    return agy_th.cmd_close(slug=slug)


@mcp.tool()
def threads_merge(dest: str, sources_csv: str, kind: str = "master") -> str:
    """Merge one or more Antigravity threads into an Antigravity destination thread."""
    srcs = [agy_th.norm_slug(x) for x in sources_csv.split(",") if x.strip()]
    dst = agy_th.norm_slug(dest)
    if not dst or not srcs:
        return "THREADS_BAD_ARGS: dest and sources_csv are required"
    results = []
    for src in srcs:
        content = agy_th.cmd_read(src, max_chars=24000)
        if content.startswith("THREADS_NOT_FOUND"):
            results.append(content)
            continue
        results.append(agy_th.cmd_append(dst, f"Merged from {src}", "merge,antigravity", content[:6000]))
        # Close only if it exists in Antigravity store (never touch historical Aether)
        con = agy_th.init_agy_db()
        try:
            if con.execute("SELECT 1 FROM threads WHERE slug=?", (src,)).fetchone():
                results.append(agy_th.cmd_close(src))
        finally:
            con.close()
    return "\n".join(results)


@mcp.tool()
def threads_sync_and_mirror(rebuild_mirror: bool = False) -> str:
    """Rebuild the Antigravity disk mirror under ~/.antigravity-agi/data/threads-mirror/antigravity/ (never mutates Aether)."""
    con = agy_th.init_agy_db()
    try:
        manifest = agy_th.rebuild_mirror(con)
        return json.dumps({"ok": True, "rebuilt_mirror": True, "manifest": manifest}, indent=2)
    finally:
        con.close()


if __name__ == "__main__":
    mcp.run(transport="stdio")

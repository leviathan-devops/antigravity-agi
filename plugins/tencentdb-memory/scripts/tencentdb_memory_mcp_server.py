#!/usr/bin/env python3
"""Antigravity TencentDB Agent Memory MCP server (isolated antigravity-swe profile).

Provides cross-session domain-aware recall, symbolic CanvasGraph checkpointing, parallel-session
workspace pulse, hot-context offload retrieval (`/v2/offload/query-mmd` + L0), unified LLM-Wiki
knowledge search (FTS5 + MemoryKnowledge :8421 + MemoryCore :8420), and RSI skill/fact lifecycle.
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402
from tencentdb_client import (  # noqa: E402
    TdaiMemoryError,
    csa_list,
    csa_lookup,
    csa_upsert,
    git_context,
    health,
    kb_card_upsert,
    kb_catalog,
    kb_lookup,
    knowledge_search,
    knowledge_upsert,
    latest_l0_records,
    offload_get,
    recall,
    redact,
    skill_publish,
    store_checkpoint,
    store_fact,
    store_offload,
)
from tencentdb_output_hooks import (  # noqa: E402
    prune_atomic_facts,
    publish_verified_skill,
)

mcp = FastMCP(
    "tdai-memory",
    instructions=(
        "Persistent workspace-wide memory, hybrid precision Knowledge Base (FTS5 catalog + TencentDB L0/L1/L2/L3 + "
        "MemoryKnowledge :8421), hot-context offload retrieval, cross-session awareness, and RSI layer for Google "
        "Antigravity (isolated antigravity-swe profile). Call tdai_kb_lookup FIRST whenever internal projects, "
        "compilers, bibles, or domain jargon are mentioned. Call tdai_recall and tdai_workspace_pulse before cold "
        "exploration or editing shared files. Call tdai_checkpoint before compaction or at milestones, and "
        "tdai_kb_card_upsert / tdai_skill_publish / tdai_knowledge_upsert when distilling reusable architecture or fixes."
    ),
)


def _format_recall(data: dict) -> str:
    lines: list[str] = []
    if data.get("l3"):
        content = (data["l3"][0] or {}).get("content")
        if content:
            lines.append("[L3 workspace persona]")
            lines.append(redact(str(content))[:1500])
    if data.get("l1"):
        lines.append("[L1 atomic facts]")
        for item in data["l1"]:
            dom = f" ({item['domain_slug']})" if item.get("domain_slug") else ""
            text = item.get("content") or item.get("text") or json.dumps(item, ensure_ascii=False)
            lines.append(f"-{dom} {redact(str(text))[:1000]}")
    if data.get("l2"):
        lines.append("[L2 scenario blocks]")
        for item in data["l2"]:
            lines.append(f"- {redact(json.dumps(item, ensure_ascii=False))[:1000]}")
    if data.get("l0"):
        lines.append("[L0 records & checkpoints]")
        for item in data["l0"]:
            mid = item.get("id", "")
            dom = f" | {item['domain_slug']}" if item.get("domain_slug") else ""
            text = redact(str(item.get("content", "")))[:1200]
            lines.append(f"- [{mid}{dom}] {text}")
    if data.get("errors"):
        lines.append("[errors]")
        lines.extend(f"- {e}" for e in data["errors"])
    return "\n".join(lines) if lines else "(no memory hits in antigravity-swe profile)"


@mcp.tool()
def tdai_recall(query: str, limit: int = 8, layers: str = "l0,l1,l2,l3", domain: str = "", scope: str = "team", session_id: str = "") -> str:
    """Semantic recall across Antigravity team agents (scope='team') or strictly this session (scope='session') on L0/L1/L2/L3."""
    try:
        layer_list = [x.strip() for x in layers.split(",") if x.strip()]
        return _format_recall(recall(query, limit=limit, layers=layer_list, domain=domain, scope=scope, session_id=session_id))
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_workspace_pulse(limit: int = 8, workspace: str = "") -> str:
    """Cross-session awareness: return recent Antigravity session pulses, active worktrees/branches, and latest checkpoints."""
    try:
        pulses = {"l0": latest_l0_records("[AGY-PULSE]", limit=limit, workspace=workspace)}
        checkpoints = {"l0": latest_l0_records("[AGY-CHECKPOINT]", limit=min(limit, 5), workspace=workspace)}
        parts = ["=== RECENT CROSS-SESSION PULSES ===", _format_recall(pulses)]
        parts.append("\n=== LATEST SYMBOLIC CHECKPOINTS ===")
        parts.append(_format_recall(checkpoints))
        return "\n".join(parts)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_store_fact(
    text: str,
    title: str = "",
    tags: str = "",
    branch: str = "",
    workspace: str = "",
    session_id: str = "",
) -> str:
    """Persist a durable fact, bug root cause, architectural decision, or verified contract into Antigravity memory."""
    try:
        ctx = git_context()
        res = store_fact(
            text=text,
            title=title,
            tags=tags,
            branch=branch or ctx["branch"],
            workspace=workspace or ctx["workspace"],
            session_id=session_id,
        )
        return json.dumps(res, ensure_ascii=False)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_checkpoint(
    objective: str,
    canvas_graph: str = "",
    state: str = "",
    decisions: str = "",
    modified_files: str = "",
    open_bugs: str = "",
    branch: str = "",
    workspace: str = "",
    session_id: str = "",
) -> str:
    """Persist a structured symbolic task checkpoint + optional Mermaid/CanvasGraph state for compaction & cross-session continuity."""
    try:
        ctx = git_context()
        mod = modified_files.strip() or ", ".join(ctx["modified"])
        res = store_checkpoint(
            objective=objective,
            canvas_graph=canvas_graph,
            state=state,
            decisions=decisions,
            modified_files=mod,
            open_bugs=open_bugs,
            branch=branch or ctx["branch"],
            workspace=workspace or ctx["workspace"],
            session_id=session_id,
        )
        return json.dumps(res, ensure_ascii=False)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_offload_store(tool_name: str, raw_output: str, conversation_id: str = "") -> str:
    """Manually offload a verbose build/test/trace output to TencentDB L0 and return a compact symbolic ref ID."""
    try:
        ref_id = f"offload-{uuid.uuid4().hex[:10]}"
        res = store_offload(ref_id=ref_id, tool_name=tool_name, raw_output=raw_output, conversation_id=conversation_id)
        return json.dumps({"ref_id": ref_id, "stored": res}, ensure_ascii=False)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_offload_get(ref_id_or_query: str, limit: int = 4, session_id: str = "") -> str:
    """Retrieve an offloaded hot-context artifact via `/v2/offload/query-mmd` and L0 `[AGY-OFFLOAD]` search."""
    try:
        res = offload_get(ref_id_or_query, session_id=session_id, limit=limit)
        lines: list[str] = []
        if res.get("mmd"):
            lines.append("[MMD offloaded tool outputs]")
            for item in res["mmd"]:
                lines.append(f"- {redact(json.dumps(item, ensure_ascii=False))[:1400]}")
        if res.get("l0"):
            lines.append(_format_recall({"l0": res["l0"]}))
        if res.get("errors"):
            lines.append("[errors]")
            lines.extend(f"- {e}" for e in res["errors"])
        return "\n".join(lines) if lines else "(no offloaded outputs matched)"
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_knowledge_upsert(title: str, content: str, tags: str = "") -> str:
    """Write or update an LLM-Wiki / structured architecture knowledge entry in TencentDB + FTS5 catalog."""
    try:
        return json.dumps(knowledge_upsert(title=title, content=content, tags=tags), ensure_ascii=False)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_knowledge_search(query: str, limit: int = 6) -> str:
    """Search distilled LLM-Wiki knowledge across local FTS5 KB cards, live MemoryKnowledge (:8421), and MemoryCore (:8420)."""
    try:
        res = knowledge_search(query=query, limit=limit)
        lines: list[str] = []
        if res.get("catalog_hits"):
            lines.append("=== STRUCTURED WIKI / KB CARDS (FTS5) ===")
            for h in res["catalog_hits"]:
                lines.append(
                    f"- [{h['card_id']}] ({h['project']} / {h['category']}) {h['title']}\n"
                    f"  summary: {h['summary']}\n"
                    f"  details: {h['details'][:800]}"
                )
        if res.get("memory_knowledge_hits"):
            lines.append("\n=== LIVE MEMORYKNOWLEDGE (:8421) WIKI HITS ===")
            for hit in res["memory_knowledge_hits"]:
                wname = hit.get("wiki_name") or hit.get("wiki_id") or "wiki"
                lines.append(f"- [{wname}] {redact(json.dumps(hit, ensure_ascii=False))[:800]}")
        lines.append("\n=== TENCENTDB HYBRID RECALL (L0/L1/L2) ===")
        lines.append(_format_recall(res["tencentdb_hits"]))
        if res.get("memory_knowledge_errors"):
            lines.append("\n[knowledge_warnings]")
            lines.extend(f"- {e}" for e in res["memory_knowledge_errors"])
        return "\n".join(lines)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_skill_publish(name: str, description: str, content: str, tags: str = "", domain: str = "") -> str:
    """RSI loop: publish a distilled reusable skill or macro-pattern into TencentDB skill memory."""
    try:
        if domain.strip():
            return json.dumps(
                publish_verified_skill(
                    domain_slug=domain.strip(),
                    name=name,
                    description=description,
                    content=content,
                ),
                ensure_ascii=False,
            )
        return json.dumps(
            skill_publish(name=name, description=description, content=content, tags=tags),
            ensure_ascii=False,
        )
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_prune_facts(domain: str, fact_ids: str) -> str:
    """Prune superseded L1 atomic fact IDs (comma-separated) from a TencentDB domain agent."""
    try:
        ids = [x.strip() for x in fact_ids.split(",") if x.strip()]
        return json.dumps(prune_atomic_facts(domain_slug=domain.strip(), fact_ids=ids), ensure_ascii=False)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_kb_card_upsert(
    card_id: str,
    project: str,
    category: str,
    title: str,
    keywords: str,
    summary: str,
    details: str,
    paths: str = "",
) -> str:
    """Upsert a structured, taxonomy-tagged Knowledge Card into BOTH TencentDB (semantic vector + L1/L2/L3 distillation) and the exact-term FTS5 KB catalog."""
    try:
        return json.dumps(
            kb_card_upsert(
                card_id=card_id,
                project=project,
                category=category,
                title=title,
                keywords=keywords,
                summary=summary,
                details=details,
                paths=paths,
            ),
            ensure_ascii=False,
        )
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_kb_lookup(query: str, project: str = "", category: str = "", limit: int = 10) -> str:
    """Precision hybrid Knowledge Base lookup: decomposes multi-term/acronym queries across the FTS5 KB catalog + TencentDB semantic L0/L1/L2 vectors and returns ranked, file-anchored cards."""
    try:
        res = kb_lookup(query=query, project=project, category=category, limit=limit)
        lines: list[str] = [f"TERMS: {', '.join(res['terms_extracted'])}"]
        if res["catalog_hits"]:
            lines.append("\n=== STRUCTURED KB CARDS (EXACT + BM25) ===")
            for h in res["catalog_hits"]:
                lines.append(
                    f"- [{h['card_id']}] ({h['project']} / {h['category']}) {h['title']}\n"
                    f"  matched: {', '.join(h['matched_terms'])}\n"
                    f"  keywords: {h['keywords']}\n"
                    f"  paths: {h['paths']}\n"
                    f"  summary: {h['summary']}\n"
                    f"  details: {h['details']}"
                )
        lines.append("\n=== TENCENTDB SEMANTIC RECALL (L0/L1/L2) ===")
        lines.append(_format_recall(res["tencentdb_hits"]))
        return "\n".join(lines)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_kb_catalog(project: str = "") -> str:
    """Inspect ingested Knowledge Base coverage: total cards, per-project category counts, and sample card IDs."""
    try:
        return json.dumps(kb_catalog(project=project), ensure_ascii=False, indent=2)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_csa_upsert(
    csa_id: str,
    name: str,
    domain: str,
    when_to_use: str,
    architecture_shape: str,
    components_and_contracts: str,
    adaptation_checklist: str,
    boilerplate_paths: str,
    au_canon_refs: str = "",
    keywords: str = "",
) -> str:
    """Upsert a First-Class Canonical Software Architecture (CSA) — plug-and-play evolved software architecture templates stored in TencentDB + FTS5."""
    try:
        return json.dumps(
            csa_upsert(
                csa_id=csa_id,
                name=name,
                domain=domain,
                when_to_use=when_to_use,
                architecture_shape=architecture_shape,
                components_and_contracts=components_and_contracts,
                adaptation_checklist=adaptation_checklist,
                boilerplate_paths=boilerplate_paths,
                au_canon_refs=au_canon_refs,
                keywords=keywords,
            ),
            ensure_ascii=False,
        )
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_csa_lookup(query: str, domain: str = "", limit: int = 8) -> str:
    """Lookup First-Class Canonical Software Architectures (CSA) returning exact boilerplate paths, contracts, adaptation checklists, and Ars Umbris canon refs."""
    try:
        res = csa_lookup(query=query, domain=domain, limit=limit)
        lines: list[str] = [f"TERMS: {', '.join(res['terms_extracted'])}"]
        if res["csa_hits"]:
            lines.append("\n=== CANONICAL SOFTWARE ARCHITECTURES (CSA) ===")
            for h in res["csa_hits"]:
                lines.append(
                    f"- [{h['csa_id']}] {h['name']} ({h['domain']})\n"
                    f"  when_to_use: {h['when_to_use']}\n"
                    f"  shape: {h['architecture_shape']}\n"
                    f"  boilerplate_paths: {h['boilerplate_paths']}\n"
                    f"  au_canon_refs: {h['au_canon_refs']}\n"
                    f"  contracts: {h['components_and_contracts']}\n"
                    f"  checklist: {h['adaptation_checklist']}"
                )
        lines.append("\n=== TENCENTDB SEMANTIC CSA RECALL ===")
        lines.append(_format_recall(res["tencentdb_hits"]))
        return "\n".join(lines)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_csa_list(domain: str = "") -> str:
    """List all registered First-Class Canonical Software Architectures (CSA) in TencentDB."""
    try:
        return json.dumps(csa_list(domain=domain), ensure_ascii=False, indent=2)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


@mcp.tool()
def tdai_health() -> str:
    """Inspect TencentDB Memory Core health, live 768d embedding bridge, Knowledge/Hub status, and Antigravity profile IDs."""
    try:
        return json.dumps(health(), ensure_ascii=False, indent=2)
    except TdaiMemoryError as exc:
        return f"TDAI_ERROR: {exc}"


if __name__ == "__main__":
    mcp.run(transport="stdio")

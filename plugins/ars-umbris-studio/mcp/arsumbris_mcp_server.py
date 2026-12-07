#!/usr/bin/env python3
"""Unified Ars Umbris (au-engine) Multi-Graph MCP Server for Google Antigravity.

Serves as the read-only Dense Canonical Subconscious ("University Knowledge / Neural Synapses"):
- Strict per-graph sandboxing (zero spillover between isolated domains like JESL vs ASS)
- Direct Rust au-engine Unix-socket wire protocol (4-byte BE len + JSON) with on-demand daemon start
- Operator-gated Pendulum-Swing Proposal Mailbox capped mechanically at 5 proposals/day ecosystem-wide
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parent))
import au_kg_gate  # noqa: E402

KG_ROOT = Path(os.environ.get("AGY_KNOWLEDGE_GRAPHS_ROOT", str(Path.home() / ".antigravity-agi/data/knowledge-graphs"))).expanduser()
AU_BIN = Path(os.environ.get("AU_BIN", str(Path.home() / ".local/bin/au"))).expanduser()
AU_RUN_DIR = Path.home() / ".arsumbris" / "au-engine" / "run"
MAILBOX_ROOT = Path(os.environ.get("AGY_AU_MAILBOX", os.path.expanduser("~/.antigravity-agi/data/au-mailbox")))
DAILY_PROPOSAL_CAP = 5


def _load_extra_graphs() -> dict[str, Path]:
    cfg_p = Path(os.environ.get("AGY_AU_EXTRA_GRAPHS_JSON", str(Path.home() / ".antigravity-agi/arsumbris_graphs.json"))).expanduser()
    if not cfg_p.is_file():
        return {}
    try:
        raw = json.loads(cfg_p.read_text(encoding="utf-8"))
        return {str(k): Path(str(v)).expanduser() for k, v in raw.items() if isinstance(v, str)}
    except Exception:
        return {}


EXTRA_IN_PROJECT_GRAPHS: dict[str, Path] = _load_extra_graphs()

SECRET_PATTERNS = [
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{16,}", re.I),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"\b(api[_-]?key|token|password|secret)\s*[:=]\s*['\"]?[A-Za-z0-9._\-]{12,}", re.I),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]

SKIP_DIRS = {".git", "node_modules", ".omp", ".arsumbris", "Checkpoints", "dist", "build", "__pycache__"}
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")

mcp = FastMCP(
    "arsumbris",
    instructions=(
        "Dense Canonical Subconscious (Ars Umbris / au-engine typed knowledge graphs). "
        "Each graph is a strictly isolated domain (e.g., JESL, ASS, AetherMachine, AetherCircuit, MPSE, GoalCards, Bend, example_app_VISION_M1). "
        "Always query inside the specific target graph via au_search / au_read_card / au_neighbors to prevent spillover. "
        "Graphs are READ-ONLY by default: never mutate canon graphs during routine work. For genuinely pendulum-swing macro insights "
        "or newly formalized canonical architectures, submit a user-gated engineering proposal via au_propose_append (capped at 5/day)."
    ),
)


def _fnv1a64(text: str) -> str:
    h = 0xCBF29CE484222325
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def _resolve_au_root(folder: Path) -> Path | None:
    if (folder / ".arsumbris" / "repo.yaml").exists():
        return folder
    if (folder / "graph" / ".arsumbris" / "repo.yaml").exists():
        return folder / "graph"
    if (folder / ".arsumbris").is_dir():
        return folder
    return None


def _discover_graphs() -> dict[str, dict[str, Any]]:
    graphs: dict[str, dict[str, Any]] = {}
    if KG_ROOT.is_dir():
        for child in sorted(KG_ROOT.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            au_root = _resolve_au_root(child)
            if au_root is not None:
                graphs[child.name] = {
                    "name": child.name,
                    "scope": "self-contained",
                    "root": str(child),
                    "au_root": str(au_root),
                }
    for name, path in EXTRA_IN_PROJECT_GRAPHS.items():
        if path.is_dir():
            au_root = _resolve_au_root(path) or path
            graphs[name] = {
                "name": name,
                "scope": "in-project",
                "root": str(path),
                "au_root": str(au_root),
            }
    return graphs


def _resolve_graph(name: str) -> dict[str, Any]:
    graphs = _discover_graphs()
    if name in graphs:
        return graphs[name]
    low = re.sub(r"[\s_-]+", "_", name.strip().lower())
    for k, v in graphs.items():
        if re.sub(r"[\s_-]+", "_", k.lower()) == low:
            return v
    for k, v in graphs.items():
        if low in k.lower():
            return v
    avail = ", ".join(sorted(graphs.keys()))
    raise ValueError(f"AU_GRAPH_NOT_FOUND: '{name}'. Available isolated graphs: {avail}")


def _socket_path(au_root: str) -> Path:
    real = os.path.realpath(au_root)
    return AU_RUN_DIR / f"{_fnv1a64(real)}.sock"


def _socket_rpc(sock_path: Path, payload: dict[str, Any], timeout: float = 5.0) -> dict[str, Any]:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(sock_path))
        b = json.dumps(payload).encode("utf-8")
        s.sendall(struct.pack(">I", len(b)) + b)
        hdr = b""
        while len(hdr) < 4:
            chunk = s.recv(4 - len(hdr))
            if not chunk:
                raise RuntimeError("EOF reading au-engine response header")
            hdr += chunk
        length = struct.unpack(">I", hdr)[0]
        body = b""
        while len(body) < length:
            chunk = s.recv(min(65536, length - len(body)))
            if not chunk:
                raise RuntimeError("EOF reading au-engine response body")
            body += chunk
        return json.loads(body.decode("utf-8"))
    finally:
        s.close()


def _au_query(au_root: str, payload: dict[str, Any], auto_start: bool = True) -> dict[str, Any]:
    sock = _socket_path(au_root)
    try:
        return _socket_rpc(sock, payload)
    except Exception:
        if not auto_start or not AU_BIN.exists():
            raise
    # Start au daemon detached for this graph root and wait briefly for ready
    subprocess.Popen(
        [str(AU_BIN), "daemon", "start", au_root],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.time() + 6.0
    last_err: Exception | None = None
    while time.time() < deadline:
        time.sleep(0.25)
        try:
            res = _socket_rpc(sock, {"read": "lifecycle"}, timeout=2.0)
            if res.get("ready") or res.get("type") == "response":
                return _socket_rpc(sock, payload, timeout=5.0)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"au-engine daemon failed to become ready for {au_root}: {last_err}")


def _iter_md_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            if fn.endswith(".md"):
                out.append(Path(dirpath) / fn)
    return out


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    fm_raw = text[4:end]
    body = text[end + 4 :].lstrip("\n")
    fm: dict[str, str] = {}
    for line in fm_raw.splitlines():
        if ":" in line and not line.startswith(" ") and not line.startswith("-"):
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"').strip("'")
    return fm, body


def _extract_terms(query: str) -> list[str]:
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "into", "about", "what", "how",
        "where", "when", "does", "have", "are", "was", "were", "can", "could", "would", "should",
    }
    toks = re.findall(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,}", query)
    out: list[str] = []
    seen: set[str] = set()
    for t in toks:
        low = t.lower()
        if low in stop or low in seen or len(low) < 2:
            continue
        seen.add(low)
        out.append(low)
    return out[:20]


def _count_graph_files(root: Path) -> dict[str, int]:
    md_files = _iter_md_files(root)
    type_dir = root / "type"
    types_count = len(list(type_dir.glob("*.type.yaml"))) if type_dir.is_dir() else 0
    src_dir = root / "sources"
    sources_count = len(list(src_dir.glob("*.md"))) if src_dir.is_dir() else 0
    return {"md_files": len(md_files), "type_defs": types_count, "source_hubs": sources_count}


@mcp.tool()
def au_list_graphs() -> str:
    """List all isolated Ars Umbris canonical knowledge graphs, their domain scope, card/type counts, and live au-engine daemon status."""
    graphs = _discover_graphs()
    rows: list[dict[str, Any]] = []
    for name, g in graphs.items():
        au_root = Path(g["au_root"])
        sock = _socket_path(g["au_root"])
        daemon_live = False
        nodes = None
        edges = None
        own_diag = None
        try:
            ov = _socket_rpc(sock, {"read": "overview"}, timeout=1.0)
            res = ov.get("result", {}).get("overview", {})
            gs = res.get("graph_shape", {})
            nodes = gs.get("nodes") or gs.get("node_count")
            edges = gs.get("edges") or gs.get("edge_count")
            dc = _socket_rpc(sock, {"read": "diagnostic_counts", "scope": "own"}, timeout=1.0)
            own_diag = dc.get("result", {}).get("diagnostic_counts", {}).get("total")
            daemon_live = True
        except Exception:
            daemon_live = False
        counts = _count_graph_files(au_root)
        readme_tldr = ""
        readme = au_root / "README.md"
        if readme.exists():
            fm, _ = _parse_frontmatter(readme.read_text(errors="ignore")[:2000])
            readme_tldr = fm.get("tldr", "")
        rows.append(
            {
                "graph": name,
                "scope": g["scope"],
                "au_root": g["au_root"],
                "daemon_live": daemon_live,
                "md_files": counts["md_files"],
                "type_defs": counts["type_defs"],
                "source_hubs": counts["source_hubs"],
                "nodes": nodes,
                "edges": edges,
                "own_diagnostics": own_diag,
                "tldr": readme_tldr[:200],
            }
        )
    return json.dumps({"total_graphs": len(rows), "graphs": rows}, ensure_ascii=False, indent=2)


@mcp.tool()
def au_overview(graph: str) -> str:
    """Inspect ONE isolated Ars Umbris graph: README TLDR, type schema names, node/edge shape, and scope:own diagnostics."""
    try:
        g = _resolve_graph(graph)
    except ValueError as exc:
        return str(exc)
    au_root = Path(g["au_root"])
    type_dir = au_root / "type"
    type_names = sorted(p.name.replace(".type.yaml", "") for p in type_dir.glob("*.type.yaml")) if type_dir.is_dir() else []
    readme = au_root / "README.md"
    readme_text = readme.read_text(errors="ignore")[:2500] if readme.exists() else ""
    out: dict[str, Any] = {
        "graph": g["name"],
        "au_root": g["au_root"],
        "file_counts": _count_graph_files(au_root),
        "own_types": type_names,
        "readme_excerpt": readme_text,
    }
    try:
        ov = _au_query(g["au_root"], {"read": "overview"}, auto_start=True)
        dc = _au_query(g["au_root"], {"read": "diagnostic_counts", "scope": "own"}, auto_start=False)
        tc = _au_query(g["au_root"], {"read": "type_counts"}, auto_start=False)
        out["au_engine"] = {
            "ready": ov.get("ready"),
            "overview": ov.get("result", {}).get("overview"),
            "own_diagnostics": dc.get("result", {}).get("diagnostic_counts"),
            "type_counts": tc.get("result", {}).get("type_counts"),
        }
    except Exception as exc:
        out["au_engine_warning"] = str(exc)
    return json.dumps(out, ensure_ascii=False, indent=2)


@mcp.tool()
def au_search(query: str, graph: str = "", limit: int = 10) -> str:
    """Search dense canonical cards inside ONE isolated graph (graph='JESL' — zero spillover) or locate matching cards across graphs when graph=''."""
    terms = _extract_terms(query)
    if not terms:
        return "AU_ERROR: empty query"
    n = max(1, min(int(limit), 25))
    try:
        targets = [_resolve_graph(graph)] if graph.strip() else list(_discover_graphs().values())
    except ValueError as exc:
        return str(exc)

    scored: list[tuple[float, dict[str, Any]]] = []
    for g in targets:
        au_root = Path(g["au_root"])
        for path in _iter_md_files(au_root):
            try:
                raw = path.read_text(errors="ignore")
            except Exception:
                continue
            fm, body = _parse_frontmatter(raw)
            rel = str(path.relative_to(au_root))
            stem = path.stem.lower()
            meta_blob = " ".join(
                [stem, fm.get("id", ""), fm.get("name", ""), fm.get("title", ""), fm.get("type", ""), fm.get("tldr", "")]
            ).lower()
            body_low = body[:8000].lower()
            score = 0.0
            matched: list[str] = []
            for t in terms:
                hit = False
                if t in stem:
                    score += 6.0
                    hit = True
                if t in meta_blob:
                    score += 4.0
                    hit = True
                c = body_low.count(t)
                if c > 0:
                    score += min(3.0, 0.6 * c)
                    hit = True
                if hit:
                    matched.append(t)
            if score <= 0:
                continue
            # Boost cards matching multiple distinct query terms
            score *= 1.0 + 0.35 * (len(matched) - 1)
            links = sorted(set(WIKILINK_RE.findall(body)))[:12]
            scored.append(
                (
                    score,
                    {
                        "graph": g["name"],
                        "rel_path": rel,
                        "abs_path": str(path),
                        "type": fm.get("type", ""),
                        "id": fm.get("id", ""),
                        "title": fm.get("title") or fm.get("name") or path.stem,
                        "tldr": (fm.get("tldr") or fm.get("statement") or body.splitlines()[0] if body.splitlines() else "")[:240],
                        "matched_terms": matched,
                        "score": round(score, 2),
                        "wikilinks": links,
                    },
                )
            )
    scored.sort(key=lambda x: x[0], reverse=True)
    hits = [item for _, item in scored[:n]]
    return json.dumps(
        {"query": query, "graph_scope": graph or "ALL_ISOLATED_TAGGED", "terms": terms, "hits": hits},
        ensure_ascii=False,
        indent=2,
    )


def _find_card_path(au_root: Path, card: str) -> Path | None:
    c = card.strip().lstrip("/")
    direct = au_root / c
    if direct.is_file():
        return direct
    if not c.endswith(".md") and (au_root / f"{c}.md").is_file():
        return au_root / f"{c}.md"
    low = c.lower().removesuffix(".md")
    for p in _iter_md_files(au_root):
        if p.stem.lower() == low or str(p.relative_to(au_root)).lower() == c.lower():
            return p
    return None


@mcp.tool()
def au_read_card(graph: str, card: str) -> str:
    """Read a typed canonical card from ONE isolated Ars Umbris graph, including frontmatter, body, file path, and resolved incoming/outgoing edges."""
    try:
        g = _resolve_graph(graph)
    except ValueError as exc:
        return str(exc)
    au_root = Path(g["au_root"])
    p = _find_card_path(au_root, card)
    if p is None:
        return f"AU_CARD_NOT_FOUND: '{card}' in graph '{g['name']}'"
    rel = str(p.relative_to(au_root))
    raw = p.read_text(errors="ignore")
    fm, body = _parse_frontmatter(raw)
    out: dict[str, Any] = {
        "graph": g["name"],
        "rel_path": rel,
        "abs_path": str(p),
        "frontmatter": fm,
        "body": body[:12000],
        "wikilinks_raw": sorted(set(WIKILINK_RE.findall(body))),
    }
    try:
        r_out = _au_query(g["au_root"], {"read": "references_out", "path": rel}, auto_start=True)
        r_in = _au_query(g["au_root"], {"read": "references_in", "path": rel}, auto_start=False)
        out["references_out"] = r_out.get("result")
        out["references_in"] = r_in.get("result")
    except Exception as exc:
        out["au_engine_warning"] = str(exc)
    return json.dumps(out, ensure_ascii=False, indent=2)


@mcp.tool()
def au_neighbors(graph: str, node: str, depth: int = 1) -> str:
    """Traverse resolved typed edges (1-2 hops) around a node/card inside ONE isolated Ars Umbris graph via au-engine."""
    try:
        g = _resolve_graph(graph)
    except ValueError as exc:
        return str(exc)
    au_root = Path(g["au_root"])
    p = _find_card_path(au_root, node)
    rel = str(p.relative_to(au_root)) if p else node.strip()
    d = max(1, min(int(depth), 2))
    try:
        nb = _au_query(g["au_root"], {"read": "neighborhood", "path": rel, "depth": d}, auto_start=True)
        r_out = _au_query(g["au_root"], {"read": "references_out", "path": rel}, auto_start=False)
        r_in = _au_query(g["au_root"], {"read": "references_in", "path": rel}, auto_start=False)
        return json.dumps(
            {
                "graph": g["name"],
                "node": rel,
                "depth": d,
                "neighborhood": nb.get("result"),
                "references_out": r_out.get("result"),
                "references_in": r_in.get("result"),
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as exc:
        return f"AU_NEIGHBORS_ERROR: {exc}"


@mcp.tool()
def au_diagnostics(graph: str, scope: str = "own") -> str:
    """Run au-engine structural & schema diagnostics on ONE isolated Ars Umbris graph (scope='own' must be 0 for clean canon)."""
    try:
        g = _resolve_graph(graph)
    except ValueError as exc:
        return str(exc)
    try:
        counts = _au_query(g["au_root"], {"read": "diagnostic_counts", "scope": scope}, auto_start=True)
        diags = _au_query(g["au_root"], {"read": "diagnostics"}, auto_start=False)
        diag_list = diags.get("result", {}).get("diagnostics", [])
        if scope == "own":
            diag_list = [d for d in diag_list if str(d.get("repo", g["name"])).lower() == g["name"].lower() or not d.get("repo")]
        return json.dumps(
            {
                "graph": g["name"],
                "scope": scope,
                "counts": counts.get("result", {}).get("diagnostic_counts"),
                "sample_diagnostics": diag_list[:30],
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as exc:
        return f"AU_DIAGNOSTICS_ERROR: {exc}"


def _today_prefix() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def _count_today_proposals() -> int:
    today = _today_prefix()
    count = 0
    for sub in ("pending", "approved", "rejected"):
        d = MAILBOX_ROOT / sub
        if d.is_dir():
            count += sum(1 for p in d.glob(f"{today}_*.md"))
    return count


def _rebuild_mailbox_index() -> None:
    MAILBOX_ROOT.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Ars Umbris Pendulum-Swing Proposal Mailbox",
        "",
        f"**Daily Ecosystem Cap:** {DAILY_PROPOSAL_CAP} proposals/day (operator-gated; agents NEVER mutate Ars Umbris graphs directly).",
        f"**Used Today ({_today_prefix()} UTC):** {_count_today_proposals()}/{DAILY_PROPOSAL_CAP}",
        "",
    ]
    for sub in ("pending", "approved", "rejected"):
        d = MAILBOX_ROOT / sub
        d.mkdir(parents=True, exist_ok=True)
        files = sorted(d.glob("*.md"), reverse=True)
        lines.append(f"## {sub.capitalize()} ({len(files)})")
        if not files:
            lines.append("- _(none)_")
        else:
            for f in files[:30]:
                first_h1 = next((ln.lstrip("# ").strip() for ln in f.read_text(errors="ignore").splitlines() if ln.startswith("# ")), f.stem)
                lines.append(f"- `{f.name}` — {first_h1}")
        lines.append("")
    (MAILBOX_ROOT / "INDEX.md").write_text("\n".join(lines))


@mcp.tool()
def au_propose_append(
    graph: str,
    title: str,
    pendulum_swing_reason: str,
    why_au_not_tdai: str,
    proposed_cards_markdown: str,
    target_placement: str = "",
    cross_links: str = "",
) -> str:
    """Submit a user-gated engineering proposal to append pendulum-swing canonical knowledge into an Ars Umbris graph (hard cap: 5 proposals/day across the entire ecosystem; NEVER mutates graphs directly)."""
    combined = "\n".join([graph, title, pendulum_swing_reason, why_au_not_tdai, proposed_cards_markdown, target_placement, cross_links])
    for pat in SECRET_PATTERNS:
        if pat.search(combined):
            return "AU_SECRET_REFUSED: remove keys, tokens, passwords, or Authorization headers before submitting a proposal."
    if len(pendulum_swing_reason.strip()) < 40:
        return "AU_PROPOSAL_REJECTED: pendulum_swing_reason must be a substantive >=40-char explanation of why this is a macro pendulum-swing insight (routine learnings belong in TencentDB)."
    if len(why_au_not_tdai.strip()) < 40:
        return "AU_PROPOSAL_REJECTED: why_au_not_tdai must explain (>=40 chars) why this belongs in Ars Umbris dense canon rather than TencentDB active memory."
    if len(proposed_cards_markdown.strip()) < 100:
        return "AU_PROPOSAL_REJECTED: proposed_cards_markdown must include the complete verbatim proposed card(s) with YAML frontmatter and wikilinks (>=100 chars)."

    # Mechanical au-kg-gate admission check (Tier-A anchors + banned legacy token rejection)
    gate_res = au_kg_gate.check_proposal_markdown(graph.strip(), proposed_cards_markdown)
    if not gate_res.get("ok"):
        return (
            "AU_KG_GATE_REJECTED: Proposal failed mechanical anti-contamination gate before consuming mailbox quota: "
            + json.dumps(gate_res, ensure_ascii=False)
        )

    used = _count_today_proposals()
    if used >= DAILY_PROPOSAL_CAP:
        return f"AU_MAILBOX_DAILY_CAP_REACHED ({used}/{DAILY_PROPOSAL_CAP}): daily ecosystem proposal cap reached for {_today_prefix()}. Store routine findings in TencentDB instead."

    pending_dir = MAILBOX_ROOT / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    seq = used + 1
    g_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", graph.strip()).strip("-") or "general"
    t_slug = re.sub(r"[^a-z0-9]+", "-", title.strip().lower()).strip("-")[:48] or "proposal"
    fname = f"{_today_prefix()}_{seq:02d}_{g_slug}_{t_slug}.md"
    out_path = pending_dir / fname

    report = f"""# [{g_slug}] {title.strip()}

- **Status:** PENDING OPERATOR APPROVAL
- **Submitted (UTC):** {dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")}
- **Target Ars Umbris Graph:** `{graph.strip()}`
- **Target Placement:** `{target_placement.strip() or f"KNOWLEDGE_GRAPHS/{g_slug}/"}`
- **Declared Cross-Graph Bridges:** {cross_links.strip() or "None (isolated inside target graph)"}
- **Daily Quota Slot:** {seq}/{DAILY_PROPOSAL_CAP}

---

## 1. What Was Learned (Pendulum-Swing Insight)
{pendulum_swing_reason.strip()}

## 2. Why Ars Umbris (Dense Canon) vs. TencentDB (Active Working Memory)
{why_au_not_tdai.strip()}

## 3. Proposed Verbatim Card(s) & Source Hub Updates
{proposed_cards_markdown.strip()}

---

## Operator Decision
- Reply **"Approve `{fname}`"** to apply cards + source hubs and verify `diagnostic_counts(scope:own) == 0`.
- Reply **"Reject `{fname}`"** to archive without mutating any graph.
"""
    out_path.write_text(report)
    _rebuild_mailbox_index()
    return json.dumps(
        {
            "ok": True,
            "status": "pending",
            "proposal_file": str(out_path),
            "daily_quota_used": f"{seq}/{DAILY_PROPOSAL_CAP}",
        },
        ensure_ascii=False,
    )


@mcp.tool()
def au_mailbox_list(status: str = "pending") -> str:
    """List Ars Umbris append proposals in the operator-gated mailbox (pending | approved | rejected | all) and today's daily quota."""
    st = status.strip().lower()
    subs = ("pending", "approved", "rejected") if st == "all" else (st if st in ("pending", "approved", "rejected") else "pending",)
    items: list[dict[str, Any]] = []
    for sub in subs:
        d = MAILBOX_ROOT / sub
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md"), reverse=True)[:30]:
            first_h1 = next((ln.lstrip("# ").strip() for ln in f.read_text(errors="ignore").splitlines() if ln.startswith("# ")), f.stem)
            items.append({"status": sub, "file": f.name, "path": str(f), "title": first_h1})
    return json.dumps(
        {
            "mailbox_root": str(MAILBOX_ROOT),
            "today_utc": _today_prefix(),
            "daily_quota_used": f"{_count_today_proposals()}/{DAILY_PROPOSAL_CAP}",
            "proposals": items,
        },
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def au_gate_check(graph: str = "", require_receipt: bool = False) -> str:
    """Run the mechanical au-kg-gate admission & anti-contamination audit on one isolated Ars Umbris graph (or all graphs when graph is empty)."""
    try:
        if graph.strip():
            res = au_kg_gate.check_graph(graph.strip(), require_receipt=require_receipt, auto_start_daemon=False)
        else:
            res = au_kg_gate.check_all(auto_start_daemon=False)
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as exc:
        return f"AU_GATE_ERROR: {exc}"


if __name__ == "__main__":
    mcp.run(transport="stdio")

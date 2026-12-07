#!/usr/bin/env python3
"""scs_graph_bus.py — Pluggable Read-Only N-Graph Runtime Injection Bus (SCS v2.0).

Allows each concurrent session to inject an arbitrary combination of graph runtimes
scoped strictly to its pinned project without colliding with global state:
  - `semantica`          : Brain-4 authoritative decisions (`CONTEXT_GRAPHS/<project>/lifecycle_state.json`)
  - `semantica_failures` : Brain-4 isolated failure postmortems (`CONTEXT_GRAPHS/<project>-failures/lifecycle_state.json`)
  - `arsumbris`          : Brain-2 read-only canonical SSD (`KNOWLEDGE_GRAPHS/<graph>/`)
  - `graphify`           : Plane-5 codebase AST/callflow graph (`CODEBASE_GRAPHS/<project>/<snapshot>/graph.json`)
  - `tencentdb`          : Brain-1 read-only KB reflex catalog (`tdai-kb-catalog.sqlite?mode=ro` filtered by project)

Zero cross-plugin Python imports (Lock-1 standalone compliant). Strictly read-only on all
external graph stores; never mutates Ars Umbris, Graphify, Semantica, or TencentDB stores.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

import scs_index
import scs_store

VALID_PROVIDER_TYPES = frozenset({
    "semantica",
    "semantica_failures",
    "arsumbris",
    "graphify",
    "tencentdb",
})


def _shared_workspace_root() -> Path:
    override = os.environ.get("AGY_SHARED_WORKSPACE_ROOT", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / "Workspace" / "Workspace"


def _default_arsumbris_root(graph_name: str) -> Path:
    override = os.environ.get("AGY_KNOWLEDGE_GRAPHS_ROOT", "").strip()
    base = Path(override).expanduser() if override else (_shared_workspace_root() / "KNOWLEDGE_GRAPHS")
    return base / graph_name


def _default_graphify_root(project: str, snapshot: str = "working-src") -> Path:
    override = os.environ.get("AGY_CODEBASE_GRAPHS_ROOT", "").strip()
    base = Path(override).expanduser() if override else (_shared_workspace_root() / "CODEBASE_GRAPHS")
    return base / project / snapshot


def _default_tencentdb_kb_path() -> Path:
    override = os.environ.get("AGY_TDAI_KB_CATALOG_DB", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".gemini" / "config" / "state" / "tdai-kb-catalog.sqlite"


def normalize_provider_spec(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a single session graph-provider specification."""
    if not isinstance(raw, dict):
        raise ValueError("SCS_GRAPH_SPEC_INVALID: graph provider entry must be a JSON object")
    ptype = str(raw.get("type") or "").strip().lower()
    if ptype not in VALID_PROVIDER_TYPES:
        raise ValueError(
            f"SCS_GRAPH_SPEC_INVALID: unknown graph provider type {ptype!r} "
            f"(expected one of {sorted(VALID_PROVIDER_TYPES)})"
        )
    spec: dict[str, Any] = {
        "type": ptype,
        "name": str(raw.get("name") or raw.get("project") or raw.get("graph") or ptype).strip(),
        "fail_closed": bool(raw.get("fail_closed", ptype == "semantica")),
    }
    for key in ("project", "graph", "snapshot", "root", "db_path", "domain"):
        val = raw.get(key)
        if val is not None and str(val).strip():
            spec[key] = str(val).strip()
    if "root" not in spec and raw.get("path") is not None and str(raw.get("path")).strip():
        spec["root"] = str(raw["path"]).strip()
    if "max_cards" in raw:
        try:
            spec["max_cards"] = max(1, min(50, int(raw["max_cards"])))
        except (TypeError, ValueError):
            spec["max_cards"] = 8
    return spec


def parse_provider_cli_spec(spec_str: str) -> dict[str, Any]:
    """Parse compact CLI provider spec `type:target[:extra]` into normalized provider dict.

    Examples:
      semantica:example-app
      semantica_failures:example-app-failures
      arsumbris:example-app
      graphify:epoch-seal:working-src
      tencentdb:example-app
    """
    raw = (spec_str or "").strip()
    if not raw:
        raise ValueError("SCS_GRAPH_SPEC_INVALID: empty provider specification")
    if raw.startswith("{"):
        return normalize_provider_spec(json.loads(raw))
    parts = raw.split(":")
    ptype = parts[0].strip().lower()
    if ptype not in VALID_PROVIDER_TYPES:
        raise ValueError(
            f"SCS_GRAPH_SPEC_INVALID: unsupported provider prefix {ptype!r} in {spec_str!r}"
        )
    target = parts[1].strip() if len(parts) >= 2 else ""
    extra = parts[2].strip() if len(parts) >= 3 else ""
    if not target:
        raise ValueError(f"SCS_GRAPH_SPEC_INVALID: missing target in {spec_str!r} (use type:target)")

    if ptype == "semantica":
        return normalize_provider_spec({"type": ptype, "name": target, "project": target, "fail_closed": True})
    if ptype == "semantica_failures":
        proj = target if target.endswith("-failures") else f"{target}-failures"
        return normalize_provider_spec({"type": ptype, "name": proj, "project": proj, "fail_closed": False})
    if ptype == "arsumbris":
        d: dict[str, Any] = {"type": ptype, "name": target, "graph": target, "fail_closed": False}
        if extra:
            d["root"] = extra
        return normalize_provider_spec(d)
    if ptype == "graphify":
        d = {"type": ptype, "name": target, "project": target, "snapshot": extra or "working-src", "fail_closed": False}
        return normalize_provider_spec(d)
    # tencentdb
    d = {"type": ptype, "name": target, "project": target, "fail_closed": False}
    if extra:
        d["db_path"] = extra
    return normalize_provider_spec(d)


def _query_tokens(query_text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-zA-Z0-9_/-]{3,}", (query_text or "").lower())
        if tok not in {"the", "and", "for", "with", "from", "that", "this", "true", "false"}
    }


def _load_semantica_provider(
    spec: dict[str, Any],
    *,
    query_tokens: set[str],
    context_graphs_root: Path | None = None,
) -> dict[str, Any]:
    proj = str(spec.get("project") or spec.get("name") or "").strip().lower()
    cg_root = Path(spec["root"]).expanduser() if spec.get("root") else (context_graphs_root or scs_index.get_context_graphs_root())
    lpath = cg_root / proj / "lifecycle_state.json"
    cgpath = cg_root / proj / "context_graph.json"
    if not lpath.is_file():
        if cgpath.is_file():
            return _load_semantica_context_graph_only(proj, cgpath, query_tokens=query_tokens, fail_closed=bool(spec.get("fail_closed", False)))
        return {
            "type": "semantica",
            "name": proj,
            "status": "MISSING",
            "path": str(lpath),
            "count": 0,
            "sealed": 0,
            "provisional": 0,
            "w5": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", True)),
        }
    try:
        idx = scs_index.load_project_index(proj, root=cg_root)
    except scs_index.ScsStoreCorruptError as exc:
        return {
            "type": "semantica",
            "name": proj,
            "status": "CORRUPT",
            "error": f"{exc.token}: {exc.detail}",
            "path": str(lpath),
            "count": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", True)),
        }

    highlights: list[str] = []
    for inv in idx.mechanical_invariants[:6]:
        highlights.append(f"MECH:{inv.get('canonical_key') or inv.get('decision_id')}: {inv.get('invariant_expr', '')[:120]}")
    if query_tokens:
        for fkey, recs in idx.w5_prose_by_file.items():
            for rec in recs:
                blob = f"{fkey} {rec.get('scenario', '')} {rec.get('semantic_invariant', '')} {rec.get('decision_summary', '')}".lower()
                if any(t in blob for t in query_tokens):
                    summary = str(rec.get("semantic_invariant") or rec.get("decision_summary") or rec.get("scenario") or "")
                    highlights.append(f"W5:{rec.get('canonical_key') or rec.get('decision_id')}: {summary[:140]}")
                    if len(highlights) >= 10:
                        break
            if len(highlights) >= 10:
                break

    return {
        "type": "semantica",
        "name": proj,
        "status": "OK" if idx.decisions_total > 0 else "EMPTY",
        "path": str(lpath),
        "count": idx.sealed_total + idx.provisional_total,
        "sealed": idx.sealed_total,
        "provisional": idx.provisional_total,
        "w5": idx.w5_total,
        "mechanical": len(idx.mechanical_invariants),
        "highlights": highlights[:10],
        "fail_closed": bool(spec.get("fail_closed", True)),
    }


def _load_semantica_context_graph_only(
    proj: str,
    cgpath: Path,
    *,
    query_tokens: set[str],
    fail_closed: bool = False,
) -> dict[str, Any]:
    """Read-only loader for diagnostic Semantica context_graph.json graphs (e.g. example-project-poisoned-e1-context)."""
    try:
        raw = json.loads(cgpath.read_text(encoding="utf-8"))
        nodes = raw.get("nodes") if isinstance(raw, dict) else None
        edges = raw.get("edges") if isinstance(raw, dict) else []
        if not isinstance(nodes, list):
            raise ValueError("context_graph.json missing nodes list")
        edges = edges if isinstance(edges, list) else []
    except Exception as exc:
        return {
            "type": "semantica",
            "name": proj,
            "status": "CORRUPT",
            "error": f"SCS_STORE_CORRUPT: {cgpath}: {exc}",
            "path": str(cgpath),
            "count": 0,
            "edges": 0,
            "highlights": [],
            "fail_closed": fail_closed,
        }

    highlights: list[str] = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        props = n.get("properties") if isinstance(n.get("properties"), dict) else {}
        meta = props.get("metadata") if isinstance(props.get("metadata"), dict) else {}
        label = str(props.get("label") or n.get("label") or n.get("name") or nid)
        blob = f"{nid} {label} {meta.get('file_line', '')} {meta.get('summary', '')}".lower()
        if not query_tokens or any(t in blob for t in query_tokens):
            highlights.append(f"DIAG:{nid}: {label[:120]}")
            if len(highlights) >= 8:
                break
    if not highlights:
        for n in nodes[:5]:
            if isinstance(n, dict):
                props = n.get("properties") if isinstance(n.get("properties"), dict) else {}
                highlights.append(f"DIAG:{n.get('id')}: {str(props.get('label') or n.get('label') or n.get('id'))[:120]}")

    return {
        "type": "semantica",
        "name": proj,
        "status": "OK" if len(nodes) > 0 else "EMPTY",
        "path": str(cgpath),
        "count": len(nodes),
        "edges": len(edges),
        "highlights": highlights,
        "fail_closed": fail_closed,
    }


def _load_semantica_failures_provider(
    spec: dict[str, Any],
    *,
    query_tokens: set[str],
    context_graphs_root: Path | None = None,
) -> dict[str, Any]:
    raw_proj = str(spec.get("project") or spec.get("name") or "").strip().lower()
    fproj = raw_proj if raw_proj.endswith("-failures") else f"{raw_proj}-failures"
    cg_root = Path(spec["root"]).expanduser() if spec.get("root") else (context_graphs_root or scs_index.get_context_graphs_root())
    lpath = cg_root / fproj / "lifecycle_state.json"
    if not lpath.is_file():
        return {
            "type": "semantica_failures",
            "name": fproj,
            "status": "MISSING",
            "path": str(lpath),
            "count": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", False)),
        }
    try:
        raw = json.loads(lpath.read_text(encoding="utf-8"))
        decs = raw.get("decisions") if isinstance(raw, dict) else None
        if not isinstance(decs, dict):
            raise ValueError("missing decisions dict")
    except Exception as exc:
        return {
            "type": "semantica_failures",
            "name": fproj,
            "status": "CORRUPT",
            "error": f"SCS_STORE_CORRUPT: {lpath}: {exc}",
            "path": str(lpath),
            "count": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", False)),
        }

    sealed = 0
    highlights: list[str] = []
    for did, rec in decs.items():
        if not isinstance(rec, dict):
            continue
        if str(rec.get("lifecycle") or "SEALED").upper() != "SEALED":
            continue
        sealed += 1
        scenario = str(rec.get("scenario") or "")
        summary = str(rec.get("decision_summary") or rec.get("reasoning") or "")
        if not query_tokens or any(t in (scenario + " " + summary).lower() for t in query_tokens):
            if len(highlights) < 6:
                highlights.append(f"FAIL:{did[:8]}: {(scenario or summary)[:120]}")

    return {
        "type": "semantica_failures",
        "name": fproj,
        "status": "OK" if sealed > 0 else "EMPTY",
        "path": str(lpath),
        "count": sealed,
        "sealed": sealed,
        "highlights": highlights,
        "fail_closed": bool(spec.get("fail_closed", False)),
    }


def _load_arsumbris_provider(spec: dict[str, Any], *, query_tokens: set[str]) -> dict[str, Any]:
    gname = str(spec.get("graph") or spec.get("name") or "").strip()
    groot = Path(spec["root"]).expanduser() if spec.get("root") else _default_arsumbris_root(gname)
    max_cards = int(spec.get("max_cards", 8))
    if not groot.is_dir():
        return {
            "type": "arsumbris",
            "name": gname,
            "status": "MISSING",
            "path": str(groot),
            "count": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", False)),
        }

    # Count markdown cards + optional graph/manifest metadata (read-only, bounded traversal)
    md_files: list[Path] = []
    for p in sorted(groot.rglob("*.md")):
        if any(part.startswith(".") for part in p.relative_to(groot).parts):
            continue
        md_files.append(p)
        if len(md_files) >= 500:
            break

    highlights: list[str] = []
    for mf in md_files:
        rel = str(mf.relative_to(groot))
        if query_tokens:
            if not any(t in rel.lower() for t in query_tokens):
                continue
        try:
            head = mf.read_text(encoding="utf-8", errors="replace").splitlines()[:4]
            title = next((ln.lstrip("# ").strip() for ln in head if ln.strip()), rel)
        except Exception:
            title = rel
        highlights.append(f"AU:{rel}: {title[:100]}")
        if len(highlights) >= max_cards:
            break

    if not highlights and md_files:
        for mf in md_files[: min(4, max_cards)]:
            rel = str(mf.relative_to(groot))
            try:
                head = mf.read_text(encoding="utf-8", errors="replace").splitlines()[:4]
                title = next((ln.lstrip("# ").strip() for ln in head if ln.strip()), "")
            except Exception:
                title = ""
            highlights.append(f"AU:{rel}: {title[:100]}" if title else f"AU:{rel}")

    return {
        "type": "arsumbris",
        "name": gname,
        "status": "OK" if len(md_files) > 0 else "EMPTY",
        "path": str(groot),
        "count": len(md_files),
        "highlights": highlights,
        "fail_closed": bool(spec.get("fail_closed", False)),
    }


def _load_graphify_provider(spec: dict[str, Any], *, query_tokens: set[str]) -> dict[str, Any]:
    proj = str(spec.get("project") or spec.get("name") or "").strip()
    snap = str(spec.get("snapshot") or "working-src").strip()
    if spec.get("root"):
        base = Path(spec["root"]).expanduser()
        gfile = base if base.is_file() else (base / "graph.json")
        if not gfile.is_file() and (base / "graphify-out" / "graph.json").is_file():
            gfile = base / "graphify-out" / "graph.json"
    else:
        base = _default_graphify_root(proj, snap)
        gfile = base / "graph.json"
        if not gfile.is_file() and (base / "graphify-out" / "graph.json").is_file():
            gfile = base / "graphify-out" / "graph.json"

    if not gfile.is_file():
        return {
            "type": "graphify",
            "name": f"{proj}/{snap}",
            "status": "MISSING",
            "path": str(gfile),
            "count": 0,
            "edges": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", False)),
        }

    try:
        data = json.loads(gfile.read_text(encoding="utf-8"))
        nodes = data.get("nodes") if isinstance(data, dict) else None
        links = data.get("links", data.get("edges")) if isinstance(data, dict) else None
        if not isinstance(nodes, list):
            raise ValueError("graph.json missing nodes list")
        links = links if isinstance(links, list) else []
    except Exception as exc:
        return {
            "type": "graphify",
            "name": f"{proj}/{snap}",
            "status": "CORRUPT",
            "error": f"SCS_GRAPHIFY_CORRUPT: {gfile}: {exc}",
            "path": str(gfile),
            "count": 0,
            "edges": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", False)),
        }

    deg: dict[str, int] = {}
    for lk in links:
        if not isinstance(lk, dict):
            continue
        s = str(lk.get("source") or "")
        t = str(lk.get("target") or "")
        if s:
            deg[s] = deg.get(s, 0) + 1
        if t:
            deg[t] = deg.get(t, 0) + 1

    highlights: list[str] = []
    if query_tokens:
        for nd in nodes:
            if not isinstance(nd, dict):
                continue
            label = str(nd.get("label") or nd.get("id") or "")
            src = str(nd.get("source_file") or "")
            if any(t in (label + " " + src).lower() for t in query_tokens):
                nid = str(nd.get("id") or label)
                highlights.append(f"GF:{label}(deg={deg.get(nid, 0)},file={Path(src).name if src else '?'})")
                if len(highlights) >= 6:
                    break

    if not highlights:
        by_id = {str(n.get("id") or ""): n for n in nodes if isinstance(n, dict)}
        top_ids = sorted(deg.items(), key=lambda kv: kv[1], reverse=True)[:5]
        for nid, dval in top_ids:
            nd = by_id.get(nid) or {}
            highlights.append(f"GOD:{nd.get('label') or nid}(deg={dval})")

    return {
        "type": "graphify",
        "name": f"{proj}/{snap}",
        "status": "OK" if len(nodes) > 0 else "EMPTY",
        "path": str(gfile),
        "count": len(nodes),
        "edges": len(links),
        "highlights": highlights,
        "fail_closed": bool(spec.get("fail_closed", False)),
    }


def _load_tencentdb_provider(spec: dict[str, Any], *, query_tokens: set[str]) -> dict[str, Any]:
    proj = str(spec.get("project") or spec.get("domain") or spec.get("name") or "").strip().lower()
    db_file = Path(spec["db_path"]).expanduser() if spec.get("db_path") else _default_tencentdb_kb_path()
    max_cards = int(spec.get("max_cards", 6))
    if not db_file.is_file():
        return {
            "type": "tencentdb",
            "name": proj,
            "status": "MISSING",
            "path": str(db_file),
            "count": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", False)),
        }

    try:
        con = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, timeout=1.5)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            target_tbl = "kb_cards" if "kb_cards" in tables else ("cards" if "cards" in tables else "")
            if not target_tbl:
                return {
                    "type": "tencentdb",
                    "name": proj,
                    "status": "EMPTY",
                    "path": str(db_file),
                    "count": 0,
                    "highlights": [],
                    "fail_closed": bool(spec.get("fail_closed", False)),
                }
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({target_tbl})").fetchall()]
            col_set = set(cols)
            proj_col = "project" if "project" in col_set else ("domain" if "domain" in col_set else "")
            id_col = "card_id" if "card_id" in col_set else ("slug" if "slug" in col_set else cols[0])
            title_col = "title" if "title" in col_set else id_col
            summary_col = "summary" if "summary" in col_set else ("keywords" if "keywords" in col_set else "")
            select_cols = f"{id_col}, {title_col}, {summary_col}" if summary_col else f"{id_col}, {title_col}, ''"
            if proj_col and proj:
                rows = con.execute(
                    f"SELECT {select_cols} FROM {target_tbl} WHERE lower({proj_col}) = ? LIMIT 100",
                    (proj,),
                ).fetchall()
            else:
                rows = con.execute(f"SELECT {select_cols} FROM {target_tbl} LIMIT 100").fetchall()
        finally:
            con.close()
    except Exception as exc:
        return {
            "type": "tencentdb",
            "name": proj,
            "status": "CORRUPT",
            "error": f"SCS_TDAI_KB_UNREADABLE: {db_file}: {exc}",
            "path": str(db_file),
            "count": 0,
            "highlights": [],
            "fail_closed": bool(spec.get("fail_closed", False)),
        }

    def _fmt_tdai_row(cid: Any, title: Any, summary: Any) -> str:
        c_str = str(cid or "").strip()
        t_str = str(title or "").strip()
        s_str = str(summary or "").strip()
        if s_str:
            return f"TDAI:{c_str}: {t_str[:70]} — {s_str[:90]}"
        if c_str and c_str != t_str:
            return f"TDAI:{c_str}: {t_str[:100]}"
        return f"TDAI:{t_str[:120]}"

    highlights: list[str] = []
    for cid, title, summary in rows:
        blob = f"{cid} {title} {summary}".lower()
        if not query_tokens or any(t in blob for t in query_tokens):
            highlights.append(_fmt_tdai_row(cid, title, summary))
            if len(highlights) >= max_cards:
                break
    if not highlights and rows:
        for cid, title, summary in rows[: min(4, max_cards)]:
            highlights.append(_fmt_tdai_row(cid, title, summary))

    return {
        "type": "tencentdb",
        "name": proj,
        "status": "OK" if len(rows) > 0 else "EMPTY",
        "path": str(db_file),
        "count": len(rows),
        "highlights": highlights,
        "fail_closed": bool(spec.get("fail_closed", False)),
    }


def load_session_graph_bundle(
    providers: list[dict[str, Any]],
    *,
    query_text: str = "",
    context_graphs_root: Path | None = None,
) -> dict[str, Any]:
    """Load all configured graph runtimes for a session into a unified, bounded bundle."""
    qtoks = _query_tokens(query_text)
    results: list[dict[str, Any]] = []
    fail_closed_errors: list[str] = []

    for raw_spec in providers or []:
        spec = normalize_provider_spec(raw_spec)
        ptype = spec["type"]
        if ptype == "semantica":
            res = _load_semantica_provider(spec, query_tokens=qtoks, context_graphs_root=context_graphs_root)
        elif ptype == "semantica_failures":
            res = _load_semantica_failures_provider(spec, query_tokens=qtoks, context_graphs_root=context_graphs_root)
        elif ptype == "arsumbris":
            res = _load_arsumbris_provider(spec, query_tokens=qtoks)
        elif ptype == "graphify":
            res = _load_graphify_provider(spec, query_tokens=qtoks)
        else:
            res = _load_tencentdb_provider(spec, query_tokens=qtoks)
        results.append(res)
        if res.get("fail_closed") and res.get("status") in ("CORRUPT", "MISSING"):
            fail_closed_errors.append(
                f"{ptype}:{res.get('name')}={res.get('status')}({res.get('error') or res.get('path')})"
            )

    parts: list[str] = []
    context_lines: list[str] = []
    for r in results:
        tag = f"{r['type']}:{r['name']}={r['count']}"
        if r["status"] != "OK":
            tag += f"[{r['status']}]"
        parts.append(tag)
        for h in r.get("highlights") or []:
            context_lines.append(f"- [{r['type']}:{r['name']}] {h}")

    return {
        "ok": len(fail_closed_errors) == 0,
        "provider_count": len(results),
        "providers": results,
        "fail_closed_errors": fail_closed_errors,
        "boot_summary": ", ".join(parts)[:240],
        "judge_context": "\n".join(context_lines[:16])[:3000],
    }


def query_for_edit(
    file_path: str,
    diff_hunk: str,
    providers: list[dict[str, Any]],
    *,
    context_graphs_root: Path | None = None,
    max_chars: int = 2400,
) -> dict[str, Any]:
    """Query all session-bound read-only graphs for an active PreToolUse edit (Lock 15 active consumer)."""
    if not providers:
        return {"ok": True, "provider_count": 0, "judge_context": "", "matched_providers": []}
    bname = Path(file_path or "").name
    stem = Path(file_path or "").stem
    query_text = f"{bname} {stem} {(diff_hunk or '')[:2000]}"
    bundle = load_session_graph_bundle(
        providers,
        query_text=query_text,
        context_graphs_root=context_graphs_root,
    )
    matched = [
        f"{p['type']}:{p['name']}({p['count']})"
        for p in bundle.get("providers") or []
        if p.get("status") == "OK" and p.get("highlights")
    ]
    ctx = str(bundle.get("judge_context") or "")[:max_chars]
    return {
        "ok": bool(bundle.get("ok")),
        "provider_count": int(bundle.get("provider_count") or 0),
        "fail_closed_errors": list(bundle.get("fail_closed_errors") or []),
        "matched_providers": matched,
        "judge_context": ctx,
    }


def probe_session_graphs(
    providers: list[dict[str, Any]],
    *,
    context_graphs_root: Path | None = None,
) -> dict[str, Any]:
    """Positive-control verification of all session graph providers (catches 0-node/stale/corrupt stores)."""
    bundle = load_session_graph_bundle(providers, context_graphs_root=context_graphs_root)
    zero_or_bad = [
        f"{p['type']}:{p['name']}({p['status']},count={p['count']})"
        for p in bundle["providers"]
        if p["status"] != "OK" or int(p.get("count") or 0) <= 0
    ]
    return {
        "ok": len(zero_or_bad) == 0 and len(bundle["providers"]) > 0,
        "providers_total": len(bundle["providers"]),
        "providers_positive": len(bundle["providers"]) - len(zero_or_bad),
        "issues": zero_or_bad,
        "fail_closed_errors": bundle["fail_closed_errors"],
        "boot_summary": bundle["boot_summary"],
        "providers": bundle["providers"],
    }


def get_active_enforcement_graph_context(
    query_text: str = "",
    *,
    context_graphs_root: Path | None = None,
    max_chars: int = 2000,
    extra_only: bool = False,
) -> dict[str, Any]:
    """Load active session's N-graph bundle for in-the-loop enforcement hooks (H3/H7/H8/H9/H10).

    - Unbound sessions (no configured `graph_providers`) bypass in <0.05ms with 0 disk I/O.
    - Checks `fail_closed_errors` across ALL configured providers (fail-closed if any fail_closed=True store is CORRUPT/MISSING).
    - When `extra_only=True`, formats `judge_context` strictly from non-primary extra providers
      (`arsumbris`, `graphify`, `tencentdb`, or secondary `semantica` graphs) so standard calibrated
      CanvasApp H10b payloads remain 100% in-distribution when no extra providers are attached.
    """
    ctx = scs_store.get_active_session_context()
    providers = list(ctx.get("graph_providers") or [])
    if not providers:
        return {
            "active": False,
            "provider_count": 0,
            "judge_context": "",
            "fail_closed_errors": [],
            "boot_summary": "",
        }

    bundle = load_session_graph_bundle(
        providers,
        query_text=query_text,
        context_graphs_root=context_graphs_root,
    )
    primary_proj = str(ctx.get("project") or "").strip().lower()
    if extra_only:
        extra_lines: list[str] = []
        for p in bundle.get("providers") or []:
            ptype = str(p.get("type") or "")
            pname = str(p.get("name") or "").strip().lower()
            is_primary = ptype in ("semantica", "semantica_failures") and pname in (
                primary_proj,
                f"{primary_proj}-failures",
            )
            if is_primary:
                continue
            for h in p.get("highlights") or []:
                extra_lines.append(f"- [{ptype}:{p.get('name')}] {h}")
        judge_ctx = "\n".join(extra_lines[:12])[:max_chars]
    else:
        judge_ctx = str(bundle.get("judge_context") or "")[:max_chars]

    return {
        "active": True,
        "provider_count": int(bundle.get("provider_count") or 0),
        "judge_context": judge_ctx,
        "fail_closed_errors": list(bundle.get("fail_closed_errors") or []),
        "boot_summary": str(bundle.get("boot_summary") or ""),
    }

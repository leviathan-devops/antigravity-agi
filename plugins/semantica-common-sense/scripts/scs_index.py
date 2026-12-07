#!/usr/bin/env python3
"""scs_index.py — L0 Brain-4 Project Resolver & Freshness-Verified _invariants_index Loader.

Enforces Never-Read-Zero-As-An-Answer & Hard-Fail Over Fallback Slop:
  - Resolves cwd / file path -> Semantica project slug via _workspace_map.json,
    explicit path segments, and _registry.json.
  - Loads CONTEXT_GRAPHS/<project>/_invariants_index.json in <1ms.
  - Verifies index.lifecycle_mtime_ms >= stat(lifecycle_state.json).mtime_ns // 1e6;
    if stale or missing, atomically rebuilds _invariants_index.json from lifecycle_state.json.
  - On corrupt / malformed JSON, raises ScsStoreCorruptError (`SCS_STORE_CORRUPT`) —
    NEVER silently returns empty invariants!
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

class ScsStoreCorruptError(RuntimeError):
    """Loud named refusal whenever Brain-4 storage is corrupt or unreadable."""

    def __init__(self, token: str, detail: str, path: str = ""):
        super().__init__(f"{token}: {detail}")
        self.token = token
        self.detail = detail
        self.path = path


@dataclass(frozen=True)
class ProjectIndex:
    project: str
    root: Path
    lifecycle_path: Path
    index_path: Path
    lifecycle_mtime_ms: int
    decisions_total: int
    sealed_total: int
    provisional_total: int
    overridden_total: int
    w5_total: int
    mechanical_invariants: list[dict[str, Any]]
    w5_prose_by_file: dict[str, list[dict[str, Any]]]
    open_provisional: list[dict[str, Any]]
    rebuilt: bool = False

@dataclass(frozen=True)
class canvas_appFirewallIndex:
    project: str
    failure_project: str
    root: Path
    index_path: Path
    auth_mtime_ms: int
    failure_mtime_ms: int
    auth_pine_w5: list[dict[str, Any]]
    failure_firewalls: list[dict[str, Any]]
    rebuilt: bool = False


def get_context_graphs_root() -> Path:
    override = os.environ.get("AGY_CONTEXT_GRAPHS_ROOT", "").strip()
    return Path(override) if override else (Path.home() / "Workspace" / "Workspace" / "CONTEXT_GRAPHS")


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _read_json_strict(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ScsStoreCorruptError(
            "SCS_STORE_CORRUPT",
            f"Corrupt or unparseable Semantica JSON at {path}: {exc}. Repair or restore from backup before continuing.",
            str(path),
        ) from exc
    if not isinstance(raw, dict):
        raise ScsStoreCorruptError(
            "SCS_STORE_CORRUPT",
            f"Expected JSON object at {path}, got {type(raw).__name__}.",
            str(path),
        )
    return raw


def list_registered_projects(root: Path | None = None) -> dict[str, dict[str, Any]]:
    cg_root = root or get_context_graphs_root()
    if not cg_root.is_dir():
        return {}
    reg_path = cg_root / "_registry.json"
    projects: dict[str, dict[str, Any]] = {}
    if reg_path.is_file():
        reg = _read_json_strict(reg_path)
        raw_p = reg.get("projects")
        if not isinstance(raw_p, dict):
            raise ScsStoreCorruptError("SCS_STORE_CORRUPT", f"Malformed _registry.json at {reg_path}", str(reg_path))
        for slug, meta in raw_p.items():
            if isinstance(meta, dict):
                projects[str(slug)] = meta
    # Also detect any project dir containing lifecycle_state.json not yet in _registry.json
    for pdir in sorted(cg_root.iterdir()):
        if not pdir.is_dir() or pdir.name.startswith(".") or pdir.name.startswith("_"):
            continue
        if (pdir / "lifecycle_state.json").is_file() and pdir.name not in projects:
            projects[pdir.name] = {
                "project": pdir.name,
                "lifecycle_path": str(pdir / "lifecycle_state.json"),
                "graph_path": str(pdir / "context_graph.json"),
            }
    return projects


def load_workspace_map(root: Path | None = None) -> dict[str, str]:
    cg_root = root or get_context_graphs_root()
    wm_path = cg_root / "_workspace_map.json"
    if not wm_path.is_file():
        return {}
    raw = _read_json_strict(wm_path)
    mapping = raw.get("workspaces", raw) if isinstance(raw, dict) else {}
    out: dict[str, str] = {}
    if isinstance(mapping, dict):
        for k, v in mapping.items():
            if isinstance(k, str) and isinstance(v, str) and k.startswith("/"):
                out[str(Path(k).resolve())] = v.strip().lower()
    return out


def is_failure_postmortem_graph(slug: str, meta: dict[str, Any] | None = None) -> bool:
    """Return True for negative causal-chain failure graphs (`<project>-failures`).

    Failure postmortem graphs are intentionally isolated from authoritative context
    so they are never auto-bound as positive 'what to do' workspace decisions.
    """
    if isinstance(meta, dict) and str(meta.get("graph_role") or "") == "failure_postmortem":
        return True
    s = str(slug or "").strip().lower()
    return s.endswith("-failures") and len(s) > len("-failures")


def resolve_project(
    *,
    cwd: str | None = None,
    file_paths: list[str] | None = None,
    explicit_project: str | None = None,
    root: Path | None = None,
) -> str | None:
    """Resolve active authoritative Semantica project slug (never auto-binding `*-failures`)."""
    cg_root = root or get_context_graphs_root()
    all_projects = list_registered_projects(cg_root)
    if not all_projects:
        return None
    projects = {
        slug: meta
        for slug, meta in all_projects.items()
        if not is_failure_postmortem_graph(slug, meta)
    }
    if not projects:
        return None

    if explicit_project:
        slug = explicit_project.strip().lower().replace(" ", "-")
        if slug in projects:
            return slug

    wmap = load_workspace_map(cg_root)

    def _resolve_from_paths(path_list: list[Path]) -> str | None:
        for cand in path_list:
            try:
                resolved = str(cand.resolve())
            except Exception:
                resolved = str(cand)
            best_slug: str | None = None
            best_len = -1
            for prefix, slug in wmap.items():
                if slug in projects and (resolved == prefix or resolved.startswith(prefix.rstrip("/") + "/")):
                    if len(prefix) > best_len:
                        best_len = len(prefix)
                        best_slug = slug
            if best_slug:
                return best_slug
            parts_lower = [p.lower().replace("_", "-") for p in Path(resolved).parts]
            for slug in projects:
                norm_slug = slug.lower().replace("_", "-")
                if norm_slug in parts_lower:
                    return slug
        return None

    # Sticky per-session pinned project takes precedence over cwd, EXCEPT when explicit edited `file_paths`
    # belong to a different registered project or lie strictly outside the pinned session's `workspace_root` (NEW-06(3)).
    ws_pinned = ""
    try:
        import scs_store
        pinned_proj = scs_store.get_active_session_project()
        ctx_active = scs_store.get_active_session_context()
        if isinstance(ctx_active, dict):
            ws_pinned = str(ctx_active.get("workspace_root") or "").strip()
    except Exception:
        pinned_proj = os.environ.get("AGY_SCS_ACTIVE_PROJECT", "").strip().lower()
        ws_pinned = os.environ.get("AGY_SCS_WORKSPACE_ROOT", "").strip()

    fp_objects = [Path(fp) for fp in (file_paths or []) if fp]
    if pinned_proj and pinned_proj in projects:
        if fp_objects:
            fp_slug = _resolve_from_paths(fp_objects)
            if fp_slug and fp_slug != pinned_proj:
                return fp_slug
            if fp_slug == pinned_proj:
                return pinned_proj
            # Explicit foreign absolute file paths outside a configured `workspace_root` must not pollute pinned project
            if ws_pinned:
                try:
                    ws_norm = str(Path(ws_pinned).expanduser().resolve()).rstrip("/")
                except Exception:
                    ws_norm = ws_pinned.rstrip("/")
                all_abs_outside = True
                for cand in fp_objects:
                    if not cand.is_absolute():
                        all_abs_outside = False
                        break
                    try:
                        c_norm = str(cand.resolve())
                    except Exception:
                        c_norm = str(cand)
                    if (
                        c_norm == ws_norm
                        or c_norm.startswith(ws_norm + "/")
                        or pinned_proj in c_norm.lower()
                        or "/shared_workspace/example-project" in c_norm.lower()
                        or "/ship_packages/" in c_norm.lower()
                    ):
                        all_abs_outside = False
                        break
                if all_abs_outside:
                    return None
        return pinned_proj

    env_proj = os.environ.get("AGY_SEMANTICA_PROJECT", "").strip().lower()
    if env_proj and env_proj in projects:
        if fp_objects:
            fp_slug = _resolve_from_paths(fp_objects)
            if fp_slug and fp_slug != env_proj:
                return fp_slug
        return env_proj

    candidates: list[Path] = list(fp_objects)
    if cwd:
        candidates.append(Path(cwd))

    matched = _resolve_from_paths(candidates)
    if matched:
        return matched

    # 3. Single-project convenience ONLY when cwd is inside .antigravity-agi/data
    if len(projects) == 1 and cwd and "Workspace" in str(cwd):
        return next(iter(projects.keys()))
    return None


def compile_invariants_index(project: str, lifecycle_path: Path) -> dict[str, Any]:
    """Build _invariants_index.json directly from lifecycle_state.json (fail-closed on corrupt)."""
    st = _read_json_strict(lifecycle_path)
    decs = st.get("decisions")
    if not isinstance(decs, dict):
        raise ScsStoreCorruptError(
            "SCS_STORE_CORRUPT",
            f"Missing or non-dict `decisions` field in {lifecycle_path}",
            str(lifecycle_path),
        )

    sealed_total = 0
    provisional_total = 0
    overridden_total = 0
    w5_total = 0
    mechanical: list[dict[str, Any]] = []
    w5_prose_by_file: dict[str, list[dict[str, Any]]] = {}
    w5_seen_per_file: dict[str, set[str]] = {}
    open_provisional: list[dict[str, Any]] = []

    for did, rec in decs.items():
        if not isinstance(rec, dict):
            continue
        lc = str(rec.get("lifecycle", "SEALED")).upper()
        tier = str(rec.get("weight_tier", "W3")).upper()
        if lc == "SEALED":
            sealed_total += 1
        elif lc == "PROVISIONAL":
            provisional_total += 1
            open_provisional.append({
                "decision_id": did,
                "canonical_key": rec.get("canonical_key") or did,
                "creator_session": str(rec.get("creator_session") or ""),
                "weight_tier": tier,
                "grace_expires_at": str(rec.get("grace_expires_at") or ""),
                "bound_symbols": list(rec.get("bound_symbols") or []),
                "scenario_short": str(rec.get("scenario") or "")[:180],
            })
            continue
        elif lc == "OVERRIDDEN":
            overridden_total += 1
            continue
        else:
            continue

        if tier == "W5":
            w5_total += 1

        # Skip if formally overridden by another decision carrying evidence_refs
        ov_id = rec.get("overridden_by")
        if ov_id and ov_id in decs and decs[ov_id].get("evidence_refs"):
            continue

        bound = [str(s).strip() for s in (rec.get("bound_symbols") or []) if str(s).strip()]
        files: list[str] = []
        seen_f: set[str] = set()
        for sym in bound:
            fpart = sym.split("::", 1)[0].strip()
            if not fpart:
                continue
            for cand in (fpart, Path(fpart).name):
                if cand and cand not in seen_f:
                    seen_f.add(cand)
                    files.append(cand)

        expr = str(rec.get("invariant_expr") or "").strip()
        if expr:
            mechanical.append({
                "decision_id": did,
                "canonical_key": rec.get("canonical_key") or did,
                "weight_tier": tier,
                "category": str(rec.get("category") or ""),
                "files": files,
                "bound_symbols": bound,
                "invariant_expr": expr,
                "scenario_short": str(rec.get("scenario") or "")[:180],
                "reasoning_short": str(rec.get("reasoning") or "")[:240],
            })
        if tier == "W5":
            for sym in bound:
                fpart = sym.split("::", 1)[0].strip()
                if not fpart or "*" in fpart:
                    continue
                bname = Path(fpart).name
                if not bname or "." not in bname:
                    continue
                seen_ids = w5_seen_per_file.setdefault(bname, set())
                if did in seen_ids:
                    continue
                seen_ids.add(did)
                w5_prose_by_file.setdefault(bname, []).append({
                    "decision_id": did,
                    "canonical_key": rec.get("canonical_key") or did,
                    "category": str(rec.get("category") or ""),
                    "bound_symbols": bound,
                    "scenario": str(rec.get("scenario") or "")[:220],
                    "semantic_invariant": str(rec.get("reasoning") or "")[:260],
                })

    mtime_ms = int(lifecycle_path.stat().st_mtime_ns // 1_000_000)
    return {
        "schema": "semantica_invariants_index_v1",
        "project": project,
        "lifecycle_mtime_ms": mtime_ms,
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "decisions_total": len(decs),
        "sealed_total": sealed_total,
        "provisional_total": provisional_total,
        "overridden_total": overridden_total,
        "w5_total": w5_total,
        "mechanical_invariants": mechanical,
        "w5_prose_by_file": w5_prose_by_file,
        "open_provisional": open_provisional,
    }


def load_project_index(
    project: str,
    *,
    root: Path | None = None,
    force_rebuild: bool = False,
) -> ProjectIndex:
    """Load _invariants_index.json, verifying mtime freshness vs lifecycle_state.json."""
    if not isinstance(project, str) or not re.match(r"^[a-z0-9][a-z0-9_-]{0,63}$", project):
        raise ScsStoreCorruptError(
            "SCS_INVALID_PROJECT_SLUG",
            f"Refusing invalid project slug {project!r} (must match ^[a-z0-9][a-z0-9_-]{{0,63}}$)",
            str(project),
        )
    cg_root = root or get_context_graphs_root()
    pdir = cg_root / project
    lf_path = pdir / "lifecycle_state.json"
    idx_path = pdir / "_invariants_index.json"

    if not lf_path.is_file():
        raise ScsStoreCorruptError(
            "SCS_STORE_MISSING",
            f"Semantica lifecycle_state.json missing for project={project!r} at {lf_path}",
            str(lf_path),
        )

    lf_mtime_ms = int(lf_path.stat().st_mtime_ns // 1_000_000)
    rebuilt = False
    idx_data: dict[str, Any] | None = None

    if not force_rebuild and idx_path.is_file():
        loaded = _read_json_strict(idx_path)
        if (
            loaded.get("schema") == "semantica_invariants_index_v1"
            and loaded.get("project") == project
            and int(loaded.get("lifecycle_mtime_ms", -1)) >= lf_mtime_ms
            and isinstance(loaded.get("mechanical_invariants"), list)
            and isinstance(loaded.get("w5_prose_by_file"), dict)
        ):
            idx_data = loaded

    if idx_data is None:
        idx_data = compile_invariants_index(project, lf_path)
        _atomic_write_json(idx_path, idx_data)
        rebuilt = True

    return ProjectIndex(
        project=project,
        root=cg_root,
        lifecycle_path=lf_path,
        index_path=idx_path,
        lifecycle_mtime_ms=int(idx_data["lifecycle_mtime_ms"]),
        decisions_total=int(idx_data.get("decisions_total", 0)),
        sealed_total=int(idx_data.get("sealed_total", 0)),
        provisional_total=int(idx_data.get("provisional_total", 0)),
        overridden_total=int(idx_data.get("overridden_total", 0)),
        w5_total=int(idx_data.get("w5_total", 0)),
        mechanical_invariants=list(idx_data.get("mechanical_invariants") or []),
        w5_prose_by_file=dict(idx_data.get("w5_prose_by_file") or {}),
        open_provisional=list(idx_data.get("open_provisional") or []),
        rebuilt=rebuilt,
    )


_canvas_app_W5_KEYWORDS = (
    "canvas-app", "pine", "vela", "zoom", "frame", "station", "rail", "backtest",
    "visual", "vil", "reach_mm", "bars", "400", "fable", "legacy", "v1", "sidebar",
    "show_tbl", "label_center", "zfp", "weighted_mit", "clamp", "compass", "pcsf",
)

FAILURE_INDEX_CATS = frozenset({
    "failure_firewall",
    "failure_mechanism",
    "failure_reasoning",
    "failure_archive",
    "visual_verification_failure",
    "visual_delusion_and_e2_clock_template_failure",
    "failure_postmortem_firewall",
})


def validate_invariants_index(idx: ProjectIndex) -> list[dict[str, str]]:
    """Detect malformed single-colon bound_symbols or unparseable compound-and invariant_expr entries."""
    issues: list[dict[str, str]] = []
    for inv in idx.mechanical_invariants:
        did = str(inv.get("decision_id") or "")
        expr = str(inv.get("invariant_expr") or "").strip()
        for sym in inv.get("bound_symbols") or []:
            s = str(sym).strip()
            if ":" in s and "::" not in s and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", s):
                issues.append({
                    "code": "SCS_INDEX_MALFORMED_ENTRY",
                    "decision_id": did,
                    "detail": f"Single-colon bound_symbol {s!r} (expected 'file::symbol')",
                })
        if expr and not expr.startswith(("immutable_path:", "forbids_pattern:", "requires_pattern:", "all_pine_inputs_true:", "contains_symbol:", "numeric_range:")):
            if " and " in expr:
                issues.append({
                    "code": "SCS_INDEX_MALFORMED_ENTRY",
                    "decision_id": did,
                    "detail": f"Unparseable compound-and invariant_expr {expr!r}",
                })
    return issues


def _is_canvas_app_relevant_auth_decision(rec: dict[str, Any]) -> bool:
    """Select authoritative W5/W4 Pine/visual/runtime laws relevant to CanvasApp tool calls."""
    ck = str(rec.get("canonical_key") or "").upper()
    if ck in (
        "FABLE-L-03", "FABLE-L-50X", "FABLE-L-58X", "FABLE-D-105", "FABLE-D-14",
        "FABLE-D-81", "FABLE-LES-01", "FABLE-LES-03", "FABLE-LES-04", "FABLE-LES-06",
        "FABLE-FAIL-03",
    ):
        return True
    blob = " ".join([
        ck,
        str(rec.get("category") or ""),
        str(rec.get("scenario") or ""),
        str(rec.get("invariant_expr") or ""),
        " ".join(str(s) for s in (rec.get("bound_symbols") or [])),
    ]).lower()
    return any(kw in blob for kw in _canvas_app_W5_KEYWORDS)


def compile_canvas_app_firewall_index(
    project: str,
    auth_lifecycle_path: Path,
    failure_lifecycle_path: Path | None,
) -> dict[str, Any]:
    """Compile dual-graph read-only CanvasApp firewall index (fail-closed on corrupt JSON)."""
    auth_st = _read_json_strict(auth_lifecycle_path)
    auth_decs = auth_st.get("decisions")
    if not isinstance(auth_decs, dict):
        raise ScsStoreCorruptError(
            "SCS_STORE_CORRUPT",
            f"Missing or non-dict `decisions` field in {auth_lifecycle_path}",
            str(auth_lifecycle_path),
        )

    auth_pine_w5: list[dict[str, Any]] = []
    for did, rec in auth_decs.items():
        if not isinstance(rec, dict):
            continue
        if str(rec.get("lifecycle", "SEALED")).upper() != "SEALED":
            continue
        tier = str(rec.get("weight_tier", "W3")).upper()
        if tier not in ("W5", "W4"):
            continue
        ov_id = rec.get("overridden_by")
        if ov_id and ov_id in auth_decs and auth_decs[ov_id].get("evidence_refs"):
            continue
        if not _is_canvas_app_relevant_auth_decision(rec):
            continue
        auth_pine_w5.append({
            "decision_id": did,
            "canonical_key": str(rec.get("canonical_key") or did),
            "weight_tier": tier,
            "category": str(rec.get("category") or ""),
            "bound_symbols": [str(s) for s in (rec.get("bound_symbols") or [])],
            "invariant_expr": str(rec.get("invariant_expr") or ""),
            "scenario": str(rec.get("scenario") or "")[:240],
            "semantic_invariant": str(rec.get("reasoning") or "")[:300],
        })

    failure_firewalls: list[dict[str, Any]] = []
    failure_mtime_ms = 0
    if failure_lifecycle_path is not None and failure_lifecycle_path.is_file():
        fail_st = _read_json_strict(failure_lifecycle_path)
        fail_decs = fail_st.get("decisions")
        if not isinstance(fail_decs, dict):
            raise ScsStoreCorruptError(
                "SCS_STORE_CORRUPT",
                f"Missing or non-dict `decisions` field in {failure_lifecycle_path}",
                str(failure_lifecycle_path),
            )
        failure_mtime_ms = int(failure_lifecycle_path.stat().st_mtime_ns // 1_000_000)
        for did, rec in fail_decs.items():
            if not isinstance(rec, dict):
                continue
            if str(rec.get("lifecycle", "SEALED")).upper() != "SEALED":
                continue
            cat = str(rec.get("category") or "").lower()
            if cat not in FAILURE_INDEX_CATS:
                continue
            failure_firewalls.append({
                "decision_id": did,
                "canonical_key": str(rec.get("canonical_key") or did),
                "weight_tier": str(rec.get("weight_tier", "W5")).upper(),
                "category": cat,
                "bound_symbols": [str(s) for s in (rec.get("bound_symbols") or [])],
                "invariant_expr": str(rec.get("invariant_expr") or ""),
                "scenario": str(rec.get("scenario") or "")[:240],
                "semantic_invariant": str(rec.get("outcome") or rec.get("reasoning") or "")[:320],
            })

    # Also ingest diagnostic poisoned-E1 context graph nodes when present beside project
    poison_cg = auth_lifecycle_path.parent.parent / "example-project-poisoned-e1-context" / "context_graph.json"
    if project == "example-app" and poison_cg.is_file():
        try:
            pcg = _read_json_strict(poison_cg)
            for node in pcg.get("nodes") or []:
                if not isinstance(node, dict):
                    continue
                nid = str(node.get("id") or "")
                ntype = str(node.get("type") or "")
                props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
                meta = props.get("metadata") if isinstance(props.get("metadata"), dict) else {}
                label = str(props.get("label") or node.get("label") or nid)
                fline = str(meta.get("file_line") or "")
                summary = str(meta.get("summary") or meta.get("metrics") or meta.get("fleet_impact") or "")
                if ntype in ("PoisonedCommit", "GoldenFailure", "GraphifyCodeNode", "ScsGap"):
                    failure_firewalls.append({
                        "decision_id": nid,
                        "canonical_key": nid,
                        "weight_tier": "W5",
                        "category": f"poisoned_{ntype.lower()}",
                        "bound_symbols": [fline] if fline else [],
                        "invariant_expr": "",
                        "scenario": label[:240],
                        "semantic_invariant": (summary or label)[:320],
                    })
        except ScsStoreCorruptError:
            raise

    auth_mtime_ms = int(auth_lifecycle_path.stat().st_mtime_ns // 1_000_000)
    return {
        "schema": "scs_canvas_app_firewall_index_v1",
        "project": project,
        "failure_project": f"{project}-failures",
        "auth_mtime_ms": auth_mtime_ms,
        "failure_mtime_ms": failure_mtime_ms,
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "auth_pine_w5": auth_pine_w5,
        "failure_firewalls": failure_firewalls,
    }


def load_canvas_app_firewall_index(
    project: str = "example-app",
    *,
    root: Path | None = None,
    force_rebuild: bool = False,
) -> canvas_appFirewallIndex:
    """Load freshness-verified dual-graph CanvasApp index (<1.5ms warm read; fail-closed on corrupt)."""
    if not isinstance(project, str) or not re.match(r"^[a-z0-9][a-z0-9_-]{0,63}$", project):
        raise ScsStoreCorruptError("SCS_INVALID_PROJECT_SLUG", f"Invalid project slug {project!r}", str(project))
    cg_root = root or get_context_graphs_root()
    auth_dir = cg_root / project
    fail_slug = f"{project}-failures"
    fail_dir = cg_root / fail_slug
    auth_lf = auth_dir / "lifecycle_state.json"
    fail_lf = fail_dir / "lifecycle_state.json"
    idx_path = auth_dir / "_canvas_app_firewall_index.json"

    if not auth_lf.is_file():
        raise ScsStoreCorruptError("SCS_STORE_MISSING", f"Missing authoritative store {auth_lf}", str(auth_lf))

    auth_mtime_ms = int(auth_lf.stat().st_mtime_ns // 1_000_000)
    fail_mtime_ms = int(fail_lf.stat().st_mtime_ns // 1_000_000) if fail_lf.is_file() else 0
    idx_data: dict[str, Any] | None = None
    rebuilt = False

    if not force_rebuild and idx_path.is_file():
        loaded = _read_json_strict(idx_path)
        if (
            loaded.get("schema") == "scs_canvas_app_firewall_index_v1"
            and loaded.get("project") == project
            and int(loaded.get("auth_mtime_ms", -1)) >= auth_mtime_ms
            and int(loaded.get("failure_mtime_ms", -1)) >= fail_mtime_ms
            and isinstance(loaded.get("auth_pine_w5"), list)
            and isinstance(loaded.get("failure_firewalls"), list)
        ):
            idx_data = loaded

    if idx_data is None:
        idx_data = compile_canvas_app_firewall_index(project, auth_lf, fail_lf if fail_lf.is_file() else None)
        _atomic_write_json(idx_path, idx_data)
        rebuilt = True

    return canvas_appFirewallIndex(
        project=project,
        failure_project=fail_slug,
        root=cg_root,
        index_path=idx_path,
        auth_mtime_ms=int(idx_data["auth_mtime_ms"]),
        failure_mtime_ms=int(idx_data["failure_mtime_ms"]),
        auth_pine_w5=list(idx_data.get("auth_pine_w5") or []),
        failure_firewalls=list(idx_data.get("failure_firewalls") or []),
        rebuilt=rebuilt,
    )


compile_example_app_firewall_index = compile_canvas_app_firewall_index
load_example_app_firewall_index = load_canvas_app_firewall_index

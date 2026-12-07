"""Semantica Brain-4 Multi-Project Storage & Causal Lifecycle FSM.

Enforces:
  - Strict per-project isolation under Workspace/CONTEXT_GRAPHS/<project>/
  - Mandatory `project` parameter (SEMANTICA_PROJECT_REQUIRED)
  - Causal lifecycle state machine: PROVISIONAL -> SEALED -> OVERRIDDEN
  - Same-session in-place refinement ONLY while PROVISIONAL and within grace_window_hours (3..6h)
  - Hard mutation lock on SEALED / OVERRIDDEN / foreign-session / expired entries
    (SEMANTICA_PINNED_DECISION_LOCKED)
  - Immutable OVERRIDES causal edge with mandatory evidence_refs
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Iterator

CONTEXT_GRAPHS_ROOT = Path(
    os.environ.get(
        "AGY_CONTEXT_GRAPHS_ROOT",
        os.environ.get("AGY_CONTEXT_GRAPHS_ROOT", os.path.expanduser("~/.antigravity-agi/data/context-graphs")),
    )
)
DEFAULT_GRACE_HOURS = float(os.environ.get("SEMANTICA_GRACE_HOURS", "6.0"))
MIN_GRACE_HOURS = 3.0
MAX_GRACE_HOURS = 6.0
VALID_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")

_LOCK = threading.RLock()
_THREAD_HELD_LOCKS = threading.local()


@contextlib.contextmanager
def _cross_process_lock(lock_path: Path) -> Iterator[None]:
    """Thread-reentrant cross-process advisory file lock (`fcntl.flock`) paired with `_LOCK` so
    nested calls (e.g. `check_mutation_allowed -> save_lifecycle` on AUTO_SEAL:GRACE_EXPIRED)
    NEVER self-deadlock on Linux `flock(2)` while cross-process writers serialize cleanly."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    key = str(lock_path.resolve())
    with _LOCK:
        held: dict[str, int] | None = getattr(_THREAD_HELD_LOCKS, "counts", None)
        if held is None:
            held = {}
            _THREAD_HELD_LOCKS.counts = held
        depth = held.get(key, 0)
        if depth > 0:
            held[key] = depth + 1
            try:
                yield
            finally:
                held[key] = depth
            return
        fd = os.open(key, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            held[key] = 1
            try:
                yield
            finally:
                held.pop(key, None)
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)


def _trusted_brain_roots(brain_roots: list[Path] | None = None) -> list[Path]:
    if brain_roots is not None:
        return [Path(r).expanduser() for r in brain_roots]
    roots: list[Path] = []
    env_b = os.environ.get("AGY_BRAIN_ROOT", "").strip()
    if env_b:
        roots.append(Path(env_b).expanduser())
    roots.append(Path.home() / ".gemini" / "antigravity" / "brain")
    roots.append(Path.home() / ".gemini" / "antigravity-cli" / "brain")
    roots.append(Path.home() / ".gemini" / "antigravity-ide" / "brain")
    return roots


def _read_opening_user_step(transcript_path: Path) -> tuple[str, str] | None:
    """Return `(content_norm, timestamp_or_reqid)` for the first USER_INPUT step in a transcript."""
    if not transcript_path.is_file():
        return None
    try:
        with transcript_path.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, raw in enumerate(fh):
                if idx > 40:
                    break
                s = raw.strip()
                if not s:
                    continue
                try:
                    obj = json.loads(s)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                if str(obj.get("type") or "").upper() == "USER_INPUT":
                    content = str(obj.get("content") or "").strip()
                    if len(content) >= 12:
                        ts = str(obj.get("timestamp") or obj.get("created_at") or obj.get("request_id") or "").strip()
                        return (content[:512], ts)
    except Exception:
        return None
    return None


def verify_antigravity_fork_lineage(
    caller_session: str,
    creator_session: str,
    brain_roots: list[Path] | None = None,
) -> bool:
    """Server-side unforgeable verification that `caller_session` is a genuine Antigravity
    conversation fork descended from `creator_session` (reads ONLY trusted on-disk brain dirs;
    NEVER trusts caller-supplied MCP arguments!)."""
    caller = str(caller_session or "").strip()
    creator = str(creator_session or "").strip()
    if not caller or not creator or caller == creator:
        return False
    # Reject path-traversal session IDs
    if any(ch in caller or ch in creator for ch in ("/", "\\", "..")):
        return False

    roots = _trusted_brain_roots(brain_roots)

    def _find_conv_dir(sid: str) -> Path | None:
        for r in roots:
            cand = r / sid
            if cand.is_dir():
                return cand
        return None

    # 1. Explicit on-disk fork metadata chain (max depth 5) written by Antigravity / fork tooling
    cur = caller
    seen: set[str] = {cur}
    for _ in range(5):
        cdir = _find_conv_dir(cur)
        if cdir is None:
            break
        parent_id = ""
        for meta_rel in ("fork_parent.json", ".system_generated/fork_parent.json"):
            mp = cdir / meta_rel
            if mp.is_file():
                try:
                    mobj = json.loads(mp.read_text(encoding="utf-8"))
                    if isinstance(mobj, dict):
                        parent_id = str(mobj.get("parent_conversation_id") or mobj.get("fork_parent_id") or "").strip()
                        break
                except Exception:
                    pass
        if not parent_id or parent_id in seen:
            break
        if parent_id == creator:
            return True
        seen.add(parent_id)
        cur = parent_id

    # 2. Native Antigravity Fork conversation: identical verbatim opening USER_INPUT step on disk
    caller_dir = _find_conv_dir(caller)
    creator_dir = _find_conv_dir(creator)
    if caller_dir is not None and creator_dir is not None:
        c_step = _read_opening_user_step(caller_dir / ".system_generated" / "logs" / "transcript.jsonl")
        p_step = _read_opening_user_step(creator_dir / ".system_generated" / "logs" / "transcript.jsonl")
        if c_step is not None and p_step is not None and c_step[0] == p_step[0]:
            # If both carry timestamps/request_ids, they MUST also match identically
            if c_step[1] and p_step[1] and c_step[1] != p_step[1]:
                return False
            return True
    return False


class SemanticaRefusal(Exception):
    """Loud, named refusal — never silently degrades."""

    def __init__(self, token: str, detail: str, extra: dict[str, Any] | None = None):
        super().__init__(f"{token}: {detail}")
        self.token = token
        self.detail = detail
        self.extra = extra or {}

    def to_dict(self) -> dict[str, Any]:
        out = {"ok": False, "error": self.token, "detail": self.detail}
        out.update(self.extra)
        return out


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso_now() -> str:
    return utcnow().isoformat()


def parse_iso(ts: str) -> dt.datetime:
    val = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if val.tzinfo is None:
        val = val.replace(tzinfo=dt.timezone.utc)
    return val


def normalize_project(project: str | None) -> str:
    raw = str(project or "").strip().lower().replace(" ", "-")
    if not raw:
        raise SemanticaRefusal(
            "SEMANTICA_PROJECT_REQUIRED",
            "Every Semantica context-graph operation must specify `project` (zero cross-project pollution).",
        )
    if not VALID_SLUG_RE.match(raw):
        raise SemanticaRefusal(
            "SEMANTICA_INVALID_PROJECT_SLUG",
            f"Invalid project slug {project!r}; expected [a-z0-9][a-z0-9_-]{{1,63}}.",
        )
    return raw


FAILURE_GRAPH_SUFFIX = "-failures"


def infer_graph_role(slug: str) -> tuple[str, str | None]:
    """Return (graph_role, parent_project) for a normalized Semantica graph slug.

    Failure causal-chain graphs live strictly in `<project>-failures` so negative
    postmortem reasoning NEVER pollutes `<project>`'s authoritative context graph,
    while remaining linked at the project level.
    """
    norm = normalize_project(slug)
    if norm.endswith(FAILURE_GRAPH_SUFFIX) and len(norm) > len(FAILURE_GRAPH_SUFFIX):
        return "failure_postmortem", norm[: -len(FAILURE_GRAPH_SUFFIX)]
    return "authoritative", None


def linked_failure_slug(slug: str) -> str:
    norm = normalize_project(slug)
    role, parent = infer_graph_role(norm)
    base = parent if role == "failure_postmortem" and parent else norm
    return f"{base}{FAILURE_GRAPH_SUFFIX}"


def project_paths(project: str) -> dict[str, Path]:
    slug = normalize_project(project)
    pdir = CONTEXT_GRAPHS_ROOT / slug
    return {
        "dir": pdir,
        "graph": pdir / "context_graph.json",
        "lifecycle": pdir / "lifecycle_state.json",
        "invariants_index": pdir / "_invariants_index.json",
        "registry": CONTEXT_GRAPHS_ROOT / "_registry.json",
    }


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_lifecycle(project: str) -> dict[str, Any]:
    paths = project_paths(project)
    lf = paths["lifecycle"]
    if not lf.is_file():
        return {"project": normalize_project(project), "version": 1, "decisions": {}}
    try:
        data = json.loads(lf.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("decisions"), dict):
            raise ValueError("malformed lifecycle_state.json")
        return data
    except Exception as exc:
        raise SemanticaRefusal(
            "SEMANTICA_STORE_CORRUPT",
            f"Refusing to overwrite corrupt lifecycle state at {lf}: {exc}",
        ) from exc


def build_invariants_index(project: str, state: dict[str, Any]) -> dict[str, Any]:
    """Compile lightweight <30KB _invariants_index.json from lifecycle_state for <6ms hook reads."""
    paths = project_paths(project)
    slug = normalize_project(project)
    decs: dict[str, Any] = state.get("decisions", {}) if isinstance(state, dict) else {}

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

        # Active SEALED decision only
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

    lf_path = paths["lifecycle"]
    mtime_ms = int(lf_path.stat().st_mtime_ns // 1_000_000) if lf_path.is_file() else int(utcnow().timestamp() * 1000)
    graph_role, parent_project = infer_graph_role(slug)
    return {
        "schema": "semantica_invariants_index_v1",
        "project": slug,
        "graph_role": graph_role,
        "parent_project": parent_project,
        "linked_failure_graph": None if graph_role == "failure_postmortem" else linked_failure_slug(slug),
        "lifecycle_mtime_ms": mtime_ms,
        "updated_at": iso_now(),
        "decisions_total": len(decs),
        "sealed_total": sealed_total,
        "provisional_total": provisional_total,
        "overridden_total": overridden_total,
        "w5_total": w5_total,
        "mechanical_invariants": mechanical,
        "w5_prose_by_file": w5_prose_by_file,
        "open_provisional": open_provisional,
    }


def refresh_invariants_index(project: str, state: dict[str, Any] | None = None) -> dict[str, Any]:
    with _LOCK:
        slug = normalize_project(project)
        paths = project_paths(slug)
        st = state if state is not None else load_lifecycle(slug)
        idx = build_invariants_index(slug, st)
        try:
            atomic_write_json(paths["invariants_index"], idx)
        except Exception as exc:
            raise SemanticaRefusal(
                "SEMANTICA_INDEX_WRITE_FAILED",
                f"Failed to write atomic invariants index at {paths['invariants_index']}: {exc}",
            ) from exc
        return idx


def save_lifecycle(project: str, state: dict[str, Any]) -> None:
    paths = project_paths(project)
    with _cross_process_lock(paths["dir"] / ".lifecycle.lock"):
        state["updated_at"] = iso_now()
        atomic_write_json(paths["lifecycle"], state)
        refresh_invariants_index(project, state)
        refresh_registry(project, state)


def refresh_registry(project: str, state: dict[str, Any] | None = None) -> dict[str, Any]:
    paths = project_paths(project)
    with _cross_process_lock(paths["registry"].parent / ".registry.lock"):
        slug = normalize_project(project)
        reg_path = paths["registry"]
        reg: dict[str, Any] = {"updated_at": iso_now(), "projects": {}}
        if reg_path.is_file():
            try:
                loaded = json.loads(reg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("projects"), dict):
                    reg = loaded
            except Exception:
                pass
        st = state if state is not None else load_lifecycle(slug)
        decs = st.get("decisions", {})
        counts = {"PROVISIONAL": 0, "SEALED": 0, "OVERRIDDEN": 0}
        for rec in decs.values():
            lc = str(rec.get("lifecycle", "SEALED"))
            counts[lc] = counts.get(lc, 0) + 1
        reg["updated_at"] = iso_now()
        graph_role, parent_project = infer_graph_role(slug)
        fail_slug = linked_failure_slug(slug)
        fail_exists = (CONTEXT_GRAPHS_ROOT / fail_slug / "context_graph.json").is_file()
        reg["projects"][slug] = {
            "project": slug,
            "graph_role": graph_role,
            "parent_project": parent_project,
            "linked_failure_graph": (fail_slug if (graph_role == "authoritative" and fail_exists) else None),
            "graph_path": str(paths["graph"]),
            "lifecycle_path": str(paths["lifecycle"]),
            "updated_at": iso_now(),
            "decisions_total": len(decs),
            "counts": counts,
        }
        if graph_role == "failure_postmortem" and parent_project and parent_project in reg["projects"]:
            reg["projects"][parent_project]["linked_failure_graph"] = slug
        atomic_write_json(reg_path, reg)
        return reg


def list_projects() -> list[dict[str, Any]]:
    CONTEXT_GRAPHS_ROOT.mkdir(parents=True, exist_ok=True)
    out: list[dict[str, Any]] = []
    for pdir in sorted(CONTEXT_GRAPHS_ROOT.iterdir()):
        if not pdir.is_dir() or pdir.name.startswith(".") or pdir.name.startswith("_"):
            continue
        gpath = pdir / "context_graph.json"
        lpath = pdir / "lifecycle_state.json"
        counts = {"PROVISIONAL": 0, "SEALED": 0, "OVERRIDDEN": 0}
        total = 0
        if lpath.is_file():
            try:
                st = json.loads(lpath.read_text(encoding="utf-8"))
                decs = st.get("decisions", {})
                total = len(decs)
                for rec in decs.values():
                    lc = str(rec.get("lifecycle", "SEALED"))
                    counts[lc] = counts.get(lc, 0) + 1
            except Exception:
                pass
        nodes_count = 0
        edges_count = 0
        if gpath.is_file():
            try:
                gd = json.loads(gpath.read_text(encoding="utf-8"))
                nodes_count = len(gd.get("nodes", []))
                edges_count = len(gd.get("edges", gd.get("links", [])))
            except Exception:
                pass
        graph_role, parent_project = infer_graph_role(pdir.name)
        fail_slug = linked_failure_slug(pdir.name)
        fail_exists = (CONTEXT_GRAPHS_ROOT / fail_slug / "context_graph.json").is_file()
        out.append({
            "project": pdir.name,
            "graph_role": graph_role,
            "parent_project": parent_project,
            "linked_failure_graph": (fail_slug if (graph_role == "authoritative" and fail_exists) else None),
            "graph_path": str(gpath),
            "graph_exists": gpath.is_file(),
            "nodes": nodes_count,
            "edges": edges_count,
            "decisions_total": total,
            "lifecycle_counts": counts,
        })
    return out


def clamp_grace_hours(raw: float | None) -> float:
    if raw is None:
        return DEFAULT_GRACE_HOURS
    return max(MIN_GRACE_HOURS, min(MAX_GRACE_HOURS, float(raw)))


def register_decision_lifecycle(
    project: str,
    decision_id: str,
    *,
    creator_session: str,
    category: str,
    scenario: str,
    reasoning: str,
    outcome: str,
    confidence: float,
    weight_tier: str = "W3",
    lifecycle: str = "PROVISIONAL",
    grace_hours: float | None = None,
    bound_symbols: list[str] | None = None,
    invariant_expr: str = "",
    rejected_alternatives: list[str] | None = None,
    evidence_refs: list[str] | None = None,
    overrides_target: str | None = None,
    source_layer: str = "build-session",
) -> dict[str, Any]:
    paths = project_paths(project)
    with _cross_process_lock(paths["dir"] / ".lifecycle.lock"):
        st = load_lifecycle(project)
        now = utcnow()
        gh = clamp_grace_hours(grace_hours)
        rec = {
            "decision_id": decision_id,
            "project": normalize_project(project),
            "lifecycle": lifecycle,
            "weight_tier": weight_tier,
            "source_layer": source_layer,
            "creator_session": creator_session,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "grace_window_hours": gh,
            "grace_expires_at": (now + dt.timedelta(hours=gh)).isoformat(),
            "category": category,
            "scenario": scenario,
            "reasoning": reasoning,
            "outcome": outcome,
            "confidence": float(confidence),
            "bound_symbols": list(bound_symbols or []),
            "invariant_expr": str(invariant_expr or "").strip(),
            "rejected_alternatives": list(rejected_alternatives or []),
            "evidence_refs": list(evidence_refs or []),
            "overrides_target": overrides_target,
            "overridden_by": None,
            "provenance_log": [
                {
                    "ts": now.isoformat(),
                    "action": f"CREATE:{lifecycle}",
                    "session": creator_session,
                    "evidence_refs": list(evidence_refs or []),
                }
            ],
        }
        st["decisions"][decision_id] = rec
        save_lifecycle(project, st)
        return rec


def check_mutation_allowed(
    project: str,
    decision_id: str,
    caller_session: str,
    now_override: dt.datetime | None = None,
    allow_verified_fork_lineage: bool = True,
    brain_roots: list[Path] | None = None,
) -> dict[str, Any]:
    """Causal FSM mutation guard — fails closed with loud refusal tokens.

    EpochSeal v7.0 T3b: Never trusts caller-supplied lineage args. Fork refinement of an
    active `PROVISIONAL` decision within its 3-6h grace window is permitted ONLY when
    `verify_antigravity_fork_lineage(caller_session, creator)` proves on-disk descent in
    trusted Antigravity brain directories. `SEALED` and `OVERRIDDEN` stay unconditionally locked.
    """
    paths = project_paths(project)
    with _cross_process_lock(paths["dir"] / ".lifecycle.lock"):
        st = load_lifecycle(project)
        rec = st["decisions"].get(decision_id)
        if rec is None:
            raise SemanticaRefusal(
                "SEMANTICA_DECISION_NOT_FOUND",
                f"Decision {decision_id!r} does not exist in project {project!r}.",
            )
        lc = rec.get("lifecycle", "SEALED")
        if lc in ("SEALED", "OVERRIDDEN"):
            raise SemanticaRefusal(
                "SEMANTICA_PINNED_DECISION_LOCKED",
                f"Decision {decision_id!r} is {lc} and immutable. Record an explicit OVERRIDES decision with evidence_refs instead.",
                {"decision_id": decision_id, "lifecycle": lc},
            )
        creator = str(rec.get("creator_session") or "")
        same_session = bool(caller_session and creator and caller_session == creator)
        verified_fork = bool(
            not same_session
            and allow_verified_fork_lineage
            and caller_session
            and creator
            and verify_antigravity_fork_lineage(caller_session, creator, brain_roots=brain_roots)
        )
        if not (same_session or verified_fork):
            raise SemanticaRefusal(
                "SEMANTICA_FOREIGN_SESSION_MUTATION_REFUSED",
                f"Decision {decision_id!r} belongs to session {creator!r}; caller {caller_session!r} cannot mutate it in place.",
                {"decision_id": decision_id, "creator_session": creator},
            )
        now = now_override or utcnow()
        exp = parse_iso(rec["grace_expires_at"])
        if now > exp:
            # Auto-seal expired provisional entry so lock sticks permanently.
            rec["lifecycle"] = "SEALED"
            rec["updated_at"] = now.isoformat()
            rec.setdefault("provenance_log", []).append({
                "ts": now.isoformat(),
                "action": "AUTO_SEAL:GRACE_EXPIRED",
                "session": caller_session,
            })
            save_lifecycle(project, st)
            raise SemanticaRefusal(
                "SEMANTICA_GRACE_WINDOW_EXPIRED_LOCKED",
                f"Decision {decision_id!r} exceeded its {rec.get('grace_window_hours')}h provisional grace window and is now SEALED.",
                {"decision_id": decision_id, "lifecycle": "SEALED"},
            )
        return rec


assert_can_refine = check_mutation_allowed


def mark_overridden(
    project: str,
    target_id: str,
    new_decision_id: str,
    caller_session: str,
    rationale: str,
    evidence_refs: list[str],
) -> dict[str, Any]:
    paths = project_paths(project)
    with _cross_process_lock(paths["dir"] / ".lifecycle.lock"):
        if not evidence_refs:
            raise SemanticaRefusal(
                "SEMANTICA_OVERRIDE_EVIDENCE_REQUIRED",
                "override_decision requires non-empty evidence_refs proving why the prior decision is superseded.",
            )
        st = load_lifecycle(project)
        target = st["decisions"].get(target_id)
        if target is None:
            raise SemanticaRefusal(
                "SEMANTICA_DECISION_NOT_FOUND",
                f"Target decision {target_id!r} not found in project {project!r}.",
            )
        now = iso_now()
        target["lifecycle"] = "OVERRIDDEN"
        target["overridden_by"] = new_decision_id
        target["updated_at"] = now
        target.setdefault("provenance_log", []).append({
            "ts": now,
            "action": f"OVERRIDDEN_BY:{new_decision_id}",
            "session": caller_session,
            "rationale": rationale,
            "evidence_refs": list(evidence_refs),
        })
        save_lifecycle(project, st)
        return target


def seal_provisional_decisions(
    project: str,
    decision_ids: list[str] | None = None,
    *,
    session_filter: str | None = None,
    auditor_note: str = "stop-hook-audit-pass",
) -> dict[str, Any]:
    paths = project_paths(project)
    with _cross_process_lock(paths["dir"] / ".lifecycle.lock"):
        st = load_lifecycle(project)
        now = iso_now()
        sealed: list[str] = []
        skipped: list[str] = []
        for did, rec in st["decisions"].items():
            if decision_ids is not None and did not in decision_ids:
                continue
            if session_filter and rec.get("creator_session") != session_filter:
                continue
            if rec.get("lifecycle") == "PROVISIONAL":
                rec["lifecycle"] = "SEALED"
                rec["updated_at"] = now
                rec.setdefault("provenance_log", []).append({
                    "ts": now,
                    "action": "SEAL",
                    "note": auditor_note,
                })
                sealed.append(did)
            else:
                skipped.append(did)
        save_lifecycle(project, st)
        return {"ok": True, "project": normalize_project(project), "sealed": sealed, "skipped": skipped}

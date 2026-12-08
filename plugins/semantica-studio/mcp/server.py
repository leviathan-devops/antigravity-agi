#!/usr/bin/env python3
"""Antigravity Multi-Project Semantica Context-Graph MCP Server (JSON-RPC 2.0 stdio).

Wraps upstream `semantica_mcp` (22 native tools, when `semantica` is installed) plus a
zero-dependency JSON-backed fallback ContextGraph so governance tools always boot cleanly:
  1. Mandatory `project` isolation -> <AGY_CONTEXT_GRAPHS_ROOT>/<project>/context_graph.json
  2. Causal `PROVISIONAL -> SEALED -> OVERRIDDEN` mutation state machine (lifecycle.py)
  3. First-class governance tools:
       - semantica_list_projects
       - semantica_record_decision  (provisional w/ 3-6h grace, bound_symbols, invariant_expr, PROV-O)
       - semantica_refine_decision  (same-session provisional only; hard-blocks SEALED/foreign/expired)
       - semantica_override_decision (immutable OVERRIDES causal edge + mandatory evidence_refs)
       - semantica_seal_decisions   (graduates verified PROVISIONAL -> SEALED)
       - semantica_list_decisions   (structured inspection with lifecycle filter)
  4. All upstream Semantica tools prefixed `semantica_*` routed strictly to the named project.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import sys
import threading
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

# Ensure sibling lifecycle.py is importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

import lifecycle as LC  # noqa: E402

try:
    from semantica.context import ContextGraph  # noqa: E402
    from semantica_mcp.mcp import session as upstream_session  # noqa: E402
    from semantica_mcp.mcp.tools import TOOL_DEFINITIONS as UPSTREAM_TOOLS  # noqa: E402
    HAS_UPSTREAM_SEMANTICA = True
except ImportError:
    HAS_UPSTREAM_SEMANTICA = False

    class ContextGraph:  # type: ignore[no-redef]
        """Lightweight stdlib JSON ContextGraph fallback when optional PyPI `semantica` is not installed."""

        def __init__(self, advanced_analytics: bool = True) -> None:
            self.nodes: dict[str, dict[str, Any]] = {}
            self.edges: list[dict[str, Any]] = []
            self.decisions: dict[str, dict[str, Any]] = {}

        def load_from_file(self, path: str) -> None:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.nodes = dict(raw.get("nodes") or {})
                self.edges = list(raw.get("edges") or [])
                self.decisions = dict(raw.get("decisions") or {})

        def save_to_file(self, path: str) -> None:
            Path(path).write_text(
                json.dumps({"nodes": self.nodes, "edges": self.edges, "decisions": self.decisions}, indent=2) + "\n",
                encoding="utf-8",
            )

        def record_decision(self, **kwargs: Any) -> str:
            did = str(kwargs.get("decision_id") or f"dec-{uuid.uuid4().hex[:12]}")
            self.decisions[did] = {"id": did, **kwargs}
            self.nodes[did] = {"id": did, "type": "Decision", "properties": dict(kwargs)}
            return did

        def add_node(self, node_id: str, node_type: str = "Entity", properties: dict[str, Any] | None = None, **kw: Any) -> str:
            self.nodes[node_id] = {"id": node_id, "type": node_type, "properties": {**(properties or {}), **kw}}
            return node_id

        def add_edge(self, source_id: str, target_id: str, edge_type: str = "RELATED_TO", properties: dict[str, Any] | None = None, **kw: Any) -> None:
            self.edges.append({"source": source_id, "target": target_id, "type": edge_type, "properties": {**(properties or {}), **kw}})

        def link_decisions(self, source_id: str, target_id: str, relation: str = "OVERRIDES", **kw: Any) -> None:
            self.add_edge(source_id, target_id, edge_type=relation, properties=kw)

        def state_at(self, timestamp: str = "") -> dict[str, Any]:
            return {"timestamp": timestamp, "nodes": list(self.nodes.values()), "edges": list(self.edges)}

        def find_nodes(self, **kwargs: Any) -> list[dict[str, Any]]:
            return list(self.nodes.values())

        def get_neighbors(self, node_id: str, **kwargs: Any) -> list[dict[str, Any]]:
            out = []
            for e in self.edges:
                if e.get("source") == node_id and e.get("target") in self.nodes:
                    out.append(self.nodes[e["target"]])
                elif e.get("target") == node_id and e.get("source") in self.nodes:
                    out.append(self.nodes[e["source"]])
            return out

    upstream_session = SimpleNamespace(_graph=None, _load_ok=False)  # type: ignore[assignment]
    UPSTREAM_TOOLS: list[dict[str, Any]] = []  # type: ignore[no-redef]

logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(name)s %(levelname)s %(message)s")
log = logging.getLogger("antigravity.semantica.mcp")

_DISPATCH_LOCK = threading.RLock()
_PROJECT_GRAPHS: dict[str, tuple[float, ContextGraph]] = {}


def _load_or_init_project_graph(project: str) -> tuple[ContextGraph, Path]:
    paths = LC.project_paths(project)
    paths["dir"].mkdir(parents=True, exist_ok=True)
    gpath = paths["graph"]
    mtime = gpath.stat().st_mtime if gpath.is_file() else -1.0
    cached = _PROJECT_GRAPHS.get(project)
    if cached is not None and cached[0] == mtime:
        return cached[1], gpath

    g = ContextGraph(advanced_analytics=True)
    if gpath.is_file():
        try:
            g.load_from_file(str(gpath))
        except Exception as exc:
            raise LC.SemanticaRefusal(
                "SEMANTICA_STORE_CORRUPT",
                f"Failed to load {gpath}: {exc}. Persistence blocked to prevent overwriting.",
            ) from exc
    _PROJECT_GRAPHS[project] = (mtime, g)
    return g, gpath


def _persist_project_graph(project: str, graph: ContextGraph, gpath: Path) -> None:
    gpath.parent.mkdir(parents=True, exist_ok=True)
    tmp = gpath.with_suffix(f".json.tmp.{os.getpid()}")
    graph.save_to_file(str(tmp))
    os.replace(tmp, gpath)
    _PROJECT_GRAPHS[project] = (gpath.stat().st_mtime, graph)


def _bind_upstream_session(project: str) -> tuple[ContextGraph, Path]:
    graph, gpath = _load_or_init_project_graph(project)
    os.environ["SEMANTICA_KG_PATH"] = str(gpath)
    os.environ["SEMANTICA_KG_AUTO_RELOAD"] = "false"
    upstream_session._graph = graph
    upstream_session._load_ok = True
    return graph, gpath


def _resolve_session_id(args: dict[str, Any]) -> str:
    return (
        str(args.get("session_id") or "").strip()
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
        or "local-session"
    )


def _handle_list_projects(_args: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "root": str(LC.CONTEXT_GRAPHS_ROOT), "projects": LC.list_projects()}


def _handle_record_decision(args: dict[str, Any]) -> dict[str, Any]:
    project = LC.normalize_project(args.get("project"))
    for req in ("category", "scenario", "reasoning", "outcome", "confidence"):
        if req not in args or args[req] is None or str(args[req]).strip() == "":
            raise LC.SemanticaRefusal("SEMANTICA_BAD_ARGS", f"Missing required field: {req}")

    caller_session = _resolve_session_id(args)
    weight_tier = str(args.get("weight_tier") or "W3").upper()
    if weight_tier not in ("W5", "W4", "W3"):
        raise LC.SemanticaRefusal("SEMANTICA_BAD_WEIGHT_TIER", f"weight_tier must be W5/W4/W3, got {weight_tier!r}")

    lifecycle_mode = str(args.get("lifecycle") or "PROVISIONAL").upper()
    if lifecycle_mode not in ("PROVISIONAL", "SEALED"):
        raise LC.SemanticaRefusal("SEMANTICA_BAD_LIFECYCLE", f"lifecycle must be PROVISIONAL or SEALED, got {lifecycle_mode!r}")

    bound_symbols = list(args.get("bound_symbols") or [])
    invariant_expr = str(args.get("invariant_expr") or "").strip()
    rejected_alts = list(args.get("rejected_alternatives") or [])
    evidence_refs = list(args.get("evidence_refs") or [])
    entities = list(args.get("entities") or [])
    for sym in bound_symbols:
        if sym not in entities:
            entities.append(sym)

    with _DISPATCH_LOCK:
        graph, gpath = _bind_upstream_session(project)
        enriched_reasoning = str(args["reasoning"])
        if invariant_expr:
            enriched_reasoning += f"\n[INVARIANT] {invariant_expr}"
        if rejected_alts:
            enriched_reasoning += "\n[REJECTED_ALTERNATIVES] " + "; ".join(str(x) for x in rejected_alts)
        if evidence_refs:
            enriched_reasoning += "\n[EVIDENCE] " + ", ".join(str(x) for x in evidence_refs)

        decision_id = graph.record_decision(
            category=str(args["category"]),
            scenario=str(args["scenario"]),
            reasoning=enriched_reasoning,
            outcome=str(args["outcome"]),
            confidence=float(args["confidence"]),
            entities=entities,
            decision_maker=str(args.get("decision_maker") or caller_session),
            valid_from=args.get("valid_from"),
            valid_until=args.get("valid_until"),
        )
        # Attach structured metadata directly onto the node so Explorer & Git-Diff Gate see it natively
        node = graph.nodes.get(decision_id) if hasattr(graph, "nodes") and isinstance(graph.nodes, dict) else None
        if node is not None and hasattr(node, "metadata") and isinstance(node.metadata, dict):
            node.metadata.update({
                "project": project,
                "lifecycle": lifecycle_mode,
                "weight_tier": weight_tier,
                "creator_session": caller_session,
                "bound_symbols": bound_symbols,
                "invariant_expr": invariant_expr,
                "rejected_alternatives": rejected_alts,
                "evidence_refs": evidence_refs,
                "source_layer": str(args.get("source_layer") or "build-session"),
            })
        elif node is not None and isinstance(node, dict):
            node.setdefault("metadata", {}).update({
                "project": project,
                "lifecycle": lifecycle_mode,
                "weight_tier": weight_tier,
                "creator_session": caller_session,
                "bound_symbols": bound_symbols,
                "invariant_expr": invariant_expr,
                "rejected_alternatives": rejected_alts,
                "evidence_refs": evidence_refs,
                "source_layer": str(args.get("source_layer") or "build-session"),
            })

        _persist_project_graph(project, graph, gpath)
        rec = LC.register_decision_lifecycle(
            project,
            decision_id,
            creator_session=caller_session,
            category=str(args["category"]),
            scenario=str(args["scenario"]),
            reasoning=str(args["reasoning"]),
            outcome=str(args["outcome"]),
            confidence=float(args["confidence"]),
            weight_tier=weight_tier,
            lifecycle=lifecycle_mode,
            grace_hours=args.get("grace_hours"),
            bound_symbols=bound_symbols,
            invariant_expr=invariant_expr,
            rejected_alternatives=rejected_alts,
            evidence_refs=evidence_refs,
            source_layer=str(args.get("source_layer") or "build-session"),
        )
        return {"ok": True, "project": project, "decision_id": decision_id, "lifecycle_record": rec}


def _handle_refine_decision(args: dict[str, Any]) -> dict[str, Any]:
    project = LC.normalize_project(args.get("project"))
    decision_id = str(args.get("decision_id") or "").strip()
    if not decision_id:
        raise LC.SemanticaRefusal("SEMANTICA_BAD_ARGS", "decision_id is required")
    caller_session = _resolve_session_id(args)

    with _DISPATCH_LOCK, LC._cross_process_lock(LC.project_paths(project)["dir"] / ".lifecycle.lock"):
        # Hard causal FSM guard (blocks SEALED, OVERRIDDEN, foreign session, or >grace_window_hours;
        # fork lineage is verified strictly server-side from on-disk Antigravity brain transcripts — NEVER caller args!)
        rec = LC.check_mutation_allowed(
            project,
            decision_id,
            caller_session,
            allow_verified_fork_lineage=True,
        )
        st = LC.load_lifecycle(project)
        cur = st["decisions"][decision_id]

        for k in ("scenario", "reasoning", "outcome", "invariant_expr", "weight_tier", "category"):
            if k in args and args[k] is not None:
                cur[k] = args[k]
        if "confidence" in args and args["confidence"] is not None:
            cur["confidence"] = float(args["confidence"])
        for lk in ("bound_symbols", "rejected_alternatives", "evidence_refs"):
            if lk in args and args[lk] is not None:
                cur[lk] = list(args[lk])

        cur["updated_at"] = LC.iso_now()
        cur.setdefault("provenance_log", []).append({
            "ts": cur["updated_at"],
            "action": "REFINE_IN_PLACE",
            "session": caller_session,
            "fields": sorted(k for k in args.keys() if k not in ("project", "decision_id", "session_id")),
        })

        graph, gpath = _bind_upstream_session(project)
        node = graph.nodes.get(decision_id) if hasattr(graph, "nodes") and isinstance(graph.nodes, dict) else None
        if node is not None:
            meta = node.metadata if hasattr(node, "metadata") else (node.setdefault("metadata", {}) if isinstance(node, dict) else None)
            if isinstance(meta, dict):
                meta.update({
                    "scenario": cur["scenario"],
                    "reasoning": cur["reasoning"],
                    "outcome": cur["outcome"],
                    "confidence": cur["confidence"],
                    "bound_symbols": cur["bound_symbols"],
                    "invariant_expr": cur["invariant_expr"],
                    "rejected_alternatives": cur["rejected_alternatives"],
                    "evidence_refs": cur["evidence_refs"],
                })
        _persist_project_graph(project, graph, gpath)
        LC.save_lifecycle(project, st)
        return {"ok": True, "project": project, "decision_id": decision_id, "refined": cur}


def _handle_override_decision(args: dict[str, Any]) -> dict[str, Any]:
    project = LC.normalize_project(args.get("project"))
    target_id = str(args.get("target_decision_id") or "").strip()
    if not target_id:
        raise LC.SemanticaRefusal("SEMANTICA_BAD_ARGS", "target_decision_id is required")
    evidence_refs = list(args.get("evidence_refs") or [])
    if not evidence_refs:
        raise LC.SemanticaRefusal(
            "SEMANTICA_OVERRIDE_EVIDENCE_REQUIRED",
            "Overriding a decision requires non-empty evidence_refs (commit SHA, test receipt, or benchmark log).",
        )
    caller_session = _resolve_session_id(args)

    with _DISPATCH_LOCK:
        st = LC.load_lifecycle(project)
        if target_id not in st["decisions"]:
            raise LC.SemanticaRefusal("SEMANTICA_DECISION_NOT_FOUND", f"target_decision_id {target_id!r} not found")
        target = st["decisions"][target_id]

        new_args = {
            "project": project,
            "session_id": caller_session,
            "category": args.get("category") or target.get("category") or "override",
            "scenario": args.get("scenario") or f"Override of {target_id}: {target.get('scenario', '')}",
            "reasoning": args.get("reasoning") or args.get("rationale") or "",
            "outcome": args.get("outcome") or "OVERRIDE_APPLIED",
            "confidence": float(args.get("confidence", 0.9)),
            "weight_tier": args.get("weight_tier") or target.get("weight_tier") or "W4",
            "lifecycle": "SEALED",
            "bound_symbols": args.get("bound_symbols") if args.get("bound_symbols") is not None else target.get("bound_symbols", []),
            "invariant_expr": args.get("invariant_expr") if args.get("invariant_expr") is not None else "",
            "rejected_alternatives": [f"Prior decision {target_id}: {target.get('outcome', '')}"],
            "evidence_refs": evidence_refs,
            "source_layer": "explicit-override",
        }
        if not str(new_args["reasoning"]).strip():
            raise LC.SemanticaRefusal("SEMANTICA_BAD_ARGS", "reasoning/rationale is required for override_decision")

        created = _handle_record_decision(new_args)
        new_id = created["decision_id"]

        # Link new_id --[OVERRIDES]--> target_id in Semantica ContextGraph
        graph, gpath = _bind_upstream_session(project)
        try:
            graph.add_causal_relationship(new_id, target_id, "OVERRIDES")
        except Exception:
            if hasattr(graph, "add_edge"):
                graph.add_edge(new_id, target_id, edge_type="OVERRIDES")
        _persist_project_graph(project, graph, gpath)

        # Stamp overrides_target on new node & mark prior target OVERRIDDEN
        st2 = LC.load_lifecycle(project)
        st2["decisions"][new_id]["overrides_target"] = target_id
        LC.save_lifecycle(project, st2)
        updated_target = LC.mark_overridden(project, target_id, new_id, caller_session, str(new_args["reasoning"]), evidence_refs)
        return {
            "ok": True,
            "project": project,
            "new_decision_id": new_id,
            "overridden_target_id": target_id,
            "edge": f"{new_id} --[OVERRIDES]--> {target_id}",
            "target_state": updated_target["lifecycle"],
        }


def _handle_seal_decisions(args: dict[str, Any]) -> dict[str, Any]:
    project = LC.normalize_project(args.get("project"))
    dids = args.get("decision_ids")
    sess = args.get("session_filter")
    note = str(args.get("auditor_note") or "manual-or-stop-seal")
    with _DISPATCH_LOCK:
        res = LC.seal_provisional_decisions(project, dids, session_filter=sess, auditor_note=note)
        # Sync lifecycle="SEALED" onto graph.json metadata too
        graph, gpath = _bind_upstream_session(project)
        for did in res["sealed"]:
            node = graph.nodes.get(did) if hasattr(graph, "nodes") and isinstance(graph.nodes, dict) else None
            if node is not None:
                meta = node.metadata if hasattr(node, "metadata") else (node.setdefault("metadata", {}) if isinstance(node, dict) else None)
                if isinstance(meta, dict):
                    meta["lifecycle"] = "SEALED"
        if res["sealed"]:
            _persist_project_graph(project, graph, gpath)
        return res


def _handle_list_decisions(args: dict[str, Any]) -> dict[str, Any]:
    project = LC.normalize_project(args.get("project"))
    lc_filter = str(args.get("lifecycle") or "").upper()
    cat_filter = str(args.get("category") or "").lower()
    st = LC.load_lifecycle(project)
    items = []
    for rec in st.get("decisions", {}).values():
        if lc_filter and str(rec.get("lifecycle", "")).upper() != lc_filter:
            continue
        if cat_filter and cat_filter not in str(rec.get("category", "")).lower():
            continue
        items.append(rec)
    return {"ok": True, "project": project, "count": len(items), "decisions": items}


def _handle_detect_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    """MCP Verb 28: Upstream ConflictDetector + bound-symbol invariant conflict analysis."""
    from semantica.conflicts.conflict_detector import ConflictDetector

    project = LC.normalize_project(args.get("project"))
    prop_filter = str(args.get("property_name") or "invariant_expr").strip()
    include_overridden = bool(args.get("include_overridden", False))
    st = LC.load_lifecycle(project)
    decs = st.get("decisions", {})

    detector = ConflictDetector()
    entities_for_detector: list[dict[str, Any]] = []
    sym_groups: dict[str, list[dict[str, Any]]] = {}

    for did, rec in decs.items():
        if not isinstance(rec, dict):
            continue
        lc = str(rec.get("lifecycle", "SEALED")).upper()
        if lc == "OVERRIDDEN" and not include_overridden:
            continue
        inv = str(rec.get("invariant_expr") or "").strip()
        prop_val = str(rec.get(prop_filter) or "").strip()
        for sym in rec.get("bound_symbols") or []:
            s = str(sym).strip()
            if not s:
                continue
            sym_groups.setdefault(s, []).append(rec)
            if inv or prop_val:
                entities_for_detector.append({
                    "id": s,
                    "name": s,
                    "invariant_expr": inv,
                    "outcome": str(rec.get("outcome") or ""),
                    "weight_tier": str(rec.get("weight_tier") or "W3"),
                    "source": rec.get("canonical_key") or did,
                })

    raw_conflicts = (
        detector.detect_conflicts(entities_for_detector, method="value", property_name=prop_filter)
        if entities_for_detector
        else []
    )
    conflicts_out: list[dict[str, Any]] = []
    for c in raw_conflicts:
        conflicts_out.append({
            "conflict_id": getattr(c, "conflict_id", ""),
            "conflict_type": str(getattr(c, "conflict_type", "")),
            "entity_id": getattr(c, "entity_id", None),
            "property_name": getattr(c, "property_name", prop_filter),
            "conflicting_values": list(getattr(c, "conflicting_values", []) or []),
            "severity": str(getattr(c, "severity", "medium")),
            "confidence": float(getattr(c, "confidence", 1.0)),
        })

    # Also report symbols shared by multiple active decisions (high-attention overlap map)
    shared_symbols = [
        {
            "symbol": sym,
            "decision_count": len(recs),
            "keys": [str(r.get("canonical_key") or r.get("decision_id")) for r in recs[:8]],
        }
        for sym, recs in sorted(sym_groups.items(), key=lambda kv: -len(kv[1]))
        if len(recs) >= 2
    ][:30]

    return {
        "ok": True,
        "project": project,
        "checked_decisions": len(decs),
        "checked_symbols": len(sym_groups),
        "conflict_count": len(conflicts_out),
        "conflicts": conflicts_out,
        "shared_symbol_hotspots": shared_symbols,
    }


def _handle_check_policy(args: dict[str, Any]) -> dict[str, Any]:
    """MCP Verb 29: Upstream PolicyEngine + SEALED W5 compliance audit."""
    from semantica.context.decision_models import Decision, Policy
    from semantica.context.policy_engine import PolicyEngine

    project = LC.normalize_project(args.get("project"))
    target_symbol = str(args.get("target_symbol") or "").strip()
    decision_id = str(args.get("decision_id") or "").strip()
    policy_rules = args.get("policy_rules") if isinstance(args.get("policy_rules"), dict) else {}

    with _DISPATCH_LOCK:
        graph, _ = _bind_upstream_session(project)
        st = LC.load_lifecycle(project)
        decs = st.get("decisions", {})

        applicable_w5: list[dict[str, Any]] = []
        for did, rec in decs.items():
            if str(rec.get("lifecycle", "SEALED")).upper() != "SEALED":
                continue
            syms = [str(s) for s in (rec.get("bound_symbols") or [])]
            if target_symbol:
                if not any(target_symbol in s or Path(s.split("::", 1)[0]).name == Path(target_symbol).name for s in syms):
                    continue
            if str(rec.get("weight_tier", "")).upper() == "W5" or rec.get("invariant_expr"):
                applicable_w5.append({
                    "decision_id": did,
                    "canonical_key": rec.get("canonical_key") or did,
                    "weight_tier": rec.get("weight_tier", "W5"),
                    "invariant_expr": rec.get("invariant_expr", ""),
                    "scenario": str(rec.get("scenario") or "")[:180],
                    "bound_symbols": syms[:6],
                })

        engine = PolicyEngine(graph_store=graph)
        policy_checked = False
        policy_compliant = True
        violations: list[str] = []

        if decision_id:
            if decision_id not in decs:
                raise LC.SemanticaRefusal(
                    "SEMANTICA_DECISION_NOT_FOUND",
                    f"Decision {decision_id!r} not found in project {project!r}",
                )
            import datetime as _dt

            rec = decs[decision_id]
            min_conf = float(policy_rules.get("min_confidence", 0.5))
            require_ev = bool(policy_rules.get("require_evidence", True))
            if float(rec.get("confidence", 0.0)) < min_conf:
                policy_compliant = False
                violations.append(f"confidence {rec.get('confidence')} < min_confidence {min_conf}")
            if require_ev and not rec.get("evidence_refs"):
                policy_compliant = False
                violations.append("missing mandatory evidence_refs")
            now_dt = _dt.datetime.now(_dt.timezone.utc)
            try:
                rec_ts = _dt.datetime.fromisoformat(str(rec.get("created_at") or "").replace("Z", "+00:00"))
            except Exception:
                rec_ts = now_dt
            pol = Policy(
                policy_id=f"pol-{project}-audit",
                name="Semantica Governance Policy",
                description="Audit policy compliance",
                rules={"min_confidence": min_conf, **policy_rules},
                category=str(rec.get("category") or "general"),
                version="1.0",
                created_at=now_dt,
                updated_at=now_dt,
            )
            engine.add_policy(pol)
            dec_obj = Decision(
                decision_id=decision_id,
                category=str(rec.get("category") or "general"),
                scenario=str(rec.get("scenario") or ""),
                reasoning=str(rec.get("reasoning") or ""),
                outcome=str(rec.get("outcome") or ""),
                confidence=float(rec.get("confidence") or 0.8),
                timestamp=rec_ts,
                decision_maker=str(rec.get("creator_session") or "agent"),
            )
            policy_checked = True
            if not engine.check_compliance(dec_obj, pol.policy_id):
                policy_compliant = False
                violations.append("PolicyEngine.check_compliance returned False")

        return {
            "ok": True,
            "project": project,
            "target_symbol": target_symbol or None,
            "decision_id": decision_id or None,
            "compliant": policy_compliant and len(violations) == 0,
            "policy_engine_checked": policy_checked,
            "applicable_w5_count": len(applicable_w5),
            "applicable_w5": applicable_w5[:25],
            "violations": violations,
        }


def _handle_state_at(args: dict[str, Any]) -> dict[str, Any]:
    """MCP Verb 30: Temporal point-in-time graph snapshot via ContextGraph.state_at()."""
    project = LC.normalize_project(args.get("project"))
    ts = str(args.get("timestamp") or LC.iso_now()).strip()
    limit = max(1, min(100, int(args.get("limit") or 20)))

    with _DISPATCH_LOCK:
        graph, _ = _bind_upstream_session(project)
        snap = graph.state_at(ts)
        nodes = snap.get("nodes") or []
        edges = snap.get("edges") or []
        decisions = snap.get("decisions") or []
        return {
            "ok": True,
            "project": project,
            "timestamp": str(snap.get("timestamp") or ts),
            "node_count": len(nodes),
            "edge_count": len(edges),
            "entity_count": len(snap.get("entities") or []),
            "decision_count": len(decisions),
            "sample_decisions": decisions[:limit],
        }


def _handle_drift_search(args: dict[str, Any]) -> dict[str, Any]:
    """MCP Verb 31: Hybrid community/category + local entity-hop DRIFT retrieval."""
    import re as _re
    from semantica.context.drift_search import DriftFacet

    project = LC.normalize_project(args.get("project"))
    query = str(args.get("query") or "").strip()
    if not query:
        raise LC.SemanticaRefusal("SEMANTICA_BAD_ARGS", "query is required for semantica_drift_search")
    top_k = max(1, min(50, int(args.get("top_k") or 10)))
    max_hops = max(1, min(3, int(args.get("max_hops") or 2)))

    q_tokens = {t.lower() for t in _re.findall(r"[A-Za-z0-9_.-]{2,}", query)}
    with _DISPATCH_LOCK:
        graph, _ = _bind_upstream_session(project)
        st = LC.load_lifecycle(project)
        decs = st.get("decisions", {})

        scored: list[tuple[float, dict[str, Any]]] = []
        cat_scores: dict[str, float] = {}
        for did, rec in decs.items():
            blob = " ".join([
                str(rec.get("canonical_key") or ""),
                str(rec.get("category") or ""),
                str(rec.get("scenario") or ""),
                str(rec.get("reasoning") or ""),
                str(rec.get("outcome") or ""),
                str(rec.get("invariant_expr") or ""),
                " ".join(str(s) for s in (rec.get("bound_symbols") or [])),
            ]).lower()
            hits = sum(1 for tok in q_tokens if tok in blob)
            if hits <= 0:
                continue
            tier_boost = 1.35 if str(rec.get("weight_tier", "")).upper() == "W5" else 1.0
            mech_boost = 1.25 if rec.get("invariant_expr") else 1.0
            score = round((hits / max(1, len(q_tokens))) * tier_boost * mech_boost, 4)
            cat = str(rec.get("category") or "general")
            cat_scores[cat] = cat_scores.get(cat, 0.0) + score
            scored.append((score, rec))

        scored.sort(key=lambda x: x[0], reverse=True)
        top_items = scored[:top_k]

        # Build local entity-hop neighborhood via ContextGraph edges
        seed_ids = {str(r.get("decision_id")) for _, r in top_items}
        neighbors: set[str] = set()
        raw_edges = getattr(graph, "edges", [])
        frontier = set(seed_ids)
        for _ in range(max_hops):
            nxt: set[str] = set()
            for e in raw_edges:
                src = str(getattr(e, "source_id", None) or (e.get("source") if isinstance(e, dict) else "") or "")
                tgt = str(getattr(e, "target_id", None) or (e.get("target") if isinstance(e, dict) else "") or "")
                if src in frontier and tgt and tgt not in seed_ids:
                    neighbors.add(tgt)
                    nxt.add(tgt)
                elif tgt in frontier and src and src not in seed_ids:
                    neighbors.add(src)
                    nxt.add(src)
            frontier = nxt
            if len(neighbors) >= 30:
                break

        top_cats = sorted(cat_scores.items(), key=lambda kv: -kv[1])[:5]
        facets = [
            DriftFacet(
                sub_query=f"{query} [{cat}]",
                target_entities=[str(r.get("canonical_key") or r.get("decision_id")) for _, r in top_items if r.get("category") == cat][:4],
                rationale=f"High-density community `{cat}` (score={sc:.2f})",
                depth=1,
                relevance_score=min(1.0, sc),
            ).to_dict()
            for cat, sc in top_cats
        ]

        return {
            "ok": True,
            "project": project,
            "query": query,
            "hit_count": len(top_items),
            "facets": facets,
            "neighbor_count": len(neighbors),
            "results": [
                {
                    "score": sc,
                    "decision_id": r.get("decision_id"),
                    "canonical_key": r.get("canonical_key") or r.get("decision_id"),
                    "lifecycle": r.get("lifecycle", "SEALED"),
                    "weight_tier": r.get("weight_tier", "W3"),
                    "category": r.get("category", ""),
                    "invariant_expr": r.get("invariant_expr", ""),
                    "bound_symbols": list(r.get("bound_symbols") or [])[:6],
                    "scenario": str(r.get("scenario") or "")[:220],
                }
                for sc, r in top_items
            ],
        }


# Build full tool catalog: custom governance tools + all 22 wrapped upstream tools
CUSTOM_TOOLS: list[dict[str, Any]] = [
    {
        "name": "semantica_list_projects",
        "description": "List all isolated project Semantica context graphs under Workspace/CONTEXT_GRAPHS/ with decision lifecycle counts.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "_handler": _handle_list_projects,
    },
    {
        "name": "semantica_record_decision",
        "description": "Record a first-class decision into a project's Semantica context graph (defaults to PROVISIONAL with 3-6h same-session refinement grace window, bound_symbols, invariant_expr, rejected_alternatives, and W3C PROV-O evidence_refs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Isolated project slug (e.g., example-app)"},
                "category": {"type": "string"},
                "scenario": {"type": "string"},
                "reasoning": {"type": "string"},
                "outcome": {"type": "string"},
                "confidence": {"type": "number"},
                "weight_tier": {"type": "string", "enum": ["W5", "W4", "W3"]},
                "lifecycle": {"type": "string", "enum": ["PROVISIONAL", "SEALED"]},
                "grace_hours": {"type": "number", "description": "Provisional grace window in hours (3..6, default 6)"},
                "bound_symbols": {"type": "array", "items": {"type": "string"}},
                "invariant_expr": {"type": "string"},
                "rejected_alternatives": {"type": "array", "items": {"type": "string"}},
                "evidence_refs": {"type": "array", "items": {"type": "string"}},
                "entities": {"type": "array", "items": {"type": "string"}},
                "session_id": {"type": "string"},
                "source_layer": {"type": "string"},
            },
            "required": ["project", "category", "scenario", "reasoning", "outcome", "confidence"],
        },
        "_handler": _handle_record_decision,
    },
    {
        "name": "semantica_refine_decision",
        "description": "Refine an active PROVISIONAL decision in place. Allowed ONLY for the creating session within its 3-6h grace window; hard-refuses SEALED, OVERRIDDEN, foreign-session, or expired entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "decision_id": {"type": "string"},
                "session_id": {"type": "string"},
                "scenario": {"type": "string"},
                "reasoning": {"type": "string"},
                "outcome": {"type": "string"},
                "confidence": {"type": "number"},
                "weight_tier": {"type": "string"},
                "bound_symbols": {"type": "array", "items": {"type": "string"}},
                "invariant_expr": {"type": "string"},
                "rejected_alternatives": {"type": "array", "items": {"type": "string"}},
                "evidence_refs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["project", "decision_id"],
        },
        "_handler": _handle_refine_decision,
    },
    {
        "name": "semantica_override_decision",
        "description": "Formally supersede a SEALED or prior decision by recording a new decision linked via an immutable OVERRIDES causal edge with mandatory evidence_refs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "target_decision_id": {"type": "string"},
                "reasoning": {"type": "string"},
                "outcome": {"type": "string"},
                "evidence_refs": {"type": "array", "items": {"type": "string"}},
                "bound_symbols": {"type": "array", "items": {"type": "string"}},
                "invariant_expr": {"type": "string"},
                "category": {"type": "string"},
                "scenario": {"type": "string"},
                "confidence": {"type": "number"},
                "weight_tier": {"type": "string"},
                "session_id": {"type": "string"},
            },
            "required": ["project", "target_decision_id", "reasoning", "evidence_refs"],
        },
        "_handler": _handle_override_decision,
    },
    {
        "name": "semantica_seal_decisions",
        "description": "Graduate audited PROVISIONAL decisions into SEALED hard-locked state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "decision_ids": {"type": "array", "items": {"type": "string"}},
                "session_filter": {"type": "string"},
                "auditor_note": {"type": "string"},
            },
            "required": ["project"],
        },
        "_handler": _handle_seal_decisions,
    },
    {
        "name": "semantica_list_decisions",
        "description": "List structured decision lifecycle records for a project (optionally filtered by lifecycle PROVISIONAL|SEALED|OVERRIDDEN or category).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "lifecycle": {"type": "string"},
                "category": {"type": "string"},
            },
            "required": ["project"],
        },
        "_handler": _handle_list_decisions,
    },
    {
        "name": "semantica_detect_conflicts",
        "description": "Run upstream Semantica ConflictDetector across a project's bound symbols and invariants to surface contradictions and shared-symbol hotspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "property_name": {"type": "string", "description": "Property to inspect (default: invariant_expr)"},
                "include_overridden": {"type": "boolean"},
            },
            "required": ["project"],
        },
        "_handler": _handle_detect_conflicts,
    },
    {
        "name": "semantica_check_policy",
        "description": "Audit a decision or target symbol against active SEALED W5 constraints and upstream PolicyEngine compliance rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "decision_id": {"type": "string"},
                "target_symbol": {"type": "string"},
                "policy_rules": {"type": "object"},
            },
            "required": ["project"],
        },
        "_handler": _handle_check_policy,
    },
    {
        "name": "semantica_state_at",
        "description": "Query the project ContextGraph at a specific ISO-8601 point in time via ContextGraph.state_at().",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "timestamp": {"type": "string", "description": "ISO-8601 UTC timestamp (default: now)"},
                "limit": {"type": "integer"},
            },
            "required": ["project"],
        },
        "_handler": _handle_state_at,
    },
    {
        "name": "semantica_drift_search",
        "description": "Hybrid community-facet + local entity-hop DRIFT search across a project's Semantica ContextGraph and lifecycle decisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "query": {"type": "string"},
                "top_k": {"type": "integer"},
                "max_hops": {"type": "integer"},
            },
            "required": ["project", "query"],
        },
        "_handler": _handle_drift_search,
    },
]

MUTATING_UPSTREAM = {"add_entity", "add_relationship", "link_decisions", "extract_all", "extract_entities", "extract_relations"}


def _wrap_upstream_tool(utool: dict[str, Any]) -> dict[str, Any]:
    uname = utool["name"]
    schema = copy.deepcopy(utool["inputSchema"])
    props = schema.setdefault("properties", {})
    props["project"] = {"type": "string", "description": "Required isolated Semantica project slug (e.g., example-app)"}
    req = list(schema.get("required") or [])
    if "project" not in req:
        req.insert(0, "project")
    schema["required"] = req

    def handler(args: dict[str, Any]) -> dict[str, Any]:
        project = LC.normalize_project(args.get("project"))
        clean_args = {k: v for k, v in args.items() if k != "project"}
        with _DISPATCH_LOCK:
            graph, gpath = _bind_upstream_session(project)
            res = utool["_handler"](clean_args)
            if uname in MUTATING_UPSTREAM and isinstance(res, dict) and "error" not in res:
                _persist_project_graph(project, graph, gpath)
            if isinstance(res, dict):
                res = {"project": project, **res}
            return res

    return {
        "name": f"semantica_{uname}",
        "description": f"[Project-Isolated Semantica v0.8] {utool['description']}",
        "inputSchema": schema,
        "_handler": handler,
    }


ALL_TOOLS: list[dict[str, Any]] = list(CUSTOM_TOOLS)
_CUSTOM_NAMES = {t["name"] for t in CUSTOM_TOOLS}
for _ut in UPSTREAM_TOOLS:
    wrapped = _wrap_upstream_tool(_ut)
    if wrapped["name"] not in _CUSTOM_NAMES:
        ALL_TOOLS.append(wrapped)

_TOOL_MAP = {t["name"]: t for t in ALL_TOOLS}


def _send(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle_message(msg: dict[str, Any]) -> None:
    mid = msg.get("id")
    method = str(msg.get("method") or "")
    params = msg.get("params") or {}

    if method == "initialize":
        _send({
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "semantica-context", "version": "1.0.0"},
            },
        })
        return
    if method == "ping":
        _send({"jsonrpc": "2.0", "id": mid, "result": {}})
        return
    if method == "tools/list":
        tools_out = [
            {"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]}
            for t in ALL_TOOLS
        ]
        _send({"jsonrpc": "2.0", "id": mid, "result": {"tools": tools_out}})
        return
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        tool = _TOOL_MAP.get(tname)
        if tool is None:
            _send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unknown tool: {tname}"}})
            return
        try:
            res = tool["_handler"](targs)
            is_err = isinstance(res, dict) and (res.get("ok") is False or "error" in res)
        except LC.SemanticaRefusal as ref:
            res = ref.to_dict()
            is_err = True
        except Exception as exc:
            log.exception("Tool %s failed", tname)
            res = {"ok": False, "error": "SEMANTICA_TOOL_ERROR", "detail": f"{type(exc).__name__}: {exc}"}
            is_err = True
        _send({
            "jsonrpc": "2.0",
            "id": mid,
            "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": is_err},
        })
        return
    if mid is not None and not method.startswith("notifications/"):
        _send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unknown method: {method}"}})


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        handle_message(msg)


if __name__ == "__main__":
    main()

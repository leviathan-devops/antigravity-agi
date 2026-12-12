#!/usr/bin/env python3
"""scs_edit_guard.py — L1 H3a Virtual-Patch AST/Regex Invariant Blocker + H3b Escalation Seam.

Evaluates proposed file mutations IN RAM before disk write (<6ms for L1):
  - Supports 7 mechanical invariant DSL forms:
      1. immutable_path:<prefix>
      2. forbids_pattern:<regex>
      3. requires_pattern:<regex>
      4. all_pine_inputs_true:a,b,c
      5. contains_symbol:<tok>
      6. numeric_range:<IDENT> in [lo, hi]  (or <IDENT> >= lo / <= hi)
      7. <IDENT> == <literal>  (Python AST assignment check)
  - Baseline-vs-proposed delta check (AP-2): never locks out fixes to Bug A
    because untouched lines already violate pre-existing Bug B.
  - Escalates non-mechanical W5 prose decisions on >=3-line hunks to L2 H3b
    (when scs_systemone_bridge + scs_paragon_fsm are available).
"""
from __future__ import annotations

import ast
import difflib
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import scs_graph_bus
import scs_index
import scs_store

EDIT_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "mcp_agy-fast_fast_apply_edits",
})


@dataclass(frozen=True)
class InvariantHit:
    file_path: str
    lineno: int
    key: str
    detail: str


@dataclass(frozen=True)
class VirtualEdit:
    file_path: str
    disk_text: str
    virtual_text: str
    touched_lines: frozenset[int]
    diff_hunk: str
    changed_line_count: int
    patch_mismatch: bool = False


def _eval_ast_value(node: ast.AST) -> Any:
    try:
        return ast.literal_eval(node)
    except Exception:
        return ast.unparse(node) if hasattr(ast, "unparse") else None


def parse_python_assignments(source: str) -> dict[str, list[tuple[int, Any]]] | None:
    """Extract constant assignments name -> [(lineno, value)] via Python AST (including tuple/list unpacking).
    Returns None on SyntaxError so callers never silently fail open."""
    out: dict[str, list[tuple[int, Any]]] = {}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            lineno = getattr(node, "lineno", 0)
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    out.setdefault(tgt.id, []).append((lineno, _eval_ast_value(node.value)))
                elif isinstance(tgt, (ast.Tuple, ast.List)) and isinstance(node.value, (ast.Tuple, ast.List)):
                    for sub_t, sub_v in zip(tgt.elts, node.value.elts):
                        if isinstance(sub_t, ast.Name):
                            out.setdefault(sub_t.id, []).append((lineno, _eval_ast_value(sub_v)))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            out.setdefault(node.target.id, []).append((getattr(node, "lineno", 0), _eval_ast_value(node.value)))
    return out


def match_file_to_invariant(file_path: str, inv: dict[str, Any]) -> bool:
    expr = str(inv.get("invariant_expr") or "").strip()
    if expr.startswith("immutable_path:"):
        return True
    norm = file_path.replace("\\", "/")
    base = Path(norm).name
    hints = list(inv.get("files") or [])
    for sym in inv.get("bound_symbols") or []:
        fp = str(sym).split("::", 1)[0].strip()
        if fp:
            hints.append(fp)
    for h in hints:
        h_clean = h.replace("\\", "/").strip()
        if not h_clean:
            continue
        if "*" in h_clean:
            # Simple suffix/dir glob like src/example_app_v4/*.py
            dir_part, _, pat_part = h_clean.rpartition("/")
            if dir_part and (f"/{dir_part}/" not in f"/{norm}" and not norm.startswith(dir_part + "/")):
                continue
            if pat_part.startswith("*.") and base.endswith(pat_part[1:]):
                return True
            continue
        if norm == h_clean or norm.endswith("/" + h_clean) or base == h_clean:
            return True
    return False


def evaluate_invariant_hits(expr: str, file_path: str, text: str) -> list[InvariantHit]:
    """Evaluate all 7 invariant DSL forms on one file's text. Empty list == PASS."""
    expr = expr.strip()
    if not expr:
        return []

    norm = file_path.replace("\\", "/")
    hits: list[InvariantHit] = []

    # 1. immutable_path:<prefix>
    if expr.startswith("immutable_path:"):
        prefix = expr.split(":", 1)[1].strip().strip("/")
        if norm == prefix or norm.startswith(prefix + "/") or f"/{prefix}/" in f"/{norm}":
            hits.append(InvariantHit(file_path, 1, f"immutable:{prefix}", f"Attempted mutation inside immutable baseline path '{prefix}'"))
        return hits

    # 2. forbids_pattern:<regex>
    if expr.startswith("forbids_pattern:"):
        pat = expr.split(":", 1)[1].strip()
        try:
            rx = re.compile(pat)
        except re.error as exc:
            hits.append(InvariantHit(file_path, 1, f"bad_regex:{pat}", f"Malformed forbids_pattern regex /{pat}/: {exc}"))
            return hits
        for lineno, line in enumerate(text.splitlines(), 1):
            if rx.search(line):
                hits.append(InvariantHit(file_path, lineno, f"forbid:{line.strip()[:80]}", f"Forbidden pattern /{pat}/ matched: {line.strip()[:140]}"))
        return hits

    # 3. requires_pattern:<regex>
    if expr.startswith("requires_pattern:"):
        pat = expr.split(":", 1)[1].strip()
        try:
            found = re.search(pat, text, flags=re.MULTILINE)
        except re.error as exc:
            hits.append(InvariantHit(file_path, 1, f"bad_regex:{pat}", f"Malformed requires_pattern regex /{pat}/: {exc}"))
            return hits
        if not found:
            hits.append(InvariantHit(file_path, 1, f"require:{pat}", f"Required pattern /{pat}/ missing from {Path(file_path).name}"))
        return hits

    # 4. all_pine_inputs_true:a,b,c
    if expr.startswith("all_pine_inputs_true:"):
        names = [x.strip() for x in expr.split(":", 1)[1].split(",") if x.strip()]
        for nm in names:
            m = re.search(rf"\b{re.escape(nm)}\s*=\s*input\.bool\(\s*(true|false)\b", text)
            if m and m.group(1) == "false":
                lineno = text[: m.start()].count("\n") + 1
                hits.append(InvariantHit(file_path, lineno, f"pine_false:{nm}", f"Required default-ON Pine input `{nm}` flipped to false"))
        return hits

    # 5. contains_symbol:<tok>
    if expr.startswith("contains_symbol:"):
        tok = expr.split(":", 1)[1].strip()
        if tok not in text:
            hits.append(InvariantHit(file_path, 1, f"missing_sym:{tok}", f"Required symbol/token {tok!r} missing from {Path(file_path).name}"))
        return hits

    # 6. numeric_range:<IDENT> in [lo, hi]  |  numeric_range:<IDENT> >= lo  |  numeric_range:<IDENT> <= hi
    if expr.startswith("numeric_range:"):
        body = expr.split(":", 1)[1].strip()
        m_in = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s+in\s*\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]$", body)
        m_cmp = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)$", body)
        if m_in:
            ident, lo, hi = m_in.group(1), float(m_in.group(2)), float(m_in.group(3))
            assigns = parse_python_assignments(text)
            if assigns is None:
                hits.append(InvariantHit(file_path, 1, f"syntax:{ident}", f"Python SyntaxError prevents verifying `{ident} in [{lo}, {hi}]`"))
                return hits
            for lineno, actual in assigns.get(ident, []):
                if isinstance(actual, (int, float)) and not isinstance(actual, bool):
                    if not (lo <= float(actual) <= hi):
                        hits.append(InvariantHit(file_path, lineno, f"range:{ident}={actual}", f"Numeric range `{ident} in [{lo}, {hi}]` violated: `{ident} = {actual}`"))
            return hits
        if m_cmp:
            ident, op, bound = m_cmp.group(1), m_cmp.group(2), float(m_cmp.group(3))
            assigns = parse_python_assignments(text)
            if assigns is None:
                hits.append(InvariantHit(file_path, 1, f"syntax:{ident}", f"Python SyntaxError prevents verifying `{ident} {op} {bound}`"))
                return hits
            for lineno, actual in assigns.get(ident, []):
                if isinstance(actual, (int, float)) and not isinstance(actual, bool):
                    val = float(actual)
                    ok = (val >= bound) if op == ">=" else (val <= bound) if op == "<=" else (val > bound) if op == ">" else (val < bound)
                    if not ok:
                        hits.append(InvariantHit(file_path, lineno, f"range:{ident}={actual}", f"Numeric bound `{ident} {op} {bound}` violated: `{ident} = {actual}`"))
            return hits
        return hits

    # 7. <IDENT> == <literal>
    eq_m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*==\s*(.+)$", expr)
    if eq_m:
        ident = eq_m.group(1)
        expected_raw = eq_m.group(2).strip()
        try:
            expected = ast.literal_eval(expected_raw)
        except Exception:
            expected = expected_raw
        assigns = parse_python_assignments(text)
        if assigns is None:
            hits.append(InvariantHit(file_path, 1, f"syntax:{ident}", f"Python SyntaxError prevents verifying `{ident} == {expected!r}`"))
            return hits
        for lineno, actual in assigns.get(ident, []):
            if actual != expected:
                hits.append(
                    InvariantHit(
                        file_path,
                        lineno,
                        f"eq:{ident}={actual!r}",
                        f"Invariant `{ident} == {expected!r}` violated: actual `{ident} = {actual!r}`",
                    )
                )
        return hits

    return hits


def _compute_diff_meta(disk_text: str, virtual_text: str, file_path: str) -> tuple[frozenset[int], str, int]:
    old_lines = disk_text.splitlines()
    new_lines = virtual_text.splitlines()
    sm = difflib.SequenceMatcher(None, old_lines, new_lines)
    touched: set[int] = set()
    changed = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            for ln in range(j1 + 1, j2 + 1):
                touched.add(ln)
            if j1 == j2 and j1 > 0:
                touched.add(j1)
            changed += max(i2 - i1, j2 - j1)
    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"a/{Path(file_path).name}",
            tofile=f"b/{Path(file_path).name}",
            n=4,
            lineterm="",
        )
    )
    return frozenset(touched), "\n".join(diff_lines[:180]), changed


def _build_virtual_edits(tool_name: str, tool_input: dict[str, Any], cwd: str = "") -> list[VirtualEdit]:
    edits: list[VirtualEdit] = []

    def _resolve_path(path_str: str, base_cwd: str = "") -> str:
        eff_cwd = base_cwd or cwd
        p = Path(path_str).expanduser()
        if not p.is_absolute() and eff_cwd:
            return str(Path(eff_cwd).expanduser() / p)
        return str(p)

    def _read_disk(path_str: str) -> str:
        p = Path(path_str)
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""

    def _pick_path(*keys: str) -> str:
        for k in keys:
            v = tool_input.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""

    if tool_name == "write_file":
        raw_p = _pick_path("Path", "path", "TargetFile", "file_path", "target_file", "AbsolutePath")
        content = str(tool_input.get("Content") if tool_input.get("Content") is not None else tool_input.get("content", ""))
        if not raw_p:
            return []
        path_str = _resolve_path(raw_p)
        disk = _read_disk(path_str)
        virt = (disk + content) if bool(tool_input.get("Append")) else content
        touched, hunk, cnt = _compute_diff_meta(disk, virt, path_str)
        edits.append(VirtualEdit(path_str, disk, virt, touched, hunk, cnt))
        return edits

    if tool_name == "edit_file":
        raw_p = _pick_path("Path", "path", "TargetFile", "file_path", "target_file", "AbsolutePath")
        if not raw_p:
            return []
        path_str = _resolve_path(raw_p)
        disk = _read_disk(path_str)
        raw_hunks = tool_input.get("Edits") if tool_input.get("Edits") is not None else tool_input.get("edits")
        if isinstance(raw_hunks, str):
            try:
                raw_hunks = json.loads(raw_hunks)
            except Exception as _exc:
                import sys
                sys.stderr.write(f"[scs_edit_guard] edit_file Edits JSON decode failed: {type(_exc).__name__}: {_exc}\n")
                edits.append(VirtualEdit(path_str, disk, disk, frozenset(), "", 0, patch_mismatch=True))
                return edits
        if isinstance(raw_hunks, list) and raw_hunks:
            virt = disk
            mismatch = False
            applied_any = False
            for h in raw_hunks:
                if not isinstance(h, dict):
                    continue
                tgt = str(h.get("Target") if h.get("Target") is not None else h.get("target", ""))
                rep = str(h.get("Replacement") if h.get("Replacement") is not None else h.get("replacement", ""))
                if not tgt or tgt not in virt:
                    mismatch = True
                    continue
                virt = virt.replace(tgt, rep)
                applied_any = True
            if mismatch and not applied_any:
                edits.append(VirtualEdit(path_str, disk, disk, frozenset(), "", 0, patch_mismatch=True))
                return edits
            touched, hunk, cnt = _compute_diff_meta(disk, virt, path_str)
            edits.append(VirtualEdit(path_str, disk, virt, touched, hunk, cnt))
            return edits
        target = str(tool_input.get("Target") if tool_input.get("Target") is not None else tool_input.get("target", ""))
        repl = str(tool_input.get("Replacement") if tool_input.get("Replacement") is not None else tool_input.get("replacement", ""))
        if not target or target not in disk:
            edits.append(VirtualEdit(path_str, disk, disk, frozenset(), "", 0, patch_mismatch=True))
            return edits
        virt = disk.replace(target, repl)
        touched, hunk, cnt = _compute_diff_meta(disk, virt, path_str)
        edits.append(VirtualEdit(path_str, disk, virt, touched, hunk, cnt))
        return edits

    if tool_name == "replace_file_content":
        raw_p = str(tool_input.get("TargetFile") or "").strip()
        target = str(tool_input.get("TargetContent") or "")
        repl = str(tool_input.get("ReplacementContent") or "")
        if not raw_p:
            return []
        path_str = _resolve_path(raw_p)
        disk = _read_disk(path_str)
        if not target or target not in disk:
            edits.append(VirtualEdit(path_str, disk, disk, frozenset(), "", 0, patch_mismatch=True))
            return edits
        virt = disk.replace(target, repl, 1 if not tool_input.get("AllowMultiple") else -1)
        touched, hunk, cnt = _compute_diff_meta(disk, virt, path_str)
        edits.append(VirtualEdit(path_str, disk, virt, touched, hunk, cnt))
        return edits

    if tool_name == "multi_replace_file_content":
        raw_p = str(tool_input.get("TargetFile") or "").strip()
        chunks = tool_input.get("ReplacementChunks") or []
        if not raw_p or not isinstance(chunks, list):
            return []
        path_str = _resolve_path(raw_p)
        disk = _read_disk(path_str)
        virt = disk
        mismatch = False
        for ch in chunks:
            if not isinstance(ch, dict):
                continue
            tgt = str(ch.get("TargetContent") or "")
            rep = str(ch.get("ReplacementContent") or "")
            if not tgt or tgt not in virt:
                mismatch = True
                break
            virt = virt.replace(tgt, rep, 1 if not ch.get("AllowMultiple") else -1)
        if mismatch:
            edits.append(VirtualEdit(path_str, disk, disk, frozenset(), "", 0, patch_mismatch=True))
            return edits
        touched, hunk, cnt = _compute_diff_meta(disk, virt, path_str)
        edits.append(VirtualEdit(path_str, disk, virt, touched, hunk, cnt))
        return edits

    if tool_name == "mcp_agy-fast_fast_apply_edits":
        raw_edits = tool_input.get("edits")
        if isinstance(raw_edits, str):
            try:
                raw_edits = json.loads(raw_edits)
            except Exception as _exc:
                sys.stderr.write(f"[scs_edit_guard] apply_edits JSON decode failed: {type(_exc).__name__}: {_exc}\n")
                return []
        ti_cwd = str(tool_input.get("cwd") or cwd)
        if not isinstance(raw_edits, list):
            return []
        for item in raw_edits:
            if not isinstance(item, dict) or not item.get("path"):
                continue
            p = str(item["path"]).strip()
            full_p = _resolve_path(p, base_cwd=ti_cwd)
            disk = _read_disk(full_p)
            if "create" in item and item["create"] is not None:
                virt = str(item["create"])
                touched, hunk, cnt = _compute_diff_meta(disk, virt, full_p)
                edits.append(VirtualEdit(full_p, disk, virt, touched, hunk, cnt))
                continue
            virt = disk
            mismatch = False
            applied_any = False
            best_effort = bool(tool_input.get("bestEffort"))
            for h in item.get("hunks") or []:
                if not isinstance(h, dict):
                    continue
                tgt = str(h.get("target") or "")
                rep = str(h.get("replacement") or "")
                if not tgt:
                    mismatch = True
                    if best_effort:
                        continue
                    break
                sl = h.get("startLine")
                el = h.get("endLine")
                if sl is not None or el is not None:
                    lines_v = virt.splitlines(keepends=True)
                    i0 = max(0, int(sl) - 1) if sl is not None else 0
                    i1 = min(len(lines_v), int(el)) if el is not None else len(lines_v)
                    window = "".join(lines_v[i0:i1])
                    if tgt in window:
                        replaced = window.replace(tgt, rep, -1 if h.get("replaceAll") else 1)
                        virt = "".join(lines_v[:i0]) + replaced + "".join(lines_v[i1:])
                        applied_any = True
                        continue
                if tgt not in virt:
                    mismatch = True
                    if best_effort:
                        continue
                    break
                virt = virt.replace(tgt, rep, -1 if h.get("replaceAll") else 1)
                applied_any = True
            if mismatch and not applied_any:
                edits.append(VirtualEdit(full_p, disk, disk, frozenset(), "", 0, patch_mismatch=True))
            else:
                touched, hunk, cnt = _compute_diff_meta(disk, virt, full_p)
                edits.append(VirtualEdit(full_p, disk, virt, touched, hunk, cnt, patch_mismatch=False))
        return edits

    return edits


def _try_l2_h3b(
    *,
    project: str,
    ve: VirtualEdit,
    w5_decisions: list[dict[str, Any]],
    session_id: str,
    db_path: Path | None,
    extra_graph_context: str = "",
) -> dict[str, Any] | None:
    """Optional L2 H3b escalation seam (wired when scs_systemone_bridge + scs_paragon_fsm exist)."""
    try:
        import scs_paragon_fsm
        import scs_systemone_bridge
    except ImportError:
        return None

    return scs_paragon_fsm.evaluate_h3b_edit_drift(
        project=project,
        file_path=ve.file_path,
        diff_hunk=ve.diff_hunk,
        w5_decisions=w5_decisions,
        session_id=session_id,
        bridge=scs_systemone_bridge,
        db_path=db_path,
        extra_graph_context=extra_graph_context,
    )


def evaluate_pre_edit(
    payload: dict[str, Any],
    *,
    root: Path | None = None,
    db_path: Path | None = None,
    enable_l2: bool = True,
) -> dict[str, Any]:
    """L1 H3a virtual-patch invariant blocker + optional L2 H3b escalation."""
    t0 = time.perf_counter()
    tool_name = str(payload.get("tool_name") or payload.get("toolName") or "")
    if tool_name not in EDIT_TOOLS:
        return {}

    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(tool_input, dict):
        return {}
    session_id = str(payload.get("session_id") or payload.get("conversation_id") or "unknown")
    cwd = str(payload.get("cwd") or payload.get("workspace_root") or "")

    virtual_edits = _build_virtual_edits(tool_name, tool_input, cwd=cwd)
    if not virtual_edits:
        return {}

    target_paths = [ve.file_path for ve in virtual_edits]
    # C1-R3-01: Resolve project PER FILE so a multi-file `apply_edits` batch placing an `other_app` file
    # first can NEVER skip `example-app` H3a invariants, 5-graph bus, or H11a/H11b example-project enforcement!
    grouped_edits: list[tuple[str, list[VirtualEdit]]] = []
    group_map: dict[str, list[VirtualEdit]] = {}
    for ve in virtual_edits:
        ve_proj = scs_index.resolve_project(cwd=cwd, file_paths=[ve.file_path], root=root)
        if not ve_proj:
            # Still capture example-project repo paths even when not listed in _workspace_map.json
            if scs_store.is_tool_guard_enabled("example_app_domain"):
                try:
                    import scs_example_app_firewall
                    if scs_example_app_firewall.is_example_app_domain_active("", [ve.file_path]):
                        ve_proj = scs_store.get_active_session_project() or "example-app"
                except ImportError as _exc:
                    sys.stderr.write(f"[scs_edit_guard] {type(_exc).__name__}: {_exc}\n")
        if not ve_proj:
            continue
        if ve_proj not in group_map:
            group_map[ve_proj] = []
            grouped_edits.append((ve_proj, group_map[ve_proj]))
        group_map[ve_proj].append(ve)

    if not grouped_edits:
        return {}

    active_sess_proj = scs_store.get_active_session_project() or ""
    warnings: list[str] = []
    allowed_projects: list[str] = []

    for project, proj_edits in grouped_edits:
        proj_paths = [ve.file_path for ve in proj_edits]
        try:
            idx = scs_index.load_project_index(project, root=root)
        except scs_index.ScsStoreCorruptError as exc:
            lat_ms = (time.perf_counter() - t0) * 1000.0
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H3A_EDIT_GUARD",
                verdict="deny",
                token=exc.token,
                latency_ms=lat_ms,
                detail={"error": exc.detail, "path": exc.path},
                db_path=db_path,
            )
            return {"decision": "deny", "reason": f"{exc.token}: {exc.detail}"}

        # 0. Active Session N-Graph Bus check (0ms no-op on unbound sessions OR foreign-project pivots — NEW-06/C1-NEW-02!)
        same_or_unpinned = (not active_sess_proj) or (project == active_sess_proj)
        ng_judge_context = ""
        if same_or_unpinned:
            ng_query = " ".join(proj_paths + [ve.diff_hunk[:400] for ve in proj_edits[:2]])
            ng_ctx = scs_graph_bus.get_active_enforcement_graph_context(
                query_text=ng_query,
                context_graphs_root=root,
                max_chars=2000,
                extra_only=True,
            )
            if ng_ctx["fail_closed_errors"]:
                lat_ms = (time.perf_counter() - t0) * 1000.0
                detail_str = "; ".join(ng_ctx["fail_closed_errors"])
                scs_store.log_hook_event(
                    session_id=session_id,
                    project=project,
                    hook_id="H3A_EDIT_GUARD",
                    verdict="deny",
                    token="SCS_GRAPH_PROVIDER_UNAVAILABLE",
                    latency_ms=lat_ms,
                    detail={"errors": ng_ctx["fail_closed_errors"]},
                    db_path=db_path,
                )
                return {
                    "decision": "deny",
                    "reason": f"SCS_GRAPH_PROVIDER_UNAVAILABLE: Session fail_closed graph provider error: {detail_str}",
                }
            ng_judge_context = str(ng_ctx.get("judge_context") or "")

        # 0b. example-project Common Sense Firewall L1 Fast Spine (opt-in only -> 0.00ms import/runtime on non-example-project sessions)
        example_app_active = False
        if scs_store.is_tool_guard_enabled("example_app_domain"):
            try:
                import scs_example_app_firewall
                example_app_active = scs_example_app_firewall.is_example_app_domain_active(project, proj_paths)
                if example_app_active:
                    p_l1 = scs_example_app_firewall.evaluate_example_app_pre_l1(
                        proj_edits,
                        session_id=session_id,
                        project=project,
                        cwd=cwd,
                        db_path=db_path,
                    )
                    if p_l1 is not None:
                        return p_l1
            except ImportError:
                example_app_active = False

        # 1. L1 Mechanical Invariant Check (virtual-patch baseline vs proposed)
        for ve in proj_edits:
            if ve.patch_mismatch:
                lat_ms = (time.perf_counter() - t0) * 1000.0
                scs_store.log_hook_event(
                    session_id=session_id,
                    project=project,
                    hook_id="H3A_EDIT_GUARD",
                    verdict="allow",
                    token="SCS_VIRTUAL_PATCH_MISMATCH",
                    latency_ms=lat_ms,
                    detail={"file": ve.file_path},
                    db_path=db_path,
                )
                continue

            for inv in idx.mechanical_invariants:
                if not match_file_to_invariant(ve.file_path, inv):
                    continue
                expr = str(inv.get("invariant_expr") or "")
                orig_hits = evaluate_invariant_hits(expr, ve.file_path, ve.disk_text)
                next_hits = evaluate_invariant_hits(expr, ve.file_path, ve.virtual_text)
                # Detect removal of a previously present AST-guarded constant (numeric_range / IDENT == literal)
                guarded_ident: str | None = None
                if expr.startswith("numeric_range:"):
                    m_g = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\b", expr.split(":", 1)[1].strip())
                    if m_g:
                        guarded_ident = m_g.group(1)
                else:
                    m_g = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*==\s*(.+)$", expr)
                    if m_g:
                        guarded_ident = m_g.group(1)
                if guarded_ident and not next_hits:
                    orig_a = parse_python_assignments(ve.disk_text)
                    next_a = parse_python_assignments(ve.virtual_text)
                    if orig_a and next_a is not None and orig_a.get(guarded_ident) and not next_a.get(guarded_ident):
                        ln_del = orig_a[guarded_ident][0][0]
                        next_hits = [
                            InvariantHit(
                                ve.file_path,
                                ln_del,
                                f"deleted:{guarded_ident}",
                                f"Guarded constant `{guarded_ident}` ({expr}) was deleted from {Path(ve.file_path).name}",
                            )
                        ]
                if not next_hits:
                    continue

                orig_keys = {(h.key, h.lineno) for h in orig_hits}
                orig_key_only = {h.key for h in orig_hits}
                whole_file_rule = expr.startswith(("contains_symbol:", "requires_pattern:"))
                new_or_touched: list[InvariantHit] = []
                for nh in next_hits:
                    is_new = (nh.key not in orig_key_only) and ((nh.key, nh.lineno) not in orig_keys)
                    touches_hit = (not whole_file_rule) and (nh.lineno in ve.touched_lines)
                    if is_new or touches_hit or expr.startswith("immutable_path:"):
                        new_or_touched.append(nh)

                if new_or_touched:
                    hit = new_or_touched[0]
                    lat_ms = (time.perf_counter() - t0) * 1000.0
                    ckey = inv.get("canonical_key") or inv.get("decision_id")
                    did = inv.get("decision_id")
                    tier = inv.get("weight_tier", "W5")
                    reason = (
                        f"SEMANTICA_INVARIANT_BLOCKED [{ckey} {tier}] {expr} violated at "
                        f"{Path(ve.file_path).name}:{hit.lineno} — {hit.detail}. "
                        f"Remedy: preserve invariant OR call semantica_override_decision("
                        f"project='{project}', target_decision_id='{did}', evidence_refs=[...])."
                    )
                    scs_store.log_hook_event(
                        session_id=session_id,
                        project=project,
                        hook_id="H3A_EDIT_GUARD",
                        verdict="deny",
                        token="SEMANTICA_INVARIANT_BLOCKED",
                        latency_ms=lat_ms,
                        detail={
                            "file": ve.file_path,
                            "line": hit.lineno,
                            "decision_id": did,
                            "canonical_key": ckey,
                            "expr": expr,
                        },
                        db_path=db_path,
                    )
                    return {"decision": "deny", "reason": reason}

        # 2. L2 H3b (+ H11b example-project single-POST batch when example_app_domain active) or 15-min W5 Prose Law Cue
        # Strictly ONE batched HTTP POST per project group in PreToolUse (1 POST total for same-project batches)!
        min_l2_lines = 1 if example_app_active else 3
        l2_eligible: list[tuple[VirtualEdit, list[dict[str, Any]]]] = []
        l2_fallback_reminders: list[tuple[str, list[dict[str, Any]]]] = []

        for ve in proj_edits:
            if ve.patch_mismatch:
                continue
            bname = Path(ve.file_path).name
            bound_w5 = idx.w5_prose_by_file.get(bname) or []
            if not bound_w5 and not ng_judge_context and not example_app_active:
                continue
            if enable_l2 and ve.changed_line_count >= min_l2_lines and (bound_w5 or ng_judge_context or example_app_active):
                l2_eligible.append((ve, bound_w5))
            elif bound_w5:
                l2_fallback_reminders.append((bname, bound_w5))

        if l2_eligible:
            merged_w5: list[dict[str, Any]] = []
            seen_w5_ids: set[str] = set()
            for _ve, bw in l2_eligible:
                for d in bw:
                    did_k = str(d.get("decision_id") or d.get("canonical_key") or id(d))
                    if did_k not in seen_w5_ids:
                        seen_w5_ids.add(did_k)
                        merged_w5.append(d)

            if len(l2_eligible) == 1:
                comb_ve = l2_eligible[0][0]
                batch_paths = [comb_ve.file_path]
            else:
                per_file_cap = max(1200, 8200 // len(l2_eligible))
                parts: list[str] = []
                batch_paths = []
                total_changed = 0
                for ve_i, _bw in l2_eligible:
                    batch_paths.append(ve_i.file_path)
                    total_changed += ve_i.changed_line_count
                    parts.append(f"--- file: {ve_i.file_path} ---\n{(ve_i.diff_hunk or '')[:per_file_cap]}")
                comb_ve = VirtualEdit(
                    file_path=batch_paths[0],
                    disk_text="",
                    virtual_text="",
                    touched_lines=frozenset(),
                    diff_hunk="\n\n".join(parts)[:8500],
                    changed_line_count=total_changed,
                )

            if example_app_active:
                import scs_example_app_firewall
                l2_res = scs_example_app_firewall.evaluate_example_app_pre_l2(
                    project=project,
                    file_path=comb_ve.file_path,
                    file_paths=batch_paths,
                    diff_hunk=comb_ve.diff_hunk,
                    w5_decisions=merged_w5,
                    session_id=session_id,
                    root=root,
                    db_path=db_path,
                )
            else:
                l2_res = _try_l2_h3b(
                    project=project,
                    ve=comb_ve,
                    w5_decisions=merged_w5,
                    session_id=session_id,
                    db_path=db_path,
                    extra_graph_context=ng_judge_context,
                )
            if l2_res is not None:
                if l2_res.get("decision") == "deny":
                    return l2_res
                if l2_res.get("systemMessage"):
                    warnings.append(str(l2_res["systemMessage"]))
            else:
                for ve_i, bw in l2_eligible:
                    if bw:
                        l2_fallback_reminders.append((Path(ve_i.file_path).name, bw))

        for bname, bound_w5 in l2_fallback_reminders:
            if scs_store.should_emit_reminder(session_id, project, bname, db_path=db_path):
                top_keys = ", ".join(str(d.get("canonical_key") or d.get("decision_id")) for d in bound_w5[:4])
                warnings.append(
                    f"[SEMANTICA W5 CUE | {project}/{bname}] {len(bound_w5)} SEALED W5 prose decisions "
                    f"bound ({top_keys}). Verify compliance before modifying behavior."
                )

        allowed_projects.append(project)
        lat_ms = (time.perf_counter() - t0) * 1000.0
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H3A_EDIT_GUARD",
            verdict="allow",
            token="SCS_EDIT_ALLOW",
            latency_ms=lat_ms,
            detail={"files": proj_paths, "warnings": len(warnings)},
            db_path=db_path,
        )

    if warnings:
        return {"systemMessage": "\n".join(warnings)}
    return {}

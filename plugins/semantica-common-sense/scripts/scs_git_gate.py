#!/usr/bin/env python3
"""scs_git_gate.py — L4 H6 Staged Git-Diff Anti-Regression Gate v2 (+ Plane-5 Graphify 1-Hop Callers).

Hard-fail gate (zero advisory-only fallback):
  - Exit 0: clean (no violated SEALED invariants)
  - Exit 2: SEMANTICA_REGRESSION_BLOCKED or SCS_STORE_CORRUPT
  - Supports all 7 mechanical DSL forms via scs_edit_guard.evaluate_invariant_hits().
  - Expands staged changed files with 1-hop AST callers from Plane-5 Graphify
    (`Workspace/CODEBASE_GRAPHS/<project>/working-src/graph.json`); if Graphify
    snapshot is missing/stale, emits loud `SCS_GRAPHIFY_CALLERS_STALE` notice while
    STILL enforcing all direct bound_symbols hard-blocks.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_edit_guard  # noqa: E402
import scs_index  # noqa: E402

def get_codebase_graphs_root() -> Path:
    override = os.environ.get("AGY_CODEBASE_GRAPHS_ROOT", "").strip()
    return Path(override) if override else (Path.home() / "Workspace" / "CODEBASE_GRAPHS")


def expand_graphify_one_hop_callers(
    project: str,
    changed_files: list[str],
    repo: Path,
    *,
    cg_code_root: Path | None = None,
) -> tuple[list[str], list[str]]:
    """Return (extra_caller_files, notices). Emits SCS_GRAPHIFY_CALLERS_STALE if missing/stale."""
    notices: list[str] = []
    code_root = cg_code_root or get_codebase_graphs_root()
    gpath = code_root / project / "working-src" / "graph.json"
    if not gpath.is_file():
        notices.append(f"SCS_GRAPHIFY_CALLERS_STALE: missing {gpath}")
        return [], notices

    # Freshness check against repo HEAD commit timestamp if git repo
    try:
        head_proc = subprocess.run(
            ["git", "-C", str(repo), "log", "-1", "--format=%ct"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=2.0,
        )
        if head_proc.returncode == 0 and head_proc.stdout.strip().isdigit():
            head_ts = int(head_proc.stdout.strip())
            if gpath.stat().st_mtime < head_ts - 5:
                notices.append(f"SCS_GRAPHIFY_CALLERS_STALE: {gpath} older than HEAD ({int(gpath.stat().st_mtime)} < {head_ts})")
    except Exception as _exc:
        sys.stderr.write(f"[scs_git_gate] {type(_exc).__name__}: {_exc}\n")

    try:
        raw = json.loads(gpath.read_text(encoding="utf-8"))
    except Exception as exc:
        notices.append(f"SCS_GRAPHIFY_CALLERS_STALE: unreadable {gpath}: {exc}")
        return [], notices

    subdir = ""
    meta_path = gpath.parent / "meta.json"
    if meta_path.is_file():
        try:
            meta_obj = json.loads(meta_path.read_text(encoding="utf-8"))
            subdir = str(meta_obj.get("subdir") or "").strip().strip("/")
        except Exception:
            subdir = ""

    def _normalize_graph_file(raw_sf: str) -> str:
        sf_clean = raw_sf.replace("\\", "/").strip().lstrip("./")
        if not sf_clean:
            return ""
        if (repo / sf_clean).is_file():
            return sf_clean
        if subdir and (repo / subdir / sf_clean).is_file():
            return f"{subdir}/{sf_clean}"
        return sf_clean

    nodes = raw.get("nodes") or []
    edges = raw.get("links") or raw.get("edges") or []
    node_to_file: dict[str, str] = {}
    changed_set = {f.replace("\\", "/").lstrip("./") for f in changed_files}
    changed_node_ids: set[str] = set()

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        sf_raw = str(n.get("source_file") or n.get("file") or "").strip()
        if not nid or not sf_raw:
            continue
        sf_norm = _normalize_graph_file(sf_raw)
        if not sf_norm:
            continue
        node_to_file[nid] = sf_norm
        if sf_norm in changed_set:
            changed_node_ids.add(nid)

    caller_files: list[str] = []
    seen: set[str] = set(changed_set)
    for e in edges:
        if not isinstance(e, dict):
            continue
        src = str(e.get("source") or "")
        tgt = str(e.get("target") or "")
        # Caller -> Callee edge: if target is in changed file, source is a 1-hop caller!
        if tgt in changed_node_ids and src in node_to_file:
            cand_rel = node_to_file[src]
            if cand_rel not in seen and (repo / cand_rel).is_file():
                seen.add(cand_rel)
                caller_files.append(cand_rel)

    return caller_files, notices


def git_changed_files(repo: Path, staged: bool, rev_range: str | None) -> list[str]:
    if staged:
        cmd = ["git", "-C", str(repo), "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
    else:
        cmd = ["git", "-C", str(repo), "diff", "--name-only", "--diff-filter=ACMR", rev_range or "HEAD"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"SEMANTICA_GIT_DIFF_FAILED: {proc.stderr.strip()}")
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def read_file_content(repo: Path, rel_path: str, staged: bool) -> str | None:
    if staged:
        proc = subprocess.run(
            ["git", "-C", str(repo), "show", f":{rel_path}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if proc.returncode == 0:
            return proc.stdout
    full = repo / rel_path
    return full.read_text(encoding="utf-8", errors="replace") if full.is_file() else None


def _collect_all_defs(source: str) -> dict[str, tuple[str, int, bool]]:
    """Return {qual_name: (short_name, lineno, has_external_decorator)} for top-level defs AND class methods (NEW-09(3))."""
    out: dict[str, tuple[str, int, bool]] = {}
    if not source.strip():
        return out
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out

    builtin_decs = {"staticmethod", "classmethod", "property", "lru_cache", "cache"}

    def _has_ext_decorator(fn_node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        for dec in fn_node.decorator_list:
            dname = dec.id if isinstance(dec, ast.Name) else (dec.attr if isinstance(dec, ast.Attribute) else "")
            if dname not in builtin_decs:
                return True
        return False

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = (node.name, int(getattr(node, "lineno", 1)), _has_ext_decorator(node))
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qname = f"{node.name}.{child.name}"
                    out[qname] = (child.name, int(getattr(child, "lineno", 1)), _has_ext_decorator(child))
    return out


def _top_level_defs(source: str) -> dict[str, int]:
    """Backward-compatible wrapper returning {func_name: lineno} for top-level def/async def."""
    return {q: ln for q, (_sn, ln, _ext) in _collect_all_defs(source).items() if "." not in q}


def _collect_refs_in_node(node: ast.AST) -> set[str]:
    refs: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            refs.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            refs.add(sub.attr)
        elif isinstance(sub, ast.ImportFrom):
            for alias in sub.names:
                refs.add(alias.name)
    return refs


def _collect_outside_and_def_refs(
    source: str,
    skip_qual_names: set[str],
) -> tuple[set[str], dict[str, set[str]]]:
    """Return `(outside_refs, body_refs_by_qual)` separating existing-code references from newly-added def bodies."""
    outside: set[str] = set()
    def_bodies: dict[str, set[str]] = {}
    if not source.strip():
        return outside, def_bodies
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return outside, def_bodies

    def _walk(node: ast.AST, class_prefix: str = "") -> None:
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                outside.update(_collect_refs_in_node(base))
            for kw in node.keywords:
                outside.update(_collect_refs_in_node(kw))
            for dec in node.decorator_list:
                outside.update(_collect_refs_in_node(dec))
            for stmt in node.body:
                _walk(stmt, class_prefix=node.name)
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qname = f"{class_prefix}.{node.name}" if class_prefix else node.name
            if qname in skip_qual_names:
                # Decorators & defaults belong to module/class evaluation; body belongs strictly to the new def!
                for dec in node.decorator_list:
                    outside.update(_collect_refs_in_node(dec))
                body_refs: set[str] = set()
                for stmt in node.body:
                    body_refs.update(_collect_refs_in_node(stmt))
                def_bodies[qname] = body_refs
                return
        if isinstance(node, ast.Name):
            outside.add(node.id)
        elif isinstance(node, ast.Attribute):
            outside.add(node.attr)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                outside.add(alias.name)
        for child in ast.iter_child_nodes(node):
            _walk(child, class_prefix=class_prefix)

    _walk(tree)
    return outside, def_bodies


def check_dead_new_functions(
    *,
    project: str,
    repo: Path,
    changed_files: list[str],
    file_texts: dict[str, str],
    staged: bool = False,
    rev_range: str = "",
    cg_code_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Detect newly added unreachable production functions & class methods (M-83 -> SCS_DEAD_FUNCTION_BLOCKED).

    Uses directed AST reachability BFS seeded from existing production code (outside all newly added def bodies)
    so BOTH uncalled class methods AND isolated mutually-calling dead cycles (`dead_a <-> dead_b`) are caught (NEW-09(3)).
    """
    target_py = [
        rf for rf in changed_files
        if rf.replace("\\", "/").startswith("src/example_app_v4/")
        and rf.endswith(".py")
        and not Path(rf).name.startswith("test_")
    ]
    if not target_py:
        return []

    # Gather all production module texts under src/example_app_v4/ (preferring staged file_texts)
    pkg_dir = repo / "src" / "example_app_v4"
    pkg_texts: dict[str, str] = {}
    if pkg_dir.is_dir():
        for p in sorted(pkg_dir.rglob("*.py")):
            if "__pycache__" in p.parts or p.name.startswith("test_"):
                continue
            rel = str(p.relative_to(repo)).replace("\\", "/")
            pkg_texts[rel] = file_texts.get(rel) if rel in file_texts else p.read_text(encoding="utf-8", errors="replace")
    for rf in target_py:
        if rf in file_texts:
            pkg_texts[rf] = file_texts[rf]

    base_ref = "HEAD" if staged or not rev_range else rev_range.split("..", 1)[0] or "HEAD"
    exempt_names = {"main", "_self_test", "cli"}

    # 1. Enumerate every newly added top-level function & class method across all target_py files
    added_by_file: dict[str, set[str]] = {}
    added_meta: dict[str, tuple[str, str, str, int, bool]] = {}  # def_id -> (rf, qname, short_name, lineno, ext_dec)
    for rf in target_py:
        new_src = file_texts.get(rf, "")
        new_defs = _collect_all_defs(new_src)
        if not new_defs:
            continue
        old_proc = subprocess.run(
            ["git", "-C", str(repo), "show", f"{base_ref}:{rf}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        old_defs = _collect_all_defs(old_proc.stdout) if old_proc.returncode == 0 else {}
        for qname, (sn, ln, ext_dec) in new_defs.items():
            if qname in old_defs:
                continue
            if sn in exempt_names or (sn.startswith("__") and sn.endswith("__")) or sn.startswith("test_"):
                continue
            def_id = f"{rf}::{qname}"
            added_by_file.setdefault(rf, set()).add(qname)
            added_meta[def_id] = (rf, qname, sn, ln, ext_dec)

    if not added_meta:
        return []

    # 2. Separate existing-code references (`outside_refs`) from newly-added def bodies (`body_refs`)
    outside_refs: set[str] = set()
    body_refs: dict[str, set[str]] = {}
    for mod_rel, mod_src in pkg_texts.items():
        skip_q = added_by_file.get(mod_rel, set())
        out_r, def_r = _collect_outside_and_def_refs(mod_src, skip_q)
        outside_refs.update(out_r)
        for qn, refs in def_r.items():
            body_refs[f"{mod_rel}::{qn}"] = refs

    # 3. Corroborate with Graphify in_deg ONLY from callers outside the newly-added short-name set
    added_short_names = {meta[2] for meta in added_meta.values()}
    code_root = cg_code_root or get_codebase_graphs_root()
    gpath = code_root / project / "working-src" / "graph.json"
    if gpath.is_file():
        try:
            raw = json.loads(gpath.read_text(encoding="utf-8"))
            id_to_name: dict[str, str] = {}
            for n in raw.get("nodes") or []:
                if isinstance(n, dict) and n.get("id"):
                    nm = str(n.get("name") or n.get("label") or "")
                    if nm:
                        id_to_name[str(n["id"])] = nm
            for e in raw.get("links") or raw.get("edges") or []:
                if isinstance(e, dict):
                    tgt = str(e.get("target") or "")
                    src = str(e.get("source") or "")
                    if tgt in id_to_name and src in id_to_name and src != tgt:
                        src_nm = id_to_name[src]
                        tgt_nm = id_to_name[tgt]
                        if src_nm not in added_short_names:
                            outside_refs.add(tgt_nm)
        except Exception as _exc:
            sys.stderr.write(f"[scs_git_gate] {type(_exc).__name__}: {_exc}\n")

    # 4. BFS reachability from existing production code (and externally-decorated entrypoints)
    live_ids: set[str] = set()
    queue: list[str] = []
    for def_id, (_rf, _qn, sn, _ln, ext_dec) in added_meta.items():
        if ext_dec or sn in outside_refs:
            live_ids.add(def_id)
            queue.append(def_id)

    while queue:
        cur = queue.pop(0)
        cur_refs = body_refs.get(cur, set())
        if not cur_refs:
            continue
        for cand_id, (_rf, _qn, sn, _ln, _ext_dec) in added_meta.items():
            if cand_id not in live_ids and sn in cur_refs:
                live_ids.add(cand_id)
                queue.append(cand_id)

    # 5. Any newly added def NOT reached from existing code is dead (even inside an isolated cycle a <-> b)
    violations: list[dict[str, Any]] = []
    for def_id, (rf, qname, _sn, ln, _ext_dec) in added_meta.items():
        if def_id not in live_ids:
            violations.append({
                "decision_id": "PCSF-AP-04",
                "canonical_key": "SCS_DEAD_FUNCTION_BLOCKED",
                "weight_tier": "W5",
                "invariant_expr": "dead_new_function_in_deg_zero",
                "location": f"{rf}:{ln}",
                "via_graphify_caller": False,
                "detail": (
                    f"SCS_DEAD_FUNCTION_BLOCKED: Newly added callable `{qname}` in `{rf}` is unreachable from "
                    "existing production code (M-83 dead side-builder/cycle anti-pattern). Wire it into the live call path or delete it."
                ),
                "remedy": f"Wire `{qname}` into the live production entrypoint/caller in `src/example_app_v4/` or remove it.",
            })
    return violations


def run_git_gate(
    *,
    project: str,
    repo: Path,
    staged: bool = False,
    rev_range: str = "",
    audit_dir: str = "",
    use_graphify: bool = True,
    root: Path | None = None,
    code_graphs_root: Path | None = None,
) -> tuple[int, dict[str, Any]]:
    try:
        idx = scs_index.load_project_index(project, root=root)
    except scs_index.ScsStoreCorruptError as exc:
        return 2, {"ok": False, "error": exc.token, "detail": exc.detail, "path": exc.path}

    notices: list[str] = []
    candidate_files: list[str] = []
    file_texts: dict[str, str] = {}
    expanded_callers: list[str] = []

    changed_only: set[str] = set()
    if audit_dir:
        adir = Path(audit_dir).resolve()
        if not adir.is_dir():
            return 2, {"ok": False, "error": "SEMANTICA_AUDIT_DIR_NOT_FOUND", "detail": str(adir)}
        for p in sorted(adir.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".pine", ".sh", ".ts", ".js", ".mjs"):
                if any(part in ("__pycache__", "node_modules", ".git") for part in p.parts):
                    continue
                rel = str(p.relative_to(adir))
                candidate_files.append(rel)
                changed_only.add(rel)
                file_texts[rel] = p.read_text(encoding="utf-8", errors="replace")
    else:
        changed = git_changed_files(repo, staged=staged, rev_range=rev_range or None)
        changed_only = set(changed)
        candidate_files = list(changed)
        if use_graphify and changed:
            expanded_callers, g_notices = expand_graphify_one_hop_callers(
                project, changed, repo, cg_code_root=code_graphs_root
            )
            notices.extend(g_notices)
            candidate_files.extend(expanded_callers)
        for rel in candidate_files:
            txt = read_file_content(repo, rel, staged=(staged and rel in changed_only))
            if txt is not None:
                file_texts[rel] = txt

    # Collect immutable prefixes from index so sibling lookup for contains_symbol never crosses immutable trees
    immutable_prefixes = [
        str(inv.get("invariant_expr") or "").split(":", 1)[1].strip().strip("/")
        for inv in idx.mechanical_invariants
        if str(inv.get("invariant_expr") or "").strip().startswith("immutable_path:")
    ]

    def _is_immutable_rel(rel_path: str) -> bool:
        norm = rel_path.replace("\\", "/")
        return any(
            pfx and (norm == pfx or norm.startswith(pfx + "/") or f"/{pfx}/" in f"/{norm}")
            for pfx in immutable_prefixes
        )

    checked_decisions = 0
    violations: list[dict[str, Any]] = []
    for inv in idx.mechanical_invariants:
        expr = str(inv.get("invariant_expr") or "").strip()
        if not expr:
            continue
        scope_files = [rf for rf in candidate_files if rf in changed_only] if expr.startswith("immutable_path:") else candidate_files
        matched = [rf for rf in scope_files if scs_edit_guard.match_file_to_invariant(rf, inv)]
        if not matched:
            continue
        checked_decisions += 1
        if expr.startswith("contains_symbol:"):
            tok = expr.split(":", 1)[1].strip()
            found = any(tok in file_texts.get(rf, "") for rf in matched)
            if not found and not audit_dir:
                # Also check untouched sibling bound files in the repo (e.g. e3_trades.py when only e4_rockets.py changed)
                sibling_hints: list[str] = list(inv.get("files") or [])
                for sym in inv.get("bound_symbols") or []:
                    fp = str(sym).split("::", 1)[0].strip()
                    if fp:
                        sibling_hints.append(fp)
                for hint in sibling_hints:
                    h_clean = hint.replace("\\", "/").strip()
                    if not h_clean or "*" in h_clean:
                        continue
                    cands: list[Path] = []
                    if (repo / h_clean).is_file():
                        cands = [repo / h_clean]
                    else:
                        cands = [
                            p for p in repo.rglob(Path(h_clean).name)
                            if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts
                        ]
                    for cp in cands:
                        rel_cp = str(cp.relative_to(repo)).replace("\\", "/")
                        if _is_immutable_rel(rel_cp):
                            continue
                        txt_cp = file_texts.get(rel_cp)
                        if txt_cp is None:
                            txt_cp = read_file_content(repo, rel_cp, staged=(staged and rel_cp in changed_only)) or ""
                        if tok in txt_cp:
                            found = True
                            break
                    if found:
                        break
            if not found:
                rf0 = matched[0]
                violations.append({
                    "decision_id": inv["decision_id"],
                    "canonical_key": inv.get("canonical_key") or inv["decision_id"],
                    "weight_tier": inv.get("weight_tier", "W5"),
                    "invariant_expr": expr,
                    "location": f"{rf0}:1",
                    "via_graphify_caller": rf0 in expanded_callers,
                    "detail": f"Required symbol/token {tok!r} missing across all bound files ({', '.join(matched)})",
                    "remedy": (
                        f"Revert regression OR call semantica_override_decision("
                        f"project='{project}', target_decision_id='{inv['decision_id']}', evidence_refs=[...])"
                    ),
                })
            continue
        for rf in matched:
            hits = scs_edit_guard.evaluate_invariant_hits(expr, rf, file_texts.get(rf, ""))
            for h in hits:
                violations.append({
                    "decision_id": inv["decision_id"],
                    "canonical_key": inv.get("canonical_key") or inv["decision_id"],
                    "weight_tier": inv.get("weight_tier", "W5"),
                    "invariant_expr": expr,
                    "location": f"{rf}:{h.lineno}",
                    "via_graphify_caller": rf in expanded_callers,
                    "detail": h.detail,
                    "remedy": (
                        f"Revert regression OR call semantica_override_decision("
                        f"project='{project}', target_decision_id='{inv['decision_id']}', evidence_refs=[...])"
                    ),
                })

    if not audit_dir and changed_only:
        violations.extend(
            check_dead_new_functions(
                project=project,
                repo=repo,
                changed_files=sorted(changed_only),
                file_texts=file_texts,
                staged=staged,
                rev_range=rev_range,
                cg_code_root=code_graphs_root,
            )
        )

    dead_only = bool(violations) and all(v.get("canonical_key") == "SCS_DEAD_FUNCTION_BLOCKED" for v in violations)
    err_tok = None if not violations else ("SCS_DEAD_FUNCTION_BLOCKED" if dead_only else "SEMANTICA_REGRESSION_BLOCKED")
    result = {
        "ok": len(violations) == 0,
        "error": err_tok,
        "project": project,
        "sealed_total": idx.sealed_total,
        "checked_files": len(candidate_files),
        "graphify_expanded_callers": expanded_callers,
        "notices": notices,
        "checked_decisions": checked_decisions,
        "violation_count": len(violations),
        "violations": violations,
    }
    try:
        import scs_store as _scs_store
        _scs_store.log_hook_event(
            session_id=os.environ.get("AGY_SESSION_ID", "git-hook"),
            project=project,
            hook_id="H6_GIT_GATE",
            verdict="allow" if not violations else "block",
            token=err_tok or "SCS_GIT_GATE_PASS",
            latency_ms=0.0,
            detail={
                "checked_files": len(candidate_files),
                "graphify_expanded_callers": expanded_callers,
                "via_graphify_caller": any(bool(v.get("via_graphify_caller")) for v in violations),
                "violation_count": len(violations),
            },
        )
    except Exception as _exc:
        sys.stderr.write(f"[scs_git_gate] {type(_exc).__name__}: {_exc}\n")
    return (0 if not violations else 2), result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hard Git-Diff + Graphify 1-Hop Semantica Pre-Commit Gate")
    ap.add_argument("--project", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--rev-range", default="")
    ap.add_argument("--audit-dir", default="")
    ap.add_argument("--no-graphify", action="store_true")
    args = ap.parse_args(argv)
    rc, res = run_git_gate(
        project=args.project,
        repo=Path(args.repo).resolve(),
        staged=args.staged,
        rev_range=args.rev_range,
        audit_dir=args.audit_dir,
        use_graphify=not args.no_graphify,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

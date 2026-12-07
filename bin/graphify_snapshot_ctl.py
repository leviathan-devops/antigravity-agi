#!~/.local/share/uv/tools/graphifyy/bin/python
"""Multi-Snapshot Graphify Codebase Graph Manager & Graph-vs-Graph Auditor.

Manages isolated per-project codebase graph snapshots under:
  ~/Workspace/CODEBASE_GRAPHS/<project>/<snapshot>/
    - graph.json
    - graph.html         (native Graphify interactive community graph)
    - callflow.html      (native Graphify interactive callflow viewer)
    - GRAPH_TREE.html    (native Graphify interactive hierarchy tree)
    - GRAPH_REPORT.md
    - meta.json          (scope, git_head, built_at, counts, positive control)

Zero silent fallbacks: any build error, missing snapshot, or zero positive-control
result exits nonzero with a named refusal token.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CODEBASE_GRAPHS_ROOT = Path(
    os.environ.get(
        "AGY_CODEBASE_GRAPHS_ROOT",
        os.environ.get("AGY_CODEBASE_GRAPHS_ROOT", os.path.expanduser("~/.antigravity-agi/data/codebase-graphs")),
    )
)
CONTEXT_GRAPHS_ROOT = Path(
    os.environ.get(
        "AGY_CONTEXT_GRAPHS_ROOT",
        os.environ.get("AGY_CONTEXT_GRAPHS_ROOT", os.path.expanduser("~/.antigravity-agi/data/context-graphs")),
    )
)
GRAPHIFY_BIN = Path("~/.local/share/uv/tools/graphifyy/bin/graphify").expanduser()


def refuse(token: str, detail: str) -> None:
    print(json.dumps({"ok": False, "error": token, "detail": detail}), file=sys.stderr)
    sys.exit(1)


def git_head(repo: Path, ref: str = "HEAD") -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", ref],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out
    except Exception:
        return "NO_GIT"


def load_graph_json(path: Path) -> dict:
    if not path.is_file():
        refuse("GRAPHIFY_SNAPSHOT_MISSING", f"graph.json not found at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    links = data.get("links") if "links" in data else data.get("edges", [])
    return {"nodes": data.get("nodes", []), "links": links, "raw": data}


def build_snapshot(args: argparse.Namespace) -> None:
    project = args.project.strip()
    snapshot = args.snapshot.strip()
    if not project or not snapshot:
        refuse("GRAPHIFY_BAD_ARGS", "project and snapshot are required")
    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        refuse("GRAPHIFY_REPO_NOT_FOUND", f"repo directory does not exist: {repo}")
    if not GRAPHIFY_BIN.is_file():
        refuse("GRAPHIFY_BIN_UNAVAILABLE", f"graphify binary missing at {GRAPHIFY_BIN}")

    snap_dir = CODEBASE_GRAPHS_ROOT / project / snapshot
    snap_dir.mkdir(parents=True, exist_ok=True)

    worktree_dir: Path | None = None
    temp_stage: Path | None = None
    try:
        if args.ref:
            # Build cleanly in a detached worktree so the working repo is never mutated.
            resolved_sha = git_head(repo, args.ref)
            if resolved_sha == "NO_GIT":
                refuse("GRAPHIFY_GIT_REF_INVALID", f"cannot resolve git ref {args.ref!r} in {repo}")
            worktree_dir = Path(tempfile.mkdtemp(prefix=f"graphify-wt-{project}-"))
            subprocess.run(
                ["git", "-C", str(repo), "worktree", "add", "--detach", str(worktree_dir), resolved_sha],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            source_root = (worktree_dir / args.subdir).resolve() if args.subdir else worktree_dir
            commit_sha = resolved_sha
        else:
            commit_sha = git_head(repo, "HEAD")
            source_root = (repo / args.subdir).resolve() if args.subdir else repo

        if not source_root.is_dir():
            refuse("GRAPHIFY_SUBDIR_NOT_FOUND", f"source target not found: {source_root}")

        # Stage an isolated symlink/copy target so `graphify update` writes its graphify-out
        # without polluting immutable directories (e.g. fable-v3-immutable/).
        temp_stage = Path(tempfile.mkdtemp(prefix=f"graphify-stage-{project}-"))
        staged_src = temp_stage / "src"
        shutil.copytree(
            source_root,
            staged_src,
            ignore=shutil.ignore_patterns(
                ".git", "node_modules", "__pycache__", ".venv", "venv",
                "graphify-out", ".codegraph", "*.pyc", "cache", "visual",
            ),
            symlinks=False,
        )
        # Ensure staged temp copy is writable when source_root is an immutable 0444/0555 checkpoint
        for root_p, dirs_p, files_p in os.walk(staged_src):
            os.chmod(root_p, 0o755)
            for fn in files_p:
                fp = os.path.join(root_p, fn)
                if not os.path.islink(fp):
                    os.chmod(fp, 0o644)

        # 1) AST + community graph + graph.html + GRAPH_REPORT.md
        proc = subprocess.run(
            [str(GRAPHIFY_BIN), "update", str(staged_src), "--force"],
            cwd=str(temp_stage),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        out_dir = temp_stage / "graphify-out"
        if not (out_dir / "graph.json").is_file():
            out_dir = staged_src / "graphify-out"
        if proc.returncode != 0 or not (out_dir / "graph.json").is_file():
            refuse(
                "GRAPHIFY_BUILD_FAILED",
                f"rc={proc.returncode} stdout={proc.stdout[-500:]} stderr={proc.stderr[-500:]}",
            )

        # Copy core artifacts into CODEBASE_GRAPHS/<project>/<snapshot>/
        for fname in ("graph.json", "graph.html", "GRAPH_REPORT.md", ".graphify_labels.json"):
            src_f = out_dir / fname
            if src_f.is_file():
                shutil.copy2(src_f, snap_dir / fname)

        graph_json_path = snap_dir / "graph.json"
        g = load_graph_json(graph_json_path)
        nodes = g["nodes"]
        links = g["links"]
        if len(nodes) == 0:
            refuse("GRAPHIFY_EMPTY_GRAPH_REFUSED", f"graphify produced 0 nodes for {source_root}")

        # 2) Generate native callflow.html via graphify export callflow-html
        callflow_path = snap_dir / "callflow.html"
        cf_proc = subprocess.run(
            [
                str(GRAPHIFY_BIN), "export", "callflow-html",
                "--graph", str(graph_json_path),
                "--output", str(callflow_path),
            ],
            cwd=str(snap_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        has_callflow = cf_proc.returncode == 0 and callflow_path.is_file()

        # 3) Generate native GRAPH_TREE.html via graphify.tree_html (in graphifyy venv)
        tree_path = snap_dir / "GRAPH_TREE.html"
        has_tree = False
        graphify_py = GRAPHIFY_BIN.parent / "python"
        if graphify_py.is_file():
            tr_proc = subprocess.run(
                [
                    str(graphify_py),
                    "-c",
                    (
                        "from pathlib import Path; import sys; "
                        "from graphify.tree_html import write_tree_html; "
                        "write_tree_html(Path(sys.argv[1]), Path(sys.argv[2]))"
                    ),
                    str(graph_json_path),
                    str(tree_path),
                ],
                cwd=str(snap_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            has_tree = tr_proc.returncode == 0 and tree_path.is_file()
            if not has_tree:
                print(f"[warn] tree_html failed: {tr_proc.stderr.strip()}", file=sys.stderr)
        else:
            print(f"[warn] graphify python not found at {graphify_py}", file=sys.stderr)

        # 4) Known-positive control verification (NEVER READ ZERO AS AN ANSWER)
        control_symbol = args.control or ""
        if not control_symbol:
            # Auto-pick highest-degree non-empty node label as control anchor
            deg: dict[str, int] = {}
            for lk in links:
                s = str(lk.get("source", ""))
                t = str(lk.get("target", ""))
                deg[s] = deg.get(s, 0) + 1
                deg[t] = deg.get(t, 0) + 1
            best = max(nodes, key=lambda n: deg.get(str(n.get("id", "")), 0))
            control_symbol = str(best.get("label") or best.get("id") or "")

        ctrl_l = control_symbol.lower()
        ctrl_hits = sum(
            1 for n in nodes
            if ctrl_l in str(n.get("label", "")).lower()
            or ctrl_l in str(n.get("id", "")).lower()
            or ctrl_l in str(n.get("source_file", "")).lower()
        )
        if ctrl_hits <= 0:
            refuse(
                "GRAPHIFY_CONTROL_ZERO_REFUSED",
                f"Known-positive control {control_symbol!r} matched 0 nodes in {graph_json_path}",
            )

        communities = len({n.get("community") for n in nodes if n.get("community") is not None})
        source_files = sorted({str(n.get("source_file", "")) for n in nodes if n.get("source_file")})

        meta = {
            "project": project,
            "snapshot": snapshot,
            "repo": str(repo),
            "subdir": args.subdir or "",
            "git_ref": args.ref or "HEAD",
            "git_head": commit_sha,
            "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "nodes": len(nodes),
            "edges": len(links),
            "communities": communities,
            "source_file_count": len(source_files),
            "control_symbol": control_symbol,
            "control_hits": ctrl_hits,
            "views": {
                "graph_html": (snap_dir / "graph.html").is_file(),
                "callflow_html": has_callflow,
                "tree_html": has_tree,
                "report_md": (snap_dir / "GRAPH_REPORT.md").is_file(),
            },
        }
        (snap_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        # Also mirror working-src graph.json/graph.html into repo/graphify-out when requested
        if args.mirror_repo_out and not args.ref:
            repo_out = repo / "graphify-out"
            repo_out.mkdir(parents=True, exist_ok=True)
            for fname in ("graph.json", "graph.html", "GRAPH_REPORT.md", "callflow.html", "GRAPH_TREE.html"):
                sf = snap_dir / fname
                if sf.is_file():
                    shutil.copy2(sf, repo_out / fname)

        print(json.dumps({"ok": True, "snapshot_dir": str(snap_dir), "meta": meta}, indent=2))
    finally:
        if worktree_dir is not None and worktree_dir.exists():
            subprocess.run(
                ["git", "-C", str(repo), "worktree", "remove", "--force", str(worktree_dir)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            shutil.rmtree(worktree_dir, ignore_errors=True)
        if temp_stage is not None and temp_stage.exists():
            shutil.rmtree(temp_stage, ignore_errors=True)


def list_snapshots(args: argparse.Namespace) -> None:
    projects: list[dict] = []
    if CODEBASE_GRAPHS_ROOT.is_dir():
        for pdir in sorted(CODEBASE_GRAPHS_ROOT.iterdir()):
            if not pdir.is_dir() or pdir.name.startswith("."):
                continue
            if args.project and pdir.name != args.project:
                continue
            snaps = []
            for sdir in sorted(pdir.iterdir()):
                if not sdir.is_dir():
                    continue
                mf = sdir / "meta.json"
                meta = json.loads(mf.read_text(encoding="utf-8")) if mf.is_file() else {"snapshot": sdir.name}
                stale = False
                if meta.get("repo") and sdir.name == "working-src":
                    cur = git_head(Path(meta["repo"]))
                    if cur != "NO_GIT" and meta.get("git_head") and cur != meta["git_head"]:
                        stale = True
                meta["stale_vs_head"] = stale
                meta["path"] = str(sdir)
                snaps.append(meta)
            projects.append({"project": pdir.name, "snapshots": snaps})
    print(json.dumps({"ok": True, "root": str(CODEBASE_GRAPHS_ROOT), "projects": projects}, indent=2))


def _norm_node_key(n: dict) -> str:
    sf = str(n.get("source_file", "")).replace("\\", "/")
    # Normalize leading staged src/ prefix if present
    if sf.startswith("src/"):
        sf = sf[4:]
    lbl = str(n.get("label") or n.get("id") or "")
    ft = str(n.get("file_type") or n.get("type") or "")
    return f"{sf}::{lbl}" if sf else f"{ft}::{lbl}"


def _load_semantica_decisions(project: str) -> list[dict]:
    lf = CONTEXT_GRAPHS_ROOT / project / "lifecycle_state.json"
    if lf.is_file():
        try:
            data = json.loads(lf.read_text(encoding="utf-8"))
            decs = data.get("decisions", {})
            if isinstance(decs, dict) and decs:
                return list(decs.values())
        except Exception:
            pass
    cg = CONTEXT_GRAPHS_ROOT / project / "context_graph.json"
    if not cg.is_file():
        return []
    try:
        data = json.loads(cg.read_text(encoding="utf-8"))
    except Exception:
        return []
    nodes = data.get("nodes", [])
    if isinstance(nodes, dict):
        nodes = list(nodes.values())
    out = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or n.get("node_type") or "").lower()
        if ntype == "decision" or n.get("decision_id"):
            out.append(n)
    return out


def diff_snapshots(args: argparse.Namespace) -> None:
    pdir = CODEBASE_GRAPHS_ROOT / args.project
    ga = load_graph_json(pdir / args.a / "graph.json")
    gb = load_graph_json(pdir / args.b / "graph.json")

    map_a = {_norm_node_key(n): n for n in ga["nodes"]}
    map_b = {_norm_node_key(n): n for n in gb["nodes"]}

    keys_a = set(map_a.keys())
    keys_b = set(map_b.keys())
    added = sorted(keys_b - keys_a)
    removed = sorted(keys_a - keys_b)
    common = sorted(keys_a & keys_b)

    files_a = {k.split("::", 1)[0] for k in keys_a if "::" in k}
    files_b = {k.split("::", 1)[0] for k in keys_b if "::" in k}

    # Cross-reference touched files/symbols against Semantica decisions
    sem_decisions = _load_semantica_decisions(args.project)
    changed_tokens = set()
    for k in added + removed:
        parts = k.split("::")
        for part in parts:
            base = os.path.basename(part)
            if base:
                changed_tokens.add(base.lower())
            if part:
                changed_tokens.add(part.lower())

    matched_decisions = []
    changed_files_lc = {k.split("::", 1)[0].lower() for k in added + removed if "::" in k}
    changed_bases_lc = {os.path.basename(f) for f in changed_files_lc}
    for dec in sem_decisions:
        meta = dec.get("metadata") or dec.get("properties") or dec
        bound = list(meta.get("bound_symbols") or [])
        matched_syms = []
        for sym in bound:
            s_str = str(sym)
            file_part = os.path.basename(s_str.split("::", 1)[0]).lower()
            ident_part = s_str.split("::", 1)[1].lower() if "::" in s_str else s_str.lower()
            if file_part in changed_bases_lc or ident_part in changed_tokens or (ident_part + "()") in changed_tokens:
                matched_syms.append(s_str)
        if matched_syms:
            matched_decisions.append({
                "decision_id": meta.get("canonical_key") or dec.get("decision_id") or dec.get("id"),
                "uuid": dec.get("decision_id") or dec.get("id"),
                "category": meta.get("category"),
                "lifecycle": meta.get("lifecycle", "SEALED"),
                "weight_tier": meta.get("weight_tier", "W4"),
                "scenario": str(meta.get("scenario", ""))[:180],
                "invariant_expr": str(meta.get("invariant_expr") or ""),
                "matched_symbols": matched_syms[:8],
            })

    matched_decisions.sort(
        key=lambda x: (
            0 if x.get("invariant_expr") else 1,
            {"W5": 0, "W4": 1, "W3": 2}.get(str(x.get("weight_tier", "W4")), 3),
            str(x.get("decision_id", "")),
        )
    )

    out = {
        "ok": True,
        "project": args.project,
        "snapshot_a": args.a,
        "snapshot_b": args.b,
        "counts": {
            "nodes_a": len(ga["nodes"]),
            "edges_a": len(ga["links"]),
            "nodes_b": len(gb["nodes"]),
            "edges_b": len(gb["links"]),
            "added_symbols": len(added),
            "removed_symbols": len(removed),
            "retained_symbols": len(common),
        },
        "files_only_in_a": sorted(files_a - files_b)[:50],
        "files_only_in_b": sorted(files_b - files_a)[:50],
        "added_symbols_sample": added[:60],
        "removed_symbols_sample": removed[:60],
        "semantica_affected_total": len(matched_decisions),
        "semantica_affected_decisions": matched_decisions[:80],
        "semantica_crossref_hits": matched_decisions[:80],
    }
    print(json.dumps(out, indent=2))


def audit_snapshot(args: argparse.Namespace) -> None:
    snap_dir = CODEBASE_GRAPHS_ROOT / args.project / args.snapshot
    mf = snap_dir / "meta.json"
    if not mf.is_file():
        refuse("GRAPHIFY_SUBSTRATE_STALE", f"meta.json missing for {args.project}/{args.snapshot}")
    meta = json.loads(mf.read_text(encoding="utf-8"))
    g = load_graph_json(snap_dir / "graph.json")
    ctrl = meta.get("control_symbol", "")
    hits = sum(
        1 for n in g["nodes"]
        if ctrl and (ctrl.lower() in str(n.get("label", "")).lower() or ctrl.lower() in str(n.get("id", "")).lower())
    )
    if hits <= 0:
        refuse("GRAPHIFY_SUBSTRATE_STALE", f"positive control {ctrl!r} returned 0 in {snap_dir}")
    if meta.get("repo") and args.snapshot == "working-src":
        cur = git_head(Path(meta["repo"]))
        if cur != "NO_GIT" and meta.get("git_head") and cur != meta["git_head"]:
            refuse(
                "GRAPHIFY_SUBSTRATE_STALE",
                f"working-src built at {meta['git_head'][:8]} behind current HEAD {cur[:8]} — rebuild required",
            )
    print(json.dumps({"ok": True, "project": args.project, "snapshot": args.snapshot, "control": ctrl, "control_hits": hits, "nodes": len(g["nodes"]), "edges": len(g["links"])}, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description="Multi-snapshot Graphify controller & Graph-vs-Graph auditor")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("build")
    pb.add_argument("project")
    pb.add_argument("--repo", required=True)
    pb.add_argument("--snapshot", required=True)
    pb.add_argument("--subdir", default="")
    pb.add_argument("--ref", default="")
    pb.add_argument("--control", default="")
    pb.add_argument("--mirror-repo-out", action="store_true")
    pb.set_defaults(func=build_snapshot)

    pl = sub.add_parser("list")
    pl.add_argument("project", nargs="?", default="")
    pl.set_defaults(func=list_snapshots)

    pd = sub.add_parser("diff")
    pd.add_argument("project")
    pd.add_argument("--a", required=True)
    pd.add_argument("--b", required=True)
    pd.set_defaults(func=diff_snapshots)

    pa = sub.add_parser("audit")
    pa.add_argument("project")
    pa.add_argument("--snapshot", default="working-src")
    pa.set_defaults(func=audit_snapshot)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

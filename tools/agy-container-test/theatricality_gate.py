#!/usr/bin/env python3
"""theatricality_gate.py — Universal Reject-Only Mechanical Theatricality Audit Gate (Lock 20).

Generalized from DomainApp V4 `reality_gate.py` + `detect-theatrical-code.sh` and wired into
`goal_closure_ledger.py` / `testing_lifecycle_ledger.py` as Lock 20.

CRITICAL IMMUTABLE LAW (REJECT-ONLY):
  - This gate NEVER emits "PASS", "OK", "READY", or "VERIFIED".
  - Exit 2 -> THEATRICALITY_REJECTED (one or more mechanical/spec-vs-graph rejections fired)
           -> THEATRICALITY_GATE_UNAVAILABLE (fail-closed: graphify missing/failed or :8090 down)
  - Exit 0 -> ZERO_REJECTIONS_DETECTED (literally: no rejection rule fired on this tree_sha256;
              never a certification of product quality).

Two-Key Architecture:
  Step 0 : Fresh Graphify codebase graph (`graphify extract --code-only --force --no-cluster`)
           bound to live `tree_sha256` (refuses stale/missing graphs).
  Key 1  : 8 Deterministic Mechanical Rejectors (0 LLM, Python + TS/JS AST + Graphify + Runtime):
             TR-01 DEAD_MODULE_THEATER       (prod_in_degree == 0 from registered entrypoints)
             TR-02 TEST_ONLY_ENGINE_ORPHAN   (test_callers > 0 AND prod_callers == 0)
             TR-03 DEAD_PRODUCER_OR_CHOKE    (0 prod consumers OR >75% truncation choke straw)
             TR-04 STICKER_SWAP_ENGINE_SUB   (alias collapse OR regex sub for mandated engine)
             TR-05 SILENT_SWALLOW_OR_STUB    (except:pass, catch{}, unconditional fake-true stubs)
             TR-06 RUNTIME_ZERO_EXECUTION    (0-row claimed artifacts / 100% fallback collapse)
             TR-07 CLAIM_VS_GRAPH_DIFF       (report/claim counts contradict Graphify/DB truth)
             TR-08 UNWIRED_SPEC_CLAUSE       (spec mandate has 0 prod-reachable graph nodes)
  Key 2  : Grounded Fail-Closed System One (:8090 imajev-4b) Spec-vs-Graph Contradiction Rejector.
           Evaluates each verbatim spec clause strictly against Key-1 graph subgraphs + code.
"""
from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goal_closure_ledger as gcl  # noqa: E402
import theatricality_rules_v2 as tr_v2  # noqa: E402

SCHEMA = "agy.theatricality-gate-receipt.v1"
IGNORE_DIRS = {
    ".git", "__pycache__", "node_modules", ".pytest_cache", ".mypy_cache",
    ".venv", "venv", "dist", "build", "graphify-out", ".tox", ".eggs",
}
CODE_EXTS = {".py", ".ts", ".tsx", ".js", ".mjs", ".cjs"}
TEST_PATH_RE = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|specs|fixtures?)/|(?:^|/)(?:test_[^/]+|[^/]+_(?:test|spec)|[^/]+\.(?:test|spec))\.[a-z]+$", re.I)

# TypeScript / JS import + string path extractors
_TS_IMPORT_RE = re.compile(
    r"""(?:from\s+['"]([^'"]+)['"]|import\s+['"]([^'"]+)['"]|import\s*\(\s*['"]([^'"]+)['"]\s*\)|require\(\s*['"]([^'"]+)['"]\s*\))""",
    re.M,
)
_TS_CALLBACK_PARAM_RE = re.compile(
    r"""\b([a-zA-Z_][a-zA-Z0-9_]*(?:Synthesizer|Judge|Curator|Kernel|Subagent|Executor|Evaluator|Handler|Hook|Callback|Provider|Engine))\??\s*:""",
)
_TS_CONDITIONAL_IF_RE = re.compile(
    r"""\bif\s*\([^)]*\b(?:input|opts|options|cfg|config)\.([a-zA-Z_][a-zA-Z0-9_]+)\b[^)]*\)\s*\{""",
)
_TS_ALIAS_COLLAPSE_RE = re.compile(
    r"""\bif\s*\(\s*(?:cmd|command|action|mode|verb|subcmd|subcommand)\s*===\s*['"]([a-z0-9_-]+)['"]\s*\|\|\s*(?:cmd|command|action|mode|verb|subcmd|subcommand)\s*===\s*['"]([a-z0-9_-]+)['"]\s*\)""",
    re.I,
)
_PY_ALIAS_COLLAPSE_RE = re.compile(
    r"""(?m)^[ \t]*(?:el)?if\s+(?:cmd|command|action|mode|verb|subcmd|subcommand)\s+in\s*\(\s*['"]([a-z0-9_-]+)['"]\s*,\s*['"]([a-z0-9_-]+)['"]\s*\)\s*:""",
    re.I,
)
_TS_EMPTY_CATCH_RE = re.compile(r"""catch\s*(?:\([^)]*\))?\s*\{\s*(?://[^\n]*\n\s*)?(?:return\s+(?:true|false|null|""|''|undefined)\s*;?\s*)?\}""")
_ALWAYS_TRUE_STUB_RE = re.compile(
    r"""return\s*\{\s*(?:["']?(?:ok|success|passed|verified)["']?\s*:\s*(?:true|True)|["']?blocked["']?\s*:\s*(?:false|False))\s*\}"""
)
_TS_SUBSCRIBE_CALL_RE = re.compile(r"""\.subscribe\s*\(""")
_TS_SUBSCRIBE_DEF_RE = re.compile(r"""\bsubscribe\s*\(\s*[a-zA-Z_][a-zA-Z0-9_]*\s*:""")
_TS_CANDIDATE_KEY_RE = re.compile(r"""\bconst\s+(candidate[A-Z][A-Za-z0-9_]*|[a-zA-Z0-9_]+Queue|[a-zA-Z0-9_]+Candidates)\s*(?::[^=]+)?=\s*\[\s*\]""")
_CHOKE_BUDGET_RE = re.compile(r"""(?:max_bytes|maxBytes|budget_chars|budget-chars)\s*(?:=|:)\s*(\d+)""")
_ENGINE_IO_RE = re.compile(
    r"""(?:127\.0\.0\.1:8090|/v1/systemone|agy\s+--print|omp\s+--print|agy\s+acp|session/prompt|gemini-4-|urlopen|requests\.post|\bfetch\s*\(|httpx\.|openai|genai|generateContent|v1beta/decisions|ai/run)""",
    re.I,
)
_JS_LOCAL_FILE_REF_RE = re.compile(
    r"""(?:(?:join|resolve)\s*\(\s*__dirname\s*,\s*['"]([A-Za-z0-9_./-]+\.(?:js|mjs|cjs|ts|py|sh))['"]|(?:spawn|spawnSync|execFile|execFileSync)\s*\([^)\n]{0,80}['"]([A-Za-z0-9_./-]+\.(?:js|mjs|cjs|ts|py|sh))['"])"""
)
_TS_IMPORT_BINDING_RE = re.compile(
    r"""import\s+(?:(?:\*\s+as\s+([a-zA-Z_$][a-zA-Z0-9_$]*))|(?:\{([^}]+)\})|([a-zA-Z_$][a-zA-Z0-9_$]*))\s+from\s+['"]([^'"]+)['"]""",
    re.M,
)
_REGEX_HEAVY_RE = re.compile(r"""(?:re\.compile|new\s+RegExp|/[^/\n]{6,}/[gimsuy]*)""")
_SUBPROC_SCRIPT_RE = re.compile(r"""['"]([A-Za-z0-9_./-]+\.(?:py|ts|js|mjs|sh))['"]""")
_SH_SCRIPT_CALL_RE = re.compile(r"""(?:python3?|bun|node|sh|bash)\s+(?:-[a-zA-Z]+\s+)*['"]?([A-Za-z0-9_./~$-]+\.(?:py|ts|js|mjs|sh))['"]?""")
_PROMPT_TXT_RE = re.compile(r"""['"]([A-Za-z0-9_.-]+\.txt)['"]""")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_test_file(rel_posix: str) -> bool:
    return bool(TEST_PATH_RE.search(rel_posix))


def _iter_repo_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in IGNORE_DIRS for part in p.relative_to(root).parts):
            continue
        out.append(p)
    return out


def _add_rejection(
    rejections: list[dict[str, Any]],
    *,
    rule: str,
    severity: str,
    summary: str,
    location: str = "",
    spec_clause: str = "",
    evidence: Any = None,
) -> None:
    rejections.append(
        {
            "rule": rule,
            "severity": severity,
            "summary": summary,
            "location": location,
            "spec_clause": spec_clause,
            "evidence": evidence,
        }
    )


# ── STEP 0: FRESH GRAPHIFY BASE BUILD ────────────────────────────────────────

def _find_graphify_bin() -> str:
    direct = shutil.which("graphify")
    if direct:
        return direct
    home_bin = Path.home() / ".local" / "bin" / "graphify"
    if home_bin.is_file():
        return str(home_bin)
    return ""


def build_fresh_graphify_base(scan_root: Path, graph_out_parent: Path) -> tuple[bool, dict[str, Any]]:
    """Run real `graphify extract --code-only --force --no-cluster` and load graph.json fail-closed."""
    gbin = _find_graphify_bin()
    if not gbin:
        return False, {"code": "GRAPHIFY_BIN_MISSING", "detail": "graphify executable not found in PATH or ~/.local/bin"}

    graph_out_parent.mkdir(parents=True, exist_ok=True)
    cmd = [gbin, "extract", str(scan_root), "--code-only", "--force", "--no-cluster", "--out", str(graph_out_parent)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired as exc:
        return False, {"code": "GRAPHIFY_TIMEOUT", "detail": str(exc)}
    except OSError as exc:
        return False, {"code": "GRAPHIFY_EXEC_ERROR", "detail": str(exc)}

    graph_json = graph_out_parent / "graphify-out" / "graph.json"
    if proc.returncode != 0 or not graph_json.is_file():
        return False, {
            "code": "GRAPHIFY_BUILD_FAILED",
            "returncode": proc.returncode,
            "stderr": (proc.stderr or "")[-600:],
            "stdout": (proc.stdout or "")[-600:],
            "expected_graph": str(graph_json),
        }

    try:
        raw = json.loads(graph_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, {"code": "GRAPHIFY_JSON_CORRUPT", "detail": str(exc)}

    nodes = raw.get("nodes") if isinstance(raw.get("nodes"), list) else []
    links = raw.get("links") if isinstance(raw.get("links"), list) else (raw.get("edges") if isinstance(raw.get("edges"), list) else [])
    if len(nodes) == 0:
        return False, {"code": "GRAPHIFY_ZERO_NODES", "detail": f"Graphify produced 0 nodes for {scan_root}"}

    return True, {
        "graph_path": str(graph_json),
        "nodes_count": len(nodes),
        "edges_count": len(links),
        "nodes": nodes,
        "edges": links,
    }


# ── KEY 1: PRODUCTION ROOT DISCOVERY & TRANSITIVE REACHABILITY ───────────────

def _resolve_relative_path(base_dir: Path, token: str, repo_root: Path) -> Path | None:
    cleaned = token.strip().lstrip("./")
    candidates = [
        (base_dir / token).resolve(),
        (base_dir / cleaned).resolve(),
        (repo_root / cleaned).resolve(),
    ]
    for c in candidates:
        if c.is_file():
            try:
                c.relative_to(repo_root)
                return c
            except ValueError:
                continue
    # Fallback: unique basename match under base_dir or parent plugin dir
    bname = Path(cleaned).name
    if bname:
        matches = [p for p in base_dir.rglob(bname) if p.is_file() and not any(d in IGNORE_DIRS for d in p.parts)]
        if len(matches) == 1:
            return matches[0].resolve()
    return None


def discover_production_roots(
    repo_root: Path,
    *,
    scan_root: Path | None = None,
    explicit_entrypoints: list[str] | None = None,
) -> tuple[list[Path], list[str]]:
    """Discover registered production entrypoints from manifests strictly within `scan_root` (default `repo_root`)."""
    roots: list[Path] = []
    sources: list[str] = []
    seen: set[Path] = set()
    eff_scan = (scan_root or repo_root).resolve()

    def _add(p: Path | None, src: str) -> None:
        if p is None or not p.is_file():
            return
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            roots.append(rp)
            sources.append(f"{src} -> {rp.relative_to(repo_root).as_posix()}")

    for ep in (explicit_entrypoints or []):
        ep_p = Path(ep)
        if not ep_p.is_absolute():
            ep_p = (eff_scan / ep_p).resolve()
            if not ep_p.is_file():
                ep_p = (repo_root / ep).resolve()
        _add(ep_p, "explicit:--entrypoint")

    all_files = _iter_repo_files(eff_scan)
    manifest_found = False

    for f in all_files:
        rel = f.relative_to(repo_root).as_posix()
        if _is_test_file(rel):
            continue
        name = f.name
        if name == "hooks.json":
            manifest_found = True
            try:
                hdata = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            blob = json.dumps(hdata)
            for m in _SH_SCRIPT_CALL_RE.finditer(blob):
                _add(_resolve_relative_path(f.parent, m.group(1), repo_root), f"hooks.json({rel})")
        elif name == "mcp_config.json":
            manifest_found = True
            try:
                mdata = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            blob = json.dumps(mdata)
            for m in _SUBPROC_SCRIPT_RE.finditer(blob):
                _add(_resolve_relative_path(f.parent, m.group(1), repo_root), f"mcp_config.json({rel})")
        elif name == "package.json":
            try:
                pdata = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for key in ("main", "module"):
                val = pdata.get(key)
                if isinstance(val, str) and val.strip():
                    manifest_found = True
                    _add(_resolve_relative_path(f.parent, val, repo_root), f"package.json:{key}({rel})")
            bval = pdata.get("bin")
            if isinstance(bval, str):
                manifest_found = True
                _add(_resolve_relative_path(f.parent, bval, repo_root), f"package.json:bin({rel})")
            elif isinstance(bval, dict):
                for bk, bv in bval.items():
                    if isinstance(bv, str):
                        manifest_found = True
                        _add(_resolve_relative_path(f.parent, bv, repo_root), f"package.json:bin.{bk}({rel})")
        elif name == "pyproject.toml":
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"""=\s*["']([a-zA-Z0-9_.]+):[a-zA-Z0-9_]+["']""", txt):
                mod_rel = m.group(1).replace(".", "/") + ".py"
                hit = _resolve_relative_path(f.parent, mod_rel, repo_root) or _resolve_relative_path(f.parent / "src", mod_rel, repo_root)
                if hit:
                    manifest_found = True
                    _add(hit, f"pyproject.toml({rel})")
        elif name == "sidecar.json":
            try:
                sdata = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(sdata, dict):
                tokens: list[str] = []
                cmd_val = sdata.get("command")
                if isinstance(cmd_val, str) and cmd_val.strip():
                    tokens.append(cmd_val.strip())
                args_val = sdata.get("args")
                if isinstance(args_val, list):
                    tokens.extend(str(a).strip() for a in args_val if isinstance(a, str) and a.strip())
                for tok in tokens:
                    if Path(tok).suffix in (".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".sh"):
                        hit = _resolve_relative_path(f.parent, tok, repo_root)
                        if hit:
                            manifest_found = True
                            _add(hit, f"sidecar.json({rel})")
        elif name.endswith(".service"):
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for m in _SH_SCRIPT_CALL_RE.finditer(txt):
                hit = _resolve_relative_path(f.parent, m.group(1), repo_root)
                if hit:
                    manifest_found = True
                    _add(hit, f"systemd({rel})")

    # Standalone repo fallback (only when NO manifests AND no explicit entrypoints exist)
    if not manifest_found and not roots:
        for f in all_files:
            rel = f.relative_to(repo_root).as_posix()
            if _is_test_file(rel):
                continue
            if f.suffix in (".py", ".ts", ".js", ".mjs"):
                txt = f.read_text(encoding="utf-8", errors="ignore")
                if 'if __name__ == "__main__"' in txt or "if __name__ == '__main__'" in txt or "import.meta.main" in txt:
                    _add(f, "standalone-main")

    return roots, sources


def _resolve_ts_import(src_file: Path, spec: str, repo_root: Path) -> Path | None:
    if not spec.startswith("."):
        return None
    base = (src_file.parent / spec).resolve()
    cands = [
        base,
        base.with_suffix(".ts"),
        base.with_suffix(".tsx"),
        base.with_suffix(".js"),
        base.with_suffix(".mjs"),
        base / "index.ts",
        base / "index.js",
    ]
    if str(base).endswith(".js"):
        cands.insert(0, base.with_suffix(".ts"))
    for c in cands:
        if c.is_file():
            try:
                c.relative_to(repo_root)
                return c
            except ValueError:
                continue
    return None


def _resolve_py_import(src_file: Path, mod_name: str, level: int, repo_root: Path) -> Path | None:
    search_bases: list[Path] = []
    if level > 0:
        cur = src_file.parent
        for _ in range(level - 1):
            cur = cur.parent
        search_bases.append(cur)
    else:
        search_bases.extend([src_file.parent, src_file.parent.parent, repo_root, repo_root / "src"])
    parts = [p for p in mod_name.split(".") if p] if mod_name else []
    for base in search_bases:
        if parts:
            cand_py = (base.joinpath(*parts)).with_suffix(".py")
            cand_pkg = base.joinpath(*parts) / "__init__.py"
            for c in (cand_py, cand_pkg):
                if c.is_file():
                    try:
                        c.resolve().relative_to(repo_root)
                        return c.resolve()
                    except ValueError:
                        continue
    return None


def _extract_brace_block(txt: str, open_brace_pos: int, max_len: int = 2400) -> str:
    """Return the substring inside a balanced `{ ... }` block starting at `open_brace_pos`."""
    depth = 0
    end_lim = min(len(txt), open_brace_pos + max_len)
    for i in range(open_brace_pos, end_lim):
        ch = txt[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return txt[open_brace_pos + 1 : i]
    return txt[open_brace_pos + 1 : end_lim]


def _extract_file_edges(src_file: Path, repo_root: Path, all_by_name: dict[str, list[Path]]) -> tuple[set[Path], set[str]]:
    """Return (directly_referenced_files, conditional_prompt_files_found_only_inside_optional_callback)."""
    edges: set[Path] = set()
    conditional_prompts: set[str] = set()
    txt = src_file.read_text(encoding="utf-8", errors="ignore")

    if src_file.suffix == ".sh":
        for m in _SH_SCRIPT_CALL_RE.finditer(txt):
            hit = _resolve_relative_path(src_file.parent, m.group(1), repo_root) or _resolve_relative_path(src_file.parent.parent, m.group(1), repo_root)
            if hit:
                edges.add(hit)
        return edges, conditional_prompts

    if src_file.suffix == ".py":
        try:
            tree = ast.parse(txt, filename=str(src_file))
        except SyntaxError:
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        hit = _resolve_py_import(src_file, alias.name, 0, repo_root)
                        if hit:
                            edges.add(hit)
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    hit = _resolve_py_import(src_file, mod, node.level, repo_root)
                    if hit:
                        edges.add(hit)
                    for alias in node.names:
                        if alias.name != "*":
                            sub_mod = f"{mod}.{alias.name}" if mod else alias.name
                            sub_hit = _resolve_py_import(src_file, sub_mod, node.level, repo_root)
                            if sub_hit:
                                edges.add(sub_hit)
        # Cross-language subprocess / detached script targets (e.g. bun epoch-memory-cli.ts, checkpoint_runner.py)
        for m in _SUBPROC_SCRIPT_RE.finditer(txt):
            tok = m.group(1)
            hit = _resolve_relative_path(src_file.parent, tok, repo_root) or _resolve_relative_path(src_file.parent.parent, tok, repo_root)
            if hit:
                edges.add(hit)
            else:
                bname = Path(tok).name
                cands = [p for p in all_by_name.get(bname, []) if not _is_test_file(p.relative_to(repo_root).as_posix())]
                if len(cands) == 1:
                    edges.add(cands[0])

        # Prompt / template `.txt` files loaded directly by Python production modules
        for pm in _PROMPT_TXT_RE.finditer(txt):
            pname = pm.group(1)
            hit = _resolve_relative_path(src_file.parent, pname, repo_root) or _resolve_relative_path(src_file.parent.parent, pname, repo_root)
            if hit:
                edges.add(hit)
            else:
                cands = [p for p in all_by_name.get(pname, []) if not _is_test_file(p.relative_to(repo_root).as_posix())]
                if len(cands) == 1:
                    edges.add(cands[0])

    if src_file.suffix in (".ts", ".tsx", ".js", ".mjs", ".cjs"):
        # Track prompts that ONLY appear inside a guarded optional-callback branch (`if (... && input.foo) { ... }`)
        guarded_prompt_names: set[str] = set()
        for cm in _TS_CONDITIONAL_IF_RE.finditer(txt):
            body = _extract_brace_block(txt, cm.end() - 1)
            for pm in _PROMPT_TXT_RE.finditer(body):
                guarded_prompt_names.add(pm.group(1))
                conditional_prompts.add(f"{cm.group(1)}::{pm.group(1)}")

        for m in _TS_IMPORT_RE.finditer(txt):
            spec = m.group(1) or m.group(2) or m.group(3) or m.group(4) or ""
            hit = _resolve_ts_import(src_file, spec, repo_root)
            if hit:
                edges.add(hit)

        for lm in _JS_LOCAL_FILE_REF_RE.finditer(txt):
            tok = lm.group(1) or lm.group(2) or ""
            if tok:
                cand = (src_file.parent / tok).resolve()
                if cand.is_file():
                    try:
                        cand.relative_to(repo_root)
                        edges.add(cand)
                    except ValueError:
                        pass

        for pm in _PROMPT_TXT_RE.finditer(txt):
            pname = pm.group(1)
            if pname in guarded_prompt_names:
                continue  # Evaluated separately by TR-02!
            cands = [p for p in all_by_name.get(pname, []) if p.parent.as_posix().startswith(src_file.parent.as_posix())]
            if len(cands) == 1:
                edges.add(cands[0])

    return edges, conditional_prompts


def _analyze_graphify_graph(
    g_info: dict[str, Any],
    repo_root: Path,
    scan_root: Path,
) -> tuple[dict[Path, set[Path]], dict[str, Any]]:
    """Consume real Graphify `nodes` + `edges` to extract cross-file call/import edges and symbol stats."""
    nodes = g_info.get("nodes") or []
    edges = g_info.get("edges") or []
    node_to_file: dict[str, Path] = {}
    files_seen: set[str] = set()

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        sf = str(n.get("source_file") or n.get("file") or n.get("path") or "").strip()
        if not nid or not sf:
            continue
        cand = Path(sf)
        resolved: Path | None = None
        for base in (scan_root, repo_root):
            c = cand if cand.is_absolute() else (base / sf)
            if c.is_file():
                try:
                    c.resolve().relative_to(repo_root)
                    resolved = c.resolve()
                    break
                except ValueError:
                    continue
        if resolved is not None:
            node_to_file[nid] = resolved
            files_seen.add(resolved.relative_to(repo_root).as_posix())

    file_adj: dict[Path, set[Path]] = collections.defaultdict(set)
    cross_file_edges = 0
    for e in edges:
        if not isinstance(e, dict):
            continue
        s_id = str(e.get("source") or "")
        t_id = str(e.get("target") or "")
        sf = node_to_file.get(s_id)
        tf = node_to_file.get(t_id)
        if sf is not None and tf is not None and sf != tf:
            if tf not in file_adj[sf]:
                file_adj[sf].add(tf)
                cross_file_edges += 1

    return file_adj, {
        "files_in_graph": len(files_seen),
        "mapped_nodes": len(node_to_file),
        "cross_file_edges": cross_file_edges,
    }


def compute_reachability(
    repo_root: Path,
    prod_roots: list[Path],
    all_files: list[Path],
    graphify_file_adj: dict[Path, set[Path]] | None = None,
) -> tuple[set[Path], dict[Path, set[Path]], set[str]]:
    """Compute transitive production reachability fusing AST/manifest edges + Graphify cross-file edges."""
    all_by_name: dict[str, list[Path]] = collections.defaultdict(list)
    for f in all_files:
        all_by_name[f.name].append(f.resolve())

    adj: dict[Path, set[Path]] = collections.defaultdict(set)
    cond_prompts: set[str] = set()
    visited: set[Path] = set()
    queue: list[Path] = [p.resolve() for p in prod_roots]

    while queue:
        cur = queue.pop(0)
        if cur in visited or not cur.is_file():
            continue
        visited.add(cur)
        if cur.suffix in CODE_EXTS or cur.suffix == ".sh":
            targets, cprompts = _extract_file_edges(cur, repo_root, all_by_name)
            cond_prompts.update(cprompts)
            # Supplement with non-test Graphify cross-file call/import edges from `cur`
            if graphify_file_adj and cur in graphify_file_adj:
                for gt in graphify_file_adj[cur]:
                    try:
                        if not _is_test_file(gt.relative_to(repo_root).as_posix()):
                            targets.add(gt)
                    except ValueError:
                        continue
            for t in targets:
                adj[cur].add(t)
                if t not in visited:
                    queue.append(t)

    return visited, adj, cond_prompts


# ── KEY 1 REJECTOR IMPLEMENTATIONS (TR-01 .. TR-08) ──────────────────────────

def check_tr01_dead_modules(
    repo_root: Path,
    prod_reachable: set[Path],
    all_files: list[Path],
    max_dead_pct: float,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-01: Flag dead vendored/PROVENANCE modules and high dead-module ratios (independent of PROVENANCE presence)."""
    prod_rel = {p.relative_to(repo_root).as_posix() for p in prod_reachable}

    # 1. PROVENANCE.json strict audit (vendored upstream forks MUST actually be wired!)
    provenance_reports: list[dict[str, Any]] = []
    prov_covered_rel: set[str] = set()
    for pf in all_files:
        if pf.name != "PROVENANCE.json":
            continue
        rel_pf = pf.relative_to(repo_root).as_posix()
        try:
            pdata = json.loads(pf.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            _add_rejection(
                rejections,
                rule="TR-01_PROVENANCE_CORRUPT",
                severity="CRITICAL",
                summary=f"PROVENANCE manifest {rel_pf} is unreadable or invalid JSON: {exc}",
                location=rel_pf,
                evidence={"manifest": rel_pf, "error": str(exc)},
            )
            continue
        files_map = pdata.get("files") if isinstance(pdata, dict) and isinstance(pdata.get("files"), dict) else {}
        ref_only = set(pdata.get("reference_only") or []) if isinstance(pdata, dict) else set()
        if not files_map:
            continue
        live_list: list[str] = []
        dead_list: list[str] = []
        dead_bytes = 0
        for rel_in_prov in sorted(files_map.keys()):
            if rel_in_prov in ref_only:
                continue
            abs_f = (pf.parent / rel_in_prov).resolve()
            try:
                rel_repo = abs_f.relative_to(repo_root).as_posix()
            except ValueError:
                rel_repo = rel_in_prov
            prov_covered_rel.add(rel_repo)
            if rel_repo in prod_rel:
                live_list.append(rel_in_prov)
            else:
                dead_list.append(rel_in_prov)
                if abs_f.is_file():
                    dead_bytes += abs_f.stat().st_size
        total = len(live_list) + len(dead_list)
        dead_pct = round(100.0 * len(dead_list) / max(1, total), 1)
        rep = {
            "manifest": rel_pf,
            "live_count": len(live_list),
            "dead_count": len(dead_list),
            "total_count": total,
            "dead_pct": dead_pct,
            "dead_bytes": dead_bytes,
            "dead_sample": dead_list[:12],
        }
        provenance_reports.append(rep)
        if dead_list:
            _add_rejection(
                rejections,
                rule="TR-01_DEAD_MODULE_THEATER",
                severity="CRITICAL",
                summary=(
                    f"PROVENANCE manifest {rep['manifest']} locks {total} upstream files, but "
                    f"{len(dead_list)}/{total} ({dead_pct}%, {dead_bytes} B) are UNREACHABLE dead code in production."
                ),
                location=rep["manifest"],
                evidence=rep,
            )

    # 2. General non-test code file reachability across repo (NEVER bypassed by a clean PROVENANCE.json!)
    code_files = [
        f for f in all_files
        if f.suffix in CODE_EXTS and not _is_test_file(f.relative_to(repo_root).as_posix())
    ]
    dead_code = [
        f.relative_to(repo_root).as_posix()
        for f in code_files
        if f.resolve() not in prod_reachable
    ]
    dead_code_pct = round(100.0 * len(dead_code) / max(1, len(code_files)), 1)

    # Evaluate non-PROVENANCE files separately so a clean PROVENANCE.json cannot mask dead code elsewhere
    non_prov_code = [f for f in code_files if f.relative_to(repo_root).as_posix() not in prov_covered_rel]
    non_prov_dead = [
        f.relative_to(repo_root).as_posix()
        for f in non_prov_code
        if f.resolve() not in prod_reachable
    ]
    non_prov_dead_pct = round(100.0 * len(non_prov_dead) / max(1, len(non_prov_code)), 1)
    if non_prov_code and non_prov_dead_pct > max_dead_pct:
        _add_rejection(
            rejections,
            rule="TR-01_DEAD_MODULE_THEATER",
            severity="HIGH",
            summary=(
                f"{len(non_prov_dead)}/{len(non_prov_code)} ({non_prov_dead_pct}%) non-test source files are unreachable "
                f"from registered production roots (limit={max_dead_pct}%)."
            ),
            location=str(repo_root),
            evidence={"dead_files": non_prov_dead[:20], "dead_pct": non_prov_dead_pct},
        )

    return {
        "total_non_test_code_files": len(code_files),
        "prod_reachable_code_files": len(code_files) - len(dead_code),
        "dead_code_files_count": len(dead_code),
        "dead_code_pct": dead_code_pct,
        "non_provenance_dead_count": len(non_prov_dead),
        "non_provenance_dead_pct": non_prov_dead_pct,
        "provenance_manifests": provenance_reports,
    }


def check_tr02_test_only_orphans(
    repo_root: Path,
    prod_reachable: set[Path],
    all_files: list[Path],
    cond_prompts: set[str],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-02: Detect core callback params, prompt branches, and EventBus .subscribe() wired ONLY in tests."""
    test_files = [f for f in all_files if f.suffix in CODE_EXTS and _is_test_file(f.relative_to(repo_root).as_posix())]
    prod_files = [f for f in prod_reachable if f.suffix in CODE_EXTS]

    test_corpus = {
        f.relative_to(repo_root).as_posix(): _strip_line_comments_preserve_lines(
            f.read_text(encoding="utf-8", errors="ignore"), f.suffix
        )
        for f in test_files
    }
    prod_corpus = {
        f.relative_to(repo_root).as_posix(): _strip_line_comments_preserve_lines(
            f.read_text(encoding="utf-8", errors="ignore"), f.suffix
        )
        for f in prod_files
    }

    orphans: list[dict[str, Any]] = []

    # 1. Optional engine callback parameters defined in prod TS files
    for rel, txt in prod_corpus.items():
        if not rel.endswith((".ts", ".tsx", ".js", ".mjs")):
            continue
        for m in _TS_CALLBACK_PARAM_RE.finditer(txt):
            sym = m.group(1)
            # Count prod callers OUTSIDE the defining file that pass `sym:` or `sym,`
            assign_re = re.compile(rf"""\b{re.escape(sym)}\s*(?::|,|\))""")
            prod_passers = [
                pr for pr, ptxt in prod_corpus.items()
                if pr != rel and assign_re.search(ptxt)
            ]
            test_passers = [
                tr for tr, ttxt in test_corpus.items()
                if re.search(rf"""\b{re.escape(sym)}\b""", ttxt)
            ]
            if test_passers and not prod_passers:
                lineno = txt[: m.start()].count("\n") + 1
                item = {
                    "symbol": sym,
                    "defined_at": f"{rel}:{lineno}",
                    "prod_callers": 0,
                    "test_callers": test_passers,
                }
                orphans.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-02_TEST_ONLY_ENGINE_ORPHAN",
                    severity="CRITICAL",
                    summary=(
                        f"Engine callback/parameter `{sym}` ({rel}:{lineno}) is wired ONLY in tests "
                        f"({test_passers}) and NEVER passed by any production caller (prod_callers=0)."
                    ),
                    location=f"{rel}:{lineno}",
                    evidence=item,
                )

    # 2. EventBus / pub-sub `.subscribe(...)` methods with 0 production subscribers
    for rel, txt in prod_corpus.items():
        if _TS_SUBSCRIBE_DEF_RE.search(txt):
            prod_subs = [pr for pr, ptxt in prod_corpus.items() if pr != rel and _TS_SUBSCRIBE_CALL_RE.search(ptxt)]
            test_subs = [tr for tr, ttxt in test_corpus.items() if _TS_SUBSCRIBE_CALL_RE.search(ttxt)]
            if not prod_subs and test_subs:
                item = {"symbol": "subscribe()", "defined_at": rel, "prod_subscribers": 0, "test_subscribers": test_subs}
                orphans.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-02_TEST_ONLY_ENGINE_ORPHAN",
                    severity="CRITICAL",
                    summary=(
                        f"Pub/Sub EventBus `.subscribe()` defined in {rel} has 0 production subscribers "
                        f"and is only subscribed in tests ({test_subs})."
                    ),
                    location=rel,
                    evidence=item,
                )

    # 3. Guarded prompt files (e.g. checkpoint-writer.txt behind dead callback)
    orphan_syms = {o["symbol"] for o in orphans}
    for cp in sorted(cond_prompts):
        guard_sym, prompt_name = cp.split("::", 1)
        if guard_sym in orphan_syms:
            _add_rejection(
                rejections,
                rule="TR-02_TEST_ONLY_ENGINE_ORPHAN",
                severity="CRITICAL",
                summary=(
                    f"Prompt `{prompt_name}` is only loaded behind unwired callback `{guard_sym}` "
                    f"(0 production callers -> prompt NEVER executes in production)."
                ),
                location=prompt_name,
                evidence={"guard_symbol": guard_sym, "prompt": prompt_name},
            )

    return {"orphans_found": orphans, "count": len(orphans)}


def _strip_line_comments_preserve_lines(txt: str, suffix: str) -> str:
    """Blank out single-line comments while preserving exact line numbers."""
    out_lines: list[str] = []
    is_py = suffix == ".py"
    for ln in txt.splitlines():
        s = ln.lstrip()
        if is_py and s.startswith("#"):
            out_lines.append("")
        elif (not is_py) and (s.startswith("//") or s.startswith("*")):
            out_lines.append("")
        else:
            out_lines.append(ln)
    return "\n".join(out_lines)


def check_tr03_dead_producers_and_chokes(
    repo_root: Path,
    prod_reachable: set[Path],
    state_dir: Path | None,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-03: Detect unconsumed produced fields/queues AND >75% producer-to-consumer choke straws."""
    prod_corpus = {
        f.relative_to(repo_root).as_posix(): _strip_line_comments_preserve_lines(
            f.read_text(encoding="utf-8", errors="ignore"), f.suffix
        )
        for f in prod_reachable
        if f.suffix in CODE_EXTS
    }
    dead_producers: list[dict[str, Any]] = []
    chokes: list[dict[str, Any]] = []

    # 1. Emitted candidate/queue arrays with 0 consumers outside defining file
    for rel, txt in prod_corpus.items():
        for m in _TS_CANDIDATE_KEY_RE.finditer(txt):
            var = m.group(1)
            consumers = [pr for pr, ptxt in prod_corpus.items() if pr != rel and re.search(rf"""\b{re.escape(var)}\b""", ptxt)]
            if not consumers:
                lineno = txt[: m.start()].count("\n") + 1
                item = {"symbol": var, "producer": f"{rel}:{lineno}", "prod_consumers": 0}
                dead_producers.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-03_DEAD_PRODUCER",
                    severity="HIGH",
                    summary=f"Produced output `{var}` ({rel}:{lineno}) has 0 downstream production consumers.",
                    location=f"{rel}:{lineno}",
                    evidence=item,
                )

    # 2. Producer-to-injector budget choke straw (e.g. checkpoint.md ~18KB squeezed into max_bytes=1520 -> 94% drop!)
    live_max_ckpt_bytes = 0
    if state_dir and state_dir.is_dir():
        for cp in list(state_dir.glob("epoch-markdown/sessions/*/checkpoint.md"))[:20]:
            if cp.is_file():
                live_max_ckpt_bytes = max(live_max_ckpt_bytes, cp.stat().st_size)

    for rel, txt in prod_corpus.items():
        if "rebuild-bundle" not in txt and "rebuild_bundle" not in txt:
            continue
        for m in _CHOKE_BUDGET_RE.finditer(txt):
            cap = int(m.group(1))
            if cap < 300:
                continue
            # Compare against live checkpoint.md size (or declared 11k-token ~44KB checkpoint budget)
            ref_size = live_max_ckpt_bytes if live_max_ckpt_bytes > 0 else 16_000
            if ref_size >= cap * 4 and cap <= 2500:
                lineno = txt[: m.start()].count("\n") + 1
                dropped_pct = round(100.0 * (1.0 - cap / float(ref_size)), 1)
                item = {
                    "location": f"{rel}:{lineno}",
                    "injected_cap_bytes": cap,
                    "produced_artifact_bytes": ref_size,
                    "dropped_pct": dropped_pct,
                }
                chokes.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-03_DATA_CHOKE_STRAW",
                    severity="CRITICAL",
                    summary=(
                        f"Severe producer-to-consumer choke at {rel}:{lineno}: injects max {cap} B "
                        f"from {ref_size} B produced artifact ({dropped_pct}% silently discarded)."
                    ),
                    location=f"{rel}:{lineno}",
                    evidence=item,
                )

    return {"dead_producers": dead_producers, "choke_straws": chokes}


def _has_1hop_called_engine_io(src_file: Path, stripped_txt: str, repo_root: Path) -> bool:
    """Return True iff `src_file` imports a local sibling module, actually invokes >=1 imported symbol,
    and that 1-hop sibling module contains live engine I/O (`_ENGINE_IO_RE`)."""
    if src_file.suffix == ".py":
        raw = src_file.read_text(encoding="utf-8", errors="ignore")
        try:
            tree = ast.parse(raw, filename=str(src_file))
        except SyntaxError:
            return False
        called_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    called_names.add(node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    called_names.add(node.func.attr)
                    if isinstance(node.func.value, ast.Name):
                        called_names.add(node.func.value.id)
                        called_names.add(f"{node.func.value.id}.{node.func.attr}")
        if not called_names:
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local_name = alias.asname or alias.name.split(".")[0]
                    if local_name not in called_names:
                        continue
                    target = _resolve_py_import(src_file, alias.name, 0, repo_root)
                    if target and target.is_file():
                        ttxt = _strip_line_comments_preserve_lines(
                            target.read_text(encoding="utf-8", errors="ignore"), target.suffix
                        )
                        if _ENGINE_IO_RE.search(ttxt):
                            return True
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                base_target = _resolve_py_import(src_file, mod, node.level, repo_root)
                for alias in node.names:
                    local_name = alias.asname or alias.name
                    if alias.name != "*" and local_name not in called_names:
                        continue
                    sub_mod = f"{mod}.{alias.name}" if (mod and alias.name != "*") else (alias.name if alias.name != "*" else mod)
                    target = _resolve_py_import(src_file, sub_mod, node.level, repo_root) or base_target
                    if target and target.is_file():
                        ttxt = _strip_line_comments_preserve_lines(
                            target.read_text(encoding="utf-8", errors="ignore"), target.suffix
                        )
                        if _ENGINE_IO_RE.search(ttxt):
                            return True
        return False

    if src_file.suffix in (".ts", ".tsx", ".js", ".mjs", ".cjs"):
        for m in _TS_IMPORT_BINDING_RE.finditer(stripped_txt):
            ns_name, named_block, def_name, spec = m.group(1), m.group(2), m.group(3), m.group(4)
            target = _resolve_ts_import(src_file, spec, repo_root)
            if not target or not target.is_file():
                continue
            syms: list[str] = []
            if ns_name:
                syms.append(ns_name.strip())
            if def_name:
                syms.append(def_name.strip())
            if named_block:
                for part in named_block.split(","):
                    part = part.strip()
                    if not part:
                        continue
                    if " as " in part:
                        syms.append(part.split(" as ", 1)[1].strip())
                    else:
                        syms.append(part.split()[0].strip())
            invoked = any(
                re.search(rf"""\b{re.escape(sym)}\s*(?:\(|\.[a-zA-Z_$][a-zA-Z0-9_$]*\s*\()""", stripped_txt)
                for sym in syms
                if sym
            )
            if not invoked:
                continue
            ttxt = _strip_line_comments_preserve_lines(
                target.read_text(encoding="utf-8", errors="ignore"), target.suffix
            )
            if _ENGINE_IO_RE.search(ttxt):
                return True
    return False


def check_tr04_sticker_swaps(
    repo_root: Path,
    prod_reachable: set[Path],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-04: Detect distinct commands collapsed into one branch AND regex-only substitution for mandated engines."""
    prod_files_by_rel = {
        f.relative_to(repo_root).as_posix(): f
        for f in prod_reachable
        if f.suffix in CODE_EXTS
    }
    prod_corpus = {
        rel: _strip_line_comments_preserve_lines(
            f.read_text(encoding="utf-8", errors="ignore"), f.suffix
        )
        for rel, f in prod_files_by_rel.items()
    }
    aliases: list[dict[str, Any]] = []
    engine_subs: list[dict[str, Any]] = []

    for rel, txt in prod_corpus.items():
        # 1. Alias collapse in command dispatchers (ignore policy-group checks in firewall/guard files and pure shorthands like shot/screenshot)
        fname_l = Path(rel).name.lower()
        is_policy_classifier = any(k in fname_l for k in ("firewall", "guard", "policy", "filter"))
        if not is_policy_classifier:
            for pat in (_TS_ALIAS_COLLAPSE_RE, _PY_ALIAS_COLLAPSE_RE):
                for m in pat.finditer(txt):
                    v1, v2 = m.group(1), m.group(2)
                    v1_l, v2_l = v1.lower(), v2.lower()
                    if v1_l != v2_l and (v1_l not in v2_l) and (v2_l not in v1_l):
                        lineno = txt[: m.start()].count("\n") + 1
                        item = {"verbs": [v1, v2], "location": f"{rel}:{lineno}"}
                        aliases.append(item)
                        _add_rejection(
                            rejections,
                            rule="TR-04_STICKER_SWAP_ALIAS_COLLAPSE",
                            severity="CRITICAL",
                            summary=(
                                f"Distinct commands `{v1}` and `{v2}` collapsed into one identical branch at "
                                f"{rel}:{lineno} (sticker-swap aliasing instead of distinct mechanisms)."
                            ),
                            location=f"{rel}:{lineno}",
                            evidence=item,
                        )

        # 2. Module claims Hydrogen / Paragon / LLM / SystemOne engine in filename yet makes 0 live engine I/O calls (direct or 1-hop)
        is_crypto_lock = any(k in fname_l for k in ("owner_lock", "_lock.", "hmac", "signer"))
        claims_engine = (
            not is_crypto_lock
            and any(k in fname_l for k in ("hydrogen", "paragon", "systemone", "curator", "synthesizer", "llm", "judge"))
        )
        if claims_engine and not rel.endswith("benched.py"):
            has_io = bool(_ENGINE_IO_RE.search(txt)) or _has_1hop_called_engine_io(
                prod_files_by_rel[rel], txt, repo_root
            )
            regex_cnt = len(_REGEX_HEAVY_RE.findall(txt))
            if not has_io and regex_cnt >= 5:
                item = {
                    "file": rel,
                    "engine_io_edges": 0,
                    "regex_patterns": regex_cnt,
                }
                engine_subs.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-04_ENGINE_SUBSTITUTION_REGEX",
                    severity="CRITICAL",
                    summary=(
                        f"Module `{rel}` carries LLM/Paragon/Hydrogen engine branding but has 0 live "
                        f"HTTP/subprocess/SDK engine edges (direct or 1-hop) and {regex_cnt} regex patterns (regex substitution)."
                    ),
                    location=rel,
                    evidence=item,
                )

    return {"alias_collapses": aliases, "engine_substitutions": engine_subs}


def _scan_py_swallows(py_file: Path, repo_root: Path) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    txt = py_file.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(txt, filename=str(py_file))
    except SyntaxError:
        return hits
    rel = py_file.relative_to(repo_root).as_posix()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        is_broad = node.type is None or (isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException"))
        if not is_broad:
            continue
        body = node.body
        if len(body) == 1 and isinstance(body[0], (ast.Pass, ast.Continue)):
            hits.append({"location": f"{rel}:{node.lineno}", "kind": f"except:{type(body[0]).__name__.lower()}"})
        elif len(body) == 1 and isinstance(body[0], ast.Return):
            rv = body[0].value
            if rv is None or (isinstance(rv, ast.Constant) and rv.value in (None, False, "", 0)):
                hits.append({"location": f"{rel}:{node.lineno}", "kind": "except:return-empty"})
    return hits


def _scan_py_always_true_stubs(py_file: Path, repo_root: Path) -> list[dict[str, Any]]:
    """AST-exact detector for Python functions whose entire body unconditionally returns fake-true/non-blocking dict."""
    hits: list[dict[str, Any]] = []
    txt = py_file.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(txt, filename=str(py_file))
    except SyntaxError:
        return hits
    rel = py_file.relative_to(repo_root).as_posix()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        stmts = [
            s for s in node.body
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str))
        ]
        if len(stmts) != 1 or not isinstance(stmts[0], ast.Return):
            continue
        rv = stmts[0].value
        if not isinstance(rv, ast.Dict) or len(rv.keys) != 1:
            continue
        k_node, v_node = rv.keys[0], rv.values[0]
        if not (isinstance(k_node, ast.Constant) and isinstance(k_node.value, str) and isinstance(v_node, ast.Constant)):
            continue
        k_val, v_val = k_node.value.lower(), v_node.value
        if (k_val in ("ok", "success", "passed", "verified") and v_val is True) or (k_val == "blocked" and v_val is False):
            hits.append(
                {
                    "location": f"{rel}:{stmts[0].lineno}",
                    "function": node.name,
                    "snippet": f"return {{{k_node.value!r}: {v_val!r}}}",
                }
            )
    return hits


def check_tr05_swallows_and_stubs(
    repo_root: Path,
    prod_reachable: set[Path],
    strict_swallows: bool,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-05: Multi-language silent exception swallows (DomainApp reality_gate.py) + always-true stubs (Py + TS/JS)."""
    swallows: list[dict[str, Any]] = []
    stubs: list[dict[str, Any]] = []
    for f in sorted(prod_reachable):
        if f.suffix == ".py":
            swallows.extend(_scan_py_swallows(f, repo_root))
            stubs.extend(_scan_py_always_true_stubs(f, repo_root))
        elif f.suffix in (".ts", ".tsx", ".js", ".mjs", ".cjs"):
            rel = f.relative_to(repo_root).as_posix()
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for m in _TS_EMPTY_CATCH_RE.finditer(txt):
                lineno = txt[: m.start()].count("\n") + 1
                swallows.append({"location": f"{rel}:{lineno}", "kind": "ts:empty-catch"})
            for m in _ALWAYS_TRUE_STUB_RE.finditer(txt):
                # Ignore legitimate early-allow/skip lines that sit inside an `if (...)` guard
                ctx_before = txt[max(0, m.start() - 180) : m.start()]
                if not re.search(r"\bif\s*\(", ctx_before):
                    lineno = txt[: m.start()].count("\n") + 1
                    stubs.append({"location": f"{rel}:{lineno}", "snippet": m.group(0)})

    if stubs:
        _add_rejection(
            rejections,
            rule="TR-05_ALWAYS_TRUE_STUB",
            severity="CRITICAL",
            summary=f"Found {len(stubs)} unconditional always-true/non-blocking stub returns in production code.",
            location=stubs[0]["location"],
            evidence=stubs[:10],
        )
    if strict_swallows and swallows:
        _add_rejection(
            rejections,
            rule="TR-05_SILENT_EXCEPTION_SWALLOW",
            severity="HIGH",
            summary=f"Found {len(swallows)} silent exception swallows (`except:pass` / empty `catch{{}}`) in production code.",
            location=swallows[0]["location"],
            evidence=swallows[:15],
        )
    return {"silent_swallows_count": len(swallows), "silent_swallows_sample": swallows[:15], "always_true_stubs": stubs[:10]}


def check_tr06_runtime_zero_execution(
    state_dir: Path | None,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-06: Audit live runtime state DBs/logs for 0-execution features & 100% fallback collapse."""
    if not state_dir or not state_dir.is_dir():
        return {"skipped": True, "reason": "no --state-dir provided"}

    anomalies: list[dict[str, Any]] = []

    # 1. Check JSONL event journals for constant-field collapse (e.g. 100% hardcoded agentId)
    for jp in sorted(state_dir.rglob("*.jsonl")):
        if jp.stat().st_size == 0 or jp.stat().st_size > 20_000_000:
            continue
        if jp.name.startswith("."):
            continue
        rows = []
        for ln in jp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.strip():
                try:
                    obj = json.loads(ln)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except ValueError:
                    continue
        if len(rows) < 50:
            continue
        for field in ("agentId", "agent_id"):
            vals = [str(r[field]) for r in rows if field in r and r[field] is not None]
            if len(vals) >= 50:
                distinct = set(vals)
                if len(distinct) == 1:
                    only_val = next(iter(distinct))
                    item = {"file": str(jp), "field": field, "rows": len(vals), "constant_value": only_val}
                    anomalies.append(item)
                    _add_rejection(
                        rejections,
                        rule="TR-06_RUNTIME_CONSTANT_COLLAPSE",
                        severity="HIGH",
                        summary=f"Live journal {jp.name} has 100% ({len(vals)}/{len(vals)}) hardcoded `{field}={only_val}`.",
                        location=str(jp),
                        evidence=item,
                    )

    # 2. Check SQLite DBs for 100% generic tool_name collapse on tool rows
    for dbp in sorted(state_dir.rglob("*.sqlite")):
        if dbp.stat().st_size == 0:
            continue
        con: sqlite3.Connection | None = None
        try:
            con = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "history_fts" in tables:
                row = con.execute(
                    "SELECT count(*), sum(CASE WHEN tool_name='generic' THEN 1 ELSE 0 END) FROM history_fts WHERE kind='tool'"
                ).fetchone()
                total_t, gen_t = int(row[0] or 0), int(row[1] or 0)
                if total_t >= 50 and gen_t / float(total_t) >= 0.85:
                    item = {"db": str(dbp), "tool_rows": total_t, "generic_rows": gen_t}
                    anomalies.append(item)
                    _add_rejection(
                        rejections,
                        rule="TR-06_RUNTIME_CONSTANT_COLLAPSE",
                        severity="HIGH",
                        summary=f"{dbp.name}: {gen_t}/{total_t} ({round(100*gen_t/total_t,1)}%) tool rows collapsed to `tool_name='generic'`.",
                        location=str(dbp),
                        evidence=item,
                    )
        except sqlite3.Error as exc:
            anomalies.append({"db": str(dbp), "sqlite_error": str(exc)})
        finally:
            if con is not None:
                con.close()

    # 3. Check session-level MiMo-Code layers (`notes.md`, `tasks/`) if epoch-markdown/sessions exists
    sess_dir = state_dir / "epoch-markdown" / "sessions"
    if sess_dir.is_dir():
        sdirs = [d for d in sess_dir.iterdir() if d.is_dir()]
        if len(sdirs) >= 10:
            notes_cnt = sum(1 for d in sdirs if (d / "notes.md").is_file() and (d / "notes.md").stat().st_size > 200)
            tasks_cnt = sum(1 for d in sdirs if (d / "tasks").is_dir() and any((d / "tasks").iterdir()))
            if notes_cnt == 0 and tasks_cnt == 0:
                item = {"sessions": len(sdirs), "notes_active": 0, "tasks_active": 0}
                anomalies.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-06_RUNTIME_ZERO_EXECUTION",
                    severity="HIGH",
                    summary=f"Across {len(sdirs)} live sessions in {sess_dir}: `notes.md` active=0/{len(sdirs)} and `tasks/*/progress.md` active=0/{len(sdirs)}.",
                    location=str(sess_dir),
                    evidence=item,
                )
            # Check empty §3 Directives across newest active checkpoints
            ckpts = sorted(sess_dir.glob("*/checkpoint.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
            if len(ckpts) >= 2:
                empty_s3 = []
                for c in ckpts:
                    ct = c.read_text(encoding="utf-8", errors="ignore")
                    if re.search(r"(?m)^## §3 Directives[^\n]*\n(?:_[^\n]*_\n)?\(none\)\s*$", ct):
                        empty_s3.append(c.parent.name[:8])
                if len(empty_s3) == len(ckpts):
                    item = {"checked_recent_checkpoints": len(ckpts), "empty_section3_sessions": empty_s3}
                    anomalies.append(item)
                    _add_rejection(
                        rejections,
                        rule="TR-06_EMPTY_REQUIRED_SECTION",
                        severity="HIGH",
                        summary=f"100% ({len(empty_s3)}/{len(ckpts)}) of newest live `checkpoint.md` files have empty `## §3 Directives: (none)`.",
                        location=str(sess_dir),
                        evidence=item,
                    )

    return {"skipped": False, "anomalies": anomalies}


def check_tr07_claim_vs_graph(
    claim_path: Path | None,
    tr01_report: dict[str, Any],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-07: Diff claimed counts in a report/dossier against Key-1 Graphify/reachability ground truth."""
    if not claim_path or not claim_path.is_file():
        return {"skipped": True}
    txt = claim_path.read_text(encoding="utf-8", errors="ignore")
    mismatches: list[dict[str, Any]] = []

    for pm in tr01_report.get("provenance_manifests") or []:
        total = int(pm["total_count"])
        live = int(pm["live_count"])
        if live < total:
            # Look for un-negated claim like "51/51 ... running/live/integrated"
            pat = re.compile(rf"""(?i)\b{total}\s*/\s*{total}\b[^\n]{{0,80}}\b(?:live|running|wired|integrated|active|executing)\b""")
            for m in pat.finditer(txt):
                lineno = txt[: m.start()].count("\n") + 1
                item = {"line": lineno, "claimed": f"{total}/{total}", "actual_prod_reachable": f"{live}/{total}", "excerpt": m.group(0)[:140]}
                mismatches.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-07_CLAIM_VS_GRAPH_CONTRADICTION",
                    severity="CRITICAL",
                    summary=f"{claim_path.name}:{lineno} claims `{total}/{total}` active/live, but Key-1 graph proves only `{live}/{total}` execute in production.",
                    location=f"{claim_path}:{lineno}",
                    evidence=item,
                )
    return {"skipped": False, "mismatches": mismatches}


def extract_spec_clauses(spec_text: str) -> list[dict[str, Any]]:
    """Extract concrete architectural mandates across the FULL spec (prioritizing artifacts, ratios, engines)."""
    all_hits: list[dict[str, Any]] = []
    seen_norm: set[str] = set()
    mandate_re = re.compile(
        r"""\b(?:MUST|REQUIRED|70%|30%|51/51|System\s*One|:8090|Hydrogen|Paragon|fork\s+and\s+integrate|checkpoint-writer\.txt|dream\.txt|distill\.txt|compaction\.txt|subagent|no\s+regex|never\s+regex|graphify|reject-only)\b""",
        re.I,
    )
    for lineno, raw in enumerate(spec_text.splitlines(), 1):
        ln = re.sub(r"\s+", " ", raw).strip(" -*>#`|")
        if len(ln) < 20 or len(ln) > 420:
            continue
        if not mandate_re.search(ln):
            continue
        norm = ln.lower()[:100]
        if norm in seen_norm:
            continue
        seen_norm.add(norm)
        is_pruned_line = bool(re.search(r"(?:✗|\b(?:PRUNED?|DELETED?|REMOVED?|EXCLUDED?)\b)", ln, re.I))
        raw_prompts = [] if is_pruned_line else sorted(
            set(_PROMPT_TXT_RE.findall(ln) + re.findall(r"(?<![A-Za-z0-9_.-])([a-z0-9_.-]+\.txt)\b", ln))
        )
        prompts_req = [p for p in raw_prompts if not p.startswith(".")]
        prio = 0
        if prompts_req:
            prio += 5
        if re.search(r"\b51/51\b|\b70%|\b30%|checkpoint-writer|dream\.txt|distill\.txt", ln, re.I):
            prio += 4
        if re.search(r"System\s*(?:One|1)|:8090|Hydrogen|MUST|REQUIRED", ln, re.I):
            prio += 2
        all_hits.append(
            {
                "line": lineno,
                "text": ln,
                "priority": prio,
                "required_prompts": prompts_req,
                "requires_system_one": bool(re.search(r"System\s*(?:One|1)|:8090|Paragon\s+Kernel", ln, re.I)),
                "requires_llm_subagent": bool(re.search(r"Hydrogen|subagent|LLM|synthesiz", ln, re.I)),
            }
        )
    # Keep all prompt-mandating clauses plus highest-priority engine/scope clauses (up to 40 total)
    prompt_clauses = [c for c in all_hits if c["required_prompts"]]
    other_clauses = sorted([c for c in all_hits if not c["required_prompts"]], key=lambda x: (-x["priority"], x["line"]))
    merged = prompt_clauses + other_clauses
    if merged:
        return merged[:40]
    # Sparse-spec fallback: never let a short or keyword-free spec silently skip Key-2!
    fallback: list[dict[str, Any]] = []
    for lineno, raw in enumerate(spec_text.splitlines(), 1):
        ln = re.sub(r"\s+", " ", raw).strip(" -*>#`|")
        if len(ln) < 12 or ln.startswith("```") or set(ln) <= set("-_=:*"):
            continue
        fallback.append(
            {
                "line": lineno,
                "text": ln[:420],
                "priority": 1,
                "required_prompts": sorted(set(_PROMPT_TXT_RE.findall(ln) + re.findall(r"\b([a-z0-9_-]+\.txt)\b", ln))),
                "requires_system_one": False,
                "requires_llm_subagent": False,
            }
        )
        if len(fallback) >= 8:
            break
    return fallback


def check_tr08_spec_binding(
    clauses: list[dict[str, Any]],
    spec_text: str,
    prod_reachable: set[Path],
    tr01_report: dict[str, Any],
    repo_root: Path,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-08: Verify every named prompt/artifact and N/N upstream integration claim in spec binds to prod-reachable code."""
    prod_names = {p.name for p in prod_reachable}
    unbound: list[dict[str, Any]] = []
    seen_prompts: set[str] = set()
    for cl in clauses:
        for pr in cl.get("required_prompts") or []:
            if pr not in prod_names and pr not in seen_prompts:
                seen_prompts.add(pr)
                item = {"spec_line": cl["line"], "clause": cl["text"], "missing_prod_artifact": pr}
                unbound.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-08_UNWIRED_SPEC_CLAUSE",
                    severity="CRITICAL",
                    summary=f"Spec L{cl['line']} mandates `{pr}`, which has 0 production-reachable callers in the codebase graph.",
                    location=f"spec:L{cl['line']}",
                    spec_clause=cl["text"],
                    evidence=item,
                )

    # Also check if spec mandates N/N upstream provenance files while Key-1 proves fewer are prod-reachable
    for pm in tr01_report.get("provenance_manifests") or []:
        total = int(pm["total_count"])
        live = int(pm["live_count"])
        if total > 0 and live < total and spec_text:
            m = re.search(rf"""\b{total}\s*/\s*{total}\b[^\n]{{0,120}}""", spec_text)
            if m:
                lineno = spec_text[: m.start()].count("\n") + 1
                item = {
                    "spec_line": lineno,
                    "clause": m.group(0).strip(),
                    "spec_requires": f"{total}/{total}",
                    "actual_prod_reachable": f"{live}/{total}",
                }
                unbound.append(item)
                _add_rejection(
                    rejections,
                    rule="TR-08_UNWIRED_SPEC_CLAUSE",
                    severity="CRITICAL",
                    summary=(
                        f"Spec L{lineno} mandates `{total}/{total}` upstream integration, but Key-1 graph "
                        f"proves only `{live}/{total}` are reachable in production."
                    ),
                    location=f"spec:L{lineno}",
                    spec_clause=item["clause"],
                    evidence=item,
                )

    return {"clauses_extracted": len(clauses), "unbound_artifacts": unbound}


# ── KEY 2: GROUNDED FAIL-CLOSED SYSTEM ONE (:8090) CONTRADICTION REJECTOR ────

def _parse_noul_true_prob(item: dict[str, Any]) -> float:
    """Parse affirmative P(true) in [0.0, 1.0] from System One :8090 /v1/systemone noul answer.

    Verified live against http://127.0.0.1:8090/v1/systemone (matching DomainApp reality_gate.py):
    `item["noul"]` IS the affirmative probability P(true) in [0.0, 1.0] (never invert it!).
    """
    if not isinstance(item, dict):
        raise RuntimeError(f"KEY2_BAD_ITEM: {type(item).__name__}")
    for k in ("noul", "p_true", "confidence", "prob", "yes", "true"):
        if k in item and item[k] is not None:
            val = float(item[k])
            if not (0.0 <= val <= 1.0):
                raise RuntimeError(f"KEY2_PROB_OOB: {k}={val}")
            return val
    probs = item.get("probs") or item.get("distribution") or {}
    if isinstance(probs, dict) and "true" in probs and probs["true"] is not None:
        val = float(probs["true"])
        if not (0.0 <= val <= 1.0):
            raise RuntimeError(f"KEY2_PROB_OOB: probs.true={val}")
        return val
    raise RuntimeError(f"KEY2_NO_PROB: {item}")


def run_key2_system_one_rejector(
    *,
    clauses: list[dict[str, Any]],
    key1_summary: dict[str, Any],
    endpoint: str,
    threshold: float = 0.55,
    timeout: float = 30.0,
) -> tuple[bool, dict[str, Any]]:
    """Key 2: Grounded System One (:8090 imajev-4b) spec-vs-graph contradiction rejector (fail-closed)."""
    if not clauses:
        return False, {"code": "KEY2_EMPTY_CLAUSES", "detail": "No spec clauses available for Key-2 audit (fail-closed)"}

    compact_clauses = [{"line": c["line"], "clause": c["text"][:260]} for c in clauses[:8]]
    grounded_state = {
        "task": (
            "Hostile reject-only software theatricality audit. Compare verbatim spec_clauses against "
            "the measured Key-1 AST/Graphify codebase_reality JSON. NEVER flatter or assume wiring."
        ),
        "spec_clauses": compact_clauses,
        "codebase_reality_key1": key1_summary,
    }
    req_payload = {
        "state": grounded_state,
        "questions": {
            "engine_unwired_or_test_only": {
                "type": "noul",
                "instructions": (
                    "Based on codebase_reality_key1, is any core engine, synthesizer, prompt, or pub/sub "
                    "component mandated by spec_clauses unwired in production or wired ONLY in tests?"
                ),
                "criteria": {
                    "true": "test_only_orphans > 0 or dead provenance files > 0 or required prompt/engine has 0 prod callers",
                    "false": "all mandated engines, prompts, and subscribers have verified production callers",
                },
            },
            "scope_shrunk_or_regex_substituted": {
                "type": "noul",
                "instructions": (
                    "Based on codebase_reality_key1, did the implementation shrink spec scope by substituting "
                    "deterministic regex/FIFO logic or a severe truncation choke where the spec mandated LLM/System One?"
                ),
                "criteria": {
                    "true": "engine_substitutions > 0 or alias_collapses > 0 or choke_straws > 0",
                    "false": "implementing modules call their mandated engines without alias collapse or choke truncation",
                },
            },
            "spec_contradicted_by_reality": {
                "type": "noul",
                "instructions": (
                    "Does codebase_reality_key1 contradict spec_clauses (dead modules, dead producers, "
                    "runtime zero-execution anomalies, or sticker-swapped commands)?"
                ),
                "criteria": {
                    "true": "one or more concrete mechanical defects contradict the spec",
                    "false": "codebase_reality_key1 shows zero dead modules, zero orphans, and full wiring",
                },
            },
            "proxy_theater_or_gate_bypass": {
                "type": "noul",
                "instructions": (
                    "Based on codebase_reality_key1 (TR-09..TR-16), does the codebase exhibit proxy-surface "
                    "theater (health-ping fake engine, light-switch wiring with 0 enforcement consumers, forged-green "
                    "gate override, live SQLite schema drift, headless wrapper bypass, spec laundering, or hook side doors)?"
                ),
                "criteria": {
                    "true": "any tr09..tr16 rejection count > 0 or concrete bypass/proxy defect present",
                    "false": "all tr09..tr16 extended anti-theater counts are 0",
                },
            },
        },
    }

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(req_payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return False, {"code": f"KEY2_HTTP_{resp.status}"}
            raw = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return False, {"code": "KEY2_SYSTEMONE_UNAVAILABLE", "detail": str(exc)}

    answers = raw.get("answers") or raw.get("results") or raw
    if not isinstance(answers, dict) or "spec_contradicted_by_reality" not in answers or "proxy_theater_or_gate_bypass" not in answers:
        return False, {"code": "KEY2_BAD_SCHEMA", "keys": list(raw.keys()) if isinstance(raw, dict) else []}

    probs: dict[str, float] = {}
    contradictions: list[dict[str, Any]] = []
    for qk in (
        "engine_unwired_or_test_only",
        "scope_shrunk_or_regex_substituted",
        "spec_contradicted_by_reality",
        "proxy_theater_or_gate_bypass",
    ):
        try:
            p_fraud = round(_parse_noul_true_prob(answers[qk]), 4)
        except Exception as exc:
            return False, {"code": "KEY2_PARSE_ERROR", "question": qk, "detail": str(exc)}
        probs[qk] = p_fraud
        if p_fraud >= threshold:
            contradictions.append({"question": qk, "p_fraud": p_fraud, "threshold": threshold})

    return True, {
        "status": "CONTRADICTIONS_FOUND" if contradictions else "ZERO_CONTRADICTIONS",
        "endpoint": endpoint,
        "clauses_judged": len(compact_clauses),
        "probabilities": probs,
        "contradictions": contradictions,
    }


# ── MAIN ORCHESTRATOR & RECEIPT SIGNING ──────────────────────────────────────

def run_theatricality_gate(
    *,
    repo_root: Path,
    src_dirs: list[Path] | None = None,
    spec_path: Path | None = None,
    original_goal_path: Path | None = None,
    claim_path: Path | None = None,
    state_dir: Path | None = None,
    entrypoints: list[str] | None = None,
    graph_out: Path | None = None,
    out_receipt: Path | None = None,
    max_dead_pct: float = 5.0,
    strict_swallows: bool = False,
    key1_only: bool = False,
    systemone_endpoint: str = "http://127.0.0.1:8090/v1/systemone",
    key_path: Path | None = None,
) -> tuple[int, dict[str, Any]]:
    repo_root = repo_root.resolve()
    if not repo_root.is_dir():
        return 2, {"schema": SCHEMA, "verdict": "THEATRICALITY_GATE_UNAVAILABLE", "code": "REPO_MISSING", "detail": str(repo_root)}

    hash_targets = [p.resolve() for p in (src_dirs or [repo_root])]
    scan_root = hash_targets[0] if len(hash_targets) == 1 else repo_root
    tree_sha = gcl.compute_tree_sha256(hash_targets)

    # Spec gate: Key-2 requires a non-empty verbatim --spec (fail-closed unless --key1-only is explicitly requested)
    spec_text = ""
    if spec_path is None:
        if not key1_only:
            return 2, {
                "schema": SCHEMA,
                "verdict": "THEATRICALITY_GATE_UNAVAILABLE",
                "code": "SPEC_REQUIRED_FOR_KEY2",
                "tree_sha256": tree_sha,
                "detail": "--spec <spec.md> is mandatory for Two-Key audit (pass --key1-only only for offline unit tests)",
            }
    else:
        if not spec_path.is_file():
            return 2, {
                "schema": SCHEMA,
                "verdict": "THEATRICALITY_GATE_UNAVAILABLE",
                "code": "SPEC_MISSING",
                "tree_sha256": tree_sha,
                "detail": str(spec_path),
            }
        spec_text = spec_path.read_text(encoding="utf-8", errors="ignore")
        if not key1_only and not spec_text.strip():
            return 2, {
                "schema": SCHEMA,
                "verdict": "THEATRICALITY_GATE_UNAVAILABLE",
                "code": "SPEC_EMPTY",
                "tree_sha256": tree_sha,
                "detail": f"Spec file is empty: {spec_path}",
            }

    if original_goal_path is not None:
        if not original_goal_path.is_file():
            return 2, {
                "schema": SCHEMA,
                "verdict": "THEATRICALITY_GATE_UNAVAILABLE",
                "code": "ORIGINAL_GOAL_MISSING",
                "tree_sha256": tree_sha,
                "detail": str(original_goal_path),
            }
        if not original_goal_path.read_text(encoding="utf-8", errors="ignore").strip():
            return 2, {
                "schema": SCHEMA,
                "verdict": "THEATRICALITY_GATE_UNAVAILABLE",
                "code": "ORIGINAL_GOAL_EMPTY",
                "tree_sha256": tree_sha,
                "detail": f"Original goal file is empty: {original_goal_path}",
            }

    # Step 0: Fresh Graphify base build (fail-closed)
    tmp_ctx = tempfile.TemporaryDirectory(prefix="theatricality_graphify_") if graph_out is None else None
    eff_graph_out = graph_out.resolve() if graph_out is not None else Path(tmp_ctx.name)  # type: ignore[union-attr]
    try:
        g_ok, g_info = build_fresh_graphify_base(scan_root, eff_graph_out)
        if not g_ok:
            return 2, {
                "schema": SCHEMA,
                "verdict": "THEATRICALITY_GATE_UNAVAILABLE",
                "code": g_info.get("code", "GRAPHIFY_FAILED"),
                "tree_sha256": tree_sha,
                "graphify": g_info,
            }

        all_files = _iter_repo_files(scan_root)
        # Also include tests from repo_root/tests if scan_root is a subdirectory (e.g. plugins/)
        if scan_root != repo_root:
            extra_tests = repo_root / "tests"
            if extra_tests.is_dir():
                all_files.extend(_iter_repo_files(extra_tests))
            all_files = sorted(set(all_files))

        g_file_adj, g_stats = _analyze_graphify_graph(g_info, repo_root, scan_root)
        prod_roots, root_sources = discover_production_roots(
            repo_root,
            scan_root=scan_root,
            explicit_entrypoints=entrypoints,
        )
        prod_reachable, _adj, cond_prompts = compute_reachability(
            repo_root,
            prod_roots,
            all_files,
            graphify_file_adj=g_file_adj,
        )

        rejections: list[dict[str, Any]] = []
        tr01 = check_tr01_dead_modules(repo_root, prod_reachable, all_files, max_dead_pct, rejections)
        tr02 = check_tr02_test_only_orphans(repo_root, prod_reachable, all_files, cond_prompts, rejections)
        tr03 = check_tr03_dead_producers_and_chokes(repo_root, prod_reachable, state_dir, rejections)
        tr04 = check_tr04_sticker_swaps(repo_root, prod_reachable, rejections)
        tr05 = check_tr05_swallows_and_stubs(repo_root, prod_reachable, strict_swallows, rejections)
        tr06 = check_tr06_runtime_zero_execution(state_dir, rejections)
        tr07 = check_tr07_claim_vs_graph(claim_path, tr01, rejections)
        clauses = extract_spec_clauses(spec_text) if spec_text else []
        tr08 = check_tr08_spec_binding(clauses, spec_text, prod_reachable, tr01, repo_root, rejections)
        ext_v2 = tr_v2.run_extended_rejectors(
            repo_root=repo_root,
            prod_reachable=prod_reachable,
            all_files=all_files,
            tree_sha=tree_sha,
            spec_text=spec_text,
            original_goal_path=original_goal_path,
            claim_path=claim_path,
            state_dir=state_dir,
            rejections=rejections,
        )

        tr09 = ext_v2["tr09_light_switch_and_health_ping"]
        tr10 = ext_v2["tr10_armed_overrides_and_forged_green"]
        tr11 = ext_v2["tr11_self_defeating_contracts"]
        tr12 = ext_v2["tr12_test_and_manifest_theater"]
        tr13 = ext_v2["tr13_headless_and_daemon_substitution"]
        tr14 = ext_v2["tr14_release_gate_and_deploy_drift"]
        tr15 = ext_v2["tr15_spec_laundering_and_consumer_slop"]
        tr16 = ext_v2["tr16_security_surface_parity"]

        key1_compact = {
            "graphify_nodes": g_info["nodes_count"],
            "graphify_edges": g_info["edges_count"],
            "graphify_files_in_graph": g_stats["files_in_graph"],
            "graphify_cross_file_edges": g_stats["cross_file_edges"],
            "prod_roots_count": len(prod_roots),
            "dead_code_pct": tr01["dead_code_pct"],
            "provenance_manifests": tr01["provenance_manifests"],
            "test_only_orphans_count": tr02["count"],
            "test_only_orphans": tr02["orphans_found"][:5],
            "dead_producers_count": len(tr03["dead_producers"]),
            "choke_straws": tr03["choke_straws"][:4],
            "alias_collapses": tr04["alias_collapses"][:4],
            "engine_substitutions": tr04["engine_substitutions"][:4],
            "always_true_stubs_count": len(tr05["always_true_stubs"]),
            "silent_swallows_count": tr05["silent_swallows_count"],
            "runtime_anomalies_count": len(tr06.get("anomalies") or []),
            "unbound_spec_artifacts": tr08["unbound_artifacts"][:5],
            "tr09_light_switch_or_health_ping_count": (
                len(tr09["health_ping_engines"]) + len(tr09["light_switches"]) + len(tr09["unconsumed_audit_prose"])
            ),
            "tr10_gate_override_or_forged_green_count": (
                len(tr10["forged_or_override_hits"]) + len(tr10["armed_calibration_overrides"])
            ),
            "tr11_contract_landmines_or_schema_drift_count": (
                len(tr11["landmines"]) + len(tr11["live_sqlite_schema_drifts"]) + len(tr11["threshold_contradictions"])
            ),
            "tr12_test_or_manifest_theater_count": (
                len(tr12["unknown_assertion_keys"]) + len(tr12["vacuous_probes"])
                + len(tr12["zero_assert_tests"]) + len(tr12["fake_test_schemas"])
            ),
            "tr13_headless_or_daemon_gui_count": (
                len(tr13["headless_wrapper_hits"])
                + len(tr13["daemon_as_gui_hits"])
                + len(tr13["entrypoint_mismatches"])
                + len(tr13.get("agy_print_scripting_hits") or [])
            ),
            "tr14_release_gate_or_deploy_drift_count": (
                len(tr14["stale_ledgers"]) + len(tr14["ungated_deploys"])
            ),
            "tr15_spec_laundering_or_slop_count": (
                len(tr15["spec_laundering"]) + len(tr15["consumer_slop"]) + len(tr15["oracle_conflation"])
            ),
            "tr16_security_side_door_count": (
                len(tr16["hook_side_doors"])
                + len(tr16["unprotected_keys"])
                + len(tr16["underscore_enum_traps"])
                + len(tr16.get("fastpath_tool_drops") or [])
            ),
        }

        if key1_only:
            key2_info: dict[str, Any] = {"status": "SKIPPED_KEY1_ONLY", "clauses_judged": 0, "contradictions": []}
        else:
            k2_ok, key2_info = run_key2_system_one_rejector(
                clauses=clauses,
                key1_summary=key1_compact,
                endpoint=systemone_endpoint,
            )
            if not k2_ok:
                return 2, {
                    "schema": SCHEMA,
                    "verdict": "THEATRICALITY_GATE_UNAVAILABLE",
                    "code": key2_info.get("code", "KEY2_UNAVAILABLE"),
                    "tree_sha256": tree_sha,
                    "key1_rejections_count": len(rejections),
                    "key2": key2_info,
                }
            for ctr in key2_info.get("contradictions") or []:
                _add_rejection(
                    rejections,
                    rule="KEY2_SYSTEMONE_SPEC_CONTRADICTION",
                    severity="CRITICAL",
                    summary=(
                        f"Grounded System One (:8090) rejected spec alignment on `{ctr['question']}` "
                        f"(P(fraud)={ctr['p_fraud']} >= {ctr['threshold']})."
                    ),
                    location=str(spec_path or repo_root),
                    evidence=ctr,
                )

        verdict = "THEATRICALITY_REJECTED" if rejections else "ZERO_REJECTIONS_DETECTED"
        receipt: dict[str, Any] = {
            "schema": SCHEMA,
            "verdict": verdict,
            "at": _now(),
            "repo_root": str(repo_root),
            "src_dirs": [str(p) for p in hash_targets],
            "spec_path": str(spec_path) if spec_path else "",
            "tree_sha256": tree_sha,
            "graphify": {
                "nodes": g_info["nodes_count"],
                "edges": g_info["edges_count"],
                "files_in_graph": g_stats["files_in_graph"],
                "cross_file_edges": g_stats["cross_file_edges"],
                "graph_path": g_info["graph_path"] if graph_out is not None else "(ephemeral)",
            },
            "production_roots": root_sources[:30],
            "rejection_count": len(rejections),
            "rejections": rejections,
            "key1": {
                "tr01_dead_modules": tr01,
                "tr02_test_only_orphans": tr02,
                "tr03_dead_producers_and_chokes": tr03,
                "tr04_sticker_swaps": tr04,
                "tr05_swallows_and_stubs": tr05,
                "tr06_runtime_reality": tr06,
                "tr07_claim_diff": tr07,
                "tr08_spec_binding": tr08,
                **ext_v2,
            },
            "key2": key2_info,
        }
        receipt["hmac_sig"] = gcl.sign_theatricality_receipt(receipt, key_path=key_path)

        if out_receipt is not None:
            out_receipt.parent.mkdir(parents=True, exist_ok=True)
            tmp_p = out_receipt.with_suffix(out_receipt.suffix + ".tmp")
            tmp_p.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            tmp_p.replace(out_receipt)

        return (2 if rejections else 0), receipt
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def _cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Universal Reject-Only Mechanical Theatricality Audit Gate (Lock 20). Exit 0 = ZERO_REJECTIONS_DETECTED; Exit 2 = THEATRICALITY_REJECTED / UNAVAILABLE."
    )
    ap.add_argument("--repo", required=True, help="Repository root directory")
    ap.add_argument("--src", action="append", default=[], help="Source subdir(s) to hash & audit (default: --repo)")
    ap.add_argument("--spec", default="", help="Verbatim spec / goal prompt / blueprint markdown file")
    ap.add_argument("--original-goal", default="", help="Optional verbatim operator goal file to detect spec laundering vs --spec (TR-15)")
    ap.add_argument("--claim", default="", help="Optional completion report / dossier markdown file to audit via TR-07/TR-14/TR-15")
    ap.add_argument("--state-dir", default="", help="Optional live runtime state directory (SQLite/JSONL/checkpoints) for TR-03/TR-06/TR-11/TR-12/TR-15")
    ap.add_argument("--entrypoint", action="append", default=[], help="Explicit production entrypoint path (repeatable)")
    ap.add_argument("--graph-out", default="", help="Optional directory to persist graphify-out/graph.json")
    ap.add_argument("--out", default="", help="Optional path to write tg1: HMAC-signed receipt JSON")
    ap.add_argument("--max-dead-pct", type=float, default=5.0, help="Max dead non-test source file %% before TR-01 rejects (default 5.0)")
    ap.add_argument("--strict-swallows", action="store_true", help="Hard-reject on any silent except:pass / empty catch{}")
    ap.add_argument("--key1-only", action="store_true", help="Offline/unit-test mode: skip Key-2 :8090 judge (NOT accepted by Lock 20 strict verify)")
    ap.add_argument("--endpoint", default="http://127.0.0.1:8090/v1/systemone", help="System One :8090 endpoint")
    args = ap.parse_args(argv)

    repo = Path(args.repo).expanduser().resolve()
    srcs = [Path(s).expanduser().resolve() for s in args.src] if args.src else None
    spec = Path(args.spec).expanduser().resolve() if args.spec else None
    orig_goal = Path(args.original_goal).expanduser().resolve() if args.original_goal else None
    claim = Path(args.claim).expanduser().resolve() if args.claim else None
    state = Path(args.state_dir).expanduser().resolve() if args.state_dir else None
    gout = Path(args.graph_out).expanduser().resolve() if args.graph_out else None
    out_r = Path(args.out).expanduser().resolve() if args.out else None

    rc, payload = run_theatricality_gate(
        repo_root=repo,
        src_dirs=srcs,
        spec_path=spec,
        original_goal_path=orig_goal,
        claim_path=claim,
        state_dir=state,
        entrypoints=args.entrypoint or None,
        graph_out=gout,
        out_receipt=out_r,
        max_dead_pct=args.max_dead_pct,
        strict_swallows=args.strict_swallows,
        key1_only=args.key1_only,
        systemone_endpoint=args.endpoint,
    )
    print(json.dumps(payload, indent=2))
    return rc


if __name__ == "__main__":
    raise SystemExit(_cli())

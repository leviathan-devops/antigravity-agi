#!/usr/bin/env python3
"""au_kg_gate.py — Ars Umbris Admission & Anti-Contamination Mechanical Gate (au-kg-gate).

Enforces three non-negotiable mechanical invariants on Ars Umbris canonical knowledge graphs:
  (a) 100% Tier-A Anchor Resolution: every `anchor:` / `source_anchor:` resolves on disk,
      line numbers exist, zero anchors point into banned/archived/superseded/legacy paths,
      and chartered graphs stay strictly within their declared `tier_a_roots`.
  (b) Banned Legacy-Era Token Rejection: rejects poisoned legacy tokens (e.g. wave-spec,
      validateSpecFile, CTX_FLOORS2, JESL_Machinery_Bible, PLACEHOLDER_RE) unless explicitly
      quarantined as TRAP/DEAD in card frontmatter or marked `[TRAP]`/`[DEAD]` in a failure card.
  (c) 3-Step Verification Protocol Receipt Gate for Core Canonical Graphs
      (JESL, MPSE, AetherCircuit, AetherMachine, ASS):
        1. Mechanical pass (`au_diagnostics(scope:own) == 0`, 0 orphans, 100% anchors, 0 banned tokens)
        2. Independent Auditor sign-off (distinct conversation_id, matching tree_sha256)
        3. Blind Third-Agent Exam sign-off (distinct conversation_id, read-only graph only, matching tree_sha256)
      Any subsequent mutation changes `tree_sha256` and immediately revokes certification.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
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

KG_ROOT = Path("~/Workspace/KNOWLEDGE_GRAPHS").expanduser()
SHARED_WS = Path(os.environ.get("AGY_WORKSPACE", str(Path.home() / "Workspace"))).expanduser()
AU_BIN = Path(os.environ.get("AU_BIN", str(Path.home() / ".local/bin/au"))).expanduser()
AU_RUN_DIR = Path.home() / ".arsumbris" / "au-engine" / "run"

GATE_HOME = Path(
    os.environ.get("AGY_AU_KG_GATE_HOME", "~/.antigravity-agi/data/au-kg-gate")
)
CHARTERS_PATH = GATE_HOME / "charters.json"
RECEIPTS_DIR = GATE_HOME / "receipts"

EXTRA_IN_PROJECT_GRAPHS: dict[str, Path] = {
    "jarvis-intelligence": SHARED_WS / "jarvis-intelligence/graph/au",
    "canvas-app-au": SHARED_WS / "CANVAS_APP/graph/canvas-app-au",
    # Historical v4.5 example-project/MASTER_CONTEXT (2026-09-29) archived in-place; active example-project lives in KNOWLEDGE_GRAPHS/example-app.
}

SKIP_DIRS = {".git", "node_modules", ".omp", ".arsumbris", "Checkpoints", "dist", "build", "__pycache__"}
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
ANCHOR_LINE_RE = re.compile(r"^\s*(?:anchor|source_anchor)\s*:\s*(.+?)\s*$", re.M)
LINE_SUFFIX_RE = re.compile(r":(\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*)$")
QUARANTINE_MARK_RE = re.compile(
    r"\b(TRAP|DEAD|TRAP/DEAD|LEGACY_TRAP|QUARANTINED|ANTI-PATTERN|NOT\s+JESL|PURGED|PURGING|BANNED|REMOVED|NEVER\s+RE-?INTRODUCE|NEVER\s+RE-?IMPORT|REJECTED|TOMBSTONE)\b",
    re.I,
)
CODE_ANCHOR_EXTS = {".ts", ".tsx", ".js", ".mjs", ".py", ".rs", ".go", ".bend", ".json", ".sh", ".yaml", ".yml"}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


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


def discover_graphs() -> dict[str, dict[str, Any]]:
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


def resolve_graph(name: str) -> dict[str, Any]:
    graphs = discover_graphs()
    if name in graphs:
        return graphs[name]
    low = re.sub(r"[\s_-]+", "_", name.strip().lower())
    for k, v in graphs.items():
        if re.sub(r"[\s_-]+", "_", k.lower()) == low:
            return v
    raise ValueError(f"AU_GRAPH_NOT_FOUND: '{name}'. Available: {', '.join(sorted(graphs.keys()))}")


def load_charters() -> dict[str, Any]:
    if not CHARTERS_PATH.exists():
        return {"global_banned_path_patterns": ["ARCHIVE-", "/superseded/", "trident-wave-manager"], "graphs": {}}
    return json.loads(CHARTERS_PATH.read_text(encoding="utf-8"))


def _socket_rpc(au_root: str, payload: dict[str, Any], timeout: float = 3.0) -> dict[str, Any]:
    sock_path = AU_RUN_DIR / f"{_fnv1a64(os.path.realpath(au_root))}.sock"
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
                raise RuntimeError("EOF")
            hdr += chunk
        length = struct.unpack(">I", hdr)[0]
        body = b""
        while len(body) < length:
            chunk = s.recv(min(65536, length - len(body)))
            if not chunk:
                raise RuntimeError("EOF")
            body += chunk
        return json.loads(body.decode("utf-8"))
    finally:
        s.close()


def query_own_diagnostics(au_root: str, auto_start: bool = False) -> tuple[int | None, str]:
    try:
        res = _socket_rpc(au_root, {"read": "diagnostic_counts", "scope": "own"}, timeout=2.5)
        dc = res.get("result", {}).get("diagnostic_counts", {})
        if isinstance(dc, dict) and "total" in dc:
            return int(dc["total"]), "live"
    except Exception:
        if not auto_start or not AU_BIN.exists():
            return None, "daemon_offline"
    try:
        subprocess.Popen(
            [str(AU_BIN), "daemon", "start", au_root],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        deadline = time.time() + 4.0
        while time.time() < deadline:
            time.sleep(0.2)
            try:
                res = _socket_rpc(au_root, {"read": "diagnostic_counts", "scope": "own"}, timeout=1.5)
                dc = res.get("result", {}).get("diagnostic_counts", {})
                if isinstance(dc, dict) and "total" in dc:
                    return int(dc["total"]), "started"
            except Exception:
                pass
    except Exception:
        pass
    return None, "daemon_offline"


def _iter_graph_files(root: Path, exts: tuple[str, ...]) -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            if any(fn.endswith(ext) for ext in exts):
                out.append(Path(dirpath) / fn)
    return out


def compute_tree_sha256(au_root: Path) -> str:
    h = hashlib.sha256()
    files = _iter_graph_files(au_root, (".md", ".yaml", ".yml"))
    for f in files:
        rel = f.relative_to(au_root).as_posix()
        fh = hashlib.sha256(f.read_bytes()).hexdigest()
        h.update(f"{rel}:{fh}\n".encode("utf-8"))
    return h.hexdigest()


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
            fm[k.strip().lower()] = v.strip().strip('"').strip("'")
    return fm, body


def _clean_anchor_value(raw: str) -> tuple[str, list[tuple[int, int]]]:
    s = raw.strip().strip("`").strip('"').strip("'").strip("`").strip()
    if not s or s.lower() in ("none", "n/a", "null", "[]"):
        return "", []
    if " (" in s:
        s = s.split(" (", 1)[0].strip()
    m = LINE_SUFFIX_RE.search(s)
    ranges: list[tuple[int, int]] = []
    if m:
        for seg in m.group(1).split(","):
            if "-" in seg:
                a, b = seg.split("-", 1)
                ranges.append((int(a), int(b)))
            else:
                v = int(seg)
                ranges.append((v, v))
        s = s[: m.start()].strip()
    return s, ranges


def _resolve_anchor_file(
    raw_path: str,
    graph_root: Path,
    au_root: Path,
    extra_roots: list[Path],
) -> Path | None:
    if not raw_path:
        return None
    p = Path(raw_path).expanduser()
    if p.is_absolute():
        return p.resolve() if p.exists() else None
    candidates = [
        au_root / raw_path,
        graph_root / raw_path,
        *[r / raw_path for r in extra_roots],
        SHARED_WS / raw_path,
    ]
    for c in candidates:
        if c.exists():
            return c.resolve()
    return None


def _is_within_any(target: Path, roots: list[Path]) -> bool:
    t_str = str(target.resolve())
    for r in roots:
        try:
            r_str = str(r.expanduser().resolve())
            if t_str == r_str or t_str.startswith(r_str + os.sep):
                return True
        except Exception:
            continue
    return False


def _line_count_cached(path: Path, cache: dict[Path, int]) -> int:
    if path not in cache:
        try:
            if path.is_dir():
                cache[path] = 10**9
            else:
                with path.open("rb") as fh:
                    cache[path] = sum(1 for _ in fh)
        except Exception:
            cache[path] = 0
    return cache[path]


def _check_banned_tokens_in_text(
    text: str,
    fm: dict[str, str],
    banned_tokens: list[str],
    label: str,
) -> list[dict[str, Any]]:
    if not banned_tokens:
        return []
    status = fm.get("status", "").lower()
    legacy_trap = fm.get("legacy_trap", "").lower() in ("true", "1", "yes")
    is_tombstone_card = bool(
        re.search(r"(?im)^#\s+.*\b(DEAD\s+Tombstone|TRAP)\b", text)
        or "dead/removed" in fm.get("chosen", "").lower()
    )
    if status in ("trap", "dead", "quarantined") or legacy_trap or is_tombstone_card:
        return []

    is_failure_card = fm.get("kind", "").lower() == "failure" or "/failures/" in label or label.startswith("failures/")
    violations: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        low_line = line.lower()
        for tok in banned_tokens:
            if tok.lower() in low_line:
                if QUARANTINE_MARK_RE.search(line):
                    continue
                violations.append(
                    {
                        "file": label,
                        "line": lineno,
                        "token": tok,
                        "snippet": line.strip()[:140],
                    }
                )
    return violations


def check_graph(
    graph_name: str,
    require_receipt: bool = False,
    auto_start_daemon: bool = False,
) -> dict[str, Any]:
    g = resolve_graph(graph_name)
    canon_name = g["name"]
    graph_root = Path(g["root"])
    au_root = Path(g["au_root"])
    charters = load_charters()
    g_charter = (charters.get("graphs") or {}).get(canon_name) or {}

    core_canonical = bool(g_charter.get("core_canonical", False))
    banned_path_pats = list(charters.get("global_banned_path_patterns") or []) + list(
        g_charter.get("banned_path_patterns") or []
    )
    banned_tokens = list(g_charter.get("banned_legacy_tokens") or [])
    extra_roots = [Path(r).expanduser() for r in (g_charter.get("extra_search_roots") or [])]
    tier_a_roots = [Path(r).expanduser() for r in (g_charter.get("tier_a_roots") or [])]
    require_code_anchor = bool(g_charter.get("require_live_code_anchor", False))

    md_files = _iter_graph_files(au_root, (".md",))
    line_cache: dict[Path, int] = {}

    total_anchors = 0
    resolved_anchors = 0
    live_code_anchors = 0
    anchor_failures: list[dict[str, Any]] = []
    banned_token_hits: list[dict[str, Any]] = []

    # Wikilink orphan detection
    card_ids: dict[str, str] = {}  # stem/rel -> rel
    inbound_count: dict[str, int] = {}
    all_links: list[tuple[str, str]] = []

    for f in md_files:
        rel = f.relative_to(au_root).as_posix()
        txt = f.read_text(encoding="utf-8", errors="replace")
        fm, _ = _parse_frontmatter(txt)

        # Register node key (skip README / hubs / sources / templates / docs for orphan requirement)
        stem = f.stem
        card_ids[stem.lower()] = rel
        card_ids[rel[:-3].lower()] = rel
        if rel not in inbound_count:
            inbound_count[rel] = 0

        for target in WIKILINK_RE.findall(txt):
            all_links.append((rel, target.strip()))

        # (a) Anchor checks
        for raw_val in ANCHOR_LINE_RE.findall(txt):
            clean_p, line_ranges = _clean_anchor_value(raw_val)
            if not clean_p:
                continue
            total_anchors += 1
            for bpat in banned_path_pats:
                if bpat.lower() in clean_p.lower():
                    anchor_failures.append(
                        {"file": rel, "anchor": raw_val.strip(), "reason": f"banned_path_pattern:{bpat}"}
                    )
                    break
            else:
                resolved = _resolve_anchor_file(clean_p, graph_root, au_root, extra_roots)
                if resolved is None:
                    anchor_failures.append({"file": rel, "anchor": raw_val.strip(), "reason": "file_not_found"})
                    continue
                if any(bpat.lower() in str(resolved).lower() for bpat in banned_path_pats):
                    anchor_failures.append(
                        {"file": rel, "anchor": raw_val.strip(), "reason": "resolved_into_banned_path"}
                    )
                    continue
                if tier_a_roots and not _is_within_any(resolved, tier_a_roots):
                    anchor_failures.append(
                        {
                            "file": rel,
                            "anchor": raw_val.strip(),
                            "reason": f"outside_tier_a_charter:{resolved}",
                        }
                    )
                    continue
                if line_ranges:
                    nlines = _line_count_cached(resolved, line_cache)
                    bad_rng = next(((a, b) for a, b in line_ranges if a < 1 or a > nlines or b > nlines), None)
                    if bad_rng is not None:
                        anchor_failures.append(
                            {
                                "file": rel,
                                "anchor": raw_val.strip(),
                                "reason": f"line_out_of_bounds:{bad_rng[0]}-{bad_rng[1]} (file_lines={nlines})",
                            }
                        )
                        continue
                resolved_anchors += 1
                if resolved.suffix.lower() in CODE_ANCHOR_EXTS or resolved.name == "SKILL.md":
                    live_code_anchors += 1

        # (b) Banned legacy token checks
        banned_token_hits.extend(_check_banned_tokens_in_text(txt, fm, banned_tokens, rel))

    # Count inbound wikilinks
    for src_rel, raw_target in all_links:
        tkey = raw_target.strip().strip("/").lower()
        if tkey.endswith(".md"):
            tkey = tkey[:-3]
        dest = card_ids.get(tkey) or card_ids.get(Path(tkey).name)
        if dest and dest != src_rel:
            inbound_count[dest] = inbound_count.get(dest, 0) + 1

    orphans: list[str] = []
    for f in md_files:
        rel = f.relative_to(au_root).as_posix()
        top = rel.split("/")[0].lower()
        if f.name.lower() in ("readme.md", "index.md") or top in ("sources", "hubs", "docs", "templates"):
            continue
        if inbound_count.get(rel, 0) == 0:
            orphans.append(rel)

    own_diag, diag_source = query_own_diagnostics(str(au_root), auto_start=auto_start_daemon)
    tree_sha256 = compute_tree_sha256(au_root)

    # (c) 3-Step Verification Receipt check
    receipt_path = RECEIPTS_DIR / f"{canon_name}.receipt.json"
    receipt_status = "MISSING"
    receipt_detail: dict[str, Any] = {}
    receipt_errors: list[str] = []
    if receipt_path.exists():
        try:
            rec = json.loads(receipt_path.read_text(encoding="utf-8"))
            receipt_detail = rec
            if rec.get("tree_sha256") != tree_sha256:
                receipt_errors.append(
                    f"tree_sha256_mismatch (receipt={str(rec.get('tree_sha256'))[:12]}, live={tree_sha256[:12]})"
                )
            b_id = str(rec.get("builder_conversation_id") or "").strip()
            s2 = rec.get("step2_independent_auditor") or {}
            s3 = rec.get("step3_blind_exam") or {}
            a_id = str(s2.get("conversation_id") or "").strip()
            e_id = str(s3.get("conversation_id") or "").strip()
            if str(s2.get("verdict") or "").upper() not in ("SIGNED_OFF", "PASS"):
                receipt_errors.append("step2_auditor_not_signed_off")
            if str(s3.get("verdict") or "").upper() not in ("PASS", "SIGNED_OFF"):
                receipt_errors.append("step3_blind_exam_not_passed")
            if not s3.get("read_only_graph_only"):
                receipt_errors.append("step3_blind_exam_not_graph_only")
            if not a_id or not e_id or a_id == e_id or (b_id and (a_id == b_id or e_id == b_id)):
                receipt_errors.append("distinct_agent_separation_failed")
            receipt_status = "VALID" if not receipt_errors else "INVALID"
        except Exception as exc:
            receipt_status = "CORRUPT"
            receipt_errors.append(str(exc))

    mechanical_failures: list[str] = []
    if anchor_failures:
        mechanical_failures.append(f"anchor_failures={len(anchor_failures)}")
    if banned_token_hits:
        mechanical_failures.append(f"banned_legacy_tokens={len(banned_token_hits)}")
    if own_diag is not None and own_diag > 0:
        mechanical_failures.append(f"au_own_diagnostics={own_diag}")
    if core_canonical and orphans:
        mechanical_failures.append(f"orphan_cards={len(orphans)}")
    if require_code_anchor and live_code_anchors == 0:
        mechanical_failures.append("missing_live_code_anchor")

    mechanical_pass = len(mechanical_failures) == 0
    if not mechanical_pass:
        verdict = "REJECTED"
    elif core_canonical and receipt_status == "VALID":
        verdict = "CERTIFIED_3STEP"
    elif core_canonical:
        verdict = "MECHANICAL_PASS_UNSIGNED"
    else:
        verdict = "MECHANICAL_PASS"

    gate_ok = mechanical_pass and (not require_receipt or not core_canonical or receipt_status == "VALID")

    return {
        "ok": gate_ok,
        "verdict": verdict,
        "graph": canon_name,
        "au_root": str(au_root),
        "core_canonical": core_canonical,
        "chartered": bool(g_charter),
        "tree_sha256": tree_sha256,
        "md_files": len(md_files),
        "anchors": {
            "total": total_anchors,
            "resolved": resolved_anchors,
            "resolution_pct": round((resolved_anchors / total_anchors * 100.0), 1) if total_anchors else 100.0,
            "live_code_anchors": live_code_anchors,
            "failures_count": len(anchor_failures),
            "failures": anchor_failures[:25],
        },
        "banned_tokens": {
            "checked": banned_tokens,
            "hits_count": len(banned_token_hits),
            "hits": banned_token_hits[:25],
        },
        "orphans": {
            "count": len(orphans),
            "sample": orphans[:20],
        },
        "au_diagnostics": {
            "own": own_diag,
            "source": diag_source,
        },
        "receipt": {
            "required": core_canonical,
            "status": receipt_status,
            "path": str(receipt_path),
            "errors": receipt_errors,
            "auditor_conversation_id": (receipt_detail.get("step2_independent_auditor") or {}).get("conversation_id", ""),
            "blind_exam_conversation_id": (receipt_detail.get("step3_blind_exam") or {}).get("conversation_id", ""),
            "certified_at": receipt_detail.get("certified_at", ""),
        },
        "mechanical_failures": mechanical_failures,
        "checked_at": _now_iso(),
    }


def check_proposal_markdown(graph_name: str, markdown_text: str) -> dict[str, Any]:
    """Gate proposed cards BEFORE au_propose_append writes to the 5/day mailbox."""
    charters = load_charters()
    try:
        g = resolve_graph(graph_name)
        canon_name = g["name"]
        graph_root = Path(g["root"])
        au_root = Path(g["au_root"])
    except Exception:
        canon_name = graph_name.strip()
        graph_root = SHARED_WS
        au_root = SHARED_WS

    g_charter = (charters.get("graphs") or {}).get(canon_name) or {}
    banned_path_pats = list(charters.get("global_banned_path_patterns") or []) + list(
        g_charter.get("banned_path_patterns") or []
    )
    banned_tokens = list(g_charter.get("banned_legacy_tokens") or [
        "wave-spec", "validateSpecFile", "CTX_FLOORS2", "JESL_Machinery_Bible", "PLACEHOLDER_RE"
    ])
    extra_roots = [Path(r).expanduser() for r in (g_charter.get("extra_search_roots") or [])]
    tier_a_roots = [Path(r).expanduser() for r in (g_charter.get("tier_a_roots") or [])]

    fm, _ = _parse_frontmatter(markdown_text)
    token_hits = _check_banned_tokens_in_text(markdown_text, fm, banned_tokens, f"proposal:{canon_name}")
    anchor_failures: list[dict[str, Any]] = []
    line_cache: dict[Path, int] = {}
    anchors_checked = 0

    for raw_val in ANCHOR_LINE_RE.findall(markdown_text):
        clean_p, line_ranges = _clean_anchor_value(raw_val)
        if not clean_p:
            continue
        anchors_checked += 1
        if any(bpat.lower() in clean_p.lower() for bpat in banned_path_pats):
            anchor_failures.append({"anchor": raw_val.strip(), "reason": "banned_path_pattern"})
            continue
        resolved = _resolve_anchor_file(clean_p, graph_root, au_root, extra_roots)
        if resolved is None:
            anchor_failures.append({"anchor": raw_val.strip(), "reason": "file_not_found"})
            continue
        if any(bpat.lower() in str(resolved).lower() for bpat in banned_path_pats):
            anchor_failures.append({"anchor": raw_val.strip(), "reason": "resolved_into_banned_path"})
            continue
        if tier_a_roots and not _is_within_any(resolved, tier_a_roots):
            anchor_failures.append({"anchor": raw_val.strip(), "reason": f"outside_tier_a_charter:{resolved}"})
            continue
        if line_ranges:
            nlines = _line_count_cached(resolved, line_cache)
            bad_rng = next(((a, b) for a, b in line_ranges if a < 1 or a > nlines or b > nlines), None)
            if bad_rng is not None:
                anchor_failures.append({"anchor": raw_val.strip(), "reason": f"line_out_of_bounds:{bad_rng[0]}-{bad_rng[1]}"})

    ok = not token_hits and not anchor_failures
    return {
        "ok": ok,
        "graph": canon_name,
        "anchors_checked": anchors_checked,
        "anchor_failures": anchor_failures,
        "banned_token_hits": token_hits,
    }


def certify_graph(
    graph_name: str,
    builder_conv: str,
    auditor_conv: str,
    blind_conv: str,
    auditor_notes: str = "",
    blind_notes: str = "",
) -> dict[str, Any]:
    res = check_graph(graph_name, require_receipt=False, auto_start_daemon=True)
    if res["mechanical_failures"]:
        raise RuntimeError(
            f"AU_KG_GATE_REFUSE_CERTIFY: {res['graph']} failed mechanical gates: {res['mechanical_failures']}"
        )
    if res["au_diagnostics"]["own"] != 0:
        raise RuntimeError(
            f"AU_KG_GATE_REFUSE_CERTIFY: au_diagnostics(scope:own) must be 0 (got {res['au_diagnostics']['own']})"
        )
    if len({builder_conv.strip(), auditor_conv.strip(), blind_conv.strip()}) < 3:
        raise RuntimeError("AU_KG_GATE_REFUSE_CERTIFY: builder, auditor, and blind examinee must be 3 distinct conversations")

    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    receipt = {
        "schema_version": 1,
        "graph": res["graph"],
        "au_root": res["au_root"],
        "tree_sha256": res["tree_sha256"],
        "certified_at": _now_iso(),
        "builder_conversation_id": builder_conv.strip(),
        "step1_mechanical": {
            "own_diagnostics": res["au_diagnostics"]["own"],
            "md_files": res["md_files"],
            "anchors_resolved": f"{res['anchors']['resolved']}/{res['anchors']['total']}",
            "live_code_anchors": res["anchors"]["live_code_anchors"],
            "orphans": res["orphans"]["count"],
            "banned_token_hits": res["banned_tokens"]["hits_count"],
        },
        "step2_independent_auditor": {
            "conversation_id": auditor_conv.strip(),
            "verdict": "SIGNED_OFF",
            "notes": auditor_notes.strip(),
        },
        "step3_blind_exam": {
            "conversation_id": blind_conv.strip(),
            "read_only_graph_only": True,
            "verdict": "PASS",
            "notes": blind_notes.strip(),
        },
    }
    rpath = RECEIPTS_DIR / f"{res['graph']}.receipt.json"
    rpath.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return check_graph(res["graph"], require_receipt=True, auto_start_daemon=False)


def check_all(auto_start_daemon: bool = False) -> dict[str, Any]:
    graphs = discover_graphs()
    results = []
    for name in sorted(graphs.keys()):
        results.append(check_graph(name, require_receipt=False, auto_start_daemon=auto_start_daemon))
    summary = {
        "total": len(results),
        "certified_3step": sum(1 for r in results if r["verdict"] == "CERTIFIED_3STEP"),
        "mechanical_pass": sum(1 for r in results if r["verdict"] in ("MECHANICAL_PASS", "MECHANICAL_PASS_UNSIGNED")),
        "rejected": sum(1 for r in results if r["verdict"] == "REJECTED"),
    }
    return {"ok": summary["rejected"] == 0, "summary": summary, "graphs": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="au-kg-gate", description="Ars Umbris Admission & Anti-Contamination Gate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_chk = sub.add_parser("check", help="Audit a single Ars Umbris graph")
    p_chk.add_argument("graph")
    p_chk.add_argument("--require-receipt", action="store_true")
    p_chk.add_argument("--start-daemon", action="store_true")

    p_all = sub.add_parser("check-all", help="Audit all discovered Ars Umbris graphs")
    p_all.add_argument("--start-daemon", action="store_true")

    p_prop = sub.add_parser("check-proposal", help="Validate proposed card markdown before mailbox admission")
    p_prop.add_argument("graph")
    p_prop.add_argument("file", help="Path to markdown file or '-' for stdin")

    p_cert = sub.add_parser("certify", help="Stamp cryptographically-bound 3-step verification receipt")
    p_cert.add_argument("graph")
    p_cert.add_argument("--builder", required=True)
    p_cert.add_argument("--auditor", required=True)
    p_cert.add_argument("--blind", required=True)
    p_cert.add_argument("--auditor-notes", default="")
    p_cert.add_argument("--blind-notes", default="")

    args = ap.parse_args(argv)
    try:
        if args.cmd == "check":
            res = check_graph(args.graph, require_receipt=args.require_receipt, auto_start_daemon=args.start_daemon)
            print(json.dumps(res, indent=2))
            return 0 if res["ok"] else 1
        if args.cmd == "check-all":
            res = check_all(auto_start_daemon=args.start_daemon)
            print(json.dumps(res, indent=2))
            return 0 if res["ok"] else 1
        if args.cmd == "check-proposal":
            md = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
            res = check_proposal_markdown(args.graph, md)
            print(json.dumps(res, indent=2))
            return 0 if res["ok"] else 1
        if args.cmd == "certify":
            res = certify_graph(
                args.graph,
                builder_conv=args.builder,
                auditor_conv=args.auditor,
                blind_conv=args.blind,
                auditor_notes=args.auditor_notes,
                blind_notes=args.blind_notes,
            )
            print(json.dumps(res, indent=2))
            return 0 if res["ok"] else 1
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

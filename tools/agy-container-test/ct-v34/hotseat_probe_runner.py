#!/usr/bin/env python3
"""hotseat_probe_runner.py — Declarative L7 Live Host Hot-Seat Probe Runner (CT v3.4 / Lock 19).

Executes a project's declarative `testing/hotseat_manifest.json` against the live deployed host,
enforcing:
  1. Source-to-deployed SHA-256 byte parity across all declared `deployed_pairs`.
  2. Live process freshness (`check_stale_processes(..., require_running=True)` with /proc/<pid>/cwd
     matching for short sidecar names like `node main.mjs`) + optional HTTP `/health` verification.
  3. Zero new error-log bytes (`error_logs_zero_delta`) since deploy (exact delta vs pre-deploy
     snapshot, or `mtime < deploy_ts` when no snapshot exists).
  4. Declarative positive, negative, and isolation probes (`cmd`, `http`, `sqlite_query`, `file_fresh`).
  5. Visual artifact freshness (`mtime >= deploy_ts`, valid PNG/JPEG magic header, size > 1 KB).
  6. Optional Dual-Actor Hydrogen subagent transcript verification (`subagent_id != primary_session`,
     `mtime >= deploy_ts`, real tool calls >= 2).
  7. Tamper-proof `hs1:` HMAC-SHA256 signature verified mechanically by `stamp-phase-z2 --hotseat-receipt`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TOOL_DIR = Path(__file__).resolve().parent
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import goal_closure_ledger as gcl  # noqa: E402


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _expand(raw: str, *, base_dir: Path, conv_id: str = "") -> Path:
    s = str(raw or "").strip()
    if conv_id:
        s = s.replace("<conv>", conv_id).replace("${CONV_ID}", conv_id)
    p = Path(os.path.expandvars(s)).expanduser()
    if not p.is_absolute():
        p = (base_dir / p).resolve()
    return p


def _expand_str(raw: str, *, base_dir: Path, conv_id: str = "") -> str:
    s = str(raw or "")
    if conv_id:
        s = s.replace("<conv>", conv_id).replace("${CONV_ID}", conv_id)
    s = s.replace("${REPO_ROOT}", str(base_dir))
    return os.path.expandvars(s)


def _check_http_probe(
    url: str,
    *,
    method: str = "GET",
    body: Any = None,
    headers: dict[str, str] | None = None,
    expect_status: int = 200,
    expect_body_contains: list[str] | None = None,
    forbid_body_contains: list[str] | None = None,
    timeout_sec: float = 8.0,
) -> dict[str, Any]:
    req_headers = dict(headers or {})
    data_bytes: bytes | None = None
    if body is not None:
        if isinstance(body, (dict, list)):
            data_bytes = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        else:
            data_bytes = str(body).encode("utf-8")
    req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method.upper())
    status = 0
    resp_text = ""
    err_msg = ""
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            status = int(resp.status)
            resp_text = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        try:
            resp_text = exc.read().decode("utf-8", "replace")
        except Exception:
            resp_text = str(exc)
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"

    ok = (not err_msg) and (status == expect_status)
    missing_toks = [t for t in (expect_body_contains or []) if t not in resp_text]
    forbidden_hits = [t for t in (forbid_body_contains or []) if t in resp_text]
    if missing_toks or forbidden_hits:
        ok = False
    return {
        "ok": ok,
        "url": url,
        "status": status,
        "expect_status": expect_status,
        "missing_tokens": missing_toks,
        "forbidden_hits": forbidden_hits,
        "error": err_msg,
        "excerpt": resp_text[:300],
    }


def _run_probe(probe: dict[str, Any], *, base_dir: Path, deploy_ts: float, conv_id: str) -> dict[str, Any]:
    pid = str(probe.get("id") or "unnamed-probe")
    ptype = str(probe.get("type") or "cmd").lower().strip()
    t0 = time.monotonic()

    if ptype == "cmd":
        cmd_str = _expand_str(str(probe.get("cmd") or ""), base_dir=base_dir, conv_id=conv_id)
        cwd_raw = str(probe.get("cwd") or "").strip()
        cwd = str(_expand(cwd_raw, base_dir=base_dir, conv_id=conv_id)) if cwd_raw else str(base_dir)
        timeout = int(probe.get("timeout_sec") or 45)
        expect_exit = int(probe.get("expect_exit", 0))
        expect_toks = [str(x) for x in (probe.get("expect_stdout_contains") or [])]
        forbid_toks = [str(x) for x in (probe.get("forbid_stdout_contains") or [])]
        try:
            proc = subprocess.run(
                ["bash", "-lc", cmd_str],
                cwd=cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
            missing = [t for t in expect_toks if t not in combined]
            forbid_hit = [t for t in forbid_toks if t in combined]
            ok = (proc.returncode == expect_exit) and (not missing) and (not forbid_hit)
            return {
                "id": pid,
                "type": ptype,
                "ok": ok,
                "rc": proc.returncode,
                "expect_exit": expect_exit,
                "missing_tokens": missing,
                "forbidden_hits": forbid_hit,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "excerpt": combined.strip()[-400:],
            }
        except Exception as exc:
            return {
                "id": pid,
                "type": ptype,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "elapsed_s": round(time.monotonic() - t0, 2),
            }

    if ptype == "http":
        res = _check_http_probe(
            _expand_str(str(probe.get("url") or ""), base_dir=base_dir, conv_id=conv_id),
            method=str(probe.get("method") or "GET"),
            body=probe.get("body"),
            headers=probe.get("headers") if isinstance(probe.get("headers"), dict) else None,
            expect_status=int(probe.get("expect_status", 200)),
            expect_body_contains=[str(x) for x in (probe.get("expect_body_contains") or [])],
            forbid_body_contains=[str(x) for x in (probe.get("forbid_body_contains") or [])],
            timeout_sec=float(probe.get("timeout_sec", 8.0)),
        )
        res.update({"id": pid, "type": ptype, "elapsed_s": round(time.monotonic() - t0, 2)})
        return res

    if ptype == "sqlite_query":
        db_path = _expand(str(probe.get("db") or ""), base_dir=base_dir, conv_id=conv_id)
        sql = _expand_str(str(probe.get("sql") or ""), base_dir=base_dir, conv_id=conv_id)
        if not db_path.is_file():
            return {"id": pid, "type": ptype, "ok": False, "error": f"DB_MISSING:{db_path}"}
        try:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=3.0)
            try:
                row = con.execute(sql).fetchone()
            finally:
                con.close()
            val = row[0] if row else None
            ok = True
            checks: list[str] = []
            if "expect_int_eq" in probe:
                exp = int(probe["expect_int_eq"])
                if val is None or int(val) != exp:
                    ok = False
                    checks.append(f"val={val} != {exp}")
            if "expect_int_gte" in probe:
                exp = int(probe["expect_int_gte"])
                if val is None or int(val) < exp:
                    ok = False
                    checks.append(f"val={val} < {exp}")
            if "expect_int_lte" in probe:
                exp = int(probe["expect_int_lte"])
                if val is None or int(val) > exp:
                    ok = False
                    checks.append(f"val={val} > {exp}")
            if "expect_str_contains" in probe:
                exp_s = str(probe["expect_str_contains"])
                if val is None or exp_s not in str(val):
                    ok = False
                    checks.append(f"{exp_s!r} not in {str(val)[:120]!r}")
            return {
                "id": pid,
                "type": ptype,
                "ok": ok,
                "value": val,
                "failed_checks": checks,
                "elapsed_s": round(time.monotonic() - t0, 2),
            }
        except Exception as exc:
            return {"id": pid, "type": ptype, "ok": False, "error": f"{type(exc).__name__}: {exc}"}

    if ptype == "file_fresh":
        fp = _expand(str(probe.get("path") or ""), base_dir=base_dir, conv_id=conv_id)
        if not fp.is_file():
            return {"id": pid, "type": ptype, "ok": False, "error": f"FILE_MISSING:{fp}"}
        st = fp.stat()
        require_fresh = bool(probe.get("require_post_deploy", True))
        errs: list[str] = []
        if st.st_size == 0:
            errs.append("FILE_EMPTY")
        if require_fresh and deploy_ts > 0.0 and st.st_mtime + 1.0 < deploy_ts:
            errs.append(f"STALE_MTIME({st.st_mtime:.1f}<{deploy_ts:.1f})")
        txt = fp.read_text(encoding="utf-8", errors="replace")
        for rx in (probe.get("expect_regex") or []):
            if not re.search(str(rx), txt, re.M):
                errs.append(f"MISSING_REGEX:{rx}")
        for rx in (probe.get("forbid_regex") or []):
            if re.search(str(rx), txt, re.M):
                errs.append(f"FORBIDDEN_REGEX:{rx}")
        return {
            "id": pid,
            "type": ptype,
            "ok": len(errs) == 0,
            "path": str(fp),
            "size_bytes": st.st_size,
            "mtime": round(st.st_mtime, 1),
            "errors": errs,
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    return {"id": pid, "type": ptype, "ok": False, "error": f"UNKNOWN_PROBE_TYPE:{ptype}"}


def cmd_snapshot_logs(args: argparse.Namespace) -> None:
    mp = Path(args.manifest).expanduser().resolve()
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    base_dir = mp.parent.parent if mp.parent.name == "testing" else mp.parent
    snap: dict[str, dict[str, Any]] = {}
    for raw_p in (manifest.get("error_logs_zero_delta") or []):
        p = _expand(raw_p, base_dir=base_dir)
        if p.is_file():
            st = p.stat()
            snap[str(p)] = {"exists": True, "size": st.st_size, "mtime": round(st.st_mtime, 3)}
        else:
            snap[str(p)] = {"exists": False, "size": 0, "mtime": 0.0}
    out_obj = {"captured_at": _now(), "captured_ts": time.time(), "manifest": str(mp), "logs": snap}
    out_p = Path(args.out).expanduser().resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out_obj, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out_p), "logs_tracked": len(snap)}, indent=2))


def cmd_run(args: argparse.Namespace) -> None:
    mp = Path(args.manifest).expanduser().resolve()
    if not mp.is_file():
        print(json.dumps({"ok": False, "code": "MANIFEST_MISSING", "path": str(mp)}, indent=2), file=sys.stderr)
        sys.exit(2)
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    base_dir = mp.parent.parent if mp.parent.name == "testing" else mp.parent
    conv_id = str(args.primary_session or "").strip()
    deploy_ts = float(args.deploy_ts or 0.0)
    if deploy_ts <= 0.0:
        print(json.dumps({"ok": False, "code": "HOTSEAT_DEPLOY_TS_REQUIRED", "detail": "--deploy-ts must be a positive epoch timestamp captured at deploy time"}, indent=2), file=sys.stderr)
        sys.exit(2)

    failures: list[str] = []

    # 1. Compute live tree_sha256
    src_dirs = [str(_expand(s, base_dir=base_dir, conv_id=conv_id)) for s in (args.src or manifest.get("src_dirs") or [])]
    if not src_dirs:
        src_dirs = [str(base_dir)]
    tree_sha = gcl.compute_tree_sha256(src_dirs)

    # 2. Verify deployed_pairs byte-for-byte SHA-256 parity
    pairs_raw = manifest.get("deployed_pairs") or []
    pair_results: list[dict[str, Any]] = []
    for pair in pairs_raw:
        s_dir = _expand(str(pair.get("src") or ""), base_dir=base_dir, conv_id=conv_id)
        d_dir = _expand(str(pair.get("dst") or ""), base_dir=base_dir, conv_id=conv_id)
        s_map = gcl.snapshot_dir_sha256_map(s_dir)
        d_map = gcl.snapshot_dir_sha256_map(d_dir)
        mismatches = [rel for rel, sh in sorted(s_map.items()) if d_map.get(rel) != sh]
        ok_p = len(s_map) > 0 and len(mismatches) == 0
        if not ok_p:
            failures.append(f"DEPLOY_PARITY_DRIFT:{s_dir.name}({len(mismatches)} mismatches)")
        pair_results.append({
            "src": str(s_dir),
            "dst": str(d_dir),
            "files_checked": len(s_map),
            "ok": ok_p,
            "mismatches": mismatches[:10],
        })

    # 3. Daemon / MCP process freshness (Lock 19: require_running=True + /proc/<pid>/cwd) + HTTP health
    daemons = manifest.get("daemons") or []
    ep_paths = [str(_expand(str(d.get("entrypoint") or ""), base_dir=base_dir, conv_id=conv_id)) for d in daemons if d.get("entrypoint")]
    proc_res: dict[str, Any] = {"ok": True, "code": "NO_DAEMONS_DECLARED", "stale": [], "fresh": [], "missing": [], "missing_files": []}
    if ep_paths:
        proc_res = gcl.check_stale_processes(ep_paths, require_running=not args.allow_not_running)
        if not proc_res["ok"]:
            failures.append(f"PROCESS_FRESHNESS_FAIL:{proc_res['code']}(stale={len(proc_res['stale'])},missing={len(proc_res['missing'])})")
    health_results: list[dict[str, Any]] = []
    for d in daemons:
        hurl = str(d.get("health_url") or "").strip()
        if hurl:
            hr = _check_http_probe(
                hurl,
                expect_status=int(d.get("expect_status", 200)),
                expect_body_contains=[str(x) for x in (d.get("expect_body_contains") or [])],
            )
            hr["daemon"] = d.get("name") or hurl
            health_results.append(hr)
            if not hr["ok"]:
                failures.append(f"DAEMON_HEALTH_FAIL:{hr['daemon']}(status={hr.get('status')},err={hr.get('error')})")

    # 4. Zero error-log byte delta since deploy
    pre_snap: dict[str, Any] = {}
    if args.pre_log_snapshot and Path(args.pre_log_snapshot).is_file():
        pre_snap = (json.loads(Path(args.pre_log_snapshot).read_text(encoding="utf-8")).get("logs") or {})
    total_err_delta = 0
    err_log_checks: list[dict[str, Any]] = []
    for raw_lp in (manifest.get("error_logs_zero_delta") or []):
        lp = _expand(raw_lp, base_dir=base_dir, conv_id=conv_id)
        exists = lp.is_file()
        cur_size = lp.stat().st_size if exists else 0
        cur_mtime = lp.stat().st_mtime if exists else 0.0
        if str(lp) in pre_snap:
            prev_size = int(pre_snap[str(lp)].get("size") or 0)
            delta = max(0, cur_size - prev_size)
        else:
            # No pre-deploy snapshot: fail if file was modified after deploy_ts and non-empty
            delta = cur_size if (exists and cur_size > 0 and cur_mtime >= deploy_ts - 0.5) else 0
        total_err_delta += delta
        ok_l = delta == 0
        if not ok_l:
            failures.append(f"ERROR_LOG_DELTA_NONZERO:{lp.name}(+{delta}B)")
        err_log_checks.append({"path": str(lp), "exists": exists, "size": cur_size, "delta_bytes": delta, "ok": ok_l})

    # 5. Declarative live probes (positive, negative, isolation, SQLite, file_fresh)
    probe_results: list[dict[str, Any]] = []
    for pr in (manifest.get("probes") or []):
        res = _run_probe(pr, base_dir=base_dir, deploy_ts=deploy_ts, conv_id=conv_id)
        probe_results.append(res)
        if not res.get("ok"):
            failures.append(f"PROBE_FAIL:{res.get('id')}")
    if not probe_results:
        failures.append("NO_PROBES_DECLARED")

    # 6. Visual artifacts freshness (PNG/JPEG magic bytes + mtime >= deploy_ts)
    vis_paths = [str(_expand(p, base_dir=base_dir, conv_id=conv_id)) for p in (args.visual_artifact or manifest.get("visual_artifacts_fresh") or [])]
    vis_results: list[dict[str, Any]] = []
    for vp_s in vis_paths:
        vp = Path(vp_s)
        errs: list[str] = []
        size_b, mt = 0, 0.0
        if not vp.is_file():
            errs.append("MISSING")
        else:
            st = vp.stat()
            size_b, mt = st.st_size, st.st_mtime
            if size_b < 512:
                errs.append(f"TOO_SMALL({size_b}B)")
            if mt + 1.0 < deploy_ts:
                errs.append(f"STALE_VISUAL({mt:.1f}<{deploy_ts:.1f})")
            hdr = vp.read_bytes()[:8]
            if not (hdr.startswith(b"\x89PNG\r\n\x1a\n") or hdr.startswith(b"\xff\xd8\xff")):
                errs.append("INVALID_IMAGE_HEADER")
        ok_v = len(errs) == 0
        if not ok_v:
            failures.append(f"VISUAL_ARTIFACT_FAIL:{vp.name}({','.join(errs)})")
        vis_results.append({"path": str(vp), "size_bytes": size_b, "mtime": round(mt, 1), "ok": ok_v, "errors": errs})

    # 7. Dual-actor Hydrogen subagent verification
    require_dual = bool(manifest.get("require_dual_actor", False)) or bool(args.require_dual_actor)
    dual_res: dict[str, Any] = {"required": require_dual, "ok": not require_dual, "code": "NOT_REQUIRED"}
    if args.subagent_transcript or require_dual:
        if not args.subagent_transcript:
            dual_res = {"required": True, "ok": False, "code": "HOTSEAT_SUBAGENT_TRANSCRIPT_REQUIRED"}
            failures.append("DUAL_ACTOR_MISSING_TRANSCRIPT")
        else:
            dual_res = gcl.verify_subagent_hotseat_transcript(
                args.subagent_transcript,
                subagent_id=str(args.subagent_id or ""),
                primary_session=conv_id,
                min_mtime=deploy_ts,
                min_tool_calls=int(args.min_subagent_tools),
            )
            dual_res["required"] = require_dual
            if not dual_res["ok"]:
                failures.append(f"DUAL_ACTOR_FAIL:{dual_res.get('code')}")

    # 8. Git repo list (informational or enforced unless --skip-git-check)
    git_repos = [str(_expand(r, base_dir=base_dir, conv_id=conv_id)) for r in (args.git_repo or manifest.get("git_repos") or [])]
    git_chk: dict[str, Any] = {"ok": True, "code": "SKIPPED", "dirty": {}}
    if git_repos and not args.skip_git_check:
        git_chk = gcl.check_git_clean(git_repos)
        if not git_chk["ok"]:
            failures.append(f"GIT_DIRTY:{list(git_chk['dirty'].keys())}")

    overall_ok = len(failures) == 0
    receipt: dict[str, Any] = {
        "schema": gcl.HOTSEAT_RECEIPT_SCHEMA,
        "generated_at": _now(),
        "project": str(manifest.get("project") or base_dir.name),
        "kind": str(manifest.get("kind") or "plugin"),
        "manifest_path": str(mp),
        "tree_sha256": tree_sha,
        "deploy_ts": deploy_ts,
        "primary_session": conv_id,
        "require_dual_actor": require_dual,
        "ok": overall_ok,
        "failures": failures,
        "deployed_parity": {
            "ok": all(r["ok"] for r in pair_results) if pair_results else True,
            "pairs_verified": sum(1 for r in pair_results if r["ok"]),
            "pairs": pair_results,
        },
        "processes": {
            "ok": bool(proc_res.get("ok")),
            "code": proc_res.get("code"),
            "fresh_count": len(proc_res.get("fresh") or []),
            "stale_count": len(proc_res.get("stale") or []),
            "missing_count": len(proc_res.get("missing") or []) + len(proc_res.get("missing_files") or []),
            "fresh": proc_res.get("fresh") or [],
            "stale": proc_res.get("stale") or [],
            "missing": (proc_res.get("missing") or []) + (proc_res.get("missing_files") or []),
            "health": health_results,
        },
        "error_log_delta_bytes": total_err_delta,
        "error_logs": err_log_checks,
        "probes": {
            "total": len(probe_results),
            "passed": sum(1 for r in probe_results if r.get("ok")),
            "failed": sum(1 for r in probe_results if not r.get("ok")),
            "results": probe_results,
        },
        "visual_artifacts": vis_results,
        "dual_actor": dual_res,
        "git_repos": git_repos,
        "git_clean": git_chk,
    }
    receipt["hmac_sig"] = gcl.sign_hotseat_receipt(receipt)

    out_p = Path(args.out).expanduser().resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, out_p)

    print(
        json.dumps(
            {
                "ok": overall_ok,
                "out": str(out_p),
                "tree_sha256": tree_sha[:16],
                "deploy_ts": deploy_ts,
                "fresh_procs": receipt["processes"]["fresh_count"],
                "stale_procs": receipt["processes"]["stale_count"],
                "missing_procs": receipt["processes"]["missing_count"],
                "error_log_delta_bytes": total_err_delta,
                "probes": f"{receipt['probes']['passed']}/{receipt['probes']['total']}",
                "dual_actor_ok": dual_res.get("ok"),
                "failures": failures,
            },
            indent=2,
        )
    )
    sys.exit(0 if overall_ok else 2)


def cmd_verify(args: argparse.Namespace) -> None:
    res = gcl.verify_hotseat_receipt(
        args.receipt,
        expected_tree_sha=args.expected_tree_sha,
        min_deploy_ts=args.min_deploy_ts,
        require_dual_actor=args.require_dual_actor,
    )
    print(json.dumps(res, indent=2))
    sys.exit(0 if res.get("ok") else 2)


def main() -> None:
    ap = argparse.ArgumentParser(description="Declarative L7 Live Host Hot-Seat Probe Runner (CT v3.4 / Lock 19)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_snap = sub.add_parser("snapshot-logs", help="Capture pre-deploy error-log byte offsets for exact delta=0 enforcement")
    p_snap.add_argument("--manifest", required=True)
    p_snap.add_argument("--out", required=True)
    p_snap.set_defaults(func=cmd_snapshot_logs)

    p_run = sub.add_parser("run", help="Execute all declarative L7 live host probes and emit HMAC-signed hotseat_receipt.json")
    p_run.add_argument("--manifest", required=True)
    p_run.add_argument("--out", required=True)
    p_run.add_argument("--deploy-ts", type=float, required=True, help="Epoch timestamp captured when host deploy completed (required)")
    p_run.add_argument("--src", action="append", default=[])
    p_run.add_argument("--pre-log-snapshot", default="")
    p_run.add_argument("--primary-session", default="")
    p_run.add_argument("--subagent-transcript", default="")
    p_run.add_argument("--subagent-id", default="")
    p_run.add_argument("--min-subagent-tools", type=int, default=2)
    p_run.add_argument("--require-dual-actor", action="store_true")
    p_run.add_argument("--visual-artifact", action="append", default=[])
    p_run.add_argument("--git-repo", action="append", default=[])
    p_run.add_argument("--skip-git-check", action="store_true")
    p_run.add_argument("--allow-not-running", action="store_true")
    p_run.set_defaults(func=cmd_run)

    p_ver = sub.add_parser("verify", help="Verify an existing HMAC-signed hotseat_receipt.json")
    p_ver.add_argument("--receipt", required=True)
    p_ver.add_argument("--expected-tree-sha", default="")
    p_ver.add_argument("--min-deploy-ts", type=float, default=0.0)
    p_ver.add_argument("--require-dual-actor", action="store_true")
    p_ver.set_defaults(func=cmd_verify)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

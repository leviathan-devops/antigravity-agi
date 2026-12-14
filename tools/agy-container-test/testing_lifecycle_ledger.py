#!/usr/bin/env python3
"""testing_lifecycle_ledger.py — Monotonic Tree-SHA Signed Release-Gate & Goal-Closure FSM (v3.1).

Mechanically enforces the Tamper-Proof Closed-Loop Testing Lifecycle across:
  PHASE_A_ANTI_REGRESSION      -> Track A replay + full-repo test census + prior passing suites
  PHASE_B_DEFECT_CONTAINER     -> Targeted bwrap defect-verification cards + Lock 4/5 fault proxy
                                  (mechanically enforces cards_passed == cards_total > 0 & optional state-file verify)
  PHASE_C1_PERSISTENT_HYDROGEN -> Persistent external Hydrogen auditor (supports transcript forensics)
  PHASE_C2_FRESH_HYDROGEN      -> Brand-new zero-context Hydrogen final sign-off (distinct auditor_id)
  PHASE_Z_DEPLOY_UNLOCKED      -> All 4 stamps match current tree_sha256, valid cf2: HMAC + hash-chain, 0 open defects
  PHASE_Z2_LIVE_VERIFIED       -> Post-deploy live-host artifact, parity, & freshness verified -> GOAL_CLOSURE_VERIFIED

Security invariants (v3.1 / RT-01..RT-14):
  - Every ledger save is sealed with cf2: HMAC-SHA256 + hash-chained history (`prev_hash`/`event_hash`)
    and mirrored to `~/.gemini/config/state/goal_closure.sqlite`.
  - Any direct edit or history/defect truncation fails closed (`LEDGER_TAMPERED`, exit 2).
  - Any 1-byte source edit changes tree_sha256 -> invalidates all downstream stamps & resets to PHASE_A.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goal_closure_ledger as gcl  # noqa: E402

SCHEMA = "agy.testing-lifecycle-ledger.v3.1"
compute_tree_sha256 = gcl.compute_tree_sha256


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fail(code: str, detail: str, extra: dict[str, Any] | None = None) -> None:
    out = {"ok": False, "code": code, "detail": detail}
    if extra:
        out.update(extra)
    print(json.dumps(out, indent=2))
    sys.exit(2)


def _ok(payload: dict[str, Any]) -> None:
    payload["ok"] = True
    print(json.dumps(payload, indent=2))


def _load_ledger(
    path: Path,
    project: str = "",
    src_dirs: list[str] | None = None,
    max_rounds: int = 5,
    *,
    key_path: Path | None = None,
    require_valid_sig: bool = True,
) -> dict[str, Any]:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        # Verify cf2: HMAC + hash-chain on v3.1 signed ledgers (refuse tampering fail-closed!)
        if require_valid_sig and (data.get("hmac_sig") or str(data.get("schema", "")).endswith(".v3.1")):
            sig_ok, sig_code = gcl.verify_ledger_signature(data, key_path=key_path)
            if not sig_ok:
                _fail("LEDGER_TAMPERED", f"Ledger cryptographic verification failed ({sig_code}): {path}", {"reason": sig_code})
    else:
        data = {
            "schema": SCHEMA,
            "project": project or path.stem,
            "src_dirs": [str(Path(d).resolve()) for d in (src_dirs or [])],
            "current_tree_sha256": "",
            "round": 1,
            "max_rounds": max_rounds,
            "phase": "PHASE_A_ANTI_REGRESSION",
            "defects": [],
            "stamps": {},
            "history": [],
        }
    data["schema"] = SCHEMA
    if project:
        data["project"] = project
    if src_dirs:
        data["src_dirs"] = [str(Path(d).resolve()) for d in src_dirs]
    return data


def _save_ledger(
    path: Path,
    data: dict[str, Any],
    *,
    key_path: Path | None = None,
    db_path: Path | None = None,
    session_id: str = "",
) -> None:
    gcl.save_signed_json_and_mirror(
        path,
        data,
        schema=SCHEMA,
        key_path=key_path,
        db_path=db_path,
        session_id=session_id,
    )


def _sync_tree_sha(data: dict[str, Any], live_sha: str) -> bool:
    prev = str(data.get("current_tree_sha256") or "")
    if prev == live_sha:
        return False
    if prev:
        gcl.append_chained_history(
            data,
            {
                "event": "RESET_ON_CODE_CHANGE",
                "prev_sha": prev[:16],
                "new_sha": live_sha[:16],
                "prev_phase": data.get("phase"),
            },
        )
        for d in data.get("defects", []):
            if d.get("status") == "OPEN":
                d["fixed_in_sha"] = live_sha[:16]
        if data.get("phase") != "PHASE_A_ANTI_REGRESSION" or data.get("stamps"):
            data["round"] = int(data.get("round") or 1) + 1
    data["current_tree_sha256"] = live_sha
    data["phase"] = "PHASE_A_ANTI_REGRESSION"
    data["stamps"] = {}
    return True


def _open_defects(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [d for d in data.get("defects", []) if d.get("status") != "CLOSED"]


def cmd_status(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    reset = _sync_tree_sha(data, live_sha)
    if args.write or not ledger_path.exists() or reset:
        _save_ledger(ledger_path, data)
    _ok(
        {
            "project": data["project"],
            "round": data["round"],
            "phase": data["phase"],
            "tree_sha256": live_sha,
            "reset_triggered": reset,
            "open_defects_count": len(_open_defects(data)),
            "total_defects_count": len(data.get("defects", [])),
            "stamps_present": sorted(data.get("stamps", {}).keys()),
            "signed": str(data.get("hmac_sig") or "").startswith("cf2:"),
        }
    )


def cmd_record_defects(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    _sync_tree_sha(data, live_sha)

    raw_arg = str(args.defects_json or "")
    raw = Path(raw_arg).read_text(encoding="utf-8") if (not raw_arg.lstrip().startswith(("[", "{")) and len(raw_arg) < 240 and Path(raw_arg).exists()) else raw_arg
    items = json.loads(raw)
    if not isinstance(items, list) or not items:
        _fail("INVALID_DEFECTS_PAYLOAD", "defects_json must be a non-empty JSON list of defect objects")

    existing = {d["id"]: d for d in data.get("defects", [])}
    added = []
    for item in items:
        did = str(item.get("id") or "").strip()
        if not did:
            _fail("INVALID_DEFECT_ID", f"Defect missing id: {item}")
        if did in existing:
            existing[did]["status"] = "OPEN"
            existing[did]["summary"] = str(item.get("summary") or existing[did].get("summary") or "")
            existing[did]["severity"] = str(item.get("severity") or existing[did].get("severity") or "HIGH")
        else:
            rec = {
                "id": did,
                "severity": str(item.get("severity") or "HIGH"),
                "summary": str(item.get("summary") or ""),
                "found_in_round": int(data.get("round") or 1),
                "found_by": args.auditor,
                "found_in_sha": live_sha[:16],
                "status": "OPEN",
                "fixed_in_sha": "",
                "verified_container": "",
                "closed_by_auditor": "",
            }
            data["defects"].append(rec)
            existing[did] = rec
        added.append(did)

    data["stamps"] = {}
    data["phase"] = "PHASE_A_ANTI_REGRESSION"
    gcl.append_chained_history(
        data,
        {
            "event": "DEFECTS_RECORDED_RESET_TO_PHASE_A",
            "auditor": args.auditor,
            "tree_sha256": live_sha[:16],
            "defects": added,
        },
    )
    _save_ledger(ledger_path, data)
    _ok({"phase": data["phase"], "recorded": added, "open_defects_count": len(_open_defects(data))})


def cmd_stamp_phase_a(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    _sync_tree_sha(data, live_sha)

    if not args.track_a_ok:
        _fail("PHASE_A_TRACK_A_REQUIRED", "Track A verbatim incident replay must pass before stamping Phase A")
    if not args.unit_ok:
        _fail("PHASE_A_UNIT_REQUIRED", "Unit regression suite must pass before stamping Phase A")
    if args.leaked_pids != 0:
        _fail("PHASE_A_LEAKED_PIDS", f"Refusing Phase A stamp with leaked_pids={args.leaked_pids}")

    # Lock 8: Optional mechanical full-repo test census verification
    census_rec: dict[str, Any] | None = None
    if getattr(args, "census_repo", None):
        census_rec = gcl.run_full_repo_test_census(args.census_repo)
        if not census_rec["ok"]:
            _fail("PHASE_A_CENSUS_FAIL", f"Full-repo test census failed: {census_rec.get('failed_suites')}", {"census": census_rec})

    # Lock 6: Optional CLI reachability verification
    reach_rec: dict[str, Any] | None = None
    if getattr(args, "reachability_cli", ""):
        op_only = {x.strip() for x in (args.operator_cli_only or "").split(",") if x.strip()}
        reach_rec = gcl.audit_cli_reachability(args.reachability_cli, src_dirs, operator_cli_only=op_only)
        if not reach_rec["ok"]:
            _fail("DEAD_CLI_ORPHAN", f"Unwired CLI subcommands detected: {reach_rec.get('orphans')}", {"reachability": reach_rec})

    suites = json.loads(args.suites_json)
    if not isinstance(suites, list) or not suites:
        _fail("PHASE_A_SUITES_REQUIRED", "At least one verified anti-regression container suite is required")
    for s in suites:
        if not s.get("passed") or not s.get("sqlite_health_ok") or not s.get("host_invariance_ok"):
            _fail("PHASE_A_SUITE_UNHEALTHY", f"Anti-regression suite failed health/invariance gate: {s}")

    data["stamps"]["phase_a_regression"] = {
        "tree_sha256": live_sha,
        "at": _now(),
        "track_a_ok": True,
        "unit_ok": True,
        "leaked_pids": 0,
        "suites": suites,
        "census_sha256": (census_rec or {}).get("census_sha256", ""),
        "reachability_ok": (reach_rec or {}).get("ok", True),
    }
    data["phase"] = "PHASE_B_DEFECT_CONTAINER"
    gcl.append_chained_history(data, {"event": "STAMP_PHASE_A", "tree_sha256": live_sha[:16], "suites": len(suites)})
    _save_ledger(ledger_path, data)
    _ok({"phase": data["phase"], "tree_sha256": live_sha, "suites_verified": len(suites)})


def cmd_stamp_phase_b(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    _sync_tree_sha(data, live_sha)

    pa = data.get("stamps", {}).get("phase_a_regression") or {}
    if pa.get("tree_sha256") != live_sha:
        _fail("PHASE_ORDER_VIOLATION", "Phase A anti-regression stamp missing or stale for current tree_sha256")

    cards_passed = int(args.cards_passed)
    cards_total = int(args.cards_total)
    sqlite_ok = bool(args.sqlite_health_ok)
    host_ok = bool(args.host_invariance_ok)

    # Lock 9: Direct runner state-file verification (eliminates honor-system card counts & PARTIAL_PASS!)
    state_file = getattr(args, "state_file", "") or ""
    if state_file:
        sp = Path(state_file)
        if not sp.is_file():
            _fail("PHASE_B_STATE_FILE_MISSING", f"Runner state file missing: {sp}")
        st = json.loads(sp.read_text(encoding="utf-8"))
        if st.get("status") != "PASS":
            _fail("PHASE_B_STATE_NOT_PASS", f"Runner state status={st.get('status')!r} (expected 'PASS', PARTIAL_PASS forbidden)")
        results = st.get("results") or []
        deck_total = int(st.get("deck_cards_total") or len(results))
        actual_passed = sum(1 for r in results if r.get("status") == "PASS")
        if actual_passed != deck_total or deck_total <= 0:
            _fail("PHASE_B_INCOMPLETE_CARDS", f"Runner passed {actual_passed}/{deck_total} cards (100% required)")
        cards_passed = actual_passed
        cards_total = deck_total
        sqlite_ok = bool(st.get("sqlite_health_ok"))
        host_ok = bool(st.get("host_invariance_ok"))
        if not bool(st.get("coverage_ok", True)):
            _fail("PHASE_B_COVERAGE_FAIL", f"Coverage failed in {sp}: {st.get('coverage_deficits')}")
        ca = st.get("consumer_artifacts")
        if isinstance(ca, dict) and not bool(ca.get("ok", True)):
            _fail("PHASE_B_CONSUMER_ARTIFACT_SLOP", f"Lock 15 consumer artifact lint failed in {sp}: {ca.get('failures')}")
        hi = st.get("hook_injection_lint")
        if isinstance(hi, dict) and not bool(hi.get("ok", True)):
            _fail("PHASE_B_HOOK_INJECTION_SLOP", f"Lock 18 hook injection stdout lint failed in {sp}: {hi.get('failures')}")

    # Hard invariant even without --state-file: cards_passed MUST equal cards_total > 0!
    if cards_total <= 0 or cards_passed != cards_total:
        _fail("PHASE_B_INCOMPLETE_CARDS", f"Refusing Phase B stamp: cards_passed={cards_passed} != cards_total={cards_total}")
    if not sqlite_ok or not host_ok or args.leaked_pids != 0:
        _fail("PHASE_B_HEALTH_FAIL", "Phase B requires sqlite_health_ok=True, host_invariance_ok=True, leaked_pids=0")
    if args.plain_receipts and not Path(args.plain_receipts).is_file():
        _fail("PHASE_B_RECEIPTS_MISSING", f"Plain receipts file not found: {args.plain_receipts}")

    verified_ids = [x.strip() for x in (args.verified_defects or "").split(",") if x.strip()]
    for d in data.get("defects", []):
        if d["id"] in verified_ids:
            d["verified_container"] = args.container
            if d.get("status") == "OPEN":
                d["status"] = "FIXED_UNVERIFIED"
                d["fixed_in_sha"] = live_sha[:16]

    data["stamps"]["phase_b_defects"] = {
        "tree_sha256": live_sha,
        "at": _now(),
        "container": args.container,
        "cards_passed": cards_passed,
        "cards_total": cards_total,
        "fault_proxy_verified": bool(args.fault_proxy_verified),
        "sqlite_health_ok": True,
        "host_invariance_ok": True,
        "leaked_pids": 0,
        "plain_receipts": args.plain_receipts or "",
        "state_file": state_file,
        "verified_defects": verified_ids,
    }
    data["phase"] = "PHASE_C1_PERSISTENT_HYDROGEN"
    gcl.append_chained_history(data, {"event": "STAMP_PHASE_B", "tree_sha256": live_sha[:16], "container": args.container, "cards": f"{cards_passed}/{cards_total}"})
    _save_ledger(ledger_path, data)
    _ok({"phase": data["phase"], "tree_sha256": live_sha, "container": args.container, "verified_defects": verified_ids})


def cmd_stamp_phase_c1(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    _sync_tree_sha(data, live_sha)

    for req in ("phase_a_regression", "phase_b_defects"):
        if (data.get("stamps", {}).get(req) or {}).get("tree_sha256") != live_sha:
            _fail("PHASE_ORDER_VIOLATION", f"{req} stamp missing or stale for current tree_sha256")

    # Lock 9: Transcript forensics verification when --transcript is supplied
    tr_proof: dict[str, Any] = {}
    if getattr(args, "transcript", ""):
        tr_proof = gcl.verify_judge_transcript(
            args.transcript,
            expected_auditor_id=args.auditor,
            disallowed_ids={getattr(args, "primary_session", "") or ""},
            min_tool_calls=int(getattr(args, "min_tool_calls", 2)),
        )
        if not tr_proof["ok"]:
            _fail(tr_proof["code"], tr_proof.get("detail", "C1 transcript forensic verification failed"), {"transcript_proof": tr_proof})

    closed_ids = [x.strip() for x in (args.closed or "").split(",") if x.strip()]
    open_ids = [x.strip() for x in (args.open or "").split(",") if x.strip()]

    for d in data.get("defects", []):
        if d["id"] in closed_ids:
            d["status"] = "CLOSED"
            d["closed_by_auditor"] = args.auditor
        elif d["id"] in open_ids:
            d["status"] = "OPEN"

    remaining_open = [d["id"] for d in _open_defects(data)]
    if args.verdict != "READY" or remaining_open or open_ids:
        data["stamps"] = {}
        data["phase"] = "PHASE_A_ANTI_REGRESSION"
        data["round"] = int(data.get("round") or 1) + 1
        gcl.append_chained_history(
            data,
            {
                "event": "PHASE_C1_NOT_READY_RESET_TO_A",
                "auditor": args.auditor,
                "tree_sha256": live_sha[:16],
                "remaining_open": sorted(set(remaining_open + open_ids)),
                "summary": args.summary,
            },
        )
        _save_ledger(ledger_path, data)
        if data["round"] > int(data.get("max_rounds") or 5):
            _fail(
                "MAX_ROUNDS_CIRCUIT_BREAKER",
                f"Exceeded max_rounds={data['max_rounds']} — escalate to operator",
                {"remaining_open": sorted(set(remaining_open + open_ids))},
            )
        _fail(
            "PHASE_C1_NOT_READY_RESET_TO_A",
            "Persistent Hydrogen returned NOT_READY or open defects remain — FSM reset to PHASE_A",
            {"remaining_open": sorted(set(remaining_open + open_ids)), "next_round": data["round"]},
        )

    data["stamps"]["phase_c1_persistent_hydrogen"] = {
        "tree_sha256": live_sha,
        "at": _now(),
        "auditor_id": args.auditor,
        "verdict": "READY",
        "closed_ids": closed_ids,
        "open_ids": [],
        "summary": args.summary,
        "transcript_sha256": tr_proof.get("transcript_sha256", ""),
        "tool_calls": tr_proof.get("tool_calls", 0),
    }
    data["phase"] = "PHASE_C2_FRESH_HYDROGEN"
    gcl.append_chained_history(data, {"event": "STAMP_PHASE_C1_READY", "auditor": args.auditor, "tree_sha256": live_sha[:16]})
    _save_ledger(ledger_path, data)
    _ok({"phase": data["phase"], "tree_sha256": live_sha, "auditor_id": args.auditor, "closed_count": len(closed_ids)})


def cmd_stamp_phase_c2(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    _sync_tree_sha(data, live_sha)

    c1 = data.get("stamps", {}).get("phase_c1_persistent_hydrogen") or {}
    if c1.get("tree_sha256") != live_sha or c1.get("verdict") != "READY":
        _fail("PHASE_ORDER_VIOLATION", "Phase C1 persistent Hydrogen READY stamp missing or stale for current tree_sha256")
    if args.auditor == c1.get("auditor_id"):
        _fail("PHASE_C2_MUST_BE_FRESH_AUDITOR", f"C2 auditor ({args.auditor}) MUST differ from C1 auditor ({c1.get('auditor_id')})")

    tr_proof: dict[str, Any] = {}
    if getattr(args, "transcript", ""):
        tr_proof = gcl.verify_judge_transcript(
            args.transcript,
            expected_auditor_id=args.auditor,
            disallowed_ids={str(c1.get("auditor_id") or ""), getattr(args, "primary_session", "") or ""},
            min_tool_calls=int(getattr(args, "min_tool_calls", 2)),
        )
        if not tr_proof["ok"]:
            _fail(tr_proof["code"], tr_proof.get("detail", "C2 transcript forensic verification failed"), {"transcript_proof": tr_proof})

    if args.verdict != "READY" or not args.scope_ok or not args.anti_theater_ok:
        data["stamps"] = {}
        data["phase"] = "PHASE_A_ANTI_REGRESSION"
        data["round"] = int(data.get("round") or 1) + 1
        gcl.append_chained_history(
            data,
            {
                "event": "PHASE_C2_NOT_READY_RESET_TO_A",
                "auditor": args.auditor,
                "tree_sha256": live_sha[:16],
                "summary": args.summary,
            },
        )
        _save_ledger(ledger_path, data)
        _fail("PHASE_C2_NOT_READY_RESET_TO_A", "Fresh Hydrogen final sign-off rejected build — FSM reset to PHASE_A")

    data["stamps"]["phase_c2_fresh_hydrogen"] = {
        "tree_sha256": live_sha,
        "at": _now(),
        "auditor_id": args.auditor,
        "verdict": "READY",
        "scope_ok": True,
        "anti_theater_ok": True,
        "summary": args.summary,
        "transcript_sha256": tr_proof.get("transcript_sha256", ""),
        "tool_calls": tr_proof.get("tool_calls", 0),
    }
    data["phase"] = "PHASE_Z_DEPLOY_UNLOCKED"
    gcl.append_chained_history(data, {"event": "STAMP_PHASE_C2_READY", "auditor": args.auditor, "tree_sha256": live_sha[:16]})
    _save_ledger(ledger_path, data)
    _ok({"phase": data["phase"], "tree_sha256": live_sha, "auditor_id": args.auditor})


def cmd_stamp_phase_z2(args: argparse.Namespace) -> None:
    """Lock 10 + Lock 19 (v3.4): Post-deploy live-host artifact, parity, freshness & signed hotseat-receipt stamp -> PHASE_Z2_LIVE_VERIFIED."""
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    _sync_tree_sha(data, live_sha)

    if data.get("phase") not in ("PHASE_Z_DEPLOY_UNLOCKED", "PHASE_Z2_LIVE_VERIFIED"):
        _fail("PHASE_ORDER_VIOLATION", f"Cannot stamp Phase Z2 from phase={data.get('phase')}; must unlock PHASE_Z_DEPLOY_UNLOCKED first")

    # Lock 19: Signed hotseat_receipt.json from hotseat_probe_runner.py is MANDATORY + deploy_ts >= ledger_z1_ts!
    hs_path = str(getattr(args, "hotseat_receipt", "") or "").strip()
    if not hs_path:
        _fail(
            "PHASE_Z2_HOTSEAT_RECEIPT_MISSING",
            "Lock 19 requires --hotseat-receipt <hotseat_receipt.json> emitted by hotseat_probe_runner.py",
        )
    c2_at_str = str(((data.get("stamps") or {}).get("phase_c2_fresh_hydrogen") or {}).get("at") or "")
    ledger_z1_ts = 0.0
    if c2_at_str:
        try:
            ledger_z1_ts = datetime.fromisoformat(c2_at_str.replace("Z", "+00:00")).timestamp()
        except Exception:
            ledger_z1_ts = 0.0
    req_deploy_ts = float(getattr(args, "deploy_ts", 0.0) or 0.0)
    if req_deploy_ts > 0.0 and ledger_z1_ts > 0.0 and req_deploy_ts + 2.0 < ledger_z1_ts:
        _fail(
            "PHASE_Z2_DEPLOY_TS_PREDATES_Z1",
            f"--deploy-ts ({req_deploy_ts:.1f}) predates PHASE_Z unlock timestamp ({ledger_z1_ts:.1f}); backdating forbidden",
        )
    min_required_deploy_ts = max(req_deploy_ts, ledger_z1_ts - 2.0 if ledger_z1_ts > 0.0 else 0.0)
    hs_proof = gcl.verify_hotseat_receipt(
        hs_path,
        expected_tree_sha=live_sha,
        min_deploy_ts=min_required_deploy_ts,
        require_dual_actor=bool(getattr(args, "require_dual_actor", False)),
    )
    if not hs_proof["ok"]:
        _fail(hs_proof["code"], hs_proof.get("detail", "Hotseat receipt verification failed"), {"hotseat": hs_proof})
    eff_deploy_ts = max(req_deploy_ts, float(hs_proof.get("deploy_ts") or 0.0))
    if ledger_z1_ts > 0.0 and eff_deploy_ts + 2.0 < ledger_z1_ts:
        _fail(
            "PHASE_Z2_DEPLOY_TS_PREDATES_Z1",
            f"Effective deploy_ts ({eff_deploy_ts:.1f}) predates PHASE_Z unlock ({ledger_z1_ts:.1f})",
        )

    # Verify live deployed directory matches src files (either via --deployed-src OR verified inside signed hotseat receipt)
    deployed_sha = live_sha
    if args.deployed_src:
        if len(args.deployed_src) != len(src_dirs):
            _fail("PHASE_Z2_DEPLOY_DRIFT", f"--deployed-src count ({len(args.deployed_src)}) != --src count ({len(src_dirs)})")
        mismatches: list[str] = []
        h_dep = gcl.hashlib.sha256()
        for s_dir, d_dir in zip(src_dirs, args.deployed_src):
            s_map = gcl.snapshot_dir_sha256_map(s_dir)
            d_map = gcl.snapshot_dir_sha256_map(d_dir)
            for rel, s_h in sorted(s_map.items()):
                if d_map.get(rel) != s_h:
                    mismatches.append(f"{Path(d_dir).name}/{rel}")
                h_dep.update(f"{rel}:{d_map.get(rel, 'MISSING')}\n".encode("utf-8"))
        if mismatches:
            _fail("PHASE_Z2_DEPLOY_DRIFT", f"Live deployed files drift from repo src: {mismatches[:10]}")
        deployed_sha = live_sha
    elif int(hs_proof.get("deployed_pairs_verified") or 0) < 1:
        _fail(
            "PHASE_Z2_DEPLOYED_SRC_REQUIRED",
            "Lock 19 requires --deployed-src <live-dir> (or >=1 deployed_pairs verified in --hotseat-receipt)",
        )

    # Verify required live artifacts exist, are non-empty, AND have mtime >= eff_deploy_ts (no stale pre-deploy reuse!)
    missing_artifacts: list[str] = []
    stale_artifacts: list[str] = []
    for p_raw in (args.live_artifact or []):
        p = Path(p_raw).expanduser()
        if not p.exists() or (p.is_file() and p.stat().st_size == 0):
            missing_artifacts.append(p_raw)
        elif eff_deploy_ts > 0.0 and p.stat().st_mtime + 1.0 < eff_deploy_ts:
            stale_artifacts.append(f"{p_raw} (mtime={p.stat().st_mtime:.1f} < deploy_ts={eff_deploy_ts:.1f})")
    if missing_artifacts:
        _fail("PHASE_Z2_LIVE_ARTIFACT_MISSING", f"Required live host artifacts missing or empty: {missing_artifacts}")
    if stale_artifacts:
        _fail("PHASE_Z2_STALE_ARTIFACT", f"Live artifacts predate deploy_ts (re-generate post-deploy): {stale_artifacts}")

    # Verify clean git status on specified repos (or repos declared in hotseat receipt)
    git_repos = list(args.git_repo or []) or list(hs_proof.get("git_repos") or [])
    if git_repos:
        git_chk = gcl.check_git_clean(git_repos)
        if not git_chk["ok"]:
            _fail(git_chk["code"], f"Uncommitted debris in repos: {git_chk['dirty']}", {"git": git_chk})

    # Stale-process freshness check (Lock 19: require_running=True prevents 0-match false greens!)
    proc_chk: dict[str, Any] = {
        "ok": True,
        "code": "RECEIPT_VERIFIED" if int(hs_proof.get("fresh_procs_count") or 0) > 0 else "NON_DAEMON_EXPLICIT",
        "stale": [],
        "fresh": [],
        "missing": [],
    }
    if args.proc_entrypoint:
        proc_chk = gcl.check_stale_processes(args.proc_entrypoint, require_running=not bool(getattr(args, "allow_non_daemon", False)))
        if not proc_chk["ok"]:
            _fail(
                proc_chk["code"],
                f"Process freshness check failed (stale={proc_chk.get('stale')}, missing={proc_chk.get('missing')})",
                {"procs": proc_chk},
            )
    elif int(hs_proof.get("fresh_procs_count") or 0) == 0 and not bool(getattr(args, "allow_non_daemon", False)):
        _fail(
            "PHASE_Z2_PROCESS_FRESHNESS_REQUIRED",
            "Lock 19 requires >=1 fresh running daemon verified via --proc-entrypoint or --hotseat-receipt (or pass --allow-non-daemon for pure hook/library builds)",
        )

    fresh_count = len(proc_chk.get("fresh") or []) or int(hs_proof.get("fresh_procs_count") or 0)
    data["stamps"]["phase_z2_live_verified"] = {
        "tree_sha256": live_sha,
        "deployed_sha256": deployed_sha,
        "at": _now(),
        "deploy_ts": eff_deploy_ts,
        "hotseat_receipt_sha256": hs_proof.get("receipt_sha256", ""),
        "dual_actor_verified": bool(hs_proof.get("dual_actor_verified", False)),
        "probes_passed": int(hs_proof.get("probes_passed") or 0),
        "error_log_delta_bytes": int(hs_proof.get("error_log_delta_bytes") or 0),
        "live_artifacts_verified": list(args.live_artifact or []),
        "stale_procs_status": proc_chk.get("code"),
        "fresh_procs_count": fresh_count,
        "stale_procs_count": len(proc_chk.get("stale") or []),
        "missing_procs_count": len(proc_chk.get("missing") or []),
        "summary": args.summary,
    }
    data["phase"] = "PHASE_Z2_LIVE_VERIFIED"
    gcl.append_chained_history(
        data,
        {
            "event": "STAMP_PHASE_Z2_LIVE_VERIFIED",
            "tree_sha256": live_sha[:16],
            "deployed_sha256": deployed_sha[:16],
            "hotseat_receipt_sha256": hs_proof.get("receipt_sha256", ""),
        },
    )
    _save_ledger(ledger_path, data)
    _ok(
        {
            "code": "GOAL_CLOSURE_VERIFIED",
            "phase": data["phase"],
            "tree_sha256": live_sha,
            "deployed_sha256": deployed_sha,
            "hotseat_receipt_sha256": hs_proof.get("receipt_sha256", ""),
            "fresh_procs_count": fresh_count,
            "dual_actor_verified": bool(hs_proof.get("dual_actor_verified", False)),
        }
    )


def cmd_stamp_theatricality_gate(args: argparse.Namespace) -> None:
    """Lock 20: Stamp signed reject-only theatricality_gate.py receipt bound to live tree_sha256."""
    ledger_path = Path(args.ledger)
    data = _load_ledger(ledger_path, project=args.project or "", src_dirs=args.src or None)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)
    _sync_tree_sha(data, live_sha)

    proof = gcl.verify_theatricality_receipt(
        args.receipt,
        expected_tree_sha=live_sha,
        require_key2=not bool(getattr(args, "allow_key1_only", False)),
    )
    if not proof["ok"]:
        _fail(proof["code"], str(proof.get("detail") or proof.get("rules") or "Theatricality gate rejected"), {"theatricality": proof})

    data["require_theatricality_gate"] = True
    data["stamps"]["lock20_theatricality_gate"] = {
        "tree_sha256": live_sha,
        "at": _now(),
        "verdict": "ZERO_REJECTIONS_DETECTED",
        "receipt_sha256": proof["receipt_sha256"],
        "graphify_nodes": proof["graphify_nodes"],
        "key2_status": proof["key2_status"],
        "rejection_count": 0,
        "summary": str(getattr(args, "summary", "") or ""),
    }
    gcl.append_chained_history(
        data,
        {
            "event": "STAMP_LOCK20_THEATRICALITY_GATE",
            "tree_sha256": live_sha[:16],
            "receipt_sha256": proof["receipt_sha256"],
            "graphify_nodes": proof["graphify_nodes"],
        },
    )
    _save_ledger(ledger_path, data)
    _ok(
        {
            "code": "LOCK20_THEATRICALITY_STAMPED",
            "verdict": "ZERO_REJECTIONS_DETECTED",
            "tree_sha256": live_sha,
            "receipt_sha256": proof["receipt_sha256"],
            "graphify_nodes": proof["graphify_nodes"],
        }
    )


def _collect_release_gate_reasons(
    data: dict[str, Any],
    live_sha: str,
    *,
    require_z2: bool = False,
    require_theatricality: bool = False,
) -> list[str]:
    reasons: list[str] = []
    if data.get("current_tree_sha256") != live_sha:
        reasons.append(f"TREE_SHA_DRIFT(ledger={str(data.get('current_tree_sha256'))[:12]} != live={live_sha[:12]})")
    open_defs = [d["id"] for d in _open_defects(data)]
    if open_defs:
        reasons.append(f"OPEN_DEFECTS({','.join(open_defs)})")

    stamps = data.get("stamps") or {}
    req_stamps = ["phase_a_regression", "phase_b_defects", "phase_c1_persistent_hydrogen", "phase_c2_fresh_hydrogen"]
    if require_z2:
        req_stamps.append("phase_z2_live_verified")
    if require_theatricality or bool(data.get("require_theatricality_gate")):
        req_stamps.append("lock20_theatricality_gate")
    for req in req_stamps:
        st = stamps.get(req)
        if not isinstance(st, dict) or st.get("tree_sha256") != live_sha:
            reasons.append(f"MISSING_OR_STALE_STAMP({req})")

    t_st = stamps.get("lock20_theatricality_gate")
    if isinstance(t_st, dict):
        if t_st.get("verdict") != "ZERO_REJECTIONS_DETECTED" or int(t_st.get("rejection_count") or 0) > 0:
            reasons.append("LOCK20_THEATRICALITY_REJECTIONS_PRESENT")

    pb = stamps.get("phase_b_defects") or {}
    if int(pb.get("cards_total") or 0) <= 0 or int(pb.get("cards_passed") or 0) != int(pb.get("cards_total") or 0):
        reasons.append(f"PHASE_B_INCOMPLETE_CARDS({pb.get('cards_passed')}/{pb.get('cards_total')})")

    c1 = stamps.get("phase_c1_persistent_hydrogen") or {}
    c2 = stamps.get("phase_c2_fresh_hydrogen") or {}
    if c1.get("verdict") != "READY":
        reasons.append("C1_NOT_READY")
    if c2.get("verdict") != "READY" or not c2.get("scope_ok") or not c2.get("anti_theater_ok"):
        reasons.append("C2_NOT_READY")
    if c1.get("auditor_id") and c1.get("auditor_id") == c2.get("auditor_id"):
        reasons.append("C1_C2_SAME_AUDITOR")

    valid_phases = ("PHASE_Z2_LIVE_VERIFIED",) if require_z2 else ("PHASE_Z_DEPLOY_UNLOCKED", "PHASE_Z2_LIVE_VERIFIED")
    if data.get("phase") not in valid_phases:
        reasons.append(f"PHASE_NOT_UNLOCKED({data.get('phase')})")
    return reasons


def cmd_verify_release_gate(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    if not ledger_path.is_file():
        _fail("RELEASE_GATE_NO_LEDGER", f"Missing testing lifecycle ledger: {ledger_path}")
    data = _load_ledger(ledger_path)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)

    reasons = _collect_release_gate_reasons(
        data, live_sha, require_z2=False, require_theatricality=bool(getattr(args, "require_theatricality", False))
    )
    if reasons:
        _fail("RELEASE_GATE_BLOCKED", "; ".join(reasons), {"tree_sha256": live_sha, "reasons": reasons})

    stamps = data.get("stamps") or {}
    _ok(
        {
            "code": "RELEASE_GATE_UNLOCKED",
            "project": data.get("project"),
            "tree_sha256": live_sha,
            "round": data.get("round"),
            "c1_auditor": (stamps.get("phase_c1_persistent_hydrogen") or {}).get("auditor_id"),
            "c2_auditor": (stamps.get("phase_c2_fresh_hydrogen") or {}).get("auditor_id"),
            "closed_defects": len(data.get("defects", [])),
            "lock20_theatricality_stamped": isinstance(stamps.get("lock20_theatricality_gate"), dict),
        }
    )


def cmd_verify_goal_closure(args: argparse.Namespace) -> None:
    ledger_path = Path(args.ledger)
    if not ledger_path.is_file():
        _fail("GOAL_CLOSURE_NO_LEDGER", f"Missing goal closure ledger: {ledger_path}")
    data = _load_ledger(ledger_path)
    src_dirs = args.src or data.get("src_dirs") or []
    live_sha = compute_tree_sha256(src_dirs)

    reasons = _collect_release_gate_reasons(
        data, live_sha, require_z2=True, require_theatricality=bool(getattr(args, "require_theatricality", False))
    )
    if reasons:
        _fail("GOAL_CLOSURE_INCOMPLETE", "; ".join(reasons), {"tree_sha256": live_sha, "reasons": reasons})

    stamps = data.get("stamps") or {}
    _ok(
        {
            "code": "GOAL_CLOSURE_VERIFIED",
            "project": data.get("project"),
            "tree_sha256": live_sha,
            "phase": data.get("phase"),
            "deployed_sha256": (stamps.get("phase_z2_live_verified") or {}).get("deployed_sha256"),
        }
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Monotonic Tree-SHA Signed Testing Lifecycle & Goal-Closure FSM (v3.1)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status")
    p_st.add_argument("--ledger", required=True)
    p_st.add_argument("--project", default="")
    p_st.add_argument("--src", action="append", default=[])
    p_st.add_argument("--write", action="store_true")
    p_st.set_defaults(func=cmd_status)

    p_def = sub.add_parser("record-defects")
    p_def.add_argument("--ledger", required=True)
    p_def.add_argument("--project", default="")
    p_def.add_argument("--src", action="append", default=[])
    p_def.add_argument("--auditor", required=True)
    p_def.add_argument("--defects-json", required=True)
    p_def.set_defaults(func=cmd_record_defects)

    p_a = sub.add_parser("stamp-phase-a")
    p_a.add_argument("--ledger", required=True)
    p_a.add_argument("--project", default="")
    p_a.add_argument("--src", action="append", default=[])
    p_a.add_argument("--track-a-ok", action="store_true")
    p_a.add_argument("--unit-ok", action="store_true")
    p_a.add_argument("--leaked-pids", type=int, default=0)
    p_a.add_argument("--suites-json", required=True)
    p_a.add_argument("--census-repo", action="append", default=[])
    p_a.add_argument("--reachability-cli", default="")
    p_a.add_argument("--operator-cli-only", default="")
    p_a.set_defaults(func=cmd_stamp_phase_a)

    p_b = sub.add_parser("stamp-phase-b")
    p_b.add_argument("--ledger", required=True)
    p_b.add_argument("--project", default="")
    p_b.add_argument("--src", action="append", default=[])
    p_b.add_argument("--container", required=True)
    p_b.add_argument("--cards-passed", type=int, required=True)
    p_b.add_argument("--cards-total", type=int, required=True)
    p_b.add_argument("--sqlite-health-ok", action="store_true")
    p_b.add_argument("--host-invariance-ok", action="store_true")
    p_b.add_argument("--fault-proxy-verified", action="store_true")
    p_b.add_argument("--leaked-pids", type=int, default=0)
    p_b.add_argument("--plain-receipts", default="")
    p_b.add_argument("--state-file", default="")
    p_b.add_argument("--verified-defects", default="")
    p_b.set_defaults(func=cmd_stamp_phase_b)

    p_c1 = sub.add_parser("stamp-phase-c1")
    p_c1.add_argument("--ledger", required=True)
    p_c1.add_argument("--project", default="")
    p_c1.add_argument("--src", action="append", default=[])
    p_c1.add_argument("--auditor", required=True)
    p_c1.add_argument("--verdict", required=True, choices=["READY", "NOT_READY"])
    p_c1.add_argument("--closed", default="")
    p_c1.add_argument("--open", default="")
    p_c1.add_argument("--summary", default="")
    p_c1.add_argument("--transcript", default="")
    p_c1.add_argument("--primary-session", default="")
    p_c1.add_argument("--min-tool-calls", type=int, default=2)
    p_c1.set_defaults(func=cmd_stamp_phase_c1)

    p_c2 = sub.add_parser("stamp-phase-c2")
    p_c2.add_argument("--ledger", required=True)
    p_c2.add_argument("--project", default="")
    p_c2.add_argument("--src", action="append", default=[])
    p_c2.add_argument("--auditor", required=True)
    p_c2.add_argument("--verdict", required=True, choices=["READY", "NOT_READY"])
    p_c2.add_argument("--scope-ok", action="store_true")
    p_c2.add_argument("--anti-theater-ok", action="store_true")
    p_c2.add_argument("--summary", default="")
    p_c2.add_argument("--transcript", default="")
    p_c2.add_argument("--primary-session", default="")
    p_c2.add_argument("--min-tool-calls", type=int, default=2)
    p_c2.set_defaults(func=cmd_stamp_phase_c2)

    p_z2 = sub.add_parser("stamp-phase-z2")
    p_z2.add_argument("--ledger", required=True)
    p_z2.add_argument("--project", default="")
    p_z2.add_argument("--src", action="append", default=[])
    p_z2.add_argument("--deployed-src", action="append", default=[])
    p_z2.add_argument("--live-artifact", action="append", default=[])
    p_z2.add_argument("--git-repo", action="append", default=[])
    p_z2.add_argument("--proc-entrypoint", action="append", default=[])
    p_z2.add_argument("--hotseat-receipt", default="", help="Signed hotseat_receipt.json from hotseat_probe_runner.py (REQUIRED by Lock 19)")
    p_z2.add_argument("--deploy-ts", type=float, default=0.0, help="Epoch timestamp of host deploy (enforces artifact mtime >= deploy_ts)")
    p_z2.add_argument("--require-dual-actor", action="store_true", help="Require verified dual-actor Hydrogen subagent in hotseat receipt")
    p_z2.add_argument("--allow-non-daemon", action="store_true", help="Explicitly allow 0 running daemons for pure hook/library builds")
    p_z2.add_argument("--warn-only-stale-procs", action="store_true")
    p_z2.add_argument("--summary", default="")
    p_z2.set_defaults(func=cmd_stamp_phase_z2)

    p_tg = sub.add_parser("stamp-theatricality-gate")
    p_tg.add_argument("--ledger", required=True)
    p_tg.add_argument("--project", default="")
    p_tg.add_argument("--src", action="append", default=[])
    p_tg.add_argument("--receipt", required=True, help="Signed tg1: receipt JSON from theatricality_gate.py")
    p_tg.add_argument("--allow-key1-only", action="store_true")
    p_tg.add_argument("--summary", default="")
    p_tg.set_defaults(func=cmd_stamp_theatricality_gate)

    p_v = sub.add_parser("verify-release-gate")
    p_v.add_argument("--ledger", required=True)
    p_v.add_argument("--src", action="append", default=[])
    p_v.add_argument("--require-theatricality", action="store_true", help="Enforce Lock 20 signed theatricality receipt")
    p_v.set_defaults(func=cmd_verify_release_gate)

    p_vc = sub.add_parser("verify-goal-closure")
    p_vc.add_argument("--ledger", required=True)
    p_vc.add_argument("--src", action="append", default=[])
    p_vc.add_argument("--require-theatricality", action="store_true", help="Enforce Lock 20 signed theatricality receipt")
    p_vc.set_defaults(func=cmd_verify_goal_closure)

    p_ps = sub.add_parser("prune-stale")
    p_ps.add_argument("--session-id", default="")
    p_ps.add_argument("--db-path", default="")
    p_ps.add_argument("--dry-run", action="store_true")
    p_ps.set_defaults(
        func=lambda a: print(
            json.dumps(
                gcl.prune_stale_contracts(
                    db_path=Path(a.db_path) if a.db_path else None,
                    session_id=a.session_id,
                    dry_run=bool(a.dry_run),
                ),
                indent=2,
            )
        )
    )

    p_cg = sub.add_parser("cancel-goal")
    p_cg.add_argument("--contract-id", default="")
    p_cg.add_argument("--session-id", default="")
    p_cg.add_argument("--reason", default="")
    p_cg.add_argument("--db-path", default="")
    p_cg.set_defaults(
        func=lambda a: (
            (lambda res: (print(json.dumps(res, indent=2)), sys.exit(0 if res.get("ok") else 2)))(
                gcl.cancel_goal_contracts(
                    db_path=Path(a.db_path) if a.db_path else None,
                    contract_id=a.contract_id,
                    session_id=a.session_id,
                    reason=a.reason,
                )
            )
        )
    )

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

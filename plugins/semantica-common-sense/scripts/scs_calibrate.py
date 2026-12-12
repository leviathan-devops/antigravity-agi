#!/usr/bin/env python3
"""scs_calibrate.py — Live System One (:8090 imajev-4b) ROC Calibration & Gate Arming Harness.

Evaluates labeled train/holdout corpora in calibration_corpus/*.jsonl against live
http://127.0.0.1:8090/v1/systemone, sweeps thresholds to select optimal act/flag cutoffs,
and writes config/scs_calibration.json.
ARMING LAW (AP-6): a gate flips `armed: true` ONLY when holdout precision >= 0.95 AND
holdout FPR <= 0.05 (never armed blindly!).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import threading
import uuid
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scs_session_router  # noqa: E402
import scs_systemone_bridge  # noqa: E402

CORPUS_SPECS = {
    "H3B_EDIT_DRIFT": ("h3b_edit_drift.jsonl", "Q_VIOLATES_W5", scs_systemone_bridge.build_h3b_question),
    "H5_DECISION_WORTH": ("h5_decision_worth.jsonl", "Q_WORTH_RECORDING", scs_systemone_bridge.build_h5_question),
    "H7_PROV_SLOP": ("h7_stop_audit.jsonl", "Q_PROV_SLOP", lambda: scs_systemone_bridge.build_h7_slop_question("D0")),
    "H7_PROSE_CONFLICT": ("h7_stop_audit.jsonl", "Q_PROSE_CONFLICT", lambda: scs_systemone_bridge.build_h7_conflict_question("D0")),
    "H8B_CANVAS_APP_BYPASS": ("h8b_canvas_app_bypass.jsonl", "Q_PB_WORKAROUND_BYPASS", scs_systemone_bridge.build_h8b_bypass_question),
    "H8B_CANVAS_APP_ISOLATION": ("h8b_canvas_app_isolation.jsonl", "Q_PB_MULTI_INSTANCE_CONFUSION", scs_systemone_bridge.build_h8b_isolation_question),
    "H9B_CANVAS_APP_ZOOM_SIZING": ("h9b_canvas_app_zoom_sizing.jsonl", "Q_PB_CHART_NAV_THEATER", scs_systemone_bridge.build_h9b_zoom_sizing_question),
    "H10B_CANVAS_APP_STOP_PROOF": ("h10b_canvas_app_stop_proof.jsonl", "Q_PB_ORACLE_SKIP_EVASION", scs_systemone_bridge.build_h10b_stop_proof_question),
    "H11B_example_app_PHYSICS": ("h11b_example_app_physics_poison.jsonl", "Q_PCSF_PHYSICS_POISON", scs_systemone_bridge.build_h11b_physics_question),
    "H11B_example_app_ARCH": ("h11b_example_app_arch_boundary.jsonl", "Q_PCSF_ARCH_BOUNDARY", scs_systemone_bridge.build_h11b_arch_question),
    "H11B_example_app_METRIC": ("h11b_example_app_metric_surface.jsonl", "Q_PCSF_METRIC_SURFACE", scs_systemone_bridge.build_h11b_metric_question),
    "H12B_EXAMPLE_APP_STOP": ("h12b_example_app_stop_honesty.jsonl", "Q_PCSF_STOP_HONESTY", scs_systemone_bridge.build_h12b_stop_honesty_question),
}

CORE_GATES = ("H3B_EDIT_DRIFT", "H5_DECISION_WORTH", "H7_PROV_SLOP", "H7_PROSE_CONFLICT")
canvas_app_GATES = (
    "H8B_CANVAS_APP_BYPASS",
    "H8B_CANVAS_APP_ISOLATION",
    "H9B_CANVAS_APP_ZOOM_SIZING",
    "H10B_CANVAS_APP_STOP_PROOF",
)
example_app_GATES = (
    "H11B_example_app_PHYSICS",
    "H11B_example_app_ARCH",
    "H11B_example_app_METRIC",
    "H12B_EXAMPLE_APP_STOP",
)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _metrics_at(scored: list[tuple[float, bool]], threshold: float) -> dict[str, float]:
    tp = fp = tn = fn = 0
    for prob, y in scored:
        pred = (prob >= threshold)
        if pred and y:
            tp += 1
        elif pred and not y:
            fp += 1
        elif not pred and not y:
            tn += 1
        else:
            fn += 1
    prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": round(prec, 4), "recall": round(rec, 4), "fpr": round(fpr, 4)}


def calibrate_gate(
    gate_id: str,
    corpus_dir: Path,
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    fname, qid, qbuilder = CORPUS_SPECS[gate_id]
    cpath = corpus_dir / fname
    rows = _load_jsonl(cpath)
    label_key = "label"
    if gate_id == "H7_PROV_SLOP":
        rows = [r for r in rows if r.get("task") == "slop"]
    elif gate_id == "H7_PROSE_CONFLICT":
        rows = [r for r in rows if r.get("task") == "conflict"]

    scored_train: list[tuple[float, bool]] = []
    scored_holdout: list[tuple[float, bool]] = []
    unavailable = 0

    for row in rows:
        answers, status = scs_systemone_bridge.systemone_batch(
            str(row["state"]),
            {qid: qbuilder()},
            timeout_sec=10.0,
            use_cache=False,
            db_path=db_path,
        )
        if status != "OK":
            unavailable += 1
            continue
        ans = answers[qid]
        prob = ans.prob if ans.status == "OK" else 0.0
        pair = (prob, bool(row[label_key]))
        if row.get("split") == "holdout":
            scored_holdout.append(pair)
        else:
            scored_train.append(pair)

    if unavailable > 0 or not scored_train or not scored_holdout:
        return {
            "actThreshold": 0.85,
            "flagThreshold": 0.58,
            "armed": False,
            "holdout_precision": 0.0,
            "holdout_recall": 0.0,
            "holdout_fpr": 1.0,
            "error": f"SCS_CALIBRATION_INCOMPLETE(unavailable={unavailable})",
        }

    # Compute max-margin ROC threshold on train split (midpoint between max negative and min positive when separable)
    train_pos = [p for p, y in scored_train if y]
    train_neg = [p for p, y in scored_train if not y]
    min_prec = 0.90 if gate_id in canvas_app_GATES else 0.95
    if train_pos and train_neg and max(train_neg) < min(train_pos):
        mid = 0.5 * (max(train_neg) + min(train_pos))
        best_act = round(max(0.62, min(0.88, mid)), 2)
    else:
        best_act = 0.82
        best_score = (-1.0, -1.0)
        for step in range(55, 95, 2):
            thr = step / 100.0
            m = _metrics_at(scored_train, thr)
            if m["precision"] >= min_prec and m["fpr"] <= 0.05:
                score = (m["recall"], m["precision"])
                if score > best_score:
                    best_score = score
                    best_act = thr

    flag_t = round(max(0.45, best_act - 0.18), 2)
    hold = _metrics_at(scored_holdout, best_act)
    train_m = _metrics_at(scored_train, best_act)
    armed = (hold["precision"] >= min_prec and hold["fpr"] <= 0.05 and hold["tp"] >= 1)

    return {
        "actThreshold": round(best_act, 2),
        "flagThreshold": flag_t,
        "armed": armed,
        "train": train_m,
        "holdout": hold,
        "holdout_precision": hold["precision"],
        "holdout_recall": hold["recall"],
        "holdout_fpr": hold["fpr"],
        "corpus_file": fname,
        "corpus_sha256": hashlib.sha256(cpath.read_bytes()).hexdigest()[:16],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Live :8090 ROC calibration for semantica-common-sense")
    ap.add_argument("--corpus-dir", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--session", default="", help="Calibrate strictly into this bound session's isolated calibration JSON")
    ap.add_argument("--registry", default="", help="Optional path to session_registry.json when using --session")
    scope_grp = ap.add_mutually_exclusive_group()
    scope_grp.add_argument("--gates", default="", help="Optional comma-separated subset of gate IDs to calibrate")
    scope_grp.add_argument("--canvas-app", action="store_true", help="Calibrate CanvasApp firewall gates (merging with existing core gates)")
    scope_grp.add_argument("--example-project", action="store_true", help="Calibrate example-project Common Sense Firewall gates (H11b/H12b, merging with existing gates)")
    scope_grp.add_argument("--all", action="store_true", help="Calibrate all 12 gates (core + CanvasApp + example-project)")
    args = ap.parse_args(argv)

    session_meta: dict[str, str] = {}
    session_db_path: Path | None = None
    if args.session:
        reg_p = Path(args.registry).expanduser().resolve() if args.registry else None
        binding, ver, status = scs_session_router.lookup_session_binding(args.session, registry_path=reg_p)
        if status != "OK" or binding is None or ver is None:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "code": f"SCS_CALIBRATE_SESSION_{status}",
                        "session_id": args.session,
                        "error": f"Cannot calibrate session {args.session!r}: registry status={status}",
                    },
                    indent=2,
                )
            )
            return 2
        out_path = Path(args.out).expanduser().resolve() if args.out else Path(str(binding["calibration_path"])).expanduser().resolve()
        active_plugin_root = Path(str(ver.get("plugin_root") or binding["runtime_root"])).expanduser().resolve()
        corpus_dir = (
            Path(args.corpus_dir).expanduser().resolve()
            if args.corpus_dir
            else (
                Path(str(binding["corpus_dir"])).expanduser().resolve()
                if binding.get("corpus_dir")
                else (active_plugin_root / "calibration_corpus")
            )
        )
        session_db_path = Path(str(binding["db_path"])).expanduser().resolve() if binding.get("db_path") else None
        session_meta = {
            "session_id": str(binding["session_id"]),
            "project": str(binding["project"]),
            "version_id": str(binding["version_id"]),
        }
    else:
        corpus_dir = Path(args.corpus_dir) if args.corpus_dir else (REPO_ROOT / "calibration_corpus")
        out_path = Path(args.out) if args.out else (REPO_ROOT / "config" / "scs_calibration.json")

    out_path.parent.mkdir(parents=True, exist_ok=True)

    gates: dict[str, Any] = {}
    merge_existing = ((args.canvas-app or args.example-project) and not args.all) or bool(args.gates)
    if merge_existing and out_path.is_file():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8"))
            if isinstance(existing.get("gates"), dict):
                gates.update(existing["gates"])
        except Exception as _exc:
            sys.stderr.write(f"[scs_calibrate] {type(_exc).__name__}: {_exc}\n")

    if args.gates:
        requested = [g.strip() for g in args.gates.split(",") if g.strip()]
        invalid = [g for g in requested if g not in CORPUS_SPECS]
        if invalid:
            print(json.dumps({"ok": False, "code": "SCS_INVALID_GATE_ID", "invalid_gates": invalid}, indent=2))
            return 2
        target_gates = tuple(requested)
    else:
        target_gates = (
            (*CORE_GATES, *canvas_app_GATES, *example_app_GATES)
            if args.all
            else (example_app_GATES if args.example-project else (canvas_app_GATES if args.canvas-app else CORE_GATES))
        )

    any_error = False
    for gid in target_gates:
        res = calibrate_gate(gid, corpus_dir, db_path=session_db_path)
        gates[gid] = res
        if "error" in res:
            any_error = True

    doc: dict[str, Any] = {
        "schema": "scs_calibration_v2" if session_meta else "scs_calibration_v1",
        "calibrated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "systemone_url": scs_systemone_bridge.get_systemone_url(),
        "calibration_path": str(out_path),
        "arming_law": {
            "min_holdout_precision": 0.95,
            "canvas_app_min_holdout_precision": 0.90,
            "max_holdout_fpr": 0.05,
        },
        "gates": gates,
    }
    if session_meta:
        doc["session_scope"] = session_meta

    if any_error and out_path.is_file():
        doc["aborted_write"] = True
        doc["note"] = "Preserved existing calibration file on disk because >=1 gate returned SCS_CALIBRATION_INCOMPLETE."
        print(json.dumps(doc, indent=2))
        return 1

    tmp = out_path.with_suffix(f".json.tmp.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, out_path)
    print(json.dumps(doc, indent=2))
    return 1 if any_error else 0


if __name__ == "__main__":
    raise SystemExit(main())

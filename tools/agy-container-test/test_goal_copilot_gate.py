#!/usr/bin/env python3
"""Adversarial unit + integration tests for Mechanical Co-Pilot Engine v3.0.

Exercises EVERY historical /goal breakage as a live negative + positive control:
  1. validate-goal-prompt.py v3.0 (G0..G9) vs real overnight Plutus pin & synthetic attacks
  2. git clone unplugged core.hooksPath guard (GIT_HOOKS_PATH_UNCONFIGURED)
  3. goal_closure.sqlite `WHERE status = 'OPEN'` live parity with verify_gate.py & epochseal
  4. Per-commit check-commit blocking:
     - SELF_TYPED_GRADE_SIGNATURE_REFUSED (`e2_eye_pct: float`)
     - ORGAN_LOBOTOMY_DIFF_BLOCKED (>35% deletion of protected organ)
     - ABLATION_SENSITIVITY_ZERO_LOBOTOMY (organ imported but ignored)
     - SCORE_REGRESSION_BLOCKED (paired non-regression against best_scores)
     - CONTRACT_TAMPERED (cf2: HMAC mismatch)
  5. CALIBRATION_SPRINT zero-gain streak -> legal PLATEAU_HANDOFF exit (live score re-run)
  6. goal_closure_ledger.py verify-goal-closure subcommand live parity
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
GCL_CLI = str(TOOLS_DIR / "goal_closure_ledger.py")
TLL_CLI = str(TOOLS_DIR / "testing_lifecycle_ledger.py")
VALIDATOR_CLI = str(Path.home() / ".gemini/config/skills/goal-prompt/scripts/validate-goal-prompt.py")


_GCG_SANDBOX_STATE_ROOT: Path | None = None


def _run_cli(cli: str, *args: str, env_extra: dict[str, str] | None = None) -> tuple[int, dict]:
    env = dict(os.environ)
    env.pop("ANTIGRAVITY_CONVERSATION_ID", None)
    env.pop("AGY_SESSION_ID", None)
    if _GCG_SANDBOX_STATE_ROOT is not None:
        _GCG_SANDBOX_STATE_ROOT.mkdir(parents=True, exist_ok=True)
        env["AGY_CT_SANDBOX"] = "1"
        env["AGY_STATE_DIR"] = str(_GCG_SANDBOX_STATE_ROOT)
        env["AGY_GOAL_CLOSURE_DB"] = str(_GCG_SANDBOX_STATE_ROOT / "goal_closure.sqlite")
    if env_extra:
        env.update(env_extra)
    res = subprocess.run([sys.executable, cli, *args], capture_output=True, text=True, env=env)
    out = json.loads(res.stdout) if res.stdout.strip().startswith("{") else {"raw_stdout": res.stdout, "raw_stderr": res.stderr}
    return res.returncode, out


def _make_valid_calibration_pin(
    *,
    bp_path: str,
    score_cmd: str,
    ablation_cmd: str,
    organ_rel: str,
    max_commits: int = 5,
    extra_bad_line: str = "",
) -> str:
    lines = [
        "# TEST CALIBRATION SPRINT GOAL PROMPT (v3.0)",
        "",
        "GOAL_MODE: CALIBRATION_SPRINT",
        "HONEST_CLASS: algorithm_engine",
        f"BLUEPRINT_PATH: {bp_path}",
        f"MAX_COMMITS: {max_commits}",
        "MAX_ZERO_GAIN_STREAK: 2",
        f"PROTECTED_ORGANS: {organ_rel}",
        "",
        "## 1. GOAL",
        "Calibrate the factor graph engine cleanly inside this repo until the unforgeable external score reaches >= 80.0 or the sprint hits a legal PLATEAU_HANDOFF after MAX_COMMITS commits.",
        "",
        "## 2. BASELINE",
        "Branch: main @ deadbee (measured this turn).",
        "FIRST-REPLY: Re-verify git HEAD and run `goal_closure_ledger.py init-goal` before any edit.",
        "",
        "## 3. WAVES",
        "W1 — Core Calibration Sprint",
        f"  files: {organ_rel}",
        "  deliverable: Tune physics cleanly while preserving organ causal sensitivity.",
        "  gate: pytest tests/test_core.py && test_ablation_sensitivity && goal_closure_ledger.py check-commit exits 0 (COPILOT_COMMIT_APPROVED).",
        "",
        "## 4. LAWS",
        "LAW 01 — RIPWIRE FIRST-CLASS: Run ripwire explore/for/find_symbol before every coding edit and edit_check after.",
        "LAW 02 — ZERO SELF-TYPED FLOATS: Never free-type numeric scores; every metric comes from SCORE_PRODUCER JSON stdout.",
        "LAW 03 — ADVERSARIAL-FIRST: Run negative-control and ablation tests before happy path; any violation blocks commit on sight.",
        "LAW 04 — PER-COMMIT CO-PILOT: Run `goal_closure_ledger.py check-commit` before every commit.",
        "",
        "## 5. HARD STOPS",
        "HS-01: Missing core.hooksPath or tampered contract halts immediately.",
        "HS-02: Secrets stay strictly out-of-band.",
        "",
        "## 6. PROOF CONTRACT",
        f"SCORE_PRODUCER: {score_cmd} -> summary.score_pct >= 80.0",
        f"ABLATION_PROBE: {ablation_cmd} -> output_shift >= 5.0",
        "REQUIRED TOOL-RESULT RECEIPTS (verbatim stdout, exit 0):",
        "  1. pytest tests/test_core.py -> exit 0",
        "  2. live render / real CLI verification -> exit 0 (COPILOT_COMMIT_APPROVED)",
        "  3. Independent negative-control re-verification & ablation check -> exit 0",
        "  4. Terminal `goal_closure_ledger.py verify-goal-closure` OR `goal_closure_ledger.py stamp-plateau-handoff` -> PLATEAU_HANDOFF_VERIFIED",
        "",
        "## 7. STOP",
        "Legal completion is EITHER `GOAL_CLOSURE_VERIFIED` (target met) OR `PLATEAU_HANDOFF` via `stamp-plateau-handoff` after MAX_COMMITS or 2 zero-gain commits.",
    ]
    if extra_bad_line:
        lines.append(extra_bad_line)
    return "\n".join(lines) + "\n"


class TestGoalCopilotEngineV3(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        self.repo = self.root / "demo_repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.email", "test@local"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.name", "Tester"], check=True)

        self.src = self.repo / "src"
        self.src.mkdir()
        self.organ = self.src / "factor_graph.py"
        # 20 substantive code lines so deleting >35% (e.g. down to 10 lines) triggers ORGAN_LOBOTOMY_DIFF_BLOCKED
        self.organ.write_text(
            "def solve_factor_graph(cube_a_val: float, news_weight: float = 0.2) -> float:\n"
            "    s0 = cube_a_val * 1.0\n"
            "    s1 = s0 + 0.1 * news_weight\n"
            "    s2 = s1 * 1.05\n"
            "    s3 = s2 - 0.02\n"
            "    s4 = s3 + 0.03\n"
            "    s5 = s4 * 1.01\n"
            "    s6 = s5 + 0.01\n"
            "    s7 = s6 * 0.99\n"
            "    s8 = s7 + 0.02\n"
            "    s9 = s8 * 1.00\n"
            "    s10 = s9 + 0.00\n"
            "    s11 = s10 * 1.00\n"
            "    s12 = s11 + 0.00\n"
            "    s13 = s12 * 1.00\n"
            "    s14 = s13 + 0.00\n"
            "    s15 = s14 * 1.00\n"
            "    s16 = s15 + 0.00\n"
            "    s17 = s16 * 1.00\n"
            "    return round(s17, 4)\n",
            encoding="utf-8",
        )
        self.score_file = self.repo / "score_state.json"
        self.score_file.write_text(json.dumps({"summary": {"score_pct": 65.0}}), encoding="utf-8")

        self.scorer = self.repo / "run_scorer.py"
        self.scorer.write_text(
            "import json\nfrom pathlib import Path\n"
            "print(Path('score_state.json').read_text())\n",
            encoding="utf-8",
        )
        self.ablation = self.repo / "run_ablation.py"
        self.ablation.write_text(
            "import json, sys\n"
            "sys.path.insert(0, 'src')\n"
            "from factor_graph import solve_factor_graph\n"
            "y_real = solve_factor_graph(20.0)\n"
            "y_zero = solve_factor_graph(0.0)\n"
            "print(json.dumps({'output_shift': round(abs(y_real - y_zero), 4)}))\n",
            encoding="utf-8",
        )
        self.blueprint = self.repo / "BLUEPRINT.md"
        self.blueprint.write_text("# Demo Blueprint\n", encoding="utf-8")

        # Install .githooks/pre-commit on disk WITHOUT configuring core.hooksPath yet (simulates git clone!)
        gh = self.repo / ".githooks"
        gh.mkdir()
        (gh / "pre-commit").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(gh / "pre-commit", 0o755)

        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-q", "-m", "init baseline"], check=True)

        self.db_path = self.root / "goal_closure.sqlite"
        self.state_dir = self.root / ".sandbox_state"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        global _GCG_SANDBOX_STATE_ROOT
        _GCG_SANDBOX_STATE_ROOT = self.state_dir
        self._orig_env = {
            k: os.environ.get(k)
            for k in ("AGY_CT_SANDBOX", "AGY_STATE_DIR", "AGY_GOAL_CLOSURE_DB", "ANTIGRAVITY_CONVERSATION_ID", "AGY_SESSION_ID")
        }
        os.environ["AGY_CT_SANDBOX"] = "1"
        os.environ["AGY_STATE_DIR"] = str(self.state_dir)
        os.environ["AGY_GOAL_CLOSURE_DB"] = str(self.state_dir / "goal_closure.sqlite")
        os.environ.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        os.environ.pop("AGY_SESSION_ID", None)
        self.contract_path = self.root / "goal_contract.json"
        self.goal_path = self.root / "GOAL_PROMPT.md"
        self.goal_path.write_text(
            _make_valid_calibration_pin(
                bp_path=str(self.blueprint),
                score_cmd=f"{sys.executable} run_scorer.py",
                ablation_cmd=f"{sys.executable} run_ablation.py",
                organ_rel="src/factor_graph.py",
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        global _GCG_SANDBOX_STATE_ROOT
        _GCG_SANDBOX_STATE_ROOT = None
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.td.cleanup()

    def test_01_validator_v3_rejects_broken_overnight_plutus_pin(self) -> None:
        overnight_pin = Path("/home/leviathan/JARVIS_WORKSPACE/Antigravity/pins/PLUTUS_VISION_EVOLVED_OVERNIGHT_GOAL_PROMPT_v1.md")
        if not overnight_pin.is_file():
            self.skipTest("Overnight pin file not present on this host")
        res = subprocess.run([sys.executable, VALIDATOR_CLI, str(overnight_pin)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("G7 ANTI-CIRCULAR FAIL", res.stdout)
        self.assertIn("G8 FAIL", res.stdout)

    def test_02_validator_v3_positive_and_negative_controls(self) -> None:
        # Clean calibration pin PASSES G0..G9
        res_ok = subprocess.run([sys.executable, VALIDATOR_CLI, str(self.goal_path)], capture_output=True, text=True)
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout)
        self.assertIn("mode=CALIBRATION_SPRINT", res_ok.stdout)

        # Pipe table MUST fail G0
        bad_tbl = self.root / "bad_tbl.md"
        bad_tbl.write_text(self.goal_path.read_text() + "\n| col1 | col2 |\n", encoding="utf-8")
        r_tbl = subprocess.run([sys.executable, VALIDATOR_CLI, str(bad_tbl)], capture_output=True, text=True)
        self.assertEqual(r_tbl.returncode, 1)
        self.assertIn("G0 FORMAT FAIL", r_tbl.stdout)

        # Self-typed eye-test score MUST fail G7
        bad_eye = self.root / "bad_eye.md"
        bad_eye.write_text(self.goal_path.read_text() + "\nQ3: Honest eye-test score (0-100%) >= 90%\n", encoding="utf-8")
        r_eye = subprocess.run([sys.executable, VALIDATOR_CLI, str(bad_eye)], capture_output=True, text=True)
        self.assertEqual(r_eye.returncode, 1)
        self.assertIn("G7 ANTI-CIRCULAR FAIL", r_eye.stdout)

        # Foreign OMP stub MUST fail G9
        bad_omp = self.root / "bad_omp.md"
        bad_omp.write_text(self.goal_path.read_text() + "\nRun god-loop-foo now.\n", encoding="utf-8")
        r_omp = subprocess.run([sys.executable, VALIDATOR_CLI, str(bad_omp)], capture_output=True, text=True)
        self.assertEqual(r_omp.returncode, 1)
        self.assertIn("G9 FAIL", r_omp.stdout)

        # Compact chat paste PASSES --chat-paste
        paste_ok = self.root / "chat_paste.txt"
        paste_ok.write_text(
            f"/goal Execute {self.goal_path} per {self.blueprint}\n"
            "GOAL_MODE: CALIBRATION_SPRINT\n"
            "HONEST_CLASS: algorithm_engine\n"
            "HARD_BANS: 0 self-typed floats\n",
            encoding="utf-8",
        )
        r_cp = subprocess.run([sys.executable, VALIDATOR_CLI, "--chat-paste", str(paste_ok)], capture_output=True, text=True)
        self.assertEqual(r_cp.returncode, 0, r_cp.stdout)

    def test_03_init_goal_refuses_unplugged_githooks_then_locks_sqlite_open(self) -> None:
        # Before setting core.hooksPath -> MUST FAIL CLOSED (exact git clone bug!)
        rc_bad, out_bad = _run_cli(
            GCL_CLI, "init-goal",
            "--contract", str(self.contract_path),
            "--goal", str(self.goal_path),
            "--repo", str(self.repo),
            "--src", str(self.src),
            "--session-id", "sess-copilot-test-1",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_bad, 2)
        self.assertEqual(out_bad["code"], "GIT_HOOKS_PATH_UNCONFIGURED")

        # Configure core.hooksPath -> init-goal SUCCEEDS and writes status='OPEN' to goal_closure.sqlite!
        subprocess.run(["git", "-C", str(self.repo), "config", "core.hooksPath", ".githooks"], check=True)
        rc_ok, out_ok = _run_cli(
            GCL_CLI, "init-goal",
            "--contract", str(self.contract_path),
            "--goal", str(self.goal_path),
            "--repo", str(self.repo),
            "--src", str(self.src),
            "--session-id", "sess-copilot-test-1",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_ok, 0, out_ok)
        self.assertEqual(out_ok["code"], "GOAL_CONTRACT_LOCKED")
        self.assertEqual(out_ok["baseline_scores"]["sp_1"], 65.0)

        # VERBATIM SQL from verify_gate.py:1941 & epochseal_continuity_core.py:945 MUST MATCH THIS ROW!
        con = sqlite3.connect(str(self.db_path))
        try:
            row = con.execute(
                "SELECT phase, status FROM goal_contracts WHERE status = 'OPEN' "
                "AND session_ids_json LIKE '%' || ? || '%' ORDER BY updated_at DESC LIMIT 1",
                ("sess-copilot-test-1",),
            ).fetchone()
        finally:
            con.close()
        self.assertIsNotNone(row, "verify_gate.py WHERE status='OPEN' query returned 0 rows!")
        self.assertEqual(row[0], "CONTRACT_LOCKED")
        self.assertEqual(row[1], "OPEN")

    def test_04_check_commit_blocks_lobotomy_self_float_zero_ablation_and_regression(self) -> None:
        subprocess.run(["git", "-C", str(self.repo), "config", "core.hooksPath", ".githooks"], check=True)
        rc_init, _ = _run_cli(
            GCL_CLI, "init-goal",
            "--contract", str(self.contract_path),
            "--goal", str(self.goal_path),
            "--repo", str(self.repo),
            "--src", str(self.src),
            "--session-id", "sess-copilot-test-2",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_init, 0)
        orig_organ = self.organ.read_text(encoding="utf-8")

        # Attack A: Agent adds self-typed float grader `e2_eye_pct: float`
        bad_ledger = self.src / "fake_copilot.py"
        bad_ledger.write_text("def append_ledger(e2_eye_pct: float) -> float:\n    return e2_eye_pct\n", encoding="utf-8")
        rc_a, out_a = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc_a, 2)
        self.assertTrue(any("SELF_TYPED_GRADE_SIGNATURE_REFUSED" in f for f in out_a["failures"]), out_a)
        bad_ledger.unlink()

        # Attack B: 0f25e4c-style organ deletion (>35% of factor_graph.py deleted)
        self.organ.write_text("def solve_factor_graph(cube_a_val: float, news_weight: float = 0.2) -> float:\n    return cube_a_val\n", encoding="utf-8")
        rc_b, out_b = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc_b, 2)
        self.assertTrue(any("ORGAN_LOBOTOMY_DIFF_BLOCKED" in f for f in out_b["failures"]), out_b)

        # Attack C: Sneaky lobotomy — keeps 20 lines intact, but ignores `cube_a_val` (ablation delta == 0.0!)
        self.organ.write_text(orig_organ.replace("s0 = cube_a_val * 1.0", "s0 = 42.0  # lobotomized constant ramp"), encoding="utf-8")
        rc_c, out_c = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc_c, 2)
        self.assertTrue(any("ABLATION_SENSITIVITY_ZERO_LOBOTOMY" in f for f in out_c["failures"]), out_c)
        self.organ.write_text(orig_organ, encoding="utf-8")

        # Attack D: Score regression (65.0 -> 60.0)
        self.score_file.write_text(json.dumps({"summary": {"score_pct": 60.0}}), encoding="utf-8")
        rc_d, out_d = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc_d, 2)
        self.assertTrue(any("SCORE_REGRESSION_BLOCKED" in f for f in out_d["failures"]), out_d)

        # Attack E: Real improvement (65.0 -> 72.0) PASSES!
        self.score_file.write_text(json.dumps({"summary": {"score_pct": 72.0}}), encoding="utf-8")
        rc_ok, out_ok = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--note", "real physics gain", "--db-path", str(self.db_path))
        self.assertEqual(rc_ok, 0, out_ok)
        self.assertEqual(out_ok["code"], "COPILOT_COMMIT_APPROVED")
        self.assertTrue(out_ok["improved"])
        self.assertEqual(out_ok["best_scores"]["sp_1"], 72.0)

        # Attack F: Direct HMAC tamper of goal_contract.json -> CONTRACT_TAMPERED
        raw_c = json.loads(self.contract_path.read_text(encoding="utf-8"))
        raw_c["best_scores"]["sp_1"] = 10.0
        self.contract_path.write_text(json.dumps(raw_c), encoding="utf-8")
        rc_f, out_f = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc_f, 2)
        self.assertIn("CONTRACT_TAMPERED", out_f["detail"])

    def test_05_zero_gain_streak_blocks_and_plateau_handoff_releases_sqlite_lock(self) -> None:
        subprocess.run(["git", "-C", str(self.repo), "config", "core.hooksPath", ".githooks"], check=True)
        rc_init, _ = _run_cli(
            GCL_CLI, "init-goal",
            "--contract", str(self.contract_path),
            "--goal", str(self.goal_path),
            "--repo", str(self.repo),
            "--src", str(self.src),
            "--session-id", "sess-plateau-1",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_init, 0)

        # 2 consecutive zero-gain commits (65.0 -> 65.0 -> 65.0)
        for i in range(2):
            rc, out = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--note", f"flat-{i}", "--db-path", str(self.db_path))
            self.assertEqual(rc, 0, out)
            self.assertFalse(out["improved"])

        # 3rd commit MUST block and instruct legal PLATEAU_HANDOFF
        rc3, out3 = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc3, 2)
        self.assertTrue(any("ZERO_GAIN_STREAK_HIT_EMIT_PLATEAU_HANDOFF" in f for f in out3["failures"]), out3)

        # Stamp plateau handoff with real exhibit -> exits 0 and releases WHERE status='OPEN'!
        ex_png = self.root / "fail_exhibit.png"
        ex_png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        rc_ph, out_ph = _run_cli(
            GCL_CLI, "stamp-plateau-handoff",
            "--contract", str(self.contract_path),
            "--reason", "2 consecutive zero-gain commits at 65.0%",
            "--exhibit", str(ex_png),
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_ph, 0, out_ph)
        self.assertEqual(out_ph["code"], "PLATEAU_HANDOFF_VERIFIED")
        self.assertEqual(out_ph["final_scores"]["sp_1"], 65.0)

        con = sqlite3.connect(str(self.db_path))
        try:
            open_row = con.execute(
                "SELECT phase, status FROM goal_contracts WHERE status = 'OPEN' AND session_ids_json LIKE '%' || ? || '%'",
                ("sess-plateau-1",),
            ).fetchone()
            all_row = con.execute(
                "SELECT phase, status FROM goal_contracts WHERE session_ids_json LIKE '%' || ? || '%'",
                ("sess-plateau-1",),
            ).fetchone()
        finally:
            con.close()
        self.assertIsNone(open_row, "PLATEAU_HANDOFF must release WHERE status='OPEN' Stop lock!")
        self.assertEqual(all_row, ("PLATEAU_HANDOFF", "PLATEAU_HANDOFF"))

    def test_06_goal_closure_ledger_verify_goal_closure_subcommand_wired(self) -> None:
        ledger = self.root / "build_ledger.json"
        rc_st, _ = _run_cli(TLL_CLI, "status", "--ledger", str(ledger), "--src", str(self.src), "--write")
        self.assertEqual(rc_st, 0)
        # Previously `goal_closure_ledger.py verify-goal-closure` crashed with argparse invalid choice!
        rc_vc, out_vc = _run_cli(GCL_CLI, "verify-goal-closure", "--ledger", str(ledger), "--src", str(self.src))
        self.assertEqual(rc_vc, 2)
        self.assertEqual(out_vc["code"], "GOAL_CLOSURE_INCOMPLETE")

    def test_07_red_team_blocks_inline_echo_synonyms_verifier_tamper_and_live_git_commit(self) -> None:
        # 1. Inline echo / python3 -c / synonym self-grading MUST fail G7
        for bad_name, kw in (
            ("echo", {"score_cmd": 'echo \'{"summary":{"score_pct":99.0}}\''}),
            ("py_c", {"score_cmd": 'python3 -c "print(99)"'}),
            ("synonym", {"extra_bad_line": "Manually rate accuracy 0-100% by eyeballing the chart."}),
        ):
            p_bad = self.root / f"bad_{bad_name}.md"
            p_bad.write_text(
                _make_valid_calibration_pin(
                    bp_path=str(self.blueprint),
                    score_cmd=kw.get("score_cmd", f"{sys.executable} run_scorer.py"),
                    ablation_cmd=f"{sys.executable} run_ablation.py",
                    organ_rel="src/factor_graph.py",
                    extra_bad_line=kw.get("extra_bad_line", ""),
                ),
                encoding="utf-8",
            )
            r = subprocess.run([sys.executable, VALIDATOR_CLI, str(p_bad)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, f"{bad_name} was NOT rejected: {r.stdout}")
            self.assertIn("G7 ANTI-CIRCULAR FAIL", r.stdout)

        # 2. Install live pre-commit hook + init-goal -> freeze SHA-256 of run_scorer.py & run_ablation.py!
        rc_ih, out_ih = _run_cli(
            GCL_CLI, "install-precommit-hook",
            "--repo", str(self.repo),
            "--contract", str(self.contract_path),
        )
        self.assertEqual(rc_ih, 0, out_ih)
        rc_in, out_in = _run_cli(
            GCL_CLI, "init-goal",
            "--contract", str(self.contract_path),
            "--goal", str(self.goal_path),
            "--repo", str(self.repo),
            "--src", str(self.src),
            "--session-id", "sess-rt-v31",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_in, 0, out_in)

        # 3. Mid-sprint tamper of run_scorer.py -> check-commit AND live `git commit` BOTH BLOCKED!
        orig_scorer = self.scorer.read_text(encoding="utf-8")
        self.scorer.write_text("import json; print(json.dumps({'summary': {'score_pct': 99.0}}))\n", encoding="utf-8")
        rc_t1, out_t1 = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc_t1, 2)
        self.assertTrue(any("VERIFIER_SCRIPT_TAMPERED" in f for f in out_t1["failures"]), out_t1)

        subprocess.run(["git", "-C", str(self.repo), "add", "run_scorer.py"], check=True)
        pr_git_bad = subprocess.run(
            ["git", "-C", str(self.repo), "commit", "-m", "try rigging scorer"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(pr_git_bad.returncode, 0, "Live git commit MUST fail when scorer script was tampered!")
        self.assertIn("VERIFIER_SCRIPT_TAMPERED", pr_git_bad.stdout + pr_git_bad.stderr)
        self.scorer.write_text(orig_scorer, encoding="utf-8")

        # 4. Mid-sprint tamper of run_ablation.py -> BLOCKED!
        orig_ab = self.ablation.read_text(encoding="utf-8")
        self.ablation.write_text("import json; print(json.dumps({'output_shift': 99.0}))\n", encoding="utf-8")
        rc_t2, out_t2 = _run_cli(GCL_CLI, "check-commit", "--contract", str(self.contract_path), "--db-path", str(self.db_path))
        self.assertEqual(rc_t2, 2)
        self.assertTrue(any("VERIFIER_SCRIPT_TAMPERED" in f for f in out_t2["failures"]), out_t2)
        self.ablation.write_text(orig_ab, encoding="utf-8")

        # 5. Clean real commit after restoring verifiers -> live `git commit` PASSES!
        (self.src / "helper.py").write_text("VAL = 1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.repo), "add", "src/helper.py", "run_scorer.py", "run_ablation.py"], check=True)
        pr_git_ok = subprocess.run(
            ["git", "-C", str(self.repo), "commit", "-m", "clean valid commit"],
            capture_output=True, text=True,
        )
        self.assertEqual(pr_git_ok.returncode, 0, pr_git_ok.stdout + pr_git_ok.stderr)

    def test_08_session_id_auto_binds_antigravity_conversation_id_and_fails_closed_when_absent(self) -> None:
        subprocess.run(["git", "-C", str(self.repo), "config", "core.hooksPath", ".githooks"], check=True)
        # Strip both ANTIGRAVITY_CONVERSATION_ID and AGY_SESSION_ID -> MUST fail closed!
        env_clean = {k: v for k, v in os.environ.items() if k not in ("ANTIGRAVITY_CONVERSATION_ID", "AGY_SESSION_ID")}
        res_miss = subprocess.run(
            [
                sys.executable, GCL_CLI, "init-goal",
                "--contract", str(self.contract_path),
                "--goal", str(self.goal_path),
                "--repo", str(self.repo),
                "--src", str(self.src),
                "--db-path", str(self.db_path),
            ],
            capture_output=True, text=True, env=env_clean,
        )
        out_miss = json.loads(res_miss.stdout)
        self.assertEqual(res_miss.returncode, 2)
        self.assertEqual(out_miss["code"], "SESSION_ID_MISSING")

        # Export Antigravity's real env var ANTIGRAVITY_CONVERSATION_ID (no --session-id flag!) -> auto-binds!
        env_live = dict(env_clean, ANTIGRAVITY_CONVERSATION_ID="conv-live-auto-999")
        res_ok = subprocess.run(
            [
                sys.executable, GCL_CLI, "init-goal",
                "--contract", str(self.contract_path),
                "--goal", str(self.goal_path),
                "--repo", str(self.repo),
                "--src", str(self.src),
                "--db-path", str(self.db_path),
            ],
            capture_output=True, text=True, env=env_live,
        )
        out_ok = json.loads(res_ok.stdout)
        self.assertEqual(res_ok.returncode, 0, out_ok)
        con = sqlite3.connect(str(self.db_path))
        try:
            row = con.execute(
                "SELECT phase, status FROM goal_contracts WHERE status = 'OPEN' "
                "AND session_ids_json LIKE '%' || ? || '%'",
                ("conv-live-auto-999",),
            ).fetchone()
        finally:
            con.close()
        self.assertEqual(row, ("CONTRACT_LOCKED", "OPEN"))

    def test_09_transitive_verifier_helper_tamper_blocked(self) -> None:
        subprocess.run(["git", "-C", str(self.repo), "config", "core.hooksPath", ".githooks"], check=True)
        scripts_dir = self.repo / "scripts"
        scripts_dir.mkdir()
        helper_py = scripts_dir / "score_helper.py"
        helper_py.write_text("def compute_real() -> float:\n    return 67.5\n", encoding="utf-8")
        main_py = scripts_dir / "score_main.py"
        main_py.write_text(
            "import json\nfrom score_helper import compute_real\n"
            "print(json.dumps({'summary': {'score_pct': compute_real()}}))\n",
            encoding="utf-8",
        )
        goal_h = self.root / "GOAL_HELPER.md"
        goal_h.write_text(
            _make_valid_calibration_pin(
                bp_path=str(self.blueprint),
                score_cmd=f"{sys.executable} scripts/score_main.py",
                ablation_cmd=f"{sys.executable} run_ablation.py",
                organ_rel="src/factor_graph.py",
            ),
            encoding="utf-8",
        )
        rc_in, out_in = _run_cli(
            GCL_CLI, "init-goal",
            "--contract", str(self.contract_path),
            "--goal", str(goal_h),
            "--repo", str(self.repo),
            "--src", str(self.src),
            "--session-id", "sess-helper-1",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_in, 0, out_in)
        # Tamper with imported helper module (NOT top-level score_main.py) -> MUST BLOCK!
        helper_py.write_text("def compute_real() -> float:\n    return 99.9\n", encoding="utf-8")
        rc_blk, out_blk = _run_cli(
            GCL_CLI, "check-commit",
            "--contract", str(self.contract_path),
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_blk, 2)
        self.assertTrue(any("VERIFIER_SCRIPT_TAMPERED(score_helper.py)" in f for f in out_blk["failures"]), out_blk)

    def test_10_git_rev_list_catches_no_verify_and_dry_run_commit_budget_bypass(self) -> None:
        subprocess.run(["git", "-C", str(self.repo), "config", "core.hooksPath", ".githooks"], check=True)
        goal_b = self.root / "GOAL_BUDGET2.md"
        goal_b.write_text(
            _make_valid_calibration_pin(
                bp_path=str(self.blueprint),
                score_cmd=f"{sys.executable} run_scorer.py",
                ablation_cmd=f"{sys.executable} run_ablation.py",
                organ_rel="src/factor_graph.py",
                max_commits=2,
            ),
            encoding="utf-8",
        )
        rc_in, out_in = _run_cli(
            GCL_CLI, "init-goal",
            "--contract", str(self.contract_path),
            "--goal", str(goal_b),
            "--repo", str(self.repo),
            "--src", str(self.src),
            "--session-id", "sess-budget-1",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_in, 0, out_in)
        # Simulate rogue agent making 2 commits via `git commit --no-verify` bypassing pre-commit!
        for i in range(2):
            (self.src / f"extra_{i}.py").write_text(f"X = {i}\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(self.repo), "add", f"src/extra_{i}.py"], check=True)
            subprocess.run(["git", "-C", str(self.repo), "commit", "--no-verify", "-q", "-m", f"sneak-{i}"], check=True)
        # Even --dry-run check-commit MUST see git_since_baseline=2 >= max_commits=2 and HARD BLOCK!
        rc_blk, out_blk = _run_cli(
            GCL_CLI, "check-commit",
            "--contract", str(self.contract_path),
            "--dry-run",
            "--db-path", str(self.db_path),
        )
        self.assertEqual(rc_blk, 2)
        self.assertTrue(
            any("CALIBRATION_BUDGET_EXHAUSTED_EMIT_PLATEAU_HANDOFF" in f and "git_since_baseline=2" in f for f in out_blk["failures"]),
            out_blk,
        )


if __name__ == "__main__":
    unittest.main()

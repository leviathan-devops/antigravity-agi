#!/usr/bin/env python3
"""Positive & negative regression tests for antigravity-swe-core Stop hooks.

Locks down the exact bugs uncovered in live host sessions:
  1. Dead /tmp/ or nonexistent OPEN contracts in goal_closure.sqlite MUST NOT hijack Stop.
  2. Innocent future-roadmap prose ("100% verified match on 2026 weeks") MUST NOT trigger
     GOAL_CLOSURE_UNVERIFIED_STOP_BLOCKED even when a real OPEN contract exists.
  3. Quoting `<!-- GOAL_COMPLETE -->` inside backticks/code blocks MUST NOT trigger Stop.
  4. Genuine unquoted `<!-- GOAL_COMPLETE -->` against a real existing non-/tmp/ OPEN contract
     MUST STILL BLOCK Stop (positive control).
  5. Citing a source-code HTML line anchor (`[index.html](file:///.../index.html#L42)`) or an
     existing plugin/app HTML file in a bug report MUST NOT trigger GR6_RAW_HTML_VISUAL_LINK.
  6. Handing a standalone preview `/tmp/demo.html` without visual proof MUST STILL trigger
     GR6_RAW_HTML_VISUAL_LINK (positive control).
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

SWE_SCRIPTS = Path.home() / ".gemini/config/plugins/antigravity-swe-core/scripts"
sys.path.insert(0, str(SWE_SCRIPTS))

import lasme_systemone_hook_enforcement_kernel as kernel  # noqa: E402
import acp_client  # noqa: E402
import exact_model_worker_mcp  # noqa: E402
import temporal_ticket_fsm  # noqa: E402
import verify_gate  # noqa: E402


def _seed_gc_db(db_path: Path, rows: list[tuple[str, str, str, str, str, str]]) -> None:
    con = sqlite3.connect(str(db_path))
    try:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS goal_contracts (
                contract_id TEXT PRIMARY KEY,
                project TEXT NOT NULL,
                repo_root_sha TEXT NOT NULL DEFAULT '',
                goal_sha256 TEXT NOT NULL DEFAULT '',
                blueprint_sha256 TEXT NOT NULL DEFAULT '',
                honest_class TEXT NOT NULL DEFAULT 'product_tui',
                session_ids_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'OPEN',
                ledger_path TEXT NOT NULL DEFAULT '',
                current_tree_sha256 TEXT NOT NULL DEFAULT '',
                phase TEXT NOT NULL DEFAULT 'PHASE_A_ANTI_REGRESSION',
                open_defects_count INTEGER NOT NULL DEFAULT 0,
                hmac_sig TEXT NOT NULL DEFAULT '',
                updated_at REAL NOT NULL DEFAULT 0.0
            )
            """
        )
        now = time.time()
        for idx, (cid, proj, sids_json, status, phase, lpath) in enumerate(rows):
            con.execute(
                "INSERT INTO goal_contracts(contract_id, project, session_ids_json, status, phase, ledger_path, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cid, proj, sids_json, status, phase, lpath, now + idx),
            )
        con.commit()
    finally:
        con.close()


class TestSweCoreStopHooks(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        self.db_path = self.root / "goal_closure.sqlite"
        self._orig_db = os.environ.get("AGY_GOAL_CLOSURE_DB")
        os.environ["AGY_GOAL_CLOSURE_DB"] = str(self.db_path)

    def tearDown(self) -> None:
        if self._orig_db is None:
            os.environ.pop("AGY_GOAL_CLOSURE_DB", None)
        else:
            os.environ["AGY_GOAL_CLOSURE_DB"] = self._orig_db
        self.td.cleanup()

    def test_01_dead_tmp_open_contract_never_hijacks_stop(self) -> None:
        _seed_gc_db(
            self.db_path,
            [
                ("gc-tmp-1", "demo", '["sess-plutus"]', "OPEN", "PHASE_A_ANTI_REGRESSION", "/tmp/tmpptc7lzei/ledger.json"),
                ("gc-miss-1", "ghost", '["sess-plutus"]', "OPEN", "PHASE_A_ANTI_REGRESSION", "/nonexistent/path/ledger.json"),
            ],
        )
        msg, has_tok = verify_gate._check_goal_closure_stop_block(
            "sess-plutus",
            {"lastAssistantReply": "Done. <!-- GOAL_COMPLETE -->"},
            "",
        )
        self.assertIsNone(msg)
        self.assertFalse(has_tok)

    def test_02_innocent_prose_100pct_verified_never_hijacks_real_contract(self) -> None:
        # Use a real non-/tmp/ path (this test file itself!) so ledger_path exists & isn't /tmp/
        real_ledger = str(Path(__file__).resolve())
        _seed_gc_db(
            self.db_path,
            [("gc-real-1", "plutus", '["sess-plutus"]', "OPEN", "PHASE_A_ANTI_REGRESSION", real_ledger)],
        )
        # Future roadmap prose with "100% verified" + quoted code token MUST NOT block
        reply = (
            "Next sprint goal: achieve a 100% verified match on 2026 realized weeks. "
            "Do not emit `<!-- GOAL_COMPLETE -->` until Phase Z2 passes."
        )
        msg, has_tok = verify_gate._check_goal_closure_stop_block("sess-plutus", {"lastAssistantReply": reply}, "")
        self.assertIsNone(msg)
        self.assertFalse(has_tok)

    def test_03_genuine_unquoted_goal_complete_token_still_blocks_real_open_contract(self) -> None:
        real_ledger = str(Path(__file__).resolve())
        _seed_gc_db(
            self.db_path,
            [("gc-real-2", "plutus", '["sess-plutus"]', "OPEN", "PHASE_A_ANTI_REGRESSION", real_ledger)],
        )
        msg, has_tok = verify_gate._check_goal_closure_stop_block(
            "sess-plutus",
            {"lastAssistantReply": "Everything shipped.\n<!-- GOAL_COMPLETE -->"},
            "",
        )
        self.assertIsNotNone(msg)
        self.assertIn("GOAL_CLOSURE_UNVERIFIED_STOP_BLOCKED", msg or "")
        self.assertTrue(has_tok)

    def test_04_gr6_allows_source_line_html_citation_and_blocks_standalone_tmp_html(self) -> None:
        # Build a realistic live transcript where the model cites an existing plugin index.html#L42
        tr_ok = self.root / "brain" / "sess-gr6-ok" / ".system_generated" / "logs" / "transcript.jsonl"
        tr_ok.parent.mkdir(parents=True, exist_ok=True)
        cortex_html = Path.home() / ".gemini/config/plugins/jarvis-cortex/sidecars/cortex/index.html"
        self.assertTrue(cortex_html.is_file())
        tr_ok.write_text(
            json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "Audit the bug report."}) + "\n"
            + json.dumps({
                "type": "PLANNER_RESPONSE",
                "source": "MODEL",
                "content": f"Verified stale label at [index.html](file://{cortex_html}#L42) and ready to patch once unlocked.",
            }) + "\n",
            encoding="utf-8",
        )
        fails_ok = kernel.evaluate_zero_trust_stop_audit(
            {"conversationId": "sess-gr6-ok", "transcriptPath": str(tr_ok)},
            {"turn_code_files": [], "turn_ui_files": [], "skip_gr7b": True},
        )
        self.assertFalse(any("GR6_RAW_HTML_VISUAL_LINK" in f for f in fails_ok), fails_ok)

        # Positive control: handing user a standalone /tmp/demo_preview.html without screenshot/MP4 MUST STILL block!
        tmp_html = self.root / "demo_preview.html"
        tmp_html.write_text("<html><body>Mockup</body></html>", encoding="utf-8")
        tr_bad = self.root / "brain" / "sess-gr6-bad" / ".system_generated" / "logs" / "transcript.jsonl"
        tr_bad.parent.mkdir(parents=True, exist_ok=True)
        tr_bad.write_text(
            json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "Show me the live dashboard."}) + "\n"
            + json.dumps({
                "type": "PLANNER_RESPONSE",
                "source": "MODEL",
                "content": f"Here is the visual dashboard preview: [demo_preview.html](file://{tmp_html}) — open it in your browser.",
            }) + "\n",
            encoding="utf-8",
        )
        fails_bad = kernel.evaluate_zero_trust_stop_audit(
            {"conversationId": "sess-gr6-bad", "transcriptPath": str(tr_bad)},
            {"turn_code_files": [], "turn_ui_files": [str(tmp_html)], "skip_gr7b": True},
        )
        self.assertTrue(any("GR6_RAW_HTML_VISUAL_LINK" in f for f in fails_bad), fails_bad)

    def test_05_explicit_model_flash_never_hijacked_by_stale_neon_ticket(self) -> None:
        fsm_db = self.root / "swe_fsm_test.sqlite"
        tr = self.root / "tr_plutus.jsonl"
        tr.write_text(
            json.dumps({"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "content": "working"}) + "\n",
            encoding="utf-8",
        )
        t = temporal_ticket_fsm.mint_ticket_direct(
            conv_id="sess-plutus-test",
            issued_at_step=100,
            issued_epoch=141,
            verbatim_directive="audit this in neon high",
            task_signature="audit goal closure and telemetry",
            target_model="gemini-4-neon-high",
            target_effort="high",
            requested_count=1,
            db_path=fsm_db,
        )
        t["state"] = "CLAIMED"
        temporal_ticket_fsm._update_ticket_row(t, db_path=fsm_db)

        res = temporal_ticket_fsm.match_and_route_subagent(
            conv_id="sess-plutus-test",
            transcript_path=tr,
            role="Code Auditor",
            prompt="audit goal closure and telemetry",
            requested_model="flash",
            db_path=fsm_db,
        )
        self.assertEqual(res["action"], "pin_default", res)
        self.assertEqual(res["code"], "EXPLICIT_FLASH_HONORED", res)
        self.assertEqual(res["model"], "flash", res)

    def test_06_empty_prompt_and_acp_rpc_error_auto_expire_claimed_ticket(self) -> None:
        fsm_db = self.root / "swe_fsm_expire.sqlite"
        t = temporal_ticket_fsm.mint_ticket_direct(
            conv_id="sess-plutus-test",
            issued_at_step=101,
            issued_epoch=141,
            verbatim_directive="run neon worker",
            task_signature="run neon worker",
            target_model="gemini-4-neon-high",
            target_effort="high",
            requested_count=1,
            db_path=fsm_db,
        )
        t["state"] = "CLAIMED"
        temporal_ticket_fsm._update_ticket_row(t, db_path=fsm_db)

        out = exact_model_worker_mcp.exact_model_worker_spawn(
            ticket_id=t["ticket_id"],
            role="Auditor",
            prompt="   ",
            caller_conv_id="sess-plutus-test",
            db_path=fsm_db,
        )
        self.assertFalse(out["ok"])
        self.assertEqual(out["code"], "EXACT_MODEL_PROMPT_REQUIRED", out)
        after = temporal_ticket_fsm.get_ticket(t["ticket_id"], db_path=fsm_db)
        self.assertIsNotNone(after)
        self.assertEqual(after["state"], "EXPIRED", after)

        # Also test expire_on_error=True from LAUNCHING (AcpRpcError path)
        t2 = temporal_ticket_fsm.mint_ticket_direct(
            conv_id="sess-plutus-test",
            issued_at_step=102,
            issued_epoch=141,
            verbatim_directive="run neon worker 2",
            task_signature="run neon worker 2",
            target_model="gemini-4-neon-high",
            target_effort="high",
            requested_count=1,
            db_path=fsm_db,
        )
        t2["state"] = "CLAIMED"
        temporal_ticket_fsm._update_ticket_row(t2, db_path=fsm_db)
        ok_lock, _ = temporal_ticket_fsm.try_lock_claimed_ticket(t2["ticket_id"], db_path=fsm_db)
        self.assertTrue(ok_lock)
        fin = temporal_ticket_fsm.finalize_ticket_launch(
            t2["ticket_id"],
            "",
            spawn_ok=False,
            expire_on_error=True,
            error_reason='AcpRpcError: {"code": -32602, "message": "Empty prompt"}',
            db_path=fsm_db,
        )
        self.assertEqual(fin["code"], "TICKET_EXPIRED_ON_ERROR", fin)
        self.assertEqual(fin["state"], "EXPIRED", fin)

    def test_07_expire_ticket_helper_and_acp_empty_prompt_guard(self) -> None:
        fsm_db = self.root / "swe_fsm_cli.sqlite"
        t = temporal_ticket_fsm.mint_ticket_direct(
            conv_id="sess-plutus-test",
            issued_at_step=103,
            issued_epoch=141,
            verbatim_directive="run neon worker 3",
            task_signature="run neon worker 3",
            target_model="gemini-4-neon-high",
            target_effort="high",
            requested_count=1,
            db_path=fsm_db,
        )
        t["state"] = "CLAIMED"
        temporal_ticket_fsm._update_ticket_row(t, db_path=fsm_db)
        exp = temporal_ticket_fsm.expire_ticket(t["ticket_id"], reason="unit_test_cleanup", db_path=fsm_db)
        self.assertTrue(exp["ok"])
        self.assertEqual(exp["state"], "EXPIRED")
        row = temporal_ticket_fsm.get_ticket(t["ticket_id"], db_path=fsm_db)
        self.assertTrue(temporal_ticket_fsm.verify_ticket_hmac(row))

        # Local AcpClientSession.prompt empty-string guard (without spawning agy)
        dummy = object.__new__(acp_client.AcpClientSession)
        with self.assertRaises(acp_client.AcpRpcError):
            acp_client.AcpClientSession.prompt(dummy, "   ")


if __name__ == "__main__":
    unittest.main()

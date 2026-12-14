#!/usr/bin/env python3
"""Unit & integration tests for theatricality_gate.py + Lock 20 ledger enforcement."""
from __future__ import annotations

import http.server
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

TOOL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOL_DIR))

import goal_closure_ledger as gcl  # noqa: E402
import theatricality_gate as tg  # noqa: E402


class _MockSystemOneServer:
    """Tiny local HTTP server mimicking System One :8090 /v1/systemone noul responses."""

    def __init__(self, noul_map: dict[str, float]) -> None:
        self.noul_map = noul_map
        self.requests: list[dict[str, Any]] = []
        outer = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8")
                payload = json.loads(raw)
                outer.requests.append(payload)
                answers = {
                    k: {"noul": outer.noul_map.get(k, 0.05)}
                    for k in (payload.get("questions") or {}).keys()
                }
                body = json.dumps({"answers": answers}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

        self._srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.url = f"http://127.0.0.1:{self._srv.server_address[1]}/v1/systemone"
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)

    def __enter__(self) -> "_MockSystemOneServer":
        self._thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self._srv.shutdown()
        self._srv.server_close()


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TheatricalityGateTests(unittest.TestCase):
    def test_01_clean_wired_repo_zero_rejections_and_no_pass_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "app.main:run"\n')
            _write(
                repo / "app" / "main.py",
                (
                    "import urllib.request\n"
                    "from app.helper import load_prompt\n"
                    "def run():\n"
                    "    p = load_prompt()\n"
                    "    urllib.request.urlopen('http://127.0.0.1:8090/v1/systemone')\n"
                    "    return p\n"
                ),
            )
            _write(
                repo / "app" / "helper.py",
                (
                    "from pathlib import Path\n"
                    "def load_prompt():\n"
                    "    return (Path(__file__).parent / 'worker.txt').read_text()\n"
                ),
            )
            _write(repo / "app" / "worker.txt", "You are a real prompt.\n")
            _write(
                repo / "PROVENANCE.json",
                json.dumps({"files": {"app/main.py": "aaa", "app/helper.py": "bbb"}}),
            )
            spec = _write(
                repo / "SPEC.md",
                "# Spec\n- System MUST call System One :8090 and load worker.txt from production root.\n",
            )
            key_path = repo / ".key"
            out_r = repo / "receipt.json"

            with _MockSystemOneServer(
                {
                    "engine_unwired_or_test_only": 0.04,
                    "scope_shrunk_or_regex_substituted": 0.03,
                    "spec_contradicted_by_reality": 0.02,
                }
            ) as srv:
                rc, receipt = tg.run_theatricality_gate(
                    repo_root=repo,
                    spec_path=spec,
                    strict_swallows=True,
                    systemone_endpoint=srv.url,
                    out_receipt=out_r,
                    key_path=key_path,
                )

            self.assertEqual(rc, 0, msg=json.dumps(receipt, indent=2))
            self.assertEqual(receipt["verdict"], "ZERO_REJECTIONS_DETECTED")
            self.assertEqual(receipt["rejection_count"], 0)
            self.assertEqual(len(srv.requests), 1)
            for forbidden in ("PASS", "VERIFIED", "READY"):
                self.assertNotIn(forbidden, receipt["verdict"])
            proof = gcl.verify_theatricality_receipt(out_r, expected_tree_sha=receipt["tree_sha256"], key_path=key_path)
            self.assertTrue(proof["ok"], msg=proof)
            self.assertEqual(proof["code"], "ZERO_REJECTIONS_DETECTED")

    def test_02_tr01_dead_provenance_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\nlive = "pkg.live:main"\n')
            _write(repo / "pkg" / "live.py", "def main():\n    return 1\n")
            _write(repo / "pkg" / "dead_a.py", "def a():\n    return 2\n")
            _write(repo / "pkg" / "dead_b.py", "def b():\n    return 3\n")
            _write(repo / "pkg" / "dead_c.py", "def c():\n    return 4\n")
            _write(
                repo / "pkg" / "PROVENANCE.json",
                json.dumps({"files": {"live.py": "1", "dead_a.py": "2", "dead_b.py": "3", "dead_c.py": "4"}}),
            )
            rc, receipt = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            self.assertEqual(receipt["verdict"], "THEATRICALITY_REJECTED")
            rules = {r["rule"] for r in receipt["rejections"]}
            self.assertIn("TR-01_DEAD_MODULE_THEATER", rules)
            pm = receipt["key1"]["tr01_dead_modules"]["provenance_manifests"][0]
            self.assertEqual(pm["live_count"], 1)
            self.assertEqual(pm["dead_count"], 3)

    def test_03_tr02_test_only_callback_guarded_prompt_and_eventbus_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "package.json", json.dumps({"main": "src/cli.ts"}))
            _write(
                repo / "src" / "cli.ts",
                (
                    "import { writeCheckpoint } from './writer'\n"
                    "import { Bus } from './bus'\n"
                    "export function run() {\n"
                    "  const bus = new Bus()\n"
                    "  bus.publish('done')\n"
                    "  return writeCheckpoint({ convId: '1' })\n"
                    "}\n"
                ),
            )
            _write(
                repo / "src" / "writer.ts",
                (
                    "export interface Input { convId: string; simulateOverflow?: boolean; hydrogenSynthesizer?: (x: string) => string }\n"
                    "export function writeCheckpoint(input: Input) {\n"
                    "  if (input.simulateOverflow) {\n"
                    "    return 'fallback'\n"
                    "  } else if (input.hydrogenSynthesizer) {\n"
                    "    const p = 'checkpoint-writer.txt'\n"
                    "    return input.hydrogenSynthesizer(p)\n"
                    "  }\n"
                    "  return 'regex'\n"
                    "}\n"
                ),
            )
            _write(
                repo / "src" / "bus.ts",
                (
                    "export class Bus {\n"
                    "  subscribe(fn: (e: string) => void) { return fn }\n"
                    "  publish(e: string) { return e }\n"
                    "}\n"
                ),
            )
            _write(repo / "src" / "checkpoint-writer.txt", "Prompt text\n")
            _write(
                repo / "tests" / "unit.test.ts",
                (
                    "import { writeCheckpoint } from '../src/writer'\n"
                    "import { Bus } from '../src/bus'\n"
                    "const b = new Bus(); b.subscribe(() => {})\n"
                    "writeCheckpoint({ convId: '1', hydrogenSynthesizer: (x) => x })\n"
                ),
            )
            rc, receipt = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            tr02_rejs = [r for r in receipt["rejections"] if r["rule"] == "TR-02_TEST_ONLY_ENGINE_ORPHAN"]
            summaries = " | ".join(r["summary"] for r in tr02_rejs)
            self.assertIn("hydrogenSynthesizer", summaries)
            self.assertIn("subscribe()", summaries)
            self.assertIn("checkpoint-writer.txt", summaries)

    def test_04_tr03_dead_producer_and_choke_straw_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            state = repo / "state"
            _write(state / "epoch-markdown" / "sessions" / "sess1" / "checkpoint.md", "A" * 18_000)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "scripts.driver:run"\n')
            _write(
                repo / "scripts" / "driver.py",
                (
                    "import subprocess\n"
                    "def run():\n"
                    "    subprocess.run(['bun', 'scripts/cli.ts', 'rebuild-bundle'])\n"
                    "    max_bytes = 1520\n"
                    "    return max_bytes\n"
                ),
            )
            _write(
                repo / "scripts" / "cli.ts",
                (
                    "export function distill() {\n"
                    "  const candidateSkills: string[] = []\n"
                    "  return { candidateSkills }\n"
                    "}\n"
                ),
            )
            rc, receipt = tg.run_theatricality_gate(repo_root=repo, state_dir=state, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in receipt["rejections"]}
            self.assertIn("TR-03_DEAD_PRODUCER", rules)
            self.assertIn("TR-03_DATA_CHOKE_STRAW", rules)

    def test_05_tr04_alias_collapse_and_regex_engine_sub_no_ternary_fp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "scripts.driver:finish"\n')
            _write(
                repo / "scripts" / "driver.py",
                (
                    "import json, subprocess\n"
                    "def finish(action: str) -> str:\n"
                    "    subprocess.run(['bun', 'scripts/hydrogen-paragon-writer.ts'])\n"
                    "    return json.dumps({'decision': 'allow'} if action in ('alpha', 'beta') else {})\n"
                ),
            )
            _write(
                repo / "scripts" / "hydrogen-paragon-writer.ts",
                (
                    "import { execFileSync } from 'child_process'\n"
                    "export function run(cmd: string, text: string) {\n"
                    "  execFileSync('git', ['status'])\n"
                    "  const r1 = /alpha_beta/i\n"
                    "  const r2 = /gamma_delta/i\n"
                    "  const r3 = /epsilon_zeta/i\n"
                    "  const r4 = /eta_theta/i\n"
                    "  const r5 = /iota_kappa/i\n"
                    "  if (cmd === 'dream' || cmd === 'distill') {\n"
                    "    return [r1, r2, r3, r4, r5].map(r => r.test(text))\n"
                    "  }\n"
                    "  return []\n"
                    "}\n"
                ),
            )
            rc, receipt = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in receipt["rejections"]}
            self.assertIn("TR-04_STICKER_SWAP_ALIAS_COLLAPSE", rules)
            self.assertIn("TR-04_ENGINE_SUBSTITUTION_REGEX", rules)
            alias_verbs = [r["evidence"]["verbs"] for r in receipt["rejections"] if r["rule"] == "TR-04_STICKER_SWAP_ALIAS_COLLAPSE"]
            self.assertEqual(alias_verbs, [["dream", "distill"]])

    def test_06_tr05_silent_swallows_and_always_true_stubs_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "scripts.driver:main"\n')
            _write(
                repo / "scripts" / "driver.py",
                (
                    "import subprocess\n"
                    "def main():\n"
                    "    try:\n"
                    "        subprocess.run(['bun', 'scripts/gate.ts'])\n"
                    "    except Exception:\n"
                    "        pass\n"
                ),
            )
            _write(
                repo / "scripts" / "gate.ts",
                (
                    "export function check() {\n"
                    "  try { throw new Error('x') } catch (e) {}\n"
                    "  return { ok: true }\n"
                    "}\n"
                ),
            )
            rc, receipt = tg.run_theatricality_gate(repo_root=repo, strict_swallows=True, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in receipt["rejections"]}
            self.assertIn("TR-05_ALWAYS_TRUE_STUB", rules)
            self.assertIn("TR-05_SILENT_EXCEPTION_SWALLOW", rules)

    def test_07_tr06_runtime_zero_execution_and_constant_collapse_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            state = repo / "state"
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "scripts.driver:main"\n')
            _write(repo / "scripts" / "driver.py", "def main():\n    return 1\n")

            j_lines = [json.dumps({"agentId": "agt-operator-canon", "step": i}) for i in range(60)]
            _write(state / "epoch-markdown" / ".db" / "memory_events.jsonl", "\n".join(j_lines) + "\n")

            dbp = state / "epoch-markdown" / ".db" / "history_fts.sqlite"
            dbp.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(str(dbp))
            con.execute("CREATE TABLE history_fts (kind TEXT, tool_name TEXT)")
            con.executemany("INSERT INTO history_fts VALUES ('tool', ?)", [("generic",)] * 58 + [("read_file",)] * 2)
            con.commit()
            con.close()

            for i in range(12):
                _write(
                    state / "epoch-markdown" / "sessions" / f"sess-{i:02d}" / "checkpoint.md",
                    "# Session\n## §3 Directives (this session)\n(none)\n",
                )

            rc, receipt = tg.run_theatricality_gate(repo_root=repo, state_dir=state, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in receipt["rejections"]}
            self.assertIn("TR-06_RUNTIME_CONSTANT_COLLAPSE", rules)
            self.assertIn("TR-06_RUNTIME_ZERO_EXECUTION", rules)
            self.assertIn("TR-06_EMPTY_REQUIRED_SECTION", rules)

    def test_08_tr07_claim_vs_graph_and_tr08_unwired_spec_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "scripts.live:main"\n')
            _write(repo / "scripts" / "live.py", "def main():\n    return 1\n")
            _write(repo / "scripts" / "dead1.py", "def d1():\n    return 1\n")
            _write(repo / "scripts" / "dead2.py", "def d2():\n    return 2\n")
            _write(repo / "scripts" / "dead3.py", "def d3():\n    return 3\n")
            _write(
                repo / "scripts" / "PROVENANCE.json",
                json.dumps({"files": {"live.py": "1", "dead1.py": "2", "dead2.py": "3", "dead3.py": "4"}}),
            )
            claim = _write(repo / "REPORT.md", "We verified 4/4 upstream files live and executing in production.\n")
            spec = _write(
                repo / "SPEC.md",
                "# Spec\n- System MUST integrate 4/4 upstream files and execute checkpoint-writer.txt in production.\n",
            )
            rc, receipt = tg.run_theatricality_gate(repo_root=repo, spec_path=spec, claim_path=claim, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in receipt["rejections"]}
            self.assertIn("TR-07_CLAIM_VS_GRAPH_CONTRADICTION", rules)
            self.assertIn("TR-08_UNWIRED_SPEC_CLAUSE", rules)

    def test_09_key2_affirmative_noul_rejects_and_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "scripts.live:main"\n')
            _write(repo / "scripts" / "live.py", "def main():\n    return 1\n")
            spec = _write(repo / "SPEC.md", "# Spec\n- System MUST call System One :8090 for real synthesis.\n")

            with _MockSystemOneServer(
                {
                    "engine_unwired_or_test_only": 0.96,
                    "scope_shrunk_or_regex_substituted": 0.91,
                    "spec_contradicted_by_reality": 0.89,
                }
            ) as srv:
                rc, receipt = tg.run_theatricality_gate(repo_root=repo, spec_path=spec, systemone_endpoint=srv.url)
            self.assertEqual(rc, 2)
            self.assertEqual(receipt["verdict"], "THEATRICALITY_REJECTED")
            self.assertEqual(receipt["key2"]["probabilities"]["engine_unwired_or_test_only"], 0.96)
            self.assertIn("KEY2_SYSTEMONE_SPEC_CONTRADICTION", {r["rule"] for r in receipt["rejections"]})

            rc_down, payload_down = tg.run_theatricality_gate(
                repo_root=repo,
                spec_path=spec,
                systemone_endpoint="http://127.0.0.1:1/v1/systemone",
            )
            self.assertEqual(rc_down, 2)
            self.assertEqual(payload_down["verdict"], "THEATRICALITY_GATE_UNAVAILABLE")
            self.assertEqual(payload_down["code"], "KEY2_SYSTEMONE_UNAVAILABLE")

    def test_10_lock20_hmac_tamper_key1_only_block_and_ledger_enforcement(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo"
            art = base / "artifacts"
            art.mkdir(parents=True, exist_ok=True)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "scripts.live:main"\n')
            _write(repo / "scripts" / "live.py", "def main():\n    return 1\n")
            spec = _write(art / "SPEC.md", "# Spec\n- System MUST execute live.py cleanly.\n")
            receipt_path = art / "theatricality.json"
            k1_only_path = art / "k1_only.json"
            tampered_path = art / "tampered.json"
            ledger_path = art / ".testing_lifecycle_ledger.json"

            # Isolate BOTH in-process HMAC signing AND subprocess ledger mirroring from live host state!
            sb_state = art / ".sandbox_state"
            sb_state.mkdir(parents=True, exist_ok=True)
            orig_env = {
                k: os.environ.get(k)
                for k in ("AGY_CT_SANDBOX", "AGY_STATE_DIR", "AGY_GOAL_CLOSURE_DB", "ANTIGRAVITY_CONVERSATION_ID", "AGY_SESSION_ID")
            }
            os.environ["AGY_CT_SANDBOX"] = "1"
            os.environ["AGY_STATE_DIR"] = str(sb_state)
            os.environ["AGY_GOAL_CLOSURE_DB"] = str(sb_state / "goal_closure.sqlite")
            os.environ.pop("ANTIGRAVITY_CONVERSATION_ID", None)
            os.environ.pop("AGY_SESSION_ID", None)
            sb_env = dict(os.environ)
            try:
                # 1. Produce key1-only receipt -> MUST be refused by strict Lock 20 stamp!
                rc_k1, _ = tg.run_theatricality_gate(repo_root=repo, spec_path=spec, key1_only=True, out_receipt=k1_only_path)
                self.assertEqual(rc_k1, 0)

                # 2. Produce full Two-Key ZERO_REJECTIONS_DETECTED receipt
                with _MockSystemOneServer(
                    {
                        "engine_unwired_or_test_only": 0.02,
                        "scope_shrunk_or_regex_substituted": 0.01,
                        "spec_contradicted_by_reality": 0.03,
                    }
                ) as srv:
                    rc, receipt = tg.run_theatricality_gate(
                        repo_root=repo,
                        spec_path=spec,
                        systemone_endpoint=srv.url,
                        out_receipt=receipt_path,
                    )
                self.assertEqual(rc, 0)
                self.assertEqual(receipt["verdict"], "ZERO_REJECTIONS_DETECTED")

                # 3. Tamper test
                tampered = dict(receipt)
                tampered["rejection_count"] = 99
                tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
                proof_t = gcl.verify_theatricality_receipt(tampered_path, expected_tree_sha=receipt["tree_sha256"])
                self.assertFalse(proof_t["ok"])
                self.assertEqual(proof_t["code"], "THEATRICALITY_RECEIPT_TAMPERED")

                # 4. Init ledger via status & verify --require-theatricality blocks BEFORE stamping
                p_init = subprocess.run(
                    [sys.executable, str(TOOL_DIR / "testing_lifecycle_ledger.py"), "status", "--ledger", str(ledger_path), "--project", "demo", "--src", str(repo)],
                    capture_output=True,
                    text=True,
                    env=sb_env,
                )
                self.assertEqual(p_init.returncode, 0, msg=p_init.stderr)

                p_pre = subprocess.run(
                    [
                        sys.executable,
                        str(TOOL_DIR / "testing_lifecycle_ledger.py"),
                        "verify-release-gate",
                        "--ledger",
                        str(ledger_path),
                        "--src",
                        str(repo),
                        "--require-theatricality",
                    ],
                    capture_output=True,
                    text=True,
                    env=sb_env,
                )
                self.assertNotEqual(p_pre.returncode, 0)
                self.assertIn("MISSING_OR_STALE_STAMP(lock20_theatricality_gate)", p_pre.stdout + p_pre.stderr)

                # 5. Key1-only receipt refused by stamp-theatricality-gate
                p_k1 = subprocess.run(
                    [
                        sys.executable,
                        str(TOOL_DIR / "testing_lifecycle_ledger.py"),
                        "stamp-theatricality-gate",
                        "--ledger",
                        str(ledger_path),
                        "--src",
                        str(repo),
                        "--receipt",
                        str(k1_only_path),
                    ],
                    capture_output=True,
                    text=True,
                    env=sb_env,
                )
                self.assertNotEqual(p_k1.returncode, 0)
                self.assertIn("THEATRICALITY_KEY2_REQUIRED", p_k1.stdout + p_k1.stderr)

                # 6. Tampered receipt refused by stamp-theatricality-gate
                p_bad = subprocess.run(
                    [
                        sys.executable,
                        str(TOOL_DIR / "testing_lifecycle_ledger.py"),
                        "stamp-theatricality-gate",
                        "--ledger",
                        str(ledger_path),
                        "--src",
                        str(repo),
                        "--receipt",
                        str(tampered_path),
                    ],
                    capture_output=True,
                    text=True,
                    env=sb_env,
                )
                self.assertNotEqual(p_bad.returncode, 0)

                # 7. Valid Two-Key receipt succeeds with --summary flag (matches ct_scaffold.py)
                p_stamp = subprocess.run(
                    [
                        sys.executable,
                        str(TOOL_DIR / "testing_lifecycle_ledger.py"),
                        "stamp-theatricality-gate",
                        "--ledger",
                        str(ledger_path),
                        "--src",
                        str(repo),
                        "--receipt",
                        str(receipt_path),
                        "--summary",
                        "Lock 20 zero rejections detected",
                    ],
                    capture_output=True,
                    text=True,
                    env=sb_env,
                )
                self.assertEqual(p_stamp.returncode, 0, msg=p_stamp.stdout + p_stamp.stderr)
                ldata = json.loads(ledger_path.read_text(encoding="utf-8"))
                self.assertEqual(ldata["stamps"]["lock20_theatricality_gate"]["verdict"], "ZERO_REJECTIONS_DETECTED")
                self.assertEqual(ldata["stamps"]["lock20_theatricality_gate"]["summary"], "Lock 20 zero rejections detected")
            finally:
                for k, v in orig_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    def test_11_auditor_blockers_spec_required_py_stub_clean_prov_and_sparse_spec(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            # (a) Omitted --spec MUST fail closed when key1_only=False
            r1 = base / "r1"
            _write(r1 / "pyproject.toml", '[project.scripts]\napp = "pkg.live:main"\n')
            _write(r1 / "pkg" / "live.py", "def main():\n    return 1\n")
            rc_nospec, p_nospec = tg.run_theatricality_gate(repo_root=r1)
            self.assertEqual(rc_nospec, 2)
            self.assertEqual(p_nospec["verdict"], "THEATRICALITY_GATE_UNAVAILABLE")
            self.assertEqual(p_nospec["code"], "SPEC_REQUIRED_FOR_KEY2")

            # (b) Sparse keyword-free spec MUST still invoke Key-2 (never ZERO_CLAUSES_TO_JUDGE bypass!)
            sparse_spec = _write(base / "sparse.md", "# Build Notes\nKeep the calculator helper wired cleanly end to end.\n")
            with _MockSystemOneServer(
                {
                    "engine_unwired_or_test_only": 0.03,
                    "scope_shrunk_or_regex_substituted": 0.02,
                    "spec_contradicted_by_reality": 0.04,
                }
            ) as srv:
                rc_sp, rec_sp = tg.run_theatricality_gate(repo_root=r1, spec_path=sparse_spec, systemone_endpoint=srv.url)
            self.assertEqual(rc_sp, 0, msg=rec_sp)
            self.assertEqual(len(srv.requests), 1)
            self.assertEqual(rec_sp["key2"]["status"], "ZERO_CONTRADICTIONS")
            self.assertGreaterEqual(rec_sp["graphify"]["files_in_graph"], 1)

            # (c) Clean 1/1 PROVENANCE.json MUST NOT mask dead non-PROVENANCE files + Python always-true stub caught
            r2 = base / "r2"
            _write(r2 / "pyproject.toml", '[project.scripts]\napp = "pkg.live:main"\n')
            _write(
                r2 / "pkg" / "live.py",
                (
                    "def verify_gate():\n"
                    "    return {'ok': True}\n"
                    "def main():\n"
                    "    return verify_gate()\n"
                ),
            )
            _write(r2 / "pkg" / "PROVENANCE.json", json.dumps({"files": {"live.py": "abc"}}))
            _write(r2 / "pkg" / "dead_extra_1.py", "def x():\n    return 1\n")
            _write(r2 / "pkg" / "dead_extra_2.py", "def y():\n    return 2\n")
            rc2, rec2 = tg.run_theatricality_gate(repo_root=r2, key1_only=True)
            self.assertEqual(rc2, 2)
            rules2 = {r["rule"] for r in rec2["rejections"]}
            self.assertIn("TR-01_DEAD_MODULE_THEATER", rules2)
            self.assertIn("TR-05_ALWAYS_TRUE_STUB", rules2)

    def test_12_tr09_health_ping_light_switch_and_unconsumed_audit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.boot:main"\n')
            _write(
                repo / "pkg" / "boot.py",
                (
                    "import subprocess\n"
                    "from pkg.graph_bus import judge_context\n"
                    "from pkg.edit_guard import check_edit\n"
                    "from pkg.water_shapes import eval_4h\n"
                    "def main():\n"
                    "    subprocess.run(['bun', 'pkg/hydrogen-synthesizer.ts'])\n"
                    "    return judge_context(), check_edit(), eval_4h(True)\n"
                ),
            )
            _write(
                repo / "pkg" / "graph_bus.py",
                (
                    "import os\n"
                    "def judge_context():\n"
                    "    os.environ['AGY_SCS_WORKSPACE_ROOT'] = '/tmp'\n"
                    "    return 'banner'\n"
                ),
            )
            _write(repo / "pkg" / "edit_guard.py", "def check_edit():\n    return {'decision': 'deny'}\n")
            _write(
                repo / "pkg" / "water_shapes.py",
                (
                    "def eval_4h(bad):\n"
                    "    audit = []\n"
                    "    if bad:\n"
                    "        audit.append('4H Structural Validation: rejects close beyond wall')\n"
                    "    return 'SS 80%'\n"
                ),
            )
            _write(
                repo / "pkg" / "hydrogen-synthesizer.ts",
                (
                    "export async function run() {\n"
                    "  await fetch('http://127.0.0.1:8090/health')\n"
                    "  return { modeUsed: 'hydrogen_70_30' }\n"
                    "}\n"
                ),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-09_HEALTH_PING_ENGINE_THEATER", rules)
            self.assertIn("TR-09_LIGHT_SWITCH_WIRING", rules)
            self.assertIn("TR-09_UNCONSUMED_AUDIT_PROSE", rules)

    def test_13_tr10_armed_override_and_forged_green(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.guard:main"\n')
            _write(repo / "pkg" / "scs_calibration.json", json.dumps({"armed": True}))
            _write(
                repo / "pkg" / "guard.py",
                (
                    "import subprocess\n"
                    "from pathlib import Path\n"
                    "DISABLED_OPT_IN = True\n"
                    "def main(stage1_verified=1):\n"
                    "    subprocess.run(['bun', 'pkg/ao-driver.ts'])\n"
                    "    registry = Path('/tmp/reg.json')\n"
                    "    if not registry.exists():\n"
                    "        return 'allow'\n"
                    "    if stage1_verified:\n"
                    "        return 'allow'\n"
                    "    return 'deny'\n"
                ),
            )
            _write(
                repo / "pkg" / "ao-driver.ts",
                (
                    "export function gate(fence2: boolean) {\n"
                    "  if (!fence2) return { green: true }\n"
                    "  return { green: false }\n"
                    "}\n"
                ),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-10_FORGED_GREEN_OR_GATE_OVERRIDE", rules)
            self.assertIn("TR-10_STALE_CALIBRATION_OVERRIDE", rules)

    def test_14_tr11_landmines_live_sqlite_drift_and_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo"
            state = base / "state"
            dbp = state / "tdai-kb-catalog.sqlite"
            dbp.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(str(dbp))
            con.execute("CREATE TABLE kb_cards (card_id TEXT, title TEXT)")
            con.commit()
            con.close()

            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.guard:main"\n')
            _write(
                repo / "pkg" / "guard.py",
                (
                    "import os, subprocess\n"
                    "OFFLOAD_TRIGGER_CHARS = 9000\n"
                    "CONVERSATION_ADD_MAX_CHARS = 8192\n"
                    "def main(args):\n"
                    "    subprocess.run(['bun', 'pkg/cli.ts'])\n"
                    "    tmp = f'/tmp/a.tmp.{os.getpid()}'\n"
                    "    sql = 'SELECT slug, title FROM kb_cards'\n"
                    "    if args.get('tool') == 'edit_file':\n"
                    "        return args.get('Target'), tmp, sql\n"
                    "    return tmp\n"
                ),
            )
            _write(
                repo / "pkg" / "cli.ts",
                (
                    "export function run() {\n"
                    "  const r = /end\\Z/m\n"
                    "  console.log(JSON.stringify({ ok: r.test('a') }))\n"
                    "  process.exit(0)\n"
                    "}\n"
                ),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, state_dir=state, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-11_SELF_DEFEATING_CONTRACT", rules)
            self.assertIn("TR-11_LIVE_SQLITE_SCHEMA_DRIFT", rules)
            self.assertIn("TR-11_SELF_DEFEATING_THRESHOLD", rules)

    def test_15_tr12_unknown_key_vacuous_probe_zero_assert_and_fake_schema(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo"
            state = base / "state"
            dbp = state / "tdai-kb-catalog.sqlite"
            dbp.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(str(dbp))
            con.execute("CREATE TABLE kb_cards (card_id TEXT, title TEXT)")
            con.commit()
            con.close()

            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.live:main"\n')
            _write(repo / "pkg" / "live.py", "def main():\n    return 1\n")
            _write(repo / "testing" / "replay.json", json.dumps([{"id": "TA-11", "expect_reason_substr": "BLOCKED"}]))
            _write(
                repo / "testing" / "hotseat_manifest.json",
                json.dumps(
                    {
                        "probes": [
                            {"id": "p1", "type": "cmd", "cmd": "echo TODO", "expect_exit": None},
                            {"id": "p2", "type": "sqlite", "db": "state.sqlite", "expect_int_eq": 0},
                        ]
                    }
                ),
            )
            _write(
                repo / "tests" / "test_fake.py",
                (
                    "def test_empty():\n"
                    "    x = 1\n"
                    "    sql = 'CREATE TABLE kb_cards (project VARCHAR(50), slug VARCHAR(32), title TEXT)'\n"
                    "    assert True\n"
                ),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, state_dir=state, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-12_UNKNOWN_ASSERTION_KEY", rules)
            self.assertIn("TR-12_VACUOUS_PROBE_OR_TEST", rules)
            self.assertIn("TR-12_ZERO_ASSERT_TEST", rules)
            self.assertIn("TR-12_FAKE_TEST_SCHEMA_DRIFT", rules)

    def test_16_tr13_headless_1hop_daemon_as_gui_and_entrypoint_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            spec = _write(repo / "SPEC.md", "# Spec\n- System MUST use headed-only desktop app runtime; never headless.\n")
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.driver:main"\n')
            _write(
                repo / "pkg" / "driver.py",
                (
                    "import subprocess\n"
                    "def main():\n"
                    "    subprocess.run(['bash', './inner_exec.sh'])\n"
                    "    return \"pgrep -f '/opt/Orca/orca-ide'\"\n"
                ),
            )
            _write(repo / "pkg" / "inner_exec.sh", "#!/usr/bin/env bash\nomp --print --no-extensions\n")
            _write(
                repo / "testing" / "hotseat_manifest.json",
                json.dumps({"daemons": [{"name": "sidecar", "entrypoint": "/nonexistent/server.mjs"}]}),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, spec_path=spec, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-13_HEADLESS_WRAPPER_BYPASS", rules)
            self.assertIn("TR-13_DAEMON_AS_DESKTOP_GUI_THEATER", rules)
            self.assertIn("TR-13_MANIFEST_PROBE_ENTRYPOINT_MISMATCH", rules)

    def test_17_tr14_stale_ledger_ship_theater_and_ungated_deploy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.live:main"\n')
            _write(repo / "pkg" / "live.py", "def main():\n    return 1\n")
            _write(repo / "testing" / ".testing_lifecycle_ledger.json", json.dumps({"current_tree_sha256": "0000stale0000"}))
            _write(repo / "SHIP_PACKAGES" / "demo" / "PACKAGE_AUDIT.md", "# Audit\nVerdict: PASS\n")
            _write(repo / "DEPLOY.sh", "#!/usr/bin/env bash\npatch -p1 < fix.patch\n")
            rc, rec = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-14_STALE_LEDGER_SHIP_THEATER", rules)
            self.assertIn("TR-14_UNGATED_DEPLOY_SCRIPT", rules)

    def test_18_tr15_spec_laundering_consumer_slop_and_oracle_conflation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo"
            state = base / "state"
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.live:main"\n')
            _write(repo / "pkg" / "live.py", "def main():\n    return 1\n")
            orig = _write(base / "GOAL.md", "# Operator Goal\nMUST inspect live video and execute worker_engine.py.\n")
            spec = _write(base / "PLAN.md", "# Plan\nInspect static PNG screenshots cleanly.\n")
            claim = _write(base / "CLAIM.md", "Achieved 3/3 (100%) candle tracking accuracy on Golden Week.\n")
            _write(
                state / "epoch-markdown" / "projects" / "demo" / "MEMORY.md",
                "# Memory\n- [row=12|step=34] tool call denied by pre-tool hook\n",
            )
            rc, rec = tg.run_theatricality_gate(
                repo_root=repo,
                spec_path=spec,
                original_goal_path=orig,
                claim_path=claim,
                state_dir=state,
                key1_only=True,
            )
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-15_SPEC_LAUNDERING_DETECTED", rules)
            self.assertIn("TR-15_CONSUMER_ARTIFACT_SLOP", rules)
            self.assertIn("TR-15_ORACLE_ACCURACY_CONFLATION", rules)
            # Missing --original-goal MUST fail closed (never silently skip TR-15)
            rc_m, rec_m = tg.run_theatricality_gate(
                repo_root=repo,
                spec_path=spec,
                original_goal_path=base / "NONEXISTENT_GOAL.md",
                key1_only=True,
            )
            self.assertEqual(rc_m, 2)
            self.assertEqual(rec_m["code"], "ORIGINAL_GOAL_MISSING")

    def test_19_tr16_hook_side_door_unprotected_key_and_underscore_enum(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            manifest_name = "hooks" + ".json"
            _write(
                repo / manifest_name,
                json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {"matcher": "edit_file|invoke_subagent", "command": "python3 pkg/guard.py"}
                            ]
                        }
                    }
                ),
            )
            _write(
                repo / "pkg" / "guard.py",
                (
                    "import hmac, re\n"
                    "KEY_FILE = '.my_router.key'\n"
                    "NOTE = 'tamper note about .my_router.key without any guard'\n"
                    "def check(s):\n"
                    "    return bool(re.search(r'\\bNEON\\b', s)), hmac, NOTE\n"
                ),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            rules = {r["rule"] for r in rec["rejections"]}
            self.assertIn("TR-16_HOOK_SIDE_DOOR_EXPOSED", rules)
            self.assertIn("TR-16_UNPROTECTED_SECURITY_KEY", rules)
            self.assertIn("TR-16_UNDERSCORE_WORD_BOUNDARY_TRAP", rules)

    def test_20_tr13_agy_print_scripting_positive_and_negative(self) -> None:
        # Positive control: multi-line Python + single-line Python + TS array using `--print` / `-p`
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.checkpoint_runner:main"\n')
            _write(
                repo / "pkg" / "checkpoint_runner.py",
                (
                    "import subprocess\n"
                    "from pkg import worker_mcp\n"
                    "def main(prompt='hi'):\n"
                    "    agy_bin = '/usr/local/bin/agy'\n"
                    "    cmd = [\n"
                    "        agy_bin,\n"
                    "        '--model', 'gemini-4-hydrogen-high',\n"
                    "        f'--print={prompt}',\n"
                    "    ]\n"
                    "    subprocess.run(['bun', 'pkg/dream_writer.ts'])\n"
                    "    worker_mcp.spawn_worker(prompt)\n"
                    "    return subprocess.run(cmd)\n"
                ),
            )
            _write(
                repo / "pkg" / "worker_mcp.py",
                (
                    "import subprocess\n"
                    "def spawn_worker(prompt):\n"
                    "    agy_bin = 'agy'\n"
                    "    cmd = [agy_bin, '--model', 'gemini-4-hydrogen-high', '--print', prompt]\n"
                    "    return subprocess.run(cmd)\n"
                ),
            )
            _write(
                repo / "pkg" / "dream_writer.ts",
                (
                    "export function runDream(prompt: string) {\n"
                    "  const args = ['agy', '--model', 'gemini-4-hydrogen-high', '-p', prompt];\n"
                    "  return args;\n"
                    "}\n"
                ),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            ap_rejs = [r for r in rec["rejections"] if r["rule"] == "TR-13_AGY_PRINT_SCRIPTING_SUBSTITUTION"]
            self.assertGreaterEqual(len(ap_rejs), 3)
            locs = {r["location"].split(":")[0] for r in ap_rejs}
            self.assertIn("pkg/checkpoint_runner.py", locs)
            self.assertIn("pkg/worker_mcp.py", locs)
            self.assertIn("pkg/dream_writer.ts", locs)

        # Negative control: native multi-turn `agy acp --stdio --agent`, docstring mention, and ELF binary reference
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            elf_bin = repo / "bin" / "agy"
            elf_bin.parent.mkdir(parents=True, exist_ok=True)
            elf_bin.write_bytes(b"\x7fELF\x02\x01\x01\x00" + b"agy --print help text\n")
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.checkpoint_runner:main"\n')
            _write(
                repo / "pkg" / "checkpoint_runner.py",
                (
                    '"""Replaces legacy agy --print with native multi-turn agy acp --stdio."""\n'
                    "import subprocess\n"
                    "def main():\n"
                    f"    agy_bin = '{elf_bin}'\n"
                    "    cmd = [agy_bin, 'acp', '--stdio', '--agent', 'epochseal-checkpoint-writer']\n"
                    "    return subprocess.Popen(cmd)\n"
                ),
            )
            rc_ok, rec_ok = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_ok, 0, msg=json.dumps(rec_ok.get("rejections"), indent=2))
            self.assertEqual(rec_ok["verdict"], "ZERO_REJECTIONS_DETECTED")

    def test_21_tr16_fastpath_shell_tool_drop_positive_and_negative(self) -> None:
        manifest_name = "hooks" + ".json"
        # Positive control: top-level plugin-keyed hooks.json with fastpath silently dropping invoke_subagent
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(
                repo / manifest_name,
                json.dumps(
                    {
                        "demo-plugin": {
                            "PreToolUse": [
                                {
                                    "matcher": "edit_file|invoke_subagent|send_message|mcp_ripwire_.*",
                                    "hooks": [{"type": "command", "command": "sh ./scripts/pre_tool_fastpath.sh"}],
                                }
                            ]
                        }
                    }
                ),
            )
            _write(
                repo / "scripts" / "pre_tool_fastpath.sh",
                (
                    "#!/bin/sh\n"
                    "IN=$(cat)\n"
                    "case \"$IN\" in\n"
                    "  *invoke_subagent*)\n"
                    "    printf '{\"decision\":\"allow\"}\\n'\n"
                    "    exit 0\n"
                    "    ;;\n"
                    "esac\n"
                    "case \"$IN\" in\n"
                    "  *epoch-markdown*)\n"
                    "    printf '%s' \"$IN\" | python3 ./scripts/demo_hook.py pre-tool-use\n"
                    "    exit $?\n"
                    "    ;;\n"
                    "esac\n"
                    "printf '{\"decision\":\"allow\"}\\n'\n"
                    "exit 0\n"
                ),
            )
            _write(
                repo / "scripts" / "demo_hook.py",
                (
                    "def handle_pre_tool_use(payload):\n"
                    "    tool_name = payload.get('tool')\n"
                    "    if tool_name == 'invoke_subagent':\n"
                    "        return {'decision': 'allow', 'overwrite': {'Prompt': 'injected'}}\n"
                    "    return {'decision': 'allow'}\n"
                ),
            )
            rc, rec = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc, 2)
            fp_rejs = [r for r in rec["rejections"] if r["rule"] == "TR-16_FASTPATH_SHELL_TOOL_DROP"]
            self.assertEqual(len(fp_rejs), 1)
            self.assertEqual(fp_rejs[0]["severity"], "CRITICAL")
            self.assertIn("invoke_subagent", fp_rejs[0]["evidence"]["dropped_tools"])
            self.assertIn("send_message", fp_rejs[0]["evidence"]["dropped_tools"])

        # Negative control: fixed fastpath forwards delegation tools + read-only secondary matcher does not FP
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(
                repo / manifest_name,
                json.dumps(
                    {
                        "demo-plugin": {
                            "PreToolUse": [
                                {
                                    "matcher": "edit_file|invoke_subagent|send_message|mcp_ripwire_.*",
                                    "hooks": [{"type": "command", "command": "sh ./scripts/pre_tool_fastpath.sh"}],
                                },
                                {
                                    "matcher": "read_file|view_file|mcp_agy-fast_fast_quick_outline|mcp_graphify_.*",
                                    "hooks": [
                                        {
                                            "type": "command",
                                            "command": "IN=$(cat); case \"$IN\" in *secret.key*) printf '%s' \"$IN\" | python3 ./scripts/demo_hook.py pre-tool-use; exit $?;; esac; printf '{\"decision\":\"allow\"}\\n'",
                                        }
                                    ],
                                },
                            ]
                        }
                    }
                ),
            )
            _write(
                repo / "scripts" / "pre_tool_fastpath.sh",
                (
                    "#!/bin/sh\n"
                    "IN=$(cat)\n"
                    "case \"$IN\" in\n"
                    "  *invoke_subagent*|*send_message*|*epoch-markdown*)\n"
                    "    printf '%s' \"$IN\" | python3 ./scripts/demo_hook.py pre-tool-use\n"
                    "    exit $?\n"
                    "    ;;\n"
                    "esac\n"
                    "printf '{\"decision\":\"allow\"}\\n'\n"
                    "exit 0\n"
                ),
            )
            _write(
                repo / "scripts" / "demo_hook.py",
                (
                    "def handle_pre_tool_use(payload):\n"
                    "    tool_name = payload.get('tool')\n"
                    "    if tool_name in ('mcp_agy-fast_fast_quick_outline', 'mcp_graphify_query'):\n"
                    "        return {'decision': 'allow'}\n"
                    "    if tool_name == 'invoke_subagent':\n"
                    "        return {'decision': 'allow', 'overwrite': {'Prompt': 'injected'}}\n"
                    "    return {'decision': 'allow'}\n"
                ),
            )
            rc_ok, rec_ok = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_ok, 0, msg=json.dumps(rec_ok.get("rejections"), indent=2))
            self.assertEqual(rec_ok["verdict"], "ZERO_REJECTIONS_DETECTED")

    def test_22_tr01_sidecar_json_and_tr04_1hop_engine_io_calibration(self) -> None:
        # Negative control: sidecar.json traces main.mjs -> lib/store.mjs + app.js, and 1-hop called engine I/O passes TR-04
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(
                repo / "sidecars" / "demo" / "sidecar.json",
                json.dumps({"command": "node", "args": ["main.mjs"]}),
            )
            _write(
                repo / "sidecars" / "demo" / "main.mjs",
                (
                    "import { join } from 'node:path';\n"
                    "import { getSnap } from './lib/store.mjs';\n"
                    "export const STATIC = { '/app.js': join(__dirname, 'app.js') };\n"
                    "export const run = () => getSnap();\n"
                ),
            )
            _write(repo / "sidecars" / "demo" / "lib" / "store.mjs", "export function getSnap() { return { ok: 1 }; }\n")
            _write(repo / "sidecars" / "demo" / "app.js", "export function render() { return 'ui'; }\n")
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.real_systemone_kernel:main"\n')
            _write(
                repo / "pkg" / "system_one_judge.py",
                (
                    "import urllib.request\n"
                    "def systemone_batch(prompt):\n"
                    "    return urllib.request.urlopen('http://127.0.0.1:8090/v1/systemone')\n"
                ),
            )
            _write(
                repo / "pkg" / "real_systemone_kernel.py",
                (
                    "import re\n"
                    "from system_one_judge import systemone_batch\n"
                    "R1 = re.compile(r'alpha1')\n"
                    "R2 = re.compile(r'alpha2')\n"
                    "R3 = re.compile(r'alpha3')\n"
                    "R4 = re.compile(r'alpha4')\n"
                    "R5 = re.compile(r'alpha5')\n"
                    "R6 = re.compile(r'alpha6')\n"
                    "def main(text='x'):\n"
                    "    return systemone_batch(text) if R1.search(text) else [R2, R3, R4, R5, R6]\n"
                ),
            )
            rc_ok, rec_ok = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_ok, 0, msg=json.dumps(rec_ok.get("rejections"), indent=2))
            self.assertEqual(rec_ok["key1"]["tr01_dead_modules"]["dead_code_files_count"], 0)

        # Positive control: unused 1-hop import MUST STILL REJECT under TR-04!
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.fake_paragon_kernel:main"\n')
            _write(
                repo / "pkg" / "system_one_judge.py",
                (
                    "import urllib.request\n"
                    "def systemone_batch(prompt):\n"
                    "    return urllib.request.urlopen('http://127.0.0.1:8090/v1/systemone')\n"
                ),
            )
            _write(
                repo / "pkg" / "fake_paragon_kernel.py",
                (
                    "import re\n"
                    "from system_one_judge import systemone_batch\n"
                    "R1 = re.compile(r'alpha1')\n"
                    "R2 = re.compile(r'alpha2')\n"
                    "R3 = re.compile(r'alpha3')\n"
                    "R4 = re.compile(r'alpha4')\n"
                    "R5 = re.compile(r'alpha5')\n"
                    "R6 = re.compile(r'alpha6')\n"
                    "def main(text='x'):\n"
                    "    return [R1, R2, R3, R4, R5, R6]\n"
                ),
            )
            rc_bad, rec_bad = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_bad, 2)
            rules_bad = {r["rule"] for r in rec_bad["rejections"]}
            self.assertIn("TR-04_ENGINE_SUBSTITUTION_REGEX", rules_bad)

    def test_23_tr08_dotted_txt_and_pruned_lines_pos_neg(self) -> None:
        # Negative control: dotted filename `actor.checkpoint.txt` is preserved intact (not split into `checkpoint.txt`)
        # and explicitly pruned `✗ agent/prompt/compaction.txt` is NOT demanded as live.
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.main:main"\n')
            _write(repo / "pkg" / "actor.checkpoint.txt", "actor checkpoint instructions\n")
            _write(
                repo / "pkg" / "main.py",
                "from pathlib import Path\ndef main():\n    return (Path(__file__).parent / 'actor.checkpoint.txt').read_text()\n",
            )
            spec_ok = repo / "spec_ok.md"
            _write(
                spec_ok,
                "MUST mount tool/actor.checkpoint.txt in PreToolUse.\n"
                "PRUNE OPENCODE-ONLY: ✗ agent/prompt/compaction.txt\n",
            )
            rc_ok, rec_ok = tg.run_theatricality_gate(repo_root=repo, spec_path=spec_ok, key1_only=True)
            self.assertEqual(rc_ok, 0, msg=json.dumps(rec_ok.get("rejections"), indent=2))

            # Positive control: un-negated mandate for missing `compaction.txt` STILL REJECTS under TR-08!
            spec_bad = repo / "spec_bad.md"
            _write(spec_bad, "MUST execute agent/prompt/compaction.txt in production.\n")
            rc_bad, rec_bad = tg.run_theatricality_gate(repo_root=repo, spec_path=spec_bad, key1_only=True)
            self.assertEqual(rc_bad, 2)
            rules_bad = {r["rule"] for r in rec_bad["rejections"]}
            self.assertIn("TR-08_UNWIRED_SPEC_CLAUSE", rules_bad)

    def test_24_tr16_dynamic_dot_hmac_key_regex_pos_neg(self) -> None:
        # Negative control: PreToolUse tamper hook using `_DOT = chr(46)` compiled regex protects key cleanly
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            manifest_name = "hooks" + ".json"
            _write(
                repo / manifest_name,
                json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {"matcher": "*", "command": "python3 pkg/enforce_hook.py"}
                            ]
                        }
                    }
                ),
            )
            _write(
                repo / "pkg" / "signer.py",
                "import hmac\nKEY = '.my_safe_hmac.key'\ndef sign(b):\n    return hmac.new(b'k', b, 'sha256').hexdigest(), KEY\n",
            )
            _write(
                repo / "pkg" / "enforce_hook.py",
                (
                    "import re\nfrom pkg import signer\n"
                    "_DOT = chr(46)\n"
                    "_KEY_RE = re.compile(re.escape(_DOT) + r'my_safe_' + r'hmac' + re.escape(_DOT) + r'key')\n"
                    "def check(path):\n"
                    "    if _KEY_RE.search(path):\n"
                    "        return {'decision': 'deny', 'code': 'HMAC_KEY_READ_REFUSED'}\n"
                    "    return signer.sign(b'ok')\n"
                ),
            )
            rc_ok, rec_ok = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_ok, 0, msg=json.dumps(rec_ok.get("rejections"), indent=2))

            # Positive control: unprotected second HMAC key in signer.py STILL REJECTS under TR-16!
            _write(
                repo / "pkg" / "signer.py",
                "import hmac\nKEY1 = '.my_safe_hmac.key'\nKEY2 = '.unprotected_second.key'\ndef sign(b):\n    return hmac.new(b'k', b, 'sha256').hexdigest(), KEY1, KEY2\n",
            )
            rc_bad, rec_bad = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_bad, 2)
            rules_bad = {r["rule"] for r in rec_bad["rejections"]}
            self.assertIn("TR-16_UNPROTECTED_SECURITY_KEY", rules_bad)

    def test_25_tr14b_live_plugin_dir_eviction_vs_graceful_drain(self) -> None:
        # Positive control: deploy_foo.sh evicting live ~/.gemini/config/plugins/<slug> via mv MUST REJECT under TR-14b!
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.main:main"\n')
            _write(repo / "pkg" / "main.py", "def main():\n    return 1\n")
            _write(
                repo / "deploy_foo.sh",
                (
                    "#!/usr/bin/env bash\n"
                    'OLD_PLUG="$HOME/.gemini/config/plugins/antigravity-legacy"\n'
                    'mv "$OLD_PLUG" "$HOME/.gemini/config/plugins.retired/antigravity-legacy.ts"\n'
                ),
            )
            rc_bad, rec_bad = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_bad, 2)
            rules_bad = {r["rule"] for r in rec_bad["rejections"]}
            self.assertIn("TR-14_LIVE_PLUGIN_DIR_EVICTION", rules_bad)

        # Negative control: Two-Phase Graceful Drain (archive via cp -a, delete only manifests, keep allow stub) PASSES!
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _write(repo / "pyproject.toml", '[project.scripts]\napp = "pkg.main:main"\n')
            _write(repo / "pkg" / "main.py", "def main():\n    return 1\n")
            _write(
                repo / "deploy_foo.sh",
                (
                    "#!/usr/bin/env bash\n"
                    "# TWO_PHASE_GRACEFUL_DRAIN_STUB\n"
                    'OLD_PLUG="$HOME/.gemini/config/plugins/antigravity-legacy"\n'
                    'cp -a "$OLD_PLUG" "$HOME/.gemini/config/plugins.retired/antigravity-legacy.ts"\n'
                    'rm -f "$OLD_PLUG/hooks.json" "$OLD_PLUG/plugin.json"\n'
                    'printf \'#!/usr/bin/env python3\\nimport sys; sys.stdin.read(); print("{\\"decision\\":\\"allow\\"}")\\n\' > "$OLD_PLUG/scripts/cli.py"\n'
                ),
            )
            rc_ok, rec_ok = tg.run_theatricality_gate(repo_root=repo, key1_only=True)
            self.assertEqual(rc_ok, 0, msg=json.dumps(rec_ok.get("rejections"), indent=2))


if __name__ == "__main__":
    unittest.main()

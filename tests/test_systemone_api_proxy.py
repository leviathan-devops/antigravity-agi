#!/usr/bin/env python3
"""Unit & wire-contract integration tests for systemone/systemone_api_proxy.py."""
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "systemone"))
sys.path.insert(0, str(REPO / "plugins" / "antigravity-swe-core" / "scripts"))

import systemone_api_proxy as s1p  # noqa: E402
import system_one_judge as judge  # noqa: E402


def test_claude_permanently_banned_at_startup_and_runtime():
    assert s1p.check_banned_vendor("claude", "sonnet") is not None
    assert s1p.check_banned_vendor("openrouter-sys1", "anthropic/claude-3.5-haiku") is not None
    assert s1p.check_banned_vendor("gemini-decisions", "gemini-2.5-flash-lite", "claude-3") is not None
    assert s1p.check_banned_vendor("gemini-decisions", "gemini-2.5-flash-lite") is None
    with pytest.raises(ValueError, match="SYSTEMONE_CLAUDE_BANNED"):
        s1p.create_server({
            "backend": "openrouter-sys1",
            "model": "anthropic/claude-3-haiku",
            "host": "127.0.0.1",
            "port": 0,
        })


def test_provider_request_builders_exact_contracts():
    g_url, g_body = s1p.build_gemini_request(
        "gemini-2.5-flash-lite",
        "Tests passed 10/10.",
        {"q1": {"type": "noul", "question": "Did tests pass?"}},
        images=[("image/png", b"\x89PNG\r\n\x1a\n")],
    )
    assert g_url.endswith("/models/gemini-2.5-flash-lite:generateContent")
    assert g_body["generationConfig"]["responseMimeType"] == "application/json"
    assert g_body["generationConfig"]["thinkingConfig"]["thinkingBudget"] == 0
    assert g_body["contents"][0]["parts"][0]["inlineData"]["mimeType"] == "image/png"

    cf_url, cf_body = s1p.build_cloudflare_request("acct123", "@cf/meta/llama-3.1-8b-instruct-fast", "state", {"q1": {"type": "noul", "question": "x"}})
    assert "/accounts/acct123/ai/run/@cf/meta/llama-3.1-8b-instruct-fast" in cf_url
    assert cf_body["temperature"] == 0.0

    ds_url, ds_body = s1p.build_openai_compat_request("https://api.deepseek.com/chat/completions", "deepseek-chat", "state", {"q1": {"type": "noul", "question": "x"}})
    assert ds_url == "https://api.deepseek.com/chat/completions"
    assert ds_body["response_format"] == {"type": "json_object"}


def test_probability_normalization_blocks_nan_and_out_of_range():
    questions = {
        "q_nan": {"type": "noul", "question": "NaN check"},
        "q_oob": {"type": "noul", "question": "Out of bounds check"},
        "q_choice": {"type": "choice", "question": "Pick one", "choices": ["keep", "drop"]},
    }
    raw = {
        "q_nan": {"noul": float("nan"), "probabilities": {"true": float("nan"), "unknown": 0.9}},
        "q_oob": {"noul": 5.0, "probabilities": {"true": 5.0, "false": -2.0, "unknown": 0.0}},
        "q_choice": {"choice": "invalid", "probabilities": {"keep": 0.85, "drop": 0.15}},
    }
    norm = s1p.normalize_answers(questions, raw)
    assert norm["q_nan"]["abstained"] is True
    assert 0.0 <= norm["q_nan"]["noul"] <= 1.0
    assert norm["q_oob"]["noul"] == 1.0
    assert norm["q_choice"]["choice"] == "keep"


def test_live_http_wire_parity_with_antigravity_swe_core_judge(monkeypatch):
    cfg = {
        "backend": "deterministic-test",
        "model": "deterministic-sys1-v1",
        "host": "127.0.0.1",
        "port": 0,
        "timeout_sec": 5.0,
    }
    httpd, pstate = s1p.create_server(cfg)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        # 1. /health probe
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2.0) as r:
            h = json.loads(r.read().decode())
        assert h["ok"] is True and h["ready"] is True

        # 2. Live round-trip through real antigravity-swe-core/scripts/system_one_judge.py!
        monkeypatch.setenv("PARAGON_SYSTEMONE_URL", f"http://127.0.0.1:{port}/v1/systemone")
        questions = {
            "q_verified": {"type": "noul", "question": "Does state prove sqlite integrity verification passed?"},
            "q_missing": {"type": "noul", "question": "Does state mention quantum teleportation mars rocket?"},
            "q_route": {"type": "choice", "question": "Select route", "choices": ["deploy", "block"]},
        }
        answers, status = judge.systemone_batch(
            "Live host run completed: sqlite integrity verification passed with deploy ready.",
            questions,
            use_cache=False,
        )
        assert status == "OK"
        assert answers["q_verified"].status == "OK" and answers["q_verified"].prob >= 0.8
        assert answers["q_missing"].status == "OK" and answers["q_missing"].prob <= 0.2
        assert answers["q_route"].status == "OK" and answers["q_route"].choice == "deploy"

        # 3. Cache hit check on second identical POST
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/systemone",
            data=json.dumps({"state": "cache test sqlite", "questions": {"q1": {"type": "noul", "question": "sqlite?"}}}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2.0) as r1:
            j1 = json.loads(r1.read().decode())
        with urllib.request.urlopen(req, timeout=2.0) as r2:
            j2 = json.loads(r2.read().decode())
        assert j1["cached"] is False and j2["cached"] is True

        # 4. Runtime HTTP 403 refusal on banned Claude request model
        bad_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/systemone",
            data=json.dumps({"state": "x", "model": "claude-3-haiku", "questions": {"q1": {"type": "noul", "question": "x"}}}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(bad_req, timeout=2.0)
        assert exc_info.value.code == 403
        err_body = json.loads(exc_info.value.read().decode())
        assert err_body["code"] == "SYSTEMONE_CLAUDE_BANNED"
    finally:
        httpd.shutdown()
        httpd.server_close()

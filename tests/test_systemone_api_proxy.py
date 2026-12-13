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
    assert s1p.check_banned_vendor("gemini-decisions", "gemini-decision-1", "claude-3") is not None
    assert s1p.check_banned_vendor("gemini-decisions", "gemini-decision-1") is None
    assert s1p.check_banned_vendor("cloudflare-clef", "@cf/cloudflare/clef-2") is None
    with pytest.raises(ValueError, match="SYSTEMONE_CLAUDE_BANNED"):
        s1p.create_server({
            "backend": "openrouter-sys1",
            "model": "anthropic/claude-3-haiku",
            "host": "127.0.0.1",
            "port": 0,
        })


def test_provider_request_builders_exact_contracts():
    # 1. Google Gemini Decisions API (v1beta/decisions, gemini-decision-1, 0 output tokens)
    g_url, g_body = s1p.build_gemini_decisions_request(
        "gemini-decision-1",
        "Tests passed 10/10.",
        {
            "q1": {"type": "noul", "question": "Did tests pass?"},
            "q2": {"type": "choice", "question": "Route?", "choices": ["deploy", "block"]},
            "q3": {"type": "score", "question": "Confidence?", "criteria": ["low", "medium", "high"]},
        },
        images=[("image/png", b"\x89PNG\r\n\x1a\n")],
    )
    assert g_url == "https://generativelanguage.googleapis.com/v1beta/decisions"
    assert g_body["model"] == "gemini-decision-1"
    assert isinstance(g_body["input"], list) and g_body["input"][1]["inlineData"]["mimeType"] == "image/png"
    assert g_body["questions"]["q1"] == {"type": "noul", "instructions": "Did tests pass?"}
    assert g_body["questions"]["q2"] == {"type": "choice", "instructions": "Route?", "criteria": {"deploy": "", "block": ""}}
    assert g_body["questions"]["q3"] == {"type": "score", "instructions": "Confidence?", "criteria": ["low", "medium", "high"]}

    # 2. Cloudflare Workers AI Clef-2 (decision) & Clairic (extraction)
    cf_url, cf_body = s1p.build_cloudflare_clef_request(
        "acct123",
        "@cf/cloudflare/clef-2",
        "Checkout failing.",
        {
            "urgent": {"type": "noul", "question": "Is incident urgent?"},
            "team": {"type": "choice", "question": "Which team?", "choices": ["eng", "billing"]},
            "sev": {"type": "score", "question": "Severity?", "levels": 5},
        },
    )
    assert cf_url == "https://api.cloudflare.com/client/v4/accounts/acct123/ai/run/@cf/cloudflare/clef-2"
    assert cf_body["state"] == "Checkout failing."
    assert cf_body["questions"]["urgent"] == {"type": "noul", "instructions": "Is incident urgent?"}
    assert cf_body["questions"]["team"] == {"type": "choice", "instructions": "Which team?", "options": ["eng", "billing"]}
    assert cf_body["questions"]["sev"] == {"type": "score", "instructions": "Severity?", "levels": 5}

    cl_url, cl_body = s1p.build_cloudflare_clairic_request(
        "acct123",
        "@cf/cloudflare/clairic",
        "Invoice #INV-42 due 2026-12-20",
        {"invoice_id": {"type": "text", "instructions": "Extract invoice ID"}},
    )
    assert cl_url == "https://api.cloudflare.com/client/v4/accounts/acct123/ai/run/@cf/cloudflare/clairic"
    assert "invoice_id" in cl_body["fields"]

    # 3. Direct TypeSafe AI Jev
    ts_url, ts_body = s1p.build_typesafe_jev_request(
        "jev-latest",
        "All checks green.",
        {"q1": {"type": "noul", "question": "Green?"}},
    )
    assert ts_url == "https://api.typesafe.ai/v1/systemone"
    assert ts_body["model"] == "jev-latest"
    assert ts_body["questions"]["q1"]["instructions"] == "Green?"

    # 4. DeepSeek OpenAI-compatible classifier
    ds_url, ds_body = s1p.build_openai_compat_request("https://api.deepseek.com/chat/completions", "deepseek-chat", "state", {"q1": {"type": "noul", "question": "x"}})
    assert ds_url == "https://api.deepseek.com/chat/completions"
    assert ds_body["response_format"] == {"type": "json_object"}


def test_probability_normalization_supports_gemini_clef_and_blocks_nan():
    questions = {
        "q_nan": {"type": "noul", "question": "NaN check"},
        "q_oob": {"type": "noul", "question": "Out of bounds check"},
        "q_clef_noul": {"type": "noul", "question": "Clef yes_probability mapping"},
        "q_clef_choice": {"type": "choice", "question": "Clef selected mapping", "choices": ["keep", "drop"]},
        "q_score": {"type": "score", "question": "Clef expected_score mapping", "levels": 5},
    }
    raw = {
        "q_nan": {"noul": float("nan"), "probabilities": {"true": float("nan"), "unknown": 0.9}},
        "q_oob": {"noul": 5.0, "probabilities": {"true": 5.0, "false": -2.0, "unknown": 0.0}},
        "q_clef_noul": {"yes_probability": 0.94, "confidence": 0.91},
        "q_clef_choice": {"selected": "keep", "probabilities": {"keep": 0.85, "drop": 0.15}, "confidence": 0.8},
        "q_score": {"expected_score": 4.7, "probabilities": {"4": 0.3, "5": 0.7}},
    }
    norm = s1p.normalize_answers(questions, raw)
    assert norm["q_nan"]["abstained"] is True
    assert 0.0 <= norm["q_nan"]["noul"] <= 1.0
    assert norm["q_oob"]["noul"] == 1.0
    assert norm["q_clef_noul"]["noul"] == 0.94 and norm["q_clef_noul"]["abstained"] is False
    assert norm["q_clef_choice"]["choice"] == "keep" and norm["q_clef_choice"]["confidence"] == 0.8
    assert norm["q_score"]["score"] == 4.7 and norm["q_score"]["abstained"] is False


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
        assert h["ok"] is True and h["ready"] is True and "/v1/extract" in h["endpoints"]

        # 2. Live round-trip through real antigravity-swe-core/scripts/system_one_judge.py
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

        # 3. /v1/extract (Clairic) route smoke
        ex_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/extract",
            data=json.dumps({"state": "Invoice #1", "fields": {"inv": {"type": "text", "instructions": "id"}}}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(ex_req, timeout=2.0) as r_ex:
            j_ex = json.loads(r_ex.read().decode())
        assert j_ex["ok"] is True and "inv" in j_ex["fields"]

        # 4. Cache hit check on second identical POST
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

        # 5. Runtime HTTP 403 refusal on banned Claude request model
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

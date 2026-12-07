#!/usr/bin/env python3
"""Antigravity AGI — System One Paragon Decisions API Proxy (127.0.0.1:8090).

Zero external pip dependencies (100% Python 3.10+ stdlib).
Drop-in wire-compatible replacement for local GPU `imajev-4b` on `127.0.0.1:8090`:
  - GET  /health
  - POST /v1/systemone   (application/json OR multipart/form-data with PNG/JPG images)

Strictly for headless System One decision kernels (noul / choice probability vectors):
  1. gemini-decisions      (DEFAULT) — Google Gemini Decisions API (GEMINI_API_KEY, Flash-Lite, thinkingBudget=0)
  2. cloudflare-workers-ai — Cloudflare Workers AI fast decision model (CF_ACCOUNT_ID + CF_API_TOKEN)
  3. deepseek-decisions    — DeepSeek fast structured JSON decision model (DEEPSEEK_API_KEY)
  4. openrouter-sys1       — OpenRouter fast non-Claude small decision models (OPENROUTER_API_KEY)
  5. deterministic-test    — Zero-network calibrated test backend strictly for offline CI/sandbox smoke

HARD POLICY: Claude / Anthropic models and vendors are permanently banned (`SYSTEMONE_CLAUDE_BANNED`, HTTP 403).
"""
from __future__ import annotations

import argparse
import base64
import email.parser
import email.policy
import hashlib
import http.server
import json
import math
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8090
STATE_CHAR_CLAMP = 16_000
CACHE_MAX = 512
CACHE_TTL_SEC = 300.0
UPSTREAM_TIMEOUT_SEC = 12.0

BANNED_VENDOR_RE = re.compile(r"(?:claude|anthropic)", re.I)

DEFAULT_MODELS = {
    "gemini-decisions": "gemini-2.5-flash-lite",
    "cloudflare-workers-ai": "@cf/meta/llama-3.1-8b-instruct-fast",
    "deepseek-decisions": "deepseek-chat",
    "openrouter-sys1": "google/gemini-2.5-flash-lite",
    "deterministic-test": "deterministic-sys1-v1",
}

DECISION_SYSTEM_PROMPT = (
    "You are a calibrated System One binary/choice decision classifier for an automated software-engineering "
    "enforcement kernel. Evaluate ONLY the facts explicitly present in STATE against each numbered question.\n"
    "Rules:\n"
    "1. Respond with STRICT valid JSON ONLY (no markdown fences, no commentary).\n"
    "2. Output object shape: {\"answers\": {\"<qid>\": ...}} containing EVERY requested question id.\n"
    "3. For type='noul' questions, return:\n"
    "   {\"noul\": <float 0..1>, \"probabilities\": {\"true\": <float>, \"false\": <float>, \"unknown\": <float>}, "
    "\"unknown_probability\": <float 0..1>, \"abstained\": <bool>}\n"
    "   where true + false + unknown == 1.0 and noul == true. Set unknown_probability >= 0.5 and abstained=true "
    "   ONLY when STATE genuinely lacks information to decide.\n"
    "4. For type='choice' questions, pick strictly from the allowed 'choices' array and return:\n"
    "   {\"choice\": \"<allowed_label>\", \"probabilities\": {\"<label>\": <float 0..1>, ...}}.\n"
    "5. Be conservative on enforcement triggers: only assign high p_true (>= 0.8) when clear evidence exists in STATE."
)


def _load_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            ln = raw.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            k, v = ln.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k:
                out[k] = v
    except OSError:
        pass
    return out


def load_runtime_config() -> dict[str, Any]:
    agi_home = Path(os.environ.get("AGY_AGI_HOME", str(Path.home() / ".antigravity-agi"))).expanduser()
    cfg_path = agi_home / "config.json"
    sec_path = agi_home / "secrets.env"
    file_cfg: dict[str, Any] = {}
    if cfg_path.is_file():
        try:
            file_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            file_cfg = {}
    secrets = _load_env_file(sec_path)

    def _get_secret(key: str) -> str:
        return (os.environ.get(key) or secrets.get(key) or "").strip()

    s1 = file_cfg.get("systemone") if isinstance(file_cfg.get("systemone"), dict) else {}
    backend = (os.environ.get("SYSTEMONE_BACKEND") or s1.get("backend") or "gemini-decisions").strip().lower()
    model = (os.environ.get("SYSTEMONE_MODEL") or s1.get("model") or DEFAULT_MODELS.get(backend, "gemini-2.5-flash-lite")).strip()
    host = (os.environ.get("SYSTEMONE_HOST") or s1.get("host") or DEFAULT_HOST).strip()
    port = int(os.environ.get("SYSTEMONE_PORT") or s1.get("port") or DEFAULT_PORT)

    return {
        "backend": backend,
        "model": model,
        "host": host,
        "port": port,
        "gemini_api_key": _get_secret("GEMINI_API_KEY") or _get_secret("GOOGLE_API_KEY"),
        "cf_account_id": _get_secret("CF_ACCOUNT_ID") or _get_secret("CLOUDFLARE_ACCOUNT_ID"),
        "cf_api_token": _get_secret("CF_API_TOKEN") or _get_secret("CLOUDFLARE_API_TOKEN"),
        "deepseek_api_key": _get_secret("DEEPSEEK_API_KEY"),
        "openrouter_api_key": _get_secret("OPENROUTER_API_KEY"),
        "timeout_sec": float(os.environ.get("SYSTEMONE_TIMEOUT_SEC") or s1.get("timeout_sec") or UPSTREAM_TIMEOUT_SEC),
    }


def check_banned_vendor(backend: str, model: str, req_model: str = "") -> str | None:
    for label, val in (("backend", backend), ("model", model), ("request.model", req_model)):
        if val and BANNED_VENDOR_RE.search(val):
            return f"SYSTEMONE_CLAUDE_BANNED: prohibited vendor/model in {label} ({val!r})."
    return None


def _clamp01(v: Any, default: float = 0.0) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(f):
        return default
    return max(0.0, min(1.0, f))


def normalize_answers(
    questions: dict[str, dict[str, Any]],
    raw_answers: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Enforce exact imajev-4b response invariants (finite [0,1] probabilities, no NaN, valid choice)."""
    out: dict[str, dict[str, Any]] = {}
    for qid, qspec in questions.items():
        qtype = str(qspec.get("type") or "noul").strip().lower()
        ans = raw_answers.get(qid)
        if not isinstance(ans, dict):
            if qtype == "choice":
                out[qid] = {"choice": "", "probabilities": {}, "abstained": True}
            else:
                out[qid] = {
                    "noul": 0.0,
                    "probabilities": {"true": 0.0, "false": 0.0, "unknown": 1.0},
                    "unknown_probability": 1.0,
                    "abstained": True,
                }
            continue

        if qtype == "choice":
            allowed = [str(c) for c in (qspec.get("choices") or [])]
            ch = str(ans.get("choice") or ans.get("answer") or "").strip()
            raw_probs = ans.get("probabilities") if isinstance(ans.get("probabilities"), dict) else {}
            clean_probs: dict[str, float] = {}
            for k, v in raw_probs.items():
                ks = str(k)
                if not allowed or ks in allowed:
                    clean_probs[ks] = round(_clamp01(v, 0.0), 4)
            if allowed and ch not in allowed:
                if clean_probs:
                    ch = max(clean_probs.items(), key=lambda kv: kv[1])[0]
                else:
                    ch = ""
            if ch and not clean_probs:
                clean_probs[ch] = 0.9
            out[qid] = {
                "choice": ch,
                "probabilities": clean_probs,
                "abstained": (not bool(ch)),
            }
            continue

        # noul question normalization
        probs = ans.get("probabilities") if isinstance(ans.get("probabilities"), dict) else {}
        p_t = ans.get("noul")
        if p_t is None or isinstance(p_t, bool):
            p_t = probs.get("true", probs.get("yes", probs.get("True")))
        p_true = _clamp01(p_t, 0.0) if p_t is not None else 0.0
        p_unk = _clamp01(
            ans.get("unknown_probability", ans.get("unknown_prob", probs.get("unknown", 0.0))),
            0.0,
        )
        p_false_raw = probs.get("false", probs.get("no", probs.get("False")))
        p_false = _clamp01(p_false_raw, max(0.0, 1.0 - p_true - p_unk)) if p_false_raw is not None else max(0.0, 1.0 - p_true - p_unk)
        total = p_true + p_false + p_unk
        if total <= 0.0 or not math.isfinite(total):
            p_true, p_false, p_unk = 0.0, 0.0, 1.0
        else:
            p_true, p_false, p_unk = p_true / total, p_false / total, p_unk / total
        abstained = bool(ans.get("abstained", False)) or (p_unk >= 0.45)
        out[qid] = {
            "noul": round(p_true, 4),
            "probabilities": {
                "true": round(p_true, 4),
                "false": round(p_false, 4),
                "unknown": round(p_unk, 4),
            },
            "unknown_probability": round(p_unk, 4),
            "abstained": abstained,
        }
    return out


def _extract_json_object(text: str) -> dict[str, Any]:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", s)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else {}
            except json.JSONDecodeError:
                pass
    return {}


def build_user_prompt(state: str, questions: dict[str, dict[str, Any]]) -> str:
    payload = {
        "STATE": (state or "")[:STATE_CHAR_CLAMP],
        "QUESTIONS": questions,
    }
    return json.dumps(payload, ensure_ascii=False)


def build_gemini_request(
    model: str,
    state: str,
    questions: dict[str, dict[str, Any]],
    images: list[tuple[str, bytes]] | None = None,
) -> tuple[str, dict[str, Any]]:
    parts: list[dict[str, Any]] = []
    for mime, blob in (images or []):
        parts.append({
            "inlineData": {
                "mimeType": mime or "image/png",
                "data": base64.b64encode(blob).decode("ascii"),
            }
        })
    parts.append({"text": build_user_prompt(state, questions)})
    body: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": DECISION_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    return url, body


def build_cloudflare_request(
    account_id: str,
    model: str,
    state: str,
    questions: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    body = {
        "messages": [
            {"role": "system", "content": DECISION_SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(state, questions)},
        ],
        "temperature": 0.0,
        "max_tokens": 1024,
    }
    return url, body


def build_openai_compat_request(
    url: str,
    model: str,
    state: str,
    questions: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    body = {
        "model": model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": DECISION_SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(state, questions)},
        ],
    }
    return url, body


def evaluate_deterministic_test(state: str, questions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Offline deterministic classifier strictly for CI & clean-room smoke testing."""
    st_low = (state or "").lower()
    out: dict[str, Any] = {}
    for qid, qspec in questions.items():
        qtype = str(qspec.get("type") or "noul").lower()
        qtxt = str(qspec.get("question") or "").lower()
        if qtype == "choice":
            choices = [str(c) for c in (qspec.get("choices") or [])]
            chosen = choices[0] if choices else ""
            for c in choices:
                if c.lower() in st_low:
                    chosen = c
                    break
            out[qid] = {"choice": chosen, "probabilities": {c: (0.9 if c == chosen else 0.05) for c in choices}}
            continue
        # Extract meaningful content tokens from question and score overlap against state
        q_tokens = [t for t in re.findall(r"[a-z0-9_]{4,}", qtxt) if t not in {"does", "state", "that", "this", "with", "from", "have", "been", "true", "false", "whether"}]
        if not q_tokens:
            p = 0.5
        else:
            hits = sum(1 for t in q_tokens if t in st_low)
            ratio = hits / max(len(q_tokens), 1)
            p = 0.92 if ratio >= 0.45 else (0.12 if ratio <= 0.15 else 0.52)
        out[qid] = {
            "noul": p,
            "probabilities": {"true": p, "false": round(max(0.0, 0.96 - p), 4), "unknown": 0.04},
            "unknown_probability": 0.04,
            "abstained": False,
        }
    return out


def _http_post_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def call_upstream_backend(
    cfg: dict[str, Any],
    state: str,
    questions: dict[str, dict[str, Any]],
    images: list[tuple[str, bytes]] | None = None,
) -> dict[str, Any]:
    backend = cfg["backend"]
    model = cfg["model"]
    timeout = float(cfg.get("timeout_sec", UPSTREAM_TIMEOUT_SEC))

    if backend == "deterministic-test":
        return evaluate_deterministic_test(state, questions)

    if backend == "gemini-decisions":
        key = cfg.get("gemini_api_key") or ""
        if not key:
            raise RuntimeError("GEMINI_API_KEY_MISSING: set GEMINI_API_KEY in ~/.antigravity-agi/secrets.env")
        url, body = build_gemini_request(model, state, questions, images=images)
        parsed = _http_post_json(f"{url}?key={key}", body, {}, timeout)
        cands = parsed.get("candidates") or []
        parts = (((cands[0] or {}).get("content") or {}).get("parts") or []) if cands else []
        txt = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
        obj = _extract_json_object(txt)
        return obj.get("answers") if isinstance(obj.get("answers"), dict) else obj

    if backend == "cloudflare-workers-ai":
        acct = cfg.get("cf_account_id") or ""
        tok = cfg.get("cf_api_token") or ""
        if not acct or not tok:
            raise RuntimeError("CF_CREDENTIALS_MISSING: set CF_ACCOUNT_ID and CF_API_TOKEN in ~/.antigravity-agi/secrets.env")
        url, body = build_cloudflare_request(acct, model, state, questions)
        parsed = _http_post_json(url, body, {"Authorization": f"Bearer {tok}"}, timeout)
        result = parsed.get("result") if isinstance(parsed.get("result"), dict) else {}
        txt = str(result.get("response") or "")
        obj = _extract_json_object(txt)
        return obj.get("answers") if isinstance(obj.get("answers"), dict) else obj

    if backend == "deepseek-decisions":
        key = cfg.get("deepseek_api_key") or ""
        if not key:
            raise RuntimeError("DEEPSEEK_API_KEY_MISSING: set DEEPSEEK_API_KEY in ~/.antigravity-agi/secrets.env")
        url, body = build_openai_compat_request("https://api.deepseek.com/chat/completions", model, state, questions)
        parsed = _http_post_json(url, body, {"Authorization": f"Bearer {key}"}, timeout)
        choices = parsed.get("choices") or []
        txt = str((((choices[0] or {}).get("message") or {}).get("content") or "")) if choices else ""
        obj = _extract_json_object(txt)
        return obj.get("answers") if isinstance(obj.get("answers"), dict) else obj

    if backend == "openrouter-sys1":
        key = cfg.get("openrouter_api_key") or ""
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY_MISSING: set OPENROUTER_API_KEY in ~/.antigravity-agi/secrets.env")
        url, body = build_openai_compat_request("https://openrouter.ai/api/v1/chat/completions", model, state, questions)
        headers = {
            "Authorization": f"Bearer {key}",
            "HTTP-Referer": "https://github.com/antigravity-agi/antigravity-agi",
            "X-Title": "Antigravity AGI System One",
        }
        parsed = _http_post_json(url, body, headers, timeout)
        choices = parsed.get("choices") or []
        txt = str((((choices[0] or {}).get("message") or {}).get("content") or "")) if choices else ""
        obj = _extract_json_object(txt)
        return obj.get("answers") if isinstance(obj.get("answers"), dict) else obj

    raise RuntimeError(f"UNSUPPORTED_SYSTEMONE_BACKEND: {backend!r}")


def parse_multipart_request(content_type: str, raw_body: bytes) -> tuple[dict[str, Any], list[tuple[str, bytes]]]:
    msg_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + raw_body
    msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(msg_bytes)
    payload: dict[str, Any] = {}
    images: list[tuple[str, bytes]] = []
    if msg.is_multipart():
        for part in msg.iter_parts():
            cd = part.get("Content-Disposition") or ""
            ct = part.get_content_type() or "application/octet-stream"
            data = part.get_payload(decode=True) or b""
            if 'name="payload"' in cd or 'name="request"' in cd or ct == "application/json":
                try:
                    payload = json.loads(data.decode("utf-8", errors="replace"))
                except json.JSONDecodeError:
                    pass
            elif ct.startswith("image/"):
                images.append((ct, data))
    return payload, images


class SystemOneProxyState:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.started_at = time.time()
        self.lock = threading.Lock()
        self.cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self.requests_served = 0
        self.cache_hits = 0

    def cache_get(self, key: str) -> dict[str, Any] | None:
        now = time.time()
        with self.lock:
            entry = self.cache.get(key)
            if not entry:
                return None
            ts, val = entry
            if (now - ts) > CACHE_TTL_SEC:
                self.cache.pop(key, None)
                return None
            self.cache.move_to_end(key)
            self.cache_hits += 1
            return val

    def cache_put(self, key: str, val: dict[str, Any]) -> None:
        with self.lock:
            self.cache[key] = (time.time(), val)
            self.cache.move_to_end(key)
            while len(self.cache) > CACHE_MAX:
                self.cache.popitem(last=False)


def make_handler(proxy_state: SystemOneProxyState):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Quiet stdout unless SYSTEMONE_VERBOSE=1
            if os.environ.get("SYSTEMONE_VERBOSE") == "1":
                sys.stderr.write(f"[systemone] {fmt % args}\n")

        def _send_json(self, status: int, obj: dict[str, Any]) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            if self.path.rstrip("/") in {"/health", ""}:
                cfg = proxy_state.cfg
                banned = check_banned_vendor(cfg["backend"], cfg["model"])
                if banned:
                    self._send_json(403, {"ok": False, "code": "SYSTEMONE_CLAUDE_BANNED", "detail": banned})
                    return
                key_ok = (
                    cfg["backend"] == "deterministic-test"
                    or (cfg["backend"] == "gemini-decisions" and bool(cfg.get("gemini_api_key")))
                    or (cfg["backend"] == "cloudflare-workers-ai" and bool(cfg.get("cf_account_id")) and bool(cfg.get("cf_api_token")))
                    or (cfg["backend"] == "deepseek-decisions" and bool(cfg.get("deepseek_api_key")))
                    or (cfg["backend"] == "openrouter-sys1" and bool(cfg.get("openrouter_api_key")))
                )
                self._send_json(200, {
                    "ok": True,
                    "status": "ok",
                    "service": "antigravity-agi-systemone-proxy",
                    "backend": cfg["backend"],
                    "model": cfg["model"],
                    "credentials_configured": key_ok,
                    "ready": key_ok,
                    "uptime_sec": round(time.time() - proxy_state.started_at, 1),
                    "requests_served": proxy_state.requests_served,
                    "cache_hits": proxy_state.cache_hits,
                })
                return
            self._send_json(404, {"ok": False, "error": "NOT_FOUND"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path.rstrip("/") != "/v1/systemone":
                self._send_json(404, {"ok": False, "error": "NOT_FOUND"})
                return
            t0 = time.perf_counter()
            clen = int(self.headers.get("Content-Length") or "0")
            if clen <= 0 or clen > 20 * 1024 * 1024:
                self._send_json(400, {"ok": False, "error": "BAD_CONTENT_LENGTH"})
                return
            raw_body = self.rfile.read(clen)
            ctype = (self.headers.get("Content-Type") or "").lower()
            images: list[tuple[str, bytes]] = []
            if "multipart/form-data" in ctype:
                req_obj, images = parse_multipart_request(self.headers.get("Content-Type") or "", raw_body)
            else:
                try:
                    req_obj = json.loads(raw_body.decode("utf-8", errors="replace"))
                except json.JSONDecodeError:
                    self._send_json(400, {"ok": False, "error": "BAD_JSON"})
                    return

            if not isinstance(req_obj, dict) or not isinstance(req_obj.get("questions"), dict):
                self._send_json(400, {"ok": False, "error": "MISSING_QUESTIONS_DICT"})
                return

            cfg = proxy_state.cfg
            req_model = str(req_obj.get("model") or "")
            banned = check_banned_vendor(cfg["backend"], cfg["model"], req_model)
            if banned:
                self._send_json(403, {"ok": False, "code": "SYSTEMONE_CLAUDE_BANNED", "detail": banned})
                return

            state_txt = str(req_obj.get("state") or "")[:STATE_CHAR_CLAMP]
            questions = req_obj["questions"]
            if not questions:
                self._send_json(200, {"ok": True, "backend": cfg["backend"], "model": cfg["model"], "answers": {}, "latency_ms": 0.0})
                return

            # Cache strictly on text-only requests
            cache_key = ""
            if not images:
                canonical = json.dumps({"b": cfg["backend"], "m": cfg["model"], "s": state_txt, "q": questions}, sort_keys=True)
                cache_key = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                cached = proxy_state.cache_get(cache_key)
                if cached is not None:
                    proxy_state.requests_served += 1
                    self._send_json(200, {**cached, "cached": True, "latency_ms": round((time.perf_counter() - t0) * 1000, 2)})
                    return

            try:
                raw_answers = call_upstream_backend(cfg, state_txt, questions, images=images)
                norm = normalize_answers(questions, raw_answers if isinstance(raw_answers, dict) else {})
                resp_obj = {
                    "ok": True,
                    "backend": cfg["backend"],
                    "model": cfg["model"],
                    "answers": norm,
                    "cached": False,
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                }
                if cache_key:
                    proxy_state.cache_put(cache_key, resp_obj)
                proxy_state.requests_served += 1
                self._send_json(200, resp_obj)
            except Exception as exc:
                self._send_json(503, {
                    "ok": False,
                    "code": "SYSTEMONE_BACKEND_UNAVAILABLE",
                    "backend": cfg["backend"],
                    "detail": f"{type(exc).__name__}: {exc}",
                })

    return Handler


def create_server(cfg: dict[str, Any] | None = None) -> tuple[http.server.ThreadingHTTPServer, SystemOneProxyState]:
    c = cfg or load_runtime_config()
    banned = check_banned_vendor(c["backend"], c["model"])
    if banned:
        raise ValueError(banned)
    pstate = SystemOneProxyState(c)
    httpd = http.server.ThreadingHTTPServer((c["host"], int(c["port"])), make_handler(pstate))
    httpd.daemon_threads = True
    return httpd, pstate


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity AGI System One Decisions API Proxy (:8090)")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--backend", default=None)
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    cfg = load_runtime_config()
    if args.host:
        cfg["host"] = args.host
    if args.port:
        cfg["port"] = args.port
    if args.backend:
        cfg["backend"] = args.backend.strip().lower()
        if not args.model:
            cfg["model"] = DEFAULT_MODELS.get(cfg["backend"], cfg["model"])
    if args.model:
        cfg["model"] = args.model.strip()

    try:
        httpd, _ = create_server(cfg)
    except ValueError as exc:
        print(json.dumps({"ok": False, "code": "SYSTEMONE_CLAUDE_BANNED", "detail": str(exc)}), file=sys.stderr)
        return 2

    def _stop(_sig: int, _frame: Any) -> None:
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    print(
        json.dumps({
            "ok": True,
            "listening": f"http://{cfg['host']}:{cfg['port']}",
            "backend": cfg["backend"],
            "model": cfg["model"],
        }),
        flush=True,
    )
    httpd.serve_forever()
    httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

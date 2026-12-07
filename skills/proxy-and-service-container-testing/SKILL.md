---
name: proxy-and-service-container-testing
description: "Live runtime testing v2.0 for local HTTP proxies, auth-enforcing sidecar gateways, and host-to-container service bridges — including Lock 5 System One :8090 fault-injection proxy (systemone_fault_proxy.py: delay 9s + HTTP 503 contention drills), :8420/:8421 TencentDB, :30835 hook-cortex, and Antigravity sidecar 401 token-forwarding gateways."
---

# Proxy & Host-Service Container Testing (`v2.0` — Including Lock 5 `:8090` Fault Proxy)

> Consolidates host-service bridge verification, sidecar 401-gateway proofs, and **Lock 5 (`systemone_fault_proxy.py`)** deterministic latency/outage fault injection inside `bwrap`.

## 1. Host-to-Container Service Reachability Matrix

| Service | Host Bind | Inside `bwrap` (`agy_container_test`) | Inside `docker` | Mandatory Health Probe |
|---|---|---|---|---|
| System One Judge (`imajev-4b`) | `127.0.0.1:8090` | `AGY_SYSTEMONE_URL=http://127.0.0.1:<proxyPort>/v1/systemone` (via Lock 5 fault proxy) or `:8090` | `http://172.17.0.1:8090/v1/systemone` | `curl -sf http://127.0.0.1:8090/health` |
| Lock 5 Fault Proxy Control | `127.0.0.1:<ephemeral>` | `AGY_CT_FAULT_PROXY_URL=http://127.0.0.1:<proxyPort>/__fault` | Host bridge port | `curl -sf "$AGY_CT_FAULT_PROXY_URL"` |
| TencentDB Memory API | `127.0.0.1:8420` | `http://127.0.0.1:8420` | `http://172.17.0.1:8420` | `curl -sf http://127.0.0.1:8420/health` |
| Hook Cortex Sidecar | `127.0.0.1:30835` | `http://127.0.0.1:30835` | `http://172.17.0.1:30835` | `GET /api/lifecycle` (strict 401 without token) |

---

## 2. Lock 5 — Deterministic `:8090` Contention & Outage Fault Injection (`systemone_fault_proxy.py`)

Never claim a System One (`:8090`) hook degrades safely without injecting real contention inside `bwrap`:
1. Enable `"enable_fault_proxy": true` in the deck spec JSON. `core.mjs` spawns `tools/agy-container-test/systemone_fault_proxy.py` on an ephemeral loopback port and injects `AGY_SYSTEMONE_URL` + `AGY_CT_FAULT_PROXY_URL` into `bwrap`.
2. **Test BOTH fault modes inside live `bwrap` cards:**
   - **Latency Spike (`delay`):** `POST /__fault` with `{"mode": "delay", "delay_sec": 9.0, "count": 1}` → verify client hits its bounded timeout (~`6000ms`), refuses fail-closed (`L1_DETERMINISTIC_FALLBACK:UNAVAILABLE:TimeoutError`) on deterministic violations, and triggers `stop_reviewer` Bug `#49` `0.65` Stage-0 escalation (NEVER silent `0.35 STAGE1_ONLY` drop!).
   - **Hard Outage (`http_503`):** `POST /__fault` with `{"mode": "http_503", "count": 1}` → verify immediate fail-closed `L1_DETERMINISTIC_FALLBACK` deny with zero silent fail-open.
3. **Auto-Reset & Clean Teardown:** Confirm `GET /__fault` reports `faults_injected >= 1` and resets to `mode="normal"` after `count` requests; confirm `core.mjs` terminates `faultProxyPid` on `stop` (`LEAKED_AGY_CT_PROCS == 0`).

---

## 3. Mandatory 5-Axis Proxy Test Matrix (General Gateways & Sidecars)

1. **Auth Boundary (Positive + Negative):** Missing/bad token → `401 Unauthorized`; valid token / `?token=` bridge → `200 OK` + `Cache-Control: no-store`.
2. **Route & Credential Isolation:** Free/public routes never poison paid credential pools; sandbox proxies never write to host `~/.gemini/config/` or host SQLite DBs.
3. **Upstream Error & `Retry-After` Hygiene:** Strip/bound absurd upstream `retry-after` headers (`> 300s`); timeout/5xx degrades predictably with a named SQLite token (never silent hang).
4. **Live Container End-to-End Proxy Proof:** Issue probes FROM INSIDE `bwrap` via real headed `agy` turns so loopback + headers + hook consumer code agree on the exact wire contract.
5. **Cross-Origin Iframe Sidecar Proof:** Run `verify_sidecar_plugin.py` behind a strict 401-enforcing gateway inside a cross-origin iframe, verify zero console/network errors, and inspect opened PNG screenshots via `read_file`.

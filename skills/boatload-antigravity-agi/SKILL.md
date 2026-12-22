# `boatload-antigravity-agi` — Hybrid Local-Brain / Cloud-Muscle Skill

- **Skill Name:** `boatload-antigravity-agi`
- **Scope:** Remote-cloud-only (Google Antigravity Remote Agents Ubuntu VM, e.g. `devbox` / user `antigravity`).
- **Purpose:** Idempotently wires any ad-hoc or project-scoped Remote Agent cloud VM (`agy-cloud-agents`) into `leviathan-devops/antigravity-agi` CLIs/skills/tools plus the operator's live physical workstation Brain-1 (`:8420`), System One (`:8090`), allowlisted `/exec`, and bidirectional `/intercom/*` via `$LOCAL_BRIDGE_URL`.

> **STRICT REMOTE-ONLY GUARD:** Never run this procedure on the operator's physical workstation (`LeviathanLocal` or whenever `$HOME/JARVIS_WORKSPACE/Antigravity/repos` exists).

## Step 1 — Environment Guard & Hybrid Mode Auto-Detection

```bash
if [[ -d "$HOME/JARVIS_WORKSPACE/Antigravity/repos" || "$(hostname)" == "LeviathanLocal" ]]; then
  echo "ABORT: Physical workstation detected — boatload-antigravity-agi is remote-cloud-only."
  exit 1
fi
echo "USER=$USER HOST=$(hostname) LOCAL_BRIDGE_URL=${LOCAL_BRIDGE_URL:-UNSET}"
```

- **Hybrid Live-Brain Mode (`$LOCAL_BRIDGE_URL` is set — PREFERRED):**
  - Antigravity's outbound HTTPS proxy injects `Authorization: Bearer ...` automatically via **Settings → Environments → Network secret (`LOCAL_BRIDGE_TOKEN`)** scoped to the bridge hostname. The raw token never enters the VM environment.
  - **NEVER** echo, print, or ask the operator to paste raw tokens or API keys in chat.
  - Zero System One provider keys (`GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, etc.) are needed inside the cloud VM because `127.0.0.1:8090` forwards to `$LOCAL_BRIDGE_URL/systemone`.
- **Standalone Offline Fallback (`$LOCAL_BRIDGE_URL` is unset):**
  - Falls back cleanly to `install.sh --brain1-mode lite-sqlite` with ephemeral VM-local SQLite storage.

## Step 2 — Idempotent Bootstrap (`install.sh --skip-services` + Loopback Forwarders)

1. **Fast skip check:** If `curl -fsS http://127.0.0.1:8420/health`, `curl -fsS http://127.0.0.1:8090/health`, and `command -v agy-intercom-remote` all pass, skip straight to **Step 3**.
2. If `/home/antigravity/env-setup.sh` exists (attached via Remote Project `agy-cloud-agents`), execute `bash /home/antigravity/env-setup.sh`.
3. Otherwise clone/update `https://github.com/leviathan-devops/antigravity-agi` into `$HOME/.antigravity-agi/repo` and run:
   ```bash
   bash "$HOME/.antigravity-agi/repo/install.sh" \
     --workspace "$HOME" \
     --brain1-mode lite-sqlite \
     --skip-services \
     --skip-upstream
   ```
4. Ensure `~/.local/bin/agy-cloud-loopback` is running (`127.0.0.1:8420 -> $LOCAL_BRIDGE_URL/brain1` and `127.0.0.1:8090 -> $LOCAL_BRIDGE_URL/systemone`, always sending `User-Agent: antigravity-cloud-bridge/1.0` and honoring `HTTPS_PROXY`).
5. Ensure `~/.bashrc` exports `PATH="$HOME/.local/bin:$HOME/.bun/bin:$PATH"`.

## Step 3 — Live Verification & Workstation Check-In

```bash
curl -fsS http://127.0.0.1:8420/health
curl -fsS http://127.0.0.1:8090/health
agy-intercom-remote selftest --session-id "${REMOTE_SESSION_INTERCOM_ID:-agy-cloud:$(hostname):$$}"
```

## Cloud Runtime Caveats
- Each top-level Remote conversation gets its own ephemeral `4 vCPU / 15.6 GiB RAM / ~98 GiB disk` CPU-only VM. Persist code via git branches/PRs and persistent memory via `127.0.0.1:8420` (live workstation Brain-1).
- Local desktop `stdio` MCP servers and hook plugins do not attach into Google's cloud host UI harness; invoke CLIs (`theatricality-gate`, `agy-checkpoint`, `agy-intercom-remote`, `paragon-ctl`) and HTTP endpoints (`:8420`, `:8090`, `$LOCAL_BRIDGE_URL`) directly.
- Never request or execute headless `agy -p` / `agy --print` on the workstation; coordinate local headed agents over `agy-intercom-remote send --to local-primary:b5cbc206-1e4b-4f77-aa03-d6b4b837d6c6 "..."`.

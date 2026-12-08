# AGENT_BOOTSTRAP — Extended Platform & Troubleshooting Companion

> The primary self-contained 5-Phase Agent-to-Agent Installation Protocol lives in [`README.md`](./README.md).
> Use this companion for OS-specific edge cases (`macOS Apple Silicon/Intel`, `Linux`, `WSL2`, `Docker`, and offline environments) and advanced post-install checks.

## 1. Platform Matrix

| Platform | Service Manager | Brain 1 (`:8420`) | Container Testing (`agy-container-test`) | Agent Computer (`agent-computer`) |
| :--- | :--- | :--- | :--- | :--- |
| **macOS (Apple Silicon / Intel)** | `~/Library/LaunchAgents/com.antigravity-agi.*.plist` (auto `nohup` fallback) | Zero-Docker `lite-sqlite` (default) OR Docker Desktop / OrbStack | Docker backend + native Lock-19 `hotseat_probe_runner.py` & `testing_lifecycle_ledger.py` | Docker virtual desktop (`docker compose --profile agent-computer-macos up -d`) |
| **Linux (Desktop / Server)** | `~/.config/systemd/user/antigravity-agi-*.service` (auto `setsid` fallback) | Zero-Docker `lite-sqlite` (default) OR Docker `tdai-memory-core` | Native `bwrap` / `openshell` / Docker | Native nested Weston / Xvfb (`zero focus-steal`) |
| **WSL2 (Windows)** | Direct `setsid` fallback (or `systemd` when enabled in `/etc/wsl.conf`) | Zero-Docker `lite-sqlite` (default) OR Docker Desktop WSL2 backend | Native `bwrap` or Docker | Native Xvfb or Docker virtual desktop |

## 2. Optional Native Binaries (Best-Effort During Phase 3)
- **Ripwire (fast AST callgraph):**
  ```bash
  RIPWIRE_REPO=redhat-et/ripwire RIPWIRE_INSTALL_YES=1 bash "$HOME/.antigravity-agi/repo/tools/ripwire-mcp/install_ripwire.sh"
  ```
- **Graphify MCP (codebase knowledge graph):**
  ```bash
  uv tool install graphifyy
  ```
- **Ars Umbris `au-engine` (optional Rust daemon for Brain 2):**
  ```bash
  git clone https://github.com/arsumbris/au-engine.git "$HOME/.antigravity-agi/src/au-engine"
  cargo build --release --manifest-path "$HOME/.antigravity-agi/src/au-engine/Cargo.toml"
  cp "$HOME/.antigravity-agi/src/au-engine/target/release/au" "$HOME/.local/bin/au"
  ```
- **Optional Full Docker Stack (Brain 1 TencentDB MemoryCore + OpenGrok + macOS Agent Computer):**
  ```bash
  docker compose -f "$HOME/.antigravity-agi/docker/docker-compose.yml" up -d tdai-memory-core
  # Optional OpenGrok:
  docker compose -f "$HOME/.antigravity-agi/docker/docker-compose.yml" --profile opengrok up -d opengrok
  # Optional macOS virtual desktop for agent-computer:
  docker compose -f "$HOME/.antigravity-agi/docker/docker-compose.yml" --profile agent-computer-macos up -d agent-computer-desktop
  ```

## 3. Troubleshooting `doctor.py` Failures
- **`runtime:mcp_handshakes` shows `No module named 'mcp'`:** Re-run `install.sh` without `--skip-venv` (or manually install: `"$HOME/.antigravity-agi/venv/bin/pip" install mcp pyyaml`).
- **`live:systemone_health` fails:** Check `~/.antigravity-agi/logs/systemone.err.log`. If port `8090` is already occupied by another process, re-run `install.sh --systemone-port 8095`.
- **`live:systemone_health` shows `credentials_configured: false`:** The user skipped pasting a System One key in Phase 2. Remind them gently to paste their `GEMINI_API_KEY` (or Cloudflare/DeepSeek/OpenRouter key) into `~/.antigravity-agi/secrets.env` and restart the helper.
- **`live:brain1_health` fails:** Check `~/.antigravity-agi/logs/brain1.err.log`. If port `8420` is occupied, re-run `install.sh --brain1-port 8425`.
- **Re-running `install.sh` is 100% idempotent:** It never overwrites existing `~/.antigravity-agi/secrets.env`, existing `tdai-identity.json`, or existing user data in `~/.antigravity-agi/data/`.

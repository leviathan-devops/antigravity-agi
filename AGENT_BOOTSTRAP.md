# AGENT_BOOTSTRAP — Extended Platform, System One & Troubleshooting Companion (`v1.1.0`)

> The primary self-contained 5-Phase Agent-to-Agent Installation Protocol lives in [`README.md`](./README.md).
> Use this companion for OS-specific edge cases (`macOS Apple Silicon/Intel`, `Linux`, `WSL2`, `Docker`), System One provider details, JESL/Aether boilerplate verification, and troubleshooting.

## 1. Empty-Shell Guarantee

Every database and knowledge store initializes **100% empty** on the target machine via `brains/init_brains.py`:
- **Brain-1 (`brain1-lite.sqlite` / MemoryCore):** `0` agents, `0` memories, `0` facts; fresh per-device `tdai-identity.json` UUIDs + `tdai-admin.key` (`chmod 600`). Every Antigravity chat session auto-provisions its own isolated agent and live-syncs renames from Desktop annotations.
- **EpochSeal v6.3:** Clean `epochseal_config.json` (`enableSemanticaV7: false`); session checkpoints/notes/dreams populate organically from the user's own chats.
- **Brain-2 (Ars Umbris):** Empty `~/.antigravity-agi/data/knowledge-graphs/` + `au-mailbox/`.
- **Brain-3 (JARVIS / Threads):** Empty 8-table `threads/store.sqlite` (`0` threads, `0` entries, `THREADS_HARNESS_TAG=AGY`).
- **Brain-4 (Semantica):** Empty `_registry.json` (`projects: {}`) & `_invariants_index.json`.
- **Plane-5 (Graphify / Ripwire):** Empty `codebase-graphs/` root.

## 2. System One Decision & Extraction Backends (`127.0.0.1:8090`)

| Backend Flag | Upstream Endpoint | Default Model | Credentials in `~/.antigravity-agi/secrets.env` |
| :--- | :--- | :--- | :--- |
| `gemini-decisions` **(Default)** | `POST https://generativelanguage.googleapis.com/v1beta/decisions` | `gemini-decision-1` | `GEMINI_API_KEY` |
| `cloudflare-clef` *(alias: `cloudflare-workers-ai`)* | `POST .../accounts/{CF_ACCOUNT_ID}/ai/run/@cf/cloudflare/clef-2` (+ `/v1/extract` -> `@cf/cloudflare/clairic`) | `@cf/cloudflare/clef-2` *(also `clef`, `clef-flash`, `clef-omni`, `typesafe/jev`)* | `CF_ACCOUNT_ID` + `CF_API_TOKEN` |
| `typesafe-jev` | `POST https://api.typesafe.ai/v1/systemone` | `jev-latest` | `TYPESAFE_API_KEY` |
| `deepseek-decisions` | `POST https://api.deepseek.com/chat/completions` | `deepseek-chat` | `DEEPSEEK_API_KEY` |
| `openrouter-sys1` | `POST https://openrouter.ai/api/v1/chat/completions` | `google/gemini-2.5-flash-lite` | `OPENROUTER_API_KEY` |
| `deterministic-test` | Offline zero-network calibrated test classifier | `deterministic-sys1-v1` | None (CI/sandbox only) |

## 3. Platform Matrix

| Platform | Service Manager | Brain 1 (`:8420`) | Container Testing (`agy-container-test` v3.4 + Lock 20) | Agent Computer (`agent-computer`) |
| :--- | :--- | :--- | :--- | :--- |
| **macOS (Apple Silicon / Intel)** | `~/Library/LaunchAgents/com.antigravity-agi.*.plist` (auto `nohup` fallback) | Zero-Docker `lite-sqlite` (default) OR Docker Desktop / OrbStack | Docker backend + native `theatricality-gate`, `hotseat_probe_runner.py`, `testing_lifecycle_ledger.py` | Docker virtual desktop (`docker compose --profile agent-computer-macos up -d`) |
| **Linux (Desktop / Server)** | `~/.config/systemd/user/antigravity-agi-*.service` (auto `setsid` fallback) | Zero-Docker `lite-sqlite` (default) OR Docker `tdai-memory-core` | Native `bwrap` / `openshell` / Docker + `theatricality-gate` | Native nested Weston / Xvfb (`zero focus-steal`) |
| **WSL2 (Windows)** | Direct `setsid` fallback (or `systemd` when enabled in `/etc/wsl.conf`) | Zero-Docker `lite-sqlite` (default) OR Docker Desktop WSL2 backend | Native `bwrap` or Docker + `theatricality-gate` | Native Xvfb or Docker virtual desktop |

## 4. Upstream Companion Plugins & Native Binaries

`install.sh` automatically clones & enables:
- `https://github.com/WhiteBr1ck/agy-powertools`
- `https://github.com/obra/superpowers`
- `https://github.com/INK-Q/agy-fast`
*(Pass `--skip-upstream` in air-gapped / offline environments.)*

Optional native binaries (best-effort during Phase 3):
- **Ripgrep (`rg`, `https://github.com/BurntSushi/ripgrep`):** `brew install ripgrep` (macOS) or `sudo apt install -y ripgrep` (Debian/Ubuntu)
- **Ripwire (AST callgraph):**
  ```bash
  RIPWIRE_REPO=redhat-et/ripwire RIPWIRE_INSTALL_YES=1 bash "$HOME/.antigravity-agi/repo/tools/ripwire-mcp/install_ripwire.sh"
  ```
- **Graphify MCP:** `uv tool install graphifyy`
- **Ars Umbris `au-engine` (optional Rust daemon for Brain 2):**
  ```bash
  git clone https://github.com/arsumbris/au-engine.git "$HOME/.antigravity-agi/src/au-engine"
  cargo build --release --manifest-path "$HOME/.antigravity-agi/src/au-engine/Cargo.toml"
  cp "$HOME/.antigravity-agi/src/au-engine/target/release/au" "$HOME/.local/bin/au"
  ```
- **Optional Full Docker Stack (Brain 1 TencentDB MemoryCore + OpenGrok + macOS Agent Computer):**
  ```bash
  docker compose -f "$HOME/.antigravity-agi/docker/docker-compose.yml" up -d tdai-memory-core
  docker compose -f "$HOME/.antigravity-agi/docker/docker-compose.yml" --profile opengrok up -d opengrok
  docker compose -f "$HOME/.antigravity-agi/docker/docker-compose.yml" --profile agent-computer-macos up -d agent-computer-desktop
  ```

## 5. JESL & Aether Agents Smoke Test

Verify your bundled JESL Judge Card boilerplate against live System One (`:8090`):
```bash
python3 "$HOME/.antigravity-agi/boilerplates/jesl-judge-card/run_jesl_card.py" \
  --card "$HOME/.antigravity-agi/boilerplates/jesl-judge-card/example_gate_card.json" \
  --state "Executed pytest: 24 passed, exit code 0. Live verification passed with zero stubs or skipped gates. Ready to ship."
```
And verify Lock 20 Theatricality Gate CLI:
```bash
theatricality-gate --help
```

## 6. Troubleshooting `doctor.py` Failures
- **`runtime:mcp_handshakes` shows `No module named 'mcp'`:** Re-run `install.sh` without `--skip-venv` (or manually install: `"$HOME/.antigravity-agi/venv/bin/pip" install "mcp>=1.2,<2" pyyaml`).
- **`live:systemone_health` fails:** Check `~/.antigravity-agi/logs/systemone.err.log`. If port `8090` is occupied, re-run `install.sh --systemone-port 8095`.
- **`live:systemone_health` shows `credentials_configured: false`:** The user skipped pasting a System One key in Phase 2. Remind them gently to add their `GEMINI_API_KEY` (or Cloudflare `CF_ACCOUNT_ID` + `CF_API_TOKEN`, or `TYPESAFE_API_KEY`) into `~/.antigravity-agi/secrets.env` and restart the helper.
- **`live:brain1_health` fails:** Check `~/.antigravity-agi/logs/brain1.err.log`. If port `8420` is occupied, re-run `install.sh --brain1-port 8425`.
- **Re-running `install.sh` is 100% idempotent:** It never overwrites existing `~/.antigravity-agi/secrets.env`, existing `tdai-identity.json`, or existing user data in `~/.antigravity-agi/data/`.

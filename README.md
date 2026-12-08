# Antigravity AGI

Turn any fresh, vanilla **Google Antigravity** runtime (on your Google Gemini coding plan) into a full production engineering OS — featuring infinite-horizon compaction memory (`EpochSeal v6.2.3 Pure-V6`), a 5-Plane Multi-Brain memory & anti-regression immune system, headless **System One Paragon decision kernels (`:8090`)**, isolated container testing (`agy-container-test` v3.4), zero-focus-steal virtual desktop automation (`agent-computer`), and **62 universal engineering skills**.

> **100% Native Google / Gemini Antigravity Stack.** All agentic coding runs natively on Gemini inside Antigravity. Any API key you provide is used **strictly and exclusively** for the headless **System One decision classifier (`127.0.0.1:8090 /v1/systemone`)** (default: **Gemini Decisions API**, with optional Cloudflare Workers AI, DeepSeek, or local NVIDIA GPU support).

---

## For Humans — Install in 10 Seconds (Zero Tech Skills Needed)

You do **not** need to open a terminal, edit files, or know what any of these tools are.

1. Open a fresh **Antigravity** chat on your Mac, Linux, or WSL2 computer.
2. Paste this exact sentence:

```text
Install https://github.com/leviathan-devops/antigravity-agi
```

3. Answer the 2–3 simple plain-English questions Antigravity asks you.
4. Close and reopen Antigravity once when it says **"All done!"**

---

<!-- AGENT-TO-AGENT INSTALLATION SPECIFICATION -->
## For Antigravity Agents — Complete Self-Contained Installation Protocol

> **If a human user pointed you at this repository and asked you to install it, YOU are the installer.**
> Follow Phases 1–5 below autonomously, in exact order. Assume the human is completely non-technical: **never** ask them to run shell commands, edit JSON, or explain terms like "MCP", "WAL", "JESL", "daemon", "venv", or "launchd". (Extended OS/troubleshooting edge cases live in [`AGENT_BOOTSTRAP.md`](./AGENT_BOOTSTRAP.md).)

### Architecture & Target Disk Map (How Everything Wires Together)

```text
~/.gemini/config/                        <-- Antigravity native runtime home
├── AGENTS.md                            <-- Principal Engineering OS doctrine (rendered for this user)
├── GEMINI.md                            <-- 5-Plane Multi-Brain & runtime routing (rendered for this user)
├── config.json                          <-- Enables all 13 plugins (`plugins.<slug>.enabled=true`) + 7 sidecars
├── mcp_config.json                      <-- Registers all 10 global MCP servers using managed venv/node paths
├── tdai-identity.json                   <-- Fresh unique per-device local UUIDs + key (chmod 600)
├── state/epochseal_config.json          <-- Pure-V6 lock (`enableSemanticaV7: false`)
├── plugins/ (13 Lock-1 standalone)      <-- epochseal-continuity, epochseal-hook-cortex, tencentdb-memory,
│                                            tencentdb-studio, antigravity-swe-core, antigravity-sttgf,
│                                            semantica-common-sense, semantica-studio, ars-umbris-studio,
│                                            jarvis-cortex, graphify-studio, antigravity-intercom, container-terminal
└── skills/  (62 universal skills)       <-- Multi-Brain, Container/Host Testing, Computer Use, Blueprints, Ship

~/.antigravity-agi/                      <-- Managed runtime & user-specific config
├── config.json                          <-- Device-specific paths, System One backend/port, Brain-1 mode/port
├── secrets.env                          <-- System One decision API key ONLY (chmod 600, NEVER committed)
├── venv/                                <-- Auto-created Python venv (`mcp>=1.2,<2` FastMCP + `PyYAML`) if needed
├── systemone/systemone_api_proxy.py     <-- Local :8090 /health & /v1/systemone Decisions API proxy (stdlib)
├── brains/                              <-- init_brains.py + zero-Docker brain1_lite_server.py (:8420)
├── tools/                               <-- agy-container-test v3.4, agent-computer, antigravity-ui, spec-audit, ripwire, opengrok
├── backups/<timestamp>/                 <-- Automatic backup of pre-existing ~/.gemini/config files
├── doctor.py                            <-- Mechanical verifier (configs + Lock-1 + 6/6 hooks + 11/11 MCPs + live HTTP)
└── data/                                <-- Clean BLANK 5-Brain storage (zero personal rows/nodes/edges)
    ├── brain1-lite.sqlite               <-- Brain 1 Hot RAM (zero-Docker mode)
    ├── knowledge-graphs/ & au-mailbox/  <-- Brain 2 Ars Umbris blank canon root
    ├── threads/store.sqlite             <-- Brain 3 Threads blank 8-table schema (0 rows)
    ├── context-graphs/                  <-- Brain 4 Semantica blank _registry.json & _invariants_index.json
    └── codebase-graphs/                 <-- Plane 5 Codebase Graph snapshots

~/.local/bin/                            <-- Core CLIs: agy-checkpoint, paragon-ctl, agy-threads,
                                             graphify_snapshot_ctl.py, verify-sidecar-plugin
```

---

### Phase 1 — Silent Device Probe & Clone (Run Autonomously Before Asking Anything)

Inspect the user's machine silently and clone/update the repo to `~/.antigravity-agi/repo`:

```bash
export PATH="$HOME/.bun/bin:$HOME/.local/bin:$PATH"
uname -s && uname -m
for tool in git python3 node bun uv cargo brew docker bwrap systemctl launchctl; do
  printf "%-10s %s\n" "$tool" "$(command -v "$tool" 2>/dev/null || echo MISSING)"
done
ls -la "$HOME/.gemini/config" 2>/dev/null || echo "NO_EXISTING_GEMINI_CONFIG"

if [ -d "$HOME/.antigravity-agi/repo/.git" ]; then
  git -C "$HOME/.antigravity-agi/repo" pull --ff-only
else
  mkdir -p "$HOME/.antigravity-agi"
  git clone https://github.com/leviathan-devops/antigravity-agi.git "$HOME/.antigravity-agi/repo"
fi
```

---

### Phase 2 — Plain-English User Interview (Ask ONLY 2–3 Simple Questions!)

*(Skip questions whose answers the user already gave in their prompt.)* Ask in warm, everyday language using `ask_question`:

1. **Where do you keep your projects?**
   - `(Recommended) Default folder (~/Workspace)`
   - `My current open workspace folder`
   - `A different folder I'll type`
2. **Helper key for Antigravity's fast background memory & safety checks:**
   Explain in one sentence: *"Your main coding brain already runs on your Google Gemini plan inside Antigravity. For instant background memory and safety checks, it uses a tiny helper decision key."*
   - `(Recommended) Google Gemini API key (free/included at aistudio.google.com/apikey -> backend: gemini-decisions)`
   - `Cloudflare Workers AI (backend: cloudflare-workers-ai)`
   - `DeepSeek API (backend: deepseek-decisions)`
   - `OpenRouter fast decision models (backend: openrouter-sys1)`
   - `Skip for now — install everything and I'll add the key later`
3. *(Ask ONLY if `docker` was detected in Phase 1 — otherwise silently pick zero-Docker `lite-sqlite`!)*
   **Memory storage style:**
   - `(Recommended) Built-in zero-Docker mode (instant, lightweight -> --brain1-mode lite-sqlite)`
   - `Full Docker mode (--brain1-mode docker)`

If the user pastes a System One API key, save it strictly into `~/.antigravity-agi/secrets.env` with `chmod 600` (never echo the key back in chat and never commit it!):

```bash
mkdir -p "$HOME/.antigravity-agi"
cat > "$HOME/.antigravity-agi/secrets.env" <<'EOF'
GEMINI_API_KEY=<USER_KEY>
EOF
chmod 600 "$HOME/.antigravity-agi/secrets.env"
```
*(For Cloudflare set `CF_ACCOUNT_ID` + `CF_API_TOKEN`; for DeepSeek set `DEEPSEEK_API_KEY`; for OpenRouter set `OPENROUTER_API_KEY`.)*

---

### Phase 3 — Prerequisites & Automated Installation (`install.sh`)

1. **Install missing lightweight prerequisites only if Phase 1 showed `MISSING`:**
   - **macOS (`Darwin`):** `brew install python node` (if missing); `curl -fsSL https://bun.sh/install | bash` (if `bun` missing).
   - **Linux/WSL2:** ensure `python3`, `node`, and `bun` (`curl -fsSL https://bun.sh/install | bash`) exist.
   - **Note:** `install.sh` **automatically** detects whether `python3` has `mcp>=1.2,<2` (FastMCP v1) + `PyYAML`; if not, it creates `~/.antigravity-agi/venv` and installs `"mcp>=1.2,<2"` + `pyyaml` cleanly for all Python MCP servers!
2. **Run the idempotent installer:**
   ```bash
   bash "$HOME/.antigravity-agi/repo/install.sh" \
     --workspace "<USER_WORKSPACE>" \
     --systemone-backend "<CHOSEN_BACKEND>" \
     --brain1-mode "<lite-sqlite_or_docker>"
   ```
   What `install.sh` automatically performs:
   - Safely backs up pre-existing `~/.gemini/config/{AGENTS.md,GEMINI.md,config.json,mcp_config.json}` into `~/.antigravity-agi/backups/<timestamp>/`.
   - Creates `~/.antigravity-agi/venv` with `mcp` + `pyyaml` if system `python3` lacks them.
   - Copies all **13 Lock-1 custom plugins**, **62 universal skills**, **6 standalone tools** (`agy-container-test` v3.4, `agent-computer`, `antigravity-ui`, `spec-audit`, `ripwire-mcp`, `opengrok-mcp`), **5 CLIs** (`~/.local/bin/`), `systemone/`, and `brains/`.
   - Renders user/device-specific `AGENTS.md`, `GEMINI.md`, merges `mcp_config.json`, and merges Antigravity's native `config.json` (`plugins.<slug>.enabled = true` for all 13 plugins + `sidecars.<panel>.enabled = true` for all 7 sidecars, preserving all existing user settings).
   - Runs `brains/init_brains.py` to initialize clean **blank** schemas (`0` personal rows/nodes/edges) across all 5 Brains + `enableSemanticaV7: false` lock.
   - Registers OS auto-start services (`~/Library/LaunchAgents/com.antigravity-agi.*.plist` on macOS; `~/.config/systemd/user/antigravity-agi-*.service` on Linux) AND verifies real HTTP `/health` on `:8090` and `:8420`, falling back cleanly to direct background launch if `launchctl`/`systemctl` cannot bind in containers or WSL2.
   - Automatically invokes `doctor.py` at the end.
3. **Optional Codebase Graph Tools (best-effort, non-blocking):**
   - `ripwire`: `RIPWIRE_REPO=redhat-et/ripwire RIPWIRE_INSTALL_YES=1 bash "$HOME/.antigravity-agi/repo/tools/ripwire-mcp/install_ripwire.sh"`
   - `graphify-mcp`: `uv tool install graphifyy` (if `uv` is installed)
   - Ensure `$HOME/.local/bin` is on `PATH` in `~/.zshrc` (macOS) or `~/.bashrc` (Linux).

---

### Phase 4 — Mechanical Live Self-Verification & Auto-Heal (`doctor.py`)

Run `python3 "$HOME/.antigravity-agi/doctor.py"` and inspect the JSON verdict. It mechanically verifies:
- `config:AGENTS.md`, `config:GEMINI.md`, `config:config.json` (`13/13` plugins + `7/7` sidecars enabled), `config:mcp_config.json`
- `plugins:all_13_present` + `plugins:lock1_isolation` (`5/5` hook plugins AST-isolated)
- `tools:core_bundle` (`6/6`), `skills:production_set` (`62` skills), `epochseal:pure_v6_lock` (`enableSemanticaV7=false`)
- All 5 Blank Brains (`brain1:identity_file`, `brain2:arsumbris_blank_root`, `brain3:threads_sqlite` `integrity_check=ok`, `brain4:semantica_blank_registry`, `plane5:codebase_graphs_root`)
- **`runtime:hooks_smoke`**: actually executes all **6/6** hook plugins with a real stdin payload (`0` tracebacks / `ModuleNotFoundError`)
- **`runtime:mcp_handshakes`**: actually sends a real JSON-RPC 2.0 `initialize` handshake to all **11/11** core Python & Node MCP servers
- **`live:systemone_health`**, **`live:systemone_decision_roundtrip`** (when credentials/test backend active), and **`live:brain1_health`**

If any check reports `"ok": false`, inspect `~/.antigravity-agi/logs/{systemone,brain1}.err.log`, fix the issue immediately, and re-run `doctor.py` until **`"verdict": "DOCTOR_ALL_PASS"` (`"failure_count": 0`)**.

---

### Phase 5 — Plain-English Welcome Note (Hand Back to the Human)

Once `doctor.py` passes `100%`, give the human a short, warm, jargon-free message:
1. Confirm everything installed and passed all checks (and their old settings were safely backed up).
2. Tell them the **one** step left: **close and reopen Antigravity once** to activate all upgrades.
3. Summarize in 5 simple bullets what their upgraded Antigravity now does:
   - Remembers decisions, files, and open work seamlessly across huge multi-hour projects.
   - Keeps organized, clean per-project build logs, memory banks, and knowledge graphs.
   - Guards working code against accidental regressions by remembering *why* key choices were made.
   - Tests changes inside real isolated sandboxes before claiming anything is finished.
   - Can visually verify apps and automate a clean virtual desktop without stealing your mouse or screen.

---

## Rollback / Uninstall Anytime

```bash
bash ~/.antigravity-agi/repo/uninstall.sh
```
Stops the local helper services and restores your original backed-up `~/.gemini/config/` files while keeping your personal data folder safe.

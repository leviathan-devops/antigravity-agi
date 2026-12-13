# Antigravity AGI (`v1.1.0`)

Turn any fresh, vanilla **Google Antigravity** runtime (on your Google Gemini coding plan) into a full production engineering OS — featuring infinite-horizon compaction memory (**EpochSeal v6.3 Real 46/46 MiMo-Code ACP Continuity**), the **5-Plane Multi-Brain Memory System**, headless **System One Decision Kernels (`:8090` — Gemini Decisions API `gemini-decision-1` default, Cloudflare Workers AI `Clef 2` + `Clairic`, TypeSafe `Jev`)**, **Lock 20 Mechanical Theatricality Gate (`theatricality-gate`)**, **JESL & Aether Agents runnable boilerplates**, isolated container testing (`agy-container-test` v3.4), zero-focus-steal virtual desktop automation (`agent-computer`), **Antigravity UI / Computer Use (`antigravity-ui`)**, and **69 universal engineering skills**.

> **100% Native Google / Gemini Antigravity Stack.** All agentic coding runs natively on Gemini inside Antigravity. Any API key you provide is used **strictly and exclusively** for headless **System One decision & extraction kernels (`127.0.0.1:8090`)** — **zero output tokens**, pure calibrated probabilities.
>
> **EMPTY-SHELL GUARANTEE (Zero Personal Data):** Every database and graph (`Brain-1 / MemoryCore / TDAI`, `EpochSeal`, `Brain-2 / Ars Umbris`, `Brain-3 / JARVIS / Threads`, `Brain-4 / Semantica`, `Plane-5 / Graphify`) ships **100% empty** — schema-only shells initialized fresh on your device with freshly generated local UUIDs. The ONLY pre-populated artifacts in this repository are `AGENTS.md`, `GEMINI.md`, the production plugins, skills, tools, and JESL/Aether boilerplates. Nothing experimental (`STTGF`, `SCS`, `Psychoscript`) is included.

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
> Follow Phases 1–5 below autonomously, in exact order. Assume the human is completely non-technical: **never** ask them to run shell commands, edit JSON, or explain terms like "MCP", "WAL", "JESL", "ACP", "daemon", "venv", or "launchd". (Extended OS/troubleshooting edge cases live in [`AGENT_BOOTSTRAP.md`](./AGENT_BOOTSTRAP.md).)

### Architecture & Target Disk Map (How Everything Wires Together)

```text
~/.gemini/config/                        <-- Antigravity native runtime home
├── AGENTS.md                            <-- Principal Engineering OS doctrine (rendered for this user)
├── GEMINI.md                            <-- 5-Plane Multi-Brain, System One & JESL/Aether routing
├── config.json                          <-- Enables all 11 core plugins + 3 upstream companions + 7 sidecars
├── mcp_config.json                      <-- Registers all 10 global MCP servers using managed venv/node paths
├── tdai-identity.json                   <-- Fresh unique per-device local UUIDs + key (chmod 600)
├── state/epochseal_config.json          <-- Pure-V6 lock (`enableSemanticaV7: false`)
├── plugins/
│   ├── (11 Lock-1 core plugins)         <-- epochseal-continuity (v6.3: 46/46 MiMo-Code + 3 ACP agents),
│   │                                        epochseal-hook-cortex (v8.0), tencentdb-memory (per-session + rename sync),
│   │                                        tencentdb-studio, antigravity-swe-core (v8.0 Paragon), semantica-studio,
│   │                                        ars-umbris-studio (Obsidian Dark Mode), jarvis-cortex (harness watermarks),
│   │                                        graphify-studio, antigravity-intercom (v3.1), container-terminal
│   └── (3 auto-cloned upstream plugins) <-- agy-powertools (WhiteBr1ck/agy-powertools),
│                                            superpowers (obra/superpowers), agy-fast (INK-Q/agy-fast)
└── skills/  (69 universal skills)       <-- Theatricality Audit, Code-Search Triad, JESL, Aether Agents,
                                             TypeSafe System One, Multi-Brain, Container/Host Testing, Computer Use

~/.antigravity-agi/                      <-- Managed runtime & user-specific config
├── config.json                          <-- Device-specific paths, System One backend/port, Brain-1 mode/port
├── secrets.env                          <-- System One decision API key ONLY (chmod 600, NEVER committed)
├── venv/                                <-- Auto-created Python venv (`mcp>=1.2,<2` FastMCP + `PyYAML`) if needed
├── systemone/systemone_api_proxy.py     <-- Local :8090 /health, /v1/systemone, /v1/extract (Clairic) proxy
├── brains/                              <-- init_brains.py + zero-Docker brain1_lite_server.py (:8420)
├── boilerplates/                        <-- First-class runnable architectures:
│   ├── aether-circuit-board/            <-- Aether-Circuit-Board-Edition v1.0 (Effect-TS JESL + 38 nodes + Aether Agents)
│   └── jesl-judge-card/                 <-- Zero-dep 3-Layer System One JESL Judge Card runner (:8090)
├── tools/                               <-- agy-container-test v3.4 (incl. Lock 20 theatricality_gate.py),
│                                            agent-computer, antigravity-ui, spec-audit, ripwire-mcp, opengrok-mcp
├── backups/<timestamp>/                 <-- Automatic backup of pre-existing ~/.gemini/config files
├── doctor.py                            <-- Mechanical verifier (11 plugins + Lock-1 + 4/4 hooks + 11/11 MCPs + live HTTP)
└── data/                                <-- 100% EMPTY SHELL 5-Brain storage (zero preloaded personal data)
    ├── brain1-lite.sqlite               <-- Brain 1 Hot RAM (zero-Docker mode, empty schema)
    ├── knowledge-graphs/ & au-mailbox/  <-- Brain 2 Ars Umbris empty canon root
    ├── threads/store.sqlite             <-- Brain 3 JARVIS Threads empty 8-table schema (0 rows, `(AGY)` watermark)
    ├── context-graphs/                  <-- Brain 4 Semantica empty `_registry.json` & `_invariants_index.json`
    └── codebase-graphs/                 <-- Plane 5 Codebase Graph snapshots (empty root)

~/.local/bin/                            <-- Core CLIs: theatricality-gate, agy-checkpoint, paragon-ctl,
                                             agy-threads, graphify_snapshot_ctl.py, verify-sidecar-plugin
```

---

### Live Production Ecosystem (Auto-Installed & Recommended Upstream Repos)

| Companion | Upstream Repo | How Installed |
| :--- | :--- | :--- |
| **`agy-powertools`** | `https://github.com/WhiteBr1ck/agy-powertools` | Auto-cloned & enabled by `install.sh` |
| **`superpowers`** | `https://github.com/obra/superpowers` | Auto-cloned & enabled by `install.sh` |
| **`agy-fast`** | `https://github.com/INK-Q/agy-fast` | Auto-cloned & enabled by `install.sh` |
| **`ripgrep` (`rg`)** | `https://github.com/BurntSushi/ripgrep` | System package (`brew install ripgrep` / `apt install ripgrep`) |
| **Marketplace Plugins** | `context7`, `chrome-devtools-plugin`, `egm`, `cloudflare`, `gemini-api` | Optional 1-click install from Antigravity Marketplace |

---

### Phase 1 — Silent Device Probe & Clone (Run Autonomously Before Asking Anything)

Inspect the user's machine silently and clone/update the repo to `~/.antigravity-agi/repo`:

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.bun/bin:$HOME/.local/bin:$PATH"
uname -s && uname -m
for tool in git python3 node bun rg uv cargo brew docker bwrap systemctl launchctl; do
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

### Phase 2 — Plain-English User Interview & Guided Gemini API Key Setup (Noob-Proof!)

*(Skip questions whose answers the user already gave in their prompt.)* Ask in warm, everyday language — assume the user has **zero technical background**:

1. **Where do you keep your projects?**
   - `(Recommended) Default folder (~/Workspace)`
   - `My current open workspace folder`
   - `A different folder I'll type`
2. **Walk them step-by-step through getting their free Google Gemini API key for the Decisions API (`gemini-decision-1`):**
   Explain in plain English:
   > *"Your main Antigravity coding brain already runs on your Google Gemini plan. To power instant background memory, safety, and quality checks (System One Decisions API — zero waitlist, free tier available), you just need one quick Google AI Studio API key:*
   > *1. Open **https://aistudio.google.com/apikey** in your browser and sign in with your Google account.*
   > *2. Click the **"Create API key"** button (pick any project or let it create one).*
   > *3. Click **Copy** and paste the key right here in chat.*
   > *(Or tell me if you prefer Cloudflare Workers AI Clef/Clairic, TypeSafe Jev, DeepSeek, or want to skip the key for now.)"*
3. *(Ask ONLY if `docker` was detected in Phase 1 — otherwise silently pick zero-Docker `lite-sqlite`! On Linux cloud VMs / containers / macOS, `lite-sqlite` works immediately with zero Docker setup.)*
   **Memory storage style:**
   - `(Recommended) Built-in zero-Docker mode (instant, lightweight -> --brain1-mode lite-sqlite)`
   - `Full Docker mode (--brain1-mode docker)`

The moment the user pastes their System One API key, save it strictly into `~/.antigravity-agi/secrets.env` with `chmod 600` (NEVER echo the key back in chat and NEVER commit it!):

```bash
mkdir -p "$HOME/.antigravity-agi"
cat > "$HOME/.antigravity-agi/secrets.env" <<'EOF'
GEMINI_API_KEY=<USER_KEY>
EOF
chmod 600 "$HOME/.antigravity-agi/secrets.env"
```
*(For Cloudflare Clef/Clairic set `CF_ACCOUNT_ID` + `CF_API_TOKEN` with `--systemone-backend cloudflare-clef`; for TypeSafe Jev set `TYPESAFE_API_KEY` with `--systemone-backend typesafe-jev`; for DeepSeek set `DEEPSEEK_API_KEY`; for OpenRouter set `OPENROUTER_API_KEY`.)*

> **Mandatory Live Key Proof:** After running `install.sh` in Phase 3, confirm that `doctor.py` reports BOTH `"credentials_configured": true` AND `"live:systemone_decision_roundtrip": {"ok": true}` (which sends a real live test decision to `gemini-decision-1` / the chosen provider). If the key fails (typo or disabled API), tell the human in one friendly sentence and help them paste a fresh key before saying "All done!"

---

### Phase 3 — Prerequisites & Automated Installation (`install.sh`)

1. **Install missing lightweight prerequisites only if Phase 1 showed `MISSING`:**
   - **macOS (`Darwin`):** `brew install python node ripgrep` (if missing); `curl -fsSL https://bun.sh/install | bash` (if `bun` missing).
   - **Linux/WSL2:** ensure `python3`, `node`, `rg` (`ripgrep`), and `bun` exist.
   - `install.sh` **automatically** creates `~/.antigravity-agi/venv` with `"mcp>=1.2,<2"` + `pyyaml` if system `python3` lacks them, and rewrites installed plugin MCP configs to use it.
2. **Run the idempotent installer:**
   ```bash
   bash "$HOME/.antigravity-agi/repo/install.sh" \
     --workspace "<USER_WORKSPACE>" \
     --systemone-backend "<CHOSEN_BACKEND>" \
     --brain1-mode "<lite-sqlite_or_docker>"
   ```
   What `install.sh` automatically performs:
   - Safely backs up pre-existing `~/.gemini/config/{AGENTS.md,GEMINI.md,config.json,mcp_config.json}` into `~/.antigravity-agi/backups/<timestamp>/`.
   - Installs all **11 Lock-1 production plugins**, auto-clones **3 upstream live companion plugins** (`WhiteBr1ck/agy-powertools`, `obra/superpowers`, `INK-Q/agy-fast`), **69 universal skills**, **JESL & Aether Agents boilerplates**, **6 standalone tools** (incl. Lock 20 `theatricality-gate`), and **6 CLIs** (`~/.local/bin/`).
   - Renders `AGENTS.md`, `GEMINI.md`, merges `mcp_config.json` (with `THREADS_HARNESS_TAG=AGY`), and enables all plugins & 7 sidecars in `config.json`.
   - Initializes **empty-shell** schemas (`0` preloaded personal rows/nodes/edges) across all 5 Brains + `enableSemanticaV7: false` lock.
   - Registers OS auto-start services (`launchd` on macOS; `systemd --user` on Linux) and probes real `/health` on `:8090` and `:8420`.
   - Automatically invokes `doctor.py` at the end.
3. **Optional Codebase Graph Tools (best-effort, non-blocking):**
   - `ripwire`: `RIPWIRE_REPO=redhat-et/ripwire RIPWIRE_INSTALL_YES=1 bash "$HOME/.antigravity-agi/repo/tools/ripwire-mcp/install_ripwire.sh"`
   - `graphify-mcp`: `uv tool install graphifyy` (if `uv` is installed)
   - Ensure `$HOME/.local/bin` is on `PATH` in `~/.zshrc` (macOS) or `~/.bashrc` (Linux).

---

### Phase 4 — Mechanical Live Self-Verification & Auto-Heal (`doctor.py`)

Run `python3 "$HOME/.antigravity-agi/doctor.py"` and inspect the JSON verdict. It mechanically verifies:
- `config:AGENTS.md`, `config:GEMINI.md`, `config:config.json` (`11/11` core plugins + `7/7` sidecars enabled), `config:mcp_config.json`
- `plugins:all_11_present`, `epochseal:v63_native_acp_agents` (`3/3` native ACP agents), `plugins:lock1_isolation` (`3/3` hook plugins AST-isolated)
- `tools:core_bundle` (`8/8` incl. `theatricality_gate.py` & `theatricality_rules_v2.py`), `boilerplates:jesl_and_aether` (`2/2`), `skills:production_set` (`69` skills), `epochseal:pure_v6_lock` (`enableSemanticaV7=false`)
- All 5 Empty-Shell Brains (`brain1:identity_file`, `brain2:arsumbris_blank_root`, `brain3:threads_sqlite` `integrity_check=ok`, `brain4:semantica_blank_registry`, `plane5:codebase_graphs_root`)
- **`runtime:hooks_smoke`**: actually executes all **4/4** hook plugins with a real stdin payload (`0` tracebacks)
- **`runtime:mcp_handshakes`**: actually sends a real JSON-RPC 2.0 `initialize` handshake to all **11/11** core Python & Node MCP servers
- **`live:systemone_health`**, **`live:systemone_decision_roundtrip`**, **`live:brain1_health`**, and **`live:brain1_tdai_client_health`**

If any check reports `"ok": false`, inspect `~/.antigravity-agi/logs/{systemone,brain1}.err.log`, fix the issue immediately, and re-run `doctor.py` until **`"verdict": "DOCTOR_ALL_PASS"` (`"failure_count": 0`)**.

---

### Phase 5 — Plain-English Welcome Note (Hand Back to the Human)

Once `doctor.py` passes `100%`, give the human a short, warm, jargon-free message:
1. Confirm everything installed cleanly with **100% empty personal databases**, passed all verification checks, and safely backed up their previous settings.
2. Tell them the **one** step left: **close and reopen Antigravity once** to activate all upgrades.
3. Summarize in 5 simple bullets what their upgraded Antigravity now does:
   - Remembers decisions, files, and open tasks seamlessly across multi-hour projects via **EpochSeal v6.3**.
   - Gives every chat session its own clean, auto-named memory bank and shared project journal (all initialized blank for your projects).
   - Catches shortcuts, stub code, and unverified claims mechanically via **Lock 20 Theatricality Gate** and **System One** decision checks.
   - Tests changes inside real isolated sandboxes before claiming work is done, and includes runnable **JESL & Aether Agent** blueprints.
   - Can inspect UI screenshots and automate a clean virtual desktop without stealing your mouse or screen.

---

## Rollback / Uninstall Anytime

```bash
bash ~/.antigravity-agi/uninstall.sh
```
Stops the local helper services and restores your original backed-up `~/.gemini/config/` files while keeping your personal data folder safe.

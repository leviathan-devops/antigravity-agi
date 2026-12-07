# AGENT_BOOTSTRAP — Agent-to-Agent Installation Protocol

> **Audience:** A fresh, vanilla **Antigravity** agent (running natively on Google Gemini) whose user just said *"Install https://github.com/leviathan-devops/antigravity-agi"*.
> **Prime Directive ("Mom Test"):** Assume the human has **zero technical background**. Never make them type shell commands, edit config files, or understand developer jargon ("daemon", "MCP", "WAL", "JESL", "SQLite", "systemd", "launchd"). YOU inspect their device, ask 2–3 plain-English multiple-choice questions, configure everything for their exact computer, verify live with `doctor.py`, and hand them a working upgraded Antigravity.

---

## Phase 1 — Silent Device Probe (Run Autonomously Before Asking the User Anything)

Run a single read-only command to discover the user's machine environment:

```bash
uname -s && uname -m
for tool in git python3 node bun uv cargo brew docker bwrap systemctl launchctl; do
  printf "%-10s %s\n" "$tool" "$(command -v "$tool" 2>/dev/null || echo MISSING)"
done
ls -la "$HOME/.gemini/config" 2>/dev/null || echo "NO_EXISTING_GEMINI_CONFIG"
```

Clone this repository locally (or pull if already cloned) into `~/.antigravity-agi/repo`:

```bash
if [ -d "$HOME/.antigravity-agi/repo/.git" ]; then
  git -C "$HOME/.antigravity-agi/repo" pull --ff-only
else
  mkdir -p "$HOME/.antigravity-agi"
  git clone https://github.com/leviathan-devops/antigravity-agi.git "$HOME/.antigravity-agi/repo"
fi
```

---

## Phase 2 — Plain-English User Interview (Ask ONLY 2–3 Simple Questions!)

Use `ask_question` (or plain, friendly prose) with **zero technical jargon**:

1. **Where do you keep your projects?**
   - `(Recommended) Use the default folder (~/Workspace)`
   - `Use my current open folder`
   - `I'll type a different folder`

2. **Quick Brain Setup (for Antigravity's instant safety & memory checks):**
   Explain in ONE plain sentence: *"Antigravity's main coding brain already runs on your Google Gemini plan. For ultra-fast background memory & safety checks, it uses a tiny helper key."*
   - `(Recommended) Use a Google Gemini API key (free or Google AI plan — takes 30 seconds at aistudio.google.com/apikey)`
   - `Use Cloudflare Workers AI`
   - `Use DeepSeek API`
   - `Use OpenRouter (fast decision models only)`
   - `Skip for now (install everything now, add the key later)`

3. *(Only ask if `docker` was detected in Phase 1 — otherwise silently pick zero-Docker `lite-sqlite` mode!)*
   **Memory Storage Mode:**
   - `(Recommended) Built-in lightweight mode (zero Docker needed, instant startup)`
   - `Full Docker mode (uses Docker Desktop / OrbStack)`

If the user chooses an API key option, ask them to paste the key once, and write it directly into `$HOME/.antigravity-agi/secrets.env` with `chmod 600` (NEVER echo the key back in chat and NEVER write it inside any git repo!).

```bash
mkdir -p "$HOME/.antigravity-agi"
cat > "$HOME/.antigravity-agi/secrets.env" <<'EOF'
GEMINI_API_KEY=<USER_PROVIDED_KEY>
EOF
chmod 600 "$HOME/.antigravity-agi/secrets.env"
```
*(For Cloudflare set `CF_ACCOUNT_ID` and `CF_API_TOKEN`; for DeepSeek set `DEEPSEEK_API_KEY`; for OpenRouter set `OPENROUTER_API_KEY`.)*

---

## Phase 3 — Automated Prerequisites & Device-Specific Installation

1. **Install missing lightweight prerequisites cleanly (only if missing in Phase 1):**
   - **macOS (`Darwin`):** If `python3` or `node` is missing and `brew` exists, run `brew install python node`. If `bun` is missing, run `curl -fsSL https://bun.sh/install | bash`.
   - **Linux:** Use system `python3` / `node`; install `bun` if missing (`curl -fsSL https://bun.sh/install | bash`).
   - **Optional Codebase Graph Tools (best-effort, non-blocking):**
     - `ripwire` (AST callgraph): `RIPWIRE_REPO=redhat-et/ripwire RIPWIRE_INSTALL_YES=1 bash "$HOME/.antigravity-agi/repo/tools/ripwire-mcp/install_ripwire.sh"` (if network allows).
     - `graphify-mcp`: `uv tool install graphifyy` (if `uv` is installed).
     - `au-engine` (optional Rust binary for Ars Umbris canon graphs): if `cargo` is installed and user wants Ars Umbris daemon, clone `https://github.com/arsumbris/au-engine.git` into `~/.antigravity-agi/src/au-engine`, run `cargo build --release`, and copy `target/release/au` to `~/.local/bin/au`.
2. **Run the Idempotent Installer (Customized to the User's Answers):**
   ```bash
   bash "$HOME/.antigravity-agi/repo/install.sh" \
     --workspace "<USER_WORKSPACE>" \
     --systemone-backend "<CHOSEN_BACKEND>" \
     --brain1-mode "<lite-sqlite_or_docker>"
   ```
   *(Valid `--systemone-backend` values: `gemini-decisions`, `cloudflare-workers-ai`, `deepseek-decisions`, `openrouter-sys1`. Never configure any banned vendor.)*
3. **If the user has Docker and chose `docker` mode for Brain 1 or macOS `agent-computer`:**
   ```bash
   docker compose -f "$HOME/.antigravity-agi/docker/docker-compose.yml" up -d tdai-memory-core
   ```
4. **Ensure `~/.local/bin` is on the user's shell `PATH`** (append to `~/.zshrc` on macOS or `~/.bashrc` on Linux if not already present so `agy-checkpoint`, `paragon-ctl`, `agy-threads` work anywhere).

---

## Phase 4 — Mechanical Self-Verification & Auto-Heal (`doctor.py`)

Run the mechanical doctor and **read every line of its JSON output**:

```bash
python3 "$HOME/.antigravity-agi/doctor.py"
```

- Every single check MUST show `"ok": true` and `"verdict": "DOCTOR_ALL_PASS"`.
- If `live:systemone_health` or `live:brain1_health` failed to start, inspect `~/.antigravity-agi/logs/{systemone,brain1}.err.log`, fix the root cause (port conflict, missing `python3` path, or LaunchAgent reload), and re-run `doctor.py` until it exits `0` (`DOCTOR_ALL_PASS`)!
- If the user skipped pasting a System One API key in Phase 2, `live:systemone_health` will report `"ok": true, "credentials_configured": false` — tell them gently in Phase 5 where to paste their Gemini API key whenever they're ready.

---

## Phase 5 — Plain-English Welcome Note (Hand Back to the Human)

Once `doctor.py` exits `0` (`DOCTOR_ALL_PASS`), reply to the user in **warm, simple, non-technical language**:

1. Confirm everything installed cleanly and your old settings were safely backed up (and can be undone anytime with one command).
2. Tell them **the one thing left to do**: **close and reopen Antigravity once** so all upgraded abilities turn on.
3. Give them 5 simple bullets of what their Antigravity can now do:
   - **Never loses track on huge projects** (remembers decisions and open tasks across unlimited sessions).
   - **Organizes project knowledge automatically** (keeps a clean memory bank and build journal per project).
   - **Protects working code from accidental regressions** (remembers *why* key choices were made).
   - **Tests changes safely in isolated sandboxes** (verifies things really work before saying they're done).
   - **Can inspect apps visually & work across a clean virtual desktop** without hijacking your mouse or screen.

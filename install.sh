#!/usr/bin/env bash
# Antigravity AGI v1.1.0 — Cross-Platform Idempotent Installer (macOS / Linux / WSL2)
# 100% Native Google Gemini Antigravity Stack · System One Decision Kernels Only · Zero Claude · Empty Shell DBs
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.bun/bin:$HOME/.local/bin:$PATH"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OS_NAME="$(uname -s)"
ARCH_NAME="$(uname -m)"

AGI_HOME="${AGY_AGI_HOME:-$HOME/.antigravity-agi}"
WORKSPACE_DIR="${AGY_WORKSPACE:-$HOME/Workspace}"
DATA_ROOT="${AGY_DATA_ROOT:-$AGI_HOME/data}"
GEMINI_CFG="${AGY_GEMINI_CONFIG:-$HOME/.gemini/config}"
LOCAL_BIN="${AGY_LOCAL_BIN:-$HOME/.local/bin}"

SYS1_BACKEND="${SYSTEMONE_BACKEND:-gemini-decisions}"
SYS1_MODEL="${SYSTEMONE_MODEL:-}"
SYS1_PORT="${SYSTEMONE_PORT:-8090}"
BRAIN1_MODE="${BRAIN1_MODE:-lite-sqlite}"
BRAIN1_PORT="${BRAIN1_PORT:-8420}"

DRY_RUN=0
VERIFY_ONLY=0
START_SERVICES=1
SKIP_VENV=0
SKIP_UPSTREAM=0

usage() {
  cat <<EOF
Usage: bash install.sh [options]

Options:
  --workspace <dir>           User projects directory (default: ~/Workspace)
  --data-root <dir>           Multi-Brain data directory (default: ~/.antigravity-agi/data)
  --gemini-config <dir>       Antigravity config dir (default: ~/.gemini/config)
  --systemone-backend <name>  gemini-decisions (default) | cloudflare-clef | cloudflare-workers-ai | typesafe-jev | deepseek-decisions | openrouter-sys1 | deterministic-test
  --systemone-model <id>      Override System One decision model ID (Claude/Anthropic strictly refused)
  --systemone-port <port>     Local System One proxy port (default: 8090)
  --brain1-mode <mode>        lite-sqlite (zero-Docker default) | docker
  --brain1-port <port>        Local Brain-1 HTTP port (default: 8420)
  --skip-services             Install files & empty-shell schemas without starting background services
  --skip-venv                 Skip creating ~/.antigravity-agi/venv (use system python3)
  --skip-upstream             Skip auto-cloning upstream companion plugins (agy-powertools, superpowers, agy-fast)
  --dry-run                   Print planned actions without writing files
  --verify                    Run doctor.py verification only
  -h, --help                  Show help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workspace) WORKSPACE_DIR="${2:-}"; shift 2 ;;
    --data-root) DATA_ROOT="${2:-}"; shift 2 ;;
    --gemini-config) GEMINI_CFG="${2:-}"; shift 2 ;;
    --systemone-backend) SYS1_BACKEND="${2:-}"; shift 2 ;;
    --systemone-model) SYS1_MODEL="${2:-}"; shift 2 ;;
    --systemone-port) SYS1_PORT="${2:-}"; shift 2 ;;
    --brain1-mode) BRAIN1_MODE="${2:-}"; shift 2 ;;
    --brain1-port) BRAIN1_PORT="${2:-}"; shift 2 ;;
    --skip-services) START_SERVICES=0; shift ;;
    --skip-venv) SKIP_VENV=1; shift ;;
    --skip-upstream) SKIP_UPSTREAM=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --verify) VERIFY_ONLY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

# Hard policy check: Claude / Anthropic permanently refused
if echo "${SYS1_BACKEND} ${SYS1_MODEL}" | grep -iE '(claude|anthropic)' >/dev/null 2>&1; then
  echo "SYSTEMONE_CLAUDE_BANNED: Claude/Anthropic backends or models are permanently prohibited." >&2
  exit 2
fi

if [[ "$VERIFY_ONLY" -eq 1 ]]; then
  exec python3 "$REPO_ROOT/doctor.py" --agi-home "$AGI_HOME" --data-root "$DATA_ROOT" --gemini-config "$GEMINI_CFG" --workspace "$WORKSPACE_DIR"
fi

# Canonicalize backend alias & resolve default model
case "$SYS1_BACKEND" in
  cloudflare-workers-ai|cloudflare|clef) SYS1_BACKEND="cloudflare-clef" ;;
  gemini)                                SYS1_BACKEND="gemini-decisions" ;;
  typesafe|jev)                          SYS1_BACKEND="typesafe-jev" ;;
esac

if [[ -z "$SYS1_MODEL" ]]; then
  case "$SYS1_BACKEND" in
    gemini-decisions)   SYS1_MODEL="gemini-decision-1" ;;
    cloudflare-clef)    SYS1_MODEL="@cf/cloudflare/clef-2" ;;
    typesafe-jev)       SYS1_MODEL="jev-latest" ;;
    deepseek-decisions) SYS1_MODEL="deepseek-chat" ;;
    openrouter-sys1)    SYS1_MODEL="google/gemini-2.5-flash-lite" ;;
    deterministic-test) SYS1_MODEL="deterministic-sys1-v1" ;;
    *) echo "Unsupported --systemone-backend: $SYS1_BACKEND" >&2; exit 2 ;;
  esac
fi

PYTHON_BIN="$(command -v python3 || true)"
NODE_BIN="$(command -v node || true)"
BUN_BIN="$(command -v bun || echo "$HOME/.bun/bin/bun")"
GRAPHIFY_BIN="$(command -v graphify-mcp || echo "$HOME/.local/bin/graphify-mcp")"

if [[ -z "$PYTHON_BIN" ]]; then
  echo "PREREQ_MISSING: python3 is required (install via brew install python3 on macOS or apt install python3 on Linux)." >&2
  exit 2
fi
if [[ -z "$NODE_BIN" ]]; then
  NODE_BIN="/usr/bin/env node"
fi

echo "=== Antigravity AGI Installer (v1.1.0) ==="
echo "  OS / Arch:         ${OS_NAME} / ${ARCH_NAME}"
echo "  AGI Home:          ${AGI_HOME}"
echo "  Workspace Dir:     ${WORKSPACE_DIR}"
echo "  Data Root:         ${DATA_ROOT} (ALL databases & graphs initialized as EMPTY SHELLS)"
echo "  Gemini Config:     ${GEMINI_CFG}"
echo "  System One (:8090): ${SYS1_BACKEND} (${SYS1_MODEL}) on port ${SYS1_PORT}"
echo "  Brain-1 (:8420):   ${BRAIN1_MODE} on port ${BRAIN1_PORT}"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY-RUN] Verified arguments and resolved binaries cleanly; zero files mutated."
  exit 0
fi

# 1. Create clean directory layout & back up existing user configs
TS="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="$AGI_HOME/backups/$TS"
mkdir -p "$AGI_HOME" "$AGI_HOME/tools" "$AGI_HOME/boilerplates" "$AGI_HOME/systemone" "$AGI_HOME/brains" "$AGI_HOME/logs" "$BACKUP_DIR"
mkdir -p "$GEMINI_CFG/plugins" "$GEMINI_CFG/skills" "$GEMINI_CFG/state" "$LOCAL_BIN" "$WORKSPACE_DIR" "$DATA_ROOT"

for f in AGENTS.md GEMINI.md config.json mcp_config.json; do
  if [[ -f "$GEMINI_CFG/$f" ]]; then
    cp -f "$GEMINI_CFG/$f" "$BACKUP_DIR/$f"
  fi
done

# 1b. Resolve Python runtime with `mcp<2` (FastMCP v1) + `yaml` for Python MCP servers
VENV_PYTHON="$PYTHON_BIN"
UV_BIN="$(command -v uv || ([ -x "$HOME/.local/bin/uv" ] && echo "$HOME/.local/bin/uv") || true)"
if [[ "$SKIP_VENV" -eq 0 ]]; then
  if "$PYTHON_BIN" -c "import mcp.server.fastmcp, yaml" >/dev/null 2>&1; then
    VENV_PYTHON="$PYTHON_BIN"
  else
    VENV_DIR="$AGI_HOME/venv"
    if [[ ! -x "$VENV_DIR/bin/python" ]]; then
      echo "Creating managed Python MCP venv at $VENV_DIR..."
      if [[ -n "$UV_BIN" ]]; then
        "$UV_BIN" venv --python "$PYTHON_BIN" "$VENV_DIR" >/dev/null 2>&1 || "$PYTHON_BIN" -m venv "$VENV_DIR"
      else
        "$PYTHON_BIN" -m venv "$VENV_DIR"
      fi
    fi
    if [[ -x "$VENV_DIR/bin/python" ]]; then
      if ! "$VENV_DIR/bin/python" -c "import mcp.server.fastmcp, yaml" >/dev/null 2>&1; then
        echo "Installing mcp<2 (FastMCP) + PyYAML into $VENV_DIR..."
        if [[ -n "$UV_BIN" ]]; then
          "$UV_BIN" pip install --python "$VENV_DIR/bin/python" --quiet "mcp>=1.2,<2" pyyaml || {
            echo "WARNING: uv pip install failed; retrying with python -m pip..." >&2
            "$VENV_DIR/bin/python" -m ensurepip --upgrade >/dev/null 2>&1 || true
            "$VENV_DIR/bin/python" -m pip install --quiet --upgrade "mcp>=1.2,<2" pyyaml
          }
        else
          "$VENV_DIR/bin/python" -m pip install --quiet --upgrade "mcp>=1.2,<2" pyyaml
        fi
      fi
      if "$VENV_DIR/bin/python" -c "import mcp.server.fastmcp, yaml" >/dev/null 2>&1; then
        VENV_PYTHON="$VENV_DIR/bin/python"
      else
        echo "MCP_VENV_FAILED: Failed to install mcp>=1.2,<2 and pyyaml into $VENV_DIR" >&2
        exit 2
      fi
    fi
  fi
fi
echo "  MCP Python:        ${VENV_PYTHON}"

# 2. Copy System One proxy, Brains scripts, Boilerplates, Standalone Tools, Plugins, Skills, and CLIs
copy_tree() {
  local src="$1" dst="$2"
  mkdir -p "$dst"
  if command -v rsync >/dev/null 2>&1; then
    rsync -rlpt --delete --exclude '__pycache__' --exclude '*.pyc' --exclude 'node_modules' --exclude '.git' "$src/" "$dst/"
  else
    rm -rf "$dst"
    mkdir -p "$dst"
    cp -R "$src/." "$dst/"
    find "$dst" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  fi
}

copy_tree "$REPO_ROOT/systemone" "$AGI_HOME/systemone"
copy_tree "$REPO_ROOT/brains" "$AGI_HOME/brains"
copy_tree "$REPO_ROOT/docker" "$AGI_HOME/docker"
copy_tree "$REPO_ROOT/tools" "$AGI_HOME/tools"
if [[ -d "$REPO_ROOT/boilerplates" ]]; then
  copy_tree "$REPO_ROOT/boilerplates" "$AGI_HOME/boilerplates"
fi
cp -f "$REPO_ROOT/doctor.py" "$AGI_HOME/doctor.py"
cp -f "$REPO_ROOT/uninstall.sh" "$AGI_HOME/uninstall.sh"
chmod +x "$AGI_HOME/doctor.py" "$AGI_HOME/uninstall.sh" "$AGI_HOME/systemone/systemone_api_proxy.py" "$AGI_HOME/brains/init_brains.py" "$AGI_HOME/brains/brain1_lite_server.py"
chmod +x "$AGI_HOME/tools/ripwire-mcp/ripwire_mcp_wrapper.sh" "$AGI_HOME/tools/agent-computer/computer" "$AGI_HOME/tools/agy-container-test/theatricality_gate.py" "$AGI_HOME/boilerplates/jesl-judge-card/run_jesl_card.py" 2>/dev/null || true

# Copy all 11 Lock-1 production custom plugins (preserving unrelated user plugins)
for pdir in "$REPO_ROOT/plugins/"*; do
  [[ -d "$pdir" ]] || continue
  pname="$(basename "$pdir")"
  copy_tree "$pdir" "$GEMINI_CFG/plugins/$pname"
done

# Point installed plugin-bundled Python MCP configs at resolved VENV_PYTHON so fresh macOS/Linux machines work immediately
python3 - "$GEMINI_CFG/plugins" "$VENV_PYTHON" <<'PY'
import json, sys
from pathlib import Path

plugs_root = Path(sys.argv[1])
venv_py = sys.argv[2]
for mp in plugs_root.glob("*/mcp_config.json"):
    try:
        obj = json.loads(mp.read_text(encoding="utf-8"))
        changed = False
        for spec in (obj.get("mcpServers") or {}).values():
            if isinstance(spec, dict) and spec.get("command") == "python3":
                spec["command"] = venv_py
                changed = True
        if changed:
            mp.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass
PY

# 2b. Optionally clone/update actively used live upstream companion plugins (agy-powertools, superpowers, agy-fast)
INSTALLED_UPSTREAM=()
if [[ "$SKIP_UPSTREAM" -eq 0 ]] && command -v git >/dev/null 2>&1; then
  echo "=== Syncing Live Upstream Companion Plugins (agy-powertools, superpowers, agy-fast) ==="
  while IFS=$'\t' read -r uslug urepo; do
    [[ -n "$uslug" && -n "$urepo" ]] || continue
    udst="$GEMINI_CFG/plugins/$uslug"
    if [[ -d "$udst/.git" ]]; then
      if git -C "$udst" pull --ff-only >/dev/null 2>&1; then
        echo "  Updated upstream plugin: $uslug"
        INSTALLED_UPSTREAM+=("$uslug")
      else
        echo "  WARNING: Could not fast-forward $uslug (keeping existing local copy)" >&2
        INSTALLED_UPSTREAM+=("$uslug")
      fi
    elif [[ -d "$udst" ]]; then
      echo "  Preserved existing plugin: $uslug"
      INSTALLED_UPSTREAM+=("$uslug")
    else
      if git clone --depth 1 "$urepo" "$udst" >/dev/null 2>&1; then
        echo "  Installed upstream plugin: $uslug ($urepo)"
        INSTALLED_UPSTREAM+=("$uslug")
      else
        echo "  WARNING: Offline or unreachable cloning $uslug ($urepo) — install later via git clone" >&2
      fi
    fi
  done < <(python3 -c '
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
for item in (d.get("upstreamPlugins") or []):
    print(item["slug"] + "\t" + item["repo"])
' "$REPO_ROOT/config/plugins_enable.json")
fi

# Copy all curated universal production skills (preserving any user custom skills)
for sdir in "$REPO_ROOT/skills/"*; do
  [[ -d "$sdir" ]] || continue
  sname="$(basename "$sdir")"
  copy_tree "$sdir" "$GEMINI_CFG/skills/$sname"
done

# Copy core CLIs into ~/.local/bin (incl. theatricality-gate)
for cli in "$REPO_ROOT/bin/"*; do
  [[ -f "$cli" ]] || continue
  cname="$(basename "$cli")"
  cp -f "$cli" "$LOCAL_BIN/$cname"
  chmod +x "$LOCAL_BIN/$cname"
done

# 3. Write user-local config.json & 0600 secrets.env template (never overwrites existing secrets)
python3 - "$AGI_HOME" "$WORKSPACE_DIR" "$DATA_ROOT" "$GEMINI_CFG" "$SYS1_BACKEND" "$SYS1_MODEL" "$SYS1_PORT" "$BRAIN1_MODE" "$BRAIN1_PORT" "$VENV_PYTHON" <<'PY'
import json, os, sys
from pathlib import Path

agi_home, ws, data_root, gcfg, s1_be, s1_mod, s1_port, b1_mode, b1_port, venv_py = sys.argv[1:11]
cfg_path = Path(agi_home) / "config.json"
cfg = {
    "schema": "antigravity-agi.user-config.v1",
    "workspace_dir": ws,
    "data_root": data_root,
    "gemini_config_dir": gcfg,
    "mcp_python": venv_py,
    "systemone": {
        "backend": s1_be,
        "model": s1_mod,
        "extract_model": "@cf/cloudflare/clairic",
        "host": "127.0.0.1",
        "port": int(s1_port),
        "timeout_sec": 12.0,
    },
    "brain1": {
        "mode": b1_mode,
        "host": "127.0.0.1",
        "port": int(b1_port),
    },
    "container_testing": {"backend": "auto"},
    "agent_computer": {"mode": "auto"},
}
cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

sec_path = Path(agi_home) / "secrets.env"
if not sec_path.exists():
    sec_path.write_text(
        "# Local System One Decision Kernel API Keys (chmod 600 — NEVER commit!)\n"
        "# Only ONE backend key is needed depending on your chosen System One provider:\n"
        "# Default (Google Gemini Decisions API — model gemini-decision-1):\n"
        "# GEMINI_API_KEY=\n"
        "# Cloudflare Workers AI (Clef 2 decision model + Clairic extraction model):\n"
        "# CF_ACCOUNT_ID=\n"
        "# CF_API_TOKEN=\n"
        "# Direct TypeSafe AI (Jev System One model):\n"
        "# TYPESAFE_API_KEY=\n"
        "# Optional classifiers:\n"
        "# DEEPSEEK_API_KEY=\n"
        "# OPENROUTER_API_KEY=\n",
        encoding="utf-8",
    )
    os.chmod(sec_path, 0o600)
PY

# 4. Render AGENTS.md, GEMINI.md, merge mcp_config.json, and merge REAL Antigravity config.json schema (plugins + sidecars)
UPSTREAM_CSV="$(IFS=,; echo "${INSTALLED_UPSTREAM[*]:-}")"
python3 - "$REPO_ROOT" "$AGI_HOME" "$WORKSPACE_DIR" "$DATA_ROOT" "$GEMINI_CFG" "$PYTHON_BIN" "$VENV_PYTHON" "$NODE_BIN" "$BUN_BIN" "$GRAPHIFY_BIN" "$UPSTREAM_CSV" <<'PY'
import json, sys, uuid
from pathlib import Path

repo = Path(sys.argv[1])
agi_home = Path(sys.argv[2])
ws = sys.argv[3]
data_root = sys.argv[4]
gcfg = Path(sys.argv[5])
py_bin, venv_py, node_bin, bun_bin, graphify_bin, upstream_csv = sys.argv[6:12]
upstream_installed = [x for x in upstream_csv.split(",") if x]

repls = {
    "{{HOME}}": str(Path.home()),
    "{{AGY_AGI_HOME}}": str(agi_home),
    "{{AGY_WORKSPACE}}": ws,
    "{{AGY_DATA_ROOT}}": data_root,
    "{{PLUGINS_DIR}}": str(gcfg / "plugins"),
    "{{TOOLS_DIR}}": str(agi_home / "tools"),
    "{{PYTHON_BIN}}": py_bin,
    "{{VENV_PYTHON}}": venv_py,
    "{{NODE_BIN}}": node_bin,
    "{{BUN_BIN}}": bun_bin,
    "{{GRAPHIFY_BIN}}": graphify_bin,
}

def render(src: Path) -> str:
    txt = src.read_text(encoding="utf-8")
    for k, v in repls.items():
        txt = txt.replace(k, v)
    return txt

(gcfg / "AGENTS.md").write_text(render(repo / "config/AGENTS.md.tmpl"), encoding="utf-8")
(gcfg / "GEMINI.md").write_text(render(repo / "config/GEMINI.md.tmpl"), encoding="utf-8")

# Merge mcp_config.json safely (preserving user's existing MCP servers)
new_mcp = json.loads(render(repo / "config/mcp_config.json.tmpl"))
mcp_path = gcfg / "mcp_config.json"
existing_mcp = {}
if mcp_path.is_file():
    try:
        existing_mcp = json.loads(mcp_path.read_text(encoding="utf-8"))
    except Exception:
        existing_mcp = {}
merged_servers = dict(existing_mcp.get("mcpServers") or {})
merged_servers.update(new_mcp.get("mcpServers") or {})
existing_mcp["mcpServers"] = merged_servers
mcp_path.write_text(json.dumps(existing_mcp, indent=2) + "\n", encoding="utf-8")

# Merge REAL Antigravity config.json schema: `plugins: {slug: {enabled: true}}` + `sidecars: {slug/panel: {enabled: true, schemaVersion: 1}}`
enable_spec = json.loads((repo / "config/plugins_enable.json").read_text(encoding="utf-8"))
cfg_path = gcfg / "config.json"
cur_cfg = {}
if cfg_path.is_file():
    try:
        cur_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        cur_cfg = {}

plugins_map = cur_cfg.get("plugins")
if not isinstance(plugins_map, dict):
    plugins_map = {}
for slug in list(enable_spec.get("plugins") or []) + upstream_installed:
    entry = plugins_map.get(slug) if isinstance(plugins_map.get(slug), dict) else {}
    entry["enabled"] = True
    plugins_map[slug] = entry
cur_cfg["plugins"] = plugins_map

sidecars_map = cur_cfg.get("sidecars")
if not isinstance(sidecars_map, dict):
    sidecars_map = {}
for sc_key in enable_spec.get("sidecars") or []:
    sc = sidecars_map.get(sc_key) if isinstance(sidecars_map.get(sc_key), dict) else {}
    sc.setdefault("projectId", str(uuid.uuid4()))
    sc.setdefault("resolvedPermissions", {})
    sc["schemaVersion"] = 1
    sc["enabled"] = True
    sidecars_map[sc_key] = sc
cur_cfg["sidecars"] = sidecars_map
cfg_path.write_text(json.dumps(cur_cfg, indent=2) + "\n", encoding="utf-8")
PY

# 5. Initialize all 5 Multi-Brain substrates CLEAN & BLANK (EMPTY SHELLS — schema only, zero personal data)
python3 "$AGI_HOME/brains/init_brains.py" \
  --data-root "$DATA_ROOT" \
  --gemini-config "$GEMINI_CFG" \
  --workspace "$WORKSPACE_DIR" \
  --brain1-port "$BRAIN1_PORT" \
  --brain1-mode "$BRAIN1_MODE" \
  --systemone-port "$SYS1_PORT"

# 6. Install OS service definitions (macOS launchd / Linux systemd --user) & start local services with real /health check
if [[ "$OS_NAME" == "Darwin" ]]; then
  LA_DIR="$HOME/Library/LaunchAgents"
  mkdir -p "$LA_DIR"
  cat > "$LA_DIR/com.antigravity-agi.systemone.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.antigravity-agi.systemone</string>
  <key>ProgramArguments</key><array>
    <string>${PYTHON_BIN}</string>
    <string>${AGI_HOME}/systemone/systemone_api_proxy.py</string>
  </array>
  <key>EnvironmentVariables</key><dict>
    <key>AGY_AGI_HOME</key><string>${AGI_HOME}</string>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:${HOME}/.bun/bin:${HOME}/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>${AGI_HOME}/logs/systemone.log</string>
  <key>StandardErrorPath</key><string>${AGI_HOME}/logs/systemone.err.log</string>
</dict></plist>
PLIST
  if [[ "$BRAIN1_MODE" == "lite-sqlite" ]]; then
    cat > "$LA_DIR/com.antigravity-agi.brain1.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.antigravity-agi.brain1</string>
  <key>ProgramArguments</key><array>
    <string>${PYTHON_BIN}</string>
    <string>${AGI_HOME}/brains/brain1_lite_server.py</string>
    <string>--port</string><string>${BRAIN1_PORT}</string>
    <string>--db</string><string>${DATA_ROOT}/brain1-lite.sqlite</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>${AGI_HOME}/logs/brain1.log</string>
  <key>StandardErrorPath</key><string>${AGI_HOME}/logs/brain1.err.log</string>
</dict></plist>
PLIST
  fi
  if [[ "$START_SERVICES" -eq 1 ]]; then
    launchctl unload "$LA_DIR/com.antigravity-agi.systemone.plist" 2>/dev/null || true
    launchctl load "$LA_DIR/com.antigravity-agi.systemone.plist" 2>/dev/null || true
    if [[ "$BRAIN1_MODE" == "lite-sqlite" ]]; then
      launchctl unload "$LA_DIR/com.antigravity-agi.brain1.plist" 2>/dev/null || true
      launchctl load "$LA_DIR/com.antigravity-agi.brain1.plist" 2>/dev/null || true
    fi
    sleep 1
    if ! "$PYTHON_BIN" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${SYS1_PORT}/health', timeout=0.5)" >/dev/null 2>&1; then
      AGY_AGI_HOME="$AGI_HOME" nohup "$PYTHON_BIN" "$AGI_HOME/systemone/systemone_api_proxy.py" </dev/null >"$AGI_HOME/logs/systemone.log" 2>"$AGI_HOME/logs/systemone.err.log" &
      echo $! > "$AGI_HOME/systemone.pid"
    fi
    if [[ "$BRAIN1_MODE" == "lite-sqlite" ]] && ! "$PYTHON_BIN" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${BRAIN1_PORT}/health', timeout=0.5)" >/dev/null 2>&1; then
      nohup "$PYTHON_BIN" "$AGI_HOME/brains/brain1_lite_server.py" --port "$BRAIN1_PORT" --db "$DATA_ROOT/brain1-lite.sqlite" </dev/null >"$AGI_HOME/logs/brain1.log" 2>"$AGI_HOME/logs/brain1.err.log" &
      echo $! > "$AGI_HOME/brain1.pid"
    fi
  fi
else
  SD_DIR="$HOME/.config/systemd/user"
  mkdir -p "$SD_DIR"
  cat > "$SD_DIR/antigravity-agi-systemone.service" <<UNIT
[Unit]
Description=Antigravity AGI System One Decisions API Proxy (:8090)
After=network-online.target

[Service]
Type=simple
Environment=AGY_AGI_HOME=${AGI_HOME}
ExecStart=${PYTHON_BIN} ${AGI_HOME}/systemone/systemone_api_proxy.py
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
UNIT
  if [[ "$BRAIN1_MODE" == "lite-sqlite" ]]; then
    cat > "$SD_DIR/antigravity-agi-brain1.service" <<UNIT
[Unit]
Description=Antigravity AGI Zero-Docker Brain-1 SQLite Server (:8420)
After=network.target

[Service]
Type=simple
ExecStart=${PYTHON_BIN} ${AGI_HOME}/brains/brain1_lite_server.py --port ${BRAIN1_PORT} --db ${DATA_ROOT}/brain1-lite.sqlite
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
UNIT
  fi
  if [[ "$START_SERVICES" -eq 1 ]]; then
    if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
      systemctl --user daemon-reload 2>/dev/null || true
      systemctl --user enable --now antigravity-agi-systemone.service 2>/dev/null || true
      if [[ "$BRAIN1_MODE" == "lite-sqlite" ]]; then
        systemctl --user enable --now antigravity-agi-brain1.service 2>/dev/null || true
      fi
      sleep 1
    fi
    if ! "$PYTHON_BIN" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${SYS1_PORT}/health', timeout=0.5)" >/dev/null 2>&1; then
      AGY_AGI_HOME="$AGI_HOME" setsid "$PYTHON_BIN" "$AGI_HOME/systemone/systemone_api_proxy.py" </dev/null >"$AGI_HOME/logs/systemone.log" 2>"$AGI_HOME/logs/systemone.err.log" &
      echo $! > "$AGI_HOME/systemone.pid"
    fi
    if [[ "$BRAIN1_MODE" == "lite-sqlite" ]] && ! "$PYTHON_BIN" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${BRAIN1_PORT}/health', timeout=0.5)" >/dev/null 2>&1; then
      setsid "$PYTHON_BIN" "$AGI_HOME/brains/brain1_lite_server.py" --port "$BRAIN1_PORT" --db "$DATA_ROOT/brain1-lite.sqlite" </dev/null >"$AGI_HOME/logs/brain1.log" 2>"$AGI_HOME/logs/brain1.err.log" &
      echo $! > "$AGI_HOME/brain1.pid"
    fi
    for _ in 1 2 3 4 5 6 7 8; do
      S1_UP=0; B1_UP=0
      "$PYTHON_BIN" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${SYS1_PORT}/health', timeout=0.5)" >/dev/null 2>&1 && S1_UP=1 || true
      if [[ "$BRAIN1_MODE" == "lite-sqlite" ]]; then
        "$PYTHON_BIN" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${BRAIN1_PORT}/health', timeout=0.5)" >/dev/null 2>&1 && B1_UP=1 || true
      else
        B1_UP=1
      fi
      if [[ "$S1_UP" -eq 1 && "$B1_UP" -eq 1 ]]; then
        break
      fi
      sleep 0.5
    done
  fi
fi

echo "=== Running Post-Install Doctor Verification (Incl. Live Hook & MCP Handshake Smoke) ==="
python3 "$AGI_HOME/doctor.py" \
  --agi-home "$AGI_HOME" \
  --data-root "$DATA_ROOT" \
  --gemini-config "$GEMINI_CFG" \
  --workspace "$WORKSPACE_DIR" \
  --skip-live-ports "$((1 - START_SERVICES))"

echo "ANTIGRAVITY_AGI_INSTALL_OK backup=${BACKUP_DIR}"

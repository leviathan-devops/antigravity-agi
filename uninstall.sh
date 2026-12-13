#!/usr/bin/env bash
# Antigravity AGI — Clean Reversible Uninstaller
set -euo pipefail

AGI_HOME="${AGY_AGI_HOME:-$HOME/.antigravity-agi}"
GEMINI_CFG="${AGY_GEMINI_CONFIG:-$HOME/.gemini/config}"
LOCAL_BIN="${AGY_LOCAL_BIN:-$HOME/.local/bin}"
OS_NAME="$(uname -s)"

echo "=== Stopping Antigravity AGI Services ==="
if [[ "$OS_NAME" == "Darwin" ]]; then
  launchctl unload "$HOME/Library/LaunchAgents/com.antigravity-agi.systemone.plist" 2>/dev/null || true
  launchctl unload "$HOME/Library/LaunchAgents/com.antigravity-agi.brain1.plist" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/com.antigravity-agi.systemone.plist" "$HOME/Library/LaunchAgents/com.antigravity-agi.brain1.plist"
else
  if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    systemctl --user disable --now antigravity-agi-systemone.service antigravity-agi-brain1.service 2>/dev/null || true
  fi
  rm -f "$HOME/.config/systemd/user/antigravity-agi-systemone.service" "$HOME/.config/systemd/user/antigravity-agi-brain1.service"
fi
for pf in "$AGI_HOME/systemone.pid" "$AGI_HOME/brain1.pid"; do
  if [[ -f "$pf" ]]; then
    kill "$(cat "$pf")" 2>/dev/null || true
    rm -f "$pf"
  fi
done

# Restore latest backup of AGENTS.md / GEMINI.md / config.json / mcp_config.json if present
LATEST_BAK="$(ls -1dt "$AGI_HOME/backups/"* 2>/dev/null | head -n 1 || true)"
if [[ -n "$LATEST_BAK" && -d "$LATEST_BAK" ]]; then
  echo "Restoring backed-up configs from $LATEST_BAK"
  for f in AGENTS.md GEMINI.md config.json mcp_config.json; do
    [[ -f "$LATEST_BAK/$f" ]] && cp -f "$LATEST_BAK/$f" "$GEMINI_CFG/$f"
  done
fi

for cli in agy-checkpoint paragon-ctl agy-threads graphify_snapshot_ctl.py verify-sidecar-plugin theatricality-gate; do
  rm -f "$LOCAL_BIN/$cli"
done

echo "UNINSTALL_COMPLETE (your user data under ${AGI_HOME}/data was preserved; remove manually if desired)"

#!/usr/bin/env bash
# deploy.sh - install and VERIFY the computer-use v2 + canvas-app tools on this host.
#
#   deploy.sh seal       write MANIFEST.sha256 (the sha of every source file of this tool and of
#                        the canvas-app extension and CLI); commit it with the change it describes
#   deploy.sh install    build the helpers, link `computer` onto PATH, register the two MCP
#                        servers in ~/.omp/agent/mcp.json (those two KEYS only), then verify
#   deploy.sh verify     prove the host runs what was sealed. Prints DEPLOY: OK or refuses by name
#
# WHAT "DEPLOYED" MEANS HERE: this tool has no build step - the host runs the source in place - so
# the artifact IS the installed tree plus the two compiled helpers. A deploy is proven by (1) every
# source file hashing to the sealed manifest, (2) each compiled helper being the one built from the
# CURRENT source (its sha is in its file name) and carrying the symbols this change added, (3) the
# registered MCP commands answering tools/list, (4) `computer probe` selecting the native runtime.
# A claim that any of these holds without this script's output is not a deploy.
#
# REFUSALS (stderr, exit 1):  DEPLOY_DRIFT · HELPER_STALE · HELPER_SYMBOL_ABSENT · MCP_NOT_REGISTERED
#   MCP_NO_ANSWER · PROBE_FAILED · SEAL_INCOMPLETE · TOOL_ABSENT
#
# Secrets: this script writes ONLY the keys .mcpServers["computer-use"] and .mcpServers.canvas-app of
# mcp.json and never reads or prints any other key (that file holds other servers' bearer tokens).

set -uo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PB_EXT="${PB_EXT:-$(dirname "$HERE")/canvas-app}"
# SELF-CONTAINED (2026-11-04): the standard install locations, the same on every machine. CanvasApp is a SEPARATE product: when it is
# installed (PB_CLI and PB_EXT exist) it is sealed and registered with this tool; when it is not, computer-use installs on its own.
PB_CLI="${PB_CLI:-$HOME/.local/share/canvas-app}"
MCP_JSON="${MCP_JSON:-$HOME/.omp/agent/mcp.json}"
LIBDIR="${CU_LIB_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/computer-use/lib}"
MANIFEST="$HERE/MANIFEST.sha256"
NODE_PATH_ENV="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:$HOME/.bun/bin"   # the MCP servers' PATH, built from THIS machine's HOME

die() { printf 'REFUSED  %s  —  %s\n' "$1" "$2" >&2; exit 1; }
have_pb() { [ -d "$PB_CLI" ] && [ -d "$PB_EXT" ]; }   # CanvasApp installed beside this tool (both halves)

# the files whose bytes ARE the deployed tool, as absolute paths.
# F-311: install-only runtime state is NEVER sealed: $PB_CLI/store/ (the durable
# backtest sqlite db + -shm/-wal + *.indicators.json, changes under the tool with
# every session), $PB_CLI/runtime/ (the installed browser) and $PB_CLI/data/ (the
# install-only copy of repo data/tv-bars, re-copied every push). Sealing them
# re-sealed 17 runtime rows into MANIFEST.sha256 on every push and made the seal
# drift on use. The repo trees hold no .db/.indicators.json (measured 0), and the
# exclusions are anchored at $PB_CLI so repo source (cu-v2/core/runtime.sh,
# canvas-app-cli/fork/data/ E1 fixtures) stays sealed.
source_files() {
  # find -L (2026-11-04, F-233): the fork carries symlinked dirs/files; without -L the seal listed the links and never hashed 16 files behind
  # them, and a package install (which materializes links) changed the seal. With -L the seal covers the BYTES the loader reads, link or file.
  find -L "$HERE" -type f -not -name MANIFEST.sha256 -not -path '*/node_modules/*' -not -name '*.pyc' | sort
  have_pb && find -L "$PB_EXT" -type f | sort
  # the fork's installed engine (canvas-app-cli/fork/**/node_modules) is NOT sealed: it is built on the host by `npm ci` from the fork's sealed package-lock.json
  # F-311: the install's runtime state is NOT sealed either (changes without any source edit):
  #   $PB_CLI/store/ = the durable backtest db (room-*.db, -shm/-wal, *.indicators.json)
  #   $PB_CLI/runtime/ = the installed browser (matches the repo deploy.sh EXC install-only pair)
  #   $PB_CLI/data/ = the harvested bar store (install-only copy of repo data/tv-bars, re-copied every push)
  # Anchored at $PB_CLI (not */store/*): repo source legitimately holds cu-v2/core/runtime.sh
  # and canvas-app-cli/fork/data/ (E1 fixtures), which stay sealed.
  have_pb && find -L "$PB_CLI" -type f -not -name '*.pyc' -not -path '*/__pycache__/*' -not -path '*/node_modules/*' -not -path "$PB_CLI/store/*" -not -name '*.db' -not -name '*.db-shm' -not -name '*.db-wal' -not -name '*.indicators.json' -not -path "$PB_CLI/runtime/*" -not -path "$PB_CLI/data/*" | sort
}

op_seal() {
  [ -d "$HERE/core" ] || die TOOL_ABSENT "no core/ under $HERE"
  # half a CanvasApp (CLI without extension or the reverse) is refused; NO CanvasApp is a valid computer-use-only install
  { [ -d "$PB_CLI" ] && [ ! -d "$PB_EXT" ]; } && die SEAL_INCOMPLETE "the canvas-app CLI is at $PB_CLI but its extension is absent at $PB_EXT"
  { [ ! -d "$PB_CLI" ] && [ -d "$PB_EXT" ]; } && die SEAL_INCOMPLETE "the canvas-app extension is at $PB_EXT but its CLI is absent at $PB_CLI"
  source_files | xargs -d '\n' sha256sum | sed "s#$HOME#~#" > "$MANIFEST"
  printf 'sealed %s files -> %s\n' "$(wc -l < "$MANIFEST")" "$MANIFEST"
}

op_helpers() { "$HERE/helpers/build.sh" >/dev/null || die HELPER_STALE "helpers/build.sh failed"; }

op_register() {
  # a fresh device has no mcp.json (measured 2026-11-04: install into an empty HOME refused MCP_NOT_REGISTERED): create it with an empty
  # mcpServers; the two keys below are then the only content this tool ever writes
  if [ ! -f "$MCP_JSON" ]; then mkdir -p "$(dirname "$MCP_JSON")" && printf '{"mcpServers":{}}\n' > "$MCP_JSON" || die MCP_NOT_REGISTERED "could not create $MCP_JSON"; fi
  local tmp; tmp="$(mktemp)"
  jq --arg cu "$HERE/mcp/server.mjs" --arg pb "$PB_CLI/mcp/server.mjs" --arg path "$NODE_PATH_ENV" --argjson withpb "$(have_pb && echo true || echo false)" \
     '.mcpServers["computer-use"] = {command:"node", args:[$cu], env:{PATH:$path}}
      | if $withpb then .mcpServers.canvas-app = {command:"node", args:[$pb], env:{PATH:$path}} else . end' "$MCP_JSON" > "$tmp" \
    && jq -e . "$tmp" >/dev/null && cat "$tmp" > "$MCP_JSON" || { rm -f "$tmp"; die MCP_NOT_REGISTERED "could not write the two keys into $MCP_JSON"; }
  rm -f "$tmp"
}

op_link() {
  mkdir -p "$HOME/.local/bin"
  ln -sf "$HERE/computer" "$HOME/.local/bin/computer"
  # the CANVAS_APP CLI too: the operator runs `canvas-app`, not an absolute path
  [ -x "$PB_CLI/canvas-app" ] && ln -sf "$PB_CLI/canvas-app" "$HOME/.local/bin/canvas-app"
  return 0
}

op_install() { op_helpers; op_link; op_register; op_verify; }

op_verify() {
  [ -f "$MANIFEST" ] || die SEAL_INCOMPLETE "no $MANIFEST - run: deploy.sh seal"
  local bad
  # (1) every sealed file hashes to what was sealed, and no unsealed file sits in the tree
  bad="$(sed "s#^\\(.\\{64\\}\\)  ~#\\1  $HOME#" "$MANIFEST" | sha256sum -c --quiet 2>&1 | head -5)"
  [ -z "$bad" ] || die DEPLOY_DRIFT "$(printf '%s' "$bad" | tr '\n' ' ')"
  local extra; extra="$(source_files | sed "s#$HOME#~#" | grep -vxFf <(awk '{print $2}' "$MANIFEST") | head -5)"
  [ -z "$extra" ] || die DEPLOY_DRIFT "files exist that the seal does not list: $(printf '%s' "$extra" | tr '\n' ' ')"

  # (2) the compiled helpers are the ones built from THIS source, and carry the symbols
  local sha_nf sha_hw
  # the expected names come from build.sh itself (one definition of the key: source + toolchain + flags)
  mapfile -t _exp < <("$HERE/helpers/build.sh" --expected) || die HELPER_STALE "helpers/build.sh --expected failed"
  [ "${#_exp[@]}" = 2 ] || die HELPER_STALE "helpers/build.sh --expected did not name two helpers"
  sha_nf="$(basename "${_exp[0]}" .so)"; sha_nf="${sha_nf#nofocus-}"; sha_hw="$(basename "${_exp[1]}")"; sha_hw="${sha_hw#hostwin-}"
  [ "$(readlink -f "$LIBDIR/nofocus.so" 2>/dev/null)" = "${_exp[0]}" ] \
    || die HELPER_STALE "nofocus.so is not the build of the current nofocus.c and toolchain (want $sha_nf) - run: deploy.sh install"
  [ "$(readlink -f "$LIBDIR/hostwin" 2>/dev/null)" = "${_exp[1]}" ] \
    || die HELPER_STALE "hostwin is not the build of the current hostwin.c and toolchain (want $sha_hw) - run: deploy.sh install"
  local sym
  for sym in NOFOCUS_BELOW _NET_WM_USER_TIME; do strings "$LIBDIR/nofocus.so" | grep -q "$sym" || die HELPER_SYMBOL_ABSENT "$sym is not in nofocus.so"; done
  for sym in _NET_RESTACK_WINDOW release; do strings "$LIBDIR/hostwin" | grep -q "$sym" || die HELPER_SYMBOL_ABSENT "$sym is not in hostwin"; done

  # (3) both MCP servers are registered at THIS tree and answer tools/list
  local name cmd arg want
  for name in computer-use $(have_pb && echo canvas-app); do
    cmd="$(jq -r --arg n "$name" '.mcpServers[$n].command // empty' "$MCP_JSON")"; arg="$(jq -r --arg n "$name" '.mcpServers[$n].args[0] // empty' "$MCP_JSON")"
    want="$HERE/mcp/server.mjs"; [ "$name" = canvas-app ] && want="$PB_CLI/mcp/server.mjs"
    [ "$arg" = "$want" ] || die MCP_NOT_REGISTERED "$name -> '${arg:-<absent>}', expected $want - run: deploy.sh install"
    printf '%s\n%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
      | timeout 15 "$cmd" "$arg" 2>/dev/null | jq -e 'select(.id==2) | .result.tools | length > 0' >/dev/null \
      || die MCP_NO_ANSWER "$name ($cmd $arg) did not answer tools/list"
  done

  # (4) the CLI on PATH is this tree's, and the probe selects the native runtime
  [ "$(readlink -f "$HOME/.local/bin/computer" 2>/dev/null)" = "$HERE/computer" ] || die TOOL_ABSENT "~/.local/bin/computer does not point at $HERE/computer"
  "$HERE/computer" probe 2>/dev/null | jq -e '.selected.runtime=="native" and (.selected.surface != null)' >/dev/null \
    || die PROBE_FAILED "computer probe did not select runtime=native with a surface"
  printf 'DEPLOY: OK  sealed=%s files  nofocus=%s  hostwin=%s  mcp=%s answer  probe=native/%s\n' \
    "$(wc -l < "$MANIFEST")" "$sha_nf" "$sha_hw" "$(have_pb && echo 2/2 || echo 1/1)" "$("$HERE/computer" probe 2>/dev/null | jq -r .selected.surface)"
}

case "${1:-}" in
  seal)    op_seal ;;
  install) op_install ;;
  verify)  op_verify ;;
  *) die BAD_VERB "usage: deploy.sh seal | install | verify" ;;
esac

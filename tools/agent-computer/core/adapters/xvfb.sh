#!/usr/bin/env bash
# xvfb - a real X framebuffer: pixels the agent can capture and click, no compositor.
#
#   xvfb.sh probe        one JSON object: {adapter, available, reason, evidence}
#   xvfb.sh up ID [WxH]  start it, print its X slot
#
# Selected when there is no weston but Xvfb exists. Blueprint section 5: the display
# number is chosen by scanning for a free slot from :3 upward, so it can never be one of
# the operator's (:0/:1/:2) and can never collide with another instance.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/../lib.sh"
. "$HERE/../govern.sh"

free_slot() {
  local n
  for n in $(seq 3 60); do
    [ -e "/tmp/.X11-unix/X$n" ] && continue
    [ -e "/tmp/.X$n-lock" ] && continue
    printf '%s' "$n"; return 0
  done
  return 1
}

op_probe() {
  local reason="" ver=""
  command -v Xvfb >/dev/null 2>&1 || reason="Xvfb is not installed"
  if [ -z "$reason" ]; then
    # MEASURED (2026-10-26): `Xvfb -version` is NOT supported on this host - it exits 1 with
    # "Unrecognized option: -version", and the previous case-pattern matched the WORD "version"
    # inside that failure, so the adapter reported available:true with a failing command as its
    # evidence (a dead detector). `Xvfb -help` is the discriminator: rc 0 AND "use: X".
    # rc must be the COMMAND's, not the pipe's: piping into `head -1` makes rc 141 (SIGPIPE)
    local full; full="$(Xvfb -help 2>&1)"; rc=$?
    ver="$(printf '%s\n' "$full" | head -1)"
    [ "$rc" -eq 0 ] || reason="Xvfb -help exited $rc"
    [ -z "$reason" ] && case "$ver" in "use: X"*) ;; *) reason="Xvfb -help did not print its usage: $ver";; esac
  fi
  local avail=false; [ -z "$reason" ] && avail=true
  printf '{"adapter":"xvfb","available":%s,"reason":"%s","evidence":{"xvfb":"%s","path":"%s"}}\n' \
    "$avail" "$(jesc "$reason")" "$(jesc "$ver")" "$(jesc "$(command -v Xvfb || true)")"
}

op_up() {
  require_id "$1"
  local id="$ID" size="${2:-1626x931}"
  [[ "$size" =~ ^[0-9]+x[0-9]+$ ]] || refuse BAD_ARGS "size must be WxH, got '$size'"
  local d log slot xpid i
  d="$(idir "$id")"; log="$d/xvfb.log"; mkdir -p "$d"; : > "$log"
  need Xvfb NO_SURFACE; need timeout NO_SURFACE; need xdpyinfo NO_SURFACE   # the readiness loop below needs both
  # CHOOSING a slot and TAKING it are one critical section: free_slot only looks for the socket/lock files, and
  # Xvfb creates them later, so two concurrent `up` calls both saw :N free and the second Xvfb died on "Server is
  # already active". The lock is held from the choice until the display ANSWERS (its socket then exists, so the
  # next chooser sees it) and is closed for the Xvfb child, which would otherwise keep it forever.
  mkdir -p "$ROOT"; exec 7>"$ROOT/.xvfb-slot.lock"
  flock -x 7 || refuse NO_SLOT "could not take the display-slot lock"
  slot="$(free_slot)" || refuse NO_SLOT "no free X slot between :3 and :60"
  local before; before="$(c3_snapshot)"
  setsid Xvfb ":$slot" -screen 0 "${size}x24" -nolisten tcp >> "$log" 2>&1 7>&- 8>&- &   # 8 is the per-id up lock: a daemon holding it blocks every later up
  xpid=$!
  UP_PID="$xpid"; UP_DONE=0
  up_abort() { [ "${UP_DONE:-1}" = 0 ] && kill_group "$UP_PID" 2>/dev/null; }
  trap up_abort EXIT; trap 'exit 130' INT TERM
  for i in $(seq 1 50); do
    DISPLAY=":$slot" timeout 3 xdpyinfo >/dev/null 2>&1 && break
    pid_alive "$xpid" || { kill_group "$xpid"; refuse COMPOSITOR_FATAL "Xvfb exited — $(tail -3 "$log" | tr '\n' ' ')"; }
    sleep 0.2
  done
  DISPLAY=":$slot" timeout 3 xdpyinfo >/dev/null 2>&1 || { kill_group "$xpid"; refuse DISPLAY_DEAD ":$slot does not answer xdpyinfo"; }
  flock -u 7; exec 7>&-    # the display exists and is visible to the next chooser
  local after; after="$(c3_snapshot)"
  if ! ( c3_check "$before" "$after" "xvfb up" "" ); then kill_group "$xpid"; exit 1; fi
  rec_set "$id" comp_pid "$xpid" comp_tok "$(pid_token "$xpid")" x_slot "$slot" adapter xvfb size "$size" up_at "$(date -Is)"
  UP_DONE=1
  printf '%s' "$slot"
}

case "${1:-}" in
  probe) op_probe ;;
  view)  refuse NO_HOST_WINDOW "adapter xvfb has no window on a host display - use screenshot" ;;
  up)    op_up "${2:?id}" "${3:-}" ;;
  *)     refuse BAD_VERB "xvfb: unknown op '${1:-}' (probe|up|view)" ;;
esac

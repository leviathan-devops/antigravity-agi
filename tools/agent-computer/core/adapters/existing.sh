#!/usr/bin/env bash
# existing - the caller's own display, passed through. It NEVER creates, kills or raises
# anything: this is v1's behaviour exactly, and it cannot fail differently than v1 did.
#
#   existing.sh probe          one JSON object: {adapter, available, reason, evidence}
#   existing.sh up ID [WxH]    bind instance ID to the caller's display, print its slot
#
# The display is CU_EXISTING_DISPLAY if set, else $DISPLAY.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/../lib.sh"

target() { printf '%s' "${CU_EXISTING_DISPLAY:-${DISPLAY:-}}"; }

op_probe() {
  local t reason=""; t="$(target)"
  [ -n "$t" ] || reason="no display: CU_EXISTING_DISPLAY and DISPLAY are both unset"
  [ -z "$reason" ] && ! DISPLAY="$t" timeout 4 xdpyinfo >/dev/null 2>&1 && reason="display '$t' does not answer xdpyinfo"
  local avail=false; [ -z "$reason" ] && avail=true
  printf '{"adapter":"existing","available":%s,"reason":"%s","evidence":{"display":"%s"}}\n' \
    "$avail" "$(jesc "$reason")" "$(jesc "$t")"
}

# a LOCAL display only: ":N" or ":N.S". `${t#:}` stripped one leading colon, so ":0.0" kept its screen suffix
# and "host:10.0" (a remote X server) passed through as a slot name. The slot is the display NUMBER.
display_slot() {   # ":3" / ":3.0" / "3" -> 3 ; anything else -> empty
  local t="${1#:}"
  [[ "$t" =~ ^([0-9]+)(\.[0-9]+)?$ ]] && printf '%s' "${BASH_REMATCH[1]}"
}

op_up() {
  require_id "$1"
  local id="$ID" t slot lock other o
  t="$(target)"
  [ -n "$t" ] || refuse NO_SURFACE "existing: no display to bind (set CU_EXISTING_DISPLAY or DISPLAY)"
  slot="$(display_slot "$t")"
  [ -n "$slot" ] || refuse BAD_DISPLAY "existing: '$t' is not a local display (expected :N or :N.S) - a remote or malformed display is never bound"
  DISPLAY="$t" timeout 4 xdpyinfo >/dev/null 2>&1 || refuse DISPLAY_DEAD "existing: '$t' does not answer xdpyinfo"
  # ONE instance per bound display. Every `up` used to bind a new id to the same physical display with no
  # check at all, so two agents could drive one screen as if each owned it. The check and the write are
  # one critical section under a per-display lock.
  mkdir -p "$ROOT"; lock="$ROOT/.existing-$slot.lock"
  (
    flock -x 9
    for other in "$ROOT"/i*/state.env; do
      [ -f "$other" ] || continue
      o="${other%/state.env}"; o="${o##*/i}"
      [ "$o" = "$id" ] && continue
      if [ "$(rec_get "$o" adapter 2>/dev/null)" = existing ] && [ "$(rec_get "$o" x_slot 2>/dev/null)" = "$slot" ]; then
        refuse DISPLAY_IN_USE "existing: display :$slot is already bound to instance $o - bring that one down first (one instance per existing display)"
      fi
    done
    rec_set "$id" x_slot "$slot" adapter existing up_at "$(date -Is)"
  ) 9>"$lock" || exit $?
  printf '%s' "$slot"
}

case "${1:-}" in
  probe) op_probe ;;
  view)  refuse NO_HOST_WINDOW "adapter existing has no window on a host display - use screenshot" ;;
  up)    op_up "${2:?id}" ;;
  *)     refuse BAD_VERB "existing: unknown op '${1:-}' (probe|up|view)" ;;
esac

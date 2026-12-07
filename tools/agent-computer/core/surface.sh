#!/usr/bin/env bash
# surface.sh - L2 dispatch. Sourced after lib.sh and govern.sh.
#
#   surface_choose [ADAPTER]     print the adapter to use. A named adapter must be AVAILABLE
#                                (its own probe) or this refuses ADAPTER_UNAVAILABLE with the
#                                reason - it never quietly picks a different one.
#   surface_up ID ADAPTER SIZE   bring the surface up; print the X slot
#   surface_down ID              scoped teardown: THIS instance's process groups, nothing else
#
# INVARIANT: a display in the operator's reserved range (:0/:1/:2) is never created or written.

SURFACE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/adapters"

# An adapter name is a MEMBER OF A LIST, never a path. Rejecting anything outside
# [a-z0-9-] and requiring membership in adapters/order stops "../../tmp/evil" or
# "foo/bar" from escaping the adapters dir into arbitrary code execution.
surface_valid_adapter() {
  [[ "${1:-}" =~ ^[a-z0-9-]+$ ]] && [ -x "$SURFACE_DIR/$1.sh" ] \
    && { grep -qxF -- "$1" "$SURFACE_DIR/order" || grep -qxF -- "$1" "$SURFACE_DIR/explicit"; }
}

# run_refusing TOKEN CMD... : run CMD with stdout and stderr passed through; if it fails WITHOUT having printed a
# `REFUSED` line (a crash, a signal, a bare `exit 2`), refuse TOKEN with its status and stderr tail, so a failing
# adapter always answers a structured token. Used only inside `$(...)`: `exit` ends that subshell, and cli.sh
# reads its status with `|| exit $?`.
run_refusing() {
  local tok="$1" errf rc tail; shift
  errf="$(mktemp)" || refuse "$tok" "cannot create a temp file"
  "$@" 2>"$errf"; rc=$?
  cat "$errf" >&2
  if [ "$rc" -ne 0 ]; then
    if grep -q '^REFUSED ' "$errf"; then rm -f "$errf"; exit "$rc"; fi
    tail="$(tail -3 "$errf" | tr '\n' ' ')"; rm -f "$errf"
    refuse "$tok" "$* exited $rc without a refusal: ${tail:-no output}"
  fi
  rm -f "$errf"
}

surface_choose() {
  local want="${1:-}" out
  if [ -n "$want" ]; then
    surface_valid_adapter "$want" || refuse BAD_ADAPTER "no adapter '$want' (known: $(cat "$SURFACE_DIR/order" "$SURFACE_DIR/explicit" | paste -sd'|'))"
    out="$(bash "$SURFACE_DIR/$want.sh" probe 2>/dev/null | jq -c 'select(type=="object")' 2>/dev/null | tail -1)"
    [ "$(jq -r '.available // false' <<<"${out:-null}" 2>/dev/null)" = true ] \
      || refuse ADAPTER_UNAVAILABLE "$want: $(jq -r '.reason // "its probe returned no JSON object"' <<<"${out:-null}" 2>/dev/null)"
    printf '%s' "$want"; return 0
  fi
  local pj sel
  pj="$(run_refusing PROBE_FAILED bash "$CU_HOME/core/probe.sh")" || exit $?
  sel="$(jq -r '.selected.surface // empty' <<<"$pj" 2>/dev/null)"
  [ -n "$sel" ] || refuse NO_SURFACE "no auto-selectable surface adapter satisfies the contract on this host - run: computer doctor (the operator's own display, adapter 'existing', is never chosen automatically: pass --adapter existing)"
  # the probe's choice is an INPUT too: it must name a listed adapter before it can become a path
  surface_valid_adapter "$sel" || refuse BAD_ADAPTER "the probe selected '$sel', which is not a listed adapter"
  printf '%s' "$sel"
}

surface_up() {
  local id="$1" adapter="$2" size="${3:-}"
  local slot
  [[ "$id" =~ ^(0|[1-9][0-9]?)$ ]] || refuse BAD_ID "surface_up: instance id '$id'"
  [ -z "$size" ] || [[ "$size" =~ ^[0-9]+x[0-9]+$ ]] || refuse BAD_ARGS "surface_up: size must be WxH, got '$size'"
  surface_valid_adapter "$adapter" || refuse BAD_ADAPTER "adapter '$adapter' is not in the adapters list"
  slot="$(run_refusing SURFACE_UP_FAILED bash "$SURFACE_DIR/$adapter.sh" up "$id" ${size:+"$size"})" || exit $?
  [ -n "$slot" ] || refuse SURFACE_NO_DISPLAY "adapter $adapter produced no display"
  # the file's own invariant, enforced where the slot becomes real: a display NUMBER, and never one in the
  # operator's range (:0 :1 :2) for an adapter that CREATES its display. Only `existing` binds the
  # operator's display on purpose, and it must still be a number.
  [[ "$slot" =~ ^[0-9]+$ ]] || refuse SURFACE_BAD_DISPLAY "adapter $adapter returned '$slot', which is not a display number"
  if [ "$adapter" != existing ] && [ "$slot" -lt 3 ]; then
    refuse SLOT_FORBIDDEN "adapter $adapter returned :$slot, which is in the operator's range (:0/:1/:2); creating a display there is forbidden"
  fi
  printf '%s' "$slot"
}

# Kill ONLY what the instance's own record names, and only if it is STILL that process:
# the compositor/X-server group, every app group, and the instance's own tmux server.
# Siblings are untouched (anti-pattern A5), and a pid the OS has since reused is not ours
# to signal (apps are recorded as pid:starttime tokens).
surface_down() {
  local id="$1" t killed="" adapter apps ctok survivors=""
  local -                    # restored on return
  set -f                     # `for t in $apps` word-splits on purpose; it must not also glob against the cwd
  adapter="$(rec_get "$id" adapter 2>/dev/null || true)"
  apps="$(rec_get "$id" app_pids 2>/dev/null || true)"
  # EVERY victim is attempted: `refuse` exits the whole function, so refusing on the first survivor
  # (as this used to) left every later app, the tmux server and the compositor running. Failures are
  # collected and reported ONCE, at the end.
  for t in $apps; do
    if tok_alive "$t"; then kill_tok "$t" && killed="$killed $(tok_pid "$t")" || survivors="$survivors app:$t"; fi
  done
  # the tmux server is a victim like any other: its result was discarded (`|| true`), so a server that survived
  # kill-server still let rec_clear run and the record - the only handle to it - was gone
  if tmux -L "cu-$id" list-sessions >/dev/null 2>&1; then
    tmux -L "cu-$id" kill-server 2>/dev/null || true
    sleep 0.2
    if tmux -L "cu-$id" list-sessions >/dev/null 2>&1; then survivors="$survivors tmux:cu-$id"; fi
  fi
  if [ "$adapter" != existing ]; then
    ctok="$(rec_get "$id" comp_tok 2>/dev/null || true)"
    if [ -n "$ctok" ]; then
      # kill_tok re-checks the compositor's START TIME before each signal (a bare pid here could be a
      # recycled one and take an unrelated group down), and still reaches a group whose leader is gone
      # but whose Xwayland holds the display slot.
      if tok_group_ours "$ctok"; then
        kill_tok "$ctok" && killed="$killed $(tok_pid "$ctok")" || survivors="$survivors compositor:$ctok"
      fi
    fi
  fi
  # keep the record while anything survives: clearing it would drop the only handle to the survivor
  # and make the retry impossible
  if [ -n "$survivors" ]; then refuse TEARDOWN_INCOMPLETE "instance $id still has live processes after TERM and KILL:${survivors} - the record is kept so 'down' can be retried"; fi
  rec_clear "$id"
  printf '%s' "${killed# }"
}

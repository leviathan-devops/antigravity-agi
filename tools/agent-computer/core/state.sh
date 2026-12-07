#!/usr/bin/env bash
# state.sh - L3. The computer's filesystem plane: the scoped store (blueprint section 6).
# Sourced after lib.sh.
#
#   state_get ID KEY            a row from the instance's store
#   state_put ID KEY VALUE [DBPATH]   a row, or a SCOPE_VIOLATION refusal (DBPATH is the bare path; the --db
#                                     flag pair is built here)
#   state_battery               run the store's own 68-assertion battery in place
#
# The 7 files in scoped/ are copied VERBATIM from the boilerplate and never edited; the
# build gate (test/cmp-guard.sh, anti-pattern A9) fails on any difference.

STATE_CLI="$CU_HOME/core/state-cli.ts"

state_run() {
  need bun NO_STATE
  local out rc errf
  # stderr is kept OUT of the answer: `2>&1` put bun's warnings into the value state_get hands back
  errf="$(mktemp)" || refuse STATE_FAILED "cannot create a temp file"
  out="$(bun "$STATE_CLI" "$@" 2>"$errf")"; rc=$?
  if [ "$rc" -ne 0 ]; then
    out="$(cat "$errf"; printf '%s' "$out")"
  fi
  rm -f "$errf"
  if [ "$rc" -ne 0 ]; then
    local line; line="$(printf '%s' "$out" | grep -m1 '^REFUSED' || printf '%s' "$out" | tail -1)"
    local tok; tok="$(printf '%s' "$line" | sed -E 's/^REFUSED +([A-Z_]+).*/\1/')"
    case "$tok" in [A-Z_]*) ;; *) tok=STATE_FAILED;; esac
    local detail; detail="$(printf '%s' "$line" | sed -E 's/^REFUSED +[A-Z_]+ +— +//')"
    refuse "$tok" "$detail"
    return 1   # refuse exits; the wrapper must not depend on that to keep a failure from printing as a value
  fi
  printf '%s\n' "$out"
}

# idir answers a SENTINEL path for a bad id (and prints the refusal): the sentinel must never reach the CLI
state_get() { local d; d="$(idir "$1")" || refuse BAD_ID "instance id '$1'"; state_run get "$d" "$2"; }
state_put() {
  # the optional --db is an ARGV ELEMENT PAIR, never a re-split string; state-cli.ts then refuses a
  # path that is not contained in the instance root
  local -a extra=(); [ -n "${4:-}" ] && extra=(--db "$4")
  local d; d="$(idir "$1")" || refuse BAD_ID "instance id '$1'"
  state_run put "$d" "$2" "$3" "${extra[@]}"
}

state_battery() {
  need bun NO_STATE
  ( cd "$CU_HOME/scoped" && bun test workspace-scoping.test.ts 2>&1 )
}

#!/usr/bin/env bash
# helpers.sh - the two C helpers and their build, attacked on a private Xvfb (:79, started -noreset: a plain Xvfb
# RESETS and wipes every property when its last client disconnects, so a property set by one process is gone before
# the next reads it). HELPERS_SRC selects the source directory under test (default ../helpers), so the SAME file
# run against an old copy is the control that proves each check can fail.
#   H1 a window id is a plain unsigned 32-bit number: sign, overflow and zero are refused (rc 2)
#   H2 a property of the wrong type/format is named and refused (rc 1); a well-formed one still reads
#   H3 a failed request (BadWindow) is rc 1, not an empty answer with rc 0
#   H4 eight concurrent builds all finish, the binary runs, nothing stray is left
#   H5 the build cache key covers the toolchain: a different compiler version yields a different binary name
# Exit: 0 all hold, 1 a check failed.   Needs gcc, pkg-config xcb, Xvfb.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="${HELPERS_SRC:-$(cd "$HERE/../helpers" && pwd)}"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n        %s\n' "$1" "${2:-}"; }
for t in gcc Xvfb xdpyinfo; do command -v "$t" >/dev/null 2>&1 || { echo "  FAIL  HELPERS_NO_TOOL: $t is required"; exit 1; }; done
pkg-config --exists xcb || { echo "  FAIL  HELPERS_NO_TOOL: libxcb headers are required"; exit 1; }
W="$(mktemp -d "${TMPDIR:-/tmp}/cu-helpers.XXXXXX")"; XP=""
trap '[ -n "$XP" ] && kill "$XP" 2>/dev/null; wait "$XP" 2>/dev/null; rm -rf "$W" /tmp/.X11-unix/X79 /tmp/.X79-lock' EXIT

LIB="$W/lib"; CU_LIB_DIR="$LIB" bash "$SRC/build.sh" >"$W/build.out" 2>&1 || { bad "H0 build" "$(head -3 "$W/build.out")"; echo; printf ' HELPERS: PASS %d · FAIL %d\n' "$PASS" "$FAIL"; exit 1; }
HW="$LIB/hostwin"
gcc -o "$W/setprop" "$HERE/setprop.c" $(pkg-config --cflags --libs xcb) 2>"$W/setprop.err" || { bad "H0 setprop rig" "$(head -2 "$W/setprop.err")"; exit 1; }
Xvfb :79 -noreset -screen 0 320x200x24 >/dev/null 2>&1 & XP=$!
for _ in $(seq 1 40); do DISPLAY=:79 xdpyinfo >/dev/null 2>&1 && break; sleep 0.1; done
DISPLAY=:79 xdpyinfo >/dev/null 2>&1 || { bad "H0 rig: Xvfb :79 did not answer" ""; exit 1; }
hw() { "$HW" :79 "$@" 2>"$W/err"; }

echo "── H1 window-id parsing ──"
for w in -1 0x100000001 18446744073709551615 0 ' 5' +5 abc; do
  hw viewable "$w" >/dev/null; rc=$?
  [ "$rc" = 2 ] && ok "H1 viewable [$w] -> rc 2" || bad "H1 viewable [$w]" "rc=$rc (want 2): a malformed id was accepted"
done

echo "── H2 property type and format ──"
"$W/setprop" :79 _NET_ACTIVE_WINDOW WINDOW 32 0x1234
[ "$(hw active)" = 0x1234 ] && ok "H2 control: a well-formed WINDOW property reads 0x1234" || bad "H2 control" "$(hw active) $(cat "$W/err")"
"$W/setprop" :79 _NET_ACTIVE_WINDOW STRING 8 "hello world"
out="$(hw active)"; rc=$?
[ "$rc" = 1 ] && grep -q 'expected format 32' "$W/err" && ok "H2 an 8-bit STRING in a WINDOW property is named and refused (rc 1)" || bad "H2 wrong-format property" "rc=$rc out=[$out] err=$(cat "$W/err")"
"$W/setprop" :79 _NET_ACTIVE_WINDOW CARDINAL 32 305419896
out="$(hw active)"; rc=$?
[ "$rc" = 1 ] && ok "H2 a 32-bit CARDINAL (right format, wrong type) is refused (rc 1)" || bad "H2 wrong-type property" "rc=$rc out=[$out]"

echo "── H3 a failed request is a failure ──"
out="$(hw viewable 0x7fffffff)"; rc=$?
[ "$rc" != 0 ] && [ "$out" != 0 ] && ok "H3 viewable on a window that does not exist -> rc $rc, no '0' answer" || bad "H3 viewable BadWindow" "rc=$rc out=[$out] (an empty answer with rc 0 hides the failure)"
out="$(hw state 0x7fffffff)"; rc=$?
[ "$rc" != 0 ] && ok "H3 state on a window that does not exist -> rc $rc" || bad "H3 state BadWindow" "rc=$rc out=[$out]"

echo "── H4 concurrent builds ──"
bad_runs=0; strays=0
for round in 1 2 3; do
  D="$W/race$round"; bp=()
  # wait on the BUILDER pids only: a bare `wait` also waits for the Xvfb this file started with `&`, and never returns
  for i in 1 2 3 4 5 6 7 8; do ( CU_LIB_DIR="$D" bash "$SRC/build.sh" >/dev/null 2>"$D.err.$i"; echo $? > "$D.rc.$i" ) & bp+=($!); done; wait "${bp[@]}"
  [ "$(cat "$D".rc.* | sort -u | tr '\n' ' ')" = "0 " ] || bad_runs=$((bad_runs+1))
  for f in "$D"/hostwin-*; do   # captured first: hostwin exits 2 on usage, which pipefail would turn into a failure of the pipeline
    u="$("$f" :0 2>&1)"; case "$u" in *usage*) ;; *) bad_runs=$((bad_runs+1)) ;; esac
  done
  strays=$((strays + $(ls -a "$D" | grep -c '^\.build\|\.err$')))
done
[ "$bad_runs" = 0 ] && [ "$strays" = 0 ] && ok "H4 3 rounds x 8 concurrent builds: every rc 0, every binary runs, 0 stray files" || bad "H4 concurrent build" "failed-or-broken=$bad_runs strays=$strays"

echo "── H5 the cache key covers the toolchain ──"
mkdir -p "$W/fakebin"; printf '#!/bin/sh\nif [ "$1" = --version ]; then echo "gcc (fake) 99.0.0"; else exec %s "$@"; fi\n' "$(command -v gcc)" > "$W/fakebin/gcc"; chmod +x "$W/fakebin/gcc"
D="$W/keys"; CU_LIB_DIR="$D" bash "$SRC/build.sh" >/dev/null 2>&1; n1="$(ls "$D" | grep -c '^hostwin-')"
PATH="$W/fakebin:$PATH" CU_LIB_DIR="$D" bash "$SRC/build.sh" >/dev/null 2>&1; n2="$(ls "$D" | grep -c '^hostwin-')"
[ "$n1" = 1 ] && [ "$n2" = 2 ] && ok "H5 a different compiler version builds a NEW binary instead of reusing the stale one ($n1 -> $n2 files)" || bad "H5 cache key" "binaries after the first build: $n1, after a different compiler: $n2 (want 1 then 2)"

echo; printf ' HELPERS: PASS %d · FAIL %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

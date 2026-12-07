#!/usr/bin/env bash
# spawn-lock.sh - the live scenario behind the c3-no-raise Chrome-step stall.
#
# MECHANISM (measured): drv_spawn serialises window attribution with `exec 9>LOCK; flock -x 9`
# (core/drive.sh). bash leaves fd 9 INHERITED by every child, and a flock is released only when
# EVERY duplicate of its open file description is closed - so the app it launched (xev, chrome)
# kept the lock for its whole life, and the NEXT spawn on that display waited on it forever.
# Old code: 1 holder after spawn #1, spawn #2 blocked the full 25s ceiling (rc=124).
#
#   S1  after one spawn returns, NO process holds the display's spawn lock    SPAWN_LOCK_FREE
#   S2  a second spawn on the same display returns within its deadline          SPAWN_NOT_BLOCKED
#   S3  the second spawn produced a real, distinct window                       SPAWN_DISTINCT_WINDOW
#   S4  INSTRUMENT: the holder scan can see a holder (a process we make hold the lock)
#
# Runs on a fresh replica display. Exit: 0 all hold, 1 a check failed.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E="$(cd "$HERE/.." && pwd)"
export PATH="$E:$PATH"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n        %s\n' "$1" "${2:-}"; }

export CU_STATE_ROOT="/tmp/cu-spawnlock-$$"
D="$("$HERE/replica.sh" up)" || { echo "NO_REPLICA"; exit 1; }
"$HERE/replica.sh" operator "$D" >/dev/null || exit 1
export CU_HOST_DISPLAY="$D"
cleanup() { computer shell down --all >/dev/null 2>&1; "$HERE/replica.sh" down "$D" >/dev/null 2>&1; rm -rf "$CU_STATE_ROOT"; }
trap cleanup EXIT INT TERM

# every DISTINCT pid with an open fd on LOCKFILE: ONE find over /proc, matching the fd symlink's
# target. (The first version forked `stat` per fd per process; on a loaded host that took longer
# than the S4 control holder lived, so a real holder read as "none" - an instrument too slow to
# see is an instrument that reports free.)
holders() {
  local real; real="$(readlink -f "$1" 2>/dev/null)" || { echo -1; return; }
  find /proc/[0-9]*/fd -maxdepth 1 -lname "$real" 2>/dev/null | cut -d/ -f3 | sort -u | wc -l
}

computer shell up --id 0 >/dev/null 2>&1 && ok "shell up --id 0" || { bad "shell up" "did not start"; exit 1; }
SLOT="$(computer shell list | jq -r '.instances[] | select(.id==0) | .record.x_slot')"
[[ "$SLOT" =~ ^[0-9]+$ ]] || { bad "locate the display slot" "slot='$SLOT'"; exit 1; }
# The lock path is DERIVED, never discovered: core/drive.sh locks "$ROOT/.spawn-$slot.lock" and
# ROOT is $CU_STATE_ROOT (core/lib.sh:21). An earlier version took the newest .spawn-*.lock it
# could find, which silently picked a STALE file under /run/user and made S1 scan a lock nobody
# held - a vacuous pass. Create it (flock's open creates it too) and scan exactly that inode.
LOCK="$CU_STATE_ROOT/.spawn-$SLOT.lock"; mkdir -p "$CU_STATE_ROOT"; : >> "$LOCK"

echo "── S4 instrument: the holder scan must be able to see a holder ──"
( exec 5>>"$LOCK"; sleep 8 ) & HP=$!; sleep 0.6
n="$(holders "$LOCK")"; [ "$n" -ge 1 ] && ok "S4 scan sees a deliberate holder (n=$n)" || bad "S4 instrument blind" "holders=$n with a holder present"
kill "$HP" 2>/dev/null; wait "$HP" 2>/dev/null
[ "$(holders "$LOCK")" -eq 0 ] && ok "S4 scan reads 0 once the holder is gone" || bad "S4 scan sticky" "still reports a holder"

echo; echo "── S1/S2/S3: two spawns on one display ──"
timeout 30 computer shell spawn --id 0 -- xev -geometry 200x150 >/tmp/spawnlock-1.$$ 2>&1 && ok "spawn #1 returned" || bad "spawn #1" "rc=$? $(tail -1 /tmp/spawnlock-1.$$)"
W1="$(jq -r '.window // empty' /tmp/spawnlock-1.$$ 2>/dev/null | tail -1)"
[ -s "$LOCK" ] || [ -e "$LOCK" ] || bad "S1 lock path" "$LOCK does not exist after a spawn: the gate would be scanning nothing"
n="$(holders "$LOCK")"
[ "$n" -eq 0 ] && ok "S1 SPAWN_LOCK_FREE: 0 processes hold the spawn lock after spawn #1" || bad "S1 SPAWN_LOCK_FREE" "holders=$n (the launched app inherited fd 9)"
t0=$SECONDS; timeout 30 computer shell spawn --id 0 -- xev -geometry 200x150 >/tmp/spawnlock-2.$$ 2>&1; rc=$?; dt=$((SECONDS-t0))
[ "$rc" -eq 0 ] && [ "$dt" -le 20 ] && ok "S2 SPAWN_NOT_BLOCKED: spawn #2 rc=0 in ${dt}s" || bad "S2 SPAWN_NOT_BLOCKED" "rc=$rc after ${dt}s (124 = blocked on the lock)"
W2="$(jq -r '.window // empty' /tmp/spawnlock-2.$$ 2>/dev/null | tail -1)"
[ -n "$W1" ] && [ -n "$W2" ] && [ "$W1" != "$W2" ] && ok "S3 SPAWN_DISTINCT_WINDOW: $W1 then $W2" || bad "S3 SPAWN_DISTINCT_WINDOW" "w1='$W1' w2='$W2'"
rm -f /tmp/spawnlock-1.$$ /tmp/spawnlock-2.$$

echo; printf ' SPAWN-LOCK: PASS %d · FAIL %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

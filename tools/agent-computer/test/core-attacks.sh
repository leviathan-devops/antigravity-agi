#!/usr/bin/env bash
# core-attacks.sh - the adversarial gate for core/: every check drives one defect the ship-gate scan named, with the
# input that triggers it, and asserts the NAMED refusal / the surviving victim. CU_TREE selects the tree under test
# (default: this one), so the SAME file runs against an old tree as the control that proves each check can fail.
#
#   K1  an instance id that escapes ROOT (idir) writes nothing outside it
#   K2  rec_set keeps its own refusal token; 12 concurrent rec_append lose nothing
#   K3  kill_group fails CLOSED when it cannot learn its own process group
#   K4  probe.sh aborts on a bad adapter list instead of continuing with a truncated one
#   K5  guest/rootfs/assert.sh fails closed on an unreadable / empty manifest
#   K6  cdp.mjs: a protocol-level error and a closed socket are REFUSED tokens, never a stack trace
#   K7  drive.sh (a live Xvfb instance): option-injection, --out and --cdp are refused; a non-PNG --out file survives
#   K8  a failing adapter that prints no refusal still answers a structured token
#   K9  concurrent `shell up`: different ids get different displays; the same id yields exactly ONE display
# Exit: 0 all hold, 1 a check failed.   Needs bun, node, Xvfb, xdotool, ImageMagick.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="${CU_TREE:-$(cd "$HERE/.." && pwd)}"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n        %s\n' "$1" "${2:-}"; }
unset CU_HOST_DISPLAY CU_SPAWN_WAIT_S
W="$(mktemp -d "${TMPDIR:-/tmp}/cu-attacks.XXXXXX")"; export CU_STATE_ROOT="$W/state"; mkdir -p "$CU_STATE_ROOT"
PIDS_FILE="$W/pids"; : > "$PIDS_FILE"
cleanup() {
  for id in 21 22 23 24 25 26 27 28; do CU_STATE_ROOT="$W/state" bash "$T/computer" shell down --id "$id" >/dev/null 2>&1 || true; done
  for q in $(cat "$PIDS_FILE" 2>/dev/null); do kill -0 "$q" 2>/dev/null && kill "$q" 2>/dev/null; done   # only pids this file recorded
  rm -rf "$W"
}
trap cleanup EXIT
lib() { env CU_STATE_ROOT="$W/state" bash -c "source '$T/core/lib.sh'; $1" 2>&1; }
cu()  { bash "$T/computer" "$@"; }

echo "── K1 an instance id that escapes ROOT ──"
V="$W/victim"; mkdir -p "$V"
lib "rec_set '/../../${V##*/}/pwn' evil 1" >/dev/null
# ROOT is $W/state and idir builds "$ROOT/i<id>": the id "/../../victim/pwn" resolves to $W/victim/pwn, i.e. into $V
[ -z "$(find "$V" -type f 2>/dev/null)" ] && ok "K1 rec_set with a traversal id wrote nothing outside ROOT" || bad "K1 id traversal" "escaped: $(find "$V" -type f | head -2 | tr '\n' ' ')"
o="$(lib "rec_get '../x' k; echo rc=\$?")"; case "$o" in *BAD_ID*) ok "K1 rec_get with a bad id is BAD_ID" ;; *) bad "K1 rec_get bad id" "$o" ;; esac

o="$(lib "rec_clear '../x'; echo rc=\$?")"; case "$o" in *BAD_ID*) ok "K1 rec_clear with a bad id is BAD_ID, not a silent success" ;; *) bad "K1 rec_clear bad id" "$o" ;; esac
o="$(env CU_STATE_ROOT="$W/state" CU_HOME="$T" bash -c "source '$T/core/lib.sh'; source '$T/core/state.sh'; state_get '../x' k" 2>&1 | head -1)"; case "$o" in *BAD_ID*) ok "K1 state_get with a bad id is BAD_ID and never reaches the store CLI" ;; *) bad "K1 state_get bad id" "$o" ;; esac

echo "── K2 one record transaction ──"
o="$(lib "rec_set 3 'bad.key' v; echo rc=\$?")"
case "$o" in *BAD_KEY*) case "$o" in *RECORD_WRITE_FAILED*) bad "K2 token masked" "$o" ;; *) ok "K2 a bad key keeps its own token BAD_KEY" ;; esac ;; *) bad "K2 bad key" "$o" ;; esac
o="$(lib 'for i in $(seq 1 12); do ( rec_append 4 pids $i ) & done; wait; rec_get 4 pids | wc -w')"
[ "$(printf '%s' "$o" | tail -1)" = 12 ] && ok "K2 12 concurrent rec_append lost nothing" || bad "K2 concurrent append" "$o"

echo "── K3 kill_group without ps ──"
mkdir -p "$W/nops"; for b in bash awk grep tr cut seq sleep; do ln -sf "$(command -v $b)" "$W/nops/$b"; done
o="$(env PATH="$W/nops" /usr/bin/bash -c "source '$T/core/lib.sh'; kill_group 4242; echo rc=\$?" 2>&1 | tail -1)"
[ "$o" = "rc=1" ] && ok "K3 kill_group refuses (rc 1) when ps is unavailable" || bad "K3 kill_group fail-open" "$o"

echo "── K4 a bad adapter list aborts the probe ──"
cp -a "$T" "$W/probe-tree"
printf 'weston-x11\nBAD NAME\nxvfb\n' > "$W/probe-tree/core/adapters/order"
o="$(bash "$W/probe-tree/core/probe.sh" 2>&1)"; rc=$?
case "$o" in *BAD_ADAPTER_LIST*) [ "$rc" -ne 0 ] && ! printf '%s' "$o" | grep -q '"selected"' && ok "K4 probe.sh aborts rc=$rc on a bad list and prints no probe document" || bad "K4 probe continued" "rc=$rc out=$(printf '%s' "$o" | head -c 200)" ;; *) bad "K4 no refusal" "$o" ;; esac
rm -rf "$W/probe-tree"

echo "── K5 assert.sh fails closed ──"
A="$T/core/guest/rootfs/assert.sh"
bash "$A" "$W/does-not-exist" >/dev/null 2>&1; r1=$?
: > "$W/empty.txt"; bash "$A" "$W/empty.txt" >/dev/null 2>&1; r2=$?
printf 'bash x\n' > "$W/ok.txt"; bash "$A" "$W/ok.txt" >/dev/null 2>&1; r3=$?
printf 'definitely-not-a-binary-xyz pkg\n' > "$W/miss.txt"; bash "$A" "$W/miss.txt" >/dev/null 2>&1; r4=$?
printf 'test pkg\n' > "$W/builtin.txt"; bash "$A" "$W/builtin.txt" >/dev/null 2>&1; r5=$?   # `test` exists as a file (/usr/bin/test) so this one is present
[ "$r1" = 1 ] && ok "K5 an unreadable manifest is INCOMPLETE (rc 1)" || bad "K5 unreadable manifest" "rc=$r1"
[ "$r2" = 1 ] && ok "K5 an empty manifest is INCOMPLETE (rc 1)" || bad "K5 empty manifest" "rc=$r2"
[ "$r3" = 0 ] && [ "$r4" = 1 ] && ok "K5 a present binary passes (rc 0), a missing one fails (rc 1)" || bad "K5 controls" "present rc=$r3 missing rc=$r4"

echo "── K6 cdp.mjs ──"
cdp_run() {  # mode -> prints "<rc>|<stderr>"
  local mode="$1" port=$((10300 + RANDOM % 400)) srv o rc
  bun "$HERE/fake-cdp.ts" "$port" "$mode" >/dev/null 2>&1 & srv=$!; echo "$srv" >> "$PIDS_FILE"
  for _ in $(seq 1 30); do curl -s "http://127.0.0.1:$port/json/list" >/dev/null 2>&1 && break; sleep 0.1; done
  o="$(timeout 40 node "$T/core/cdp.mjs" "$port" screenshot "$W/cdp.png" 2>&1 >/dev/null)"; rc=$?
  kill "$srv" 2>/dev/null; wait "$srv" 2>/dev/null
  printf '%s|%s' "$rc" "$(printf '%s' "$o" | tr '\n' ' ' | cut -c1-240)"
}
r="$(cdp_run protocol-error)"
case "$r" in 1\|*REFUSED*CDP_PROTOCOL*) ok "K6 a protocol error is REFUSED CDP_PROTOCOL (rc 1)" ;; *) bad "K6 protocol error" "$r" ;; esac
r="$(cdp_run close)"
case "$r" in 1\|*REFUSED*CDP_CLOSED*) ok "K6 a closed socket is REFUSED CDP_CLOSED (rc 1)" ;; *) bad "K6 closed socket" "$r" ;; esac
case "$r" in *"    at "*|*"node:internal"*) bad "K6 a stack trace leaked" "$r" ;; *) ok "K6 no stack trace on the failure path" ;; esac
r="$(cdp_run ok)"; case "$r" in 0\|*) [ -s "$W/cdp.png" ] && ok "K6 control: a healthy target still screenshots (rc 0, file written)" || bad "K6 control" "$r" ;; *) bad "K6 control" "$r" ;; esac
o="$(node "$T/core/cdp.mjs" "70000" targets 2>&1 | head -1)"; case "$o" in *BAD_ARGS*) ok "K6 an out-of-range port is BAD_ARGS" ;; *) bad "K6 port range" "$o" ;; esac
hp=$((10700 + RANDOM % 200)); bun "$HERE/fake-cdp.ts" "$hp" hang-handshake >/dev/null 2>&1 & hs=$!; echo "$hs" >> "$PIDS_FILE"
for _ in $(seq 1 30); do curl -s "http://127.0.0.1:$hp/json/list" >/dev/null 2>&1 && break; sleep 0.1; done
t0=$SECONDS; o="$(timeout 25 node "$T/core/cdp.mjs" "$hp" screenshot "$W/hs.png" 2>&1 | head -1)"; rc=$?; dt=$((SECONDS - t0))
kill "$hs" 2>/dev/null; wait "$hs" 2>/dev/null
case "$o" in *REFUSED*) [ "$dt" -lt 20 ] && ok "K6 a websocket handshake that never completes is refused after ${dt}s (the 10s deadline), not hung" || bad "K6 handshake deadline" "took ${dt}s: $o" ;; *) bad "K6 handshake hung" "rc=$rc after ${dt}s: [$o]" ;; esac
ok_port=$((10900 + RANDOM % 90)); bun "$HERE/fake-cdp.ts" "$ok_port" ok >/dev/null 2>&1 & os=$!; echo "$os" >> "$PIDS_FILE"
for _ in $(seq 1 30); do curl -s "http://127.0.0.1:$ok_port/json/list" >/dev/null 2>&1 && break; sleep 0.1; done
o="$(node "$T/core/cdp.mjs" "$ok_port" screenshot "$W/notpng.txt" 2>&1 | head -1)"; kill "$os" 2>/dev/null; wait "$os" 2>/dev/null
case "$o" in *BAD_ARGS*) [ ! -e "$W/notpng.txt" ] && ok "K6 a screenshot path that is not .png is BAD_ARGS and nothing was written" || bad "K6 wrote a non-png" "$o" ;; *) bad "K6 screenshot path" "$o" ;; esac

echo "── K7 drive.sh on a live Xvfb instance ──"
ID=21
o="$(cu shell up --id $ID --adapter xvfb --size 640x480 2>&1 | tail -1)"
if ! printf '%s' "$o" | grep -q '"ok":true'; then bad "K7 rig: could not bring up an xvfb instance" "$o"
else
  sp="$(cu shell_spawn --id $ID -- xev 2>&1 | tail -1)"
  if ! printf '%s' "$sp" | grep -q '"ok":true'; then bad "K7 rig: could not spawn xev" "$sp"
  else
    o="$(cu click --id $ID --x --help --y 1 2>&1 | head -1)";            case "$o" in *BAD_ARGS*) ok "K7 click --x --help is BAD_ARGS" ;; *) bad "K7 click option injection" "$o" ;; esac
    o="$(cu click --id $ID --x 5 --y 5 --button 99 2>&1 | head -1)";      case "$o" in *BAD_ARGS*) ok "K7 click --button 99 is BAD_ARGS" ;; *) bad "K7 click button" "$o" ;; esac
    o="$(cu key --id $ID --key -h 2>&1 | head -1)";                       case "$o" in *BAD_ARGS*) ok "K7 key -h is BAD_ARGS" ;; *) bad "K7 key option injection" "$o" ;; esac
    o="$(cu key --id $ID --key 'a;b' 2>&1 | head -1)";                    case "$o" in *BAD_ARGS*) ok "K7 key 'a;b' is BAD_ARGS" ;; *) bad "K7 key allowlist" "$o" ;; esac
    o="$(cu key --id $ID --key Return 2>&1 | tail -1)";                   case "$o" in *'"ok":true'*) ok "K7 control: key Return still works" ;; *) bad "K7 key control" "$o" ;; esac
    printf 'IMPORTANT-DO-NOT-DELETE\n' > "$W/victim.dat"
    o="$(cu screenshot --id $ID --out "$W/victim.dat" 2>&1 | head -1)"
    if [ -s "$W/victim.dat" ] && grep -q IMPORTANT "$W/victim.dat"; then
      case "$o" in *BAD_ARGS*) ok "K7 --out naming a non-PNG is BAD_ARGS and the file survived" ;; *) ok "K7 the non-PNG file survived" ;; esac
    else bad "K7 --out deleted or overwrote a non-PNG file" "$o"; fi
    ln -sf "$W/victim.dat" "$W/link.png"
    o="$(cu screenshot --id $ID --out "$W/link.png" 2>&1 | head -1)";    case "$o" in *BAD_ARGS*) ok "K7 --out through a symlink is BAD_ARGS" ;; *) bad "K7 --out symlink" "$o" ;; esac
    o="$(cu screenshot --id $ID --out "$W/good.png" 2>&1 | tail -1)";    case "$o" in *'"ok":true'*) [ -s "$W/good.png" ] && ok "K7 control: a .png --out still captures" || bad "K7 capture control" "$o" ;; *) bad "K7 capture control" "$o" ;; esac
    o="$(cu shell_spawn --id $ID --cdp '9222 -e' -- xev 2>&1 | head -1)"; case "$o" in *BAD_ARGS*) ok "K7 --cdp '9222 -e' is BAD_ARGS" ;; *) bad "K7 --cdp word splitting" "$o" ;; esac
    o="$(cu key --id $ID --key Return --win -h 2>&1 | head -1)";          case "$o" in *BAD_ARGS*) ok "K7 key --win -h is BAD_ARGS (a window id is a number)" ;; *) bad "K7 window option injection" "$o" ;; esac
    o="$(cu focus --id $ID --win '--help' 2>&1 | head -1)";               case "$o" in *BAD_ARGS*) ok "K7 focus --win --help is BAD_ARGS" ;; *) bad "K7 focus window injection" "$o" ;; esac
    o="$(cu click --id $ID --x 5 --y 5 --cdp 9222 2>&1 | head -1)";       case "$o" in *CDP_NOT_OWNED*) ok "K7 --cdp 9222 on an instance that did not spawn that browser is CDP_NOT_OWNED" ;; *) bad "K7 cdp ownership" "$o" ;; esac
    o="$(cu app_launch --id $ID --name ../../x 2>&1 | head -1)";          case "$o" in *BAD_ARGS*) ok "K7 app_launch --name ../../x is BAD_ARGS" ;; *) bad "K7 app name traversal" "$o" ;; esac
    o="$(cu type --id $ID --text 'hello' 2>&1 | tail -1)";                case "$o" in *'"ok":true'*) ok "K7 control: type still works after the focus-then-XTEST change" ;; *) bad "K7 type control" "$o" ;; esac
  fi
fi
cu shell down --id $ID >/dev/null 2>&1

echo "── K8 an adapter that crashes without a refusal ──"
cp -a "$T" "$W/crash-tree"
printf '#!/usr/bin/env bash\ncase "$1" in probe) echo "{\\"adapter\\":\\"crashy\\",\\"available\\":true,\\"reason\\":\\"\\"}";; up) echo oops >&2; exit 2;; esac\n' > "$W/crash-tree/core/adapters/crashy.sh"; chmod +x "$W/crash-tree/core/adapters/crashy.sh"
printf 'crashy\n' > "$W/crash-tree/core/adapters/order"
o="$(CU_STATE_ROOT="$W/state" bash "$W/crash-tree/computer" shell up --id 22 2>&1 | grep -E 'REFUSED' | head -1)"
case "$o" in *SURFACE_UP_FAILED*) ok "K8 a crashing adapter answers REFUSED SURFACE_UP_FAILED" ;; *) bad "K8 crash without a token" "[$o]" ;; esac
rm -rf "$W/crash-tree"

echo "── K9 concurrent shell up ──"
dups=0; fails=0
for round in 1 2 3; do
  ( cu shell up --id 23 --adapter xvfb --size 331x201 >"$W/u23.out" 2>&1 ) & ( cu shell up --id 24 --adapter xvfb --size 331x201 >"$W/u24.out" 2>&1 ) & wait
  s23="$(grep -o '"x_slot":"[0-9]*"' "$W/u23.out" | head -1)"; s24="$(grep -o '"x_slot":"[0-9]*"' "$W/u24.out" | head -1)"
  [ -n "$s23" ] && [ -n "$s24" ] || fails=$((fails+1))
  [ -n "$s23" ] && [ "$s23" = "$s24" ] && dups=$((dups+1))
  cu shell down --id 23 >/dev/null 2>&1; cu shell down --id 24 >/dev/null 2>&1
done
[ "$fails" = 0 ] && [ "$dups" = 0 ] && ok "K9 three rounds of two concurrent ups: every up succeeded on its own display (0 failures, 0 duplicate slots)" || bad "K9 slot race" "rounds with a failed up: $fails, rounds with a shared slot: $dups"
( cu shell up --id 25 --adapter xvfb --size 337x203 >"$W/s1.out" 2>&1 ) & ( cu shell up --id 25 --adapter xvfb --size 337x203 >"$W/s2.out" 2>&1 ) & wait
n_ok="$(cat "$W/s1.out" "$W/s2.out" | grep -c '"ok":true')"
n_x="$(ps -eo args | awk '/Xvfb[^ ]* :[0-9]+ -screen 0 337x203x24/ {n++} END {print n+0}')"
[ "$n_ok" = 1 ] && [ "$n_x" = 1 ] && ok "K9 two concurrent ups for ONE id: exactly one succeeded and exactly one Xvfb exists" || bad "K9 same-id race" "successes=$n_ok xvfb-processes=$n_x :: $(cat "$W/s1.out" "$W/s2.out" | grep -E 'REFUSED' | head -1 | cut -c1-120)"
cu shell down --id 25 >/dev/null 2>&1
cu shell up --id 27 --adapter xvfb --size 339x205 >"$W/u27.out" 2>&1
xp="$(CU_STATE_ROOT="$W/state" bash -c "source '$T/core/lib.sh'; rec_get 27 comp_pid")"
if [[ "$xp" =~ ^[0-9]+$ ]] && [ -d "/proc/$xp/fd" ]; then
  holds="$(ls -l "/proc/$xp/fd" 2>/dev/null | grep -c '\.up\.lock')"
  [ "$holds" = 0 ] && ok "K9 the long-lived Xvfb holds NO descriptor of the per-id up lock" || bad "K9 xvfb inherited the up lock" "descriptors on .up.lock: $holds"
else bad "K9 rig: no Xvfb pid recorded for id 27" "$(head -c 200 "$W/u27.out")"; fi
cu shell down --id 27 >/dev/null 2>&1

echo "── K10 the per-id lock is not re-entrant ──"
o="$(env CU_STATE_ROOT="$W/state" bash -c "source '$T/core/lib.sh'; source '$T/core/govern.sh'; inner() { with_up_lock 5 echo INNER_RAN; }; with_up_lock 5 inner; echo rc=\$?" 2>&1 | tr '\n' ' ')"
case "$o" in *LOCK_REENTRANT*) case "$o" in *INNER_RAN*) bad "K10 the nested body still ran" "$o" ;; *) ok "K10 a nested with_up_lock is REFUSED LOCK_REENTRANT and its body never ran" ;; esac ;; *) bad "K10 re-entrant lock" "$o" ;; esac
o="$(env CU_STATE_ROOT="$W/state" bash -c "source '$T/core/lib.sh'; source '$T/core/govern.sh'; with_up_lock 5 echo SINGLE_OK; echo rc=\$?" 2>&1 | tr '\n' ' ')"
case "$o" in *SINGLE_OK*rc=0*) ok "K10 control: a single with_up_lock still runs its body" ;; *) bad "K10 single lock" "$o" ;; esac

echo "── K11 a tmux server that survives kill-server keeps the record ──"
o="$(env CU_STATE_ROOT="$W/state" bash -c "
  source '$T/core/lib.sh'; source '$T/core/surface.sh'
  rec_set 7 adapter existing
  tmux() { return 0; }          # every tmux call succeeds and kill-server does nothing: the server SURVIVES
  ( surface_down 7 ); echo rc=\$?
  [ -e \"\$(rec_file 7)\" ] && echo RECORD_KEPT || echo RECORD_CLEARED" 2>&1 | tr '\n' ' ')"
case "$o" in *TEARDOWN_INCOMPLETE*RECORD_KEPT*) ok "K11 a surviving tmux server -> TEARDOWN_INCOMPLETE and the record is KEPT for the retry" ;; *) bad "K11 tmux survivor" "$o" ;; esac

echo "── K12/K13 adjudicated findings, pinned by probe ──"
# K12: the sampler's no-display sentinel is "0 /dev/null". The rm sits inside `if [ -f "$f" ]`, and /dev/null is a
# character device, so it is never reached - proven with an rm that reports instead of deleting (a non-root rm
# of /dev/null would fail anyway; this holds for root too).
o="$(env CU_STATE_ROOT="$W/state" bash -c "source '$T/core/lib.sh'; source '$T/core/govern.sh'; rm() { echo RM_CALLED \"\$@\"; }; c3_sampler_stop '0 /dev/null'; echo DONE" 2>&1 | tr '\n' ' ')"
case "$o" in *RM_CALLED*) bad "K12 the sampler stop reached rm for the /dev/null sentinel" "$o" ;; *DONE*) ok "K12 stopping the no-display sampler never calls rm on /dev/null" ;; *) bad "K12 probe" "$o" ;; esac
# K13: an `existing` binding owns no process, so a crashed instance leaves only a record; `shell down` must clear it
o="$(env CU_STATE_ROOT="$W/state" bash -c "source '$T/core/lib.sh'; source '$T/core/surface.sh'; rec_set 28 adapter existing x_slot 77; ( surface_down 28 ) >/dev/null 2>&1; [ -e \"\$(rec_file 28)\" ] && echo LEFT || echo CLEARED" 2>&1 | tail -1)"
[ "$o" = CLEARED ] && ok "K13 a stale existing-adapter record is cleared by down (the display is not blocked forever)" || bad "K13 stale existing record" "$o"

echo; printf ' CORE-ATTACKS: PASS %d · FAIL %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

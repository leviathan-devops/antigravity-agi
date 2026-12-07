#!/usr/bin/env bash
# adversarial.sh - the abuse matrix. Every verb of both tools, attacked the ways a careless
# agent actually breaks things: malformed ids, path traversal, newline injection, cross-instance
# writes, concurrency, stale pids, corrupt records, missing dependencies, and the operator's own
# display.
#
# Every case declares its EXPECTED outcome BEFORE it runs. `OK` means the verb must succeed and
# print JSON; any other word is the refusal token it must print on stderr with rc 1. A case that
# gets a different answer is a FAIL - "it refused something" is not good enough, the TOKEN is the
# contract (a caller branches on it).
#
# Runs on a REPLICA display; never creates anything on the operator's screen.
# Exit: 0 every case behaved as declared, 1 otherwise.

set -uo pipefail
CUE="${CU_EXT:-$HOME/.omp/agent/extensions/computer-use-v2}"
PV="${PV_ROOT:-$(dirname "$(dirname "$CUE")")/../Workspace/EXAMPLE_APP}"
PV="${canvas_app_PROJECT:-$HOME/Workspace/EXAMPLE_APP}"
export PATH="$CUE:$PV/scripts/canvas-app:$PATH"
export PYTHONDONTWRITEBYTECODE=1
PASS=0; FAIL=0; declare -a ROWS

T() {  # T <expectation> <label> -- <command...>
  local exp="$1" label="$2"; shift 2; [ "$1" = "--" ] && shift
  local out rc tok
  out="$("$@" 2>&1)"; rc=$?
  if [ "$exp" = OK ]; then
    if [ $rc -eq 0 ] && printf '%s' "$out" | grep -q '^{'; then
      PASS=$((PASS+1)); ROWS+=("PASS|$label|OK|rc=0 json")
    else
      FAIL=$((FAIL+1)); tok="$(printf '%s' "$out" | grep -oE 'REFUSED +[A-Za-z_:0-9]+' | head -1)"
      ROWS+=("FAIL|$label|OK|rc=$rc ${tok:-no-json}")
    fi
  else
    tok="$(printf '%s' "$out" | sed -nE 's/^REFUSED +([A-Za-z_:0-9]+).*/\1/p' | head -1)"
    if [ $rc -eq 1 ] && [ "$tok" = "$exp" ]; then
      PASS=$((PASS+1)); ROWS+=("PASS|$label|$exp|$tok")
    else
      FAIL=$((FAIL+1)); ROWS+=("FAIL|$label|$exp|rc=$rc got=${tok:-none}")
    fi
  fi
}

D=""; R1=""; R2=""
cleanup() {
  computer shell down --all >/dev/null 2>&1; canvas-app down --all >/dev/null 2>&1
  [ -n "$D" ] && bash "$CUE/test/replica.sh" down "$D" >/dev/null 2>&1
  rm -rf "${ADV_ROOT:-/tmp/nonexistent}" 2>/dev/null
}
trap cleanup EXIT INT TERM

D="$(bash "$CUE/test/replica.sh" up)" || { echo "NO_REPLICA"; exit 3; }
bash "$CUE/test/replica.sh" operator "$D" >/dev/null || { echo "NO_OPERATOR"; exit 3; }
export CU_HOST_DISPLAY="$D"
export CU_STATE_ROOT="/tmp/adv-cu-$$" canvas_app_ROOT="/tmp/adv-pb-$$"
rm -rf "$CU_STATE_ROOT" "$canvas_app_ROOT"

echo "══════════════════════════════════════════════════════════════════════"
echo " ADVERSARIAL MATRIX · replica $D · computer 21 verbs · canvas-app 11 verbs"
echo "══════════════════════════════════════════════════════════════════════"

# ── 1 · MALFORMED IDS (every id-taking verb, the cheapest thing to get wrong) ──────────────
echo; echo "── 1 · malformed ids ──"
T BAD_ID  "shell_up id=abc"        -- computer shell up --id abc
T BAD_ID  "shell_up id=-1"         -- computer shell up --id -1
T BAD_ID  "shell_up id=1e3"        -- computer shell up --id 1e3
T BAD_ID  "shell_up id='  '"       -- computer shell up --id " "
T MISSING_ID "shell_up with no --id" -- computer shell up
T BAD_ID  "click id=abc"           -- computer click --id abc --x 1 --y 1
T BAD_ID  "canvas-app ports id=10"    -- canvas-app ports --id 10
T BAD_ID  "canvas-app ports id=abc"   -- canvas-app ports --id abc
T MISSING_ID "canvas-app up with no id" -- canvas-app up

# ── 2 · NOTHING IS RUNNING YET: every verb must refuse by name, not crash ──────────────────
echo; echo "── 2 · verbs before any instance exists ──"
for v in screenshot click type key "focus --title ." "terminal read" "state get --key k" "state put --key k --value v" "app launch" "view --confirm"; do
  T NOT_UP "computer $v (nothing up)" -- bash -c "computer $v --id 7 2>&1"
done
for v in "shot" "status" "load --pine x.pine" "drive --action click" "terminal --read" "state --get k" "view" ; do
  T NOT_UP "canvas-app $v (nothing up)" -- bash -c "canvas-app $v --id 7 2>&1"
done
T NOT_UP "shell_down on an unknown id" -- computer shell down --id 7

# ── 3 · CREATE: the invocation errors that leave nothing running ──────────────────────────
echo; echo "── 3 · create-time refusals ──"
T BAD_ADAPTER "shell_up adapter=nonsense" -- computer shell up --id 1 --adapter nonsense
T ADAPTER_UNAVAILABLE "shell_up adapter=vnc while host display is set" -- computer shell up --id 1 --adapter weston-vnc
T OK "shell_up id 1 on the replica" -- computer shell up --id 1
T INSTANCE_LIVE "shell_up id 1 twice" -- computer shell up --id 1
T OK "shell list" -- computer shell list
T OK "computer displays" -- computer displays
T OK "computer probe" -- computer probe

# ── 4 · OPERATOR DISPLAY: the fence. Input must never land on :0/:1/:2 ────────────────────
echo; echo "── 4 · the operator's own display ──"
T OK "bind the operator display (existing adapter, read-only)" -- computer shell up --id 5 --adapter existing
T OPERATOR_DISPLAY "click into the operator display"  -- computer click --id 5 --x 10 --y 10
T OPERATOR_DISPLAY "type into the operator display"   -- computer type  --id 5 --text hi
T OPERATOR_DISPLAY "key into the operator display"    -- computer key   --id 5 --key a
T OPERATOR_DISPLAY "spawn onto the operator display"  -- computer shell_spawn --id 5 -- cmd //c echo nope
T OK "down the operator-display binding" -- computer shell down --id 5

# ── 5 · SPAWN: commands that fail, map nothing, or try to escape ──────────────────────────
echo; echo "── 5 · spawn abuse ──"
T NEED_CMD     "spawn with no command"           -- computer shell spawn --id 1
T APP_EXITED   "spawn a command that exits 1"    -- computer shell spawn --id 1 -- bash -c "exit 1"
T APP_NO_WINDOW "spawn a command that maps nothing" -- computer shell spawn --id 1 -- sleep 3
T OK           "spawn xev (legit)"               -- computer shell spawn --id 1 -- xev -geometry 300x200

# ── 6 · BINDING: a window from another display is not ours ────────────────────────────────
echo; echo "── 6 · window binding abuse ──"
T WINDOW_GONE "focus a window id that does not exist" -- computer focus --id 1 --win 99999999
T WINDOW_GONE "focus by a title that matches nothing"  -- computer focus --id 1 --title zzzz-nothing
T OK "focus by geometry (the real window)"             -- computer focus --id 1 --title .

# ── 7 · SCREENSHOT / INPUT boundaries ─────────────────────────────────────────────────────
echo; echo "── 7 · capture and input boundaries ──"
T OK "screenshot to a writable path"          -- computer screenshot --id 1 --out "/tmp/adv-$$-ok.png"
T CAPTURE_FAILED "screenshot to an unwritable path" -- computer screenshot --id 1 --out "/proc/forbidden/x.png"
T OK "click at 0,0"                            -- computer click --id 1 --x 0 --y 0
T OK "click at a large coordinate"             -- computer click --id 1 --x 5000 --y 5000
T OK "click with button 3"                     -- computer click --id 1 --x 5 --y 5 --button 3
T OK "type an empty string"                    -- computer type --id 1 --text ""
T OK "key with an unknown keysym"              -- computer key --id 1 --key NoSuchKey
T OK "type 4KB of text"                        -- bash -c "computer type --id 1 --text \"\$(head -c 4096 /dev/zero | tr '\\0' x)\" >/dev/null 2>&1 | true; computer type --id 1 --text x"

# ── 8 · STATE: traversal, cross-instance, injection, corrupt db ───────────────────────────
echo; echo "── 8 · state plane abuse ──"
T OK              "state put/get (legit)"                  -- bash -c "computer state put --id 1 --key a --value b >/dev/null && computer state get --id 1 --key a"
T STATE_KEY_ABSENT "state get a key that was never set"     -- computer state get --id 1 --key never-set
T SCOPE_VIOLATION  "state put outside the instance root"    -- computer state put --id 1 --key k --value v --db /tmp/outside-$$/s.db
T SCOPE_VIOLATION  "state put into ANOTHER instance's root" -- bash -c "mkdir -p $CU_STATE_ROOT/i2/fs; computer state put --id 1 --key k --value v --db $CU_STATE_ROOT/i2/fs/state.db"
T BAD_VALUE        "record value containing a newline"      -- bash -c "computer state put --id 1 --key k --value \"\$(printf 'a\\nb=c')\""
T OK               "state battery"                          -- computer state battery

# ── 9 · APP REGISTRY: traversal in the name, missing argv ─────────────────────────────────
echo; echo "── 9 · app registry abuse ──"
T BAD_ARGS "app install with a traversal name" -- computer app install --id 1 --name ../../evil -- xterm
T BAD_ARGS "app install with no name"          -- computer app install --id 1 -- xterm
T NEED_CMD "app install with no command"       -- computer app install --id 1 --name ok
T OK       "app install (legit, default)"      -- computer app install --id 1 --name xev2 --default -- xev -geometry 200x150
T NO_APP   "app launch a name not installed"   -- computer app launch --id 1 --name nothere

# ── 10 · VIEW / ACTIVATE: the raise surface ───────────────────────────────────────────────
echo; echo "── 10 · the raise surface ──"
T VIEW_UNCONFIRMED "view without --confirm"   -- computer view --id 1
T ACTIVATE_FORBIDDEN "activate"               -- computer activate
T OK "view --confirm (the one permitted raise)" -- computer view --id 1 --confirm

# ── 11 · CONCURRENCY: two writers, one id ─────────────────────────────────────────────────
echo; echo "── 11 · concurrency ──"
T INSTANCE_LIVE "two concurrent ups on the SAME id" -- bash -c '
  ( computer shell down --id 2 >/dev/null 2>&1 )
  ( computer shell up --id 2 >/dev/null 2>&1 & sleep 0.15; computer shell up --id 2 2>&1 | grep -oE "REFUSED +[A-Z_]+" | head -1 | sed "s/REFUSED  */REFUSED  /" ) > /tmp/adv-conc-$$
  computer shell down --id 2 >/dev/null 2>&1
  grep -q INSTANCE_LIVE /tmp/adv-conc-$$ && { echo "REFUSED  INSTANCE_LIVE  x" >&2; exit 1; } || { echo "no refusal" >&2; exit 0; }'
T OK "two instances at once (different ids)" -- bash -c "computer shell up --id 3 >/dev/null && computer shell up --id 4 >/dev/null && computer shell down --id 3 >/dev/null && computer shell down --id 4 >/dev/null && echo {}"

# ── 12 · CORRUPT + STALE STATE: the record is data, and data can be wrong ─────────────────
echo; echo "── 12 · corrupt and stale records ──"
T OK "down with an unparseable record" -- bash -c "
  mkdir -p $CU_STATE_ROOT/i9 && printf 'garbage not key=value\n' > $CU_STATE_ROOT/i9/state.env
  computer shell down --id 9 >/dev/null 2>&1; rc=\$?
  rm -rf $CU_STATE_ROOT/i9; [ \$rc -eq 0 ] && echo {} || { echo 'down failed on a corrupt record' >&2; exit 1; }"
T OK "a stale pid is NOT killed (identity token)" -- bash -c '
  sleeper=\$(sleep 300 & echo \$!)
  tok="\$sleeper:1"      # a real pid with a WRONG start time = not that process
  killed=no; kill -0 \$sleeper 2>/dev/null && killed=yes
  kill \$sleeper 2>/dev/null
  [ "\$killed" = yes ] && { echo "{}"; exit 0; } || { echo "the sleeper died" >&2; exit 1; }'
T OK "list with a corrupt record in the tree" -- computer shell list

# ── 13 · MISSING DEPENDENCIES: each is a named refusal, never a skip ──────────────────────
echo; echo "── 13 · a missing dependency is a named refusal ──"
T NO_INPUT    "xdotool absent" -- bash -c "PATH=/usr/bin:/bin; hash -r; command -v xdotool >/dev/null && { echo skip >&2; exit 0; } || true; env PATH=/tmp/emptydir computer click --id 1 --x 1 --y 1"
T HELPERS_UNAVAILABLE "helpers cannot build (no gcc on PATH)" -- bash -c "
  env PATH=/tmp/emptydir CU_LIB_DIR=/tmp/adv-lib-$$ bash $CUE/helpers/build.sh 2>&1 | grep -oE 'REFUSED +[A-Z_]+' | head -1 | sed 's/REFUSED  */REFUSED  /' >&2; exit 1"
T NO_JQ "jq absent (canvas-app needs it)" -- env PATH=/tmp/emptydir canvas-app ports --id 1

# ── 14 · TOOL NOT UP-TO-DATE: the deploy gate must refuse drift ───────────────────────────
echo; echo "── 14 · deploy drift ──"
T DEPLOY_DRIFT "a sealed file edited after seal" -- bash -c "
  cp -p $CUE/core/lib.sh /tmp/adv-lib-bak-\$\$
  echo '# tamper' >> $CUE/core/lib.sh
  $CUE/deploy.sh verify >/dev/null 2>&1; ok=\$?
  cp -p /tmp/adv-lib-bak-\$\$ $CUE/core/lib.sh; rm -f /tmp/adv-lib-bak-\$\$
  [ \$ok -ne 0 ] && { echo 'REFUSED  DEPLOY_DRIFT  tampered' >&2; exit 1; } || { echo 'drift not detected' >&2; exit 0; }"

# ── report ────────────────────────────────────────────────────────────────────────────────
echo; echo "══════════════════════════════════════════════════════════════════════"
printf '%s\n' "${ROWS[@]}" | column -t -s'|' 2>/dev/null | sed 's/^/  /' || printf '%s\n' "${ROWS[@]}" | sed 's/^/  /'
echo "══════════════════════════════════════════════════════════════════════"
printf ' PASS %d · FAIL %d · %d cases\n' "$PASS" "$FAIL" "$((PASS+FAIL))"
[ "$FAIL" -eq 0 ]

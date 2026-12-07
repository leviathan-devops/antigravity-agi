#!/usr/bin/env bash
# lib.sh - shared by every core script. Sourced, never executed.
#
#   refuse TOKEN detail...      print "REFUSED  TOKEN  -  detail" on stderr, append one row
#                               to the refusal ledger (blueprint section 11), exit 1
#   need BIN TOKEN              refuse TOKEN unless BIN is on PATH
#   require_id N                refuse BAD_ID unless N is a non-negative integer
#   rec_get ID KEY / rec_set ID KEY VALUE [KEY VALUE ...]
#                               the per-instance record: one KEY=VALUE line per key
#   jesc STRING                 JSON-escape a string (no jq dependency)
#
# THE RULE THIS FILE ENFORCES: every outcome is a loud refusal with a TOKEN or a clear
# result. There is no third state, and no function here substitutes one artifact for another.

CU_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CU_UID="$(id -u)"

# ONE registry per host. A different root per caller is how compositors leaked in the
# first build (four roots, four orphaned compositors), so the root is derived, not chosen:
# only CU_STATE_ROOT overrides it, and the test harness is the only caller that sets it.
ROOT="${CU_STATE_ROOT:-${XDG_RUNTIME_DIR:-/tmp/cu-$CU_UID}/computer-use}"
LIBDIR="${CU_LIB_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/computer-use/lib}"
LEDGER="$ROOT/refusals.jsonl"
mkdir -p "$ROOT" 2>/dev/null

# the host display the operator lives on. Empty on a host with none (a cloud box).
host_display() { printf '%s' "${CU_HOST_DISPLAY:-${DISPLAY:-}}"; }

jesc() {
  local s="$1"
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\t'/\\t}; s=${s//$'\r'/}
  printf '%s' "$s"
}

# ── the refusal ledger: the learn loop (blueprint section 11) ────────────────────────────
ledger_row() {
  printf '{"token":"%s","detail":"%s","instance":"%s","at":"%s"}\n' \
    "$(jesc "$1")" "$(jesc "$2")" "$(jesc "${CU_CTX_ID:-}")" "$(date -Is)" >> "$LEDGER" 2>/dev/null
}

refuse() {
  local token="$1"; shift
  local detail="$*"
  printf 'REFUSED  %s  —  %s\n' "$token" "$detail" >&2
  ledger_row "$token" "$detail"
  exit 1
}

need() {
  command -v "$1" >/dev/null 2>&1 || refuse "$2" "$1 is not installed"
}

# require_explicit_id FLAGVALUE: the caller must NAME the instance. A missing --id silently
# meaning "instance 0" drives the wrong computer, so absence is a refusal.
require_explicit_id() {
  [ -n "${1:-}" ] || refuse MISSING_ID "this action drives one instance - pass --id N (there is no default instance)"
  require_id "$1"
}

require_id() {
  # CANONICAL decimal 0..99: a leading zero makes bash arithmetic read the id as OCTAL (08 aborts, 010
  # becomes 8), and an unbounded id maps past 65535 in every port derived from it (5900+id, 2200+id)
  [[ "${1:-}" =~ ^(0|[1-9][0-9]?)$ ]] || refuse BAD_ID "instance id must be a canonical decimal 0..99, got '${1:-}'"
  CU_CTX_ID="$1"; ID="$1"
}

# idir ID -> the instance directory. The id is validated HERE, at the one place every path is built from it:
# rec_get/rec_set/rec_append/rec_clear, state_get/state_put and the adapters' `rm -rf` all interpolated the raw
# value, so an id like ../../x escaped $ROOT (a write, or a delete) and each caller had to remember require_id.
# A bad id prints its refusal on stderr and answers a SENTINEL path that is never a real instance - not an
# empty string, because "$d/state.env" with an empty $d is /state.env.
idir() {
  if [[ "${1:-}" =~ ^(0|[1-9][0-9]?)$ ]]; then printf '%s/i%s' "$ROOT" "$1"; return 0; fi
  printf 'REFUSED  BAD_ID  —  instance id must be a canonical decimal 0..99, got %q\n' "${1:-}" >&2
  printf '%s/.refused-bad-id' "$ROOT"
  return 1
}

# ── the per-instance record ──────────────────────────────────────────────────────────────
# One KEY=VALUE line per key, written under flock so two writers can never interleave.
# A value may not contain a newline: it would forge a second key.
rec_file() { printf '%s/state.env' "$(idir "$1")"; }

# a record KEY is [a-z_][a-z0-9_]*: rec_set enforced that on write, but rec_get interpolated its key
# into a grep REGEX, so 'x.' matched 'xy=' and 'a[' broke the pattern. Validate, then compare exactly.
rec_key_ok() { [[ "${1:-}" =~ ^[a-z_][a-z0-9_]*$ ]]; }
rec_get() {
  local f; f="$(rec_file "$1")"
  rec_key_ok "${2:-}" || { echo "REFUSED  BAD_KEY  —  record key '${2:-}'" >&2; return 2; }
  [ -f "$f" ] || return 1
  awk -v k="$2" 'index($0, k "=") == 1 { print substr($0, length(k) + 2); found = 1; exit } END { exit !found }' "$f"
}

# _rec_txn MODE ID KEY VALUE [KEY VALUE ...]   MODE = set | append
# rec_set and rec_append were two copies of one read-modify-write and had drifted apart (one validated, one
# masked its own refusals). It is now ONE transaction:
#   - every pair is validated BEFORE the file is touched, in the caller's shell, so a bad key keeps its own token
#     (BAD_KEY / BAD_VALUE) instead of being rewritten to RECORD_WRITE_FAILED by the subshell's exit status, and a
#     bad pair cannot leave a half-applied record;
#   - the scratch file is a unique mktemp in the instance dir ("$f.tmp.$$" collided for two writers sharing a $$);
#   - a failed copy, filter, append or rename is an error (the old `cp || : > tmp` TRUNCATED the record on a failed
#     copy, and the `grep > tmp.n; mv` pair ignored I/O errors); grep's rc 1 (no line left) is normal, 2 is not.
_rec_txn() {
  local mode="$1" id="$2"; shift 2
  local d f i; d="$(idir "$id")" || refuse BAD_ID "instance id '$id'"; f="$(rec_file "$id")"
  local -a args=("$@")
  [ $(( ${#args[@]} % 2 )) -eq 0 ] || refuse BAD_ARGS "record writes take KEY VALUE pairs, got ${#args[@]} arguments"
  for ((i = 0; i < ${#args[@]}; i += 2)); do
    rec_key_ok "${args[i]}" || refuse BAD_KEY "record key '${args[i]}'"
    case "${args[i+1]}" in *$'\n'*) refuse BAD_VALUE "record value for '${args[i]}' has a newline" ;; esac
  done
  mkdir -p "$d" || refuse RECORD_WRITE_FAILED "cannot create $d"
  (
    flock -x 9 || exit 1
    local tmp k v cur rc
    tmp="$(mktemp "$d/.rec.XXXXXX")" || exit 1
    if [ -f "$f" ]; then cp "$f" "$tmp" || { rm -f "$tmp"; exit 1; }; fi
    for ((i = 0; i < ${#args[@]}; i += 2)); do
      k="${args[i]}"; v="${args[i+1]}"
      if [ "$mode" = append ]; then
        cur="$(awk -v k="$k" 'index($0, k "=") == 1 { print substr($0, length(k) + 2); exit }' "$tmp")"
        v="${cur:+$cur }$v"
      fi
      grep -v "^$k=" "$tmp" > "$tmp.n"; rc=$?
      [ "$rc" -le 1 ] || { rm -f "$tmp" "$tmp.n"; exit 1; }
      printf '%s=%s\n' "$k" "$v" >> "$tmp.n" || { rm -f "$tmp" "$tmp.n"; exit 1; }
      mv -f "$tmp.n" "$tmp" || { rm -f "$tmp" "$tmp.n"; exit 1; }
    done
    mv -f "$tmp" "$f" || { rm -f "$tmp"; exit 1; }
  ) 9>"$d/.rec.lock" || refuse RECORD_WRITE_FAILED "could not write $f"
}
rec_set() { local id="$1"; shift; _rec_txn set "$id" "$@"; }

# rec_clear takes the SAME lock rec_set/rec_append hold for their read-modify-write: an unlocked rm
# raced them, and a writer's `mv` then resurrected a record that had just been cleared.
rec_clear() {
  local d f; d="$(idir "$1")" || refuse BAD_ID "instance id '$1'"; f="$(rec_file "$1")"
  [ -d "$d" ] || return 0
  # `flock -x 9; rm` ran the rm even when flock FAILED (a `;`), so a bad fd or a contended lock still deleted the
  # record unlocked and its status was rm's. The lock is the precondition, not a courtesy.
  ( flock -x 9 || exit 1; rm -f "$f" ) 9>"$d/.rec.lock" || refuse RECORD_WRITE_FAILED "could not clear $f"
}

# rec_append ID KEY VALUE: add VALUE to the space-separated list at KEY, atomically. The read AND the write
# happen under the same flock (one _rec_txn), so two concurrent spawns cannot lose a pid.
rec_append() { _rec_txn append "$1" "$2" "$3"; }

# ── processes ────────────────────────────────────────────────────────────────────────────
# A ZOMBIE is dead: it holds no resource, cannot be signalled and only awaits its parent's wait().
# `kill -0` succeeds on one, so every liveness test below excludes state Z - otherwise a teardown waits
# the full TERM/KILL ladder on a process that is already gone and then reports it as a survivor.
pid_is_zombie() { [ "$(awk '{ sub(/^.*\) /, ""); print $1 }' "/proc/${1:-0}/stat" 2>/dev/null)" = Z ]; }
pid_alive() { [ -n "${1:-}" ] && kill -0 "$1" 2>/dev/null && ! pid_is_zombie "$1"; }

# A pid alone is not an identity: once the process exits the number can be reused by an
# unrelated process, and signalling it would kill the wrong thing (the scoped-teardown
# guarantee C5 is "this instance and nothing else"). A TOKEN is "pid:starttime", where the
# start time (clock ticks since boot, /proc/<pid>/stat field 22) never repeats for a pid.
pid_start() { awk '{ sub(/^.*\) /, ""); print $20 }' "/proc/$1/stat" 2>/dev/null; }
pid_token() { local s; s="$(pid_start "$1")"; [ -n "$s" ] && printf '%s:%s' "$1" "$s"; }
tok_pid()   { printf '%s' "${1%%:*}"; }
# alive AND the same process that was recorded. A bare pid (no start time) never matches.
tok_alive() {
  local p="${1%%:*}" st="${1#*:}"
  [ "$p" != "$1" ] && [ -n "$st" ] && [ "$(pid_start "$p")" = "$st" ]
}

# Kill a whole process group (every compositor/app is started under setsid, so pgid==pid):
# TERM, wait up to ~3s for it to be gone, then KILL. Returns 0 once nothing is left.
group_alive() {
  local m; [ -n "${1:-}" ] || return 1
  # without pgrep the question cannot be answered: "dead" would let kill_group/kill_tok report a group gone while its
  # members live. Unknown is treated as ALIVE - the caller then waits and reports the survivor, never a false success.
  command -v pgrep >/dev/null 2>&1 || return 0
  for m in $(pgrep -g "$1" 2>/dev/null); do pid_is_zombie "$m" || return 0; done
  return 1
}
# kill_group PID: ONLY for a group this shell has just started itself (an adapter's compositor, a
# guest's qemu) - its identity is known because we are its parent. It is NOT for recorded pids: those
# go through kill_tok, which re-checks the start time. The argument is still validated, because an
# unvalidated pid is a weapon: 1 signals init, 0 and our own pid/group signal US ('kill -TERM -0'
# kills the caller's whole process group), and a non-numeric string is passed to kill as an option.
kill_group() {
  local p="${1:-}" i own
  [ -n "$p" ] || return 0
  [[ "$p" =~ ^[0-9]+$ ]] && [ "$p" -gt 1 ] \
    || { printf 'kill_group: refusing pid [%s] (must be a number greater than 1)\n' "$p" >&2; return 1; }
  own="$(ps -o pgid= -p $$ 2>/dev/null | tr -d ' ')"
  # an empty $own (ps missing, a transient failure) made `[ "$p" != "" ]` true for every pid, so the guard
  # passed exactly when it could not check - and TERM went to this shell's own group
  [[ "$own" =~ ^[0-9]+$ ]] || { printf 'kill_group: cannot determine this shell'"'"'s own process group; refusing to signal anything\n' >&2; return 1; }
  [ "$p" != "$$" ] && [ "$p" != "$own" ] \
    || { printf 'kill_group: refusing to signal this shell'"'"'s own process group (%s)\n' "$p" >&2; return 1; }
  group_alive "$p" || pid_alive "$p" || return 0
  kill -TERM "-$p" 2>/dev/null || kill -TERM "$p" 2>/dev/null
  for i in $(seq 1 30); do group_alive "$p" || pid_alive "$p" || return 0; sleep 0.1; done
  kill -KILL "-$p" 2>/dev/null || kill -KILL "$p" 2>/dev/null
  for i in $(seq 1 20); do group_alive "$p" || pid_alive "$p" || return 0; sleep 0.1; done
  return 1
}
# Is signalling the group of TOKEN safe RIGHT NOW? True only when the recorded leader is still
# the same process, or the leader is gone and the group still has members (a pid cannot be
# reused while a process group with that id exists, so those members are the old group's).
# FALSE when the pid number was reused by a different process: that is not ours to signal.
tok_group_ours() {
  local p="${1%%:*}" st="${1#*:}" cur
  [[ "$p" =~ ^[0-9]+$ ]] && [ "$p" -gt 1 ] && [ "$p" != "$1" ] && [ -n "$st" ] || return 1
  cur="$(pid_start "$p")"
  if [ -n "$cur" ]; then
    [ "$cur" = "$st" ] || return 1              # the pid number now belongs to someone else
    pid_is_zombie "$p" && { group_alive "$p"; return; }   # a dead leader: ours only while its group has a live member
    return 0
  fi
  group_alive "$p"
}
# kill the group of a recorded TOKEN: identity is re-checked before EACH signal, so a pid that
# exits and is reused mid-teardown can never have an unrelated group TERM/KILLed (C5).
kill_tok() {
  local tok="$1" p sig i
  tok_group_ours "$tok" || return 0
  p="$(tok_pid "$tok")"
  for sig in TERM KILL; do
    tok_group_ours "$tok" || return 0
    kill -"$sig" "-$p" 2>/dev/null || { [ "$(pid_start "$p")" = "${tok#*:}" ] && kill -"$sig" "$p" 2>/dev/null; }
    for i in $(seq 1 30); do tok_group_ours "$tok" || return 0; sleep 0.1; done
  done
  tok_group_ours "$tok" && return 1
  return 0
}

# ── ports ────────────────────────────────────────────────────────────────────────────────
# A port is HELD iff a LISTEN row exists for it. MEASURED 2026-10-26 in this environment:
# `ss -p`, `fuser` and `lsof` all fail to name the owner of a live listener (the row has no
# users:(...) column), so an ownerless LISTEN row is a LIVE listener with an invisible owner.
# An earlier version of this file called that case "a socket the kernel is draining" and
# treated it as free - wrong twice over: a socket in LISTEN state cannot be draining, and the
# result was that a stranger's server on a port went undetected (pb_claim returned 0).
# port_listening PORT: 0 = LISTENING, 1 = FREE, 2 = the question could not be answered (a bad port, or
# ss failed). The old form returned 1 for BOTH "free" and "ss broke", and `port_free` was its negation,
# so a probe failure read as a free port - a fail-open on every claim built on it.
port_listening() {
  [[ "${1:-}" =~ ^[0-9]+$ ]] && [ "$1" -ge 1 ] && [ "$1" -le 65535 ] || return 2
  command -v ss >/dev/null 2>&1 || return 2
  local out; out="$(ss -ltnH "sport = :$1" 2>&1)" || return 2
  case "$out" in *[Ee]rror*|*annot*) return 2 ;; esac
  [ -n "$out" ]
}
port_free() { port_listening "$1"; [ $? -eq 1 ]; }
# best-effort owner pid ("" when it cannot be seen - which does NOT mean the port is free)
port_owner() { ss -ltnpH "sport = :$1" 2>/dev/null | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2; }

# ── flag parsing ─────────────────────────────────────────────────────────────────────────
# parse_flags "$@" fills FLAG[...] from `--key value` pairs, booleans from the BOOL list,
# and REST[...] from everything after a bare `--`.
declare -gA FLAG=()
declare -ga REST=()
BOOL_FLAGS=" --json --all --orphans --default --confirm --no-enter --read "
parse_flags() {
  FLAG=(); REST=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --) shift; REST=("$@"); return 0 ;;
      --*)
        if [[ "$BOOL_FLAGS" == *" $1 "* ]]; then FLAG["${1#--}"]=1; shift
        else
          [ $# -ge 2 ] || refuse BAD_ARGS "flag $1 needs a value"
          FLAG["${1#--}"]="$2"; shift 2
        fi ;;
      *) refuse BAD_ARGS "unexpected argument '$1'" ;;
    esac
  done
}
flag() { printf '%s' "${FLAG[$1]:-${2:-}}"; }

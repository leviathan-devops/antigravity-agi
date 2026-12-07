#!/usr/bin/env bash
# probe.sh - L0. Capability detection, by RUNNING things (blueprint section 4).
#
#   probe.sh            print the capability record as one JSON object
#
# INVARIANT: every field is the result of running a probe, never of parsing a config file.
# This file names no compositor: each surface adapter probes itself and returns its own
# evidence (A10), and this file orders them. A probe that cannot run yields an adapter
# marked unavailable with the failing reason; it never guesses.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/lib.sh"
. "$HERE/runtime.sh"

need jq NO_JQ

# The order IS the preference (adapters/order, one name per line): the first AVAILABLE adapter is
# selected. adapters/explicit lists adapters that are probed and REPORTED but never auto-selected:
# `existing` binds the OPERATOR'S OWN display, so choosing it because nothing else worked would turn
# "no compositor available" (a refusal) into "silently drive the operator's screen".
# Both files are strict: one [a-z0-9-]+ name per line - no blanks, spaces, CR, paths or duplicates. A
# malformed line used to be interpolated straight into `bash "$HERE/adapters/$a.sh"`.
read_adapter_list() {   # FILE -> names on stdout; refuses BAD_ADAPTER_LIST naming the line
  local f="$1" n=0 line
  [ -r "$f" ] || refuse BAD_ADAPTER_LIST "cannot read $f"
  while IFS= read -r line || [ -n "$line" ]; do
    n=$((n+1))
    [[ "$line" =~ ^[a-z0-9-]+$ ]] || refuse BAD_ADAPTER_LIST "$f line $n is '$line' - one [a-z0-9-]+ adapter name per line"
    [ -x "$HERE/adapters/$line.sh" ] || refuse BAD_ADAPTER_LIST "$f line $n names '$line' but adapters/$line.sh is not an executable file"
    printf '%s\n' "$line"
  done < "$f"
}
# read_adapter_list runs in a COMMAND SUBSTITUTION, not a `< <(...)` process substitution: a process
# substitution's exit status is never reported, so its `refuse` ended only the producer, mapfile still
# returned 0, `|| exit $?` never fired and the probe went on with a TRUNCATED list (the lines read before the bad one).
_ord="$(read_adapter_list "$HERE/adapters/order")"    || exit $?
_exp="$(read_adapter_list "$HERE/adapters/explicit")" || exit $?
SURFACE_ORDER=();    [ -z "$_ord" ] || mapfile -t SURFACE_ORDER    <<<"$_ord"
SURFACE_EXPLICIT=(); [ -z "$_exp" ] || mapfile -t SURFACE_EXPLICIT <<<"$_exp"
[ "${#SURFACE_ORDER[@]}" -gt 0 ] || refuse BAD_ADAPTER_LIST "adapters/order is empty"
dups="$(printf '%s\n' "${SURFACE_ORDER[@]}" "${SURFACE_EXPLICIT[@]}" | sort | uniq -d | head -1)"
[ -z "$dups" ] || refuse BAD_ADAPTER_LIST "adapter '$dups' is listed twice"

kernel="$(uname -s)"; arch="$(uname -m)"
native=false; [ "$kernel" = Linux ] && native=true

adapters_json=""; selected=""
# A probe's answer is JSON or it is nothing: parsed by jq, not matched with substrings (the substring test
# read `"available": true` - with a space - as unavailable, and `tail -1` of a pretty-printed object as a
# lone `}`). stderr is NOT merged into the stream: a warning line must not become the "answer".
probe_one() {   # NAME -> one compact JSON object on stdout; echoes it, sets AVAIL
  local a="$1" raw out prc
  # a probe is bounded (a hung adapter stalled the whole capability record) and its EXIT STATUS counts: a crashing probe
  # that still printed a JSON object was accepted, and with several objects the last one won
  need timeout NO_PROBE
  raw="$(timeout 60 bash "$HERE/adapters/$a.sh" probe 2>/dev/null)"; prc=$?
  if [ "$prc" -ne 0 ]; then
    out="$(jq -nc --arg a "$a" --arg r "probe exited $prc$([ "$prc" = 124 ] && echo ' (timed out after 60s)')" '{adapter:$a,available:false,reason:$r,evidence:{}}')"
  else
    out="$(jq -cs 'map(select(type=="object")) | if length==1 and (.[0].available|type=="boolean") then .[0] else empty end' <<<"$raw" 2>/dev/null)"
    if [ -z "$out" ]; then
      out="$(jq -nc --arg a "$a" --arg o "$(printf '%s' "$raw" | tail -c 200)" '{adapter:$a,available:false,reason:("probe did not print exactly one JSON object: "+$o),evidence:{}}')"
    fi
  fi
  printf '%s' "$out"
}
for a in "${SURFACE_ORDER[@]}"; do
  out="$(probe_one "$a")"
  adapters_json="${adapters_json:+$adapters_json,}$out"
  if [ -z "$selected" ] && [ "$(jq -r '.available' <<<"$out")" = true ]; then selected="$a"; fi
done
for a in "${SURFACE_EXPLICIT[@]}"; do                 # reported, never auto-selected
  adapters_json="${adapters_json:+$adapters_json,}$(probe_one "$a")"
done

socks=""
for s in /tmp/.X11-unix/X*; do [ -e "$s" ] && socks="${socks:+$socks,}$(jq -nc --arg s "$s" '$s')"; done

bin() { command -v "$1" 2>/dev/null || true; }
runtime="$(runtime_select 2>/dev/null || true)"

# the document is ASSEMBLED BY jq: kernel/arch/paths were interpolated with printf %s, so a path holding a
# quote or backslash produced invalid JSON that every consumer then choked on
jq -nc \
  --arg kernel "$kernel" --arg arch "$arch" --argjson native "$native" \
  --argjson adapters "[$adapters_json]" --argjson socks "[${socks}]" \
  --arg sqlite3 "$(bin sqlite3)" --arg bun "$(bin bun)" --arg bwrap "$(bin bwrap)" --arg unshare "$(bin unshare)" \
  --arg tmux "$(bin tmux)" --arg node "$(bin node)" --arg qemu "$(bin "$(qemu_for_host)")" \
  --arg xdotool "$(bin xdotool)" --arg import "$(bin import)" \
  --arg runtime "$runtime" --arg selected "$selected" \
  '{os:{kernel:$kernel,arch:$arch,native_linux:$native},
    surface:{adapters:$adapters,x_sockets:$socks},
    state:{sqlite3:$sqlite3,bun:$bun,bwrap:$bwrap,unshare:$unshare},
    runtime:{tmux:$tmux,node:$node,bun:$bun,qemu:$qemu,xdotool:$xdotool,import:$import},
    selected:{runtime:(if $runtime=="" then null else $runtime end), surface:(if $selected=="" then null else $selected end), state:"scoped-store"}}'

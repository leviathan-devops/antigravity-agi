#!/usr/bin/env bash
# boot.sh - L1, the NON-Linux runtime (blueprint sections 9 and 7A).
#
#   boot.sh guest   ID              boot a Linux guest under QEMU and bring the instance up INSIDE it
#   boot.sh agentos ID              the agentOS runtime (a Worker); see below
#   boot.sh forward ACTION [ARGS..] run any `computer` action inside the guest that owns the instance
#
# THE OPERATOR'S RULE: the VM is not needed when the native runtime is Linux. This file is
# reached ONLY through runtime_select, which on a Linux host always answers `native` (the
# detector A8 proves it). It is for a macOS/Windows host: the guest self-hosts the whole
# computer, and the host's drive path is byte-identical because the guest runs THE SAME CLI.
#
# THE GUEST'S SURFACE IS SERVED, never hidden (contract C6): QEMU's own framebuffer is served
# on 127.0.0.1:(5900 + 50 + id) with -vnc, and the guest's compositor serves a second display on
# the forwarded port, so a human can look at it with a VNC client.
#
# A guest that does not boot is REFUSED GUEST_BOOT_FAILED with QEMU's own log tail. The native
# path is NEVER used as a silent fallback: a fallback that produces a DIFFERENT computer is
# false success.
#
# REQUIREMENTS: qemu-system-x86_64, ssh, and CU_GUEST_IMAGE: a bootable qcow2 built from
# guest/rootfs/manifest.txt that carries the tool at /opt/computer-use and an sshd with the
# key in CU_GUEST_KEY. guest/rootfs/assert.sh is the presence assertion that image must pass.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/../lib.sh"

guest_ports() { printf '%s %s %s' "$((2200 + $1))" "$((5950 + $1))" "$((6200 + $1))"; }   # ssh, qemu vnc, guest display

guest_ssh() {   # ID -> prints the ssh argv prefix
  local id="$1" ssh_p; read -r ssh_p _ _ <<<"$(guest_ports "$id")"
  # ONE ARGUMENT PER LINE so `mapfile -t ssh < <(guest_ssh ID)` yields a real argv. A single
  # space-joined string became ONE element and exec'd a binary literally named "ssh -p ...".
  # the guest's host key is PINNED (op_guest writes known_hosts from the image's recorded key before anything connects):
  # accept-new on a predictable port (2200+id) trusted whoever answered FIRST, so a local process that bound the port
  # before qemu did became the "guest" and every later forward ran through it
  printf '%s\n' ssh -p "$ssh_p" -i "${CU_GUEST_KEY:-$HOME/.ssh/id_ed25519}" \
    -o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o "UserKnownHostsFile=$(idir "$id")/known_hosts" \
    -o ConnectTimeout=5 -o BatchMode=yes root@127.0.0.1
}

op_guest() {
  require_id "$1"; local id="$ID" d img ssh_p vnc_p gd_p i
  d="$(idir "$id")"; mkdir -p "$d"; img="${CU_GUEST_IMAGE:-}"
  need qemu-system-x86_64 NO_RUNTIME; need ssh NO_RUNTIME
  [ -n "$img" ] || refuse GUEST_IMAGE_ABSENT "CU_GUEST_IMAGE is not set. The guest is a qcow2 built from $HERE/rootfs/manifest.txt (weston, Xwayland, Xvfb, chromium, node, tmux, sshd and this tool); build it, then export CU_GUEST_IMAGE=<path>"
  [ -s "$img" ] || refuse GUEST_IMAGE_ABSENT "CU_GUEST_IMAGE='$img' does not exist or is empty"
  read -r ssh_p vnc_p gd_p <<<"$(guest_ports "$id")"
  # ONE boot per instance at a time: the port check, `rm -f qemu.pid`, the daemonize and the record write were not
  # exclusive, so two boots of the same id both saw the ports free and the second qemu stole the forwards. fd 8 is
  # closed for qemu below, otherwise the daemon would hold the lock for its whole life.
  # the pinned host key: recorded beside the image when it was built; without it nothing can be authenticated
  local hk="$img.hostkey"
  [ -s "$hk" ] || refuse GUEST_HOSTKEY_ABSENT "no recorded host key at $hk - the guest cannot be authenticated (record it: ssh-keyscan -t ed25519 the booted image)"
  [[ "$(cat "$hk")" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]] || refuse GUEST_HOSTKEY_ABSENT "$hk is not a single 'ssh-ed25519 <key>' line"
  printf '[127.0.0.1]:%s %s\n' "$ssh_p" "$(cat "$hk")" > "$d/known_hosts"
  exec 8>"$d/.boot.lock"
  flock -n 8 || refuse INSTANCE_LIVE "a guest boot for instance $id is already in progress"
  local prc
  for p in "$ssh_p" "$vnc_p" "$gd_p"; do
    # 0 listening / 1 free / 2 UNKNOWN: `port_listening && refuse` read 2 as free, and macOS - this file's main
    # consumer - has no `ss`, so the check was always skipped there
    port_listening "$p"; prc=$?
    [ "$prc" -ne 2 ] || refuse PORT_UNKNOWN "cannot tell whether guest port $p is free (ss missing or failing) - refusing to boot blind"
    [ "$prc" -ne 0 ] || refuse PORT_TAKEN "guest port $p is already listening (owner may be invisible)"
  done
  local accel=tcg; [ -r /dev/kvm ] && [ -w /dev/kvm ] && accel=kvm
  : > "$d/guest-serial.log"
  rm -f "$d/qemu.pid"
  # SIGNAL-SAFE and ONE cleanup path. The trap is installed BEFORE qemu starts (it used to follow the daemonize, so
  # a refusal in between left a running VM), reads the pidfile itself when $qpid is not yet known, and is
  # idempotent (the failure paths used to kill and clear, then `refuse` fired the EXIT trap, which killed and
  # cleared again). The pid is the one qemu wrote into the pidfile this function just deleted, i.e. a group
  # THIS shell started - kill_group's contract.
  local qpid=""
  UP_DONE=0
  guest_abort() {
    [ "${UP_DONE:-1}" = 0 ] || return 0
    UP_DONE=1
    [[ "$qpid" =~ ^[0-9]+$ ]] || qpid="$(cat "$d/qemu.pid" 2>/dev/null)"
    [[ "$qpid" =~ ^[0-9]+$ ]] && kill_group "$qpid" 2>/dev/null
    rec_clear "$id"
  }
  trap guest_abort EXIT; trap 'exit 130' INT TERM
  # THE GUEST CPU (F-205, measured 2026-11-03): qemu's default model hides AVX2, and bun (the session registry's runtime) then never returns
  # from its normal code paths - every registry call hung, so the tool inside refused nothing and answered nothing. With the host's CPU
  # (KVM) the same claim answers in 0 s. TCG emulates `max`, which includes AVX2.
  local cpu=max; [ "$accel" = kvm ] && cpu=host
  qemu-system-x86_64 -machine "accel=$accel" -cpu "$cpu" -m "${CU_GUEST_MEM:-2048}" -smp 2 \
    -drive "file=$img,if=virtio,snapshot=on" \
    -nic "user,hostfwd=tcp:127.0.0.1:$ssh_p-:22,hostfwd=tcp:127.0.0.1:$gd_p-:6000" \
    -vga std -vnc "127.0.0.1:$((vnc_p - 5900))" -serial "file:$d/guest-serial.log" \
    -daemonize -pidfile "$d/qemu.pid" >"$d/qemu.log" 2>&1 8>&- \
    || refuse GUEST_BOOT_FAILED "qemu did not start: $(tail -3 "$d/qemu.log" | tr '\n' ' ')"
  for i in $(seq 1 50); do
    [ -s "$d/qemu.pid" ] && qpid="$(cat "$d/qemu.pid")" && break
    sleep 0.1
  done
  [[ "$qpid" =~ ^[0-9]+$ ]] && pid_alive "$qpid" \
    || refuse GUEST_BOOT_FAILED "qemu produced no live numeric pid in $d/qemu.pid"
  rec_set "$id" comp_pid "$qpid" comp_tok "$(pid_token "$qpid")" adapter guest runtime guest \
          guest_ssh "$ssh_p" vnc_port "$vnc_p" guest_display "$gd_p" up_at "$(date -Is)"

  # the guest must ANSWER, not merely have a process
  local -a ssh
  mapfile -t ssh < <(guest_ssh "$id")
  for i in $(seq 1 90); do
    "${ssh[@]}" true 2>/dev/null && break
    pid_alive "$qpid" || { refuse GUEST_BOOT_FAILED "qemu exited — serial tail: $(tail -3 "$d/guest-serial.log" | tr '\n' ' ')"; }
    sleep 2
  done
  "${ssh[@]}" true 2>/dev/null || { refuse GUEST_BOOT_FAILED "sshd never answered on :$ssh_p within 180s — serial tail: $(tail -3 "$d/guest-serial.log" | tr '\n' ' ')"; }
  # THE GUEST RUNS THE TOOL THE HOST JUST PROVED. The image carries a payload frozen when it was BUILT; this boot
  # is `snapshot=on`, so anything written here is discarded at shutdown and the frozen copy would come back every
  # time - a guest silently running last week's tool (measured: the installed image had no sealed manifest at all).
  # The host's sealed tree (460 KB) is streamed in over the same ssh channel, tar to tar (no rsync in the guest),
  # into a sibling directory and swapped in with one rename, so a broken transfer never leaves a half-written
  # /opt/computer-use. The transfer is verified byte-for-byte against the sealed manifest BEFORE anything runs.
  local tool_root; tool_root="$(cd "$HERE/../.." && pwd)"
  tar -C "$tool_root" --exclude=./.git -cf - . \
    | "${ssh[@]}" 'rm -rf /opt/computer-use.new && mkdir -p /opt/computer-use.new && tar -C /opt/computer-use.new -xf - && rm -rf /opt/computer-use && mv /opt/computer-use.new /opt/computer-use' \
    || { refuse GUEST_SYNC_FAILED "could not stream the tool into the guest at /opt/computer-use"; }
  "${ssh[@]}" "cd /opt/computer-use && grep '^[0-9a-f]\{64\}  ~/.omp/agent/extensions/computer-use-v2/' MANIFEST.sha256 | sed 's#^\(.\{64\}  \)~/.omp/agent/extensions/computer-use-v2/#\1#' | sha256sum -c" >"$d/sync.out" 2>&1 \
    || { refuse GUEST_SYNC_FAILED "the tool inside the guest differs from the sealed manifest: $(grep -v ': OK$' "$d/sync.out" | head -3 | tr '\n' ' ')"; }
  "${ssh[@]}" "bash /opt/computer-use/core/guest/rootfs/assert.sh" >"$d/assert.out" 2>&1 \
    || { refuse GUEST_IMAGE_INCOMPLETE "the guest is missing binaries: $(head -3 "$d/assert.out" | tr '\n' ' ')"; }
  # the tool inside the guest is session-scoped like the host's (W5: it refused NO_SESSION because none was passed); the session is
  # validated to [A-Za-z0-9._-] before it reaches the guest's command line
  local sess="${CU_SESSION_ID:-}"
  [[ "$sess" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{3,79}$ ]] || refuse NO_SESSION "the guest boot needs the host's session (CU_SESSION_ID), got '${sess:0:40}'"
  # BOUNDED and RECORDED (W5: an unbounded in-guest `shell up` hung 7 minutes with no output anywhere): its stdout+stderr go to guest-up.out
  "${ssh[@]}" "timeout ${CU_GUEST_UP_S:-120} /opt/computer-use/computer shell up --id $id --session $sess" >"$d/guest-up.out" 2>&1 \
    || { refuse GUEST_BOOT_FAILED "the tool inside the guest refused 'shell up' (rc $?): $(tail -3 "$d/guest-up.out" | tr '\n' ' ')"; }
  rec_set "$id" guest_ready 1   # forwarding is allowed only from here: the record is published EARLY (the abort trap needs it)
  UP_DONE=1
  flock -u 8; exec 8>&-
}

op_forward() {   # SESSION VERB ARGS... : run an action inside the guest that owns --id, as SESSION
  local sess="$1"; shift
  [[ "$sess" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{3,79}$ ]] || refuse NO_SESSION "a forwarded action needs the host's session, got '${sess:0:40}'"
  local id="" a prev=""
  for a in "$@"; do [ "$prev" = "--id" ] && id="$a"; prev="$a"; done
  [ -n "$id" ] || refuse MISSING_ID "forwarded actions must carry --id"
  require_id "$id"; id="$ID"
  [ "$(rec_get "$id" adapter 2>/dev/null || true)" = guest ] || refuse NOT_UP "instance $id is not a guest instance"
  # a half-booted guest has a record (adapter=guest) but has not synced, asserted or come up: it is not forwardable yet
  [ "$(rec_get "$id" guest_ready 2>/dev/null || true)" = 1 ] || refuse NOT_UP "guest instance $id is still booting (or its boot failed) - not ready to forward"
  local -a ssh
  mapfile -t ssh < <(guest_ssh "$id")
  # the arguments travel as NUL-delimited DATA on stdin and guest/rootfs/forward.sh rebuilds the argv in the guest.
  # `printf %q` built a command LINE in bash's $'..' syntax that the guest's login shell had to parse. On the current image
  # (busybox ash 1.37) that was measured to work; the NUL form removes the dependence on the guest shell's dialect.
  local out rc=0 gp hp
  # the session goes RIGHT AFTER THE VERB: appended at the end it landed after a `--` and became the spawned app's argument
  # (W5: `shell spawn -- xev` ran `xev --session w5-guest`, which exited on the unknown flag)
  out="$(printf '%s\0' "$1" --session "$sess" "${@:2}" | "${ssh[@]}" "bash /opt/computer-use/core/guest/rootfs/forward.sh")" || rc=$?
  # a frame captured INSIDE the guest is useless to the agent on the host: screenshot/look copy it back into the instance dir and
  # report the HOST path (the guest path is kept beside it)
  case "$1" in screenshot|look)
    gp="$(jq -r '.path // empty' <<<"$out" 2>/dev/null)"
    if [ "$rc" -eq 0 ] && [ -n "$gp" ]; then
      [[ "$gp" =~ ^/[A-Za-z0-9._/-]+\.png$ ]] || refuse CAPTURE_FAILED "the guest reported an unusable frame path '${gp:0:80}'"
      hp="$(idir "$id")/guest-$(basename "$gp")"
      "${ssh[@]}" "cat '$gp'" > "$hp" && [ -s "$hp" ] || refuse CAPTURE_FAILED "could not copy the guest frame $gp to the host"
      out="$(jq -c --arg hp "$hp" --arg gp "$gp" '.path = $hp | .guest_path = $gp | .runtime = "guest"' <<<"$out")"
    fi ;;
  esac
  printf '%s\n' "$out"; return "$rc"
}

op_agentos() {
  refuse AGENTOS_UNAVAILABLE "the agentOS runtime (a WASM Linux on a Worker) is blueprint section 16B, Phase Two, and is not built in this version. Run on a Linux host, or on a non-Linux host with QEMU and CU_GUEST_IMAGE."
}

case "${1:-}" in
  guest)   op_guest "${2:?id}" ;;
  agentos) op_agentos ;;
  forward)    shift; op_forward "${CU_SESSION_ID:-}" "$@" ;;
  forward-as) shift; op_forward "$@" ;;
  *)       refuse BAD_VERB "boot.sh: unknown op '${1:-}' (guest|agentos|forward)" ;;
esac

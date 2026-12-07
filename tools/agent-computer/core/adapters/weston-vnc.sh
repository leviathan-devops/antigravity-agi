#!/usr/bin/env bash
# weston-vnc - the SAME compositor, served on a VNC port instead of drawn on a host display.
#
#   weston-vnc.sh probe        one JSON object: {adapter, available, reason, evidence}
#   weston-vnc.sh up ID [WxH]  start it, print its X slot
#
# Selected when the operator is remote, the host has no display, or weston-x11 is
# unavailable. A remote operator looks at it by connecting to 5900+id (contract C6).
# The drive path is byte-identical to weston-x11 because the display string is identical.
#
# MEASURED 2026-10-26: `weston --backend=vnc-backend.so --xwayland ...` logs
# "Output 'vnc' enabled with head(s) vnc", reports "xserver listening on display :3",
# and adds zero windows to the operator's display.
# FLAG NOTE (measured): the port flag is `--port=PORT`. `--vnc-port` is fatal
# ("unhandled option"). TLS needs `--vnc-tls-cert` and `--vnc-tls-key`.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/../lib.sh"
. "$HERE/../govern.sh"

backend_module() { ls /usr/lib/*/libweston-*/vnc-backend.so 2>/dev/null | head -1; }
vnc_port_for() { printf '%s' "$((5900 + $1))"; }

op_probe() {
  local reason="" w_ver="" mod
  command -v weston >/dev/null 2>&1   || reason="weston is not installed"
  [ -z "$reason" ] && ! command -v Xwayland >/dev/null 2>&1 && reason="Xwayland is not installed"
  [ -z "$reason" ] && ! command -v openssl >/dev/null 2>&1 && reason="openssl is not installed (the VNC backend needs a TLS certificate)"
  [ -z "$reason" ] && { w_ver="$(weston --version 2>&1 | head -1)"; case "$w_ver" in *eston*) ;; *) reason="weston --version did not answer: $w_ver";; esac; }
  [ -z "$reason" ] && { mod="$(backend_module)"; [ -n "$mod" ] || reason="weston's vnc backend module is not installed"; }
  local avail=false; [ -z "$reason" ] && avail=true
  printf '{"adapter":"weston-vnc","available":%s,"reason":"%s","evidence":{"weston":"%s","backend":"%s"}}\n' \
    "$avail" "$(jesc "$reason")" "$(jesc "$w_ver")" "$(jesc "${mod:-}")"
}

op_up() {
  require_id "$1"; local id="$ID" size="${2:-1626x931}"
  [[ "$size" =~ ^[0-9]+x[0-9]+$ ]] || refuse BAD_ARGS "size must be WxH, got '$size'"
  local w="${size%x*}" h="${size#*x}"
  [ "$w" -ge 64 ] && [ "$h" -ge 64 ] || refuse BAD_ARGS "size must be at least 64x64"
  local d rt log port tls
  d="$(idir "$id")"; rt="$d/rt"; log="$d/compositor.log"; port="$(vnc_port_for "$id")"
  mkdir -p "$d"
  need weston COMPOSITOR_ABSENT; need Xwayland XWAYLAND_ABSENT; need openssl TLS_CERT_FAILED

  # AP-25 MADE UNREACHABLE. weston-vnc consumes no window on a host display, so choosing it on a
  # machine that HAS a display silently deletes the product the operator asked to see ("a headed
  # window on my screen that I can click into"). vnc is reachable ONLY where no display exists.
  # the guard needs xdpyinfo and timeout to ANSWER: without them `DISPLAY=.. timeout 3 xdpyinfo` fails (127) and the
  # guard read "no display" on a headed host. A guard that cannot check refuses; the display is read ONCE.
  need xdpyinfo NO_SURFACE; need timeout NO_SURFACE
  local hd; hd="$(host_display)"
  if [ -n "$hd" ] && DISPLAY="$hd" timeout 3 xdpyinfo >/dev/null 2>&1; then
    refuse VNC_NEEDS_NO_DISPLAY "a display ($hd) is answerable, so weston-vnc would render no window for the operator - use weston-x11; vnc exists for a host with no display (contract C6)"
  fi

  # port_listening answers 0 listening / 1 free / 2 UNKNOWN: `if port_listening` treated 2 as free. Only a
  # definite 1 proceeds; a weston that then loses the bind race is reported by COMPOSITOR_FATAL below.
  port_listening "$port"; local prc=$?
  [ "$prc" -ne 2 ] || refuse PORT_UNKNOWN "cannot tell whether vnc port $port is free (ss missing or failing) - refusing to bind blind"
  if [ "$prc" -eq 0 ]; then
    refuse PORT_TAKEN "vnc port $port is held by pid $(port_owner "$port" | grep . || echo '(owner not visible)') - not this instance"
  fi

  # Generate the pair under the per-instance lock and rename it atomically. A
  # shared cert/key let two boots interleave writes and expose a half-written key.
  tls="$d/tls"; mkdir -p "$tls"; chmod 700 "$tls"
  exec 8>"$d/.tls.lock"; flock -x 8
  if [ ! -s "$tls/cert.pem" ] || [ ! -s "$tls/key.pem" ]; then
    local tmpcert tmpkey
    tmpcert="$(mktemp "$tls/cert.XXXXXX")"; tmpkey="$(mktemp "$tls/key.XXXXXX")"
    chmod 600 "$tmpcert" "$tmpkey"
    openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -keyout "$tmpkey" \
      -out "$tmpcert" -subj "/CN=computer-use-$id" >/dev/null 2>&1 \
      || { rm -f "$tmpcert" "$tmpkey"; refuse TLS_CERT_FAILED "openssl could not generate a certificate in $tls"; }
    mv -f "$tmpcert" "$tls/cert.pem"; mv -f "$tmpkey" "$tls/key.pem"
  fi
  chmod 600 "$tls/key.pem"; chmod 644 "$tls/cert.pem"
  exec 8>&-

  rm -rf "$rt"; mkdir -p "$rt"; chmod 700 "$rt"; : > "$log"
  local before; before="$(c3_snapshot)"

  env -u WAYLAND_DISPLAY XDG_RUNTIME_DIR="$rt" \
      setsid weston --backend=vnc-backend.so --xwayland --socket="computer-use$id" \
        --width="$w" --height="$h" --idle-time=0 --port="$port" \
        --vnc-tls-cert="$tls/cert.pem" --vnc-tls-key="$tls/key.pem" >> "$log" 2>&1  6>&- 7>&- 8>&- 9>&- &
  local wpid=$!
  UP_PID="$wpid"; UP_DONE=0
  up_abort() { [ "${UP_DONE:-1}" = 0 ] && kill_group "$UP_PID" 2>/dev/null; }
  trap up_abort EXIT; trap 'exit 130' INT TERM

  local slot="" have_out=0 i
  for i in $(seq 1 100); do
    grep -q "Output 'vnc' enabled" "$log" 2>/dev/null && have_out=1
    slot="$(grep -oE 'xserver listening on display :[0-9]+' "$log" 2>/dev/null | grep -oE '[0-9]+$' | head -1)"
    [ -n "$slot" ] && [ "$have_out" = 1 ] && break
    pid_alive "$wpid" || { kill_group "$wpid"; refuse COMPOSITOR_FATAL "weston exited — $(tail -3 "$log" | tr '\n' ' ')"; }
    sleep 0.2
  done
  [ "$have_out" = 1 ] || { kill_group "$wpid"; refuse COMPOSITOR_NO_OUTPUT "no \"Output 'vnc' enabled\" line — $log"; }
  [ -n "$slot" ]      || { kill_group "$wpid"; refuse NO_XWAYLAND "weston never reported an xserver — $log"; }
  [ "$slot" -ge 3 ] 2>/dev/null || { kill_group "$wpid"; refuse SLOT_FORBIDDEN ":$slot is in the operator's range (:0/:1/:2)"; }
  DISPLAY=":$slot" timeout 5 xdpyinfo >/dev/null 2>&1 || { kill_group "$wpid"; refuse DISPLAY_DEAD ":$slot does not answer xdpyinfo"; }
  port_listening "$port" || { kill_group "$wpid"; refuse VNC_NOT_LISTENING "nothing listens on :$port"; }

  local after; after="$(c3_snapshot)"
  if ! ( c3_check "$before" "$after" "weston-vnc up" "" ); then kill_group "$wpid"; exit 1; fi

  rec_set "$id" comp_pid "$wpid" comp_tok "$(pid_token "$wpid")" x_slot "$slot" adapter weston-vnc \
          wayland "computer-use$id" vnc_port "$port" size "$size" up_at "$(date -Is)"
  UP_DONE=1
  printf '%s' "$slot"
}

op_view() {
  require_id "$1"
  local p; p="$(rec_get "$ID" vnc_port 2>/dev/null || true)"
  [[ "$p" =~ ^[0-9]+$ ]] || refuse NOT_UP "instance $ID has no recorded vnc port (not up, or a tampered record: '${p}')"
  printf '{"ok":true,"serve":"vnc","port":%s,"note":"connect a VNC client; this instance has no window on a host display"}\n' "$p"
}

case "${1:-}" in
  probe) op_probe ;;
  view)  op_view "${2:?id}" ;;
  up)    op_up "${2:?id}" "${3:-}" ;;
  *)     refuse BAD_VERB "weston-vnc: unknown op '${1:-}' (probe|up|view)" ;;
esac

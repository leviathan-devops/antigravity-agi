#!/usr/bin/env bash
# agent-display.sh v2 — per-agent floating virtual display (MULTI-AGENT SAFE)
#
# v2 2026-10-13 — PRODUCTION HARDENING (operator-mandated). Fixes over v1:
#   DEFECT 1 (sibling clobber): v1 shared /tmp/agent-display.slot + /tmp/weston-agent
#     + /tmp/weston-agent.log across ALL agents -> `app`/`shot` drove WHOEVER wrote
#     last; `up` did `rm -rf` on the SHARED runtime dir (killed siblings' dbus ->
#     their westons died: measured 2026-10-13, X5 stale socket, no owner process).
#     FIX: per-instance state under /tmp/agent-displays/<instance>/ (scope token
#     wins: AGENT_DISPLAY_ID env -> else cwd-derived; the workspace-scoped-state
#     boilerplate law: NEVER a shared global file).
#   DEFECT 2 (kill-them-all): v1 `down` did `pkill -f bin/weston` -> killed EVERY
#     sibling agent's display. FIX: pidfile-scoped process-GROUP kill, mine only.
#   DEFECT 3 (stale host auth): v1 hardcoded .mutter-Xwaylandauth.CBQXV3; GNOME
#     rotates that name per boot (this boot: QUYKW3). FIX: resolve dynamically.
#   DEFECT 4 (no host guard): FIX: refuse_host() chokepoint — :0/:1/:2 are the
#     operator's displays; every slot use passes through it. exit 64.
#   DEFECT 5 (display-wide capture): `shot` now REFUSES WIN=root — window-scoped
#     captures only (operator law, verbatim: "you are explicitly forbidden from
#     doing device level screenshots"). exit 65.
#   DEFECT 6 (file-truth): endpoint probe via xdpyinfo CONNECT, never file
#     existence (stale sockets lie). `up` idempotent + flock'd; `app` refuses a
#     dead display; dead knobs (SIZE/free_slot) made real or dropped.
#
# Usage:
#   agent-display.sh up                       # boot MY weston + report MY display
#   agent-display.sh app <binary> [args...]   # launch a GUI app onto MY display
#   agent-display.sh shot <winid> <out.png>   # capture ONE window of MY display
#   agent-display.sh status                   # slot/pid/endpoint/geometry report
#   agent-display.sh down                     # kill MY weston group only
#
# Env:
#   AGENT_DISPLAY_ID  explicit instance token (RECOMMENDED — tier-1 scope)
#   SIZE              WxH of the weston window (default 1626x931)
#
# LAWS (unchanged from v1, still load-bearing):
#   - lock fabrication for X0..X2 (GNOME Xwayland squats sockets, no locks)
#   - XDG_RUNTIME_DIR + dbus-launch before weston
#   - Electron/browser apps: --ozone-platform=x11; env -u WAYLAND_DISPLAY
#     GDK_BACKEND=x11 (else they leak onto the operator's desktop)
#   - Browsers on MY display MUST also pass --user-data-dir=<my state dir>/
#     chrome-profile — else 7 agents fight one host profile lock.
#   - Snap apps cannot run on foreign displays. Host binaries only.
set -euo pipefail

HOST_DISPLAY="${HOST_DISPLAY:-:1}"
SIZE="${SIZE:-1626x931}"

die() { echo "AGENT-DISPLAY: $*" >&2; exit "${2:-1}"; }

# ── instance identity (tier 1 explicit token → tier 2 cwd-derived) ──────────
if [ -n "${AGENT_DISPLAY_ID:-}" ]; then
  INSTANCE="$AGENT_DISPLAY_ID"
else
  INSTANCE="ws-$(printf '%s' "${PWD:-/default}" | md5sum | cut -c1-8)"
fi
STATEDIR="/tmp/agent-displays/$INSTANCE"
RT="$STATEDIR/runtime"          # per-instance XDG_RUNTIME_DIR (dbus + wl socket)
LOG="$STATEDIR/weston.log"      # per-instance log (v1 shared -> slot misread)
PIDFILE="$STATEDIR/weston.pid"
SLOT_FILE="$STATEDIR/slot"      # per-instance (v1's /tmp/agent-display.slot
                                # is ABANDONED legacy — never read, never write:
                                # writing it would aim OLD-script agents at MY
                                # display = cross-agent input injection)
SOCKET="agent-wl-$INSTANCE"

# ── LAYER 1 CHOKEPOINT: the operator's displays are untouchable ─────────────
refuse_host() {
  local s="${1#:}"
  case "$s" in
    0|1|2) die "REFUSED host display :$s — agent ops on :0/:1/:2 are FORBIDDEN" 64 ;;
  esac
}

# endpoint probe: CONNECT, never file existence (stale sockets lie)
probe() { timeout 5 xdpyinfo -display ":${1#:}" >/dev/null 2>&1; }

my_slot() {
  [ -s "$SLOT_FILE" ] || die "instance [$INSTANCE] has no display — run: AGENT_DISPLAY_ID=$INSTANCE $0 up"
  local s; s="$(cat "$SLOT_FILE")"
  refuse_host "$s"
  echo "$s"
}

resolve_host_auth() {
  if [ -n "${XAUTHORITY:-}" ] && [ -f "$XAUTHORITY" ]; then echo "$XAUTHORITY"; return; fi
  local f; f="$(ls -t /run/user/"$(id -u)"/.mutter-Xwaylandauth.* 2>/dev/null | head -1 || true)"
  [ -n "$f" ] && { echo "$f"; return; }
  echo "/run/user/$(id -u)/.mutter-Xwaylandauth.CBQXV3"  # v1 legacy last resort
}

prep_locks() {
  # GNOME Xwayland holds X0-X2 sockets with no lock files -> fabricate holders
  local n
  for n in 0 1 2; do
    if [ ! -f "/tmp/.X${n}-lock" ] && [ -e "/tmp/.X11-unix/X${n}" ]; then
      printf "%10d\n" 27437 > "/tmp/.X${n}-lock"; chmod 444 "/tmp/.X${n}-lock"
    fi
  done
}

W="${SIZE%x*}"; H="${SIZE#*x}"
case "$W$H" in *[!0-9]*) die "bad SIZE='$SIZE' (want WxH, e.g. 1626x931)" ;; esac

case "${1:-up}" in
  # ─────────────────────────────────────────────────────────────────────────
  up)
    prep_locks
    mkdir -p "$STATEDIR"; chmod 700 "$STATEDIR"
    exec 9>>"$STATEDIR/.up.lock"
    flock -n 9 || die "concurrent 'up' for instance [$INSTANCE] — refusing"
    if [ -s "$SLOT_FILE" ]; then
      s="$(cat "$SLOT_FILE" 2>/dev/null || true)"
      if [ -n "$s" ] && probe "$s"; then
        echo "AGENT_DISPLAY=:$s (already up, instance=$INSTANCE state=$STATEDIR)"
        exit 0
      fi
    fi
    rm -rf "$RT"; mkdir -p "$RT"; chmod 700 "$RT"   # ONLY my own runtime dir
    : > "$LOG"
    HOST_AUTH="$(resolve_host_auth)"
    # ★ DO NOT CALL dbus-launch HERE. 2026-10-25: dbus-launch --sh-syntax makes systemd start a
    #   FRESH dbus.service, and the operator's desktop session is bound to the OLD bus. The bus
    #   replacement tears down and rebuilds the desktop session — which the operator experiences as
    #   "my computer restarted". It also made the FIRST weston fail with
    #   "fatal: failed to create compositor backend", so the next one came up at 1024x600 instead
    #   of the requested size.
    #   INHERIT the session bus that is already running. A nested weston needs no bus of its own:
    #   it is an X11 client on the host display.
    setsid env XDG_RUNTIME_DIR="$RT" DISPLAY="$HOST_DISPLAY" XAUTHORITY="$HOST_AUTH" \
      DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}" \
      sh -c "exec weston --backend=x11-backend.so --xwayland --socket=$SOCKET --idle-time=0 --width=$W --height=$H" \
      > "$LOG" 2>&1 &
    WPID=$!
    echo "$WPID" > "$PIDFILE"
    SLOT=""
    for _ in $(seq 1 40); do
      SLOT="$(sed -n 's/^.*listening on display :\([0-9]\+\).*$/\1/p' "$LOG" 2>/dev/null | head -1)"
      [ -n "$SLOT" ] && break
      kill -0 "$WPID" 2>/dev/null || break
      sleep 0.5
    done
    if [ -z "$SLOT" ]; then
      echo "WESTON FAILED (instance=$INSTANCE)"; tail -n 15 "$LOG" >&2
      rm -f "$PIDFILE"; exit 1
    fi
    refuse_host "$SLOT"
    probe "$SLOT" || { echo "weston reported :$SLOT but endpoint refuses connect (stale socket)"; rm -f "$PIDFILE"; exit 1; }
    echo "$SLOT" > "$SLOT_FILE"
    echo "AGENT_DISPLAY=:$SLOT (instance=$INSTANCE pid=$WPID state=$STATEDIR)"
    ;;
  # ─────────────────────────────────────────────────────────────────────────
  app)   # X11 apps (Electron/browser: also pass --ozone-platform=x11)
    SLOT="$(my_slot)"; BIN="${2:?binary}"; shift 2
    probe "$SLOT" || die "display :$SLOT is DOWN — re-run 'up' first" 66
    setsid env -u WAYLAND_DISPLAY GDK_BACKEND=x11 DISPLAY=":$SLOT" \
      XDG_RUNTIME_DIR="$RT" DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}" \
      "$BIN" "$@" >> "$STATEDIR/apps.log" 2>&1 &
    ;;
  appwl) # wayland-native apps (weston-terminal & co) — v2: `app` strips
         # WAYLAND_DISPLAY (correct for X clients, fatal for wl clients)
    SLOT="$(my_slot)"; BIN="${2:?binary}"; shift 2
    probe "$SLOT" || die "display :$SLOT is DOWN — re-run 'up' first" 66
    setsid env WAYLAND_DISPLAY="$SOCKET" XDG_RUNTIME_DIR="$RT" \
      DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}" \
      "$BIN" "$@" >> "$STATEDIR/apps.log" 2>&1 &
    ;;
  # ─────────────────────────────────────────────────────────────────────────
  shot)
    SLOT="$(my_slot)"; WIN="${2:?win id}"; OUT="${3:?out.png}"
    case "$WIN" in
      root|ROOT|"") die "REFUSED: window-scoped captures only — pass a real window id (WIN=root is a display-wide capture)" 65 ;;
    esac
    import -display ":$SLOT" -window "$WIN" "$OUT"
    [ -s "$OUT" ] || die "capture wrote nothing" 67
    ;;
  # ─────────────────────────────────────────────────────────────────────────
  status)
    if [ ! -s "$SLOT_FILE" ]; then echo "instance=[$INSTANCE] state=$STATEDIR DOWN (no slot)"; exit 1; fi
    SLOT="$(my_slot)"
    PID="$(cat "$PIDFILE" 2>/dev/null || echo '?')"
    ALIVE=no; kill -0 "$PID" 2>/dev/null && ALIVE=yes
    if probe "$SLOT"; then EP=up; else EP=DOWN; fi
    GEO="$(DISPLAY=":$SLOT" xdotool getdisplaygeometry 2>/dev/null | tr '\n' 'x' || echo '??')"
    echo "instance=[$INSTANCE] display=:$SLOT endpoint=$EP pid=$PID alive=$ALIVE geometry=${GEO%x} state=$STATEDIR"
    [ "$EP" = up ]
    ;;
  # ─────────────────────────────────────────────────────────────────────────
  down)
    # SCOPED: kill ONLY this instance's weston process group. Never pkill-wide.
    if [ -s "$PIDFILE" ]; then
      PID="$(cat "$PIDFILE" 2>/dev/null || true)"
      if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
        kill -TERM -- "-$PID" 2>/dev/null || kill -TERM "$PID" 2>/dev/null || true
        for _ in $(seq 1 10); do kill -0 "$PID" 2>/dev/null || break; sleep 0.3; done
        kill -KILL -- "-$PID" 2>/dev/null || true
      fi
      rm -f "$PIDFILE"
    fi
    rm -f "$SLOT_FILE"
    echo "instance [$INSTANCE] display down (scoped — siblings untouched)"
    ;;
  *) echo "usage: $0 {up|app <bin> [args]|appwl <bin> [args]|shot <winid> <out>|status|down}" >&2; exit 2 ;;
esac

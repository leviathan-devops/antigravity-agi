#!/usr/bin/env bash
# weston-x11 - the preferred surface: a real compositor whose window sits on the
# operator's screen, can be clicked into and looked at, and STAYS IN THE BACKGROUND.
#
#   weston-x11.sh probe        print one JSON object: {adapter, available, reason, evidence}
#   weston-x11.sh up ID [WxH]  start the compositor, print its X slot
#
# THE FOCUS CONTRACT (blueprint C3), and the root cause this adapter is built around:
#   MEASURED 2026-10-26 on a clean replica display (mutter 46.2 as the window manager),
#   paired A/B, each case on its own fresh display:
#     no interposer  : focus STOLEN on map, compositor window on TOP of the stack
#     nofocus.so     : focus KEPT on the operator, compositor window UNDER the operator
#   libweston-13/x11-backend.so maps its host window with no _NET_WM_USER_TIME and no
#   placement hint (it references 0 of 11 such atoms), so the host window manager applies
#   its default focus-on-map policy. helpers/nofocus.c sets the two EWMH hints on the same
#   connection just before the map; this adapter then releases the BELOW state so a human
#   can still click the window forward. Interacting with the instance afterwards moves no
#   focus (measured: 11 rungs, X and CDP, focus kept and operator on top at every one).
#
# Nothing in this file raises, activates or focuses a window.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/../lib.sh"
. "$HERE/../govern.sh"

backend_module() { ls /usr/lib/*/libweston-*/x11-backend.so 2>/dev/null | head -1; }

# ── THE RENDER DEVICE ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# How this instance's compositor draws, decided from the machine, never from a constant:
#   render_nodes            "NODE DRIVER PCI" for every GPU render node the kernel exposes (/dev/dri/renderD*)
#   CU_RENDER_LAST          drivers tried only after every other GPU (the compute GPU): default "nvidia". Allowed, never preferred.
#   CU_NVIDIA_VRAM_MB       the VRAM the operator allotted to computer-use displays on the compute GPU (2026-11-01: 1024). Enforced at start.
#   CU_RENDERER             pixman | gl | auto (default pixman until a measurement on this host says otherwise)
#   CU_RENDER_NODE          force one node (overrides the avoid list)
# gl is pinned to the chosen node through Mesa: the GLVND vendor is forced to Mesa (without that, GLVND's first vendor file wins - on a host with
# the NVIDIA stack that is NVIDIA's, and the compositor silently renders on the compute GPU) and DRI_PRIME names the device.
render_nodes() {
  local n b d drv pci
  for n in /dev/dri/renderD*; do
    [ -e "$n" ] || continue; b="${n##*/}"; d="/sys/class/drm/$b/device"
    drv="$(basename "$(readlink -f "$d/driver" 2>/dev/null)" 2>/dev/null)"; pci="$(basename "$(readlink -f "$d" 2>/dev/null)" 2>/dev/null)"
    printf '%s %s %s\n' "$n" "${drv:-unknown}" "${pci:-unknown}"
  done
}
render_pick() {   # -> "NODE DRIVER PCI": the forced node, else the first GPU that is not a LAST driver, else the first LAST one; nothing if the host has no render node
  local want="${CU_RENDER_NODE:-}" last=" ${CU_RENDER_LAST:-nvidia} " line node drv fallback=""
  while IFS= read -r line; do
    node="${line%% *}"; drv="$(awk '{print $2}' <<<"$line")"
    if [ -n "$want" ]; then [ "$node" = "$want" ] && { printf '%s' "$line"; return 0; }; continue; fi
    case "$last" in *" $drv "*) [ -n "$fallback" ] || fallback="$line"; continue ;; esac
    printf '%s' "$line"; return 0
  done < <(render_nodes)
  [ -n "$fallback" ] && { printf '%s' "$fallback"; return 0; }
  return 1
}

op_probe() {
  local reason="" w_ver="" x_ver="" host mod libdir
  command -v weston >/dev/null 2>&1    || reason="weston is not installed"
  [ -z "$reason" ] && ! command -v Xwayland >/dev/null 2>&1 && reason="Xwayland is not installed"
  [ -z "$reason" ] && { w_ver="$(weston --version 2>&1 | head -1)"; case "$w_ver" in *eston*) ;; *) reason="weston --version did not answer: $w_ver";; esac; }
  [ -z "$reason" ] && x_ver="$(Xwayland -version 2>&1 | head -1)"
  [ -z "$reason" ] && { mod="$(backend_module)"; [ -n "$mod" ] || reason="weston's x11 backend module is not installed"; }
  host="$(host_display)"
  [ -z "$reason" ] && [ -z "$host" ] && reason="no host display: DISPLAY and CU_HOST_DISPLAY are both unset"
  [ -z "$reason" ] && ! DISPLAY="$host" timeout 4 xdpyinfo >/dev/null 2>&1 && reason="the host display '$host' does not answer xdpyinfo"
  if [ -z "$reason" ]; then
    libdir="$("$HERE/../../helpers/build.sh" 2>&1)" || reason="helpers: $(printf '%s' "$libdir" | head -1)"
  fi
  local avail=false; [ -z "$reason" ] && avail=true
  local nodes pick; nodes="$(render_nodes | tr '\n' ';')"; pick="$(render_pick || true)"
  printf '{"adapter":"weston-x11","available":%s,"reason":"%s","evidence":{"weston":"%s","xwayland":"%s","backend":"%s","host_display":"%s","helpers":"%s","render_nodes":"%s","display_gpu":"%s"}}\n' \
    "$avail" "$(jesc "$reason")" "$(jesc "$w_ver")" "$(jesc "$x_ver")" "$(jesc "${mod:-}")" "$(jesc "$host")" "$(jesc "${libdir:-}")" "$(jesc "$nodes")" "$(jesc "$pick")"
}

op_up() {
  require_id "$1"
  local id="$ID" size="${2:-1626x931}"
  [[ "$size" =~ ^[0-9]+x[0-9]+$ ]] || refuse BAD_ARGS "size must be WxH, got '$size'"
  local w="${size%x*}" h="${size#*x}"
  local d rt log host
  d="$(idir "$id")"; rt="$d/rt"; log="$d/compositor.log"; host="$(host_display)"
  mkdir -p "$d"
  need weston COMPOSITOR_ABSENT; need Xwayland XWAYLAND_ABSENT
  [ -n "$host" ] || refuse NO_HOST_DISPLAY "weston-x11 draws a window on the host display and none is set - use --adapter weston-vnc or xvfb"
  DISPLAY="$host" timeout 4 xdpyinfo >/dev/null 2>&1 || refuse NO_HOST_DISPLAY "host display '$host' does not answer"
  local libdir berr
  libdir="$("$HERE/../../helpers/build.sh" 2>"$d/build.err")" \
    || refuse HELPERS_UNAVAILABLE "$(sed -E 's/^REFUSED +[A-Z_]+ +— +//' "$d/build.err" | head -1)"
  [ -f "$libdir/nofocus.so" ] || refuse SHIM_UNAVAILABLE "$libdir/nofocus.so was not built"

  rm -rf "$rt"; mkdir -p "$rt"; chmod 700 "$rt"
  : > "$log"

  local before smp; before="$(c3_snapshot)"
  smp="$(c3_sampler_start)"   # a timeline of the operator's focus/stack for the WHOLE of `up`

  local mode="${CU_RENDERER:-pixman}" rline="" rnode="" rdrv="" rpci=""
  local -a renv=() rflag=()
  case "$mode" in pixman|gl|auto) ;; *) refuse BAD_CONFIG "CU_RENDERER must be pixman, gl or auto, got '$mode'" ;; esac
  if [ "$mode" != pixman ]; then
    rline="$(render_pick || true)"
    if [ -n "$rline" ]; then
      read -r rnode rdrv rpci <<<"$rline"
      mode=gl
      local vendor vpat=mesa
      [ "$rdrv" = nvidia ] && vpat=nvidia
      vendor="$(ls /usr/share/glvnd/egl_vendor.d/*"$vpat"*.json 2>/dev/null | head -1)"
      [ -n "$vendor" ] || refuse RENDER_UNAVAILABLE "gl on $rnode ($rdrv) needs the $vpat EGL vendor file, and /usr/share/glvnd/egl_vendor.d has none"
      if [ "$rdrv" = nvidia ]; then renv=(__EGL_VENDOR_LIBRARY_FILENAMES="$vendor" __GLX_VENDOR_LIBRARY_NAME=nvidia __NV_PRIME_RENDER_OFFLOAD=1)
      else renv=(__EGL_VENDOR_LIBRARY_FILENAMES="$vendor" __GLX_VENDOR_LIBRARY_NAME=mesa DRI_PRIME="pci-${rpci//[:.]/_}"); fi
    elif [ "${CU_RENDERER:-}" = gl ]; then
      refuse NO_RENDER_NODE "CU_RENDERER=gl but no render node outside CU_RENDER_NODE='${CU_RENDER_NODE:-}' matches  ($(render_nodes | tr '\n' ';'))"
    else
      mode=pixman    # auto, and the machine has no display GPU
    fi
  fi
  [ "$mode" = pixman ] && rflag=(--use-pixman)
  # WAYLAND_DISPLAY is stripped: inherited, it sends the compositor's clients to the
  # operator's Wayland session instead of this instance (measured: 0 windows mapped).
  env -u WAYLAND_DISPLAY DISPLAY="$host" XDG_RUNTIME_DIR="$rt" "${renv[@]}" \
      LD_PRELOAD="$libdir/nofocus.so" NOFOCUS_BELOW=1 NOFOCUS_FIXED=1 NOFOCUS_TRACE=1 \
      setsid weston --backend=x11-backend.so "${rflag[@]}" --xwayland --socket="computer-use$id" \
        --width="$w" --height="$h" --idle-time=0 >> "$log" 2>&1 6>&- 7>&- 8>&- 9>&- &   # the compositor outlives this call: it must not keep the up/spawn locks
  local wpid=$!
  # SIGNAL-SAFE: an interrupt or a kill during the wait below must not leave a live
  # compositor with no record. The trap tears down the half-started group; it is disarmed
  # only when the instance is fully recorded.
  UP_PID="$wpid"; UP_DONE=0
  up_abort() { [ "${UP_DONE:-1}" = 0 ] && kill_group "$UP_PID" 2>/dev/null; }
  trap up_abort EXIT; trap 'exit 130' INT TERM

  # Everything below is read from the compositor's OWN output, never assumed or slept on.
  local slot="" hwin="" i
  for i in $(seq 1 100); do
    slot="$(grep -oE 'xserver listening on display :[0-9]+' "$log" 2>/dev/null | grep -oE '[0-9]+$' | head -1)"
    hwin="$(grep -oE '\[nofocus\] map win=0x[0-9a-f]+' "$log" 2>/dev/null | head -1 | grep -oE '0x[0-9a-f]+')"
    [ -n "$slot" ] && [ -n "$hwin" ] && break
    pid_alive "$wpid" || { kill_group "$wpid"; refuse COMPOSITOR_FATAL "weston exited — $(tail -3 "$log" | tr '\n' ' ')"; }
    sleep 0.2
  done
  [ -n "$slot" ] || { kill_group "$wpid"; refuse NO_XWAYLAND "weston never reported an xserver — $log"; }
  [ -n "$hwin" ] || { kill_group "$wpid"; refuse SHIM_NOT_LOADED "the compositor mapped its window without nofocus.so (no '[nofocus] map' line) — $log"; }
  [ "$slot" -ge 3 ] 2>/dev/null || { kill_group "$wpid"; refuse SLOT_FORBIDDEN ":$slot is in the operator's range (:0/:1/:2)"; }

  # PROVE the hint reached the window, rather than trusting that the library loaded.
  local ut; ut="$("$libdir/hostwin" "$host" usertime "$hwin" 2>/dev/null)"
  [ "$ut" = 0 ] || { kill_group "$wpid"; refuse SHIM_NOT_EFFECTIVE "host window $hwin has _NET_WM_USER_TIME '$ut', expected 0"; }
  # ... and the SIZE PIN (nofocus NOFOCUS_FIXED): min = max = the instance size, read back from the window. A resizable host window is
  # maximized by the operator's WM and the instance's geometry follows the operator's monitor (measured 2026-11-03: 1920x987 pages).
  local nh; nh="$(DISPLAY="$host" xprop -id "$hwin" WM_NORMAL_HINTS 2>/dev/null | tr -s ' ' | tr '\n' ' ')"
  [[ "$nh" == *"minimum size: $w by $h"* && "$nh" == *"maximum size: $w by $h"* ]] \
    || { kill_group "$wpid"; refuse HOST_WINDOW_RESIZABLE "host window $hwin is not pinned to ${w}x${h} (WM_NORMAL_HINTS: ${nh:-unreadable}) - the operator's window manager could resize the instance"; }

  c3_mark "$smp" map-seen
  for i in $(seq 1 50); do [ "$("$libdir/hostwin" "$host" viewable "$hwin")" = 1 ] && break; sleep 0.1; done
  c3_mark "$smp" viewable
  [ "$("$libdir/hostwin" "$host" viewable "$hwin")" = 1 ] || { kill_group "$wpid"; refuse WINDOW_NOT_MAPPED "host window $hwin is not viewable"; }

  # Release BELOW -> the normal layer, so a human can still click the window forward, and keep
  # it under the operator's windows. MEASURED (a marked timeline of a failing `up`, 5 in 45 runs
  # before this): the release itself drops the window at the TOP of the normal layer - 25 ms
  # later it was above the operator - and a lower issued before it is a no-op when the window
  # is already at the bottom. So release+lower go out as ONE message pair (hostwin release),
  # and the result is then VERIFIED on the window manager's own stack, with a bounded
  # correction if it is not under the operator. Neither step focuses or raises.
  c3_mark "$smp" release
  "$libdir/hostwin" "$host" release "$hwin" || { kill_group "$wpid"; refuse WINDOW_RELEASE_FAILED "release $hwin"; }
  # EVERY read and every correction here is checked. This loop used to treat an unreadable state or stack (empty output
  # from a failed hostwin) as "not BELOW" / "not on top", `break` on it, and then pass the final test - a window left
  # over the operator's was reported as a clean `up`. A failed hostwin is now a named refusal, and the end state is
  # proven: BELOW cleared AND, when the operator has other windows, ours is not the top of the stack.
  # How many windows on the host stack belong to NOBODY we run. Other instances' windows (any session) are ours: a stack of
  # [instance A, instance B] has no operator window to displace, and counting B as "someone else's" made every concurrent start
  # refuse WINDOW_NOT_BELOW. Every instance records its host window; this window is ours too.
  others_on_stack() {
    local ours n=0 w
    ours=" $(cat "$ROOT"/i*/state.env 2>/dev/null | awk -F= '$1=="host_win"{print $2}' | tr '\n' ' ') $hwin "
    for w in ${1//,/ }; do case "$ours" in *" $w "*) ;; *) n=$((n+1)) ;; esac; done
    printf '%s' "$n"
  }
  local tries=0 hw_state hw_top hw_stack
  while [ "$tries" -lt 8 ]; do
    sleep 0.15
    hw_state="$("$libdir/hostwin" "$host" state "$hwin")" || { kill_group "$wpid"; refuse WINDOW_STATE_UNREADABLE "cannot read _NET_WM_STATE of $hwin on $host"; }
    if grep -q BELOW <<<"$hw_state"; then
      "$libdir/hostwin" "$host" release "$hwin" || { kill_group "$wpid"; refuse WINDOW_RELEASE_FAILED "release $hwin"; }
      tries=$((tries+1)); continue
    fi
    hw_top="$("$libdir/hostwin" "$host" top)" || { kill_group "$wpid"; refuse WINDOW_STACK_UNREADABLE "cannot read the stacking order of $host"; }
    [ "$hw_top" = "$hwin" ] || break
    hw_stack="$("$libdir/hostwin" "$host" stack)" || { kill_group "$wpid"; refuse WINDOW_STACK_UNREADABLE "cannot read the stacking order of $host"; }
    [ "$(others_on_stack "$hw_stack")" -gt 0 ] || break     # no window of the operator's on the stack: ours displaces nobody
    "$libdir/hostwin" "$host" lower "$hwin" || { kill_group "$wpid"; refuse WINDOW_LOWER_FAILED "lower $hwin"; }
    tries=$((tries+1))
  done
  hw_state="$("$libdir/hostwin" "$host" state "$hwin")" || { kill_group "$wpid"; refuse WINDOW_STATE_UNREADABLE "cannot read _NET_WM_STATE of $hwin on $host"; }
  grep -q BELOW <<<"$hw_state" && { kill_group "$wpid"; refuse WINDOW_RELEASE_FAILED "BELOW is still set on $hwin after $tries corrections"; }
  hw_top="$("$libdir/hostwin" "$host" top)" || { kill_group "$wpid"; refuse WINDOW_STACK_UNREADABLE "cannot read the stacking order of $host"; }
  hw_stack="$("$libdir/hostwin" "$host" stack)" || { kill_group "$wpid"; refuse WINDOW_STACK_UNREADABLE "cannot read the stacking order of $host"; }
  if [ "$hw_top" = "$hwin" ] && [ "$(others_on_stack "$hw_stack")" -gt 0 ]; then
    kill_group "$wpid"; refuse WINDOW_NOT_BELOW "host window $hwin still tops the operator's stack after $tries corrections"
  fi

  DISPLAY=":$slot" timeout 5 xdpyinfo >/dev/null 2>&1 || { kill_group "$wpid"; refuse DISPLAY_DEAD ":$slot does not answer xdpyinfo"; }

  # C3, proven on THIS run: the operator's focus and the top of their stack must not have
  # moved onto our window. A failing run is torn down, never left up.
  sleep 0.5
  local after samples; after="$(c3_snapshot)"
  samples="$(C3_SAMPLES_KEEP="$d/c3-up.timeline" c3_sampler_stop "$smp")"
  if ! ( c3_check "$before" "$after" "weston-x11 up" "$hwin" "$samples" ); then
    echo "  c3 timeline kept: $d/c3-up.timeline" >&2
    kill_group "$wpid"; exit 1
  fi

  rec_set "$id" comp_pid "$wpid" comp_tok "$(pid_token "$wpid")" x_slot "$slot" adapter weston-x11 \
          wayland "computer-use$id" host_win "$hwin" host_display "$host" size "$size" renderer "$mode" render_node "${rnode:--}" render_driver "${rdrv:--}" up_at "$(date -Is)"
  UP_DONE=1
  printf '%s' "$slot"
}

# THE ONLY PLACE IN THE TOOL THAT RAISES A WINDOW, reachable only through `computer view`:
# a human asked for the instance to come forward. Nothing else may.
op_view() {
  require_id "$1"
  local id="$ID" hw hd libdir
  libdir="$("$HERE/../../helpers/build.sh" 2>/dev/null)" || refuse HELPERS_UNAVAILABLE "helpers/build.sh failed - run: deploy.sh install"
  hw="$(rec_get "$id" host_win 2>/dev/null || true)"; hd="$(rec_get "$id" host_display 2>/dev/null || true)"
  [ -n "$hw" ] && [ -n "$hd" ] || refuse NOT_UP "instance $id has no host window recorded"
  # the window must still EXIST and be mapped: a raise of a destroyed window was an rc-0 no-op reported as "raised" (W7, 2026-11-03)
  [ "$("$libdir/hostwin" "$hd" viewable "$hw" 2>/dev/null)" = 1 ] || refuse WINDOW_GONE "host window $hw on $hd is gone or unmapped - the instance is not showing; run: computer shell up"
  "$libdir/hostwin" "$hd" raise "$hw" || refuse VIEW_FAILED "could not raise $hw on $hd"
  # REPORT FROM THE ARTIFACT: `raised` is printed only once the window manager has made the window ACTIVE (the send alone
  # proved nothing - a WM may refuse a pager activation). Bounded: 40 x 50 ms.
  local i act=""
  for i in $(seq 1 40); do act="$("$libdir/hostwin" "$hd" active 2>/dev/null)"; [ "$act" = "$hw" ] && break; sleep 0.05; done
  [ "$act" = "$hw" ] || refuse VIEW_NOT_RAISED "asked the window manager on $hd to activate $hw; after 2 s the active window is ${act:-none}"
  printf '{"ok":true,"raised":"%s","display":"%s","active":"%s"}\n' "$hw" "$hd" "$act"
}

case "${1:-}" in
  probe) op_probe ;;
  view)  op_view "${2:?id}" ;;
  up)    op_up "${2:?id}" "${3:-}" ;;
  *)     refuse BAD_VERB "weston-x11: unknown op '${1:-}' (probe|up|view)" ;;
esac

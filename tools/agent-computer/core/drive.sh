#!/usr/bin/env bash
# drive.sh - L5. The navigation verbs (blueprint sections 7A/8). Sourced after lib.sh and
# govern.sh.
#
#   drv_displays                 every X display on the host with its window count (v1 verb)
#   drv_focus  ID [--title RE | --win W]   BIND a window of the instance (a record write only)
#   drv_spawn  ID [--cdp PORT] -- ARGV...  launch an app INTO the instance's display
#   drv_screenshot ID [--out F] [--cdp PORT]
#   drv_click / drv_type / drv_key
#
# INVARIANTS:
#   * EVERY X input is scoped to the instance's own display (DISPLAY=":<slot>") and to one
#     window id, so an event can never land on the operator's display or window.
#   * For a BROWSER window the path is CDP (core/cdp.mjs): in-process, it cannot raise.
#   * Nothing here raises, activates or focuses a window. `focus` only records which window
#     later verbs act on.

need xdotool NO_INPUT

# every visible top-level window of the instance display: "<id> <area> <class> <name>"
win_table() {
  local slot="$1" w g cand
  # A CLIENT window (one with a WM_CLASS) is the only thing input can be delivered to; the
  # compositor's own shell surfaces are mapped and named but are not applications. Class-
  # matched windows first; name-only matches are a FALLBACK, used only when no client exists.
  cand="$(DISPLAY=":$slot" xdotool search --onlyvisible --class '.' 2>/dev/null)"
  [ -z "$cand" ] && cand="$(DISPLAY=":$slot" xdotool search --onlyvisible --name '.' 2>/dev/null)"
  for w in $cand; do
    echo "$w"
  done | sort -un | while read -r w; do
    g="$(DISPLAY=":$slot" xdotool getwindowgeometry --shell "$w" 2>/dev/null)" || continue
    # parsed, not eval'd: `eval "$g"` ran whatever the tool printed, and WIDTH/HEIGHT survived from the PREVIOUS
    # window when this one omitted a field - corrupting the area ranking that picks the window to drive
    local WIDTH=0 HEIGHT=0 k v
    while IFS='=' read -r k v; do
      case "$k" in WIDTH) [[ "$v" =~ ^[0-9]+$ ]] && WIDTH="$v" ;; HEIGHT) [[ "$v" =~ ^[0-9]+$ ]] && HEIGHT="$v" ;; esac
    done <<<"$g"
    printf '%s %s %s\n' "$w" "$(( WIDTH * HEIGHT ))" "$(DISPLAY=":$slot" xdotool getwindowname "$w" 2>/dev/null | tr ' ' '_')"
  done
}

slot_of() {
  local s; s="$(rec_get "$1" x_slot 2>/dev/null || true)"
  [ -n "$s" ] || refuse NOT_UP "instance $1 has no display - run: computer shell_up --id $1"
  printf '%s' "$s"
}

# the window a verb acts on: an explicit --win, else the bound one, else the app's window
win_of() {
  local id="$1" w; w="${FLAG[win]:-}"
  [ -n "$w" ] || w="$(rec_get "$id" win 2>/dev/null || true)"
  [ -n "$w" ] || w="$(rec_get "$id" app_win 2>/dev/null || true)"
  [ -n "$w" ] || refuse NO_WINDOW_BOUND "instance $id has no window bound yet - spawn an app, then: computer focus --id $id --title <regex>"
  # a window id is a number (decimal or 0x hex): `-h` as a "window" reached xdotool, import and windowfocus as an OPTION
  [[ "$w" =~ ^([0-9]+|0x[0-9a-fA-F]+)$ ]] || refuse BAD_ARGS "a window id is a number, got '$w'"
  printf '%s' "$w"
}

# REFUSE WINDOW_GONE with the display's current windows, so the caller can re-bind
win_check() {
  local slot="$1" w="$2"
  DISPLAY=":$slot" xdotool getwindowgeometry "$w" >/dev/null 2>&1 && return 0
  refuse WINDOW_GONE "window $w no longer exists on :$slot; current windows: $(win_table "$slot" | tr '\n' ';')"
}

# --cdp PORT drives that port; --cdp 0 forces the X path for this call (the recorded browser
# may be dead, and a recorded port must never trap the instance on CDP forever).
cdp_of() {
  local id="$1" p="${FLAG[cdp]:-}"
  [ "$p" = 0 ] && return 0
  local rec; rec="$(rec_get "$id" cdp 2>/dev/null || true)"
  # the CDP branch of click/type/key returns BEFORE the display fence, so a per-call port is only honoured when it is
  # the port this instance's own spawn recorded: `--cdp <any port>` would otherwise drive someone else's browser
  # (the operator's) with no proof the instance owns it
  if [ -n "$p" ] && [ "$p" != "$rec" ]; then
    refuse CDP_NOT_OWNED "--cdp $p is not the browser port recorded for instance $id (${rec:-none recorded}); spawn the browser with --cdp $p first, or use --cdp 0 for the X path"
  fi
  [ -n "$p" ] || p="$rec"
  # THE PORT BELONGS TO ITS WINDOW (W7 sweep, 2026-11-03): a later spawn/focus binds ANOTHER program but left `cdp` in the record, so screenshot,
  # look, click, type and key went to the browser page - a program spawned into a CanvasApp could never be seen or driven through the tool (frame
  # canvas-app-spawn.png showed the page). With no port named, the recorded port applies only while the bound window is the one spawned with it;
  # a caller that means the page says so with --cdp <port> (every CanvasApp page capture does).
  if [ -z "${FLAG[cdp]:-}" ] && [ -n "$p" ]; then
    local cw bw; cw="$(rec_get "$id" cdp_win 2>/dev/null || true)"; bw="$(rec_get "$id" win 2>/dev/null || true)"
    if [ -n "$cw" ] && [ -n "$bw" ] && [ "$bw" != "$cw" ]; then p=""; fi
  fi
  [ -z "$p" ] || [[ "$p" =~ ^[0-9]+$ ]] || refuse BAD_RECORD "instance $id records cdp '$p', which is not a port"
  printf '%s' "$p"
}

# INPUT is never delivered to the operator's own display (slots :0/:1/:2). `existing` may
# bind such a display so it can be READ (screenshot, displays, focus); a click or a key into
# it would land on the operator's real windows, which blueprint section 7A forbids.
x_input_guard() {
  local slot="$1"
  [ "$slot" -ge 3 ] 2>/dev/null || refuse OPERATOR_DISPLAY "input into display :$slot is forbidden - :0/:1/:2 belong to the operator. Create an instance (computer shell up) and drive that."
}

# Run a CDP verb. On failure the REFUSAL TOKEN cdp.mjs chose (NO_PAGE, CAPTURE_FAILED,
# EVAL_FAILED, ...) is surfaced as-is - never re-wrapped under a second, vaguer token.
# Must be called directly (not inside $(...)) so the refusal exits the verb.
cdp() {
  local errf out rc line tok
  errf="$(mktemp)"
  out="$(node "$CU_HOME/core/cdp.mjs" "$@" 2>"$errf")"; rc=$?
  if [ "$rc" -ne 0 ]; then
    line="$(grep -m1 '^REFUSED' "$errf" || head -1 "$errf")"; rm -f "$errf"
    tok="$(printf '%s' "$line" | sed -nE 's/^REFUSED +([A-Z_]+) +—.*/\1/p')"; [ -n "$tok" ] || tok=CDP_FAILED
    refuse "$tok" "$(printf '%s' "$line" | sed -E 's/^REFUSED +[A-Z_]+ +— +//')"
  fi
  rm -f "$errf"; printf '%s\n' "$out"
}

drv_displays() {   # SLOT... : only the displays named (this session's own instances); none named = an empty list, never "every display"
  local out="" n geo wins
  for n in "$@"; do
    [[ "$n" =~ ^[0-9]+$ ]] || continue
    [ -e "/tmp/.X11-unix/X$n" ] || continue
    geo="$(DISPLAY=":$n" timeout 3 xdpyinfo 2>/dev/null | grep -m1 -oE '[0-9]+x[0-9]+ pixels' | cut -d' ' -f1)"
    [ -n "$geo" ] || continue
    wins="$(DISPLAY=":$n" xdotool search --name '.' 2>/dev/null | wc -l)"
    out="${out:+$out,}{\"display\":\":$n\",\"geometry\":\"$geo\",\"windows\":$wins}"
  done
  printf '{"ok":true,"displays":[%s]}\n' "$out"
}

drv_focus() {
  local id="$1" slot w title row
  slot="$(slot_of "$id")" || exit $?
  if [ -n "${FLAG[win]:-}" ]; then
    w="${FLAG[win]}"; [[ "$w" =~ ^([0-9]+|0x[0-9a-fA-F]+)$ ]] || refuse BAD_ARGS "a window id is a number, got '$w'"
    win_check "$slot" "$w"
  else
    title="${FLAG[title]:-.}"
    # the LARGEST matching window: the client area, not a 10x10 helper window
    row="$(win_table "$slot" | awk -v re="$title" '$3 ~ re || re=="." {print}' | sort -k2,2nr | head -1)"
    [ -n "$row" ] || refuse WINDOW_GONE "no window matching '$title' on :$slot; current windows: $(win_table "$slot" | tr '\n' ';')"
    w="${row%% *}"
  fi
  rec_set "$id" win "$w"
  printf '{"ok":true,"win":"%s","display":":%s"}\n' "$w" "$slot"
}

drv_spawn() {
  local id="$1" slot log before after new w pid cdpport lockdir
  slot="$(slot_of "$id")" || exit $?
  [ "$slot" -ge 3 ] 2>/dev/null || refuse OPERATOR_DISPLAY "spawning into display :$slot is forbidden - :0/:1/:2 belong to the operator. Create an instance (computer shell up) and spawn into that."
  [ ${#REST[@]} -gt 0 ] || refuse NEED_CMD "spawn needs a command after '--', or --cmd '<command line>'"
  [[ "$slot" =~ ^[0-9]+$ ]] || refuse BAD_RECORD "instance $id has x_slot '$slot', which is not a display number"
  # fd 9 is the spawn lock and is process-global: a re-entry would replace it and the first `flock -u 9` would
  # release the OTHER critical section. A held fd 9 is refused, never clobbered.
  if [ -e /proc/$$/fd/9 ]; then refuse LOCK_REENTRANT "drv_spawn is not re-entrant: fd 9 is already open in this shell"; fi
  # A display is shared by concurrent spawns. Serialize the before/after
  # attribution for this slot so two apps cannot claim the same new window.
  lockdir="$ROOT/.spawn-$slot.lock"
  mkdir -p "$ROOT"
  exec 9>"$lockdir"; flock -x 9
  # ONE LOG PER SPAWN (F-172): a shared app.log made APP_EXITED quote whatever else ran in the instance before it - a CanvasApp's own Chrome
  # writes its GL warnings there, so a refused `/bin/true` was reported with Chrome's lines. $$ is this CLI call's pid: unique per concurrent spawn.
  log="$(idir "$id")/app-$$.log"
  cdpport="${FLAG[cdp]:-}"
  # the port is written to the record and into the JSON answer: a port, nothing else
  if [ -n "$cdpport" ]; then
    [[ "$cdpport" =~ ^[0-9]+$ ]] && [ "$cdpport" -ge 1 ] && [ "$cdpport" -le 65535 ] \
      || { flock -u 9; exec 9>&-; refuse BAD_ARGS "--cdp must be a port number 1..65535, got '$cdpport'"; }
  fi
  before="$(win_table "$slot" | cut -d' ' -f1 | sort)"
  env -u WAYLAND_DISPLAY DISPLAY=":$slot" GDK_BACKEND=x11 QT_QPA_PLATFORM=xcb XDG_SESSION_TYPE=x11 \
      MOZ_ENABLE_WAYLAND=0 ELECTRON_OZONE_PLATFORM_HINT=x11 setsid "${REST[@]}" >> "$log" 2>&1 9>&- &
  pid=$!
  new=""
  # A cold Chromium takes ~21s to map its first window on an idle Xvfb (measured) and longer under
  # load, so the wait is a DEADLINE (default 90s, CU_SPAWN_WAIT_S) rather than a fixed 100 polls.
  local deadline=$((SECONDS + ${CU_SPAWN_WAIT_S:-90}))
  while [ "$SECONDS" -lt "$deadline" ]; do
    after="$(win_table "$slot")"
    new="$(comm -13 <(printf '%s\n' "$before") <(printf '%s\n' "$after" | cut -d' ' -f1 | sort) | tr '\n' ' ')"
    [ -n "${new// /}" ] && break
    pid_alive "$pid" || { kill_group "$pid" >/dev/null 2>&1; flock -u 9; exec 9>&-; refuse APP_EXITED "${REST[0]} exited before mapping a window — $(tail -2 "$log" | tr '\n' ' ')"; }
    sleep 0.3
  done
  # F-190: the app was started under its own session (`setsid`, line 161) and its pid is recorded only on success (app_pids, below), so a refusal here used to leave the whole
  # process group running, unknown to `down` (measured: `sleep 321` survived the refusal AND `shell down --all`; a Chrome with --ozone-platform=wayland held CDP :9322 for 165 s).
  [ -n "${new// /}" ] || { kill_group "$pid" >/dev/null 2>&1; flock -u 9; exec 9>&-; refuse APP_NO_WINDOW "${REST[0]} ran but mapped no window on :$slot — $log"; }
  # Use the ONE snapshot already measured, not a fresh rescan for each candidate.
  w="$(for x in $new; do printf '%s\n' "$after" | awk -v x="$x" '$1==x'; done | sort -k2,2nr | head -1 | cut -d' ' -f1)"
  # cdp_win: the port belongs to THIS window (the browser spawned with it); cdp_of uses the port only while the bound window is this one
  rec_set "$id" app_win "$w" win "$w" ${cdpport:+cdp "$cdpport" cdp_win "$w"}
  rec_append "$id" app_pids "$(pid_token "$pid")"
  flock -u 9; exec 9>&-   # unlock EXPLICITLY: a lock lives as long as ANY duplicate of its open file description does
  printf '{"ok":true,"id":%s,"display":":%s","window":"%s","pid":%s%s}\n' "$id" "$slot" "$w" "$pid" "${cdpport:+,\"cdp\":$cdpport}"
}

drv_screenshot() {
  local id="$1" out="${FLAG[out]:-}" slot w port colours err
  [ -n "$out" ] || out="$(idir "$id")/shot.png"
  # --out is a path the CALLER chose and this verb deletes before writing (`rm -f "$out"` in the retry loop), so
  # it may only name a PNG: an existing ~/.ssh/id_ed25519 or any other non-PNG file is never touched, and a
  # symlink (which would redirect the delete/write elsewhere) is refused.
  case "$out" in *.png) ;; *) refuse BAD_ARGS "--out must end in .png, got '$out'" ;; esac
  [ ! -L "$out" ] || refuse BAD_ARGS "--out '$out' is a symlink"
  [ ! -e "$out" ] || [ -f "$out" ] || refuse BAD_ARGS "--out '$out' exists and is not a regular file"
  mkdir -p "$(dirname "$out")"
  port="$(cdp_of "$id")" || exit $?
  local section="${FLAG[section]:-}"
  [ -z "$section" ] || [ -n "$port" ] || refuse SECTION_NEEDS_CDP "--section $section reads the page's own layout over CDP, and instance $id has no browser port - capture the whole window without --section"
  [ -z "$section" ] || [[ "$section" =~ ^(chart|plot)$ ]] || refuse BAD_ARGS "--section is chart or plot, got '$section'"
  if [ -n "$port" ]; then
    cdp "$port" screenshot "$out" ${section:+"$section"} >/dev/null
  else
    need import NO_CAPTURE
    slot="$(slot_of "$id")" || exit $?; w="$(win_of "$id")" || exit $?; win_check "$slot" "$w"
    err=""
    for _ in $(seq 1 10); do
      rm -f "$out"; err="$(DISPLAY=":$slot" import -window "$w" -silent "$out" 2>&1)"
      [ -s "$out" ] && break; sleep 0.4
    done
    [ -s "$out" ] || refuse CAPTURE_FAILED "${err:-window $w gave no image}"
  fi
  # a one-colour frame is a capture of nothing; reporting it as a success would be a lie.
  # The count is ImageMagick's (no Python dependency): a thumbnail quantised to 4 bits per
  # channel. A count that is not an integer means the check could not run - a refusal, never
  # a silent pass.
  need convert NO_IMAGE_CHECK
  colours="$(convert "$out" -resize '420x420>' -depth 4 -format '%k' info: 2>/dev/null)"
  [[ "$colours" =~ ^[0-9]+$ ]] || refuse NO_IMAGE_CHECK "could not count the colours of $out (convert said '${colours:-nothing}') - the blank-frame check cannot run"
  [ "$colours" = 1 ] && refuse FRAME_BLANK "$out has one colour"
  local via=x; [ -n "$port" ] && via=cdp
  printf '{"ok":true,"path":"%s","bytes":%s,"colours":%s,"via":"%s"%s}\n' "$out" "$(stat -c%s "$out")" "$colours" "$via" "${section:+,\"section\":\"$section\"}"
}

# drv_look ID: v3 expansion section H - "capture and return the frame AS AN IMAGE PART in the tool result". The capture is drv_screenshot's
# (same channels, same blank-frame refusal); --out is a bare FILE NAME inside the instance dir (never a path: look writes, and an agent-chosen
# path would overwrite arbitrary files). `fresh` says whether the bytes differ from this instance's previous look; an unchanged frame is still
# returned (the agent needs the pixels) - the refusal of a CLAIM on an unchanged frame is verify's NO_FRESH_FRAME, not look's.
drv_look() {
  local id="$1" name out prev sha rep fresh
  name="${FLAG[out]:-look.png}"
  [[ "$name" =~ ^[A-Za-z0-9._-]{1,64}\.png$ ]] || refuse SCOPE_VIOLATION "look --out must be a bare file name ending .png (it is written inside the instance dir), got '$name'"
  out="$(idir "$id")/$name"
  rep="$(FLAG[out]="$out"; drv_screenshot "$id")" || exit $?
  sha="$(sha256sum -- "$out" | cut -d' ' -f1)"; [[ "$sha" =~ ^[0-9a-f]{64}$ ]] || refuse CAPTURE_FAILED "could not hash $out"
  prev="$(cat "$(idir "$id")/look.sha256" 2>/dev/null)"; fresh=true; [ "$prev" = "$sha" ] && fresh=false
  printf '%s' "$sha" > "$(idir "$id")/look.sha256"
  jq -c --arg sha "$sha" --argjson fresh "$fresh" --argjson id "$id" '. + {verb:"look", id:$id, sha256:$sha, fresh:$fresh}' <<<"$rep"
}

# THE INPUT DELIVERY LAW (measured 2026-11-01, then fixed)
#
# `xdotool type --window W` sends synthetic XSendEvent keystrokes. GTK, Qt and
# Electron apps IGNORE those by design - only XTEST input is accepted - so the
# verb re-ported `{"ok":true,"typed":14}` while the field stayed empty. A silent
# no-op that reports success is the worst failure shape a computer-use tool can
# have: an agent filling a form sees success and corrupts the workflow.
#
# The fix is focus-then-XTEST, NOT "drop --window". Dropping the flag alone sends
# keystrokes to whatever holds focus, which is how input lands in the wrong app.
# The display is always a private instance (:3+ - x_input_guard refuses :0/:1/:2),
# so windowfocus here can never raise anything on the operator's screen.
x_focus_then_xtest() {
  local slot="$1" w="$2"
  # windowfocus is NOT windowactivate: it moves keyboard focus inside this private
  # display and does not raise the window or steal the operator's focus.
  # A failed focus is a REFUSAL: `|| true` let the XTEST that followed land on whatever else held focus. And no
  # raise: this file's invariant is that nothing in core/ raises (detector A1 allows exactly one raise, the `view`
  # op in the host-window adapter) - XTEST needs keyboard FOCUS, which windowfocus gives it, not stacking order.
  DISPLAY=":$slot" xdotool windowfocus --sync "$w" 2>/dev/null || refuse INPUT_FAILED "could not give window $w keyboard focus on :$slot"
}

drv_click() {
  local id="$1" x="${FLAG[x]-}" y="${FLAG[y]-}" b="${FLAG[button]:-1}" port slot w
  # NO DEFAULTS: a missing --x/--y used to become 0, so `click` with no coordinates clicked the corner and answered ok:true (measured: clicked [0,0]; --x 10 alone clicked [10,0])
  [ -n "$x" ] && [ -n "$y" ] || refuse BAD_ARGS "click needs both --x and --y (got x='${x}' y='${y}'); a missing coordinate is not defaulted to 0, that clicks the screen corner"
  # a value starting with '-' reached xdotool as an OPTION, and the mousemove had already run when the click failed
  [[ "$x" =~ ^-?[0-9]+$ && "$y" =~ ^-?[0-9]+$ ]] || refuse BAD_ARGS "click needs integer --x and --y, got '$x' '$y'"
  [[ "$b" =~ ^[1-9]$ ]] || refuse BAD_ARGS "--button must be 1..9, got '$b'"
  port="$(cdp_of "$id")" || exit $?
  if [ -n "$port" ]; then cdp "$port" click "$x" "$y" "$b"; return $?; fi
  slot="$(slot_of "$id")" || exit $?
  x_input_guard "$slot"                       # the fence FIRST: it needs no window to be answerable
  w="$(win_of "$id")" || exit $?; win_check "$slot" "$w"
  x_focus_then_xtest "$slot" "$w"
  # the point must lie on the instance's screen: xdotool accepted -5 and 99999 and answered ok:true for a click that landed nowhere (measured)
  local geo gw gh; geo="$(DISPLAY=":$slot" xdotool getdisplaygeometry 2>/dev/null)"; gw="${geo% *}"; gh="${geo#* }"
  [[ "$gw" =~ ^[0-9]+$ && "$gh" =~ ^[0-9]+$ ]] || refuse INPUT_FAILED "could not read the geometry of display :$slot to bound the click"
  { [ "$x" -ge 0 ] && [ "$x" -lt "$gw" ] && [ "$y" -ge 0 ] && [ "$y" -lt "$gh" ]; } || refuse COORD_OUT_OF_SCREEN "click $x,$y is outside the ${gw}x${gh} screen of instance $id"
  DISPLAY=":$slot" xdotool mousemove -- "$x" "$y" click "$b" || refuse INPUT_FAILED "click at $x,$y in window $w"
  printf '{"ok":true,"clicked":[%s,%s],"button":%s,"window":"%s","via":"x"}\n' "$x" "$y" "$b" "$w"
}

drv_type() {
  local id="$1" text="${FLAG[text]:-}" port slot w
  [ -n "$text" ] || refuse BAD_ARGS "type needs a non-empty --text (an empty text typed nothing and answered ok:true, typed:0)"
  port="$(cdp_of "$id")" || exit $?
  if [ -n "$port" ]; then cdp "$port" type "$text"; return $?; fi
  slot="$(slot_of "$id")" || exit $?
  x_input_guard "$slot"                       # the fence FIRST: it needs no window to be answerable
  w="$(win_of "$id")" || exit $?; win_check "$slot" "$w"
  x_focus_then_xtest "$slot" "$w"
  DISPLAY=":$slot" xdotool type --delay 25 -- "$text" || refuse INPUT_FAILED "type into window $w"
  printf '{"ok":true,"typed":%s,"window":"%s","via":"x"}\n' "${#text}" "$w"
}

drv_key() {
  local id="$1" k="${FLAG[key]:-}" port slot w
  [ -n "$k" ] || refuse BAD_ARGS "key needs --key <name>"
  # a key is a keysym or a chord (Return, ctrl+a, Page_Down): an allowlist, so a leading '-' can never be an option
  [[ "$k" =~ ^[A-Za-z0-9_+]+$ ]] || refuse BAD_ARGS "--key must be a keysym or chord of letters, digits, '_' and '+', got '$k'"
  port="$(cdp_of "$id")" || exit $?
  if [ -n "$port" ]; then cdp "$port" key "$k"; return $?; fi
  slot="$(slot_of "$id")" || exit $?
  x_input_guard "$slot"                       # the fence FIRST: it needs no window to be answerable
  w="$(win_of "$id")" || exit $?; win_check "$slot" "$w"
  x_focus_then_xtest "$slot" "$w"
  DISPLAY=":$slot" xdotool key -- "$k" || refuse INPUT_FAILED "key $k into window $w"
  printf '{"ok":true,"key":"%s","window":"%s","via":"x"}\n' "$k" "$w"
}

# the one refusal that exists to make the old defect impossible to reintroduce
drv_activate() {
  refuse ACTIVATE_FORBIDDEN "raising a window steals the operator's focus. Use focus (a record write), screenshot/click/type/key (never raise), or view - the one verb permitted to raise."
}

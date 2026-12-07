#!/usr/bin/env bash
# terminal.sh - L4. tmux, always (blueprint section 7). Sourced after lib.sh.
#
#   term_send ID TEXT [--no-enter]   type TEXT into the instance's terminal (and press Enter)
#   term_read ID [LINES]             the pane's current contents
#
# A pipe is not a terminal: it has no echo, no scrollback and no job control, and a program
# that checks isatty behaves differently. The terminal is a real PTY under a tmux server
# that belongs to THIS instance only (tmux -L cu-<id>), so seven instances never share one.
# The session is named cu-<id>-0 and is CREATED on first use, never silently dropped.

term_sock() { printf 'cu-%s' "$1"; }
term_sess() { printf 'cu-%s-0' "$1"; }

term_ensure() {
  local id="$1" slot
  need tmux NO_TERMINAL
  if ! tmux -L "$(term_sock "$id")" has-session -t "$(term_sess "$id")" 2>/dev/null; then
    slot="$(rec_get "$id" x_slot 2>/dev/null || true)"
    # x_slot comes from a record file: an unquoted ${slot:+-e "DISPLAY=:$slot"} word-split and glob-expanded
    # it, so a record holding '5 -e X=1' injected tmux arguments. Digits only, passed as ONE argv pair.
    local -a envargs=()
    if [ -n "$slot" ]; then
      [[ "$slot" =~ ^[0-9]+$ ]] || refuse BAD_RECORD "instance $id has x_slot '$slot', which is not a display number"
      envargs=(-e "DISPLAY=:$slot")
    fi
    tmux -L "$(term_sock "$id")" new-session -d -s "$(term_sess "$id")" -x 200 -y 50 "${envargs[@]}" 2>/dev/null \
      || refuse TERMINAL_FAILED "could not create tmux session $(term_sess "$id")"
  fi
}

term_send() {
  local id="$1" text="$2" enter="${3:-1}"
  case "$enter" in 0|1) ;; *) refuse BAD_ARGS "term_send enter must be 0 or 1, got '$enter'" ;; esac
  term_ensure "$id"
  tmux -L "$(term_sock "$id")" send-keys -t "$(term_sess "$id")" -l -- "$text" || refuse TERMINAL_FAILED "send-keys"
  # the trailing `return 0` used to swallow a failed Enter, so the CLI printed ok:true for a line that never ran
  if [ "$enter" = 1 ]; then tmux -L "$(term_sock "$id")" send-keys -t "$(term_sess "$id")" Enter || refuse TERMINAL_FAILED "send-keys Enter"; fi
}

term_read() {
  local id="$1" lines="${2:-50}"
  # --lines is a count of scrollback lines: 0, negative, text and absurd values were all accepted (`--lines 0` returned the whole pane; capture-pane -S "-0" is "from the start of the history")
  [[ "$lines" =~ ^[0-9]+$ ]] && [ "$lines" -ge 1 ] && [ "$lines" -le 5000 ] || refuse BAD_ARGS "terminal read --lines must be an integer in 1..5000, got '$lines'"
  term_ensure "$id"
  tmux -L "$(term_sock "$id")" capture-pane -p -t "$(term_sess "$id")" -S "-$lines" || refuse TERMINAL_FAILED "capture-pane"
}

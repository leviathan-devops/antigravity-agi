#!/usr/bin/env bash
# xtest-input.sh — THE XSENDEVENT GATE.
#
# MEASURED DEFECT (fixed 2026-11-01): drive.sh delivered input with
#   xdotool type --window W   /   xdotool key --window W
# `--window` sends synthetic XSendEvent keystrokes. GTK, Qt and Electron apps
# IGNORE those by design - they only accept XTEST input. The verb therefore
# re-ported {"ok":true,"typed":14} while the target field stayed empty: a silent
# no-op that reports success.
#
# THE LAW THIS FILE ENFORCES:
#   1  no input verb may pass --window to `xdotool type`, `xdotool key` or
#      `xdotool mousemove` - that selects XSendEvent, which most toolkits drop.
#   2  dropping --window is NOT enough on its own: input must be delivered to a
#      FOCUSED window, or it lands in whatever else holds focus. So each verb must
#      call x_focus_then_xtest first.
#   3  x_focus_then_xtest must never raise on an operator display - the existing
#      x_input_guard(:0/:1/:2) refusal is what makes that safe, and this gate
#      re-asserts it.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
DRIVE="$ROOT/core/drive.sh"
fail=0
say() { printf '%s  %s\n' "${1:-}" "${2:-}"; }

[ -f "$DRIVE" ] || { say "FAIL" "no drive.sh at $DRIVE"; exit 1; }

# 1 · no --window on an input verb
CODE="$(sed -E 's/(^|[[:space:]])#.*$//' "$DRIVE")"
if printf '%s\n' "$CODE" | grep -E 'xdotool (type|key|mousemove)[^|]*--window' >/dev/null 2>&1; then
  say "FAIL  no --window on input verbs"
  printf '%s\n' "$CODE" | grep -nE 'xdotool (type|key|mousemove)[^|]*--window' | sed 's/^/        /'
  fail=1
else
  say "PASS  no --window on input verbs"
fi

# 2 · every input verb focuses first
for verb in drv_click drv_type drv_key; do
  body="$(awk "/^${verb}\(\)/,/^}/" "$DRIVE")"
  if printf '%s' "$body" | grep -q 'x_focus_then_xtest'; then
    say "PASS  $verb focuses before XTEST"
  else
    say "FAIL  $verb does not call x_focus_then_xtest"
    fail=1
  fi
done

# 3 · the helper exists and the operator-display fence is still there
grep -q '^x_focus_then_xtest()' "$DRIVE" && say "PASS  x_focus_then_xtest defined" || { say "FAIL  x_focus_then_xtest missing"; fail=1; }
grep -q 'refuse OPERATOR_DISPLAY' "$DRIVE" && say "PASS  operator-display fence intact" || { say "FAIL  x_input_guard lost its refusal"; fail=1; }

# 4 · the helper must not raise the operator's window: no windowactivate anywhere in it
helper="$(awk '/^x_focus_then_xtest\(\)/,/^}/' "$DRIVE")"
helper_code="$(printf '%s\n' "$helper" | sed -E 's/(^|[[:space:]])#.*$//')"
if printf '%s' "$helper_code" | grep -q 'windowactivate'; then
  say "FAIL  x_focus_then_xtest calls windowactivate (raises the window)"
  fail=1
else
  say "PASS  x_focus_then_xtest never calls windowactivate"
fi

[ "$fail" -eq 0 ] && { echo; echo "VERDICT PASS — input is XTEST-typed into a focused window"; exit 0; }
echo; echo "VERDICT FAIL"; exit 1

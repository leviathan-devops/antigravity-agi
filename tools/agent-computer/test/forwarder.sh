#!/usr/bin/env bash
# forwarder.sh - the OMP extension (index.ts) is a THIN FORWARDER and must still be a SAFE one: it is loaded as
# the host loads it (import, fake `pi`, the registered tool's execute) against a STUB cli, and attacked.
#   F1 a hostile CU_RUN_TIMEOUT_MS fails the registration LOUDLY (not a silent NaN deadline)
#   F2 a successful answer over the output cap is CU_OUTPUT_TRUNCATED, never a prefix presented as the answer
#   F3 a screenshot path is read through one fd: a symlink, a non-PNG, an oversize and a missing file become NO image
#   F4 a host call-record that merely contains an `action` key cannot replace the real parameters
#   F5 a hung CLI is answered at the deadline and its whole process group dies
#   F6 a missing CLI answers a token
# Exit: 0 all hold, 1 a check failed. Needs bun.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E="$(cd "$HERE/.." && pwd)"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n        %s\n' "$1" "${2:-}"; }
command -v bun >/dev/null 2>&1 || { echo "  FAIL  FORWARDER_NO_BUN: bun is required"; exit 1; }

W="$(mktemp -d "${TMPDIR:-/tmp}/cu-fwd.XXXXXX")"
cat > "$W/computer" <<'STUB'
#!/usr/bin/env bash
case "${STUB_MODE:-echo}" in
  shot) printf '{"ok":true,"path":"%s"}\n' "$STUB_PATH" ;;
  big)  printf '{"pad":"'; head -c 9000000 /dev/zero | tr '\0' 'x'; printf '"}\n' ;;
  hang) sleep 61 & echo $! >> "$STUB_PIDS"; sleep 61 ;;
  *)    printf '{"ok":true,"argv":"%s"}\n' "$*" ;;
esac
STUB
chmod +x "$W/computer"
export STUB_PIDS="$W/pids"; : > "$STUB_PIDS"
# MOD defaults to the real index.ts; a caller may point it at another copy (the old-code control does)
MOD="${MOD:-$E/index.ts}"
drive() { MOD="$MOD" CU_CLI="${CLI_OVERRIDE:-$W/computer}" timeout 60 bun "$HERE/forwarder-run.ts" "$@" 2>&1; }
val() { printf '%s\n' "$1" | grep -m1 "^$2=" | cut -d= -f2-; }

echo "── F1 a hostile timeout env ──"
for v in abc "" -5 0 99 99999999999; do
  o="$(CU_RUN_TIMEOUT_MS="$v" drive args)"
  [ "$(val "$o" REGISTER)" = threw ] && printf '%s' "$o" | grep -q CU_EXT_STARTUP_FAILED \
    && ok "F1 CU_RUN_TIMEOUT_MS=[$v] fails the registration with CU_EXT_STARTUP_FAILED" || bad "F1 timeout [$v]" "$o"
done

echo "── F2 output over the cap ──"
o="$(drive big)"
printf '%s' "$o" | grep -q 'BIG_isError=true error=CU_OUTPUT_TRUNCATED' \
  && ok "F2 a 9 MB answer is CU_OUTPUT_TRUNCATED (isError), not a corrupted prefix" || bad "F2 truncation" "$o"

echo "── F3 the screenshot read ──"
o="$(drive shot)"
chk() { # name want-images want-leak
  local line; line="$(val "$o" "SHOT_$1")"
  case "$line" in "images:$2 "*"leaked_text:$3") ok "F3 screenshot $1 -> $2 image part(s), leak=$3" ;; *) bad "F3 screenshot $1" "got [$line] in: $o" ;; esac
}
chk real 1 false; chk fake_text 0 false; chk symlink 0 false; chk oversize 0 false; chk missing 0 false

echo "── F4 the host's (callId, params) ──"
o="$(drive args)"
case "$(val "$o" ARGS_ran)" in *shell_down*) bad "F4 a call-record with an 'action' key REPLACED the real params and ran shell_down" "$(val "$o" ARGS_ran)" ;;
  *probe*) ok "F4 the SECOND argument is the parameters; a call-record's own 'action' key is ignored" ;; *) bad "F4 args" "$o" ;; esac
case "$(val "$o" ARGS_lone_params_first_slot)" in *probe*) ok "F4 a lone params object in the first slot is still accepted (v1 style)" ;; *) bad "F4 lone params" "$o" ;; esac
[ "$(val "$o" ARGS_no_params)" = BAD_ACTION ] && ok "F4 a bare callId with no params is BAD_ACTION" || bad "F4 no params" "$o"
[ "$(val "$o" ARGS_array_params)" = BAD_ACTION ] && ok "F4 array params are BAD_ACTION, not forwarded" || bad "F4 array params" "$o"

echo "── F5 a hung CLI ──"
o="$(CU_RUN_TIMEOUT_MS=400 drive hang)"; sleep 0.3
left=0; for q in $(cat "$STUB_PIDS"); do if kill -0 "$q" 2>/dev/null; then left=$((left+1)); kill -KILL "$q" 2>/dev/null; fi; done   # only pids the stub recorded
ms="$(printf '%s' "$o" | grep -o 'answered_ms=[0-9]*' | cut -d= -f2)"
printf '%s' "$o" | grep -q 'HANG_error=CU_RUN_TIMEOUT isError=true' && [ "${ms:-99999}" -lt 3000 ] && [ "$left" = 0 ] \
  && ok "F5 a hung CLI answers CU_RUN_TIMEOUT in ${ms}ms and its process group is gone" || bad "F5 hung CLI" "answered_ms=${ms:-?} grandchildren-left=$left :: $o"

echo "── F6 a missing CLI ──"
o="$(CLI_OVERRIDE=/nonexistent/cli drive missing_cli)"
printf '%s' "$o" | grep -q 'MISSING_error=FAILED\|MISSING_error=CU_SPAWN_FAILED' && printf '%s' "$o" | grep -q 'isError=true' \
  && ok "F6 a missing CLI is an error result, not a crash" || bad "F6 missing CLI" "$o"

echo "── F7 an argument that is not this action's ──"
o="$(drive extra)"
printf '%s' "$o" | grep -q 'EXTRA_error=BAD_ARGS isError=true' && ok "F7 a param that belongs to another action is BAD_ARGS, not silently dropped" || bad "F7 extra argument" "$o"

echo "── F8 execute never rejects ──"
o="$(drive nul)"
printf '%s' "$o" | grep -q 'NUL_answered=true' && printf '%s' "$o" | grep -q 'isError=true' && ok "F8 a synchronous spawn failure (NUL byte) is returned as an error result" || bad "F8 execute rejected" "$o"

rm -rf "$W"
echo; printf ' FORWARDER: PASS %d · FAIL %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

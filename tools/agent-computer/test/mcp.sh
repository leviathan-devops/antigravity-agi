#!/usr/bin/env bash
# mcp.sh - V9: the MCP server answers over stdio with the WHOLE action table, runs a real
# call, returns a refusal as a STRUCTURED TOKEN, and drives the same core as the CLI.
# Also checks the OMP extension's forwarder reads the same table (R7: no drift).
# Exit: 0 all hold, 1 a check failed.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E="$(cd "$HERE/.." && pwd)"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n        %s\n' "$1" "${2:-}"; }

rpc() { # one request line -> the response with that id
  local id="$1" body="$2"
  printf '%s\n%s\n' \
    '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' "$body" \
    | timeout 25 node "$E/mcp/server.mjs" 2>/dev/null | jq -c --argjson i "$id" 'select(.id==$i)'
}

echo "── tools/list ──"
r="$(rpc 2 '{"jsonrpc":"2.0","id":2,"method":"tools/list"}')"
n="$(printf '%s' "$r" | jq '.result.tools[0].inputSchema.properties.action.enum | length')"
want="$(jq '.actions | length' "$E/core/actions.json")"
[ "$n" = "$want" ] && ok "tools/list returns the whole action table ($n of $want actions)" || bad "tools/list" "got $n, want $want"
for a in probe doctor shell_up shell_down shell_spawn shell_list displays focus screenshot click type key terminal_send terminal_read state_get state_put app_install app_launch; do
  printf '%s' "$r" | jq -e --arg a "$a" '.result.tools[0].inputSchema.properties.action.enum | index($a)' >/dev/null || bad "action $a is missing" ""
done
ok "every blueprint 7D action is present"

echo "── tools/call ──"
r="$(rpc 3 '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"computer","arguments":{"action":"probe"}}}')"
rt="$(printf '%s' "$r" | jq -r '.result.content[0].text | fromjson | .details.selected.runtime')"
[ "$rt" = native ] && ok "a real call: probe over MCP selects runtime=native" || bad "probe over MCP" "$r"

r="$(rpc 4 '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"computer","arguments":{"action":"activate"}}}')"
err="$(printf '%s' "$r" | jq -r '.result.content[0].text | fromjson | .error')"; is="$(printf '%s' "$r" | jq -r '.result.isError')"
[ "$err" = ACTIVATE_FORBIDDEN ] && [ "$is" = true ] && ok "a refusal arrives as the TOKEN ACTIVATE_FORBIDDEN with isError=true" || bad "structured refusal" "$r"

r="$(rpc 5 '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"computer","arguments":{"action":"click","id":"abc"}}}')"
err="$(printf '%s' "$r" | jq -r '.result.content[0].text | fromjson | .error')"
[ "$err" = BAD_ID ] && ok "bad input arrives as BAD_ID, not prose" || bad "BAD_ID token" "$r"

r="$(rpc 6 '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"computer","arguments":{"action":"nonsense"}}}')"
err="$(printf '%s' "$r" | jq -r '.result.content[0].text | fromjson | .error')"
[ "$err" = BAD_ACTION ] && ok "an unknown action arrives as BAD_ACTION" || bad "BAD_ACTION token" "$r"

echo "── the extension forwarder reads the SAME table (R7) ──"
grep -q 'core", "actions.json"' "$E/index.ts" && ok "index.ts reads core/actions.json" || bad "index.ts does not read the shared table" ""
grep -q 'core", "actions.json"\|core/actions.json' "$E/mcp/server.mjs" || grep -q 'actions.json' "$E/mcp/server.mjs" && ok "mcp/server.mjs reads core/actions.json" || bad "mcp does not read the shared table" ""
grep -qE 'loadMode: "essential"' "$E/index.ts" && grep -q 'defaultInactive: false' "$E/index.ts" && ok "index.ts registers loadMode=essential, defaultInactive=false" || bad "registration flags" ""
# neither forwarder may implement an action: no xdotool/weston/tmux in them
leak="$(grep -nE 'xdotool|weston|tmux|xdpyinfo|import -window' "$E/index.ts" "$E/mcp/server.mjs")"
[ -z "$leak" ] && ok "neither forwarder implements an action (no xdotool/weston/tmux in them)" || bad "a forwarder implements logic" "$leak"

echo "── adversarial: the server must survive and name every failure ──"
# A sandbox with a STUB cli, so timing and failure are under the test's control. The server resolves its table
# from ../core/actions.json and its CLI from CU_MCP_CLI, so a copy of server.mjs beside a stub drives it.
ADV="$(mktemp -d "${TMPDIR:-/tmp}/cu-mcp-adv.XXXXXX")"; mkdir -p "$ADV/mcp" "$ADV/core"
cp "$E/mcp/server.mjs" "$ADV/mcp/server.mjs"
cat > "$ADV/computer" <<'STUB'
#!/usr/bin/env bash
echo "S $(date +%s.%N) $$" >> "$STUB_LOG"
case "$1" in
  hang)  sleep 61 & echo $! >> "$STUB_PIDS"; sleep 61 ;;
  flood) head -c 3000000 /dev/zero | tr '\0' 'x'; echo; echo 'REFUSED  FLOOD_TOKEN  —  after the flood' >&2; exit 3 ;;
  *)     sleep 1; echo '{"ok":true}' ;;
esac
echo "E $(date +%s.%N) $$" >> "$STUB_LOG"
STUB
chmod +x "$ADV/computer"
export STUB_LOG="$ADV/log" STUB_PIDS="$ADV/pids"; : > "$STUB_LOG"; : > "$STUB_PIDS"
setverb() { jq --arg v "$1" '.actions.probe.argv = [$v]' "$E/core/actions.json" > "$ADV/core/actions.json"; }
INIT='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}'
callj() { printf '{"jsonrpc":"2.0","id":%s,"method":"tools/call","params":{"name":"computer","arguments":%s}}\n' "$1" "$2"; }
adv() { CU_MCP_CLI="$ADV/computer" timeout 14 node "$ADV/mcp/server.mjs" 2>"$ADV/err"; }
errtok() { jq -r --argjson i "$1" 'select(.id==$i) | .result.content[0].text | fromjson | .error // "none"' 2>/dev/null; }
setverb go

OUT="$( { printf '%s\n' "$INIT"; callj 2 '{"action":"probe"}'; sleep 1; echo '{"jsonrpc":"2.0","id":3,"method":"ping"}'; sleep 1.2; } | CU_MCP_CLI=/nonexistent/cli timeout 10 node "$ADV/mcp/server.mjs" 2>"$ADV/err" )"
[ "$(printf '%s\n' "$OUT" | errtok 2)" = CLI_SPAWN_FAILED ] && [ "$(printf '%s\n' "$OUT" | jq -c 'select(.id==3)' | wc -l)" = 1 ] \
  && ok "M1 a missing CLI answers CLI_SPAWN_FAILED and the server keeps answering" || bad "M1 missing CLI" "$OUT"

for v in abc "" -5 0 99 99999999999; do
  CU_MCP_TIMEOUT_MS="$v" timeout 5 node "$ADV/mcp/server.mjs" </dev/null >/dev/null 2>"$ADV/err"; rc=$?
  [ "$rc" = 2 ] && grep -q CU_MCP_STARTUP_FAILED "$ADV/err" && ok "M2 CU_MCP_TIMEOUT_MS=[$v] is a loud startup failure (rc 2)" || bad "M2 timeout [$v]" "rc=$rc $(cat "$ADV/err")"
done

OUT="$( { printf '%s\n' "$INIT"; echo null; echo 42; echo '"s"'; echo '[1]'; echo '{"jsonrpc":"2.0","id":9,"method":"ping"}'; sleep 1; } | adv )"
[ "$(printf '%s\n' "$OUT" | grep -c -- '-32600')" = 4 ] && [ "$(printf '%s\n' "$OUT" | jq -c 'select(.id==9)' | wc -l)" = 1 ] \
  && ok "M3 four non-object messages are answered -32600 and the server survives to answer a ping" || bad "M3 non-object frames" "$OUT"

OUT="$( { printf '%s\n' "$INIT"; callj 2 '{"action":"probe","id":{"a":1}}'; callj 3 '{"action":"probe","constructor":"x"}'; callj 4 '[]'; sleep 1.5; } | adv )"
[ "$(printf '%s\n' "$OUT" | errtok 2)" = BAD_ARGS ] && [ "$(printf '%s\n' "$OUT" | errtok 3)" = BAD_ARGS ] && [ "$(printf '%s\n' "$OUT" | errtok 4)" = BAD_ARGS ] \
  && ok "M4 an object id, an inherited key and a non-object arguments are BAD_ARGS - nothing spawned" || bad "M4 argument validation" "$OUT"

setverb hang
OUT="$( { printf '%s\n' "$INIT"; callj 2 '{"action":"probe"}'; sleep 2.5; } | CU_MCP_TIMEOUT_MS=400 adv )"; sleep 0.3
left=0; for q in $(cat "$STUB_PIDS"); do if kill -0 "$q" 2>/dev/null; then left=$((left+1)); kill -KILL "$q" 2>/dev/null; fi; done   # only pids the stub recorded
[ "$(printf '%s\n' "$OUT" | errtok 2)" = MCP_TIMEOUT ] && [ "$left" = 0 ] \
  && ok "M5 a hung CLI answers MCP_TIMEOUT at the deadline and its whole process group is gone" || bad "M5 hung CLI" "error=$(printf '%s\n' "$OUT" | errtok 2) grandchildren-left=$left"

setverb flood
OUT="$( { printf '%s\n' "$INIT"; callj 2 '{"action":"probe"}'; sleep 3; } | adv )"
[ "$(printf '%s\n' "$OUT" | errtok 2)" = FLOOD_TOKEN ] && ok "M6 a 3 MB stdout flood does not lose the refusal token that follows it" || bad "M6 output flood" "error=$(printf '%s\n' "$OUT" | errtok 2)"

setverb go; : > "$STUB_LOG"
{ printf '%s\n' "$INIT"; callj 2 '{"action":"probe"}'; sleep 0.3; callj 3 '{"action":"probe"}'; sleep 3.5; } | adv >/dev/null
ser="$(python3 - "$STUB_LOG" <<'PYEND'
import sys
ev=[l.split() for l in open(sys.argv[1]) if l[:1] in "SE"]
st=[float(e[1]) for e in ev if e[0]=="S"]; en=[float(e[1]) for e in ev if e[0]=="E"]
print("serialised" if len(st)==2 and len(en)==2 and st[1]>=en[0] else f"BAD starts={len(st)} ends={len(en)}")
PYEND
)"
[ "$ser" = serialised ] && ok "M7 two tools/call arriving in separate chunks run one after the other, never in parallel" || bad "M7 serialisation" "$ser"
setverb go
OUT="$( { printf '%s\n' "$INIT"; callj 2 '{"action":"probe","cmd":["x"]}'; sleep 1.5; } | adv )"
[ "$(printf '%s\n' "$OUT" | errtok 2)" = BAD_ARGS ] && ok "M8 a param that belongs to another action is BAD_ARGS, not silently dropped" || bad "M8 per-action allowlist" "error=$(printf '%s\n' "$OUT" | errtok 2)"
rm -rf "$ADV"

echo; printf ' MCP: PASS %d · FAIL %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

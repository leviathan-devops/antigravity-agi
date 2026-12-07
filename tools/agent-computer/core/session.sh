#!/usr/bin/env bash
# session.sh - SESSION SCOPE. Sourced by cli.sh after lib.sh. The boilerplate's scoping, applied to instances:
# every instance belongs to exactly one SESSION (the host's session id), ownership lives in ONE place (core/registry-cli.ts,
# a row-keyed table in the scoped store), and every verb that touches an instance passes through bind_instance below.
#
#   session_resolve         SESSION := the host's session id (CU_SESSION_ID, set by the extension/MCP launcher from
#                           ctx.sessionManager.getSessionId()) or, for a human at a shell, --session NAME. NO session = REFUSED NO_SESSION:
#                           an unscoped call is never a shared default instance (the old "no --id means instance 0" collided every agent).
#   reg VERB ARGS...        the registry, with its refusals re-raised as THIS tool's refusals (same token, same detail, ledgered)
#   bind_instance           ID := an instance THIS session owns: --id must be owned; no --id means "my only instance"
#
# An agent cannot choose its session: the extension/MCP tables do not expose it, so it comes from the host or not at all.

REGISTRY_CLI="$CU_HOME/core/registry-cli.ts"
SESSION=""

session_resolve() {
  [ -z "$SESSION" ] || return 0
  local s="${FLAG[session]:-${CU_SESSION_ID:-}}"
  [ -n "$s" ] || refuse NO_SESSION "no session id: the host passes it as CU_SESSION_ID (the OMP extension and the MCP launcher do); a human at a shell passes --session NAME. There is no shared default instance."
  [[ "$s" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{3,79}$ ]] || refuse BAD_SESSION "a session id is 4..80 characters of [A-Za-z0-9._-], got '${s:0:40}'"
  SESSION="$s"; CU_CTX_SESSION="${s:0:8}"
  # exported: a verb that calls another tool (canvas-app -> computer) must stay in the SAME session, and a session given as --session on the
  # command line would otherwise stop at the first nested call
  export CU_SESSION_ID="$s"
}

# reg VERB ARGS... -> the registry's JSON on stdout; a refusal comes back as OUR refusal. Use inside $(...) with `|| exit $?`.
reg() {
  need bun NO_REGISTRY
  local out errf rc line tok detail
  errf="$(mktemp)" || refuse REGISTRY_FAILED "cannot create a temp file"
  out="$(bun "$REGISTRY_CLI" "$ROOT" "$@" 2>"$errf")"; rc=$?
  if [ "$rc" -ne 0 ]; then
    line="$(grep -m1 '^REFUSED' "$errf" || tail -1 "$errf")"; rm -f "$errf"
    tok="$(printf '%s' "$line" | sed -nE 's/^REFUSED +([A-Z_]+) +—.*/\1/p')"
    detail="$(printf '%s' "$line" | sed -nE 's/^REFUSED +[A-Z_]+ +—  ?//p')"
    refuse "${tok:-REGISTRY_FAILED}" "${detail:-${line:-the registry exited $rc without a message}}"
  fi
  rm -f "$errf"; printf '%s' "$out"
}

# bind_instance: the ONE place an id enters a verb. Sets ID (and CU_CTX_ID).
bind_instance() {
  session_resolve
  local want out; want="$(flag id)"
  if [ -n "$want" ]; then
    require_id "$want"
    reg check "$SESSION" "$ID" >/dev/null || exit $?
  else
    out="$(reg sole "$SESSION")" || exit $?
    require_id "$(printf '%s' "$out" | jq -r '.id')"
  fi
}

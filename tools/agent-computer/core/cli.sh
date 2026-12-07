#!/usr/bin/env bash
# cli.sh - the core entry point. THE ONLY CODE WITH LOGIC: the OMP extension and the MCP
# server forward to this file and add nothing (blueprint section 10). A bug fixed here is
# fixed in all three surfaces at once.
#
#   computer <action> [--id N] [flags]        actions: see `computer help`
#
# Exit: 0 ok (one JSON object on stdout) | 1 REFUSED (a named token on stderr) | 2 usage

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/lib.sh"
. "$HERE/govern.sh"
. "$HERE/runtime.sh"
. "$HERE/surface.sh"
. "$HERE/drive.sh"
. "$HERE/terminal.sh"
. "$HERE/state.sh"
. "$HERE/session.sh"

usage() {
  cat <<'EOF'
computer - a self-contained Linux computer: a headed display, a terminal, a scoped filesystem

  probe                                  the capability record + the selected adapters
  doctor [--json]                        every adapter re-probed, orphans, the refusal top-5
  shell up    --id N [--adapter A] [--size WxH]    create instance N (REFUSED INSTANCE_LIVE if it is)
  shell down  --id N | --all | --orphans           scoped teardown
  shell spawn --id N [--cdp PORT] -- ARGV...       launch an app INTO the instance's display
  shell list                                       every live instance
  displays                               every X display and its window count
  focus       --id N --title RE | --win W          BIND a window (a record write; never raises)
  screenshot  --id N [--out F] [--cdp PORT]        a PNG + its distinct-colour count
  click       --id N --x X --y Y [--button B]      delivered to the bound window or over CDP
  type        --id N --text S                      ditto
  key         --id N --key K                       ditto
  terminal send --id N --text S [--no-enter]       tmux send-keys in the instance's own tmux
  terminal read --id N [--lines N]                 tmux capture-pane
  state get   --id N --key K                       a row from the instance's scoped store
  state put   --id N --key K --value V [--db P]    a row, or SCOPE_VIOLATION
  state battery                                    the store's own battery, run in place
  app install --id N --name NAME [--default] -- ARGV...   register an application
  app launch  --id N [--name NAME]                         launch it into the instance
  view        --id N --confirm           THE ONLY ACTION PERMITTED TO RAISE A WINDOW (--confirm: a human asked)
  activate                               REFUSED ACTIVATE_FORBIDDEN, always
  mcp --stdio                            serve this same action table over MCP
EOF
}

# Actions are written "shell up" on the command line and "shell_up" over MCP/extension.
verb="${1:-help}"; shift || true
case "$verb" in
  shell|terminal|state|app|instance) sub="${1:-}"; shift || true; verb="${verb}_${sub}" ;;
esac
case "$verb" in
  help|-h|--help|"") usage; exit 2 ;;
  mcp_*|mcp) exec node "$CU_HOME/mcp/server.mjs" ;;
esac

CU_ARGS=("$@")
parse_flags "$@"
# ONE CONTRACT ON EVERY SURFACE (W7 verb sweep, 2026-11-03): the extension and the MCP server refuse an argument a verb does not take, and the CLI
# ran `probe --bogus 1`, `shell list --bogus 1`, `state battery --bogus 1` ... with rc 0. Every parsed flag must be in the verb's actions.json row
# (dashes read as underscores), or --session, or one of the verb's CLI-only extras: --kind (the claim kind of shell up / instance claim) and --cmd
# (the single-string form of shell spawn).
if jq -e --arg v "$verb" '.actions | has($v)' "$HERE/actions.json" >/dev/null 2>&1; then
  _takes=" session $(jq -r --arg v "$verb" '.actions[$v].flags[]' "$HERE/actions.json" | tr '\n' ' ') "
  case "$verb" in shell_up|instance_claim) _takes+="kind " ;; shell_spawn) _takes+="cmd " ;; esac
  for _k in "${!FLAG[@]}"; do
    [[ "$_takes" == *" ${_k//-/_} "* ]] || refuse BAD_ARGS "'--$_k' is not an argument of '$verb' (it takes:$(printf '%s' "$_takes" | sed 's/ session / /; s/  */ --/g'))"
  done
fi

# bind the instance id for every action that takes one: it must be an instance THIS session owns (core/session.sh).
# A GUEST instance (runtime=guest: a non-Linux host self-hosting the computer in QEMU, blueprint section 9 L1) runs planes L2-L5 INSIDE the guest:
# every action on it is forwarded there with this session (it was only booted - every later verb ran natively against nothing, W5 2026-11-03).
# shell_down stays on the host: its teardown kills the recorded qemu by start-time token like any compositor.
needs_id() {
  bind_instance
  if [ "$verb" != shell_down ] && [ "$(rec_get "$ID" runtime 2>/dev/null || true)" = guest ]; then
    exec bash "$HERE/guest/boot.sh" forward-as "$SESSION" "$verb" "${CU_ARGS[@]}"
  fi
}

# C3 around any verb that drives an instance: the focused window and the top of the
# operator's stack, before and after, by IDENTITY. A move onto one of OUR windows is a theft.
c3_wrap() {
  local label="$1"; shift
  local before after out rc smp samples tag
  before="$(c3_snapshot "${ID:-}")"
  smp="$(c3_sampler_start "${ID:-}")"
  out="$("$@")"; rc=$?
  samples="$(c3_sampler_stop "$smp")"
  after="$(c3_snapshot "${ID:-}")"
  # CHECK FIRST, then re-raise the verb's status: exiting before c3_check meant a focus theft during a verb that
  # also FAILED was never examined, and an unobservable host display passed on the failure path. A theft
  # outranks the verb's own failure (a refusal exits 1 here); otherwise the original status and stdout survive.
  if [ "$rc" -ne 0 ]; then
    ( c3_check "$before" "$after" "$label" "" "$samples" ) || exit $?
    [ -z "$out" ] || printf '%s\n' "$out"
    exit "$rc"
  fi
  c3_check "$before" "$after" "$label" "" "$samples"
  tag='"c3":"held"'; [ "$before" = none ] && tag='"c3":"n/a: this host has no display to observe"'
  if [[ "$out" == *"}" ]]; then printf '%s,%s}\n' "${out%\}}" "$tag"; else printf '%s\n' "$out"; fi
}

json_record() {   # ID -> {"key":"value",...} from the instance record
  local f out="" k v; f="$(rec_file "$1")"
  [ -f "$f" ] || { printf '{}'; return; }
  while IFS='=' read -r k v; do [ -n "$k" ] && out="${out:+$out,}\"$k\":\"$(jesc "$v")\""; done < "$f"
  printf '{%s}' "$out"
}

case "$verb" in

  probe) bash "$HERE/probe.sh" ;;

  doctor)
    pj="$(bash "$HERE/probe.sh")" || exit $?
    rows="$(tail -200 "$LEDGER" 2>/dev/null | grep -oE '"token":"[A-Z_]+"' | cut -d'"' -f4 | sort | uniq -c | sort -rn | head -5)"
    orph="$(inst_orphans | tr '\n' ';')"
    if [ "$(flag json)" = 1 ]; then
      printf '{"probe":%s,"orphans":"%s","refusal_top5":"%s"}\n' "$pj" "$(jesc "$orph")" "$(jesc "$(printf '%s' "$rows" | tr '\n' ';')")"
    else
      echo "DOCTOR"
      printf '%s' "$pj" | jq -r '"  kernel    \(.os.kernel) \(.os.arch)  native_linux=\(.os.native_linux)\n  runtime   \(.selected.runtime)\n  surface   \(.selected.surface)"' 2>/dev/null \
        || printf '  %s\n' "$pj"
      printf '%s' "$pj" | jq -r '.surface.adapters[] | "  adapter   \(.adapter): " + (if .available then "AVAILABLE" else "UNAVAILABLE - \(.reason)" end)' 2>/dev/null
      echo "  orphans   ${orph:-none}"
      echo "  refusals  ${rows:-none}" | tr '\n' ' '; echo
      [[ "$pj" == *'"surface":null'* ]] && { echo "VERDICT   NOT_DRIVEABLE"; exit 1; }
      echo "VERDICT   DRIVEABLE"
    fi
    ;;

  shell_up)
    # the registry ALLOCATES the id for this session (or re-issues the one it already owns): two agents can never be handed the same
    # instance, and an id owned by another session is refused by name. A claim this call creates is released if the start fails.
    session_resolve
    want="$(flag id)"; [ -z "$want" ] || require_id "$want"
    claim="$(reg claim "$SESSION" "$(flag kind computer)" "$want")" || exit $?
    require_id "$(printf '%s' "$claim" | jq -r '.id')"; id="$ID"
    if [ "$(printf '%s' "$claim" | jq -r '.reused')" = false ]; then
      UP_RELEASE=1
      trap '[ "${UP_RELEASE:-0}" = 1 ] && bun "$REGISTRY_CLI" "$ROOT" release "$SESSION" "$id" >/dev/null 2>&1' EXIT
    fi
    # L1: the runtime plane decides WHERE planes L2-L5 run. On a Linux host it is native and
    # the guest never starts; on any other host with no QEMU and no agentOS this is
    # REFUSED NO_RUNTIME - it is never a degraded shell.
    runtime="$(runtime_select)" || exit $?
    # the same checks run twice: here for a fast, lock-free refusal, and again INSIDE the per-id lock (up_locked)
    # - two concurrent `shell up --id N` both passed these checks, serialised on the lock, and the loser still ran
    # surface_up, creating a second display for one id (anti-pattern A4)
    up_checks() {
      local opid
      inst_reap_stale "$1"
      if inst_live "$1"; then refuse INSTANCE_LIVE "instance $1 is already running (pid $(inst_pid "$1")) - run: computer shell down --id $1"; fi
      [ -f "$(rec_file "$1")" ] && refuse INSTANCE_LIVE "instance $1 is already bound (adapter $(rec_get "$1" adapter)) - run: computer shell down --id $1"
      opid="$(inst_orphans | awk -v id="$1" '$2==id {print $1; exit}')"
      [ -n "$opid" ] && refuse INSTANCE_LIVE "an untracked compositor (pid $opid) already holds --socket=computer-use$1 - run: computer shell down --orphans"
      return 0
    }
    up_locked() { up_checks "$1"; surface_up "$1" "$2" "$3"; }
    up_checks "$id"
    if [ "$runtime" != native ]; then CU_SESSION_ID="$SESSION" bash "$HERE/guest/boot.sh" "$runtime" "$id" || exit $?; exit 0; fi
    adapter="$(surface_choose "$(flag adapter "${CU_ADAPTER:-}")")" || exit $?
    slot="$(with_up_lock "$id" up_locked "$id" "$adapter" "$(flag size)")" || exit $?
    UP_RELEASE=0
    printf '{"ok":true,"id":%s,"session":"%s","adapter":"%s","display":":%s","x_slot":"%s","instance":%s}\n' \
      "$id" "${SESSION:0:8}" "$adapter" "$slot" "$slot" "$(json_record "$id")"
    ;;

  shell_down)
    session_resolve
    if [ "$(flag all)" = 1 ]; then
      # "all" means all of THIS SESSION's instances. It used to glob every instance on the host and tear down other agents' computers.
      n=0; failed=""
      mine="$(reg list "$SESSION")" || exit $?
      for i in $(printf '%s' "$mine" | jq -r '.instances[].id'); do
        if [ -f "$(rec_file "$i")" ]; then
          if ( surface_down "$i" >/dev/null ); then n=$((n+1)); else failed="$failed $i"; continue; fi
        fi
        reg release "$SESSION" "$i" >/dev/null || failed="$failed $i"
      done
      [ -z "$failed" ] || refuse TEARDOWN_INCOMPLETE "instance(s)${failed} could not be torn down; the other $n were"
      printf '{"ok":true,"down":"all","instances":%s}\n' "$n"
    elif [ "$(flag orphans)" = 1 ]; then
      killed=""
      while read -r pid oid; do
        [ -n "$pid" ] || continue
        # an orphan has no start-time token, so identity is re-proven at the moment of the kill: the pid must STILL be
        # the compositor of that socket (a pid recycled since `inst_orphans` ran would otherwise take an unrelated group
        # down)
        # an instance some session has CLAIMED is not an orphan - its record may simply not be written yet (a start in progress)
        claimed="$(reg owner "$oid")" || exit $?
        [ "$(printf '%s' "$claimed" | jq -r '.session')" = null ] || continue
        if [ -r "/proc/$pid/cmdline" ] && tr '\0' ' ' < "/proc/$pid/cmdline" | grep -qF -- "--socket=computer-use$oid"; then
          kill_group "$pid" && killed="$killed $pid"
        fi
      done < <(inst_orphans)
      printf '{"ok":true,"down":"orphans","killed":"%s"}\n' "${killed# }"
    else
      needs_id; id="$ID"
      if [ ! -f "$(rec_file "$id")" ]; then reg release "$SESSION" "$id" >/dev/null || exit $?; refuse NOT_UP "instance $id is not up (its claim was released)"; fi
      killed="$(surface_down "$id")" || exit $?
      reg release "$SESSION" "$id" >/dev/null || exit $?
      printf '{"ok":true,"down":%s,"killed":"%s"}\n' "$id" "$killed"
    fi
    ;;

  shell_spawn)
    needs_id
    if [ ${#REST[@]} -eq 0 ] && [ -n "$(flag cmd)" ]; then
      # --cmd is a command LINE split into argv with shell quoting rules, then exec'd directly.
      # It is NOT handed to `bash -c`: that re-parsed ;, &&, |, $(...) and backticks, so one
      # stray character ran extra commands. Use `--` + argv or an app for shell constructs.
      case "$(flag cmd)" in *$'\n'*) refuse BAD_ARGS "--cmd must be a single line" ;; esac
      # capture first: mapfile's own status would mask a failing split, leaving REST empty
      _split="$(python3 -c 'import shlex,sys
try: print("\n".join(shlex.split(sys.argv[1])))
except ValueError as e: sys.exit("--cmd could not be split: %s" % e)' "$(flag cmd)" 2>&1)" \
        || refuse BAD_ARGS "$_split"
      mapfile -t REST <<<"$_split"
    fi
    c3_wrap "spawn" drv_spawn "$ID"
    ;;

  shell_list)
    session_resolve; out=""
    mine="$(reg list "$SESSION")" || exit $?
    for i in $(printf '%s' "$mine" | jq -r '.instances[].id'); do
      inst_reap_stale "$i"
      [ -f "$(rec_file "$i")" ] || continue
      out="${out:+$out,}{\"id\":$i,\"record\":$(json_record "$i")}"
    done
    printf '{"ok":true,"session":"%s","instances":[%s]}\n' "${SESSION:0:8}" "$out"
    ;;

  instance_claim)
    # ask for an instance without bringing it up (CanvasApp does this, then brings up its own layers on the id it got)
    session_resolve; want="$(flag id)"; [ -z "$want" ] || require_id "$want"
    claim="$(reg claim "$SESSION" "$(flag kind computer)" "$want")" || exit $?
    printf '%s\n' "$claim"
    ;;
  instance_list)    session_resolve; out="$(reg list "$SESSION")" || exit $?; printf '%s\n' "$out" ;;
  instance_release) session_resolve; require_id "$(flag id)"; out="$(reg release "$SESSION" "$ID")" || exit $?; printf '%s\n' "$out" ;;
  instance_check)   bind_instance; printf '{"ok":true,"id":%s,"owned":true}\n' "$ID" ;;

  displays)
    # only the displays of THIS session's own instances: the host's other X displays (the operator's, other sessions') are not listed
    session_resolve; slots=""
    mine="$(reg list "$SESSION")" || exit $?
    for i in $(printf '%s' "$mine" | jq -r '.instances[].id'); do s="$(rec_get "$i" x_slot 2>/dev/null || true)"; [ -z "$s" ] || slots="$slots $s"; done
    drv_displays $slots ;;
  focus)       needs_id; c3_wrap "focus" drv_focus "$ID" ;;
  screenshot)  needs_id; c3_wrap "screenshot" drv_screenshot "$ID" ;;
  look)        needs_id; c3_wrap "look" drv_look "$ID" ;;
  click)       needs_id; c3_wrap "click" drv_click "$ID" ;;
  type)        needs_id; c3_wrap "type" drv_type "$ID" ;;
  key)         needs_id; c3_wrap "key" drv_key "$ID" ;;
  activate)    drv_activate ;;

  terminal_send)
    needs_id
    # a send with no --text sent a bare Enter and answered ok (W7 sweep): an empty --text "" is still a deliberate Enter; an ABSENT one is refused
    [ -n "${FLAG[text]+set}" ] || refuse BAD_ARGS "terminal send needs --text TEXT (use --text \"\" for a bare Enter, or the key verb)"
    term_send "$ID" "$(flag text)" "$([ "$(flag no-enter)" = 1 ] && echo 0 || echo 1)" || exit $?
    printf '{"ok":true,"session":"%s"}\n' "$(term_sess "$ID")"
    ;;
  terminal_read)
    needs_id
    txt="$(term_read "$ID" "$(flag lines 50)")" || exit $?
    printf '{"ok":true,"session":"%s","text":"%s"}\n' "$(term_sess "$ID")" "$(jesc "$txt")"
    ;;

  state_get)     needs_id; state_get "$ID" "$(flag key)" ;;
  state_put)     needs_id; state_put "$ID" "$(flag key)" "$(flag value)" "$(flag db)" ;;
  state_battery)
    # the CLI contract is ONE JSON OBJECT on stdout; the test text is carried INSIDE it
    tbat="$(state_battery 2>&1)" || {
      trc=$?
      printf '{"ok":false,"rc":%s,"output":"%s"}\n' "$trc" "$(jesc "$(printf '%s' "$tbat" | tail -6)")"
      exit "$trc"
    }
    printf '{"ok":true,"rc":0,"output":"%s"}\n' "$(jesc "$(printf '%s' "$tbat" | tail -6)")" ;;

  app_install)
    needs_id
    [ -n "$(flag name)" ] || refuse BAD_ARGS "app install needs --name"
    [ ${#REST[@]} -gt 0 ] || refuse NEED_CMD "app install needs the command after '--'"
    [[ "$(flag name)" =~ ^[A-Za-z0-9_-]+$ ]] || refuse BAD_ARGS "app name must match [A-Za-z0-9_-]+"
    mkdir -p "$(idir "$ID")/apps"
    printf '%s\n' "${REST[@]}" > "$(idir "$ID")/apps/$(flag name).argv"
    [ "$(flag default)" = 1 ] && printf '%s' "$(flag name)" > "$(idir "$ID")/apps/.default"
    printf '{"ok":true,"app":"%s","argc":%s}\n' "$(flag name)" "${#REST[@]}"
    ;;
  app_launch)
    needs_id
    name="$(flag name)"; [ -n "$name" ] || name="$(cat "$(idir "$ID")/apps/.default" 2>/dev/null || true)"
    [ -n "$name" ] || refuse NO_APP "no --name given and no default app registered for instance $ID"
    # the same allowlist app_install enforces: `--name ../../x` made "apps/$name.argv" escape apps/, and the file it
    # named was then read as ARGV and executed by drv_spawn
    [[ "$name" =~ ^[A-Za-z0-9_-]+$ ]] || refuse BAD_ARGS "app name must match [A-Za-z0-9_-]+, got '$name'"
    [ -f "$(idir "$ID")/apps/$name.argv" ] || refuse NO_APP "app '$name' is not installed for instance $ID"
    mapfile -t REST < "$(idir "$ID")/apps/$name.argv"
    c3_wrap "app launch" drv_spawn "$ID"
    ;;

  view)
    # THE ONLY VERB PERMITTED TO RAISE A WINDOW. It is explicit, it is named, and it
    # exists so a human can ask for the instance to come forward - nothing else may.
    needs_id; id="$ID"
    [ "$(flag confirm)" = 1 ] || refuse VIEW_UNCONFIRMED "view raises a window on the operator's screen. Pass --confirm only when the operator asked to see this instance."
    adapter="$(rec_get "$id" adapter 2>/dev/null || true)"
    [ -n "$adapter" ] || refuse NOT_UP "instance $id is not up"
    surface_valid_adapter "$adapter" || refuse BAD_ADAPTER "instance $id records adapter '$adapter', which is not in the adapters list (tampered record?)"
    bash "$HERE/adapters/$adapter.sh" view "$id" || exit $?
    # BUG 3: report the MEASURED state after raising - the raise's own rc says nothing about visibility
    vpage="$(rec_get "$id" page 2>/dev/null || true)"
    if [ -n "$vpage" ] && [ -n "$ORCA_WORKTREE_ID" ] && [ -n "$ORCA_CLI_BIN_DIR" ]; then
      vp="$("$ORCA_CLI_BIN_DIR/orca" eval --page "$vpage" --expression "JSON.stringify({w:innerWidth,h:innerHeight,v:document.visibilityState})" --json 2>/dev/null | jq -r '.result.result // empty')"
      if [ -n "$vp" ]; then echo "  measured  $(printf '%s' "$vp" | jq -r '"\(.w)x\(.h) \(.v)"')"; jq -nc --argjson m "$(printf '%s' "$vp" | jq -c .)" '{ok:true, measured:$m}'; fi
    fi
    ;;

  *) refuse BAD_VERB "unknown action '$verb' - run: computer help" ;;
esac

#!/bin/sh
# Fast-path (<2ms) PreToolUse router for epochseal-continuity.
# Invoked as `sh ./scripts/pre_tool_fastpath.sh` so both Antigravity host and
# replay_incident_transcript.py (command.split()) execute cleanly without shell-quoting hazards.
IN="$(cat)"
STATE_DIR="${AGY_STATE_DIR:-$HOME/.gemini/config/state}"
SENTINEL="$STATE_DIR/turn0_pending"
MD_ROOT="${AGY_EPOCH_MARKDOWN_ROOT:-}"

# 1. Always invoke Python hook if Turn-0 post-compaction wakeup sentinel is armed
if [ -f "$SENTINEL" ]; then
  printf '%s' "$IN" | python3 ./scripts/epochseal_continuity_hook.py pre-tool-use
  exit $?
fi

# 1b. Skip Python fast-path for pure read-only file/search tools when no wakeup sentinel is armed (D-H1)
case "$IN" in
  *'"tool_name":"read_file"'*|*'"tool_name": "read_file"'*|*'"toolName":"read_file"'*|*'"name":"read_file"'*|*'"name": "read_file"'*|*'"tool_name":"view_file"'*|*'"name":"view_file"'*|*'"tool_name":"grep_search"'*|*'"name":"grep_search"'*|*'"tool_name":"find_by_name"'*|*'"name":"find_by_name"'*|*'"tool_name":"list_dir"'*|*'"name":"list_dir"'*)
    printf '{"decision":"allow"}\n'
    exit 0
    ;;
esac

# 1c. Forward subagent/swarm delegation tools to Python hook so PreToolUse registers MiMo task ID & injects actor.checkpoint.txt (AP-06 / TR-16)
case "$IN" in
  *invoke_subagent*|*send_message*|*swarm*)
    printf '%s' "$IN" | python3 ./scripts/epochseal_continuity_hook.py pre-tool-use
    exit $?
    ;;
esac

# 2. Invoke Python hook for epoch-markdown / durable-facts / checkpoint / MEMORY / notes / progress / symlink-creation / custom MD_ROOT path-guard checks
case "$IN" in
  *epoch-markdown*|*durable-facts*|*checkpoint.md*|*checkpoint-*.md*|*.raw-extract-trace*|*MEMORY.md*|*notes.md*|*progress.md*|*"ln -s"*|*os.symlink*|*os.rename*|*".rename("*|*shutil.*)
    printf '%s' "$IN" | python3 ./scripts/epochseal_continuity_hook.py pre-tool-use
    exit $?
    ;;
esac

# 2b. Zero-fork (<0.3ms) POSIX symlink check for /tmp/* and /var/tmp/* paths (walks up to 4 ancestor
#     directories to catch nested symlinked directories while keeping normal /tmp/ files on <2ms fast-path!)
_check_symlink_ancestors() {
  _p="$1"
  _d=0
  while [ "$_d" -lt 4 ] && [ -n "$_p" ] && [ "$_p" != "/" ] && [ "$_p" != "/tmp" ] && [ "$_p" != "/var/tmp" ] && [ "$_p" != "/var" ]; do
    if [ -L "$_p" ]; then
      return 0
    fi
    _p="${_p%/*}"
    _d=$((_d + 1))
  done
  return 1
}

case "$IN" in
  */tmp/*|*/var/tmp/*)
    for _pfx in "/var/tmp/" "/tmp/"; do
      _rest="$IN"
      while :; do
        case "$_rest" in
          *"$_pfx"*)
            _rest="${_rest#*"$_pfx"}"
            _tok="${_pfx}${_rest%%\"*}"
            _tok="${_tok%%\'*}"
            _tok="${_tok%% *}"
            _tok="${_tok%%,*}"
            _tok="${_tok%%;*}"
            _tok="${_tok%%\}*}"
            _tok="${_tok%%\]*}"
            _tok="${_tok%%\)*}"
            _tok="${_tok%%\\*}"
            if _check_symlink_ancestors "$_tok"; then
              printf '%s' "$IN" | python3 ./scripts/epochseal_continuity_hook.py pre-tool-use
              exit $?
            fi
            ;;
          *) break ;;
        esac
      done
    done
    ;;
esac

if [ -n "$MD_ROOT" ]; then
  case "$IN" in
    *"$MD_ROOT"*)
      printf '%s' "$IN" | python3 ./scripts/epochseal_continuity_hook.py pre-tool-use
      exit $?
      ;;
  esac
fi

# 3. Dormant V7 Semantica PreToolUse session_id stamp ONLY when explicitly opted-in
if [ "${AGY_ENABLE_SEMANTICA_V7:-0}" = "1" ]; then
  case "$IN" in
    *semantica_record_decision*|*semantica_refine_decision*|*semantica_override_decision*)
      printf '%s' "$IN" | python3 ./scripts/epochseal_continuity_hook.py pre-tool-use
      exit $?
      ;;
  esac
fi

printf '{"decision":"allow"}\n'
exit 0

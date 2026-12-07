#!/usr/bin/env bash
# runtime.sh - L1. Where planes L2-L5 execute (blueprint section 9).
# Sourced. Needs lib.sh.
#
#   runtime_select      print native | guest | agentos, or refuse NO_RUNTIME
#
# THE OPERATOR'S RULE, implemented literally: if the host IS Linux the runtime is native
# and the guest NEVER starts (anti-pattern A8). The guest and agentOS exist only for a
# host that is not Linux. There is no override that forces a guest onto a Linux host.

# the qemu that matches THIS host's architecture. The detection was hard-coded to qemu-system-x86_64, so an
# Apple-silicon or other ARM host that has qemu-system-aarch64 read as "no QEMU".
qemu_for_host() {
  case "$(uname -m)" in
    x86_64|amd64)   printf 'qemu-system-x86_64' ;;
    arm64|aarch64)  printf 'qemu-system-aarch64' ;;
    *)              printf 'qemu-system-%s' "$(uname -m)" ;;
  esac
}

runtime_select() {
  if [ "$(uname -s)" = Linux ]; then printf 'native'; return 0; fi
  if command -v "$(qemu_for_host)" >/dev/null 2>&1; then printf 'guest'; return 0; fi
  if [ -n "${CU_AGENTOS:-}" ]; then printf 'agentos'; return 0; fi
  refuse NO_RUNTIME "this host is $(uname -s), not Linux, and has neither QEMU nor agentOS - install QEMU (a Linux guest self-hosts the computer) or run on a Linux host"
}

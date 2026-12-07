#!/usr/bin/env bash
# forward.sh - runs INSIDE the guest. boot.sh's op_forward pipes the action's arguments in as NUL-delimited DATA on
# stdin; this rebuilds them into an argv and execs the tool. The arguments never pass through a shell's command-line
# parser, so delivery does not depend on the guest's login-shell quoting dialect. MEASURED on the current image
# (Alpine 3.22.7, busybox 1.37 ash): the OLD `printf %q` command text ALSO arrived intact there - this is portability
# hardening for a different guest shell, not the fix of an observed corruption.
set -u
a=()
while IFS= read -r -d "" x; do a+=("$x"); done
exec /opt/computer-use/computer "${a[@]}"

#!/usr/bin/env bash
# assert.sh - the guest image's PRESENCE ASSERTION. Run inside the guest (boot.sh does it on
# every boot, and the image build must run it before sealing the image).
#
# Every binary named in manifest.txt must be on PATH. Anything missing is listed BY NAME with
# the package that provides it, and the exit is non-zero: a missing binary is a failure of the
# IMAGE, found at image build, never at first use.
#
# Exit: 0 complete, 1 incomplete (GUEST_IMAGE_INCOMPLETE on stdout, one line per missing binary).
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="${1:-$HERE/manifest.txt}"
# the verdict must not depend on the CALLER's PATH (an image-build shell and an ssh session differ): pin it
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
# FAIL CLOSED: a manifest that cannot be read made `done < "$MANIFEST"` fail, the loop body never ran, `missing`
# stayed 0 and the final test exited 0 - a broken image passed. An unreadable or empty manifest is INCOMPLETE.
if [ ! -r "$MANIFEST" ]; then echo "GUEST_IMAGE_INCOMPLETE: the manifest $MANIFEST cannot be read"; exit 1; fi
missing=0; checked=0
while IFS= read -r line || [ -n "${line:-}" ]; do
  set -- $line
  bin="${1:-}"; pkg="${2:-}"
  case "$bin" in ""|"#"*) continue ;; esac
  checked=$((checked + 1))
  # `type -P` finds an executable FILE on PATH; `command -v` also answers for builtins, functions and aliases
  # (test, time, echo), so a binary missing from the image could still read as present
  if [ -z "$(type -P "$bin" 2>/dev/null)" ]; then
    [ "$missing" -eq 0 ] && echo "GUEST_IMAGE_INCOMPLETE: the image lacks:"
    echo "  $bin  (apk add $pkg)"; missing=$((missing + 1))
  fi
done < "$MANIFEST"
if [ "$checked" -eq 0 ]; then echo "GUEST_IMAGE_INCOMPLETE: the manifest $MANIFEST names no binary, so nothing was asserted"; exit 1; fi
[ "$missing" -eq 0 ]

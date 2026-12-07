#!/usr/bin/env bash
# guest.sh - ST-4: the guest runtime, driven through the tool's OWN op_guest/op_forward, not around them.
#   G0 the installed image's sha256 matches its recorded sidecar (a swapped or half-copied image is named)
#   G1 controls: no image / an empty image are GUEST_IMAGE_ABSENT - the gate can say NO
#   G2 the guest BOOTS: sshd answers and guest/rootfs/assert.sh passes inside it
#   G3 the guest runs THE CURRENT TOOL: its sealed manifest equals the host's (a stale payload is a FAIL, never a note)
#   G4 a real app is spawned inside the guest, a screenshot is taken THERE, fetched over ssh and is a populated PNG
#   G5 teardown leaves no qemu, no listening guest port and no record
# A missing image is a LOUD FAIL (GUEST_IMAGE_ABSENT), never a skip: a gate that skips is a gate that cannot fail.
# Exit: 0 all hold, 1 a check failed.   Needs qemu-system-x86_64, ssh, scp, python3+PIL.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E="$(cd "$HERE/.." && pwd)"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n        %s\n' "$1" "${2:-}"; }

ID="${CU_GUEST_TEST_ID:-6}"
IMG="${CU_GUEST_IMAGE:-$HOME/.cache/computer-use/guest/guest-bootable.qcow2}"
KEY="${CU_GUEST_KEY:-$HOME/.ssh/id_ed25519}"
ROOT="${CU_STATE_ROOT:-${XDG_RUNTIME_DIR:-$HOME/.cache}/computer-use-guest-test}"
export CU_STATE_ROOT="$ROOT"; mkdir -p "$ROOT"
PORTS="$((2200 + ID)) $((5950 + ID)) $((6200 + ID))"
SHOT_LOCAL="$(mktemp "${TMPDIR:-/tmp}/guest-frame.XXXXXX.png")"; W_WRONG="$(mktemp "${TMPDIR:-/tmp}/guest-wrongkey.XXXXXX")"
ssh_opts=(-p "$((2200 + ID))" -i "$KEY" -o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o "UserKnownHostsFile=$ROOT/i$ID/known_hosts" -o ConnectTimeout=5 -o BatchMode=yes)
scp_opts=(-P "$((2200 + ID))" -i "$KEY" -o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o "UserKnownHostsFile=$ROOT/i$ID/known_hosts" -o ConnectTimeout=5 -o BatchMode=yes)
gssh() { ssh "${ssh_opts[@]}" root@127.0.0.1 "$@"; }

teardown() {   # our own instance only
  CU_STATE_ROOT="$ROOT" bash "$E/computer" shell down --id "$ID" >/dev/null 2>&1 || true
}
trap 'teardown; rm -f "$SHOT_LOCAL" "$W_WRONG"' EXIT

for t in qemu-system-x86_64 ssh scp python3; do command -v "$t" >/dev/null 2>&1 || { echo "  FAIL  GUEST_NO_TOOL: $t is required"; exit 1; }; done

echo "── G0 the installed image ──"
if [ ! -s "$IMG" ]; then bad "G0 GUEST_IMAGE_ABSENT" "no image at $IMG - install it (the sha-recorded qcow2) before this gate can run"; echo; printf ' GUEST: PASS %d · FAIL %d\n' "$PASS" "$FAIL"; exit 1; fi
if [ -r "$IMG.sha256" ]; then
  want="$(cut -d' ' -f1 "$IMG.sha256")"; got="$(sha256sum "$IMG" | cut -d' ' -f1)"
  [ "$want" = "$got" ] && ok "G0 image sha256 ${got:0:12} matches its recorded sidecar" || bad "G0 image sha256" "recorded $want, on disk $got"
else
  bad "G0 image sidecar" "$IMG.sha256 is missing - an unrecorded image has no identity"
fi

[ -s "$IMG.hostkey" ] && ok "G0 the image has a recorded host key" || bad "G0 host key" "$IMG.hostkey is missing - the guest cannot be authenticated"
echo "── G1 controls: the gate can say NO ──"
o="$(env -u CU_GUEST_IMAGE bash "$E/core/guest/boot.sh" guest "$ID" 2>&1 | head -1)"
case "$o" in *GUEST_IMAGE_ABSENT*) ok "G1 no image configured -> GUEST_IMAGE_ABSENT" ;; *) bad "G1 no image" "$o" ;; esac
: > "$ROOT/empty.qcow2"
o="$(CU_GUEST_IMAGE="$ROOT/empty.qcow2" bash "$E/core/guest/boot.sh" guest "$ID" 2>&1 | head -1)"
case "$o" in *GUEST_IMAGE_ABSENT*) ok "G1 an empty image file -> GUEST_IMAGE_ABSENT" ;; *) bad "G1 empty image" "$o" ;; esac
rm -f "$ROOT/empty.qcow2"

echo "── G2 the guest boots ──"
t0=$(date +%s)
o="$(CU_GUEST_IMAGE="$IMG" CU_GUEST_KEY="$KEY" timeout 420 bash "$E/core/guest/boot.sh" guest "$ID" 2>&1 | tail -3)"; rc=${PIPESTATUS[0]}
qpid="$(cat "$ROOT/i$ID/qemu.pid" 2>/dev/null)"
if [ "$rc" = 0 ] && [[ "$qpid" =~ ^[0-9]+$ ]] && kill -0 "$qpid" 2>/dev/null; then ok "G2 boot.sh guest $ID answered in $(( $(date +%s) - t0 ))s (qemu pid $qpid, sshd up, assert.sh passed)"
else bad "G2 guest boot" "rc=$rc out=[$(printf '%s' "$o" | tr '\n' ' ' | cut -c1-300)]"; fi

echo "── G3 the guest runs the CURRENT tool ──"
hostm="$(sha256sum "$E/MANIFEST.sha256" | cut -d' ' -f1)"
guestm="$(gssh 'sha256sum /opt/computer-use/MANIFEST.sha256 2>/dev/null' 2>/dev/null | cut -d' ' -f1)"
[ -n "$guestm" ] && [ "$guestm" = "$hostm" ] && ok "G3 the guest's sealed manifest equals the host's (${hostm:0:12})" \
  || bad "G3 guest payload drift" "host manifest ${hostm:0:12}, guest manifest ${guestm:-unreadable} - the guest is running a different tool than the one that was just proven"

echo "── G4 a real app, a real frame, inside the guest ──"
sp="$(CU_GUEST_KEY="$KEY" bash "$E/core/guest/boot.sh" forward shell_spawn --id "$ID" -- xev 2>&1 | tail -2 | tr '\n' ' ')"
sleep 3
sh="$(CU_GUEST_KEY="$KEY" bash "$E/core/guest/boot.sh" forward screenshot --id "$ID" --out /tmp/guest-g4.png 2>&1 | tail -1)"
if scp "${scp_opts[@]}" root@127.0.0.1:/tmp/guest-g4.png "$SHOT_LOCAL" >/dev/null 2>&1 && [ -s "$SHOT_LOCAL" ]; then
  r="$(python3 - "$SHOT_LOCAL" <<'PYEND'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
cols = im.getcolors(maxcolors=1 << 24) or []
print(f"{im.size[0]}x{im.size[1]} colours={len(cols)}")
PYEND
)"
  n="${r##*colours=}"
  [ "${n:-0}" -ge 2 ] && ok "G4 the guest frame is a populated PNG ($r) fetched from inside the guest: $SHOT_LOCAL" || bad "G4 blank guest frame" "$r spawn=[$sp] shot=[$sh]"
else
  bad "G4 guest frame" "could not fetch /tmp/guest-g4.png from the guest. spawn=[$sp] shot=[$sh]"
fi

echo "── G6 the guest's host key is PINNED ──"
pinned="$(cut -d' ' -f1,2 "$IMG.hostkey" 2>/dev/null)"; seen="$(awk '{print $2" "$3}' "$ROOT/i$ID/known_hosts" 2>/dev/null | head -1)"
[ -n "$pinned" ] && [ "$pinned" = "$seen" ] && ok "G6 the instance's known_hosts holds exactly the key recorded beside the image (written before any connection)" || bad "G6 host key pin" "recorded=[${pinned:0:40}] known_hosts=[${seen:0:40}]"
printf '[127.0.0.1]:%s ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\n' "$((2200 + ID))" > "$W_WRONG" 2>/dev/null || true
o="$(ssh "${ssh_opts[@]/UserKnownHostsFile=*/UserKnownHostsFile=$W_WRONG}" root@127.0.0.1 true 2>&1 | head -2 | tr '\n' ' ')"
case "$o" in *"Host key verification failed"*|*"REMOTE HOST IDENTIFICATION"*) ok "G6 control: a DIFFERENT host key on that port is refused, not trusted" ;; *) bad "G6 control: wrong key accepted" "$o" ;; esac

echo "── G7 arguments survive the forward byte for byte (a REGRESSION check: the old %q form also passed on this guest, measured) ──"
CU_GUEST_KEY="$KEY" bash "$E/core/guest/boot.sh" forward terminal_send --id "$ID" --no-enter --text $'FWNL1\nFWNL2' >/dev/null 2>&1; sleep 1
pane="$(CU_GUEST_KEY="$KEY" bash "$E/core/guest/boot.sh" forward terminal_read --id "$ID" --lines 12 2>&1 | tail -1)"
case "$pane" in *'\\n'*) bad "G7 a newline was delivered as the two characters backslash-n" "${pane:0:240}" ;; *FWNL2*) ok "G7 a newline inside an argument reached the guest as a newline (both lines typed)" ;; *) bad "G7 forwarded text missing" "${pane:0:240}" ;; esac

echo "── G8 a guest that is not ready cannot be forwarded to ──"
CU_STATE_ROOT="$ROOT" bash -c "source '$E/core/lib.sh'; rec_set 7 adapter guest" >/dev/null 2>&1
o="$(CU_STATE_ROOT="$ROOT" bash "$E/core/guest/boot.sh" forward probe --id 7 2>&1 | head -1)"
case "$o" in *NOT_UP*) ok "G8 a half-booted guest record (no guest_ready) is REFUSED NOT_UP" ;; *) bad "G8 forward to a not-ready guest" "$o" ;; esac
CU_STATE_ROOT="$ROOT" bash -c "source '$E/core/lib.sh'; rec_clear 7" >/dev/null 2>&1

echo "── G5 teardown ──"
teardown; sleep 1
left_q=0; [[ "${qpid:-}" =~ ^[0-9]+$ ]] && kill -0 "$qpid" 2>/dev/null && left_q=1
left_p=0; for p in $PORTS; do [ -n "$(ss -ltnH "sport = :$p" 2>/dev/null)" ] && left_p=$((left_p + 1)); done
rec=0; [ -e "$ROOT/i$ID/state.env" ] && rec=1
[ "$left_q" = 0 ] && [ "$left_p" = 0 ] && [ "$rec" = 0 ] && ok "G5 down left no qemu, no listening guest port (ports $PORTS), no record" \
  || bad "G5 teardown" "qemu-alive=$left_q ports-listening=$left_p record-left=$rec"

echo; printf ' GUEST: PASS %d · FAIL %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

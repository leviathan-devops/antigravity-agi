#!/usr/bin/env bash
# rebuild-add.sh SRC.qcow2 OUT.qcow2 HOSTKEY_FILE BUN_BINARY [APK_PACKAGES...]
#
# Builds a NEW guest image from an existing one: copy SRC -> OUT, boot OUT WITHOUT snapshot (so the change persists), install the
# musl bun binary at /usr/local/bin/bun plus the named Alpine packages, prove inside the guest that bun runs and that bun:sqlite opens a
# database (the session registry, core/registry-cli.ts, needs exactly that), power off cleanly, and print OUT's sha256.
# SRC is only READ (cp); OUT is the only file written. The guest's host key is SRC's (the same image lineage), pinned from HOSTKEY_FILE.
# Recipe of 2026-11-03 (F-205): the guest image of 2026-11-01 predates the session registry and had no bun, so the tool inside refused
# NO_REGISTRY at `shell up`.
set -euo pipefail
src="$1" out="$2" hk="$3" bunbin="$4"; shift 4
[ -s "$src" ] && [ -s "$hk" ] && [ -x "$bunbin" ] || { echo "REFUSED  BAD_ARGS  —  need SRC, HOSTKEY, executable BUN" >&2; exit 1; }
[ ! -e "$out" ] || { echo "REFUSED  OUT_EXISTS  —  $out exists; never overwrite an image" >&2; exit 1; }
port=2297; work="$(mktemp -d)"
cp --sparse=always -- "$src" "$out"
printf '[127.0.0.1]:%s %s\n' "$port" "$(cat "$hk")" > "$work/known_hosts"
ssh=(ssh -p "$port" -i "${CU_GUEST_KEY:-$HOME/.ssh/id_ed25519}" -o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519
     -o "UserKnownHostsFile=$work/known_hosts" -o ConnectTimeout=5 -o BatchMode=yes root@127.0.0.1)
accel=tcg; [ -r /dev/kvm ] && [ -w /dev/kvm ] && accel=kvm
cpu=max; [ "$accel" = kvm ] && cpu=host   # bun needs AVX2 (boot.sh F-205)
qemu-system-x86_64 -machine "accel=$accel" -cpu "$cpu" -m 2048 -smp 2 -drive "file=$out,if=virtio" \
  -nic "user,hostfwd=tcp:127.0.0.1:$port-:22" -display none -serial "file:$work/serial.log" -daemonize -pidfile "$work/qemu.pid"
qpid="$(cat "$work/qemu.pid")"
cleanup() { kill -0 "$qpid" 2>/dev/null && { kill "$qpid"; sleep 2; }; rm -rf "$work"; }
trap cleanup EXIT
for _ in $(seq 1 90); do "${ssh[@]}" true 2>/dev/null && break; sleep 2; done
"${ssh[@]}" true || { echo "REFUSED  GUEST_BOOT_FAILED  —  sshd never answered: $(tail -3 "$work/serial.log" | tr '\n' ' ')" >&2; exit 1; }
[ "$#" -gt 0 ] && "${ssh[@]}" "apk add --no-cache $*"
"${ssh[@]}" 'cat > /usr/local/bin/bun && chmod 755 /usr/local/bin/bun' < "$bunbin"
echo "in-guest bun: $("${ssh[@]}" '/usr/local/bin/bun --version')"
echo "in-guest bun:sqlite: $("${ssh[@]}" "/usr/local/bin/bun -e 'import {Database} from \"bun:sqlite\"; const d=new Database(\":memory:\"); d.run(\"create table t(x)\"); d.run(\"insert into t values (7)\"); console.log(JSON.stringify(d.query(\"select x from t\").get()))'")"
"${ssh[@]}" 'sync; poweroff' || true
for _ in $(seq 1 60); do kill -0 "$qpid" 2>/dev/null || break; sleep 1; done
kill -0 "$qpid" 2>/dev/null && { echo "REFUSED  POWEROFF_FAILED  —  the guest did not power off within 60 s" >&2; exit 1; }
trap 'rm -rf "$work"' EXIT
sha256sum "$out"

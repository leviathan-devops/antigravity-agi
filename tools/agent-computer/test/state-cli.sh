#!/usr/bin/env bash
# state-cli.sh - core/state-cli.ts is the ONLY caller of the vendored scoped store, so it owns every check the
# vendored (verbatim, never edited) scope-guard lacks. Attacked here:
#   S1 a symlinked fs/ pointing OUTSIDE the instance: the database must NOT be created there (the vendored guard
#      is lexical and passes it)
#   S2 a symlink that stays inside the instance is legitimate
#   S3 --db is parsed as a flag for put AND get (get used to ignore it), refused when bare, repeated or followed by a flag
#   S4 --db outside the instance root, and extra positional arguments, are refused by name
#   S5 the plain round trip, and an absent key is STATE_KEY_ABSENT
# Exit: 0 all hold, 1 a check failed. Needs bun.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E="$(cd "$HERE/.." && pwd)"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n        %s\n' "$1" "${2:-}"; }
command -v bun >/dev/null 2>&1 || { echo "  FAIL  STATE_NO_BUN: bun is required"; exit 1; }
# the instance root must NOT be under /tmp: the vendored assertNotSharedGlobal refuses shared locations
BASE="$(mktemp -d "$HOME/.cache/cu-state-cli.XXXXXX")" || { echo "  FAIL  cannot create a scratch dir under \$HOME/.cache"; exit 1; }
trap 'rm -rf "$BASE"' EXIT
sc() { timeout 30 bun "$E/core/state-cli.ts" "$@" 2>&1 | head -1; }

echo "── S1 a symlinked fs/ pointing outside the instance ──"
R="$BASE/r1"; V="$BASE/victim"; mkdir -p "$R" "$V"; ln -s "$V" "$R/fs"
o="$(sc put "$R" k v)"
[ -z "$(ls -A "$V")" ] && printf '%s' "$o" | grep -q 'SCOPE_VIOLATION' && ok "S1 refused SCOPE_VIOLATION and the victim directory is EMPTY" || bad "S1 symlink escape" "out=$o victim=[$(ls -A "$V" | tr '\n' ' ')]"

echo "── S2 a symlink that stays inside ──"
R="$BASE/r2"; mkdir -p "$R/real"; ln -s "$R/real" "$R/fs"
o="$(sc put "$R" k v)"; g="$(sc get "$R" k)"
printf '%s' "$o" | grep -q '"ok":true' && printf '%s' "$g" | grep -q '"value":"v"' && ok "S2 an inside symlink still round-trips" || bad "S2 inside symlink" "put=$o get=$g"

echo "── S3 --db is a flag ──"
R="$BASE/r3"; mkdir -p "$R/fs"
sc put "$R" k2 v2 --db "$R/fs/other.db" >/dev/null
o="$(sc get "$R" k2 --db "$R/fs/other.db")"; case "$o" in *'"value":"v2"'*) ok "S3 get --db reads the named database" ;; *) bad "S3 get --db" "$o" ;; esac
o="$(sc get "$R" k2)"; case "$o" in *STATE_KEY_ABSENT*) ok "S3 the default database does not hold the --db key (the path was honoured, not ignored)" ;; *) bad "S3 default db" "$o" ;; esac
for case in "trailing --db|put $R k v --db" "--db then a flag|put $R k v --db --x" "--db twice|put $R k v --db $R/fs/a.db --db $R/fs/b.db"; do
  lab="${case%%|*}"; args="${case#*|}"; o="$(sc $args)"
  printf '%s' "$o" | grep -q BAD_ARGS && ok "S3 $lab -> BAD_ARGS" || bad "S3 $lab" "$o"
done

echo "── S4 outside the root, extra arguments ──"
o="$(sc put "$R" k v --db /etc/evil.db)"; printf '%s' "$o" | grep -q SCOPE_VIOLATION && [ ! -e /etc/evil.db ] && ok "S4 --db outside the instance root -> SCOPE_VIOLATION" || bad "S4 outside root" "$o"
o="$(sc put "$R" k v surprise)"; printf '%s' "$o" | grep -q BAD_ARGS && ok "S4 an extra positional -> BAD_ARGS" || bad "S4 extra arg" "$o"

echo "── S5 the plain round trip ──"
R="$BASE/r5"; mkdir -p "$R"
p="$(sc put "$R" a 1)"; g="$(sc get "$R" a)"; case "$p$g" in *'"ok":true'*'"value":"1"'*) ok "S5 put then get" ;; *) bad "S5 round trip" "put=$p get=$g" ;; esac
o="$(sc get "$R" zz)"; case "$o" in *STATE_KEY_ABSENT*) ok "S5 an absent key is STATE_KEY_ABSENT" ;; *) bad "S5 absent key" "$o" ;; esac

echo; printf ' STATE-CLI: PASS %d · FAIL %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

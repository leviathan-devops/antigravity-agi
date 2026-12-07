#!/usr/bin/env bash
# run.sh - the gate chain for computer-use v2. Every gate must exit 0; the first failure does
# NOT stop the chain (a wave reports all of its failures), but the chain's exit is non-zero if
# any gate failed.
#
#   run.sh            the fast gates + the behavioural gates (C3 proof, isolation)
#   run.sh --slow     also the behavioural MUTANTS: each of those gates must FAIL on a
#                     behavioural defect, or it is not a gate
#
# Exit: 0 every gate held, 1 at least one failed.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
declare -a NAMES RCS
# Every gate has its OWN deadline. A gate that hangs used to stall the whole chain until the
# caller's outer timeout killed it, and the log showed a bare rc=124 with no name and no cause.
# A gate that cannot finish is reported as INSTRUMENT_INVALID - a failure of the instrument,
# NOT a verdict on the code - and still fails the chain (a hung gate is never a pass).
GATE_DEADLINE_S="${CU_GATE_DEADLINE_S:-900}"
run() { local name="$1"; shift; local out rc
        out="$(timeout -k 15 "$GATE_DEADLINE_S" "$@" 2>&1)"; rc=$?
        if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
          out="$out"$'\n'"INSTRUMENT_INVALID: gate '$name' did not finish within ${GATE_DEADLINE_S}s (load $(cut -d' ' -f1-3 /proc/loadavg)) - a hung gate is not a verdict about the code"
          rc=3
        fi
        NAMES+=("$name"); RCS+=("$rc")
        printf '%-30s %s\n' "$name" "$([ $rc -eq 0 ] && echo PASS || echo "FAIL (rc=$rc)")"
        [ $rc -ne 0 ] && printf '%s\n' "$out" | tail -12 | sed 's/^/    | /'
        return 0; }

echo "══ computer-use v2 · the gate chain ══"
run "cmp-guard      (A9)"        bash "$HERE/cmp-guard.sh"
run "strings        (A1-A11)"    bash "$HERE/strings.sh"
run "mutate         (detectors)" bash "$HERE/mutate.sh"
run "state battery  (V6)"        bash -c "cd '$HERE/../scoped' && bun test workspace-scoping.test.ts"
run "mcp            (V9)"        bash "$HERE/mcp.sh"
run "forwarder      (ext)"       bash "$HERE/forwarder.sh"
run "state-cli      (scope)"     bash "$HERE/state-cli.sh"
run "helpers         (C + build)"  bash "$HERE/helpers.sh"
run "xtest input     (XTEST law)"  bash "$HERE/xtest-input.sh"
run "core attacks   (ship-gate classes)" bash "$HERE/core-attacks.sh"
run "spawn-lock     (ST-1)"      bash "$HERE/spawn-lock.sh"
run "c3-no-raise    (V3)"        bash "$HERE/c3-no-raise.sh"
run "isolation      (V4/V5)"     bash "$HERE/isolation.sh"
run "guest           (ST-4)"      bash "$HERE/guest.sh"
[ "${1:-}" = "--slow" ] && run "mutate --slow (gates bite)" bash "$HERE/mutate.sh" --slow
run "deploy verify  (seal/helpers/mcp/probe)" bash "$HERE/../deploy.sh" verify
run "leak-check     (nothing left)" bash "$HERE/leak-check.sh"   # the LAST gate: the chain must leave no display, compositor or browser behind

fail=0; for rc in "${RCS[@]}"; do [ "$rc" -ne 0 ] && fail=$((fail+1)); done
echo "══ ${#NAMES[@]} gates · $fail failed ══"
[ "$fail" -eq 0 ]

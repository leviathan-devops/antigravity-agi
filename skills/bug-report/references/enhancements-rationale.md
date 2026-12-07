# Seven Downstream-Proven Enhancements Over Ad-Hoc Bug Reports

Each enhancement encoded in `bug-report/SKILL.md` and enforced by `scripts/validate_bug_report.py` eliminates a real failure mode observed when handing forensic reports across sessions for implementation:

## 1. Live Schema, Hardware Cap & Disabled-Reason Verification (`§2`)
- **Failure prevented:** A report recommending `SELECT ... FROM active_pins WHERE status='open'` causes immediate runtime `OperationalError` when the real column filter is `resolved_by IS NULL AND superseded_by IS NULL`. Worse, recommending *"just re-enable `AGY_ENABLE_STAGE2_REVIEW=1`"* without quoting `stop_reviewer.py:767-769` blindly reintroduces 40–43s synchronous `agy -p` hook stalls.
- **Required artifact:** Exact `.schema` / `PRAGMA table_info` / live `/health` JSON / live comment explaining why any disabled gate was turned off.

## 2. `<10s` Deterministic Copy-Paste Reproducer (`§3`)
- **Failure prevented:** Receiving engineers write self-serving unit mocks that pass even while the real CLI/hook/DB entrypoint remains broken (e.g., unit tests creating a fake `goal_contracts(conv_id)` mock table that masked a dead production query against `session_ids_json`).
- **Required artifact:** One runnable command hitting the real entrypoint (in `/tmp` or read-only mode), verbatim observed failing stdout/exit code, exact expected passing output, and a positive-control verification.

## 3. Mandatory Anti-Overcorrection Negative Controls (`MUST STILL ALLOW`, `§6`)
- **Failure prevented:** Fixing a false negative by over-broadening a lock (e.g., `CTX-01`/`CTX-05` locking out all `~/.gemini/config/plugins/*` edits during a 5-plugin white-screen outage, or old unresolved `P:boundary` pins from 1,500 steps earlier blocking legitimate Phase-2 work after the operator said *"go ahead now"*).
- **Required artifact:** Explicit table of normal dev, plugin/config edit, operator-override superseding turn, and honest `NOT RUN` cases that MUST return `allow` after the fix.

## 4. Cross-Layer Silent-Swallow & Ownership Sweep (`§5`)
- **Failure prevented:** Patching a bug in file A while the identical broken query or `except Exception: return False` / `|| true` swallow remains silently dead in sibling file B (e.g., `goal_closure.sqlite` broken `conv_id` query living in both `verify_gate.py:1934` and `epochseal_continuity_core.py:816`), or proposing an illegal cross-plugin Python import violating Lock-1 AST isolation.
- **Required artifact:** Sibling grep/ripwire sweep + explicit ownership & Lock-1 boundary check.

## 5. Three-Tier Sizing (`Tier 1 | Tier 2 | Tier 3`)
- **Failure prevented:** Turning a simple 1-file bug into a 600-line theatrical essay, OR turning a catastrophic P0 enforcement collapse into a 10-line superficial checklist.
- **Required artifact:** Explicit `Tier` declaration in the header checked mechanically by `validate_bug_report.py --tier <1|2|3>`.

## 6. Repo-vs-Live-Host Parity & Dirty-Tree Lock (`Header`)
- **Failure prevented:** Debugging a phantom state where live host `~/.gemini/config/plugins/` ran 4 dirty uncommitted files that didn't match git `HEAD`.
- **Required artifact:** Exact `git rev-parse --short HEAD`, dirty file count, and `LIVE_PARITY: MATCH | DRIFTED` status.

## 7. Deterministic Mechanical Gate (`scripts/validate_bug_report.py`)
- **Failure prevented:** Sloppy handoff reports shipping with blame language, missing `file:line` links, phantom file paths, missing negative controls, missing reproducers, or overflowed `>76`-col ASCII boxes.
- **Required artifact:** Recorded `BUG_REPORT_PASS` (exit 0) from `validate_bug_report.py`.

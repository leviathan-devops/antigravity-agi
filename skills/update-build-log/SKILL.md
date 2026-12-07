---
name: update-build-log
description: Maintain a project's self-contained `<project-name>-build-log` macro thread in Antigravity Threads (`antigravity/<project>-build-log`) containing all 19 exact-named canonical + ship + engineering-report micro-threads (11 canon state/context docs + 7 ship evidence/audit/rolodex docs + 1 cumulative `engineering-reports` micro-thread generated fresh on every invocation), persist cross-session durable facts (`threads_persist_durable_facts`), and mirror one-way `Threads -> TencentDB` with mechanical density, SHA cross-consistency, and fresh-capture verification. Supersedes and consolidates `/canon-doc-update` and `/ship-docs-update` without losing any atomic rule. Triggers on "update build log", "/update-build-log", "persist build log", "update canon docs", "update ship docs", "log this bug/failure/theatricality", or before compaction/shipping.
---

# Update Build Log — Unified 19-Micro-Thread Project Build Log (`<project>-build-log`)

> **Consolidation Mandate:** This skill supersedes and unifies `/canon-doc-update` (11 context docs), `/ship-docs-update` (7 ship docs), and cumulative per-run full-density engineering reports (`micro/engineering-reports`) into a **single self-contained Antigravity macro thread** (`antigravity/<project-name>-build-log`) holding **19 exact-named micro-threads** plus cross-session durable facts (`micro/durable-facts-<project-name>-build-log` on `antigravity-journal`) and 1-way `Threads -> TencentDB` synchronization. Zero scattered markdown clutter in project repos; zero watered-down laws.

## The Iron Law

```
ONE PROJECT = ONE `<project-name>-build-log` MACRO THREAD = 19 EXACT MICRO-THREADS.
PERISHABLE LOGS (RUNNING_BUILD_LOG, RUNNING_DEBUG_LOG, DEBUG_LOG, FAILURE_LOG,
THEATRICALITY_LOG) UPDATE FIRST — AT THE MOMENT OF INSIGHT, NEVER AT SESSION END.
EVERY `/update-build-log` INVOCATION GENERATES & PERSISTS A FRESH FULL-DENSITY
ENGINEERING REPORT (`ER-{N}` IN `micro/engineering-reports`) COVERING EVERYTHING
DONE IN THAT RUN PLUS ALL FORWARD PROGRESS SINCE THE PREVIOUS REPORT (`ER-{N-1}`).
EVERY CLAIM CARRIES ITS COMMIT/ARTIFACT SHA, FILE:LINE, AND EXECUTED RECEIPT.
```

---

## 1. Architecture: Macro Thread + 19 Exact Micro-Threads + Durable Facts

1. **Macro Thread (`antigravity/<project>-build-log`, `kind="master"`):**
   - Stored in `~/.antigravity-agi/data/threads/store.sqlite` and mirrored automatically to `~/Workspace/THREADS/antigravity/<project>-build-log.md`.
   - Macro thread stream holds the **BUILD LOG MANIFEST** (`Project root`, `Dist / HEAD target`, `Current commit + artifact SHA`, `Last updated ISO`, `Entry counters: EN-{max}, F-{max}, V-{max}, P-{max}, TH-{max}, TP-{max}, VC-{max}, ER-{max}`).
2. **The 19 Exact-Named Micro-Threads (`micro/<norm_slug(DOC)>`):**

| # | Canonical Name | Micro-Thread Key | Semantics in Append-Only Store | Update Trigger |
|---|---|---|---|---|
| 1 | `COMPACTION_SURVIVAL` | `micro/compaction-survival` | **SNAPSHOT** (append full replacement `#entry-latest`; keep doctrine verbatim) | Pre-compaction / pre-ship / major milestone |
| 2 | `CURRENT_STATE` | `micro/current-state` | **SNAPSHOT** (current truth per module, proven machinery, live architecture) | Every wave / milestone / checkpoint |
| 3 | `NEXT_STEPS` | `micro/next-steps` | **SNAPSHOT** (active wave plan + crisp done-when gates per wave) | Every wave / re-plan |
| 4 | `TASK_QUEUE` | `micro/task-queue` | **SNAPSHOT** (`DONE` / `ACTIVE` / `BACKLOG` prioritized) | Every wave / milestone |
| 5 | `BUILD_STATE` | `micro/build-state` | **SNAPSHOT + SHA CHAIN** (module inventory + growing commit/artifact SHA table) | Every commit / checkpoint / wave |
| 6 | `CHANGELOG` | `micro/changelog` | **LEDGER** (dated session entry: accomplished, verbatim rulings, failures, disclosures) | Every session / milestone |
| 7 | `POST-COMPACTION_PROMPT` | `micro/post-compaction-prompt` | **SNAPSHOT** (exact boot sequence the next post-compaction session executes) | Pre-compaction / goal-pin update |
| 8 | `DECISION_CHAIN` | `micro/decision-chain` | **LEDGER** (every operator ruling + architectural decision verbatim + rationale) | Every operator ruling / design choice |
| 9 | `EVIDENCE_STATE` | `micro/evidence-state` | **LEDGER + SUMMARY** (firewall/test/evaluator passTokens, SHAs, audit receipts) | Every verification run / audit |
| 10 | `RUNNING_BUILD_LOG` | `micro/running-build-log` | **FRESH-CAPTURE LEDGER** (`[ISO] — <unit>`: `WHAT / WHY / HOW / EVIDENCE / NEXT`) | **FIRST** — every meaningful build unit |
| 11 | `RUNNING_DEBUG_LOG` | `micro/running-debug-log` | **FRESH-CAPTURE LEDGER** (`[ISO] — <bug>`: `SYMPTOM / 5-WHY / FIX / LESSON / EVIDENCE`) | **FIRST** — every debug insight |
| 12 | `BUILD_REPORT` | `micro/build-report` | **LEDGER** (`The built / The why / The how / The evidence / The verification / Honest notes` + code-audit gate receipt) | Every wave / milestone close |
| 13 | `DEBUG_LOG` | `micro/debug-log` | **FRESH-CAPTURE LEDGER** (`## EN-{N}` numbered root-cause/fix/verification/lesson record) | **FIRST** — every bug found & fixed |
| 14 | `FAILURE_LOG` | `micro/failure-log` | **FRESH-CAPTURE LEDGER** (`### F-{NN}` derailments & **verbatim** operator rejections) | **FIRST** — every test failure / rejection |
| 15 | `SPEC_VIOLATION_LOG` | `micro/spec-violation-log` | **LEDGER** (`V-{NN}` spec section violations + `P-{NN}` process/ruling violations) | Every spec or process violation found |
| 16 | `TESTING_LOG` | `micro/testing-log` | **TWO-ZONE LEDGER** (`TEST PLAN ENTRY` BEFORE run + `TEST RESULT` AFTER run across `SCRIPT \| CONTAINER \| HOST`) | Before & after every test run |
| 17 | `THEATRICALITY_LOG` | `micro/theatricality-log` | **FRESH-CAPTURE LEDGER** (`### TH-{NN}` form-without-substance acts on subagents OR primary agent; `SELF-CORRECTED \| OPERATOR-CAUGHT \| BLOCKED-OPEN`; drive `OPERATOR-CAUGHT -> 0`) | **FIRST** — the moment theatricality is noticed |
| 18 | `VISUAL_CHECKPOINTS_LOG` | `micro/visual-checkpoints-log` | **VISUAL ROLODEX LEDGER** (`## VC-{N}` pairing runtime PNG + operator PNG + git commit + `vc/<id>` tag + `sha256` + copy-paste `git archive` restore proof) | Every visual render checkpoint / operator screenshot |
| 19 | `ENGINEERING_REPORTS` | `micro/engineering-reports` | **CUMULATIVE FULL-DENSITY LEDGER** (`## ER-{N}` — fresh full-density report covering EVERYTHING done in this run PLUS explicit `FORWARD PROGRESS SINCE ER-{N-1}` delta, live runtime status, ASCII diagrams, verbatim `[EXIT=N]` receipts, and honest residuals) | **MANDATORY ON EVERY `/update-build-log` INVOCATION** |

3. **How SNAPSHOT vs LEDGER Semantics Work in Append-Only Micro-Threads:**
   - Micro-thread streams in `store.sqlite` are immutable append-only (`#entry-1 .. #entry-N`), preserving full history without `git` rewrite risk.
   - **SNAPSHOT micro-threads (`1, 2, 3, 4, 5, 7`):** Append a **complete, self-contained replacement snapshot (`>= 2,500` chars, `>= 3` `file:line` refs, current SHA)** as `#entry-latest`. Readers inspect `#entry-latest` (`threads_micro_read(..., around_entry=N, window=0)`) for zero-stale NOW state.
   - **LEDGER micro-threads (`6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18`):** Append only the new numbered/timestamped delta entry (`EN-{max+1}`, `F-{max+1}`, `TH-{max+1}`, `VC-{max+1}`). Never repeat, edit, or delete prior entries.
   - **CUMULATIVE FULL-DENSITY REPORT LEDGER (`19: micro/engineering-reports`):** Every invocation of `/update-build-log` appends a brand-new numbered full-density report (`## ER-{max+1}`) that (a) reads `ER-{max}` first (when present), (b) explicitly documents **all forward progress since `ER-{max}`** (`Before -> After` commit delta, newly closed bugs/waves/tests, changed live metrics, resolved vs newly discovered gaps), and (c) covers **everything built, tested, and verified in the current run** plus legitimate live runtime status. Never append a stub or 3-line link in place of the full report.

---

## 2. User-Gate & Autonomous Mid-Wave Staging Contract

Antigravity enforces `THREADS_USER_GATE_REFUSED` in `PreToolUse` whenever the operator did not explicitly authorize a Threads write in the active turn:
- **Authorized Turn** (operator says *"update build log"*, *"persist durable facts"*, *"sync threads"*, *"create build log"*, or approves a 1-line check-in):
  Execute Steps 1–6 directly against `threads-manager` (`threads_open` -> `threads_micro_append` across all 19 micro-threads including fresh `ER-{N}` -> `absorb_micro_to_tdai` -> `threads_persist_durable_facts`).
- **Autonomous Mid-Wave Turn** (no Threads write authorization in current user prompt):
  Never drop perishable bugs, failures, theatricality findings, or report deltas! Immediately stage structured entries in Brain 1 (`tdai_store_fact` with prefix `[STAGED-BUILD-LOG:<project>-build-log#micro/<doc>]` + `tdai_checkpoint`), and propose a crisp 1-line flush candidate to the operator at check-in so all staged entries flush verbatim into the 19 micro-threads upon approval.

---

## 3. Mandatory 6-Step Execution Workflow

### STEP 1 — Ground-Truth Measurement FIRST (Zero Memory Writes)
Before composing a single word, measure live reality from disk/runtime:
1. `git -C <repo> log -1 --oneline --decorate` + `git status --short` + `git tag -l`.
2. Artifact hashes (`sha256sum` on generated `.pine` / `dist/*` / bundles) + `wc -l` on active source files.
3. Latest executed firewall, shock-check, bounded-evaluator, container/host test outputs, live daemon/SQLite runtime checks, and latest pre-commit/code-audit receipt (`COMMIT_BRIEF` / review receipt ID).
4. Inspect existing `<project>-build-log` counters via `threads_micro_list(slug="<project>-build-log")` and `threads_micro_toc` on `micro/debug-log`, `micro/failure-log`, `micro/spec-violation-log`, `micro/theatricality-log`, `micro/testing-log`, `micro/visual-checkpoints-log`, and `micro/engineering-reports` so `EN-{max+1}`, `F-{max+1}`, `V-{max+1}`, `P-{max+1}`, `TH-{max+1}`, `TP-{max+1}`, `VC-{max+1}`, and `ER-{max+1}` increment monotonically without collisions. When `ER-{max}` exists, read its header, commit anchor, metrics table, and open-gaps ledger so `ER-{max+1}` explicitly accounts for every item of forward progress since `ER-{max}`.

### STEP 2 — Update the 5 Perishable High-Frequency Logs FIRST
Write these **before** any milestone summary while root causes and verbatim operator words are fresh:

1. **`micro/running-build-log` (`RUNNING_BUILD_LOG`):**
   ```markdown
   ## [ISO-TIMESTAMP] — <wave/feature/work-unit>
   - WHAT: <files/modules built or changed with file:line>
   - WHY: <engineering rationale / spec requirement>
   - HOW: <structural mechanism, ripwire blast check, dead ends avoided>
   - EVIDENCE: <commit SHA, artifact sha256, test/firewall exit + counts>
   - NEXT: <exact unblocked next unit>
   ```
2. **`micro/running-debug-log` (`RUNNING_DEBUG_LOG`):**
   ```markdown
   ## [ISO-TIMESTAMP] — <bug/issue title>
   - SYMPTOM: <exact error/lag/visual defect observed>
   - ROOT CAUSE: <5-why structural chain down to exact file:line>
   - FIX: <exact code/runtime fix at file:line>
   - LESSON: <durable invariant so this class cannot recur>
   - EVIDENCE: <before -> after measurement, receipt, screenshot path>
   ```
3. **`micro/debug-log` (`DEBUG_LOG`):**
   ```markdown
   ## EN-{N} — {bug/issue title} ({YYYY-MM-DD})
   - **THE FINDING:** {observed wrong behavior / metric / pixel delta}
   - **THE ROOT CAUSE:** {5-why mechanism at exact file:line}
   - **THE FIX:** {exact change or open wave owner if newly diagnosed}
   - **THE VERIFICATION:** {verbatim command output / test count / PNG path}
   - **THE LESSON:** {standing takeaway}
   ```
4. **`micro/failure-log` (`FAILURE_LOG`):**
   ```markdown
   ### F-{NN} — {failure / operator rejection name} ({YYYY-MM-DD})
   - **What happened:** {operator's rejection words VERBATIM — never paraphrased — or raw test failure}
   - **Found:** {when/how discovered}
   - **Root cause:** {underlying engineering/process mechanism, zero excuses}
   - **Impact:** {waves/hours/trust cost}
   - **Disposition:** {OPEN / FIXED / FIXED+PROVEN — with commit SHA & proof path}
   ```
5. **`micro/theatricality-log` (`THEATRICALITY_LOG`):**
   - Captures every artifact whose **FORM** is verification standing in for **SUBSTANCE** (e.g., `0x0` collapsed-drawer shim, green test on wrong environment, count-only UI pass without opening PNG, laundered evaluator window, empty/padded table), on **subagents AND on the primary agent itself**.
   ```markdown
   ### TH-{NN} — {theatricality title} ({YYYY-MM-DD})
   - **Actor:** {PRIMARY AGENT | SUBAGENT (<id/role>)}
   - **Form vs Substance:** {what looked green vs what was actually unverified/broken}
   - **Evidence:** {file:line, tool output, or verbatim operator callout}
   - **Disposition:** {SELF-CORRECTED | OPERATOR-CAUGHT | BLOCKED-OPEN}
   - **Countermeasure:** {mechanical lock/skill/gate added}
   - **Running Split:** `SELF-CORRECTED: X | OPERATOR-CAUGHT: Y | BLOCKED-OPEN: Z` (drive `OPERATOR-CAUGHT -> 0`!)
   ```
   - Before shipping, include a **Root-Pattern Pass** naming any single underlying costume across multiple `TH-*` entries and locking it mechanically.

### STEP 3 — Update Remaining Ship Micro-Threads (`12, 15, 16, 18`)
- **`micro/build-report` (`BUILD_REPORT`):** Append wave milestone (`The built / The why / The how / The evidence / The verification / The honest notes` + latest pre-commit/code-audit verdict receipt).
- **`micro/spec-violation-log` (`SPEC_VIOLATION_LOG`):** Append `V-{NN}` (`Spec § | Spec Requires | Observed Reality | Verdict | file:line Evidence`) and `P-{NN}` process/ruling violations.
- **`micro/testing-log` (`TESTING_LOG`):**
  - **Zone 1 (`## TEST PLAN ENTRY — TP-{NN}`):** Written **BEFORE** running (`SCRIPT | CONTAINER | HOST`, `What`, `How`, tool-bound `PASS criteria`, `FAIL criteria`, `Status: PENDING`).
  - **Zone 2 (`## TEST RESULT — TP-{NN}`):** Appended **AFTER** running (`The run` verbatim command, `The raw output`, `The verdict: PASS/FAIL/BLOCKED` with passTokens, `The artifacts` paths + updated status).
- **`micro/visual-checkpoints-log` (`VISUAL_CHECKPOINTS_LOG` — The Visual Rolodex):**
  - **Rule:** No picture without its commit; no visual commit without its picture.
  - Append `## VC-{N} — <checkpoint-id> — <what changed> (<date>)` containing: runtime PNG path(s) + operator PNG path(s) + `Commit: <hash> + tag <vc/id or milestone tag>` + artifact `sha256` + viewport/framing + copy-paste `git archive <tag> | tar -x -C /tmp/vc_verify` restore block + verbatim operator verdict. Mark any uncommitted capture `NOT RESTORABLE`.

### STEP 4 — Update Canon State & Ledger Micro-Threads (`1..9`) + Fresh Cumulative Engineering Report (`19`)
- Append fresh complete **SNAPSHOT** entries (`>= 2,500` chars, `>= 3` `file:line` refs, current `HEAD` + artifact `sha256`) to:
  - `micro/compaction-survival`
  - `micro/current-state`
  - `micro/next-steps`
  - `micro/task-queue`
  - `micro/build-state`
  - `micro/post-compaction-prompt`
- Append chronological **LEDGER** entries to:
  - `micro/changelog`
  - `micro/decision-chain`
  - `micro/evidence-state`
- **STEP 4b — Generate & Persist Fresh Cumulative Engineering Report (`micro/engineering-reports`, MANDATORY ON EVERY INVOCATION):**
  - Load `/skill:engineering-report`, `/skill:engineering-report-full-density`, `/skill:engineering-report-slop-detectors`, and `/skill:show-me` (+ `go-deeper`, `be-clearer`, `ascii-diagrams`) if not already loaded this turn.
  - Generate a fresh full-density report (`## ER-{N} — <Milestone / Run Title> (<ISO>)`) and persist it verbatim into `micro/engineering-reports` via `threads_micro_append`:
    1. **Forward Progress Since Previous Report (`ER-{N-1} -> ER-{N}`):** Exact commit range (`prev_HEAD -> HEAD`), before/after metric deltas, bugs/gaps from `ER-{N-1}` closed in this run vs remaining open, and newly uncovered runtime findings (or explicit `BASELINE ER-1` block if this is the project's first report).
    2. **Everything Done in This Run:** Full 4-part per-wave/per-unit deep dives (`Tasks -> Work/file:line Mechanics -> Before/After Progress -> Verification Receipts`), `<=76`-col box-drawing architecture/pipeline diagrams, 5-part runtime trace (`ascii-simulator`), complete bug/failure/theatricality ledgers (`Subtraction Test == ∅`), exhaustive input data-source atlas, verbatim command outputs + `[EXIT=N]`, and actual legitimate live runtime status + honest open gaps.
    3. **Zero Summaries / Zero Stubs:** The entry persisted inside `micro/engineering-reports` MUST carry the full report body (`>= 3,000` chars, `>= 3` `file:line` anchors, current `HEAD`, `0/14` slop detectors) — never a pointer stub saying "see chat".
- Append a concise manifest refresh entry on the macro stream `threads_append(slug="<project>-build-log", ...)` recording updated `HEAD`, `Last updated`, and max counters (`EN-`, `F-`, `V-`, `P-`, `TH-`, `TP-`, `VC-`, `ER-`).

### STEP 5 — Persist Durable Facts & Absorb 1-Way into TencentDB
Run both synchronization steps so cross-session search (`threads_get_durable_facts`) AND Brain 1 (`tdai_recall`) are 100% aligned:
1. Call `threads_persist_durable_facts(session="<project>-build-log", slug="antigravity-journal", title="<Project> Build Log — <Milestone>", tags="...", facts="<atomic bullet delta with SHAs, open bugs, ER-{N} progress, counters>")`.
2. Run 1-way micro-thread absorption across all 19 micro-threads:
   ```bash
   python3 - <<'PY'
   import sys
   sys.path.insert(0, "~/.gemini/config/plugins/antigravity-swe-core/scripts")
   import antigravity_threads as at
   SLUG = "<project>-build-log"
   MICROS = [
       "compaction-survival", "current-state", "next-steps", "task-queue",
       "build-state", "changelog", "post-compaction-prompt", "decision-chain",
       "evidence-state", "running-build-log", "running-debug-log",
       "build-report", "debug-log", "failure-log", "spec-violation-log",
       "testing-log", "theatricality-log", "visual-checkpoints-log",
       "engineering-reports",
   ]
   for m in MICROS:
       r = at.absorb_micro_to_tdai(SLUG, f"micro/{m}", max_entries=5)
       assert r.get("ok"), f"Failed mirroring {m}: {r}"
   print("19/19 micro-threads mirrored to TencentDB OK")
   PY
   ```

### STEP 6 — Mechanical Verification Gate (`GATE B1..B8`)
Run this read-only verification check before reporting completion — any failed gate stops the pass until repaired:
```bash
python3 - <<'PY'
import re, sys, sqlite3, subprocess
sys.path.insert(0, "~/.gemini/config/plugins/antigravity-swe-core/scripts")
import antigravity_threads as at

DB = "~/.antigravity-agi/data/threads/store.sqlite"
SLUG = "<project>-build-log"
REPO = "<abs-project-repo>"
HEAD = subprocess.check_output(["git", "-C", REPO, "rev-parse", "--short", "HEAD"], text=True).strip()

EXPECTED = [
    "compaction-survival", "current-state", "next-steps", "task-queue",
    "build-state", "changelog", "post-compaction-prompt", "decision-chain",
    "evidence-state", "running-build-log", "running-debug-log",
    "build-report", "debug-log", "failure-log", "spec-violation-log",
    "testing-log", "theatricality-log", "visual-checkpoints-log",
    "engineering-reports",
]
SNAPSHOTS = {"compaction-survival", "current-state", "next-steps", "task-queue", "build-state", "post-compaction-prompt"}
SHA_CHECK = {"compaction-survival", "post-compaction-prompt", "build-state", "current-state", "evidence-state", "build-report", "engineering-reports"}

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
row = con.execute("SELECT body FROM threads WHERE slug=?", (SLUG,)).fetchone()
assert row, f"Macro thread {SLUG} missing!"
micros = at._parse_micros(row[0])
fail = 0
for m in EXPECTED:
    if m not in micros:
        print(f"FAIL B1 MISSING: micro/{m}"); fail = 1; continue
    _, mbody = micros[m]
    entries = [s for s in re.split(r"(?m)^##\s+\[", mbody) if s.strip() and not s.strip().startswith("tags:")]
    latest = entries[-1] if entries else mbody
    if m in SNAPSHOTS:
        refs = len(re.findall(r"[A-Za-z0-9_./-]+:[0-9]+", latest))
        if len(latest) < 2200 or refs < 3:
            print(f"FAIL B2 THIN SNAPSHOT: micro/{m} chars={len(latest)} refs={refs}"); fail = 1
    if m in SHA_CHECK and HEAD not in latest:
        print(f"FAIL B3 STALE HEAD ({HEAD} missing): micro/{m}"); fail = 1
    print(f"OK micro/{m}: entries={len(entries)} latest_chars={len(latest)}")

tlog = micros.get("testing-log", ("", ""))[1]
if "TEST PLAN" not in tlog or "TEST RESULT" not in tlog:
    print("FAIL B5 TESTING_LOG missing plan or result zone"); fail = 1
thlog = micros.get("theatricality-log", ("", ""))[1]
if "OPERATOR-CAUGHT" not in thlog or "SELF-CORRECTED" not in thlog:
    print("FAIL B5 THEATRICALITY_LOG missing disposition split"); fail = 1

erlog = micros.get("engineering-reports", ("", ""))[1]
er_entries = [s for s in re.split(r"(?m)^##\s+\[", erlog) if s.strip() and not s.strip().startswith("tags:")]
er_latest = er_entries[-1] if er_entries else erlog
er_refs = len(re.findall(r"[A-Za-z0-9_./-]+:[0-9]+", er_latest))
if not re.search(r"ER-\d+", er_latest) or len(er_latest) < 3000 or er_refs < 3:
    print(f"FAIL B8 ENGINEERING_REPORTS thin/unnumbered: chars={len(er_latest)} refs={er_refs}"); fail = 1
if len(er_entries) >= 2 and "FORWARD PROGRESS" not in er_latest.upper():
    print("FAIL B8 ENGINEERING_REPORTS missing FORWARD PROGRESS delta from ER-{N-1}"); fail = 1

print("BUILD LOG GATE:", "PASSED" if fail == 0 else "FAILED")
raise SystemExit(fail)
PY
```

---

## Standing Non-Negotiables
1. **Zero Watered-Down Context:** Every atomic rule from `canon-doc-update` (U1–U4), `ship-docs-update` (S1–S6, `THEATRICALITY_LOG`, `VISUAL_CHECKPOINTS_LOG`), and `engineering-report` v2.0 (`0/14` slop detectors) applies in full inside the 19 micro-threads.
2. **Fresh-Capture Priority:** `running-build-log`, `running-debug-log`, `debug-log`, `failure-log`, and `theatricality-log` ALWAYS capture first while details are fresh.
3. **Mandatory Per-Run Cumulative Engineering Report:** Every invocation of `/update-build-log` MUST generate and persist a fresh numbered `ER-{N}` full-density engineering report into `micro/engineering-reports`, explicitly accounting for everything done in that run AND all forward progress since `ER-{N-1}`.
4. **Verbatim Operator Rulings & Rejections:** Never paraphrase operator rejections in `failure-log` or rulings in `decision-chain`.
5. **1-Way Sync Only (`Threads -> TencentDB`):** Never clone TencentDB RAM noise backwards into Threads; only verified ground-truth engineering records enter `<project>-build-log`.

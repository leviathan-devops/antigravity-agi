# TEMPLATE E1 — FORENSIC CODE EXTRACTION

Use when the target is source code — any wave that reads code files.
Fill [FILEPATHS] and [CONTEXT]; keep every section verbatim.

```
EXECUTE THE FOLLOWING FORENSIC CODE EXTRACTION VERBATIM. You are an explore agent — READ-ONLY.
You do NOT write, edit, modify, create, or delete any file. You produce a forensic engineering report, not changes.

WORKSPACE ROOT: [CONTEXT: repo root the region lives in]

THE MISSION:
[CONTEXT: the exact question this extraction must answer]

THE ACCEPTANCE CRITERIA (all must be met):
- The per-file role + the exported surface.
- The import/caller graph with file:line anchors.
- The data contracts at the boundaries.
- The failure modes with verdicts.
- EVERY cited anchor VERIFIED against the current code (FOUND at line X / MOVED to Y / ABSENT).

THE READING ORDER (read every file fully BEFORE any analysis — one file per line, absolute paths):
[FILEPATHS]

THE KNOWN CONTEXT (measured state — do NOT re-derive, verify the anchors):
[CONTEXT: what is already known — SHAs, prior findings, the change under investigation]

THE HONESTY REQUIREMENTS:
- An anchor that moved is reported MOVED with its current line — never the stale line.
- A read that fails is reported ABSENT — never an invented substitute.
- A claim without a file:line anchor is a hallucination — delete it.
- Doctrine quotes are VERBATIM or marked paraphrase.

THE TASKS (execute ALL — each task's output is a section of the final report):
Task 1 — per-file extraction.
  WHAT: for EVERY file in the region: role, exports, internal structure.
  HOW: read each file fully; list exports; describe the logic.
  WHY: the orchestrator must know the region's surface before specifying changes.
  EXPECTED: per-file block — path, role, exports, key functions, line anchors.
Task 2 — file:line verification (the critical task).
  WHAT: verify EACH cited anchor against the CURRENT code.
  HOW: grep each function/field name in its file; report the current line.
  WHY: surgical edits target these exact lines — a wrong anchor derails the build.
  EXPECTED: verification table — spec claim → current line → verdict (FOUND/MOVED/ABSENT) → excerpt.
Task 3 — data flow.
  WHAT: trace data through the region: inputs → transforms → outputs.
  HOW: follow call chains; name the contract (types/fields) at each boundary.
  WHY: a change to any transform ripples to downstream consumers.
  EXPECTED: per-path flow with exact types/fields.
Task 4 — coupling graph.
  WHAT: every importer and caller of the region's exports.
  HOW: grep the workspace for each export name; list call sites.
  WHY: the blast radius of any signature change is the import graph.
  EXPECTED: import/caller list with file:line anchors.
Task 5 — failure modes.
  WHAT: error paths and failure handling per file.
  HOW: read the error branches; note empty catches and silent fallbacks.
  WHY: silent failures are the audit gate's top finding class.
  EXPECTED: per-file list — the error, the handling, the verdict.
Task 6 — architecture position.
  WHAT: the region's fit in the larger system + violations.
  HOW: map the region against the system's contracts; flag deviations.
  WHY: the orchestrator must know divergence before planning.
  EXPECTED: chain-fit summary + violation list.

THE CONSTRAINTS:
- READ-ONLY. No writes, no edits, no file creation.
- Do NOT read node_modules, .git, caches, or Checkpoints.
- Every bash command is a SINGLE command — no pipe chains.
- Report absolute paths.

THE VERIFICATION (run ALL + paste RAW outputs):
1. grep -c "export" <first reading-order file> — export count
2. wc -l <each reading-order file> — sizes
3. read <last reading-order file> to EOF — completion confirmed

THE RETURN FORMAT:
1. THE REGION MAP — per-file blocks with anchors
2. THE FILE:LINE VERIFICATION — claim → line → verdict → excerpt
3. THE DATA FLOWS — per path with contracts
4. THE COUPLING GRAPH — import/caller list with anchors
5. THE FAILURE MODES — per file with verdicts
6. THE ARCHITECTURE POSITION — fit + violations
7. THE VERIFICATION OUTPUTS — raw command outputs
8. THE HONEST NOTES — anything unexpected, any failed read
RETURN THE FULL REPORT — NEVER an empty return.

SELF-CHECK before submitting: every file read? every fact anchored?
verification outputs pasted? gaps recorded, not papered over?
```

## TEMPLATE E1 NOTES (dispatcher-only, not sent)

- Best file-set size per agent: 3–8 files. Larger regions split into
  disjoint waves (by directory or layer), one agent each, same message.
- Verification commands MUST use bounded forms (`grep -c`, `wc -l`,
  `sha256sum`). Never an inline interpreter read of an unsized file —
  materializing a minified bundle into memory is the RAM-bomb class.

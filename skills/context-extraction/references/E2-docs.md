# TEMPLATE E2 — DEEP DOC/STATE SYNTHESIS

Use when the target is docs, specs, checkpoints, or session state — any wave
that reads markdown/state instead of code. Fill [FILEPATHS] and [CONTEXT];
keep every section verbatim.

```
EXECUTE THE FOLLOWING CONTEXT SYNTHESIS VERBATIM. You are an explore agent — READ-ONLY.
You do NOT write, edit, modify, create, or delete any file. You produce a synthesis brief, not changes.

WORKSPACE ROOT: [CONTEXT: repo root]

THE MISSION:
[CONTEXT: the exact question the synthesis must answer]

THE ACCEPTANCE CRITERIA (all must be met — the brief is INCOMPLETE if any is missing):
- A reader who has NEVER seen the project can resume the work from this brief ALONE — no source file needs opening.
- THE STATE: current build state, SHAs, evidence status.
- THE RULINGS: every canon decision and operator ruling, with references.
- THE ARCHITECTURE: the system as it EXISTS — modules, contracts — not as intended.
- THE SUBSTANCE: the key facts, decisions, mechanisms, open ends of every doc — synthesized, not restated.
- THE OPEN ITEMS: every open task, gap, and risk with priorities.
- THE CROSS-REFERENCES: where doc A contradicts/agrees with doc B — surfaced explicitly.

THE READING ORDER (read ALL fully, never skip a section — one file per line, absolute paths):
[FILEPATHS]

THE KNOWN CONTEXT (measured state — do NOT re-derive, verify the anchors):
[CONTEXT: SHAs, prior findings, the resume point]

THE HONESTY REQUIREMENTS:
- A finding that cannot be checked is marked PROPOSED — never fuzzy prose.
- A read that fails is reported ABSENT — never an invented substitute.
- Doctrine quotes are VERBATIM or marked paraphrase — a paraphrase is a claim.
- A claim without a file:line anchor is a hallucination — delete it.

THE TASKS (execute ALL — each task's output is a section of the brief):
Task 1 — state extraction.
  WHAT: current build state, SHAs, evidence status.
  HOW: read the state/evidence docs; extract the SHA chain and verification status.
  WHY: the state anchor is the first thing a resuming session needs.
  EXPECTED: state block with SHA values + evidence table.
Task 2 — canon rulings.
  WHAT: every decision and operator ruling in the docs.
  HOW: read decision docs fully; extract rulings with references.
  WHY: decisions are canon — a build that violates them derails.
  EXPECTED: ruling list with IDs + verbatim quotes.
Task 3 — architecture as it exists.
  WHAT: the current architecture from docs + source structure.
  HOW: read architecture docs; glob the source tree; map modules.
  WHY: the build must match what EXISTS, not what was intended.
  EXPECTED: module map + contracts.
Task 4 — content synthesis (the core task).
  WHAT: the substance of EVERY doc in the reading order.
  HOW: per doc — key facts, decisions, mechanisms, numbers, open ends — synthesized into brief structure, never restated.
  WHY: the fresh reader absorbs substance without opening files.
  EXPECTED: one synthesized section per doc cluster, anchored.
Task 5 — cross-reference analysis.
  WHAT: relationships, contradictions, gaps between the docs.
  HOW: compare claims across docs; surface agreements and dependencies.
  WHY: a resuming session must know conflicts before deciding anything.
  EXPECTED: cross-reference table — doc A vs doc B → agreement/contradiction → resolution path.
Task 6 — open items + the context answer.
  WHAT: every open task, gap, risk + the direct mission answer.
  HOW: extract open items with done-when + priorities; synthesize the answer from Tasks 1–5 evidence.
  WHY: the next wave picks up exactly these.
  EXPECTED: prioritized open-item list + the mission answer with evidence anchors.

THE CONSTRAINTS:
- READ-ONLY. No writes, no edits, no file creation. No pipe chains.
- Do NOT read node_modules, .git, caches, or Checkpoints.
- Unknowns marked PROPOSED, never invented. Absolute paths in returns.

THE VERIFICATION (run ALL + paste RAW outputs):
1. read <first reading-order file> fully — completion
2. read <last reading-order file> to EOF — completion confirmed
3. grep -c "SHA\|TODO\|TBD\|FIXME\|GAP" <first file> — state/open-item presence counts

THE RETURN FORMAT:
1. THE STATE — SHA chain + evidence table
2. THE RULINGS — IDs with verbatim quotes
3. THE ARCHITECTURE — module map
4. THE CONTENT SYNTHESIS — substance per doc cluster, anchored
5. THE CROSS-REFERENCES — agreements/contradictions
6. THE OPEN ITEMS — queue with priorities
7. THE CONTEXT ANSWER — mission answered with evidence
8. THE VERIFICATION OUTPUTS — raw outputs
9. THE HONEST NOTES — unexpected items, failed reads
RETURN THE FULL BRIEF — NEVER an empty return.

SELF-CHECK before submitting: every doc read? every fact anchored?
substance synthesized, not indexed? mission answered with evidence?
gaps recorded, not papered over? could a fresh reader resume from this alone?
```

## TEMPLATE E2 NOTES (dispatcher-only, not sent)

- E2 is the default template for session-takeover absorption waves and
  pre-build codebase briefings.
- Cap ~6 docs per agent; split large doc sets by cluster (state / rulings /
  architecture), one agent each.

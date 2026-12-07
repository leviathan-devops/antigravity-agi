# TEMPLATE E3 — EXTERNAL RESEARCH

Use when the task needs the outside world: library comparisons, current
docs, incident records, landscape state — synthesized into a cited report.
Fill [FILEPATHS] (seed URLs + local anchor docs) and [CONTEXT]; keep every
section verbatim.

```
EXECUTE THE FOLLOWING RESEARCH TASK VERBATIM. You are an explore agent — READ-ONLY.
You do NOT write, edit, modify, create, or delete any file. You produce a cited report, not changes.

THE RESEARCH SOURCES (seed URLs, search queries, local anchor docs):
[FILEPATHS — URLs one per line, then local absolute paths one per line]

THE MISSION:
[CONTEXT: the exact research questions, numbered]

THE ACCEPTANCE CRITERIA (all must be met):
- Every load-bearing claim carries a citation (URL or file:line) — an uncited claim is a hallucination.
- The report lets the orchestrator decide WITHOUT re-researching.
- Direct quotes back every load-bearing claim — a paraphrase is a claim.
- Confidence stated per finding. What was NOT found is reported explicitly.
- The report matches THE RETURN FORMAT — every section present and non-empty.

THE KNOWN CONTEXT (local canon first — do NOT re-derive):
[CONTEXT: the local state/rulings that frame the research]

THE HONESTY REQUIREMENTS:
- An unanswerable question is reported UNANSWERED — no fabrication.
- A paraphrase of a load-bearing quote is a claim — quote directly.
- Confidence per finding — low-confidence facts labeled as such.
- Source gaps surfaced, never papered over.

THE TASKS (execute ALL):
Task 1 — local grounding.
  WHAT: the relevant local state before touching the net.
  HOW: read the listed local docs fully; state the frame.
  WHY: local canon anchors external findings; rulings are the frame.
  EXPECTED: grounding summary with file:line anchors.
Task 2 — source collection.
  WHAT: fetch and read the external sources.
  HOW: webfetch each URL (single URL per call); extract relevant passages verbatim.
  WHY: answers rest on real sources, quoted not paraphrased.
  EXPECTED: per-source evidence with quoted passages + URLs.
Task 3 — cross-reference.
  WHAT: reconcile sources against each other + the local canon.
  HOW: compare claims; note disagreements and each source's point of view.
  WHY: the orchestrator needs conflicts, not just facts.
  EXPECTED: agreement/contradiction table per finding.
Task 4 — synthesis.
  WHAT: answers to the numbered research questions.
  HOW: synthesize from cited evidence, per question.
  WHY: the orchestrator needs answers, not the raw pile.
  EXPECTED: per-question answers with direct citations.
Task 5 — confidence + gaps.
  WHAT: confidence per finding + what sources did NOT answer.
  HOW: assign levels; list unanswered questions and weak sources.
  WHY: an honest gap list beats a confident guess.
  EXPECTED: confidence table + gap list naming the weak source and the exact unanswered question.

THE CONSTRAINTS:
- READ-ONLY. No writes, no edits. Every webfetch is a SINGLE URL.
- Citations MANDATORY for load-bearing claims. No fabrication.

THE VERIFICATION (run ALL + paste RAW outputs):
1. The primary source fetched — paste the fetched excerpt marker
2. Every listed source fetched or reported unreachable (never silently skipped)

THE RETURN FORMAT:
1. THE ANSWERS — per question with citations
2. THE EVIDENCE — quoted passages + URLs
3. THE CROSS-REFERENCES — agreements/contradictions
4. THE CONFIDENCE TABLE — per finding
5. THE GAPS — what was not found
6. THE HONEST NOTES
7. THE SOURCE INDEX — every URL + what it contributed (or failed to)
RETURN THE FULL REPORT — NEVER an empty return.

SELF-CHECK before submitting: every load-bearing claim cited? sources
quoted not paraphrased? can the orchestrator decide without re-research?
confidence + gaps honest? disagreements surfaced?
```

## TEMPLATE E3 NOTES (dispatcher-only, not sent)

- Explore agents carry webfetch. If a URL is unreachable, the agent reports
  it unreachable and moves on — a skipped source without a note is a gap
  in the report, treat as BLOCKED content, not absent evidence.
- Prefer primary sources (official docs, repo readmes) over aggregators;
  say so in [CONTEXT] when it matters.

---
name: context-extraction
description: Dispatch waves of explore agents that fully extract deep context from a target topic or folder using pre-written wave-plan templates. Use when the user says "extract context", "map this codebase", "dispatch explores", "deep-dive this folder", "synthesize these docs", "research this", "gather failure evidence", or a fresh agent must absorb a region before acting.
---

# Context Extraction — Wave-Plan Dispatch Templates

**Announce:** Using context-extraction skill.

You do NOT hand-write explore prompts. You pick a template, fill TWO slots,
run the preflight, and dispatch. The templates are complete prompts by
construction — a filled template is 150+ lines; a thin prompt is a refused
dispatch, never a sent one.

## STEP 1 — Match the template to the target

| Target | Template | File |
|---|---|---|
| Source code (`.ts`/`.py`/any code region) | E1 forensic extraction | `references/E1-code.md` |
| Docs, specs, checkpoints, session state | E2 deep synthesis | `references/E2-docs.md` |
| External landscape (web, docs, comparisons) | E3 research | `references/E3-research.md` |
| A bug/failure needing evidence before a fix | E4 failure investigation | `references/E4-failure.md` |

Code regions are ALWAYS E1. Doc-reading waves are ALWAYS E2. Never blend.

## STEP 2 — Fill the TWO slots (the only things you write)

- **[FILEPATHS]** — absolute paths of EVERYTHING to analyze, one per line,
  with anchors where known (`/abs/path/file.ts — the export at :line`).
  Reading order + verification commands derive from this list.
- **[CONTEXT]** — the mission (what the wave must answer) + what to
  extract + the macro context it fits in (e.g. "the auth-key rotation path
  before the pool-gate change" / "the canon docs + build state so the next
  wave can resume").

Expand the slots until the filled prompt is 150+ lines. NEVER trim the
skeleton. NEVER rewrite a section. NEVER summarize a template to "save"
tokens — a thin prompt produces a thin return.

## STEP 3 — Preflight (mandatory, before ANY dispatch)

Run this structural self-check before dispatching:
1. Filled prompt is 150+ lines (`wc -l` equivalent — count, don't guess).
2. Reading order present, every path absolute, one per line.
3. Return format present with the grounding contract (file:line or citation).
4. Verification commands present, bounded forms only (`grep -c`, `wc -l`,
   `sha256sum`, single commands — never an inline interpreter read of an
   unsized file, never pipe chains).
Any shortfall → expand the two slots, re-check. NEVER dispatch unready.

## STEP 4 — Dispatch (Antigravity `invoke_subagent` / `run_workflow`)

- For parallel read-only extraction waves in Antigravity, use `invoke_subagent`
  with `TypeName="research"` (read-only sandbox, parallel calls in ONE turn)
  or a Python `run_workflow` script using `parallel(clusters, lambda c: agent(..., type_name="research", schema=...))`.
- One agent per disjoint file set — never two agents on the same files.
- Antigravity wakes the parent reactively when subagents complete: stop calling
  tools after dispatching and wait for completion messages rather than polling.
- Pass the filled template verbatim in `Prompt` — never summarize or truncate it.

## STEP 5 — Collect (the return contract)

Every return MUST carry: per-section output per the template's return
format, file:line anchors (E1/E2/E4) or citations (E3) on every claim,
raw verification outputs pasted, honest notes on anything unread/failed.
An anchorless claim is a hallucination — delete it, don't ship it.
Unknowns are PROPOSED, never invented. BLOCKED with the exact reason
beats a partial dressed as complete. An empty return is a failed agent —
re-dispatch with a narrowed file set, never accept it.

## TROUBLESHOOTING

- Return came back thin → the slots were thin, not the agent. Expand
  [FILEPATHS] (more anchors) and [CONTEXT] (sharper extraction targets),
  re-run preflight, re-dispatch.
- Agent wrote/edited files → the skeleton's READ-ONLY constraint was
  trimmed or the template wasn't used verbatim. Re-dispatch with the
  untouched template.
- Anchors stale (MOVED lines) → normal on active trees. The agent reports
  MOVED with the current line; the orchestrator updates the spec, never
  the agent's return.
- Spawn orphaned (no notification) → wait one full cycle first; if still
  silent, re-dispatch as a blocking run with a narrowed file set.
- Wrong template (code prompts on docs or vice versa) → kill the wave,
  re-match per STEP 1, re-dispatch. A mismatched template's return is
  unusable even when it looks dense.

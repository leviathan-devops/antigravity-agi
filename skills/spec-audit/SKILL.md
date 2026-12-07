---
name: spec-audit
description: >
  Run the mechanical GS-1..GS-8 spec gate via the first-class Antigravity spec-audit MCP tool against any spec, blueprint, or goal-prompt before dispatching implementation work. Catches function-shaped criteria, theatrical tests, stub proofs, and missing mission nouns.
---

# spec-audit — Mechanical Spec Gate (GS-1..GS-8)

**Announce:** Using spec-audit skill.

## When to Run
Mandatory after creating or revising any architecture spec, design blueprint, implementation plan, or goal prompt—BEFORE dispatching subagents, `/swarm`, or `/run-workflow` implementation waves.

## Tool Invocation
Call the `spec-audit` MCP tool:
```text
spec_audit(
  spec_path="/abs/path/to/spec.md",
  root="/abs/path/to/project/root",   # optional
  nouns="noun1,noun2,noun3"           # optional override for mission nouns
)
```

## The 8 Mechanical Gates (GS-1..GS-8)
1. **GS-1**: Liveness criterion (real runtime proof, not static file existence).
2. **GS-2**: Non-stub proof (rejects mock/stub/placeholder acceptance criteria).
3. **GS-3**: Mission-noun coverage (every core domain noun in the mission appears in verifiable criteria).
4. **GS-4**: Test-shape freeze (concrete test inputs, assertions, and failure modes specified).
5. **GS-5**: Battery-only detection (rejects happy-path-only or circular test contracts).
6. **GS-6**: Checklist liveness (completion checklist maps to executable commands/artifacts).
7. **GS-7**: Translation diff (requirements trace cleanly into concrete deliverables).
8. **GS-8**: Class declaration (explicitly classifies target artifact and boundaries).

## Verdict Handling
- `SPEC-AUDIT: APPROVED (0/8 failed)` → Safe to pin and dispatch.
- `SPEC-AUDIT: REJECTED (N/8 failed)` → **HARD BLOCK.** Fix every failed gate in the spec (see companion skills `spec-audit-anti-theatrical` and `spec-audit-gate-repair`), then re-run `spec_audit` until `0/8 failed`.
- Exit 2 (`UNMEASURED`) → Spec path missing or unreachable; fix path and re-run. Never treat `UNMEASURED` as passed.

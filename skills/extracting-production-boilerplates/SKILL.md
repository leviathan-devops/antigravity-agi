---
name: extracting-production-boilerplates
description: Use when asked to extract a boilerplate or reusable module from a working codebase, find the latest production version of machinery across checkpoint dirs, re-host a subsystem (key cycler, transport chain, gate, System One Paragon Kernel) into a new project, or when a "plug-and-play" extraction must be proven before shipping
---

# Extracting Production Boilerplates

## Overview

**A boilerplate extraction is a forensic replication, not a rewrite.** The deliverable is the source machinery, law-faithful, self-contained, and proven by a battery that pins every law — with a zero-trust audit against the source before any "plug-and-play" claim.

**Core principle:** the extracted code is a CLAIM until a battery proves it and an audit diffs it against the source. First drafts are wrong in ways only the comparison reveals — across two real extractions (90-line and 5-source-file), the audits caught a wrong-source ledger, a dropped boot law, wrong ladder constants, an fd leak, and a hand-declared chain that drifted from the key array.

## The Process

### Phase 1 — LOCATE the true source

Glob EVERY variant across the checkpoint lineage (variants hide in sibling dirs — live `~/.gemini/config/plugins/*`, `~/.antigravity-agi/data/{repos,builds,backups}/*`, `Workspace/agent_plugin_boilerplates/*`, and `tools/` vs `audit-engine/` frequently carry divergent counts and patches). Rank by completeness: lines + rungs + in-source operator rulings — never by dir name or memory. Build the divergence list; the winner is the strict superset. Verify claimed constants in the winner's files (model pins and thresholds differ per consumer — only the source + an explicit operator ruling count).

### Phase 2 — EXTRACT law-faithfully

Read the winner FULLY before writing. Separate three layers: **machinery** (copy near-verbatim), **laws** (the "because X failed" comments → docs + tests, quoted verbatim with anchors), **host couplings** (host DB/SDK/plugin paths and imports → constructor seams or config/env injection). Fix portability gaps the source never faced — cached-singleton lifetime (per-call opens leak fds), derived defaults (never hard-code `[0,0,0]`), env-injection for keys/URLs/state paths, a self-contained store — each DOCUMENTED as a delta. Secrets law: key material never in state/logs/snapshots — labels only, grep-tested.

### Phase 3 — PROVE with a battery

The battery pins LAWS, not lines: every constant, threshold, self-heal cycle, failure polarity (corrupt state → degrade-alive or explicit fail-closed per law, never unhandled throw), the secrets law, and the consumer wiring (gate→skip→serve→heal→loud-fail) as a reference consumer. Green before any docs.

### Phase 4 — AUDIT zero-trust

Diff law-by-law against the winner: constants grep'd both sides, decision functions line-level, failure polarities, observability shapes — AND the copies' provenance (a sibling checkpoint's "same" file can be 100 lines thinner and missing the incident autopsy). Expect findings: one audit of a "completed" extraction found 4 issues. Fix, re-run the battery, record findings+fixes+SHAs in the README. "Plug-and-play" is true only after this section exists.

### Phase 5 — SHIP

Machinery files + battery + README carrying: the one-paragraph what, the operator's laws VERBATIM with anchors, the architecture diagram, the why-wired ledger (law → mechanism → reason), the numbered plug-in guide, the provenance (variant table + deltas), the audit section, the SHAs. Note explicitly what was left OUT and why (the use-case layer stays in the source).

**Antigravity Destination Convention:** Extracted reusable boilerplates live in `~/Workspace/agent_plugin_boilerplates/<boilerplate-name>/` (or `~/.antigravity-agi/data/repos/<boilerplate-name>/` when explicitly tracked as an Antigravity-scoped git repo; never mutate `Workspace/{example-project,EXAMPLE_APP}` or live `~/.gemini/config/plugins/*` during extraction).

## Example (compressed, real)

Extracting a paid-key cycler: the lineage scan found the "5-key" version in a sibling dir the first read missed; the audit then caught the shipped ledger was a thinner copy from a different checkpoint (the machinery ran, but the incident-autopsy laws were stripped), an fd leak (per-call DB opens vs the source's cached singleton), a dropped module-load seeding law, and retry constants imported from a sibling consumer. Each was fixed and pinned. The free-side sibling extraction: the locator's 8-variant scan overrode the assumed source (a "cleaned baseline" beat a "pending-ship" dir by 7 lines — the operator's v4 order), and the battery caught a hand-declared chain drifting from the key array on first run.

## Common Mistakes

| Mistake | Reality |
|---|---|
| Extracting from the first plausible file | Variants diverge — the lineage scan is Phase 1 |
| Trusting pins from logs or sibling consumers | Only the winner's source + an explicit operator ruling count |
| Improving logic during extraction | The port law: COPY; improvements are recorded deltas |
| Hard-coding counts (`[0,0,0]`) | Derive from the array — the next host configures a different N |
| Skipping the audit when the battery is green | The battery proves the laws you remembered; the audit catches the ones you silently dropped |
| Copying a "same-named" file from another checkpoint | Diff it — the canonical copy carries the law-comments |

## Red Flags — STOP

- "I remember the source has N keys" → grep it
- "This constant is probably the same everywhere" → diff it
- "The battery passes, it's plug-and-play" → run the audit
- "I'll add the seeding later" → the boot law is load-bearing NOW
- Writing the README before the battery is green → prove, then document

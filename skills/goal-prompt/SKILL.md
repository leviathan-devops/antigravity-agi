---
name: goal-prompt
description: "Mint a paste-ready /goal pin for a project's full lifecycle. Use when the user says goal prompt, /goal-prompt, pin a goal, give me a /goal, drive the full lifecycle, make this autonomous. Hydra/Trident trees use hydra-prompt. Every pin mandates ripwire as a first-class tool (graph-map before edits)."
---

# Goal Prompt

**Announce:** Using goal-prompt skill.

You mint a **paste-ready `/goal` block** a fresh session can execute
end-to-end with no extra context. You do not start builders unless they
also said run/start now.

## RIPWIRE + GRAPH-MAP — FIRST-CLASS, MANDATORY (every pin, every runner)

`ripwire` is a first-class OMP tool, same rank as `bash`. It is not optional
orientation. **Every coding turn in a goal run maps structure before it
edits.**

| Do | Do not |
|---|---|
| Call the **`ripwire` tool** (`verb=map` / `for` / `pack-task` / `callers` / `expand`) | `bash` a ripwire CLI; invent a call graph |
| Build a graph-map of the logic (who-calls, blast, the symbol you will change) | Grep a name, then fire an edit |
| Code from that map: edges, owners, tests | Syntax-only decisions ("the string is on line 40 so change line 40") |
| Re-map after a structural edit (`quality-delta` / `situ`) | Blind follow-up patches |

**FORBIDDEN in any /goal this skill emits, and for any agent running one:**
blind edits · regex-as-architecture · "I read the file so I know the graph"
· skipping ripwire because the change "looks small".

Literal strings still use `grep`. History/blame still use `opengrok`.
Session-scoped typed graph still uses GI `graph-query`. Ripwire owns
**structure**. Put this law in slot LAWS of every pin.

If `ripwire` is missing from the tool list: say `RIPWIRE_MISSING` and do
not fake a graph. Do not silently fall back to grep-then-edit.

## PIN FORMAT — FLAT LINES, NEVER TABLES (the garbage mechanism)

**A PIN IS FLAT PLAIN-TEXT LINES. MARKDOWN TABLES ARE BANNED.**

The pin is consumed inside a `<goal>` block as **wrapped plain text**. A markdown
pipe table WRAPS INTO SHRAPNEL: a 6-column WAVES row splits mid-sentence across
three lines, and the whole block reads as garbage. Measured failure (2026-10-08):
a pin that passed the validator at 7/7 slots was unreadable to the operator —
*"why is the fucking goalfront confusing you? If your prompt confuses you, then
your prompt is fucking stupid."* **The validator is BLIND to format — G1-G6 pass
on a wrapped-table pin. The format law is the emitter's job.**

| Do | Do not |
|---|---|
| One fact per line; a wave is a multi-line BLOCK | a `\|` table row with 6 columns |
| Keep every line <= ~100 chars | long lines that wrap in the goal block |
| `grep -c '^\|' DRAFT` → 0 before emit | assume the validator caught it (it does not) |

```
W1 — zfp-desk — the ZFP (critical path)
  files: scripts/e1_zfp.py (NEW), e1_category.py, e1_extract.py
  deliverable: ZFP = Appendix-B base + B.2 modifiers; the derived ZFP DELETED
  gate: test_zfp_discriminates (a breakout ceiling reads higher than in consolidation)
```
That block, not a table row. Same for PHASES, PROOF CONTRACT, DOC CONTRACT, every
section. **A pipe-table line in the pin is a FORMAT FAIL — flatten it.**

## COMPOSE ASSUMPTIONS (baked into every pin)

- Default mode is compose: `task` tracks every wave, `actor` dispatches
  subagents, `question` resolves forks, verification precedes every claim.
- The pin never names tools the runtime may lack; it names OUTCOMES and the
  standard compose surfaces (task/actor/skill/test runners).
- Decisions the agent cannot make headless go through `question`; the pin
  lists the known forks with recommended defaults so headless picks correctly.
- The pin never completes on memory: every number in BASELINE is re-measured
  this turn; every claim in flight is re-verified before close.

## DELEGATION RULE

- Tree has `.trident/wave-plan.md`, gauntlet dirs, or hydra desks →
  load `hydra-prompt` and mint there. Never re-derive hydra law here.
- Everything else → this skill. THIS-tree nouns only, never imported warheads.

---

## THE ONE LAW (orchestration — from OMP v3.0.0, ported)

```
ONE paste  =  ONE /goal  +  N workstreams
COUNT ^/goal        = 1        (NEVER two — a second /goal splits ownership)
COUNT workstreams   = N        (N = concurrent fronts / independent subsystems)
```

| Surface | Role | Never |
|---|---|---|
| the single `/goal` | START the outer run; owns the terminal gate | a second goal |
| the N workstreams | ADVANCE one front each, with DISJOINT file ownership | a bare multi-front workstream with no ownership split |
| memory / journals | L1 context only | launching work or stamping PASS |

**MIMO mapping (the OMP `god-loop-<token>` construct does not exist here):**
N workstreams are dispatched as **`actor` batches with disjoint file
ownership** (the workspace's proven wave mechanism), or as a single
`workflow` run when the fronts have no shared state. The ONE-law intent is
preserved: **one goal line, N owned fronts, never N goals.**

**FORBIDDEN:** 2+ `/goal` lines · one fat freestyle workstream for a
multi-front product · a workstream whose files overlap another's.

## DENSITY CLASS & COMPACT CHAT POINTER LAW (Epoch Seal 240-Char + `<CONTEXT_SUMMARY>` 1,750B Walls)

Two runtime truncation cliffs exist in Antigravity:
1. **Epoch Seal `SNAPCOMPACT WAKEUP` `GOAL:` line truncates at ~240 characters** (`...`). If the absolute paths to your full Goal Prompt markdown file and active Next-Steps Blueprint sit *after* char 240, a post-compaction session loses the file pointers and derails.
2. **Antigravity `<CONTEXT_SUMMARY>` truncates any single chat `USER_INPUT` above ~1,750 bytes** (`<truncated N bytes>`).

Therefore, **ALWAYS separate the unabridged disk Goal Prompt from the compact chat `/goal` pin**:

| Surface | Size Law | Responsibility |
|---|---|---|
| **Disk Goal Prompt (`~/.antigravity-agi/data/pins/<SEMANTIC>_GOAL_PROMPT_v<N>.md`)** | `multi_day` >= 150 lines, `multi_front` >= 200 lines (flat lines, zero pipe tables) | Holds the COMPLETE, unabridged WAVES, LAWS, RIPWIRE, LIVE GUI / VISION-IN-THE-LOOP TESTING CONTRACT, ANTI-DERAIL, ANTI-STOP, PROOF CONTRACT, RULING DEFAULTS, IMMUTABLE LOCKS, and 15+-COMPACTION SURVIVAL PROTOCOL. Must pass `spec_audit` before handoff. |
| **Chat `/goal` Paste — Line 1 (`GOAL:` header)** | **FIRST `<= 240 chars` MUST contain BOTH absolute file paths** (`GOAL_FILE` + `BLUEPRINT_FILE`) + 1-clause mission | Survives Epoch Seal's ~240-char `GOAL:` truncation intact across 15+ compactions so every post-compaction wakeup immediately re-reads both files from disk. |
| **Chat `/goal` Paste — Total Block** | **STRICTLY `<= 1,200 chars`** (zero pipe tables, `grep -c '^|' == 0`) | Fits completely under the 1,750B `<CONTEXT_SUMMARY>` wall: Line 1 pointer (<=240 chars) + `BLUEPRINT_PATH` + `HONEST_CLASS` (feeds Turn-1 `goal_contract.json` + `C0` lock) + `CONTEXT_GRAPHS` + `WAVES` + `LIVE_GUI_TEST_LAW` + `HARD_BANS` + `REANCHOR_AFTER_COMPACTION` + `FIREWALL_CMD` (including `goal_closure_ledger.py verify-goal-closure == GOAL_CLOSURE_VERIFIED`). |

| Class | When | Min disk spec lines | Must exist on disk |
|---|---|---|---|
| trivial | a quick single fix | 25 | optional |
| standard | hours, one front | 60 | `pins/<NAME>_GOAL_PROMPT_v1.md` |
| multi_day | overnight / walk-away / multi-session (15+ compactions) | 150 | `pins/<NAME>_GOAL_PROMPT_v1.md` + Next-Steps Blueprint |
| multi_front | ≥2 independent fronts | 200 | `pins/<NAME>_GOAL_PROMPT_v1.md` + Next-Steps Blueprint |

**THE TOILET-PAPER & TRUNCATION BANS:**
- Under 100 lines in the **disk** Goal Prompt markdown file for `multi_day` or `multi_front` is a **SKILL FAIL**.
- Missing EITHER the Goal Prompt markdown path OR the Next-Steps Blueprint markdown path inside the **first 240 characters** of the `/goal` pin is a **SKILL FAIL**.
- Dumping >1,200 chars into the chat `/goal` paste (triggering `<truncated N bytes>`) is a **SKILL FAIL**.

## HONEST_CLASS (declare it in the paste — from OMP v3.0.0, ported)

| Class | For | The ship proof |
|---|---|---|
| `product_tui` | MIMO/OpenCode plugins, TUIs | the container TUI + the dual FRESH run + the BR gate |
| `product_browser` | browser/WebGL products | real GPU WebGL (software GL banned) + native vision gates |
| `artifact_skill` | skills, commands, docs, specs | the validator exit + the triad match + `diff -rq` empty + OMP sync |
| `wiring_only` | hooks, wiring only | labeled as such — **never sold as a product** |

**The default is NOT always `product_tui`.** A skill build is `artifact_skill`;
a browser product is `product_browser`. Declaring the wrong class is how a
thin claim reaches ship.

## SHAPE A / SHAPE B (from OMP v3.0.0, ported)

- **Shape A** — a single front, `trivial`/`standard` only. Min 60 lines for
  standard. **FORBIDDEN for multi_day / multi_front.**
- **Shape B** — the default for N ≥ 2. Sections: derailment → vision →
  paths → architecture → per-front DoD → tests → visual/verification →
  execution → phase → stop. **Disk MASTER_PROMPT ≥ 200 lines for multi_front.**

## THE 7 SLOTS (every pin, in order — validator FAIL-closes these)

| # | Heading | Must contain |
|---|---------|--------------|
| 1 | GOAL | one-line mission + the stop condition in the same sentence |
| 2 | BASELINE | measured numbers ONLY: branch @ SHA, artifact SHAs + sizes, test counts, file/line counts, rig IDs. Re-verified first, never copied from an old pin |
| 3 | WAVES | ordered W1→Wn, each with disjoint files + its gate; sequential unless files disjoint |
| 4 | LAWS | builder-under-audit, append-only progress, evidence discipline, **RIPWIRE FIRST-CLASS** (map/for/pack-task before every coding edit; no blind/syntax-only patches), writer caps |
| 5 | HARD STOPS | secrets out-of-band (never repo/chat/rows), rig-down behavior, dead paths, operator-owned actions the agent awaits without stalling past |
| 6 | PROOF CONTRACT | pass tokens bound to tool results (never agent prose), results-artifact path, `BLUEPRINT_PATH` & `HONEST_CLASS` bound to Turn-1 `goal_contract.json` + `C0` lock, `goal_closure_ledger.py verify-goal-closure == GOAL_CLOSURE_VERIFIED`, circuit-breaker before any green claim, zero-broken-windows reruns |
| 7 | STOP | legal-stop definition (all gates + `PHASE_Z2_LIVE_VERIFIED` + `goal_closure_ledger.py verify-goal-closure == GOAL_CLOSURE_VERIFIED` + seal + receipt); FIRST-REPLY contract (re-verify baseline + fire W1); anything-less-is-OPEN |

## QUALITY — the thorough-pin standard (default, not opt-in)

Every emit carries all of the following unless the operator explicitly
asked for a thin pin (record the downgrade in the reply):

1. **No-exit loop law.** The pin states the loop runs until ALL gates are
   green; stationarity, fatigue, quota-waiting, and "looks complete" NEVER
   satisfy a gate. BLOCKED is a legal state (with the resume condition),
   never a pass. Stopping requires the legal-stop definition met in full.
2. **Anti-derailment set (§ANTI-DERAIL below).** The pin names the
   derailments observed in this project's history so the runner recognizes
   them instead of re-living them.
3. **Anti-premature-stop set (§ANTI-STOP below).** The pin names the exact
   false-complete shapes that must never close the run.
4. **Fail-closed verification.** Every verdict carries tool-result excerpts
   (never prose, never memory). Unverifiable ok:true downgrades to not_met.
   `impossible` requires exhausting named levers with evidence.
5. **First-reply re-verification.** The runner re-measures the baseline on
   first reply and fires W1 the same turn; inherited numbers are STALE until
   re-run.
6. **Resume pointers.** The pin names the tracker/board paths so a fresh
   session continues from disk, never from the pin's frozen numbers.

## ANTI-DERAIL (derailments that must appear, project-adapted)

- **Channel flap / box saturation:** substantive calls dying while trivial
  pass = back off, verify-before-refire with cheap reads (an "interrupted"
  edit may have landed server-side — blind re-fires stack duplicates),
  no parallelism under load, check box load before blaming code.
- **Stall flags measure stream silence, not work:** never cancel
  disk-proven work; kick/keep, never cancel on quiet alone.
- **Subagent death by infra (APIError, not a work verdict):** salvage from
  disk per the provider-cut protocol, audit from evidence — never wait on
  a return that cannot land.
- **Scope shrink under pressure:** "too big" is never a finding;
  decomposition + first wave, never a smaller promise.
- **Approval-gating required work:** the remedy IS the work order;
  execution is autonomous and complete in the same turn.
- **Theoretical fixes without runs:** a mechanism described but not
  executed is a claim, not a fix — the run output is the fix's existence.
- **Blind / syntax-only coding:** grep or a file read is not a graph. A
  goal runner that edits without a this-turn `ripwire` map (or `for` /
  `pack-task` / `callers` on the symbol) is derailed — remap, then edit.


## ANTI-STOP (false-complete shapes that must never close the run)

- **Stationarity stop:** "no change in N turns" is not done — re-probe,
  widen the lens, or escalate; only gates close work.
- **Sub-inner pass as complete:** ST green / verb rows / fixture hunt /
  single-wave green never closes the run; only the legal-stop definition does.
- **Memory-complete:** "I already verified this" without a this-turn
  re-run is STALE, not PROVEN — re-run or downgrade.
- **Theater-complete:** prose summaries, typed-but-unrun commands,
  screenshots without artifacts, verdicts without quoted tool results.
- **Blocked-as-done:** quota/degraded-tooling BLOCKED entries require the
  resume condition and a re-fire; a block is never a pass.
- **Partial-scope close:** one wave's green with sibling waves open is
  progress, not completion — the board must read all-green.

## MIMO ADAPTATION (what is deliberately NOT ported from OMP v3.0.0)

The OMP source hardcodes a specific project tree (HORMUZ), its micro
names, its `god-loop-<token>` construct, its workspace root, and a game
graphics skill pack. **Those are tree-specific nouns.** Porting them into
a MIMO pin is the documented derailment class (`hydra-prompt` v2.2.0:
*"Hormuz nouns on a non-game tree = derailment"*).

**PORTED (the laws):** the ONE law · density class + the toilet-paper ban ·
HONEST_CLASS · Shape A/B · the 16-item pre-emit self-check.
**NOT PORTED (the nouns):** the HORMUZ tree · `god-loop-<token>` · the
game-studio graphics pack · any project-specific desk names.
**SUBSTITUTED:** `god-loop-<token>` → `actor` batches with disjoint file
ownership; the OMP workspace root → THIS tree.

## Pre-emit self-check (16 items — every emit)

```
 1 goal count = 1            9  HONEST_CLASS matches the product
 2 workstream count = N      10 multi_front ⇒ N ≥ 2, Shape B
 3 preflight if N ≥ 2        11 multi_day ⇒ MASTER_PROMPT on disk
 4 paths exist               12 product_browser ⇒ real GPU + native vision
 5 memory = L1 only          13 no external-VLM-only ship gate
 6 rig can never be ship     14 artifact_skill ⇒ validator + triad + diff
 7 ONE fence, no A/B         15 no soft-PASS language
 8 density floor met         16 no imported foreign nouns
```

## Process (mechanical)

1. **Classify.** Greenfield vs takeover; **then the DENSITY CLASS, the
   HONEST_CLASS, and SHAPE A vs B** (the v2.0.0 tier). If hydra tree →
   delegate (above).
2. **Absorb first-hand THIS turn.** `git log -1`, test run, artifact
   `sha256sum`, newest evidence dir. Unknowns → mark OPEN with owner.
3. **Fill the 7 slots** from measurements. One fact once; short lines.
4. **Weave the quality standard** (§QUALITY + project-adapted
   ANTI-DERAIL/ANTI-STOP entries, 4–8 per set, THIS-tree nouns).
5. **Write** `/tmp/goal-prompt-draft-$PPID.txt`.
6. **Run** `python3 scripts/validate-goal-prompt.py DRAFT` → exit 0.
   Nonzero → fix the named slot. Do not emit.
7. **Print** validator stdout, then **one** `text` fence of the draft. Stop.

## Examples

User says "goal prompt for the ship wave" → measured baseline (master @
ce9ff28, bundle SHA, 87 tests) → 7-slot pin with W1→W6 → validator PASS →
one fence. Result: pinnable block; see shipped instance
`FORGE/handovers/GOAL_PIN_SHIP_SPEC.md`.

User says "make project X autonomous" → same slots, waves derived backwards
from the ship target, forks listed with defaults for headless `question`.

User says "pin a goal to build these 8 skills" → `artifact_skill` class,
`multi_front` density (fronts = one skill each, disjoint dirs), Shape B,
N = the skill count, waves W1→Wn each owning `skills/<name>/` +
`command/<name>.md` + the global copy + the OMP sync.

## Troubleshooting

Validator: missing slots → add the heading with measured content, never a
placeholder. Unfilled markers → resolve the unknown (measure it) or mark
OPEN with owner. Secret-shaped content → move the key to the rig's
out-of-band path and reference the path only. Over 120 lines → cut
prose, keep contracts; pins rot, density doesn't. Fence before validator
stdout → delete the fence, you did not emit. Two `/goal` lines → merge
them; the ONE law is count = 1.

## Red flags — STOP

- Baseline copied from a previous pin without THIS-turn re-measure
- A wave whose files overlap another wave's (merge them)
- Pass token an agent could satisfy by typing (CIRCULAR → FAIL the emit)
- Legal stop reachable without the terminal wave (classifier will demote it)
- Starting builders without "run now"
- Two fences / A-B paste menu
- A thin pin emitted without recording the operator's explicit downgrade
- ANTI-DERAIL/ANTI-STOP sets missing without the downgrade record
- **TWO `/goal` lines (the ONE law is count = 1)**
- **A pipe table anywhere in the pin (`grep -c '^|' DRAFT` > 0) — it wraps into garbage**
- **A `multi_day`/`multi_front` paste under 100 lines (the toilet-paper ban)**
- **No HONEST_CLASS declared, or a class that flatters the product**
- **An imported foreign noun from another tree's pin (Hormuz/game-studio)**

## Version 2.0.0

MIMO port of OMP `goal_prompt` v3.0.0's orchestration tier: the ONE law
(1 `/goal` + N workstreams), the DENSITY CLASS with the toilet-paper ban,
HONEST_CLASS, Shape A/B, and the 16-item pre-emit self-check — **laws
ported, tree-specific nouns excluded** (§MIMO ADAPTATION). Combined with
the retained v1.1.0 thorough-pin standard (the no-exit loop law, the
anti-derailment set, the anti-premature-stop set) and the 7 slots.

## Version 1.1.0

The thorough-pin standard + the 7 slots + the validator's fail-closed
gates (no-exit loop law, anti-derailment, anti-premature-stop).

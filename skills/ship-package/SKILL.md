---
name: ship-package
description: Build a proper ship package with all docs current first — the backwards-engineered Ship Package Generator. Produces the same output as the trident SPG v4 tool natively in any session ship docs current → canon docs current → blocks from the docs → native assembly (manifest, DEPLOY.sh, README, BUILD_REPORT 2000+, DEBUG_LOG 1000+, FULL_BUILD_CONTEXT 2000+, MASTER_INDEX, PACKAGE_AUDIT) → checkpoints + git tree/history + boilerplate → audit PASS. Use when the user says "ship package", "ship it", "build the ship package", "package this build", "/ship-package", or a build must become a deployable, auditable artifact.
---

# Ship Package — Current Docs In, Audited Package Out (native SPG)

A ship package is only as honest as the docs assembled into it. This skill
**IS** the Ship Package Generator: it mirrors `trident-ship-package.ts`
(SPG v4, `.mimocode/trident/src/tools/trident-ship-package.ts`, 962 lines)
phase-for-phase as a native skill — no tool needed. Same artifact set, same
gates, same audit. Order is law: **ship docs current → canon docs current →
blocks from the docs (never memory) → dist gate → native assembly →
git/checkpoint capture → boilerplate → audit PASS.** Skipping a phase ships
fiction.

## Step 0: Load the doc skills first (mandatory)

Through the skill tool, before any other output:

- `ship-docs-update` at `~/.omp/agent/skills/ship-docs-update/SKILL.md` (OMP: `'~/.omp/agent/skills/ship-docs-update'`) — the 6-doc ship record (BUILD_REPORT, DEBUG_LOG, FAILURE_LOG, SPEC_VIOLATION_LOG, TESTING_LOG, THEATRICALITY_LOG) with gates S1–S7. NOTE: this skill was formerly named `update-ship-docs`; if you see that name anywhere, it is `ship-docs-update`.
- `canon-doc-update` at `~/.omp/agent/skills/canon-doc-update/SKILL.md` (OMP: `'~/.omp/agent/skills/canon-doc-update'`) — the 11 canon docs in `context_management/`, gates U1–U4.
- `extracting-production-boilerplates` (Phase F.1)

Never work from memory of them — all carry mechanical gates.

## Phase A — Ship docs fully current

Run `ship-docs-update` end to end this turn: manifest read (or create),
ground truth (dist SHA, battery, diff, container results), perishable
capture FIRST (DEBUG_LOG + FAILURE_LOG), then BUILD_REPORT +
SPEC_VIOLATION_LOG + TESTING_LOG (plan AND results zones), gate S1–S6.
**FAILED = STOP.**

## Phase B — Canon docs fully current

Run `canon-doc-update` end to end: the 2 high-frequency logs FIRST,
ground truth, per-semantics updates (overwrite state docs, append history),
gate U1–U4. **FAILED = STOP.**

## Phase C — Assemble the 5 blocks FROM THE DOCS

Each block ≥8000 chars (the SPG validation floor), extracted from the
now-current docs:

| Block | Source |
|---|---|
| `whatWasBuilt` | BUILD_REPORT latest + canon CURRENT_STATE |
| `bugsFound` | DEBUG_LOG entries (symptom → cause → fix → verification → lesson) |
| `architectureDecisions` | DECISION_CHAIN verbatim + BUILD_REPORT architecture |
| `filesChanged` | git diff stat + BUILD_REPORT files table |
| `testResults` | TESTING_LOG results + battery output + container results artifact |

Stage as `/tmp/ship-blocks-<project>.json` (the five keys exactly).

## Phase D — Dist gate

1. `.trident/dist-manifest.json` (when the project declares one):
   fingerprint, artifacts (path → SHA), minSizeKB floors, shipDirs
   (include `context_management`, `MASTER_CONTEXT`, `tests`, `scripts`,
   `Checkpoints` where present), secrets patterns, deploy runbook.
   Absent → legacy single-bundle `dist/index.js` mode + fallback DEPLOY.sh
   warning.
2. Build first, `sha256sum` the artifacts, mismatch = rebuild, never
   override. No dist and no meaningful artifact (e.g. a pure-skill project)
   → the artifact table carries the package's real deliverables (source
   trees, Dockerfiles) with measured SHAs — never a fabricated dist.

## Phase E — NATIVE ASSEMBLY (the backwards-engineered SPG)

Work into `~/Workspace/SHIP_PACKAGES/{project}/` — MANDATORY for EVERY ship package, never inside the project/build tree (find-or-create: reuse an existing
package dir whose SHIP_MANIFEST names the same targetPath — update, never
sprawl). All copies ignore-aware: never `__pycache__`, `*.map`, `.tmp`,
`node_modules`, `.git`, `Ship_Packages`.

**E.1 Copy.** Manifest artifacts → `dist/`; `src/` full; root config files
(`package.json`, `tsconfig.json`, lockfiles, `.tridentignore`); shipDirs.

**E.2 Redact (before anything ships).** Scan every text file for plaintext
`sk-[A-Za-z0-9]{20,}` AND base64 blobs whose DECODED text matches that
shape AND the manifest's declared secret patterns → replace with
`REDACTED-LIVE-KEY-SEE-DEPLOY-NOTES` / `REDACTED-DECLARED-SECRET`. When
anything was redacted, recompute the artifact table to the PACKAGED files'
SHAs (the deployable fingerprints).

**E.3 SHIP_MANIFEST.md.** Version, source path, deployment fingerprint,
per-artifact SHA table (path | KB | SHA-16), source stats (ts/md/lines),
test-results summary (from `testResults` block), package contents list.

**E.4 DEPLOY.sh.** From the manifest's deploy runbook when declared
(per-artifact `docker cp` + SHA verify loop + env + launch + gates). No
runbook → fallback template with the prominent mapping-warning.
For any Antigravity plugin/hook/harness package carrying a `testing_lifecycle_ledger.py` v3.1+ ledger:
- Execute `testing_lifecycle_ledger.py verify-release-gate --ledger <ledger> --src <source_tree>` during **both** `--dry-run` and `--apply` (hard fail `EXIT=2` on any `RELEASE_GATE_BLOCKED` / `TREE_SHA_DRIFT` / stale stamp).
- Inspect `[[ -L "$TARGET_PLUGIN" ]]` before backup or sync: back up dereferenced contents via `cp -aL`, and when the symlink resolves into a git repo (`$HOST_REPO`), advance strictly via clean `git -C "$HOST_REPO" merge --ff-only <sha>` instead of dirtying the working tree with `rsync --delete`.
- Prove `--apply` in Phase E.8 against an isolated `/tmp` symlinked git clone before marking `A3: PASS`.

**E.5 README.md.** Fingerprint, artifact table, deploy one-liner,
contents table, verification instructions.

**E.6 The three generated docs (agent-authored from the blocks — the SPG
LLM contracts, same floors, same structure):**

- `BUILD_REPORT.md` **2000+ lines**: Build Summary (50+) → What Was Built,
  narrative (500+) → Technical Implementation (400+) → Architecture Changes
  with ASCII (300+) → Files Changed table (200+) → Test Results with SHA
  evidence (200+) → Known Issues (100+) → Deployment Notes (100+).
- `DEBUG_LOG.md` **1000+ lines**: Bug Summary table → per-bug FULL chain:
  Symptom → Root Cause → Diagnosis Process → Fix Applied → Verification →
  Lesson (800+) → Architecture Decisions (200+) → Regression Watch (100+)
  → Iron Laws (50+).
- `FULL_BUILD_CONTEXT.md` **2000+ lines**: Project Identity (100+) →
  Architecture Overview with ASCII (300+) → Key Files Reference (400+) →
  Design Decisions (300+) → Implementation Patterns (200+) → Known Bugs
  (200+) → Operational Knowledge (200+) → Compaction Recovery Guide (200+).

Every claim traces to the blocks or the copied tree. NEVER fabricate SHAs,
stats, or test results. Never `see above` — each section self-contained.
A floor miss = continue writing from real material, never pad.

**E.7 MASTER_INDEX.md LAST** — counts read from disk after the tree
settles: doc line counts (`wc -l`), artifact table, and the FULL contents
listing generated from the actual copied tree (never from intention).

**E.8 PACKAGE_AUDIT.md + verdict.** Mechanical checks:
- **`A0` (`RELEASE_GATE_VERIFIED` — HARD BLOCK):** Whenever a `testing_lifecycle_ledger.py` v3.1+ ledger (`reports/*_ledger.json`) or `goal_closure.sqlite` exists for the project, execute `testing_lifecycle_ledger.py verify-release-gate --ledger <ledger> --src <source_tree>` and record its raw JSON + exit code. Any nonzero exit (`RELEASE_GATE_BLOCKED` / `TREE_SHA_DRIFT` / stale stamps) forces **`PACKAGE_AUDIT: BLOCKED`** — packaging a drifted post-unlock tree as `PASS` is strictly forbidden.
- (a) every artifact in `DEPLOY.sh` exists in the package (and `--apply` verified on a `/tmp` symlinked clone when target is a symlinked plugin); (b) manifest SHAs == packaged files' SHAs; (c) the three docs present + counted; (d) zero secret patterns post-redaction; (e) `tests/` present when declared. Any violation → **BLOCKED — fix, retry. A FAIL package never ships.**

## Phase F — Git tree, history, checkpoints

**F.1 GIT_HISTORY.md** at package root + the evidence commands' raw output:
branch, HEAD SHA, `git log --oneline -50`, `git diff --stat HEAD` (or vs
the last shipped tag), `git status --short` (worktree honesty), remote
URL. A consumer can reconstruct the build's lineage without the `.git`
dir. (When the tree has no git, state that and ship the file manifest
instead — never fake history.)

**F.2 Checkpoints.** Copy `Checkpoints/` (or `.checkpoints/`) +
`CHECKPOINT_MANIFEST.md` when present; verify each checkpoint dir has its
manifest; `shown=N total=M capped=K` disclosure when the dir is huge.

**F.3 Canon + ship docs.** Already covered by shipDirs — verify both doc
sets landed (`context_management/` 11 docs, the 5 root ship docs); a
missing set = Phase A/B was skipped → stop and rerun.

## Phase G — Boilerplate

**G.1 Production modules** per `extracting-production-boilerplates`:
locate → extract law-faithfully → battery-prove → zero-trust audit →
`boilerplate/modules/{name}/` with README (verbatim laws, provenance,
deltas, SHAs, what was left out).

**G.2 Agent surface**: `.mimocode/` extension surface (agents, skills,
commands, hooks, tools, workflows, tui) + `mimocode.jsonc`/`opencode.json`
+ MCP configs (commands + env names, never secret values) →
`boilerplate/agent-surface/`.

**G.3 `boilerplate/BOILERPLATE_MANIFEST.md`**: both extractions, per-file
SHA, source path, one-line role.

## Phase I — GIT LIFECYCLE (mandatory — runs with every package)

**PRE-FLIGHT AUDIT.** `git status --short` + `git log --oneline -3` + current
branch recorded into GIT_HISTORY.md. Never `git add -A` / `git add .` —
stage EXPLICIT paths (the package scope only). Pre-stage secret scan: grep
the staged set for `sk-[A-Za-z0-9]{20,}` — a hit stops the commit.

**HYGIENE.** Runtime state never commits: `session.json`, `ct-results.json`
(unless shipped as deliberate evidence in the package dir), `*.db-shm`,
`*.db-wal`, `evidence-store.json`, worktree temps. Ignore or exclude by
path — never delete evidence, just don't stage it.

**COMMIT.** Conventional format, the repo's own style wins
(`feat(scope): summary` / `fix(scope): ...`). One logical unit per commit.
Body carries the evidence: artifact fingerprint, test counts, honest gaps.
The package itself is committed when the operator orders the ship commit —
`git add Ship_Packages/<project> <explicit-source-paths>` then commit, then
**tag**: `ship/<project>-v<N>` annotated, message carrying the fingerprint
+ the PACKAGE_AUDIT verdict. Tag only after audit PASS.

**BRANCH + PUSH LAW.** Commit to the CURRENT branch — never
checkout/rebase/reset/stash-pop without an explicit operator order; never
commit to `main` unless ordered. PUSH only on explicit operator order
("NO git operations unless the operator says go" — the fork disk is the
canonical state). NEVER echo a remote URL in chat or docs — remotes may
embed credentials; flag rotation instead.

**HISTORY IS APPEND-ONLY.** Never amend/rebase published history —
corrections are forward commits. A bad commit is reverted, not erased.

## Phase H — Verify + deliver

- PACKAGE_AUDIT verdict PASS — read it, never assume.
- MASTER_INDEX counts match disk (`wc -l` spot-checks).
- Packaged artifact SHAs == measured fingerprints (post-redaction table).
- Present in chat: package path, fingerprint, artifact table, doc line
  counts, git HEAD, checkpoint count, boilerplate manifest, every gate
  (S1–S6 / U1–U4 / audit) with its result.

## Conflict resolution

- Ship docs own *evidence*; canon docs own *state*; neither rewrites the other.
- Measured SHAs > recorded SHAs > memory.
- The audit verdict outranks every deadline — a red package never ships.

## RED FLAGS — STOP

- Any Phase A/B gate failed · any block under 8000 chars
- Dist missing/SHA-mismatched · secrets unredacted · audit violations
- MASTER_INDEX written before the tree settled
- Git history fabricated or checkpoints missing their manifests
- Boilerplate missing while the runtime depends on it

## Troubleshooting

- Thin block → expand from its source doc, never pad.
- Audit flags a secret → declare the pattern, re-redact, recompute table.
- No git → ship the file manifest as lineage, state it plainly.
- Sub-2000-line doc after honest coverage → record the honest line count +
  the thin-session note in the doc header; never inflate with whitespace.

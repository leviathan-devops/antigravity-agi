---
name: saving-checkpoints
description: Use when the operator says "save the checkpoint", "save this checkpoint", "checkpoint this", "save the current state as a checkpoint", "make a checkpoint", or at ANY milestone that needs a recoverable baseline (a wave complete, a verified baseline before optimization, a container/CanvasApp test pass, or a pending-ship-approval state). Executes entirely on native Git commits + annotated milestone tags (`agy-checkpoint` v2.0) + `visual/` runtime PNGs + `update-build-log` (18 micro-threads) + automatic Git-to-TencentDB worktree/commit/codegraph indexing — zero manual `Checkpoints/<TOKEN>/` folder copies and zero random slop commits.
---

# SAVING CHECKPOINTS — GIT-NATIVE MILESTONE & TENCENTDB LINEAGE SOP (v2.0)

> **First-Principles Consolidation:** In OMP, `Checkpoints/<UNIQUE-TOKEN>/` manually recreated Git + build logs via directory copies (`cp -r src`, `cp -r context_management`, `5 ship docs`, `chattr +i`). In Antigravity, **every checkpoint IS a verified, self-contained Git milestone commit + annotated tag (`<UNIQUE-TOKEN>`)** paired with its live `visual/` runtime screenshot, the project's 18-micro-thread `<project>-build-log` (`/update-build-log`), and an automatic **Git-to-TencentDB Worktree & Codebase Graph** (`agy-checkpoint sync-graph`). When the operator says *"save the checkpoint"*, the workflow, recoverability, and naming discipline are identical — backed natively by Git + TencentDB with zero folder duplication and zero random slop commits.

---

## 1. Complete Mapping: Legacy OMP Folder Model -> Antigravity Git + Three-Brain Native

| Legacy OMP Folder Artifact | Antigravity Git-Native Equivalent (MANDATORY) | Mechanical Restore / Query Proof |
|---|---|---|
| `Checkpoints/<UNIQUE-TOKEN>/src/` + `tests/` + `dist/` | **Milestone Git Commit + Annotated Tag** (`checkpoint(<UNIQUE-TOKEN>): <summary>`, tag `<UNIQUE-TOKEN>`) in `~/.antigravity-agi/data/repos/<project>/` | `git -C <repo> archive <UNIQUE-TOKEN> \| tar -x -C /tmp/verify` restores 100% of `src/`, `tests/`, `scripts/`, and artifacts byte-for-byte |
| `context_management/` (11 canon docs) + `5 Ship Docs` (`BUILD_REPORT`, `DEBUG_LOG`, `FAILURE_LOG`, `SPEC_VIOLATION_LOG`, `TESTING_LOG`) | **Unified 18-Micro-Thread Macro Thread** `antigravity/<project>-build-log` via `/update-build-log` (`store.sqlite` -> 1-way `absorb_micro_to_tdai`) | `threads_micro_read(slug="<project>-build-log", name="micro/<doc>")` + `tdai_recall` |
| `visual/runtime-state.png` + `VISUAL_CHECKPOINTS_LOG.md` | Tracked in Git at `visual/<UNIQUE-TOKEN>.png` + `visual/runtime-state.png` + `VISUAL_CHECKPOINTS_LOG.md` **AND** logged as `## VC-{N}` in `micro/visual-checkpoints-log` | `sha256sum visual/<UNIQUE-TOKEN>.png` matches `VISUAL_CHECKPOINTS_LOG.md` and `VC-{N}` |
| `CHECKPOINT_MANIFEST.md` | Tracked in Git at `<repo>/CHECKPOINT_MANIFEST.md` (token, UTC timestamp, tracked file count, visual SHA-16, verified state, honest gaps) | Committed inside `<UNIQUE-TOKEN>` |
| `chattr +i` Mode A full-tree immutability | **Git Cryptographic Object Immutability** (annotated tag `<UNIQUE-TOKEN>` + append-only `main` history + PreToolUse `GIT_HOOK_TAMPER_REFUSED` / `GIT_HOOK_BYPASS_REFUSED` + Hydrogen-High pre-commit receipt `.git/example-project-review-receipts/<bundle_sha>.json`) | `git tag -v` / `git rev-parse <UNIQUE-TOKEN>^{commit}` — history is append-only; never rebase or force-delete milestone tags |
| Git History <-> Brain 1 Memory | **Git-to-TencentDB Worktree & Codebase Graph** (`agy-checkpoint sync-graph --codegraph`): writes `docs/git_worktree_graph.json`, indexes local AST via `@colbymchenry/codegraph`, upserts `git-worktree-graph:<project>` in TencentDB `:8420` + FTS5, and updates `[AGY-CANVAS]` Mermaid DAG | `tdai_kb_lookup(query="git-worktree-graph:<project>")` + `agy-checkpoint status --repo <repo>` |

---

## 2. Anti-Slop Commit Law (Zero Random Commits)

1. **Commits Happen ONLY at Real Checkpoints / Verified Milestones:**
   - **NEVER** create 50–256 micro-slop commits (`"wip"`, `"fix typo"`, `"update"`, `"try again"`, `"temp"`, `"save"`).
   - Work, test, debug, and visually verify on the working tree (or an isolated subagent `share`/`branch` worktree) FIRST; commit **once** per verified milestone or operator-requested checkpoint (`baseline`, `70pct-functional-e2`, `wave-complete`, `pending-ship-approval`, `ship-verified`).
2. **Mandatory Semantic Token Grammar (`<Project>-<VersionOrWave>-<Milestone>-<State>`):**
   - **ZERO SPACES, ZERO HEX SLOP, ZERO SINGLE-WORD TOKENS** (enforced mechanically by `agy-checkpoint` `validate_token()` and `.githooks/commit-msg`).
   - Good tokens:
     - `example_appVision-v4-WorkingBaselinePostHandover`
     - `example_appVision-v4-E2-70PctFunctional-Stage2ReplayBaseline`
     - `example_appVision-v4-W9-PendingShipApproval`
     - `EpochSeal-v5.1-DeepBwrap-10of10-Verified`
3. **Append-Only History Law:**
   - Never `git commit --amend` a tagged checkpoint, never `git rebase` published/tagged history, and never pass `--no-verify` (`GIT_HOOK_BYPASS_REFUSED`). If a checkpoint has a flaw, fix forward and seal the next semantic checkpoint token so `git diff <Token-A>..<Token-B>` always works cleanly.

---

## 3. Mandatory 6-Step Execution Protocol (Every Checkpoint)

### STEP 1 — Verify Live Runtime & Working-Tree Cleanliness First
1. Run the project's mechanical firewall, test suite, and bounded evaluators (`EXIT=0` — or explicitly record exact partial metrics when saving an intentional mid-build baseline such as `70PctFunctional`).
2. Inspect `git -C <repo> status --porcelain`:
   - Ensure `.gitignore` excludes transient caches (`__pycache__/`, `node_modules/`, `.codegraph/`, `*.log`, `*.sqlite-wal`, `.env*`).
   - Verify no unintended untracked scratch junk or orphaned unstaged deletions remain unaddressed.

### STEP 2 — Capture the Mandatory Live Visual Runtime Artifact
- **Every checkpoint carries a live runtime PNG** (`visual/<UNIQUE-TOKEN>.png` + `visual/runtime-state.png`):
  - For chart/UI/web projects: capture the real visible rendered surface (e.g. visible `[CanvasApp](sidecar://canvas-app/canvas-app/)` Stage-1/Stage-2 PNG, browser/UI screenshot) and inspect it via `read_file` (`Visual-Pixels-Before-Claims` law).
  - For pure CLI/daemon/harness projects: capture the live container terminal / dashboard / health verification render.
- A checkpoint without its live runtime visual PNG is **INCOMPLETE**.

### STEP 3 — Prepare Pre-Commit Review Brief (For Hydrogen-High Gated Repos)
- If `<repo>/.githooks/review_commit_hydrogen_high.py` is active, write `<repo>/.example-project-review/COMMIT_BRIEF.md` (`>= 200` chars, plain prose without raw JSON `{}` braces that could confuse JSON extraction) containing all 4 required sections:
  1. `## Milestone Token`
  2. `## Blueprint Sections`
  3. `## What Was Accomplished`
  4. `## Verification` (verbatim commands, exit codes, SHAs, and **Honest Gaps**)

### STEP 4 — Execute `agy-checkpoint commit` (Atomic Commit + Annotated Tag + Secret Scan + TencentDB Graph Sync)
```bash
agy-checkpoint commit <UNIQUE-TOKEN> \
  --repo ~/.antigravity-agi/data/repos/<project-slug> \
  --summary "<concise milestone achievement and state>" \
  --visual /abs/path/to/live-runtime-capture.png \
  --session-id "<this-conversation-id>"
```
What `agy-checkpoint` executes automatically:
1. Validates `<UNIQUE-TOKEN>` (rejects spaces, slop words, and hex strings).
2. Scans all modified/new files for leaked secrets (`sk-`, `ghp_`, `AKIA`, `AIza`, private keys) **before** `git add`.
3. Copies `--visual` to `visual/<UNIQUE-TOKEN>.png` and `visual/runtime-state.png`, computes `sha256`, and appends rows to `VISUAL_CHECKPOINTS_LOG.md` and `CHECKPOINT_MANIFEST.md`.
4. Runs `git commit -m "checkpoint(<UNIQUE-TOKEN>): <summary>"` (executing `.githooks/pre-commit` + `.githooks/commit-msg` with zero bypasses) and creates annotated tag `<UNIQUE-TOKEN>`.
5. Builds the complete **Git Worktree + Branch + Tag + Commit DAG + Review Receipt + Visual SHA Graph** and syncs it directly to **TencentDB (`:8420` `git-worktree-graph:<project-slug>` + FTS5 + `[AGY-CANVAS]` Mermaid DAG)**.

### STEP 5 — Refresh Deep CodeGraph & Repo Graph Manifest (`sync-graph --codegraph --write-doc`)
When closing a major wave or preparing for ship approval, also refresh the local `@colbymchenry/codegraph` AST symbol/edge stats and write the human/tool-inspectable `docs/git_worktree_graph.json`:
```bash
agy-checkpoint sync-graph \
  --repo ~/.antigravity-agi/data/repos/<project-slug> \
  --write-doc \
  --codegraph \
  --session-id "<this-conversation-id>"
```

### STEP 6 — Sync Build Log (`/update-build-log`) & Verify Restore Gate
1. Update `antigravity/<project-slug>-build-log` (`VC-{N}` in `micro/visual-checkpoints-log`, `micro/build-state` SHA chain, `micro/current-state` — staged in `tdai_store_fact` if Threads is unprompted, or flushed across all 18 micro-threads when authorized).
2. Run the **Done-When Verification Gate**:
   ```bash
   agy-checkpoint status --repo ~/.antigravity-agi/data/repos/<project-slug>
   # Assert: "ok": true, "dirtyCount": 0, tag <UNIQUE-TOKEN> present, hasVisualCheckpoint: true, hasTdaiGraph: true
   mkdir -p /tmp/cp_verify && git -C ~/.antigravity-agi/data/repos/<project-slug> archive <UNIQUE-TOKEN> visual/<UNIQUE-TOKEN>.png | tar -x -C /tmp/cp_verify
   ```
3. Push to GitHub remote (`git push origin main --tags`) when `origin` and `gh auth status` are configured and authorized; if remote auth is expired/unconfigured, report the exact 1-line `gh auth login` + `git push` command in `WHAT'S NEEDED FROM THE OPERATOR`.

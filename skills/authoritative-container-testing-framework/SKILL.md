---
name: authoritative-container-testing-framework
description: Authoritative Container Testing Framework v3.4 for Google Antigravity — closed-loop, signed tree-SHA-gated, 19-lock headed bwrap testing, 1-command ct_scaffold.py onboarding, Universal Full-Stack Layered Testing Matrix (L0..L7), True Live-Agent Interactive Piloting, Aged-Scale Seeding (Lock 17), Hook-Injection Stdout Archival & Lint (Lock 18), Mechanical PHASE_Z2 Signed Hot-Seat Receipt + /proc/cwd Fresh-PID Gate (Lock 19), and unified goal_closure_ledger.py + dual-Hydrogen adversarial sign-off pipeline. Scope: L5 bwrap container rig is ONLY for agent/harness/plugin/hook/MCP/workflow runtimes; L0..L4 + L6 + L7 hotseat_probe_runner.py apply to EVERY project (plugin, mcp, app, library).
---

# Authoritative Container Testing Framework (`v3.4` — 19 Mechanical Locks & Plug-and-Play Project Onboarding)

> **Core Law:** No plugin/hook/harness change may deploy to the live host until a single exact **`tree_sha256`** passes all mechanical release-gate stamps in **`goal_closure_ledger.py`** / **`testing_lifecycle_ledger.py`**:
> 1. **Phase A (Anti-Regression + Locks 6 & 8):** Track A verbatim incident replay + full-repo & sibling test census + AST `TEST_EROSION_GUARD` (`0` deleted tests, `0` reduced asserts, `0` skips) + root-to-entrypoint CLI/MCP reachability (`0` dead orphans) + `0` leaked PIDs.
> 2. **Phase B (True Live-Agent Container Piloting + Locks 1–5, 7, 11, 13–18):** Headed `agy` CLI (`gemini-4-hydrogen-medium`) inside 5-lock `bwrap` piloted via natural multi-turn operator chat messages (**ZERO headless hook-importing scripts inside container Bash turns; ZERO puppet prompts; harness-side Lock-5 `:8090` fault injection; `>=1` sustained multi-turn build; `>=1` Lock 17 aged-scale state seed for stateful/continuity plugins**), pre-turn baseline delta `> 0`, `PARTIAL_PASS` hard `exit 1`, Lock 15 consumer `.md` readability lint, Lock 18 live hook-injection stdout archive & lint (`0` `Only structure shown`, `0` `- [P:ope` mid-tag cuts, `0` `>10KB` `PreToolUse` `deny` payloads), Lock 16 judge holdout calibration, 500-turn scale stress (`p99 <= 50%`), AST coverage, SQLite health (`0` hook errors), and zero host drift.
> 3. **Phase C1 (Ledger-Spawned Persistent External Hydrogen Judge + Locks 9, 15, 18):** Independent read-only **Gemini 4 Hydrogen** auditor invoked from an immutable hashed template, tracking `defect_ledger` across rounds with transcript forensics (`--transcript`, tool-call floor, `mtime >= last_edit_ts`, verbatim inspection of archived consumer `.md` + `hook_injections/`, `0` open defects → `READY`). **If `NOT_READY`, FSM hard-resets to Phase A.**
> 4. **Phase C2 (Fresh Zero-Context Hydrogen Final Sign-Off + Locks 9, 15, 18):** A **brand-new** Hydrogen auditor (`auditor_id != C1`) audits verbatim Goal Prompt + Blueprint + diff + receipts + archived consumer `.md` + `hook_injections/` + anti-theater (`scope_ok=true, anti_theater_ok=true` → `PHASE_Z_DEPLOY_UNLOCKED`). **Any edit changes `tree_sha256` and invalidates all downstream stamps.**
> 5. **Phase Z1 -> Z2 (Gated Deploy + Mechanical Live Hot-Seat + Locks 10 & 19):** `deploy.sh --release-gate` enforces repo-wide manifest hash + 3-way host-clobber guard + Desktop `2.36.0` MCP/sidecar reload, followed immediately by **`hotseat_probe_runner.py`** (emitting HMAC-signed `hotseat_receipt.json`) and **`stamp-phase-z2 --hotseat-receipt --deploy-ts`** (requiring `fresh >= 1` via `/proc/<pid>/cwd`, `stale == 0`, `artifact.mtime >= deploy_ts`, `error_log_delta == 0`, dual-actor parity, clean git → `PHASE_Z2_LIVE_VERIFIED`).

> **Scope Boundary (Anti-Castration Law):** `L5` `bwrap` CLI containers are STRICTLY for **agent/harness/plugin/hook/MCP/workflow runtimes**. Pure domain codebases (`app`, `library`: Plutus/Pinebox market engines, web frontends, video pipelines, math/data libraries) use `ct_scaffold.py --kind app|library` (`L0..L4` + `L6` + `L7` `hotseat_probe_runner.py`) without `bwrap`.

---

## 1. The 5 Container Isolation Locks + Release-Gate FSM (`v3.0`)

| Lock / Gate | Exact Code Anchor | What It Mechanically Enforces |
| :--- | :--- | :--- |
| **Lock 1 — Standalone AST Isolation** | `tools/agy-container-test/validate_standalone_plugin.py`, `core.mjs` | Refuses boot if standalone plugin imports `antigravity-swe-core`, contains forbidden prefix drift, or misses manifests. |
| **Lock 2 — Full Live Host-Plugin Mirror** | `core.mjs` (`mirror_host_plugins=true`) | Mirrors every live plugin in `~/.gemini/config/plugins/` read-only alongside the candidate + companion plugin so cross-plugin collisions surface inside `bwrap`. |
| **Lock 3 — Auto Host-Schema MCP Doubles** | `tools/agy-container-test/schema_mock_mcp.py`, `core.mjs` | Generates sandbox MCP servers directly from `~/.gemini/antigravity/mcp/<server>/*.json` (emitting valid `zlib/struct` 1×1 PNGs on `shot`/`screenshot`) so `PreToolUse -> MCP -> PostToolUse -> Stop` run 100% live. |
| **Lock 4 — Plain-English SQLite Ledger + Health Gate** | `scripts/ct_jesl_workflow.py` (`audit_sqlite_health_and_emit_plain_receipts`) | Emits verbatim `<container>_plain_receipts.md` from `sttgf_evidence.sqlite` + `verify_gate.sqlite`. Hard-FAILS on non-empty `*_hook_errors.log`, silent `STAGE2_HYDROGEN_HIGH + SKIPPED`, coverage `< min_coverage_pct`, or host SHA-256 drift. |
| **Lock 5 — Host `:8090` Fault Proxy + Zombie Reaper** | `tools/agy-container-test/systemone_fault_proxy.py`, `core.mjs`, `ct_jesl_workflow.py` | Intercepts `AGY_SYSTEMONE_URL` via ephemeral loopback proxy armed **transparently from the runner harness** (`prompt.fault_proxy`). Terminates proxy + runs self-safe `/proc` reaper on `stop` (`LEAKED_AGY_CT_PROCS == 0`). |
| **Release-Gate FSM (`tree_sha256`)** | `tools/agy-container-test/testing_lifecycle_ledger.py` | Monotonic HMAC-signed FSM (`PHASE_A -> PHASE_B -> PHASE_C1 -> PHASE_C2 -> PHASE_Z -> PHASE_Z2`). Any 1-byte edit changes `tree_sha256` and invalidates all downstream stamps. |

---

## 1b. Universal Full-Stack Layered Testing Matrix (Lock 12 — Mandatory Pre-Run Contract)

Every implementation plan, spec, or blueprint MUST pre-declare a concrete **`L0..L7`** matrix (`Specific Tests / Commands / Faults` | `Success Criteria` | `Failure Criteria (Hard Block)` | `Artifact / Evidence Seam`). Run `ct_scaffold.py init` to auto-generate `testing/TESTING_MATRIX_TEMPLATE.md`:

| Layer | Mandatory Verification Scope |
| :--- | :--- |
| **L0 · Static, Provenance & Scope Isolation** | AST zero cross-plugin imports (Lock 1), upstream provenance SHA locks, banned-scope absence, MCP schema lint, zero duplicate source trees. |
| **L1 · Wire Protocol, Guardrails & Judge Calibration** | Hook stdin/stdout caps (`<=10,000B` `PreToolUse` `deny`), zero-HTTP hot-path latency (`p95`), **adversarial false-positive negative controls** (benign prose, backtick-quoted tokens, `#L<line>` source citations, dead `/tmp/` state rows), and Lock 16 **realistic messy-human holdout sweep** (compound/frustrated multi-sentence prompts + unrelated negation words + slash commands vs explicit negation/questions/quotes) on every `:8090`/LLM card (preferring orthogonal `choice` clauses over overloaded multi-constraint `noul`s). |
| **L2 · Core Subsystem & CLI/API Completeness** | 100% of exported CLI verbs / MCP tools / DB indexes exercised organically (Lock 6 — zero dead orphans), positive controls returning `>0`. |
| **L3 · Cross-Layer Integration, Curation & Fault Injection** | Organic end-to-end dataflow, **`>=1` chained failure-recovery transition loop** (`succeed -> fail intermediate gate -> recover on next monotonic version -> seal/close`, never isolated single-step tests alone), real multi-row backlog drain (`>=24` rows), grounding rejections, `:8090`/downstream outage fallbacks, concurrency locks, and **zero-host-DB-poison isolation** (`AGY_CT_SANDBOX=1`, per-test `AGY_STATE_DIR`, scrubbed `ANTIGRAVITY_CONVERSATION_ID`, post-suite host DB delta `== 0`). (Direct Python hook/runner unit tests live HERE in `L1..L4`, NEVER inside `L5` Bash turns!) |
| **L4 · Anti-Regression, Continuity & Scale Stress** | Full-repo & sibling test census + Lock 8 AST `TEST_EROSION_GUARD`, multi-compaction continuity, Lock 11 realistic-scale latency stress (`500`-turn / `15K`-step at `p99 <= 50%` timeout). |
| **L5 · True Live-Agent Interactive Piloting in `bwrap`** | Multi-card headed `agy` CLI execution inside full-plugin-mirror `bwrap` (Locks 2–5, 7, 13–18): **ZERO** headless hook scripts, **ZERO** puppet prompts, harness-side Lock-5 fault injection, `>=1` sustained multi-turn build, **Lock 17 aged-scale state seed**, **Lock 15 `.md` lint**, **Lock 18 hook-injection stdout lint**, `PARTIAL_PASS` = `exit 1`, `0 B` hook errors, `0` leaked PIDs, `host_invariance_ok == true`. |
| **L6 · Dual Independent Zero-Trust Audits (`C1` + `C2`)** | Ledger-spawned persistent `C1` (`0` open defects -> `READY`) + fresh zero-context `C2` (`auditor_id != C1`, `scope_ok=true`, `anti_theater_ok=true`, verbatim consumer `.md` + `hook_injections/` audit -> `PHASE_Z_DEPLOY_UNLOCKED`). |
| **L7 · Mechanical Live Host Hot-Seat (`Lock 19`)** | `deploy.sh --release-gate` + Desktop `2.36.0` MCP/sidecar recycle + **`hotseat_probe_runner.py`** (SHA parity, `fresh >= 1` PIDs via `/proc/<pid>/cwd`, `stale == 0`, `error_log_delta == 0`, positive/negative/isolation probes, fresh visual PNG `mtime >= deploy_ts`, dual-actor Hydrogen subagent transcript) + **`stamp-phase-z2 --hotseat-receipt --deploy-ts`** -> `PHASE_Z2_LIVE_VERIFIED`. |

---

## 1c. Anti-Theater, Consumer-Reality & Mechanical Hot-Seat Locks (Locks 13–19)

| Lock | Mechanical Enforcer | What It Hard-Blocks |
| :--- | :--- | :--- |
| **Lock 13 — `NO_HEADLESS_HOOK_SCRIPT_IN_BWRAP`** | `mint_ct_jesl_cards.py` (`HEADLESS_HOOK_IMPORT_RE`, zero escape hatch) | Hard-refuses (`EXIT=2`) any `L5` card importing/calling target hook modules inside Bash turns. Direct Python hook calls belong in `L1..L4` pytest. |
| **Lock 14 — `LIVE_AGENT_INTERACTIVE_PILOT_AND_LOAD_LAW`** | `mint_ct_jesl_cards.py` (1–8 turns/card, universal `PUPPET_PROMPT_RE`, sustained `>=3`-turn check) | Hard-refuses puppet prompts and agent-side fault-proxy arming on ALL `L5` cards; mandates natural operator chat piloting under realistic load. |
| **Lock 15 — `CONSUMER_ARTIFACT_ARCHIVE_AND_READABILITY_GATE`** | `ct_jesl_workflow.py` (`export_container_consumer_artifacts`) | Archives container `.md` files pre-teardown and hard-fails (`CONSUMER_ARTIFACT_SLOP_FAIL`) on `[row=...|step=...|`, `[CURATION FALLBACK]`, `[EXTRACT |`, `tool call denied`, empty spillover, or stranded `pending > 0`. |
| **Lock 16 — `JUDGE_CONTEXT_AND_REALISTIC_HUMAN_CALIBRATION_GATE`** | `L1/L3` holdout sweep + C1/C2 audit | Any `:8090`/LLM filter/intent card MUST pass macro context AND a labeled realistic-human holdout sweep (clean + compound/frustrated multi-sentence + unrelated negation + slash commands vs explicit negation, questions, quoted chat, unrelated tasks) with clear probability margin — never toy 3-word synthetic prompts alone. Prefer orthogonal `choice` questions over sentiment-sensitive multi-constraint `noul`s. |
| **Lock 17 — `AGED_SCALE_AND_WAKEUP_SEED_LOCK`** *(v3.4)* | `mint_ct_jesl_cards.py` + `ct_jesl_workflow.py` (`_apply_aged_state_seed`) | Stateful/continuity decks MUST include `>=1` card with `aged_state_seed` (`checkpoint_min_kb >= 16` or `history_rows >= 200` or `seed_files >= 1`) seeded from the harness side (input fixtures only; evidence/pass forging remains banned). Eliminates `2 KB` toy-session false greens. |
| **Lock 18 — `HOOK_INJECTION_STDOUT_ARCHIVE_AND_LINT_LOCK`** *(v3.4)* | `ct_jesl_workflow.py` (`archive_and_lint_hook_injections`) + `stamp-phase-b` | Archives `last-wakeup-full.md` + transcript wakeup & `PreToolUse` `deny` payloads into `<container>_artifacts/hook_injections/` and hard-fails (`HOOK_INJECTION_SLOP_FAIL`) on `Only structure shown`, truncated `- [P:<tag>` pins, raw `[row=...|step=...|` tuples, or `PreToolUse` `deny` `> 10,000` chars. |
| **Lock 19 — `MECHANICAL_PHASE_Z2_HOTSEAT_RECEIPT_AND_FRESH_PID_LOCK`** *(v3.4)* | `goal_closure_ledger.py` + `testing_lifecycle_ledger.py` + `hotseat_probe_runner.py` | Fixes `check_stale_processes` with `/proc/<pid>/cwd` matching (catching `node main.mjs`) and `require_running=True` (`0` matches = `EXPECTED_PROCESS_NOT_RUNNING`). `stamp-phase-z2` hard-requires HMAC-signed `--hotseat-receipt`, `--deploy-ts`, `artifact.mtime >= deploy_ts`, `error_log_delta == 0`, and clean git (`--allow-non-daemon` explicit for pure hooks/libraries). |

---

## 2. Three-Command Drop-In Onboarding (Works on ANY Project)

```bash
# 1. Scaffold standardized testing/ kit once per repo (plugin | mcp | app | library)
python3 /home/leviathan/JARVIS_WORKSPACE/Antigravity/tools/agy-container-test/ct_scaffold.py init \
  --project <slug> --repo /path/to/repo --kind <plugin|mcp|app|library> \
  --plugin-name <plugin-slug> --daemon-entrypoint <deployed-entrypoint> --mcp-plugin <plugin-slug>

# 2. Run L0..L4 + L5 headed bwrap pilot (plugins only; enforces Locks 1-5, 7, 13-18)
/path/to/repo/testing/run_all_layers.sh l0-l4
/path/to/repo/testing/run_all_layers.sh l5 <active-conversation-uuid>

# 3. After C1+C2 unlock PHASE_Z and deploy.sh --release-gate finishes, run mechanical L7 hot-seat -> PHASE_Z2
DEPLOY_TS=$(date +%s)
/path/to/repo/testing/run_all_layers.sh l7 "$DEPLOY_TS" <conv-id> <subagent-transcript> <subagent-id>
/path/to/repo/testing/run_all_layers.sh stamp-z2 "$DEPLOY_TS"
```

### Direct CLI Anchors
- **Scaffolder:** `/home/leviathan/JARVIS_WORKSPACE/Antigravity/tools/agy-container-test/ct_scaffold.py`
- **Deck Minter (Locks 13, 14, 17):** `~/.gemini/config/skills/authoritative-container-testing-framework/scripts/mint_ct_jesl_cards.py`
- **Headed `bwrap` Runner (Locks 1–5, 7, 15, 18):** `~/.gemini/config/skills/authoritative-container-testing-framework/scripts/ct_jesl_workflow.py`
- **Declarative L7 Hot-Seat Runner (Lock 19):** `/home/leviathan/JARVIS_WORKSPACE/Antigravity/tools/agy-container-test/hotseat_probe_runner.py`
- **Release-Gate & Closure Ledger (Locks 6–10, 19):** `/home/leviathan/JARVIS_WORKSPACE/Antigravity/tools/agy-container-test/testing_lifecycle_ledger.py` & `goal_closure_ledger.py`

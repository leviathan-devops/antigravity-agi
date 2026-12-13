---
name: theatricality-audit
description: Reject-only mechanical theatricality audit gate (Lock 20) that builds a fresh Graphify codebase graph + Python/TS AST reachability map and audits any repo, spec, report, or completion claim for dead modules, unwired test-only engines, regex/alias sticker-swaps, silent exception swallows, choke-straw truncations, runtime zero-execution, and Key-2 System One (:8090) spec contradictions. Use BEFORE any "done/built/wired/shipped" claim or release-gate unlock. Zero pass tokens — strictly REJECTED (exit 2) or ZERO_REJECTIONS_DETECTED (exit 0).
---

# Theatricality Audit — Reject-Only Mechanical Anti-Fraud Gate (Lock 20)

> Generalized from DomainApp V4 `reality_gate.py` + `detect-theatrical-code.sh` and wired into `goal_closure_ledger.py` / `testing_lifecycle_ledger.py` as **Lock 20**.

## The Immutable Reject-Only Law

```
THIS GATE HAS NO PASSES.
- EXIT 2 -> THEATRICALITY_REJECTED       (1+ mechanical or grounded spec-vs-graph rejections fired)
- EXIT 2 -> THEATRICALITY_GATE_UNAVAILABLE (fail-closed: graphify failed, spec missing, or :8090 down)
- EXIT 0 -> ZERO_REJECTIONS_DETECTED     (strictly: no rejection rule fired on this tree_sha256)
```

- **NEVER declare a build "passed" or "verified" from this tool alone.** A clean run means only that zero theatricality traps fired; live end-to-end verification (L5 container + L7 hot-seat) is still mandatory.
- **NEVER bypass or downgrade a rejection** by renaming labels, adding mocks, or passing `--key1-only` for a production release gate (`verify_theatricality_receipt` refuses `--key1-only` by default!).

---

## When to Invoke (Mandatory)

1. **Before claiming ANY feature, fork, integration, refactor, or bugfix is complete** — especially when a spec mandates a specific engine (System One `:8090`, LLM/Hydrogen subagent, upstream fork, database, MCP tool, or hook).
2. **Before unlocking `PHASE_Z_DEPLOY_UNLOCKED` / `GOAL_CLOSURE_VERIFIED`** via `testing_lifecycle_ledger.py` (**Lock 20**).
3. **Whenever auditing a report, blueprint claim, or another agent's "built & verified" claim** (`--claim <report.md>`).
4. **Immediately after porting/vendoring upstream code (`PROVENANCE.json`)** to prove upstream files actually execute in production instead of rotting as dead files on disk.

---

## Exact Command Reference

Global CLI symlink: `~/.local/bin/theatricality-gate` -> `~/.antigravity-agi/data/tools/agy-container-test/theatricality_gate.py`

### 1. Standard Two-Key Audit (Fresh Graphify + Key 1 `TR-01..TR-16` + Key 2 `:8090`)
```bash
theatricality-gate \
  --repo /abs/path/to/repo \
  --src /abs/path/to/repo/src_or_plugins \
  --spec /abs/path/to/goal_or_blueprint.md \
  --original-goal /abs/path/to/verbatim_operator_goal.md \
  --state-dir /abs/path/to/live/state \
  --claim /abs/path/to/report_or_draft.md \
  --strict-swallows \
  --out /abs/path/to/repo/testing/.theatricality_receipt.json
```

### 2. Stamp Lock 20 Into Release-Gate Ledger (or via `testing/run_all_layers.sh l6-theatricality <spec.md>`)
```bash
LEDGER_CLI="~/.antigravity-agi/data/tools/agy-container-test/testing_lifecycle_ledger.py"

python3 "$LEDGER_CLI" stamp-theatricality-gate \
  --ledger testing/.testing_lifecycle_ledger.json \
  --src plugins \
  --receipt testing/.theatricality_receipt.json

python3 "$LEDGER_CLI" verify-release-gate \
  --ledger testing/.testing_lifecycle_ledger.json \
  --src plugins \
  --require-theatricality
```

---

## The 16 Deterministic Key-1 Rejectors (`TR-01 .. TR-16`) + Key 2 (`:8090`)

| Rule ID | Fraud Class Caught | Mechanical Trigger |
| :--- | :--- | :--- |
| **`TR-01`** `DEAD_MODULE_THEATER` | Vendored/forked files dumped on disk with `0` production callers (`PROVENANCE.json` checkbox theater). | Builds fresh `graphify-out/graph.json` (`nodes`+`edges` consumed in reachability) + transitive import/subprocess/sidecar reachability from registered manifests (`hooks.json`, `mcp_config.json`, `sidecar.json`, `package.json`, `pyproject.toml`, `*.service`). Rejects ANY unreached/corrupt `PROVENANCE.json` file AND independently checks non-`PROVENANCE` dead source files (`> max-dead-pct`). |
| **`TR-02`** `TEST_ONLY_ENGINE_ORPHAN` | "Car sold without an engine" — core callback/synthesizer/prompt/pub-sub `.subscribe()` wired ONLY in tests. | Any engine callback parameter (`*Synthesizer`, `*Judge`, `*Curator`, `*Kernel`, `*Subagent`, etc.), `.subscribe()`, or conditional prompt `.txt` with **`test_callers > 0` AND `prod_callers == 0`** (comment-stripped). |
| **`TR-03`** `DEAD_PRODUCER_OR_CHOKE` | Unconsumed produced queues/fields OR silent truncation choke straw discarding `> 75%` of produced data. | (a) Emitted `candidate*`/`*Queue`/`*Candidates` with `0` downstream prod consumers; (b) `max_bytes`/`budget_chars` cap discarding `>= 75%` of live produced artifact bytes. |
| **`TR-04`** `STICKER_SWAP_ENGINE_SUB` | "Make it look like X, actually Y" — distinct commands aliased to one branch OR regex substituted for mandated LLM/System One engine. | (a) Multi-verb collapse (`if cmd === "dream" \|\| cmd === "distill"`); (b) Module branded `hydrogen`/`paragon`/`systemone`/`curator`/`llm`/`judge` with `0` live inference edges (direct or 1-hop called local import) and `>= 5` regex patterns. |
| **`TR-05`** `SILENT_SWALLOW_OR_STUB` | Hiding failures behind `except: pass` / `catch {}` or unconditional `{ok: true}` stubs. | Multi-language Python AST + TS/JS scan for silent broad catches (`--strict-swallows`) and unconditional always-true/non-blocking stub returns in BOTH Python and TS/JS. |
| **`TR-06`** `RUNTIME_ZERO_EXECUTION` | Code compiles & unit tests pass, yet live DBs/logs prove feature never ran or collapsed to fallback defaults. | Audits `--state-dir` SQLite DBs, JSONL journals, and live session artifacts for `0`-execution claimed layers, `100%` hardcoded fallback columns (`agentId`, `tool_name='generic'`), or `100%` empty required checkpoint sections. |
| **`TR-07`** `CLAIM_VS_GRAPH_DIFF` | Reports/dossiers claiming `N/N` live/integrated modules when Graphify proves `< N` execute. | Extracts numeric parity claims from `--claim` and diffs directly against Key-1 reachability counts. |
| **`TR-08`** `UNWIRED_SPEC_CLAUSE` | Spec/goal mandates named prompts/engines or `N/N` upstream integration that never connects to production roots. | Extracts imperative mandates across the full `--spec` and checks every named `.txt`/artifact and `N/N` count against production-reachable nodes. |
| **`TR-09`** `LIGHT_SWITCH_AND_HEALTH_PING` | Health-ping-only fake synthesis (EpochSeal `TH-08`), bus/context wired only to `SessionStart`/probes with `0` enforcement callers (Semantica `TH-07`), or unconsumed audit `"reject"` prose (DomainApp `TH-04`). | Rejects engine modules calling only `/health`/`/ping`, exported `judge_context`/`AGY_*_WORKSPACE_ROOT` with `0` enforcement-module callers, and Python functions appending `"reject"` to audit lists with `0` control-flow effect. |
| **`TR-10`** `ARMED_GATE_OVERRIDE_OR_FORGED_GREEN` | Armed judge suppressed by `stage1_verified` shortcut (Semantica `TH-02`), forged `{"green":true}` / `outcome:"complete"` fallbacks (Factory `TH-09`/`F3`), deleted-registry fail-open (Semantica `V-04`), or hardcoded `DISABLED_OPT_IN=True` (Factory `TH-12`). | Rejects synthetic green-forging fallbacks, stage-1 armed-judge skip returns, fail-open missing-registry returns, and `DISABLED_OPT_IN=True`/`warn_only=True` alongside armed calibration JSONs. |
| **`TR-11`** `SELF_DEFEATING_CONTRACT_LANDMINES` | JS `\Z` anchor bug (EpochSeal `ES-FAIL-05`), `console.log`+`process.exit` >8KB pipe truncation (`CT-07`), `.tmp.{pid}` thread race (Semantica `F-05`), `edit_file` missing `Edits[]` bypass (Semantica `Bug #7`), live SQLite schema drift (`kb_cards.slug`, Semantica `V-08`), or trigger `>` endpoint cap (EpochSeal `TH-17`). | Scans production code for all 6 cross-language/concurrency/security landmines AND cross-checks SQL `SELECT` columns directly against live `PRAGMA table_info()` in `--state-dir`. |
| **`TR-12`** `TEST_AND_MANIFEST_THEATER` | Typo assertion keys like `expect_reason_substr` silently ignored (Semantica `TH-03`), `echo TODO` / unpaired `COUNT==0` vacuum probes (EpochSeal `TH-15`/`TH-16`), 0-assert tests, and fake `CREATE TABLE` test schemas diverging from live host DBs (Semantica `TH-08`). | Validates all `expect_*` keys in test/replay/hotseat manifests, rejects placeholder/unpaired-zero probes, AST-rejects 0-assert Python tests, and diffs `CREATE TABLE` in `tests/` against live `--state-dir` SQLite schemas. |
| **`TR-13`** `HEADLESS_OR_DAEMON_SUBSTITUTION` | Single-line `agy --print` / `-p` scripting substituted for native plugin subagents (`agents/*.md` + `agy acp --stdio --agent`), 1-hop wrappers running banned `omp --print` under headed mandates (Factory `TH-06`), daemon probes masquerading as desktop GUIs (Factory `TH-07`), or `hotseat_manifest.json` probing nonexistent daemon entrypoints (`server.mjs` vs `main.mjs`, EpochSeal `TH-13`). | Rejects `agy --print`/`-p` invocations inside agent/writer/curator/worker/dream/distill runners unconditionally (`TR-13_AGY_PRINT_SCRIPTING_SUBSTITUTION`), expands 1-hop wrapper targets to block headless CLI flags under headed specs, blocks daemon-as-GUI conflation patterns, and validates every `hotseat_manifest.json` daemon entrypoint exists. |
| **`TR-14`** `POST_UNLOCK_RELEASE_GATE_DRIFT` | Shipping/packaging on a stale `PHASE_Z` ledger after post-unlock commits (Semantica `TH-06`/`F-07`), or `deploy.sh` omitting `verify-release-gate` / `patch --fuzz=0` (Semantica `TH-04`/`V-10`). | Rejects `PACKAGE_AUDIT.md`/ship claims when repo ledger `current_tree_sha256 != live`, and rejects `deploy.sh`/`DEPLOY.sh` missing `verify-release-gate` or `--fuzz=0`. |
| **`TR-15`** `SPEC_LAUNDERING_AND_SLOP` | Derived plan dropping operator mandates (`video`, `headed`, `System One`, `Hydrogen`, named artifacts — DomainApp `ab4f11b3`), raw `[row=...]`/`[EXTRACT \|]`/hook-denial slop in consumer `.md` files (EpochSeal `TH-10`/`TH-11`), or `3/3 (100%)` oracle accuracy conflation (DomainApp `d42978aa`). | Diffs `--original-goal` vs `--spec`, lints live `durable-facts.md`/`MEMORY.md` in `--state-dir`, and rejects tiny-denominator `1..3/1..3 (100%)` accuracy conflation in `--claim`. |
| **`TR-16`** `HOOK_SIDE_DOOR_AND_SECURITY_PARITY` | `PreToolUse` shell fastpath (`pre_tool_fastpath.sh` / inline `case`) silently returning `{"decision":"allow"}` while dropping matched/handled tools like `invoke_subagent`/`send_message`, `PreToolUse` omitting `ripwire` or `send_message` parity (EpochSeal `TH-02` / `a3c0f48d`), HMAC `.key` with 0 PreToolUse tamper wall (Semantica `V-04`), or `\b` regex failing on `UPPER_SNAKE` enums (EpochSeal `ES-FAIL-04`). | Audits all `hooks.json` `PreToolUse` schemas (both `hooks` and top-level plugin keys) for `FASTPATH_SHELL_TOOL_DROP` and `ripwire`/`send_message` parity, verifies HMAC `.key` files are referenced by tamper-wall hooks, and flags un-normalized `\bUPPER_ENUM\b` regexes. |
| **`KEY-2`** `SYSTEMONE_SPEC_CONTRADICTION` | Semantic scope-shrinkage, proxy theater, or spec betrayal across all 16 rules. | Feeds verbatim `--spec` clauses + compact grounded Key-1 `TR-01..TR-16` JSON to local System One (`:8090` `imajev-4b`, 4 `noul` questions). Fail-closed if `--spec` is missing/empty or `:8090` is unreachable; ANY `P(fraud) >= 0.55` -> **HARD REJECT (`EXIT 2`)**. |

---

## Mandatory Remediation Protocol When Rejected (`EXIT 2`)

1. **NEVER silence, whitelist, or weaken a rejection rule to force exit 0.**
2. Fix the actual engineering root cause (wire the engine into production, delete dead unrunnable baggage, raise the choke cap, split aliased commands into their real implementations, replace silent swallows with structured logging/fail-closed errors).
3. Re-run `theatricality-gate` on the exact live `tree_sha256` until `verdict == "ZERO_REJECTIONS_DETECTED" [EXIT=0]`.
4. Stamp Lock 20 into `testing/.testing_lifecycle_ledger.json` via `stamp-theatricality-gate`, then proceed to container/hot-seat verification.

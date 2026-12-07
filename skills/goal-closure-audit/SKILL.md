---
name: goal-closure-audit
description: >-
  Universal tamper-proof Goal & Blueprint Closure Gate for ANY Antigravity /goal run across
  any domain (plugins, web apps, APIs, trading/data engines, CLIs, skills). Uses the single
  unified goal_closure_ledger.py + goal_closure.sqlite engine to enforce Turn-1 hook auto-mint,
  independent C0 contract verification, root-to-entrypoint reachability, organic pre-turn-delta
  artifact proof, full-repo TEST_EROSION_GUARD, ledger-spawned C1/C2 judges with transcript
  forensics, 3-way host-clobber + stale-process freshness checks, and Stop-gated PHASE_Z2 live
  verification. Use at /goal start and before ANY completion or ship claim.
---

# Goal Closure Audit — Universal Tamper-Proof Blueprint-to-Artifact Gate

## 1. Unified Closure Lifecycle (11 Invariants — Zero Self-Attestation)
1. **Turn-1 Auto-Mint + C0 Contract Lock:** `PreInvocation` auto-registers `CONTRACT_PENDING` in protected `~/.gemini/config/state/goal_closure.sqlite` (keyed by `(repo_root_sha, goal_sha256)` + `session_ids[]` across compactions/forks). Compile `goal_contract.json` via deterministic parser and run `goal_closure_ledger.py run-judge --phase c0` to certify 100% coverage of verbatim Goal Prompt + Blueprint (`CONTRACT_LOCKED`).
2. **Root-to-Entrypoint Reachability (Lock 6):** Every exported CLI subcommand, MCP verb, hook handler, HTTP route, or UI control must trace from a live registered root (`hooks.json`, `mcp_config.json`, `sidecar.json`, router) with runtime invocation proof; `OPERATOR_CLI_ONLY` tags are valid only if explicit in verbatim Blueprint/Goal.
3. **Organic Pre-Turn Delta Proof (Lock 7):** Every asserted file/SQLite/HTTP/PNG artifact must show a strictly positive organic delta produced by live runtime execution (never pre-seeded by `setup_exec`, prompt-moved forge scripts, or callback mocks). `PARTIAL_PASS` is an automatic FAIL (`exit 1`).
4. **Full-Repo Census + `TEST_EROSION_GUARD` (Lock 8):** Auto-discover and run every test across target + sibling repos (`0` fails, `0` skips) and verify zero deleted tests, zero reduced AST assertions, and `executed >= baseline_HEAD`.
5. **Scale & Long-Session Stress (Lock 11):** Verify realistic-scale workload (500-turn / 15K-step transcript for hooks; realistic bar/request volume for domain engines) at `p99 <= 50%` of SLA/hook timeout.
6. **Ledger-Spawned C1 & C2 Judges + Transcript Forensics (Lock 9):** `goal_closure_ledger.py run-judge --phase c1|c2` invokes read-only external judges from an immutable hashed template (zero primary framing), verifies Step-0 template hash, freshness (`>= last_edit_ts`), real model tier, minimum independent tool-call floor, and deterministically re-checks every cited disk/DB receipt.
7. **Phase Z1 (Deploy) -> Phase Z2 (Live Verified) -> Stop Gate (Lock 10):** Deploy requires `PHASE_Z1_DEPLOY_UNLOCKED`, repo-wide manifest hash, and 3-way host-clobber check (`HOST_CONCURRENT_HOTFIX_CLOBBER_REFUSED` on unmerged out-of-band host edits). Immediately run `stamp-phase-z2` verifying live artifacts, `STALE_PROCESS_FRESHNESS_GATE` (`/proc/<pid>/stat` vs deployed `mtime`), negative-control `.md` writes, and clean `git status`. `Stop` blocks `GOAL_COMPLETE` until `verify-goal-closure` exits `0` (`GOAL_CLOSURE_VERIFIED`).

## 2. Escape Protocol (Never Fake Closure)
- Genuine external/host boundary -> emit `<!-- GOAL_BLOCKED: exact file:line, 3 routes tested, unblock condition -->` (marks `BLOCKED`, never `CLOSED`).
- Operator cancellation -> explicit user `/goal cancel` or out-of-band `paragon-ctl goal-close-override <conv_id>`.

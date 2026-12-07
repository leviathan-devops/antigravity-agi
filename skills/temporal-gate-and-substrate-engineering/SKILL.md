---
name: temporal-gate-and-substrate-engineering
description: >-
  Design and audit user-gated hook firewalls, ephemeral subagent model-override dispatchers,
  and cross-runtime integrations without limit=1 turn blindness, clock-TTL false blocks,
  regex intent regressions, active-model hallucinations, or host-vs-backend hook conflation.
  Use when designing or debugging PreToolUse/PreInvocation gates, authorization tickets,
  multi-message user directives, or multi-substrate integrations (Antigravity + TencentDB + Hydra).
---

# Temporal-Context Gate & Substrate Engineering Runbook

## 1. Fork-and-Integrate First (Assemble, Do Not Rebuild From Scratch)
1. Inspect the **official upstream repository** directly (verify commit SHA, directory structure, and code quality) before designing any integration.
2. Fork and integrate verified production-grade software intact; build from scratch **only** the missing adapters/bridges strictly required to realize the operator's target architecture.

## 2. Causal Ticket State Machine (Never `limit=1`, Never Wall-Clock TTL on Undispatched Work)
When an operator authorizes a scoped override (e.g., dispatching a specific model/effort, opening an intercom bridge, or approving a gated write) inside a multi-message burst:
1. **Ingest on every `USER_INPUT`:** Run System One Paragon (`:8090` `systemone_batch`) ONLY on the new message delta to classify:
   - `MINT_TICKET`: extract `{task_signature, target_model, target_effort, requested_count, verbatim_step, created_at}` -> insert `state = PENDING`.
   - `REVOKE_OR_SUPERSEDE`: transition matching `PENDING` tickets to `REVOKED`.
   - `NO_OP`: ordinary follow-up message (e.g. messages 3–7 of a 7-message burst) -> **leave all `PENDING` tickets untouched**.
2. **Match causally on `PreToolUse`:** Semantically match the candidate dispatch `(Role, Prompt)` against open `PENDING` tickets via `:8090`.
   - On match -> `PENDING -> CLAIMED` (decrement `remaining_count`; bind `child_conv_id` on `PostToolUse` -> `CONSUMED` when `remaining_count == 0`).
   - Unmatched subagents in the same turn remain governed by the default firewall (`flash` / Hydrogen).
3. **Expiry by causal closure only:** Never expire an undispatched `PENDING` ticket on a short wall-clock timer while its task/topic is still open. Transition `PENDING -> EXPIRED` only when the underlying task reaches terminal completion or `:8090` confirms the topic has been closed/abandoned across compactions.

## 3. Exact Active-Model Verification & Dispatch Routing
1. Never infer active model from `AGENTS.md` / `GEMINI.md` prose. Verify via latest `PLANNER_RESPONSE.model` in the conversation's `transcript.jsonl`.
2. `invoke_subagent(Model="inherit")` ONLY reproduces the parent session's active model (`inherit | flash_lite | flash | pro`).
3. Before allowing `Model="inherit"` for a ticket requiring `target_model`, check `parent_active_model == target_model`:
   - Equal -> allow `invoke_subagent(Model="inherit")` for that single ticket.
   - Unequal (e.g., parent is Carbon, ticket requires Neon XHigh) -> refuse silent downgrade and route via exact-model execution (`agy --model <target_model> --effort <target_effort>` or `swarm` when active).

## 4. Substrate & Hook Boundary Verification Checklist
Before authoring any blueprint or patch spanning two runtimes:
1. Explicitly separate **Host Input Hooks** (e.g., Antigravity `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `PostInvocation`, `Stop`) from **Backend Output Hooks** (e.g., TencentDB `MemoryCore` `auto-recall`, `auto-capture`, `before_agent_start`, `before_prompt_build`, `after_tool_call`, `llm_input_l3`, `llm_output`).
2. Verify existing installed substrates (`mcp_config.json`, running daemons, repo `HEAD`) before proposing any new module so existing verified engines (e.g. `computer-use-v2`) are extended rather than duplicated.
3. Never modify out-of-scope firewalls (`antigravity-sttgf`) unless explicitly tasked.

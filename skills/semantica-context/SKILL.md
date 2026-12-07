---
name: semantica-context
description: Use Brain-4 Semantica Context Graph + `semantica-common-sense` anti-regression immune system: query `SEALED` WHY decisions before edits, record grounded `PROVISIONAL` decisions, formally supersede invariants via `OVERRIDES`, run conflict/policy/temporal/DRIFT audits (MCP 28..31), and diagnose `SCS_*` / `SEMANTICA_*` hard-fail tokens.
---

# Semantica Context (Brain-4 Swap Cache + Common Sense)

Brain 4 (`Workspace/CONTEXT_GRAPHS/<project>/`) stores persistent **WHY** decision-logic and anti-regression invariants separately from Brain 1 (`TencentDB` Hot RAM), Brain 2 (`Ars Umbris` canonical SSD), Brain 3 (`Threads` durable facts), and Plane 5 (`Graphify`/`ripwire` AST graphs).

## 1. Mandatory Project Isolation
Every `semantica_*` MCP tool requires an explicit `project` slug (e.g., `project="example-app"`). Missing or invalid slugs fail closed with `SEMANTICA_PROJECT_REQUIRED`.

## 2. Decision Lifecycle FSM (`PROVISIONAL -> SEALED -> OVERRIDDEN`)
1. **Before editing W5-bound code:** Call `semantica_query_decisions(project=..., query=...)` or `semantica_list_decisions(project=..., lifecycle="SEALED")` (and review the `H1` boot banner + `H3` edit guard cues).
2. **During build:** Record concrete root-cause fixes, threshold changes, and rejected alternatives as `PROVISIONAL` via `semantica_record_decision(project=..., bound_symbols=[...], invariant_expr=..., rejected_alternatives=[...], evidence_refs=[...])`.
3. **Refinement grace window (3–6h):** Same-session refinement of active `PROVISIONAL` decisions uses `semantica_refine_decision`. `SEALED` and foreign-session records are hard-locked (`SEMANTICA_PINNED_DECISION_LOCKED`).
4. **Formal override:** To supersede any `SEALED` invariant, NEVER edit disk JSON or bypass the gate — call `semantica_override_decision(project=..., target_decision_id=..., reasoning=..., evidence_refs=[...])`.
5. **End-of-build Stop Seal (`H7`):** At `Stop`, `semantica-common-sense` runs Pass 1 (file:line & AST grounding) -> Pass 1.5 (structural conflict/policy) -> Pass 2 (single batched System One `:8090` `imajev-4b` critique) -> Pass 3 (atomic seal or bounce-guarded block).

## 3. Advanced Audit Verbs (MCP 28..31)
- `semantica_detect_conflicts(project=..., property_name=...)` — Upstream `ConflictDetector` across overlapping bound symbols & invariants.
- `semantica_check_policy(project=..., target_symbol=..., policy_rules=...)` — Policy compliance audit against `SEALED` W5 constraints and `PolicyEngine`.
- `semantica_state_at(project=..., timestamp=...)` — Temporal point-in-time graph snapshot via `ContextGraph.state_at(timestamp)`.
- `semantica_drift_search(project=..., query=..., top_k=...)` — Hybrid community + local entity-hop retrieval over `ContextGraph` decisions and entities.

## 4. Refusal Tokens & Remedies (Zero Silent Fallback)
| Token | Cause | Required Action |
|---|---|---|
| `SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED` | Direct file/shell write to `CONTEXT_GRAPHS/` blocked by H2 | Use `semantica_*` MCP tools only |
| `SEMANTICA_INVARIANT_BLOCKED` | Virtual-patched edit violates a `SEALED` mechanical invariant (H3a) | Keep invariant or call `semantica_override_decision` with evidence |
| `SEMANTICA_W5_PROSE_VIOLATION_BLOCKED` | Batched `:8090` H3b detected contradiction with `SEALED` W5 prose law | Preserve W5 law or record audited override |
| `SCS_STOP_JUDGE_UNAVAILABLE` | System One `:8090` unreachable during H7 Stop seal | Restore `:8090` (`imajev-4b`) before sealing `PROVISIONAL` decisions |
| `SCS_STORE_CORRUPT` | Unparseable/corrupt `lifecycle_state.json` or `_invariants_index.json` | Repair or restore valid JSON; never treat zero as clean |
| `SEMANTICA_REGRESSION_BLOCKED` | Staged diff or Graphify 1-hop caller breaks `SEALED` invariant (H6) | Fix regression or formally override with evidence |

---
name: update-semantica
description: >-
  Dual-track Brain-4 Semantica context-graph updater. Persists BOTH verified positive
  architectural decisions into the authoritative project graph (`<project>`) AND full
  backwards causal-chain postmortems of bad decisions, faulty reasoning chains, skipped
  gates, and dynamic-firewall candidates into a strictly isolated, project-linked negative
  graph (`<project>-failures`) so failure chains never pollute authoritative context while
  remaining accessible side-by-side inside the same project in Semantica Studio.
  Use when the user says "/update-semantica", "update semantica", "persist failure data",
  "log failure chain", "record failure graph", or after any major build milestone or failure postmortem.
---

# Update Semantica — Dual-Track Context & Failure Causal-Chain Persistence

Brain 4 maintains **two strictly isolated graphs per project**, linked at the project level inside Semantica Studio (`Authoritative` vs `Failure Chains` toggle) so bad logic NEVER pollutes authoritative "what to do" context:

| Track | Semantica Project Slug | `graph_role` | Purpose | Consumer |
| :--- | :--- | :--- | :--- | :--- |
| **Track 1 — Authoritative Context** | `<project>` (e.g. `example-app`) | `authoritative` | Verified good architecture, calibrated constants, rulings, and formal `OVERRIDES` with evidence receipts. | `semantica-common-sense` `H1/H3a/H3b/H6/H7` + engineering orientation |
| **Track 2 — Failure Causal-Chain Graph** | `<project>-failures` (e.g. `example-app-failures`) | `failure_postmortem` | Full backwards chain-of-thought reconstructions of mistakes, dumb shortcuts, false assumptions, broken code/process mechanisms, and mechanical firewall specs to block them forever. | Postmortem traversal (`semantica_get_causal_chain`) + dynamic negative firewall generation (NEVER auto-bound as positive authoritative rules) |

---

## Execution Protocol (Run Both Tracks That Apply in the Current Session)

### Step 0 — Audit Existing State & Prevent Duplication
1. Call `semantica_list_projects()` to confirm the exact base `<project>` slug and whether `<project>-failures` already exists.
2. Query recent decisions in `<project>` and `<project>-failures` (`semantica_list_decisions`) so you extend/link existing chains rather than duplicating entries.
3. **Never write raw JSON to `CONTEXT_GRAPHS/`** — every write goes through `semantica_*` MCP tools (`semantica_record_decision`, `semantica_override_decision`, `semantica_link_decisions`, `semantica_seal_decisions`, `semantica_add_entity`, `semantica_add_relationship`).

---

### Track 1 — Authoritative Decision Context (`project="<project>"`)
Run for every verified good architectural fix, calibrated constant, or superseded invariant landed in the session:
1. **New verified decision:** Call `semantica_record_decision(project="<project>", category=..., scenario=..., reasoning=..., outcome=..., confidence=..., weight_tier="W5"|"W4"|"W3", bound_symbols=["file.py::symbol"], invariant_expr="<active AST/regex DSL>", rejected_alternatives=[...], evidence_refs=["file:line", "test/receipt"])`.
2. **Changing an existing `SEALED` decision:** Call `semantica_override_decision(project="<project>", target_decision_id=..., ...)` with concrete test/benchmark `evidence_refs` (never edit a sealed entry in place).
3. **Link causal precedents:** Wire `semantica_link_decisions(project="<project>", source=..., target=..., relationship="CAUSED"|"INFLUENCED"|"PRECEDENT_FOR")`.
4. **Seal grounded entries:** Once verified with executed receipts, graduate `PROVISIONAL` → `SEALED` via `semantica_seal_decisions` or live `scs_cli.py stop`.

---

### Track 2 — Failure Causal-Chain & Backwards Analysis (`project="<project>-failures"`)
Run for **every** rejected build, broken reasoning chain, theatrical shortcut, blind spot, or mistake from the session. **Target strictly `project="<project>-failures"` — zero failure nodes inside `<project>`!**

For each distinct failure incident, reconstruct the **complete backwards chain-of-thought** as linked decision nodes in `<project>-failures`:

1. **Node A — Failure Root Reasoning / Cognitive Flaw (`category="failure_reasoning"`):**
   - `scenario`: Exact situation where the bad decision occurred.
   - `reasoning`: Verbatim backwards reconstruction of the **faulty chain-of-thought, rationalization, or shortcut** (why the agent convinced itself the wrong action was "good enough" or "verified").
   - `outcome`: `"FAILURE_ROOT_REASONING: <short mechanism>"`
   - `bound_symbols`: Exact files/tools/skills involved (`["file:sym"]`).
   - `evidence_refs`: Exact broken artifact paths, screenshots, log lines, or commit SHAs.
   - `source_layer`: `"failure-postmortem"`
   - `weight_tier`: `"W5"` for recurring/catastrophic failure classes, `"W4"` for local defects.

2. **Node B — Concrete Failure Symptom & Mechanism (`category="failure_mechanism"`):**
   - `scenario`: Exact observable failure the operator hit (e.g., 8% unzoomed 5-month PNG labeled `_zoomed`, blank `PINESHELL_FRAGMENT_ABSENT` pane, `1` setup/week starvation claimed as "beating Fable").
   - `reasoning`: Exact technical state chain (`file:line` → runtime behavior → operator-visible failure) AND which skipped check / blind spot let it pass undetected.
   - `outcome`: `"FAILURE_REJECTED: <observable damage>"`
   - `bound_symbols` + `evidence_refs`: Exact `file:line`, SHA, PNG path, and command output.

3. **Node C — Dynamic Firewall Specification (`category="failure_firewall"`):**
   - `scenario`: Exact tool call, hook phase (`PreToolUse` / `PostToolUse` / `Stop` / `PreInvocation`), or artifact emission to intercept before this failure can ever recur.
   - `reasoning`: Deterministic mechanical detector + System One Paragon (`:8090`) semantic check (if needed) + exact hard-fail refusal token + concrete remedy.
   - `invariant_expr`: Machine-enforceable DSL or concrete check predicate (e.g. `visibleRangeDays <= 18`, `liveUi.pine.shellLoaded == True`, `forbids_pattern:...`) ready for dynamic firewall compilation.
   - `outcome`: `"FIREWALL_SPEC: <REFUSAL_TOKEN>"`

4. **Wire the Full Causal Chain (`semantica_link_decisions` in `<project>-failures`):**
   - Link **`Node A (Reasoning Flaw)` —`CAUSED`→ `Node B (Observable Failure/Mechanism)`**
   - Link **`Node B (Observable Failure/Mechanism)` —`PRECEDENT_FOR`→ `Node C (Dynamic Firewall Spec)`**
   - Link cross-incident root causes (`INFLUENCED` / `CAUSED`) when one bad pattern triggered multiple downstream failures (e.g., checkbox self-approval causing both zoom theater and setup-starvation claims).
   - Also link key recurring anti-patterns with `semantica_add_entity` / `semantica_add_relationship` when multiple failure incidents share the same faulty component or cognitive trap.

5. **Seal the Verified Postmortem Records:**
   - Seal verified factual postmortem nodes inside `<project>-failures` via `semantica_seal_decisions(project="<project>-failures", auditor_note="Verified failure causal-chain postmortem — isolated negative graph")` so the failure history is tamper-proof and ready for firewall harvesting.

---

## Mandatory Post-Update Verification
Before finishing `/update-semantica`:
1. Call `semantica_list_projects()` and confirm:
   - `<project>` has `graph_role: "authoritative"`, `linked_failure_graph: "<project>-failures"`, and **zero failure postmortem pollution**.
   - `<project>-failures` has `graph_role: "failure_postmortem"`, `parent_project: "<project>"`, non-zero nodes/decisions, and linked causal edges (`semantica_get_causal_chain` returns the multi-hop chain!).
2. Trigger/confirm Semantica Studio reload so both the `Authoritative` and `Failure Chains` tabs under `<project>` reflect the fresh disk state immediately.
3. Report both graph counts, causal chain IDs, and firewall candidates cleanly with clickable `file://` links.

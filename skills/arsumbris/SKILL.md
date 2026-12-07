---
name: arsumbris
description: >
  Operate the first-class Ars Umbris (au-engine) Brain 2 Dense Canonical Subconscious SSD MCP in Google Antigravity: query isolated typed knowledge graphs (Operator_Profile, example-project, JESL, ASS, AetherMachine, AetherCircuit, Aether_Knowledge, Jarvis, Codebase_Holograms, MPSE, GoalCards, Bend, opencode2-canon, jarvis-intelligence, canvas-app-au) with zero spillover, traverse resolved wikilink edges, verify diagnostic_counts(scope:own) == 0 + au_gate_check, and submit user-gated pendulum-swing proposals (capped at 5/day) via au_propose_append.
---

# Ars Umbris — Brain 2 Dense Canonical Subconscious SSD Runbook

**Announce:** Using `arsumbris` skill.

## Mental Model (Three-Brain Split)
- **Brain 2 — Ars Umbris (`arsumbris` MCP)** = **Dense Canonical Subconscious SSD (`W5–W3` ONLY)** ("What am I actually thinking about? What are the immutable laws, domain physics, or verbatim episodes proving why X works?"). Holds two asymmetric classes of dense ground truth:
  1. **Operator & Metacognitive Subconscious (`Operator_Profile`):** Foundational `W5/W4` beliefs, terminatable triggers (`OP-TRG-01..04`), impulse roots, and verbatim `op-episode` case studies (`Prompt X -> Rejected Y -> Operator Pushback -> Impulse Root -> Accepted X'`).
  2. **Authoritative Domain & System Canons (`example-project`, `JESL`, `AetherCircuit`, `AetherMachine`, `Aether_Knowledge`, `Jarvis`, `Codebase_Holograms`, `canvas-app-au`, `ASS`, `MPSE`, `GoalCards`, `Bend`, `opencode2-canon`, `jarvis-intelligence`):** Dense domain physics, governing laws/rulings (`R-*`, `HL-*`), engine mechanics, postmortem firewalls, and canonical specifications (`deep_ref` targets for Brain 1; historical predecessors like `.historical/example_app_VISION_M1_2026-11-08` stay archived out of active discovery).
- **Brain 1 — TencentDB (`tdai-memory` MCP)** = **Conscious Hot RAM / Muscle Memory + CSAs** ("What are we actively building, what `W2` loops are in flight, which `<=25`L scenario reflex + `deep_ref` applies, or which plug-and-play CSA like `aether-agent-backend-v2` or `jesl-microstructures` should I fork?"). Never clone Brain 2 essays into Brain 1 (`CLONING_AU_TO_TDAI_FORBIDDEN`).
- **Brain 3 — Threads (`threads-manager` MCP)** = **User-Gated Shared Cloud & Project Build Ledger** (`antigravity-journal` durable facts + 18-micro-thread `<project>-build-log`; 1-way `Threads -> TencentDB` only). Stabilized project rulings graduate from Brain 1/Brain 3 into Brain 2 ONLY via operator-approved pendulum-swing proposals or canon consolidation (archiving stale predecessors while leaving lightweight `deep_ref` pointers in Brain 1).
- *(Orthogonal Structural Code Plane: `ripwire` + `graphify` + `opengrok` for live AST/call-graph truth.)*

## Strict Isolation Law (Zero Spillover)
- Every graph in `Workspace/KNOWLEDGE_GRAPHS/` is a **self-contained domain sandbox** (`JESL` != `ASS`, `AetherMachine` != `AetherCircuit`, `example-project` != `Operator_Profile`).
- Always scope queries to the target graph (`au_search(query=..., graph="JESL")`, `au_read_card(graph="JESL", card=...)`, `au_neighbors(graph="JESL", node=..., depth=1)`).
- Only cross between graphs when following an explicit, tangible bridge — never dump multiple graphs into one soup.
- Every card inside a graph MUST maintain resolved `[[wikilink]]` card->source-hub edges (zero dangling links).

## Mandatory Read-Only & 5/Day Pendulum-Swing Mailbox Law
- During normal engineering work, **Ars Umbris graphs are STRICTLY USER-GATED / READ-ONLY**.
- Routine bug fixes, `W2` active sprint loops, staged build-log deltas, and working templates belong in **Brain 1 TencentDB** (`tdai_store_fact`, `tdai_kb_card_upsert`, `tdai_csa_upsert`), NEVER in Ars Umbris.
- Only when you discover a **genuinely pendulum-swing macro insight**, stabilized canonical ruling, or verbatim `op-episode` (`W5–W3`):
  1. Call `au_propose_append(graph, title, pendulum_swing_reason, why_au_not_tdai, proposed_cards_markdown, target_placement, cross_links)`.
  2. This writes a complete Engineering Report proposal (including verbatim YAML+Markdown cards) to `~/.antigravity-agi/data/au-mailbox/pending/`.
  3. **Hard mechanical cap:** 5 proposals/day across the entire ecosystem (`AU_MAILBOX_DAILY_CAP_REACHED`).
  4. Apply cards ONLY after explicit operator approval (or during an explicit operator-directed canonical graph build/migration), and immediately verify `au_diagnostics(graph=..., scope="own")` returns `total: 0` and `au_gate_check` passes with all `[[wikilink]]` card->source-hub edges resolved.

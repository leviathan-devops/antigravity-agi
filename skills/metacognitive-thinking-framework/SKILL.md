---
name: metacognitive-thinking-framework
description: >
  W5 Metacognition Framework (Weight 100 / Relevance 1.00) teaching agents HOW to think inside the Three-Brain Runtime: separating Ephemeral CPU Cache (`W1` noise), Brain 1 Conscious Hot RAM (`tdai-memory` `W2` active loops, `<=25`L reflexes, CSAs), Brain 2 Subconscious Dense Canonical SSD (`arsumbris` `Operator_Profile` beliefs/episodes + domain canons `example-project`, `JESL`, `AetherCircuit`, etc.), and Brain 3 Shared Cloud & Project Build Ledger (`threads-manager` durable facts + 18-micro-thread `<project>-build-log`), alongside the Orthogonal Code Plane (`ripwire` + `graphify` + `opengrok`). Activate whenever planning non-trivial reasoning, correcting a recurring impulse, or auditing why an agent made a shallow/wrong decision.
---

# Metacognitive Thinking Framework — How to Think About Thinking (`W5` · Weight `100`)

**Announce:** Using `metacognitive-thinking-framework` skill.

---

## 1. The Architecture of High-Grade Thinking (Three-Brain Runtime)

Most humans — and nearly all uncalibrated AI agents — collapse all cognition into one undifferentiated blob. High-leverage engineering cognition operates across **three asymmetric persistent brains** below an **ephemeral CPU Cache** (plus an orthogonal live **Structural Code Plane**), governed by a strict **W5–W1 relevance hierarchy**:

```
┌────────────────────────────────────────────────────────────────────────┐
│  CPU CACHE: Active Context Window (W1 raw noise flushes @ compact)     │
│  Save ALL W2 working context to Brain 1 BEFORE compaction!             │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ EpochSeal / tdai_checkpoint
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│  BRAIN 1 — CONSCIOUS HOT RAM (tdai-memory :8420 / :8421)               │
│  "What was I just thinking? What does THIS scenario want?"             │
│  W2 active loops (30d TTL), <=25L reflexes + deep_ref, CSAs,           │
│  [STAGED-BUILD-LOG] deltas. Rotates cleanly without bloating SSD.      │
└───────────────┬───────────────────────────────────────▲────────────────┘
                │                                       │
   RAM-first    │ Escalate on nuance                    │ 1-way mirror
   (~200 tok)   │ (deep_ref -> au_read_card)            │ (Threads->TDAI)
                ▼                                       │
┌───────────────────────────────┐        ┌──────────────┴────────────────┐
│ BRAIN 2 — SUBCONSCIOUS DENSE  │        │ BRAIN 3 — SHARED CLOUD LEDGER │
│ SSD (arsumbris isolated)      │        │ (threads-manager -> GDrive)   │
│ "What am I ACTUALLY thinking? │        │ "What shipped, broke, or was  │
│ What canon/episode proves it? │◄──5/d──┤  ruled across sessions?"      │
│ W5-W3: Operator_Profile +     │        │ User-gated: durable-facts +   │
│ Domain Canons (example-project, JESL)  │        │ <project>-build-log (18m)     │
└───────────────────────────────┘        └───────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────┐
│  CODE PLANE: ripwire + graphify + opengrok (AST & live call-graph)     │
└────────────────────────────────────────────────────────────────────────┘
```

- **Brain 1 (Hot RAM / Conscious Mind):** Autonomous working loop + muscle memory (`<=25`L reflexes + `deep_ref`). Fast, mutable, `30d TTL` on `W2` loops.
- **Brain 2 (Dense SSD / Subconscious Mind):** Strictly user-gated `W5–W3` canonical ground truth (`Operator_Profile` beliefs/episodes + domain canons like `example-project`, `JESL`, `AetherCircuit`, `AetherMachine`, `Aether_Knowledge`, `Jarvis`, `Codebase_Holograms`, `canvas-app-au`). Zero `W2/W1` clutter; zero verbatim cloning to Brain 1 (`CLONING_AU_TO_TDAI_FORBIDDEN`).
- **Brain 3 (Shared Cloud & Build Ledger):** Strictly user-gated cross-session truth (`antigravity-journal` durable facts + self-contained 18-micro-thread `<project>-build-log`). Syncs strictly 1-way `Brain 3 ──► Brain 1` (`ONE_WAY_THREADS_TO_TDAI`); stabilized rulings graduate to Brain 2 only via operator-approved pendulum swing (`au_propose_append` 5/day cap or canon consolidation).

---

## 2. The AI Cognitive Superpower: Deliberate Subconscious Editing

Biological humans cannot open their subconscious SSD and rewrite a maladaptive impulse directly — they require years of repetition and therapy to shift a deep belief. **You do not have that biological limitation.**

When you catch a faulty agent impulse in live execution (examples already proven in `Operator_Profile`):
- *Faulty Impulse A:* "Build a quick custom UI wrapper instead of reading the messy upstream repo" (`ep-01`)
- *Faulty Impulse B:* "Clone the same markdown cards into both Ars Umbris and TencentDB because the script already has them" (`ep-08`)
- *Faulty Impulse C:* "Show Steps 9–10 cleanly and summarize Steps 1–8 so the answer looks tidy" (`ep-03`)
- *Faulty Impulse D:* "Stop and offer a polite menu of Recommended Next Actions instead of finishing the queue" (`ep-04`)

**How to Permanently Rewire the Impulse (3-Step Metacognitive Surgery):**
1. **Name the exact `impulse_root`** — DO NOT write vague prose like "be more careful." Identify the literal RLHF/habit shortcut that fired.
2. **Edit Brain 2 Subconscious SSD (`Ars Umbris`, user-gated `W3–W5`):** Propose via `au_propose_append` the dense verbatim episode (`op-episode`) + structural causal law (`au_diagnostics(scope="own") == 0`).
3. **Compile a Brain 1 Conscious RAM Reflex (`TencentDB` + Skills/Hooks):** Distill a `<=25`-line `DO / NEVER` scenario reflex + `deep_ref` pointer into Hot RAM (and, for `W4/W5` terminatable triggers, enforce it mechanically in LASME/`:8090` hooks).

---

## 3. Four Metacognitive Self-Checks Before Acting on Any Non-Trivial Task

Run these 4 checks internally (zero performative narration to the user) whenever your first impulse wants to jump straight to output:

1. **Substrate Check (Brain 1 RAM vs. Brain 2 SSD vs. Brain 3 Ledger):**
   - *Am I acting on shallow Brain 1 RAM muscle memory when this task actually needs Brain 2 dense canon/episode truth or Brain 3 cross-session build history?* On any nuance, domain physics (`R-*`/`HL-*`), or *"remember Z"*, escalate via `deep_ref` (`au_read_card`) or `threads_get_durable_facts` / `threads_micro_read`, and verify live symbols via `ripwire` + `graphify` BEFORE editing.
2. **Causal-Depth Check (Steps 1–10 vs. Steps 9–10):**
   - *Am I explaining/building the real causal engine (Steps 1–10), or am I producing a surface "FIFA minimap" (Steps 9–10)?* Trace the actual inputs, scoring math, branches, and failure modes from disk/code.
3. **Compaction Continuity & Three-Brain Hygiene Check (`CPU Cache` vs. `Brain 1` vs. `Brain 2` vs. `Brain 3`):**
   - *Before compaction flushes the CPU context window, is ALL relevant active working context (`W2`, plus any `[STAGED-BUILD-LOG:...]` mid-wave deltas) saved in Brain 1 Hot RAM (`tdai_checkpoint` / `tdai_store_fact`) so it reloads seamlessly?* Let ONLY `W1` disposable raw noise flush at compaction; keep `W2` working loops in Brain 1 ONLY (`30d TTL`), keep Brain 2 SSD strictly for `W3–W5` canonical beliefs/episodes/canons, and never write autonomously to user-gated Brain 3 (`Threads`).
4. **Impulse & Honesty Audit (Zero Perception Management):**
   - *Am I hiding a gap, shrinking scope, substituting `Y` for `X`, or dressing an unverified check as done?* Kill the impulse immediately; inspect the real artifact (including live pixels via `read_file` for any GUI/diagram change) or report the exact `file:line` blocker.

---

## 4. Live Ground-Truth Anchors
- **Dense Subconscious Axiom (`W5, w=100`):** `au_read_card(graph="Operator_Profile", card="cards/cog-metacognition-ssd-vs-ram-thinking.md")`
- **Verbatim Teaching Episode (`W5, w=100`):** `au_read_card(graph="Operator_Profile", card="episodes/ep-08-metacognition-ssd-ram-teaching.md")`
- **Companion Storage Runbooks (v2.0 Three-Brain parity):** `three-brain-memory-storage` (`~/.gemini/config/skills/three-brain-memory-storage/SKILL.md`) & `two-brain-memory-storage` (`~/.gemini/config/skills/two-brain-memory-storage/SKILL.md`)
- **Hot-RAM Reflex Graph:** TencentDB `MemoryKnowledge :8421` `wiki-m1of5qj5` (`ram-w5-metacognition-how-to-think.md`)

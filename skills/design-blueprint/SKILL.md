---
name: design-blueprint
description: "Produce a CAD-grade, schematic-first DESIGN BLUEPRINT (>=70% /show-me ASCII schematics, <=30% syntax) of a system before it is built — the constraint-first, plane-layered, contract-complete artifact an engineer could manufacture from. Combines design-blueprint with /show-me (ascii-diagrams, ascii-graph, ascii-visualize, ascii-simulator) and enforces schematic density mechanically via validator.py v3.0. Use when the operator says \"design this\", \"blueprint this\", \"what is the architecture\", \"CAD model\", \"how will this be built\", \"the full software blueprint\", or asks for the design/plan/architecture of an end-to-end system. NOT for planning a task list (writing-plans), NOT for reverse-engineering an existing build (master-blueprint), NOT for extracting code (extracting-production-boilerplates), and NOT for reasoning extraction (extract-golden-reasoning)."
---

# Design Blueprint v3.1 — CAD Schematic-First System Design (`/design-blueprint` + `/show-me`)

**The operator's brief that governs this skill:** *"Design this like it is a CAD model of something we're going to physically manufacture — 70% `/show-me` ASCII schematics and at most 30% syntax outside ASCII diagrams. This is an engineering blueprint, not a text-dense report."*

A blueprint is not a plan, not a spec, and NEVER a prose report. **A plan says what to do next; a spec says how a component behaves; a CAD blueprint DRAWS what the machine IS** — every plane, every load path, every state machine, every interface, and every failure boundary rendered as aligned 76-column ASCII schematics backed by lean typed contracts.

**The test of a blueprint:** hand it to a competent stranger. Within 60 seconds of scanning the schematics they must be able to (a) trace every plane and signal path, (b) state every contract and boundary between them, (c) predict degradation when any dependency fails, and (d) point at the mechanical gate that kills bad builds.

---

## THE THREE IMMUTABLE LAWS

### LAW 1 · THE 70/30 CAD SCHEMATIC LAW (`/show-me` FUSION — added 2026-11-30 v3.0)
Before drafting a single section, load and obey the `/show-me` visual grammar (`ascii-diagrams`, `ascii-graph`, `ascii-visualize`, `ascii-simulator`):

```
┌──────────────────────────────────────────────────────────────────────────┐
│ CAD SCHEMATIC RATIO TARGET:  >= 70% ASCII SCHEMATICS  /  <= 30% SYNTAX   │
│ VALIDATOR HARD FLOOR (v3.0): >= 60% SCHEMATIC LINES   /  <= 40% SYNTAX   │
├──────────────────────────────────────────────────────────────────────────┤
│ • Every major section (§0, §1, §3, §4..§8, §14) MUST carry its own       │
│   fenced ASCII schematic (flowchart, FSM, tree, boxed pseudocode, trace) │
│ • Strict <= 76 columns on EVERY box-drawing line (zero monospace wrap)   │
│ • Unicode box-drawing ONLY (┌─┐│└┘├┤┬┴┼▼►◄→); NEVER +---+ or -->         │
│ • Real topology ONLY (>= 8 schematic blocks; >= 6 with edges E >= 1);    │
│   decorative E=0 boxed bullet lists are rejected                         │
│ • Zero prose walls (max 4 consecutive prose lines outside # SUMMARY;     │
│   <= 12% plain prose total; <= 20% raw code/schema blocks total)         │
└──────────────────────────────────────────────────────────────────────────┘
```

Use the four `/show-me` drawing modes intentionally across the blueprint:
- **`ascii-diagrams`**: Architecture topology (`§0`, `§1`), wiring flow (`§3`), state machines (`§6`), degradation switches (`§8`), delivery ranks (`§9`), build pipeline (`§12`).
- **`ascii-graph`**: Ownership/call trees (`§2`, `§4`, `§5`) and exact file layout tree (`§14`) with responsibility tags.
- **`ascii-visualize`**: Boxed pseudocode (`┌─ fn() ─┐`) and diff-shape comparisons (`§3`, `§7`, `§11`) instead of raw 50-line prose/code dumps.
- **`ascii-simulator`**: Compact 5-part runtime trace (`§3` or `§8`) proving a real end-to-end execution path through the machine.

### LAW 2 · THE REGISTER LAW (2026-11-11)
A blueprint contains ONLY the machine — schematics, contracts, wiring, failure modes, derived constants, and failable build phases. The problem appears twice: as `§0` substrate physics and as `§11` mechanical defect classes. Zero chat narration, zero first-person history, zero session/scout/Discord references outside a revision table.

### LAW 3 · HARD CONSTRAINT FIRST (PHYSICS, NEVER THREAT ESSAYS)
Every real system is shaped by one or more physical substrate laws — an API that cannot fetch, a subprocess hook with no RAM lifetime and a `16 KiB` stdout cap, a GPU judge with no public endpoint. **Name the substrate physics in `§0` inside a standalone `<=76`-col box, then draw the split it forces.** Never describe an adversary's capabilities in `§0` (threats belong in `§11`).

---

## THE SEVEN MOVES

### M1 · NAME THE OBJECT AND ITS MANUFACTURE
Declare `**Object:**` and `**Manufacture:**` in the first 12 lines: what is physically built and deployed.

### M2 · BOX THE SUBSTRATE PHYSICS & DRAW THE FORCED SPLIT (`§0`)
State where execution, storage, and authority physically land (`EXECUTES ON`, `RUNS ON`, `LIVES ON`, `CARRIES`), then immediately draw the forced split diagram (`<=76` cols).

### M3 · DECOMPOSE INTO ONE-WAY PLANES (`§1`, `§4..§8`)
Draw the downward-only stack (`L4 -> L3 -> L2 -> L1 -> L0`). Every single plane section (`§4..§8`) MUST open with an ASCII schematic (dataflow, FSM, call tree, or boxed pseudocode), followed by a compact contract table (`consumes | produces | invariant | on failure`) and only lean surgical typed schemas (`4–12` lines).

### M4 · GIVE EVERY COMPONENT A TYPED CONTRACT & NAMED FAILURE MODE
No orphan boxes. Every component gets typed `consumes`, `produces`, checkable `invariant`, and an `ALL_CAPS_FAILURE_TOKEN`.

### M5 · DRAW THE DEGRADATION SWITCHES (`§8`)
Show in an ASCII circuit/switch schematic what happens when each dependency dies (local fallback vs. fail-closed refusal). Never assume dependencies are always up.

### M6 · TRACE EVERY NUMBER TO ITS DERIVATION (`§7`)
Quote exact thresholds, caps, and timeouts with explicit `derivation` citations (measured sweep, upstream source line, or hardware cap — never invented constants).

### M7 · CLOSE WITH MECHANICAL ANTI-PATTERNS, FAILABLE PHASES, RISKS & ONE-BREATH SUMMARY (`§11..SUMMARY`)
- `§11`: Every defect class paired with a mechanical detector (`grep`/`assert`/`exit != 0`/`pytest`/`bun test`).
- `§12`: Ordered phases with **failable exit gates** (zero time estimates) drawn as a gated build pipeline schematic **PLUS an explicit Full-Stack Layered Verification Matrix (`L0..L7`: exact tests/faults, concrete Success Criteria, concrete Failure Criteria, and Post-Deploy Live Host Verification Matrix per `authoritative-container-testing-framework` v3.2)**.
- `§14`: Exact `ascii-graph` file layout tree where every listed file is exercised in the blueprint (`OBJECT_UNWIRED`).
- `§15`: Severity-ranked risk register (`CRITICAL`/`HIGH`/`MEDIUM`) with concrete mitigations.
- `# SUMMARY`: Strictly ONE paragraph, 60–220 words.

---

## THE OUTPUT SHAPE (EVERY PLANE SCHEMATIC-FIRST)

```
┌──────┬──────────────────────────────────┬───────────────────────────────┐
│ Sec  │ Blueprint Section                │ Required Visual / Gate        │
├──────┼──────────────────────────────────┼───────────────────────────────┤
│ Head │ Object + Manufacture (L1..L12)   │ OBJECT_UNDECLARED             │
│ §0   │ Substrate Physics + Forced Split │ Boxed physics + split diagram │
│ §1   │ The Stack (L4 -> L0 one-way)     │ Layered plane stack schematic │
│ §2   │ Macro Architecture Reused        │ Fork/Keep/Drop topology box   │
│ §3   │ Process Preserved & Changed      │ Full wiring + simulator trace │
│ §4-8 │ Planes L0 -> L4 (1 sec / plane)  │ >=1 schematic PER PLANE + tbl │
│ §9   │ Delivery (ranked + ✗ impossible) │ Rank schematic + ✗ impossible │
│ §10  │ Learn & Calibration Loop         │ Feedback cycle schematic      │
│ §11  │ Anti-Patterns (Wired Detectors)  │ >=3 mechanical exit!=0 checks │
│ §12  │ Build Sequence & L0..L7 Matrix   │ Pipeline + L0..L7 test matrix │
│ §13  │ What It Inherits (Exact Pinned)  │ Upstream SHA/path provenance  │
│ §14  │ File Layout (100% Wired)         │ ascii-graph file tree         │
│ §15  │ Risk Register (Ranked)           │ >=4 severity-ranked rows      │
│ Sum  │ # SUMMARY (1 para, 60-220 words) │ Compression test              │
└──────┴──────────────────────────────────┴───────────────────────────────┘
```

---

## THE ANTI-PATTERNS OF BLUEPRINTING ITSELF

```
┌─────┬─────────────────────────────────┬─────────────────────────────────┐
│ ID  │ Blueprint Defect                │ Failure Consequence / Gate      │
├─────┼─────────────────────────────────┼─────────────────────────────────┤
│ B1  │ Starting with components        │ Violates substrate physics (§0) │
│ B2  │ Bidirectional dependency arrows │ Build order unknowable (§1)     │
│ B3  │ Parts without failure modes     │ Silent failure in production    │
│ B4  │ Invented magic constants        │ THRESHOLDS_UNDERIVED            │
│ B5  │ Prose where a schematic belongs │ PROSE_WALL_DETECTED / RATIO     │
│ B6  │ Unranked risk list              │ RISKS_UNRANKED                  │
│ B7  │ Time estimates in §12           │ PHASES_NO_FAILABLE_EXIT         │
│ B8  │ Missing mechanical §11 checks   │ DETECTORS_NOT_MECHANICAL        │
│ B9  │ Verbose raw code/SQL dumps      │ CODE_DUMP_BLOATED (>20%)        │
│ B10 │ Missing 1-paragraph summary     │ SUMMARY_SHAPE                   │
│ B11 │ Report disguised as blueprint   │ SCHEMATIC_RATIO_LOW (<60%)      │
│ B12 │ >76-col or +---+ ASCII boxes    │ DIAGRAM_WIDTH_OVERFLOW / PLAIN  │
│ B13 │ Text-only planes in §4..§8      │ PLANE_MISSING_SCHEMATIC         │
└─────┴─────────────────────────────────┴─────────────────────────────────┘
```

---

## THE VALIDATOR GATE v3.0 (MANDATORY — EXIT 0 BEFORE HANDOFF)

Run `validator.py` on EVERY blueprint before presenting it to the operator:

```bash
python3 ~/.gemini/config/skills/design-blueprint/validator.py <blueprint.md>
python3 ~/.gemini/config/skills/design-blueprint/validator.py --selftest
```

**Exit 0 or the blueprint does not ship.**

### v3.0 Mechanical Rejection Gates (Added Over v2.0)
| Code | Mechanical Rule | Why It Exists |
| :--- | :--- | :--- |
| `SCHEMATIC_RATIO_LOW` | `schematic_lines / body_lines < 0.60` (target `>= 0.70`) | Kills 80%-syntax reports disguised as blueprints |
| `SCHEMATIC_BLOCKS_THIN` | `< 8` schematic blocks or `< 6` blocks with active edges (`E >= 1`) | Prevents padding 1 giant box or decorative boxed lists |
| `PLANE_MISSING_SCHEMATIC` | Any present section in `§0, §1, §3, §4..§8, §14` lacks a schematic | Forces every architectural plane to be drawn |
| `DIAGRAM_WIDTH_OVERFLOW` | Any line inside a schematic block `> 76` columns | Enforces `/show-me` + `ascii-diagrams` monospace integrity |
| `PLAIN_ASCII_BOX_BANNED` | Any `+---+` / `-->` plain-ASCII box inside schematic blocks | Enforces clean Unicode `┌─┐│└┘├┤┬┴┼▼►` rendering |
| `PROSE_WALL_DETECTED` | `> 4` consecutive prose lines outside `# SUMMARY` | Eliminates narrative essay walls |
| `PROSE_RATIO_EXCEEDED` | Plain prose outside `# SUMMARY` `> 12%` of `body_lines` | Keeps prose to crisp 1–2 line anchors only |
| `CODE_DUMP_BLOATED` | Raw code/schema blocks `> 20%` of `body_lines` | Keeps typed schemas (`>= 3`) surgical instead of 170-line dumps |

All v2.0 gates remain active: `POLLUTION`, `CONSTRAINT_NOT_PHYSICS`, `CONSTRAINT_IS_NARRATIVE`, `NARRATIVE_REGISTER`, `OBJECT_UNDECLARED`, `OBJECT_UNWIRED`, `RHETORIC_BAN`, `SUMMARY_SHAPE`, `SCHEMA_FLOOR`, `NO_TYPED_CONTRACT_TABLE`, `FAILURE_SURFACE_THIN`, `NO_VERBATIM_ARTIFACT`, `THRESHOLDS_UNDERIVED`, `DETECTORS_NOT_MECHANICAL`, `PHASES_NO_FAILABLE_EXIT`, `RISKS_UNRANKED`, `IMPOSSIBLE_NOT_NAMED`, and `TOO_THIN` (`>= 400` lines).

When pairing with `spec_audit` before delegating implementation to a worker, ensure the blueprint ALSO carries a concrete `## Acceptance Criteria` block bound to live processes/stores/payloads so both `validator.py` (`exit 0`) AND `spec_audit` (`0/8 failed`) pass cleanly.

---
name: 3d-cad-design-blueprint
description: "Transform a 2D Design Blueprint (and optional EE Schematic) into a Primary-Agent-Gated Interactive 3D CAD Architectural Model & Backend Runtime Simulation before writing implementation code. Use during the planning phase of non-trivial systems when the operator says \"3D CAD blueprint\", \"visualize this as hardware\", \"3D model the architecture\", \"simulate the runtime circuit\", or after minting a 2D `design-blueprint`. NEVER invoke inside implementation subagents/swarms unless explicitly assigned; do NOT modify the existing 2D `design-blueprint` skill."
---

# 3D CAD Design Blueprint (Tesla + Jobs Hardware-First Planning Stage)

## Gate & Scope
- **Prerequisite:** A completed 2D Design Blueprint (`design-blueprint` skill) and, for Aether Circuit systems, a grounded EE schematic (`aether-circuit-schematic` skill). This skill builds **on top of** the 2D blueprint—never replaces or alters `design-blueprint`.
- **Owner (Hard Fence):** Executed ONLY by the **Primary Agent / Architect during the Planning Phase** (never autonomously triggered by implementation subagents or `/swarm` workers).
- **Anti-Theater Mandate:** A pretty 3D board with pasted labels is **rejected**. Every component MUST expose its **actual inside-the-die backend mechanics**: exact input/output data schemas, concrete invariants/math equations, token/state flow transformations, negative-control refusal behavior, and named substrate rules (`PARAGON`, `LASME` Lexicons/Actors/State Machines/Engines, `MPSE` math/oracles, `JESL`, `Bend`, `aether-agent-backend-v2`).

## Procedure (Strict Order)

### Step 1 — Extract Physical Architecture From the 2D Blueprint
Map every subsystem in the 2D blueprint into physical hardware elements:
1. **Board & Stackup Layers:** Define physical dimensions (mm) and functional PCB planes (`L1 Top Signal / Data Bus`, `L2 Power / Auth / LLM Rails`, `L3 Control / Interlock / Policy Bus`, `L4 Ground / Immutable Ledger / Persistence Plane`).
2. **Packages & Dies (Fractal Purity):** Assign each subsystem a refdes (`J1`, `U1`, `XK1`, `PS1`, `F1–F3`, `Y1`, `Q1–Q3`, etc.), physical package type (`QFN`, `IC-NEST-S100`, `QFP`, `FUSE`, `HC-49S`, `SOT-223`, `PAD-GND`), status (`B` built / `BP` blueprinted / `PR` proposed / `DR` design ruling), and **only data crossing package pins**.
3. **Named Nets & Stage Choreography:** Enumerate uniquely named nets (`E5`), ordered execution stages (`S1..SN`), and the **exact payload mutation + invariant check** performed inside each die at each stage.

### Step 2 — Build a High-Fidelity Real-Engine Interactive 3D CAD Artifact
Create a standalone interactive 3D runtime (bundled locally — NEVER a 2D `<canvas>` wireframe-cube toy!) inside the project or conversation artifact directory:
- **Real 3D Engine Mandate (ZERO 2D-Canvas Wireframe Cubes):** Use real **Three.js (WebGL / WebGPU)**, **`build123d` STEP/GLB B-Rep solids**, or **Blender `bpy` procedural CAD meshes** bundled locally (via `node_modules/three` or local inlined ESM vendor — 100% CSP-safe and offline with ZERO external CDN dependency). Hand-coded 2D `<canvas>` `drawWireBox()` / extruded-prism hacks are **PERMANENTLY FORBIDDEN**.
- **Domain-Accurate Mechanical Geometry:** Every subsystem MUST reflect the real physical/architectural topology of the system being built (real PBR metallic/glass/PCB/mechanical assemblies, cutouts, connectors, pipes, glowing signal paths, structural holes for missing/failed modules) — match the craft bar of a real engineering configurator (`AURIGA 65` V12 / `AT-08 TITAN 6×6`), never generic floating boxes.
- **Required Interactive CAD Surfaces:**
  1. **360° 3D Orbit / Zoom / Pan** + camera presets (`Hero 3/4`, `Exploded Assembly`, `X-Ray / Cutaway`, `Top PCB / Plan`) + smooth `Explode (0–100%)` slider.
  2. **Layer / Subsystem Visibility Toggles** (`Power Rails`, `Copper Data Nets`, `Control/Interlock`, `Ground Plane`, `Cutaway Layers`).
  3. **Live Stage-by-Stage Runtime Simulation** (`Play / Pause / Step Stage`) driving real animated particles/packets along routed interconnects and reflecting live 4-state `Verdict` (`PASS`/`FAIL`/`INCONCLUSIVE`/`READY_FALSE`) physically in the geometry (failed/missing parts render as structural holes, never fake green).
  4. **Inside-the-Die Backend Mechanics Inspector:** Clicking any assembly inspects its **real live input JSON → exact substrate transformation (Lexicon/Actor/FSM/Math/Oracle/Gate) → exact output JSON + adversarial refusal path**.
  5. **Deterministic Headless Camera Hook (`window.__setCadView(preset, chipOrStage)`):** Enables automated Chromium multi-angle inspection & real live-runtime screen recording (`.mp4`).

### Step 3 — Vision-in-the-Loop Pixel Verification (Mandatory Before Delivery)
1. Serve the HTML locally on loopback and render via headless Chromium/Playwright (`1440×900`) across at least 3 distinct views (Isometric, Exploded 4-Layer, Top-Down PCB + Inside-Die Inspection).
2. Assert `consoleErrors.length === 0` and `pageErrors.length === 0`.
3. **Open every captured PNG with `read_file`** and inspect pixels for framing/zoom padding, overlapping silkscreen labels, clipped datasheets, or unreadable contrast. Fix any defect in source, re-capture, and re-inspect before presenting to the operator.

### Step 4 — Optional Full-Cycle Animation Video (`.mp4`)
When the operator requests a full walkthrough demo video:
1. Drive the simulator deterministically frame-by-frame in headless Chromium across every stage (both happy-path data flow and adversarial mutant refusal), capturing sequential PNG frames at 24–30 fps (or Playwright video).
2. Encode cleanly with `ffmpeg -y -framerate 24 -i frame_%04d.png -c:v libx264 -pix_fmt yuv420p -movflags +faststart out.mp4`.
3. Extract and visually inspect representative keyframes via `read_file` to verify zero blank, corrupted, or clipped frames before delivery.

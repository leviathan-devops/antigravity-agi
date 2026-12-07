---
name: live-visual-demonstration
description: "Mandatory workflow for producing ANY demonstration video, walkthrough recording, or visual illustration of a live system, architecture, or cognitive process. Permanently forbids corporate PowerPoint slide-decks and placeholder wireframe cubes. Enforces the B+ Minimum Baseline: Split-Screen Live Cause-to-Effect Workbench (real live backend/MCP/engine execution trace Steps 1->N on the left synchronized with the real live target dashboard/UI on the right via Chromium CDP Page.startScreencast), plus Mode B (Real-Engine Visual Simulation in local-bundled Three.js/WebGL/WebGPU/build123d/bpy matching the @thtbee_ / @thebuggeddev / @chetaslua craft bar). Use whenever the operator asks for a video, walkthrough, screen recording, visual demonstration, or illustration."
---

# Live Visual Demonstration & Screen Recording Standard (B+ Mandatory Baseline → A+ Target)

## THE IRON LAW — MODE 0 (SLIDE-DECKS) & STEPS 9–10-ONLY DEMOS ARE FORBIDDEN

1. **PERMANENTLY FORBIDDEN (F-grade):** Corporate PowerPoint presentations (`SCENE 01 / 07` headers, rounded-rectangle bullet cards, static text summaries with fake laser arrows, or 2D `<canvas>` `drawWireBox()` placeholder cubes). Mechanically blocked by `PreToolUse` (`SLIDE_DECK_VIDEO_REFUSED`) and `Stop` (`GR-4` JEV `:8090`).
2. **UNACCEPTABLE (C-grade — "Kicking the Soccer Ball Without Showing the Brain"):** Recording only Steps 9–10 where the agent magically types already-known filenames/queries into a UI without showing Steps 1–8 (how the agent discovered which domains/files/queries to run, how scores were calculated, what was pruned and why, and how raw tool outputs converged into decisions).

---

## MANDATORY B+ MINIMUM BASELINE — MODE A: LIVE SPLIT-SCREEN CAUSE-TO-EFFECT WORKBENCH

Whenever illustrating how an agent, backend, memory graph, or live application works end-to-end (reference gold baseline: `~/.antigravity-agi/data/reports/arsumbris_steps_1_to_10_live_1080p.mp4`), build and record a **real `1920×1080` Split-Screen Live Workbench**:

### Architecture (100% Real Execution, Zero Mock Strings)
- **LEFT PANE (~920×1080) — Live Backend / Cognitive Wire Debugger (Steps 1 → N):**
  - Execute the **ACTUAL backend / MCP / database / engine functions LIVE in Python/Node** — never invent fake scores or hardcode mock payloads.
  - Show the unbroken causal chain from **Step 1 (raw input/prompt with zero prior filenames known)** through every intermediate step:
    - Domain/scope elimination (what was skipped and how many items were cut)
    - Schema/type orientation (how the system distinguishes hubs/contracts from leaf noise)
    - Exact ranking/scoring formula + live scored hit tables (literally showing WHERE every selected filename/ID came from)
    - Explicit `KEEP` vs `PRUNE` filtering with concrete reasons
    - Live graph edge / DB / IPC traversal (`references_out`, SQL queries, API payloads)
    - Live disk source verification (`Code-Outranks-Prose` verbatim lines from disk)
    - Final constraint convergence (how separate pulls lock into one design)
- **RIGHT PANE (~1000×1080) — REAL Live Target Application UI:**
  - Mount the **actual running application** (`http://127.0.0.1:<port>/?token=...`, e.g., `au-host`, `MemoryPanel`, example-project, CanvasApp, or terminal) in native dark theme inside an `<iframe>` or live window.
  - Drive real Playwright interactions across **both** panes with a visible smooth animated cursor + click ripple: as soon as Steps 4–6 surface a winning file/record on the LEFT, physically cross the cursor into the RIGHT live UI, type that exact newly discovered target, click real rows, and expand real properties/panels on camera.

### Capture Pipeline (Zero Dependency on Missing Playwright Binaries)
- Use Chromium's native **CDP `Page.startScreencast`** (`format="jpeg", quality=92, maxWidth=1920, maxHeight=1080, everyNthFrame=1`), resampling timestamped compositor frames onto an exact constant `24 fps` timeline piped straight into `/usr/bin/ffmpeg`:
  `ffmpeg -y -f image2pipe -vcodec mjpeg -framerate 24 -i pipe:0 ... -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart out.mp4`
- Apply the target app's native dark theme via `context.add_init_script` (`localStorage` + `color_scheme="dark"`) before `page.goto()` so zero light-mode glare bleeds through.

### A+ Upgrade Ladder (How to Push Beyond B+ Baseline)
1. **Real-Time Streaming Waterfall on Left:** Stream raw JSON/IPC packets and animate live score bars dynamically as each item is evaluated rather than swapping static step views.
2. **Continuous Right-Pane Synchronization During Early Steps:** During Steps 2–5, actively pan/zoom/filter the right-hand live UI (e.g., clicking `Types`, hovering live graph clusters, clicking live `[[wikilink]]` / `Backlinks` edges) so both panes stay alive for 100% of the runtime.
3. **Synchronized Voiceover Narration:** Pair the live capture with timed voiceover audio whenever TTS is available (disclose honestly if TTS is unavailable and fall back to crisp subtle ambient audio).

---

## MODE B — REAL-ENGINE INTERACTIVE VISUAL SIMULATION (3D CAD / PHYSICS / GENERATIVE)

When illustrating a physical machine, 3D architectural hologram, mechanical assembly, or generative phenomenon (`@thtbee_` AURIGA 65 V12, `@thebuggeddev` AT-08 TITAN 6×6, `@chetaslua` *Inside the Mind of Gemini 4 Neon*):

1. **Build the Real Interactive Engine First — NEVER Slides or Cubes:**
   - Use real **Three.js (WebGL/WebGPU)** bundled locally (`node_modules/three` or local ESM — zero external CDN), **`build123d` B-Rep STEP/GLB solids**, or **Blender `bpy` procedural CAD meshes** with real PBR materials, studio lighting, shadows, cutaway/X-ray/exploded views, and real particle/signal physics.
   - Every 3D component must geometrically match the real architecture (never floating placeholder boxes).
2. **Visual Self-Iteration Loop Before Recording:**
   - Render multi-angle screenshots, open EVERY PNG via `read_file`, critique lighting/geometry/legibility, iterate until accurate (use a Hydrogen `/swarm` for complex multi-part assemblies), and ONLY THEN record the live running app via CDP `Page.startScreencast` + `ffmpeg`.

---

## Mandatory Post-Encode Verification Checklist

Before delivering ANY `.mp4`:
1. Run `ffprobe` and verify `1920x1080` (or higher), `h264`, `yuv420p`, valid non-zero duration, and intact `moov` atom (`exit 0`).
2. Extract **`>= 6` keyframes** spanning Steps 1 through N directly from the final encoded `.mp4` (`ffmpeg -ss ... -i out.mp4 -frames:v 1`) and open EVERY PNG via `read_file`.
3. Self-audit against the B+ bar:
   - Does the viewer see **Steps 1 → N** (full cause-to-effect discovery, not just the final clicks)?
   - Is the **real live app or real 3D engine** on screen (zero PowerPoint slides, zero `drawWireBox` cubes)?
   - Are both panes crisp dark mode with zero clipped/overlapping text?

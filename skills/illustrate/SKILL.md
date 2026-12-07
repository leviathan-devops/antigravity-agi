---
name: illustrate
description: "Self-contained pure-code visual-proof video engine triggered whenever the operator says 'illustrate', 'illustrate this', 'show me under the hood', or asks for a video showing how a system, cognitive process, hook kernel, memory graph, or backend actually works. Permanently forbids corporate PowerPoint slop, recycled Epoch Seal templates, and surface-level 'what happened' dot animations. Enforces the Iceberg-Crystal Under-the-Hood Standard: custom subject-specific Three.js WebGL2 + GLSL ASCII/Sobel phosphor machinery (or live split-screen cause-to-effect UI) synchronized with literal executed code, SQL queries, HTTP JSON payloads, math formulas, stdin->stdout IPC, and verbatim data extracted from disk/runtime, rendered at 1080p 24fps with player-safe captions (bottom >= 126px) and pure-code procedural spatial audio."
---

# `illustrate` — Pure-Code Under-the-Hood Visual-Proof Engine

> **Core Doctrine:** *"Prose is not proof. Code is closer to proof. Custom subject-specific machinery is proof. Open the hood while the engine is running and build visuals that depict the ACTUAL physical/logical machine you are explaining — NEVER recycle another project's 3D scene."*

---

## 1. When to Activate (Zero Negotiation)
Activate immediately whenever the operator says **"illustrate"**, **"illustrate how X works"**, **"show me what happened"**, **"open the hood"**, or asks for a visual explanation/video of an internal architecture, hook lifecycle, memory graph, agent reasoning trace, or runtime bug.

**Before designing a single frame:**
1. Pull the live TencentDB L2/L3 graph context card:
   - `tdai_kb_lookup(query="illustrate-skill-gold-standard visual-demo-gold-reference-trilogy")`
   - `tdai_csa_lookup(query="csa-illustrate-under-the-hood")`
2. Read the 3 gold examples catalog in [references/gold_examples.md](./references/gold_examples.md).
3. Extract **100% REAL DATA FROM DISK / LIVE RUNTIME FIRST** (verbatim `transcript_full.jsonl` steps, real SQLite rows, real `file:line` functions, real HTTP request/response JSON, real formulas, real flaws/edge cases). **Zero invented mock strings.**

---

## 2. The 7 Non-Negotiable Engineering Laws (Instant Fail If Violated)

1. **ZERO SCENE RECYCLING — CUSTOM SUBJECT-SPECIFIC GEOMETRY ONLY (MECHANICALLY ENFORCED):**
   - **FORBIDDEN (Instant Fail, `[EXIT=2]` in `render_illustrate.py`):** Copy-pasting Epoch Seal's Voronoi brain sphere, 512K containment rings, or 3 vault pillars and swapping labels for an unrelated system.
   - **MANDATORY:** Design 3D/2D geometry that physically represents **the actual system being explained**:
     - Firewall / hook pipeline → sandbox containment chamber, multi-lane data bus, mechanical blast-gate jaws slamming shut on bad packets / opening on valid packets, live `:8090` comparator bar chart with threshold laser, split live-vs-shadow monitors.
     - Memory compaction → token stream compressing into external storage vaults.
     - Graph / MCP workbench → live split-screen cause-to-effect view (`arsumbris_steps_1_to_10_live_1080p.mp4` style).
   - `assets/render_illustrate.py` mechanically refuses (`[EXIT=2] ILLUSTRATE_SCENE_RECYCLE_BLOCKED`) any non-Epoch-Seal HTML containing recycled Epoch Seal identifiers (`baseCorePos`, `seedMesh`, `vaultMeshes`, `mindGroup`, `512K Containment`, `COMPACTION #9`).
2. **SHOW *HOW* IT WORKS MECHANICALLY — NEVER SURFACE-LEVEL *WHAT*:**
   - Every stage displays literal hook entry/trigger lines (`file.py:line`), exact IPC/SQL/HTTP payloads, exact verbatim disk/runtime rows, and brutally honest accounting of real open bugs, blind spots, or untested seams.
3. **PLAYER SAFE-ZONE LAW (`bottom >= 126px` on `1920×1080`, `y <= 954px`):**
   - Pin ALL subtitles/captions at **`bottom: 126px`–`136px`** above an empty void-black safe margin (`bottom: 0..125px` MUST have ZERO text and ZERO essential UI).
4. **`@chetaslua` SINGLE-SUBSTRATE PURE-CODE AESTHETIC (ZERO SLIDE SLOP):**
   - Pure void-black (`#020204`) canvas, disciplined phosphor palette (`#E87848`, `#F45B72`, `#34D399`, `#38BDF8`, `#B794F4`, `#D8D8DC`), real Three.js WebGL2 + GLSL ASCII/Sobel directional edge shader, zero corporate PowerPoint cards or wireframe cubes.
   - **Active-Substrate Synchronization:** Every 3D motion (gate slam, comparator spike, monitor waveform, bus split) maps 1:1 to the literal code/SQLite event displayed on the left rail.
5. **PURE CODE — ZERO EXTERNAL DEPENDENCIES:**
   - Reuse ONLY the blank infrastructure assets in `assets/` (`three.module.min.js`, `three.core.min.js`, `ascii_shell.html`, `render_illustrate.py`). Zero external CDNs or downloaded models.
6. **ZERO COLLISIONS / ZERO OVERLAPS:**
   - Gentle camera framing (never swinging geometry over left code rail), `white-space: nowrap` HUD rows, strict label bounds clear of left rail (`width <= 900px`), top-right HUD, impact stamps, and bottom `126px` safe zone.
   - **GLSL-in-JS gotcha:** Never put `// \\` at the end of a GLSL single-line comment inside a JS template literal.
7. **MANDATORY VISUAL SELF-ITERATION & POST-ENCODE GATE:**
   - **Step A (Preview First — `<2s`):** Run `render_illustrate.py --html <file.html> --out <out.mp4> --preview`, open **ALL 6 preview PNGs via `read_file`**, verify subject-specific geometry + zero overlap + `bottom >= 126px` safe zone, fix any flaw BEFORE encoding.
   - **Step B (Full Encode — `1080p`, `24 fps`, H.264 + AAC):** Run `render_illustrate.py --html <file.html> --out <out.mp4> --duration <sec> --full`.
   - **Step C (Final MP4 Proof):** Verify `ffprobe` (`1920x1080`, `h264`, `yuv420p`, `24/1`, `aac`, exit `0`) AND open **>= 6 keyframes extracted directly from the final `.mp4`** via `read_file` before delivering the playable `file://.../out.mp4` link.

---

## 3. Self-Contained Bundled Assets (Infrastructure Only — Zero Pre-Built Scenes)
All runtime assets live inside `~/.gemini/config/skills/illustrate/assets/`:
- `assets/three.module.min.js` + `assets/three.core.min.js` — local Three.js WebGL2 ES module.
- `assets/ascii_shell.html` — blank reusable WebGL2 + GLSL ASCII/Sobel post-shader + `bottom: 126px` safe caption shell (throws `ILLUSTRATE_SHELL_UNIMPLEMENTED` until you implement custom subject geometry).
- `assets/render_illustrate.py` — parameterized CLI renderer (`--html`, `--out`, `--duration`, `--preview-times`, `--preview`, `--full`) with built-in **anti-recycle guard** (`exit 2`), local HTTP server, Playwright headless Chrome CDP capture, `ffmpeg` 1080p 24fps H.264 + procedural AAC stereo, `ffprobe`, and keyframe extractor.

---
name: vision-in-the-loop
description: "The render-LOOK law (ported from OMP + VISION_IN_THE_LOOP_ENGINEERING_BIBLE): verify ANY rendered visual artifact (CanvasApp chart, sidecar UI, dashboard, diagram, video frame, 3D render) by capturing the actual pixels and inspecting them via a vision-capable reader against a written expectation — NEVER by a count, exit code, DOM check, source read, or asking the operator to look for you. Use before ANY 'it renders / looks good / UI fixed' claim, whenever the operator sends a screenshot showing a defect, or whenever a count says PASS while pixels could be wrong."
---

# Vision-in-the-Loop — The Render-LOOK Law (Antigravity Edition)

**THE ONE LAW:** A preview not looked at is an unverified asset. A rendered artifact is verified ONLY by **RENDERING** it, **CAPTURING** the actual pixels, **OPENING** the capture with a vision-capable reader, and **READING** the pixels against a written expectation — **NEVER** by a source read, a unit test, a drawing count, an HTTP 200, or a prose assertion.

- **A count (`73 boxes`) proves geometry was CREATED; it proves NOTHING about whether the pixels match the spec.** The pixels are the only measurement.
- **NEVER ask the operator to visually verify UI for you.** You are the engineer; the operator is NOT your sidecar vision processor. Look at it yourself before reporting fixed.
- **IF THE OPERATOR SENDS AN IMAGE, THEY ARE SHOWING YOU A DEFECT.** Inspect it immediately, name the exact delta (what is wrong, where, how bad), root-cause it, fix the owner file/runtime, re-capture, and re-look until the new pixels confirm the fix. NEVER ask "what is this?" or "can you check if it works now?"

---

## The Three Inviolable Laws

1. **LAW 1 — THE EXTRACTION LAW:** Verify byte-exact evidence on disk (valid PNG/JPG, non-zero bytes, fresh mtime matching the post-fix render). Never judge from a stale screenshot, log line, or generator summary.
2. **LAW 2 — THE INDEPENDENT-READER LAW (TTFT + Anti-Self-Grading Hygiene):**
   - In long coding sessions (or whenever verifying your own visual fix), delegate `read_file(<png>)` to a dedicated vision-capable `research` subagent (`Model: "flash"`) that returns **text-only named-delta findings**.
   - This simultaneously prevents prompt-cache invalidation / 3–7x TTFT cliffs in the main thread AND prevents generator self-grading bias.
   - A text-only model or a silent/unconnected verifier MUST return `INCONCLUSIVE` / `FAIL` — **approve-by-default is strictly forbidden**.
3. **LAW 3 — THE NAMED-DELTA LAW:** "Looks good" and "looks off" are BANNED. Every verdict must cite:
   - What the **written expectation** required (from spec, written BEFORE rendering),
   - What the **actual pixels** show per region (top bar, panes, chart, overlays, axes, text, contrast),
   - Every **named delta** (`element + location + magnitude + defect class + root owner`), OR explicit `ZERO VISUAL DELTAS` after inspecting every region.

---

## The 8-Step Mandatory Loop (Every Visual / Render Change)

```
1. WRITE THE EXPECTATION (before rendering, from the spec):
   List every required element, its position, color, label, extent, and state.
2. RENDER:
   Drive the real live runtime surface (never a mock/stub).
3. CAPTURE:
   Capture the actual rendered pixels to a fresh path on disk.
4. OPEN & LOOK (independent vision-capable reader):
   Delegate `read_file(<png>)` to a `research` (`flash`) subagent with the written expectation.
5. ENUMERATE NAMED DELTAS:
   Compare every region against the expectation. Classify each delta:
   COMPUTE / GENERATOR | RENDER / PIPELINE | GATEWAY / TRANSPORT | ENVIRONMENT.
6. FIX THE OWNER FILE / ROOT CAUSE:
   Never paper over the capture or weaken assertions.
7. RE-RENDER + RE-CAPTURE + RE-LOOK:
   A fix is NOT a fix until fresh post-fix pixels confirm zero deltas.
8. REGRESSION SWEEP:
   If the fix touched a shared pipeline, re-verify every sibling surface it feeds.
```

---

## The 8 Defect Classes (What Counts & Unit Tests Cannot Catch)

- **WHITE SCREEN / BLANK / EMPTY** — HTTP 200 or `count > 0`, yet the rendered frame is solid white, solid black, or missing content (e.g., sidecar gateway `ERR_INSUFFICIENT_RESOURCES`, missing `?token=`, blocked iframe, async draw not yet flushed).
- **FAT-BLOCK / FULL-RANGE PARTITION** — Zones drawn as full-height slabs crushing candles instead of thin bands at actual price levels (`count` says `5 boxes` PASS; pixels show garbage).
- **COLOUR-LADDER MISMATCH** — Spec calls for distinct semantic colors (e.g., RES=RED / MID=ORANGE / SUP=TEAL), pixels collapse to one color or fail dark-mode contrast (`--muted` shadcn collision).
- **CLUSTER** — All zones/markers piled at one price instead of spanning the real range.
- **OFF-SCREEN / CLIPPED** — Anchors outside the visible time/price window or clipped by container height (`height: 100%` chain broken).
- **SCALE BLOWOUT** — An overlay/plot forces the Y-axis far beyond price bars, flattening candles to a horizontal line.
- **DISCONNECTED FORECAST** — Projected path starts in empty space instead of spot/anchor.
- **OVERLAP / CLUTTER** — Labels, badges, or boxes stacked unreadably on top of price or each other.

---

## Antigravity Live Verification Rigs

### 1. CanvasApp (Live Session-Scoped Antigravity Sidebar — Primary Rig for example-project/Pine)
- **Live control + status:** `canvas_app_plugin(target="session", conversationId="<conv-id>", verb="status")`
  - Verify `liveUiClients >= 1`, `sessionClients >= 1`, `health.{server,station,rail,room}.up === true`, and `liveUi.pine.shellLoaded === true`.
- **Load & run script on live sidebar:** `canvas_app_plugin(target="session", verb="load", pine="/abs/path/to/script.pine")` (or `verb="asset"`, `verb="tf"`, `verb="week"`, `verb="run"`).
- **Capture pixels:** `canvas_app_plugin(target="session", verb="shot", out="/tmp/<semantic_name>.png")`.
  - Check `captureMode` (`live-canvas` when the sidebar pane is visible and sized >100×100; note that `viewport: {width:0, height:0}` means the sidebar tab is backgrounded/collapsed).
- **Inspect pixels:** Invoke a `research` (`flash`) subagent to call `read_file("/tmp/<semantic_name>.png")` and return a named-delta verdict.
- **Hard bans for example-project/Pine testing:** Never substitute headless shadow viewports or `antigravity_ui` shadow panes for live CanvasApp sidebar verification.

### 2. Other Antigravity Sidecar UI Plugins (Non-CanvasApp)
- Use `verify_sidecar_plugin.py` (from `antigravity-sidecar-plugin-verify` skill) for mechanical 8-gate sidecar verification + `wide_1200x800.png` & `narrow_520x800.png` captures, AND always inspect every captured PNG via a `research` (`flash`) subagent.
- If ANY sidecar shows a blank white screen in Antigravity Desktop, check `~/.config/Antigravity/logs/main.log` for `net::ERR_INSUFFICIENT_RESOURCES` or `Failed to proxy request` and check `ss -tnp` for Electron NetworkService (`SimpleURLLoaderWrapper`) socket starvation from leaked SSE streams.

### 3. Pine-IDE / PineTS Traps (When Chart Shows Nothing)
Isolate render vs compute with a trivial `box.new` / `plot(close)` smoke check:
- **AUTO-RERUN RACE:** The IDE `AUTO 120ms` timer re-runs continuously; toggle AUTO off when deterministic frame capture is required.
- **RELOAD WIPES STUDY:** Reloading clears the drawn study until `RUN` / `load` is invoked again.
- **ASYNC DRAW LAG:** Station returning `boxes: N` does NOT guarantee the canvas has painted yet — verify `canvases > 0`, `barsLoaded > 0`, and LOOK at the capture.
- **PineTS transpiler traps:** `ta.*` or `request.security` inside conditional functions or `for` loops, nested ternaries, or shadowed param names produce 0 drawings silently.

---

## False-Green Killers (Strictly Banned Claims)

- `boxes: 5` / `errs: []` is **NOT** a render verification — LOOK at the PNG.
- `curl 200 OK` is **NOT** a UI verification — LOOK at the PNG and check `liveUiClients` + `main.log`.
- Source code inspection (`the script sets color.red`) is **NOT** a pixel verification — LOOK at the PNG.
- DOM existence (`canvas count = 14`) is **NOT** a visual PASS — LOOK at the PNG.
- When counts/logs and pixels disagree, **THE PIXELS ALWAYS WIN**.

## Stop Condition

A visual fix or render claim is DONE **only** when:
1. A fresh post-fix capture exists on disk,
2. An independent vision-capable reader has opened that PNG and verified every region against the written expectation with **zero unresolved deltas**, and
3. The live runtime telemetry (`liveUiClients`, logs, exit codes) agrees with the pixels.

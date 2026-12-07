---
name: computer-use-virtual-display
description: "Create and drive the agent's own floating virtual display on the host — proven working recipe (nested Weston + launcher script), pilot GUI apps with xdotool+vision, zero contact with the operator's display. Use for ANY host GUI automation and copilot-build sessions. Includes the exact working settings and the known cosmetic limits."
---

# Computer-Use Virtual Display — the agent's own floating GUI surface on the host

**STATUS: PROVEN WORKING (2026-09-19 copilot-build session end to end; 2026-10-13 v2 multi-agent hardening + chromium loop: window-scoped capture → vision read → typed input, all on :5).**

**Launcher script v2 (use it — do not improvise):**
`~/.omp/agent/managed-skills/computer-use-virtual-display/scripts/agent-display.sh up|app|appwl|shot|status|down`

**MULTI-AGENT LAW (2026-10-13, operator-mandated, 7 parallel rigs on one host):**
every agent sets its OWN `AGENT_DISPLAY_ID` (e.g. `export AGENT_DISPLAY_ID=tv-dash`).
State is per-instance under `/tmp/agent-displays/<id>/` — slot, pidfile, log, dbus
runtime, chrome profile. The v1 shared files (`/tmp/agent-display.slot`,
`/tmp/weston-agent*`) are ABANDONED legacy: never read them, never write them
(reading them aims your input at a SIBLING's display). `down` kills ONLY your
instance's process group — never `pkill -f weston`. Browsers MUST pass
`--user-data-dir=/tmp/agent-displays/<id>/chrome-profile` (else 7 agents fight
one host profile lock). Measured v1 carnage this session: sibling `up` did
`rm -rf` on the shared runtime dir → dead weston, stale X5 socket, no owner.

**The problem this kills:** GUI automation through the operator's display moves THEIR cursor, steals focus, and `computer.window.screenshot()` dies on "Wayland capture requires wayland-pipewire feature". All measured 2026-09-19.

**Lineage:** container-virtual-display (`dbus → Weston|Xvfb`, GPU, "Interactive CDP pointer work needs Weston" — the TradingView canvas lesson) + example-project tv-browser-mcp (CDP on a headed display invisible to the user).

## When to use

- ANY host GUI automation: dashboards (AO desktop), browsers, installers
- Copilot-build: the agent drives a GUI inside the floating weston window; the operator watches/minimizes
- NOT for: heavy WebGL → `container-virtual-display` (isolated /tmp/.X11-unix + NVIDIA EGL); snap apps (confinement-blocked on ANY foreign display)

## THE WORKING RECIPE (exact settings — every line load-bearing)

```bash
~/.omp/agent/managed-skills/computer-use-virtual-display/scripts/agent-display.sh up
# -> AGENT_DISPLAY=:<slot> (weston picks :3+; GNOME squats 0-2)
# -> a "Weston Compositor" floating window appears on the operator's screen

# launch a GUI app INTO the surface (Electron example):
agent-display.sh app /usr/lib/agent-orchestrator/agent-orchestrator --ozone-platform=x11
# X/GTK apps: env -u WAYLAND_DISPLAY GDK_BACKEND=x11 REQUIRED (else they leak
# Wayland-native onto the operator's desktop and crash inside weston)
```

## LAWS

1. NEVER xdotool/click/type on :0/:1/:2 — the operator's. The agent DISPLAY comes from `agent-display.sh up`, always.
2. Scope EVERY command: `DISPLAY=:N xdotool ...`, `import -display :N -window <win>`.
3. Snap apps: confinement-blocked on foreign displays. Non-snap only, or the container skill.
4. No VNC/websocket/remote anything. The view window is a real local X window.
5. The omp `computer` facade (AT-SPI/pipewire) is NOT the channel here — it is blind inside nested surfaces and capture-blocked host-wide. Channels: xdotool (input) + import (capture) + vision/tesseract (read) + CDP (browsers).
6. ANY code change in a repo: use the first-class `ripwire` tool (`tool.ripwire`) BEFORE editing — orient/expand/impact, then edit-check/situ. (Verified available via eval `tool.ripwire` even when absent from the static function list.)

## THE DRIVE LOOP (proven on the AO desktop, end to end)

```bash
SLOT=$(cat /tmp/agent-display.slot)
WIN=$(DISPLAY=:$SLOT xdotool search --name "Agent Orchestrator" | head -1)
DISPLAY=:$SLOT xdotool windowactivate $WIN
import -display :$SLOT -window $WIN /tmp/shot.png
# READ the shot with model vision; measure the target in DISPLAYED coords;
# convert: real = displayed * (original_w / displayed_w)  ← e.g. x1.044
DISPLAY=:$SLOT xdotool mousemove --window $WIN <x> <y> click 1
DISPLAY=:$SLOT xdotool type -- "text"
DISPLAY=:$SLOT xdotool key --window $WIN Return
```

- Coordinate law: ALWAYS scale image-read coords back to window pixels. A missed click = recompute, never retry blind.
- Dialogs: keyboard first (`key Escape`); tesseract `tsv` word-boxes for button coordinates (`convert -negate -resize 200%` for dark-on-dark text).
- Eyes: model vision on PNGs is primary; tesseract fallback.

## KNOWN COSMETIC + LIMITS (measured, not fixable without leaving vanilla)

- Electron menu bar (File/Edit/View/Window/Help row): **upstream app chrome**. F11 does NOT toggle it in AO; wmctrl fullscreen does not; `--kiosk` does not. Only patching upstream app.asar removes it — rejected under vanilla mandates. It is a 24px dark strip; ignore it.
- AO quirks (upstream, vanilla): +Task dialog shows an "omp model discovery: invalid character" error (omp model-list probe emits non-JSON; default-model path unaffected); "No supported editor found" toast (no editor registered for file-open routing).
- weston X0 fatal bind on GNOME → the lock fabrication in the script. Root cause: GNOME Xwayland holds the sockets, no lock files.
- CLI-spawned sessions (`ao spawn`) are standalone TUIs: sidebar-visible but NOT wired into the dashboard's task threads — only +Task/Orchestrator-button sessions get thread/task integration. Vanilla behavior.
- AO's orchestrator system prompt ("coordinate work, not perform implementation") is upstream role framing, not a security boundary — the agent keeps full tool access.

## Teardown

`agent-display.sh down` (kills weston + children). The operator's display is never touched.

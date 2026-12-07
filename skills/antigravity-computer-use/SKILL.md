---
name: antigravity-computer-use
description: "Antigravity Computer Use (`antigravity_ui` MCP) — the DEFAULT whenever the operator says 'computer use', 'look at the sidebar', or 'inspect Antigravity'. Drives, inspects, and screenshots ANY live Antigravity plugin (example-project Dashboard, canvas_app1, canvas_app2, Semantica Studio, Context Window, Jarvis Cortex, Ars Umbris Studio, TencentDB Studio, Container Terminal) inside a private per-session shadow viewport without hijacking operator focus. Distinct from `agent-computer` (`computer` MCP), which is strictly for external Linux desktop/terminal runtimes outside Antigravity."
---

# Antigravity Computer Use (`antigravity_ui`)

**DEFAULT ROUTING LAW:**
- **"computer use"** / **"look at the sidebar"** / **"Antigravity desktop app"** → ALWAYS **`antigravity-computer-use`** (`antigravity_ui` MCP).
- **"agent computer"** → ONLY the external Linux desktop/terminal runtime outside Antigravity (`agent-computer` / `computer` MCP).

**HARD LAW (P0 — Non-Disruptive View Isolation):**
NEVER click, type, scroll, or switch tabs on the operator's foreground Antigravity Electron window. Doing so steals keyboard focus, wipes active chat drafts, and hijacks the operator's screen (recorded P0 failure: `antigravity-journal#micro/debug-log`).

`antigravity_ui` (MCP server `antigravity-ui` v2.1, `antigravity-computer-use`) enforces this **mechanically**:
- **Dynamic CDP auto-discovery:** Probes `ANTIGRAVITY_CDP_PORT` → `:9229` → line 1 of `~/.config/Antigravity/DevToolsActivePort` (works even when Desktop starts with `--remote-debugging-port=0`, e.g. `:12775`).
- **All interactive actions** (`open_plugin`, `open_url`, `click_text`, `click`, `type`, `key`, `scroll`, `screenshot`, `eval`, `console`) run inside a **private per-session offscreen shadow viewport** (headless Chromium at `1440×900` or custom `520×800` aux-pane width) connected directly to the live Antigravity plugin sidecar.
- **Session-scoped sidebar inspection & tab control:**
  - `{"action": "sidebar_tabs", "conversationId": "<uuid>"}` — read-only passive truth distinguishing `mountedInSession` vs `mountedMainOnly` vs `configuredAuxPanes`.
  - `{"action": "open_sidebar_tab", "plugin": "canvas_app2", "conversationId": "<uuid>"}` (or `sidecarUrl`) — opens/focuses a sidebar tab strictly inside the active Desktop conversation (mechanically refuses sibling sessions with `CROSS_CONVERSATION_HIJACK_REFUSED`), preserves `document.activeElement` + cursor selection (zero chat focus steal), and re-polls `/json/list` to return honest `mountedInSession` + `pillMarkdown`.
- **Foreground mutations are mechanically refused** (`AGY_UI_FOREGROUND_HIJACK_REFUSED`).
- **Passive read-only observation** (`status`, `plugins`, `sidebar_tabs`, `targets`, `peek_operator_window`) never touches focus, cursor, or active view.

## Standard Zero-Hijack Workflow

1. **Discover live plugins passively:**
   ```json
   {"action": "plugins"}
   ```
2. **Open any plugin in your private shadow viewport** (pass `conversationId` for session-scoped plugins like `context-window`, `container-terminal`, or `canvas-app`; pass `width: 520, height: 800` to test narrow Aux Pane layout):
   ```json
   {"action": "open_plugin", "plugin": "example-dashboard", "width": 1440, "height": 900}
   ```
3. **Interact & inspect with zero operator disruption:**
   - `{"action": "click_text", "text": "AGENT"}`
   - `{"action": "click", "selector": "..."}` or `{"action": "click", "x": 300, "y": 200}`
   - `{"action": "type", "text": "..."}` / `{"action": "key", "key": "Enter"}` / `{"action": "scroll", "deltaY": 400}`
   - `{"action": "console"}` (check JS errors/exceptions)
   - `{"action": "screenshot"}` → open `savedPath` with `read_file` to inspect actual pixels!
4. **Clean up when done:**
   ```json
   {"action": "close"}
   ```

## Distinction from `agent-computer`
- **`antigravity-computer-use` (`antigravity_ui` — default for "computer use")**: Zero-hijack computer use for **Antigravity itself, the sidebar, and all live Antigravity plugins**.
- **`agent-computer` (`computer` — ONLY when explicitly named "agent computer")**: Spawns and drives an external isolated Linux desktop/terminal/filesystem (`weston-x11`) outside Antigravity.

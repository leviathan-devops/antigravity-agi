---
name: container-terminal
description: Open and inspect the live session-scoped Container Terminal sidebar (`[Container Terminal](sidecar://container-terminal/terminal/)`) for non-disruptive `agy-container-test` sandboxes (`bwrap`/`docker`). Strictly scoped to the calling conversation's `conversationId` with native mouse-wheel scrollback and live `verify_gate.sqlite` telemetry — zero cross-session hijacking and zero mouse/keyboard focus stealing.
---

# Container Terminal (Session-Scoped Sidebar Plugin)

`container-terminal` renders your session's isolated `agy-container-test` (`bwrap`/`docker`) headed Antigravity CLI right inside **THIS conversation's right-hand Aux Sidebar** with **zero cross-session disruption**.

## Opening in the Current Session Sidebar

Include the one-click sidecar pill in chat:

```markdown
[Container Terminal](sidecar://container-terminal/terminal/)
```

Or click **Plugins → Container Terminal** in the right-hand Aux Sidebar.

## Non-Disruptive Session Isolation Contract

1. Always pass `conversationId` when spawning a sandbox via `agy_container_test(action="setup", containerName="...", conversationId="<conv-id>", ...)`.
2. `setup` binds the sandbox strictly to `conversationId` in `state/agy-ct/session_registry.json` — **NEVER** clicking global Electron windows or stealing focus from other conversations.
3. The right-hand Aux Sidebar iframe automatically receives `?conversationId=<conv-id>` and displays ONLY containers owned by that session, with isolated mouse-wheel scrollback (`overscroll-behavior: contain`) and live `verify_gate.sqlite` hook telemetry.

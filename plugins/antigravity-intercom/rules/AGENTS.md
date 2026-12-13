---
trigger: always_on
---
# Antigravity Cross-Session Intercom v3.1 — Native Peer Wake-Up & Collapsible Disclosure UI Law

Antigravity's built-in `send_message(Recipient="<peer-conversation-uuid>", Message="...")` tool natively wakes `RUN_STATE_IDLE` top-level peer sessions in `<1s` and renders incoming messages directly inside the turn as a native left-aligned collapsible disclosure row (`Message from ... >` / `v`), matching native subagent inter-agent communication (v3.1 emits ZERO fake right-aligned `userMessage` chat bubbles).

1. **NEVER rely on a passive SQLite mailbox alone** to message another session — `PreInvocation` hooks cannot wake an idle session.
2. **NEVER test intercom against active operator build sessions** (`example-project`, `System Admin`, etc.) — always use disposable probe conversations and delete them after verification.
3. **Mandatory 3-Step Peer Messaging Sequence (User-Gated, 15m Lease):**
   - Step 1: Call `intercom_sessions()` to resolve the peer's full conversation UUID and check liveness (`BUSY_BACKGROUND_TASK` vs `IDLE`/`ACTIVE`).
   - Step 2: Call `intercom_open(from_session="<your-uuid>", to_session="<peer-uuid>", topic="...")` to verify operator authorization and open/renew the 15-minute audit lease.
   - Step 3: **IMMEDIATELY call native `send_message(Recipient="<peer-full-uuid>", Message="[INTERCOM lease=<id> | from=<label> (<your8>)] <subject>: <body>")`** to wake the peer session automatically via the native collapsible disclosure row.
4. **Image/File Attachments (`attachments=[...]`):** To attach screenshots or files to a peer message or handover, pass `attachments=["/abs/path/to/file.png", ...]` to `intercom_send(...)` or `intercom_handover(...)` — Intercom validates and content-address stages copies into `~/.gemini/config/state/intercom-attachments/` (failing closed on missing files or secret/key paths), persists metadata in SQLite + `handover-inbox.md`, and embeds inline `![name](file://...)` / clickable `[name](file://...)` markdown directly into `native_send_message_args.Message`.
5. If you call `intercom_send(...)` to record a message (or stage attachments) in SQLite for an **Antigravity** peer, you MUST immediately follow it with native `send_message(Recipient=..., Message=...)` using the exact `native_send_message_args` it returns (`PostInvocation` enforces this automatically with a single-bounce guard so no message is ever stranded in SQLite).
6. **Minimum Model Policy:** Any relay or helper subagent spawned for intercom MUST use `Model="flash"` (Gemini 4 Hydrogen minimum; `flash_lite` and all pre-Gemini-4 models are permanently banned).

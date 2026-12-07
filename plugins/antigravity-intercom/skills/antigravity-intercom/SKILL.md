---
name: antigravity-intercom
description: User-gated, 15-minute auto-expiring cross-session intercom (v3.1) powered by Antigravity's native send_message peer wake-up transport (rendering incoming peer messages as clean left-aligned collapsible disclosure rows matching native subagent inter-agent communication, with ZERO fake right-aligned userMessage chat bubbles), backed by SQLite WAL lease/bridge-grant audit and PostInvocation native-push enforcement.
---

# Antigravity Cross-Session Intercom (v3.1 — Native `send_message` Wake-Up + Collapsible Disclosure UI)

## Hard Laws
1. **Native `send_message` Is the Live Push Transport:** Antigravity's built-in `send_message(Recipient="<peer-full-uuid>", Message="...")` tool natively wakes `RUN_STATE_IDLE` top-level peer sessions in `<1s` and delivers `[Message] ... priority=MESSAGE_PRIORITY_HIGH` directly into the peer's trajectory as Antigravity's native left-aligned collapsible disclosure row (`Message from ... >` / `v`), matching native subagent inter-agent communication.
2. **Purely Cosmetic Disclosure UI Law (v3.1):**
   - `PreInvocation` and `SessionStart` hooks emit **ZERO** `{"userMessage": ...}` chat bubbles — never cluttering the user's right-aligned human prompt lane with raw `[INTERCOM MESSAGE RECEIVED — ...]` metadata blocks.
   - Auto-hydration (`AUTO_HANDOVER_HYDRATED_OK`) and SQLite fallback delivery use plain `{"systemMessage": {"systemMessage": ...}}` strictly capped at `<=14,336B` with atomic fat-to-file spill (`last-handover-full.md`).
   - Sender's wrapped `PostToolUse(matcher="send_message")` records pending `intercom_ui_cards` audit rows in SQLite WAL, and `PreInvocation` cleanly acknowledges them without injecting duplicate user bubbles.
   - `is_top_level_session()` strictly excludes subagent transcripts (no initial `USER_INPUT` step) so subagent traffic is never hijacked.
   - `_infer_brain_dir(payload)` reads `transcriptPath` so Desktop (`~/.gemini/antigravity/brain`), CLI (`~/.gemini/antigravity-cli/brain`), and IDE (`~/.gemini/antigravity-ide/brain`) work identically.
3. **User-Gated (Deny-by-Default):** Never open an intercom lease unless the operator explicitly authorized it in either session's last 3 `USER_INPUT` turns (`INTERCOM_USER_AUTH_REQUIRED`). Newer revocation strictly overrides prior approval.
4. **15-Minute Auto-Expiry (`900s` Hard Cap):** Every lease auto-expires after 15 minutes (`INTERCOM_LEASE_EXPIRED`) with a 40-message anti-loop circuit breaker.
5. **Validated Staged Attachments (`attachments=[...]`):** Both `intercom_send` and `intercom_handover` accept `attachments: list[str]` (up to 8 files, `<=25 MB` each). Files are validated fail-closed (`INTERCOM_ATTACHMENT_NOT_FOUND` on missing files, `INTERCOM_ATTACHMENT_FORBIDDEN` on secret/key/credential/harness-DB paths including symlink targets), content-address staged under `~/.gemini/config/state/intercom-attachments/<sha16>_<name>`, persisted in SQLite (`attachments_json`) and `handover-inbox.md`, and rendered as inline `![name](file://...)` + clickable `[name](file://...)` markdown inside `native_send_message_args.Message` so the recipient sees them natively inside the collapsible disclosure row and can inspect them via `read_file`.
6. **Zero Stranded Passive-Mailbox Messages:** If you log via `intercom_send(...)`, you MUST immediately follow with native `send_message(Recipient=..., Message=...)` using the returned `native_send_message_args`. `PostInvocation` enforces this mechanically with a single-bounce `force_continue` (`INTERCOM_NATIVE_PUSH_REQUIRED`).
7. **Zero Active-Session Testing Law:** **NEVER** send test or probe messages to live operator build sessions (`example-project`, `System Admin`, `Operator Personality Graph`, etc.). Always test exclusively on disposable isolated conversations created for the test, verify the actual rendered pixels in the Desktop UI (`https://127.0.0.1:24353/c/<probe-id>` via offscreen Playwright — zero foreground hijack), and delete all probe conversations immediately afterward.

## Mandatory 3-Step Workflow
1. `intercom_sessions()` — Resolve peer full UUID, friendly label, and true `liveness` (`ACTIVE`, `BUSY_BACKGROUND_TASK`, `RECENT`, `IDLE`).
2. `intercom_open(from_session, to_session, topic, ttl_sec=900)` — Verify operator authorization and open/renew the 15-minute audit lease.
3. **`send_message(Recipient="<peer-full-uuid>", Message="[INTERCOM lease=<id> | from=<label> (<your8>)] <subject>: <body>")`** — Native Antigravity tool; wakes an idle peer in `<1s` and renders cleanly inside the peer turn's native collapsible disclosure row (`Message from ... >` / `v`).

## Optional Audit / Read Tools
- `intercom_send(...)` — Audit-logs to SQLite under lease/40-msg cap and returns `native_send_message_args` (does NOT wake peer until you call native `send_message`).
- `intercom_read(session_id, peer_session, since_seq, unread_only)` / `intercom_status(session_id)` / `intercom_close(actor_session, peer_session, reason)`.

## Practical Notes
- Sessions created/restarted after v2.1 deploy automatically load the wrapped `PostToolUse(send_message)` hook (instant bubble before the recipient's first tool call). Legacy already-open sessions retain cached `hooks.json` until restarted, while any recipient still receives the uncollapsed bubble via the `transcript_tail` fallback on `PreInvocation`.
- Active mid-turn peers queue incoming `send_message` steps until the current tool/step boundary completes (never interrupting an active tool call mid-execution).

---
name: update-relevant-threads
description: "Update the EXISTING relevant journal threads with a session's durable context (evaluate per thread what belongs; new thread only as justified last resort, plus vm/session-dump sweep). Use when the operator says update the threads, sync threads, or record this session."
---

# Update Relevant Threads — the meta process

Update the EXISTING journal threads whose topics relate to a session's new data: evaluate, per thread, whether and what should be added. Append-only law: NEVER rewrite, reorder, or delete; corrections are NEW entries. User-gated: the operator's order to "update threads" is the gate.

## The store (mechanical facts)
- SQLite: `~/.omp/threads/store.sqlite` — tables `threads` (slug, kind, status, purpose, body, updated_at) and `entries` (slug, ts, title, tags, body, origin).
- `sqlite3` CLI is ABSENT on this host — use `python3` + `sqlite3` module.
- Entry format inside `threads.body`: `## [YYYY-MM-DD HH:MM] Title` then a `tags:` line, then body. Timestamps UTC.
- Sync BOTH surfaces per append: INSERT an `entries` row AND append the same block to `threads.body` (with `updated_at = CURRENT_TIMESTAMP`).
- No secrets, ever. Paths/fingerprints only.

## The 8-step meta process
1. INVENTORY: query all threads `(slug, kind, status, purpose, length(body))`. This is the candidate set. It is NOT a license to write to all of them.
2. RELEVANCE EVALUATION (the core step — per EXISTING thread): ask "does this session's data relate to this thread's stated purpose, and what specifically belongs there?" Decisions are per-thread and three-valued: ADD (with the shaped content), NOTHING (topic absent — record that you evaluated and skipped), or POINTER (a 3-5 line reference to where the full record lives). A session typically ADDs to 1-3 threads; most threads get NOTHING.
3. SHAPE per thread: content cut to the thread's purpose — corp decisions to the corp thread, tool/system mechanics to the system thread, build receipts to the build's log thread. 5-15 lines, conclusions not transcript, numbers + paths + exit codes over prose.
4. APPEND in relevance order (most-relevant first): write the entry block to each matched EXISTING thread (both `entries` row and `body` tail).
5. NEW THREAD = LAST RESORT, not a default. Only when NO existing thread's purpose can hold the content even shaped. Justification is mandatory in the report ("no existing thread covers X"). If created, it takes the shaped build-receipts only — never a dump of everything the session touched.
6. VM-DUMP SWEEP: locate session/vm dumps (glob `RECOVERED-*`, `*dump*`, `X-OPENCODE-*`, crash artifacts). Add ONE inventory entry (path + size + what it is + recovery state) to the most relevant EXISTING thread (session-recovery/harness history thread if one exists).
7. VERIFY: read back the last entry of every touched thread; keyword discoverability check (2-3 keywords must hit the body); entry counts before/after.
8. REPORT: per thread — ADDED (title) / NOTHING (why) / POINTER (target); dumps recorded; any new thread with its justification.

## Anti-patterns
- Creating a new thread and stuffing all session context into it while existing topical threads go untouched (THE failure this skill exists to prevent).
- One identical wall-of-text pasted to every thread.
- Rewriting `threads.body` wholesale (itemized appends only).
- entries-row-only or body-only writes (sync both or index and text diverge).
- Local timestamps (UTC only). Secrets in entries. Dumps described from memory but never by path.
- Skipping the evaluation record: "NOTHING" decisions are part of the process and cited in the report.

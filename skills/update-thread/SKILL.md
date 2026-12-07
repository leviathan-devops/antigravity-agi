---
name: update-thread
description: Update the relevant journal threads with working context after important events. Use when the user says "update the threads", "log this to the thread", "record this in the journal", "/update-thread", or after any milestone, fix, battery, deploy, or incident that future sessions must find via memory search.
---

# Update-Thread — Working Context Into the Right Threads, One Command

**Announce:** Using update-thread skill.

After an important event, the agent figures out WHICH threads own the
context and appends a dense working-context entry to each — the user just
fires the command. Never asks "which thread"; determines it from the work.

## STEP 0 — Read the registry (never from memory)

OMP: `bun ~/Workspace/OMP/threads/omp-threads.ts threads`
(sqlite `~/.omp/threads/store.sqlite`; syncs mimo first). Only **omp-origin**
OPEN threads are append targets. mimo-origin rows are 1-way mirrors — do not
`to` them (CLI exits 2). If no omp thread fits, STOP and ask (`/journal open
<name>`). Never write `~/.local/share/mimocode/memory/global/MEMORY-journal*`.

## STEP 1 — Gather the session context (first-hand, this turn)

- `task list` — what moved (started/done/blocked since last update)
- `git status --short` + `git log --oneline -3` — what changed on disk
- The work just done: files written/edited, batteries run, artifacts
  produced, errors hit — from THIS conversation, not memory
- The checkpoint tail (if the session has one) for standing context

## STEP 0b — Know the THREE thread surfaces (navigate all 3)

1. **THREADS** (the registry): `bun ~/Workspace/OMP/threads/omp-threads.ts threads` — which slug owns the context.
2. **MICRO-THREADS** (branched sections inside a thread's .md — `## ToC` + `## Main` + `## Micro Threads`):
   - `… omp-threads.ts **micro-thread** list <slug>` · `micro-thread toc <slug>` · `micro-thread read <slug> <name>`
   - `… omp-threads.ts **micro-thread** append <slug> <name> "<title>" "<tags>" "<body>"` — a sub-thread for a distinct sub-topic (a design decision, a model setup) that would drown the Main stream. Same append-only laws.
3. **THREAD DB** (objects — `thread_objects` in the same sqlite, via `~/.omp/agent/bin/thread-obj`):
   - `thread-obj add|list|set|get|rm <slug> <kind> <key> …` for kinds `task|file|commit|repo|tool|plugin|agent|…`
   - A journal/micro entry that references an object cites `kind/key` — never inline the blob. Heavy/manual data (task queues, file registries) lives HERE — not in mnemopi, not in prose.

Main-zone law: `to`/`append` auto-inserts before `## Micro Threads` — entries never leak into micro sections.


## STEP 2 — Route context to threads (the mapping)

Match each unit of work to the thread whose Purpose row owns it:

- Container-testing tool, firewall, image, key-pool, batteries, CT
  provenance → `container-testing`
- Machine/session-level system changes (config, plugins, model pins,
  scheduler, binary findings) → `system-changelog`
- Anything else → its topic thread if open, else STOP and ask

One event can land in MULTIPLE threads (e.g. a firewall fix = the
mechanism in `container-testing` + the system-change line in
`system-changelog`). Each entry is scoped to what that thread owns —
never paste the same body twice; write per-thread bodies.

## STEP 3 — Append (the entry contract)

```bash
bun ~/Workspace/OMP/threads/omp-threads.ts append \
  <slug> "<title>" "<tags>" "<body>"
```
The CLI writes `## [YYYY-MM-DD HH:MM] title` + tags + body into the omp
thread. mimo files must be byte-identical after the call.

Laws (inherited from the journal system — violations fail the update):
1. APPEND-ONLY — never rewrite, reorder, or delete. A correction is a
   NEW entry referencing the old one by date+title.
2. NO SECRETS — fingerprints (sha prefix) and paths only. Never keys,
   tokens, passwords, or full credential strings.
3. DENSE, not chatty — facts, file:line anchors, measured numbers,
   verdicts. No play-by-play, no deliberation log.
4. EVIDENCE OR QUALIFY — a claim carries its command output / artifact
   path / measured number, or is marked UNVERIFIED.

## STEP 4 — Confirm back

Report per thread: the entry title line + one-line content summary. If a
step-0 lookup found no fitting thread, report that instead with the
recommended action (open vs main-stream).

## EXAMPLES

Operator: "update the threads" after a firewall fix + battery → routes
mechanism + battery verdict to `container-testing`, the config/state
change line to `system-changelog`. Two entries, two bodies, one command.

Operator: "/update-thread container-testing" → skips routing, gathers
CT-relevant context only, appends to that thread.

Operator: "/update-thread goalmode-cards pinned the goal spec" →
appends the given context to that thread (explicit text wins over
gathered context; still formatted per the contract).

## TROUBLESHOOTING

- Registry file missing → STOP, report it (the journal system itself is
  broken — do not improvise paths).
- Event spans no open thread → ask: open a thread, use the main stream,
  or drop. Never silently skip.
- Entry would duplicate the last entry → skip with a one-line note
  (append-only does not mean append-redundant).
- Secret-shaped content in the gathered context → redact to fingerprint/
  path form before writing; note the redaction.

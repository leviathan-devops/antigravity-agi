---
name: e2e-dogfood-crash-test
description: Mandatory default E2E dogfood crash-testing modus across Antigravity, OMP, DeepSeek, and self-hosted agents. Replaces unit tests and synthetic mocks with live runtime, real consumer surface, adversarial fault, process-mtime reload, and out-of-band persistence verification before any completion claim.
---

# E2E Dogfood Crash-Testing — Default Verification Modus

> **Operator Law (2026-12-25 & 2026-12-26):** Unit tests, mocks, `--dry-run`-only checks, and direct sub-component probes NEVER prove a system works. **DOGFOOD CRASH-TEST EVERYTHING END-TO-END** through the real deployed runtime before claiming done.

## The 6 Mandatory Crash-Test Gates (Run All Applicable — Leave ZERO Open Gaps)

1. **Real Consumer Entrypoint (Never Bypass the Caller):**
   - Drive the **actual surface the operator uses**: real Discord `#testing` (`1585370614649196685`) post, real `omp --mode acp` / `agy acp --stdio` session, real HTTP/Unix socket bridge, real CLI wrapper (`env -i` clean shell test), real systemd daemon.
   - If you modified an agent profile (`SYSTEM.md`, `mcp.json`, `config.yml`), run an **isolated `--no-session` real model turn** against the live model endpoint proving the model itself natively calls the new tool/contract — never stop at probing the MCP server directly.

2. **Live Process Reload & Mtime Parity Check:**
   - Whenever you edit a prompt, config, hook, or service unit, check `ps -eo pid,lstart,args` on the running process against the edited file's mtime (`stat`).
   - If the live PID booted **before** your edit, wait for active slot idle (e.g. `:18081/slots` `is_processing == false`) and recycle cleanly (`--resume` / `systemctl --user restart`) so the running memory actually matches disk.

3. **Adversarial & Negative Control Crash Probes:**
   - **Failure / Rejection control:** Inject an explicitly forbidden input (`acp.run` in self-contained mode, unauth `--tier medium`, injected `sk-ant-...` secret string, Hop-2/Hop-3 cross-bot reply) and verify the guard **rejects/scrubs fail-closed** with the exact named token.
   - **Restart survival:** Restart the daemon while work/state exists (`KillMode=process`, WAL SQLite, `bootBackfill` watermark) and verify zero mid-flight kills, zero stale message resurrections, and `systemctl --user is-active == active`.

4. **Out-of-Band Persistence & Side-Effect Proof:**
   - Never trust an API `200` alone. Independently verify the real downstream state: SQLite `resolved_at NOT NULL` / FTS5 hits `> 0`, Brain-1 TDAI `accepted_ids`, Brain-3 Threads mirror file, or actual Discord `message_id`.
   - For ANY visual artifact (PNG, chart, video keyframe, UI screenshot), inspect the rendered pixels **natively via `read_file`** in the active session.

5. **Host Footprint & Cleanliness Check:**
   - Verify live `MainPID` `VmRSS` / `VmSwap` (`/proc/<pid>/status`), GPU VRAM (`nvidia-smi`), and `0` leaked zombie processes/temp fixtures after the test.

6. **Zero-Gap Signoff Rule:**
   - Never reply "done" while leaving an untested half ("I tested the MCP, not the model" or "staged on disk, not loaded in live PID"). Either execute the live E2E test right now or explicitly report the exact blocker preventing execution.

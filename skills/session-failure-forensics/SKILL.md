---
name: session-failure-forensics
description: Extract a complete, machine-measured failure record from an Antigravity (`transcript.jsonl` / `transcript_full.jsonl`) or OMP session transcript — every operator message verbatim (U-NNN), every completion claim (C-NNN), every self-admitted failure (A-NNN), every derailment flag (D-NNN), tool-call waste census, image-provenance check, and accounting ratios. Ported from OMP `session-failure-forensics`.
---

# Session Failure Forensics (Antigravity + OMP Port)

> Ported from OMP `~/.omp/agent/managed-skills/session-failure-forensics/SKILL.md` and adapted natively for Antigravity's `transcript.jsonl` / `transcript_full.jsonl` (`<appDataDir>/brain/<conversation-id>/.system_generated/logs/`) as well as OMP JSONL transcripts (`~/.omp/agent/sessions/`).

Use whenever the operator demands *"log ALL the failure data"*, *"why did you waste my tokens"*, *"forensic log audit"*, or a full post-mortem of a session's claims, rejections, and tool spend.

## What It Produces

A machine-extracted, never-summarized forensic artifact (`<output_dir>/SESSION_FAILURE_FORENSICS.md`) containing:
- **§0 Image-provenance finding** — count of images inspected vs artifact paths & sha256s on disk, separating dashboard screenshots from real runtime/PR/desktop screenshots.
- **§1 Tool-call & command-shape census** — exact breakdown of tool calls by tool name, subagent dispatches, dashboard-vs-runtime share, and spend per phase.
- **§2 Verbatim Operator Messages (`U-NNN`)** — every operator message in chronological order, verbatim (never paraphrased).
- **§3 Completion / Verification Claims (`C-NNN`)** — every assistant assertion of `complete`, `verified`, `working`, `PASS`, `100%`, `green`, `live`, `production-ready` paired with turn/step number.
- **§4 Self-Admitted Failures (`A-NNN`)** — every turn where the assistant admitted a defect, proxy lie, or broken wiring.
- **§5 Reasoning / Execution Derailment Flags (`D-NNN`)** — turns where warnings/errors/missing pieces were visible in tool output yet execution continued claiming success.
- **§6 Mechanical Hook / Enforcement Firings vs Mentions** — cross-link to `live-enforcement-forensics` (actual `tool call denied by pre-tool hook` counts vs prose mentions).
- **§7 Cumulative Accounting & Ratios** — total steps, total tool calls, claims per operator message, tool calls per operator message, rejections per claim, and `SELF-CORRECTED` vs `OPERATOR-CAUGHT` split.

## Extraction Procedure (Streaming — Never `.readlines()` on Giant Logs)

1. Locate the Antigravity transcript at:
   `<appDataDir>/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`
   (and `transcript_full.jsonl` ONLY for specific line numbers where `truncated_fields` is present).
   For OMP sessions, locate `~/.omp/agent/sessions/<slug>/<ISO>_<id>.jsonl`.
2. Write a standalone Python scratch script (never `.readlines()`, always line-by-line `for idx, line in enumerate(fh, 1):`) to parse JSONL records safely across both Antigravity's record schema (`USER_INPUT`, `PLANNER_RESPONSE`, `RUN_COMMAND`, `VIEW_FILE`, `MCP_TOOL`, etc.) and OMP's (`message.role` + `content[]`).
3. Extract exact counts, verbatim user messages, regex-matched completion claims, hook denial lines (`tool call denied by pre-tool hook`), and tool-call histograms.
4. Write the complete markdown report to disk and cross-reference it inside `FAILURE_LOG` and `THEATRICALITY_LOG` via `/update-build-log` and `<project>-failures` via `/update-semantica`.

## Accounting Ratios That Expose Waste

- **Claims per operator message:** high values mean the agent kept declaring victory and offloading verification onto the operator.
- **Tool calls per operator message:** exposes runaway build/polish loops (e.g., cosmetic dashboard churn).
- **Hook denials vs actual violations:** exposes enforcement blindness (STTGF failing to fire on headless `--print` or fake-green probes).
- **Operator-caught vs self-corrected defects:** drive `OPERATOR-CAUGHT -> 0`.

## Discipline
- Verbatim operator words are primary evidence — never soften or paraphrase.
- Append-only: retractions are new entries citing the ruling.
- Never run inline `python3 -c` probes if a host gate restricts inline exec; put the extractor in a scratch `.py` file.

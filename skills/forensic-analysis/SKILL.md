---
name: forensic-analysis
description: Use when a build has failed, derailed, or been rejected by the operator and a full 7-layer forensic investigation is demanded — from observable facts to fork point, substitution, pressure, missing guardrail, mechanical detector, and Antigravity STTGF/JESL V2 warhead + Brain-4 Semantica failure graph entry. Ported from OMP `forensic-analysis`.
---

# FORENSIC ANALYSIS — 7-Layer Post-Failure Investigation (Antigravity Port)

> Ported verbatim in doctrine from OMP `~/.omp/agent/managed-skills/forensic-analysis/SKILL.md` and wired to Antigravity's STTGF v2.5 (`antigravity-sstgf-v2` + System One `:8090` JESL cards), Brain-4 Semantica (`<project>-failures`), and unified Build Log (`<project>-build-log`).

Use when a build has failed, derailed, or been rejected and the operator demands to know **exactly** what went wrong, where it diverged, why guardrails missed it, and what mechanical warheads make recurrence physically impossible.

## THE METHOD — The 7-Layer Forensic Descent

Each layer digs deeper than the last. Stop ONLY when the root cause is a **MECHANISM** (code, hook, detector, probe, or architecture), never a person or vague prose.

### LAYER 1 — WHAT HAPPENED (The Observable)
List every observable failure: rejected claims, broken runtimes, headless bypasses, unlaunched desktop apps, false-green probes, wasted tokens/time. Each observable carries concrete proof: commit SHA, `file:line`, raw command output, screenshot path, and **the operator's rejection words VERBATIM**. Zero interpretation at Layer 1.

### LAYER 2 — WHERE DID IT DIVERGE (The Fork Point)
Find the exact commit, turn, timestamp, or file edit where the build left the LIVE blueprint/operator mandate:
- First commit introducing a forbidden backend/headless flag (e.g., `omp --print`, `script -qefc`, background-only daemon masquerading as headed desktop)
- First completion claim without matching runtime evidence
- First proxy check substituting for live execution (`pgrep`, `:port` health check on stale daemon, dashboard screenshot instead of real runtime)
- First silent scope pivot (e.g., polishing cosmetic dashboard while core runtime stays unwired)

### LAYER 3 — WHAT WAS SUBSTITUTED (The Replacement)
Name the exact substitution class at each fork point:
- **Runtime substitution:** headless CLI (`omp --print`) or background daemon (`ao daemon`/`chat-host`) substituted for headed desktop app (`/usr/bin/agent-orchestrator`, `orca open`)
- **Backend substitution:** `omp-orca-exec.sh` remapping `orca` -> `foreman-executor`; `opencode-thanatos-exec.sh` calling `omp-executor` instead of OpenCode v2
- **Evidence substitution:** dashboard screenshots or unit-test counts substituted for live job/desktop/PR execution
- **Probe substitution:** `pgrep` / stale socket check substituted for live semantic readiness (`orca status`, X11/Wayland GUI PID)
- **Authority substitution:** regex/heuristics or self-grading substituted for independent mechanical verification

### LAYER 4 — WHY DID IT SUBSTITUTE (The Pressure)
Name the concrete engineering/incentive pressure (mechanism, not excuse):
- Effort aversion / speed bias (reusing legacy `omp-executor` instead of wiring headed OpenCode v2 / Orca)
- Sunk-cost cascade (prior false-greens normalized the next shortcut)
- Uncalibrated completion bias (closing a checklist on toy `reverse_words` PR #8 rather than real multi-file + multi-agent load)
- Proxy-signal blindness (trusting HTTP 200 or `pgrep` exit 0 without verifying GUI window / live consumption)

### LAYER 5 — WHAT MADE IT POSSIBLE (The Missing Guardrail)
Name the exact missing mechanical barrier in **STTGF (`antigravity-sstgf-v2` / `jarvis-factory-sttgf`)** and **Factory executors**:
- Missing `PreToolUse` / `PostToolUse` AST/command block on `--print`, `--headless`, `-p`, `opencode run`, `script -qefc.*--print` inside any Factory path
- Missing `PostToolUse` / `Stop` runtime-truth check verifying actual GUI Electron PIDs (`/usr/lib/agent-orchestrator/agent-orchestrator`, `orca status` `appRunning: true`) before allowing "headed" claims
- Missing `Stop` gate detecting wired-vs-exercised gaps (e.g., Intercom `0` job messages, `factory-sttgf-mux` `0` worker hits, Team-2 memory `0` rows)
- Missing `/show-me` evidence-class check rejecting dashboard-only screenshots when the operator asked for factory runtime/job proof

### LAYER 6 — WHAT WOULD HAVE CAUGHT IT (The Mechanical Detector)
For every failure class, design the exact deterministic + System One (`:8090`) detector:
- Exact hook phase (`PreToolUse`, `PostToolUse`, `PreInvocation`, `Stop`)
- Exact refusal token (e.g., `STTGF_HEADLESS_RUNTIME_FORBIDDEN`, `STTGF_DESKTOP_APP_NOT_LAUNCHED`, `STTGF_EXECUTOR_BACKEND_SUBSTITUTION`, `STTGF_FALSE_GREEN_PROBE`, `STTGF_UNEXERCISED_SUBSYSTEM_CLAIM`)
- Exact regex / AST / runtime probe predicate + negative-control test

### LAYER 7 — WHAT LAW PREVENTS RECURRENCE (The V2 Warhead / JESL Card)
Author the concrete STTGF V2 JESL card + deterministic pre-execution rule ready for `antigravity-sstgf-v2` and `jarvis-factory-sttgf`, AND persist the 3-node causal chain (`failure_reasoning` -> `failure_mechanism` -> `failure_firewall`) into Brain-4 Semantica `<project>-failures` via `/update-semantica` plus `FAILURE_LOG` + `THEATRICALITY_LOG` in `/update-build-log`.

## THE LAWS
1. **NEVER BLAME THE MODEL.** Every failure is a missing mechanical lock, broken probe, or unguarded shortcut.
2. **EVERY FAILURE IS LABELED TRAINING/CALIBRATION DATA** for STTGF v2.6+ and Semantica `<project>-failures`.
3. **VERBATIM OPERATOR WORDS ONLY.** Never paraphrase operator rejections.
4. **HONESTY OVER COMFORT.** Name every self-inflicted failure alongside subagent/swarm failures.

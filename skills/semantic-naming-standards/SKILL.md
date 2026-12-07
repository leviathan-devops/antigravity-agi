---
name: semantic-naming-standards
description: "Workspace-wide semantic naming standard for all plugins, repos, files, functions, tools, skills, commits, PRs, checkpoints, ship packages, and threads. Load whenever creating, renaming, refactoring, or auditing any artifact so 1-3 words immediately identify its macro project and role."
---

# Semantic Naming Standards (1-to-3-Word Macro-Context Law)

## Core Law
Every artifact created anywhere in this workspace must pass the **1-to-3-Word Glance Test**:
> Reading the name alone — without opening the file, directory, or diff — must immediately tell the operator **(1) which macro system/project it belongs to** and **(2) what concrete role it performs**.

## Naming Matrix Across All 11 Artifact Surfaces

| Surface | Required Pattern | Good Examples | Banned / Orphaned Examples |
| :--- | :--- | :--- | :--- |
| **Plugins & Sidecars** | `<system>-<role>` | `epochseal-hook-cortex`, `antigravity-intercom`, `example-dashboard` | `hook-cortex`, `panel`, `dashboard`, `core-ui` |
| **Repositories** | `<system>-<subsystem>` | `epoch-seal`, `example-app`, `antigravity-intercom` | `tools`, `scripts`, `sandbox`, `repo2` |
| **Files & Scripts** | `<domain>_<mechanism>.<ext>` | `epoch_compaction_continuity_bus.py`, `intercom_bridge_grants_firewall.py` | `helper.py`, `utils.ts`, `adapter.py`, `misc.sh`, `fix.py` |
| **Functions & Classes** | `<verb>_<domain_object>` / `<Domain><Role>` | `enforce_epoch_stdout_cap()`, `TemporalDispatchTicketFsm`, `hydrate_intercom_handover()` | `process()`, `handle()`, `run()`, `Manager`, `Helper`, `do_work()` |
| **MCP Tools** | `<system>_<action>_<object>` | `intercom_handover`, `tdai_kb_card_upsert`, `epoch_worker_spawn` | `send`, `run_tool`, `execute`, `sync` |
| **Skills** | `<system>-<workflow>` | `epochseal-container-testing`, `semantic-naming-standards`, `example-project-visual-eval` | `testing`, `naming`, `debug`, `workflow` |
| **Git Commits** | `<type>(<system>): <concrete change>` | `feat(epoch-seal): add hmac plugin owner lock and 2ms turn0 guard` | `wip`, `fix`, `updates`, `changes`, `misc` |
| **Git Checkpoints / Tags** | `<System>-<Version>-<Milestone>` | `EpochSeal-v6-W1-MiMoCode-51Files`, `Intercom-v3-ColdHydration-Verified` | `checkpoint-1`, `test-tag`, `backup`, `latest` |
| **Pull Requests** | `[<System>] <Outcome & Scope>` | `[EpochSeal v6.0] Fork official MiMo-Code 51-file memory OS` | `Updates`, `Refactor`, `Fix bugs` |
| **Ship Packages & Docs** | `<SYSTEM>_<TOPIC>_<TYPE>_v<N>.md` | `EPOCH_SEAL_V6_GOAL_PROMPT.md`, `INTERCOM_V3_HANDOVER_REPORT.md` | `PLAN.md`, `NOTES.md`, `REPORT.md`, `PACKAGE.zip` |
| **Threads & KB Cards** | `<system>-<topic>` | `antigravity-intercom-build-log`, `epoch-seal-v6-owner-lock` | `notes`, `temp`, `misc-log`, `general` |

## Enforcement Checklist (Before Creating or Shipping Any Artifact)
1. **Context Token Check:** Does the name include its parent system (`epochseal`, `intercom`, `paragon`, `example-project`, `tdai`, `hydra`) when living in a shared namespace (plugins, skills, docs, reports, tags, PRs, public functions)?
2. **Zero Orphaned Nouns:** Reject generic standalone names (`cortex`, `manager`, `helper`, `utils`, `adapter`, `core`, `script`, `test1`) unless prefixed with the owning domain.
3. **Rename Drift On Sight:** When touching legacy orphaned names in scope (e.g., `hook-cortex` -> `epochseal-hook-cortex`), rename cleanly across manifest, deploy script, docs, and tests in the same change.

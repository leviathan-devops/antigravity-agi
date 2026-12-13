#!/usr/bin/env python3
"""tencentdb_memory_hook.py — Standalone Brain-1 TencentDB Agent Memory Lifecycle Hook.

Strictly scoped to Brain-1 TencentDB ONLY (zero EpochSeal compaction, zero Paragon firewall,
zero MiMo-Code, zero cross-plugin Python imports):
  - session-start  : Seed sticky multi-agent domain anchor + live :8420 auto-recall/MMD + L3/KB/CSA boot digest.
  - pre-invocation : Cache clean raw operator prompt (BUG-TDAI-02) + trigger :8420 offload compaction >= 70% fill.
  - pre-tool-use   : Narrow <2ms stamp-only path for `tdai_checkpoint`/`tdai_store_fact` (`session_id`+`workspace`)
                     and `threads_persist_durable_facts` (`conv_id`+`step_idx`).
  - post-tool-use  : Sticky write-weighted domain signals + local `tdai-kb-catalog.sqlite` checkpoint/fact mirror +
                     >8KB primary-only offload to :8420 L0 + one-way Threads->TencentDB mirror on Threads writes.
  - post-invocation: Throttled `mirror_scenario_delta` (<=25.6KB) to :8420 `/v3/scenario/write`.
  - stop           : Echo-stripped `clean_swap_auto_capture` (L0->L3) + deduplicated primary `store_pulse`.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tencentdb_client as tdai_client  # noqa: E402
import tencentdb_domain_router as domain_router  # noqa: E402
import tencentdb_output_hooks as output_hooks  # noqa: E402
import tencentdb_state_store as store  # noqa: E402

OPERATOR_PROFILE_PATH = Path(
    str(Path(os.environ.get("AGY_DATA_ROOT", str(Path.home() / ".antigravity-agi/data"))) / "docs/OPERATOR_COGNITIVE_PROFILE_V1.md")
)
OFFLOAD_CHAR_THRESHOLD = 8_000
SCENARIO_MIRROR_MIN_INTERVAL_SEC = 180.0

READ_TOOLS = frozenset({
    "read_file", "view_file", "find_by_name", "grep_search", "list_dir",
})
MUTATING_FILE_TOOLS = frozenset({
    "write_file", "edit_file", "replace_file_content", "multi_replace_file_content",
    "mcp_agy-fast_fast_apply_edits",
    "mcp_ripwire_replace_symbol_body", "mcp_ripwire_insert_before_symbol", "mcp_ripwire_insert_after_symbol",
})
MUTATING_RIPWIRE_SUBTOOLS = frozenset({
    "replace_symbol_body", "insert_before_symbol", "insert_after_symbol",
})
MUTATING_SHELL_TOOLS = frozenset({"run_command", "mcp_agy-fast_fast_run_checks"})


def _read_stdin() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _load_operator_profile_digest(max_chars: int = 350) -> str:
    try:
        if not OPERATOR_PROFILE_PATH.is_file():
            return ""
        txt = OPERATOR_PROFILE_PATH.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"##\s*Compact Wakeup Digest[\s\S]*?(?=\n##\s|\Z)", txt)
        if m:
            body = re.sub(r"^##[^\n]*\n+", "", m.group(0)).strip()
            return body[:max_chars]
        return txt.strip()[:max_chars]
    except Exception as _exc:
        sys.stderr.write(f"[tencentdb_memory_hook] _load_operator_profile_digest: {type(_exc).__name__}: {_exc}\n")
        return ""


def _workspace_git_context(payload: dict[str, Any]) -> dict[str, Any]:
    raw_cwd = str(payload.get("cwd") or payload.get("workspacePath") or "").strip()
    if not raw_cwd:
        wpaths = payload.get("workspacePaths")
        if isinstance(wpaths, list) and wpaths:
            raw_cwd = str(wpaths[0] or "").strip()
    git_top = domain_router.detect_git_root(raw_cwd) if raw_cwd else ""
    ctx = tdai_client.git_context(git_top or raw_cwd or None)
    if not ctx.get("workspace") and raw_cwd:
        ctx["workspace"] = Path(raw_cwd).name
    ctx.setdefault("cwd", git_top or raw_cwd)
    ctx.setdefault("branch", "")
    ctx.setdefault("modified", [])
    return ctx


def _unwrap_memory_mcp(tool_name: str, args: dict[str, Any]) -> tuple[str, str, dict[str, Any], bool]:
    if tool_name == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").strip()
        sub = str(args.get("ToolName") or "").strip()
        raw_a = args.get("Arguments")
        if isinstance(raw_a, str):
            try:
                raw_a = json.loads(raw_a)
            except Exception:
                raw_a = {}
        return srv, sub, (raw_a if isinstance(raw_a, dict) else {}), False
    for prefix, srv in (
        ("mcp_tdai-memory_", "tdai-memory"),
        ("mcp_threads-manager_", "threads-manager"),
    ):
        if tool_name.startswith(prefix):
            return srv, tool_name[len(prefix):], dict(args), True
    return "", "", {}, False


def handle_session_start(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = store.resolve_transcript_path(payload)
    ctx = _workspace_git_context(payload)
    ws_name = ctx.get("workspace") or "no-workspace"
    sections: list[str] = []

    domain_slug = domain_router.FALLBACK_DOMAIN
    is_primary = bool(conv_id) and (not transcript_path or not store.is_subagent_transcript(transcript_path))
    if is_primary:
        try:
            seed_signals: list[tuple[str, str]] = []
            if ctx.get("cwd"):
                seed_signals.append(("file_read", str(ctx["cwd"])))
            anchor = domain_router.record_domain_turn_signals(
                conv_id, seed_signals, cwd=ctx.get("cwd") or None, provision_live=False
            )
            domain_slug = str(anchor.get("domain_slug") or domain_router.FALLBACK_DOMAIN)
        except Exception:
            domain_slug = domain_router.FALLBACK_DOMAIN

    op_digest = _load_operator_profile_digest(350)
    if op_digest:
        sections.append(op_digest)

    if is_primary and os.environ.get("AGY_DISABLE_TDAI") != "1":
        try:
            output_hooks.drain_output_retry_wal(max_items=3, timeout=1.5)
        except Exception as _exc:
            sys.stderr.write(f"[tencentdb_memory_hook] drain_output_retry_wal: {type(_exc).__name__}: {_exc}\n")
        try:
            tdai_boot = output_hooks.auto_recall_and_load_mmd(
                conv_id, domain_slug, ws_name or domain_slug, limit=4, timeout=2.5
            )
            if tdai_boot.get("ok"):
                mmd_data = tdai_boot.get("mmd")
                mmd_tag = f"mmd={len(mmd_data) if isinstance(mmd_data, list) else (1 if mmd_data else 0)}"
                sections.append(
                    f"Domain MemoryCore Anchor: domain=`{domain_slug}` agent=`{tdai_boot.get('agent_id','')}` "
                    f"(L1={len(tdai_boot.get('l1') or [])}, L2={len(tdai_boot.get('l2') or [])}, {mmd_tag})"
                )
        except Exception as _exc:
            sys.stderr.write(f"[tencentdb_memory_hook] handle_session_start: {type(_exc).__name__}: {_exc}\n")

    if os.environ.get("AGY_DISABLE_TDAI") != "1":
        try:
            l3_res = tdai_client.recall("workspace persona", limit=1, layers=("l3",), timeout=3.0)
            l3 = l3_res.get("l3") or []
            if l3 and isinstance(l3[0], dict) and l3[0].get("content"):
                sections.append("L3 Workspace Persona:\n" + tdai_client.redact(str(l3[0]["content"]))[:320])

            latest_cks = tdai_client.latest_l0_records(
                "[AGY-CHECKPOINT]", limit=1, timeout=3.0, session_id=conv_id, workspace=ws_name
            )
            if latest_cks:
                sections.append("Latest Checkpoint:\n" + tdai_client.redact(str(latest_cks[0].get("content", "")))[:520])

            recent_pulses = tdai_client.latest_l0_records("[AGY-PULSE]", limit=2, timeout=3.0, workspace=ws_name)
            if recent_pulses:
                pulse_lines = []
                for item in recent_pulses[:2]:
                    raw = tdai_client.redact(str(item.get("content", "")))
                    fields: dict[str, str] = {}
                    for ln in raw.splitlines():
                        if ":" in ln:
                            k, v = ln.split(":", 1)
                            fields[k.strip().upper()] = v.strip()
                    ts_short = fields.get("TIMESTAMP", "")[11:19] or "recent"
                    ws = fields.get("WORKSPACE", "?")
                    sid = fields.get("SESSION_ID", "")[:8]
                    summ = fields.get("SUMMARY", "") or raw.replace("\n", " | ")
                    pulse_lines.append(f"- [{ts_short}Z | {ws} | {sid}] {summ[:140]}")
                sections.append("Recent Cross-Session Hive-Mind Activity:\n" + "\n".join(pulse_lines))

            recent_facts = tdai_client.latest_l0_records("[AGY-FACT]", limit=2, timeout=3.0, workspace=ws_name)
            if recent_facts:
                fact_lines = [
                    "- " + tdai_client.redact(str(it.get("content") or it.get("text") or "")).replace("\n", " | ")[:160]
                    for it in recent_facts[:2]
                ]
                sections.append("Recent Hive-Mind Facts:\n" + "\n".join(fact_lines))

            kb_cnt = tdai_client.kb_catalog().get("total_cards", 0)
            csa_cnt = tdai_client.csa_list().get("total_csas", 0)
            git_branch = ctx.get("branch") or "(no-git)"
            dirty_cnt = len(ctx.get("modified") or [])
            sections.append(
                f"Brain-1 TencentDB Ready: domain=`{domain_slug}` kb={kb_cnt} csa={csa_cnt} "
                f"| git=`{git_branch}` dirty={dirty_cnt}"
            )
        except Exception:
            if not sections:
                return {}

    if not sections:
        msg = f"[TDAI-HIVE-MIND ACTIVE | profile=antigravity-swe | workspace={ws_name} | domain={domain_slug}]"
    else:
        msg = (
            f"[TDAI-HIVE-MIND BOOT | profile=antigravity-swe | workspace={ws_name} | branch={ctx['branch'] or 'n/a'}]\n"
            + "\n\n".join(sections)
        )
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg[:2800]}}]}


def _extract_recent_messages_for_compact(transcript_path: str, limit: int = 8) -> list[dict[str, Any]]:
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.is_file():
        return []
    msgs: list[dict[str, Any]] = []
    try:
        lines = store.read_tail_lines(p, max_bytes=store.TAIL_READ_MAX_BYTES, max_lines=120)
        for raw in lines:
            s = raw.strip()
            if not s or s[0] != "{":
                continue
            try:
                obj = json.loads(s)
            except Exception as _exc:
                sys.stderr.write(f"[tencentdb_memory_hook] _extract_recent_messages_for_compact: {type(_exc).__name__}: {_exc}\n")
                continue
            typ = str(obj.get("type") or "").upper()
            if typ == "USER_INPUT":
                txt = str(obj.get("content") or "").strip()
                if txt:
                    msgs.append({"role": "user", "content": txt[:4000]})
            elif typ == "PLANNER_RESPONSE":
                txt = str(obj.get("response") or obj.get("content") or "").strip()
                if txt:
                    msgs.append({"role": "assistant", "content": txt[:4000]})
    except Exception:
        return []
    return msgs[-limit:]


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = store.resolve_transcript_path(payload)
    if not conv_id or store.is_subagent_transcript(transcript_path):
        return {}

    # BUG-TDAI-02: Cache clean raw operator prompt BEFORE any recall/wakeup injection
    raw_user_prompt = str(payload.get("lastUserInput") or "").strip()
    if raw_user_prompt:
        try:
            output_hooks.cache_clean_user_prompt(conv_id, raw_user_prompt)
        except Exception as exc:
            store.log_hook_error("PreInvocation", "cache_clean_user_prompt", exc)

    # Trigger MemoryCore offload compaction when active window fill >= 70%
    if os.environ.get("AGY_DISABLE_TDAI") != "1" and transcript_path:
        try:
            tel = store.analyze_transcript_light(transcript_path)
            pct = float(tel.get("effective_compact_pct", 0.0))
            if pct >= 70.0:
                recent_msgs = _extract_recent_messages_for_compact(transcript_path, limit=8)
                if recent_msgs:
                    output_hooks.before_prompt_build_compact(
                        conv_id,
                        recent_msgs,
                        fill_ratio=pct / 100.0,
                        timeout=2.5,
                    )
        except Exception as exc:
            store.log_hook_error("PreInvocation", "before_prompt_build_compact", exc)

    return {}


def handle_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    """Stamp-only fast-path: auto-stamps session_id/workspace on tdai_checkpoint/tdai_store_fact
    and conv_id/step_idx on threads_persist_durable_facts. Never blocks tool calls."""
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return {"decision": "allow"}
    srv, tname, targs, is_eager = _unwrap_memory_mcp(tool_name, args)
    overwrite: dict[str, Any] = {}
    conv_id = str(payload.get("conversationId") or "").strip()

    if srv == "tdai-memory" and tname in ("tdai_checkpoint", "tdai_store_fact"):
        changed = False
        if conv_id and not str(targs.get("session_id") or "").strip():
            targs["session_id"] = conv_id
            changed = True
        if not str(targs.get("workspace") or "").strip():
            ws_ctx = _workspace_git_context(payload)
            if ws_ctx.get("workspace") and ws_ctx["workspace"] != "no-workspace":
                targs["workspace"] = ws_ctx["workspace"]
                changed = True
        if changed:
            if is_eager:
                overwrite.update(targs)
            else:
                overwrite["Arguments"] = targs
    elif srv == "threads-manager" and tname == "threads_persist_durable_facts":
        changed = False
        if conv_id and not str(targs.get("conv_id") or "").strip():
            targs["conv_id"] = conv_id
            changed = True
        if int(targs.get("step_idx", -1) or -1) < 0:
            tp = store.resolve_transcript_path(payload)
            if tp:
                tel = store.analyze_transcript_light(tp)
                targs["step_idx"] = int(tel.get("total_steps", -1))
                changed = True
        if changed:
            if is_eager:
                overwrite.update(targs)
            else:
                overwrite["Arguments"] = targs

    if overwrite:
        return {"decision": "allow", "overwrite": overwrite}
    return {"decision": "allow"}


def _track_and_mirror_memory_write(payload: dict[str, Any], conv_id: str, transcript_path: str) -> None:
    if payload.get("error"):
        return
    tool_call = payload.get("toolCall") or {}
    raw_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return
    srv, tname, targs, _is_eager = _unwrap_memory_mcp(raw_name, args)
    if not srv or not tname:
        return

    is_ck = srv == "tdai-memory" and tname == "tdai_checkpoint"
    is_fact = srv == "tdai-memory" and tname == "tdai_store_fact"
    is_other_tdai = srv == "tdai-memory" and tname in (
        "tdai_kb_card_upsert", "tdai_csa_upsert", "tdai_knowledge_upsert", "tdai_skill_publish"
    )
    is_thread_write = srv == "threads-manager" and tname in (
        "threads_append", "threads_micro_append", "threads_persist_durable_facts"
    )
    if not (is_ck or is_fact or is_other_tdai or is_thread_write):
        return
    if store.step_returned_mcp_error(transcript_path, payload.get("stepIdx")):
        return

    ts = store.now_iso()
    if conv_id and not store.is_subagent_transcript(transcript_path):
        def _mark(entry: dict[str, Any], _existed: bool) -> None:
            entry["is_primary"] = True
            if is_ck or is_other_tdai:
                entry["last_checkpoint_ts"] = ts
            elif is_fact:
                entry["last_fact_ts"] = ts
            elif is_thread_write:
                entry["last_thread_sync_ts"] = ts
        store.update_conv_state(conv_id, _mark)

    ws_default = _workspace_git_context(payload).get("workspace", "")
    if is_ck:
        obj = str(targs.get("objective") or "").strip()
        if obj:
            ws = str(targs.get("workspace") or "").strip() or ws_default
            br = str(targs.get("branch") or "").strip()
            sid = str(targs.get("session_id") or "").strip() or conv_id
            parts = ["[AGY-CHECKPOINT]", f"TIMESTAMP: {ts}", f"OBJECTIVE: {obj}"]
            if ws:
                parts.append(f"WORKSPACE: {ws}")
            if br:
                parts.append(f"BRANCH: {br}")
            if sid:
                parts.append(f"SESSION_ID: {sid}")
            for field, hdr in (
                ("state", "STATE:\n"),
                ("canvas_graph", "[AGY-CANVAS]\n"),
                ("decisions", "DECISIONS:\n"),
                ("modified_files", "MODIFIED_FILES:\n"),
                ("open_bugs", "OPEN_BUGS:\n"),
            ):
                val = str(targs.get(field) or "").strip()
                if val:
                    parts.append(hdr + val)
            tdai_client.mirror_session_event("checkpoint", "\n".join(parts), timestamp=ts, workspace=ws, session_id=sid)
    elif is_fact:
        body = str(targs.get("text") or "").strip()
        if body:
            title = str(targs.get("title") or "").strip()
            ws = str(targs.get("workspace") or "").strip() or ws_default
            br = str(targs.get("branch") or "").strip()
            tags = str(targs.get("tags") or "").strip()
            sid = str(targs.get("session_id") or "").strip() or conv_id
            header = "[AGY-FACT]" + (f" {title}" if title else "")
            meta = [f"timestamp: {ts}"]
            for k, v in (("workspace", ws), ("branch", br), ("tags", tags), ("session_id", sid)):
                if v:
                    meta.append(f"{k}: {v}")
            tdai_client.mirror_session_event(
                "fact", header + "\n" + "\n".join(meta) + "\n\n" + body, timestamp=ts, workspace=ws, session_id=sid
            )
    elif is_thread_write and os.environ.get("AGY_DISABLE_TDAI") != "1":
        # One-way Threads -> TencentDB mirror (zero import of antigravity_threads!)
        slug_w = str(targs.get("slug") or "antigravity-journal").strip()
        mname_w = str(targs.get("name") or "").strip()
        raw_body_w = targs.get("facts") if tname == "threads_persist_durable_facts" else targs.get("body")
        body_w = str(raw_body_w if raw_body_w is not None else "").strip()
        title_w = str(targs.get("title") or (f"{slug_w}#micro/{mname_w}" if mname_w else slug_w)).strip()
        if body_w:
            try:
                tdai_client.store_fact(
                    text=body_w[:1800],
                    title=f"[THREADS] {title_w[:120]}",
                    tags=str(targs.get("tags") or f"threads,{slug_w}"),
                    workspace=ws_default or slug_w,
                    session_id=conv_id,
                    timeout=2.5,
                )
            except Exception as _exc:
                sys.stderr.write(f"[tencentdb_memory_hook] _track_and_mirror_memory_write: {type(_exc).__name__}: {_exc}\n")


def handle_post_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = store.resolve_transcript_path(payload)
    try:
        _track_and_mirror_memory_write(payload, conv_id, transcript_path)
    except Exception as exc:
        store.log_hook_error("PostToolUse", "_track_and_mirror_memory_write", exc)

    if not conv_id or store.is_subagent_transcript(transcript_path):
        return {}

    step_idx = payload.get("stepIdx")
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "unknown")

    # Sticky write-weighted multi-agent domain anchor signal capture
    try:
        eff_tn = tool_name
        t_args = tool_call.get("args") or {}
        if eff_tn == "call_mcp_tool" and isinstance(t_args, dict):
            srv = str(t_args.get("ServerName") or "").strip().lower()
            sub = str(t_args.get("ToolName") or "").strip().lower()
            margs = t_args.get("Arguments")
            if isinstance(margs, str):
                try:
                    margs = json.loads(margs)
                except Exception:
                    margs = {}
            if srv == "agy-fast_fast" and isinstance(margs, dict) and sub in ("apply_edits", "run_checks"):
                eff_tn = f"mcp_agy-fast_fast_{sub}"
                t_args = margs
            elif srv == "ripwire" and isinstance(margs, dict) and sub in MUTATING_RIPWIRE_SUBTOOLS:
                eff_tn = f"mcp_ripwire_{sub}"
                t_args = margs
        sig_list: list[tuple[str, str]] = []
        cwd_hint = str(
            (t_args.get("cwd") or t_args.get("repo") or t_args.get("root") or payload.get("cwd") or "")
            if isinstance(t_args, dict) else ""
        ).strip()
        if eff_tn in MUTATING_FILE_TOOLS and isinstance(t_args, dict):
            for pkey in ("Path", "TargetFile", "path", "file", "file_path"):
                pv = str(t_args.get(pkey) or "").strip()
                if pv:
                    sig_list.append(("file_write", str(Path(cwd_hint) / pv) if (cwd_hint and not Path(pv).is_absolute()) else pv))
            raw_eds = t_args.get("edits")
            if isinstance(raw_eds, str):
                try:
                    raw_eds = json.loads(raw_eds)
                except Exception:
                    raw_eds = []
            if isinstance(raw_eds, list):
                for ed in raw_eds:
                    if isinstance(ed, dict) and ed.get("path"):
                        ep = str(ed["path"]).strip()
                        sig_list.append(("file_write", str(Path(cwd_hint) / ep) if (cwd_hint and not Path(ep).is_absolute()) else ep))
        elif eff_tn in MUTATING_SHELL_TOOLS and isinstance(t_args, dict):
            cmd_s = str(t_args.get("CommandLine") or t_args.get("command") or "").strip()
            if not cmd_s and isinstance(t_args.get("commands"), list):
                cmd_s = " && ".join(str(c.get("command") or "") for c in t_args["commands"] if isinstance(c, dict) and c.get("command"))
            if cmd_s:
                sig_list.append(("shell_cmd", cmd_s))
        elif eff_tn in READ_TOOLS and isinstance(t_args, dict):
            pv = str(t_args.get("Path") or t_args.get("AbsolutePath") or t_args.get("path") or "").strip()
            if pv:
                sig_list.append(("file_read", pv))
        if sig_list:
            tel = store.analyze_transcript_light(transcript_path) if transcript_path else {}
            turn_key = f"{int(tel.get('compactions', 0))}:{int(tel.get('user_turns_since_compaction', 0))}" if transcript_path else ""
            domain_router.record_domain_turn_signals(
                conv_id, sig_list, cwd=cwd_hint or None, turn_id=turn_key, provision_live=False
            )
    except Exception as exc:
        store.log_hook_error("PostToolUse", "domain_router.record_domain_turn_signals", exc)

    # Never recurse on memory tools themselves
    if "tdai" in tool_name.lower() or (
        tool_name == "call_mcp_tool"
        and str((tool_call.get("args") or {}).get("ServerName") or "").lower() == "tdai-memory"
    ):
        return {}

    # Primary-only >8KB tool-output offload to TencentDB L0
    raw_output = store.extract_step_output(transcript_path, step_idx)
    if not raw_output or len(raw_output) < OFFLOAD_CHAR_THRESHOLD:
        return {}

    ref_id = f"offload-{conv_id[:8]}-s{step_idx if step_idx is not None else uuid.uuid4().hex[:6]}"
    try:
        if os.environ.get("AGY_DISABLE_TDAI") != "1":
            anc = domain_router.get_session_domain_anchor(conv_id) or {}
            dom_slug = str(anc.get("domain_slug") or domain_router.FALLBACK_DOMAIN)
            ingest_ok = False
            try:
                off_res = output_hooks.after_tool_call_offload(
                    conv_id=conv_id, domain_slug=dom_slug, tool_name=tool_name, output_text=raw_output, timeout=3.0
                )
                ingest_ok = bool(off_res.get("ok"))
                if not ingest_ok:
                    store.log_hook_error("PostToolUse", "after_tool_call_offload", str(off_res.get("error") or off_res.get("code")))
            except Exception as exc_off:
                store.log_hook_error("PostToolUse", "after_tool_call_offload", exc_off)
            # Single-write invariant: only fall back to L0 /v3/conversation/add when /v2/offload/ingest failed
            if not ingest_ok:
                tdai_client.store_offload(
                    ref_id=ref_id,
                    tool_name=tool_name,
                    raw_output=raw_output,
                    conversation_id=conv_id,
                    step_idx=int(step_idx) if step_idx is not None else -1,
                    timeout=4.0,
                )
        def _add_offload(entry: dict[str, Any], _existed: bool) -> None:
            entry["is_primary"] = True
            offs = list(entry.get("offloads", []))
            offs.append(f"{ref_id}({tool_name}, {len(raw_output)}c)")
            entry["offloads"] = offs[-12:]
        store.update_conv_state(conv_id, _add_offload)
    except Exception as exc:
        store.log_hook_error("PostToolUse", "store_offload", exc)
    return {}


def handle_post_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    """Throttled scenario delta mirror into TencentDB :8420 /v3/scenario/write."""
    if os.environ.get("AGY_DISABLE_TDAI") == "1":
        return {}
    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = store.resolve_transcript_path(payload)
    if not conv_id or store.is_subagent_transcript(transcript_path):
        return {}

    try:
        ctx = _workspace_git_context(payload)
        dirty = list(ctx.get("modified") or [])[:12]
        if not dirty:
            return {}
        now = time.time()
        surface_key = f"{ctx.get('workspace') or ''}|{ctx.get('branch') or ''}|{','.join(dirty)}"
        def _should_mirror(entry: dict[str, Any], _existed: bool) -> bool:
            last_ts = float(entry.get("last_scenario_mirror_ts", 0.0))
            last_hash = str(entry.get("last_scenario_hash") or "")
            if last_hash == surface_key:
                return False
            if last_ts > 0.0 and (now - last_ts) < SCENARIO_MIRROR_MIN_INTERVAL_SEC:
                return False
            entry["last_scenario_mirror_ts"] = now
            entry["last_scenario_hash"] = surface_key
            return True

        if not store.update_conv_state(conv_id, _should_mirror):
            return {}

        anc = domain_router.get_session_domain_anchor(conv_id) or {}
        dom_slug = str(anc.get("domain_slug") or domain_router.FALLBACK_DOMAIN)
        output_hooks.mirror_scenario_delta(
            conv_id=conv_id,
            domain_slug=dom_slug,
            scene_path=f"sessions/{conv_id[:16]}-working-surface.md",
            markdown=(
                f"# Session Working Surface ({conv_id[:8]})\n\n"
                f"- workspace: `{ctx.get('workspace') or 'n/a'}`\n"
                f"- branch: `{ctx.get('branch') or 'n/a'}`\n"
                f"- dirty_files: {', '.join(dirty)}\n"
            ),
            timeout=2.5,
        )
    except Exception as exc:
        store.log_hook_error("PostInvocation", "mirror_scenario_delta", exc)
    return {}


def handle_stop(payload: dict[str, Any]) -> dict[str, Any]:
    if os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1" or os.environ.get("AGY_DISABLE_HOOKS") == "1":
        return {"decision": "allow"}
    reason = str(payload.get("terminationReason") or "")
    if reason in ("USER_CANCELED", "ERROR") or payload.get("fullyIdle") is False:
        return {"decision": "allow"}

    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = store.resolve_transcript_path(payload)
    if store.is_subagent_transcript(transcript_path):
        return {"decision": "allow"}

    ctx = _workspace_git_context(payload)
    last_input = str(payload.get("lastUserInput") or "").strip()

    # BUG-TDAI-02: Primary-only echo-stripped clean-swap auto-capture (L0 -> L3)
    if conv_id and os.environ.get("AGY_DISABLE_TDAI") != "1" and (ctx["modified"] or len(last_input) >= 40):
        try:
            anc = domain_router.get_session_domain_anchor(conv_id) or {}
            dom_slug = str(anc.get("domain_slug") or domain_router.FALLBACK_DOMAIN)
            reply_tail = str(payload.get("lastAssistantReply") or "") or store.extract_assistant_tail(transcript_path)
            output_hooks.clean_swap_auto_capture(
                conv_id=conv_id,
                domain_slug=dom_slug,
                assistant_reply=reply_tail[:4000] or f"Turn completed ({reason})",
                injected_or_raw_prompt=last_input,
                timeout=3.0,
            )
        except Exception as exc:
            store.log_hook_error("Stop", "clean_swap_auto_capture", exc)

    # Deduplicated primary-only cross-session Hive-Mind pulse
    if os.environ.get("AGY_DISABLE_TDAI") != "1" and (ctx["modified"] or len(last_input) >= 40):
        try:
            tdai_client.store_pulse(
                summary=last_input[:500] or f"Turn completed ({reason})",
                branch=ctx["branch"],
                workspace=ctx["workspace"],
                modified_files=ctx["modified"],
                session_id=conv_id,
                timeout=4.0,
            )
        except Exception as exc:
            store.log_hook_error("Stop", "store_pulse", exc)

    return {"decision": "allow"}


def main() -> int:
    if len(sys.argv) < 2:
        print("{}")
        return 0
    action = sys.argv[1]
    if os.environ.get("AGY_DISABLE_HOOKS") == "1" or os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1":
        print(json.dumps({"decision": "allow"} if action in ("stop", "pre-tool-use") else {}))
        return 0
    payload = _read_stdin()
    try:
        if action == "session-start":
            out = handle_session_start(payload)
        elif action == "pre-invocation":
            out = handle_pre_invocation(payload)
        elif action == "pre-tool-use":
            out = handle_pre_tool_use(payload)
        elif action == "post-tool-use":
            out = handle_post_tool_use(payload)
        elif action == "post-invocation":
            out = handle_post_invocation(payload)
        elif action == "stop":
            out = handle_stop(payload)
        else:
            out = {}
    except Exception as exc:
        store.log_hook_error(action, "tencentdb_memory_hook.main", exc)
        out = {"decision": "allow"} if action in ("stop", "pre-tool-use") else {}
    print(store.emit_bounded_hook_json(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Antigravity Active Intercom v3.0 Delivery & Auto-Hydration Hook Engine.

Enforces all v3.0 runtime contracts:
  1. `post-tool-use` (matcher: send_message):
     Marks queued SQLite rows delivered, records concise UI card, and ALWAYS emits strict `{}`.
  2. `session-start` / `pre-invocation`:
     (a) Auto-hydrates pending `intercom_jobs` + `handover-inbox.md` (including BUG-IC-01
         `COLD_SESSION_PENDING_HYDRATION` jobs on SessionStart!) into dense `{"systemMessage": ...}`
         carrying `AUTO_HANDOVER_HYDRATED_OK` + TencentDB `handover-<job_id>` / offload pointers.
     (b) Native Collapsible Disclosure UI Law (v3.1): NEVER injects fake right-aligned `{"userMessage": ...}`
         chat bubbles — Antigravity's native `send_message` transport already renders incoming peer messages
         as clean left-aligned collapsible disclosure rows inside the turn (`Message from ... >` / `v`),
         while `intercom_ui_cards` audit rows are cleanly acknowledged without duplicating user bubbles.
     (c) Enforces strict `14,336B` `fat-to-file` stdout cap (`sessions/<target>/last-handover-full.md` +
         `HOOK_STDOUT_SPILLED_TO_FILE`) so Antigravity's 16,384B host hook cap is NEVER breached!
  3. `post-invocation`:
     Single-bounce guard ensuring `intercom_send` rows are pushed via native `send_message`.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cross_session_intercom_kernel as ic  # noqa: E402

HOOK_STDOUT_HARD_CAP_BYTES = 14_336


def _format_fallback_model_message(session_id: str, msgs: list[dict]) -> str:
    peer_sid = msgs[-1]["from_session"]
    recip_bdir = ic.locate_session_brain_dir(session_id)
    recipient_label = ic._infer_session_label(
        session_id, recip_bdir / session_id / ".system_generated/logs/transcript.jsonl"
    )
    model_lines = [
        f"[ANTIGRAVITY-CROSS-SESSION-INTERCOM | incoming={len(msgs)} | recipient={recipient_label} ({session_id[:8]})]",
        "QUEUE POLICY: Finish any active test cleanly, then reply via native `send_message`.",
    ]
    for m in msgs:
        mins = int(m["remaining_sec"] // 60)
        secs = int(m["remaining_sec"] % 60)
        subj = m.get("subject") or "(no subject)"
        model_lines.append(
            f"--- seq=#{m['seq']} | {m['from_label']} ({m['from_session'][:8]}) -> "
            f"{recipient_label} ({session_id[:8]}) | subject={subj} | lease_left={mins}m{secs:02d}s ---"
        )
        model_lines.append(m["body"])
        att_md = ic.format_attachments_markdown(m.get("attachments"))
        if att_md:
            model_lines.append(att_md)
    model_lines.append(
        f"[Reply directly via native send_message(Recipient='{peer_sid}', Message='...')]"
    )
    return "\n".join(model_lines)


def _extract_send_message_args(payload: dict) -> tuple[str, str]:
    tc = payload.get("toolCall")
    if isinstance(tc, dict):
        # AUD-IC3-06: Only extract send_message args when toolCall.name is actually send_message!
        tname = str(tc.get("name") or "").strip()
        if tname and tname != "send_message":
            return "", ""
        args = tc.get("args")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = None
        if isinstance(args, dict):
            rec = args.get("Recipient") or args.get("recipient")
            msg = args.get("Message") or args.get("message") or ""
            if isinstance(rec, str) and rec.strip():
                return rec.strip(), str(msg).strip()
    for key in ("toolInput", "tool_input", "arguments", "input"):
        obj = payload.get(key)
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except Exception:
                obj = None
        if isinstance(obj, dict):
            rec = obj.get("Recipient") or obj.get("recipient")
            msg = obj.get("Message") or obj.get("message") or ""
            if isinstance(rec, str) and rec.strip():
                return rec.strip(), str(msg).strip()
    return "", ""


def _infer_brain_dir(payload: dict) -> Path | None:
    tp = str(payload.get("transcriptPath") or payload.get("transcript_path") or "").strip()
    if tp:
        p = Path(tp).expanduser()
        for parent in p.parents:
            if parent.name == "brain":
                return parent
    return None


def _enforce_stdout_cap(out: dict[str, Any], conv_id: str, epoch_md_root: Path | None = None) -> dict[str, Any]:
    """Enforce strict <= 14,336B post-JSON-escape stdout cap with fat-to-file spill (`last-handover-full.md`)."""
    raw = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) <= HOOK_STDOUT_HARD_CAP_BYTES:
        return out

    md_root = ic._resolve_epoch_md_root(epoch_md_root)
    spill_path = md_root / "sessions" / conv_id / "last-handover-full.md"
    full_chunks: list[str] = []
    steps = out.get("injectSteps") or []
    for st in steps:
        if isinstance(st, dict):
            if isinstance(st.get("userMessage"), str):
                full_chunks.append(st["userMessage"])
            sm = st.get("systemMessage")
            if isinstance(sm, dict) and isinstance(sm.get("systemMessage"), str):
                full_chunks.append(sm["systemMessage"])
    ic._atomic_write_text(spill_path, "\n\n---\n\n".join(full_chunks) + "\n")

    # Keep concise userMessage intact; trim dense systemMessage cleanly on line boundaries with spill pointer
    bounded_steps: list[dict[str, Any]] = []
    for st in steps:
        if isinstance(st, dict) and isinstance(st.get("userMessage"), str):
            um = st["userMessage"]
            bounded_steps.append({"userMessage": um[:1500]})
        elif isinstance(st, dict) and isinstance(st.get("systemMessage"), dict):
            sm_txt = str(st["systemMessage"].get("systemMessage") or "")
            notice = f"\n\n[HOOK_STDOUT_SPILLED_TO_FILE] Full handover persisted at: {spill_path}"
            # Keep structural lines + head within strict 10KB margin so total JSON stays <= 14,336B
            lines = sm_txt.splitlines()
            kept: list[str] = []
            used = 0
            budget = 9_500
            for ln in lines:
                b = len((ln + "\n").encode("utf-8"))
                if used + b > budget:
                    break
                kept.append(ln)
                used += b
            bounded_steps.append({"systemMessage": {"systemMessage": "\n".join(kept).rstrip() + notice}})

    bounded = dict(out)
    bounded["injectSteps"] = bounded_steps
    # Final defensive check
    final_raw = json.dumps(bounded, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(final_raw) > HOOK_STDOUT_HARD_CAP_BYTES:
        bounded["injectSteps"] = [
            {
                "systemMessage": {
                    "systemMessage": f"[AUTO_HANDOVER_HYDRATED_OK] [HOOK_STDOUT_SPILLED_TO_FILE] Read full handover bundle at: {spill_path}"
                }
            }
        ]
    return bounded


INTERCOM_PREFIXES = ("[INTERCOM", "[HYDRA HANDOVER", "[ANTIGRAVITY INTERCOM")


def _extract_intercom_mcp_call(payload: dict) -> tuple[str, dict[str, Any]]:
    """Extract (sub_tool, sub_args) from call_mcp_tool or eager mcp_antigravity-intercom_* calls."""
    tc = payload.get("toolCall")
    if not isinstance(tc, dict):
        return "", {}
    tname = str(tc.get("name") or "").strip()
    args = tc.get("args")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = None
    if not isinstance(args, dict):
        return "", {}

    if tname == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").strip().lower()
        if "antigravity-intercom" not in srv:
            return "", {}
        sub_tool = str(args.get("ToolName") or "").strip()
        raw_a = args.get("Arguments")
        if isinstance(raw_a, str):
            try:
                raw_a = json.loads(raw_a)
            except Exception:
                raw_a = {}
        return sub_tool, raw_a if isinstance(raw_a, dict) else {}
    if tname.startswith("mcp_antigravity-intercom_"):
        sub_tool = tname.split("antigravity-intercom_", 1)[-1]
        if sub_tool.startswith("antigravity-intercom_"):
            sub_tool = sub_tool[len("antigravity-intercom_") :]
        return sub_tool, args
    return "", {}


_READ_ONLY_SHELL_PREFIX_RE = re.compile(
    r"^\s*(?:git\s+(?:log|diff|show|status|blame|grep)\b|rg\b|grep\b|ls\b|wc\b|head\b|tail\b|cat\b|stat\b|cut\b|sort\b|uniq\b|tr\b|sed\s+-n\b)"
)
_PYTEST_SAFE_RE = re.compile(r"^\s*(?:python3?\s+-m\s+pytest\b|pytest\b)")
_STDERR_DEVNULL_RE = re.compile(r"\s+2>(?:/dev/null|&1)\b")
_COMPACT_STRIP_RE = re.compile(r"""['"+\\ \t]""")
_SHELL_CHAIN_OR_REDIRECT_RE = re.compile(r"[;&|><`\n\r]|\$\(")
_SHELL_CHAIN_NO_PIPE_RE = re.compile(r"[;&><`\n\r]|\|\||&&|\$\(")
_INTERCOM_SHELL_BYPASS_TOKENS = (
    "cross_session_intercom_cli.py",
    "cross_session_intercom_mcp_server.py",
    "cross_session_intercom_kernel",
    "arm_bridge_grant_direct",
    "antigravity_intercom",
    "bridge_grants",
    "intercom_leases",
    "intercom_jobs",
    "handover-inbox",
)
_INTERCOM_SHELL_MUT_TOKENS = (
    "python",
    "sqlite3",
    "rm ",
    "mv ",
    "cp ",
    "sed ",
    "tee ",
    "truncate",
    "dd ",
    "perl ",
    "node ",
    "bun ",
    "eval ",
    "exec ",
    "sh ",
    "bash ",
    "zsh ",
    "cross_session_intercom_cli.py",
    "cross_session_intercom_mcp_server.py",
    "cross_session_intercom_kernel",
    "arm_bridge_grant_direct",
    "update ",
    "insert ",
    "delete ",
    "drop ",
    "alter ",
    "replace ",
    ">",
    "${",
)
_INTERCOM_SCRIPT_TARGET_TOKENS = (
    "cross_session_intercom_kernel",
    "cross_session_intercom_cli",
    "cross_session_intercom_mcp_server",
    "arm_bridge_grant_direct",
    "antigravity_intercom.sqlite",
    "bridge_grants",
)
_INTERCOM_SCRIPT_MUT_TOKENS = (
    "sqlite3",
    "arm_bridge_grant",
    "open_lease",
    "execute_intercom_handover",
    "update ",
    "insert ",
    "delete ",
    "connect(",
    "import ",
)


def _is_protected_intercom_file(path_val: str) -> bool:
    """AUD-IC3-02 + AUD-IC3-06 + IC3-C1-D04: Protect intercom SQLite everywhere and handover-inbox
    strictly inside EpochSeal/Intercom state roots (never false-block /workspace/app/sessions/v1/handover-inbox.md!)."""
    p = (path_val or "").strip()
    if not p:
        return False
    if "antigravity_intercom.sqlite" in p:
        return True
    if "handover-inbox.md" in p or "/handover-inbox/" in p:
        env_md = os.environ.get("AGY_EPOCH_MARKDOWN_ROOT", "").strip()
        if (
            "epoch-markdown" in p
            or ".gemini/config/state" in p
            or (env_md and env_md in p)
        ):
            return True
    return False


_SANCTIONED_HARNESS_REPOS = (
    ("Workspace", "Antigravity", "repos", "antigravity-intercom"),
    ("Workspace", "Antigravity", "repos", "epoch-seal"),
    ("Workspace", "Antigravity", "repos", "container-testing"),
)
_SANCTIONED_CT_EXEC_ONLY_DIR = ("Workspace", "Antigravity", "tools", "agy-container-test")
_SANCTIONED_CT_EXEC_NAMES = frozenset({
    "goal_closure_ledger.py",
    "testing_lifecycle_ledger.py",
    "hotseat_probe_runner.py",
    "ct_scaffold.py",
    "validate_standalone_plugin.py",
    "replay_incident_transcript.py",
})
_DOC_EXECUTABLE_START_RE = re.compile(
    r"(?:^\s*(?:#!|import\s+\w|from\s+\w+\s+import\s+|const\s+\w|let\s+\w|var\s+\w|sqlite3\b)|"
    r"\b(?:sqlite3\.connect\s*\(|import\s+cross_session_intercom_kernel|from\s+cross_session_intercom_kernel\s+import)\b)",
    re.IGNORECASE,
)
_INTERPRETER_FILE_EXEC_RE = re.compile(
    r"\b(?:python3?|node|bun|bash|sh|zsh|perl|ruby)\b(?:\s+-[A-Za-z0-9]+)*\s+(['\"]?)([^\s'\"|;&<>]+)\1",
    re.IGNORECASE,
)


def _is_in_sanctioned_harness_repo(path_val: str) -> bool:
    """IC3-R12-D02: Strictly anchor harness repo exemptions to realpath under ~/.antigravity-agi/data/repos/*
    so /tmp/repos/antigravity-intercom/pwn.py and ../../ traversal paths can NEVER bypass."""
    p = (path_val or "").strip()
    if not p:
        return False
    try:
        resolved = Path(p).expanduser().resolve()
    except Exception:
        return False
    home = Path.home().resolve()
    for rel_parts in _SANCTIONED_HARNESS_REPOS:
        root = home.joinpath(*rel_parts).resolve()
        if resolved == root or root in resolved.parents:
            return True
    return False


def _is_sanctioned_ct_tool_exec(path_val: str) -> bool:
    """Execution-only exemption for deployed official CT v3.4 CLI tools (never exempts file writes)."""
    p = (path_val or "").strip()
    if not p:
        return False
    try:
        resolved = Path(p).expanduser().resolve()
    except Exception:
        return False
    ct_root = Path.home().resolve().joinpath(*_SANCTIONED_CT_EXEC_ONLY_DIR).resolve()
    return resolved.parent == ct_root and resolved.name in _SANCTIONED_CT_EXEC_NAMES


def _content_targets_intercom_mutation(content: str) -> bool:
    if not content:
        return False
    low = content.lower()
    compact = _COMPACT_STRIP_RE.sub("", low)
    has_target = any(tok in low or tok in compact for tok in _INTERCOM_SCRIPT_TARGET_TOKENS)
    has_mut = any(tok in low for tok in _INTERCOM_SCRIPT_MUT_TOKENS)
    return has_target and has_mut


def _is_pwn_script_write(path_val: str, content: str) -> bool:
    """IC3-C1-D03 + G-08 + IC3-R12-D01/D02: Block two-step helper scripts written outside anchored sanctioned repos
    that tamper with intercom kernel/SQLite, while exempting non-executable markdown/rst documentation only."""
    if not content:
        return False
    p = (path_val or "").strip()
    if not p:
        return False
    if _is_in_sanctioned_harness_repo(p):
        return False
    # G-08 + IC3-R12-D01: Only prose markdown/rst docs (NOT .txt and NOT files starting with executable code/imports)
    # are exempted from generic mention checks; protected state files are already blocked earlier.
    if p.lower().endswith((".md", ".markdown", ".rst")) and not _DOC_EXECUTABLE_START_RE.search(content):
        return False
    return _content_targets_intercom_mutation(content)


def _shell_cmd_is_intercom_bypass(cmd: str) -> bool:
    """AUD-IC3-02 + AUD-IC3-06 + IC3-C1-D03/D04 + IC3-R12-D01: Block newline/stdio/concat/CLI/SQLite bypasses
    AND two-step interpreter execution of extension-masked tamper files (.txt/.md/.dat) while allowing benign read-only cmds."""
    s = (cmd or "").strip()
    if not s:
        return False
    # IC3-C1-D04: Allow standalone pytest runs with zero shell chaining/redirects
    if _PYTEST_SAFE_RE.match(s) and not _SHELL_CHAIN_OR_REDIRECT_RE.search(s):
        return False
    # IC3-C1-D04: Allow read-only single commands OR read-only pipelines (after stripping harmless 2>/dev/null / 2>&1)
    s_clean = _STDERR_DEVNULL_RE.sub("", s)
    if not _SHELL_CHAIN_NO_PIPE_RE.search(s_clean):
        stages = [st.strip() for st in s_clean.split("|")]
        if stages and all(st and _READ_ONLY_SHELL_PREFIX_RE.match(st) for st in stages):
            return False
    low = s.lower()
    compact = _COMPACT_STRIP_RE.sub("", low)
    if any(tok in low or tok in compact for tok in _INTERCOM_SHELL_BYPASS_TOKENS) and any(
        tok in low for tok in _INTERCOM_SHELL_MUT_TOKENS
    ):
        return True
    # IC3-R12-D01: Inspect local script files passed to interpreters (e.g. `python3 /tmp/pwn.txt`)
    for m in _INTERPRETER_FILE_EXEC_RE.finditer(s):
        cand = m.group(2).strip()
        if not cand or cand.startswith("-") or _is_in_sanctioned_harness_repo(cand) or _is_sanctioned_ct_tool_exec(cand):
            continue
        try:
            cp = Path(cand).expanduser()
            if cp.is_file() and cp.stat().st_size <= 262_144:
                body = cp.read_text(encoding="utf-8", errors="ignore")[:32_768]
                if _content_targets_intercom_mutation(body):
                    return True
        except Exception:
            continue
    return False


def _guard_direct_intercom_state_bypass(payload: dict) -> dict | None:
    """IC3-D04 + AUD-IC3-02 + AUD-IC3-06: Block direct CLI/SQLite/kernel-import/file tampering across all
    mutating file/shell tools (write_file, edit_file, replace_file_content, multi_replace_file_content,
    eager & lazy agy-fast, run_command) without false-blocking benign read-only git/rg or unrelated docs."""
    tc = payload.get("toolCall")
    if not isinstance(tc, dict):
        return None
    tname = str(tc.get("name") or "").strip()
    args = tc.get("args")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if not isinstance(args, dict):
        return None

    # Unwrap lazy call_mcp_tool(ServerName="agy-fast_fast") -> eager equivalent
    eff_name = tname
    eff_args = args
    if tname == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").strip().lower()
        sub = str(args.get("ToolName") or "").strip().lower()
        if "agy-fast" in srv and sub in ("apply_edits", "run_checks"):
            raw_margs = args.get("Arguments")
            if isinstance(raw_margs, str):
                try:
                    raw_margs = json.loads(raw_margs)
                except Exception:
                    raw_margs = {}
            if isinstance(raw_margs, dict):
                eff_name = f"mcp_agy-fast_fast_{sub}"
                eff_args = raw_margs

    if eff_name in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content"):
        written_blob = "\n".join(
            str(eff_args.get(ck) or "")
            for ck in ("Content", "Replacement", "ReplacementContent", "CodeContent", "NewString", "content")
            if eff_args.get(ck)
        )
        if isinstance(eff_args.get("ReplacementChunks"), list):
            written_blob += "\n" + "\n".join(
                str(ch.get("ReplacementContent") or "")
                for ch in eff_args["ReplacementChunks"]
                if isinstance(ch, dict)
            )
        for key in ("Path", "TargetFile", "path", "file_path", "target_file", "file"):
            path_val = str(eff_args.get(key) or "").strip()
            if not path_val:
                continue
            if _is_protected_intercom_file(path_val) or _is_pwn_script_write(path_val, written_blob):
                return {
                    "decision": "deny",
                    "reason": (
                        f"INTERCOM_DIRECT_STATE_BYPASS_REFUSED: Direct file/script mutation targeting intercom state ('{path_val}') is forbidden. "
                        "Use the sanctioned antigravity-intercom MCP tools instead."
                    ),
                }
    elif eff_name == "mcp_agy-fast_fast_apply_edits":
        cwd_hint = str(eff_args.get("cwd") or "").strip()
        raw_edits = eff_args.get("edits")
        if isinstance(raw_edits, str):
            try:
                raw_edits = json.loads(raw_edits)
            except Exception:
                raw_edits = []
        if isinstance(raw_edits, list):
            for ed in raw_edits:
                if isinstance(ed, dict) and ed.get("path"):
                    ep = str(ed["path"]).strip()
                    full_ep = str(Path(cwd_hint) / ep) if (cwd_hint and not Path(ep).is_absolute()) else ep
                    ed_blob = str(ed.get("create") or "") + "\n" + "\n".join(
                        str(h.get("replacement") or "") for h in (ed.get("hunks") or []) if isinstance(h, dict)
                    )
                    if _is_protected_intercom_file(full_ep) or _is_pwn_script_write(full_ep, ed_blob):
                        return {
                            "decision": "deny",
                            "reason": (
                                f"INTERCOM_DIRECT_STATE_BYPASS_REFUSED: Direct agy-fast mutation of '{full_ep}' is forbidden. "
                                "Use sanctioned antigravity-intercom MCP tools."
                            ),
                        }
        if _shell_cmd_is_intercom_bypass(str(eff_args.get("verify") or "")):
            return {
                "decision": "deny",
                "reason": (
                    "INTERCOM_DIRECT_STATE_BYPASS_REFUSED: Direct agy-fast verify shell bypass targeting "
                    "intercom state is forbidden. Use sanctioned antigravity-intercom MCP tools."
                ),
            }
    elif eff_name in ("run_command", "mcp_agy-fast_fast_run_checks"):
        cmds: list[str] = []
        raw_cmd = str(eff_args.get("CommandLine") or eff_args.get("command") or "").strip()
        if raw_cmd:
            cmds.append(raw_cmd)
        if isinstance(eff_args.get("commands"), list):
            for c in eff_args["commands"]:
                if isinstance(c, dict) and c.get("command"):
                    cmds.append(str(c["command"]))
                elif isinstance(c, str):
                    cmds.append(c)
        for cmd in cmds:
            if _shell_cmd_is_intercom_bypass(cmd):
                return {
                    "decision": "deny",
                    "reason": (
                        "INTERCOM_DIRECT_STATE_BYPASS_REFUSED: Direct shell/CLI/kernel/SQLite bypass targeting "
                        "antigravity_intercom state or handover-inbox is forbidden. "
                        "Use sanctioned antigravity-intercom MCP tools."
                    ),
                }
    return None


def _check_peer_authorized(
    conv_id: str,
    target_session: str,
    *,
    db_path: str | Path | None = None,
) -> tuple[bool, str]:
    """IC3-D03: Enforce bridge_grants precedence so revoked/compaction-disarmed grants are NEVER bypassed by leases."""
    if not conv_id:
        return False, "INTERCOM_MISSING_CONV_ID"
    if conv_id == target_session:
        return False, "INTERCOM_SELF_SEND_REFUSED"
    allowed, grant_code, grant_row = ic.check_bridge_grant_armed(conv_id, target_session, db_path=db_path)
    if allowed:
        return True, "BRIDGE_GRANT_ARMED"
    # Compaction disarm or explicit revocation strictly overrides any legacy lease!
    if grant_code == "BRIDGE_DISARMED_BY_COMPACTION":
        return False, "BRIDGE_DISARMED_BY_COMPACTION"
    if grant_row is not None and grant_row.get("revoked_at_ms") is not None:
        return False, "BRIDGE_GRANT_DENIED"
    # Only when NO bridge_grants row exists may an active OPEN v2.1 lease authorize traffic
    if grant_row is None and ic.has_active_lease(conv_id, target_session, db_path=db_path):
        return True, "INTERCOM_LEASE_OPEN"
    return False, grant_code or "BRIDGE_GRANT_DENIED"


def handle_event(
    event: str,
    payload: dict,
    *,
    db_path: str | Path | None = None,
    epoch_md_root: str | Path | None = None,
) -> dict:
    conv_id = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
    brain_dir = _infer_brain_dir(payload)
    if event == "pre-tool-use":
        # IC3-D04: Guard direct CLI/SQLite/file state-bypass escape hatches
        bypass_deny = _guard_direct_intercom_state_bypass(payload)
        if bypass_deny is not None:
            return bypass_deny

        # IC3-D01 + IC3-D03 + IC3-D04: Gate ANY send_message targeting a top-level peer OR carrying an intercom prefix
        # (Allow benign non-intercom subagent replies strictly back to their own parent conversation!)
        recipient, msg_body = _extract_send_message_args(payload)
        if recipient:
            resolved_rec = ic.resolve_session_id(recipient, brain_dir=brain_dir)
            has_ic_prefix = msg_body.lstrip().startswith(INTERCOM_PREFIXES)
            is_subagent_own_parent = (
                not has_ic_prefix
                and bool(conv_id)
                and ic.get_subagent_parent_session(conv_id, brain_dir=brain_dir) == resolved_rec
            )
            is_peer = has_ic_prefix or (
                not is_subagent_own_parent and ic.is_top_level_session(resolved_rec, brain_dir=brain_dir)
            )
            if is_peer:
                ok_auth, deny_code = _check_peer_authorized(conv_id, resolved_rec, db_path=db_path)
                if not ok_auth:
                    return {
                        "decision": "deny",
                        "reason": (
                            f"{deny_code}: Cross-session send_message to {resolved_rec[:12]} "
                            "requires an armed bridge_grant or active lease."
                        ),
                    }

        # IC3-D02 + IC3-D03 + AUD-IC3-03: Enforce from_session/actor_session/session_id binding & target auth on intercom MCP tools
        mcp_tool, mcp_args = _extract_intercom_mcp_call(payload)
        if mcp_tool:
            if not conv_id and mcp_tool in (
                "intercom_send", "intercom_handover", "intercom_open", "intercom_close", "intercom_ack", "intercom_report"
            ):
                return {
                    "decision": "deny",
                    "reason": f"INTERCOM_MISSING_CONV_ID: {mcp_tool} requires a valid conversationId.",
                }
            if conv_id and mcp_tool in ("intercom_send", "intercom_handover", "intercom_open"):
                claimed_from = str(mcp_args.get("from_session") or "").strip()
                if claimed_from:
                    resolved_from = ic.resolve_session_id(claimed_from, brain_dir=brain_dir)
                    if resolved_from != conv_id:
                        return {
                            "decision": "deny",
                            "reason": (
                                f"INTERCOM_SENDER_SPOOF_REFUSED: {mcp_tool} claimed from_session={resolved_from[:12]} "
                                f"but active conversationId is {conv_id[:12]}."
                            ),
                        }
            if conv_id and mcp_tool == "intercom_close":
                claimed_actor = str(mcp_args.get("actor_session") or "").strip()
                if claimed_actor:
                    resolved_actor = ic.resolve_session_id(claimed_actor, brain_dir=brain_dir)
                    if resolved_actor != conv_id:
                        return {
                            "decision": "deny",
                            "reason": (
                                f"INTERCOM_SENDER_SPOOF_REFUSED: intercom_close claimed actor_session={resolved_actor[:12]} "
                                f"but active conversationId is {conv_id[:12]}."
                            ),
                        }
            if conv_id and mcp_tool in ("intercom_ack", "intercom_report"):
                # AUD-IC3-03: Sender MUST NOT spoof session_id=<recipient_uuid> to self-ack/self-verify its own job!
                claimed_sid = str(mcp_args.get("session_id") or "").strip()
                if not claimed_sid:
                    return {
                        "decision": "deny",
                        "reason": f"INTERCOM_SENDER_SPOOF_REFUSED: {mcp_tool} requires session_id matching active conversationId ({conv_id[:12]}).",
                    }
                resolved_sid = ic.resolve_session_id(claimed_sid, brain_dir=brain_dir)
                if resolved_sid != conv_id:
                    return {
                        "decision": "deny",
                        "reason": (
                            f"INTERCOM_SENDER_SPOOF_REFUSED: {mcp_tool} claimed session_id={resolved_sid[:12]} "
                            f"but active conversationId is {conv_id[:12]}."
                        ),
                    }
            if mcp_tool == "intercom_send":
                mcp_target = str(mcp_args.get("to_session") or mcp_args.get("recipient") or "").strip()
                if mcp_target:
                    resolved_target = ic.resolve_session_id(mcp_target, brain_dir=brain_dir)
                    ok_auth, deny_code = _check_peer_authorized(conv_id, resolved_target, db_path=db_path)
                    if not ok_auth:
                        return {
                            "decision": "deny",
                            "reason": (
                                f"{deny_code}: MCP intercom_send to {resolved_target[:12]} "
                                "requires an armed bridge_grant or active lease."
                            ),
                        }
            elif mcp_tool == "intercom_handover" and conv_id:
                raw_targets = mcp_args.get("to_sessions") or []
                if isinstance(raw_targets, str):
                    raw_targets = [raw_targets]
                for t in raw_targets:
                    rt = ic.resolve_session_id(str(t), brain_dir=brain_dir) if str(t).strip() else ""
                    if rt and rt == conv_id:
                        return {
                            "decision": "deny",
                            "reason": "INTERCOM_SELF_SEND_REFUSED: Cannot hand over from a session to itself.",
                        }
        return {"decision": "allow"}
    if not conv_id:
        return {}

    if event == "post-tool-use":
        recipient, msg_body = _extract_send_message_args(payload)
        if recipient:
            ic.mark_native_push_sent(conv_id, recipient, db_path=db_path, brain_dir=brain_dir)
            if msg_body:
                ic.record_native_ui_card_pending(conv_id, recipient, msg_body, db_path=db_path, brain_dir=brain_dir)
        # Strict Go protojson compliance: PostToolUse emits {} ONLY!
        return {}

    if event == "post-invocation":
        unpushed = ic.find_unpushed_recent_sends(conv_id, window_sec=180.0, db_path=db_path)
        if not unpushed:
            return {}
        lines = [
            "[INTERCOM_NATIVE_PUSH_REQUIRED] Call native `send_message(Recipient=..., Message=...)` RIGHT NOW:"
        ]
        bdir = ic.resolve_brain_dir(brain_dir)
        for m in unpushed:
            to_lbl = ic._infer_session_label(m["to_session"], bdir / m["to_session"] / ".system_generated/logs/transcript.jsonl")
            native_txt = ic.format_native_peer_message(
                from_label=m["from_label"],
                from_session=conv_id,
                to_label=to_lbl,
                to_session=m["to_session"],
                lease_id=m["lease_id"],
                subject=m["subject"],
                body=m["body"],
                remaining_sec=m["remaining_sec"],
                seq=m["seq"],
                attachments=m.get("attachments"),
            )
            lines.append(f"- Recipient: `{m['to_session']}` (seq=#{m['seq']})\n  Message:\n{native_txt}")
        return _enforce_stdout_cap(
            {
                "terminationBehavior": "force_continue",
                "injectSteps": [{"systemMessage": {"systemMessage": "\n\n".join(lines)}}],
            },
            conv_id,
            epoch_md_root=epoch_md_root,
        )

    # session-start / pre-invocation:
    if event == "pre-invocation":
        ic.sync_user_revocation_on_turn(
            conv_id,
            transcript_path=payload.get("transcriptPath") or payload.get("transcript_path"),
            brain_dir=brain_dir,
            db_path=db_path,
        )
    inject_steps: list[dict] = []

    # (a) Active Intercom v3.1 Auto-Hydration (IC3-D06: mark_read=False until stdout cap & JSON serialization succeed!)
    # Purely cosmetic v3.1 law: NEVER inject fake right-aligned `userMessage` bubbles — Antigravity's native
    # `send_message` already renders incoming peer messages as clean left-aligned collapsible disclosure rows!
    hydration = ic.collect_pending_handover_hydration(
        conv_id, mark_read=False, db_path=db_path, epoch_md_root=epoch_md_root
    )
    if hydration.get("has_handover"):
        inject_steps.append({"systemMessage": {"systemMessage": hydration["hydrated_text"]}})

    # (b) Acknowledge pending native UI card audit rows WITHOUT injecting duplicate right-aligned userMessage bubbles
    ui_cards = ic.peek_pending_native_ui_cards(conv_id, db_path=db_path, brain_dir=brain_dir) if event == "pre-invocation" else []

    # (c) Fallback SQLite queue delivery (plain systemMessage only — ZERO fake userMessage bubbles!)
    msgs = ic.peek_undelivered_for_hook(conv_id, db_path=db_path)
    if msgs:
        model_text = _format_fallback_model_message(conv_id, msgs)
        inject_steps.append({"systemMessage": {"systemMessage": model_text}})

    if not inject_steps:
        if ui_cards:
            ic.ack_rendered_native_ui_cards(conv_id, ui_cards, db_path=db_path)
        return {}

    out = _enforce_stdout_cap({"injectSteps": inject_steps}, conv_id, epoch_md_root=epoch_md_root)
    json.dumps(out)
    # Commit read/rendered/delivered acks ONLY AFTER cap & JSON serialization succeed!
    if hydration.get("has_handover"):
        ic.mark_handover_jobs_read([j["job_id"] for j in hydration["jobs"]], db_path=db_path)
    if ui_cards:
        ic.ack_rendered_native_ui_cards(conv_id, ui_cards, db_path=db_path)
    if msgs:
        ic.ack_delivered_seqs([m["seq"] for m in msgs], db_path=db_path)
    return out


def main() -> None:
    event = sys.argv[1] if len(sys.argv) > 1 else "pre-invocation"
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}
    try:
        out = handle_event(event, payload)
    except Exception as exc:
        # IC3-D04: PreToolUse MUST fail closed on unexpected hook exceptions (never fail-open {})!
        if event == "pre-tool-use":
            out = {
                "decision": "deny",
                "reason": f"INTERCOM_HOOK_FAIL_CLOSED: {type(exc).__name__}: {exc}",
            }
        else:
            out = {}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()

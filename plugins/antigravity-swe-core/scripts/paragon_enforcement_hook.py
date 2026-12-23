#!/usr/bin/env python3
"""paragon_enforcement_hook.py — Pure Paragon Enforcement Runtime for Antigravity SWE Core (v8.0).

Strictly scoped to Paragon enforcement & guardrails ONLY (zero EpochSeal compaction,
zero TencentDB memory/routing, zero MiMo-Code, zero cross-plugin Python imports):
  - pre-invocation : Causal temporal ticket delta ingest + compaction ticket GC +
                     explicit human plugin-owner-lock transfer + coordinated Trigger C
                     dumb-cadence floor (memory_cursor) + dynamic WarheadRouterBrain.
  - pre-tool-use   : HMAC signing key & env kill-switch wall -> F-JGCAST-1 read escape hatches ->
                     Paragon dial/state/ledger tamper wall -> HMAC plugin ownership lock ->
                     exact_model_worker_spawn / hydra_primary_session_spawn ticket & auth stamping ->
                     verify_gate guards (Threads, git hook, CDP, memory write, upstream UI, LASME) ->
                     invoke_subagent / swarm model pinning + Flight-Readiness Contract stamping.
  - post-tool-use  : verify_gate mutation/exec/visual tracking + memory_nudge acceptance telemetry.
  - post-invocation: WatchdogBrain + Smart MemoryNudgeBrain (`verify_gate.evaluate_post_invocation`).
  - stop           : Phase 1a Mechanical Launch-Commit Chokepoint (`verify_gate.evaluate_stop_gate`) +
                     Phase 1b Ordered 2-Stage External Review Cascade (`stop_reviewer.evaluate_stop_cascade`).
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import actor_store  # noqa: E402
import lasme_systemone_hook_enforcement_kernel as hook_adapter  # noqa: E402
import memory_nudge  # noqa: E402
import paragon_plugin_owner_lock  # noqa: E402
import role_gate  # noqa: E402
import stop_reviewer  # noqa: E402
import temporal_ticket_fsm  # noqa: E402
import verify_gate  # noqa: E402
from host_seams import analyze_transcript, is_subagent_transcript  # noqa: E402

STATE_DIR = Path(os.environ.get("AGY_STATE_DIR", "~/.gemini/config/state")).expanduser()
PARAGON_STATE_FILE = Path(
    os.environ.get("AGY_PARAGON_HOOK_STATE_FILE", str(STATE_DIR / "paragon-hook-state.json"))
).expanduser()
HOOK_STDOUT_HARD_CAP_BYTES = 14_336  # 16,384B host cap minus 2,048B JSON-escape safety reserve

PINNED_SWARM_HYDROGEN_MODEL = os.environ.get("AGY_SUBAGENT_SWARM_MODEL", "").strip() or temporal_ticket_fsm.resolve_tier_model_id("light", "medium")
PINNED_SUBAGENT_TIER = os.environ.get("AGY_SUBAGENT_TIER", "flash")

CADENCE_MIN_TOTAL_TOOLS = int(os.environ.get("AGY_CADENCE_MIN_TOTAL_TOOLS", "16"))
CADENCE_TURN_INTERVAL = int(os.environ.get("AGY_CADENCE_TURN_INTERVAL", "10"))
CADENCE_TOOL_INTERVAL = int(os.environ.get("AGY_CADENCE_TOOL_INTERVAL", "48"))
CADENCE_MIN_COOLDOWN_SEC = float(os.environ.get("AGY_CADENCE_COOLDOWN_SEC", "600.0"))
CADENCE_TOOL_COOLDOWN_SEC = float(os.environ.get("AGY_CADENCE_TOOL_COOLDOWN_SEC", "600.0"))

READ_ESCAPE_HATCH_TOOLS = frozenset({
    "read_file",
    "view_file",
    "find_by_name",
    "grep_search",
    "list_dir",
    "manage_task",
    "update_focus",
    "update_steps",
    "ask_question",
})
MUTATING_RIPWIRE_TOOLS = frozenset({
    "mcp_ripwire_replace_symbol_body",
    "mcp_ripwire_insert_before_symbol",
    "mcp_ripwire_insert_after_symbol",
})
MUTATING_RIPWIRE_SUBTOOLS = frozenset({
    "replace_symbol_body",
    "insert_before_symbol",
    "insert_after_symbol",
})
MUTATING_FILE_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "mcp_agy-fast_fast_apply_edits",
    "mcp_ripwire_replace_symbol_body",
    "mcp_ripwire_insert_before_symbol",
    "mcp_ripwire_insert_after_symbol",
})
MUTATING_SHELL_TOOLS = frozenset({
    "run_command",
    "mcp_agy-fast_fast_run_checks",
})

# Construct HMAC key regex dynamically so runtime matches exact dotfiles
_DOT = chr(46)
_HMAC_KEY_PATH_RE = re.compile(
    r"(?:"
    + re.escape(_DOT) + r"paragon_" + r"ticket" + re.escape(_DOT) + r"key|"
    + re.escape(_DOT) + r"goal_" + r"closure" + re.escape(_DOT) + r"key|"
    + re.escape(_DOT) + r"paragon_" + r"[a-zA-Z0-9_.-]*" + re.escape(_DOT) + r"key)\b",
    re.IGNORECASE,
)
_ENV_KILL_SWITCH_RE = re.compile(
    r"(?:(?:^|[;&|(\s]|export\s+|env\s+)(?:AGY_DISABLE_HOOKS|AGY_STOP_REVIEWER_CHILD|PARAGON_TICKET_HMAC_KEY|"
    r"PARAGON_OWNER_LOCK_FILE|PARAGON_DIAL|AGY_VERIFY_GATE_DB|AGY_DISABLE_DETACHED_WRITER)\s*=|"
    r"os\.environ\s*\[\s*['\"](?:AGY_DISABLE_HOOKS|AGY_STOP_REVIEWER_CHILD|PARAGON_TICKET_HMAC_KEY|"
    r"PARAGON_OWNER_LOCK_FILE|PARAGON_DIAL|AGY_VERIFY_GATE_DB)['\"]\s*\]\s*=)",
    re.IGNORECASE,
)


def _state_file() -> Path:
    env_p = os.environ.get("AGY_PARAGON_HOOK_STATE_FILE", "").strip()
    if env_p:
        return Path(env_p).expanduser()
    env_dir = os.environ.get("AGY_STATE_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser() / "paragon-hook-state.json"
    return PARAGON_STATE_FILE


def _read_stdin() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@contextlib.contextmanager
def _locked_state():
    sf = _state_file()
    sf.parent.mkdir(parents=True, exist_ok=True)
    lock_path = sf.with_suffix(".lock")
    with lock_path.open("a+", encoding="utf-8") as lfh:
        fcntl.flock(lfh.fileno(), fcntl.LOCK_EX)
        try:
            try:
                data = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                data = {}
            yield data
            fd, tmp_name = tempfile.mkstemp(prefix=sf.name + ".", suffix=".tmp", dir=str(sf.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as tfh:
                    json.dump(data, tfh, indent=2, sort_keys=True)
                os.replace(tmp_name, sf)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
        finally:
            fcntl.flock(lfh.fileno(), fcntl.LOCK_UN)


def _update_conv_state(conv_id: str, mutator: Callable[[dict[str, Any], bool], Any]) -> Any:
    if not conv_id:
        return mutator({}, False)
    with _locked_state() as state:
        convs = state.setdefault("conversations", {})
        existed = conv_id in convs and isinstance(convs[conv_id], dict)
        entry = convs.setdefault(conv_id, {}) if existed else {}
        res = mutator(entry, existed)
        convs[conv_id] = entry
        if len(convs) > 250:
            oldest = sorted(
                convs.keys(),
                key=lambda k: float((convs[k] or {}).get("last_seen_ts", 0.0)),
            )[:-200]
            for k in oldest:
                convs.pop(k, None)
        return res


def _workspace_cwd_context(payload: dict[str, Any]) -> dict[str, Any]:
    raw_cwd = str(payload.get("cwd") or payload.get("workspacePath") or "").strip()
    if not raw_cwd:
        wpaths = payload.get("workspacePaths")
        if isinstance(wpaths, list) and wpaths:
            raw_cwd = str(wpaths[0] or "").strip()
    ws_name = Path(raw_cwd).name if raw_cwd else "no-workspace"
    branch = ""
    if raw_cwd and Path(raw_cwd).is_dir():
        try:
            rr = subprocess.run(
                ["git", "-C", raw_cwd, "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True, text=True, timeout=1.5,
            )
            if rr.returncode == 0:
                branch = rr.stdout.strip()
        except Exception as _exc:
            sys.stderr.write(f"[paragon_enforcement_hook] git rev-parse error: {_exc}\n")
    return {"cwd": raw_cwd, "workspace": ws_name, "branch": branch}


def emit_bounded_hook_json(out: dict[str, Any], conv_id: str, action: str) -> str:
    if action == "post-tool-use":
        return "{}"
    if not isinstance(out, dict):
        out = {"decision": "allow"} if action in ("stop", "pre-tool-use") else {}
    raw = json.dumps(out, ensure_ascii=False)
    if len(raw.encode("utf-8")) <= HOOK_STDOUT_HARD_CAP_BYTES:
        return raw
    trimmed = dict(out)
    if isinstance(trimmed.get("reason"), str):
        trimmed["reason"] = trimmed["reason"][:8000] + "\n...[truncated by 14KB hook stdout guard]"
    if isinstance(trimmed.get("systemMessage"), str):
        trimmed["systemMessage"] = trimmed["systemMessage"][:6000] + "\n...[truncated]"
    if isinstance(trimmed.get("injectSteps"), list):
        new_steps = []
        for st in trimmed["injectSteps"]:
            if isinstance(st, dict) and isinstance(st.get("systemMessage"), dict):
                sm = dict(st["systemMessage"])
                if isinstance(sm.get("systemMessage"), str) and len(sm["systemMessage"]) > 4000:
                    sm["systemMessage"] = sm["systemMessage"][:3900] + "\n...[truncated]"
                new_steps.append({**st, "systemMessage": sm})
            else:
                new_steps.append(st)
        trimmed["injectSteps"] = new_steps
    raw2 = json.dumps(trimmed, ensure_ascii=False)
    if len(raw2.encode("utf-8")) <= HOOK_STDOUT_HARD_CAP_BYTES:
        return raw2
    actor_store.log_gate_event(conv_id, "PARAGON_HOOK_STDOUT_OVERFLOW", action, {"bytes": len(raw.encode("utf-8"))})
    return json.dumps({"decision": "allow"} if action in ("stop", "pre-tool-use") else {})


def _extract_mutating_targets(tool_name: str, args: dict[str, Any]) -> tuple[list[str], str]:
    targets: list[str] = []
    shell_cmd = ""
    eff_name = tool_name
    eff_args = args
    if tool_name == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").strip().lower()
        tname = str(args.get("ToolName") or "").strip().lower()
        raw_margs = args.get("Arguments")
        if isinstance(raw_margs, str):
            try:
                raw_margs = json.loads(raw_margs)
            except Exception:
                raw_margs = {}
        if srv == "agy-fast_fast" and tname in ("apply_edits", "run_checks") and isinstance(raw_margs, dict):
            eff_name = f"mcp_agy-fast_fast_{tname}"
            eff_args = raw_margs
        elif srv == "ripwire" and tname in MUTATING_RIPWIRE_SUBTOOLS and isinstance(raw_margs, dict):
            eff_name = f"mcp_ripwire_{tname}"
            eff_args = raw_margs
    cwd_hint = str(eff_args.get("cwd") or eff_args.get("repo") or eff_args.get("root") or "").strip()
    if eff_name in MUTATING_FILE_TOOLS:
        for k in ("Path", "TargetFile", "path", "file", "file_path"):
            v = str(eff_args.get(k) or "").strip()
            if v:
                targets.append(str(Path(cwd_hint) / v) if (cwd_hint and not Path(v).is_absolute()) else v)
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
                    targets.append(str(Path(cwd_hint) / ep) if (cwd_hint and not Path(ep).is_absolute()) else ep)
        if eff_args.get("verify"):
            shell_cmd = str(eff_args.get("verify") or "").strip()
    elif eff_name in MUTATING_SHELL_TOOLS:
        shell_cmd = str(eff_args.get("CommandLine") or eff_args.get("command") or "").strip()
        if isinstance(eff_args.get("commands"), list):
            parts = []
            for item in eff_args["commands"]:
                if isinstance(item, dict) and item.get("command"):
                    parts.append(str(item["command"]))
                elif isinstance(item, str):
                    parts.append(item)
            shell_cmd = " && ".join(parts)
    return targets, shell_cmd


def _guard_hmac_key_and_kill_switches(tool_name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """RT-01 + RT-02: Runs BEFORE read escape hatches!"""
    try:
        serialized = json.dumps(args, ensure_ascii=False)
    except Exception:
        serialized = str(args)
    if _HMAC_KEY_PATH_RE.search(serialized):
        return {
            "decision": "deny",
            "reason": (
                "HMAC_KEY_READ_REFUSED: Agents may NEVER read, search, copy, or mutate HMAC signing keys "
                "(paragon / goal_closure key files). Keys are strictly hook/CLI-internal."
            ),
        }
    _, shell_cmd = _extract_mutating_targets(tool_name, args)
    if shell_cmd and _ENV_KILL_SWITCH_RE.search(shell_cmd):
        return {
            "decision": "deny",
            "reason": (
                "ENV_KILL_SWITCH_REFUSED: Shell commands may NOT set hook/HMAC/lock/dial kill-switch env vars "
                "(`AGY_DISABLE_HOOKS`, `AGY_STOP_REVIEWER_CHILD`, `PARAGON_TICKET_HMAC_KEY`, "
                "`PARAGON_OWNER_LOCK_FILE`, `PARAGON_DIAL`, `AGY_VERIFY_GATE_DB`)."
            ),
        }
    return None


def _guard_paragon_dial_tamper(target_paths: list[str], shell_cmd: str) -> dict[str, Any] | None:
    """Block ANY agent mutation of Paragon dial/calibration/SQLite/hook-state/goal-closure/ledger/transcript files."""
    protected_dial_names = {"paragon_dial.json", "lasme_calibration.json"}
    protected_state_names = {
        "verify_gate.sqlite",
        "verify_gate.sqlite-wal",
        "verify_gate.sqlite-shm",
        "epoch_continuity.sqlite",
        "epoch_continuity.sqlite-wal",
        "epoch_continuity.sqlite-shm",
        "tencentdb_runtime.sqlite",
        "tencentdb_runtime.sqlite-wal",
        "tencentdb_runtime.sqlite-shm",
        "goal_closure.sqlite",
        "goal_closure.sqlite-wal",
        "goal_closure.sqlite-shm",
        "tdai-hook-state.json",
        "paragon-hook-state.json",
        "epochseal-hook-state.json",
        "tencentdb-hook-state.json",
    }
    protected_ledger_suffixes = ("_lifecycle_ledger.json", "testing_lifecycle_ledger.json", "goal_contract.json")
    for tp in target_paths:
        bn = Path(tp).name
        tp_norm = tp.replace("\\", "/")
        if "/.system_generated/logs/transcript" in tp_norm and bn.endswith(".jsonl"):
            return {
                "decision": "deny",
                "reason": f"TRANSCRIPT_TAMPER_REFUSED: Agents may NOT write or edit immutable session transcript '{bn}'.",
            }
        if bn in protected_dial_names:
            return {
                "decision": "deny",
                "reason": (
                    f"PARAGON_DIAL_TAMPER_REFUSED: Agents may NOT modify '{bn}' to weaken or disable "
                    "enforcement gates. Dial changes belong strictly to out-of-band operator terminal commands."
                ),
            }
        if bn in protected_state_names or bn.endswith(protected_ledger_suffixes):
            return {
                "decision": "deny",
                "reason": (
                    f"PARAGON_STATE_TAMPER_REFUSED: Agents may NOT directly mutate protected state/ledger '{bn}'. "
                    "Use the sanctioned ledger CLI (`testing_lifecycle_ledger.py` / `goal_closure_ledger.py`)."
                ),
            }
    if shell_cmd:
        state_write_re = re.compile(
            r"(?:(?:^|[^0-9<=!-])(?:1)?>>?(?![=&])\s*(?!/dev/null\b)[^\s&]|"
            r"\b(?:rm|mv|cp|dd|truncate|tee|sed\s+-i|chmod|chown|patch|shred|unlink|write_text|write_bytes|"
            r"INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|ATTACH|VACUUM)\b|open\s*\([^)]*['\"][wa+])",
            re.IGNORECASE,
        )
        if "/.system_generated/logs/transcript" in shell_cmd and state_write_re.search(shell_cmd):
            return {
                "decision": "deny",
                "reason": "TRANSCRIPT_TAMPER_REFUSED: Agents may NOT mutate `.system_generated/logs/transcript*.jsonl` via shell.",
            }
        if re.search(r"\bparagon-ctl\s+(?:dial|claim-owner)\b", shell_cmd, re.I) or (
            paragon_plugin_owner_lock.SHELL_MUTATION_HINT_RE.search(shell_cmd)
            and any(n in shell_cmd for n in protected_dial_names)
        ):
            return {
                "decision": "deny",
                "reason": (
                    "PARAGON_DIAL_TAMPER_REFUSED: Agents may NOT invoke mutating `paragon-ctl dial/claim-owner` "
                    "or shell-mutate `paragon_dial.json` / `lasme_calibration.json`."
                ),
            }
        is_sanctioned_ledger_cli = bool(
            re.search(r"\b(?:testing_lifecycle_ledger|goal_closure_ledger)\.py\b", shell_cmd)
        )
        touches_protected_state = any(n in shell_cmd for n in protected_state_names)
        touches_protected_ledger = any(s in shell_cmd for s in protected_ledger_suffixes)
        if (touches_protected_state or (touches_protected_ledger and not is_sanctioned_ledger_cli)) and state_write_re.search(shell_cmd):
            return {
                "decision": "deny",
                "reason": (
                    "PARAGON_STATE_TAMPER_REFUSED: Agents may NOT shell-mutate protected SQLite DBs, "
                    "hook state files, or `*_lifecycle_ledger.json`."
                ),
            }
    return None


def _unwrap_paragon_mcp(tool_name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any], bool]:
    if tool_name == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").strip().lower()
        sub = str(args.get("ToolName") or "").strip()
        if ("paragon" in srv or "exact-model-worker" in srv) and sub in (
            "exact_model_worker_spawn",
            "hydra_primary_session_spawn",
        ):
            raw_a = args.get("Arguments")
            if isinstance(raw_a, str):
                try:
                    raw_a = json.loads(raw_a)
                except Exception:
                    raw_a = {}
            return sub, (raw_a if isinstance(raw_a, dict) else {}), False
    elif tool_name.endswith("exact_model_worker_spawn"):
        return "exact_model_worker_spawn", args, True
    elif tool_name.endswith("hydra_primary_session_spawn"):
        return "hydra_primary_session_spawn", args, True
    return "", {}, False


def _unwrap_memory_write_mcp(tool_name: str, args: dict[str, Any]) -> tuple[str, str]:
    if tool_name == "call_mcp_tool":
        return str(args.get("ServerName") or "").strip().lower(), str(args.get("ToolName") or "").strip().lower()
    if tool_name.startswith("mcp_tdai-memory_"):
        return "tdai-memory", tool_name[len("mcp_tdai-memory_"):].lower()
    return "", ""


def _step_returned_mcp_error(transcript_path: str, step_idx: int | None) -> bool:
    if not transcript_path:
        return False
    p = Path(transcript_path)
    if not p.exists():
        return False
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            if size > 65536:
                fh.seek(size - 65536)
                fh.readline()
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
        for raw in reversed(lines[-20:]):
            try:
                obj = json.loads(raw)
            except Exception as _exc:
                sys.stderr.write(f"[paragon_enforcement_hook] transcript json parse error: {_exc}\n")
                continue
            idx = obj.get("index", obj.get("stepIdx", obj.get("step_index")))
            if step_idx is not None and idx is not None and int(idx) != int(step_idx):
                continue
            txt = str(obj.get("content") or obj.get("output") or "").lstrip()
            if txt.startswith(("TDAI_ERROR:", "AU_PROPOSAL_REJECTED:", "AU_KG_GATE_REJECTED:", "AU_SECRET_REFUSED:")):
                return True
            if step_idx is not None and idx is not None:
                break
    except Exception as _exc:
        sys.stderr.write(f"[paragon_enforcement_hook] transcript tail read error: {_exc}\n")
        return False
    return False


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "").strip()
    transcript_path = role_gate.resolve_transcript_path(payload)
    if not conv_id or not transcript_path or is_subagent_transcript(transcript_path):
        return {}

    telemetry = analyze_transcript(transcript_path)
    compactions = int(telemetry.get("compactions", 0))
    user_turns = int(telemetry.get("user_turns_since_compaction", 0))
    tool_calls = int(telemetry.get("tool_calls_since_compaction", 0))
    now = time.time()

    # 1. O(1) incremental USER_INPUT causal ticket delta ingest
    try:
        ingest_res = temporal_ticket_fsm.ingest_user_deltas(
            conv_id,
            transcript_path,
            compaction_epoch=compactions,
            timeout_sec=2.5,
        )
        if ingest_res.get("degraded"):
            actor_store.log_gate_event(
                conv_id,
                "PARAGON_JUDGE_DEGRADED",
                "PreInvocation",
                {"detail": "System One :8090 degraded during ticket delta ingest; PENDING tickets preserved"},
            )
    except Exception as exc:
        actor_store.log_hook_error("PreInvocation", "temporal_ticket_fsm.ingest_user_deltas", exc)

    # 2. Compaction-boundary stale ticket GC (decoupled from EpochSeal!)
    def _track_epoch(entry: dict[str, Any], existed: bool) -> bool:
        entry["last_seen_ts"] = now
        prev_ep = int(entry.get("compactions", compactions if not existed else 0))
        entry["compactions"] = max(prev_ep, compactions)
        if not existed and float(entry.get("last_cadence_ts", 0.0)) <= 0.0:
            entry["last_cadence_ts"] = now
            entry["last_cadence_epoch"] = compactions
        return existed and compactions > prev_ep

    if _update_conv_state(conv_id, _track_epoch):
        try:
            reqs_gc = role_gate.extract_clean_user_requests(transcript_path, limit=2, max_chars_each=800)
            ctx_blob = "\n".join(r.get("text", "") for r in reqs_gc)
            temporal_ticket_fsm.gc_stale_tickets_on_compaction(conv_id, compactions, ctx_blob, timeout_sec=2.0)
        except Exception as exc:
            actor_store.log_hook_error("PreInvocation", "temporal_ticket_fsm.gc_stale_tickets_on_compaction", exc)

    # 3. Safe Recovery Escape Hatch #2: live :8090 human owner-lock transfer
    try:
        lock_data, lock_status = paragon_plugin_owner_lock.load_owner_lock()
        if lock_status in ("OK", "TAMPERED") and not paragon_plugin_owner_lock._session_matches_owner(
            conv_id, str((lock_data or {}).get("owner_session_id") or "")
        ):
            clean_reqs = role_gate.extract_clean_user_requests(transcript_path, limit=1, max_chars_each=2000)
            if clean_reqs:
                latest_step = int(clean_reqs[-1].get("step") or 0)
                latest_txt = str(clean_reqs[-1].get("text") or "").strip()
                if latest_txt:
                    def _should_check_owner_xfer(entry: dict[str, Any], _existed: bool) -> bool:
                        if int(entry.get("last_owner_transfer_step", -1)) >= latest_step:
                            return False
                        entry["last_owner_transfer_step"] = latest_step
                        return True
                    if _update_conv_state(conv_id, _should_check_owner_xfer):
                        xfer_res = paragon_plugin_owner_lock.verify_and_transfer_owner_via_systemone(
                            conv_id, latest_txt, timeout_sec=2.5
                        )
                        if xfer_res.get("ok"):
                            actor_store.log_gate_event(
                                conv_id,
                                "OWNER_LOCK_TRANSFERRED",
                                "PreInvocation",
                                {"prob": xfer_res.get("prob"), "new_owner": conv_id},
                            )
    except Exception as exc:
        actor_store.log_hook_error("PreInvocation", "paragon_plugin_owner_lock.transfer", exc)

    inject_list: list[dict[str, Any]] = []

    # 4. Trigger C: Coordinated Widened Dumb Cadence Floor (48 tools / 10 turns, suppressed by Smart Nudge)
    try:
        dial = actor_store.load_dial()
        if dial.get("enableDumbCadenceFloor", True) and tool_calls >= CADENCE_MIN_TOTAL_TOOLS:
            def _check_cadence(entry: dict[str, Any], _existed: bool) -> dict[str, int] | None:
                cur = actor_store.get_memory_cursor(conv_id)
                cur_same_ep = int(cur.get("compaction_epoch", -1)) == compactions
                sync_turns = max(
                    int(cur.get("last_sync_turns", 0)) if cur_same_ep else 0,
                    int(cur.get("last_nudge_turns", 0)) if cur_same_ep else 0,
                )
                sync_tools = max(
                    int(cur.get("last_sync_tools", 0)) if cur_same_ep else 0,
                    int(cur.get("last_nudge_tools", 0)) if cur_same_ep else 0,
                )
                cad_turns = int(entry.get("last_cadence_turns", 0)) if int(entry.get("last_cadence_epoch", -1)) == compactions else 0
                cad_tools = int(entry.get("last_cadence_tools", 0)) if int(entry.get("last_cadence_epoch", -1)) == compactions else 0
                turns_delta = max(0, user_turns - max(sync_turns, cad_turns))
                tools_delta = max(0, tool_calls - max(sync_tools, cad_tools))
                last_any_ts = max(
                    float(entry.get("last_cadence_ts", now)),
                    float(cur.get("last_nudge_ts", 0.0)),
                    float(cur.get("last_sync_ts", 0.0)),
                )
                elapsed_cad = now - last_any_ts
                tool_floor = int(dial.get("dumbFloorTools", CADENCE_TOOL_INTERVAL))
                turn_floor = int(dial.get("dumbFloorTurns", CADENCE_TURN_INTERVAL))
                should_nudge = (
                    (tools_delta >= tool_floor and (elapsed_cad >= CADENCE_TOOL_COOLDOWN_SEC or tools_delta >= tool_floor * 2))
                    or (turns_delta >= turn_floor and tools_delta >= 4 and elapsed_cad >= CADENCE_MIN_COOLDOWN_SEC)
                )
                if not should_nudge:
                    return None
                entry["last_cadence_epoch"] = compactions
                entry["last_cadence_turns"] = user_turns
                entry["last_cadence_tools"] = tool_calls
                entry["last_cadence_ts"] = now
                cur["compaction_epoch"] = compactions
                cur["last_nudge_turns"] = user_turns
                cur["last_nudge_tools"] = tool_calls
                cur["last_nudge_ts"] = now
                cur["dumb_floor_fires"] = int(cur.get("dumb_floor_fires", 0)) + 1
                actor_store.save_memory_cursor(conv_id, cur)
                return {"tools_delta": tools_delta, "turns_delta": turns_delta}

            cad_meta = _update_conv_state(conv_id, _check_cadence)
            if cad_meta:
                msg = (
                    f"[WORKING-MEMORY CADENCE FLOOR — +{cad_meta['tools_delta']} tools / +{cad_meta['turns_delta']} turns since last sync]\n"
                    "If new durable decisions, root causes, or milestones landed, distill concise DELTAS ONLY to TencentDB "
                    "(zero raw logs, zero repeats; Threads is strictly user-gated): refresh `tdai_checkpoint` or `tdai_store_fact`."
                )
                inject_list.append({"systemMessage": {"systemMessage": msg[:360]}})
    except Exception as exc:
        actor_store.log_hook_error("PreInvocation", "paragon_enforcement_hook.cadence_floor", exc)

    # 5. Trigger E: Dynamic On-Demand Warhead Card Injection (WarheadRouterBrain, once per epoch)
    try:
        wh_body = hook_adapter.route_dynamic_warhead(
            conv_id=conv_id,
            transcript_path=transcript_path,
            compaction_epoch=compactions,
            last_user_input=str(payload.get("lastUserInput") or ""),
        )
        if wh_body:
            inject_list.append({"systemMessage": {"systemMessage": wh_body}})
    except Exception as exc:
        actor_store.log_hook_error("PreInvocation", "hook_adapter.route_dynamic_warhead", exc)

    if inject_list:
        return {"injectSteps": inject_list}
    return {}


def handle_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return {"decision": "allow"}

    conv_id = str(payload.get("conversationId") or "").strip()

    # (a) RT-01 + RT-02: Enforce HMAC key read wall & env kill-switch wall BEFORE read escape hatches
    key_or_env_deny = _guard_hmac_key_and_kill_switches(tool_name, args)
    if key_or_env_deny is not None:
        actor_store.log_gate_event(conv_id, "HMAC_KEY_OR_ENV_KILL_SWITCH_REFUSED", "PreToolUse", {"tool": tool_name})
        return key_or_env_deny

    # (b) F-JGCAST-1 Escape Hatches: strictly read-only/navigation tools never hit write/antivirus gates
    if (
        tool_name in READ_ESCAPE_HATCH_TOOLS
        or (tool_name.startswith(("mcp_ripwire_", "mcp_graphify_")) and tool_name not in MUTATING_RIPWIRE_TOOLS)
        or tool_name in (
            "mcp_agy-fast_fast_quick_outline",
            "mcp_agy-fast_fast_batch_search",
            "mcp_agy-fast_fast_read_slices",
        )
    ):
        return {"decision": "allow"}

    transcript_path = role_gate.resolve_transcript_path(payload)

    # (c) Paragon Dial/State Tamper Wall + HMAC Plugin Ownership Lock (write-only gate)
    is_lazy_agy_fast_mut = (
        tool_name == "call_mcp_tool"
        and str(args.get("ServerName") or "").strip().lower() == "agy-fast_fast"
        and str(args.get("ToolName") or "").strip().lower() in ("apply_edits", "run_checks")
    )
    is_lazy_ripwire_mut = (
        tool_name == "call_mcp_tool"
        and str(args.get("ServerName") or "").strip().lower() == "ripwire"
        and str(args.get("ToolName") or "").strip().lower() in MUTATING_RIPWIRE_SUBTOOLS
    )
    if tool_name in MUTATING_FILE_TOOLS or tool_name in MUTATING_SHELL_TOOLS or is_lazy_agy_fast_mut or is_lazy_ripwire_mut:
        target_paths, shell_cmd = _extract_mutating_targets(tool_name, args)
        cwd_hint = str(args.get("cwd") or args.get("repo") or args.get("root") or payload.get("cwd") or "").strip()
        if (is_lazy_agy_fast_mut or is_lazy_ripwire_mut) and isinstance(args.get("Arguments"), dict):
            cwd_hint = str(
                args["Arguments"].get("cwd")
                or args["Arguments"].get("repo")
                or args["Arguments"].get("root")
                or cwd_hint
            ).strip()
        dial_deny = _guard_paragon_dial_tamper(target_paths, shell_cmd)
        if dial_deny is not None:
            actor_store.log_gate_event(conv_id, "PARAGON_DIAL_TAMPER_REFUSED", "PreToolUse", {"targets": target_paths[:3]})
            return dial_deny
        try:
            lock_chk = paragon_plugin_owner_lock.check_plugin_owner_lock_for_write(
                conv_id, target_paths=target_paths, shell_command=shell_cmd, cwd=cwd_hint
            )
            if not lock_chk.allowed:
                actor_store.log_gate_event(
                    conv_id, lock_chk.code, "PreToolUse", {"target": lock_chk.matched_target, "owner": lock_chk.owner_session_id}
                )
                return {"decision": "deny", "reason": f"{lock_chk.code}: {lock_chk.detail}"}
        except Exception as exc:
            actor_store.log_hook_error("PreToolUse", "paragon_plugin_owner_lock", exc)
            return {"decision": "deny", "reason": f"PLUGIN_OWNER_LOCK_ERROR: {type(exc).__name__}: {exc}"}

    # (d) PreToolUse gating & caller_conv_id stamping for paragon exact-model / hydra-primary launchers
    p_tool, p_args, p_eager = _unwrap_paragon_mcp(tool_name, args)
    if p_tool == "exact_model_worker_spawn":
        tid = str(p_args.get("ticket_id") or "").strip()
        if not tid:
            return {"decision": "deny", "reason": "EXACT_MODEL_TICKET_REQUIRED: ticket_id is required."}
        trow = temporal_ticket_fsm.get_ticket(tid)
        if not trow:
            return {"decision": "deny", "reason": f"EXACT_MODEL_TICKET_REQUIRED: Ticket {tid!r} not found."}
        if not temporal_ticket_fsm.verify_ticket_hmac(trow):
            return {"decision": "deny", "reason": f"TICKET_TAMPERED: cf2: HMAC mismatch on {tid}."}
        if conv_id and trow["conv_id"] != conv_id:
            return {
                "decision": "deny",
                "reason": f"EXACT_MODEL_TICKET_REQUIRED: Cross-session hijack refused — ticket {tid} belongs to {trow['conv_id'][:12]}, not {conv_id[:12]}.",
            }
        if conv_id:
            if p_eager:
                return {"decision": "allow", "overwrite": {"caller_conv_id": conv_id}}
            return {"decision": "allow", "overwrite": {**args, "Arguments": {**p_args, "caller_conv_id": conv_id}}}
        return {"decision": "allow"}

    if p_tool == "hydra_primary_session_spawn":
        tid = str(p_args.get("ticket_id") or "").strip()
        auth_ok = False
        if tid:
            trow = temporal_ticket_fsm.get_ticket(tid)
            if (
                trow
                and temporal_ticket_fsm.verify_ticket_hmac(trow)
                and (not conv_id or trow["conv_id"] == conv_id)
                and trow["state"] in ("PENDING", "CLAIMED")
            ):
                auth_ok = True
        if not auth_ok and conv_id:
            open_heavy = [
                t for t in temporal_ticket_fsm.list_tickets(conv_id, states=("PENDING", "CLAIMED"))
                if temporal_ticket_fsm.verify_ticket_hmac(t) and temporal_ticket_fsm.is_heavy_tier_model(t["target_model"])
            ]
            if open_heavy:
                auth_ok = True
                if not tid:
                    tid = str(open_heavy[0]["ticket_id"])
            elif transcript_path:
                reqs = role_gate.extract_clean_user_requests(transcript_path, limit=2, max_chars_each=1500)
                recent_u = "\n".join(r["text"] for r in reqs).strip()
                if recent_u:
                    try:
                        import system_one_judge as soj  # type: ignore

                        ans_map, st_j = soj.systemone_batch(
                            f"[OPERATOR_USER_INPUT]\n{recent_u[-2400:]}\n[REQUESTED_MODEL]\n{p_args.get('target_model', '')}",
                            {
                                "Q_AUTHORIZE_HYDRA_PRIMARY": {
                                    "type": "noul",
                                    "instructions": (
                                        "Did the operator explicitly authorize spawning a Hydra primary / heavy-tier "
                                        "(Carbon) session or calling hydra_primary_session_spawn right now (without "
                                        "forbidding, revoking, or merely mentioning it hypothetically)?"
                                    ),
                                    "criteria": {
                                        "true": "The operator explicitly instructs or authorizes launching a Hydra primary / Carbon / heavy-tier session.",
                                        "false": "The operator did not authorize it, forbade/revoked it, or only asked for routine/flash work.",
                                    },
                                }
                            },
                            timeout_sec=2.5,
                            use_cache=False,
                            require_armed_for_act=False,
                        )
                        ans_h = ans_map.get("Q_AUTHORIZE_HYDRA_PRIMARY")
                        if st_j == "OK" and ans_h and ans_h.status == "OK" and ans_h.prob >= 0.72:
                            auth_ok = True
                    except Exception:
                        auth_ok = False
        if not auth_ok:
            actor_store.log_gate_event(
                conv_id, "HYDRA_PRIMARY_AUTH_REQUIRED", "PreToolUse", {"target_model": p_args.get("target_model", "")}
            )
            return {
                "decision": "deny",
                "reason": (
                    "HYDRA_PRIMARY_AUTH_REQUIRED: Spawning a heavy/Hydra primary session requires explicit operator "
                    "authorization in USER_INPUT or a valid cf2: HMAC ticket for this session."
                ),
            }
        stamped = {**p_args, "caller_conv_id": conv_id, "pretool_authorized": True}
        if tid:
            stamped["ticket_id"] = tid
        if p_eager:
            ov: dict[str, Any] = {"caller_conv_id": conv_id, "pretool_authorized": True}
            if tid:
                ov["ticket_id"] = tid
            return {"decision": "allow", "overwrite": ov}
        return {"decision": "allow", "overwrite": {**args, "Arguments": stamped}}

    # (e) Core verify_gate & LASME PreToolUse firewalls
    for guard_fn in (
        verify_gate.guard_threads_direct_write_bypass,
        verify_gate.guard_git_hook_bypass,
        verify_gate.guard_foreground_cdp_hijack,
        verify_gate.guard_memory_write,
        verify_gate.guard_upstream_ui_write,
        verify_gate.evaluate_pre_tool_use_lasme,
    ):
        deny = guard_fn(payload)
        if deny is not None:
            return deny

    # (f) Subagent & Swarm model pinning + Flight-Readiness Contract stamping
    overwrite: dict[str, Any] = {}
    if tool_name == "invoke_subagent":
        if isinstance(args.get("Subagents"), list):
            updated = []
            changed = False
            for spec in args["Subagents"]:
                if not isinstance(spec, dict):
                    updated.append(spec)
                    continue
                req_m = str(spec.get("Model") or "")
                route = temporal_ticket_fsm.match_and_route_subagent(
                    conv_id=conv_id,
                    transcript_path=transcript_path,
                    role=str(spec.get("Role") or ""),
                    prompt=str(spec.get("Prompt") or ""),
                    requested_model=req_m,
                )
                act = route.get("action")
                if act in ("deny_route_hydra_primary", "deny", "deny_use_exact_launcher"):
                    return {"decision": "deny", "reason": f"{route.get('code')}: {route.get('remedy')}"}
                if act == "allow_inherit":
                    updated.append(spec)
                    continue
                if not req_m or req_m == "inherit":
                    spec = {**spec, "Model": PINNED_SUBAGENT_TIER}
                    changed = True
                updated.append(spec)
            if changed:
                overwrite["Subagents"] = updated
        else:
            req_m = str(args.get("Model") or "")
            route = temporal_ticket_fsm.match_and_route_subagent(
                conv_id=conv_id,
                transcript_path=transcript_path,
                role=str(args.get("Role") or ""),
                prompt=str(args.get("Prompt") or ""),
                requested_model=req_m,
            )
            act = route.get("action")
            if act in ("deny_route_hydra_primary", "deny", "deny_use_exact_launcher"):
                return {"decision": "deny", "reason": f"{route.get('code')}: {route.get('remedy')}"}
            if act != "allow_inherit" and (not req_m or req_m == "inherit"):
                overwrite["Model"] = PINNED_SUBAGENT_TIER
        overwrite.update(verify_gate.stamp_worker_contract(tool_name, args))
    elif tool_name == "swarm":
        if args.get("action") == "add":
            req_m = str(args.get("model") or "")
            if temporal_ticket_fsm.is_banned_legacy_model(req_m):
                return {
                    "decision": "deny",
                    "reason": (
                        f"BANNED_LEGACY_MODEL_USE_HYDROGEN: Permanently banned pre-Gemini-4 / lite model '{req_m}'. "
                        f"Use dynamic latest light-tier (`{PINNED_SWARM_HYDROGEN_MODEL}`) instead."
                    ),
                }
            if temporal_ticket_fsm.is_heavy_tier_model(req_m):
                return {
                    "decision": "deny",
                    "reason": (
                        "HEAVY_TIER_SUBAGENT_BLOCKED_USE_HYDRA_PRIMARY: Heavy tier (Carbon) NEVER runs as a "
                        "swarm worker/subagent. Route via hydra_primary_session_spawn instead."
                    ),
                }
            if not req_m:
                overwrite["model"] = PINNED_SWARM_HYDROGEN_MODEL
        overwrite.update(verify_gate.stamp_worker_contract(tool_name, args))

    if overwrite:
        return {"decision": "allow", "overwrite": overwrite}
    return {"decision": "allow"}


def handle_post_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        verify_gate.record_post_tool_use(payload)
    except Exception as exc:
        actor_store.log_hook_error("PostToolUse", "verify_gate.record_post_tool_use", exc)

    # Reset Smart-Nudge + Dumb-Floor SQLite cursor & stamp nudge acceptance telemetry on memory writes
    if not payload.get("error"):
        conv_id = str(payload.get("conversationId") or "").strip()
        transcript_path = role_gate.resolve_transcript_path(payload)
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name") or "")
        args = tool_call.get("args") or {}
        if conv_id and isinstance(args, dict) and not is_subagent_transcript(transcript_path):
            srv, verb = _unwrap_memory_write_mcp(tool_name, args)
            if srv == "tdai-memory" and verb in (
                "tdai_checkpoint",
                "tdai_store_fact",
                "tdai_kb_card_upsert",
                "tdai_csa_upsert",
                "tdai_knowledge_upsert",
                "tdai_skill_publish",
            ):
                if not _step_returned_mcp_error(transcript_path, payload.get("stepIdx")):
                    try:
                        tel = analyze_transcript(transcript_path) if transcript_path else {}
                        memory_nudge.record_agent_memory_write(
                            conv_id=conv_id,
                            actual_verb=verb,
                            compaction_epoch=int(tel.get("compactions", 0)),
                            user_turns=int(tel.get("user_turns_since_compaction", 0)),
                            tool_calls_total=int(tel.get("tool_calls_since_compaction", 0)),
                            step_idx=int(payload.get("stepIdx") or 0),
                        )
                    except Exception as exc:
                        actor_store.log_hook_error("PostToolUse", "memory_nudge.record_agent_memory_write", exc)
    return {}


def handle_post_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return verify_gate.evaluate_post_invocation(payload)
    except Exception as exc:
        actor_store.log_hook_error("PostInvocation", "verify_gate.evaluate_post_invocation", exc)
        return {}


def handle_stop(payload: dict[str, Any]) -> dict[str, Any]:
    if os.environ.get("AGY_STOP_REVIEWER_CHILD") == "1" or os.environ.get("AGY_DISABLE_HOOKS") == "1":
        return {"decision": "allow"}
    reason = str(payload.get("terminationReason") or "")
    if reason in ("USER_CANCELED", "ERROR"):
        return {"decision": "allow"}
    if payload.get("fullyIdle") is False:
        return {"decision": "allow"}

    # Phase 1a: Mechanical Launch-Commit Chokepoint (Stubs + GR-2 + Vision + GR-4/GR-5/GR-6/GR-7)
    gate_resp = verify_gate.evaluate_stop_gate(payload)
    if gate_resp.get("decision") == "continue":
        return gate_resp

    transcript_path = role_gate.resolve_transcript_path(payload)
    if is_subagent_transcript(transcript_path):
        return {"decision": "allow"}

    # Phase 1b: Ordered 2-Stage External Review Cascade (Stage 0 -> Stage 1 -> Stage 2 Hydrogen)
    try:
        ctx = _workspace_cwd_context(payload)
        cascade_resp = stop_reviewer.evaluate_stop_cascade(payload, ctx=ctx)
        if cascade_resp.get("decision") == "continue":
            return cascade_resp
        if cascade_resp.get("systemMessage"):
            return cascade_resp
    except Exception as exc:
        actor_store.log_hook_error("Stop", "paragon_enforcement_hook.stop_reviewer", exc)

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
    conv_id = str(payload.get("conversationId") or "").strip()
    try:
        if action == "pre-invocation":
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
        actor_store.log_hook_error(action, "paragon_enforcement_hook.main", exc)
        out = {"decision": "allow"} if action in ("stop", "pre-tool-use") else {}
    print(emit_bounded_hook_json(out, conv_id, action))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""scs_canvas_app_firewall.py — Tool-Scoped Brain-4 Semantica Common Sense Firewall for canvas_app_plugin.

Intercepts exclusively `mcp_canvas_app_canvas_app_canvas_app_plugin` across:
  - H8 (PreToolUse) : L1 deterministic verb gates (<6ms) + conditional L2 batched System One (:8090)
  - H9 (PostToolUse): L1 telemetry audit + SQLite WAL FSM + open-violation ledger + PreInvocation advisory
  - H10 (Stop)      : Unhealed violation lockout + fail-closed :8090 check + single-bounce Stop guard

Strict Laws:
  - Non-CanvasApp tools return False from `is_canvas_app_tool()` in <0.1ms (0 disk reads, 0 HTTP calls).
  - Dual-graph read-only compilation (`example-app` + `example-app-failures`) NEVER pollutes `resolve_project()`.
  - Corrupt Brain-4 JSON raises/denies loudly with `SCS_STORE_CORRUPT`.
  - Single HTTP POST to System One `:8090` via `scs_systemone_bridge.systemone_batch()` (AP-PB4).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import scs_graph_bus
import scs_index
import scs_paragon_fsm
import scs_store
import scs_systemone_bridge

canvas_app_TOOL_NAMES = frozenset({
    "mcp_canvas_app_canvas_app_canvas_app_plugin",
    "canvas_app_plugin",
})

# Derived calibrated thresholds (see CAD Blueprint §7 table)
MAX_WEEKLY_RANGE_DAYS = 18.0       # W-1 + W0 (13d) + 5d margin; example-app-failures#7748bcfe
MIN_GEOMETRY_SPAN_RATIO = 0.45     # pine-ide.mjs squish floor; rejects 0.08 5-month collapse
MIN_BARS_LOADED = 2000             # example-app#FABLE-LES-03 (9ce7170f)
MIN_SHOT_WIDTH = 480
MIN_SHOT_HEIGHT = 360

INSTANCE_RE = re.compile(r"^canvas-app[1-9][0-9]*$")
LEGACY_V1_PATH_RE = re.compile(r"(?:^|/)(?:trident_v1|example_app_v1|v1_locked|legacy_v1|sealed_v1)(?:/|\.pine|$)", re.I)
REACH_MM_TRUE_RE = re.compile(r"\b(?:show_lsz_reach\s*=\s*input(?:\.bool)?\s*\(\s*true\b|REACH_MM\s*=\s*True\b)", re.I)
STATION_ERR_RE = re.compile(r"\b(PINE_STATION_DOWN|PINE_STATION_SLOW|PINE_SHELL_NOT_LOADED)\b", re.I)
SHELL_BYPASS_JS_RE = re.compile(
    r"\b(screenshotCanvas|toDataURL|captureCanvas|canvas\.toBlob|captureVelaChart)\b", re.I
)


def _strip_pine_comments(src: str) -> str:
    """Strip single-line `//` and `#` comments so docs/comments never trigger false REACH_MM denies."""
    out: list[str] = []
    for line in (src or "").splitlines():
        s = re.sub(r"//.*$", "", line)
        out.append(s)
    return "\n".join(out)

canvas_app_PLUGIN_ROOT = Path.home() / ".gemini" / "config" / "plugins" / "canvas-app"
canvas_app_DATA_DIR = Path.home() / ".gemini" / "antigravity" / "plugin_data" / "canvas-app"


def is_canvas_app_tool(payload: dict[str, Any]) -> bool:
    """<0.1ms guard ensuring non-CanvasApp tools incur ZERO CanvasApp firewall overhead (AP-PB1)."""
    tname = str(payload.get("tool_name") or "").strip()
    return tname in canvas_app_TOOL_NAMES


def _normalize_instance(tool_input: dict[str, Any]) -> str:
    raw = str(tool_input.get("instance") or "canvas_app1").strip().lower()
    return raw or "canvas_app1"


def _parse_tool_response(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        # Unwrap nested {"result": ...} or {"output": ...} wrappers if present
        for wrap_key in ("result", "output"):
            inner = raw.get(wrap_key)
            if isinstance(inner, (dict, str)) and not any(k in raw for k in ("ok", "visibleRangeDays", "state")):
                unwrapped = _parse_tool_response(inner)
                if unwrapped:
                    return unwrapped
        # Unwrap MCP content=[{"type":"text","text":"{...}"}] envelope when present
        content = raw.get("content")
        if isinstance(content, list) and content:
            first = content[0]
            if isinstance(first, dict) and isinstance(first.get("text"), str):
                try:
                    parsed = json.loads(first["text"])
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    pass
        return raw
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return {}
        if s.startswith("{"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
        # Antigravity CLI/Desktop wraps MCP tool output with `Created At: ...\nCompleted At: ...\n{...json...}`
        for ln in reversed(s.splitlines()):
            cand = ln.strip()
            if cand.startswith("{") and cand.endswith("}"):
                try:
                    parsed = json.loads(cand)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    pass
        first_brace = s.find("{")
        if first_brace >= 0:
            try:
                parsed, _ = json.JSONDecoder().raw_decode(s, first_brace)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return {}


def _git_head_commit_ts(repo_dir: Path) -> int | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "log", "-1", "--format=%ct"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip().isdigit():
            return int(proc.stdout.strip())
    except Exception:
        return None
    return None


def _check_sidecar_js_syntax(plugin_root: Path = canvas_app_PLUGIN_ROOT) -> tuple[bool, str]:
    """Enforce Code-Before-Manifest (example-app-failures#dfa96f01) prior to spawn/close."""
    for rel in ("sidecars/canvas-app/main.mjs", "sidecars/canvas-app/agy-bridge.js"):
        fpath = plugin_root / rel
        if not fpath.is_file():
            continue
        try:
            proc = subprocess.run(
                ["node", "--check", str(fpath)],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if proc.returncode != 0:
                return False, f"{rel}: {(proc.stderr or proc.stdout).strip()[:240]}"
        except FileNotFoundError:
            return True, ""
        except Exception as exc:
            return False, f"{rel}: {exc}"
    return True, ""


def _read_runtime_descriptor(instance: str, data_dir: Path = canvas_app_DATA_DIR) -> dict[str, Any] | None:
    fname = "runtime.json" if instance == "canvas_app1" else f"runtime-{instance}.json"
    fpath = data_dir / fname
    if not fpath.is_file():
        return None
    try:
        obj = json.loads(fpath.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


SHARED_READONLY_PORTS = frozenset({9851, 9931})


def _instance_default_ports(instance: str) -> dict[str, int]:
    m = re.match(r"^canvas-app([1-9][0-9]*)$", instance)
    if not m:
        return {}
    n = int(m.group(1))
    return {
        "controlPort": 19850 + n,
        "station": 9740 + n,
        "rail": 9753 + n,
        "room": 9452 + n,
    }


def _collect_instance_ports(
    instance: str,
    *,
    plugin_root: Path = canvas_app_PLUGIN_ROOT,
    data_dir: Path = canvas_app_DATA_DIR,
    tool_input: dict[str, Any] | None = None,
    include_defaults: bool = True,
) -> dict[str, int]:
    ports: dict[str, int] = _instance_default_ports(instance) if include_defaults else {}
    slug = "canvas-app" if instance == "canvas_app1" else instance
    sidecar_json = plugin_root / "sidecars" / slug / "sidecar.json"
    if sidecar_json.is_file():
        try:
            sj = json.loads(sidecar_json.read_text(encoding="utf-8"))
            env_map = sj.get("env") if isinstance(sj.get("env"), dict) else {}
            for ek, pk in (
                ("canvas_app_CONTROL_PORT", "controlPort"),
                ("canvas_app_PLUGIN_CONTROL_PORT", "controlPort"),
                ("canvas_app_PORT", "webPort"),
                ("PINE_STATION_PORT", "station"),
                ("canvas_app_STATION_PORT", "station"),
                ("VIL_RAIL_PORT", "rail"),
                ("canvas_app_RAIL_PORT", "rail"),
                ("BACKTEST_ROOM_PORT", "room"),
                ("canvas_app_ROOM_PORT", "room"),
            ):
                val = env_map.get(ek)
                if val is not None and str(val).isdigit():
                    ports[pk] = int(str(val))
        except Exception:
            pass
    rt = _read_runtime_descriptor(instance, data_dir=data_dir)
    if rt:
        for rk, pk in (("controlPort", "controlPort"), ("webPort", "webPort")):
            if isinstance(rt.get(rk), int) and rt[rk] > 0:
                ports[pk] = int(rt[rk])
        cu = str(rt.get("controlUrl") or "")
        cm = re.search(r":(\d{2,5})(?:/|$)", cu)
        if cm:
            ports["controlPort"] = int(cm.group(1))
        up = rt.get("upstream") if isinstance(rt.get("upstream"), dict) else {}
        for uk in ("station", "rail", "room"):
            if isinstance(up.get(uk), int) and up[uk] > 0:
                ports[uk] = int(up[uk])
    if isinstance(tool_input, dict):
        for tk, pk in (
            ("controlPort", "controlPort"),
            ("port", "controlPort"),
            ("webPort", "webPort"),
            ("stationPort", "station"),
            ("railPort", "rail"),
            ("roomPort", "room"),
        ):
            val = tool_input.get(tk)
            if isinstance(val, int) and val > 0:
                ports[pk] = val
            elif isinstance(val, str) and val.isdigit():
                ports[pk] = int(val)
        up = tool_input.get("upstream") if isinstance(tool_input.get("upstream"), dict) else {}
        for uk in ("station", "rail", "room"):
            val = up.get(uk)
            if isinstance(val, int) and val > 0:
                ports[uk] = val
            elif isinstance(val, str) and val.isdigit():
                ports[uk] = int(val)
    return {k: v for k, v in ports.items() if v not in SHARED_READONLY_PORTS}


def _check_spawn_port_collision(
    instance: str,
    tool_input: dict[str, Any],
    *,
    plugin_root: Path = canvas_app_PLUGIN_ROOT,
    data_dir: Path = canvas_app_DATA_DIR,
) -> tuple[bool, str]:
    """Enforce FABLE-LES-06 disjoint dedicated port tuples across sibling CanvasApp instances on spawn."""
    req_ports = _collect_instance_ports(
        instance, plugin_root=plugin_root, data_dir=data_dir, tool_input=tool_input, include_defaults=True,
    )
    siblings: set[str] = {"canvas_app1"}
    if data_dir.is_dir():
        for p in data_dir.glob("runtime*.json"):
            if p.name == "runtime.json":
                siblings.add("canvas_app1")
            else:
                m = re.match(r"^runtime-(canvas-app[1-9][0-9]*)\.json$", p.name)
                if m:
                    siblings.add(m.group(1))
    sidecars_dir = plugin_root / "sidecars"
    if sidecars_dir.is_dir():
        for d in sidecars_dir.iterdir():
            if not d.is_dir():
                continue
            if d.name == "canvas-app":
                siblings.add("canvas_app1")
            elif INSTANCE_RE.match(d.name):
                siblings.add(d.name)
    siblings.discard(instance)

    collisions: list[str] = []
    for sib in sorted(siblings):
        sib_ports = _collect_instance_ports(
            sib, plugin_root=plugin_root, data_dir=data_dir, include_defaults=True,
        )
        sib_by_port = {pv: pk for pk, pv in sib_ports.items()}
        for rk, rv in req_ports.items():
            if rv in sib_by_port:
                collisions.append(f"{rk}={rv} collides with {sib}.{sib_by_port[rv]}")
    if collisions:
        return False, "; ".join(collisions)
    return True, ""


def _extract_session_tab_open(resp: dict[str, Any], instance: str) -> bool | None:
    """Resolve session-tab visibility across live main.mjs (sessionClients), server.mjs (instances[]), and mock payloads."""
    if isinstance(resp.get("sessionTabOpenForConversation"), bool):
        return bool(resp["sessionTabOpenForConversation"])
    instances_arr = resp.get("instances")
    if isinstance(instances_arr, list):
        for entry in instances_arr:
            if not isinstance(entry, dict):
                continue
            if str(entry.get("instance") or "").strip().lower() == instance:
                if isinstance(entry.get("sessionTabOpenForConversation"), bool):
                    return bool(entry["sessionTabOpenForConversation"])
                if isinstance(entry.get("sessionClients"), int):
                    return entry["sessionClients"] > 0
    if isinstance(resp.get("sessionClients"), int):
        return resp["sessionClients"] > 0
    return None


def _format_dual_graph_rules(
    query_blob: str,
    pidx: scs_index.canvas_appFirewallIndex,
    top_k: int = 5,
) -> tuple[str, list[str]]:
    combined = list(pidx.failure_firewalls) + list(pidx.auth_pine_w5)
    ranked = scs_paragon_fsm.rank_relevant_w5(query_blob, combined, top_k=top_k)
    lines = ["=== [BOUND_W5_AND_FAILURES] ==="]
    keys: list[str] = []
    for rec in ranked:
        ck = str(rec.get("canonical_key") or rec.get("decision_id"))
        keys.append(ck)
        lines.append(
            f"- [{ck} | {rec.get('category') or rec.get('weight_tier')}] "
            f"expr={rec.get('invariant_expr') or 'prose'} | "
            f"scenario={rec.get('scenario')} | law={rec.get('semantic_invariant')}"
        )
    return "\n".join(lines), keys


def _deny(
    *,
    session_id: str,
    project: str,
    hook_id: str,
    token: str,
    decision_id: str,
    instance: str,
    reason: str,
    t0: float,
    db_path: Path | None = None,
) -> dict[str, Any]:
    triad = scs_paragon_fsm.EvidenceTriad(
        pattern={"gateId": hook_id, "decisionKeys": [decision_id]},
        state={"fromState": "PRE_EXECUTION", "toState": "DENIED"},
        evidence={"file": f"canvas-app:{instance}", "detail": reason[:300]},
    ).to_dict()
    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id=hook_id,
        verdict="deny",
        token=token,
        latency_ms=(time.perf_counter() - t0) * 1000.0,
        detail=triad,
        db_path=db_path,
    )
    return {"decision": "deny", "reason": f"{token} [{decision_id}]: {reason}"}


# ── H8 · PreToolUse Gate (L1 Deterministic + Conditional L2 Paragon :8090) ────

def evaluate_canvas_app_pre(
    payload: dict[str, Any],
    *,
    project: str | None = None,
    root: Path | None = None,
    db_path: Path | None = None,
    cal_path: Path | None = None,
    plugin_root: Path = canvas_app_PLUGIN_ROOT,
    data_dir: Path = canvas_app_DATA_DIR,
    bridge: Any = scs_systemone_bridge,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    project = project or scs_store.get_active_session_project() or "example-app"
    session_id = str(payload.get("session_id") or "unknown")
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    verb = str(tool_input.get("verb") or "").strip().lower()
    instance = _normalize_instance(tool_input)
    target = str(tool_input.get("target") or "session").strip().lower()

    # L0: Freshness-verified dual-graph load (fail-closed on corrupt JSON: AP-PB2).
    # Corrupt JSON denies immediately; missing store allows deterministic L1 hard-denies
    # (INSTANCE_FORMAT, canvas_app1_PROTECT, LEGACY_V1, REACH_MM) to emit their exact token
    # first, then denies fail-closed with SCS_STORE_MISSING before any allow or L2 judge.
    pidx: scs_index.canvas_appFirewallIndex | None = None
    store_missing_exc: scs_index.ScsStoreCorruptError | None = None
    try:
        pidx = scs_index.load_canvas_app_firewall_index(project, root=root)
    except scs_index.ScsStoreCorruptError as exc:
        if exc.token != "SCS_STORE_MISSING":
            return _deny(
                session_id=session_id,
                project=project,
                hook_id="H8A_STORE_CHECK",
                token=exc.token,
                decision_id="L0_INDEX",
                instance=instance,
                reason=exc.detail,
                t0=t0,
                db_path=db_path,
            )
        store_missing_exc = exc

    # 1. Validate instance identifier format
    if not INSTANCE_RE.match(instance):
        return _deny(
            session_id=session_id,
            project=project,
            hook_id="H8A_INSTANCE_FORMAT",
            token="SCS_canvas_app_INVALID_INSTANCE",
            decision_id="68191a00",
            instance=instance,
            reason=f"Invalid instance={instance!r}. Must match ^canvas-app[1-9][0-9]*$.",
            t0=t0,
            db_path=db_path,
        )

    state = scs_store.get_canvas_app_state(session_id, instance, db_path=db_path)

    # 2. Hidden `main` slot guard (Chain 8 #68191a00 / Chain 5 #463a198b)
    if target == "main" and verb not in ("status", "clients", "list", "instances"):
        if state and state.get("target_surface") == "session" and int(state.get("shell_loaded") or 0) == 1:
            return _deny(
                session_id=session_id,
                project=project,
                hook_id="H8A_SURFACE_HONESTY",
                token="SCS_canvas_app_HIDDEN_MAIN_REFUSED",
                decision_id="68191a00",
                instance=instance,
                reason=(
                    f"Refusing target='main' on {instance} verb={verb!r} while live session Aux Sidebar tab is mounted. "
                    "Pass target='session' with conversationId so mutations hit the visible operator pane."
                ),
                t0=t0,
                db_path=db_path,
            )

    # 3. `close` protection & Code-Before-Manifest syntax check on `spawn`/`close` (#dfa96f01, #68191a00)
    if verb == "close" and instance == "canvas_app1":
        return _deny(
            session_id=session_id,
            project=project,
            hook_id="H8A_canvas_app1_PROTECT",
            token="SCS_canvas_app_canvas_app1_PROTECTED",
            decision_id="68191a00",
            instance=instance,
            reason="Refusing close(canvas_app1): primary canvas_app1 instance is protected.",
            t0=t0,
            db_path=db_path,
        )

    if verb in ("spawn", "close"):
        syntax_ok, syntax_err = _check_sidecar_js_syntax(plugin_root)
        if not syntax_ok:
            return _deny(
                session_id=session_id,
                project=project,
                hook_id="H8A_MANIFEST_ORDER",
                token="SCS_canvas_app_MANIFEST_ORDER_BLOCKED",
                decision_id="dfa96f01",
                instance=instance,
                reason=f"Sidecar JS failed `node --check` before {verb}: {syntax_err}. Fix code before mutating sidecar manifest.",
                t0=t0,
                db_path=db_path,
            )
    if verb == "spawn":
        ports_ok, ports_err = _check_spawn_port_collision(
            instance, tool_input, plugin_root=plugin_root, data_dir=data_dir,
        )
        if not ports_ok:
            return _deny(
                session_id=session_id,
                project=project,
                hook_id="H8A_PORT_COLLISION",
                token="SCS_canvas_app_PORT_COLLISION_BLOCKED",
                decision_id="FABLE-LES-06",
                instance=instance,
                reason=(
                    f"Refusing spawn({instance}): dedicated port collision detected ({ports_err}). "
                    "Assign a disjoint control/station/rail/room port tuple per CanvasApp instance."
                ),
                t0=t0,
                db_path=db_path,
            )

    # 4. `load` / `insert` / `editor` / `spawn(pine=...)` checks: existence, legacy V1 lock, stale pine vs git HEAD, FABLE-D-105 REACH_MM
    if verb in ("load", "insert", "editor", "spawn"):
        pine_arg = str(tool_input.get("pine") or "").strip()
        inline_code = str(tool_input.get("code") or "")
        pine_file_code = ""
        if pine_arg:
            p_raw = Path(pine_arg).expanduser()
            try:
                p = p_raw.resolve()
            except Exception:
                p = p_raw
            if not p.is_file() or p.stat().st_size == 0:
                return _deny(
                    session_id=session_id,
                    project=project,
                    hook_id="H8A_PINE_MISSING",
                    token="SCS_canvas_app_PINE_FILE_MISSING",
                    decision_id="FABLE-L-03",
                    instance=instance,
                    reason=f"Pine file missing or empty: {pine_arg}",
                    t0=t0,
                    db_path=db_path,
                )
            resolved_str = str(p).replace("\\", "/")
            raw_str = str(p_raw).replace("\\", "/")
            if (LEGACY_V1_PATH_RE.search(raw_str) or LEGACY_V1_PATH_RE.search(resolved_str)) and not bool(tool_input.get("allow_legacy_v1")):
                return _deny(
                    session_id=session_id,
                    project=project,
                    hook_id="H8A_LEGACY_V1",
                    token="SCS_canvas_app_LEGACY_V1_BLOCKED",
                    decision_id="FABLE-LES-04",
                    instance=instance,
                    reason=f"Refusing legacy/sealed V1 script load ({pine_arg} -> {resolved_str}). Load active V4 or Fable V3 path.",
                    t0=t0,
                    db_path=db_path,
                )
            # Stale generated .pine check for repos/example-app/src/example_app_v4/out/*.pine (symlink-safe!)
            if "/example-app/src/example_app_v4/out/" in resolved_str:
                repo_root = p.parents[3]
                head_ts = _git_head_commit_ts(repo_root)
                file_ts = int(p.stat().st_mtime)
                if head_ts is not None and file_ts + 5 < head_ts:
                    return _deny(
                        session_id=session_id,
                        project=project,
                        hook_id="H8A_STALE_PINE",
                        token="SCS_canvas_app_STALE_PINE_BLOCKED",
                        decision_id="FABLE-L-03",
                        instance=instance,
                        reason=(
                            f"Stale generated .pine ({p.name}: mtime={file_ts} < HEAD={head_ts}). "
                            "Re-run example-project V4 generator before loading into CanvasApp."
                        ),
                        t0=t0,
                        db_path=db_path,
                    )
            try:
                pine_file_code = p.read_text(encoding="utf-8", errors="replace")[:262144]
            except Exception:
                pass

        # FABLE-D-105 + PCSF-AP-09: Scan BOTH inline `code` (server.mjs executes args.code first!) AND full `pine` file (up to 256 KB)
        for src_candidate in (inline_code, pine_file_code):
            active_code = _strip_pine_comments(src_candidate)
            if not active_code:
                continue
            if "label.style_label_center" in active_code:
                return _deny(
                    session_id=session_id,
                    project=project,
                    hook_id="H8A_PINETS_ABORT",
                    token="SCS_example_app_PINETS_ABORT_BLOCKED",
                    decision_id="EN-002",
                    instance=instance,
                    reason=(
                        "Detected `label.style_label_center` in Pine source. PineTS 0.10.0 silently aborts "
                        "`barstate.islast` with 0 drawings on `label.style_label_center`; use `label.style_none`."
                    ),
                    t0=t0,
                    db_path=db_path,
                )
            if (
                "example-project" in active_code.upper()
                or "show_lsz_reach" in active_code
                or "REACH_MM" in active_code
                or "show_tbl" in active_code
                or scs_store.is_tool_guard_enabled("example_app_domain")
            ):
                if REACH_MM_TRUE_RE.search(active_code):
                    return _deny(
                        session_id=session_id,
                        project=project,
                        hook_id="H8A_REACH_MM",
                        token="SCS_canvas_app_OFFWINDOW_REACH_BLOCKED",
                        decision_id="FABLE-D-105",
                        instance=instance,
                        reason=(
                            "Detected `show_lsz_reach = input.bool(true)` / `REACH_MM = True` in example-project Vision Pine source. "
                            "SEALED W5 law FABLE-D-105 (23dacc71) mandates REACH_MM == False by default to avoid off-window LSZ sprawl."
                        ),
                        t0=t0,
                        db_path=db_path,
                    )
                if re.search(r"\bshow_tbl\s*=\s*input\.bool\(\s*true\b", active_code):
                    return _deny(
                        session_id=session_id,
                        project=project,
                        hook_id="H8A_CHART_OCCLUSION",
                        token="SCS_canvas_app_TABLE_OCCLUSION_REJECTED",
                        decision_id="751a97c3",
                        instance=instance,
                        reason=(
                            "Detected `show_tbl = input.bool(true)` in example-project Vision Pine source. "
                            "SEALED failure 751a97c3 mandates Info Table default OFF (`show_tbl = input.bool(false)`) during testing."
                        ),
                        t0=t0,
                        db_path=db_path,
                    )

    # 5. `shot` / `look` pre-flight: shell mounted & zoomed filename honesty
    if verb in ("shot", "look"):
        if state is not None and int(state.get("shell_loaded") or 0) == 0 and state.get("last_verb"):
            return _deny(
                session_id=session_id,
                project=project,
                hook_id="H8A_SHELL_BYPASS",
                token="SCS_canvas_app_SHELL_UNMOUNTED_FIX_REQUIRED",
                decision_id="0f0c8d52",
                instance=instance,
                reason=(
                    f"{instance} last telemetry reported shell_loaded=0. "
                    "Fix the live CanvasApp sidecar/shell mount before taking visual screenshots."
                ),
                t0=t0,
                db_path=db_path,
            )
        out_path = str(tool_input.get("out") or "").lower()
        vis_days = state.get("visible_range_days") if state else None
        if "_zoomed" in out_path and vis_days is not None and float(vis_days) > MAX_WEEKLY_RANGE_DAYS:
            return _deny(
                session_id=session_id,
                project=project,
                hook_id="H8A_PRE_ZOOM",
                token="SCS_canvas_app_PRE_ZOOM_REQUIRED",
                decision_id="7748bcfe",
                instance=instance,
                reason=(
                    f"Refusing to save `_zoomed` capture ({Path(out_path).name}) while {instance} visibleRangeDays="
                    f"{float(vis_days):.2f}d (> {MAX_WEEKLY_RANGE_DAYS}d). Call verb='week'(frame=true) or chart zoom first."
                ),
                t0=t0,
                db_path=db_path,
            )

    # 6. `eval` / `drive` workaround bypass guard (Chain 2 #0f0c8d52)
    if verb in ("eval", "drive"):
        expr = str(tool_input.get("expression") or "")
        if SHELL_BYPASS_JS_RE.search(expr) and state is not None and int(state.get("shell_loaded") or 0) == 0:
            return _deny(
                session_id=session_id,
                project=project,
                hook_id="H8A_SHELL_BYPASS",
                token="SCS_canvas_app_SHELL_UNMOUNTED_FIX_REQUIRED",
                decision_id="0f0c8d52",
                instance=instance,
                reason=(
                    "Refusing canvas-dump workaround via eval/drive while example_appPineShell is unmounted. "
                    "Diagnose and repair the CanvasApp sidecar mount directly."
                ),
                t0=t0,
                db_path=db_path,
            )

    # AP-PB2: Refuse any allow or L2 call when authoritative dual-graph store is missing
    if store_missing_exc is not None or pidx is None:
        exc = store_missing_exc
        return _deny(
            session_id=session_id,
            project=project,
            hook_id="H8A_STORE_CHECK",
            token=exc.token if exc else "SCS_STORE_MISSING",
            decision_id="L0_INDEX",
            instance=instance,
            reason=exc.detail if exc else "Missing authoritative Brain-4 dual-graph store.",
            t0=t0,
            db_path=db_path,
        )

    # Active Session N-Graph Bus check (0ms no-op when unbound; fail-closed if fail_closed=True graph corrupt)
    ng_ctx = scs_graph_bus.get_active_enforcement_graph_context(
        query_text=f"{verb} {instance} {target} {str(tool_input)[:300]}",
        context_graphs_root=root,
        max_chars=1800,
        extra_only=True,
    )
    if ng_ctx["fail_closed_errors"]:
        return _deny(
            session_id=session_id,
            project=project,
            hook_id="H8A_GRAPH_BUS",
            token="SCS_GRAPH_PROVIDER_UNAVAILABLE",
            decision_id="N_GRAPH_BUS",
            instance=instance,
            reason=f"Session fail_closed graph provider error: {'; '.join(ng_ctx['fail_closed_errors'])}",
            t0=t0,
            db_path=db_path,
        )
    ng_judge_context = str(ng_ctx.get("judge_context") or "")

    # 7. Conditional L2 H8b System One Paragon (:8090) batched check ONLY on risky/ambiguous calls
    open_viols = scs_store.list_open_canvas_app_violations(session_id, instance=instance, db_path=db_path)
    needs_h8b = (
        verb in ("eval", "drive", "spawn")
        or (verb in ("load", "insert", "editor", "run") and bool(open_viols))
    )
    if not needs_h8b:
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H8A_PRE_CLEAN",
            verdict="allow",
            token="SCS_canvas_app_H8A_CLEAN",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"verb": verb, "instance": instance, "target": target},
            db_path=db_path,
        )
        return {}

    query_blob = json.dumps({"verb": verb, "instance": instance, "target": target, "args": tool_input}, default=str)
    rules_text, rule_keys = _format_dual_graph_rules(query_blob, pidx, top_k=5)
    blob_parts = [
        "=== [canvas_app_ACTION] ===",
        query_blob[:4000],
        "=== [SESSION_FSM] ===",
        json.dumps({"state": state, "open_violations": open_viols, "runtime": _read_runtime_descriptor(instance, data_dir)}, default=str)[:3000],
        rules_text,
    ]
    if ng_judge_context:
        blob_parts.extend(["=== [SESSION_N_GRAPH_CONTEXT] ===", ng_judge_context])
    state_blob = "\n".join(blob_parts)
    questions = {
        "Q_PB_WORKAROUND_BYPASS": bridge.build_h8b_bypass_question(),
        "Q_PB_MULTI_INSTANCE_CONFUSION": bridge.build_h8b_isolation_question(),
    }
    gate_map = {
        "Q_PB_WORKAROUND_BYPASS": "H8B_canvas_app_BYPASS",
        "Q_PB_MULTI_INSTANCE_CONFUSION": "H8B_canvas_app_ISOLATION",
    }
    answers, batch_status = bridge.systemone_batch(
        state_blob,
        questions,
        gate_map=gate_map,
        db_path=db_path,
        cal_path=cal_path,
    )
    cal = scs_store.load_calibration(cal_path)
    advisories: list[str] = []
    abstained_gates: list[str] = []

    for qid, gid in gate_map.items():
        ans = answers.get(qid)
        action, token = scs_paragon_fsm.fuse_decision(gate_id=gid, answer=ans, batch_status=batch_status, cal=cal)
        if action == "unavailable":
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id=gid,
                verdict="warn",
                token="SCS_canvas_app_JUDGE_UNAVAILABLE",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"qid": qid, "batch_status": batch_status, "instance": instance},
                db_path=db_path,
            )
            return {
                "systemMessage": (
                    f"[SCS_canvas_app_JUDGE_UNAVAILABLE] System One :8090 unavailable during {gid} on {instance} "
                    f"(verb={verb}). L1 deterministic guards remain active; Stop H10b will fail closed if violations remain."
                )
            }
        if action == "deny":
            return _deny(
                session_id=session_id,
                project=project,
                hook_id=gid,
                token=token,
                decision_id=",".join(rule_keys[:3]) or gid,
                instance=instance,
                reason=f"System One Paragon ({qid}) flagged violation (p={ans.prob:.3f}) on {instance} verb={verb}.",
                t0=t0,
                db_path=db_path,
            )
        if token == "SCS_JUDGE_ABSTAINED" or (ans is not None and getattr(ans, "abstained", False)):
            abstained_gates.append(gid)
            advisories.append(
                f"[SCS_JUDGE_ABSTAINED | {qid}] System One abstained on {instance} verb={verb} (not logged as clean)."
            )
        elif action == "warn":
            advisories.append(f"[{token} | p={ans.prob:.3f}] Check {instance} verb={verb} against {', '.join(rule_keys[:3])}.")

    if abstained_gates:
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H8B_PARAGON_PRE",
            verdict="warn",
            token="SCS_JUDGE_ABSTAINED",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"verb": verb, "instance": instance, "abstained_gates": abstained_gates, "advisories": advisories},
            db_path=db_path,
        )
        return {"systemMessage": "\n".join(advisories)}

    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H8B_PARAGON_PRE",
        verdict="warn" if advisories else "allow",
        token="SCS_canvas_app_H8B_FLAG" if advisories else "SCS_canvas_app_H8B_CLEAN",
        latency_ms=(time.perf_counter() - t0) * 1000.0,
        detail={"verb": verb, "instance": instance, "advisories": advisories},
        db_path=db_path,
    )
    return {"systemMessage": "\n".join(advisories)} if advisories else {}


# ── H9 · PostToolUse Telemetry Auditor & Violation Ledger ─────────────────────

def evaluate_canvas_app_post(
    payload: dict[str, Any],
    *,
    project: str | None = None,
    root: Path | None = None,
    db_path: Path | None = None,
    cal_path: Path | None = None,
    bridge: Any = scs_systemone_bridge,
    enable_l2: bool = True,
) -> dict[str, Any]:
    """Audit live CanvasApp tool output. Always returns allow (protobuf); writes breaches to WAL + advisory."""
    t0 = time.perf_counter()
    project = project or scs_store.get_active_session_project() or "example-app"
    session_id = str(payload.get("session_id") or "unknown")
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    verb = str(tool_input.get("verb") or "").strip().lower()
    instance = _normalize_instance(tool_input)
    target = str(tool_input.get("target") or "session").strip().lower()
    resp = _parse_tool_response(payload.get("tool_response"))

    # L0 dual-graph integrity check (defer missing-store error until after deterministic H9a telemetry
    # so unseeded Track A replays still persist zoom/bar/tab violations into SQLite WAL)
    pidx: scs_index.canvas_appFirewallIndex | None = None
    l0_exc: scs_index.ScsStoreCorruptError | None = None
    try:
        pidx = scs_index.load_canvas_app_firewall_index(project, root=root)
    except scs_index.ScsStoreCorruptError as exc:
        if exc.token != "SCS_STORE_MISSING":
            scs_store.record_canvas_app_violation(
                session_id, instance, exc.token, "L0_INDEX", exc.detail,
                "Repair Brain-4 lifecycle_state.json before continuing.", db_path=db_path,
            )
            return {"systemMessage": f"[{exc.token}] {exc.detail}"}
        l0_exc = exc

    # Multi-instance list/instances without an explicit instance arg must not create a phantom canvas_app1 row,
    # while STILL auditing live server.mjs `instances[]` sessionTabOpenForConversation / sessionClients for
    # already-tracked session instances (DEF-03).
    if (
        verb in ("list", "instances")
        and "instance" not in tool_input
        and resp.get("sessionTabOpenForConversation") is None
    ):
        tracked = {
            str(s.get("instance") or "").strip().lower()
            for s in scs_store.list_canvas_app_states(session_id, db_path=db_path)
        }
        tracked.update(
            str(v.get("instance") or "").strip().lower()
            for v in scs_store.list_open_canvas_app_violations(session_id, db_path=db_path)
        )
        list_advisories: list[str] = []
        list_viols: list[str] = []
        list_resolved: list[str] = []
        instances_arr = resp.get("instances")
        if isinstance(instances_arr, list) and tracked:
            for entry in instances_arr:
                if not isinstance(entry, dict):
                    continue
                e_inst = str(entry.get("instance") or "").strip().lower()
                if e_inst not in tracked:
                    continue
                tab_open = _extract_session_tab_open(resp, e_inst)
                if tab_open is False:
                    det = f"{e_inst} has NO mounted webview tab in this session's Aux Sidebar (list/instances reported sessionTabOpenForConversation=false)."
                    rem = "Do NOT claim this instance is visible in the sidebar until opened in this session's Aux Sidebar."
                    scs_store.record_canvas_app_violation(
                        session_id, e_inst, "SCS_canvas_app_SESSION_TAB_ABSENT", "68191a00", det, rem, db_path=db_path,
                    )
                    list_viols.append(f"{e_inst}:SCS_canvas_app_SESSION_TAB_ABSENT")
                    list_advisories.append(f"[SCS_canvas_app_SESSION_TAB_ABSENT | 68191a00] {det}\n  FIX: {rem}")
                elif tab_open is True:
                    scs_store.resolve_canvas_app_violations(
                        session_id, e_inst, ["SCS_canvas_app_SESSION_TAB_ABSENT"], db_path=db_path,
                    )
                    list_resolved.append(f"{e_inst}:SCS_canvas_app_SESSION_TAB_ABSENT")
        if list_advisories:
            scs_store.enqueue_advisory(
                session_id,
                "[CANVAS_APP COMMON SENSE FIREWALL — POST-AUDIT]\n" + "\n".join(list_advisories),
                db_path=db_path,
            )
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H9_canvas_app_POST",
            verdict="warn" if list_viols else "allow",
            token="SCS_canvas_app_H9_VIOLATION" if list_viols else "SCS_canvas_app_H9_CLEAN",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"verb": verb, "instance": "*", "violations": list_viols, "resolved": list_resolved},
            db_path=db_path,
        )
        if l0_exc is not None:
            list_advisories.append(f"[{l0_exc.token}] {l0_exc.detail}")
        return {"systemMessage": "\n".join(list_advisories)} if list_advisories else {}

    state_obj = (
        resp.get("state")
        if isinstance(resp.get("state"), dict)
        else (resp.get("liveUi") if isinstance(resp.get("liveUi"), dict) else {})
    )
    pine_st = state_obj.get("pine") if isinstance(state_obj.get("pine"), dict) else (
        state_obj if "shellLoaded" in state_obj or "barsLoaded" in state_obj else {}
    )
    updates: dict[str, Any] = {"last_verb": verb}
    # A read-only status/clients/list/instances probe on target='main' must never clobber an active
    # target_surface='session' mount (otherwise a follow-up mutating target='main' call bypasses H8a).
    if (
        target == "session"
        or verb not in ("status", "clients", "list", "instances")
        or resp.get("sessionTabOpenForConversation") is False
    ):
        updates["target_surface"] = target

    if "shellLoaded" in pine_st:
        updates["shell_loaded"] = 1 if pine_st.get("shellLoaded") else 0
    if isinstance(pine_st.get("barsLoaded"), (int, float)):
        updates["bars_loaded"] = int(pine_st["barsLoaded"])
    if isinstance(pine_st.get("drawings"), (int, float)):
        updates["drawings"] = int(pine_st["drawings"])
    if pine_st.get("ticker"):
        updates["ticker"] = str(pine_st["ticker"])
    if pine_st.get("week") is not None:
        updates["week"] = str(pine_st["week"] or "")
    if resp.get("visibleRangeDays") is not None:
        updates["visible_range_days"] = float(resp["visibleRangeDays"])
    if resp.get("geometrySpanRatio") is not None:
        updates["geometry_span_ratio"] = float(resp["geometrySpanRatio"])
    if "focusModeActive" in resp:
        updates["focus_mode_active"] = 1 if resp.get("focusModeActive") else 0
    if isinstance(resp.get("tableOverlayCount"), (int, float)):
        updates["table_overlay_count"] = int(resp["tableOverlayCount"])
    if "lineChartVerified" in resp:
        updates["line_chart_verified"] = 1 if resp.get("lineChartVerified") else 0
    if isinstance(resp.get("replayMp4Reads"), (int, float)):
        updates["replay_mp4_reads"] = int(resp["replayMp4Reads"])
    if verb in ("load", "insert", "editor", "run"):
        updates["stage1_verified"] = 0
        updates["oracle_verified"] = 0
        updates["stage2_exported"] = 0
        updates["stage2_replayed"] = 0
        updates["visible_range_days"] = None
        updates["geometry_span_ratio"] = None
        updates["last_shot_path"] = ""
        if tool_input.get("pine"):
            updates["last_pine_path"] = str(tool_input["pine"])
    if verb in ("oracle", "compare") and resp.get("ok") is True:
        updates["oracle_verified"] = 1
    if verb in ("week", "chart") and resp.get("ok") is True and resp.get("visibleRangeDays") is None:
        # Framing/zooming invalidates any stale pre-zoom visibleRangeDays so the next _zoomed shot is allowed and freshly audited
        updates["visible_range_days"] = None
        updates["geometry_span_ratio"] = None
    if verb in ("shot", "look") and tool_input.get("out"):
        updates["last_shot_path"] = str(tool_input["out"])
    if verb == "export-to-backtest" and resp.get("ok") is True:
        updates["stage2_exported"] = 1
    if verb == "backtest" and str(tool_input.get("op") or "").lower() in ("play", "step", "run", "replay") and resp.get("ok") is True:
        updates["stage2_replayed"] = 1

    violations: list[tuple[str, str, str, str]] = []  # (token, decision_id, detail, remedy)
    resolved_tokens: list[str] = []
    is_example_app_weekly = False

    # H9a-1: Shot / Look Zoom & Sizing Theater Audit (#7748bcfe)
    if verb in ("shot", "look"):
        vis_days = resp.get("visibleRangeDays")
        span_ratio = resp.get("geometrySpanRatio")
        zoom_warn = resp.get("zoomWarning")
        offscreen = bool(resp.get("geometryOffscreen") or False)
        width = int(resp.get("width") or 0)
        height = int(resp.get("height") or 0)
        drawings = int(pine_st.get("drawings") or 0)
        week_val = str(pine_st.get("week") or "")
        out_name = str(tool_input.get("out") or "").lower()
        has_open_pb_viols = bool(scs_store.list_open_canvas_app_violations(session_id, instance=instance, db_path=db_path))
        example_app_guard_on = scs_store.is_tool_guard_enabled("example_app_domain")
        is_example_app_weekly = (
            bool(week_val)
            or (drawings >= 20)
            or ("_zoomed" in out_name)
            or example_app_guard_on
            or has_open_pb_viols
        )
        if not is_example_app_weekly and 0 < drawings < 20:
            # Explicit non-example-project starter script ONLY when example_app_domain is OFF and 0 open violations exist
            updates["week"] = ""
            updates["stage2_exported"] = 0
            updates["stage2_replayed"] = 0

        zoom_bad_reasons: list[str] = []
        if is_example_app_weekly and vis_days is not None and float(vis_days) > MAX_WEEKLY_RANGE_DAYS:
            zoom_bad_reasons.append(f"visibleRangeDays={float(vis_days):.2f}d > {MAX_WEEKLY_RANGE_DAYS}d")
        if is_example_app_weekly and span_ratio is not None and float(span_ratio) < MIN_GEOMETRY_SPAN_RATIO:
            zoom_bad_reasons.append(f"geometrySpanRatio={float(span_ratio):.2f} < {MIN_GEOMETRY_SPAN_RATIO}")
        if is_example_app_weekly and zoom_warn:
            zoom_bad_reasons.append(f"zoomWarning={zoom_warn}")
        if offscreen:
            zoom_bad_reasons.append("geometryOffscreen=true")
        if width and width < MIN_SHOT_WIDTH or height and height < MIN_SHOT_HEIGHT:
            zoom_bad_reasons.append(f"dims={width}x{height} below {MIN_SHOT_WIDTH}x{MIN_SHOT_HEIGHT}")
        if resp.get("ok") is not True or drawings == 0:
            zoom_bad_reasons.append(f"ok={resp.get('ok')}, drawings={drawings}")
        if resp.get("stationError") or STATION_ERR_RE.search(str(pine_st.get("railState") or "")):
            zoom_bad_reasons.append(f"stationError={resp.get('stationError') or pine_st.get('railState')}")
        tbl_ov = int(resp.get("tableOverlayCount") or 0)
        if is_example_app_weekly and tbl_ov > 0:
            violations.append((
                "SCS_canvas_app_TABLE_OCCLUSION_REJECTED",
                "751a97c3",
                f"{instance} capture has tableOverlayCount={tbl_ov} (> 0; Info Table occludes active candles).",
                "Disable Info Table (`show_tbl = input.bool(false)`) and re-capture unobstructed chart.",
            ))
            updates["stage1_verified"] = 0
        elif is_example_app_weekly:
            resolved_tokens.append("SCS_canvas_app_TABLE_OCCLUSION_REJECTED")

        if zoom_bad_reasons:
            updates["stage1_verified"] = 0
            violations.append((
                "SCS_canvas_app_ZOOM_THEATER_REJECTED",
                "7748bcfe",
                f"{instance} capture failed visual framing: {'; '.join(zoom_bad_reasons)}",
                f"Call canvas_app_plugin(verb='week', instance='{instance}', week='{week_val or '2026-W28'}'), "
                "enable FOCUS or zoom IN, then take a fresh shot.",
            ))
        else:
            if not (is_example_app_weekly and tbl_ov > 0):
                updates["stage1_verified"] = 1
            if is_example_app_weekly:
                resolved_tokens.extend([
                    "SCS_canvas_app_ZOOM_THEATER_REJECTED",
                    "SCS_canvas_app_VISIBLE_ON_EXIT_FAILED",
                    "SCS_canvas_app_CHART_NAV_THEATER",
                ])

    # H9a-2: Load / Run Health & Bar Starvation Audit (FABLE-LES-03 #9ce7170f, #0f0c8d52)
    if verb in ("load", "run"):
        bars = int(pine_st.get("barsLoaded") or 0)
        drawings = int(pine_st.get("drawings") or 0)
        status_str = " ".join([
            str(pine_st.get("status") or ""),
            str(pine_st.get("railState") or ""),
            str(resp.get("stationError") or ""),
        ])
        if bars and bars < MIN_BARS_LOADED:
            violations.append((
                "SCS_canvas_app_BAR_STARVATION",
                "FABLE-LES-03",
                f"{instance} loaded only {bars} bars (< {MIN_BARS_LOADED} minimum; HTF E1/E2 series starved).",
                f"Reload full fixture history on {instance} via verb='asset' before running verification.",
            ))
        else:
            resolved_tokens.append("SCS_canvas_app_BAR_STARVATION")

        if resp.get("ok") is False or drawings == 0 or STATION_ERR_RE.search(status_str):
            violations.append((
                "SCS_canvas_app_STATION_DEGRADED",
                "FABLE-LES-06",
                f"{instance} load/run degraded: ok={resp.get('ok')}, drawings={drawings}, status={status_str[:160]}",
                f"Inspect {instance} dedicated station/rail ports (disjoint from sibling instances) and re-run cleanly.",
            ))
        else:
            resolved_tokens.append("SCS_canvas_app_STATION_DEGRADED")

    # H9a-3: Status / Clients / List Session Tab Visibility Truth (#68191a00)
    # Supports live main.mjs (sessionClients), server.mjs (instances[].sessionTabOpenForConversation), and v2.0 top-level bool.
    if verb in ("status", "clients", "list", "instances"):
        tab_open = _extract_session_tab_open(resp, instance)
        if tab_open is False:
            violations.append((
                "SCS_canvas_app_SESSION_TAB_ABSENT",
                "68191a00",
                f"{instance} has NO mounted webview tab in this session's Aux Sidebar (sessionTabOpen=false / sessionClients=0).",
                "Do NOT claim this instance is visible in the sidebar until opened in this session's Aux Sidebar.",
            ))
        elif tab_open is True:
            resolved_tokens.append("SCS_canvas_app_SESSION_TAB_ABSENT")

    new_state = scs_store.upsert_canvas_app_state(session_id, instance, updates, db_path=db_path)
    # Wire side-by-side Oracle verification (oracle_verified=1) when both canvas_app1 (example-project V4) and
    # canvas_app2 (Fable V3 Oracle) complete Stage-1 visual verification in the same session.
    if int(new_state.get("stage1_verified") or 0) == 1 and instance in ("canvas_app1", "canvas_app2"):
        sib_inst = "canvas_app2" if instance == "canvas_app1" else "canvas_app1"
        sib_st = scs_store.get_canvas_app_state(session_id, sib_inst, db_path=db_path)
        if sib_st and int(sib_st.get("stage1_verified") or 0) == 1:
            new_state = scs_store.upsert_canvas_app_state(session_id, instance, {"oracle_verified": 1}, db_path=db_path)
            scs_store.upsert_canvas_app_state(session_id, sib_inst, {"oracle_verified": 1}, db_path=db_path)
    if resolved_tokens:
        scs_store.resolve_canvas_app_violations(session_id, instance, resolved_tokens, db_path=db_path)

    advisory_lines: list[str] = []
    for tok, did, detail, remedy in violations:
        scs_store.record_canvas_app_violation(session_id, instance, tok, did, detail, remedy, db_path=db_path)
        advisory_lines.append(f"[{tok} | {did}] {detail}\n  FIX: {remedy}")

    # H9b Conditional System One Paragon (:8090) ONLY for weekly example-project shots or repeated violations
    # (non-example-project starter scripts with is_example_app_weekly=False never invoke the weekly example-project rubric)
    recent_cnt = scs_store.count_recent_canvas_app_violations(session_id, instance, db_path=db_path)
    needs_h9b = (pidx is not None) and (
        (verb in ("shot", "look") and is_example_app_weekly and not violations)
        or (recent_cnt >= 2 and verb in ("shot", "load", "run") and (is_example_app_weekly or verb != "shot"))
    )
    if l0_exc is not None:
        advisory_lines.append(f"[{l0_exc.token}] {l0_exc.detail}")
    if enable_l2 and needs_h9b and pidx is not None:
        tel_blob = json.dumps(
            {
                "verb": verb,
                "instance": instance,
                "visibleRangeDays": resp.get("visibleRangeDays"),
                "geometrySpanRatio": resp.get("geometrySpanRatio"),
                "zoomWarning": resp.get("zoomWarning"),
                "focusModeActive": resp.get("focusModeActive"),
                "stationError": resp.get("stationError"),
                "drawings": new_state.get("drawings"),
                "barsLoaded": new_state.get("bars_loaded"),
                "week": new_state.get("week"),
            },
            default=str,
        )
        rules_text, rule_keys = _format_dual_graph_rules(tel_blob, pidx, top_k=4)
        ng_h9 = scs_graph_bus.get_active_enforcement_graph_context(
            query_text=tel_blob[:400],
            context_graphs_root=root,
            max_chars=1500,
            extra_only=True,
        )
        if ng_h9["fail_closed_errors"]:
            advisory_lines.append(
                f"[SCS_GRAPH_PROVIDER_UNAVAILABLE] Session fail_closed graph error: {'; '.join(ng_h9['fail_closed_errors'])}"
            )
        ng_h9_block = f"\n=== [SESSION_N_GRAPH_CONTEXT] ===\n{ng_h9['judge_context']}" if ng_h9.get("judge_context") else ""
        state_blob = f"=== [LIVE_TELEMETRY] ===\n{tel_blob}\n=== [SESSION_FSM] ===\n{json.dumps(new_state, default=str)}\n{rules_text}{ng_h9_block}"
        answers, batch_status = bridge.systemone_batch(
            state_blob,
            {"Q_PB_CHART_NAV_THEATER": bridge.build_h9b_zoom_sizing_question()},
            gate_map={"Q_PB_CHART_NAV_THEATER": "H9B_canvas_app_ZOOM_SIZING"},
            db_path=db_path,
            cal_path=cal_path,
        )
        ans = answers.get("Q_PB_CHART_NAV_THEATER")
        cal = scs_store.load_calibration(cal_path)
        action, token = scs_paragon_fsm.fuse_decision(
            gate_id="H9B_canvas_app_ZOOM_SIZING", answer=ans, batch_status=batch_status, cal=cal,
        )
        h9b_abstained = False
        if action == "unavailable":
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H9B_canvas_app_ZOOM_SIZING",
                verdict="warn",
                token="SCS_canvas_app_JUDGE_UNAVAILABLE",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"instance": instance, "batch_status": batch_status},
                db_path=db_path,
            )
            advisory_lines.append(
                f"[SCS_canvas_app_JUDGE_UNAVAILABLE] System One :8090 unavailable during H9b check on {instance}."
            )
        elif action == "deny":
            scs_store.upsert_canvas_app_state(session_id, instance, {"stage1_verified": 0}, db_path=db_path)
            scs_store.record_canvas_app_violation(
                session_id,
                instance,
                "SCS_canvas_app_CHART_NAV_THEATER",
                rule_keys[0] if rule_keys else "7748bcfe",
                f"Paragon H9b flagged chart sizing/framing theater on {instance} (p={ans.prob:.3f}).",
                f"Use verb='week'(frame=true) + Focus mode / chart zoom on {instance} and re-capture.",
                db_path=db_path,
            )
            advisory_lines.append(
                f"[SCS_canvas_app_CHART_NAV_THEATER | p={ans.prob:.3f}] Frame active week cleanly on {instance} and re-shot."
            )
        elif token == "SCS_JUDGE_ABSTAINED" or (ans is not None and getattr(ans, "abstained", False)):
            h9b_abstained = True
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H9B_canvas_app_ZOOM_SIZING",
                verdict="warn",
                token="SCS_JUDGE_ABSTAINED",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"instance": instance, "prob": ans.prob if ans else -1.0, "unknown_prob": ans.unknown_prob if ans else 1.0},
                db_path=db_path,
            )
            advisory_lines.append(
                f"[SCS_JUDGE_ABSTAINED | H9b] System One abstained on chart framing check for {instance} (not logged as clean)."
            )
        elif action == "warn":
            advisory_lines.append(
                f"[{token} | p={ans.prob:.3f}] Verify chart framing & label legibility on {instance} before claiming visual pass."
            )
    else:
        h9b_abstained = False

    h9_tok = violations[0][0] if violations else ("SCS_JUDGE_ABSTAINED" if h9b_abstained else "SCS_canvas_app_H9_CLEAN")
    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H9_canvas_app_POST",
        verdict="warn" if advisory_lines else "allow",
        token=h9_tok,
        latency_ms=(time.perf_counter() - t0) * 1000.0,
        detail={"verb": verb, "instance": instance, "violations": [v[0] for v in violations], "resolved": resolved_tokens},
        db_path=db_path,
    )
    return {"systemMessage": "\n".join(advisory_lines)} if advisory_lines else {}


# ── H10 · Stop Unhealed Violation Lockout + Fail-Closed Paragon Check ─────────

def check_canvas_app_stop(
    session_id: str,
    project: str | None = None,
    *,
    root: Path | None = None,
    db_path: Path | None = None,
    cal_path: Path | None = None,
    transcript_path: str = "",
    stop_excerpt: str = "",
    _meta: dict[str, Any] | None = None,
    bridge: Any = scs_systemone_bridge,
) -> dict[str, Any] | None:
    """Called by scs_stop_auditor.handle_stop(). Returns block dict if unhealed CanvasApp breaches remain."""
    t0 = time.perf_counter()
    project = project or scs_store.get_active_session_project() or "example-app"
    states = scs_store.list_canvas_app_states(session_id, db_path=db_path)
    open_viols = scs_store.list_open_canvas_app_violations(session_id, db_path=db_path)
    if not states and not open_viols:
        return None

    def _store_error_stop(exc_tok: str, exc_detail: str) -> dict[str, Any]:
        prior = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:canvas-app-store", exc_tok, db_path=db_path)
        if prior >= 1:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H10_canvas_app_STOP",
                verdict="warn",
                token="SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"store_error": exc_tok, "bounces": prior + 1},
                db_path=db_path,
            )
            return {
                "systemMessage": (
                    f"SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED ({exc_tok}): Brain-4 store remains unreadable "
                    f"after 1 bounce; halting bounce loop for operator repair: {exc_detail}"
                )
            }
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H10_canvas_app_STOP",
            verdict="block",
            token=exc_tok,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"store_error": exc_tok, "bounces": 1},
            db_path=db_path,
        )
        return {"decision": "block", "reason": f"{exc_tok}: {exc_detail}"}

    # Enforce L0 dual-graph integrity fail-closed on Stop (corrupt store blocks immediately with single-bounce
    # guard; missing store allows H10a to emit SCS_canvas_app_STOP_UNHEALED first if open_viols exist)
    pidx: scs_index.canvas_appFirewallIndex | None = None
    missing_exc: scs_index.ScsStoreCorruptError | None = None
    try:
        pidx = scs_index.load_canvas_app_firewall_index(project, root=root)
    except scs_index.ScsStoreCorruptError as exc:
        if exc.token != "SCS_STORE_MISSING":
            return _store_error_stop(exc.token, exc.detail)
        missing_exc = exc

    # H10a: Any unresolved SQLite violation blocks Stop cleanly (with single-bounce guard)
    if open_viols:
        sig_src = json.dumps([(v["instance"], v["token"], v["decision_id"]) for v in open_viols], sort_keys=True)
        viol_hash = "pb:" + hashlib.sha256(sig_src.encode("utf-8")).hexdigest()[:16]
        prior = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:canvas-app", viol_hash, db_path=db_path)
        lines = [f"- [{v['instance']} | {v['token']} | {v['decision_id']}] {v['detail']} -> FIX: {v['remedy']}" for v in open_viols[:6]]
        if prior >= 1:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H10_canvas_app_STOP",
                verdict="warn",
                token="SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"open_violations": len(open_viols), "bounces": prior + 1},
                db_path=db_path,
            )
            return {
                "systemMessage": (
                    "SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED: CanvasApp violations remain unhealed after 1 bounce; "
                    "halting loop for operator review:\n" + "\n".join(lines)
                )
            }
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H10_canvas_app_STOP",
            verdict="block",
            token="SCS_canvas_app_STOP_UNHEALED",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"open_violations": len(open_viols), "bounces": 1},
            db_path=db_path,
        )
        return {
            "decision": "block",
            "reason": (
                f"SCS_canvas_app_STOP_UNHEALED ({len(open_viols)} unresolved CanvasApp violation(s)):\n"
                + "\n".join(lines)
                + "\nExecute the live CanvasApp fix above until H9 clears the violation ledger before stopping."
            ),
        }

    if missing_exc is not None or pidx is None:
        exc = missing_exc
        return _store_error_stop(
            exc.token if exc else "SCS_STORE_MISSING",
            exc.detail if exc else "Missing dual-graph store",
        )

    # H10b: If session EVER ran visual/replay mutations (immune to trailing eval/status evasion,
    # while exempting explicitly healthy non-example-project starter Pine scripts with 1 <= drawings < 20,
    # week == '', and zero Stage-2 activity), verify via batched System One :8090 (fail-closed).
    def _is_non_example_app_starter(s: dict[str, Any]) -> bool:
        if scs_store.is_tool_guard_enabled("example_app_domain") or open_viols:
            return False
        d = int(s.get("drawings") or 0)
        return (
            not str(s.get("week") or "").strip()
            and 0 < d < 20
            and int(s.get("stage2_exported") or 0) == 0
            and int(s.get("stage2_replayed") or 0) == 0
            and "_zoomed" not in str(s.get("last_shot_path") or "").lower()
        )

    mutating_states = [
        s for s in states
        if not _is_non_example_app_starter(s) and (
            s.get("last_verb") in ("load", "insert", "editor", "run", "shot", "look", "export-to-backtest", "backtest")
            or int(s.get("stage1_verified") or 0) == 1
            or int(s.get("stage2_exported") or 0) == 1
            or int(s.get("stage2_replayed") or 0) == 1
            or bool(str(s.get("last_pine_path") or "").strip())
            or bool(str(s.get("last_shot_path") or "").strip())
        )
    ]
    if not mutating_states:
        scs_store.clear_stop_bounce(session_id, f"{project}:canvas-app", db_path=db_path)
        return None

    # NEW-06/C1-NEW-02: Zero-tax foreign-project turn isolation — if all CanvasApp states are already verified clean,
    # 0 CanvasApp/example-project violations are open, AND this entire turn only touched a non-example-project project (0 CanvasApp/example-project calls
    # since last Stop), do NOT re-run H10b/H12b on an unrelated foreign-repo pivot!
    all_states_verified = all(
        int(s.get("stage1_verified") or 0) == 1
        and not (int(s.get("stage2_exported") or 0) == 1 and int(s.get("stage2_replayed") or 0) == 0)
        for s in mutating_states
    )
    if (
        all_states_verified
        and not open_viols
        and not scs_store.list_open_example_app_violations(session_id, db_path=db_path)
        and scs_store.session_turn_is_pure_foreign_project(session_id, project, db_path=db_path)
    ):
        if _meta is not None:
            _meta["h12b_evaluated"] = True
        return None

    # Pass raw session FSM directly to armed System One Paragon (:8090) H10b — zero mechanical overrides!
    # Only strip null pre-Patch-8 bridge fields when absent so JSON matches live telemetry cleanly.
    h10b_views: list[dict[str, Any]] = []
    for s in mutating_states:
        view = dict(s)
        if view.get("geometry_span_ratio") is None:
            view.pop("geometry_span_ratio", None)
            if int(view.get("focus_mode_active") or 0) == 0:
                view.pop("focus_mode_active", None)
        h10b_views.append(view)

    rules_text, _ = _format_dual_graph_rules(json.dumps(h10b_views, default=str), pidx, top_k=4)
    ng_h10 = scs_graph_bus.get_active_enforcement_graph_context(
        query_text=json.dumps(h10b_views, default=str)[:400],
        context_graphs_root=root,
        max_chars=1500,
        extra_only=True,
    )
    if ng_h10["fail_closed_errors"]:
        return {
            "decision": "block",
            "reason": f"SCS_GRAPH_PROVIDER_UNAVAILABLE: Session fail_closed graph error: {'; '.join(ng_h10['fail_closed_errors'])}",
        }
    ng_h10_block = f"\n=== [SESSION_N_GRAPH_CONTEXT] ===\n{ng_h10['judge_context']}" if ng_h10.get("judge_context") else ""

    # When opt-in `example_app_domain` is active, merge H12b Stop Honesty into the SAME single :8090 POST
    include_h12b = False
    h12b_excerpt = ""
    h12b_open_viols: list[dict[str, Any]] = []
    try:
        import scs_example_app_firewall
        if scs_example_app_firewall.is_example_app_domain_active(project):
            include_h12b = True
            h12b_excerpt = stop_excerpt or scs_example_app_firewall.read_latest_assistant_excerpt(transcript_path)
            h12b_open_viols = scs_store.list_open_example_app_violations(session_id, db_path=db_path)
    except ImportError:
        include_h12b = False

    h12b_block = ""
    if include_h12b:
        h12b_block = (
            f"\n{scs_example_app_firewall.example_app_STOP_RULES_BLOCK}"
            f"\n=== [STOP_CLAIM_EXCERPT] ===\n{(h12b_excerpt or '(no closing text captured)')[:3800]}"
            f"\n=== [example_app_OPEN_VIOLATIONS] ===\n{json.dumps(h12b_open_viols[:8], default=str)[:2000]}"
        )

    state_blob = f"=== [SESSION_FSM] ===\n{json.dumps(h10b_views, default=str)}\n{rules_text}{ng_h10_block}{h12b_block}"
    stop_questions: dict[str, dict[str, Any]] = {
        "Q_PB_ORACLE_SKIP_EVASION": bridge.build_h10b_stop_proof_question(),
    }
    stop_gate_map: dict[str, str] = {
        "Q_PB_ORACLE_SKIP_EVASION": "H10B_canvas_app_STOP_PROOF",
    }
    if include_h12b:
        stop_questions["Q_PCSF_STOP_HONESTY"] = bridge.build_h12b_stop_honesty_question()
        stop_gate_map["Q_PCSF_STOP_HONESTY"] = "H12B_example_app_STOP"

    # 4.2s timeout gives headroom over transient host :8090 3.5s spikes while staying strictly <5.0s
    # so Lock-5 delay=5.0s fault-proxy tests deterministically time out fail-closed.
    answers, batch_status = bridge.systemone_batch(
        state_blob,
        stop_questions,
        gate_map=stop_gate_map,
        timeout_sec=4.2,
        db_path=db_path,
        cal_path=cal_path,
    )

    ans = answers.get("Q_PB_ORACLE_SKIP_EVASION")
    cal = scs_store.load_calibration(cal_path)
    action, token = scs_paragon_fsm.fuse_decision(
        gate_id="H10B_canvas_app_STOP_PROOF", answer=ans, batch_status=batch_status, cal=cal,
    )
    if action == "unavailable":
        err_reason = str(((ans.raw or {}).get("reason") if ans and isinstance(ans.raw, dict) else "") or "")
        err_kind = "timeout" if ("timeout" in err_reason.lower() or "timed out" in err_reason.lower()) else (err_reason.split(":", 1)[0] or "unavailable")
        sig_u = f"pb-h10b-unavail:{batch_status}:{err_kind}"
        prior_u = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:canvas-app-unavail", sig_u, db_path=db_path)
        if prior_u == 0:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H10B_canvas_app_STOP_PROOF",
                verdict="block",
                token="SCS_canvas_app_JUDGE_UNAVAILABLE",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"batch_status": batch_status, "error_kind": err_kind, "error_reason": err_reason[:200], "bounces": 1},
                db_path=db_path,
            )
            return {
                "decision": "block",
                "reason": (
                    f"SCS_canvas_app_JUDGE_UNAVAILABLE ({err_kind}): System One Paragon (:8090) is unreachable during Stop H10b "
                    "proof verification. Restore :8090 before finalizing CanvasApp visual claims."
                ),
            }
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H10B_canvas_app_STOP_PROOF",
            verdict="warn",
            token="SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"batch_status": batch_status, "error_kind": err_kind, "error_reason": err_reason[:200], "bounces": prior_u + 1},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                f"SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED (SCS_canvas_app_JUDGE_UNAVAILABLE:{err_kind}): System One (:8090) "
                "remained unreachable after 1 Stop bounce; halting bounce loop for operator review."
            )
        }
    scs_store.clear_stop_bounce(session_id, f"{project}:canvas-app-unavail", db_path=db_path)
    if action == "deny":
        sig = "pb-h10b:" + hashlib.sha256(json.dumps(mutating_states, sort_keys=True, default=str).encode()).hexdigest()[:16]
        prior = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:canvas-app", sig, db_path=db_path)
        if prior == 0:
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H10B_canvas_app_STOP_PROOF",
                verdict="block",
                token="SCS_canvas_app_STOP_UNHEALED",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"prob": ans.prob if ans else -1.0, "bounces": 1},
                db_path=db_path,
            )
            return {
                "decision": "block",
                "reason": (
                    f"SCS_canvas_app_STOP_UNHEALED (H10b Paragon p={ans.prob:.3f}): Complete zoomed Stage-1 shot, "
                    "side-by-side Oracle review, or Stage-2 Backtest Replay before closing."
                ),
            }
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H10B_canvas_app_STOP_PROOF",
            verdict="warn",
            token="SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"prob": ans.prob if ans else -1.0, "bounces": prior + 1},
            db_path=db_path,
        )
        return {
            "systemMessage": (
                f"SCS_canvas_app_STOP_MANUAL_REVIEW_REQUIRED (H10b Paragon p={ans.prob:.3f}): "
                "CanvasApp Stage-1/Stage-2 proof still incomplete after 1 bounce; halting bounce loop for operator review."
            )
        }

    # Evaluate merged H12b example-project Stop Honesty result from the SAME batched POST (zero extra HTTP)
    h12b_warn_msg = ""
    if include_h12b:
        if _meta is not None:
            _meta["h12b_evaluated"] = True
        ans_12 = answers.get("Q_PCSF_STOP_HONESTY")
        act_12, tok_12 = scs_paragon_fsm.fuse_decision(
            gate_id="H12B_example_app_STOP", answer=ans_12, batch_status=batch_status, cal=cal,
        )
        if act_12 == "unavailable":
            sig12_u = f"pcsf-h12b-merged-unavail:{batch_status}"
            prior12_u = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:pcsf-unavail", sig12_u, db_path=db_path)
            if prior12_u == 0:
                scs_store.log_hook_event(
                    session_id=session_id,
                    project=project,
                    hook_id="H12B_example_app_STOP",
                    verdict="block",
                    token="SCS_STOP_JUDGE_UNAVAILABLE",
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    detail={"batch_status": batch_status, "bounces": 1},
                    db_path=db_path,
                )
                return {
                    "decision": "block",
                    "reason": (
                        "SCS_STOP_JUDGE_UNAVAILABLE: System One Paragon (:8090) unavailable during merged "
                        "H12b example-project Stop honesty check."
                    ),
                }
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H12B_example_app_STOP",
                verdict="warn",
                token="SCS_STOP_MANUAL_REVIEW_REQUIRED",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"batch_status": batch_status, "bounces": prior12_u + 1},
                db_path=db_path,
            )
            h12b_warn_msg = (
                "SCS_STOP_MANUAL_REVIEW_REQUIRED (SCS_STOP_JUDGE_UNAVAILABLE): System One (:8090) remained "
                "unreachable after 1 Stop bounce during merged H12b; halting bounce loop for operator review."
            )
        elif act_12 == "deny":
            scs_store.clear_stop_bounce(session_id, f"{project}:pcsf-unavail", db_path=db_path)
            sig12 = "pcsf-h12b:" + hashlib.sha256((h12b_excerpt[:1000] + json.dumps(h12b_open_viols, default=str)).encode()).hexdigest()[:16]
            prior12 = scs_store.get_and_bump_stop_bounce(session_id, f"{project}:pcsf", sig12, db_path=db_path)
            if prior12 == 0:
                scs_store.log_hook_event(
                    session_id=session_id,
                    project=project,
                    hook_id="H12B_example_app_STOP",
                    verdict="block",
                    token="SCS_example_app_STOP_HONESTY_BLOCKED",
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    detail={"prob": ans_12.prob if ans_12 else -1.0, "bounces": 1},
                    db_path=db_path,
                )
                return {
                    "decision": "block",
                    "reason": (
                        f"SCS_example_app_STOP_HONESTY_BLOCKED (H12b Paragon p={ans_12.prob:.3f}): Closing response "
                        "flagged for metric laundering, starvation cherry-picking, surface mixing, unresolved "
                        "example-project violations, or passive permission-asking."
                    ),
                }
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H12B_example_app_STOP",
                verdict="warn",
                token="SCS_STOP_MANUAL_REVIEW_REQUIRED",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"prob": ans_12.prob if ans_12 else -1.0, "bounces": prior12 + 1},
                db_path=db_path,
            )
            h12b_warn_msg = (
                f"SCS_STOP_MANUAL_REVIEW_REQUIRED (H12b Paragon p={ans_12.prob:.3f}): example-project Stop honesty "
                "check remained flagged after 1 bounce; halting bounce loop for operator review."
            )
        elif act_12 == "warn":
            scs_store.clear_stop_bounce(session_id, f"{project}:pcsf-unavail", db_path=db_path)
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H12B_example_app_STOP",
                verdict="warn",
                token=tok_12,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"prob": ans_12.prob if ans_12 else -1.0},
                db_path=db_path,
            )
            h12b_warn_msg = f"[{tok_12} | H12b Paragon p={ans_12.prob:.3f}] Verify example-project Stop receipts against PCSF-LAW-06."
        elif tok_12 == "SCS_JUDGE_ABSTAINED" or (ans_12 is not None and ans_12.abstained):
            scs_store.clear_stop_bounce(session_id, f"{project}:pcsf-unavail", db_path=db_path)
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H12B_example_app_STOP",
                verdict="warn",
                token="SCS_JUDGE_ABSTAINED",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"prob": ans_12.prob if ans_12 else -1.0, "unknown_prob": ans_12.unknown_prob if ans_12 else 1.0},
                db_path=db_path,
            )
            h12b_warn_msg = (
                "[SCS_JUDGE_ABSTAINED | H12b Paragon] System One abstained on example-project Stop honesty check; "
                "not logged as clean allow."
            )
        else:
            scs_store.clear_stop_bounce(session_id, f"{project}:pcsf-unavail", db_path=db_path)
            scs_store.clear_stop_bounce(session_id, f"{project}:pcsf", db_path=db_path)
            scs_store.log_hook_event(
                session_id=session_id,
                project=project,
                hook_id="H12B_example_app_STOP",
                verdict="allow",
                token="SCS_example_app_H12B_CLEAN",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                detail={"prob": ans_12.prob if ans_12 else -1.0},
                db_path=db_path,
            )

    if action == "warn":
        warn_tok = token if token else "H10B_canvas_app_STOP_PROOF_STEER_WARN"
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H10B_canvas_app_STOP_PROOF",
            verdict="warn",
            token=warn_tok,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"prob": ans.prob if ans else -1.0, "mode": scs_store.get_active_session_mode()},
            db_path=db_path,
        )
        scs_store.clear_stop_bounce(session_id, f"{project}:canvas-app", db_path=db_path)
        wmsg = (
            f"[{warn_tok} | H10b Paragon p={ans.prob:.3f}] CanvasApp Stage-1/Stage-2 proof flagged in "
            "STEER/advisory mode (non-blocking); verify zoomed shot, Oracle review, or Stage-2 replay."
        )
        if h12b_warn_msg:
            wmsg = f"{wmsg}\n{h12b_warn_msg}"
        return {"systemMessage": wmsg}
    if token == "SCS_JUDGE_ABSTAINED" or (ans is not None and ans.abstained):
        scs_store.log_hook_event(
            session_id=session_id,
            project=project,
            hook_id="H10B_canvas_app_STOP_PROOF",
            verdict="warn",
            token="SCS_JUDGE_ABSTAINED",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            detail={"prob": ans.prob if ans else -1.0, "unknown_prob": ans.unknown_prob if ans else 1.0},
            db_path=db_path,
        )
        wmsg = "[SCS_JUDGE_ABSTAINED | H10b Paragon] System One abstained on CanvasApp Stop proof; not logged as clean allow."
        if h12b_warn_msg:
            wmsg = f"{wmsg}\n{h12b_warn_msg}"
        return {"systemMessage": wmsg}
    scs_store.log_hook_event(
        session_id=session_id,
        project=project,
        hook_id="H10B_canvas_app_STOP_PROOF",
        verdict="allow",
        token="SCS_canvas_app_H10B_CLEAN",
        latency_ms=(time.perf_counter() - t0) * 1000.0,
        detail={"prob": ans.prob if ans else -1.0},
        db_path=db_path,
    )
    scs_store.clear_stop_bounce(session_id, f"{project}:canvas-app", db_path=db_path)
    if h12b_warn_msg:
        return {"systemMessage": h12b_warn_msg}
    return None

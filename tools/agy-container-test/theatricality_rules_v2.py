#!/usr/bin/env python3
"""theatricality_rules_v2.py — Extended Deterministic Mechanical Rejectors (TR-09 .. TR-16).

Derived directly from 130+ SEALED failure postmortems across Semantica (`scs-chart_viewer-firewall`),
EpochSeal (`epoch-seal`), Container Testing (`container-testing`), Jarvis Factory (`jarvis-factory`),
and DomainApp Vision (`sample-app`).

Rejectors implemented here (imported directly by `theatricality_gate.py`):
  TR-09 : LIGHT_SWITCH_AND_HEALTH_PING_THEATER  (Semantica TH-07, EpochSeal TH-08, DomainApp TH-04)
  TR-10 : ARMED_GATE_OVERRIDE_AND_FORGED_GREEN  (Semantica TH-02/V-04, Jarvis Factory TH-09/TH-12/F3)
  TR-11 : SELF_DEFEATING_CONTRACT_AND_LANDMINES (EpochSeal TH-17/ES-FAIL-05, Semantica F-05/V-08/Bug#7, CT-07)
  TR-12 : TEST_AND_MANIFEST_THEATER             (Semantica TH-03/TH-08, EpochSeal TH-15/TH-16)
  TR-13 : HEADLESS_OR_DAEMON_SUBSTITUTION       (Jarvis Factory TH-06/TH-07/TH-08, EpochSeal TH-13)
  TR-14 : POST_UNLOCK_RELEASE_GATE_DRIFT        (Semantica TH-04/TH-06/F-07/V-01/V-10)
  TR-15 : SPEC_LAUNDERING_AND_CONSUMER_SLOP     (DomainApp ab4f11b3/d42978aa, EpochSeal TH-10/TH-11/V-06)
  TR-16 : HOOK_SIDE_DOOR_AND_SECURITY_PARITY    (EpochSeal TH-02/ES-FAIL-04/a3c0f48d, Semantica V-04, STTGF-08)
"""
from __future__ import annotations

import ast
import json
import re
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any

CODE_EXTS = {".py", ".ts", ".tsx", ".js", ".mjs", ".cjs"}
SHELL_AND_CODE_EXTS = CODE_EXTS | {".sh"}
TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|spec|specs|fixtures?)/|(?:^|/)(?:test_[^/]+|[^/]+_(?:test|spec)|[^/]+\.(?:test|spec))\.[a-z]+$",
    re.I,
)

# TR-09 regexes
_URL_RE = re.compile(r"""https?://[^\s'"`)]+""", re.I)
_HEALTH_URL_RE = re.compile(r"""/(?:healthz?|ping|readyz?|status|alive)(?:[/?#]|$)""", re.I)
_REAL_INFER_RE = re.compile(
    r"""(?:/v1/systemone|/v1/chat|/v1/responses|generateContent|agy\s+--print|omp\s+--print|agy\s+acp|session/prompt|openai\.|genai\.)""",
    re.I,
)
_PASSIVE_FILE_HINT_RE = re.compile(r"""(?:boot|session_start|health|status|probe|cli|ctl|banner|inspect)""", re.I)
_ENFORCE_FILE_HINT_RE = re.compile(r"""(?:guard|firewall|auditor|enforce|gate|reviewer|validator|pre_tool|post_tool|stop_hook|hook\.py)""", re.I)
_LIGHT_SWITCH_DEF_RE = re.compile(
    r"""(?:def\s+(judge_context|build_judge_context|get_graph_context|enforce_graph_context)\s*\(|export\s+(?:async\s+)?function\s+(judgeContext|buildJudgeContext|getGraphContext)\s*\()"""
)
_LIGHT_SWITCH_ENV_SET_RE = re.compile(r"""(?:os\.environ|env)\s*\[\s*['"](AGY_[A-Z0-9_]+(?:WORKSPACE_ROOT|GRAPH_BUS|ACTIVE_PROJECT))['"]\s*\]\s*=""")

# TR-10 regexes
_FORGED_GREEN_PATTERNS = [
    (
        "FORGED_SOURCE_GREEN",
        re.compile(r"""(?:if\s*\(\s*![a-zA-Z0-9_]*(?:fence|gate|audit|verify)[a-zA-Z0-9_]*\s*\)|else\s*\{)[^\n]{0,120}\{\s*['"]?green['"]?\s*:\s*true""", re.I),
    ),
    (
        "SYNTHETIC_OUTCOME_COMPLETE_FALLBACK",
        re.compile(r"""(?:\|\||except\b|catch\b|else:)[^\n]{0,160}['"]outcome['"]\s*:\s*['"]complete['"]""", re.I),
    ),
    (
        "STAGE1_OVERRIDE_SKIP_ARMED_JUDGE",
        re.compile(r"""if\s+[^\n]*\bstage1_verified\b[^\n]*:\s*(?:\n[ \t]+)?return\s+[^\n]*(?:allow|clean|ok|skip)""", re.I),
    ),
    (
        "DELETED_REGISTRY_FAIL_OPEN",
        re.compile(r"""if\s+not\s+[^\n]*(?:registry|owner_lock|tamper)[a-zA-Z0-9_.]*\.exists\(\)\s*:\s*(?:\n[ \t]+)?return\s+[^\n]*(?:allow|True|\{\})""", re.I),
    ),
]
_ARMED_BYPASS_CODE_RE = re.compile(r"""\bDISABLED_OPT_IN\s*=\s*True\b|\bwarn_only\s*=\s*True\b""")

# TR-11 regexes
_JS_REGEX_Z_RE = re.compile(r"""(?:/[^/\n]*\\Z[^/\n]*/[gimsuy]*|new\s+RegExp\([^)\n]*\\\\Z[^)\n]*\))""")
_JS_LOG_EXIT_RE = re.compile(r"""console\.log\([^\n;]+\)\s*;?\s*(?:\n[ \t]*)?process\.exit\s*\(""")
_PY_PID_ONLY_TMP_RE = re.compile(r"""\.tmp\.\{os\.getpid\(\)\}(?!\.\{)""")
_SQL_SELECT_RE = re.compile(r"""SELECT\s+([a-zA-Z0-9_*,.\s]{1,200}?)\s+FROM\s+([a-zA-Z_][a-zA-Z0-9_]*)\b""", re.I)
_SQL_CREATE_HEAD_RE = re.compile(r"""CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\(""", re.I)
_OFFLOAD_TRIGGER_CONST_RE = re.compile(r"""\b([A-Z0-9_]*(?:OFFLOAD|TRIGGER)[A-Z0-9_]*(?:CHARS|BYTES|THRESHOLD|MIN))\s*=\s*(\d+)""")
_ENDPOINT_CAP_CONST_RE = re.compile(r"""\b([A-Z0-9_]*(?:CONVERSATION_ADD|PAYLOAD|MESSAGE|POST)[A-Z0-9_]*(?:MAX|CAP|LIMIT)[A-Z0-9_]*)\s*=\s*(\d+)""")

# TR-12 known valid manifest/replay expect_* keys
_VALID_EXPECT_KEYS = {
    "expect_decision",
    "expect_reason_contains",
    "expect_reason_regex",
    "expect_reason_not_contains",
    "expect_exit",
    "expect_status",
    "expect_stdout_contains",
    "expect_stdout_not_contains",
    "expect_stderr_contains",
    "expect_int_eq",
    "expect_int_gte",
    "expect_int_lte",
    "expect_json_key",
    "expect_nonempty",
    "expect_allow",
    "expect_deny",
    "expect_code",
}
_PLACEHOLDER_CMD_RE = re.compile(r"""(?:echo\s+['"]?TODO\b|UNCONFIGURED_HOTSEAT_PROBE|^\s*(?:true|:)\s*$)""", re.I)

# TR-13 regexes
_HEADED_MANDATE_RE = re.compile(r"""\b(?:headed[- ]only|no\s+headless|never\s+headless|headed\s+runtime|desktop\s+app)\b""", re.I)
_HEADLESS_FLAG_RE = re.compile(r"""(?:\bomp\s+(?:[^\n]*\s)?--print\b|\bopencode\s+run\b|script\s+-qefc[^\n]*--print)""", re.I)
_DAEMON_AS_GUI_RE = re.compile(r"""(?:pgrep\s+-f\s+['"]/opt/Orca/orca-ide['"]|daemon-v\*\.sock|daemon-entry\.js)""")
_WRAPPER_TARGET_RE = re.compile(
    r"""(?:/[A-Za-z0-9_./~$-]+/bin/[A-Za-z0-9_.-]+|/[A-Za-z0-9_./~$-]+\.(?:sh|py|ts|js|mjs)|(?:\./|\.\./|[A-Za-z0-9_.-]+/)[A-Za-z0-9_./-]+\.(?:sh|py|ts|js|mjs))"""
)
_AGY_AGENT_RUNNER_FILE_RE = re.compile(
    r"""(?:checkpoint_runner|worker_mcp|worker_spawn|actor_spawn|actor-spawn|subagent|curator|synthesizer|dream|distill|writer|reviewer|executor|runner)""",
    re.I,
)
_AGY_AGENT_RUNNER_FN_RE = re.compile(
    r"""(?:spawn|worker|curator|subagent|checkpoint|dream|distill|writer|reviewer|agent)""",
    re.I,
)
_AGY_PRINT_LINE_RE = re.compile(
    r"""\b(?:agy|agy_bin|agyBin|\$\{?AGY_BIN\}?|\$\{?AGY_CLI_BIN\}?)\b[^\n;]{0,180}(?:--print(?:=|\b)|\s-p\b)"""
)
_AGY_PRINT_JS_ARRAY_RE = re.compile(r"""\[[^\[\]]{0,500}\]""", re.S)
_AGY_JS_BIN_TOK_RE = re.compile(r"""(?:['"](?:[^'"]*/)?agy['"]|\bagy(?:Bin|_bin|Cmd|_cmd)\b)""")
_AGY_JS_PRINT_TOK_RE = re.compile(r"""(?:['"`]--print(?:=[^'"`]*)?['"`]|['"]-p['"])""")

# TR-15 regexes
_CONSUMER_SLOP_PATTERNS = [
    ("RAW_DEBUG_TUPLE", re.compile(r"""\[row=\d+\|step=\d+""")),
    ("RAW_EXTRACT_LEAK", re.compile(r"""(?m)^-\s*\[EXTRACT\s*\|""")),
    ("HOOK_DENIAL_LEAK_IN_MEMORY", re.compile(r"""tool call denied by pre-tool hook|\[TURN-0 SNAPCOMPACT WAKEUP""")),
    ("MID_TAG_TRUNCATION", re.compile(r"""-\s*\[P:ope\b""")),
]
_ORACLE_CONFLATION_RE = re.compile(
    r"""(?i)(?:(?:100(?:\.0)?%\s*\(\s*[1-3]\s*/\s*[1-3]\s*\)|[1-3]\s*/\s*[1-3]\s*\(\s*100(?:\.0)?%\s*\))[^\n]{0,80}(?:accuracy|tracking|candle|pass\s+rate|alignment)|(?:accuracy|tracking|alignment)[^\n]{0,80}(?:100(?:\.0)?%\s*\(\s*[1-3]\s*/\s*[1-3]\s*\)|[1-3]\s*/\s*[1-3]\s*\(\s*100(?:\.0)?%\s*\)))"""
)

# TR-16 regexes
_UPPER_ENUM_WB_RE = re.compile(r"""\\b(?:NEON|HYDROGEN|CARBON|EXTRA_HIGH|PHASE_\d|REASONING_EFFORT)\\b""")
_HMAC_KEY_FILE_RE = re.compile(r"""['"]([a-zA-Z0-9_.-]+\.key)['"]""")


def _strip_comments(txt: str, suffix: str) -> str:
    out_lines: list[str] = []
    is_py = suffix in (".py", ".sh")
    for ln in txt.splitlines():
        s = ln.lstrip()
        if is_py and s.startswith("#"):
            out_lines.append("")
        elif (not is_py) and (s.startswith("//") or s.startswith("*")):
            out_lines.append("")
        else:
            out_lines.append(ln)
    return "\n".join(out_lines)


def _is_test_rel(rel_posix: str) -> bool:
    return bool(TEST_PATH_RE.search(rel_posix))


def _add_rej(
    rejections: list[dict[str, Any]],
    *,
    rule: str,
    severity: str,
    summary: str,
    location: str = "",
    spec_clause: str = "",
    evidence: Any = None,
) -> None:
    rejections.append(
        {
            "rule": rule,
            "severity": severity,
            "summary": summary,
            "location": location,
            "spec_clause": spec_clause,
            "evidence": evidence,
        }
    )


# ── TR-09: LIGHT-SWITCH WIRING, HEALTH-PING ENGINE THEATER & UNCONSUMED AUDIT ──

def _scan_py_unconsumed_audit_prose(py_file: Path, repo_root: Path) -> list[dict[str, Any]]:
    """Detect Python functions appending 'reject'/'violation' literals into audit/notes lists with 0 control-flow effect."""
    hits: list[dict[str, Any]] = []
    txt = py_file.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(txt, filename=str(py_file))
    except SyntaxError:
        return hits
    rel = py_file.relative_to(repo_root).as_posix()

    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(fn):
            if not isinstance(node, ast.If):
                continue
            # Look for an `if ...:` branch whose body ONLY appends a "reject"/"violation" string to audit/notes/log
            if len(node.body) != 1 or not isinstance(node.body[0], ast.Expr):
                continue
            call = node.body[0].value
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "append"):
                continue
            if not isinstance(call.func.value, ast.Name):
                continue
            list_name = call.func.value.id.lower()
            if list_name not in ("audit", "audit_log", "notes", "warnings", "prose", "comments"):
                continue
            arg_src = ast.unparse(call.args[0]) if call.args else ""
            if not re.search(r"""\b(?:reject|rejects|rejected|violation|invalid)\b""", arg_src, re.I):
                continue
            # Check if `list_name` is ever tested in any `if` condition inside `fn` (i.e. drives a decision)
            tested_in_cond = any(
                isinstance(n2, ast.If)
                and any(isinstance(sub, ast.Name) and sub.id.lower() == list_name for sub in ast.walk(n2.test))
                for n2 in ast.walk(fn)
            )
            if not tested_in_cond:
                hits.append(
                    {
                        "location": f"{rel}:{node.lineno}",
                        "function": fn.name,
                        "list_var": call.func.value.id,
                        "snippet": arg_src[:120],
                    }
                )
    return hits


def check_tr09_light_switch_and_health_ping(
    repo_root: Path,
    prod_reachable: set[Path],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-09: Catch health-ping-only fake engines, light-switch bus wiring, and unconsumed audit reject prose."""
    corpus: dict[str, str] = {}
    for f in sorted(prod_reachable):
        if f.suffix in CODE_EXTS:
            rel = f.relative_to(repo_root).as_posix()
            corpus[rel] = _strip_comments(f.read_text(encoding="utf-8", errors="ignore"), f.suffix)

    health_ping_engines: list[dict[str, Any]] = []
    light_switches: list[dict[str, Any]] = []
    unconsumed_prose: list[dict[str, Any]] = []

    # 1. Health-ping-only masquerading as inference engine (EpochSeal TH-08)
    for rel, txt in corpus.items():
        fname_l = Path(rel).name.lower()
        is_crypto_lock = any(k in fname_l for k in ("owner_lock", "_lock.", "hmac", "signer"))
        claims_engine = (
            not is_crypto_lock
            and any(k in fname_l for k in ("hydrogen", "paragon", "systemone", "curator", "synthesizer", "llm", "judge"))
        )
        if not claims_engine:
            continue
        urls = _URL_RE.findall(txt)
        if urls and all(_HEALTH_URL_RE.search(u) for u in urls) and not _REAL_INFER_RE.search(txt):
            item = {"file": rel, "urls_found": sorted(set(urls))[:5]}
            health_ping_engines.append(item)
            _add_rej(
                rejections,
                rule="TR-09_HEALTH_PING_ENGINE_THEATER",
                severity="CRITICAL",
                summary=(
                    f"Engine module `{rel}` only pings health endpoints ({item['urls_found']}) with 0 real "
                    f"inference/System One calls (health-ping masquerading as synthesis/judgment)."
                ),
                location=rel,
                evidence=item,
            )

    # 2. Light-switch wiring (exported bus/judge_context/AGY_*_WORKSPACE_ROOT only called by boot/probe/status, 0 enforcement callers)
    enforcement_files = [r for r in corpus if _ENFORCE_FILE_HINT_RE.search(r) and not _PASSIVE_FILE_HINT_RE.search(Path(r).name)]
    if enforcement_files:
        for rel, txt in corpus.items():
            symbols: list[tuple[str, int]] = []
            for m in _LIGHT_SWITCH_DEF_RE.finditer(txt):
                sym = m.group(1) or m.group(2)
                if sym:
                    symbols.append((sym, txt[: m.start()].count("\n") + 1))
            for m in _LIGHT_SWITCH_ENV_SET_RE.finditer(txt):
                symbols.append((m.group(1), txt[: m.start()].count("\n") + 1))

            for sym, lineno in symbols:
                other_callers = [
                    pr for pr, ptxt in corpus.items()
                    if pr != rel and re.search(rf"""\b{re.escape(sym)}\b""", ptxt)
                ]
                enf_callers = [pr for pr in other_callers if pr in enforcement_files]
                if not enf_callers:
                    item = {
                        "symbol": sym,
                        "defined_at": f"{rel}:{lineno}",
                        "passive_callers": other_callers,
                        "enforcement_callers": 0,
                    }
                    light_switches.append(item)
                    _add_rej(
                        rejections,
                        rule="TR-09_LIGHT_SWITCH_WIRING",
                        severity="CRITICAL",
                        summary=(
                            f"Exported context/bus symbol `{sym}` ({rel}:{lineno}) has 0 callers in enforcement "
                            f"modules ({len(other_callers)} passive/boot callers only — light-switch wiring)."
                        ),
                        location=f"{rel}:{lineno}",
                        evidence=item,
                    )

    # 3. Unconsumed audit rejection prose (DomainApp TH-04)
    for f in sorted(prod_reachable):
        if f.suffix == ".py":
            unconsumed_prose.extend(_scan_py_unconsumed_audit_prose(f, repo_root))
    for hit in unconsumed_prose:
        _add_rej(
            rejections,
            rule="TR-09_UNCONSUMED_AUDIT_PROSE",
            severity="HIGH",
            summary=(
                f"{hit['location']} (`{hit['function']}`) appends rejection string to `{hit['list_var']}` "
                f"with 0 control-flow consumers (audit prose never alters output)."
            ),
            location=hit["location"],
            evidence=hit,
        )

    return {
        "health_ping_engines": health_ping_engines,
        "light_switches": light_switches,
        "unconsumed_audit_prose": unconsumed_prose,
    }


# ── TR-10: ARMED JUDGE OVERRIDE CRUTCHES & FORGED-GREEN FALLBACKS ────────────

def check_tr10_armed_overrides_and_forged_green(
    repo_root: Path,
    prod_reachable: set[Path],
    all_files: list[Path],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-10: Catch synthetic green-forging fallbacks, armed-judge override crutches, and fail-open deleted registries."""
    forged_hits: list[dict[str, Any]] = []
    armed_overrides: list[dict[str, Any]] = []

    has_armed_cal = False
    for f in all_files:
        if f.suffix == ".json" and ("calibration" in f.name.lower() or "paragon" in f.name.lower()):
            if '"armed": true' in f.read_text(encoding="utf-8", errors="ignore"):
                has_armed_cal = True
                break

    for f in sorted(prod_reachable):
        if f.suffix not in SHELL_AND_CODE_EXTS:
            continue
        rel = f.relative_to(repo_root).as_posix()
        # Do not self-flag rule definition files that define these patterns as regex literals
        if f.name in ("theatricality_gate.py", "theatricality_rules_v2.py"):
            continue
        txt = _strip_comments(f.read_text(encoding="utf-8", errors="ignore"), f.suffix)
        for kind, pat in _FORGED_GREEN_PATTERNS:
            for m in pat.finditer(txt):
                lineno = txt[: m.start()].count("\n") + 1
                item = {"kind": kind, "location": f"{rel}:{lineno}", "excerpt": m.group(0)[:140]}
                forged_hits.append(item)
                _add_rej(
                    rejections,
                    rule="TR-10_FORGED_GREEN_OR_GATE_OVERRIDE",
                    severity="CRITICAL",
                    summary=f"Gate override / forged-green fallback ({kind}) at {rel}:{lineno}.",
                    location=f"{rel}:{lineno}",
                    evidence=item,
                )
        if has_armed_cal and _ARMED_BYPASS_CODE_RE.search(txt):
            m = _ARMED_BYPASS_CODE_RE.search(txt)
            assert m is not None
            lineno = txt[: m.start()].count("\n") + 1
            item = {"location": f"{rel}:{lineno}", "snippet": m.group(0)}
            armed_overrides.append(item)
            _add_rej(
                rejections,
                rule="TR-10_STALE_CALIBRATION_OVERRIDE",
                severity="CRITICAL",
                summary=f"Armed calibration exists while `{rel}:{lineno}` hardcodes `{m.group(0)}` bypass.",
                location=f"{rel}:{lineno}",
                evidence=item,
            )

    return {"forged_or_override_hits": forged_hits, "armed_calibration_overrides": armed_overrides}


# ── TR-11: SELF-DEFEATING CONTRACTS & CROSS-LANGUAGE LANDMINES ───────────────

def _collect_live_sqlite_schemas(state_dir: Path | None) -> tuple[dict[str, set[str]], list[dict[str, str]]]:
    """Inspect real live SQLite DBs in --state-dir and map table_name -> union of real column names."""
    schemas: dict[str, set[str]] = {}
    errors: list[dict[str, str]] = []
    if not state_dir or not state_dir.is_dir():
        return schemas, errors
    for dbp in sorted(state_dir.rglob("*.sqlite")):
        if not dbp.is_file() or dbp.stat().st_size == 0:
            continue
        con: sqlite3.Connection | None = None
        try:
            q_path = urllib.parse.quote(str(dbp.resolve()), safe="/:")
            con = sqlite3.connect(f"file:{q_path}?mode=ro", uri=True)
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in tables:
                if not isinstance(tbl, str) or tbl.startswith("sqlite_"):
                    continue
                safe_tbl = tbl.replace('"', '""')
                cols = {str(r[1]).lower() for r in con.execute(f'PRAGMA table_info("{safe_tbl}")').fetchall()}
                if cols:
                    schemas.setdefault(tbl.lower(), set()).update(cols)
        except sqlite3.Error as exc:
            errors.append({"db": str(dbp), "error": str(exc)})
        finally:
            if con is not None:
                con.close()
    return schemas, errors


def _extract_balanced_paren_body(txt: str, open_paren_pos: int, max_len: int = 2000) -> str:
    depth = 0
    end_lim = min(len(txt), open_paren_pos + max_len)
    for i in range(open_paren_pos, end_lim):
        ch = txt[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return txt[open_paren_pos + 1 : i]
    return txt[open_paren_pos + 1 : end_lim]


def _split_top_level_commas(block: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    for i, ch in enumerate(block):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            parts.append(block[start:i])
            start = i + 1
    parts.append(block[start:])
    return parts


def check_tr11_self_defeating_contracts(
    repo_root: Path,
    prod_reachable: set[Path],
    live_schemas: dict[str, set[str]],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-11: Catch JS \\Z regex bug, console.log+process.exit truncation, PID-only tmp race, empty Target bypass, live SQLite drift & threshold contradictions."""
    landmines: list[dict[str, Any]] = []
    schema_drifts: list[dict[str, Any]] = []
    threshold_contradictions: list[dict[str, Any]] = []

    offload_triggers: list[tuple[str, str, int]] = []
    endpoint_caps: list[tuple[str, str, int]] = []

    for f in sorted(prod_reachable):
        if f.suffix not in CODE_EXTS or f.name in ("theatricality_gate.py", "theatricality_rules_v2.py"):
            continue
        rel = f.relative_to(repo_root).as_posix()
        txt = _strip_comments(f.read_text(encoding="utf-8", errors="ignore"), f.suffix)

        if f.suffix in (".ts", ".tsx", ".js", ".mjs", ".cjs"):
            for m in _JS_REGEX_Z_RE.finditer(txt):
                lineno = txt[: m.start()].count("\n") + 1
                item = {"kind": "JS_INVALID_PYTHON_ANCHOR_Z", "location": f"{rel}:{lineno}", "snippet": m.group(0)[:100]}
                landmines.append(item)
                _add_rej(
                    rejections,
                    rule="TR-11_SELF_DEFEATING_CONTRACT",
                    severity="CRITICAL",
                    summary=f"JS/TS RegExp uses Python `\\Z` anchor at {rel}:{lineno} (matches literal 'Z' and silently truncates).",
                    location=f"{rel}:{lineno}",
                    evidence=item,
                )
            for m in _JS_LOG_EXIT_RE.finditer(txt):
                lineno = txt[: m.start()].count("\n") + 1
                item = {"kind": "STDOUT_EXIT_PIPE_TRUNCATION", "location": f"{rel}:{lineno}"}
                landmines.append(item)
                _add_rej(
                    rejections,
                    rule="TR-11_SELF_DEFEATING_CONTRACT",
                    severity="HIGH",
                    summary=f"`console.log(...)` immediately followed by `process.exit(...)` at {rel}:{lineno} truncates >8KB piped JSON.",
                    location=f"{rel}:{lineno}",
                    evidence=item,
                )

        if f.suffix == ".py":
            lines_py = txt.splitlines()
            for m in _PY_PID_ONLY_TMP_RE.finditer(txt):
                lineno = txt[: m.start()].count("\n") + 1
                ln_src = lines_py[lineno - 1] if 0 < lineno <= len(lines_py) else ""
                if "get_ident" not in ln_src and "uuid" not in ln_src:
                    item = {"kind": "SAME_PID_ATOMIC_TMP_RACE", "location": f"{rel}:{lineno}"}
                    landmines.append(item)
                    _add_rej(
                        rejections,
                        rule="TR-11_SELF_DEFEATING_CONTRACT",
                        severity="HIGH",
                        summary=f"Atomic temp path `.tmp.{{os.getpid()}}` at {rel}:{lineno} lacks thread-id/uuid uniqueness (multi-thread race).",
                        location=f"{rel}:{lineno}",
                        evidence=item,
                    )
            # Empty Target / missing Edits[] virtual-patch security bypass (Semantica Bug #7)
            if ('"edit_file"' in txt or "'edit_file'" in txt) and ('"Target"' in txt or "'Target'" in txt) and "Edits" not in txt:
                if any(k in Path(rel).name.lower() for k in ("guard", "firewall", "enforce", "hook")):
                    item = {"kind": "EMPTY_TARGET_VIRTUAL_PATCH_BYPASS", "location": rel}
                    landmines.append(item)
                    _add_rej(
                        rejections,
                        rule="TR-11_SELF_DEFEATING_CONTRACT",
                        severity="CRITICAL",
                        summary=f"Security guard `{rel}` inspects `edit_file(Target=...)` without handling multi-hunk `Edits=[...]` array.",
                        location=rel,
                        evidence=item,
                    )

        # Collect offload trigger vs endpoint cap constants
        for m in _OFFLOAD_TRIGGER_CONST_RE.finditer(txt):
            offload_triggers.append((rel, m.group(1), int(m.group(2))))
        for m in _ENDPOINT_CAP_CONST_RE.finditer(txt):
            endpoint_caps.append((rel, m.group(1), int(m.group(2))))

        # Live SQLite schema cross-check (Semantica V-08 kb_cards.slug)
        if live_schemas:
            for m in _SQL_SELECT_RE.finditer(txt):
                cols_raw, tbl = m.group(1), m.group(2).lower()
                if tbl not in live_schemas:
                    continue
                valid_cols = live_schemas[tbl] | {"rowid", "oid", "_rowid_", tbl}
                for raw_c in cols_raw.split(","):
                    c_tok = raw_c.strip().split()[0].split(".")[-1].strip('"`[]').lower()
                    if not c_tok or c_tok == "*" or "(" in c_tok or c_tok in ("distinct", "as"):
                        continue
                    if re.fullmatch(r"[a-z_][a-z0-9_]*", c_tok) and c_tok not in valid_cols:
                        lineno = txt[: m.start()].count("\n") + 1
                        item = {"location": f"{rel}:{lineno}", "table": tbl, "missing_column": c_tok, "live_columns": sorted(live_schemas[tbl])}
                        schema_drifts.append(item)
                        _add_rej(
                            rejections,
                            rule="TR-11_LIVE_SQLITE_SCHEMA_DRIFT",
                            severity="CRITICAL",
                            summary=f"{rel}:{lineno} queries nonexistent column `{tbl}.{c_tok}` (live SQLite schema: {sorted(live_schemas[tbl])}).",
                            location=f"{rel}:{lineno}",
                            evidence=item,
                        )

    # Check self-defeating offload trigger >= endpoint cap (EpochSeal TH-17)
    for t_rel, t_name, t_val in offload_triggers:
        for c_rel, c_name, c_val in endpoint_caps:
            if t_val > c_val and Path(t_rel).parent == Path(c_rel).parent:
                item = {
                    "trigger": f"{t_rel}:{t_name}={t_val}",
                    "cap": f"{c_rel}:{c_name}={c_val}",
                }
                threshold_contradictions.append(item)
                _add_rej(
                    rejections,
                    rule="TR-11_SELF_DEFEATING_THRESHOLD",
                    severity="CRITICAL",
                    summary=f"Self-defeating threshold: `{t_name}={t_val}` exceeds sibling `{c_name}={c_val}` (100% failure guaranteed).",
                    location=t_rel,
                    evidence=item,
                )

    return {
        "landmines": landmines,
        "live_sqlite_schema_drifts": schema_drifts,
        "threshold_contradictions": threshold_contradictions,
    }


# ── TR-12: TEST & MANIFEST THEATER (TYPO KEYS, VACUOUS PROBES, FAKE SCHEMAS) ─

def _scan_py_zero_assert_tests(py_file: Path, repo_root: Path) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    txt = py_file.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(txt, filename=str(py_file))
    except SyntaxError:
        return hits
    rel = py_file.relative_to(repo_root).as_posix()

    def _direct_has_assert(fn_node: ast.AST) -> bool:
        for sub in ast.walk(fn_node):
            if isinstance(sub, ast.Assert):
                if not (isinstance(sub.test, ast.Constant) and sub.test.value is True):
                    return True
            elif isinstance(sub, ast.Raise) and sub.exc is not None:
                if "AssertionError" in ast.unparse(sub.exc):
                    return True
            elif isinstance(sub, ast.Call):
                fn_name = ""
                if isinstance(sub.func, ast.Attribute):
                    fn_name = sub.func.attr
                elif isinstance(sub.func, ast.Name):
                    fn_name = sub.func.id
                low = fn_name.lower()
                if "assert" in low or low in ("raises", "fail", "skiptest", "skip"):
                    return True
        return False

    # Build intra-file map of functions that contain real assertions (propagated up to 2 hops)
    all_fns = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    fn_asserts: dict[str, bool] = {}
    for fn in all_fns:
        fn_asserts[fn.name] = fn_asserts.get(fn.name, False) or _direct_has_assert(fn)
    for _ in range(2):
        changed = False
        for fn in all_fns:
            if fn_asserts.get(fn.name):
                continue
            for sub in ast.walk(fn):
                if isinstance(sub, ast.Call):
                    callee = sub.func.attr if isinstance(sub.func, ast.Attribute) else (sub.func.id if isinstance(sub.func, ast.Name) else "")
                    if callee and fn_asserts.get(callee):
                        fn_asserts[fn.name] = True
                        changed = True
                        break
        if not changed:
            break

    for node in all_fns:
        if not node.name.startswith("test_"):
            continue
        if not fn_asserts.get(node.name, False):
            hits.append({"location": f"{rel}:{node.lineno}", "test": node.name})
    return hits


def check_tr12_test_and_manifest_theater(
    repo_root: Path,
    all_files: list[Path],
    live_schemas: dict[str, set[str]],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-12: Catch unknown expect_* manifest keys, vacuous/placeholder probes, 0-assert tests, and fake SQLite test schemas."""
    unknown_keys: list[dict[str, Any]] = []
    vacuous_probes: list[dict[str, Any]] = []
    zero_assert_tests: list[dict[str, Any]] = []
    fake_test_schemas: list[dict[str, Any]] = []

    def _walk_json_expect_keys(obj: Any, rel: str) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k.startswith("expect_") and k not in _VALID_EXPECT_KEYS:
                    item = {"location": rel, "unknown_key": k}
                    unknown_keys.append(item)
                    _add_rej(
                        rejections,
                        rule="TR-12_UNKNOWN_ASSERTION_KEY",
                        severity="CRITICAL",
                        summary=f"Test/replay manifest `{rel}` uses unrecognized assertion key `{k}` (silently ignored by runner!).",
                        location=rel,
                        evidence=item,
                    )
                _walk_json_expect_keys(v, rel)
        elif isinstance(obj, list):
            for el in obj:
                _walk_json_expect_keys(el, rel)

    for f in all_files:
        rel = f.relative_to(repo_root).as_posix()
        if f.suffix == ".json" and any(tok in rel.lower() for tok in ("testing/", "decks/", "replay", "hotseat_manifest")):
            try:
                jdata = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                item = {"location": rel, "error": str(exc)}
                vacuous_probes.append(item)
                _add_rej(
                    rejections,
                    rule="TR-12_CORRUPT_MANIFEST",
                    severity="HIGH",
                    summary=f"Test/replay/hotseat manifest `{rel}` is corrupt/unreadable JSON: {exc}",
                    location=rel,
                    evidence=item,
                )
                continue
            _walk_json_expect_keys(jdata, rel)

            # Check hotseat_manifest probes for placeholders & unpaired 0==0 SQLite queries
            if isinstance(jdata, dict) and isinstance(jdata.get("probes"), list):
                probes = jdata["probes"]
                zero_sql_dbs: dict[str, list[str]] = {}
                pos_sql_dbs: set[str] = set()
                for pr in probes:
                    if not isinstance(pr, dict):
                        continue
                    pid = str(pr.get("id") or "?")
                    cmd_s = str(pr.get("cmd") or "")
                    raw_exit = pr.get("expect_exit", 0)
                    exp_exit = 0 if raw_exit is None else int(raw_exit)
                    if pr.get("type") == "cmd" and exp_exit == 0 and _PLACEHOLDER_CMD_RE.search(cmd_s):
                        item = {"location": rel, "probe_id": pid, "cmd": cmd_s[:100]}
                        vacuous_probes.append(item)
                        _add_rej(
                            rejections,
                            rule="TR-12_VACUOUS_PROBE_OR_TEST",
                            severity="CRITICAL",
                            summary=f"Manifest `{rel}` probe `{pid}` is an unconfigured/placeholder command (`{cmd_s[:60]}`) expecting exit 0.",
                            location=rel,
                            evidence=item,
                        )
                    if pr.get("type") == "sqlite":
                        db_key = str(pr.get("db") or "")
                        if pr.get("expect_int_eq") == 0:
                            zero_sql_dbs.setdefault(db_key, []).append(pid)
                        if (isinstance(pr.get("expect_int_gte"), int) and pr["expect_int_gte"] >= 1) or (
                            isinstance(pr.get("expect_int_eq"), int) and pr["expect_int_eq"] >= 1
                        ):
                            pos_sql_dbs.add(db_key)
                for db_key, pids in zero_sql_dbs.items():
                    if db_key not in pos_sql_dbs:
                        item = {"location": rel, "db": db_key, "unpaired_zero_probes": pids}
                        vacuous_probes.append(item)
                        _add_rej(
                            rejections,
                            rule="TR-12_VACUOUS_PROBE_OR_TEST",
                            severity="HIGH",
                            summary=f"Manifest `{rel}` runs COUNT==0 SQLite probes ({pids}) on `{db_key}` with 0 paired positive-control (`>=1`) probes.",
                            location=rel,
                            evidence=item,
                        )

        if _is_test_rel(rel) and f.suffix == ".py":
            zero_assert_tests.extend(_scan_py_zero_assert_tests(f, repo_root))

        if _is_test_rel(rel) and f.suffix in CODE_EXTS and live_schemas:
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for m in _SQL_CREATE_HEAD_RE.finditer(txt):
                tbl = m.group(1).lower()
                if tbl not in live_schemas:
                    continue
                col_block = _extract_balanced_paren_body(txt, m.end() - 1)
                test_cols: list[str] = []
                for part in _split_top_level_commas(col_block):
                    tok = part.strip().split()[0].strip('"`[]').lower() if part.strip() else ""
                    if tok and tok not in ("primary", "unique", "foreign", "constraint", "check") and re.fullmatch(r"[a-z_][a-z0-9_]*", tok):
                        test_cols.append(tok)
                invented = sorted(c for c in test_cols if c not in live_schemas[tbl])
                if invented:
                    lineno = txt[: m.start()].count("\n") + 1
                    item = {"location": f"{rel}:{lineno}", "table": tbl, "invented_columns": invented, "live_columns": sorted(live_schemas[tbl])}
                    fake_test_schemas.append(item)
                    _add_rej(
                        rejections,
                        rule="TR-12_FAKE_TEST_SCHEMA_DRIFT",
                        severity="CRITICAL",
                        summary=f"Test `{rel}:{lineno}` creates synthetic SQLite table `{tbl}` with nonexistent columns {invented} vs real host DB.",
                        location=f"{rel}:{lineno}",
                        evidence=item,
                    )

    for zt in zero_assert_tests:
        _add_rej(
            rejections,
            rule="TR-12_ZERO_ASSERT_TEST",
            severity="HIGH",
            summary=f"Test function `{zt['test']}` ({zt['location']}) contains 0 non-tautological assertions.",
            location=zt["location"],
            evidence=zt,
        )

    return {
        "unknown_assertion_keys": unknown_keys,
        "vacuous_probes": vacuous_probes,
        "zero_assert_tests": zero_assert_tests,
        "fake_test_schemas": fake_test_schemas,
    }


# ── TR-13: HEADLESS WRAPPER BYPASS, DAEMON-AS-GUI & PROBE ENTRYPOINT MISMATCH ─

def _ast_node_is_agy_bin(node: ast.AST) -> bool:
    if isinstance(node, ast.Name) and "agy" in node.id.lower():
        return True
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        v = node.value.strip()
        if v == "agy" or v.endswith("/agy"):
            return True
    if isinstance(node, ast.Call):
        fn = node.func.attr if isinstance(node.func, ast.Attribute) else (node.func.id if isinstance(node.func, ast.Name) else "")
        if "agy" in fn.lower():
            return True
    return False


def _ast_node_is_print_flag(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        v = node.value.strip()
        return v == "--print" or v.startswith("--print=") or v == "-p"
    if isinstance(node, ast.JoinedStr):
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                pv = part.value.strip()
                if pv == "--print" or pv.startswith("--print="):
                    return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _ast_node_is_print_flag(node.left)
    return False


def _is_text_script(path: Path, max_bytes: int = 1_048_576) -> bool:
    """Return True iff `path` is a readable non-binary text script (prevents reading compiled ELF binaries like `~/.local/bin/agy`)."""
    try:
        st = path.stat()
        if st.st_size <= 0 or st.st_size > max_bytes:
            return False
        with path.open("rb") as fh:
            head = fh.read(4096)
        return b"\x00" not in head
    except OSError:
        return False


def _scan_agy_print_scripting(target_f: Path, src_label: str) -> list[dict[str, Any]]:
    """Detect `agy --print` / `agy -p` single-line scripting inside agent/writer/curator/worker runners."""
    if target_f.name in ("theatricality_gate.py", "theatricality_rules_v2.py"):
        return []
    if not _is_text_script(target_f):
        return []
    hits: list[dict[str, Any]] = []
    seen_lines: set[int] = set()
    file_is_runner = bool(_AGY_AGENT_RUNNER_FILE_RE.search(src_label))

    raw = target_f.read_text(encoding="utf-8", errors="ignore")
    if target_f.suffix == ".py":
        try:
            tree = ast.parse(raw, filename=str(target_f))
        except SyntaxError:
            tree = None
        if tree is not None:
            def _walk_py(node: ast.AST, fn_name: str) -> None:
                cur_fn = node.name if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn_name
                in_runner_scope = file_is_runner or bool(cur_fn and _AGY_AGENT_RUNNER_FN_RE.search(cur_fn))
                if in_runner_scope:
                    if isinstance(node, (ast.List, ast.Tuple)):
                        has_agy = any(_ast_node_is_agy_bin(el) for el in node.elts)
                        has_print = any(_ast_node_is_print_flag(el) for el in node.elts)
                        if has_agy and has_print:
                            ln = getattr(node, "lineno", 1)
                            if ln not in seen_lines:
                                seen_lines.add(ln)
                                try:
                                    snip = ast.unparse(node)[:140]
                                except Exception:
                                    snip = "agy --print [...]"
                                hits.append({"via": src_label, "target": str(target_f), "line": ln, "function": cur_fn or "<module>", "snippet": snip})
                    elif isinstance(node, ast.Call):
                        for arg in list(node.args) + [kw.value for kw in node.keywords]:
                            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                                m = _AGY_PRINT_LINE_RE.search(arg.value)
                                if m:
                                    ln = getattr(arg, "lineno", getattr(node, "lineno", 1))
                                    if ln not in seen_lines:
                                        seen_lines.add(ln)
                                        hits.append({"via": src_label, "target": str(target_f), "line": ln, "function": cur_fn or "<module>", "snippet": m.group(0)[:140]})
                for child in ast.iter_child_nodes(node):
                    _walk_py(child, cur_fn)

            _walk_py(tree, "")
        return hits

    # TS / JS / SH
    txt = _strip_comments(raw, target_f.suffix)
    scope_ok = file_is_runner or bool(_AGY_AGENT_RUNNER_FN_RE.search(txt))
    if not scope_ok:
        return []
    for m in _AGY_PRINT_LINE_RE.finditer(txt):
        ln = txt[: m.start()].count("\n") + 1
        if ln not in seen_lines:
            seen_lines.add(ln)
            hits.append({"via": src_label, "target": str(target_f), "line": ln, "snippet": m.group(0)[:140]})
    if target_f.suffix in (".ts", ".tsx", ".js", ".mjs", ".cjs"):
        for am in _AGY_PRINT_JS_ARRAY_RE.finditer(txt):
            arr = am.group(0)
            if _AGY_JS_BIN_TOK_RE.search(arr) and _AGY_JS_PRINT_TOK_RE.search(arr):
                ln = txt[: am.start()].count("\n") + 1
                if ln not in seen_lines:
                    seen_lines.add(ln)
                    hits.append({"via": src_label, "target": str(target_f), "line": ln, "snippet": re.sub(r"\s+", " ", arr)[:140]})
    return hits


def check_tr13_headless_and_daemon_substitution(
    repo_root: Path,
    prod_reachable: set[Path],
    all_files: list[Path],
    spec_text: str,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-13: Catch 1-hop headless CLI wrappers under headed mandates, `agy --print` agent scripting, daemon-as-GUI probes, and manifest entrypoint mismatches."""
    headless_hits: list[dict[str, Any]] = []
    agy_print_hits: list[dict[str, Any]] = []
    daemon_gui_hits: list[dict[str, Any]] = []
    entrypoint_mismatches: list[dict[str, Any]] = []

    mandates_headed = bool(_HEADED_MANDATE_RE.search(spec_text))
    scanned_paths: list[Path] = [f for f in sorted(prod_reachable) if f.suffix in SHELL_AND_CODE_EXTS]

    # 1-hop wrapper target expansion (catches ~/.machinist/bin/omp-executor hidden behind _headed-exec-common.sh)
    extra_1hop: list[tuple[str, Path]] = []
    for f in scanned_paths:
        if f.name in ("theatricality_gate.py", "theatricality_rules_v2.py"):
            continue
        rel = f.relative_to(repo_root).as_posix()
        txt = _strip_comments(f.read_text(encoding="utf-8", errors="ignore"), f.suffix)
        for m in _WRAPPER_TARGET_RE.finditer(txt):
            tok = m.group(0)
            cand = Path(tok).expanduser() if tok.startswith(("/", "~")) else (f.parent / tok).resolve()
            if cand.is_file() and cand not in prod_reachable and _is_text_script(cand):
                extra_1hop.append((rel, cand))

    for src_label, target_f in [(f.relative_to(repo_root).as_posix(), f) for f in scanned_paths] + extra_1hop:
        if target_f.name in ("theatricality_gate.py", "theatricality_rules_v2.py"):
            continue
        txt = _strip_comments(target_f.read_text(encoding="utf-8", errors="ignore"), target_f.suffix)
        for ap_hit in _scan_agy_print_scripting(target_f, src_label):
            agy_print_hits.append(ap_hit)
            _add_rej(
                rejections,
                rule="TR-13_AGY_PRINT_SCRIPTING_SUBSTITUTION",
                severity="CRITICAL",
                summary=(
                    f"`{target_f.name}:{ap_hit['line']}` substitutes single-line `agy --print` scripting "
                    f"for a native plugin subagent (`plugins/<name>/agents/*.md` + multi-turn `agy acp --stdio --agent`)."
                ),
                location=f"{src_label}:{ap_hit['line']}",
                evidence=ap_hit,
            )
        if mandates_headed:
            for m in _HEADLESS_FLAG_RE.finditer(txt):
                lineno = txt[: m.start()].count("\n") + 1
                item = {"via": src_label, "target": str(target_f), "line": lineno, "snippet": m.group(0)[:120]}
                headless_hits.append(item)
                _add_rej(
                    rejections,
                    rule="TR-13_HEADLESS_WRAPPER_BYPASS",
                    severity="CRITICAL",
                    summary=f"Spec mandates headed runtime, but `{target_f.name}:{lineno}` (via {src_label}) invokes banned headless `{m.group(0)[:60]}`.",
                    location=f"{target_f}:{lineno}",
                    evidence=item,
                )
        for m in _DAEMON_AS_GUI_RE.finditer(txt):
            lineno = txt[: m.start()].count("\n") + 1
            item = {"location": f"{src_label}:{lineno}", "snippet": m.group(0)}
            daemon_gui_hits.append(item)
            _add_rej(
                rejections,
                rule="TR-13_DAEMON_AS_DESKTOP_GUI_THEATER",
                severity="CRITICAL",
                summary=f"Daemon-as-Desktop-GUI false-green probe `{m.group(0)}` at {src_label}:{lineno}.",
                location=f"{src_label}:{lineno}",
                evidence=item,
            )

    # Manifest-vs-hotseat daemon entrypoint mismatch (EpochSeal TH-13 server.mjs vs main.mjs)
    repo_basenames = {f.name for f in all_files if not _is_test_rel(f.relative_to(repo_root).as_posix())}
    for f in all_files:
        if f.name == "hotseat_manifest.json":
            rel = f.relative_to(repo_root).as_posix()
            try:
                hm = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for d in hm.get("daemons") or []:
                if not isinstance(d, dict):
                    continue
                ep = str(d.get("entrypoint") or "").strip()
                if not ep:
                    continue
                ep_path = Path(ep).expanduser()
                ep_base = ep_path.name
                if ep_base and ep_base not in repo_basenames and not ep_path.is_file():
                    item = {"manifest": rel, "daemon": d.get("name"), "missing_entrypoint": ep}
                    entrypoint_mismatches.append(item)
                    _add_rej(
                        rejections,
                        rule="TR-13_MANIFEST_PROBE_ENTRYPOINT_MISMATCH",
                        severity="CRITICAL",
                        summary=f"`{rel}` probes daemon entrypoint `{ep_base}` which does not exist in repo or host (false-green 0-match risk).",
                        location=rel,
                        evidence=item,
                    )

    return {
        "headless_wrapper_hits": headless_hits,
        "agy_print_scripting_hits": agy_print_hits,
        "daemon_as_gui_hits": daemon_gui_hits,
        "entrypoint_mismatches": entrypoint_mismatches,
    }


# ── TR-14: POST-UNLOCK RELEASE-GATE & DEPLOY SCRIPT DRIFT ────────────────────

def check_tr14_release_gate_and_deploy_drift(
    repo_root: Path,
    tree_sha: str,
    claim_path: Path | None,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-14: Catch ship packages/claims contradicting stale release ledgers and ungated deploy/patch scripts."""
    stale_ledgers: list[dict[str, Any]] = []
    ungated_deploys: list[dict[str, Any]] = []

    ledger_paths = sorted(
        list(repo_root.glob("testing/*ledger*.json"))
        + list(repo_root.glob("testing/.*ledger*.json"))
        + list(repo_root.glob("state/*ledger*.json"))
    )
    ship_audits = sorted(repo_root.glob("SHIP_PACKAGES/*/PACKAGE_AUDIT.md"))

    claims_ship_ready = False
    ship_claim_loc = ""
    if claim_path and claim_path.is_file():
        ct = claim_path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"""\b(?:READY\s+FOR\s+HOST\s+DEPLOY|SHIP[- ]READY|PACKAGE_AUDIT[^\n]{0,40}PASS|100%\s+READY)\b""", ct, re.I):
            claims_ship_ready = True
            ship_claim_loc = str(claim_path)
    for sa in ship_audits:
        st = sa.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"""\b(?:PASS|READY|VERIFIED)\b""", st):
            claims_ship_ready = True
            ship_claim_loc = sa.relative_to(repo_root).as_posix()
            break

    for lp in ledger_paths:
        rel_lp = lp.relative_to(repo_root).as_posix()
        try:
            ldata = json.loads(lp.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            item = {"ledger": rel_lp, "error": str(exc)}
            stale_ledgers.append(item)
            _add_rej(
                rejections,
                rule="TR-14_CORRUPT_LEDGER",
                severity="CRITICAL",
                summary=f"Lifecycle ledger `{rel_lp}` is corrupt/unreadable JSON: {exc}",
                location=rel_lp,
                evidence=item,
            )
            continue
        l_sha = str(ldata.get("current_tree_sha256") or "")
        if l_sha and l_sha != tree_sha and claims_ship_ready:
            item = {
                "ledger": lp.relative_to(repo_root).as_posix(),
                "ledger_sha": l_sha[:16],
                "live_tree_sha": tree_sha[:16],
                "claim_source": ship_claim_loc,
            }
            stale_ledgers.append(item)
            _add_rej(
                rejections,
                rule="TR-14_STALE_LEDGER_SHIP_THEATER",
                severity="CRITICAL",
                summary=(
                    f"`{ship_claim_loc}` claims ship/deploy readiness while ledger `{item['ledger']}` is stale "
                    f"({item['ledger_sha']} != live {item['live_tree_sha']})."
                ),
                location=item["ledger"],
                evidence=item,
            )

    for dname in ("deploy.sh", "DEPLOY.sh"):
        dp = repo_root / dname
        if not dp.is_file():
            continue
        dtxt = dp.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"""\bpatch\s+""", dtxt) and "--fuzz=0" not in dtxt:
            item = {"script": dname, "reason": "applies `patch` without `--fuzz=0` drift guard"}
            ungated_deploys.append(item)
            _add_rej(
                rejections,
                rule="TR-14_UNGATED_DEPLOY_SCRIPT",
                severity="HIGH",
                summary=f"`{dname}` applies unified patch without `--fuzz=0` drift preflight guard.",
                location=dname,
                evidence=item,
            )
        if ledger_paths and "verify-release-gate" not in dtxt:
            item = {"script": dname, "reason": "repo has lifecycle ledger but deploy script never calls verify-release-gate"}
            ungated_deploys.append(item)
            _add_rej(
                rejections,
                rule="TR-14_UNGATED_DEPLOY_SCRIPT",
                severity="HIGH",
                summary=f"`{dname}` deploys without invoking `verify-release-gate` despite active lifecycle ledger.",
                location=dname,
                evidence=item,
            )

    return {"stale_ledgers": stale_ledgers, "ungated_deploys": ungated_deploys}


# ── TR-15: SPEC LAUNDERING, CONSUMER ARTIFACT SLOP & ORACLE CONFLATION ───────

def check_tr15_spec_laundering_and_consumer_slop(
    *,
    original_goal_path: Path | None,
    spec_text: str,
    claim_path: Path | None,
    state_dir: Path | None,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-15: Catch spec laundering (--original-goal vs --spec), consumer markdown slop, and tiny-denominator 100% conflation."""
    laundering_hits: list[dict[str, Any]] = []
    slop_hits: list[dict[str, Any]] = []
    conflation_hits: list[dict[str, Any]] = []

    # 1. Verbatim operator goal vs derived plan laundering diff (DomainApp ab4f11b3)
    if original_goal_path and original_goal_path.is_file() and spec_text:
        orig_txt = original_goal_path.read_text(encoding="utf-8", errors="ignore")
        spec_l = spec_text.lower()
        orig_l = orig_txt.lower()
        mandatory_tokens = [
            ("video", "video modality downgraded/dropped"),
            ("headed", "headed-only runtime mandate dropped"),
            ("system one", "System One Paragon kernel mandate dropped"),
            ("hydrogen", "Hydrogen synthesizer/subagent mandate dropped"),
            ("graphify", "Graphify AST base mandate dropped"),
            ("reject-only", "reject-only gate mandate dropped"),
        ]
        for tok, desc in mandatory_tokens:
            if tok in orig_l and tok not in spec_l:
                item = {"token": tok, "detail": desc, "original_goal": str(original_goal_path)}
                laundering_hits.append(item)
                _add_rej(
                    rejections,
                    rule="TR-15_SPEC_LAUNDERING_DETECTED",
                    severity="CRITICAL",
                    summary=f"Spec laundering: original goal mandates `{tok}` ({desc}), missing from derived `--spec`.",
                    location=str(original_goal_path),
                    evidence=item,
                )
        # Named required artifacts in original goal dropped in derived spec
        for art in sorted(set(re.findall(r"""\b([a-z0-9_-]+\.(?:txt|py|ts))\b""", orig_txt, re.I))):
            if art.lower() not in spec_l:
                item = {"dropped_artifact": art, "original_goal": str(original_goal_path)}
                laundering_hits.append(item)
                _add_rej(
                    rejections,
                    rule="TR-15_SPEC_LAUNDERING_DETECTED",
                    severity="CRITICAL",
                    summary=f"Spec laundering: original goal names `{art}`, silently dropped from derived `--spec`.",
                    location=str(original_goal_path),
                    evidence=item,
                )

    # 2. Live consumer markdown artifact slop (EpochSeal TH-10/TH-11/V-06/V-09)
    if state_dir and state_dir.is_dir():
        ep_root = state_dir / "epoch-markdown"
        if ep_root.is_dir():
            targets = (
                sorted(ep_root.glob("sessions/*/durable-facts.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
                + sorted(ep_root.glob("projects/*/MEMORY.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
            )
            for mf in targets:
                mtxt = mf.read_text(encoding="utf-8", errors="ignore")
                for kind, pat in _CONSUMER_SLOP_PATTERNS:
                    if kind == "HOOK_DENIAL_LEAK_IN_MEMORY" and mf.name != "MEMORY.md":
                        continue
                    m = pat.search(mtxt)
                    if m:
                        lineno = mtxt[: m.start()].count("\n") + 1
                        item = {"kind": kind, "file": str(mf), "line": lineno, "excerpt": m.group(0)[:100]}
                        slop_hits.append(item)
                        _add_rej(
                            rejections,
                            rule="TR-15_CONSUMER_ARTIFACT_SLOP",
                            severity="HIGH",
                            summary=f"Consumer markdown slop ({kind}) leaked into `{mf.name}:{lineno}`.",
                            location=f"{mf}:{lineno}",
                            evidence=item,
                        )

    # 3. Tiny-denominator 100% binary oracle conflation in --claim (DomainApp d42978aa)
    if claim_path and claim_path.is_file():
        ct = claim_path.read_text(encoding="utf-8", errors="ignore")
        for m in _ORACLE_CONFLATION_RE.finditer(ct):
            lineno = ct[: m.start()].count("\n") + 1
            item = {"location": f"{claim_path}:{lineno}", "excerpt": m.group(0)[:140]}
            conflation_hits.append(item)
            _add_rej(
                rejections,
                rule="TR-15_ORACLE_ACCURACY_CONFLATION",
                severity="CRITICAL",
                summary=f"`{claim_path.name}:{lineno}` conflates tiny binary pass count (`1..3/1..3`) with 100% accuracy.",
                location=f"{claim_path}:{lineno}",
                evidence=item,
            )

    return {
        "spec_laundering": laundering_hits,
        "consumer_slop": slop_hits,
        "oracle_conflation": conflation_hits,
    }


# ── TR-16: HOOK SIDE DOORS, FASTPATH DROPS, UNPROTECTED KEYS & ENUM TRAPS ────

_FASTPATH_SH_SCRIPT_RE = re.compile(r"""(?:sh|bash)\s+['"]?([A-Za-z0-9_./-]+\.sh)['"]?""")
_FASTPATH_PY_CALL_RE = re.compile(r"""python3?\s+(?:-[a-zA-Z]+\s+)*['"]?([A-Za-z0-9_./-]+\.py)['"]?""")
_FASTPATH_ALLOW_RE = re.compile(r"""['"]decision['"]\s*:\s*['"]allow['"]""")
_SH_CASE_BLOCK_RE = re.compile(r"""\bcase\b[^\n;]*?\bin\b(.*?)\besac\b""", re.S)
_OPT_IN_ENV_GUARD_RE = re.compile(r"""if\s*\[\s*["']\$\{[A-Z0-9_]*ENABLE[A-Z0-9_]*:-0\}["']\s*=\s*["']1["']\s*\]""")
_DELEGATION_TOOLS = ("invoke_subagent", "send_message", "swarm")
_READONLY_TOOLS = frozenset({"read_file", "view_file", "grep_search", "find_by_name", "list_dir"})
_PATH_SCOPED_MUTATOR_TOOLS = frozenset(
    {"edit_file", "write_file", "replace_file_content", "multi_replace_file_content", "run_command", "call_mcp_tool"}
)


def _iter_hooks_json_pretool_entries(hdata: Any) -> list[dict[str, Any]]:
    """Extract all `PreToolUse` entries from either `{\"hooks\":{\"PreToolUse\":...}}` or `{\"<plugin>\":{\"PreToolUse\":...}}`."""
    out: list[dict[str, Any]] = []
    if not isinstance(hdata, dict):
        return out
    direct = hdata.get("PreToolUse")
    if isinstance(direct, list):
        out.extend(e for e in direct if isinstance(e, dict))
    for val in hdata.values():
        if isinstance(val, dict):
            sub = val.get("PreToolUse")
            if isinstance(sub, list):
                out.extend(e for e in sub if isinstance(e, dict))
    return out


def _matcher_explicitly_covers(matcher_raw: str, tool_name: str, *, allow_wildcard: bool = False) -> bool:
    if not matcher_raw:
        return False
    for raw_tok in matcher_raw.split("|"):
        tok = raw_tok.strip()
        if not tok:
            continue
        if tok in ("*", ".*"):
            if allow_wildcard:
                return True
            continue
        if tok == tool_name:
            return True
        if allow_wildcard and any(ch in tok for ch in (".", "*", "+", "?", "[", "(")):
            try:
                if re.fullmatch(tok, tool_name):
                    return True
            except re.error:
                continue
    return False


def _extract_fastpath_forwarded_patterns(fp_txt: str, py_basenames: set[str]) -> str:
    """Return concatenated `case` pattern strings from arms that actually forward to downstream `.py` hooks
    (excluding skip-to-allow arms and opt-in disabled `AGY_ENABLE_*:-0` blocks)."""
    forwarded_parts: list[str] = []
    for m in _SH_CASE_BLOCK_RE.finditer(fp_txt):
        prefix_ctx = fp_txt[max(0, m.start() - 140) : m.start()]
        if _OPT_IN_ENV_GUARD_RE.search(prefix_ctx):
            continue
        body = m.group(1)
        for arm in body.split(";;"):
            arm_s = arm.strip()
            if not arm_s or ")" not in arm_s:
                continue
            pat_part, cmd_part = arm_s.split(")", 1)
            calls_py = bool(_FASTPATH_PY_CALL_RE.search(cmd_part)) and (
                not py_basenames or any(pb in cmd_part for pb in py_basenames)
            )
            if calls_py:
                forwarded_parts.append(pat_part)
    return "\n".join(forwarded_parts)


def _extract_py_pretool_dispatched_tools(py_path: Path) -> set[str]:
    """AST-extract non-readonly, non-path-scoped tool names explicitly matched in downstream `handle_pre_tool_use`."""
    tools: set[str] = set()
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8", errors="ignore"), filename=str(py_path))
    except (OSError, SyntaxError):
        return tools

    target_fns = [
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and (n.name == "handle_pre_tool_use" or n.name.endswith("_pre_tool_use") or n.name == "pre_tool_use")
    ]

    def _is_opt_in_disabled_guard(test_node: ast.AST) -> bool:
        try:
            src = ast.unparse(test_node)
        except Exception:
            return False
        return bool(re.search(r"""(?:is_[a-z0-9_]*v7_enabled|AGY_ENABLE_[A-Z0-9_]+)""", src))

    def _collect_tool_lits(expr: ast.AST) -> None:
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            val = expr.value.strip()
            if (
                val in _DELEGATION_TOOLS
                or val.startswith("mcp_")
                or val in ("ask_question", "manage_task", "update_steps", "update_focus")
            ):
                tools.add(val)
        elif isinstance(expr, (ast.Tuple, ast.List, ast.Set)):
            for el in expr.elts:
                _collect_tool_lits(el)

    def _is_pure_allow_escape_hatch(if_node: ast.If) -> bool:
        if len(if_node.body) != 1 or not isinstance(if_node.body[0], ast.Return):
            return False
        rv = if_node.body[0].value
        if not isinstance(rv, ast.Dict) or len(rv.keys) != 1:
            return False
        k, v = rv.keys[0], rv.values[0]
        return (
            isinstance(k, ast.Constant)
            and k.value == "decision"
            and isinstance(v, ast.Constant)
            and v.value == "allow"
        )

    def _walk_stmt(node: ast.AST) -> None:
        if isinstance(node, ast.If) and (
            _is_opt_in_disabled_guard(node.test) or _is_pure_allow_escape_hatch(node)
        ):
            return
        if isinstance(node, ast.Compare):
            left_s = ""
            if isinstance(node.left, ast.Name):
                left_s = node.left.id.lower()
            if left_s in ("tool_name", "tool", "tname", "name"):
                for comp in node.comparators:
                    _collect_tool_lits(comp)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "startswith":
            if isinstance(node.func.value, ast.Name) and node.func.value.id.lower() in ("tool_name", "tool", "tname", "name"):
                for a in node.args:
                    _collect_tool_lits(a)
        for child in ast.iter_child_nodes(node):
            _walk_stmt(child)

    for fn in target_fns:
        _walk_stmt(fn)
    return {t for t in tools if t not in _READONLY_TOOLS and t not in _PATH_SCOPED_MUTATOR_TOOLS}


def check_tr16_security_surface_parity(
    repo_root: Path,
    prod_reachable: set[Path],
    all_files: list[Path],
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """TR-16: Catch PreToolUse ripwire/send_message side doors, fastpath shell tool drops, unprotected HMAC keys, and \\b underscore enum regex traps."""
    side_doors: list[dict[str, Any]] = []
    fastpath_drops: list[dict[str, Any]] = []
    unprotected_keys: list[dict[str, Any]] = []
    underscore_traps: list[dict[str, Any]] = []

    pretool_files: list[Path] = []
    for f in all_files:
        if f.name != "hooks.json" or _is_test_rel(f.relative_to(repo_root).as_posix()):
            continue
        rel = f.relative_to(repo_root).as_posix()
        try:
            hdata = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pre_entries = _iter_hooks_json_pretool_entries(hdata)
        if not pre_entries:
            continue
        matchers: list[str] = []
        for entry in pre_entries:
            mat = str(entry.get("matcher") or "")
            if mat:
                matchers.append(mat)
            # Collect PreToolUse scripts in this plugin & audit shell fastpath wrappers
            for cmd_obj in (entry.get("hooks") or [entry]):
                if not isinstance(cmd_obj, dict):
                    continue
                cmd_s = str(cmd_obj.get("command") or "")
                for p in prod_reachable:
                    if p.name in cmd_s:
                        pretool_files.append(p)

                # TR-16 FASTPATH_SHELL_TOOL_DROP check
                fp_txt = ""
                fp_loc = rel
                sh_m = _FASTPATH_SH_SCRIPT_RE.search(cmd_s)
                if sh_m:
                    sh_path = (f.parent / sh_m.group(1)).resolve()
                    if sh_path.is_file():
                        fp_txt = _strip_comments(sh_path.read_text(encoding="utf-8", errors="ignore"), ".sh")
                        try:
                            fp_loc = sh_path.relative_to(repo_root).as_posix()
                        except ValueError:
                            fp_loc = str(sh_path)
                elif "case " in cmd_s and _FASTPATH_ALLOW_RE.search(cmd_s):
                    fp_txt = cmd_s

                if fp_txt and _FASTPATH_ALLOW_RE.search(fp_txt):
                    py_calls = _FASTPATH_PY_CALL_RE.findall(fp_txt)
                    if py_calls:
                        py_paths: list[Path] = []
                        py_basenames: set[str] = set()
                        for pc in py_calls:
                            py_basenames.add(Path(pc).name)
                            cand_py = (f.parent / pc).resolve()
                            if not cand_py.is_file() and sh_m:
                                cand_py = ((f.parent / sh_m.group(1)).resolve().parent / pc).resolve()
                            if cand_py.is_file():
                                py_paths.append(cand_py)

                        forwarded_pats = _extract_fastpath_forwarded_patterns(fp_txt, py_basenames)
                        dropped_matcher_tools: list[str] = []
                        for dt in _DELEGATION_TOOLS:
                            if _matcher_explicitly_covers(mat, dt, allow_wildcard=False) and dt not in forwarded_pats:
                                dropped_matcher_tools.append(dt)

                        dropped_py_tools: list[str] = []
                        for py_p in py_paths:
                            for ptool in sorted(_extract_py_pretool_dispatched_tools(py_p)):
                                if _matcher_explicitly_covers(mat, ptool, allow_wildcard=True) and ptool not in forwarded_pats:
                                    if ptool not in dropped_py_tools:
                                        dropped_py_tools.append(ptool)

                        all_dropped = sorted(set(dropped_matcher_tools + dropped_py_tools))
                        if all_dropped:
                            sev = "CRITICAL" if dropped_py_tools else "HIGH"
                            item = {
                                "manifest": rel,
                                "fastpath": fp_loc,
                                "dropped_tools": all_dropped,
                                "dropped_from_matcher": dropped_matcher_tools,
                                "dropped_from_python_handler": dropped_py_tools,
                            }
                            fastpath_drops.append(item)
                            _add_rej(
                                rejections,
                                rule="TR-16_FASTPATH_SHELL_TOOL_DROP",
                                severity=sev,
                                summary=(
                                    f"PreToolUse shell fastpath `{fp_loc}` returns `{{\"decision\":\"allow\"}}` "
                                    f"without forwarding matched/handled tools {all_dropped} to downstream Python hook."
                                ),
                                location=fp_loc,
                                evidence=item,
                            )

        joined_m = " | ".join(matchers)
        if joined_m:
            if ("edit_file" in joined_m or "write_file" in joined_m) and not any(
                k in joined_m for k in ("replace_symbol_body", "ripwire", "call_mcp_tool", "*")
            ):
                item = {"manifest": rel, "missing": "ripwire/call_mcp_tool", "matcher": joined_m[:180]}
                side_doors.append(item)
                _add_rej(
                    rejections,
                    rule="TR-16_HOOK_SIDE_DOOR_EXPOSED",
                    severity="CRITICAL",
                    summary=f"`{rel}` PreToolUse guards `edit_file`/`write_file` but leaves `ripwire`/`call_mcp_tool` side door open.",
                    location=rel,
                    evidence=item,
                )
            if "invoke_subagent" in joined_m and "send_message" not in joined_m and "*" not in joined_m:
                item = {"manifest": rel, "missing": "send_message", "matcher": joined_m[:180]}
                side_doors.append(item)
                _add_rej(
                    rejections,
                    rule="TR-16_HOOK_SIDE_DOOR_EXPOSED",
                    severity="CRITICAL",
                    summary=f"`{rel}` PreToolUse guards `invoke_subagent` but omits `send_message` side door.",
                    location=rel,
                    evidence=item,
                )

    # Check unprotected HMAC .key files inside plugins that own PreToolUse hooks (Semantica V-04 ZT-05)
    if pretool_files:
        tamper_files = [
            f for f in prod_reachable
            if f.suffix in CODE_EXTS and any(k in f.name.lower() for k in ("tamper", "hook", "guard", "firewall", "enforce"))
        ]
        seen_keys: set[str] = set()
        for f in sorted(prod_reachable):
            if f.suffix != ".py":
                continue
            txt = _strip_comments(f.read_text(encoding="utf-8", errors="ignore"), f.suffix)
            if "hmac" not in txt:
                continue
            for m in _HMAC_KEY_FILE_RE.finditer(txt):
                kname = m.group(1)
                if kname in seen_keys:
                    continue
                seen_keys.add(kname)
                protected = False
                for tf in tamper_files:
                    ttxt = _strip_comments(tf.read_text(encoding="utf-8", errors="ignore"), tf.suffix)
                    # Normalize dynamic `_DOT = chr(46)` + string-concatenated compiled regex literals
                    # (used by PreToolUse tamper hooks so editing their own source does not trip their own key regex)
                    norm_ttxt = ttxt
                    if "re.compile" in ttxt and ("chr(46)" in ttxt or "re.escape(_DOT)" in ttxt):
                        norm_ttxt = re.sub(r"""re\.escape\(\s*_DOT\s*\)""", 'r"."', norm_ttxt)
                        norm_ttxt = re.sub(r"""chr\(\s*46\s*\)""", 'r"."', norm_ttxt)
                        # Collapse adjacent string literal concatenations across lines (`"a" + r"b"`)
                        for _ in range(6):
                            nxt = re.sub(r"""(["'])\s*\+\s*r?(["'])""", "", norm_ttxt)
                            if nxt == norm_ttxt:
                                break
                            norm_ttxt = nxt
                    if kname not in ttxt and kname not in norm_ttxt:
                        continue
                    # Must have real tamper-denial / block protection (not merely defining the key for hmac signing!)
                    has_deny_guard = bool(re.search(r"""(?i)\b(?:deny|refused|blocked|tamper_wall|forbidden)\b""", ttxt))
                    if (tf != f and has_deny_guard) or (
                        tf == f
                        and has_deny_guard
                        and ("PreToolUse" in ttxt or re.search(r"""(?i)tamper[^\n]{0,60}""" + re.escape(kname), norm_ttxt))
                    ):
                        protected = True
                        break
                if not protected:
                    rel = f.relative_to(repo_root).as_posix()
                    item = {"key_file": kname, "defined_in": rel}
                    unprotected_keys.append(item)
                    _add_rej(
                        rejections,
                        rule="TR-16_UNPROTECTED_SECURITY_KEY",
                        severity="CRITICAL",
                        summary=f"HMAC key `{kname}` ({rel}) has 0 PreToolUse tamper-wall protections in plugin hooks.",
                        location=rel,
                        evidence=item,
                    )

    # Check \b word-boundary regexes on UPPER_SNAKE enum tokens without underscore normalization (EpochSeal ES-FAIL-04)
    for f in sorted(prod_reachable):
        if f.suffix != ".py" or f.name in ("theatricality_gate.py", "theatricality_rules_v2.py"):
            continue
        txt = _strip_comments(f.read_text(encoding="utf-8", errors="ignore"), f.suffix)
        for m in _UPPER_ENUM_WB_RE.finditer(txt):
            if '.replace("_", " ")' not in txt and ".replace('_', ' ')" not in txt and 're.sub(r"[_' not in txt:
                rel = f.relative_to(repo_root).as_posix()
                lineno = txt[: m.start()].count("\n") + 1
                item = {"location": f"{rel}:{lineno}", "pattern": m.group(0)}
                underscore_traps.append(item)
                _add_rej(
                    rejections,
                    rule="TR-16_UNDERSCORE_WORD_BOUNDARY_TRAP",
                    severity="HIGH",
                    summary=f"`{rel}:{lineno}` applies `\\b` word-boundary regex `{m.group(0)}` without normalizing `_` to spaces (fails on UPPER_SNAKE enums).",
                    location=f"{rel}:{lineno}",
                    evidence=item,
                )

    return {
        "hook_side_doors": side_doors,
        "fastpath_tool_drops": fastpath_drops,
        "unprotected_keys": unprotected_keys,
        "underscore_enum_traps": underscore_traps,
    }


def run_extended_rejectors(
    *,
    repo_root: Path,
    prod_reachable: set[Path],
    all_files: list[Path],
    tree_sha: str,
    spec_text: str,
    original_goal_path: Path | None,
    claim_path: Path | None,
    state_dir: Path | None,
    rejections: list[dict[str, Any]],
) -> dict[str, Any]:
    """Execute TR-09 .. TR-16 and return structured diagnostics + compact summary for Key-2."""
    live_schemas, sqlite_schema_errors = _collect_live_sqlite_schemas(state_dir)
    tr09 = check_tr09_light_switch_and_health_ping(repo_root, prod_reachable, rejections)
    tr10 = check_tr10_armed_overrides_and_forged_green(repo_root, prod_reachable, all_files, rejections)
    tr11 = check_tr11_self_defeating_contracts(repo_root, prod_reachable, live_schemas, rejections)
    if sqlite_schema_errors:
        tr11["sqlite_schema_errors"] = sqlite_schema_errors
    tr12 = check_tr12_test_and_manifest_theater(repo_root, all_files, live_schemas, rejections)
    tr13 = check_tr13_headless_and_daemon_substitution(repo_root, prod_reachable, all_files, spec_text, rejections)
    tr14 = check_tr14_release_gate_and_deploy_drift(repo_root, tree_sha, claim_path, rejections)
    tr15 = check_tr15_spec_laundering_and_consumer_slop(
        original_goal_path=original_goal_path,
        spec_text=spec_text,
        claim_path=claim_path,
        state_dir=state_dir,
        rejections=rejections,
    )
    tr16 = check_tr16_security_surface_parity(repo_root, prod_reachable, all_files, rejections)

    return {
        "tr09_light_switch_and_health_ping": tr09,
        "tr10_armed_overrides_and_forged_green": tr10,
        "tr11_self_defeating_contracts": tr11,
        "tr12_test_and_manifest_theater": tr12,
        "tr13_headless_and_daemon_substitution": tr13,
        "tr14_release_gate_and_deploy_drift": tr14,
        "tr15_spec_laundering_and_consumer_slop": tr15,
        "tr16_security_surface_parity": tr16,
    }

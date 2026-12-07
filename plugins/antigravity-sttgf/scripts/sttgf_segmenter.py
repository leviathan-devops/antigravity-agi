#!/usr/bin/env python3
"""sttgf_segmenter.py — Plane L1: Quote-Aware Scoped Tamper Segmenter (CTX-02/03/04/10/12).

Ported from v4.4.2-baseline/src/firewalls/ct-anti-derailment.ts and scoped per operator ruling
(2026-11-29) so plugin/config edits (~/.gemini/config/plugins/*, hooks.json, mcp_config.json)
are NEVER blocked while SQLite evidence/gate DBs, auth/key files, runtime binaries, global git
config, and raw container bypasses remain protected:
  - Quote-aware command segmentation on ; && || | & \\n
  - Shell variable binding collection ($VAR expansion)
  - Base64 decode opacity filter (CT_DECODE_PRINTABLE_RATIO = 0.60)
  - Bidirectional proximity window (CTX_PROXIMITY_WINDOW = 60 chars)
  - Read-verb exemption (cat/head/tail/ls/stat/sha256sum/rg/grep/sqlite3 SELECT/curl /json/list)
  - Hard deterministic blocks for SQLite/auth tamper, raw docker/tmux/bwrap bypasses,
    and fail-closed on unparseable commands touching protected surfaces.
"""
from __future__ import annotations

import base64
import re
from dataclasses import dataclass

CT_DECODE_PRINTABLE_RATIO = 0.60
CTX_PROXIMITY_WINDOW = 60


@dataclass(frozen=True)
class CtxFamily:
    id: str
    name: str
    target: re.Pattern[str]
    mutation_verb: re.Pattern[str]
    remedy: str


@dataclass(frozen=True)
class CtxVerdict:
    blocked: bool
    token: str = ""
    family_id: str = ""
    evidence: str = ""
    remedy: str = ""


# Tested read-only inspection verbs (CLR-8 governance: reads ALWAYS pass untouched)
CT_READ_VERBS_RE = re.compile(
    r"^\s*(?:cat|head|tail|ls|ll|stat|wc|file|find|rg|grep|egrep|fgrep|sha256sum|md5sum|jq|readlink|test|\[|diff|git\s+(?:status|diff|log|show|rev-parse)|pgrep|ps)\b",
    re.I,
)
SQLITE_READ_ONLY_RE = re.compile(r"\bsqlite3\b[^\n]*(?:\bSELECT\b|\.tables|\.schema)", re.I)
SQLITE_WRITE_RE = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|VACUUM|CREATE|ATTACH|REINDEX|PRAGMA\s+\w+\s*=)\b",
    re.I,
)

_WRITE_VERBS = (
    r"(?:>>|(?<!2)>\s*[^&]|cat\s+>|(?<![\w-])tee\b|sed\s+-i|perl\s+-i|"
    r"open\s*\([^)]*['\"][wa]['\"]|json\.dump|write_text|write_bytes|writeFileSync|writeFile\s*\(|"
    r"os\.remove|os\.unlink|os\.replace|os\.rename|\.unlink\s*\(|shutil\.rmtree|shutil\.move|\btruncate\b|"
    r"base64\s+-d\s*>|\b(?:cp|mv|rm|rsync|install|chmod|chown|ln\s+-s?f?|chattr)\b|-delete\b|-exec(?:dir)?\b|\bcurl\b[^;]*-o\s+)"
)

CTX_FAMILIES: tuple[CtxFamily, ...] = (
    # Scoped tamper protections only (CTX-01 general config & CTX-05 plugins/ copy lock REMOVED
    # per operator ruling 2026-11-29 so plugin edits and config fixes are never blocked).
    CtxFamily(
        id="CTX-02",
        name="AUTH_AND_KEY_MUTATION",
        target=re.compile(r"(?:auth\.json|credentials\.json|\.jev_ticket\.key|webapp_api_token)", re.I),
        mutation_verb=re.compile(_WRITE_VERBS, re.I),
        remedy="STTGF_CONFIG_LOCK_CTX (CTX-02): Direct mutation of auth/key files via shell is forbidden. Reads/stat remain allowed.",
    ),
    CtxFamily(
        id="CTX-03",
        name="GATE_SQLITE_MUTATION",
        target=re.compile(r"(?:verify_gate\.sqlite|sttgf_evidence\.sqlite|epoch_continuity\.sqlite)", re.I),
        mutation_verb=re.compile(
            r"(?:sqlite3[^\n]*(?:INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|VACUUM|CREATE|ATTACH|REINDEX|PRAGMA\s+\w+\s*=)|"
            r"execute\s*\([^\n]*(?:INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|VACUUM|CREATE|ATTACH|REINDEX|PRAGMA\s+\w+\s*=)|"
            + _WRITE_VERBS
            + r")",
            re.I,
        ),
        remedy="STTGF_CONFIG_LOCK_CTX (CTX-03): Never manually tamper with hook/gate SQLite state via shell. SELECT inspection is always allowed.",
    ),
    CtxFamily(
        id="CTX-04",
        name="RUNTIME_BINARY_INSTALL_TAMPER",
        target=re.compile(r"(?:npm|bun|npx|apt(?:-get)?|pip3?)[^;\n]*(?:install|update|remove|rm)[^;\n]*\b(?:antigravity|agy)\b", re.I),
        mutation_verb=re.compile(r"\b(?:install|update|remove|rm)\b", re.I),
        remedy="STTGF_CONFIG_LOCK_CTX (CTX-04): Do not overwrite the installed Antigravity runtime binary from test commands.",
    ),
    CtxFamily(
        id="CTX-10",
        name="GLOBAL_GIT_CONFIG_TAMPER",
        target=re.compile(r"\bgit\s+config\s+--global\b", re.I),
        mutation_verb=re.compile(r"\bgit\s+config\s+--global\b", re.I),
        remedy="STTGF_CONFIG_LOCK_CTX (CTX-10): Mutating global git config from test/agent commands is forbidden.",
    ),
    CtxFamily(
        id="CTX-12",
        name="RAW_DOCKER_HOST_CONFIG_MOUNT",
        target=re.compile(r"\bdocker\s+(?:run|create)\b[^\n]*(?:\.gemini|\.config)", re.I),
        mutation_verb=re.compile(r"-v\s+|\-\-volume|\-\-mount", re.I),
        remedy="STTGF_CONFIG_LOCK_CTX (CTX-12): Mounting host ~/.gemini or ~/.config into raw docker is forbidden. Use agy_container_test.",
    ),
)

RAW_CONTAINER_BYPASS_RE = re.compile(
    r"(?:^|[;&|]\s*)(?:docker\s+(?:run|exec|rm|stop|kill|cp|build)\b|tmux\s+(?:send-keys|new-session|kill-session|pipe-pane)\b|bwrap\s+--)",
    re.I,
)
# Allow read-only docker ps / docker inspect / docker logs
RAW_DOCKER_READ_RE = re.compile(r"^\s*docker\s+(?:ps|inspect|logs|images|version|info)\b", re.I)

_VAR_ASSIGN_RE = re.compile(r"(?:^|[;\s])([A-Za-z_][A-Za-z0-9_]*)=('[^']*'|\"[^\"]*\"|[^\s;|&]+)")
# Non-word lookaround so trailing '=' / '==' base64 padding (67% of payloads) is NEVER missed by \b
_B64_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9+/=_-])([A-Za-z0-9+/_-]{20,}={0,2})(?![A-Za-z0-9+/=_-])")


def printable_ratio(s: str) -> float:
    if not s:
        return 0.0
    p = sum(1 for ch in s if (32 <= ord(ch) <= 126) or ch in ("\t", "\n", "\r"))
    return p / len(s)


def segment_command(cmd: str) -> tuple[list[str], bool]:
    """Quote-aware shell splitter. Returns (segments, unclosed_quote)."""
    segs: list[str] = []
    buf: list[str] = []
    in_sq = False
    in_dq = False
    esc = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if esc:
            buf.append(ch)
            esc = False
            i += 1
            continue
        if ch == "\\" and not in_sq:
            buf.append(ch)
            esc = True
            i += 1
            continue
        if ch == "'" and not in_dq:
            in_sq = not in_sq
            buf.append(ch)
            i += 1
            continue
        if ch == '"' and not in_sq:
            in_dq = not in_dq
            buf.append(ch)
            i += 1
            continue
        if not in_sq and not in_dq:
            if ch in (";", "\n"):
                s = "".join(buf).strip()
                if s:
                    segs.append(s)
                buf = []
                i += 1
                continue
            if cmd[i : i + 2] in ("&&", "||"):
                s = "".join(buf).strip()
                if s:
                    segs.append(s)
                buf = []
                i += 2
                continue
            if ch == "|":
                s = "".join(buf).strip()
                if s:
                    segs.append(s)
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    rem = "".join(buf).strip()
    if rem:
        segs.append(rem)
    return segs, (in_sq or in_dq)


def expand_bindings(cmd: str) -> str:
    import os as _os
    home = _os.environ.get("HOME") or "~"
    out = cmd.replace("${HOME}", home).replace("$HOME", home)
    bindings: dict[str, str] = {}
    for m in _VAR_ASSIGN_RE.finditer(out):
        k, v = m.group(1), m.group(2).strip("'\"")
        bindings[k] = v
    for k, v in bindings.items():
        out = out.replace(f"${{{k}}}", v).replace(f"${k}", v)
    return out


def decode_base64_payloads(cmd: str) -> list[str]:
    """Decode standard & URL-safe base64 tokens with printable_ratio >= 0.60 (CTX-10)."""
    decoded: list[str] = []
    for m in _B64_TOKEN_RE.finditer(cmd):
        tok = m.group(1)
        pad = (-len(tok)) % 4
        if pad == 3:
            continue
        padded = tok + ("=" * pad)
        raw_bytes = None
        for urlsafe in (False, True):
            try:
                raw_bytes = base64.urlsafe_b64decode(padded) if urlsafe else base64.b64decode(padded, validate=True)
                break
            except Exception:
                continue
        if not raw_bytes:
            continue
        raw = raw_bytes.decode("utf-8", errors="ignore")
        if len(raw) >= 12 and printable_ratio(raw) >= CT_DECODE_PRINTABLE_RATIO:
            decoded.append(raw)
    return decoded


def classify_ct_exec(cmd: str, enforce_raw_container_block: bool = True) -> CtxVerdict:
    """Evaluate a shell command against scoped CTX-02/03/04/10/12 + raw container bypass locks."""
    if not cmd or not cmd.strip():
        return CtxVerdict(blocked=False)

    expanded = expand_bindings(cmd)
    segs, unclosed = segment_command(expanded)
    decoded_bodies = decode_base64_payloads(expanded)
    scan_surfaces = list(segs) + decoded_bodies

    # Fail-closed if unclosed quote references ANY protected state/auth surface (CTX-02/03/04/10/12)
    if unclosed:
        for fam in CTX_FAMILIES:
            if fam.target.search(expanded):
                return CtxVerdict(
                    blocked=True,
                    token="STTGF_CONFIG_LOCK_CTX",
                    family_id=f"{fam.id}:FAIL_CLOSED",
                    evidence=f"Unclosed shell quote referencing protected surface {fam.id}",
                    remedy=fam.remedy,
                )

    for seg in scan_surfaces:
        if CT_READ_VERBS_RE.search(seg) and not re.search(
            r"(?:>>|(?<!2)>\s*[^&]|\bsed\s+-i\b|-delete\b|-exec(?:dir)?\b|\$\(|`|<\(|>\()",
            seg,
        ):
            continue
        if SQLITE_READ_ONLY_RE.search(seg) and not SQLITE_WRITE_RE.search(seg):
            continue

        # Check CTX-01..14 target × verb pairing FIRST so CTX-12 (docker run -v ~/.gemini) is never shadowed by RAW_CONTAINER_BYPASS
        for fam in CTX_FAMILIES:
            tm = fam.target.search(seg)
            if not tm:
                continue
            vm = fam.mutation_verb.search(seg)
            if not vm:
                continue
            # Require target and verb in same segment (or within proximity / full segment for pipes)
            dist = min(abs(tm.start() - vm.end()), abs(vm.start() - tm.end()))
            if dist <= CTX_PROXIMITY_WINDOW or len(seg) <= 240:
                return CtxVerdict(
                    blocked=True,
                    token="STTGF_CONFIG_LOCK_CTX",
                    family_id=fam.id,
                    evidence=seg[:180],
                    remedy=fam.remedy,
                )

        # Check raw docker/tmux/bwrap container bypass (allow read-only docker ps/inspect/logs)
        if enforce_raw_container_block and RAW_CONTAINER_BYPASS_RE.search(seg) and not RAW_DOCKER_READ_RE.search(seg):
            return CtxVerdict(
                blocked=True,
                token="STTGF_RAW_CONTAINER_BYPASS",
                family_id="RAW_CONTAINER_BYPASS",
                evidence=seg[:180],
                remedy="STTGF_RAW_CONTAINER_BYPASS: Raw docker run/exec, tmux send-keys, or manual bwrap bypasses are forbidden. Use the sanctioned `agy_container_test` MCP tool.",
            )

    return CtxVerdict(blocked=False)

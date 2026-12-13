#!/usr/bin/env python3
"""role_gate.py — L0 Data & Capture Plane for Antigravity LASME + System One Hook Kernel.

Zero decision logic. Strictly read-only normalization and source discrimination:
  1. RoleGateReader: Fail-closed reader of transcript.jsonl / transcript_full.jsonl.
     ONLY `source == "MODEL"` and `type == "PLANNER_RESPONSE"` pass.
     USER_INPUT, SYSTEM, and unknown roles are dropped and counted (`non_assistant_drops`).
  2. extract_clean_user_requests: Extracts verbatim operator USER_INPUT texts while
     filtering out harness-injected stream-interruption error strings and <CONTEXT_SUMMARY>.
  3. SpanTagger: Masks fenced ```...``` and inline `...` code spans before splitting prose
     and thinking into tagged spans (S001..), capped at 16,000 chars.
  4. CodeStructureStripper: Real Python `ast` + JS/TS/Rust/Go/Shell lexical scanner that
     preserves 1:1 line numbers and separates executable code from comments, docstrings,
     string/regex literals, and @abstractmethod / ABC / Protocol blocks.
  5. WarheadCardRegistry: Validates and loads static JSON WarheadCards (WarheadCard.v1).
"""
from __future__ import annotations
import sys

import ast
import io
import json
import os
import re
import tokenize
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_TRANSCRIPT_TAIL_BYTES = 196 * 1024
MAX_SPAN_TOTAL_CHARS = 16_000
MAX_WARHEAD_BODY_CHARS = 900

_SYSTEM_INJECTED_USER_PREFIXES = (
    "Error: The stream was interrupted",
    "The stream was interrupted",
    "<CONTEXT_SUMMARY>",
    "[SNAPCOMPACT RECOVERY BUNDLE",
    "[SENIOR-ENGINEER PRE-ACTION PROTOCOL",
    "[MECHANICAL VERIFICATION GATE",
    "[STOP REVIEW CASCADE",
    "[STOP PHASE-2 MANDATORY",
    "[HYDRA PRIMARY SESSION HEAD",
    "[EXACT_MODEL_WORKER",
)


@dataclass(frozen=True)
class ModelTurnSlice:
    step_idx: int
    thinking: str
    content: str
    tool_calls: list[dict[str, Any]]
    non_assistant_drops: int
    schema_drift: bool = False
    error_token: str = ""


@dataclass(frozen=True)
class TaggedSpan:
    id: str
    plane: str  # "thinking" | "prose"
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class StrippedLine:
    lineno: int
    raw: str
    code_only: str
    in_comment: bool
    in_string: bool
    in_abstract: bool
    ast_degraded: bool = False


@dataclass(frozen=True)
class WarheadCard:
    id: str
    domain: str
    max_chars: int
    cooldown_turns: int
    trigger_family_ids: tuple[str, ...]
    system_one_gate: str
    body: str
    source_path: str = ""


def _read_tail_lines(path: Path, max_bytes: int = MAX_TRANSCRIPT_TAIL_BYTES) -> list[str]:
    if not path.exists() or not path.is_file():
        return []
    size = path.stat().st_size
    with path.open("rb") as fh:
        if size > max_bytes:
            fh.seek(size - max_bytes)
            fh.readline()  # discard partial first line
        raw = fh.read().decode("utf-8", errors="replace")
    return [ln for ln in raw.splitlines() if ln.strip()]


def resolve_transcript_path(payload: dict[str, Any] | None) -> str:
    """Resolve transcript.jsonl even when headed `agy` CLI omits `transcriptPath` on PreToolUse."""
    if not isinstance(payload, dict):
        return ""
    raw = str(payload.get("transcriptPath") or "").strip()
    if raw and Path(raw).is_file():
        return raw
    conv_id = str(payload.get("conversationId") or "").strip()
    if conv_id:
        env_root = (os.environ.get("PARAGON_BRAIN_ROOT") or os.environ.get("AGY_BRAIN_ROOT") or "").strip()
        roots: list[Path] = []
        if env_root:
            roots.append(Path(env_root).expanduser())
        roots.extend(
            [
                Path.home() / ".gemini" / "antigravity-cli" / "brain",
                Path.home() / ".gemini" / "antigravity" / "brain",
            ]
        )
        for root in roots:
            cand = root / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
            if cand.is_file():
                return str(cand)
    return raw


def _read_specific_full_line(
    transcript_path: Path,
    step_idx: int,
    step_type: str | None = None,
) -> dict[str, Any] | None:
    """When transcript.jsonl truncated a field, look up the matching step_index in transcript_full.jsonl."""
    full_path = transcript_path.with_name("transcript_full.jsonl")
    if not full_path.exists():
        return None
    idx_tok_a = f'"step_index":{step_idx}'
    idx_tok_b = f'"step_index": {step_idx}'
    for line in reversed(_read_tail_lines(full_path, max_bytes=2 * 1024 * 1024)):
        if idx_tok_a not in line and idx_tok_b not in line:
            continue
        if step_type and f'"{step_type}"' not in line:
            continue
        try:
            obj = json.loads(line)
        except Exception as _exc:
            sys.stderr.write(f"[role_gate] _read_specific_full_line: {type(_exc).__name__}: {_exc}\n")
            continue
        if obj.get("step_index") == step_idx:
            return obj
    return None


def read_latest_model_turn(transcript_path: str | Path) -> ModelTurnSlice:
    """Fail-closed RoleGateReader over transcript.jsonl.

    ONLY entries with `source == "MODEL"` and `type == "PLANNER_RESPONSE"` pass.
    Every non-MODEL entry inspected increments `non_assistant_drops`.
    """
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return ModelTurnSlice(
            step_idx=-1,
            thinking="",
            content="",
            tool_calls=[],
            non_assistant_drops=0,
            schema_drift=False,
            error_token="ROLEGATE_EMPTY",
        )

    lines = _read_tail_lines(p)
    if not lines:
        return ModelTurnSlice(
            step_idx=-1,
            thinking="",
            content="",
            tool_calls=[],
            non_assistant_drops=0,
            schema_drift=False,
            error_token="ROLEGATE_EMPTY",
        )

    drops = 0
    schema_drift = False
    chosen: dict[str, Any] | None = None

    for line in reversed(lines):
        try:
            obj = json.loads(line)
        except Exception:
            drops += 1
            continue
        if not isinstance(obj, dict):
            drops += 1
            continue

        src = obj.get("source")
        typ = obj.get("type")
        if src is None or typ is None:
            schema_drift = True
            drops += 1
            continue

        # Strict fail-closed RoleGate check
        if str(src) != "MODEL" or str(typ) != "PLANNER_RESPONSE":
            drops += 1
            continue

        chosen = obj
        break

    if chosen is None:
        return ModelTurnSlice(
            step_idx=-1,
            thinking="",
            content="",
            tool_calls=[],
            non_assistant_drops=drops,
            schema_drift=schema_drift,
            error_token="ROLEGATE_SCHEMA_DRIFT" if schema_drift else "ROLEGATE_EMPTY",
        )

    step_idx = int(chosen.get("step_index") or -1)
    trunc = chosen.get("truncated_fields") or []
    if isinstance(trunc, list) and any(f in trunc for f in ("content", "thinking")) and step_idx >= 0:
        full_obj = _read_specific_full_line(p, step_idx)
        if full_obj and str(full_obj.get("source")) == "MODEL" and str(full_obj.get("type")) == "PLANNER_RESPONSE":
            chosen = full_obj

    thinking = str(chosen.get("thinking") or "")
    content = str(chosen.get("content") or "")
    tcalls = chosen.get("tool_calls")
    if not isinstance(tcalls, list):
        tcalls = []

    return ModelTurnSlice(
        step_idx=step_idx,
        thinking=thinking,
        content=content,
        tool_calls=[tc for tc in tcalls if isinstance(tc, dict)],
        non_assistant_drops=drops,
        schema_drift=schema_drift,
        error_token="",
    )


def _extract_user_input_text(p: Path, obj: dict[str, Any], max_chars_each: int = 0) -> str:
    step_idx = int(obj.get("step_index") or -1)
    trunc = obj.get("truncated_fields") or []
    if isinstance(trunc, list) and "content" in trunc and step_idx >= 0:
        full_obj = _read_specific_full_line(p, step_idx, "USER_INPUT")
        if isinstance(full_obj, dict) and full_obj.get("content"):
            obj = full_obj
    raw = str(obj.get("content") or "")
    m = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw)
    txt = (m.group(1) if m else raw).strip()
    txt = re.sub(r"\s+", " ", txt)
    if not txt or any(txt.startswith(pfx) for pfx in _SYSTEM_INJECTED_USER_PREFIXES):
        return ""
    return txt if max_chars_each <= 0 else txt[:max_chars_each]


def extract_clean_user_requests(
    transcript_path: str | Path,
    limit: int = 2,
    max_chars_each: int = 950,
) -> list[dict[str, Any]]:
    """Extract newest real operator USER_INPUT requests, dereferencing transcript_full.jsonl on truncated prompts."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return []
    found: list[dict[str, Any]] = []
    try:
        lines = _read_tail_lines(p, max_bytes=768 * 1024)
        for line in lines:
            if '"USER_INPUT"' not in line:
                continue
            try:
                obj = json.loads(line)
            except Exception as _exc:
                sys.stderr.write(f"[role_gate] extract_clean_user_requests: {type(_exc).__name__}: {_exc}\n")
                continue
            if obj.get("type") != "USER_INPUT":
                continue
            txt = _extract_user_input_text(p, obj, max_chars_each=max_chars_each)
            if not txt:
                continue
            found.append(
                {
                    "step": int(obj.get("step_index") or -1),
                    "ts": str(obj.get("created_at") or ""),
                    "text": txt,
                }
            )
        if len(found) < limit and p.stat().st_size > 768 * 1024:
            found = []
            with p.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"USER_INPUT"' not in line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception as _exc:
                        sys.stderr.write(f"[role_gate] extract_clean_user_requests: {type(_exc).__name__}: {_exc}\n")
                        continue
                    if obj.get("type") != "USER_INPUT":
                        continue
                    txt = _extract_user_input_text(p, obj, max_chars_each=max_chars_each)
                    if not txt:
                        continue
                    found.append(
                        {
                            "step": int(obj.get("step_index") or -1),
                            "ts": str(obj.get("created_at") or ""),
                            "text": txt,
                        }
                    )
    except Exception:
        return []
    return found[-limit:]


def extract_logical_user_turns(
    transcript_path: str | Path,
    max_turns: int = 3,
    max_chars_each: int = 0,
) -> list[dict[str, Any]]:
    """Group consecutive queued USER_INPUT events (with no completed assistant reply between them)
    into logical operator turns [T-(k-1) .. T], paired with `assistant_before` for 3-turn FSM evaluation."""
    p = Path(transcript_path) if transcript_path else None
    if not p or not p.exists():
        return []
    turns: list[dict[str, Any]] = []
    last_assistant_reply = ""
    pending_msgs: list[str] = []
    pending_first_step = -1
    pending_last_step = -1
    pending_ts = ""
    pending_assistant_before = ""
    try:
        lines = _read_tail_lines(p, max_bytes=1024 * 1024)
        for line in lines:
            if '"USER_INPUT"' not in line and '"PLANNER_RESPONSE"' not in line:
                continue
            try:
                obj = json.loads(line)
            except Exception as _exc:
                sys.stderr.write(f"[role_gate] extract_logical_user_turns: {type(_exc).__name__}: {_exc}\n")
                continue
            typ = obj.get("type")
            if typ == "USER_INPUT":
                txt = _extract_user_input_text(p, obj, max_chars_each=max_chars_each)
                if not txt:
                    continue
                step = int(obj.get("step_index") or -1)
                if not pending_msgs:
                    pending_first_step = step
                    pending_assistant_before = last_assistant_reply
                pending_msgs.append(txt)
                pending_last_step = step
                pending_ts = str(obj.get("created_at") or "")
            elif typ == "PLANNER_RESPONSE" and str(obj.get("source") or "") == "MODEL":
                content = str(obj.get("content") or "").strip()
                tcalls = obj.get("tool_calls")
                is_final_reply = bool(content) and not (isinstance(tcalls, list) and len(tcalls) > 0)
                if pending_msgs and is_final_reply:
                    joined = "\n".join(pending_msgs)
                    if max_chars_each > 0:
                        joined = joined[:max_chars_each]
                    turns.append(
                        {
                            "step": pending_last_step,
                            "first_step": pending_first_step,
                            "ts": pending_ts,
                            "text": joined,
                            "message_count": len(pending_msgs),
                            "assistant_before": pending_assistant_before[-1200:],
                        }
                    )
                    pending_msgs = []
                if content:
                    last_assistant_reply = content
        if pending_msgs:
            joined = "\n".join(pending_msgs)
            if max_chars_each > 0:
                joined = joined[:max_chars_each]
            turns.append(
                {
                    "step": pending_last_step,
                    "first_step": pending_first_step,
                    "ts": pending_ts,
                    "text": joined,
                    "message_count": len(pending_msgs),
                    "assistant_before": pending_assistant_before[-1200:],
                }
            )
    except Exception:
        return []
    if not turns:
        raw_reqs = extract_clean_user_requests(p, limit=max_turns, max_chars_each=max_chars_each)
        return [
            {
                "step": r["step"],
                "first_step": r["step"],
                "ts": r["ts"],
                "text": r["text"],
                "message_count": 1,
                "assistant_before": "",
            }
            for r in raw_reqs
        ]
    return turns[-max_turns:]


_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```", re.M)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


def _mask_code_preserve_len(text: str) -> str:
    """Replace fenced and inline code spans with spaces so prose matchers never fire on quoted code."""
    masked = _FENCED_CODE_RE.sub(lambda m: " " * len(m.group(0)), text)
    masked = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), masked)
    return masked


def tag_spans(thinking: str, content: str, max_total_chars: int = MAX_SPAN_TOTAL_CHARS) -> tuple[list[TaggedSpan], bool]:
    """Split thinking + content into S001.. TaggedSpans with code masked and total cap enforced."""
    spans: list[TaggedSpan] = []
    clipped = False
    total_chars = 0
    counter = 0

    for plane, raw_text in (("thinking", thinking or ""), ("prose", content or "")):
        if not raw_text.strip():
            continue
        masked = _mask_code_preserve_len(raw_text)
        cursor = 0
        for part in _SENTENCE_SPLIT_RE.split(masked):
            seg = part.strip()
            if not seg or len(seg) < 6:
                continue
            idx = masked.find(seg, cursor)
            if idx < 0:
                idx = cursor
            end = idx + len(seg)
            cursor = end
            if total_chars + len(seg) > max_total_chars:
                remain = max_total_chars - total_chars
                if remain >= 24:
                    counter += 1
                    spans.append(
                        TaggedSpan(
                            id=f"S{counter:03d}",
                            plane=plane,
                            start=idx,
                            end=idx + remain,
                            text=seg[:remain],
                        )
                    )
                clipped = True
                return spans, clipped
            counter += 1
            spans.append(TaggedSpan(id=f"S{counter:03d}", plane=plane, start=idx, end=end, text=seg))
            total_chars += len(seg)

    return spans, clipped


def _python_abstract_lines(source: str) -> tuple[set[int], set[int], bool]:
    """Return (abstract_lines, docstring_lines, ast_degraded) via Python AST."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set(), set(), True

    abstract_lines: set[int] = set()
    docstring_lines: set[int] = set()

    def _collect_docstring(node: ast.AST) -> None:
        body = getattr(node, "body", None)
        if isinstance(body, list) and body:
            first = body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                s = getattr(first, "lineno", 0)
                e = getattr(first, "end_lineno", s)
                for ln in range(s, e + 1):
                    docstring_lines.add(ln)

    _collect_docstring(tree)
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            _collect_docstring(node)

        if isinstance(node, ast.ClassDef):
            base_names = set()
            for b in node.bases:
                if isinstance(b, ast.Name):
                    base_names.add(b.id)
                elif isinstance(b, ast.Attribute):
                    base_names.add(b.attr)
            if base_names & {"ABC", "ABCMeta", "Protocol"}:
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        s = getattr(sub, "lineno", 0)
                        e = getattr(sub, "end_lineno", s)
                        for ln in range(s, e + 1):
                            abstract_lines.add(ln)

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                dec_name = dec.id if isinstance(dec, ast.Name) else (dec.attr if isinstance(dec, ast.Attribute) else "")
                if dec_name in ("abstractmethod", "overload"):
                    s = getattr(node, "lineno", 0)
                    e = getattr(node, "end_lineno", s)
                    for ln in range(s, e + 1):
                        abstract_lines.add(ln)

    return abstract_lines, docstring_lines, False


def _strip_python(source: str) -> list[StrippedLine]:
    raw_lines = source.splitlines()
    abstract_lines, docstring_lines, ast_degraded = _python_abstract_lines(source)
    code_buf: dict[int, list[str]] = {i + 1: [] for i in range(len(raw_lines))}
    comment_lines: set[int] = set()
    string_only_lines: set[int] = set(docstring_lines)

    tok_degraded = False
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
        for tok in tokens:
            t_type = tok.type
            s_line, _ = tok.start
            e_line, _ = tok.end
            if t_type == tokenize.COMMENT:
                comment_lines.add(s_line)
                continue
            if t_type == tokenize.STRING:
                for ln in range(s_line, e_line + 1):
                    string_only_lines.add(ln)
                # Keep a placeholder token so `throw/raise` structure stays intact without raw string contents
                if s_line in code_buf:
                    code_buf[s_line].append('""')
                continue
            if t_type in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER, tokenize.ENCODING):
                continue
            if s_line in code_buf:
                code_buf[s_line].append(tok.string)
    except (tokenize.TokenError, IndentationError):
        tok_degraded = True

    out: list[StrippedLine] = []
    for idx, raw in enumerate(raw_lines, start=1):
        if tok_degraded:
            # Lexical fallback preserving line numbers
            stripped = re.sub(r"#.*$", "", raw)
            in_comment = bool(raw.strip().startswith("#"))
            in_string = idx in string_only_lines
            code_only = "" if (in_comment or idx in docstring_lines) else stripped
        else:
            joined = " ".join(code_buf[idx]).strip()
            in_comment = idx in comment_lines and not joined
            in_string = idx in string_only_lines and (not joined or joined == '""')
            code_only = "" if idx in docstring_lines else joined
        out.append(
            StrippedLine(
                lineno=idx,
                raw=raw,
                code_only=code_only,
                in_comment=in_comment,
                in_string=in_string,
                in_abstract=idx in abstract_lines,
                ast_degraded=(ast_degraded or tok_degraded),
            )
        )
    return out


def _strip_c_style(source: str) -> list[StrippedLine]:
    """Lexical comment/string stripper for JS/TS/TSX/Rust/Go/C/Java/JSONC preserving 1:1 line numbers."""
    raw_lines = source.splitlines()
    out: list[StrippedLine] = []
    in_block_comment = False
    in_template = False

    for idx, raw in enumerate(raw_lines, start=1):
        i = 0
        n = len(raw)
        buf: list[str] = []
        had_comment = in_block_comment
        had_string = in_template
        quote: str | None = None

        while i < n:
            ch = raw[i]
            nxt = raw[i + 1] if i + 1 < n else ""

            if in_block_comment:
                had_comment = True
                if ch == "*" and nxt == "/":
                    in_block_comment = False
                    i += 2
                    continue
                i += 1
                continue

            if in_template:
                had_string = True
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == "`":
                    in_template = False
                    buf.append('""')
                i += 1
                continue

            if quote is not None:
                had_string = True
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == quote:
                    quote = None
                    buf.append('""')
                i += 1
                continue

            if ch == "/" and nxt == "/":
                had_comment = True
                break
            if ch == "/" and nxt == "*":
                had_comment = True
                in_block_comment = True
                i += 2
                continue
            if ch in ("'", '"'):
                quote = ch
                i += 1
                continue
            if ch == "`":
                in_template = True
                i += 1
                continue

            buf.append(ch)
            i += 1

        code_only = "".join(buf).strip()
        is_abstract = bool(re.match(r"^\s*(?:abstract\s+|interface\s+|type\s+)", raw))
        out.append(
            StrippedLine(
                lineno=idx,
                raw=raw,
                code_only=code_only,
                in_comment=(had_comment and not code_only),
                in_string=(had_string and not code_only),
                in_abstract=is_abstract,
                ast_degraded=False,
            )
        )
    return out


def _strip_shell(source: str) -> list[StrippedLine]:
    out: list[StrippedLine] = []
    for idx, raw in enumerate(source.splitlines(), start=1):
        trimmed = raw.strip()
        if trimmed.startswith("#"):
            out.append(StrippedLine(idx, raw, "", True, False, False, False))
            continue
        # Remove trailing unquoted # comment
        code_only = re.sub(r"(?<!\$)\s+#.*$", "", raw).strip()
        out.append(StrippedLine(idx, raw, code_only, False, False, False, False))
    return out


def strip_code_structure(source: str, ext: str) -> list[StrippedLine]:
    """Strip comments, docstrings, strings, and abstract blocks while preserving 1:1 line numbers."""
    e = (ext or "").lower()
    if e == ".py":
        return _strip_python(source)
    if e in (".sh", ".bash", ".toml", ".yaml", ".yml"):
        return _strip_shell(source)
    return _strip_c_style(source)


def load_warhead_cards(warheads_dir: str | Path) -> tuple[list[WarheadCard], list[str]]:
    """Validate and load static JSON WarheadCards (WarheadCard.v1). Invalid cards skipped with error tokens."""
    d = Path(warheads_dir)
    cards: list[WarheadCard] = []
    errors: list[str] = []
    if not d.exists() or not d.is_dir():
        return cards, errors

    for f in sorted(d.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"WARHEAD_CARD_INVALID:{f.name}:json:{exc}")
            continue
        if not isinstance(data, dict) or data.get("schema") != "WarheadCard.v1":
            errors.append(f"WARHEAD_CARD_INVALID:{f.name}:bad_schema")
            continue
        cid = str(data.get("id") or "").strip()
        domain = str(data.get("domain") or "").strip()
        body = str(data.get("body") or "").strip()
        max_chars = int(data.get("maxChars") or MAX_WARHEAD_BODY_CHARS)
        cooldown = int(data.get("cooldownTurns") or 6)
        fams = data.get("triggerFamilyIds")
        gate = str(data.get("systemOneGate") or "WARHEAD_RELEVANCE").strip()
        if not cid or not domain or not body or not isinstance(fams, list) or not fams:
            errors.append(f"WARHEAD_CARD_INVALID:{f.name}:missing_fields")
            continue
        if max_chars > MAX_WARHEAD_BODY_CHARS or len(body) > max_chars:
            errors.append(f"WARHEAD_CARD_INVALID:{f.name}:exceeds_max_chars")
            continue
        cards.append(
            WarheadCard(
                id=cid,
                domain=domain,
                max_chars=max_chars,
                cooldown_turns=max(1, cooldown),
                trigger_family_ids=tuple(str(x) for x in fams),
                system_one_gate=gate,
                body=body,
                source_path=str(f),
            )
        )
    return cards, errors

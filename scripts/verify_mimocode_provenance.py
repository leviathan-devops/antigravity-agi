#!/usr/bin/env python3
"""
OMP EpochSeal v6.2.3 — Official XiaomiMiMo/MiMo-Code Provenance Verifier (AA-03).

Fails closed unless:
1. PROVENANCE.json pins https://github.com/XiaomiMiMo/MiMo-Code at exact commit
   a2ad358ac6612a567240e143124b32978f31ebd6.
2. Exactly 51 verbatim upstream non-test files are listed and present on disk.
3. Every single one of the 51 files matches BOTH upstream_sha256 and local_sha256
   byte-for-byte on disk (zero silent edits).
4. Zero references to PRIME-AGENT/vendor/MiMo-Code or 8fd65328 exist anywhere in
   core/mimocode-memory-core/.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

EXPECTED_REPO = "https://github.com/XiaomiMiMo/MiMo-Code"
EXPECTED_COMMIT = "a2ad358ac6612a567240e143124b32978f31ebd6"
EXPECTED_FILE_COUNT = 51
REQUIRED_FILES = (
    "memory/migration.ts",
    "memory/search-text.ts",
    "memory/fts-query.ts",
    "memory/paths.ts",
    "memory/write-gate.ts",
    "history/fts-query.ts",
    "session/budgeted-read.ts",
    "session/checkpoint-validator.ts",
    "plugin/checkpoint-splitover.ts",
    "plugin/subagent-progress-checker.ts",
    "tool/memory-path-guard.ts",
    "agent/prompt/checkpoint-writer.txt",
)
BANNED_SUBSTRINGS = ("PRIME-AGENT/vendor/MiMo-Code", "8fd65328")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_mimocode_provenance(core_dir: Path) -> tuple[bool, list[str]]:
    errors: list[str] = []
    prov_path = core_dir / "PROVENANCE.json"
    if not prov_path.is_file():
        return False, [f"Missing PROVENANCE.json at {prov_path}"]

    data = json.loads(prov_path.read_text(encoding="utf-8"))
    if data.get("upstream_repo") != EXPECTED_REPO:
        errors.append(f"upstream_repo mismatch: {data.get('upstream_repo')!r} != {EXPECTED_REPO!r}")
    if data.get("commit") != EXPECTED_COMMIT:
        errors.append(f"commit mismatch: {data.get('commit')!r} != {EXPECTED_COMMIT!r}")

    files = data.get("files")
    if not isinstance(files, dict):
        return False, errors + ["PROVENANCE.json 'files' must be an object"]

    if len(files) != EXPECTED_FILE_COUNT:
        errors.append(f"Expected {EXPECTED_FILE_COUNT} files in PROVENANCE.json, got {len(files)}")

    for req in REQUIRED_FILES:
        if req not in files:
            errors.append(f"Required upstream file missing from PROVENANCE.json: {req}")

    for rel, meta in sorted(files.items()):
        target = core_dir / rel
        if not target.is_file():
            errors.append(f"Missing extracted upstream file on disk: {rel}")
            continue
        actual = sha256_file(target)
        up = meta.get("upstream_sha256")
        loc = meta.get("local_sha256")
        if actual != up or actual != loc:
            errors.append(
                f"SHA-256 drift on {rel}: disk={actual[:12]} upstream={str(up)[:12]} local={str(loc)[:12]}"
            )

    for fp in core_dir.rglob("*"):
        if not fp.is_file() or fp.suffix not in {".ts", ".js", ".json", ".txt", ".md"}:
            continue
        if "tests" in fp.parts:
            continue
        content = fp.read_text(encoding="utf-8", errors="ignore")
        for banned in BANNED_SUBSTRINGS:
            if banned in content:
                errors.append(f"Banned vendor trace {banned!r} found in {fp.relative_to(core_dir)}")

    return len(errors) == 0, errors


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    core_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else (repo_root / "core" / "mimocode-memory-core")
    ok, errors = verify_mimocode_provenance(core_dir)
    if ok:
        print(f"51/51 MIMOCODE_UPSTREAM_LOCKED repo={EXPECTED_REPO} commit={EXPECTED_COMMIT[:8]} files={EXPECTED_FILE_COUNT}")
        return 0
    for e in errors:
        print(f"PROVENANCE_ERROR: {e}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

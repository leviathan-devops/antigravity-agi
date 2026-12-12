#!/usr/bin/env python3
"""L0 Public-Release Gate for antigravity-agi.

Hard-fails (exit 2) if ANY file in the repository contains:
  - Personal host paths or usernames (/home/leviathan, JARVIS_WORKSPACE, Shared_Workspace, leviathan)
  - Personal emails or operator PII (cryptoforex, [AGY-OPERATOR-MODEL])
  - Hardcoded personal project names (plutus, pinebox)
  - Banned vendor references (claude, anthropic) outside explicit ban-enforcement code
  - Secrets or credentials (sk-, ghp_, AIza, Bearer <token>, PRIVATE KEY, auth.json, *.key)
  - Populated databases (*.sqlite, *.db) or bytecode (__pycache__, *.pyc)
  - Unexpanded literal `"~/...` in Python/Node executable paths where Path()/fs won't expand ~
  - Broken Python/Shell syntax, drifted MiMo-Code 51/51 provenance, or Lock-1 cross-plugin imports.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("HOST_USER_PATH", re.compile(r"/home/leviathan", re.I)),
    ("PERSONAL_WORKSPACE", re.compile(r"\b(?:JARVIS_WORKSPACE|Shared_Workspace)\b")),
    ("PERSONAL_HANDLE", re.compile(r"\bleviathan\b", re.I)),
    ("PERSONAL_EMAIL", re.compile(r"cryptoforex[0-9a-z._+-]*@", re.I)),
    ("PERSONAL_PROJECT_PLUTUS", re.compile(r"plutus", re.I)),
    ("PERSONAL_PROJECT_PINEBOX", re.compile(r"pinebox", re.I)),
    ("CLAUDE_BANNED", re.compile(r"\b(?:claude|anthropic)\b", re.I)),
    ("SECRET_SK", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("SECRET_GH", re.compile(r"\bgh[opsu]_[A-Za-z0-9_]{20,}\b")),
    ("SECRET_GOOGLE_KEY", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("SECRET_PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]

# Files explicitly permitted to mention banned token strings strictly to ENFORCE the ban
BAN_ENFORCER_ALLOWLIST = {
    "scripts/audit_public_release.py",
    "systemone/systemone_api_proxy.py",
    "tests/test_systemone_api_proxy.py",
    "tests/test_brains_and_doctor.py",
    "install.sh",
}

# Only README / AGENT_BOOTSTRAP / LICENSE may mention the public GitHub org owner URL (`github.com/leviathan-devops/antigravity-agi`)
PUBLIC_REPO_URL_ALLOWLIST = {
    "README.md",
    "AGENT_BOOTSTRAP.md",
    "install.sh",
}

FORBIDDEN_FILE_EXTS = {".sqlite", ".sqlite-wal", ".sqlite-shm", ".db", ".db-wal", ".db-shm", ".pyc", ".pyo", ".key"}
FORBIDDEN_FILE_NAMES = {"auth.json", "credentials.json", ".env", "tdai-identity.json", "webapp_api_token"}

TEXT_EXTS = {
    ".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".sh", ".md", ".json", ".jsonc", ".jsonl", ".sha256",
    ".yml", ".yaml", ".txt", ".html", ".css", ".toml", ".tmpl", ".c", ".h", ".example",
}


def main() -> int:
    violations: list[str] = []
    tilde_warnings: list[str] = []

    for fp in sorted(REPO.rglob("*")):
        if ".git" in fp.parts:
            continue
        rel = str(fp.relative_to(REPO)).replace("\\", "/")
        if fp.is_dir():
            if fp.name in {"__pycache__", "node_modules", ".pytest_cache"}:
                violations.append(f"FORBIDDEN_DIR: {rel}")
            continue

        if fp.suffix.lower() in FORBIDDEN_FILE_EXTS or fp.name in FORBIDDEN_FILE_NAMES or ".bak" in fp.name.lower():
            violations.append(f"FORBIDDEN_FILE: {rel}")
            continue

        # Also enforce zero personal/banned tokens inside relative file & directory names
        for code, pat in FORBIDDEN_PATTERNS:
            if code in {"HOST_USER_PATH", "PERSONAL_WORKSPACE", "PERSONAL_HANDLE", "PERSONAL_EMAIL", "PERSONAL_PROJECT_PLUTUS", "PERSONAL_PROJECT_PINEBOX", "CLAUDE_BANNED"}:
                if pat.search(rel):
                    violations.append(f"FORBIDDEN_FILENAME({code}): {rel}")

        if fp.suffix.lower() not in TEXT_EXTS and fp.parent.name != "bin" and fp.name != "computer":
            continue

        try:
            txt = fp.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        # Exempt public GitHub clone URL in README/AGENT_BOOTSTRAP/install.sh while still banning raw /home/leviathan etc.
        scan_txt = txt
        if rel in PUBLIC_REPO_URL_ALLOWLIST:
            scan_txt = re.sub(r"https://github\.com/leviathan-devops/antigravity-agi(?:\.git)?", "<PUBLIC_REPO_URL>", scan_txt, flags=re.I)

        for code, pat in FORBIDDEN_PATTERNS:
            if code in {"CLAUDE_BANNED", "HOST_USER_PATH", "PERSONAL_WORKSPACE", "PERSONAL_HANDLE", "PERSONAL_EMAIL", "PERSONAL_PROJECT_PLUTUS", "PERSONAL_PROJECT_PINEBOX", "SECRET_PRIVATE_KEY"} and rel in BAN_ENFORCER_ALLOWLIST:
                if rel == "scripts/audit_public_release.py":
                    continue
                if code == "CLAUDE_BANNED" and rel in {"systemone/systemone_api_proxy.py", "tests/test_systemone_api_proxy.py", "tests/test_brains_and_doctor.py", "install.sh"}:
                    continue
            # Preserve upstream 51/51 verbatim MiMo-Code files
            if "plugins/epochseal-continuity/mimocode-memory-core/" in rel and fp.name not in {"sqlite-driver.ts", "hydrogen-paragon-writer.ts", "epoch-memory-cli.ts"}:
                if code == "CLAUDE_BANNED":
                    continue
            m = pat.search(scan_txt)
            if m:
                ln_no = scan_txt[: m.start()].count("\n") + 1
                violations.append(f"{code}: {rel}:{ln_no} -> {m.group(0)!r}")

        if txt.startswith("#!~/"):
            violations.append(f"INVALID_TILDE_SHEBANG: {rel}:1 -> {txt.splitlines()[0][:80]}")

        # Check for unexpanded Path("~/...") or open("~/...") in Python or literal "~/..." in Node/TS code
        if fp.suffix == ".py" and rel != "scripts/audit_public_release.py":
            for m in re.finditer(r'Path\s*\(\s*["\']~/', txt):
                # Only warn if .expanduser() is not on the same line
                line_start = txt.rfind("\n", 0, m.start()) + 1
                line_end = txt.find("\n", m.end())
                line = txt[line_start : (line_end if line_end != -1 else len(txt))]
                if "expanduser" not in line:
                    ln_no = txt[: m.start()].count("\n") + 1
                    tilde_warnings.append(f"PY_UNEXPANDED_TILDE: {rel}:{ln_no} -> {line.strip()[:100]}")
        elif fp.suffix in {".js", ".mjs", ".ts"} and "mimocode-memory-core/" not in rel:
            for m in re.finditer(r'(?:readFileSync|writeFileSync|existsSync|mkdirSync|resolve|join|pathToFileURL)\s*\([^)]*["\']~/', txt):
                ln_no = txt[: m.start()].count("\n") + 1
                tilde_warnings.append(f"JS_UNEXPANDED_TILDE: {rel}:{ln_no} -> {m.group(0)[:100]}")
            if fp.suffix == ".mjs":
                for m in re.finditer(r'(?:=|\|\|)\s*["\']~/', txt):
                    ln_no = txt[: m.start()].count("\n") + 1
                    tilde_warnings.append(f"JS_ASSIGN_UNEXPANDED_TILDE: {rel}:{ln_no} -> {m.group(0)[:100]}")

        # Syntax check Python (AST-only, zero __pycache__ creation), JS/MJS (`node --check`), & Bash
        if fp.suffix == ".py":
            try:
                ast.parse(txt, filename=rel)
            except SyntaxError as exc:
                violations.append(f"PY_SYNTAX_ERROR: {rel}:{exc.lineno}: {exc.msg}")
        elif fp.suffix in {".js", ".mjs"} and "mimocode-memory-core/" not in rel:
            res = subprocess.run(["node", "--check", str(fp)], capture_output=True, text=True)
            if res.returncode != 0:
                violations.append(f"JS_SYNTAX_ERROR: {rel}: {(res.stderr or res.stdout).strip()[:160]}")
        elif fp.suffix == ".sh":
            res = subprocess.run(["bash", "-n", str(fp)], capture_output=True, text=True)
            if res.returncode != 0:
                violations.append(f"SH_SYNTAX_ERROR: {rel}: {res.stderr.strip()[:120]}")

    # Check 51/51 MiMo-Code upstream provenance
    prov_cli = REPO / "scripts" / "verify_mimocode_provenance.py"
    mc_dir = REPO / "plugins" / "epochseal-continuity" / "mimocode-memory-core"
    if prov_cli.is_file() and mc_dir.is_dir():
        pr = subprocess.run(["python3", str(prov_cli), str(mc_dir)], capture_output=True, text=True)
        if pr.returncode != 0:
            violations.append(f"MIMOCODE_PROVENANCE_FAIL: {pr.stdout.strip()} {pr.stderr.strip()}")
    else:
        violations.append("MIMOCODE_PROVENANCE_SCRIPT_OR_DIR_MISSING")

    # Check Lock-1 standalone plugin isolation on hook plugins
    val_cli = REPO / "tools" / "agy-container-test" / "validate_standalone_plugin.py"
    if val_cli.is_file():
        for pname, extra in [
            ("epochseal-continuity", ["--forbid-prefix", "tdai_"]),
            ("tencentdb-memory", ["--forbid-prefix", "epochseal_"]),
            ("antigravity-swe-core", []),
            ("antigravity-sttgf", []),
            ("semantica-common-sense", []),
        ]:
            pdir = REPO / "plugins" / pname
            if pdir.is_dir():
                vr = subprocess.run(
                    ["python3", str(val_cli), "--plugin-dir", str(pdir), "--plugin-name", pname, *extra],
                    capture_output=True, text=True,
                )
                if vr.returncode != 0:
                    violations.append(f"LOCK1_ISOLATION_FAIL({pname}): {(vr.stdout + vr.stderr).strip()[:180]}")

    ok = len(violations) == 0 and len(tilde_warnings) == 0
    print(json.dumps({
        "ok": ok,
        "verdict": "PUBLIC_RELEASE_AUDIT_PASS" if ok else "PUBLIC_RELEASE_AUDIT_BLOCKED",
        "violation_count": len(violations),
        "tilde_warning_count": len(tilde_warnings),
        "violations": violations[:40],
        "tilde_warnings": tilde_warnings[:40],
    }, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())

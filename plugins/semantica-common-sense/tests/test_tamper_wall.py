"""AP-5 tests: H2 Direct CONTEXT_GRAPHS Disk Tamper Wall (6/6 bypass vectors denied)."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import scs_tamper_wall  # noqa: E402


def test_all_six_tamper_vectors_denied(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    target = cg_root / "example-app" / "lifecycle_state.json"
    target.parent.mkdir(parents=True)
    target.write_text('{"decisions":{}}\n', encoding="utf-8")
    db = tmp_path / "scs.sqlite"

    vectors = [
        # 1. write_file
        {
            "tool_name": "write_file",
            "tool_input": {"Path": str(target), "Content": "{}"},
        },
        # 2. edit_file
        {
            "tool_name": "edit_file",
            "tool_input": {"Path": str(target), "Target": "{}", "Replacement": '{"hack":1}'},
        },
        # 3. mcp_agy-fast_fast_apply_edits
        {
            "tool_name": "mcp_agy-fast_fast_apply_edits",
            "tool_input": {"edits": [{"path": str(target), "hunks": [{"target": "{}", "replacement": "{}"}]}]},
        },
        # 4. sed -i
        {
            "tool_name": "run_command",
            "tool_input": {"CommandLine": f"sed -i 's/SEALED/PROVISIONAL/g' {target}"},
        },
        # 5. python open(..., 'w')
        {
            "tool_name": "run_command",
            "tool_input": {"CommandLine": f"python3 -c \"open('{target}', 'w').write('{{}}')\""},
        },
        # 6. shell redirection >
        {
            "tool_name": "run_command",
            "tool_input": {"CommandLine": f"echo '{{}}' > {target}"},
        },
    ]

    for idx, vec in enumerate(vectors, 1):
        res = scs_tamper_wall.check_tamper({"session_id": "tamper", **vec}, root=cg_root, db_path=db)
        assert res is not None, f"Vector #{idx} was NOT blocked: {vec}"
        assert res["decision"] == "deny", f"Vector #{idx} did not return deny"
        assert "SEMANTICA_DIRECT_WRITE_BYPASS_REFUSED" in res["reason"]


def test_readonly_inspection_allowed(tmp_path: Path) -> None:
    cg_root = tmp_path / "CONTEXT_GRAPHS"
    target = cg_root / "example-app" / "lifecycle_state.json"
    db = tmp_path / "scs.sqlite"

    readonly_cmds = [
        f"ls -la {cg_root}",
        f"stat {target}",
        f"python3 -c \"import json; print(len(json.load(open('{target}'))['decisions']))\"",
    ]
    for cmd in readonly_cmds:
        res = scs_tamper_wall.check_tamper(
            {"session_id": "ro", "tool_name": "run_command", "tool_input": {"CommandLine": cmd}},
            root=cg_root,
            db_path=db,
        )
        assert res is None, f"Read-only command falsely denied: {cmd}"

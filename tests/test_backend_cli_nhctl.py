"""Kiểm thử Wave 2: CLI Agent-First `nhctl` (--json, Semantic Exit Codes, batch apply, map, schema)."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path

from app.cli.main import run_cli


def _run_nhctl_subprocess(db_path: Path, *args: str) -> tuple[int, dict]:
    cmd = [sys.executable, "-m", "app.cli", "--db", str(db_path), *args, "--json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    data = json.loads(proc.stdout)
    return proc.returncode, data


def _run_nhctl(db_path: Path, *args: str) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = run_cli(["--db", str(db_path), *args, "--json"])
    data = json.loads(buf.getvalue())
    return code, data


def test_nhctl_cli_end_to_end_and_exit_codes(tmp_path: Path) -> None:
    db_file = tmp_path / "cli_test.db"

    # 1. Smoke test subprocess thật cho entrypoint `python -m app.cli`, còn lại chạy in-process
    code, state = _run_nhctl_subprocess(db_file, "state", "show")
    assert code == 0 and state["schema_version"] == "1.0" and state["data"]["version"] == 1

    code, atom_map = _run_nhctl(db_file, "map")
    assert code == 0 and len(atom_map["data"]["atoms"]) >= 30

    code, schema_res = _run_nhctl(db_file, "schema", "set_attribute")
    assert code == 0 and "set_attribute" in schema_res["data"]["schemas"]

    # 2. Tạo provider + leg + key + client qua CLI
    code, prov = _run_nhctl(db_file, "provider", "add", "--name", "Prov A", "--base-url", "https://api.example.com")
    assert code == 0
    pid = prov["data"]["id"]

    code, leg = _run_nhctl(db_file, "leg", "add", "--provider", pid, "--model", "gpt-4o")
    assert code == 0
    lid = leg["data"]["id"]

    code, _ = _run_nhctl(db_file, "key", "add", "--leg", lid, "--secret", "sk-cli-secret-9999")
    assert code == 0

    # 3. 1-shot batch `draft apply --commit`
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(
        json.dumps({
            "ops": [
                {"tool": "add_leg", "args": {"template_id": "tpl-chuan", "leg_id": lid}},
                {"tool": "set_attribute", "args": {"leg_id": lid, "attribute": "max_context", "mode": 100000}},
            ],
            "simulate": [{"template_id": "tpl-chuan", "request_type": "TEXT_TOOL"}],
        }),
        encoding="utf-8",
    )
    code, applied = _run_nhctl(db_file, "draft", "apply", "-f", str(plan_file), "--commit")
    assert code == 0 and applied["data"]["committed"] is True and applied["data"]["version"] == 2

    # 4. Semantic Exit Codes: 3 (NotFound), 5 (Conflict), 6 (PermissionDenied)
    code_nf, _ = _run_nhctl(db_file, "draft", "validate", "--draft", "drf_missing")
    assert code_nf == 3

    code_cf, _ = _run_nhctl(db_file, "leg", "delete", "--id", lid)
    assert code_cf == 5  # Đang nằm trong tpl-chuan

    code_perm, _ = _run_nhctl(db_file, "--principal", "external_agent", "key", "reveal", "--id", "cred-x", "--confirm")
    assert code_perm == 6

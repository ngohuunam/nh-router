"""Unit tests for L4a_cli/cli_antigravity and leg --antigravity-json."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_runtime import main


def _run_cli(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, dict]:
    capsys.readouterr()
    rc = main(argv)
    out = capsys.readouterr().out.strip()
    return rc, json.loads(out)


def test_cli_leg_antigravity_json_and_sync_unsync_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    db = tmp_path / "cli_ag.db"
    data_dir = tmp_path / "data"
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data_dir))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-cli-ag-secret")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    init_database(db)
    with transaction(db) as tx:
        create_provider(
            tx,
            {
                "id": "p1", "name": "OpenAI", "prefix": "OA", "base_url": "https://api.openai.com/v1",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup", "extra": {"auth_optional": True},
            },
        )

    ag_cfg = json.dumps({"enabled": True, "alias": "gpt5", "display_name": "GPT 5", "roles": ["orchestrator", "executor"]})
    rc, add_env = _run_cli(
        ["--json", "leg", "add", "--id", "L-ag", "--provider", "p1", "--model", "gpt-5", "--antigravity-json", ag_cfg],
        capsys,
    )
    assert rc == 0
    assert add_env["data"]["leg"]["antigravity_config"]["enabled"] is True

    ide_p = tmp_path / "ide" / "settings.json"
    cli_p = tmp_path / "cli" / "settings.json"
    rc_sync, sync_env = _run_cli(
        [
            "--json", "antigravity", "sync",
            "--unlock-orchestrator",
            "--model-prefix", "[NH]",
            "--ide-settings-path", str(ide_p),
            "--cli-settings-path", str(cli_p),
            "--port", "8123",
        ],
        capsys,
    )
    assert rc_sync == 0
    sync_res = sync_env["data"]
    assert sync_res["settings_changed"] is True
    assert sync_res["settings"]["unlock_orchestrator"] is True
    assert "sk-client-" not in json.dumps(sync_res)
    assert json.loads(ide_p.read_text(encoding="utf-8"))["jetski.cloudCodeUrl"] == "http://127.0.0.1:8123"

    rc_st, st_env = _run_cli(["--json", "antigravity", "status", "--port", "8123"], capsys)
    assert rc_st == 0
    st_res = st_env["data"]
    assert st_res["exported_count"] == 1
    assert st_res["surfaces"]["ide"]["synced"] is True

    rc_un, un_env = _run_cli(["--json", "antigravity", "unsync", "--port", "8123"], capsys)
    assert rc_un == 0
    assert un_env["data"]["settings_changed"] is True
    assert "jetski.cloudCodeUrl" not in json.loads(ide_p.read_text(encoding="utf-8"))

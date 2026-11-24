"""Unit tests for L4a_cli/cli_runtime_core."""
from __future__ import annotations

import json
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app.atoms.L4a_cli.cli_runtime_core import (
    EXIT_AUTH,
    EXIT_NETWORK,
    EXIT_OK,
    EXIT_VALIDATION,
    CliCommandError,
    get_cli_context,
    is_json_mode,
    make_envelope,
    map_exception_to_exit,
    notify_daemon_reload,
    open_cli_db,
)


def test_cli_runtime_core_envelope_context_and_exit_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    env = make_envelope(True, "map", {"total": 1}, None, ["nhctl doctor --json"])
    assert env == {
        "ok": True,
        "command": "map",
        "data": {"total": 1},
        "error": None,
        "next_suggested_commands": ["nhctl doctor --json"],
    }
    monkeypatch.delenv("NH_OUTPUT", raising=False)
    assert is_json_mode(["map", "--json"]) is True
    assert is_json_mode(["map"]) is False

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "invalid_principal")
    with pytest.raises(CliCommandError) as exc_info:
        get_cli_context()
    assert exc_info.value.exit_code == EXIT_AUTH

    code, err_code, msg = map_exception_to_exit(ValueError("bad sk-1234567890abcdef1234567890"))
    assert code == EXIT_VALIDATION
    assert err_code == "VALIDATION_ERROR"
    assert "sk-1234567890abcdef1234567890" not in msg


def test_cli_runtime_core_open_db_and_notify_daemon_reload(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-runtime-core")
    with closing(open_cli_db(":memory:")) as conn:
        count = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        assert count >= 16

    seen_ports: list[int] = []
    real_client = httpx.Client

    def _fake_client(*args: object, **kwargs: object) -> httpx.Client:
        def _handler(req: httpx.Request) -> httpx.Response:
            seen_ports.append(req.url.port or 0)
            return httpx.Response(200, json={"ok": True})

        kwargs["transport"] = httpx.MockTransport(_handler)
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "daemon.json").write_text(json.dumps({"port": 19111}), encoding="utf-8")
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data_dir))
    monkeypatch.delenv("NH_ROUTER_PORT", raising=False)
    monkeypatch.setattr(httpx, "Client", _fake_client)

    res = notify_daemon_reload(daemon_token="tok")
    assert res == {"daemon_synced": True, "daemon_status": "online"}
    assert seen_ports == [19111]

    def _offline_client(*args: object, **kwargs: object) -> httpx.Client:
        def _err(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down", request=req)

        kwargs["transport"] = httpx.MockTransport(_err)
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _offline_client)
    off = notify_daemon_reload(port=19111, daemon_token="tok")
    assert off == {"daemon_synced": False, "daemon_status": "offline"}
    assert map_exception_to_exit(httpx.ConnectError("fail"))[0] == EXIT_NETWORK
    assert EXIT_OK == 0


def test_open_cli_ro_db_missing_and_existing(tmp_path: Path) -> None:
    from contextlib import closing
    from app.atoms.L4a_cli.cli_runtime_core import open_cli_db, open_cli_ro_db

    missing = tmp_path / "missing_ro.db"
    with closing(open_cli_ro_db(missing)) as rconn:
        assert rconn.execute("SELECT COUNT(*) FROM request_logs").fetchone()[0] == 0
    assert not missing.exists()

    existing = tmp_path / "real_ro.db"
    with closing(open_cli_db(existing)):
        pass
    with closing(open_cli_ro_db(existing)) as rconn2:
        assert rconn2.execute("PRAGMA query_only").fetchone()[0] == 1

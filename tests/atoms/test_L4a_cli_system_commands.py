"""Unit tests for L4a_cli/cli_system_commands."""
from __future__ import annotations

import argparse
from pathlib import Path

import httpx
import pytest

from app.atoms.L4a_cli.cli_runtime import EXIT_VALIDATION, run_cli
from app.atoms.L4a_cli.cli_runtime_core import CLI_ADMIN_CONTEXT, CliCommandError
from app.atoms.L4a_cli.cli_system_commands import _cmd_doctor, _cmd_map, _cmd_schema, _cmd_serve


def test_system_commands_map_schema_and_serve(monkeypatch: pytest.MonkeyPatch) -> None:
    ns = argparse.Namespace()
    res_map = _cmd_map(ns, CLI_ADMIN_CONTEXT)
    assert res_map.data["total"] >= 10
    assert any(a["atom"] == "cli_system_commands" for a in res_map.data["atoms"])

    parser = argparse.ArgumentParser(prog="nhctl")
    parser.add_argument("--json", action="store_true")
    res_schema = _cmd_schema(parser)
    assert res_schema.data["schema_version"] == "1.0"
    assert len(res_schema.data["skill_tools_22"]) == 22
    assert "--json" in res_schema.data["commands"]["options"]

    called: list[tuple[str, str, int, object]] = []
    import uvicorn

    monkeypatch.setattr(
        uvicorn,
        "run",
        lambda target, host="127.0.0.1", port=8000, **kw: called.append(
            (target, host, port, kw.get("proxy_headers"))
        ),
    )
    res_srv = _cmd_serve(argparse.Namespace(host="127.0.0.1", port=9321), CLI_ADMIN_CONTEXT)
    assert called == [("app.main:app", "127.0.0.1", 9321, False)]
    assert res_srv.data == {"target": "app.main:app", "host": "127.0.0.1", "port": 9321}


def test_system_commands_doctor_handles_missing_and_corrupt_db(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_file = tmp_path / "corrupt.db"
    db_file.write_bytes(b"not-a-sqlite-file")
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-sys-cmds")

    real_client = httpx.Client

    def _fake_client(*args: object, **kwargs: object) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("offline", request=req))
        )
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _fake_client)
    res = _cmd_doctor(argparse.Namespace(), CLI_ADMIN_CONTEXT)
    assert res.data["database"]["exists"] is True
    assert res.data["database"]["initialized"] is False
    assert res.data["daemon"]["status"] == "offline"
    assert res.data["aead"]["key_source"] == "env"


def test_m7_r2_doctor_reports_default_daemon_token_warning(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "doc.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-sys-cmds")
    monkeypatch.delenv("NH_ROUTER_DAEMON_TOKEN", raising=False)
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: real_client(
            transport=httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("offline", request=req)))
        ),
    )
    res_warn = _cmd_doctor(argparse.Namespace(), CLI_ADMIN_CONTEXT)
    assert res_warn.data["daemon"]["default_daemon_token_warning"] is True

    monkeypatch.setenv("NH_ROUTER_DAEMON_TOKEN", "custom-daemon-secret")
    res_ok = _cmd_doctor(argparse.Namespace(), CLI_ADMIN_CONTEXT)
    assert res_ok.data["daemon"]["default_daemon_token_warning"] is False
    assert "logging" in res_ok.data and "log_files" in res_ok.data["logging"]


def test_rem20_serve_validates_host_and_port_before_mutating_env(monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    import uvicorn

    called: list[tuple[str, str, int]] = []
    monkeypatch.setattr(
        uvicorn,
        "run",
        lambda target, host="127.0.0.1", port=8000, **_kw: called.append((target, host, port)),
    )
    monkeypatch.setenv("NH_ROUTER_HOST", "keep-host")
    monkeypatch.setenv("NH_ROUTER_PORT", "9999")

    for argv in (
        ["serve", "--port", "0", "--json"],
        ["serve", "--port", "70000", "--json"],
        ["serve", "--host", "", "--json"],
        ["serve", "--host", "   ", "--json"],
    ):
        assert run_cli(argv, emit=False)[0] == EXIT_VALIDATION

    with pytest.raises(CliCommandError) as exc_info:
        _cmd_serve(argparse.Namespace(host="127.0.0.1", port=True), CLI_ADMIN_CONTEXT)
    assert exc_info.value.exit_code == EXIT_VALIDATION
    assert called == []
    assert os.environ["NH_ROUTER_HOST"] == "keep-host"
    assert os.environ["NH_ROUTER_PORT"] == "9999"

    _cmd_serve(argparse.Namespace(host=" 127.0.0.1 ", port=1), CLI_ADMIN_CONTEXT)
    _cmd_serve(argparse.Namespace(host="127.0.0.1", port=65535), CLI_ADMIN_CONTEXT)
    assert called == [("app.main:app", "127.0.0.1", 1), ("app.main:app", "127.0.0.1", 65535)]
    assert os.environ["NH_ROUTER_HOST"] == "keep-host"
    assert os.environ["NH_ROUTER_PORT"] == "9999"


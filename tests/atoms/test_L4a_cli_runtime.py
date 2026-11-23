"""Unit tests for L4a_cli/cli_runtime (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app.atoms.L0_foundation.crypto_aead import CryptoError
from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError
from app.atoms.L0_foundation.ssrf_net_guard import SsrfBlockedError
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogConflictError,
    CatalogNotFoundError,
    CatalogValidationError,
)
from app.atoms.L1_persistence.sqlite_tx import SqliteTxError
from app.atoms.L4a_cli.cli_runtime import (
    CLI_ADMIN_CONTEXT,
    EXIT_AUTH,
    EXIT_CONFLICT,
    EXIT_INTERNAL,
    EXIT_NETWORK,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_VALIDATION,
    CliCommandError,
    CliResult,
    get_cli_context,
    is_json_mode,
    main,
    make_envelope,
    map_exception_to_exit,
    notify_daemon_reload,
    open_cli_db,
    register_cli_extension,
    run_cli,
)
from app.cli.__main__ import main as cli_entry_main


def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_file = tmp_path / "runtime_test.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-key-for-m3-runtime")
    monkeypatch.delenv("NH_OUTPUT", raising=False)
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    return db_file


def test_subprocess_help_smoke() -> None:
    res = subprocess.run(
        [sys.executable, "-m", "app.cli", "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=45,
    )
    assert res.returncode == 0
    assert "nhctl" in res.stdout
    for cmd in ("map", "schema", "doctor", "serve"):
        assert cmd in res.stdout


def test_cli_entrypoint_in_process_map(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _isolated_env(monkeypatch, tmp_path)
    code = cli_entry_main(["map", "--json"])
    assert code == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert set(payload.keys()) == {"ok", "command", "data", "error", "next_suggested_commands"}
    assert payload["ok"] is True
    assert payload["error"] is None


def test_json_mode_flag_positions_and_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_env(monkeypatch, tmp_path)
    assert is_json_mode(["--json", "map"]) is True
    assert is_json_mode(["map", "--json"]) is True
    assert is_json_mode(["map"]) is False

    code1, env1 = run_cli(["--json", "map"], emit=False)
    code2, env2 = run_cli(["map", "--json"], emit=False)
    assert code1 == EXIT_OK and code2 == EXIT_OK
    assert env1["ok"] is True and env2["ok"] is True
    assert env1["data"]["total"] >= 17

    monkeypatch.setenv("NH_OUTPUT", "json")
    assert is_json_mode(["map"]) is True
    code3, env3 = run_cli(["--bad-unknown-flag"], emit=False)
    assert code3 == EXIT_VALIDATION
    assert env3["ok"] is False
    assert env3["error"]["code"] == "INVALID_ARGS"


def test_invalid_args_returns_json_envelope_and_exit_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _isolated_env(monkeypatch, tmp_path)
    code, env = run_cli(["doctor", "--unknown-flag", "--json"], emit=True)
    assert code == EXIT_VALIDATION
    out = json.loads(capsys.readouterr().out)
    assert out == env
    assert set(out.keys()) == {"ok", "command", "data", "error", "next_suggested_commands"}
    assert out["ok"] is False
    assert out["data"] is None
    assert out["error"]["code"] == "INVALID_ARGS"


def test_map_exception_to_exit_all_semantic_codes_and_redaction() -> None:
    assert map_exception_to_exit(CliCommandError(EXIT_CONFLICT, "MY_CONFLICT", "conflict"))[0] == EXIT_CONFLICT
    assert map_exception_to_exit(CatalogValidationError("bad"))[0] == EXIT_VALIDATION
    assert map_exception_to_exit(ValueError("bad value"))[0] == EXIT_VALIDATION
    assert map_exception_to_exit(CatalogNotFoundError("missing"))[0] == EXIT_NOT_FOUND
    assert map_exception_to_exit(FileNotFoundError("missing.json"))[0] == EXIT_NOT_FOUND
    assert map_exception_to_exit(CatalogConflictError("conflict"))[0] == EXIT_CONFLICT
    assert map_exception_to_exit(ControlPlanePermissionError("denied"))[0] == EXIT_AUTH
    assert map_exception_to_exit(SsrfBlockedError("blocked", url="http://127.0.0.1"))[0] == EXIT_NETWORK
    wrapped = CatalogValidationError("wrapped")
    wrapped.__cause__ = SsrfBlockedError("loopback blocked", url="http://127.0.0.1")
    assert map_exception_to_exit(wrapped)[0] == EXIT_NETWORK
    assert map_exception_to_exit(httpx.ConnectError("refused"))[0] == EXIT_NETWORK
    assert map_exception_to_exit(TimeoutError("timed out"))[0] == EXIT_NETWORK
    assert map_exception_to_exit(CryptoError("bad key"))[0] == EXIT_INTERNAL
    assert map_exception_to_exit(SqliteTxError("locked"))[0] == EXIT_INTERNAL
    assert map_exception_to_exit(sqlite3.OperationalError("io error"))[0] == EXIT_INTERNAL
    assert map_exception_to_exit(RuntimeError("boom"))[0] == EXIT_INTERNAL

    _, _, msg = map_exception_to_exit(RuntimeError("Bearer sk-ant-secret-token-1234567890"))
    assert "sk-ant-secret-token-1234567890" not in msg
    assert "[REDACTED]" in msg


def test_principal_context_switching(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_env(monkeypatch, tmp_path)
    assert CLI_ADMIN_CONTEXT.principal == "ui_admin"
    assert CLI_ADMIN_CONTEXT.csrf_verified is True

    default_ctx = get_cli_context()
    assert default_ctx.principal == "ui_admin"
    assert default_ctx.csrf_verified is True

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    ext_ctx = get_cli_context()
    assert ext_ctx.principal == "external_agent"
    assert ext_ctx.csrf_verified is False

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "internal_assistant")
    int_ctx = get_cli_context()
    assert int_ctx.principal == "internal_assistant"
    assert int_ctx.csrf_verified is False

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "not_a_principal")
    with pytest.raises(CliCommandError) as exc_info:
        get_cli_context()
    assert exc_info.value.exit_code == EXIT_AUTH
    assert exc_info.value.code == "INVALID_PRINCIPAL"


def test_open_cli_db_file_and_memory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _isolated_env(monkeypatch, tmp_path)
    with closing(open_cli_db(db_file)) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "providers" in tables
        assert "clients" in tables
        assert "routing_state_meta" in tables

    with closing(open_cli_db(":memory:")) as mem_conn:
        mem_tables = {r[0] for r in mem_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "providers" in mem_tables
        ver = mem_conn.execute("SELECT current_version FROM routing_state_meta WHERE id = 1").fetchone()
        assert ver is not None and int(ver[0]) == 1


def test_notify_daemon_reload_online_and_offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_env(monkeypatch, tmp_path)
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((str(request.url), request.headers.get("x-daemon-token", "")))
        return httpx.Response(200, json={"ok": True, "reloaded": True})

    real_client = httpx.Client

    def fake_client(*args: object, **kwargs: object) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", fake_client)
    res_on = notify_daemon_reload(port=18123, daemon_token="tok-xyz")
    assert res_on["daemon_synced"] is True
    assert res_on["daemon_status"] == "online"
    assert seen == [("http://127.0.0.1:18123/api/internal/reload-snapshot", "tok-xyz")]

    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    def offline_client(*args: object, **kwargs: object) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(offline_handler)
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", offline_client)
    res_off = notify_daemon_reload(port=18123, daemon_token="tok-xyz")
    assert res_off == {"daemon_synced": False, "daemon_status": "offline"}


def test_schema_doctor_and_serve_string_target(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_env(monkeypatch, tmp_path)

    c_schema, env_schema = run_cli(["schema", "--json"], emit=False)
    assert c_schema == EXIT_OK
    assert env_schema["data"]["cli"] == "nhctl"
    tools_text = json.dumps(env_schema["data"])
    for tid in ("get_route_state", "create_draft", "commit", "undo_version"):
        assert tid in tools_text

    # Mock httpx.Client for doctor daemon health check so it doesn't hit real port 8000
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: real_client(
            *a,
            **{**kw, "transport": httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("off", request=req)))},
        ),
    )
    c_doc, env_doc = run_cli(["doctor", "--json"], emit=False)
    assert c_doc == EXIT_OK
    assert env_doc["data"]["protocol_bridge"]["version"] == "1.0.0"
    assert env_doc["data"]["protocol_bridge"]["exports_ok"] is True
    assert env_doc["data"]["protocol_bridge"]["exports_count"] == 38
    assert env_doc["data"]["aead"]["key_source"] == "env"
    assert env_doc["data"]["ui_dist"]["exists"] is True
    assert env_doc["data"]["daemon"]["status"] == "offline"

    called: list[tuple[str, str, int]] = []
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda app_str, host="127.0.0.1", port=8000, **kw: called.append((app_str, host, port)))
    c_srv, env_srv = run_cli(["serve", "--host", "127.0.0.1", "--port", "9123", "--json"], emit=False)
    assert c_srv == EXIT_OK
    assert called == [("app.main:app", "127.0.0.1", 9123)]
    assert env_srv["data"]["target"] == "app.main:app"


def test_extension_registration_and_make_envelope(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_env(monkeypatch, tmp_path)
    import app.atoms.L4a_cli.cli_runtime.atom as cli_runtime_atom

    monkeypatch.setattr(cli_runtime_atom, "_CLI_EXTENSIONS", list(cli_runtime_atom._CLI_EXTENSIONS))

    def _ext(subparsers: object, common: object) -> None:
        p = subparsers.add_parser("pingext", parents=[common], help="test ext")  # type: ignore[attr-defined]
        p.set_defaults(
            handler=lambda ns, ctx: CliResult(data={"pong": True, "principal": ctx.principal}, command="pingext"),
            command_name="pingext",
        )

    register_cli_extension(_ext)
    code, env = run_cli(["pingext", "--json"], emit=False)
    assert code == EXIT_OK
    assert env["data"] == {"pong": True, "principal": "ui_admin"}

    built = make_envelope(True, "test cmd", {"a": 1})
    assert built == {
        "ok": True,
        "command": "test cmd",
        "data": {"a": 1},
        "error": None,
        "next_suggested_commands": [],
    }
    assert isinstance(main(["map", "--json"]), int)


def test_help_json_mode_and_leading_json_cmd_label(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _isolated_env(monkeypatch, tmp_path)

    for argv, expected_substr in (
        (["--json", "--help"], "nhctl"),
        (["doctor", "--help", "--json"], "doctor"),
    ):
        c_help, env_help = run_cli(argv, emit=True)
        out = capsys.readouterr().out
        parsed = json.loads(out)
        assert c_help == EXIT_OK
        assert parsed == env_help
        assert parsed["ok"] is True
        assert parsed["command"] == "help"
        assert expected_substr in parsed["data"]["help"]

    monkeypatch.setenv("NH_OUTPUT", "json")
    c_env, env_out = run_cli(["--help"], emit=True)
    parsed_env = json.loads(capsys.readouterr().out)
    assert c_env == EXIT_OK
    assert parsed_env == env_out
    assert parsed_env["ok"] is True
    assert parsed_env["command"] == "help"
    assert "nhctl" in parsed_env["data"]["help"]

    c_err, env_err = run_cli(["--json", "provider", "add", "--unknown-flag"], emit=False)
    assert c_err == EXIT_VALIDATION
    assert env_err["command"] == "provider add"


def test_doctor_zero_byte_db_and_trust_env_false(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _isolated_env(monkeypatch, tmp_path)
    db_file.write_bytes(b"")

    seen_trust_env: list[object] = []
    real_client = httpx.Client

    def _fake_client(*args: object, **kwargs: object) -> httpx.Client:
        seen_trust_env.append(kwargs.get("trust_env"))
        kwargs["transport"] = httpx.MockTransport(
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("off", request=req))
        )
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _fake_client)
    code, env = run_cli(["doctor", "--json"], emit=False)
    assert code == EXIT_OK
    assert env["data"]["database"]["exists"] is True
    assert env["data"]["database"]["initialized"] is False
    assert env["data"]["database"]["error"]
    assert seen_trust_env == [False]

    res = notify_daemon_reload(port=18123, daemon_token="tok")
    assert res == {"daemon_synced": False, "daemon_status": "offline"}
    assert seen_trust_env == [False, False]


def test_m7_r1_daemon_port_discovery_and_config_finite_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    from app.atoms.L4a_cli.cli_runtime import notify_daemon_reload
    from app.config import get_settings

    # Imp #11: daemon.json fallback when explicit port & NH_ROUTER_PORT are unset
    data_dir = tmp_path / "rt-data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "daemon.json").write_text(json.dumps({"host": "127.0.0.1", "port": 19991, "pid": 99999}), encoding="utf-8")
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data_dir))
    monkeypatch.delenv("NH_ROUTER_PORT", raising=False)

    seen_urls: list[str] = []

    class _FakeClient:
        def __init__(self, **_kw: object) -> None:
            pass
        def __enter__(self) -> "_FakeClient":
            return self
        def __exit__(self, *_args: object) -> None:
            return None
        def post(self, url: str, **_kw: object) -> httpx.Response:
            seen_urls.append(url)
            return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    res_fallback = notify_daemon_reload()
    assert res_fallback == {"daemon_synced": True, "daemon_status": "online"}
    assert seen_urls[-1] == "http://127.0.0.1:19991/api/internal/reload-snapshot"

    # Explicit NH_ROUTER_PORT overrides daemon.json
    monkeypatch.setenv("NH_ROUTER_PORT", "18882")
    notify_daemon_reload()
    assert seen_urls[-1] == "http://127.0.0.1:18882/api/internal/reload-snapshot"

    # Explicit port param overrides both NH_ROUTER_PORT and daemon.json
    notify_daemon_reload(port=17773)
    assert seen_urls[-1] == "http://127.0.0.1:17773/api/internal/reload-snapshot"

    # Imp #12.4: config.py rejects non-int and non-finite (nan/inf) float env vars with ValueError
    monkeypatch.setenv("NH_ROUTER_PORT", "not-an-int")
    with pytest.raises(ValueError, match="NH_ROUTER_PORT"):
        get_settings()
    monkeypatch.delenv("NH_ROUTER_PORT", raising=False)

    for bad_flt in ("nan", "inf", "-inf", "abc"):
        monkeypatch.setenv("NH_ROUTER_STREAM_SLOT_WAIT_SEC", bad_flt)
        with pytest.raises(ValueError, match="NH_ROUTER_STREAM_SLOT_WAIT_SEC"):
            get_settings()
    monkeypatch.delenv("NH_ROUTER_STREAM_SLOT_WAIT_SEC", raising=False)


def test_m7_r2_settings_bounds_and_cli_error_secret_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L4a_cli.cli_runtime_core import _extract_argv_secrets
    from app.config import get_settings

    for env_key, bad_val in (
        ("NH_ROUTER_PORT", "0"),
        ("NH_ROUTER_PORT", "70000"),
        ("NH_ROUTER_LOG_RETENTION_DAYS", "0"),
        ("NH_ROUTER_LOCAL_ORIGIN_REGEX", "[invalid"),
    ):
        monkeypatch.setenv(env_key, bad_val)
        with pytest.raises(ValueError):
            get_settings()
        monkeypatch.delenv(env_key, raising=False)

    err = CliCommandError(EXIT_NETWORK, "ERR", "leaked opaque-cli-sec-999", known_secrets=("opaque-cli-sec-999",))
    code, err_code, err_msg = map_exception_to_exit(err, known_secrets=("opaque-cli-sec-999",))
    assert code == EXIT_NETWORK
    assert err_code == "ERR"
    assert "opaque-cli-sec-999" not in err_msg
    assert _extract_argv_secrets(["key", "add", "--secret", "opaque-arg-sec", "--secret=inline-sec"]) == (
        "opaque-arg-sec",
        "inline-sec",
    )


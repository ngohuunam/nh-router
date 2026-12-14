"""Unit tests for L4a_cli/cli_catalog_providers."""
from __future__ import annotations

import argparse
from pathlib import Path

import httpx
import pytest

from app.atoms.L4a_cli.cli_catalog_providers import (
    _cmd_catalog_list,
    _cmd_provider_add,
    _cmd_provider_delete,
    _cmd_provider_list,
    _cmd_provider_probe,
    _cmd_provider_update,
    _parse_bool,
    _parse_json,
)
from app.atoms.L4a_cli.cli_runtime_core import CLI_ADMIN_CONTEXT, CliCommandError


@pytest.mark.parametrize("flag,initial", [(None, None), ("--buffered-stream-recovery", True), ("--no-buffered-stream-recovery", False)])
def test_provider_buffered_stream_recovery_cli_flags(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, flag: str | None, initial: bool | None,
) -> None:
    import app.atoms.L4a_cli.cli_catalog_providers.atom as cli_prov_mod
    from app.atoms.L4a_cli.cli_runtime import EXIT_OK, run_cli

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "buffered_cli.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-buffered-cli")
    monkeypatch.setattr(cli_prov_mod, "notify_daemon_reload", lambda: {})
    args = [
        "provider", "create", "--id", "buffered", "--name", "Buffered", "--prefix", "B",
        "--base-url", "https://api.example.com", "--protocol", "openai",
        "--extra-json", '{"issuer_scope":"org-a"}', "--json",
    ]
    code, env = run_cli([*args, *([flag] if flag else [])], emit=False)
    assert code == EXIT_OK, env
    extra = env["data"]["provider"]["extra"]
    assert ('legacy_stream_warning' in env['data']['provider']) == (flag is not None)
    assert extra.get("buffered_stream_recovery") is initial
    if flag is None:
        assert "buffered_stream_recovery" not in extra
    for flags, expected in (
        (["--buffered-stream-recovery"], True),
        (["--plan-name", "Pro"], True),
        (["--extra-json", '{"user_agent":"Test/1.0"}'], True),
        (["--no-buffered-stream-recovery"], False),
        (["--extra-json", "{}"], False),
        (["--extra-json", '{"buffered_stream_recovery":true}'], True),
        (["--extra-json", '{"buffered_stream_recovery":true}', "--no-buffered-stream-recovery"], False),
    ):
        code, env = run_cli(["provider", "update", "buffered", *flags, "--json"], emit=False)
        assert code == EXIT_OK, env
        assert env["data"]["provider"]["extra"]["buffered_stream_recovery"] is expected
        assert 'nhctl client continuity' in env['data']['provider']['legacy_stream_warning']
        assert env["data"]["provider"]["extra"]["issuer_scope"] == "org-a"
    code, env = run_cli(["provider", "list", "--json"], emit=False)
    assert code == EXIT_OK
    assert env["data"]["providers"][0]["extra"]["buffered_stream_recovery"] is False
    assert 'legacy_stream_warning' not in env['data']['providers'][0]


def test_provider_buffered_stream_recovery_cli_rejects_invalid_extra(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import json
    import app.atoms.L4a_cli.cli_catalog_providers.atom as cli_prov_mod
    from app.atoms.L4a_cli.cli_runtime import EXIT_OK, EXIT_VALIDATION, run_cli

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "buffered_cli_invalid.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-buffered-cli")
    monkeypatch.setattr(cli_prov_mod, "notify_daemon_reload", lambda: {})
    base = [
        "provider", "add", "--id", "buffered", "--name", "Buffered", "--prefix", "B",
        "--base-url", "https://api.example.com", "--protocol", "openai", "--json",
    ]
    for bad in (None, "true", "false", 0, 1, 0.0, 1.0, [], {}):
        raw = json.dumps({"buffered_stream_recovery": bad})
        code, env = run_cli([*base, "--extra-json", raw], emit=False)
        assert code == EXIT_VALIDATION, env
        assert env["error"]["code"] == "VALIDATION_ERROR"
    assert run_cli(base, emit=False)[0] == EXIT_OK
    for raw in ('{"buffered_stream_recovery":"false"}', "[]", "null"):
        for toggle in ([], ["--buffered-stream-recovery"] if raw in ("[]", "null") else []):
            code, env = run_cli([
                "provider", "update", "buffered", "--extra-json", raw, *toggle, "--json",
            ], emit=False)
            assert code == EXIT_VALIDATION, env
            assert env["error"]["code"] == "VALIDATION_ERROR"


def test_catalog_providers_parse_helpers_and_crud(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "cat_prov.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-cat-prov")
    real_client = httpx.Client

    def _offline(*args: object, **kwargs: object) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("off", request=req))
        )
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _offline)

    assert _parse_bool("true") is True
    assert _parse_json("", "time_windows_json") == []
    with pytest.raises(CliCommandError):
        _parse_json("{bad", "extra_json")

    ns_add = argparse.Namespace(
        id="prov-p1",
        name="Prov P1",
        prefix="P1",
        base_url="https://api.openai.com/v1",
        protocol="openai",
        auth_mode="api_key",
        billing_mode="topup",
        status=None,
        balance_api_path=None,
        poll_interval_sec=None,
        topup_url=None,
        manage_url=None,
        plan_name=None,
        quota_unit=None,
        quota_limit=None,
        reset_day=None,
        protocol_capabilities_json=None,
        extra_json=None,
    )
    added = _cmd_provider_add(ns_add, CLI_ADMIN_CONTEXT)
    assert added.data["provider"]["id"] == "prov-p1"

    listed = _cmd_provider_list(argparse.Namespace(), CLI_ADMIN_CONTEXT)
    assert [p["id"] for p in listed.data["providers"]] == ["prov-p1"]

    ns_upd = argparse.Namespace(
        provider_id="prov-p1",
        name="Prov P1 Updated",
        prefix=None,
        base_url=None,
        protocol=None,
        auth_mode=None,
        billing_mode=None,
        status=None,
        balance_api_path=None,
        poll_interval_sec=None,
        topup_url=None,
        manage_url=None,
        plan_name=None,
        quota_unit=None,
        quota_limit=None,
        reset_day=None,
        protocol_capabilities_json=None,
        extra_json=None,
    )
    updated = _cmd_provider_update(ns_upd, CLI_ADMIN_CONTEXT)
    assert updated.data["provider"]["name"] == "Prov P1 Updated"

    cat = _cmd_catalog_list(argparse.Namespace(), CLI_ADMIN_CONTEXT)
    assert len(cat.data["providers"]) == 1

    deleted = _cmd_provider_delete(argparse.Namespace(provider_id="prov-p1"), CLI_ADMIN_CONTEXT)
    assert deleted.data["deleted"] is True


def test_catalog_providers_probe_success_and_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "cat_probe.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-cat-probe")
    real_client = httpx.Client

    def _mock_probe(*args: object, **kwargs: object) -> httpx.Client:
        def _h(req: httpx.Request) -> httpx.Response:
            if req.url.path.endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})
            raise httpx.ConnectError("off", request=req)

        kwargs["transport"] = httpx.MockTransport(_h)
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _mock_probe)

    ns_add = argparse.Namespace(
        id="prov-prb",
        name="Prov Probe",
        prefix="PR",
        base_url="https://api.openai.com/v1",
        protocol="openai",
        auth_mode="api_key",
        billing_mode="topup",
        status=None,
        balance_api_path=None,
        poll_interval_sec=None,
        topup_url=None,
        manage_url=None,
        plan_name=None,
        quota_unit=None,
        quota_limit=None,
        reset_day=None,
        protocol_capabilities_json=None,
        extra_json=None,
    )
    _cmd_provider_add(ns_add, CLI_ADMIN_CONTEXT)

    with pytest.raises(CliCommandError):
        _cmd_provider_probe(argparse.Namespace(provider_id="prov-prb", cred_id=None, timeout=0.0), CLI_ADMIN_CONTEXT)

    res = _cmd_provider_probe(argparse.Namespace(provider_id="prov-prb", cred_id=None, timeout=5.0), CLI_ADMIN_CONTEXT)
    assert res.data["ok"] is True
    assert res.data["models"] == ["gpt-5"]


def test_rem15_provider_add_and_update_invalid_base_url_exit_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.atoms.L4a_cli.cli_runtime import EXIT_OK, EXIT_VALIDATION, run_cli

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "rem15_prov_val.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-rem15-prov")
    monkeypatch.delenv("NH_ALLOW_LOOPBACK_UPSTREAM", raising=False)

    rc_ok, _ = run_cli(
        [
            "provider", "add", "--id", "prov-r15", "--name", "Good", "--prefix", "G",
            "--base-url", "https://api.openai.com/v1", "--protocol", "openai", "--json",
        ],
        emit=False,
    )
    assert rc_ok == EXIT_OK

    for bad_url in ("not-a-url", "ftp://bad.example.com", "http://", "   "):
        rc_add, env_add = run_cli(
            [
                "provider", "add", "--id", "prov-bad", "--name", "Bad", "--prefix", "B",
                "--base-url", bad_url, "--protocol", "openai", "--json",
            ],
            emit=False,
        )
        assert rc_add == EXIT_VALIDATION
        assert env_add["error"]["code"] == "VALIDATION_ERROR"

        rc_upd, env_upd = run_cli(
            ["provider", "update", "prov-r15", "--base-url", bad_url, "--json"],
            emit=False,
        )
        assert rc_upd == EXIT_VALIDATION
        assert env_upd["error"]["code"] == "VALIDATION_ERROR"


def test_rem15_provider_add_update_and_probe_ssrf_exit_network(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.atoms.L0_foundation.ssrf_net_guard import SsrfBlockedError
    import app.atoms.L4a_cli.cli_catalog_providers.atom as cli_prov_mod
    from app.atoms.L4a_cli.cli_runtime import EXIT_NETWORK, EXIT_OK, run_cli

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "rem15_prov_ssrf.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-rem15-ssrf")
    monkeypatch.delenv("NH_ALLOW_LOOPBACK_UPSTREAM", raising=False)

    rc_ok, _ = run_cli(
        [
            "provider", "add", "--id", "prov-ssrf", "--name", "Good", "--prefix", "S",
            "--base-url", "https://api.openai.com/v1", "--protocol", "openai", "--json",
        ],
        emit=False,
    )
    assert rc_ok == EXIT_OK

    ssrf_urls = (
        "http://127.0.0.1:8000/v1",
        "http://169.254.169.254/latest/meta-data",
        "http://user:pass@api.openai.com/v1",
        "https://api.openai.com/v1#frag",
    )
    for ssrf_url in ssrf_urls:
        rc_add, _ = run_cli(
            [
                "provider", "add", "--id", "prov-blocked", "--name", "Blocked", "--prefix", "X",
                "--base-url", ssrf_url, "--protocol", "openai", "--json",
            ],
            emit=False,
        )
        assert rc_add == EXIT_NETWORK

        rc_upd, _ = run_cli(
            ["provider", "update", "prov-ssrf", "--base-url", ssrf_url, "--json"],
            emit=False,
        )
        assert rc_upd == EXIT_NETWORK

    monkeypatch.setattr(
        cli_prov_mod,
        "probe_target_sync",
        lambda *_a, **_kw: (_ for _ in ()).throw(SsrfBlockedError("Blocked private IP")),
    )
    rc_prb, _ = run_cli(["provider", "probe", "prov-ssrf", "--json"], emit=False)
    assert rc_prb == EXIT_NETWORK


def test_collect_remaps_extra_headers_and_ua_scope(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "cat_prov_ua.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-cat-prov-ua")
    from app.atoms.L4a_cli.cli_catalog_providers import _collect

    ns = argparse.Namespace(ua_mode="override", user_agent="TestUA/1.0", turn_limit_scope="session", extra_headers_json='{"X-A":"1"}')
    collected = _collect(ns, ("ua_mode", "user_agent", "turn_limit_scope"), ("extra_headers_json",))
    assert collected == {"ua_mode": "override", "user_agent": "TestUA/1.0", "turn_limit_scope": "session", "extra_headers": {"X-A": "1"}}

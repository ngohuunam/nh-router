"""Unit tests for L4a_cli/cli_catalog (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import json
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_catalog import register_commands
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_AUTH,
    EXIT_CONFLICT,
    EXIT_NETWORK,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_VALIDATION,
    open_cli_db,
    run_cli,
)


def _setup_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_file = tmp_path / "catalog_test.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-key-for-m3-catalog")
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    monkeypatch.delenv("NH_ALLOW_LOOPBACK_UPSTREAM", raising=False)
    return db_file


_REAL_HTTPX_CLIENT = httpx.Client


def _mock_httpx(monkeypatch: pytest.MonkeyPatch, handler) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def _wrapped(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    def _fake_client(*args: object, **kwargs: object) -> httpx.Client:
        assert kwargs.get("follow_redirects") is False or str(kwargs.get("timeout")) != ""
        kwargs["transport"] = httpx.MockTransport(_wrapped)
        return _REAL_HTTPX_CLIENT(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _fake_client)
    return requests


def test_provider_crud_capability_validation_and_ssrf(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _setup_env(monkeypatch, tmp_path)
    assert callable(register_commands)

    # Mock reload endpoint offline
    _mock_httpx(monkeypatch, lambda req: (_ for _ in ()).throw(httpx.ConnectError("off", request=req)))

    # 1. Valid provider add with auto-slug + protocol_capabilities
    code, env = run_cli(
        [
            "provider", "add",
            "--name", "OpenAI Main",
            "--prefix", "A",
            "--base-url", "https://api.openai.com/v1",
            "--protocol", "openai",
            "--protocol-caps-json", '{"origin_protocol":"openai","supported_protocols":["openai","openai_responses"]}',
            "--json",
        ],
        emit=False,
    )
    assert code == EXIT_OK
    prov_id = env["data"]["provider"]["id"]
    assert prov_id.startswith("prov-")
    assert env["data"]["daemon_synced"] is False

    # 2. Reject UI gate keys or unknown capability keys or invalid origin_protocol -> exit 2
    c_bad1, _ = run_cli(
        [
            "provider", "add", "--name", "Bad1", "--prefix", "B1",
            "--base-url", "https://api.example.com/v1", "--protocol", "openai",
            "--protocol-caps-json", '{"TEXT":{"supported":true}}', "--json",
        ],
        emit=False,
    )
    assert c_bad1 == EXIT_VALIDATION

    c_bad2, _ = run_cli(
        [
            "provider", "add", "--name", "Bad2", "--prefix", "B2",
            "--base-url", "https://api.example.com/v1", "--protocol", "openai",
            "--protocol-caps-json", '{"unknown_typo_key":123}', "--json",
        ],
        emit=False,
    )
    assert c_bad2 == EXIT_VALIDATION

    c_bad3, _ = run_cli(
        [
            "provider", "add", "--name", "Bad3", "--prefix", "B3",
            "--base-url", "https://api.example.com/v1", "--protocol", "openai",
            "--protocol-caps-json", '{"origin_protocol":"not_a_proto"}', "--json",
        ],
        emit=False,
    )
    assert c_bad3 == EXIT_VALIDATION

    # 3. SSRF block on metadata & loopback (when NH_ALLOW_LOOPBACK_UPSTREAM unset) -> exit 6
    c_ssrf1, e_ssrf1 = run_cli(
        [
            "provider", "add", "--name", "Meta", "--prefix", "M",
            "--base-url", "http://169.254.169.254/latest/meta-data", "--protocol", "openai", "--json",
        ],
        emit=False,
    )
    assert c_ssrf1 == EXIT_NETWORK
    assert e_ssrf1["ok"] is False

    c_ssrf2, _ = run_cli(
        [
            "provider", "add", "--name", "Loop", "--prefix", "L",
            "--base-url", "http://127.0.0.1:9999/v1", "--protocol", "openai", "--json",
        ],
        emit=False,
    )
    assert c_ssrf2 == EXIT_NETWORK

    # 4. List & Update & Delete
    c_list, e_list = run_cli(["provider", "list", "--json"], emit=False)
    assert c_list == EXIT_OK
    assert len(e_list["data"]["providers"]) == 1

    c_upd_empty, _ = run_cli(["provider", "update", prov_id, "--json"], emit=False)
    assert c_upd_empty == EXIT_VALIDATION

    c_upd, e_upd = run_cli(["provider", "update", prov_id, "--plan-name", "Pro", "--json"], emit=False)
    assert c_upd == EXIT_OK
    assert e_upd["data"]["provider"]["plan_name"] == "Pro"

    c_del, _ = run_cli(["provider", "delete", prov_id, "--json"], emit=False)
    assert c_del == EXIT_OK
    c_del_miss, _ = run_cli(["provider", "delete", prov_id, "--json"], emit=False)
    assert c_del_miss == EXIT_NOT_FOUND


def test_leg_crud_stats_and_delete_conflict(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)
    _mock_httpx(monkeypatch, lambda req: httpx.Response(200, json={"ok": True}))

    run_cli(
        [
            "provider", "add", "--id", "prov-a", "--name", "Prov A", "--prefix", "A",
            "--base-url", "https://api.anthropic.com", "--protocol", "anthropic", "--json",
        ],
        emit=False,
    )
    c_add, e_add = run_cli(
        [
            "leg", "add", "--provider", "prov-a", "--model", "claude-sonnet-4-5",
            "--protocol-caps-json", '{"origin_protocol":"anthropic"}', "--json",
        ],
        emit=False,
    )
    assert c_add == EXIT_OK
    leg_id = e_add["data"]["leg"]["id"]
    assert leg_id == "A-1"

    c_bad_bounds, _ = run_cli(
        ["leg", "add", "--provider", "prov-a", "--model", "m2", "--max-context", "1000", "--allow-context-up-to", "2000", "--json"],
        emit=False,
    )
    assert c_bad_bounds == EXIT_VALIDATION

    c_upd, e_upd = run_cli(["leg", "update", leg_id, "--enabled", "false", "--json"], emit=False)
    assert c_upd == EXIT_OK
    assert e_upd["data"]["leg"]["enabled"] is False

    c_list, e_list = run_cli(["leg", "list", "--provider", "prov-a", "--json"], emit=False)
    assert c_list == EXIT_OK and len(e_list["data"]["legs"]) == 1

    c_stats, e_stats = run_cli(["leg", "stats", leg_id, "--window", "24h", "--json"], emit=False)
    assert c_stats == EXIT_OK and e_stats["data"]["leg_id"] == leg_id

    c_bad_win, _ = run_cli(["leg", "stats", leg_id, "--window", "0", "--json"], emit=False)
    assert c_bad_win == EXIT_VALIDATION

    c_miss_stats, _ = run_cli(["leg", "stats", "no-such-leg", "--json"], emit=False)
    assert c_miss_stats == EXIT_NOT_FOUND

    # Cannot delete provider with legs -> exit 4
    c_del_prov, _ = run_cli(["provider", "delete", "prov-a", "--json"], emit=False)
    assert c_del_prov == EXIT_CONFLICT

    # Attach leg to template -> cannot delete leg -> exit 4
    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-1', 'T1', 0, 1.0, 1.0)")
            tx.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-1', ?, 0)", (leg_id,))
    c_del_leg, _ = run_cli(["leg", "delete", leg_id, "--json"], emit=False)
    assert c_del_leg == EXIT_CONFLICT


def test_key_add_reveal_catalog_masking_and_probe_test(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)

    def _http_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/internal/reload-snapshot":
            return httpx.Response(200, json={"ok": True})
        if req.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-5"}, {"id": "gpt-5-mini"}, {"id": "gpt-5"}]})
        if req.url.path == "/v1/balance":
            return httpx.Response(200, json={"balance_vnd": 150000.0})
        return httpx.Response(404, json={"error": "not found"})

    reqs = _mock_httpx(monkeypatch, _http_handler)
    # Monkeypatch DNS resolution via socket.getaddrinfo for validate_outbound_url(resolve_dns=True)
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])

    run_cli(
        [
            "provider", "add", "--id", "prov-oai", "--name", "OAI", "--prefix", "O",
            "--base-url", "https://api.openai.com/v1", "--protocol", "openai",
            "--balance-api-path", "/v1/balance", "--json",
        ],
        emit=False,
    )
    run_cli(["leg", "add", "--id", "O-1", "--provider", "prov-oai", "--model", "gpt-5", "--json"], emit=False)

    secret_val = "sk-test-super-secret-value-9999"
    c_kadd, e_kadd = run_cli(
        ["key", "add", "--leg", "O-1", "--label", "Primary", "--secret", secret_val, "--json"],
        emit=False,
    )
    assert c_kadd == EXIT_OK
    cred_id = e_kadd["data"]["credential"]["id"]
    assert e_kadd["data"]["daemon_synced"] is True
    assert secret_val not in json.dumps(e_kadd)

    # catalog list masks secrets
    c_cat, e_cat = run_cli(["catalog", "list", "--json"], emit=False)
    assert c_cat == EXIT_OK
    assert secret_val not in json.dumps(e_cat)

    # provider probe updates ping + wallet_snapshots and returns deduplicated models: list[str]
    c_probe, e_probe = run_cli(["provider", "probe", "prov-oai", "--json"], emit=False)
    assert c_probe == EXIT_OK
    assert e_probe["data"]["ok"] is True
    assert e_probe["data"]["models"] == ["gpt-5", "gpt-5-mini"]
    assert e_probe["data"]["balance_vnd"] == 150000.0

    # key test succeeds via MockTransport
    c_ktest, e_ktest = run_cli(["key", "test", cred_id, "--json"], emit=False)
    assert c_ktest == EXIT_OK
    assert e_ktest["data"]["ok"] is True
    assert any(r.headers.get("authorization") == f"Bearer {secret_val}" for r in reqs)

    # key reveal without --confirmed -> exit 2
    c_rev_no, _ = run_cli(["key", "reveal", cred_id, "--json"], emit=False)
    assert c_rev_no == EXIT_VALIDATION

    # key reveal with external_agent -> exit 5 & no secret leaked
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    c_rev_rbac, e_rev_rbac = run_cli(["key", "reveal", cred_id, "--confirmed", "--json"], emit=False)
    assert c_rev_rbac == EXIT_AUTH
    assert secret_val not in json.dumps(e_rev_rbac)

    # Mutations blocked for external_agent -> exit 5
    c_mut_rbac, _ = run_cli(["provider", "delete", "prov-oai", "--json"], emit=False)
    assert c_mut_rbac == EXIT_AUTH

    # key reveal as ui_admin with --confirmed -> exit 0 & writes key_reveal_logs
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    c_rev_ok, e_rev_ok = run_cli(["key", "reveal", cred_id, "--confirmed", "--json"], emit=False)
    assert c_rev_ok == EXIT_OK
    assert e_rev_ok["data"]["secret"] == secret_val
    with closing(open_cli_db(db_file)) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM key_reveal_logs WHERE cred_id = ?", (cred_id,)).fetchone()[0]
        assert int(cnt) == 1

    # oauth key cannot be revealed -> exit 2
    _, e_oauth = run_cli(["key", "add", "--leg", "O-1", "--type", "oauth", "--label", "OAuth1", "--secret", "tok-abc", "--json"], emit=False)
    c_rev_oauth, _ = run_cli(["key", "reveal", e_oauth["data"]["credential"]["id"], "--confirmed", "--json"], emit=False)
    assert c_rev_oauth == EXIT_VALIDATION

    # Upstream HTTP 401 on key test -> exit 6 and secret redacted
    _mock_httpx(monkeypatch, lambda req: httpx.Response(401, text=f"Invalid key {secret_val}"))
    c_ktest_fail, e_ktest_fail = run_cli(["key", "test", cred_id, "--json"], emit=False)
    assert c_ktest_fail == EXIT_NETWORK
    assert secret_val not in json.dumps(e_ktest_fail)

    # key delete
    _mock_httpx(monkeypatch, lambda req: httpx.Response(200, json={"ok": True}))
    c_kdel, _ = run_cli(["key", "delete", cred_id, "--json"], emit=False)
    assert c_kdel == EXIT_OK


def test_probe_protocol_headers_and_error_ping_status(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    reqs = _mock_httpx(
        monkeypatch,
        lambda req: httpx.Response(200, json={"models": [{"name": "models/gemini-2.5-pro"}]})
        if "v1beta" in req.url.path
        else httpx.Response(200, json={"data": [{"id": "claude-sonnet-4-5"}]}),
    )

    run_cli(["provider", "add", "--id", "prov-ant", "--name", "Ant", "--prefix", "AN", "--base-url", "https://api.anthropic.com", "--protocol", "anthropic", "--json"], emit=False)
    run_cli(["leg", "add", "--id", "AN-1", "--provider", "prov-ant", "--model", "claude-sonnet-4-5", "--json"], emit=False)
    run_cli(["key", "add", "--leg", "AN-1", "--label", "K1", "--secret", "sk-ant-key-1234", "--json"], emit=False)

    c_ant, e_ant = run_cli(["provider", "probe", "prov-ant", "--json"], emit=False)
    assert c_ant == EXIT_OK and e_ant["data"]["models"] == ["claude-sonnet-4-5"]
    assert any(r.headers.get("x-api-key") == "sk-ant-key-1234" and r.headers.get("anthropic-version") == "2023-06-01" for r in reqs)

    run_cli(["provider", "add", "--id", "prov-gem", "--name", "Gem", "--prefix", "GM", "--base-url", "https://generativelanguage.googleapis.com", "--protocol", "gemini", "--json"], emit=False)
    run_cli(["leg", "add", "--id", "GM-1", "--provider", "prov-gem", "--model", "gemini-2.5-pro", "--json"], emit=False)
    run_cli(["key", "add", "--leg", "GM-1", "--label", "K2", "--secret", "AIza-gem-1234", "--json"], emit=False)

    c_gem, e_gem = run_cli(["provider", "probe", "prov-gem", "--json"], emit=False)
    assert c_gem == EXIT_OK and e_gem["data"]["models"] == ["gemini-2.5-pro"]
    assert any(r.url.path.endswith("/v1beta/models") and r.headers.get("x-goog-api-key") == "AIza-gem-1234" for r in reqs)

    _mock_httpx(monkeypatch, lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timeout", request=req)))
    c_fail, _ = run_cli(["provider", "probe", "prov-gem", "--json"], emit=False)
    assert c_fail == EXIT_NETWORK
    with closing(open_cli_db(db_file)) as conn:
        st = conn.execute("SELECT last_ping_status FROM providers WHERE id = 'prov-gem'").fetchone()[0]
        assert st == "error"


def test_probe_and_key_test_edge_cases(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    _mock_httpx(monkeypatch, lambda req: httpx.Response(200, json={"ok": True}))

    # 1. protocol="other" + origin_protocol="gemini_v1beta" uses /v1beta/models + x-goog-api-key
    run_cli(
        [
            "provider", "add", "--id", "prov-other", "--name", "OtherGem", "--prefix", "OG",
            "--base-url", "https://proxy.example.com", "--protocol", "other",
            "--protocol-caps-json", '{"origin_protocol":"gemini_v1beta"}',
            "--balance-api-path", "https://billing.other-origin.example.com/bal", "--json",
        ],
        emit=False,
    )
    run_cli(["leg", "add", "--id", "OG-1", "--provider", "prov-other", "--model", "gemini-2.5-pro", "--json"], emit=False)
    _, e_k = run_cli(["key", "add", "--leg", "OG-1", "--label", "K", "--secret", "AIza-other-999", "--json"], emit=False)
    cred_id = e_k["data"]["credential"]["id"]

    # Cross-origin balance does not leak auth headers & bool balance is ignored
    seen_reqs = _mock_httpx(
        monkeypatch,
        lambda req: httpx.Response(200, json={"balance_vnd": True})
        if req.url.host == "billing.other-origin.example.com"
        else httpx.Response(200, json={"models": [{"name": "models/gemini-2.5-pro"}]}),
    )
    c_other, e_other = run_cli(["provider", "probe", "prov-other", "--json"], emit=False)
    assert c_other == EXIT_OK
    assert e_other["data"]["models"] == ["gemini-2.5-pro"]
    assert "balance_vnd" not in e_other["data"]
    models_req = [r for r in seen_reqs if r.url.host == "proxy.example.com"][0]
    bal_req = [r for r in seen_reqs if r.url.host == "billing.other-origin.example.com"][0]
    assert models_req.url.path.endswith("/v1beta/models")
    assert models_req.headers.get("x-goog-api-key") == "AIza-other-999"
    assert "x-goog-api-key" not in bal_req.headers and "authorization" not in bal_req.headers

    # 2. Invalid --timeout <= 0 -> exit 2 for both provider probe & key test
    for bad_t in ("0", "-1.5"):
        assert run_cli(["provider", "probe", "prov-other", "--timeout", bad_t, "--json"], emit=False)[0] == EXIT_VALIDATION
        assert run_cli(["key", "test", cred_id, "--timeout", bad_t, "--json"], emit=False)[0] == EXIT_VALIDATION

    # 3. HTTP 302 redirect -> exit 6 (UPSTREAM_HTTP_ERROR) and stamps error status
    _mock_httpx(monkeypatch, lambda req: httpx.Response(302, headers={"Location": "https://evil.example.com/"}))
    c_302_p, e_302_p = run_cli(["provider", "probe", "prov-other", "--json"], emit=False)
    assert c_302_p == EXIT_NETWORK and e_302_p["error"]["code"] == "UPSTREAM_HTTP_ERROR"
    c_302_k, e_302_k = run_cli(["key", "test", cred_id, "--json"], emit=False)
    assert c_302_k == EXIT_NETWORK and e_302_k["error"]["code"] == "UPSTREAM_HTTP_ERROR"
    with closing(open_cli_db(db_file)) as conn:
        assert conn.execute("SELECT last_ping_status FROM providers WHERE id = 'prov-other'").fetchone()[0] == "error"

    # 4. SSRF block during probe (resolved private IP) -> exit 6 and stamps last_ping_status='error'
    _mock_httpx(monkeypatch, lambda req: httpx.Response(200, json={"models": []}))
    run_cli(["provider", "probe", "prov-other", "--json"], emit=False)  # reset to ok first
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))])
    c_ssrf, _ = run_cli(["provider", "probe", "prov-other", "--json"], emit=False)
    assert c_ssrf == EXIT_NETWORK
    with closing(open_cli_db(db_file)) as conn:
        row = conn.execute("SELECT last_ping_status, last_ping_at FROM providers WHERE id = 'prov-other'").fetchone()
        assert row[0] == "error" and row[1] is not None


def test_http_get_json_uses_trust_env_false(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _setup_env(monkeypatch, tmp_path)
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    seen_trust_env: list[object] = []

    def _fake_client(*args: object, **kwargs: object) -> httpx.Client:
        seen_trust_env.append(kwargs.get("trust_env"))
        kwargs["transport"] = httpx.MockTransport(lambda _r: httpx.Response(200, json={"data": [{"id": "gpt-5"}]}))
        return _REAL_HTTPX_CLIENT(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _fake_client)
    run_cli(["provider", "add", "--id", "prov-te", "--name", "TE", "--prefix", "TE", "--base-url", "https://api.openai.com/v1", "--protocol", "openai", "--json"], emit=False)
    c, e = run_cli(["provider", "probe", "prov-te", "--json"], emit=False)
    assert c == EXIT_OK and e["data"]["ok"] is True
    assert False in seen_trust_env


def test_probe_and_key_test_preserve_query_params(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _setup_env(monkeypatch, tmp_path)
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    reqs = _mock_httpx(
        monkeypatch,
        lambda req: httpx.Response(200, json={"models": [{"name": "models/gemini-2.5-pro"}]})
        if "v1beta" in req.url.path
        else httpx.Response(200, json={"data": [{"id": "gpt-5"}]}),
    )

    run_cli(["provider", "add", "--id", "prov-az", "--name", "AzureOAI", "--prefix", "AZ", "--base-url", "https://az.example.com/v1?api-version=2024-06-01", "--protocol", "openai", "--json"], emit=False)
    run_cli(["leg", "add", "--id", "AZ-1", "--provider", "prov-az", "--model", "gpt-5", "--json"], emit=False)
    _, ek_az = run_cli(["key", "add", "--leg", "AZ-1", "--label", "K1", "--secret", "sk-az-9999", "--json"], emit=False)
    cred_az = ek_az["data"]["credential"]["id"]

    c_p, e_p = run_cli(["provider", "probe", "prov-az", "--json"], emit=False)
    assert c_p == EXIT_OK and e_p["data"]["models"] == ["gpt-5"]
    c_k, e_k = run_cli(["key", "test", cred_az, "--json"], emit=False)
    assert c_k == EXIT_OK and e_k["data"]["models"] == ["gpt-5"]

    az_reqs = [r for r in reqs if r.url.host == "az.example.com"]
    assert len(az_reqs) == 2
    assert all(str(r.url) == "https://az.example.com/v1/models?api-version=2024-06-01" for r in az_reqs)

    run_cli(["provider", "add", "--id", "prov-gq", "--name", "GemQuery", "--prefix", "GQ", "--base-url", "https://gem.example.com?alt=json", "--protocol", "gemini", "--json"], emit=False)
    run_cli(["leg", "add", "--id", "GQ-1", "--provider", "prov-gq", "--model", "gemini-2.5-pro", "--json"], emit=False)
    _, ek_gq = run_cli(["key", "add", "--leg", "GQ-1", "--label", "K2", "--secret", "AIza-gq-9999", "--json"], emit=False)
    cred_gq = ek_gq["data"]["credential"]["id"]

    c_gp, e_gp = run_cli(["provider", "probe", "prov-gq", "--json"], emit=False)
    assert c_gp == EXIT_OK and e_gp["data"]["models"] == ["gemini-2.5-pro"]
    c_gk, e_gk = run_cli(["key", "test", cred_gq, "--json"], emit=False)
    assert c_gk == EXIT_OK and e_gk["data"]["models"] == ["gemini-2.5-pro"]

    gq_reqs = [r for r in reqs if r.url.host == "gem.example.com"]
    assert len(gq_reqs) == 2
    assert all(str(r.url) == "https://gem.example.com/v1beta/models?alt=json" for r in gq_reqs)




def test_m7_r1_cli_oauth_probe_caps_validation_balance_isolation_and_whitespace_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _setup_env(monkeypatch, tmp_path)
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/bad-bal"):
            return httpx.Response(500, text="wallet down")
        return httpx.Response(200, json={"data": [{"id": "claude-sonnet-4"}]})

    reqs = _mock_httpx(monkeypatch, _handler)

    # Bug 4: CLI _caps_cb replaced by L3 validator (rejects non-list supported_protocols="openai")
    c_bad_caps, _ = run_cli(
        [
            "provider", "add", "--id", "prov-badc", "--name", "BadCaps", "--prefix", "BC",
            "--base-url", "https://ant.example.com", "--protocol", "openai",
            "--protocol-caps-json", '{"supported_protocols":"openai"}', "--json",
        ],
        emit=False,
    )
    assert c_bad_caps == EXIT_VALIDATION

    # Imp #3: leg add merges provider protocol_capabilities base layer cleanly
    run_cli(
        [
            "provider", "add", "--id", "prov-oa", "--name", "AntOA", "--prefix", "OA",
            "--base-url", "https://ant.example.com", "--protocol", "anthropic",
            "--auth-mode", "oauth", "--balance-api-path", "/bad-bal",
            "--protocol-caps-json", '{"default_effort":"medium"}', "--json",
        ],
        emit=False,
    )
    # Imp #12.3: whitespace-only JSON strings parsed cleanly as empty object / list
    c_leg, _ = run_cli(
        [
            "leg", "add", "--id", "OA-1", "--provider", "prov-oa", "--model", "claude-sonnet-4",
            "--capabilities-json", "   ", "--time-windows-json", "  ",
            "--protocol-caps-json", '{"default_effort":"high"}', "--json",
        ],
        emit=False,
    )
    assert c_leg == EXIT_OK

    _, ek = run_cli(["key", "add", "--leg", "OA-1", "--type", "oauth", "--label", "OAuth1", "--secret", "oa-secret-777", "--json"], emit=False)
    cred_id = ek["data"]["credential"]["id"]

    # Bug 3 & Imp #4: provider probe falls back to OAuth credential (Bearer header) and isolates failing balance_api_path
    c_pr, e_pr = run_cli(["provider", "probe", "prov-oa", "--json"], emit=False)
    assert c_pr == EXIT_OK
    assert e_pr["data"]["ok"] is True
    assert e_pr["data"]["models"] == ["claude-sonnet-4"]
    assert "balance_error" in e_pr["data"]

    # key test on OAuth also sends Authorization: Bearer
    c_kt, e_kt = run_cli(["key", "test", cred_id, "--json"], emit=False)
    assert c_kt == EXIT_OK and e_kt["data"]["ok"] is True

    model_reqs = [r for r in reqs if r.url.path.endswith("/v1/models")]
    assert len(model_reqs) == 2
    assert all(r.headers.get("authorization") == "Bearer oa-secret-777" for r in model_reqs)


def test_m7_r2_cli_catalog_rejects_bad_probe_timeout_and_leg_scripts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _setup_env(monkeypatch, tmp_path)
    c_pr_inf, _ = run_cli(["provider", "probe", "prov-missing", "--timeout", "inf", "--json"], emit=False)
    assert c_pr_inf == EXIT_VALIDATION
    c_kt_nan, _ = run_cli(["key", "test", "cred-missing", "--timeout", "nan", "--json"], emit=False)
    assert c_kt_nan == EXIT_VALIDATION

    run_cli(
        [
            "provider", "add", "--id", "prov-v", "--name", "ProvV", "--prefix", "PV",
            "--base-url", "https://api.example.com", "--protocol", "openai", "--json",
        ],
        emit=False,
    )
    c_tw, _ = run_cli(
        [
            "leg", "add", "--id", "PV-1", "--provider", "prov-v", "--model", "gpt-5",
            "--time-windows-json", '[{"start_hour":99}]', "--json",
        ],
        emit=False,
    )
    assert c_tw == EXIT_VALIDATION
    c_es, _ = run_cli(
        [
            "leg", "add", "--id", "PV-2", "--provider", "prov-v", "--model", "gpt-5",
            "--error-script-json", '{"bogus":[]}', "--json",
        ],
        emit=False,
    )
    assert c_es == EXIT_VALIDATION


def test_v048_cli_provider_ua_key_reactivation_and_turn_limit_scope(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    reload_hits: list[str] = []

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/internal/reload-snapshot":
            reload_hits.append("reload")
            return httpx.Response(200, json={"ok": True})
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})
        return httpx.Response(404)

    _mock_httpx(monkeypatch, _handler)

    # provider create alias + UA 3-mode + headers + turn-limit-scope
    c_cr, e_cr = run_cli(
        [
            "provider", "create", "--id", "prov-ua", "--name", "UAProv", "--prefix", "UA",
            "--base-url", "https://api.openai.com/v1", "--protocol", "openai",
            "--ua-mode", "fallback", "--user-agent", "CliAgent/1.0",
            "--headers-json", '{"X-Cli":"1"}', "--turn-limit-scope", "session", "--json",
        ],
        emit=False,
    )
    assert c_cr == EXIT_OK
    assert e_cr["data"]["provider"]["extra"]["ua_mode"] == "fallback"
    assert e_cr["data"]["provider"]["extra"]["extra_headers"] == {"X-Cli": "1"}
    assert e_cr["data"]["provider"]["turn_limit_scope"] == "session"

    # provider update --extra-headers-json & invalid flags
    c_up, e_up = run_cli(
        [
            "provider", "update", "prov-ua", "--ua-mode", "override", "--user-agent", "CliAgent/2.0",
            "--extra-headers-json", '{"X-Cli":"2"}', "--json",
        ],
        emit=False,
    )
    assert c_up == EXIT_OK and e_up["data"]["provider"]["extra"]["extra_headers"] == {"X-Cli": "2"}
    assert run_cli(["provider", "update", "prov-ua", "--ua-mode", "bogus", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["provider", "update", "prov-ua", "--headers-json", "{bad", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["provider", "update", "prov-ua", "--turn-limit-scope", "global", "--json"], emit=False)[0] == EXIT_VALIDATION

    # leg turn_limit_scope + turn_limit=stop ceiling enforcement
    c_lg, e_lg = run_cli(
        [
            "leg", "add", "--id", "UA-1", "--provider", "prov-ua", "--model", "gpt-5",
            "--max-requests-per-turn", "5", "--turn-limit-scope", "session",
            "--error-script-preset", "custom", "--error-script-json", '{"5xx":[{"action":"next_leg"}],"429":[{"action":"next_leg"}],"timeout":[{"action":"next_leg"}],"stream_error":[{"action":"stop"}],"key_exhausted":[{"action":"next_leg"}],"turn_limit":[{"action":"stop"}],"4xx":[{"action":"stop"}]}',
            "--json",
        ],
        emit=False,
    )
    assert c_lg == EXIT_OK and e_lg["data"]["leg"]["turn_limit_scope"] == "session"
    assert run_cli(["leg", "update", "UA-1", "--max-requests-per-turn", "null", "--json"], emit=False)[0] == EXIT_VALIDATION

    # key add/update status & turn_limit_scope + key test auto-reactivation
    _, e_ka = run_cli(
        [
            "key", "add", "--id", "cred-ua1", "--leg", "UA-1", "--label", "K1", "--secret", "sk-ua-1111",
            "--turn-limit-scope", "turn", "--json",
        ],
        emit=False,
    )
    assert e_ka["data"]["credential"]["turn_limit_scope"] == "turn"
    assert run_cli(["key", "update", "cred-ua1", "--status", "dead", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["key", "update", "cred-ua1", "--status", "disabled", "--turn-limit-scope", "session", "--json"], emit=False)[0] == EXIT_OK

    # Mark dead in DB to verify key test auto-reactivation clears last_error/cooldown_until and reloads
    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            tx.execute("UPDATE leg_credentials SET status='dead', last_error='401', cooldown_until=9999.0 WHERE id='cred-ua1'")
    reload_hits.clear()
    c_kt1, e_kt1 = run_cli(["key", "test", "cred-ua1", "--json"], emit=False)
    assert c_kt1 == EXIT_OK and e_kt1["data"]["reactivated"] is True and len(reload_hits) == 1
    with closing(open_cli_db(db_file)) as conn:
        row = conn.execute("SELECT status, last_error, cooldown_until FROM leg_credentials WHERE id='cred-ua1'").fetchone()
        assert row[0] == "active" and (row[1] or "") == "" and float(row[2] or 0.0) <= 0.0

    # Active key test -> reactivated: False, no extra reload
    reload_hits.clear()
    c_kt2, e_kt2 = run_cli(["key", "test", "cred-ua1", "--json"], emit=False)
    assert c_kt2 == EXIT_OK and e_kt2["data"]["reactivated"] is False and reload_hits == []



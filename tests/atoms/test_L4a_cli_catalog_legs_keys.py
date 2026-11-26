"""Unit tests for L4a_cli/cli_catalog_legs_keys."""
from __future__ import annotations

import argparse
from pathlib import Path

import httpx
import pytest

from app.atoms.L4a_cli.cli_catalog_legs_keys import (
    _cmd_key_add,
    _cmd_key_delete,
    _cmd_key_reveal,
    _cmd_key_test,
    _cmd_leg_add,
    _cmd_leg_delete,
    _cmd_leg_list,
    _cmd_leg_stats,
    _cmd_leg_update,
)
from app.atoms.L4a_cli.cli_catalog_providers import _cmd_provider_add
from app.atoms.L4a_cli.cli_runtime_core import CLI_ADMIN_CONTEXT, CliCommandError


def _seed_provider(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "cat_lk.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-cat-lk")
    real_client = httpx.Client

    def _mock(*args: object, **kwargs: object) -> httpx.Client:
        def _h(req: httpx.Request) -> httpx.Response:
            if req.url.path.endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})
            raise httpx.ConnectError("off", request=req)

        kwargs["transport"] = httpx.MockTransport(_h)
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _mock)
    _cmd_provider_add(
        argparse.Namespace(
            id="prov-lk",
            name="Prov LK",
            prefix="LK",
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
        ),
        CLI_ADMIN_CONTEXT,
    )


def test_catalog_legs_crud_and_stats(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_provider(monkeypatch, tmp_path)
    leg_res = _cmd_leg_add(
        argparse.Namespace(
            id="leg-lk1",
            provider_id="prov-lk",
            name="Leg LK1",
            model_id="gpt-5",
            max_context=128000,
            allow_context_up_to=128000,
            max_output=16000,
            allow_output_up_to=16000,
            error_script_preset=None,
            capabilities_json=None,
            catalog_capabilities_json=None,
            protocol_capabilities_json=None,
            time_windows_json=None,
            error_script_json=None,
            pricing_json=None,
            enabled="true",
        ),
        CLI_ADMIN_CONTEXT,
    )
    assert leg_res.data["leg"]["id"] == "leg-lk1"

    listed = _cmd_leg_list(argparse.Namespace(provider_id="prov-lk"), CLI_ADMIN_CONTEXT)
    assert [x["id"] for x in listed.data["legs"]] == ["leg-lk1"]

    upd = _cmd_leg_update(
        argparse.Namespace(
            leg_id="leg-lk1",
            name="Leg LK1 v2",
            model_id=None,
            max_context=None,
            allow_context_up_to=None,
            max_output=None,
            allow_output_up_to=None,
            error_script_preset=None,
            capabilities_json=None,
            catalog_capabilities_json=None,
            protocol_capabilities_json=None,
            time_windows_json=None,
            error_script_json=None,
            pricing_json=None,
            enabled=None,
        ),
        CLI_ADMIN_CONTEXT,
    )
    assert upd.data["leg"]["name"] == "Leg LK1 v2"

    stats = _cmd_leg_stats(argparse.Namespace(leg_id="leg-lk1", window="86400"), CLI_ADMIN_CONTEXT)
    assert stats.data["leg_id"] == "leg-lk1"

    deleted = _cmd_leg_delete(argparse.Namespace(leg_id="leg-lk1"), CLI_ADMIN_CONTEXT)
    assert deleted.data["deleted"] is True


def test_catalog_keys_add_test_reveal_delete(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_provider(monkeypatch, tmp_path)
    _cmd_leg_add(
        argparse.Namespace(
            id="leg-k1",
            provider_id="prov-lk",
            name="Leg K1",
            model_id="gpt-5",
            max_context=128000,
            allow_context_up_to=128000,
            max_output=16000,
            allow_output_up_to=16000,
            error_script_preset=None,
            capabilities_json=None,
            catalog_capabilities_json=None,
            protocol_capabilities_json=None,
            time_windows_json=None,
            error_script_json=None,
            pricing_json=None,
            enabled="true",
        ),
        CLI_ADMIN_CONTEXT,
    )
    added = _cmd_key_add(
        argparse.Namespace(
            id="cred-k1",
            leg_id="leg-k1",
            cred_type="api_key",
            label="Primary",
            secret="sk-lk-secret-9999",
            oauth_email=None,
            oauth_refresh_token=None,
            oauth_expires_at=None,
            status=None,
            sort_order=None,
        ),
        CLI_ADMIN_CONTEXT,
    )
    assert added.data["credential"]["id"] == "cred-k1"

    with pytest.raises(CliCommandError):
        _cmd_key_test(argparse.Namespace(cred_id="cred-k1", timeout=0.0), CLI_ADMIN_CONTEXT)

    tested = _cmd_key_test(argparse.Namespace(cred_id="cred-k1", timeout=5.0), CLI_ADMIN_CONTEXT)
    assert tested.data["models"] == ["gpt-5"]

    revealed = _cmd_key_reveal(argparse.Namespace(cred_id="cred-k1", confirmed=True), CLI_ADMIN_CONTEXT)
    assert revealed.data["secret"] == "sk-lk-secret-9999"

    deleted = _cmd_key_delete(argparse.Namespace(cred_id="cred-k1"), CLI_ADMIN_CONTEXT)
    assert deleted.data["deleted"] is True


def test_rem14_leg_update_bounds_and_catalog_caps_parity(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L4a_cli.cli_runtime import EXIT_OK, EXIT_VALIDATION, run_cli

    _seed_provider(monkeypatch, tmp_path)
    c_add, _ = run_cli(
        ["leg", "add", "--id", "leg-r14", "--provider", "prov-lk", "--model", "gpt-5", "--json"],
        emit=False,
    )
    assert c_add == EXIT_OK

    # Lower max_context from default 128000 -> 64000 without --allow-context-up-to
    c_low, e_low = run_cli(["leg", "update", "leg-r14", "--max-context", "64000", "--json"], emit=False)
    assert c_low == EXIT_OK and e_low["data"]["leg"]["allow_context_up_to"] == 64000

    # Raise max_context 64000 -> 200000 when allow == max
    c_hi, e_hi = run_cli(["leg", "update", "leg-r14", "--max-context", "200000", "--json"], emit=False)
    assert c_hi == EXIT_OK and e_hi["data"]["leg"]["allow_context_up_to"] == 200000

    # Preserve tighter allow_context_up_to when raising max_context
    assert run_cli(["leg", "update", "leg-r14", "--allow-context-up-to", "64000", "--json"], emit=False)[0] == EXIT_OK
    c_keep, e_keep = run_cli(["leg", "update", "leg-r14", "--max-context", "256000", "--json"], emit=False)
    assert c_keep == EXIT_OK and e_keep["data"]["leg"]["allow_context_up_to"] == 64000

    # Lower then raise max_output (default 8192)
    c_mo1, e_mo1 = run_cli(["leg", "update", "leg-r14", "--max-output", "4096", "--json"], emit=False)
    assert c_mo1 == EXIT_OK and e_mo1["data"]["leg"]["allow_output_up_to"] == 4096
    c_mo2, e_mo2 = run_cli(["leg", "update", "leg-r14", "--max-output", "65536", "--json"], emit=False)
    assert c_mo2 == EXIT_OK and e_mo2["data"]["leg"]["allow_output_up_to"] == 65536

    # Sync capabilities_json -> catalog_capabilities when --catalog-capabilities-json omitted
    c_cap, e_cap = run_cli(
        ["leg", "update", "leg-r14", "--capabilities-json", '{"VISION": {"supported": true, "mode": "allow"}}', "--json"],
        emit=False,
    )
    assert c_cap == EXIT_OK and e_cap["data"]["leg"]["catalog_capabilities"]["VISION"]["supported"] is True

    # Explicit --catalog-capabilities-json overrides auto-sync
    c_ov, e_ov = run_cli(
        [
            "leg", "update", "leg-r14",
            "--capabilities-json", '{"VISION": {"supported": true, "mode": "allow"}}',
            "--catalog-capabilities-json", '{"VISION": {"supported": false, "mode": "block"}}',
            "--json",
        ],
        emit=False,
    )
    assert c_ov == EXIT_OK and e_ov["data"]["leg"]["catalog_capabilities"]["VISION"]["supported"] is False

    # Invalid bounds fail with EXIT_VALIDATION
    assert run_cli(["leg", "update", "leg-r14", "--max-context", "0", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(
        ["leg", "update", "leg-r14", "--max-context", "64000", "--allow-context-up-to", "100000", "--json"],
        emit=False,
    )[0] == EXIT_VALIDATION


def test_cli_turn_limit_flags_and_key_update(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L4a_cli.cli_runtime import EXIT_OK, run_cli

    _seed_provider(monkeypatch, tmp_path)
    assert run_cli([
        "provider", "update", "prov-lk", "--max-requests-per-turn", "20",
        "--turn-limit-patterns-json", '["custom cap"]', "--json",
    ], emit=False)[0] == EXIT_OK
    c_la, e_la = run_cli([
        "leg", "add", "--id", "leg-tl", "--provider", "prov-lk", "--model", "gpt-5",
        "--max-requests-per-turn", "10", "--json",
    ], emit=False)
    assert c_la == EXIT_OK and (e_la["data"]["leg"]["max_requests_per_turn"], e_la["data"]["leg"]["allow_requests_per_turn"]) == (10, 8)
    c_ka, e_ka = run_cli([
        "key", "add", "--id", "c-tl1", "--leg", "leg-tl", "--label", "K1", "--secret", "sk-tl-secret-1111",
        "--max-requests-per-turn", "6", "--json",
    ], emit=False)
    assert c_ka == EXIT_OK and e_ka["data"]["credential"]["allow_requests_per_turn"] == 4
    c_ku, e_ku = run_cli([
        "key", "update", "c-tl1", "--label", "K1-v2", "--allow-requests-per-turn", "5", "--json",
    ], emit=False)
    assert c_ku == EXIT_OK and e_ku["data"]["credential"]["label"] == "K1-v2" and e_ku["data"]["credential"]["allow_requests_per_turn"] == 5
    c_clr, e_clr = run_cli(["key", "update", "c-tl1", "--max-requests-per-turn", "null", "--json"], emit=False)
    assert c_clr == EXIT_OK and e_clr["data"]["credential"]["allow_requests_per_turn"] is None

    from app.atoms.L4a_cli.cli_runtime import EXIT_VALIDATION

    assert run_cli(["key", "update", "c-tl1", "--status", "dead", "--json"], emit=False)[0] == EXIT_VALIDATION
    c_dis, e_dis = run_cli(["key", "update", "c-tl1", "--status", "disabled", "--turn-limit-scope", "session", "--json"], emit=False)
    assert c_dis == EXIT_OK and e_dis["data"]["credential"]["status"] == "disabled"
    assert e_dis["data"]["credential"]["turn_limit_scope"] == "session"


def test_key_test_requires_catalog_mutate_and_blocks_non_admin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import socket
    from contextlib import closing
    from app.atoms.L1_persistence.sqlite_tx import transaction
    from app.atoms.L4a_cli.cli_runtime import EXIT_AUTH, EXIT_OK, open_cli_db, run_cli

    _seed_provider(monkeypatch, tmp_path)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    assert run_cli(["leg", "add", "--id", "leg-rbac", "--provider", "prov-lk", "--model", "gpt-5", "--json"], emit=False)[0] == EXIT_OK
    assert run_cli(["key", "add", "--id", "cred-rbac", "--leg", "leg-rbac", "--label", "K", "--secret", "sk-rbac-1111", "--json"], emit=False)[0] == EXIT_OK

    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            tx.execute("UPDATE leg_credentials SET status='dead', last_error='401', cooldown_until=999.0 WHERE id='cred-rbac'")

    for principal in ("external_agent", "internal_assistant"):
        monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", principal)
        code, env = run_cli(["key", "test", "cred-rbac", "--json"], emit=False)
        assert code == EXIT_AUTH
        assert env["error"]["code"] == "PERMISSION_DENIED"
        with closing(open_cli_db()) as conn:
            row = conn.execute("SELECT status, last_error FROM leg_credentials WHERE id='cred-rbac'").fetchone()
            assert row[0] == "dead" and row[1] == "401"


def test_leg_add_update_error_script_json_parity(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L4a_cli.cli_runtime import EXIT_OK, EXIT_VALIDATION, run_cli

    _seed_provider(monkeypatch, tmp_path)
    c1, e1 = run_cli(
        [
            "leg", "add", "--id", "leg-es1", "--provider", "prov-lk", "--model", "gpt-5",
            "--max-requests-per-turn", "5",
            "--error-script-json", '{"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}',
            "--json",
        ],
        emit=False,
    )
    assert c1 == EXIT_OK
    assert e1["data"]["leg"]["error_script_preset"] == "custom"
    assert e1["data"]["leg"]["error_script"]["turn_limit"] == [{"action": "stop"}]
    assert "5xx" in e1["data"]["leg"]["error_script"]

    c2, e2 = run_cli(
        [
            "leg", "update", "leg-es1",
            "--error-script-json", '{"preset": "custom", "rules": {"5xx": [{"action": "stop"}]}}',
            "--json",
        ],
        emit=False,
    )
    assert c2 == EXIT_OK
    assert e2["data"]["leg"]["error_script"]["5xx"] == [{"action": "stop"}]
    assert e2["data"]["leg"]["error_script"]["turn_limit"] == [{"action": "stop"}]

    c3, e3 = run_cli(
        [
            "leg", "add", "--id", "leg-es2", "--provider", "prov-lk", "--model", "gpt-5",
            "--max-requests-per-turn", "5",
            "--error-script-preset", "custom",
            "--error-script-json", '{"turn_limit": [{"action": "stop"}]}',
            "--json",
        ],
        emit=False,
    )
    assert c3 == EXIT_OK
    assert e3["data"]["leg"]["error_script"]["turn_limit"] == [{"action": "stop"}]

    c4, e4 = run_cli(
        [
            "leg", "update", "leg-es2",
            "--error-script-preset", "custom",
            "--error-script-json", '{"5xx": [{"action": "stop"}]}',
            "--json",
        ],
        emit=False,
    )
    assert c4 == EXIT_OK
    assert e4["data"]["leg"]["error_script"]["5xx"] == [{"action": "stop"}]
    assert e4["data"]["leg"]["error_script"]["turn_limit"] == [{"action": "stop"}]

    assert run_cli(["leg", "add", "--provider", "prov-lk", "--model", "gpt-5", "--error-script-json", '{"bogus": []}', "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["leg", "update", "leg-es1", "--error-script-json", '{"bogus": []}', "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["leg", "add", "--provider", "prov-lk", "--model", "gpt-5", "--error-script-preset", "custom", "--error-script-json", "{}", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["leg", "update", "leg-es1", "--error-script-preset", "custom", "--error-script-json", "{}", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["leg", "update", "leg-es1", "--error-script-json", '{"preset": "custom", "rules": {}}', "--json"], emit=False)[0] == EXIT_VALIDATION


def test_cli_key_test_clears_stale_error_respects_disabled_and_resets_streaks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import os
    from app.atoms.L1_persistence.repo_catalog_clients import get_leg, update_credential_status
    from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
    from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures, record_cred_failure
    from app.atoms.L4a_cli.cli_catalog_legs_keys import atom as cli_lk_atom

    from app.atoms.L4a_cli.cli_runtime import run_cli

    _seed_provider(monkeypatch, tmp_path)
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    db_path = os.environ["NH_ROUTER_DB"]
    c_l, _ = run_cli(["leg", "add", "--id", "leg-ktest", "--provider", "prov-lk", "--model", "gpt-5", "--json"], emit=False)
    assert c_l == 0
    c_k, k_out = run_cli(["key", "add", "--leg", "leg-ktest", "--label", "K1", "--secret", "sk-cli-test-1111", "--json"], emit=False)
    assert c_k == 0
    cred_id = k_out["data"]["credential"]["id"]

    # 1) Manual key update -> status=active resets failure streak
    record_cred_failure(cred_id, "leg-ktest")
    assert peek_cred_failures(cred_id, "leg-ktest") == 1
    c_u, _ = run_cli(["key", "update", cred_id, "--status", "active", "--json"], emit=False)
    assert c_u == 0
    assert peek_cred_failures(cred_id, "leg-ktest") == 0

    # 2) Key already active with stale last_error: _cmd_key_test clears last_error without bumping entity_revision
    with transaction(db_path) as tx:
        update_credential_status(tx, cred_id, status="active", last_error="429 stale")
    with read_connection(db_path) as rx:
        rev_before = get_leg(rx, "leg-ktest")["entity_revision"]
    record_cred_failure(cred_id, "leg-ktest")

    def _ok_http(*_a, **_kw):
        return {"data": [{"id": "gpt-5"}]}, 5.0

    monkeypatch.setattr(cli_lk_atom, "_http_get_json", _ok_http)
    res_active = _cmd_key_test(argparse.Namespace(cred_id=cred_id, timeout=5.0), CLI_ADMIN_CONTEXT)
    assert res_active.data["ok"] is True and res_active.data["reactivated"] is False
    assert peek_cred_failures(cred_id, "leg-ktest") == 0
    with read_connection(db_path) as rx:
        leg_after = get_leg(rx, "leg-ktest")
        assert leg_after["entity_revision"] == rev_before
        assert leg_after["credentials"][0]["last_error"] == ""

    # 3) Concurrent disabled transition during probe is preserved (not overwritten back to active)
    with transaction(db_path) as tx:
        update_credential_status(tx, cred_id, status="cooldown", cooldown_until=9e12, last_error="429")

    def _http_with_disable(*_a, **_kw):
        with transaction(db_path) as tx:
            update_credential_status(tx, cred_id, status="disabled", last_error="admin disabled")
        return {"data": [{"id": "gpt-5"}]}, 5.0

    monkeypatch.setattr(cli_lk_atom, "_http_get_json", _http_with_disable)
    res_dis = _cmd_key_test(argparse.Namespace(cred_id=cred_id, timeout=5.0), CLI_ADMIN_CONTEXT)
    assert res_dis.data["ok"] is True and res_dis.data["reactivated"] is False
    with read_connection(db_path) as rx:
        assert get_leg(rx, "leg-ktest")["credentials"][0]["status"] == "disabled"


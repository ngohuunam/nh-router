"""Unit tests for L4a_cli/cli_clients (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import json
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app.atoms.L0_foundation.crypto_aead import decrypt_secret, hash_token
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L1_persistence.ui_users_store import create_ui_user, load_ui_users, set_client_owner
from app.atoms.L4a_cli.cli_clients import register_commands
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_AUTH,
    EXIT_CONFLICT,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_VALIDATION,
    open_cli_db,
    run_cli,
)
from app.config import get_settings

_REAL_HTTPX_CLIENT = httpx.Client


def _setup_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_file = tmp_path / "clients_test.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("NH_ROUTER_UI_USERS_FILE", str(tmp_path / "data" / "ui_users.json"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-key-for-m3-clients")
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            tx.execute(
                "INSERT INTO templates (id, name, sort_order, created_at, updated_at) "
                "VALUES ('tpl-chuan', 'Chuẩn', 0, 1.0, 1.0)"
            )
    return db_file


def _mock_reload(monkeypatch: pytest.MonkeyPatch, *, online: bool = False) -> list[httpx.Request]:
    calls: list[httpx.Request] = []

    def _handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        if online:
            return httpx.Response(200, json={"ok": True})
        raise httpx.ConnectError("offline", request=req)

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: _REAL_HTTPX_CLIENT(*a, **{**kw, "transport": httpx.MockTransport(_handler)}),
    )
    return calls


def test_client_list_masks_tokens_and_enforces_rbac(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _setup_env(monkeypatch, tmp_path)
    assert callable(register_commands)
    reload_calls = _mock_reload(monkeypatch, online=True)

    for principal in (None, "external_agent", "internal_assistant"):
        if principal is None:
            monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
        else:
            monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", principal)
        code, env = run_cli(["client", "list", "--json"], emit=False)
        assert code == EXIT_OK
        rows = env["data"]["clients"]
        assert any(r["id"] == "cli-assistant" and r["is_internal"] is True for r in rows)
        for row in rows:
            assert row["token"] == ""
            assert row["token_masked"]
            assert set(row["assignments"].keys()) == {"TEXT_TOOL", "VISION", "IMAGE", "VIDEO"}
    assert reload_calls == []

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "proxy_client")
    c_proxy, _ = run_cli(["client", "list", "--json"], emit=False)
    assert c_proxy == EXIT_AUTH


def test_client_add_by_template_id_and_name_and_errors(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)
    reload_calls = _mock_reload(monkeypatch, online=True)

    # Add by template ID
    c1, e1 = run_cli(["client", "add", "--name", "Claude Code", "--template", "tpl-chuan", "--json"], emit=False)
    assert c1 == EXIT_OK
    d1 = e1["data"]
    assert d1["id"].startswith("cli-")
    assert d1["token"].startswith("sk-client-")
    assert d1["token_masked"]
    assert d1["assignments"]["TEXT_TOOL"] == "tpl-chuan"
    assert d1["daemon_synced"] is True
    assert len(reload_calls) == 1

    # Verify DB hash & ciphertext
    with closing(open_cli_db(db_file)) as conn:
        row = conn.execute("SELECT token_hash, token_ciphertext FROM clients WHERE id = ?", (d1["id"],)).fetchone()
        assert row is not None
        assert row[0] == hash_token(d1["token"])
        assert decrypt_secret(row[1]) == d1["token"]

    # Add by template name + explicit --id
    c2, e2 = run_cli(["client", "add", "--id", "cli-cursor", "--name", "Cursor", "--template", "Chuẩn", "--json"], emit=False)
    assert c2 == EXIT_OK
    assert e2["data"]["id"] == "cli-cursor"
    assert e2["data"]["assignments"]["TEXT_TOOL"] == "tpl-chuan"
    assert len(reload_calls) == 2

    # Subsequent client list never leaks plaintext token
    c_list, e_list = run_cli(["client", "list", "--json"], emit=False)
    assert c_list == EXIT_OK
    assert d1["token"] not in json.dumps(e_list)
    assert e2["data"]["token"] not in json.dumps(e_list)

    # Error cases: missing template (3), duplicate name (4), empty name (2), RBAC (5)
    assert run_cli(["client", "add", "--name", "X", "--template", "missing-tpl", "--json"], emit=False)[0] == EXIT_NOT_FOUND
    assert run_cli(["client", "add", "--name", "Cursor", "--template", "tpl-chuan", "--json"], emit=False)[0] == EXIT_CONFLICT
    assert run_cli(["client", "add", "--name", "   ", "--template", "tpl-chuan", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert len(reload_calls) == 2

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    assert run_cli(["client", "add", "--name", "AgentX", "--template", "tpl-chuan", "--json"], emit=False)[0] == EXIT_AUTH


@pytest.mark.parametrize("explicit_users_file", [False, True])
def test_client_delete_prunes_configured_owner_before_id_reuse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, explicit_users_file: bool,
) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)
    reload_calls = _mock_reload(monkeypatch, online=True)
    if explicit_users_file:
        monkeypatch.setenv("NH_ROUTER_UI_USERS_FILE", str(tmp_path / "custom" / "owners.json"))
    else:
        monkeypatch.delenv("NH_ROUTER_UI_USERS_FILE")
    users_path = get_settings().ui_users_path
    assert users_path.parent != db_file.parent
    create_ui_user(users_path, "Owner", "owner")
    set_client_owner(users_path, "cli-owned", "owner")
    set_client_owner(users_path, "cli-assistant", "owner")
    set_client_owner(users_path, "cli-missing", "owner")
    original_store = load_ui_users(users_path)
    add_args = ["client", "add", "--id", "cli-owned", "--name", "Owned", "--template", "tpl-chuan", "--json"]
    assert run_cli(add_args, emit=False)[0] == EXIT_OK

    # Rejected deletions must leave the JSON store and reload count untouched.
    for client_id, expected in (("cli-owned", EXIT_CONFLICT), ("cli-assistant", EXIT_CONFLICT), ("cli-missing", EXIT_NOT_FOUND)):
        assert run_cli(["client", "delete", client_id, "--json"], emit=False)[0] == expected
        assert load_ui_users(users_path) == original_store
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    assert run_cli(["client", "delete", "cli-owned", "--json"], emit=False)[0] == EXIT_AUTH
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL")
    assert len(reload_calls) == 1

    assert run_cli(["client", "toggle", "cli-owned", "--enabled", "false", "--json"], emit=False)[0] == EXIT_OK
    code, envelope = run_cli(["client", "delete", "cli-owned", "--json"], emit=False)
    assert code == EXIT_OK
    assert envelope["data"]["deleted"] is True
    expected_store = {**original_store, "client_owners": {"cli-assistant": "owner", "cli-missing": "owner"}}
    assert load_ui_users(users_path) == expected_store
    with closing(open_cli_db(db_file)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM clients WHERE id = 'cli-owned'").fetchone()[0] == 0
    assert len(reload_calls) == 3

    # Explicit ID reuse must not inherit the deleted client's workspace owner.
    assert run_cli(add_args, emit=False)[0] == EXIT_OK
    assert load_ui_users(users_path) == expected_store


def test_client_toggle_rotate_delete_and_offline_sync(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _setup_env(monkeypatch, tmp_path)
    _mock_reload(monkeypatch, online=False)

    _, added = run_cli(["client", "add", "--id", "cli-demo", "--name", "Demo", "--template", "tpl-chuan", "--json"], emit=False)
    tok1 = added["data"]["token"]
    assert added["data"]["daemon_synced"] is False

    # Rotate token while enabled
    c_rot, e_rot = run_cli(["client", "rotate-token", "cli-demo", "--json"], emit=False)
    assert c_rot == EXIT_OK
    tok2 = e_rot["data"]["token"]
    assert tok2.startswith("sk-client-") and tok2 != tok1

    with closing(open_cli_db(db_file)) as conn:
        row = conn.execute("SELECT token_hash FROM clients WHERE id = 'cli-demo'").fetchone()
        assert row[0] == hash_token(tok2)

    # Cannot delete enabled or internal client -> exit 4
    assert run_cli(["client", "delete", "cli-demo", "--json"], emit=False)[0] == EXIT_CONFLICT
    assert run_cli(["client", "delete", "cli-assistant", "--json"], emit=False)[0] == EXIT_CONFLICT

    # Invalid --enabled -> exit 2; missing client -> exit 3; disable internal -> exit 4
    assert run_cli(["client", "toggle", "cli-demo", "--enabled", "maybe", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["client", "toggle", "cli-missing", "--enabled", "false", "--json"], emit=False)[0] == EXIT_NOT_FOUND
    assert run_cli(["client", "toggle", "cli-assistant", "--enabled", "false", "--json"], emit=False)[0] == EXIT_CONFLICT

    # Disable demo client, rotate fails (4), delete succeeds (0) and cascades assignments
    c_off, e_off = run_cli(["client", "toggle", "cli-demo", "--enabled", "false", "--json"], emit=False)
    assert c_off == EXIT_OK and e_off["data"]["enabled"] is False
    assert run_cli(["client", "rotate-token", "cli-demo", "--json"], emit=False)[0] == EXIT_CONFLICT

    c_del, e_del = run_cli(["client", "delete", "cli-demo", "--json"], emit=False)
    assert c_del == EXIT_OK
    assert e_del["data"]["deleted"] is True and e_del["data"]["client_id"] == "cli-demo"
    assert run_cli(["client", "delete", "cli-demo", "--json"], emit=False)[0] == EXIT_NOT_FOUND

    with closing(open_cli_db(db_file)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM client_assignments WHERE client_id = 'cli-demo'").fetchone()[0] == 0

    # Non-ui_admin RBAC on toggle/rotate/delete -> exit 5
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "internal_assistant")
    assert run_cli(["client", "toggle", "cli-assistant", "--enabled", "true", "--json"], emit=False)[0] == EXIT_AUTH
    assert run_cli(["client", "rotate-token", "cli-assistant", "--json"], emit=False)[0] == EXIT_AUTH
    assert run_cli(["client", "delete", "cli-assistant", "--json"], emit=False)[0] == EXIT_AUTH

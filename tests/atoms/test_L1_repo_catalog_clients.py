"""Tests for L1_persistence/repo_catalog_clients (Atom #7)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.atoms.L0_foundation.crypto_aead import decrypt_secret, hash_token
from app.atoms.L0_foundation.principal_auth import (
    ControlPlanePermissionError,
    InvocationContext,
    Principal,
)
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, init_database
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L1_persistence.repo_catalog_clients import (
    DEFAULT_ERROR_SCRIPT,
    DEFAULT_LEG_CAPABILITIES,
    CatalogConflictError,
    CatalogNotFoundError,
    CatalogValidationError,
    add_leg_credential,
    clean_expired_cooldowns,
    create_client,
    create_leg,
    create_provider,
    delete_client,
    delete_leg,
    delete_leg_credential,
    delete_provider,
    get_client,
    get_credential_secret_for_runtime,
    get_leg,
    get_provider,
    list_catalog,
    list_clients,
    list_wallet_snapshots,
    record_wallet_snapshot,
    reveal_api_key,
    rotate_client_token,
    update_client,
    update_credential_status,
    update_leg,
    update_provider,
)


def _setup_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "catalog.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-repo-catalog-clients-key")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    init_database(db_file)
    return db_file


def _ctx(
    principal: Principal, *, actor: str = "tester", csrf_verified: bool = True
) -> InvocationContext:
    return InvocationContext(
        principal=principal,
        actor_id=actor,
        csrf_verified=csrf_verified,
    )


def test_provider_crud_auto_id_ssrf_and_proto_caps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        with pytest.raises(CatalogValidationError):
            create_provider(
                conn,
                {
                    "name": "Local Bad",
                    "prefix": "LB",
                    "base_url": "http://127.0.0.1:8080/v1",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                },
            )
        with pytest.raises(CatalogValidationError):
            create_provider(
                conn,
                {
                    "name": "Gate Leak",
                    "prefix": "GL",
                    "base_url": "https://api.example.com",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                    "protocol_capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
                },
            )

        p1 = create_provider(
            conn,
            {
                "name": "Anthropic Main",
                "prefix": "ANT",
                "base_url": "https://api.anthropic.com",
                "protocol": "anthropic",
                "auth_mode": "api_key",
                "billing_mode": "topup",
                "topup_url": "https://console.anthropic.com",
                "protocol_capabilities_json": {"supports_auto_caching": True},
            },
            now=100.0,
        )
        assert p1["id"] == "prov-anthropic-main"
        assert p1["protocol_capabilities"] == {"supports_auto_caching": True}
        assert p1["extra"] == {}

        # Duplicate name raises conflict
        with pytest.raises(CatalogConflictError):
            create_provider(
                conn,
                {
                    "name": "Anthropic Main",
                    "prefix": "A2",
                    "base_url": "https://api.anthropic.com",
                    "protocol": "anthropic",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                },
            )

        # Optional strict caps_validator callback is invoked
        called: list[str] = []

        def _strict_cb(caps: object, proto: str) -> None:
            called.append(proto)
            if "bad_key" in dict(caps):  # type: ignore[arg-type]
                raise ValueError("unknown_capability_key: bad_key")

        with pytest.raises(CatalogValidationError, match="unknown_capability_key"):
            update_provider(
                conn,
                p1["id"],
                {"protocol_capabilities": {"bad_key": True}},
                caps_validator=_strict_cb,
            )
        assert called == ["anthropic"]

        updated = update_provider(
            conn,
            p1["id"],
            {"status": "paused", "plan_name": "Pro", "extra": {"tier": 2}},
            now=110.0,
        )
        assert updated["status"] == "paused"
        assert updated["plan_name"] == "Pro"
        assert updated["extra"] == {"tier": 2}

        cat_rev = conn.execute(
            "SELECT catalog_revision FROM routing_state_meta WHERE id = 1"
        ).fetchone()[0]
        assert cat_rev == 3  # initial 1 + create + update

        delete_provider(conn, p1["id"], now=120.0)
        with pytest.raises(CatalogNotFoundError):
            get_provider(conn, p1["id"])


def test_wallet_snapshots_delta_and_anomaly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        prov = create_provider(
            conn,
            {
                "id": "prov-w",
                "name": "Wallet Prov",
                "prefix": "W",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
            now=10.0,
        )
        s1 = record_wallet_snapshot(conn, prov["id"], 1000.0, note="init", now=20.0)
        assert s1["delta_vnd"] == 0.0
        assert s1["is_anomaly"] is False

        s2 = record_wallet_snapshot(conn, prov["id"], 400.0, note="drop", now=30.0)
        assert s2["delta_vnd"] == -600.0
        assert s2["is_anomaly"] is True

        p_after = get_provider(conn, prov["id"])
        assert p_after["last_balance_vnd"] == 400.0
        assert p_after["last_balance_at"] == 30.0

        snaps = list_wallet_snapshots(conn, prov["id"])
        assert [s["balance_vnd"] for s in snaps] == [400.0, 1000.0]


def test_leg_crud_defaults_revisions_and_delete_restrictions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        prov = create_provider(
            conn,
            {
                "id": "prov-a",
                "name": "Provider A",
                "prefix": "ANT",
                "base_url": "https://api.anthropic.com",
                "protocol": "anthropic",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
            now=10.0,
        )
        # Minimal UI payload (omits id, capabilities_json, catalog_capabilities_json, error_script_json)
        leg1 = create_leg(
            conn,
            {
                "provider_id": prov["id"],
                "name": "Sonnet 4.5",
                "model_id": "claude-sonnet-4-5",
                "max_context": 200000,
            },
            now=20.0,
        )
        assert leg1["id"] == "ANT-1"
        assert leg1["enabled"] is True
        assert leg1["entity_revision"] == 1
        assert leg1["key_generation"] == 1
        assert leg1["capabilities"] == DEFAULT_LEG_CAPABILITIES
        assert leg1["catalog_capabilities"] == DEFAULT_LEG_CAPABILITIES
        assert leg1["error_script"] == DEFAULT_ERROR_SCRIPT
        assert leg1["allow_context_up_to"] == 128000

        leg2 = create_leg(
            conn,
            {
                "provider_id": prov["id"],
                "name": "Haiku 4.5",
                "model_id": "claude-haiku-4-5",
                "max_context": 200000,
                "allow_context_up_to": 180000,
                "pricing_json": {"input_per_1m": 1.0},
            },
            now=25.0,
        )
        assert leg2["id"] == "ANT-2"
        assert leg2["pricing"] == {"input_per_1m": 1.0}

        with pytest.raises(CatalogValidationError):
            create_leg(
                conn,
                {
                    "provider_id": prov["id"],
                    "name": "Bad Bounds",
                    "model_id": "m",
                    "max_context": 10000,
                    "allow_context_up_to": 20000,
                },
            )

        # Delete provider blocked while legs exist
        with pytest.raises(CatalogConflictError):
            delete_provider(conn, prov["id"])

        leg1_upd = update_leg(
            conn,
            leg1["id"],
            {"enabled": False, "capabilities_json": {"TEXT": {"supported": True, "mode": "block"}}},
            now=30.0,
        )
        assert leg1_upd["enabled"] is False
        assert leg1_upd["entity_revision"] == 2
        assert leg1_upd["capabilities"]["TEXT"]["mode"] == "block"

        # Insert template_legs reference -> delete_leg blocked
        conn.execute(
            "INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-1', 'Default', 0, 1.0, 1.0)"
        )
        conn.execute(
            "INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-1', ?, 0)",
            (leg1["id"],),
        )
        with pytest.raises(CatalogConflictError):
            delete_leg(conn, leg1["id"])

        delete_leg(conn, leg2["id"], now=35.0)
        with pytest.raises(CatalogNotFoundError):
            get_leg(conn, leg2["id"])


def test_credentials_encryption_key_gen_reveal_rbac_and_cooldowns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        create_provider(
            conn,
            {
                "id": "prov-k",
                "name": "Key Prov",
                "prefix": "KP",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "both",
                "billing_mode": "subscription",
                "quota_exhausted_until": 500.0,
            },
            now=10.0,
        )
        leg = create_leg(
            conn,
            {
                "id": "KP-1",
                "provider_id": "prov-k",
                "name": "Main",
                "model_id": "gpt-4o",
            },
            now=10.0,
        )
        c_api = add_leg_credential(
            conn,
            leg["id"],
            {"cred_type": "api_key", "label": "Primary", "secret": "sk-live-secret-9988"},
            now=15.0,
        )
        c_oauth = add_leg_credential(
            conn,
            leg["id"],
            {
                "cred_type": "oauth",
                "label": "Google OAuth",
                "secret": "ya29.access-token-xyz",
                "oauth_refresh_token": "1//refresh-secret",
                "oauth_email": "ops@example.com",
                "oauth_expires_at": 9999.0,
            },
            now=16.0,
        )
        assert c_api["masked_value"].startswith("sk-") and "9988" in c_api["masked_value"]
        assert c_oauth["masked_value"] == ""
        assert "secret_ciphertext" not in c_api
        assert "oauth_refresh_ciphertext" not in c_oauth

        catalog = list_catalog(conn)
        creds = catalog["legs"][0]["credentials"]
        assert len(creds) == 2
        for cr in creds:
            assert "secret_ciphertext" not in cr
            assert "oauth_refresh_ciphertext" not in cr

        meta, raw_secret = get_credential_secret_for_runtime(conn, c_api["id"])
        assert meta["key_generation"] == 2
        assert raw_secret == "sk-live-secret-9988"

        # Stale key_generation guard
        assert (
            update_credential_status(
                conn,
                c_api["id"],
                status="cooldown",
                cooldown_until=400.0,
                expected_key_generation=1,
            )
            is False
        )
        assert (
            update_credential_status(
                conn,
                c_api["id"],
                status="cooldown",
                cooldown_until=400.0,
                last_error="429 rate limit",
                expected_key_generation=2,
                last_used_at=20.0,
                inc_requests=1,
            )
            is True
        )

        # Reveal RBAC + confirmation + oauth restriction
        with pytest.raises(ControlPlanePermissionError):
            reveal_api_key(conn, _ctx("proxy_client"), c_api["id"], confirmed=True)
        with pytest.raises(ControlPlanePermissionError):
            reveal_api_key(conn, _ctx("external_agent"), c_api["id"], confirmed=True)
        with pytest.raises(ControlPlanePermissionError):
            reveal_api_key(conn, _ctx("internal_assistant"), c_api["id"], confirmed=True)
        with pytest.raises(ControlPlanePermissionError):
            reveal_api_key(
                conn, _ctx("ui_admin", csrf_verified=False), c_api["id"], confirmed=True
            )
        with pytest.raises(CatalogValidationError):
            reveal_api_key(conn, _ctx("ui_admin"), c_api["id"], confirmed=False)
        with pytest.raises(CatalogValidationError):
            reveal_api_key(conn, _ctx("ui_admin"), c_oauth["id"], confirmed=True)

        revealed = reveal_api_key(
            conn, _ctx("ui_admin", actor="admin-1"), c_api["id"], confirmed=True, now=50.0
        )
        assert revealed == "sk-live-secret-9988"
        logs = conn.execute("SELECT cred_id, leg_id, actor, confirmed FROM key_reveal_logs").fetchall()
        assert len(logs) == 1
        assert tuple(logs[0]) == (c_api["id"], leg["id"], "admin-1", 1)

        # Expired cooldowns & provider quota reset
        assert clean_expired_cooldowns(conn, now=350.0) == 0
        reset_count = clean_expired_cooldowns(conn, now=600.0)
        assert reset_count == 2
        assert get_provider(conn, "prov-k")["quota_exhausted_until"] == 0.0
        assert get_leg(conn, leg["id"])["credentials"][0]["status"] == "active"

        delete_leg_credential(conn, c_oauth["id"], now=610.0)
        assert get_leg(conn, leg["id"])["key_generation"] == 4


def test_clients_crud_rbac_rotate_delete_and_snapshot_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        conn.execute(
            "INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-main', 'Main', 0, 1.0, 1.0)"
        )
        with pytest.raises(CatalogNotFoundError):
            create_client(conn, {"name": "Bad", "text_tool_template": "tpl-missing"})

        cli = create_client(
            conn, {"name": "Claude Code", "text_tool_template": "tpl-main"}, now=10.0
        )
        assert cli["id"] == "cli-claude-code"
        assert cli["token"].startswith("sk-client-")
        assert cli["assignments"] == {
            "TEXT_TOOL": "tpl-main",
            "VISION": None,
            "IMAGE": None,
            "VIDEO": None,
        }

        # Token disclosure rules by principal
        with pytest.raises(ControlPlanePermissionError):
            list_clients(conn, _ctx("proxy_client"))

        masked_view = list_clients(conn, _ctx("external_agent"))
        by_id_masked = {c["id"]: c for c in masked_view}
        assert by_id_masked[cli["id"]]["token"] == ""
        assert by_id_masked[cli["id"]]["token_masked"] == cli["token_masked"]

        admin_view = get_client(conn, cli["id"], _ctx("ui_admin", csrf_verified=False))
        assert admin_view["token"] == cli["token"]

        # Internal assistant protections
        with pytest.raises(CatalogConflictError):
            update_client(conn, ASSISTANT_CLIENT_ID, {"enabled": False})
        with pytest.raises(CatalogConflictError):
            update_client(conn, ASSISTANT_CLIENT_ID, {"name": "Renamed"})
        with pytest.raises(CatalogConflictError):
            delete_client(conn, ASSISTANT_CLIENT_ID)

        # Enabled client cannot be deleted; disabled client cannot rotate token
        with pytest.raises(CatalogConflictError):
            delete_client(conn, cli["id"])

        rotated = rotate_client_token(conn, cli["id"], now=20.0)
        assert rotated["token"] != cli["token"]
        row_hash = conn.execute(
            "SELECT token_hash, token_ciphertext FROM clients WHERE id = ?", (cli["id"],)
        ).fetchone()
        assert row_hash[0] == hash_token(rotated["token"])
        assert decrypt_secret(row_hash[1]) == rotated["token"]

        update_client(conn, cli["id"], {"enabled": False, "name": "Claude Code v2"}, now=30.0)
        with pytest.raises(CatalogConflictError):
            rotate_client_token(conn, cli["id"])

        delete_client(conn, cli["id"], now=40.0)
        with pytest.raises(CatalogNotFoundError):
            get_client(conn, cli["id"])

        # Re-create and verify snapshot_ram_cache parity + raw row_factory=None compatibility
        create_client(conn, {"name": "Cursor", "text_tool_template": "tpl-main"}, now=50.0)
        snap = rebuild_snapshot_from_db(conn)
        assert snap.resolve_client("Cursor") is not None
        assert snap.resolve_client("Cursor").assignments["TEXT_TOOL"] == "tpl-main"

    # Also verify row_factory=None works cleanly
    raw_conn = sqlite3.connect(str(db_file))
    try:
        assert raw_conn.row_factory is None
        cat = list_catalog(raw_conn)
        assert isinstance(cat["providers"], list)
        clients = list_clients(raw_conn)
        assert any(c["name"] == "Cursor" and c["token"] == "" for c in clients)
    finally:
        raw_conn.close()


def test_client_unused_capabilities_waiver_persists_and_validates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    with transaction(db_file) as conn:
        conn.execute(
            "INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-main', 'Main', 0, 1.0, 1.0)"
        )
        cli = create_client(conn, {"name": "Waiver App", "text_tool_template": "tpl-main"})
        assert cli["unused_capabilities"] == []
        updated = update_client(conn, cli["id"], {"unused_capabilities": ["VISION", "IMAGE", "VISION"]})
        assert updated["unused_capabilities"] == ["VISION", "IMAGE"]
        assert get_client(conn, cli["id"])["unused_capabilities"] == ["VISION", "IMAGE"]
        for bad in ("VISION", ["TEXT_TOOL"], ["AUDIO"], [1], ["vision"]):
            with pytest.raises(CatalogValidationError):
                update_client(conn, cli["id"], {"unused_capabilities": bad})
        assert update_client(conn, cli["id"], {"unused_capabilities": []})["unused_capabilities"] == []
        assert create_client(
            conn, {"name": "Waiver Image", "text_tool_template": "tpl-main", "unused_capabilities": ["IMAGE"]}
        )["unused_capabilities"] == ["IMAGE"]


def test_transaction_rollback_leaves_no_partial_mutations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with pytest.raises(RuntimeError, match="abort"):
        with transaction(db_file) as conn:
            create_provider(
                conn,
                {
                    "id": "prov-rb",
                    "name": "Rollback Prov",
                    "prefix": "RB",
                    "base_url": "https://api.example.com",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                },
            )
            raise RuntimeError("abort")

    with read_connection(db_file) as conn:
        assert list_catalog(conn)["providers"] == []
        assert conn.execute("SELECT catalog_revision FROM routing_state_meta WHERE id = 1").fetchone()[0] == 1


def test_update_blank_strings_and_non_int_bounds_raise_validation_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    with transaction(db_file) as conn:
        p = create_provider(
            conn,
            {"id": "prov-v", "name": "Valid Prov", "prefix": "VP", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        lg = create_leg(conn, {"id": "VP-1", "provider_id": p["id"], "name": "Valid Leg", "model_id": "gpt-4o"})

        for bad_prov in ({"name": "   "}, {"prefix": ""}, {"name": None}, {"poll_interval_sec": None}, {"quota_limit": float("nan")}):
            with pytest.raises(CatalogValidationError):
                update_provider(conn, p["id"], bad_prov)

        for bad_leg in ({"name": ""}, {"model_id": "   "}, {"max_context": None}, {"max_output": True}):
            with pytest.raises(CatalogValidationError):
                update_leg(conn, lg["id"], bad_leg)

        for bad_create in ({"provider_id": p["id"], "name": "L", "model_id": "m", "max_context": None}, {"provider_id": p["id"], "name": "L", "model_id": "m", "max_output": True}):
            with pytest.raises(CatalogValidationError):
                create_leg(conn, bad_create)

        assert get_provider(conn, p["id"])["name"] == "Valid Prov"
        assert get_leg(conn, lg["id"])["model_id"] == "gpt-4o"


def test_m7_r1_provider_protocol_switch_and_strict_bool_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import create_client, update_client

    db_file = _setup_db(tmp_path, monkeypatch)
    with transaction(db_file) as conn:
        # Bug 4: Switching protocol="other" (with origin_protocol="anthropic") -> "openai" clears stale override
        p = create_provider(
            conn,
            {
                "id": "prov-b4",
                "name": "Bridge4",
                "prefix": "B4",
                "base_url": "https://api.example.com",
                "protocol": "other",
                "auth_mode": "api_key",
                "billing_mode": "topup",
                "protocol_capabilities": {"origin_protocol": "anthropic"},
            },
        )
        p_openai = update_provider(conn, p["id"], {"protocol": "openai"})
        assert "origin_protocol" not in p_openai["protocol_capabilities"]

        # Bug 5: Strict boolean parsing on enabled ("false"/"0"/"no"/"off" -> False, "maybe" -> CatalogValidationError)
        lg = create_leg(conn, {"id": "B4-1", "provider_id": p["id"], "name": "L1", "model_id": "gpt-4o", "enabled": "false"})
        assert lg["enabled"] is False
        assert update_leg(conn, lg["id"], {"enabled": "0"})["enabled"] is False
        assert update_leg(conn, lg["id"], {"enabled": "on"})["enabled"] is True
        with pytest.raises(CatalogValidationError):
            create_leg(conn, {"id": "B4-bad", "provider_id": p["id"], "name": "Lbad", "model_id": "gpt-4o", "enabled": "maybe"})
        with pytest.raises(CatalogValidationError):
            update_leg(conn, lg["id"], {"enabled": "maybe"})

        conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-b5', 'T', 0, 1.0, 1.0)")
        cli = create_client(conn, {"id": "cli-b5", "name": "CliB5", "text_tool_template": "tpl-b5", "enabled": "no"})
        assert cli["enabled"] is False
        assert update_client(conn, cli["id"], {"enabled": "yes"})["enabled"] is True
        assert update_client(conn, cli["id"], {"enabled": "off"})["enabled"] is False
        with pytest.raises(CatalogValidationError):
            create_client(conn, {"id": "cli-bad", "name": "CliBad", "text_tool_template": "tpl-b5", "enabled": "maybe"})
        with pytest.raises(CatalogValidationError):
            update_client(conn, cli["id"], {"enabled": "maybe"})


def test_m7_r2_bug10_rotate_client_token_rejects_weak_bool_and_whitespace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import create_client

    db_file = _setup_db(tmp_path, monkeypatch)
    with transaction(db_file) as conn:
        conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-r2', 'T', 0, 1.0, 1.0)")
        cli = create_client(conn, {"id": "cli-r2", "name": "CliR2", "text_tool_template": "tpl-r2"})
        for bad_tok in ("   ", "a", "too-short-15chr", True, 12345, "has space 12345678", "ctrl\n123456789012"):
            with pytest.raises(CatalogValidationError):
                rotate_client_token(conn, cli["id"], new_token=bad_tok)  # type: ignore[arg-type]
        rot = rotate_client_token(conn, cli["id"], new_token="sk-client-strong-token-1234")
        assert rot["token"] == "sk-client-strong-token-1234"

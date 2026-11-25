"""Unit tests for L1_persistence/repo_catalog_creds."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError, InvocationContext
from app.atoms.L1_persistence.repo_catalog_creds import (
    add_leg_credential,
    clean_expired_cooldowns,
    clone_leg_credential,
    clone_leg_credentials_from_leg,
    delete_leg_credential,
    get_credential_secret_for_runtime,
    reveal_api_key,
    update_credential_status,
)
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_cred_add_runtime_decrypt_reveal_and_audit(tmp_path: Path) -> None:
    db = tmp_path / "creds.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1",
                "name": "P1",
                "prefix": "P",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(conn, {"provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        cred = add_leg_credential(conn, "P-1", {"label": "primary", "secret": "sk-real-key-987654321"})
        assert cred["key_generation"] == 2
        row, plain = get_credential_secret_for_runtime(conn, cred["id"])
        assert plain == "sk-real-key-987654321"
        assert row["label"] == "primary"

        with pytest.raises(ControlPlanePermissionError):
            reveal_api_key(conn, InvocationContext("external_agent", "ag:1"), cred["id"], confirmed=True)
        revealed = reveal_api_key(conn, InvocationContext("ui_admin", "ui:local", csrf_verified=True), cred["id"], confirmed=True)
        assert revealed == "sk-real-key-987654321"


def test_cred_generation_guard_cooldown_cleanup_and_delete(tmp_path: Path) -> None:
    db = tmp_path / "creds2.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1",
                "name": "P1",
                "prefix": "P",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(conn, {"provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        cred = add_leg_credential(conn, "P-1", {"label": "k1", "secret": "sk-test-abcdef12345"})
        assert update_credential_status(conn, cred["id"], status="cooldown", cooldown_until=50.0, expected_key_generation=999) is False
        assert update_credential_status(conn, cred["id"], status="cooldown", cooldown_until=50.0, expected_key_generation=2) is True
        assert clean_expired_cooldowns(conn, now=100.0) == 1
        delete_leg_credential(conn, cred["id"])
        assert conn.execute("SELECT key_generation FROM legs WHERE id = 'P-1'").fetchone()[0] == 3


def test_m7_r2_bug8_update_status_redacts_last_error_and_strict_reveal(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError

    db = tmp_path / "creds_r2.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        cred = add_leg_credential(conn, "P-1", {"label": "k1", "secret": "sk-test-abcdef12345"})
        update_credential_status(conn, cred["id"], last_error="HTTP 401: Bearer sk-ant-real-secret-9999")
        stored = conn.execute("SELECT last_error FROM leg_credentials WHERE id = ?", (cred["id"],)).fetchone()[0]
        assert "sk-ant-real-secret-9999" not in stored
        assert "[REDACTED]" in stored
        admin = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
        for bad_conf in ("false", "true", 1, False):
            with pytest.raises(CatalogValidationError):
                reveal_api_key(conn, admin, cred["id"], confirmed=bad_conf)  # type: ignore[arg-type]


def test_clone_leg_credential_same_and_cross_provider(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError

    db = tmp_path / "creds_clone.db"
    init_database(db)
    with transaction(db) as conn:
        for pid, pfx in (("p1", "P"), ("p2", "Q")):
            create_provider(
                conn,
                {"id": pid, "name": pid, "prefix": pfx, "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
            )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "m2"})
        create_leg(conn, {"id": "Q-1", "provider_id": "p2", "name": "Q1", "model_id": "m3"})
        c1 = add_leg_credential(conn, "P-1", {"label": "Main", "secret": "sk-shared-secret-12345"})
        cloned = clone_leg_credential(conn, "P-2", c1["id"], label="Main Copy")
        assert cloned["id"] != c1["id"]
        assert cloned["leg_id"] == "P-2"
        assert cloned["label"] == "Main Copy"
        assert cloned["key_fingerprint"] == c1["key_fingerprint"]
        _, plain = get_credential_secret_for_runtime(conn, cloned["id"])
        assert plain == "sk-shared-secret-12345"

        create_leg(conn, {"id": "P-3", "provider_id": "p1", "name": "L3", "model_id": "m4"})
        many = clone_leg_credentials_from_leg(conn, "P-3", "P-1")
        assert len(many) == 1
        assert get_credential_secret_for_runtime(conn, many[0]["id"])[1] == "sk-shared-secret-12345"

        with pytest.raises(CatalogValidationError):
            clone_leg_credential(conn, "Q-1", c1["id"])
        with pytest.raises(CatalogValidationError):
            clone_leg_credentials_from_leg(conn, "Q-1", "P-1")


def test_cred_turn_limit_add_clone_and_update(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_creds import update_leg_credential

    db = tmp_path / "creds_tl.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "m2"})
        c1 = add_leg_credential(conn, "P-1", {"label": "K1", "secret": "sk-turn-key-12345", "max_requests_per_turn": 20})
        assert (c1["max_requests_per_turn"], c1["allow_requests_per_turn"]) == (20, 18)
        cloned = clone_leg_credential(conn, "P-2", c1["id"])
        assert (cloned["max_requests_per_turn"], cloned["allow_requests_per_turn"]) == (20, 18)
        upd = update_leg_credential(conn, c1["id"], {"label": "K1-v2", "max_requests_per_turn": 15, "allow_requests_per_turn": 14})
        assert upd["label"] == "K1-v2"
        assert (upd["max_requests_per_turn"], upd["allow_requests_per_turn"]) == (15, 14)
        cleared = update_leg_credential(conn, c1["id"], {"max_requests_per_turn": None})
        assert (cleared["max_requests_per_turn"], cleared["allow_requests_per_turn"]) == (None, None)

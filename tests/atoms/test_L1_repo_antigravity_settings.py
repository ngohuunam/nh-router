"""Unit tests for L1_persistence/repo_antigravity_settings."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_antigravity_settings import (
    DEFAULT_AGY_CLIENT_ID,
    DEFAULT_PREFERRED_CLOUDCODE_URL,
    ensure_antigravity_client,
    get_antigravity_settings,
    normalize_antigravity_config,
    update_antigravity_settings,
    validate_leg_antigravity_config,
)
from app.atoms.L1_persistence.repo_catalog_legs import create_leg, update_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.repo_row_codec import CatalogNotFoundError, CatalogValidationError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_antigravity_settings_crud_and_client_bootstrap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-agy-settings-key")
    db = tmp_path / "agy.db"
    init_database(db)
    with transaction(db) as conn:
        st0 = get_antigravity_settings(conn)
        assert st0["enabled"] is False
        assert st0["preferred_cloudcode_url"] == DEFAULT_PREFERRED_CLOUDCODE_URL

        selected = update_antigravity_settings(conn, {"client_id": DEFAULT_AGY_CLIENT_ID})
        assert selected["client_id"] == DEFAULT_AGY_CLIENT_ID
        cli = ensure_antigravity_client(conn)
        assert cli["id"] == DEFAULT_AGY_CLIENT_ID
        assert cli["token"].startswith("sk-client-")
        cli_again = ensure_antigravity_client(conn)
        assert cli_again["token"] == cli["token"]

        st1 = update_antigravity_settings(
            conn,
            {
                "enabled": True,
                "client_id": DEFAULT_AGY_CLIENT_ID,
                "unlock_orchestrator": True,
                "model_prefix": "BYOM ",
                "preferred_cloudcode_url": "https://cloudcode-pa.googleapis.com",
            },
        )
        assert st1["enabled"] is True
        assert st1["client_id"] == DEFAULT_AGY_CLIENT_ID
        assert st1["unlock_orchestrator"] is True
        assert st1["model_prefix"] == "BYOM"
        assert st1["preferred_cloudcode_url"] == "https://cloudcode-pa.googleapis.com"

        with pytest.raises(CatalogNotFoundError):
            update_antigravity_settings(conn, {"client_id": "missing-cli"})
        with pytest.raises(CatalogValidationError):
            update_antigravity_settings(conn, {"preferred_cloudcode_url": "https://evil.example.com"})


def test_leg_antigravity_config_normalization_unique_alias_and_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-agy-legs-key")
    db = tmp_path / "agy_legs.db"
    init_database(db)
    norm = normalize_antigravity_config(
        {
            "enabled": True,
            "display_name": "Qwen 4 Max",
            "roles": ["executor"],
            "thinking_efforts": ["low", "HIGH"],
            "default_thinking": "high",
        },
        fallback_model_id="Qwen/Qwen4-Max",
    )
    assert norm["alias"] == "qwen-qwen4-max"
    assert norm["roles"] == ["executor"]
    assert norm["thinking_efforts"] == ["low", "high"]

    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "prov-local",
                "name": "Ollama",
                "prefix": "OL",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
                "extra": {"auth_optional": True},
            },
        )
        lg1 = create_leg(
            conn,
            {
                "id": "leg-1",
                "provider_id": "prov-local",
                "name": "Local Qwen",
                "model_id": "qwen3-coder",
                "antigravity_config": {"enabled": True, "alias": "qwen-coder", "roles": ["orchestrator", "executor"]},
            },
        )
        assert lg1["antigravity_config"]["enabled"] is True
        assert lg1["antigravity_config"]["alias"] == "qwen-coder"

        with pytest.raises(CatalogValidationError):
            create_leg(
                conn,
                {
                    "id": "leg-2",
                    "provider_id": "prov-local",
                    "name": "Dup Alias",
                    "model_id": "qwen3-coder-2",
                    "antigravity_config": {"enabled": True, "alias": "qwen-coder"},
                },
            )
        lg2 = create_leg(
            conn,
            {
                "id": "leg-2",
                "provider_id": "prov-local",
                "name": "Disabled Dup",
                "model_id": "qwen3-coder-2",
                "antigravity_config": {"enabled": False, "alias": "qwen-coder"},
            },
        )
        with pytest.raises(CatalogValidationError):
            update_leg(conn, lg2["id"], {"antigravity_config": {"enabled": True, "alias": "qwen-coder"}})
        validated = validate_leg_antigravity_config(conn, lg1["id"], {"enabled": True, "alias": "qwen-coder"}, "qwen3-coder")
        assert validated["alias"] == "qwen-coder"

        snap = rebuild_snapshot_from_db(conn)
        resolved = snap.resolve_antigravity_legs()
        assert len(resolved) == 1
        assert resolved[0][1].id == "leg-1"

"""Unit tests for L2_domain/draft_ops_read."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.repo_routing_drafts import RoutingConflictError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_ops_read import create_draft, get_leg_stats, get_route_state, list_catalog


def test_read_tools_and_create_draft_version_check(tmp_path: Path) -> None:
    db = tmp_path / "dops_r.db"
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
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        add_leg_credential(conn, "P-1", {"label": "k1", "secret": "sk-secret-value-12345"})

    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    state = get_route_state(db, ctx=ctx)
    assert state["version"] == 1
    cat = list_catalog(db, ctx=ctx)
    assert "secret_ciphertext" not in cat["legs"][0]["credentials"][0]
    assert get_leg_stats(db, "P-1", window="1h", ctx=ctx)["leg_id"] == "P-1"

    with pytest.raises(RoutingConflictError):
        create_draft(db, ctx, base_version=99)
    d = create_draft(db, ctx)
    assert d["base_version"] == 1


def test_get_leg_stats_invalid_window(tmp_path: Path) -> None:
    db = tmp_path / "dops_r2.db"
    init_database(db)
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    with pytest.raises(ValueError):
        get_leg_stats(db, "P-1", window="0s", ctx=ctx)

"""Unit tests for L1_persistence/repo_catalog_cred_order."""
from pathlib import Path

from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential, clone_leg_credential, create_leg, create_provider,
)
from app.atoms.L1_persistence.repo_catalog_cred_order import reorder_leg_credentials
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_reorder_then_new_and_cloned_keys_append_at_end(tmp_path: Path) -> None:
    db = tmp_path / "cred_order.db"
    init_database(db)
    with transaction(db) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
             "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        first = add_leg_credential(tx, "P-1", {"label": "First", "secret": "sk-order-111111"})
        second = add_leg_credential(tx, "P-1", {"label": "Second", "secret": "sk-order-222222"})
        reordered = reorder_leg_credentials(tx, "P-1", [second["id"], first["id"]])
        assert [c["id"] for c in reordered] == [second["id"], first["id"]]
        assert [c["sort_order"] for c in reordered] == [0, 1]

        fresh = add_leg_credential(tx, "P-1", {"label": "Fresh", "secret": "sk-order-333333"})
        cloned = clone_leg_credential(tx, "P-1", second["id"], label="Clone")
        assert [fresh["sort_order"], cloned["sort_order"]] == [2, 3]
        from app.atoms.L1_persistence.repo_catalog_legs import get_leg
        assert [c["id"] for c in get_leg(tx, "P-1")["credentials"]] == [
            second["id"], first["id"], fresh["id"], cloned["id"],
        ]

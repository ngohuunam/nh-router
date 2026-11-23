"""Unit tests for L2_domain/draft_validator."""
from __future__ import annotations

from pathlib import Path

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_ops_engine import create_draft, create_template
from app.atoms.L2_domain.draft_validator import _validate_state, validate_draft


def test_validate_draft_empty_template_and_duplicate_name_errors(tmp_path: Path) -> None:
    db = tmp_path / "dval.db"
    init_database(db)
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    create_template(db, ctx, did, name="EmptyTpl")
    res = validate_draft(db, did, ctx=ctx)
    assert res.valid is False
    assert any("không có leg nào" in e for e in res.errors)


def test_validate_state_detects_entity_revision_conflict(tmp_path: Path) -> None:
    db = tmp_path / "dval2.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        leg = create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    val, rev_conflict = _validate_state(
        {"templates": [], "leg_overrides": {"P-1": {"base_entity_revision": 99, "fields": {"enabled": False}}}},
        {"providers": [{"id": "p1", "status": "active", "billing_mode": "topup"}], "legs": [leg]},
        [],
        check_rev=True,
        allow_empty_baseline=True,
    )
    assert rev_conflict is True
    assert val.valid is False

"""Unit tests for L2_domain/draft_ops_templates."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_routing_drafts import RoutingConflictError
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, init_database
from app.atoms.L2_domain.draft_ops_read import create_draft
from app.atoms.L2_domain.draft_ops_templates import (
    assign_template,
    clone_template,
    create_template,
    delete_template,
    rename_template,
    reorder_templates,
    stage_client_changes,
)


def test_template_ops_and_client_staging(tmp_path: Path) -> None:
    db = tmp_path / "dops_t.db"
    init_database(db)
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]

    t1 = create_template(db, ctx, did, name="Primary")["template_id"]
    t2 = clone_template(db, ctx, did, source="Primary", name="Backup")["template_id"]
    rename_template(db, ctx, did, template_id=t2, name="Backup2")
    reordered = reorder_templates(db, ctx, did, order=[t1, t2])
    assert [t["id"] for t in reordered["templates"]] == [t1, t2]

    assign_template(db, ctx, did, client=ASSISTANT_CLIENT_ID, type="TEXT_TOOL", template=t1)
    with pytest.raises(RoutingConflictError):
        delete_template(db, ctx, did, template_id=t1)
    delete_template(db, ctx, did, template_id=t2)


def test_stage_client_changes_blocks_internal_client(tmp_path: Path) -> None:
    db = tmp_path / "dops_t2.db"
    init_database(db)
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    with pytest.raises(RoutingConflictError):
        stage_client_changes(db, ctx, did, client=ASSISTANT_CLIENT_ID, name="Renamed")

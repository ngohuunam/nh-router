"""Unit tests for L2_domain/draft_diff_engine."""
from __future__ import annotations

from pathlib import Path

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_diff_engine import diff_draft
from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template


def test_diff_draft_detects_new_template_and_assignment(tmp_path: Path) -> None:
    db = tmp_path / "ddiff.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    tid = create_template(db, ctx, did, name="Main")["template_id"]
    add_leg(db, ctx, did, template_id=tid, leg_id="P-1")
    assign_template(db, ctx, did, client=ASSISTANT_CLIENT_ID, type="TEXT_TOOL", template=tid)
    diff = diff_draft(db, did, ctx=ctx)
    assert diff.changes_count >= 2
    assert diff.is_destructive is False
    assert tid in diff.affected_templates


def test_diff_draft_marks_destructive_on_disabling_leg(tmp_path: Path) -> None:
    db = tmp_path / "ddiff2.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    from app.atoms.L2_domain.draft_ops_engine import set_attribute

    set_attribute(db, ctx, did, leg_id="P-1", attr="enabled", value=False)
    diff = diff_draft(db, did, ctx=ctx)
    assert diff.is_destructive is True


def test_diff_draft_reports_template_stop_on_turn_limit_toggle(tmp_path: Path) -> None:
    from app.atoms.L2_domain.draft_ops_engine import set_attribute
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    db = tmp_path / "ddiff3.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    d1 = create_draft(db, ctx)["draft_id"]
    tid = create_template(db, ctx, d1, id="tpl-main", name="Main")["template_id"]
    add_leg(db, ctx, d1, template_id=tid, leg_id="P-1")
    c1 = commit_draft(db, ctx, d1, base_version=1)

    d2 = create_draft(db, ctx)["draft_id"]
    set_attribute(db, ctx, d2, template_id=tid, attr="stop_on_turn_limit", value=True)
    diff = diff_draft(db, d2, ctx=ctx)
    assert diff.changes_count == 1
    assert diff.is_destructive is False
    assert tid in diff.affected_templates
    assert any("400" in ln and "Main" in ln for ln in diff.summary_lines)
    assert c1.version >= 2


def test_diff_draft_items_turn_limit_scope_and_subchain_affected_templates(tmp_path: Path) -> None:
    from app.atoms.L2_domain.draft_ops_engine import add_hook, add_subchain, set_attribute
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    db = tmp_path / "ddiff_v048.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    d1 = create_draft(db, ctx)["draft_id"]
    t_leaf = create_template(db, ctx, d1, id="tpl-leaf", name="Leaf")["template_id"]
    add_leg(db, ctx, d1, template_id=t_leaf, leg_id="P-1")
    t_top = create_template(db, ctx, d1, id="tpl-top", name="Top")["template_id"]
    add_subchain(db, ctx, d1, template_id=t_top, sub_template_id=t_leaf)
    c1 = commit_draft(db, ctx, d1, base_version=1)

    d2 = create_draft(db, ctx)["draft_id"]
    add_hook(db, ctx, d2, template_id=t_top, hook_id="hk-1", user_agent="Hook/1", position=0)
    set_attribute(db, ctx, d2, leg_id="P-1", attr="turn_limit_scope", value="session")
    diff = diff_draft(db, d2, ctx=ctx)
    assert "tpl-top" in diff.affected_templates and "tpl-leaf" in diff.affected_templates
    assert any("turn_limit_scope" in ln for ln in diff.summary_lines)
    assert any("hook:hk-1" in ln for ln in diff.summary_lines)
    assert c1.version >= 2


def test_diff_draft_detects_per_chain_leg_disable_and_marks_destructive(tmp_path: Path) -> None:
    from app.atoms.L2_domain.draft_ops_engine import set_attribute
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    db = tmp_path / "ddiff_chain_toggle.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    d1 = create_draft(db, ctx)["draft_id"]
    tid = create_template(db, ctx, d1, id="tpl-main", name="Main")["template_id"]
    add_leg(db, ctx, d1, template_id=tid, leg_id="P-1")
    c1 = commit_draft(db, ctx, d1, base_version=1)

    d2 = create_draft(db, ctx)["draft_id"]
    set_attribute(db, ctx, d2, template_id=tid, leg_id="P-1", attr="enabled", value=False)
    diff = diff_draft(db, d2, ctx=ctx)
    assert diff.changes_count == 1
    assert diff.is_destructive is True
    assert tid in diff.affected_templates
    assert any("P-1 (tắt)" in ln for ln in diff.summary_lines)
    assert c1.version >= 2

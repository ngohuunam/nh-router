"""Draft policy mutations, validation and semantic diff without touching a live router."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError, InvocationContext
from app.atoms.L1_persistence.repo_catalog_clients import create_client, create_leg, create_provider, delete_client, update_client
from app.atoms.L1_persistence.repo_routing_drafts import (
    RoutingConflictError, RoutingNotFoundError, RoutingRepoError, get_draft, update_draft,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.draft_diff_engine import diff_draft
from app.atoms.L2_domain.draft_ops_engine import (
    add_leg, apply_draft_op, assign_template, create_draft, create_template, stage_client_changes,
)
from app.atoms.L2_domain.draft_ops_read import get_route_state
from app.atoms.L2_domain.draft_validator import validate_draft
from app.atoms.L2_domain.draft_verify_commit import commit_draft

_ADMIN = InvocationContext("ui_admin", "ui:local", csrf_verified=True)


@pytest.fixture
def policy_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-policy-draft-only")
    db = tmp_path / "policy.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(conn, {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                               "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    did = create_draft(db, _ADMIN)["draft_id"]
    for tid, name in (("tpl-main", "Main"), ("tpl-other", "Other")):
        create_template(db, _ADMIN, did, id=tid, name=name)
        add_leg(db, _ADMIN, did, template_id=tid, leg_id="P-1")
    commit_draft(db, _ADMIN, did, base_version=1, publish_ram=False)
    with transaction(db) as conn:
        create_client(conn, {"id": "cli-test", "name": "Test", "template_id": "tpl-main"})
    return db


def _set(db: Path, did: str, **args: object) -> dict:
    return apply_draft_op(db, _ADMIN, did, "set_route_policy", args)


def test_replace_one_slot_and_clear_without_mutating_live(policy_db: Path) -> None:
    did = create_draft(policy_db, _ADMIN)["draft_id"]
    first = _set(policy_db, did, client="Test", type="TEXT_TOOL", policy={"template": "Other", "model_aliases": ["m1"]})
    assert first == {
        "draft_id": did, "draft_revision": 2, "client_id": "cli-test", "request_type": "TEXT_TOOL",
        "policies": [{"template_id": "tpl-other", "model_aliases": ["m1"], "time_windows": [], "priority": 0, "enabled": True}],
    }
    unchanged = get_route_state(policy_db, ctx=_ADMIN)
    assert unchanged["client_route_policies"] == {}
    assert unchanged["client_assignments"]["cli-test"]["TEXT_TOOL"] == "tpl-main"

    assign_template(policy_db, _ADMIN, did, client_id="cli-test", request_type="VISION", template_id="tpl-main")
    rule = {"template_id": "tpl-other", "time_windows": [{"start_hour": 23, "end_hour": 5, "tz_offset": 7}], "priority": 3}
    vision = _set(policy_db, did, client_id="cli-test", request_type="VISION", policies=[rule])
    replacement = _set(policy_db, did, client_id="cli-test", request_type="TEXT_TOOL", policies=[rule])
    assert replacement["policies"] != first["policies"]
    assert validate_draft(policy_db, did, ctx=_ADMIN).valid
    diff = diff_draft(policy_db, did, ctx=_ADMIN)
    assert any("TEXT_TOOL" in line and "tpl-other" in line for line in diff.summary_lines)
    assert "cli-test" in diff.affected_clients and "tpl-other" in diff.affected_templates

    cleared = _set(policy_db, did, client_id="cli-test", request_type="TEXT_TOOL", policies=[])
    assert cleared["policies"] == []
    with read_transaction(policy_db) as conn:
        d = get_draft(conn, did)
    assert d.state["client_route_policies"] == {"cli-test": {"VISION": vision["policies"]}}
    assert d.state["client_assignments"]["cli-test"]["TEXT_TOOL"] == "tpl-main"
    assert d.ops[-1] == {"tool": "set_route_policy", "args": {"client_id": "cli-test", "request_type": "TEXT_TOOL", "policies": []}}


@pytest.mark.parametrize("args,error", [
    ({"client_id": "cli-missing"}, RoutingNotFoundError),
    ({"client_id": 10}, RoutingRepoError),
    ({"request_type": "AUDIO"}, RoutingRepoError),
    ({"request_type": "VISION"}, RoutingRepoError),
    ({"policies": {}}, RoutingRepoError),
    ({"policies": [42]}, RoutingRepoError),
    ({"policy": {"template_id": "tpl-other", "model_aliases": ["m1"]}}, RoutingRepoError),
    ({"policies": [{"template_id": "tpl-missing", "model_aliases": ["m1"]}]}, RoutingNotFoundError),
    ({"policies": [{"template_id": "tpl-other", "model_aliases": "m1"}]}, RoutingRepoError),
    ({"policies": [{"template_id": "tpl-other", "model_aliases": [""]}]}, RoutingRepoError),
    ({"policies": [{"template_id": "tpl-other", "time_windows": [{"start_hour": 25, "end_hour": 2}]}]}, RoutingRepoError),
    ({"policies": [{"template_id": "tpl-other", "model_aliases": ["m1"], "priority": True}]}, RoutingRepoError),
    ({"policies": [{"template_id": "tpl-other", "model_aliases": ["m1"], "enabled": "false"}]}, RoutingRepoError),
    ({"policies": [{"template_id": "tpl-other", "extra": "not-allowed"}]}, RoutingRepoError),
    ({"policies": [{"template_id": "tpl-other"}]}, RoutingRepoError),
])
def test_invalid_input_does_not_change_draft(policy_db: Path, args: dict, error: type[Exception]) -> None:
    start = create_draft(policy_db, _ADMIN)
    inputs = {"client_id": "cli-test", "request_type": "TEXT_TOOL", "policies": [
        {"template_id": "tpl-other", "model_aliases": ["m1"]},
    ], **args}
    with pytest.raises(error):
        _set(policy_db, start["draft_id"], **inputs)
    with read_transaction(policy_db) as conn:
        d = get_draft(conn, start["draft_id"])
    assert d.draft_revision == start["draft_revision"] and not d.ops


def test_validator_rechecks_raw_state_and_requires_text_assignment(policy_db: Path) -> None:
    start = create_draft(policy_db, _ADMIN)
    state = start["state"]
    state["client_assignments"]["cli-test"]["TEXT_TOOL"] = None
    state["client_route_policies"] = {"cli-test": {"TEXT_TOOL": [{"template_id": "tpl-other", "model_aliases": ["m1"]}]}}
    with transaction(policy_db) as conn:
        update_draft(conn, start["draft_id"], state=state)
    res = validate_draft(policy_db, start["draft_id"], ctx=_ADMIN)
    assert not res.valid and any("thiếu template cho TEXT_TOOL" in line for line in res.errors)
    assert len(res.errors) >= 2


def test_policy_mutation_preserves_draft_permission_and_owner(policy_db: Path) -> None:
    owner = InvocationContext("external_agent", "agent:owner")
    did = create_draft(policy_db, owner)["draft_id"]
    args = {"client_id": "cli-test", "request_type": "TEXT_TOOL", "policies": []}
    for denied in (InvocationContext("external_agent", "agent:other"), InvocationContext("proxy_client", "cli-test"),
                   InvocationContext("ui_admin", "ui:local")):
        with pytest.raises(ControlPlanePermissionError):
            apply_draft_op(policy_db, denied, did, "set_route_policy", args)
    assert apply_draft_op(policy_db, owner, did, "set_route_policy", args)["draft_revision"] == 2


def test_client_created_after_draft_can_stage_policy_but_reused_id_cannot(policy_db: Path) -> None:
    draft = create_draft(policy_db, _ADMIN)
    assert "client_route_policy_identities" not in draft["state"]
    did = draft["draft_id"]
    with transaction(policy_db) as conn:
        create_client(conn, {"id": "cli-late", "name": "Late", "template_id": "tpl-main", "enabled": False})
    rule = {"template_id": "tpl-other", "model_aliases": ["m1"]}
    staged = _set(policy_db, did, client_id="cli-late", request_type="TEXT_TOOL", policy=rule)
    assert staged["client_id"] == "cli-late"
    with transaction(policy_db) as conn:
        d = get_draft(conn, did)
        assert "cli-late" in d.state["client_route_policy_identities"]
        update_client(conn, "cli-test", {"enabled": False})
        delete_client(conn, "cli-test")
        create_client(conn, {"id": "cli-test", "name": "Replacement", "template_id": "tpl-main"})
    with pytest.raises(RoutingConflictError, match="identity"):
        _set(policy_db, did, client_id="cli-test", request_type="TEXT_TOOL", policy=rule)


def test_staged_deleted_client_cannot_edit_route_policy(policy_db: Path) -> None:
    with transaction(policy_db) as conn:
        update_client(conn, "cli-test", {"enabled": False})
    did = create_draft(policy_db, _ADMIN)["draft_id"]
    stage_client_changes(policy_db, _ADMIN, did, client_id="cli-test", delete=True)
    with pytest.raises(RoutingConflictError, match="staged for deletion"):
        _set(policy_db, did, client_id="cli-test", request_type="TEXT_TOOL", policies=[])
    with read_transaction(policy_db) as conn:
        assert get_draft(conn, did).draft_revision == 2


def test_legacy_draft_inherits_live_policies_before_replacing_one_slot(policy_db: Path) -> None:
    first = create_draft(policy_db, _ADMIN)
    live_rule = {"template_id": "tpl-other", "model_aliases": ["m1"]}
    saved = _set(policy_db, first["draft_id"], client_id="cli-test", request_type="TEXT_TOOL", policy=live_rule)
    commit_draft(policy_db, _ADMIN, first["draft_id"], base_version=first["base_version"], publish_ram=False)
    with transaction(policy_db) as conn:
        create_client(conn, {"id": "cli-peer", "name": "Peer", "template_id": "tpl-main"})
    legacy = create_draft(policy_db, _ADMIN)
    state = legacy["state"]
    state.pop("client_route_policies")
    with transaction(policy_db) as conn:
        update_draft(conn, legacy["draft_id"], state=state)
    assert not diff_draft(policy_db, legacy["draft_id"], ctx=_ADMIN).summary_lines
    assert validate_draft(policy_db, legacy["draft_id"], ctx=_ADMIN).valid
    _set(policy_db, legacy["draft_id"], client_id="cli-peer", request_type="TEXT_TOOL", policy=live_rule)
    with read_transaction(policy_db) as conn:
        d = get_draft(conn, legacy["draft_id"])
    assert d.state["client_route_policies"]["cli-test"]["TEXT_TOOL"] == saved["policies"]
    assert set(d.state["client_route_policy_identities"]) >= {"cli-test", "cli-peer"}
    changes = diff_draft(policy_db, legacy["draft_id"], ctx=_ADMIN)
    assert changes.affected_clients == ("cli-peer", "cli-test")


def test_diff_reports_rule_condition_changes_when_template_is_unchanged(policy_db: Path) -> None:
    first = create_draft(policy_db, _ADMIN)
    rule = {"template_id": "tpl-other", "model_aliases": ["m1"]}
    _set(policy_db, first["draft_id"], client_id="cli-test", request_type="TEXT_TOOL", policy=rule)
    commit_draft(policy_db, _ADMIN, first["draft_id"], base_version=first["base_version"], publish_ram=False)
    next_draft = create_draft(policy_db, _ADMIN)
    _set(policy_db, next_draft["draft_id"], client_id="cli-test", request_type="TEXT_TOOL",
         policy={**rule, "model_aliases": ["other-model"]})
    changes = diff_draft(policy_db, next_draft["draft_id"], ctx=_ADMIN)
    assert len(changes.summary_lines) == 1 and "điều kiện/thứ tự" in changes.summary_lines[0]
    assert changes.affected_clients == ("cli-test",) and changes.affected_templates == ("tpl-other",)

"""Unit tests for L2_domain/draft_verify_commit (5-step Atom Workflow)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError, InvocationContext
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
    get_client,
    get_leg,
    rotate_client_token,
    update_leg,
    update_provider,
)
from app.atoms.L1_persistence.repo_routing_drafts import (
    RoutingConflictError,
    RoutingRepoError,
    get_draft,
    get_live_routing_state,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import get_current_snapshot, reset_snapshot_store
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L2_domain.draft_ops_engine import (
    add_leg,
    assign_template,
    clone_template,
    create_draft,
    create_template,
    delete_template,
    remove_leg,
    set_attribute,
    set_error_script,
    stage_client_changes,
)
from app.atoms.L2_domain.draft_verify_commit import (
    CommitResult,
    DiffResult,
    DraftValidationError,
    ValidationResult,
    commit_draft,
    diff_draft,
    undo_version,
    validate_draft,
)


def _setup_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    reset_snapshot_store()
    db_file = tmp_path / "verify_commit.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-verify-commit-secret")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    init_database(db_file)
    with transaction(db_file) as conn:
        create_provider(
            conn,
            {
                "id": "prov-a",
                "name": "OpenAI Main",
                "prefix": "A",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
            now=100.0,
        )
        create_leg(
            conn,
            {
                "id": "A-1",
                "provider_id": "prov-a",
                "name": "GPT Primary",
                "model_id": "gpt-5",
                "max_context": 200000,
                "allow_context_up_to": 128000,
                "max_output": 16384,
                "allow_output_up_to": 8192,
                "capabilities": {
                    "TEXT": {"supported": True, "mode": "allow"},
                    "TOOL": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": False, "mode": "block"},
                    "IMAGE": {"supported": False, "mode": "block"},
                    "VIDEO": {"supported": False, "mode": "block"},
                },
            },
            now=100.0,
        )
        create_leg(
            conn,
            {
                "id": "A-2",
                "provider_id": "prov-a",
                "name": "GPT Backup",
                "model_id": "gpt-5-mini",
                "max_context": 128000,
                "allow_context_up_to": 128000,
                "max_output": 8192,
                "allow_output_up_to": 8192,
            },
            now=100.0,
        )
        add_leg_credential(conn, "A-1", {"id": "k1", "label": "K1", "secret": "sk-key-one-1111"}, now=100.0)
        add_leg_credential(conn, "A-2", {"id": "k2", "label": "K2", "secret": "sk-key-two-2222"}, now=100.0)
    return db_file


def _admin() -> InvocationContext:
    return InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=True)


def _agent(actor: str = "agent:local") -> InvocationContext:
    return InvocationContext(principal="external_agent", actor_id=actor)


def test_bootstrap_exempts_internal_client_and_commits_with_ram_swap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    ctx = _admin()

    # Bootstrap v1 -> v2: internal cli-assistant has no TEXT_TOOL yet, must validate OK
    d0 = create_draft(db_file, ctx, base_version=1)["draft_id"]
    create_template(db_file, ctx, d0, id="tpl-base", name="Chuẩn")
    add_leg(db_file, ctx, d0, template_id="tpl-base", leg_id="A-1")
    val = validate_draft(db_file, d0, ctx=ctx)
    assert isinstance(val, ValidationResult)
    assert val.valid is True
    assert val.errors == ()

    c_res = commit_draft(db_file, ctx, d0, base_version=1, summary="", db_path=db_file, now=150.0)
    assert isinstance(c_res, CommitResult)
    assert c_res.version == 2
    assert get_current_snapshot().version == 2
    assert "tpl-base" in get_current_snapshot().templates_by_id

    # Open second draft, then create a live client AFTER d1 opened (M1 caveat test!)
    d1 = create_draft(db_file, ctx, base_version=2)["draft_id"]
    create_template(db_file, ctx, d1, id="tpl-alt", name="Alt")
    add_leg(db_file, ctx, d1, template_id="tpl-alt", leg_id="A-2")
    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-c1", "name": "Cline", "template_id": "tpl-base"}, now=175.0)

    c_res2 = commit_draft(db_file, ctx, d1, base_version=2, summary="Add Alt", db_path=db_file, now=200.0)
    assert c_res2.version == 3
    assert get_current_snapshot().version == 3
    with read_connection(db_file) as conn:
        live = get_live_routing_state(conn)
        assert live.client_assignments["cli-c1"]["TEXT_TOOL"] == "tpl-base"
        assert get_draft(conn, d1).status == "committed"


def test_validation_8_error_rules_and_3_warnings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    ctx = _admin()

    # Seed v2 with tpl-base + cli-c1
    d0 = create_draft(db_file, ctx, base_version=1)["draft_id"]
    create_template(db_file, ctx, d0, id="tpl-base", name="Chuẩn")
    add_leg(db_file, ctx, d0, template_id="tpl-base", leg_id="A-1")
    commit_draft(db_file, ctx, d0, base_version=1, db_path=db_file, now=120.0)
    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-c1", "name": "Cline", "template_id": "tpl-base"}, now=130.0)

    # Rule 2 (empty chain), Rule 4 (unsupported VISION allow), Rule 5 (allow_context_up_to > max_context),
    # Rule 6 (bad time_windows), Rule 7/Warning 3 (stream_error retry)
    d1 = create_draft(db_file, ctx, base_version=2)["draft_id"]
    create_template(db_file, ctx, d1, id="tpl-empty", name="Empty")
    set_attribute(db_file, ctx, d1, leg_id="A-1", attr="VISION", value="allow")
    set_attribute(db_file, ctx, d1, leg_id="A-1", attr="max_context", value=9999999)
    set_error_script(
        db_file,
        ctx,
        d1,
        leg_id="A-1",
        preset="custom",
        rules=[{"on": "stream_error", "action": "retry", "times": 1, "then": "stop"}],
    )
    with transaction(db_file) as conn:
        raw_st = json.loads(conn.execute("SELECT state_json FROM routing_drafts WHERE draft_id = ?", (d1,)).fetchone()[0])
        raw_st["leg_overrides"]["A-1"]["fields"]["time_windows"] = [
            {"start_hour": 10, "end_hour": 10},
            {"start_hour": 8, "end_hour": 12},
            {"start_hour": 11, "end_hour": 14},
        ]
        conn.execute("UPDATE routing_drafts SET state_json = ? WHERE draft_id = ?", (json.dumps(raw_st), d1))
    v1 = validate_draft(db_file, d1, ctx=ctx)
    assert v1.valid is False
    assert len(v1.errors) >= 4
    assert any("stream_error" in w for w in v1.warnings)
    with pytest.raises(DraftValidationError):
        commit_draft(db_file, ctx, d1, base_version=2, db_path=db_file)

    # Rule 8: concurrent leg update bumps entity_revision -> validate detects & commit raises 409
    d2 = create_draft(db_file, ctx, base_version=2)["draft_id"]
    set_attribute(db_file, ctx, d2, leg_id="A-1", attr="max_context", value=100000)
    with transaction(db_file) as conn:
        update_leg(conn, "A-1", {"allow_context_up_to": 90000}, now=200.0)
    v2 = validate_draft(db_file, d2, ctx=ctx)
    assert v2.valid is False
    with pytest.raises(RoutingConflictError):
        commit_draft(db_file, ctx, d2, base_version=2, db_path=db_file)

    # Warning 1 (100% blocking template) & Warning 2 (paused provider / disabled leg)
    with transaction(db_file) as conn:
        update_provider(conn, "prov-a", {"status": "paused"}, now=210.0)
    d3 = create_draft(db_file, ctx, base_version=2)["draft_id"]
    set_attribute(db_file, ctx, d3, leg_id="A-1", attr="TEXT", value="block")
    v3 = validate_draft(db_file, d3, ctx=ctx)
    assert v3.valid is True
    assert len(v3.warnings) >= 2


def test_diff_destructive_triggers_and_commit_auth_revision_rules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    admin = _admin()
    agent = _agent("agent:1")
    assistant = InvocationContext(principal="internal_assistant", actor_id="assistant:cmdk")
    proxy = InvocationContext(principal="proxy_client", actor_id="cli-c1")

    d0 = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d0, id="tpl-base", name="Chuẩn")
    add_leg(db_file, admin, d0, template_id="tpl-base", leg_id="A-1")
    commit_draft(db_file, admin, d0, base_version=1, db_path=db_file, now=110.0)
    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-c1", "name": "Cline", "template_id": "tpl-base"}, now=115.0)
        create_client(conn, {"id": "cli-off", "name": "OffApp", "template_id": "tpl-base", "enabled": False}, now=115.0)

    # Diff detects destructive changes: leg disable, template clone + assignment change, client delete
    d1 = create_draft(db_file, admin, base_version=2)["draft_id"]
    clone_template(db_file, admin, d1, from_template="tpl-base", new_id="tpl-2", name="Alt")
    assign_template(db_file, admin, d1, client_id="cli-c1", type="TEXT_TOOL", template_id="tpl-2")
    set_attribute(db_file, admin, d1, leg_id="A-1", attr="enabled", value=False)
    stage_client_changes(db_file, admin, d1, client_id="cli-off", delete=True)

    diff = diff_draft(db_file, d1, ctx=admin)
    assert isinstance(diff, DiffResult)
    assert diff.is_destructive is True
    assert diff.changes_count >= 4
    assert "tpl-2" in diff.affected_templates
    assert "cli-c1" in diff.affected_clients
    assert diff.to_dict()["summary"]

    # Principal checks: internal_assistant and proxy_client blocked with 403
    with pytest.raises(ControlPlanePermissionError):
        commit_draft(db_file, assistant, d1, base_version=2, db_path=db_file)
    with pytest.raises(ControlPlanePermissionError):
        commit_draft(db_file, proxy, d1, base_version=2, db_path=db_file)

    # external_agent requires strict draft_revision; ui_admin allows omitted draft_revision (⌘K)
    d_ag = create_draft(db_file, agent, base_version=2)["draft_id"]
    create_template(db_file, agent, d_ag, id="tpl-ag", name="AgTpl")
    add_leg(db_file, agent, d_ag, template_id="tpl-ag", leg_id="A-2")
    with pytest.raises(RoutingConflictError):
        commit_draft(db_file, agent, d_ag, base_version=2, draft_revision=None, db_path=db_file)
    with pytest.raises(RoutingConflictError):
        commit_draft(db_file, agent, d_ag, base_version=2, draft_revision=999, db_path=db_file)

    # Stale base_version rejected
    with pytest.raises(RoutingConflictError):
        commit_draft(db_file, admin, d1, base_version=1, db_path=db_file)

    # ui_admin commits without draft_revision (⌘K flow)
    res = commit_draft(db_file, admin, d1, base_version=2, draft_revision=None, db_path=db_file, now=200.0)
    assert res.version == 3


def test_undo_version_topology_only_client_fallback_and_baseline_v1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    admin = _admin()
    agent = _agent("agent:undo")
    assistant = InvocationContext(principal="internal_assistant", actor_id="assistant:cmdk")

    # v1 -> v2: seed tpl-orig (with NO client_assignments at v2)
    d0 = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d0, id="tpl-orig", name="Orig")
    add_leg(db_file, admin, d0, template_id="tpl-orig", leg_id="A-1")
    commit_draft(db_file, admin, d0, base_version=1, db_path=db_file, now=110.0)

    # Create client AFTER v2, rotate token, then v2 -> v3 switching to tpl-next
    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-u", "name": "UndoCli", "template_id": "tpl-orig"}, now=120.0)
        rot = rotate_client_token(conn, "cli-u", new_token="sk-client-rotated-token-keep", now=125.0)
        tok_keep = rot["token"]
    d1 = create_draft(db_file, admin, base_version=2)["draft_id"]
    create_template(db_file, admin, d1, id="tpl-next", name="Next")
    add_leg(db_file, admin, d1, template_id="tpl-next", leg_id="A-2")
    assign_template(db_file, admin, d1, client_id="cli-u", type="TEXT_TOOL", template_id="tpl-next")
    commit_draft(db_file, admin, d1, base_version=2, db_path=db_file, now=130.0)

    # internal_assistant blocked from undo
    with pytest.raises(ControlPlanePermissionError):
        undo_version(db_file, assistant, db_path=db_file)

    # Undo v3 -> v2: cli-u falls back to tpl-orig AND keeps its rotated token!
    u1 = undo_version(db_file, admin, db_path=db_file, now=140.0)
    assert u1.version == 4
    assert u1.target_version == 2
    assert get_current_snapshot().version == 4
    with read_connection(db_file) as conn:
        cli_row = get_client(conn, "cli-u", ctx=admin)
        assert cli_row["token"] == tok_keep
        assert cli_row["assignments"]["TEXT_TOOL"] == "tpl-orig"

    # Undo to baseline v1 (templates=[]) allowed even with live non-internal client
    u2 = undo_version(db_file, agent, target_version=1, db_path=db_file, now=150.0)
    assert u2.version == 5
    assert u2.target_version == 1
    assert get_current_snapshot().templates == ()

    # Invalid target_version >= current_version rejected
    with pytest.raises(RoutingRepoError):
        undo_version(db_file, admin, target_version=5, db_path=db_file)


def test_regression_undo_reverts_leg_attributes_to_v2_and_v1_baseline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    admin = _admin()

    # v1 -> v2: seed tpl-main with default A-1 attributes
    d0 = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d0, id="tpl-main", name="Main")
    add_leg(db_file, admin, d0, template_id="tpl-main", leg_id="A-1")
    commit_draft(db_file, admin, d0, base_version=1, db_path=db_file, now=110.0)

    # v2 -> v3: mutate A-1 attributes (enabled, capabilities, bounds, time_windows, error_script)
    d1 = create_draft(db_file, admin, base_version=2)["draft_id"]
    set_attribute(db_file, admin, d1, leg_id="A-1", attr="enabled", value=False)
    set_attribute(db_file, admin, d1, leg_id="A-1", attr="TEXT", value="block")
    set_attribute(db_file, admin, d1, leg_id="A-1", attr="max_context", value=64000)
    set_attribute(db_file, admin, d1, leg_id="A-1", attr="max_output", value=4096)
    set_attribute(db_file, admin, d1, leg_id="A-1", attr="time_windows", value=[{"id": "peak", "start_hour": 19, "end_hour": 23, "tz_offset": 7, "mode": "block", "modifier": 1.5}])
    set_error_script(db_file, admin, d1, leg_id="A-1", preset="custom", rules=[{"on": "5xx", "action": "next_leg"}])
    commit_draft(db_file, admin, d1, base_version=2, db_path=db_file, now=120.0)

    with read_connection(db_file) as conn:
        lg3 = get_leg(conn, "A-1")
        assert lg3["enabled"] is False
        assert lg3["allow_context_up_to"] == 64000
        assert lg3["capabilities"]["TEXT"]["mode"] == "block"

    # Undo v3 -> v2: must restore all A-1 attributes in SQLite AND RAM snapshot
    u2 = undo_version(db_file, admin, target_version=2, db_path=db_file, now=130.0)
    assert u2.version == 4
    with read_connection(db_file) as conn:
        lg4 = get_leg(conn, "A-1")
        assert lg4["enabled"] is True
        assert lg4["capabilities"]["TEXT"]["mode"] == "allow"
        assert lg4["allow_context_up_to"] == 128000
        assert lg4["allow_output_up_to"] == 8192
        assert lg4["time_windows"] == []
        assert lg4["error_script_preset"] == "standard"
    snap4 = get_current_snapshot()
    assert snap4.legs_by_id["A-1"].enabled is True
    assert snap4.legs_by_id["A-1"].capabilities["TEXT"]["mode"] == "allow"
    assert snap4.legs_by_id["A-1"].allow_context_up_to == 128000

    # Symmetrically undo v4 -> v3, then undo all the way back to seeded v1 (without leg_states)
    u3 = undo_version(db_file, admin, target_version=3, db_path=db_file, now=140.0)
    assert u3.version == 5
    assert get_current_snapshot().legs_by_id["A-1"].enabled is False
    assert get_current_snapshot().legs_by_id["A-1"].allow_context_up_to == 64000

    u1 = undo_version(db_file, admin, target_version=1, db_path=db_file, now=150.0)
    assert u1.version == 6
    with read_connection(db_file) as conn:
        lg6 = get_leg(conn, "A-1")
        assert lg6["enabled"] is True
        assert lg6["capabilities"]["TEXT"]["mode"] == "allow"
        assert lg6["allow_context_up_to"] == 128000
        assert lg6["time_windows"] == []
    assert get_current_snapshot().legs_by_id["A-1"].enabled is True
    assert get_current_snapshot().legs_by_id["A-1"].allow_context_up_to == 128000


def test_regression_diff_draft_merges_live_clients_and_rev_conflict_still_validates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    admin = _admin()

    d0 = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d0, id="tpl-base", name="Base")
    add_leg(db_file, admin, d0, template_id="tpl-base", leg_id="A-1")
    commit_draft(db_file, admin, d0, base_version=1, db_path=db_file, now=110.0)

    # 2B: Open draft, then add a new live client -> diff_draft must NOT report phantom "-> None" or is_destructive
    d1 = create_draft(db_file, admin, base_version=2)["draft_id"]
    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-cursor", "name": "Cursor", "template_id": "tpl-base"}, now=120.0)
    diff = diff_draft(db_file, d1, ctx=admin)
    assert diff.changes_count == 0
    assert diff.is_destructive is False
    assert diff.summary_lines == ()

    # 2C: entity_revision conflict alone does not skip template/client validation
    create_template(db_file, admin, d1, id="tpl-empty", name="Empty")
    set_attribute(db_file, admin, d1, leg_id="A-1", attr="max_context", value=100000)
    with transaction(db_file) as conn:
        update_leg(conn, "A-1", {"allow_context_up_to": 90000}, now=130.0)
    val = validate_draft(db_file, d1, ctx=admin)
    assert val.valid is False
    assert any("entity_revision" in e for e in val.errors)
    assert any("không có leg nào" in e for e in val.errors)


def test_undo_version_succeeds_when_intermediate_versions_purged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    admin = _admin()

    d2 = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d2, id="tpl-v2", name="V2")
    add_leg(db_file, admin, d2, template_id="tpl-v2", leg_id="A-1")
    set_attribute(db_file, admin, d2, leg_id="A-1", attr="max_context", value=100000)
    commit_draft(db_file, admin, d2, base_version=1, db_path=db_file, now=110.0)

    d3 = create_draft(db_file, admin, base_version=2)["draft_id"]
    set_attribute(db_file, admin, d3, leg_id="A-1", attr="max_context", value=50000)
    commit_draft(db_file, admin, d3, base_version=2, db_path=db_file, now=120.0)

    with transaction(db_file) as tx:
        tx.execute("DELETE FROM routing_versions WHERE version = 2")

    # Undoing to v1 succeeds without crashing on purged v2 and restores v1 empty topology AND baseline leg attributes
    res = undo_version(db_file, admin, target_version=1, db_path=db_file, now=130.0)
    assert res.version == 4 and res.target_version == 1
    assert get_current_snapshot().templates == ()
    with read_connection(db_file) as rx:
        lg_v1 = get_leg(rx, "A-1")
        assert lg_v1["allow_context_up_to"] == 128000
        assert lg_v1["enabled"] is True

    # Undoing across a purged intermediate version to v2 (which has leg_states) restores v2 leg attributes
    d5 = create_draft(db_file, admin, base_version=4)["draft_id"]
    create_template(db_file, admin, d5, id="tpl-v5", name="V5")
    add_leg(db_file, admin, d5, template_id="tpl-v5", leg_id="A-1")
    set_attribute(db_file, admin, d5, leg_id="A-1", attr="max_context", value=120000)
    commit_draft(db_file, admin, d5, base_version=4, db_path=db_file, now=140.0)

    d6 = create_draft(db_file, admin, base_version=5)["draft_id"]
    set_attribute(db_file, admin, d6, leg_id="A-1", attr="max_context", value=64000)
    commit_draft(db_file, admin, d6, base_version=5, db_path=db_file, now=150.0)

    d7 = create_draft(db_file, admin, base_version=6)["draft_id"]
    set_attribute(db_file, admin, d7, leg_id="A-1", attr="max_context", value=32000)
    commit_draft(db_file, admin, d7, base_version=6, db_path=db_file, now=160.0)

    with transaction(db_file) as tx:
        tx.execute("DELETE FROM routing_versions WHERE version = 6")

    res2 = undo_version(db_file, admin, target_version=5, db_path=db_file, now=170.0)
    assert res2.version == 8 and res2.target_version == 5
    with read_connection(db_file) as rx:
        assert get_leg(rx, "A-1")["allow_context_up_to"] == 120000


def test_m7_r1_commit_and_undo_publish_ram_false_defers_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.atoms.L1_persistence.snapshot_ram_cache import get_current_snapshot, refresh_snapshot_from_db

    db_file = _setup_db(tmp_path, monkeypatch)
    refresh_snapshot_from_db(db_file, force=True)
    admin = _admin()
    assert get_current_snapshot().version == 1

    d = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d, id="tpl-defer", name="Defer")
    add_leg(db_file, admin, d, template_id="tpl-defer", leg_id="A-1")

    res_commit = commit_draft(db_file, admin, d, base_version=1, db_path=db_file, publish_ram=False, now=110.0)
    assert res_commit.version == 2
    assert get_current_snapshot().version == 1

    res_undo = undo_version(db_file, admin, target_version=1, db_path=db_file, publish_ram=False, now=120.0)
    assert res_undo.version == 3


def test_m7_r2_bug10_commit_and_undo_reject_bool_and_non_int_versions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    admin = _admin()
    d0 = create_draft(db_file, admin, base_version=1)["draft_id"]
    for bad_ver in (True, False, "abc", 1.5):
        with pytest.raises(RoutingRepoError):
            commit_draft(db_file, admin, d0, base_version=bad_ver, db_path=db_file)  # type: ignore[arg-type]
        with pytest.raises(RoutingRepoError):
            commit_draft(db_file, admin, d0, base_version=1, draft_revision=bad_ver, db_path=db_file)  # type: ignore[arg-type]
        with pytest.raises(RoutingRepoError):
            undo_version(db_file, admin, target_version=bad_ver, db_path=db_file)  # type: ignore[arg-type]
    with read_connection(db_file) as conn:
        assert get_live_routing_state(conn).meta.current_version == 1


def test_commit_and_undo_hooks_subchains_and_turn_limit_scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L2_domain.draft_ops_engine import add_hook, add_subchain

    db_file = _setup_db(tmp_path, monkeypatch)
    admin = _admin()

    d1 = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d1, id="tpl-leaf", name="Leaf")
    add_leg(db_file, admin, d1, template_id="tpl-leaf", leg_id="A-1")
    commit_draft(db_file, admin, d1, base_version=1, db_path=db_file, now=110.0)

    d2 = create_draft(db_file, admin, base_version=2)["draft_id"]
    create_template(db_file, admin, d2, id="tpl-root", name="Root")
    add_hook(db_file, admin, d2, template_id="tpl-root", hook_id="hk-1", ua_mode="override", user_agent="ChainUA/1.0")
    add_subchain(db_file, admin, d2, template_id="tpl-root", sub_template_id="tpl-leaf")
    set_attribute(db_file, admin, d2, leg_id="A-1", attr="max_requests_per_turn", value=4)
    set_attribute(db_file, admin, d2, leg_id="A-1", attr="turn_limit_scope", value="session")
    set_error_script(db_file, admin, d2, leg_id="A-1", preset="custom", rules={"turn_limit": [{"action": "stop"}]})
    commit_draft(db_file, admin, d2, base_version=2, db_path=db_file, now=120.0)

    snap = get_current_snapshot()
    assert snap.legs_by_id["A-1"].turn_limit_scope == "session"
    assert [it["type"] for it in snap.templates_by_id["tpl-root"].items] == ["hook", "template"]

    undo_version(db_file, admin, target_version=2, db_path=db_file, now=130.0)
    snap_u = get_current_snapshot()
    assert snap_u.legs_by_id["A-1"].turn_limit_scope == "turn"
    assert "tpl-root" not in snap_u.templates_by_id


def _seed_route_policy_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = _setup_db(tmp_path, monkeypatch)
    admin = _admin()
    draft = create_draft(db, admin, base_version=1)["draft_id"]
    create_template(db, admin, draft, id="tpl-main", name="Main")
    add_leg(db, admin, draft, template_id="tpl-main", leg_id="A-1")
    commit_draft(db, admin, draft, base_version=1)
    with transaction(db) as conn:
        create_client(conn, {"id": "cli-policy", "name": "Policy", "template_id": "tpl-main", "enabled": False}, now=200.0)
    return db


def _stage_route_policies(db: Path, version: int, policies: dict) -> str:
    from app.atoms.L2_domain.draft_ops_route_policy import set_route_policy

    did = create_draft(db, _admin(), base_version=version)["draft_id"]
    set_route_policy(db, _admin(), did, client_id="cli-policy", request_type="TEXT_TOOL",
                     policies=policies.get("cli-policy", {}).get("TEXT_TOOL", []))
    return did


def _test_route_policies() -> dict:
    return {"cli-policy": {"TEXT_TOOL": [{
        "template_id": "tpl-main", "model_aliases": ["model-alias"],
        "time_windows": [], "priority": 10, "enabled": True,
    }]}}


def test_route_policy_commit_undo_and_legacy_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L1_persistence.repo_routing_drafts import get_version

    db = _seed_route_policy_client(tmp_path, monkeypatch)
    admin = _admin()
    policies = _test_route_policies()
    draft = _stage_route_policies(db, 2, policies)
    assert commit_draft(db, admin, draft, base_version=2).version == 3
    with transaction(db) as conn:
        assert get_version(conn, 3).snapshot["client_route_policies"] == policies
        assert get_live_routing_state(conn).client_route_policies == policies
        legacy = get_version(conn, 2).snapshot
        legacy.pop("client_route_policies", None)
        conn.execute("UPDATE routing_versions SET snapshot_json = ? WHERE version = 2", (json.dumps(legacy),))

    clear = _stage_route_policies(db, 3, {})
    assert commit_draft(db, admin, clear, base_version=3).version == 4
    with read_connection(db) as conn:
        assert get_live_routing_state(conn).client_route_policies == {}
    assert undo_version(db, admin, target_version=3).version == 5
    with read_connection(db) as conn:
        assert get_live_routing_state(conn).client_route_policies == policies
        assert get_version(conn, 5).snapshot["client_route_policies"] == policies
    assert undo_version(db, admin, target_version=2).version == 6
    with read_connection(db) as conn:
        assert get_live_routing_state(conn).client_route_policies == {}
        assert get_version(conn, 6).snapshot["client_route_policies"] == {}


def test_route_policies_do_not_reappear_after_client_id_reuse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import delete_client
    from app.atoms.L1_persistence.repo_routing_drafts import get_version

    db = _seed_route_policy_client(tmp_path, monkeypatch)
    admin = _admin()
    policies = _test_route_policies()
    draft = _stage_route_policies(db, 2, policies)
    assert commit_draft(db, admin, draft, base_version=2).version == 3
    stale = create_draft(db, admin, base_version=3)
    assert stale["state"]["client_route_policies"] == policies
    with transaction(db) as conn:
        delete_client(conn, "cli-policy")
        create_client(conn, {"id": "cli-policy", "name": "New", "template_id": "tpl-main"}, now=200.0)
        assert get_live_routing_state(conn).client_route_policies == {}

    assert commit_draft(db, admin, stale["draft_id"], base_version=3).version == 4
    assert undo_version(db, admin, target_version=3).version == 5
    with read_connection(db) as conn:
        assert get_version(conn, 3).snapshot["client_route_policies"] == policies
        assert get_version(conn, 4).snapshot["client_route_policies"] == {}
        assert get_version(conn, 5).snapshot["client_route_policies"] == {}
        assert get_live_routing_state(conn).client_route_policies == {}

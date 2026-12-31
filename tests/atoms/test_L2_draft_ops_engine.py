"""Unit tests for L2_domain/draft_ops_engine (5-step Atom Workflow)."""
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
    update_client,
    update_leg,
)
from app.atoms.L1_persistence.repo_logs_metrics import record_request_log
from app.atoms.L1_persistence.repo_routing_drafts import (
    apply_routing_snapshot,
    get_draft,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import open_connection, transaction
from app.atoms.L2_domain.draft_ops_engine import (
    RoutingConflictError,
    RoutingNotFoundError,
    RoutingRepoError,
    add_leg,
    apply_draft_op,
    assign_template,
    clone_template,
    create_draft,
    create_template,
    delete_template,
    discard_draft,
    get_leg_stats,
    get_route_state,
    list_catalog,
    move_leg,
    remove_leg,
    rename_template,
    reorder_templates,
    set_attribute,
    set_error_script,
    stage_client_changes,
)


def _setup_seeded_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "draft_ops.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-draft-ops-engine-secret")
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
                "protocol_capabilities": {"origin_protocol": "openai"},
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
        add_leg_credential(
            conn,
            "A-1",
            {"id": "cred-1", "label": "MainKey", "secret": "sk-super-secret-value-9999"},
            now=100.0,
        )
        apply_routing_snapshot(
            conn,
            snapshot={
                "templates": [
                    {"id": "tpl-chuan", "name": "Chuẩn", "sort_order": 0, "leg_ids": ["A-1", "A-2"]},
                ],
                "leg_overrides": {},
                "client_assignments": {},
            },
            new_version=2,
            diff_summary="Seed Chuẩn",
            committed_by="test",
            now=100.0,
        )
        create_client(conn, {"id": "cli-cline", "name": "Cline", "template_id": "tpl-chuan"}, now=100.0)
        update_client(conn, "cli-cline", {"unused_capabilities": ["VISION", "IMAGE"]}, now=100.0)
        create_client(conn, {"id": "cli-off", "name": "DisabledApp", "template_id": "tpl-chuan", "enabled": False}, now=100.0)
        record_request_log(
            conn,
            {
                "request_id": "req-1",
                "timestamp": 1000.0,
                "client_id": "cli-cline",
                "leg_id": "A-1",
                "provider_id": "prov-a",
                "outcome_category": "success",
                "status_code": 200,
                "input_tokens": 100,
                "cached_tokens": 20,
                "output_tokens": 50,
                "cost_vnd": 12.5,
                "latency_ms": 120.0,
            },
            attempts=[{"leg_id": "A-2", "status_code": 500}, {"leg_id": "A-1", "status_code": 200}],
        )
    return db_file


def _admin() -> InvocationContext:
    return InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=True)


def _agent(actor: str = "agent:local") -> InvocationContext:
    return InvocationContext(principal="external_agent", actor_id=actor)


def test_read_tools_strip_secrets_filter_templates_and_validate_leg_stats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_seeded_db(tmp_path, monkeypatch)
    ctx = _admin()

    state = get_route_state(db_file, ctx=ctx)
    assert state["version"] == 2
    assert len(state["templates"]) == 1
    assert state["templates"][0]["assigned_to"][0]["client_id"] == "cli-cline"
    state_dump = json.dumps(state, ensure_ascii=False)
    assert "sk-super-secret" not in state_dump
    assert "sk-client-" not in state_dump
    assert "token_ciphertext" not in state_dump
    assert "secret_ciphertext" not in state_dump
    assert next(c for c in state["clients"] if c["id"] == "cli-cline")["unused_capabilities"] == ["VISION", "IMAGE"]

    filtered = get_route_state(db_file, template="Chuẩn", ctx=ctx)
    assert [t["id"] for t in filtered["templates"]] == ["tpl-chuan"]
    with pytest.raises(RoutingNotFoundError):
        get_route_state(db_file, template_id="tpl-missing", ctx=ctx)

    cat = list_catalog(db_file, ctx=ctx)
    cat_dump = json.dumps(cat, ensure_ascii=False)
    assert "sk-super-secret" not in cat_dump
    assert "secret_ciphertext" not in cat_dump
    assert cat["providers"][0]["protocol_capabilities"] == {"origin_protocol": "openai"}
    assert "TEXT" in cat["legs"][0]["capabilities"]

    stats = get_leg_stats(db_file, "A-1", window="24h", ctx=ctx, now=1500.0)
    assert stats["leg_id"] == "A-1"
    assert stats["requests"] == 1
    assert stats["failover_in_count"] == 1
    with pytest.raises(RoutingNotFoundError) as exc_info:
        get_leg_stats(db_file, "leg-does-not-exist", ctx=ctx)
    assert exc_info.value.http_status == 404
    assert exc_info.value.cli_exit_code == 3
    with pytest.raises(RoutingRepoError):
        get_leg_stats(db_file, "A-1", window="0s", ctx=ctx)
    for bad_win in (1.5, float("inf"), float("nan"), True):
        with pytest.raises(RoutingRepoError):
            get_leg_stats(db_file, "A-1", window_seconds=bad_win, ctx=ctx)  # type: ignore[arg-type]


def test_permissions_and_draft_ownership_enforced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_seeded_db(tmp_path, monkeypatch)
    proxy = InvocationContext(principal="proxy_client", actor_id="cli-cline")
    agent_a = _agent("agent:a")
    agent_b = _agent("agent:b")
    no_csrf = InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=False)

    with pytest.raises(ControlPlanePermissionError):
        get_route_state(db_file, ctx=proxy)
    with pytest.raises(ControlPlanePermissionError):
        list_catalog(db_file, ctx=proxy)
    with pytest.raises(ControlPlanePermissionError):
        create_draft(db_file, no_csrf)

    d = create_draft(db_file, agent_a)
    with pytest.raises(ControlPlanePermissionError):
        create_template(db_file, agent_b, d["draft_id"], name="Blocked")
    res = create_template(db_file, _admin(), d["draft_id"], name="AdminCanEdit")
    assert res["template"]["name"] == "AdminCanEdit"

    with pytest.raises(RoutingConflictError):
        create_draft(db_file, agent_a, base_version=999)


def test_template_ops_dual_aliases_and_delete_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_seeded_db(tmp_path, monkeypatch)
    ctx = _admin()
    did = create_draft(db_file, ctx, base_version=2)["draft_id"]

    # create_template auto-gen ID + response contract
    c_res = create_template(db_file, ctx, did, name="Tạo Mới")
    assert c_res["template_id"] == c_res["template"]["id"]
    assert c_res["template"]["sort_order"] == 0
    assert c_res["draft_revision"] == 2

    # clone_template via UI alias {from_template, name} (no id) and Agent alias {source, new_id, name}
    cl1 = clone_template(db_file, ctx, did, from_template="Chuẩn", name="Tiết kiệm")
    assert cl1["template"]["leg_ids"] == ["A-1", "A-2"]
    assert cl1["template_id"] == cl1["template"]["id"]
    cl2 = clone_template(db_file, ctx, did, source="tpl-chuan", new_id="tpl-custom", name="Custom Clone")
    assert cl2["template_id"] == "tpl-custom"

    # rename_template
    rn = rename_template(db_file, ctx, did, template_id=cl1["template_id"], name="Siêu Tiết Kiệm")
    assert rn["template"]["name"] == "Siêu Tiết Kiệm"

    # reorder_templates via CSV string
    ro = reorder_templates(db_file, ctx, did, order=f"tpl-chuan,{c_res['template_id']},{cl1['template_id']},tpl-custom")
    assert [t["id"] for t in ro["templates"]] == ["tpl-chuan", c_res["template_id"], cl1["template_id"], "tpl-custom"]
    with pytest.raises(RoutingRepoError):
        reorder_templates(db_file, ctx, did, template_ids=["tpl-chuan"])

    # delete_template blocked while client assigned, allowed once unassigned
    with pytest.raises(RoutingConflictError):
        delete_template(db_file, ctx, did, template_id="tpl-chuan")
    del_res = delete_template(db_file, ctx, did, id="tpl-custom")
    assert del_res["deleted_template_id"] == "tpl-custom"


def test_leg_chain_ops_and_assign_client_stage_contracts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_seeded_db(tmp_path, monkeypatch)
    ctx = _admin()
    did = create_draft(db_file, ctx)["draft_id"]

    # Add a brand-new live client AFTER draft was opened
    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-new", "name": "Cursor", "template_id": "tpl-chuan"}, now=200.0)

    create_template(db_file, ctx, did, id="tpl-tk", name="Tiết kiệm")
    add_leg(db_file, ctx, did, template_id="tpl-tk", leg_id="A-2")
    add_leg(db_file, ctx, did, template="tpl-tk", leg="A-1", pos=0)
    mv = move_leg(db_file, ctx, did, template_id="tpl-tk", leg_id="A-1", to_index=99)
    assert mv["leg_ids"] == ["A-2", "A-1"]
    rm = remove_leg(db_file, ctx, did, template_id="tpl-tk", leg_id="A-2")
    assert rm["leg_ids"] == ["A-1"]
    assert rm["is_empty"] is False

    # assign_template: UI + Agent aliases, newly created client, disabled blocked, TEXT_TOOL=None blocked, VISION=None allowed
    a1 = assign_template(db_file, ctx, did, client="Cursor", request_type="TEXT_TOOL", template="Tiết kiệm")
    assert a1["client_id"] == "cli-new" and a1["template_id"] == "tpl-tk"
    a2 = assign_template(db_file, ctx, did, client_id="cli-new", type="VISION", template="tpl-chuan")
    assert a2["template_id"] == "tpl-chuan"
    a3 = assign_template(db_file, ctx, did, client_id="cli-new", type="VISION", template=None)
    assert a3["template_id"] is None

    with pytest.raises(RoutingRepoError):
        assign_template(db_file, ctx, did, client_id="cli-new", type="TEXT_TOOL", template="null")
    with pytest.raises(RoutingConflictError):
        assign_template(db_file, ctx, did, client_id="cli-off", type="TEXT_TOOL", template="tpl-tk")

    # stage_client_changes: internal blocked, enabled delete blocked, disabled delete & active rename allowed
    with pytest.raises(RoutingConflictError):
        stage_client_changes(db_file, ctx, did, client_id="cli-assistant", name="Hack")
    with pytest.raises(RoutingConflictError):
        stage_client_changes(db_file, ctx, did, client_id="cli-cline", delete=True)
    st_ren = stage_client_changes(db_file, ctx, did, client_id="cli-cline", new_name="Cline Pro")
    assert st_ren["name"] == "Cline Pro" and st_ren["deleted"] is False
    st_del = stage_client_changes(db_file, ctx, did, client="DisabledApp", delete=True)
    assert st_del["deleted"] is True


def test_set_attribute_set_error_script_apply_and_discard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_seeded_db(tmp_path, monkeypatch)
    ctx = _admin()
    did = create_draft(db_file, ctx)["draft_id"]

    # set_attribute: out-of-bounds context & unsupported cap allow stage cleanly for validate_draft() to catch
    # Note: add_leg_credential bumped A-1 entity_revision from 1 to 2.
    s1 = set_attribute(db_file, ctx, did, leg_id="A-1", attr="max_context", value=9999999, expected_revision=2)
    assert s1["leg_override"]["base_entity_revision"] == 2
    assert s1["leg_override"]["fields"]["allow_context_up_to"] == 9999999

    s2 = set_attribute(db_file, ctx, did, leg="A-1", attribute="VISION", mode="allow")
    assert s2["leg_override"]["fields"]["capabilities"]["VISION"] == {"supported": False, "mode": "allow"}

    with pytest.raises(RoutingRepoError):
        set_attribute(db_file, ctx, did, leg_id="A-1", attr="time_window", value=[{"start_hour": 10, "end_hour": 10}])
    s3 = set_attribute(db_file, ctx, did, leg_id="A-1", attr="time_window", value=[{"start_hour": 10, "end_hour": 12}])
    assert s3["leg_override"]["fields"]["time_windows"] == [{"start_hour": 10, "end_hour": 12}]

    # set_error_script: validates rules BEFORE checking leg existence (missing leg + bad JSON -> 400/exit 2)
    with pytest.raises(RoutingRepoError) as bad_json_exc:
        set_error_script(db_file, ctx, did, leg_id="missing-leg", preset="custom", rules_json="{bad-json")
    assert bad_json_exc.value.http_status == 400
    assert bad_json_exc.value.cli_exit_code == 2

    with pytest.raises(RoutingNotFoundError) as missing_leg_exc:
        set_error_script(db_file, ctx, did, leg_id="missing-leg", preset="standard")
    assert missing_leg_exc.value.http_status == 404

    # List shorthand + warning script (stream_error retry) stores BOTH error_script_preset and error_script
    es = apply_draft_op(
        db_file,
        ctx,
        did,
        "set_error_script",
        {
            "draft_id": did,
            "leg_id": "A-1",
            "preset": "custom",
            "rules": [
                {"on": "5xx", "action": "retry", "times": 1, "then": "next_leg"},
                {"on": "stream_error", "action": "retry", "times": 1, "then": "stop"},
            ],
        },
    )
    assert es["error_script_preset"] == "custom"
    assert es["error_script"]["stream_error"][0]["action"] == "retry"

    # expected_revision conflict when DB leg changed
    with transaction(db_file) as conn:
        update_leg(conn, "A-1", {"enabled": False}, now=300.0)
    with pytest.raises(RoutingConflictError):
        set_attribute(db_file, ctx, did, leg_id="A-1", attr="enabled", value=True, expected_revision=2)

    # Non-draft tools rejected by apply_draft_op
    with pytest.raises(RoutingRepoError):
        apply_draft_op(db_file, ctx, did, "commit", {})

    # Works with an open Connection inside an outer transaction too (Tx: owner uses SAVEPOINT)
    conn = open_connection(db_file)
    try:
        with transaction(conn):
            disc = apply_draft_op(conn, ctx, did, "discard_draft", {})
            assert disc["status"] == "discarded"
        assert get_draft(conn, did).status == "discarded"
    finally:
        conn.close()


def test_regression_rename_shadowing_malformed_json_and_preset_normalization(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_seeded_db(tmp_path, monkeypatch)
    ctx = _admin()
    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-other", "name": "OtherApp", "template_id": "tpl-chuan"}, now=150.0)
    did = create_draft(db_file, ctx)["draft_id"]

    # 1A: _resolve_client must resolve effective renamed name without shadowing by old DB name
    stage_client_changes(db_file, ctx, did, client_id="cli-cline", new_name="Cline Pro")
    stage_client_changes(db_file, ctx, did, client_id="cli-other", new_name="Cline")
    asg = assign_template(db_file, ctx, did, client="Cline", request_type="VISION", template="tpl-chuan")
    assert asg["client_id"] == "cli-other"
    stage_client_changes(db_file, ctx, did, client_id="cli-other", new_name="Other Renamed")
    with pytest.raises(RoutingNotFoundError):
        assign_template(db_file, ctx, did, client="Cline", request_type="VISION", template="tpl-chuan")

    # 1B: set_attribute catches malformed JSON on capability and normalizes scalar aliases case-insensitively
    with pytest.raises(RoutingRepoError) as cap_err:
        set_attribute(db_file, ctx, did, leg_id="A-1", attr="TEXT", value="{bad")
    assert cap_err.value.http_status == 400
    assert cap_err.value.cli_exit_code == 2

    sc = set_attribute(db_file, ctx, did, leg_id="A-1", attr="MAX_CONTEXT", value=100000)
    assert sc["leg_override"]["fields"]["allow_context_up_to"] == 100000
    so = set_attribute(db_file, ctx, did, leg_id="A-1", attr="Max_Output", value=4096)
    assert so["leg_override"]["fields"]["allow_output_up_to"] == 4096
    st = set_attribute(db_file, ctx, did, leg_id="A-1", attr="TIME_WINDOW", value=[{"start_hour": 9, "end_hour": 12}])
    assert st["leg_override"]["fields"]["time_windows"] == [{"start_hour": 9, "end_hour": 12}]

    # 1C: set_error_script normalizes preset=None and preset="" to "standard"
    es_none = set_error_script(db_file, ctx, did, leg_id="A-1", preset=None)  # type: ignore[arg-type]
    assert es_none["error_script_preset"] == "standard"
    es_empty = set_error_script(db_file, ctx, did, leg_id="A-1", preset="")
    assert es_empty["error_script_preset"] == "standard"

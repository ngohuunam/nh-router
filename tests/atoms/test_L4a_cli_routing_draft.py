"""Unit tests for L4a_cli/cli_routing_draft (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import json
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
    update_client,
)
from app.atoms.L1_persistence.repo_routing_drafts import apply_routing_snapshot
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_routing_draft import register_commands
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_AUTH,
    EXIT_CONFLICT,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_VALIDATION,
    open_cli_db,
    run_cli,
)

_REAL_HTTPX_CLIENT = httpx.Client


def _seed_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_file = tmp_path / "routing_draft_test.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-key-for-m3-routing-draft")
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    monkeypatch.delenv("NH_OUTPUT", raising=False)
    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            create_provider(
                tx,
                {
                    "id": "prov-a",
                    "name": "Prov A",
                    "prefix": "A",
                    "base_url": "https://api.openai.com/v1",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                },
            )
            create_leg(
                tx,
                {
                    "id": "A-1",
                    "provider_id": "prov-a",
                    "name": "Leg A-1",
                    "model_id": "gpt-5",
                    "max_context": 200000,
                    "allow_context_up_to": 200000,
                    "max_output": 32000,
                    "allow_output_up_to": 32000,
                },
            )
            create_leg(
                tx,
                {
                    "id": "A-2",
                    "provider_id": "prov-a",
                    "name": "Leg A-2",
                    "model_id": "gpt-5-mini",
                    "max_context": 200000,
                    "allow_context_up_to": 200000,
                    "max_output": 32000,
                    "allow_output_up_to": 32000,
                },
            )
            add_leg_credential(tx, "A-1", {"id": "cred-a1", "label": "K1", "secret": "sk-test-a1-1111"})
            add_leg_credential(tx, "A-2", {"id": "cred-a2", "label": "K2", "secret": "sk-test-a2-2222"})
            apply_routing_snapshot(
                tx,
                snapshot={"templates": [{"id": "tpl-chuan", "name": "Chuẩn", "sort_order": 0, "leg_ids": ["A-1", "A-2"]}]},
                new_version=2,
                diff_summary="Seed tpl-chuan",
                committed_by="seed",
            )
            create_client(tx, {"id": "cli-main", "name": "MainBot", "text_tool_template": "tpl-chuan"})
            create_client(tx, {"id": "cli-old", "name": "OldBot", "text_tool_template": "tpl-chuan"})
            update_client(tx, "cli-old", {"enabled": False})
    return db_file


def _mock_reload(monkeypatch: pytest.MonkeyPatch, *, online: bool = True) -> list[httpx.Request]:
    calls: list[httpx.Request] = []

    def _handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        if online:
            return httpx.Response(200, json={"ok": True})
        raise httpx.ConnectError("offline", request=req)

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: _REAL_HTTPX_CLIENT(*a, **{**kw, "transport": httpx.MockTransport(_handler)}),
    )
    return calls


def test_state_show_and_all_14_draft_ops(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    assert callable(register_commands)
    reload_calls = _mock_reload(monkeypatch, online=True)

    c_st, e_st = run_cli(["state", "show", "--json"], emit=False)
    assert c_st == EXIT_OK
    assert e_st["data"]["version"] == 2
    assert len(e_st["data"]["templates"]) == 1

    c_st_f, e_st_f = run_cli(["state", "show", "--template", "tpl-chuan", "--json"], emit=False)
    assert c_st_f == EXIT_OK
    assert len(e_st_f["data"]["templates"]) == 1

    # 1. create_draft
    c_cr, e_cr = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)
    assert c_cr == EXIT_OK
    did = e_cr["data"]["draft_id"]

    # 2. create_template + 3. clone_template + 4. rename_template + 5. reorder_templates
    c_tc, e_tc = run_cli(["draft", "template", "create", did, "--id", "tpl-empty", "--name", "Empty", "--json"], emit=False)
    assert c_tc == EXIT_OK and e_tc["data"]["template_id"] == "tpl-empty"

    c_cl, e_cl = run_cli(
        ["draft", "template", "clone", did, "--source", "tpl-chuan", "--new-id", "tpl-eco", "--name", "Eco", "--json"],
        emit=False,
    )
    assert c_cl == EXIT_OK and e_cl["data"]["template"]["leg_ids"] == ["A-1", "A-2"]

    c_rn, e_rn = run_cli(["draft", "template", "rename", did, "--id", "tpl-eco", "--name", "Tiết kiệm", "--json"], emit=False)
    assert c_rn == EXIT_OK and e_rn["data"]["template"]["name"] == "Tiết kiệm"

    c_ro, e_ro = run_cli(
        ["draft", "template", "reorder", did, "--order", "tpl-chuan,tpl-eco,tpl-empty", "--json"],
        emit=False,
    )
    assert c_ro == EXIT_OK and [t["id"] for t in e_ro["data"]["templates"]] == ["tpl-chuan", "tpl-eco", "tpl-empty"]

    # 6. delete_template (unused)
    c_dl, e_dl = run_cli(["draft", "template", "delete", did, "--id", "tpl-empty", "--json"], emit=False)
    assert c_dl == EXIT_OK and e_dl["data"]["deleted_template_id"] == "tpl-empty"

    # 7. assign_template: VISION ok, VISION null ok, TEXT_TOOL null blocked (exit 2)
    c_as1, e_as1 = run_cli(
        ["draft", "assign", did, "--client", "cli-main", "--type", "VISION", "--template", "tpl-eco", "--json"],
        emit=False,
    )
    assert c_as1 == EXIT_OK and e_as1["data"]["template_id"] == "tpl-eco"
    c_as2, e_as2 = run_cli(
        ["draft", "assign", did, "--client", "cli-main", "--type", "VISION", "--template", "null", "--json"],
        emit=False,
    )
    assert c_as2 == EXIT_OK and e_as2["data"]["template_id"] is None
    c_as_bad, _ = run_cli(
        ["draft", "assign", did, "--client", "cli-main", "--type", "TEXT_TOOL", "--template", "null", "--json"],
        emit=False,
    )
    assert c_as_bad == EXIT_VALIDATION

    # 8. stage_client_changes (rename & delete disabled client)
    c_cs1, e_cs1 = run_cli(["draft", "client-stage", did, "--client", "cli-main", "--name", "MainRenamed", "--json"], emit=False)
    assert c_cs1 == EXIT_OK and e_cs1["data"]["name"] == "MainRenamed"
    c_cs2, e_cs2 = run_cli(["draft", "client-stage", did, "--client", "cli-old", "--delete", "--json"], emit=False)
    assert c_cs2 == EXIT_OK and e_cs2["data"]["deleted"] is True

    # 9. remove_leg, 10. add_leg, 11. move_leg
    c_lr, e_lr = run_cli(["draft", "leg", "remove", did, "--template", "tpl-eco", "--leg", "A-1", "--json"], emit=False)
    assert c_lr == EXIT_OK and e_lr["data"]["leg_ids"] == ["A-2"]
    c_la, e_la = run_cli(["draft", "leg", "add", did, "--template", "tpl-eco", "--leg", "A-1", "--pos", "1", "--json"], emit=False)
    assert c_la == EXIT_OK and e_la["data"]["leg_ids"] == ["A-2", "A-1"]
    c_lm, e_lm = run_cli(["draft", "leg", "move", did, "--template", "tpl-eco", "--leg", "A-1", "--pos", "0", "--json"], emit=False)
    assert c_lm == EXIT_OK and e_lm["data"]["leg_ids"] == ["A-1", "A-2"]

    # 12. set_attribute & 13. set_error_script (plus malformed --rules-json -> exit 2)
    c_at, e_at = run_cli(["draft", "leg", "attr", did, "--leg", "A-1", "--attr", "max_context", "--value", "128000", "--json"], emit=False)
    assert c_at == EXIT_OK and e_at["data"]["leg_override"]["fields"]["allow_context_up_to"] == 128000
    c_es, e_es = run_cli(
        [
            "draft", "leg", "error-script", did, "--leg", "A-1", "--preset", "custom",
            "--rules-json", '[{"on":"5xx","action":"retry","times":1,"then":"next_leg"}]', "--json",
        ],
        emit=False,
    )
    assert c_es == EXIT_OK and e_es["data"]["error_script_preset"] == "custom"
    c_es_bad, _ = run_cli(
        ["draft", "leg", "error-script", did, "--leg", "missing-leg", "--preset", "custom", "--rules-json", "{bad-json", "--json"],
        emit=False,
    )
    assert c_es_bad == EXIT_VALIDATION

    # 14. discard_draft
    c_disc, e_disc = run_cli(["draft", "discard", did, "--json"], emit=False)
    assert c_disc == EXIT_OK and e_disc["data"]["status"] == "discarded"
    assert reload_calls == []


def test_validate_simulate_diff_commit_undo_and_conflicts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    reload_calls = _mock_reload(monkeypatch, online=True)

    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]
    run_cli(["draft", "template", "create", did, "--id", "tpl-bad", "--name", "BadEmpty", "--json"], emit=False)

    # validate returns exit 0 with valid=False when draft has errors
    c_val, e_val = run_cli(["draft", "validate", did, "--json"], emit=False)
    assert c_val == EXIT_OK
    assert e_val["data"]["valid"] is False and len(e_val["data"]["errors"]) >= 1

    # Add leg to make valid + test simulate by template and client
    run_cli(["draft", "leg", "add", did, "--template", "tpl-bad", "--leg", "A-1", "--json"], emit=False)
    run_cli(["draft", "leg", "add", did, "--template", "tpl-bad", "--leg", "A-2", "--json"], emit=False)
    assert run_cli(["draft", "validate", did, "--json"], emit=False)[1]["data"]["valid"] is True

    c_s1, e_s1 = run_cli(["draft", "simulate", did, "--template", "tpl-bad", "--type", "TEXT_TOOL", "--json"], emit=False)
    assert c_s1 == EXIT_OK and e_s1["data"]["final_status"] == 200 and e_s1["data"]["leg_id"] == "A-1"
    c_s2, e_s2 = run_cli(
        ["draft", "simulate", did, "--client", "cli-main", "--type", "TEXT_TOOL", "--failures-json", '{"A-1":"5xx"}', "--json"],
        emit=False,
    )
    assert c_s2 == EXIT_OK and " -> " in e_s2["data"]["path_summary"]

    # diff & commit with base_version conflict (exit 4) then valid commit (online reload)
    c_df, e_df = run_cli(["draft", "diff", did, "--json"], emit=False)
    assert c_df == EXIT_OK and e_df["data"]["changes_count"] >= 1
    assert run_cli(["draft", "commit", did, "--base-version", "999", "--summary", "bad", "--json"], emit=False)[0] == EXIT_CONFLICT

    c_cm, e_cm = run_cli(["draft", "commit", did, "--base-version", "2", "--summary", "Add tpl-bad", "--json"], emit=False)
    assert c_cm == EXIT_OK
    assert e_cm["data"]["version"] == 3 and e_cm["data"]["daemon_synced"] is True
    assert len(reload_calls) == 1

    # simulate on committed (non-open) draft -> exit 4
    assert run_cli(["draft", "simulate", did, "--template", "tpl-bad", "--json"], emit=False)[0] == EXIT_CONFLICT

    # version undo (offline daemon -> daemon_synced False, exit 0)
    _mock_reload(monkeypatch, online=False)
    c_un, e_un = run_cli(["version", "undo", "--target-version", "2", "--json"], emit=False)
    assert c_un == EXIT_OK
    assert e_un["data"]["version"] == 4 and e_un["data"]["target_version"] == 2 and e_un["data"]["daemon_synced"] is False


def test_draft_apply_dry_run_commit_and_atomic_rollback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    reload_calls = _mock_reload(monkeypatch, online=True)

    # Missing file -> exit 3; bad JSON -> exit 2; bad plan shape -> exit 2
    assert run_cli(["draft", "apply", "-f", str(tmp_path / "missing.json"), "--json"], emit=False)[0] == EXIT_NOT_FOUND
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{broken", encoding="utf-8")
    assert run_cli(["draft", "apply", "-f", str(bad_json), "--json"], emit=False)[0] == EXIT_VALIDATION
    bad_shape = tmp_path / "bad_shape.json"
    bad_shape.write_text(json.dumps({"ops": "not-a-list"}), encoding="utf-8")
    assert run_cli(["draft", "apply", "-f", str(bad_shape), "--json"], emit=False)[0] == EXIT_VALIDATION

    # Atomic rollback if mid-plan op fails (should leave 0 open drafts created by failed plan)
    fail_plan = tmp_path / "fail_plan.json"
    fail_plan.write_text(
        json.dumps(
            {
                "ops": [
                    {"tool": "create_template", "args": {"id": "tpl-rollback", "name": "Rollback"}},
                    {"tool": "add_leg", "args": {"template_id": "tpl-rollback", "leg_id": "NO-SUCH-LEG"}},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert run_cli(["draft", "apply", "-f", str(fail_plan), "--commit", "--json"], emit=False)[0] == EXIT_NOT_FOUND
    assert reload_calls == []
    with closing(open_cli_db()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM routing_drafts").fetchone()[0] == 0

    # Dry-run plan -> committed=False, no reload, live version stays 2
    good_plan = tmp_path / "good_plan.json"
    good_plan.write_text(
        json.dumps(
            {
                "summary": "Batch tpl",
                "ops": [
                    {"tool": "create_template", "args": {"id": "tpl-batch", "name": "Batch"}},
                    {"tool": "add_leg", "args": {"template_id": "tpl-batch", "leg_id": "A-2", "pos": 0}},
                ],
            }
        ),
        encoding="utf-8",
    )
    c_dry, e_dry = run_cli(["draft", "apply", "-f", str(good_plan), "--json"], emit=False)
    assert c_dry == EXIT_OK and e_dry["data"]["committed"] is False and e_dry["data"]["ops_applied"] == 2
    assert reload_calls == []
    assert run_cli(["state", "show", "--json"], emit=False)[1]["data"]["version"] == 2

    # --commit -> committed=True, version=3, daemon_synced=True
    c_cm, e_cm = run_cli(["draft", "apply", "-f", str(good_plan), "--commit", "--json"], emit=False)
    assert c_cm == EXIT_OK and e_cm["data"]["committed"] is True and e_cm["data"]["version"] == 3
    assert e_cm["data"]["daemon_synced"] is True and len(reload_calls) == 1


def test_rbac_strict_revision_and_schema_map_parity(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    _mock_reload(monkeypatch, online=True)

    # proxy_client blocked everywhere -> exit 5
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "proxy_client")
    assert run_cli(["state", "show", "--json"], emit=False)[0] == EXIT_AUTH
    assert run_cli(["draft", "create", "--json"], emit=False)[0] == EXIT_AUTH

    # external_agent creates draft, needs strict --revision on commit (exit 4 if omitted/wrong), blocked on ui_admin draft
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    admin_did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    assert run_cli(["draft", "simulate", admin_did, "--template", "tpl-chuan", "--json"], emit=False)[0] == EXIT_AUTH
    ext_d = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]
    assert run_cli(["draft", "commit", ext_d["draft_id"], "--base-version", "2", "--json"], emit=False)[0] == EXIT_CONFLICT
    c_ok, e_ok = run_cli(
        ["draft", "commit", ext_d["draft_id"], "--base-version", "2", "--revision", str(ext_d["draft_revision"]), "--json"],
        emit=False,
    )
    assert c_ok == EXIT_OK and e_ok["data"]["version"] == 3

    # internal_assistant blocked on commit and undo -> exit 5
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "internal_assistant")
    asst_d = run_cli(["draft", "create", "--base-version", "3", "--json"], emit=False)[1]["data"]
    assert (
        run_cli(["draft", "commit", asst_d["draft_id"], "--base-version", "3", "--revision", str(asst_d["draft_revision"]), "--json"], emit=False)[0]
        == EXIT_AUTH
    )
    assert run_cli(["version", "undo", "--json"], emit=False)[0] == EXIT_AUTH

    # nhctl schema & map integration
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    c_sch, e_sch = run_cli(["schema", "--json"], emit=False)
    assert c_sch == EXIT_OK
    top_subs = e_sch["data"]["commands"]["subcommands"]
    assert {"state", "draft", "version"} <= set(top_subs.keys())
    assert {"hook", "subchain", "route-policy"} <= set(top_subs["draft"]["subcommands"].keys())
    assert "create" in top_subs["provider"]["subcommands"]
    assert len(e_sch["data"]["skill_tools_22"]) == 22

    c_map, e_map = run_cli(["map", "--json"], emit=False)
    assert c_map == EXIT_OK and any(a["atom"] == "cli_routing_draft" for a in e_map["data"]["atoms"])
    assert any(a["atom"] == "cli_routing_draft_chains" for a in e_map["data"]["atoms"])


def test_draft_simulate_model_flag_and_apply_directory_exit_validation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    _mock_reload(monkeypatch, online=True)

    # draft apply -f <directory> exits 2 (VALIDATION), not 5 (PERMISSION_DENIED)
    dir_path = tmp_path / "some_dir"
    dir_path.mkdir()
    assert run_cli(["draft", "apply", "-f", str(dir_path), "--json"], emit=False)[0] == EXIT_VALIDATION

    # draft simulate --model promotes A-2 (gpt-5-mini) and --max-output 0 succeeds
    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]
    c_sim, e_sim = run_cli(["draft", "simulate", did, "--client", "cli-main", "--model", "gpt-5-mini", "--max-output", "0", "--json"], emit=False)
    assert c_sim == EXIT_OK
    assert e_sim["data"]["leg_id"] == "A-2"
    policy = [{"template_id": "tpl-chuan", "model_aliases": ["gpt-5-mini"]}]
    code, result = run_cli([
        "draft", "route-policy", did, "--client", "cli-main", "--type", "TEXT_TOOL",
        "--policies-json", json.dumps(policy), "--json",
    ], emit=False)
    assert code == EXIT_OK, result
    for model in ("gpt-5-mini", " GpT-5-MiNi ", "\tgpt-5-mini\n"):
        code, result = run_cli([
            "draft", "simulate", did, "--client", "cli-main", "--model", model, "--json",
        ], emit=False)
        assert code == EXIT_OK and result["data"]["leg_id"] == "A-1", result


def test_draft_simulate_turn_requests_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    _mock_reload(monkeypatch, online=True)
    assert (
        run_cli(["leg", "update", "A-1", "--max-requests-per-turn", "5", "--turn-limit-scope", "session", "--json"], emit=False)[0]
        == EXIT_OK
    )
    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]
    c_under, e_under = run_cli(
        ["draft", "simulate", did, "--client", "cli-main", "--turn-requests", "2", "--turn-limit-scope", "session", "--json"],
        emit=False,
    )
    assert c_under == EXIT_OK and e_under["data"]["leg_id"] == "A-1"
    c_over, e_over = run_cli(
        ["draft", "simulate", did, "--client", "cli-main", "--turn-requests", "3", "--turn-limit-scope", "session", "--json"],
        emit=False,
    )
    assert c_over == EXIT_OK and e_over["data"]["leg_id"] == "A-2"

    assert (
        run_cli(["draft", "simulate", did, "--client", "cli-main", "--turn-limit-scope", "global", "--json"], emit=False)[0]
        == EXIT_VALIDATION
    )

    c_es, e_es = run_cli(
        [
            "draft", "leg", "error-script", did, "--leg", "A-1", "--preset", "custom",
            "--rules-json", '[{"on":"turn_limit","action":"stop"}]', "--json",
        ],
        emit=False,
    )
    assert c_es == EXIT_OK and e_es["data"]["error_script"]["turn_limit"] == [{"action": "stop"}]
    c_400, e_400 = run_cli(["draft", "simulate", did, "--client", "cli-main", "--turn-requests", "3", "--json"], emit=False)
    assert c_400 == EXIT_OK and e_400["data"]["final_status"] == 400
    assert e_400["data"]["outcome_category"] == "client_4xx"
    c_cm, _ = run_cli(["draft", "commit", did, "--base-version", "2", "--summary", "Enable stop 400", "--json"], emit=False)
    assert c_cm == EXIT_OK
    st_after = run_cli(["state", "show", "--template", "tpl-chuan", "--json"], emit=False)[1]["data"]
    leg_a1 = next(x for x in st_after["legs"] if x["id"] == "A-1")
    assert leg_a1["error_script"]["turn_limit"] == [{"action": "stop"}]


def test_draft_leg_attr_with_template_toggles_per_chain_enabled(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    _mock_reload(monkeypatch, online=True)

    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]
    c_off, e_off = run_cli(
        ["draft", "leg", "attr", did, "--template", "tpl-chuan", "--leg", "A-1", "--attr", "enabled", "--value", "false", "--json"],
        emit=False,
    )
    assert c_off == EXIT_OK and e_off["data"]["enabled"] is False
    assert e_off["data"]["items"][0] == {"type": "leg", "leg_id": "A-1", "enabled": False}

    c_sim, e_sim = run_cli(["draft", "simulate", did, "--template", "tpl-chuan", "--json"], emit=False)
    assert c_sim == EXIT_OK and e_sim["data"]["leg_id"] == "A-2"

    c_on, e_on = run_cli(
        ["draft", "leg", "attr", did, "--template", "tpl-chuan", "--leg", "A-1", "--attr", "enabled", "--value", "true", "--json"],
        emit=False,
    )
    assert c_on == EXIT_OK and e_on["data"]["enabled"] is True
    assert e_on["data"]["items"][0] == {"type": "leg", "leg_id": "A-1"}


def test_draft_route_policy_add_clear_validation_and_permissions(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    reload_calls = _mock_reload(monkeypatch)
    draft = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]
    did = draft["draft_id"]
    args = ["draft", "route-policy", did, "--client", "cli-main", "--type", "TEXT_TOOL", "--json"]
    for raw in ("{broken", "{}", "null", "[false]"):
        assert run_cli([*args, "--policies-json", raw], emit=False)[0] == EXIT_VALIDATION

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    assert run_cli([*args, "--policies-json", "[]"], emit=False)[0] == EXIT_AUTH
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL")

    payload = [{"template_id": "tpl-chuan", "model_aliases": ["gpt-4o"]}]
    code, result = run_cli([*args, "--policies-json", json.dumps(payload)], emit=False)
    assert code == EXIT_OK, result
    data = result["data"]
    assert data["draft_revision"] == draft["draft_revision"] + 1
    assert data["policies"][0]["model_aliases"] == ["gpt-4o"]
    assert result["next_suggested_commands"] == [f"nhctl draft validate {did} --json", f"nhctl draft diff {did} --json"]
    code, result = run_cli([*args, "--policies-json", "[]"], emit=False)
    assert code == EXIT_OK and result["data"]["policies"] == [], result
    assert reload_calls == []


def test_draft_simulate_at_utc_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]
    code, result = run_cli([
        "draft", "hook", "add", did, "--template", "tpl-chuan", "--hook-type", "time_lock", "--pos", "0",
        "--time-windows-json", '[{"start_hour":0,"end_hour":1,"tz_offset":0}]', "--json",
    ], emit=False)
    assert code == EXIT_OK, result
    args = ["draft", "simulate", did, "--template", "tpl-chuan", "--json", "--at-utc"]
    for stamp, leg in [("1735689600.5", "A-1"), ("1735693200", "A-2")]:
        code, result = run_cli([*args, stamp], emit=False)
        assert code == EXIT_OK and result["data"]["leg_id"] == leg, result
    for stamp in ("nan", "inf", "1e100", "2025-01-01T00:00:00Z"):
        assert run_cli([*args, stamp], emit=False)[0] == EXIT_VALIDATION

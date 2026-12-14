"""Unit tests for L4a_cli/cli_routing_draft_chains (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import json
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.repo_routing_drafts import apply_routing_snapshot
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_routing_draft_chains import register_chain_commands
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_VALIDATION,
    open_cli_db,
    run_cli,
)

_REAL_HTTPX_CLIENT = httpx.Client


def _seed_chain_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_file = tmp_path / "draft_chains.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-key-for-m4-draft-chains")
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: _REAL_HTTPX_CLIENT(
            *a, **{**kw, "transport": httpx.MockTransport(lambda _r: httpx.Response(200, json={"ok": True}))}
        ),
    )
    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            create_provider(
                tx,
                {
                    "id": "prov-c",
                    "name": "Prov C",
                    "prefix": "C",
                    "base_url": "https://api.openai.com/v1",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                },
            )
            create_leg(tx, {"id": "C-1", "provider_id": "prov-c", "name": "C-1", "model_id": "gpt-5"})
            create_leg(tx, {"id": "C-2", "provider_id": "prov-c", "name": "C-2", "model_id": "gpt-5-mini"})
            add_leg_credential(tx, "C-1", {"id": "cred-c1", "label": "K1", "secret": "sk-c1-1111"})
            add_leg_credential(tx, "C-2", {"id": "cred-c2", "label": "K2", "secret": "sk-c2-2222"})
            apply_routing_snapshot(
                tx,
                snapshot={"templates": [{"id": "tpl-base", "name": "Base", "sort_order": 0, "leg_ids": ["C-1", "C-2"]}]},
                new_version=2,
                diff_summary="Seed",
                committed_by="seed",
            )
    return db_file


def test_hook_crud_partial_update_and_errors(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_chain_env(monkeypatch, tmp_path)
    assert callable(register_chain_commands)
    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]

    c_add1, e_add1 = run_cli(
        [
            "draft", "hook", "add", did,
            "--template", "tpl-base", "--id", "hk-1", "--hook-type", "override_ua",
            "--ua-mode", "override", "--user-agent", "HookUA/1.0",
            "--headers-json", '{"X-Hk":"1"}', "--pos", "0", "--json",
        ],
        emit=False,
    )
    assert c_add1 == EXIT_OK and e_add1["data"]["items"][0]["id"] == "hk-1"

    c_add2, _ = run_cli(
        [
            "draft", "hook", "add", did,
            "--template", "tpl-base", "--id", "hk-tmp", "--hook-type", "set_headers",
            "--headers-json", '{"X-Tmp":"1"}', "--json",
        ],
        emit=False,
    )
    assert c_add2 == EXIT_OK

    # Partial update: omit --ua-mode -> must preserve ua_mode="override" (never pass None)
    c_upd, e_upd = run_cli(
        [
            "draft", "hook", "update", did,
            "--template", "tpl-base", "--id", "hk-1",
            "--user-agent", "HookUA/2.0", "--headers-json", '{"X-Hk":"2"}', "--json",
        ],
        emit=False,
    )
    assert c_upd == EXIT_OK
    assert e_upd["data"]["hook"]["ua_mode"] == "override"
    assert e_upd["data"]["hook"]["user_agent"] == "HookUA/2.0"
    assert e_upd["data"]["hook"]["headers"] == {"X-Hk": "2"}

    # Move & remove
    c_mv, e_mv = run_cli(
        ["draft", "hook", "move", did, "--template", "tpl-base", "--id", "hk-1", "--pos", "1", "--json"],
        emit=False,
    )
    assert c_mv == EXIT_OK and e_mv["data"]["items"][1]["id"] == "hk-1"
    c_rm, _ = run_cli(
        ["draft", "hook", "remove", did, "--template", "tpl-base", "--id", "hk-tmp", "--json"],
        emit=False,
    )
    assert c_rm == EXIT_OK

    # Error paths: invalid hook_type, bad headers json, OOB move -> exit 2; missing hook -> exit 3
    assert run_cli(
        ["draft", "hook", "add", did, "--template", "tpl-base", "--hook-type", "bogus_hook", "--json"],
        emit=False,
    )[0] == EXIT_VALIDATION
    assert run_cli(
        ["draft", "hook", "add", did, "--template", "tpl-base", "--hook-type", "set_headers", "--headers-json", "{bad", "--json"],
        emit=False,
    )[0] == EXIT_VALIDATION
    assert run_cli(
        ["draft", "hook", "move", did, "--template", "tpl-base", "--id", "hk-1", "--pos", "99", "--json"],
        emit=False,
    )[0] == EXIT_VALIDATION
    assert run_cli(
        ["draft", "hook", "remove", did, "--template", "tpl-base", "--id", "hk-missing", "--json"],
        emit=False,
    )[0] == EXIT_NOT_FOUND
    assert run_cli(
        ["draft", "hook", "update", did, "--template", "tpl-base", "--id", "hk-missing", "--user-agent", "X/1", "--json"],
        emit=False,
    )[0] == EXIT_NOT_FOUND


def test_time_lock_cli_add_update_and_invalid_inputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_chain_env(monkeypatch, tmp_path)
    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]
    prefix = ["draft", "hook", "add", did, "--template", "tpl-base", "--hook-type", "time_lock"]
    windows = '[{"start_hour":9,"end_hour":11},{"start_hour":13,"end_hour":17}]'
    code, added = run_cli([*prefix, "--id", "clock", "--mode", "allow", "--time-windows-json", windows, "--json"], emit=False)
    assert code == EXIT_OK, added
    update = ["draft", "hook", "update", did, "--template", "tpl-base", "--id", "clock"]
    code, updated = run_cli([*update, "--mode", "block", "--json"], emit=False)
    assert code == EXIT_OK, updated
    assert updated["data"]["hook"]["mode"] == "block"
    assert updated["data"]["hook"]["time_windows"] == added["data"]["hook"]["time_windows"]
    assert run_cli([*update, "--time-windows-json", '[{"start_hour":22,"end_hour":2}]', "--json"], emit=False)[0] == EXIT_OK
    for extra in (["--time-windows-json", "{bad"], ["--time-windows-json", "[]"],
                  ["--time-windows-json", windows, "--mode", "bogus"], []):
        assert run_cli([*prefix, *extra, "--json"], emit=False)[0] == EXIT_VALIDATION


def test_cache_hit_guard_cli_add_and_switch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_chain_env(monkeypatch, tmp_path)
    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]
    args = [did, "--template", "tpl-base", "--id", "guard", "--json"]
    guard = {"type": "hook", "hook_type": "cache_hit_guard", "id": "guard"}
    code, added = run_cli(["draft", "hook", "add", *args, "--hook-type", "cache_hit_guard", "--pos", "0"], emit=False)
    assert code == EXIT_OK, added
    assert added["data"]["items"][0] == added["data"]["hook"] == guard
    update = ["draft", "hook", "update", *args, "--hook-type"]
    code, changed = run_cli([*update, "set_headers", "--label", "Main", "--headers-json", '{"X-Test":"1"}'], emit=False)
    assert code == EXIT_OK, changed
    assert changed["data"]["hook"]["headers"] == {"X-Test": "1"}
    code, restored = run_cli([*update, "cache_hit_guard"], emit=False)
    assert code == EXIT_OK, restored
    assert restored["data"]["hook"] == {**guard, "label": "Main"}


def test_subchain_crud_cycle_and_items_attr(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_chain_env(monkeypatch, tmp_path)
    did = run_cli(["draft", "create", "--base-version", "2", "--json"], emit=False)[1]["data"]["draft_id"]

    run_cli(["draft", "template", "create", did, "--id", "tpl-sub-a", "--name", "SubA", "--json"], emit=False)
    run_cli(["draft", "leg", "add", did, "--template", "tpl-sub-a", "--leg", "C-1", "--json"], emit=False)
    run_cli(["draft", "template", "create", did, "--id", "tpl-sub-b", "--name", "SubB", "--json"], emit=False)
    run_cli(["draft", "leg", "add", did, "--template", "tpl-sub-b", "--leg", "C-2", "--json"], emit=False)
    run_cli(["draft", "template", "create", did, "--id", "tpl-par", "--name", "Par", "--json"], emit=False)
    run_cli(["draft", "leg", "add", did, "--template", "tpl-par", "--leg", "C-2", "--json"], emit=False)

    assert run_cli(
        ["draft", "subchain", "add", did, "--template", "tpl-par", "--sub-template", "tpl-sub-a", "--json"],
        emit=False,
    )[0] == EXIT_OK
    assert run_cli(
        ["draft", "subchain", "add", did, "--template", "tpl-par", "--sub-template", "tpl-sub-b", "--json"],
        emit=False,
    )[0] == EXIT_OK
    c_mv, e_mv = run_cli(
        ["draft", "subchain", "move", did, "--template", "tpl-par", "--sub-template", "tpl-sub-a", "--pos", "0", "--json"],
        emit=False,
    )
    assert c_mv == EXIT_OK and e_mv["data"]["items"][0]["template_id"] == "tpl-sub-a"
    c_rm, e_rm = run_cli(
        ["draft", "subchain", "remove", did, "--template", "tpl-par", "--sub-template", "tpl-sub-b", "--json"],
        emit=False,
    )
    assert c_rm == EXIT_OK and [it["type"] for it in e_rm["data"]["items"]] == ["template", "leg"]

    # Self-cycle & unknown sub-template -> exit 2
    assert run_cli(
        ["draft", "subchain", "add", did, "--template", "tpl-par", "--sub-template", "tpl-par", "--json"],
        emit=False,
    )[0] == EXIT_VALIDATION
    assert run_cli(
        ["draft", "subchain", "add", did, "--template", "tpl-par", "--sub-template", "tpl-missing-999", "--json"],
        emit=False,
    )[0] == EXIT_VALIDATION

    # draft template attr --attr items
    raw_items = json.dumps([{"type": "template", "template_id": "tpl-sub-a"}, {"type": "leg", "leg_id": "C-2"}])
    c_at, e_at = run_cli(
        ["draft", "template", "attr", did, "--id", "tpl-par", "--attr", "items", "--value", raw_items, "--json"],
        emit=False,
    )
    assert c_at == EXIT_OK and [it["type"] for it in e_at["data"]["template"]["items"]] == ["template", "leg"]

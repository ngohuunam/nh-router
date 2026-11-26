"""Unit tests for L4a_cli/cli_catalog_validation (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import open_connection, transaction
from app.atoms.L2_domain.error_script_engine import ErrorScriptValidationError, validate_error_script
from app.atoms.L4a_cli.cli_catalog_validation import normalize_cli_leg_error_script


def test_normalize_cli_leg_error_script_unwraps_and_merges_with_cur_leg(tmp_path: Path) -> None:
    db_file = tmp_path / "cli_cat_val.db"
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-cv",
                "name": "Prov CV",
                "prefix": "CV",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(
            tx,
            {
                "id": "CV-1",
                "name": "CV Leg",
                "provider_id": "prov-cv",
                "model_id": "gpt-5",
                "max_requests_per_turn": 5,
                "error_script_preset": "custom",
                "error_script": {
                    "5xx": [{"action": "stop"}],
                    "429": [{"action": "next_leg"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "stop"}],
                    "key_exhausted": [{"action": "next_leg"}],
                    "turn_limit": [{"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                },
            },
        )

    # 1. Create without conn/leg_id: unwraps {"preset", "rules"} against standard
    res_add = normalize_cli_leg_error_script(
        {"error_script_json": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}}
    )
    assert res_add["error_script_preset"] == "custom"
    assert res_add["error_script"]["turn_limit"] == [{"action": "stop"}]
    assert "5xx" in res_add["error_script"]
    assert "error_script_json" not in res_add

    # 2. Update with conn + leg_id: preserves cur_leg's custom 5xx: stop
    conn = open_connection(db_file, readonly=True)
    try:
        res_upd = normalize_cli_leg_error_script(
            {"error_script_json": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
            conn=conn,
            leg_id="CV-1",
        )
        assert res_upd["error_script"]["5xx"] == [{"action": "stop"}]
        assert res_upd["error_script"]["turn_limit"] == [{"action": "stop"}]

        # 3. Partial ERROR_CLASSES with error_script_preset
        res_partial = normalize_cli_leg_error_script(
            {"error_script_preset": "custom", "error_script_json": {"turn_limit": [{"action": "stop"}]}},
            conn=conn,
            leg_id="CV-1",
        )
        assert res_partial["error_script"]["5xx"] == [{"action": "stop"}]
        assert res_partial["error_script"]["turn_limit"] == [{"action": "stop"}]
    finally:
        conn.close()


def test_normalize_cli_leg_error_script_rejects_empty_custom_and_preserves_bogus(tmp_path: Path) -> None:
    # Empty {} under custom does NOT silently expand to standard
    res_empty_flag = normalize_cli_leg_error_script({"error_script_preset": "custom", "error_script_json": {}})
    assert "5xx" not in res_empty_flag["error_script"]
    assert validate_error_script(res_empty_flag["error_script"])[0]

    res_empty_wrap = normalize_cli_leg_error_script({"error_script_json": {"preset": "custom", "rules": {}}})
    assert "5xx" not in res_empty_wrap["error_script"]
    assert validate_error_script(res_empty_wrap["error_script"])[0]

    # Unknown outer key passes through untouched for _chk_es_strict to reject
    res_bogus = normalize_cli_leg_error_script({"error_script_json": {"bogus": []}})
    assert res_bogus["error_script_json"] == {"bogus": []}

    # Bogus preset raises ErrorScriptValidationError (cli_exit_code=2)
    with pytest.raises(ErrorScriptValidationError):
        normalize_cli_leg_error_script({"error_script_json": {"preset": "bogus_preset", "rules": {}}})


def test_normalize_cli_leg_error_script_full_script_without_preset_normalizes_custom_rules() -> None:
    full = {
        "error_script_json": {
            "5xx": [{"action": "next_leg"}],
            "429": [{"action": "next_leg"}],
            "timeout": [{"action": "next_leg"}],
            "stream_error": [{"action": "next_leg"}],
            "key_exhausted": [{"action": "next_leg"}],
            "4xx": [{"action": "next_leg"}],
            "turn_limit": [{"action": "next_leg"}],
            "custom_rules": [{"id": "r1", "status_codes": "402, 403", "steps": ["next_leg"]}],
        }
    }
    res = normalize_cli_leg_error_script(full)
    cr = res["error_script"]["custom_rules"][0]
    assert cr["status_codes"] == [402, 403]
    assert cr["steps"] == [{"action": "next_leg"}]

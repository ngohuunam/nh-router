"""Unit tests for L4b_http/http_catalog_validation (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import pytest

from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L2_domain.error_script_engine import validate_error_script
from app.atoms.L4b_http.http_catalog_validation import (
    normalize_leg_error_script_body,
    validate_key_patch_body,
)


def test_validate_key_patch_body_enforces_active_or_disabled() -> None:
    with pytest.raises(CatalogValidationError):
        validate_key_patch_body({})

    out_act = validate_key_patch_body({"status": " ACTIVE ", "label": "K1"})
    assert out_act["status"] == "active"
    out_dis = validate_key_patch_body({"status": "disabled"})
    assert out_dis["status"] == "disabled"

    for bad in ("dead", "cooldown", "reauth_required", "bogus", "", True, 123):
        with pytest.raises(CatalogValidationError):
            validate_key_patch_body({"status": bad})


def test_normalize_leg_error_script_body_unwraps_preset_rules_and_preserves_invalid() -> None:
    cur_leg = {
        "error_script_preset": "standard",
        "error_script": {
            "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
            "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
            "timeout": [{"action": "next_leg"}],
            "stream_error": [{"action": "stop"}],
            "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
            "turn_limit": [{"action": "next_leg"}],
            "4xx": [{"action": "stop"}],
        },
    }
    res = normalize_leg_error_script_body(
        {"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
        cur_leg=cur_leg,
    )
    assert res["error_script_preset"] == "custom"
    assert res["error_script"]["turn_limit"] == [{"action": "stop"}]
    assert res["error_script"]["5xx"] == cur_leg["error_script"]["5xx"]

    # POST without cur_leg but with partial rules mapping also succeeds
    res_post = normalize_leg_error_script_body(
        {"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}}
    )
    assert res_post["error_script"]["turn_limit"] == [{"action": "stop"}]
    assert "5xx" in res_post["error_script"]

    # Unknown outer key like {"bogus": []} passes through untouched so validator catches it
    res_bogus = normalize_leg_error_script_body({"error_script": {"bogus": []}})
    assert res_bogus["error_script"] == {"bogus": []}

    # Invalid preset inside wrapper raises CatalogValidationError
    with pytest.raises(CatalogValidationError):
        normalize_leg_error_script_body({"error_script": {"preset": "bogus_preset", "rules": {}}})


def test_normalize_leg_error_script_body_rejects_empty_custom_rules_expansion() -> None:
    cur_leg = {"error_script_preset": "standard", "error_script": {"5xx": [{"action": "stop"}]}}
    # Empty {} under custom must NOT expand to PRESET_SCRIPTS['standard'] or cur_leg
    res_post = normalize_leg_error_script_body({"error_script_preset": "custom", "error_script": {}})
    assert "5xx" not in res_post["error_script"]
    assert validate_error_script(res_post["error_script"])[0]

    res_patch = normalize_leg_error_script_body(
        {"error_script_preset": "custom", "error_script": {}},
        cur_leg=cur_leg,
    )
    assert "5xx" not in res_patch["error_script"]
    assert validate_error_script(res_patch["error_script"])[0]

    res_wrap = normalize_leg_error_script_body(
        {"error_script": {"preset": "custom", "rules": {}}},
        cur_leg=cur_leg,
    )
    assert "5xx" not in res_wrap["error_script"]
    assert validate_error_script(res_wrap["error_script"])[0]


def test_normalize_leg_error_script_body_full_script_without_preset_normalizes_custom_rules() -> None:
    full_body = {
        "error_script": {
            "5xx": [{"action": "next_leg"}],
            "429": [{"action": "next_leg"}],
            "timeout": [{"action": "next_leg"}],
            "stream_error": [{"action": "next_leg"}],
            "key_exhausted": [{"action": "next_leg"}],
            "4xx": [{"action": "next_leg"}],
            "turn_limit": [{"action": "next_leg"}],
            "auto_lock_keys": False,
            "custom_rules": [{"id": "r1", "status_codes": "402, 403", "steps": ["next_leg"]}],
        }
    }
    res = normalize_leg_error_script_body(full_body)
    es = res["error_script"]
    assert es["auto_lock_keys"] is False
    assert es["custom_rules"][0]["status_codes"] == [402, 403]
    assert es["custom_rules"][0]["steps"] == [{"action": "next_leg"}]

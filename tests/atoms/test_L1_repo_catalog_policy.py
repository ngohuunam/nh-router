"""Unit tests for L1_persistence/repo_catalog_policy."""
from __future__ import annotations

import sqlite3

import pytest

from app.atoms.L1_persistence.repo_catalog_policy import (
    _ENUMS,
    _enum,
    has_active_turn_limit_ceiling,
    merge_provider_extra,
    validate_cred_turn_limit_ceiling_removal,
    validate_leg_error_script_turn_limit,
    validate_provider_turn_limit_ceiling_update,
)
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L1_persistence.schema_ddl import apply_schema


@pytest.mark.parametrize("is_update", [False, True])
def test_buffered_stream_recovery_extra_merge(is_update: bool) -> None:
    cur = {"issuer_scope": "org-a", "buffered_stream_recovery": True}
    merged, changed = merge_provider_extra(cur, {"extra": {"buffered_stream_recovery": False}}, is_update=is_update)
    assert changed is True
    assert merged["buffered_stream_recovery"] is False
    assert ("issuer_scope" in merged) is is_update
    assert cur["buffered_stream_recovery"] is True
    assert merge_provider_extra(merged, {"extra": {"tag": "kept"}}, is_update=True)[0] == {**merged, "tag": "kept"}
    for bad in (None, "true", "false", 0, 1, 0.0, 1.0, [], {}):
        with pytest.raises(CatalogValidationError, match="buffered_stream_recovery.*bool"):
            merge_provider_extra(cur, {"extra": {"buffered_stream_recovery": bad}}, is_update=is_update)
    assert merge_provider_extra({}, {}, is_update=is_update) == ({}, False)


@pytest.mark.parametrize('field', ['extra', 'extra_json'])
def test_buffer_duration_is_optional_and_strict(field):
    import json

    key = 'buffered_stream_max_duration_s'
    def payload(value):
        extra = {key: value}
        return {field: json.dumps(extra) if field == 'extra_json' else extra}

    for seconds in (1, 240, 3600):
        saved, changed = merge_provider_extra({}, payload(seconds), is_update=False)
        assert changed and saved == {key: seconds}
        assert merge_provider_extra(saved, {'extra': {'buffered_stream_recovery': False}}, is_update=True)[0][key] == seconds
    for bad in (None, True, False, '240', 1.0, 1.5, -1, 0, 3601, [], {}):
        with pytest.raises(CatalogValidationError, match=key):
            merge_provider_extra({key: 240}, payload(bad), is_update=True)


def test_enums_and_enum_validation() -> None:
    assert "disabled" in _ENUMS["cred_status"]
    assert _ENUMS["turn_limit_scope"] == ("turn", "session")
    assert _ENUMS["ua_mode"] == ("passthrough", "fallback", "override")
    assert _enum("disabled", "status", "cred_status") == "disabled"
    with pytest.raises(CatalogValidationError):
        _enum("invalid", "status", "cred_status")


def test_merge_provider_extra_partial_merge_top_level_and_strip_headers() -> None:
    cur = {"issuer_scope": "org-1", "headers": {"X-Old": "1"}}
    merged, changed = merge_provider_extra(
        cur,
        {
            "extra": {"ua_mode": "fallback", "user_agent": "  HermesAgent/1.0  ", "extra_headers": {"X-Custom": "ok"}},
            "ua_mode": "override",
            "headers": {"X-Top": "yes", "Authorization": "Bearer secret", "Host": "evil.com", "X-Api-Key": "k"},
        },
        is_update=True,
    )
    assert changed is True
    assert merged["issuer_scope"] == "org-1"
    assert merged["ua_mode"] == "override"
    assert merged["user_agent"] == "HermesAgent/1.0"
    assert merged["extra_headers"] == {"X-Top": "yes"}
    assert "headers" not in merged

    cleared, _ = merge_provider_extra(merged, {"user_agent": None, "ua_mode": "", "extra_headers": {}}, is_update=True)
    assert cleared == {"issuer_scope": "org-1"}

    for bad in (
        {"ua_mode": "bad"},
        {"user_agent": "bad\nua"},
        {"extra_headers": {"Bad Header": "1"}},
        {"extra_headers": {"X-Ok": "bad\rval"}},
        {"extra_headers": {"X-Ok": 123}},
    ):
        with pytest.raises(CatalogValidationError):
            merge_provider_extra({}, bad, is_update=False)


def test_turn_limit_ceiling_and_error_script_validation() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        apply_schema(conn)
        conn.execute(
            "INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, created_at, updated_at) "
            "VALUES ('p1', 'P1', 'P', 'https://api.example.com', 'openai', 'api_key', 'topup', 1.0, 1.0)"
        )
        conn.execute(
            "INSERT INTO legs (id, provider_id, name, model_id, catalog_capabilities_json, capabilities_json, "
            "error_script_json, created_at, updated_at) VALUES ('P-1', 'p1', 'L1', 'm1', '{}', '{}', '{}', 1.0, 1.0)"
        )
        prov_no_tl = {"max_requests_per_turn": None}
        prov_with_tl = {"max_requests_per_turn": 10}
        stop_es = {"turn_limit": [{"action": "stop"}]}
        next_es = {"turn_limit": [{"action": "next_leg"}]}

        assert has_active_turn_limit_ceiling(conn, "P-1", None, prov_no_tl) is False
        validate_leg_error_script_turn_limit(conn, "P-1", None, prov_no_tl, next_es)
        with pytest.raises(CatalogValidationError):
            validate_leg_error_script_turn_limit(conn, "P-1", None, prov_no_tl, stop_es)

        assert has_active_turn_limit_ceiling(conn, "P-1", 5, prov_no_tl) is True
        assert has_active_turn_limit_ceiling(conn, "P-1", None, prov_with_tl) is True
        validate_leg_error_script_turn_limit(conn, "P-1", 5, prov_no_tl, stop_es)

        conn.execute(
            "INSERT INTO leg_credentials (id, leg_id, cred_type, label, secret_ciphertext, masked_value, "
            "key_fingerprint, max_requests_per_turn, created_at) VALUES ('c1', 'P-1', 'api_key', 'K', 'e', 'm', 'f', 3, 1.0)"
        )
        assert has_active_turn_limit_ceiling(conn, "P-1", None, prov_no_tl) is True
        validate_leg_error_script_turn_limit(conn, "P-1", None, prov_no_tl, stop_es)
    finally:
        conn.close()


def test_merge_provider_extra_cross_field_case_insensitive_header_dedup() -> None:
    merged, changed = merge_provider_extra(
        {},
        {
            "headers": {"X-Foo": "old", "X-Keep": "1"},
            "extra_headers": {"x-foo": "new", "Authorization": "Bearer strip"},
        },
        is_update=False,
    )
    assert changed is True
    assert merged["extra_headers"] == {"X-Keep": "1", "x-foo": "new"}


def test_cross_entity_turn_limit_ceiling_removal_validators() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        apply_schema(conn)
        conn.execute(
            "INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, "
            "max_requests_per_turn, allow_requests_per_turn, created_at, updated_at) "
            "VALUES ('p1', 'P1', 'P', 'https://api.example.com', 'openai', 'api_key', 'topup', 10, 8, 1.0, 1.0)"
        )
        conn.execute(
            "INSERT INTO legs (id, provider_id, name, model_id, catalog_capabilities_json, capabilities_json, "
            "error_script_json, created_at, updated_at) "
            "VALUES ('P-1', 'p1', 'L1', 'm1', '{}', '{}', '{\"turn_limit\":[{\"action\":\"stop\"}]}', 1.0, 1.0)"
        )
        with pytest.raises(CatalogValidationError):
            validate_provider_turn_limit_ceiling_update(conn, "p1", None)
        validate_provider_turn_limit_ceiling_update(conn, "p1", 5)

        conn.execute("UPDATE providers SET max_requests_per_turn = NULL, allow_requests_per_turn = NULL WHERE id = 'p1'")
        conn.execute(
            "INSERT INTO leg_credentials (id, leg_id, cred_type, label, secret_ciphertext, masked_value, "
            "key_fingerprint, max_requests_per_turn, created_at) VALUES ('c1', 'P-1', 'api_key', 'K1', 'e', 'm', 'f1', 5, 1.0)"
        )
        with pytest.raises(CatalogValidationError):
            validate_cred_turn_limit_ceiling_removal(conn, "P-1", "c1")

        conn.execute(
            "INSERT INTO leg_credentials (id, leg_id, cred_type, label, secret_ciphertext, masked_value, "
            "key_fingerprint, max_requests_per_turn, created_at) VALUES ('c2', 'P-1', 'api_key', 'K2', 'e', 'm', 'f2', 7, 1.0)"
        )
        validate_cred_turn_limit_ceiling_removal(conn, "P-1", "c1")
    finally:
        conn.close()


def test_error_script_wants_stop_is_case_insensitive() -> None:
    from app.atoms.L1_persistence.repo_catalog_policy.atom import _error_script_wants_stop

    assert _error_script_wants_stop({"turn_limit": [{"action": "STOP"}]}) is True
    assert _error_script_wants_stop({"turn_limit": [{"action": " Return_400 "}]}) is True
    assert _error_script_wants_stop({"turn_limit": ["STOP"]}) is True
    assert _error_script_wants_stop({"turn_limit": [{"action": "NEXT_LEG"}]}) is False


@pytest.mark.parametrize("field", ["extra", "extra_json"])
def test_prompt_replacements_normalized_kept_on_partial_and_cleared_by_empty(field: str) -> None:
    rule = {"find": "Always reply in pirate speak."}
    merged, _ = merge_provider_extra({"tag": "x"}, {field: {"prompt_replacements": [rule]}}, is_update=True)
    assert merged == {"tag": "x", "prompt_replacements": [
        {"id": "r1", "find": rule["find"], "replace": "", "scope": "system", "enabled": True},
    ]}
    assert merge_provider_extra(merged, {field: {"tag": "y"}}, is_update=True)[0]["prompt_replacements"] == merged["prompt_replacements"]
    for empty in ([], None):
        cleared, _ = merge_provider_extra(merged, {field: {"prompt_replacements": empty}}, is_update=True)
        assert "prompt_replacements" not in cleared and cleared["tag"] == "x"
    with pytest.raises(CatalogValidationError, match=r"extra\.prompt_replacements\[0\]\.scope"):
        merge_provider_extra({}, {field: {"prompt_replacements": [{"find": "a", "scope": "assistant"}]}}, is_update=False)


def test_deduplicate_provider_rule_survives_partial_update_and_rejects_integer() -> None:
    rule = {"find": "old", "replace": "new", "deduplicate": True}
    merged, changed = merge_provider_extra({}, {"extra": {"prompt_replacements": [rule]}}, is_update=False)
    saved = merged["prompt_replacements"][0]
    assert changed and saved["deduplicate"] is True
    updated, _ = merge_provider_extra(merged, {"extra": {"tag": "keep"}}, is_update=True)
    assert updated["prompt_replacements"] == [saved]
    with pytest.raises(CatalogValidationError, match=r"extra\.prompt_replacements\[0\]\.deduplicate"):
        merge_provider_extra(merged, {"extra": {"prompt_replacements": [{**rule, "deduplicate": 1}]}}, is_update=True)

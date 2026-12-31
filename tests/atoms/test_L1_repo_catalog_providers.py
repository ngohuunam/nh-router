"""Unit tests for L1_persistence/repo_catalog_providers."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_providers import (
    create_provider,
    delete_provider,
    get_provider,
    update_provider,
)
from app.atoms.L1_persistence.repo_row_codec import CatalogConflictError, CatalogValidationError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_provider_buffered_stream_recovery_roundtrip_and_partial_extra_merge(tmp_path: Path) -> None:
    db = tmp_path / "buffered.db"
    init_database(db)
    base = {
        "name": "Buffered", "prefix": "B", "base_url": "https://api.example.com",
        "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
    }
    with transaction(db) as conn:
        p = create_provider(conn, {**base, "extra": {"issuer_scope": "org-a"}})
        assert "buffered_stream_recovery" not in p["extra"]
        p = update_provider(conn, p["id"], {"extra": {"buffered_stream_recovery": True}})
        assert p["extra"] == {"issuer_scope": "org-a", "buffered_stream_recovery": True}
        p = update_provider(conn, p["id"], {"extra_json": '{"user_agent":"Test/1.0"}'})
        assert p["extra"]["buffered_stream_recovery"] is True
        p = update_provider(conn, p["id"], {"extra": {"buffered_stream_recovery": False}})
        expected = {"issuer_scope": "org-a", "user_agent": "Test/1.0", "buffered_stream_recovery": False}
        assert p["extra"] == expected
        assert update_provider(conn, p["id"], {"plan_name": "Pro"})["extra"] == expected
        assert update_provider(conn, p["id"], {"extra": {}})["extra"] == expected
    with transaction(db) as conn:
        assert get_provider(conn, p["id"])["extra"] == expected
        for i, enabled in enumerate((True, False)):
            created = create_provider(conn, {
                **base, "id": f"buffered-{i}", "name": f"Buffered {i}", "prefix": f"B{i}",
                "extra": {"buffered_stream_recovery": enabled},
            })
            assert created["extra"]["buffered_stream_recovery"] is enabled


def test_provider_prompt_deduplicate_survives_crud_and_database_reload(tmp_path: Path) -> None:
    db = tmp_path / "prompt_replacements.db"
    init_database(db)
    base = {
        "name": "Prompt Provider", "prefix": "P", "base_url": "https://api.example.com",
        "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
    }
    rules = [{
        "id": "dedupe", "find": "old", "replace": "new", "scope": "system",
        "enabled": True, "deduplicate": True,
    }]
    with transaction(db) as conn:
        created = create_provider(conn, {**base, "extra": {"prompt_replacements": rules}})
        assert created["extra"]["prompt_replacements"] == rules
        updated = update_provider(conn, created["id"], {"plan_name": "Pro"})
        assert updated["extra"]["prompt_replacements"] == rules
    with transaction(db) as conn:
        persisted = get_provider(conn, created["id"])
    assert persisted["extra"]["prompt_replacements"] == rules


@pytest.mark.parametrize("field", ["extra", "extra_json"])
@pytest.mark.parametrize("bad", [None, "true", "false", 0, 1, 0.0, 1.0, [], {}])
def test_provider_buffered_stream_recovery_rejects_non_bool(tmp_path: Path, field: str, bad: object) -> None:
    import json

    db = tmp_path / "buffered_invalid.db"
    init_database(db)
    base = {
        "name": "Buffered", "prefix": "B", "base_url": "https://api.example.com",
        "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
    }
    extra = {"buffered_stream_recovery": bad}
    patch = {field: json.dumps(extra) if field == "extra_json" else extra}
    with transaction(db) as conn:
        with pytest.raises(CatalogValidationError, match="buffered_stream_recovery.*bool"):
            create_provider(conn, {**base, **patch})
        p = create_provider(conn, {**base, "extra": {"buffered_stream_recovery": True}})
        with pytest.raises(CatalogValidationError, match="buffered_stream_recovery.*bool"):
            update_provider(conn, p["id"], patch)
        assert get_provider(conn, p["id"])["extra"] == {"buffered_stream_recovery": True}


def test_provider_create_update_ssrf_and_protocol_cleanup(tmp_path: Path) -> None:
    db = tmp_path / "prov.db"
    init_database(db)
    with transaction(db) as conn:
        with pytest.raises(CatalogValidationError):
            create_provider(
                conn,
                {
                    "name": "Bad",
                    "prefix": "B",
                    "base_url": "http://169.254.169.254",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                },
            )
        p = create_provider(
            conn,
            {
                "name": "OpenAI Main",
                "prefix": "O",
                "base_url": "https://api.openai.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
                "protocol_capabilities": {"origin_protocol": "openai"},
            },
        )
        assert p["id"] == "prov-openai-main"
        updated = update_provider(conn, p["id"], {"protocol": "anthropic"})
        assert "origin_protocol" not in updated["protocol_capabilities"]
        assert get_provider(conn, p["id"])["protocol"] == "anthropic"


def test_delete_provider_blocked_when_leg_exists(tmp_path: Path) -> None:
    db = tmp_path / "prov2.db"
    init_database(db)
    with transaction(db) as conn:
        p = create_provider(
            conn,
            {
                "id": "p1",
                "name": "P1",
                "prefix": "P",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        conn.execute(
            "INSERT INTO legs (id, provider_id, name, model_id, catalog_capabilities_json, capabilities_json, "
            "error_script_json, created_at, updated_at) VALUES ('P-1', 'p1', 'L1', 'm1', '{}', '{}', '{}', 1.0, 1.0)"
        )
        with pytest.raises(CatalogConflictError):
            delete_provider(conn, "p1")
        conn.execute("DELETE FROM legs WHERE id = 'P-1'")
        delete_provider(conn, p["id"])


def test_m7_r2_provider_url_float_and_int_bounds(tmp_path: Path) -> None:
    db = tmp_path / "prov_r2.db"
    init_database(db)
    base = {
        "name": "Base", "prefix": "B", "base_url": "https://api.example.com",
        "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
    }
    with transaction(db) as conn:
        for bad in (
            {**base, "topup_url": "javascript:alert(1)"},
            {**base, "manage_url": "data:text/html,x"},
            {**base, "balance_api_path": "//evil.com/steal"},
            {**base, "last_balance_vnd": float("nan")},
            {**base, "last_ping_ms": "bad"},
            {**base, "poll_interval_sec": 0},
            {**base, "reset_day": 99},
            {**base, "id": "bad/id"},
        ):
            with pytest.raises(CatalogValidationError):
                create_provider(conn, bad)
        p = create_provider(conn, {**base, "topup_url": "https://pay.example.com", "reset_day": 15})
        with pytest.raises(CatalogValidationError):
            update_provider(conn, p["id"], {"balance_api_path": "//evil.com"})
        with pytest.raises(CatalogValidationError):
            update_provider(conn, p["id"], {"poll_interval_sec": -1})


def test_rem02_empty_str_fields_none_coercion_and_type_validation(tmp_path: Path) -> None:
    db = tmp_path / "prov_rem02.db"
    init_database(db)
    base = {
        "name": "Rem02",
        "prefix": "R",
        "base_url": "https://api.example.com",
        "protocol": "openai",
        "auth_mode": "api_key",
        "billing_mode": "topup",
    }
    nullable_cols = ("plan_name", "last_balance_raw", "quota_source_note", "last_ping_status")
    with transaction(db) as conn:
        p = create_provider(conn, {**base, **{k: None for k in nullable_cols}})
        for k in nullable_cols:
            assert p[k] == ""
        upd = update_provider(
            conn,
            p["id"],
            {
                "plan_name": " Pro ",
                "last_balance_raw": None,
                "quota_source_note": " manual ",
                "last_ping_status": None,
            },
        )
        assert upd["plan_name"] == "Pro"
        assert upd["last_balance_raw"] == ""
        assert upd["quota_source_note"] == "manual"
        assert upd["last_ping_status"] == ""
        for k in nullable_cols:
            for bad in (True, 123):
                with pytest.raises(CatalogValidationError):
                    create_provider(conn, {**base, k: bad})
                with pytest.raises(CatalogValidationError):
                    update_provider(conn, p["id"], {k: bad})


def test_provider_turn_limit_and_patterns_crud(tmp_path: Path) -> None:
    db = tmp_path / "prov_tl.db"
    init_database(db)
    base = {
        "name": "TurnProv", "prefix": "TP", "base_url": "https://api.example.com",
        "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
    }
    with transaction(db) as conn:
        p = create_provider(
            conn,
            {**base, "max_requests_per_turn": 20, "turn_limit_error_patterns": ["custom limit", "re:turn_\\d+"]},
        )
        assert p["max_requests_per_turn"] == 20
        assert p["allow_requests_per_turn"] == 18
        assert p["turn_limit_error_patterns"] == ["custom limit", "re:turn_\\d+"]
        p2 = update_provider(conn, p["id"], {"max_requests_per_turn": 30})
        assert (p2["max_requests_per_turn"], p2["allow_requests_per_turn"]) == (30, 28)
        p3 = update_provider(conn, p["id"], {"max_requests_per_turn": None})
        assert (p3["max_requests_per_turn"], p3["allow_requests_per_turn"]) == (None, None)


def test_provider_ua_extra_partial_merge_and_turn_limit_scope(tmp_path: Path) -> None:
    db = tmp_path / "prov_ua.db"
    init_database(db)
    with transaction(db) as conn:
        p = create_provider(
            conn,
            {
                "name": "Xingchi",
                "prefix": "X",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
                "turn_limit_scope": "session",
                "extra": {"issuer_scope": "org-a"},
                "ua_mode": "fallback",
                "user_agent": "HermesAgent/1.0",
                "extra_headers": {"X-App": "nh", "Authorization": "Bearer leak"},
            },
        )
        assert p["turn_limit_scope"] == "session"
        assert p["extra"] == {
            "issuer_scope": "org-a",
            "ua_mode": "fallback",
            "user_agent": "HermesAgent/1.0",
            "extra_headers": {"X-App": "nh"},
        }
        upd = update_provider(conn, p["id"], {"extra": {"ua_mode": "override"}, "turn_limit_scope": "turn"})
        assert upd["turn_limit_scope"] == "turn"
        assert upd["extra"]["issuer_scope"] == "org-a"
        assert upd["extra"]["ua_mode"] == "override"
        assert upd["extra"]["user_agent"] == "HermesAgent/1.0"
        with pytest.raises(CatalogValidationError):
            update_provider(conn, p["id"], {"ua_mode": "bad"})
        with pytest.raises(CatalogValidationError):
            update_provider(conn, p["id"], {"turn_limit_scope": "bogus"})


def test_update_provider_blocks_clearing_ceiling_when_child_leg_has_turn_limit_stop(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
    from app.atoms.L1_persistence.repo_catalog_legs import DEFAULT_ERROR_SCRIPT, create_leg, update_leg

    db = tmp_path / "prov_stop_guard.db"
    init_database(db)
    stop_es = {**DEFAULT_ERROR_SCRIPT, "turn_limit": [{"action": "stop"}]}
    with transaction(db) as conn:
        p = create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
                "max_requests_per_turn": 10,
            },
        )
        leg = create_leg(conn, {"id": "P-1", "provider_id": p["id"], "name": "L1", "model_id": "m1", "error_script": stop_es})
        with pytest.raises(CatalogValidationError):
            update_provider(conn, p["id"], {"max_requests_per_turn": None})

        # Allowed when a credential on the child leg holds a ceiling > 0
        cred = add_leg_credential(conn, leg["id"], {"label": "K1", "secret": "sk-123456", "max_requests_per_turn": 5})
        upd_with_cred = update_provider(conn, p["id"], {"max_requests_per_turn": None})
        assert upd_with_cred["max_requests_per_turn"] is None

        # Also allowed when the child leg itself holds a ceiling > 0
        update_provider(conn, p["id"], {"max_requests_per_turn": 10})
        update_leg(conn, leg["id"], {"max_requests_per_turn": 8})
        from app.atoms.L1_persistence.repo_catalog_creds import delete_leg_credential
        delete_leg_credential(conn, cred["id"])
        upd_with_leg = update_provider(conn, p["id"], {"max_requests_per_turn": None})
        assert upd_with_leg["max_requests_per_turn"] is None

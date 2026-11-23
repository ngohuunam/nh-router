"""Unit tests for L1_persistence/repo_row_codec."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_row_codec import (
    CatalogConflictError,
    CatalogNotFoundError,
    CatalogValidationError,
    apply_catalog_patch,
    insert_catalog_row,
    next_leg_id,
    next_slug,
    one_row,
    opt_http_url,
    parse_catalog_bool,
    parse_catalog_float,
    parse_catalog_int,
    pick_json_field,
    req_str_field,
    validate_entity_id,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_scalar_and_json_parsers_validate_strictly() -> None:
    assert parse_catalog_int("42", "x") == 42
    assert parse_catalog_bool("yes", "b") is True
    assert parse_catalog_bool("0", "b") is False
    assert parse_catalog_float("3.5", "f") == 3.5
    assert req_str_field("  ok ", "s") == "ok"
    assert pick_json_field({"extra_json": '{"a": 1}'}, "extra", {}, dict) == {"a": 1}

    with pytest.raises(CatalogValidationError):
        parse_catalog_int(True, "x")
    with pytest.raises(CatalogValidationError):
        parse_catalog_float(float("nan"), "f")
    with pytest.raises(CatalogValidationError):
        req_str_field("   ", "s")


def test_slug_leg_id_insert_patch_and_one_row(tmp_path: Path) -> None:
    db = tmp_path / "codec.db"
    init_database(db)
    with transaction(db) as conn:
        pid = next_slug(conn, "providers", "prov", "My Provider")
        assert pid == "prov-my-provider"
        insert_catalog_row(
            conn,
            "providers",
            {
                "id": pid,
                "name": "My Provider",
                "prefix": "MP",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
                "created_at": 100.0,
                "updated_at": 100.0,
            },
            "Provider",
            100.0,
        )
        assert next_leg_id(conn, "MP") == "MP-1"
        apply_catalog_patch(conn, "providers", ["prefix = ?"], ["MP2"], pid, 101.0, "Provider")
        row = one_row(
            conn,
            "SELECT * FROM providers WHERE id = ?",
            (pid,),
            "missing",
            {"extra_json": ("extra", {})},
        )
        assert row["prefix"] == "MP2"
        with pytest.raises(CatalogNotFoundError):
            one_row(conn, "SELECT * FROM providers WHERE id = ?", ("nope",), "missing")
        with pytest.raises(CatalogConflictError):
            insert_catalog_row(
                conn,
                "providers",
                {
                    "id": pid,
                    "name": "Other",
                    "prefix": "O",
                    "base_url": "https://api.example.com",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                    "created_at": 100.0,
                    "updated_at": 100.0,
                },
                "Provider",
            )


def test_m7_r2_opt_http_url_and_validate_entity_id() -> None:
    assert opt_http_url(None, "topup_url") == ""
    assert opt_http_url("  https://example.com/topup  ", "topup_url") == "https://example.com/topup"
    for bad_url in ("javascript:alert(1)", "data:text/html,hi", "ftp://files.example.com", "https://u@evil.com", True):
        with pytest.raises(CatalogValidationError):
            opt_http_url(bad_url, "topup_url")

    assert validate_entity_id(None) == ""
    assert validate_entity_id("prov-a_1") == "prov-a_1"
    for bad_id in ("a/b", "a\\b", "has space", "bad\nid", "x" * 97, 123):
        with pytest.raises(CatalogValidationError):
            validate_entity_id(bad_id, "id")

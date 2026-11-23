"""L1_persistence/schema_ddl public exports."""
from __future__ import annotations

from app.atoms.L1_persistence.repo_row_codec import (
    CatalogConflictError,
    CatalogNotFoundError,
    CatalogRepoError,
    CatalogValidationError,
    apply_catalog_patch,
    bump_catalog_revision,
    insert_catalog_row,
    jdec_field,
    next_leg_id,
    next_slug,
    one_row,
    parse_catalog_bool,
    parse_catalog_float,
    parse_catalog_int,
    pick_json_field,
    req_str_field,
    rows_to_dicts,
)
from app.atoms.L1_persistence.schema_statements import (
    ASSISTANT_CLIENT_ID,
    ASSISTANT_CLIENT_NAME,
    DDL_STATEMENTS,
    EXPECTED_INDEXES,
    EXPECTED_TABLES,
)

from .atom import (
    SchemaInitResult,
    apply_schema,
    init_database,
    migrate_schema,
    seed_defaults,
)

__all__ = [
    "EXPECTED_TABLES",
    "EXPECTED_INDEXES",
    "ASSISTANT_CLIENT_ID",
    "ASSISTANT_CLIENT_NAME",
    "DDL_STATEMENTS",
    "SchemaInitResult",
    "CatalogRepoError",
    "CatalogValidationError",
    "CatalogNotFoundError",
    "CatalogConflictError",
    "parse_catalog_int",
    "parse_catalog_bool",
    "parse_catalog_float",
    "req_str_field",
    "pick_json_field",
    "jdec_field",
    "rows_to_dicts",
    "one_row",
    "bump_catalog_revision",
    "next_slug",
    "next_leg_id",
    "insert_catalog_row",
    "apply_catalog_patch",
    "apply_schema",
    "migrate_schema",
    "seed_defaults",
    "init_database",
]

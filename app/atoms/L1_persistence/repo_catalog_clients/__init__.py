"""L1_persistence/repo_catalog_clients public exports."""
from __future__ import annotations

from app.atoms.L1_persistence.repo_catalog_creds import (
    add_leg_credential,
    clean_expired_cooldowns,
    clone_leg_credential,
    clone_leg_credentials_from_leg,
    delete_leg_credential,
    get_credential_secret_for_runtime,
    reveal_api_key,
    update_credential_status,
    update_leg_credential,
)
from app.atoms.L1_persistence.repo_catalog_legs import (
    DEFAULT_ERROR_SCRIPT,
    DEFAULT_LEG_CAPABILITIES,
    create_leg,
    delete_leg,
    get_leg,
    list_catalog,
    update_leg,
)
from app.atoms.L1_persistence.repo_catalog_providers import (
    create_provider,
    delete_provider,
    get_provider,
    update_provider,
)
from app.atoms.L1_persistence.repo_logs_tags_wallet import (
    list_wallet_snapshots,
    record_wallet_snapshot,
)
from app.atoms.L1_persistence.repo_row_codec import (
    CatalogConflictError,
    CatalogNotFoundError,
    CatalogRepoError,
    CatalogValidationError,
    parse_catalog_bool,
    parse_catalog_int,
)

from .atom import (
    create_client,
    delete_client,
    get_client,
    list_clients,
    rotate_client_token,
    update_client,
)

__all__ = [
    "CatalogRepoError",
    "CatalogValidationError",
    "CatalogNotFoundError",
    "CatalogConflictError",
    "DEFAULT_LEG_CAPABILITIES",
    "DEFAULT_ERROR_SCRIPT",
    "list_catalog",
    "get_provider",
    "create_provider",
    "update_provider",
    "delete_provider",
    "record_wallet_snapshot",
    "parse_catalog_bool",
    "parse_catalog_int",
    "list_wallet_snapshots",
    "get_leg",
    "create_leg",
    "update_leg",
    "delete_leg",
    "add_leg_credential",
    "clone_leg_credential",
    "clone_leg_credentials_from_leg",
    "get_credential_secret_for_runtime",
    "update_credential_status",
    "update_leg_credential",
    "delete_leg_credential",
    "reveal_api_key",
    "clean_expired_cooldowns",
    "list_clients",
    "get_client",
    "create_client",
    "update_client",
    "rotate_client_token",
    "delete_client",
]

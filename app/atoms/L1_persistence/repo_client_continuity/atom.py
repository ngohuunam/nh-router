"""[ATOM] L1_persistence/repo_client_continuity — Client-local continuity overrides with atomic revision checks
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, client_id, override, expected_revision -> Outputs: dict, list
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Mapping
from typing import Any

from app.atoms.L0_foundation.stream_delivery import StreamDelivery
from app.atoms.L1_persistence.repo_row_codec import CatalogConflictError, CatalogNotFoundError, CatalogValidationError, jdec_field
from app.atoms.L1_persistence.snapshot_records import RoutingSnapshot

_COLUMNS = "id, continuity_revision, continuity_override_json"
_POSITIVE = {"client_idle_timeout_s", "first_content_deadline_s", "header_deadline_s", "idle_s", "hard_deadline_s"}
_NONNEGATIVE = {"independent_provider_reserve_s", "transport_margin_s", "heartbeat_s"}


def _valid_field(key: str, value: Any) -> bool:
    if key == "enabled":
        return type(value) is bool
    if key == "max_dispatches":
        return type(value) is int and 1 <= value <= 24
    if value is None:
        return key == "client_idle_timeout_s"
    if type(value) not in (int, float):
        return False
    return (key in _POSITIVE and 0 < value <= 86400) or (key in _NONNEGATIVE and 0 <= value <= 86400)


def _profile(value: Any) -> dict[str, Any]:
    # Never store or return arbitrary JSON. L2 checks cross-field constraints with the actual inherited policy.
    if not isinstance(value, Mapping):
        raise CatalogValidationError("Expected continuity profile")
    profile = dict(value)
    if 'stream' in profile:
        try:
            stream = StreamDelivery.parse(profile.pop('stream'))
        except ValueError as exc:
            raise CatalogValidationError('Invalid stored stream profile') from exc
    else:
        stream = None
    if "enabled" not in profile or any(type(k) is not str or not _valid_field(k, v) for k, v in profile.items()):
        raise CatalogValidationError("Invalid continuity profile field")
    if stream is not None:
        profile['stream'] = stream.as_dict()
    return profile


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate continuity field")
    return obj


def _decode_override(raw: str | None) -> dict[str, Any] | None:
    if raw is None:
        return None
    try:
        value = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, TypeError, RecursionError):
        raise CatalogValidationError("Invalid stored continuity profile") from None
    return _profile(value)


def decode_client_continuity(client_id: str, revision: str, raw: str | None) -> dict[str, Any]:
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{32}", revision):
        raise CatalogValidationError("Invalid stored continuity revision")
    return {"client_id": client_id, "revision": revision, "override": _decode_override(raw)}


def list_client_continuity(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [decode_client_continuity(*row) for row in conn.execute(f"SELECT {_COLUMNS} FROM clients ORDER BY id")]


def _legacy_duration(extra: Any) -> int | None:
    if not isinstance(extra, Mapping) or extra.get('buffered_stream_recovery') is not True:
        return None
    seconds = extra.get('buffered_stream_max_duration_s')
    return seconds if type(seconds) is int and 1 <= seconds <= 3600 else 240


def snapshot_stream_routes(snapshot: RoutingSnapshot) -> list[tuple[str, str | None, int | None]]:
    legs: dict[str, list[str]] = {}
    for leg in snapshot.legs_by_id.values():
        legs.setdefault(leg.provider_id, []).append(leg.id)
    routes = []
    for pid, provider in sorted(snapshot.providers_by_id.items()):
        seconds = _legacy_duration(provider.extra)
        for lid in sorted(legs.get(pid, [])) or [None]:
            routes.append((pid, lid, seconds))
    return routes


def stream_routes(conn: sqlite3.Connection) -> list[tuple[str, str | None, int | None]]:
    """Return catalog scope, including providers that have no legs yet. Never expose other extra fields."""
    sql = 'SELECT p.id, l.id, p.extra_json FROM providers p LEFT JOIN legs l ON l.provider_id=p.id ORDER BY p.id, l.id'
    return [(pid, lid, _legacy_duration(jdec_field(raw, {}))) for pid, lid, raw in conn.execute(sql)]


def get_client_continuity(conn: sqlite3.Connection, client_id: str) -> dict[str, Any]:
    row = conn.execute(f"SELECT {_COLUMNS} FROM clients WHERE id = ?", (client_id,)).fetchone()
    if row is None:
        raise CatalogNotFoundError("Client not found")
    return decode_client_continuity(*row)


def set_client_continuity(
    conn: sqlite3.Connection,
    client_id: str,
    override: Mapping[str, Any] | None,
    *,
    expected_revision: str,
) -> dict[str, Any]:
    if not isinstance(expected_revision, str) or not expected_revision.strip():
        raise CatalogValidationError("Continuity revision required")
    raw = None if override is None else json.dumps(_profile(override), allow_nan=False, separators=(",", ":"))
    row = conn.execute(
        "UPDATE clients SET continuity_override_json = ?, continuity_revision = lower(hex(randomblob(16))) "
        f"WHERE id = ? AND continuity_revision = ? RETURNING {_COLUMNS}",
        (raw, client_id, expected_revision),
    ).fetchone()
    if row is None:
        if not conn.execute("SELECT 1 FROM clients WHERE id = ?", (client_id,)).fetchone():
            raise CatalogNotFoundError("Client not found")
        raise CatalogConflictError("Stale continuity revision")
    return decode_client_continuity(*row)

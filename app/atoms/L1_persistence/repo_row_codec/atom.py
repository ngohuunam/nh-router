"""[ATOM] L1_persistence/repo_row_codec — Catalog row coercion, JSON decode, slug/ID generation, and CRUD helpers
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, Mapping, values -> Outputs: typed scalars, row dicts, IDs
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit


class CatalogRepoError(Exception):
    http_status = 400
    cli_exit_code = 2
    code = "CATALOG_ERROR"


class CatalogValidationError(CatalogRepoError, ValueError):
    http_status = 400
    cli_exit_code = 2
    code = "VALIDATION_ERROR"


class CatalogNotFoundError(CatalogRepoError, LookupError):
    http_status = 404
    cli_exit_code = 3
    code = "NOT_FOUND"


class CatalogConflictError(CatalogRepoError, RuntimeError):
    http_status = 409
    cli_exit_code = 4
    code = "CONFLICT"


_SQLITE_INT_MIN = -(1 << 63)
_SQLITE_INT_MAX = (1 << 63) - 1


def parse_catalog_int(v: Any, k: str) -> int:
    if isinstance(v, (bool, float)) or v is None:
        raise CatalogValidationError(f"{k} must be an integer")
    try:
        n = v if isinstance(v, int) else int(str(v).strip())
    except (TypeError, ValueError) as exc:
        raise CatalogValidationError(f"{k} must be an integer") from exc
    if not (_SQLITE_INT_MIN <= n <= _SQLITE_INT_MAX):
        raise CatalogValidationError(f"{k} integer out of 64-bit SQLite range")
    return n


def parse_catalog_bool(v: Any, k: str) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in {"true", "1", "yes", "on"}:
            return True
        if s in {"false", "0", "no", "off"}:
            return False
    raise CatalogValidationError(f"{k} must be a boolean")


def parse_catalog_float(v: Any, k: str) -> float:
    if isinstance(v, bool) or v is None:
        raise CatalogValidationError(f"{k} must be a number")
    try:
        f = float(v)
    except (TypeError, ValueError) as exc:
        raise CatalogValidationError(f"{k} must be a number") from exc
    if not math.isfinite(f):
        raise CatalogValidationError(f"{k} must be finite")
    return f


def req_str_field(v: Any, k: str) -> str:
    s = "" if (v is None or isinstance(v, bool)) else str(v).strip()
    if not s:
        raise CatalogValidationError(f"{k} is required")
    return s


def opt_http_url(v: Any, k: str) -> str:
    if v is None:
        return ""
    if isinstance(v, bool) or not isinstance(v, str):
        raise CatalogValidationError(f"{k} must be a URL string")
    s = v.strip()
    if not s:
        return ""
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in s):
        raise CatalogValidationError(f"{k} contains invalid control characters")
    try:
        parsed = urlsplit(s)
    except ValueError as exc:
        raise CatalogValidationError(f"{k} is not a valid URL") from exc
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or "@" in parsed.netloc:
        raise CatalogValidationError(f"{k} must be an http/https URL")
    return s


def validate_entity_id(raw_id: Any, field: str = "id") -> str:
    if raw_id is None:
        return ""
    if isinstance(raw_id, bool) or not isinstance(raw_id, str):
        raise CatalogValidationError(f"{field} must be a string")
    s = raw_id.strip()
    if not s:
        return ""
    if len(s) > 96 or "/" in s or "\\" in s or any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7F for c in s):
        raise CatalogValidationError(f"Invalid {field}: {s!r}")
    return s


def _reject_nan_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON constant {token!r} is not allowed")


def pick_json_field(data: Mapping[str, Any], k: str, default: Any, expect: type) -> Any:
    raw = data[k] if k in data else data.get(f"{k}_json", default)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw, parse_constant=_reject_nan_constant) if raw.strip() else default
        except (json.JSONDecodeError, ValueError) as exc:
            raise CatalogValidationError(f"Invalid JSON in {k}") from exc
    if not isinstance(raw, expect):
        raise CatalogValidationError(f"{k} must be {expect.__name__}")
    try:
        json.dumps(raw, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise CatalogValidationError(f"{k} contains non-finite numbers or invalid JSON values") from exc
    return raw


def jdec_field(raw: str, df: Any) -> Any:
    try:
        return json.loads(raw) if raw else df
    except json.JSONDecodeError:
        return df


def rows_to_dicts(
    cur: sqlite3.Cursor,
    jmap: dict[str, tuple[str, Any]] | None = None,
    bools: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    cols = [d[0] for d in cur.description]
    out: list[dict[str, Any]] = []
    for raw in cur.fetchall():
        row: dict[str, Any] = {}
        for k, v in zip(cols, raw):
            if jmap and k in jmap:
                row[jmap[k][0]] = jdec_field(v, jmap[k][1])
            elif k in bools:
                row[k] = bool(v)
            else:
                row[k] = v
        out.append(row)
    return out


def one_row(
    conn: sqlite3.Connection,
    sql: str,
    args: tuple[Any, ...],
    msg: str,
    jmap: dict[str, tuple[str, Any]] | None = None,
    bools: tuple[str, ...] = (),
) -> dict[str, Any]:
    rows = rows_to_dicts(conn.execute(sql, args), jmap, bools)
    if not rows:
        raise CatalogNotFoundError(msg)
    return rows[0]


def bump_catalog_revision(conn: sqlite3.Connection, ts: float) -> None:
    conn.execute(
        "UPDATE routing_state_meta SET catalog_revision = catalog_revision + 1, updated_at = ? WHERE id = 1",
        (ts,),
    )


def next_slug(conn: sqlite3.Connection, tbl: str, pfx: str, name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "item"
    base = f"{pfx}-{slug}"
    cand = base
    i = 2
    while conn.execute(f"SELECT 1 FROM {tbl} WHERE id = ?", (cand,)).fetchone():
        cand = f"{base}-{i}"
        i += 1
    return cand


def next_leg_id(conn: sqlite3.Connection, pfx: str) -> str:
    p = re.sub(r"[^A-Za-z0-9]+", "", pfx.strip()) or "L"
    n = 1
    while conn.execute("SELECT 1 FROM legs WHERE id = ?", (f"{p}-{n}",)).fetchone():
        n += 1
    return f"{p}-{n}"


def insert_catalog_row(
    conn: sqlite3.Connection,
    tbl: str,
    row: Mapping[str, Any],
    label: str,
    ts: float | None = None,
) -> None:
    cols_sql = ", ".join(row)
    placeholders = ",".join("?" * len(row))
    try:
        conn.execute(f"INSERT INTO {tbl} ({cols_sql}) VALUES ({placeholders})", tuple(row.values()))
    except sqlite3.IntegrityError as exc:
        raise CatalogConflictError(f"{label} conflict: {exc}") from exc
    if ts is not None:
        bump_catalog_revision(conn, ts)


def apply_catalog_patch(
    conn: sqlite3.Connection,
    tbl: str,
    sets: list[str],
    args: list[Any],
    rid: str,
    ts: float,
    label: str,
) -> None:
    if not sets:
        return
    set_sql = ", ".join([*sets, "updated_at = ?"])
    try:
        conn.execute(f"UPDATE {tbl} SET {set_sql} WHERE id = ?", [*args, ts, rid])
    except sqlite3.IntegrityError as exc:
        raise CatalogConflictError(f"{label} conflict: {exc}") from exc
    bump_catalog_revision(conn, ts)

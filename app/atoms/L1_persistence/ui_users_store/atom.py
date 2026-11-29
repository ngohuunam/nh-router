"""[ATOM] L1_persistence/ui_users_store — Atomic JSON file store for UI users and client_id ownership
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: Path, user/client mutations -> Outputs: UI users config dicts
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import unicodedata
from pathlib import Path
from typing import Any

RESERVED_USER_ID = "all"
_RE_USER_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_RE_SLUG_SEP = re.compile(r"[^a-z0-9]+")
_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.Lock] = {}


class UiUserValidationError(ValueError):
    """Raised when UI user name/id or client_id ownership input is invalid."""

    http_status = 400
    code = "UI_USER_VALIDATION_ERROR"


class UiUserNotFoundError(KeyError):
    """Raised when a requested UI user_id does not exist."""

    http_status = 404
    code = "UI_USER_NOT_FOUND"


def _lock_for(path: Path) -> threading.Lock:
    key = str(path.resolve())
    with _LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _PATH_LOCKS[key] = lock
        return lock


def _clean_name(raw: Any) -> str:
    name = str(raw if raw is not None else "").strip()
    if not name or len(name) > 64 or any(ord(c) < 0x20 or ord(c) == 0x7F for c in name):
        raise UiUserValidationError("User name must be 1..64 printable characters")
    return name


def _clean_user_id(raw: Any) -> str:
    uid = str(raw if raw is not None else "").strip().lower()
    if uid == RESERVED_USER_ID:
        raise UiUserValidationError(f"User ID {RESERVED_USER_ID!r} is reserved")
    if not _RE_USER_ID.fullmatch(uid):
        raise UiUserValidationError("User ID must match ^[a-z0-9][a-z0-9_-]{0,47}$")
    return uid


def slugify_user_id(name: str) -> str:
    """Convert a display name (including Vietnamese) to a safe lowercase slug ID."""
    clean = _clean_name(name)
    trans = clean.replace("đ", "d").replace("Đ", "d")
    ascii_txt = unicodedata.normalize("NFKD", trans).encode("ascii", "ignore").decode("ascii").lower()
    slug = _RE_SLUG_SEP.sub("-", ascii_txt).strip("-_")[:40]
    if not slug or slug == RESERVED_USER_ID or not slug[0].isalnum():
        digest = hashlib.sha1(clean.encode("utf-8")).hexdigest()[:8]
        slug = f"u-{digest}"
    return slug


def _normalize_store(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"version": 1, "users": [], "client_owners": {}}
    users: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for item in raw.get("users") or []:
        if not isinstance(item, dict):
            continue
        uid = str(item.get("id") or "").strip().lower()
        name = str(item.get("name") or "").strip()
        if not uid or uid == RESERVED_USER_ID or not _RE_USER_ID.fullmatch(uid) or not name or uid in seen_ids:
            continue
        seen_ids.add(uid)
        users.append({"id": uid, "name": name[:64]})
    owners: dict[str, str] = {}
    raw_owners = raw.get("client_owners")
    if isinstance(raw_owners, dict):
        for k, v in raw_owners.items():
            cid = str(k or "").strip()
            uid = str(v or "").strip().lower()
            if cid and uid in seen_ids:
                owners[cid] = uid
    return {"version": 1, "users": users, "client_owners": owners}


def _read_unlocked(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"version": 1, "users": [], "client_owners": {}}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {"version": 1, "users": [], "client_owners": {}}
    return _normalize_store(parsed)


def _write_atomic_unlocked(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_ui_users(path: Path) -> dict[str, Any]:
    """Read normalized UI users and client ownership map."""
    with _lock_for(path):
        return _read_unlocked(path)


def create_ui_user(path: Path, name: str, user_id: str | None = None) -> tuple[dict[str, str], dict[str, Any]]:
    """Create a UI user entry in ui_users.json and return (user, updated_store)."""
    clean_name = _clean_name(name)
    with _lock_for(path):
        store = _read_unlocked(path)
        users: list[dict[str, str]] = store["users"]
        if any(u["name"].casefold() == clean_name.casefold() for u in users):
            raise UiUserValidationError(f"User name already exists: {clean_name!r}")
        existing_ids = {u["id"] for u in users}
        if user_id is not None and str(user_id).strip():
            uid = _clean_user_id(user_id)
            if uid in existing_ids:
                raise UiUserValidationError(f"User ID already exists: {uid!r}")
        else:
            base = slugify_user_id(clean_name)
            uid = base
            idx = 2
            while uid in existing_ids:
                suffix = f"-{idx}"
                uid = f"{base[:48 - len(suffix)]}{suffix}"
                idx += 1
        user = {"id": uid, "name": clean_name}
        users.append(user)
        _write_atomic_unlocked(path, store)
        return dict(user), store


def rename_ui_user(path: Path, user_id: str, name: str) -> tuple[dict[str, str], dict[str, Any]]:
    """Rename an existing UI user."""
    uid = _clean_user_id(user_id)
    clean_name = _clean_name(name)
    with _lock_for(path):
        store = _read_unlocked(path)
        users: list[dict[str, str]] = store["users"]
        target = next((u for u in users if u["id"] == uid), None)
        if target is None:
            raise UiUserNotFoundError(f"User not found: {uid}")
        if any(u["id"] != uid and u["name"].casefold() == clean_name.casefold() for u in users):
            raise UiUserValidationError(f"User name already exists: {clean_name!r}")
        target["name"] = clean_name
        _write_atomic_unlocked(path, store)
        return dict(target), store


def delete_ui_user(path: Path, user_id: str) -> dict[str, Any]:
    """Delete a UI user and unassign all clients owned by that user."""
    uid = _clean_user_id(user_id)
    with _lock_for(path):
        store = _read_unlocked(path)
        users: list[dict[str, str]] = store["users"]
        if not any(u["id"] == uid for u in users):
            raise UiUserNotFoundError(f"User not found: {uid}")
        store["users"] = [u for u in users if u["id"] != uid]
        store["client_owners"] = {cid: owner for cid, owner in store["client_owners"].items() if owner != uid}
        _write_atomic_unlocked(path, store)
        return store


def set_client_owner(path: Path, client_id: str, user_id: str | None) -> dict[str, Any]:
    """Assign or unassign (when user_id is empty/None/'all') a client_id to a UI user."""
    cid = str(client_id or "").strip()
    if not cid or len(cid) > 128 or any(ord(c) < 0x20 or ord(c) == 0x7F for c in cid):
        raise UiUserValidationError("Invalid client_id")
    raw_uid = str(user_id or "").strip().lower()
    with _lock_for(path):
        store = _read_unlocked(path)
        if not raw_uid or raw_uid == RESERVED_USER_ID:
            store["client_owners"].pop(cid, None)
        else:
            uid = _clean_user_id(raw_uid)
            if not any(u["id"] == uid for u in store["users"]):
                raise UiUserNotFoundError(f"User not found: {uid}")
            store["client_owners"][cid] = uid
        _write_atomic_unlocked(path, store)
        return store


def prune_client_owner(path: Path, client_id: str) -> bool:
    """Remove stale client_id ownership entry if present; returns True if removed."""
    cid = str(client_id or "").strip()
    if not cid or not path.is_file():
        return False
    with _lock_for(path):
        store = _read_unlocked(path)
        if cid not in store["client_owners"]:
            return False
        store["client_owners"].pop(cid, None)
        _write_atomic_unlocked(path, store)
        return True

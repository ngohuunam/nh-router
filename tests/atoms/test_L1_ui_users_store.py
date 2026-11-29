"""Tests for L1_persistence/ui_users_store."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.atoms.L1_persistence.ui_users_store import (
    UiUserNotFoundError,
    UiUserValidationError,
    create_ui_user,
    delete_ui_user,
    load_ui_users,
    prune_client_owner,
    rename_ui_user,
    set_client_owner,
    slugify_user_id,
)


def test_load_missing_and_corrupt_returns_empty_store(tmp_path: Path) -> None:
    p = tmp_path / "ui_users.json"
    assert load_ui_users(p) == {"version": 1, "users": [], "client_owners": {}}

    p.write_text("{corrupt json", encoding="utf-8")
    assert load_ui_users(p) == {"version": 1, "users": [], "client_owners": {}}

    p.write_text('{"users": [{"id": "all", "name": "Bad"}, {"id": "huy", "name": "Huy"}], "client_owners": {"c1": "huy", "c2": "ghost"}}', encoding="utf-8")
    assert load_ui_users(p) == {"version": 1, "users": [{"id": "huy", "name": "Huy"}], "client_owners": {"c1": "huy"}}


def test_create_user_vietnamese_slug_and_disambiguation(tmp_path: Path) -> None:
    p = tmp_path / "ui_users.json"
    assert slugify_user_id("Nguyễn Văn Đức") == "nguyen-van-duc"
    assert slugify_user_id("All") != "all"

    u1, st1 = create_ui_user(p, "Đức Anh")
    assert u1 == {"id": "duc-anh", "name": "Đức Anh"}
    assert len(st1["users"]) == 1

    # Same slug via punctuation difference auto-disambiguates
    u2, _ = create_ui_user(p, "Duc Anh!")
    assert u2 == {"id": "duc-anh-2", "name": "Duc Anh!"}

    # Non-ASCII fallback slug works too
    u3, _ = create_ui_user(p, "日本語")
    assert u3["id"].startswith("u-")


def test_create_validation_duplicates_and_reserved_all(tmp_path: Path) -> None:
    p = tmp_path / "ui_users.json"
    create_ui_user(p, "Huy", user_id="huy")

    with pytest.raises(UiUserValidationError):
        create_ui_user(p, "huy")  # case-insensitive duplicate name
    with pytest.raises(UiUserValidationError):
        create_ui_user(p, "Other", user_id="huy")  # duplicate explicit id
    with pytest.raises(UiUserValidationError):
        create_ui_user(p, "Everyone", user_id="all")  # reserved id
    with pytest.raises(UiUserValidationError):
        create_ui_user(p, "   ")
    with pytest.raises(UiUserValidationError):
        create_ui_user(p, "Bad ID", user_id="invalid id!")


def test_rename_and_delete_user_cascades_client_owners(tmp_path: Path) -> None:
    p = tmp_path / "ui_users.json"
    create_ui_user(p, "Alice", user_id="alice")
    create_ui_user(p, "Bob", user_id="bob")
    set_client_owner(p, "cli-1", "alice")
    set_client_owner(p, "cli-2", "bob")

    renamed, st = rename_ui_user(p, "alice", "Alice Nguyen")
    assert renamed == {"id": "alice", "name": "Alice Nguyen"}
    assert st["client_owners"]["cli-1"] == "alice"

    with pytest.raises(UiUserValidationError):
        rename_ui_user(p, "alice", "bob")
    with pytest.raises(UiUserNotFoundError):
        rename_ui_user(p, "missing", "Ghost")

    after_del = delete_ui_user(p, "alice")
    assert [u["id"] for u in after_del["users"]] == ["bob"]
    assert after_del["client_owners"] == {"cli-2": "bob"}

    with pytest.raises(UiUserNotFoundError):
        delete_ui_user(p, "alice")


def test_set_and_prune_client_owner(tmp_path: Path) -> None:
    p = tmp_path / "ui_users.json"
    create_ui_user(p, "Huy", user_id="huy")

    st = set_client_owner(p, "cli-a", "huy")
    assert st["client_owners"] == {"cli-a": "huy"}

    # Assigning to unknown user fails 404
    with pytest.raises(UiUserNotFoundError):
        set_client_owner(p, "cli-a", "unknown")
    with pytest.raises(UiUserValidationError):
        set_client_owner(p, "", "huy")

    # Setting to empty or 'all' unassigns
    assert set_client_owner(p, "cli-a", "all")["client_owners"] == {}
    set_client_owner(p, "cli-b", "huy")
    assert set_client_owner(p, "cli-b", None)["client_owners"] == {}

    set_client_owner(p, "cli-c", "huy")
    assert prune_client_owner(p, "cli-c") is True
    assert prune_client_owner(p, "cli-c") is False
    assert load_ui_users(p)["client_owners"] == {}


def test_concurrent_creates_remain_valid_json(tmp_path: Path) -> None:
    p = tmp_path / "ui_users.json"

    def _add(i: int) -> None:
        create_ui_user(p, f"User {i}")

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(_add, range(12)))

    st = load_ui_users(p)
    assert len(st["users"]) == 12
    assert len({u["id"] for u in st["users"]}) == 12

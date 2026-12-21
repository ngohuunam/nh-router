"""SQLite continuity overrides are private to one client incarnation."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from app.atoms.L1_persistence.repo_catalog_clients import (
    create_client, delete_client, get_client, list_clients, rotate_client_token, update_client,
)
from app.atoms.L1_persistence.repo_client_continuity import (
    get_client_continuity, list_client_continuity, set_client_continuity,
)
from app.atoms.L1_persistence.repo_routing_snapshot import _apply_client_mutations, get_routing_state_meta
from app.atoms.L1_persistence.repo_row_codec import CatalogConflictError, CatalogNotFoundError, CatalogValidationError
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore, rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction

CLIENT = {"id": "cli-a", "name": "Alpha", "text_tool_template": "tpl-a"}
CID = CLIENT["id"]
PROFILE = {"enabled": True, "max_dispatches": 100, "client_idle_timeout_s": None, "heartbeat_s": 6.5}


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "offline-continuity-test-key")
    path = tmp_path / "clients.db"
    init_database(path)
    with transaction(path) as tx:
        tx.execute("INSERT INTO templates(id, name, created_at, updated_at) VALUES ('tpl-a','A',1,1)")
        create_client(tx, CLIENT, now=1)
    return path


def test_snapshot_stream_routes_are_frozen_and_match_db(db):
    from app.atoms.L1_persistence.repo_catalog_providers import create_provider, update_provider
    from app.atoms.L1_persistence.repo_catalog_legs import create_leg
    from app.atoms.L1_persistence.repo_client_continuity import snapshot_stream_routes, stream_routes
    with transaction(db) as tx:
        for pid in ('z', 'a'):
            create_provider(tx, dict(id=pid, name=pid, prefix=pid, protocol='openai', auth_mode='api_key', billing_mode='topup',
                                     base_url='https://93.184.216.34', extra={'buffered_stream_recovery': pid == 'a'}))
        for lid in ('b', 'a'):
            create_leg(tx, dict(id=lid, name=lid, model_id=lid, provider_id='a'))
    snap = SnapshotStore().refresh_snapshot_from_db(db, force=True)
    with transaction(db) as tx:
        assert snapshot_stream_routes(snap) == stream_routes(tx) == [('a', 'a', 240), ('a', 'b', 240), ('z', None, None)]
        update_provider(tx, 'a', {'extra': {'buffered_stream_max_duration_s': 90}})
        assert stream_routes(tx)[0][-1] == 90 and snapshot_stream_routes(snap)[0][-1] == 240


def test_legacy_migration_backfills_and_seeds_every_insert(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "offline-continuity-test-key")
    path = tmp_path / "old.db"
    insert = (
        "INSERT INTO clients(id, name, token_hash, token_ciphertext, token_masked, created_at, updated_at) "
        "VALUES (?, ?, ?, 'cipher', 'masked', 1, 1)"
    )
    with transaction(path) as tx:
        tx.execute(
            "CREATE TABLE clients(id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, token_hash TEXT UNIQUE NOT NULL, "
            "token_ciphertext TEXT NOT NULL, token_masked TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, "
            "is_internal INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL)"
        )
        tx.executemany(insert, [("a", "a", "h1"), ("b", "b", "h2")])
    result = init_database(path)
    assert {"clients.continuity_revision", "clients.continuity_override_json"} <= set(result.applied_migrations)
    with transaction(path) as tx:
        tx.execute(insert, ("c", "c", "h3"))
        tx.row_factory = None
        rows = list_client_continuity(tx)
        assert {r["client_id"] for r in rows} == {"a", "b", "c", ASSISTANT_CLIENT_ID}
        assert all(r["override"] is None and isinstance(r["revision"], str) and r["revision"] for r in rows)
        assert len({r["revision"] for r in rows}) == 4
    assert init_database(path).applied_migrations == ()
    with read_connection(path) as rx:
        assert list_client_continuity(rx) == rows


def test_read_write_snapshot_restart_and_reset(db: Path) -> None:
    store = SnapshotStore()
    original = store.refresh_snapshot_from_db(db).clients_by_id[CID]
    assert original.continuity_override is None
    with transaction(db) as tx:
        meta = get_routing_state_meta(tx)
        raw = get_client(tx, CID)
        state = get_client_continuity(tx, CID)
        assert state == {"client_id": CID, "revision": original.continuity_revision, "override": None}
        assert original.continuity_revision
        assert all(not k.startswith("continuity_") for row in list_clients(tx) for k in row)
        written = set_client_continuity(tx, CID, PROFILE, expected_revision=state["revision"])
        assert written == {"client_id": CID, "revision": written["revision"], "override": PROFILE}
        assert state["revision"] != written["revision"]
        assert get_client(tx, CID) == raw
        assert all(set(row) == set(state) for row in list_client_continuity(tx))
        assert get_client_continuity(tx, ASSISTANT_CLIENT_ID)["override"] is None
    init_database(db)
    live = store.refresh_snapshot_from_db(db, force=True).clients_by_id[CID]
    assert live.continuity_override == PROFILE and live.continuity_revision == written["revision"]
    with pytest.raises(TypeError):
        live.continuity_override["enabled"] = False
    with transaction(db) as tx:
        assert get_client_continuity(tx, CID) == written
        reset = set_client_continuity(tx, CID, None, expected_revision=written["revision"])
        assert reset["revision"] not in {written["revision"], state["revision"]}
        assert reset["override"] is None
        assert get_routing_state_meta(tx) == meta
        assert get_client(tx, CID) == raw
    assert SnapshotStore().refresh_snapshot_from_db(db).clients_by_id[CID].continuity_override is None
    assert live.continuity_override == PROFILE and original.continuity_override is None


@pytest.mark.parametrize("draft", [True, False])
def test_recreate_same_client_rejects_previous_revision(db: Path, draft: bool) -> None:
    with transaction(db) as tx:
        initial = get_client_continuity(tx, CID)["revision"]
        saved = set_client_continuity(tx, CID, {"enabled": False}, expected_revision=initial)
        rotate_client_token(tx, CID)
        update_client(tx, CID, {"enabled": False, "name": "Renamed"})
        assert get_client_continuity(tx, CID) == saved
        if draft:
            _apply_client_mutations(tx, {"deleted_client_ids": [CID]}, 1)
        else:
            delete_client(tx, CID)
        with pytest.raises(CatalogNotFoundError):
            get_client_continuity(tx, CID)
        with pytest.raises(CatalogNotFoundError):
            set_client_continuity(tx, CID, None, expected_revision=saved["revision"])
        create_client(tx, CLIENT, now=1)
        fresh = get_client_continuity(tx, CID)
        assert fresh["override"] is None
        for rev in (initial, saved["revision"]):
            with pytest.raises(CatalogConflictError):
                set_client_continuity(tx, CID, PROFILE, expected_revision=rev)
        assert get_client_continuity(tx, CID) == fresh


def test_two_writers_one_revision_only_one_wins(db: Path) -> None:
    ready = Barrier(2)

    def write(enabled: bool):
        with read_connection(db) as rx:
            rev = get_client_continuity(rx, CID)["revision"]
        ready.wait(timeout=10)
        try:
            with transaction(db) as tx:
                return set_client_continuity(tx, CID, {"enabled": enabled}, expected_revision=rev)
        except CatalogConflictError:
            return None

    with ThreadPoolExecutor(2) as pool:
        wins = [row for row in pool.map(write, (True, False)) if row is not None]
    with read_connection(db) as rx:
        assert wins == [get_client_continuity(rx, CID)]


def test_rollback_restores_inherit_revision(db: Path) -> None:
    with pytest.raises(RuntimeError, match="abort"):
        with transaction(db) as tx:
            old = get_client_continuity(tx, CID)
            set_client_continuity(tx, CID, PROFILE, expected_revision=old["revision"])
            raise RuntimeError("abort")
    with read_connection(db) as rx:
        assert get_client_continuity(rx, CID) == old


@pytest.mark.parametrize("bad", [
    {}, {"idle_s": 5}, {"enabled": True, "secret": "NEVER-ECHO"}, {"enabled": True, "providers": {}},
    {"enabled": True, "idle_s": "NEVER-ECHO"}, {"enabled": 1}, {"enabled": True, "max_dispatches": True},
    {"enabled": True, "idle_s": True}, {"enabled": True, "heartbeat_s": float("nan")}, {"enabled": True, "idle_s": float("inf")},
    {"enabled": {"token": "NEVER-ECHO"}}, ["NEVER-ECHO"],
])
def test_reject_unsafe_fields_even_without_domain_layer(db: Path, bad: object) -> None:
    with transaction(db) as tx:
        old = get_client_continuity(tx, CID)
        with pytest.raises(CatalogValidationError) as error:
            set_client_continuity(tx, CID, bad, expected_revision=old["revision"])
        assert "NEVER-ECHO" not in str(error.value)
        assert get_client_continuity(tx, CID) == old


@pytest.mark.parametrize("invalid", ['{"secret":"NEVER-ECHO"}', '{"enabled":true,"enabled":false}', '{', '{}'])
def test_corrupt_profile_is_never_echoed_or_applied(db: Path, invalid: str) -> None:
    with transaction(db) as tx:
        tx.execute("UPDATE clients SET continuity_override_json = ? WHERE id = ?", (invalid, CID))
        for read in (list_client_continuity, rebuild_snapshot_from_db):
            with pytest.raises(CatalogValidationError) as error:
                read(tx)
            assert "NEVER-ECHO" not in str(error.value)


def test_corrupt_revision_not_exposed_in_snapshot(db: Path) -> None:
    with transaction(db) as tx:
        tx.execute("UPDATE clients SET continuity_revision = 'NEVER-ECHO' WHERE id = ?", (CID,))
        with pytest.raises(CatalogValidationError) as error:
            rebuild_snapshot_from_db(tx)
        assert "NEVER-ECHO" not in str(error.value)


def test_stream_roundtrip_and_deep_freeze(db):
    profile = {**PROFILE, 'stream': {'mode': 'buffered', 'provider_ids': ['a', 'b']}}
    with transaction(db) as tx:
        rev = get_client_continuity(tx, CID)['revision']
        saved = set_client_continuity(tx, CID, profile, expected_revision=rev)
        assert saved['override'] == profile and get_client_continuity(tx, CID) == saved
        stream = rebuild_snapshot_from_db(tx).clients_by_id[CID].continuity_override['stream']
        assert stream['provider_ids'] == ('a', 'b')
        with pytest.raises(TypeError):
            stream['mode'] = 'direct'


@pytest.mark.parametrize('bad', [None, {'mode': 'bad'}, {'secret': 'NEVER-ECHO'}, {'provider_ids': ['a']},
                                 {'mode': 'buffered', 'provider_ids': []}, {'mode': 'buffered', 'provider_ids': ['a', 'a']}])
def test_reject_invalid_stream_from_db_and_writer(db, bad):
    import json
    profile = {**PROFILE, 'stream': bad}
    with transaction(db) as tx:
        old = get_client_continuity(tx, CID)
        with pytest.raises(CatalogValidationError) as err:
            set_client_continuity(tx, CID, profile, expected_revision=old['revision'])
        assert 'NEVER-ECHO' not in str(err.value) and old == get_client_continuity(tx, CID)
        tx.execute('UPDATE clients SET continuity_override_json=? WHERE id=?', (json.dumps(profile), CID))
        with pytest.raises(CatalogValidationError):
            rebuild_snapshot_from_db(tx)

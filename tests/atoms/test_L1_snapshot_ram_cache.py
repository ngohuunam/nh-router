"""Tests for L1_persistence/snapshot_ram_cache (Atom #6)."""
from __future__ import annotations

import json
import random
import sqlite3
import threading
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import MappingProxyType

import protocol_bridge
import pytest

from app.atoms.L0_foundation.crypto_aead import encrypt_secret, hash_token, mask_secret
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogConflictError, create_client, delete_client, rotate_client_token, update_client,
)
from app.atoms.L1_persistence.repo_routing_snapshot import (
    build_initial_draft_state, get_live_routing_state, get_route_policy_client_identities, replace_route_policies,
)
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, apply_schema, init_database
from app.atoms.L1_persistence.snapshot_ram_cache import (
    RoutingSnapshot,
    SnapshotClient,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
    SnapshotStore,
    SnapshotTemplate,
    get_current_snapshot,
    get_default_store,
    publish_snapshot,
    rebuild_snapshot_from_db,
    refresh_snapshot_from_db,
    reset_snapshot_store,
    snapshot_publish_lock,
)
from app.atoms.L1_persistence.sqlite_tx import open_connection, transaction


def _seed_sample_catalog(conn: sqlite3.Connection) -> tuple[str, str]:
    prov_caps = json.dumps({"origin_protocol": "anthropic", "supports_auto_caching": True})
    leg_caps = json.dumps({
        "TEXT": {"supported": True, "mode": "allow"},
        "TOOL": {"supported": True, "mode": "allow"},
    })
    leg_proto_caps = json.dumps({"default_cache_ttl": "1h", "max_cache_breakpoints": 4})
    time_windows = json.dumps([
        {"id": "peak", "label": "Peak", "start_hour": 8, "end_hour": 17, "tz_offset": 7, "modifier": 2.0, "mode": "allow"}
    ])
    err_script = json.dumps({"5xx": [{"on": "5xx", "action": "retry", "max": 1}], "429": []})
    pricing = json.dumps({"currency": "USD", "input_per_1m": 3.0, "cached_per_1m": 0.3, "output_per_1m": 15.0})

    conn.execute(
        """
        INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, status,
            balance_api_path, poll_interval_sec, last_balance_vnd, quota_unit, quota_limit, reset_day,
            quota_exhausted_until, protocol_capabilities_json, extra_json, created_at, updated_at)
        VALUES ('prov-a', 'Provider A', 'A', 'https://api.example.com', 'anthropic', 'api_key', 'topup', 'active',
            '/v1/balance', 120, 500000.0, 'tokens', 100000.0, 5, 0.0, ?, '{"region":"us"}', 10.0, 10.0)
        """,
        (prov_caps,),
    )
    conn.execute(
        """
        INSERT INTO legs (id, provider_id, name, model_id, enabled, entity_revision, key_generation,
            catalog_capabilities_json, capabilities_json, protocol_capabilities_json,
            max_context, allow_context_up_to, max_output, allow_output_up_to,
            time_windows_json, error_script_preset, error_script_json, pricing_json, created_at, updated_at)
        VALUES ('A-1', 'prov-a', 'Claude Main', 'claude-sonnet-4-5', 1, 2, 3,
            ?, ?, ?, 200000, 180000, 8192, 4096, ?, 'custom', ?, ?, 10.0, 10.0)
        """,
        (leg_caps, leg_caps, leg_proto_caps, time_windows, err_script, pricing),
    )
    conn.execute(
        """
        INSERT INTO legs (id, provider_id, name, model_id, enabled, entity_revision, key_generation,
            catalog_capabilities_json, capabilities_json, protocol_capabilities_json,
            error_script_preset, error_script_json, pricing_json, created_at, updated_at)
        VALUES ('A-2', 'prov-a', 'Claude Backup', 'claude-haiku-4-5', 0, 1, 1,
            '{}', '{}', '{}', 'standard', '{}', '{}', 10.0, 10.0)
        """
    )
    sec1 = encrypt_secret("sk-ant-secret-1111")
    sec2 = encrypt_secret("sk-ant-secret-2222")
    conn.execute(
        """
        INSERT INTO leg_credentials (id, leg_id, cred_type, label, secret_ciphertext, masked_value,
            key_fingerprint, key_generation, status, cooldown_until, sort_order, created_at)
        VALUES ('cred-2', 'A-1', 'api_key', 'Secondary', ?, 'sk-••••••••2222', 'fp2', 3, 'cooldown', 9999.0, 2, 10.0)
        """,
        (sec2,),
    )
    conn.execute(
        """
        INSERT INTO leg_credentials (id, leg_id, cred_type, label, secret_ciphertext, masked_value,
            key_fingerprint, key_generation, status, cooldown_until, sort_order, created_at)
        VALUES ('cred-1', 'A-1', 'api_key', 'Primary', ?, 'sk-••••••••1111', 'fp1', 3, 'active', 0.0, 1, 10.0)
        """,
        (sec1,),
    )
    conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-2', 'Fallback', 2, 10.0, 10.0)")
    conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-1', 'Primary Chain', 1, 10.0, 10.0)")
    conn.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-1', 'A-2', 2)")
    conn.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-1', 'A-1', 1)")

    raw_tok = "sk-client-claude-code-9999"
    tok_hash = hash_token(raw_tok)
    tok_enc = encrypt_secret(raw_tok)
    tok_mask = mask_secret(raw_tok)
    conn.execute(
        """
        INSERT INTO clients (id, name, token_hash, token_ciphertext, token_masked, enabled, is_internal, created_at, updated_at)
        VALUES ('cli-cc', 'Claude Code', ?, ?, ?, 1, 0, 10.0, 10.0)
        """,
        (tok_hash, tok_enc, tok_mask),
    )
    conn.execute(
        "INSERT INTO client_assignments (client_id, request_type, template_id) VALUES ('cli-cc', 'TEXT_TOOL', 'tpl-1')"
    )
    conn.execute(
        "INSERT INTO client_assignments (client_id, request_type, template_id) VALUES ('cli-cc', 'VISION', NULL)"
    )
    conn.execute("UPDATE routing_state_meta SET current_version = 4, catalog_revision = 7 WHERE id = 1")
    return raw_tok, tok_hash


def test_rebuild_empty_uninitialized_db_and_missing_meta() -> None:
    empty_conn = sqlite3.connect(":memory:")
    try:
        snap = rebuild_snapshot_from_db(empty_conn)
        assert isinstance(snap, RoutingSnapshot)
        assert snap.version == 0
        assert snap.catalog_rev == 0
        assert snap.templates == ()
        assert len(snap.providers_by_id) == 0

        apply_schema(empty_conn)
        snap2 = rebuild_snapshot_from_db(empty_conn)
        assert snap2.version == 0
        assert snap2.catalog_rev == 0
    finally:
        empty_conn.close()


def test_route_policies_migrate_legacy_meta_and_clients(tmp_path: Path) -> None:
    db = tmp_path / "legacy-route-policies.db"
    with transaction(db) as conn:
        conn.execute(
            "CREATE TABLE routing_state_meta (id INTEGER PRIMARY KEY, current_version INTEGER NOT NULL, "
            "catalog_revision INTEGER NOT NULL, updated_at REAL NOT NULL, updated_by TEXT NOT NULL, summary TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO routing_state_meta VALUES (1, 4, 7, 10.0, 'test', 'legacy')")
        conn.execute(
            "CREATE TABLE clients (id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, token_hash TEXT UNIQUE NOT NULL, "
            "token_ciphertext TEXT NOT NULL, token_masked TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, "
            "is_internal INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL, "
            "continuity_override_json TEXT, continuity_revision TEXT NOT NULL DEFAULT '')"
        )
        conn.execute(
            "INSERT INTO clients VALUES ('cli-legacy', 'Legacy', 'hash', 'ciphertext', 'masked', 1, 0, 10.0, 10.0, NULL, 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa')"
        )
        apply_schema(conn)
        assert get_live_routing_state(conn).client_route_policies == {}
        assert rebuild_snapshot_from_db(conn).route_policies == {}

    assert {"routing_state_meta.route_policies_json", "clients.route_policy_identity"} <= set(init_database(db).applied_migrations)
    with transaction(db) as conn:
        row = conn.execute(
            "SELECT current_version, catalog_revision, updated_at, updated_by, summary, route_policies_json "
            "FROM routing_state_meta WHERE id = 1"
        ).fetchone()
        assert tuple(row) == (4, 7, 10.0, "test", "legacy", "{}")
        assert rebuild_snapshot_from_db(conn).route_policies == {}
        identities = get_route_policy_client_identities(conn)
        assert set(identities) == {"cli-legacy", ASSISTANT_CLIENT_ID}
        assert len(set(identities.values())) == 2
        for identity in identities.values():
            assert len(bytes.fromhex(identity)) == 16
        with pytest.raises(sqlite3.IntegrityError, match="route_policy_identity is immutable"):
            conn.execute("UPDATE clients SET route_policy_identity = 'changed' WHERE id = 'cli-legacy'")
    assert init_database(db).applied_migrations == ()
    with transaction(db) as conn:
        assert get_route_policy_client_identities(conn) == identities


def test_route_policies_roundtrip_and_deep_immutability(tmp_path: Path) -> None:
    db = tmp_path / "route-policies.db"
    init_database(db)
    with transaction(db) as conn:
        conn.execute("INSERT INTO templates (id, name, created_at, updated_at) VALUES ('tpl-1', 'Main', 1, 1)")
        rule = {
            "template_id": "tpl-1", "model_aliases": ["m1"], "priority": 10, "enabled": True,
            "time_windows": [{"start_hour": 8, "end_hour": 17, "tz_offset": 7, "mode": "allow"}],
        }
        policies = {ASSISTANT_CLIENT_ID: {"TEXT_TOOL": [rule]}}
        assert replace_route_policies(conn, policies, {ASSISTANT_CLIENT_ID}) == policies
        live = get_live_routing_state(conn)
        state = live.to_draft_state()
        _, initial_draft = build_initial_draft_state(conn)
        assert initial_draft["client_route_policy_identities"] == get_route_policy_client_identities(conn)
        assert "client_route_policy_identities" not in state
        assert "client_route_policy_identities" not in live.to_api_dict()
        assert live.client_route_policies == state["client_route_policies"] == policies
        state["client_route_policies"][ASSISTANT_CLIENT_ID]["TEXT_TOOL"][0]["model_aliases"].append("m2")
        assert live.client_route_policies == policies
        snap = rebuild_snapshot_from_db(conn)

    slots = snap.route_policies[ASSISTANT_CLIENT_ID]
    slot = slots["TEXT_TOOL"]
    assert isinstance(snap.route_policies, MappingProxyType)
    assert isinstance(slots, MappingProxyType)
    assert isinstance(slot, tuple)
    assert slot[0]["model_aliases"] == ("m1",)
    assert isinstance(slot[0]["time_windows"], tuple)
    with pytest.raises(TypeError):
        slot[0]["enabled"] = False  # type: ignore[index]
    with pytest.raises(TypeError):
        slot[0]["time_windows"][0]["start_hour"] = 7


def test_delete_client_purges_route_policies_before_id_reuse(tmp_path: Path) -> None:
    db = tmp_path / "client-route-purge.db"
    init_database(db)
    with transaction(db) as conn:
        conn.execute("INSERT INTO templates (id, name, created_at, updated_at) VALUES ('tpl-1', 'Main', 1, 1)")
        client = {"id": "cli-test", "name": "Test", "text_tool_template": "tpl-1"}
        assert "route_policy_identity" not in create_client(conn, client, now=10.0)
        identity = get_route_policy_client_identities(conn)["cli-test"]
        assert len(bytes.fromhex(identity)) == 16
        assert "route_policy_identity" not in rotate_client_token(conn, "cli-test")
        assert get_route_policy_client_identities(conn)["cli-test"] == identity
        slot = {"TEXT_TOOL": [{
            "template_id": "tpl-1", "model_aliases": [], "time_windows": [], "priority": 10, "enabled": True,
        }]}
        replace_route_policies(conn, {"cli-test": slot, ASSISTANT_CLIENT_ID: slot})
        with pytest.raises(CatalogConflictError):
            delete_client(conn, "cli-test")
        assert get_live_routing_state(conn).client_route_policies == {"cli-test": slot, ASSISTANT_CLIENT_ID: slot}

        update_client(conn, "cli-test", {"enabled": False})
        assert get_route_policy_client_identities(conn)["cli-test"] == identity
        delete_client(conn, "cli-test")
        assert "cli-test" not in get_route_policy_client_identities(conn)
        create_client(conn, client, now=10.0)
        assert get_route_policy_client_identities(conn)["cli-test"] != identity
        assert get_live_routing_state(conn).client_route_policies == {ASSISTANT_CLIENT_ID: slot}
        snap = rebuild_snapshot_from_db(conn)
        assert "cli-test" not in snap.route_policies
        assert snap.assignments[("cli-test", "TEXT_TOOL")] == "tpl-1"


def test_rebuild_full_snapshot_fields_and_ordering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    db_file = tmp_path / "snap.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        _, tok_hash = _seed_sample_catalog(conn)

    with transaction(db_file) as conn:
        snap = rebuild_snapshot_from_db(conn)

    assert snap.version == 4
    assert snap.catalog_rev == 7
    assert [t.id for t in snap.templates] == ["tpl-1", "tpl-2"]
    assert snap.templates_by_id["tpl-1"].leg_ids == ("A-1", "A-2")
    assert snap.template_legs["tpl-1"] == ("A-1", "A-2")

    prov = snap.providers_by_id["prov-a"]
    assert isinstance(prov, SnapshotProvider)
    assert prov.protocol == "anthropic"
    assert prov.last_balance_vnd == 500000.0
    assert prov.extra["region"] == "us"

    leg = snap.legs_by_id["A-1"]
    assert isinstance(leg, SnapshotLeg)
    assert leg.enabled is True
    assert snap.legs_by_id["A-2"].enabled is False
    assert [c.cred_id for c in leg.credentials] == ["cred-1", "cred-2"]
    assert isinstance(snap.credentials_by_id["cred-1"], SnapshotCredential)
    assert "secret_ciphertext" not in repr(snap.credentials_by_id["cred-1"])

    client = snap.get_client_by_token_hash(tok_hash)
    assert isinstance(client, SnapshotClient)
    assert client.id == "cli-cc"
    assert client.assignments["TEXT_TOOL"] == "tpl-1"
    assert client.assignments["VISION"] is None
    assert snap.get_template_for_client("cli-cc", "TEXT_TOOL").id == "tpl-1"
    assert snap.get_template_for_client("cli-cc", "VISION") is None
    assert snap.resolve_template("Primary Chain").id == "tpl-1"
    assert snap.resolve_template("tpl-2").name == "Fallback"
    assert snap.resolve_client("Claude Code").id == "cli-cc"
    assert snap.resolve_client(ASSISTANT_CLIENT_ID).is_internal is True


def test_deep_immutability_at_every_nesting_level(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    db_file = tmp_path / "immutable.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        _seed_sample_catalog(conn)
        snap = rebuild_snapshot_from_db(conn)

    with pytest.raises(FrozenInstanceError):
        snap.version = 999  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        snap.legs_by_id["A-1"].enabled = False  # type: ignore[misc]

    for mapping in (
        snap.providers_by_id,
        snap.legs_by_id,
        snap.credentials_by_id,
        snap.templates_by_id,
        snap.template_legs,
        snap.clients_by_id,
        snap.token_hash_map,
        snap.assignments,
    ):
        assert isinstance(mapping, MappingProxyType)
        with pytest.raises(TypeError):
            mapping["x"] = "y"  # type: ignore[index]

    leg = snap.legs_by_id["A-1"]
    assert isinstance(leg.time_windows, tuple)
    assert isinstance(leg.error_script["5xx"], tuple)
    with pytest.raises(TypeError):
        leg.capabilities["TEXT"]["mode"] = "block"  # type: ignore[index]
    with pytest.raises(TypeError):
        leg.protocol_capabilities["default_cache_ttl"] = "5m"  # type: ignore[index]
    with pytest.raises(TypeError):
        leg.error_script["5xx"][0]["max"] = 9  # type: ignore[index]
    with pytest.raises(TypeError):
        leg.time_windows[0]["modifier"] = 5.0  # type: ignore[index]
    with pytest.raises(TypeError):
        leg.pricing["input_per_1m"] = 0.0  # type: ignore[index]
    with pytest.raises(TypeError):
        snap.providers_by_id["prov-a"].extra["region"] = "eu"  # type: ignore[index]


def test_protocol_bridge_capabilities_compatibility(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    db_file = tmp_path / "pb_caps.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        _seed_sample_catalog(conn)
        snap = rebuild_snapshot_from_db(conn)

    prov = snap.providers_by_id["prov-a"]
    leg = snap.legs_by_id["A-1"]
    resolved = protocol_bridge.resolve_capabilities(
        prov.protocol_capabilities,
        leg.protocol_capabilities,
        model_id=leg.model_id,
        dst_proto="anthropic",
        strict_config=True,
    )
    assert resolved.origin_protocol == "anthropic"
    assert resolved.supports_auto_caching is True
    assert resolved.default_cache_ttl == "1h"


def test_invalid_json_resilience_and_orphan_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    db_file = tmp_path / "corrupt_json.db"
    init_database(db_file)
    raw_conn = open_connection(db_file)
    try:
        raw_conn.execute("PRAGMA foreign_keys = OFF")
        raw_conn.execute(
            """
            INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode,
                protocol_capabilities_json, extra_json, created_at, updated_at)
            VALUES ('p-bad', 'Bad', 'B', 'https://example.com', 'openai', 'api_key', 'topup', '["not-dict"]', '{bad', 1.0, 1.0)
            """
        )
        raw_conn.execute(
            """
            INSERT INTO legs (id, provider_id, name, model_id, catalog_capabilities_json, capabilities_json,
                protocol_capabilities_json, time_windows_json, error_script_json, pricing_json, created_at, updated_at)
            VALUES ('B-1', 'p-bad', 'Bad Leg', 'gpt-4o', '{bad', '[]', '{bad', '{"not":"list"}', '{bad', '123', 1.0, 1.0)
            """
        )
        raw_conn.execute(
            """
            INSERT INTO leg_credentials (id, leg_id, cred_type, label, secret_ciphertext, masked_value, key_fingerprint, created_at)
            VALUES ('orphan-1', 'NO-SUCH-LEG', 'api_key', 'Orphan', 'enc', 'sk-••••••••0000', 'fp0', 1.0)
            """
        )
        snap = rebuild_snapshot_from_db(raw_conn)
    finally:
        raw_conn.close()

    assert snap.providers_by_id["p-bad"].protocol_capabilities == MappingProxyType({})
    assert snap.providers_by_id["p-bad"].extra == MappingProxyType({})
    leg = snap.legs_by_id["B-1"]
    assert leg.capabilities == MappingProxyType({})
    assert leg.time_windows == ()
    assert leg.error_script == MappingProxyType({})
    assert leg.pricing == MappingProxyType({})
    assert "orphan-1" not in snap.credentials_by_id


def test_monotonic_swap_and_force_override() -> None:
    store = SnapshotStore()
    s0 = RoutingSnapshot(
        version=0, catalog_rev=0, built_at=1.0,
        providers_by_id=MappingProxyType({}), legs_by_id=MappingProxyType({}),
        credentials_by_id=MappingProxyType({}), templates=(),
        templates_by_id=MappingProxyType({}), template_legs=MappingProxyType({}),
        clients_by_id=MappingProxyType({}), token_hash_map=MappingProxyType({}),
        assignments=MappingProxyType({}),
    )
    def _make(ver: int, cat: int) -> RoutingSnapshot:
        return RoutingSnapshot(
            version=ver, catalog_rev=cat, built_at=float(ver + cat),
            providers_by_id=MappingProxyType({}), legs_by_id=MappingProxyType({}),
            credentials_by_id=MappingProxyType({}), templates=(),
            templates_by_id=MappingProxyType({}), template_legs=MappingProxyType({}),
            clients_by_id=MappingProxyType({}), token_hash_map=MappingProxyType({}),
            assignments=MappingProxyType({}),
        )

    assert store.publish_snapshot(s0) is True
    assert store.publish_snapshot(_make(0, 0)) is False
    assert store.publish_snapshot(_make(1, 1)) is True
    assert store.publish_snapshot(_make(1, 2)) is True
    assert store.publish_snapshot(_make(3, 1)) is True
    assert store.publish_snapshot(_make(2, 99)) is False
    assert store.publish_snapshot(_make(3, 1)) is False
    assert store.get_current_snapshot().version == 3
    assert store.publish_snapshot(_make(1, 1), force=True) is True
    assert store.get_current_snapshot().version == 1


def test_refresh_snapshot_from_db_file_and_missing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reset_snapshot_store()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    missing_db = tmp_path / "does_not_exist.db"
    snap_missing = refresh_snapshot_from_db(missing_db)
    assert snap_missing.version == 0
    assert not missing_db.exists()

    real_db = tmp_path / "real.db"
    init_database(real_db)
    with transaction(real_db) as conn:
        _seed_sample_catalog(conn)
    snap_loaded = refresh_snapshot_from_db(real_db)
    assert snap_loaded.version == 4
    assert snap_loaded.catalog_rev == 7
    assert get_current_snapshot() is snap_loaded


def test_reset_snapshot_store_restores_initial_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reset_snapshot_store()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    db_file = tmp_path / "reset.db"
    init_database(db_file)
    lock_before = snapshot_publish_lock
    refresh_snapshot_from_db(db_file)
    assert get_current_snapshot().version == 1
    reset_snapshot_store()
    assert get_current_snapshot().version == 0
    assert get_current_snapshot().catalog_rev == 0
    assert get_default_store().snapshot_publish_lock is lock_before
    assert publish_snapshot(get_current_snapshot(), force=True) is True


def test_concurrent_readers_and_monotonic_writers() -> None:
    store = SnapshotStore()
    pairs = [(v, c) for v in range(1, 6) for c in range(1, 5)]
    random.Random(42).shuffle(pairs)
    errors: list[BaseException] = []
    barrier = threading.Barrier(6)

    def _writer(chunk: list[tuple[int, int]]) -> None:
        try:
            barrier.wait(timeout=5)
            for ver, cat in chunk:
                store.publish_snapshot(
                    RoutingSnapshot(
                        version=ver, catalog_rev=cat, built_at=1.0,
                        providers_by_id=MappingProxyType({}), legs_by_id=MappingProxyType({}),
                        credentials_by_id=MappingProxyType({}), templates=(),
                        templates_by_id=MappingProxyType({}), template_legs=MappingProxyType({}),
                        clients_by_id=MappingProxyType({}), token_hash_map=MappingProxyType({}),
                        assignments=MappingProxyType({}),
                    )
                )
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    def _reader() -> None:
        try:
            barrier.wait(timeout=5)
            for _ in range(100):
                s = store.get_current_snapshot()
                assert isinstance(s.providers_by_id, MappingProxyType)
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    threads = [
        threading.Thread(target=_writer, args=(pairs[:10],)),
        threading.Thread(target=_writer, args=(pairs[10:],)),
        *(threading.Thread(target=_reader) for _ in range(4)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert not errors
    final = store.get_current_snapshot()
    assert (final.version, final.catalog_rev) == (5, 4)


def test_rebuild_works_without_row_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    raw_conn = sqlite3.connect(":memory:")
    try:
        assert raw_conn.row_factory is None
        apply_schema(raw_conn)
        _seed_sample_catalog_raw = (
            "INSERT INTO routing_state_meta (id, current_version, catalog_revision, updated_at) "
            "VALUES (1, 2, 3, 1.0)"
        )
        raw_conn.execute(_seed_sample_catalog_raw)
        raw_conn.commit()
        snap = rebuild_snapshot_from_db(raw_conn)
        assert snap.version == 2
        assert snap.catalog_rev == 3
    finally:
        raw_conn.close()


def test_concurrent_multi_table_commits_produce_zero_torn_snapshots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    db_file = tmp_path / "concurrent_torn.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        conn.execute(
            "INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, created_at, updated_at) "
            "VALUES ('prov-1', 'Prov', 'P', 'https://example.com', 'openai', 'api_key', 'topup', 1.0, 1.0)"
        )

    store = SnapshotStore()
    stop_event = threading.Event()
    errors: list[BaseException] = []
    torn_snapshots: list[tuple[int, int, int]] = []
    read_count = 0

    def _writer() -> None:
        try:
            for ver in range(2, 62):
                with transaction(db_file) as conn:
                    lid = f"leg-{ver}"
                    tid = f"tpl-{ver}"
                    conn.execute(
                        "INSERT INTO legs (id, provider_id, name, model_id, catalog_capabilities_json, capabilities_json, "
                        "protocol_capabilities_json, error_script_json, pricing_json, created_at, updated_at) "
                        "VALUES (?, 'prov-1', ?, 'gpt-4o', '{}', '{}', '{}', '{}', '{}', 1.0, 1.0)",
                        (lid, lid),
                    )
                    conn.execute(
                        "INSERT INTO templates (id, name, sort_order, created_at, updated_at) "
                        "VALUES (?, ?, ?, 1.0, 1.0)",
                        (tid, tid, ver),
                    )
                    conn.execute(
                        "INSERT INTO template_legs (template_id, leg_id, position) VALUES (?, ?, 1)",
                        (tid, lid),
                    )
                    conn.execute(
                        "UPDATE routing_state_meta SET current_version = ?, catalog_revision = ? WHERE id = 1",
                        (ver, ver),
                    )
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)
        finally:
            stop_event.set()

    def _reader() -> None:
        nonlocal read_count
        try:
            while not stop_event.is_set():
                snap = store.refresh_snapshot_from_db(db_file)
                read_count += 1
                if snap.version >= 2:
                    dangling = [
                        (t.id, lid)
                        for t in snap.templates
                        for lid in t.leg_ids
                        if lid not in snap.legs_by_id
                    ]
                    higher_tpls = [int(t.id.split("-")[1]) for t in snap.templates if int(t.id.split("-")[1]) > snap.version]
                    expected_tpl = f"tpl-{snap.version}"
                    expected_leg = f"leg-{snap.version}"
                    if (
                        dangling
                        or higher_tpls
                        or expected_tpl not in snap.templates_by_id
                        or expected_leg not in snap.legs_by_id
                    ):
                        torn_snapshots.append((snap.version, len(dangling), len(higher_tpls)))
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    w = threading.Thread(target=_writer)
    r = threading.Thread(target=_reader)
    w.start()
    r.start()
    w.join(timeout=20)
    r.join(timeout=20)

    assert not errors
    assert read_count > 0
    assert not torn_snapshots, f"Observed torn snapshots: {torn_snapshots}"
    final = store.refresh_snapshot_from_db(db_file)
    assert final.version == 61
    assert "tpl-61" in final.templates_by_id
    assert "leg-61" in final.legs_by_id


def test_refresh_snapshot_from_db_returns_active_current_when_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    fresh_db = tmp_path / "fresh.db"
    stale_db = tmp_path / "stale.db"
    missing_db = tmp_path / "missing.db"

    init_database(fresh_db)
    with transaction(fresh_db) as conn:
        conn.execute("UPDATE routing_state_meta SET current_version = 10, catalog_revision = 5 WHERE id = 1")
    init_database(stale_db)
    with transaction(stale_db) as conn:
        conn.execute("UPDATE routing_state_meta SET current_version = 1, catalog_revision = 1 WHERE id = 1")

    store = SnapshotStore()
    active = store.refresh_snapshot_from_db(fresh_db)
    assert (active.version, active.catalog_rev) == (10, 5)

    ret_stale = store.refresh_snapshot_from_db(stale_db, force=False)
    assert ret_stale is active
    assert ret_stale is store.get_current_snapshot()
    assert (ret_stale.version, ret_stale.catalog_rev) == (10, 5)

    ret_missing = store.refresh_snapshot_from_db(missing_db, force=False)
    assert ret_missing is active
    assert ret_missing is store.get_current_snapshot()
    assert not missing_db.exists()

    forced_missing = store.refresh_snapshot_from_db(missing_db, force=True)
    assert forced_missing is store.get_current_snapshot()
    assert (forced_missing.version, forced_missing.catalog_rev) == (0, 0)


def test_credential_ordering_deterministic_with_equal_sort_order_and_inverted_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-test-secret-key")
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider, get_leg, list_catalog

    db_file = tmp_path / "cred_order.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        create_provider(conn, {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-5"})
        # Insert cred-zzz BEFORE cred-aaa with identical sort_order=0 and identical created_at
        add_leg_credential(conn, "P-1", {"id": "cred-zzz", "cred_type": "api_key", "label": "First", "secret": "sk-first-1111", "sort_order": 0}, now=100.0)
        add_leg_credential(conn, "P-1", {"id": "cred-aaa", "cred_type": "api_key", "label": "Second", "secret": "sk-second-2222", "sort_order": 0}, now=100.0)
        snap = rebuild_snapshot_from_db(conn)
        cat_creds = list_catalog(conn)["legs"][0]["credentials"]
        leg_creds = get_leg(conn, "P-1")["credentials"]

    assert [c.cred_id for c in snap.legs_by_id["P-1"].credentials] == ["cred-zzz", "cred-aaa"]
    assert [c["id"] for c in cat_creds] == ["cred-zzz", "cred-aaa"]
    assert [c["id"] for c in leg_creds] == ["cred-zzz", "cred-aaa"]


def test_snapshot_projects_turn_limit_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-turn-secret")
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider

    db_file = tmp_path / "snap_turn.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
                "max_requests_per_turn": 20, "turn_limit_error_patterns": ["turn limit"],
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-5", "max_requests_per_turn": 12})
        add_leg_credential(
            conn, "P-1",
            {"id": "c1", "cred_type": "api_key", "label": "K1", "secret": "sk-1111", "max_requests_per_turn": 6, "allow_requests_per_turn": 5},
        )
        snap = rebuild_snapshot_from_db(conn)
    prov, leg = snap.providers_by_id["p1"], snap.legs_by_id["P-1"]
    assert (prov.max_requests_per_turn, prov.allow_requests_per_turn) == (20, 18)
    assert prov.turn_limit_error_patterns == ("turn limit",)
    assert (leg.max_requests_per_turn, leg.allow_requests_per_turn) == (12, 10)
    assert (leg.credentials[0].max_requests_per_turn, leg.credentials[0].allow_requests_per_turn) == (6, 5)


def test_snapshot_hydrates_template_items_deep_immutability_and_turn_limit_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "snapshot-chain-secret")
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
    from app.atoms.L1_persistence.repo_routing_snapshot import _replace_templates_and_assignments

    db_file = tmp_path / "snap_chains.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
                "turn_limit_scope": "session",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-5", "turn_limit_scope": "session"})
        add_leg_credential(
            conn, "P-1",
            {"id": "c1", "cred_type": "api_key", "label": "K1", "secret": "sk-1111", "turn_limit_scope": "session"},
        )
        _replace_templates_and_assignments(
            conn,
            {
                "templates": [
                    {
                        "id": "tpl-main", "name": "Main", "sort_order": 0,
                        "items": [
                            {"type": "hook", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "Hermes/1", "headers": {"X-T": "v"}},
                            {"type": "template", "template_id": "tpl-sub"},
                            {"type": "leg", "leg_id": "P-1"},
                        ],
                    },
                    {"id": "tpl-sub", "name": "Sub", "sort_order": 1, "leg_ids": ["P-1"]},
                ],
                "client_assignments": {},
            },
            {ASSISTANT_CLIENT_ID},
            100.0,
        )
        snap = rebuild_snapshot_from_db(conn)

    assert snap.providers_by_id["p1"].turn_limit_scope == "session"
    assert snap.legs_by_id["P-1"].turn_limit_scope == "session"
    assert snap.credentials_by_id["c1"].turn_limit_scope == "session"
    tpl = snap.templates_by_id["tpl-main"]
    assert tpl.leg_ids == ("P-1",)
    assert len(tpl.items) == 3
    assert isinstance(snap.template_items, MappingProxyType)
    assert isinstance(tpl.items[0]["headers"], MappingProxyType)
    with pytest.raises(TypeError):
        tpl.items[0]["headers"]["X-T"] = "mutated"  # type: ignore[index]

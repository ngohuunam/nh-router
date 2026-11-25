"""Unit tests for L1_persistence/repo_logs_tags_wallet."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_logs_tags_wallet import (
    add_log_tag,
    list_tags,
    list_wallet_snapshots,
    purge_expired_logs,
    record_wallet_snapshot,
    remove_log_tag,
)
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.repo_row_codec import CatalogNotFoundError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_tags_lifecycle_and_retention_purge(tmp_path: Path) -> None:
    db = tmp_path / "tags.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(conn, {"request_id": "req-old", "timestamp": 100.0})
        tag = add_log_tag(conn, "req-old", "slow")
        assert tag["tag"] == "slow"
        assert len(list_tags(conn, target_type="request")) == 1
        purged = purge_expired_logs(conn, log_retention_days=1, now=100.0 + 10 * 86400.0)
        assert purged["request_logs"] == 1
        assert purged["log_tags"] == 1
        assert remove_log_tag(conn, "req-old", "slow") is False


def test_wallet_snapshot_anomaly_and_missing_provider(tmp_path: Path) -> None:
    db = tmp_path / "wallet.db"
    init_database(db)
    with transaction(db) as conn:
        with pytest.raises(CatalogNotFoundError):
            record_wallet_snapshot(conn, "prov-missing", 100.0)
        conn.execute(
            "INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, created_at, updated_at) "
            "VALUES ('p1', 'P1', 'P1', 'https://api.example.com', 'openai', 'api_key', 'topup', 1.0, 1.0)"
        )
        s1 = record_wallet_snapshot(conn, "p1", 1000.0, now=10.0)
        s2 = record_wallet_snapshot(conn, "p1", 400.0, now=20.0)
        assert s1["is_anomaly"] is False
        assert s2["is_anomaly"] is True
        assert s2["delta_vnd"] == -600.0
        assert len(list_wallet_snapshots(conn, "p1")) == 2


def test_m7_r2_bug5_and_imp9_purge_folds_v1_and_tag_wallet_bounds(tmp_path: Path) -> None:
    import json

    from app.atoms.L1_persistence.repo_catalog_legs import create_leg, get_leg
    from app.atoms.L1_persistence.repo_catalog_providers import create_provider
    from app.atoms.L1_persistence.repo_routing_drafts import apply_routing_snapshot

    db = tmp_path / "purge_v1.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-4o"})
        # Simulate v2 and v3 where v2 mutated P-1 from 128000 -> 100000 and v3 mutated 100000 -> 50000
        snap2 = {
            "templates": [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}],
            "leg_overrides": {"P-1": {"fields": {"allow_context_up_to": 100000}}},
            "client_assignments": {},
            "prev_leg_states": {"P-1": {"enabled": True, "allow_context_up_to": 128000, "allow_output_up_to": 8192}},
        }
        apply_routing_snapshot(conn, snapshot=snap2, new_version=2, diff_summary="v2", committed_by="ui:local", now=10.0)
        snap3 = {
            "templates": [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}],
            "leg_overrides": {"P-1": {"fields": {"allow_context_up_to": 50000}}},
            "client_assignments": {},
            "prev_leg_states": {"P-1": {"enabled": True, "allow_context_up_to": 100000, "allow_output_up_to": 8192}},
        }
        apply_routing_snapshot(conn, snapshot=snap3, new_version=3, diff_summary="v3", committed_by="ui:local", now=200.0 * 86400.0)
        assert get_leg(conn, "P-1")["allow_context_up_to"] == 50000
        conn.executemany(
            "INSERT INTO routing_versions (version, snapshot_json, diff_summary, diff_lines_json, committed_by, committed_at) "
            "VALUES (?, '{}', 'pad', '[]', 'ui:local', ?)",
            [(v, 200.0 * 86400.0) for v in range(4, 1005)],
        )
        conn.execute("UPDATE routing_state_meta SET current_version = 1004 WHERE id = 1")

        res = purge_expired_logs(conn, audit_retention_days=1, now=200.0 * 86400.0)
        assert res["routing_versions"] == 1
        v1_snap = json.loads(conn.execute("SELECT snapshot_json FROM routing_versions WHERE version = 1").fetchone()[0])
        assert v1_snap["leg_states"]["P-1"]["allow_context_up_to"] == 128000

        # Imp 9: tag bounds & color_index % 8, wallet limit clamp
        record_request_log(conn, {"request_id": "req-tg", "timestamp": 1.0})
        t_rec = add_log_tag(conn, "req-tg", "ok-tag", color_index=17)
        assert t_rec["color_index"] == 1
        with pytest.raises(ValueError):
            add_log_tag(conn, "req-tg", "a" * 65)
        with pytest.raises(ValueError):
            add_log_tag(conn, "req-tg", "bad\ntag")
        record_wallet_snapshot(conn, "p1", 500.0, now=1.0)
        assert len(list_wallet_snapshots(conn, "p1", limit=-5)) == 1


def test_wal_checkpoint_outside_tx_and_size_cap_purge(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_logs_tags_wallet import purge_oldest_logs_for_size_cap, run_wal_checkpoint
    from app.atoms.L1_persistence.sqlite_tx import open_connection

    db = tmp_path / "wal_cap.db"
    init_database(db)
    with transaction(db) as conn:
        for i in range(4):
            record_request_log(conn, {"request_id": f"r-cap-{i}", "timestamp": 100.0 + i})
        with pytest.raises(Exception, match="outside an active transaction"):
            run_wal_checkpoint(conn, "TRUNCATE")
        purged = purge_oldest_logs_for_size_cap(conn, batch_size=2)
        assert purged["request_logs"] == 2
        left = [r[0] for r in conn.execute("SELECT request_id FROM request_logs ORDER BY timestamp ASC").fetchall()]
        assert left == ["r-cap-2", "r-cap-3"]

    auto_conn = open_connection(db, readonly=False)
    try:
        res = run_wal_checkpoint(auto_conn, "TRUNCATE")
        assert len(res) == 3 and res[0] == 0
    finally:
        auto_conn.close()


def test_rem04_purge_routing_versions_deletes_oldest_ordered_with_fold(tmp_path: Path) -> None:
    import json

    from app.atoms.L1_persistence.repo_catalog_legs import create_leg
    from app.atoms.L1_persistence.repo_catalog_providers import create_provider
    from app.atoms.L1_persistence.repo_routing_drafts import apply_routing_snapshot

    db = tmp_path / "purge_rem04.db"
    init_database(db)
    now_ts = 200.0 * 86400.0
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-4o"})
        old_snaps = [
            (2, 100000, 128000, 10.0),
            (3, 80000, 100000, 20.0),
            (4, 60000, 80000, 30.0),
            (5, 40000, 60000, 40.0),
        ]
        for ver, new_ctx, prev_ctx, cat_ts in old_snaps:
            snap = {
                "templates": [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}],
                "leg_overrides": {"P-1": {"fields": {"allow_context_up_to": new_ctx}}},
                "client_assignments": {},
                "prev_leg_states": {"P-1": {"enabled": True, "allow_context_up_to": prev_ctx, "allow_output_up_to": 8192}},
            }
            apply_routing_snapshot(conn, snapshot=snap, new_version=ver, diff_summary=f"v{ver}", committed_by="ui:local", now=cat_ts)
        conn.executemany(
            "INSERT INTO routing_versions (version, snapshot_json, diff_summary, diff_lines_json, committed_by, committed_at) "
            "VALUES (?, '{}', 'pad', '[]', 'ui:local', ?)",
            [(v, now_ts) for v in range(6, 1007)],
        )
        conn.execute("UPDATE routing_state_meta SET current_version = 1006 WHERE id = 1")

        sqls: list[str] = []
        conn.set_trace_callback(sqls.append)
        try:
            res = purge_expired_logs(conn, audit_retention_days=1, batch_size=1, max_batches=2, now=now_ts)
        finally:
            conn.set_trace_callback(None)

        assert res["routing_versions"] == 2
        rem_old = [r[0] for r in conn.execute("SELECT version FROM routing_versions WHERE version BETWEEN 2 AND 5 ORDER BY version ASC").fetchall()]
        assert rem_old == [4, 5]
        v1_snap = json.loads(conn.execute("SELECT snapshot_json FROM routing_versions WHERE version = 1").fetchone()[0])
        assert v1_snap["leg_states"]["P-1"]["allow_context_up_to"] == 128000
        assert any("DELETE FROM routing_versions" in s and "ORDER BY version ASC" in s for s in sqls)

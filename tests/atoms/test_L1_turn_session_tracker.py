"""Unit tests for L1_persistence/turn_session_tracker."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L1_persistence.turn_session_tracker import (
    TurnSessionStore,
    get_session_usage,
    mark_session_exhausted,
    normalize_turn_limit_patterns,
    normalize_turn_limit_scope,
    record_session_success,
    reset_turn_session_store,
)


def test_normalize_turn_limit_scope_and_patterns() -> None:
    assert normalize_turn_limit_scope(None) == "turn"
    assert normalize_turn_limit_scope("turn") == "turn"
    assert normalize_turn_limit_scope(" SESSION ") == "session"
    for bad in ("", "global", True, 123):
        with pytest.raises(CatalogValidationError):
            normalize_turn_limit_scope(bad)
    with pytest.raises(CatalogValidationError):
        normalize_turn_limit_scope(None, default=None)

    assert normalize_turn_limit_patterns(json.dumps(["a", "a", " re:\\d+ "])) == ["a", "re:\\d+"]
    with pytest.raises(CatalogValidationError):
        normalize_turn_limit_patterns("not-json")


def test_turn_session_store_hydration_across_turns_and_exhaustion(tmp_path: Path) -> None:
    db = tmp_path / "sess.db"
    init_database(db)
    with transaction(db) as conn:
        for idx, tid in enumerate(("t1", "t2", "t3")):
            conn.execute(
                "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
                "key_fingerprint, request_type, outcome_category, status_code) "
                "VALUES (?, ?, 's1', ?, 'p1', 'L1', 'fp1', 'TEXT_TOOL', 'success', 200)",
                (f"req-s-{idx}", 100.0 + idx, tid),
            )
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
            "key_fingerprint, request_type, outcome_category, status_code) "
            "VALUES ('req-s-err', 110.0, 's1', 't4', 'p1', 'L1', 'fp1', 'TEXT_TOOL', 'final_error', 400)"
        )

    store = TurnSessionStore(max_entries=2, ttl_sec=5.0)
    snap = store.get_session_usage(db, "s1", now=10.0)
    assert snap.provider_counts["p1"] == 3
    assert snap.leg_counts["L1"] == 3
    assert snap.fp_counts[("L1", "fp1")] == 3

    snap2 = store.record_session_success(db, "s1", provider_id="p1", leg_id="L1", cred_id="c1", key_fingerprint="fp1", now=11.0)
    assert snap2.provider_counts["p1"] == 4
    assert snap2.cred_counts["c1"] == 1

    # Fallback session_source skips counting
    fb = store.record_session_success(db, "s_fb", provider_id="p1", leg_id="L1", session_source="fallback", now=11.0)
    assert fb.provider_counts == {}

    ex = store.mark_session_exhausted(db, "s1", scope="provider", entity_id="p1", now=12.0)
    assert "p1" in ex.exhausted_providers

    # LRU eviction & TTL expiry
    store.record_session_success(None, "s2", provider_id="p1", leg_id="L1", now=12.0)
    store.record_session_success(None, "s3", provider_id="p1", leg_id="L1", now=13.0)
    assert store.get_session_usage(None, "s1", now=13.5).provider_counts == {}
    assert store.get_session_usage(None, "s2", now=30.0).provider_counts == {}


def test_session_singleton_and_in_memory_weakref() -> None:
    import gc
    from app.atoms.L1_persistence.sqlite_tx import open_connection

    reset_turn_session_store()
    nh_mem = open_connection(":memory:")
    local = TurnSessionStore()
    local.record_session_success(nh_mem, "s1", provider_id="p1", leg_id="L1", now=1.0)
    assert len(local._buckets) == 1
    nh_mem.close()
    del nh_mem
    gc.collect()
    assert len(local._buckets) == 0

    raw_mem = sqlite3.connect(":memory:")
    try:
        mark_session_exhausted(raw_mem, "s1", scope="leg", entity_id="L1", now=2.0)
        assert "L1" in get_session_usage(raw_mem, "s1", now=2.0).exhausted_legs
    finally:
        raw_mem.close()
    reset_turn_session_store()
    assert get_session_usage(None, "s1").provider_counts == {}

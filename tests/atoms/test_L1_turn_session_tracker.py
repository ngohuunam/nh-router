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


def test_session_prior_turns_hwm_monotonicity_and_restart_hydration(tmp_path: Path) -> None:
    db = tmp_path / "sess_prior.db"
    init_database(db)
    store = TurnSessionStore(max_entries=16, ttl_sec=3600.0)

    # 1) Resumed mid-session (R=0, H=80 -> prior=80)
    s0 = store.get_session_usage(db, "s-mid", "header:x-session-id", history_turns=80, now=10.0)
    assert s0.prior_session_turns == 80
    assert s0.provider_counts == {}

    # 2) Subsequent router 2xx (R=1, H=81 -> prior stays 80, zero double-counting)
    store.record_session_success(db, "s-mid", provider_id="p1", leg_id="L1", cred_id="c1", key_fingerprint="fp1", now=11.0)
    s1 = store.get_session_usage(db, "s-mid", history_turns=81, now=12.0)
    assert s1.prior_session_turns == 80 and s1.provider_counts["p1"] == 1

    # 3) Temporary external gap jump (user bypassed router for +14 turns: R=1, H=95 -> prior=94)
    s2 = store.get_session_usage(db, "s-mid", history_turns=95, now=13.0)
    assert s2.prior_session_turns == 94 and s2.provider_counts["p1"] == 1

    # 4) /compact drops payload history (R=2, H=5 -> prior stays 94, monotonic)
    store.record_session_success(db, "s-mid", provider_id="p1", leg_id="L1", cred_id="c1", key_fingerprint="fp1", now=14.0)
    s3 = store.get_session_usage(db, "s-mid", history_turns=5, now=15.0)
    assert s3.prior_session_turns == 94 and s3.provider_counts["p1"] == 2

    # 5) Fallback session_source ignores history_turns
    s_fb = store.get_session_usage(db, "s-fb", "fallback", history_turns=99, now=15.0)
    assert s_fb.prior_session_turns == 0

    # 6) Restart hydration after immediate first-request 400 block (0 2xx rows, prior_session_turns=105)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
            "request_type, outcome_category, status_code, final_error_class, prior_session_turns) "
            "VALUES ('req-blk-0', 20.0, 's-blk', 't1', 'p1', 'L1', 'TEXT_TOOL', 'client_4xx', 400, 'turn_limit', 105)"
        )
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
            "key_fingerprint, request_type, outcome_category, status_code, prior_session_turns) "
            "VALUES ('req-ok-1', 21.0, 's-hyd', 't1', 'p1', 'L1', 'fp1', 'TEXT_TOOL', 'success', 200, 80)"
        )
    fresh = TurnSessionStore(max_entries=16, ttl_sec=3600.0)
    blk_snap = fresh.get_session_usage(db, "s-blk", now=25.0)
    assert blk_snap.prior_session_turns == 105
    assert blk_snap.provider_counts == {}  # non-2xx row must NOT increment entity counts
    hyd_snap = fresh.get_session_usage(db, "s-hyd", now=25.0)
    assert hyd_snap.prior_session_turns == 80 and hyd_snap.provider_counts["p1"] == 1
    # Next request after restart with H=81 keeps prior=80 (tot was hydrated to 1)
    hyd_next = fresh.get_session_usage(db, "s-hyd", history_turns=81, now=26.0)
    assert hyd_next.prior_session_turns == 80 and hyd_next.provider_counts["p1"] == 1

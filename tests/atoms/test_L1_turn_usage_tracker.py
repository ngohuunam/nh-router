"""Unit tests for L1_persistence/turn_usage_tracker (Atom #101)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L1_persistence.turn_usage_tracker import (
    TurnUsageStore,
    default_allow_requests_per_turn,
    get_turn_usage,
    mark_turn_exhausted,
    normalize_turn_limit_pair,
    normalize_turn_limit_patterns,
    record_turn_success,
    reset_turn_usage_store,
)


def test_default_allow_requests_per_turn_and_normalize_pair_create() -> None:
    assert default_allow_requests_per_turn(20) == 18
    assert default_allow_requests_per_turn(2) == 1
    assert default_allow_requests_per_turn(1) == 1
    assert normalize_turn_limit_pair(None, None) == (None, None)
    assert normalize_turn_limit_pair(20, None, has_max=True) == (20, 18)
    assert normalize_turn_limit_pair(2, None, has_max=True) == (2, 1)
    assert normalize_turn_limit_pair(1, None, has_max=True) == (1, 1)
    assert normalize_turn_limit_pair(None, 15, has_allow=True) == (15, 15)
    assert normalize_turn_limit_pair("20", "19", has_max=True, has_allow=True) == (20, 19)
    for bad in ((0, None), (-5, None), (True, None), (10, 11), (10, 0), ("abc", None)):
        with pytest.raises(CatalogValidationError):
            normalize_turn_limit_pair(bad[0], bad[1], has_max=True, has_allow=bad[1] is not None)


def test_normalize_turn_limit_pair_patch_rules() -> None:
    assert normalize_turn_limit_pair(None, None, has_max=True, cur_max=20, cur_allow=18) == (None, None)
    assert normalize_turn_limit_pair(None, None, has_allow=True, cur_max=20, cur_allow=18) == (None, None)
    assert normalize_turn_limit_pair(30, None, has_max=True, cur_max=20, cur_allow=18) == (30, 28)
    assert normalize_turn_limit_pair(30, None, has_max=True, cur_max=20, cur_allow=15) == (30, 15)
    assert normalize_turn_limit_pair(10, None, has_max=True, cur_max=20, cur_allow=15) == (10, 10)
    assert normalize_turn_limit_pair(None, 15, has_allow=True, cur_max=20, cur_allow=18) == (20, 15)
    with pytest.raises(CatalogValidationError):
        normalize_turn_limit_pair(None, 21, has_allow=True, cur_max=20, cur_allow=18)


def test_normalize_turn_limit_patterns_validation() -> None:
    assert normalize_turn_limit_patterns(None) == []
    assert normalize_turn_limit_patterns("") == []
    assert normalize_turn_limit_patterns(json.dumps(["max turns", "max turns", " re:limit\\s+\\d+ "])) == [
        "max turns",
        "re:limit\\s+\\d+",
    ]
    for bad in ("not-json", [123], ["x" * 201], ["re:[unclosed"], [f"p{i}" for i in range(33)]):
        with pytest.raises(CatalogValidationError):
            normalize_turn_limit_patterns(bad)


def test_turn_usage_store_hydration_after_restart_and_turn_source_fallback(tmp_path: Path) -> None:
    db = tmp_path / "hydrate.db"
    init_database(db)
    with transaction(db) as conn:
        for i in range(3):
            conn.execute(
                "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
                "key_fingerprint, request_type, outcome_category, status_code) "
                "VALUES (?, ?, 's1', 't1', 'p1', 'L1', 'fp1', 'TEXT_TOOL', 'success', 200)",
                (f"req-ok-{i}", 100.0 + i),
            )
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
            "key_fingerprint, request_type, outcome_category, status_code) "
            "VALUES ('req-err', 105.0, 's1', 't1', 'p1', 'L1', 'fp1', 'TEXT_TOOL', 'final_error', 500)"
        )

    store = TurnUsageStore(max_entries=16, ttl_sec=3600.0)
    snap = store.get_turn_usage(db, "s1", "t1", turn_source="payload:user_turn")
    assert snap.provider_used("p1") == 3
    assert snap.leg_used("L1") == 3
    assert snap.cred_used("c1", leg_id="L1", key_fingerprint="fp1") == 3

    snap2 = store.record_turn_success(
        db, "s1", "t1", provider_id="p1", leg_id="L1", cred_id="c1", key_fingerprint="fp1", turn_source="payload:user_turn"
    )
    assert snap2.provider_used("p1") == 4
    assert snap2.leg_used("L1") == 4
    assert snap2.cred_used("c1", leg_id="L1", key_fingerprint="fp1") == 4

    # Fallback turn_source skips counting/gating
    fb = store.record_turn_success(db, "s1", "single_1", provider_id="p1", leg_id="L1", cred_id="c1", turn_source="fallback")
    assert fb.provider_used("p1") == 0
    assert store.get_turn_usage(db, "s1", "single_1", turn_source="fallback").leg_used("L1") == 0


def test_turn_usage_store_reactive_exhaust_and_lru_ttl(tmp_path: Path) -> None:
    reset_turn_usage_store()
    s1 = mark_turn_exhausted(None, "s1", "t1", scope="provider", entity_id="p1", now=10.0)
    assert s1.is_provider_exhausted("p1") and not s1.is_leg_exhausted("L1")
    s2 = mark_turn_exhausted(None, "s1", "t1", scope="leg", entity_id="L1", now=11.0)
    assert s2.is_leg_exhausted("L1")
    s3 = mark_turn_exhausted(None, "s1", "t1", scope="credential", entity_id="c1", now=12.0)
    assert s3.is_cred_exhausted("c1")
    assert not get_turn_usage(None, "s1", "t2", now=12.0).is_provider_exhausted("p1")

    tiny = TurnUsageStore(max_entries=2, ttl_sec=5.0)
    tiny.record_turn_success(None, "s1", "t1", provider_id="p1", leg_id="L1", now=1.0)
    tiny.record_turn_success(None, "s1", "t2", provider_id="p1", leg_id="L1", now=2.0)
    tiny.record_turn_success(None, "s1", "t3", provider_id="p1", leg_id="L1", now=3.0)
    assert tiny.get_turn_usage(None, "s1", "t1", now=3.5).leg_used("L1") == 0
    assert tiny.get_turn_usage(None, "s1", "t2", now=20.0).leg_used("L1") == 0

    record_turn_success(None, "s1", "t9", provider_id="p1", leg_id="L1")
    reset_turn_usage_store()
    assert get_turn_usage(None, "s1", "t9").leg_used("L1") == 0


def test_turn_usage_store_combined_session_scope_and_fallback_turn(tmp_path: Path) -> None:
    db = tmp_path / "sess_combo.db"
    init_database(db)
    with transaction(db) as conn:
        for i, tid in enumerate(("t1", "t2")):
            conn.execute(
                "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
                "key_fingerprint, request_type, outcome_category, status_code) "
                "VALUES (?, ?, 's1', ?, 'p1', 'L1', 'fp1', 'TEXT_TOOL', 'success', 200)",
                (f"req-c-{i}", 100.0 + i, tid),
            )

    store = TurnUsageStore(max_entries=16, ttl_sec=3600.0)
    snap = store.get_turn_usage(db, "s1", "t2", turn_source="payload:user_turn")
    assert snap.provider_used("p1", scope="turn") == 1
    assert snap.provider_used("p1", scope="session") == 2

    # turn_source == 'fallback' skips turn count, but still records session usage
    fb = store.record_turn_success(
        db, "s1", "single_x", provider_id="p1", leg_id="L1", cred_id="c1", key_fingerprint="fp1", turn_source="fallback",
    )
    assert fb.provider_used("p1", scope="turn") == 0
    assert fb.provider_used("p1", scope="session") == 3
    assert fb.cred_used("c1", leg_id="L1", key_fingerprint="fp1", scope="session") == 3

    # Session exhaustion does not mark turn exhaustion, and vice versa
    ex_s = store.mark_turn_exhausted(
        db, "s1", "t2", scope="leg", entity_id="L1", turn_source="payload:user_turn", limit_scope="session",
    )
    assert ex_s.is_leg_exhausted("L1", scope="session") is True
    assert ex_s.is_leg_exhausted("L1", scope="turn") is False

    store.reset()
    snap_after = store.get_turn_usage(db, "s1", "t2", turn_source="payload:user_turn")
    assert snap_after.is_leg_exhausted("L1", scope="session") is False
    assert snap_after.leg_used("L1", scope="session") == 2


def test_turn_usage_session_prior_turns_isolation_failover_and_hydration(tmp_path: Path) -> None:
    db = tmp_path / "usage_prior.db"
    init_database(db)
    store = TurnUsageStore(max_entries=16, ttl_sec=3600.0)

    # 1) Resumed mid-session (R=0, H=80): session scope adds 80, turn scope stays 0
    s0 = store.get_turn_usage(db, "s-res", "t1", "payload:user_turn", "header:x-session-id", history_turns=80, now=10.0)
    assert s0.session_prior_turns == 80
    assert s0.provider_used("p1", scope="session") == 80
    assert s0.leg_used("L1", scope="session") == 80
    assert s0.cred_used("c1", leg_id="L1", key_fingerprint="fp1", scope="session") == 80
    assert s0.provider_used("p1", scope="turn") == 0

    # 2) Router 2xx + next request H=81 -> session used=81 (zero double-counting), turn used=1
    store.record_turn_success(
        db, "s-res", "t1", provider_id="p1", leg_id="L1", cred_id="c1", key_fingerprint="fp1",
        turn_source="payload:user_turn", now=11.0,
    )
    s1 = store.get_turn_usage(db, "s-res", "t1", turn_source="payload:user_turn", history_turns=81, now=12.0)
    assert s1.session_prior_turns == 80
    assert s1.provider_used("p1", scope="session") == 81
    assert s1.provider_used("p1", scope="turn") == 1

    # 3) /compact drop (R=2, H=5) stays monotonic at 82
    store.record_turn_success(
        db, "s-res", "t2", provider_id="p1", leg_id="L1", cred_id="c1", key_fingerprint="fp1",
        turn_source="payload:user_turn", now=13.0,
    )
    s2 = store.get_turn_usage(db, "s-res", "t2", turn_source="payload:user_turn", history_turns=5, now=14.0)
    assert s2.provider_used("p1", scope="session") == 82
    assert s2.provider_used("p1", scope="turn") == 1

    # 4) Router-originated session failover to Leg B: ext_hwm=0, so Leg B is NOT falsely blocked
    for i in range(3):
        store.record_turn_success(
            db, "s-clean", f"t{i}", provider_id="pA", leg_id="LA", cred_id="cA", key_fingerprint="fpA",
            turn_source="payload:user_turn", now=20.0 + i,
        )
    s_fo = store.get_turn_usage(db, "s-clean", "t3", turn_source="payload:user_turn", history_turns=3, now=25.0)
    assert s_fo.session_prior_turns == 0
    assert s_fo.provider_used("pA", scope="session") == 3
    assert s_fo.provider_used("pB", scope="session") == 0
    assert s_fo.leg_used("LB", scope="session") == 0

    # 5) Restart hydration after immediate first-request 400 block (0 2xx rows)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, provider_id, leg_id, "
            "request_type, outcome_category, status_code, final_error_class, prior_session_turns) "
            "VALUES ('req-u-blk', 30.0, 's-u-blk', 't1', 'p1', 'L1', 'TEXT_TOOL', 'client_4xx', 400, 'turn_limit', 105)"
        )
    fresh = TurnUsageStore(max_entries=16, ttl_sec=3600.0)
    h = fresh.get_turn_usage(db, "s-u-blk", "t1", turn_source="payload:user_turn", now=35.0)
    assert h.session_prior_turns == 105
    assert h.provider_used("p1", scope="session") == 105
    assert h.provider_used("p1", scope="turn") == 0

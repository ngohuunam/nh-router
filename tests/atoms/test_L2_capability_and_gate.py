"""Tests for L2_domain/capability_and_gate."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.atoms.L1_persistence.repo_catalog_clients import (
    DEFAULT_LEG_CAPABILITIES,
    add_leg_credential,
    create_leg,
    create_provider,
    list_catalog,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L2_domain.capability_and_gate import (
    CAPABILITY_KEYS,
    DEFAULT_SHORT_COOLDOWN_WAIT_S,
    DEFAULT_TZ_OFFSET,
    GateDecision,
    GateResult,
    evaluate_leg_gate,
    has_usable_credential,
    is_paused_gate_reason,
    match_time_window,
    validate_time_windows,
    windows_overlap,
)
from app.atoms.L2_domain.request_classifier import profile_for_request_type


def _make_provider(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "prov-1",
        "status": "active",
        "billing_mode": "topup",
        "quota_exhausted_until": 0.0,
        "protocol_capabilities": {},
    }
    base.update(overrides)
    return base


def _make_leg(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "leg-1",
        "provider_id": "prov-1",
        "enabled": True,
        "capabilities": dict(DEFAULT_LEG_CAPABILITIES),
        "protocol_capabilities": {},
        "allow_context_up_to": 128000,
        "allow_output_up_to": 8192,
        "time_windows": [],
        "credentials": [{"id": "cred-1", "cred_type": "api_key", "status": "active", "cooldown_until": 0.0}],
    }
    base.update(overrides)
    return base


def test_step1_status_and_enabled() -> None:
    prof = profile_for_request_type("TEXT_TOOL")
    assert GateDecision is GateResult

    r_paused = evaluate_leg_gate(_make_leg(), _make_provider(status="paused"), prof, at_utc=1000.0)
    assert r_paused == GateResult(allowed=False, reason="Leg/Provider đang tạm dừng")

    r_disabled = evaluate_leg_gate(_make_leg(enabled=False), _make_provider(), prof, at_utc=1000.0)
    assert r_disabled.allowed is False
    assert r_disabled.reason == "Leg/Provider đang tạm dừng"

    r_none_prov = evaluate_leg_gate(_make_leg(), None, prof, at_utc=1000.0)
    assert r_none_prov.allowed is False
    assert r_none_prov.reason == "Leg/Provider đang tạm dừng"


def test_step2_subscription_quota_exhausted() -> None:
    prof = profile_for_request_type("TEXT_TOOL")
    r_block = evaluate_leg_gate(
        _make_leg(),
        _make_provider(billing_mode="subscription", quota_exhausted_until=2000.0),
        prof,
        at_utc=1000.0,
    )
    assert r_block.allowed is False
    assert r_block.reason == "Hết quota subscription tới ngày reset"

    r_exact = evaluate_leg_gate(
        _make_leg(),
        _make_provider(billing_mode="subscription", quota_exhausted_until=1000.0),
        prof,
        at_utc=1000.0,
    )
    assert r_exact.allowed is True

    r_topup = evaluate_leg_gate(
        _make_leg(),
        _make_provider(billing_mode="topup", quota_exhausted_until=9999.0),
        prof,
        at_utc=1000.0,
    )
    assert r_topup.allowed is True


def test_step3_usable_credentials() -> None:
    prof = profile_for_request_type("TEXT_TOOL")
    assert DEFAULT_SHORT_COOLDOWN_WAIT_S == 15.0

    r_empty = evaluate_leg_gate(_make_leg(credentials=[]), _make_provider(), prof, at_utc=1000.0)
    assert r_empty.allowed is False
    assert r_empty.reason == "Không có key/OAuth khả dụng"

    # Omitted credentials key also fails closed
    leg_no_creds = _make_leg()
    del leg_no_creds["credentials"]
    assert has_usable_credential(leg_no_creds, now_ts=1000.0) is False

    assert has_usable_credential(
        _make_leg(credentials=[{"id": "c1", "status": "dead"}, {"id": "c2", "status": "reauth_required"}]),
        now_ts=1000.0,
    ) is False

    # Cooldown expired or within short_cooldown_wait_s passes; beyond blocks
    assert has_usable_credential(
        _make_leg(credentials=[{"id": "c1", "status": "cooldown", "cooldown_until": 1000.0}]),
        now_ts=1000.0,
    ) is True
    assert has_usable_credential(
        _make_leg(credentials=[{"id": "c1", "status": "cooldown", "cooldown_until": 1015.0}]),
        now_ts=1000.0,
    ) is True
    assert has_usable_credential(
        _make_leg(credentials=[{"id": "c1", "status": "cooldown", "cooldown_until": 1015.001}]),
        now_ts=1000.0,
    ) is False

    # Mixed [dead, active] and oauth with oauth_expires_at == 0.0 pass
    assert has_usable_credential(
        _make_leg(
            credentials=[
                {"id": "c1", "status": "dead"},
                {"id": "c2", "cred_type": "oauth", "oauth_expires_at": 0.0, "status": "active"},
            ]
        ),
        now_ts=1000.0,
    ) is True


def test_step4_capabilities_and_protocol_isolation() -> None:
    assert CAPABILITY_KEYS == ("TEXT", "TOOL", "VISION", "IMAGE", "VIDEO")
    prof_vision_tool = profile_for_request_type("VISION", has_tool=True)

    # Default caps have VISION unsupported
    r_unsup = evaluate_leg_gate(_make_leg(), _make_provider(), prof_vision_tool, at_utc=1000.0)
    assert r_unsup.allowed is False
    assert r_unsup.reason == "VISION Block"

    # Missing key -> "Không có {cap}"
    caps_missing = {"TEXT": {"supported": True, "mode": "allow"}}
    r_missing = evaluate_leg_gate(
        _make_leg(capabilities=caps_missing),
        _make_provider(),
        profile_for_request_type("TEXT_TOOL", has_tool=True),
        at_utc=1000.0,
    )
    assert r_missing.allowed is False
    assert r_missing.reason == "Không có TOOL"

    # mode == "block" -> "{cap} Block"
    caps_blocked = {
        "TEXT": {"supported": True, "mode": "allow"},
        "TOOL": {"supported": True, "mode": "block"},
    }
    r_blk = evaluate_leg_gate(
        _make_leg(capabilities=caps_blocked),
        _make_provider(),
        profile_for_request_type("TEXT_TOOL", has_tool=True),
        at_utc=1000.0,
    )
    assert r_blk.allowed is False
    assert r_blk.reason == "TOOL Block"

    # Isolation: protocol_capabilities MUST NEVER affect the gate
    caps_allow_vision = {
        **DEFAULT_LEG_CAPABILITIES,
        "VISION": {"supported": True, "mode": "allow"},
    }
    r_isolated = evaluate_leg_gate(
        _make_leg(
            capabilities=caps_allow_vision,
            protocol_capabilities={"VISION": {"supported": False, "mode": "block"}, "max_images": 0},
        ),
        _make_provider(protocol_capabilities={"VISION": {"supported": False, "mode": "block"}}),
        prof_vision_tool,
        at_utc=1000.0,
    )
    assert r_isolated.allowed is True


def test_step5_and_step6_context_and_output_bounds() -> None:
    prof_exact_ctx = profile_for_request_type("TEXT_TOOL", estimated_context_tokens=1000)
    assert evaluate_leg_gate(_make_leg(allow_context_up_to=1000), _make_provider(), prof_exact_ctx, at_utc=1.0).allowed is True

    prof_over_ctx = profile_for_request_type("TEXT_TOOL", estimated_context_tokens=1001)
    r_ctx = evaluate_leg_gate(_make_leg(allow_context_up_to=1000), _make_provider(), prof_over_ctx, at_utc=1.0)
    assert r_ctx.allowed is False
    assert r_ctx.reason == "Context 1001 > 1000"
    m = re.search(r"(\d+)", r_ctx.reason)
    assert m is not None and int(m.group(1)) == 1001

    # Output bounds: None passes, 0 passes, == passes, +1 blocks
    assert evaluate_leg_gate(
        _make_leg(allow_output_up_to=100),
        _make_provider(),
        profile_for_request_type("TEXT_TOOL", requested_max_output=None),
        at_utc=1.0,
    ).allowed is True
    assert evaluate_leg_gate(
        _make_leg(allow_output_up_to=0),
        _make_provider(),
        profile_for_request_type("TEXT_TOOL", requested_max_output=0),
        at_utc=1.0,
    ).allowed is True
    assert evaluate_leg_gate(
        _make_leg(allow_output_up_to=100),
        _make_provider(),
        profile_for_request_type("TEXT_TOOL", requested_max_output=100),
        at_utc=1.0,
    ).allowed is True

    r_out = evaluate_leg_gate(
        _make_leg(allow_output_up_to=100),
        _make_provider(),
        profile_for_request_type("TEXT_TOOL", requested_max_output=101),
        at_utc=1.0,
    )
    assert r_out.allowed is False
    assert r_out.reason == "Max output 101 > 100"


def test_step7_time_windows_tz_fractional_and_overnight() -> None:
    assert DEFAULT_TZ_OFFSET == 7.0
    prof = profile_for_request_type("TEXT_TOOL")

    # Explicit tz_offset=0 (falsy-zero check!), daytime [8.5, 12.0)
    win_allow = [{"id": "w1", "label": "Peak", "start_hour": 8.5, "end_hour": 12, "tz_offset": 0, "modifier": 1.5, "mode": "allow"}]
    # 08:30 UTC matches [8.5, 12)
    r_in = evaluate_leg_gate(_make_leg(time_windows=win_allow), _make_provider(), prof, at_utc=datetime(2026, 11, 22, 8, 30, tzinfo=timezone.utc))
    assert r_in.allowed is True
    assert r_in.price_modifier == 1.5
    assert r_in.matched_window == "w1"
    assert r_in.matched_window_id == "w1"
    assert r_in.matched_window_label == "Peak"

    # 12:00 UTC is end-exclusive -> unmatched -> modifier 1.0
    r_end = evaluate_leg_gate(_make_leg(time_windows=win_allow), _make_provider(), prof, at_utc=datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc))
    assert r_end.allowed is True
    assert r_end.price_modifier == 1.0
    assert r_end.matched_window is None

    # Default tz_offset=7.0 when omitted, overnight [22, 6), block mode
    win_night = [{"id": "wn", "label": "Night", "start_hour": 22, "end_hour": 6, "modifier": 1.0, "mode": "block"}]
    # 15:30 UTC == 22:30 UTC+7 -> inside [22, 6)
    r_night = evaluate_leg_gate(_make_leg(time_windows=win_night), _make_provider(), prof, at_utc=datetime(2026, 11, 22, 15, 30))  # naive UTC
    assert r_night.allowed is False
    assert r_night.reason == "Khung giờ Night Block"

    # 23:00 UTC == 06:00 UTC+7 -> exclusive end -> allowed
    r_morning = evaluate_leg_gate(
        _make_leg(time_windows=win_night),
        _make_provider(),
        prof,
        at_utc=datetime(2026, 11, 23, 1, 0, tzinfo=timezone(timedelta(hours=2))),  # 23:00 UTC
    )
    assert r_morning.allowed is True

    # Negative tz_offset (-5.0): 04:00 UTC == 23:00 local -> matches [22, 6)
    matched = match_time_window(
        [{"id": "us", "label": "US-Night", "start_hour": 22, "end_hour": 6, "tz_offset": -5, "mode": "allow", "modifier": 0.5}],
        at_utc=datetime(2026, 11, 22, 4, 0, tzinfo=timezone.utc),
    )
    assert matched is not None and matched["id"] == "us"


def test_windows_overlap_and_validation() -> None:
    assert windows_overlap([{"start_hour": 9, "end_hour": 14}, {"start_hour": 13, "end_hour": 18}]) is True
    assert windows_overlap([{"start_hour": 8, "end_hour": 12}, {"start_hour": 12, "end_hour": 17}]) is False
    assert windows_overlap([{"start_hour": 22, "end_hour": 6}, {"start_hour": 23, "end_hour": 3}]) is True
    assert windows_overlap([{"start_hour": 22, "end_hour": 6}, {"start_hour": 5, "end_hour": 8}]) is True
    assert windows_overlap([{"start_hour": 22, "end_hour": 6}, {"start_hour": 6, "end_hour": 22}]) is False

    # Cross-timezone overlap: [22, 6) at +7 == [15, 23) UTC overlaps [16, 18) at +0
    assert windows_overlap(
        [
            {"start_hour": 22, "end_hour": 6, "tz_offset": 7},
            {"start_hour": 16, "end_hour": 18, "tz_offset": 0},
        ]
    ) is True

    assert validate_time_windows([{"start_hour": 22, "end_hour": 6, "tz_offset": 7, "mode": "allow", "modifier": 0.8}]) == []
    assert validate_time_windows([{"start_hour": 10, "end_hour": 10}]) != []
    assert validate_time_windows([{"start_hour": -1, "end_hour": 25, "mode": "weird", "modifier": -0.5, "tz_offset": 20}]) != []
    assert validate_time_windows([{"start_hour": True, "end_hour": 5}]) != []


def test_dual_input_parity_snapshot_vs_repo_dicts(tmp_path: Path) -> None:
    db_path = tmp_path / "gate.db"
    init_database(db_path)
    conn = sqlite3.connect(db_path)
    create_provider(
        conn,
        {
            "id": "p1",
            "name": "OpenAI",
            "prefix": "OAI",
            "base_url": "https://api.openai.com/v1",
            "protocol": "openai",
            "auth_mode": "api_key",
            "billing_mode": "topup",
        },
        now=100.0,
    )
    create_leg(
        conn,
        {
            "id": "OAI-1",
            "provider_id": "p1",
            "name": "GPT",
            "model_id": "gpt-5",
            "allow_context_up_to": 50000,
            "allow_output_up_to": 4096,
            "time_windows": [{"id": "w1", "label": "Day", "start_hour": 8, "end_hour": 18, "tz_offset": 7, "modifier": 1.25, "mode": "allow"}],
        },
        now=100.0,
    )
    add_leg_credential(conn, "OAI-1", {"label": "k1", "secret": "sk-test-1234567890"}, now=100.0)
    conn.commit()

    snap = rebuild_snapshot_from_db(conn)
    cat = list_catalog(conn)
    conn.close()

    snap_prov = snap.providers_by_id["p1"]
    snap_leg = snap.legs_by_id["OAI-1"]
    dict_prov = cat["providers"][0]
    dict_leg = cat["legs"][0]
    # Also test raw JSON-string fallback form (e.g. direct DB/payload dict)
    raw_json_leg = {
        **dict_leg,
        "capabilities_json": '{"TEXT":{"supported":true,"mode":"allow"},"TOOL":{"supported":true,"mode":"allow"}}',
        "time_windows_json": '[{"id":"w1","label":"Day","start_hour":8,"end_hour":18,"tz_offset":7,"modifier":1.25,"mode":"allow"}]',
    }
    del raw_json_leg["capabilities"]
    del raw_json_leg["time_windows"]

    prof = profile_for_request_type("TEXT_TOOL", has_tool=True, estimated_context_tokens=1000, requested_max_output=512)
    at = datetime(2026, 11, 22, 3, 0, tzinfo=timezone.utc)  # 10:00 UTC+7

    res_snap = evaluate_leg_gate(snap_leg, snap_prov, prof, at_utc=at)
    res_dict = evaluate_leg_gate(dict_leg, dict_prov, prof, at_utc=at)
    res_raw = evaluate_leg_gate(raw_json_leg, dict_prov, prof, at_utc=at)
    assert res_snap == res_dict == res_raw
    assert res_snap.allowed is True
    assert res_snap.price_modifier == 1.25
    assert res_snap.matched_window == "w1"


def test_non_finite_time_window_and_falsy_supported_zero_blocked() -> None:
    for bad_mod in (float("nan"), float("inf"), float("-inf"), "NaN"):
        errs = validate_time_windows([{"start_hour": 1, "end_hour": 2, "modifier": bad_mod}])
        assert errs, f"Expected error for modifier={bad_mod!r}"
    for bad_hr in (float("nan"), float("inf")):
        assert validate_time_windows([{"start_hour": bad_hr, "end_hour": 2}])
    assert validate_time_windows([{"start_hour": 1, "end_hour": 2, "tz_offset": float("nan")}])

    prof = profile_for_request_type("TEXT_TOOL")
    res_zero = evaluate_leg_gate(_make_leg(capabilities={"TEXT": {"supported": 0, "mode": "allow"}}), _make_provider(), prof, at_utc=1.0)
    assert res_zero.allowed is False
    assert "TEXT" in res_zero.reason


def test_turn_limit_gate_blocks_provider_leg_and_all_credentials_exhausted() -> None:
    from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot

    prof = profile_for_request_type("TEXT_TOOL")
    prov = _make_provider()
    leg = _make_leg(credentials=[
        {"id": "k1", "status": "active", "cooldown_until": 0.0, "key_fingerprint": "fp1", "allow_requests_per_turn": 3},
        {"id": "k2", "status": "active", "cooldown_until": 0.0, "key_fingerprint": "fp2", "allow_requests_per_turn": 3},
    ])
    tu_k1_hit = TurnUsageSnapshot(cred_counts={"k1": 3})
    assert evaluate_leg_gate(leg, prov, prof, at_utc=100.0, turn_usage=tu_k1_hit).allowed is True

    tu_all_keys = TurnUsageSnapshot(cred_counts={"k1": 3, "k2": 3})
    res_keys = evaluate_leg_gate(leg, prov, prof, at_utc=100.0, turn_usage=tu_all_keys)
    assert not res_keys.allowed and res_keys.reason == "Hết lượt prompt trên mọi key khả dụng"

    prov_lim = {**prov, "max_requests_per_turn": 20, "allow_requests_per_turn": 18}
    res_prov = evaluate_leg_gate(
        leg, prov_lim, prof, at_utc=100.0, turn_usage=TurnUsageSnapshot(provider_counts={prov["id"]: 18}),
    )
    assert not res_prov.allowed and "Provider" in res_prov.reason


def test_chain_enabled_false_blocks_at_gate_before_other_checks() -> None:
    prof = profile_for_request_type("TEXT_TOOL")
    res = evaluate_leg_gate(_make_leg(enabled=True), _make_provider(), prof, at_utc=100.0, chain_enabled=False)
    assert res.allowed is False
    assert res.reason == "Leg đang tắt trên dây này"


def test_mid_stream_burst_cooldown_skips_degraded_key_and_supports_snapshot_creds() -> None:
    from app.atoms.L1_persistence.snapshot_records import SnapshotCredential, SnapshotLeg
    from app.atoms.L2_domain.stream_health_guard import (
        clear_stream_health_state,
        record_mid_stream_failure,
        record_mid_stream_success,
    )

    clear_stream_health_state()
    try:
        prof = profile_for_request_type("TEXT_TOOL")
        prov = _make_provider()
        leg_single = _make_leg(id="XING-1", credentials=[{"id": "k1", "status": "active", "cooldown_until": 0.0}])
        for ts in (990.0, 995.0, 1000.0):
            record_mid_stream_failure("XING-1", "k1", now=ts)

        # 45s adaptive cooldown (> 15s short window) blocks single-key leg
        assert has_usable_credential(leg_single, now_ts=1005.0) is False
        res_blk = evaluate_leg_gate(leg_single, prov, prof, at_utc=1005.0)
        assert res_blk.allowed is False
        assert res_blk.reason == "Không có key/OAuth khả dụng"

        # Sibling healthy active key keeps leg usable
        leg_two = _make_leg(
            id="XING-1",
            credentials=[
                {"id": "k1", "status": "active", "cooldown_until": 0.0},
                {"id": "k2", "status": "active", "cooldown_until": 0.0},
            ],
        )
        assert has_usable_credential(leg_two, now_ts=1005.0) is True

        # Within <= 15s remaining (1045 - 1035 = 10s), key becomes usable again
        assert has_usable_credential(leg_single, now_ts=1035.0) is True

        # Verify SnapshotCredential (uses .cred_id, not .id) also honors RAM cooldown
        snap_cred = SnapshotCredential(
            cred_id="k1", leg_id="XING-1", cred_type="api_key", label="K1",
            secret_ciphertext="", masked_value="sk-***", key_fingerprint="fp1",
            key_generation=1, oauth_email="", oauth_refresh_ciphertext="",
            oauth_expires_at=0.0, status="active", cooldown_until=0.0, sort_order=0,
        )
        snap_leg = SnapshotLeg(
            id="XING-1", provider_id="prov-1", name="X", model_id="m", enabled=True,
            entity_revision=1, key_generation=1, capabilities=DEFAULT_LEG_CAPABILITIES,
            catalog_capabilities=DEFAULT_LEG_CAPABILITIES, protocol_capabilities={},
            max_context=128000, allow_context_up_to=128000, max_output=8192, allow_output_up_to=8192,
            time_windows=(), error_script_preset="standard", error_script={}, pricing={},
            credentials=(snap_cred,),
        )
        assert has_usable_credential(snap_leg, now_ts=1005.0) is False
        record_mid_stream_success("XING-1", "k1")
        assert has_usable_credential(snap_leg, now_ts=1005.0) is True
    finally:
        clear_stream_health_state()


def test_is_paused_gate_reason_distinguishes_paused_from_runtime_blocks() -> None:
    assert is_paused_gate_reason("Leg đang tắt trên dây này") is True
    assert is_paused_gate_reason("Leg/Provider đang tạm dừng") is True
    assert is_paused_gate_reason("VISION Block") is False
    assert is_paused_gate_reason("Hết lượt phiên Provider (104/105, xoay ở 104)") is False
    assert is_paused_gate_reason("Leg X không tồn tại") is False
    assert is_paused_gate_reason("") is False
    assert is_paused_gate_reason(None) is False


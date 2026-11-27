"""Unit tests for L2_domain/routing_overlay_view."""
from __future__ import annotations

from app.atoms.L2_domain.routing_overlay_view import (
    format_path_summary,
    iter_usable_credentials,
    overlay_draft_state,
    resolve_client,
    resolve_template,
)


def test_overlay_draft_state_and_resolve_by_id_or_name() -> None:
    catalog = {
        "providers": [{"id": "p1", "name": "P1", "status": "active", "billing_mode": "topup"}],
        "legs": [{"id": "L-1", "provider_id": "p1", "enabled": True, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}}],
    }
    draft_state = {
        "templates": [{"id": "tpl-1", "name": "FastRoute", "sort_order": 0, "leg_ids": ["L-1"]}],
        "leg_overrides": {"L-1": {"fields": {"enabled": False}}},
        "client_assignments": {"c-new": {"TEXT_TOOL": "tpl-1"}},
    }
    view = overlay_draft_state(draft_state, catalog, clients=[])
    assert view["legs_by_id"]["L-1"]["enabled"] is False
    assert resolve_client(view, "c-new") is not None
    assert resolve_template(view, "FastRoute") is not None


def test_iter_usable_credentials_and_format_path_summary() -> None:
    leg = {
        "credentials": [
            {"id": "k-dead", "status": "dead"},
            {"id": "k-short", "status": "cooldown", "cooldown_until": 105.0},
            {"id": "k-active", "status": "active"},
        ]
    }
    usable = iter_usable_credentials(leg, now_ts=100.0, short_cooldown_wait_s=15.0)
    assert [c["id"] for c in usable] == ["k-active", "k-short"]
    ps, pf = format_path_summary(["L-1", "L-2", "L-3", "L-4"])
    assert ps == "L-1 -> ... (+2 leg) -> L-4"
    assert pf == "L-1 -> L-2 -> L-3 -> L-4"


def test_m7_r2_bug10_overlay_strict_bool_and_int() -> None:
    import pytest

    from app.atoms.L2_domain.routing_overlay_view import SelectorValidationError

    catalog = {
        "providers": [{"id": "p1", "name": "P1", "status": "active", "billing_mode": "topup"}],
        "legs": [{"id": "L-1", "provider_id": "p1", "enabled": True, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}}],
    }
    view = overlay_draft_state({"templates": [], "leg_overrides": {"L-1": {"fields": {"enabled": "false"}}}}, catalog)
    assert view["legs_by_id"]["L-1"]["enabled"] is False
    for bad in ({"enabled": "maybe"}, {"allow_context_up_to": "bad"}, {"allow_output_up_to": True}, {"turn_limit_scope": "bad"}):
        with pytest.raises(SelectorValidationError):
            overlay_draft_state({"templates": [], "leg_overrides": {"L-1": {"fields": bad}}}, catalog)


def test_overlay_turn_limit_scope_and_candidate_decision_hook_defaults() -> None:
    from app.atoms.L2_domain.capability_and_gate import GateResult
    from app.atoms.L2_domain.routing_overlay_view import CandidateLegDecision

    catalog = {
        "providers": [{"id": "p1", "name": "P1", "status": "active", "billing_mode": "topup"}],
        "legs": [{"id": "L-1", "provider_id": "p1", "enabled": True, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}}],
    }
    view = overlay_draft_state({"templates": [], "leg_overrides": {"L-1": {"fields": {"turn_limit_scope": "session"}}}}, catalog)
    assert view["legs_by_id"]["L-1"]["turn_limit_scope"] == "session"

    dec = CandidateLegDecision(view["legs_by_id"]["L-1"], view["providers_by_id"]["p1"], GateResult(True, ""), None, ())
    assert dec.hook_ua_mode is None and dec.hook_user_agent is None and dict(dec.hook_headers) == {} and dec.hook_ids == ()


def test_iter_usable_credentials_combines_mid_stream_burst_cooldown() -> None:
    from app.atoms.L1_persistence.snapshot_records import SnapshotCredential
    from app.atoms.L2_domain.stream_health_guard import (
        clear_stream_health_state,
        record_mid_stream_failure,
        record_mid_stream_success,
    )

    clear_stream_health_state()
    try:
        # Trip 45s burst cooldown on k1 (1000 -> 1045) and 10s short cooldown on k3 (1000 -> 1010)
        for ts in (990.0, 995.0, 1000.0):
            record_mid_stream_failure("XING-1", "k1", now=ts)
            record_mid_stream_failure("XING-1", "k3", now=ts, cooldown_s=10.0)
        # Also trip 45s burst cooldown on a DB-expired cooldown key k-exp
        for ts in (990.0, 995.0, 1000.0):
            record_mid_stream_failure("XING-1", "k-exp", now=ts)

        leg = {
            "id": "XING-1",
            "credentials": [
                {"id": "k1", "status": "active", "cooldown_until": 0.0},
                {"id": "k-exp", "status": "cooldown", "cooldown_until": 900.0},
                {"id": "k3", "status": "active", "cooldown_until": 0.0},
                {"id": "k-db-short", "status": "cooldown", "cooldown_until": 1006.0},
                {"id": "k2", "status": "active", "cooldown_until": 0.0},
            ],
        }
        usable = iter_usable_credentials(leg, now_ts=1000.0, short_cooldown_wait_s=15.0)
        # k1 & k-exp skipped (45s > 15s); k2 active first; then short cooldown sorted: k-db-short (1006) < k3 (1010)
        assert [c["id"] for c in usable] == ["k2", "k-db-short", "k3"]

        # SnapshotCredential (.cred_id) parity
        sc1 = SnapshotCredential(
            cred_id="k1", leg_id="XING-1", cred_type="api_key", label="K1",
            secret_ciphertext="", masked_value="sk-***", key_fingerprint="fp1",
            key_generation=1, oauth_email="", oauth_refresh_ciphertext="",
            oauth_expires_at=0.0, status="active", cooldown_until=0.0, sort_order=0,
        )
        sc2 = SnapshotCredential(
            cred_id="k2", leg_id="XING-1", cred_type="api_key", label="K2",
            secret_ciphertext="", masked_value="sk-***", key_fingerprint="fp2",
            key_generation=1, oauth_email="", oauth_refresh_ciphertext="",
            oauth_expires_at=0.0, status="active", cooldown_until=0.0, sort_order=1,
        )
        usable_snap = iter_usable_credentials({"id": "XING-1", "credentials": (sc1, sc2)}, now_ts=1005.0)
        assert [c.cred_id for c in usable_snap] == ["k2"]

        record_mid_stream_success("XING-1", "k1")
        usable_after = iter_usable_credentials({"id": "XING-1", "credentials": (sc1, sc2)}, now_ts=1005.0)
        assert [c.cred_id for c in usable_after] == ["k1", "k2"]
    finally:
        clear_stream_health_state()


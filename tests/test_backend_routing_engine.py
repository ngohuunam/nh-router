"""Kiểm thử Wave 2: Classifier (BR-09), AND Gate (BI-07) & Error Script Runner (BR-10, BI-06)."""
from __future__ import annotations

from datetime import datetime, timezone

from app.core.classify_atoms.classify_request_type import classify_request
from app.core.error_atoms.classify_upstream_failure import classify_upstream_failure
from app.core.error_atoms.error_presets_and_validator import get_preset_script, validate_error_script
from app.core.error_atoms.execute_error_script_step import (
    ErrorRunnerState,
    decide_error_script_action,
)
from app.core.error_atoms.format_path_summary import format_leg_token, format_path_summary
from app.core.error_atoms.sanitize_secret_in_error import sanitize_error_message
from app.core.gate_atoms.evaluate_leg_and_gate import evaluate_leg_gate


def test_classifier_4_types_and_responses_max_output() -> None:
    p_text = classify_request("/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}], "tools": [{"name": "t"}]})
    assert p_text.request_type == "TEXT_TOOL" and p_text.required_capabilities == frozenset({"TEXT", "TOOL"})

    # Loại hiếm thắng: ảnh + tool -> VISION
    p_vis = classify_request(
        "/v1/responses",
        {
            "input": [{"role": "user", "content": [{"type": "input_image", "image_url": "https://x/a.png"}]}],
            "tools": [{"name": "t"}],
            "max_output_tokens": 16384,
        },
    )
    assert p_vis.request_type == "VISION"
    assert p_vis.required_capabilities == frozenset({"VISION", "TOOL"})
    assert p_vis.requested_max_output == 16384  # BR-09

    assert classify_request("/v1/images/generations", {}).request_type == "IMAGE"
    assert classify_request("/v1/videos/generations", {}).request_type == "VIDEO"


def test_gate_and_midnight_time_window() -> None:
    leg = {
        "enabled": True,
        "capabilities": {
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": False, "mode": "block"},
        },
        "allow_context_up_to": 100000,
        "allow_output_up_to": 8192,
        "time_windows": [
            {"id": "night", "label": "Đêm", "start_hour": 22, "end_hour": 6, "tz_offset": 7, "modifier": 0.9, "mode": "allow"},
            {"id": "peak", "label": "Cao điểm", "start_hour": 8, "end_hour": 12, "tz_offset": 7, "modifier": 2.0, "mode": "block"},
        ],
    }
    prov = {"status": "active", "billing_mode": "topup", "quota_exhausted_until": 0}
    creds = [{"id": "c1", "status": "active", "cooldown_until": 0}]
    prof = classify_request("/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}], "max_output_tokens": 4096})

    # 23h local -> khớp cửa sổ qua nửa đêm, giảm 10%
    dec_night = evaluate_leg_gate(leg, prov, prof, credentials=creds, at_utc=datetime(2026, 11, 20, 16, 0, tzinfo=timezone.utc), override_local_hour=23)
    assert dec_night.passed and dec_night.price_modifier == 0.9

    # 09h local -> bị Block khung giờ Cao điểm
    dec_peak = evaluate_leg_gate(leg, prov, prof, credentials=creds, override_local_hour=9)
    assert not dec_peak.passed and "Cao điểm Block" in dec_peak.reason

    # Quá max_output_tokens
    prof_big = classify_request("/v1/responses", {"messages": [], "max_output_tokens": 12000})
    dec_out = evaluate_leg_gate(leg, prov, prof_big, credentials=creds, override_local_hour=15)
    assert not dec_out.passed and "Max output" in dec_out.reason


def test_error_script_scope_cursor_and_path_summary() -> None:
    # BR-10: subscription 402/quota -> provider_quota, không giết key
    f_sub = classify_upstream_failure(402, '{"error":"insufficient_quota"}', billing_mode="subscription")
    assert f_sub.scope == "provider_quota"

    script = get_preset_script("persistent")
    errs, _ = validate_error_script(script)
    assert not errs

    runner = ErrorRunnerState(leg_attempts=1, total_attempts=1)
    d1 = decide_error_script_action(runner, script, classify_upstream_failure(502), "k1", ["k1", "k2"])
    assert d1.outcome == "retry_same_key"
    d2 = decide_error_script_action(runner, script, classify_upstream_failure(502), "k1", ["k1", "k2"])
    assert d2.outcome == "retry_same_key"
    d3 = decide_error_script_action(runner, script, classify_upstream_failure(502), "k1", ["k1", "k2"])
    assert d3.outcome == "switch_next_key" and d3.next_key_id == "k2" and runner.key_retry_count == 0

    # stream_started=True ép stop
    d_stream = decide_error_script_action(runner, script, classify_upstream_failure(500, stream_started=True), "k2", ["k2"], stream_started=True)
    assert d_stream.outcome == "stop"

    assert "[REDACTED]" in sanitize_error_message("Unauthorized Bearer sk-secret-1234567890", ["sk-secret-1234567890"])
    summary, full = format_path_summary([
        format_leg_token("A-1", "error", "5xx"),
        format_leg_token("A-2", "gate_blocked", "TEXT Block"),
        format_leg_token("B-1", "error", "429"),
        format_leg_token("C-1", "success"),
    ])
    assert "… (+2 leg)" in summary and "A-2 ⛔ cổng: TEXT Block" in full

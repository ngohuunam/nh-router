"""Unit tests for L2_domain/error_script_rules."""
from __future__ import annotations

import pytest

from app.atoms.L2_domain.error_script_rules import (
    ErrorScriptValidationError,
    _norm_step,
    normalize_error_script,
    validate_error_script,
)


def test_normalize_error_script_cli_list_and_presets() -> None:
    norm = normalize_error_script([{"on": "429", "action": "cooldown_key", "seconds": 30, "then": "next_leg"}], preset="standard")
    assert norm["429"] == [{"action": "cooldown_key", "seconds": 30}, {"action": "next_leg"}]
    norm_str = normalize_error_script({"429": ["cooldown_key(30s)", "next_leg"]}, preset="standard")
    assert norm_str["429"] == [{"action": "cooldown_key", "seconds": 30.0}, {"action": "next_leg"}]
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script([], preset="custom")


def test_validate_error_script_catches_bad_terminal_and_warns_stream_retry() -> None:
    errs, _ = validate_error_script({"5xx": [{"action": "mark_key_dead"}]})
    assert any("mark_key_dead" in e for e in errs)
    _, warns = validate_error_script(normalize_error_script({"stream_error": ["retry(1)", "stop"]}))
    assert len(warns) == 1


def test_rem05_norm_step_rejects_non_finite_and_invalid_cooldown_seconds() -> None:
    for bad in (float("nan"), float("inf"), float("-inf"), 10**400, -(10**400), 0, -1, -0.5, True, "15"):
        with pytest.raises(ErrorScriptValidationError):
            _norm_step({"action": "cooldown_key", "seconds": bad})
        with pytest.raises(ErrorScriptValidationError):
            normalize_error_script(
                {"5xx": [{"action": "cooldown_key", "seconds": bad}, {"action": "next_leg"}]},
                preset="custom",
                fill_missing=False,
            )
    with pytest.raises(ErrorScriptValidationError):
        _norm_step("cooldown_key(" + "9" * 400 + "s)")
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script(
            '{"429": [{"action": "cooldown_key", "seconds": ' + ("9" * 400) + '}, {"action": "next_leg"}]}',
            preset="custom",
            fill_missing=False,
        )
    errs, _ = validate_error_script({"5xx": [{"action": "cooldown_key", "seconds": 10**400}, {"action": "next_leg"}]})
    assert errs
    errs_inf, _ = validate_error_script({"5xx": [{"action": "cooldown_key", "seconds": float("inf")}, {"action": "next_leg"}]})
    assert errs_inf
    res_int = _norm_step({"action": "cooldown_key", "seconds": 15})
    assert res_int == {"action": "cooldown_key", "seconds": 15} and type(res_int["seconds"]) is int
    assert _norm_step({"action": "cooldown_key", "seconds": 0.5}) == {"action": "cooldown_key", "seconds": 0.5}


def test_turn_limit_class_return_400_alias_and_legacy_6_class_compat() -> None:
    from app.atoms.L2_domain.error_script_rules import ERROR_CLASSES, PRESET_SCRIPTS

    assert "turn_limit" in ERROR_CLASSES and len(ERROR_CLASSES) == 7
    for p_name in ("standard", "persistent", "fail_fast"):
        assert PRESET_SCRIPTS[p_name]["turn_limit"] == [{"action": "next_leg"}]

    norm_alias = normalize_error_script({"turn_limit": [{"action": "return_400"}]}, preset="standard")
    assert norm_alias["turn_limit"] == [{"action": "stop"}]
    assert normalize_error_script({"turn_limit": ["return_400"]}, preset="standard")["turn_limit"] == [{"action": "stop"}]
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script({"4xx": [{"action": "return_400"}]}, preset="standard")

    legacy_6 = {c: [{"action": "next_leg"}] for c in ("5xx", "429", "4xx", "timeout", "stream_error", "key_exhausted")}
    assert validate_error_script(legacy_6)[0] == []
    assert normalize_error_script(legacy_6, preset="custom")["turn_limit"] == [{"action": "next_leg"}]

    norm_empty = normalize_error_script({"turn_limit": []}, preset="standard")
    assert norm_empty["turn_limit"] == []
    assert validate_error_script(norm_empty)[0] != []
    for bad_act in ("retry", "cooldown_key", "mark_key_dead", "next_key"):
        assert validate_error_script({**legacy_6, "turn_limit": [{"action": bad_act}]})[0] != []

"""Unit tests for L2_domain/error_script_rules."""
from __future__ import annotations

import pytest

from app.atoms.L2_domain.error_script_rules import (
    ErrorScriptValidationError,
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

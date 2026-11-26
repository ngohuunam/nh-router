"""Unit tests for L2_domain/turn_limit_validator."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.atoms.L2_domain.turn_limit_validator import (
    error_script_stops_on_turn_limit,
    has_active_turn_limit_ceiling,
    require_leg_turn_limit_script_valid,
    validate_leg_turn_limit_script,
)


def test_error_script_stops_on_turn_limit_parses_dict_json_and_return_400() -> None:
    assert error_script_stops_on_turn_limit({"turn_limit": [{"action": "stop"}]}) is True
    assert error_script_stops_on_turn_limit({"turn_limit": [{"action": "return_400"}]}) is True
    assert error_script_stops_on_turn_limit({"turn_limit": ["return_400"]}) is True
    assert error_script_stops_on_turn_limit('{"turn_limit": [{"action": "stop"}]}') is True
    assert error_script_stops_on_turn_limit({"turn_limit": [{"action": "next_leg"}]}) is False
    assert error_script_stops_on_turn_limit({}) is False
    assert error_script_stops_on_turn_limit(None) is False
    assert error_script_stops_on_turn_limit("{bad json") is False


def test_has_active_turn_limit_ceiling_checks_leg_provider_and_credentials() -> None:
    assert has_active_turn_limit_ceiling({"id": "L1"}, {"id": "p1"}, [{"id": "c1"}]) is False
    assert has_active_turn_limit_ceiling({"max_requests_per_turn": 0}, {"max_requests_per_turn": False}) is False
    assert has_active_turn_limit_ceiling({"max_requests_per_turn": 5}, None) is True
    assert has_active_turn_limit_ceiling({}, {"max_requests_per_turn": 4}) is True
    assert has_active_turn_limit_ceiling({"credentials": [{"max_requests_per_turn": 3}]}, {}) is True
    assert has_active_turn_limit_ceiling(
        SimpleNamespace(max_requests_per_turn=None, credentials=()),
        SimpleNamespace(max_requests_per_turn=None),
        [SimpleNamespace(max_requests_per_turn=2)],
    ) is True


def test_validate_and_require_leg_turn_limit_script_enforces_active_ceiling() -> None:
    es_stop = {"turn_limit": [{"action": "stop"}]}
    es_next = {"turn_limit": [{"action": "next_leg"}]}
    assert validate_leg_turn_limit_script({"id": "L1"}, {}, es_next) == []

    errs = validate_leg_turn_limit_script({"id": "L1"}, {}, es_stop)
    assert len(errs) == 1 and "L1" in errs[0] and "stop/400" in errs[0]
    with pytest.raises(ValueError, match="stop/400"):
        require_leg_turn_limit_script_valid({"id": "L1"}, {}, es_stop)

    require_leg_turn_limit_script_valid({"id": "L1", "error_script": es_stop}, {"max_requests_per_turn": 3})
    require_leg_turn_limit_script_valid({"id": "L1", "credentials": [{"max_requests_per_turn": 3}]}, {}, es_stop)

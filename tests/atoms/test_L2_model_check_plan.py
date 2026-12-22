"""Unit tests for L2_domain/model_check_plan."""
from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from app.atoms.L2_domain.model_check_plan import plan_model_check


def _snapshot() -> dict:
    return {
        "providers_by_id": {"p": {"id": "p", "protocol": "openai", "status": "active", "extra": {}}},
        "legs_by_id": {
            "A": {"id": "A", "provider_id": "p", "model_id": "old-model", "enabled": True,
                  "entity_revision": 4, "credentials": [{"id": "c", "status": "active", "sort_order": 0,
                  "key_generation": 8, "secret_ciphertext": "DO-NOT-COPY"}]},
            "B": {"id": "B", "provider_id": "p", "model_id": "live-model", "enabled": True,
                  "entity_revision": 9, "credentials": [{"id": "b-key", "status": "active", "sort_order": 0,
                  "key_generation": 2, "secret_ciphertext": "SECRET-B"}]},
        },
        "templates_by_id": {"root": {"id": "root", "items": [
            {"type": "hook", "id": "h1", "hook_type": "set_headers", "headers": {"X-Mode": "root"}},
            {"type": "leg", "leg_id": "A"},
            {"type": "template", "template_id": "sub"},
            {"type": "leg", "leg_id": "B"},
        ]}, "sub": {"id": "sub", "items": [
            {"type": "hook", "id": "h2", "hook_type": "override_ua", "user_agent": "Check/1"},
            {"type": "leg", "leg_id": "B"},
        ]}},
    }


def test_draft_leg_plan_uses_effective_model_and_keeps_source_revision():
    snapshot = _snapshot()
    snapshot["legs_by_id"]["B"]["model_id"] = "draft-model"
    plan = plan_model_check(snapshot, scope="leg_model", target_id="B", source="draft",
                            revision=12, draft_id="draft-1", now_ts=100)
    assert plan.source == "draft" and plan.revision == 12 and plan.draft_id == "draft-1"
    assert plan.targets[0].model_id == "draft-model"
    assert plan.targets[0].leg_revision == 9
    assert plan.targets[0].credential_id == "b-key"
    assert snapshot["legs_by_id"]["B"]["model_id"] == "draft-model"
    assert "SECRET-B" not in repr(plan) and "secret_ciphertext" not in repr(plan)


def test_chain_keeps_duplicate_occurrences_order_hooks_and_never_lists_models():
    plan = plan_model_check(_snapshot(), scope="chain", target_id="root", source="live",
                            revision=31, now_ts=100)
    assert [item.leg_id for item in plan.targets] == ["A", "B", "B"]
    assert [item.model_id for item in plan.targets] == ["old-model", "live-model", "live-model"]
    assert plan.targets[0].hook_context.hook_ids == ("h1",)
    assert plan.targets[1].hook_context.hook_ids == ("h1", "h2")
    assert plan.targets[2].hook_context.hook_ids == ("h1", "h2")
    assert len({item.occurrence_path for item in plan.targets}) == 3
    assert plan.targets[0].occurrence_path == ("root", "item:1")
    assert plan.targets[1].occurrence_path == ("root", "item:2", "template:sub", "item:1")
    assert plan.targets[2].occurrence_path == ("root", "item:3")
    assert not plan.blocked and not plan.errors


def test_chain_over_200_occurrences_is_blocked_without_truncation():
    snapshot = _snapshot()
    snapshot["templates_by_id"]["root"] = {
        "id": "root", "items": [{"type": "leg", "leg_id": "A"}] * 201,
    }
    plan = plan_model_check(snapshot, scope="chain", target_id="root", source="live",
                            revision=31, now_ts=100)
    assert plan.blocked and plan.targets == ()
    assert "200" in plan.errors[0]


@pytest.mark.parametrize("bad_items", [
    [{"type": "template", "template_id": "missing"}],
    [{"type": "template", "template_id": "sub"}],
    [{"type": "leg", "leg_id": "not-there"}],
    [{"type": "wat"}],
])
def test_structural_chain_errors_block_whole_plan(bad_items):
    snapshot = _snapshot()
    snapshot["templates_by_id"] = {"root": {"id": "root", "items": bad_items},
                                   "sub": {"id": "sub", "items": [{"type": "template", "template_id": "root"}]}}
    plan = plan_model_check(snapshot, scope="chain", target_id="root", source="live", revision=5, now_ts=100)
    assert plan.blocked and plan.errors and plan.targets == ()


def test_disabled_and_ineligible_credentials_are_skipped_without_rotation():
    snapshot = _snapshot()
    snapshot["legs_by_id"]["B"]["credentials"] = [
        {"id": "dead", "status": "dead", "sort_order": 0, "secret_ciphertext": "x"},
        {"id": "cool", "status": "cooldown", "cooldown_until": 0, "sort_order": 1},
    ]
    snapshot["legs_by_id"]["B"]["enabled"] = False
    skipped = plan_model_check(snapshot, scope="leg_model", target_id="B", source="live", revision=2, now_ts=100)
    assert skipped.targets[0].status == "skipped"
    assert skipped.targets[0].skip_reason == "leg_disabled"
    enabled = plan_model_check(snapshot, scope="leg_model", target_id="B", source="live", revision=2,
                               include_disabled=True, now_ts=100)
    assert enabled.targets[0].status == "skipped"
    assert enabled.targets[0].skip_reason == "no_eligible_credential"
    assert enabled.targets[0].credential_id is None


def test_credential_cooldown_is_respected_and_next_eligible_key_is_selected():
    snapshot = _snapshot()
    snapshot["legs_by_id"]["B"]["credentials"] = [
        {"id": "first", "status": "active", "sort_order": 0, "cooldown_until": 101},
        {"id": "second", "status": "active", "sort_order": 1},
    ]
    plan = plan_model_check(snapshot, scope="leg_model", target_id="B", source="live", revision=2, now_ts=100)
    assert plan.targets[0].status == "queued"
    assert plan.targets[0].credential_id == "second"


def test_runtime_mid_stream_cooldown_is_an_explicit_pure_input():
    snapshot = _snapshot()
    plan = plan_model_check(
        snapshot, scope="leg_model", target_id="B", source="live", revision=2, now_ts=100,
        mid_stream_cooldowns={("B", "b-key"): 101},
    )
    assert plan.targets[0].status == "skipped"
    assert plan.targets[0].skip_reason == "no_eligible_credential"


def test_auth_optional_must_be_explicit_and_oauth_expiry_is_not_usable():
    snapshot = _snapshot()
    leg = snapshot["legs_by_id"]["B"]
    leg["credentials"] = [{"id": "oauth", "status": "active", "cred_type": "oauth", "oauth_expires_at": 99}]
    noauth = plan_model_check(snapshot, scope="leg_model", target_id="B", source="live", revision=1, now_ts=100)
    assert noauth.targets[0].skip_reason == "reauth_required"
    snapshot["providers_by_id"]["p"]["extra"]["auth_optional"] = True
    noauth = plan_model_check(snapshot, scope="leg_model", target_id="B", source="live", revision=1, now_ts=100)
    assert noauth.targets[0].status == "skipped"
    assert noauth.targets[0].skip_reason == "reauth_required"
    leg["credentials"] = []
    allowed = plan_model_check(snapshot, scope="leg_model", target_id="B", source="live", revision=1, now_ts=100)
    assert allowed.targets[0].status == "queued" and allowed.targets[0].credential_id is None


def test_plan_and_target_are_immutable_and_invalid_source_is_rejected():
    snapshot = _snapshot()
    snapshot["templates_by_id"]["root"]["items"].insert(2, {
        "type": "hook", "id": "lock", "hook_type": "time_lock", "windows": [],
    })
    plan = plan_model_check(snapshot, scope="chain", target_id="root", source="live", revision=3, now_ts=100)
    with pytest.raises(FrozenInstanceError):
        plan.targets[0].model_id = "changed"
    with pytest.raises(TypeError):
        plan.targets[0].hook_context.headers["X-Mode"] = "changed"
    with pytest.raises(TypeError):
        plan.targets[1].hook_context.time_locks[0]["enabled"] = False
    with pytest.raises(ValueError):
        plan_model_check(_snapshot(), scope="chain", target_id="root", source="draft", revision=3, now_ts=100)

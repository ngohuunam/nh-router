"""[ATOM] core/error_atoms/execute_error_script_step — Máy trạng thái kịch bản lỗi từng leg (BI-06).
CLI: internal (via routing_engine & simulate) | Tool: none | Spec: BACKEND-PLAN.md §5.4 (BI-06)
Tx: none | Inputs: (ErrorRunnerState, error_script, failure_info) -> Outputs: ErrorDecision"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.error_atoms.classify_upstream_failure import FailureInfo

MAX_ATTEMPTS_PER_LEG = 6
MAX_TOTAL_ATTEMPTS = 24


@dataclass
class ErrorRunnerState:
    """Trạng thái con trỏ kịch bản lỗi trong một leg."""

    leg_attempts: int = 0
    total_attempts: int = 0
    key_retry_count: int = 0
    tried_key_ids: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class ErrorDecision:
    """Quyết định hành động sau một lần gọi leg thất bại."""

    outcome: str                 # retry_same_key | switch_next_key | next_leg | stop
    next_key_id: str | None = None
    cooldown_seconds: int = 0
    mark_key_dead: bool = False
    mark_provider_quota_exhausted: bool = False
    script_action_label: str = ""


def decide_error_script_action(
    state: ErrorRunnerState,
    error_script: dict[str, list[dict[str, Any]]],
    failure: FailureInfo,
    current_key_id: str,
    available_key_ids: list[str],
    stream_started: bool = False,
) -> ErrorDecision:
    """Thực thi con trỏ kịch bản lỗi của leg và trả về quyết định bước kế tiếp (BI-06)."""
    if stream_started:
        return ErrorDecision(outcome="stop", script_action_label="stream_error → Dừng")

    if failure.scope == "provider_quota":
        return ErrorDecision(
            outcome="next_leg",
            mark_provider_quota_exhausted=True,
            script_action_label="Hết quota subscription → Leg kế",
        )

    if state.total_attempts >= MAX_TOTAL_ATTEMPTS or state.leg_attempts >= MAX_ATTEMPTS_PER_LEG:
        return ErrorDecision(outcome="next_leg", script_action_label="Chạm trần attempt → Leg kế")

    steps = error_script.get(failure.error_class) or [{"action": "stop"}]
    cooldown_s = 0
    mark_dead = False
    labels: list[str] = []

    for step in steps:
        act = str(step.get("action") or "stop")
        if act == "retry":
            times = max(0, int(step.get("times", 1)))
            if state.key_retry_count < times:
                state.key_retry_count += 1
                labels.append(f"Thử lại ×{state.key_retry_count}")
                return ErrorDecision(
                    outcome="retry_same_key",
                    cooldown_seconds=cooldown_s,
                    mark_key_dead=mark_dead,
                    script_action_label=f"{failure.error_class} → " + " → ".join(labels),
                )
        elif act == "cooldown_key":
            cooldown_s = max(1, int(step.get("seconds", 15)))
            labels.append(f"Cooldown {cooldown_s}s")
        elif act == "mark_key_dead":
            mark_dead = True
            labels.append("Đánh dấu key chết")
        elif act == "next_key":
            state.tried_key_ids.add(current_key_id)
            next_candidates = [kid for kid in available_key_ids if kid not in state.tried_key_ids]
            if next_candidates:
                state.key_retry_count = 0
                labels.append("Key kế")
                return ErrorDecision(
                    outcome="switch_next_key",
                    next_key_id=next_candidates[0],
                    cooldown_seconds=cooldown_s,
                    mark_key_dead=mark_dead,
                    script_action_label=f"{failure.error_class} → " + " → ".join(labels),
                )
            labels.append("Hết key")
        elif act == "next_leg":
            labels.append("Leg kế")
            return ErrorDecision(
                outcome="next_leg",
                cooldown_seconds=cooldown_s,
                mark_key_dead=mark_dead,
                script_action_label=f"{failure.error_class} → " + " → ".join(labels),
            )
        elif act == "stop":
            labels.append("Dừng")
            return ErrorDecision(
                outcome="stop",
                cooldown_seconds=cooldown_s,
                mark_key_dead=mark_dead,
                script_action_label=f"{failure.error_class} → " + " → ".join(labels),
            )

    return ErrorDecision(
        outcome="stop",
        cooldown_seconds=cooldown_s,
        mark_key_dead=mark_dead,
        script_action_label=f"{failure.error_class} → Dừng",
    )

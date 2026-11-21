"""[ATOM] Đánh giá lỗi HTTP/Exception upstream qua Error Script 6 lớp và cập nhật trạng thái key.
CLI: nhctl draft simulate --json | Tool: N/A | Spec: BACKEND-PLAN.md §7.3
Tx: owner | Inputs: status_code, error_text, leg, provider, cred, state -> Outputs: (FailureInfo, ErrorDecision, clean_msg)
"""

from __future__ import annotations

import time
from typing import Any

from app.core.error_atoms.classify_upstream_failure import FailureInfo, classify_upstream_failure
from app.core.error_atoms.execute_error_script_step import (
    ErrorDecision,
    ErrorRunnerState,
    decide_error_script_action,
)
from app.core.error_atoms.sanitize_secret_in_error import sanitize_error_message
from app.db.db_atoms.repo_legs_and_credentials import get_credential, update_credential_status
from app.db.storage import StorageManager


def evaluate_and_record_upstream_error(
    storage: StorageManager,
    *,
    status_code: int | None,
    error_text: str,
    leg: dict[str, Any],
    provider: dict[str, Any],
    cred_id: str,
    available_key_ids: list[str],
    runner_state: ErrorRunnerState,
    is_timeout: bool = False,
    stream_started: bool = False,
) -> tuple[FailureInfo, ErrorDecision, str]:
    """Phân loại lỗi 6 lớp, chạy error_script và cập nhật cooldown/exhausted cho credential."""
    runner_state.leg_attempts += 1
    runner_state.total_attempts += 1
    failure = classify_upstream_failure(
        status_code=status_code,
        body_text=error_text,
        is_timeout=is_timeout,
        stream_started=stream_started,
        billing_mode=str(provider.get("billing_mode") or "topup"),
    )
    script = leg.get("error_script") or {}
    decision = decide_error_script_action(
        state=runner_state,
        error_script=script if isinstance(script, dict) else {},
        failure=failure,
        current_key_id=cred_id,
        available_key_ids=available_key_ids,
        stream_started=stream_started,
    )

    clean_msg = sanitize_error_message(error_text[:240])
    if cred_id and (decision.mark_key_dead or decision.cooldown_seconds > 0):
        with storage.transaction() as conn:
            cred = get_credential(conn, cred_id)
            if cred is not None:
                gen = int(cred.get("key_generation") or 1)
                if decision.mark_key_dead:
                    new_st = "invalid" if failure.is_oauth_auth_fail else "exhausted"
                    update_credential_status(conn, cred_id, gen, new_st, 0.0, clean_msg)
                elif decision.cooldown_seconds > 0:
                    until = time.time() + float(decision.cooldown_seconds)
                    update_credential_status(conn, cred_id, gen, "cooldown", until, clean_msg)

    return failure, decision, clean_msg

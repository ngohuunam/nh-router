"""[ATOM] core/error_atoms/classify_upstream_failure — Phân loại lỗi upstream exhaustive (BR-10, B28/BUG-01).
CLI: internal (via routing_engine) | Tool: none | Spec: BACKEND-PLAN.md §5.4 (BR-10)
Tx: none | Inputs: (status_code, body_text, exc, stream_started, billing_mode) -> Outputs: FailureInfo"""
from __future__ import annotations

from dataclasses import dataclass

_INSUFFICIENT_FUNDS_MARKERS = (
    "insufficient_balance", "insufficient balance",
    "insufficient_funds", "insufficient funds",
    "insufficient_quota", "payment_required", "payment required",
    "balance is not enough", "not enough balance",
    "quota exceeded", "số dư đã hết", "so du da het",
    "余额不足", "余额已用尽",
)


@dataclass(frozen=True)
class FailureInfo:
    """Kết quả phân loại lỗi upstream."""

    error_class: str          # 5xx | 429 | timeout | stream_error | key_exhausted | 4xx
    scope: str                # leg_key | provider_quota | client_4xx | upstream
    is_oauth_auth_fail: bool = False


def is_insufficient_funds_text(body_text: str) -> bool:
    """Nhận diện lỗi hết tiền / hết quota từ body upstream (B28 / BUG-01)."""
    lowered = (body_text or "").lower()
    return any(marker in lowered for marker in _INSUFFICIENT_FUNDS_MARKERS)


def classify_upstream_failure(
    status_code: int | None,
    body_text: str = "",
    is_timeout: bool = False,
    stream_started: bool = False,
    billing_mode: str = "topup",
    cred_type: str = "api_key",
) -> FailureInfo:
    """Phân loại lỗi upstream theo thứ tự chuẩn (BR-10)."""
    if stream_started:
        return FailureInfo(error_class="stream_error", scope="upstream")
    if is_timeout:
        return FailureInfo(error_class="timeout", scope="upstream")

    code = int(status_code or 502)
    if code == 402 or (code in (401, 403) and is_insufficient_funds_text(body_text)):
        if billing_mode == "subscription":
            return FailureInfo(error_class="key_exhausted", scope="provider_quota")
        return FailureInfo(error_class="key_exhausted", scope="leg_key")

    if code in (401, 403):
        return FailureInfo(
            error_class="key_exhausted",
            scope="leg_key",
            is_oauth_auth_fail=(cred_type == "oauth"),
        )
    if code == 429:
        if billing_mode == "subscription" and is_insufficient_funds_text(body_text):
            return FailureInfo(error_class="key_exhausted", scope="provider_quota")
        return FailureInfo(error_class="429", scope="leg_key")
    if 400 <= code < 500:
        return FailureInfo(error_class="4xx", scope="client_4xx")
    return FailureInfo(error_class="5xx", scope="upstream")

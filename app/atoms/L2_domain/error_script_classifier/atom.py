"""[ATOM] L2_domain/error_script_classifier — Upstream failure classification, redaction, and mutation persistence
Layer: L2_domain
CLI: none | Tool: none
Tx: owner | Inputs: failure metadata, ErrorScriptDecision, DbPath -> Outputs: FailureClassification, str, int
"""
from __future__ import annotations

import calendar
import time
from collections.abc import Iterable, Mapping, Sequence
from contextlib import suppress
from datetime import datetime, timezone
from typing import Any

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L1_persistence.repo_catalog_clients import CatalogNotFoundError, update_credential_status, update_provider
from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction, transaction
from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE
from app.atoms.L2_domain.error_script_custom_rules import reset_cred_failures
from app.atoms.L2_domain.error_script_evidence import classify_evidence, legacy_pool_mismatch
from app.atoms.L2_domain.error_script_rules import (
    ErrorScriptDecision,
    FailureClassification,
)
from app.atoms.L2_domain.stream_health_guard import is_upstream_relay_pool_error
from app.atoms.L2_domain.turn_limit_policy import is_turn_limit_error

_FUNDS_MARKERS = (
    "insufficient_balance",
    "insufficient balance",
    "insufficient_funds",
    "insufficient funds",
    "insufficient_quota",
    "payment_required",
    "payment required",
    "balance is not enough",
    "not enough balance",
    "quota exceeded",
    "số dư đã hết",
    "so du da het",
    "余额不足",
    "余额已用尽",
)


_QUOTA_429_MARKERS = ("insufficient_quota", "insufficient_balance", "payment_required")


def is_insufficient_funds(body_text: str) -> bool:
    low = (body_text or "").lower()
    return any(m in low for m in _FUNDS_MARKERS)


def next_reset_ts(reset_day: int, *, now: float | None = None) -> float:
    now_dt = datetime.fromtimestamp(time.time() if now is None else float(now), tz=timezone.utc)
    try:
        day = max(1, min(31, int(reset_day or 1)))
    except (TypeError, ValueError):
        day = 1
    y, m = now_dt.year, now_dt.month
    cand = datetime(y, m, min(day, calendar.monthrange(y, m)[1]), 0, 0, 0, tzinfo=timezone.utc)
    if cand <= now_dt:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        cand = datetime(y, m, min(day, calendar.monthrange(y, m)[1]), 0, 0, 0, tzinfo=timezone.utc)
    return cand.timestamp()


def classify_upstream_failure(
    *,
    status_code: int | None = None,
    body_text: str = "",
    exc: BaseException | None = None,
    stream_started: bool = False,
    is_timeout: bool = False,
    billing_mode: str = "topup",
    reset_day: int = 1,
    is_oauth: bool = False,
    turn_limit_patterns: Sequence[str] = (),
    turn_limit_force_next_leg: bool = False,
    sse_terminal: bool = False,
    terminal_error: Mapping[str, Any] | None = None, now: float | None = None,
) -> FailureClassification:
    code = 0 if status_code is None else int(status_code)
    if stream_started:
        return FailureClassification("stream_error", "stream_error", code, force_stop=True, reason="stream interrupted")
    terminal = terminal_error if sse_terminal else None
    if sse_terminal and terminal is None:
        terminal = getattr(exc, 'terminal_error', None)
    is_to_exc = exc is not None and (
        isinstance(exc, TimeoutError) or any("Timeout" in c.__name__ for c in type(exc).__mro__)
    )
    if (is_timeout or is_to_exc) and not 400 <= code < 500:
        return FailureClassification("timeout", "timeout", code, reason="upstream timeout")
    if is_turn_limit_error(code, body_text, turn_limit_patterns, sse_terminal=sse_terminal,
                           terminal_error=terminal):
        return FailureClassification(
            "turn_limit", "turn_limit_reached", code,
            force_next_leg=bool(turn_limit_force_next_leg),
            reason="prompt turn limit reached upstream",
        )
    if code == 403 and "client_not_allowed" in (body_text or "").lower():
        return FailureClassification(
            "4xx", "client_not_allowed", 403, is_client_4xx=False, force_next_leg=True,
            reason="HTTP 403 client_not_allowed (non-credential policy)",
        )
    if code == 402 or code in (401, 403):
        funds = code == 402 or is_insufficient_funds(body_text)
        if str(billing_mode).lower() == "subscription" and funds:
            return FailureClassification(
                "key_exhausted",
                "provider_quota_exhausted",
                code,
                quota_exhausted_until=next_reset_ts(reset_day, now=now),
                force_next_leg=True,
                reason="subscription quota exhausted",
            )
        if funds:
            return FailureClassification("key_exhausted", "key_exhausted", code, reason="insufficient funds / 402")
        return FailureClassification(
            "key_exhausted",
            "credential_failure",
            code,
            is_oauth=bool(is_oauth),
            reason=f"HTTP {code} auth failure",
        )
    if code == 429 and any(m in (body_text or "").lower() for m in _QUOTA_429_MARKERS):
        if str(billing_mode).lower() == "subscription":
            return FailureClassification(
                "key_exhausted", "provider_quota_exhausted", 429,
                quota_exhausted_until=next_reset_ts(reset_day, now=now), force_next_leg=True,
                reason="subscription quota exhausted",
            )
        return FailureClassification("key_exhausted", "key_exhausted", 429, reason="insufficient quota / 429")
    evidence = classify_evidence(terminal if terminal is not None else body_text, http_status=0 if sse_terminal else code)
    trusted_pause_source = code in (429, 502) if not sse_terminal else terminal is not None and code in (0, 429, 502)
    if evidence.wire_code == CACHE_PAUSE_CODE and trusted_pause_source:
        return FailureClassification('429', CACHE_PAUSE_CODE, 429, reason=CACHE_PAUSE_CODE)
    if code == 429:
        return FailureClassification("429", "429", 429, reason="rate limited")
    if evidence.loop and (terminal is not None or (code == 400 and not sse_terminal)):
        return FailureClassification('5xx', 'upstream_route_loop', code or 502, force_next_leg=True, reason='request_loop_detected')
    pool = code not in (404, 405) and is_upstream_relay_pool_error(body_text) and (
        (code != 400 and evidence.status >= 500) or legacy_pool_mismatch(body_text))
    if evidence.relay or pool:
        return FailureClassification('5xx', 'upstream_relay_error', code or 502, reason='Upstream relay/pool mismatch error')
    if code >= 500 and (terminal is not None or body_text.lstrip().startswith('{')) and 400 <= evidence.status < 500:
        return FailureClassification('4xx', 'upstream_denial', evidence.status, is_client_4xx=True, force_stop=True)
    if code in (404, 405):
        return FailureClassification(
            "4xx",
            f"upstream_http_{code}",
            code,
            is_client_4xx=False,
            force_next_leg=True,
            reason=f"HTTP {code} endpoint/method/model mismatch (leg/provider config)",
        )
    if 400 <= code <= 499:
        return FailureClassification("4xx", "4xx", code, is_client_4xx=True, reason=f"client error {code}")
    return FailureClassification("5xx", "5xx", code, reason=f"upstream error {code or type(exc).__name__}")


def sanitize_error_message(
    message: str | BaseException | None,
    *,
    known_secrets: Iterable[str] = (),
    max_length: int = 2000,
) -> str:
    if message is None:
        return ""
    if isinstance(message, BaseException):
        raw = f"{type(message).__name__}: {message}" if str(message) else type(message).__name__
    else:
        raw = str(message)
    cleaned = redact_secrets(raw, known_secrets=known_secrets)
    return cleaned[:max_length] if max_length > 0 and len(cleaned) > max_length else cleaned


def read_live_key_generation(db_path: DbPath | None, cred_id: str, fallback: int) -> int:
    if db_path is None or not cred_id:
        return fallback
    with read_transaction(db_path) as conn:
        row = conn.execute("SELECT key_generation FROM leg_credentials WHERE id = ?", (cred_id,)).fetchone()
    return int(row[0]) if row is not None else -1


def persist_script_mutations(
    db_path: DbPath | None,
    dec: ErrorScriptDecision,
    provider_id: str,
    err_msg: str,
    ts: float,
    refresh: bool,
) -> None:
    if db_path is None or (not any(m.applied for m in dec.mutations) and dec.provider_quota_until is None):
        return
    with transaction(db_path) as conn:
        for m in dec.mutations:
            if m.applied:
                reset_cred_failures(m.cred_id)
                with suppress(CatalogNotFoundError):
                    update_credential_status(
                        conn,
                        m.cred_id,
                        status=m.target_status,
                        cooldown_until=m.cooldown_until,
                        last_error=err_msg,
                        expected_key_generation=m.expected_key_generation,
                        now=ts,
                    )
        if dec.provider_quota_until is not None:
            with suppress(CatalogNotFoundError):
                update_provider(conn, provider_id, {"quota_exhausted_until": dec.provider_quota_until}, now=ts)
    if refresh:
        refresh_snapshot_from_db(db_path, force=True)


def persist_credential_success(
    db_path: DbPath | None, cred_id: str, ts: float, *, refresh: bool = True,
) -> None:
    if cred_id:
        reset_cred_failures(cred_id)
    if db_path is None or not cred_id:
        return
    expired_cd = False
    with transaction(db_path) as conn:
        row = conn.execute(
            "SELECT status, cooldown_until, last_error FROM leg_credentials WHERE id = ?",
            (cred_id,),
        ).fetchone()
        if row is None:
            return
        st = str(row[0] or "active").lower()
        cd_until = float(row[1] or 0.0)
        expired_cd = st == "cooldown" and cd_until > 0.0 and cd_until <= ts
        with suppress(CatalogNotFoundError):
            if expired_cd:
                update_credential_status(
                    conn, cred_id, status="active", cooldown_until=0.0, last_error="",
                    last_used_at=ts, inc_requests=1, now=ts,
                )
            elif st == "active" and str(row[2] or ""):
                update_credential_status(conn, cred_id, last_error="", last_used_at=ts, inc_requests=1, now=ts)
            else:
                update_credential_status(conn, cred_id, last_used_at=ts, inc_requests=1, now=ts)
    if expired_cd and refresh:
        refresh_snapshot_from_db(db_path, force=True)

"""[ATOM] L3_protocol_bridge/stream_terminal_error — Classify and format one redacted failed stream terminal
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: protocol, terminal cause -> Outputs: status/code or native SSE bytes
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE, pause_seconds, retry_after_seconds
from app.atoms.L2_domain.error_script_evidence import classify_evidence
from app.atoms.L3_protocol_bridge.log_event_codec import redact_nested_secrets


def _cause(terminal_error: Mapping[str, Any] | None) -> dict[str, Any]:
    error = dict(terminal_error or {})
    for key in ('response', 'error'):
        nested = error.get(key)
        if isinstance(nested, Mapping):
            error = {**error, **nested}
            if isinstance(error.get('error'), Mapping):
                error = {**error, **error['error']}
    return error


def classify_terminal_stream_error(
    terminal_error: Mapping[str, Any] | None = None, *, message: str = '', error_class: str = 'stream_error',
) -> tuple[int, str]:
    """Only positive transient evidence yields server_error; non-transient categories win."""
    evidence = classify_evidence(terminal_error, message=message, error_class=error_class)
    return evidence.status, evidence.wire_code


def rate_limit_error(proto: str, code: str, delay: int | None, *, stream: bool = False) -> dict[str, Any]:
    """Expose the bounded wait without forwarding provider messages, identifiers or payloads."""
    message = '429 upstream temporarily paused due to low cache hit rate.' if code == CACHE_PAUSE_CODE else '429 upstream rate limited.'
    detail: dict[str, Any] = {'message': message, 'upstream_code': code}
    if delay is not None:
        detail.update(message=f'{message} Retry after {delay} seconds.', retry_after=delay)
    if proto == 'anthropic':
        return {'type': 'error', 'error': {'type': 'rate_limit_error', **detail}}
    if proto == 'gemini_v1beta':
        return {'error': {'code': 429, 'status': 'RESOURCE_EXHAUSTED', **detail}}
    if proto == 'openai_responses' and stream:
        return {'type': 'error', 'code': code, 'param': None, **detail}
    return {'error': {'type': 'rate_limit_error', 'code': code, **detail}}


def format_terminal_sse_error(
    src_proto: str, terminal_error: Mapping[str, Any] | None = None, *, message: str = '',
    error_class: str = 'stream_error', known_secrets: Iterable[str] = (),
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """Format a single error frame with canonical leading status and preserved redacted cause."""
    status, code = classify_terminal_stream_error(terminal_error, message=message, error_class=error_class)
    if code == CACHE_PAUSE_CODE:
        payload = rate_limit_error(src_proto, code, pause_seconds(headers), stream=True)
    else:
        payload = _terminal_payload(src_proto, _cause(terminal_error), status, code, message, known_secrets)
        if status == 429 and (delay := retry_after_seconds(headers)) is not None:
            payload.get('error', payload)['retry_after'] = delay
    event = 'event: error\n' if src_proto in ('openai_responses', 'anthropic') else ''
    return f'{event}data: {json.dumps(payload, ensure_ascii=False)}\n\n'.encode('utf-8')


def _terminal_payload(
    src_proto: str, error: Mapping[str, Any], status: int, code: str, message: str, known_secrets: Iterable[str],
) -> dict[str, Any]:
    cause = str(error.get('message') or message or 'Upstream stream failed')
    prefix = f'{status} ' if status else ''
    detail: dict[str, Any] = {'code': code, 'message': f'{prefix}upstream stream failed: {cause}'}
    if original := error.get('code') or error.get('type'):
        detail['upstream_code'] = str(original)
    detail = redact_nested_secrets(detail, known_secrets)
    if src_proto == 'openai_responses':
        return {'type': 'error', **detail, 'param': None}
    if src_proto == 'anthropic':
        native_code = {'server_error': 'api_error', 'rate_limit_exceeded': 'rate_limit_error'}.get(code, code)
        detail.pop('code')
        return {'type': 'error', 'error': {'type': native_code, **detail}}
    if src_proto == 'gemini_v1beta':
        native_status = {401: 'UNAUTHENTICATED', 429: 'RESOURCE_EXHAUSTED', 504: 'DEADLINE_EXCEEDED'}
        detail.update(code=status or 400, status=native_status.get(status, 'UNAVAILABLE' if status >= 500 else 'INVALID_ARGUMENT'))
    return {'error': detail}

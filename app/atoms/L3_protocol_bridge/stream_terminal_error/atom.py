"""[ATOM] L3_protocol_bridge/stream_terminal_error — Classify and format one redacted failed stream terminal
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: protocol, terminal cause -> Outputs: status/code or native SSE bytes
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

from app.atoms.L3_protocol_bridge.log_event_codec import redact_nested_secrets

_AUTH = re.compile(r'auth|permission|forbidden|invalid[ _-]?(?:api[ _-]?)?key|unauthorized|access.denied', re.I)
_QUOTA = re.compile(r'quota|rate[ _-]?limit|resource.exhausted|too.many.requests|insufficient.credit', re.I)
_INVALID = re.compile(r'policy|safety|content.filter|invalid|bad.request|context.length|token.limit|not.found', re.I)
_SERVER = re.compile(r'upstream_error|server_error|internal_error|overloaded|unavailable|transient|relay|\b5\d\d\b', re.I)
_TIMEOUT = re.compile(r'timeout|timed.out|deadline.exceeded', re.I)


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
    error = _cause(terminal_error)
    text = ' '.join(str(error.get(key) or '') for key in ('code', 'type', 'message')) + ' ' + message + ' ' + error_class
    status = 0
    for key in ('status_code', 'status', 'http_status', 'code'):
        value = str(error.get(key) or '').strip()
        if value.isdigit() and 400 <= int(value) <= 599:
            status = int(value)
            break
    if status in (401, 403) or _AUTH.search(text):
        return 401, 'authentication_error'
    if status == 429 or _QUOTA.search(text):
        return 429, 'rate_limit_exceeded'
    if 400 <= status < 500 or _INVALID.search(text):
        return status if 400 <= status < 500 else 400, 'invalid_request_error'
    if error_class == 'timeout' or _TIMEOUT.search(text):
        return 504, 'server_error'
    if (status >= 500 or _SERVER.search(text) or error.get('code') == 'upstream_stream_read_error'
            or error_class in ('transport_error', 'truncated')):
        return status or 502, 'server_error'
    return 0, 'stream_error'


def format_terminal_sse_error(
    src_proto: str, terminal_error: Mapping[str, Any] | None = None, *, message: str = '',
    error_class: str = 'stream_error', known_secrets: Iterable[str] = (),
) -> bytes:
    """Format a single error frame with canonical leading status and preserved redacted cause."""
    error = _cause(terminal_error)
    status, code = classify_terminal_stream_error(error, message=message, error_class=error_class)
    cause = str(error.get('message') or message or 'Upstream stream failed')
    prefix = f'{status} ' if status else ''
    detail: dict[str, Any] = {'code': code, 'message': f'{prefix}upstream stream failed: {cause}'}
    if original := error.get('code') or error.get('type'):
        detail['upstream_code'] = str(original)
    detail = redact_nested_secrets(detail, known_secrets)
    if src_proto == 'openai_responses':
        payload = {'type': 'error', **detail, 'param': None}
    elif src_proto == 'anthropic':
        native_code = {'server_error': 'api_error', 'rate_limit_exceeded': 'rate_limit_error'}.get(code, code)
        detail.pop('code')
        payload = {'type': 'error', 'error': {'type': native_code, **detail}}
    elif src_proto == 'gemini_v1beta':
        native_status = {401: 'UNAUTHENTICATED', 429: 'RESOURCE_EXHAUSTED', 504: 'DEADLINE_EXCEEDED'}
        detail.update(code=status or 400, status=native_status.get(status, 'UNAVAILABLE' if status >= 500 else 'INVALID_ARGUMENT'))
        payload = {'error': detail}
    else:
        payload = {'error': detail}
    event = 'event: error\n' if src_proto in ('openai_responses', 'anthropic') else ''
    return f'{event}data: {json.dumps(payload, ensure_ascii=False)}\n\n'.encode('utf-8')

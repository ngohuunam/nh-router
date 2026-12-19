"""[ATOM] L2_domain/error_script_evidence — Shared structured HTTP and SSE failure evidence
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: upstream HTTP envelope or terminal mapping -> Outputs: ErrorEvidence
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE

_AUTH = re.compile(r'auth|permission|forbidden|invalid[ _-]?(?:api[ _-]?)?key|access.denied|client_not_allowed', re.I)
_QUOTA = re.compile(
    r'quota|rate[ _-]?limit|resource.exhausted|too.many.requests|insufficient.(credit|funds|balance)|payment.required', re.I)
_INVALID = re.compile(r'policy|safety|content.filter|invalid|bad.request|context.length|token.limit|not.found|malformed|unsupported', re.I)
_SERVER = re.compile(
    r'\b(?:server_error|internal_error|overloaded|unavailable|transient|relay|5\d\d)\b|unable to forward upstream stream', re.I)
_TIMEOUT = re.compile(r'timeout|timed.out|deadline.exceeded', re.I)
_LOOP = 'request_loop_detected'
_TURN_LIMIT = 'session_turn_limit_exceeded'
_RELAY = ('upstream_error', 'upstream_stream_read_error', 'upstream_http2_stream_error', 'gateway_concurrency_limit')
_FIELDS = ('code', 'type', 'status_code', 'status', 'http_status')


@dataclass(frozen=True, slots=True)
class ErrorEvidence:
    status: int
    wire_code: str
    loop: bool = False
    relay: bool = False


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Ambiguous upstream error')
    return obj


def confirmed_inactive(body: Any) -> bool:
    """Require an exact upstream code. Text may veto a conflict but cannot authorize a key change."""
    if isinstance(body, (str, bytes)):
        try:
            body = json.loads(body, object_pairs_hook=_unique_fields)
        except (ValueError, RecursionError):
            return False
    root = _mapping(body)
    response = _mapping(root.get('response'))
    parts = (root, _mapping(root.get('error')), _mapping(response.get('error')))
    if not any(part.get('code') == 'USER_INACTIVE' for part in parts):
        return False
    for part in (*parts, response):
        if part.get('code') not in (None, 'USER_INACTIVE'):
            return False
        if part.get('type') not in (None, 'error', 'response.failed', 'authentication_error'):
            return False
        if any(part.get(key) not in (None, 401, '401', 'failed') for key in ('status', 'status_code', 'http_status')):
            return False
        message = str(part.get('message') or '')
        if _QUOTA.search(message) or _INVALID.search(message) or 'client_not_allowed' in message.lower():
            return False
    return True


def confirmed_terminal_turn_limit(terminal_error: Any, *, status_code: int | None) -> bool:
    """Require a code at the event/envelope or error layer, with no conflicting error."""
    if not isinstance(terminal_error, Mapping) or status_code not in (0, 400, 403, 429, 502):
        return False
    root = terminal_error
    response = _mapping(root.get('response'))
    error_nodes = (root.get('error'), response.get('error'))
    if any(part is not None and not isinstance(part, Mapping) for part in error_nodes):
        return False
    errors = (_mapping(root.get('error')), _mapping(response.get('error')))
    parts = (root, *errors) if not response else (root, *errors, response)
    if not any(part.get('code') == _TURN_LIMIT for part in parts):
        return False
    for part in parts:
        if part.get('code') not in (None, _TURN_LIMIT):
            return False
        allowed_types = (None, 'error', 'response.failed', 'invalid_request_error') if part is root else (
            None, 'error', 'response.failed', 'invalid_request_error')
        if (part is root or part.get('type') is not None) and part.get('type') not in allowed_types:
            return False
        if (part is root or part.get('upstream_code') is not None) and part.get('upstream_code') not in (None, _TURN_LIMIT):
            return False

    if response and response.get('status') not in (None, 'failed'):
        return False
    declared = [int(value) for part in (*parts, _mapping(response.get('error'))) for key in ('status_code', 'status', 'http_status')
                if type((value := part.get(key))) in (int, str) and re.fullmatch(r'[4-9]\d\d', str(value))]
    if any(value != status_code for value in declared) if status_code != 0 else len(set(declared)) > 1:
        return False
    return True

def _envelope(body: Any) -> Mapping[str, Any]:
    if isinstance(body, (str, bytes)):
        try:
            return _mapping(json.loads(body, object_pairs_hook=_unique_fields))
        except (ValueError, RecursionError):
            return {}
    return _mapping(body)


_GATEWAY = ('server_error', 'upstream_error')
_AUTH_OVERLOAD = 'API_KEY_AUTH_OVERLOADED'
_PAUSE_CODES = (None, CACHE_PAUSE_CODE, 429, '429', 'rate_limit_error', 'rate_limit_exceeded', *_GATEWAY)
_PAUSE_TYPES = (None, 'error', 'response.failed', 'permission_error', 'rate_limit_error', 'rate_limit_exceeded', *_GATEWAY)


def confirmed_subscription_quota(body: Any) -> bool:
    """Confirm explicit quota without treating quoted text or conflicting denial as authorization."""
    root = _envelope(body)
    response = _mapping(root.get('response'))
    parts = (root, _mapping(root.get('error')), _mapping(response.get('error')))
    codes = ('insufficient_quota', 'insufficient_balance', 'insufficient_funds', 'payment_required')
    if not any(part.get('code') in codes for part in parts):
        return False
    for part in (*parts, response):
        if part.get('code') not in (None, *codes) or part.get('upstream_code') not in (None, *codes):
            return False
        if part.get('type') not in (None, 'error', 'response.failed', 'permission_error', *codes):
            return False
        if part.get('status') not in (None, 403, '403', 'failed'):
            return False
        if any(part.get(key) not in (None, 403, '403') for key in ('status_code', 'http_status')):
            return False
    return True


def _confirmed_pause(root: Mapping[str, Any], http_status: int, *, wrapped: bool = False) -> bool:
    """Accept the provider's permission_error only with an exact, unambiguous pause code."""
    if http_status not in (0, 429, 502):
        return False
    response = _mapping(root.get('response'))
    parts = (root, _mapping(root.get('error')), _mapping(response.get('error')))
    for part in (*parts, response):
        if part.get('code') not in _PAUSE_CODES or part.get('type') not in _PAUSE_TYPES:
            return False
        if part.get('upstream_code') not in (None, CACHE_PAUSE_CODE):
            return False
        if any(part.get(key) not in (None, 429, '429', 502, '502') for key in ('status_code', 'http_status')):
            return False
        if part.get('status') not in (None, 429, '429', 502, '502', 'failed', 'RESOURCE_EXHAUSTED'):
            return False
    if any(part.get(field) == CACHE_PAUSE_CODE for part in parts for field in ('code', 'upstream_code')):
        return True
    # Decode at most one complete JSON object in a gateway error. Never search prose for a matching substring.
    if not wrapped:
        for part in parts:
            bare_error = http_status in (429, 502) and part is not root and not part.get('code') and not part.get('type')
            if not bare_error and part.get('code') not in _GATEWAY and part.get('type') not in _GATEWAY:
                continue
            message = part.get('message')
            if isinstance(message, str) and len(message) <= 65536 and message.lstrip().startswith('{'):
                return _confirmed_pause(_envelope(message), 0, wrapped=True)
    return False


def _confirmed_auth_overload(root: Mapping, response: Mapping, error: Mapping, nested: Mapping) -> bool:
    """AUTH names the overloaded service here. Require consistent structured evidence throughout."""
    if not any(part.get('code') == _AUTH_OVERLOAD for part in (root, error, nested)):
        return False
    for part in (root, response, error, nested):
        if part.get('code') not in (None, _AUTH_OVERLOAD, 503, '503', *_GATEWAY):
            return False
        if part.get('upstream_code') not in (None, _AUTH_OVERLOAD):
            return False
        if part.get('type') not in (None, 'error', 'response.failed', *_GATEWAY):
            return False
        if part.get('status') not in (None, 503, '503', 'failed'):
            return False
        if any(part.get(key) not in (None, 503, '503') for key in ('status_code', 'http_status')):
            return False
    return True


def classify_evidence(body: Any, *, http_status: int = 0, message: str = '', error_class: str = 'stream_error') -> ErrorEvidence:
    """Only structured error fields can make an HTTP 400 eligible for relay recovery."""
    root = _envelope(body)
    if http_status == 0 and confirmed_terminal_turn_limit(body, status_code=http_status):
        return ErrorEvidence(400, _TURN_LIMIT)
    if _confirmed_pause(root, http_status):
        return ErrorEvidence(429, CACHE_PAUSE_CODE)
    response = _mapping(root.get('response'))
    error = _mapping(root.get('error'))
    nested = _mapping(response.get('error'))
    if http_status == 503 and _confirmed_auth_overload(root, response, error, nested):
        return ErrorEvidence(503, 'server_error')
    cause = error if http_status else nested or error or root
    loop = cause.get('code') == _LOOP and http_status in (0, 400)
    fields = [str(part[key]) for part in (root, response, error, nested) for key in _FIELDS
              if isinstance(part.get(key), (str, int)) and not (loop and key == 'type' and part[key] == 'invalid_request_error')]
    statuses = [int(value) for value in fields if re.fullmatch('[45][0-9]{2}', value)]
    descriptions = [str(part.get('message') or '') for part in (root, response, error, nested)]
    if not root and isinstance(body, str):
        descriptions.append(body)
    detail = re.sub(r'\b[\w-]+(?:\.[\w-]+)+\b', '', ' '.join([*descriptions, message]))
    # A relay-side 5xx must not become a client denial because of quoted wording.
    text = ' '.join([*fields] if http_status >= 500 else [*fields, detail, error_class])
    if http_status in (401, 403) or any(s in (401, 403) for s in statuses) or _AUTH.search(text):
        return ErrorEvidence(401, 'authentication_error')
    if http_status in (402, 429) or any(s in (402, 429) for s in statuses) or _QUOTA.search(text):
        return ErrorEvidence(429, 'rate_limit_exceeded')
    denied = next((s for s in statuses if s < 500 and not (loop and s == 400)), 0)
    if denied or _INVALID.search(text) or 400 < http_status < 500:
        return ErrorEvidence(denied or 400, 'invalid_request_error')
    if loop:
        return ErrorEvidence(502, 'server_error', loop=True)
    relay = cause.get('code') in _RELAY or cause.get('type') == 'upstream_error' and not cause.get('code')
    if http_status == 400:
        return ErrorEvidence(502, 'server_error', relay=True) if relay else ErrorEvidence(400, 'invalid_request_error')
    if error_class == 'timeout' or _TIMEOUT.search(text):
        return ErrorEvidence(504, 'server_error')
    if statuses or relay or _SERVER.search(text) or error_class in ('transport_error', 'truncated'):
        return ErrorEvidence(next(iter(statuses), 502), 'server_error', relay=relay)
    return ErrorEvidence(0, 'stream_error')


def allow_rc11(status_code: int, body: Any) -> bool:
    return status_code == 400 and not classify_evidence(body, http_status=status_code).loop


def legacy_pool_mismatch(body_text: str) -> bool:
    """Keep the known live compatibility cases without accepting generic relay wording."""
    root = _envelope(body_text)
    cause = _mapping(root.get('error'))
    message = str(cause.get('message', '') if root else body_text).lower()
    if not ('requires responses for tool calls' in message and 'this account only supports' in message or
            'encrypted content' in message and ('could not be verified' in message or 'could not be decrypted' in message)):
        return False
    if root and cause.get('type') == 'invalid_request_error':
        root = {**root, 'error': {**cause, 'type': ''}}
    result = classify_evidence(root or message)
    return not (400 <= result.status < 500)

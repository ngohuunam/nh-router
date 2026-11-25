"""[ATOM] L0_foundation/principal_auth — Same-origin CSRF guard, daemon token check, and SSE ticket store
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: headers, client_host, ticket -> Outputs: InvocationContext | bool | SseTicketRecord
"""
from __future__ import annotations

import hmac
import ipaddress
import math
import os
import re
import secrets
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.config import get_settings

from app.atoms.L0_foundation.principal_rbac import (
    ControlPlanePermissionError, InvocationContext, Permission, Principal, require_permission,
)

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class SseTicketError(ControlPlanePermissionError):
    """Raised when an SSE ticket is missing, expired, or already consumed."""

    http_status = 401
    code = "INVALID_SSE_TICKET"


def _const_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def _hdr(headers: Mapping[str, str], name: str) -> str:
    low = name.lower()
    pairs = headers.multi_items() if hasattr(headers, "multi_items") else headers.items()
    vals = [str(v).strip() for k, v in pairs if k.lower() == low]
    if not vals:
        return ""
    uniq = list(dict.fromkeys(vals))
    if len(uniq) > 1:
        raise ValueError(f"Duplicate conflicting {name} header")
    return uniq[0]


def _extract_token(headers: Mapping[str, str]) -> str:
    try:
        x_tok = _hdr(headers, "x-admin-token")
        auth = _hdr(headers, "authorization")
    except ValueError:
        return ""
    bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if x_tok and auth:
        return x_tok if (bearer and _const_eq(x_tok, bearer)) else ""
    return x_tok or bearer


def _rx_match(pattern: str, text: str) -> bool:
    try:
        return bool(re.fullmatch(pattern, text, re.IGNORECASE))
    except re.error:
        return False


def is_loopback_client(client_host: str | None) -> bool:
    if not client_host:
        return False
    host = client_host.strip().strip("[]").lower()
    if host in {"localhost", "testclient"}:
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    mapped_loopback = (
        isinstance(addr, ipaddress.IPv6Address)
        and addr.ipv4_mapped is not None
        and addr.ipv4_mapped.is_loopback
    )
    return addr.is_loopback or mapped_loopback


def _origin_matches(
    candidate: str, host_hdr: str, origin_regex: str, *, allow_path: bool = False, allow_testserver: bool = False,
) -> bool:
    if not candidate or candidate.lower() == "null":
        return False
    try:
        parsed = urlsplit(candidate)
    except ValueError:
        return False
    if not allow_path and (parsed.path or parsed.query or parsed.fragment):
        return False
    scheme, netloc = parsed.scheme.lower(), parsed.netloc.lower()
    if scheme not in {"http", "https"} or not netloc or "@" in netloc:
        return False
    if not _rx_match(origin_regex, f"{scheme}://{netloc}"):
        return False
    if host_hdr and not (allow_testserver and host_hdr.lower() == "testserver"):
        return netloc == host_hdr.lower()
    return bool(host_hdr)


def verify_same_origin_csrf(
    headers: Mapping[str, str], *, method: str = "POST", local_origin_regex: str | None = None,
    admin_token: str | None = None, client_host: str | None = None, allow_missing_origin: bool = False,
) -> bool:
    if admin_token:
        provided = _extract_token(headers)
        if provided and _const_eq(provided, admin_token):
            return True
    eff_regex = local_origin_regex or get_settings().local_origin_regex
    try:
        host_hdr = _hdr(headers, "host")
        xfh = _hdr(headers, "x-forwarded-host")
        sec_fetch = _hdr(headers, "sec-fetch-site").lower()
        origin = _hdr(headers, "origin")
        referer = _hdr(headers, "referer")
    except ValueError:
        return False
    allow_ts = client_host == "testclient"
    if host_hdr and not (allow_ts and host_hdr.lower() == "testserver"):
        h_low = host_hdr.lower()
        if not (_rx_match(eff_regex, f"http://{h_low}") or _rx_match(eff_regex, f"https://{h_low}")):
            return False
    eff_host = host_hdr
    if xfh and is_loopback_client(client_host):
        x_low = xfh.lower()
        if _rx_match(eff_regex, f"http://{x_low}") or _rx_match(eff_regex, f"https://{x_low}"):
            eff_host = xfh
    safe = method.upper().strip() in _SAFE_METHODS
    if sec_fetch and sec_fetch not in ({"same-origin", "none"} if safe else {"same-origin"}):
        return False
    if (origin or referer) and not eff_host:
        return False
    if origin and not _origin_matches(origin, eff_host, eff_regex, allow_path=False, allow_testserver=allow_ts):
        return False
    if referer and not _origin_matches(referer, eff_host, eff_regex, allow_path=True, allow_testserver=allow_ts):
        return False
    return True if (safe or allow_missing_origin) else bool(origin or referer or sec_fetch == "same-origin")


def build_ui_admin_context(
    headers: Mapping[str, str], *, method: str = "GET", client_host: str | None = None,
    local_origin_regex: str | None = None, admin_token: str | None = None,
) -> InvocationContext:
    eff_token = admin_token if admin_token is not None else os.environ.get("NH_ADMIN_TOKEN", "").strip()
    if eff_token:
        provided = _extract_token(headers)
        if not provided or not _const_eq(provided, eff_token):
            raise ControlPlanePermissionError("Valid admin token required", principal="ui_admin", permission="admin:token")
        return InvocationContext("ui_admin", "ui:admin", csrf_verified=True)
    if not is_loopback_client(client_host):
        raise ControlPlanePermissionError("UI admin requires loopback client", principal="ui_admin", permission="ui:loopback")
    if not verify_same_origin_csrf(headers, method=method, local_origin_regex=local_origin_regex, client_host=client_host):
        raise ControlPlanePermissionError("Same-origin CSRF failed", principal="ui_admin", permission="ui:csrf")
    return InvocationContext("ui_admin", "ui:local", csrf_verified=method.upper().strip() not in _SAFE_METHODS)


def require_daemon_token(
    provided_token: str | None, expected_token: str | None = None, *, client_host: str | None = None,
) -> None:
    env_tok = os.environ.get("NH_ROUTER_DAEMON_TOKEN", "").strip()
    expected = expected_token if expected_token is not None else get_settings().daemon_control_token
    if expected_token is None and not env_tok and client_host is not None and not is_loopback_client(client_host):
        raise ControlPlanePermissionError(
            "Default daemon token requires loopback client", principal="daemon", permission=Permission.DAEMON_RELOAD.value,
        )
    if not expected or not provided_token or not _const_eq(provided_token, expected):
        raise ControlPlanePermissionError("Invalid daemon token", principal="daemon", permission=Permission.DAEMON_RELOAD.value)


@dataclass(frozen=True)
class SseTicketRecord:
    ticket: str
    principal: Principal
    actor_id: str
    issued_at: float
    expires_at: float


class SseTicketStore:
    """Thread-safe single-use short-lived SSE ticket store."""

    def __init__(self, ttl_seconds: float = 30.0, max_tickets: int = 1024, clock: Callable[[], float] = time.monotonic) -> None:
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, (int, float)) or not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be a finite number > 0")
        if isinstance(max_tickets, bool) or not isinstance(max_tickets, int) or max_tickets < 1:
            raise ValueError("max_tickets must be an int >= 1")
        self._ttl = ttl_seconds
        self._max = max_tickets
        self._clock = clock
        self._lock = threading.Lock()
        self._tickets: dict[str, SseTicketRecord] = {}

    def _purge_locked(self, now: float) -> int:
        expired = [k for k, rec in self._tickets.items() if rec.expires_at <= now]
        for k in expired:
            del self._tickets[k]
        return len(expired)

    def issue(self, principal: Principal, actor_id: str, *, ctx: InvocationContext | None = None) -> str:
        eff_ctx = ctx if ctx is not None else InvocationContext(principal, actor_id, csrf_verified=True)
        require_permission(eff_ctx, Permission.SSE_TICKET)
        now = self._clock()
        ticket = secrets.token_urlsafe(32)
        with self._lock:
            self._purge_locked(now)
            while len(self._tickets) >= self._max:
                oldest = min(self._tickets, key=lambda k: self._tickets[k].issued_at)
                del self._tickets[oldest]
            self._tickets[ticket] = SseTicketRecord(ticket, eff_ctx.principal, eff_ctx.actor_id, now, now + self._ttl)
        return ticket

    def consume(self, ticket: str) -> SseTicketRecord | None:
        if not ticket:
            return None
        now = self._clock()
        with self._lock:
            rec = self._tickets.pop(ticket, None)
            self._purge_locked(now)
        return rec if (rec is not None and rec.expires_at > now) else None

    def require_consume(self, ticket: str | None) -> SseTicketRecord:
        rec = self.consume(ticket or "")
        if rec is None:
            raise SseTicketError("Missing, expired, or used SSE ticket", principal="unknown", permission=Permission.SSE_STREAM.value)
        return rec

    def purge_expired(self) -> int:
        with self._lock:
            return self._purge_locked(self._clock())

    def active_count(self) -> int:
        with self._lock:
            return len(self._tickets)

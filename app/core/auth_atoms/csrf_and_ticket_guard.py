"""[ATOM] core/auth_atoms/csrf_and_ticket_guard — Kiểm tra Same-Origin/CSRF & single-use SSE ticket.
CLI: internal (via API middleware & SSE) | Tool: none | Spec: BACKEND-PLAN.md §2.1, §5.6 (BR-01, BI-10)
Tx: none | Inputs: (origin, referer, sec_fetch_site, ticket) -> Outputs: bool | str"""
from __future__ import annotations

import re
import secrets
import threading
import time


def verify_same_origin_headers(
    origin: str | None,
    referer: str | None,
    sec_fetch_site: str | None,
    allowed_origin_regex: str,
) -> bool:
    """Kiểm tra Same-Origin/CSRF cho các request ghi từ trình duyệt."""
    if sec_fetch_site and sec_fetch_site.lower() not in ("same-origin", "none"):
        return False
    candidate = (origin or "").strip()
    if not candidate and referer:
        parts = referer.split("/", 3)
        if len(parts) >= 3:
            candidate = f"{parts[0]}//{parts[2]}"
    if not candidate:
        return True
    return bool(re.match(allowed_origin_regex, candidate, re.IGNORECASE))


class SseTicketStore:
    """Cấp phát và tiêu thụ single-use SSE ticket (TTL 30 giây)."""

    def __init__(self, ttl_seconds: float = 30.0) -> None:
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._tickets: dict[str, float] = {}

    def issue(self) -> str:
        token = f"sse_{secrets.token_urlsafe(24)}"
        now = time.time()
        with self._lock:
            self._prune(now)
            self._tickets[token] = now + self._ttl
        return token

    def consume(self, token: str) -> bool:
        if not token:
            return False
        now = time.time()
        with self._lock:
            self._prune(now)
            exp = self._tickets.pop(token, None)
            return exp is not None and exp >= now

    def _prune(self, now: float) -> None:
        expired = [k for k, v in self._tickets.items() if v < now]
        for k in expired:
            del self._tickets[k]

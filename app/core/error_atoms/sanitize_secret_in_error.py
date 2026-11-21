"""[ATOM] core/error_atoms/sanitize_secret_in_error — Lọc [REDACTED] mọi API key/token khỏi thông báo lỗi.
CLI: internal (via routing_engine & logging) | Tool: none | Spec: BACKEND-PLAN.md §5.4, §7.1
Tx: none | Inputs: (message: str, secrets: Iterable[str]) -> Outputs: str"""
from __future__ import annotations

import re
from typing import Iterable

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE)
_SK_TOKEN_RE = re.compile(r"\bsk-[A-Za-z0-9._\-]{8,}\b")


def sanitize_error_message(message: str, known_secrets: Iterable[str] = ()) -> str:
    """Xóa hoặc che mọi bí mật có thể bị upstream echo ngược trong body lỗi."""
    if not message:
        return ""
    cleaned = message
    for sec in known_secrets:
        if sec and len(sec) >= 6:
            cleaned = cleaned.replace(sec, "[REDACTED]")
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _SK_TOKEN_RE.sub("[REDACTED]", cleaned)
    return cleaned[:1000]

"""[ATOM] L0_foundation/crypto_aead — AEAD secret encryption, token hashing, masking, and log redaction
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: str, bytes, Iterable[str] -> Outputs: str, bool
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import re
import threading
from collections.abc import Iterable
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings

_MASK_BULLETS = "\u2022" * 8
_RE_MASK_PREFIX = re.compile(r"^(sk-client-|[a-zA-Z0-9]{1,5}[-_])")
_AUTH_SCHEMES = r"(?:Bearer|Basic|Token|ApiKey|Api[-_]Key|Digest|OAuth)"
_HDR_KEYS = (
    r"x-api-key|x-goog-api-key|x-auth-token|x-admin-token|x-agent-token|x-daemon-token|"
    r"anthropic-api-key|openai-api-key|api[-_]key|authorization|proxy-authorization|cookie|set-cookie"
)
_RE_HEADER_SECRET = re.compile(
    rf"(?i)\b({_HDR_KEYS})(\s*[:=]\s*)(?:({_AUTH_SCHEMES})\s+)?"
    rf"(?:(\\?[\"'])((?:(?!\4)(?:\\.|[^\r\n]))+)\4|([^\s,;\"'\\\r\n&#]+))"
)
_RE_BEARER_SECRET = re.compile(
    r"(?i)\b(Bearer|Basic|ApiKey|Api[-_]Key|Token|OAuth)\s+([A-Za-z0-9._~+/=\u2022-]{6,})"
)
_RE_CRED_CHAR = re.compile(r"[0-9._~+/=-]")
_RE_TITLE_WORD = re.compile(r"^[A-Z]?[a-z]+$")
_BEARER_PROSE_WORDS = frozenset({
    "authentication", "authorization", "missing", "tokens", "validation", "expired", "failed",
    "required", "invalid", "header", "headers", "scheme", "format", "credentials", "request",
    "supported", "rejected", "allowed", "provided", "expected",
})
_RE_QUERY_SECRET = re.compile(
    r"(?i)((?:^|[?&\s])(?:key|api[-_]?key|x-api-key|x-goog-api-key|access_token|"
    r"refresh_token|client_secret|secret_key|token|secret|auth|password)=)(?!\\[\"'])([^&\s\"'#]+)"
)
_RE_URL_USERINFO = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://[^/\s:@]+:)([^/\s@]+)(@)")
_DICT_KEYS = (
    rf"{_HDR_KEYS}|api[-_]?key|api_secret|private_key|credential|secret(?:_key)?|access_token|"
    r"refresh_token|oauth_refresh_token|client_secret|auth_token|bearer_token|token_value|token|password"
)
_RE_JSON_SECRET = re.compile(rf'(?i)(\\?")(?:{_DICT_KEYS})\1\s*:\s*\1((?:(?!\1)(?:\\.|[^"\\\r\n]))+)\1')
_RE_PYDICT_SECRET = re.compile(rf"(?i)(')(?:{_DICT_KEYS})\1\s*:\s*\1((?:\\.|[^'\\\r\n])+)\1")
_RE_BEARER_PREFIX = re.compile(rf"(?i)^{_AUTH_SCHEMES}\s+")
_RE_TOKEN_PREFIX = re.compile(
    r"\b(?:sk-(?:ant-|proj-|client-)?[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{8,}|"
    r"nhc_[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]{8,}|ya29\.[A-Za-z0-9._-]{8,})"
)

_EPHEMERAL_LOCK = threading.Lock()
_EPHEMERAL_KEY: bytes | None = None


class CryptoError(ValueError):
    """Raised when AEAD encryption, decryption, or key validation fails."""


def _normalize_key_material(raw: str | bytes) -> bytes:
    if isinstance(raw, str):
        raw_bytes = raw.strip().encode("utf-8")
    elif isinstance(raw, (bytes, bytearray)):
        raw_bytes = bytes(raw)
    else:
        raise CryptoError("AEAD key material must be str or bytes")

    if not raw_bytes:
        raise CryptoError("AEAD key material must not be empty")

    if len(raw_bytes) == 44:
        try:
            decoded = base64.urlsafe_b64decode(raw_bytes)
        except (ValueError, binascii.Error):
            decoded = b""
        if len(decoded) == 32 and base64.urlsafe_b64encode(decoded) == raw_bytes:
            return raw_bytes

    if len(raw_bytes) == 32:
        return base64.urlsafe_b64encode(raw_bytes)

    return base64.urlsafe_b64encode(hashlib.sha256(raw_bytes).digest())


def _resolve_fernet_key(key: str | bytes | None) -> bytes:
    if key is not None:
        return _normalize_key_material(key)

    env_key = get_settings().secret_key
    if env_key:
        return _normalize_key_material(env_key)

    global _EPHEMERAL_KEY
    with _EPHEMERAL_LOCK:
        if _EPHEMERAL_KEY is None:
            _EPHEMERAL_KEY = Fernet.generate_key()
        return _EPHEMERAL_KEY


def generate_aead_key() -> str:
    """Generate a URL-safe base64 32-byte Fernet AEAD key."""
    return Fernet.generate_key().decode("ascii")


def get_aead_key_source() -> Literal["env", "ephemeral"]:
    """Report whether encryption currently uses an env-configured key or process ephemeral key."""
    return "env" if get_settings().secret_key else "ephemeral"


def encrypt_secret(plaintext: str, *, key: str | bytes | None = None) -> str:
    """Encrypt a plaintext string with Fernet AEAD."""
    if not isinstance(plaintext, str):
        raise CryptoError("plaintext must be a str")
    fernet = Fernet(_resolve_fernet_key(key))
    return fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, *, key: str | bytes | None = None) -> str:
    """Decrypt a Fernet AEAD ciphertext string, raising CryptoError on empty/tampered/wrong key."""
    if not isinstance(ciphertext, str) or not ciphertext.strip():
        raise CryptoError("ciphertext must be a non-empty str")
    fernet = Fernet(_resolve_fernet_key(key))
    try:
        plain = fernet.decrypt(ciphertext.strip().encode("ascii"))
    except (InvalidToken, ValueError, binascii.Error, UnicodeEncodeError) as exc:
        raise CryptoError("Failed to decrypt secret") from exc
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CryptoError("Decrypted secret is not valid UTF-8") from exc


def hash_token(token: str) -> str:
    """Return lowercase SHA-256 hex digest for a non-empty token."""
    if not isinstance(token, str) or not token:
        raise ValueError("token must be a non-empty str")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def fingerprint_secret(secret: str, length: int = 16) -> str:
    """Return truncated SHA-256 hex fingerprint (default 16 hex chars) for a non-empty secret."""
    if not isinstance(length, int) or isinstance(length, bool) or not (1 <= length <= 64):
        raise ValueError("length must be between 1 and 64")
    return hash_token(secret)[:length]


def mask_secret(secret: str) -> str:
    """Mask secret using fixed 8-bullet masking (••••••••) matching UI nh-masked-secret."""
    if not isinstance(secret, str):
        raise CryptoError("secret must be a str")
    if len(secret) <= 8:
        return _MASK_BULLETS
    match = _RE_MASK_PREFIX.match(secret)
    if match:
        prefix = match.group(1)
        if len(secret) <= len(prefix) + 4:
            return _MASK_BULLETS
        return f"{prefix}{_MASK_BULLETS}{secret[-4:]}"
    return f"{_MASK_BULLETS}{secret[-4:]}"


def _is_cred_like(val: str) -> bool:
    if val.lower() in _BEARER_PROSE_WORDS:
        return False
    if _RE_CRED_CHAR.search(val):
        return True
    if len(val) >= 6 and val.isalpha() and not _RE_TITLE_WORD.match(val):
        return True
    return len(val) >= 8 and val.islower()


def _collect_redaction_spans(text: str, candidates: list[str]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for secret in candidates:
        start = 0
        while (idx := text.find(secret, start)) != -1:
            spans.append((idx, idx + len(secret)))
            start = idx + 1
    for m in _RE_HEADER_SECRET.finditer(text):
        g_idx = 5 if m.group(5) is not None else 6
        val = m.group(g_idx)
        if "\u2022" not in val and val != "[REDACTED]":
            bearer = _RE_BEARER_PREFIX.match(val) if g_idx == 5 else None
            s_idx = m.start(g_idx) + (bearer.end() if bearer else 0)
            if s_idx < m.end(g_idx):
                spans.append((s_idx, m.end(g_idx)))
    for m in _RE_BEARER_SECRET.finditer(text):
        val = m.group(2)
        if "\u2022" not in val and val != "[REDACTED]" and _is_cred_like(val):
            spans.append((m.start(2), m.end(2)))
    for m in _RE_QUERY_SECRET.finditer(text):
        val = m.group(2)
        if "\u2022" not in val and val != "[REDACTED]":
            spans.append((m.start(2), m.end(2)))
    for m in _RE_URL_USERINFO.finditer(text):
        if "\u2022" not in m.group(2) and m.group(2) != "[REDACTED]":
            spans.append((m.start(2), m.end(2)))
    for pattern in (_RE_JSON_SECRET, _RE_PYDICT_SECRET):
        for m in pattern.finditer(text):
            val = m.group(2)
            if "\u2022" not in val and val != "[REDACTED]":
                bearer = _RE_BEARER_PREFIX.match(val)
                s_idx = m.start(2) + (bearer.end() if bearer else 0)
                if s_idx < m.end(2):
                    spans.append((s_idx, m.end(2)))
    for m in _RE_TOKEN_PREFIX.finditer(text):
        if text[m.end() : m.end() + 1] != "\u2022":
            spans.append((m.start(), m.end()))
    if not spans:
        return []
    spans.sort()
    merged: list[tuple[int, int]] = [spans[0]]
    for s, e in spans[1:]:
        ps, pe = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def redact_secrets(text: str, *, known_secrets: Iterable[str] = ()) -> str:
    """Scrub known secrets and common API key/token patterns from logs and error text."""
    if not isinstance(text, str):
        raise CryptoError("text must be a str")
    if not text:
        return ""
    candidates = sorted(
        {s for s in known_secrets if isinstance(s, str) and len(s) >= 4 and "\u2022" not in s},
        key=len,
        reverse=True,
    )
    merged = _collect_redaction_spans(text, candidates)
    if not merged:
        return text
    parts: list[str] = []
    pos = 0
    for s, e in merged:
        parts.append(text[pos:s])
        parts.append("[REDACTED]")
        pos = e
    parts.append(text[pos:])
    return "".join(parts)

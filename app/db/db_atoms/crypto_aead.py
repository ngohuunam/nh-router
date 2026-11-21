"""[ATOM] db/db_atoms/crypto_aead — Mã hóa AEAD secrets, SHA-256 token hash & che key 4 ký tự cuối.
CLI: internal (via storage / catalog) | Tool: none | Spec: BACKEND-PLAN.md §2.1, COMPONENTS.md §R
Tx: none | Inputs: (plaintext | ciphertext | raw_token) -> Outputs: str"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

_EPHEMERAL_KEY: bytes = Fernet.generate_key()


@lru_cache(maxsize=4)
def _fernet_for_secret(raw_secret: str) -> Fernet:
    if not raw_secret:
        return Fernet(_EPHEMERAL_KEY)
    digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _active_fernet(secret_key: str | None = None) -> Fernet:
    key = secret_key if secret_key is not None else os.environ.get("NH_ROUTER_SECRET_KEY", "")
    return _fernet_for_secret(key)


def encrypt_secret(plaintext: str, secret_key: str | None = None) -> str:
    """Mã hóa chuỗi bí mật bằng Fernet AEAD."""
    if not plaintext:
        return ""
    return _active_fernet(secret_key).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, secret_key: str | None = None) -> str:
    """Giải mã chuỗi bí mật; ném ValueError nếu khóa sai hoặc dữ liệu hỏng."""
    if not ciphertext:
        return ""
    try:
        return _active_fernet(secret_key).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Không giải mã được bí mật (sai NH_ROUTER_SECRET_KEY hoặc dữ liệu hỏng)") from exc


def hash_token(raw_token: str) -> str:
    """Băm SHA-256 cho client token để tra cứu O(1)."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def key_fingerprint(raw_key: str) -> str:
    """Vân tay rút gọn 16 hex phục vụ lọc Logs và đối soát."""
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()[:16]


def mask_secret_4_tail(raw_secret: str) -> str:
    """Che API key theo chuẩn COMPONENTS §R: sk-••••••••x7f2 (chỉ lộ 4 ký tự cuối)."""
    cleaned = raw_secret.strip()
    if len(cleaned) <= 4:
        return "sk-••••••••"
    prefix = "sk-" if cleaned.startswith("sk-") else ""
    return f"{prefix}••••••••{cleaned[-4:]}"


def mask_client_token(raw_token: str) -> str:
    """Hiển thị rút gọn token client ở bảng (UI-SPEC §15)."""
    cleaned = raw_token.strip()
    if len(cleaned) <= 4:
        return "sk-client-••••"
    return f"sk-client-••••{cleaned[-4:]}"


def generate_client_token() -> str:
    """Sinh token mới cho client."""
    return f"sk-client-{secrets.token_urlsafe(18)}"

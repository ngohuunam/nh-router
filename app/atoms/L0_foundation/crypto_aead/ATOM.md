# ATOM: L0_foundation/crypto_aead

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_crypto_aead.py
Verified At: 2026-11-25 00:44

## 1. Trách Nhiệm Nguyên Tử
Cung cấp mã hóa/giải mã AEAD bằng Fernet (`NH_ROUTER_SECRET_KEY` / `NH_MASTER_KEY` / `ROUTER_MASTER_KEY` từ `app.config.get_settings()`, fallback ephemeral trong RAM), băm token SHA-256 (`hash_token`, `fingerprint_secret`), che bí mật chuẩn UI (`mask_secret` với `••••••••`), và xóa bí mật khỏi chuỗi log/lỗi (`redact_secrets`). Được gọi bởi `L0/principal_auth`, `L1/schema_ddl`, `L1/repo_catalog_clients`, `L1/repo_logs_metrics`, `L3`, `L4a_cli`, `L4b_http`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `CryptoError(ValueError)`
  - `generate_aead_key() -> str`
  - `get_aead_key_source() -> Literal["env", "ephemeral"]`
  - `encrypt_secret(plaintext: str, *, key: str | bytes | None = None) -> str`
  - `decrypt_secret(ciphertext: str, *, key: str | bytes | None = None) -> str`
  - `hash_token(token: str) -> str`
  - `fingerprint_secret(secret: str, length: int = 16) -> str`
  - `mask_secret(secret: str) -> str`
  - `redact_secrets(text: str, *, known_secrets: Iterable[str] = ()) -> str`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Luôn đọc `get_settings().secret_key` động theo từng lần gọi (không cache đóng băng lúc import). Khi rỗng, dùng khóa ephemeral sinh 1 lần theo process bằng lock (`_EPHEMERAL_LOCK`), không ghi xuống đĩa/DB.
- Khóa 44-ký-tự Fernet chuẩn dùng trực tiếp; khóa raw 32-byte encode URL-safe base64; passphrase bất kỳ chuẩn hóa bằng SHA-256 -> URL-safe base64 32-byte.
- `key=""` truyền tường minh hoặc `ciphertext=""` hoặc giải mã sai khóa/sai chữ ký -> ném `CryptoError`.
- `hash_token("")` hoặc `fingerprint_secret("", ...)` hoặc `length` ngoài `[1, 64]` -> ném `ValueError`.
- `mask_secret` không bao giờ làm lộ độ dài khóa (`••••••••` cố định 8 chấm tròn `\u2022`), secret ngắn `<= 8` ký tự trả `"••••••••"`.
- `redact_secrets` thu thập và gộp các khoảng khớp (`interval merge`) cho `known_secrets` (`len >= 4`), header/Bearer (dừng tại `&` hoặc `#`), query string (`key`, `api_key`, `api-key`, `x-api-key`, `x-goog-api-key`, `access_token`, `refresh_token`, `client_secret`, `secret_key`, `token`, `secret`; dừng tại `&` hoặc `#`), JSON/Python dict (`x-api-key`, `x-goog-api-key`, `x-auth-token`, `anthropic-api-key`, `openai-api-key`, `authorization`, `proxy-authorization`, `api_key`, ...) và token prefix; giữ nguyên chuỗi đã che chứa `\u2022` (`sk-••••••••1234`, `Bearer sk-client-••••••••9f3a`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L0_crypto_aead.py tests/atoms/test_arch_guard.py`
- Passed: 16/16 (`test_L0_crypto_aead.py`) (`atom.py` 248 lines)
- Ghi chú: Đã mở rộng `_RE_QUERY_SECRET` (`api[-_]?key`, `auth`, chặn `(?!\\[\"'])`) và `_RE_HEADER_SECRET` hỗ trợ ký tự thoát `\\.` (kể cả `\"` / `\'`) trong giá trị bọc ngoặc kép/đơn.

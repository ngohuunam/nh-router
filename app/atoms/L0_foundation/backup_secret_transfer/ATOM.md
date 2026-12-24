# ATOM: L0_foundation/backup_secret_transfer

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_backup_secret_transfer.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử

Đóng gói allowlist ciphertext thành JSON plaintext portable trong RAM và mã hóa
lại chính xác mapping đó bằng khóa đích. Không truy cập DB, filesystem, logs,
master key mặc định hay layer cao hơn.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `encode_secret_transfer(rows: dict, *, key: str | bytes | None = None) -> bytes`
  giải mã trường ciphertext allowlist và trả JSON v1.
- `rekey_secret_transfer(rows: dict, payload: bytes, *, key: str | bytes | None = None) -> dict`
  kiểm tra mapping đầy đủ rồi trả deep-copy rows chỉ chứa ciphertext mã hóa theo khóa đích.
- `BackupSecretTransferError(ValueError)` không chứa giá trị bí mật.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Chỉ `leg_credentials.secret_ciphertext`, `leg_credentials.oauth_refresh_ciphertext`
  khi không rỗng, và `clients.token_ciphertext` được chuyển.
- Entry phải khớp tuyệt đối `(table,id,column)`, không duplicate/missing/extra;
  dữ liệu secret phải là string không rỗng.
- Trường refresh rỗng được giữ nguyên; input rows không mutate.
- Lỗi parse, giải mã sai khóa hoặc mapping sai đều không echo secret.
- Plaintext chỉ tồn tại trong RAM trong thời gian gọi.

## 4. Kết Quả Kiểm Chứng

- Command: `python -m pytest -q tests/atoms/test_L0_backup_secret_transfer.py`
- Passed: `3/3`; mapping, wrong key and malformed entry coverage xanh.
- Plaintext is not returned by staging rows or stored in temporary SQLite.

# ATOM: L1_persistence/repo_catalog_creds

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_creds.py
Verified At: 2026-11-24 17:15

## 1. Trách Nhiệm Nguyên Tử
Quản lý `leg_credentials` (`add_leg_credential`, `clone_leg_credential`, `clone_leg_credentials_from_leg`, `get_credential_secret_for_runtime`, `update_credential_status`, `delete_leg_credential`), tiết lộ khóa có audit (`reveal_api_key`), và giải phóng cooldown hết hạn (`clean_expired_cooldowns`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `add_leg_credential`, `clone_leg_credential`, `clone_leg_credentials_from_leg`, `get_credential_secret_for_runtime`, `update_credential_status`, `delete_leg_credential`, `reveal_api_key`, `clean_expired_cooldowns`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `reveal_api_key` bắt buộc `Permission.KEY_REVEAL`, `confirmed=True`, `cred_type == 'api_key'`, và ghi `key_reveal_logs`.
- `update_credential_status` kiểm tra `expected_key_generation` để chống ghi đè lỗi thời.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_creds.py`
- Passed: `4/4` (`test_L1_repo_catalog_creds.py`) (`atom.py` `250` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.

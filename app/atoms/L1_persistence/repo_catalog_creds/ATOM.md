# ATOM: L1_persistence/repo_catalog_creds

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_creds.py
Verified At: 2026-11-26 19:18

## 1. Trách Nhiệm Nguyên Tử
Quản lý `leg_credentials` (`add_leg_credential`, `clone_leg_credential`, `clone_leg_credentials_from_leg`, `update_leg_credential`, `get_credential_secret_for_runtime`, `update_credential_status`, `delete_leg_credential`), kích hoạt lại key (`status="active"` xóa `last_error` & `cooldown_until`), hỗ trợ trạng thái `"disabled"` và `turn_limit_scope`, tiết lộ khóa có audit (`reveal_api_key`), và giải phóng cooldown hết hạn (`clean_expired_cooldowns`, đồng thời xóa `last_error = ''`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `add_leg_credential`, `clone_leg_credential`, `clone_leg_credentials_from_leg`, `update_leg_credential`, `get_credential_secret_for_runtime`, `update_credential_status`, `delete_leg_credential`, `reveal_api_key`, `clean_expired_cooldowns`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `reveal_api_key` bắt buộc `Permission.KEY_REVEAL`, `confirmed=True`, `cred_type == 'api_key'`, và ghi `key_reveal_logs`.
- `update_credential_status` kiểm tra `expected_key_generation` để chống ghi đè lỗi thời.
- `update_leg_credential` (khi hạ/xóa `max_requests_per_turn`) và `delete_leg_credential` gọi `validate_cred_turn_limit_ceiling_removal` để chặn xóa trần duy nhất nếu leg cha đang bật `turn_limit -> stop|return_400`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_creds.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `8/8` (`test_L1_repo_catalog_creds.py`)

# ATOM: L2_domain/error_script_custom_rules

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_error_script_custom_rules.py
Verified At: 2026-11-26 23:05

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa, kiểm chứng và khớp kịch bản lỗi tùy chỉnh (`custom_rules`), cờ `auto_lock_keys`, tham số bước nâng cao (`delay_ms`, `backoff`, `respect_retry_after`, `after_failures`), phân tích header `Retry-After`, tính độ trễ retry backoff, và theo dõi chuỗi lỗi liên tiếp theo credential trong bộ nhớ (`Tx: none`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ERROR_SCRIPT_META_KEYS`, `MAX_AFTER_FAILURES`, `MAX_CUSTOM_RULES`, `MAX_RETRY_DELAY_MS`, `VALID_BACKOFFS`, `clear_all_failure_streaks`, `compute_retry_delay_ms`, `match_custom_error_rule`, `merge_error_script_meta`, `normalize_custom_rules`, `normalize_step_extras`, `parse_retry_after_seconds`, `peek_cred_failures`, `record_cred_failure`, `reset_cred_failures`, `validate_custom_rules`, `validate_error_script_meta`, `validate_step_chain_rules`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `custom_rules` đánh giá theo thứ tự từ trên xuống (`first-match wins`), bỏ qua rule có `enabled=False` hoặc khi `stream_started=True`.
- Mỗi custom rule bắt buộc có ít nhất 1 điều kiện (`status_codes` khác rỗng hoặc `body_pattern` khác rỗng); `re:<regex>` được kiểm tra chống ReDoS (nested quantifiers), biên dịch `re.compile`, và giới hạn cắt `4096` ký tự khi khớp.
- `delay_ms` nằm trong `0..30000`, `backoff` thuộc `{"fixed", "exponential"}`, `after_failures` nằm trong `1..20`; `merge_error_script_meta` không hồi sinh `custom_rules` hoặc `auto_lock_keys: False` đã xóa khi thay thế đủ 6/7 lớp lõi.
- Bộ đếm lỗi liên tiếp (`record_cred_failure`, `reset_cred_failures`) an toàn đa luồng (`threading.Lock`) và giới hạn tối đa `4096` khóa.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_error_script_custom_rules.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `7/7` (`test_L2_error_script_custom_rules.py`) (`atom.py` `249` lines)

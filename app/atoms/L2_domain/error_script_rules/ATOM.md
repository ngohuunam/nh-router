# ATOM: L2_domain/error_script_rules

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_error_script_rules.py
Verified At: 2026-11-26 23:05

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa 7 lớp lỗi gồm `"turn_limit"`, preset mặc định (`standard`, `persistent`, `fail_fast` với `turn_limit -> next_leg`), dataclass trạng thái thực thi (`FailureClassification`, `KeyMutation`, `ErrorScriptCursor`, `ErrorScriptDecision`), chuẩn hóa đa định dạng (`normalize_error_script`, hỗ trợ `return_400` -> `stop` riêng cho `turn_limit`), và kiểm tra quy tắc hợp lệ (`validate_error_script`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ERROR_CLASSES`, `STEP_ACTIONS`, `VALID_PRESETS`, `PRESET_SCRIPTS`, `ErrorScriptValidationError`, `FailureClassification`, `KeyMutation`, `ErrorScriptCursor`, `ErrorScriptDecision`, `_norm_step`, `normalize_error_script`, `validate_error_script`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Không có trần ngầm theo số lần thử mỗi leg hoặc toàn request; Error Script quyết định retry/failover/stop. `max_dispatches` tường minh, deadline, disconnect và commit guards vẫn áp dụng.
- `cooldown_key.seconds` bắt buộc là `int | float` chuyển được sang `float` hữu hạn (`OverflowError` khi ép `float` -> `ErrorScriptValidationError`, `math.isfinite`) và `> 0`; số nguyên tràn float (như `10**400`), `NaN`, `+/-Inf`, `<= 0`, và `bool` đều ném `ErrorScriptValidationError` (giá trị `int` hữu hạn hợp lệ giữ nguyên kiểu `int`).
- `mark_key_dead` bắt buộc phải nối tiếp bằng `next_key`/`next_leg`/`stop`; mọi chuỗi phải kết thúc bằng `next_leg` hoặc `stop`.
- `turn_limit`: chấp nhận `next_leg`/`stop`/`return_400`, từ chối `[]` và các action khác; chịu được script cũ 6 lớp thiếu khóa `turn_limit` khi chưa sửa.
- `normalize_error_script(...) -> dict[str, Any]` bảo toàn `auto_lock_keys`/`custom_rules` qua `merge_error_script_meta` ở cả nhánh `rules is None`, sequence, và dict (hợp lệ hóa ReDoS/custom rules).

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L2_error_script_rules.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `4/4` (`test_L2_error_script_rules.py`) (`atom.py` `248` lines)

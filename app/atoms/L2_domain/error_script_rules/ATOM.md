# ATOM: L2_domain/error_script_rules

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_error_script_rules.py
Verified At: 2026-11-25 09:42

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa các hằng số, preset mặc định (`standard`, `persistent`, `fail_fast`), dataclass trạng thái thực thi (`FailureClassification`, `KeyMutation`, `ErrorScriptCursor`, `ErrorScriptDecision`), chuẩn hóa đa định dạng (`normalize_error_script`), và kiểm tra quy tắc hợp lệ (`validate_error_script`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `MAX_ATTEMPTS_PER_LEG`, `MAX_TOTAL_ATTEMPTS`, `ERROR_CLASSES`, `STEP_ACTIONS`, `VALID_PRESETS`, `PRESET_SCRIPTS`, `ErrorScriptValidationError`, `FailureClassification`, `KeyMutation`, `ErrorScriptCursor`, `ErrorScriptDecision`, `_norm_step`, `normalize_error_script`, `validate_error_script`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Giới hạn vòng thử: `MAX_ATTEMPTS_PER_LEG = 6`, `MAX_TOTAL_ATTEMPTS = 24`.
- `cooldown_key.seconds` bắt buộc là `int | float` chuyển được sang `float` hữu hạn (`OverflowError` khi ép `float` -> `ErrorScriptValidationError`, `math.isfinite`) và `> 0`; số nguyên tràn float (như `10**400`), `NaN`, `+/-Inf`, `<= 0`, và `bool` đều ném `ErrorScriptValidationError` (giá trị `int` hữu hạn hợp lệ giữ nguyên kiểu `int`).
- `mark_key_dead` bắt buộc phải nối tiếp bằng `next_key`/`next_leg`/`stop`; mọi chuỗi phải kết thúc bằng `next_leg` hoặc `stop`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_error_script_rules.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `3/3` (`test_L2_error_script_rules.py`) (`atom.py` `223` lines)

# ATOM: L2_domain/turn_limit_validator

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_turn_limit_validator.py
Verified At: 2026-11-25 19:50

## 1. Trách Nhiệm Nguyên Tử
Kiểm tra điều kiện trần giới hạn lượt hoạt động (`max_requests_per_turn > 0` trên leg, provider, hoặc ít nhất một credential) trước khi cho phép `error_script["turn_limit"]` dùng hành động `stop` / `return_400`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `error_script_stops_on_turn_limit`, `has_active_turn_limit_ceiling`, `validate_leg_turn_limit_script`, `require_leg_turn_limit_script_valid`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Chỉ trả về hợp lệ khi `turn_limit` không dùng `stop`/`return_400`, hoặc có ít nhất 1 mức `leg`/`provider`/`credential` có `max_requests_per_turn > 0`.
- Không thực hiện ghi DB, không phụ thuộc các atom L2 khác (`deps=[]`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_turn_limit_validator.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `3/3` (`test_L2_turn_limit_validator.py`) (`atom.py` `92` lines)

# ATOM: L2_domain/draft_validator

Status: IMPLEMENTED
Layer: L2_domain
Tx: owner
CLI: nhctl draft validate
Tool: validate
Test File: tests/atoms/test_L2_draft_validator.py
Verified At: 2026-11-26 23:45

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa kiểu kết quả (`DraftValidationError`, `ValidationResult`), hợp nhất client live (`_merge_live_clients`), chụp trạng thái leg (`_capture_leg_snapshots`), và kiểm tra toàn vẹn bản nháp với 8 quy tắc lỗi + 3 cảnh báo (`validate_draft`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `DraftValidationError`, `ValidationResult`, `_is_int`, `_uniq`, `_leg_attrs`, `_capture_leg_snapshots`, `_merge_live_clients`, `_validate_state`, `validate_draft`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: đọc qua `read_transaction` và kiểm tra quyền `require_draft_access(..., mutate=False)`.
- Phát hiện xung đột `entity_revision`, template trùng tên/ID/rỗng, leg sai biên context/output, hoặc thiếu template `TEXT_TOOL`.
- Khi `error_script` nằm trong `leg_overrides.*.fields`, `_validate_state` tính `eff_p` và `base_script` từ `live_legs` đồng bộ hoàn toàn với `routing_overlay_view.overlay_draft_state`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L2_draft_validator.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `6/6` (`test_L2_draft_validator.py`) (`atom.py` `245` lines)

## Bản vá model draft 0.9.15 (2026-12-22)
- Chụp `model_id` trong leg snapshot để commit/undo phục hồi chính xác; từ chối model rỗng hoặc không phải string.
- Integration xác nhận commit cập nhật model thật gửi upstream và undo khôi phục catalog/snapshot RAM.
- Bổ sung 5 ca model không hợp lệ; cụm integration + draft ops/diff/overlay/validator/commit + design/version và B1–B9: 76 passed, 1 deselected (2026-12-22). B10 loại vì đồng bộ UI/version theo yêu cầu; giữ IMPLEMENTED chờ B10 trên cây sạch.

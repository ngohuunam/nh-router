# ATOM: L2_domain/draft_validator

Status: APPROVED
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
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_draft_validator.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `6/6` (`test_L2_draft_validator.py`) (`atom.py` `245` lines)

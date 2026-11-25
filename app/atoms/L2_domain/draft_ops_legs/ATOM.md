# ATOM: L2_domain/draft_ops_legs

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl draft add-leg|remove-leg|move-leg|set-attr|set-error-script|discard
Tool: add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft
Test File: tests/atoms/test_L2_draft_ops_legs.py
Verified At: 2026-11-25 13:35

## 1. Trách Nhiệm Nguyên Tử
Thực thi 6 công cụ nháp trên chuỗi leg, thuộc tính leg và hủy bản nháp (`add_leg`, `remove_leg`, `move_leg`, `set_attribute`, `set_error_script`, `discard_draft`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_chain_op`, `add_leg`, `remove_leg`, `move_leg`, `set_attribute`, `set_error_script`, `discard_draft`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: kiểm tra `expected_revision` của leg qua `_load_leg_ov`, hợp lệ hóa `error_script` trước khi lưu vào `leg_overrides`; với `preset="custom"` có `rules` khác rỗng, kế thừa `base_script` từ override nháp hoặc script hiện tại của leg.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_draft_ops_legs.py`
- Passed: `5/5` (`test_L2_draft_ops_legs.py`) (`atom.py` `240` lines)

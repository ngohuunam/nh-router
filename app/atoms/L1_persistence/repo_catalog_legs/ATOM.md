# ATOM: L1_persistence/repo_catalog_legs

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_legs.py
Verified At: 2026-11-25 18:55

## 1. Trách Nhiệm Nguyên Tử
Cung cấp `list_catalog` và CRUD cho bảng `legs` (`get_leg`, `create_leg`, `update_leg`, `delete_leg`), sinh mã leg `{prefix}-{n}`, kiểm tra biên context/output, chuẩn hóa `turn_limit_scope` và quy tắc `error_script["turn_limit"] -> stop`, và tăng `entity_revision` + `catalog_revision` theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_CRED_COLS`, `DEFAULT_LEG_CAPABILITIES`, `DEFAULT_ERROR_SCRIPT` (gồm `"turn_limit": [{"action": "next_leg"}]`), `list_catalog`, `get_leg`, `_chk_bounds`, `create_leg`, `update_leg`, `delete_leg`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `create_leg` và `update_leg` kiểm tra `capabilities` & `catalog_capabilities` qua `_chk_gate_caps`: khóa thuộc `DEFAULT_LEG_CAPABILITIES`, giá trị là `Mapping`, `supported` là `bool` (nếu có), `mode` thuộc `{"allow", "block"}` (nếu có); vẫn cho phép dict từng phần.
- `create_leg` và `update_leg` chuẩn hóa `max_requests_per_turn`/`allow_requests_per_turn`, `turn_limit_scope` (`"turn"|"session"`), và gọi `validate_leg_error_script_turn_limit` để chặn `error_script["turn_limit"] -> stop|return_400` khi cả leg, provider lẫn các credentials đều chưa có trần `> 0`.
- `list_catalog` và `get_leg` không bao giờ trả `secret_ciphertext` hay `oauth_refresh_ciphertext`.
- `delete_leg` chặn (`CatalogConflictError`) nếu còn `template_legs` hoặc `template_items` tham chiếu.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `7/7` (`test_L1_repo_catalog_legs.py`)

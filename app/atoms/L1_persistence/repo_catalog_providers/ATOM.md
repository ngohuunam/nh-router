# ATOM: L1_persistence/repo_catalog_providers

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_providers.py
Verified At: 2026-12-11

## 1. Trách Nhiệm Nguyên Tử
Thực thi CRUD cho bảng `providers` (`get_provider`, `create_provider`, `update_provider`, `delete_provider`), kiểm tra SSRF ở `base_url`, trộn cấu hình UA/headers trong `extra_json` (`merge_provider_extra`), chuẩn hóa `turn_limit_scope` (`"turn"|"session"`), kiểm tra `protocol_capabilities` (cấm UI gate keys), và tự làm sạch `origin_protocol`/`default_protocol` khi đổi giao thức provider theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_ENUMS`, `_PROV_JSON`, `_ts`, `_enum`, `_chk_url`, `_chk_pcaps`, `get_provider`, `create_provider`, `update_provider`, `delete_provider`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- Tất cả 7 cột `_PROV_EMPTY_STR` (`balance_api_path`, `topup_url`, `last_balance_raw`, `plan_name`, `quota_source_note`, `manage_url`, `last_ping_status`) trong `create_provider`/`update_provider` tự ép `None` thành `""`, cắt khoảng trắng đầu/cuối, và ném `CatalogValidationError` nếu là `bool` hoặc không phải `str`.
- `update_provider` gọi `validate_provider_turn_limit_ceiling_update` khi hạ/xóa `max_requests_per_turn` để chặn bỏ trần duy nhất khi có leg con đang bật `turn_limit -> stop|return_400`.
- `delete_provider` chặn (`CatalogConflictError`) nếu còn leg tham chiếu.

- Provider create/update lưu `extra.buffered_stream_recovery` qua shared `merge_provider_extra`: bool tường minh, thiếu mặc định false mà không thêm khóa; partial extra/patch thường giữ unrelated extra và giá trị false. Cả JSON object `extra` và chuỗi JSON `extra_json` có cùng validation; từ chối giá trị không phải bool trước khi ghi.

## 4. Kết Quả Kiểm Chứng
- Command từ repo root `D:/Code/nh-router`: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_providers.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `26/26` (`test_L1_repo_catalog_providers.py`, 2026-12-11); production CRUD không cần sửa.
- RED trước sửa production: create chấp nhận non-bool; GREEN phủ create/update cả hai aliases, partial merge, explicit false và đọc lại DB tạm sau transaction.
- Chưa verify: DB/runtime live; B10 loại khỏi lệnh vì UI do agent khác phụ trách.

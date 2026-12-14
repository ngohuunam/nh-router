# ATOM: L1_persistence/repo_catalog_policy

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_policy.py
Verified At: 2026-12-13
Passed: `10/10` (0.8.4, offline)

## 1. Trách Nhiệm Nguyên Tử
Cung cấp bảng enum dùng chung cho catalog (`_ENUMS`, `_enum`), bộ trộn & làm sạch `providers.extra_json` (`merge_provider_extra` hỗ trợ 3 chế độ `ua_mode`, `user_agent`, `extra_headers`/`headers`, lọc header xác thực/hop-by-hop, khử trùng tên header không phân biệt hoa-thường xuyên suốt cả `headers` lẫn `extra_headers`), và kiểm tra trần `max_requests_per_turn > 0` bắt buộc khi leg bật `error_script["turn_limit"] -> stop|return_400` (cả khi sửa leg lẫn khi xóa/hạ trần trên provider hoặc credential).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_ENUMS`, `_enum`, `merge_provider_extra`, `has_active_turn_limit_ceiling`, `validate_leg_error_script_turn_limit`, `validate_provider_turn_limit_ceiling_update`, `validate_cred_turn_limit_ceiling_removal`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `extra.buffered_stream_max_duration_s` là số nguyên 1–3600 giây nếu được gửi qua `extra` hoặc `extra_json`. Từ chối boolean, chuỗi, số thực và null. PATCH thiếu khóa giữ giá trị cũ. Thời lượng không tự bật phục hồi.
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `merge_provider_extra` giữ nguyên các khóa `extra` khác (như `issuer_scope`), chuẩn hóa `headers` về `extra_headers`, xóa `headers` cũ, loại bỏ toàn bộ auth/hop-by-hop headers, và khử trùng tên header theo lowercase xuyên suốt `headers` + `extra_headers`.
- `validate_leg_error_script_turn_limit`, `validate_provider_turn_limit_ceiling_update`, và `validate_cred_turn_limit_ceiling_removal` ném `CatalogValidationError` nếu thao tác khiến một leg đang bật `turn_limit -> stop|return_400` mất toàn bộ trần `max_requests_per_turn > 0` ở cả leg, provider lẫn mọi credential còn lại.

- `extra.buffered_stream_recovery` (cả `extra` và `extra_json`) chỉ nhận `bool`; `null`, chuỗi, số kể cả `0/1`, list/object ném `CatalogValidationError`. Thiếu khóa giữ absent (mặc định runtime false), update partial giữ giá trị hiện tại; `false` được lưu tường minh và không xóa các khóa khác.

## 4. Kết Quả Kiểm Chứng
- Command từ repo root `D:/Code/nh-router`: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_policy.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `8/8` (`test_L1_repo_catalog_policy.py`, 2026-12-11); `atom.py`: `250` lines.
- RED trước sửa production: test merge từ chối non-bool thất bại; GREEN kiểm tra create/update, giữ unrelated extra và explicit false.
- Chưa verify: DB/runtime live; B10 loại khỏi lệnh vì UI do agent khác phụ trách.

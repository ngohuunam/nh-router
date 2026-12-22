# ATOM: L1_persistence/repo_catalog_policy

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_policy.py
Verified At: 2026-12-22
Passed: `12/12`

## 1. Trách Nhiệm Nguyên Tử
Cung cấp bảng enum dùng chung cho catalog, bộ trộn & làm sạch `providers.extra_json` (UA/headers/prompt rules), và kiểm tra trần `max_requests_per_turn > 0` bắt buộc khi leg bật `error_script["turn_limit"] -> stop|return_400`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_ENUMS`, `_enum`, `merge_provider_extra`, `has_active_turn_limit_ceiling`, `validate_leg_error_script_turn_limit`, `validate_provider_turn_limit_ceiling_update`, `validate_cred_turn_limit_ceiling_removal`.
- `merge_provider_extra` xác thực và chuẩn hóa `extra.prompt_replacements` thông qua `L0_foundation/prompt_text_replace.normalize_prompt_replacements`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `extra.buffered_stream_max_duration_s` là số nguyên 1–3600 giây. `extra.buffered_stream_recovery` chỉ nhận bool. PATCH thiếu khóa giữ giá trị cũ.
- `extra.prompt_replacements`: tối đa 32 rule literal, `find` không rỗng tối đa 8192 ký tự, `replace` tối đa 32768 ký tự; `scope=system|all`; `enabled` strict bool; id duy nhất; field lạ bị từ chối. `[]` hoặc `null` xóa rules; PATCH không gửi field giữ cấu hình cũ. Regex không được hỗ trợ.
- Rule được lưu trong `providers.extra_json`, áp dụng ở L3 trên payload đã dịch trước khi gửi tới provider đó.
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `merge_provider_extra` giữ các khóa extra khác, chuẩn hóa headers, lọc auth/hop-by-hop headers và khử trùng tên header không phân biệt hoa thường.
- Các validator turn-limit ném `CatalogValidationError` nếu thao tác làm mất toàn bộ trần lượt cần thiết cho `stop`/`return_400`.

## 4. Kết Quả Kiểm Chứng
- `python.exe -m pytest -q tests/atoms/test_L1_repo_catalog_policy.py`: **12 passed**, 2026-12-22.
- Test gồm create/update `extra`/`extra_json`, partial update giữ rule, danh sách rỗng/null xóa rule, và từ chối scope sai.
- Chưa verify DB/provider runtime live.

# ATOM: L2_domain/draft_hook_config

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: nhctl draft hook add|update
Tool: none
Test File: tests/atoms/test_L2_draft_hook_config.py
Verified At: 2026-12-14 00:22 +07:00
Passed: 6/6

## 1. Trách Nhiệm Nguyên Tử
Parse hook JSON payload fields and normalize partial hook changes, including cleanup when switching into or out of time_lock.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `parse_chain_json(raw: Any, label: str) -> Any`: parse JSON string, preserve typed input, empty string means None; invalid JSON raises RoutingRepoError.
- `normalize_draft_hook(hook: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]`: preserve omitted fields, apply explicit changes, normalize through L1 contract without mutating input.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Chuyển sang `cache_hit_guard` giữ `id` và `label`. Chuyển ngược không khôi phục cấu hình cũ. Lịch mới của `time_lock` vẫn bắt buộc.
- Switching to time_lock removes UA/header fields; switching away removes mode/time_windows. Existing UA and headers behavior is preserved for old hook types.
- JSON field aliases become their canonical fields. Explicit time_lock mode/window null is invalid, while nullable legacy UA/header fields can be removed.
- No DB access or transactions.

## 4. Kết Quả Kiểm Chứng
- `cache_hit_guard` từng bị từ chối với `Invalid hook_type`. Sau sửa, 6/6 ca đạt, gồm chuyển qua lại với cả ba loại cũ và từ chối `time_lock` thiếu lịch.

### Lịch sử `time_lock`
- RED: import failed before implementation (`normalize_draft_hook` missing).
- GREEN: focused five-file configuration suite `59 passed` in `34.97s`, including `5/5` hook-config cases; `atom.py` 51 lines.
- Covers JSON parsing/errors, omission preservation, explicit null rejection, immutable input and incompatible field cleanup. Final architecture integration is owned by the lead; no live verification.

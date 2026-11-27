# ATOM: L4b_http/http_logs_tags_export

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_logs_tags_export.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp `router` và re-export `build_log_filters` cho quản lý nhãn log (`GET /api/logs/tags`, `POST/DELETE /api/logs/requests/{request_id}/tags*`) và xuất báo cáo dạng streaming (`StreamingResponse`) `GET /api/logs/export` cho 4 view (`requests|turns|diagnostics|system`) và 3 định dạng (`jsonl|csv|json`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `build_log_filters(...) -> dict[str, Any]` (re-export từ `http_logs_filter_params` để tương thích ngược).
- `router: APIRouter`:
  - `GET /api/logs/tags`
  - `POST /api/logs/requests/{request_id}/tags`
  - `DELETE /api/logs/requests/{request_id}/tags/{tag}`
  - `GET /api/logs/export` (`ClosingStreamingResponse` dùng `iter_export_logs` qua keyset streaming, kiểm tra `format`/`view`/filters trước khi phát stream và đóng iterator tất định khi client ngắt kết nối).

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` (`Rule B4`).
- Sai `format`, `view`, `turn_scope`, `sort_by`, `severity`, hoặc filter trả HTTP `400` trước khi bắt đầu stream.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_tags_export.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `4/4` (`test_L4b_http_logs_tags_export.py`) PASS

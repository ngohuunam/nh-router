# ATOM: L4b_http/http_logs_tags_export

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_logs_tags_export.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Cung cấp `router` và `build_log_filters` cho quản lý nhãn log (`GET /api/logs/tags`, `POST/DELETE /api/logs/requests/{request_id}/tags*`) và xuất báo cáo `GET /api/logs/export` (`jsonl`/`csv`/`json`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `build_log_filters(...) -> dict[str, str]`
- `router: APIRouter` (`/api/logs/tags`, `/api/logs/requests/{request_id}/tags`, `/api/logs/requests/{request_id}/tags/{tag}`, `/api/logs/export`)

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 104` dòng (`Rule B1`), `Tx: none` (`Rule B6`).
- `cache_status` ngoài `{"", "hit", "miss"}` trả `400`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_tags_export.py`
- Passed: `3/3` PASS (`atom.py`: `104` lines)

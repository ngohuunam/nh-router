# ATOM: L4b_http/http_logs_diagnostics

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: nhctl logs trace|diagnostics|system
Tool: none
Test File: tests/atoms/test_L4b_http_logs_diagnostics.py
Verified At: 2026-11-25 07:42

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các route HTTP chẩn đoán và log hệ thống đọc-chỉ (`GET /api/logs/requests/{request_id}/diagnostics`, `GET /api/logs/diagnostics`, `GET /api/logs/system`), xác thực `Permission.LOGS_READ` và kiểm tra tính hợp lệ của bộ lọc `min_severity` / `since_ts`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`):
- `router: APIRouter`:
  - `GET /api/logs/requests/{request_id}/diagnostics?min_severity=` -> `get_request_diagnostics_bundle` (`404` nếu không tồn tại).
  - `GET /api/logs/diagnostics?page=1&page_size=50&request_id=&trace_id=&event_code=&category=&min_severity=&since_ts=` -> `query_diagnostic_events`.
  - `GET /api/logs/system?page=1&page_size=50&event_code=&category=&component=&min_severity=&since_ts=` -> `query_system_events`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- `min_severity` ngoài `{"", "DEBUG", "INFO", "WARNING", "ERROR"}` hoặc `since_ts` không hợp lệ (`NaN`/`Inf`/âm/sai định dạng) trả HTTP `400`; `since_ts` ISO-8601 (gồm `.mmmZ` và offset múi giờ) được chuẩn hóa sang epoch UTC float (`>= 0`).
- Yêu cầu quyền `Permission.LOGS_READ` qua `require_control_ctx`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_diagnostics.py tests/atoms/test_arch_guard.py`
- Passed: `5/5` (`test_L4b_http_logs_diagnostics.py`) + `10/10` (`test_arch_guard.py`) PASS (`atom.py = 106` lines)

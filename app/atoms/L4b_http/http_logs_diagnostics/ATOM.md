# ATOM: L4b_http/http_logs_diagnostics

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: nhctl logs trace|diagnostics|system
Tool: none
Test File: tests/atoms/test_L4b_http_logs_diagnostics.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các route HTTP chẩn đoán và log hệ thống đọc-chỉ (`GET /api/logs/requests/{request_id}/diagnostics`, `GET /api/logs/diagnostics`, `GET /api/logs/system`) với đầy đủ bộ lọc tương đương `v0.5.0`, xác thực `Permission.LOGS_READ` qua `require_control_ctx`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`):
- `router: APIRouter`:
  - `GET /api/logs/requests/{request_id}/diagnostics?min_severity=&limit=200` -> `get_request_diagnostics_bundle` (`404` nếu không tồn tại).
  - `GET /api/logs/diagnostics` (`q`, `severity`, `min_severity`, `category`, `event_code`, `source`, `request_id`, `trace_id`, `leg_id`, `provider_id`, `client_id`, `session_id`, `turn_id`, `since`/`since_ts`, `until`/`until_ts`, `page`, `page_size`, `limit`, `offset`) -> `query_diagnostic_events`.
  - `GET /api/logs/system` (`q`, `severity`, `min_severity`, `category`, `event_code`, `component`, `since`/`since_ts`, `until`/`until_ts`, `page`, `page_size`, `limit`, `offset`) -> `query_system_events`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- `severity`/`min_severity` không hợp lệ hoặc `since`/`until` không hợp lệ (`NaN`/`Inf`/âm/sai định dạng) trả HTTP `400`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_diagnostics.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `6/6` (`test_L4b_http_logs_diagnostics.py`) PASS

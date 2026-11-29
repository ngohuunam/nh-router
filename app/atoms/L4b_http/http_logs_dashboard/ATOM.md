# ATOM: L4b_http/http_logs_dashboard

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_logs_dashboard.py
Verified At: 2026-11-29

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI `router` cho toàn bộ endpoint Dashboard KPIs, tra cứu nhật ký Request/Turn, Facets (`GET /api/logs/facets`), chi tiết attempt, danh sách request trong turn có lọc, gắn/gỡ Tag, chẩn đoán và xuất báo cáo (`/api/dashboard/metrics`, `/api/logs/*`) qua lớp mỏng `L4b_http`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`): `router` (`APIRouter`) với các endpoint chính:
1. `GET /api/dashboard/metrics` (`Permission.DASHBOARD_READ`) -> `query_dashboard_metrics`.
2. `GET /api/logs/requests` (`Permission.LOGS_READ`) -> `Depends(parse_request_log_filters)` + `sort_by`, `sort_dir`, `include_summary` -> `query_request_logs`.
3. `GET /api/logs/turns` (`Permission.LOGS_READ`) -> `Depends(parse_request_log_filters)` + `Depends(parse_turn_extras)` (`turn_scope`, `min_turn_requests`, `min_turn_cost_vnd`) -> `query_turn_logs`.
4. `GET /api/logs/facets` (`Permission.LOGS_READ`, `top_n`) -> `Depends(parse_request_log_filters)` -> `query_log_facets`.
5. `GET /api/logs/requests/{request_id}` (`Permission.LOGS_READ`) -> `get_request_detail` (`404` nếu `None`).
6. `GET /api/logs/turns/{session_id}/{turn_id}/requests` (`Permission.LOGS_READ`) -> `Depends(parse_request_log_filters)` + `offset`/`limit` -> `get_turn_requests`.
7. Bao gồm sub-routers từ `http_logs_tags_export` và `http_logs_diagnostics`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- Tham số lọc không hợp lệ trả HTTP `400`; `include_summary=false` bỏ qua truy vấn summary/p95 (`summary: None`); không tìm kiếm cột dead `user_prompt`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_dashboard.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L4b_http_logs_dashboard.py`) PASS

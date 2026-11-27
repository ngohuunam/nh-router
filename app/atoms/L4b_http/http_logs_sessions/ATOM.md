# ATOM: L4b_http/http_logs_sessions

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_logs_sessions.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp HTTP endpoints `/api/logs/sessions` (tổng hợp phiên có lọc thống nhất, sắp xếp, HAVING, `limit_usage`) và `/api/logs/sessions/{session_id}/turns` (drill-down các lượt prompt thuộc một phiên).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `router`, `parse_session_extras`.
- `GET /api/logs/sessions` -> `{"total": int, "summary": {...} | None, "items": [...]}`.
- `GET /api/logs/sessions/{session_id}/turns` -> `{"items": [...], "session_totals": {...}}`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.main` (`Rule B4`).
- Bảo vệ RBAC bằng `Permission.LOGS_READ`.
- Tự động loại bỏ `session_id` khỏi `flt` trong `/api/logs/sessions/{session_id}/turns` để tránh trùng tham số với path param.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_sessions.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `2/2` (`test_L4b_http_logs_sessions.py`) PASS
